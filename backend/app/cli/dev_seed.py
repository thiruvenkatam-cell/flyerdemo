"""DEVELOPMENT / TEST DATA ONLY. Every record is clearly labelled as test data and uses
fake names and *.invalid / example.com contact details. Refused in production."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cli.reference_data import sync_reference_data
from app.core.security import hash_password
from app.models import (Carrier, CarrierStatusMapping, ClaimPolicy, Customer, CustomsDocumentRequirement, PortalMembership,
                        PortalUser, RateCard, RateCardRule, Role, Service, ShippingTerm, Surcharge, TaxRate, User)
from app.services import audit

DEV_PASSWORD = "FlyerDev#2026!"  # development only — the seed command refuses to run in production

USERS = [
    ("admin@dev.example.com", "Test Admin", "super_admin"),
    ("manager@dev.example.com", "Test Manager", "management"),
    ("sales@dev.example.com", "Test Sales", "sales"),
    ("ops@dev.example.com", "Test Operations", "operations"),
    ("finance@dev.example.com", "Test Finance", "finance"),
    ("support@dev.example.com", "Test Support", "support"),
    ("driver@dev.example.com", "Test Driver", "field_agent"),
]


def seed(db: Session) -> None:
    print("Reference data:", sync_reference_data(db))
    actor = audit.Actor(type="system", label="dev-seed")
    roles = {r.code: r for r in db.execute(select(Role)).scalars()}
    for email, name, role in USERS:
        if not db.execute(select(User).where(User.email == email)).scalar_one_or_none():
            db.add(User(email=email, full_name=name, password_hash=hash_password(DEV_PASSWORD), roles=[roles[role]]))
    db.flush()

    carrier = db.execute(select(Carrier).where(Carrier.code == "TEST_CARRIER")).scalar_one_or_none()
    if carrier is None:
        carrier = Carrier(code="TEST_CARRIER", name="Test Carrier (fixtures)", kind="carrier", adapter="fixture",
                          notes="DEVELOPMENT ONLY. Reads documented fixtures from tests/fixtures/carrier. Not a real carrier.")
        db.add(carrier)
        db.flush()
        for ext, st in [("PU", "picked_up"), ("DP", "dispatched"), ("IT", "in_transit"), ("AR", "arrived_destination_facility"),
                        ("CC", "customs_clearance_required"), ("CH", "customs_hold"), ("CL", "customs_cleared"), ("OD", "out_for_delivery"),
                        ("DL", "delivered"), ("DA", "delivery_attempted")]:
            db.add(CarrierStatusMapping(carrier_id=carrier.id, external_code=ext, status_code=st))
    svc = db.execute(select(Service).where(Service.code == "INTL_EXPRESS")).scalar_one_or_none()
    if svc is None:
        svc = Service(code="INTL_EXPRESS", name="International Express Door-to-Door (TEST)", volumetric_divisor=5000,
                      min_chargeable_weight_kg=Decimal("0.5"), weight_rounding_increment_kg=Decimal("0.5"),
                      default_transit_days_min=3, default_transit_days_max=5, carrier_id=carrier.id,
                      description="Test service for development. Configure real services and divisors before go-live.")
        db.add(svc)
        db.flush()
    if not db.execute(select(RateCard).where(RateCard.name == "TEST Standard tariff INR")).scalar_one_or_none():
        db.add(RateCard(name="TEST Standard tariff INR", service_id=svc.id, currency="INR", valid_from=date.today() - timedelta(days=30),
                        notes="Illustrative test rates only — not real prices.",
                        rules=[RateCardRule(origin_country="IN", destination_country="LK", weight_from_kg=Decimal("0"), weight_to_kg=Decimal("10"),
                                            rate_type="per_kg", amount=Decimal("650"), cost_amount=Decimal("420"), transit_days_min=3, transit_days_max=5),
                               RateCardRule(origin_country="IN", destination_country="LK", weight_from_kg=Decimal("10"), weight_to_kg=Decimal("50"),
                                            rate_type="per_kg", amount=Decimal("520"), cost_amount=Decimal("340"), transit_days_min=3, transit_days_max=5),
                               RateCardRule(origin_country="IN", destination_country="LK", weight_from_kg=Decimal("50"), weight_to_kg=Decimal("300"),
                                            rate_type="per_kg", amount=Decimal("450"), cost_amount=Decimal("300"), transit_days_min=4, transit_days_max=6),
                               RateCardRule(origin_country="IN", destination_country="AE", weight_from_kg=Decimal("0"), weight_to_kg=Decimal("100"),
                                            rate_type="per_kg", amount=Decimal("700"), cost_amount=Decimal("480"), transit_days_min=3, transit_days_max=6)]))
    if not db.execute(select(Surcharge).where(Surcharge.code == "FUEL_TEST")).scalar_one_or_none():
        db.add(Surcharge(code="FUEL_TEST", name="Fuel surcharge (test rate)", calc_type="percent_of_base", amount=Decimal("12"), taxable=True))
        db.add(Surcharge(code="REMOTE_TEST", name="Remote area surcharge (test)", calc_type="fixed", amount=Decimal("1500"), currency="INR",
                         destination_country="LK", remote_postal_prefixes=["9"], taxable=True))
    if not db.execute(select(TaxRate).where(TaxRate.code == "GST18_TEST")).scalar_one_or_none():
        db.add(TaxRate(code="GST18_TEST", name="GST 18% (test — confirm with accountant)", rate_percent=Decimal("18"), country_code="IN"))
    if not db.execute(select(ClaimPolicy).where(ClaimPolicy.code == "TEST_POLICY")).scalar_one_or_none():
        db.add(ClaimPolicy(code="TEST_POLICY", name="Test liability policy (illustrative only)", currency="INR",
                           max_liability_per_kg=Decimal("1000"), max_liability_per_shipment=Decimal("50000"),
                           damage_filing_deadline_days=7, loss_filing_deadline_days=30, approval_threshold=Decimal("10000"),
                           terms="TEST TERMS — replace with the company's approved liability policy.", is_default=True))
    if not db.execute(select(CustomsDocumentRequirement).where(CustomsDocumentRequirement.destination_country == "LK")).first():
        for code, mand in [("commercial_invoice", True), ("packing_list", True), ("id_document", False)]:
            db.add(CustomsDocumentRequirement(destination_country="LK", document_type_code=code, is_mandatory=mand,
                                              notes="Test requirement — confirm with customs broker"))
    db.flush()

    cust = db.execute(select(Customer).where(Customer.email == "ravi.test@example.com")).scalar_one_or_none()
    if cust is None:
        from app.services.references import next_reference

        owner = db.execute(select(User).where(User.email == "sales@dev.example.com")).scalar_one()
        cust = Customer(code=next_reference(db, "customer", with_year=False), customer_type="individual",
                        display_name="TEST Ravi Kumar (fake)", primary_contact_name="Ravi Kumar (test)", email="ravi.test@example.com",
                        phone="+91 90000 00001", country_code="IN", preferred_currency="INR", status="active", category="retail",
                        account_owner_id=owner.id, internal_notes="Development test customer — fake data.")
        db.add(cust)
        db.flush()
        from app.models import CustomerAddress

        db.add(CustomerAddress(customer_id=cust.id, kind="pickup", label="Home (test)", line1="12 Test Street, Valasaravakkam",
                               city="Chennai", state="Tamil Nadu", postal_code="600087", country_code="IN", is_default=True))
        db.add(Customer(code=next_reference(db, "customer", with_year=False), customer_type="company", display_name="TEST Other Co (fake)",
                        email="other.test@example.com", phone="+91 90000 00002", country_code="IN", preferred_currency="INR"))
    pu = db.execute(select(PortalUser).where(PortalUser.email == "ravi.portal@example.com")).scalar_one_or_none()
    if pu is None:
        pu = PortalUser(email="ravi.portal@example.com", full_name="Ravi Kumar (test)", password_hash=hash_password(DEV_PASSWORD))
        db.add(pu)
        db.flush()
        db.add(PortalMembership(portal_user_id=pu.id, customer_id=cust.id, role="admin", can_view_invoices=True))
    audit.record(db, actor, "dev.seeded", None, None, "Development test data seeded")
    db.commit()
    print(f"\nDEVELOPMENT accounts (password for all: {DEV_PASSWORD}):")
    for email, _, role in USERS:
        print(f"  staff  {role:<12} {email}")
    print("  portal customer     ravi.portal@example.com")
    _ = (ShippingTerm, datetime, timezone)
