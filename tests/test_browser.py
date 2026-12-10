"""Opt-in real browser flows against an isolated live PostgreSQL-backed server."""

import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import httpx
import pytest
from conftest import TEST_PASSWORD, purchase
from app.browser_support import launch_options
from app.config import PROJECT_ROOT, settings

ARTIFACTS = (
    Path(os.environ.get("TEST_ARTIFACT_DIR", settings.runtime_dir / "test-results")).expanduser().resolve()
)

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.getenv("RUN_BROWSER_TESTS") != "1", reason="Set RUN_BROWSER_TESTS=1 and install Chromium"
    ),
]


@pytest.fixture(scope="session")
def live_server():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    with (ARTIFACTS / "browser-server.log").open("w", encoding="utf-8") as log:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
            stdout=log,
            stderr=log,
            creationflags=flags,
            cwd=PROJECT_ROOT,
        )
        try:
            for _ in range(100):
                try:
                    if httpx.get(base + "/health").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.1)
            else:
                raise RuntimeError(f"Test server failed to start; inspect {ARTIFACTS / 'browser-server.log'}")
            yield base
        finally:
            server.terminate()
            server.wait(timeout=10)


@pytest.fixture
def browser(live_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_options())
        yield browser
        browser.close()


def sign_in(page, base, email):
    page.goto(base + "/login")
    page.get_by_label("Email", exact=True).fill(email)
    page.get_by_label("Password", exact=True).fill(TEST_PASSWORD)
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.wait_for_url(lambda url: "/login" not in str(url))


def test_customer_purchase_qr_and_video(browser, live_server):
    from playwright.sync_api import expect

    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    sign_in(page, live_server, "customer@demo.test")
    page.get_by_role("link", name="An Evening of New Sound").click()
    page.locator(".seat:not([disabled])").first.click()
    expect(page.locator("#selection")).to_contain_text("1 reserved seat")
    page.get_by_role("button", name="Reserve tickets", exact=True).click()
    page.wait_for_url("**/account/orders/*")
    page.get_by_role("button", name="Simulate successful payment").click()
    expect(page.get_by_text("Payment confirmed. Your tickets are ready.")).to_be_visible()
    page.get_by_role("link", name="View my tickets").click()
    expect(page.locator(".ticket")).to_have_count(2)
    page.wait_for_function(
        "() => [...document.querySelectorAll('.ticket img')].every(img=>img.complete && img.naturalWidth>0)"
    )
    page.screenshot(path=str(ARTIFACTS / "customer-tickets.png"), full_page=True)
    page.get_by_role("link", name="Enter virtual event").first.click()
    expect(page.locator("video")).to_be_visible()
    page.locator("video").evaluate("(v)=>v.play()")
    page.wait_for_function("() => document.querySelector('video').currentTime > 0.5")
    assert not errors
    page.close()


def test_organizer_pages_and_event_publication(browser, live_server):
    from playwright.sync_api import expect

    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    sign_in(page, live_server, "admin@aurora.test")
    expect(page.get_by_role("heading", name="The house, at a glance")).to_be_visible()
    page.screenshot(path=str(ARTIFACTS / "organizer-overview.png"), full_page=True)
    for url in ["venues", "reservations", "orders", "access", "streaming", "users", "audit"]:
        page.goto(live_server + "/portal/" + url)
        expect(page.get_by_role("heading", name="Unable to load this page")).to_have_count(0)
        expect(page.locator("main h1")).to_be_visible()
    page.goto(live_server + "/portal/venues")
    page.get_by_text("Add a venue", exact=True).click()
    page.get_by_label("Venue name").fill("Audit Theatre")
    page.get_by_label("Address", exact=True).fill("42 Fiction Lane")
    page.get_by_role("button", name="Create venue", exact=True).click()
    expect(page.get_by_role("cell", name="Audit Theatre", exact=True)).to_be_visible()
    page.goto(live_server + "/portal/events")
    page.get_by_text("Create an event", exact=True).click()
    page.get_by_label("Event title", exact=True).fill("Browser Premiere")
    page.get_by_label("Venue", exact=True).select_option(index=1)
    page.get_by_label("Start time (your local timezone)").fill("2027-02-01T19:00")
    page.get_by_role("button", name="Create draft").click()
    page.wait_for_url("**/portal/events/*")
    page.get_by_text("Add a scheduled session", exact=True).click()
    page.get_by_label("Session title").fill("Opening night")
    page.get_by_label("Start", exact=True).fill("2027-02-01T19:00")
    page.get_by_label("End", exact=True).fill("2027-02-01T21:00")
    page.get_by_role("button", name="Add session", exact=True).click()
    expect(page.get_by_text("Opening night", exact=True)).to_be_visible()
    page.get_by_text("Configure seats or general admission", exact=True).click()
    page.get_by_label("Ticket category").fill("Main floor")
    page.get_by_role("button", name="Create inventory").click()
    expect(page.get_by_role("cell", name="Main floor", exact=True)).to_be_visible()
    page.get_by_role("button", name="Publish event", exact=True).click()
    expect(page.get_by_role("link", name="View event page")).to_be_visible()
    assert not errors
    page.close()


def test_offline_gate_reload_sync_and_duplicate(browser, live_server, customer, event, seat):
    from playwright.sync_api import expect

    _, order = purchase(customer, event, seat)
    context = browser.new_context()
    page = context.new_page()
    sign_in(page, live_server, "entrance@aurora.test")
    page.wait_for_url("**/portal/access")
    page.get_by_label("Event", exact=True).select_option(event["id"])
    page.get_by_role("button", name="Prepare offline gate").click()
    expect(page.locator("#notice")).to_contain_text("Offline gate prepared")
    page.wait_for_function("() => navigator.serviceWorker.controller !== null")
    context.set_offline(True)
    page.reload()
    expect(page.get_by_role("heading", name="Entrance control")).to_be_visible()
    page.get_by_label("Event", exact=True).select_option(event["id"])
    page.get_by_label("Ticket QR content").fill(order["tickets"][0]["qr_token"])
    page.get_by_role("button", name="Validate & check in").click()
    expect(page.locator("#scan-result")).to_contain_text("provisional")
    expect(page.locator("#queue-count")).to_contain_text("1 scan(s)")
    page.get_by_label("Ticket QR content").fill(order["tickets"][0]["qr_token"])
    page.get_by_role("button", name="Validate & check in").click()
    expect(page.locator("#scan-result")).to_contain_text("duplicate")
    expect(page.locator("#queue-count")).to_contain_text("1 scan(s)")
    context.set_offline(False)
    page.get_by_role("button", name="Synchronize queued scans").click()
    expect(page.locator("#sync-result")).to_contain_text("accepted")
    expect(page.locator("#queue-count")).to_contain_text("0 scan(s)")
    page.get_by_label("Ticket QR content").fill(order["tickets"][0]["qr_token"])
    page.get_by_role("button", name="Validate & check in").click()
    expect(page.locator("#scan-result")).to_contain_text("duplicate")
    context.close()


@pytest.mark.parametrize("width", [390, 768, 1440])
def test_responsive_portals(browser, live_server, width):
    from playwright.sync_api import expect

    context = browser.new_context(viewport={"width": width, "height": 844}, reduced_motion="reduce")
    page = context.new_page()
    page.goto(live_server)
    expect(page.locator(".event-card")).to_have_count(3)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(ARTIFACTS / f"explore-{width}.png"), full_page=True)
    sign_in(page, live_server, "admin@aurora.test")
    expect(page.locator(".metrics")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    context.close()


def test_api_docs_use_only_local_assets(browser, live_server):
    from playwright.sync_api import expect

    page = browser.new_page()
    remote = []

    def route(request_route):
        if request_route.request.url.startswith(live_server):
            request_route.continue_()
        else:
            remote.append(request_route.request.url)
            request_route.abort()

    page.route("**/*", route)
    page.goto(live_server + "/docs")
    expect(page.get_by_role("heading", name="Stagepass API reference", exact=True)).to_be_visible()
    expect(page.get_by_role("link", name="OpenAPI JSON", exact=True)).to_have_attribute(
        "href", "/openapi.json"
    )
    operation = page.locator("details[data-api-operation]").filter(
        has=page.locator("summary", has_text="POST /api/v1/events/{event_id}/reservations")
    )
    operation.locator("summary").click()
    expect(operation.get_by_role("cell", name="Idempotency-Key", exact=True)).to_be_visible()
    assert remote == []
    page.close()


def test_two_disconnected_gates_reconcile_conflict(browser, live_server, customer, event, seat, clients):
    from playwright.sync_api import expect

    _, order = purchase(customer, event, seat)
    contexts = [browser.new_context(), browser.new_context()]
    pages = [context.new_page() for context in contexts]
    try:
        for context, page in zip(contexts, pages, strict=True):
            sign_in(page, live_server, "entrance@aurora.test")
            page.wait_for_url("**/portal/access")
            page.get_by_label("Event", exact=True).select_option(event["id"])
            page.get_by_role("button", name="Prepare offline gate").click()
            expect(page.locator("#notice")).to_contain_text("Offline gate prepared")
            context.set_offline(True)
            page.get_by_label("Ticket QR content").fill(order["tickets"][0]["qr_token"])
            page.get_by_role("button", name="Validate & check in").click()
            expect(page.locator("#scan-result")).to_contain_text("provisional")
        for context, page, outcome in zip(contexts, pages, ["accepted", "duplicate"], strict=True):
            context.set_offline(False)
            page.get_by_role("button", name="Synchronize queued scans").click()
            expect(page.locator("#sync-result")).to_contain_text(outcome)
        records = clients("admin@aurora.test").get("/api/v1/audit?limit=100").json()["items"]
        assert (
            len(
                [
                    r
                    for r in records
                    if r["action"] in ("access.accepted", "access.duplicate") and r["detail"].get("offline")
                ]
            )
            == 2
        )
    finally:
        for context in contexts:
            context.close()


def test_platform_administration_workflow(browser, live_server):
    from playwright.sync_api import expect

    page = browser.new_page()
    sign_in(page, live_server, "super@demo.test")
    page.goto(live_server + "/portal/organizations")
    page.get_by_text("Add an organizer", exact=True).click()
    page.get_by_label("Organization name").fill("Audit Organizer")
    page.get_by_role("button", name="Create organizer", exact=True).click()
    expect(page.get_by_role("cell", name="Audit Organizer", exact=True)).to_be_visible()
    page.goto(live_server + "/portal/users")
    page.get_by_text("Add a team member", exact=True).click()
    page.get_by_label("Organizer", exact=True).select_option(label="Audit Organizer")
    page.get_by_label("Full name").fill("Audit Organizer Admin")
    page.get_by_label("Email", exact=True).fill("audit-organizer@demo.test")
    page.get_by_label("Temporary password").fill(TEST_PASSWORD)
    page.get_by_label("Role", exact=True).select_option("org_admin")
    page.get_by_role("button", name="Create account", exact=True).click()
    expect(page.get_by_role("cell", name="audit-organizer@demo.test", exact=True)).to_be_visible()
    page.close()
