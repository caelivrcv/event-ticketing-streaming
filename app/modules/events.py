"""Administrative lifecycle commands; financial effects share the event transaction."""

from sqlalchemy import select
from app.models import Ticket, Reservation, InventoryUnit, Order, Payment
from app.security import roles, event_access
from app.errors import require
from app.commands import audit
from app.modules.commerce import refund


def cancel_event(db, user, event_id):
    roles(user, "org_admin")
    event = event_access(db, user, event_id, lock=True)
    if event.status == "cancelled":
        return {"id": event.id, "status": event.status}
    require(
        not db.scalar(select(Ticket.id).where(Ticket.event_id == event.id, Ticket.status == "used").limit(1)),
        "attendance_started",
        "Events with accepted entries require manual financial review before cancellation",
    )
    for order in db.scalars(select(Order).where(Order.event_id == event.id, Order.status == "paid")):
        refund(db, user, order.id)
    for reservation in db.scalars(
        select(Reservation).where(Reservation.event_id == event.id, Reservation.status == "held")
    ):
        reservation.status = "cancelled"
        for unit in db.scalars(select(InventoryUnit).where(InventoryUnit.reservation_id == reservation.id)):
            unit.state, unit.reservation_id = "available", None
        order = db.scalar(select(Order).where(Order.reservation_id == reservation.id))
        if order:
            order.status = "cancelled"
            db.scalar(select(Payment).where(Payment.order_id == order.id)).status = "failed"
    event.status = "cancelled"
    audit(db, user, event, "event.cancelled", event.id)
    db.flush()
    return {"id": event.id, "status": event.status}
