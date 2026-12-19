"""ASTRA X208 remote MCP gateway.

Security: tools fail closed unless MCP_BEARER_TOKEN is configured. This is a
bootstrap perimeter token, NOT OAuth 2.1, per-user identity, or tenant RBAC.
Do not expose this service publicly until an OAuth authorization server and
tenant-aware authorization layer are implemented and tested.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx
from mcp.server.fastmcp import Context, FastMCP

mcp = FastMCP(
    "PROMPRJIN ASTRA X208 + ΩNEXUS + INSTINCT",
    instructions=(
        "Enterprise trade intelligence and operations gateway. "
        "Report source status honestly. Never claim an integration is connected "
        "unless its own authenticated health check succeeds."
    ),
    host=os.getenv("MCP_HOST", "0.0.0.0"),
    port=int(os.getenv("MCP_PORT", "8001")),
)

def _authorize(ctx: Context) -> None:
    expected = os.getenv("MCP_BEARER_TOKEN", "")
    if len(expected) < 32:
        raise PermissionError("MCP gateway locked: configure MCP_BEARER_TOKEN (32+ characters).")
    try:
        headers = ctx.request_context.request.headers
        supplied = headers.get("authorization", "")
    except Exception as exc:
        raise PermissionError("Request authentication context unavailable.") from exc
    scheme, _, token = supplied.partition(" ")
    import hmac
    if scheme.lower() != "bearer" or not hmac.compare_digest(token, expected):
        raise PermissionError("Authentication required.")

def _backend() -> str:
    return os.getenv("ASTRA_BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")

async def _get(path: str, ctx: Context) -> dict[str, Any]:
    _authorize(ctx)
    token = os.getenv("ASTRA_BACKEND_TOKEN", "")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=False) as client:
        response = await client.get(_backend() + path, headers=headers)
        response.raise_for_status()
        return response.json()

@mcp.tool()
async def astra_system_health(ctx: Context) -> dict[str, Any]:
    """Read the live ASTRA backend health and production blockers."""
    return await _get("/health", ctx)

@mcp.tool()
async def astra_workspace_state(ctx: Context) -> dict[str, Any]:
    """Read current saved memories, decisions and conversation state from ASTRA."""
    return await _get("/api/state", ctx)

@mcp.tool()
async def astra_integration_boundary(ctx: Context) -> dict[str, Any]:
    """Explain which external systems are actually connected to this backend."""
    health = await _get("/health", ctx)
    return {
        "backend": health.get("application_integrations", {}),
        "security": health.get("security", {}),
        "production_ready": health.get("production_ready", False),
        "note": (
            "ChatGPT-installed connectors are not automatically inherited by this "
            "external MCP server. Each provider requires its own API/OAuth grant "
            "and a verified adapter. No unavailable connector is represented as connected."
        ),
    }


@mcp.tool()
async def astra_connector_inventory(
    ctx: Context,
    status: str | None = None,
    category: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    """Search the 232-row connector registry; registry presence is not live connectivity."""
    _authorize(ctx)
    path = Path(__file__).resolve().parents[1] / "catalog" / "chatgpt_connector_inventory.json"
    inventory = json.loads(path.read_text(encoding="utf-8"))
    rows = inventory.get("records", [])
    if status:
        rows = [row for row in rows if (row.get("status") or "").casefold() == status.casefold()]
    if category:
        rows = [row for row in rows if (row.get("domain") or "").casefold() == category.casefold()]
    limit = max(1, min(int(limit), 100))
    return {
        "source": inventory.get("source"),
        "inventory_record_count": inventory.get("record_count"),
        "matched_count": len(rows),
        "returned_count": min(len(rows), limit),
        "records": rows[:limit],
        "warning": inventory.get("warning"),
    }

if __name__ == "__main__":
    # Streamable HTTP transport for a remote MCP client. A production ChatGPT
    # app still requires OAuth 2.1 and deployment at a stable HTTPS URL.
    mcp.run(transport="streamable-http")
