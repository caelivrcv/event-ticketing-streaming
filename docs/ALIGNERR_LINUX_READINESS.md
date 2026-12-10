# Restricted offline Linux readiness audit

Historical scope: this report records the pre-publication workspace. Later authorized Git initialization/publication supersedes its Git-status observations only. The Kaspersky-associated strict browser-network failure and unverified Linux/runtime mirror compatibility remain unresolved; publication does not change those results.

Audit started December 10, 2026. This report records the existing application; it does not introduce new ticketing functionality. Verification host: Windows, Python 3.12.10. Linux/WSL execution is unavailable in this session (WSL access denied). Linux execution and the target package mirror remain unverified.

## Findings recorded before compatibility changes

1. **Blocking setup documentation:** README assumes sudo, apt-get, systemctl and browser downloads, contrary to the target workspace restrictions. PostgreSQL availability does not imply that a server is running or that the current user can create databases.
2. **Working-directory dependence:** default `.env` and media directory resolve against the process working directory. Static/templates already resolve relative to the application file. Alembic and browser test artifacts also assume repository-root startup.
3. **Worker termination:** the worker creates a stop event but never signals it. SIGTERM has no graceful cleanup protocol, and database calls have no finite lock/statement/connect timeout. Uvicorn has its own graceful handling; the SQLAlchemy engine has no explicit disposal lifespan.
4. **Dependencies:** runtime, test, lint and browser tools are bundled together in the flat requirements.lock and dev extra. `python-multipart` is installed despite all inputs using JSON. Native wheels (psycopg-binary, pydantic-core, SQLAlchemy/greenlet and optional Playwright) require matching mirror artifacts; availability cannot be inferred from Windows installation.
5. **Chrome selection:** optional tests and media authoring default to downloaded Playwright Chromium, despite locally installed Chrome. Test logs/screenshots are fixed under `test-results/`.
6. **Media:** the original WebM fixture and vendored Bootstrap/Swagger files exist. Path traversal is already guarded. Checksums use `read_bytes()` (whole-file allocation) and unreadable media can raise an uncaught OSError. HTTP ranges are delegated to installed Starlette and need renewed verification. POSIX permissions cannot be verified on this host.
7. **Test isolation:** fixtures truncate the configured `_test` database. The suffix is a useful guard but does not prove the database is disposable or different from the development endpoint. Existing databases will not be reset by this audit; verification will use a newly named disposable database.
8. **Transactions:** event row locks, advisory command locks, expiry recovery and the unique-live-ticket index are present. No removal or redesign is proposed. Current test status needs independent rerun.
9. **Offline gate:** service worker, hashed snapshot, provisional local queue and server reconciliation are present. Existing browser test covers reload/sync, but a same-device offline duplicate and independent disconnected gates need explicit regression coverage. Snapshots are not tamper-proof credentials.
10. **Repository:** no `.git` repository exists, so tracked/untracked status cannot be established and no history will be fabricated. The workspace contains `.env`, `.venv`, portable Windows PostgreSQL/browser binaries, caches, logs and screenshots. Existing ignores cover several of these, but copying the directory wholesale would be unsafe. Useful sources and the synthetic fixture must be preserved.

Planned minimal changes: portable anchored/configurable paths, bounded database waits, graceful worker shutdown, explicit test database opt-in, local Chrome selection, separate dependency sets, streamed checksum/read errors, ignore/packaging guidance, and targeted reliability tests. Final commands/results and the exact no-sudo Linux procedure will be appended after verification.

## Compatibility matrix and fixes

| Check | Current evidence | Target Linux status |
| --- | --- | --- |
| Python 3.12 runtime | Existing 3.12.10 interpreter; clean runtime-only install from local cache; real HTTP smoke passed | Interpreter/venv/pip must be supplied; unverified |
| PostgreSQL | Real 17.9 instance; new audit databases; fresh migrations; no SQLite fallback | Local 16+ instance or user-owned cluster required; Linux startup unverified |
| Paths/configuration | Repository-anchored defaults; absolute and relative overrides; worker launched from another cwd in tests | POSIX-compatible pathlib code; actual Linux paths/permissions unverified |
| Worker | Separate process one-shot/repeat recovery; handled in-process SIGTERM; pool disposal; finite DB waits | Native `kill -TERM` behavior still requires Linux verification |
| API shutdown | ASGI lifespan disposal tested | Actual Linux Uvicorn process shutdown unverified |
| Local assets | Bootstrap and Swagger files readable; runtime-only HTTP endpoints return 200; no CDN configured | Files must be present/readable |
| WebM | Original 178,728-byte fixture unchanged; SHA-256, authorization, ranges and real playback passed | POSIX read/parent traversal permissions must be checked there |
| Installed Chrome | Purchase, video, UI, responsive and offline tests passed | Chrome, shared libraries and working sandbox must be supplied |
| Strict browser no-external-request check | **Fails on host-injected Kaspersky script**, with installed Chrome and pre-existing Chromium | Must rerun on clean target; do not treat this check as passed |
| Package mirror | No target mirror URL/access supplied; no mirror claims | Matching Linux CPython 3.12 wheels are a prerequisite |
| Repository packaging | Source allowlist scanner has no issues; no source symlinks/native binaries/large files | Raw workspace must not be copied wholesale |

Fixes preserve event/advisory locks, READ COMMITTED transactions, constraints, ticket uniqueness and domain behavior. No schema revision or new ticketing feature was introduced.

## Dependencies and installation assumptions

`requirements/runtime.txt` pins the application/migration dependency closure from the existing verified snapshot. A clean Windows virtual environment installed **27 packages offline from the existing cache**, passed dependency checks, imported the API/worker, and served HTTP without pytest, Playwright, HTTPX or multipart support. This proves runtime separation on this host only.

`requirements/test.txt` adds pytest, coverage and HTTPX. `requirements/browser.txt` additionally adds Playwright; it does not install a browser. `requirements/lint.txt` is Ruff only. `requirements.lock` includes those sets as the aggregate development snapshot. The unused python-multipart requirement was removed. Browser/media tooling is optional and no longer part of the dev extra by default.

The mirror/wheelhouse must supply the exact pins and their platform artifacts. In particular, psycopg-binary, pydantic-core, greenlet, MarkupSafe and SQLAlchemy can require architecture/ABI-specific wheels; optional coverage, Ruff and Playwright also have platform components. `colorama` and `tzdata` are conditional Windows requirements. No compiler, GPU, system package installation, FFmpeg, CDN or codec download is required by the runtime. FastAPI's transitive opentelemetry-api package has no exporter configured by this application.

If an exact pin is absent from the restricted mirror, installation is **blocked** until a compatible version set is selected and fully reverified. Do not silently use PyPI, an extra index, source compilation, an untrusted wheel or a copied Windows virtual environment. Python must already include venv and pip; do not download a bootstrap script.

## Exact Linux setup procedure (not executed on this Windows host)

### 1. Inspect supplied tools and choose writable locations

Start from the source checkout. Do not copy `.venv`, `.runtime`, `.env`, PostgreSQL data, caches or screenshots from the Windows workspace.

```bash
cd /path/to/event-ticketing-streaming
python3.12 --version
command -v psql pg_ctl initdb createdb
command -v google-chrome
export RUNTIME_DIR="$PWD/var"  # or an absolute writable workspace directory
mkdir -p "$RUNTIME_DIR/tmp" "$RUNTIME_DIR/logs"
export TMPDIR="$RUNTIME_DIR/tmp"
umask 077
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip --version
```

Missing tools, filesystem permissions, Chrome libraries/sandbox support or package artifacts are workspace-provider blockers. Do not use sudo, apt-get, systemctl, Docker or browser downloads. If PostgreSQL tools are supplied outside PATH, add only their provider-confirmed bin directory to PATH.

### 2. Install from the provided mirror or offline wheelhouse

Use **one** of the following. Both require existing approved artifacts. Neither was verified against the target mirror in this audit.

```bash
# A completely offline wheelhouse:
: "${PACKAGE_WHEELHOUSE:?Set the provided wheelhouse directory}"
python -m pip install --no-index --find-links "$PACKAGE_WHEELHOUSE" \
  --only-binary=:all: -r requirements/runtime.txt
```

```bash
# Alternatively, only the workspace-provided package mirror:
: "${PACKAGE_MIRROR_URL:?Set the approved package mirror URL}"
PIP_CONFIG_FILE=/dev/null PIP_EXTRA_INDEX_URL= python -m pip install \
  --index-url "$PACKAGE_MIRROR_URL" --only-binary=:all: -r requirements/runtime.txt
```

Do not upgrade pip or install this checkout as a build step unless the necessary build dependencies are also supplied. Source execution from the checkout needs no editable/package build. Keep mirror credentials out of files and command logs.

### 3. Connect to PostgreSQL, or start a private user-owned cluster

First obtain the provided connection details and check the server, without assuming it runs:

```bash
# Set PGHOST, PGPORT, PGUSER and authentication using provider-supplied details.
psql -d postgres -c 'SELECT version();'
```

If a local provider-managed instance is available, use its allocated database/role and skip the private-cluster commands. If it is stopped and the current user cannot control it, request provider action; do not attempt privileged service management.

If the PostgreSQL binaries are available **and** this user is permitted to own a private cluster, the following creates a **new** data directory. Run as an ordinary user (initdb refuses root). Never initialize over an existing directory or remove an existing cluster.

```bash
STAGEPASS_PGDATA="$RUNTIME_DIR/pgdata"
STAGEPASS_PGSOCKET="$RUNTIME_DIR/pgsocket"
mkdir -p "$STAGEPASS_PGSOCKET"
chmod 700 "$STAGEPASS_PGSOCKET"
if test -e "$STAGEPASS_PGDATA"; then
  echo 'Data directory exists: inspect ownership/status; do not reinitialize.'
else
  initdb -D "$STAGEPASS_PGDATA" --username="$USER" --encoding=UTF8 --locale=C \
    --auth-local=peer --auth-host=scram-sha-256 --pwprompt
fi
# Continue only for the verified user-owned cluster, and an unused port:
pg_ctl -D "$STAGEPASS_PGDATA" status
# If stopped:
pg_ctl -D "$STAGEPASS_PGDATA" -l "$RUNTIME_DIR/logs/postgres.log" \
  -o "-h 127.0.0.1 -p 15432 -k '$STAGEPASS_PGSOCKET' -c shared_buffers=128MB -c max_connections=60" -w start
export PGHOST="$STAGEPASS_PGSOCKET" PGPORT=15432 PGUSER="$USER"
psql -d postgres -c 'SELECT 1;'
```

If port 15432 is occupied, choose another unprivileged port and update both PostgreSQL and DATABASE_URL. Example memory/connection limits fit the stated resources but are not a throughput benchmark. The API defaults to a pool of 5 plus 5 overflow; the separate worker has its own pool. Start one API process on this four-core workspace.

For this new private cluster, create a login role and **new** databases; if a name already exists, stop and select a different name rather than reset it. A provider-managed instance may instead require the provider to allocate them.

```bash
createuser --login --pwprompt stagepass
createdb --owner=stagepass stagepass
createdb --owner=stagepass stagepass_readiness_test
cp .env.example .env  # only if no local .env exists; otherwise edit the existing file
```

Edit `.env`: use the correct TCP endpoint, chosen role and URL-encoded password, for example `DATABASE_URL=postgresql+psycopg://stagepass:URL_ENCODED_PASSWORD@127.0.0.1:15432/stagepass`. Keep credentials local. Set APP_ENV=development only for fictional demo seeding. Absolute MEDIA_ROOT and RUNTIME_DIR are supported; relative paths resolve from the checkout. APP_ENV_FILE selects another configuration file independently of cwd.

### 4. Verify media, migrate and seed

```bash
test -r fixtures/media/welcome.webm
(cd fixtures/media && sha256sum -c SHA256SUMS)
python -m scripts.check_environment
python -m alembic upgrade head
python -m alembic check
# Supply STAGEPASS_DEMO_PASSWORD locally as described in README before first seeding.
python -m app.seed
python -m app.seed  # should report existing demo and make no changes
```

The directory chain must be traversable and files readable by the process. Media and static directories do not need write access. The original fixture SHA-256 is `18169350e4fd5f094784e6ff697e76e045354d73b3b923a4230560ee369b396e`. Preflight reads the database and files, and creates/checks only RUNTIME_DIR; it does not migrate, seed or start PostgreSQL. Do not regenerate the fixture for runtime setup.

### 5. Start API and worker independently

In separate activated terminals, from the checkout:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

```bash
python -m app.worker --once
python -m app.worker
```

Open `/`, `/login`, `/portal`, `/docs` and `/health` at `http://127.0.0.1:8000`. Development credentials are in README. COOKIE_SECURE must be false for plain localhost HTTP and true behind correctly configured HTTPS. Binding to localhost is intentional.

Logs default to stderr. WORKER_LOG_FILE can select a writable file; API stdout/stderr can be redirected to `$RUNTIME_DIR/logs/api.log`. Access logging is disabled in the example because playback URLs contain short-lived query tokens. Python temporary storage follows TMPDIR. There is no application encoder or required temporary media output.

Stop API/worker with Ctrl+C or `kill -TERM <their-pid>` and wait for exit. The worker finishes its current transaction (database statements have finite timeouts), stops between events and disposes its pool. It restarts from persisted expiry state. Stop **only your own private PostgreSQL cluster**, after clients exit, using `pg_ctl -D "$STAGEPASS_PGDATA" -m fast -w stop`. Do not stop a provider-managed server or remove data directories.

### 6. Tests using an explicitly disposable database

Install test and optional browser/lint requirements with the same approved-mirror or wheelhouse flags used above. Example for the mirror:

```bash
PIP_CONFIG_FILE=/dev/null PIP_EXTRA_INDEX_URL= python -m pip install \
  --index-url "$PACKAGE_MIRROR_URL" --only-binary=:all: -r requirements/test.txt
export TEST_DATABASE_URL='postgresql+psycopg://stagepass:URL_ENCODED_PASSWORD@127.0.0.1:15432/stagepass_readiness_test'
export TEST_ALLOW_DATABASE_RESET=1
python -m pytest -m 'not browser' --cov=app --cov-report=term-missing
```

Fixtures migrate and truncate **only the explicitly named disposable test database**. A `_test` suffix, PostgreSQL URL, reset opt-in and a target different from DATABASE_URL and the configured `.env` database are all required. Never assign TEST_DATABASE_URL to development data. The guards cannot prove disposability or resolve every DNS alias; operator allocation remains necessary.

```bash
PIP_CONFIG_FILE=/dev/null PIP_EXTRA_INDEX_URL= python -m pip install \
  --index-url "$PACKAGE_MIRROR_URL" --only-binary=:all: -r requirements/browser.txt
export CHROME_EXECUTABLE="$(command -v google-chrome)"  # or provider-confirmed absolute path
export TEST_ARTIFACT_DIR="$RUNTIME_DIR/test-results"
RUN_BROWSER_TESTS=1 python -m pytest --cov=app
```

Do not run `playwright install`, `install-deps`, download codecs or add an automatic `--no-sandbox` workaround. If Chrome cannot launch in this restricted workspace, report the exact environment blocker and run the API tests separately. Optional fixture authoring is `python -m scripts.generate_media`; it also uses existing Chrome and is unnecessary for validation or runtime.

## Actual verification commands and outcomes

All commands below ran on Windows; Linux code paths have not been executed.

| Check | Commands / result |
| --- | --- |
| Baseline | Newly created `stagepass_audit_20261210_test`; `TEST_DATABASE_URL=... RUN_BROWSER_TESTS=1 python -m pytest -q --tb=short` → **42 passed** in 71.88s, using the pre-existing browser cache |
| Updated suite | Newly created `stagepass_audit_final_20261210_test`; reset opt-in set, CHROME_EXECUTABLE pointed to installed Chrome; `python -m pytest -q --tb=short --cov=app --cov-report=term-missing` → **55 passed, 1 failed**, 62.23s; 97% parent-process Python coverage |
| Failure isolation | Same strict docs test with pre-existing cached Chromium → same unexpected Kaspersky request; test remains failing, no whitelist added |
| Shutdown addition | `python -m pytest tests/test_linux_readiness.py::test_application_shutdown_disposes_pool -q` → passed; current collection contains **57 tests**, 56 distinct passes across updated runs and one unresolved browser-environment failure |
| Minimum dependencies | `uv venv --python .venv/Scripts/python.exe .runtime/runtime-audit`; `uv pip install --offline --python .runtime/runtime-audit/Scripts/python.exe -r requirements/runtime.txt` → installed 27 cached Windows packages; optional packages absent; `uv pip check --python ...` → compatible |
| Runtime HTTP | Temporary Uvicorn from runtime-only environment, disposable audit DB → 200 for health, catalog shell, docs, OpenAPI and vendored Bootstrap/Swagger assets; stopped only that temporary process |
| Fresh migrations | First-use upgrade via fixtures on both new audit DBs; runtime-only `python -m alembic upgrade head` repeat and `python -m alembic check` → no drift; no existing database reset/downgrade performed |
| Environment | `python -m scripts.check_environment` with audit DB → PostgreSQL 170009 reachable, media checksum/read and local assets verified, writable runtime directory |
| Worker | Runtime-only `python -m app.worker --once` on audit DB → success, zero expired holds; independent-process recovery tests ran two successive one-shots against expired checkout |
| Static checks | `python -m ruff check app tests scripts migrations`, Ruff formatting, `node --check app/static/app.js`, `node --check app/static/sw.js` → passed |
| Packaging | `python -m scripts.audit_repository --output var/audit/repository.json` → no source issues; no Git metadata, source symlinks, native binaries or source files over 10 MiB |

The baseline and final audit databases were new and explicitly disposable. Fixtures truncated these audit databases during their tests. Existing development and earlier test databases were not reset or downgraded. One initial preflight/schema smoke used the existing development configuration; its one-shot worker reported zero expired reservations. A later explicit runtime-only smoke used the final audit database as intended.

## Reservation and payment verification

The retained tests race eight seat reservations and eight payment confirmations, protect admission capacity, replay idempotency keys, reject changed payloads, expire/restore holds, retry failed payments, roll back interrupted issuance, refund/re-sell unused tickets and reconcile revenue. The new connection test held four transactions simultaneously and observed **four distinct PostgreSQL backend PIDs**, READ COMMITTED and nonzero lock/statement timeouts. No isolation or lock guard was removed. The database unique-active-ticket guard also passed independently.

## Offline gate verification

Installed Chrome verified snapshot preparation, offline shell reload, provisional entry, a repeated offline scan on the same device (duplicate without another queue item), reconnect/sync and subsequent duplicate rejection. Two isolated browser contexts both provisionally admitted the same ticket while disconnected; first synchronization was accepted, second returned duplicate. Both server reconciliation/audit records were verified. Batch replay and overlapping-batch lock tests also passed.

Snapshots are mutable local caches, not signed or tamper-proof security credentials. Different disconnected gates cannot globally guarantee unique physical admission. No claim of that guarantee is made.

## Streaming verification

API tests verified catalog checksums, ticket/session/token authorization, ownership, expiry, refund revocation, heartbeat persistence, missing/corrupt media handling and a simulated permission-denied read. HTTP checks passed full media, prefix range, suffix range, open-ended range, content length/content range and unsatisfiable 416 responses. Installed Chrome advanced actual WebM playback time after a real customer purchase.

These are browser-level and API-level results on Windows. Real Linux permissions and codecs/shared-library availability remain unverified. The fixture was not regenerated or changed; no FFmpeg or external media service was used. The subsystem remains local WebM delivery with a custom JSON playlist, not HLS/DASH, transcoding, DRM, adaptive bitrate or a production CDN. Each delivery still hashes the full file (bounded memory, linear I/O); large-media performance is unbenchmarked. Serve catalogued files as immutable to avoid filesystem replacement races.

## Administrative and customer UI verification

Installed Chrome verified platform organizer/account creation, organizer login, venue creation, event scheduling/seating/publication, customer selection/reservation/simulated payment, readable QR images, gate operations, virtual playback, reports and audit navigation. Responsive checks passed at 390/768/1440 pixels with reduced motion. The only failing browser assertion is the strict documentation no-external-request assertion described below.

## Remaining blockers and risks

1. **Actual Linux execution is unverified.** WSL access is denied on this Windows host. POSIX process shutdown, file modes, installed Chrome libraries/sandbox and local PostgreSQL startup need target execution.
2. **Restricted mirror availability is unknown.** No mirror endpoint or Linux wheelhouse was supplied. Cached Windows installs are not evidence for Linux packages or ABI compatibility.
3. **Strict offline-browser check fails on this host.** Both installed Chrome and cached Chromium attempted `gc.kis.v2.scr.kaspersky-labs.com/.../main.js`. No application source references that host; the request is associated with host Kaspersky injection. The test blocked it and still rendered local Swagger operations, but correctly failed because an external request was attempted. Antivirus settings and the test were not weakened. Rerun on the target's clean browser environment; do not report the current full suite as green.
4. **Workspace is not a Git repository.** `git status --short` fails with “not a git repository”; tracked/untracked state cannot be asserted. No history, commit, push, upload or archive was created.
5. **Raw workspace contains local artifacts.** At inspection, `.runtime` contained about 1.22 GB and 186 native binaries; `.venv` about 209 MB and 35 native binaries, plus `.env`, logs, caches and screenshots. They were preserved and excluded, not deleted. The source-only set is roughly 2.3 MB and has no native binaries or symlinks. The scanner is an allowlist and limited secret-pattern check, not a guarantee against all secrets.
6. The installed Starlette TestClient emits a non-failing HTTPX transport deprecation warning. Existing financial/security/scale limitations remain in LIMITATIONS.md. The four-core/16-GB configuration was not load benchmarked.

## Exact files changed

Modified:

- `.env.example`, `.gitignore`: portable settings and local artifact/key/build exclusions.
- `pyproject.toml`, `requirements.lock`: remove unused multipart, separate optional dependencies and aggregate pinned sets.
- `README.md`, `docs/ARCHITECTURE.md`, `docs/LIMITATIONS.md`, `docs/VERIFICATION.md`: no-sudo operation and current/historical verification boundaries.
- `app/config.py`, `app/db.py`: anchored paths, writable-location overrides and bounded connection/pool/wait settings.
- `app/main.py`, `app/worker.py`: pool cleanup, controlled database-unavailable responses and signal-aware independent worker.
- `app/modules/streaming.py`, `app/api.py`, `app/seed.py`: bounded-memory checksum and controlled media read errors.
- `alembic.ini`, `migrations/env.py`: anchored migration location and connection disposal; no schema migration changed.
- `scripts/generate_media.py`: optional installed-Chrome selection and configured output directory.
- `tests/conftest.py`, `tests/test_browser.py`: destructive-fixture guard, configured artifacts/local Chrome, venue/platform and offline duplicate/conflict verification.

Added:

- `docs/ALIGNERR_LINUX_READINESS.md` (this report).
- `requirements/runtime.txt`, `requirements/test.txt`, `requirements/browser.txt`, `requirements/lint.txt`.
- `app/browser_support.py`.
- `scripts/__init__.py`, `scripts/check_environment.py`, `scripts/audit_repository.py`.
- `tests/database_safety.py`, `tests/test_linux_readiness.py`.
- `fixtures/media/SHA256SUMS` (existing media preserved byte-for-byte).

No legitimate source, migration, fixture or test was removed.

## Repository packaging checklist and conclusion

- [x] Inspect source allowlist, private-key/common credential patterns, symlinks, large files and native binaries.
- [x] Preserve synthetic media/license, all migrations, tests, templates, vendored assets and licenses.
- [x] Exclude `.env` (keep `.env.example`), `.venv*`, `.runtime`, PostgreSQL clusters, node_modules, caches, logs, keys, build outputs and test screenshots.
- [x] Produce only an ignored JSON manifest with `python -m scripts.audit_repository --output var/audit/repository.json`; no ZIP generated.
- [x] Document commands, test failures, actual browser playback and concurrency evidence without claiming Linux execution.
- [ ] Verify exact Linux mirror artifacts and run the documented procedure on the target host.
- [ ] Rerun the strict browser external-request check in an environment without host injection.
- [ ] Establish real Git tracking and manually review the manifest/credentials before any future separately authorized publication.

**Conclusion:** the existing source repository is prepared for a restricted no-sudo/offline Linux trial, with minimal compatibility changes and preserved transaction safeguards. It is **conditionally ready**, not Linux-certified or fully green in the current browser environment. The raw Windows workspace is not a portable package. No upload, publication, reset of a pre-existing database or archive was performed.
