#!/bin/bash
# Faz 1: sistem paketleri + kullanici + kod + python ortami (yavas kisim)
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

echo "== [1/5] apt paketleri kuruluyor =="
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-dev build-essential nginx \
    libjpeg-dev zlib1g-dev curl ca-certificates >/dev/null
echo "paketler tamam"

echo "== [2/5] servis kullanicisi + dizin =="
id santiye >/dev/null 2>&1 || useradd -r -M -s /bin/bash santiye
mkdir -p /opt/santiye

echo "== [3/5] kod cikartiliyor =="
tar -xzf /root/app.tar.gz -C /opt/santiye
ls /opt/santiye/manage.py >/dev/null && echo "kod yerinde"

echo "== [4/5] sanal ortam =="
python3 -m venv /opt/santiye/venv
/opt/santiye/venv/bin/pip install --upgrade pip -q

echo "== [5/5] bagimliliklar (pip) =="
/opt/santiye/venv/bin/pip install -q -r /opt/santiye/requirements.txt
/opt/santiye/venv/bin/pip install -q gunicorn
echo "== FAZ1 TAMAM =="
