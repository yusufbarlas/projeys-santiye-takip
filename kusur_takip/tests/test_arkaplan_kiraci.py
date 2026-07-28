# -*- coding: utf-8 -*-
"""C15 — arka plan iş parçacıklarında kiracı (firma) veritabanı izolasyonu.

Korunan hata: aktif firma veritabanı `threading.local` içinde tutulur; YENİ bir
iş parçacığı bunu DEVRALMAZ ve `aktif_db()` varsayılana ('default') düşer. Kod
çalışır, hata vermez, ama YANLIŞ VERİTABANINA yazar — çok kiracılı bir sistemde
bu bir izolasyon ihlalidir.

Gerçek örneği `push.py` idi: ölü push abonelikleri arka planda siliniyordu; temizlik
firmanın veritabanında değil `default`ta çalışıyordu. Yani firmanın ölü kayıtları
hiç silinmiyor, `default`ta aynı numaralı satırlar varsa yanlışlıkla siliniyordu.
"""
import threading

from django.test import SimpleTestCase
from kusur_takip.tenant import (VARSAYILAN_DB, aktif_db, aktif_db_ayarla,
                                aktif_db_sifirla, arkaplan_calistir)


class ArkaplanKiraciTest(SimpleTestCase):
    """Veritabanına dokunmaz — yalnız alias'ın taşınıp taşınmadığına bakar."""

    def tearDown(self):
        aktif_db_sifirla()

    @staticmethod
    def _thread_icinde_gorulen(baslatici):
        """`baslatici(hedef)` ile bir iş parçacığı başlatır ve içeride görülen
        aktif alias'ı döndürür."""
        gorulen = []
        is_parcacigi = baslatici(lambda: gorulen.append(aktif_db()))
        is_parcacigi.join(10)
        return gorulen[0] if gorulen else None

    def test_duz_thread_alias_KAYBEDER(self):
        """Yardımcının NEDEN gerektiğini belgeler.

        Bu test 'düz Thread bozuk' demiyor — Python'un davranışı bu. Ama bu
        davranış bu projede sessiz bir izolasyon ihlaline yol açtığı için
        yazılı olarak duruyor: biri arkaplan_calistir yerine düz Thread
        kullanmaya kalkarsa neyi kaybedeceğini burada görür."""
        aktif_db_ayarla('firma_deneme')

        def _duz(hedef):
            t = threading.Thread(target=hedef)
            t.start()
            return t

        self.assertEqual(self._thread_icinde_gorulen(_duz), VARSAYILAN_DB,
                         'düz Thread varsayılana düşmeli (hatanın kaynağı bu)')

    def test_arkaplan_calistir_alias_TASIR(self):
        aktif_db_ayarla('firma_deneme')
        self.assertEqual(self._thread_icinde_gorulen(arkaplan_calistir),
                         'firma_deneme')

    def test_alias_ayarli_degilse_varsayilan(self):
        aktif_db_sifirla()
        self.assertEqual(self._thread_icinde_gorulen(arkaplan_calistir),
                         VARSAYILAN_DB)

    def test_cagiran_is_parcacigi_etkilenmez(self):
        """Arka plan işi bittiğinde çağıranın alias'ı bozulmamalı."""
        aktif_db_ayarla('firma_deneme')
        arkaplan_calistir(lambda: None).join(10)
        self.assertEqual(aktif_db(), 'firma_deneme')

    def test_hedef_patlarsa_thread_temizlenir(self):
        """Hedef hata atsa bile sarmal alias'ı sıfırlar ve bağlantıyı kapatır.

        Hata BİLEREK yutulmuyor: arka planda patlayan bir iş stderr'e düşmeli ki
        canlıda `journalctl` ile görülebilsin. Burada yalnız test çıktısı
        kirlenmesin diye excepthook geçici olarak susturuluyor."""
        eski = threading.excepthook
        threading.excepthook = lambda *a, **k: None
        try:
            arkaplan_calistir(lambda: 1 / 0).join(10)
        finally:
            threading.excepthook = eski
        self.assertEqual(aktif_db(), VARSAYILAN_DB)


class PushArkaplanKullanimTest(SimpleTestCase):
    """push.py düz Thread'e geri dönerse yakalar (yaşanmış hata)."""

    def test_push_duz_thread_kullanmaz(self):
        """`import threading`in YOKLUĞUNA bakılıyor, 'threading.Thread' metnine
        değil: o metin dosyanın açıklama yorumunda geçiyor ve metin araması
        kendi yorumumuzu yakalayıp yanlış alarm veriyordu (bir kez yaşandı)."""
        import re
        from pathlib import Path
        from django.conf import settings
        kaynak = (Path(settings.BASE_DIR) / 'kusur_takip' / 'push.py').read_text(
            encoding='utf-8')
        self.assertIsNone(re.search(r'^\s*import threading', kaynak, re.M),
                          'push.py arka plan işi için arkaplan_calistir kullanmalı')
        self.assertIn('arkaplan_calistir(', kaynak)
