# -*- coding: utf-8 -*-
"""Çok-kiracılı yönlendirme için istek başına 'aktif firma veritabanı'.

Router (``kusur_takip.routers.FirmaRouter``) uygulama modellerini buradaki aktif
alias'a yönlendirir. Middleware her istekte alias'ı belirleyip yanıt sonunda sıfırlar
(worker'lar arası sızıntı olmasın diye).

Ayarlı değilken ``VARSAYILAN_DB`` ('default') kullanılır. Bu düşüş YALNIZCA güvenilir
bağlamlar içindir — yönetim komutu, shell, test. Web isteklerinde middleware alias'ı
HER ZAMAN açıkça belirler; bilinmeyen subdomain view'a ulaşmadan 404 döner. Böylece bir
web isteği asla sessizce yanlış firmanın veritabanına düşemez.
"""
import threading
from contextlib import contextmanager

VARSAYILAN_DB = "default"

_yerel = threading.local()


def aktif_db():
    """Bu iş parçacığındaki aktif firma DB alias'ı; ayarlı değilse VARSAYILAN_DB."""
    return getattr(_yerel, "db", VARSAYILAN_DB)


def aktif_db_ayarla(alias):
    _yerel.db = alias


def aktif_db_sifirla():
    if hasattr(_yerel, "db"):
        del _yerel.db


def arkaplan_calistir(hedef, *args, **kwargs):
    """Aktif firma veritabanını KORUYARAK arka planda çalıştırır. Thread döndürür.

    >>> DB'ye dokunan hiçbir arka plan işi düz `threading.Thread` KULLANMAMALIDIR. <<<

    Aktif alias `threading.local` içinde yaşar (yukarıdaki `_yerel`). Yeni bir iş
    parçacığı bunu DEVRALMAZ ve `aktif_db()` varsayılana ('default') düşer. Sonuç
    sessizdir: kod çalışır, hata vermez, ama YANLIŞ VERİTABANINA yazar.

    Bu gerçek bir hata olarak yaşandı — `push.py` ölü push aboneliklerini arka
    planda siliyordu; temizlik firmanın veritabanında değil `default`ta çalışıyor,
    yani firmanın ölü kayıtları hiç silinmiyor, `default`ta aynı numaralı satırlar
    varsa yanlışlıkla siliniyordu. Çok kiracılı yapıda bu bir izolasyon ihlalidir.

    Thread'in döndürülmesi bilinçlidir: testler `join()` ile bekleyip sonucu
    belirli biçimde doğrulayabilsin.
    """
    alias = aktif_db()

    def _sarmal():
        aktif_db_ayarla(alias)
        try:
            hedef(*args, **kwargs)
        finally:
            # İş parçacığının AÇTIĞI bağlantıyı kapat. `connection.close()`
            # yazmak yetmez — o daima 'default'u kapatır, açılan asıl bağlantı
            # ise firma alias'ınınkidir ve sızıntı olarak kalırdı.
            try:
                connections[alias].close()
            except Exception:
                pass
            aktif_db_sifirla()

    is_parcacigi = threading.Thread(target=_sarmal, daemon=True)
    is_parcacigi.start()
    return is_parcacigi


@contextmanager
def firma_db(alias):
    """Blok boyunca aktif firma DB'sini geçici olarak `alias` yap, sonra eski hâle getir.

    Yönetim komutları için: `with firma_db('firma_intek'): call_command('kurulum')`
    → kurulum'un tüm ORM yazımları router üzerinden o firmanın DB'sine gider.
    """
    onceki = getattr(_yerel, "db", None)
    _yerel.db = alias
    try:
        yield
    finally:
        if onceki is None:
            aktif_db_sifirla()
        else:
            _yerel.db = onceki


# ---------------------------------------------------------------------------
#  Subdomain -> firma veritabanı yönlendirmesi
# ---------------------------------------------------------------------------
from django.conf import settings          # noqa: E402
from django.db import connections         # noqa: E402
from django.http import HttpResponseNotFound  # noqa: E402

_DEV_HOSTLAR = {"localhost", "127.0.0.1", "::1", "testserver"}


#: İstek kapsamları — hangi adresin ne gördüğünü belirler.
KAPSAM_KIRACI = "kiraci"          # intek.projeys.com  -> firmanın uygulaması
KAPSAM_VITRIN = "vitrin"          # projeys.com / www  -> yalnız tanıtım sayfası
KAPSAM_GELISTIRME = "gelistirme"  # localhost / IP     -> uygulama (yerel geliştirme)

#: Çıplak alanda devreye giren URL haritası (yalnız vitrin).
VITRIN_URLCONF = "santiye_takip.urls_vitrin"


def istek_kapsami(host, ana_domain):
    """host -> (kapsam, subdomain|None).

    ÜÇ kapsam AYRI tutulur, çünkü ikisi karıştırılırsa iş görülemez hâle gelir:

    - ``KAPSAM_VITRIN`` (çıplak alan/www): uygulama adresleri HİÇ kayıtlı olmaz,
      Django admin dahil. Firma çalışanı buraya girip boş bir panele düşemez.
    - ``KAPSAM_GELISTIRME`` (localhost, IP, tünel): uygulamayı sunar. Bu ayrım
      olmazsa ``runserver`` da vitrini gösterirdi ve yerelde geliştirme yapılamazdı;
      sunucunun kendi sağlık kontrolü (127.0.0.1) de vitrine düşerdi.
    - ``KAPSAM_KIRACI``: firmanın kendi veritabanıyla uygulama.
    """
    host = host.split(":")[0].lower().rstrip(".")
    if host in _DEV_HOSTLAR or host.endswith(".trycloudflare.com") or host[:1].isdigit():
        return KAPSAM_GELISTIRME, None
    if host == ana_domain or host == "www." + ana_domain:
        return KAPSAM_VITRIN, None
    sonek = "." + ana_domain
    if host.endswith(sonek):
        sub = host[: -len(sonek)]
        if sub and sub != "www" and "." not in sub:
            return KAPSAM_KIRACI, sub
    # Tanınmayan alan adı (yanlış DNS, doğrudan IP'ye vekil vb.): vitrin en güvenlisi —
    # uygulama adresleri açılmaz.
    return KAPSAM_VITRIN, None


def subdomain_coz(host, ana_domain):
    """host -> firma subdomain'i (str) | None. (``istek_kapsami``nın ince kabuğu.)"""
    return istek_kapsami(host, ana_domain)[1]


def firma_db_ekle(alias, veritabani_adi):
    """Firma veritabanını çalışma anında Django bağlantılarına tanıt (idempotent).

    Django, veritabanı varsayılanlarını (OPTIONS, TEST, TIME_ZONE …) yalnızca başlangıçta
    settings.DATABASES üzerinde bir kez doldurur (`configure_settings`). Çalışma anında
    eklenen alias bu adımdan geçmez; varsayılanları kendimiz doldurmazsak backend
    `settings_dict['OPTIONS']` gibi anahtarları ararken KeyError verir."""
    if alias not in connections.databases:
        cfg = dict(settings.FIRMA_DB_SABLON)
        cfg["NAME"] = veritabani_adi
        cfg.setdefault("ATOMIC_REQUESTS", False)
        cfg.setdefault("AUTOCOMMIT", True)
        # ÖLÇEK KURALI — setdefault DEĞİL, doğrudan atama:
        # Kalıcı bağlantı (CONN_MAX_AGE > 0) her worker'ın DOKUNDUĞU HER FİRMA için bir
        # PostgreSQL bağlantısını açık tutması demektir; bağlantı sayısı firma sayısıyla
        # büyür. 3 worker x 100 firma = 300 bağlantı, PostgreSQL varsayılan sınırı 100 →
        # sistem onlarca firmada "too many connections" ile çöker. Sıfırlanınca bağlantı
        # sayısı firma sayısına değil, EŞ ZAMANLI İSTEK sayısına bağlı olur (worker başına
        # bir tane) ve firma sayısı denklemden çıkar. Şablon ne derse desin burada ezilir.
        cfg["CONN_MAX_AGE"] = 0
        cfg.setdefault("CONN_HEALTH_CHECKS", False)
        cfg.setdefault("OPTIONS", {})
        cfg.setdefault("TIME_ZONE", None)
        cfg.setdefault("TEST", {"CHARSET": None, "COLLATION": None,
                                "MIGRATE": True, "MIRROR": None, "NAME": None})
        connections.databases[alias] = cfg


class SubdomainFirmaMiddleware:
    """Her istekte adresten kapsamı çözer: hangi veritabanı ve hangi URL haritası.

    - çıplak alan / www -> ``default`` + YALNIZ vitrin haritası (uygulama kapalı)
    - localhost / IP / tünel -> ``default`` + uygulama (yerel geliştirme, sağlık kontrolü)
    - kayıtlı & aktif firma -> ``firma_<subdomain>`` (DB çalışma anında tanıtılır)
    - bilinmeyen/pasif subdomain -> 404 (view'a hiç ulaşmadan)

    Alias HER web isteğinde açıkça ayarlanır ve yanıt sonunda sıfırlanır; böylece
    bir istek asla sessizce yanlış firmanın veritabanına düşemez.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.ana_domain = getattr(settings, "ANA_DOMAIN", "projeys.com")

    def __call__(self, request):
        kapsam, sub = istek_kapsami(request.get_host(), self.ana_domain)
        if kapsam == KAPSAM_VITRIN:
            # Uygulama adresleri bu haritada HİÇ kayıtlı değil (Django admin dahil):
            # firma yöneticisi çıplak alandan girip boş panele düşemez.
            request.urlconf = VITRIN_URLCONF
            alias = VARSAYILAN_DB
        elif kapsam == KAPSAM_GELISTIRME:
            alias = VARSAYILAN_DB
        else:
            from firmalar.models import Firma
            firma = (Firma.objects.using("projeys_master")
                     .filter(subdomain=sub, aktif=True).first())
            if firma is None:
                return HttpResponseNotFound(
                    "Bu adrese bağlı aktif bir firma bulunamadı.")
            alias = "firma_" + sub
            firma_db_ekle(alias, firma.veritabani_adi)
            # Panelde "hangi firmadayım" göstergesi için (bkz. context_processors.aktif_firma).
            # Firma kaydı master'da yaşadığından şablon onu kendi başına sorgulayamaz.
            request.firma = firma
        aktif_db_ayarla(alias)
        try:
            return self.get_response(request)
        finally:
            aktif_db_sifirla()
