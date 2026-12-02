#!/usr/bin/env bash
# Backup do banco (schema public) usando o pg_dump da imagem oficial do Postgres via Docker.
#
#   BACKUP_DATABASE_URL="postgresql://postgres.REF:SENHA@aws-0-us-east-1.pooler.supabase.com:5432/postgres" \
#     ./scripts/backup_db.sh
#
# Use o "Session pooler" (porta 5432) e o prefixo postgresql:// (sem +psycopg).
# Variaveis opcionais: OUT_DIR (padrao backups), KEEP_DAYS (padrao 30), PG_IMAGE (padrao postgres:17-alpine).
set -euo pipefail

: "${BACKUP_DATABASE_URL:?Defina BACKUP_DATABASE_URL}"
OUT_DIR="${OUT_DIR:-backups}"
KEEP_DAYS="${KEEP_DAYS:-30}"
PG_IMAGE="${PG_IMAGE:-postgres:17-alpine}"

cd "$(dirname "$0")/.."
mkdir -p "$OUT_DIR"
FILE="$OUT_DIR/agenda-$(date +%F-%H%M).sql.gz"

docker run --rm -e PGURL="${BACKUP_DATABASE_URL/postgresql+psycopg:/postgresql:}" "$PG_IMAGE" \
  sh -c 'pg_dump --no-owner --no-privileges --schema=public "$PGURL"' | gzip > "$FILE"

find "$OUT_DIR" -name 'agenda-*.sql.gz' -mtime +"$KEEP_DAYS" -delete
echo "Backup salvo em $FILE ($(du -h "$FILE" | cut -f1))"
