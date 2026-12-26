/* Board and task detail, rebuilt (hub 1.195.0; UI-02 and the first part of UI-06 in docs/orchestration-roadmap.md, "Major UI redesign and
   simplification"). Loaded after board.js; every top-level name here starts with bv, and it changes board.js only by wrapping boardPanel,
   boardCard, boardRefresh and boardOpen (the way static/js/route.js wraps view), so the board's own data, statuses, review rules and the
   Card detail choice stay as they were.
   - Board or List over the same cards: a readable list by default where the board is narrow (a phone), columns where it is wide; the choice
     is kept in this browser.
   - A three-line card: the title, the project and who has it, and one status in words with how long ("Waiting for a worker · 8 min",
     "Ready for your review"). Badges only for what needs attention. Card detail Detailed shows every line as before.
   - The task pop-up starts with What happened, What is blocking it and What you can do; Check again (a read) and Previous and Next through
     the cards in the order they show; the history folds; on a wide screen it sits at the side, with the board left in view. If the full
     detail cannot be read, the pop-up still opens with what the board already knows and a Retry.
   - Select: tick cards (Select all in a column, or a run of them with Shift), then Set task group, Pause or Resume them, and since hub 1.239.0
     Set priority, Back to To do, Review again or Cancel tasks; a preview says which change and which are left out and why, how many running tasks
     stop or runs start, and the ones that fail stay ticked. No bulk approvals, deploys, Remove or Mark done.
   Nothing here uses innerHTML. */
const BV_VIEW_KEY='aihub.board.view',bvSelected=new Set();
let bvSelecting=false,bvNames=null,bvNamesBusy=false,bvLastTick='';   // bvLastTick: the box pressed last, where a Shift-press starts from
function bvMode(){
  let v='';if(typeof prefGet==='function')v=prefGet(BV_VIEW_KEY,'');else try{v=localStorage.getItem(BV_VIEW_KEY)||''}catch(e){}   // 1.205.0: per account
  if(v==='board'||v==='list'||(v==='table'&&typeof btDraw==='function'))return v;   // 1.244.0: static/js/board-table.js
  return (typeof innerWidth==='number'&&innerWidth<720)?'list':'board';   // no choice yet: a list on a phone
}
function bvMins(at){
  if(!at)return '';
  const m=Math.max(0,Math.round((Date.now()/1000-at)/60));
  return m<1?'just now':m<60?m+' min':m<1440?Math.round(m/60)+' h':Math.round(m/1440)+' d';
}
function bvAgo(at){const m=bvMins(at);return m&&m!=='just now'?m+' ago':m}
function bvProject(t){
  if(!t.project)return '';
  if(t.project_name)return t.project_name;
  if(typeof boardProjectName==='function'){const n=boardProjectName(t.project);if(n)return n}   // 1.323.0: an archived one and one made meanwhile too
  const p=(typeof bProjects==='function'?bProjects():[]).find(x=>x[0]===t.project);
  if(p)return p[1];
  return bvNames&&bvNames.get(t.project)||'';
}
function bvWho(t){
  if(t.status==='review')return t.reviewer_label||'A reviewer';
  if(t.kind==='product'&&t.reviewer_label)return t.reviewer_label;
  return t.assignee_label||(t.pickup?.taken_by?t.pickup.computer||t.pickup.taken_by:'');
}
/* Hub 1.307.0: what its project keeps it waiting for (t.stopped, from hubstore/board.py), in the few words of a card; the whole reason stands in its pop-up. */
function bvHeld(t){
  const why=String(t.stopped||'');if(!why)return null;
  const kind=/^Automation is paused/.test(why)?'pause':/time window/.test(why)?'window':/does not let/.test(why)?'policy':'other';
  return {kind,text:{pause:'Its project is paused',window:"Waits for its project's hours",policy:'Its project hands out nothing by itself',other:'Its project lets nothing start'}[kind],why:why.replace(/[.]?$/,'.')};
}
async function bvHeldOpen(t){   // where the pause or the policy is changed: the project's Tools, Runs by itself
  const d=$('board-task-dialog');if(d&&d.open)shut(d);
  await openProject(t.project);if(typeof ptOpen==='function')await ptOpen('automation');
}
/* One status in words, with how long, and how it should look: warn when it waits on you or something went wrong. */
function bvStatus(t){
  const p=t.pickup||{},since=bvMins(p.since||t.updated);
  const open=t.depends&&typeof boardTasks!=='undefined'?t.depends.filter(id=>{const d=boardTasks.get(id);return !d||!['done','cancelled'].includes(d.status)}).length:0;
  if(t.status==='done')return {text:'Finished'+(t.updated?' · '+bvAgo(t.updated):''),kind:'success'};
  if(t.status==='cancelled')return {text:'Cancelled',kind:'neutral'};
  if(t.waits_person)return {text:(t.paused_too?'Paused, and waits for ':'Waits for ')+(typeof pplWho==='function'?pplWho(t.id):'a person'),kind:'neutral'};   // hub 1.259.0 (static/js/people-tasks.js)
  if(t.flow_waits)return {text:t.flow_waits==='approval'?'Waits for your approval in its flow':'Waits for a person in its flow',kind:t.flow_waits==='approval'?'warn':'neutral'};   // hub 1.280.2
  if(t.paused)return {text:'Paused · resume it to go on',kind:'neutral'};
  if(t.not_before&&t.not_before>Date.now()/1000&&typeof laterWhen==='function')return {text:'Not before '+laterWhen(t.not_before),kind:'neutral'};   // hub 1.242.0
  if(t.needs_yes)return {text:'Waits for your yes',kind:'warn'};
  if(t.tools?.state==='needs_ok')return {text:'Needs your OK on tools',kind:'warn'};
  if(typeof boardFolderAsked==='function'&&boardFolderAsked(t))return {text:'Needs your OK on a folder',kind:'warn'};   // 1.323.0
  if(t.plan)return {text:'Plan ready: '+countNoun(t.plan.tasks,'task'),kind:'warn'};   // hub 1.264.0 (static/js/board-plan.js)
  if(t.status==='needs_you'){
    if((t.result||t.review)&&!t.circle?.waits&&!t.cost?.stopped)return {text:'Ready for your review',kind:'warn'};   // 1.323.0: one that stopped at its price is not
    return {text:t.note?'Needs you: '+t.note:'Needs your answer',kind:'warn'};
  }
  if(t.stopped)return {text:bvHeld(t).text,kind:'warn'};
  if(t.kind==='product'){
    const n=Object.values(t.parts||{}).reduce((a,b)=>a+b,0),done=(t.parts||{}).done||0;
    if(t.stage==='breakdown'||!n)return {text:'Being broken into tasks'+(since?' · '+since:''),kind:'info'};
    if(t.stage==='review')return {text:'Its tasks are being reviewed together',kind:'info'};
    return {text:done+' of '+n+' tasks done',kind:'info'};
  }
  if(t.status==='review')return {text:(t.stage==='batch'?'Waiting to be reviewed with its item':'Being reviewed')+(since?' · '+since:''),kind:'info'};
  if(t.status==='underway'){
    if(p.alert==='unclaimed')return {text:'Waiting for a worker · '+since,kind:'warn'};
    if(p.alert==='stalled')return {text:'The agent has gone quiet · last check-in '+(bvAgo(p.heartbeat)||bvAgo(p.since||t.updated)),kind:'warn'};
    if(p.lease==='lost')return {text:'The agent lost its hold on it · '+since,kind:'warn'};
    if(p.alert==='quiet')return {text:'Running, no output for '+bvMins(p.progress||p.since)+' (maybe a long build)',kind:'info'};
    if(p.phase==='dispatched')return {text:'Sent, not taken yet'+(since?' · '+since:''),kind:'info'};   // 1.323.0: it said Running before any computer had it
    return {text:'Running'+(p.taken_by?' on '+(p.computer||p.taken_by):'')+(since?' · '+since:''),kind:'info'};
  }
  if(open)return {text:'Waiting for '+open+' prerequisite'+(open===1?'':'s'),kind:'neutral'};
  if(p.blocking?.length)return {text:'Waiting for '+p.blocking.map(b=>b.title||b.id).join(', '),kind:'neutral'};
  if(p.retry_at&&p.retry_at>Date.now()/1000)return {text:'Trying again at '+new Date(p.retry_at*1000).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'}),kind:'warn'};
  if(p.alert==='unclaimed')return {text:'Waiting for a worker · '+since,kind:'warn'};
  return {text:'Queued'+(since?' · '+since:''),kind:'neutral'};
}
const BV_MARK={success:'✓',warn:'!',danger:'×',info:'•',neutral:'–'};
// UI-06: a status is an icon and words, never colour alone (the icon is hidden from screen readers, which read the words).
function bvChip(text,kind){
  const n=el('span',undefined,'status-chip status-'+(kind||'neutral')),m=el('span',BV_MARK[kind]||'–','status-mark');m.setAttribute('aria-hidden','true');
  n.append(m,el('span',text,'status-text'));
  return n;
}
/* ---- the card: title, project and who has it, one status; the rest only with Card detail Detailed or when it needs attention ---- */
function bvCard(node,t){
  const b=node.classList&&node.classList.contains('board-card')?node:node.querySelector&&node.querySelector('.board-card');
  if(!b||b.dataset.bv)return node;
  b.dataset.bv='1';
  for(const c of [...b.children])if(!c.classList||!c.classList.contains('board-title')){
    c.classList&&c.classList.add('board-extra');
    if(c.classList&&(c.classList.contains('board-pickup-alert')||c.classList.contains('board-note-settings')||c.classList.contains('board-verified-mismatch')))c.classList.add('board-exception');
  }
  const who=[bvProject(t),bvWho(t)].filter(Boolean).join(' · ');
  const s=bvStatus(t),line=el('span',undefined,'board-status-line');line.append(bvChip(s.text,s.kind));
  const marks=typeof baMarks==='function'?baMarks(t):[];   // 1.239.0: Next, a priority, a place of yours (static/js/board-arrange.js)
  for(const [text,kind,why] of marks){const m=el('span',text,'ba-mark ba-mark-'+kind);if(why)m.title=why;line.append(' ',m)}
  const title=b.querySelector('.board-title'),after=title?title.nextSibling:null;
  if(who){const w=el('small',who,'board-who muted');if(typeof pgBefore==='function')pgBefore(w,t.project);b.insertBefore(w,after)}   // 1.295.0: the project's mark
  b.insertBefore(line,after);
  b.setAttribute('aria-label',[t.title,who,s.text,...marks.map(m=>m[0])].filter(Boolean).join('. '));
  // A tick box beside the card (not inside it: a button cannot hold a control), shown while selecting.
  let w=b.parentNode&&b.parentNode.classList&&b.parentNode.classList.contains('board-card-wrap')?b.parentNode:null;
  if(!w){
    w=el('div',undefined,'board-card-wrap');w.setAttribute('role','listitem');w.dataset.id=t.id;b.removeAttribute('role');
    w.append(b);node=w;
  }
  const label=el('label',undefined,'board-select'),box=el('input');box.type='checkbox';box.checked=bvSelected.has(t.id);
  box.setAttribute('aria-label','Select '+t.title);
  box.onchange=()=>{box.checked?bvSelected.add(t.id):bvSelected.delete(t.id);bvLastTick=t.id;bvBulkBar()};
  box.onclick=e=>{if(e&&e.shiftKey)bvRange(t.id,box.checked)};   // comes before the change: 1.239.0
  label.append(box,el('span','Select','board-select-word'));
  w.prepend(label);
  return node;
}
/* ---- the panel: Board or List, and Select ---- */
function bvSetMode(box,mode,save){
  box.classList.toggle('board-as-list',mode==='list');
  box.dataset.view=mode;
  for(const b of box.querySelectorAll('.bv-switch button'))b.setAttribute('aria-pressed',String(b.dataset.mode===mode));
  if(save){if(typeof prefSet==='function')prefSet(BV_VIEW_KEY,mode);else try{localStorage.setItem(BV_VIEW_KEY,mode)}catch(e){}}
}
function bvPanel(box){
  if(!box||box.dataset.bv)return box;
  box.dataset.bv='1';
  const acts=box.querySelector('.panel-heading .actions');
  const sw=el('div',undefined,'bv-switch');sw.setAttribute('role','group');sw.setAttribute('aria-label','Show the tasks as');
  for(const [mode,label] of [['board','Board'],['list','List'],...(typeof btDraw==='function'?[['table','Table']]:[])]){
    const b=el('button',label,'chip');b.type='button';b.dataset.mode=mode;b.onclick=()=>bvSetMode(box,mode,true);sw.append(b);
  }
  const sel=el('button','Select','chip bv-select');sel.type='button';sel.setAttribute('aria-pressed','false');
  sel.onclick=()=>{bvSelecting=!bvSelecting;if(!bvSelecting)bvSelected.clear();box.classList.toggle('board-selecting',bvSelecting);sel.setAttribute('aria-pressed',String(bvSelecting));
    bvLastTick='';for(const c of box.querySelectorAll('.board-select input'))c.checked=bvSelected.has(c.closest('[data-id]')?.dataset.id);bvBulkBar()};
  if(acts)acts.prepend(sw,sel);
  const bar=el('div',undefined,'bv-bulk');bar.id='bv-bulk';bar.hidden=true;bar.setAttribute('role','region');bar.setAttribute('aria-label','Selected tasks');
  const cols=box.querySelector('.board-cols');if(cols)box.insertBefore(bar,cols);else box.append(bar);
  bvSetMode(box,bvMode(),false);
  return box;
}
/* ---- picking many at once (1.239.0) ---- */
// The boxes on show, in the order of the page: a card in a closed fold or behind Show more is not among them.
function bvShown(){return [...document.querySelectorAll('#board-panel .board-select input')].filter(c=>{const f=c.closest('details');return !f||f.open})}
function bvRange(id,on){   // from the box pressed last to this one: all as this one is now
  const all=bvShown(),of=x=>all.findIndex(c=>c.closest('[data-id]')?.dataset.id===x),a=of(bvLastTick),b=of(id);if(a<0||b<0||a===b)return;
  for(const c of all.slice(Math.min(a,b),Math.max(a,b)+1)){c.checked=on;const k=c.closest('[data-id]').dataset.id;on?bvSelected.add(k):bvSelected.delete(k)}
}
// Every task of a column the filter lets through, those folded away too: the bar says how many are ticked.
function bvColumn(k){const rows=boardLast?.columns?.[k]||[];return (typeof bfOn==='function'&&bfOn()?rows.filter(bfFits):rows).map(t=>t.id)}
function bvColumnAll(){   // Select all beside a column's name, while selecting
  for(const col of document.querySelectorAll('#board-panel .board-col')){
    const head=col.querySelector('.board-col-head'),ids=bvSelecting?bvColumn(col.dataset.col):[];let b=head&&head.querySelector('.bv-all');
    if(!ids.length){if(b)b.remove();continue}
    if(!b){b=el('button','','link-button bv-all');b.type='button';head.insertBefore(b,head.querySelector('.board-count'));
      b.onclick=()=>{const now=bvColumn(col.dataset.col),all=now.every(x=>bvSelected.has(x));for(const x of now)all?bvSelected.delete(x):bvSelected.add(x);bvTicks();bvBulkBar()}}
    const text=ids.every(x=>bvSelected.has(x))?'Select none':'Select all',name=text+' in '+(head.firstChild.textContent||'this column');
    if(b.textContent!==text)b.textContent=text;if(b.getAttribute('aria-label')!==name)b.setAttribute('aria-label',name);
  }
}
function bvOut(t){return !!t.handoff&&['underway','review'].includes(t.status)}
/* What a bulk action sets going or stops, for its question: the running tasks a cancel stops (an item's too), the runs Back to To do starts, the
   reviews Review again starts (one for all of an item's tasks when the leader reviews). */
function bvBulkEffect(kind,change){
  const kids=t=>t.kind==='product'?[...boardTasks.values()].filter(k=>k.product===t.id&&!['done','cancelled'].includes(k.status)):[];
  if(kind==='cancel'){const all=new Map();for(const t of change)for(const x of [t,...kids(t)])all.set(x.id,x);return {stop:[...all.values()].filter(bvOut).length,with:all.size-change.length}}
  if(kind==='todo')return {start:change.filter(t=>!t.paused).length,cloud:change.filter(t=>t.cloud?.state==='wait_result').length};   // cloud: hub 1.247.0
  if(kind==='review'){
    const leader=!boardSettingsState?.review||boardSettingsState.review==='leader',sets=new Set();let n=0;
    for(const t of change)if(t.kind==='product')leader?sets.add(t.id):n+=kids(t).filter(k=>k.status==='needs_you'&&k.result).length;else if(leader&&t.product)sets.add(t.product);else n++;
    return {start:boardSettingsState?.review==='off'?0:n+sets.size};
  }
  return {};
}
// What a bulk action would do: which of the ticked tasks change, and which are left out and why. Exported for the node test.
function bvBulkPlan(kind,tasks,priority){
  const change=[],skip=[],items=new Set(tasks.filter(t=>t.kind==='product').map(t=>t.id));
  const answered=t=>t.kind==='product'?[...boardTasks.values()].some(k=>k.product===t.id&&k.status==='needs_you'&&k.result):t.result;
  for(const t of tasks){
    let why='';
    if(['done','cancelled'].includes(t.status))why='finished';
    else if(t.circle?.waits&&['todo','review'].includes(kind))why='it is paused: open it and say how it goes on';   // hub 1.267.0
    else if((kind==='cancel'||(kind==='review'&&t.status==='needs_you'))&&items.has(t.product))why='goes with its item';
    else if(kind==='priority'&&t.priority===priority&&!(t.kind==='product'&&[...boardTasks.values()].some(k=>k.product===t.id&&k.status==='todo'&&k.priority!==priority)))why='has that priority already';
    else if(kind==='todo'&&t.status!=='needs_you')why=t.status==='todo'?'already in To do':'an agent or a reviewer has it: cancel it first';
    else if(kind==='review'&&t.kind!=='product'&&t.status!=='needs_you')why='only a task in Needs you goes back to review';
    else if(kind==='review'&&!answered(t))why='it has no answer to review';
    else if(kind==='group'&&(t.kind!=='task'||t.status!=='todo'||t.handoff))why='only a waiting task joins a task group';
    else if(kind==='group'&&t.needs_yes&&!t.group)why='it waits for your yes first';   // hub 1.258.2: a group goes out in one run
    else if(kind==='pause'&&t.paused&&(!t.waits_person||t.paused_too))why='already paused';
    else if(kind==='resume'&&t.flow_waits)why=t.flow_waits==='approval'?"waits for your approval: press Approve in its flow's run":'waits for a person in its flow';   // hub 1.280.2
    else if(kind==='resume'&&t.waits_person&&!t.paused_too)why="waits for a person: open it to let it go without them";   // hub 1.259.0
    else if(kind==='resume'&&!t.paused)why='not paused';
    if(why)skip.push([t,why]);else change.push(t);
  }
  return {change,skip};
}
// A redraw keeps the cards that did not change (hub 1.231.0), so their ticks are set to what is selected now.
function bvTicks(){for(const c of document.querySelectorAll('#board-panel .board-select input')){const on=bvSelected.has(c.closest('[data-id]')?.dataset.id);if(c.checked!==on)c.checked=on}}
function bvBulkBar(){
  const bar=$('bv-bulk');if(!bar)return;
  for(const id of [...bvSelected]){const t=boardTasks.get(id);if(!t||(typeof bfOn==='function'&&bfOn()&&!bfFits(t)))bvSelected.delete(id)}   // gone from this view, or hidden by the filter: never act on what is not on show
  const tasks=[...bvSelected].map(id=>boardTasks.get(id));
  bar.hidden=!bvSelecting;bvColumnAll();
  if(bar.hidden)return;
  const count=el('strong',tasks.length?tasks.length+' selected':'Tick the cards to act on');
  const act=(label,kind,ask,danger)=>bButton(label,'sm',async()=>{
    if(!tasks.length)throw Error('Tick the cards first.');   // 1.307.0
    let priority=0;
    if(kind==='priority'){
      const p=await askChoice({title:'Set the priority of '+countNoun(tasks.length,'task'),options:BOARD_PRIORITY.map(([v,t])=>({value:v,label:t})),value:'2',yes:'Next'});if(p===null)return;priority=+p;
    }
    const plan=bvBulkPlan(kind,tasks,priority);
    if(!plan.change.length)throw Error('None of the selected tasks can be changed this way: '+[...new Set(plan.skip.map(s=>s[1]))].join('; ')+'.');
    let group='';
    if(kind==='group'){group=await askText({title:'Set task group',label:'Task group name for '+plan.change.length+' task'+(plan.change.length===1?'':'s'),hint:'Leave it empty to take them out of their group.',maxlength:60,yes:'Next'});if(group===null)return;group=group.trim().slice(0,60)}
    const left=plan.skip.length?'\n\nLeft out: '+plan.skip.map(([t,why])=>t.title+' ('+why+')').join('; '):'';
    if(!await askYesNo({text:ask(plan.change.length,group||priority,bvBulkEffect(kind,plan.change),plan.change)+left,yes:kind==='cancel'?'Cancel them':label,...(danger?{danger:true,no:'Keep them'}:{})}))return;
    const failed=[];
    for(const t of plan.change){
      const args=kind==='group'?{group}:kind==='priority'?{priority,...(t.kind==='product'?{with_tasks:true}:{})}:kind==='todo'?{status:'todo',was:{status:t.status}}:kind==='review'?{status:'review'}:kind==='cancel'?{status:'cancelled'}:{paused:kind==='pause'};
      try{await api('board_task_set',{id:t.id,...args});bvSelected.delete(t.id);for(const [k,why] of plan.skip)if(why==='goes with its item'&&k.product===t.id)bvSelected.delete(k.id)}
      catch(e){failed.push(t.title+': '+e.message)}
    }
    notice(failed.length?`${plan.change.length-failed.length} changed; ${failed.length} did not and stay ticked: ${failed.join('; ')}`:`${plan.change.length} changed.`,!!failed.length);
    await boardRefresh();
  });
  const n=k=>k+' task'+(k===1?'':'s');
  const at=document.activeElement,had=at&&bar.contains(at)?at.textContent:'';
  bar.replaceChildren(count,
    act('Set task group','group',(k,g)=>g?`Put ${n(k)} in task group ${g}? One agent then does them together.`:`Take ${n(k)} out of their task group?`),
    act('Pause','pause',k=>`Pause ${n(k)}? Work out now finishes; the rest waits until you resume.`),
    act('Resume','resume',k=>`Resume ${n(k)}?`),
    act('Set priority','priority',(k,p,x,change)=>`Give ${n(k)} the priority ${BOARD_PRIORITY.find(o=>o[0]===String(p))[1]}?`+(change.some(t=>t.kind==='product')?" An item's waiting tasks get it too.":'')),
    act('Back to To do','todo',(k,_,x)=>`Put ${n(k)} back in To do? ${x.start?'That starts '+countNoun(x.start,'new run')+', as agents are free.':'Nothing starts: '+(k===1?'it is':'they are')+' paused.'}`+(x.cloud?` The cloud work of ${n(x.cloud)} may still be going on. The hub no longer waits for its result, and the work is done again, which can use your plan a second time.`:'')),
    act('Review again','review',(k,_,x)=>`Send ${n(k)} back for review? ${x.start?'That starts '+countNoun(x.start,'new review')+'.':'Nobody reviews on this board, so '+(k===1?'it goes':'they go')+' to Done.'}`),
    act('Cancel tasks','cancel',(k,_,x)=>`Cancel ${n(k)}?`+(x.with?` ${countNoun(x.with,'task')} of the chosen items ${x.with===1?'goes':'go'} too.`:'')+(x.stop?` ${countNoun(x.stop,'running task')} ${x.stop===1?'stops':'stop'} now, and what ${x.stop===1?'it':'they'} did so far is not kept.`:(k===1?' It is not running now.':' None of them is running now.')),true),
    ...(typeof roomBulk==='function'&&(typeof portalMay!=='function'||portalMay('board_room_set'))?[bButton('When there is room','sm',async()=>{if(!tasks.length)throw Error('Tick the cards first.');if(await roomBulk(tasks)){bvSelected.clear();await boardRefresh()}})]:[]),   // hub 1.274.0 (static/js/plan-room.js)
    bButton('Clear','sm ghost',()=>{bvSelected.clear();bvLastTick='';for(const c of document.querySelectorAll('#board-panel .board-select input'))c.checked=false;bvBulkBar()}));
  if(had)[...bar.children].find(b=>b.textContent===had)?.focus({preventScroll:true});   // 1.231.0
}
async function bvLoadNames(){
  if(bvNames||bvNamesBusy||(typeof bProjects==='function'&&bProjects().length))return;
  if(typeof portalMay==='function'&&typeof portalWho==='function'&&!portalMay('list_projects',await portalWho()))return;
  bvNamesBusy=true;
  try{bvNames=new Map((await api('list_projects')).map(p=>[p.id,p.name]))}catch(e){}finally{bvNamesBusy=false}
}
/* ---- the task pop-up ---- */
function bvOrder(){return [...document.querySelectorAll('#board-panel .board-list [data-id], #board-panel .board-item-list [data-id], #board-panel .bt-rows [data-id]')].map(n=>n.dataset.id).filter((id,i,a)=>id&&a.indexOf(id)===i)}
function bvSummary(t,acts){
  const s=bvStatus(t),p=t.pickup||{},box=el('section',undefined,'bv-summary');box.setAttribute('aria-label','Summary');
  const part=(h,...nodes)=>{const d=el('div',undefined,'bv-part');d.append(el('h3',h),...nodes);box.append(d)};
  const happened=el('p');happened.append(bvChip(s.text,s.kind));
  if(t.updated&&t.status!=='done')happened.append(' · ',el('span','Last change '+bvAgo(t.updated),'muted small-note'));   // Finished says when by itself
  part('What happened',happened);
  const blocks=[];
  if(t.needs_yes)blocks.push('It waits for your yes before it runs.');
  if(t.tools?.state==='needs_ok')blocks.push('It needs your OK on the tools it asked for.');
  if(typeof boardFolderAsked==='function'&&boardFolderAsked(t))blocks.push('It waits for your OK on a folder outside its own. Press Allow or Decline below.');   // 1.323.0
  if(t.waits_person)blocks.push('It waits for a person to do something first.');if(t.flow_waits)blocks.push(t.flow_waits==='approval'?"It waits for your approval: press Approve in its flow's run.":'It waits for a person in its flow.');else if(t.paused&&(!t.waits_person||t.paused_too))blocks.push('It is paused.');
  const open=(['done','cancelled'].includes(t.status)?[]:t.depends||[]).filter(id=>{const d=boardTasks.get(id);return !d||!['done','cancelled'].includes(d.status)});
  if(open.length)blocks.push('It waits for '+open.length+' prerequisite'+(open.length===1?'':'s')+' to finish.');
  if(p.blocking?.length)blocks.push('It waits for '+p.blocking.map(b=>b.title||b.id).join(', ')+'.');
  if(p.alert==='unclaimed')blocks.push('No worker has taken it yet. Check that a computer with its agent is online and listening.');
  if(p.alert==='stalled')blocks.push('The agent has not checked in for a while.');
  if(p.lease==='lost')blocks.push('The agent lost its hold on the task; the board hands it out again.');
  if(t.status==='needs_you'&&t.note)blocks.push(t.note);
  if(t.stopped)blocks.push(bvHeld(t).why);
  if(t.not_before&&t.not_before>Date.now()/1000&&typeof laterWhen==='function')blocks.push('It does not go out before '+laterWhen(t.not_before)+'.');   // 1.307.0
  if(p.retry_reason)blocks.push('The last try ended: '+p.retry_reason+'.');
  if(['done','cancelled'].includes(t.status))blocks.length=0;   // 1.312.6: it is over, so nothing holds it, whatever pause or date it still has
  part('What is blocking it',blocks.length?el('ul',undefined,'bv-list'):el('p','Nothing is blocking it.','muted'));
  if(blocks.length)box.lastChild.lastChild.append(...blocks.map(x=>el('li',x)));
  if(p.heartbeat||p.progress){   // a quiet agent may still be alive: say both apart
    box.lastChild.append(el('p',[p.heartbeat&&'Last check-in '+bvAgo(p.heartbeat),p.progress?'last output '+bvAgo(p.progress):'no output yet'].filter(Boolean).join(' · '),'muted small-note'));
  }
  if(typeof uxBlockerBlock==='function'){const ux=uxBlockerBlock(t);if(ux){if(t.stopped&&typeof openProject==='function'&&(typeof portalMay!=='function'||portalMay('control_get')))ux.append(bButton('Open Runs by itself','sm',()=>bvHeldOpen(t)));part('Next step',ux)}}   // 1.206.0 (UX-19): the same explanation as Home (static/js/blockers.js)
  const names=[...acts.querySelectorAll('button')].map(b=>b.textContent).filter(x=>x&&!['Close','Previous','Next','Check again'].includes(x));
  const kids=t.kind==='product'&&!!(t.tasks?t.tasks.length:Object.keys(t.parts||{}).length),reply=t.status==='cancelled'?'.':kids?'. To reply to an agent, open one of its tasks.':', or reply to the agent.';   // 1.258.1: as the end of the window says it
  part('What you can do',el('p',names.length?'Use '+names.slice(0,4).join(', ')+(names.length>4?' and more':'')+' below'+reply:'Nothing to do now. Close this or check again later.','muted'));
  return box;
}
function bvEnhance(id,read){   // read (1.258.1): the task as boardOpen just read it. The board may not have loaded it: a link, a reload, a finished one
  const d=$('board-task-dialog'),body=$('board-task-body'),acts=$('board-task-actions');
  if(!d||!body||!acts)return;
  const t={id,status:'',...boardTasks.get(id),...read};
  body.prepend(bvSummary(t,acts));bvDrawn=read?{id,read}:null;
  // The history folds: it is there when wanted and does not push the actions down.
  for(const h of [...body.querySelectorAll('h3')]){
    if(h.textContent!=='History')continue;
    const list=h.nextElementSibling;if(!list||!list.classList.contains('board-events'))continue;
    const f=el('details',undefined,'bv-history');f.append(el('summary','History ('+list.children.length+')'));
    h.replaceWith(f);f.append(list);
  }
  const order=(typeof currentView==='undefined'||currentView==='board')&&!(typeof nxOn==='function'&&nxOn())?bvOrder():[],i=order.indexOf(id),close=[...acts.children].find(b=>b.textContent==='Close')||null;
  if(!['done','cancelled'].includes(t.status))acts.insertBefore(bButton('Check again','sm ghost',()=>boardOpen(id)),acts.firstChild);
  if(i>=0&&order.length>1){
    const prev=bButton('Previous','sm ghost',()=>boardOpen(order[i-1])),next=bButton('Next','sm ghost',()=>boardOpen(order[i+1]));
    prev.disabled=i===0;next.disabled=i===order.length-1;
    prev.setAttribute('aria-label','Previous task');next.setAttribute('aria-label','Next task');
    acts.insertBefore(prev,close);acts.insertBefore(next,close);
  }
  d.classList.add('bv-inspector');
}
/* An open task keeps up with the board (hub 1.323.0): its summary said "No computer has taken it yet" for as long as it stood open. After each look of the board the summary is
   written anew from the task's card, when it says something else. Once the work moved on (taken up, in review, finished) the whole task is read again, but never under somebody
   who types in it, has its menu or a question open, or has marked text in it. */
let bvDrawn=null;   // the task the pop-up shows, as it was read
function bvInUse(d){
  const at=document.activeElement,sel=typeof getSelection==='function'?getSelection():null,menu=$('board-task-more-menu');
  return !!(typeof boardToolsOpen!=='undefined'&&boardToolsOpen||at&&d.contains(at)&&/^(input|textarea|select)$/i.test(at.tagName||'')||menu&&!menu.hidden||d.querySelector('[aria-busy="true"]')
    ||sel&&!sel.isCollapsed&&sel.anchorNode&&d.contains(sel.anchorNode)||document.querySelector('dialog.ask-dialog[open]'));
}
function bvKeepUp(){
  const d=$('board-task-dialog'),was=bvDrawn,card=was&&boardTasks.get(was.id),old=d&&d.open&&!d._closing&&boardWanted===(was&&was.id)?$('board-task-body').querySelector('.bv-summary'):null;
  if(!card||!old)return;
  const moved=k=>String(card[k]||'')!==String(was.read[k]||'');
  if(['status','stage','handoff'].some(moved)){
    const seq=boardOpenSeq;   // a button's own redraw, on its way now, comes first
    setTimeout(()=>{if(seq===boardOpenSeq&&bvDrawn===was&&d.open&&!d._closing&&!bvInUse(d))boardOpen(was.id,{again:true,still:true}).catch(()=>{})},700);
  }
  const at=document.activeElement,sel=typeof getSelection==='function'?getSelection():null;
  if(at&&old.contains(at)||sel&&!sel.isCollapsed&&sel.anchorNode&&old.contains(sel.anchorNode))return;
  const now=bvSummary({...was.read,...card},$('board-task-actions'));
  if(boardSig(now)!==boardSig(old))old.replaceWith(now);
}
// The full detail could not be read: open with what the board already holds, and a Retry.
function bvFallback(id,err){
  const d=boardDialog(),t=(typeof boardTasks!=='undefined'&&boardTasks.get(id))||{id,title:'Task',status:''};
  $('board-task-title').textContent=t.title||'Task';
  const meta=$('board-task-meta');meta.replaceChildren();
  const s=bvStatus(t);meta.append(bvChip(s.text,s.kind));
  const body=$('board-task-body');body.replaceChildren();
  if(t.note)body.append(el('p',t.note,'note'));
  const msg=el('div',undefined,'bv-partial');msg.setAttribute('role','alert');
  msg.append(el('p','The rest of this task could not load'+(err&&err.message?': '+err.message.replace(/([^.!?])$/,'$1.'):'.')+' What is shown is from the board.'),bButton('Retry','sm',()=>boardOpen(id)));
  body.append(msg);
  const acts=$('board-task-actions');acts.replaceChildren();
  const close=el('button','Close','sm');close.type='button';close.onclick=()=>shut(d);acts.append(close);
  d.classList.add('bv-inspector');
  (typeof boardShow==='function'?boardShow:openDialog)(d);   // 1.213.0: beside the board where a task opens there
}
{
  const wrap=(name,fn)=>{const f=window[name];if(typeof f==='function')window[name]=fn(f)};
  wrap('boardPanel',f=>function(...a){return bvPanel(f.apply(this,a))});
  wrap('boardCard',f=>function(t,...a){const n=f.call(this,t,...a);try{return bvCard(n,t)}catch(e){return n}});
  wrap('boardRefresh',f=>async function(...a){bvLoadNames();const r=await f.apply(this,a);try{bvTicks();bvBulkBar();bvKeepUp()}catch(e){}return r});   // project names show from the next refresh
  wrap('boardOpen',f=>async function(id,...a){
    let r;
    try{r=await f.call(this,id,...a)}catch(e){
      if(/^No such board task/.test(e&&e.message||'')&&!(typeof boardTasks!=='undefined'&&boardTasks.get(id)))throw e;   // gone, and the board has nothing of it to show: whoever asked says so (static/js/route.js)
      if(a[0]?.still)return false;   // 1.323.0: nobody asked for this read, so what stands there stays
      bvFallback(id,e);return;
    }
    if(r===false)return r;   // 1.231.0: another task was asked for meanwhile, nothing was drawn
    try{bvEnhance(id,r)}catch(e){}
    return r;
  });
}
