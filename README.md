# Event Ticketing & Live Streaming Platform

An existing independent software project for multi-tenant event management,
ticket commerce, entrance control and local virtual-event playback.

## Technology stack

Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, Pydantic, Jinja2,
Bootstrap 5, vanilla JavaScript, pytest and optional Playwright browser tests.

## Implemented functionality

- Organizations, staff roles and tenant-scoped authorization.
- Venues, event schedules, publication, reserved seats and general admission.
- Transactional reservations, capacity protection, expiration and idempotent retries.
- Simulated checkout, payment retries, QR ticket issuance and unused-ticket refunds.
- Gate validation, duplicate-entry prevention and offline scan synchronization.
- Ticket-authorized local WebM playback, range delivery and viewer heartbeats.
- Customer and administrative interfaces, sales reconciliation and audit records.
- Development fixtures and automated PostgreSQL and browser workflow tests.

## Repository structure

- `app/`: API, domain modules, templates, static assets, seed tools and expiry worker.
- `migrations/`: PostgreSQL schema migrations.
- `tests/`: integration, concurrency and optional browser tests.
- `fixtures/media/`: original synthetic video, license and checksum.
- `requirements/`: separate runtime, test, browser and lint dependencies.
- `scripts/`: environment checks, repository inspection and optional media authoring.

## Development limitations

This foundation is not production-ready. Payments are simulated. Streaming uses
prerecorded local WebM segments; encoding, HLS/DASH, DRM and CDN delivery are not
implemented. Offline gate decisions remain provisional until synchronized.
Partial payments, settlements, ticket transfers and exit/re-entry workflows are
not implemented. Linux execution and package availability remain unverified.
The local API reference is server-rendered from the OpenAPI schema; interactive
request execution is not included. The machine-readable specification remains
available at `/openapi.json`.

## License

Original project code is distributed under the [MIT License](LICENSE).
Bundled dependencies retain their own licenses; see the
[third-party notices](app/static/vendor/THIRD-PARTY-NOTICES.md).
The synthetic video retains its [CC0 dedication](fixtures/media/LICENSE.txt).
