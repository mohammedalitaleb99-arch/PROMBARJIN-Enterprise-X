from datetime import datetime, timezone
from uuid import uuid4
import sqlite3

from app.models.reconciliation import EventEnvelope, payload_digest
from app.core.reconciliation import GovernedReconciliationEngine
from app.reconciliation_store import init_reconciliation_db, ledger_verify, aggregate_version


def make_event(event_id=None, aggregate=None, base=0, seq=1, action="SET_FIELD", idem=None, fields=None):
    event_id = event_id or str(uuid4())
    aggregate = aggregate or ("a-" + str(uuid4()))
    idem = idem or str(uuid4())
    payload = {"fields": fields or {"risk": "LOW"}}
    event = EventEnvelope(
        event_id=event_id,
        aggregate_id=aggregate,
        device_id="d1",
        actor_id="u1",
        base_version=base,
        sequence_no=seq,
        client_timestamp=datetime.now(timezone.utc).isoformat(),
        action=action,
        payload=payload,
        payload_hash=payload_digest(payload),
        prev_event_hash="0" * 64,
        schema_version="1.0",
        idempotency_key=idem,
    )
    event.integrity_hash = event.calculate_integrity_hash()
    return event


def test_accept_and_idempotency(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("PROMBARJIN_DB", str(tmp_path / "test.db"))
    init_reconciliation_db()
    engine = GovernedReconciliationEngine()
    event = make_event()
    first = engine.process_event_batch([event])
    assert first["telemetry_summary"]["accepted"] == 1
    assert aggregate_version(event.aggregate_id) == 1

    second = engine.process_event_batch([event])
    assert second["telemetry_summary"]["duplicates"] == 1
    assert ledger_verify()["valid"]


def test_tamper_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    db_path = tmp_path / "test.db"
    monkeypatch.setenv("PROMBARJIN_DB", str(db_path))
    init_reconciliation_db()
    event = make_event()
    result = GovernedReconciliationEngine().process_event_batch([event])
    assert result["telemetry_summary"]["accepted"] == 1

    with sqlite3.connect(db_path) as connection:
        connection.execute(
            "UPDATE reconciliation_events SET payload=? WHERE event_id=?",
            ('{"fields":{"risk":"TAMPERED"}}', event.event_id),
        )
        connection.commit()
    verification = ledger_verify()
    assert verification["valid"] is False
    assert verification["reason"] == "payload_hash_mismatch"


def test_stale_non_overlapping_patch_merges(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("PROMBARJIN_DB", str(tmp_path / "test.db"))
    init_reconciliation_db()
    engine = GovernedReconciliationEngine()
    aggregate = "merge-" + str(uuid4())

    first = make_event(aggregate=aggregate, base=0, fields={"risk": "LOW"})
    second = make_event(aggregate=aggregate, base=0, seq=2, fields={"owner": "reviewer"})

    assert engine.process_event_batch([first])["telemetry_summary"]["accepted"] == 1
    merged = engine.process_event_batch([second])
    assert merged["telemetry_summary"]["merged"] == 1
    assert aggregate_version(aggregate) == 2
    assert ledger_verify()["valid"]


def test_stale_overlapping_patch_requires_human_review(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("PROMBARJIN_DB", str(tmp_path / "test.db"))
    init_reconciliation_db()
    engine = GovernedReconciliationEngine()
    aggregate = "conflict-" + str(uuid4())

    first = make_event(aggregate=aggregate, base=0, fields={"risk": "LOW"})
    conflict = make_event(aggregate=aggregate, base=0, seq=2, fields={"risk": "HIGH"})

    assert engine.process_event_batch([first])["telemetry_summary"]["accepted"] == 1
    result = engine.process_event_batch([conflict])
    assert result["telemetry_summary"]["review_required"] == 1
    assert aggregate_version(aggregate) == 1


def test_unsupported_stale_action_goes_to_review(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("PROMBARJIN_DB", str(tmp_path / "test.db"))
    init_reconciliation_db()
    engine = GovernedReconciliationEngine()
    aggregate = "unsupported-" + str(uuid4())

    first = make_event(aggregate=aggregate)
    assert engine.process_event_batch([first])["telemetry_summary"]["accepted"] == 1
    stale = make_event(aggregate=aggregate, base=0, action="UPDATE_RECORD")
    result = engine.process_event_batch([stale])
    assert result["telemetry_summary"]["review_required"] == 1
