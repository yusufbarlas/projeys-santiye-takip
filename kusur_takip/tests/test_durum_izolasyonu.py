# -*- coding: utf-8 -*-
"""Durum değiştiren görünümlerde ŞANTİYE İZOLASYONU (31 Tem 2026).

Neden ayrı dosya: buradaki testler tek bir soruyu koruyor — *"kullanıcı
ekranda göremediği bir kaydı POST ile değiştirebiliyor mu?"* Kendi iş alanı
olduğu için baştan kendi modülünde açıldı (CLAUDE.md — modül boyutu kuralı).

BULUNAN AÇIK (G11 hazırlığı sırasında, ölçülerek doğrulandı):
`kusur_durum_guncelle` ve ikizi `cimer_durum_guncelle` kaydı `pk` ile
çekiyor ama `can_access_record`'a HİÇ sormuyordu. Detay sayfası (KusurDetayView)
soruyordu — yani kullanıcı kaydı **göremiyor** ama **kapatabiliyordu**.

Alt yetki kontrolleri bunu yakalamıyor çünkü hepsi *"bu kişi bu İŞLEMİ yapabilir
mi"* sorusunu soruyor; *"bu KAYDA erişebilir mi"* ayrı bir sorudur ve tek
merkezde yaşar (views/kapsam.py).

Sınanan somut senaryo: A şantiyesinin şefi, B şantiyesindeki onay bekleyen bir
kusuru `action=approve` ile CLOSED yapıyordu. Düzeltmeden önce bu test
KIRMIZI olur (kayıt gerçekten kapanır), sonra yeşil.
"""
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from django.urls import reverse

from kusur_takip.models import CimerSikayet, Kusur, Santiye, SantiyeRolu

from .ortak import _konum


class DurumGuncellemeIzolasyonTest(TestCase):
    """Başka şantiyenin kaydına POST atan kullanıcı 403 almalı."""

    def setUp(self):
        self.sef_rolu = SantiyeRolu.objects.create(
            name='Şantiye Şefi', can_close_defect=True, can_view_all_defects=True,
            can_reject_defect=True)
        self.usta_rolu = SantiyeRolu.objects.create(
            name='Taşeron Usta', can_upload_completed_image=True)

        self.santiye_a = Santiye.objects.create(name='A Şantiyesi')
        self.santiye_b = Santiye.objects.create(name='B Şantiyesi')

        self.sef_a = self._kullanici('sef_a', self.sef_rolu, self.santiye_a)
        self.usta_b = self._kullanici('usta_b', self.usta_rolu, self.santiye_b)

        # B şantiyesinde, şef onayı bekleyen bir kusur
        self.kusur_b = Kusur.objects.create(
            title='B şantiyesinin kusuru', description='x',
            santiye=self.santiye_b, **_konum(self.santiye_b),
            created_by=self.usta_b, assigned_to=self.usta_b,
            status='AWAITING_APPROVAL')

        self.cimer_b = CimerSikayet.objects.create(
            baslik='B şantiyesinin şikayeti', detay='x',
            santiye=self.santiye_b, **_konum(self.santiye_b),
            bildiren_sef=self.usta_b, atanan_usta=self.usta_b,
            durum='AWAITING_APPROVAL',
            resmi_sure_sonu=timezone.now().date())

    def _kullanici(self, ad, rol, santiye):
        u = User.objects.create_user(ad, password='parola123')
        p = u.userprofile
        p.role = rol
        p.santiye = santiye
        p.save()
        p.santiyeler.add(santiye)
        return u

    # --- kusur ------------------------------------------------------------
    def test_baska_santiyenin_sefi_kusuru_KAPATAMAZ(self):
        """⚠️ Açığın ta kendisi. Kırmızıysa şef başka şantiyenin işini kapatıyor."""
        self.client.login(username='sef_a', password='parola123')
        cevap = self.client.post(
            reverse('kusur_durum_guncelle', args=[self.kusur_b.pk]),
            {'action': 'approve'})

        self.assertEqual(cevap.status_code, 403,
                         "Başka şantiyenin kaydına POST 403 dönmeli.")
        self.kusur_b.refresh_from_db()
        self.assertEqual(
            self.kusur_b.status, 'AWAITING_APPROVAL',
            "Kusur kapandı! A şantiyesinin şefi B'nin kaydını değiştirebiliyor.")

    def test_baska_santiyenin_sefi_kusuru_REDDEDEMEZ(self):
        """Red de durum değiştirir; aynı kapıdan geçmeli."""
        self.client.login(username='sef_a', password='parola123')
        cevap = self.client.post(
            reverse('kusur_durum_guncelle', args=[self.kusur_b.pk]),
            {'action': 'reject', 'rejection_reason': 'olmamış'})

        self.assertEqual(cevap.status_code, 403)
        self.kusur_b.refresh_from_db()
        self.assertEqual(self.kusur_b.status, 'AWAITING_APPROVAL')

    # --- CİMER (ikiz) -----------------------------------------------------
    def test_baska_santiyenin_sefi_cimeri_KAPATAMAZ(self):
        """İkiz kuralı: kusurda ne varsa CİMER'de de olmalı."""
        self.client.login(username='sef_a', password='parola123')
        cevap = self.client.post(
            reverse('cimer_durum_guncelle', args=[self.cimer_b.pk]),
            {'action': 'approve'})

        self.assertEqual(cevap.status_code, 403)
        self.cimer_b.refresh_from_db()
        self.assertEqual(self.cimer_b.durum, 'AWAITING_APPROVAL')

    # --- olumlu taraf: kapı fazla kapatmasın -------------------------------
    def test_KENDI_santiyesinin_sefi_kapatabilir(self):
        """⚠️ Bu test olmasa 'her şeye 403 dön' de testleri geçerdi.

        Düzeltmenin gereğinden fazla kapatmadığını kanıtlar: A şantiyesinin
        şefi, A şantiyesindeki kaydı normal şekilde kapatabilmeli.
        """
        kusur_a = Kusur.objects.create(
            title='A şantiyesinin kusuru', description='x',
            santiye=self.santiye_a, **_konum(self.santiye_a),
            created_by=self.sef_a, assigned_to=self.usta_b,
            status='AWAITING_APPROVAL')

        self.client.login(username='sef_a', password='parola123')
        self.client.post(reverse('kusur_durum_guncelle', args=[kusur_a.pk]),
                         {'action': 'approve'})

        kusur_a.refresh_from_db()
        self.assertEqual(kusur_a.status, 'CLOSED',
                         "Kendi şantiyesinin kaydı kapatılamıyor — kapı fazla kapatmış.")
