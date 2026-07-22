# -*- coding: utf-8 -*-
"""İş arşivi ve Excel/PDF çıktı biçimi."""
from django.contrib.auth.models import User
from django.test import TestCase, RequestFactory, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from kusur_takip.models import Santiye, SantiyeRolu, Kusur, CimerSikayet, Puantaj, Mola, AyrilanPersonel, AtamaSuresi, Ada, Blok, Daire, Mahal, KusurGecmisi, CimerSikayetGecmisi, Bildirim
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
import io

from .ortak import _konum, _usta_rol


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
