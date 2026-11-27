# Deployment (Ubuntu VPS)

**Verified so far:** the full Compose stack (db, redis, migrate, api, worker, web) was built and run locally in `staging` mode. Migrations ran as the schema owner, the least-privilege grants were applied, readiness returned OK, the start-up guard rejected an insecure configuration, admin creation and login worked, and the worker started. **Not yet verified:** Nginx/TLS on a real domain and a real VPS deploy. Do not consider the system live until the go-live checklist in `STATUS.md` is complete.

## 1. Server preparation (Ubuntu 22.04/24.04)

```bash
# as root, once
adduser --disabled-password deploy && usermod -aG sudo deploy
apt update && apt -y upgrade && apt -y install ca-certificates curl git ufw fail2ban unattended-upgrades gnupg awscli
dpkg-reconfigure -plow unattended-upgrades
# SSH: key-only login (PasswordAuthentication no, PermitRootLogin no in /etc/ssh/sshd_config), then: systemctl reload ssh
ufw default deny incoming && ufw allow OpenSSH && ufw allow 80,443/tcp && ufw enable
curl -fsSL https://get.docker.com | sh && usermod -aG docker deploy
```

> Docker publishes ports by modifying iptables directly, which bypasses UFW. Only Nginx publishes ports in `docker-compose.yml`; never add `ports:` to `db` or `redis`.

## 2. Code and configuration

```bash
sudo -iu deploy
git clone <your-repo-url> /opt/flyer && cd /opt/flyer
cp .env.example .env && chmod 600 .env
# Fill every __placeholder__:
#   openssl rand -hex 32   (POSTGRES_PASSWORD, APP_DB_PASSWORD)
#   openssl rand -hex 48   (AUTH_SECRET_KEY)
# Set DOMAIN, SMTP_*, S3_* (private R2 bucket), BACKUP_* (a separate bucket and keys), APP_ENV=production
```

Start-up refuses to run in production with a weak `AUTH_SECRET_KEY`, `AUTH_COOKIE_SECURE=false`, the development DB password, the fixture carrier adapter, or incomplete S3/SMTP settings.

Compose reads variable substitutions from the shell, so always pass the env file explicitly:

```bash
cd /opt/flyer/deploy
alias dc='docker compose --env-file ../.env'
```

## 3. First start

```bash
dc build
dc up -d db redis
dc run --rm migrate                       # alembic upgrade + reference data + least-privilege grants
dc run --rm api python -m app.cli create-admin --email you@company.com --name "Your Name"   # prompts for a password
# TLS certificate (first time): start nginx on port 80 only, or use certbot standalone:
docker run --rm -p 80:80 -v flyer_certs:/etc/letsencrypt certbot/certbot:v3.0.1 certonly --standalone \
  -d "$DOMAIN" -m "$LETSENCRYPT_EMAIL" --agree-tos --no-eff-email
dc up -d
```

Then sign in at `https://<domain>/login`, change the password, and configure in **System Settings**:
- services and volumetric divisors, rate cards, surcharges and tax rates
- shipping-term wording, claim policies and customs checklists
- notification templates and company details

Use `seed-dev` only in development; it refuses to run in production.

## 4. Upgrades and rollback

```bash
cd /opt/flyer/deploy && ./scripts/deploy.sh v1.2.0
```

`deploy.sh` runs these steps in order:
1. Takes an encrypted off-site backup.
2. Builds the images.
3. Runs migrations as the schema owner and re-applies the grants.
4. Restarts the api, worker, web and nginx containers.
5. Waits for `/api/health/ready`.

- **Rollback (code only):** `./scripts/deploy.sh <previous-tag>`.
- **Rollback when a migration changed data destructively:** stop api and worker, restore the pre-deploy backup (`docs/BACKUPS.md`), then deploy the previous tag.
- Migrations are additive by default. Review any migration that drops or rewrites data before release; destructive migrations are never applied automatically without a backup.

## 5. Operations

| Task | Command |
|---|---|
| Logs | `dc logs -f api worker` (JSON, with request IDs; Docker rotates at 20 MB × 5) |
| Health | `curl https://<domain>/api/health/ready` returns DB status and migration revision |
| Run periodic jobs now | `dc exec worker python -m app.cli run-jobs` |
| Emergency unlock (locked-out admin) | `dc exec api python -m app.cli unlock-user --email admin@company.com` (add `--portal` for a customer portal account). Clears only the failed-login lockout; it does not reactivate suspended accounts. Every use is audited as `auth.*.unlocked_via_cli`. |
| Background job history | `background_job_records` table (worker jobs and backup heartbeats) |
| Integration status | Staff UI → System Settings → Integrations & health |
| Scale API | `dc up -d --scale api=2` (rate limits are shared through Redis) |

## 6. Monitoring (recommended)

- An external uptime check on `/api/health/ready` every minute, alerting after 3 failures.
- An alert if no `offsite_backup` success row is written in `background_job_records` for 26 hours.
- An alert on any `failed` notifications or carrier `consecutive_failures > 3` (visible on the Integrations page).
- Disk usage on the Docker volume (pgdata) above 80%.
- Weekly `npm audit --omit=dev` and `pip-audit` in CI; monthly `restore-test.sh`.

Capacity has not been load-tested. The defaults (3 Gunicorn workers, a 10-connection pool) suit a small or medium operation on a 2–4 vCPU VPS. Measure before promising any throughput.
