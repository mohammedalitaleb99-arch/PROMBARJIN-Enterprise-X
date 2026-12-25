import os, tempfile
os.environ['PROMBARJIN_DB'] = tempfile.mktemp(suffix='.db')
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health():
    r=client.get('/health'); assert r.status_code==200; assert r.json()['status']=='ok'

def test_chat_offline_mode():
    r=client.post('/api/chat', json={'message':'Analyze an oil and gas investment decision with NPV and risks.'})
    assert r.status_code==200
    data=r.json(); assert data['profile']['primary_domain']=='finance'
    assert 'quality_gate' in data

def test_memory_and_decision():
    assert client.post('/api/memory',json={'key':'mission','value':'Build PROMBARJIN'}).status_code==200
    assert client.post('/api/decision',json={'title':'MVP','rationale':'Start local-first','confidence':90}).status_code==200
    state=client.get('/api/state').json(); assert state['memories']; assert state['decisions']

def test_market_without_key_uses_public_gateway():
    os.environ.pop('TWELVE_DATA_API_KEY', None)
    r=client.get('/api/market/quote?symbol=AAPL')
    assert r.status_code==200
    data = r.json()
    assert data['status']=='ok'
    assert data['provider']=='Yahoo Finance'
    assert data['symbol']=='AAPL'


def test_operations_bridge_requires_key_and_is_idempotent(monkeypatch):
    monkeypatch.setenv('PROMBARJIN_OPERATIONS_API_KEY', 'test-operations-key')
    headers={'X-Operations-Key':'test-operations-key'}
    event={
        'idempotency_key':'ops-event-test-0001',
        'event_type':'DECISION',
        'title':'Bridge acceptance test',
        'summary':'Record an operational decision without executing external actions.',
        'source':'pytest',
        'payload':{'test':True},
        'evidence_refs':[],
        'classification':'FACT'
    }
    first=client.post('/api/v1/operations/events',json=event,headers=headers)
    assert first.status_code==200
    assert first.json()['record_status']=='PENDING_APPROVAL'
    assert first.json()['external_action_executed'] is False
    duplicate=client.post('/api/v1/operations/events',json=event,headers=headers)
    assert duplicate.status_code==200
    assert duplicate.json()['status']=='duplicate_skipped'
    assert duplicate.json()['event_id']==first.json()['event_id']
    approval={
        'idempotency_key':'ops-approval-test-0001',
        'event_id':first.json()['event_id'],
        'decision':'APPROVED',
        'actor':'pytest',
        'rationale':'Test approval record only.'
    }
    approved=client.post('/api/v1/operations/approvals',json=approval,headers=headers)
    assert approved.status_code==200
    assert approved.json()['external_action_executed'] is False
    events=client.get('/api/v1/operations/events',headers=headers).json()['items']
    assert any(x['event_id']==first.json()['event_id'] and x['latest_decision']=='APPROVED' for x in events)


def test_operations_bridge_rejects_missing_key(monkeypatch):
    monkeypatch.setenv('PROMBARJIN_OPERATIONS_API_KEY', 'required-key')
    response=client.get('/api/v1/operations/health')
    assert response.status_code==401
