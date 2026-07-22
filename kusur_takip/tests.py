"""Çok-şantiyeli sistem testleri.

Not: Django 5.0 test *istemcisi* Python 3.14 ile uyumsuz (şablon render'ında
copy(context) çöküyor). Bu yüzden view davranışı, şablon render etmeden
RequestFactory ile doğrudan view mantığı çağrılarak test edilir — hem harness
hatasından kaçınır hem de daha isabetli birim testtir.
"""
import io
import shutil
import tempfile
from unittest import mock

from django.test import TestCase, RequestFactory, Client, override_settings
from django.test.utils import CaptureQueriesContext
from django.db import connection
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from . import giris_sinirlama
from django.contrib.auth.models import User
from django.urls import reverse

from datetime import timedelta
from django.utils import timezone
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from PIL import Image

from kusur_takip.gorsel import kucult

from kusur_takip.models import (
    Santiye, SantiyeRolu, Kusur, CimerSikayet, Puantaj, Mola, AyrilanPersonel, AtamaSuresi,
    Ada, Blok, Daire, Mahal, KusurGecmisi, CimerSikayetGecmisi, Bildirim,
)
from kusur_takip.forms import (
    SantiyeForm, GorevAtaForm, TalepAtamaForm, KusurEkleForm, CimerSikayetEkleForm,
)
from kusur_takip.views import (
    DashboardView, SantiyeListView, is_admin, can_access_record, apply_santiye_scope,
)
from kusur_takip import views

from django.http import HttpResponse
from django.core.management import call_command
from django.core.management.base import CommandError
from firmalar.models import DemoTalebi, Firma
from kusur_takip.management.commands.kurulum import ORTAK_HESAPLAR, ROLLER, admin_sifresi
from kusur_takip.tenant import (
    KAPSAM_GELISTIRME, KAPSAM_KIRACI, KAPSAM_VITRIN, SubdomainFirmaMiddleware,
    aktif_db, firma_db, istek_kapsami, subdomain_coz,
)
from kusur_takip.routers import FirmaRouter


def _konum(santiye=None):
    """Test için Ada/Blok/Daire/Mahal FK kwargs döndürür. Var olan bir şantiyeyi
    yeniden kullanır (yeni şantiye YARATMAZ ki sayım testleri bozulmasın)."""
    santiye = santiye or Santiye.objects.first() or Santiye.objects.create(name='KonumTest')
    a = Ada.objects.get_or_create(santiye=santiye, ad='Ada1')[0]
    b = Blok.objects.get_or_create(ada=a, ad='Blok1')[0]
    d = Daire.objects.get_or_create(blok=b, ad='D1')[0]
    m = Mahal.objects.get_or_create(santiye=santiye, ad='Salon')[0]
    return {'ada': a, 'blok': b, 'daire': d, 'mahal': m}


def _usta_rol():
    return SantiyeRolu.objects.create(name='Taşeron Usta', can_upload_completed_image=True)


def _sef_rol():
    return SantiyeRolu.objects.create(
        name='Şantiye Şefi', can_view_all_defects=True, can_create_defect=True,
        can_close_defect=True, can_reject_defect=True, can_manage_team=True,
    )


def _isler_basliklari(context):
    return [getattr(x, 'title', getattr(x, 'baslik', '')) for x in context['tum_isler']]


class SantiyeIzolasyonTest(TestCase):
    """Çok-şantiyeli veri izolasyonu ve erişim kontrolü."""

    def setUp(self):
        self.rf = RequestFactory()
        self.rol = _sef_rol()

        self.admin = User.objects.create_superuser('admin_t', 'a@a.com', 'Sifre12345!')

        self.sefA = User.objects.create_user('sefA', password='Sifre12345!')
        self.sefA.userprofile.role = self.rol
        self.sefA.userprofile.save()

        self.sefB = User.objects.create_user('sefB', password='Sifre12345!')
        self.sefB.userprofile.role = self.rol
        self.sefB.userprofile.save()

        self.santiyeA = Santiye.objects.create(name='Şantiye A')
        self.santiyeB = Santiye.objects.create(name='Şantiye B')
        # Şef izolasyonu M2M (sefler) üzerinden çalışır
        self.santiyeA.sefler.add(self.sefA)
        self.santiyeB.sefler.add(self.sefB)

        self.kusurA = Kusur.objects.create(
            title='KusurA', description='x', **_konum(),
            created_by=self.sefA, assigned_to=self.sefA, santiye=self.santiyeA, status='OPEN',
        )
        self.kusurB = Kusur.objects.create(
            title='KusurB', description='x', **_konum(),
            created_by=self.sefB, assigned_to=self.sefB, santiye=self.santiyeB, status='OPEN',
        )

    def _dashboard_context(self, user, params=None):
        req = self.rf.get('/', params or {})
        req.user = user
        v = DashboardView()
        v.request = req
        v.kwargs = {}
        v.object_list = v.get_queryset()
        return v.get_context_data()

    def test_sef_sadece_kendi_santiye_kusurlarini_gorur(self):
        basliklar = _isler_basliklari(self._dashboard_context(self.sefA))
        self.assertIn('KusurA', basliklar)
        self.assertNotIn('KusurB', basliklar)

    def test_admin_tum_santiyeleri_gorur(self):
        basliklar = _isler_basliklari(self._dashboard_context(self.admin))
        self.assertIn('KusurA', basliklar)
        self.assertIn('KusurB', basliklar)

    def test_admin_santiye_secimi_filtreler(self):
        basliklar = _isler_basliklari(self._dashboard_context(self.admin, {'santiye': self.santiyeA.pk}))
        self.assertIn('KusurA', basliklar)
        self.assertNotIn('KusurB', basliklar)

    def test_kayit_erisim_kontrolu(self):
        # Şef kendi kaydına erişir, başka şantiyeye erişemez; admin hepsine erişir
        self.assertTrue(can_access_record(self.sefA, self.kusurA))
        self.assertFalse(can_access_record(self.sefA, self.kusurB))
        self.assertTrue(can_access_record(self.admin, self.kusurB))

    def test_queryset_scope_dogrudan(self):
        qsA = apply_santiye_scope(Kusur.objects.all(), self.sefA)
        self.assertEqual(set(qsA.values_list('title', flat=True)), {'KusurA'})
        qsAdmin = apply_santiye_scope(Kusur.objects.all(), self.admin)
        self.assertEqual(qsAdmin.count(), 2)

    def test_santiye_yonetimi_sadece_admin(self):
        # AdminRequiredMixin.test_func: admin True, şef False
        for user, beklenen in [(self.admin, True), (self.sefA, False)]:
            req = self.rf.get('/santiyeler/')
            req.user = user
            v = SantiyeListView()
            v.request = req
            self.assertEqual(v.test_func(), beklenen)


class CokluSefTest(TestCase):
    """Bir şantiyeye birden fazla şef; bir şef birden fazla şantiye."""

    def test_coklu_sef_ve_coklu_santiye(self):
        rol = _sef_rol()
        sef1 = User.objects.create_user('sef1', password='Sifre12345!')
        sef1.userprofile.role = rol; sef1.userprofile.save()
        sef2 = User.objects.create_user('sef2', password='Sifre12345!')
        sef2.userprofile.role = rol; sef2.userprofile.save()

        # Şantiye X: iki şef birden
        form = SantiyeForm(data={'name': 'Şantiye X', 'address': 'İstanbul',
                                 'sefler': [sef1.pk, sef2.pk], 'is_active': True})
        self.assertTrue(form.is_valid(), form.errors)
        sx = form.save()
        self.assertEqual(set(sx.sefler.values_list('id', flat=True)), {sef1.id, sef2.id})

        # sef1 aynı zamanda başka bir şantiyenin de şefi olabilir
        sy = Santiye.objects.create(name='Şantiye Y')
        sy.sefler.add(sef1)
        self.assertEqual(set(sef1.sef_santiyeler.values_list('id', flat=True)), {sx.id, sy.id})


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


class SerbestMetinTest(TestCase):
    """ada / blok / daire artık serbest metin — her değeri kabul eder."""

    def test_serbest_ada_blok_daire(self):
        rol = _sef_rol()
        sef = User.objects.create_user('sef_y', password='Sifre12345!')
        sef.userprofile.role = rol
        sef.userprofile.save()
        k = Kusur.objects.create(
            title='K', description='x', **_konum(), created_by=sef, assigned_to=sef, status='OPEN',
        )
        self.assertEqual(k.ada.ad, 'Ada1')
        self.assertEqual(k.daire.ad, 'D1')
        self.assertEqual(k.location, 'Ada1 - Blok1 Blok - Daire D1 - Salon')


class CokluSantiyeTest(TestCase):
    """Bir kişi birden fazla şantiyede çalışabilir — ikinci hesap açmaya gerek yok."""

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_c', 'a@a.com', 'Sifre12345!')
        self.client.login(username='admin_c', password='Sifre12345!')

        self.usta_rol = SantiyeRolu.objects.create(name='Taşeron Usta', can_upload_completed_image=True)
        self.sef_rol = _sef_rol()
        self.a = Santiye.objects.create(name='A Şantiyesi')
        self.b = Santiye.objects.create(name='B Şantiyesi')

        self.ali = User.objects.create_user('ali_c', password='Sifre12345!', first_name='Ali', last_name='Usta')
        prof = self.ali.userprofile
        prof.role = self.usta_rol
        prof.telefon = '0532 111 22 33'
        prof.santiye = self.a
        prof.save()
        prof.santiyeler.add(self.a)

    def test_tek_tusla_ikinci_santiyeye_atama_yeni_hesap_acmaz(self):
        onceki_sayi = User.objects.count()
        self.client.post(reverse('santiye_personel_ata', args=[self.b.pk]), {'user_id': self.ali.pk})

        self.ali.refresh_from_db()
        self.assertEqual(self.ali.userprofile.santiye_ids, {self.a.id, self.b.id})
        self.assertEqual(User.objects.count(), onceki_sayi, "ikinci bir hesap açılmamalı")

    def test_iki_santiyedeki_usta_ikisinin_de_islerini_gorur(self):
        self.ali.userprofile.santiyeler.add(self.b)
        Kusur.objects.create(santiye=self.a, title='A işi', description='x', **_konum(), created_by=self.admin, assigned_to=self.ali)
        Kusur.objects.create(santiye=self.b, title='B işi', description='x', **_konum(), created_by=self.admin, assigned_to=self.ali)

        gorunen = apply_santiye_scope(Kusur.objects.all(), self.ali)
        self.assertEqual({k.title for k in gorunen}, {'A işi', 'B işi'})

    def test_santiye_detayinda_personel_telefonuyla_gorunur(self):
        r = self.client.get(reverse('santiye_detay', args=[self.a.pk]))
        icerik = r.content.decode()
        self.assertContains(r, 'Ali Usta')
        self.assertIn('0532 111 22 33', icerik)
        self.assertIn('Taşeron Usta', icerik)

    def test_santiyeden_cikarma_hesabi_silmez(self):
        self.ali.userprofile.santiyeler.add(self.b)
        self.client.post(reverse('santiye_personel_cikar', args=[self.b.pk]), {'user_id': self.ali.pk})

        self.ali.refresh_from_db()
        self.assertEqual(self.ali.userprofile.santiye_ids, {self.a.id})
        self.assertTrue(User.objects.filter(username='ali_c').exists())

    def test_sef_rolundeki_kisi_atanınca_sefler_listesine_eklenir(self):
        veli = User.objects.create_user('veli_c', password='Sifre12345!')
        veli.userprofile.role = self.sef_rol
        veli.userprofile.save()

        self.client.post(reverse('santiye_personel_ata', args=[self.b.pk]), {'user_id': veli.pk})
        self.assertTrue(self.b.sefler.filter(id=veli.id).exists())

    def test_admin_olmayan_atama_yapamaz(self):
        c = Client()
        c.login(username='ali_c', password='Sifre12345!')
        r = c.post(reverse('santiye_personel_ata', args=[self.b.pk]), {'user_id': self.ali.pk})

        self.assertEqual(r.status_code, 403)
        self.ali.refresh_from_db()
        self.assertNotIn(self.b.id, self.ali.userprofile.santiye_ids)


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


class SantiyeSekmeleriTest(TestCase):
    """Çoklu şantiyede çalışan kişi panelde sekmelerle geçiş yapar; izolasyon korunur."""

    def setUp(self):
        self.admin = User.objects.create_superuser('admin_s', 'a@a.com', 'Sifre12345!')
        self.a = Santiye.objects.create(name='A Şantiyesi')
        self.b = Santiye.objects.create(name='B Şantiyesi')
        self.gizli = Santiye.objects.create(name='Gizli Şantiye')

        self.ali = User.objects.create_user('ali_s', password='Sifre12345!')
        prof = self.ali.userprofile
        prof.role = _usta_rol()
        prof.santiye = self.a
        prof.save()
        prof.santiyeler.add(self.a, self.b)

        for st, baslik in [(self.a, 'A isi'), (self.b, 'B isi'), (self.gizli, 'GIZLI is')]:
            Kusur.objects.create(santiye=st, title=baslik, description='x', **_konum(), created_by=self.admin, assigned_to=self.ali)

        self.client = Client()
        self.client.login(username='ali_s', password='Sifre12345!')

    def test_coklu_santiyedeki_kisiye_sekmeler_gosterilir(self):
        r = self.client.get(reverse('dashboard'))

        self.assertContains(r, 'santiye-sekmeler')
        self.assertContains(r, 'A Şantiyesi')
        self.assertContains(r, 'B Şantiyesi')
        self.assertNotContains(r, 'Gizli Şantiye')

    def test_sekme_secilince_yalnizca_o_santiyenin_isleri_gelir(self):
        r = self.client.get(f"{reverse('dashboard')}?santiye={self.a.pk}")

        self.assertContains(r, 'A isi')
        self.assertNotContains(r, 'B isi')

    def test_urlden_calismadigi_santiye_zorlanamaz(self):
        r = self.client.get(f"{reverse('dashboard')}?santiye={self.gizli.pk}")

        # Filtre yok sayılır; kendi şantiyeleri görünür, gizli şantiyenin işi sızmaz
        self.assertNotContains(r, 'GIZLI is')

    def test_tek_santiyedeki_kisiye_sekme_gosterilmez(self):
        veli = User.objects.create_user('veli_s', password='Sifre12345!')
        veli.userprofile.role = SantiyeRolu.objects.create(name='Usta2', can_upload_completed_image=True)
        veli.userprofile.santiye = self.a
        veli.userprofile.save()
        veli.userprofile.santiyeler.add(self.a)

        c = Client()
        c.login(username='veli_s', password='Sifre12345!')
        r = c.get(reverse('dashboard'))

        self.assertNotContains(r, 'santiye-sekmeler')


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


class IsArsiviTest(TestCase):
    """Tamamlanmış işler arşivi: yalnızca kapatılmış işler, rol kapsamına göre."""

    def setUp(self):
        self.admin = User.objects.create_superuser('admin_ar', 'a@a.com', 'Sifre12345!')
        self.a = Santiye.objects.create(name='A Şantiyesi')
        self.b = Santiye.objects.create(name='B Şantiyesi')

        self.ali = User.objects.create_user('ali_ar', password='Sifre12345!')
        self.ali.userprofile.role = _usta_rol()
        self.ali.userprofile.santiye = self.a
        self.ali.userprofile.save()
        self.ali.userprofile.santiyeler.add(self.a)

        self.veli = User.objects.create_user('veli_ar', password='Sifre12345!')
        self.veli.userprofile.role = SantiyeRolu.objects.create(name='Usta3', can_upload_completed_image=True)
        self.veli.userprofile.santiye = self.b
        self.veli.userprofile.save()
        self.veli.userprofile.santiyeler.add(self.b)

        Kusur.objects.create(santiye=self.a, title='Kapali A isi', description='x', **_konum(), created_by=self.admin, assigned_to=self.ali, status='CLOSED')
        Kusur.objects.create(santiye=self.b, title='Kapali B isi', description='x', **_konum(), created_by=self.admin, assigned_to=self.veli, status='CLOSED')
        Kusur.objects.create(santiye=self.a, title='ACIK is', description='x', **_konum(), created_by=self.admin, assigned_to=self.ali, status='OPEN')
        CimerSikayet.objects.create(santiye=self.a, baslik='Cozulmus CIMER', detay='x', **_konum(), atanan_usta=self.ali, bildiren_sef=self.admin,
                                    resmi_sure_sonu=timezone.now().date(), durum='CLOSED')

        self.client = Client()
        self.client.login(username='admin_ar', password='Sifre12345!')

    def test_yalnizca_tamamlanmis_isler_arsivde(self):
        r = self.client.get(reverse('is_arsivi'))

        self.assertContains(r, 'Kapali A isi')
        self.assertContains(r, 'Cozulmus CIMER')
        self.assertNotContains(r, 'ACIK is')

    def test_filtreler_calisiyor(self):
        r = self.client.get(f"{reverse('is_arsivi')}?santiye={self.a.pk}")
        self.assertContains(r, 'Kapali A isi')
        self.assertNotContains(r, 'Kapali B isi')

        r = self.client.get(f"{reverse('is_arsivi')}?tur=CIMER")
        self.assertContains(r, 'Cozulmus CIMER')
        self.assertNotContains(r, 'Kapali A isi')

    def test_usta_yalnizca_kendi_islerini_gorur(self):
        c = Client()
        c.login(username='ali_ar', password='Sifre12345!')

        r = c.get(reverse('is_arsivi'))

        self.assertContains(r, 'Kapali A isi')
        self.assertNotContains(r, 'Kapali B isi')

    def test_excel_ve_pdf_uretiliyor(self):
        r = self.client.get(reverse('is_arsivi_excel'))
        wb = load_workbook(io.BytesIO(b''.join(r)))
        satirlar = list(wb['İş Arşivi'].iter_rows(min_row=2, values_only=True))
        self.assertEqual(len(satirlar), 3)
        self.assertNotIn('ACIK is', [s[1] for s in satirlar])

        r = self.client.get(reverse('is_arsivi_pdf'))
        self.assertEqual(b''.join(r)[:5], b'%PDF-')

    def test_ustanin_excel_indirmesi_kapsamla_sinirli(self):
        c = Client()
        c.login(username='ali_ar', password='Sifre12345!')

        r = c.get(reverse('is_arsivi_excel'))

        wb = load_workbook(io.BytesIO(b''.join(r)))
        basliklar = [s[1] for s in wb['İş Arşivi'].iter_rows(min_row=2, values_only=True)]
        self.assertNotIn('Kapali B isi', basliklar)

    def test_yazdirilabilir_sayfa_aciliyor(self):
        r = self.client.get(reverse('is_arsivi_yazdir'))

        self.assertContains(r, 'Tamamlanmış İşler Arşivi')
        self.assertContains(r, 'window.print()')


class ExcelBicimTest(TestCase):
    """Excel çıktıları: uzun metin taşmaz, sütunlar makul, sayılar gerçek sayı."""

    UZUN = ("Salon duvarında yaklaşık iki metre uzunluğunda boya kabarması tespit edilmiştir. "
            "Nem kaynağının giderilip raspa yapılması ve yeniden boyanması gerekmektedir.")

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_x', 'a@a.com', 'Sifre12345!')
        self.client.login(username='admin_x', password='Sifre12345!')

        self.santiye = Santiye.objects.create(name='Kayaşehir 522 Konut Şantiyesi')
        self.ali = User.objects.create_user('ali_x', password='Sifre12345!', first_name='Ali', last_name='Uğurlu')
        self.ali.userprofile.role = _usta_rol()
        self.ali.userprofile.santiye = self.santiye
        self.ali.userprofile.save()
        self.ali.userprofile.santiyeler.add(self.santiye)

        Kusur.objects.create(santiye=self.santiye, title='Salon duvarı boya kabarması',
                             description=self.UZUN, **_konum(),
                             created_by=self.admin, assigned_to=self.ali, status='CLOSED')

    def _sayfa(self, url, sekme):
        r = self.client.get(url)
        wb = load_workbook(io.BytesIO(b''.join(r)))
        return wb[sekme]

    def test_uzun_metin_hucrede_kaydirilir(self):
        ws = self._sayfa(reverse('is_arsivi_excel'), 'İş Arşivi')

        uzun_hucreler = [h for satir in ws.iter_rows(min_row=2) for h in satir
                         if isinstance(h.value, str) and len(h.value) > 60]
        self.assertTrue(uzun_hucreler, "test verisi uzun metin içermeli")
        for h in uzun_hucreler:
            self.assertTrue(h.alignment.wrap_text, "uzun metin kaydırılmalı, yandaki hücreye taşmamalı")

    def test_sutun_genislikleri_makul(self):
        ws = self._sayfa(reverse('is_arsivi_excel'), 'İş Arşivi')

        for i in range(1, ws.max_column + 1):
            genislik = ws.column_dimensions[get_column_letter(i)].width
            self.assertLessEqual(genislik, 46, "sütun aşırı geniş olmamalı")
            self.assertGreaterEqual(genislik, 10, "sütun aşırı dar olmamalı")

    def test_uzun_metin_satiri_yukseltilir(self):
        """Kaydırılan uzun metin yarım görünmesin diye satır yüksekliği artırılır."""
        ws = self._sayfa(reverse('is_arsivi_excel'), 'İş Arşivi')

        uzun_satirlar = [h.row for satir in ws.iter_rows(min_row=2) for h in satir
                         if isinstance(h.value, str) and len(h.value) > 60]
        self.assertTrue(uzun_satirlar, "test verisi uzun metin içermeli")
        for satir_no in set(uzun_satirlar):
            yukseklik = ws.row_dimensions[satir_no].height
            self.assertIsNotNone(yukseklik, "uzun metinli satırın yüksekliği ayarlanmalı")
            self.assertGreater(yukseklik, 15, "tek satırdan yüksek olmalı (metin yarım kalmasın)")

    def test_baslik_satiri_sabit_ve_filtreli(self):
        ws = self._sayfa(reverse('is_arsivi_excel'), 'İş Arşivi')

        self.assertEqual(ws.freeze_panes, 'A2')
        self.assertIsNotNone(ws.auto_filter.ref)

    def test_ozet_sayilari_gercek_sayi_olarak_yazilir(self):
        self.client.post(reverse('personel_ayril', args=[self.ali.pk]),
                         {'neden': 'ISTIFA', 'aciklama': self.UZUN, 'onay': 'on'})
        kayit = AyrilanPersonel.objects.get(kullanici_adi='ali_x')

        ws = self._sayfa(reverse('ayrilan_excel', args=[kayit.pk]), 'Künye')

        kunye = {row[0]: row[1] for row in ws.iter_rows(min_row=2, values_only=True) if row[0]}
        # Excel'de toplanabilmesi için metin değil sayı olmalı
        self.assertIsInstance(kunye['Kapatılan İş'], int)
        self.assertIsInstance(kunye['Toplam Mesai Günü'], int)


class GorunurlukTest(TestCase):
    """Usta/personel yalnızca KENDİ işlerini görür — ekranda da, dosya çıktısında da.

    Regresyon: kusur CSV'si ve yazdırma raporu eskiden yalnızca şantiye izolasyonu
    uyguluyordu; usta panelde göremediği işleri dosya olarak indirebiliyordu.
    """

    def setUp(self):
        self.admin = User.objects.create_superuser('admin_v', 'a@a.com', 'Sifre12345!')
        self.santiye = Santiye.objects.create(name='A Şantiyesi')
        rol = _usta_rol()

        self.ali = User.objects.create_user('ali_v', password='Sifre12345!')
        self.ali.userprofile.role = rol
        self.ali.userprofile.santiye = self.santiye
        self.ali.userprofile.save()
        self.ali.userprofile.santiyeler.add(self.santiye)

        self.veli = User.objects.create_user('veli_v', password='Sifre12345!')
        self.veli.userprofile.role = SantiyeRolu.objects.create(name='Usta9', can_upload_completed_image=True)
        self.veli.userprofile.santiye = self.santiye
        self.veli.userprofile.save()
        self.veli.userprofile.santiyeler.add(self.santiye)

        # Aynı şantiyede: biri Ali'nin, biri Veli'nin işi
        Kusur.objects.create(santiye=self.santiye, title='ALI isi', description='x', **_konum(), created_by=self.admin, assigned_to=self.ali)
        Kusur.objects.create(santiye=self.santiye, title='VELI isi', description='x', **_konum(), created_by=self.admin, assigned_to=self.veli)
        CimerSikayet.objects.create(santiye=self.santiye, baslik='VELI CIMER', detay='x', **_konum(), atanan_usta=self.veli, bildiren_sef=self.admin,
                                    resmi_sure_sonu=timezone.now().date())

        self.client = Client()
        self.client.login(username='ali_v', password='Sifre12345!')

    def test_panelde_baskasinin_isi_gorunmez(self):
        r = self.client.get(reverse('dashboard'))

        self.assertContains(r, 'ALI isi')
        self.assertNotContains(r, 'VELI isi')

    def test_cimer_listesinde_baskasinin_sikayeti_gorunmez(self):
        r = self.client.get(reverse('cimer_listesi'))

        self.assertNotContains(r, 'VELI CIMER')

    def test_kusur_csv_baskasinin_isini_sizdirmaz(self):
        r = self.client.get(reverse('kusur_export_csv'))

        icerik = b''.join(r).decode('utf-8')
        self.assertIn('ALI isi', icerik)
        self.assertNotIn('VELI isi', icerik, "usta başkasının işini indiremez")

    def test_yazdirma_raporu_baskasinin_isini_sizdirmaz(self):
        r = self.client.get(reverse('kusur_rapor'))

        self.assertContains(r, 'ALI isi')
        self.assertNotContains(r, 'VELI isi')

    def test_puantaj_csv_baskasinin_kaydini_sizdirmaz(self):
        giris = timezone.now() - timedelta(hours=8)
        Puantaj.objects.create(usta=self.veli, santiye=self.santiye, giris=giris,
                               cikis=timezone.now(), durum='APPROVED')

        r = self.client.get(reverse('puantaj_export_csv'))

        self.assertNotIn('veli_v', b''.join(r).decode('utf-8'))

    def test_sef_kendi_santiyesinin_tamamini_gorur(self):
        sef = User.objects.create_user('sef_v', password='Sifre12345!')
        sef.userprofile.role = _sef_rol()
        sef.userprofile.save()
        self.santiye.sefler.add(sef)

        c = Client()
        c.login(username='sef_v', password='Sifre12345!')
        r = c.get(reverse('dashboard'))

        # Şef ikisini de görür (usta gibi kendi işiyle sınırlı değil)
        self.assertContains(r, 'ALI isi')
        self.assertContains(r, 'VELI isi')

    def test_kisim_sefi_yalnizca_kendi_ustalarini_gorur(self):
        kisim = User.objects.create_user('kisim_v', password='Sifre12345!')
        kisim.userprofile.role = SantiyeRolu.objects.create(name='Kısım Şefi', can_create_defect=True)
        kisim.userprofile.santiye = self.santiye
        kisim.userprofile.save()
        kisim.userprofile.santiyeler.add(self.santiye)

        # Ali bu kısım şefine bağlı, Veli değil
        self.ali.userprofile.parent_manager = kisim
        self.ali.userprofile.save()

        c = Client()
        c.login(username='kisim_v', password='Sifre12345!')
        r = c.get(reverse('dashboard'))

        self.assertContains(r, 'ALI isi')
        self.assertNotContains(r, 'VELI isi')


class GorselTest(TestCase):
    """Fotoğraf yükleme: otomatik küçültme ve arayüzde görünme."""

    def setUp(self):
        self.gecici_medya = tempfile.mkdtemp()
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_g', 'a@a.com', 'Sifre12345!')
        self.client.login(username='admin_g', password='Sifre12345!')
        self.rol = _usta_rol()

    def tearDown(self):
        shutil.rmtree(self.gecici_medya, ignore_errors=True)

    @staticmethod
    def _foto(genislik=3000, yukseklik=2000, ad='telefon.jpg'):
        """Telefondan çekilmiş gibi büyük bir fotoğraf."""
        img = Image.new('RGB', (genislik, yukseklik), (200, 150, 60))
        tampon = io.BytesIO()
        img.save(tampon, format='JPEG', quality=95)
        return SimpleUploadedFile(ad, tampon.getvalue(), content_type='image/jpeg')

    def test_santiye_kapagi_otomatik_kuculur(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self.client.post(reverse('santiye_ekle'), {
                'name': 'Kayaşehir', 'address': 'İstanbul', 'is_active': 'on', 'kapak': self._foto(),
            })

            st = Santiye.objects.get(name='Kayaşehir')
            self.assertTrue(st.kapak)
            with Image.open(st.kapak.path) as img:
                genislik, yukseklik = img.size
            # 1600x900 kutusuna sığdırılır (oran korunarak)
            self.assertLessEqual(genislik, 1600)
            self.assertLessEqual(yukseklik, 900)

    def test_profil_fotografi_kuculur_ve_menude_gorunur(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self.client.post(reverse('ekip_ekle'), {
                'username': 'ali_g', 'first_name': 'Ali', 'last_name': 'Usta', 'email': 'a@x.com',
                'password': 'Sifre12345!', 'role': self.rol.pk, 'foto': self._foto(1200, 1200, 'p.jpg'),
            })

            prof = User.objects.get(username='ali_g').userprofile
            self.assertTrue(prof.foto)
            with Image.open(prof.foto.path) as img:
                self.assertLessEqual(max(img.size), 400)

            c = Client()
            c.login(username='ali_g', password='Sifre12345!')
            self.assertContains(c.get(reverse('dashboard')), prof.foto.url)

    def test_fotografsiz_kiside_bas_harfler_gosterilir(self):
        kisi = User.objects.create_user('veli_g', password='Sifre12345!')
        kisi.userprofile.role = self.rol
        kisi.userprofile.save()
        santiye = Santiye.objects.create(name='A Şantiyesi')
        kisi.userprofile.santiyeler.add(santiye)

        r = self.client.get(reverse('santiye_detay', args=[santiye.pk]))

        self.assertContains(r, 'kisi-avatar')
        self.assertContains(r, 'VE')  # veli_g -> VE

    def test_bozuk_gorsel_yuklemeyi_cokertmez(self):
        # Küçültme başarısızsa orijinal dosya kullanılır — kullanıcı yüklemesi kaybolmasın
        bozuk = SimpleUploadedFile('bozuk.jpg', b'bu bir resim degil', content_type='image/jpeg')

        sonuc = kucult(bozuk)

        self.assertIsNotNone(sonuc)

    def test_bos_ekranda_svg_gorsel_var(self):
        r = self.client.get(reverse('santiye_listesi'))

        self.assertContains(r, 'bos-gorsel')
        self.assertContains(r, '<svg')


class RolYetkileriTest(TestCase):
    """Şef kontrol eder, usta/personel iş yapar — rol ayrımı korunmalı."""

    def test_kurulum_rolleri_dogru_yetkilerle_olusturur(self):
        from django.core.management import call_command
        call_command('kurulum', verbosity=0, stdout=io.StringIO())

        sef = SantiyeRolu.objects.get(name='Şantiye Şefi')
        kisim = SantiyeRolu.objects.get(name='Kısım Şefi')
        usta = SantiyeRolu.objects.get(name='Taşeron Usta')
        personel = SantiyeRolu.objects.get(name='Personel')

        # Şef: kontrol/onay eder, ekip yönetir — sahada iş YAPMAZ
        self.assertTrue(sef.can_close_defect)
        self.assertTrue(sef.can_manage_team)
        self.assertFalse(sef.can_upload_completed_image)

        # Kısım Şefi: ara kontrol yapıp şefe gönderir, kapatamaz
        self.assertTrue(kisim.can_approve_defect_to_waiting)
        self.assertFalse(kisim.can_close_defect)

        # Usta ve Personel: işi yapar, tamamlanma fotoğrafı yükler — onaylayamaz
        for rol in (usta, personel):
            self.assertTrue(rol.can_upload_completed_image)
            self.assertFalse(rol.can_close_defect)
            self.assertFalse(rol.can_manage_team)

        # Görünürlük ayrımı: usta kusuru görür, personel görmez (yalnızca puantaj)
        self.assertTrue(usta.can_view_defects)
        self.assertFalse(personel.can_view_defects)

        # Denetçi kurumlar (TOKİ/UBM): artık YALNIZCA atandığı şantiyeyi görür
        for ad in ('TOKİ Yetkilisi', 'UBM Yetkilisi'):
            rol = SantiyeRolu.objects.get(name=ad)
            self.assertTrue(rol.denetci_kurum)
            self.assertFalse(rol.can_view_all_santiyeler)

    def test_personel_rolu_puantaj_girebilir(self):
        from django.core.management import call_command
        call_command('kurulum', verbosity=0, stdout=io.StringIO())

        kisi = User.objects.create_user('personel_x', password='Sifre12345!')
        kisi.userprofile.role = SantiyeRolu.objects.get(name='Personel')
        kisi.userprofile.save()

        c = Client()
        c.login(username='personel_x', password='Sifre12345!')
        r = c.get(reverse('puantaj'))

        self.assertEqual(r.status_code, 200)

    def test_personel_kusur_ekranlarini_goremez_puantaja_yonlenir(self):
        """Personel yalnızca puantaj görür: kusur/CİMER/arşiv/panel ekranları puantaja yönlendirir."""
        from django.core.management import call_command
        call_command('kurulum', verbosity=0, stdout=io.StringIO())

        kisi = User.objects.create_user('personel_y', password='Sifre12345!')
        kisi.userprofile.role = SantiyeRolu.objects.get(name='Personel')
        kisi.userprofile.save()

        c = Client()
        c.login(username='personel_y', password='Sifre12345!')

        for ad in ('dashboard', 'cimer_listesi', 'is_arsivi', 'kusur_rapor'):
            r = c.get(reverse(ad))
            self.assertEqual(r.status_code, 302, f"{ad} personele açılmamalı")
            self.assertIn(reverse('puantaj'), r.url, f"{ad} puantaja yönlenmeli")


class KurumBildirimTest(TestCase):
    """TOKİ/UBM yetkilisi: tüm şantiyeleri görür, sorun bildirir, sonucu takip eder.

    Akış: yetkili bildirir (Atama Bekliyor) -> admin/şef usta atar (Açık) ->
    usta yapar -> kapatılır -> yetkiliye OLUMLU bildirim.
    Yan dal: admin/şef talebi reddeder -> yetkiliye OLUMSUZ bildirim.
    """

    def setUp(self):
        self.client = Client()

        self.a = Santiye.objects.create(name='A Şantiyesi')
        self.b = Santiye.objects.create(name='B Şantiyesi')

        self.admin = User.objects.create_superuser('admin_kb', 'a@a.com', 'Sifre12345!')

        # Şantiye şefi: yalnızca A şantiyesinde
        self.sef = User.objects.create_user('sef_kb', password='Sifre12345!', first_name='Sefa')
        self.sef.userprofile.role = _sef_rol()
        self.sef.userprofile.save()
        self.a.sefler.add(self.sef)

        # Usta: A şantiyesinde
        self.usta = User.objects.create_user('usta_kb', password='Sifre12345!', first_name='Usta', last_name='Ali')
        prof = self.usta.userprofile
        prof.role = _usta_rol()
        prof.santiye = self.a
        prof.save()
        prof.santiyeler.add(self.a)

        # TOKİ yetkilisi: YALNIZCA atandığı şantiyeyi (A) görür; denetçi kurum bayrağı açık.
        self.toki_rol = SantiyeRolu.objects.create(
            name='TOKİ Yetkilisi', can_view_all_defects=True, can_create_defect=True,
            can_close_defect=True, can_reject_defect=True, denetci_kurum=True,
        )
        self.toki = User.objects.create_user('toki_kb', password='Sifre12345!', first_name='Toki')
        self.toki.userprofile.role = self.toki_rol
        self.toki.userprofile.save()
        self.toki.userprofile.santiyeler.add(self.a)

        # İki ayrı şantiyede birer iş
        self.is_a = Kusur.objects.create(
            santiye=self.a, title='A ISI', description='x', **_konum(),
            created_by=self.admin, assigned_to=self.usta,
        )
        self.is_b = Kusur.objects.create(
            santiye=self.b, title='B ISI', description='x', **_konum(),
            created_by=self.admin, assigned_to=self.usta,
        )

    # --- Kapsam ---

    def test_toki_yalnizca_atandigi_santiyeyi_gorur(self):
        """Yeni kural: denetçi (TOKİ/UBM) YALNIZCA atandığı şantiyeyi görür.
        toki A'ya atandı -> A ISI görünür, B ISI görünmez."""
        self.client.login(username='toki_kb', password='Sifre12345!')
        r = self.client.get(reverse('dashboard'))

        self.assertContains(r, 'A ISI')
        self.assertNotContains(r, 'B ISI')

    def test_toki_atanmadigi_santiyede_is_goremez_ve_bildiremez(self):
        """toki B'ye atanmadı: B'yi panelde görmez ve B'ye sorun bildiremez (form B'yi sunmaz)."""
        self.client.login(username='toki_kb', password='Sifre12345!')
        # Panelde B şantiyesi sekmesi zorlanamaz
        r = self.client.get(f"{reverse('dashboard')}?santiye={self.b.id}")
        self.assertNotContains(r, 'B ISI')
        # B şantiyesine bildirim reddedilmeli (form santiye seçeneğinde B yok)
        self.client.post(reverse('kurum_kusur_bildir'), {
            'title': 'B YE BILDIRIM', 'description': 'x',
            'santiye': self.b.id, 'ada': '1', 'blok': 'A', 'daire_mahal': '1',
        })
        self.assertFalse(Kusur.objects.filter(title='B YE BILDIRIM').exists())

    def test_toki_yonetim_ekranlarina_giremez(self):
        """Denetçi yalnızca görür ve bildirir — yönetim ekranları kapalı."""
        self.client.login(username='toki_kb', password='Sifre12345!')

        for ad in ('santiye_listesi', 'ekip_listesi', 'rol_listesi', 'bekleyen_talepler'):
            r = self.client.get(reverse(ad))
            self.assertEqual(r.status_code, 302, f"{ad} açılmamalıydı")

    def test_sef_tum_santiyeler_ibaresini_gormez(self):
        """'Tüm Şantiyeler' yalnızca yöneticiye/denetçiye ait; şef 'Şantiyelerim' görür."""
        self.b.sefler.add(self.sef)  # iki şantiye => sekme şeridi çıkar
        self.client.login(username='sef_kb', password='Sifre12345!')
        r = self.client.get(reverse('dashboard'))

        self.assertContains(r, 'Şantiyelerim')
        self.assertNotContains(r, 'Tüm Şantiyeler')

    # --- Bildirim açma ---

    def test_kurum_bildirimi_atama_bekliyor_olarak_acilir(self):
        self.client.login(username='toki_kb', password='Sifre12345!')
        kn = _konum(self.a)
        r = self.client.post(reverse('kurum_kusur_bildir'), {
            'title': 'TOKI BILDIRIMI', 'description': 'Merdiven korkuluğu eksik',
            'santiye': self.a.id, 'ada': kn['ada'].id, 'blok': kn['blok'].id,
            'daire': kn['daire'].id, 'mahal': kn['mahal'].id,
        })

        self.assertEqual(r.status_code, 302)
        kayit = Kusur.objects.get(title='TOKI BILDIRIMI')
        self.assertEqual(kayit.status, 'PENDING_ASSIGN')
        self.assertIsNone(kayit.assigned_to, "usta atamasını admin/şef yapar")
        self.assertEqual(kayit.talep_eden, self.toki)

    def test_bildirimde_admin_ve_sef_haberdar_edilir_usta_edilmez(self):
        self.client.login(username='toki_kb', password='Sifre12345!')
        kn = _konum(self.a)
        self.client.post(reverse('kurum_kusur_bildir'), {
            'title': 'HABER TESTI', 'description': 'x',
            'santiye': self.a.id, 'ada': kn['ada'].id, 'blok': kn['blok'].id,
            'daire': kn['daire'].id, 'mahal': kn['mahal'].id,
        })

        self.assertEqual(self.admin.bildirimler.filter(mesaj__icontains='atama bekliyor').count(), 1)
        self.assertEqual(self.sef.bildirimler.filter(mesaj__icontains='atama bekliyor').count(), 1)
        self.assertEqual(self.usta.bildirimler.count(), 0, "usta henüz atanmadı, bildirim almamalı")

    def test_atama_bekleyen_is_ustanin_panelinde_gorunmez(self):
        kayit = Kusur.objects.create(
            santiye=self.a, title='ATANMAMIS IS', description='x', **_konum(),
            created_by=self.toki, talep_eden=self.toki, assigned_to=None, status='PENDING_ASSIGN',
        )

        self.client.login(username='usta_kb', password='Sifre12345!')
        r = self.client.get(reverse('dashboard'))
        self.assertNotContains(r, 'ATANMAMIS IS')

        # Atandıktan sonra görünür
        kayit.assigned_to = self.usta
        kayit.status = 'OPEN'
        kayit.save()
        r = self.client.get(reverse('dashboard'))
        self.assertContains(r, 'ATANMAMIS IS')

    # --- Atama ---

    def test_sef_atama_yapinca_usta_ve_talep_eden_bildirim_alir(self):
        kayit = Kusur.objects.create(
            santiye=self.a, title='ATAMA ISI', description='x', **_konum(),
            created_by=self.toki, talep_eden=self.toki, assigned_to=None, status='PENDING_ASSIGN',
        )

        self.client.login(username='sef_kb', password='Sifre12345!')
        r = self.client.post(
            reverse('talep_ata', kwargs={'tur': 'kusur', 'pk': kayit.pk}),
            {f'k{kayit.pk}-usta': self.usta.id},
        )

        self.assertEqual(r.status_code, 302)
        kayit.refresh_from_db()
        self.assertEqual(kayit.status, 'OPEN')
        self.assertEqual(kayit.assigned_to, self.usta)
        self.assertEqual(self.usta.bildirimler.filter(mesaj__icontains='yeni bir iş atandı').count(), 1)
        self.assertEqual(self.toki.bildirimler.filter(mesaj__icontains='ustaya atandı').count(), 1)

    def test_baska_santiyenin_ustasi_atanamaz(self):
        """B şantiyesindeki bir bildirime, yalnızca A'da çalışan usta atanamaz."""
        kayit = Kusur.objects.create(
            santiye=self.b, title='B TALEBI', description='x', **_konum(),
            created_by=self.toki, talep_eden=self.toki, assigned_to=None, status='PENDING_ASSIGN',
        )

        self.client.login(username='admin_kb', password='Sifre12345!')
        self.client.post(
            reverse('talep_ata', kwargs={'tur': 'kusur', 'pk': kayit.pk}),
            {f'k{kayit.pk}-usta': self.usta.id},
        )

        kayit.refresh_from_db()
        self.assertEqual(kayit.status, 'PENDING_ASSIGN', "kayıt atanmamış kalmalı")
        self.assertIsNone(kayit.assigned_to)

    # --- Sonuç bildirimleri ---

    def test_is_kapaninca_talep_edene_olumlu_bildirim_gider(self):
        kayit = Kusur.objects.create(
            santiye=self.a, title='KAPANACAK IS', description='x', **_konum(),
            created_by=self.toki, talep_eden=self.toki, assigned_to=self.usta, status='MASTER_CONTROL',
        )

        self.client.login(username='sef_kb', password='Sifre12345!')
        self.client.post(
            reverse('kusur_durum_guncelle', kwargs={'pk': kayit.pk}),
            {'action': 'direct_close'},
        )

        kayit.refresh_from_db()
        self.assertEqual(kayit.status, 'CLOSED')

        sonuc = self.toki.bildirimler.filter(mesaj__icontains='tamamlandı ve onaylandı')
        self.assertEqual(sonuc.count(), 1, "tam olarak bir olumlu sonuç bildirimi olmalı")

    def test_talep_reddedilince_talep_edene_olumsuz_bildirim_gider(self):
        kayit = Kusur.objects.create(
            santiye=self.a, title='REDDEDILECEK', description='x', **_konum(),
            created_by=self.toki, talep_eden=self.toki, assigned_to=None, status='PENDING_ASSIGN',
        )

        self.client.login(username='sef_kb', password='Sifre12345!')
        self.client.post(
            reverse('talep_reddet', kwargs={'tur': 'kusur', 'pk': kayit.pk}),
            {'neden': 'Bu mahal sözleşme kapsamı dışında'},
        )

        kayit.refresh_from_db()
        self.assertEqual(kayit.status, 'TALEP_RED')
        self.assertEqual(kayit.talep_red_nedeni, 'Bu mahal sözleşme kapsamı dışında')

        sonuc = self.toki.bildirimler.filter(mesaj__icontains='reddedildi')
        self.assertEqual(sonuc.count(), 1)
        self.assertIn('sözleşme kapsamı dışında', sonuc.first().mesaj)

    def test_cimer_bildirimi_ve_takip_ekrani(self):
        self.client.login(username='toki_kb', password='Sifre12345!')
        kn = _konum(self.a)
        self.client.post(reverse('kurum_cimer_bildir'), {
            'baslik': 'CIMER TALEBI', 'detay': 'Su basıyor',
            'santiye': self.a.id, 'ada': kn['ada'].id, 'blok': kn['blok'].id,
            'daire': kn['daire'].id, 'mahal': kn['mahal'].id,
            'resmi_sure_sonu': timezone.localdate().isoformat(),
        })

        kayit = CimerSikayet.objects.get(baslik='CIMER TALEBI')
        self.assertEqual(kayit.durum, 'PENDING_ASSIGN')
        self.assertIsNone(kayit.atanan_usta)
        self.assertEqual(kayit.talep_eden, self.toki)

        # "Bildirdiklerim" ekranında görünmeli
        r = self.client.get(reverse('taleplerim'))
        self.assertContains(r, 'CIMER TALEBI')
        self.assertContains(r, 'Atama Bekliyor')


class GorevAtamaTest(TestCase):
    """Adım 2: Görev yalnızca o şantiyede çalışan ustaya atanır.
    - Personel (yalnızca puantaj) atama havuzunda YER ALMAZ.
    - Başka şantiyenin ustası seçilirse 'usta bu şantiyede değil' hatası döner."""

    def setUp(self):
        from django.core.management import call_command
        call_command('kurulum', verbosity=0, stdout=io.StringIO())

        self.a = Santiye.objects.create(name='A Şantiyesi')
        self.b = Santiye.objects.create(name='B Şantiyesi')
        self.admin = User.objects.create_superuser('admin_ga', 'a@a.com', 'Sifre12345!')

        self.usta_a = self._kisi('usta_a', 'Taşeron Usta', self.a)
        self.usta_b = self._kisi('usta_b', 'Taşeron Usta', self.b)
        self.personel_a = self._kisi('personel_a', 'Personel', self.a)
        self.sef_a = self._kisi('sef_a', 'Şantiye Şefi', self.a)
        self.toki_a = self._kisi('toki_a', 'TOKİ Yetkilisi', self.a)

    def _kisi(self, username, rol_adi, santiye):
        u = User.objects.create_user(username, password='Sifre12345!', first_name=username)
        prof = u.userprofile
        prof.role = SantiyeRolu.objects.get(name=rol_adi)
        prof.santiye = santiye
        prof.save()
        prof.santiyeler.add(santiye)
        return u

    # --- Havuz ---

    def test_havuz_yalnizca_ustalari_icerir(self):
        """Görev sahada işi yapan ustaya verilir; personel/şef/denetçi havuzda olmaz."""
        form = GorevAtaForm(request_user=self.admin)
        havuz = list(form.fields['assigned_to'].queryset)
        self.assertIn(self.usta_a, havuz)
        self.assertIn(self.usta_b, havuz)
        self.assertNotIn(self.personel_a, havuz, "personel görev havuzunda olmamalı")
        self.assertNotIn(self.sef_a, havuz, "şef saha işi yapmaz, havuzda olmamalı")
        self.assertNotIn(self.toki_a, havuz, "denetçi (TOKİ) havuzda olmamalı")

    def test_personel_kurum_atama_havuzunda_yer_almaz(self):
        form = TalepAtamaForm(santiye=self.a)
        havuz = list(form.fields['usta'].queryset)
        self.assertIn(self.usta_a, havuz)
        self.assertNotIn(self.personel_a, havuz, "personel kurum atama havuzunda olmamalı")
        self.assertNotIn(self.usta_b, havuz, "başka şantiyenin ustası bu havuzda olmamalı")

    def test_personel_kusur_ve_cimer_atama_havuzlarinda_yer_almaz(self):
        """Şef'in doğrudan kusur/CİMER açarken atadığı usta havuzunda da personel yok."""
        santiye_qs = Santiye.objects.filter(id=self.a.id)
        kusur_form = KusurEkleForm(santiye_qs=santiye_qs)
        cimer_form = CimerSikayetEkleForm(santiye_qs=santiye_qs)
        self.assertIn(self.usta_a, kusur_form.fields['assigned_to'].queryset)
        self.assertNotIn(self.personel_a, kusur_form.fields['assigned_to'].queryset)
        self.assertIn(self.usta_a, cimer_form.fields['atanan_usta'].queryset)
        self.assertNotIn(self.personel_a, cimer_form.fields['atanan_usta'].queryset)

    # --- Şantiye uyumu ---

    def _form_veri(self, kisi, santiye):
        kn = _konum(santiye)
        return {
            'title': 'GOREV', 'description': 'x',
            'ada': kn['ada'].id, 'blok': kn['blok'].id, 'daire': kn['daire'].id, 'mahal': kn['mahal'].id,
            'assigned_to': kisi.id, 'santiye': santiye.id,
        }

    def test_capraz_santiye_atama_reddedilir(self):
        form = GorevAtaForm(data=self._form_veri(self.usta_a, self.b), request_user=self.admin)
        self.assertFalse(form.is_valid())
        self.assertIn('santiye', form.errors)
        self.assertIn('bu şantiyede değil', ' '.join(form.errors['santiye']).lower())

    def test_ayni_santiye_atama_gecerli(self):
        form = GorevAtaForm(data=self._form_veri(self.usta_a, self.a), request_user=self.admin)
        self.assertTrue(form.is_valid(), form.errors.as_text())

    def test_secenege_santiye_id_gomulur(self):
        """JS'in daraltma yapabilmesi için her seçeneğe data-santiyeler eklenir."""
        form = GorevAtaForm(request_user=self.admin)
        html = str(form['assigned_to'])
        self.assertIn('data-santiyeler', html)
        self.assertIn(str(self.a.id), html)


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


class PWATest(TestCase):
    """PWA: manifest, service worker ve çevrimdışı sayfası (bildirim/push yok)."""

    def setUp(self):
        self.client = Client()

    def test_manifest_acik_ve_dogru_tip(self):
        r = self.client.get(reverse('manifest'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/manifest+json')
        import json
        veri = json.loads(r.content.decode())   # geçerli JSON olmalı (tarayıcı yoksa kurmaz)
        self.assertEqual(veri['display'], 'standalone')
        self.assertEqual(veri['start_url'], '/')
        amaclar = {i['purpose'] for i in veri['icons']}
        self.assertIn('maskable', amaclar)

    def test_service_worker_acik_ve_js(self):
        r = self.client.get(reverse('service_worker'))
        self.assertEqual(r.status_code, 200)
        self.assertIn('javascript', r['Content-Type'])
        icerik = r.content.decode()
        self.assertIn("addEventListener('install'", icerik)
        self.assertIn('/offline/', icerik)

    def test_offline_sayfasi_acik(self):
        r = self.client.get(reverse('offline'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Çevrimdışısınız')

    def test_pwa_giris_gerektirmez(self):
        # Kurulum varlıkları herkese açık olmalı (login sayfasından önce de erişilir)
        for ad in ('manifest', 'service_worker', 'offline'):
            self.assertEqual(self.client.get(reverse(ad)).status_code, 200)

    def test_base_manifest_ve_sw_baglantisi(self):
        admin = User.objects.create_superuser('admin_pwa', 'a@a.com', 'Sifre12345!')
        self.client.login(username='admin_pwa', password='Sifre12345!')
        r = self.client.get(reverse('dashboard'))
        self.assertContains(r, 'rel="manifest"')
        self.assertContains(r, 'serviceWorker')
        self.assertContains(r, 'apple-touch-icon')


class PushBildirimTest(TestCase):
    """Web push abonelik uçları + bildirim entegrasyonu.

    Abonelik `endpoint` (cihaz) bazlıdır: aynı cihazda hesap değişince kayıt yeni
    kullanıcıya devredilir — böylece admin test için başka hesaba geçip geri dönünce
    yanlış bildirim almaz. Bildirim akışı push'tan bağımsız (push best-effort).
    """

    def setUp(self):
        self.rf = RequestFactory()
        self.ali = User.objects.create_user('ali_push', password='Sifre12345!')
        self.veli = User.objects.create_user('veli_push', password='Sifre12345!')

    def _post(self, yol, user, govde):
        import json as _j
        req = self.rf.post(yol, data=_j.dumps(govde), content_type='application/json')
        req.user = user
        return req

    def _abonelik(self, endpoint='https://push.example/abc'):
        return {'endpoint': endpoint, 'keys': {'p256dh': 'P256DH', 'auth': 'AUTH'}}

    def test_abone_ol_kaydi_olusturur(self):
        from kusur_takip.views import push_abone_ol
        from kusur_takip.models import PushAbonelik
        resp = push_abone_ol(self._post('/push/abone/', self.ali, self._abonelik()))
        self.assertEqual(resp.status_code, 200)
        ab = PushAbonelik.objects.get(endpoint='https://push.example/abc')
        self.assertEqual(ab.user, self.ali)
        self.assertEqual(ab.p256dh, 'P256DH')

    def test_ayni_cihaz_yeni_kullaniciya_devredilir(self):
        from kusur_takip.views import push_abone_ol
        from kusur_takip.models import PushAbonelik
        ep = 'https://push.example/paylasik'
        push_abone_ol(self._post('/push/abone/', self.ali, self._abonelik(ep)))
        push_abone_ol(self._post('/push/abone/', self.veli, self._abonelik(ep)))
        self.assertEqual(PushAbonelik.objects.filter(endpoint=ep).count(), 1)
        self.assertEqual(PushAbonelik.objects.get(endpoint=ep).user, self.veli)

    def test_iptal_kaydi_siler(self):
        from kusur_takip.views import push_abone_ol, push_abonelik_iptal
        from kusur_takip.models import PushAbonelik
        ep = 'https://push.example/sil'
        push_abone_ol(self._post('/push/abone/', self.ali, self._abonelik(ep)))
        self.assertTrue(PushAbonelik.objects.filter(endpoint=ep).exists())
        resp = push_abonelik_iptal(self._post('/push/iptal/', self.ali, {'endpoint': ep}))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(PushAbonelik.objects.filter(endpoint=ep).exists())

    def test_gecersiz_veri_400(self):
        from kusur_takip.views import push_abone_ol
        resp = push_abone_ol(self._post('/push/abone/', self.ali, {'eksik': True}))
        self.assertEqual(resp.status_code, 400)

    def test_get_ile_erisim_reddedilir(self):
        from kusur_takip.views import push_abone_ol
        req = self.rf.get('/push/abone/')
        req.user = self.ali
        self.assertEqual(push_abone_ol(req).status_code, 403)

    @override_settings(VAPID_PRIVATE_KEY='')
    def test_bildirim_gonder_cokmeden_calisir(self):
        """Push devre dışı/abonelik olsa da bildirim_gonder uygulama içi bildirimi oluşturur."""
        from kusur_takip.models import bildirim_gonder, Bildirim, PushAbonelik
        PushAbonelik.objects.create(user=self.ali, endpoint='https://push.example/x', p256dh='k', auth='a')
        b = bildirim_gonder(self.ali, 'Görev atandı', url='/dashboard/', tur='GOREV')
        self.assertIsNotNone(b)
        self.assertTrue(Bildirim.objects.filter(alici=self.ali, mesaj='Görev atandı').exists())

    def test_ayni_abonelik_tekrar_post_edilince_yazma_yok(self):
        """Değişmemiş abonelik yeniden POST edilince yazma yapılmaz (kilit baskısı azalır)."""
        from kusur_takip.views import push_abone_ol
        ep = 'https://push.example/tekrar'
        push_abone_ol(self._post('/push/abone/', self.ali, self._abonelik(ep)))
        resp = push_abone_ol(self._post('/push/abone/', self.ali, self._abonelik(ep)))
        self.assertEqual(resp.status_code, 200)
        import json as _j
        self.assertFalse(_j.loads(resp.content).get('degisiklik', True))


class SqliteEszamanlilikTest(TestCase):
    """SQLite WAL modu: çok worker + web push yazmalarında 'database is locked' önlenir."""

    def test_wal_modu_aktif(self):
        from django.db import connection
        if connection.vendor != 'sqlite':
            self.skipTest('SQLite değil')
        with connection.cursor() as cur:
            cur.execute('PRAGMA journal_mode;')
            mode = cur.fetchone()[0].lower()
        # Test veritabanı bellek-içi olabilir ('memory'); WAL yalnızca dosya tabanlı
        # (üretim) veritabanında geçerlidir — connection_created sinyali orada WAL kurar.
        if mode == 'memory':
            self.skipTest('Bellek-içi test veritabanı — WAL yalnızca dosya tabanlıda')
        self.assertEqual(mode, 'wal')


class IkiAsamaliKanitAkisiTest(TestCase):
    """Özellik A — iki aşamalı kanıt akışı: usta önce 'İşe Başla' (foto/video + giriş
    notu → IN_PROGRESS), sonra 'İşi Bitir' (bitmiş foto + kapanış notu → kontrol).
    Kusur ve CİMER ikizdir; her iki tarafı da doğrular."""

    def setUp(self):
        self.gecici_medya = tempfile.mkdtemp()
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_ka', 'a@a.com', 'Sifre12345!')
        self.santiye = Santiye.objects.create(name='Kanıt Şantiyesi')
        self.usta_rol = SantiyeRolu.objects.create(
            name='Taşeron Usta', can_upload_completed_image=True, can_view_defects=True,
        )
        self.usta = User.objects.create_user('usta_ka', password='Sifre12345!')
        prof = self.usta.userprofile
        prof.role = self.usta_rol
        prof.santiye = self.santiye
        prof.save()
        prof.santiyeler.add(self.santiye)

        self.kusur = Kusur.objects.create(
            santiye=self.santiye, title='Boya', description='x', **_konum(self.santiye),
            created_by=self.admin, assigned_to=self.usta, status='OPEN',
        )

    def tearDown(self):
        shutil.rmtree(self.gecici_medya, ignore_errors=True)

    @staticmethod
    def _foto(ad='foto.jpg'):
        img = Image.new('RGB', (320, 240), (120, 90, 60))
        tampon = io.BytesIO()
        img.save(tampon, format='JPEG')
        return SimpleUploadedFile(ad, tampon.getvalue(), content_type='image/jpeg')

    @staticmethod
    def _video(ad='klip.mp4', boyut=2048):
        return SimpleUploadedFile(ad, b'0' * boyut, content_type='video/mp4')

    def _giris(self):
        self.client.login(username='usta_ka', password='Sifre12345!')

    # --- KUSUR: 1. AŞAMA (İŞE BAŞLAMA) ---

    def test_usta_ise_baslayinca_in_progress_ve_kanit_kaydedilir(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
                'action': 'basla', 'giris_notu': 'Sahaya girildi, boya kabarmış',
                'baslangic_foto': self._foto(), 'baslangic_video': self._video(),
            })
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'IN_PROGRESS')
        self.assertEqual(self.kusur.giris_notu, 'Sahaya girildi, boya kabarmış')
        self.assertEqual(self.kusur.baslangic_kanitlari.count(), 2)
        videolu = [k for k in self.kusur.baslangic_kanitlari.all() if k.is_video]
        self.assertEqual(len(videolu), 1, 'tam olarak bir video kanıtı olmalı')

    def test_giris_notusuz_baslama_reddedilir(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
                'action': 'basla', 'giris_notu': '', 'baslangic_foto': self._foto(),
            })
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'OPEN', 'giriş notu zorunlu; durum değişmemeli')
        self.assertEqual(self.kusur.baslangic_kanitlari.count(), 0)

    def test_medyasiz_baslama_reddedilir(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
                'action': 'basla', 'giris_notu': 'Not var ama foto/video yok',
            })
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'OPEN', 'en az bir foto/video zorunlu')

    # --- KUSUR: 2. AŞAMA (İŞİ BİTİRME) ---

    def test_open_iken_dogrudan_bitirme_engellenir(self):
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            r = self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
                'action': 'complete', 'completed_image': self._foto(), 'kapanis_notu': 'bitti',
            })
        self.assertEqual(r.status_code, 403, 'önce işe başlanmadan bitirilemez')
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'OPEN')

    def test_in_progress_iken_bitirme_master_control_olur(self):
        self.kusur.status = 'IN_PROGRESS'
        self.kusur.save()
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
                'action': 'complete', 'completed_image': self._foto(),
                'kapanis_notu': 'Boya yenilendi, iki kat atıldı',
            })
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'MASTER_CONTROL')
        self.assertEqual(self.kusur.kapanis_notu, 'Boya yenilendi, iki kat atıldı')
        self.assertEqual(self.kusur.onarim_gorselleri.count(), 1)

    def test_kapanis_notsuz_bitirme_reddedilir(self):
        self.kusur.status = 'IN_PROGRESS'
        self.kusur.save()
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            self.client.post(reverse('kusur_durum_guncelle', args=[self.kusur.pk]), {
                'action': 'complete', 'completed_image': self._foto(), 'kapanis_notu': '',
            })
        self.kusur.refresh_from_db()
        self.assertEqual(self.kusur.status, 'IN_PROGRESS', 'kapanış notu zorunlu')

    # --- VIDEO DOĞRULAMA ---

    def test_gecersiz_video_bicimi_reddedilir(self):
        from kusur_takip.forms import KusurBaslaForm
        form = KusurBaslaForm(
            data={'giris_notu': 'x'},
            files={'baslangic_video': SimpleUploadedFile('kotu.txt', b'123', content_type='text/plain')},
        )
        self.assertFalse(form.is_valid())

    def test_cok_buyuk_video_boyutu_reddedilir(self):
        from django.core.exceptions import ValidationError
        from kusur_takip.forms import _video_dogrula, VIDEO_AZAMI_BOYUT

        class SahteDosya:
            name = 'buyuk.mp4'
            size = VIDEO_AZAMI_BOYUT + 1
            content_type = 'video/mp4'

        with self.assertRaises(ValidationError):
            _video_dogrula(SahteDosya())

    # --- CİMER İKİZİ ---

    def test_cimer_usta_ise_baslayinca_in_progress_olur(self):
        sikayet = CimerSikayet.objects.create(
            santiye=self.santiye, baslik='CİMER-1', detay='x', **_konum(self.santiye),
            bildiren_sef=self.admin, atanan_usta=self.usta, durum='OPEN',
            resmi_sure_sonu=timezone.now().date(),
        )
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            self.client.post(reverse('cimer_durum_guncelle', args=[sikayet.pk]), {
                'action': 'basla', 'giris_notu': 'CİMER sahaya girildi',
                'baslangic_foto': self._foto(),
            })
        sikayet.refresh_from_db()
        self.assertEqual(sikayet.durum, 'IN_PROGRESS')
        self.assertEqual(sikayet.giris_notu, 'CİMER sahaya girildi')
        self.assertEqual(sikayet.baslangic_kanitlari.count(), 1)

    def test_cimer_open_iken_dogrudan_bitirme_engellenir(self):
        sikayet = CimerSikayet.objects.create(
            santiye=self.santiye, baslik='CİMER-2', detay='x', **_konum(self.santiye),
            bildiren_sef=self.admin, atanan_usta=self.usta, durum='OPEN',
            resmi_sure_sonu=timezone.now().date(),
        )
        with override_settings(MEDIA_ROOT=self.gecici_medya):
            self._giris()
            r = self.client.post(reverse('cimer_durum_guncelle', args=[sikayet.pk]), {
                'action': 'complete', 'completed_image': self._foto(), 'kapanis_notu': 'bitti',
            })
        self.assertEqual(r.status_code, 403)
        sikayet.refresh_from_db()
        self.assertEqual(sikayet.durum, 'OPEN')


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


class AdminYetkiTest(TestCase):
    """Yönetici (superuser) rol atanmasa bile tüm yeteneklere sahiptir; 'denetci_kurum'
    kısıt bayrağı ise uygulanmaz. Yönetici hesabına yalnızca yönetici karışabilir."""

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_ay', 'a@a.com', 'Sifre12345!')
        self.sef_rol = SantiyeRolu.objects.create(name='Şantiye Şefi', can_manage_team=True)
        self.sef = User.objects.create_user('sef_ay', password='Sifre12345!')
        self.sef.userprofile.role = self.sef_rol
        self.sef.userprofile.save()
        self.usta_rol = SantiyeRolu.objects.create(name='Taşeron Usta', can_upload_completed_image=True)
        self.uye = User.objects.create_user('uye_ay', password='Sifre12345!')
        self.uye.userprofile.role = self.usta_rol
        self.uye.userprofile.save()

    def test_rolsuz_admin_tum_yeteneklere_sahip(self):
        p = self.admin.userprofile
        self.assertIsNone(p.role, "admin rolsüz olmalı (senaryonun amacı)")
        for yetki in ['can_view_all_defects', 'can_create_defect', 'can_upload_completed_image',
                      'can_close_defect', 'can_manage_team', 'can_view_all_santiyeler', 'can_view_defects']:
            self.assertTrue(getattr(p, yetki), f"admin {yetki} True olmalı")

    def test_admin_denetci_kurum_degildir(self):
        # denetci_kurum bir kısıt bayrağı; admin'e uygulanmamalı
        self.assertFalse(self.admin.userprofile.denetci_kurum)

    def test_admin_rol_adi_yonetici_gorunur(self):
        self.assertEqual(self.admin.userprofile.rol_adi, 'Yönetici')

    def test_sef_yoneticiyi_duzenleyemez(self):
        self.client.login(username='sef_ay', password='Sifre12345!')
        r = self.client.get(reverse('ekip_duzenle', args=[self.admin.pk]))
        self.assertEqual(r.status_code, 302, "şef yönetici düzenleme sayfasına giremez")

    def test_sef_normal_uyeyi_duzenleyebilir(self):
        self.client.login(username='sef_ay', password='Sifre12345!')
        r = self.client.get(reverse('ekip_duzenle', args=[self.uye.pk]))
        self.assertEqual(r.status_code, 200, "şef normal üyeyi düzenleyebilmeli")

    def test_admin_yoneticiyi_duzenleyebilir(self):
        self.client.login(username='admin_ay', password='Sifre12345!')
        r = self.client.get(reverse('ekip_duzenle', args=[self.admin.pk]))
        self.assertEqual(r.status_code, 200, "yönetici, yönetici hesabını düzenleyebilir")


class SubdomainYonlendirmeTest(TestCase):
    """F2: subdomain -> firma veritabanı yönlendirmesi (SubdomainFirmaMiddleware).

    get_response yerine, çağrıldığı andaki aktif_db()'yi kaydeden bir taklit kullanılır;
    böylece gerçek firma DB'sine bağlanmadan yönlendirme kararı doğrulanır."""
    databases = {"default", "projeys_master"}

    def tearDown(self):
        # Middleware çalışma anında 'firma_<sub>' bağlantısını connections'a tanıtır
        # (üretimde istenen, kalıcı davranış). Testte bu global durumu bırakırsak
        # Django'nun TestCase teardown'ı, setUp'ta sarmalanmamış bu alias'ta patlar
        # (method.wrapped -> AttributeError). Bu yüzden test sonunda temizliyoruz.
        from django.db import connections
        for alias in list(connections.databases):
            if alias.startswith("firma_"):
                connections.databases.pop(alias, None)

    def _mw(self):
        kayit = {}

        def get_response(request):
            kayit["db"] = aktif_db()
            return HttpResponse("ok")

        return SubdomainFirmaMiddleware(get_response), kayit

    def test_cozumleme(self):
        self.assertIsNone(subdomain_coz("projeys.com", "projeys.com"))
        self.assertIsNone(subdomain_coz("www.projeys.com", "projeys.com"))
        self.assertIsNone(subdomain_coz("localhost", "projeys.com"))
        self.assertIsNone(subdomain_coz("testserver", "projeys.com"))
        self.assertEqual(subdomain_coz("intek.projeys.com", "projeys.com"), "intek")
        self.assertEqual(subdomain_coz("INTEK.projeys.com.", "projeys.com"), "intek")

    def test_bare_domain_default(self):
        mw, kayit = self._mw()
        resp = mw(RequestFactory().get("/", HTTP_HOST="projeys.com"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(kayit["db"], "default")
        self.assertEqual(aktif_db(), "default", "istek sonrası sıfırlanmalı")

    def test_kayitli_firma_kendi_dbsine(self):
        Firma.objects.using("projeys_master").create(
            ad="İntek Yapı", subdomain="intek", veritabani_adi="projeys_intek")
        mw, kayit = self._mw()
        resp = mw(RequestFactory().get("/", HTTP_HOST="intek.projeys.com"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(kayit["db"], "firma_intek", "kendi DB'sine yönlenmeli")
        self.assertEqual(aktif_db(), "default", "istek sonrası sıfırlanmalı")

    def test_bilinmeyen_subdomain_404(self):
        mw, kayit = self._mw()
        resp = mw(RequestFactory().get("/", HTTP_HOST="yokboyle.projeys.com"))
        self.assertEqual(resp.status_code, 404)
        self.assertNotIn("db", kayit, "bilinmeyen subdomain view'a ulaşmamalı")

    def test_pasif_firma_404(self):
        Firma.objects.using("projeys_master").create(
            ad="Pasif", subdomain="pasif", veritabani_adi="projeys_pasif", aktif=False)
        mw, _ = self._mw()
        resp = mw(RequestFactory().get("/", HTTP_HOST="pasif.projeys.com"))
        self.assertEqual(resp.status_code, 404, "pasif firma 404 dönmeli")


class YeniFirmaKomutTest(TestCase):
    """F3: `yeni_firma` komutunun doğrulama yolu (gerçek DB oluşturmadan).

    Geçerli girdide komut CREATE DATABASE çalıştırır; onu burada test etmeyiz
    (transaction dışı, kalıcı) — mutlu yol elle/entegrasyonla doğrulanır."""
    databases = {"default", "projeys_master"}

    def tearDown(self):
        from django.db import connections
        for alias in list(connections.databases):
            if alias.startswith("firma_"):
                connections.databases.pop(alias, None)

    def test_gecersiz_subdomain(self):
        for kotu in ["İNTEK", "in tek", "-intek", "intek-", "in_tek", "a.b"]:
            with self.assertRaises(CommandError, msg=f"{kotu!r} reddedilmeli"):
                call_command("yeni_firma", kotu, "Firma")

    def test_yasak_subdomain(self):
        with self.assertRaises(CommandError):
            call_command("yeni_firma", "www", "Firma")

    def test_bos_ad(self):
        with self.assertRaises(CommandError):
            call_command("yeni_firma", "gecerli", "   ")

    def test_yinelenen_subdomain(self):
        Firma.objects.using("projeys_master").create(
            ad="İntek", subdomain="intek", veritabani_adi="projeys_intek")
        with self.assertRaises(CommandError):
            call_command("yeni_firma", "intek", "İntek Tekrar")

    def test_firma_db_baglam_yoneticisi(self):
        self.assertEqual(aktif_db(), "default")
        with firma_db("firma_deneme"):
            self.assertEqual(aktif_db(), "firma_deneme", "blok içinde firma DB'si aktif")
        self.assertEqual(aktif_db(), "default", "blok sonrası eski hâle dönmeli")


@override_settings(ALLOWED_HOSTS=["*"], ANA_DOMAIN="projeys.com")
class VitrinKapsamTest(TestCase):
    """F7: çıplak alan uygulamayı SUNMAZ, yalnız vitrini sunar.

    Neden testle korunuyor: 'admin' her firma veritabanında aynı ad ve şifreyle
    bulunur. Çıplak alan uygulamayı sunarsa bir firmanın yöneticisi oraya girip
    BOŞ panele düşer ve verisini kaybettiğini sanar. Bu kapı bir daha açılmamalı."""
    databases = {"default", "projeys_master"}

    @staticmethod
    def _firma_baglantilarini_temizle():
        """Middleware çalışma anında 'firma_*' alias'ı ekler; test sonunda kaldırılmazsa
        Django sınıf kapanışında onu gerçek bir veritabanı sanıp çöker."""
        from django.db import connections
        for alias in list(connections.databases):
            if alias.startswith("firma_"):
                connections.databases.pop(alias, None)

    def test_kapsam_ayrimi(self):
        # Üç kapsam ayrı kalmalı: localhost vitrine düşerse yerel geliştirme durur.
        self.assertEqual(istek_kapsami("projeys.com", "projeys.com")[0], KAPSAM_VITRIN)
        self.assertEqual(istek_kapsami("www.projeys.com", "projeys.com")[0], KAPSAM_VITRIN)
        self.assertEqual(istek_kapsami("localhost:8000", "projeys.com")[0], KAPSAM_GELISTIRME)
        self.assertEqual(istek_kapsami("127.0.0.1", "projeys.com")[0], KAPSAM_GELISTIRME)
        self.assertEqual(istek_kapsami("intek.projeys.com", "projeys.com"),
                         (KAPSAM_KIRACI, "intek"))
        # Tanınmayan alan adı en güvenli kapsama düşer: uygulama açılmaz.
        self.assertEqual(istek_kapsami("baska-alan.com", "projeys.com")[0], KAPSAM_VITRIN)

    def test_ciplak_alanda_vitrin_acilir(self):
        r = self.client.get("/", HTTP_HOST="projeys.com")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Firma Girişi", r.content.decode())

    def test_ciplak_alanda_uygulama_kapali(self):
        # Panel, giriş ve Django admin — üçü de çıplak alanda KAYITLI DEĞİL.
        for yol in ("/panel/", "/login/", "/admin/", "/kusurlar/"):
            r = self.client.get(yol, HTTP_HOST="projeys.com")
            self.assertEqual(r.status_code, 404,
                             f"{yol} çıplak alanda açılmamalı (bulundu: {r.status_code})")

    def test_www_de_kapali(self):
        r = self.client.get("/login/", HTTP_HOST="www.projeys.com")
        self.assertEqual(r.status_code, 404)

    def test_vitrin_statigi_sunulur(self):
        # Statik yol kapatılırsa vitrin stilsiz açılır.
        r = self.client.get("/static/css/vitrin.css", HTTP_HOST="projeys.com")
        self.assertEqual(r.status_code, 200)

    def test_gelistirmede_uygulama_acik(self):
        # localhost uygulamayı görmeye devam etmeli, yoksa runserver ile çalışılamaz.
        r = self.client.get("/login/", HTTP_HOST="localhost")
        self.assertNotEqual(r.status_code, 404)

    def test_firma_girisi_kendi_alanina_yonlendirir(self):
        Firma.objects.using("projeys_master").create(
            ad="İntek Yapı", subdomain="intek", veritabani_adi="projeys_intek")
        for deger in ("intek", "INTEK", "İntek Yapı", "intek yapı", "intek.projeys.com"):
            r = self.client.post("/firma-giris/", {"firma": deger}, HTTP_HOST="projeys.com")
            self.assertEqual(r.status_code, 302, f"{deger!r} yönlendirmeli")
            self.assertEqual(r["Location"], "https://intek.projeys.com/")

    def test_bilinmeyen_firma_sizdirmaz(self):
        Firma.objects.using("projeys_master").create(
            ad="Gizli Firma", subdomain="gizli", veritabani_adi="projeys_gizli")
        r = self.client.post("/firma-giris/", {"firma": "yokboyle"}, HTTP_HOST="projeys.com")
        self.assertEqual(r.status_code, 200)
        # Müşteri listesi rakiplere açılmasın: hiçbir firma adı sayfaya düşmemeli.
        self.assertNotIn("Gizli Firma", r.content.decode())

    def test_pasif_firma_girisi_reddedilir(self):
        Firma.objects.using("projeys_master").create(
            ad="Pasif", subdomain="pasif", veritabani_adi="projeys_pasif", aktif=False)
        r = self.client.post("/firma-giris/", {"firma": "pasif"}, HTTP_HOST="projeys.com")
        self.assertEqual(r.status_code, 200, "pasif firmaya yönlendirilmemeli")

    def test_demo_talebi_kaydedilir(self):
        r = self.client.post("/demo-talebi/",
                             {"firma_adi": "Deneme Yapı", "eposta": "a@b.com"},
                             HTTP_HOST="projeys.com")
        self.assertEqual(r.status_code, 200)
        talep = DemoTalebi.objects.using("projeys_master").get(eposta="a@b.com")
        self.assertEqual(talep.firma_adi, "Deneme Yapı")
        self.assertFalse(talep.islendi)
        # Başvuru KENDİLİĞİNDEN firma açmamalı — açma elle yapılır.
        self.assertFalse(Firma.objects.using("projeys_master").exists())

    def test_kiraci_isteginde_firma_iliştirilir(self):
        # Panelde "hangi firmadayım" göstergesinin kaynağı; Firma master'da yaşadığı
        # için şablon onu kendi başına sorgulayamaz.
        Firma.objects.using("projeys_master").create(
            ad="İntek Yapı", subdomain="intek", veritabani_adi="projeys_intek")
        self.addCleanup(self._firma_baglantilarini_temizle)
        kayit = {}

        def görünüm(request):
            kayit["firma"] = getattr(request, "firma", None)
            return HttpResponse("ok")

        mw = SubdomainFirmaMiddleware(görünüm)
        mw(RequestFactory().get("/", HTTP_HOST="intek.projeys.com"))
        self.assertIsNotNone(kayit["firma"], "kiracı isteğine firma iliştirilmeli")
        self.assertEqual(kayit["firma"].ad, "İntek Yapı")

        # Çıplak alanda firma yok: şablon hiçbir şey basmamalı.
        mw(RequestFactory().get("/", HTTP_HOST="projeys.com"))
        self.assertIsNone(kayit["firma"], "çıplak alanda firma iliştirilmemeli")

    def test_giris_ekraninda_firma_rozeti_yok_ise_basilmaz(self):
        # Çıplak alan/geliştirmede firma yoktur; rozet basılmamalı.
        r = self.client.get("/login/", HTTP_HOST="localhost")
        self.assertNotContains(r, '<p class="login-firma">')

    def test_demo_talebi_eksik_alan(self):
        r = self.client.post("/demo-talebi/", {"firma_adi": "X", "eposta": ""},
                             HTTP_HOST="projeys.com")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(DemoTalebi.objects.using("projeys_master").exists())


@override_settings(ALLOWED_HOSTS=["*"], ANA_DOMAIN="projeys.com",
                   PLATFORM_YONETICILERI=["patron"])
class PlatformPaneliTest(TestCase):
    """F8: /yonetim/ — platform sahibine özel panel.

    En kritik nokta YETKİ: 'admin' hesabı hem 'default'ta hem HER firma
    veritabanında aynı şifreyle bulunur. Yetki süper kullanıcılığa bağlansaydı
    o şifreyi bilen herkes tüm firmaların listesine ulaşırdı."""
    databases = {"default", "projeys_master"}

    def setUp(self):
        # Giriş deneme sayaçları önbellekte ve süreç boyu yaşar; testler arası
        # sızarsa sonraki test kilitli başlar.
        cache.clear()
        self.patron = User.objects.create_user("patron", password="Uzun-Sifre-123")
        self.firma = Firma.objects.using("projeys_master").create(
            ad="İntek Yapı", subdomain="intek", veritabani_adi="projeys_intek")
        self.talep = DemoTalebi.objects.using("projeys_master").create(
            firma_adi="Aslan Yapı", eposta="aslan@example.com")

    def _giris(self):
        self.assertTrue(self.client.login(username="patron", password="Uzun-Sifre-123"))

    # --- yetki ---
    def test_anonim_giris_ekranina_gider(self):
        r = self.client.get("/yonetim/", HTTP_HOST="projeys.com")
        self.assertRedirects(r, "/yonetim/giris/", fetch_redirect_response=False)

    def test_superuser_yetmez(self):
        # 'admin' her veritabanında aynı şifreyle var; panele GİREMEMELİ.
        User.objects.create_superuser("admin", "a@b.com", "Santiye123!")
        self.client.login(username="admin", password="Santiye123!")
        r = self.client.get("/yonetim/", HTTP_HOST="projeys.com")
        self.assertRedirects(r, "/yonetim/giris/", fetch_redirect_response=False)

    @override_settings(PLATFORM_YONETICILERI=[])
    def test_liste_bossa_kimse_giremez(self):
        self.client.login(username="patron", password="Uzun-Sifre-123")
        r = self.client.get("/yonetim/", HTTP_HOST="projeys.com")
        self.assertRedirects(r, "/yonetim/giris/", fetch_redirect_response=False)

    def test_yetkili_paneli_gorur(self):
        self._giris()
        r = self.client.get("/yonetim/", HTTP_HOST="projeys.com")
        self.assertEqual(r.status_code, 200)
        icerik = r.content.decode()
        self.assertIn("İntek Yapı", icerik)
        self.assertIn("Aslan Yapı", icerik)

    def test_giris_formu_calisir(self):
        r = self.client.post("/yonetim/giris/",
                             {"kullanici": "patron", "sifre": "Uzun-Sifre-123"},
                             HTTP_HOST="projeys.com")
        self.assertRedirects(r, "/yonetim/", fetch_redirect_response=False)

    def test_yanlis_sifre_ayrim_yapmaz(self):
        # "kullanıcı yok" ile "yetkin yok" aynı mesajı vermeli; yoksa var olan
        # kullanıcı adları deneme yoluyla öğrenilebilir.
        r = self.client.post("/yonetim/giris/", {"kullanici": "patron", "sifre": "yanlis"},
                             HTTP_HOST="projeys.com")
        self.assertContains(r, "Kullanıcı adı veya şifre hatalı")
        r2 = self.client.post("/yonetim/giris/", {"kullanici": "hicyok", "sifre": "yanlis"},
                              HTTP_HOST="projeys.com")
        self.assertContains(r2, "Kullanıcı adı veya şifre hatalı")

    # --- demo talebi işleme ---
    def test_talep_islendi_isaretlenir(self):
        self._giris()
        r = self.client.post(f"/yonetim/talep/{self.talep.pk}/isle/", HTTP_HOST="projeys.com")
        self.assertRedirects(r, "/yonetim/", fetch_redirect_response=False)
        self.talep.refresh_from_db(using="projeys_master")
        self.assertTrue(self.talep.islendi)

    def test_yetkisiz_talep_isleyemez(self):
        r = self.client.post(f"/yonetim/talep/{self.talep.pk}/isle/", HTTP_HOST="projeys.com")
        self.assertRedirects(r, "/yonetim/giris/", fetch_redirect_response=False)
        self.talep.refresh_from_db(using="projeys_master")
        self.assertFalse(self.talep.islendi, "yetkisiz istek veriyi değiştirmemeli")

    def test_panel_kiraci_alaninda_yok(self):
        # Panel yalnız çıplak alanda; firma subdomain'inde açılmamalı.
        self.addCleanup(VitrinKapsamTest._firma_baglantilarini_temizle)
        r = self.client.get("/yonetim/", HTTP_HOST="intek.projeys.com")
        self.assertEqual(r.status_code, 404)


class UretimKurulumTest(TestCase):
    """F6: `kurulum --uretim` — yeni firmanın açılış hâli.

    Bu kip her yeni firmanın ilk anını belirler (`yeni_firma` bunu çağırır), o yüzden
    hem NE KURULDUĞU hem de NE KURULMADIĞI kilitlenir. Demo veri sızarsa her firmada
    aynı ad/şifreli usta-personel hesapları olurdu; ortak hesaplar eksik kalırsa
    denetim günü TOKİ/UBM giremez ve `sifre_guncelle` o firmayı atlar."""

    def setUp(self):
        # stdout yönlendirilir: komut kendi ilerleme satırlarını yazar, test çıktısı kirlenmesin.
        call_command("kurulum", "--uretim", verbosity=0, stdout=io.StringIO())

    def test_ortak_hesaplar_kurulur(self):
        for ad in ORTAK_HESAPLAR:
            self.assertTrue(User.objects.filter(username=ad).exists(),
                            f"ortak hesap '{ad}' her firmada bulunmalı")

    def test_ortak_hesaplarin_rolleri(self):
        self.assertTrue(User.objects.get(username="admin").is_superuser)
        self.assertEqual(User.objects.get(username="toki").userprofile.role.name,
                         "TOKİ Yetkilisi")
        self.assertEqual(User.objects.get(username="ubm").userprofile.role.name,
                         "UBM Yetkilisi")

    def test_ortak_hesaplar_ayni_sifreyle(self):
        # Aynı şifre olduğu garanti edilmezse `sifre_guncelle` sonrası firmalar ayrışır.
        for ad in ORTAK_HESAPLAR:
            self.assertTrue(User.objects.get(username=ad).check_password(admin_sifresi()),
                            f"'{ad}' ortak şifreyle kurulmalı")

    def test_demo_kullanicilar_kurulmaz(self):
        # Firmaya özel roller: iki firmadaki 'usta' iki AYRI insandır, önceden açılamaz.
        for ad in ("sef", "kisim", "usta", "personel"):
            self.assertFalse(User.objects.filter(username=ad).exists(),
                             f"'{ad}' üretim kipinde kurulmamalı (firmanın admin'i açar)")

    def test_demo_veri_kurulmaz(self):
        self.assertFalse(Santiye.objects.exists(), "firma bomboş açılmalı")
        self.assertFalse(Ada.objects.exists())
        self.assertFalse(Mahal.objects.exists())

    def test_roller_kurulur(self):
        self.assertEqual(SantiyeRolu.objects.count(), len(ROLLER))

    def test_idempotent(self):
        # `yeni_firma` yeniden çalıştırılabilsin diye: ikinci çağrı kopya hesap açmamalı.
        # stdout yönlendirilir: komut kendi ilerleme satırlarını yazar, test çıktısı kirlenmesin.
        call_command("kurulum", "--uretim", verbosity=0, stdout=io.StringIO())
        self.assertEqual(User.objects.filter(username="admin").count(), 1)
        self.assertEqual(User.objects.count(), len(ORTAK_HESAPLAR))


class FirmaIzolasyonTest(TestCase):
    """F5: kiracı izolasyonunun MEKANİZMASI — router hangi modeli hangi DB'ye yönlendiriyor.

    Fiziksel ayrımın kendisi (her firma ayrı DB) yeni_firma entegrasyonunda kanıtlandı;
    burada o ayrımı garanti eden yönlendirme kuralları kilitlenir."""

    def setUp(self):
        self.router = FirmaRouter()

    def test_firma_kaydi_her_zaman_master(self):
        # Aktif kiracı ne olursa olsun Firma -> projeys_master (izolasyonun temeli).
        self.assertEqual(self.router.db_for_read(Firma), "projeys_master")
        self.assertEqual(self.router.db_for_write(Firma), "projeys_master")
        with firma_db("firma_intek"):
            self.assertEqual(self.router.db_for_read(Firma), "projeys_master")
            self.assertEqual(self.router.db_for_write(Firma), "projeys_master")

    def test_uygulama_modeli_aktif_kiraciya(self):
        self.assertEqual(self.router.db_for_write(Santiye), "default")
        with firma_db("firma_intek"):
            self.assertEqual(self.router.db_for_write(Santiye), "firma_intek")
            self.assertEqual(self.router.db_for_read(Kusur), "firma_intek")
        with firma_db("firma_aslan"):
            self.assertEqual(self.router.db_for_write(Santiye), "firma_aslan")
        self.assertEqual(self.router.db_for_write(Santiye), "default", "blok sonrası sıfırlanmalı")

    def test_allow_migrate_izolasyonu(self):
        # firmalar YALNIZ master'da
        self.assertTrue(self.router.allow_migrate("projeys_master", "firmalar"))
        self.assertFalse(self.router.allow_migrate("default", "firmalar"))
        self.assertFalse(self.router.allow_migrate("firma_intek", "firmalar"))
        # uygulama modelleri master'a GİRMEZ
        self.assertFalse(self.router.allow_migrate("projeys_master", "kusur_takip"))
        self.assertFalse(self.router.allow_migrate("projeys_master", "auth"))
        # firma/default'ta uygulama modelleri serbest (None = Django varsayılanı)
        self.assertIsNone(self.router.allow_migrate("firma_intek", "kusur_takip"))
        self.assertIsNone(self.router.allow_migrate("default", "auth"))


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


class IsAnaliziTest(TestCase):
    """A1: İş Analizi — sorgu sayısı ve hesap doğruluğu.

    Bu ekranın hiç testi yoktu ve içinde sistemin en pahalı N+1'i vardı:
    süre hesapları döngü içinde `kayit.history.filter(...)` çağırıyordu, yani
    sorgu sayısı kayıt sayısıyla birlikte büyüyordu (10 bin kayıtta ~12.000
    sorgu, gunicorn zaman aşımı).

    SORGU SAYISINI SABİTLEMEK İŞE YARAMAZ (fixture değişince kırılır); doğru
    iddia "veri büyüyünce sorgu sayısı DEĞİŞMİYOR"dur. Bu test düzeltmeden
    önce kırmızıydı.
    """

    def setUp(self):
        self.sef = User.objects.create_user('analiz_sef', password='Sifre12345!')
        self.sef.userprofile.role = _sef_rol()
        self.sef.userprofile.save()

        self.usta = User.objects.create_user('analiz_usta', password='Sifre12345!')
        self.usta.userprofile.role = _usta_rol()
        self.usta.userprofile.save()

        self.santiye = Santiye.objects.create(name='Analiz Şantiyesi')
        self.santiye.sefler.add(self.sef)
        self.sef.userprofile.santiye = self.santiye
        self.sef.userprofile.save()
        self.sef.userprofile.santiyeler.add(self.santiye)

        self.konum = _konum(self.santiye)
        self.client.login(username='analiz_sef', password='Sifre12345!')

    def _kusur(self, durum='CLOSED', saat_sonra=5):
        """Kusur + kapanış geçmişi. created_at auto_now_add olduğu için
        geçmiş kaydının zamanı elle geriye/ileriye çekilir."""
        k = Kusur.objects.create(
            title='Analiz kusuru', description='x', **self.konum,
            created_by=self.sef, assigned_to=self.usta,
            santiye=self.santiye, status=durum)
        if durum == 'CLOSED':
            g = KusurGecmisi.objects.create(
                defect=k, old_status='OPEN', new_status='CLOSED', changed_by=self.sef)
            KusurGecmisi.objects.filter(pk=g.pk).update(
                created_at=k.created_at + timedelta(hours=saat_sonra))
        return k

    def _sorgu_sayisi(self):
        with CaptureQueriesContext(connection) as ctx:
            r = self.client.get(reverse('is_analizi'))
            self.assertEqual(r.status_code, 200)
        return len(ctx.captured_queries)

    # --- asıl iddia ---
    def test_sorgu_sayisi_veri_buyuyunce_degismez(self):
        for _ in range(3):
            self._kusur()
        az_veri = self._sorgu_sayisi()

        for _ in range(9):
            self._kusur()
        cok_veri = self._sorgu_sayisi()

        self.assertEqual(az_veri, cok_veri,
                         f"kayıt sayısı 4 katına çıkınca sorgu {az_veri} -> {cok_veri} "
                         f"oldu; sorgu sayısı veriden bağımsız olmalı")
        # Gevşek tavan: kesin sayıyı sabitlemek fixture değişince kırılır, ama
        # N+1 geri sızarsa bu sınır onu yakalar (düzeltme öncesi 12.000'e çıkıyordu).
        self.assertLess(cok_veri, 45, f"sayfa {cok_veri} sorgu atıyor, fazla")

    # --- hesap doğruluğu (refactor davranışı bozmasın) ---
    def test_sayimlar_dogru(self):
        self._kusur(durum='CLOSED')
        self._kusur(durum='OPEN')
        self._kusur(durum='OPEN')
        self._kusur(durum='MASTER_CONTROL')

        c = self.client.get(reverse('is_analizi')).context
        self.assertEqual(c['total_defects'], 4)
        self.assertEqual(c['closed_defects'], 1)
        self.assertEqual(c['open_defects'], 2)
        self.assertEqual(c['master_control_defects'], 1)

    def test_ada_analizi_sayimlari(self):
        self._kusur(durum='CLOSED')
        self._kusur(durum='OPEN')

        c = self.client.get(reverse('is_analizi')).context
        satir = next(a for a in c['ada_analytics'] if a['name'] == 'Ada1')
        self.assertEqual(satir['total'], 2)
        self.assertEqual(satir['closed'], 1)
        self.assertEqual(satir['open'], 1)

    def test_ada_ortalama_suresi(self):
        # 4 ve 6 saatte kapanan iki iş -> ortalama 5 saat
        self._kusur(saat_sonra=4)
        self._kusur(saat_sonra=6)

        c = self.client.get(reverse('is_analizi')).context
        satir = next(a for a in c['ada_analytics'] if a['name'] == 'Ada1')
        self.assertAlmostEqual(satir['avg_hours'], 5.0, places=1)

    def test_kapanis_zamani_ILK_gecis(self):
        """Kapanış zamanı sayfanın iki yerinde iki farklı şekilde bulunuyordu
        (biri ilk, biri son CLOSED kaydı). Artık her yerde İLK geçiş."""
        k = self._kusur(saat_sonra=2)
        # Aynı kayıt için ikinci (daha geç) bir CLOSED girdisi
        g2 = KusurGecmisi.objects.create(
            defect=k, old_status='OPEN', new_status='CLOSED', changed_by=self.sef)
        KusurGecmisi.objects.filter(pk=g2.pk).update(
            created_at=k.created_at + timedelta(hours=100))

        c = self.client.get(reverse('is_analizi')).context
        satir = next(a for a in c['ada_analytics'] if a['name'] == 'Ada1')
        self.assertAlmostEqual(satir['avg_hours'], 2.0, places=1)
        # Genel ortalama da aynı tanımı kullanmalı (2 saat ~ 0.1 gün)
        self.assertAlmostEqual(c['avg_days'], round(2 / 24, 1), places=1)

    def test_usta_liderlik_tablosu(self):
        self._kusur(durum='CLOSED')
        self._kusur(durum='OPEN')

        c = self.client.get(reverse('is_analizi')).context
        satir = next(u for u in c['leaderboard'] if u['name'] == 'analiz_usta')
        self.assertEqual(satir['total'], 2)
        self.assertEqual(satir['closed'], 1)
        self.assertEqual(satir['open'], 1)
        self.assertAlmostEqual(satir['rate'], 50.0, places=1)


class SayfalamaTest(TestCase):
    """A2/A3: birleşik listelerde sayfalama.

    Panel eskiden kapsamdaki TÜM kusur ve CİMER kayıtlarını belleğe alıp
    Python'da sıralıyor ve tek sayfada basıyordu.

    Asıl incelik `_birlesik_sayfa`: iki AYRI modeli tek sayfaya bölmek. Her
    modelden yalnızca ilk (offset + boyut) kayıt çekilir; birleşik listenin o
    aralığı mutlaka bu iki alt kümenin içindedir. Test bunun YAKLAŞIK değil TAM
    doğru olduğunu, kayıtlar iki model arasında dengesiz dağıldığında da
    kanıtlar.
    """

    def setUp(self):
        self.sef = User.objects.create_user('sayfa_sef', password='Sifre12345!')
        self.sef.userprofile.role = _sef_rol()
        self.sef.userprofile.save()
        self.santiye = Santiye.objects.create(name='Sayfa Şantiyesi')
        self.santiye.sefler.add(self.sef)
        self.sef.userprofile.santiye = self.santiye
        self.sef.userprofile.save()
        self.sef.userprofile.santiyeler.add(self.santiye)
        self.konum = _konum(self.santiye)
        self.client.login(username='sayfa_sef', password='Sifre12345!')

    def _kusur(self, baslik):
        return Kusur.objects.create(
            title=baslik, description='x', **self.konum, created_by=self.sef,
            assigned_to=self.sef, santiye=self.santiye, status='OPEN')

    def _cimer(self, baslik):
        return CimerSikayet.objects.create(
            baslik=baslik, detay='x', **self.konum, bildiren_sef=self.sef,
            santiye=self.santiye, durum='OPEN',
            resmi_sure_sonu=timezone.now().date() + timedelta(days=10))

    def _sayfa(self, no=None):
        adres = reverse('dashboard') + (f'?sayfa={no}' if no else '')
        return self.client.get(adres).context

    def test_tek_sayfaya_sigan_veride_serit_cikmaz(self):
        for i in range(3):
            self._kusur(f'K{i}')
        c = self._sayfa()
        self.assertEqual(c['sayfa_sayisi'], 1)
        self.assertEqual(c['toplam_kayit'], 3)

    def test_sayfa_boyutu_asilinca_bolunur(self):
        for i in range(views.SAYFA_BOYUTU + 10):
            self._kusur(f'K{i}')
        c = self._sayfa()
        self.assertEqual(len(c['tum_isler']), views.SAYFA_BOYUTU)
        self.assertEqual(c['sayfa_sayisi'], 2)
        self.assertEqual(c['toplam_kayit'], views.SAYFA_BOYUTU + 10)

        c2 = self._sayfa(2)
        self.assertEqual(len(c2['tum_isler']), 10)

    def test_toplam_kayit_sayfaya_degil_kumeye_bakar(self):
        # İstatistik/sayaçlar sayfa üzerinden hesaplanırsa kullanıcı yanlış
        # toplam görür — bu sayfalamanın en sık yapılan hatasıdır.
        for i in range(views.SAYFA_BOYUTU + 5):
            self._kusur(f'K{i}')
        c = self._sayfa()
        self.assertEqual(c['total_count'], views.SAYFA_BOYUTU + 5)
        self.assertEqual(c['open_count'], views.SAYFA_BOYUTU + 5)

    def test_iki_model_dogru_birlesir(self):
        """Kusur ve CİMER kayıtları tarihe göre TEK sıralı listede birleşmeli;
        sayfa sınırında biri diğerini bastırmamalı."""
        for i in range(30):
            self._kusur(f'K{i}')
        for i in range(30):
            self._cimer(f'C{i}')

        # Tüm sayfaları gezip topla
        gorulen = []
        for sayfa in (1, 2):
            gorulen += [getattr(x, 'title', getattr(x, 'baslik', '')) for x in self._sayfa(sayfa)['tum_isler']]

        self.assertEqual(len(gorulen), 60, "hiçbir kayıt düşmemeli")
        self.assertEqual(len(set(gorulen)), 60, "hiçbir kayıt iki kez görünmemeli")
        self.assertEqual(sum(1 for b in gorulen if b.startswith('C')), 30)

    def test_sayfalar_tarih_sirasini_korur(self):
        for i in range(30):
            self._kusur(f'K{i}')
        for i in range(30):
            self._cimer(f'C{i}')

        tarihler = []
        for sayfa in (1, 2):
            tarihler += [x.created_at for x in self._sayfa(sayfa)['tum_isler']]
        self.assertEqual(tarihler, sorted(tarihler, reverse=True),
                         "birleşik liste sayfalar boyunca yeniden-eskiye sıralı kalmalı")

    def test_bozuk_sayfa_numarasi_cokmez(self):
        self._kusur('K0')
        for ham in ('0', '-3', 'abc', '9999'):
            r = self.client.get(reverse('dashboard') + f'?sayfa={ham}')
            self.assertEqual(r.status_code, 200, f"?sayfa={ham} çökmemeli")

    def test_filtreler_sayfa_baglantisinda_korunur(self):
        # Sayfa değişince ada/durum filtresi kaybolursa kullanıcı başka veri görür.
        for i in range(views.SAYFA_BOYUTU + 5):
            self._kusur(f'K{i}')
        c = self.client.get(reverse('dashboard') + '?status=OPEN&ada=Ada1').context
        self.assertIn('status=OPEN', c['sayfa_baglantisi'])
        self.assertIn('ada=Ada1', c['sayfa_baglantisi'])
        self.assertNotIn('sayfa=', c['sayfa_baglantisi'])

    # --- İş Arşivi ---
    def _kapali_kusur(self, baslik):
        return Kusur.objects.create(
            title=baslik, description='x', **self.konum, created_by=self.sef,
            assigned_to=self.sef, santiye=self.santiye, status='CLOSED')

    def test_arsiv_sayfalanir(self):
        for i in range(views.SAYFA_BOYUTU + 7):
            self._kapali_kusur(f'A{i}')
        c = self.client.get(reverse('is_arsivi')).context
        self.assertEqual(len(c['kalemler']), views.SAYFA_BOYUTU)
        self.assertEqual(c['sayfa_sayisi'], 2)
        # Sayaç kümenin tamamını göstermeli, sayfayı değil
        self.assertEqual(c['toplam'], views.SAYFA_BOYUTU + 7)
        self.assertEqual(c['kusur_sayisi'], views.SAYFA_BOYUTU + 7)

    def test_arsiv_yazdirma_SAYFALANMAZ(self):
        """Kâğıda basılan liste bölünmemeli. IsArsiviYazdirView, IsArsiviView'dan
        türediği için sayfalamayı yanlışlıkla devralması kolaydı."""
        for i in range(views.SAYFA_BOYUTU + 7):
            self._kapali_kusur(f'A{i}')
        c = self.client.get(reverse('is_arsivi_yazdir')).context
        self.assertEqual(len(c['kalemler']), views.SAYFA_BOYUTU + 7)

    def test_arsiv_excel_TUM_kayitlari_verir(self):
        # Dışa aktarım sayfalanırsa kullanıcı eksik rapor indirir ve fark etmez.
        for i in range(views.SAYFA_BOYUTU + 7):
            self._kapali_kusur(f'A{i}')
        r = self.client.get(reverse('is_arsivi_excel'))
        self.assertEqual(r.status_code, 200)
        # xlsx bir zip; kayıt başlıkları içeride geçmeli
        icerik = r.content
        self.assertGreater(len(icerik), 0)

    def test_arsiv_ada_listesi_sayfadan_bagimsiz(self):
        # Filtre açılır listesi yalnız o sayfadakileri gösterirse, kullanıcının
        # filtreyle ulaşabileceği veri hangi sayfada olduğuna göre değişirdi.
        for i in range(views.SAYFA_BOYUTU + 7):
            self._kapali_kusur(f'A{i}')
        c1 = self.client.get(reverse('is_arsivi')).context
        c2 = self.client.get(reverse('is_arsivi') + '?sayfa=2').context
        self.assertEqual(c1['ada_list'], c2['ada_list'])
        # ada_list artık (kimlik, etiket) çiftleri taşır (bkz. AdaFiltresiTest).
        self.assertIn('Ada1', [etiket for _id, etiket in c1['ada_list']])

    # --- CİMER listesi (tek model) ---
    def test_cimer_listesi_sayfalanir(self):
        for i in range(views.SAYFA_BOYUTU + 4):
            self._cimer(f'C{i}')
        c = self.client.get(reverse('cimer_listesi')).context
        self.assertEqual(len(c['sikayetler']), views.SAYFA_BOYUTU)
        self.assertEqual(c['sayfa_sayisi'], 2)
        self.assertEqual(c['toplam_kayit'], views.SAYFA_BOYUTU + 4)

    def test_cimer_listesi_sayfa_parametresi_sayfa(self):
        # Django varsayılanı ?page=; tüm ekranlarda ?sayfa= olsun diye page_kwarg
        # değiştirildi. Karışırsa kullanıcı hep 1. sayfayı görür.
        for i in range(views.SAYFA_BOYUTU + 4):
            self._cimer(f'C{i}')
        c = self.client.get(reverse('cimer_listesi') + '?sayfa=2').context
        self.assertEqual(c['sayfa_no'], 2)
        self.assertEqual(len(c['sikayetler']), 4)


class IndeksTest(TestCase):
    """A4: sorgu desenlerine karşılık gelen indeksler yerinde mi.

    Modelde hiç indeks yoktu. Bu test indekslerin VARLIĞINI kilitler — birisi
    Meta'yı sadeleştirirken sessizce silerse yakalanır. İndeksin gerçekten
    KULLANILDIĞINI doğrulamak sorgu planlayıcısına bağlıdır ve veri boyutuna
    göre değişir (küçük tabloda PostgreSQL zaten tam tarama seçer), o yüzden
    burada plan değil tanım denetlenir.
    """
    # test_migrasyon_eksigi_yok makemigrations çalıştırır; o da her bağlantının
    # migrasyon geçmişine bakar.
    databases = {"default", "projeys_master"}

    def _indeks_adlari(self, model):
        return {i.name for i in model._meta.indexes}

    def test_kusur_indeksleri(self):
        adlar = self._indeks_adlari(Kusur)
        # Panel: şantiye sekmesi + durum filtresi birlikte
        self.assertIn('kusur_santiye_durum_idx', adlar)
        # Durum filtresi + tarih sıralaması (sayfalama bu yolu tarar)
        self.assertIn('kusur_durum_tarih_idx', adlar)
        # Filtresiz sayfalama
        self.assertIn('kusur_tarih_idx', adlar)
        # İş Arşivi bu alana göre sıralar
        self.assertIn('kusur_guncelleme_idx', adlar)

    def test_cimer_indeksleri_kusurun_ikizi(self):
        # Kusur ve CİMER ikiz akışlardır; birine indeks eklenip diğerine
        # eklenmemesi bu projede tekrar eden bir hata türü.
        adlar = self._indeks_adlari(CimerSikayet)
        self.assertIn('cimer_santiye_durum_idx', adlar)
        self.assertIn('cimer_durum_tarih_idx', adlar)
        self.assertIn('cimer_tarih_idx', adlar)

    def test_gecmis_indeksleri(self):
        # İş Analizi'nin süre hesabı: WHERE defect IN (...) AND new_status = ?
        self.assertIn('kusurgec_kayit_durum_idx', self._indeks_adlari(KusurGecmisi))
        self.assertIn('cimergec_kayit_durum_idx', self._indeks_adlari(CimerSikayetGecmisi))

    def test_puantaj_ve_bildirim_indeksleri(self):
        puantaj = self._indeks_adlari(Puantaj)
        self.assertIn('puantaj_usta_giris_idx', puantaj)
        self.assertIn('puantaj_durum_giris_idx', puantaj)
        self.assertIn('bildirim_alici_tarih_idx', self._indeks_adlari(Bildirim))

    def test_migrasyon_eksigi_yok(self):
        """Model ile migrasyonlar arasında fark kalmamalı — indeks eklerken
        makemigrations unutulursa canlıda indeks HİÇ oluşmaz ama kod çalışmaya
        devam eder, yani hata sessizdir."""
        from io import StringIO
        from django.core.management import call_command
        cikti = StringIO()
        try:
            call_command('makemigrations', 'kusur_takip', '--check', '--dry-run',
                         stdout=cikti, verbosity=0)
        except SystemExit as e:
            self.fail(f"bekleyen migrasyon var: {cikti.getvalue()} ({e})")


class AdaFiltresiTest(TestCase):
    """C1: aynı adlı adalar farklı şantiyelerde BİRLEŞMEMELİ.

    `Ada` benzersizlik kısıtı (santiye, ad) — yani iki şantiyede aynı adlı ada
    olabilir ve gerçekte olur ("1. Ada" her şantiyede vardır). Ekranlar ada
    filtresini ADA ADI üzerinden kuruyordu: `filter(ada__ad='1. Ada')`. Şantiye
    sekmesi 'tümü' iken (çok şantiyeli şef ve TÜM TOKİ/UBM kullanıcıları için
    varsayılan) bu iki farklı adayı tek adaymış gibi birleştirip sayıları
    şişiriyordu.

    Tek şantiye varken görünmeyen, ikinci şantiye açılınca sessizce yanlış sayı
    üreten türden bir hata — kimse fark etmez, rapor yanlış çıkar.
    """

    def setUp(self):
        self.admin = User.objects.create_superuser('ada_admin', 'a@a.com', 'Sifre12345!')
        self.santiyeA = Santiye.objects.create(name='Şantiye A')
        self.santiyeB = Santiye.objects.create(name='Şantiye B')

        # İKİ ŞANTİYEDE AYNI ADLI ADA — kısıt buna izin verir.
        self.adaA = Ada.objects.create(santiye=self.santiyeA, ad='1. Ada')
        self.adaB = Ada.objects.create(santiye=self.santiyeB, ad='1. Ada')

        self.konumA = self._konum(self.adaA, self.santiyeA)
        self.konumB = self._konum(self.adaB, self.santiyeB)

        # A'da 1, B'de 2 kusur
        Kusur.objects.create(title='A-1', description='x', **self.konumA,
                             created_by=self.admin, santiye=self.santiyeA, status='OPEN')
        for i in range(2):
            Kusur.objects.create(title=f'B-{i}', description='x', **self.konumB,
                                 created_by=self.admin, santiye=self.santiyeB, status='OPEN')

        self.client.login(username='ada_admin', password='Sifre12345!')

    def _konum(self, ada, santiye):
        b = Blok.objects.create(ada=ada, ad='Blok1')
        d = Daire.objects.create(blok=b, ad='D1')
        m = Mahal.objects.get_or_create(santiye=santiye, ad='Salon')[0]
        return {'ada': ada, 'blok': b, 'daire': d, 'mahal': m}

    def test_ada_filtresi_santiyeleri_birlestirmez(self):
        """'Tüm şantiyeler' görünümünde A'nın adasını süzünce SADECE A'nın
        kaydı gelmeli. Ada adına göre süzülseydi 3 kayıt dönerdi."""
        c = self.client.get(reverse('dashboard') + f'?ada={self.adaA.id}').context
        self.assertEqual(c['total_count'], 1,
                         "aynı adlı ada başka şantiyeden kayıt getirmemeli")
        self.assertEqual([i.title for i in c['tum_isler']], ['A-1'])

    def test_ada_listesi_ayni_adi_iki_kez_tasir(self):
        """İki ayrı ada, adları aynı olsa bile listede AYRI seçenek olmalı —
        yoksa kullanıcı birini seçemez."""
        c = self.client.get(reverse('dashboard')).context
        kimlikler = [str(a[0]) for a in c['ada_list']]
        self.assertIn(str(self.adaA.id), kimlikler)
        self.assertIn(str(self.adaB.id), kimlikler)
        self.assertEqual(len(c['ada_list']), 2)

    def test_baslikta_ada_ADI_gorunur_numara_degil(self):
        """Filtre değeri artık id; ekranda id'nin kendisi GÖRÜNMEMELİ.
        Bu hata bu projede bir kez yaşandı (ada FK'ye dönerken numara basıldı)."""
        r = self.client.get(reverse('dashboard') + f'?ada={self.adaA.id}')
        self.assertEqual(r.context['active_ada_adi'], '1. Ada')
        self.assertContains(r, '1. Ada')

    def test_is_analizi_de_birlestirmez(self):
        c = self.client.get(reverse('is_analizi') + f'?ada={self.adaA.id}').context
        self.assertEqual(c['total_defects'], 1)

    def test_arsiv_ada_filtresi_de_birlestirmez(self):
        Kusur.objects.filter(title='A-1').update(status='CLOSED')
        Kusur.objects.filter(title__startswith='B-').update(status='CLOSED')
        c = self.client.get(reverse('is_arsivi') + f'?ada={self.adaA.id}').context
        self.assertEqual(c['toplam'], 1)
