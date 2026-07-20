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


# ---------------------------------------------------------------------------
#  Subdomain -> firma veritabanı yönlendirmesi
# ---------------------------------------------------------------------------
from django.conf import settings          # noqa: E402
from django.db import connections         # noqa: E402
from django.http import HttpResponseNotFound  # noqa: E402

_DEV_HOSTLAR = {"localhost", "127.0.0.1", "::1", "testserver"}


def subdomain_coz(host, ana_domain):
    """host -> firma subdomain'i (str) | None.

    None => kiracı yok (çıplak alan / www / dev / tünel / IP) => VARSAYILAN_DB.
    ``intek.projeys.com`` -> ``"intek"``.
    """
    host = host.split(":")[0].lower().rstrip(".")
    if host in _DEV_HOSTLAR or host.endswith(".trycloudflare.com") or host[:1].isdigit():
        return None
    if host == ana_domain or host == "www." + ana_domain:
        return None
    sonek = "." + ana_domain
    if host.endswith(sonek):
        sub = host[: -len(sonek)]
        if sub and sub != "www" and "." not in sub:
            return sub
    return None


def firma_db_ekle(alias, veritabani_adi):
    """Firma veritabanını çalışma anında Django bağlantılarına tanıt (idempotent)."""
    if alias not in connections.databases:
        cfg = dict(settings.FIRMA_DB_SABLON)
        cfg["NAME"] = veritabani_adi
        connections.databases[alias] = cfg


class SubdomainFirmaMiddleware:
    """Her istekte subdomain'den firmayı çözer ve o firmanın DB'sini aktif eder.

    - çıplak alan / www / dev / IP -> ``default`` (geçiş dönemi: mevcut uygulama)
    - kayıtlı & aktif firma -> ``firma_<subdomain>`` (DB çalışma anında tanıtılır)
    - bilinmeyen/pasif subdomain -> 404 (view'a hiç ulaşmadan)

    Alias HER web isteğinde açıkça ayarlanır ve yanıt sonunda sıfırlanır; böylece
    bir istek asla sessizce yanlış firmanın veritabanına düşemez.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.ana_domain = getattr(settings, "ANA_DOMAIN", "projeys.com")

    def __call__(self, request):
        sub = subdomain_coz(request.get_host(), self.ana_domain)
        if sub is None:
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
        aktif_db_ayarla(alias)
        try:
            return self.get_response(request)
        finally:
            aktif_db_sifirla()
