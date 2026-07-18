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
| Domain | `kaanmimarlik.com.tr` (kullanıcının kendi domaini; DNS'i GüzelHosting'te — ns21/ns22.guzelhosting.com) |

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
| 4 | *(script yok, elle)* | **HTTPS**: domain bağlama + certbot Let's Encrypt + HTTP→HTTPS + opsiyonel SSH anahtar-only | 🔄 **Devam ediyor** (DNS bekleniyor) |

### Faz 4 — durum (18 Tem 2026)
- ✅ `certbot 2.9.0` + `python3-certbot-nginx` sunucuya KURULDU.
- ✅ nginx `server_name` + `ALLOWED_HOSTS` + `CSRF_TRUSTED_ORIGINS` zaten `kaanmimarlik.com.tr` içeriyor (hazır).
- 🔄 **Bekleyen tek adım:** kullanıcı GüzelHosting panelinde A kaydını `45.84.188.101` → `45.136.6.131`
  yaptı ama **DNS henüz yayılmadı** (yetkili NS hâlâ eski IP; TTL 3600 sn). Bize dönünce:
- ⬜ `certbot --nginx -d kaanmimarlik.com.tr -d www.kaanmimarlik.com.tr` çalıştır (SSL + HTTP→HTTPS otomatik).
- ⬜ Gunicorn/nginx restart, `https://kaanmimarlik.com.tr` doğrula.
- ⬜ (Opsiyonel güvenlik) `PermitRootLogin prohibit-password` + `PasswordAuthentication no`.
- ⬜ Telefonda test: PWA "ana ekrana ekle". *(Geofence askıda — kullanıcı kararı.)*

**DNS kontrol komutu (yayıldı mı?):** `nslookup kaanmimarlik.com.tr 8.8.8.8` → `45.136.6.131` görünce Faz 4 tamamlanabilir.

> **Veri notu:** Sunucudaki DB taze (sadece 7 demo hesap). Kullanıcının gerçek verisi yerel
> `db.sqlite3`'te (2 şantiye, 6 kusur, 23 kullanıcı). İstenirse yerel DB + `media/` sunucuya
> kopyalanacak (önce sunucu DB'si yedeklenir). Henüz taşınmadı — kullanıcı kararı bekliyor.

## Dosyalar
- `setup1.sh`, `setup2.sh` — kurulum fazları (sunucuda `/root/`).
- `harden.sh` — güvenlik fazı. **Admin şifresi çıkarıldı**; çalıştırmak için `ADMIN_SIFRE='...' ./harden.sh`.
- `yedek.sh` — günlük yedek scripti (sunucuda `/opt/santiye/yedek.sh`, cron ile çağrılır).
- `nginx-santiye.conf` — nginx site config (sunucuda `/etc/nginx/sites-available/santiye`).
- `santiye.service` — gunicorn systemd unit (sunucuda `/etc/systemd/system/santiye.service`).

> `nginx-santiye.conf` + `setup2.sh` + üretim `settings.py` içindeki `kaanmimarlik.com.tr` **gerçek
> domaindir** (yer tutucu değil). projeys.com "beklemede" kaldığı için kullanıcının kendi aktif
> domaini `kaanmimarlik.com.tr` seçildi (18 Tem 2026).
