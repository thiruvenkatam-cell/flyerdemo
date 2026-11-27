#!/usr/bin/env bash
# Zero-data-loss deploy: backup -> build -> migrate (as schema owner) -> restart -> health check.
#   deploy.sh <git-ref>     e.g. deploy.sh v1.2.0
# Rollback: deploy.sh <previous-ref>. If a migration must be reversed, restore from the pre-deploy backup
# (see docs/DEPLOYMENT.md) — never run destructive downgrades in production without a reviewed plan.
set -euo pipefail
REF="${1:?usage: deploy.sh <git-ref>}"
cd "$(dirname "$0")/.."
git fetch --tags --quiet
git -c advice.detachedHead=false checkout --quiet "$REF"
export APP_VERSION="$REF"

echo "1/5 pre-deploy backup"; ./scripts/backup.sh
echo "2/5 build images";       docker compose build api web
echo "3/5 migrate";            docker compose run --rm migrate
echo "4/5 restart";            docker compose up -d --remove-orphans api worker web nginx
echo "5/5 health check"
for i in $(seq 1 30); do
  if docker compose exec -T api python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health/ready', timeout=3)"; then
    echo "deployed $REF"; exit 0; fi
  sleep 2
done
echo "health check failed — inspect 'docker compose logs api' and roll back with deploy.sh <previous-ref>"; exit 1
