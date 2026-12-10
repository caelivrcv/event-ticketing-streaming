from datetime import timedelta

from sqlalchemy import select

from app.commands import audit
from app.db import now
from app.errors import require
from app.models import Scan, Ticket
from app.security import event_access, roles


def check_in(db, user, event_id, token, checkpoint, offline=False, scanned_at=None):
    roles(user, "entrance", "org_admin", "box_office")
    event = event_access(db, user, event_id, lock=True)
    timestamp = scanned_at or now()
    require(
        timestamp <= now() + timedelta(minutes=5), "invalid_scan_time", "Scan timestamp is in the future", 422
    )
    ticket = db.scalar(
        select(Ticket).where(Ticket.qr_token == token, Ticket.event_id == event.id).with_for_update()
    )
    outcome = "invalid"
    if ticket:
        if event.status == "cancelled" or ticket.status == "cancelled":
            outcome = "cancelled"
        elif ticket.status == "used":
            outcome = "duplicate"
        else:
            ticket.status = "used"
            outcome = "accepted"
    scan = Scan(
        ticket_id=ticket.id if ticket else None,
        event_id=event.id,
        operator_id=user.id,
        checkpoint=checkpoint,
        outcome=outcome,
        offline=offline,
        scanned_at=timestamp,
    )
    db.add(scan)
    db.flush()
    audit(db, user, event, "access." + outcome, scan.id, offline=offline, checkpoint=checkpoint)
    return {
        "id": scan.id,
        "outcome": outcome,
        "ticket_id": scan.ticket_id,
        "received_at": scan.received_at,
        "offline": offline,
    }
