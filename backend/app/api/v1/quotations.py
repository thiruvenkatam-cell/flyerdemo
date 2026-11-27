"""Quotations, rate cards and surcharges."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import require
from app.api.v1._util import PageParams, apply_sort, get_or_404, like, page_params, paginate
from app.core.db import get_db
from app.core.errors import ValidationFailed
from app.models import Customer, Quotation, QuotationRevision, RateCard, RateCardRule, Service, ShippingTerm, Surcharge
from app.schemas.common import CountryCode, CurrencyCode, PackageIn
from app.services import audit, pdf_service, quotation_service, settings_service
from app.services.audit import Actor

router = APIRouter(tags=["quotations"])


class ExtraCharge(BaseModel):
    kind: Literal["handling", "surcharge", "other"] = "handling"
    code: str | None = Field(default=None, max_length=30)
    description: str = Field(min_length=1, max_length=200)
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    taxable: bool = True


class QuoteCalc(BaseModel):
    customer_id: uuid.UUID | None = None
    origin_country: CountryCode
    origin_city: str | None = Field(default=None, max_length=100)
    origin_postal_code: str | None = Field(default=None, max_length=20)
    destination_country: CountryCode
    destination_city: str | None = Field(default=None, max_length=100)
    destination_postal_code: str | None = Field(default=None, max_length=20)
    service_id: uuid.UUID
    currency: CurrencyCode | None = None
    packages: list[PackageIn] = Field(min_length=1, max_length=50)
    extra_charges: list[ExtraCharge] = Field(default_factory=list, max_length=20)
    discount_amount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    tax_rate_percent: Decimal | None = Field(default=None, ge=0, le=100)
    manual_base_charge: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)


class QuoteIn(QuoteCalc):
    customer_id: uuid.UUID
    lead_id: uuid.UUID | None = None
    shipment_type: Literal["document", "parcel", "freight"] = "parcel"
    contents_description: str | None = Field(default=None, max_length=255)
    carrier_id: uuid.UUID | None = None
    shipping_term_id: uuid.UUID | None = None
    valid_until: date | None = None
    transit_days_min: int | None = Field(default=None, ge=0, le=120)
    transit_days_max: int | None = Field(default=None, ge=0, le=120)
    exclusions: str | None = Field(default=None, max_length=2000)
    conditions: str | None = Field(default=None, max_length=2000)
    customer_notes: str | None = Field(default=None, max_length=2000)
    internal_notes: str | None = Field(default=None, max_length=2000)
    discount_reason: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def _check(self):
        if self.discount_amount > 0 and not self.discount_reason:
            raise ValueError("discount_reason is required when a discount is applied")
        if self.transit_days_min and self.transit_days_max and self.transit_days_min > self.transit_days_max:
            raise ValueError("transit_days_min cannot exceed transit_days_max")
        return self


class QuoteUpdate(QuoteIn):
    version: int
    revision_reason: str | None = Field(default=None, max_length=255)


class DecisionIn(BaseModel):
    approve: bool
    note: str | None = Field(default=None, max_length=500)


class RespondIn(BaseModel):
    accept: bool
    responded_by: str | None = Field(default=None, max_length=150)
    reason: str | None = Field(default=None, max_length=255)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=1, max_length=255)


def quote_out(q: Quotation, actor: Actor, db: Session | None = None) -> dict:
    d = {c.key: getattr(q, c.key) for c in Quotation.__table__.columns}
    if not actor.has("quotations.view_margin"):
        d.pop("internal_cost_estimate", None)
        bd = dict(d.get("pricing_breakdown") or {})
        d["pricing_breakdown"] = bd
    else:
        cost = q.internal_cost_estimate
        d["estimated_margin"] = (q.subtotal - cost) if cost is not None else None
    d["items"] = [{"kind": i.kind, "code": i.code, "description": i.description, "amount": i.amount, "taxable": i.taxable} for i in q.items]
    d["packages"] = [{"quantity": p.quantity, "length_cm": p.length_cm, "width_cm": p.width_cm, "height_cm": p.height_cm,
                      "weight_kg": p.weight_kg} for p in q.packages]
    if db is not None:
        c = db.get(Customer, q.customer_id)
        d["customer_name"] = c.display_name if c else None
    return d


def _calc_out(r, actor: Actor) -> dict:
    out = {"currency": r.currency, "actual_weight_kg": r.weights.actual, "volumetric_weight_kg": r.weights.volumetric,
           "chargeable_weight_kg": r.weights.chargeable, "volumetric_divisor": r.weights.divisor, "base_charge": r.base_charge,
           "surcharge_total": r.surcharge_total, "discount_amount": r.discount_amount, "subtotal": r.subtotal,
           "tax_rate_percent": r.tax_rate_percent, "tax_total": r.tax_total, "total": r.total,
           "transit_days_min": r.transit_days_min, "transit_days_max": r.transit_days_max,
           "lines": [{"kind": l.kind, "code": l.code, "description": l.description, "amount": l.amount} for l in r.lines],
           "breakdown": r.breakdown, "requires_approval": False}
    if actor.has("quotations.view_margin"):
        out["internal_cost_estimate"] = r.internal_cost
    return out


@router.post("/quotations/calculate")
def calculate(body: QuoteCalc, actor: Actor = Depends(require("quotations.manage")), db: Session = Depends(get_db)):
    r = quotation_service.calculate(db, body.model_dump())
    out = _calc_out(r, actor)
    gross = r.subtotal + r.discount_amount
    threshold = Decimal(settings_service.get_setting(db, "quote_discount_approval_percent"))
    out["requires_approval"] = bool(r.discount_amount > 0 and gross > 0 and r.discount_amount / gross * 100 > threshold)
    return out


@router.get("/quotations")
def list_quotes(q: str | None = Query(None, max_length=100), status: str | None = None, customer_id: uuid.UUID | None = None,
                p: PageParams = Depends(page_params), actor: Actor = Depends(require("quotations.view")), db: Session = Depends(get_db)):
    quotation_service.expire_due(db)
    db.commit()
    stmt = select(Quotation).join(Customer, Customer.id == Quotation.customer_id)
    if q:
        stmt = stmt.where(or_(Quotation.reference.ilike(like(q)), Customer.display_name.ilike(like(q)),
                              Quotation.destination_city.ilike(like(q))))
    if status:
        stmt = stmt.where(Quotation.status.in_(status.split(",")))
    if customer_id:
        stmt = stmt.where(Quotation.customer_id == customer_id)
    stmt = apply_sort(stmt, Quotation, p.sort, {"created_at", "valid_until", "total", "status", "reference"}, Quotation.created_at.desc())
    return paginate(db, stmt, p, lambda x: quote_out(x, actor, db))


@router.post("/quotations", status_code=201)
def create(body: QuoteIn, actor: Actor = Depends(require("quotations.manage")), db: Session = Depends(get_db)):
    q = quotation_service.create(db, actor, body.model_dump())
    db.commit()
    return quote_out(q, actor, db)


@router.get("/quotations/{qid}")
def get_quote(qid: uuid.UUID, actor: Actor = Depends(require("quotations.view")), db: Session = Depends(get_db)):
    return quote_out(get_or_404(db, Quotation, qid, "Quotation"), actor, db)


@router.put("/quotations/{qid}")
def update(qid: uuid.UUID, body: QuoteUpdate, actor: Actor = Depends(require("quotations.manage")), db: Session = Depends(get_db)):
    q = quotation_service.get_for_update(db, qid)
    quotation_service.update_quote(db, actor, q, body.model_dump(exclude={"version"}), body.version)
    db.commit()
    return quote_out(q, actor, db)


@router.get("/quotations/{qid}/revisions")
def revisions(qid: uuid.UUID, actor: Actor = Depends(require("quotations.view")), db: Session = Depends(get_db)):
    rows = db.execute(select(QuotationRevision).where(QuotationRevision.quotation_id == qid).order_by(QuotationRevision.revision)).scalars()
    out = []
    for r in rows:
        snap = dict(r.snapshot)
        if not actor.has("quotations.view_margin"):
            snap.pop("internal_cost_estimate", None)
        out.append({"revision": r.revision, "created_at": r.created_at, "reason": r.reason, "snapshot": snap})
    return out


@router.post("/quotations/{qid}/submit")
def submit(qid: uuid.UUID, actor: Actor = Depends(require("quotations.manage")), db: Session = Depends(get_db)):
    q = quotation_service.get_for_update(db, qid)
    quotation_service.submit(db, actor, q)
    db.commit()
    return quote_out(q, actor, db)


@router.post("/quotations/{qid}/discount-decision")
def discount_decision(qid: uuid.UUID, body: DecisionIn, actor: Actor = Depends(require("quotations.approve_discount")),
                      db: Session = Depends(get_db)):
    q = quotation_service.get_for_update(db, qid)
    quotation_service.decide_discount(db, actor, q, body.approve, body.note)
    db.commit()
    return quote_out(q, actor, db)


@router.post("/quotations/{qid}/send")
def send(qid: uuid.UUID, actor: Actor = Depends(require("quotations.manage")), db: Session = Depends(get_db)):
    q = quotation_service.get_for_update(db, qid)
    quotation_service.mark_sent(db, actor, q)
    db.commit()
    return quote_out(q, actor, db)


@router.post("/quotations/{qid}/respond")
def respond(qid: uuid.UUID, body: RespondIn, actor: Actor = Depends(require("quotations.manage")), db: Session = Depends(get_db)):
    """Record the customer's acceptance/rejection received by phone/email."""
    q = quotation_service.get_for_update(db, qid)
    try:
        quotation_service.respond(db, actor, q, body.accept, body.responded_by, body.reason)
    finally:
        db.commit()
    return quote_out(q, actor, db)


@router.post("/quotations/{qid}/cancel")
def cancel(qid: uuid.UUID, body: ReasonIn, actor: Actor = Depends(require("quotations.manage")), db: Session = Depends(get_db)):
    q = quotation_service.get_for_update(db, qid)
    quotation_service.cancel(db, actor, q, body.reason)
    db.commit()
    return quote_out(q, actor, db)


@router.get("/quotations/{qid}/pdf")
def pdf(qid: uuid.UUID, actor: Actor = Depends(require("quotations.view")), db: Session = Depends(get_db)):
    q = get_or_404(db, Quotation, qid, "Quotation")
    return Response(_quote_pdf(db, q), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{q.reference}.pdf"'})


def company_info(db: Session) -> dict:
    return {"name": settings_service.get_setting(db, "company_display_name"),
            "address": settings_service.get_setting(db, "company_address"),
            "tax_id": settings_service.get_setting(db, "company_tax_id")}


def _quote_pdf(db: Session, q: Quotation) -> bytes:
    svc = db.get(Service, q.service_id)
    term = db.get(ShippingTerm, q.shipping_term_id) if q.shipping_term_id else None
    return pdf_service.quotation_pdf(q, db.get(Customer, q.customer_id), svc.name if svc else "", term, company_info(db))


# ---------------- Rate cards & surcharges ----------------

class RuleIn(BaseModel):
    origin_country: CountryCode
    destination_country: CountryCode
    weight_from_kg: Decimal = Field(ge=0, max_digits=10, decimal_places=3)
    weight_to_kg: Decimal = Field(gt=0, max_digits=10, decimal_places=3)
    rate_type: Literal["flat", "per_kg"]
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    cost_amount: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    transit_days_min: int | None = Field(default=None, ge=0, le=120)
    transit_days_max: int | None = Field(default=None, ge=0, le=120)

    @model_validator(mode="after")
    def _range(self):
        if self.weight_to_kg <= self.weight_from_kg:
            raise ValueError("weight_to_kg must be greater than weight_from_kg")
        return self


class RateCardIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    customer_id: uuid.UUID | None = None
    service_id: uuid.UUID
    currency: CurrencyCode
    valid_from: date
    valid_to: date | None = None
    min_chargeable_weight_kg: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=3)
    volumetric_divisor_override: int | None = Field(default=None, ge=1000, le=10000)
    is_active: bool = True
    notes: str | None = Field(default=None, max_length=2000)
    rules: list[RuleIn] = Field(default_factory=list, max_length=500)


class SurchargeIn(BaseModel):
    code: str = Field(min_length=1, max_length=30, pattern=r"^[A-Z0-9_]+$")
    name: str = Field(min_length=1, max_length=100)
    calc_type: Literal["percent_of_base", "fixed", "per_kg"]
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=4)
    currency: CurrencyCode | None = None
    service_id: uuid.UUID | None = None
    destination_country: CountryCode | None = None
    remote_postal_prefixes: list[str] | None = None
    automatic: bool = True
    taxable: bool = True
    is_active: bool = True
    valid_from: date | None = None
    valid_to: date | None = None


def _check_overlaps(rules: list[RuleIn]) -> None:
    by_lane: dict = {}
    for r in rules:
        by_lane.setdefault((r.origin_country, r.destination_country), []).append(r)
    for lane, rs in by_lane.items():
        rs.sort(key=lambda r: r.weight_from_kg)
        for a, b in zip(rs, rs[1:], strict=False):
            if b.weight_from_kg < a.weight_to_kg:
                raise ValidationFailed(f"Overlapping weight slabs for {lane[0]}->{lane[1]}: {a.weight_from_kg}-{a.weight_to_kg} "
                                       f"and {b.weight_from_kg}-{b.weight_to_kg}")


def card_out(c: RateCard, actor: Actor) -> dict:
    d = {k.key: getattr(c, k.key) for k in RateCard.__table__.columns}
    d["rules"] = []
    for r in c.rules:
        rd = {k.key: getattr(r, k.key) for k in RateCardRule.__table__.columns}
        if not actor.has("quotations.view_margin"):
            rd.pop("cost_amount", None)
        d["rules"].append(rd)
    return d


@router.get("/rate-cards")
def list_cards(customer_id: uuid.UUID | None = None, actor: Actor = Depends(require("ratecards.view")), db: Session = Depends(get_db)):
    stmt = select(RateCard).order_by(RateCard.name)
    if customer_id:
        stmt = stmt.where(RateCard.customer_id == customer_id)
    return [card_out(c, actor) for c in db.execute(stmt).scalars()]


@router.post("/rate-cards", status_code=201)
def create_card(body: RateCardIn, actor: Actor = Depends(require("ratecards.manage")), db: Session = Depends(get_db)):
    _check_overlaps(body.rules)
    c = RateCard(**body.model_dump(exclude={"rules"}), rules=[RateCardRule(**r.model_dump()) for r in body.rules])
    db.add(c)
    db.flush()
    audit.record(db, actor, "ratecard.created", "rate_card", c.id, f"Rate card {c.name}", after={"rules": len(body.rules)})
    db.commit()
    return card_out(c, actor)


@router.get("/rate-cards/{card_id}")
def get_card(card_id: uuid.UUID, actor: Actor = Depends(require("ratecards.view")), db: Session = Depends(get_db)):
    return card_out(get_or_404(db, RateCard, card_id, "Rate card"), actor)


@router.put("/rate-cards/{card_id}")
def replace_card(card_id: uuid.UUID, body: RateCardIn, actor: Actor = Depends(require("ratecards.manage")), db: Session = Depends(get_db)):
    c = get_or_404(db, RateCard, card_id, "Rate card")
    _check_overlaps(body.rules)
    before = card_out(c, actor)
    for k, v in body.model_dump(exclude={"rules"}).items():
        setattr(c, k, v)
    c.rules = [RateCardRule(**r.model_dump()) for r in body.rules]
    db.flush()
    audit.record(db, actor, "ratecard.updated", "rate_card", c.id, f"Rate card {c.name} updated",
                 before={"rules": before["rules"]}, after={"rules": [r.model_dump() for r in body.rules]})
    db.commit()
    return card_out(c, actor)


@router.get("/surcharges")
def list_surcharges(actor: Actor = Depends(require("ratecards.view")), db: Session = Depends(get_db)):
    return [{k.key: getattr(s, k.key) for k in Surcharge.__table__.columns} for s in db.execute(select(Surcharge).order_by(Surcharge.code)).scalars()]


@router.post("/surcharges", status_code=201)
def create_surcharge(body: SurchargeIn, actor: Actor = Depends(require("ratecards.manage")), db: Session = Depends(get_db)):
    s = Surcharge(**body.model_dump())
    db.add(s)
    db.flush()
    audit.record(db, actor, "surcharge.created", "surcharge", s.id, f"Surcharge {s.code}", after=audit.snapshot(s))
    db.commit()
    return {"id": s.id}


@router.put("/surcharges/{sid}")
def update_surcharge(sid: uuid.UUID, body: SurchargeIn, actor: Actor = Depends(require("ratecards.manage")), db: Session = Depends(get_db)):
    s = get_or_404(db, Surcharge, sid, "Surcharge")
    before = audit.snapshot(s)
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    db.flush()
    b, a = audit.diff(before, audit.snapshot(s))
    audit.record(db, actor, "surcharge.updated", "surcharge", s.id, f"Surcharge {s.code} updated", before=b, after=a)
    db.commit()
    return {"id": s.id}
