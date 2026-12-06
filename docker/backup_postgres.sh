#!/usr/bin/env bash
set -euo pipefail

# Automated compressed PostgreSQL backup for WebMagic (webmagic.tech)
# Suggested cron (daily at 03:30 UTC):
#   30 3 * * * /opt/webmagic/docker/backup_postgres.sh >> /var/log/webmagic-backup.log 2>&1

BACKUP_DIR="${BACKUP_DIR:-/var/backups/webmagic}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
CONTAINER_NAME="${POSTGRES_CONTAINER:-webmagic_postgres}"
PG_USER="${POSTGRES_USER:-webmagic}"
PG_DB="${POSTGRES_DB:-webmagic}"

mkdir -p "${BACKUP_DIR}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${BACKUP_DIR}/webmagic_${TIMESTAMP}.sql.gz"

echo "[$(date -u +%FT%TZ)] Starting PostgreSQL backup -> ${OUT_FILE}"
docker exec "${CONTAINER_NAME}" pg_dump -U "${PG_USER}" -d "${PG_DB}" --no-owner --no-acl | gzip -9 > "${OUT_FILE}"

# Basic sanity check: ensure archive is non-empty and valid gzip
gzip -t "${OUT_FILE}"
SIZE_HUMAN="$(du -h "${OUT_FILE}" | cut -f1)"
echo "[$(date -u +%FT%TZ)] Backup completed successfully (${SIZE_HUMAN})"

# Prune backups older than retention window
find "${BACKUP_DIR}" -type f -name 'webmagic_*.sql.gz' -mtime +"${RETENTION_DAYS}" -delete
echo "[$(date -u +%FT%TZ)] Pruned backups older than ${RETENTION_DAYS} days"
