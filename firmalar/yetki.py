# -*- coding: utf-8 -*-
"""Platform yönetim paneline kimin girebileceği.

NEDEN AYRI BİR YETKİ: "süper kullanıcı olsun" YETMEZ. 'admin' hesabı hem 'default'
veritabanında hem HER firma veritabanında aynı ad ve şifreyle bulunur (bilinçli
karar — bkz. kurulum.py ORTAK_HESAP_TANIMLARI). Yetki süper kullanıcılığa bağlansaydı,
o şifreyi bilen herkes tüm firmaların listesine ve demo başvurularına ulaşırdı.

Bu yüzden yetki VERİTABANINDA DEĞİL, git dışı ayarda tutulur:

    # santiye_takip/local_settings.py  (sunucuda, git'e girmez)
    PLATFORM_YONETICILERI = ['gokhan']

Veritabanına erişen biri kendini bu listeye ekleyemez. Liste boşsa panele
KİMSE giremez — güvenli varsayılan budur.
"""
from django.conf import settings


def platform_yoneticileri():
    return [a.strip().lower() for a in getattr(settings, "PLATFORM_YONETICILERI", []) if a.strip()]


def platform_yoneticisi_mi(user):
    return bool(
        user
        and user.is_authenticated
        and user.is_active
        and user.username.lower() in platform_yoneticileri()
    )
