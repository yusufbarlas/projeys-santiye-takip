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
# Yedek script'i depodan gelir (pg_dump + tum firma DB'leri) — burada kopyalanir.
install -m 755 $APP/deploy/yedek.sh $APP/yedek.sh
echo "30 3 * * * root /opt/santiye/yedek.sh" > /etc/cron.d/santiye-yedek
$APP/yedek.sh
echo "ilk yedek alindi:"
ls -la /opt/backups | tail -3

echo "== [4] admin uygulama sifresi degistiriliyor =="
# GUVENLIK: gercek sifre git'e KONMAZ. Calistirmadan once ortam degiskeni ver:
#   ADMIN_SIFRE='...' ./harden.sh
# NOT (cok-kiracili): bu YALNIZ 'default' veritabanindaki admin'i degistirir.
# Her firmanin kendi DB'sinde ayri bir admin kullanicisi vardir.
# NOT: asagidaki mesajda KESME ISARETI KULLANMA — bash ${x:?...} icinde tirnak ayristirir
# ve script parse edilemez hale gelir (bu hata bir kez yasandi).
: "${ADMIN_SIFRE:?ADMIN_SIFRE ortam degiskenini ver - sifreyi git iceren dosyaya yazma}"
runuser -u santiye -- env ADMIN_SIFRE="$ADMIN_SIFRE" $PY $APP/manage.py shell -c "import os; from django.contrib.auth.models import User; u=User.objects.get(username='admin'); u.set_password(os.environ['ADMIN_SIFRE']); u.save(); print('admin sifresi degistirildi')"

echo "== HARDEN TAMAM =="
