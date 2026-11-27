#!/usr/bin/env bash
# Encrypted, off-server PostgreSQL backup.
#   pg_dump (custom format) -> gpg (public-key encryption) -> S3-compatible bucket (e.g. Cloudflare R2, separate account/keys)
# The private key needed to restore is NOT stored on the VPS.
# Schedule via cron, e.g.:  15 2 * * *  /opt/flyer/deploy/scripts/backup.sh >> /var/log/flyer-backup.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ../.env; set +a

: "${BACKUP_S3_BUCKET:?}" "${BACKUP_S3_ENDPOINT_URL:?}" "${BACKUP_S3_ACCESS_KEY_ID:?}" "${BACKUP_S3_SECRET_ACCESS_KEY:?}" "${BACKUP_GPG_RECIPIENT:?}"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
OUT="$WORK/flyer-$STAMP.dump.gpg"

echo "[$(date -u +%FT%TZ)] backup start"
docker compose exec -T db pg_dump -U flyer_owner -d "$POSTGRES_DB" --format=custom --no-owner \
  | gpg --batch --yes --trust-model always --encrypt --recipient "$BACKUP_GPG_RECIPIENT" --output "$OUT"
SIZE=$(stat -c %s "$OUT" 2>/dev/null || stat -f %z "$OUT")
[ "$SIZE" -gt 1024 ] || { echo "backup suspiciously small ($SIZE bytes)"; exit 1; }
sha256sum "$OUT" > "$OUT.sha256" 2>/dev/null || shasum -a 256 "$OUT" > "$OUT.sha256"

export AWS_ACCESS_KEY_ID="$BACKUP_S3_ACCESS_KEY_ID" AWS_SECRET_ACCESS_KEY="$BACKUP_S3_SECRET_ACCESS_KEY" AWS_DEFAULT_REGION=auto
aws s3 cp --only-show-errors --endpoint-url "$BACKUP_S3_ENDPOINT_URL" "$OUT" "s3://$BACKUP_S3_BUCKET/postgres/"
aws s3 cp --only-show-errors --endpoint-url "$BACKUP_S3_ENDPOINT_URL" "$OUT.sha256" "s3://$BACKUP_S3_BUCKET/postgres/"

# Retention: delete objects older than BACKUP_RETENTION_DAYS (prefer bucket lifecycle rules where available).
CUTOFF=$(date -u -d "-${BACKUP_RETENTION_DAYS:-35} days" +%Y%m%d 2>/dev/null || date -u -v-"${BACKUP_RETENTION_DAYS:-35}"d +%Y%m%d)
aws s3 ls --endpoint-url "$BACKUP_S3_ENDPOINT_URL" "s3://$BACKUP_S3_BUCKET/postgres/" | awk '{print $4}' | while read -r key; do
  d=$(echo "$key" | sed -n 's/^flyer-\([0-9]\{8\}\)T.*/\1/p')
  if [ -n "$d" ] && [ "$d" -lt "$CUTOFF" ]; then aws s3 rm --only-show-errors --endpoint-url "$BACKUP_S3_ENDPOINT_URL" "s3://$BACKUP_S3_BUCKET/postgres/$key"; fi
done

# Heartbeat for monitoring: the app's health page / an external monitor can alert if this goes stale.
docker compose exec -T db psql -U flyer_owner -d "$POSTGRES_DB" -qc \
  "INSERT INTO background_job_records (id, job, started_at, finished_at, status, detail) VALUES (gen_random_uuid(), 'offsite_backup', now(), now(), 'success', '{\"object\": \"flyer-$STAMP.dump.gpg\", \"bytes\": $SIZE}');"
echo "[$(date -u +%FT%TZ)] backup ok: flyer-$STAMP.dump.gpg ($SIZE bytes)"
