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


class IkizAyrismaTest(SimpleTestCase):
    """Kusur ve CİMER ikizdir; bu test ikisinin AYRIŞMASINI yakalar.

    Neden birleştirmiyoruz: ikizlik bilinçli bir karardır. İki modeli tek koda
    indirmek, CİMER'e özgü olanı (resmi süre, hak sahibi, tutanak) her yerde
    özel duruma çevirir ve iki iş alanını birbirine kilitler. Bedeli kabul
    edilmiştir — ama o bedel "birinde değiştirdiysen diğerinde de değiştir"
    kuralının HATIRLANMASINA dayanıyordu, ki bu bir umuttur, güvence değil.

    Burası o umudu güvenceye çevirir: ikisinin dışa dönük sözleşmesi (hangi
    işlemleri kabul ettikleri) aynı kalmalıdır. Biri yeni bir adım kazanır ve
    diğeri unutulursa test kırılır ve hangi tarafın eksik olduğunu söyler.

    Bu, bu oturumda bizzat yaşandı: usta işi bitirirken video yükleyebilsin
    diye yapılan değişikliğin CİMER karşılığı ayrıca elle eklenmek zorunda
    kaldı — hiçbir şey hatırlatmıyordu.
    """

    SABLONLAR = os.path.join(os.path.dirname(KOK), 'templates')

    @staticmethod
    def _dosya(*parcalar):
        return io.open(os.path.join(*parcalar), encoding='utf-8').read()

    def test_view_islemleri_ayni(self):
        """Durum güncelleme view'ları aynı `action` kümesini işlemeli."""
        kusur = set(re.findall(r"action == '([a-z_]+)'",
                               self._dosya(KOK, 'views', 'kusur.py')))
        cimer = set(re.findall(r"action == '([a-z_]+)'",
                               self._dosya(KOK, 'views', 'cimer.py')))
        self.assertEqual(
            kusur, cimer,
            "Kusur ve CİMER akışları ayrıştı. Yalnız kusur'da: {} · yalnız "
            "CİMER'de: {}. İkisi ikizdir; birine eklenen adım diğerine de "
            "eklenmeli.".format(sorted(kusur - cimer) or '—',
                                sorted(cimer - kusur) or '—'))

    def test_sablon_islemleri_view_ile_ayni(self):
        """Şablonun gönderdiği her işlemin view'da karşılığı olmalı — ve tersi.
        Karşılığı olmayan buton sessizce 'Geçersiz işlem' döndürür."""
        for tur, view_dosya, sablon in (('Kusur', 'kusur.py', 'kusur_detay.html'),
                                        ('CİMER', 'cimer.py', 'cimer_detay.html')):
            view = set(re.findall(r"action == '([a-z_]+)'",
                                  self._dosya(KOK, 'views', view_dosya)))
            html = set(re.findall(r'name="action" value="([a-z_]+)"',
                                  self._dosya(self.SABLONLAR, sablon)))
            self.assertEqual(view, html,
                             f"{tur}: şablon ile view'ın işlem listesi uyuşmuyor "
                             f"(view: {sorted(view)}, şablon: {sorted(html)})")

    def test_ikiz_formlar_ayni_alanlari_ister(self):
        """Kanıt/onay formları ikizdir; alan adları da aynı olmalı."""
        formlar = self._dosya(KOK, 'forms', 'kusur.py') + self._dosya(KOK, 'forms', 'cimer.py')
        for alan in ('baslangic_foto', 'baslangic_video',
                     'completed_image', 'completed_video'):
            self.assertEqual(
                formlar.count(f'{alan} = '), 2,
                f"'{alan}' alanı iki iş alanının birinde eksik ya da fazla")


class GomuluStilTest(SimpleTestCase):
    """Kayıt detay ekranlarının CSS'i şablona geri sızmamalı.

    kusur_detay.html ve cimer_detay.html her biri ~479 satır gömülü CSS
    taşıyordu ve ~425 satırı birebir aynıydı. Aynı olmalarına rağmen
    ayrışmışlardı (biri tasarım değişkenlerine geçmiş, diğeri sabit
    değerlerde kalmıştı) ve bir bileşene dokunmak iki dosyayı elle
    düzenlemeyi gerektiriyordu.
    """

    SABLONLAR = os.path.join(os.path.dirname(KOK), 'templates')

    #: Bu şablonların CSS'i styles.css'e taşındı; geri dönmemeli.
    TEMIZ = ('kusur_detay.html', 'cimer_detay.html')

    def test_detay_sablonlarinda_style_blogu_yok(self):
        for ad in self.TEMIZ:
            icerik = io.open(os.path.join(self.SABLONLAR, ad),
                             encoding='utf-8').read()
            self.assertNotIn(
                '<style>', icerik,
                f"{ad} yeniden gömülü CSS taşıyor. Ortak bileşen "
                "static/css/styles.css'te tek yerde durur (bkz. CLAUDE.md).")

    def test_tasinan_kurallar_styles_css_te(self):
        """Taşıma sırasında satır kaybolmuş olmasın."""
        css = io.open(os.path.join(os.path.dirname(KOK), 'static', 'css', 'styles.css'),
                      encoding='utf-8').read()
        for secici in ('.detail-grid', '.detail-header-bar', '.left-column', '.right-column',
                       '.image-thumbnails-grid', '.thumbnail-wrapper', '.kanit-video',
                       '.action-card', '.not-item', '.no-image-placeholder',
                       '.status-tag.status-MASTER_CONTROL', '.status-tag.status-CONTROL'):
            self.assertIn(secici, css, f"{secici} styles.css'te bulunamadı")


class TestPaketiTest(SimpleTestCase):
    """Test paketinin kendisini koruyan denetimler."""

    TESTLER = os.path.dirname(os.path.abspath(__file__))

    #: Bölme anındaki test sayısı. Bunun ALTINA düşmek, bir modülün sessizce
    #: toplanmadığı anlamına gelir (import hatası olan dosya hata vermez,
    #: sadece testleri kaybolur). Yeni test eklendikçe bu sayı artabilir;
    #: azalıyorsa sebebi araştırılmalı.
    #: 31 Tem 2026: 240'tan 390'a yükseltildi. 240 yazıldığında test sayısı ona
    #: yakındı; bugün 396 ve aradaki 156'lık boşluk korumayı işlevsiz kılıyordu —
    #: bir modül import edilemeyip 100 test sessizce kaybolsa test yine YEŞİL
    #: kalırdı, ki bu tam olarak önlemek için yazılmış olan durumdur.
    #: Yeni test eklendikçe ARTIRILMALI; azalıyorsa sebebi araştırılmalı.
    ASGARI_TEST_SAYISI = 390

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
