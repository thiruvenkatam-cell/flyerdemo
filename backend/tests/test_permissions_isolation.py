"""Permission matrix and customer-tenant isolation."""
from __future__ import annotations

import pytest

from app.core.permissions import DEFAULT_ROLES, PERMISSIONS
from tests.conftest import party, unique_email

PDF = b"%PDF-1.4\n%%EOF"

# (role, method, url, expected) — expected is the status when the role lacks/has access
MATRIX = [
    ("driver", "get", "/api/v1/customers", 403),
    ("driver", "get", "/api/v1/shipments", 403),
    ("driver", "get", "/api/v1/invoices", 403),
    ("driver", "get", "/api/v1/tasks/my", 200),
    ("sales", "get", "/api/v1/invoices", 403),
    ("sales", "get", "/api/v1/payments", 403),
    ("sales", "get", "/api/v1/audit-logs", 403),
    ("sales", "get", "/api/v1/customers", 200),
    ("ops", "get", "/api/v1/invoices", 403),
    ("ops", "get", "/api/v1/users", 403),
    ("ops", "get", "/api/v1/exceptions", 200),
    ("support", "get", "/api/v1/dashboard/finance", 403),
    ("support", "get", "/api/v1/tickets", 200),
    ("finance", "get", "/api/v1/leads", 403),
    ("finance", "get", "/api/v1/invoices", 200),
    ("manager", "get", "/api/v1/dashboard/management", 200),
    ("manager", "get", "/api/v1/settings", 200),
    ("manager", "put", "/api/v1/settings/stale_tracking_hours", 403),
    ("admin", "get", "/api/v1/audit-logs", 200),
]


@pytest.mark.parametrize("role,method,url,expected", MATRIX)
def test_permission_matrix(as_role, role, method, url, expected):
    api = as_role(role)
    r = getattr(api, method)(url, **({"json": {"value": 1}} if method == "put" else {}))
    assert r.status_code == expected, (role, url, r.text[:200])


def test_role_catalogue_is_consistent():
    for code, (_, _, perms) in DEFAULT_ROLES.items():
        assert perms <= set(PERMISSIONS), code
    assert DEFAULT_ROLES["field_agent"][2] == {"tasks.field"}


def test_sensitive_customer_fields_hidden(as_role, new_customer):
    c = new_customer()
    assert "credit_limit" not in as_role("sales").get(f"/api/v1/customers/{c['id']}").json()
    assert "credit_limit" in as_role("finance").get(f"/api/v1/customers/{c['id']}").json()
    r = as_role("sales").patch(f"/api/v1/customers/{c['id']}", json={"version": c["version"], "credit_limit": "100000"})
    assert r.status_code == 422


def test_customer_duplicate_detection_and_optimistic_lock(as_role, new_customer):
    c = new_customer()
    r = as_role("sales").post("/api/v1/customers", json={"customer_type": "individual", "display_name": "Someone Else", "email": c["email"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "possible_duplicate"
    ok = as_role("sales").patch(f"/api/v1/customers/{c['id']}", json={"version": c["version"], "category": "vip"})
    assert ok.status_code == 200
    stale = as_role("sales").patch(f"/api/v1/customers/{c['id']}", json={"version": c["version"], "category": "other"})
    assert stale.status_code == 409


def test_lead_conversion_does_not_duplicate_customer(as_role, new_customer):
    existing = new_customer()
    sales = as_role("sales")
    lead = sales.post("/api/v1/leads", json={"contact_name": "Dup Lead", "email": existing["email"]}).json()
    detail = sales.get(f"/api/v1/leads/{lead['id']}").json()
    assert detail["possible_duplicates"][0]["id"] == existing["id"]
    assert sales.post(f"/api/v1/leads/{lead['id']}/convert", json={}).status_code == 409
    r = sales.post(f"/api/v1/leads/{lead['id']}/convert", json={"existing_customer_id": existing["id"]})
    assert r.status_code == 200 and r.json() == {"customer_id": existing["id"], "created": False}


def test_portal_cannot_see_other_customers(as_role, portal, confirmed_shipment, new_customer, client):
    other = confirmed_shipment(new_customer())  # belongs to a customer the portal user is NOT a member of
    sid = other["shipment_id"]
    assert portal.get(f"/api/v1/portal/shipments/{sid}").status_code == 404
    ids = [s["id"] for s in portal.get("/api/v1/portal/shipments", params={"page_size": 200}).json()["items"]]
    assert sid not in ids
    assert portal.get("/api/v1/portal/shipments", params={"customer_id": other["customer"]["id"]}).status_code == 404
    assert portal.post("/api/v1/portal/tickets", json={"customer_id": other["customer"]["id"], "category": "other",
                                                       "subject": "hack", "description": "attempt"}).status_code == 404
    assert portal.post("/api/v1/portal/claims", json={"shipment_id": sid, "category": "loss", "description": "not mine at all",
                                                      "claimed_amount": "1", "currency": "INR", "requested_remedy": "refund"}).status_code == 404
    up = portal.post(f"/api/v1/portal/shipments/{sid}/documents", files={"file": ("a.pdf", PDF, "application/pdf")},
                     data={"document_type_code": "commercial_invoice"})
    assert up.status_code == 404
    # documents of another customer cannot be downloaded even by guessing the id
    d = as_role("ops").post("/api/v1/documents", files={"file": ("x.pdf", PDF, "application/pdf")},
                            data={"document_type_code": "commercial_invoice", "shipment_id": sid, "customer_visible": "true"}).json()
    assert portal.get(f"/api/v1/portal/documents/{d['id']}/download").status_code == 404
    # booking for another customer is refused
    me_cust = portal.get("/api/v1/portal/auth/me").json()["accounts"][0]["customer_id"]
    body = {"customer_id": other["customer"]["id"], "sender": party("A", "Chennai", "IN"), "consignee": party("B", "Colombo", "LK"),
            "service_id": other["booking"]["service_id"], "contents_description": "Books", "declared_value": "100", "declared_currency": "INR",
            "packages": [{"quantity": 1, "length_cm": 10, "width_cm": 10, "height_cm": 10, "weight_kg": 1}], "terms_acknowledged": True}
    assert portal.post("/api/v1/portal/bookings", json=body).status_code == 404
    body["customer_id"] = me_cust
    r = portal.post("/api/v1/portal/bookings", json=body)
    assert r.status_code == 201 and r.json()["status"] == "requested"


def test_portal_invite_flow(as_role, new_customer, client, db):
    import re

    from sqlalchemy import select

    from app.models import Notification

    c = new_customer()
    email = unique_email("invitee")
    assert as_role("support").post(f"/api/v1/customers/{c['id']}/portal-invitations", json={"email": email, "full_name": "Inv"}).status_code == 403
    assert as_role("sales").post(f"/api/v1/customers/{c['id']}/portal-invitations", json={"email": email, "full_name": "Inv"}).status_code == 201
    n = db.execute(select(Notification).where(Notification.recipient == email)).scalars().first()
    token = re.search(r"token=([\w\-]+)", n.body).group(1)
    assert client.post("/api/v1/portal/auth/accept-invite", json={"token": token, "password": "Strong#Invite2026"}).status_code == 200
    assert client.post("/api/v1/portal/auth/accept-invite", json={"token": token, "password": "Strong#Invite2026"}).status_code == 422
    r = client.post("/api/v1/portal/auth/login", json={"email": email, "password": "Strong#Invite2026"})
    assert r.status_code == 200 and r.json()["user"]["accounts"][0]["customer_id"] == c["id"]
    # invoices not visible to a member without invoice permission
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/v1/portal/invoices", headers=h).status_code == 403


def test_field_agent_only_sees_own_tasks(as_role, confirmed_shipment):
    s = confirmed_shipment()
    from datetime import date, timedelta

    pk = as_role("ops").post("/api/v1/pickups", json={"shipment_id": s["shipment_id"], "scheduled_date": (date.today() + timedelta(days=1)).isoformat()}).json()
    driver = as_role("driver")
    assert all(t["id"] != pk["id"] for t in driver.get("/api/v1/tasks/my").json()["pickups"])
    assert driver.get(f"/api/v1/pickups/{pk['id']}").status_code == 404
    assert driver.patch(f"/api/v1/pickups/{pk['id']}", json={"version": 1, "status": "collected"}).status_code == 404


def test_exports_require_permission_and_are_audited(as_role):
    assert as_role("ops").get("/api/v1/reports/shipments", params={"format": "csv"}).status_code == 403
    assert as_role("ops").get("/api/v1/reports/shipments").status_code == 200
    r = as_role("finance").get("/api/v1/reports/invoices", params={"format": "csv"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert as_role("finance").get("/api/v1/reports/shipments").status_code == 403  # finance lacks reports.operations
    logs = as_role("admin").get("/api/v1/audit-logs", params={"action": "report.exported"}).json()
    assert logs["total"] >= 1


def test_csv_formula_injection_neutralised(as_role):
    from app.api.v1._util import _csv_safe

    assert _csv_safe("=HYPERLINK(1)") == "'=HYPERLINK(1)" and _csv_safe("normal") == "normal"


def test_portal_reference_exposes_no_internal_data(portal, client):
    r = portal.get("/api/v1/portal/reference").json()
    assert r["countries"] and r["services"] and r["shipping_terms"]
    assert r["carriers"] == [] and "rate_cards" not in r
    assert all(set(s) <= {"id", "code", "name", "is_active", "description"} for s in r["services"])
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).get("/api/v1/portal/reference").status_code == 401  # fresh client: no cookies
