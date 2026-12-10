# Verification record

This is the historical initial-release record. The subsequent restricted-Linux audit, exact changes and current test results are recorded in [ALIGNERR_LINUX_READINESS.md](ALIGNERR_LINUX_READINESS.md). Its browser-environment failure must not be inferred to pass from the older results below.

Verified on December 10, 2026 using Python 3.12.10, PostgreSQL 17.9 and headless Chromium on Windows. No Linux host was available; the Linux setup is documented but was not executed in this session.

The full integration/browser run passed **39 tests** with **91% Python coverage**. After that run, four targeted checks passed: organizer/team onboarding, local stream catalog/state transitions, cancellation of both paid and pending orders, and offline Swagger UI. The cancellation test extended one existing test; the final repository contains **42 distinct passing tests**. Browser subprocess code is not included in the parent pytest coverage measurement.

Verified invariants and workflows:

- Eight competing reservations for one seat produce one winner; seven receive conflicts.
- Eight competing payment confirmations produce one issued ticket for that seat.
- Repeated reservation and payment keys replay exactly; changed payloads conflict.
- General admission capacity is bounded under concurrent requests.
- Database partial uniqueness independently rejects a second live ticket for one unit.
- Expired holds restore inventory and cancel interrupted checkout; lazy expiry and worker recovery both work.
- A simulated interruption after payment/ticket writes but before commit leaves no partial payment or ticket; retry succeeds.
- Full refund revokes tickets and subsequent playback, restores capacity, and reconciles finances; re-sale creates one new active ticket.
- Concurrent QR check-in accepts once; duplicate and invalid scans retain operator audit.
- Offline gate shell reloads without network, queues provisional entry, synchronizes, and rejects reuse. Overlapping sync batches complete without a lock cycle.
- Tenant and role boundaries, personal ownership, session expiry, CSRF, origin validation and input contracts are tested.
- Browser purchase completes through rendered QR images and actual synthetic video playback.
- Staff create/configure/publish an event using the web forms; operational navigation loads.
- Layouts avoid horizontal document overflow at 390, 768 and 1440 pixels with reduced motion.
- Swagger UI loads and renders operations with all nonlocal requests blocked.

Alembic upgrade, downgrade to base and re-upgrade succeeded on the disposable test database. `alembic check` found no schema drift. Ruff checks and JavaScript syntax checks passed. The development seed was run twice; the second run made no changes. An expiry sweep completed on the development database.

One non-failing dependency warning remains: the installed Starlette version deprecates its httpx TestClient transport in favor of httpx2. The verified dependency snapshot is in requirements.lock; updating the test transport is future maintenance.

No production load benchmark, external payment, settlement, encoder/CDN or Linux execution result is claimed.
