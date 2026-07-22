# -*- coding: utf-8 -*-
"""G7 — saha çalışanının (usta/personel) sade paneli ve dışa aktarma yasağı.

Dışa aktarma yalnızca ŞABLONDA gizlenmez, view'ın kendisi de reddeder: gizli
buton adresi elle yazılabilir. Panelde görünmeyen veriyi dosya olarak
indirebilmek bu projede yaşanmış bir hata sınıfıdır.
"""
from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.urls import reverse
from kusur_takip.models import Santiye, SantiyeRolu, Kusur

from .ortak import _konum


class UstaEkraniTest(TestCase):

    def setUp(self):
        self.client = Client()
        self.santiye = Santiye.objects.create(name='G7 Şantiyesi')

        # Saha çalışanı: tümünü görme yetkisi YOK, kısım şefi DEĞİL
        self.usta = User.objects.create_user('usta_g7', password='Sifre12345!')
        up = self.usta.userprofile
        up.role = SantiyeRolu.objects.create(
            name='Taşeron Usta', can_upload_completed_image=True, can_view_defects=True)
        up.santiye = self.santiye
        up.save()
        up.santiyeler.add(self.santiye)

        # Şantiye şefi: tümünü görür, dışa aktarabilir
        self.sef = User.objects.create_user('sef_g7', password='Sifre12345!')
        sp = self.sef.userprofile
        sp.role = SantiyeRolu.objects.create(
            name='Şantiye Şefi', can_view_defects=True, can_view_all_defects=True)
        sp.santiye = self.santiye
        sp.save()
        sp.santiyeler.add(self.santiye)

        Kusur.objects.create(
            santiye=self.santiye, title='G7 kusuru', description='x', **_konum(self.santiye),
            created_by=self.sef, assigned_to=self.usta, status='OPEN',
        )

    # --- PANEL SADELEŞMESİ ---

    def test_ustanin_paneli_sade(self):
        self.client.login(username='usta_g7', password='Sifre12345!')
        r = self.client.get(reverse('dashboard'))
        self.assertTrue(r.context['sade_ekran'])
        self.assertFalse(r.context['disa_aktarabilir'])
        # Sınıf adlarına DEĞİL görünen metne bakılır: `.cimer-serit` şablonun
        # kendi <style> bloğunda CSS olarak da geçiyor, sınıf adı arayan bir
        # kontrol blok gizlenmiş olsa bile eşleşir (bu test bir kez öyle yanıldı).
        icerik = r.content.decode()
        self.assertNotIn('Toplam Kusur', icerik, 'metrik kartları gizlenmeli')
        self.assertNotIn('Tümünü gör', icerik, 'CİMER sayaç şeridi gizlenmeli')
        self.assertNotIn('filter-title', icerik, 'ada/durum filtreleri gizlenmeli')

    def test_ustanin_kendi_isi_listede_kalir(self):
        """Sadeleşme işleri gizlemez: bildirimi kaçıran usta işini panelde bulmalı."""
        self.client.login(username='usta_g7', password='Sifre12345!')
        r = self.client.get(reverse('dashboard'))
        self.assertContains(r, 'G7 kusuru')

    def test_sefin_paneli_sade_degil(self):
        self.client.login(username='sef_g7', password='Sifre12345!')
        r = self.client.get(reverse('dashboard'))
        self.assertFalse(r.context['sade_ekran'])
        self.assertTrue(r.context['disa_aktarabilir'])
        self.assertContains(r, 'metrics-grid')

    # --- DIŞA AKTARMA SUNUCUDA KAPALI (asıl koruma) ---

    def test_usta_disa_aktarim_adreslerine_elle_giremez(self):
        """Buton gizli diye yetmez; adres elle yazıldığında da reddedilmeli."""
        self.client.login(username='usta_g7', password='Sifre12345!')
        for ad in ('kusur_export_csv', 'is_arsivi_excel', 'is_arsivi_pdf'):
            r = self.client.get(reverse(ad))
            self.assertEqual(r.status_code, 403, f"{ad} ustaya kapalı olmalı")

    def test_usta_yazdirma_ekranlarina_giremez(self):
        self.client.login(username='usta_g7', password='Sifre12345!')
        for ad in ('kusur_rapor', 'is_arsivi_yazdir'):
            r = self.client.get(reverse(ad))
            self.assertEqual(r.status_code, 302, f"{ad} ustayı panele döndürmeli")

    def test_sef_disa_aktarabilir(self):
        self.client.login(username='sef_g7', password='Sifre12345!')
        for ad in ('kusur_export_csv', 'is_arsivi_excel'):
            r = self.client.get(reverse(ad))
            self.assertEqual(r.status_code, 200, f"{ad} şefe açık olmalı")
