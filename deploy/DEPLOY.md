# Canlı Sunucu (VDS) Deploy Kaydı

Bu klasör, uygulamanın kendi VDS'imize kurulumunu **kalıcı olarak** tutar. Scriptler ilk kurulumda
sunucuda elle çalıştırıldı; buradaki kopyalar kaybolmaması ve tekrar üretilebilmesi içindir.

> **Sırlar git'e KONMAZ.** Admin şifresi, root şifresi ve üretim `SECRET_KEY`'i bu depoda yoktur.
> Admin/root şifreleri yerel (git dışı) not olarak saklanır; `SECRET_KEY` sunucuda `setup2.sh`
> tarafından rastgele üretilir.

## Sunucu

| | |
|---|---|
| Sağlayıcı | Projeys (VDS) |
| IP | `45.136.6.131` |
| OS | Ubuntu 24.04 LTS |
| SSH | `ssh -i ~/.ssh/santiye_vds root@45.136.6.131` (anahtarla, şifresiz) |
| Uygulama dizini | `/opt/santiye` |
| Servis kullanıcısı | `santiye` |
| Domain | `projeys.com` (18 Tem 2026 alındı, kuruldu; DNS bağlanınca Faz 4) |

## Mimari

```
İnternet ──▶ nginx :80  ──▶ gunicorn 127.0.0.1:8001 ──▶ Django (santiye_takip.wsgi)
             (reverse proxy)   (systemd: santiye.service, 3 worker)
```

Statikler Django tarafından doğrudan sunulur (bkz. CLAUDE.md — collectstatic gerekmez).
DB: SQLite (`/opt/santiye/db.sqlite3`). Günlük yedek `03:30` → `/opt/backups` (14 gün saklanır).

## Fazlar

| Faz | Script | Kapsam | Durum |
|-----|--------|--------|-------|
| 1 | `setup1.sh` | apt paketleri, `santiye` kullanıcısı, kod açma, venv, pip bağımlılıkları | ✅ Tamam |
| 2 | `setup2.sh` | üretim `settings.py` (SECRET_KEY/ALLOWED_HOSTS/CSRF), migrate + kurulum, gunicorn systemd, nginx | ✅ Tamam |
| 3 | `harden.sh` | SSH anahtarı, ufw (22/80/443), günlük yedek (cron), admin şifresi | ✅ Tamam |
| 4 | *(henüz yok)* | **HTTPS**: domain bağlama + certbot Let's Encrypt + HTTP→HTTPS + opsiyonel SSH anahtar-only | ❌ **Kaldı** |

### Faz 4 — yapılacaklar (özet)
1. Registrar'da `projeys.com` A kaydı → `45.136.6.131` (DNS yayılımını bekle).
2. `nginx-santiye.conf` + üretim `settings.py`'deki **yer tutucu `kaanmimarlik.com.tr`** → `projeys.com` ile değiştir.
3. `apt install certbot python3-certbot-nginx` → `certbot --nginx -d projeys.com -d www.projeys.com`.
4. HTTP→HTTPS yönlendirme (certbot ekler) + `CSRF_TRUSTED_ORIGINS = https://projeys.com`.
5. (Opsiyonel güvenlik) `PermitRootLogin prohibit-password` + `PasswordAuthentication no`.
6. Telefonda test: PWA "ana ekrana ekle" + geofence GPS.

## Dosyalar
- `setup1.sh`, `setup2.sh` — kurulum fazları (sunucuda `/root/`).
- `harden.sh` — güvenlik fazı. **Admin şifresi çıkarıldı**; çalıştırmak için `ADMIN_SIFRE='...' ./harden.sh`.
- `yedek.sh` — günlük yedek scripti (sunucuda `/opt/santiye/yedek.sh`, cron ile çağrılır).
- `nginx-santiye.conf` — nginx site config (sunucuda `/etc/nginx/sites-available/santiye`).
- `santiye.service` — gunicorn systemd unit (sunucuda `/etc/systemd/system/santiye.service`).

> `nginx-santiye.conf` ve `setup2.sh` içindeki `kaanmimarlik.com.tr` bir **yer tutucudur**; gerçek
> domain `projeys.com`'dur ve Faz 4'te değiştirilecektir.
