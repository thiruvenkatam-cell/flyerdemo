# Database

PostgreSQL 16, managed **only** through Alembic migrations (`backend/alembic/versions`). Schema drift is checked with `alembic check`, which currently reports no differences.

## Conventions

| Topic | Rule |
|---|---|
| Primary keys | UUID v4 (never exposed as sequential numbers). `audit_logs` uses a bigint identity. |
| Human references | `PREFIX-YEAR-NNNNNN` from `reference_counters` (atomic upsert, gap-free per year): CUS, ENQ, QUO, BKG, SHP, PUP, INV, PAY, CRN, TKT, CLM. Invoice numbers are assigned at **issue**, so drafts have none. |
| Public tracking number | `FW` + 10 random characters from an unambiguous alphabet (~50 bits of entropy), unique. |
| Time | `timestamptz`, stored in UTC; the UI renders local time. |
| Money | `NUMERIC(14,2)` plus an explicit ISO-4217 currency column. Never float. API serialises money as strings. |
| Weights / dimensions | `NUMERIC(10,3)` kg / `NUMERIC(8,2)` cm. |
| Concurrency | `version` column (SQLAlchemy `version_id_col`) on frequently-edited records. Row locks (`SELECT … FOR UPDATE`) on state transitions. |
| Soft delete | `archived_at` (customers, leads), `deleted_at` (documents), `voided_at` (payments), status `void` (invoices). |
| Naming | Constraint and index names are deterministic (`ix_`, `uq_`, `fk_`, `ck_`, `pk_`). |

## Entity relationships

```mermaid
erDiagram
  users }o--o{ roles : user_roles
  roles }o--o{ permissions : role_permissions
  customer_portal_users ||--o{ customer_portal_memberships : has
  customers ||--o{ customer_portal_memberships : grants
  customers ||--o{ customer_contacts : has
  customers ||--o{ customer_addresses : has
  customers ||--o{ leads : from
  customers ||--o{ quotations : receives
  rate_cards ||--o{ rate_card_rules : slabs
  services ||--o{ rate_cards : priced_by
  quotations ||--o{ quotation_items : lines
  quotations ||--o{ quotation_packages : pieces
  quotations ||--o{ quotation_revisions : history
  quotations ||--o| bookings : converts_to
  bookings ||--o{ booking_packages : pieces
  bookings ||--|| shipments : becomes
  shipments ||--o{ shipment_packages : pieces
  shipments ||--o{ shipment_events : history
  shipments ||--o{ pickup_tasks : pickups
  shipments ||--o{ proof_of_delivery_records : attempts
  shipments ||--o{ shipment_exceptions : flags
  shipments ||--o| customs_records : customs
  shipments ||--o{ document_requests : requests
  shipments ||--o{ documents : files
  shipments ||--o{ shipment_costs : costs
  carriers ||--o{ carrier_tracking_mappings : maps
  carriers ||--o{ shipments : carries
  customers ||--o{ invoices : billed
  invoices ||--o{ invoice_items : lines
  invoice_items }o--o| shipments : for
  payments ||--o{ payment_allocations : applied
  invoices ||--o{ payment_allocations : settled_by
  invoices ||--o{ credit_notes : adjusted_by
  customers ||--o{ support_tickets : raises
  support_tickets ||--o{ ticket_messages : thread
  shipments ||--o{ claims : claimed
  claims ||--o{ claim_decisions : history
  claim_policies ||--o{ claims : governs
  notifications ||--o{ notification_delivery_logs : attempts
```

## Tables by domain

- **Identity:** `users`, `roles`, `permissions`, `user_roles`, `role_permissions`, `auth_sessions` (refresh-token families), `password_reset_tokens`, `customer_portal_users`, `customer_portal_memberships`, `customer_portal_invitations`. A *customer* is the organisation; portal users join it through memberships with `role`, `can_view_invoices` and `can_book`.
- **Configuration:** `countries`, `currencies`, `services` (volumetric divisor, minimum weight, rounding), `shipping_terms` (duties/taxes payer, approved wording), `shipment_statuses`, `document_types` (sensitivity, retention, portal rules), `customs_document_requirements`, `carriers`, `carrier_tracking_mappings`, `claim_policies`, `tax_rates`, `system_settings`, `integration_configs`, `reference_counters`.
- **CRM and sales:** `customers`, `customer_contacts`, `customer_addresses`, `activities`, `leads`, `rate_cards`, `rate_card_rules`, `surcharges`, `quotations`, `quotation_items`, `quotation_packages`, `quotation_revisions` (JSON snapshot per revision), `approval_requests`.
- **Logistics:** `bookings` (sender/consignee as validated JSONB, plus indexed lane columns), `booking_packages`, `shipments`, `shipment_packages`, `shipment_events`, `pickup_tasks`, `proof_of_delivery_records`, `shipment_exceptions`, `customs_records` (estimate and assessment kept separately, each with its source), `documents`, `document_access_logs`, `document_requests`.
- **Finance:** `invoices`, `invoice_items`, `payments`, `payment_allocations`, `credit_notes`, `shipment_costs` (with an `is_estimate` flag).
- **Support:** `support_tickets`, `ticket_messages` (`is_internal`), `claims` (policy snapshot and computed cap), `claim_decisions`.
- **System:** `notification_templates`, `notifications`, `notification_delivery_logs`, `audit_logs`, `background_job_records`.

## Important constraints

- `bookings.quotation_id` is unique, so a quotation converts at most once. `shipments.booking_id` is also unique.
- `shipment_events (shipment_id, dedupe_key)` is unique, which stops duplicate carrier or manual events.
- `uq_open_exception_kind` is a partial unique index allowing one open or in-progress exception of each kind per shipment.
- `bookings.idempotency_key` and `payments.idempotency_key` are unique.
- Check constraints cover positive amounts and quantities, valid slab ranges, and enumerated statuses on bookings and invoices.
- `payment_allocations (payment_id, invoice_id)` is unique. The service layer also enforces that an allocation cannot exceed the invoice balance or the unallocated payment, and that currencies match.

## Derived values (intentionally not stored)

- **Invoice balance and paid amount** are always computed from allocations and credit notes.
- **"Overdue"** is computed from due date and balance; it is never a stored status.
- **Contribution margin** is computed per request, and missing data is reported explicitly.

## Runtime database roles (production)

`flyer_owner` owns the schema and runs migrations. `flyer_app` is used by api and worker and has DML rights only. It has no `UPDATE`, `DELETE` or `TRUNCATE` on `audit_logs` and `shipment_events`, and cannot create objects. The grants live in `deploy/postgres/grants.sql` and were verified against a real database.
