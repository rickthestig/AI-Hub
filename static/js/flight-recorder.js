/* Agent flight recorder (hub 1.127.0, hubstore/flight_recorder.py, docs/flight-recorder.md): Settings, Security, Flight recorder. An encrypted,
   tamper-evident timeline of what each agent did on the hub (calls, saves with their model and computer, board work, reported states and
   results), filtered by agent, computer, project, board task, session or kind, checked as a chain and exported as evidence (JSON or CSV with
   every hash). Owners, security admins and auditors read and export; owners change its settings. A detection case opens its own window of the
   record (flightRecorderForCase, used by static/js/detections.js). Every top-level name starts with flightRecorder or FLIGHT_RECORDER. */
const FLIGHT_RECORDER_KINDS=[['','Everything'],['change','Changes'],['refused','Refused or failed'],['read','Reads'],['board','Board'],['status','Agent states'],['result','Results']];
const FLIGHT_RECORDER_WORDS={change:'Did',read:'Read',refused:'Refused',board:'Board',status:'State',result:'Result'};
let flightRecorderSeq=0,flightRecorderBefore=null;
const flightRecorderFilter={agent:'',computer:'',project:'',kind:'',task:'',session:'',q:''};
function flightRecorderButton(text,cls,fn){const b=el('button',text,(cls||'')+' sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
function flightRecorderWhen(t){return t?fmtDateTime(t):''}   // hub 1.217.0: static/js/display.js
function flightRecorderWords(e){
  const d=e.detail||{};
  if(e.kind==='status')return `${d.state||''}${d.task?': '+d.task:''}${d.folder?' (in '+d.folder+')':''}`;
  if(e.kind==='result')return d.result||'';
  if(e.kind==='board')return `${d.title?d.title+': ':''}${d.text||''}`;
  const skip=new Set(['via']);
  return Object.entries(d).filter(([k])=>!skip.has(k)).map(([k,v])=>`${k} ${typeof v==='object'?JSON.stringify(v):v}`).join(', ');
}
function flightRecorderRow(e,open){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
  info.append(el('strong',`${FLIGHT_RECORDER_WORDS[e.kind]||e.kind} ${e.op}${e.outcome&&e.outcome!=='ok'?' ('+e.outcome+')':''}`));
  const who=[e.agent,e.model,e.computer,e.key_label].filter(Boolean).join(' · ');
  info.append(el('small',' '+[flightRecorderWhen(e.at),who,e.project_name||e.project||'',e.task?'task '+e.task:''].filter(Boolean).join(' · ')));
  info.append(el('p',e.opens?flightRecorderWords(e):'This entry\'s body does not open on this hub (its key changed); its chain hash still holds.',e.opens?'small-note':'muted small-note'));
  const h=el('p','','muted small-note');h.append(el('span',`#${e.id} · ${e.encrypted==='plain'?'not encrypted':'encrypted ('+e.encrypted+')'}${e.held?' · legal hold':''} · chain hash `),el('code',(e.hash||'').slice(0,16)));
  info.append(h);row.append(info);
  if(open){
    const acts=el('div',undefined,'row-actions');
    if(e.agent)acts.append(flightRecorderButton('This agent','',()=>open({agent:e.agent})));
    if(e.task)acts.append(flightRecorderButton('This task','',()=>open({task:e.task})));
    if(e.session)acts.append(flightRecorderButton('This session','',()=>open({session:e.session})));
    row.append(acts);
  }
  return row;
}
function flightRecorderDownload(out){
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([out.text],{type:out.format==='csv'?'text/csv':'application/json'}));a.download=out.name;
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),10000);
  notice(`Exported ${out.count} ${out.count===1?'entry':'entries'} (file SHA-256 ${out.sha256})`+(out.cut?'. There were more: narrow the filters to get the rest.':'.'),out.cut);
}
function flightRecorderArgs(){const a={};for(const [k,v] of Object.entries(flightRecorderFilter))if(v)a[k]=v;return a}
function flightRecorderSettingsForm(s,w){
  const d=el('details');d.append(el('summary','Recorder settings'));
  const on=el('input');on.type='checkbox';on.checked=!!s.on;
  const reads=el('input');reads.type='checkbox';reads.checked=!!s.reads;
  const results=el('input');results.type='checkbox';results.checked=!!s.results;
  const keep=el('input');keep.type='number';keep.min=s.keep_range[0];keep.max=s.keep_range[1];keep.value=s.keep_days;keep.className='sm';keep.style.width='6em';
  const lab=(t,i)=>{const l=el('label','','small-note');l.append(i,el('span',' '+t));return l};
  const k=el('label','Keep entries for days ','small-note');k.append(keep);
  d.append(lab('Record what agents do',on),lab('Also record agents\' reads (only where the audit trail records reads)',reads),lab('Keep the results agents report',results),k,
    el('p','A legal hold keeps its project\'s and its person\'s entries past these days. Pruning stops at the oldest held entry, so the chain stays whole.','muted small-note'));
  const may=portalMay('flight_settings_set',w);
  for(const i of [on,reads,results,keep])i.disabled=!may;
  if(may)d.append(flightRecorderButton('Save settings','primary',async()=>{
    await api('flight_settings_set',{on:on.checked,reads:reads.checked,results:results.checked,keep_days:Number(keep.value)});notice('Flight recorder settings saved.');await flightRecorderLoad();
  }));
  else d.append(el('p','Only an owner changes these.','muted small-note'));
  return d;
}
function flightRecorderBuild(){
  if($('settings-flight')||!$('settings-pane-security'))return null;
  const p=settingsPanel('security','settings-flight','Flight recorder','What each agent did on the hub, while recording is on: its calls, saves (with the model and computer), board work, the states it reported and its results. Filter it by agent, computer, project, board task or session, check the chain, and export it as evidence for a legal hold, a detection case or an audit. A changed entry breaks the chain.');
  const body=el('div');body.id='flight-body';p.append(body);
  return p;
}
function flightRecorderSelect(label,list,key,names){
  const s=el('select',undefined,'sm');s.setAttribute('aria-label',label);
  const all=el('option',label+': all');all.value='';s.append(all);
  for(const v of list){const o=el('option',names&&names[v]||v);o.value=v;if(v===flightRecorderFilter[key])o.selected=true;s.append(o)}
  if(flightRecorderFilter[key]&&!list.includes(flightRecorderFilter[key])){const o=el('option',flightRecorderFilter[key]);o.value=flightRecorderFilter[key];o.selected=true;s.append(o)}
  s.onchange=()=>{flightRecorderFilter[key]=s.value;flightRecorderLoad()};
  return s;
}
async function flightRecorderLoad(more){
  if(!flightRecorderBuild()&&!$('settings-flight'))return;
  const p=$('settings-flight'),body=$('flight-body'),seq=++flightRecorderSeq;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(!portalMay('flight_list',w)){p.hidden=true;return}
  if(more){
    const g=await api('flight_list',{...flightRecorderArgs(),before_id:flightRecorderBefore});
    $('flight-list').append(...g.entries.map(e=>flightRecorderRow(e,flightRecorderOpen)));
    flightRecorderBefore=g.before_id;$('flight-more').hidden=!g.more;return;
  }
  const [s,g]=await Promise.all([api('flight_settings',{}).catch(()=>null),api('flight_list',flightRecorderArgs()).catch(e=>({error:e.message}))]);
  if(seq!==flightRecorderSeq)return;
  p.hidden=!s;if(!s)return;
  const top=el('p','','small-note');
  top.append(el('strong',s.on?'Recording. ':'Recording is off. '),el('span',`${s.count} ${s.count===1?'entry':'entries'}${s.oldest?' from '+flightRecorderWhen(s.oldest):''}, kept ${s.keep_days} days; encrypted with the ${s.encryption}${s.held?`; ${s.held} kept under a legal hold`:''}.`));
  const head=el('p','','muted small-note');
  if(s.head){head.append(el('span',`Newest entry #${s.head.id} · chain hash `),el('code',s.head.hash));head.title='Copy this hash somewhere else: a later check that does not reach it again shows the record was rewritten.'}
  const chain=el('p','','small-note');chain.id='flight-chain';
  const tools=el('div',undefined,'row-actions');
  tools.append(flightRecorderButton('Check the chain','',async()=>{
    const v=await api('flight_verify');
    chain.textContent=v.ok?`The chain holds: ${v.checked} entries checked${v.unopened?`, ${v.unopened} of them no longer open on this hub (its key changed)`:''}.`:`The chain breaks at entry ${v.problem.id}: ${v.problem.why}.`;
    chain.className=v.ok?'small-note':'small-note error';
  }));
  if(portalMay('flight_export',w))for(const fmt of ['json','csv'])tools.append(flightRecorderButton('Export '+fmt.toUpperCase(),'',async()=>flightRecorderDownload(await api('flight_export',{...flightRecorderArgs(),fmt}))));
  const filters=el('div',undefined,'row-actions');
  const kind=el('select',undefined,'sm');kind.setAttribute('aria-label','Kind');
  for(const [k,t] of FLIGHT_RECORDER_KINDS){const o=el('option',t);o.value=k;if(k===flightRecorderFilter.kind)o.selected=true;kind.append(o)}
  kind.onchange=()=>{flightRecorderFilter.kind=kind.value;flightRecorderLoad()};
  const q=el('input');q.type='search';q.className='sm';q.placeholder='Operation, agent, computer, model';q.value=flightRecorderFilter.q;q.setAttribute('aria-label','Search');
  q.onchange=()=>{flightRecorderFilter.q=q.value.trim();flightRecorderLoad()};
  filters.append(flightRecorderSelect('Agent',s.agents,'agent'),flightRecorderSelect('Computer',s.computers,'computer'),flightRecorderSelect('Project',s.projects,'project'),kind,q);
  const set=[flightRecorderFilter.task&&'task '+flightRecorderFilter.task,flightRecorderFilter.session&&'session '+flightRecorderFilter.session].filter(Boolean);
  if(set.length)filters.append(el('span',' Only '+set.join(', ')+' ','small-note'),flightRecorderButton('Show all','',async()=>{flightRecorderFilter.task='';flightRecorderFilter.session='';await flightRecorderLoad()}));
  const list=el('div',undefined,'rows');list.id='flight-list';
  if(g.error)list.append(el('p',g.error,'error small-note'));
  else list.append(...(g.entries.length?g.entries.map(e=>flightRecorderRow(e,flightRecorderOpen)):[el('p','Nothing recorded here yet.','muted small-note')]));
  flightRecorderBefore=g.before_id||null;
  const moreBtn=flightRecorderButton('Show older','',()=>flightRecorderLoad(true));moreBtn.id='flight-more';moreBtn.hidden=!g.more;
  body.replaceChildren(top,head,tools,chain,filters,list,moreBtn,flightRecorderSettingsForm(s,w));
}
async function flightRecorderOpen(f){
  for(const k of Object.keys(flightRecorderFilter))flightRecorderFilter[k]='';
  Object.assign(flightRecorderFilter,f);
  await flightRecorderLoad();
  const p=$('settings-flight');if(p)p.scrollIntoView({block:'nearest'});
}
/* A detection case's window of the record (static/js/detections.js): the case's key, from an hour before its first match to an hour after. */
function flightRecorderForCase(c,w){
  const d=el('details');d.append(el('summary','What the agents behind this key did around it (flight recorder)'));
  if(!portalMay('flight_case',w))return null;
  d.ontoggle=async()=>{
    if(!d.open||d.dataset.loaded)return;d.dataset.loaded='1';
    try{
      const g=await api('flight_case',{id:c.id});
      const acts=el('div',undefined,'row-actions');
      if(portalMay('flight_export',w))acts.append(flightRecorderButton('Export as evidence','',async()=>flightRecorderDownload(await api('flight_export',{case:c.id,fmt:'json'}))));
      d.append(el('p',`${flightRecorderWhen(g.since)} to ${flightRecorderWhen(g.until)}`,'muted small-note'),acts,
        ...(g.entries.length?g.entries.map(e=>flightRecorderRow(e,null)):[el('p','The recorder has nothing for this key in that time.','muted small-note')]));
    }catch(x){d.append(el('p',x.message,'muted small-note'))}
  };
  return d;
}
