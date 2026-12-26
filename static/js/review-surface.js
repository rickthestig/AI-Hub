/* One review page from proposed change to release (hub 1.201.0; UI-05 and UX-REVIEW in docs/orchestration-roadmap.md). The decision
   inbox's page (static/js/approvals.js approvalsDecisionOpen, 1.174.0) stays the one place a review is decided, from Home, a task, a project,
   Approvals or a link (#decision/<key>); this file arranges it:
   - Above the full evidence: What changed, Why it matters, What passed, What remains unknown and What this button does.
   - A row of separate outcomes: Proposed, Checked, Accepted, Deployed, Observed healthy; accepting is never shown as live.
   - The yes is named for what it does: Approve change, Approve deployment; it is off while the page says the evidence is out of date (a newer
     revision arrived, or a repair was verified on an older one), with the reason beside it.
   - Your note: kept in this tab while you open evidence, sign in again or the page refreshes, and still there to copy if someone else decided
     first.
   - After a decision: Next decision (the next one waiting for you) and Back to list.
   The full evidence, cost, who decides and history follow, folded where long. Nothing here decides anything by itself; every button is the
   page's own. Every top-level name here starts with rv. Nothing here uses innerHTML. */
const RV_NOTE='aihub.review.note.';
/* 1.204.0 (UX-13): a note is private to one account on one hub and one decision. It is kept in this tab (sessionStorage) under a key that
   names the hub's address, the signed-in account and the decision, with the revision that was latest when you wrote it. When the browser
   will not keep it, the page says so and keeps it for this visit only, and leaving the page asks first. Discard removes it. Nothing here
   sends a note anywhere. Notes from 1.201.0 (no account in the key) are removed unread. */
const rvMem=new Map();
let rvStore=null;
function rvStorageOk(){
  if(rvStore!==null)return rvStore;
  try{sessionStorage.setItem(RV_NOTE+'probe','1');sessionStorage.removeItem(RV_NOTE+'probe');rvStore=true}catch(e){rvStore=false}
  return rvStore;
}
function rvAccount(){
  const w=typeof portalWhoData!=='undefined'?portalWhoData:null;
  if(!w)return '';
  return w.hub_account?'hub-account':String(w.user||w.name||'');
}
function rvNoteKey(key){const acct=rvAccount();if(!acct)return '';const where=(typeof location!=='undefined'&&location.pathname)||'/';return RV_NOTE+encodeURIComponent(where)+'|'+encodeURIComponent(acct)+'|'+key}
function rvNoteGet(key){
  const k=rvNoteKey(key);if(!k)return {text:'',rev:null,kept:'none'};
  try{sessionStorage.removeItem(RV_NOTE+key)}catch(e){}   // a 1.201.0 note had no account: never shown to anyone
  if(rvStorageOk()){try{const v=JSON.parse(sessionStorage.getItem(k)||'null');if(v&&typeof v.text==='string')return {text:v.text,rev:v.rev??null,kept:'tab'}}catch(e){}}
  const m=rvMem.get(k);return m?{...m,kept:'visit'}:{text:'',rev:null,kept:rvStorageOk()?'tab':'visit'};
}
function rvNoteSet(key,text,rev){
  const k=rvNoteKey(key);if(!k)return 'none';
  if(!text){rvMem.delete(k);try{sessionStorage.removeItem(k)}catch(e){}return rvStorageOk()?'tab':'visit'}
  if(rvStorageOk()){try{sessionStorage.setItem(k,JSON.stringify({text,rev,at:Date.now()}));rvMem.delete(k);return 'tab'}catch(e){rvStore=false}}
  rvMem.set(k,{text,rev});return 'visit';
}
function rvUnsaved(){return [...rvMem.values()].some(m=>m.text)}
if(typeof window!=='undefined'&&window.addEventListener)window.addEventListener('beforeunload',e=>{if(rvUnsaved()){e.preventDefault();e.returnValue=''}});
// The facts the page's top shows, from the decision page (pure: exported for the node test).
function rvFacts(p){
  const ev=p.evidence||{},rep=ev.repair||null,k=ev.contracts||null,files=ev.files||[];
  const changed=files.length?`${files.length} file${files.length===1?'':'s'}: `+files.slice(0,4).map(f=>f.path+' ('+f.status+')').join(', ')+(files.length>4?' and more':''):(ev.summary||p.what||'');
  const matters=[...(p.invalidated?[p.invalidated]:[]),...(p.risk||[])];
  const passed=[],unknown=[];
  const st=x=>x?(x.state+(x.revision!=null?' on revision '+x.revision:'')):'';
  if(rep){
    if(rep.failure)(rep.failure.state==='failed'?passed:unknown).push(rep.failure.state==='failed'?'The failure was reproduced ('+st(rep.failure)+')':'The failure was not reproduced');
    if(rep.test)(rep.test.state==='passed'?passed:unknown).push('The fix: '+(st(rep.test)||'not run'));
    if(rep.suite)(rep.suite.state==='passed'?passed:unknown).push('The whole suite: '+st(rep.suite));
    else unknown.push('The whole suite was not run');
  }
  if(k){if(k.breaks?.length)matters.push('Breaks '+k.breaks.map(b=>b.project).join(', '));for(const u of k.unverified||[])unknown.push('Not checked: '+u)}
  const np=ev.packages;if(np){if(np.state==='fine')passed.push('New packages: '+np.words);else if(np.state==='looking'||np.state==='unknown')unknown.push(np.words)}   // 1.272.0: what was found is in the risks
  const c=p.cost||{};if(c.unknown)unknown.push(c.unknown+' cost'+(c.unknown===1?'':'s')+' not reported yet');
  if(!rep&&!k&&!np)unknown.push('No checks are attached to this decision');
  const deploy=p.kind==='deploy'||/deploy/i.test(p.kind||'');
  const does=deploy?'Approve deployment lets this save go live on the project\'s home computers. It does not change the code.'
    :'Approve change accepts it as a saved version. It does not deploy it: going live is a separate step, decided on its own.';
  const yes=deploy?'Approve deployment':'Approve change';
  // 1.207.0 (UX-20): what can be undone afterwards, before you approve.
  const undo=deploy?'To go back later, deploy an earlier revision; changes the running app made to its own data are not undone.'
    :'To go back later, restore the previous revision (that makes a new revision); anything already deployed from it stays until you deploy again.';
  const steps=[['Proposed',true],['Checked',rep?(rep.test?.state==='passed'?true:rep.test?false:null):null],['Accepted',p.state==='approved'?true:p.state==='declined'?false:null],
    ['Deployed',null],['Observed healthy',null]];
  return {changed,matters,passed,unknown,does,yes,undo,steps,stale:!!p.invalidated&&p.state==='open'};
}
function rvList(items,empty){if(!items.length)return el('p',empty,'muted');const u=el('ul',undefined,'bv-list');for(const x of items)u.append(el('li',x));return u}
function rvArrange(){
  const d=typeof approvalsDecisionDialog!=='undefined'?approvalsDecisionDialog:null,p=typeof approvalsDecisionLast!=='undefined'?approvalsDecisionLast:null;
  if(!d||!p||d.dataset.rv===p.key+':'+p.state+':'+(p.history||[]).length)return;
  const body=d.querySelector('.decision-body'),acts=[...d.children].find(c=>c.classList&&c.classList.contains('actions'));if(!body||!acts)return;
  const f=rvFacts(p);
  const over=p.state!=='open'&&p.state!=='deferred';   // 1.307.0: decided: no button to explain, and nothing left to check
  const top=el('section',undefined,'bv-summary rv-top');top.setAttribute('aria-label','Summary');
  const part=(h,...n)=>{const x=el('div',undefined,'bv-part');x.append(el('h3',h),...n);top.append(x)};
  part('What changed',el('p',f.changed||'Not described.'));
  if(!over||f.matters.length)part('Why it matters',rvList(f.matters,'No risk was named.'));
  if(!over)part('What passed',rvList(f.passed,'Nothing was checked yet.'));
  if(!over)part('What remains unknown',rvList(f.unknown,'Nothing left unknown.'));
  if(!over)part('What this button does',el('p',f.does),el('p',f.undo,'muted small-note rv-undo'));
  const seq=el('ol',undefined,'rv-steps');seq.setAttribute('aria-label','Outcomes, each on its own');
  for(const [name,ok] of f.steps){
    const kind=ok===true?'success':ok===false?'warn':'neutral';
    const words=name+(ok===true?': yes':ok===false?': no':': not shown here');
    const li=el('li');li.append(typeof bvChip==='function'?bvChip(words,kind):el('span',words));seq.append(li);
  }
  top.append(seq);
  // Your private note (UX-13): this account, this hub, this decision; kept in the tab, never sent.
  const got=rvNoteGet(p.key),acct=rvAccount();
  const note=el('textarea');note.rows=3;note.maxLength=4000;note.value=got.text;note.placeholder='Only you see this. It is not sent to anyone.';
  const keep=el('p','','muted small-note rv-keep');keep.setAttribute('aria-live','polite');
  const say=kept=>{keep.textContent=kept==='none'?'Checking who is signed in: this note is kept for this visit only.':kept==='visit'?'This browser will not keep notes: copy it before you leave or reload.':'Kept in this tab for your account only.'};
  say(acct?got.kept:'none');
  if(!acct)note.oninput=()=>{say('none')};
  else note.oninput=()=>say(rvNoteSet(p.key,note.value,p.latest_revision??null));
  const discard=el('button','Discard note','ghost sm');discard.type='button';
  discard.onclick=()=>{note.value='';say(rvNoteSet(p.key,'',null));note.focus&&note.focus()};
  const nl=el('label','Private note');nl.append(note);top.append(nl);
  const row=el('div',undefined,'rv-note-row');row.append(keep,discard);top.append(row);
  if(got.text&&got.rev!=null&&p.latest_revision!=null&&got.rev!==p.latest_revision)top.append(el('p',`You wrote this note while revision ${got.rev} was the latest; it is now ${p.latest_revision}.`,'note small-note rv-note-old'));
  if(p.state!=='open'&&note.value)top.append(el('p','Decided ('+p.state+'). Your note is still here to copy.','muted small-note'));
  // The rest is the full evidence.
  const more=el('details',undefined,'rv-more');more.open=true;more.append(el('summary','Full evidence, cost and history'),...[...body.children]);
  const extra=[rvPairs(p),rvChanges(p)].filter(Boolean);   // 1.207.0 (UX-20): checks side by side, then the changes
  body.replaceChildren(top,...extra,more);
  // The yes, named for what it does, and off while the evidence is out of date.
  const yes=[...acts.children].find(b=>b.textContent==='Approve');
  if(yes){
    yes.textContent=f.yes;yes.classList.add('primary');
    if(f.stale){yes.disabled=true;yes.title='The evidence is out of date';const r=el('p','Approve is off: '+p.invalidated+' Open the change again once it is checked on the latest revision.','note rv-stale');d.insertBefore(r,acts)}
  }
  if(p.state!=='open'&&p.state!=='deferred'){
    const close=[...acts.children].find(b=>b.textContent==='Close')||null;
    const next=el('button','Next decision','primary');next.type='button';
    next.onclick=run(async()=>{const box=await api('decision_inbox');const n=(box.incidents||[]).find(e=>e.key!==p.key);if(!n){notice("You're caught up: nothing else waits for you.");return}await approvalsDecisionOpen(n.key)});
    const back=el('button','Back to list','ghost');back.type='button';back.onclick=()=>{if(typeof d.close==='function')d.close();if(typeof approvalsOpen==='function')approvalsOpen()};
    acts.insertBefore(next,close);acts.insertBefore(back,close);
  }
  const ask=(p.items||[]).find(i=>String(i.id).startsWith('change:'));
  if(p.state==='open'&&ask&&!acts.querySelector('.rv-ask')){const b=el('button','Request changes','rv-ask');b.type='button';b.onclick=()=>rvRequest(p,ask.id,d,acts);acts.insertBefore(b,acts.children[1]||null)}
  acts.classList.add('rv-footer');
  d.dataset.rv=p.key+':'+p.state+':'+(p.history||[]).length;
}
{
  const f=window.approvalsDecisionOpen;
  if(typeof f==='function')window.approvalsDecisionOpen=async function(...a){
    const r=await f.apply(this,a);
    try{if(typeof portalWho==='function')await portalWho()}catch(e){}   // the note is keyed by the signed-in account
    try{if(approvalsDecisionDialog)delete approvalsDecisionDialog.dataset.rv;rvArrange()}catch(e){}
    return r;
  };
}

/* ---- hub 1.207.0 (UX-20): review a repair in context ------------------------------------------------------------------------------------
   - Checks before and after: the failing check on the base revision beside the candidate's result for the same check, then the whole
     suite, each with its revision and whether the environment (image) was the same. Missing evidence reads Missing, not Failed; results
     that cannot be compared (different check, different image, a candidate older than the base) say so.
   - Changes: each file with a line count, a Unified or Split view (phones start unified), Next changed file, and binary or generated files
     described instead of shown.
   - Request changes: a message composed for the author, with who receives it, sent apart from your private note and apart from deciding. */
function rvRun(x){if(!x)return {text:'Missing',kind:'neutral',missing:true};return {text:(x.state==='passed'?'Passed':x.state==='failed'?'Failed':x.state)+(x.revision!=null?' on revision '+x.revision:''),kind:x.state==='passed'?'success':x.state==='failed'?'warn':'neutral'}}
function rvPairRows(rep){
  const rows=[];if(!rep)return rows;
  const same=(a,b)=>a&&b&&a.image_digest&&b.image_digest?(a.image_digest===b.image_digest?'Same image':'Different image: results may not compare'):'Image not recorded';
  const base=rep.failure,cand=rep.test;
  let cmp=same(base,cand);
  if(base&&cand&&base.revision!=null&&cand.revision!=null&&cand.revision<base.revision)cmp='The candidate ran on an older revision than the base: not comparable';
  rows.push({check:'The failing check',base:rvRun(base),cand:rvRun(cand),cmp});
  rows.push({check:'The whole suite',base:{text:'Not run on the base',kind:'neutral',missing:true},cand:rvRun(rep.suite),cmp:rep.suite?'Only the candidate ran it':'Missing on both'});
  return rows;
}
function rvPairs(p){
  const rep=p.evidence&&p.evidence.repair;if(!rep||rep.error)return null;
  const box=el('section',undefined,'rv-pairs');box.setAttribute('aria-label','Checks before and after');
  box.append(el('h3','Checks before and after'));
  const t=el('table',undefined,'rv-pair-table'),head=el('tr');
  for(const h of ['Check','Base (before the fix)','Candidate (with the fix)','Can they be compared?'])head.append(el('th',h));
  t.append(head);
  const chip=x=>typeof bvChip==='function'?bvChip(x.text,x.kind):el('span',x.text);
  for(const r of rvPairRows(rep)){const tr=el('tr'),a=el('td'),b=el('td');a.append(chip(r.base));b.append(chip(r.cand));tr.append(el('td',r.check),a,b,el('td',r.cmp));t.append(tr)}
  box.append(t);
  return box;
}
const RV_GENERATED=/(^|\/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|poetry\.lock|Cargo\.lock|go\.sum)$|\.min\.(js|css)$|(^|\/)(dist|build)\//;
function rvDiffStats(diff){let add=0,del=0;for(const l of String(diff||'').split('\n')){if(l.startsWith('+')&&!l.startsWith('+++'))add++;else if(l.startsWith('-')&&!l.startsWith('---'))del++}return {add,del}}
function rvDiffBody(diff,mode){
  const lines=String(diff||'').split('\n').filter(l=>!l.startsWith('+++')&&!l.startsWith('---'));
  if(mode==='unified'){const pre=el('pre',undefined,'diff rv-unified');for(const l of lines){const span=el('span',l+'\n',l.startsWith('+')?'add':l.startsWith('-')?'del':l.startsWith('@@')?'hunk':'');pre.append(span)}return pre}
  const t=el('table',undefined,'rv-split');let left=[],right=[];
  const flush=()=>{const n=Math.max(left.length,right.length);for(let i=0;i<n;i++){const tr=el('tr');tr.append(el('td',left[i]??'',left[i]!=null?'del':''),el('td',right[i]??'',right[i]!=null?'add':''));t.append(tr)}left=[];right=[]};
  for(const l of lines){
    if(l.startsWith('-'))left.push(l.slice(1));else if(l.startsWith('+'))right.push(l.slice(1));
    else{flush();const tr=el('tr');if(l.startsWith('@@')){const td=el('td',l,'hunk');td.colSpan=2;tr.append(td)}else tr.append(el('td',l.slice(1)),el('td',l.slice(1)));t.append(tr)}
  }
  flush();return t;
}
let rvMode=null;
function rvChanges(p){
  const files=(p.evidence&&p.evidence.files)||[];if(!files.length)return null;
  if(!rvMode)rvMode=(typeof innerWidth==='number'&&innerWidth<600)?'unified':'split';
  const box=el('section',undefined,'rv-changes');box.setAttribute('aria-label','Changes');
  const total=files.reduce((a,f)=>{const s=rvDiffStats(f.diff);return {add:a.add+s.add,del:a.del+s.del}},{add:0,del:0});
  box.append(el('h3','Changes'),el('p',`${files.length} file${files.length===1?'':'s'}: ${total.add} line${total.add===1?'':'s'} added, ${total.del} removed.`,'muted small-note'));
  const bar=el('div',undefined,'actions start rv-diff-bar');
  const draw=()=>{list.replaceChildren(...files.map((f,i)=>{
    const d=el('details',undefined,'rv-file');d.open=i===0;d.dataset.index=String(i);
    const s=rvDiffStats(f.diff);
    d.append(el('summary',`${f.path} (${f.status}) · +${s.add} −${s.del}`));
    if(RV_GENERATED.test(f.path||''))d.append(el('p','A generated file (a lock file or build output): its changes come from the files that make it, so it is folded.','muted small-note'));
    else if(!f.diff)d.append(el('p',f.status==='deleted'?'The file is removed.':'A binary file, or no text to compare: it is not shown here.','muted small-note'));
    else d.append(rvDiffBody(f.diff,rvMode));
    if(f.truncated)d.append(el('p','Only the start of this file\'s changes is shown here.','note small-note'));
    if(p.project&&typeof gfOpen==='function'){const g=el('button','See in the graph','ghost sm');g.type='button';g.onclick=()=>gfOpen(p.project,[f.path]);d.append(g)}   // 1.209.0 (UX-22)
    return d}))};
  for(const m of ['unified','split']){const b=el('button',m==='unified'?'Unified':'Split','sm');b.type='button';b.setAttribute('aria-pressed',String(rvMode===m));b.onclick=()=>{rvMode=m;for(const x of bar.querySelectorAll('button[aria-pressed]'))x.setAttribute('aria-pressed',String(x===b));draw()};bar.append(b)}
  const next=el('button','Next changed file','ghost sm');next.type='button';
  next.onclick=()=>{const all=[...list.children];const i=all.findIndex(x=>x.open);if(all[i])all[i].open=false;const n=all[(i+1)%all.length];n.open=true;const sum=n.firstChild;if(sum&&sum.focus)sum.focus()};
  bar.append(next);
  const list=el('div',undefined,'rv-files');draw();
  box.append(bar,list);
  // 1.243.0: a waiting change in the order to read it, with marks and notes on a line (static/js/guided-review.js). The plain list above stays
  // where that cannot answer.
  const ask=(p.items||[]).find(i=>String(i.id).startsWith('change:'));
  if(ask&&typeof gvMount==='function'){
    const host=el('div',undefined,'rv-guided');box.append(host);
    gvMount(host,{item:ask.id},{side:rvMode==='split',changed:()=>approvalsDecisionOpen(p.key)}).then(v=>{if(!v)return;bar.remove();list.remove();const s=box.querySelector('.rv-graph');if(s)s.hidden=false},()=>host.remove());
    if(p.project&&typeof gfOpen==='function'){const g=el('button','See these files in the graph','ghost sm rv-graph');g.type='button';g.hidden=true;g.onclick=()=>gfOpen(p.project,files.map(f=>f.path));box.append(g)}
  }
  return box;
}
function rvOffered(n){return n===1?'One thing you asked for waits under Lessons, to keep as a rule for agents.':`${n} things you asked for wait under Lessons, to keep as rules for agents.`}   // hub 1.263.0
function rvRequest(p,item,d,acts){
  let box=d.querySelector('.rv-request');if(box){box.querySelector('textarea')?.focus?.();return}
  box=el('section',undefined,'rv-request');box.setAttribute('aria-label','Request changes');
  const to=(p.owner&&p.owner.asked_by)||'the author of this change';
  const msg=el('textarea');msg.rows=4;msg.maxLength=4000;msg.placeholder='What should the author change? This message is sent to them.';
  const send=el('button','Send to the author','primary sm');send.type='button';
  const cancel=el('button','Cancel','ghost sm');cancel.type='button';cancel.onclick=()=>box.remove();
  send.onclick=run(async()=>{
    if(!String(msg.value||'').trim()){notice('Write what the author should change first.');return}
    const got=await api('decision_request_changes',{key:p.key,item,message:msg.value});draft?.sent();
    notice('Sent to '+(got.to||to)+'. The change keeps waiting for a decision.'+(got.offered?' '+rvOffered(got.offered):''));box.remove();await approvalsDecisionOpen(p.key);
  });
  const label=el('label','Message to the author');label.append(msg);
  const row=el('div',undefined,'actions start');row.append(send,cancel);
  box.append(el('h3','Request changes'),el('p',`Goes to: ${to}. Your private note is not included. The change keeps waiting: nothing is approved, declined or deployed.`,'muted small-note'),label,row);
  const draft=typeof wdDraft==='function'?wdDraft({key:'changes:'+p.key,fields:{text:msg},into:box}):null;   // 1.305.0
  const body=d.querySelector('.dialog-body');if(body)body.append(box);else d.insertBefore(box,acts);   // 1.307.0: inside the part with the room at its sides
  msg.focus&&msg.focus();
}
