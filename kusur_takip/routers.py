# -*- coding: utf-8 -*-
"""Çok-kiracılı veritabanı yönlendiricisi.

- ``firmalar`` app'i (Firma kaydı) → her zaman ``projeys_master``
- diğer tüm uygulama modelleri → istek başına aktif firma DB'si (``tenant.aktif_db()``)
- master'a YALNIZ ``firmalar`` migrate edilir; uygulama tabloları master'a girmez.
"""
from .tenant import aktif_db

MASTER = "projeys_master"
FIRMALAR_APP = "firmalar"


class FirmaRouter:
    def db_for_read(self, model, **hints):
        if model._meta.app_label == FIRMALAR_APP:
            return MASTER
        return aktif_db()

    def db_for_write(self, model, **hints):
        if model._meta.app_label == FIRMALAR_APP:
            return MASTER
        return aktif_db()

    def allow_relation(self, obj1, obj2, **hints):
        # Firma'nın uygulama modelleriyle ilişkisi yok; kalan ilişkileri Django'ya bırak.
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if app_label == FIRMALAR_APP:
            return db == MASTER          # firmalar YALNIZ master'da
        if db == MASTER:
            return False                 # başka hiçbir app master'a girmez
        return None                      # kalanı Django'nun varsayılanına bırak
