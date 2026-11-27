# Employee user guide

Sign in at `/login`. The menu shows only what your role allows. Press **Ctrl+K** (⌘K on Mac) to search shipments, customers, invoices and other records.

## Roles at a glance

| Role | Main areas |
|---|---|
| Super Administrator | Everything, including users, roles, settings and audit |
| Management | Dashboards, reports, approvals (discounts, claims, notifications), audit |
| Sales | Customers, enquiries, quotations, bookings, portal invitations |
| Operations | Bookings, shipments, pickups, tracking events, exceptions, customs, documents, delivery |
| Finance | Invoices, payments, reconciliation, credit, costs, financial reports |
| Customer Support | Tickets, claims (investigation and proposals), customer messages |
| Pickup / Delivery Agent | **My tasks** only: assigned pickups and deliveries |

Role permissions are editable under **User Management → Roles & permissions** by holders of `roles.manage`.

## The shipment lifecycle

1. **Enquiry** (Leads): log the request, assign it and set a follow-up date. **Convert to customer** checks for duplicates first; if a match exists, *link* to it rather than creating another customer.
2. **Quotation:**
   - Pick the customer, route, service and packages. The price panel shows actual, volumetric (L×W×H ÷ the service's divisor) and chargeable weight, with each line's source.
   - If no rate card covers the lane, either add one (Settings → Rate cards) or tick *manual base charge*.
   - **Submit**. Discounts above the configured threshold go to a manager for approval. Then **Send to customer**, and record acceptance or rejection (or the customer does it in the portal).
   - Editing creates a new revision and clears any prior discount approval.
3. **Booking:**
   - Use **Convert to booking** on an accepted quotation, or create a booking directly.
   - Mandatory before confirmation: sender, consignee, contents, declared value, packages, a shipping term for international shipments, and the customer's acknowledgement of the terms.
   - **Confirm** creates the shipment and its public tracking number. Customer portal requests arrive as *requested* bookings for you to confirm or reject.
4. **Pickup:**
   - Schedule it from the shipment's *Pickup & delivery* tab, then assign an agent.
   - The agent marks it *on my way*, *collected* or *failed* in **My tasks**. Collecting records the "Picked up" event automatically.
5. **Tracking:**
   - Record events on the shipment's *Tracking timeline* tab. Events older than the latest one stay in history but don't move the status backwards.
   - Final statuses (delivered, returned, cancelled) can only be overridden by managers, with a note.
   - Carrier integrations add events automatically only when configured (see INTEGRATIONS.md).
6. **Customs:**
   - The *Documents* tab shows the destination checklist. **Request from customer** puts an upload task in their portal and emails them.
   - On the *Customs* tab, record status, broker details and duties/taxes. **Estimates** and **actual assessments** are separate, each needing a source. The system never claims clearance is guaranteed.
7. **Delivery:** use **Record attempt** with the recipient name for a delivery, or a reason for a failed attempt. Attach a photo or signature where permitted. Failed attempts raise an exception automatically.
8. **Invoice:** go to Invoices → New → *From shipments*, which copies the accepted quotation charges. Review the draft, then **Issue**; this assigns the number and due date and locks the lines. Use credit notes for corrections.
9. **Payment:** **Record payment** and allocate it to invoices; partial payments are fine. An invoice becomes *Paid* only when allocations and credit notes cover the total. Finance then **reconciles** payments against the bank.
10. **Close:** close the shipment once it is final and has no open claims.

## Exceptions queue

**Tracking & Exceptions** lists open problems:
- no tracking update for X hours
- estimated delivery passed
- customs hold
- failed delivery
- carrier API failure
- missing carrier reference
- conflicting carrier events

Detection runs every 5 minutes in the worker; **Run detection now** triggers it immediately. Assign each exception, then resolve it with a note. Resolving does not change the shipment's status.

## Claims

1. The customer (portal) or support (staff) submits the claim. The system snapshots the default claim policy and computes the liability cap from its rules: the lowest of per-kg × weight, per-shipment cap and declared value, in the same currency.
2. Support investigates (internal notes) and **proposes** a settlement.
3. A different person with approval rights **decides**. Amounts above the cap require an explicit exception tick, which is audited.
4. **Mark paid** records the compensation as a shipment cost.

## Metric definitions (dashboards and reports)

| Metric | Definition |
|---|---|
| Bookings confirmed | Bookings whose confirmation time falls in the period |
| In transit / awaiting pickup / customs holds | Current counts (not period-bound) by status category |
| Delivered | Shipments whose actual delivery time falls in the period |
| Stale tracking | Open `stale_tracking` exceptions |
| ETA exceeded | Non-final shipments whose latest estimated delivery date is before today |
| Invoiced revenue | Sum of totals of issued, part-paid and paid invoices **dated** in the period, per currency. *Not cash.* |
| Payments collected | Non-void payments **received** in the period, per currency |
| Outstanding receivables | Σ (total − allocations − credit notes) over open invoices, per currency |
| Overdue | Open invoices with balance > 0 and due date before today |
| Recorded direct costs | Shipment costs incurred in the period, per currency (estimates included and flagged) |
| Contribution margin | For shipments created in the period that have a recorded **carrier** cost and revenue in a single currency: issued invoice line subtotals − recorded costs. Shipments without a carrier cost, not yet invoiced, or in mixed currencies are **excluded and counted**, never treated as zero. |
| Quote conversion | (accepted + converted) ÷ (accepted + converted + rejected + expired), for quotes created in the period |
| Carrier on-time rate | Delivered on or before the latest estimated delivery date ÷ delivered shipments that had an estimate |

No currency conversion is performed. Totals are always shown per currency.
