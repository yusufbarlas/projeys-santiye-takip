# -*- coding: utf-8 -*-
"""Çıplak alanın (projeys.com) gördüğü ekranlar: vitrin, firma girişi, demo talebi
ve platform yönetim paneli (/yonetim/).

Firma uygulaması buraya ASLA girmez — çıplak alanda uygulama adresleri hiç kayıtlı
değildir (bkz. santiye_takip/urls_vitrin.py ve SubdomainFirmaMiddleware).
"""
from django.contrib.auth import authenticate
from django.contrib.auth import login as oturum_ac
from django.contrib.auth import logout as oturum_kapat
from django.db.models import Count, Q
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from kusur_takip import giris_sinirlama

from .models import DemoTalebi, Firma
from .yetki import platform_yoneticisi_mi


def _ana_domain():
    from django.conf import settings
    return getattr(settings, "ANA_DOMAIN", "projeys.com")


def vitrin(request, **ek):
    """Tanıtım sayfası. `ek` ile form sonuçları (hata/başarı) şablona taşınır."""
    return render(request, "vitrin.html", {"ana_domain": _ana_domain(), **ek})


@require_POST
def firma_giris(request):
    """Firma adı/kodu -> kendi subdomain'ine yönlendirme.

    GÜVENLİK: firma listesi HİÇBİR ZAMAN yayınlanmaz (müşteri listesi rakiplere
    açılmasın). Kullanıcı adı kendi bilir; biz yalnız eşleşeni yönlendiririz.
    Bulunamayan sorguda da firma sayısı/adları hakkında bilgi sızdırmayız.
    """
    aranan = (request.POST.get("firma") or "").strip()
    if not aranan:
        return vitrin(request, giris_hatasi="Lütfen firma adınızı yazın.")

    # Kullanıcı tam adresi yapıştırmış olabilir: "intek.projeys.com" -> "intek"
    alan_soneki = "." + _ana_domain()
    if aranan.lower().endswith(alan_soneki):
        aranan = aranan[: -len(alan_soneki)]

    # TÜRKÇE BÜYÜK/KÜÇÜK HARF TUZAĞI — iki yönü de var, ikisi ayrı çözülüyor:
    #  1) FİRMA ADI: küçültmeyi Python'da YAPMA. "İntek".lower() birleşik noktalı 'i̇'
    #     üretir, PostgreSQL'inki başkadır, eşleşmez. `iexact` işi tamamen DB'ye bırakır.
    #  2) SUBDOMAIN: `iexact` da güvenilmez — PostgreSQL Türkçe yerelinde
    #     UPPER('intek') = 'İNTEK' olur ve kullanıcının yazdığı 'INTEK' tutmaz.
    #     Subdomain'ler doğrulama gereği ASCII küçük harf olduğundan Python'da
    #     küçültmek doğrudur; yalnız 'İ' elle 'i'ye çevrilir (Python onu 'i̇' yapar).
    subdomain_araniyor = aranan.replace("İ", "i").lower()
    temel = Firma.objects.using("projeys_master").filter(aktif=True)
    firma = (temel.filter(subdomain=subdomain_araniyor).first()
             or temel.filter(ad__iexact=aranan).first())

    if firma is None:
        return vitrin(request, giris_hatasi=(
            "Bu ada bağlı bir firma bulunamadı. Firma kodunuzu yöneticinizden "
            "öğrenebilir ya da aşağıdan demo talebi bırakabilirsiniz."), giris_aranan=aranan)

    # Kendi alanına gönderiyoruz; hedef kullanıcı girdisinden DEĞİL, veritabanındaki
    # doğrulanmış subdomain'den kuruluyor (açık yönlendirme açığı olmasın diye).
    return HttpResponseRedirect(f"https://{firma.subdomain}.{_ana_domain()}/")


@require_POST
def demo_talebi(request):
    """Başvuruyu master'a yazar. Firma AÇMAZ — açma işi elle yapılır."""
    firma_adi = (request.POST.get("firma_adi") or "").strip()
    eposta = (request.POST.get("eposta") or "").strip()
    if not firma_adi or not eposta:
        return vitrin(request, demo_hatasi="Firma adı ve e-posta zorunludur.")

    DemoTalebi.objects.using("projeys_master").create(firma_adi=firma_adi, eposta=eposta)
    return vitrin(request, demo_basarili=(
        "Talebiniz alındı. En kısa sürede size dönüş yapacağız."))


# ---------------------------------------------------------------------------
#  PLATFORM YÖNETİM PANELİ  (/yonetim/) — platform sahibine özel, firmalara değil
# ---------------------------------------------------------------------------
def _panel_kapisi(request):
    """Yetkisiz erişimi giriş ekranına çevirir; yetkiliyse None döner.

    Yetki kontrolü ``platform_yoneticisi_mi`` üzerinden yapılır: süper kullanıcı
    olmak YETMEZ, çünkü 'admin' hesabı her veritabanında aynı şifreyle vardır.
    """
    if not platform_yoneticisi_mi(getattr(request, "user", None)):
        return redirect("yonetim_giris")
    return None


def yonetim_giris(request):
    """Platform paneli girişi. Hesap 'default' veritabanında yaşar."""
    if platform_yoneticisi_mi(getattr(request, "user", None)):
        return redirect("yonetim_panel")

    hata = None
    if request.method == "POST":
        kullanici_adi = (request.POST.get("kullanici") or "").strip()

        # Kaba kuvvet sınırı ŞİFRE KONTROLÜNDEN ÖNCE: kilitliyken doğru şifre bile
        # kabul edilmemeli, yoksa saldırgan denemeye devam edebilirdi.
        dakika = giris_sinirlama.kilitli_mi(request, kullanici_adi)
        if dakika:
            return render(request, "yonetim_giris.html",
                          {"hata": giris_sinirlama.kilit_mesaji(dakika)})

        user = authenticate(request,
                            username=kullanici_adi,
                            password=request.POST.get("sifre") or "")
        if user is not None and platform_yoneticisi_mi(user):
            giris_sinirlama.basarili_giris(request, kullanici_adi)
            oturum_ac(request, user)
            return redirect("yonetim_panel")
        # Ayrım yapmıyoruz: "kullanıcı yok" ile "yetkin yok" aynı mesajı verir,
        # yoksa hangi adların var olduğu denenerek öğrenilebilirdi.
        # Yetkisi olmayan geçerli hesap da başarısız sayılır — bu kapıda o da
        # bir saldırı denemesidir.
        giris_sinirlama.basarisiz_deneme(request, kullanici_adi)
        hata = "Kullanıcı adı veya şifre hatalı."

    return render(request, "yonetim_giris.html", {"hata": hata})


@require_POST
def yonetim_cikis(request):
    oturum_kapat(request)
    return redirect("yonetim_giris")


def yonetim_panel(request):
    """Firma listesi + demo talepleri + toplamlar. Veriler 'projeys_master'dan."""
    engel = _panel_kapisi(request)
    if engel:
        return engel

    firmalar = list(Firma.objects.using("projeys_master").order_by("-olusturma"))
    talepler = list(DemoTalebi.objects.using("projeys_master").all()[:100])
    ozet = DemoTalebi.objects.using("projeys_master").aggregate(
        toplam=Count("id"), bekleyen=Count("id", filter=Q(islendi=False)))

    return render(request, "yonetim_panel.html", {
        "firmalar": firmalar,
        "talepler": talepler,
        "ana_domain": _ana_domain(),
        "firma_sayisi": len(firmalar),
        "aktif_firma_sayisi": sum(1 for f in firmalar if f.aktif),
        "talep_toplam": ozet["toplam"] or 0,
        "talep_bekleyen": ozet["bekleyen"] or 0,
    })


@require_POST
def demo_talep_isle(request, pk):
    """Demo talebini 'işlendi' <-> 'bekliyor' arasında çevirir."""
    engel = _panel_kapisi(request)
    if engel:
        return engel

    talep = DemoTalebi.objects.using("projeys_master").filter(pk=pk).first()
    if talep is not None:
        talep.islendi = not talep.islendi
        talep.save(using="projeys_master", update_fields=["islendi"])
    return redirect("yonetim_panel")
