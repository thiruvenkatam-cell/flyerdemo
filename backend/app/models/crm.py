"""Customers, contacts, addresses, activities, leads, rate cards and quotations."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text,
                        UniqueConstraint)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, Timestamps, UUIDPk


class Customer(UUIDPk, Timestamps, Base):
    """A customer account. For companies this is the organisation that portal users belong to."""

    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint("customer_type in ('individual','company')", name="type"),
        CheckConstraint("credit_limit is null or credit_limit >= 0", name="credit_limit_nonneg"),
        Index("ix_customers_name_lower", "display_name"),
    )
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    customer_type: Mapped[str] = mapped_column(String(12), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    legal_name: Mapped[str | None] = mapped_column(String(200))
    primary_contact_name: Mapped[str | None] = mapped_column(String(150))
    email: Mapped[str | None] = mapped_column(String(254), index=True)
    phone: Mapped[str | None] = mapped_column(String(40), index=True)
    country_code: Mapped[str | None] = mapped_column(ForeignKey("countries.code"))
    preferred_currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")  # prospect|active|on_hold|inactive
    category: Mapped[str | None] = mapped_column(String(50))
    account_owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    rate_card_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("rate_cards.id", use_alter=True))
    # Sensitive (restricted to customers.view_sensitive)
    tax_id: Mapped[str | None] = mapped_column(String(50))
    credit_terms_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    credit_limit: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    credit_hold: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    credit_hold_reason: Mapped[str | None] = mapped_column(String(255))
    billing_cycle: Mapped[str] = mapped_column(String(20), default="per_shipment", nullable=False)  # per_shipment|weekly|monthly
    internal_notes: Mapped[str | None] = mapped_column(Text)
    # Communication preferences
    email_opt_in: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sms_opt_in: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    whatsapp_opt_in: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}

    contacts: Mapped[list["CustomerContact"]] = relationship(back_populates="customer", cascade="all, delete-orphan", lazy="selectin")
    addresses: Mapped[list["CustomerAddress"]] = relationship(back_populates="customer", cascade="all, delete-orphan", lazy="selectin")


class CustomerContact(UUIDPk, Timestamps, Base):
    __tablename__ = "customer_contacts"
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(40))
    role: Mapped[str | None] = mapped_column(String(50))  # primary | billing | operations | other
    is_billing: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    customer: Mapped[Customer] = relationship(back_populates="contacts")


class CustomerAddress(UUIDPk, Timestamps, Base):
    __tablename__ = "customer_addresses"
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # billing | pickup | delivery
    label: Mapped[str | None] = mapped_column(String(80))
    contact_name: Mapped[str | None] = mapped_column(String(150))
    phone: Mapped[str | None] = mapped_column(String(40))
    line1: Mapped[str] = mapped_column(String(200), nullable=False)
    line2: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country_code: Mapped[str] = mapped_column(ForeignKey("countries.code"), nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    customer: Mapped[Customer] = relationship(back_populates="addresses")


class Activity(UUIDPk, Base):
    """Timeline entries (calls, emails, meetings, notes) for customers and leads."""

    __tablename__ = "activities"
    __table_args__ = (Index("ix_activities_entity", "entity_type", "entity_id", "occurred_at"),)
    entity_type: Mapped[str] = mapped_column(String(30), nullable=False)  # customer | lead
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # note | call | email | meeting | status_change
    body: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class Lead(UUIDPk, Timestamps, Base):
    __tablename__ = "leads"
    __table_args__ = (Index("ix_leads_status_followup", "status", "follow_up_date"),)
    reference: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customers.id"), index=True)
    contact_name: Mapped[str] = mapped_column(String(150), nullable=False)
    company_name: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(40))
    origin_country: Mapped[str | None] = mapped_column(ForeignKey("countries.code"))
    origin_city: Mapped[str | None] = mapped_column(String(100))
    destination_country: Mapped[str | None] = mapped_column(ForeignKey("countries.code"))
    destination_city: Mapped[str | None] = mapped_column(String(100))
    parcel_type: Mapped[str | None] = mapped_column(String(50))
    approx_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    dimensions_note: Mapped[str | None] = mapped_column(String(200))
    requested_service_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("services.id"))
    preferred_pickup_date: Mapped[date | None] = mapped_column(Date)
    shipment_frequency: Mapped[str | None] = mapped_column(String(50))
    source: Mapped[str | None] = mapped_column(String(50))  # website | phone | referral | walk_in | portal ...
    assigned_to_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    follow_up_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="new")
    lost_reason: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)
    converted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class RateCard(UUIDPk, Timestamps, Base):
    __tablename__ = "rate_cards"
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customers.id"), index=True)  # null = standard tariff
    service_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("services.id"), nullable=False)
    currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"), nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date | None] = mapped_column(Date)
    min_chargeable_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))  # overrides service default
    volumetric_divisor_override: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    rules: Mapped[list["RateCardRule"]] = relationship(back_populates="rate_card", cascade="all, delete-orphan",
                                                       lazy="selectin", order_by="RateCardRule.weight_from_kg")


class RateCardRule(UUIDPk, Base):
    """Weight slab for a lane. rate_type 'flat' = amount for the slab, 'per_kg' = amount x chargeable kg."""

    __tablename__ = "rate_card_rules"
    __table_args__ = (
        CheckConstraint("weight_to_kg > weight_from_kg", name="slab_range"),
        CheckConstraint("rate_type in ('flat','per_kg')", name="rate_type"),
    )
    rate_card_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rate_cards.id", ondelete="CASCADE"), nullable=False, index=True)
    origin_country: Mapped[str] = mapped_column(ForeignKey("countries.code"), nullable=False)
    destination_country: Mapped[str] = mapped_column(ForeignKey("countries.code"), nullable=False)
    weight_from_kg: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)  # exclusive lower bound (0 allowed)
    weight_to_kg: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)  # inclusive upper bound
    rate_type: Mapped[str] = mapped_column(String(10), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    cost_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))  # internal expected cost (same rate_type)
    transit_days_min: Mapped[int | None] = mapped_column(Integer)
    transit_days_max: Mapped[int | None] = mapped_column(Integer)
    rate_card: Mapped[RateCard] = relationship(back_populates="rules")


class Surcharge(UUIDPk, Timestamps, Base):
    __tablename__ = "surcharges"
    __table_args__ = (CheckConstraint("calc_type in ('percent_of_base','fixed','per_kg')", name="calc_type"),)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    calc_type: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)  # percent or currency amount
    currency: Mapped[str | None] = mapped_column(ForeignKey("currencies.code"))  # for fixed/per_kg
    service_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("services.id"))
    destination_country: Mapped[str | None] = mapped_column(ForeignKey("countries.code"))
    remote_postal_prefixes: Mapped[list | None] = mapped_column(JSONB)  # if set, applies only to matching postcodes
    automatic: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)  # applied automatically when rules match
    taxable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)


class Quotation(UUIDPk, Timestamps, Base):
    __tablename__ = "quotations"
    __table_args__ = (Index("ix_quotations_status_valid", "status", "valid_until"),)
    reference: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), nullable=False, index=True)
    lead_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("leads.id"), index=True)
    status: Mapped[str] = mapped_column(String(25), nullable=False, default="draft")
    origin_country: Mapped[str] = mapped_column(ForeignKey("countries.code"), nullable=False)
    origin_city: Mapped[str | None] = mapped_column(String(100))
    origin_postal_code: Mapped[str | None] = mapped_column(String(20))
    destination_country: Mapped[str] = mapped_column(ForeignKey("countries.code"), nullable=False)
    destination_city: Mapped[str | None] = mapped_column(String(100))
    destination_postal_code: Mapped[str | None] = mapped_column(String(20))
    shipment_type: Mapped[str] = mapped_column(String(30), nullable=False, default="parcel")  # document|parcel|freight
    contents_description: Mapped[str | None] = mapped_column(String(255))
    service_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("services.id"), nullable=False)
    carrier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("carriers.id"))
    shipping_term_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shipping_terms.id"))
    rate_card_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("rate_cards.id"))
    currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"), nullable=False)
    package_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    actual_weight_kg: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    volumetric_weight_kg: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    chargeable_weight_kg: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    volumetric_divisor: Mapped[int] = mapped_column(Integer, nullable=False)
    base_charge: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    surcharge_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    tax_rate_percent: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False, default=Decimal("0"))
    tax_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    internal_cost_estimate: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))  # restricted: quotations.view_margin
    pricing_source: Mapped[str] = mapped_column(String(30), nullable=False, default="rate_card")  # rate_card | manual
    pricing_breakdown: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)  # auditable calc trace
    valid_until: Mapped[date] = mapped_column(Date, nullable=False)
    transit_days_min: Mapped[int | None] = mapped_column(Integer)
    transit_days_max: Mapped[int | None] = mapped_column(Integer)
    exclusions: Mapped[str | None] = mapped_column(Text)
    conditions: Mapped[str | None] = mapped_column(Text)
    customer_notes: Mapped[str | None] = mapped_column(Text)
    internal_notes: Mapped[str | None] = mapped_column(Text)
    discount_reason: Mapped[str | None] = mapped_column(String(255))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    response_by: Mapped[str | None] = mapped_column(String(150))
    rejection_reason: Mapped[str | None] = mapped_column(String(255))
    requested_via_portal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}

    packages: Mapped[list["QuotationPackage"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    items: Mapped[list["QuotationItem"]] = relationship(cascade="all, delete-orphan", lazy="selectin",
                                                        order_by="QuotationItem.sort_order")


class QuotationPackage(UUIDPk, Base):
    __tablename__ = "quotation_packages"
    __table_args__ = (CheckConstraint("quantity > 0 and weight_kg > 0", name="positive"),)
    quotation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("quotations.id", ondelete="CASCADE"), nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    length_cm: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    width_cm: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    height_cm: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)  # per piece


class QuotationItem(UUIDPk, Base):
    __tablename__ = "quotation_items"
    quotation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("quotations.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # base | surcharge | handling | other | discount
    code: Mapped[str | None] = mapped_column(String(30))
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    taxable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class QuotationRevision(UUIDPk, Base):
    __tablename__ = "quotation_revisions"
    __table_args__ = (UniqueConstraint("quotation_id", "revision"),)
    quotation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("quotations.id", ondelete="CASCADE"), nullable=False, index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str | None] = mapped_column(String(255))


class ApprovalRequest(UUIDPk, Timestamps, Base):
    """Generic approval workflow (discounts, refunds, claim compensation, credit overrides)."""

    __tablename__ = "approval_requests"
    __table_args__ = (Index("ix_approval_entity", "entity_type", "entity_id"),)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)  # quote_discount | claim_compensation | refund | credit_override
    entity_type: Mapped[str] = mapped_column(String(30), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")  # pending | approved | rejected
    requested_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(Text)
