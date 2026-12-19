# PROMPRJIN ASTRA X208 + ΩNEXUS + INSTINCT — Product Delivery Blueprint

Status: DESIGN BASELINE / NOT A RELEASE CERTIFICATE
Version: 1.0.0
Date: 2026-12-19

## Product decision

One governed enterprise system with three client experiences:
1. Desktop application (Windows, macOS, Linux) using a hardened Electron shell around the same hosted web client.
2. ChatGPT App using the remote MCP gateway over stable HTTPS and platform-supported authentication.
3. Dedicated GPT configuration using the same canonical system instructions and approved backend endpoints/actions where the GPT platform supports them.

The PWA/mobile client remains part of the same product. These are clients, not parallel systems.

## Shared architecture

- Core API: authoritative business logic, identity, tenant isolation, policy enforcement, audit and durable state.
- ΩNEXUS: canonical entities, data dictionary, integration adapters, reconciliation and sync contracts.
- INSTINCT: source provenance, evidence grading, conflict detection, verification and red-team controls.
- GCIOS: roles, approvals, segregation of duties, release gates, risk and policy decisions.
- X208 registry: 208 canonical module slots, each retaining original identifier/name/function and lifecycle history.
- Connector registry: distinct provider integrations (the current Airtable snapshot contains 232 connector/application records; it is not proof of 208 connected modules).

## Permission parity rule

All clients call the same backend policy engine. They do not receive identical raw capabilities by virtue of sharing a name:
- Desktop: capabilities exposed by the installed client and authorized API scopes.
- ChatGPT App: only tools exposed by MCP and allowed by ChatGPT account/workspace policy.
- Custom GPT: only configured GPT capabilities/actions and platform-allowed authentication.
Every request is re-authorized server-side. Client-side hiding is never security enforcement.

## Connector lifecycle

DISCOVERED -> CATALOGUED -> AUTH_REQUIRED -> CONFIGURED -> CONNECTIVITY_TESTED -> SCOPE_VERIFIED -> ACCEPTANCE_TESTED -> ENABLED.
Failure states: BLOCKED, EXPIRED, DEGRADED, REVOKED.
Each record must include provider, canonical connector ID, owner, auth mode, scopes, callback/redirect configuration where relevant, health check, data classification, rate limits, write capability, test evidence, last verified time, and rollback method.

Do not scrape or automate user credentials. Use provider OAuth/API flows and user-authorized scopes. Never access financial accounts or store their credentials.

## Mandatory security gates before public release

- OIDC/OAuth 2.1 authorization code + PKCE for user identity; no shared long-lived user token.
- Tenant isolation enforced in database queries and policy layer.
- RBAC + ABAC based on authenticated identity and server-side claims.
- Durable idempotency and append-only audit trail.
- Secret manager; rotation and revocation.
- CSRF protections for browser sessions, strict CORS, rate limits, request size limits.
- MCP origin/auth validation, tool-level authorization, safe error handling.
- SSRF defenses for all URL fetchers, redirect revalidation and DNS/IP checks.
- Database migrations, encrypted backups, tested restore, monitoring and incident runbook.
- Dependency/SBOM scanning, signed desktop packages, release provenance and rollback.
- Negative authorization tests and cross-tenant isolation tests.

## Release gates

G0 Source integrity: canonical X208 inventory and no destructive replacement.
G1 API/security: all mandatory security gates implemented and independently tested.
G2 Clients: desktop, PWA/mobile, ChatGPT App and GPT configuration pass their own acceptance suites.
G3 Connectors: each of the 208 module mappings and each provider connector is individually evidenced; no bulk inference.
G4 Workflow: n8n workflows pass schema, credentials, sandbox, idempotency, retry/DLQ and business acceptance tests before activation.
G5 Operations: production deployment, monitoring, backup/restore, incident response and release rollback verified.

A stage cannot be marked PASS unless its acceptance evidence is linked. "100%" is reserved for a finite, defined acceptance suite, never an unbounded claim that every possible integration works.

## Known current blockers (at blueprint creation)

- PR #5 is open and draft; no production deployment.
- MCP gateway is a prototype and lacks full OIDC/OAuth 2.1, per-user identity and production authorization.
- ChatGPT App is not registered/connected.
- GPT configuration has not been created/published.
- Desktop wrapper/build/release is not yet present.
- 232 Airtable connector rows are a snapshot; 208 canonical modules still need item-by-item reconciliation.
- 13 n8n workflow JSON files are staged but none is import-ready or activated; three source URLs returned 403.
- No verified n8n API credential is available to the build environment.
- No stable public HTTPS endpoint or production secret manager is configured.

## Acceptance evidence format

Each seal records: stage ID, exact commit SHA, CI run URL, test suite and count, pass/fail counts, artifact SHA-256, reviewer, timestamp, unresolved exceptions, and release status. A decorative seal without these fields is not an acceptance certificate.
