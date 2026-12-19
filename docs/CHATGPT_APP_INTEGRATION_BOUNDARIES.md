# ASTRA X208 ChatGPT App Integration — Acceptance Boundary

## Target
A selectable ChatGPT app named **PROMPRJIN ASTRA X208 + ΩNEXUS + INSTINCT — Integrated Enterprise System** backed by a secure remote MCP service.

## What repository work can deliver
- An MCP server exposing ASTRA-owned tools.
- Provider adapters where official APIs and user-granted OAuth/API credentials exist.
- A capability registry that distinguishes available, configured, authenticated, tested, degraded, and unavailable integrations.
- Tool-level scopes, audit events, tenant context, and fail-closed authorization.

## ChatGPT platform eligibility (checked 19 Dec 2026)

OpenAI's current Help Center states that custom MCP server connections/full MCP support are available on ChatGPT Business and Enterprise/Edu on ChatGPT web. Custom MCP connections are not available on the ChatGPT mobile app. Therefore a Free-plan Android session cannot be assumed to expose this custom app picker; use an eligible web workspace/account and its permissions. The exact account/workspace entitlement must be checked in the UI.

Official instructions: https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt

## What repository work cannot do
- Insert a custom app into ChatGPT's app picker without the platform's app/developer setup.
- Copy platform-managed ChatGPT connectors or reuse their credentials in an external server.
- Bypass provider terms, OAuth consent, API access restrictions, account/workspace policies, or paid tiers.
- Claim an integration is live merely because a similarly named ChatGPT app is installed.

## Required release gates
1. Remote HTTPS deployment and operational health.
2. OAuth 2.1 authorization compatible with the ChatGPT MCP app flow; per-user identity and tenant binding.
3. Least-privilege scopes and revocation.
4. Provider-specific adapter and authenticated health check for every connector.
5. SSRF, CSRF, replay, rate-limit, secret-storage, audit, and tenant-isolation tests.
6. Negative tests proving one user/tenant cannot read or mutate another.
7. ChatGPT app configuration and a real connection test from the target account.
8. Human-readable capability matrix with no unsupported "connected" claims.

## Current status
The first MCP gateway source is a read-only bootstrap. It uses a shared bearer perimeter token and is **not production-safe for public exposure**. OAuth 2.1, per-user identity, tenant RBAC/ABAC, deployment, and ChatGPT app registration remain incomplete.
