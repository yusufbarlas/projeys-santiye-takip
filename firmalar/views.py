# -*- coding: utf-8 -*-
"""Çıplak alanın (projeys.com) gördüğü tek ekranlar: vitrin + firma girişi + demo talebi.

Uygulamanın kendisi buraya ASLA girmez — çıplak alanda uygulama adresleri hiç kayıtlı
değildir (bkz. santiye_takip/urls_vitrin.py ve SubdomainFirmaMiddleware).
"""
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.views.decorators.http import require_POST

from .models import DemoTalebi, Firma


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
