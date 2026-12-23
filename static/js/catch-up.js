/* Home: catch up since you last looked, and what runs next (hub 1.206.0; UX-17 and UX-18 in docs/orchestration-roadmap.md).
   Two folded sections above Home's own content, in both Home layouts:
   - Since you last looked: work finished, new blockers (each with the same why and next step as the Board, static/js/blockers.js),
     decisions made, incidents opened (one line each, however many failures it groups) and spending, since the point you last marked
     reviewed (the day before your first visit). Only Mark reviewed moves that point, never opening Home, another tab or a part that failed
     to load (Mark reviewed waits until every part has loaded); Undo puts the previous point back. The point is kept per account (prefs.js).
   - What runs next: routines, flows, scheduled tests, automation windows, tasks sent later and board work with "not before" of the next 48 hours from
     upcoming_runs, in your time and the
     schedule's own zone when it differs, with the computer, an estimate only when a past run gives one, clock changes and two runs on one
     computer at once. Reading it sends nothing.
   Both stay open while they refresh, at most once a minute and only while Home is on screen (hub 1.231.0; Retry, Mark reviewed, Undo and
   Home's own Refresh ask at once). While you are in one of them the new version waits until you leave it.
   Every top-level name here starts with cu. Nothing here uses innerHTML. */
const CU_SEEN='aihub.catchup.seen';
let cuGen=0,cuAt=0;
const CU_EVERY=60000;
function cuPoint(){const v=typeof prefGet==='function'?prefGet(CU_SEEN,null):null;return v&&typeof v.at==='number'?v:{at:Date.now()/1000-86400,prev:null,first:true}}
function cuMoney(x){return typeof fmtMoney==='function'?fmtMoney(x||0):'$'+(Math.round((x||0)*100)/100).toFixed(2)}   // hub 1.217.0: static/js/display.js
// What happened since `at`, from the answers that came back (pure: exported for the node test). failed: the parts that did not load.
function cuSummary(at,got){
  const out={done:[],doneMore:false,blockers:[],decisions:[],decisionsMore:false,incidents:[],spend:null,failed:[]};
  const ok=k=>got[k]&&got[k].status==='fulfilled',v=k=>got[k].value;
  for(const k of ['done','board','decisions','incidents','spend'])if(!ok(k))out.failed.push(k);
  if(ok('done'))out.done=(v('done').rows||[]).filter(r=>r.status==='done'&&(r.finished||r.updated||0)>at);
  if(ok('done')){const rows=v('done').rows||[];out.doneMore=!!v('done').more&&rows.length>0&&rows.every(r=>(r.finished||r.updated||0)>at)}   // 1.231.0: the page the hub sent is full of new ones, so there may be more
  if(ok('board'))out.blockers=(v('board').tasks||v('board').columns&&Object.values(v('board').columns).flat()||[]).filter(t=>t&&t.status!=='done'&&t.status!=='cancelled'&&(t.updated||0)>at&&(t.status==='needs_you'||t.needs_yes||(t.pickup&&(t.pickup.alert||t.pickup.lease==='lost'))));
  if(ok('decisions'))out.decisions=(v('decisions').decided||[]).filter(d=>(d.at||0)>at);
  out.decisionsMore=ok('decisions')&&!!v('decisions').decided_more&&out.decisions.length===v('decisions').decided.length;   // 1.258.1: the hub sends the newest ones only, and all of these are new
  if(ok('incidents'))out.incidents=(v('incidents').incidents||[]).filter(i=>(i.created||0)>at);
  if(ok('spend')){
    const rows=(v('spend').attempts||[]).filter(a=>(a.at||0)>at);
    out.spend={settled:rows.reduce((s,a)=>s+(a.state==='settled'?a.cost||0:0),0),estimated:rows.reduce((s,a)=>s+(a.state!=='settled'?a.estimate||0:0),0),attempts:rows.length};
  }
  out.count=out.done.length+out.blockers.length+out.decisions.length+out.incidents.length;
  return out;
}
function cuBox(){
  let box=$('home-catchup');
  if(!box){const ov=$('home-overview');if(!ov)return null;box=el('div',undefined,'home-catchup');box.id='home-catchup';ov.before(box)}
  return box;
}
async function cuRefresh(now){
  const away=typeof currentView!=='undefined'&&currentView!=='home'||typeof document!=='undefined'&&document.hidden;
  if(!now&&(away||cuAt&&Date.now()-cuAt<CU_EVERY))return;
  const box=cuBox();if(!box)return;const gen=++cuGen;cuAt=Date.now();
  const point=cuPoint(),loadedAt=Date.now()/1000;
  const calls={done:api('board_completed',{view:'tasks',limit:50}),board:api('board_list',{done:0}),decisions:api('approvals_inbox'),
    incidents:api('incidents_list',{state:'all'}),spend:api('cost_ledger',{limit:500})};
  const keys=Object.keys(calls),res=await Promise.allSettled(Object.values(calls));if(gen!==cuGen)return;
  const got={};keys.forEach((k,i)=>got[k]=res[i]);
  const s=cuSummary(point.at,got);
  let up=null;try{up=await api('upcoming_runs',{hours:48})}catch(e){up={error:e.message||String(e)}}
  if(gen!==cuGen)return;
  cuPut(box,[cuCatchUp(s,point,loadedAt),cuNext(up)],gen,now);
}
// Put the two sections in place: open ones stay open, and while the keyboard or a press is in them the old ones stay until it leaves.
function cuPut(box,parts,gen,now){
  const active=typeof document!=='undefined'?document.activeElement:null,inside=()=>typeof document!=='undefined'&&document.activeElement&&box.contains(document.activeElement);
  if(active&&box.contains(active)&&!now){
    const wait=()=>setTimeout(()=>{if(gen!==cuGen)return;if(inside())arm();else cuPut(box,parts,gen,true)},400);   // a press on a button inside moves the focus first
    const arm=()=>box.addEventListener('focusout',wait,{once:true});
    arm();return;
  }
  const at=active&&box.contains(active)?{part:active.closest('details')?.dataset.cu,label:active.textContent}:null;
  const open=new Set([...box.children].filter(d=>d.open).map(d=>d.dataset.cu));
  for(const d of parts)if(open.has(d.dataset.cu))d.open=true;
  box.replaceChildren(...parts);
  const part=at&&parts.find(d=>d.dataset.cu===at.part);
  if(part)([...part.querySelectorAll('button')].find(b=>b.textContent===at.label&&!b.disabled)||part.querySelector('summary')).focus({preventScroll:true});
}
function cuCatchUp(s,point,loadedAt){
  const d=el('details',undefined,'cu-panel');d.dataset.cu='seen';
  const since=point.first?'the last day':new Date(point.at*1000).toLocaleString([],{weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
  d.append(el('summary',s.count?`Since you last looked (${since}): ${s.count}${s.doneMore||s.decisionsMore?' or more':''} new`:`Since you last looked (${since}): nothing new`));
  const list=el('ul',undefined,'bv-list');
  if(s.done.length)list.append(el('li',s.done.length+(s.doneMore?' or more':'')+' task'+(s.done.length===1&&!s.doneMore?'':'s')+' finished: '+s.done.slice(0,3).map(r=>r.title).join(', ')+(s.done.length>3?' and more':'')));
  for(const t of s.blockers.slice(0,5)){
    const li=el('li');li.append(el('strong',t.title||t.id),' ');
    const b=typeof uxBlocker==='function'?uxBlocker(t):null;li.append(b?b.why+' Next step: '+b.action:'Needs you.');list.append(li);
  }
  if(s.blockers.length>5)list.append(el('li',(s.blockers.length-5)+' more blocked: see the Board.'));
  if(s.decisions.length)list.append(el('li',s.decisions.length+(s.decisionsMore?' or more':'')+' decision'+(s.decisions.length===1?'':'s')+' made: '+s.decisions.slice(0,3).map(x=>(x.decision||'')+' '+(x.what||x.item||'')).join('; ')+(s.decisions.length>3?' and more':'')));
  for(const i of s.incidents.slice(0,3))list.append(el('li','Incident opened for '+(i.projects||[]).join(', ')+(i.state==='closed'?' (closed since)':'')+'.'));
  if(s.spend&&s.spend.attempts)list.append(el('li',`Board spending: ${cuMoney(s.spend.settled)} reported, ${cuMoney(s.spend.estimated)} more estimated (${s.spend.attempts} run${s.spend.attempts===1?'':'s'}).`));
  if(!list.children.length&&!s.failed.length)list.append(el('li','Nothing new.'));
  d.append(list);
  const acts=el('div',undefined,'actions start');
  if(s.failed.length){
    const names={done:'finished work',board:'the Board',decisions:'decisions',incidents:'incidents',spend:'spending'};
    d.append(el('p','Could not load '+s.failed.map(k=>names[k]).join(', ')+'. Mark reviewed waits until every part has loaded.','note small-note'));
    const r=el('button','Retry','sm');r.type='button';r.onclick=()=>cuRefresh(true);acts.append(r);
  }
  const mark=el('button','Mark reviewed','sm');mark.type='button';mark.disabled=!!s.failed.length;
  mark.onclick=()=>{if(typeof prefSet==='function')prefSet(CU_SEEN,{at:loadedAt,prev:point.first?null:point.at});cuRefresh(true)};
  acts.append(mark);
  if(point.prev!=null&&!point.first){const u=el('button','Undo','ghost sm');u.type='button';u.onclick=()=>{if(typeof prefSet==='function')prefSet(CU_SEEN,{at:point.prev,prev:null});cuRefresh(true)};acts.append(u)}
  d.append(acts);
  return d;
}
function cuWhen(ts,zone){
  const local=new Date(ts*1000).toLocaleString([],{weekday:'short',hour:'numeric',minute:'2-digit'});
  let there='';
  try{if(zone&&zone!==Intl.DateTimeFormat().resolvedOptions().timeZone)there=new Date(ts*1000).toLocaleString([],{weekday:'short',hour:'numeric',minute:'2-digit',timeZone:zone})+' '+zone}catch(e){there=''}
  return there&&there.split(' '+zone)[0]!==local?local+' (your time) · '+there:local;
}
function cuNext(up){
  const d=el('details',undefined,'cu-panel');d.dataset.cu='next';
  if(!up||up.error){d.append(el('summary','What runs next: could not load'),el('p',up&&up.error||'','muted small-note'));return d}
  const items=up.items||[];
  d.append(el('summary',items.length?`What runs next (48 hours): ${items.length}`+(up.conflicts&&up.conflicts.length?`, ${up.conflicts.length} on the same computer at once`:''):'What runs next (48 hours): nothing scheduled'));
  const list=el('ul',undefined,'bv-list cu-next');
  for(const i of items.slice(0,10)){
    const li=el('li');li.append(el('strong',cuWhen(i.at,i.zone)),' ',i.name+(i.project_name?' · '+i.project_name:''));
    const bits=[i.hosts&&i.hosts.length?'on '+i.hosts.join(', '):'',i.estimate_label,i.until?'until '+cuWhen(i.until,i.zone):''].filter(Boolean);
    if(bits.length)li.append(el('span',' · '+bits.join(' · '),'muted'));
    if(i.note)li.append(el('p',i.note,'note small-note'));
    if(i.reason)li.append(el('p',(i.kind==='later'?'':'Would not run now: ')+i.reason,'note small-note'));   // hub 1.242.0
    if(i.kind==='later'&&typeof laterOpen==='function'&&(typeof portalMay!=='function'||portalMay('later_list'))){const b=el('button','Change, send now or cancel','link-button');b.type='button';b.onclick=run(()=>laterOpen(i.id,()=>cuRefresh(true)));li.append(' ',b)}
    if(i.conflict&&i.conflict.length)li.append(el('p','Same computer at the same time as '+i.conflict.join(', ')+'.','note small-note cu-conflict'));
    list.append(li);
  }
  if(items.length>10)list.append(el('li',(items.length-10)+' more later.'));
  d.append(list,el('p','Reading this sends nothing.','muted small-note'));
  if(typeof weekOpen==='function'&&(typeof portalMay!=='function'||portalMay('week_runs'))){const w=el('div',undefined,'actions start'),b=el('button','See the next seven days','sm');b.type='button';b.onclick=run(()=>weekOpen());w.append(b);const f=typeof calendarFeedLink==='function'?calendarFeedLink():null;if(f)w.append(f);d.append(w)}   // hub 1.242.0 (static/js/week.js)
  return d;
}
{
  const f=window.homeRefresh;
  if(typeof f==='function')window.homeRefresh=async function(...a){const r=await f.apply(this,a);try{if(typeof portalMay!=='function'||portalMay('upcoming_runs'))cuRefresh()}catch(e){}return r};
  $('home-refresh')?.addEventListener('click',()=>{if(typeof portalMay!=='function'||portalMay('upcoming_runs'))cuRefresh(true)});   // 1.231.0: home.js holds the unwrapped homeRefresh
}
