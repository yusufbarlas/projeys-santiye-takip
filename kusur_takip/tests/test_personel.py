# -*- coding: utf-8 -*-
"""Personel ayrılma/iade arşivi ve atama süreleri.

Personel SİLİNMEZ, ayrılır — iş geçmişi korunur."""
from datetime import timedelta
from django.contrib.auth.models import User
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from kusur_takip.models import Santiye, SantiyeRolu, Kusur, Puantaj, AyrilanPersonel, AtamaSuresi
from openpyxl import load_workbook
import io

from .ortak import _konum, _usta_rol


class AyrilanPersonelTest(TestCase):
    """İşten ayrılma: hesap kapanır, kişi giremez, iş geçmişi korunur."""

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_a', 'a@a.com', 'Sifre12345!')
        self.client.login(username='admin_a', password='Sifre12345!')

        self.santiye = Santiye.objects.create(name='A Şantiyesi')
        self.usta_rol = SantiyeRolu.objects.create(name='Taşeron Usta', can_upload_completed_image=True)

        self.ali = User.objects.create_user('ali_a', password='Sifre12345!', first_name='Ali', last_name='Usta')
        prof = self.ali.userprofile
        prof.role = self.usta_rol
        prof.telefon = '0532 111 22 33'
        prof.santiye = self.santiye
        prof.save()
        prof.santiyeler.add(self.santiye)

        self.kusur = Kusur.objects.create(
            santiye=self.santiye, title='Boya eksik', description='x', **_konum(), created_by=self.admin, assigned_to=self.ali, status='OPEN',
        )
        self.puantaj = Puantaj.objects.create(
            usta=self.ali, santiye=self.santiye, giris=timezone.now(), durum='ACTIVE',
        )

    def _ayir(self, neden='ISTIFA', aciklama='Memleketine döndü'):
        return self.client.post(
            reverse('personel_ayril', args=[self.ali.pk]),
            {'neden': neden, 'aciklama': aciklama, 'onay': 'on'},
        )

    def test_ayrilan_kisi_giris_yapamaz_ama_hesabi_silinmez(self):
        self._ayir()

        self.ali.refresh_from_db()
        self.assertFalse(self.ali.is_active)
        self.assertTrue(User.objects.filter(username='ali_a').exists())
        self.assertFalse(Client().login(username='ali_a', password='Sifre12345!'))

    def test_ayrilinca_is_gecmisi_korunur(self):
        self._ayir()

        # Bu, gerçek User.delete() yerine arşivleme seçmemizin asıl sebebi:
        # Kusur.assigned_to CASCADE olduğu için silme, iş geçmişini de yok ederdi.
        self.assertTrue(Kusur.objects.filter(pk=self.kusur.pk).exists())
        self.assertTrue(Puantaj.objects.filter(pk=self.puantaj.pk).exists())

    def test_ayrilinca_santiye_baglari_kopar(self):
        self._ayir()

        self.ali.refresh_from_db()
        self.assertEqual(self.ali.userprofile.santiye_ids, set())

    def test_acik_mesai_otomatik_paydos_edilir(self):
        self._ayir()

        self.puantaj.refresh_from_db()
        self.assertEqual(self.puantaj.durum, 'PENDING')
        self.assertIsNotNone(self.puantaj.cikis)

    def test_arsivde_kimlik_ve_neden_bilgisi_saklanir(self):
        self._ayir(neden='CIKARILDI', aciklama='Devamsızlık')

        kayit = AyrilanPersonel.objects.get(kullanici_adi='ali_a')
        self.assertEqual(kayit.ad_soyad, 'Ali Usta')
        self.assertEqual(kayit.telefon, '0532 111 22 33')
        self.assertEqual(kayit.rol_adi, 'Taşeron Usta')
        self.assertEqual(kayit.santiyeler_str, 'A Şantiyesi')
        self.assertEqual(kayit.neden, 'CIKARILDI')
        self.assertEqual(kayit.aciklama, 'Devamsızlık')
        self.assertEqual(kayit.islemi_yapan, self.admin)

    def test_onaysiz_ayrilma_islemi_yapilmaz(self):
        self.client.post(reverse('personel_ayril', args=[self.ali.pk]), {'neden': 'ISTIFA'})

        self.ali.refresh_from_db()
        self.assertTrue(self.ali.is_active)

    def test_eski_sil_rotasi_artik_silmez(self):
        self.client.post(reverse('ekip_sil', args=[self.ali.pk]))

        self.ali.refresh_from_db()
        self.assertTrue(User.objects.filter(username='ali_a').exists())
        self.assertTrue(self.ali.is_active, "sadece yönlendirmeli, kapatmamalı")

    def test_ise_iade_hesabi_yeniden_acar(self):
        self._ayir()
        kayit = AyrilanPersonel.objects.get(kullanici_adi='ali_a')

        self.client.post(reverse('personel_iade', args=[kayit.pk]))

        self.ali.refresh_from_db()
        self.assertTrue(self.ali.is_active)
        self.assertFalse(AyrilanPersonel.objects.filter(pk=kayit.pk).exists())
        self.assertTrue(Client().login(username='ali_a', password='Sifre12345!'))

    def test_admin_olmayan_baskasini_isten_cikaramaz(self):
        veli = User.objects.create_user('veli_a', password='Sifre12345!')
        c = Client()
        c.login(username='ali_a', password='Sifre12345!')

        c.post(reverse('personel_ayril', args=[veli.pk]), {'neden': 'ISTIFA', 'onay': 'on'})

        veli.refresh_from_db()
        self.assertTrue(veli.is_active)



class AyrilanRaporTest(TestCase):
    """Ayrılan personelin Excel (.xlsx) ve PDF dosyası."""

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_r', 'a@a.com', 'Sifre12345!')
        self.client.login(username='admin_r', password='Sifre12345!')

        self.santiye = Santiye.objects.create(name='Kayaşehir Şantiyesi')
        self.ali = User.objects.create_user('ali_r', password='Sifre12345!', first_name='Ali', last_name='Uğurlu')
        prof = self.ali.userprofile
        prof.role = _usta_rol()
        prof.telefon = '0532 111 22 33'
        prof.santiye = self.santiye
        prof.save()
        prof.santiyeler.add(self.santiye)

        Kusur.objects.create(santiye=self.santiye, title='Boya eksiği', description='Salon', **_konum(), created_by=self.admin, assigned_to=self.ali, status='CLOSED')
        giris = timezone.now() - timedelta(hours=8)
        Puantaj.objects.create(usta=self.ali, santiye=self.santiye, giris=giris,
                               cikis=giris + timedelta(hours=8), durum='APPROVED')

        self.client.post(reverse('personel_ayril', args=[self.ali.pk]),
                         {'neden': 'ISTIFA', 'aciklama': 'Memleketine döndü', 'onay': 'on'})
        self.kayit = AyrilanPersonel.objects.get(kullanici_adi='ali_r')

    def test_excel_uc_sekmeli_ve_turkce_bozulmuyor(self):
        r = self.client.get(reverse('ayrilan_excel', args=[self.kayit.pk]))

        self.assertEqual(r.status_code, 200)
        self.assertIn('spreadsheetml', r['Content-Type'])
        wb = load_workbook(io.BytesIO(b''.join(r)))
        self.assertEqual(wb.sheetnames, ['Künye', 'Puantaj', 'Yaptığı İşler'])

        kunye = {row[0]: row[1] for row in wb['Künye'].iter_rows(min_row=2, values_only=True) if row[0]}
        self.assertEqual(kunye['Ad Soyad'], 'Ali Uğurlu')
        self.assertEqual(kunye['Telefon'], '0532 111 22 33')
        self.assertEqual(kunye['Ayrılma Nedeni'], 'İstifa Etti')
        self.assertEqual(kunye['Kapatılan İş'], 1)

    def test_excel_puantaj_ve_is_sekmeleri_dolu(self):
        r = self.client.get(reverse('ayrilan_excel', args=[self.kayit.pk]))
        wb = load_workbook(io.BytesIO(b''.join(r)))

        self.assertEqual(len(list(wb['Puantaj'].iter_rows(min_row=2, values_only=True))), 1)
        self.assertEqual(len(list(wb['Yaptığı İşler'].iter_rows(min_row=2, values_only=True))), 1)

    def test_pdf_uretiliyor_ve_turkce_font_gomulu(self):
        r = self.client.get(reverse('ayrilan_pdf', args=[self.kayit.pk]))
        pdf = b''.join(r)

        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertEqual(pdf[:5], b'%PDF-')
        # Standart Helvetica Türkçe basamaz; gömülü TTF şart
        self.assertIn(b'Vera', pdf)

    def test_admin_olmayan_rapor_indiremez(self):
        self.ali.is_active = True
        self.ali.save()
        c = Client()
        c.login(username='ali_r', password='Sifre12345!')

        self.assertEqual(c.get(reverse('ayrilan_excel', args=[self.kayit.pk])).status_code, 403)
        self.assertEqual(c.get(reverse('ayrilan_pdf', args=[self.kayit.pk])).status_code, 403)



class AtamaSuresiTest(TestCase):
    """Süreli atama: süre dolunca kişi otomatik çıkarılmaz, yönetici onayına düşer."""

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_t2', 'a@a.com', 'Sifre12345!')
        self.client.login(username='admin_t2', password='Sifre12345!')

        self.a = Santiye.objects.create(name='A Şantiyesi')
        self.b = Santiye.objects.create(name='B Şantiyesi')
        self.bugun = timezone.localdate()

        self.ali = User.objects.create_user('ali_t2', password='Sifre12345!')
        prof = self.ali.userprofile
        prof.role = _usta_rol()
        prof.santiye = self.a
        prof.save()
        prof.santiyeler.add(self.a)

    def _ata(self, gun):
        self.client.post(reverse('santiye_personel_ata', args=[self.b.pk]), {
            'user_id': self.ali.pk,
            'bitis_tarihi': (self.bugun + timedelta(days=gun)).isoformat(),
        })
        return AtamaSuresi.objects.get(user=self.ali, santiye=self.b)

    def test_bitis_tarihiyle_atama_kaydediliyor(self):
        atama = self._ata(10)

        self.assertEqual(atama.bitis_tarihi, self.bugun + timedelta(days=10))
        self.assertFalse(atama.doldu)
        self.assertIn(self.b.id, self.ali.userprofile.santiye_ids)

    def test_sure_dolunca_kisi_otomatik_cikarilmaz(self):
        atama = self._ata(-3)  # zaten dolmuş

        self.client.get(reverse('atama_sureleri'))

        self.ali.refresh_from_db()
        self.assertIn(self.b.id, self.ali.userprofile.santiye_ids, "otomatik çıkarılmamalı")
        self.assertTrue(atama.doldu)

    def test_sure_dolunca_yoneticiye_bir_kez_bildirim_gider(self):
        self._ata(-1)

        self.client.get(reverse('atama_sureleri'))
        self.client.get(reverse('atama_sureleri'))  # ikinci kez açıldı

        sayi = self.admin.bildirimler.filter(mesaj__icontains='görev süresi doldu').count()
        self.assertEqual(sayi, 1, "bildirim tekrarlanmamalı")

    def test_kaldir_kisiyi_yalnizca_o_santiyeden_cikarir(self):
        atama = self._ata(-1)

        self.client.post(reverse('atama_suresi_islem', args=[atama.pk]), {'islem': 'kaldir'})

        self.ali.refresh_from_db()
        ids = self.ali.userprofile.santiye_ids
        self.assertNotIn(self.b.id, ids)
        self.assertIn(self.a.id, ids, "diğer şantiyesinden düşmemeli")
        self.assertTrue(self.ali.is_active, "hesabı kapatılmamalı")

    def test_uzat_yeni_tarih_verir(self):
        atama = self._ata(-1)
        yeni = self.bugun + timedelta(days=30)

        self.client.post(reverse('atama_suresi_islem', args=[atama.pk]),
                         {'islem': 'uzat', 'yeni_tarih': yeni.isoformat()})

        atama.refresh_from_db()
        self.assertEqual(atama.bitis_tarihi, yeni)
        self.assertIn(self.b.id, self.ali.userprofile.santiye_ids)

    def test_gecmis_tarihe_uzatma_reddedilir(self):
        atama = self._ata(-1)
        eski = atama.bitis_tarihi

        self.client.post(reverse('atama_suresi_islem', args=[atama.pk]),
                         {'islem': 'uzat', 'yeni_tarih': (self.bugun - timedelta(days=1)).isoformat()})

        atama.refresh_from_db()
        self.assertEqual(atama.bitis_tarihi, eski)

    def test_suresiz_yap_sure_kaydini_kaldirir(self):
        atama = self._ata(-1)

        self.client.post(reverse('atama_suresi_islem', args=[atama.pk]), {'islem': 'suresiz'})

        self.assertFalse(AtamaSuresi.objects.filter(pk=atama.pk).exists())
        self.assertIn(self.b.id, self.ali.userprofile.santiye_ids)

    def test_admin_olmayan_atama_suresi_islemi_yapamaz(self):
        atama = self._ata(-1)
        c = Client()
        c.login(username='ali_t2', password='Sifre12345!')

        r = c.post(reverse('atama_suresi_islem', args=[atama.pk]), {'islem': 'kaldir'})

        self.assertEqual(r.status_code, 403)
        self.ali.refresh_from_db()
        self.assertIn(self.b.id, self.ali.userprofile.santiye_ids)


class SifreSifirlamaTest(TestCase):
    """Admin ve Şantiye Şefi, bir personelin şifresini ESKİ ŞİFRE SORMADAN
    sıfırlayabilir (usta unutmuş olabilir). Boş bırakılırsa şifre değişmez."""

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_ss', 'a@a.com', 'Sifre12345!')
        self.sef_rol = SantiyeRolu.objects.create(name='Şantiye Şefi', can_manage_team=True)
        self.usta_rol = SantiyeRolu.objects.create(name='Taşeron Usta', can_upload_completed_image=True)
        self.santiye = Santiye.objects.create(name='SS Şantiyesi')

        self.sef = User.objects.create_user('sef_ss', password='Sifre12345!')
        self.sef.userprofile.role = self.sef_rol
        self.sef.userprofile.santiye = self.santiye
        self.sef.userprofile.save()
        self.sef.userprofile.santiyeler.add(self.santiye)
        self.santiye.sefler.add(self.sef)

        self.usta = User.objects.create_user('usta_ss', password='EskiSifre1!')
        self.usta.userprofile.role = self.usta_rol
        self.usta.userprofile.santiye = self.santiye
        self.usta.userprofile.save()
        self.usta.userprofile.santiyeler.add(self.santiye)

    def _post(self, veri):
        taban = {'username': 'usta_ss', 'first_name': '', 'last_name': '',
                 'email': '', 'role': self.usta_rol.id}
        taban.update(veri)
        return self.client.post(reverse('ekip_duzenle', args=[self.usta.pk]), taban)

    def test_admin_eski_sifre_sormadan_sifreler(self):
        self.client.login(username='admin_ss', password='Sifre12345!')
        r = self._post({'password': 'YeniSifre9!', 'santiyeler': [self.santiye.id]})
        self.assertEqual(r.status_code, 302, "başarılı düzenleme listeye yönlenir")
        # Yeni şifre çalışır, eski çalışmaz — eski şifre hiç sorulmadı.
        self.assertTrue(Client().login(username='usta_ss', password='YeniSifre9!'))
        self.assertFalse(Client().login(username='usta_ss', password='EskiSifre1!'))

    def test_sef_de_sifreleyebilir(self):
        self.client.login(username='sef_ss', password='Sifre12345!')
        r = self._post({'password': 'SefSifresi9!'})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Client().login(username='usta_ss', password='SefSifresi9!'))

    def test_bos_birakinca_sifre_degismez(self):
        self.client.login(username='admin_ss', password='Sifre12345!')
        r = self._post({'password': '', 'santiyeler': [self.santiye.id]})
        self.assertEqual(r.status_code, 302)
        # Boş bırakıldı: eski şifre hâlâ geçerli olmalı.
        self.assertTrue(Client().login(username='usta_ss', password='EskiSifre1!'))

    def test_cok_kisa_sifre_reddedilir(self):
        self.client.login(username='admin_ss', password='Sifre12345!')
        r = self._post({'password': '123', 'santiyeler': [self.santiye.id]})
        self.assertEqual(r.status_code, 200, "hatalı form yeniden gösterilir (yönlenmez)")
        # Şifre değişmemeli: eski şifre çalışmaya devam eder.
        self.assertTrue(Client().login(username='usta_ss', password='EskiSifre1!'))
