#!/bin/bash
# Faz 2: PostgreSQL veritabanlari + uretim ayarlari (local_settings.py) + gunicorn + nginx
#
# Kullanim:  DOMAIN=projeys.com ./setup2.sh
# Parametreler (env ile ezilebilir):
#   DOMAIN     ana alan adi (varsayilan: projeys.com)
#   SUNUCU_IP  sunucunun dis IP'si (bos ise otomatik bulunur)
#
# ONEMLI: bu script git'li settings.py'ye DOKUNMAZ; gizli degerleri git disi
# santiye_takip/local_settings.py dosyasina yazar (settings.py onu en sonda import eder).
set -euo pipefail
APP=/opt/santiye
PY=$APP/venv/bin/python
GU=$APP/venv/bin/gunicorn
DOMAIN="${DOMAIN:-projeys.com}"
SUNUCU_IP="${SUNUCU_IP:-$(hostname -I | awk '{print $1}')}"
LS=$APP/santiye_takip/local_settings.py

echo "== domain: $DOMAIN   ip: $SUNUCU_IP =="

echo "== [1/6] PostgreSQL rolu + veritabanlari =="
# Rolun CREATEDB yetkisi ZORUNLU: 'yeni_firma' komutu her firma icin calisma aninda
# yeni bir veritabani (projeys_<firma>) olusturur.
if [ -f "$LS" ]; then
  # Yeniden calistirma: sifre local_settings'ten okunur, yeni sifre uretilmez.
  DB_SIFRE=$(grep -oP "^\s*'PASSWORD':\s*'\K[^']+" "$LS" | head -1)
  echo "local_settings.py zaten var, mevcut DB sifresi kullanilacak"
else
  DB_SIFRE=$($PY -c "import secrets; print(secrets.token_urlsafe(24))")
fi

runuser -u postgres -- psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='santiye'" | grep -q 1 || \
  runuser -u postgres -- psql -c "CREATE ROLE santiye LOGIN CREATEDB PASSWORD '$DB_SIFRE'"
runuser -u postgres -- psql -c "ALTER ROLE santiye LOGIN CREATEDB PASSWORD '$DB_SIFRE'" >/dev/null

for DB in santiye_takip projeys_master; do
  runuser -u postgres -- psql -tAc "SELECT 1 FROM pg_database WHERE datname='$DB'" | grep -q 1 || \
    runuser -u postgres -- createdb -O santiye "$DB"
done
echo "roller + veritabanlari hazir (santiye_takip, projeys_master)"

echo "== [2/6] uretim ayarlari (local_settings.py) =="
if [ ! -f "$LS" ]; then
  SECRET=$($PY -c "import secrets; print(secrets.token_urlsafe(50))")
  # Web push (VAPID) anahtar cifti — pywebpush'un bekledigi urlsafe-base64 bicimi.
  read -r VAPID_PRIV VAPID_PUB <<<"$($PY - <<'PY'
import base64
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()

priv = ec.generate_private_key(ec.SECP256R1())
pub = priv.public_key().public_bytes(
    serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
print(b64(priv.private_numbers().private_value.to_bytes(32, "big")), b64(pub))
PY
)"
  cat > "$LS" <<EOF
# -*- coding: utf-8 -*-
# ====================================================================
#  CANLI SUNUCU — deploy/setup2.sh tarafindan uretildi. GIT DISI.
#  settings.py bu dosyayi EN SONDA import eder; buradaki degerler kazanir.
# ====================================================================

SECRET_KEY = '$SECRET'

# '.$DOMAIN' hem ciplak alani hem TUM firma subdomainlerini kapsar.
ALLOWED_HOSTS = ['.$DOMAIN', '$SUNUCU_IP', 'localhost', '127.0.0.1']
CSRF_TRUSTED_ORIGINS = ['https://$DOMAIN', 'https://*.$DOMAIN']

# Subdomain -> firma cozumlemesi bu alan adina gore yapilir (SubdomainFirmaMiddleware).
ANA_DOMAIN = '$DOMAIN'

# --- Veritabanlari: hepsi ayni yerel PostgreSQL 17 ornegi ---
_PG_ORTAK = {
    'ENGINE': 'django.db.backends.postgresql',
    'USER': 'santiye',
    'PASSWORD': '$DB_SIFRE',
    'HOST': '127.0.0.1',
    'PORT': '5432',
    'CONN_MAX_AGE': 60,
}

DATABASES = {
    # Ciplak alan / www / yonetim komutu baglami
    'default': {**_PG_ORTAK, 'NAME': 'santiye_takip'},
    # Yalniz firma kayitlari ('firmalar' app'i)
    'projeys_master': {**_PG_ORTAK, 'NAME': 'projeys_master'},
}

# yeni_firma + middleware, firma DB'sini calisma aninda bu sablonla tanitir.
FIRMA_DB_SABLON = dict(_PG_ORTAK)

# --- Ortak 'admin' hesabinin sifresi ---
# 'admin' HER firmada ayni ad/sifreyle bulunur (30 firma icin 30 sifre ezberlenmesin
# diye bilincli karar). yeni_firma bu degeri okur -> tum firmalarda ayni oldugu garanti.
# Degistirirken: once burayi guncelle, sonra `manage.py sifre_guncelle admin` calistir.
FIRMA_ADMIN_SIFRESI = 'Santiye123!'

# --- Web push (VAPID) ---
# DIKKAT: bu cift DEGISIRSE tarayicilardaki tum abonelikler gecersizlesir.
VAPID_PUBLIC_KEY = '$VAPID_PUB'
VAPID_PRIVATE_KEY = '$VAPID_PRIV'
EOF
  echo "local_settings.py uretildi"
else
  echo "local_settings.py zaten var, dokunulmadi"
fi

echo "== [3/6] izinler =="
mkdir -p $APP/media
chown -R santiye:santiye $APP
chmod 600 "$LS"; chown santiye:santiye "$LS"

echo "== [4/6] migrate + kurulum =="
runuser -u santiye -- $PY $APP/manage.py migrate --noinput
runuser -u santiye -- $PY $APP/manage.py migrate --database=projeys_master --noinput
runuser -u santiye -- $PY $APP/manage.py kurulum

echo "== [5/6] gunicorn systemd servisi =="
install -m 644 $APP/deploy/santiye.service /etc/systemd/system/santiye.service
systemctl daemon-reload
systemctl enable santiye >/dev/null 2>&1
systemctl restart santiye

echo "== [6/6] nginx reverse proxy =="
sed -e "s/__DOMAIN__/$DOMAIN/g" -e "s/__IP__/$SUNUCU_IP/g" \
    $APP/deploy/nginx-santiye.conf > /etc/nginx/sites-available/santiye
ln -sf /etc/nginx/sites-available/santiye /etc/nginx/sites-enabled/santiye
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl restart nginx

echo "== FAZ2 TAMAM =="
sleep 2
echo "-- servis durumu --"
systemctl is-active santiye || true
systemctl is-active nginx || true
echo "-- yerel istek testi --"
curl -s -o /dev/null -w "HTTP=%{http_code}\n" -H "Host: $DOMAIN" http://127.0.0.1/login/ || true
