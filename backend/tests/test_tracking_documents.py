"""Tracking events, carrier sync, exceptions and document validation."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select

from app.models import Shipment, ShipmentEvent, ShipmentException

FIXTURES = Path(__file__).parent / "fixtures" / "carrier"


def _events(db, sid):
    return db.execute(select(ShipmentEvent).where(ShipmentEvent.shipment_id == sid)).scalars().all()


def test_duplicate_manual_event_is_idempotent(as_role, confirmed_shipment, db):
    s = confirmed_shipment()
    when = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    body = {"status_code": "picked_up", "event_time": when, "location": "Chennai, IN"}
    r1 = as_role("ops").post(f"/api/v1/shipments/{s['shipment_id']}/events", json=body).json()
    r2 = as_role("ops").post(f"/api/v1/shipments/{s['shipment_id']}/events", json=body).json()
    assert r1["created"] is True and r2["created"] is False and r1["id"] == r2["id"]


def test_out_of_order_event_does_not_regress_status(as_role, confirmed_shipment):
    s = confirmed_shipment()
    ops = as_role("ops")
    t0 = datetime.fromisoformat(ops.get(f"/api/v1/shipments/{s['shipment_id']}/events").json()[0]["event_time"])
    ops.post(f"/api/v1/shipments/{s['shipment_id']}/events", json={"status_code": "in_transit", "event_time": (t0 + timedelta(minutes=2)).isoformat()})
    ops.post(f"/api/v1/shipments/{s['shipment_id']}/events", json={"status_code": "picked_up", "event_time": (t0 + timedelta(minutes=1)).isoformat()})
    sh = ops.get(f"/api/v1/shipments/{s['shipment_id']}").json()
    assert sh["current_status"] == "in_transit"
    assert len(ops.get(f"/api/v1/shipments/{s['shipment_id']}/events").json()) >= 3  # history keeps both


def test_terminal_status_requires_override(as_role, confirmed_shipment):
    s = confirmed_shipment()
    ops, admin = as_role("ops"), as_role("admin")
    assert as_role("ops").post(f"/api/v1/bookings/{s['booking']['id']}/cancel", json={"reason": "Customer changed mind"}).status_code == 200
    r = ops.post(f"/api/v1/shipments/{s['shipment_id']}/events", json={"status_code": "in_transit"})
    assert r.status_code == 409
    r = admin.post(f"/api/v1/shipments/{s['shipment_id']}/events", json={"status_code": "in_transit", "force": True})
    assert r.status_code == 422  # note required
    r = admin.post(f"/api/v1/shipments/{s['shipment_id']}/events", json={"status_code": "in_transit", "force": True,
                                                                          "internal_note": "Cancelled in error"})
    assert r.status_code == 201


def test_future_event_rejected(as_role, confirmed_shipment):
    s = confirmed_shipment()
    r = as_role("ops").post(f"/api/v1/shipments/{s['shipment_id']}/events",
                            json={"status_code": "in_transit", "event_time": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()})
    assert r.status_code == 422


def test_carrier_fixture_sync_dedupes_and_flags_errors(as_role, confirmed_shipment, ref, db):
    s = confirmed_shipment()
    ops, admin = as_role("ops"), as_role("admin")
    FIXTURES.mkdir(parents=True, exist_ok=True)
    tn = "TESTTRK" + s["shipment_id"][:8].upper()
    base = datetime.now(timezone.utc)
    (FIXTURES / f"{tn}.json").write_text(json.dumps({"events": [
        {"id": "e1", "code": "PU", "time": base.isoformat(), "location": "Chennai, IN"},
        {"id": "e2", "code": "DP", "time": (base + timedelta(seconds=1)).isoformat(), "location": "Chennai, IN"},
        {"id": "e3", "code": "ZZ", "time": (base + timedelta(seconds=2)).isoformat(), "description": "Unknown carrier code"},
    ]}))
    sh = ops.get(f"/api/v1/shipments/{s['shipment_id']}").json()
    ops.patch(f"/api/v1/shipments/{s['shipment_id']}", json={"version": sh["version"], "carrier_id": ref["carrier_id"],
                                                             "carrier_tracking_number": tn})
    r1 = admin.post(f"/api/v1/carriers/{ref['carrier_id']}/sync/{s['shipment_id']}").json()
    r2 = admin.post(f"/api/v1/carriers/{ref['carrier_id']}/sync/{s['shipment_id']}").json()
    assert r1["created"] == 3 and r1["unmapped"] == 1 and r2["created"] == 0 and r2["duplicates"] == 3
    assert ops.get(f"/api/v1/shipments/{s['shipment_id']}").json()["current_status"] == "dispatched"
    # failure -> carrier_api_failure exception, never fabricated events
    (FIXTURES / f"{tn}.json").write_text(json.dumps({"error": "HTTP 503 from carrier", "events": []}))
    r3 = admin.post(f"/api/v1/carriers/{ref['carrier_id']}/sync/{s['shipment_id']}").json()
    assert r3["error"]
    ex = db.execute(select(ShipmentException).where(ShipmentException.shipment_id == s["shipment_id"],
                                                    ShipmentException.kind == "carrier_api_failure")).scalars().all()
    assert len(ex) == 1 and ex[0].status == "open"
    (FIXTURES / f"{tn}.json").unlink()


def test_exception_scan_detects_stale_and_eta(as_role, confirmed_shipment, db):
    s = confirmed_shipment()
    ops = as_role("ops")
    ops.post(f"/api/v1/shipments/{s['shipment_id']}/events", json={"status_code": "in_transit"})
    sh = db.get(Shipment, s["shipment_id"])
    db.refresh(sh)
    sh.last_event_at = datetime.now(timezone.utc) - timedelta(days=5)  # simulate silence from the carrier
    sh.estimated_delivery_to = (datetime.now(timezone.utc) - timedelta(days=2)).date()
    db.commit()
    first = ops.post("/api/v1/exceptions/scan").json()
    second = ops.post("/api/v1/exceptions/scan").json()
    assert first["stale_tracking"] >= 1 and first["eta_exceeded"] >= 1
    kinds = {e["kind"] for e in ops.get("/api/v1/exceptions", params={"page_size": 200}).json()["items"] if e["shipment_id"] == s["shipment_id"]}
    assert {"stale_tracking", "eta_exceeded"} <= kinds
    assert second["stale_tracking"] == 0  # no duplicate open exceptions
    # resolving requires a note
    ex = next(e for e in ops.get("/api/v1/exceptions", params={"page_size": 200}).json()["items"]
              if e["shipment_id"] == s["shipment_id"] and e["kind"] == "eta_exceeded")
    assert ops.patch(f"/api/v1/exceptions/{ex['id']}", json={"status": "resolved"}).status_code == 422
    assert ops.patch(f"/api/v1/exceptions/{ex['id']}", json={"status": "resolved", "resolution_note": "Customer informed"}).status_code == 200


def test_upload_validation(as_role, confirmed_shipment):
    s = confirmed_shipment()
    ops = as_role("ops")
    url = "/api/v1/documents"
    data = {"document_type_code": "commercial_invoice", "shipment_id": s["shipment_id"]}
    assert ops.post(url, files={"file": ("x.exe", b"MZ\x90\x00binary", "application/pdf")}, data=data).status_code == 422
    assert ops.post(url, files={"file": ("x.png", b"%PDF-1.4\n%%EOF", "image/png")}, data=data).status_code == 422  # ext mismatch
    assert ops.post(url, files={"file": ("x.pdf", b"%PDF-1.4 /JavaScript (app.alert(1))", "application/pdf")}, data=data).status_code == 422
    assert ops.post(url, files={"file": ("../../etc/passwd.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")}, data=data).status_code == 201
    docs = ops.get(url, params={"shipment_id": s["shipment_id"]}).json()
    assert all("/" not in d["original_filename"] and "storage_key" not in d for d in docs)


def test_sensitive_documents_restricted(as_role, confirmed_shipment):
    s = confirmed_shipment()
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    d = as_role("ops").post("/api/v1/documents", files={"file": ("sig.png", png, "image/png")},
                            data={"document_type_code": "delivery_signature", "shipment_id": s["shipment_id"]}).json()
    assert as_role("sales").get(f"/api/v1/documents/{d['id']}/download").status_code == 404
    assert all(x["id"] != d["id"] for x in as_role("sales").get("/api/v1/documents", params={"shipment_id": s["shipment_id"]}).json())
    r = as_role("ops").get(f"/api/v1/documents/{d['id']}/download")
    assert r.status_code == 200 and r.content == png and "attachment" in r.headers["content-disposition"]


def test_document_versioning(as_role, confirmed_shipment):
    s = confirmed_shipment()
    ops = as_role("ops")
    data = {"document_type_code": "packing_list", "shipment_id": s["shipment_id"]}
    v1 = ops.post("/api/v1/documents", files={"file": ("pl.pdf", b"%PDF-1.4 v1\n%%EOF", "application/pdf")}, data=data).json()
    v2 = ops.post("/api/v1/documents", files={"file": ("pl.pdf", b"%PDF-1.4 v2\n%%EOF", "application/pdf")},
                  data={**data, "supersedes_id": v1["id"]}).json()
    assert v2["version_no"] == 2
    current = ops.get("/api/v1/documents", params={"shipment_id": s["shipment_id"]}).json()
    assert [d["id"] for d in current if d["document_type_code"] == "packing_list"] == [v2["id"]]
    hist = ops.get("/api/v1/documents", params={"shipment_id": s["shipment_id"], "include_history": True}).json()
    assert {v1["id"], v2["id"]} <= {d["id"] for d in hist}
