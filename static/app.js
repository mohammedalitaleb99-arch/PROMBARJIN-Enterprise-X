const chat=document.getElementById('chat'),input=document.getElementById('input'),send=document.getElementById('send'),profile=document.getElementById('profile'),statusNode=document.getElementById('status');
const host=window.location.hostname;
const localOrigin=(window.location.protocol==='http:'||window.location.protocol==='https:')?window.location.origin:null;
const API_BASES=[localOrigin,'https://prombarjin-enterprise-x.onrender.com'].filter((v,i,a)=>v&&!a.slice(0,i).includes(v));
function setStatus(text){if(statusNode)statusNode.textContent=text;}
async function apiFetch(path,options={}) {
  let lastError=new Error('تعذر الوصول إلى الخادم');
  for(const base of API_BASES){
    const headers=new Headers(options.headers||{});
    let token=sessionStorage.getItem('prombarjin.api_token')||'';
    if(token)headers.set('Authorization','Bearer '+token);
    try{
      let response=await fetch(base+path,{...options,headers,cache:'no-store'});
      if(response.status===401){
        sessionStorage.removeItem('prombarjin.api_token');
        token=window.prompt('أدخل رمز الوصول الذي تم ضبطه في إعدادات استضافة النظام:')||'';
        if(token){
          sessionStorage.setItem('prombarjin.api_token',token);
          headers.set('Authorization','Bearer '+token);
          response=await fetch(base+path,{...options,headers,cache:'no-store'});
        }
      }
      if(response.ok||[400,401,403,404,422,503].includes(response.status))return response;
      throw new Error('HTTP '+response.status);
    }catch(error){lastError=error instanceof Error?error:new Error(String(error));}
  }
  throw lastError;
}
async function checkBackend(){
  try{
    const response=await apiFetch('/health');
    if(!response.ok)throw new Error('HTTP '+response.status);
    const data=await response.json();
    if(data.production_ready===true)setStatus('الخادم متصل');
    else setStatus('الخادم متصل جزئيًا — غير معتمد للإنتاج');
  }catch(error){setStatus('الخادم غير متصل');}
}
checkBackend();
async function apiFetch(url,options={}) {
  const headers = new Headers(options.headers || {});
  let token = sessionStorage.getItem('prombarjin.api_token') || '';
  if (token) headers.set('Authorization', 'Bearer ' + token);
  let response = await fetch(url, {...options, headers});
  if (response.status === 401) {
    sessionStorage.removeItem('prombarjin.api_token');
    token = window.prompt('أدخل رمز وصول النظام المخصص من مسؤول الاستضافة:') || '';
    if (token) {
      sessionStorage.setItem('prombarjin.api_token', token);
      headers.set('Authorization', 'Bearer ' + token);
      response = await fetch(url, {...options, headers});
    }
  }
  return response;
}
const QUEUE_KEY='prombarjin.v3.outbox';
const deviceId=localStorage.getItem('prombarjin.device')||crypto.randomUUID(); localStorage.setItem('prombarjin.device',deviceId);
let localSequence=Number(localStorage.getItem('prombarjin.seq')||0);
function add(role,text){const d=document.createElement('div');d.className='msg '+role;d.textContent=text;chat.appendChild(d);chat.scrollTop=chat.scrollHeight}
function queue(){return JSON.parse(localStorage.getItem(QUEUE_KEY)||'[]')}
function saveQueue(q){localStorage.setItem(QUEUE_KEY,JSON.stringify(q))}
async function sha256(text){const b=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));return [...new Uint8Array(b)].map(x=>x.toString(16).padStart(2,'0')).join('')}
function canonical(o){if(o===null||typeof o!=='object')return JSON.stringify(o);if(Array.isArray(o))return '['+o.map(canonical).join(',')+']';return '{'+Object.keys(o).sort().map(k=>JSON.stringify(k)+':'+canonical(o[k])).join(',')+'}'}
async function makeEvent(message){localSequence++;localStorage.setItem('prombarjin.seq',String(localSequence));const payload={fields:{mission:message}};const payloadHash=await sha256(canonical(payload));const e={event_id:crypto.randomUUID(),aggregate_id:'executive-session',device_id:deviceId,actor_id:'mobile-user',base_version:0,sequence_no:localSequence,client_timestamp:new Date().toISOString(),action:'SET_FIELD',payload,payload_hash:payloadHash,prev_event_hash:'0'.repeat(64),schema_version:'1.0',idempotency_key:crypto.randomUUID()};const canonicalEnvelope=[e.event_id,e.aggregate_id,e.device_id,e.actor_id,e.base_version,e.sequence_no,e.action,e.payload_hash,e.prev_event_hash,e.schema_version,e.idempotency_key].join('|');e.integrity_hash=await sha256(canonicalEnvelope);return e}
async function flush(){if(!navigator.onLine)return;const q=queue();if(!q.length)return;try{const r=await apiFetch('/api/v1/sync/reconcile',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({events:q})});if(!r.ok)throw new Error('sync HTTP '+r.status);const j=await r.json();const done=new Set((j.batch_ack||[]).filter(x=>['ACCEPTED','MERGED','DUPLICATE_SKIPPED'].includes(x.status)).map(x=>x.idempotency_key));saveQueue(q.filter(x=>!done.has(x.idempotency_key)));add('system','نتيجة مزامنة الأحداث: '+JSON.stringify(j.telemetry_summary));}catch(e){console.warn(e)} }
async function exec(){const msg=input.value.trim();if(!msg)return;add('user',msg);input.value='';send.disabled=true;send.textContent='جارٍ التنفيذ';const event=await makeEvent(msg);const q=queue();q.push(event);saveQueue(q);if(!navigator.onLine){add('system','انقطاع اتصال: حُفظت المهمة في تخزين المتصفح المحلي. هذا التخزين غير مشفر.');send.disabled=false;send.textContent='تنفيذ المهمة';return}try{const r=await apiFetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:msg})});const j=await r.json();if(!r.ok)throw new Error(j.detail||'HTTP '+r.status);add('assistant',j.reply);profile.textContent=JSON.stringify({profile:j.profile,quality_gate:j.quality_gate,offline_queue:queue().length},null,2);await flush()}catch(e){add('system','الخادم غير متاح؛ ستظل المهمة في قائمة الانتظار المحلية.');}finally{send.disabled=false;send.textContent='EXECUTE'}}
send.onclick=exec;input.addEventListener('keydown',e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey))exec()});
const quoteBtn=document.getElementById('quote'),symbol=document.getElementById('symbol'),quoteOut=document.getElementById('quoteOut');
async function getQuote(){const s=symbol.value.trim();if(!s)return;quoteBtn.disabled=true;quoteOut.textContent='جارٍ تحميل السعر...';try{const r=await apiFetch('/api/market/quote?symbol='+encodeURIComponent(s),{cache:'no-store'});const j=await r.json();if(!r.ok)throw new Error(j.detail||('HTTP '+r.status));quoteOut.textContent=JSON.stringify(j,null,2)}catch(e){quoteOut.textContent='خطأ في بيانات السوق: '+e.message}finally{quoteBtn.disabled=false}}
if(quoteBtn)quoteBtn.onclick=getQuote;
window.addEventListener('online',flush);setInterval(flush,15000);flush();
if('serviceWorker' in navigator)navigator.serviceWorker.register('/static/sw.js').catch(()=>{});
