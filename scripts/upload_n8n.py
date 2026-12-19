#!/usr/bin/env python3
"""Safe, idempotent n8n workflow importer. Dry-run is the default."""
import argparse
import glob
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

p = argparse.ArgumentParser()
p.add_argument("--dir", default="n8n/workflow_definitions")
p.add_argument("--env", choices=["test", "prod"], default="test")
p.add_argument("--apply", action="store_true", help="Create missing workflows; never overwrites.")
a = p.parse_args()

HOST = os.environ.get("N8N_HOST", "https://etsousman.app.n8n.cloud").rstrip("/")
KEY = os.environ.get("N8N_API_KEY")
if not KEY:
    sys.exit("Set N8N_API_KEY in the environment. Never paste it in chat or commit it.")
if not HOST.startswith("https://"):
    sys.exit("Refusing non-HTTPS n8n host.")
if a.env == "prod" and a.apply and os.getenv("N8N_ALLOW_PROD_IMPORT") != "YES":
    sys.exit("Production import blocked. Set N8N_ALLOW_PROD_IMPORT=YES after reviewing the dry-run.")

BASE = HOST + "/api/v1/workflows"
HEADERS = {"X-N8N-API-KEY": KEY, "Content-Type": "application/json", "Accept": "application/json"}

def call(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            raw = response.read()
            return response.status, json.loads(raw or b"{}")
    except urllib.error.HTTPError as exc:
        # Never print request headers or API key.
        return exc.code, {"error": exc.read().decode(errors="replace")[:500]}

def existing_names():
    names, cursor = set(), None
    while True:
        query = {"limit": "250"}
        if cursor:
            query["cursor"] = cursor
        status, payload = call("GET", BASE + "?" + urllib.parse.urlencode(query))
        if status != 200:
            sys.exit(f"List failed: HTTP {status}: {payload}")
        names.update(w.get("name") for w in payload.get("data", []) if w.get("name"))
        cursor = payload.get("nextCursor")
        if not cursor:
            return names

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

files = sorted(glob.glob(os.path.join(a.dir, f"*_{a.env}.json")))
if not files:
    sys.exit(f"No workflow files found for env={a.env!r} in {a.dir!r}.")

workflows = []
for path in files:
    try:
        workflows.append((path, validate_workflow(path)))
    except Exception as exc:
        sys.exit(f"Invalid workflow file {path}: {type(exc).__name__}: {exc}")

have = existing_names()
for path, wf in workflows:
    name = wf["name"]
    if name in have:
        print(f"SKIP (already exists; never overwritten): {name}")
        continue
    body = {
        "name": name,
        "nodes": wf["nodes"],
        "connections": wf.get("connections", {}),
        "settings": {**wf.get("settings", {}), "executionOrder": "v1"},
    }
    if not a.apply:
        print(f"DRY-RUN would create inactive workflow: {name} ({len(wf['nodes'])} nodes)")
        continue
    status, payload = call("POST", BASE, body)
    if status in (200, 201):
        print(f"CREATED inactive id={payload.get('id')}: {name}")
        have.add(name)
    else:
        print(f"FAILED HTTP {status}: {name} -> {payload}")
