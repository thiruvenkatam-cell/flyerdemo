"""Test configuration. Runs against a real PostgreSQL test database (TEST_DATABASE_URL),
built from the Alembic migrations so migrations are exercised on every run."""
from __future__ import annotations

import os
import tempfile
import uuid

os.environ.setdefault("TEST_DATABASE_URL", "postgresql+psycopg://flyer:flyer_dev_only@127.0.0.1:54329/flyer_test")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ["APP_ENV"] = "test"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["STORAGE_LOCAL_PATH"] = tempfile.mkdtemp(prefix="flyer-test-storage-")
os.environ["CARRIER_FIXTURE_ADAPTER_ENABLED"] = "true"
os.environ["AI_ASSISTANT_ENABLED"] = "true"
os.environ["EMAIL_PROVIDER"] = "console"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["REDIS_URL"] = ""

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.db import SessionLocal, engine  # noqa: E402
from app.core.ratelimit import reset_rate_limits  # noqa: E402

PASSWORD = "FlyerDev#2026!"
BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="session", autouse=True)
def database():
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "alembic"))
    command.upgrade(cfg, "head")
    from app.cli.dev_seed import seed

    with SessionLocal() as db:
        seed(db)
    yield


@pytest.fixture(autouse=True)
def _reset_limits():
    reset_rate_limits()
    yield


@pytest.fixture()
def db():
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture(scope="session")
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


def _login(client, email: str, password: str = PASSWORD, portal: bool = False) -> dict:
    url = "/api/v1/portal/auth/login" if portal else "/api/v1/auth/login"
    r = client.post(url, json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


class Api:
    """Thin helper around TestClient with bearer auth (no cookies → no CSRF needed)."""

    def __init__(self, client: TestClient, headers: dict):
        self.c, self.h = client, headers

    def get(self, url, **kw):
        return self.c.get(url, headers={**self.h, **kw.pop("headers", {})}, **kw)

    def post(self, url, **kw):
        return self.c.post(url, headers={**self.h, **kw.pop("headers", {})}, **kw)

    def put(self, url, **kw):
        return self.c.put(url, headers={**self.h, **kw.pop("headers", {})}, **kw)

    def patch(self, url, **kw):
        return self.c.patch(url, headers={**self.h, **kw.pop("headers", {})}, **kw)

    def delete(self, url, **kw):
        return self.c.delete(url, headers={**self.h, **kw.pop("headers", {})}, **kw)


@pytest.fixture(scope="session")
def as_role(client):
    cache: dict[str, Api] = {}

    def _get(role: str) -> Api:
        if role not in cache:
            email = {"admin": "admin@dev.example.com", "manager": "manager@dev.example.com", "sales": "sales@dev.example.com", "ops": "ops@dev.example.com",
                     "finance": "finance@dev.example.com", "support": "support@dev.example.com", "driver": "driver@dev.example.com"}[role]
            reset_rate_limits()
            cache[role] = Api(client, _login(client, email))
        return cache[role]

    return _get


@pytest.fixture(scope="session")
def portal(client):
    reset_rate_limits()
    return Api(client, _login(client, "ravi.portal@example.com", portal=True))


@pytest.fixture(scope="session")
def ref(as_role):
    r = as_role("admin").get("/api/v1/reference").json()
    return {
        "service_id": next(s["id"] for s in r["services"] if s["code"] == "INTL_EXPRESS"),
        "ddu_id": next(t["id"] for t in r["shipping_terms"] if t["code"] == "DDU"),
        "carrier_id": next(c["id"] for c in r["carriers"] if c["code"] == "TEST_CARRIER"),
    }


def unique_email(prefix: str = "t") -> str:
    return f"{prefix}.{uuid.uuid4().hex[:10]}@example.com"


def party(name: str, city: str, country: str, postal: str = "00100") -> dict:
    return {"name": name, "phone": "+94 70000 0000" if country == "LK" else "+91 90000 00009", "email": None,
            "address": {"line1": "1 Test Road", "city": city, "postal_code": postal, "country_code": country}}


@pytest.fixture()
def new_customer(as_role):
    def _make(name: str | None = None) -> dict:
        r = as_role("sales").post("/api/v1/customers", json={
            "customer_type": "individual", "display_name": name or f"TEST Customer {uuid.uuid4().hex[:6]}",
            "email": unique_email("cust"), "phone": f"+91 9{uuid.uuid4().int % 10**9:09d}", "country_code": "IN",
            "preferred_currency": "INR"})
        assert r.status_code == 201, r.text
        return r.json()
    return _make


@pytest.fixture()
def confirmed_shipment(as_role, new_customer, ref):
    """Customer -> accepted quote -> confirmed booking -> shipment. Returns dict of ids."""
    def _make(customer: dict | None = None) -> dict:
        cust = customer or new_customer()
        sales, ops = as_role("sales"), as_role("ops")
        q = sales.post("/api/v1/quotations", json={
            "customer_id": cust["id"], "origin_country": "IN", "origin_city": "Chennai", "destination_country": "LK",
            "destination_city": "Colombo", "service_id": ref["service_id"], "shipping_term_id": ref["ddu_id"],
            "packages": [{"quantity": 1, "length_cm": 60, "width_cm": 50, "height_cm": 40, "weight_kg": 42}]}).json()
        assert sales.post(f"/api/v1/quotations/{q['id']}/submit").json()["status"] == "approved"
        assert sales.post(f"/api/v1/quotations/{q['id']}/send").json()["status"] == "sent"
        assert sales.post(f"/api/v1/quotations/{q['id']}/respond", json={"accept": True, "responded_by": "Phone"}).json()["status"] == "accepted"
        b = ops.post("/api/v1/bookings", json={
            "customer_id": cust["id"], "quotation_id": q["id"], "sender": party("Test Sender", "Chennai", "IN", "600087"),
            "consignee": party("Test Consignee", "Colombo", "LK", "00300"), "service_id": ref["service_id"],
            "shipping_term_id": ref["ddu_id"], "contents_description": "Home appliances (test)", "declared_value": "60000",
            "declared_currency": "INR", "packages": [{"quantity": 1, "length_cm": 60, "width_cm": 50, "height_cm": 40, "weight_kg": 42}],
            "terms_acknowledged": True, "confirm": True})
        assert b.status_code == 201, b.text
        b = b.json()
        return {"customer": cust, "quotation": q, "booking": b, "shipment_id": b["shipment"]["id"],
                "tracking_number": b["shipment"]["tracking_number"]}
    return _make
