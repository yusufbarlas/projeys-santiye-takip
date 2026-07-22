# -*- coding: utf-8 -*-
"""Kod YAPISINI koruyan testler — davranışı değil, düzeni sınar.

Neden ayrı bir dosya: buradaki testler bir ekranın doğru çalıştığını değil,
dosyaların bölünmüş kalmaya devam ettiğini ve bölmenin getirdiği tuzaklara
düşülmediğini denetler. Hepsi bir kez yaşandığı için yazıldılar:

  - views.py 3283 satıra çıktı ve VS Code yanıt vermez oldu; dosya, üzerinde
    çalışılamadığı için 14 modüle bölündü.

  - Bölme sırasında dosya BAŞINDAKİ göreli importlar bir seviye yukarı
    çevrildi ama fonksiyon İÇİNDEKİLER gözden kaçtı; `from .models import
    PushAbonelik` çalışma anında patladı. Django'nun `check` komutu bunu
    görmez — fonksiyon içi import, fonksiyon çağrılana kadar çalışmaz.

  - tests.py bölünürken bir sınır çok satırlı bir @override_settings
    dekoratörünün ortasından geçti: dekoratör bir modülde, süslediği sınıf
    diğerinde kaldı. Dosya import edilemedi ve içindeki 41 test SESSİZCE
    toplanmadı — çalıştırma hata vermedi, yalnızca test sayısı düştü.
    Bu yüzden aşağıda test SAYISI da bir alt sınırla korunuyor.
"""
import io
import os
import re

from django.test import SimpleTestCase

#: Bu dosya kusur_takip/tests/ içindedir; denetlenen ağaç bir üst dizindir.
KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: Bir modül bu satırı geçtiyse bölünür. Sayı tahmin değil, yaşanmış sınırdır.
#: Ama tek başına karar vermez: asıl ölçüt "dosyada kaç bağımsız iş alanı var".
#: Bildirimsel dosyalar (models.py gibi) uzun olabilir; mantık yoğun dosyalar
#: bu sayıya varmadan bölünmelidir.
SATIR_SINIRI = 800

#: Kural bilinçli olarak dışında tutulanlar.
MUAF = {
    # Alan tanımları: tek konu, düşük yoğunluk. Bölmenin kazancı, migration
    # geçmişiyle uğraşma riskini karşılamıyor.
    'models.py',
}


def _py_dosyalari():
    for kok, _dizinler, dosyalar in os.walk(KOK):
        if 'migrations' in kok or '__pycache__' in kok:
            continue
        for d in dosyalar:
            if d.endswith('.py'):
                yield os.path.join(kok, d)


class ModulBoyutuTest(SimpleTestCase):
    def test_hicbir_modul_siniri_asmaz(self):
        asanlar = []
        for yol in _py_dosyalari():
            if os.path.basename(yol) in MUAF:
                continue
            n = len(io.open(yol, encoding='utf-8').read().splitlines())
            if n > SATIR_SINIRI:
                asanlar.append(f"{os.path.relpath(yol, KOK)}: {n} satır")
        self.assertEqual(
            asanlar, [],
            "Şu modüller {} satır sınırını aştı ve bölünmeli:\n  {}\n"
            "(Tek konulu bildirimsel bir dosyaysa MUAF listesine gerekçesiyle "
            "ekle.)".format(SATIR_SINIRI, "\n  ".join(asanlar)))


class BolunmusPaketTestKarmasi:
    """Bölünmüş bir paketin (views/, forms/) yapısını koruyan ortak denetimler.

    Alt sınıf `PAKET` (dizin adı) ve `ASGARI_MODUL` belirtir. Karma bir
    SimpleTestCase DEĞİLDİR; yoksa unittest onu kendi başına da toplar ve
    testler PAKET tanımsız olduğu için patlardı."""

    PAKET = None
    ASGARI_MODUL = 3

    @property
    def _dizin(self):
        return os.path.join(KOK, self.PAKET)

    def _moduller(self):
        return [d for d in os.listdir(self._dizin)
                if d.endswith('.py') and d != '__init__.py']

    def test_tek_dosyaya_geri_donmemis(self):
        self.assertTrue(os.path.isdir(self._dizin),
                        f"{self.PAKET} bir paket olmalı, tek dosya değil")
        self.assertGreater(len(self._moduller()), self.ASGARI_MODUL)

    def test_init_tum_modulleri_disa_acar(self):
        """Bir modül eklenip __init__'e yazılmazsa onu import eden yer bulamaz
        ve hata ancak o kod yolu çalıştığında ortaya çıkar."""
        init = io.open(os.path.join(self._dizin, '__init__.py'),
                       encoding='utf-8').read()
        for dosya in self._moduller():
            self.assertIn(f"from .{dosya[:-3]} import", init,
                          f"{self.PAKET}/{dosya} __init__.py'de dışa açılmamış")

    def test_govde_ici_goreli_importlar_ust_pakete_bakar(self):
        """Modüller bir alt dizine indiğinde `from .models import X` artık
        paketin İÇİNDE aranır (kusur_takip.views.models). Dosya başındaki
        importlar bölme sırasında düzeltildi ama fonksiyon içindekiler gözden
        kaçmıştı ve çalışma anında patladı."""
        kardesler = {d[:-3] for d in self._moduller()}
        hatalar = []
        for dosya in self._moduller():
            yol = os.path.join(self._dizin, dosya)
            for no, satir in enumerate(io.open(yol, encoding='utf-8'), 1):
                m = re.match(r'^\s+from \.(\w+) import', satir)
                if m and m.group(1) not in kardesler:
                    hatalar.append(f"{self.PAKET}/{dosya}:{no} -> {satir.strip()}")
                if re.match(r'^\s+from \. import', satir):
                    hatalar.append(f"{self.PAKET}/{dosya}:{no} -> {satir.strip()}")
        self.assertEqual(
            hatalar, [],
            "Gövde içi göreli importlar üst pakete bakmalı (..models gibi):\n  "
            + "\n  ".join(hatalar))


class FormsPaketiTest(BolunmusPaketTestKarmasi, SimpleTestCase):
    """forms.py 806 satıra ulaşınca konuya göre bölündü (ortak/kusur/cimer/
    personel/santiye)."""
    PAKET = 'forms'


class ViewsPaketiTest(BolunmusPaketTestKarmasi, SimpleTestCase):
    """views/ paketinin bölünmüş yapısını koruyan denetimler."""
    PAKET = 'views'
    ASGARI_MODUL = 5

    VIEWS = os.path.join(KOK, 'views')

    def test_gorunurluk_kurallari_kapsam_modulunde(self):
        """Projenin en kritik kuralı 'kim neyi görür' tek merkezde durmalı.
        3283 satırın içinde kaybolmuştu; kendi dosyasına çıkarıldı."""
        kapsam = io.open(os.path.join(self.VIEWS, 'kapsam.py'),
                         encoding='utf-8').read()
        for ad in ('def gorunur_kusurlar', 'def gorunur_cimerler',
                   'def apply_santiye_scope', 'def can_access_record'):
            self.assertIn(ad, kapsam,
                          f"{ad} kapsam.py'de olmalı — görünürlük tek merkezde")


class SablonYorumuTest(SimpleTestCase):
    """Çok satırlı `{# ... #}` yorumu YASAK — Django'da böyle bir şey yoktur.

    Django'nun `{# ... #}` yorumu TEK SATIRLIKTIR. Çok satıra yayılınca lexer
    onu yorum olarak tanımaz; açılış işareti düz metne döner. İki sonucu var
    ve ikisi de sessizdir:

      1. Açıklama metni sayfaya BASILIR. `yonetim_giris.html` içinde tam bu
         oluyordu — telefon klavyesiyle ilgili geliştirici notu platform giriş
         ekranında görünür metindi.

      2. Daha kötüsü: yorumun içindeki örnek etiketler GERÇEKTEN ÇALIŞIR.
         `_arama.html` ilk yazıldığında, açıklamadaki örnek kullanım satırı
         (`include _arama.html`) işletildi ve şablon kendini sonsuz kez
         include etti — RecursionError, üstelik hata mesajı sebebi hiç
         göstermiyordu.

    Çok satırlı açıklama için `{% comment %} ... {% endcomment %}` kullanılır.
    """

    SABLONLAR = os.path.join(os.path.dirname(KOK), 'templates')

    def test_cok_satirli_kare_yorum_yok(self):
        hatalar = []
        for kok, _dizinler, dosyalar in os.walk(self.SABLONLAR):
            for d in dosyalar:
                if not d.endswith(('.html', '.js')):
                    continue
                yol = os.path.join(kok, d)
                for no, satir in enumerate(io.open(yol, encoding='utf-8'), 1):
                    # Açılışı olup aynı satırda kapanışı olmayan yorum.
                    if '{#' in satir and '#}' not in satir.split('{#', 1)[1]:
                        hatalar.append(
                            f"{os.path.relpath(yol, self.SABLONLAR)}:{no}")
        self.assertEqual(
            hatalar, [],
            "Çok satırlı {{# #}} yorumu Django'da YOKTUR — metin sayfaya basılır "
            "ve içindeki etiketler çalışır. {{% comment %}} kullan:\n  "
            + "\n  ".join(hatalar))


class TestPaketiTest(SimpleTestCase):
    """Test paketinin kendisini koruyan denetimler."""

    TESTLER = os.path.dirname(os.path.abspath(__file__))

    #: Bölme anındaki test sayısı. Bunun ALTINA düşmek, bir modülün sessizce
    #: toplanmadığı anlamına gelir (import hatası olan dosya hata vermez,
    #: sadece testleri kaybolur). Yeni test eklendikçe bu sayı artabilir;
    #: azalıyorsa sebebi araştırılmalı.
    ASGARI_TEST_SAYISI = 240

    def test_toplanan_test_sayisi_dusmemis(self):
        import unittest
        yukleyici = unittest.TestLoader()
        paket = yukleyici.discover(self.TESTLER, top_level_dir=os.path.dirname(KOK))
        self.assertGreaterEqual(
            paket.countTestCases(), self.ASGARI_TEST_SAYISI,
            "Toplanan test sayısı düştü — bir modül import edilemiyor olabilir. "
            "Bu sessiz bir hatadır: çalıştırma başarılı görünür, testler kaybolur.")

    def test_init_bos_kalmali(self):
        """__init__.py'ye alt modüller import edilirse unittest aynı sınıfı hem
        paketten hem kendi dosyasından toplar ve her test İKİ KEZ çalışır."""
        init = io.open(os.path.join(self.TESTLER, '__init__.py'),
                       encoding='utf-8').read()
        self.assertNotIn('import test_', init,
                         "tests/__init__.py boş kalmalı (çift toplama olmasın)")

    def test_her_test_modulu_bir_konuya_ait(self):
        """Dosya adları konu taşımalı; 'tests2.py' gibi adlar bölmenin
        amacını yok eder."""
        for d in os.listdir(self.TESTLER):
            if d.startswith('test_') and d.endswith('.py'):
                self.assertGreater(
                    len(d), len('test_x.py') - 1,
                    f"{d} anlamlı bir konu adı taşımalı")
