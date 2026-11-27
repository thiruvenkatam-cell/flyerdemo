"""Invoices, payments, allocations and credit notes.

Definitions (documented in docs/USER_GUIDE.md):
* Invoiced revenue  = sum of totals of issued/partially_paid/paid invoices (void excluded), by invoice_date.
* Collected         = sum of payment allocations (cash actually received and applied), by payment date.
* Balance due       = invoice total − allocations − issued credit notes.
* Overdue           = issued or partially paid, balance > 0 and due_date < today. Not stored; always computed.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.models import (CreditNote, Customer, Invoice, InvoiceItem, Payment, PaymentAllocation, Quotation, Shipment,
                        ShipmentCost)
from app.services import audit, notification_service, settings_service
from app.services.audit import Actor
from app.services.references import next_reference

CENT = Decimal("0.01")
OPEN_STATUSES = ("issued", "partially_paid")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def q2(v: Decimal) -> Decimal:
    return Decimal(v).quantize(CENT, rounding=ROUND_HALF_UP)


def paid_amount(db: Session, invoice_id: uuid.UUID) -> Decimal:
    return Decimal(db.scalar(select(func.coalesce(func.sum(PaymentAllocation.amount), 0))
                             .join(Payment, Payment.id == PaymentAllocation.payment_id)
                             .where(PaymentAllocation.invoice_id == invoice_id, Payment.voided_at.is_(None))))


def credited_amount(db: Session, invoice_id: uuid.UUID) -> Decimal:
    return Decimal(db.scalar(select(func.coalesce(func.sum(CreditNote.amount), 0))
                             .where(CreditNote.invoice_id == invoice_id, CreditNote.status == "issued")))


def balance(db: Session, inv: Invoice) -> Decimal:
    if inv.status in ("draft", "void"):
        return Decimal("0.00")
    return q2(inv.total - paid_amount(db, inv.id) - credited_amount(db, inv.id))


def display_status(inv: Invoice, bal: Decimal) -> str:
    if inv.status in OPEN_STATUSES and bal > 0 and inv.due_date and inv.due_date < date.today():
        return "overdue"
    return inv.status


def _recalc(inv: Invoice) -> None:
    sub = tax = disc = Decimal("0")
    for it in inv.items:
        it.line_subtotal = q2(it.quantity * it.unit_price)
        it.line_tax = q2(it.line_subtotal * it.tax_rate_percent / 100) if it.line_subtotal > 0 else Decimal("0.00")
        it.line_total = q2(it.line_subtotal + it.line_tax)
        if it.kind == "discount" or it.line_subtotal < 0:
            disc += -it.line_subtotal
        sub += it.line_subtotal
        tax += it.line_tax
    inv.subtotal, inv.tax_total, inv.discount_total = q2(sub), q2(tax), q2(disc)
    inv.total = q2(sub + tax)
    if inv.total < 0:
        raise ValidationFailed("Invoice total cannot be negative; use a credit note instead")


def _sync_status(db: Session, inv: Invoice) -> None:
    if inv.status in ("draft", "void"):
        return
    bal = balance(db, inv)
    paid = paid_amount(db, inv.id)
    inv.status = "paid" if bal <= 0 else ("partially_paid" if paid > 0 or credited_amount(db, inv.id) > 0 else "issued")


def create_invoice(db: Session, actor: Actor, customer_id: uuid.UUID, currency: str, items: list[dict], notes: str | None) -> Invoice:
    cust = db.get(Customer, customer_id)
    if cust is None:
        raise ValidationFailed("Unknown customer")
    for it in items:
        if it.get("shipment_id"):
            s = db.get(Shipment, it["shipment_id"])
            if s is None or s.customer_id != customer_id:
                raise ValidationFailed("Invoice lines may only reference this customer's shipments")
    inv = Invoice(customer_id=customer_id, currency=currency, status="draft", notes=notes, created_by_id=actor.user_id,
                  items=[InvoiceItem(sort_order=i, **it) for i, it in enumerate(items)])
    _recalc(inv)
    db.add(inv)
    db.flush()
    audit.record(db, actor, "invoice.created", "invoice", inv.id, f"Draft invoice for {cust.code}: {inv.total} {currency}")
    return inv


def lines_from_shipments(db: Session, customer_id: uuid.UUID, shipment_ids: list[uuid.UUID]) -> tuple[str, list[dict]]:
    """Build invoice lines from the accepted quotation of each shipment. Shipments without a quotation must be priced manually."""
    lines, currency = [], None
    for sid in shipment_ids:
        s = db.get(Shipment, sid)
        if s is None or s.customer_id != customer_id:
            raise ValidationFailed("Shipment not found for this customer")
        already = db.scalar(select(func.count()).select_from(InvoiceItem).join(Invoice, Invoice.id == InvoiceItem.invoice_id)
                            .where(InvoiceItem.shipment_id == sid, Invoice.status != "void"))
        if already:
            raise Conflict(f"Shipment {s.reference} is already on an invoice")
        from app.models import Booking

        b = db.get(Booking, s.booking_id)
        q = db.get(Quotation, b.quotation_id) if b and b.quotation_id else None
        if q is None:
            raise ValidationFailed(f"Shipment {s.reference} has no accepted quotation; add its charges manually")
        if currency and q.currency != currency:
            raise ValidationFailed("All shipments on one invoice must share a currency")
        currency = q.currency
        for item in q.items:
            kind = {"base": "freight", "surcharge": "surcharge", "handling": "handling", "discount": "discount"}.get(item.kind, "other")
            lines.append({"shipment_id": sid, "kind": kind, "description": f"{s.reference}: {item.description}",
                          "quantity": Decimal("1"), "unit_price": item.amount,
                          "tax_rate_percent": q.tax_rate_percent if item.taxable else Decimal("0")})
    return currency or "INR", lines


def update_draft(db: Session, actor: Actor, inv: Invoice, items: list[dict], notes: str | None, version: int) -> Invoice:
    if inv.version != version:
        raise Conflict("Invoice changed by someone else. Reload and try again.", code="stale_record")
    if inv.status != "draft":
        raise Conflict("Only draft invoices can be edited; use a credit note to adjust an issued invoice")
    inv.items = [InvoiceItem(sort_order=i, **it) for i, it in enumerate(items)]
    inv.notes = notes
    _recalc(inv)
    audit.record(db, actor, "invoice.draft_updated", "invoice", inv.id, f"Draft updated: {inv.total} {inv.currency}")
    return inv


def issue(db: Session, actor: Actor, inv: Invoice, invoice_date: date | None, due_date: date | None) -> Invoice:
    if inv.status != "draft":
        raise Conflict("Only draft invoices can be issued")
    if not inv.items or inv.total <= 0:
        raise ValidationFailed("Invoice must have lines and a positive total")
    cust = db.get(Customer, inv.customer_id)
    inv.invoice_date = invoice_date or date.today()
    terms = cust.credit_terms_days or int(settings_service.get_setting(db, "invoice_payment_terms_days"))
    inv.due_date = due_date or (inv.invoice_date + timedelta(days=terms))
    if inv.due_date < inv.invoice_date:
        raise ValidationFailed("Due date cannot be before the invoice date")
    inv.number = next_reference(db, "invoice")
    inv.status, inv.issued_at, inv.issued_by_id = "issued", _now(), actor.user_id
    notification_service.enqueue_event(db, "invoice_issued", cust, {"invoice_number": inv.number, "total": f"{inv.total} {inv.currency}",
                                       "due_date": inv.due_date.isoformat()}, "invoice", inv.id, "", actor)
    audit.record(db, actor, "invoice.issued", "invoice", inv.id, f"{inv.number} issued {inv.total} {inv.currency}")
    return inv


def void(db: Session, actor: Actor, inv: Invoice, reason: str) -> Invoice:
    if inv.status == "void":
        raise Conflict("Invoice is already void")
    if paid_amount(db, inv.id) > 0:
        raise Conflict("Invoice has payments allocated; unallocate or credit it instead")
    inv.status, inv.voided_at, inv.void_reason = "void", _now(), reason
    audit.record(db, actor, "invoice.voided", "invoice", inv.id, f"{inv.number or 'draft'} voided: {reason}")
    return inv


def issue_credit_note(db: Session, actor: Actor, inv: Invoice, amount: Decimal, reason: str) -> CreditNote:
    if inv.status not in OPEN_STATUSES + ("paid",):
        raise Conflict("Credit notes apply only to issued invoices")
    bal = balance(db, inv)
    if amount > bal:
        raise ValidationFailed(f"Credit cannot exceed the outstanding balance ({bal}). Refunds of paid amounts are recorded separately.")
    cn = CreditNote(number=next_reference(db, "credit_note"), invoice_id=inv.id, customer_id=inv.customer_id, amount=q2(amount),
                    currency=inv.currency, reason=reason, issued_by_id=actor.user_id, issued_at=_now())
    db.add(cn)
    db.flush()
    _sync_status(db, inv)
    audit.record(db, actor, "credit_note.issued", "invoice", inv.id, f"{cn.number} {cn.amount} {cn.currency}: {reason}")
    return cn


def record_payment(db: Session, actor: Actor, data: dict, allocations: list[dict]) -> Payment:
    if data.get("idempotency_key"):
        existing = db.execute(select(Payment).where(Payment.idempotency_key == data["idempotency_key"])).scalar_one_or_none()
        if existing:
            return existing
    cust = db.get(Customer, data["customer_id"])
    if cust is None:
        raise ValidationFailed("Unknown customer")
    p = Payment(reference=next_reference(db, "payment"), recorded_by_id=actor.user_id, **data)
    db.add(p)
    db.flush()
    allocate(db, actor, p, allocations)
    audit.record(db, actor, "payment.recorded", "payment", p.id, f"{p.reference} {p.amount} {p.currency} ({p.method})")
    return p


def unallocated(db: Session, p: Payment) -> Decimal:
    return q2(p.amount - sum((a.amount for a in p.allocations), Decimal("0")))


def allocate(db: Session, actor: Actor, p: Payment, allocations: list[dict]) -> None:
    if p.voided_at:
        raise Conflict("Payment is void")
    remaining = unallocated(db, p)
    for a in allocations:
        amt = q2(Decimal(a["amount"]))
        if amt <= 0:
            raise ValidationFailed("Allocation amounts must be positive")
        inv = db.execute(select(Invoice).where(Invoice.id == a["invoice_id"]).with_for_update()).scalar_one_or_none()
        if inv is None or inv.customer_id != p.customer_id:
            raise ValidationFailed("Invoice not found for this customer")
        if inv.status not in OPEN_STATUSES:
            raise Conflict(f"Invoice {inv.number or 'draft'} is {inv.status} and cannot receive payments")
        if inv.currency != p.currency:
            raise ValidationFailed("Payment and invoice currencies differ; record the payment in the invoice currency")
        bal = balance(db, inv)
        if amt > bal:
            raise ValidationFailed(f"Allocation {amt} exceeds invoice {inv.number} balance {bal}")
        if amt > remaining:
            raise ValidationFailed(f"Allocations exceed the unallocated payment amount ({remaining})")
        existing = next((x for x in p.allocations if x.invoice_id == inv.id), None)
        if existing:
            existing.amount = q2(existing.amount + amt)
        else:
            p.allocations.append(PaymentAllocation(invoice_id=inv.id, amount=amt, allocated_at=_now(), allocated_by_id=actor.user_id))
        db.flush()
        remaining -= amt
        _sync_status(db, inv)
        audit.record(db, actor, "payment.allocated", "invoice", inv.id, f"{p.reference} → {inv.number}: {amt} {p.currency}")


def void_payment(db: Session, actor: Actor, p: Payment, reason: str) -> Payment:
    if p.voided_at:
        raise Conflict("Payment already void")
    p.voided_at, p.void_reason = _now(), reason
    db.flush()
    for a in p.allocations:
        inv = db.get(Invoice, a.invoice_id)
        _sync_status(db, inv)
    audit.record(db, actor, "payment.voided", "payment", p.id, f"{p.reference} voided: {reason}")
    return p


def customer_outstanding(db: Session, customer_id: uuid.UUID) -> dict:
    invs = db.execute(select(Invoice).where(Invoice.customer_id == customer_id, Invoice.status.in_(OPEN_STATUSES))).scalars().all()
    by_cur: dict[str, Decimal] = {}
    overdue: dict[str, Decimal] = {}
    for inv in invs:
        b = balance(db, inv)
        by_cur[inv.currency] = by_cur.get(inv.currency, Decimal("0")) + b
        if display_status(inv, b) == "overdue":
            overdue[inv.currency] = overdue.get(inv.currency, Decimal("0")) + b
    cust = db.get(Customer, customer_id)
    pref = cust.preferred_currency if cust else None
    # Single-currency total only when all balances share the customer's currency (no FX conversion is performed).
    total = by_cur.get(pref) if set(by_cur) <= {pref} else None
    return {"by_currency": {k: str(q2(v)) for k, v in by_cur.items()}, "overdue_by_currency": {k: str(q2(v)) for k, v in overdue.items()},
            "total_outstanding": str(q2(total)) if total is not None else ("0.00" if not by_cur else None),
            "open_invoices": len(invs)}


def customer_statement(db: Session, cust: Customer) -> dict:
    invs = db.execute(select(Invoice).where(Invoice.customer_id == cust.id, Invoice.status.notin_(["draft", "void"]))
                      .order_by(Invoice.invoice_date)).scalars().all()
    pays = db.execute(select(Payment).where(Payment.customer_id == cust.id, Payment.voided_at.is_(None))
                      .order_by(Payment.received_on)).scalars().all()
    cns = db.execute(select(CreditNote).where(CreditNote.customer_id == cust.id, CreditNote.status == "issued")).scalars().all()
    entries = [{"date": i.invoice_date, "type": "invoice", "reference": i.number, "currency": i.currency, "debit": i.total,
                "credit": None, "due_date": i.due_date} for i in invs]
    entries += [{"date": p.received_on, "type": "payment", "reference": p.reference, "currency": p.currency, "debit": None,
                 "credit": p.amount} for p in pays]
    entries += [{"date": c.issued_at.date(), "type": "credit_note", "reference": c.number, "currency": c.currency, "debit": None,
                 "credit": c.amount} for c in cns]
    entries.sort(key=lambda e: (e["date"] or date.min, e["type"]))
    return {"customer": {"id": cust.id, "code": cust.code, "name": cust.display_name, "credit_limit": cust.credit_limit,
                         "credit_terms_days": cust.credit_terms_days, "credit_hold": cust.credit_hold},
            "entries": entries, "outstanding": customer_outstanding(db, cust.id)}


def send_overdue_reminders(db: Session) -> int:
    days = int(settings_service.get_setting(db, "payment_reminder_days_after_due"))
    cutoff = date.today() - timedelta(days=days)
    n = 0
    for inv in db.execute(select(Invoice).where(Invoice.status.in_(OPEN_STATUSES), Invoice.due_date <= cutoff)).scalars():
        if inv.last_reminder_at and inv.last_reminder_at > _now() - timedelta(days=7):
            continue
        bal = balance(db, inv)
        if bal <= 0:
            continue
        cust = db.get(Customer, inv.customer_id)
        n += notification_service.enqueue_event(db, "payment_overdue", cust, {"invoice_number": inv.number, "balance": f"{bal} {inv.currency}",
                                                "due_date": inv.due_date.isoformat()}, "invoice", inv.id, date.today().isoformat())
        inv.last_reminder_at = _now()
    db.commit()
    return n


def shipment_profitability(db: Session, shipment_id: uuid.UUID) -> dict:
    """Contribution margin = invoiced revenue (non-void lines) − recorded direct costs. Missing data is reported, not zero-filled."""
    s = db.get(Shipment, shipment_id)
    if s is None:
        raise NotFound("Shipment")
    rev = db.execute(select(Invoice.currency, func.sum(InvoiceItem.line_subtotal)).join(Invoice, Invoice.id == InvoiceItem.invoice_id)
                     .where(InvoiceItem.shipment_id == shipment_id, Invoice.status.notin_(["void", "draft"]))
                     .group_by(Invoice.currency)).all()
    costs = db.execute(select(ShipmentCost.currency, ShipmentCost.cost_type, func.sum(ShipmentCost.amount), func.bool_or(ShipmentCost.is_estimate))
                       .where(ShipmentCost.shipment_id == shipment_id).group_by(ShipmentCost.currency, ShipmentCost.cost_type)).all()
    revenue = {c: q2(v) for c, v in rev}
    cost_total: dict[str, Decimal] = {}
    has_estimates = False
    for cur, _, amt, est in costs:
        cost_total[cur] = cost_total.get(cur, Decimal("0")) + Decimal(amt)
        has_estimates = has_estimates or bool(est)
    has_carrier_cost = any(t == "carrier" for _, t, _, _ in costs)
    missing = []
    if not revenue:
        missing.append("no issued invoice lines")
    if not has_carrier_cost:
        missing.append("carrier cost not recorded")
    margin = None
    if revenue and cost_total and len(set(revenue) | set(cost_total)) == 1 and has_carrier_cost:
        cur = next(iter(revenue))
        margin = {"currency": cur, "amount": str(q2(revenue[cur] - cost_total.get(cur, Decimal("0"))))}
    elif len(set(revenue) | set(cost_total)) > 1:
        missing.append("mixed currencies (no FX conversion performed)")
    return {"revenue": {k: str(v) for k, v in revenue.items()},
            "costs": [{"currency": c, "cost_type": t, "amount": str(q2(a)), "includes_estimates": bool(e)} for c, t, a, e in costs],
            "contribution_margin": margin, "includes_estimated_costs": has_estimates, "missing_data": missing}
