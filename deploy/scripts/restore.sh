#!/usr/bin/env bash
# Restore an encrypted backup into a target database.
#   restore.sh <backup-object-name> [target-db]
# Default target is a NEW scratch database (flyer_restore_<date>) so production is never overwritten by accident.
# Restoring over production requires TARGET=production explicitly AND a typed confirmation.
# Needs the GPG private key in the operator's keyring (kept off the VPS).
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ../.env; set +a
OBJ="${1:?usage: restore.sh <flyer-YYYYmmddTHHMMSSZ.dump.gpg> [target-db]}"
TARGET="${2:-flyer_restore_$(date -u +%Y%m%d%H%M)}"
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT

export AWS_ACCESS_KEY_ID="$BACKUP_S3_ACCESS_KEY_ID" AWS_SECRET_ACCESS_KEY="$BACKUP_S3_SECRET_ACCESS_KEY" AWS_DEFAULT_REGION=auto
aws s3 cp --only-show-errors --endpoint-url "$BACKUP_S3_ENDPOINT_URL" "s3://$BACKUP_S3_BUCKET/postgres/$OBJ" "$WORK/$OBJ"
aws s3 cp --only-show-errors --endpoint-url "$BACKUP_S3_ENDPOINT_URL" "s3://$BACKUP_S3_BUCKET/postgres/$OBJ.sha256" "$WORK/$OBJ.sha256"
(cd "$WORK" && (sha256sum -c "$OBJ.sha256" 2>/dev/null || shasum -a 256 -c "$OBJ.sha256"))

if [ "$TARGET" = "$POSTGRES_DB" ]; then
  echo "You are about to OVERWRITE the production database '$POSTGRES_DB'. Stop the api and worker first."
  read -r -p "Type the database name to confirm: " c; [ "$c" = "$POSTGRES_DB" ] || { echo "aborted"; exit 1; }
  docker compose exec -T db dropdb -U flyer_owner --if-exists "$TARGET"
fi
docker compose exec -T db createdb -U flyer_owner "$TARGET"
gpg --batch --decrypt "$WORK/$OBJ" | docker compose exec -T db pg_restore -U flyer_owner -d "$TARGET" --no-owner --exit-on-error
echo "Restored $OBJ into database '$TARGET'."
