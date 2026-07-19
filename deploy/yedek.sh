#!/bin/bash
# Gunluk yedek — canli DB (MySQL/MariaDB) + yuklenen dosyalar (media).
# Cron (root) ile 03:30'da calisir. root, MariaDB'ye unix_socket ile SIFRESIZ baglanir;
# bu yuzden script'te DB sifresi TUTULMAZ. Restore: zcat db_*.sql.gz | mariadb
TS=$(date +%F_%H%M)
mkdir -p /opt/backups

# Veritabani -> mysqldump (gzip). --single-transaction: InnoDB'de kilitsiz tutarli anlik goruntu.
# --databases: dump kendi icinde CREATE DATABASE tasir (geri yukleme tek adim).
mysqldump --single-transaction --quick --default-character-set=utf8mb4 \
  --databases santiye_takip 2>/dev/null | gzip > /opt/backups/db_$TS.sql.gz || true

# Yuklenen dosyalar (kusur/CIMER gorselleri)
tar -czf /opt/backups/media_$TS.tar.gz -C /opt/santiye media 2>/dev/null || true

# 14 gunden eski yedekleri sil. NOT: MySQL oncesi db_*.sqlite3 yedekleri KORUNUR
# (rollback guvenlik agi) — elle temizlenene kadar durur.
find /opt/backups -name 'db_*.sql.gz'   -mtime +14 -delete
find /opt/backups -name 'media_*.tar.gz' -mtime +14 -delete
