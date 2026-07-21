# -*- coding: utf-8 -*-
"""Vitrin adresleri. Çıplak alanda KÖKE bağlanır (urls_vitrin), geliştirmede
uygulamayı kapatmamak için /vitrin/ altına bağlanır (santiye_takip/urls.py)."""
from django.urls import path

from . import views

urlpatterns = [
    path("", views.vitrin, name="vitrin"),
    path("firma-giris/", views.firma_giris, name="firma_giris"),
    path("demo-talebi/", views.demo_talebi, name="demo_talebi"),

    # Platform yönetim paneli — platform sahibine özel, hiçbir firmaya ait değil.
    path("yonetim/", views.yonetim_panel, name="yonetim_panel"),
    path("yonetim/giris/", views.yonetim_giris, name="yonetim_giris"),
    path("yonetim/cikis/", views.yonetim_cikis, name="yonetim_cikis"),
    path("yonetim/talep/<int:pk>/isle/", views.demo_talep_isle, name="demo_talep_isle"),
]
