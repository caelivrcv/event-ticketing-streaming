from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
import pytest
from app.db import now
from app.models import Ticket, InventoryUnit, Order
from app.modules.ticketing import issue
from conftest import command


def virtual_purchase(customer):
    event = next(e for e in customer.get("/api/v1/events").json()["items"] if e["kind"] == "virtual")
    detail = customer.get("/api/v1/events/" + event["id"]).json()
    category = next(t for t in detail["ticket_types"] if t["mode"] == "general")
    held = command(customer, f"/events/{event['id']}/reservations", {"ticket_type_id": category["id"]}).json()
    order = command(customer, "/checkout", {"reservation_id": held["id"]}).json()
    return event, command(customer, f"/orders/{order['id']}/confirm").json()


def test_refund_immediately_revokes_playback(customer, clients):
    event, order = virtual_purchase(customer)
    playback = customer.post(f"/api/v1/events/{event['id']}/playback").json()
    assert command(clients("admin@horizon.test"), f"/orders/{order['id']}/refund").status_code == 200
    response = customer.get(
        f"/api/v1/playback/{playback['id']}/manifest", headers={"X-Playback-Token": playback["token"]}
    )
    assert response.status_code == 403 and response.json()["error"]["code"] == "playback_revoked"


def test_event_cancellation_refunds_and_closes_sales(customer, clients, db):
    event, order = virtual_purchase(customer)
    detail = customer.get("/api/v1/events/" + event["id"]).json()
    category = next(t for t in detail["ticket_types"] if t["mode"] == "general")
    held = command(customer, f"/events/{event['id']}/reservations", {"ticket_type_id": category["id"]}).json()
    pending = command(customer, "/checkout", {"reservation_id": held["id"]}).json()
    admin = clients("admin@horizon.test")
    response = command(admin, f"/events/{event['id']}/cancel", key="cancel-this-event")
    assert response.status_code == 200 and response.json()["status"] == "cancelled"
    assert command(admin, f"/events/{event['id']}/cancel", key="cancel-this-event").json() == response.json()
    assert customer.get("/api/v1/events/" + event["id"]).status_code == 404
    assert customer.get("/api/v1/orders/" + order["id"]).json()["status"] == "refunded"
    assert customer.get("/api/v1/orders/" + pending["id"]).json()["status"] == "cancelled"
    assert command(customer, f"/orders/{pending['id']}/confirm").status_code == 409
    assert customer.post(f"/api/v1/events/{event['id']}/playback").status_code == 404
    assert admin.get("/api/v1/reports").json()["reconciled"]


def test_cannot_cancel_after_attendance(clients, event):
    response = command(clients("admin@aurora.test"), f"/events/{event['id']}/cancel")
    assert response.status_code == 409 and response.json()["error"]["code"] == "attendance_started"


def test_database_unique_live_ticket_guard(customer, db):
    _, order = virtual_purchase(customer)
    ticket = db.get(Ticket, order["tickets"][0]["id"])
    duplicate = Ticket(
        order_id=ticket.order_id,
        unit_id=ticket.unit_id,
        user_id=ticket.user_id,
        event_id=ticket.event_id,
        qr_token="different-token",
    )
    db.add(duplicate)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    assert (
        db.scalar(
            select(func.count())
            .select_from(Ticket)
            .where(Ticket.unit_id == ticket.unit_id, Ticket.status == "valid")
        )
        == 1
    )


def test_issue_is_naturally_idempotent(customer, db):
    _, order = virtual_purchase(customer)
    persisted = db.get(Order, order["id"])
    units = db.scalars(
        select(InventoryUnit).where(InventoryUnit.reservation_id == persisted.reservation_id)
    ).all()
    first = issue(db, persisted, units)
    second = issue(db, persisted, units)
    assert [t.id for t in first] == [t.id for t in second]


def test_overlapping_offline_batches_do_not_deadlock(customer, clients, event, seat):
    from conftest import purchase

    _, order = purchase(customer, event, seat)
    gate = clients("entrance@aurora.test")
    timestamp = now().isoformat()
    scans = [
        {
            "scan_id": f"shared-offline-{i:04d}",
            "qr_token": order["tickets"][0]["qr_token"],
            "scanned_at": timestamp,
        }
        for i in range(5)
    ]
    barrier = Barrier(3)

    def sync(indices):
        barrier.wait()
        return gate.post(
            f"/api/v1/events/{event['id']}/offline-sync", json={"scans": [scans[i] for i in indices]}
        )

    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(sync, indices) for indices in ([0, 2, 4], [1, 2, 3], [0, 1, 4])]
        responses = [future.result(timeout=15) for future in futures]
    assert all(r.status_code == 200 for r in responses)


def test_openapi_contracts_and_offline_documentation(customer):
    schema = customer.get("/openapi.json").json()
    confirm = schema["paths"]["/api/v1/orders/{order_id}/confirm"]["post"]
    assert confirm["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/OrderDetail"
    )
    assert confirm["responses"]["409"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/ErrorResponse"
    )
    assert confirm["security"] == [{"HTTPBearer": []}]
    docs = customer.get("/docs")
    assert docs.status_code == 200 and "https://cdn" not in docs.text
    assert "Stagepass API reference" in docs.text and 'href="/openapi.json"' in docs.text
    assert "Idempotency-Key" in docs.text and "OrderDetail" in docs.text
    assert "<script" not in docs.text.lower()
    assert "POST /api/v1/events/{event_id}/reservations" in docs.text
    assert "swagger-ui" not in docs.text.lower()
    for asset in ("swagger-ui-bundle.js", "swagger-ui.css"):
        assert customer.get("/static/vendor/" + asset).status_code == 404
    assert customer.get("/static/docs.js").status_code == 404
    missing = customer.get("/api/v1/nonexistent")
    assert missing.status_code == 404 and "error" in missing.json()
