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
