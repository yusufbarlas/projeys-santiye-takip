# -*- coding: utf-8 -*-
"""Puantaj (mesai/mola) ve konum doğrulama."""
from datetime import timedelta
from django.contrib.auth.models import User
from django.test import TestCase, RequestFactory, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from kusur_takip.forms import SantiyeForm, GorevAtaForm, TalepAtamaForm, KusurEkleForm, CimerSikayetEkleForm
from kusur_takip.models import Santiye, SantiyeRolu, Kusur, CimerSikayet, Puantaj, Mola, AyrilanPersonel, AtamaSuresi, Ada, Blok, Daire, Mahal, KusurGecmisi, CimerSikayetGecmisi, Bildirim

from .ortak import _usta_rol


class PuantajTest(TestCase):
    """Puantaj: çalışma/mola süre hesabı ve onay akışı."""

    def test_calisma_ve_mola_hesabi(self):
        usta = User.objects.create_user('usta_p', password='Sifre12345!')
        giris = timezone.now() - timedelta(hours=8)
        p = Puantaj.objects.create(usta=usta, giris=giris, durum='ACTIVE')
        # 30 dakikalık tamamlanmış mola
        m = Mola.objects.create(puantaj=p, baslangic=giris + timedelta(hours=4))
        m.bitis = m.baslangic + timedelta(minutes=30)
        m.save()
        p.cikis = giris + timedelta(hours=8)
        p.durum = 'PENDING'
        p.save()

        self.assertEqual(p.toplam_mola_dakika, 30)
        # 8 saat brüt - 30 dk mola = 450 dk çalışma
        self.assertEqual(p.toplam_calisma_dakika, 450)
        self.assertIn('7s 30dk', p.calisma_str)

    def test_onay_akisi(self):
        admin = User.objects.create_superuser('admin_p', 'x@x.com', 'Sifre12345!')
        usta = User.objects.create_user('usta_q', password='Sifre12345!')
        p = Puantaj.objects.create(usta=usta, giris=timezone.now(), durum='PENDING')
        p.durum = 'APPROVED'
        p.onaylayan = admin
        p.save()
        p.refresh_from_db()
        self.assertEqual(p.durum, 'APPROVED')
        self.assertEqual(p.onaylayan, admin)



class PuantajGeofenceTest(TestCase):
    """Adım 6: puantaj yalnızca şantiye alanında başlatılabilir."""

    def setUp(self):
        self.client = Client()
        # İstanbul civarı örnek merkez
        self.santiye = Santiye.objects.create(name='Konumlu Şantiye',
                                              enlem=41.0000, boylam=29.0000, yaricap_m=200)
        self.acik = Santiye.objects.create(name='Konumsuz Şantiye')  # koordinat yok

        self.usta = User.objects.create_user('usta_geo', password='Sifre12345!')
        self.usta.userprofile.role = _usta_rol()
        self.usta.userprofile.santiye = self.santiye
        self.usta.userprofile.save()
        self.usta.userprofile.santiyeler.add(self.santiye)
        self.client.login(username='usta_geo', password='Sifre12345!')

    def _baslat(self, **veri):
        return self.client.post(reverse('puantaj_baslat'), veri)

    def test_alan_disinda_baslatilamaz(self):
        # ~1.5 km kuzey → yarıçap dışı
        self._baslat(enlem='41.0140', boylam='29.0000')
        self.assertFalse(Puantaj.objects.filter(usta=self.usta, durum='ACTIVE').exists())

    def test_alan_icinde_baslatilir(self):
        # ~50 m → yarıçap içi
        self._baslat(enlem='41.0004', boylam='29.0004')
        p = Puantaj.objects.filter(usta=self.usta, durum='ACTIVE').first()
        self.assertIsNotNone(p)
        self.assertAlmostEqual(p.giris_enlem, 41.0004, places=4)

    def test_konum_yoksa_baslatilamaz(self):
        # Konum tanımlı şantiyede enlem/boylam gelmezse başlatılamaz (kesin engel)
        self._baslat()
        self.assertFalse(Puantaj.objects.filter(usta=self.usta, durum='ACTIVE').exists())

    def test_konumsuz_santiyede_kisit_yok(self):
        # Koordinatı olmayan şantiyede eski akış korunur: konumsuz başlatılabilir
        self.usta.userprofile.santiye = self.acik
        self.usta.userprofile.save()
        self._baslat()
        self.assertTrue(Puantaj.objects.filter(usta=self.usta, durum='ACTIVE').exists())

    def test_alanda_mi_ve_mesafe(self):
        self.assertTrue(self.santiye.alanda_mi(41.0004, 29.0004))
        self.assertFalse(self.santiye.alanda_mi(41.0140, 29.0000))
        self.assertTrue(self.acik.alanda_mi(0, 0))  # konumsuz şantiye herkesi içerir
        self.assertLess(self.santiye.mesafe_metre(41.0000, 29.0000), 1)

    def test_kismi_konum_formda_reddedilir(self):
        form = SantiyeForm(data={'name': 'X', 'is_active': 'on', 'enlem': '41.0', 'yaricap_m': '200'})
        self.assertFalse(form.is_valid())
        self.assertIn('enlem ve boylam', ' '.join(form.non_field_errors()).lower())

    def test_puantaj_sayfasi_konum_isteyince_render(self):
        r = self.client.get(reverse('puantaj'))
        self.assertContains(r, 'baslat-form')
        self.assertContains(r, 'data-konum-gerekli="1"')

    def test_santiye_formu_konum_alanlari_render(self):
        admin = User.objects.create_superuser('admin_geo', 'a@a.com', 'Sifre12345!')
        c = Client()
        c.login(username='admin_geo', password='Sifre12345!')
        r = c.get(reverse('santiye_ekle'))
        self.assertContains(r, 'id_enlem')
        self.assertContains(r, 'konumumu-kullan')
