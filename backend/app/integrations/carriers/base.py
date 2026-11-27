"""Provider-independent carrier integration interface.

To add a carrier: implement CarrierAdapter, register it in ADAPTERS, configure
credentials via environment variables, add status mappings in
carrier_tracking_mappings. No shipment-service code changes are required.

Only adapters backed by an official API with valid credentials may be used in
production. The FixtureAdapter is a clearly-labelled development aid that reads
documented test fixtures — it never fabricates live tracking data and refuses to
run in production.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.core.config import get_settings


@dataclass
class CarrierEvent:
    external_event_id: str | None
    external_status_code: str
    event_time: datetime
    location: str | None
    description: str | None


class CarrierError(Exception):
    def __init__(self, message: str, retryable: bool = True, rate_limited: bool = False):
        super().__init__(message)
        self.retryable = retryable
        self.rate_limited = rate_limited


class CarrierAdapter:
    code = "base"
    supports_polling = False
    supports_webhooks = False
    label = ""

    def is_configured(self) -> bool:
        return False

    def fetch_events(self, tracking_number: str) -> list[CarrierEvent]:  # pragma: no cover
        raise NotImplementedError


class ManualAdapter(CarrierAdapter):
    code = "manual"
    label = "Manual updates only (no API integration)"


class FixtureAdapter(CarrierAdapter):
    """DEVELOPMENT/TEST ONLY. Reads events from tests/fixtures/carrier/<tracking>.json."""

    code = "fixture"
    supports_polling = True
    label = "Test fixtures (development only — not live data)"
    fixture_dir = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "carrier"

    def is_configured(self) -> bool:
        s = get_settings()
        return s.carrier_fixture_adapter_enabled and not s.is_production

    def fetch_events(self, tracking_number: str) -> list[CarrierEvent]:
        if not self.is_configured():
            raise CarrierError("Fixture adapter disabled", retryable=False)
        safe = "".join(c for c in tracking_number if c.isalnum())
        path = self.fixture_dir / f"{safe}.json"
        if not path.exists():
            raise CarrierError(f"No fixture for {safe}", retryable=False)
        data = json.loads(path.read_text())
        if data.get("error"):
            raise CarrierError(data["error"], retryable=True, rate_limited=data.get("rate_limited", False))
        return [CarrierEvent(e.get("id"), e["code"], datetime.fromisoformat(e["time"]), e.get("location"), e.get("description"))
                for e in data["events"]]


ADAPTERS: dict[str, type[CarrierAdapter]] = {"manual": ManualAdapter, "fixture": FixtureAdapter}


def get_adapter(code: str) -> CarrierAdapter:
    cls = ADAPTERS.get(code, ManualAdapter)
    return cls()
