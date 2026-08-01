# Canlı Sunucu (VDS) Deploy Kaydı

Bu klasör, uygulamanın kendi VDS'imize kurulumunu **kalıcı olarak** tutar. Scriptler sunucuda
elle çalıştırılır; buradaki kopyalar kaybolmaması ve tekrar üretilebilmesi içindir.
Scriptler **sağlayıcıdan bağımsızdır** — root'lu herhangi bir Ubuntu 22/24 sunucuda çalışır.

> **Sırlar git'e KONMAZ.** Üretim `SECRET_KEY`, DB şifresi ve VAPID anahtarları sunucuda
> `santiye_takip/local_settings.py` içindedir (git dışı; `settings.py` en sonda import eder).
> Bu dosyayı **`setup2.sh` üretir** — `settings.py` git'li dosyadır, deploy ona dokunmaz.
> Admin/root şifreleri yerel (git dışı) not olarak saklanır.

## Sunucu (21 Tem 2026 — Natro, yeni)

| | |
|---|---|
| Sağlayıcı | **Natro** (XCloud Medium: 2 vCPU / 4 GB / 60 GB SSD, veri merkezi Türkiye) |
| IP | `185.22.184.182` |
| OS | **Ubuntu 24.04 LTS** (SSH banner: OpenSSH 9.6p1 Ubuntu-3ubuntu13.14) |
| SSH | `ssh -i ~/.ssh/santiye_vds root@185.22.184.182` (anahtar kurulduktan sonra) |
| Uygulama dizini | `/opt/santiye` |
| Servis kullanıcısı | `santiye` (PostgreSQL rolü de `santiye`, **CREATEDB** yetkili) |
| Domain | `projeys.com` (kayıt: hostingdunyam.com.tr · **DNS: Natro**, ns1/ns2.natrohost.com) |

> Önceki sunucu `45.136.6.131` (hostingdunyam) 21 Tem 2026'da sağlayıcı tarafından **iptal edildi**;
> o IP'ye ait tüm bilgiler geçersizdir. Veri kaybı olmadı (canlıdaki her şey testti).

## Mimari (çok kiracılı)

```
İnternet ──▶ nginx :80/:443 ──▶ gunicorn 127.0.0.1:8001 ──▶ Django ──▶ PostgreSQL 17
             projeys.com                (systemd, 3 worker)      │       (localhost:5432)
             *.projeys.com                                       │
                                                                 ├─ santiye_takip   (default)
                                                                 ├─ projeys_master  (firma kayıtları)
                                                                 └─ projeys_<firma> (her firma ayrı DB)
```

`SubdomainFirmaMiddleware` her istekte `Host` başlığından subdomain'i çözer ve o firmanın
veritabanını aktif eder. Çıplak alan/www → `default`. Bilinmeyen subdomain → 404.
Statikler Django tarafından doğrudan sunulur (bkz. CLAUDE.md — collectstatic gerekmez).
Günlük yedek `03:30 UTC` → `/opt/backups` (`pg_dump` her DB için + roller + media, 14 gün
saklanır). Tetikleyici, doğrulama ve geri yükleme provası için aşağıdaki "Yedek" bölümüne bak.

## Kurulum sırası

```bash
# 1) Yerelde kod paketi (git'li dosyalar; local_settings.py ve db yedekleri paketE GİRMEZ)
git archive --format=tar.gz -o app.tar.gz HEAD
scp app.tar.gz root@185.22.184.182:/root/
scp deploy/*.sh root@185.22.184.182:/root/

# 2) Sunucuda
chmod +x /root/*.sh
/root/setup1.sh                       # paketler + PostgreSQL 17 + venv + pip
DOMAIN=projeys.com /root/setup2.sh    # DB'ler + local_settings.py + migrate + gunicorn + nginx
ADMIN_SIFRE='...' /root/harden.sh     # SSH anahtarı + ufw + günlük yedek + admin şifresi

# 3) SSL (wildcard — DNS-01 zorunlu, aşağıya bak)
# 4) İlk firma
cd /opt/santiye && runuser -u santiye -- venv/bin/python manage.py yeni_firma intek "İntek Yapı"
```

## Deploy — `yayinla.sh` (O2/O3, 31 Tem 2026)

```bash
# yerelde
git archive HEAD -o /tmp/s.tar
scp -i ~/.ssh/santiye_vds /tmp/s.tar root@185.22.184.182:/tmp/s.tar

# sunucuda — ILK KEZ MUTLAKA --kuru ile
ssh -i ~/.ssh/santiye_vds root@185.22.184.182 'bash /opt/santiye/deploy/yayinla.sh /tmp/s.tar --kuru'
# ciktisi okunup dogrulandiktan sonra:
ssh -i ~/.ssh/santiye_vds root@185.22.184.182 'bash /opt/santiye/deploy/yayinla.sh /tmp/s.tar'
```

Akış: **yedek → geri dönüş arşivi → kod aç → eskimişleri sil → `compileall` →
izinler → migrate → HUP → doğrula → bozuksa geri al.**

### Betiğin dört katlı emniyeti — neden var

`/opt/santiye` içinde git'te **olmayan** üç şey yaşıyor: `media/` (113 MB, tüm foto
kanıtı), `venv/` (154 MB), `local_settings.py` (DB şifresi + SECRET_KEY + VAPID).
Dikkatsiz bir `rsync --delete` bunları siler.

> **Kural: betik yalnızca KENDİ indirdiği dosyayı silebilir.**
> `silinecekler = (önceki deploy'un listesi) − (bu deploy'un listesi)`
> Bu üçü hiçbir listede olmadı → **matematiksel olarak** silme kümesine giremezler.

1. **İlk çalıştırma:** önceki liste yok → hiçbir şey silmez
2. **`--kuru`:** hiçbir şeye dokunmaz, ne yapacağını söyler
3. **Bekçi:** `media/`, `venv/`, `local_settings*`, `*.sql.gz` silme kümesine
   girerse deploy **tamamen durur** (çıkış kodu 1)
4. **Tavan:** 50'den fazla dosya silinecekse durur (normalde 0-3)

Ayrıca her deploy **kendinden önce DB yedeği alır**.

### İzin modeli — "kod okunur, veri yazılır"

| Yol | Sahip | İzin |
|---|---|---|
| `/opt/santiye` (kod) | `root:santiye` | 755 / 644 |
| **`/opt/santiye/media/`** | **`santiye:santiye`** | **775 / 664** |
| `local_settings.py` | `root:santiye` | 640 |
| `/etc/systemd/system/santiye.service` | `root:root` | 644 |

⚠️ **`media/` AYRI ele alınır ve yazılabilir kalır.** Toptan `chown -R root`
yapılırsa usta fotoğrafı yükleyemez ("Permission denied"), kanıt girilemez, iş
kapanamaz. **Kabul testi:** betiğin ilk çalıştırmasından sonra bir usta hesabıyla
**fotoğraf yükleme denemesi**. Çalışmazsa `chown -R santiye:santiye /opt/santiye`.

⚠️ **`venv/` izin sweep'inin DIŞINDADIR (1 Ağu 2026'da yaşandı).** Toptan
`find … -type f -exec chmod 644` `venv/bin/gunicorn`'un **x bitini siler** →
systemd `status=203/EXEC` verir → **502 Bad Gateway**. Kırılma **sessizdir**:
çalışan gunicorn master zaten exec edilmiştir ve `reload` (HUP) yeni exec
gerektirmez, bu yüzden deploy başarılı görünür. Site ancak bir sonraki *gerçek*
başlatmada düşer — 31 Tem deployu bitleri sildi, site ertesi sabah **06:35 UTC'de
`unattended-upgrades` servisleri restart edince** düştü. Betik artık `venv/`'i
`-prune` ile atlıyor, `venv/bin`'e 755 veriyor ve `gunicorn --version` çalışmazsa
deploy'u **durduruyor**. Elle onarım: `chmod 755 /opt/santiye/venv/bin/*`.

⚠️ **`compileall` izinler kilitlenmeden ÖNCE çalışır.** Kod dizini salt okunur
olunca Python `.pyc` yazamaz ve bunu **hata da uyarı da vermeden sessizce atlar.**

## Güncelleme (deploy) — **`restart` DEĞİL `reload`** (O1, 31 Tem 2026)

`santiye.service` artık `ExecReload=/bin/kill -s HUP $MAINPID` taşıyor. Kod güncellerken:

```bash
systemctl reload santiye        # ✅ kesintisiz — ucusan istekler DUSMEZ
systemctl restart santiye       # ❌ artik yalniz asagidaki iki durumda
```

**HUP ne yapar:** gunicorn master dinleyen soketi bırakmaz; yeni worker'ları **yeni kodla**
açar, eski worker'lar ellerindeki isteği bitirene kadar yaşar (`--graceful-timeout 30`).
Kesinti pratikte sıfır.

**Ön koşul:** `ExecStart`'ta **`--preload` OLMAMALI.** Preload'da uygulamayı master import
eder ve HUP sonrası worker'lar **eski kodu** taşır — değişiklik inmiş *görünür* ama
inmemiştir. 31 Tem'de hem unit dosyasında hem çalışan süreçte (`ps`) doğrulandı: yok.
Biri `--preload` eklerse bu bölüm geçersizleşir.

### ⚠️ `reload`'un YETMEDİĞİ iki durum

**1. Unit dosyası değiştiyse** (`santiye.service`'in kendisi):
```bash
systemctl daemon-reload && systemctl restart santiye
```
HUP yalnız kodu yeniler; gunicorn'un komut satırı argümanları master'da donmuştur.

**2. Geriye uyumsuz MIGRATION varsa** — bunu HUP **çözmez**.
Migration'ı uygulayıp reload edersen eski worker'lar 30 saniye boyunca **yeni şemaya**
karşı çalışır; sütun silindiyse/adı değiştiyse o worker'lar çöker.

> **Çözüm betik değil DİSİPLİN: migration'ı ikiye böl.**
> ① Önce **yalnız ekleyen** migration (yeni sütun `null=True`) → deploy → reload
> ② Kod yeni sütunu kullanmaya başlasın → deploy → reload
> ③ Eski sütunu silen migration **en son**, kimse onu okumadığına emin olunca
>
> Tek adımda sütun silmek/ad değiştirmek = kesinti. Bu, aracın değil planlamanın işi.

### Doğrulama — 302 KANIT DEĞİLDİR
```bash
systemctl show santiye -p ExecReload          # dolu mu
systemctl status santiye | head -5            # active (running)
curl -sI https://intek.projeys.com/login/     # 200 + basliklara bak
```
Deploy'un gerçekten indiğini görmek için canlı dosyayı `git show HEAD:<yol>` ile
karşılaştır — durum kodu yeni kodun indiğini göstermez.

### DNS (Natro paneli)
Zorunlu iki kayıt — subdomain'ler bunsuz çalışmaz:

| Tür | Ad | İçerik |
|---|---|---|
| A | `projeys.com.` | `185.22.184.182` |
| A | `*.projeys.com.` | `185.22.184.182` |

`www` zaten CNAME → `projeys.com`. **MX / TXT (SPF, DKIM) / SRV kayıtlarına DOKUNMA** —
e-posta `kurumsaleposta.com` üzerinden çalışıyor.

### Wildcard SSL
`*.projeys.com` sertifikası **yalnızca DNS-01** ile alınır (`certbot --nginx` = HTTP-01 veremez).
DNS şu an Natro'da ve API'si certbot eklentisiyle desteklenmiyor → iki seçenek:
1. **DNS'i Cloudflare'a taşı** (planlanan yol): `certbot-dns-cloudflare` ile otomatik yenilenir.
   Taşırken yukarıdaki 14 kaydın tamamı (özellikle MX/SPF/DKIM) yeniden girilmelidir.
2. Firma başına ayrı sertifika: `certbot --nginx -d intek.projeys.com` — otomatik yenilenir ama
   her yeni firmada bir adım daha demektir.

## Dosyalar
- `setup1.sh` — apt paketleri, PGDG deposu + PostgreSQL 17, `santiye` kullanıcısı, kod, venv, pip.
- `setup2.sh` — PG rolü + `santiye_takip`/`projeys_master` DB'leri, `local_settings.py` üretimi
  (SECRET_KEY, DB şifresi, VAPID çifti, ALLOWED_HOSTS, ANA_DOMAIN, FIRMA_DB_SABLON),
  migrate (default + master), `kurulum`, gunicorn systemd, nginx. **İdempotent** —
  `local_settings.py` varsa dokunmaz, şifreyi oradan okur.
- `harden.sh` — SSH anahtarı, ufw (22/80/443), günlük yedek cron'u, admin şifresi
  (`ADMIN_SIFRE='...' ./harden.sh`).
- `yedek.sh` — `pg_dump` ile tüm DB'ler + roller + media. Ayrıntı aşağıda.
- `nginx-santiye.conf` — nginx **şablonu** (`__DOMAIN__`, `__IP__` yer tutucuları; setup2 doldurur).
- `santiye.service` — gunicorn systemd unit.

> **Yedeği kendi bilgisayarına indir** (sağlayıcı sunucuyu iptal ederse tek güvence — bu bir kez yaşandı):
> `scp root@185.22.184.182:/opt/backups/db_*_$(date +%F)*.sql.gz .`

## Yedek — nereden tetikleniyor, nasıl doğrulanır

**Tetikleyici:** `/etc/cron.d/santiye-yedek` → `30 3 * * * root /bin/bash /opt/santiye/deploy/yedek.sh`
Saat **UTC**'dir (sunucu `Etc/UTC`), yani Türkiye saatiyle **06:30**.
`crontab -l` root için boş çıkar — cron girdisi `/etc/cron.d` altındadır, orada arama.

**Tek kopya kuralı.** Cron eskiden `/opt/santiye/yedek.sh`'i çağırıyordu; bu, depodaki
`deploy/yedek.sh`'in elle alınmış bir kopyasıydı. Deploy biri güncelliyor, cron diğerini
çalıştırıyordu — bayat kopya tuzağı. İkinci kopya **silindi**, cron doğrudan depodaki
dosyayı çalıştırıyor. Exec bitine bağımlı olmamak için `/bin/bash ...` ile çağrılır.

**Durum dosyası:** her çalışma `/opt/backups/SON_DURUM.txt` yazar. İlk satırı tek kelimedir:
`BASARILI` ya da `HATALI`. Dışarıdan izlemek için bu satır yeterli:
```bash
head -1 /opt/backups/SON_DURUM.txt     # BASARILI degilse sorun var
```
Betik hata durumunda **sıfır olmayan çıkış kodu** döndürür (cron root'a e-posta atar).

**Doğrulama:** üretilen her dosya için dört kontrol — dosya var ve makul boyutta, `gzip -t`
açılabiliyor, ve dump `PostgreSQL database dump complete` satırıyla bitiyor. Sonuncusu
**yarıda kesilmiş** dump'ı yakalar; geçerli bir gzip olduğu için diğer kontrollerden geçerdi.

**Temizlik koşulludur.** 14 günlük silme YALNIZCA hatasız çalışmada yapılır. Eskiden koşulsuzdu:
sessiz bir arıza 14 gün sürseydi geriye hiç yedek kalmazdı.

### Geri yükleme provası (22 Tem 2026'da yapıldı, sonuç: geçti)
Denenmemiş yedek, yedek sayılmaz. Prova — **canlı DB'ye dokunmaz**:
```bash
runuser -u postgres -- psql -c 'CREATE DATABASE yedek_provasi'
zcat /opt/backups/db_projeys_intek_<TARIH>.sql.gz | runuser -u postgres -- psql -d yedek_provasi
# Kesin satir sayilarini karsilastir (n_live_tup TAHMINDIR, kanit icin kullanma):
runuser -u postgres -- psql -d <DB> -tAF'|' -c "SELECT table_name, (xpath('/row/cnt/text()', query_to_xml(format('select count(*) as cnt from %I.%I', table_schema, table_name), false, true, '')))[1]::text::bigint FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY table_name;"
runuser -u postgres -- psql -c 'DROP DATABASE yedek_provasi'
```
İlk provanın sonucu: 37 tablonun satır sayıları birebir aynı, 136 indeks, 62 yabancı anahtar,
36 sequence geri yüklendi, 0 hata.

> **Kalan zayıflık:** yedekler yalnızca sunucunun kendi diskinde. Disk giderse yedek de gider.
> Düzenli olarak kendi bilgisayarına indir (yukarıdaki `scp`).

## Geçmiş
| Tarih | Olay |
|---|---|
| 18 Tem 2026 | İlk kurulum (hostingdunyam VDS, SQLite) + `projeys.com` + Let's Encrypt |
| 19 Tem 2026 | SQLite → MariaDB |
| 20 Tem 2026 | MariaDB → **PostgreSQL 17** (yerel + canlı) |
| 21 Tem 2026 | Sağlayıcı sunucuyu iptal etti → **Natro**'da yeni sunucu alındı |
| 21 Tem 2026 | `deploy/` çok-kiracılı + PostgreSQL'e göre yenilendi (bu sürüm) |
