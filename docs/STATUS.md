# Project status (as of 27 Nov 2026)

## Implemented and verified

| Area | Evidence |
|---|---|
| Backend (FastAPI, 205 routes), 60+ table schema, 2 Alembic migrations | `alembic upgrade head` on empty DB, `alembic check` = no drift |
| Auth, RBAC (7 roles), tenant isolation, CSRF, lockout, rate limits, audit | 64 backend tests on real PostgreSQL, all passing; `ruff` (incl. security rules) clean |
| Full lifecycle: enquiry → quote → booking → pickup → transit → customs → POD → invoice → part/full payment → close → ticket → claim | `tests/test_e2e_workflow.py` |
| Staff web app (40+ pages) and customer portal (12 pages), public tracking | `tsc`, `eslint`, `next build` pass; staff login, dashboard, live quote pricing, portal shipment view and public tracking exercised in a real browser |
| Production Docker images and Compose stack | Built and run locally in `staging` mode: migrate + grants + api/worker/web healthy, guard rejected insecure config, admin creation and login worked |
| Least-privilege DB role (no UPDATE/DELETE on audit log and tracking events) | Verified with real SQL attempts (permission denied) |
| Dependency audit | `npm audit --omit=dev` = 0; Next.js/React patched for CVE-2025-55182 |

## Not done / not verified (be explicit before go-live)

1. **Real VPS deployment, Nginx + Let's Encrypt TLS** — config written, not run on a domain.
2. **Off-server backup and restore test** — scripts written and syntax-checked; needs bucket, keys and GPG key, then `backup.sh` + `restore-test.sh`.
3. **SMTP email** with real credentials; **S3/R2 storage** with a real private bucket — both implemented, untested against real services.
4. **Carrier APIs** — framework, sync, dedupe and failure handling done; **no real carrier connected** (needs official credentials).
5. **SMS/WhatsApp, payment gateway, external LLM** — not implemented.
6. **Staff MFA** — not implemented (recommended before go-live).
7. **Automated frontend tests** (unit + Playwright E2E) and **load testing** — not written.
8. **Upload malware scanning** and **automated retention purge** — fields exist, jobs not implemented.
9. **Quote/invoice PDF layout** — functional (reportlab) but plain; brand it if desired.
10. **Business decisions to supply** (placeholders are marked TEST or “subject to company approval”): real services and volumetric divisors, rate cards, surcharges, tax treatment (GST/invoice format compliance), shipping-term wording, claim policy limits and deadlines, booking terms text, customs checklists per destination, notification wording, RPO/RTO.

## Go-live checklist

- [ ] Business configuration above entered and reviewed; all `TEST` seed rows absent in production (never run `seed-dev` there)
- [ ] `.env` filled with generated secrets; `APP_ENV=production`
- [ ] Deployed per DEPLOYMENT.md; HTTPS working; `ss -tlnp` shows only 22/80/443 publicly
- [ ] First admin created; temporary password changed; staff accounts created with correct roles
- [ ] SMTP verified (send a test notification); SPF/DKIM/DMARC configured for the sending domain
- [ ] R2 bucket private; upload + download + signed URL verified
- [ ] `backup.sh` run, object visible off-site; `restore-test.sh` passed and recorded
- [ ] Cron for backups; uptime + backup-staleness monitoring in place
- [ ] Portal invitation tested end-to-end with a real customer contact
- [ ] Staff MFA decision made
