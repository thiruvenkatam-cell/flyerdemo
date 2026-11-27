# Security

## Authentication

- **Passwords:** Argon2id (argon2-cffi), with transparent rehash when parameters change. Policy: 12–128 characters, using at least three character classes. New staff accounts start with `must_change_password`.
- **Lockout recovery:** the lock expires on its own; a completed password reset or an admin's **Unlock** clears it immediately; and anyone with server shell access can run `python -m app.cli unlock-user --email …` (audited, never reactivates suspended accounts).
- **Login protection:** a generic error message that never reveals whether an email exists, plus a dummy hash verification so response timing doesn't leak it either. Accounts lock after 5 failures for 15 minutes (configurable). Rate limits apply per IP (10/min) and per email (10 per 5 min). Nginx adds a further limit on `/auth` routes.
- **Tokens:** short-lived JWT access tokens (15 min, HS256, `aud` = staff or portal, `iss`, `sid`). Every request also checks that the session is not revoked and the user is active, so logout and suspension take effect immediately.
- **Refresh tokens:** opaque, stored only as HMAC-SHA256 hashes, rotated on every use. Re-using an already-rotated token revokes the session (theft detection).
- **Cookies:** `httpOnly` and `SameSite=Lax`, `Secure` in production (enforced at start-up), each with the narrowest path. CSRF uses a double-submit token on state-changing cookie requests.
- **Password reset and invitations:** single-use tokens that expire (30 min / 72 h) and are stored hashed. Using one revokes all sessions. Reset emails are hidden in the notification log UI.
- **MFA:** not implemented yet (see STATUS.md).

## Authorization

- **RBAC:** permissions are checked server-side on every endpoint (`require(...)`). Roles are stored in the DB and editable in the UI. `super_admin` always holds every permission. Only holders of `roles.manage` can grant `super_admin`, and the last active super administrator cannot be removed. Changing a user's roles revokes their sessions.
- **Record-level rules:**
  - Field agents see only pickups and deliveries assigned to them.
  - Sensitive documents (ID, signatures, POD photos) need `documents.view_sensitive`.
  - Customer credit and tax fields need `customers.view_sensitive`, and editing credit settings needs `credit.manage`.
  - Quote cost and margin need `quotations.view_margin`.
  - Exports need `reports.export` and respect field-level restrictions.
- **Approvals (separation of duties):** quotation discounts above the threshold need `quotations.approve_discount` from someone other than the creator. Claim compensation needs a proposal and then a `claims.approve` decision by a *different* person; amounts above the policy cap need an explicit exception flag, which is audited.
- **Customer tenant isolation:** every portal query is filtered by the caller's active memberships. Records outside scope return **404** (not 403) so their existence isn't revealed. Invoice access and booking rights are flags on each membership. Portal users never receive internal notes, internal events, costs, margins, investigation notes or proposed amounts. Tests cover cross-tenant attempts on shipments, documents, tickets, claims and bookings.
- **Public tracking** returns only status, cities, dates, piece count and customer-visible events. It never returns names, addresses, values or documents. It is rate-limited (30/min and 300/hour per IP, plus Nginx), and tracking numbers are random (~50 bits).

## Data protection

- **Validation:** all input passes through Pydantic (lengths, formats, decimals). SQL is built only through the ORM with bound parameters, and LIKE wildcards are escaped.
- **Uploads:**
  - Size cap (15 MB).
  - MIME type is detected from the file bytes, and the extension must match.
  - PDFs containing JavaScript or launch actions are rejected.
  - Storage keys are random, so user-supplied names never become paths, and path traversal is blocked on the local backend.
  - Documents are stored privately (files `0600`, directory `0700`, or a private bucket).
  - Downloads require auth and permission checks, use `Content-Disposition: attachment` and a restrictive CSP, and are logged. Signed URLs live 5 minutes and are issued only after the authorization check.
- **Profile photos:** PNG/JPEG/WEBP only (detected from the bytes; SVG rejected), ≤ 2 MB, random private storage keys, served with `nosniff` and a sandbox CSP. Staff photos are visible to staff only and customer photos only to their owner. Changes are audited.
- **Exports:** CSV and Excel cells are neutralised against formula injection.
- **Audit log:** covers sign-ins (including failures and lockouts), user, role and permission changes, settings and configuration changes, status changes, customs, documents (sensitive downloads), invoices, payments, credit notes, claims, exports and portal actions. It is append-only at the application level and enforced by DB grants in production. Secrets (password and token hashes, storage keys) are stripped from snapshots.
- **Logging:** structured JSON with request IDs. Passwords, tokens and cookies are never logged.
- **HTTP hardening:** HSTS (Nginx), CSP, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, and `Cache-Control: no-store` on the API. API docs are disabled in production. Error responses never contain stack traces.
- **Secrets:** environment variables only, with `.env` git-ignored. Start-up validation refuses insecure production configuration.
- **Network:** only Nginx publishes ports. PostgreSQL and Redis sit on an internal Docker network without internet access. The app connects as a least-privilege DB role.
- **Dependencies:** pinned. The frontend `npm audit --omit=dev` reports 0 vulnerabilities after upgrading Next.js/React past CVE-2025-55182 and overriding vulnerable transitive `postcss` and `sharp`. Re-run `npm audit` and `pip-audit` on every release.

## Known limitations and recommendations

- The CSP allows `'unsafe-inline'` scripts (needed by Next.js without nonces). Moving to nonce-based CSP would tighten this.
- No malware scanning of uploads yet (`scan_status` is reserved). Add ClamAV or a provider scan before accepting uploads from unknown parties at scale.
- The in-process rate limiter is per worker. Production must set `REDIS_URL`, which the compose file does.
- MFA for staff is strongly recommended before go-live.
- Data-retention deletion is not automated yet. `retention_until` is recorded per document, but the purge job is a to-do.
