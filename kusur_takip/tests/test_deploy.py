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


YAYINLA_BETIGI = os.path.join(DEPO_KOKU, 'deploy', 'yayinla.sh')


def _yayinla_kodu():
    """yayinla.sh'i YORUMSUZ döndürür.

    Ayıklama şart: betiğin açıklama satırlarında `rsync --delete`, `rm -rf` ve
    `media/` gibi TEHLİKELİ desenler tam da tehlikeli oldukları için geçiyor.
    Yorumlar ayıklanmazsa test, tuzağı ANLATAN yorumu tuzağın kendisi sanar.
    (Aynı hata O6'da bir kez yaşandı, O1'de tekrarlanmaması için ayıklanıyor.)
    """
    satirlar = []
    for satir in io.open(YAYINLA_BETIGI, encoding='utf-8').read().splitlines():
        if satir.lstrip().startswith('#'):
            continue
        satirlar.append(satir)
    return '\n'.join(satirlar)


class YayinlaBetigiTest(SimpleTestCase):
    """O2 — deploy betiğinin DÖRT KATLI emniyeti sökülmemeli.

    Bu betik yanlış çalışırsa 113 MB fotoğraf kanıtı (1.078 dairenin
    tamamı), 154 MB venv ve DB şifresini taşıyan local_settings.py silinir.
    Emniyetler 31 Tem'de kum havuzunda tek tek sınandı; aşağıdaki testler
    onların SÖKÜLMEDİĞİNİ denetler.
    """

    def test_betik_var(self):
        self.assertTrue(os.path.exists(YAYINLA_BETIGI),
                        "deploy/yayinla.sh yok.")

    def test_bekci_yasakli_yollari_koruyor(self):
        """Bekçi: media/venv/local_settings silme kümesine girerse deploy durur."""
        kod = _yayinla_kodu()
        self.assertIn('YASAKLI_DESENLER', kod, "Bekçi deseni tanımı yok.")
        for korunan in ('media/', 'venv/', 'local_settings'):
            self.assertIn(
                korunan, kod.split('YASAKLI_DESENLER', 1)[1].split('\n', 1)[0],
                f"Bekçi listesinde {korunan} YOK — silinebilir hale gelir.")

    def test_silme_tavani_var(self):
        """Normalde 0-3 dosya silinir; tavan, yanlış paketi yakalar."""
        self.assertIn('SILME_TAVANI', _yayinla_kodu(),
                      "Silme tavanı kaldırılmış.")

    def test_kuru_mod_var(self):
        """--kuru olmadan betik ilk kez körlemesine çalıştırılmak zorunda kalır."""
        self.assertIn('--kuru', _yayinla_kodu(), "--kuru modu kaldırılmış.")

    def test_deploy_oncesi_yedek_aliniyor(self):
        self.assertIn('yedek.sh', _yayinla_kodu(),
                      "Deploy öncesi yedek çağrısı kaldırılmış.")

    def test_TOPTAN_SILME_KOMUTU_KULLANILMAZ(self):
        """⚠️ Tasarımın kalbi: betik yalnızca KENDİ indirdiği dosyayı siler.

        `rsync --delete` ya da uygulama dizinine `rm -rf` eklenirse bu güvence
        çöker — ve çöktüğü gün fark edilmez, çünkü deploy başarılı görünür.
        Dışlama listesiyle korunma bilinçli olarak REDDEDİLDİ: bir gün birini
        yazmayı unutursun ve fark etmezsin.
        """
        kod = _yayinla_kodu()
        self.assertNotIn('--delete', kod,
                         "rsync --delete eklenmiş: media/, venv/ ve "
                         "local_settings.py silinebilir hale gelir.")
        self.assertNotIn('rm -rf', kod,
                         "rm -rf eklenmiş — silme kümesi mantığı devre dışı kalır.")

    def test_kendini_ezme_korumasi_var(self):
        """Betik $APP içinde yaşıyor ve $APP'i açıyor; bash betiği çalıştırdıkça
        okur, dosya altından değişirse ÖNGÖRÜLEMEZ davranır."""
        self.assertIn('YAYINLA_KURTARILDI', _yayinla_kodu(),
                      "Kendini ezme koruması (KENDINI_KURTAR) kaldırılmış.")

    def test_MEDIA_YAZILABILIR_KALIR(self):
        """⚠️ O3'ün TUZAĞI — bu test kırmızıysa saha fotoğraf yükleyemez.

        media/ kod dizininin İÇİNDE ve Django oraya yazmak ZORUNDA. Toptan
        `chown -R root` yapılırsa usta işi bitirir, fotoğrafı yükler ve
        "Permission denied" alır: kanıt yüklenemez, iş kapanamaz.

        Betik kodu root'a alırken media/'yı AYRI ele almalı ve santiye'ye
        geri vermeli. Bu satır silinirse buradan anlaşılır.
        """
        kod = _yayinla_kodu()
        self.assertIn('chown -R santiye:santiye "$APP/media"', kod,
                      "media/ santiye'ye geri verilmiyor — foto yükleme kırılır.")
        self.assertIn('chown -R root:santiye "$APP"', kod,
                      "Kod dizini root'a alınmıyor — O3'ün amacı kayboldu.")

    def test_VENV_SWEEP_DISINDA_KALIR(self):
        """⚠️ 1 Ağu 2026 — bu test kırmızıysa canlı bir sonraki restart'ta 502 verir.

        Yaşanan olay: izin sweep'i `venv/`'i de tarıyordu ve
        `venv/bin/gunicorn`'un x bitini siliyordu → systemd `status=203/EXEC`.
        Kırılma SESSİZDİR: çalışan gunicorn master zaten exec edilmiştir ve
        `reload` (HUP) yeni exec gerektirmez, bu yüzden deploy tertemiz görünür
        ve sağlık kontrolü 200 döner. Site ancak bir sonraki GERÇEK başlatmada
        düşer — 31 Tem deployu bitleri sildi, site ertesi sabah 06:35 UTC'de
        `unattended-upgrades` servisleri restart edince düştü (2 saat kesinti).
        """
        kod = _yayinla_kodu()
        # Yalnizca kökü $APP olan sweep'ler denetlenir. `$APP/media` ve
        # `$APP/venv/bin` satirlari daha DAR bir kökten calisir; onlarin
        # budamaya ihtiyaci yoktur ve budarlarsa yanlis olur.
        for satir in kod.splitlines():
            if 'find "$APP" ' not in satir or 'chmod' not in satir:
                continue
            self.assertIn(
                '-prune', satir,
                "İzin sweep'i venv/'i budamıyor: venv/bin/gunicorn'un x biti "
                "silinir ve servis 203/EXEC ile başlamaz.\nSatır: " + satir.strip())

        self.assertIn('venv/bin/gunicorn', kod,
                      "gunicorn'un çalıştırılabilirliği deploy sonunda "
                      "DOĞRULANMIYOR — bozuk izin yine sessizce geçer.")
        gunicorn_satiri = [s for s in kod.splitlines() if 'venv/bin/gunicorn' in s]
        self.assertTrue(
            any('olumcul' in kod.split(s, 1)[1][:400] for s in gunicorn_satiri),
            "gunicorn çalıştırılamıyorsa deploy DURMUYOR. Bekçi olmazsa hata "
            "yine bir sonraki restart'a kadar saklanır.")

    def test_CALISTIRILABILIRLIK_KORUNUR(self):
        """Kural 'hepsi 644' DEĞİL: x biti olan dosya 755 kalır.

        `venv/`'i budamak yalnız BİLİNEN kurbanı kurtarır. Kod ağacına yarın
        uzantısız ya da `.sh` olmayan çalıştırılabilir bir dosya girerse
        (yardımcı ikili, hook, cron betiği) aynı sınıf hata tekrar ederdi.

        Güvenlik amacı zarar görmez: dosya root'a ait kalır ve grup/dünya
        YAZAMAZ — korunan tek şey çalıştırılabilirlik. Gerçek Linux'ta ölçüldü:
        777 olan bir dosya 755'e iner (yazma kilitlenir), 755 olan 755 kalır.
        """
        kod = _yayinla_kodu()
        self.assertIn('-perm -u=x -exec chmod 755', kod,
                      "x biti olan dosyalar korunmuyor — çalıştırılabilir her "
                      "dosya bir sonraki deployda kırılır.")
        self.assertIn('! -perm -u=x -exec chmod 644', kod,
                      "x'siz dosyalar 644'e kilitlenmiyor — 'kod yazılamaz' "
                      "güvencesi kaybolur.")
        for satir in kod.splitlines():
            if '-type f -exec chmod 644' in satir:
                self.fail(
                    "Toptan 644 geri gelmiş; çalıştırılabilirlik yok edilir.\n"
                    "Satır: " + satir.strip())

    def test_compileall_izinleri_kilitlemeden_ONCE_calisir(self):
        """Sıra önemli: kod dizini salt okunur olduktan sonra Python .pyc
        yazamaz ve bunu SESSİZCE atlar (hata da uyarı da vermez).
        Bu yüzden compileall, izin kilitlemesinden ÖNCE gelmeli.
        """
        kod = _yayinla_kodu()
        self.assertIn('compileall', kod, "compileall kaldırılmış.")
        self.assertLess(
            kod.index('compileall'), kod.index('izinleri_uygula   #'),
            "compileall, izinler kilitlendikten SONRA çalışıyor — .pyc üretemez "
            "ve bunu sessizce atlar.")

    def test_daemon_reload_KOSULSUZ_calisir(self):
        """31 Tem — betiğin ilk gerçek koşusunda ölçülen kusurun kilidi.

        Betik unit dosyasını her deployda `install` ile yeniden yazar (bu
        doğru: `root:root 644`'ü zorlar). Ama `install` içerik aynı olsa bile
        dosyayı yeniden yazar → **mtime değişir**. systemd içeriğe değil
        mtime'a bakar ve `NeedDaemonReload=yes`'e düşer.

        Eskiden `daemon-reload` yalnız içerik değiştiyse çalışıyordu; canlıda
        içerik aynıyken uyarı basıldı ve **kalıcı** oldu. Davranışsal zararı
        yok, ama uyarı her deployda tekrar ederdi — C16 ile sustuğumuz gürültü
        sınıfının aynısı (sürekli tekrar eden satır gerçek hatayı gizler).
        """
        kod = _yayinla_kodu()
        self.assertIn('systemctl daemon-reload', kod,
                      "daemon-reload çağrısı yok: unit dosyası yeniden yazıldığı "
                      "halde systemd onu okumaz, NeedDaemonReload=yes'te kalır.")
        for satir in kod.splitlines():
            if 'systemctl daemon-reload' not in satir:
                continue
            self.assertNotIn(
                'UNIT_DEGISTI', satir,
                "daemon-reload yine UNIT_DEGISTI koşuluna bağlanmış. install "
                "mtime'ı her deployda değiştirdiği için içerik aynı olsa da "
                "systemd uyarı basar ve uyarı kalıcı olur.")

    def test_izin_mantigi_TEK_yerde(self):
        """İzinler hem normal yolda hem geri alma yolunda uygulanır. İki ayrı
        kopya olsaydı biri gün gelir güncellenmeden kalırdı — geri alma
        sonrası izinler yanlış olurdu ve kimse fark etmezdi."""
        kod = _yayinla_kodu()
        self.assertIn('izinleri_uygula()', kod, "İzin fonksiyonu yok.")
        # 1 tanım + 2 çağrı (normal yol ve geri alma yolu) = en az 3 geçiş.
        # Geri alma çağrısı satır başında değil (`... && izinleri_uygula`),
        # bu yüzden satır başı değil GEÇİŞ sayılır.
        self.assertGreaterEqual(
            kod.count('izinleri_uygula'), 3,
            "izinleri_uygula tanım + iki çağrı (normal ve geri alma) olarak geçmeli; "
            "geri alma yolunda izinler uygulanmazsa kod santiye'ye ait kalır.")
