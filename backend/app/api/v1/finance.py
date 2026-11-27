"""Invoices, payments, credit notes."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import require
from app.api.v1._util import PageParams, apply_sort, get_or_404, like, page_params, paginate
from app.api.v1.quotations import company_info
from app.core.db import get_db
from app.core.errors import Conflict, NotFound
from app.models import CreditNote, Customer, Invoice, Payment, PaymentAllocation
from app.schemas.common import CurrencyCode
from app.services import audit, finance_service, pdf_service
from app.services.audit import Actor

router = APIRouter(tags=["finance"])


class InvoiceLine(BaseModel):
    shipment_id: uuid.UUID | None = None
    kind: Literal["freight", "handling", "surcharge", "duties_recharge", "discount", "other"]
    description: str = Field(min_length=1, max_length=255)
    quantity: Decimal = Field(default=Decimal("1"), gt=0, max_digits=10, decimal_places=3)
    unit_price: Decimal = Field(max_digits=14, decimal_places=2)
    tax_rate_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100)


class InvoiceIn(BaseModel):
    customer_id: uuid.UUID
    currency: CurrencyCode
    items: list[InvoiceLine] = Field(min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)


class FromShipmentsIn(BaseModel):
    customer_id: uuid.UUID
    shipment_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)


class InvoiceUpdate(BaseModel):
    version: int
    items: list[InvoiceLine] = Field(min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)


class IssueIn(BaseModel):
    invoice_date: date | None = None
    due_date: date | None = None


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=255)


class CreditNoteIn(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    reason: str = Field(min_length=3, max_length=255)


class AllocationIn(BaseModel):
    invoice_id: uuid.UUID
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)


class PaymentIn(BaseModel):
    customer_id: uuid.UUID
    received_on: date
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency: CurrencyCode
    method: Literal["bank_transfer", "cash", "cheque", "card_terminal", "upi", "other"]
    external_reference: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=2000)
    allocations: list[AllocationIn] = Field(default_factory=list, max_length=100)


def invoice_out(db: Session, inv: Invoice, detail: bool = False) -> dict:
    bal = finance_service.balance(db, inv)
    d = {c.key: getattr(inv, c.key) for c in Invoice.__table__.columns}
    d["balance"] = bal
    d["amount_paid"] = finance_service.paid_amount(db, inv.id) if inv.status not in ("draft", "void") else Decimal("0")
    d["display_status"] = finance_service.display_status(inv, bal)
    c = db.get(Customer, inv.customer_id)
    d["customer_name"] = c.display_name if c else None
    if detail:
        d["items"] = [{k: getattr(i, k) for k in ("id", "shipment_id", "kind", "description", "quantity", "unit_price", "tax_rate_percent",
                                                  "line_subtotal", "line_tax", "line_total")} for i in inv.items]
        d["payments"] = [{"payment_id": a.payment_id, "reference": p.reference, "amount": a.amount, "received_on": p.received_on,
                          "method": p.method, "voided": p.voided_at is not None}
                         for a, p in db.execute(select(PaymentAllocation, Payment).join(Payment, Payment.id == PaymentAllocation.payment_id)
                                                .where(PaymentAllocation.invoice_id == inv.id)).all()]
        d["credit_notes"] = [{"number": cn.number, "amount": cn.amount, "reason": cn.reason, "issued_at": cn.issued_at, "status": cn.status}
                             for cn in db.execute(select(CreditNote).where(CreditNote.invoice_id == inv.id)).scalars()]
    return d


@router.get("/invoices")
def list_invoices(q: str | None = Query(None, max_length=100), status: str | None = None, customer_id: uuid.UUID | None = None,
                  overdue: bool = False, p: PageParams = Depends(page_params), actor: Actor = Depends(require("invoices.view")),
                  db: Session = Depends(get_db)):
    stmt = select(Invoice).join(Customer, Customer.id == Invoice.customer_id)
    if q:
        stmt = stmt.where(or_(Invoice.number.ilike(like(q)), Customer.display_name.ilike(like(q))))
    if status:
        stmt = stmt.where(Invoice.status.in_(status.split(",")))
    if customer_id:
        stmt = stmt.where(Invoice.customer_id == customer_id)
    if overdue:
        stmt = stmt.where(Invoice.status.in_(finance_service.OPEN_STATUSES), Invoice.due_date < date.today())
    stmt = apply_sort(stmt, Invoice, p.sort, {"created_at", "due_date", "invoice_date", "total", "number"}, Invoice.created_at.desc())
    return paginate(db, stmt, p, lambda i: invoice_out(db, i))


@router.post("/invoices", status_code=201)
def create_invoice(body: InvoiceIn, actor: Actor = Depends(require("invoices.manage")), db: Session = Depends(get_db)):
    inv = finance_service.create_invoice(db, actor, body.customer_id, body.currency, [i.model_dump() for i in body.items], body.notes)
    db.commit()
    return invoice_out(db, inv, True)


@router.post("/invoices/from-shipments", status_code=201)
def from_shipments(body: FromShipmentsIn, actor: Actor = Depends(require("invoices.manage")), db: Session = Depends(get_db)):
    cur, lines = finance_service.lines_from_shipments(db, body.customer_id, body.shipment_ids)
    inv = finance_service.create_invoice(db, actor, body.customer_id, cur, lines, body.notes)
    db.commit()
    return invoice_out(db, inv, True)


@router.get("/invoices/{iid}")
def get_invoice(iid: uuid.UUID, actor: Actor = Depends(require("invoices.view")), db: Session = Depends(get_db)):
    return invoice_out(db, get_or_404(db, Invoice, iid, "Invoice"), True)


@router.put("/invoices/{iid}")
def update_invoice(iid: uuid.UUID, body: InvoiceUpdate, actor: Actor = Depends(require("invoices.manage")), db: Session = Depends(get_db)):
    inv = get_or_404(db, Invoice, iid, "Invoice")
    finance_service.update_draft(db, actor, inv, [i.model_dump() for i in body.items], body.notes, body.version)
    db.commit()
    return invoice_out(db, inv, True)


def _locked(db: Session, iid: uuid.UUID) -> Invoice:
    inv = db.execute(select(Invoice).where(Invoice.id == iid).with_for_update()).scalar_one_or_none()
    if inv is None:
        raise NotFound("Invoice")
    return inv


@router.post("/invoices/{iid}/issue")
def issue(iid: uuid.UUID, body: IssueIn, actor: Actor = Depends(require("invoices.manage")), db: Session = Depends(get_db)):
    inv = _locked(db, iid)
    finance_service.issue(db, actor, inv, body.invoice_date, body.due_date)
    db.commit()
    return invoice_out(db, inv, True)


@router.post("/invoices/{iid}/void")
def void(iid: uuid.UUID, body: ReasonIn, actor: Actor = Depends(require("invoices.manage")), db: Session = Depends(get_db)):
    inv = _locked(db, iid)
    finance_service.void(db, actor, inv, body.reason)
    db.commit()
    return invoice_out(db, inv, True)


@router.post("/invoices/{iid}/credit-notes", status_code=201)
def credit_note(iid: uuid.UUID, body: CreditNoteIn, actor: Actor = Depends(require("credit.manage")), db: Session = Depends(get_db)):
    inv = _locked(db, iid)
    cn = finance_service.issue_credit_note(db, actor, inv, body.amount, body.reason)
    db.commit()
    return {"number": cn.number, "invoice": invoice_out(db, inv, True)}


@router.get("/invoices/{iid}/pdf")
def invoice_pdf(iid: uuid.UUID, actor: Actor = Depends(require("invoices.view")), db: Session = Depends(get_db)):
    inv = get_or_404(db, Invoice, iid, "Invoice")
    data = pdf_service.invoice_pdf(inv, db.get(Customer, inv.customer_id), finance_service.balance(db, inv), company_info(db))
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{inv.number or "draft-invoice"}.pdf"'})


@router.post("/invoices/{iid}/send-reminder")
def reminder(iid: uuid.UUID, actor: Actor = Depends(require("invoices.manage")), db: Session = Depends(get_db)):
    from app.services import notification_service

    inv = get_or_404(db, Invoice, iid, "Invoice")
    bal = finance_service.balance(db, inv)
    if inv.status not in finance_service.OPEN_STATUSES or bal <= 0:
        raise Conflict("Invoice has no outstanding balance")
    n = notification_service.enqueue_event(db, "payment_overdue", db.get(Customer, inv.customer_id),
                                           {"invoice_number": inv.number, "balance": f"{bal} {inv.currency}", "due_date": str(inv.due_date)},
                                           "invoice", inv.id, datetime.now(timezone.utc).strftime("%Y%m%d%H"), actor)
    inv.last_reminder_at = datetime.now(timezone.utc)
    audit.record(db, actor, "invoice.reminder_sent", "invoice", inv.id, f"Reminder queued ({n} recipients)")
    db.commit()
    return {"queued": n}


# ---------------- Payments ----------------

def payment_out(db: Session, p: Payment) -> dict:
    d = {c.key: getattr(p, c.key) for c in Payment.__table__.columns if c.key != "idempotency_key"}
    d["unallocated"] = finance_service.unallocated(db, p)
    inv_numbers = dict(db.execute(select(Invoice.id, Invoice.number).where(Invoice.id.in_([a.invoice_id for a in p.allocations] or [uuid.uuid4()]))).all())
    d["allocations"] = [{"invoice_id": a.invoice_id, "invoice_number": inv_numbers.get(a.invoice_id), "amount": a.amount} for a in p.allocations]
    c = db.get(Customer, p.customer_id)
    d["customer_name"] = c.display_name if c else None
    return d


@router.get("/payments")
def list_payments(customer_id: uuid.UUID | None = None, reconciliation_status: str | None = None, date_from: date | None = None,
                  date_to: date | None = None, p: PageParams = Depends(page_params), actor: Actor = Depends(require("payments.view")),
                  db: Session = Depends(get_db)):
    stmt = select(Payment)
    if customer_id:
        stmt = stmt.where(Payment.customer_id == customer_id)
    if reconciliation_status:
        stmt = stmt.where(Payment.reconciliation_status == reconciliation_status)
    if date_from:
        stmt = stmt.where(Payment.received_on >= date_from)
    if date_to:
        stmt = stmt.where(Payment.received_on <= date_to)
    stmt = apply_sort(stmt, Payment, p.sort, {"received_on", "amount", "created_at"}, Payment.received_on.desc())
    return paginate(db, stmt, p, lambda x: payment_out(db, x))


@router.post("/payments", status_code=201)
def create_payment(body: PaymentIn, idempotency_key: str | None = Header(None, max_length=80),
                   actor: Actor = Depends(require("payments.manage")), db: Session = Depends(get_db)):
    data = body.model_dump(exclude={"allocations"})
    data["idempotency_key"] = idempotency_key
    pay = finance_service.record_payment(db, actor, data, [a.model_dump() for a in body.allocations])
    db.commit()
    return payment_out(db, pay)


@router.get("/payments/{pid}")
def get_payment(pid: uuid.UUID, actor: Actor = Depends(require("payments.view")), db: Session = Depends(get_db)):
    return payment_out(db, get_or_404(db, Payment, pid, "Payment"))


@router.post("/payments/{pid}/allocate")
def allocate(pid: uuid.UUID, body: list[AllocationIn], actor: Actor = Depends(require("payments.manage")), db: Session = Depends(get_db)):
    pay = db.execute(select(Payment).where(Payment.id == pid).with_for_update()).scalar_one_or_none()
    if pay is None:
        raise NotFound("Payment")
    finance_service.allocate(db, actor, pay, [a.model_dump() for a in body])
    db.commit()
    return payment_out(db, pay)


@router.post("/payments/{pid}/reconcile")
def reconcile(pid: uuid.UUID, actor: Actor = Depends(require("payments.reconcile")), db: Session = Depends(get_db)):
    pay = get_or_404(db, Payment, pid, "Payment")
    if pay.voided_at:
        raise Conflict("Payment is void")
    pay.reconciliation_status, pay.reconciled_by_id, pay.reconciled_at = "reconciled", actor.id, datetime.now(timezone.utc)
    audit.record(db, actor, "payment.reconciled", "payment", pay.id, f"{pay.reference} reconciled")
    db.commit()
    return payment_out(db, pay)


@router.post("/payments/{pid}/void")
def void_payment(pid: uuid.UUID, body: ReasonIn, actor: Actor = Depends(require("payments.manage")), db: Session = Depends(get_db)):
    pay = db.execute(select(Payment).where(Payment.id == pid).with_for_update()).scalar_one_or_none()
    if pay is None:
        raise NotFound("Payment")
    finance_service.void_payment(db, actor, pay, body.reason)
    db.commit()
    return payment_out(db, pay)
