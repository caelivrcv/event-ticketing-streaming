"""Ticket issuance participates in the payment transaction; never enqueue it separately."""

import secrets
from sqlalchemy import select
from app.models import Ticket
from app.errors import require


def issue(db, order, units):
    existing = db.scalars(select(Ticket).where(Ticket.order_id == order.id)).all()
    if existing:
        require(
            {t.unit_id for t in existing} == {u.id for u in units},
            "issuance_conflict",
            "Order ticket inventory is inconsistent",
        )
        return existing
    tickets = [
        Ticket(
            order_id=order.id,
            unit_id=unit.id,
            event_id=order.event_id,
            user_id=order.user_id,
            qr_token=secrets.token_urlsafe(32),
        )
        for unit in units
    ]
    db.add_all(tickets)
    db.flush()  # Partial unique index forbids a second live ticket for a unit.
    return tickets
