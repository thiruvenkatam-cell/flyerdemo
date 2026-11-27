# Backups and disaster recovery

> **Status:** the backup, restore and restore-test scripts exist and pass syntax checks, but **no real off-site backup and restore has been run yet** — that needs the production bucket, keys and GPG key. Backups must not be considered working until step 4 below succeeds on the real server.

## What is backed up

| Data | How | Where |
|---|---|---|
| PostgreSQL (all business data, audit log) | `pg_dump --format=custom`, encrypted with GPG using a **public key**, then SHA-256 checksummed | Separate S3-compatible bucket (e.g. a second Cloudflare R2 bucket with its own API token) |
| Documents (object storage) | Stored in R2 already (durable). Enable **bucket versioning / object lock** if available, or a scheduled `rclone sync` to a second provider. | Provider |
| Configuration | `.env` lives in your password manager (not on the backup bucket) | Offline |

The GPG **private** key needed for restore is kept off the VPS (password manager or hardware key). A compromised server therefore cannot read old backups.

## Setup

1. Create a GPG key pair on an admin workstation: `gpg --quick-generate-key backups@yourcompany.com rsa4096 encr 2y`.
2. Export the public key and import it on the VPS: `gpg --import backups-pub.asc`. Set `BACKUP_GPG_RECIPIENT`.
3. Create a backup bucket and an API token limited to that bucket. Set `BACKUP_S3_*`. Prefer write-only permissions plus a lifecycle rule (e.g. 35 days) and object lock.
4. Run `deploy/scripts/backup.sh` once by hand and confirm the object exists. Then run `deploy/scripts/restore-test.sh` from a machine holding the private key.
5. Schedule backups with cron (`crontab -e` as `deploy`):
   ```
   15 2 * * *  /opt/flyer/deploy/scripts/backup.sh >> /var/log/flyer-backup.log 2>&1
   ```

## Restore

```bash
# into a NEW scratch database (safe default)
deploy/scripts/restore.sh flyer-20261127T021500Z.dump.gpg
# over production (requires typed confirmation; stop the app first)
docker compose --env-file ../.env stop api worker
deploy/scripts/restore.sh flyer-20261127T021500Z.dump.gpg flyer
docker compose --env-file ../.env run --rm migrate && docker compose --env-file ../.env up -d
```

## Restore testing

Run `deploy/scripts/restore-test.sh` **monthly** and after any schema change. It restores the latest backup into `flyer_restore_test`, compares row counts for key tables and the migration revision, then drops the scratch database. Record the result (date, backup name, duration).

## Recovery objectives (to be agreed with the business)

| Objective | Proposed default | Notes |
|---|---|---|
| RPO (max data loss) | 24 h | Daily dump. For lower RPO, add WAL archiving (e.g. `pgBackRest` or `wal-g` to R2). |
| RTO (time to restore) | 4 h | New VPS + `git clone` + `.env` + restore + DNS. Rehearse once to measure it. |
| Retention | 35 days | `BACKUP_RETENTION_DAYS`; consider monthly copies kept for 12 months for finance records. |
