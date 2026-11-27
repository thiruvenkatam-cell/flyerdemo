"""Enquiry / lead pipeline."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import require
from app.api.v1._util import PageParams, apply_sort, get_or_404, like, page_params, paginate
from app.api.v1.customers import CustomerBase, create_customer, find_duplicates
from app.core.db import get_db
from app.core.errors import Conflict, ValidationFailed
from app.models import Activity, Customer, Lead, User
from app.schemas.common import CountryCode, Phone
from app.services import audit
from app.services.audit import Actor
from app.services.references import next_reference

router = APIRouter(prefix="/leads", tags=["leads"])

LEAD_STATUSES = ("new", "contacted", "qualification", "quotation_in_progress", "quotation_sent", "follow_up_required",
                 "converted", "lost", "cancelled")
LeadStatus = Literal["new", "contacted", "qualification", "quotation_in_progress", "quotation_sent", "follow_up_required",
                     "converted", "lost", "cancelled"]


class LeadIn(BaseModel):
    customer_id: uuid.UUID | None = None
    contact_name: str = Field(min_length=1, max_length=150)
    company_name: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    phone: Phone = None
    origin_country: CountryCode | None = None
    origin_city: str | None = Field(default=None, max_length=100)
    destination_country: CountryCode | None = None
    destination_city: str | None = Field(default=None, max_length=100)
    parcel_type: str | None = Field(default=None, max_length=50)
    approx_weight_kg: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=3)
    dimensions_note: str | None = Field(default=None, max_length=200)
    requested_service_id: uuid.UUID | None = None
    preferred_pickup_date: date | None = None
    shipment_frequency: str | None = Field(default=None, max_length=50)
    source: str | None = Field(default=None, max_length=50)
    assigned_to_id: uuid.UUID | None = None
    follow_up_date: date | None = None
    notes: str | None = Field(default=None, max_length=5000)


class LeadUpdate(BaseModel):
    version: int
    contact_name: str | None = Field(default=None, min_length=1, max_length=150)
    company_name: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    phone: Phone = None
    origin_country: CountryCode | None = None
    origin_city: str | None = Field(default=None, max_length=100)
    destination_country: CountryCode | None = None
    destination_city: str | None = Field(default=None, max_length=100)
    parcel_type: str | None = Field(default=None, max_length=50)
    approx_weight_kg: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=3)
    dimensions_note: str | None = Field(default=None, max_length=200)
    requested_service_id: uuid.UUID | None = None
    preferred_pickup_date: date | None = None
    shipment_frequency: str | None = Field(default=None, max_length=50)
    source: str | None = Field(default=None, max_length=50)
    assigned_to_id: uuid.UUID | None = None
    follow_up_date: date | None = None
    status: LeadStatus | None = None
    lost_reason: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=5000)


class ConvertIn(BaseModel):
    existing_customer_id: uuid.UUID | None = None
    customer_type: Literal["individual", "company"] = "individual"
    allow_duplicate: bool = False


class LeadActivityIn(BaseModel):
    kind: Literal["note", "call", "email", "meeting"]
    body: str = Field(min_length=1, max_length=5000)


def lead_out(l: Lead, names: dict | None = None) -> dict:
    d = {c.key: getattr(l, c.key) for c in Lead.__table__.columns}
    if names is not None:
        d["assigned_to_name"] = names.get(l.assigned_to_id)
    return d


def create_lead(db: Session, actor: Actor, body: LeadIn) -> Lead:
    lead = Lead(reference=next_reference(db, "lead"), status="new", **body.model_dump())
    if lead.email:
        lead.email = lead.email.lower()
    db.add(lead)
    db.flush()
    audit.record(db, actor, "lead.created", "lead", lead.id, f"Enquiry {lead.reference} from {lead.contact_name}")
    return lead


@router.get("")
def list_leads(q: str | None = Query(None, max_length=100), status: str | None = None, assigned_to_id: uuid.UUID | None = None,
               follow_up_due: bool = False, p: PageParams = Depends(page_params), actor: Actor = Depends(require("leads.view")),
               db: Session = Depends(get_db)):
    stmt = select(Lead).where(Lead.archived_at.is_(None))
    if q:
        stmt = stmt.where(or_(Lead.reference.ilike(like(q)), Lead.contact_name.ilike(like(q)), Lead.company_name.ilike(like(q)),
                              Lead.email.ilike(like(q)), Lead.phone.ilike(like(q)), Lead.destination_city.ilike(like(q))))
    if status:
        stmt = stmt.where(Lead.status.in_(status.split(",")))
    if assigned_to_id:
        stmt = stmt.where(Lead.assigned_to_id == assigned_to_id)
    if follow_up_due:
        stmt = stmt.where(Lead.follow_up_date <= date.today(), Lead.status.notin_(["converted", "lost", "cancelled"]))
    stmt = apply_sort(stmt, Lead, p.sort, {"created_at", "follow_up_date", "status", "reference"}, Lead.created_at.desc())
    names = dict(db.execute(select(User.id, User.full_name)).all())
    return paginate(db, stmt, p, lambda l: lead_out(l, names))


@router.get("/pipeline")
def pipeline(actor: Actor = Depends(require("leads.view")), db: Session = Depends(get_db)):
    rows = dict(db.execute(select(Lead.status, func.count()).where(Lead.archived_at.is_(None)).group_by(Lead.status)).all())
    lost = db.execute(select(Lead.lost_reason, func.count()).where(Lead.status == "lost").group_by(Lead.lost_reason)).all()
    return {"by_status": [{"status": s, "count": rows.get(s, 0)} for s in LEAD_STATUSES],
            "lost_reasons": [{"reason": r or "Unspecified", "count": c} for r, c in lost]}


@router.post("", status_code=201)
def create(body: LeadIn, actor: Actor = Depends(require("leads.manage")), db: Session = Depends(get_db)):
    lead = create_lead(db, actor, body)
    db.commit()
    return lead_out(lead)


@router.get("/{lead_id}")
def get_lead(lead_id: uuid.UUID, actor: Actor = Depends(require("leads.view")), db: Session = Depends(get_db)):
    lead = get_or_404(db, Lead, lead_id, "Enquiry")
    out = lead_out(lead, dict(db.execute(select(User.id, User.full_name)).all()))
    out["possible_duplicates"] = [] if lead.customer_id else [
        {"id": c.id, "code": c.code, "display_name": c.display_name, "email": c.email}
        for c in find_duplicates(db, lead.email, lead.phone, lead.company_name or lead.contact_name)]
    rows = db.execute(select(Activity, User.full_name).outerjoin(User, User.id == Activity.actor_id)
                      .where(Activity.entity_type == "lead", Activity.entity_id == lead.id).order_by(Activity.occurred_at.desc())).all()
    out["activities"] = [{"id": a.id, "kind": a.kind, "body": a.body, "occurred_at": a.occurred_at, "actor_name": n} for a, n in rows]
    return out


@router.patch("/{lead_id}")
def update_lead(lead_id: uuid.UUID, body: LeadUpdate, actor: Actor = Depends(require("leads.manage")), db: Session = Depends(get_db)):
    lead = get_or_404(db, Lead, lead_id, "Enquiry")
    if lead.version != body.version:
        raise Conflict("This enquiry was changed by someone else. Reload and try again.", code="stale_record")
    data = body.model_dump(exclude_unset=True, exclude={"version"})
    if data.get("status") == "lost" and not (data.get("lost_reason") or lead.lost_reason):
        raise ValidationFailed("A lost reason is required", [{"field": "lost_reason", "message": "Required when marking lost"}])
    if data.get("status") == "converted" and not lead.customer_id:
        raise ValidationFailed("Use the convert action to convert an enquiry")
    before = audit.snapshot(lead)
    old_status = lead.status
    for k, v in data.items():
        setattr(lead, k, v)
    if "status" in data and data["status"] != old_status:
        db.add(Activity(entity_type="lead", entity_id=lead.id, kind="status_change", body=f"Status {old_status} → {lead.status}",
                        occurred_at=datetime.now(timezone.utc), actor_id=actor.id))
    db.flush()
    b, a = audit.diff(before, audit.snapshot(lead))
    audit.record(db, actor, "lead.updated", "lead", lead.id, f"Updated {lead.reference}", before=b, after=a)
    db.commit()
    return lead_out(lead)


@router.post("/{lead_id}/activities", status_code=201)
def add_activity(lead_id: uuid.UUID, body: LeadActivityIn, actor: Actor = Depends(require("leads.manage")), db: Session = Depends(get_db)):
    get_or_404(db, Lead, lead_id, "Enquiry")
    a = Activity(entity_type="lead", entity_id=lead_id, kind=body.kind, body=body.body, occurred_at=datetime.now(timezone.utc),
                 actor_id=actor.id)
    db.add(a)
    db.commit()
    return {"id": a.id}


@router.post("/{lead_id}/convert")
def convert(lead_id: uuid.UUID, body: ConvertIn, actor: Actor = Depends(require("leads.manage", "customers.manage")),
            db: Session = Depends(get_db)):
    """Link the enquiry to an existing customer or create one (with duplicate protection)."""
    lead = db.execute(select(Lead).where(Lead.id == lead_id).with_for_update()).scalar_one_or_none()
    if lead is None:
        from app.core.errors import NotFound

        raise NotFound("Enquiry")
    if lead.customer_id and lead.status == "converted":
        return {"customer_id": lead.customer_id, "created": False}
    created = False
    if body.existing_customer_id:
        cust = get_or_404(db, Customer, body.existing_customer_id, "Customer")
    elif lead.customer_id:
        cust = db.get(Customer, lead.customer_id)
    else:
        cust = create_customer(db, actor, CustomerBase(
            customer_type="company" if body.customer_type == "company" or lead.company_name else "individual",
            display_name=lead.company_name or lead.contact_name, primary_contact_name=lead.contact_name,
            email=lead.email, phone=lead.phone, country_code=lead.origin_country, status="active"),
            allow_duplicate=body.allow_duplicate)
        created = True
    lead.customer_id = cust.id
    lead.status = "quotation_in_progress" if lead.status in ("new", "contacted", "qualification") else lead.status
    lead.converted_at = datetime.now(timezone.utc)
    db.add(Activity(entity_type="lead", entity_id=lead.id, kind="status_change", body=f"Linked to customer {cust.code}",
                    occurred_at=datetime.now(timezone.utc), actor_id=actor.id))
    audit.record(db, actor, "lead.converted", "lead", lead.id, f"{lead.reference} linked to {cust.code}")
    db.commit()
    return {"customer_id": cust.id, "created": created}


@router.post("/{lead_id}/archive")
def archive(lead_id: uuid.UUID, actor: Actor = Depends(require("leads.manage")), db: Session = Depends(get_db)):
    lead = get_or_404(db, Lead, lead_id, "Enquiry")
    lead.archived_at = datetime.now(timezone.utc)
    audit.record(db, actor, "lead.archived", "lead", lead.id, f"Archived {lead.reference}")
    db.commit()
    return {"message": "Archived"}
