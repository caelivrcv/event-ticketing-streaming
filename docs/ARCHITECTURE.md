# Architecture and correctness

## Modular monolith

FastAPI routes adapt typed requests into domain functions. Reservations, payments, ticketing, access and streaming are separate modules sharing one PostgreSQL unit of work. Commerce orchestrates payment and ticket issuance in a single transaction. This avoids a paid-but-unticketed state without introducing distributed delivery. An eventual real payment integration will require verified webhooks, durable outbox/inbox delivery and explicit reconciliation of external side effects.

The web shell is Jinja2; vanilla JavaScript calls the same versioned REST API intended for future Flutter clients. Bootstrap and Swagger UI are vendored. No menu item leads to a placeholder feature.

## Tenant boundary

Organizations own venues and events. Inventory, orders, tickets, scans and streams derive their organization through the event. Organizer reads always filter by that organization; individual-resource access verifies ownership. Cross-tenant staff resources return 404. Public published events are intentionally visible across organizations. Customers may buy across organizations but can only see their own reservations, orders, tickets and playback sessions.

This release assigns one role and at most one organization to an account. Superadministrators explicitly bypass tenant guards. Composite foreign keys prevent selecting another tenant's venue for an event and mismatching an inventory unit's type or reservation with its event. PostgreSQL row-level security is not implemented; application guards and boundary tests protect API access.

## Transaction boundary and lock order

Every request uses a SQLAlchemy transaction. Function-scoped yield dependencies finish commit/rollback **before the response is sent**. Domain errors roll back all changes, including command and audit records. No shared SQLAlchemy Session crosses requests or worker threads.

1. A mutating commerce command acquires a transaction-scoped advisory lock derived from `(actor, command scope, idempotency key)`.
2. It verifies the stored request fingerprint or continues with new work.
3. It locks the event row using `SELECT ... FOR UPDATE`.
4. It checks current state and expires outstanding holds when appropriate.
5. It updates inventory, reservation, order, payment and tickets, then persists the command response and audit entry.
6. Commit releases every lock. A lost response can safely replay the persisted command result.

Offline batches acquire **all** their advisory locks in sorted order before locking the event. Otherwise an overlapping batch could hold a command lock while waiting for an event lock held by a batch waiting on that command.

All inventory writers follow the event-lock protocol: reserve, payment, cancellation, refund, lifecycle changes and the expiry worker. PostgreSQL's default **READ COMMITTED** isolation lets each statement see the newly committed winner after waiting. Do not change isolation or add inventory writers without reviewing this protocol.

The event is deliberately a coarse serialization boundary. Independent events proceed concurrently; a single busy event queues writers. This implementation establishes correctness and is not a high-throughput benchmark. A later design can lock inventory allocations in deterministic order, retaining the database invariant and tests.

## Database invariants

Inventory consists of one row per reserved seat or admission unit. `(event_id, label)` is unique. States are constrained to `available`, `held`, `sold`; available units have no reservation, while held/sold units must reference one in the same event.

One order may reference a reservation; one simulated payment may reference an order. Most importantly, a **partial unique index on ticket.unit_id while status is valid or used** prevents two active tickets for the same inventory unit even if an application writer makes a mistake. Cancelled tickets remain historical records and do not prevent refund/re-sale.

Money uses nonnegative integer cents. Organization fees are basis points, snapshotted on the reservation; the order rounds once using `(total * fee_bps + 5000) // 10000`. Refunds reverse the entire order and its fee. Reconciliation compares successful payment amounts to gross paid sales less refunds.

## State machines

| Resource | Transitions |
| --- | --- |
| Event | draft → published → cancelled; draft → cancelled |
| Reservation | held → confirmed / expired / cancelled; confirmed → refunded |
| Inventory | available → held → sold; held → available on expiry/cancellation; sold → available on unused full refund |
| Order | pending → failed → paid; pending → paid; pending/failed → cancelled; paid → refunded |
| Payment | pending → failed / succeeded; failed → succeeded; succeeded → refunded |
| Ticket | valid → used / cancelled; used is terminal for this release |
| Stream | ready → live / ended; live → ended; ended → ready for an explicit operator recovery |

Commands validate transitions under locks. Repeated successful commands are replayed. A repeated confirmation under a different key returns the existing paid order and tickets. Ticket issuance also checks the order's existing ticket set before issuing.

## Recovery rules

Expiry is persisted in `expires_at`, never entrusted to browser timers. The optional worker scans overdue held reservations, locks each event with `SKIP LOCKED`, restores inventory and cancels unfinished orders. Competing reservation/payment commands perform the same expiry check under the event lock. Event availability reads show expired holds as available without mutating state. If an invalid command raises after an expiry check, its transaction rolls back; the next valid command or worker sweep persists cleanup.

An interrupted transaction rolls back payment and issuance together. An interrupted process after commit leaves a replayable command result. An unpaid committed checkout remains resumable until hold expiration; failure does not extend its deadline. The worker keeps no authoritative in-memory queue and can restart at any time.

Event cancellation is one atomic transaction: refund all unused paid orders, cancel active holds and pending payments, then close the event. If any accepted physical entry exists, cancellation is rejected for manual financial review. Whole-order refunds after entry are rejected.

## Gate and offline semantics

Check-in resolves a high-entropy QR token, verifies tenant/event, locks the event and ticket, and accepts only a valid ticket. Accepted and rejected scans both retain operator, checkpoint, device timestamp, received timestamp and offline flag. Idempotency replays do not duplicate scan/audit entries. Current occupancy is modeled as accepted entry count; exits and re-entry are not yet supported.

Offline preparation caches the gate shell and a hashed entitlement snapshot for that operator/event. Local provisional acceptance requires a valid snapshot match and no same-device queued duplicate. Queue records have stable scan IDs. The server revalidates the current ticket state on sync; the first accepted scan **received by the server** wins, regardless of client timestamp. Another gate's earlier offline timestamp does not overturn committed access. Snapshots and device clocks are not trusted for authoritative entry.

## Streaming boundary

`modules/streaming.py` is an independent authorization/catalog/delivery interface. Original prerecorded WebM fixtures are independently playable segments in a **custom JSON playlist**, not an HLS/DASH manifest or a continuous encoder output. The browser demonstrates sequential playback using its native WebM support.

Stream and segment catalog state live in PostgreSQL. Catalog entries have sequence, duration, filename and SHA-256; all files resolve inside MEDIA_ROOT. Delivery checks file integrity and supports byte ranges. A valid personal ticket grants a random two-hour playback token, stored hashed. Each manifest, segment and heartbeat request checks the authenticated owner, token, expiry, ticket status, event status and stream state. Refund/cancellation immediately revokes subsequent requests. A browser may finish bytes already received.

Native video requests send the playback token as a query parameter, additionally requiring the authenticated user cookie. JSON API clients can send X-Playback-Token instead. Referrers are disabled and media is no-store. Production access logging must redact query tokens. Viewer counts use persisted heartbeats within 90 seconds; they are approximate session counts, not unique people. Worker/server restart does not erase playback authorizations or catalog state.

## Operational security

Passwords use salted PBKDF2-HMAC-SHA256 with 600,000 rounds. Opaque session tokens are random and stored hashed; browser cookies are HttpOnly and SameSite=Strict. Cookie mutations require the session's CSRF token. Origin checking blocks cross-origin mutations; bearer clients do not need CSRF. Set COOKIE_SECURE=true behind HTTPS. The local runtime uses no trusted remote script or stylesheet.

This foundation intentionally has no public registration, password recovery, MFA, brute-force protection, payment credentials, tenant billing or production deployment configuration. Those are explicit roadmap work, not implicit production assurances.

## Restricted workspace operation

Configuration and default media paths are anchored to the repository. Absolute MEDIA_ROOT, RUNTIME_DIR and WORKER_LOG_FILE can point outside a read-only checkout; logs otherwise go to stderr. Database connections use finite connect, lock and statement timeouts without changing READ COMMITTED isolation or lock ordering. Each process has a bounded pool (default five plus five overflow). The worker handles SIGINT/SIGTERM, finishes its current bounded transaction, stops between events and disposes its pool. The API disposes its pool on ASGI lifespan shutdown. Actual POSIX process signals still require Linux verification.

Runtime/test/browser/lint requirements are separate. Optional browser tooling selects installed Chrome or CHROME_EXECUTABLE. The committed original WebM remains the runtime fixture; neither generation nor an encoder is required. Checksums read through bounded buffers, and media read errors have a controlled 503 contract. Treat catalogued files as immutable during playback; permission/path replacement between authorization/checksum and FileResponse delivery is not an atomic filesystem operation.

