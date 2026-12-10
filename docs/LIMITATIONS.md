# Release scope and known limitations

The operational scope is the connected initial release A–G from the project brief, with the following explicit boundaries.

| Area | Operational now | Deferred |
| --- | --- | --- |
| Platform | Organizers, eight roles, staff account creation, login/logout, tenant isolation, audit | Subscription billing, multi-organization memberships, custom permissions, password recovery, MFA, public registration |
| Events and venues | Venues, event drafts, sessions, sections/rows/seats, accessibility flag, admission zones, publication, restricted atomic cancellation | Reusable venue map editor, graphical drag-and-drop, rescheduling, staff assignments, categories, full lifecycle history UI |
| Reservations | Event-serialized atomic seat/admission holds, expiry, ownership, idempotency, cancellation, restart-safe sweeper | High-scale per-unit allocation optimization, quotas and fairness, multi-event carts, waitlists, promotions |
| Commerce | Checkout, payment intent, failure/retry, atomic success/issuance, unused full refund, reconciliation | Real processor, partial/split payments, partial refunds, chargebacks, tax, currencies beyond USD |
| Tickets/access | Personal tickets, SVG QR, scanner/paste input, one-time entry, audit, offline snapshot/queue/reload/sync/conflicts | Camera QR decoder, wallet/mobile SDK, ticket transfer, exits, re-entry, gate-device registration, trusted offline clock |
| Streaming | Local WebM catalog and JSON playlist, owner/ticket/session authorization, token expiry, media checksum/range delivery, heartbeat sessions, actual browser playback | Encoder/transcoder, live ingest, adaptive bitrate, HLS/DASH, gapless playback, DRM, production CDN, production media storage or streaming SLA |
| Finance | Fees, net organizer revenue, full refund accounting, reconciliation report | Double-entry ledger, payable balances, organizer payout/settlement execution, tax documents and immutable financial ledger |
| Analytics | Sales, order/payment states, inventory, entry count, heartbeat-based audience sessions | Unique viewer analytics, playback quality/performance telemetry, incident monitoring and conversion funnels |
| Interactions | No disconnected placeholder screens | Announcements, moderated chat, questions, polls, notifications and participation history |

## Deliberate operational constraints

- One event row serializes all inventory-related mutations. This is tested for correctness, not advertised as high-throughput ticket-drop infrastructure. There is a 5,000-unit event limit and 12-unit reservation limit. No load or latency benchmark is claimed.
- Seat rows are materialized per event. The venue is a location record, not a complete reusable geometric seating model. A virtual event should use general admission; the demo creates an empty reserved category for its virtual fixture, which has no bookable seat units.
- The expiry worker must run for proactive cleanup. New booking/payment commands also check expiry; stopping the worker cannot permit a stale hold to sell twice. Reporting shows persisted inventory, so stale held counts can remain until cleanup runs.
- Idempotency records and audit entries have no retention/compaction policy yet. Application audit is append-only by convention, not tamper-proof against a database administrator.
- Offline gate preparation only covers tickets present in that snapshot. Later purchases require refreshing the snapshot. Cached snapshots do not automatically expire; show/check their generation time operationally and refresh each shift. Session expiry or revocation requires signing in before sync. Clear offline browser data on shared-device handoff. Local storage is not a secure device vault.
- Globally preventing duplicate **physical** entry while multiple gates are disconnected is impossible with these snapshots. Conflicts are detected at synchronization; the first server-accepted receipt wins. The browser prevents duplicates in its current queue, but only the server is authoritative.
- Attendance is accepted entry count. There are no exit scans, so this is not a live safety occupancy system. The dashboard does not claim unique viewer counts or real-time push updates.
- Media fixtures are prerecorded and browser WebM support varies. JSON segment transitions may have a gap; there is no full media encoder or high-scale CDN. Playback failure explains the browser/authorization issue. A refund cannot claw back bytes already downloaded.
- Login has no distributed brute-force/rate limiting, MFA or account recovery. Server logs must redact query playback tokens for public deployments. Browser credentials are strictly development fixtures. Use a separate clean production database and do not run the seed there.
- PostgreSQL tenant isolation uses application authorization and selected composite foreign keys, not row-level security. A future migration adding write paths must preserve both the tenant and event-lock protocols.
- Collections used in forms (organization and venue pickers) are unpaginated; operational records are paginated. The event list UI displays the first 100 events. A larger catalog requires browse pagination controls.
- No WebSocket channel is included because these flows are request/response and persisted heartbeat based. Live operational updates can be added behind authenticated tenant/event subscriptions later.
- Dependencies require matching packages from the workspace's approved mirror or offline wheelhouse. Browser tests now use installed Chrome without browser downloads. Linux instructions require no sudo or system package installation; actual Linux execution and mirror availability remain unverified. See [the current readiness audit](ALIGNERR_LINUX_READINESS.md), including its host-injected external script failure in the strict browser documentation check.

## Production work before public deployment

Complete threat modeling, tenant/RBAC review, HTTPS/proxy configuration, secure cookies, rate limiting, password/account lifecycle, session cleanup, logging redaction, backups/restore drills, migrations in CI and Linux CI. Measure lock contention and connection-pool behavior under a representative workload. Build an immutable financial ledger and durable outbox before integrating an external payment provider or settlements. These are concrete next steps, not features claimed by this release.

