from sqlalchemy import select

from app.commands import audit
from app.errors import require
from app.models import InventoryUnit, Order, Payment, Reservation, Ticket, Event
from app.modules.reservations import expire_event
from app.modules.ticketing import issue
from app.modules.payments import processor
from app.security import event_access, roles, tenant


def own_order(db, user, order_id):
    order = db.get(Order, order_id)
    require(order and order.user_id == user.id, "not_found", "Order not found", 404)
    event = db.scalar(select(Event).where(Event.id == order.event_id).with_for_update())
    db.refresh(order)
    return order, event


def checkout(db, user, reservation_id):
    reservation = db.get(Reservation, reservation_id)
    require(reservation and reservation.user_id == user.id, "not_found", "Reservation not found", 404)
    event = db.scalar(select(Event).where(Event.id == reservation.event_id).with_for_update())
    db.refresh(reservation)
    expire_event(db, event.id)
    existing = db.scalar(select(Order).where(Order.reservation_id == reservation.id))
    if existing:
        return order_data(db, existing)
    require(reservation.status == "held", "reservation_expired", "Reservation is no longer active")
    order = Order(
        event_id=event.id,
        reservation_id=reservation.id,
        user_id=user.id,
        total_cents=reservation.total_cents,
        fee_cents=(reservation.total_cents * reservation.fee_bps + 5000) // 10000,
    )
    db.add(order)
    db.flush()
    db.add(Payment(order_id=order.id, amount_cents=order.total_cents))
    db.flush()
    audit(db, user, event, "checkout.started", order.id)
    return order_data(db, order)


def order_data(db, order):
    payment = db.scalar(select(Payment).where(Payment.order_id == order.id))
    tickets = db.scalars(select(Ticket).where(Ticket.order_id == order.id).order_by(Ticket.id)).all()
    return {
        "id": order.id,
        "event_id": order.event_id,
        "status": order.status,
        "total_cents": order.total_cents,
        "fee_cents": order.fee_cents,
        "currency": "USD",
        "expires_at": db.get(Reservation, order.reservation_id).expires_at,
        "payment": {"id": payment.id, "status": payment.status},
        "tickets": [
            {"id": t.id, "unit_id": t.unit_id, "qr_token": t.qr_token, "status": t.status} for t in tickets
        ],
    }


def confirm(db, user, order_id, outcome):
    order, event = own_order(db, user, order_id)
    expire_event(db, event.id)
    if order.status == "paid":
        return order_data(db, order)
    require(
        order.status in ("pending", "failed"),
        "invalid_transition",
        "Order cannot be paid in its current state",
    )
    reservation = db.get(Reservation, order.reservation_id)
    require(
        reservation.status == "held" and event.status == "published",
        "reservation_expired",
        "Reservation is no longer active",
    )
    payment = db.scalar(select(Payment).where(Payment.order_id == order.id))
    processor.confirm(payment, outcome)
    if outcome == "failed":
        order.status, payment.status = "failed", "failed"
        audit(db, user, event, "payment.failed", order.id)
    else:
        units = db.scalars(
            select(InventoryUnit)
            .where(InventoryUnit.reservation_id == reservation.id)
            .order_by(InventoryUnit.id)
            .with_for_update()
        ).all()
        require(
            units and all(u.state == "held" for u in units),
            "inventory_conflict",
            "Reserved inventory is inconsistent",
        )
        order.status, payment.status, reservation.status = "paid", "succeeded", "confirmed"
        for unit in units:
            unit.state = "sold"
        issue(db, order, units)
        audit(db, user, event, "payment.succeeded", order.id, amount_cents=order.total_cents)
    db.flush()
    return order_data(db, order)


def refund(db, user, order_id):
    roles(user, "org_admin", "finance")
    order = db.get(Order, order_id)
    require(order, "not_found", "Order not found", 404)
    event = event_access(db, user, order.event_id, lock=True)
    tenant(user, event.organization_id)
    db.refresh(order)
    if order.status == "refunded":
        return {"id": order.id, "status": order.status}
    require(order.status == "paid", "invalid_transition", "Only paid orders can be refunded")
    tickets = db.scalars(select(Ticket).where(Ticket.order_id == order.id).with_for_update()).all()
    require(all(t.status != "used" for t in tickets), "already_attended", "Used tickets cannot be refunded")
    order.status = "refunded"
    db.get(Reservation, order.reservation_id).status = "refunded"
    db.scalar(select(Payment).where(Payment.order_id == order.id)).status = "refunded"
    for ticket in tickets:
        ticket.status = "cancelled"
        unit = db.get(InventoryUnit, ticket.unit_id)
        unit.state, unit.reservation_id = "available", None
    audit(db, user, event, "order.refunded", order.id, amount_cents=order.total_cents)
    db.flush()
    return {"id": order.id, "status": order.status}
