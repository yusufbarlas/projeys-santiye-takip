# -*- coding: utf-8 -*-
from django.db import models


class Firma(models.Model):
    """Bir kiracı firma. YALNIZ 'projeys_master' veritabanında yaşar (bkz.
    kusur_takip.routers.FirmaRouter). Her firmanın kendi uygulama veritabanı
    vardır (`veritabani_adi`); subdomain üzerinden erişilir (ör. intek.projeys.com)."""

    ad = models.CharField("Firma adı", max_length=200)
    subdomain = models.SlugField(
        "Subdomain", max_length=63, unique=True,
        help_text="ör. intek → intek.projeys.com")
    veritabani_adi = models.CharField("Veritabanı adı", max_length=63, unique=True)
    logo = models.CharField("Logo yolu", max_length=255, blank=True)
    aktif = models.BooleanField("Aktif", default=True)
    olusturma = models.DateTimeField("Oluşturma", auto_now_add=True)

    class Meta:
        verbose_name = "Firma"
        verbose_name_plural = "Firmalar"
        ordering = ["ad"]

    def __str__(self):
        return f"{self.ad} ({self.subdomain})"


class DemoTalebi(models.Model):
    """Vitrindeki 'Demo Talebi' formundan gelen başvuru.

    Firma gibi YALNIZ 'projeys_master' veritabanında yaşar — bir firmanın
    veritabanına düşerse platform panelinden görülemez ve o firma silinirse
    başvuru da yok olur.

    Firma açma işi ELLE yapılır (`manage.py yeni_firma`); bu kayıt yalnızca
    başvuruyu tutar, kendiliğinden hiçbir şey oluşturmaz."""

    firma_adi = models.CharField("Firma adı", max_length=200)
    eposta = models.EmailField("E-posta")
    olusturma = models.DateTimeField("Başvuru tarihi", auto_now_add=True)
    islendi = models.BooleanField(
        "İşlendi", default=False,
        help_text="Firma açıldı veya başvuru sonuçlandı.")
    notlar = models.TextField("Notlar", blank=True)

    class Meta:
        verbose_name = "Demo talebi"
        verbose_name_plural = "Demo talepleri"
        ordering = ["-olusturma"]

    def __str__(self):
        return f"{self.firma_adi} <{self.eposta}>"
