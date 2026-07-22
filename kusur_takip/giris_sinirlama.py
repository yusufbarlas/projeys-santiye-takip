# -*- coding: utf-8 -*-
"""Giriş denemelerini sınırlama — kaba kuvvet (brute force) koruması.

NEDEN: iki giriş kapısı da herkese açık adreste duruyor. `/yonetim/` platform
panelidir ve içinde TÜM müşteri listesi vardır; firma paneli girişi ise her
subdomain'de tahmin edilebilir bir adrestir. Hiçbir sınır yokken saldırgan
istediği kadar şifre deneyebilir.

TASARIM — iki ayrı sayaç, ikisi de Django önbelleğinde:

  1. KULLANICI + IP -> 5 başarısız deneme, sonra 15 dk kilit.
     Asıl koruma budur; tek bir hesabın şifresini denemeyi durdurur.

  2. YALNIZ IP -> 50 başarısız deneme, sonra 15 dk kilit.
     Kullanıcı adı TARAMASINI durdurur: her denemede başka bir ad yazan saldırgan
     birinci sayaca hiç takılmaz, çünkü her ad için sayaç sıfırdan başlar.
     Sınır bilerek yüksek: bir şantiye ofisinin tamamı tek IP'nin arkasında
     olabilir ve meşru kullanıcıları kilitlemek, saldırganı durdurmaktan daha
     pahalıya patlar.

Başarılı girişte YALNIZ birinci sayaç silinir. İkincisi bilerek durur — yoksa
elinde bir geçerli hesap olan saldırgan, arada bir giriş yapıp tarama sayacını
sıfırlayabilirdi.

ÖNBELLEK: varsayılan yerel bellek (LocMemCache) süreç başınadır, gunicorn ise 3
worker ile çalışır -> etkin sınır kabaca 3 katıdır (15 / 150). Kaba kuvveti
durdurmaya fazlasıyla yeter; şifre denemesi saniyede binlerce olmadıkça anlamsızdır.
Tam kesinlik gerekirse Redis'e geçmek yeter, bu dosya değişmez (yalnız CACHES).

ZAMAN AŞIMI SAYAÇLARI SIFIRLAR: süreç yeniden başlarsa (deploy) sayaçlar gider.
Kabul edilen bedel — kalıcı kilit için veritabanı gerekirdi ve çok kiracılı yapıda
"hangi veritabanı" sorusu cevapsız kalır (giriş denemesi henüz bir firmaya ait değil).
"""
import math
import time

from django.core.cache import cache

#: Sayaçların yaşadığı ve kilidin sürdüğü pencere (saniye).
PENCERE = 15 * 60

#: Aynı kullanıcı adı + IP için izin verilen başarısız deneme.
KULLANICI_SINIRI = 5

#: Aynı IP için (kullanıcı adı fark etmeksizin) izin verilen başarısız deneme.
IP_SINIRI = 50


def istemci_ip(request):
    """İsteğin geldiği IP.

    ``X-Real-IP`` kullanılır, ``X-Forwarded-For`` DEĞİL: nginx yapılandırmamız
    (deploy/nginx-santiye.conf) X-Real-IP'yi `$remote_addr` ile EZER, yani istemci
    sahteleyemez. X-Forwarded-For ise `$proxy_add_x_forwarded_for` ile istemciden
    geleni koruyup üzerine ekler — başındaki değer saldırganın yazdığı olabilir ve
    ona güvenmek sınırı her istekte sıfırlanabilir hâle getirirdi.
    """
    return (request.META.get("HTTP_X_REAL_IP")
            or request.META.get("REMOTE_ADDR")
            or "bilinmeyen")


def _anahtarlar(request, kullanici_adi):
    ip = istemci_ip(request)
    # Kullanıcı adı küçültülür ki 'Patron' ve 'patron' ayrı sayaç açmasın.
    # Türkçe 'İ' tuzağı burada zararsız: anahtar yalnız sayaç kimliğidir, kimlik
    # doğrulaması değil — 'İ' ve 'i' ayrı sayılsa bile koruma çalışmaya devam eder.
    ad = (kullanici_adi or "").strip().lower()
    return f"giris:{ip}:{ad}", f"giris_ip:{ip}"


def _kalan_kilit(anahtar):
    """Bu anahtar kilitliyse kalan saniye, değilse 0."""
    biter = cache.get("kilit:" + anahtar)
    if not biter:
        return 0
    kalan = int(biter - time.time())
    return kalan if kalan > 0 else 0


def _sayac_arttir(anahtar, sinir):
    """Başarısız denemeyi say; sınır aşıldıysa kilidi kur."""
    try:
        sayi = cache.incr(anahtar)
    except ValueError:
        # Anahtar yok (ilk deneme ya da pencere doldu). TTL burada kurulur ve
        # incr onu YENİLEMEZ — yani pencere sabittir, kayan değil.
        cache.set(anahtar, 1, PENCERE)
        sayi = 1

    if sayi >= sinir:
        cache.set("kilit:" + anahtar, time.time() + PENCERE, PENCERE)
        cache.delete(anahtar)


def kilitli_mi(request, kullanici_adi):
    """Kilit varsa kalan süreyi DAKİKA olarak döner, yoksa 0."""
    kalan = max(_kalan_kilit(a) for a in _anahtarlar(request, kullanici_adi))
    return math.ceil(kalan / 60) if kalan else 0


def basarisiz_deneme(request, kullanici_adi):
    kullanici_anahtari, ip_anahtari = _anahtarlar(request, kullanici_adi)
    _sayac_arttir(kullanici_anahtari, KULLANICI_SINIRI)
    _sayac_arttir(ip_anahtari, IP_SINIRI)


def basarili_giris(request, kullanici_adi):
    """Hesabın kendi sayacını temizler. IP tarama sayacına DOKUNMAZ (bkz. modül notu)."""
    kullanici_anahtari, _ = _anahtarlar(request, kullanici_adi)
    cache.delete(kullanici_anahtari)
    cache.delete("kilit:" + kullanici_anahtari)


def kilit_mesaji(dakika):
    return (f"Çok fazla başarısız giriş denemesi yapıldı. "
            f"Lütfen {dakika} dakika sonra tekrar deneyin.")
