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


def test_workflow_importer_fails_closed_on_placeholders():
    source = (ROOT / "scripts" / "upload_n8n.py").read_text(encoding="utf-8")
    assert 'if wf.get("active") is True' in source
    assert 'if "REPLACE_" in value' in source
    assert 'unresolved placeholders must be replaced before import' in source
