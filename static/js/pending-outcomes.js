/* What happened to an action whose answer was lost (hub 1.205.0; UX-15 in docs/orchestration-roadmap.md).
   When the connection drops after you approve, decline, let a deploy go, approve a computer, retry or change a board task, the Hub may or
   may not have done it. Instead of a bare error, the action is kept in a small "Waiting to confirm" list under the page header, in every tab
   of this hub for this account (localStorage, with the other tabs told through the storage event):
   - Check status asks the Hub with a read only (approvals_inbox, deploys_held, device_codes_waiting, board_task_get) and says what it found:
     done, not done (you may do it again yourself), or still unknown. It never repeats the write; nothing is sent again by itself.
   - An action the Hub cannot be asked about stays "Outcome unknown", with where to look before trying again.
   - Creating a project has its own receipt and form (1.203.0, static/js/projects.js) and is not listed here.
   Dismiss removes an entry from every tab. Every top-level name here starts with po. Nothing here uses innerHTML. */
const PO_KEY='aihub.pending.';
const PO_KEEP=24*3600*1000;
// Each watched write: how to name it, and the read that tells what became of it (null: no way to ask).
const PO_OPS={
  approval_approve:{name:a=>'Approve '+(a.id||''),look:'Approvals',check:async a=>{const box=await api('approvals_inbox');return [...(box.waiting||[]),...(box.by_itself||[])].some(w=>w.id===a.id)?'not':'gone'}},
  approval_decline:{name:a=>'Decline '+(a.id||''),look:'Approvals',check:async a=>{const box=await api('approvals_inbox');return [...(box.waiting||[]),...(box.by_itself||[])].some(w=>w.id===a.id)?'not':'gone'}},
  deploy_approve:{name:a=>'Let a held deploy go (revision '+a.revision+')',look:'Connections, Held deploys',check:async a=>(await api('deploys_held')).some(d=>d.id===a.id)?'not':'gone'},
  deploy_reject:{name:a=>'Turn down a held deploy',look:'Connections, Held deploys',check:async a=>(await api('deploys_held')).some(d=>d.id===a.id)?'not':'gone'},
  device_code_approve:{name:a=>'Approve the computer '+(a.name||'showing your code'),look:'Connect devices',check:async a=>{const w=await api('device_codes_waiting');return w.length?'unknown':'gone'}},
  board_task_set:{name:a=>'Change a board task'+(a.status?' to '+a.status:''),look:'the Board',check:async a=>{if(!a.status)return 'unknown';const t=await api('board_task_get',{id:a.id});return (t.status||t.task&&t.task.status)===a.status?'done':'not'}},
  board_add:{name:a=>'Add "'+String(a.title||'').slice(0,60)+'" to the board',look:'the Board',check:null},
  task_create:{name:a=>'Send a task to a computer',look:'the project\'s Tasks',check:null},
  handoff_send:{name:a=>'Hand off to a computer',look:'Handoffs',check:null},
};
const PO_WORDS={
  done:'Done: the Hub shows it happened.',
  gone:'No longer waiting: it was decided (by this or someone else). Open the list to see how.',
  not:'Not done: the Hub still shows it waiting. You can do it again yourself.',
  unknown:'Outcome unknown: the Hub cannot say. Look before trying again.',
  checking:'Checking…',
  waiting:'Your connection dropped before the Hub answered.'
};
function poLost(e){return /fetch|network|timed? ?out|connection|abort|failed to load|502|503|504|gateway/i.test(e&&e.message||String(e))}
function poScope(){
  const w=typeof portalWhoData!=='undefined'?portalWhoData:null;
  const acct=w?(w.hub_account?'hub-account':String(w.user||w.name||'')):'unknown';
  return PO_KEY+encodeURIComponent((typeof location!=='undefined'&&location.pathname)||'/')+'|'+encodeURIComponent(acct);
}
let poMem=null;   // when the browser refuses storage, the list lives for this visit
function poRead(){
  if(poMem)return poMem;
  try{const v=JSON.parse(localStorage.getItem(poScope())||'[]');return Array.isArray(v)?v.filter(x=>x&&x.at>Date.now()-PO_KEEP):[]}catch(e){return []}
}
function poWrite(list){
  try{list.length?localStorage.setItem(poScope(),JSON.stringify(list)):localStorage.removeItem(poScope());poMem=null}catch(e){poMem=list}
  poDraw();
}
// The record of one lost answer (pure: exported for the node test).
function poRecord(op,args){
  const spec=PO_OPS[op];if(!spec)return null;
  const keep={};for(const k of ['id','revision','status','name','title','project_id'])if(args&&args[k]!=null)keep[k]=args[k];
  return {key:op+':'+(args&&(args.id||args.user_code||args.title)||'')+':'+Date.now(),op,args:keep,label:spec.name(args||{}),look:spec.look,at:Date.now(),state:'waiting'};
}
function poAdd(rec){if(!rec)return;const list=poRead().filter(x=>x.key!==rec.key);list.push(rec);poWrite(list.slice(-20))}
async function poCheck(key){
  const list=poRead(),rec=list.find(x=>x.key===key);if(!rec)return;
  const spec=PO_OPS[rec.op];
  if(!spec||!spec.check){rec.state='unknown';return poWrite(list)}
  rec.state='checking';poDraw(list);
  let got;try{got=await spec.check(rec.args)}catch(e){got=poLost(e)?'waiting':'unknown'}
  const now=poRead(),r=now.find(x=>x.key===key);if(!r)return;
  r.state=got;r.checked=Date.now();poWrite(now);
}
function poDismiss(key){poWrite(poRead().filter(x=>x.key!==key))}
function poDraw(list=poRead()){
  if(typeof document==='undefined')return;
  let box=$('pending-outcomes');
  if(!list.length){if(box)box.remove();return}
  if(!box){
    box=el('section',undefined,'pending-outcomes');box.id='pending-outcomes';box.setAttribute('aria-label','Waiting to confirm');box.setAttribute('role','region');
    const anchor=$('main')||document.querySelector('main')||document.body;anchor.prepend(box);
  }
  const head=el('h3','Waiting to confirm');
  const items=list.map(x=>{
    const row=el('div',undefined,'po-row po-'+x.state);row.dataset.key=x.key;
    const words=x.state==='unknown'||(PO_OPS[x.op]&&!PO_OPS[x.op].check)?PO_WORDS.unknown+' Look in '+x.look+'.':PO_WORDS[x.state]||PO_WORDS.waiting;
    const mark=el('span',{done:'✓',gone:'✓',not:'!',unknown:'?',checking:'…',waiting:'…'}[x.state]||'…','po-mark');mark.setAttribute('aria-hidden','true');
    const text=el('span',undefined,'po-text');text.append(el('strong',x.label),el('span',' '+words));
    const acts=el('span',undefined,'po-acts');
    if(PO_OPS[x.op]&&PO_OPS[x.op].check&&x.state!=='checking'){const b=el('button','Check status','sm');b.type='button';b.onclick=()=>poCheck(x.key);acts.append(b)}
    const d=el('button','Dismiss','ghost sm');d.type='button';d.onclick=()=>poDismiss(x.key);acts.append(d);
    row.append(mark,text,acts);return row;
  });
  box.replaceChildren(head,...items);
}
{
  // Watch the writes above: a lost answer is recorded instead of being forgotten; every other error passes through unchanged.
  const f=typeof api==='function'?api:null;
  if(f&&!f.poWrapped){
    const wrapped=async function(op,args,signal){
      try{return await f(op,args,signal)}
      catch(e){if(PO_OPS[op]&&poLost(e)){poAdd(poRecord(op,args));throw Error('The connection dropped before the Hub answered. It is listed under Waiting to confirm: check its status there before doing it again.')}throw e}
    };
    wrapped.poWrapped=true;
    if(typeof window!=='undefined')window.api=wrapped;
  }
  if(typeof window!=='undefined'&&window.addEventListener){
    window.addEventListener('storage',e=>{if(e.key&&e.key.startsWith(PO_KEY))poDraw()});
    window.addEventListener('DOMContentLoaded',()=>poDraw());
    setTimeout(()=>poDraw(),0);
  }
}
