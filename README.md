# Flyer Worldwide Express — Courier CRM & Logistics Platform

A courier-specific CRM and operations platform covering the full shipment lifecycle:

**Enquiry → Customer → Quotation → Booking → Pickup → Origin → Transit → Customs → Delivery → Invoice → Payment → Claim → Closure**

It has two separate applications on one domain:

| Area | Path | Who |
|---|---|---|
| Employee app | `/app` | Staff, with role-based access (7 roles, 60+ permissions) |
| Customer portal | `/portal` | Invited customer users, limited to their own accounts |
| Public tracking & quote request | `/`, `/track/<number>` | Anyone (rate-limited, minimal data) |

## Stack

- **Backend:** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16.
- **Workers:** a lightweight polling worker (`python -m app.cli worker`) handles notifications, exception detection, carrier sync, quote expiry and payment reminders. There is no Celery; Redis is used only for shared rate limits.
- **Frontend:** Next.js 15 (App Router) with TypeScript, Tailwind CSS v4, React Hook Form + Zod and Recharts.
- **Infrastructure:** Docker Compose, Nginx with TLS (Let's Encrypt), private S3-compatible storage (Cloudflare R2), encrypted off-server backups.

## Quick start (development)

Prerequisites: Python 3.12+, Node 22+, Docker.

```bash
# 1. Database (bound to localhost only)
docker run -d --name flyer-pg-dev -e POSTGRES_USER=flyer -e POSTGRES_PASSWORD=flyer_dev_only \
  -e POSTGRES_DB=flyer -p 127.0.0.1:54329:5432 postgres:16-alpine
docker exec flyer-pg-dev psql -U flyer -c "CREATE DATABASE flyer_test;"

# 2. Backend
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest ruff
.venv/bin/alembic upgrade head
.venv/bin/python -m app.cli seed-dev          # DEV ONLY: fake test users and data (refused in production)
.venv/bin/uvicorn app.main:app --reload --port 8000

# 3. Frontend (proxies /api to :8000 so auth cookies stay same-origin)
cd ../frontend && npm ci && npm run dev       # http://localhost:3000
```

Development accounts are created by `seed-dev` (password `FlyerDev#2026!`, development only): `admin@`, `manager@`, `sales@`, `ops@`, `finance@`, `support@`, `driver@dev.example.com`, and the portal user `ravi.portal@example.com`. All seeded records are clearly fake and labelled TEST.

API docs: `http://localhost:8000/api/docs` (disabled in production).

## Demo hosting on Render

`render.yaml` is a Render Blueprint: free Postgres, the API (`flyerdemo-api`) and the web app (`flyerdemo-web`, which proxies `/api` to the API). In Render, choose **New → Blueprint**, pick this repo, and enter `ADMIN_EMAIL` / `ADMIN_PASSWORD` for the first super admin (password: 12+ characters with mixed character types). It runs `APP_ENV=production`, so no dev seed data is loaded. This setup is for demos only: free Postgres expires after 30 days, uploads go to temporary disk, emails are only logged and there is no background worker. See the comments in `render.yaml`. For real use, follow [DEPLOYMENT](docs/DEPLOYMENT.md).

## Tests and checks

```bash
cd backend && .venv/bin/pytest -q && .venv/bin/ruff check app tests
cd frontend && npx tsc --noEmit && npx eslint src && npm run build && npm audit --omit=dev
```

The backend suite (64 tests) runs against a **real PostgreSQL** database built from the Alembic migrations. It covers the full end-to-end business scenario, auth, the permission matrix, tenant isolation, tracking dedupe, documents, finance, claims, notifications and rate limits. See `docs/ARCHITECTURE.md#testing` for what is and isn't covered.

## Documentation

| Doc | Contents |
|---|---|
| [ARCHITECTURE](docs/ARCHITECTURE.md) | Modules, request flow, design decisions, testing |
| [DATABASE](docs/DATABASE.md) | Schema, ERD, constraints, money/time conventions |
| [API](docs/API.md) | Conventions, auth, errors, pagination, endpoint map |
| [SECURITY](docs/SECURITY.md) | Authentication, RBAC, tenant isolation, data protection |
| [DEPLOYMENT](docs/DEPLOYMENT.md) | VPS setup, deploy, upgrade, rollback, monitoring |
| [BACKUPS](docs/BACKUPS.md) | Backup, restore and restore testing |
| [USER_GUIDE](docs/USER_GUIDE.md) | Staff workflows and metric definitions |
| [CUSTOMER_PORTAL](docs/CUSTOMER_PORTAL.md) | What customers can see and do |
| [INTEGRATIONS](docs/INTEGRATIONS.md) | Carriers, email, storage, AI — with their real status |
| [STATUS](docs/STATUS.md) | What is done, what is not, and the go-live checklist |
