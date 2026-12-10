"""Development-only fictional fixtures.

Supply STAGEPASS_DEMO_PASSWORD through the process environment before seeding.
Run ``python -m app.seed --reset-demo-passwords`` with a new environment value
to rotate existing demo accounts and revoke their sessions without changing
events, orders or tickets. Both operations are disabled outside development.
"""

import argparse
import os
from datetime import timedelta
from sqlalchemy import delete, select
from app.config import settings
from app.db import SessionLocal, now
from app.models import (
    Organization,
    AuthSession,
    User,
    Venue,
    Event,
    EventSession,
    TicketType,
    InventoryUnit,
    Stream,
    Segment,
)
from app.security import password_hash
from app.errors import require
from app.modules.reservations import reserve
from app.modules.commerce import checkout, confirm
from app.modules.access import check_in
from app.modules.streaming import checksum

DEMO_EMAILS = (
    "super@demo.test",
    "admin@aurora.test",
    "manager@aurora.test",
    "boxoffice@aurora.test",
    "entrance@aurora.test",
    "finance@aurora.test",
    "stream@aurora.test",
    "customer@demo.test",
    "admin@horizon.test",
)


def development_only():
    require(
        settings.app_env == "development",
        "seed_disabled",
        "Demo credential operations are restricted to APP_ENV=development",
    )


def demo_password():
    value = os.environ.get("STAGEPASS_DEMO_PASSWORD", "")
    require(
        12 <= len(value) <= 256 and value == value.strip(),
        "demo_password_required",
        "Set STAGEPASS_DEMO_PASSWORD to 12–256 characters without surrounding whitespace",
        422,
    )
    return value


def reset_demo_passwords(db):
    development_only()
    value = demo_password()
    users = db.scalars(select(User).where(User.email.in_(DEMO_EMAILS))).all()
    require(
        len(users) == len(DEMO_EMAILS),
        "demo_missing",
        "Initialize the complete demo before rotating its passwords",
    )
    for user in users:
        user.password_hash = password_hash(value)
    db.execute(delete(AuthSession).where(AuthSession.user_id.in_([user.id for user in users])))
    return len(users)


def seed(db):
    development_only()
    if db.scalar(select(User.id).where(User.email == "super@demo.test")):
        return False
    hashed = password_hash(demo_password())
    aurora = Organization(name="Aurora Arts Collective", fee_bps=500)
    horizon = Organization(name="Horizon Learning Guild", fee_bps=700)
    db.add_all([aurora, horizon])
    db.flush()
    accounts = [
        ("super@demo.test", "Sam Platform", "superadmin", None),
        ("admin@aurora.test", "Mara Organizer", "org_admin", aurora.id),
        ("manager@aurora.test", "Theo Events", "event_manager", aurora.id),
        ("boxoffice@aurora.test", "Rin Box Office", "box_office", aurora.id),
        ("entrance@aurora.test", "Jo Entrance", "entrance", aurora.id),
        ("finance@aurora.test", "Alex Finance", "finance", aurora.id),
        ("stream@aurora.test", "Nico Streaming", "streaming", aurora.id),
        ("customer@demo.test", "Casey Audience", "customer", None),
        ("admin@horizon.test", "Eli Horizon", "org_admin", horizon.id),
    ]
    users = {}
    for email, name, role, org in accounts:
        users[email] = User(email=email, name=name, role=role, organization_id=org, password_hash=hashed)
        db.add(users[email])
    venue = Venue(organization_id=aurora.id, name="The Lantern Hall", address="18 Lantern Walk, Fiction City")
    db.add(venue)
    db.flush()
    events = [
        Event(
            organization_id=aurora.id,
            venue_id=venue.id,
            title="An Evening of New Sound",
            description="An intimate night of original music at the Lantern Hall. Join the room or listen from home.",
            kind="hybrid",
            status="published",
            starts_at=now() + timedelta(days=14),
        ),
        Event(
            organization_id=aurora.id,
            venue_id=venue.id,
            title="The Makers Assembly",
            description="Meet the artists and makers shaping our fictional city's next chapter.",
            kind="physical",
            status="published",
            starts_at=now() + timedelta(days=21),
        ),
        Event(
            organization_id=horizon.id,
            title="Ideas Beyond the Horizon",
            description="A virtual gathering for curious minds, with a locally delivered media preview.",
            kind="virtual",
            status="published",
            starts_at=now() + timedelta(days=30),
        ),
    ]
    db.add_all(events)
    db.flush()
    for event in events:
        db.add(
            EventSession(
                event_id=event.id,
                title="Main session",
                starts_at=event.starts_at,
                ends_at=event.starts_at + timedelta(hours=2),
            )
        )
        reserved = TicketType(event_id=event.id, name="Hall seating", price_cents=3500, mode="reserved")
        general = TicketType(
            event_id=event.id,
            name="Online pass" if event.kind != "physical" else "Standing room",
            price_cents=1500,
            mode="general",
        )
        db.add_all([reserved, general])
        db.flush()
        if event.kind != "virtual":
            for row in "ABCD":
                for column in range(1, 9):
                    db.add(
                        InventoryUnit(
                            event_id=event.id,
                            ticket_type_id=reserved.id,
                            label=f"Hall {row}{column:02}",
                            accessible=row == "D" and column <= 2,
                        )
                    )
        for i in range(40):
            db.add(InventoryUnit(event_id=event.id, ticket_type_id=general.id, label=f"Pass {i + 1:03}"))
        if event.kind in ("hybrid", "virtual"):
            stream = Stream(event_id=event.id, state="ready")
            db.add(stream)
            db.flush()
            media = settings.media_root / "welcome.webm"
            if media.is_file():
                db.add(
                    Segment(
                        stream_id=stream.id,
                        sequence=0,
                        filename=media.name,
                        duration_ms=4000,
                        sha256=checksum(media),
                    )
                )
    db.flush()
    customer = users["customer@demo.test"]
    units = db.scalars(
        select(InventoryUnit).where(InventoryUnit.event_id == events[0].id).order_by(InventoryUnit.label)
    ).all()
    reservation = reserve(db, customer, events[0].id, [units[0].id], None, 1)
    order = checkout(db, customer, reservation["id"])
    result = confirm(db, customer, order["id"], "succeeded")
    check_in(
        db, users["entrance@aurora.test"], events[0].id, result["tickets"][0]["qr_token"], "Main entrance"
    )
    held = reserve(db, customer, events[0].id, [units[1].id], None, 1)
    checkout(db, customer, held["id"])
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reset-demo-passwords",
        action="store_true",
        help="Explicitly rotate existing demo account passwords and revoke their sessions",
    )
    args = parser.parse_args()
    development_only()
    with SessionLocal() as db, db.begin():
        if args.reset_demo_passwords:
            count = reset_demo_passwords(db)
            print(f"Updated {count} demo accounts and revoked their sessions; the password was not printed")
        else:
            created = seed(db)
            print(
                "Fictional demo created using the locally supplied password"
                if created
                else "Demo already exists; no changes made"
            )


if __name__ == "__main__":
    main()
