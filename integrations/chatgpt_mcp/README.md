# ASTRA X208 — ChatGPT MCP app gateway

This is the first integration gateway tranche. It exposes three read-only tools:
- `astra_system_health`
- `astra_workspace_state`
- `astra_integration_boundary`

## Important platform boundary

This gateway does **not** copy, tunnel, or inherit ChatGPT's built-in/installed
connectors. Those connectors run under their own platform-managed permissions.
An external app can access a provider only through that provider's supported API
or OAuth authorization and only after the account owner grants access.

The gateway is an MCP server, not an app already registered in the ChatGPT
integration picker. To make it selectable, it must be deployed at a stable HTTPS
endpoint, implement the platform-compatible OAuth authorization flow, and then
be added/configured through the user's ChatGPT app/developer settings (subject
to account/workspace availability). Repository code cannot force-insert itself
into ChatGPT's UI or publish itself to the public app directory.

## Local setup

Python 3.11+:

```bash
pip install -r requirements-mcp.txt
export MCP_BEARER_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export ASTRA_BACKEND_URL="http://127.0.0.1:8000"
python -m integrations.chatgpt_mcp.server
```

The bootstrap bearer gate is a temporary perimeter control only. It is not
OAuth 2.1, per-user identity, tenant RBAC/ABAC, or a production authorization
system. Do not expose this gateway publicly until OAuth 2.1, tenant binding,
scoped permissions, audit logging, rate limits, and negative security tests
are implemented. The tools are read-only.

## Connection status policy

A provider is marked connected only after an authenticated provider-specific
health check succeeds. A ChatGPT connector being visible in ChatGPT does not
prove that this external backend can use it. Do not paste API keys or OAuth
tokens into chat, source files, workflow exports, or Git commits.
