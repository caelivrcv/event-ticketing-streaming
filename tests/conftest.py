import os
import secrets
from pathlib import Path
import pytest
from dotenv import dotenv_values
from database_safety import validate_test_database

ROOT = Path(__file__).resolve().parents[1]
TEST_PASSWORD = secrets.token_urlsafe(24)
os.environ["STAGEPASS_DEMO_PASSWORD"] = TEST_PASSWORD

# Never silently point destructive fixtures at the development database.
TEST_URL = os.environ.get("TEST_DATABASE_URL")
if TEST_URL:
    env_file = Path(os.environ.get("APP_ENV_FILE", ROOT / ".env")).expanduser()
    if not env_file.is_absolute():
        env_file = ROOT / env_file
    validate_test_database(
        TEST_URL,
        [os.environ.get("DATABASE_URL"), dotenv_values(env_file).get("DATABASE_URL")],
        os.environ.get("TEST_ALLOW_DATABASE_RESET"),
    )
    os.environ["DATABASE_URL"] = TEST_URL
    os.environ["APP_ENV"] = "development"


@pytest.fixture(scope="session", autouse=True)
def migrate():
    if not TEST_URL:
        pytest.skip("Set TEST_DATABASE_URL to a dedicated PostgreSQL database ending in _test")
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")


@pytest.fixture(autouse=True)
def clean(migrate):
    from app.db import SessionLocal, Base
    from app.seed import seed
    from sqlalchemy import text

    with SessionLocal() as db, db.begin():
        names = ", ".join('"' + table.name + '"' for table in Base.metadata.sorted_tables)
        db.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
        seed(db)


@pytest.fixture
def db():
    from app.db import SessionLocal

    with SessionLocal() as session:
        yield session


@pytest.fixture
def clients():
    from fastapi.testclient import TestClient
    from app.main import app

    pool = {}

    def get(email="customer@demo.test"):
        if email not in pool:
            client = TestClient(app)
            response = client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PASSWORD})
            assert response.status_code == 200, response.text
            client.headers["Authorization"] = "Bearer " + response.json()["access_token"]
            client.cookies.clear()
            pool[email] = client
        return pool[email]

    yield get
    for client in pool.values():
        client.close()


@pytest.fixture
def customer(clients):
    return clients()


@pytest.fixture
def event(customer):
    events = customer.get("/api/v1/events").json()["items"]
    return customer.get("/api/v1/events/" + next(e["id"] for e in events if e["kind"] == "hybrid")).json()


@pytest.fixture
def seat(event):
    reserved = {t["id"] for t in event["ticket_types"] if t["mode"] == "reserved"}
    return next(u for u in event["units"] if u["state"] == "available" and u["ticket_type_id"] in reserved)


def command(client, url, body=None, key=None):
    import uuid

    return client.post(
        "/api/v1" + url, json=body or {}, headers={"Idempotency-Key": key or str(uuid.uuid4())}
    )


def purchase(client, event, seat):
    held = command(client, f"/events/{event['id']}/reservations", {"unit_ids": [seat["id"]]})
    assert held.status_code == 201, held.text
    order = command(client, "/checkout", {"reservation_id": held.json()["id"]})
    assert order.status_code == 201, order.text
    paid = command(client, f"/orders/{order.json()['id']}/confirm")
    assert paid.status_code == 200, paid.text
    return held.json(), paid.json()
