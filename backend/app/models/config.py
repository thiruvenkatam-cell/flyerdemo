"""Configurable business reference data (editable without code changes)."""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps, UUIDPk


class Country(Base):
    __tablename__ = "countries"
    code: Mapped[str] = mapped_column(String(2), primary_key=True)  # ISO 3166-1 alpha-2
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_origin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_destination: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    timezone: Mapped[str | None] = mapped_column(String(50))


class Currency(Base):
    __tablename__ = "currencies"
    code: Mapped[str] = mapped_column(String(3), primary_key=True)  # ISO 4217
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    minor_units: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Service(UUIDPk, Timestamps, Base):
    __tablename__ = "services"
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    carrier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("carriers.id"))
    volumetric_divisor: Mapped[int] = mapped_column(Integer, nullable=False)  # cm^3 per kg, e.g. 5000
    min_chargeable_weight_kg: Mapped[Decimal] = mapped_column(Numeric(10, 3), default=Decimal("0.5"), nullable=False)
    weight_rounding_increment_kg: Mapped[Decimal] = mapped_column(Numeric(10, 3), default=Decimal("0.5"), nullable=False)
    default_transit_days_min: Mapped[int | None] = mapped_column(Integer)
    default_transit_days_max: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ShippingTerm(UUIDPk, Timestamps, Base):
    __tablename__ = "shipping_terms"
    code: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)  # DAP, DDU, DDP ...
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    duties_payer: Mapped[str] = mapped_column(String(20), nullable=False)  # shipper | consignee | third_party
    taxes_payer: Mapped[str] = mapped_column(String(20), nullable=False)
    customer_wording: Mapped[str] = mapped_column(Text, nullable=False, default="")  # subject to company approval
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ShipmentStatusDef(Base):
    __tablename__ = "shipment_statuses"
    code: Mapped[str] = mapped_column(String(40), primary_key=True)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    customer_label: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[str] = mapped_column(String(20), nullable=False)  # pre_transit|in_transit|customs|delivery|terminal|exception
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_terminal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_exception: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    customer_visible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_event: Mapped[str | None] = mapped_column(String(50))  # notification event fired on entry
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class DocumentType(Base):
    __tablename__ = "document_types"
    code: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    customer_uploadable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    customer_visible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    retention_days: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class CustomsDocumentRequirement(UUIDPk, Timestamps, Base):
    __tablename__ = "customs_document_requirements"
    destination_country: Mapped[str | None] = mapped_column(ForeignKey("countries.code"))  # null = all
    service_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("services.id"))
    document_type_code: Mapped[str] = mapped_column(ForeignKey("document_types.code"), nullable=False)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    min_declared_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    notes: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Carrier(UUIDPk, Timestamps, Base):
    __tablename__ = "carriers"
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), default="carrier", nullable=False)  # carrier | partner | agent
    adapter: Mapped[str] = mapped_column(String(30), default="manual", nullable=False)  # manual | fixture | <api adapter>
    tracking_url_template: Mapped[str | None] = mapped_column(String(255))
    contact_email: Mapped[str | None] = mapped_column(String(254))
    contact_phone: Mapped[str | None] = mapped_column(String(40))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sync_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sync_error: Mapped[str | None] = mapped_column(Text)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class CarrierStatusMapping(UUIDPk, Base):
    __tablename__ = "carrier_tracking_mappings"
    __table_args__ = (UniqueConstraint("carrier_id", "external_code"),)
    carrier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("carriers.id", ondelete="CASCADE"), nullable=False)
    external_code: Mapped[str] = mapped_column(String(60), nullable=False)
    status_code: Mapped[str] = mapped_column(ForeignKey("shipment_statuses.code"), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255))


class ClaimPolicy(UUIDPk, Timestamps, Base):
    """Liability rules. No cap is hard-coded; values come from the approved service policy."""

    __tablename__ = "claim_policies"
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"), nullable=False)
    max_liability_per_kg: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    max_liability_per_shipment: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    damage_filing_deadline_days: Mapped[int | None] = mapped_column(Integer)
    loss_filing_deadline_days: Mapped[int | None] = mapped_column(Integer)
    approval_threshold: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    terms: Mapped[str | None] = mapped_column(Text)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class TaxRate(UUIDPk, Timestamps, Base):
    __tablename__ = "tax_rates"
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    rate_percent: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    country_code: Mapped[str | None] = mapped_column(ForeignKey("countries.code"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class SystemSetting(Base):
    """Key/value business configuration (e.g. exception thresholds, quote validity).
    Every change is written to audit_logs with before/after values."""

    __tablename__ = "system_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict | list | str | int | float | bool | None] = mapped_column(JSONB, nullable=True)
    description: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class IntegrationConfig(UUIDPk, Timestamps, Base):
    """Non-secret integration settings and health. Credentials live only in env vars."""

    __tablename__ = "integration_configs"
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # carrier | email | sms | storage | ai
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    settings: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="unconfigured", nullable=False)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)


class ReferenceCounter(Base):
    __tablename__ = "reference_counters"
    prefix: Mapped[str] = mapped_column(String(10), primary_key=True)
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    value: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
