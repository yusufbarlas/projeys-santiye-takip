# -*- coding: utf-8 -*-
"""G10a — red işleminin ustanın kanıtlarını korumasi (revizyon turları).

Kendi modülünde: test_kusur_akisi.py 800 satır sınırına dayandığı için değil,
bu ayrı bir iş alanı olduğu için — red/revizyon davranışı kanıt akışından
bağımsız değişir.
"""
from PIL import Image
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from kusur_takip.models import Santiye, SantiyeRolu, Kusur, CimerSikayet
import io
import shutil
import tempfile

from .ortak import _konum


class RedKanitKorumaTest(TestCase):
    """G10a — red işlemi ustanın kanıtlarını SİLMEZ.

    Eskiden 'reddet' `onarim_gorselleri` ve `kontrol_gorselleri` satırlarını
    silip `kapanis_notu`'nu boşaltıyordu: ustanın fotoğrafları geri dönüşsüz
    gidiyor, dosyalar diskte öksüz kalıyordu. Artık her medya satırı `revizyon`
    damgası taşır ve turlar yan yana durur. Kusur ve CİMER ikizdir; ikisi de
    doğrulanır.
    """

    def setUp(self):
        self.gecici_medya = tempfile.mkdtemp()
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_red', 'r@r.com', 'Sifre12345!')
        self.santiye = Santiye.objects.create(name='Red Şantiyesi')

        self.usta = User.objects.create_user('usta_red', password='Sifre12345!')
        prof = self.usta.userprofile
        prof.role = SantiyeRolu.objects.create(
            name='Taşeron Usta', can_upload_completed_image=True, can_view_defects=True)
        prof.santiye = self.santiye
        prof.save()
        prof.santiyeler.add(self.santiye)

        # Kısım şefi: MASTER_CONTROL aşamasında yalnızca o reddedebilir.
        self.kisim_sefi = User.objects.create_user('kisim_red', password='Sifre12345!')
        ksp = self.kisim_sefi.userprofile
        ksp.role = SantiyeRolu.objects.create(name='Kısım Şefi', can_view_defects=True)
        ksp.santiye = self.santiye
        ksp.save()
        ksp.santiyeler.add(self.santiye)

        prof.parent_manager = self.kisim_sefi
        prof.save()

        self.kusur = Kusur.objects.create(
            santiye=self.santiye, title='Sıva', description='x', **_konum(self.santiye),
            created_by=self.admin, assigned_to=self.usta, status='IN_PROGRESS',
        )

    def tearDown(self):
        shutil.rmtree(self.gecici_medya, ignore_errors=True)

    @staticmethod
    def _foto(ad='foto.jpg'):
        img = Image.new('RGB', (320, 240), (100, 100, 100))
        tampon = io.BytesIO()
        img.save(tampon, format='JPEG')
        return SimpleUploadedFile(ad, tampon.getvalue(), content_type='image/jpeg')

    def _usta_bitirir(self, not_metni):
        self.client.login(username='usta_red', password='Sifre12345!')
        self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
            'action': 'complete', 'completed_image': self._foto(), 'kapanis_notu': not_metni,
        })

    def _kisim_sefi_reddeder(self, gerekce='Yeterli değil'):
        self.client.login(username='kisim_red', password='Sifre12345!')
        self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
            'action': 'reject', 'rejection_reason': gerekce,
        })

    def test_red_onarim_gorsellerini_silmez(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._usta_bitirir('İlk deneme')
            self._kisim_sefi_reddeder()
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'IN_PROGRESS')
        self.assertEqual(self.kusur.onarim_gorselleri.count(), 1,
                         'red ustanın fotoğrafını silmemeli')
        self.assertEqual(self.kusur.revizyon_no, 1, 'red tur numarasını artırmalı')

    def test_red_kapanis_notunu_gecmise_kopyalar(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._usta_bitirir('Boya iki kat atıldı')
            self._kisim_sefi_reddeder('Kenarlar eksik')
        kayit = self.kusur.history.filter(new_status='IN_PROGRESS').first()
        self.assertEqual(kayit.kapanis_notu, 'Boya iki kat atıldı',
                         'o turun kapanış notu geçmişte saklanmalı')
        self.assertEqual(kayit.rejection_reason, 'Kenarlar eksik')
        self.assertEqual(kayit.revizyon, 0, 'red, biten turun numarasıyla kaydedilmeli')

    def test_ikinci_tur_ilk_turu_ezmez(self):
        """İki tur üst üste: dört değil iki ayrı tur, hiçbiri kaybolmamış olmalı."""
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._usta_bitirir('İlk deneme')
            self._kisim_sefi_reddeder()
            self._usta_bitirir('İkinci deneme')
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.onarim_gorselleri.count(), 2,
                         'iki turun da fotoğrafı durmalı')
        turlar = sorted(g.revizyon for g in self.kusur.onarim_gorselleri.all())
        self.assertEqual(turlar, [0, 1], 'her medya kendi turuyla damgalanmalı')
        self.assertEqual(self.kusur.kapanis_notu, 'İkinci deneme')

    def test_detay_ekrani_turlari_ayirir(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._usta_bitirir('İlk deneme')
            self._kisim_sefi_reddeder('Olmamış')
            self._usta_bitirir('İkinci deneme')
            self.client.login(username='kisim_red', password='Sifre12345!')
            r = self.client.get(reverse('kusur_detay', args=[self.kusur.pk]))
        self.assertEqual(len(r.context['onarim_guncel']), 1,
                         'galeride yalnızca güncel tur görünmeli')
        onceki = r.context['onceki_turlar']
        self.assertEqual(len(onceki), 1)
        self.assertEqual(onceki[0]['no'], 1, 'kullanıcıya 1. deneme diye gösterilmeli')
        self.assertEqual(onceki[0]['kapanis_notu'], 'İlk deneme')
        self.assertEqual(onceki[0]['red_gerekcesi'], 'Olmamış')

    def test_cimer_ikizi_de_kanit_silmez(self):
        sikayet = CimerSikayet.objects.create(
            santiye=self.santiye, baslik='CİMER-red', detay='x', **_konum(self.santiye),
            bildiren_sef=self.admin, atanan_usta=self.usta, durum='IN_PROGRESS',
            resmi_sure_sonu=timezone.now().date(),
        )
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self.client.login(username='usta_red', password='Sifre12345!')
            self.client.post(reverse('cimer_durum_guncelle', args=[sikayet.pk]), {
                'action': 'complete', 'completed_image': self._foto(),
                'kapanis_notu': 'CİMER ilk deneme',
            })
            self.client.login(username='admin_red', password='Sifre12345!')
            self.client.post(reverse('cimer_durum_guncelle', args=[sikayet.pk]), {
                'action': 'reject', 'rejection_reason': 'Eksik',
            })
        sikayet.refresh_from_db()
        self.assertEqual(sikayet.durum, 'IN_PROGRESS')
        self.assertEqual(sikayet.onarim_gorselleri.count(), 1,
                         'CİMER ikizinde de kanıt silinmemeli')
        self.assertEqual(sikayet.revizyon_no, 1)
        kayit = sikayet.history.filter(new_status='IN_PROGRESS').first()
        self.assertEqual(kayit.kapanis_notu, 'CİMER ilk deneme')
