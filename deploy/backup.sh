#!/bin/sh
# Ежедневный бэкап базы и загруженных фото (cron от root). Хранится 14 дней.
set -eu
DEST=/srv/memor/backups
STAMP=$(date +%Y-%m-%d)
mkdir -p "$DEST"
sqlite3 /srv/memor/site/backend/memor.db ".backup '$DEST/memor-$STAMP.db'"
gzip -f "$DEST/memor-$STAMP.db"
tar -czf "$DEST/media-$STAMP.tar.gz" -C /srv/memor/site/backend media
find "$DEST" -type f -mtime +14 -delete
