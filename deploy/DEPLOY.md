# Canlı Sunucu (VDS) Deploy Kaydı

Bu klasör, uygulamanın kendi VDS'imize kurulumunu **kalıcı olarak** tutar. Scriptler ilk kurulumda
sunucuda elle çalıştırıldı; buradaki kopyalar kaybolmaması ve tekrar üretilebilmesi içindir.

> **Sırlar git'e KONMAZ.** Üretim `SECRET_KEY`, DB şifresi ve VAPID anahtarları sunucuda
> `santiye_takip/local_settings.py` içindedir (git dışı; `settings.py` en sonda import eder).
> Admin/root şifreleri yerel (git dışı) not olarak saklanır. (`SECRET_KEY` ilk kurulumda `setup2.sh`
> ile üretilmişti; MariaDB geçişinde `local_settings.py`'ye taşındı.)

## Sunucu

| | |
|---|---|
| Sağlayıcı | Projeys (VDS) |
| IP | `45.136.6.131` |
| OS | Ubuntu 24.04 LTS |
| SSH | `ssh -i ~/.ssh/santiye_vds root@45.136.6.131` (anahtarla, şifresiz) |
| Uygulama dizini | `/opt/santiye` |
| Servis kullanıcısı | `santiye` |
| Domain | `projeys.com` (DNS'i GüzelHosting'te — ns21/ns22.guzelhosting.com) |

## Mimari

```
İnternet ──▶ nginx :443 ──▶ gunicorn 127.0.0.1:8001 ──▶ Django ──▶ MariaDB
             (reverse proxy)   (systemd: santiye.service, 3 worker)   (localhost:3306)
```

Statikler Django tarafından doğrudan sunulur (bkz. CLAUDE.md — collectstatic gerekmez).
DB: **MariaDB 10.11** (`santiye_takip`, utf8mb4, yalnızca localhost). Django sürücüsü PyMySQL.
Gizli değerler (SECRET_KEY, DB şifresi, VAPID) `santiye_takip/local_settings.py`'de (git dışı).
Günlük yedek `03:30` → `/opt/backups` (`mysqldump | gzip` + media, 14 gün saklanır).

## Fazlar

| Faz | Script | Kapsam | Durum |
|-----|--------|--------|-------|
| 1 | `setup1.sh` | apt paketleri, `santiye` kullanıcısı, kod açma, venv, pip bağımlılıkları | ✅ Tamam |
| 2 | `setup2.sh` | üretim `settings.py` (SECRET_KEY/ALLOWED_HOSTS/CSRF), migrate + kurulum, gunicorn systemd, nginx | ✅ Tamam |
| 3 | `harden.sh` | SSH anahtarı, ufw (22/80/443), günlük yedek (cron), admin şifresi | ✅ Tamam |
| 4 | *(script yok, elle)* | **HTTPS**: domain bağlama + certbot Let's Encrypt + HTTP→HTTPS + opsiyonel SSH anahtar-only | ✅ **Tamam** (18 Tem 2026) |
| 5 | *(script yok, elle)* | **SQLite → MariaDB geçişi**: mariadb-server + PyMySQL, utf8mb4 DB, sırlar `local_settings.py`'ye, taze `migrate`+`kurulum`, yedek `mysqldump`'a çevrildi | ✅ **Tamam** (19 Tem 2026) |

### Faz 4 — TAMAM (18 Tem 2026, projeys.com'a geçildi)
- ✅ Sunucu nginx `server_name` + `settings.py` (ALLOWED_HOSTS/CSRF) → `projeys.com`, servisler restart.
- ✅ `certbot --nginx -d projeys.com -d www.projeys.com` → SSL alındı (Let's Encrypt, 16 Eki 2026'ya
  kadar, otomatik yenilenir), HTTP→HTTPS 301 kuruldu. `https://projeys.com` ve `www` → HTTP 200.
- ⬜ (Opsiyonel güvenlik) `PermitRootLogin prohibit-password` + `PasswordAuthentication no`.
- ⬜ Telefonda test: PWA "ana ekrana ekle". *(Geofence askıda — kullanıcı kararı.)*

**DNS tuzağı (çözüldü):** Domain hostingdunyam.net'te. Zone doğru nameserver'lar `dns1/dns2.hostingdunyam.net`'te
(A → `45.136.6.131`). Bir ara `.com` delegasyonu yanlış `ns1/ns2.hostingdunyam.net`'i (REFUSED) gösterdi
→ SERVFAIL → certbot düştü; delegasyon `dns1/dns2`'ye oturunca certbot geçti. GüzelHosting bu domainle İLGİSİZ.
**Kontrol:** `dig projeys.com @8.8.8.8` → NOERROR + `45.136.6.131`.

> **Veri notu (19 Tem 2026):** MariaDB geçişinde canlı DB **taze kuruldu** (test verisi silinebilir
> olduğu için taşıma yapılmadı) — `kurulum` ile 7 demo hesap. Geçiş öncesi eski `db.sqlite3`
> `/opt/backups/db_MYSQL_gecis_oncesi_*.sqlite3` olarak yedeklendi ve sunucuda **silinmedi**
> (rollback: `local_settings.py`'deki DATABASES'i SQLite'a çevir + `systemctl restart santiye`).

## Dosyalar
- `setup1.sh`, `setup2.sh` — kurulum fazları (sunucuda `/root/`).
- `harden.sh` — güvenlik fazı. **Admin şifresi çıkarıldı**; çalıştırmak için `ADMIN_SIFRE='...' ./harden.sh`.
- `yedek.sh` — günlük yedek scripti (sunucuda `/opt/santiye/yedek.sh`, cron ile çağrılır).
- `nginx-santiye.conf` — nginx site config (sunucuda `/etc/nginx/sites-available/santiye`).
- `santiye.service` — gunicorn systemd unit (sunucuda `/etc/systemd/system/santiye.service`).

> Kullanılan domain **`projeys.com`** (18 Tem 2026). Önce `kaanmimarlik.com.tr` seçilmişti; projeys.com
> aktifleşince ona dönüldü. Sunucudaki canlı nginx/settings henüz eski domaini içerir, DNS yayılınca güncellenir.
