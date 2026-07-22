# -*- coding: utf-8 -*-
"""Giriş denemesi sınırı (kaba kuvvet koruması)."""
from .. import giris_sinirlama
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, RequestFactory, Client, override_settings
from unittest import mock


@override_settings(ALLOWED_HOSTS=["*"], ANA_DOMAIN="projeys.com",
                   PLATFORM_YONETICILERI=["patron"])
class GirisSinirlamaTest(TestCase):
    """D1: kaba kuvvet koruması — her iki giriş kapısında da deneme sınırı.

    Sınır olmadan `/login/` ve `/yonetim/giris/` sınırsız şifre denemesine
    açıktı; ikincisi açık adreste TÜM müşteri listesini gösterdiği için
    özellikle değerli bir hedef.

    Sayaçlar önbellekte yaşadığı ve önbellek süreç boyu kalıcı olduğu için her
    testte temizlenir — yoksa testler birbirini kilitler.
    """
    databases = {"default", "projeys_master"}

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        User.objects.create_user("usta1", password="Dogru-Sifre-123")
        User.objects.create_user("patron", password="Uzun-Sifre-123")

    def _yanlis_giris(self, kullanici="usta1", kez=1):
        for _ in range(kez):
            r = self.client.post("/login/", {"username": kullanici, "password": "yanlis"})
        return r

    # --- firma paneli girişi ---
    def test_sinir_altinda_kilit_yok(self):
        r = self._yanlis_giris(kez=giris_sinirlama.KULLANICI_SINIRI - 1)
        self.assertNotContains(r, "Çok fazla başarısız")

    def test_sinira_ulasinca_kilitlenir(self):
        self._yanlis_giris(kez=giris_sinirlama.KULLANICI_SINIRI)
        r = self.client.post("/login/", {"username": "usta1", "password": "yanlis"})
        self.assertContains(r, "Çok fazla başarısız")

    def test_kilitliyken_dogru_sifre_de_reddedilir(self):
        """En kritik iddia: kilit şifre kontrolünden ÖNCE gelmeli.

        Sonra gelseydi saldırgan doğru şifreyi bulduğu anda içeri girerdi ve
        sınır hiçbir işe yaramazdı."""
        self._yanlis_giris(kez=giris_sinirlama.KULLANICI_SINIRI)
        r = self.client.post("/login/", {"username": "usta1", "password": "Dogru-Sifre-123"})
        self.assertContains(r, "Çok fazla başarısız")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_basarili_giris_sayaci_sifirlar(self):
        # Şifresini yanlış hatırlayan meşru kullanıcı, doğru girince temiz sayfa açar.
        self._yanlis_giris(kez=giris_sinirlama.KULLANICI_SINIRI - 1)
        r = self.client.post("/login/", {"username": "usta1", "password": "Dogru-Sifre-123"})
        self.assertEqual(r.status_code, 302)
        self.client.logout()
        r2 = self._yanlis_giris(kez=giris_sinirlama.KULLANICI_SINIRI - 1)
        self.assertNotContains(r2, "Çok fazla başarısız")

    def test_kilit_kullaniciya_ozel(self):
        # Bir hesabın kilitlenmesi diğerlerini kapatmamalı (aynı IP'den bile).
        self._yanlis_giris(kullanici="usta1", kez=giris_sinirlama.KULLANICI_SINIRI)
        r = self.client.post("/login/", {"username": "usta2", "password": "yanlis"})
        self.assertNotContains(r, "Çok fazla başarısız")

    # --- platform paneli girişi ---
    def test_yonetim_girisi_de_sinirli(self):
        for _ in range(giris_sinirlama.KULLANICI_SINIRI):
            self.client.post("/yonetim/giris/", {"kullanici": "patron", "sifre": "yanlis"},
                             HTTP_HOST="projeys.com")
        r = self.client.post("/yonetim/giris/",
                             {"kullanici": "patron", "sifre": "Uzun-Sifre-123"},
                             HTTP_HOST="projeys.com")
        self.assertContains(r, "Çok fazla başarısız")
        self.assertNotIn("_auth_user_id", self.client.session)

    # --- kullanıcı adı taraması ---
    def test_ip_taramasi_durur(self):
        """Her denemede BAŞKA kullanıcı adı yazan saldırgan, kullanıcı sayacına
        hiç takılmaz; onu durduran yalnızca IP sayacıdır."""
        with mock.patch.object(giris_sinirlama, "IP_SINIRI", 6):
            for i in range(6):
                self.client.post("/login/", {"username": f"deneme{i}", "password": "x"})
            r = self.client.post("/login/", {"username": "bambaska", "password": "x"})
        self.assertContains(r, "Çok fazla başarısız")

    def test_basarili_giris_ip_sayacini_sifirlamaz(self):
        """Elinde bir geçerli hesap olan saldırgan, arada giriş yapıp tarama
        sayacını sıfırlayamamalı."""
        with mock.patch.object(giris_sinirlama, "IP_SINIRI", 4):
            for i in range(3):
                self.client.post("/login/", {"username": f"deneme{i}", "password": "x"})
            self.client.post("/login/", {"username": "usta1", "password": "Dogru-Sifre-123"})
            self.client.logout()
            # Bu 4. başarısız deneme kilidi KURAR; mesaj bir sonraki istekte görünür.
            # (Başarılı giriş IP sayacını sıfırlasaydı sayaç 1'de kalır, kilit hiç kurulmazdı.)
            self.client.post("/login/", {"username": "sonuncu", "password": "x"})
            r = self.client.post("/login/", {"username": "birdaha", "password": "x"})
        self.assertContains(r, "Çok fazla başarısız")

    # --- IP tespiti ---
    def test_x_forwarded_for_sahtelenemez(self):
        """Sayaç X-Real-IP'ye bağlıdır. X-Forwarded-For istemciden gelebildiği
        için ona güvenilseydi saldırgan her istekte başlığı değiştirip sınırı
        sonsuza kadar sıfırlayabilirdi."""
        for i in range(giris_sinirlama.KULLANICI_SINIRI):
            self.client.post("/login/", {"username": "usta1", "password": "yanlis"},
                             HTTP_X_FORWARDED_FOR=f"10.0.0.{i}", HTTP_X_REAL_IP="1.2.3.4")
        r = self.client.post("/login/", {"username": "usta1", "password": "yanlis"},
                             HTTP_X_FORWARDED_FOR="10.0.0.99", HTTP_X_REAL_IP="1.2.3.4")
        self.assertContains(r, "Çok fazla başarısız")

    def test_farkli_gercek_ip_ayri_sayac(self):
        for _ in range(giris_sinirlama.KULLANICI_SINIRI):
            self.client.post("/login/", {"username": "usta1", "password": "yanlis"},
                             HTTP_X_REAL_IP="1.2.3.4")
        r = self.client.post("/login/", {"username": "usta1", "password": "yanlis"},
                             HTTP_X_REAL_IP="5.6.7.8")
        self.assertNotContains(r, "Çok fazla başarısız")
