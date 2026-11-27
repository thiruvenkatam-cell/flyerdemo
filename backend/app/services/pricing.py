"""Quotation pricing engine.

Pure, auditable calculations. Every quote stores a `breakdown` trace describing
exactly which rate card, slab, divisor, rounding and surcharges were applied.
Prices come only from configured rate cards (or explicit manual entry) — the
engine never fabricates carrier rates.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailed
from app.models import RateCard, RateCardRule, Service, Surcharge

CENT = Decimal("0.01")
GRAM = Decimal("0.001")


def money(v: Decimal) -> Decimal:
    return v.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class Pkg:
    quantity: int
    length_cm: Decimal
    width_cm: Decimal
    height_cm: Decimal
    weight_kg: Decimal


@dataclass
class Weights:
    actual: Decimal
    volumetric: Decimal
    chargeable: Decimal
    divisor: int
    rounding_increment: Decimal
    minimum: Decimal


def round_up(value: Decimal, increment: Decimal) -> Decimal:
    if increment <= 0:
        return value.quantize(GRAM)
    return ((value / increment).to_integral_value(rounding=ROUND_CEILING) * increment).quantize(GRAM)


def compute_weights(packages: list[Pkg], divisor: int, rounding_increment: Decimal, minimum: Decimal) -> Weights:
    """chargeable = max(actual, volumetric), rounded up to the service increment, floored at the minimum.

    Volumetric weight per piece = L x W x H (cm) / divisor. Divisor is configured per
    service (and may be overridden per rate card) — never a single global constant.
    """
    if divisor <= 0:
        raise ValidationFailed("Volumetric divisor must be positive")
    if not packages:
        raise ValidationFailed("At least one package is required")
    actual = sum((p.weight_kg * p.quantity for p in packages), Decimal("0"))
    vol = sum((p.length_cm * p.width_cm * p.height_cm / Decimal(divisor) * p.quantity for p in packages), Decimal("0"))
    chargeable = max(round_up(max(actual, vol), rounding_increment), minimum)
    return Weights(actual.quantize(GRAM), vol.quantize(GRAM), chargeable.quantize(GRAM), divisor, rounding_increment, minimum)


@dataclass
class Line:
    kind: str
    code: str | None
    description: str
    amount: Decimal
    taxable: bool = True


@dataclass
class PriceResult:
    weights: Weights
    currency: str
    rate_card_id: str | None
    rule_id: str | None
    base_charge: Decimal
    lines: list[Line]
    surcharge_total: Decimal
    discount_amount: Decimal
    subtotal: Decimal
    tax_rate_percent: Decimal
    tax_total: Decimal
    total: Decimal
    internal_cost: Decimal | None
    transit_days_min: int | None
    transit_days_max: int | None
    breakdown: dict = field(default_factory=dict)


def find_rate_card(db: Session, service_id, customer_id, currency: str | None, on: date) -> RateCard | None:
    """Customer-specific active card first, then the standard tariff."""
    base = select(RateCard).where(
        RateCard.service_id == service_id, RateCard.is_active.is_(True), RateCard.valid_from <= on,
        or_(RateCard.valid_to.is_(None), RateCard.valid_to >= on),
    )
    if currency:
        base = base.where(RateCard.currency == currency)
    if customer_id is not None:
        card = db.execute(base.where(RateCard.customer_id == customer_id).order_by(RateCard.valid_from.desc())).scalars().first()
        if card:
            return card
    return db.execute(base.where(RateCard.customer_id.is_(None)).order_by(RateCard.valid_from.desc())).scalars().first()


def find_rule(card: RateCard, origin: str, dest: str, chargeable: Decimal) -> RateCardRule | None:
    for r in card.rules:
        if r.origin_country == origin and r.destination_country == dest and r.weight_from_kg < chargeable <= r.weight_to_kg:
            return r
    return None


def applicable_surcharges(db: Session, service_id, dest_country: str, dest_postal: str | None, currency: str, on: date) -> list[Surcharge]:
    rows = db.execute(select(Surcharge).where(Surcharge.is_active.is_(True), Surcharge.automatic.is_(True))).scalars().all()
    out = []
    for s in rows:
        if s.service_id and s.service_id != service_id:
            continue
        if s.destination_country and s.destination_country != dest_country:
            continue
        if (s.valid_from and s.valid_from > on) or (s.valid_to and s.valid_to < on):
            continue
        if s.remote_postal_prefixes:
            if not dest_postal or not any(dest_postal.upper().startswith(p.upper()) for p in s.remote_postal_prefixes):
                continue
        if s.calc_type in ("fixed", "per_kg") and s.currency and s.currency != currency:
            continue  # never mix currencies silently
        out.append(s)
    return sorted(out, key=lambda s: s.code)


def price(
    db: Session,
    *,
    service: Service,
    customer_id,
    origin_country: str,
    destination_country: str,
    destination_postal: str | None,
    packages: list[Pkg],
    currency: str | None,
    on: date,
    extra_lines: list[Line] | None = None,
    discount_amount: Decimal = Decimal("0"),
    tax_rate_percent: Decimal = Decimal("0"),
    manual_base_charge: Decimal | None = None,
) -> PriceResult:
    card = find_rate_card(db, service.id, customer_id, currency, on)
    divisor = (card.volumetric_divisor_override if card and card.volumetric_divisor_override else service.volumetric_divisor)
    minimum = (card.min_chargeable_weight_kg if card and card.min_chargeable_weight_kg is not None
               else service.min_chargeable_weight_kg)
    w = compute_weights(packages, divisor, service.weight_rounding_increment_kg, minimum)
    trace: dict = {
        "weights": {"actual_kg": str(w.actual), "volumetric_kg": str(w.volumetric), "chargeable_kg": str(w.chargeable),
                    "divisor": divisor, "rounding_increment_kg": str(w.rounding_increment), "minimum_kg": str(w.minimum),
                    "rule": "chargeable = max(actual, volumetric) rounded up to increment, at least minimum"},
    }
    rule = None
    cost = None
    tmin, tmax = service.default_transit_days_min, service.default_transit_days_max
    if manual_base_charge is not None:
        base = money(manual_base_charge)
        cur = currency or (card.currency if card else None)
        if not cur:
            raise ValidationFailed("Currency is required for manual pricing")
        trace["base"] = {"source": "manual", "amount": str(base)}
        source_card = None
    else:
        if card is None:
            raise ValidationFailed("No active rate card for this service" + (f" in {currency}" if currency else "")
                                   + ". Configure a rate card or enter a manual base charge.")
        rule = find_rule(card, origin_country, destination_country, w.chargeable)
        if rule is None:
            raise ValidationFailed(f"Rate card '{card.name}' has no slab for {origin_country}->{destination_country} at "
                                   f"{w.chargeable} kg. Add a rate rule or enter a manual base charge.")
        cur = card.currency
        base = money(rule.amount * w.chargeable if rule.rate_type == "per_kg" else rule.amount)
        if rule.cost_amount is not None:
            cost = money(rule.cost_amount * w.chargeable if rule.rate_type == "per_kg" else rule.cost_amount)
        tmin, tmax = rule.transit_days_min or tmin, rule.transit_days_max or tmax
        trace["base"] = {"source": "rate_card", "rate_card_id": str(card.id), "rate_card": card.name, "rule_id": str(rule.id),
                         "slab": f"{rule.weight_from_kg}-{rule.weight_to_kg} kg", "rate_type": rule.rate_type,
                         "rate": str(rule.amount), "amount": str(base)}
        source_card = card

    lines: list[Line] = [Line("base", "BASE", f"{service.name} freight ({w.chargeable} kg chargeable)", base)]
    sur_total = Decimal("0")
    trace["surcharges"] = []
    for s in applicable_surcharges(db, service.id, destination_country, destination_postal, cur, on):
        if s.calc_type == "percent_of_base":
            amt = money(base * s.amount / Decimal(100))
        elif s.calc_type == "per_kg":
            amt = money(s.amount * w.chargeable)
        else:
            amt = money(s.amount)
        sur_total += amt
        lines.append(Line("surcharge", s.code, s.name, amt, s.taxable))
        trace["surcharges"].append({"code": s.code, "calc_type": s.calc_type, "rate": str(s.amount), "amount": str(amt)})
    for el in extra_lines or []:
        el.amount = money(el.amount)
        sur_total += el.amount
        lines.append(el)
    gross = base + sur_total
    discount_amount = money(discount_amount)
    if discount_amount < 0 or discount_amount > gross:
        raise ValidationFailed("Discount must be between zero and the gross amount")
    subtotal = money(gross - discount_amount)
    taxable_gross = sum((l.amount for l in lines if l.taxable), Decimal("0"))
    # Discount reduces the taxable base proportionally.
    taxable_base = taxable_gross - (discount_amount * taxable_gross / gross if gross > 0 else Decimal("0"))
    tax = money(taxable_base * tax_rate_percent / Decimal(100))
    total = money(subtotal + tax)
    trace.update({"discount": str(discount_amount), "tax_rate_percent": str(tax_rate_percent), "tax": str(tax),
                  "subtotal": str(subtotal), "total": str(total), "currency": cur})
    return PriceResult(
        weights=w, currency=cur, rate_card_id=str(source_card.id) if source_card else None,
        rule_id=str(rule.id) if rule else None, base_charge=base, lines=lines, surcharge_total=money(sur_total),
        discount_amount=discount_amount, subtotal=subtotal, tax_rate_percent=tax_rate_percent, tax_total=tax,
        total=total, internal_cost=cost, transit_days_min=tmin, transit_days_max=tmax, breakdown=trace,
    )
