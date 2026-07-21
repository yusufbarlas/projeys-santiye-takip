#!/bin/bash
# Gunluk yedek — TUM PostgreSQL veritabanlari (santiye_takip + projeys_master +
# her firmanin projeys_<firma> DB'si) + yuklenen dosyalar (media).
# Cron (root) ile 03:30'da calisir. 'postgres' sistem kullanicisi PG'ye peer ile
# SIFRESIZ baglanir; bu yuzden script'te DB sifresi TUTULMAZ.
#
# Geri yukleme (tek DB):  zcat /opt/backups/db_projeys_intek_*.sql.gz | runuser -u postgres -- psql
TS=$(date +%F_%H%M)
mkdir -p /opt/backups

# Yedeklenecek veritabanlari: sabit ikisi + 'projeys_' ile baslayan tum firma DB'leri.
DBLER=$(runuser -u postgres -- psql -tAc \
  "SELECT datname FROM pg_database WHERE datname='santiye_takip' OR datname LIKE 'projeys\_%'")

for DB in $DBLER; do
  # --clean --if-exists: dump kendi icinde eski nesneleri dusurur (geri yukleme tek adim).
  runuser -u postgres -- pg_dump --clean --if-exists "$DB" 2>/dev/null \
    | gzip > "/opt/backups/db_${DB}_$TS.sql.gz" || true
done

# Rol tanimlari (sifre hash'i dahil) — temiz sunucuya geri yuklerken gerekir.
runuser -u postgres -- pg_dumpall --roles-only 2>/dev/null \
  | gzip > "/opt/backups/roller_$TS.sql.gz" || true

# Yuklenen dosyalar (kusur/CIMER gorselleri, video kanitlari)
tar -czf "/opt/backups/media_$TS.tar.gz" -C /opt/santiye media 2>/dev/null || true

# 14 gunden eski yedekleri sil.
find /opt/backups -name 'db_*.sql.gz'    -mtime +14 -delete
find /opt/backups -name 'roller_*.sql.gz' -mtime +14 -delete
find /opt/backups -name 'media_*.tar.gz' -mtime +14 -delete
