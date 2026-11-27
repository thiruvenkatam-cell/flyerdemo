# Architecture

## Shape: a modular monolith

```
            Internet
               │ 443 (TLS)
            ┌──▼───┐   rate limits, HSTS, body-size cap
            │Nginx │
            └┬───┬─┘
   /api/*    │   │   everything else
      ┌──────▼┐ ┌▼──────────┐
      │FastAPI│ │ Next.js   │  (static/client-rendered UI; no data rendered server-side)
      │ (api) │ │  (web)    │
      └┬──┬───┘ └───────────┘
       │  │            ┌──────────┐
       │  └──────────► │ Redis    │ shared rate-limit counters (internal network only)
       │               └──────────┘
   ┌───▼────────┐      ┌───────────────────┐
   │PostgreSQL  │◄─────┤ worker (same image)│ notifications, exception scan, carrier sync,
   │(internal)  │      └───────────────────┘ quote expiry, overdue reminders
   └────────────┘
   Private object storage (R2/S3) ◄── documents (api streams or issues short-lived signed URLs)
```

The design is one deployable backend with clear internal modules. It is not split into microservices; that can happen later if load or team structure demands it.

## Backend layout (`backend/app`)

| Path | Responsibility |
|---|---|
| `core/config.py` | Typed settings from env vars. Production refuses insecure values (short secret key, non-secure cookies, dev DB password, fixture carrier adapter). |
| `core/security.py` | Argon2id hashing, JWT access tokens, keyed hashes for opaque tokens, unpredictable tracking numbers |
| `core/permissions.py` | Permission catalogue and default role matrix (roles are editable in the DB) |
| `core/errors.py`, `core/logging.py` | Uniform error envelope, JSON logs with request IDs, security headers |
| `core/ratelimit.py` | Fixed-window limiter (Redis in production, in-process for dev/tests) |
| `models/` | SQLAlchemy models by domain: identity, config, crm, logistics, finance, support, system |
| `services/` | Business logic: pricing, quotations, bookings, tracking, documents, finance, support, notifications, reports, assistant, carrier sync, audit |
| `api/v1/` | Thin routers: validation (Pydantic), authorization (`require(...)`), and calls into services |
| `integrations/` | Replaceable providers: carriers (adapter pattern), email (console/SMTP), storage (local/S3) |
| `cli/` | `seed-reference`, `create-admin`, `seed-dev`, `worker`, `run-jobs`, `apply-sql` |

## Key design decisions

- **Two audiences, two token types.** Staff and portal tokens use different JWT audiences, different cookies and different dependencies (`get_staff_actor` and `get_portal_actor`). Neither can satisfy the other.
- **Authorization is server-side only.** Every staff route declares `require("perm")`. Every portal query is filtered by the caller's verified memberships. The UI hides controls only for convenience.
- **Append-only history.** Shipment events and audit logs are only ever inserted. In production the runtime DB role is denied `UPDATE/DELETE` on both tables.
- **Out-of-order events.** An event older than the latest status event is kept in the history but does not change the current status. Carrier events after a final status raise a `conflicting_events` exception instead of silently reopening the shipment.
- **Idempotency.** Booking and payment creation accept an `Idempotency-Key` header, and tracking events are deduplicated by carrier event ID or by a content hash. Exceptions use a partial unique index (one open exception per kind per shipment). Notifications use a dedupe key.
- **Optimistic locking.** Customers, leads, quotations, bookings, shipments, pickups, invoices, tickets, claims and customs records carry a `version`. A stale update returns HTTP 409.
- **Money is exact.** Values are stored as `NUMERIC`, handled as `Decimal`, and serialised as JSON strings, never floats. Amounts are never summed across currencies, and no FX conversion is done.
- **Honest data.** Pricing comes only from configured rate cards or explicit manual entry. Duty and tax *estimates* are labelled and stored separately from *assessments*. "Sent" means the email provider accepted the message, not that it was delivered. Missing costs are reported as missing, never as zero.
- **Configuration over code.** Statuses, services and volumetric divisors, shipping terms, document types, customs checklists, claim policies, tax rates, surcharges, thresholds and templates can all be edited in the UI, and every change is audited.

## Frontend layout (`frontend/src`)

- `app/` holds the routes: `/` (public), `/track/[tn]`, `/login`, `/app/*` (staff), `/portal/*` (customers).
- `lib/api.ts` sends requests with cookies and echoes the CSRF token. On a 401 it does one silent refresh, then gives up.
- `lib/auth.tsx` provides separate staff and portal auth contexts. `can(perm)` only drives what the navigation shows.
- `components/` contains the UI kit (`ui.tsx`), a server-paginated `DataTable`, domain forms (quotation, booking, payment) and the documents panel.

Pages fetch everything client-side from the API, and Next.js never renders customer data on the server. Production builds use `output: "standalone"`.

## Testing

**What the backend tests cover** (`backend/tests`, 64 tests, real PostgreSQL, schema built from migrations):

- **Full lifecycle (`test_e2e_workflow.py`):** enquiry, quote, acceptance, booking (idempotent), pickup by a field agent, transit, document request and portal upload, customs estimate then clearance, proof of delivery, invoice, partial then full payment, close, ticket, claim (propose / approve by a different person / paid), customer visibility, staff restrictions, profitability and audit.
- **Security:** generic login errors, lockout, rate limits, CSRF on cookie auth, refresh rotation with reuse detection, logout revocation, single-use reset tokens, separation of portal and staff tokens, the last-super-admin guard, and security headers.
- **Isolation and permissions:** a parametrised permission matrix, sensitive-field redaction, duplicate detection, optimistic locking, portal cross-tenant attempts (shipment, document, ticket, claim, booking), field-agent scoping, export permissions with auditing, and CSV formula-injection protection.
- **Domain rules:** volumetric and rounding maths, missing-rate refusal, remote-area surcharges, discount approval, quote expiry, invoice immutability, credit notes, currency mismatch, idempotent payments, payment voiding, claim caps and deadlines, notification retry and dedupe, public tracking fields and rate limit, the assistant's permission awareness, and the credit-hold policy.

**Frontend:** type-checking, ESLint and the production build all pass. The main flows were exercised manually in a real browser (staff login, dashboard, live quotation pricing, portal shipment view with a document request, public tracking).

**Not yet automated (known gaps):** frontend unit and Playwright suites, and load testing. See `STATUS.md`.
