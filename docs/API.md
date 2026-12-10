# REST API notes

All business routes are under `/api/v1`. Swagger UI is local at `/docs`; schemas at `/openapi.json` include bearer security and typed output/error contracts for the transactional flows.

## Authentication

Use your locally assigned development password; do not put its value in command history or a JSON file:

```bash
export STAGEPASS_DEMO_EMAIL='customer@demo.test'
# STAGEPASS_DEMO_PASSWORD must contain the password assigned locally at seed time.
python -c 'import json,os,sys; json.dump({"email":os.environ["STAGEPASS_DEMO_EMAIL"],"password":os.environ["STAGEPASS_DEMO_PASSWORD"]},sys.stdout)' | \
  curl --fail --silent --show-error "${STAGEPASS_BASE_URL:-http://127.0.0.1:8000}/api/v1/auth/login" \
  -H 'Content-Type: application/json' --data-binary @-
```

The response contains `user`, `access_token`, `token_type` and `csrf_token`. Mobile clients keep the bearer token in operating-system secure storage and send `Authorization: Bearer <token>`. Browser login additionally sets the session and CSRF cookies; subsequent mutations send `X-CSRF-Token`. Session duration defaults to eight hours. Logout deletes that session from PostgreSQL.

## Purchase sequence

1. `GET /events?q=Sound&limit=30&offset=0`
2. `GET /events/{event_id}` includes schedule, categories and unit availability.
3. `POST /events/{event_id}/reservations` with `{"unit_ids":["seat UUID"]}` or `{"ticket_type_id":"general category UUID","quantity":2}`. Maximum 12 per command. Seats and general admission are separate selections.
4. `POST /checkout` with `{"reservation_id":"UUID"}` returns the order and its payment intent. There is one order per reservation.
5. `POST /orders/{order_id}/confirm` with `{"outcome":"succeeded"}` or `{"outcome":"failed"}`. Amount comes from the order, never from the client. Success atomically issues tickets.
6. `GET /tickets` and `GET /tickets/{ticket_id}/qr` retrieve personal tickets and an SVG QR image.

Steps 3–5 require `Idempotency-Key`. Scope is actor + command, and the request payload is fingerprinted. Reusing a key with different input yields `409 idempotency_conflict`. Old successful responses remain snapshots of the original result even if state later changes; fetch the resource for its current state. Keys are retained indefinitely in this release.

## Other commands

| Route | Purpose | Principal roles |
| --- | --- | --- |
| POST /organizations | Create organizer | Superadministrator |
| GET/POST /users | List/create organization accounts | Organizer administrator |
| GET/POST /venues | List/create venue | Organizer administrator, event manager |
| GET /manage/events | Tenant event list, including drafts | All staff roles |
| POST /events | Create draft | Organizer administrator, event manager |
| POST /events/{id}/sessions | Add schedule to draft | Organizer administrator, event manager |
| POST /events/{id}/ticket-types | Generate seat rows or admission capacity | Organizer administrator, event manager |
| POST /events/{id}/publish | Validate configuration and open sales | Organizer administrator, event manager |
| POST /events/{id}/cancel | Atomic cancellation and unused full refunds | Organizer administrator |
| POST /reservations/{id}/cancel | Release own unpaid hold | Owner |
| POST /orders/{id}/refund | Full unused-order refund | Organizer administrator, finance |
| POST /events/{id}/check-in | Validate QR and record entry | Organizer administrator, entrance, box office |
| GET /events/{id}/access-manifest | Hashed offline snapshot | Gate roles |
| POST /events/{id}/offline-sync | Revalidate provisional scans | Gate roles |
| POST /events/{id}/stream | Configure stream | Organizer administrator, streaming, event manager |
| PUT /events/{id}/stream/state | Change stream state | Organizer administrator, streaming |
| POST /events/{id}/stream/segments | Catalog local WebM | Organizer administrator, streaming |
| POST /events/{id}/playback | Create ticket-authorized playback | Ticket owner |
| GET /playback/{id}/manifest | Ordered JSON playlist | Playback owner + token |
| GET /playback/{id}/segments/{id} | Private local media with ranges | Playback owner + token |
| POST /playback/{id}/heartbeat | Update persisted viewer activity | Playback owner + token |
| GET /reports | Tenant sales, fees, inventory, attendance, reconciliation | Organizer administrator, finance, event manager |
| GET /manage/orders, /manage/reservations, /manage/scans, /manage/streams | Operational records | Resource-specific staff |
| GET /audit | Tenant audit history | Organizer administrator, finance |

Superadministrators can perform staff operations across tenants. Personal purchase/ticket ownership remains enforced. Transactional cancellation, refund and check-in require Idempotency-Key. Playback tokens are sent with X-Playback-Token, or the native media player's `token` query parameter.

Offline sync accepts `{"scans":[{"scan_id":"device-stable-UUID","qr_token":"QR contents","checkpoint":"East gate","scanned_at":"2026-12-10T15:00:00Z"}]}`. Up to 100 scans per atomic batch. Duplicate scan IDs with changed payloads reject the transaction. Server results are `accepted`, `duplicate`, `cancelled` or `invalid`. Store each stable scan ID until its response is acknowledged. Clients should send chronological records; the browser sends individually to retain partial progress and clear only acknowledged items.

## Errors

```json
{"error":{"code":"seat_unavailable","message":"One or more seats are no longer available","details":null,"request_id":"UUID"}}
```

401 means sign in again; 403 means a permission/CSRF/entitlement boundary; 404 hides missing or other-tenant resources; 409 means a state, idempotency or database constraint conflict; 422 describes invalid inputs. Validation details identify fields but omit submitted passwords and tokens. Request IDs are also returned as X-Request-ID.

