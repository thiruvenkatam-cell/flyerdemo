# Integrations — real status

| Integration | Status | Notes |
|---|---|---|
| **PostgreSQL** | ✅ Implemented and tested | Self-hosted in Compose; can move to a managed or separate server by changing `DATABASE_URL` only |
| **Object storage** | ✅ Local backend tested. ⚠️ S3/R2 backend implemented but **not yet tested against a real bucket** | `STORAGE_BACKEND=s3` + `S3_*`. The bucket must be private. Downloads use 5-minute pre-signed URLs, issued only after the permission check. |
| **Email** | ✅ Console provider (dev, logs only) tested. ✅ Retry/backoff/dedupe tested with a failing provider. ⚠️ SMTP provider implemented, **not yet tested with real credentials** | `EMAIL_PROVIDER=smtp`. STARTTLS with certificate verification; never disabled. Status `sent` = accepted by the SMTP server; delivery is not confirmed. |
| **SMS / WhatsApp** | ❌ Not implemented | `SMS_PROVIDER=disabled`. Add an adapter next to `integrations/email` (e.g. a WhatsApp Business API provider) and a `channel` on templates. |
| **Carrier tracking APIs** | ⚠️ Framework only. **No real carrier is connected.** | See below |
| **Payment gateway** | ❌ Not implemented | Payments are recorded manually. No card data is stored. A future gateway must verify webhook signatures. |
| **AI assistant** | ✅ Rule-based, read-only, permission-aware (no external AI). ❌ External LLM provider not wired | `AI_ASSISTANT_ENABLED`. Works with no API key. |
| **Accounting export** | ✅ CSV/Excel reports (invoices, payments, receivables) | No direct Tally/QuickBooks/Zoho sync |

## Carrier adapter framework

`backend/app/integrations/carriers/base.py`:

- `CarrierAdapter` interface: `is_configured()` and `fetch_events(tracking_number) -> [CarrierEvent]`. Errors raise `CarrierError(retryable, rate_limited)`.
- `ManualAdapter`: the default. No API; staff record events.
- `FixtureAdapter`: **development and test only.** It reads documented JSON fixtures from `backend/tests/fixtures/carrier/` and refuses to run in production (config guard plus a check inside the adapter). It exists to test sync, dedupe and failure handling; it never produces real tracking data.

**Per-carrier status mappings** (Carriers → carrier → *Status code mappings*) translate the carrier's codes into Flyer statuses. Unmapped codes are stored as internal notes and don't change the status.

**What sync does** (`services/carrier_sync.py`, run by the worker every `TRACKING_SYNC_INTERVAL_MINUTES` for carriers with *Automatic tracking sync*):
- Duplicates are skipped by external event ID.
- Out-of-order events never regress the status.
- Events after delivery raise a `conflicting_events` exception.
- Failures raise a `carrier_api_failure` exception and increment `consecutive_failures`, shown on the Integrations page.
- A success auto-resolves the failure exception.

### Adding a real carrier (e.g. DHL Express, Aramex, FedEx, a local partner)

1. Obtain official API access and credentials from the carrier. Do not scrape tracking websites.
2. Add `integrations/carriers/<name>.py` implementing `CarrierAdapter` with `httpx` (timeouts, TLS verification on, and back-off on HTTP 429).
3. Read credentials from new env vars (e.g. `DHL_API_KEY`), and make `is_configured()` return False when they are missing.
4. Register it in `ADAPTERS`, then select the adapter on the carrier record and add status mappings.
5. Test against the carrier's **sandbox**, and record the date and outcome here before calling it working.
6. For webhooks, add a route that verifies the carrier's signature (HMAC) before calling `tracking_service.record_event(..., source="webhook")`.

## Optional external LLM

The assistant maps questions to fixed read-only tools that check permissions (delayed shipments, stale tracking, overdue invoices, missing documents, open claims, customer summary, draft delay message). To add an LLM for better phrasing:
- Keep the same tool functions as the only data access.
- Send customer data externally only if `AI_ALLOW_CUSTOMER_DATA_EXTERNAL=true` after a privacy review.
- Require confirmation for any action.
- Keep AI-generated text clearly labelled.
- Never present a delivery prediction as guaranteed.
