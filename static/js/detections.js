/* Detection rules (hub 1.126.0, hubstore/detections.py, docs/detections.md): Settings, Security, Detections. Rules read the audit trail and open a
   case when an agent does something risky (many deletes, a key from another computer or a new network, many refused calls, a legal hold touched).
   A case is acknowledged while someone looks, then closed with a note; a closed case can mute the same rule for that key for a while. Owners and
   security admins act on cases and change the rules; auditors read them. Every top-level name starts with detection or DETECTION. */
const DETECTION_STATES=[['active','Open and acknowledged'],['open','Open'],['acknowledged','Acknowledged'],['closed','Closed'],['all','All']];
const DETECTION_STATE_WORDS={open:'Open',acknowledged:'Acknowledged',closed:'Closed'};
let detectionSeq=0,detectionFilter='active';
function detectionButton(text,cls,fn){const b=el('button',text,(cls||'')+' sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
function detectionWhen(t){return t?fmtDateTime(t):''}   // hub 1.217.0: static/js/display.js
function detectionNumber(v,lo,hi,label){const i=el('input');i.type='number';i.min=lo;i.max=hi;i.value=v;i.className='sm';i.setAttribute('aria-label',label);i.style.width='6em';return i}
function detectionSeverity(list,v,label){
  const s=el('select',undefined,'sm');s.setAttribute('aria-label',label);
  for(const x of list){const o=el('option',x);o.value=x;if(x===v)o.selected=true;s.append(o)}
  return s;
}
function detectionWho(c){
  const bits=[];
  if(c.key_label)bits.push(c.key_label);else if(c.key)bits.push(c.key);
  if(c.agent)bits.push(c.agent);if(c.computer)bits.push('on '+c.computer);if(c.person)bits.push('for '+c.person);
  if(c.address)bits.push('from '+c.address);
  return bits.join(' ')||'an unknown caller';
}
function detectionCaseRow(c,w,open){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions');
  const sev=el('strong',`${c.severity==='high'?'High':c.severity==='medium'?'Medium':'Low'}: ${c.name}`);
  info.append(sev,el('small',' '+[DETECTION_STATE_WORDS[c.state]||c.state,detectionWhen(c.last_at),c.project_name||'',c.test?'test':''].filter(Boolean).join(' · ')),el('p',c.summary,'small-note'));
  if(portalMay('detection_case_get',w))acts.append(detectionButton('Open','',async()=>open(c.id)));
  row.append(info,acts);return row;
}
function detectionCaseView(c,w,refresh){
  const box=el('div',undefined,'rows');
  const head=el('p','','small-note');
  head.append(el('strong',`${c.name} (${c.severity})`),el('span',` · ${DETECTION_STATE_WORDS[c.state]||c.state} · first ${detectionWhen(c.first_at)} · last ${detectionWhen(c.last_at)} · ${c.count} matched, ${c.entries} entries`,'muted'));
  box.append(head,el('p',c.summary,'small-note'),el('p','Who: '+detectionWho(c),'small-note'));
  if(c.projects&&c.projects.length)box.append(el('p','Projects: '+c.projects.map(p=>p.name).join(', '),'small-note'));
  if(c.held&&(c.held.project||c.held.person))box.append(el('p','A legal hold covers this case, so it is kept until the hold ends.','small-note'));
  if(c.reopened)box.append(el('p',`It matched again after it was acknowledged ${c.reopened} time${c.reopened===1?'':'s'}.`,'muted small-note'));
  const acts=el('div',undefined,'row-actions');
  if(portalMay('detection_case_set',w)){
    if(c.state==='open')acts.append(detectionButton('Acknowledge','',async()=>{await api('detection_case_set',{id:c.id,state:'acknowledged'});notice('Case acknowledged.');await refresh(c.id)}));
    if(c.state!=='closed'){
      const note=el('textarea');note.rows=2;note.maxLength=1000;note.placeholder='What you found and what was done';note.setAttribute('aria-label','Note for closing');
      const mute=detectionNumber(0,0,90,'Mute days');
      const lab=el('label',' Mute this rule for this key for days (0: no mute) ','small-note');lab.append(mute);
      acts.append(detectionButton('Close with note','primary',async()=>{
        if(!note.value.trim()){notice('Closing a case needs a note.',true);return}
        await api('detection_case_set',{id:c.id,state:'closed',note:note.value,mute_days:Number(mute.value)||0});notice('Case closed.');await refresh(c.id);
      }));
      box.append(note,lab);
    }else acts.append(detectionButton('Open again','',async()=>{await api('detection_case_set',{id:c.id,state:'open',note:'Opened again'});notice('Case opened again.');await refresh(c.id)}));
  }
  if(c.project&&!(c.held&&c.held.project)&&portalMay('legal_hold_place',w)&&!c.test)
    acts.append(detectionButton('Place a legal hold on the project','',async()=>{
      const why=await askText({title:'Place a legal hold on the project',label:'Why is the hold placed?',hint:'A matter, request or ticket.',value:`Detection case ${c.id}`,required:true,yes:'Place the hold'});if(!why)return;
      await api('legal_hold_place',{scope:'project',target:c.project,reason:why});notice('Legal hold placed.');await refresh(c.id);
    }));
  box.append(acts);
  if(c.notes&&c.notes.length){
    const d=el('details');d.append(el('summary',`Notes (${c.notes.length})`));
    for(const n of c.notes.slice().reverse())d.append(el('p',`${detectionWhen(n.at)} · ${n.by} · ${DETECTION_STATE_WORDS[n.state]||n.state}${n.mute_days?` · muted ${n.mute_days} days`:''}${n.note?': '+n.note:''}`,'small-note'));
    box.append(d);
  }
  if(typeof flightRecorderForCase==='function'&&c.key&&!c.test){const f=flightRecorderForCase(c,w);if(f)box.append(f)}   // 1.127.0: the flight recorder's window of this case (static/js/flight-recorder.js)
  if(c.evidence){
    const d=el('details');d.open=true;d.append(el('summary',`Audit entries kept with the case (${c.evidence.length}, the newest ${c.evidence_kept} at most)`));
    for(const e of c.evidence){
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
      const extra=Object.entries(e.detail||{}).map(([k,v])=>`${k} ${typeof v==='object'?JSON.stringify(v):v}`).join(', ');
      info.append(el('strong',`${e.op} ${e.outcome}`),el('small',' '+[detectionWhen(e.at),e.project||'',e.target||'',extra].filter(Boolean).join(' · ')));
      const h=el('p','','muted small-note');h.append(el('span',`#${e.audit_id} chain hash `),el('code',(e.hash||'').slice(0,16)));info.append(h);
      row.append(info);d.append(row);
    }
    box.append(d);
  }
  return box;
}
function detectionRulesForm(v,w){
  const may=portalMay('detection_settings_set',w);
  const d=el('details');d.append(el('summary','Rules and settings'));
  const top=el('div',undefined,'row-actions');
  const on=el('input');on.type='checkbox';on.checked=v.settings.on;on.disabled=!may;
  const alert=el('input');alert.type='checkbox';alert.checked=v.settings.alert;alert.disabled=!may;
  const keep=detectionNumber(v.settings.keep_days,v.limits.keep_days[0],v.limits.keep_days[1],'Days closed cases are kept');keep.disabled=!may;
  const l1=el('label',' Look for risky activity','small-note');l1.prepend(on);
  const l2=el('label',' Alert for a new case (Settings, Alerts: event Detections)','small-note');l2.prepend(alert);
  const l3=el('label',' Keep closed cases for days ','small-note');l3.append(keep);
  top.append(l1,l2,l3);d.append(top);
  if(v.reads_recorded===false)d.append(el('p','The audit trail does not record reads on this hub, so "Many reads" sees nothing (Settings, Security, Audit trail).','muted small-note'));
  const inputs={};
  for(const r of v.rules){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
    const cb=el('input');cb.type='checkbox';cb.checked=r.on;cb.disabled=!may;cb.setAttribute('aria-label',r.name);
    const count=detectionNumber(r.count,v.limits.count[0],v.limits.count[1],r.name+' count');count.disabled=!may;
    const mins=detectionNumber(r.minutes,v.limits.minutes[0],v.limits.minutes[1],r.name+' minutes');mins.disabled=!may;
    const sev=detectionSeverity(v.severities,r.severity,r.name+' severity');sev.disabled=!may;
    const t=el('label','','small-note');t.append(cb,el('strong',' '+r.name));
    const k=el('span',' at least ','small-note');k.append(count,el('span',' within minutes '),mins,el('span',' severity '),sev);
    info.append(t,el('small',' '+r.text),k);row.append(info);d.append(row);
    inputs[r.id]={cb,count,mins,sev};
  }
  d.append(el('h4','Own rules'),el('p','Count calls by operation name, as the audit trail shows them (one per line: name; operations separated by commas; outcome any, ok, refused, failed or problems; count; minutes; severity).','muted small-note'));
  const own=el('textarea');own.rows=Math.max(2,v.custom.length+1);own.disabled=!may;own.setAttribute('aria-label','Own rules');
  own.value=v.custom.map(r=>[r.name,r.ops.join(', '),r.outcome,r.count,r.minutes,r.severity].join('; ')).join('\n');
  d.append(own);
  if(may)d.append(detectionButton('Save rules','primary',async()=>{
    const rules={};for(const [id,x] of Object.entries(inputs))rules[id]={on:x.cb.checked,count:Number(x.count.value),minutes:Number(x.mins.value),severity:x.sev.value};
    const lines=own.value.split('\n').map(s=>s.trim()).filter(Boolean);
    const custom=lines.map((line,i)=>{const [name,ops,outcome,count,minutes,severity]=line.split(';').map(s=>(s||'').trim());
      const old=v.custom.find(r=>r.name===name);
      return Object.assign(old?{id:old.id}:{},{name,ops,outcome:outcome||'any',count:Number(count)||1,minutes:Number(minutes)||60,severity:severity||'medium'})});
    await api('detection_settings_set',{on:on.checked,alert:alert.checked,keep_days:Number(keep.value),rules,custom});
    notice('Detection rules saved.');await detectionLoad();
  }));
  if(v.mutes.length){
    d.append(el('h4','Muted'));
    for(const m of v.mutes){
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions');
      info.append(el('strong',m.name),el('small',` ${m.subject} · until ${detectionWhen(m.until)} · by ${m.by}${m.note?' · '+m.note:''}`));
      if(portalMay('detection_mute_remove',w))acts.append(detectionButton('End mute','',async()=>{await api('detection_mute_remove',{rule:m.rule,subject:m.subject});notice('Mute ended.');await detectionLoad()}));
      row.append(info,acts);d.append(row);
    }
  }
  return d;
}
function detectionBuild(){
  if($('settings-detections')||!$('settings-pane-security'))return null;
  const p=settingsPanel('security','settings-detections','Detections','Rules that watch what agents do on the hub and open a case when one does something risky, such as deleting many files at once or using a key from another computer. Acknowledge a case while you look, then close it with a note. A new case is an alert to your alert destinations (event Detections) and an event webhook.');
  const body=el('div');body.id='detection-body';p.append(body);
  return p;
}
async function detectionLoad(){
  if(!detectionBuild()&&!$('settings-detections'))return;
  const p=$('settings-detections'),body=$('detection-body'),seq=++detectionSeq;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(!portalMay('detection_cases',w)){p.hidden=true;return}
  const [g,v]=await Promise.all([api('detection_cases',{state:detectionFilter}).catch(()=>null),api('detection_settings',{}).catch(()=>null)]);
  if(seq!==detectionSeq)return;
  p.hidden=!g;if(!g)return;
  const shown=el('div');shown.id='detection-shown';
  const open=async id=>{const c=await api('detection_case_get',{id});shown.replaceChildren(detectionCaseView(c,w,async x=>{await detectionLoad();await open(x)}));shown.scrollIntoView({block:'nearest'})};
  const top=el('div',undefined,'row-actions');
  const f=el('select',undefined,'sm');f.setAttribute('aria-label','Which cases');
  for(const [k,t] of DETECTION_STATES){const o=el('option',t);o.value=k;if(k===detectionFilter)o.selected=true;f.append(o)}
  f.onchange=()=>{detectionFilter=f.value;detectionLoad()};
  const sev=g.active_by_severity||{};
  top.append(f,el('span',` Open ${g.counts.open||0}, acknowledged ${g.counts.acknowledged||0} (high ${sev.high||0}, medium ${sev.medium||0}, low ${sev.low||0}); closed ${g.counts.closed||0}`,'small-note'));
  if(!g.on)top.append(el('strong',' Detection rules are off.','small-note'));
  if(portalMay('detection_test',w))top.append(detectionButton('Send a test case','',async()=>{const c=await api('detection_test',{});notice('Test case made; its alert went to your destinations.');await detectionLoad();await open(c.id)}));
  const list=el('div',undefined,'rows');list.id='detection-list';
  const rows=g.cases.map(c=>detectionCaseRow(c,w,open));
  if(!rows.length)rows.push(el('p',detectionFilter==='active'?'No open cases.':'No cases here.','muted small-note'));
  list.replaceChildren(...rows);
  const out=[top,list,shown];
  if(v)out.push(detectionRulesForm(v,w));
  body.replaceChildren(...out);
  if(typeof fold==='function')fold(list,{keep:8,noun:'cases',key:'detection-cases'});
}
