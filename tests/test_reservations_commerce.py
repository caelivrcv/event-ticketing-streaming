from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
import pytest
from sqlalchemy import select, func
from app.db import now, SessionLocal
from app.models import Reservation, InventoryUnit, Order, Ticket, User
from app.modules import commerce
from app.worker import sweep
from conftest import command, purchase


def test_competing_requests_never_double_sell(customer, event, seat, db):
    barrier = Barrier(8)

    def compete(_):
        barrier.wait()
        return command(customer, f"/events/{event['id']}/reservations", {"unit_ids": [seat["id"]]})

    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(compete, range(8)))
    assert [r.status_code for r in responses].count(201) == 1
    assert [r.status_code for r in responses].count(409) == 7
    held = next(r.json() for r in responses if r.status_code == 201)
    order = command(customer, "/checkout", {"reservation_id": held["id"]}).json()
    barrier = Barrier(8)

    def pay(_):
        barrier.wait()
        return command(customer, f"/orders/{order['id']}/confirm")

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(pay, range(8)))
    assert all(r.status_code == 200 for r in results)
    assert len({r.json()["tickets"][0]["id"] for r in results}) == 1
    assert db.scalar(select(func.count()).select_from(Ticket).where(Ticket.unit_id == seat["id"])) == 1
    assert db.get(InventoryUnit, seat["id"]).state == "sold"


def test_concurrent_same_key_returns_same_reservation(customer, event, seat):
    barrier = Barrier(6)

    def compete(_):
        barrier.wait()
        return command(
            customer,
            f"/events/{event['id']}/reservations",
            {"unit_ids": [seat["id"]]},
            "same-reservation-key",
        )

    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(pool.map(compete, range(6)))
    assert all(r.status_code == 201 for r in responses)
    assert len({r.json()["id"] for r in responses}) == 1


def test_idempotency_key_payload_conflict(customer, event, seat):
    url = f"/events/{event['id']}/reservations"
    assert command(customer, url, {"unit_ids": [seat["id"]]}, "a-stable-key").status_code == 201
    result = command(customer, url, {"unit_ids": []}, "a-stable-key")
    assert result.status_code == 409 and result.json()["error"]["code"] == "idempotency_conflict"


def test_general_admission_capacity_race(customer, event):
    category = next(t for t in event["ticket_types"] if t["mode"] == "general")
    url = f"/events/{event['id']}/reservations"
    for _ in range(3):
        assert command(customer, url, {"ticket_type_id": category["id"], "quantity": 12}).status_code == 201
    barrier = Barrier(5)

    def compete(_):
        barrier.wait()
        return command(customer, url, {"ticket_type_id": category["id"], "quantity": 3})

    with ThreadPoolExecutor(max_workers=5) as pool:
        responses = list(pool.map(compete, range(5)))
    assert [r.status_code for r in responses].count(201) == 1


def test_expired_reservation_recovery(customer, event, seat, db):
    held = command(customer, f"/events/{event['id']}/reservations", {"unit_ids": [seat["id"]]}).json()
    order = command(customer, "/checkout", {"reservation_id": held["id"]}).json()
    db.get(Reservation, held["id"]).expires_at = now() - timedelta(seconds=1)
    db.commit()
    assert sweep() >= 1
    db.expire_all()
    assert db.get(Reservation, held["id"]).status == "expired"
    assert db.get(Order, order["id"]).status == "cancelled"
    assert db.get(InventoryUnit, seat["id"]).state == "available"
    assert command(customer, f"/orders/{order['id']}/confirm").status_code == 409
    replacement = command(customer, f"/events/{event['id']}/reservations", {"unit_ids": [seat["id"]]})
    assert replacement.status_code == 201
    assert sweep() == 0


def test_lazy_expiration_before_reserving(customer, event, seat, db):
    held = command(customer, f"/events/{event['id']}/reservations", {"unit_ids": [seat["id"]]}).json()
    db.get(Reservation, held["id"]).expires_at = now() - timedelta(seconds=1)
    db.commit()
    assert (
        next(
            u for u in customer.get("/api/v1/events/" + event["id"]).json()["units"] if u["id"] == seat["id"]
        )["state"]
        == "available"
    )
    assert (
        command(customer, f"/events/{event['id']}/reservations", {"unit_ids": [seat["id"]]}).status_code
        == 201
    )
    db.expire_all()
    assert db.get(Reservation, held["id"]).status == "expired"


def test_failed_payment_retry_and_issuance_idempotency(customer, event, seat, db):
    held = command(customer, f"/events/{event['id']}/reservations", {"unit_ids": [seat["id"]]}).json()
    order = command(customer, "/checkout", {"reservation_id": held["id"]}).json()
    assert command(customer, "/checkout", {"reservation_id": held["id"]}).json()["id"] == order["id"]
    failed = command(customer, f"/orders/{order['id']}/confirm", {"outcome": "failed"}, "payment-attempt-1")
    assert failed.json()["status"] == "failed" and not failed.json()["tickets"]
    paid = command(customer, f"/orders/{order['id']}/confirm", {}, "payment-attempt-2").json()
    replay = command(customer, f"/orders/{order['id']}/confirm", {}, "payment-attempt-2").json()
    assert paid == replay and len(paid["tickets"]) == 1
    assert db.scalar(select(func.count()).select_from(Ticket).where(Ticket.order_id == order["id"])) == 1
    qr = customer.get("/api/v1/tickets/" + paid["tickets"][0]["id"] + "/qr")
    assert qr.status_code == 200 and "<svg" in qr.text


def test_cancel_restores_inventory(customer, event, seat, db):
    held = command(customer, f"/events/{event['id']}/reservations", {"unit_ids": [seat["id"]]}).json()
    order = command(customer, "/checkout", {"reservation_id": held["id"]}).json()
    assert command(customer, f"/reservations/{held['id']}/cancel").json()["status"] == "cancelled"
    assert command(customer, f"/orders/{order['id']}/confirm").status_code == 409
    db.expire_all()
    assert db.get(InventoryUnit, seat["id"]).state == "available"


def test_refund_reconciliation_and_resale(customer, clients, event, seat, db):
    held, order = purchase(customer, event, seat)
    finance = clients("finance@aurora.test")
    refunded = command(finance, f"/orders/{order['id']}/refund", key="refund-command-1")
    assert refunded.status_code == 200
    assert command(finance, f"/orders/{order['id']}/refund", key="refund-command-1").json() == refunded.json()
    db.expire_all()
    assert db.get(Ticket, order["tickets"][0]["id"]).status == "cancelled"
    report = finance.get("/api/v1/reports").json()
    assert report["reconciled"] and report["refund_cents"] == order["total_cents"]
    assert report["net_cents"] == 3500  # seeded paid order remains
    _, replacement = purchase(customer, event, seat)
    assert replacement["tickets"][0]["id"] != order["tickets"][0]["id"]
    assert (
        db.scalar(
            select(func.count())
            .select_from(Ticket)
            .where(Ticket.unit_id == seat["id"], Ticket.status == "valid")
        )
        == 1
    )


def test_interrupted_payment_rolls_back_then_recovers(customer, event, seat, db):
    held = command(customer, f"/events/{event['id']}/reservations", {"unit_ids": [seat["id"]]}).json()
    order = command(customer, "/checkout", {"reservation_id": held["id"]}).json()
    with pytest.raises(RuntimeError, match="interruption"):
        with SessionLocal() as interrupted, interrupted.begin():
            user = interrupted.scalar(select(User).where(User.email == "customer@demo.test"))
            commerce.confirm(interrupted, user, order["id"], "succeeded")
            raise RuntimeError("simulated worker interruption before commit")
    assert db.get(Order, order["id"]).status == "pending"
    assert db.scalar(select(func.count()).select_from(Ticket).where(Ticket.order_id == order["id"])) == 0
    paid = command(customer, f"/orders/{order['id']}/confirm").json()
    assert paid["status"] == "paid" and len(paid["tickets"]) == 1


def test_partial_payment_payload_is_rejected(customer, event, seat):
    held = command(customer, f"/events/{event['id']}/reservations", {"unit_ids": [seat["id"]]}).json()
    order = command(customer, "/checkout", {"reservation_id": held["id"]}).json()
    response = command(
        customer, f"/orders/{order['id']}/confirm", {"outcome": "succeeded", "amount_cents": 1}
    )
    assert response.status_code == 422
