#!/bin/bash
# Faz 1: sistem paketleri + PostgreSQL 17 + kullanici + kod + python ortami (yavas kisim)
# Ubuntu 22.04/24.04, root ile calistirilir. Kod paketi /root/app.tar.gz olarak beklenir.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

echo "== [1/6] apt paketleri kuruluyor =="
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-dev build-essential nginx \
    libjpeg-dev zlib1g-dev libpq-dev curl ca-certificates gnupg >/dev/null
echo "paketler tamam"

echo "== [2/6] PostgreSQL 17 (PGDG deposu) =="
# Ubuntu'nun kendi deposunda PG 17 yok (24.04 -> 16). Resmi PGDG deposu eklenir.
if ! command -v psql >/dev/null 2>&1; then
  install -d /usr/share/postgresql-common/pgdg
  curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \
    -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc
  KOD=$(. /etc/os-release; echo "$VERSION_CODENAME")
  echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] \
https://apt.postgresql.org/pub/repos/apt ${KOD}-pgdg main" \
    > /etc/apt/sources.list.d/pgdg.list
  apt-get update -qq
  apt-get install -y -qq postgresql-17 >/dev/null
fi
systemctl enable --now postgresql
psql --version

echo "== [3/6] servis kullanicisi + dizin =="
id santiye >/dev/null 2>&1 || useradd -r -M -s /bin/bash santiye
mkdir -p /opt/santiye

echo "== [4/6] kod cikartiliyor =="
tar -xzf /root/app.tar.gz -C /opt/santiye
ls /opt/santiye/manage.py >/dev/null && echo "kod yerinde"

echo "== [5/6] sanal ortam =="
python3 -m venv /opt/santiye/venv
/opt/santiye/venv/bin/pip install --upgrade pip -q

echo "== [6/6] bagimliliklar (pip) =="
/opt/santiye/venv/bin/pip install -q -r /opt/santiye/requirements.txt
/opt/santiye/venv/bin/pip install -q gunicorn
echo "== FAZ1 TAMAM =="
