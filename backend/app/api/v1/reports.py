"""Dashboards, reports/exports, global search and the optional operations assistant."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_staff_actor, require
from app.api.v1._util import csv_response, like, xlsx_response
from app.core.db import get_db
from app.core.errors import Forbidden, NotFound, ValidationFailed
from app.models import Booking, Claim, Customer, Invoice, Lead, Quotation, Shipment, SupportTicket
from app.services import assistant_service, audit, reports_service
from app.services.audit import Actor

router = APIRouter(tags=["reports"])


def _period(d_from: date | None, d_to: date | None) -> tuple[date, date]:
    d_to = d_to or date.today()
    d_from = d_from or (d_to - timedelta(days=29))
    if d_from > d_to:
        raise ValidationFailed("'from' must be before 'to'")
    if (d_to - d_from).days > 3660:
        raise ValidationFailed("Date range too large (max 10 years)")
    return d_from, d_to


@router.get("/dashboard/management")
def dash_management(date_from: date | None = Query(None, alias="from"), date_to: date | None = Query(None, alias="to"),
                    actor: Actor = Depends(require("dashboard.management")), db: Session = Depends(get_db)):
    f, t = _period(date_from, date_to)
    out = reports_service.management(db, f, t, actor.has("invoices.view"), actor.has("costs.view"))
    out["recent_activity"] = reports_service.recent_activity(db) if actor.has("audit.view") else None
    return out


@router.get("/dashboard/operations")
def dash_operations(actor: Actor = Depends(require("dashboard.operations")), db: Session = Depends(get_db)):
    return reports_service.operations(db)


@router.get("/dashboard/sales")
def dash_sales(date_from: date | None = Query(None, alias="from"), date_to: date | None = Query(None, alias="to"), mine: bool = False,
               actor: Actor = Depends(require("dashboard.sales")), db: Session = Depends(get_db)):
    f, t = _period(date_from, date_to)
    return reports_service.sales(db, f, t, actor.id if mine else None)


@router.get("/dashboard/finance")
def dash_finance(date_from: date | None = Query(None, alias="from"), date_to: date | None = Query(None, alias="to"),
                 actor: Actor = Depends(require("dashboard.finance")), db: Session = Depends(get_db)):
    f, t = _period(date_from, date_to)
    return reports_service.finance(db, f, t)


@router.get("/reports")
def list_reports(actor: Actor = Depends(get_staff_actor)):
    return [{"name": k, "title": v["title"], "permission": v["perm"]} for k, v in reports_service.REPORTS.items() if actor.has(v["perm"])]


@router.get("/reports/{name}")
def run_report(name: str, date_from: date | None = Query(None, alias="from"), date_to: date | None = Query(None, alias="to"),
               format: Literal["json", "csv", "xlsx"] = "json", actor: Actor = Depends(get_staff_actor), db: Session = Depends(get_db)):
    meta = reports_service.REPORTS.get(name)
    if meta is None:
        raise NotFound("Report")
    if not actor.has(meta["perm"]):
        raise Forbidden()
    f, t = _period(date_from, date_to)
    header, rows = reports_service.run_report(db, name, f, t)
    if format != "json":
        if not actor.has("reports.export"):
            raise Forbidden("Exporting reports requires the reports.export permission")
        audit.record(db, actor, "report.exported", "report", name, f"{name} {f}..{t} as {format} ({len(rows)} rows)")
        db.commit()
        fn = f"{name}_{f}_{t}.{format}"
        return csv_response(fn, header, rows) if format == "csv" else xlsx_response(fn, header, rows)
    return {"name": name, "title": meta["title"], "from": f, "to": t, "columns": header, "rows": rows[:5000],
            "truncated": len(rows) > 5000}


@router.get("/search")
def search(q: str = Query(..., min_length=2, max_length=100), actor: Actor = Depends(get_staff_actor), db: Session = Depends(get_db)):
    """Permission-filtered global search across key records."""
    pat = like(q.strip())
    out: list[dict] = []
    if actor.has("shipments.view"):
        for s in db.execute(select(Shipment).where(or_(Shipment.reference.ilike(pat), Shipment.tracking_number.ilike(pat),
                                                       Shipment.carrier_tracking_number.ilike(pat))).limit(8)).scalars():
            out.append({"type": "shipment", "id": s.id, "title": s.reference, "subtitle": f"{s.tracking_number} · {s.destination_city}"})
    if actor.has("customers.view"):
        for c in db.execute(select(Customer).where(or_(Customer.code.ilike(pat), Customer.display_name.ilike(pat),
                                                       Customer.email.ilike(pat), Customer.phone.ilike(pat))).limit(8)).scalars():
            out.append({"type": "customer", "id": c.id, "title": c.display_name, "subtitle": c.code})
    if actor.has("bookings.view"):
        for b in db.execute(select(Booking).where(Booking.reference.ilike(pat)).limit(5)).scalars():
            out.append({"type": "booking", "id": b.id, "title": b.reference, "subtitle": b.status})
    if actor.has("quotations.view"):
        for x in db.execute(select(Quotation).where(Quotation.reference.ilike(pat)).limit(5)).scalars():
            out.append({"type": "quotation", "id": x.id, "title": x.reference, "subtitle": x.status})
    if actor.has("leads.view"):
        for x in db.execute(select(Lead).where(or_(Lead.reference.ilike(pat), Lead.contact_name.ilike(pat))).limit(5)).scalars():
            out.append({"type": "lead", "id": x.id, "title": x.reference, "subtitle": x.contact_name})
    if actor.has("invoices.view"):
        for x in db.execute(select(Invoice).where(Invoice.number.ilike(pat)).limit(5)).scalars():
            out.append({"type": "invoice", "id": x.id, "title": x.number, "subtitle": x.status})
    if actor.has("tickets.view"):
        for x in db.execute(select(SupportTicket).where(or_(SupportTicket.reference.ilike(pat), SupportTicket.subject.ilike(pat))).limit(5)).scalars():
            out.append({"type": "ticket", "id": x.id, "title": x.reference, "subtitle": x.subject})
    if actor.has("claims.view"):
        for x in db.execute(select(Claim).where(Claim.reference.ilike(pat)).limit(5)).scalars():
            out.append({"type": "claim", "id": x.id, "title": x.reference, "subtitle": x.status})
    return out


class AssistantIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@router.post("/assistant/query")
def assistant(body: AssistantIn, actor: Actor = Depends(require("assistant.use")), db: Session = Depends(get_db)):
    return assistant_service.answer(db, actor, body.question)
