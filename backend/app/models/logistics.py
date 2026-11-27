"""Bookings, shipments, tracking events, pickups, delivery, exceptions, customs and documents."""
from __future__ import annotations

import uuid
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String,
                        Text, Time, UniqueConstraint, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, Timestamps, UUIDPk


class Booking(UUIDPk, Timestamps, Base):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("status in ('draft','requested','confirmed','cancelled','rejected')", name="status"),
        Index("ix_bookings_status_created", "status", "created_at"),
    )
    reference: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), nullable=False, index=True)
    quotation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("quotations.id"), unique=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    source: Mapped[str] = mapped_column(String(10), nullable=False, default="staff")  # staff | portal
    # Party details validated by Pydantic (schemas.common.Party); indexed lane columns kept separately.
    sender: Mapped[dict] = mapped_column(JSONB, nullable=False)
    consignee: Mapped[dict] = mapped_column(JSONB, nullable=False)
    pickup_address: Mapped[dict | None] = mapped_column(JSONB)  # null => sender address
    origin_country: Mapped[str] = mapped_column(ForeignKey("countries.code"), nullable=False)
    origin_city: Mapped[str] = mapped_column(String(100), nullable=False)
    destination_country: Mapped[str] = mapped_column(ForeignKey("countries.code"), nullable=False, index=True)
    destination_city: Mapped[str] = mapped_column(String(100), nullable=False)
    service_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("services.id"), nullable=False)
    shipping_term_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shipping_terms.id"))
    duties_payer: Mapped[str | None] = mapped_column(String(20))
    taxes_payer: Mapped[str | None] = mapped_column(String(20))
    freight_payer: Mapped[str] = mapped_column(String(20), nullable=False, default="shipper")
    contents_description: Mapped[str] = mapped_column(String(500), nullable=False)
    declared_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    declared_currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"), nullable=False)
    package_count: Mapped[int] = mapped_column(Integer, nullable=False)
    actual_weight_kg: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    preferred_pickup_date: Mapped[date | None] = mapped_column(Date)
    pickup_instructions: Mapped[str | None] = mapped_column(Text)
    delivery_instructions: Mapped[str | None] = mapped_column(Text)
    special_handling: Mapped[str | None] = mapped_column(Text)
    terms_acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    terms_acknowledged_by: Mapped[str | None] = mapped_column(String(150))
    booked_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    requested_by_portal_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customer_portal_users.id"))
    confirmed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(String(255))
    idempotency_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}
    packages: Mapped[list["BookingPackage"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class BookingPackage(UUIDPk, Base):
    __tablename__ = "booking_packages"
    __table_args__ = (CheckConstraint("quantity > 0 and weight_kg > 0", name="positive"),)
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    length_cm: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    width_cm: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    height_cm: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    description: Mapped[str | None] = mapped_column(String(200))


class Shipment(UUIDPk, Timestamps, Base):
    __tablename__ = "shipments"
    __table_args__ = (
        Index("ix_shipments_status", "current_status"),
        Index("ix_shipments_customer_created", "customer_id", "created_at"),
        Index("ix_shipments_dest", "destination_country", "destination_city"),
    )
    reference: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    tracking_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)  # public, unpredictable
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"), unique=True, nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), nullable=False)
    sender: Mapped[dict] = mapped_column(JSONB, nullable=False)
    consignee: Mapped[dict] = mapped_column(JSONB, nullable=False)
    origin_country: Mapped[str] = mapped_column(ForeignKey("countries.code"), nullable=False)
    origin_city: Mapped[str] = mapped_column(String(100), nullable=False)
    destination_country: Mapped[str] = mapped_column(ForeignKey("countries.code"), nullable=False)
    destination_city: Mapped[str] = mapped_column(String(100), nullable=False)
    service_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("services.id"), nullable=False)
    shipping_term_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shipping_terms.id"))
    carrier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("carriers.id"), index=True)
    carrier_tracking_number: Mapped[str | None] = mapped_column(String(60), index=True)
    partner_reference: Mapped[str | None] = mapped_column(String(60))
    contents_description: Mapped[str] = mapped_column(String(500), nullable=False)
    declared_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    declared_currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"), nullable=False)
    package_count: Mapped[int] = mapped_column(Integer, nullable=False)
    actual_weight_kg: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    chargeable_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    current_status: Mapped[str] = mapped_column(ForeignKey("shipment_statuses.code"), nullable=False)
    status_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    customs_status: Mapped[str] = mapped_column(String(30), nullable=False, default="not_started")
    estimated_delivery_from: Mapped[date | None] = mapped_column(Date)
    estimated_delivery_to: Mapped[date | None] = mapped_column(Date, index=True)
    actual_delivery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_carrier_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivery_agent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    internal_notes: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}
    packages: Mapped[list["ShipmentPackage"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class ShipmentPackage(UUIDPk, Base):
    __tablename__ = "shipment_packages"
    shipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False, index=True)
    piece_number: Mapped[int] = mapped_column(Integer, nullable=False)
    length_cm: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    width_cm: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    height_cm: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    description: Mapped[str | None] = mapped_column(String(200))
    condition_note: Mapped[str | None] = mapped_column(String(255))


class ShipmentEvent(UUIDPk, Base):
    """Append-only tracking history. Never updated or deleted by normal operations."""

    __tablename__ = "shipment_events"
    __table_args__ = (
        UniqueConstraint("shipment_id", "dedupe_key"),
        Index("ix_shipment_events_shipment_time", "shipment_id", "event_time"),
    )
    shipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False)
    status_code: Mapped[str | None] = mapped_column(ForeignKey("shipment_statuses.code"))
    event_type: Mapped[str] = mapped_column(String(20), nullable=False, default="status")  # status | note | milestone
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    location: Mapped[str | None] = mapped_column(String(150))
    source: Mapped[str] = mapped_column(String(20), nullable=False)  # manual | carrier_api | webhook | import | system | portal
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    integration_code: Mapped[str | None] = mapped_column(String(30))
    external_event_id: Mapped[str | None] = mapped_column(String(100))
    external_status_code: Mapped[str | None] = mapped_column(String(60))
    customer_message: Mapped[str | None] = mapped_column(String(500))  # shown to customers if visible
    internal_note: Mapped[str | None] = mapped_column(Text)  # never shown to customers
    customer_visible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    evidence_document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("documents.id", use_alter=True))
    dedupe_key: Mapped[str] = mapped_column(String(64), nullable=False)


class PickupTask(UUIDPk, Timestamps, Base):
    __tablename__ = "pickup_tasks"
    __table_args__ = (Index("ix_pickups_date_status", "scheduled_date", "status"),)
    reference: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    shipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shipments.id"), nullable=False, index=True)
    scheduled_date: Mapped[date] = mapped_column(Date, nullable=False)
    window_start: Mapped[time | None] = mapped_column(Time)
    window_end: Mapped[time | None] = mapped_column(Time)
    address: Mapped[dict] = mapped_column(JSONB, nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(150))
    contact_phone: Mapped[str | None] = mapped_column(String(40))
    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    assigned_partner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("carriers.id"))
    package_count: Mapped[int] = mapped_column(Integer, nullable=False)
    expected_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    instructions: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="scheduled")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    collected_package_count: Mapped[int | None] = mapped_column(Integer)
    failure_reason: Mapped[str | None] = mapped_column(String(255))
    rescheduled_from_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pickup_tasks.id"))
    notes: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class DeliveryRecord(UUIDPk, Base):
    """Delivery attempts and proof of delivery."""

    __tablename__ = "proof_of_delivery_records"
    shipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shipments.id"), nullable=False, index=True)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    result: Mapped[str] = mapped_column(String(30), nullable=False)
    recipient_name: Mapped[str | None] = mapped_column(String(150))
    failure_reason: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)
    carrier_reference: Mapped[str | None] = mapped_column(String(60))
    signature_document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("documents.id"))
    photo_document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("documents.id"))
    recorded_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ShipmentException(UUIDPk, Timestamps, Base):
    __tablename__ = "shipment_exceptions"
    __table_args__ = (
        # Only one open exception of a given kind per shipment (prevents queue spam from repeated detection).
        Index("uq_open_exception_kind", "shipment_id", "kind", unique=True,
              postgresql_where=text("status in ('open','in_progress')")),
        Index("ix_exceptions_status", "status", "severity"),
    )
    shipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shipments.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    severity: Mapped[str] = mapped_column(String(10), nullable=False, default="medium")  # low | medium | high
    status: Mapped[str] = mapped_column(String(15), nullable=False, default="open")  # open | in_progress | resolved | dismissed
    detail: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="system")
    assigned_to_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    resolution_note: Mapped[str | None] = mapped_column(Text)


class CustomsRecord(UUIDPk, Timestamps, Base):
    __tablename__ = "customs_records"
    shipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shipments.id"), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="documents_pending")
    broker_name: Mapped[str | None] = mapped_column(String(150))
    broker_reference: Mapped[str | None] = mapped_column(String(60))
    # Estimates are never treated as final assessments.
    estimated_duties: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    estimated_taxes: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    estimate_currency: Mapped[str | None] = mapped_column(ForeignKey("currencies.code"))
    estimate_source: Mapped[str | None] = mapped_column(String(150))
    estimate_recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assessed_duties: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    assessed_taxes: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    assessed_currency: Mapped[str | None] = mapped_column(ForeignKey("currencies.code"))
    assessment_source: Mapped[str | None] = mapped_column(String(150))
    assessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duties_collected_by: Mapped[str | None] = mapped_column(String(20))  # courier | authority | partner | consignee_direct
    hold_reason: Mapped[str | None] = mapped_column(Text)
    cleared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class Document(UUIDPk, Base):
    """File metadata. File bytes live in private object storage under an opaque key."""

    __tablename__ = "documents"
    __table_args__ = (Index("ix_documents_shipment", "shipment_id", "document_type_code"),)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customers.id"), index=True)
    shipment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shipments.id"))
    claim_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("claims.id", use_alter=True), index=True)
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("support_tickets.id", use_alter=True), index=True)
    document_type_code: Mapped[str] = mapped_column(ForeignKey("document_types.code"), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    supersedes_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("documents.id"))
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    customer_visible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    review_status: Mapped[str] = mapped_column(String(15), nullable=False, default="pending")  # pending|approved|rejected
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(String(255))
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    uploaded_by_portal_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customer_portal_users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_on: Mapped[date | None] = mapped_column(Date)
    retention_until: Mapped[date | None] = mapped_column(Date)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scan_status: Mapped[str] = mapped_column(String(15), nullable=False, default="not_scanned")


class DocumentAccessLog(UUIDPk, Base):
    __tablename__ = "document_access_logs"
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"), nullable=False, index=True)
    actor_type: Mapped[str] = mapped_column(String(10), nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column()
    action: Mapped[str] = mapped_column(String(20), nullable=False)  # download | upload | review | delete
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ip: Mapped[str | None] = mapped_column(String(64))


class DocumentRequest(UUIDPk, Timestamps, Base):
    """A request (usually to the customer) to supply a document for a shipment."""

    __tablename__ = "document_requests"
    shipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shipments.id"), nullable=False, index=True)
    document_type_code: Mapped[str] = mapped_column(ForeignKey("document_types.code"), nullable=False)
    message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(15), nullable=False, default="open")  # open | fulfilled | cancelled
    due_date: Mapped[date | None] = mapped_column(Date)
    requested_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    fulfilled_document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("documents.id"))
    fulfilled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
