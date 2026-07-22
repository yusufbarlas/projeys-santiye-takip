# -*- coding: utf-8 -*-
"""PWA kabuğu, web push abonelikleri ve eşzamanlı yazma."""
from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase, RequestFactory, Client, override_settings
from django.urls import reverse
from kusur_takip import views
from kusur_takip.models import Santiye, SantiyeRolu, Kusur, CimerSikayet, Puantaj, Mola, AyrilanPersonel, AtamaSuresi, Ada, Blok, Daire, Mahal, KusurGecmisi, CimerSikayetGecmisi, Bildirim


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
