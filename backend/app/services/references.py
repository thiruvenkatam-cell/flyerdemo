"""Human-readable, gap-free references per prefix and year, e.g. SHP-2026-000042.

Uses an UPSERT with row lock so concurrent transactions never receive the same
number. References are for humans; primary keys remain UUIDs.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

PREFIXES = {
    "customer": "CUS",
    "lead": "ENQ",
    "quotation": "QUO",
    "booking": "BKG",
    "shipment": "SHP",
    "pickup": "PUP",
    "invoice": "INV",
    "payment": "PAY",
    "credit_note": "CRN",
    "ticket": "TKT",
    "claim": "CLM",
}


def next_reference(db: Session, kind: str, with_year: bool = True) -> str:
    prefix = PREFIXES[kind]
    year = datetime.now(timezone.utc).year if with_year else 0
    value = db.execute(
        text(
            "INSERT INTO reference_counters (prefix, year, value) VALUES (:p, :y, 1) "
            "ON CONFLICT (prefix, year) DO UPDATE SET value = reference_counters.value + 1 RETURNING value"
        ),
        {"p": prefix, "y": year},
    ).scalar_one()
    return f"{prefix}-{year}-{value:06d}" if with_year else f"{prefix}-{value:06d}"
