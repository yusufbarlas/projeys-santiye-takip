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
Günlük yedek `03:30` → `/opt/backups` (`pg_dump` her DB için + roller + media, 14 gün saklanır).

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
- `yedek.sh` — `pg_dump` ile tüm DB'ler + roller + media (sunucuda `/opt/santiye/yedek.sh`).
- `nginx-santiye.conf` — nginx **şablonu** (`__DOMAIN__`, `__IP__` yer tutucuları; setup2 doldurur).
- `santiye.service` — gunicorn systemd unit.

> **Yedeği kendi bilgisayarına indir** (sağlayıcı sunucuyu iptal ederse tek güvence — bu bir kez yaşandı):
> `scp root@185.22.184.182:/opt/backups/db_*_$(date +%F)*.sql.gz .`

## Geçmiş
| Tarih | Olay |
|---|---|
| 18 Tem 2026 | İlk kurulum (hostingdunyam VDS, SQLite) + `projeys.com` + Let's Encrypt |
| 19 Tem 2026 | SQLite → MariaDB |
| 20 Tem 2026 | MariaDB → **PostgreSQL 17** (yerel + canlı) |
| 21 Tem 2026 | Sağlayıcı sunucuyu iptal etti → **Natro**'da yeni sunucu alındı |
| 21 Tem 2026 | `deploy/` çok-kiracılı + PostgreSQL'e göre yenilendi (bu sürüm) |
