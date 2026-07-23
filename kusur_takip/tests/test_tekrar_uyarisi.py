# -*- coding: utf-8 -*-
"""G8 — aynı ada/blok/daire/mahal'e tekrar kayıt açarken uyarı.

UYARIR, ENGELLEMEZ (kullanıcı kararı): ilk gönderim uyarı ekranını basar,
"Yine de kaydet" ikinci gönderimi `tekrar_onay` ile yapar ve kayıt açılır.
Kapsam: aynı konumdaki TÜM kayıtlar, KAPANANLAR DAHİL.
"""
from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from kusur_takip.models import Santiye, SantiyeRolu, Kusur, CimerSikayet

from .ortak import _konum


class TekrarUyarisiTest(TestCase):

    def setUp(self):
        self.client = Client()
        self.santiye = Santiye.objects.create(name='G8 Şantiyesi')

        self.sef = User.objects.create_user('sef_g8', password='Sifre12345!')
        sp = self.sef.userprofile
        sp.role = SantiyeRolu.objects.create(
            name='Şantiye Şefi', can_view_defects=True, can_view_all_defects=True,
            can_create_defect=True, can_manage_team=True)
        sp.santiye = self.santiye
        sp.save()
        sp.santiyeler.add(self.santiye)

        self.usta = User.objects.create_user('usta_g8', password='Sifre12345!')
        up = self.usta.userprofile
        up.role = SantiyeRolu.objects.create(
            name='Taşeron Usta', can_view_defects=True, can_upload_completed_image=True)
        up.santiye = self.santiye
        up.save()
        up.santiyeler.add(self.santiye)

        self.konum = _konum(self.santiye)
        self.client.login(username='sef_g8', password='Sifre12345!')

    def _gonderi(self, baslik='Yeni kusur', **ekstra):
        veri = {
            'title': baslik, 'description': 'x', 'santiye': self.santiye.pk,
            'atanan_ustalar': [self.usta.pk],   # G9: çoklu usta (kusur_ekle + gorev_ata ortak)
            **{ad: nesne.pk for ad, nesne in self.konum.items()},
        }
        veri.update(ekstra)
        return veri

    def _mevcut_kusur(self, baslik='Önceki kusur', status='OPEN'):
        return Kusur.objects.create(
            santiye=self.santiye, title=baslik, description='x', **self.konum,
            created_by=self.sef, assigned_to=self.usta, status=status)

    # --- UYARI ---

    def test_bos_konumda_uyari_yok_kayit_acilir(self):
        r = self.client.post(reverse('kusur_ekle'), self._gonderi())
        self.assertEqual(r.status_code, 302, 'uyarı olmadan doğrudan kaydedilmeli')
        self.assertEqual(Kusur.objects.filter(title='Yeni kusur').count(), 1)

    def test_ayni_konumda_uyari_cikar_ve_kayit_acilmaz(self):
        self._mevcut_kusur()
        r = self.client.post(reverse('kusur_ekle'), self._gonderi())

        self.assertEqual(r.status_code, 200, 'uyarı için aynı sayfa basılmalı')
        self.assertTrue(r.context['tekrar_kayitlari'])
        self.assertContains(r, 'Önceki kusur')
        self.assertContains(r, 'Yine de kaydet')
        self.assertFalse(Kusur.objects.filter(title='Yeni kusur').exists(),
                         'uyarı aşamasında kayıt açılmamalı')

    def test_kapanmis_kayit_da_uyariya_girer(self):
        """Kullanıcı kararı: kapsam kapananlar DAHİL."""
        self._mevcut_kusur('Kapanmis kusur', status='CLOSED')
        r = self.client.post(reverse('kusur_ekle'), self._gonderi())

        self.assertTrue(r.context['tekrar_kayitlari'])
        self.assertContains(r, 'Kapanmis kusur')

    def test_cimer_kaydi_da_uyariya_girer(self):
        CimerSikayet.objects.create(
            santiye=self.santiye, baslik='Onceki CIMER', detay='x', **self.konum,
            bildiren_sef=self.sef, atanan_usta=self.usta, durum='OPEN',
            resmi_sure_sonu=timezone.now().date())
        r = self.client.post(reverse('kusur_ekle'), self._gonderi())

        self.assertContains(r, 'Onceki CIMER')

    # --- ENGELLEMEZ ---

    def test_onaydan_sonra_kayit_acilir(self):
        self._mevcut_kusur()
        r = self.client.post(reverse('kusur_ekle'), self._gonderi(tekrar_onay='1'))

        self.assertEqual(r.status_code, 302, 'onaylandıysa kayıt açılmalı')
        self.assertEqual(Kusur.objects.filter(title='Yeni kusur').count(), 1)

    # --- BAŞKA KONUM ETKİLENMEZ ---

    def test_farkli_mahalde_uyari_yok(self):
        from kusur_takip.models import Mahal
        self._mevcut_kusur()
        baska_mahal = Mahal.objects.create(santiye=self.santiye, ad='Banyo')

        r = self.client.post(reverse('kusur_ekle'),
                             self._gonderi(mahal=baska_mahal.pk))
        self.assertEqual(r.status_code, 302, 'farklı mahal — uyarı çıkmamalı')

    # --- GÖREV ATAMA DA UYARIR ---

    def test_gorev_atamada_da_uyarir(self):
        self._mevcut_kusur()
        # GorevAtaForm'da `santiye` ZORUNLUDUR (kusur_ekle'den farkı) — çıkarılırsa
        # form doğrulamada takılır ve uyarıya hiç gelinmez.
        r = self.client.post(reverse('gorev_ata'), self._gonderi(baslik='Yeni görev'))

        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context['tekrar_kayitlari'])
        self.assertFalse(Kusur.objects.filter(title='Yeni görev').exists())

    def test_gorev_atamada_onaydan_sonra_acilir(self):
        self._mevcut_kusur()
        r = self.client.post(reverse('gorev_ata'),
                             self._gonderi(baslik='Yeni görev', tekrar_onay='1'))

        self.assertEqual(r.status_code, 302)
        self.assertEqual(Kusur.objects.filter(title='Yeni görev').count(), 1)

    # --- GÖRÜNÜRLÜK ---

    def test_goremedigi_kayit_uyarida_sizmaz(self):
        """Uyarı, kullanıcının panelde göremediği bir kaydın varlığını açık etmemeli."""
        self._mevcut_kusur('Gizli kusur')

        self.client.login(username='usta_g8', password='Sifre12345!')
        baskasinin = Kusur.objects.get(title='Gizli kusur')
        baskasinin.assigned_to = self.sef   # usta artık bu kaydı görmüyor
        baskasinin.save()

        from kusur_takip.views.ortak import ayni_konum_kayitlari

        class SahteForm:
            cleaned_data = self.konum

        self.assertEqual(ayni_konum_kayitlari(SahteForm(), self.usta), [],
                         'görünmeyen kayıt uyarıda listelenmemeli')
