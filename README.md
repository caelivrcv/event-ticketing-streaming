# Stagepass

Event Ticketing, Access Control & Live Streaming Platform — an operational modular-monolith foundation, using Python 3.12, FastAPI, PostgreSQL, SQLAlchemy 2, Alembic, Jinja2, vendored Bootstrap 5 and vanilla JavaScript.

The connected release supports independent organizers and eight roles, venue and event creation, schedules, reserved seating and general admission, publication, expiring atomic reservations, simulated checkout, digital QR tickets, full refunds, check-in, offline gate synchronization, authorized local WebM playback, sales reconciliation and audit history. All demo organizations and transactions are fictional.

This is a foundation for commercial development. It is **not ready for public production traffic**. See [limitations](docs/LIMITATIONS.md) for the precise boundary and [architecture](docs/ARCHITECTURE.md) for transaction and recovery rules.

## Restricted Linux setup (without Docker or sudo)

Use preinstalled Python **3.12** (including venv/pip), PostgreSQL **16+** tools, and an accessible local PostgreSQL instance. A stopped server, absent binaries, missing native wheels or missing database privileges must be resolved by the workspace provider; this repository does not install system packages. See the exact [offline Linux procedure and readiness audit](docs/ALIGNERR_LINUX_READINESS.md), including startup of a user-owned PostgreSQL cluster when permitted. Linux execution remains unverified on this Windows host.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
# PACKAGE_MIRROR_URL must be the workspace's approved mirror (never public fallback).
python -m pip install --index-url "$PACKAGE_MIRROR_URL" --only-binary=:all: -r requirements/runtime.txt
# For a pre-provided offline wheelhouse instead:
# python -m pip install --no-index --find-links "$PACKAGE_WHEELHOUSE" --only-binary=:all: -r requirements/runtime.txt
```

Connect using a provider-supplied database role allowed to create databases, or the bootstrap role of your own local cluster. Create **new** dedicated databases; never reset an existing database. PGHOST/PGPORT/PGUSER must identify that cluster/role. The audit document covers a server that is not already running.

```bash
createdb stagepass
createdb stagepass_run_test
cp .env.example .env
# Edit DATABASE_URL to the supplied host/port/role/password before continuing.
python -m scripts.check_environment
python -m alembic upgrade head
# Supply STAGEPASS_DEMO_PASSWORD using the hidden prompt under Demo accounts.
python -m app.seed
```

Start the web server and expiry worker in separate terminals, from the repository root with the virtual environment active:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

```bash
python -m app.worker
# One sweep instead: python -m app.worker --once
```

Open [customer events](http://127.0.0.1:8000/), [sign in](http://127.0.0.1:8000/login), [organizer portal](http://127.0.0.1:8000/portal), or [offline API documentation](http://127.0.0.1:8000/docs). The OpenAPI document is at `/openapi.json`; `/health` checks database connectivity.

Dependencies must be installed initially. **Runtime requires no internet**, CDN, Docker, cloud account, payment account, FFmpeg or streaming provider. Bootstrap, Swagger UI and the synthetic WebM fixture are included locally. Browser tests and fixture regeneration are optional development tools.

## Demo accounts

Run the seed only with `APP_ENV=development`. Its functions also enforce that boundary. It is transactional and repeatable: once `super@demo.test` exists, rerunning makes no changes. It never resets passwords or wipes data. Use a fresh development database to recreate the complete fixture. Demo account hints appear in the login page only in development mode.

Before the first seed, supply `STAGEPASS_DEMO_PASSWORD` locally. Choose 12–256 characters without surrounding whitespace and keep it in your local password manager. No password is embedded in the repository or printed by the seed command.

```bash
read -r -s -p "Choose a local demo password: " STAGEPASS_DEMO_PASSWORD
printf '\n'
export STAGEPASS_DEMO_PASSWORD
python -m app.seed
```

In PowerShell, use `Read-Host -AsSecureString` and assign its value to the process environment:

```powershell
$demoPassword = Read-Host 'Choose a local demo password' -AsSecureString
$env:STAGEPASS_DEMO_PASSWORD = [System.Net.NetworkCredential]::new('', $demoPassword).Password
python -m app.seed
```

Repeat seeding never changes existing accounts. To deliberately rotate only the nine demo passwords, set the new local value and run `python -m app.seed --reset-demo-passwords`. This development-only operation revokes their sessions and preserves events, purchases and tickets. Existing databases are not automatically rotated by this update. Unset the value after using the development tools. See [the credential review](docs/CREDENTIAL_REVIEW.md).

| Account | Role | Organization |
| --- | --- | --- |
| super@demo.test | Platform superadministrator | All |
| admin@aurora.test | Organizer administrator | Aurora Arts Collective |
| manager@aurora.test | Event manager | Aurora |
| boxoffice@aurora.test | Box-office operator | Aurora |
| entrance@aurora.test | Entrance operator | Aurora |
| finance@aurora.test | Finance manager | Aurora |
| stream@aurora.test | Streaming operator | Aurora |
| customer@demo.test | Customer | Personal purchases |
| admin@horizon.test | Organizer administrator | Horizon Learning Guild |

The seed creates three published events, seating sections with accessible seats, general admission, a paid order with an accepted scan, and an interrupted unpaid checkout. Temporary seed holds expire normally; rerunning the seed does not renew them.

## Try the connected workflows

1. Sign in as an organizer. Create a venue and event, add a session, create reserved or general admission inventory, and publish. Virtual/hybrid events require stream configuration before publication.
2. Sign in as the customer. Choose an event and seats or a general admission quantity. Reserve, simulate a failed payment if desired, then retry successfully before the displayed deadline.
3. Open **My tickets**. Display the QR or expand its content for a USB scanner/paste-based gate workflow. The same ticket grants authorized playback for a hybrid or virtual event.
4. Sign in as the entrance operator. Select the event and scan/paste the QR content. Reusing it returns `duplicate`. **Prepare offline gate** saves a hashed entitlement snapshot and the gate shell. Disconnect, reload the gate page, make a provisional scan, reconnect and synchronize. Conflicts remain visible in audit records.
5. Finance can simulate a full refund for an unused paid order. It revokes the ticket and playback authorization and restores inventory. Organizer cancellation closes sales and refunds unused orders atomically; cancellation after accepted entry requires manual review and is rejected.
6. Review organizer sales, fees, payment reconciliation, inventory, attendance and audit history. Streaming staff can configure streams, catalog local `.webm` files and change stream state.

Browser offline mode requires HTTPS or localhost. A snapshot is only a provisional authorization source; disconnected gates cannot globally prevent duplicate physical entry.

## Tests and checks

Use a separate PostgreSQL database whose name ends with `_test`. Tests **truncate its application tables before each test**; never use a valuable database. Without `TEST_DATABASE_URL`, integration tests explicitly skip rather than substituting SQLite.

```bash
python -m pip install --index-url "$PACKAGE_MIRROR_URL" --only-binary=:all: -r requirements/test.txt
export TEST_DATABASE_URL='postgresql+psycopg://YOUR_ROLE:YOUR_PASSWORD@127.0.0.1:15432/stagepass_run_test'
export TEST_ALLOW_DATABASE_RESET=1  # Only this new disposable database may be truncated
python -m pytest -m 'not browser' --cov=app --cov-report=term-missing
# Optional lint tool, also from the mirror:
python -m pip install --index-url "$PACKAGE_MIRROR_URL" --only-binary=:all: -r requirements/lint.txt
python -m ruff check app tests scripts
python -m alembic check
```

Install test tools only from the approved mirror/wheelhouse. Optional browser tests use **already installed Chrome**, without downloading browser binaries:

```bash
python -m pip install --index-url "$PACKAGE_MIRROR_URL" --only-binary=:all: -r requirements/browser.txt
export CHROME_EXECUTABLE="$(command -v google-chrome)"
RUN_BROWSER_TESTS=1 python -m pytest -m browser
# Full suite including browsers:
RUN_BROWSER_TESTS=1 python -m pytest --cov=app
```

The browser suite starts and stops its own local server connected to the test database. Screenshots and server logs go to `var/test-results/` (override with TEST_ARTIFACT_DIR). It verifies purchase → QR → actual video playback, event creation/publication, offline reload, same-device duplicates and two-gate conflict synchronization, and responsive layouts at 390, 768 and 1440 pixels. Chrome must already have its system libraries and sandbox support.

Concurrency tests use independent HTTP requests and PostgreSQL connections. They race eight reservations for one seat, simultaneous confirmations of one order, general admission capacity, duplicate entry, repeated idempotency keys and overlapping offline batches. Database guards, expiry restoration, refund/re-sale, authorization, financial reconciliation and transaction interruption are also tested.

## API usage

See [API notes](docs/API.md). Log in with JSON; mobile clients use the returned opaque bearer token. Cookie-authenticated browser mutations also need `X-CSRF-Token`. Reservation, checkout, payment confirmation, cancellation, refund and check-in commands require an `Idempotency-Key` containing 8–128 characters. Retry with the **same key and payload** after a lost response. A changed payload under the same key is rejected. Payment retries after a deliberate failure need a new key.

Money is integer USD cents. Platform fees are included in the ticket price, snapshotted at reservation creation and rounded to the nearest cent. All datetime inputs require an explicit UTC offset. Collections expose `items`, `offset`, `limit` and `total` on paginated operational routes. Returned state is authoritative; cached frontend selections are never a lock.

## Repository map

```text
app/
  api.py, schemas.py, contracts.py    REST adapters and validation
  security.py, commands.py           Authentication, authorization, idempotency
  models.py, db.py                   Database schema and unit of work
  modules/
    events.py                       Lifecycle and cancellation
    reservations.py                 Inventory holds and expiry
    commerce.py, payments.py         Checkout orchestration and local processor
    ticketing.py                     Transactional ticket issuance
    access.py                       Gate validation and audit
    streaming.py                    Catalog, entitlement and media delivery
    reporting.py                    Revenue reconciliation and operations
  templates/, static/               Responsive web portals and vendored assets
  seed.py, worker.py                 Repeatable demo and durable expiry sweeps
migrations/                         Explicit Alembic schema revision
fixtures/media/                     Original CC0 synthetic video
scripts/generate_media.py            Optional Canvas/MediaRecorder authoring
tests/                              PostgreSQL and Playwright workflows
docs/                               Design decisions, API, scope and roadmap
requirements/                      Separate pinned runtime/test/browser/lint sets
requirements.lock                   Aggregate development snapshot
```

Configuration comes from repository-root `.env` or environment variables. APP_ENV_FILE selects another file; MEDIA_ROOT, RUNTIME_DIR and WORKER_LOG_FILE accept absolute paths or paths relative to the repository, independent of process cwd. Logs default to stderr. TMPDIR controls Python temporary storage on Linux. No `.env`, virtual environment, database data directory or browser cache belongs in source control. Use `python -m scripts.audit_repository --output var/audit/repository.json` to inspect the source-only manifest before packaging. The Linux readiness audit records the workspace state before Git initialization and publication.



## License

Original project code is licensed under the [MIT License](LICENSE).
Third-party assets and media fixtures retain their included licenses and notices.
