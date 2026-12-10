"""Persistence schema. Domain transitions live in modules, not model setters."""

import uuid

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, now


def uid():
    return str(uuid.uuid4())


class Identity:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)


class Organization(Identity, Base):
    __tablename__ = "organizations"
    name: Mapped[str] = mapped_column(String(150), unique=True)
    fee_bps: Mapped[int] = mapped_column(Integer, default=500)
    __table_args__ = (CheckConstraint("fee_bps >= 0 AND fee_bps <= 10000"),)


class User(Identity, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(30))
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id"))
    __table_args__ = (
        CheckConstraint(
            "role IN ('superadmin','org_admin','event_manager','box_office','entrance','finance','customer','streaming')"
        ),
        CheckConstraint("role IN ('superadmin','customer') OR organization_id IS NOT NULL"),
    )


class AuthSession(Identity, Base):
    __tablename__ = "auth_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf: Mapped[str] = mapped_column(String(64))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[object] = mapped_column(DateTime(timezone=True))


class Venue(Identity, Base):
    __tablename__ = "venues"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str] = mapped_column(String(150))
    address: Mapped[str] = mapped_column(String(300), default="")
    __table_args__ = (UniqueConstraint("id", "organization_id"),)


class Event(Identity, Base):
    __tablename__ = "events"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    venue_id: Mapped[str | None] = mapped_column(String(36))
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(20), default="physical")
    status: Mapped[str] = mapped_column(String(20), default="draft")
    starts_at: Mapped[object] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(["venue_id", "organization_id"], ["venues.id", "venues.organization_id"]),
        CheckConstraint("kind IN ('physical','virtual','hybrid')"),
        CheckConstraint("status IN ('draft','published','cancelled')"),
    )


class EventSession(Identity, Base):
    __tablename__ = "event_sessions"
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), index=True)
    title: Mapped[str] = mapped_column(String(150))
    starts_at: Mapped[object] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[object] = mapped_column(DateTime(timezone=True))
    __table_args__ = (CheckConstraint("ends_at > starts_at"),)


class TicketType(Identity, Base):
    __tablename__ = "ticket_types"
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    price_cents: Mapped[int] = mapped_column(Integer)
    mode: Mapped[str] = mapped_column(String(20))
    __table_args__ = (
        CheckConstraint("price_cents >= 0"),
        CheckConstraint("mode IN ('reserved','general')"),
        UniqueConstraint("id", "event_id"),
    )


class Reservation(Identity, Base):
    __tablename__ = "reservations"
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(20), default="held")
    expires_at: Mapped[object] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), default=now)
    total_cents: Mapped[int] = mapped_column(Integer)
    fee_bps: Mapped[int] = mapped_column(Integer)
    __table_args__ = (
        CheckConstraint("status IN ('held','expired','confirmed','cancelled','refunded')"),
        CheckConstraint("total_cents >= 0"),
        UniqueConstraint("id", "event_id"),
    )


class InventoryUnit(Identity, Base):
    __tablename__ = "inventory_units"
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), index=True)
    ticket_type_id: Mapped[str] = mapped_column(String(36))
    label: Mapped[str] = mapped_column(String(80))
    accessible: Mapped[bool] = mapped_column(default=False)
    state: Mapped[str] = mapped_column(String(20), default="available")
    reservation_id: Mapped[str | None] = mapped_column(String(36), index=True)
    __table_args__ = (
        UniqueConstraint("event_id", "label"),
        ForeignKeyConstraint(["ticket_type_id", "event_id"], ["ticket_types.id", "ticket_types.event_id"]),
        ForeignKeyConstraint(["reservation_id", "event_id"], ["reservations.id", "reservations.event_id"]),
        CheckConstraint("state IN ('available','held','sold')"),
        CheckConstraint(
            "(state = 'available' AND reservation_id IS NULL) OR (state IN ('held','sold') AND reservation_id IS NOT NULL)"
        ),
    )


class Order(Identity, Base):
    __tablename__ = "orders"
    reservation_id: Mapped[str] = mapped_column(ForeignKey("reservations.id"), unique=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), index=True)
    total_cents: Mapped[int] = mapped_column(Integer)
    fee_cents: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        CheckConstraint("status IN ('pending','paid','failed','cancelled','refunded')"),
        CheckConstraint("total_cents >= 0 AND fee_cents >= 0 AND fee_cents <= total_cents"),
    )


class Payment(Identity, Base):
    __tablename__ = "payments"
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"), unique=True)
    amount_cents: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    __table_args__ = (
        CheckConstraint("status IN ('pending','succeeded','failed','refunded')"),
        CheckConstraint("amount_cents >= 0"),
    )


class Ticket(Identity, Base):
    __tablename__ = "tickets"
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"), index=True)
    unit_id: Mapped[str] = mapped_column(ForeignKey("inventory_units.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), index=True)
    qr_token: Mapped[str] = mapped_column(String(100), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="valid")
    __table_args__ = (
        CheckConstraint("status IN ('valid','used','cancelled')"),
        Index(
            "uq_active_ticket_unit",
            "unit_id",
            unique=True,
            postgresql_where=text("status IN ('valid','used')"),
        ),
    )


class Scan(Identity, Base):
    __tablename__ = "scans"
    ticket_id: Mapped[str | None] = mapped_column(ForeignKey("tickets.id"))
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), index=True)
    operator_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    checkpoint: Mapped[str] = mapped_column(String(80))
    outcome: Mapped[str] = mapped_column(String(30))
    offline: Mapped[bool] = mapped_column(default=False)
    scanned_at: Mapped[object] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[object] = mapped_column(DateTime(timezone=True), default=now)


class Command(Identity, Base):
    __tablename__ = "commands"
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    scope: Mapped[str] = mapped_column(String(60))
    key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    response: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (UniqueConstraint("actor_id", "scope", "key"),)


class Audit(Identity, Base):
    __tablename__ = "audit"
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id"), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(80))
    subject_id: Mapped[str] = mapped_column(String(36))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[object] = mapped_column(DateTime(timezone=True), default=now)


class Stream(Identity, Base):
    __tablename__ = "streams"
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), unique=True)
    state: Mapped[str] = mapped_column(String(20), default="ready")
    __table_args__ = (CheckConstraint("state IN ('ready','live','ended')"),)


class Segment(Identity, Base):
    __tablename__ = "segments"
    stream_id: Mapped[str] = mapped_column(ForeignKey("streams.id"))
    sequence: Mapped[int] = mapped_column(Integer)
    filename: Mapped[str] = mapped_column(String(150))
    duration_ms: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint("stream_id", "sequence"), CheckConstraint("duration_ms > 0"))


class Playback(Identity, Base):
    __tablename__ = "playback_sessions"
    stream_id: Mapped[str] = mapped_column(ForeignKey("streams.id"), index=True)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[object] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[object] = mapped_column(DateTime(timezone=True), default=now)
