/* Memory tidy-up queue (hub 1.37.0, hubstore/memory_tidy.py): on the Memories view, the memories worth a look and why: the same name with other
   text in another scope, text that looks like another memory's, not touched lately, or never found by an agent's search. Keep marks it still true
   (memory_review) so it leaves the queue until it is saved again or the stale period passes; Edit opens the memory; Delete removes it.
   Bodies are written by agents: rendered only as text. memories() in static/js/memories.js calls memoryTidyRefresh() after each load. */
const TIDY_WORDS={same_name:'Same name, other text',similar:'Looks like another',stale:'Not touched lately',never_found:'Never found by a search'};
const TIDY_KIND={same_name:'warn',similar:'warn',stale:'neutral',never_found:'neutral'};
let memoryTidySeq=0;
function memoryTidyFind(i){
  return memoryList.find(m=>m.name===i.name&&(i.hub_wide?m.hub_wide:!m.hub_wide&&m.project_id===i.project_id));
}
function memoryTidyWhy(i,reason,q){
  if(reason==='stale')return `Not saved, found by a search or marked still true since ${date(i.touched)} (more than ${q.stale_days} days)`;
  if(reason==='never_found')return `Saved ${date(i.updated)}; no agent's search has found it since`;
  return (i.related||[]).filter(r=>r.kind===reason).map(r=>r.name+' in '+r.project_name).join(', ');
}
function memoryTidySummary(q){
  if(!q.total)return 'Nothing to check: no memory is stale, unused or doubled up.';
  const parts=[];
  if(q.counts.same_name)parts.push(q.counts.same_name+' share a name with other text');
  if(q.counts.similar)parts.push(q.counts.similar+' look like another memory');
  if(q.counts.stale)parts.push(q.counts.stale+' not touched lately');
  if(q.counts.never_found)parts.push(q.counts.never_found+' never found by a search');
  return `${q.total} to check: ${parts.join(', ')}.`;
}
function memoryTidyRow(i,q){
  const row=el('div',undefined,'tidy-item');
  const top=el('div',undefined,'tidy-top');
  top.append(el('strong',i.name,'tidy-name'),el('span',i.hub_wide?'Hub-wide':i.project_name,'badge'+(i.hub_wide?' info':'')));
  for(const r of i.reasons){const p=pill(TIDY_WORDS[r]||r,TIDY_KIND[r]);p.title=memoryTidyWhy(i,r,q);top.append(p)}
  row.append(top);
  for(const r of i.related||[])row.append(el('small',`${r.why}: ${r.name} (${r.hub_wide?'hub-wide':r.project_name})`,'muted tidy-related'));
  if(i.snippet)row.append(el('p',i.snippet,'tidy-text'));
  const original=memoryTidyFind(i);
  for(const ref of i.related||[]){
    const other=memoryTidyFind(ref);
    if(!original||!other)continue;
    const compare=el('details');
    compare.append(el('summary','Compare with '+ref.name));
    const grid=el('div',undefined,'columns');
    for(const m of [original,other]){
      const side=el('div');
      const edit=el('button','Edit this memory','sm');
      edit.type='button';
      edit.onclick=()=>showMemory(m);
      side.append(el('strong',m.name+' · '+(m.hub_wide?'Hub-wide':m.project_name)),el('pre',m.body,'memory-comparison'),edit);
      grid.append(side);
    }
    compare.append(grid);
    row.append(compare);
  }
  const acts=el('div',undefined,'actions start tidy-actions');
  const keep=el('button','Keep','sm');keep.type='button';keep.title='Still true: leave it and take it off this list';
  keep.onclick=busyHandler(keep,async()=>{await api('memory_review',memoryArgs(i));notice('Kept '+i.name+'.');await memoriesAgain()});
  const edit=el('button','Edit','sm');edit.type='button';edit.title='Open the memory to change its text';
  edit.onclick=run(async()=>{let m=memoryTidyFind(i);if(!m){await memoriesLoad();m=memoryTidyFind(i)}if(!m)throw Error('That memory is no longer there.');showMemory(m)});
  const del=el('button','Delete','sm danger');del.type='button';
  del.onclick=busyHandler(del,async()=>{   // 1.214.0: at once, with Undo (memoryDeleted in static/js/memories.js)
    const got=await api('memory_delete',{...memoryArgs(i),undo:true});memoryDeleted(i,got);await memoriesAgain();
  });
  acts.append(keep,edit,del);
  row.append(acts);
  return row;
}
async function memoryTidyRefresh(){
  const box=$('memory-tidy');if(!box)return;
  const mine=++memoryTidySeq,q=await api('memory_tidy',{limit:60});
  if(mine!==memoryTidySeq)return;   // a newer load came after this one
  box.replaceChildren(el('p',memoryTidySummary(q),'muted small-note tidy-summary'));
  memoryCheckLine().catch(()=>{});   // 1.80.0: the weekly check, under its own line
  const open=$('memory-tidy-open');   // 1.74.0: the button under At a glance that opens this list
  if(open){open.textContent=q.total?`Memories to check (${q.total})`:'Memories to check'}
  if(!q.items.length)return;
  const list=el('div',undefined,'tidy-list');list.id='memory-tidy-list';
  list.append(...q.items.map(i=>memoryTidyRow(i,q)));
  box.append(list);
  fold(list,{keep:4,noun:'memories to check'});
  if(q.total>q.items.length)box.append(el('p',`Showing the first ${q.items.length}. Keep or delete some to see the rest.`,'muted small-note'));
}
/* Weekly memory check (hub 1.80.0, hubstore/memory_check.py): its panel on Settings, Skills and memories (built beside the stale setting, from
   staleSetting in static/js/memories.js), its past checks in a pop-up, and a line on Memories to check. Once a week the hub runs the queue above
   and sends the owner a short summary on the alert destinations that tick Weekly memory check; it never keeps, changes or deletes a memory.
   On a hub for more than one person the owner may also give people their own check, of the memories they may change (their own page). */
const MEMORY_CHECK_DAYS=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];
let memoryCheckSeq=0;
function memoryCheckMay(op){return typeof portalMay!=='function'||portalMay(op)}
function memoryCheckFound(r){return r.total?`${r.total} to check${r.names&&r.names.length?' ('+r.names.join(', ')+(r.total>r.names.length?', …':'')+')':''}`:'nothing to check'}
function memoryCheckStatus(c){
  const parts=[c.on?`On: ${c.when}. Next ${c.next?date(c.next):'not set'}.`:'Off.'];
  if(c.latest)parts.push(`Last ${date(c.latest.at)}: ${memoryCheckFound(c.latest)}${c.latest.sent?', sent':', not sent'}.`);
  if(c.multi&&c.on&&c.people==='on')parts.push(`${c.people_getting||0} ${c.people_getting===1?'person gets':'people get'} their own.`);
  return parts.join(' ');
}
function memoryCheckPanel(){
  const slot=typeof settingsSlot==='function'&&settingsSlot('memory-stale-panel');
  if(!slot||!memoryCheckMay('memory_check_settings'))return;
  let p=$('memory-check-panel');
  if(p&&typeof currentView!=='undefined'&&currentView!=='settings')return;   // built: it reloads when Settings, Skills and memories opens
  if(!p){
    p=el('article',undefined,'panel');p.id='memory-check-panel';
    p.append(el('h3','Weekly memory check'),
      el('p','Once a week the hub looks for memories that may be stale, unused or doubled up, and sends you a short summary on the alerts that tick Weekly memory check. It never deletes anything: you keep, edit or delete them on Memories, Memories to check.','muted small-note'));
    const body=el('div');body.id='memory-check-body';p.append(body);
    slot.append(p);
  }
  memoryCheckLoad().catch(e=>notice(e.message,true));
}
async function memoryCheckLoad(){
  const body=$('memory-check-body');if(!body)return;
  const mine=++memoryCheckSeq,c=await api('memory_check_settings');
  if(mine!==memoryCheckSeq)return;
  const f=el('form');f.id='memory-check-form';
  const tick=(id,text,on)=>{const i=document.createElement('input');i.type='checkbox';i.id=id;i.checked=!!on;const l=el('label',undefined,'inline');l.append(i,' '+text);return l};
  const field=(text,control)=>{const l=el('label',text);l.append(control);return l};
  const on=tick('memory-check-on','Run the check every week',c.on);
  const day=document.createElement('select');day.id='memory-check-day';
  (typeof weekOrder==='function'?weekOrder():[0,1,2,3,4,5,6]).forEach(i=>{const o=el('option',MEMORY_CHECK_DAYS[i]);o.value=String(i);day.append(o)});   // 1.217.0: the list starts on the person's first day of the week
  day.value=String(c.weekday);   // 1.312.6: this stood at the end of the line above, inside its comment, so the box showed the first day of the list
  const time=document.createElement('input');time.type='time';time.id='memory-check-time';time.value=String(c.hour).padStart(2,'0')+':'+String(c.minute).padStart(2,'0');
  const zone=document.createElement('input');zone.type='text';zone.id='memory-check-tz';zone.maxLength=64;zone.autocomplete='off';zone.spellcheck=false;
  zone.value=c.tz&&c.tz!=='UTC'?c.tz:((Intl.DateTimeFormat().resolvedOptions().timeZone)||'UTC');
  const pair=el('div',undefined,'field-pair');pair.append(field('Day',day),field('Time',time),field('Time zone',zone));
  const empty=tick('memory-check-empty','Also send it when nothing is found',c.send_empty);
  const kids=[on,pair,empty];
  let people=null;
  if(c.multi){   // a hub for more than one person: people's own checks are a choice of their own
    people=document.createElement('select');people.id='memory-check-people';
    for(const [v,t] of [['off','Off: only you get the check'],['on','On: each person also gets their own, of the memories they may change']]){const o=el('option',t);o.value=v;people.append(o)}
    people.value=c.people;
    kids.push(field("People's own checks",people),el('p',"A person's check covers the projects where they are a member or maintainer, and the hub-wide memories only for hub-wide maintainers. It goes to their own alerts and page, only when it finds something, and they can turn it off there.",'muted small-note'));
  }
  const save=el('button','Save','primary');save.type='submit';
  const now=el('button','Run now');now.type='button';now.title='Run the check now and send you the summary';
  const past=el('button','Past checks');past.type='button';past.id='memory-check-past';past.setAttribute('aria-haspopup','dialog');
  const acts=el('div',undefined,'actions start');acts.append(save,now,past);
  const status=el('p',memoryCheckStatus(c),'small-note');status.id='memory-check-status';
  const shown=el('div');shown.id='memory-check-shown';
  kids.push(acts);f.append(...kids);
  f.onsubmit=busyHandler(save,async()=>{
    const [hh,mm]=(time.value||'09:00').split(':').map(Number);
    const args={on:on.querySelector('input').checked,weekday:parseInt(day.value,10),hour:hh||0,minute:mm||0,tz:zone.value.trim()||'UTC',
      utc_offset:-new Date().getTimezoneOffset(),send_empty:empty.querySelector('input').checked};
    if(people)args.people=people.value;
    const r=await api('memory_check_settings_set',args);
    notice(r.on?`Weekly memory check on: ${r.when}.`:'Weekly memory check off.');await memoryCheckLoad();
  });
  now.onclick=busyHandler(now,async()=>{
    const r=await api('memory_check_now');
    shown.replaceChildren(el('p',r.title,'small-note'),el('p',r.body,'muted small-note'));
    notice(r.sent?'Memory check sent.':'Shown here; no alert destination that is on ticks Weekly memory check (Settings menu, Alerts).',!r.sent);
    await memoryCheckLoad();
  });
  past.onclick=run(async()=>{memoryCheckPopup();popupOpen('memory-check',past);await memoryCheckPast()});
  const note=c.zone_note?[el('p',c.zone_note,'muted small-note')]:[];
  body.replaceChildren(status,...note,f,shown);
  memoryCheckPopup();
}
function memoryCheckPopup(){
  if(typeof popupMake!=='function')return null;
  const p=popupMake('memory-check','Past memory checks','The latest weekly checks: what each found and whether it was sent. Nothing was removed by them.');
  if(!$('memory-check-log')){const box=el('div');box.id='memory-check-log';p.body.append(box)}
  return p;
}
async function memoryCheckPast(){
  const box=$('memory-check-log');if(!box)return;
  const rows=await api('memory_check_log',{limit:12});
  if(!rows.length){box.replaceChildren(el('p','No check has run yet.','muted small-note'));return}
  const list=el('div',undefined,'tidy-list');
  for(const r of rows){
    const row=el('div',undefined,'tidy-item'),top=el('div',undefined,'tidy-top');
    top.append(el('strong',date(r.at),'tidy-name'),pill(r.sent?'Sent':'Not sent',r.sent?'success':'neutral'));
    if(r.manual)top.append(pill('Run by hand','neutral'));
    row.append(top,el('p',r.body,'tidy-text'));
    if(r.people_sent)row.append(el('small',`${r.people_sent} ${r.people_sent===1?'person':'people'} got their own.`,'muted'));
    list.append(row);
  }
  box.replaceChildren(list);
}
// On Memories, Memories to check: one line on the weekly check, with a link to its settings.
async function memoryCheckLine(){
  const tidy=$('memory-tidy');if(!tidy||!memoryCheckMay('memory_check_settings'))return;
  const c=await api('memory_check_settings');
  let p=$('memory-check-line');
  if(!p){p=el('p',undefined,'muted small-note');p.id='memory-check-line';tidy.before(p)}
  const b=el('button','Settings, Skills and memories','link-button');b.type='button';b.dataset.settingsLink='skills';
  p.replaceChildren(`Weekly memory check: ${c.on?c.when+(c.latest?'; last one found '+memoryCheckFound(c.latest):''):'off'}. Change it in `,b,'.');
}
