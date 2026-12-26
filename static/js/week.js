/* The week (hub 1.242.0; hubstore/week.py, docs/week.md): what runs next as seven days, opened from the notification pane's Coming up and from Jump to.
   Routines, flows, scheduled tests, automation and update windows, what is sent later and board work with "not before", each on the day it falls on
   in your time zone, a list on a phone and columns on a wide screen. Runs of one thing on one day are one line with their count. Pressing a
   line opens what it is. Reading it sends nothing. Every top-level name starts with week. Nothing here uses innerHTML. */
let weekSeq=0;
const weekHidden=new Set();   // the kinds switched off, for this visit
function weekClock(t){return typeof fmtTime==='function'?fmtTime(t):new Date(t*1000).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})}
function weekDayName(date,today){
  const d=new Date(date+'T12:00:00Z'),name=d.toLocaleDateString([],{weekday:'long',day:'numeric',month:'short',timeZone:'UTC'}),n=Math.round((d-new Date(today+'T12:00:00Z'))/864e5);
  return n===0?'Today, '+name:n===1?'Tomorrow, '+name:name;
}
function weekTimes(i){
  if(i.all_day)return i.late?'Late':'Due that day';   // hub 1.262.0: a task for a person
  if(i.count===1)return weekClock(i.at)+(i.until?' to '+weekClock(i.until):'');
  return i.count<=3?i.times.map(weekClock).join(', '):`${i.count} times, ${weekClock(i.at)} to ${weekClock(i.last)}`;
}
/* What a line opens, or null where this person may not open it. */
function weekGo(i){
  const may=op=>typeof portalMay!=='function'||portalMay(op),project=(tool)=>async()=>{await openProject(i.project);if(typeof ptOpen==='function')await ptOpen(tool)};
  if(i.kind==='routine')return may('routine_save')?()=>weekRoutine(i.id):null;
  if(i.kind==='flow')return may('recipe_flow_get')&&typeof recipeFlowOpen==='function'?()=>recipeFlowOpen({id:i.id,name:i.name}):null;
  if(i.kind==='test')return may('maint_tests_get')?project('tests'):null;
  if(i.kind==='tester')return may('app_tester_get')?project('tester'):null;
  if(i.kind==='window')return may('control_get')?project('automation'):null;
  if(i.kind==='later')return may('later_list')&&typeof laterOpen==='function'?()=>laterOpen(i.id,()=>weekOpen()):null;
  if(i.kind==='task')return typeof boardOpen==='function'?()=>boardOpen(i.id):null;
  if(i.kind==='person')return may('people_task_get')&&typeof pplOpen==='function'?()=>pplOpen(i.id):null;
  if(i.kind==='update')return typeof openHubSettings==='function'?()=>openHubSettings('updates'):null;
  return null;
}
async function weekRoutine(id){
  view('connections');if(typeof connectionsLoad==='function')connectionsLoad();
  if(typeof viewTabSets==='object'&&viewTabSets.connections)viewTabSets.connections.select('tasks');
  for(let n=0;n<40;n++){
    const list=$('routine-list'),row=list&&[...list.children].find(r=>r.dataset&&r.dataset.id===id);
    if(row){if(row.hidden&&list._foldBtn)list._foldBtn.click();row.tabIndex=-1;row.scrollIntoView({block:'center'});row.focus({preventScroll:true});return}
    await new Promise(r=>setTimeout(r,150));
  }
  notice('That routine is not in the list any more.');
}
function weekItem(i,kinds,close){
  const go=weekGo(i),n=el(go?'button':'div',undefined,'week-item week-'+i.kind);
  if(go){n.type='button';n.onclick=run(async()=>{close();await go()})}
  const top=el('span',undefined,'week-when');top.append(el('b',weekTimes(i)));
  n.append(top,el('span',i.name,'week-name'),el('small',[({routine:'Routine',flow:'Flow',test:'Scheduled test',tester:'App tester',window:'Automation window',update:'Update window',later:'Sent later',task:'Board, not before',person:'Task for a person'})[i.kind]||kinds[i.kind]||i.kind,i.project_name].filter(Boolean).join(' · '),'muted'));
  if(i.hosts&&i.hosts.length)n.append(el('small',(i.kind==='person'?(i.hosts[0]==='You'?'Yours':'For '+i.hosts[0]):'→ '+i.hosts.join(', ')),'muted'));
  if(i.reason)n.append(el('small','Would not run now: '+i.reason,'warn-text'));
  if(i.note)n.append(el('small',i.note,'muted'));
  return n;
}
function weekDraw(body,g,close){
  const top=el('p',undefined,'muted small-note'),grid=el('div',undefined,'week-grid'),kinds=[...new Set(g.days.flatMap(d=>d.items.map(i=>i.kind)))];
  top.textContent=(g.total?'':'Nothing is planned for the next seven days. Give a routine or a flow a schedule, send a quick task later, give a board task a "not before", or give a person a task with a date, and it shows here. ')+`Times are in ${g.zone}. Reading this sends nothing.`;
  const chips=el('div',undefined,'week-kinds');chips.setAttribute('role','group');chips.setAttribute('aria-label','Show');
  if(kinds.length>1)for(const k of kinds){
    const b=el('button',g.kinds[k]||k,'chip');b.type='button';b.setAttribute('aria-pressed',String(!weekHidden.has(k)));
    b.onclick=()=>{if(weekHidden.has(k))weekHidden.delete(k);else weekHidden.add(k);b.setAttribute('aria-pressed',String(!weekHidden.has(k)));fill()};chips.append(b);
  }
  const fill=()=>grid.replaceChildren(...g.days.map(d=>{
    const s=el('section',undefined,'week-day'+(d.date===g.today?' week-today':'')),h=el('h3',weekDayName(d.date,g.today)),items=d.items.filter(i=>!weekHidden.has(i.kind));
    h.id='week-'+d.date;s.setAttribute('aria-labelledby',h.id);s.append(h,...items.map(i=>weekItem(i,g.kinds,close)));
    if(!items.length)s.append(el('p',d.items.length?'Hidden by your choice above':'Nothing planned','muted small-note'));
    return s;
  }));
  const room=typeof roomWeek==='function'?roomWeek(g,x=>{const go=weekGo(x);return go&&(async()=>{close();await go()})}):null;   // hub 1.274.0: what waits for room in a plan has no time
  fill();body.replaceChildren(top,...(room?[room]:[]),...(chips.children.length?[chips]:[]),grid);
}
async function weekOpen(){
  let d=$('week-dialog');
  if(!d){
    d=el('dialog',undefined,'wide');d.id='week-dialog';d.setAttribute('aria-labelledby','week-title');
    const head=el('div',undefined,'dialog-head'),t=el('h2','The next seven days'),body=el('div',undefined,'dialog-body'),acts=el('div',undefined,'actions'),again=el('button','Check again','sm'),x=el('button','Close','sm');
    t.id='week-title';body.id='week-body';again.type=x.type='button';x.onclick=()=>shut(d);again.onclick=busyHandler(again,()=>weekLoad());head.append(t);const f=typeof calendarFeedLink==='function'?calendarFeedLink():null;acts.append(...(f?[f]:[]),again,x);   // hub 1.255.0 (static/js/calendar-feed.js)
    d.append(head,body,acts);d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});document.body.append(d);
  }
  if(!d.open)$('week-body').replaceChildren(el('p','Loading…','muted small-note'));
  openDialog(d);await weekLoad();
}
async function weekLoad(){
  const seq=++weekSeq,body=$('week-body'),d=$('week-dialog'),zone=typeof laterZone==='function'?laterZone():'';let g;
  try{g=await api('week_runs',{tz:zone,utc_offset:-new Date().getTimezoneOffset()})}
  catch(e){if(seq===weekSeq)body.replaceChildren(el('p','Could not load the week: '+(e.message||'no answer')+'. Press Check again.','note'));return}
  if(seq===weekSeq)weekDraw(body,g,()=>shut(d));
}
if(typeof window!=='undefined'){
  window.jumpToExtras=window.jumpToExtras||[];
  window.jumpToExtras.push(()=>typeof portalMay!=='function'||portalMay('week_runs')?[{label:'The next seven days: what runs when',hint:'Page',run:run(()=>weekOpen())}]:[]);
}
