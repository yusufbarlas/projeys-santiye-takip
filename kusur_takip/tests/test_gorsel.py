# -*- coding: utf-8 -*-
"""C8 — görsel türevleri.

EN ÖNEMLİ TEST: `test_orijinal_dosya_ASLA_degismez`.
Kullanıcının açık kararı (28 Tem 2026): yüklenen orijinal fotoğraf hiçbir şekilde
küçültülmez, yeniden kodlanmaz, EXIF'i silinmez. Fotoğraflar bu sistemin en önemli
varlığı; kusura ulaşıldığında imalatın net görünmesi gerekiyor. Disk dolarsa çözüm
dosyayı bozmak değil, depolama sunucusu almaktır.

Biri ileride "diski küçültelim" diye `kucult()`'u yükleme yoluna geri takarsa
o test kırmızı yanar. Bilerek böyle yazıldı.
"""
import io
import shutil
import tempfile

from PIL import Image
from django.contrib.auth.models import User
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client, override_settings
from kusur_takip.gorsel import (TUREV_BOYUTLARI, orijinal_yolu, turev_url,
                                turev_yolu)
from kusur_takip.models import (Santiye, SantiyeRolu, Kusur, KusurIlkGorseli,
                                KusurBaslangicKaniti)

from .ortak import _konum

GECICI = tempfile.mkdtemp()


def _jpeg_bayt(boyut=(2400, 1800), renk=(120, 60, 30)):
    """Türevlerden BÜYÜK bir görsel üret ki küçültme gerçekten çalışsın."""
    img = Image.new('RGB', boyut, renk)
    t = io.BytesIO()
    img.save(t, format='JPEG', quality=95)
    return t.getvalue()


# TUREV_ARKAPLAN=False: üretim senkron olur. Arka plan iş parçacığı testlerde
# belirsizlik yaratırdı (dosya hazır olmadan kontrol edilebilirdi).
@override_settings(MEDIA_ROOT=GECICI, TUREV_ARKAPLAN=False, MEDYA_X_ACCEL=True)
class TurevUretimTest(TestCase):

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(GECICI, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.santiye = Santiye.objects.create(name='Türev Şantiyesi')
        self.sef = User.objects.create_user('turev_sef', password='Sifre12345!')
        p = self.sef.userprofile
        p.role = SantiyeRolu.objects.create(
            name='Şantiye Şefi', can_view_defects=True, can_view_all_defects=True)
        p.santiye = self.santiye
        p.save()
        p.santiyeler.add(self.santiye)

        self.ham = _jpeg_bayt()
        self.kusur = Kusur.objects.create(
            santiye=self.santiye, title='Türevli kusur', description='x',
            **_konum(self.santiye), created_by=self.sef, status='OPEN',
            initial_image=SimpleUploadedFile('buyuk.jpg', self.ham,
                                             content_type='image/jpeg'))

    # --- KULLANICI KARARI: ORİJİNAL DOKUNULMAZ ---

    def test_orijinal_dosya_ASLA_degismez(self):
        """Yüklenen dosya bit bit aynı kalmalı — küçültme/yeniden kodlama YOK.

        Bu testi 'diski küçültelim' diye gevşetme: kullanıcı kararı, fotoğrafın
        kanıt değeri ve yakınlaştırma kalitesi korunacak."""
        with default_storage.open(self.kusur.initial_image.name, 'rb') as f:
            diskteki = f.read()
        self.assertEqual(diskteki, self.ham,
                         'orijinal dosya değiştirilmiş — C8 kuralı ihlal edildi')

    def test_orijinalin_cozunurlugu_korunur(self):
        with default_storage.open(self.kusur.initial_image.name, 'rb') as f:
            with Image.open(f) as img:
                self.assertEqual(img.size, (2400, 1800))

    # --- TÜREV ÜRETİMİ ---

    def test_her_boyut_icin_turev_uretilir(self):
        for ad in TUREV_BOYUTLARI:
            hedef = turev_yolu(self.kusur.initial_image.name, ad)
            self.assertTrue(default_storage.exists(hedef), '{} türevi yok'.format(ad))

    def test_turev_orijinalden_kucuktur(self):
        hedef = turev_yolu(self.kusur.initial_image.name, 'liste')
        self.assertLess(default_storage.size(hedef), len(self.ham) / 5,
                        'liste türevi orijinalin beşte birinden küçük olmalı')

    def test_turev_boyutu_sinira_uyar(self):
        hedef = turev_yolu(self.kusur.initial_image.name, 'liste')
        with default_storage.open(hedef, 'rb') as f:
            with Image.open(f) as img:
                self.assertLessEqual(max(img.size), 320)

    def test_turev_orijinalden_kucuk_degilse_KAYDEDILMEZ(self):
        """Canlıda yaşandı: zaten küçük ve iyi sıkıştırılmış bir fotoğrafı yeniden
        kodlamak onu BÜYÜTTÜ (317.739 -> 357.760 bayt). "Küçük kopya" büyükse
        kaydedilmemeli; turev_url sessizce orijinale döner.

        Kurulum: 320 px'in altında (küçültme olmayacak) + düşük kalitede kaydedilmiş
        gürültülü bir görsel. Türev kalite 70 ile yeniden kodlanınca orijinalden
        büyük çıkar."""
        import random
        random.seed(1)
        img = Image.new('RGB', (200, 200))
        img.putdata([(random.randrange(256), random.randrange(256),
                      random.randrange(256)) for _ in range(200 * 200)])
        t = io.BytesIO()
        img.save(t, format='JPEG', quality=25)      # orijinal: küçük dosya
        ham = t.getvalue()

        k = Kusur.objects.create(
            santiye=self.santiye, title='Küçük gürültü', description='x',
            **_konum(self.santiye), created_by=self.sef, status='OPEN',
            initial_image=SimpleUploadedFile('gurultu.jpg', ham,
                                             content_type='image/jpeg'))

        hedef = turev_yolu(k.initial_image.name, 'liste')
        self.assertFalse(default_storage.exists(hedef),
                         'orijinalden küçük olmayan türev kaydedilmemeli')
        # Ekran yine de çalışmalı: orijinale düşer.
        self.assertEqual(turev_url(k.initial_image, 'liste'), k.initial_image.url)

    def test_goster_boyutu_kaldirildi(self):
        """1600 px'lik ara boyutun müşterisi yoktu (tıklayınca orijinal açılır) ve
        8 dosyada orijinalden büyük çıkıyordu. Geri eklenirse bu test uyarır."""
        self.assertEqual(list(TUREV_BOYUTLARI), ['liste'])

    def test_video_icin_turev_uretilmez(self):
        """Görsel olmayan dosyanın 'türevi' ham baytların ikinci kopyası olurdu
        — disk boşuna iki katına çıkardı."""
        k = KusurBaslangicKaniti.objects.create(
            defect=self.kusur,
            video=SimpleUploadedFile('film.mp4', b'bu bir video degil ama gorsel de degil',
                                     content_type='video/mp4'))
        for ad in TUREV_BOYUTLARI:
            self.assertFalse(default_storage.exists(turev_yolu(k.video.name, ad)))

    # --- YOL DÖNÜŞÜMÜ ---

    def test_turev_yolu_daima_jpg(self):
        """Uzantı korunsaydı nginx .png'yi image/png diye sunar, içerik JPEG olurdu."""
        self.assertEqual(turev_yolu('kusurlar/baslangic/a.png', 'liste'),
                         'turev/liste/kusurlar/baslangic/a.jpg')

    def test_orijinal_yolu_tersini_verir(self):
        self.assertEqual(orijinal_yolu('turev/liste/kusurlar/baslangic/a.jpg'),
                         'kusurlar/baslangic/a.jpg')

    def test_orijinal_yolu_turev_olmayana_none(self):
        self.assertIsNone(orijinal_yolu('kusurlar/baslangic/a.jpg'))
        self.assertIsNone(orijinal_yolu('turev/olmayanboyut/a.jpg'))

    # --- GERİ DÜŞÜŞ: TÜREV YOKSA ORİJİNAL ---

    def test_turev_yoksa_orijinale_duser(self):
        """Kırık resim OLUŞAMAZ: türev silinirse ekran orijinali gösterir."""
        alan = self.kusur.initial_image
        default_storage.delete(turev_yolu(alan.name, 'liste'))
        self.assertEqual(turev_url(alan, 'liste'), alan.url)

    def test_bos_alan_bos_string(self):
        self.assertEqual(turev_url(None), '')

    # --- LİSTE KÜÇÜK RESMİ (eski C9) ---

    def test_kapak_url_turev_dondurur(self):
        """Panel 40x40 kutuya orijinali indiriyordu; artık 320 px türevi indirir."""
        self.assertIn('turev/liste/', self.kusur.kapak_url)

    def test_kapak_url_ilk_gorseli_tercih_eder(self):
        g = KusurIlkGorseli.objects.create(
            defect=self.kusur,
            image=SimpleUploadedFile('ilk.jpg', _jpeg_bayt((900, 900), (5, 90, 5)),
                                     content_type='image/jpeg'))
        self.assertIn('turev/liste/', self.kusur.kapak_url)
        self.assertIn(turev_yolu(g.image.name, 'liste'), self.kusur.kapak_url)


@override_settings(MEDIA_ROOT=GECICI, TUREV_ARKAPLAN=False)
class TurevleriUretKomutuTest(TestCase):
    """`turevleri_uret` — sinyalden ÖNCE yüklenmiş dosyalar için.

    Canlıda gerçek veriye karşı koşacak; yerel veritabanı boş olduğu için
    komutun asıl döngüsü yalnızca burada çalışıyor."""

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(GECICI, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.santiye = Santiye.objects.create(name='Komut Şantiyesi')
        self.sef = User.objects.create_user('komut_sef', password='Sifre12345!')
        p = self.sef.userprofile
        p.role = SantiyeRolu.objects.create(name='Şantiye Şefi', can_view_defects=True)
        p.santiye = self.santiye
        p.save()
        self.kusur = Kusur.objects.create(
            santiye=self.santiye, title='Komut kusuru', description='x',
            **_konum(self.santiye), created_by=self.sef, status='OPEN',
            initial_image=SimpleUploadedFile('komut.jpg', _jpeg_bayt(),
                                             content_type='image/jpeg'))
        # Sinyalin ürettiklerini sil: "eski dosya" durumunu taklit et.
        for ad in TUREV_BOYUTLARI:
            hedef = turev_yolu(self.kusur.initial_image.name, ad)
            if default_storage.exists(hedef):
                default_storage.delete(hedef)

    def _calistir(self, **kw):
        from io import StringIO
        from django.core.management import call_command
        cikti = StringIO()
        call_command('turevleri_uret', stdout=cikti, **kw)
        return cikti.getvalue()

    def test_kuru_calisma_dosya_yazmaz(self):
        cikti = self._calistir(kuru=True)
        self.assertIn('KURU ÇALIŞMA', cikti)
        for ad in TUREV_BOYUTLARI:
            self.assertFalse(
                default_storage.exists(turev_yolu(self.kusur.initial_image.name, ad)),
                '--kuru dosya yazmamalı')

    def test_eksik_turevleri_uretir(self):
        self._calistir()
        for ad in TUREV_BOYUTLARI:
            self.assertTrue(
                default_storage.exists(turev_yolu(self.kusur.initial_image.name, ad)))

    def test_orijinale_dokunmaz(self):
        with default_storage.open(self.kusur.initial_image.name, 'rb') as f:
            once = f.read()
        self._calistir()
        with default_storage.open(self.kusur.initial_image.name, 'rb') as f:
            self.assertEqual(f.read(), once, 'komut orijinali değiştirmiş')

    def test_ikinci_calisma_yeniden_uretmez(self):
        self._calistir()
        cikti = self._calistir()
        self.assertIn('zaten vardı: 1', cikti)


@override_settings(MEDIA_ROOT=GECICI, TUREV_ARKAPLAN=False, MEDYA_X_ACCEL=True)
class TurevYetkiTest(TestCase):
    """Türevin görünürlüğü ORİJİNALİNKİYLE aynıdır — küçük kopya, büyüğünün
    göremediği kimseye gösterilmemelidir."""

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(GECICI, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.client = Client()
        self.santiye = Santiye.objects.create(name='Yetki Şantiyesi')
        usta_rol = SantiyeRolu.objects.create(
            name='Taşeron Usta', can_view_defects=True, can_upload_completed_image=True)

        def _kur(ad, rol):
            u = User.objects.create_user(ad, password='Sifre12345!')
            p = u.userprofile
            p.role = rol
            p.santiye = self.santiye
            p.save()
            p.santiyeler.add(self.santiye)
            return u

        self.usta = _kur('turev_usta', usta_rol)
        self.baska = _kur('turev_usta2', usta_rol)

        self.kusur = Kusur.objects.create(
            santiye=self.santiye, title='Yetkili türev', description='x',
            **_konum(self.santiye), created_by=self.usta,
            assigned_to=self.usta, status='OPEN',
            initial_image=SimpleUploadedFile('yetki.jpg', _jpeg_bayt(),
                                             content_type='image/jpeg'))
        self.turev = turev_yolu(self.kusur.initial_image.name, 'liste')

    def test_atanan_usta_turevi_acar(self):
        self.client.login(username='turev_usta', password='Sifre12345!')
        self.assertEqual(self.client.get('/media/' + self.turev).status_code, 200)

    def test_baska_usta_turevi_ACAMAZ(self):
        """Asıl korunan hata: orijinal kapalı ama türev açık kalsaydı, küçük
        kopya üzerinden aynı bilgi sızardı."""
        self.client.login(username='turev_usta2', password='Sifre12345!')
        self.assertEqual(self.client.get('/media/' + self.turev).status_code, 404)

    def test_anonim_turevi_acamaz(self):
        self.assertNotEqual(self.client.get('/media/' + self.turev).status_code, 200)

    def test_png_orijinalin_turevi_de_yetkilendirilir(self):
        """Türev daima .jpg; orijinalin uzantısı geri getirilemez. Eşleştirme
        uzantısız gövde + '.' ile yapılır — nokta olmasaydı 'foto.' araması
        'foto2.jpg' ile eşleşir ve YANLIŞ kaydın yetkisi uygulanırdı."""
        img = Image.new('RGBA', (800, 800), (1, 2, 3, 255))
        t = io.BytesIO()
        img.save(t, format='PNG')
        k = Kusur.objects.create(
            santiye=self.santiye, title='PNG kusur', description='x',
            **_konum(self.santiye), created_by=self.usta,
            assigned_to=self.usta, status='OPEN',
            initial_image=SimpleUploadedFile('seffaf.png', t.getvalue(),
                                             content_type='image/png'))
        turev = turev_yolu(k.initial_image.name, 'liste')
        self.assertTrue(turev.endswith('.jpg'))

        self.client.login(username='turev_usta', password='Sifre12345!')
        self.assertEqual(self.client.get('/media/' + turev).status_code, 200)
        self.client.logout()
        self.client.login(username='turev_usta2', password='Sifre12345!')
        self.assertEqual(self.client.get('/media/' + turev).status_code, 404)
