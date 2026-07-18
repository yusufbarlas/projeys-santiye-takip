#!/bin/bash
TS=$(date +%F_%H%M)
mkdir -p /opt/backups
cp /opt/santiye/db.sqlite3 /opt/backups/db_$TS.sqlite3 2>/dev/null || true
tar -czf /opt/backups/media_$TS.tar.gz -C /opt/santiye media 2>/dev/null || true
find /opt/backups -name 'db_*.sqlite3' -mtime +14 -delete
find /opt/backups -name 'media_*.tar.gz' -mtime +14 -delete
