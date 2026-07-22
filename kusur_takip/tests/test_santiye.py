# -*- coding: utf-8 -*-
"""Şantiye silme ve konum (ada/blok/daire/mahal) yönetimi."""
from PIL import Image
from datetime import timedelta
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, RequestFactory, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from kusur_takip.forms import SantiyeForm, GorevAtaForm, TalepAtamaForm, KusurEkleForm, CimerSikayetEkleForm
from kusur_takip.models import Santiye, SantiyeRolu, Kusur, CimerSikayet, Puantaj, Mola, AyrilanPersonel, AtamaSuresi, Ada, Blok, Daire, Mahal, KusurGecmisi, CimerSikayetGecmisi, Bildirim
from openpyxl import load_workbook
import io
import shutil
import tempfile

from .ortak import _konum, _usta_rol


class SantiyeSilTest(TestCase):
    """Şantiye silme + zorunlu arşivleme (adım 5)."""

    def setUp(self):
        self.gecici_medya = tempfile.mkdtemp()
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_s', 'a@a.com', 'Sifre12345!')
        self.client.login(username='admin_s', password='Sifre12345!')

        self.santiye = Santiye.objects.create(name='Silinecek Şantiye')
        self.diger = Santiye.objects.create(name='Kalan Şantiye')

        self.usta = User.objects.create_user('usta_s', password='Sifre12345!', first_name='Ali')
        self.usta.userprofile.role = _usta_rol()
        self.usta.userprofile.santiye = self.santiye
        self.usta.userprofile.save()
        self.usta.userprofile.santiyeler.add(self.santiye, self.diger)

        self.kusur = Kusur.objects.create(
            santiye=self.santiye, title='Boya kabarması', description='x', **_konum(), created_by=self.admin, assigned_to=self.usta, status='OPEN')
        self.cimer = CimerSikayet.objects.create(
            santiye=self.santiye, baslik='CIMER-1', detay='x', **_konum(), atanan_usta=self.usta, bildiren_sef=self.admin,
            resmi_sure_sonu=timezone.now().date(), durum='OPEN')
        self.puantaj = Puantaj.objects.create(
            usta=self.usta, santiye=self.santiye, giris=timezone.now() - timedelta(hours=8),
            cikis=timezone.now(), durum='APPROVED')

    def tearDown(self):
        shutil.rmtree(self.gecici_medya, ignore_errors=True)

    @staticmethod
    def _foto(ad='foto.jpg'):
        img = Image.new('RGB', (400, 300), (120, 90, 60))
        tampon = io.BytesIO()
        img.save(tampon, format='JPEG')
        return SimpleUploadedFile(ad, tampon.getvalue(), content_type='image/jpeg')

    def test_yetkisiz_erisemez(self):
        c = Client()
        User.objects.create_user('kisi_s', password='Sifre12345!')
        c.login(username='kisi_s', password='Sifre12345!')
        r = c.get(reverse('santiye_sil', args=[self.santiye.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Santiye.objects.filter(pk=self.santiye.pk).exists())

    def test_onay_sayfasi_aciliyor(self):
        r = self.client.get(reverse('santiye_sil', args=[self.santiye.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Silinecek Şantiye')
        self.assertContains(r, 'Kalıcı Olarak Sil')
        # Arşiv indirilmeden sil butonu kilitli olmalı
        self.assertContains(r, 'id="sil-btn"')
        self.assertContains(r, 'disabled')

    def test_arsiv_indirmeden_silme_reddedilir(self):
        r = self.client.post(reverse('santiye_sil', args=[self.santiye.pk]), {'onay': 'evet'})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Santiye.objects.filter(pk=self.santiye.pk).exists())

    def test_excel_dort_sekme_uretir(self):
        r = self.client.get(reverse('santiye_arsiv_excel', args=[self.santiye.pk]))
        wb = load_workbook(io.BytesIO(b''.join(r)))
        self.assertEqual(set(wb.sheetnames), {'Kusurlar', 'CİMER', 'Puantaj', 'Personel'})
        kusur_basliklari = [s[0] for s in wb['Kusurlar'].iter_rows(min_row=2, values_only=True)]
        self.assertIn('Boya kabarması', kusur_basliklari)

    def test_pdf_uretiliyor(self):
        r = self.client.get(reverse('santiye_arsiv_pdf', args=[self.santiye.pk]))
        self.assertEqual(b''.join(r)[:5], b'%PDF-')

    def test_arsiv_indirilince_silme_tamamlanir(self):
        # Excel + PDF indir (oturuma bayrak yazılır), sonra sil
        self.client.get(reverse('santiye_arsiv_excel', args=[self.santiye.pk]))
        self.client.get(reverse('santiye_arsiv_pdf', args=[self.santiye.pk]))

        r = self.client.post(reverse('santiye_sil', args=[self.santiye.pk]), {'onay': 'evet'})
        self.assertEqual(r.status_code, 302)

        self.assertFalse(Santiye.objects.filter(pk=self.santiye.pk).exists())
        self.assertFalse(Kusur.objects.filter(pk=self.kusur.pk).exists())
        self.assertFalse(CimerSikayet.objects.filter(pk=self.cimer.pk).exists())
        self.assertFalse(Puantaj.objects.filter(pk=self.puantaj.pk).exists())

        # Personel hesabı SİLİNMEZ; birincil şantiyesi kalan şantiyeye taşınır
        self.usta.refresh_from_db()
        self.assertTrue(self.usta.is_active)
        self.usta.userprofile.refresh_from_db()
        self.assertEqual(self.usta.userprofile.santiye, self.diger)
        self.assertNotIn(self.santiye.pk, self.usta.userprofile.santiyeler.values_list('id', flat=True))

    def test_fotograf_diskten_siliniyor(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            from kusur_takip.models import KusurIlkGorseli
            g = KusurIlkGorseli.objects.create(defect=self.kusur, image=self._foto())
            yol = g.image.path
            import os
            self.assertTrue(os.path.exists(yol))

            self.client.get(reverse('santiye_arsiv_excel', args=[self.santiye.pk]))
            self.client.get(reverse('santiye_arsiv_pdf', args=[self.santiye.pk]))
            self.client.post(reverse('santiye_sil', args=[self.santiye.pk]), {'onay': 'evet'})

            self.assertFalse(os.path.exists(yol), "silinen kusurun fotoğrafı diskte kalmamalı")



class KonumYonetimiTest(TestCase):
    """Konum Yönetimi ekranı: admin Ada/Blok/Daire/Mahal ekler-siler; kullanımdaki
    konum PROTECT ile korunur; usta erişemez."""

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_ky', 'a@a.com', 'Sifre12345!')
        self.santiye = Santiye.objects.create(name='KY Şantiyesi')
        self.usta_rol = SantiyeRolu.objects.create(name='Taşeron Usta', can_upload_completed_image=True)
        self.usta = User.objects.create_user('usta_ky', password='Sifre12345!')
        self.usta.userprofile.role = self.usta_rol
        self.usta.userprofile.save()

    def test_admin_ada_ekleyebilir(self):
        self.client.login(username='admin_ky', password='Sifre12345!')
        r = self.client.post(reverse('ada_ekle'), {'santiye': self.santiye.pk, 'ad': '5. Ada'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(Ada.objects.filter(santiye=self.santiye, ad='5. Ada').exists())

    def test_admin_blok_daire_mahal_ekleyebilir(self):
        self.client.login(username='admin_ky', password='Sifre12345!')
        ada = Ada.objects.create(santiye=self.santiye, ad='A1')
        self.client.post(reverse('blok_ekle'), {'ada': ada.pk, 'ad': 'B1'})
        blok = Blok.objects.get(ada=ada, ad='B1')
        self.client.post(reverse('daire_ekle'), {'blok': blok.pk, 'ad': 'D1'})
        self.client.post(reverse('mahal_ekle'), {'santiye': self.santiye.pk, 'ad': 'Salon'})
        self.assertTrue(Daire.objects.filter(blok=blok, ad='D1').exists())
        self.assertTrue(Mahal.objects.filter(santiye=self.santiye, ad='Salon').exists())

    def test_ayni_ada_iki_kez_eklenemez(self):
        self.client.login(username='admin_ky', password='Sifre12345!')
        Ada.objects.create(santiye=self.santiye, ad='Tekil')
        r = self.client.post(reverse('ada_ekle'), {'santiye': self.santiye.pk, 'ad': 'Tekil'})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Ada.objects.filter(santiye=self.santiye, ad='Tekil').count(), 1)

    def test_usta_konum_ekleyemez(self):
        self.client.login(username='usta_ky', password='Sifre12345!')
        r = self.client.post(reverse('ada_ekle'), {'santiye': self.santiye.pk, 'ad': 'Yetkisiz'})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(Ada.objects.filter(ad='Yetkisiz').exists())

    def test_admin_bos_ada_silebilir(self):
        self.client.login(username='admin_ky', password='Sifre12345!')
        ada = Ada.objects.create(santiye=self.santiye, ad='Silinecek')
        r = self.client.post(reverse('ada_sil', args=[ada.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Ada.objects.filter(pk=ada.pk).exists())

    def _blok(self):
        ada = Ada.objects.create(santiye=self.santiye, ad='DA')
        return Blok.objects.create(ada=ada, ad='DB')

    def test_daire_tek_sayi_ile_toplu_eklenir(self):
        self.client.login(username='admin_ky', password='Sifre12345!')
        blok = self._blok()
        r = self.client.post(reverse('daire_ekle'), {'blok': blok.pk, 'ad': '16'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['eklenen'], 16)
        self.assertEqual(Daire.objects.filter(blok=blok).count(), 16)
        # 1'den 16'ya kadar hepsi olmalı
        self.assertTrue(Daire.objects.filter(blok=blok, ad='1').exists())
        self.assertTrue(Daire.objects.filter(blok=blok, ad='16').exists())

    def test_daire_uc_nokta_format_ile_eklenir(self):
        # Kullanıcının doğal yazımı: "1...16" -> 1..16
        self.client.login(username='admin_ky', password='Sifre12345!')
        blok = self._blok()
        r = self.client.post(reverse('daire_ekle'), {'blok': blok.pk, 'ad': '1...16'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['eklenen'], 16)
        self.assertEqual(Daire.objects.filter(blok=blok).count(), 16)

    def test_daire_virgullu_dizi_ile_eklenir(self):
        # "1, 2, ..., 16" -> 1..16 (ilk..son)
        self.client.login(username='admin_ky', password='Sifre12345!')
        blok = self._blok()
        self.client.post(reverse('daire_ekle'), {'blok': blok.pk, 'ad': '1, 2, ..., 16'})
        self.assertEqual(Daire.objects.filter(blok=blok).count(), 16)

    def test_daire_aralik_ile_eklenir(self):
        self.client.login(username='admin_ky', password='Sifre12345!')
        blok = self._blok()
        self.client.post(reverse('daire_ekle'), {'blok': blok.pk, 'ad': '5-8'})
        self.assertEqual(sorted(Daire.objects.filter(blok=blok).values_list('ad', flat=True)),
                         ['5', '6', '7', '8'])

    def test_daire_toplu_var_olani_atlar(self):
        self.client.login(username='admin_ky', password='Sifre12345!')
        blok = self._blok()
        Daire.objects.create(blok=blok, ad='3')
        r = self.client.post(reverse('daire_ekle'), {'blok': blok.pk, 'ad': '5'})
        # 1..5 istendi, 3 zaten vardı -> 4 yeni eklendi
        self.assertEqual(r.json()['eklenen'], 4)
        self.assertEqual(Daire.objects.filter(blok=blok).count(), 5)

    def test_daire_metin_ad_tek_eklenir(self):
        self.client.login(username='admin_ky', password='Sifre12345!')
        blok = self._blok()
        self.client.post(reverse('daire_ekle'), {'blok': blok.pk, 'ad': 'Dükkan'})
        self.assertEqual(list(Daire.objects.filter(blok=blok).values_list('ad', flat=True)), ['Dükkan'])

    def test_daire_toplu_limit_asilirsa_reddedilir(self):
        self.client.login(username='admin_ky', password='Sifre12345!')
        blok = self._blok()
        r = self.client.post(reverse('daire_ekle'), {'blok': blok.pk, 'ad': '9999'})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Daire.objects.filter(blok=blok).count(), 0)

    def test_ada_secim_etiketinde_yalnizca_ad_gorunur(self):
        # Kusur ekleme formunda ada açılır listesi "Söğüt (Şantiye)" değil sadece "Söğüt" göstermeli
        from kusur_takip.forms import KusurEkleForm
        ada = Ada.objects.create(santiye=self.santiye, ad='Söğüt')
        form = KusurEkleForm(santiye_qs=Santiye.objects.filter(id=self.santiye.id))
        self.assertEqual(form.fields['ada'].label_from_instance(ada), 'Söğüt')
        # __str__ ise bağlamlı kalır (admin için)
        self.assertIn('(', str(ada))

    def test_kullanilan_konum_silinemez(self):
        self.client.login(username='admin_ky', password='Sifre12345!')
        konum = _konum(self.santiye)
        Kusur.objects.create(
            santiye=self.santiye, title='K', description='x', **konum,
            created_by=self.admin, assigned_to=self.admin, status='OPEN',
        )
        r = self.client.post(reverse('ada_sil', args=[konum['ada'].pk]))
        self.assertEqual(r.status_code, 409)
        self.assertTrue(Ada.objects.filter(pk=konum['ada'].pk).exists())

    def test_sayfa_admin_icin_acilir_ustaya_kapalidir(self):
        self.client.login(username='admin_ky', password='Sifre12345!')
        self.assertEqual(self.client.get(reverse('konum_yonetimi')).status_code, 200)
        self.client.logout()
        self.client.login(username='usta_ky', password='Sifre12345!')
        self.assertEqual(self.client.get(reverse('konum_yonetimi')).status_code, 302)
