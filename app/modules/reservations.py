"""Lock order: idempotency command → event → inventory/order/ticket.

An event row is the serialization boundary for this initial release. Every writer
must take it, including expiry and refunds. PostgreSQL READ COMMITTED is required.
"""

from datetime import timedelta

from sqlalchemy import select

from app.commands import audit
from app.config import settings
from app.db import now
from app.errors import require
from app.models import InventoryUnit, Order, Organization, Payment, Reservation, TicketType, Event
from app.security import event_access, roles


def expire_event(db, event_id):
    expired = db.scalars(
        select(Reservation).where(
            Reservation.event_id == event_id, Reservation.status == "held", Reservation.expires_at <= now()
        )
    ).all()
    for reservation in expired:
        reservation.status = "expired"
        for unit in db.scalars(select(InventoryUnit).where(InventoryUnit.reservation_id == reservation.id)):
            unit.state, unit.reservation_id = "available", None
        order = db.scalar(select(Order).where(Order.reservation_id == reservation.id))
        if order and order.status in ("pending", "failed"):
            order.status = "cancelled"
            payment = db.scalar(select(Payment).where(Payment.order_id == order.id))
            if payment.status == "pending":
                payment.status = "failed"
    db.flush()
    return len(expired)


def reserve(db, user, event_id, unit_ids, ticket_type_id, quantity):
    roles(user, "customer", "box_office", "org_admin")
    event = event_access(db, user, event_id, public=True, lock=True)
    require(event.status == "published", "event_unavailable", "Event is not open for booking")
    if user.role != "customer":
        from app.security import tenant

        tenant(user, event.organization_id)
    expire_event(db, event.id)
    require(
        not unit_ids or len(set(unit_ids)) == len(unit_ids),
        "duplicate_seat",
        "Select each seat only once",
        422,
    )
    if unit_ids:
        require(
            not ticket_type_id and quantity == 1,
            "invalid_selection",
            "Select seats or a general admission quantity",
            422,
        )
        units = db.scalars(
            select(InventoryUnit)
            .join(TicketType)
            .where(
                InventoryUnit.event_id == event.id,
                InventoryUnit.id.in_(unit_ids),
                TicketType.mode == "reserved",
            )
            .order_by(InventoryUnit.id)
            .with_for_update(of=InventoryUnit)
        ).all()
        require(len(units) == len(unit_ids), "invalid_seat", "Seat does not belong to this event", 422)
    else:
        kind = db.get(TicketType, ticket_type_id)
        require(
            kind and kind.event_id == event.id and kind.mode == "general",
            "invalid_category",
            "Select a general admission category",
            422,
        )
        units = db.scalars(
            select(InventoryUnit)
            .where(
                InventoryUnit.event_id == event.id,
                InventoryUnit.ticket_type_id == kind.id,
                InventoryUnit.state == "available",
            )
            .order_by(InventoryUnit.id)
            .limit(quantity)
            .with_for_update()
        ).all()
        require(len(units) == quantity, "sold_out", "Not enough tickets remain")
    require(
        all(unit.state == "available" for unit in units),
        "seat_unavailable",
        "One or more seats are no longer available",
    )
    prices = {
        t.id: t.price_cents for t in db.scalars(select(TicketType).where(TicketType.event_id == event.id))
    }
    organization = db.get(Organization, event.organization_id)
    reservation = Reservation(
        event_id=event.id,
        user_id=user.id,
        status="held",
        expires_at=now() + timedelta(seconds=settings.reservation_seconds),
        total_cents=sum(prices[u.ticket_type_id] for u in units),
        fee_bps=organization.fee_bps,
    )
    db.add(reservation)
    db.flush()
    for unit in units:
        unit.state, unit.reservation_id = "held", reservation.id
    audit(db, user, event, "reservation.created", reservation.id, units=[u.id for u in units])
    return {
        "id": reservation.id,
        "status": reservation.status,
        "total_cents": reservation.total_cents,
        "currency": "USD",
        "expires_at": reservation.expires_at,
        "unit_ids": [u.id for u in units],
    }


def cancel(db, user, reservation_id):
    reservation = db.get(Reservation, reservation_id)
    require(reservation and reservation.user_id == user.id, "not_found", "Reservation not found", 404)
    event = db.scalar(select(Event).where(Event.id == reservation.event_id).with_for_update())
    db.refresh(reservation)
    expire_event(db, event.id)
    require(
        reservation.status in ("held", "cancelled", "expired"),
        "invalid_transition",
        "Paid reservations must be refunded",
    )
    if reservation.status == "held":
        reservation.status = "cancelled"
        for unit in db.scalars(select(InventoryUnit).where(InventoryUnit.reservation_id == reservation.id)):
            unit.state, unit.reservation_id = "available", None
        order = db.scalar(select(Order).where(Order.reservation_id == reservation.id))
        if order:
            order.status = "cancelled"
            db.scalar(select(Payment).where(Payment.order_id == order.id)).status = "failed"
        audit(db, user, event, "reservation.cancelled", reservation.id)
    return {"id": reservation.id, "status": reservation.status}
