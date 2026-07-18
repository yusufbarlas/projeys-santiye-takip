#!/bin/bash
# Faz 2: uretim ayarlari + veritabani + gunicorn + nginx (hizli kisim)
set -euo pipefail
APP=/opt/santiye
PY=$APP/venv/bin/python
GU=$APP/venv/bin/gunicorn

echo "== [1/5] uretim ayarlari (ALLOWED_HOSTS, SECRET_KEY, SQLite kilit toleransi) =="
if ! grep -q "CANLI SUNUCU" $APP/santiye_takip/settings.py; then
  SECRET=$($PY -c "import secrets; print(secrets.token_urlsafe(50))")
  cat >> $APP/santiye_takip/settings.py <<EOF

# --- CANLI SUNUCU (uretim) — deploy tarafindan eklendi ---
ALLOWED_HOSTS = ['45.136.6.131', 'kaanmimarlik.com.tr', 'www.kaanmimarlik.com.tr', 'localhost', '127.0.0.1']
SECRET_KEY = '$SECRET'
CSRF_TRUSTED_ORIGINS = ['https://kaanmimarlik.com.tr', 'https://www.kaanmimarlik.com.tr']
DATABASES['default']['OPTIONS'] = {'timeout': 20}
EOF
  echo "ayarlar eklendi"
else
  echo "ayarlar zaten var, atlandi"
fi

echo "== [2/5] izinler =="
mkdir -p $APP/media
chown -R santiye:santiye $APP

echo "== [3/5] veritabani migrate + kurulum (rol + demo hesaplar) =="
runuser -u santiye -- $PY $APP/manage.py migrate --noinput
runuser -u santiye -- $PY $APP/manage.py kurulum

echo "== [4/5] gunicorn systemd servisi =="
cat > /etc/systemd/system/santiye.service <<EOF
[Unit]
Description=Santiye Takip (gunicorn)
After=network.target

[Service]
User=santiye
Group=santiye
WorkingDirectory=$APP
ExecStart=$GU --workers 3 --bind 127.0.0.1:8001 --timeout 120 santiye_takip.wsgi:application
Restart=always

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable santiye >/dev/null 2>&1
systemctl restart santiye

echo "== [5/5] nginx reverse proxy =="
cat > /etc/nginx/sites-available/santiye <<'NGINX'
server {
    listen 80;
    server_name 45.136.6.131 kaanmimarlik.com.tr www.kaanmimarlik.com.tr;
    client_max_body_size 30M;

    location / {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }
}
NGINX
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
curl -s -o /dev/null -w "HTTP=%{http_code}\n" http://127.0.0.1/login/ || true
