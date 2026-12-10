import hashlib
import io
from typing import Annotated

import qrcode
import qrcode.image.svg
from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse
from sqlalchemy import func, select

from app import schemas as s
from app import contracts as c
from app.commands import audit, execute, lock_command
from app.config import settings
from app.db import get_db, now
from app.errors import require
from app.models import (
    Audit,
    Event,
    EventSession,
    InventoryUnit,
    Order,
    Organization,
    Reservation,
    Scan,
    Segment,
    Stream,
    Ticket,
    TicketType,
    User,
    Venue,
)
from app.modules import access, commerce, reporting, reservations, streaming, events as lifecycle
from app.security import current_user, event_access, login, password_hash, roles, tenant

router = APIRouter(
    prefix="/api/v1", responses={status: {"model": c.ErrorResponse} for status in (401, 403, 404, 409, 422)}
)
DB = Annotated[object, Depends(get_db, scope="function")]
Actor = Annotated[User, Depends(current_user, scope="function")]
Key = Annotated[str | None, Header(alias="Idempotency-Key")]


def data(model, exclude=()):
    return jsonable_encoder(
        {
            c.name: getattr(model, c.name)
            for c in model.__table__.columns
            if c.name not in {"password_hash", "token_hash", *exclude}
        }
    )


def page(db, query, offset, limit, exclude=()):
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    return {
        "items": [data(row, exclude) for row in db.scalars(query.offset(offset).limit(limit))],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@router.post("/auth/login", tags=["identity"])
def sign_in(body: s.Login, response: Response, db: DB):
    user, auth, token = login(db, body.email, body.password)
    response.set_cookie(
        "session",
        token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        max_age=settings.session_seconds,
    )
    response.set_cookie(
        "csrf", auth.csrf, secure=settings.cookie_secure, samesite="strict", max_age=settings.session_seconds
    )
    response.headers["Cache-Control"] = "no-store"
    return {"user": data(user), "access_token": token, "token_type": "bearer", "csrf_token": auth.csrf}


@router.get("/auth/me", tags=["identity"])
def me(user: Actor):
    return data(user)


@router.post("/auth/logout", tags=["identity"])
def sign_out(request: Request, response: Response, user: Actor, db: DB):
    db.delete(request.state.auth)
    response.delete_cookie("session")
    response.delete_cookie("csrf")
    return {"status": "signed_out"}


@router.get("/organizations", tags=["platform"])
def organizations(user: Actor, db: DB):
    roles(user, "org_admin", "event_manager", "box_office", "entrance", "finance", "streaming")
    query = select(Organization).order_by(Organization.name)
    if user.role != "superadmin":
        query = query.where(Organization.id == user.organization_id)
    return {"items": [data(o) for o in db.scalars(query)]}


@router.post("/organizations", tags=["platform"], status_code=201)
def create_organization(body: s.OrganizationCreate, user: Actor, db: DB):
    roles(user, "superadmin")
    organization = Organization(**body.model_dump())
    db.add(organization)
    db.flush()
    audit(db, user, None, "organization.created", organization.id)
    return data(organization)


@router.get("/users", tags=["platform"])
def users(user: Actor, db: DB, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    roles(user, "org_admin")
    query = select(User).order_by(User.email)
    if user.role != "superadmin":
        query = query.where(User.organization_id == user.organization_id)
    return page(db, query, offset, limit)


@router.post("/users", tags=["platform"], status_code=201)
def create_user(body: s.UserCreate, user: Actor, db: DB):
    roles(user, "org_admin")
    tenant(user, body.organization_id)
    require(db.get(Organization, body.organization_id), "not_found", "Organization not found", 404)
    values = body.model_dump(exclude={"password"})
    values["email"] = body.email.lower()
    account = User(**values, password_hash=password_hash(body.password))
    db.add(account)
    db.flush()
    audit(db, user, None, "user.created", account.id, role=account.role)
    return data(account)


@router.get("/venues", tags=["venues"])
def venues(user: Actor, db: DB):
    roles(user, "org_admin", "event_manager")
    query = select(Venue).order_by(Venue.name)
    if user.role != "superadmin":
        query = query.where(Venue.organization_id == user.organization_id)
    return {"items": [data(v) for v in db.scalars(query)]}


@router.post("/venues", tags=["venues"], status_code=201)
def create_venue(body: s.VenueCreate, user: Actor, db: DB):
    roles(user, "org_admin", "event_manager")
    tenant(user, body.organization_id)
    require(db.get(Organization, body.organization_id), "not_found", "Organization not found", 404)
    venue = Venue(**body.model_dump())
    db.add(venue)
    db.flush()
    audit(db, user, None, "venue.created", venue.id)
    return data(venue)


@router.get("/events", tags=["events"])
def events(
    db: DB,
    q: str = Query("", max_length=150),
    kind: str | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(30, ge=1, le=100),
):
    query = (
        select(Event)
        .where(Event.status == "published", Event.title.ilike(f"%{q}%"))
        .order_by(Event.starts_at, Event.id)
    )
    if kind:
        query = query.where(Event.kind == kind)
    return page(db, query, offset, limit)


@router.get("/manage/events", tags=["events"])
def managed_events(
    user: Actor,
    db: DB,
    status: str | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
):
    roles(user, "org_admin", "event_manager", "box_office", "entrance", "finance", "streaming")
    query = select(Event).order_by(Event.starts_at, Event.id)
    if user.role != "superadmin":
        query = query.where(Event.organization_id == user.organization_id)
    if status:
        query = query.where(Event.status == status)
    return page(db, query, offset, limit)


@router.post("/events", tags=["events"], status_code=201)
def create_event(body: s.EventCreate, user: Actor, db: DB):
    roles(user, "org_admin", "event_manager")
    tenant(user, body.organization_id)
    require(db.get(Organization, body.organization_id), "not_found", "Organization not found", 404)
    if body.kind in ("physical", "hybrid"):
        require(body.venue_id, "venue_required", "Choose a venue", 422)
    if body.venue_id:
        venue = db.get(Venue, body.venue_id)
        require(
            venue and venue.organization_id == body.organization_id,
            "invalid_venue",
            "Venue is not in this organization",
            422,
        )
    event = Event(**body.model_dump())
    db.add(event)
    db.flush()
    audit(db, user, event, "event.created", event.id)
    return data(event)


def event_details(db, event):
    output = data(event)
    output["ticket_types"] = [
        data(t)
        for t in db.scalars(
            select(TicketType).where(TicketType.event_id == event.id).order_by(TicketType.name)
        )
    ]
    output["sessions"] = [
        data(t)
        for t in db.scalars(
            select(EventSession).where(EventSession.event_id == event.id).order_by(EventSession.starts_at)
        )
    ]
    units = db.scalars(
        select(InventoryUnit).where(InventoryUnit.event_id == event.id).order_by(InventoryUnit.label)
    ).all()
    active = set(
        db.scalars(
            select(Reservation.id).where(
                Reservation.event_id == event.id, Reservation.status == "held", Reservation.expires_at > now()
            )
        )
    )
    output["units"] = [
        {
            "id": u.id,
            "label": u.label,
            "ticket_type_id": u.ticket_type_id,
            "accessible": u.accessible,
            "state": "available" if u.state == "held" and u.reservation_id not in active else u.state,
        }
        for u in units
    ]
    output["venue"] = data(db.get(Venue, event.venue_id)) if event.venue_id else None
    stream = db.scalar(select(Stream).where(Stream.event_id == event.id))
    output["stream"] = data(stream) if stream else None
    return output


@router.get("/events/{event_id}", tags=["events"])
def event_detail(event_id: str, db: DB):
    event = db.get(Event, event_id)
    require(event and event.status == "published", "not_found", "Event not found", 404)
    return event_details(db, event)


@router.get("/manage/events/{event_id}", tags=["events"])
def manage_event(event_id: str, user: Actor, db: DB):
    roles(user, "org_admin", "event_manager", "box_office", "entrance", "finance", "streaming")
    return event_details(db, event_access(db, user, event_id))


def draft(db, user, event_id):
    roles(user, "org_admin", "event_manager")
    event = event_access(db, user, event_id, lock=True)
    require(event.status == "draft", "event_locked", "Only draft events can be configured")
    return event


@router.post("/events/{event_id}/sessions", tags=["events"], status_code=201)
def create_session(event_id: str, body: s.SessionCreate, user: Actor, db: DB):
    event = draft(db, user, event_id)
    require(body.ends_at > body.starts_at, "invalid_schedule", "End must follow start", 422)
    session = EventSession(event_id=event.id, **body.model_dump())
    db.add(session)
    db.flush()
    audit(db, user, event, "session.created", session.id)
    return data(session)


@router.post("/events/{event_id}/ticket-types", tags=["inventory"], status_code=201)
def create_type(event_id: str, body: s.TypeCreate, user: Actor, db: DB):
    event = draft(db, user, event_id)
    quantity = body.rows * body.seats_per_row if body.mode == "reserved" else body.quantity
    existing = db.scalar(
        select(func.count()).select_from(InventoryUnit).where(InventoryUnit.event_id == event.id)
    )
    require(
        existing + quantity <= 5000,
        "capacity_limit",
        "Initial release supports up to 5,000 units per event",
        422,
    )
    ticket_type = TicketType(event_id=event.id, name=body.name, mode=body.mode, price_cents=body.price_cents)
    db.add(ticket_type)
    db.flush()
    labels = (
        [
            f"{body.section} {chr(65 + r)}{c + 1:02d}"
            for r in range(body.rows)
            for c in range(body.seats_per_row)
        ]
        if body.mode == "reserved"
        else [f"{body.section} GA{i + 1:04d}" for i in range(quantity)]
    )
    for label in labels:
        db.add(
            InventoryUnit(
                event_id=event.id, ticket_type_id=ticket_type.id, label=label, accessible=body.accessible
            )
        )
    db.flush()
    audit(db, user, event, "inventory.created", ticket_type.id, quantity=quantity)
    return data(ticket_type)


@router.post("/events/{event_id}/publish", tags=["events"])
def publish(event_id: str, user: Actor, db: DB):
    event = draft(db, user, event_id)
    require(
        db.scalar(select(InventoryUnit.id).where(InventoryUnit.event_id == event.id).limit(1)),
        "inventory_required",
        "Add ticket inventory first",
    )
    require(
        db.scalar(select(EventSession.id).where(EventSession.event_id == event.id).limit(1)),
        "schedule_required",
        "Add a session first",
    )
    if event.kind in ("virtual", "hybrid"):
        require(
            db.scalar(select(Stream.id).where(Stream.event_id == event.id)),
            "stream_required",
            "Configure a stream first",
        )
    event.status = "published"
    audit(db, user, event, "event.published", event.id)
    return data(event)


@router.post("/events/{event_id}/cancel", tags=["events"])
def cancel_event(event_id: str, user: Actor, db: DB, idempotency_key: Key = None):
    return execute(
        db,
        user,
        "event-cancel",
        idempotency_key,
        {"id": event_id},
        lambda: lifecycle.cancel_event(db, user, event_id),
    )


@router.post(
    "/events/{event_id}/reservations",
    tags=["reservations"],
    status_code=201,
    response_model=c.HeldReservation,
)
def reserve(event_id: str, body: s.Reserve, user: Actor, db: DB, idempotency_key: Key = None):
    return execute(
        db,
        user,
        "reserve",
        idempotency_key,
        {"event_id": event_id, **body.model_dump()},
        lambda: reservations.reserve(db, user, event_id, **body.model_dump()),
    )


@router.post("/reservations/{reservation_id}/cancel", tags=["reservations"])
def cancel(reservation_id: str, user: Actor, db: DB, idempotency_key: Key = None):
    return execute(
        db,
        user,
        "cancel",
        idempotency_key,
        {"id": reservation_id},
        lambda: reservations.cancel(db, user, reservation_id),
    )


@router.get("/reservations", tags=["reservations"])
def my_reservations(user: Actor, db: DB, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    return page(
        db,
        select(Reservation).where(Reservation.user_id == user.id).order_by(Reservation.created_at.desc()),
        offset,
        limit,
    )


@router.post("/checkout", tags=["commerce"], status_code=201, response_model=c.OrderDetail)
def checkout(body: s.Checkout, user: Actor, db: DB, idempotency_key: Key = None):
    return execute(
        db,
        user,
        "checkout",
        idempotency_key,
        body.model_dump(),
        lambda: commerce.checkout(db, user, body.reservation_id),
    )


@router.post("/orders/{order_id}/confirm", tags=["commerce"], response_model=c.OrderDetail)
def confirm(order_id: str, body: s.Confirm, user: Actor, db: DB, idempotency_key: Key = None):
    return execute(
        db,
        user,
        "confirm",
        idempotency_key,
        {"id": order_id, **body.model_dump()},
        lambda: commerce.confirm(db, user, order_id, body.outcome),
    )


@router.get("/orders", tags=["commerce"])
def my_orders(user: Actor, db: DB, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    return page(
        db, select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc()), offset, limit
    )


@router.get("/orders/{order_id}", tags=["commerce"], response_model=c.OrderDetail)
def order_detail(order_id: str, user: Actor, db: DB):
    order = db.get(Order, order_id)
    require(order and order.user_id == user.id, "not_found", "Order not found", 404)
    return commerce.order_data(db, order)


@router.post("/orders/{order_id}/refund", tags=["commerce"])
def refund(order_id: str, user: Actor, db: DB, idempotency_key: Key = None):
    return execute(
        db, user, "refund", idempotency_key, {"id": order_id}, lambda: commerce.refund(db, user, order_id)
    )


@router.get("/tickets", tags=["tickets"])
def my_tickets(user: Actor, db: DB, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    result = page(db, select(Ticket).where(Ticket.user_id == user.id).order_by(Ticket.id), offset, limit)
    for item in result["items"]:
        unit, event = db.get(InventoryUnit, item["unit_id"]), db.get(Event, item["event_id"])
        item.update(unit_label=unit.label, event_title=event.title, event_kind=event.kind)
    return result


@router.get("/tickets/{ticket_id}/qr", tags=["tickets"])
def qr(ticket_id: str, user: Actor, db: DB):
    ticket = db.get(Ticket, ticket_id)
    require(ticket and ticket.user_id == user.id, "not_found", "Ticket not found", 404)
    buffer = io.BytesIO()
    qrcode.make(ticket.qr_token, image_factory=qrcode.image.svg.SvgPathImage).save(buffer)
    return Response(buffer.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@router.post("/events/{event_id}/check-in", tags=["access"], response_model=c.ScanResult)
def check_in(event_id: str, body: s.ScanInput, user: Actor, db: DB, idempotency_key: Key = None):
    return execute(
        db,
        user,
        "check-in",
        idempotency_key,
        {"event": event_id, **body.model_dump(mode="json")},
        lambda: access.check_in(
            db, user, event_id, body.qr_token, body.checkpoint, scanned_at=body.scanned_at
        ),
    )


@router.get("/events/{event_id}/access-manifest", tags=["access"])
def access_manifest(event_id: str, user: Actor, db: DB):
    roles(user, "entrance", "org_admin", "box_office")
    event = event_access(db, user, event_id)
    tickets = db.scalars(select(Ticket).where(Ticket.event_id == event.id)).all()
    return {
        "event_id": event.id,
        "generated_at": now(),
        "tickets": [
            {
                "id": t.id,
                "token_hash": hashlib.sha256(t.qr_token.encode()).hexdigest(),
                "status": t.status if event.status == "published" else "cancelled",
            }
            for t in tickets
        ],
    }


@router.post("/events/{event_id}/offline-sync", tags=["access"])
def offline_sync(event_id: str, body: s.OfflineSync, user: Actor, db: DB):
    roles(user, "entrance", "org_admin", "box_office")
    event_access(db, user, event_id)  # Validate tenant before looking up persisted command responses.
    # Acquire ALL command locks before taking the event lock. Sorting only inside
    # the execution loop would allow command/event lock cycles across batches.
    for scan in sorted(body.scans, key=lambda item: item.scan_id):
        lock_command(db, user, "offline-scan", scan.scan_id)
    results = {}
    for scan in sorted(body.scans, key=lambda item: item.scan_id):
        payload = {"event": event_id, **scan.model_dump(mode="json")}
        results[scan.scan_id] = execute(
            db,
            user,
            "offline-scan",
            scan.scan_id,
            payload,
            lambda scan=scan: access.check_in(
                db, user, event_id, scan.qr_token, scan.checkpoint, True, scan.scanned_at
            ),
        )
    return {"items": [{"scan_id": scan.scan_id, **results[scan.scan_id]} for scan in body.scans]}


@router.get("/reports", tags=["reporting"])
def reports(user: Actor, db: DB):
    roles(user, "org_admin", "finance", "event_manager")
    return reporting.report(db, None if user.role == "superadmin" else user.organization_id)


@router.get("/manage/{resource}", tags=["operations"])
def operations(
    resource: str,
    user: Actor,
    db: DB,
    status: str | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
):
    allowed = {
        "reservations": (Reservation, ["org_admin", "event_manager", "box_office"]),
        "orders": (Order, ["org_admin", "finance", "box_office"]),
        "scans": (Scan, ["org_admin", "entrance", "box_office"]),
        "streams": (Stream, ["org_admin", "streaming"]),
    }
    require(resource in allowed, "not_found", "Resource not found", 404)
    model, permissions = allowed[resource]
    roles(user, *permissions)
    query = select(model).join(Event, model.event_id == Event.id).order_by(model.id)
    if user.role != "superadmin":
        query = query.where(Event.organization_id == user.organization_id)
    if status and hasattr(model, "status"):
        query = query.where(model.status == status)
    return page(db, query, offset, limit)


@router.get("/audit", tags=["reporting"])
def audits(user: Actor, db: DB, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    roles(user, "org_admin", "finance")
    query = select(Audit).order_by(Audit.created_at.desc(), Audit.id)
    if user.role != "superadmin":
        query = query.where(Audit.organization_id == user.organization_id)
    return page(db, query, offset, limit)


@router.post("/events/{event_id}/stream", tags=["streaming"], status_code=201)
def configure_stream(event_id: str, user: Actor, db: DB):
    roles(user, "org_admin", "streaming", "event_manager")
    event = event_access(db, user, event_id, lock=True)
    require(
        event.kind in ("virtual", "hybrid"), "invalid_event", "Streaming requires a virtual or hybrid event"
    )
    stream = db.scalar(select(Stream).where(Stream.event_id == event.id))
    if not stream:
        stream = Stream(event_id=event.id)
        db.add(stream)
        db.flush()
        audit(db, user, event, "stream.configured", stream.id)
    return data(stream)


@router.put("/events/{event_id}/stream/state", tags=["streaming"])
def stream_state(event_id: str, body: s.StreamState, user: Actor, db: DB):
    roles(user, "org_admin", "streaming")
    event = event_access(db, user, event_id, lock=True)
    stream = db.scalar(select(Stream).where(Stream.event_id == event.id))
    require(stream, "not_found", "Configure a stream first", 404)
    transitions = {
        "ready": {"ready", "live", "ended"},
        "live": {"live", "ended"},
        "ended": {"ended", "ready"},
    }
    require(
        body.state in transitions[stream.state],
        "invalid_transition",
        "Stream state transition is not allowed",
    )
    stream.state = body.state
    audit(db, user, event, "stream." + body.state, stream.id)
    return data(stream)


@router.post("/events/{event_id}/stream/segments", tags=["streaming"], status_code=201)
def catalog_segment(event_id: str, body: s.CatalogSegment, user: Actor, db: DB):
    roles(user, "org_admin", "streaming")
    event = event_access(db, user, event_id, lock=True)
    stream = db.scalar(select(Stream).where(Stream.event_id == event.id))
    require(stream, "not_found", "Configure a stream first", 404)
    candidate = Segment(stream_id=stream.id, **body.model_dump())
    path = streaming.segment_path(candidate)
    candidate.sha256 = streaming.checksum(path)
    db.add(candidate)
    db.flush()
    audit(db, user, event, "segment.cataloged", candidate.id)
    return data(candidate)


@router.post("/events/{event_id}/playback", tags=["streaming"], response_model=c.PlaybackSession)
def playback(event_id: str, user: Actor, db: DB):
    return streaming.open_playback(db, user, event_id)


def playback_token(request):
    return request.headers.get("x-playback-token", "") or request.query_params.get("token", "")


@router.get("/playback/{playback_id}/manifest", tags=["streaming"])
def manifest(playback_id: str, request: Request, user: Actor, db: DB):
    session = streaming.authorize(db, user, playback_id, playback_token(request))
    return streaming.manifest(db, session)


@router.get("/playback/{playback_id}/segments/{segment_id}", tags=["streaming"])
def media_segment(playback_id: str, segment_id: str, request: Request, user: Actor, db: DB):
    session = streaming.authorize(db, user, playback_id, playback_token(request))
    segment = db.get(Segment, segment_id)
    require(segment and segment.stream_id == session.stream_id, "not_found", "Segment not found", 404)
    path = streaming.segment_path(segment)
    require(
        streaming.checksum(path) == segment.sha256,
        "media_corrupt",
        "Media integrity check failed",
        503,
    )
    return FileResponse(path, media_type="video/webm", headers={"Cache-Control": "private, no-store"})


@router.post("/playback/{playback_id}/heartbeat", tags=["streaming"])
def heartbeat(playback_id: str, request: Request, user: Actor, db: DB):
    session = streaming.authorize(db, user, playback_id, playback_token(request))
    session.heartbeat_at = now()
    return {"id": session.id, "expires_at": session.expires_at}
