#!/usr/bin/env bash
# Render start command for the API service (free plan has no pre-deploy hook, so this runs on every start).
# 1. Apply migrations  2. Sync reference data (idempotent)  3. Create the first admin once  4. Serve.
set -euo pipefail

alembic upgrade head
python -m app.cli seed-reference

if [[ -n "${ADMIN_EMAIL:-}" && -n "${ADMIN_PASSWORD:-}" ]]; then
  # Exits non-zero when the admin already exists (every restart after the first); that is expected.
  python -m app.cli create-admin --email "$ADMIN_EMAIL" --name "${ADMIN_NAME:-Administrator}" \
    || echo "create-admin skipped (see message above)"
fi

exec gunicorn app.main:app -k uvicorn.workers.UvicornWorker -w "${WEB_CONCURRENCY:-2}" \
  -b "0.0.0.0:${PORT:-8000}" --timeout 60 --graceful-timeout 30 \
  --forwarded-allow-ips "*" --access-logfile -
