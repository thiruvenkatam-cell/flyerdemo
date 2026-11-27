# Customer portal

URL: `/portal`. The portal is mobile-first, with a bottom navigation bar on phones.

## Access

- Access is **by invitation only.** Staff open a customer → *Portal access* → *Invite*. The invitee gets a single-use link (valid 72 h) to set a password. An existing portal user can join another account by confirming their current password.
- **Each membership has:**
  - a role: *admin* (can edit account contact details) or *member*
  - **can view invoices** (off by default)
  - **can book** (on by default)
- Staff can suspend a membership instantly from the same screen.
- Password reset is self-service at `/portal/forgot-password`.

## What customers can do

| Feature | Details |
|---|---|
| Shipments | List (search, in-progress filter) and detail: customer-facing status labels, event history (customer-visible events only), estimated delivery range labelled as an estimate, proof of delivery (time and recipient name), customs status, and duty/tax **estimates** clearly marked as not final |
| Document requests | Upload requested documents (PDF/JPEG/PNG/WEBP, ≤15 MB); the request closes automatically and staff review the file |
| Documents | Download documents staff marked as customer-visible, plus their own uploads |
| Bookings | Submit booking requests (with terms acknowledgement); staff confirm or reject; duplicate submissions are prevented |
| Quotes | View sent quotations, download the PDF, accept or decline; request a new quote |
| Invoices | Only with invoice permission: list, balance, status, PDF |
| Support | Open tickets (optionally linked to a shipment), read staff replies (internal notes are never shown), reply |
| Claims | Submit loss or damage claims with photos; see the decision, approved amount and the policy terms |
| Profile | Name, phone, email notification preference, password |

## What customers never see

Other customers' data, internal notes and events, staff names beyond a first name on replies, carrier costs, margins, rate cards, investigation notes, proposed settlement amounts, audit logs, and sensitive documents unless staff explicitly share them.

## Public tracking (no login)

`/track/<tracking number>` shows status, origin and destination cities, the estimated delivery range, piece count and the event history (status, time and location only). It is rate-limited. Whether cities and events are shown is configurable under **System Settings → Business rules**. The public enquiry form on `/` creates a lead; it has a honeypot and a rate limit.
