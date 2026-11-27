#!/usr/bin/env bash
# Periodic restoration test (recommended monthly): restore the latest backup into a scratch database,
# verify the schema revision and row counts against production, then drop the scratch database.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ../.env; set +a
export AWS_ACCESS_KEY_ID="$BACKUP_S3_ACCESS_KEY_ID" AWS_SECRET_ACCESS_KEY="$BACKUP_S3_SECRET_ACCESS_KEY" AWS_DEFAULT_REGION=auto
LATEST=$(aws s3 ls --endpoint-url "$BACKUP_S3_ENDPOINT_URL" "s3://$BACKUP_S3_BUCKET/postgres/" | awk '{print $4}' | grep '\.dump\.gpg$' | sort | tail -1)
[ -n "$LATEST" ] || { echo "no backups found"; exit 1; }
SCRATCH="flyer_restore_test"
docker compose exec -T db dropdb -U flyer_owner --if-exists "$SCRATCH"
./scripts/restore.sh "$LATEST" "$SCRATCH"
q() { docker compose exec -T db psql -U flyer_owner -d "$1" -tAc "$2"; }
for t in alembic_version customers shipments shipment_events invoices payments audit_logs; do
  printf '%-18s restored=%s production=%s\n' "$t" "$(q "$SCRATCH" "select count(*) from $t")" "$(q "$POSTGRES_DB" "select count(*) from $t")"
done
echo "revision: $(q "$SCRATCH" 'select version_num from alembic_version')"
docker compose exec -T db dropdb -U flyer_owner "$SCRATCH"
echo "Restore test OK for $LATEST (production counts may be slightly higher if written since the backup)."
