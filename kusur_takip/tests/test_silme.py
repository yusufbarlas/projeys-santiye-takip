# -*- coding: utf-8 -*-
"""G6 — kayıt silme: yetki, şantiye izolasyonu, onay ekranı, dosya temizliği.

Silme GERÇEKTİR (yumuşak silme yok, kullanıcı kararı). Yetki koda sabit
yazılmadı, rol alanıdır (`can_delete_defect`) — rol ekranından açılıp kapanır.
"""
import io
import os
import shutil
import tempfile

from PIL import Image
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from kusur_takip.models import (Santiye, SantiyeRolu, Kusur, CimerSikayet,
                                KusurIlkGorseli)

from .ortak import _konum


class KayitSilmeTest(TestCase):

    def setUp(self):
        self.gecici_medya = tempfile.mkdtemp()
        self.client = Client()
        self.santiye = Santiye.objects.create(name='Silme Şantiyesi')
        self.diger = Santiye.objects.create(name='Başka Şantiye')

        # Şantiye şefi: silebilir
        self.sef = User.objects.create_user('sef_sil', password='Sifre12345!')
        sp = self.sef.userprofile
        sp.role = SantiyeRolu.objects.create(
            name='Şantiye Şefi', can_view_defects=True,
            can_view_all_defects=True, can_delete_defect=True)
        sp.santiye = self.santiye
        sp.save()
        sp.santiyeler.add(self.santiye)

        # Usta: silemez
        self.usta = User.objects.create_user('usta_sil', password='Sifre12345!')
        up = self.usta.userprofile
        up.role = SantiyeRolu.objects.create(
            name='Taşeron Usta', can_view_defects=True,
            can_upload_completed_image=True, can_delete_defect=False)
        up.santiye = self.santiye
        up.save()
        up.santiyeler.add(self.santiye)

        self.kusur = Kusur.objects.create(
            santiye=self.santiye, title='Silinecek kusur', description='x',
            **_konum(self.santiye), created_by=self.sef, assigned_to=self.usta, status='OPEN')

    def tearDown(self):
        shutil.rmtree(self.gecici_medya, ignore_errors=True)

    @staticmethod
    def _foto(ad='sil.jpg'):
        img = Image.new('RGB', (60, 60), (10, 20, 30))
        t = io.BytesIO()
        img.save(t, format='JPEG')
        return SimpleUploadedFile(ad, t.getvalue(), content_type='image/jpeg')

    # --- YETKİ ---

    def test_sef_kaydi_kalici_siler(self):
        self.client.login(username='sef_sil', password='Sifre12345!')
        r = self.client.post(reverse('kusur_sil', args=[self.kusur.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertFalse(Kusur.objects.filter(pk=self.kusur.pk).exists(),
                         'kayıt gerçekten silinmeli (yumuşak silme yok)')

    def test_usta_silemez(self):
        self.client.login(username='usta_sil', password='Sifre12345!')
        r = self.client.post(reverse('kusur_sil', args=[self.kusur.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Kusur.objects.filter(pk=self.kusur.pk).exists(),
                        'yetkisiz kullanıcı silememeli')

    def test_yetki_rol_alanindan_kapatilabilir(self):
        """Yetki koda sabit değil: rolden kapatılınca şef de silemez."""
        rol = self.sef.userprofile.role
        rol.can_delete_defect = False
        rol.save()

        self.client.login(username='sef_sil', password='Sifre12345!')
        self.client.post(reverse('kusur_sil', args=[self.kusur.pk]))
        self.assertTrue(Kusur.objects.filter(pk=self.kusur.pk).exists())

    def test_baska_santiyenin_kaydi_silinemez(self):
        yabanci = Kusur.objects.create(
            santiye=self.diger, title='Yabancı kusur', description='x',
            **_konum(self.diger), created_by=self.sef, assigned_to=self.usta, status='OPEN')

        self.client.login(username='sef_sil', password='Sifre12345!')
        self.client.post(reverse('kusur_sil', args=[yabanci.pk]))
        self.assertTrue(Kusur.objects.filter(pk=yabanci.pk).exists(),
                        'şantiye izolasyonu silmede de geçerli')

    # --- ONAY EKRANI ---

    def test_get_onay_ekrani_gosterir_silmez(self):
        """GET yalnız onay sorar; kayıt GET ile ASLA silinmemeli."""
        self.client.login(username='sef_sil', password='Sifre12345!')
        r = self.client.get(reverse('kusur_sil', args=[self.kusur.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'geri alınamaz')
        self.assertContains(r, 'Silinecek kusur')
        self.assertTrue(Kusur.objects.filter(pk=self.kusur.pk).exists())

    def test_detayda_silme_butonu_yetkiye_gore(self):
        self.client.login(username='sef_sil', password='Sifre12345!')
        r = self.client.get(reverse('kusur_detay', args=[self.kusur.pk]))
        self.assertTrue(r.context['silebilir'])

        self.client.login(username='usta_sil', password='Sifre12345!')
        r = self.client.get(reverse('kusur_detay', args=[self.kusur.pk]))
        self.assertFalse(r.context['silebilir'], 'ustaya buton gösterilmemeli')

    # --- DOSYA TEMİZLİĞİ ---

    def test_silinen_kaydin_dosyalari_diskten_gider(self):
        """Satırlar CASCADE ile gider ama dosyalar diskte kalırdı — öksüz dosya."""
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            gorsel = KusurIlkGorseli.objects.create(defect=self.kusur, image=self._foto())
            yol = gorsel.image.path
            self.assertTrue(os.path.exists(yol), 'ön koşul: dosya diskte olmalı')

            self.client.login(username='sef_sil', password='Sifre12345!')
            self.client.post(reverse('kusur_sil', args=[self.kusur.pk]))

            self.assertFalse(os.path.exists(yol), 'dosya diskten de silinmeli')

    # --- CİMER İKİZİ ---

    def test_cimer_ikizi_de_silinir(self):
        sikayet = CimerSikayet.objects.create(
            santiye=self.santiye, baslik='Silinecek CİMER', detay='x',
            **_konum(self.santiye), bildiren_sef=self.sef, atanan_usta=self.usta,
            durum='OPEN', resmi_sure_sonu=timezone.now().date())

        self.client.login(username='sef_sil', password='Sifre12345!')
        self.client.post(reverse('cimer_sil', args=[sikayet.pk]))
        self.assertFalse(CimerSikayet.objects.filter(pk=sikayet.pk).exists())

    def test_cimer_ikizinde_de_usta_silemez(self):
        sikayet = CimerSikayet.objects.create(
            santiye=self.santiye, baslik='Kalacak CİMER', detay='x',
            **_konum(self.santiye), bildiren_sef=self.sef, atanan_usta=self.usta,
            durum='OPEN', resmi_sure_sonu=timezone.now().date())

        self.client.login(username='usta_sil', password='Sifre12345!')
        self.client.post(reverse('cimer_sil', args=[sikayet.pk]))
        self.assertTrue(CimerSikayet.objects.filter(pk=sikayet.pk).exists())
