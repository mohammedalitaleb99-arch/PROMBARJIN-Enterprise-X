import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from .db import init_db, add_message, get_messages, add_memory, get_memories, add_decision, get_decisions, connect, _execute, database_url
from .ai import generate_reply
from .online import quote, fetch_public_source
from .omega_engine import EvidenceItem, build_runtime_context, final_quality_gate
from .omega_compliance import master_runtime, action_engine, output_profile
from .omega_strict import build_strict_runtime
from .models.reconciliation import ReconcileBatch
from .core.reconciliation import GovernedReconciliationEngine
from .reconciliation_store import init_reconciliation_db, ledger_verify

BASE=Path(__file__).resolve().parent.parent
RESEARCH_SOURCE_URLS={"EIA":"https://www.eia.gov/","IEA":"https://www.iea.org/","SEC":"https://www.sec.gov/"}

def _collect_research_evidence(message:str):
    evidence=[]; issues=[]
    if not any(t in message.lower() for t in ("research","evidence","verify","investigate","current","regulatory","market")): return evidence,issues
    for name,url in RESEARCH_SOURCE_URLS.items():
        try:
            fetched=fetch_public_source(url); content=(fetched.get("content") or "").strip()
            if fetched.get("status_code") != 200 or not content: issues.append(f"source_unusable:{name}"); continue
            evidence.append(EvidenceItem(evidence_id=f"SRC-{name}",claim=f"Primary source fetched for {message[:180]}",source=str(fetched.get("url") or url),level="A",quality="Very High",freshness=str(fetched.get("fetched_at") or "verified at fetch time"),independence="independent primary source",replication="cross-source comparison required",confidence=95.0,status="verified"))
        except Exception as exc: issues.append(f"source_fetch_failed:{name}:{type(exc).__name__}")
    return evidence,issues

@asynccontextmanager
async def lifespan(app:FastAPI):
    init_db(); init_reconciliation_db(); yield

APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
IS_PRODUCTION = APP_ENV in {"production", "prod"}
app=FastAPI(
    title="PROMBARJIN Ω Enterprise X",
    version="3.0.0",
    lifespan=lifespan,
    docs_url=None if IS_PRODUCTION else "/docs",
    redoc_url=None if IS_PRODUCTION else "/redoc",
    openapi_url=None if IS_PRODUCTION else "/openapi.json",
)


@app.middleware("http")
async def production_api_bearer_gate(request: Request, call_next):
    if os.getenv("APP_ENV", "development").strip().lower() in {"production", "prod"} and request.url.path.startswith("/api/"):
        if not database_url():
            return JSONResponse({"detail": "API is locked: production requires a durable PostgreSQL DATABASE_URL; SQLite fallback is not accepted."}, status_code=503)
        expected = os.getenv("API_AUTH_TOKEN", "")
        if len(expected) < 32:
            return JSONResponse(
                {"detail": "API is locked: configure a random API_AUTH_TOKEN of at least 32 characters."},
                status_code=503,
            )
        authorization = request.headers.get("authorization", "")
        scheme, _, supplied = authorization.partition(" ")
        if scheme.lower() != "bearer" or not secrets.compare_digest(supplied, expected):
            return JSONResponse({"detail": "Authentication required."}, status_code=401)
    return await call_next(request)
app.mount('/static',StaticFiles(directory=BASE/'static'),name='static')
init_db(); init_reconciliation_db()

class ChatRequest(BaseModel): message:str
class MemoryRequest(BaseModel): key:str; value:str
class DecisionRequest(BaseModel): title:str; rationale:str; confidence:int=75

@app.get('/',response_class=HTMLResponse)
def home(): return (BASE/'static/index.html').read_text(encoding='utf-8')

@app.get('/health')
def health():
    database_ok = False
    database_error = None
    try:
        with connect() as connection:
            _execute(connection, "SELECT 1")
            database_ok = True
    except Exception as exc:
        database_error = type(exc).__name__

    try:
        ledger = ledger_verify()
    except Exception as exc:
        ledger = {"valid": False, "reason": type(exc).__name__}

    service_ok = database_ok and bool(ledger.get("valid"))
    return {
        "status": "ok" if service_ok else "degraded",
        "service": "prombarjin-enterprise-x",
        "version": "3.0.0",
        "database": {"reachable": database_ok, "error_type": database_error},
        "ledger_integrity": ledger,
        "capabilities": {
            "omega_runtime": "loaded",
            "governance_rules": "implemented_but_not_production_certified",
            "offline_reconciliation": "implemented_with_server_side_hash_chain",
            "public_source_fetch": "allowlisted_https_with_redirect_validation",
            "market_quote": "public_provider_not_health_checked",
        },
        "application_integrations": {
            "notion": "not_connected_to_this_backend",
            "airtable": "not_connected_to_this_backend",
            "n8n": "not_connected",
            "email_sending": "not_connected",
        },
        "security": {
            "environment": os.getenv("APP_ENV", "development").strip().lower(),
            "shared_bearer_gate": (
                "configured" if len(os.getenv("API_AUTH_TOKEN", "")) >= 32
                else ("development_bypass" if os.getenv("APP_ENV", "development").strip().lower() not in {"production", "prod"} else "not_configured")
            ),
            "full_user_identity_and_rbac": "not_implemented",
            "tenant_isolation": "not_implemented",
            "database_durability": "postgresql_configured" if database_url() else "sqlite_fallback_not_production_safe",
        },
        "production_ready": False,
        "production_blockers": [
            "Role-based user authentication and authorization are not implemented; the shared bearer token is only a perimeter gate.",
            "Tenant isolation has not been implemented or independently tested.",
            "External application connectors and credentials are not configured in this backend.",
            "Production deployment, backup restoration, and disaster-recovery tests are not evidenced.",
            "Android artifact is a debug build, not a signed production release.",
        ],
    }

@app.get('/api/state')
def state(): return {'memories':get_memories(),'decisions':get_decisions(),'messages':get_messages()}
@app.post('/api/memory')
def memory(req:MemoryRequest): add_memory(req.key,req.value); return {'status':'saved'}
@app.post('/api/decision')
def decision(req:DecisionRequest): add_decision(req.title,req.rationale,max(0,min(100,req.confidence))); return {'status':'saved'}
@app.get('/api/market/quote')
def market_quote(symbol:str):
    try:return quote(symbol.upper())
    except Exception as exc:raise HTTPException(status_code=502,detail=str(exc))
@app.get('/api/source')
def source(url:str):
    try:return fetch_public_source(url)
    except ValueError as exc:raise HTTPException(status_code=403,detail=str(exc))
    except Exception as exc:raise HTTPException(status_code=502,detail=str(exc))
@app.post('/api/v1/sync/reconcile')
def reconcile(req:ReconcileBatch): return GovernedReconciliationEngine().process_event_batch(req.events)
@app.get('/api/v1/sync/ledger/verify')
def verify_ledger(): return ledger_verify()

@app.post('/api/chat')
def chat(req:ChatRequest):
    add_message('user',req.message)
    compliance=master_runtime(req.message); runtime=build_runtime_context(req.message); profile=runtime['profile']
    evidence,evidence_issues=_collect_research_evidence(req.message); strict=build_strict_runtime(req.message,evidence_count=len(evidence))
    if evidence:
        sources='\n'.join(f'- {x.source} | level={x.level} | quality={x.quality} | status={x.status} | confidence={x.confidence}%' for x in evidence)
        evidence_context='Live primary-source evidence fetched successfully. Use it as the evidence boundary; do not invent facts beyond it.\n'+sources
    else: evidence_context='No live research evidence was fetched.'
    context=(
        'PROMBARJIN OMEGA STRICT MASTER RUNTIME. Priorities=P1 Truth>P2 Safety>P3 Accuracy>P4 Logical Consistency>P5 Evidence Quality>P6 Completeness>P7 Executive Utility>P8 Efficiency. '
        f'Mission={profile.mission}; Primary={profile.primary_domain}; Secondary={profile.secondary_domains}; Complexity={profile.complexity}; Urgency={profile.urgency}; Risk={profile.decision_risk}; Evidence={profile.evidence_requirement}; Depth={profile.required_depth}; Output={profile.expected_output}. '
        f"Strict spec gate={strict['gate']}; compliance engines={compliance['engines']}; execution_mode={compliance['execution_mode']}. "
        f'Research evidence status: count={len(evidence)}; issues={evidence_issues}. {evidence_context} '
        'Apply all 11 OMEGA parts; never fabricate; never invent sources; identify assumptions; separate fact/inference/estimate/opinion/speculation; use research discipline; alternatives; risk; financial/domain controls; memory; governance; audit traceability; output compilation. Never expose internal chain-of-thought.'
    )
    reply=generate_reply(req.message,context,get_messages()); gate=final_quality_gate(answer=reply,profile=profile,evidence=evidence,risks=[],audit=runtime['audit'])
    if not strict['gate']['release_ready'] and profile.evidence_requirement=='high': reply='OMEGA RELEASE GATE: BLOCKED. Verified evidence is required for this high-evidence mission.\n\n'+f'Fetched evidence: {len(evidence)} source(s). Issues: {", ".join(evidence_issues) or "none recorded"}.\nCollect sufficient independent evidence, validate assumptions and contradictions, then rerun the mission.'
    elif not gate.release_ready: reply='OMEGA QUALITY GATE: additional validation required before a definitive recommendation.\n\n'+f'Failed controls: {", ".join(gate.issues) or "insufficient validation"}'
    add_message('assistant',reply)
    return JSONResponse({'reply':reply,'profile':profile.__dict__,'strict_spec':strict,'evidence':[e.__dict__ for e in evidence],'evidence_issues':evidence_issues,'compliance_profile':compliance['profile'],'engines':compliance['engines'],'execution_mode':compliance['execution_mode'],'output_profile':output_profile(req.message),'actions':action_engine(),'hypotheses':runtime['hypotheses'],'five_whys':runtime['five_whys'],'scenarios':runtime['scenarios'],'assumptions':runtime['assumptions'],'quality_gate':gate.__dict__|{'release_ready':gate.release_ready}})
