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
| Domain | `projeys.com` (DNS'i GüzelHosting'te — ns21/ns22.guzelhosting.com) |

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

### Faz 4 — durum (18 Tem 2026, projeys.com'a geçildi)
- ✅ `certbot 2.9.0` + `python3-certbot-nginx` sunucuya KURULDU.
- ✅ Repo config (`nginx-santiye.conf` + `setup2.sh`) `projeys.com` içeriyor. **Sunucudaki** nginx +
  `settings.py` HÂLÂ eski `kaanmimarlik.com.tr` — DNS gelince güncellenecek (aşağı bak).
- 🔄 **Bekleyen tek adım:** GüzelHosting panelinde `projeys.com` (+ `www`) A kaydı `45.136.6.131`'e
  yönlendirilecek. 18 Tem itibarıyla `projeys.com` → `91.151.95.152` (başka sunucu). Bize dönünce:
- ⬜ Sunucuda nginx `server_name` + `settings.py` (ALLOWED_HOSTS/CSRF) `projeys.com` yapılır, restart.
- ⬜ `certbot --nginx -d projeys.com -d www.projeys.com` çalıştır (SSL + HTTP→HTTPS otomatik).
- ⬜ `https://projeys.com` doğrula.
- ⬜ (Opsiyonel güvenlik) `PermitRootLogin prohibit-password` + `PasswordAuthentication no`.
- ⬜ Telefonda test: PWA "ana ekrana ekle". *(Geofence askıda — kullanıcı kararı.)*

**DNS kontrol komutu (yayıldı mı?):** `nslookup projeys.com 8.8.8.8` → `45.136.6.131` görünce Faz 4 tamamlanabilir.

> **Veri notu:** Sunucudaki DB taze (sadece 7 demo hesap). Kullanıcının gerçek verisi yerel
> `db.sqlite3`'te (2 şantiye, 6 kusur, 23 kullanıcı). İstenirse yerel DB + `media/` sunucuya
> kopyalanacak (önce sunucu DB'si yedeklenir). Henüz taşınmadı — kullanıcı kararı bekliyor.

## Dosyalar
- `setup1.sh`, `setup2.sh` — kurulum fazları (sunucuda `/root/`).
- `harden.sh` — güvenlik fazı. **Admin şifresi çıkarıldı**; çalıştırmak için `ADMIN_SIFRE='...' ./harden.sh`.
- `yedek.sh` — günlük yedek scripti (sunucuda `/opt/santiye/yedek.sh`, cron ile çağrılır).
- `nginx-santiye.conf` — nginx site config (sunucuda `/etc/nginx/sites-available/santiye`).
- `santiye.service` — gunicorn systemd unit (sunucuda `/etc/systemd/system/santiye.service`).

> Kullanılan domain **`projeys.com`** (18 Tem 2026). Önce `kaanmimarlik.com.tr` seçilmişti; projeys.com
> aktifleşince ona dönüldü. Sunucudaki canlı nginx/settings henüz eski domaini içerir, DNS yayılınca güncellenir.
