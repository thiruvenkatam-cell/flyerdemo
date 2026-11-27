"""Quotation lifecycle: draft -> (pending_approval -> approved) -> sent -> accepted/rejected/expired -> converted."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.models import (ApprovalRequest, Customer, Lead, Quotation, QuotationItem, QuotationPackage, QuotationRevision,
                        Service, TaxRate)
from app.services import audit, notification_service, pricing, settings_service
from app.services.audit import Actor
from app.services.references import next_reference

EDITABLE = {"draft", "pending_approval", "approved"}
OPEN = {"draft", "pending_approval", "approved", "sent"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def default_tax_rate(db: Session) -> Decimal:
    code = settings_service.get_setting(db, "default_tax_rate_code")
    if not code:
        return Decimal("0")
    tr = db.execute(select(TaxRate).where(TaxRate.code == code, TaxRate.is_active.is_(True))).scalar_one_or_none()
    return tr.rate_percent if tr else Decimal("0")


def calculate(db: Session, data: dict) -> pricing.PriceResult:
    service = db.get(Service, data["service_id"])
    if service is None or not service.is_active:
        raise ValidationFailed("Unknown or inactive service")
    pkgs = [pricing.Pkg(p["quantity"], p["length_cm"], p["width_cm"], p["height_cm"], p["weight_kg"]) for p in data["packages"]]
    extra = [pricing.Line(e.get("kind", "handling"), e.get("code"), e["description"], Decimal(e["amount"]), e.get("taxable", True))
             for e in data.get("extra_charges") or []]
    tax = data.get("tax_rate_percent")
    return pricing.price(
        db, service=service, customer_id=data.get("customer_id"), origin_country=data["origin_country"],
        destination_country=data["destination_country"], destination_postal=data.get("destination_postal_code"),
        packages=pkgs, currency=data.get("currency"), on=date.today(), extra_lines=extra,
        discount_amount=Decimal(data.get("discount_amount") or 0),
        tax_rate_percent=Decimal(tax) if tax is not None else default_tax_rate(db),
        manual_base_charge=Decimal(data["manual_base_charge"]) if data.get("manual_base_charge") is not None else None,
    )


def _apply(q: Quotation, data: dict, r: pricing.PriceResult) -> None:
    for k in ("origin_country", "origin_city", "origin_postal_code", "destination_country", "destination_city",
              "destination_postal_code", "shipment_type", "contents_description", "service_id", "carrier_id", "shipping_term_id",
              "exclusions", "conditions", "customer_notes", "internal_notes", "discount_reason"):
        if k in data:
            setattr(q, k, data[k])
    q.currency = r.currency
    q.rate_card_id = uuid.UUID(r.rate_card_id) if r.rate_card_id else None
    q.package_count = sum(p["quantity"] for p in data["packages"])
    q.actual_weight_kg, q.volumetric_weight_kg, q.chargeable_weight_kg = r.weights.actual, r.weights.volumetric, r.weights.chargeable
    q.volumetric_divisor = r.weights.divisor
    q.base_charge, q.surcharge_total, q.discount_amount = r.base_charge, r.surcharge_total, r.discount_amount
    q.subtotal, q.tax_rate_percent, q.tax_total, q.total = r.subtotal, r.tax_rate_percent, r.tax_total, r.total
    q.internal_cost_estimate = r.internal_cost
    q.pricing_source = "manual" if data.get("manual_base_charge") is not None else "rate_card"
    q.pricing_breakdown = r.breakdown
    q.transit_days_min = data.get("transit_days_min") or r.transit_days_min
    q.transit_days_max = data.get("transit_days_max") or r.transit_days_max
    q.packages = [QuotationPackage(quantity=p["quantity"], length_cm=p["length_cm"], width_cm=p["width_cm"],
                                   height_cm=p["height_cm"], weight_kg=p["weight_kg"]) for p in data["packages"]]
    items = [QuotationItem(kind=l.kind, code=l.code, description=l.description, amount=l.amount, taxable=l.taxable, sort_order=i)
             for i, l in enumerate(r.lines)]
    if r.discount_amount > 0:
        items.append(QuotationItem(kind="discount", code="DISC", description=data.get("discount_reason") or "Discount",
                                   amount=-r.discount_amount, taxable=False, sort_order=len(items)))
    q.items = items


def _needs_approval(db: Session, r: pricing.PriceResult) -> bool:
    if r.discount_amount <= 0:
        return False
    gross = r.subtotal + r.discount_amount
    threshold = Decimal(settings_service.get_setting(db, "quote_discount_approval_percent"))
    return gross > 0 and (r.discount_amount / gross * 100) > threshold


def _snapshot(db: Session, q: Quotation, actor: Actor, reason: str) -> None:
    snap = audit.snapshot(q)
    snap["items"] = [{"kind": i.kind, "code": i.code, "description": i.description, "amount": str(i.amount)} for i in q.items]
    snap["packages"] = [{"quantity": p.quantity, "l": str(p.length_cm), "w": str(p.width_cm), "h": str(p.height_cm),
                         "kg": str(p.weight_kg)} for p in q.packages]
    db.add(QuotationRevision(quotation_id=q.id, revision=q.revision, snapshot=snap, created_at=_now(), created_by_id=actor.user_id,
                             reason=reason))


def create(db: Session, actor: Actor, data: dict) -> Quotation:
    cust = db.get(Customer, data["customer_id"])
    if cust is None or cust.archived_at:
        raise ValidationFailed("Unknown or archived customer")
    if data.get("lead_id"):
        lead = db.get(Lead, data["lead_id"])
        if lead is None:
            raise ValidationFailed("Unknown enquiry")
        if lead.customer_id and lead.customer_id != cust.id:
            raise ValidationFailed("Enquiry belongs to a different customer")
    r = calculate(db, data)
    validity = int(settings_service.get_setting(db, "quote_validity_days"))
    q = Quotation(reference=next_reference(db, "quotation"), customer_id=cust.id, lead_id=data.get("lead_id"), status="draft",
                  valid_until=data.get("valid_until") or (date.today() + timedelta(days=validity)), created_by_id=actor.user_id,
                  requested_via_portal=data.get("requested_via_portal", False))
    _apply(q, data, r)
    db.add(q)
    db.flush()
    _snapshot(db, q, actor, "created")
    if data.get("lead_id"):
        db.execute(update(Lead).where(Lead.id == data["lead_id"], Lead.status.in_(["new", "contacted", "qualification"]))
                   .values(status="quotation_in_progress", customer_id=cust.id))
    audit.record(db, actor, "quotation.created", "quotation", q.id, f"{q.reference} {q.total} {q.currency}")
    return q


def get_for_update(db: Session, qid: uuid.UUID) -> Quotation:
    q = db.execute(select(Quotation).where(Quotation.id == qid).with_for_update()).scalar_one_or_none()
    if q is None:
        raise NotFound("Quotation")
    return q


def update_quote(db: Session, actor: Actor, q: Quotation, data: dict, version: int) -> Quotation:
    if q.version != version:
        raise Conflict("This quotation was changed by someone else. Reload and try again.", code="stale_record")
    if q.status not in EDITABLE:
        raise Conflict(f"A {q.status} quotation cannot be edited. Create a new revision by cancelling and re-quoting.")
    r = calculate(db, {**data, "customer_id": q.customer_id})
    _apply(q, data, r)
    q.revision += 1
    if q.status in ("approved", "pending_approval"):
        q.status, q.approved_by_id, q.approved_at = "draft", None, None  # material change voids prior approval
    if "valid_until" in data and data["valid_until"]:
        q.valid_until = data["valid_until"]
    db.flush()
    _snapshot(db, q, actor, data.get("revision_reason") or "edited")
    audit.record(db, actor, "quotation.revised", "quotation", q.id, f"{q.reference} revision {q.revision}: {q.total} {q.currency}")
    return q


def submit(db: Session, actor: Actor, q: Quotation) -> Quotation:
    """Move a draft forward: discounts above threshold need approval; otherwise approved for sending."""
    if q.status != "draft":
        raise Conflict("Only draft quotations can be submitted")
    gross = q.subtotal + q.discount_amount
    threshold = Decimal(settings_service.get_setting(db, "quote_discount_approval_percent"))
    if q.discount_amount > 0 and gross > 0 and (q.discount_amount / gross * 100) > threshold:
        q.status = "pending_approval"
        db.add(ApprovalRequest(kind="quote_discount", entity_type="quotation", entity_id=q.id, amount=q.discount_amount,
                               currency=q.currency, reason=q.discount_reason or "Discount above threshold",
                               requested_by_id=actor.user_id))
        audit.record(db, actor, "quotation.approval_requested", "quotation", q.id, f"Discount {q.discount_amount} needs approval")
    else:
        q.status = "approved"
        q.approved_at = _now()
        audit.record(db, actor, "quotation.ready", "quotation", q.id, f"{q.reference} ready to send")
    return q


def decide_discount(db: Session, actor: Actor, q: Quotation, approve: bool, note: str | None) -> Quotation:
    if not actor.has("quotations.approve_discount"):
        raise Forbidden()
    if q.status != "pending_approval":
        raise Conflict("Quotation is not awaiting approval")
    if q.created_by_id == actor.user_id and not actor.has("settings.manage"):
        raise Forbidden("You cannot approve a discount on your own quotation")
    req = db.execute(select(ApprovalRequest).where(ApprovalRequest.entity_id == q.id, ApprovalRequest.status == "pending")
                     ).scalars().first()
    if req:
        req.status, req.decided_by_id, req.decided_at, req.decision_note = ("approved" if approve else "rejected"), actor.user_id, _now(), note
    if approve:
        q.status, q.approved_by_id, q.approved_at = "approved", actor.user_id, _now()
    else:
        q.status = "draft"
    audit.record(db, actor, "quotation.discount_" + ("approved" if approve else "rejected"), "quotation", q.id,
                 f"{q.reference}: {note or ''}")
    return q


def mark_sent(db: Session, actor: Actor, q: Quotation) -> Quotation:
    if q.status not in ("approved", "sent"):
        raise Conflict("Only approved quotations can be sent")
    if q.valid_until < date.today():
        raise Conflict("Quotation has expired; extend validity before sending")
    q.status, q.sent_at = "sent", _now()
    cust = db.get(Customer, q.customer_id)
    notification_service.enqueue_event(db, "quotation_sent", cust, {"quote_ref": q.reference, "total": f"{q.total} {q.currency}",
                                       "valid_until": q.valid_until.isoformat()}, "quotation", q.id, str(q.revision), actor)
    if q.lead_id:
        db.execute(update(Lead).where(Lead.id == q.lead_id, Lead.status.notin_(["converted", "lost", "cancelled"]))
                   .values(status="quotation_sent"))
    audit.record(db, actor, "quotation.sent", "quotation", q.id, f"{q.reference} sent to customer")
    return q


def respond(db: Session, actor: Actor, q: Quotation, accept: bool, by: str | None, reason: str | None) -> Quotation:
    if q.status != "sent":
        raise Conflict("Only quotations that have been sent can be accepted or rejected")
    if accept and q.valid_until < date.today():
        q.status = "expired"
        db.flush()
        raise Conflict("This quotation has expired and can no longer be accepted")
    q.status = "accepted" if accept else "rejected"
    q.responded_at, q.response_by, q.rejection_reason = _now(), by, (None if accept else reason)
    if q.lead_id and not accept:
        db.execute(update(Lead).where(Lead.id == q.lead_id).values(status="follow_up_required"))
    audit.record(db, actor, f"quotation.{q.status}", "quotation", q.id, f"{q.reference} {q.status} by {by or actor.label}")
    return q


def cancel(db: Session, actor: Actor, q: Quotation, reason: str) -> Quotation:
    if q.status in ("converted", "cancelled"):
        raise Conflict(f"Quotation is already {q.status}")
    q.status = "cancelled"
    q.internal_notes = ((q.internal_notes or "") + f"\nCancelled: {reason}").strip()
    audit.record(db, actor, "quotation.cancelled", "quotation", q.id, f"{q.reference}: {reason}")
    return q


def expire_due(db: Session) -> int:
    res = db.execute(update(Quotation).where(Quotation.status.in_(["draft", "approved", "sent", "pending_approval"]),
                                             Quotation.valid_until < date.today()).values(status="expired"))
    return res.rowcount or 0
