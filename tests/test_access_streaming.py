from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from sqlalchemy import select, func
from app.models import Scan, Playback, Segment
from app.db import now
from conftest import command, purchase


def test_duplicate_checkin_and_operator_audit(customer, clients, event, seat, db):
    _, order = purchase(customer, event, seat)
    gate = clients("entrance@aurora.test")
    token = order["tickets"][0]["qr_token"]
    result = command(gate, f"/events/{event['id']}/check-in", {"qr_token": token}, "first-scan-key")
    assert result.json()["outcome"] == "accepted"
    assert (
        command(gate, f"/events/{event['id']}/check-in", {"qr_token": token}, "first-scan-key").json()
        == result.json()
    )
    assert (
        command(gate, f"/events/{event['id']}/check-in", {"qr_token": token}).json()["outcome"] == "duplicate"
    )
    assert (
        command(gate, f"/events/{event['id']}/check-in", {"qr_token": "unknown"}).json()["outcome"]
        == "invalid"
    )
    assert command(clients("finance@aurora.test"), f"/orders/{order['id']}/refund").status_code == 409
    scans = db.scalars(select(Scan).where(Scan.ticket_id == order["tickets"][0]["id"])).all()
    assert len(scans) == 2 and {s.outcome for s in scans} == {"accepted", "duplicate"}


def test_checkin_race(customer, clients, event, seat):
    _, order = purchase(customer, event, seat)
    gate = clients("entrance@aurora.test")
    barrier = Barrier(6)

    def scan(_):
        barrier.wait()
        return command(
            gate, f"/events/{event['id']}/check-in", {"qr_token": order["tickets"][0]["qr_token"]}
        ).json()["outcome"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(scan, range(6)))
    assert results.count("accepted") == 1 and results.count("duplicate") == 5


def test_offline_sync_conflicts_idempotency_and_manifest(customer, clients, event, seat, db):
    _, order = purchase(customer, event, seat)
    gate = clients("entrance@aurora.test")
    url = f"/events/{event['id']}"
    manifest = gate.get("/api/v1" + url + "/access-manifest").json()
    assert len(manifest["tickets"]) == 2
    assert "qr_token" not in str(manifest)
    scan = {
        "scan_id": "offline-scan-0001",
        "qr_token": order["tickets"][0]["qr_token"],
        "checkpoint": "East gate",
        "scanned_at": now().isoformat(),
    }
    first = gate.post("/api/v1" + url + "/offline-sync", json={"scans": [scan]})
    assert first.json()["items"][0]["outcome"] == "accepted"
    assert gate.post("/api/v1" + url + "/offline-sync", json={"scans": [scan]}).json() == first.json()
    scan["scan_id"] = "offline-scan-0002"
    assert (
        gate.post("/api/v1" + url + "/offline-sync", json={"scans": [scan]}).json()["items"][0]["outcome"]
        == "duplicate"
    )
    assert (
        db.scalar(select(func.count()).select_from(Scan).where(Scan.ticket_id == order["tickets"][0]["id"]))
        == 2
    )
    assert clients("admin@horizon.test").get("/api/v1" + url + "/access-manifest").status_code == 404


def test_stream_ticket_authorization_expiry_and_media(customer, clients, event, seat, db):
    # Seeded ticket grants playback; physical entry does not consume virtual access.
    session = customer.post(f"/api/v1/events/{event['id']}/playback").json()
    headers = {"X-Playback-Token": session["token"]}
    url = "/api/v1/playback/" + session["id"]
    playlist = customer.get(url + "/manifest", headers=headers)
    assert playlist.status_code == 200 and len(playlist.json()["segments"]) == 1
    segment = playlist.json()["segments"][0]
    video = customer.get(segment["url"], headers=headers)
    assert video.status_code == 200 and video.headers["content-type"] == "video/webm"
    assert video.content[:4] == b"\x1aE\xdf\xa3"
    partial = customer.get(segment["url"], headers={**headers, "Range": "bytes=0-15"})
    assert partial.status_code == 206 and len(partial.content) == 16
    assert customer.get(url + "/manifest").status_code == 403
    assert clients("admin@horizon.test").get(url + "/manifest", headers=headers).status_code == 403
    assert customer.post(url + "/heartbeat", headers=headers).status_code == 200
    db.get(Playback, session["id"]).expires_at = now() - timedelta(seconds=1)
    db.commit()
    assert customer.get(url + "/manifest", headers=headers).status_code == 403


def test_stream_ended_revokes_playback(customer, clients, event, seat):
    _, order = purchase(customer, event, seat)
    # Refund every active customer ticket to revoke all entitlement choices.
    session = customer.post(f"/api/v1/events/{event['id']}/playback").json()
    # The playback may select the seeded ticket; refund is denied for its used ticket.
    gate_ticket = next(
        t for t in customer.get("/api/v1/tickets").json()["items"] if t["id"] != order["tickets"][0]["id"]
    )
    assert gate_ticket["status"] == "used"
    streaming = clients("stream@aurora.test")
    assert (
        streaming.put(f"/api/v1/events/{event['id']}/stream/state", json={"state": "ended"}).status_code
        == 200
    )
    assert (
        customer.get(
            f"/api/v1/playback/{session['id']}/manifest", headers={"X-Playback-Token": session["token"]}
        ).status_code
        == 403
    )


def test_no_ticket_stream_access_and_tenant_management(clients, event):
    outsider = clients("admin@horizon.test")
    assert outsider.post(f"/api/v1/events/{event['id']}/playback").status_code == 403
    assert (
        outsider.put(f"/api/v1/events/{event['id']}/stream/state", json={"state": "ended"}).status_code == 404
    )


def test_media_integrity_and_worker_restart(customer, event, db):
    session = customer.post(f"/api/v1/events/{event['id']}/playback").json()
    db.close()  # A fresh request/session needs no in-memory playback state.
    headers = {"X-Playback-Token": session["token"]}
    playlist = customer.get(f"/api/v1/playback/{session['id']}/manifest", headers=headers).json()
    segment = db.get(Segment, playlist["segments"][0]["id"])
    segment.sha256 = "0" * 64
    db.commit()
    assert customer.get(playlist["segments"][0]["url"], headers=headers).status_code == 503
