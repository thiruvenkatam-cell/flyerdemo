"""Optional operations assistant.

Works without any LLM: questions are matched to a fixed set of *read-only*
structured tools, each of which checks the caller's permissions before touching
data. No unrestricted database access, no writes. If AI_ASSISTANT_ENABLED is
false the endpoint reports that the module is disabled.

An external LLM provider can be configured later to improve intent matching
and phrasing, but customer data is never sent externally unless
AI_ALLOW_CUSTOMER_DATA_EXTERNAL is explicitly true after a privacy review.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Claim, Customer, CustomsRecord, DocumentRequest, Shipment, ShipmentException, ShipmentStatusDef
from app.services import audit, reports_service
from app.services.audit import Actor


def _terminal(db: Session) -> list[str]:
    return [s.code for s in db.execute(select(ShipmentStatusDef).where(ShipmentStatusDef.is_terminal.is_(True))).scalars()]


def tool_delayed(db: Session, actor: Actor, city: str | None) -> dict:
    if not actor.has("shipments.view"):
        return {"error": "You do not have permission to view shipments."}
    stmt = select(Shipment).where(Shipment.current_status.notin_(_terminal(db)), Shipment.estimated_delivery_to < date.today())
    if city:
        stmt = stmt.where(func.lower(Shipment.destination_city) == city.lower())
    rows = db.execute(stmt.order_by(Shipment.estimated_delivery_to).limit(50)).scalars().all()
    return {"title": f"Delayed shipments{' to ' + city.title() if city else ''}",
            "columns": ["reference", "destination", "status", "eta_to"],
            "rows": [[s.reference, f"{s.destination_city}, {s.destination_country}", s.current_status, str(s.estimated_delivery_to)] for s in rows],
            "links": [{"type": "shipment", "id": str(s.id)} for s in rows]}


def tool_stale(db: Session, actor: Actor) -> dict:
    if not actor.has("exceptions.view"):
        return {"error": "You do not have permission to view exceptions."}
    rows = db.execute(select(ShipmentException, Shipment.reference).join(Shipment, Shipment.id == ShipmentException.shipment_id)
                      .where(ShipmentException.kind == "stale_tracking", ShipmentException.status.in_(["open", "in_progress"]))).all()
    return {"title": "Shipments with no recent tracking update", "columns": ["reference", "detected", "detail"],
            "rows": [[ref, e.detected_at.isoformat(timespec="minutes"), e.detail] for e, ref in rows]}


def tool_overdue(db: Session, actor: Actor) -> dict:
    if not actor.has("invoices.view"):
        return {"error": "You do not have permission to view invoices."}
    header, rows = reports_service.run_report(db, "receivables", date.today() - timedelta(days=3650), date.today())
    rows = [r for r in rows if r[6] and r[6] > 0]
    return {"title": "Customers with overdue invoices", "columns": header, "rows": rows}


def tool_missing_docs(db: Session, actor: Actor) -> dict:
    if not actor.has("customs.view"):
        return {"error": "You do not have permission to view customs records."}
    rows = db.execute(select(Shipment.reference, DocumentRequest.document_type_code, DocumentRequest.due_date)
                      .join(Shipment, Shipment.id == DocumentRequest.shipment_id).where(DocumentRequest.status == "open")).all()
    pending = db.execute(select(Shipment.reference, CustomsRecord.status).join(Shipment, Shipment.id == CustomsRecord.shipment_id)
                         .where(CustomsRecord.status.in_(["documents_pending", "info_requested"]))).all()
    return {"title": "Missing customs documents", "columns": ["reference", "document / status", "due"],
            "rows": [[r, d, str(due) if due else ""] for r, d, due in rows] + [[r, f"customs: {s}", ""] for r, s in pending]}


def tool_open_claims(db: Session, actor: Actor) -> dict:
    if not actor.has("claims.view"):
        return {"error": "You do not have permission to view claims."}
    rows = db.execute(select(Claim, Customer.display_name).join(Customer, Customer.id == Claim.customer_id)
                      .where(Claim.status.notin_(["closed", "rejected", "withdrawn", "paid"]))).all()
    return {"title": "Open claims", "columns": ["reference", "customer", "category", "status", "claimed"],
            "rows": [[c.reference, n, c.category, c.status, f"{c.claimed_amount} {c.currency}"] for c, n in rows]}


def tool_customer_summary(db: Session, actor: Actor, name: str) -> dict:
    if not (actor.has("customers.view") and actor.has("shipments.view")):
        return {"error": "You do not have permission to view customers and shipments."}
    cust = db.execute(select(Customer).where(Customer.display_name.ilike(f"%{name}%")).limit(1)).scalar_one_or_none()
    if cust is None:
        return {"error": f"No customer matching '{name}'."}
    rows = db.execute(select(Shipment).where(Shipment.customer_id == cust.id).order_by(Shipment.created_at.desc()).limit(10)).scalars().all()
    return {"title": f"Recent shipments for {cust.display_name} ({cust.code})", "columns": ["reference", "destination", "status", "created"],
            "rows": [[s.reference, f"{s.destination_city}, {s.destination_country}", s.current_status, s.created_at.date().isoformat()] for s in rows]}


def tool_draft_delay_message(db: Session, actor: Actor, ref: str) -> dict:
    if not actor.has("shipments.view"):
        return {"error": "You do not have permission to view shipments."}
    s = db.execute(select(Shipment).where(Shipment.reference == ref.upper())).scalar_one_or_none()
    if s is None:
        return {"error": f"Shipment {ref} not found."}
    sd = db.get(ShipmentStatusDef, s.current_status)
    draft = (f"Dear customer,\n\nYour shipment {s.reference} (tracking {s.tracking_number}) to {s.destination_city} is currently "
             f"'{sd.customer_label}'. It is taking longer than our original estimate"
             f"{' of ' + str(s.estimated_delivery_to) if s.estimated_delivery_to else ''}. We are following up and will update you as soon as "
             f"we have confirmed information. We apologise for the inconvenience.\n\nFlyer Worldwide Express")
    return {"title": "Draft customer update (review before sending — not sent automatically)", "draft": draft,
            "requires_confirmation": True}


INTENTS = [
    (re.compile(r"draft.*(?:update|message).*?\b(SHP-\d{4}-\d{6})", re.I), "draft"),
    (re.compile(r"\bdelay(?:ed|s)?\b|\blate\b", re.I), "delayed"),
    (re.compile(r"no (?:recent )?tracking|stale", re.I), "stale"),
    (re.compile(r"overdue invoice|overdue payment|owe", re.I), "overdue"),
    (re.compile(r"missing.*document|document.*missing|customs doc", re.I), "missing_docs"),
    (re.compile(r"open claims|summari[sz]e.*claims|claims", re.I), "claims"),
    (re.compile(r"(?:history|summary|summari[sz]e).*for (?:customer )?(.+)$", re.I), "customer"),
]


def answer(db: Session, actor: Actor, question: str) -> dict:
    s = get_settings()
    if not s.ai_assistant_enabled:
        return {"enabled": False, "message": "The operations assistant is disabled. An administrator can enable it with AI_ASSISTANT_ENABLED=true."}
    audit.record(db, actor, "assistant.query", "assistant", None, question[:200])
    db.commit()
    q = question.strip()
    for rx, intent in INTENTS:
        m = rx.search(q)
        if not m:
            continue
        if intent == "delayed":
            cm = re.search(r"\bto\s+([A-Za-z][A-Za-z\- ]*?)(?=\s+(?:are|is|that|which)\b|\s*\?|$)", q)
            city = cm.group(1).strip() if cm else None
            result = tool_delayed(db, actor, city)
        elif intent == "stale":
            result = tool_stale(db, actor)
        elif intent == "overdue":
            result = tool_overdue(db, actor)
        elif intent == "missing_docs":
            result = tool_missing_docs(db, actor)
        elif intent == "claims":
            result = tool_open_claims(db, actor)
        elif intent == "draft":
            result = tool_draft_delay_message(db, actor, m.group(1))
        else:
            result = tool_customer_summary(db, actor, m.group(1).strip(" ?."))
        return {"enabled": True, "intent": intent, "provider": "rules (no external AI)", **result}
    return {"enabled": True, "intent": None, "message": "I can answer: delayed shipments (optionally 'to <city>'), shipments with no "
            "tracking update, overdue invoices, missing customs documents, open claims, 'summary for <customer>', and "
            "'draft update for SHP-YYYY-NNNNNN'."}
