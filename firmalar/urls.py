# -*- coding: utf-8 -*-
"""Vitrin adresleri. Çıplak alanda KÖKE bağlanır (urls_vitrin), geliştirmede
uygulamayı kapatmamak için /vitrin/ altına bağlanır (santiye_takip/urls.py)."""
from django.urls import path

from . import views

urlpatterns = [
    path("", views.vitrin, name="vitrin"),
    path("firma-giris/", views.firma_giris, name="firma_giris"),
    path("demo-talebi/", views.demo_talebi, name="demo_talebi"),
]
