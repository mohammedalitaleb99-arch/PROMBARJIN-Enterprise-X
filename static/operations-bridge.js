(() => {
  const root = document.querySelector('.shell');
  if (!root) return;
  const panel = document.createElement('section');
  panel.className = 'panel ops-bridge';
  panel.innerHTML = `
    <div class="ops-head"><div><div class="eyebrow">ΩNEXUS / INTEGRATION LAYER</div><h2>Operations Bridge</h2><p class="muted">Append-only operational intake · approval records · no automatic external actions</p></div><span class="ops-pill" id="opsState">NOT CONFIGURED</span></div>
    <div class="ops-key"><label for="opsKey">Server API key (session only)</label><input id="opsKey" type="password" autocomplete="off" placeholder="Enter configured Operations Bridge key"/><button id="opsConnect" type="button">CONNECT</button></div>
    <div class="ops-metrics" id="opsMetrics"><div><b>—</b><span>Events</span></div><div><b>—</b><span>Pending</span></div><div><b>—</b><span>Approvals</span></div></div>
    <form id="opsForm" class="ops-form">
      <label>Event type<select id="opsType"><option value="DECISION">Decision</option><option value="TASK">Task</option><option value="INTELLIGENCE">Intelligence</option><option value="REPORT">Report</option><option value="RISK">Risk</option></select></label>
      <label>Title<input id="opsTitle" required maxlength="240" placeholder="Operational item title"/></label>
      <label>Summary<textarea id="opsSummary" required maxlength="4000" placeholder="Record the outcome, context and next step"></textarea></label>
      <label>Classification<select id="opsClass"><option>FACT</option><option selected>INFERENCE</option><option>ESTIMATE</option><option>OPINION</option><option>SPECULATION</option></select></label>
      <button type="submit">RECORD PENDING APPROVAL</button>
    </form>
    <div class="ops-list-head"><h3>Recent operational records</h3><button id="opsRefresh" type="button">REFRESH</button></div>
    <div id="opsItems" class="ops-items"><p class="muted">Connect to load records.</p></div>
    <p class="muted ops-note">An approval is recorded as an audit fact only. It does not trigger email, financial, contractual or third-party actions.</p>`;
  root.appendChild(panel);

  const $ = (id) => panel.querySelector('#' + id);
  const keyName = 'prombarjin.ops.key.session';
  $('opsKey').value = sessionStorage.getItem(keyName) || '';
  const headers = () => ({'X-Operations-Key': $('opsKey').value.trim(), 'Content-Type':'application/json'});
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  async function api(path, options={}) {
    const response = await fetch('/api/v1/operations' + path, {...options, headers: {...headers(), ...(options.headers||{})}});
    const data = await response.json().catch(()=>({detail:'Invalid server response'}));
    if (!response.ok) throw new Error(data.detail || ('HTTP ' + response.status));
    return data;
  }
  function state(text, good=false) { $('opsState').textContent=text; $('opsState').classList.toggle('good',good); }
  async function refresh() {
    const [health, metrics, events] = await Promise.all([api('/health'),api('/metrics'),api('/events?limit=30')]);
    const all = Object.values(metrics.event_status || {}).reduce((a,b)=>a+b,0);
    const pending = metrics.event_status?.PENDING_APPROVAL || 0;
    const approved = Object.values(metrics.approval_decisions || {}).reduce((a,b)=>a+b,0);
    $('opsMetrics').innerHTML = `<div><b>${all}</b><span>Events</span></div><div><b>${pending}</b><span>Pending</span></div><div><b>${approved}</b><span>Approval records</span></div>`;
    $('opsItems').innerHTML = events.items.length ? events.items.map(e => `<article class="ops-item"><div><b>${esc(e.title)}</b><span class="ops-tag">${esc(e.event_type)} · ${esc(e.classification)}</span></div><p>${esc(e.summary)}</p><small>${esc(e.created_at)} · ${esc(e.status)} · ${esc(e.latest_decision || 'NO DECISION')}</small></article>`).join('') : '<p class="muted">No operational records yet.</p>';
    state('CONNECTED · ' + health.events + ' EVENTS', true);
  }
  $('opsConnect').addEventListener('click', async () => {
    const key = $('opsKey').value.trim();
    if (!key) return state('KEY REQUIRED');
    sessionStorage.setItem(keyName,key);
    try { await refresh(); } catch(e) { state('CONNECTION FAILED'); alert(e.message); }
  });
  $('opsRefresh').addEventListener('click', async () => { try { await refresh(); } catch(e) { state('CONNECTION FAILED'); alert(e.message); } });
  $('opsForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    const title=$('opsTitle').value.trim(), summary=$('opsSummary').value.trim();
    if (!title || !summary) return;
    try {
      const result=await api('/events',{method:'POST',body:JSON.stringify({
        idempotency_key:crypto.randomUUID(), event_type:$('opsType').value, title, summary,
        source:'PROMBARJIN Operations Room', payload:{origin:'operations-room-ui'},
        evidence_refs:[], classification:$('opsClass').value
      })});
      $('opsForm').reset(); state('RECORDED · PENDING APPROVAL',true); await refresh();
      alert('Recorded: ' + result.event_id + '\\nNo external action was executed.');
    } catch(e) { state('RECORD FAILED'); alert(e.message); }
  });
  if ($('opsKey').value) refresh().catch(()=>state('NOT CONNECTED'));
})();