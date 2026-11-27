"""End-to-end business scenario (spec §32 / §38): Chennai (Valasaravakkam) -> Colombo, home appliances ~42 kg, DDU."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from tests.conftest import party, unique_email

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def test_full_courier_lifecycle(as_role, portal, client, ref, db):
    sales, ops, fin, sup, mgr, admin = (as_role(r) for r in ("sales", "ops", "finance", "support", "manager", "admin"))

    # 1. Customer (the portal test customer already exists; use it so portal visibility can be checked)
    me = portal.get("/api/v1/portal/auth/me").json()
    cust_id = me["accounts"][0]["customer_id"]

    # 2. Enquiry
    lead = sales.post("/api/v1/leads", json={"customer_id": cust_id, "contact_name": "Ravi Kumar (test)", "origin_country": "IN",
                                             "origin_city": "Chennai", "destination_country": "LK", "destination_city": "Colombo",
                                             "parcel_type": "Home appliances", "approx_weight_kg": "42", "source": "phone"}).json()
    assert lead["reference"].startswith("ENQ-")

    # 3. Quotation (chargeable = max(42, 60*50*40/5000=24) = 42 kg; slab 10–50 @ 520/kg = 21840; fuel 12% = 2620.80)
    q = sales.post("/api/v1/quotations", json={
        "customer_id": cust_id, "lead_id": lead["id"], "origin_country": "IN", "origin_city": "Chennai", "origin_postal_code": "600087",
        "destination_country": "LK", "destination_city": "Colombo", "destination_postal_code": "00300", "service_id": ref["service_id"],
        "shipping_term_id": ref["ddu_id"], "contents_description": "Home appliances",
        "packages": [{"quantity": 1, "length_cm": 60, "width_cm": 50, "height_cm": 40, "weight_kg": 42}]})
    assert q.status_code == 201, q.text
    q = q.json()
    assert Decimal(q["chargeable_weight_kg"]) == Decimal("42.000")
    assert Decimal(q["base_charge"]) == Decimal("21840.00")
    assert Decimal(q["surcharge_total"]) == Decimal("2620.80")
    assert "internal_cost_estimate" not in q  # sales cannot see margin
    assert client.get(f"/api/v1/quotations/{q['id']}/pdf", headers=sales.h).headers["content-type"] == "application/pdf"

    # 4. Accept quotation (via portal after it is sent)
    sales.post(f"/api/v1/quotations/{q['id']}/submit")
    sales.post(f"/api/v1/quotations/{q['id']}/send")
    r = portal.post(f"/api/v1/portal/quotations/{q['id']}/respond", json={"accept": True})
    assert r.status_code == 200 and r.json()["status"] == "accepted"

    # 5. Booking (confirm -> shipment). Duplicate submission with same idempotency key returns same booking.
    body = {"customer_id": cust_id, "quotation_id": q["id"], "sender": party("Ravi Kumar (test)", "Chennai", "IN", "600087"),
            "consignee": party("Test Consignee Colombo", "Colombo", "LK", "00300"), "service_id": ref["service_id"],
            "shipping_term_id": ref["ddu_id"], "contents_description": "Home appliances (used, personal)", "declared_value": "60000",
            "declared_currency": "INR", "packages": [{"quantity": 1, "length_cm": 60, "width_cm": 50, "height_cm": 40, "weight_kg": 42}],
            "terms_acknowledged": True, "preferred_pickup_date": (date.today() + timedelta(days=1)).isoformat()}
    b1 = ops.post("/api/v1/bookings", json=body, headers={"Idempotency-Key": "e2e-booking-1"})
    b2 = ops.post("/api/v1/bookings", json=body, headers={"Idempotency-Key": "e2e-booking-1"})
    assert b1.status_code == 201 and b1.json()["id"] == b2.json()["id"]
    booking = b1.json()
    assert booking["status"] == "draft"
    conf = ops.post(f"/api/v1/bookings/{booking['id']}/confirm", json={})
    assert conf.status_code == 200, conf.text
    shipment_id = conf.json()["shipment"]["id"]
    tracking = conf.json()["shipment"]["tracking_number"]
    s = ops.get(f"/api/v1/shipments/{shipment_id}").json()
    assert s["current_status"] == "booking_confirmed" and s["shipping_term"]["duties_payer"] == "consignee"
    assert s["customs"]["status"] == "documents_pending"
    # a quotation cannot be converted twice
    again = ops.post("/api/v1/bookings", json=body)
    assert again.status_code == 409

    # 6. Pickup scheduled & completed
    pk = ops.post("/api/v1/pickups", json={"shipment_id": shipment_id, "scheduled_date": (date.today() + timedelta(days=1)).isoformat(),
                                           "window_start": "10:00", "window_end": "13:00"})
    assert pk.status_code == 201, pk.text
    drivers = ops.get("/api/v1/users/assignable", params={"permission": "tasks.field"}).json()
    driver_id = next(d["id"] for d in drivers if d["full_name"] == "Test Driver")
    p = ops.get(f"/api/v1/pickups/{pk.json()['id']}").json()
    r = ops.patch(f"/api/v1/pickups/{p['id']}", json={"version": p["version"], "assigned_user_id": driver_id})
    assert r.json()["status"] == "assigned"
    driver = as_role("driver")
    tasks = driver.get("/api/v1/tasks/my").json()
    mine = next(t for t in tasks["pickups"] if t["id"] == p["id"])
    r = driver.patch(f"/api/v1/pickups/{p['id']}", json={"version": mine["version"], "status": "collected", "collected_package_count": 1})
    assert r.status_code == 200, r.text
    assert ops.get(f"/api/v1/shipments/{shipment_id}").json()["current_status"] == "picked_up"
    assert driver.get("/api/v1/customers").status_code == 403  # field agent cannot browse customers

    # 7. International transit events
    for i, st in enumerate(["received_origin_facility", "dispatched", "in_transit", "arrived_destination_facility", "customs_clearance_required"]):
        r = ops.post(f"/api/v1/shipments/{shipment_id}/events", json={"status_code": st,
                                                                       "location": "Chennai, IN" if i < 3 else "Colombo, LK"})
        assert r.status_code == 201, r.text
        assert r.json()["current_status"] == st

    # 8. Missing customs documents flagged & fulfilled by customer via portal
    r = ops.post(f"/api/v1/shipments/{shipment_id}/document-requests", json={"document_type_code": "commercial_invoice", "message": "Please upload"})
    assert r.status_code == 201
    chk = ops.get(f"/api/v1/shipments/{shipment_id}/customs").json()
    assert any(c["document_type_code"] == "commercial_invoice" and c["status"] == "missing" for c in chk["checklist"])
    ps = portal.get(f"/api/v1/portal/shipments/{shipment_id}").json()
    assert ps["document_requests"][0]["document_type_code"] == "commercial_invoice"
    up = portal.post(f"/api/v1/portal/shipments/{shipment_id}/documents", files={"file": ("invoice.pdf", PDF, "application/pdf")},
                     data={"document_type_code": "commercial_invoice"})
    assert up.status_code == 201, up.text
    assert portal.get(f"/api/v1/portal/shipments/{shipment_id}").json()["document_requests"] == []

    # 9. Customs: estimate recorded (labelled estimate), then cleared
    cr = ops.get(f"/api/v1/shipments/{shipment_id}/customs").json()["record"]
    r = ops.patch(f"/api/v1/shipments/{shipment_id}/customs", json={"version": cr["version"], "estimated_duties": "4500", "estimated_taxes": "1200",
                                                                    "estimate_currency": "LKR"})
    assert r.status_code == 422  # source of estimate is required
    r = ops.patch(f"/api/v1/shipments/{shipment_id}/customs", json={"version": cr["version"], "estimated_duties": "4500", "estimated_taxes": "1200",
                                                                    "estimate_currency": "LKR", "estimate_source": "Broker email (test)"})
    assert r.status_code == 200, r.text
    r = ops.patch(f"/api/v1/shipments/{shipment_id}/customs", json={"version": r.json()["version"], "status": "cleared"})
    assert r.status_code == 200
    assert ops.get(f"/api/v1/shipments/{shipment_id}").json()["current_status"] == "customs_cleared"
    assert "Estimate only" in portal.get(f"/api/v1/portal/shipments/{shipment_id}").json()["customs"]["estimate_note"]

    # 10. Out for delivery
    ops.post(f"/api/v1/shipments/{shipment_id}/events", json={"status_code": "out_for_delivery", "location": "Colombo, LK"})
    # delivered cannot be set via a generic manual event (needs POD)
    r = ops.post(f"/api/v1/shipments/{shipment_id}/events", json={"status_code": "delivered"})
    assert r.status_code == 422

    # 11. Proof of delivery
    photo = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    doc = ops.post("/api/v1/documents", files={"file": ("pod.png", photo, "image/png")},
                   data={"document_type_code": "proof_of_delivery", "shipment_id": shipment_id})
    assert doc.status_code == 201, doc.text
    r = ops.post(f"/api/v1/shipments/{shipment_id}/delivery-attempts", json={"result": "delivered", "recipient_name": "Test Consignee",
                                                                              "photo_document_id": doc.json()["id"]})
    assert r.status_code == 201 and r.json()["current_status"] == "delivered"

    # 12. Invoice from the shipment's accepted quotation
    inv = fin.post("/api/v1/invoices/from-shipments", json={"customer_id": cust_id, "shipment_ids": [shipment_id]})
    assert inv.status_code == 201, inv.text
    inv = inv.json()
    assert inv["status"] == "draft" and inv["number"] is None
    # created invoice != payment received
    issued = fin.post(f"/api/v1/invoices/{inv['id']}/issue", json={}).json()
    assert issued["status"] == "issued" and issued["number"].startswith("INV-")
    total = Decimal(issued["total"])
    assert Decimal(issued["balance"]) == total and Decimal(issued["amount_paid"]) == 0

    # 13. Partial payment, then settlement
    part = (total / 2).quantize(Decimal("0.01"))
    p1 = fin.post("/api/v1/payments", json={"customer_id": cust_id, "received_on": date.today().isoformat(), "amount": str(part),
                                            "currency": "INR", "method": "bank_transfer", "allocations": [{"invoice_id": inv["id"], "amount": str(part)}]})
    assert p1.status_code == 201, p1.text
    assert fin.get(f"/api/v1/invoices/{inv['id']}").json()["status"] == "partially_paid"
    rest = total - part
    over = fin.post("/api/v1/payments", json={"customer_id": cust_id, "received_on": date.today().isoformat(), "amount": str(rest + 100),
                                              "currency": "INR", "method": "upi", "allocations": [{"invoice_id": inv["id"], "amount": str(rest + 100)}]})
    assert over.status_code == 422  # cannot allocate more than the balance
    p2 = fin.post("/api/v1/payments", json={"customer_id": cust_id, "received_on": date.today().isoformat(), "amount": str(rest),
                                            "currency": "INR", "method": "upi", "allocations": [{"invoice_id": inv["id"], "amount": str(rest)}]})
    assert p2.status_code == 201
    final = fin.get(f"/api/v1/invoices/{inv['id']}").json()
    assert final["status"] == "paid" and Decimal(final["balance"]) == 0

    # 14. Close shipment
    r = ops.post(f"/api/v1/shipments/{shipment_id}/close")
    assert r.status_code == 200

    # 15. Support ticket from portal, staff reply + internal note, resolve
    t = portal.post("/api/v1/portal/tickets", json={"customer_id": cust_id, "shipment_id": shipment_id, "category": "tracking_enquiry",
                                                    "subject": "Where is my parcel?", "description": "Please confirm delivery"}).json()
    sup.post(f"/api/v1/tickets/{t['id']}/messages", json={"body": "INTERNAL: check POD", "is_internal": True})
    sup.post(f"/api/v1/tickets/{t['id']}/messages", json={"body": "It was delivered today.", "is_internal": False})
    pt = portal.get(f"/api/v1/portal/tickets/{t['id']}").json()
    assert [m["body"] for m in pt["messages"]] == ["It was delivered today."]
    tk = sup.get(f"/api/v1/tickets/{t['id']}").json()
    assert sup.patch(f"/api/v1/tickets/{t['id']}", json={"version": tk["version"], "status": "resolved"}).status_code == 422
    assert sup.patch(f"/api/v1/tickets/{t['id']}", json={"version": tk["version"], "status": "resolved",
                                                         "resolution": "Confirmed delivered"}).status_code == 200

    # 16. Claim: submitted by customer, proposed by support, approved by manager (not the proposer)
    c = portal.post("/api/v1/portal/claims", json={"shipment_id": shipment_id, "category": "damage", "description": "Mixer arrived with cracked lid",
                                                   "claimed_amount": "3000", "currency": "INR", "requested_remedy": "compensation"})
    assert c.status_code == 201, c.text
    c = c.json()
    assert sup.post(f"/api/v1/claims/{c['id']}/propose", json={"amount": "2500", "rationale": "Photos confirm damage"}).status_code == 200
    assert sup.post(f"/api/v1/claims/{c['id']}/decide", json={"decision": "approved", "amount": "2500", "reason": "x"}).status_code == 403
    d = mgr.post(f"/api/v1/claims/{c['id']}/decide", json={"decision": "approved", "amount": "2500", "reason": "Damage confirmed"})
    assert d.status_code == 200 and d.json()["status"] == "partially_approved"
    assert fin.post(f"/api/v1/claims/{c['id']}/mark-paid", json={"payment_reference": "NEFT-TEST-1"}).status_code == 200
    pc = portal.get(f"/api/v1/portal/claims/{c['id']}").json()
    assert pc["status"] == "paid" and "investigation_notes" not in pc and "proposed_amount" not in pc

    # 17. Customer sees only authorised info
    ps = portal.get(f"/api/v1/portal/shipments/{shipment_id}").json()
    assert "internal_notes" not in ps and "profitability" not in ps
    assert all("internal_note" not in e for e in ps["events"])
    assert ps["proof_of_delivery"]["recipient_name"] == "Test Consignee"
    pub = client.get(f"/api/v1/public/track/{tracking}").json()
    assert pub["status"] == "Delivered" and "consignee" not in pub and "declared_value" not in pub

    # 18. Unauthorized employees cannot access restricted records
    assert sales.get(f"/api/v1/invoices/{inv['id']}").status_code == 403
    assert sup.get(f"/api/v1/shipments/{shipment_id}/costs").status_code == 403
    assert as_role("driver").get(f"/api/v1/shipments/{shipment_id}").status_code == 403

    # Profitability reports missing data honestly (no carrier cost recorded yet -> no margin)
    prof = fin.get(f"/api/v1/shipments/{shipment_id}/costs").json()["profitability"]
    assert prof["contribution_margin"] is None and "carrier cost not recorded" in prof["missing_data"]
    fin.post(f"/api/v1/shipments/{shipment_id}/costs", json={"cost_type": "carrier", "amount": "14000", "currency": "INR",
                                                             "incurred_on": date.today().isoformat()})
    prof = fin.get(f"/api/v1/shipments/{shipment_id}/costs").json()["profitability"]
    assert prof["contribution_margin"]["currency"] == "INR"

    # Management dashboard comes from real data
    dash = mgr.get("/api/v1/dashboard/management").json()
    assert dash["delivered"] >= 1 and "INR" in dash["invoiced_revenue"]

    # Audit trail recorded key events
    logs = admin.get("/api/v1/audit-logs", params={"entity_type": "shipment", "entity_id": shipment_id, "page_size": 200}).json()["items"]
    actions = {l["action"] for l in logs}
    assert {"shipment.status_changed", "customs.updated", "delivery.recorded", "shipment.closed"} <= actions
    _ = (unique_email, db)
