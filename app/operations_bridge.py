"""Additive ΩNEXUS Operations Bridge.

This module is intentionally isolated from the legacy memory, decision,
conversation and reconciliation stores. It records operational envelopes and
approval decisions; it never executes external side effects.
"""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from .db import connect, DATABASE_URL

router = APIRouter(prefix="/api/v1/operations", tags=["ΩNEXUS Operations Bridge"])


def _pg() -> bool:
    return bool(DATABASE_URL)


def _exec(conn, sql: str, params=()):
    return conn.execute(sql.replace("?", "%s"), params) if _pg() else conn.execute(sql, params)


def init_operations_bridge_db() -> None:
    with connect() as conn:
        if _pg():
            conn.execute("""CREATE TABLE IF NOT EXISTS omega_operations_events (
                event_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
                event_type TEXT NOT NULL, title TEXT NOT NULL, summary TEXT NOT NULL,
                source TEXT NOT NULL, payload TEXT NOT NULL, evidence_refs TEXT NOT NULL,
                classification TEXT NOT NULL, status TEXT NOT NULL,
                created_at TEXT NOT NULL, content_hash TEXT NOT NULL
            )""")
            conn.execute("""CREATE TABLE IF NOT EXISTS omega_operations_approvals (
                approval_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
                event_id TEXT NOT NULL, decision TEXT NOT NULL, actor TEXT NOT NULL,
                rationale TEXT NOT NULL, created_at TEXT NOT NULL, content_hash TEXT NOT NULL
            )""")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_omega_ops_events_created ON omega_operations_events(created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_omega_ops_approvals_event ON omega_operations_approvals(event_id)")
        else:
            conn.executescript("""CREATE TABLE IF NOT EXISTS omega_operations_events (
                event_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
                event_type TEXT NOT NULL, title TEXT NOT NULL, summary TEXT NOT NULL,
                source TEXT NOT NULL, payload TEXT NOT NULL, evidence_refs TEXT NOT NULL,
                classification TEXT NOT NULL, status TEXT NOT NULL,
                created_at TEXT NOT NULL, content_hash TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS omega_operations_approvals (
                approval_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
                event_id TEXT NOT NULL, decision TEXT NOT NULL, actor TEXT NOT NULL,
                rationale TEXT NOT NULL, created_at TEXT NOT NULL, content_hash TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_omega_ops_events_created ON omega_operations_events(created_at);
            CREATE INDEX IF NOT EXISTS idx_omega_ops_approvals_event ON omega_operations_approvals(event_id);""")
        conn.commit()


class OperationEventIn(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=160)
    event_type: str = Field(min_length=2, max_length=64)
    title: str = Field(min_length=2, max_length=240)
    summary: str = Field(min_length=2, max_length=4000)
    source: str = Field(default="operations-room", max_length=160)
    payload: dict[str, Any] = Field(default_factory=dict)
    evidence_refs: list[str] = Field(default_factory=list, max_length=30)
    classification: str = Field(default="INFERENCE", max_length=32)


class ApprovalIn(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=160)
    event_id: str = Field(min_length=1, max_length=128)
    decision: str = Field(pattern="^(APPROVED|REJECTED)$")
    actor: str = Field(min_length=2, max_length=160)
    rationale: str = Field(default="", max_length=2000)


def _authorize(api_key: str | None) -> None:
    expected = os.getenv("PROMBARJIN_OPERATIONS_API_KEY", "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="Operations Bridge is not configured: set PROMBARJIN_OPERATIONS_API_KEY on the server.")
    if not api_key or not hashlib.sha256(api_key.encode()).digest() == hashlib.sha256(expected.encode()).digest():
        raise HTTPException(status_code=401, detail="Invalid Operations Bridge API key.")


def _digest(value: dict[str, Any]) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@router.get("/health")
def operations_health(x_operations_key: str | None = Header(default=None)):
    _authorize(x_operations_key)
    with connect() as conn:
        events = _exec(conn, "SELECT COUNT(*) AS n FROM omega_operations_events").fetchone()
        approvals = _exec(conn, "SELECT COUNT(*) AS n FROM omega_operations_approvals").fetchone()
    return {"status": "ok", "bridge": "omega-operations-bridge", "version": "1.0.0",
            "events": int(events["n"]), "approval_records": int(approvals["n"]),
            "external_actions_enabled": False}


@router.post("/events")
def record_operation_event(item: OperationEventIn, x_operations_key: str | None = Header(default=None)):
    _authorize(x_operations_key)
    with connect() as conn:
        existing = _exec(conn, "SELECT event_id, status, content_hash FROM omega_operations_events WHERE idempotency_key=?", (item.idempotency_key,)).fetchone()
        if existing:
            return {"status": "duplicate_skipped", "event_id": existing["event_id"],
                    "record_status": existing["status"], "content_hash": existing["content_hash"]}
        event_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        data = item.model_dump()
        content_hash = _digest(data)
        _exec(conn, """INSERT INTO omega_operations_events
            (event_id,idempotency_key,event_type,title,summary,source,payload,evidence_refs,classification,status,created_at,content_hash)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (event_id, item.idempotency_key, item.event_type, item.title, item.summary,
             item.source, json.dumps(item.payload, sort_keys=True, ensure_ascii=False),
             json.dumps(item.evidence_refs, ensure_ascii=False), item.classification,
             "PENDING_APPROVAL", created_at, content_hash))
        conn.commit()
    return {"status": "recorded", "event_id": event_id, "record_status": "PENDING_APPROVAL",
            "content_hash": content_hash, "external_action_executed": False}


@router.post("/approvals")
def record_approval(item: ApprovalIn, x_operations_key: str | None = Header(default=None)):
    _authorize(x_operations_key)
    with connect() as conn:
        event = _exec(conn, "SELECT event_id FROM omega_operations_events WHERE event_id=?", (item.event_id,)).fetchone()
        if not event:
            raise HTTPException(status_code=404, detail="Operation event not found.")
        existing = _exec(conn, "SELECT approval_id, decision FROM omega_operations_approvals WHERE idempotency_key=?", (item.idempotency_key,)).fetchone()
        if existing:
            return {"status": "duplicate_skipped", "approval_id": existing["approval_id"], "decision": existing["decision"]}
        approval_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        content_hash = _digest(item.model_dump())
        _exec(conn, """INSERT INTO omega_operations_approvals
            (approval_id,idempotency_key,event_id,decision,actor,rationale,created_at,content_hash)
            VALUES (?,?,?,?,?,?,?,?)""",
            (approval_id, item.idempotency_key, item.event_id, item.decision,
             item.actor, item.rationale, created_at, content_hash))
        conn.commit()
    return {"status": "approval_recorded", "approval_id": approval_id,
            "decision": item.decision, "external_action_executed": False}


@router.get("/events")
def list_operation_events(limit: int = 50, x_operations_key: str | None = Header(default=None)):
    _authorize(x_operations_key)
    limit = max(1, min(limit, 200))
    with connect() as conn:
        rows = _exec(conn, """SELECT e.*, a.decision AS latest_decision, a.actor AS decision_actor,
            a.created_at AS decision_at FROM omega_operations_events e
            LEFT JOIN omega_operations_approvals a ON a.approval_id = (
                SELECT a2.approval_id FROM omega_operations_approvals a2
                WHERE a2.event_id=e.event_id ORDER BY a2.created_at DESC LIMIT 1)
            ORDER BY e.created_at DESC LIMIT ?""", (limit,)).fetchall()
    result = []
    for row in rows:
        value = dict(row)
        value["payload"] = json.loads(value["payload"])
        value["evidence_refs"] = json.loads(value["evidence_refs"])
        result.append(value)
    return {"items": result, "count": len(result)}


@router.get("/metrics")
def operations_metrics(x_operations_key: str | None = Header(default=None)):
    _authorize(x_operations_key)
    with connect() as conn:
        rows = _exec(conn, "SELECT status, COUNT(*) AS n FROM omega_operations_events GROUP BY status").fetchall()
        approvals = _exec(conn, "SELECT decision, COUNT(*) AS n FROM omega_operations_approvals GROUP BY decision").fetchall()
    return {"event_status": {r["status"]: int(r["n"]) for r in rows},
            "approval_decisions": {r["decision"]: int(r["n"]) for r in approvals},
            "external_actions_enabled": False}
