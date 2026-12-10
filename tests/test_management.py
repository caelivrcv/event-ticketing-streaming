from datetime import timedelta
from app.db import now


def test_platform_bootstraps_isolated_organizer_and_team(clients):
    platform = clients("super@demo.test")
    organization = platform.post(
        "/api/v1/organizations", json={"name": "Fable Festival Company", "fee_bps": 600}
    )
    assert organization.status_code == 201
    org = organization.json()["id"]
    account = platform.post(
        "/api/v1/users",
        json={
            "organization_id": org,
            "name": "Fable Admin",
            "email": "admin@fable.test",
            "role": "org_admin",
            "password": "FictionalPassword!42",
        },
    )
    assert account.status_code == 201 and "password_hash" not in account.json()
    token = platform.post(
        "/api/v1/auth/login", json={"email": "admin@fable.test", "password": "FictionalPassword!42"}
    )
    assert token.status_code == 200
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as client:
        client.headers["Authorization"] = "Bearer " + token.json()["access_token"]
        assert len(client.get("/api/v1/organizations").json()["items"]) == 1
        assert client.get("/api/v1/manage/events").json()["items"] == []
        assert (
            client.post("/api/v1/venues", json={"organization_id": org, "name": "The Fable Room"}).status_code
            == 201
        )
        escalation = client.post(
            "/api/v1/users",
            json={
                "organization_id": org,
                "name": "No Escalation",
                "email": "bad@fable.test",
                "role": "superadmin",
                "password": "FictionalPassword!42",
            },
        )
        assert escalation.status_code == 422
    assert clients("admin@aurora.test").get("/api/v1/venues").json()["items"][0]["name"] == "The Lantern Hall"


def test_stream_configuration_catalog_and_state_machine(clients):
    admin = clients("admin@aurora.test")
    org = admin.get("/api/v1/organizations").json()["items"][0]["id"]
    start = now() + timedelta(days=10)
    event = admin.post(
        "/api/v1/events",
        json={
            "organization_id": org,
            "title": "Local Video Premiere",
            "kind": "virtual",
            "starts_at": start.isoformat(),
        },
    ).json()
    url = "/api/v1/events/" + event["id"]
    assert (
        admin.post(
            url + "/sessions",
            json={
                "title": "Premiere",
                "starts_at": start.isoformat(),
                "ends_at": (start + timedelta(hours=1)).isoformat(),
            },
        ).status_code
        == 201
    )
    assert (
        admin.post(
            url + "/ticket-types",
            json={"name": "Virtual pass", "mode": "general", "price_cents": 1800, "quantity": 10},
        ).status_code
        == 201
    )
    assert admin.post(url + "/publish").json()["error"]["code"] == "stream_required"
    stream = admin.post(url + "/stream")
    assert stream.status_code == 201
    assert admin.post(url + "/stream").json()["id"] == stream.json()["id"]
    segment = admin.post(
        url + "/stream/segments", json={"filename": "welcome.webm", "sequence": 0, "duration_ms": 4000}
    )
    assert segment.status_code == 201 and len(segment.json()["sha256"]) == 64
    assert (
        admin.post(
            url + "/stream/segments", json={"filename": "../welcome.webm", "sequence": 1, "duration_ms": 1}
        ).status_code
        == 422
    )
    assert admin.post(url + "/publish").status_code == 200
    assert admin.put(url + "/stream/state", json={"state": "live"}).status_code == 200
    assert admin.put(url + "/stream/state", json={"state": "ready"}).status_code == 409
    assert admin.put(url + "/stream/state", json={"state": "ended"}).status_code == 200
    assert admin.put(url + "/stream/state", json={"state": "ready"}).status_code == 200
