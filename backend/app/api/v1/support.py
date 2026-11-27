"""Support tickets and claims (staff)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import require
from app.api.v1._util import PageParams, apply_sort, get_or_404, like, page_params, paginate
from app.core.db import get_db
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.models import Claim, ClaimDecision, Customer, PortalUser, Shipment, SupportTicket, TicketMessage, User
from app.schemas.common import CurrencyCode
from app.services import audit, support_service
from app.services.audit import Actor

router = APIRouter(tags=["support"])

TicketCategory = Literal["tracking_enquiry", "delay", "customs_issue", "missing_shipment", "damaged_shipment", "failed_delivery",
                         "invoice_payment", "booking_correction", "other"]


class TicketIn(BaseModel):
    customer_id: uuid.UUID
    shipment_id: uuid.UUID | None = None
    category: TicketCategory
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=5000)
    source: Literal["staff", "email", "phone"] = "phone"
    assigned_to_id: uuid.UUID | None = None


class TicketPatch(BaseModel):
    version: int
    status: Literal["open", "in_progress", "awaiting_customer", "resolved", "closed"] | None = None
    priority: Literal["low", "normal", "high", "urgent"] | None = None
    assigned_to_id: uuid.UUID | None = None
    category: TicketCategory | None = None
    resolution: str | None = Field(default=None, max_length=5000)
    escalated: bool | None = None


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    is_internal: bool = False
    channel: Literal["portal", "email", "phone", "note"] = "portal"


class ClaimIn(BaseModel):
    shipment_id: uuid.UUID
    category: Literal["loss", "damage", "shortage", "delay", "other"]
    description: str = Field(min_length=3, max_length=5000)
    claimed_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency: CurrencyCode
    requested_remedy: Literal["refund", "compensation", "replacement", "other"]
    policy_id: uuid.UUID | None = None


class ClaimPatch(BaseModel):
    version: int
    status: Literal["under_investigation", "awaiting_info", "closed", "withdrawn"] | None = None
    assigned_to_id: uuid.UUID | None = None
    investigation_notes: str | None = Field(default=None, max_length=10000)


class ProposeIn(BaseModel):
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    rationale: str = Field(min_length=3, max_length=5000)


class DecideIn(BaseModel):
    decision: Literal["approved", "partially_approved", "rejected"]
    amount: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    reason: str = Field(min_length=3, max_length=5000)
    exceed_policy_cap: bool = False


class PaidIn(BaseModel):
    payment_reference: str = Field(min_length=1, max_length=100)


def _names(db: Session) -> dict:
    return dict(db.execute(select(User.id, User.full_name)).all())


def ticket_out(t: SupportTicket, names: dict, cust: dict) -> dict:
    d = {c.key: getattr(t, c.key) for c in SupportTicket.__table__.columns}
    d["assigned_to_name"] = names.get(t.assigned_to_id)
    d["customer_name"] = cust.get(t.customer_id)
    d["overdue"] = bool(t.due_at and t.due_at < datetime.now(timezone.utc) and t.status not in ("resolved", "closed"))
    return d


@router.get("/tickets")
def list_tickets(q: str | None = Query(None, max_length=100), status: str | None = None, assigned_to_id: uuid.UUID | None = None,
                 customer_id: uuid.UUID | None = None, category: str | None = None, p: PageParams = Depends(page_params),
                 actor: Actor = Depends(require("tickets.view")), db: Session = Depends(get_db)):
    stmt = select(SupportTicket).join(Customer, Customer.id == SupportTicket.customer_id)
    if q:
        stmt = stmt.where(or_(SupportTicket.reference.ilike(like(q)), SupportTicket.subject.ilike(like(q)), Customer.display_name.ilike(like(q))))
    if status:
        stmt = stmt.where(SupportTicket.status.in_(status.split(",")))
    if assigned_to_id:
        stmt = stmt.where(SupportTicket.assigned_to_id == assigned_to_id)
    if customer_id:
        stmt = stmt.where(SupportTicket.customer_id == customer_id)
    if category:
        stmt = stmt.where(SupportTicket.category == category)
    stmt = apply_sort(stmt, SupportTicket, p.sort, {"created_at", "due_at", "priority", "status"}, SupportTicket.created_at.desc())
    names, cust = _names(db), dict(db.execute(select(Customer.id, Customer.display_name)).all())
    return paginate(db, stmt, p, lambda t: ticket_out(t, names, cust))


@router.post("/tickets", status_code=201)
def create_ticket(body: TicketIn, actor: Actor = Depends(require("tickets.manage")), db: Session = Depends(get_db)):
    get_or_404(db, Customer, body.customer_id, "Customer")
    t = support_service.create_ticket(db, actor, customer_id=body.customer_id, shipment_id=body.shipment_id, category=body.category,
                                      priority=body.priority, subject=body.subject, description=body.description, source=body.source)
    t.assigned_to_id = body.assigned_to_id
    db.commit()
    return {"id": t.id, "reference": t.reference}


@router.get("/tickets/{tid}")
def get_ticket(tid: uuid.UUID, actor: Actor = Depends(require("tickets.view")), db: Session = Depends(get_db)):
    t = get_or_404(db, SupportTicket, tid, "Ticket")
    names = _names(db)
    out = ticket_out(t, names, {t.customer_id: db.get(Customer, t.customer_id).display_name})
    portal_names = dict(db.execute(select(PortalUser.id, PortalUser.full_name)).all())
    out["messages"] = [{"id": m.id, "body": m.body, "is_internal": m.is_internal, "channel": m.channel, "created_at": m.created_at,
                        "author": names.get(m.author_user_id) or portal_names.get(m.author_portal_user_id) or "Customer",
                        "from_customer": m.author_portal_user_id is not None}
                       for m in db.execute(select(TicketMessage).where(TicketMessage.ticket_id == t.id).order_by(TicketMessage.created_at)).scalars()]
    if t.shipment_id:
        s = db.get(Shipment, t.shipment_id)
        out["shipment_reference"] = s.reference if s else None
    return out


@router.patch("/tickets/{tid}")
def update_ticket(tid: uuid.UUID, body: TicketPatch, actor: Actor = Depends(require("tickets.manage")), db: Session = Depends(get_db)):
    t = get_or_404(db, SupportTicket, tid, "Ticket")
    if t.version != body.version:
        raise Conflict("Ticket changed by someone else. Reload and try again.", code="stale_record")
    before = audit.snapshot(t)
    data = body.model_dump(exclude_unset=True, exclude={"version"})
    if data.get("status") in ("resolved", "closed") and not (data.get("resolution") or t.resolution):
        raise ValidationFailed("A resolution summary is required")
    for k, v in data.items():
        setattr(t, k, v)
    now = datetime.now(timezone.utc)
    if data.get("status") == "resolved":
        t.resolved_at = now
    if data.get("status") == "closed":
        t.closed_at = now
    db.flush()
    b, a = audit.diff(before, audit.snapshot(t))
    audit.record(db, actor, "ticket.updated", "ticket", t.id, f"{t.reference} updated", before=b, after=a)
    db.commit()
    return {"id": t.id, "status": t.status, "version": t.version}


@router.post("/tickets/{tid}/messages", status_code=201)
def post_message(tid: uuid.UUID, body: MessageIn, actor: Actor = Depends(require("tickets.manage")), db: Session = Depends(get_db)):
    t = get_or_404(db, SupportTicket, tid, "Ticket")
    m = support_service.add_message(db, actor, t, body.body, body.is_internal, body.channel)
    db.commit()
    return {"id": m.id}


# ---------------- Claims ----------------

def claim_out(c: Claim, names: dict, cust: dict, internal: bool = True) -> dict:
    d = {k.key: getattr(c, k.key) for k in Claim.__table__.columns}
    d["assigned_to_name"] = names.get(c.assigned_to_id)
    d["customer_name"] = cust.get(c.customer_id)
    return d


@router.get("/claims")
def list_claims(status: str | None = None, q: str | None = Query(None, max_length=100), p: PageParams = Depends(page_params),
                actor: Actor = Depends(require("claims.view")), db: Session = Depends(get_db)):
    stmt = select(Claim).join(Customer, Customer.id == Claim.customer_id)
    if status:
        stmt = stmt.where(Claim.status.in_(status.split(",")))
    if q:
        stmt = stmt.where(or_(Claim.reference.ilike(like(q)), Customer.display_name.ilike(like(q))))
    stmt = apply_sort(stmt, Claim, p.sort, {"created_at", "claimed_amount", "status"}, Claim.created_at.desc())
    names, cust = _names(db), dict(db.execute(select(Customer.id, Customer.display_name)).all())
    return paginate(db, stmt, p, lambda c: claim_out(c, names, cust))


@router.post("/claims", status_code=201)
def create_claim(body: ClaimIn, actor: Actor = Depends(require("claims.manage")), db: Session = Depends(get_db)):
    s = get_or_404(db, Shipment, body.shipment_id, "Shipment")
    c = support_service.create_claim(db, actor, shipment_id=s.id, customer_id=s.customer_id, category=body.category,
                                     description=body.description, claimed_amount=body.claimed_amount, currency=body.currency,
                                     requested_remedy=body.requested_remedy, policy_id=body.policy_id)
    db.commit()
    return {"id": c.id, "reference": c.reference}


@router.get("/claims/{cid}")
def get_claim(cid: uuid.UUID, actor: Actor = Depends(require("claims.view")), db: Session = Depends(get_db)):
    c = get_or_404(db, Claim, cid, "Claim")
    names = _names(db)
    out = claim_out(c, names, {c.customer_id: db.get(Customer, c.customer_id).display_name})
    s = db.get(Shipment, c.shipment_id)
    out["shipment"] = {"id": s.id, "reference": s.reference, "status": s.current_status}
    out["history"] = [{"action": d.action, "amount": d.amount, "rationale": d.rationale, "actor_name": names.get(d.actor_id), "at": d.at}
                      for d in db.execute(select(ClaimDecision).where(ClaimDecision.claim_id == c.id).order_by(ClaimDecision.at)).scalars()]
    return out


def _locked_claim(db: Session, cid: uuid.UUID) -> Claim:
    c = db.execute(select(Claim).where(Claim.id == cid).with_for_update()).scalar_one_or_none()
    if c is None:
        raise NotFound("Claim")
    return c


@router.patch("/claims/{cid}")
def update_claim(cid: uuid.UUID, body: ClaimPatch, actor: Actor = Depends(require("claims.manage")), db: Session = Depends(get_db)):
    c = _locked_claim(db, cid)
    if c.version != body.version:
        raise Conflict("Claim changed by someone else. Reload and try again.", code="stale_record")
    data = body.model_dump(exclude_unset=True, exclude={"version"})
    if data.get("status") == "closed" and c.status not in ("paid", "rejected", "withdrawn", "approved", "partially_approved"):
        raise Conflict("Only decided claims can be closed")
    if data.get("status") in ("under_investigation", "awaiting_info") and c.status not in ("submitted", "under_investigation", "awaiting_info"):
        raise Conflict(f"Cannot move a {c.status} claim back to investigation")
    before = audit.snapshot(c)
    for k, v in data.items():
        setattr(c, k, v)
    if data.get("status") == "closed":
        c.closed_at = datetime.now(timezone.utc)
    db.flush()
    b, a = audit.diff(before, audit.snapshot(c))
    audit.record(db, actor, "claim.updated", "claim", c.id, f"{c.reference} updated", before=b, after=a)
    db.commit()
    return {"id": c.id, "status": c.status, "version": c.version}


@router.post("/claims/{cid}/propose")
def propose(cid: uuid.UUID, body: ProposeIn, actor: Actor = Depends(require("claims.manage")), db: Session = Depends(get_db)):
    c = _locked_claim(db, cid)
    support_service.propose(db, actor, c, body.amount, body.rationale)
    db.commit()
    return {"id": c.id, "status": c.status}


@router.post("/claims/{cid}/decide")
def decide(cid: uuid.UUID, body: DecideIn, actor: Actor = Depends(require("claims.approve")), db: Session = Depends(get_db)):
    c = _locked_claim(db, cid)
    support_service.decide(db, actor, c, body.decision, body.amount, body.reason, body.exceed_policy_cap)
    db.commit()
    return {"id": c.id, "status": c.status, "approved_amount": c.approved_amount}


@router.post("/claims/{cid}/mark-paid")
def mark_paid(cid: uuid.UUID, body: PaidIn, actor: Actor = Depends(require("claims.approve", "costs.manage", any_of=True)),
              db: Session = Depends(get_db)):
    c = _locked_claim(db, cid)
    support_service.mark_paid(db, actor, c, body.payment_reference)
    db.commit()
    return {"id": c.id, "status": c.status}
