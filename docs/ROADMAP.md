# Roadmap

## Next correctness and operations increment

1. Run CI on Linux against supported PostgreSQL versions; add migration downgrade/upgrade and repeatable restore drills.
2. Add registration/password recovery, session management, tenant memberships, distributed rate limiting and stronger device lifecycle controls.
3. Measure event lock contention, then introduce deterministic allocation locking without weakening the unique-live-ticket invariant.
4. Add a durable outbox/inbox and immutable journal; model external payment webhooks, reconciliation and refunds before connecting a real processor.
5. Improve offline device registration, signed expiring snapshots, operator shift controls, clock diagnostics and conflict-resolution reporting.

## Event commerce

Reusable geometric venue maps; event categories; versioned pricing; seat selection by section/row; publication review; cancellation after attendance; explicit rescheduling; multi-event carts; accessible companion seating; allocations/quotas; waitlists; ticket transfers and notifications.

## Streaming

Keep the catalog/session interfaces stable while adding ingestion workers, a durable segmentation state machine, interrupted-job checkpoints, encoding adapters where installed, HLS/DASH output, quality metrics, browser capability negotiation and optional object storage/CDN delivery. Each provider remains optional behind an adapter.

## Finance and collaboration

Immutable fee/refund ledger; settlement simulation and payable reconciliation; tax handling; report export; tenant subscriptions; moderated chat/questions/polls; announcements and notifications; authenticated event-scoped WebSocket updates.

## Mobile

Generate Flutter client contracts from the versioned OpenAPI schema. Store bearer credentials securely, preserve idempotency keys across transport retries, persist offline scan IDs until acknowledgment, and treat API availability and scan outcomes as authoritative.

