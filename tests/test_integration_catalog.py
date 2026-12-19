import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_connector_inventory_snapshot_is_complete_and_statuses_reconcile():
    path = ROOT / "integrations" / "catalog" / "chatgpt_connector_inventory.json"
    inventory = json.loads(path.read_text(encoding="utf-8"))
    assert inventory["record_count"] == 232
    assert len(inventory["records"]) == 232
    names = [row["name"] for row in inventory["records"] if row.get("name")]
    assert len(names) == 232
    statuses = {}
    for row in inventory["records"]:
        statuses[row.get("status") or "UNSET"] = statuses.get(row.get("status") or "UNSET", 0) + 1
    assert statuses == {
        "Listed — not verified": 204,
        "Not applicable": 14,
        "Connected — limited test": 8,
        "External dashboard only": 2,
        "Connected & tested": 3,
        "No direct connector": 1,
    }


def test_staged_n8n_workflows_are_valid_json_and_inactive():
    paths = sorted((ROOT / "n8n" / "workflow_definitions").glob("*.json"))
    assert len(paths) == 13
    for path in paths:
        workflow = json.loads(path.read_text(encoding="utf-8"))
        assert workflow["name"].startswith("WF-")
        assert isinstance(workflow.get("nodes"), list) and workflow["nodes"]
        assert isinstance(workflow.get("connections"), dict)
        assert workflow.get("active") is False


def test_workflow_validator_rejects_unresolved_placeholders(tmp_path):
    from scripts.n8n_validation import validate_workflow
    workflow = {
        "name": "WF-TEST",
        "active": False,
        "nodes": [{"name": "API", "type": "n8n-nodes-base.httpRequest", "parameters": {"url": "https://example.invalid/REPLACE_ENDPOINT"}}],
        "connections": {},
    }
    path = tmp_path / "workflow.json"
    path.write_text(json.dumps(workflow), encoding="utf-8")
    try:
        validate_workflow(path)
    except ValueError as exc:
        assert "unresolved placeholders" in str(exc)
    else:
        raise AssertionError("placeholder workflow must be rejected")


def test_workflow_validator_rejects_active_source(tmp_path):
    from scripts.n8n_validation import validate_workflow
    workflow = {
        "name": "WF-ACTIVE",
        "active": True,
        "nodes": [{"name": "Start", "type": "n8n-nodes-base.manualTrigger"}],
        "connections": {},
    }
    path = tmp_path / "active.json"
    path.write_text(json.dumps(workflow), encoding="utf-8")
    try:
        validate_workflow(path)
    except ValueError as exc:
        assert "must remain inactive" in str(exc)
    else:
        raise AssertionError("active workflow must be rejected")
