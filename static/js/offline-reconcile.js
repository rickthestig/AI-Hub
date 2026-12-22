/* Offline edits settled field by field (hub 1.209.0; UX-23 and UX-OFFLINE in docs/orchestration-roadmap.md).
   odConflict(conflict, done) draws one conflict of the Work Log's Offline panel as a table: for each field you changed offline, the value
   saved for offline, your draft and the hub's value now, and what it is: only you changed it (ticked: nothing to settle), the hub already
   has it, or a real conflict (both changed it differently: unticked until you choose). Use mine for ticked fields puts in only those;
   Keep the hub's keeps the hub's for all; Copy my draft copies your values first, so nothing you wrote is lost when you keep the hub's.
   odStatusLine(state) says how many drafts wait on this desktop and when it last reached the hub. Top-level names start with od. */
const OD_KIND_WORDS={yours_only:'Only you changed it',same:'The hub already has it',conflict:'Both changed it'};
function odShow(v){return v==null?'(empty)':String(v)}
function odStatusLine(st){
  if(!st)return '';
  const n=(st.queue||[]).length;
  const last=st.contact?new Date(st.contact*1000).toLocaleString([],{weekday:'short',hour:'numeric',minute:'2-digit'}):'';
  return `${n} draft${n===1?'':'s'} waiting on this desktop.`+(last?` Last reached the hub ${last}.`:' Not reached the hub since it was set up here.');
}
// Which fields start ticked (pure: exported for the node test): only what you alone changed.
function odTicked(fields){return (fields||[]).filter(f=>f.kind==='yours_only').map(f=>f.field)}
function odConflict(c,done){
  const li=el('li',undefined,'od-conflict');li.dataset.id=c.id;
  li.append(el('strong','Task '+c.task));
  const rows=c.fields&&c.fields.length?c.fields:Object.keys(c.mine||{}).map(k=>({field:k,base:null,base_known:false,mine:c.mine[k],hub:(c.theirs||{})[k],kind:'conflict'}));
  const t=el('table',undefined,'rv-pair-table od-table'),hr=el('tr');
  for(const h of ['Use mine','Field','Saved for offline','Your draft','The hub now','What it is'])hr.append(el('th',h));t.append(hr);
  const tick=new Set(odTicked(rows)),boxes={};
  for(const f of rows){
    const tr=el('tr',undefined,'od-'+f.kind),cb=el('input');cb.type='checkbox';cb.checked=tick.has(f.field);cb.disabled=f.kind==='same';cb.setAttribute('aria-label','Use my '+f.field);boxes[f.field]=cb;
    const td=el('td');td.append(cb);
    tr.append(td,el('td',f.field),el('td',f.base_known?odShow(f.base):'not recorded'),el('td',odShow(f.mine)),el('td',odShow(f.hub)),el('td',OD_KIND_WORDS[f.kind]||f.kind));t.append(tr);
  }
  const n=rows.filter(f=>f.kind==='conflict').length;
  li.append(el('p',n?`${n} field${n===1?'':'s'} changed on both sides; the rest is yours alone or already the same.`:'Nothing here clashes: the ticked fields are yours alone.','muted small-note'),t);
  const acts=el('div',undefined,'actions start');
  const use=el('button','Use mine for ticked fields','sm');use.type='button';
  use.onclick=run(async()=>{const fields=Object.keys(boxes).filter(k=>boxes[k].checked&&!boxes[k].disabled);
    if(!fields.length){notice('Tick the fields to take from your draft, or keep the hub\'s.');return}
    await api('offline_resolve',{id:c.id,keep:'mine',fields});notice('Your '+fields.join(', ')+' went in; the rest stays as the hub has it.');done&&done()});
  const theirs=el('button',"Keep the hub's",'ghost sm');theirs.type='button';
  theirs.onclick=run(async()=>{await api('offline_resolve',{id:c.id,keep:'theirs'});notice("The hub's version stays. Your draft is not applied.");done&&done()});
  const copy=el('button','Copy my draft','ghost sm');copy.type='button';
  copy.onclick=run(async()=>{const text=rows.map(f=>f.field+': '+odShow(f.mine)).join('\n');
    try{await navigator.clipboard.writeText(text);notice('Your draft is copied.')}catch(e){await tell({title:'Copy your draft',text:'It could not be copied for you. Select the text below and copy it.',lines:text.split('\n')})}});
  acts.append(use,theirs,copy);li.append(acts);
  return li;
}
