# API

Base path `/api/v1`. The OpenAPI schema and Swagger UI are at `/api/openapi.json` and `/api/docs` in non-production environments; both are disabled in production.

## Authentication

| Audience | Login | Cookies set (httpOnly) | Bearer |
|---|---|---|---|
| Staff | `POST /auth/login` | `fw_staff_at` (path `/api`, 15 min), `fw_staff_rt` (path `/api/v1/auth`, 7 days) | `Authorization: Bearer <access_token>` |
| Portal | `POST /portal/auth/login` | `fw_portal_at`, `fw_portal_rt` (path `/api/v1/portal/auth`) | same |

- **CSRF:** with cookie auth, unsafe methods must send `X-CSRF-Token` equal to the readable `fw_csrf` cookie (double-submit). Bearer requests don't need it.
- **Refresh:** `POST /auth/refresh` or `/portal/auth/refresh` rotates the refresh token. Re-using an old one revokes the session.
- **Other auth routes:** `logout`, `me`, `change-password`, `password-reset/request` (always returns 202), `password-reset/confirm`, and `portal/auth/accept-invite`.

## Conventions

- **Errors** always look like `{"error": {"code", "message", "details", "request_id"}}`. Codes: `validation_failed` (422, `details` = `[{field, message}]`), `unauthorized` (401), `forbidden` (403), `not_found` (404), `conflict` / `stale_record` / `possible_duplicate` / `credit_hold` (409), `rate_limited` (429 with `Retry-After`), `internal_error` (500, no stack trace).
- **Pagination:** `?page=1&page_size=25` (max 200). The response is `{items, total, page, page_size}`.
- **Sorting:** `?sort=field` or `?sort=-field`, limited to a per-endpoint allow-list.
- **Search and filters:** `?q=` (LIKE wildcards are escaped) plus endpoint-specific filters. Comma lists are accepted for statuses.
- **Money and weights** are decimal **strings**.
- **Optimistic locking:** updates send `version`; a mismatch returns 409 `stale_record`.
- **Idempotency:** `Idempotency-Key` header on `POST /bookings`, `POST /payments` and `POST /portal/bookings`.
- **Request ID:** every response carries `X-Request-ID`.

## Endpoint map

| Group | Endpoints |
|---|---|
| Users & roles | `GET/POST /users`, `GET/PATCH /users/{id}`, `POST /users/{id}/unlock`, `POST /users/{id}/send-password-reset`, `GET /users/assignable?permission=`, `GET /roles`, `PUT /roles/{code}/permissions`, `GET /permissions` |
| Customers | `GET/POST /customers`, `GET/PATCH /customers/{id}`, `archive`, `restore`, `contacts`, `addresses`, `activities`, `history`, `statement`, `GET /customers/duplicates`, `GET /customers/export`, `POST /customers/import?dry_run=`, `portal-users`, `portal-invitations` |
| Leads | `GET/POST /leads`, `GET/PATCH /leads/{id}`, `activities`, `convert`, `archive`, `GET /leads/pipeline` |
| Quotations | `POST /quotations/calculate`, `GET/POST /quotations`, `GET/PUT /quotations/{id}`, `submit`, `discount-decision`, `send`, `respond`, `cancel`, `revisions`, `pdf` |
| Rates | `GET/POST /rate-cards`, `GET/PUT /rate-cards/{id}`, `GET/POST /surcharges`, `PUT /surcharges/{id}` |
| Bookings | `GET/POST /bookings`, `GET/PATCH /bookings/{id}`, `confirm`, `cancel`, `reject`, `pdf` |
| Shipments | `GET /shipments`, `GET/PATCH /shipments/{id}`, `GET/POST /shipments/{id}/events`, `close`, `audit`, `customs` (GET/PATCH), `document-requests`, `costs` (GET/POST/DELETE), `delivery-attempts` |
| Operations | `GET/POST /pickups`, `GET/PATCH /pickups/{id}`, `POST /pickups/{id}/reschedule`, `GET /tasks/my`, `GET/POST /exceptions`, `PATCH /exceptions/{id}`, `POST /exceptions/scan`, `GET /customs`, `POST /document-requests/{id}/cancel` |
| Documents | `GET/POST /documents`, `GET /documents/types`, `GET /documents/{id}/download`, `POST /documents/{id}/review`, `DELETE /documents/{id}`, `GET /documents/{id}/access-log` |
| Carriers | `GET/POST /carriers`, `GET/PUT /carriers/{id}`, `PUT /carriers/{id}/mappings`, `POST /carriers/{id}/sync/{shipment_id}`, `GET /integrations/health` |
| Finance | `GET/POST /invoices`, `POST /invoices/from-shipments`, `GET/PUT /invoices/{id}`, `issue`, `void`, `credit-notes`, `pdf`, `send-reminder`; `GET/POST /payments`, `GET /payments/{id}`, `allocate`, `reconcile`, `void` |
| Support | `GET/POST /tickets`, `GET/PATCH /tickets/{id}`, `POST /tickets/{id}/messages`; `GET/POST /claims`, `GET/PATCH /claims/{id}`, `propose`, `decide`, `mark-paid` |
| Reports | `GET /dashboard/{management,operations,sales,finance}?from&to`, `GET /reports`, `GET /reports/{name}?from&to&format=json\|csv\|xlsx`, `GET /search?q=`, `POST /assistant/query` |
| Admin | `GET /reference`, `PUT /config/{kind}`, `GET/POST/PUT /config/customs-requirements`, `GET /settings`, `PUT /settings/{key}`, `GET /notifications`, `approve` / `cancel` / `retry` / `log`, `POST /notifications/send`, `GET/PUT /notification-templates`, `GET /audit-logs` |
| Portal | `/portal/shipments`, `/portal/shipments/{id}`, `/portal/shipments/{id}/documents`, `/portal/documents/{id}/download`, `/portal/document-types`, `/portal/reference`, `/portal/quotations` (+`/{id}`, `/pdf`, `/respond`), `/portal/quotation-requests`, `/portal/bookings`, `/portal/booking-terms`, `/portal/invoices` (+`/pdf`), `/portal/tickets` (+messages), `/portal/claims` (+documents), `/portal/profile`, `/portal/accounts/{id}/contact` |
| Public | `GET /public/track/{tracking_number}`, `POST /public/enquiries` |
| Avatars | `POST/DELETE /auth/me/avatar`, `GET /users/{id}/avatar` (staff only), `POST/DELETE/GET /portal/auth/me/avatar` (own photo only). PNG/JPEG/WEBP ≤ 2 MB, type sniffed from bytes; profiles return `avatar_url` (versioned) |
| Health | `GET /api/health/live`, `GET /api/health/ready` (database and migration revision) |
