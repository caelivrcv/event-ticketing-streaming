from datetime import timedelta
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app
from app.models import AuthSession, User
from app.db import now
from conftest import TEST_PASSWORD, command, purchase


def test_tenant_lists_and_detail_isolation(clients, event):
    outsider = clients("admin@horizon.test")
    assert outsider.get("/api/v1/manage/events/" + event["id"]).status_code == 404
    listed = outsider.get("/api/v1/manage/events").json()["items"]
    assert all(e["organization_id"] != event["organization_id"] for e in listed)
    for resource in ["orders", "reservations", "scans"]:
        result = outsider.get("/api/v1/manage/" + resource)
        assert result.status_code == 200
        assert not result.json()["items"]
    assert outsider.get("/api/v1/reports").json()["net_cents"] == 0


def test_authorization_boundaries(clients, customer, event, seat):
    assert customer.get("/api/v1/users").status_code == 403
    assert clients("manager@aurora.test").get("/api/v1/users").status_code == 403
    assert clients("entrance@aurora.test").get("/api/v1/reports").status_code == 403
    assert (
        command(
            clients("finance@aurora.test"), f"/events/{event['id']}/reservations", {"unit_ids": [seat["id"]]}
        ).status_code
        == 403
    )
    assert customer.post("/api/v1/organizations", json={"name": "Forbidden"}).status_code == 403
    assert (
        clients("admin@horizon.test")
        .post("/api/v1/venues", json={"organization_id": event["organization_id"], "name": "Other venue"})
        .status_code
        == 404
    )


def test_owner_isolation(customer, clients, event, seat):
    _, order = purchase(customer, event, seat)
    outsider = clients("admin@horizon.test")
    assert outsider.get("/api/v1/orders/" + order["id"]).status_code == 404
    assert outsider.get("/api/v1/tickets/" + order["tickets"][0]["id"] + "/qr").status_code == 404
    assert command(outsider, f"/orders/{order['id']}/refund").status_code == 404


def test_cookie_csrf_and_bearer_auth():
    with TestClient(app) as client:
        assert client.get("/api/v1/auth/me").status_code == 401
        response = client.post(
            "/api/v1/auth/login", json={"email": "customer@demo.test", "password": TEST_PASSWORD}
        )
        assert response.status_code == 200
        assert "HttpOnly" in response.headers.get_list("set-cookie")[0]
        assert client.post("/api/v1/auth/logout").status_code == 403
        assert (
            client.post(
                "/api/v1/auth/logout", headers={"X-CSRF-Token": response.json()["csrf_token"]}
            ).status_code
            == 200
        )
        assert client.get("/api/v1/auth/me").status_code == 401


def test_auth_expiration_and_invalid_credentials(customer, db):
    user = db.scalar(select(User).where(User.email == "customer@demo.test"))
    for auth in db.scalars(select(AuthSession).where(AuthSession.user_id == user.id)):
        auth.expires_at = now() - timedelta(seconds=1)
    db.commit()
    assert customer.get("/api/v1/auth/me").status_code == 401
    assert (
        customer.post(
            "/api/v1/auth/login", json={"email": "missing@demo.test", "password": "incorrect"}
        ).status_code
        == 401
    )


def test_origin_guard_and_error_contract(customer):
    response = customer.post("/api/v1/auth/logout", headers={"Origin": "https://evil.invalid"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "origin_rejected"
    assert response.json()["error"]["request_id"]


def test_create_publish_connected_event(clients, db):
    client = clients("admin@aurora.test")
    org = client.get("/api/v1/organizations").json()["items"][0]["id"]
    venue = client.post(
        "/api/v1/venues", json={"organization_id": org, "name": "Fiction Theatre", "address": "99 Stage Lane"}
    ).json()
    start = now() + timedelta(days=3)
    event = client.post(
        "/api/v1/events",
        json={
            "organization_id": org,
            "venue_id": venue["id"],
            "title": "A new performance",
            "kind": "physical",
            "starts_at": start.isoformat(),
        },
    )
    assert event.status_code == 201, event.text
    event_id = event.json()["id"]
    assert client.get("/api/v1/events/" + event_id).status_code == 404
    assert client.post(f"/api/v1/events/{event_id}/publish").status_code == 409
    session = client.post(
        f"/api/v1/events/{event_id}/sessions",
        json={
            "title": "Main act",
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(hours=1)).isoformat(),
        },
    )
    assert session.status_code == 201
    category = client.post(
        f"/api/v1/events/{event_id}/ticket-types",
        json={
            "name": "Balcony",
            "mode": "reserved",
            "price_cents": 4200,
            "section": "Balcony",
            "rows": 2,
            "seats_per_row": 3,
            "accessible": True,
        },
    )
    assert category.status_code == 201, category.text
    assert client.post(f"/api/v1/events/{event_id}/publish").status_code == 200
    detail = client.get("/api/v1/events/" + event_id).json()
    assert len(detail["units"]) == 6
    assert all(unit["accessible"] for unit in detail["units"])
    assert (
        client.post(
            f"/api/v1/events/{event_id}/ticket-types",
            json={"name": "Late", "mode": "general", "price_cents": 1},
        ).status_code
        == 409
    )


def test_validation_and_pagination(customer, clients, event, seat):
    no_key = customer.post(f"/api/v1/events/{event['id']}/reservations", json={"unit_ids": [seat["id"]]})
    assert no_key.status_code == 422
    assert no_key.json()["error"]["code"] == "idempotency_required"
    duplicate = command(
        customer, f"/events/{event['id']}/reservations", {"unit_ids": [seat["id"], seat["id"]]}
    )
    assert duplicate.status_code == 422
    assert customer.get("/api/v1/events?limit=101").status_code == 422
    result = customer.get("/api/v1/events?limit=1&offset=1").json()
    assert len(result["items"]) == 1 and result["total"] == 3
    assert customer.get("/api/v1/events?q=Nothingmatches").json()["items"] == []
    naive = clients("admin@aurora.test").post(
        "/api/v1/events",
        json={
            "organization_id": event["organization_id"],
            "title": "Naive time",
            "kind": "virtual",
            "starts_at": "2027-01-01T12:00:00",
        },
    )
    assert naive.status_code == 422
