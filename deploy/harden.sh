#!/bin/bash
# Faz 1-2: SSH anahtari + firewall + yedek + admin sifresi (root sifresi ayrica)
set -euo pipefail
APP=/opt/santiye
PY=$APP/venv/bin/python
PUB='ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAILR7jy/s2P6JJWZZfImcWAZND94GYUwVO6lhM7L2Idxn santiye-vds'

echo "== [1] SSH acik anahtar kurulumu =="
mkdir -p /root/.ssh && chmod 700 /root/.ssh
touch /root/.ssh/authorized_keys && chmod 600 /root/.ssh/authorized_keys
grep -qF "$PUB" /root/.ssh/authorized_keys || echo "$PUB" >> /root/.ssh/authorized_keys
echo "anahtar kuruldu"

echo "== [2] firewall (ufw: 22/80/443) =="
ufw allow 22/tcp >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable
ufw status | grep -E "22|80|443|Status"

echo "== [3] gunluk otomatik yedek =="
cat > $APP/yedek.sh <<'YED'
#!/bin/bash
TS=$(date +%F_%H%M)
mkdir -p /opt/backups
cp /opt/santiye/db.sqlite3 /opt/backups/db_$TS.sqlite3 2>/dev/null || true
tar -czf /opt/backups/media_$TS.tar.gz -C /opt/santiye media 2>/dev/null || true
find /opt/backups -name 'db_*.sqlite3' -mtime +14 -delete
find /opt/backups -name 'media_*.tar.gz' -mtime +14 -delete
YED
chmod +x $APP/yedek.sh
echo "30 3 * * * root /opt/santiye/yedek.sh" > /etc/cron.d/santiye-yedek
$APP/yedek.sh
echo "ilk yedek alindi:"
ls -la /opt/backups | tail -3

echo "== [4] admin uygulama sifresi degistiriliyor =="
# GUVENLIK: gercek sifre git'e KONMAZ. Calistirmadan once ortam degiskeni ver:
#   ADMIN_SIFRE='...' ./harden.sh
: "${ADMIN_SIFRE:?ADMIN_SIFRE ortam degiskenini ver (git'e sifre yazma)}"
runuser -u santiye -- env ADMIN_SIFRE="$ADMIN_SIFRE" $PY $APP/manage.py shell -c "import os; from django.contrib.auth.models import User; u=User.objects.get(username='admin'); u.set_password(os.environ['ADMIN_SIFRE']); u.save(); print('admin sifresi degistirildi')"

echo "== HARDEN TAMAM =="
