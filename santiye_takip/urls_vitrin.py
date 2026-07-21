# -*- coding: utf-8 -*-
"""Çıplak alanın (projeys.com / www) URL haritası — YALNIZ vitrin.

``SubdomainFirmaMiddleware`` bu haritayı ``request.urlconf`` ile devreye sokar.

NEDEN AYRI HARİTA: uygulama adresleri burada hiç KAYITLI DEĞİLDİR — Django admin
dahil. Tek tek engellemeye çalışsaydık unutulan bir adres açık kalabilirdi; kayıtlı
olmayan adres ise açılamaz.

KAPATMANIN SEBEBİ: 'admin' hesabı her firma veritabanında aynı ad ve şifreyle
bulunur. Çıplak alan uygulamayı sunmaya devam etseydi, bir firmanın yöneticisi
buraya kendi bilgileriyle girebilir ve BOŞ bir panele düşerdi (çünkü burası
'default' veritabanı) — verisini kaybettiğini sanardı. Veri sızmıyordu, ama
kapının hiç olmaması gerekiyor.
"""
from django.conf import settings
from django.contrib.staticfiles.views import serve as static_serve
from django.urls import include, path, re_path
from django.views.static import serve as media_serve

urlpatterns = [
    path("", include("firmalar.urls")),
    # Vitrinin kendi CSS'i buradan gelir; statik yol olmazsa sayfa stilsiz açılır.
    re_path(r"^static/(?P<path>.*)$", static_serve, {"insecure": True}),
    re_path(r"^media/(?P<path>.*)$", media_serve, {"document_root": settings.MEDIA_ROOT}),
]
