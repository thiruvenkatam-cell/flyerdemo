"""Pricing, quotation approvals, finance edge cases, claims policy, notifications, public tracking, assistant."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.integrations.email.providers import EmailProvider, SendResult, set_provider_override
from app.models import Notification, NotificationDeliveryLog
from app.services import notification_service
from app.services.pricing import Pkg, compute_weights, round_up


def test_volumetric_and_rounding():
    w = compute_weights([Pkg(2, Decimal(50), Decimal(40), Decimal(30), Decimal(3))], 5000, Decimal("0.5"), Decimal("0.5"))
    assert w.actual == Decimal("6.000") and w.volumetric == Decimal("24.000") and w.chargeable == Decimal("24.000")
    w = compute_weights([Pkg(1, Decimal(10), Decimal(10), Decimal(10), Decimal("0.21"))], 6000, Decimal("0.5"), Decimal("0.5"))
    assert w.chargeable == Decimal("0.500")  # minimum applies
    assert round_up(Decimal("10.01"), Decimal("0.5")) == Decimal("10.500")
    # a different divisor gives a different volumetric weight (not hard-coded)
    w2 = compute_weights([Pkg(1, Decimal(60), Decimal(50), Decimal(40), Decimal(1))], 6000, Decimal("0.5"), Decimal("0.5"))
    assert w2.volumetric == Decimal("20.000")


def test_quote_without_rate_rule_is_refused(as_role, new_customer, ref):
    c = new_customer()
    r = as_role("sales").post("/api/v1/quotations/calculate", json={
        "customer_id": c["id"], "origin_country": "IN", "destination_country": "JP", "service_id": ref["service_id"],
        "packages": [{"quantity": 1, "length_cm": 10, "width_cm": 10, "height_cm": 10, "weight_kg": 2}]})
    assert r.status_code == 422 and "no slab" in r.json()["error"]["message"]
    r = as_role("sales").post("/api/v1/quotations/calculate", json={
        "customer_id": c["id"], "origin_country": "IN", "destination_country": "JP", "service_id": ref["service_id"], "currency": "INR",
        "manual_base_charge": "5000", "packages": [{"quantity": 1, "length_cm": 10, "width_cm": 10, "height_cm": 10, "weight_kg": 2}]})
    assert r.status_code == 200 and r.json()["breakdown"]["base"]["source"] == "manual"


def test_remote_area_surcharge_applies_by_postcode(as_role, new_customer, ref):
    c = new_customer()
    body = {"customer_id": c["id"], "origin_country": "IN", "destination_country": "LK", "service_id": ref["service_id"],
            "packages": [{"quantity": 1, "length_cm": 10, "width_cm": 10, "height_cm": 10, "weight_kg": 5}]}
    normal = as_role("sales").post("/api/v1/quotations/calculate", json={**body, "destination_postal_code": "00300"}).json()
    remote = as_role("sales").post("/api/v1/quotations/calculate", json={**body, "destination_postal_code": "91000"}).json()
    assert Decimal(remote["surcharge_total"]) - Decimal(normal["surcharge_total"]) == Decimal("1500.00")


def test_large_discount_needs_approval_by_someone_else(as_role, new_customer, ref):
    c = new_customer()
    sales, mgr = as_role("sales"), as_role("manager")
    q = sales.post("/api/v1/quotations", json={
        "customer_id": c["id"], "origin_country": "IN", "destination_country": "LK", "service_id": ref["service_id"],
        "discount_amount": "3000", "discount_reason": "Volume customer",
        "packages": [{"quantity": 1, "length_cm": 10, "width_cm": 10, "height_cm": 10, "weight_kg": 20}]}).json()
    assert sales.post(f"/api/v1/quotations/{q['id']}/submit").json()["status"] == "pending_approval"
    assert sales.post(f"/api/v1/quotations/{q['id']}/send").status_code == 409
    assert sales.post(f"/api/v1/quotations/{q['id']}/discount-decision", json={"approve": True}).status_code == 403
    assert mgr.post(f"/api/v1/quotations/{q['id']}/discount-decision", json={"approve": True}).json()["status"] == "approved"
    full = as_role("finance").get(f"/api/v1/quotations/{q['id']}").json()
    assert "internal_cost_estimate" in full and full["estimated_margin"] is not None
    revs = sales.get(f"/api/v1/quotations/{q['id']}/revisions").json()
    assert revs[0]["revision"] == 1 and "internal_cost_estimate" not in revs[0]["snapshot"]


def test_expired_quote_cannot_be_accepted(as_role, new_customer, ref, db):
    from app.models import Quotation

    c = new_customer()
    sales = as_role("sales")
    q = sales.post("/api/v1/quotations", json={"customer_id": c["id"], "origin_country": "IN", "destination_country": "LK",
                                               "service_id": ref["service_id"],
                                               "packages": [{"quantity": 1, "length_cm": 10, "width_cm": 10, "height_cm": 10, "weight_kg": 2}]}).json()
    sales.post(f"/api/v1/quotations/{q['id']}/submit")
    sales.post(f"/api/v1/quotations/{q['id']}/send")
    obj = db.get(Quotation, q["id"])
    obj.valid_until = date.today() - timedelta(days=1)
    db.commit()
    r = sales.post(f"/api/v1/quotations/{q['id']}/respond", json={"accept": True})
    assert r.status_code == 409
    assert sales.get(f"/api/v1/quotations/{q['id']}").json()["status"] == "expired"


def test_invoice_rules(as_role, new_customer):
    c = new_customer()
    fin = as_role("finance")
    inv = fin.post("/api/v1/invoices", json={"customer_id": c["id"], "currency": "INR", "items": [
        {"kind": "freight", "description": "Freight", "quantity": "1", "unit_price": "1000", "tax_rate_percent": "18"},
        {"kind": "handling", "description": "Handling", "quantity": "2", "unit_price": "100.005", "tax_rate_percent": "0"}]})
    assert inv.status_code == 422  # max 2 decimal places on prices
    inv = fin.post("/api/v1/invoices", json={"customer_id": c["id"], "currency": "INR", "items": [
        {"kind": "freight", "description": "Freight", "quantity": "1", "unit_price": "1000", "tax_rate_percent": "18"},
        {"kind": "handling", "description": "Handling", "quantity": "2", "unit_price": "100.50"}]}).json()
    assert inv["subtotal"] == "1201.00" and inv["tax_total"] == "180.00" and inv["total"] == "1381.00"
    issued = fin.post(f"/api/v1/invoices/{inv['id']}/issue", json={}).json()
    assert fin.put(f"/api/v1/invoices/{inv['id']}", json={"version": issued["version"], "items": [
        {"kind": "other", "description": "x", "unit_price": "1"}]}).status_code == 409  # issued invoices are immutable
    # wrong currency payment cannot be allocated
    r = fin.post("/api/v1/payments", json={"customer_id": c["id"], "received_on": date.today().isoformat(), "amount": "10", "currency": "USD",
                                           "method": "bank_transfer", "allocations": [{"invoice_id": inv["id"], "amount": "10"}]})
    assert r.status_code == 422
    # credit note reduces balance; cannot exceed balance
    assert fin.post(f"/api/v1/invoices/{inv['id']}/credit-notes", json={"amount": "5000", "reason": "too much"}).status_code == 422
    assert fin.post(f"/api/v1/invoices/{inv['id']}/credit-notes", json={"amount": "381", "reason": "Goodwill"}).status_code == 201
    got = fin.get(f"/api/v1/invoices/{inv['id']}").json()
    assert got["balance"] == "1000.00" and got["status"] == "partially_paid"
    # idempotent payment submission
    body = {"customer_id": c["id"], "received_on": date.today().isoformat(), "amount": "1000", "currency": "INR", "method": "cash",
            "allocations": [{"invoice_id": inv["id"], "amount": "1000"}]}
    p1 = fin.post("/api/v1/payments", json=body, headers={"Idempotency-Key": f"pay-{inv['id']}"}).json()
    p2 = fin.post("/api/v1/payments", json=body, headers={"Idempotency-Key": f"pay-{inv['id']}"}).json()
    assert p1["id"] == p2["id"]
    assert fin.get(f"/api/v1/invoices/{inv['id']}").json()["status"] == "paid"
    # voiding blocked with payments; voiding the payment reopens the invoice
    assert fin.post(f"/api/v1/invoices/{inv['id']}/void", json={"reason": "mistake"}).status_code == 409
    fin.post(f"/api/v1/payments/{p1['id']}/void", json={"reason": "Bounced"})
    assert fin.get(f"/api/v1/invoices/{inv['id']}").json()["status"] == "partially_paid"


def test_claim_policy_cap_and_deadline(as_role, confirmed_shipment):
    s = confirmed_shipment()
    sup, mgr = as_role("support"), as_role("manager")
    c = sup.post("/api/v1/claims", json={"shipment_id": s["shipment_id"], "category": "loss", "description": "Lost in transit",
                                         "claimed_amount": "80000", "currency": "INR", "requested_remedy": "compensation"}).json()
    detail = sup.get(f"/api/v1/claims/{c['id']}").json()
    # cap = min(1000/kg * 42 kg = 42000, 50000 per shipment, declared 60000) = 42000 (TEST policy values)
    assert detail["liability_cap"] == "42000.00" and detail["filed_within_deadline"] is True
    dup = sup.post("/api/v1/claims", json={"shipment_id": s["shipment_id"], "category": "loss", "description": "Again",
                                           "claimed_amount": "1", "currency": "INR", "requested_remedy": "refund"})
    assert dup.status_code == 409
    sup.post(f"/api/v1/claims/{c['id']}/propose", json={"amount": "60000", "rationale": "Full value"})
    r = mgr.post(f"/api/v1/claims/{c['id']}/decide", json={"decision": "approved", "amount": "60000", "reason": "ok fine"})
    assert r.status_code == 422 and "cap" in r.json()["error"]["message"]
    r = mgr.post(f"/api/v1/claims/{c['id']}/decide", json={"decision": "approved", "amount": "60000", "reason": "Exception approved by director",
                                                           "exceed_policy_cap": True})
    assert r.status_code == 200


class _FailingProvider(EmailProvider):
    name = "failing"

    def send(self, to, subject, body):
        return SendResult("failed", self.name, None, "SMTP 451 temporary failure")


def test_notification_failure_retries_and_never_claims_delivery(db, as_role, new_customer):
    c = new_customer()
    from app.models import Customer

    cust = db.get(Customer, c["id"])
    n = notification_service.enqueue_event(db, "delivered", cust, {"shipment_ref": "SHP-X"}, "shipment", cust.id, "t1")
    db.commit()
    assert n == 1
    assert notification_service.enqueue_event(db, "delivered", cust, {"shipment_ref": "SHP-X"}, "shipment", cust.id, "t1") == 0  # dedupe
    set_provider_override(_FailingProvider())
    try:
        notification_service.process_queue(db)
    finally:
        set_provider_override(None)
    row = db.execute(select(Notification).where(Notification.customer_id == cust.id, Notification.event == "delivered")).scalar_one()
    db.refresh(row)
    assert row.status == "queued" and row.attempts == 1 and row.next_attempt_at is not None and row.delivery_confirmed is False
    logs = db.execute(select(NotificationDeliveryLog).where(NotificationDeliveryLog.notification_id == row.id)).scalars().all()
    assert logs[0].outcome == "failed"
    # opted-out customers get nothing
    as_role("sales").patch(f"/api/v1/customers/{c['id']}", json={"version": c["version"], "email_opt_in": False})
    db.expire_all()
    cust = db.get(Customer, c["id"])
    assert notification_service.enqueue_event(db, "delivered", cust, {}, "shipment", cust.id, "t2") == 0


def test_public_tracking_limits_and_rate_limit(client, confirmed_shipment):
    s = confirmed_shipment()
    r = client.get(f"/api/v1/public/track/{s['tracking_number']}")
    body = r.json()
    assert r.status_code == 200
    assert set(body) <= {"tracking_number", "status", "status_code", "status_category", "origin", "destination", "estimated_delivery_from",
                         "estimated_delivery_to", "estimate_note", "delivered_at", "package_count", "events"}
    assert client.get("/api/v1/public/track/FWAAAAAAAAAA").status_code == 404
    codes = [client.get(f"/api/v1/public/track/FW{i:010d}").status_code for i in range(40)]
    assert 429 in codes


def test_public_enquiry_honeypot_and_validation(client):
    ok = {"contact_name": "Web Visitor", "email": "visitor@example.com", "origin_country": "IN", "origin_city": "Chennai",
          "destination_country": "LK", "destination_city": "Colombo"}
    r = client.post("/api/v1/public/enquiries", json=ok)
    assert r.status_code == 202 and r.json()["reference"].startswith("ENQ-")
    bot = client.post("/api/v1/public/enquiries", json={**ok, "website": "http://spam"})
    assert bot.status_code == 202 and "reference" not in bot.json()
    assert client.post("/api/v1/public/enquiries", json={**ok, "email": "not-an-email"}).status_code == 422


def test_assistant_read_only_and_permission_aware(as_role, confirmed_shipment):
    confirmed_shipment()
    r = as_role("ops").post("/api/v1/assistant/query", json={"question": "Which shipments to Colombo are delayed?"}).json()
    assert r["enabled"] and r["intent"] == "delayed" and "Colombo" in r["title"]
    r = as_role("ops").post("/api/v1/assistant/query", json={"question": "Which customers have overdue invoices?"}).json()
    assert "permission" in r["error"]
    assert as_role("driver").post("/api/v1/assistant/query", json={"question": "open claims"}).status_code == 403


def test_settings_change_is_validated_and_audited(as_role):
    admin = as_role("admin")
    assert admin.put("/api/v1/settings/credit_policy", json={"value": "explode"}).status_code == 422
    assert admin.put("/api/v1/settings/stale_tracking_hours", json={"value": 36}).status_code == 200
    logs = admin.get("/api/v1/audit-logs", params={"action": "settings.update"}).json()["items"]
    assert logs[0]["before"] is not None and logs[0]["after"] == {"value": 36}
    admin.put("/api/v1/settings/stale_tracking_hours", json={"value": 48})


def test_credit_hold_block_policy(as_role, new_customer, ref):
    from tests.conftest import party

    admin, fin, ops = as_role("admin"), as_role("finance"), as_role("ops")
    c = new_customer()
    fin.patch(f"/api/v1/customers/{c['id']}", json={"version": c["version"], "credit_hold": True, "credit_hold_reason": "Overdue"})
    admin.put("/api/v1/settings/credit_policy", json={"value": "block"})
    try:
        b = ops.post("/api/v1/bookings", json={
            "customer_id": c["id"], "sender": party("S", "Chennai", "IN"), "consignee": party("C", "Colombo", "LK"),
            "service_id": ref["service_id"], "shipping_term_id": ref["ddu_id"], "contents_description": "Books",
            "declared_value": "100", "declared_currency": "INR", "terms_acknowledged": True,
            "packages": [{"quantity": 1, "length_cm": 10, "width_cm": 10, "height_cm": 10, "weight_kg": 1}]}).json()
        r = ops.post(f"/api/v1/bookings/{b['id']}/confirm", json={})
        assert r.status_code == 409 and r.json()["error"]["code"] == "credit_hold"
        assert ops.post(f"/api/v1/bookings/{b['id']}/confirm", json={"override_credit": True}).status_code == 409  # ops lacks credit.manage
    finally:
        admin.put("/api/v1/settings/credit_policy", json={"value": "warn"})


def test_health_endpoints(client):
    assert client.get("/api/health/live").json() == {"status": "ok"}
    r = client.get("/api/health/ready").json()
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    import os
    head = ScriptDirectory.from_config(Config(os.path.join(os.path.dirname(os.path.dirname(__file__)), "alembic.ini"))).get_current_head()
    assert r["database"] == "ok" and r["migration"] == head  # running DB is at the latest migration
