# PROMBARJIN Ω Enterprise X v3

Enterprise executive intelligence runtime with a server-authoritative **Governed Offline Reconciliation Protocol (GORP)** and Android delivery through GitHub Actions.

## v3 capabilities
- Android/PWA executive workspace
- Local-first outbox with event IDs and idempotency keys
- Deterministic reconciliation using aggregate version + sequence, not client clock
- Conservative deterministic merge; ambiguous conflicts require human review
- Append-only cryptographic ledger with hash-chain checkpoint verification
- Advisory-only OpenAI conflict intelligence with safe fallback
- Existing OMEGA evidence, quality-gate, governance and executive runtime
- Backend tests + compile/security preflight + automated APK build

## Security boundary
The Android client never receives or embeds `OPENAI_API_KEY`. OpenAI access is server-side only through the backend environment/GitHub deployment secret.

## Local backend
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

## Tests
```bash
pytest -q
python -m compileall -q app
```

## Reconciliation API
`POST /api/v1/sync/reconcile`

`GET /api/v1/sync/ledger/verify`

The server is authoritative. Duplicate idempotency keys are skipped, integrity failures are rejected, deterministic non-overlapping patches may merge, and unresolved version conflicts are held for human review.

## Android artifact
GitHub Actions builds the debug artifact named **PROMBARJIN-OMEGA-ENTERPRISE-X-v3** and validates its Android package identity before upload.

## Production-readiness boundary

This repository is an implementation scaffold, not a certified production deployment.
The health endpoint reports operational checks separately from production readiness.
A shared Bearer-token perimeter gate is available for production API routes, but full user identity, role-based authorization (RBAC/ABAC), tenant isolation, backend connectors to Notion/Airtable/n8n/email, deployment evidence, backup restoration, and a signed Android release remain outstanding.

The reconciliation engine now persists aggregate state, permits only field-level non-overlapping stale patches to merge, and records a server-generated hash chain. Legacy event rows receive a forward integrity baseline on first verification; this does not prove that historic rows were never changed before that baseline.

The source-fetch endpoint accepts HTTPS allowlisted hosts only and revalidates every redirect target. Do not expose write endpoints publicly until authentication and tenant authorization are implemented and tested.


## Public API safety gate

When deploying, set APP_ENV=production and configure API_AUTH_TOKEN with a cryptographically random value of at least 32 characters in the hosting provider's secret manager. The API then rejects unauthenticated requests and disables interactive API documentation. The PWA prompts for the token and keeps it only in session storage.

This is a single shared bearer-token perimeter control, not enterprise identity management. It does not provide per-user roles, tenant isolation, MFA, account lifecycle management, or fine-grained ABAC. Production readiness remains false until those controls are implemented and independently tested.


## Production hosting requirements

The Render blueprint defaults to APP_ENV=production and deliberately leaves DATABASE_URL and API_AUTH_TOKEN as secret-manager values. The API refuses production requests unless a durable PostgreSQL DATABASE_URL and a random API_AUTH_TOKEN of at least 32 characters are configured. Do not rely on SQLite under a free/ephemeral web-service filesystem for production records.
