"""Support tickets and claims workflows."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, Forbidden, ValidationFailed
from app.models import (ApprovalRequest, Claim, ClaimDecision, ClaimPolicy, Customer, Shipment, ShipmentCost, SupportTicket,
                        TicketMessage)
from app.services import audit, notification_service, settings_service
from app.services.audit import Actor
from app.services.references import next_reference

TICKET_CATEGORIES = ("tracking_enquiry", "delay", "customs_issue", "missing_shipment", "damaged_shipment", "failed_delivery",
                     "invoice_payment", "booking_correction", "other")
CLAIM_OPEN = ("submitted", "under_investigation", "awaiting_info", "pending_approval", "approved", "partially_approved")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_ticket(db: Session, actor: Actor, *, customer_id: uuid.UUID, shipment_id: uuid.UUID | None, category: str, priority: str,
                  subject: str, description: str, source: str) -> SupportTicket:
    if shipment_id:
        s = db.get(Shipment, shipment_id)
        if s is None or s.customer_id != customer_id:
            raise ValidationFailed("Shipment does not belong to this customer")
    hours = int(settings_service.get_setting(db, "ticket_default_due_hours"))
    t = SupportTicket(reference=next_reference(db, "ticket"), customer_id=customer_id, shipment_id=shipment_id, category=category,
                      priority=priority, subject=subject, description=description, source=source, status="open",
                      due_at=_now() + timedelta(hours=hours // (2 if priority in ("high", "urgent") else 1)),
                      created_by_user_id=actor.user_id, created_by_portal_user_id=actor.portal_user_id,
                      escalated=priority == "urgent")
    db.add(t)
    db.flush()
    audit.record(db, actor, "ticket.created", "ticket", t.id, f"{t.reference} {category}: {subject[:80]}")
    return t


def add_message(db: Session, actor: Actor, t: SupportTicket, body: str, internal: bool, channel: str = "portal") -> TicketMessage:
    if actor.type == "portal" and internal:
        raise Forbidden()
    if t.status == "closed":
        raise Conflict("Ticket is closed")
    m = TicketMessage(ticket_id=t.id, body=body, is_internal=internal, author_user_id=actor.user_id,
                      author_portal_user_id=actor.portal_user_id, channel=channel if actor.type == "staff" else "portal", created_at=_now())
    db.add(m)
    if actor.type == "portal" and t.status in ("awaiting_customer", "resolved"):
        t.status = "open"
    if actor.type == "staff" and not internal:
        if t.status == "open":
            t.status = "in_progress"
        notification_service.enqueue_event(db, "ticket_response", db.get(Customer, t.customer_id),
                                           {"ticket_ref": t.reference, "subject": t.subject}, "ticket", t.id,
                                           _now().strftime("%Y%m%d%H%M%S"), actor)
    db.flush()
    audit.record(db, actor, "ticket.message", "ticket", t.id, f"{'Internal note' if internal else 'Reply'} on {t.reference}")
    return m


def _policy(db: Session, policy_id: uuid.UUID | None) -> ClaimPolicy | None:
    if policy_id:
        return db.get(ClaimPolicy, policy_id)
    return db.execute(select(ClaimPolicy).where(ClaimPolicy.is_default.is_(True), ClaimPolicy.is_active.is_(True))).scalars().first()


def create_claim(db: Session, actor: Actor, *, shipment_id: uuid.UUID, customer_id: uuid.UUID, category: str, description: str,
                 claimed_amount: Decimal, currency: str, requested_remedy: str, policy_id: uuid.UUID | None = None) -> Claim:
    s = db.get(Shipment, shipment_id)
    if s is None or s.customer_id != customer_id:
        raise ValidationFailed("Shipment does not belong to this customer")
    existing = db.execute(select(Claim).where(Claim.shipment_id == shipment_id, Claim.category == category,
                                              Claim.status.in_(CLAIM_OPEN))).scalars().first()
    if existing:
        raise Conflict(f"An open {category} claim ({existing.reference}) already exists for this shipment")
    pol = _policy(db, policy_id)
    cap, within, snap = None, None, None
    if pol:
        snap = {k: (str(v) if isinstance(v, Decimal) else v) for k, v in audit.snapshot(pol).items()
                if k in ("code", "name", "currency", "max_liability_per_kg", "max_liability_per_shipment",
                         "damage_filing_deadline_days", "loss_filing_deadline_days", "approval_threshold", "terms")}
        caps = []
        if pol.currency == currency:
            if pol.max_liability_per_kg is not None:
                caps.append(pol.max_liability_per_kg * (s.chargeable_weight_kg or s.actual_weight_kg))
            if pol.max_liability_per_shipment is not None:
                caps.append(pol.max_liability_per_shipment)
        if s.declared_currency == currency:
            caps.append(s.declared_value)
        cap = min(caps).quantize(Decimal("0.01")) if caps else None
        ref_time = s.actual_delivery_at or s.created_at
        days = pol.loss_filing_deadline_days if category in ("loss", "shortage") else pol.damage_filing_deadline_days
        if days is not None:
            within = _now() <= ref_time + timedelta(days=days)
    c = Claim(reference=next_reference(db, "claim"), shipment_id=shipment_id, customer_id=customer_id, category=category,
              description=description, declared_value=s.declared_value if s.declared_currency == currency else None,
              claimed_amount=claimed_amount, currency=currency, requested_remedy=requested_remedy,
              policy_id=pol.id if pol else None, policy_snapshot=snap, liability_cap=cap, filed_within_deadline=within,
              status="submitted", submitted_by_portal_user_id=actor.portal_user_id, submitted_by_user_id=actor.user_id)
    db.add(c)
    db.flush()
    audit.record(db, actor, "claim.submitted", "claim", c.id, f"{c.reference} {category} {claimed_amount} {currency}")
    return c


def propose(db: Session, actor: Actor, c: Claim, amount: Decimal, rationale: str) -> Claim:
    if c.status not in ("submitted", "under_investigation", "awaiting_info"):
        raise Conflict(f"Cannot propose a decision on a {c.status} claim")
    if amount < 0 or amount > c.claimed_amount:
        raise ValidationFailed("Proposed amount must be between 0 and the claimed amount")
    c.proposed_amount, c.proposed_by_id, c.status = amount, actor.user_id, "pending_approval"
    db.add(ClaimDecision(claim_id=c.id, action="proposed", amount=amount, rationale=rationale, actor_id=actor.user_id, at=_now()))
    db.add(ApprovalRequest(kind="claim_compensation", entity_type="claim", entity_id=c.id, amount=amount, currency=c.currency,
                           reason=rationale, requested_by_id=actor.user_id))
    audit.record(db, actor, "claim.proposed", "claim", c.id, f"{c.reference}: proposed {amount} {c.currency}")
    return c


def decide(db: Session, actor: Actor, c: Claim, decision: str, amount: Decimal | None, reason: str, exceed_cap: bool) -> Claim:
    """Compensation is never auto-approved: requires claims.approve and (by default) a different person than the proposer."""
    if not actor.has("claims.approve"):
        raise Forbidden()
    if c.status != "pending_approval":
        raise Conflict("Claim must have a proposed decision awaiting approval")
    if c.proposed_by_id == actor.user_id:
        raise Forbidden("The person who proposed the settlement cannot approve it")
    if decision == "rejected":
        amount = Decimal("0")
    if decision in ("approved", "partially_approved"):
        if amount is None or amount <= 0:
            raise ValidationFailed("An approved amount is required")
        if amount > c.claimed_amount:
            raise ValidationFailed("Approved amount cannot exceed the claimed amount")
        if c.liability_cap is not None and amount > c.liability_cap and not exceed_cap:
            raise ValidationFailed(f"Amount exceeds the policy liability cap ({c.liability_cap} {c.currency}). "
                                   "Confirm an explicit exception to proceed.")
        if decision == "approved" and amount < c.claimed_amount:
            decision = "partially_approved"
    c.decision, c.approved_amount, c.decision_reason = decision, amount, reason
    c.decided_by_id, c.decided_at, c.status = actor.user_id, _now(), decision
    db.add(ClaimDecision(claim_id=c.id, action=decision, amount=amount, rationale=reason, actor_id=actor.user_id, at=_now()))
    for req in db.execute(select(ApprovalRequest).where(ApprovalRequest.entity_id == c.id, ApprovalRequest.status == "pending")).scalars():
        req.status, req.decided_by_id, req.decided_at, req.decision_note = ("rejected" if decision == "rejected" else "approved"), actor.user_id, _now(), reason
    notification_service.enqueue_event(db, "claim_updated", db.get(Customer, c.customer_id),
                                       {"claim_ref": c.reference, "status": decision.replace("_", " ")}, "claim", c.id, decision, actor)
    audit.record(db, actor, f"claim.{decision}", "claim", c.id, f"{c.reference}: {decision} {amount} {c.currency}"
                 + (" (cap exception)" if exceed_cap else ""))
    return c


def mark_paid(db: Session, actor: Actor, c: Claim, reference: str) -> Claim:
    if c.status not in ("approved", "partially_approved"):
        raise Conflict("Only approved claims can be marked paid")
    c.status, c.paid_at = "paid", _now()
    db.add(ShipmentCost(shipment_id=c.shipment_id, cost_type="claim_compensation", amount=c.approved_amount, currency=c.currency,
                        vendor_reference=reference, incurred_on=_now().date(), notes=f"Claim {c.reference}", recorded_by_id=actor.user_id))
    db.add(ClaimDecision(claim_id=c.id, action="paid", amount=c.approved_amount, rationale=reference, actor_id=actor.user_id, at=_now()))
    notification_service.enqueue_event(db, "claim_updated", db.get(Customer, c.customer_id),
                                       {"claim_ref": c.reference, "status": "paid"}, "claim", c.id, "paid", actor)
    audit.record(db, actor, "claim.paid", "claim", c.id, f"{c.reference} paid {c.approved_amount} {c.currency} ref {reference}")
    return c
