import os
from pathlib import Path
import signal
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import timedelta
import pytest
from sqlalchemy import text, select, func
from app.config import PROJECT_ROOT, Settings, settings
from app.db import SessionLocal, now
from app.models import Reservation, InventoryUnit, Order, Playback
from app.modules.streaming import checksum, segment_path
from app.errors import DomainError
from app.seed import seed
from database_safety import validate_test_database
from conftest import command


def test_paths_are_anchored_outside_working_directory(tmp_path):
    env = {**os.environ, "PYTHONPATH": str(PROJECT_ROOT)}
    process = subprocess.run(
        [
            sys.executable,
            "-c",
            'from app.config import settings; print(settings.media_root / "welcome.webm"); assert (settings.media_root / "welcome.webm").is_file()',
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert process.returncode == 0, process.stderr
    assert str(PROJECT_ROOT / "fixtures/media/welcome.webm") in process.stdout
    configured = Settings(_env_file=None, media_root=tmp_path, runtime_dir=tmp_path / "state")
    assert configured.media_root == tmp_path.resolve()


@pytest.mark.parametrize(
    "test,configured,opt_in",
    [
        ("postgresql://user@localhost/prod", [], "1"),
        ("postgresql://user@localhost/sample_test", [], ""),
        ("postgresql://user@127.0.0.1/sample_test", ["postgresql://other@localhost/sample_test"], "1"),
        ("sqlite:///example_test", [], "1"),
    ],
)
def test_test_database_safety_fails_closed(test, configured, opt_in):
    with pytest.raises(RuntimeError):
        validate_test_database(test, configured, opt_in)


def test_seed_is_repeatable_without_reset(db):
    count = db.scalar(select(func.count()).select_from(Order))
    assert seed(db) is False
    db.commit()
    assert db.scalar(select(func.count()).select_from(Order)) == count


def test_independent_postgresql_connections_and_bounded_waits():
    barrier = Barrier(4)

    def connection(_):
        with SessionLocal() as db, db.begin():
            pid = db.scalar(text("SELECT pg_backend_pid()"))
            assert db.scalar(text("SHOW transaction_isolation")) == "read committed"
            assert db.scalar(text("SHOW lock_timeout")) != "0"
            assert db.scalar(text("SHOW statement_timeout")) != "0"
            barrier.wait(timeout=5)
            return pid

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert len(set(pool.map(connection, range(4)))) == 4


def test_worker_new_process_recovers_expired_checkout(customer, event, seat, db, tmp_path):
    held = command(customer, f"/events/{event['id']}/reservations", {"unit_ids": [seat["id"]]}).json()
    order = command(customer, "/checkout", {"reservation_id": held["id"]}).json()
    db.get(Reservation, held["id"]).expires_at = now() - timedelta(seconds=1)
    db.commit()
    env = {**os.environ, "PYTHONPATH": str(PROJECT_ROOT), "WORKER_LOG_FILE": str(tmp_path / "worker.log")}
    for _ in range(2):
        result = subprocess.run(
            [sys.executable, "-m", "app.worker", "--once"],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert result.returncode == 0, result.stderr
    db.expire_all()
    assert db.get(Reservation, held["id"]).status == "expired"
    assert db.get(Order, order["id"]).status == "cancelled"
    assert db.get(InventoryUnit, seat["id"]).state == "available"
    assert "Expired reservations: 0" in (tmp_path / "worker.log").read_text()


def test_worker_signal_finishes_and_disposes(monkeypatch):
    from app import worker

    before = signal.getsignal(signal.SIGTERM)
    disposed = []

    def sweep(stop):
        signal.raise_signal(signal.SIGTERM)
        assert stop.is_set()
        return 0

    monkeypatch.setattr(worker, "sweep", sweep)
    monkeypatch.setattr(worker.engine, "dispose", lambda: disposed.append(True))
    worker.main([])
    assert disposed == [True]
    assert signal.getsignal(signal.SIGTERM) == before


def test_worker_oneshot_failure_is_not_hidden(monkeypatch):
    from app import worker

    disposed = []

    def broken(stop):
        raise RuntimeError("simulated database interruption")

    monkeypatch.setattr(worker, "sweep", broken)
    monkeypatch.setattr(worker.engine, "dispose", lambda: disposed.append(True))
    with pytest.raises(RuntimeError, match="database interruption"):
        worker.main(["--once"])
    assert disposed == [True]


def test_media_traversal_read_failure_and_fixture_checksum(tmp_path, monkeypatch):
    expected = (PROJECT_ROOT / "fixtures/media/SHA256SUMS").read_text().split()[0]
    assert checksum(settings.media_root / "welcome.webm") == expected

    class Segment:
        filename = "../outside.webm"

    with pytest.raises(DomainError):
        segment_path(Segment())

    def denied(*args, **kwargs):
        raise PermissionError("simulated POSIX read failure")

    monkeypatch.setattr(Path, "open", denied)
    with pytest.raises(DomainError) as error:
        checksum(tmp_path / "unreadable.webm")
    assert error.value.code == "media_unreadable" and error.value.status == 503


def test_application_shutdown_disposes_pool(monkeypatch):
    import asyncio
    from app.main import app, lifespan, engine

    disposed = []
    monkeypatch.setattr(engine, "dispose", lambda: disposed.append(True))

    async def shutdown():
        async with lifespan(app):
            assert disposed == []

    asyncio.run(shutdown())
    assert disposed == [True]


def test_range_forms_and_heartbeat_persistence(customer, event, db):
    session = customer.post(f"/api/v1/events/{event['id']}/playback").json()
    headers = {"X-Playback-Token": session["token"]}
    manifest = customer.get(session["manifest_url"], headers=headers).json()
    url = manifest["segments"][0]["url"]
    full = customer.get(url, headers=headers)
    assert full.status_code == 200
    for range_value, expected in [("bytes=-16", full.content[-16:]), ("bytes=16-", full.content[16:])]:
        part = customer.get(url, headers={**headers, "Range": range_value})
        assert part.status_code == 206 and part.content == expected
        assert int(part.headers["content-length"]) == len(expected)
        assert part.headers["content-range"].endswith("/" + str(len(full.content)))
    invalid = customer.get(url, headers={**headers, "Range": "bytes=999999999-"})
    assert invalid.status_code == 416
    before = now() - timedelta(minutes=5)
    db.get(Playback, session["id"]).heartbeat_at = before
    db.commit()
    assert customer.post(f"/api/v1/playback/{session['id']}/heartbeat", headers=headers).status_code == 200
    db.expire_all()
    assert db.get(Playback, session["id"]).heartbeat_at > before
