/* The notification pane's first two parts: Since you last looked, and Coming up (hub 1.206.0 on Home; behind the bell since 1.285.0;
   UX-17 and UX-18 in docs/orchestration-roadmap.md). The pane itself is static/js/recent-messages.js.
   - Since you last looked: what is stuck (each with the same why and next step as the Board, static/js/blockers.js), work finished, decisions
     made, incidents opened (one line each, however many failures it groups) and spending, since the point you last marked as read (the day
     before your first visit). Only Mark as read moves that point, never opening the pane or a part that failed to load (Mark as read waits
     until every part has loaded); Undo puts the previous point back. The point is kept per account (prefs.js).
   - Coming up: routines, flows, scheduled tests, automation windows, tasks sent later and board work with "not before" of the next 48 hours from
     upcoming_runs, by day, in your time and the schedule's own zone when it differs, with the computer, an estimate only when a past run gives
     one, clock changes and two runs on one computer at once. Reading it sends nothing.
   Read a few seconds after the page opens, every five minutes while it is on screen, and when the pane opens (at most once a minute). While
   the keyboard is in one of them the new version waits until it leaves. Someone who may not read what runs next has neither part.
   Every top-level name here starts with cu. Nothing here uses innerHTML. */
const CU_SEEN='aihub.catchup.seen';
let cuGen=0,cuAt=0,cuLast=null;
const CU_EVERY=60000,CU_POLL=300000,CU_ROWS=5;
function cuPoint(){const v=typeof prefGet==='function'?prefGet(CU_SEEN,null):null;return v&&typeof v.at==='number'?v:{at:Date.now()/1000-86400,prev:null,first:true}}
function cuMoney(x){return typeof fmtMoney==='function'?fmtMoney(x||0):'$'+(Math.round((x||0)*100)/100).toFixed(2)}   // hub 1.217.0: static/js/display.js
// What happened since `at`, from the answers that came back (pure: exported for the node test). failed: the parts that did not load.
function cuSummary(at,got){
  const out={done:[],doneMore:false,blockers:[],waiting:[],decisions:[],decisionsMore:false,incidents:[],spend:null,failed:[]};
  const ok=k=>got[k]&&got[k].status==='fulfilled',v=k=>got[k].value;
  for(const k of ['done','board','decisions','incidents','spend'])if(!ok(k))out.failed.push(k);
  if(ok('done'))out.done=(v('done').rows||[]).filter(r=>r.status==='done'&&(r.finished||r.updated||0)>at);
  if(ok('done')){const rows=v('done').rows||[];out.doneMore=!!v('done').more&&rows.length>0&&rows.every(r=>(r.finished||r.updated||0)>at)}   // 1.231.0: the page the hub sent is full of new ones, so there may be more
  if(ok('board'))out.blockers=(v('board').tasks||v('board').columns&&Object.values(v('board').columns).flat()||[]).filter(t=>t&&t.status!=='done'&&t.status!=='cancelled'&&(t.updated||0)>at&&(t.status==='needs_you'||t.needs_yes||(t.pickup&&(t.pickup.alert||t.pickup.lease==='lost'))));
  if(ok('decisions'))out.decisions=(v('decisions').decided||[]).filter(d=>(d.at||0)>at);
  if(ok('decisions'))out.waiting=v('decisions').waiting||[];   // 1.307.0: said first, and never marked as read: they go when you decide
  out.decisionsMore=ok('decisions')&&!!v('decisions').decided_more&&out.decisions.length===v('decisions').decided.length;   // 1.258.1: the hub sends the newest ones only, and all of these are new
  if(ok('incidents'))out.incidents=(v('incidents').incidents||[]).filter(i=>(i.created||0)>at);
  if(ok('spend')){
    const rows=(v('spend').attempts||[]).filter(a=>(a.at||0)>at);
    out.spend={settled:rows.reduce((s,a)=>s+(a.state==='settled'?a.cost||0:0),0),estimated:rows.reduce((s,a)=>s+(a.state!=='settled'?a.estimate||0:0),0),attempts:rows.length};
  }
  out.newest=Math.max(0,...out.done.map(r=>r.finished||r.updated||0),...out.blockers.map(t=>t.updated||0),...out.decisions.map(x=>x.at||0),...out.incidents.map(i=>i.created||0));
  out.count=out.done.length+out.blockers.length+out.decisions.length+out.incidents.length;
  return out;
}
function cuMay(){return typeof portalMay!=='function'||portalMay('upcoming_runs')}
async function cuRefresh(now){
  if(!cuMay()||typeof recentPart!=='function')return;
  if(!now&&(typeof document!=='undefined'&&document.hidden||cuAt&&Date.now()-cuAt<CU_EVERY))return;
  const gen=++cuGen;cuAt=Date.now();
  const point=cuPoint(),loadedAt=Date.now()/1000;
  const calls={done:api('board_completed',{view:'tasks',limit:50}),board:api('board_list',{done:0}),decisions:api('approvals_inbox'),
    incidents:api('incidents_list',{state:'all'}),spend:api('cost_ledger',{limit:500})};
  const keys=Object.keys(calls),res=await Promise.allSettled([...Object.values(calls),api('upcoming_runs',{hours:48})]);if(gen!==cuGen)return;
  const got={};keys.forEach((k,i)=>got[k]=res[i]);
  const next=res[keys.length],up=next.status==='fulfilled'?next.value:{error:next.reason&&next.reason.message||String(next.reason)};
  cuLast=cuSummary(point.at,got);
  cuPut('seen',cuCatchUp(cuLast,point,loadedAt),cuLast.count,gen,now);
  cuPut('next',cuNext(up),(up.items||[]).length,gen,now);
  recentMark();
}
/* Put a part in place. While the keyboard or a press is in it the old one stays until it leaves. */
function cuPut(part,nodes,count,gen,now){
  const box=recentPart(part);if(!box)return;
  const inside=()=>typeof document!=='undefined'&&document.activeElement&&box.contains(document.activeElement);
  if(inside()&&!now){box.addEventListener('focusout',()=>setTimeout(()=>{if(gen===cuGen)cuPut(part,nodes,count,gen,false)},400),{once:true});return}
  const label=inside()?document.activeElement.textContent:null;
  box.replaceChildren(...nodes);recentCount(part,count);
  if(label!==null)([...box.querySelectorAll('button')].find(b=>b.textContent===label&&!b.disabled)||box).focus({preventScroll:true});
}
/* How much of it came after the pane was last opened: the bell's dot. */
function cuFresh(opened){return cuLast&&cuLast.count&&cuLast.newest>opened?1:0}
/* One line: what, why, when; a press opens it where there is somewhere to go. */
function cuRow(title,detail,at,go){
  const row=el(go?'button':'div',undefined,'note-row'),copy=el('span',undefined,'note-copy');
  copy.append(el('strong',title));if(detail)copy.append(el('small',detail));
  row.append(copy);if(at)row.append(typeof at==='number'?timeEl(at):el('span',at,'note-when'));
  if(go){row.type='button';row.onclick=run(()=>{recentShow(false,false);return go()})}
  return row;
}
function cuGroup(name,rows,more){
  const box=el('section',undefined,'note-group');box.append(el('h4',name),...rows.slice(0,CU_ROWS));
  if(rows.length>CU_ROWS){const d=el('details');d.append(el('summary','Show '+(rows.length-CU_ROWS)+' more'),...rows.slice(CU_ROWS));box.append(d)}
  if(more)box.append(el('p',more,'muted small-note'));
  return box;
}
function cuCatchUp(s,point,loadedAt){
  const out=[],task=t=>()=>boardOpen(t.id);
  const since=point.first?'In the last day':'Since '+new Date(point.at*1000).toLocaleString([],{weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
  if((s.waiting||[]).length&&typeof approvalsOpen==='function')out.push(cuRow(s.waiting.length+(s.waiting.length===1?' waits':' wait')+' for your yes',typeof approvalsWidgetSummary==='function'?approvalsWidgetSummary(s.waiting):'',0,()=>approvalsOpen()));
  if(s.blockers.length)out.push(cuGroup('Waiting or stuck',s.blockers.map(t=>{const b=typeof uxBlocker==='function'?uxBlocker(t):null;return cuRow(t.title||t.id,b?b.why+' '+b.action:'Needs you.',t.updated,task(t))})));
  if(s.incidents.length)out.push(cuGroup('Incidents',s.incidents.map(i=>cuRow((i.projects||[]).join(', ')||'Incident',i.state==='closed'?'Opened, and closed since':'Opened',i.created))));
  if(s.done.length)out.push(cuGroup('Finished',s.done.map(r=>cuRow(r.title||r.id,'',r.finished||r.updated,r.id?task(r):null)),s.doneMore?'There may be more: the Board has every finished task.':''));
  if(s.decisions.length)out.push(cuGroup('Decided',s.decisions.map(x=>cuRow((w=>w[0].toUpperCase()+w.slice(1))(x.what||x.item||'A request'),x.decision?x.decision[0].toUpperCase()+x.decision.slice(1):'',x.at)),s.decisionsMore?'There may be more: Approvals has the rest.':''));
  if(!out.length&&!s.failed.length)out.push(el('p','Nothing new. You\'re up to date.','muted note-none'));
  if(s.spend&&s.spend.attempts)out.push(el('p',`Board spending: ${cuMoney(s.spend.settled)} reported, ${cuMoney(s.spend.estimated)} more estimated (${s.spend.attempts} run${s.spend.attempts===1?'':'s'}).`,'muted small-note'));
  const acts=el('div',undefined,'actions start');
  if(s.failed.length){
    const names={done:'finished work',board:'the Board',decisions:'decisions',incidents:'incidents',spend:'spending'};
    out.push(el('p','Could not load '+s.failed.map(k=>names[k]).join(', ')+'. Mark as read waits until every part has loaded.','note small-note'));
    const r=el('button','Retry','sm');r.type='button';r.onclick=()=>cuRefresh(true);acts.append(r);
  }
  if(s.count||s.failed.length){
    const mark=el('button','Mark as read','sm');mark.type='button';mark.disabled=!!s.failed.length;
    mark.onclick=()=>{if(typeof prefSet==='function')prefSet(CU_SEEN,{at:loadedAt,prev:point.first?null:point.at});cuRefresh(true)};
    acts.append(mark);
  }
  if(point.prev!=null&&!point.first){const u=el('button','Undo','ghost sm');u.type='button';u.title='Show what was marked as read last again';u.onclick=()=>{if(typeof prefSet==='function')prefSet(CU_SEEN,{at:point.prev,prev:null});cuRefresh(true)};acts.append(u)}
  if(acts.firstChild)out.push(acts);
  return [el('p',since,'muted small-note note-since'),...out];
}
function cuWhen(ts,zone){
  const local=new Date(ts*1000).toLocaleString([],{weekday:'short',hour:'numeric',minute:'2-digit'});
  let there='';
  try{if(zone&&zone!==Intl.DateTimeFormat().resolvedOptions().timeZone)there=new Date(ts*1000).toLocaleString([],{weekday:'short',hour:'numeric',minute:'2-digit',timeZone:zone})+' '+zone}catch(e){there=''}
  return there&&there.split(' '+zone)[0]!==local?local+' (your time) · '+there:local;
}
function cuDay(ts){
  const d=new Date(ts*1000),now=new Date(),next=new Date();next.setDate(now.getDate()+1);
  return d.toDateString()===now.toDateString()?'Today':d.toDateString()===next.toDateString()?'Tomorrow':d.toLocaleDateString([],{weekday:'long',month:'short',day:'numeric'});
}
function cuNext(up){
  if(!up||up.error)return [el('p','Could not load what runs next. '+(up&&up.error||''),'note small-note')];
  const items=up.items||[],out=[],days=new Map();
  for(const i of items){const k=cuDay(i.at);days.set(k,[...(days.get(k)||[]),i])}
  if(up.conflicts&&up.conflicts.length)out.push(el('p',up.conflicts.length+' on the same computer at once.','note small-note cu-conflict'));
  for(const [day,list] of days)out.push(cuGroup(day,list.map(i=>{
    const bits=[i.project_name,i.hosts&&i.hosts.length?'on '+i.hosts.join(', '):'',i.estimate_label,i.until?'until '+cuWhen(i.until,i.zone):'',cuWhen(i.at,i.zone).split(' (your time) · ')[1]||''].filter(Boolean);
    const box=el('div',undefined,'note-item');box.append(cuRow(i.name,bits.join(' · '),new Date(i.at*1000).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})));
    if(i.note)box.append(el('p',i.note,'note small-note'));
    if(i.reason)box.append(el('p',(i.kind==='later'?'':'Would not run now: ')+i.reason,'note small-note'));   // hub 1.242.0
    if(i.kind==='later'&&typeof laterOpen==='function'&&(typeof portalMay!=='function'||portalMay('later_list'))){const b=el('button','Change, send now or cancel','link-button');b.type='button';b.onclick=run(()=>laterOpen(i.id,()=>cuRefresh(true)));box.append(b)}
    if(i.conflict&&i.conflict.length)box.append(el('p','Same computer at the same time as '+i.conflict.join(', ')+'.','note small-note cu-conflict'));
    return box;
  })));
  if(!items.length)out.push(el('p','Nothing is scheduled for the next 48 hours.','muted note-none'));
  if(up.when_room?.length)out.push(el('p','When there is room, with no set time: '+up.when_room.slice(0,5).map(x=>x.name).join(', ')+(up.when_room.length>5?' and '+(up.when_room.length-5)+' more':'')+'.','muted small-note'));   // hub 1.274.0
  if(typeof weekOpen==='function'&&(typeof portalMay!=='function'||portalMay('week_runs'))){const w=el('div',undefined,'actions start'),b=el('button','See the next seven days','sm');b.type='button';b.onclick=run(()=>{recentShow(false,false);return weekOpen()});w.append(b);const f=typeof calendarFeedLink==='function'?calendarFeedLink():null;if(f)w.append(f);out.push(w)}   // hub 1.242.0 (static/js/week.js)
  return out;
}
if(typeof window!=='undefined'&&!window.cuNoStart&&typeof addEventListener==='function'){
  addEventListener('load',()=>setTimeout(()=>{const go=()=>cuRefresh().catch(()=>{});(typeof portalWho==='function'?Promise.resolve(portalWho()):Promise.resolve()).then(go,()=>{})},2500));
  setInterval(()=>{if(Date.now()-cuAt>=CU_POLL)cuRefresh().catch(()=>{})},30000);
}
