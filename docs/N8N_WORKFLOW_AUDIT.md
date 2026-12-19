# ASTRA X208 n8n Workflow Static Audit — 19 December 2026

## Intake result
- 13 user-supplied workflow JSON exports were retrieved, parsed as JSON, and staged in `n8n/workflow_definitions/`.
- Three signed URLs returned HTTP 403 and could not be retrieved: `f7587fabe9554742affd11c1dc35b4db.json`, `27111f3250ac4f2fb6f693a078cdd905.json`, and `bc25b091cc764e899a94fc6003b5d2ea.json`.
- All 13 retrieved exports declare `active: false`. They were committed as source files only. None was uploaded to n8n or activated.
- 8 workflow IDs are represented; several have PROD and TEST variants. WF-005 has only a PROD file in the retrieved set; WF-007 has only TEST.
- The 13 files include Notion, Airtable, Microsoft Outlook, webhook, schedule, HTTP request, code, error trigger, and approval-flow nodes.

## Critical compatibility finding
The current FastAPI backend exposes only these application routes:
- `GET /`
- `GET /health`
- `GET /api/state`
- `POST /api/memory`
- `POST /api/decision`
- `GET /api/market/quote`
- `GET /api/source`
- `POST /api/v1/sync/reconcile`
- `GET /api/v1/sync/ledger/verify`
- `POST /api/chat`

The workflow definitions reference backend paths that are not currently implemented, including:
- `/api/v1/integrations/sync/ingest`
- `/api/v1/audit/events`
- `/api/v1/approvals/classify`
- `/api/v1/email/drafts`
- `/api/v1/email/evaluate`
- `/api/v1/email/results`
- `/api/v1/approvals`
- `/api/v1/monitoring/incidents`
- `/api/v1/monitoring/retries`
- `/api/v1/notifications`
- `/api/v1/integrations/reconcile/run`
- `/api/v1/integrations/reconcile/report`
- `/api/v1/due-diligence/cases/{case_id}/evidence`
- `/api/v1/due-diligence/packages`
- `/health/ready`
- `/health/dependencies`
- `/api/v1/monitoring/summary`
- `/api/v1/monitoring/daily-report`

Therefore the workflows are **design drafts, not executable integrations**. They must not be imported or activated against the current backend. The n8n importer now rejects any source workflow with unresolved `REPLACE_` placeholders or `active: true`; this is an intentional fail-closed gate.

## Credential and configuration gaps
- Notion database ID and credential reference placeholders remain in WF-001.
- Airtable base/table IDs and credential reference placeholders remain in WF-001.
- Outlook OAuth credential references remain in WF-002/WF-003.
- ASTRA API header credential placeholders remain throughout.
- Error-workflow IDs are placeholders.
- `ASTRA_API_URL` environment configuration is not evidenced in the n8n account.
- No authenticated n8n API session or successful dry-run against the user's live n8n account was available in this run.

## Required work before TEST import
1. Implement and test the backend routes listed above with durable storage, validation, idempotency, tenant scoping, and audit events.
2. Complete OAuth/API credentials in n8n's credential manager; do not put secrets in exported JSON.
3. Replace all placeholder database IDs and workflow references.
4. Validate each node type/version against the user's n8n Cloud instance.
5. Execute static schema validation and n8n API dry-run; import TEST workflows inactive.
6. Test each workflow with synthetic data and verify audit trails and failure handling.
7. Only after successful tests, enable the exact TEST workflows; PROD workflows remain inactive pending separate release gates.

**Disposition: HOLD — no workflow is import-ready.** No workflow was activated, no message was sent, and no external side effect occurred.
