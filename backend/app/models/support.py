"""Support tickets and claims."""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamps, UUIDPk


class SupportTicket(UUIDPk, Timestamps, Base):
    __tablename__ = "support_tickets"
    __table_args__ = (Index("ix_tickets_status_priority", "status", "priority"),)
    reference: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), nullable=False, index=True)
    shipment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shipments.id"), index=True)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    priority: Mapped[str] = mapped_column(String(10), nullable=False, default="normal")  # low|normal|high|urgent
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    source: Mapped[str] = mapped_column(String(10), nullable=False, default="staff")  # staff | portal | email | phone
    assigned_to_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_by_portal_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customer_portal_users.id"))
    escalated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class TicketMessage(UUIDPk, Base):
    __tablename__ = "ticket_messages"
    ticket_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False, index=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_internal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # internal notes never reach the portal
    author_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    author_portal_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customer_portal_users.id"))
    channel: Mapped[str] = mapped_column(String(10), nullable=False, default="portal")  # portal | email | phone | note
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Claim(UUIDPk, Timestamps, Base):
    __tablename__ = "claims"
    __table_args__ = (Index("ix_claims_status", "status"),)
    reference: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    shipment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shipments.id"), nullable=False, index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(20), nullable=False)  # loss | damage | shortage | delay | other
    description: Mapped[str] = mapped_column(Text, nullable=False)
    declared_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    claimed_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(ForeignKey("currencies.code"), nullable=False)
    requested_remedy: Mapped[str] = mapped_column(String(30), nullable=False)  # refund | compensation | replacement | other
    policy_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("claim_policies.id"))
    policy_snapshot: Mapped[dict | None] = mapped_column(JSONB)  # policy values at submission time
    liability_cap: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))  # computed from policy, null if not determinable
    filed_within_deadline: Mapped[bool | None] = mapped_column(Boolean)
    status: Mapped[str] = mapped_column(String(25), nullable=False, default="submitted")
    assigned_to_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    investigation_notes: Mapped[str | None] = mapped_column(Text)  # internal only
    proposed_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    proposed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decision: Mapped[str | None] = mapped_column(String(20))  # approved | partially_approved | rejected
    decision_reason: Mapped[str | None] = mapped_column(Text)  # shared with customer
    approved_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    decided_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_by_portal_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("customer_portal_users.id"))
    submitted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class ClaimDecision(UUIDPk, Base):
    """Immutable history of proposals and decisions on a claim."""

    __tablename__ = "claim_decisions"
    claim_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(20), nullable=False)  # proposed | approved | partially_approved | rejected | paid
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    rationale: Mapped[str | None] = mapped_column(Text)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
