from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from .db import connect, _execute, _postgres

GENESIS_HASH = "0" * 64
MERGE_ACTIONS = {"SET_FIELD", "PATCH_NON_OVERLAPPING"}


def _server_event_digest(previous_hash: str, row: dict) -> str:
    values = [
        previous_hash,
        str(row["event_id"]),
        str(row["aggregate_id"]),
        str(row["device_id"]),
        str(row["actor_id"]),
        str(row["base_version"]),
        str(row["sequence_no"]),
        str(row["client_timestamp"]),
        str(row["action"]),
        str(row["payload_hash"]),
        str(row["schema_version"]),
        str(row["idempotency_key"]),
        str(row["status"]),
        str(row["server_sequence"]),
    ]
    return hashlib.sha256("|".join(values).encode("utf-8")).hexdigest()


def _create_aggregate_table(c):
    c.execute("""
        CREATE TABLE IF NOT EXISTS reconciliation_aggregates (
            aggregate_id TEXT PRIMARY KEY,
            version INTEGER NOT NULL,
            state_json TEXT NOT NULL,
            field_versions_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)


def init_reconciliation_db():
    with connect() as c:
        if _postgres():
            c.execute("""
                CREATE TABLE IF NOT EXISTS reconciliation_events (
                    id BIGSERIAL PRIMARY KEY,
                    event_id TEXT NOT NULL UNIQUE,
                    aggregate_id TEXT NOT NULL,
                    device_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    base_version INTEGER NOT NULL,
                    sequence_no INTEGER NOT NULL,
                    client_timestamp TEXT NOT NULL,
                    action TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    payload_hash TEXT NOT NULL,
                    prev_event_hash TEXT NOT NULL,
                    integrity_hash TEXT NOT NULL,
                    server_event_hash TEXT,
                    schema_version TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL,
                    server_sequence BIGINT NOT NULL,
                    server_received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            c.execute("ALTER TABLE reconciliation_events ADD COLUMN IF NOT EXISTS server_event_hash TEXT")
            c.execute("""
                CREATE TABLE IF NOT EXISTS reconciliation_checkpoints (
                    id BIGINT PRIMARY KEY CHECK(id=1),
                    last_event_hash TEXT NOT NULL,
                    last_server_sequence BIGINT NOT NULL
                )
            """)
            _execute(c, "INSERT INTO reconciliation_checkpoints(id,last_event_hash,last_server_sequence) VALUES (1,?,0) ON CONFLICT (id) DO NOTHING", (GENESIS_HASH,))
        else:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS reconciliation_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    aggregate_id TEXT NOT NULL,
                    device_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    base_version INTEGER NOT NULL,
                    sequence_no INTEGER NOT NULL,
                    client_timestamp TEXT NOT NULL,
                    action TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    payload_hash TEXT NOT NULL,
                    prev_event_hash TEXT NOT NULL,
                    integrity_hash TEXT NOT NULL,
                    server_event_hash TEXT,
                    schema_version TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL,
                    server_sequence INTEGER NOT NULL,
                    server_received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_recon_aggregate
                    ON reconciliation_events(aggregate_id,server_sequence);
                CREATE TABLE IF NOT EXISTS reconciliation_checkpoints (
                    id INTEGER PRIMARY KEY CHECK(id=1),
                    last_event_hash TEXT NOT NULL,
                    last_server_sequence INTEGER NOT NULL
                );
                INSERT OR IGNORE INTO reconciliation_checkpoints
                    (id,last_event_hash,last_server_sequence)
                    VALUES (1,'0000000000000000000000000000000000000000000000000000000000000000',0);
            """)
            columns = {row["name"] for row in c.execute("PRAGMA table_info(reconciliation_events)").fetchall()}
            if "server_event_hash" not in columns:
                c.execute("ALTER TABLE reconciliation_events ADD COLUMN server_event_hash TEXT")

        c.execute("CREATE INDEX IF NOT EXISTS idx_recon_aggregate ON reconciliation_events(aggregate_id,server_sequence)")
        _create_aggregate_table(c)
        c.commit()
        _rebuild_aggregate_state(c)


def _rebuild_aggregate_state(c):
    existing = c.execute("SELECT COUNT(*) AS n FROM reconciliation_aggregates").fetchone()
    if int(existing["n"]) > 0:
        return

    rows = c.execute("""
        SELECT aggregate_id, action, payload, status
        FROM reconciliation_events
        WHERE status IN ('ACCEPTED','MERGED')
        ORDER BY server_sequence
    """).fetchall()

    aggregates = {}
    for row in rows:
        if row["action"] not in MERGE_ACTIONS:
            continue
        try:
            payload = json.loads(row["payload"])
            fields = payload.get("fields")
        except (TypeError, ValueError):
            continue
        if not isinstance(fields, dict):
            continue

        aggregate_id = row["aggregate_id"]
        state = aggregates.setdefault(aggregate_id, {
            "version": 0,
            "state": {},
            "field_versions": {},
        })
        next_version = state["version"] + 1
        for key, value in fields.items():
            state["state"][key] = value
            state["field_versions"][key] = next_version
        state["version"] = next_version

    for aggregate_id, item in aggregates.items():
        _execute(c, """
            INSERT INTO reconciliation_aggregates
                (aggregate_id,version,state_json,field_versions_json,updated_at)
            VALUES (?,?,?,?,?)
            ON CONFLICT (aggregate_id) DO NOTHING
        """, (
            aggregate_id,
            item["version"],
            json.dumps(item["state"], sort_keys=True, ensure_ascii=False),
            json.dumps(item["field_versions"], sort_keys=True),
            datetime.now(timezone.utc).isoformat(),
        ))
    c.commit()


def get_event_by_idempotency(key):
    with connect() as c:
        row = _execute(
            c,
            "SELECT event_id,server_sequence,status FROM reconciliation_events WHERE idempotency_key=?",
            (key,),
        ).fetchone()
        return dict(row) if row else None


def aggregate_version(aggregate_id):
    with connect() as c:
        row = _execute(
            c,
            "SELECT version FROM reconciliation_aggregates WHERE aggregate_id=?",
            (aggregate_id,),
        ).fetchone()
        return int(row["version"]) if row else 0


def deterministic_merge_possible(event):
    if event.action not in MERGE_ACTIONS:
        return False
    fields = event.payload.get("fields")
    if not isinstance(fields, dict) or not fields:
        return False

    with connect() as c:
        row = _execute(
            c,
            "SELECT version,field_versions_json FROM reconciliation_aggregates WHERE aggregate_id=?",
            (event.aggregate_id,),
        ).fetchone()
        if not row:
            return event.base_version == 0
        if event.base_version >= int(row["version"]):
            return False
        field_versions = json.loads(row["field_versions_json"])
        return all(int(field_versions.get(key, 0)) <= event.base_version for key in fields)


def apply_reconciliation_event(event, status):
    if status not in {"ACCEPTED", "MERGED"}:
        raise ValueError("Only accepted or merged events may be committed.")

    with connect() as c:
        if _postgres():
            checkpoint = c.execute(
                "SELECT last_event_hash,last_server_sequence FROM reconciliation_checkpoints WHERE id=1 FOR UPDATE"
            ).fetchone()
        else:
            c.execute("BEGIN IMMEDIATE")
            checkpoint = c.execute(
                "SELECT last_event_hash,last_server_sequence FROM reconciliation_checkpoints WHERE id=1"
            ).fetchone()

        if not checkpoint:
            raise RuntimeError("Reconciliation checkpoint is missing.")

        aggregate = _execute(
            c,
            "SELECT version,state_json,field_versions_json FROM reconciliation_aggregates WHERE aggregate_id=?",
            (event.aggregate_id,),
        ).fetchone()
        current_version = int(aggregate["version"]) if aggregate else 0
        state = json.loads(aggregate["state_json"]) if aggregate else {}
        field_versions = json.loads(aggregate["field_versions_json"]) if aggregate else {}

        fields = event.payload.get("fields")
        if event.action not in MERGE_ACTIONS or not isinstance(fields, dict) or not fields:
            raise ValueError("Unsupported reconciliation action or empty field patch.")

        if status == "ACCEPTED" and event.base_version != current_version:
            raise ValueError("Aggregate version changed before commit.")
        if status == "MERGED":
            if event.base_version >= current_version:
                raise ValueError("Merge requires a stale base version.")
            if not all(int(field_versions.get(key, 0)) <= event.base_version for key in fields):
                raise ValueError("Overlapping field changes cannot be auto-merged.")

        new_version = current_version + 1
        for key, value in fields.items():
            state[key] = value
            field_versions[key] = new_version

        _execute(c, """
            INSERT INTO reconciliation_aggregates
                (aggregate_id,version,state_json,field_versions_json,updated_at)
            VALUES (?,?,?,?,?)
            ON CONFLICT (aggregate_id) DO UPDATE SET
                version=excluded.version,
                state_json=excluded.state_json,
                field_versions_json=excluded.field_versions_json,
                updated_at=excluded.updated_at
        """, (
            event.aggregate_id,
            new_version,
            json.dumps(state, sort_keys=True, ensure_ascii=False),
            json.dumps(field_versions, sort_keys=True),
            datetime.now(timezone.utc).isoformat(),
        ))

        server_sequence = int(checkpoint["last_server_sequence"]) + 1
        previous_hash = str(checkpoint["last_event_hash"])
        event_row = {
            "event_id": event.event_id,
            "aggregate_id": event.aggregate_id,
            "device_id": event.device_id,
            "actor_id": event.actor_id,
            "base_version": event.base_version,
            "sequence_no": event.sequence_no,
            "client_timestamp": event.client_timestamp,
            "action": event.action,
            "payload_hash": event.payload_hash,
            "schema_version": event.schema_version,
            "idempotency_key": event.idempotency_key,
            "status": status,
            "server_sequence": server_sequence,
        }
        server_hash = _server_event_digest(previous_hash, event_row)

        _execute(c, """
            INSERT INTO reconciliation_events(
                event_id,aggregate_id,device_id,actor_id,base_version,sequence_no,
                client_timestamp,action,payload,payload_hash,prev_event_hash,
                integrity_hash,server_event_hash,schema_version,idempotency_key,
                status,server_sequence,server_received_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            event.event_id,
            event.aggregate_id,
            event.device_id,
            event.actor_id,
            event.base_version,
            event.sequence_no,
            event.client_timestamp,
            event.action,
            json.dumps(event.payload, sort_keys=True, ensure_ascii=False),
            event.payload_hash,
            previous_hash,
            event.integrity_hash,
            server_hash,
            event.schema_version,
            event.idempotency_key,
            status,
            server_sequence,
            datetime.now(timezone.utc).isoformat(),
        ))

        _execute(
            c,
            "UPDATE reconciliation_checkpoints SET last_event_hash=?,last_server_sequence=? WHERE id=1",
            (server_hash, server_sequence),
        )
        c.commit()
        return server_sequence


def ledger_verify():
    with connect() as c:
        rows = c.execute("SELECT * FROM reconciliation_events ORDER BY server_sequence").fetchall()
        previous = GENESIS_HASH
        legacy_baselines_created = 0

        for row in rows:
            if row["prev_event_hash"] != previous:
                return {"valid": False, "failed_at": row["server_sequence"], "reason": "previous_hash_mismatch"}

            try:
                payload = json.loads(row["payload"])
                canonical_payload = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                actual_payload_hash = hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()
            except (TypeError, ValueError):
                return {"valid": False, "failed_at": row["server_sequence"], "reason": "payload_unreadable"}

            if actual_payload_hash != row["payload_hash"]:
                return {"valid": False, "failed_at": row["server_sequence"], "reason": "payload_hash_mismatch"}

            expected = _server_event_digest(previous, row)
            stored = row["server_event_hash"]
            if not stored:
                _execute(
                    c,
                    "UPDATE reconciliation_events SET server_event_hash=? WHERE event_id=?",
                    (expected, row["event_id"]),
                )
                legacy_baselines_created += 1
            elif stored != expected:
                return {"valid": False, "failed_at": row["server_sequence"], "reason": "server_event_hash_mismatch"}
            previous = expected

        checkpoint = c.execute(
            "SELECT last_event_hash,last_server_sequence FROM reconciliation_checkpoints WHERE id=1"
        ).fetchone()
        expected_sequence = len(rows)
        if not checkpoint or int(checkpoint["last_server_sequence"]) != expected_sequence or checkpoint["last_event_hash"] != previous:
            return {"valid": False, "failed_at": expected_sequence, "reason": "checkpoint_mismatch"}

        c.commit()
        result = {
            "valid": True,
            "events": len(rows),
            "last_hash": previous,
            "legacy_baselines_created": legacy_baselines_created,
        }
        if legacy_baselines_created:
            result["historical_integrity_note"] = (
                "Server-side hashes were initialized from the existing event chain during this verification. "
                "This establishes a forward integrity baseline; it cannot independently prove that legacy rows "
                "were never altered before the baseline was created."
            )
        return result
