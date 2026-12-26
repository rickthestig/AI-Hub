/* Weekly digest of agent work (hub 1.114.0, hubstore/weekly_digest.py): a part of the Status page that opens, with the week in one line on it (1.287.0). It shows the last seven
   days as the digest would send them (what needs you, what looks stuck, saves per project and agent, board work, agents' reports, hand-offs and
   approvals), its settings (day, time, zone), Send now, and the digests before it in a pop-up. Owner only. Loads before status.js, which calls
   weeklyDigestRefresh(). Every top-level name here starts with weeklyDigest or WEEKLY_DIGEST. */
const WEEKLY_DIGEST_DAYS=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];
let weeklyDigestSeq=0;
function weeklyDigestPanel(){
  let box=$('weekly-digest');
  if(box)return box;
  box=el('details');box.id='weekly-digest';
  const head=el('summary'),line=el('small','','muted');line.id='weekly-digest-line';head.append(el('h3','Weekly digest'),line);
  const status=el('p','','small-note');status.id='weekly-digest-status';
  const week=el('div');week.id='weekly-digest-week';week.append(...skelRows(2));
  const shown=el('div');shown.id='weekly-digest-shown';
  const send=el('button','Send now');send.type='button';send.id='weekly-digest-send';send.title='Make the digest of the last seven days and send it to your alerts';
  const set=el('button','Settings');set.type='button';set.id='weekly-digest-settings';set.setAttribute('aria-expanded','false');
  const past=el('button','Past digests');past.type='button';past.id='weekly-digest-past';past.setAttribute('aria-haspopup','dialog');
  const acts=el('div',undefined,'actions start');acts.append(send,set,past);
  const form=el('form');form.id='weekly-digest-form';form.hidden=true;
  box.append(head,el('p','What every agent did across your projects in the last seven days, what looks stuck and what needs you. Once a week the hub sends a short summary to the alerts that tick Weekly digest.','muted small-note'),
    status,acts,form,shown,week);
  const tools=$('status-tools');
  if(tools)tools.prepend(box);else ($('status-grid')||$('status-view')).after(box);
  set.onclick=()=>{form.hidden=!form.hidden;set.setAttribute('aria-expanded',String(!form.hidden))};
  send.onclick=busyHandler(send,async()=>{
    const r=await api('weekly_digest_now');
    shown.replaceChildren(el('p',r.title,'small-note'),el('p',r.body,'muted small-note'));
    notice(r.sent?'Weekly digest sent.':'Kept here; no alert destination that is on ticks Weekly digest (Settings menu, Alerts).',!r.sent);
    await weeklyDigestRefresh();
  });
  past.onclick=run(async()=>{weeklyDigestPopup();popupOpen('weekly-digest',past);await weeklyDigestPast()});
  weeklyDigestPopup();
  return box;
}
function weeklyDigestStatus(c){
  const parts=[c.on?`On: ${c.when}. Next ${c.next?date(c.next):'not set'}.`:'Off: turn it on in Settings below to get it every week.'];
  if(c.latest)parts.push(`Last made ${date(c.latest.at)}${c.latest.sent?', sent':', not sent'}.`);
  return parts.join(' ');
}
/* The week in one line, for the closed part. */
function weeklyDigestLine(d){
  const n=d.needs_you.total,s=d.stuck.total,sv=d.saves.total,b=d.board.done;
  return [`${sv} ${sv===1?'save':'saves'}`,`${b} board ${b===1?'task':'tasks'} done`,n?`${n} ${n===1?'needs':'need'} you`:'nothing needs you',s?`${s} ${s===1?'looks':'look'} stuck`:'nothing looks stuck'].join(' · ');
}
function weeklyDigestForm(c){
  const f=$('weekly-digest-form');if(!f)return;
  const tick=(id,text,on)=>{const i=document.createElement('input');i.type='checkbox';i.id=id;i.checked=!!on;const l=el('label',undefined,'inline');l.append(i,' '+text);return l};
  const field=(text,control)=>{const l=el('label',text);l.append(control);return l};
  const on=tick('weekly-digest-on','Send the digest every week',c.on);
  const day=document.createElement('select');day.id='weekly-digest-day';
  (typeof weekOrder==='function'?weekOrder():[0,1,2,3,4,5,6]).forEach(i=>{const o=el('option',WEEKLY_DIGEST_DAYS[i]);o.value=String(i);day.append(o)});   // 1.217.0: the list starts on the person's first day of the week
  day.value=String(c.weekday);   // 1.312.6: this stood at the end of the line above, inside its comment, so the box showed the first day of the list
  const time=document.createElement('input');time.type='time';time.id='weekly-digest-time';time.value=String(c.hour).padStart(2,'0')+':'+String(c.minute).padStart(2,'0');
  const zone=document.createElement('input');zone.type='text';zone.id='weekly-digest-tz';zone.maxLength=64;zone.autocomplete='off';zone.spellcheck=false;
  zone.value=c.tz&&c.tz!=='UTC'?c.tz:((Intl.DateTimeFormat().resolvedOptions().timeZone)||'UTC');
  const pair=el('div',undefined,'field-pair');pair.append(field('Day',day),field('Time',time),field('Time zone',zone));
  const empty=tick('weekly-digest-empty','Also send a quiet week',c.send_empty);
  const save=el('button','Save','primary');save.type='submit';
  const acts=el('div',undefined,'actions start');acts.append(save);
  const note=c.zone_note?[el('p',c.zone_note,'muted small-note')]:[];
  f.replaceChildren(on,pair,empty,...note,acts);
  f.onsubmit=busyHandler(save,async()=>{
    const [hh,mm]=(time.value||'09:00').split(':').map(Number);
    const r=await api('weekly_digest_settings_set',{on:on.querySelector('input').checked,weekday:parseInt(day.value,10),hour:hh||0,minute:mm||0,
      tz:zone.value.trim()||'UTC',utc_offset:-new Date().getTimezoneOffset(),send_empty:empty.querySelector('input').checked});
    notice(r.on?`Weekly digest on: ${r.when}.`:'Weekly digest off.');
    $('weekly-digest-status').textContent=weeklyDigestStatus(r);
  });
}
function weeklyDigestList(title,rows,empty){
  const part=el('div',undefined,'weekly-digest-part');part.append(el('h4',title));
  if(!rows.length){part.append(el('p',empty,'muted small-note'));return part}
  const list=el('div',undefined,'rows');
  for(const [head,sub] of rows){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
    info.append(el('strong',head));if(sub)info.append(el('small',sub,'muted'));row.append(info);list.append(row);
  }
  part.append(list);return part;
}
function weeklyDigestMore(shown,total,noun){return total>shown?[['…and '+(total-shown)+' more '+noun,'']]:[]}
function weeklyDigestWho(t){return [t.project_name,t.assignee].filter(Boolean).join(' · ')}
/* The whole digest: d is weekly_digest_preview's answer, or a past one from weekly_digest_get. */
function weeklyDigestView(d){
  const n=d.needs_you,s=d.stuck,sv=d.saves,b=d.board,h=d.handoffs,a=d.agents;
  const needs=[
    ...n.board_tasks.map(t=>[t.title,['Board, Needs you',weeklyDigestWho(t),t.why].filter(Boolean).join(' · ')]),...weeklyDigestMore(n.board_tasks.length,n.board,'board tasks'),
    ...n.approval_items.map(x=>[x.what||x.kind,['Approvals',x.project_name].filter(Boolean).join(' · ')]),...weeklyDigestMore(n.approval_items.length,n.approvals,'approvals'),
    ...(d.people&&d.people.week?[[`${d.people.week} ${d.people.week===1?'task for a person is':'tasks for people are'} due within seven days`,['Board, For people',d.people.late?`${d.people.late} late`:''].filter(Boolean).join(' · ')]]:[]),   // hub 1.262.0
    ...n.asking_agents.map(x=>[`${x.agent} on ${x.computer||'a computer'} asks`,[x.project_name,x.question].filter(Boolean).join(' · ')])];
  const stuck=[
    ...s.board_tasks.map(t=>[t.title,[t.status==='review'?'In review':'Underway',weeklyDigestWho(t),'not moved since '+date(t.updated)].filter(Boolean).join(' · ')]),
    ...weeklyDigestMore(s.board_tasks.length,s.board,'board tasks'),
    ...(s.quick?[[`${s.quick} quick ${s.quick===1?'task':'tasks'} still open after ${d.open_hours||24} hours`,'Status, Hand-offs']]:[]),
    ...(s.handoffs?[[`${s.handoffs} ${s.handoffs===1?'hand-off':'hand-offs'} not picked up`,'Status, Hand-offs']]:[]),
    ...(s.clashes?[[`${s.clashes} ${s.clashes===1?'clash waits':'clashes wait'} to be settled`,'Settings, Approvals']]:[])];
  const saves=[...sv.by_project.map(p=>[p.name,`${p.saves} ${p.saves===1?'save':'saves'} · revisions ${p.first} to ${p.last}`]),...weeklyDigestMore(sv.by_project.length,sv.projects,'projects')];
  const savers=sv.by_agent.map(x=>[x.who,`${x.count} ${x.count===1?'save':'saves'}`]);
  const board=[[`${b.done} done, ${b.failed} failed, ${b.cancelled} cancelled, ${b.added} added`,''],
    ...b.done_by.map(x=>[x.who,`${x.count} done`]),...b.items_done.map(t=>[t.title,'Item done'+(t.project_name?' · '+t.project_name:'')]),
    ...b.failures.map(t=>[t.title,['Failed',weeklyDigestWho(t),t.why].filter(Boolean).join(' · ')])];
  const states=o=>Object.entries(o||{}).map(([k,v])=>v+' '+k).join(', ');
  const dec=d.approvals_decided||{};
  const other=[...a.by_agent.map(x=>[x.who,`${x.count} finished ${x.count===1?'report':'reports'}`]),
    ...(h.quick.sent?[[`${h.quick.sent} quick ${h.quick.sent===1?'task':'tasks'} sent`,states(h.quick.by_state)]]:[]),
    ...(h.projects.sent?[[`${h.projects.sent} project ${h.projects.sent===1?'hand-off':'hand-offs'}`,states(h.projects.by_state)]]:[]),
    ...(Object.keys(dec).length?[['Approvals decided',states(dec)]]:[])];
  const box=el('div',undefined,'weekly-digest-view');
  box.append(el('p',d.body,'small-note'),
    weeklyDigestList(`Needs you (${n.total})`,needs,'Nothing waits on you.'),
    weeklyDigestList(`Looks stuck (${s.total})`,stuck,'Nothing looks stuck.'),
    weeklyDigestList(`Saves (${sv.total})`,saves,'No saves this week.'),
    weeklyDigestList('Who saved',savers,'Nobody saved.'),
    weeklyDigestList('Board',board,''),
    weeklyDigestList('Agents and hand-offs',other,'No agent reports or hand-offs this week.'));
  return box;
}
async function weeklyDigestRefresh(){
  if(typeof portalMay==='function'&&!portalMay('weekly_digest_settings'))return;
  weeklyDigestPanel();
  const mine=++weeklyDigestSeq;
  const [c,d]=await Promise.all([api('weekly_digest_settings'),api('weekly_digest_preview')]);
  if(mine!==weeklyDigestSeq)return;
  d.open_hours=c.open_hours;
  $('weekly-digest-status').textContent=weeklyDigestStatus(c);
  weeklyDigestForm(c);
  $('weekly-digest-line').textContent=weeklyDigestLine(d);
  const week=$('weekly-digest-week');
  const head=el('h4',`Last ${c.days||7} days, up to now`);
  week.replaceChildren(head,weeklyDigestView(d));
}
function weeklyDigestPopup(){
  if(typeof popupMake!=='function')return null;
  const p=popupMake('weekly-digest','Past weekly digests','The digests made so far, newest first. Open one to see that week in full.');
  if(!$('weekly-digest-log')){const box=el('div');box.id='weekly-digest-log';p.body.append(box)}
  return p;
}
async function weeklyDigestPast(){
  const box=$('weekly-digest-log');if(!box)return;
  const rows=await api('weekly_digest_log',{limit:12});
  if(!rows.length){box.replaceChildren(el('p','No digest has been made yet.','muted small-note'));return}
  const list=el('div',undefined,'tidy-list');
  for(const r of rows){
    const row=el('div',undefined,'tidy-item'),top=el('div',undefined,'tidy-top');
    top.append(el('strong',r.title,'tidy-name'),pill(r.sent?'Sent':'Not sent',r.sent?'success':'neutral'));
    if(r.manual)top.append(pill('Made by hand','neutral'));
    const open=el('button','Open','sm');open.type='button';
    const full=el('div');
    open.onclick=busyHandler(open,async()=>{full.replaceChildren(weeklyDigestView(await api('weekly_digest_get',{id:r.id})));open.hidden=true});
    row.append(top,el('p',r.body,'tidy-text'),el('small','Made '+date(r.at),'muted'),open,full);
    list.append(row);
  }
  box.replaceChildren(list);
}
