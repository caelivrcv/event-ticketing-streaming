from collections import Counter
from datetime import timedelta

from sqlalchemy import func, select

from app.db import now
from app.models import Event, InventoryUnit, Order, Payment, Playback, Scan, Stream


def report(db, organization_id=None):
    events = select(Event.id)
    if organization_id:
        events = events.where(Event.organization_id == organization_id)
    event_ids = list(db.scalars(events))
    orders = db.scalars(select(Order).where(Order.event_id.in_(event_ids))).all()
    paid = [o for o in orders if o.status == "paid"]
    refunded = [o for o in orders if o.status == "refunded"]
    gross = sum(o.total_cents for o in paid + refunded)
    refunds = sum(o.total_cents for o in refunded)
    fees = sum(o.fee_cents for o in paid)
    amounts = db.scalars(select(Payment).join(Order).where(Order.event_id.in_(event_ids))).all()
    payment_net = sum(p.amount_cents for p in amounts if p.status == "succeeded")
    inventory = dict(
        db.execute(
            select(InventoryUnit.state, func.count())
            .where(InventoryUnit.event_id.in_(event_ids))
            .group_by(InventoryUnit.state)
        ).all()
    )
    scans = dict(
        db.execute(
            select(Scan.outcome, func.count()).where(Scan.event_id.in_(event_ids)).group_by(Scan.outcome)
        ).all()
    )
    viewers = db.scalar(
        select(func.count())
        .select_from(Playback)
        .join(Stream)
        .where(
            Stream.event_id.in_(event_ids),
            Playback.expires_at > now(),
            Playback.heartbeat_at > now() - timedelta(seconds=90),
        )
    )
    return {
        "currency": "USD",
        "event_count": len(event_ids),
        "gross_cents": gross,
        "refund_cents": refunds,
        "net_cents": gross - refunds,
        "fee_cents": fees,
        "organizer_cents": gross - refunds - fees,
        "payment_net_cents": payment_net,
        "reconciled": payment_net == gross - refunds,
        "order_statuses": dict(Counter(o.status for o in orders)),
        "inventory": inventory,
        "attendance": scans.get("accepted", 0),
        "scan_outcomes": scans,
        "active_viewers": viewers,
    }
