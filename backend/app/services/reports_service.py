"""Dashboards and reports. Every figure is a live database query; definitions are documented inline
and in docs/USER_GUIDE.md ("Metric definitions"). Money is never summed across currencies."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy import and_, case, func, literal, select
from sqlalchemy.orm import Session

from app.models import (AuditLog, Booking, Carrier, Claim, Customer, CustomsRecord, DeliveryRecord, Invoice, InvoiceItem, Lead,
                        Payment, PaymentAllocation, PickupTask, Quotation, Shipment, ShipmentCost, ShipmentException,
                        ShipmentStatusDef, SupportTicket, User)
from app.models.finance import CreditNote
from app.services import settings_service


def _range(d_from: date, d_to: date) -> tuple[datetime, datetime]:
    return (datetime.combine(d_from, time.min, tzinfo=timezone.utc), datetime.combine(d_to + timedelta(days=1), time.min, tzinfo=timezone.utc))


def _status_sets(db: Session) -> dict:
    defs = db.execute(select(ShipmentStatusDef)).scalars().all()
    return {"terminal": [d.code for d in defs if d.is_terminal],
            "by_cat": {cat: [d.code for d in defs if d.category == cat] for cat in {d.category for d in defs}},
            "labels": {d.code: d.label for d in defs}}


def _money_by_currency(rows) -> dict:
    return {cur: str(Decimal(v or 0).quantize(Decimal("0.01"))) for cur, v in rows}


def outstanding_by_currency(db: Session) -> dict:
    paid = (select(PaymentAllocation.invoice_id, func.sum(PaymentAllocation.amount).label("paid"))
            .join(Payment, Payment.id == PaymentAllocation.payment_id).where(Payment.voided_at.is_(None))
            .group_by(PaymentAllocation.invoice_id).subquery())
    cred = (select(CreditNote.invoice_id, func.sum(CreditNote.amount).label("cred")).where(CreditNote.status == "issued")
            .group_by(CreditNote.invoice_id).subquery())
    bal = Invoice.total - func.coalesce(paid.c.paid, 0) - func.coalesce(cred.c.cred, 0)
    base = (select(Invoice.currency, bal.label("bal"), Invoice.due_date).outerjoin(paid, paid.c.invoice_id == Invoice.id)
            .outerjoin(cred, cred.c.invoice_id == Invoice.id).where(Invoice.status.in_(["issued", "partially_paid"])).subquery())
    total = db.execute(select(base.c.currency, func.sum(base.c.bal)).where(base.c.bal > 0).group_by(base.c.currency)).all()
    overdue = db.execute(select(base.c.currency, func.sum(base.c.bal), func.count()).where(base.c.bal > 0, base.c.due_date < date.today())
                         .group_by(base.c.currency)).all()
    return {"outstanding": _money_by_currency(total), "overdue": _money_by_currency([(c, v) for c, v, _ in overdue]),
            "overdue_count": sum(n for _, _, n in overdue)}


def management(db: Session, d_from: date, d_to: date, include_finance: bool, include_margin: bool) -> dict:
    st = _status_sets(db)
    start, end = _range(d_from, d_to)
    active = Shipment.current_status.notin_(st["terminal"])
    warn = int(settings_service.get_setting(db, "eta_warning_days"))
    out = {
        "period": {"from": d_from, "to": d_to},
        "bookings_confirmed": db.scalar(select(func.count()).where(Booking.confirmed_at >= start, Booking.confirmed_at < end)),
        "in_transit": db.scalar(select(func.count()).where(Shipment.current_status.in_(st["by_cat"].get("in_transit", [])))),
        "awaiting_pickup": db.scalar(select(func.count()).where(Shipment.current_status.in_(["booking_confirmed", "pickup_scheduled"]))),
        "customs_hold": db.scalar(select(func.count()).where(Shipment.customs_status == "hold", active)),
        "stale_tracking": db.scalar(select(func.count()).where(ShipmentException.kind == "stale_tracking",
                                                               ShipmentException.status.in_(["open", "in_progress"]))),
        "approaching_eta": db.scalar(select(func.count()).where(active, Shipment.estimated_delivery_to >= date.today(),
                                                                Shipment.estimated_delivery_to <= date.today() + timedelta(days=warn))),
        "eta_exceeded": db.scalar(select(func.count()).where(active, Shipment.estimated_delivery_to < date.today())),
        "delivered": db.scalar(select(func.count()).where(Shipment.actual_delivery_at >= start, Shipment.actual_delivery_at < end)),
        "open_claims": db.scalar(select(func.count()).where(Claim.status.in_(["submitted", "under_investigation", "awaiting_info", "pending_approval"]))),
        "open_tickets": db.scalar(select(func.count()).where(SupportTicket.status.notin_(["resolved", "closed"]))),
        "volume_by_destination": [{"country": c, "city": city, "count": n} for c, city, n in db.execute(
            select(Shipment.destination_country, Shipment.destination_city, func.count()).where(Shipment.created_at >= start, Shipment.created_at < end)
            .group_by(Shipment.destination_country, Shipment.destination_city).order_by(func.count().desc()).limit(10)).all()],
        "status_distribution": [{"status": s, "label": st["labels"].get(s, s), "count": n} for s, n in db.execute(
            select(Shipment.current_status, func.count()).where(Shipment.closed_at.is_(None)).group_by(Shipment.current_status)).all()],
        "carrier_performance": carrier_performance(db, d_from, d_to),
    }
    if include_finance:
        out["invoiced_revenue"] = _money_by_currency(db.execute(
            select(Invoice.currency, func.sum(Invoice.total)).where(Invoice.status.notin_(["draft", "void"]), Invoice.invoice_date >= d_from,
                                                                    Invoice.invoice_date <= d_to).group_by(Invoice.currency)).all())
        out["collected_payments"] = _money_by_currency(db.execute(
            select(Payment.currency, func.sum(Payment.amount)).where(Payment.voided_at.is_(None), Payment.received_on >= d_from,
                                                                     Payment.received_on <= d_to).group_by(Payment.currency)).all())
        out["receivables"] = outstanding_by_currency(db)
    if include_margin:
        out["recorded_costs"] = _money_by_currency(db.execute(
            select(ShipmentCost.currency, func.sum(ShipmentCost.amount)).where(ShipmentCost.incurred_on >= d_from, ShipmentCost.incurred_on <= d_to)
            .group_by(ShipmentCost.currency)).all())
        out["contribution_margin"] = margin_summary(db, d_from, d_to)
    return out


def margin_rows(db: Session, d_from: date, d_to: date):
    """Per shipment (created in period): revenue = issued invoice lines; cost = recorded costs. Margin only when a carrier cost exists
    and revenue and cost share a single currency."""
    rev = (select(InvoiceItem.shipment_id.label("sid"), Invoice.currency.label("cur"), func.sum(InvoiceItem.line_subtotal).label("rev"))
           .join(Invoice, Invoice.id == InvoiceItem.invoice_id).where(Invoice.status.notin_(["void", "draft"]), InvoiceItem.shipment_id.is_not(None))
           .group_by(InvoiceItem.shipment_id, Invoice.currency).subquery())
    cost = (select(ShipmentCost.shipment_id.label("sid"), ShipmentCost.currency.label("cur"), func.sum(ShipmentCost.amount).label("cost"),
                   func.bool_or(ShipmentCost.cost_type == "carrier").label("has_carrier"), func.bool_or(ShipmentCost.is_estimate).label("est"))
            .group_by(ShipmentCost.shipment_id, ShipmentCost.currency).subquery())
    start, end = _range(d_from, d_to)
    return db.execute(select(Shipment.id, Shipment.reference, Shipment.destination_country, Shipment.destination_city, Shipment.carrier_id,
                             rev.c.cur, rev.c.rev, cost.c.cur, cost.c.cost, cost.c.has_carrier, cost.c.est)
                      .outerjoin(rev, rev.c.sid == Shipment.id).outerjoin(cost, cost.c.sid == Shipment.id)
                      .where(Shipment.created_at >= start, Shipment.created_at < end)).all()


def margin_summary(db: Session, d_from: date, d_to: date) -> dict:
    by_cur: dict[str, Decimal] = {}
    included = missing_cost = missing_rev = mixed = 0
    for _, _, _, _, _, rcur, rev, ccur, cost, has_carrier, _ in margin_rows(db, d_from, d_to):
        if rev is None:
            missing_rev += 1
        elif cost is None or not has_carrier:
            missing_cost += 1
        elif rcur != ccur:
            mixed += 1
        else:
            by_cur[rcur] = by_cur.get(rcur, Decimal("0")) + Decimal(rev) - Decimal(cost)
            included += 1
    return {"by_currency": {k: str(v.quantize(Decimal("0.01"))) for k, v in by_cur.items()}, "shipments_included": included,
            "excluded_missing_cost": missing_cost, "excluded_missing_revenue": missing_rev, "excluded_mixed_currency": mixed,
            "definition": "Issued invoice line subtotals minus recorded direct costs, for shipments with a recorded carrier cost."}


def carrier_performance(db: Session, d_from: date, d_to: date) -> list[dict]:
    start, end = _range(d_from, d_to)
    on_time = case((func.date(Shipment.actual_delivery_at) <= Shipment.estimated_delivery_to, 1), else_=0)
    rows = db.execute(select(Carrier.name, func.count(Shipment.id), func.sum(on_time),
                             func.count(Shipment.estimated_delivery_to))
                      .join(Carrier, Carrier.id == Shipment.carrier_id)
                      .where(Shipment.actual_delivery_at >= start, Shipment.actual_delivery_at < end)
                      .group_by(Carrier.name)).all()
    exc = dict(db.execute(select(Carrier.name, func.count(ShipmentException.id)).join(Shipment, Shipment.id == ShipmentException.shipment_id)
                          .join(Carrier, Carrier.id == Shipment.carrier_id)
                          .where(ShipmentException.detected_at >= start, ShipmentException.detected_at < end).group_by(Carrier.name)).all())
    return [{"carrier": n, "delivered": d, "on_time": int(o or 0), "with_estimate": e,
             "on_time_rate": round(int(o or 0) / e * 100, 1) if e else None, "exceptions": exc.get(n, 0)} for n, d, o, e in rows]


def operations(db: Session) -> dict:
    st = _status_sets(db)
    today = date.today()
    warn = int(settings_service.get_setting(db, "eta_warning_days"))
    active = Shipment.current_status.notin_(st["terminal"])
    names = dict(db.execute(select(User.id, User.full_name)).all())
    refs = dict(db.execute(select(Shipment.id, Shipment.reference)).all())
    pickups = db.execute(select(PickupTask).where(PickupTask.scheduled_date == today).order_by(PickupTask.window_start.nulls_last())).scalars().all()
    return {
        "todays_pickups": [{"id": t.id, "reference": t.reference, "shipment_reference": refs.get(t.shipment_id), "status": t.status,
                            "window_start": t.window_start, "window_end": t.window_end, "city": t.address.get("city"),
                            "assigned_to": names.get(t.assigned_user_id)} for t in pickups],
        "awaiting_dispatch": db.scalar(select(func.count()).where(Shipment.current_status.in_(["picked_up", "received_origin_facility", "processing_origin"]))),
        "requiring_documents": db.scalar(select(func.count()).select_from(CustomsRecord).where(CustomsRecord.status.in_(["documents_pending", "info_requested"]))),
        "customs_holds": db.scalar(select(func.count()).where(Shipment.customs_status == "hold", active)),
        "stale_tracking": db.scalar(select(func.count()).where(ShipmentException.kind == "stale_tracking", ShipmentException.status.in_(["open", "in_progress"]))),
        "failed_deliveries": db.scalar(select(func.count()).where(ShipmentException.kind == "failed_delivery", ShipmentException.status.in_(["open", "in_progress"]))),
        "approaching_eta": db.scalar(select(func.count()).where(active, Shipment.estimated_delivery_to.between(today, today + timedelta(days=warn)))),
        "eta_exceeded": db.scalar(select(func.count()).where(active, Shipment.estimated_delivery_to < today)),
        "unassigned_pickups": db.scalar(select(func.count()).where(PickupTask.status.in_(["requested", "scheduled"]),
                                                                   PickupTask.assigned_user_id.is_(None), PickupTask.assigned_partner_id.is_(None))),
        "unassigned_exceptions": db.scalar(select(func.count()).where(ShipmentException.status == "open", ShipmentException.assigned_to_id.is_(None))),
        "assigned_exceptions": db.scalar(select(func.count()).where(ShipmentException.status.in_(["open", "in_progress"]), ShipmentException.assigned_to_id.is_not(None))),
        "pending_booking_requests": db.scalar(select(func.count()).where(Booking.status == "requested")),
    }


def sales(db: Session, d_from: date, d_to: date, owner_id=None) -> dict:
    start, end = _range(d_from, d_to)
    qf = [Quotation.created_at >= start, Quotation.created_at < end]
    lf = [Lead.created_at >= start, Lead.created_at < end]
    if owner_id:
        qf.append(Quotation.created_by_id == owner_id)
        lf.append(Lead.assigned_to_id == owner_id)
    decided = db.scalar(select(func.count()).where(*qf, Quotation.status.in_(["accepted", "converted", "rejected", "expired"])))
    won = db.scalar(select(func.count()).where(*qf, Quotation.status.in_(["accepted", "converted"])))
    top = db.execute(select(Customer.display_name, func.count(Shipment.id)).join(Shipment, Shipment.customer_id == Customer.id)
                     .where(Shipment.created_at >= start, Shipment.created_at < end).group_by(Customer.display_name)
                     .order_by(func.count(Shipment.id).desc()).limit(10)).all()
    return {
        "new_enquiries": db.scalar(select(func.count()).where(*lf)),
        "follow_ups_due": db.scalar(select(func.count()).where(Lead.follow_up_date <= date.today(), Lead.archived_at.is_(None),
                                                               Lead.status.notin_(["converted", "lost", "cancelled"]),
                                                               *([Lead.assigned_to_id == owner_id] if owner_id else []))),
        "quotes_pending_approval": db.scalar(select(func.count()).where(Quotation.status == "pending_approval")),
        "quotes_awaiting_response": db.scalar(select(func.count()).where(Quotation.status == "sent")),
        "quotes_accepted": won,
        "quotes_decided": decided,
        "conversion_rate": round(won / decided * 100, 1) if decided else None,
        "conversion_definition": "Accepted or converted ÷ quotations with a final outcome (accepted, converted, rejected, expired), created in the period.",
        "top_customers": [{"customer": n, "shipments": c} for n, c in top],
    }


def finance(db: Session, d_from: date, d_to: date) -> dict:
    by_status = db.execute(select(Invoice.status, Invoice.currency, func.count(), func.sum(Invoice.total)).group_by(Invoice.status, Invoice.currency)).all()
    st = _status_sets(db)
    delivered_no_cost = db.scalar(select(func.count()).where(
        Shipment.current_status.in_(st["terminal"]), Shipment.current_status != "cancelled",
        ~select(ShipmentCost.id).where(ShipmentCost.shipment_id == Shipment.id, ShipmentCost.cost_type == "carrier").exists()))
    return {
        "invoices_by_status": [{"status": s, "currency": c, "count": n, "total": str(t or 0)} for s, c, n, t in by_status],
        "receivables": outstanding_by_currency(db),
        "payments_received": _money_by_currency(db.execute(select(Payment.currency, func.sum(Payment.amount)).where(
            Payment.voided_at.is_(None), Payment.received_on >= d_from, Payment.received_on <= d_to).group_by(Payment.currency)).all()),
        "unreconciled_payments": db.scalar(select(func.count()).where(Payment.reconciliation_status == "unreconciled", Payment.voided_at.is_(None))),
        "shipments_missing_carrier_cost": delivered_no_cost,
    }


def recent_activity(db: Session, limit: int = 15) -> list[dict]:
    rows = db.execute(select(AuditLog).where(AuditLog.action.notlike("auth.%")).order_by(AuditLog.at.desc()).limit(limit)).scalars()
    return [{"at": r.at, "actor": r.actor_label, "action": r.action, "summary": r.summary, "entity_type": r.entity_type,
             "entity_id": r.entity_id} for r in rows]


# ---------------- Tabular reports (CSV/XLSX/JSON) ----------------

def _f(v):
    return v.isoformat() if isinstance(v, (date, datetime)) else (str(v) if isinstance(v, Decimal) else v)


REPORTS: dict[str, dict] = {}


def report(name: str, title: str, perm: str):
    def deco(fn):
        REPORTS[name] = {"fn": fn, "title": title, "perm": perm}
        return fn
    return deco


@report("shipments", "Shipment register", "reports.operations")
def r_shipments(db, f, t):
    s, e = _range(f, t)
    rows = db.execute(select(Shipment, Customer.display_name).join(Customer, Customer.id == Shipment.customer_id)
                      .where(Shipment.created_at >= s, Shipment.created_at < e).order_by(Shipment.created_at)).all()
    return (["reference", "tracking_number", "customer", "origin", "destination", "status", "customs_status", "pieces", "weight_kg",
             "eta_to", "delivered_at", "created_at"],
            [[x.reference, x.tracking_number, n, f"{x.origin_city}, {x.origin_country}", f"{x.destination_city}, {x.destination_country}",
              x.current_status, x.customs_status, x.package_count, x.actual_weight_kg, x.estimated_delivery_to, x.actual_delivery_at,
              x.created_at] for x, n in rows])


@report("status", "Shipment status summary", "reports.operations")
def r_status(db, f, t):
    s, e = _range(f, t)
    rows = db.execute(select(Shipment.current_status, func.count()).where(Shipment.created_at >= s, Shipment.created_at < e)
                      .group_by(Shipment.current_status).order_by(func.count().desc())).all()
    return ["status", "count"], [list(r) for r in rows]


@report("lanes", "Origin / destination volume", "reports.operations")
def r_lanes(db, f, t):
    s, e = _range(f, t)
    rows = db.execute(select(Shipment.origin_country, Shipment.destination_country, Shipment.destination_city, func.count(),
                             func.sum(Shipment.actual_weight_kg)).where(Shipment.created_at >= s, Shipment.created_at < e)
                      .group_by(Shipment.origin_country, Shipment.destination_country, Shipment.destination_city).order_by(func.count().desc())).all()
    return ["origin_country", "destination_country", "destination_city", "shipments", "total_weight_kg"], [list(r) for r in rows]


@report("customers", "Customer performance", "reports.sales")
def r_customers(db, f, t):
    s, e = _range(f, t)
    rows = db.execute(select(Customer.code, Customer.display_name, func.count(Shipment.id), func.sum(Shipment.actual_weight_kg))
                      .join(Shipment, Shipment.customer_id == Customer.id).where(Shipment.created_at >= s, Shipment.created_at < e)
                      .group_by(Customer.code, Customer.display_name).order_by(func.count(Shipment.id).desc())).all()
    return ["code", "customer", "shipments", "total_weight_kg"], [list(r) for r in rows]


@report("quote_conversion", "Quotation conversion", "reports.sales")
def r_quotes(db, f, t):
    s, e = _range(f, t)
    rows = db.execute(select(Quotation.status, Quotation.currency, func.count(), func.sum(Quotation.total))
                      .where(Quotation.created_at >= s, Quotation.created_at < e).group_by(Quotation.status, Quotation.currency)).all()
    return ["status", "currency", "count", "total_value"], [list(r) for r in rows]


@report("booking_conversion", "Booking conversion", "reports.sales")
def r_bookings(db, f, t):
    s, e = _range(f, t)
    rows = db.execute(select(Booking.status, Booking.source, func.count()).where(Booking.created_at >= s, Booking.created_at < e)
                      .group_by(Booking.status, Booking.source)).all()
    return ["status", "source", "count"], [list(r) for r in rows]


@report("pickup_workload", "Pickup workload", "reports.operations")
def r_pickups(db, f, t):
    rows = db.execute(select(PickupTask.scheduled_date, func.coalesce(User.full_name, literal("Unassigned")), PickupTask.status, func.count())
                      .outerjoin(User, User.id == PickupTask.assigned_user_id).where(PickupTask.scheduled_date.between(f, t))
                      .group_by(PickupTask.scheduled_date, User.full_name, PickupTask.status).order_by(PickupTask.scheduled_date)).all()
    return ["date", "assigned_to", "status", "count"], [list(r) for r in rows]


@report("delivery_performance", "Delivery performance", "reports.operations")
def r_delivery(db, f, t):
    s, e = _range(f, t)
    rows = db.execute(select(DeliveryRecord.result, func.count()).where(DeliveryRecord.attempted_at >= s, DeliveryRecord.attempted_at < e)
                      .group_by(DeliveryRecord.result)).all()
    return ["result", "attempts"], [list(r) for r in rows]


@report("delayed", "Delayed shipments", "reports.operations")
def r_delayed(db, f, t):
    st = _status_sets(db)
    rows = db.execute(select(Shipment.reference, Customer.display_name, Shipment.destination_city, Shipment.current_status,
                             Shipment.estimated_delivery_to, Shipment.last_event_at).join(Customer, Customer.id == Shipment.customer_id)
                      .where(Shipment.current_status.notin_(st["terminal"]), Shipment.estimated_delivery_to < date.today())
                      .order_by(Shipment.estimated_delivery_to)).all()
    return ["reference", "customer", "destination_city", "status", "eta_to", "last_event_at"], [list(r) for r in rows]


@report("customs_holds", "Customs holds", "reports.operations")
def r_customs(db, f, t):
    rows = db.execute(select(Shipment.reference, Shipment.destination_country, CustomsRecord.status, CustomsRecord.hold_reason,
                             CustomsRecord.updated_at).join(Shipment, Shipment.id == CustomsRecord.shipment_id)
                      .where(CustomsRecord.status.in_(["hold", "info_requested", "rejected"]))).all()
    return ["reference", "destination_country", "status", "hold_reason", "updated_at"], [list(r) for r in rows]


@report("claims", "Claims", "reports.operations")
def r_claims(db, f, t):
    s, e = _range(f, t)
    rows = db.execute(select(Claim.reference, Claim.category, Claim.status, Claim.currency, Claim.claimed_amount, Claim.approved_amount,
                             Claim.created_at).where(Claim.created_at >= s, Claim.created_at < e)).all()
    return ["reference", "category", "status", "currency", "claimed", "approved", "created_at"], [list(r) for r in rows]


@report("tickets", "Support tickets", "reports.operations")
def r_tickets(db, f, t):
    s, e = _range(f, t)
    rows = db.execute(select(SupportTicket.category, SupportTicket.status, func.count()).where(SupportTicket.created_at >= s, SupportTicket.created_at < e)
                      .group_by(SupportTicket.category, SupportTicket.status)).all()
    return ["category", "status", "count"], [list(r) for r in rows]


@report("invoices", "Invoices", "reports.finance")
def r_invoices(db, f, t):
    rows = db.execute(select(Invoice.number, Customer.display_name, Invoice.status, Invoice.currency, Invoice.total, Invoice.invoice_date,
                             Invoice.due_date).join(Customer, Customer.id == Invoice.customer_id)
                      .where(Invoice.invoice_date.between(f, t)).order_by(Invoice.invoice_date)).all()
    return ["number", "customer", "status", "currency", "total", "invoice_date", "due_date"], [list(r) for r in rows]


@report("receivables", "Outstanding receivables", "reports.finance")
def r_receivables(db, f, t):
    from app.services import finance_service

    rows = []
    for inv, name in db.execute(select(Invoice, Customer.display_name).join(Customer, Customer.id == Invoice.customer_id)
                                .where(Invoice.status.in_(["issued", "partially_paid"])).order_by(Invoice.due_date)).all():
        bal = finance_service.balance(db, inv)
        if bal > 0:
            days = (date.today() - inv.due_date).days if inv.due_date else None
            rows.append([inv.number, name, inv.currency, inv.total, bal, inv.due_date, max(days, 0) if days is not None else None])
    return ["number", "customer", "currency", "total", "balance", "due_date", "days_overdue"], rows


@report("payments", "Payments received", "reports.finance")
def r_payments(db, f, t):
    rows = db.execute(select(Payment.reference, Customer.display_name, Payment.received_on, Payment.currency, Payment.amount, Payment.method,
                             Payment.reconciliation_status).join(Customer, Customer.id == Payment.customer_id)
                      .where(Payment.voided_at.is_(None), Payment.received_on.between(f, t)).order_by(Payment.received_on)).all()
    return ["reference", "customer", "received_on", "currency", "amount", "method", "reconciliation"], [list(r) for r in rows]


@report("costs", "Recorded costs by carrier", "reports.finance")
def r_costs(db, f, t):
    rows = db.execute(select(func.coalesce(Carrier.name, literal("(none)")), ShipmentCost.cost_type, ShipmentCost.currency, func.sum(ShipmentCost.amount))
                      .outerjoin(Carrier, Carrier.id == ShipmentCost.vendor_carrier_id).where(ShipmentCost.incurred_on.between(f, t))
                      .group_by(Carrier.name, ShipmentCost.cost_type, ShipmentCost.currency)).all()
    return ["carrier", "cost_type", "currency", "amount"], [list(r) for r in rows]


@report("profitability", "Contribution margin by shipment", "costs.view")
def r_profit(db, f, t):
    rows = []
    for _sid, ref, dc, dcity, _, rcur, rev, ccur, cost, has_carrier, est in margin_rows(db, f, t):
        ok = rev is not None and cost is not None and has_carrier and rcur == ccur
        rows.append([ref, f"{dcity}, {dc}", rcur, rev, ccur, cost, (Decimal(rev) - Decimal(cost)) if ok else None,
                     "" if ok else ("missing revenue" if rev is None else "missing carrier cost" if not has_carrier else "mixed currency"),
                     bool(est)])
    return ["reference", "destination", "revenue_currency", "revenue", "cost_currency", "cost", "margin", "excluded_reason", "includes_estimates"], rows


@report("employee_workload", "Employee workload", "reports.operations")
def r_workload(db, f, t):
    open_ex = dict(db.execute(select(ShipmentException.assigned_to_id, func.count()).where(ShipmentException.status.in_(["open", "in_progress"]))
                              .group_by(ShipmentException.assigned_to_id)).all())
    tickets = dict(db.execute(select(SupportTicket.assigned_to_id, func.count()).where(SupportTicket.status.notin_(["resolved", "closed"]))
                              .group_by(SupportTicket.assigned_to_id)).all())
    pickups = dict(db.execute(select(PickupTask.assigned_user_id, func.count()).where(PickupTask.scheduled_date.between(f, t))
                              .group_by(PickupTask.assigned_user_id)).all())
    leads = dict(db.execute(select(Lead.assigned_to_id, func.count()).where(Lead.status.notin_(["converted", "lost", "cancelled"]))
                            .group_by(Lead.assigned_to_id)).all())
    users = db.execute(select(User.id, User.full_name).where(User.is_active.is_(True)).order_by(User.full_name)).all()
    return (["employee", "open_exceptions", "open_tickets", "pickups_in_period", "open_enquiries"],
            [[n, open_ex.get(i, 0), tickets.get(i, 0), pickups.get(i, 0), leads.get(i, 0)] for i, n in users])


@report("carrier_performance", "Carrier on-time performance", "reports.operations")
def r_carriers(db, f, t):
    rows = carrier_performance(db, f, t)
    return ["carrier", "delivered", "on_time", "with_estimate", "on_time_rate_pct", "exceptions"], [list(r.values()) for r in rows]


def run_report(db: Session, name: str, f: date, t: date) -> tuple[list[str], list[list]]:
    header, rows = REPORTS[name]["fn"](db, f, t)
    return header, [[_f(v) for v in r] for r in rows]


_ = and_
