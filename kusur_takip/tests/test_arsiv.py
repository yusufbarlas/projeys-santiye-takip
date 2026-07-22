# -*- coding: utf-8 -*-
"""İş arşivi ve Excel/PDF çıktı biçimi."""
from PIL import Image
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from kusur_takip.models import Santiye, SantiyeRolu, Kusur, CimerSikayet, AyrilanPersonel, KusurIlkGorseli, KusurOnarimGorseli
from kusur_takip.views.raporlar import ARSIV_PDF_FOTOGRAF_SINIRI
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
import io
import shutil
import tempfile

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

    def test_sefin_excel_indirmesi_kapsamla_sinirli(self):
        """Dışa aktarım rol/şantiye kapsamına uyar.

        G7'den beri usta hiç indiremiyor (aşağıdaki teste bak), bu yüzden kapsam
        sorusu yalnız A şantiyesinde yetkili bir şefe soruluyor. Korunan hata
        sınıfı aynı: dosya, ekranda görünmeyen kaydı içermemeli.
        """
        sef = User.objects.create_user('sef_ar', password='Sifre12345!')
        sp = sef.userprofile
        sp.role = SantiyeRolu.objects.create(
            name='Şantiye Şefi', can_view_defects=True, can_view_all_defects=True)
        sp.santiye = self.a
        sp.save()
        sp.santiyeler.add(self.a)

        c = Client()
        c.login(username='sef_ar', password='Sifre12345!')
        r = c.get(reverse('is_arsivi_excel'))

        wb = load_workbook(io.BytesIO(b''.join(r)))
        basliklar = [s[1] for s in wb['İş Arşivi'].iter_rows(min_row=2, values_only=True)]
        self.assertIn('Kapali A isi', basliklar)
        self.assertNotIn('Kapali B isi', basliklar, 'başka şantiyenin işi sızmamalı')

    def test_usta_arsivi_goruyor_ama_indiremiyor(self):
        """G7: usta arşiv ekranını görmeye devam eder, dosya olarak indiremez."""
        c = Client()
        c.login(username='ali_ar', password='Sifre12345!')

        self.assertContains(c.get(reverse('is_arsivi')), 'Kapali A isi')
        self.assertEqual(c.get(reverse('is_arsivi_excel')).status_code, 403)
        self.assertEqual(c.get(reverse('is_arsivi_pdf')).status_code, 403)

    def test_yazdirilabilir_sayfa_aciliyor(self):
        r = self.client.get(reverse('is_arsivi_yazdir'))

        self.assertContains(r, 'Tamamlanmış İşler Arşivi')
        self.assertContains(r, 'window.print()')



class ArsivPdfFotografTest(TestCase):
    """B2: iş arşivi PDF'ine kayıt fotoğrafları gömülüyor.

    Tek kayıt tutanaklarında (kusur/CİMER) fotoğraflar zaten vardı; TOPLU
    çıktıda hiç basılmıyordu — `pdf_gorsel_izgarasi` yardımcısı duruyor ama
    arşiv onu çağırmıyordu.

    Sınır dosya boyutu içindir: her kaydın 3-4 fotoğrafı var, 500 kayıtlık bir
    arşiv açılamayacak kadar büyük bir PDF üretir. Sınır aşıldığında fotoğraflar
    SESSİZCE atlanmaz; PDF nedenini ve ne yapılacağını yazar.
    """

    def setUp(self):
        self.gecici_medya = tempfile.mkdtemp()
        self.client = Client()
        self.admin = User.objects.create_superuser('admin_pf', 'a@a.com', 'Sifre12345!')
        self.client.login(username='admin_pf', password='Sifre12345!')

        self.santiye = Santiye.objects.create(name='Fotoğraf Şantiyesi')
        self.usta = User.objects.create_user('usta_pf', password='Sifre12345!',
                                             first_name='Ali', last_name='Demir')
        self.usta.userprofile.role = _usta_rol()
        self.usta.userprofile.santiye = self.santiye
        self.usta.userprofile.save()
        self.usta.userprofile.santiyeler.add(self.santiye)
        self.konum = _konum(self.santiye)

    def tearDown(self):
        shutil.rmtree(self.gecici_medya, ignore_errors=True)

    @staticmethod
    def _foto(ad='foto.jpg'):
        img = Image.new('RGB', (400, 300), (120, 90, 60))
        tampon = io.BytesIO()
        img.save(tampon, format='JPEG')
        return SimpleUploadedFile(ad, tampon.getvalue(), content_type='image/jpeg')

    def _kapali_kusur(self, baslik='Kapali is', fotografli=True):
        k = Kusur.objects.create(
            santiye=self.santiye, title=baslik, description='x', **self.konum,
            created_by=self.admin, assigned_to=self.usta, status='CLOSED')
        if fotografli:
            KusurIlkGorseli.objects.create(defect=k, image=self._foto('ilk.jpg'))
            KusurOnarimGorseli.objects.create(defect=k, image=self._foto('onarim.jpg'))
        return k

    def _gomulu_fotograf_sayisi(self):
        """Arşiv PDF'ine gerçekten gömülmüş JPEG sayısı.

        Ölçüt `/DCTDecode` (JPEG akışı) — `/Image` İŞE YARAMAZ: PDF şablonunun
        kendi görselleri yüzünden fotoğrafsız çıktıda bile 3 tane bulunur.
        Ölçülerek saptandı: fotoğrafsız 0, iki fotoğraflı 2 `/DCTDecode`.
        """
        r = self.client.get(reverse('is_arsivi_pdf'))
        self.assertEqual(r.status_code, 200)
        icerik = b''.join(r)
        self.assertTrue(icerik.startswith(b'%PDF'))
        return icerik.count(b'/DCTDecode'), len(icerik)

    def test_fotograf_pdfe_gomuluyor(self):
        """Eski hâlde PDF de üretiliyordu — sadece içinde hiç resim yoktu.
        Bu yüzden iddia 'PDF geldi' değil, 'iki JPEG gömüldü'dür."""
        with self.settings(MEDIA_ROOT=self.gecici_medya):
            self._kapali_kusur('Fotografsiz is', fotografli=False)
            fotosuz_sayi, fotosuz_boyut = self._gomulu_fotograf_sayisi()

            self._kapali_kusur('Fotografli is', fotografli=True)
            fotolu_sayi, fotolu_boyut = self._gomulu_fotograf_sayisi()

        self.assertEqual(fotosuz_sayi, 0)
        self.assertEqual(fotolu_sayi, 2, "ilk durum + onarım görseli gömülmeli")
        self.assertGreater(fotolu_boyut, fotosuz_boyut + 2000)

    def test_gorseli_olmayan_kayit_bos_baslik_acmaz(self):
        """Görseli olmayan kayıtlar için boş 'Fotoğraflar' başlığı basılmamalı."""
        with self.settings(MEDIA_ROOT=self.gecici_medya):
            self._kapali_kusur('Fotografsiz is', fotografli=False)
            sayi, _ = self._gomulu_fotograf_sayisi()
        self.assertEqual(sayi, 0)

    def test_cok_kayitta_fotograf_atlanir(self):
        """Sınır aşılınca fotoğraf gömülmez (dosya boyutu); PDF yine üretilir."""
        with self.settings(MEDIA_ROOT=self.gecici_medya):
            # Sınırın bir fazlası kadar kayıt; yalnızca biri fotoğraflı olsun
            # (amaç sınırı aşmak, testi yavaşlatmak değil).
            self._kapali_kusur('Fotografli is', fotografli=True)
            for i in range(ARSIV_PDF_FOTOGRAF_SINIRI):
                self._kapali_kusur(f'Doldurma {i}', fotografli=False)
            sayi, _ = self._gomulu_fotograf_sayisi()

        self.assertEqual(sayi, 0, "sınır aşıldığında görsel gömülmemeli")

    def test_sinirin_altinda_fotograf_gomuluyor(self):
        """Üstteki testin gerçekten SINIRI ölçtüğünü, fotoğrafın her durumda
        atlandığını değil — aynı kurulum, yalnızca kayıt sayısı az."""
        with self.settings(MEDIA_ROOT=self.gecici_medya):
            self._kapali_kusur('Fotografli is', fotografli=True)
            for i in range(3):
                self._kapali_kusur(f'Doldurma {i}', fotografli=False)
            sayi, _ = self._gomulu_fotograf_sayisi()

        self.assertEqual(sayi, 2)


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

    def test_veri_satirlari_esit_yukseklikte(self):
        """B1: satır yükseklikleri DÜZ olmalı.

        Eskiden yükseklik metin uzunluğuna göre hesaplanıyordu (en fazla 12
        metin satırı = 180 punto). Arşivde neredeyse her kaydın uzun bir
        açıklaması olduğu için neredeyse her satır tavana çarpıyor, tablo göz
        gezdirilemeyen dev kutucuklara dönüşüyordu. Kullanıcının bildirdiği
        kusur budur; bu test eski davranışta kırmızıdır.
        """
        # Kısa ve uzun açıklamalı kayıtlar bir arada olsun ki "eşit" iddiası
        # gerçekten sınansın.
        Kusur.objects.create(santiye=self.santiye, title='Kisa aciklamali is',
                             description='Kisa.', **_konum(),
                             created_by=self.admin, assigned_to=self.ali, status='CLOSED')

        ws = self._sayfa(reverse('is_arsivi_excel'), 'İş Arşivi')

        yukseklikler = {ws.row_dimensions[no].height
                        for no in range(2, ws.max_row + 1)}
        self.assertEqual(
            len(yukseklikler), 1,
            f"tüm veri satırları aynı yükseklikte olmalı, bulunan: {yukseklikler}")

        (tek,) = yukseklikler
        self.assertIsNotNone(
            tek, "yükseklik açıkça verilmeli — verilmezse Excel kendiliğinden büyütür")
        self.assertLessEqual(tek, 20, "veri satırı tek satırlık kalmalı")

    def test_uzun_metin_hucrede_kalir(self):
        """Satırlar düzleşti diye metin kaybolmuyor: değer hücrede TAM durur,
        yalnızca ekranda bir satırı görünür."""
        ws = self._sayfa(reverse('is_arsivi_excel'), 'İş Arşivi')

        hucreler = [h for satir in ws.iter_rows(min_row=2) for h in satir
                    if isinstance(h.value, str) and h.value.startswith('Salon duvarında')]
        self.assertTrue(hucreler, "uzun açıklama hücresi bulunmalı")
        self.assertIn(self.UZUN, [h.value for h in hucreler],
                      "metin kırpılmamalı, hücrede tamamı durmalı")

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
