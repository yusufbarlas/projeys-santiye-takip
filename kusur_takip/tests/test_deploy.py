# -*- coding: utf-8 -*-
"""Deploy yapılandırmasını koruyan testler (O1, 31 Tem 2026).

Neden ayrı dosya: buradakiler Django kodunu değil, `deploy/` altındaki
sunucu yapılandırmasını denetler. Kendi iş alanı olduğu için baştan kendi
modülünde açıldı (bkz. CLAUDE.md — modül boyutu kuralı).

Korunan şey: **kesintisiz yayın (`systemctl reload`)** sessizce bozulabilir.
`ExecReload` HUP gönderir; HUP'ın yeni kodu alabilmesi gunicorn'un uygulamayı
master'da import ETMEMESİNE bağlıdır. Biri `ExecStart`'a `--preload` eklerse:

  - `systemctl reload santiye` hâlâ **başarılı** döner (çıkış kodu 0),
  - servis `active (running)` görünür,
  - site 200 döner,
  - ama worker'lar **ESKİ kodu** taşımaya devam eder.

Yani deploy inmiş *görünür*, inmemiştir. Hiçbir yerde hata çıkmaz — bu testin
tek varlık sebebi o sessizliği kırmaktır.
"""
import io
import os
import re

from django.test import SimpleTestCase

#: Bu dosya kusur_takip/tests/ içinde; depo kökü iki üst dizindir.
DEPO_KOKU = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UNIT_DOSYASI = os.path.join(DEPO_KOKU, 'deploy', 'santiye.service')


def _unit_metni():
    return io.open(UNIT_DOSYASI, encoding='utf-8').read()


def _unit_direktifleri():
    """Unit dosyasını YORUMSUZ döndürür.

    Bu ayıklama şart: yukarıdaki dosyanın açıklama satırlarında `--preload`
    kelimesi defalarca geçiyor (tam da tehlikeli olduğu için). Yorumlar
    ayıklanmazsa test, tuzağı ANLATAN yorumu tuzağın kendisi sanar ve
    boşuna kırmızı olur. Aynı hata O6'da (sw.js) bir kez yaşandı.

    Ayrıca ters bölü ile bölünmüş satırlar birleştirilir; yoksa `--preload`
    ExecStart'ın ikinci satırına yazıldığında gözden kaçabilir.
    """
    satirlar = []
    for satir in _unit_metni().splitlines():
        s = satir.strip()
        if s.startswith('#') or s.startswith(';'):
            continue
        satirlar.append(satir)
    birlesik = '\n'.join(satirlar)
    # "ExecStart=... \<yeni satır>    --flag" -> tek satır
    return re.sub(r'\\\s*\n\s*', ' ', birlesik)


class SystemdUnitTest(SimpleTestCase):
    """O1 — `systemctl reload` kesintisiz olmalı ve öyle KALMALI."""

    def test_unit_dosyasi_var(self):
        self.assertTrue(os.path.exists(UNIT_DOSYASI),
                        f"{UNIT_DOSYASI} bulunamadı — deploy yapılandırması depoda tutulur.")

    def test_execreload_tanimli(self):
        """ExecReload yoksa deploy'un tek seçeneği `restart` olur ve
        o anda uçuşan istekler DÜŞER."""
        direktifler = _unit_direktifleri()
        self.assertRegex(
            direktifler, r'(?m)^\s*ExecReload\s*=',
            "santiye.service'te ExecReload YOK. Bu satır olmadan "
            "`systemctl reload santiye` çalışmaz ve deploy `restart` yapmak "
            "zorunda kalır — uçuşan istekler düşer (O1'in çözdüğü sorun).")

    def test_execreload_hup_sinyali_gonderir(self):
        """gunicorn'un zarif yeniden yükleme sinyali HUP'tır. TERM/INT
        yazılırsa süreç ölür; kesintisizlik ortadan kalkar."""
        eslesme = re.search(r'(?m)^\s*ExecReload\s*=(.+)$', _unit_direktifleri())
        self.assertIsNotNone(eslesme, "ExecReload bulunamadı")
        komut = eslesme.group(1)
        self.assertIn('HUP', komut,
                      f"ExecReload HUP göndermeli, bulunan: {komut!r}")
        self.assertIn('$MAINPID', komut,
                      "ExecReload sinyali $MAINPID'e (gunicorn master) göndermeli; "
                      "worker PID'ine gönderilirse yalnız o worker yenilenir.")

    def test_preload_KULLANILMAZ(self):
        """⚠️ O1'in ÖN KOŞULU — bu test kırmızıysa kesintisiz deploy YALAN söylüyor.

        `--preload` ile uygulamayı master import eder; HUP sonrası doğan
        worker'lar master'ın bellekteki ESKİ kod nesnelerini devralır.
        Sonuç: reload başarılı görünür, site ayakta kalır, ama yeni kod
        HİÇ ÇALIŞMAZ. Hiçbir hata mesajı çıkmaz.

        `--preload` gerçekten gerekiyorsa ExecReload'ı silmek yetmez;
        deploy yordamı (deploy/DEPLOY.md) `restart`a geri döndürülmelidir.
        """
        direktifler = _unit_direktifleri()
        self.assertNotIn(
            '--preload', direktifler,
            "ExecStart'ta --preload var! HUP ile yeniden yükleme yeni kodu ALMAZ; "
            "reload başarılı görünür ama eski kod çalışmaya devam eder. "
            "Ya --preload kaldırılmalı ya da DEPLOY.md `restart`a döndürülmeli.")

    def test_graceful_timeout_tanimli(self):
        """HUP eski worker'ları hemen öldürmez; ellerindeki isteği bitirmeleri
        için süre tanır. Bu süre tanımsızsa devrede olan istek yarıda kesilebilir."""
        self.assertIn('--graceful-timeout', _unit_direktifleri(),
                      "--graceful-timeout yok: HUP sonrası eski worker'ların "
                      "işini bitirmesi garanti değil.")
