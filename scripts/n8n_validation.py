"""Pure validation for n8n workflow export files; no network side effects."""
import json

def validate_workflow(path):
    with open(path, encoding="utf-8") as stream:
        wf = json.load(stream)
    if not isinstance(wf, dict) or not isinstance(wf.get("name"), str) or not wf["name"].strip():
        raise ValueError("workflow must have a non-empty name")
    if not isinstance(wf.get("nodes"), list) or not wf["nodes"]:
        raise ValueError("workflow must contain a non-empty nodes array")
    if not isinstance(wf.get("connections", {}), dict):
        raise ValueError("connections must be an object")
    if wf.get("active") is True:
        raise ValueError("source workflow must remain inactive until separately approved")
    def find_placeholders(value):
        found = []
        if isinstance(value, dict):
            for key, child in value.items():
                found.extend(find_placeholders(child))
        elif isinstance(value, list):
            for child in value:
                found.extend(find_placeholders(child))
        elif isinstance(value, str) and "REPLACE_" in value:
            found.append(value[:160])
        return found
    unresolved = find_placeholders(wf)
    if unresolved:
        raise ValueError("unresolved placeholders must be replaced before import: " + ", ".join(sorted(set(unresolved))[:10]))
    for node in wf["nodes"]:
        if not isinstance(node, dict) or not node.get("type") or not node.get("name"):
            raise ValueError("every node must have name and type")
        if node.get("disabled") is False:
            continue
        # Imported workflows are always created inactive below.
    return wf

