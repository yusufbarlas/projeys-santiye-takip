# -*- coding: utf-8 -*-
"""Çok kiracılı yapı: subdomain yönlendirme, vitrin kapsamı, platform
paneli, firma veritabanı izolasyonu.

DİKKAT: middleware çalışma anında firma bağlantısı ekler; test sonunda
connections.databases'ten silinmezse Django sınıf kapanışında çöker
(bkz. _firma_baglantilarini_temizle)."""
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.http import HttpResponse
from django.test import TestCase, RequestFactory, Client, override_settings
from firmalar.models import DemoTalebi, Firma
from kusur_takip.management.commands.kurulum import ORTAK_HESAPLAR, ROLLER, admin_sifresi
from kusur_takip.models import Santiye, SantiyeRolu, Kusur, CimerSikayet, Puantaj, Mola, AyrilanPersonel, AtamaSuresi, Ada, Blok, Daire, Mahal, KusurGecmisi, CimerSikayetGecmisi, Bildirim
from kusur_takip.routers import FirmaRouter
from kusur_takip.tenant import KAPSAM_GELISTIRME, KAPSAM_KIRACI, KAPSAM_VITRIN, SubdomainFirmaMiddleware, aktif_db, firma_db, istek_kapsami, subdomain_coz
import io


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
