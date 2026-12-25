# ΩNEXUS Operations Bridge v1.0

## Scope
An additive, isolated API for transferring operational events from the Operations Room into PROMBARJIN. Existing X208 modules, identifiers, history, permissions, conversations, decisions, memories and reconciliation records are not migrated or rewritten.

## API
All routes are under `/api/v1/operations` and require `X-Operations-Key`.

- `GET /health` — authenticated health and record counts.
- `POST /events` — append an operational event; status is always `PENDING_APPROVAL`.
- `GET /events?limit=50` — list recorded events and latest approval decision.
- `POST /approvals` — append an approval/rejection record for an existing event.
- `GET /metrics` — event and approval counts.

## Security and execution boundary
Set `PROMBARJIN_OPERATIONS_API_KEY` as a server-side environment secret. Never place it in source control or a public URL. The browser panel holds it only in sessionStorage for the current tab session. No endpoint sends email, changes money, signs contracts, or invokes third-party services. An approval record is evidence of a human decision; it is not an execution command.

## Idempotency and audit
Event and approval idempotency keys are unique. Duplicate submissions return the original record. Event and approval rows are append-only by API design: there are no update or delete routes. Each record includes a SHA-256 content digest. Database-level immutability, actor authentication, key rotation and cryptographic signatures are production-hardening items.

## Deployment
1. Configure `PROMBARJIN_OPERATIONS_API_KEY` in the backend host.
2. Deploy the branch through the normal CI/release process.
3. Open the Operations Bridge panel in the PWA and enter the same key for the current browser session.
4. Verify health, record a test event, inspect it in the list, and test an approval record.
5. Do not merge to production until CI and acceptance tests pass.

## Acceptance tests
- Missing key is rejected.
- Valid key can read health and metrics.
- Event is stored with PENDING_APPROVAL.
- Repeated idempotency key does not create a second event.
- Approval references an existing event.
- Repeated approval idempotency key does not create a second approval.
- No external side effect is executed.
