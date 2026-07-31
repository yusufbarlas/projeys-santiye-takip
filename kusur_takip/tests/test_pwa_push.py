# -*- coding: utf-8 -*-
"""PWA kabuğu, web push abonelikleri ve eşzamanlı yazma."""
from django.contrib.auth.models import User
from django.test import TestCase, RequestFactory, Client, override_settings
from django.urls import reverse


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


class OnbellekSurumlemeTest(TestCase):
    """O6 — service worker önbelleği damgalı adresle çalışmalı.

    Korunan hata: `cache.match(istek, { ignoreSearch: true })` adresin ?v=<mtime>
    damgasını YOK SAYIYORDU. Sonuç: styles.css değişip adresi değiştiği hâlde
    service worker eski kopyayı "aynı dosya" sanıp vermeye devam ediyor, yeni
    tasarım kullanıcıya HİÇ ulaşmıyordu. Tek çare `SURUM`'u elle artırıp tüm
    kabuğu silmekti — bir dosya değişince her şeyin yeniden inmesinin sebebi buydu.

    Bu testler iki şeyi korur: (1) ignoreSearch geri gelmesin, (2) kullanıcıya
    giden her statik adres damgalı olsun — damgasız kalan bir varlık sessizce
    bayatlar ve bunu kimse fark etmez.
    """

    def setUp(self):
        self.client = Client()

    def _sw(self):
        return self.client.get(reverse('service_worker')).content.decode()

    def _sw_kod(self):
        """sw.js'in yalnız KODU — açıklama satırları atılmış.

        Gerekli, çünkü dosyanın başındaki O6 açıklaması hatayı anlatabilmek için
        'ignoreSearch' kelimesini kaçınılmaz olarak yazıyor. Ham metinde arama
        yapan bir test, açıklamayı kusur sanıp kalıcı olarak kırmızı kalırdı.
        """
        return '\n'.join(
            s for s in self._sw().splitlines() if not s.strip().startswith('//')
        )

    def test_ignoresearch_kullanilmaz(self):
        """ignoreSearch damgayı yok sayar → kalıcı bayatlama. Asla geri gelmemeli."""
        self.assertNotIn('ignoreSearch', self._sw_kod())

    def test_cekirdek_varliklar_damgali(self):
        """Önden saklanan çekirdek damgasız olursa bir daha hiç tazelenmez."""
        kod = self._sw_kod()
        for varlik in ('css/styles.css', 'icons/icon-192.png', 'icons/icon-512.png'):
            satirlar = [s for s in kod.splitlines() if varlik in s]
            self.assertTrue(satirlar, f'{varlik} çekirdekte bulunamadı')
            for s in satirlar:
                self.assertIn('?v=', s, f'{varlik} damgasız — sessizce bayatlar')

    def test_sw_damgasi_dosyanin_gercek_damgasiyla_ayni(self):
        """sw.js içindeki damga `static_v`'nin ürettiğiyle birebir aynı olmalı.

        Bu eşitlik, service worker'ın KENDİ KENDİNİ sürümlemesini sağlar: styles.css
        değişince damga değişir, damga sw.js'in içinde olduğu için sw.js'in baytları
        değişir, tarayıcı farkı görüp yeni service worker'ı kendiliğinden kurar.
        Elle `SURUM` artırma zorunluluğunu ortadan kaldıran mekanizma budur.
        """
        from kusur_takip.templatetags.cache_bust import static_v
        beklenen = static_v('css/styles.css')
        self.assertIn('?v=', beklenen, 'static_v damga üretmedi — dosya yolu yanlış olabilir')
        self.assertIn(beklenen, self._sw())

    def test_eski_surum_temizligi_var(self):
        """Birebir eşleşmede her sürüm ayrı kayıt olur; temizlenmezse önbellek şişer."""
        self.assertIn('eskiSurumleriBirak', self._sw())

    def test_manifest_ikonlari_damgali(self):
        import json
        veri = json.loads(self.client.get(reverse('manifest')).content.decode())
        for ikon in veri['icons']:
            self.assertIn('?v=', ikon['src'], f"{ikon['src']} damgasız")

    def test_offline_sayfasi_damgali_statik_kullanir(self):
        """Çevrimdışı sayfası da önbellekten gelir; damgasız CSS'i sonsuza dek bayat kalır."""
        icerik = self.client.get(reverse('offline')).content.decode()
        self.assertIn('css/styles.css?v=', icerik)
        self.assertIn('icons/icon-192.png?v=', icerik)

    def test_base_apple_touch_icon_damgali(self):
        User.objects.create_superuser('admin_v', 'v@v.com', 'Sifre12345!')
        self.client.login(username='admin_v', password='Sifre12345!')
        icerik = self.client.get(reverse('dashboard')).content.decode()
        self.assertIn('apple-touch-icon.png?v=', icerik)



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


class OnbellekBasligiTest(TestCase):
    """O7 (31 Tem) — PWA kabuk adresleri tarayıcı önbelleğine alınabilmeli.

    Korunan ölçüm: bu başlıklar YOKKEN tek kullanıcının bir saatinde
    `sw.js` 36, `manifest.json` 36 kez indi — 29 sayfa görüntüleme için
    72 gereksiz istek (ve `tenant.py` yüzünden 72 gereksiz master-DB sorgusu).
    Başlık silinirse o israf sessizce geri gelir; bu testler onu yakalar.
    """

    def setUp(self):
        self.client = Client()

    @staticmethod
    def _max_age(response):
        """Cache-Control içindeki max-age'i saniye olarak döndürür (yoksa None)."""
        import re
        cc = response.get('Cache-Control', '')
        m = re.search(r'max-age=(\d+)', cc)
        return int(m.group(1)) if m else None

    def test_manifest_onbelleklenebilir(self):
        r = self.client.get(reverse('manifest'))
        sure = self._max_age(r)
        self.assertIsNotNone(
            sure,
            "manifest.json'da Cache-Control/max-age YOK — tarayıcı her gezinmede "
            "yeniden indirir (O7 öncesi durum, ölçülen israfın yarısı).")
        self.assertGreaterEqual(
            sure, 60 * 60,
            "manifest.json içeriği sabit; bu kadar kısa önbellek kazancı yok eder.")

    def test_service_worker_onbelleklenebilir(self):
        r = self.client.get(reverse('service_worker'))
        self.assertIsNotNone(
            self._max_age(r),
            "sw.js'te Cache-Control/max-age YOK — her gezinmede yeniden iner.")

    def test_service_worker_onbellegi_KISA_kalmali(self):
        """⚠️ Bu testin varlık sebebi O6'yı korumak.

        O6, `SURUM`u elle artırma zorunluluğunu kaldırdı: bir varlık değişince
        `sw.js`in baytları değişiyor ve tarayıcı yeni service worker'ı kendiliğinden
        kuruyor. `sw.js` uzun süre önbellekte tutulursa bu mekanizma **çalışmaz** —
        deploy edilen düzeltme, süre dolana kadar kullanıcıya HİÇ ulaşmaz.
        Sessiz hata: her şey yeşil görünür, kullanıcı eski kodu kullanmaya devam eder.

        Tarayıcılar service worker betiği için max-age'i zaten en fazla 24 saat
        onurlandırır; alt sınır bizim kendi kararımızdır.
        """
        sure = self._max_age(self.client.get(reverse('service_worker')))
        self.assertIsNotNone(sure, "sw.js'te max-age yok")
        self.assertLessEqual(
            sure, 60 * 60,
            f"sw.js önbelleği {sure} sn — çok uzun. Deploy edilen bir düzeltmenin "
            "cihaza inmesi bu kadar gecikir ve O6'nın kendiliğinden güncelleme "
            "kazanımı kaybolur.")

    def test_manifest_sw_den_UZUN_onbelleklenir(self):
        """İkisi aynı süreye çekilirse biri yanlıştır: manifest neredeyse hiç
        değişmez, sw.js her deploy'da değişebilir."""
        self.assertGreater(
            self._max_age(self.client.get(reverse('manifest'))),
            self._max_age(self.client.get(reverse('service_worker'))),
            "manifest.json, sw.js'ten daha uzun önbelleklenmeli.")
