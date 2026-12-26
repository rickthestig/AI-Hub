/* Memories: hub-wide and per project. Bodies are written by agents: rendered only as text. A memory nobody has saved, found by a search or
   marked "Still true" for the owner's number of days (90 by default, set on Settings, Skills and memories) is flagged "not touched lately". */
/* ---- Memories: hub-wide (every project) and per project. Bodies are written by agents: rendered only as text. ---- */
let memoryList=[],openMemory=null,memoryStaleDays=90;
function memoryScope(m){return m.hub_wide?'Hub-wide':(m.project_name||m.project_id)}
function memoryAuthor(m){return m.author==='web'?'portal':m.author}
function memoryArgs(m){return{project_id:m.hub_wide?'':m.project_id,name:m.name,hub_wide:!!m.hub_wide}}
function fillScopeSelects(){
  const opts=[...new Map(projects.map(p=>[p.id,p.name])).entries()].sort((a,b)=>a[1].localeCompare(b[1]));
  for(const [id,keep] of [['memory-scope',3],['memory-new-scope',1]]){
    const s=$(id),was=s.value;while(s.options.length>keep)s.remove(keep);
    for(const [pid,name] of opts){const o=el('option',name);o.value=pid;s.append(o)}
    if([...s.options].some(o=>o.value===was))s.value=was;
    if(typeof wdWant==='function')wdWant(s);   // 1.305.0
  }
}
function renderMemories(animate){
  const q=$('memory-filter').value.trim().toLowerCase(),scope=$('memory-scope').value,list=$('memory-list');list.replaceChildren();
  const inScope=m=>scope==='*'||(scope==='~stale'?m.stale:scope===''?m.hub_wide:!m.hub_wide&&m.project_id===scope);
  const shown=memoryList.filter(m=>inScope(m)&&(!q||(m.name+'\n'+m.body).toLowerCase().includes(q)));
  $('memory-count').textContent=shown.length===memoryList.length?countNoun(memoryList.length,'memory','memories'):shown.length+' of '+memoryList.length;
  // 1.215.0 (static/js/memory-keep.js): the chosen order, the first screen of a long list, and a tick box beside each card
  const page=typeof memoryKeepPage==='function'?memoryKeepPage(shown):shown;
  const cards=page.map(m=>typeof memoryKeepCard==='function'?memoryKeepCard(memoryCard(m),m):memoryCard(m));
  list.append(...cards);
  if(animate)reveal(cards);
  if(typeof memoryKeepAfter==='function')memoryKeepAfter();
  if(!shown.length)list.append(memoryList.length?emptyState('ill-search','No memories match.','Try a shorter word, another scope, or clear the filter.'):emptyState('ill-skills','No memories yet.','Add one above, or let agents save them with memory_save.'));
  if(!memoryList.length&&typeof bringInButton==='function'){   // 1.250.0 (static/js/bring-in.js)
    const more=el('div',undefined,'bring-in-empty');more.append(el('p','You have rules and chats already. Bring them in and pick what to keep.','muted'),bringInButton('Bring in','primary'));list.append(more);
  }
  // 1.169.0: similar memories (search by meaning) under the list, in the chosen scope, leaving out the ones the filter already shows
  let box=$('memory-similar');
  if(!box){box=el('div',undefined,'similar-results');box.id='memory-similar';box.setAttribute('aria-live','polite');list.after(box)}
  const key=m=>(m.hub_wide?'*':m.project_id)+'\n'+m.name,have=new Set(shown.map(key));
  searchSimilarInto(box,$('memory-filter').value.trim(),['memories'],r=>!have.has(key(r.hit)),r=>{
    const m=memoryList.find(x=>key(x)===key(r.hit));
    return m&&inScope(m)?memoryCard(m,r.similarity):null;
  },'Similar memories');
}
/** One memory's card; similarity (0 to 1) marks a card found by meaning. */
function memoryCard(m,similarity){
  const card=el('button',undefined,'card');card.type='button';
  const top=el('div',undefined,'card-top');top.append(icon(m.hub_wide?'memory':'project','card-ico'),el('span',memoryScope(m),'badge'+(m.hub_wide?' info':'')));
  if(similarity)top.append(el('span',searchSimilarWords(similarity),'badge info'));
  if(m.planted&&typeof plantedMark==='function')top.append(plantedMark(m.planted));   // 1.234.0: signs of planted instructions (static/js/planted.js)
  const meta=el('small',undefined,'card-foot');meta.append((m.author?memoryAuthor(m)+' · ':''),timeEl(m.updated));
  if(m.stale){const p=pill('not touched lately','warn');p.title=`Not saved, found by a search or marked still true since ${date(m.touched)}`;meta.append(' ',p)}
  card.append(top,el('h2',m.name),el('p',m.body.length>220?m.body.slice(0,220)+'…':m.body),meta);
  card.onclick=()=>showMemory(m);
  return card;
}
// "Memories at a glance": counts by scope and the newest one.
function renderMemorySummary(){
  const box=$('memory-summary');if(!box)return;
  const hub=memoryList.filter(m=>m.hub_wide),per=new Map();
  for(const m of memoryList)if(!m.hub_wide)per.set(m.project_id,(per.get(m.project_id)||0)+1);
  const top=[...per.entries()].sort((a,b)=>b[1]-a[1])[0],newest=[...memoryList].sort((a,b)=>(b.updated||0)-(a.updated||0))[0];
  const name=id=>(memoryList.find(m=>m.project_id===id)||{}).project_name||projects.find(p=>p.id===id)?.name||id;
  // 1.291.0: one sentence; the bar above it and the count beside the filter say the numbers already
  const old=memoryStaleDays?memoryList.filter(m=>m.stale).length:0;
  const lines=[el('p',`${hub.length} hub-wide, read on every project, and ${memoryList.length-hub.length} in ${countNoun(per.size,'project')}`+(top?`, most in ${name(top[0])}`:'')+'.'+(old?` ${old} not touched in ${memoryStaleDays} days.`:''),'memory-sums')];
  if(newest){
    const b=el('button',undefined,'ghost sm memory-newest');b.type='button';
    b.append(el('span','Newest: ','muted'),el('strong',newest.name),el('span',' · '+memoryScope(newest)+' · '+ago(newest.updated),'muted'));
    b.onclick=()=>showMemory(newest);lines.push(b);
  }
  box.replaceChildren(...lines);
  staleSetting(box);
}
// How long until a memory nobody touched is flagged (0: never). Built once: on Settings, Skills and memories since 1.74.0 (a panel of its own),
// under the summary on a page without that place.
function staleSetting(box){
  if(typeof memoryCheckPanel==='function')memoryCheckPanel();   // 1.80.0: the weekly memory check, beside it (static/js/memory-tidy.js)
  if($('memory-stale-form'))return;
  const slot=typeof settingsSlot==='function'&&settingsSlot('memory-stale-panel');
  if(!slot&&!box)return;
  const form=el('form',undefined,'prune-row');form.id='memory-stale-form';
  const days=document.createElement('input');days.type='number';days.min='0';days.max='3650';days.id='memory-stale-days';days.value=String(memoryStaleDays);
  const label=el('label','Flag memories untouched for (days, 0 = never)');label.append(days);
  const actions=el('div',undefined,'actions'),save=el('button','Save');save.type='submit';actions.append(save);
  form.append(label,actions);
  form.onsubmit=busyHandler(save,async()=>{
    const r=await api('memory_settings',{stale_days:parseInt(days.value||'0',10)||0});memoryStaleDays=r.stale_days;
    notice(r.stale_days?`Memories not touched in ${r.stale_days} days are flagged.`:'Memories are no longer flagged.');
    await memoriesAgain();
  });
  if(slot){
    const p=el('article',undefined,'panel');p.id='memory-stale-panel';
    p.append(el('h3','Memories not touched lately'),el('p','A memory nobody has saved, found by a search or marked still true for this many days is flagged on Memories, under Memories to check.','muted small-note'),form);
    slot.append(p);
  }else box.after(form);
}
/* Loading and showing are two things (hub 1.231.0): memories() is the way to the page; memoriesLoad() only brings its data up to date, and
   memoriesAgain() does that after a change, wherever you are by then. A slow save used to end in memories() and pull you back here. */
async function memories(){view('memories');await memoriesLoad()}
async function memoriesAgain(){if(currentView==='memories'||memoryList.length)await memoriesLoad()}   // a list other pages use (Jump to, the search) stays right too
async function memoriesLoad(){
  if(!memoryList.length)$('memory-list').replaceChildren(...skelCards(4));
  const [rows,ps,cfg]=await Promise.all([api('memory_catalog'),projects.length?projects:api('list_projects'),api('memory_settings')]);
  projects=ps;memoryList=rows;memoryStaleDays=cfg.stale_days;staleOption();fillScopeSelects();if(typeof memoryNewKeep==='function')memoryNewKeep();renderMemories(true);renderMemorySummary();
  if($('memory-stale-days'))$('memory-stale-days').value=String(memoryStaleDays);
  memoryTidyRefresh().catch(e=>notice(e.message,true));   // static/js/memory-tidy.js: the tidy-up queue
  if(typeof memoryHistoryGone==='function')memoryHistoryGone().catch(e=>notice(e.message,true));   // 1.229.0 (static/js/memory-history.js): Recently deleted
}
// "Not touched lately" in the scope menu, third after All and Hub-wide (fillScopeSelects keeps the first three).
function staleOption(){
  const s=$('memory-scope'),n=memoryList.filter(m=>m.stale).length;
  let o=s.querySelector('option[value="~stale"]');
  if(!o){o=el('option');o.value='~stale';s.options[2]?s.options[2].before(o):s.append(o)}
  o.textContent=`Not touched lately (${n})`;o.hidden=!memoryStaleDays;
  if(!memoryStaleDays&&s.value==='~stale')s.value='*';
}
function showMemory(m){
  openMemory=m;
  $('memory-title').textContent=m.name;
  $('memory-meta').textContent=`${memoryScope(m)}${m.hub_wide?' · seen by every project and agent':''} · ${m.author?memoryAuthor(m)+' · ':''}${date(m.updated)}${m.used?' · last found by a search '+ago(m.used):''}${m.reviewed?' · marked still true '+ago(m.reviewed):''}${m.stale?' · not touched lately':''}`;
  reviewButton();
  $('memory-body').value=m.body;if(typeof dgAfter==='function')dgAfter($('memory-body').closest('label')||$('memory-body'),m.body);
  if(typeof plantedNote==='function')plantedBefore($('memory-body').closest('label')||$('memory-body'),plantedNote(m.planted,'This memory'));
  if(typeof memoryKeepOpen==='function')memoryKeepOpen(m);   // 1.215.0: the Name and Where it lives fields, and unsaved changes from before
  if(typeof memoryHistoryOpen==='function')memoryHistoryOpen(m);   // 1.229.0: its earlier versions, read when that part is opened
  openDialog($('memory-dialog'));
}
// "Still true": the memory was checked and stays; it stops being flagged until it goes untouched again.
function reviewButton(){
  if($('review-memory'))return;
  const b=el('button','Still true');b.id='review-memory';b.type='button';b.title='Mark this memory as checked, so it is not flagged as not touched lately';
  b.onclick=busyHandler(b,async()=>{if(!openMemory)return;await api('memory_review',memoryArgs(openMemory));shut($('memory-dialog'));notice('Marked '+openMemory.name+' as still true.');await memoriesAgain()});
  $('delete-memory').after(b);
}
$('memories-tab').onclick=run(memories);
$('memory-filter').oninput=()=>renderMemories(false);
$('memory-scope').onchange=()=>renderMemories(false);
$('close-memory').onclick=()=>shut($('memory-dialog'));
// 1.215.0: Save renames, moves and saves the text (memoryKeepSave in static/js/memory-keep.js); its button is busy meanwhile, so a second
// press sends nothing (Q-03 of the 2026-12-21 audit).
$('memory-edit').onsubmit=busyHandler($('memory-edit').querySelector('button[type=submit]'),async()=>{
  if(!openMemory)return;
  if(typeof memoryKeepSave==='function')return memoryKeepSave();
  await api('memory_save',{...memoryArgs(openMemory),body:$('memory-body').value});shut($('memory-dialog'));notice('Saved '+openMemory.name+'.');await memoriesAgain();
});
// 1.214.0: no question first. The memory goes at once and the message offers Undo for ten seconds (static/js/undo.js, hubstore/undo.py).
function memoryDeleted(m,got){
  if(got&&got.waiting)notice(`Deleting "${m.name}" waits for approval (Settings, Approvals).`);
  else undoOffer(undoText(m.name),got,()=>memoriesAgain());
}
$('delete-memory').onclick=busyHandler($('delete-memory'),async()=>{
  const m=openMemory;if(!m)return;
  const got=await api('memory_delete',{...memoryArgs(m),undo:true});
  if(typeof memoryKeepForget==='function')memoryKeepForget(m);   // 1.215.0: nothing typed in the pop-up is worth keeping now
  shut($('memory-dialog'));memoryDeleted(m,got);await memoriesAgain();
});
let memoryNewDraft=null;   // 1.305.0: what is typed in Add a memory, through a reload (static/js/drafts.js)
function memoryNewKeep(){if(!memoryNewDraft&&typeof wdDraft==='function'&&$('memory-form'))memoryNewDraft=wdDraft({key:'memory-new',fields:{body:$('memory-new-body'),name:$('memory-new-name'),scope:$('memory-new-scope')},into:$('memory-form')})}
$('memory-form').onsubmit=run(async()=>{
  const pid=$('memory-new-scope').value,name=$('memory-new-name').value.trim();
  const there=memoryList.find(m=>m.name===name&&(pid?m.project_id===pid&&!m.hub_wide:m.hub_wide));
  if(there&&!await askYesNo({title:'Replace this memory?',text:`A memory named "${name}" already exists there. Replace its text?`,yes:'Replace text',danger:true}))return;
  try{await api('memory_save',{project_id:pid,name,body:$('memory-new-body').value,hub_wide:!pid,base:there?there.base:''})}   // 1.229.0: never over a text this page has not seen
  catch(e){
    if(!/^Conflict:/.test(e.message))throw e;
    await memoriesAgain();throw Error(`"${name}" was saved or changed there after this page loaded, so nothing was replaced. Look at it, then press Save memory again.`);
  }
  if(typeof qnMemorySaved==='function')qnMemorySaved(pid,name);   // 1.292.0: a quick note became this
  memoryNewDraft?.sent();$('memory-form').reset();if(typeof popupClose==='function')popupClose('memory-add');notice('Saved '+name+'.');await memoriesAgain();
});
