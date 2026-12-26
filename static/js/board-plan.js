/* Look at the plan first (hub 1.264.0; hubstore/board_plans.py, docs/agent-board.md section 6): the page that shows the leader's plan for an item before any of its
   tasks reaches the board. You change it, start it, ask for a new one or cancel the item. Address #decision/plan:<item>, one page whatever version the plan has.
   Every change is kept on the hub by itself: a press at once, typing after a short pause. Each save names the version it was made on, so another screen's changes are
   never written over: this page then says so, keeps what you typed in view and offers the newer plan. Loaded after board.js; approvals.js opens it for the key plan:.
   Every top-level name here starts with boardPlan. Nothing here uses innerHTML. */
const boardPlan={dialog:null,id:'',view:null,tasks:[],note:'',moved:false,dirty:false,timer:0,chain:Promise.resolve(),undo:null,open:new Set(),lost:false,edit:false,wait:700};
function boardPlanMay(){return typeof portalMay!=='function'||portalMay('board_plan_save')}
function boardPlanId(key){return String(key||'').replace(/^plan:/,'').replace(/\.\d+$/,'')}
function boardPlanHash(){const d=boardPlan.dialog;return d&&d.open&&boardPlan.id?'#decision/'+encodeURIComponent('plan:'+boardPlan.id):''}
function boardPlanMoney(x){return typeof fmtMoney==='function'?fmtMoney(x):'$'+x.toFixed(2)}
/* ---- what the plan says (pure) ---- */
const boardPlanAlive=tasks=>tasks.filter(t=>!t.dropped);
function boardPlanCost(tasks,cost){   // about what the whole would use, only when every size in it is known
  const alive=boardPlanAlive(tasks);if(!alive.length||!alive.every(t=>cost[t.size]>0))return null;
  return alive.reduce((n,t)=>n+cost[t.size],0);
}
function boardPlanFacts(t,v){
  const bits=[t.size==='big'?'Big':'Small',t.priority===1?'first':t.priority===3?'later':'',v.would[t.size]?'likely '+v.would[t.size]:'nobody can take it now',v.cost[t.size]?'about '+boardPlanMoney(v.cost[t.size]):'',
    t.group?'with the group '+t.group+', one agent together':'',t.by?'changed by you':''];
  return bits.filter(Boolean).join(' · ');
}
function boardPlanWaits(t,tasks){
  const names=t.depends.map(d=>tasks.find(x=>x.id===d)).filter(x=>x&&!x.dropped).map(x=>x.title||'the task without a title');
  return names.length?'Waits for: '+names.join(', '):'Waits for nothing in this plan';
}
/* b into a: a keeps its place, gets b's words and what b waited for, and what waited for b now waits for a. b stays in the list as dropped, so Undo and Put back work. */
function boardPlanJoin(tasks,a,b){
  const x=tasks.find(t=>t.id===a),y=tasks.find(t=>t.id===b);
  x.title=(x.title+' and '+y.title).slice(0,200);x.detail=[x.detail,y.title+(y.detail?':\n'+y.detail:'')].filter(Boolean).join('\n\n');
  if(y.size==='big')x.size='big';x.priority=Math.min(x.priority,y.priority);
  x.depends=[...new Set([...x.depends,...y.depends])].filter(d=>d!==a&&d!==b);x.joined=[...(x.joined||[]),b];
  for(const t of tasks)if(t!==x&&t!==y)t.depends=[...new Set(t.depends.map(d=>d===b?a:d))];
  y.dropped=true;y.depends=[];y.note='Joined into: '+x.title.slice(0,150);
}
/* ---- keeping changes ---- */
function boardPlanSay(text,quiet){const s=$('board-plan-status'),live=$('board-plan-live');if(s)s.textContent=text;if(live&&!quiet)live.textContent=text}   // live stays in the page while the rest is drawn again, so a screen reader hears it
function boardPlanTyped(){boardPlan.dirty=true;boardPlan.undo=null;const u=$('board-plan-undo');if(u)u.hidden=true;clearTimeout(boardPlan.timer);boardPlanSay('Not saved yet',true);boardPlan.timer=setTimeout(()=>boardPlanFlush().catch(()=>{}),boardPlan.wait)}
function boardPlanTake(v){   // the hub's answer: its version counts from now on, and what was typed meanwhile stays
  boardPlan.view=v;const by=new Map(v.tasks.map(t=>[t.id,t]));
  for(const t of boardPlan.tasks){const n=by.get(t.id);if(n){t.by=n.by;delete t.joined}}
}
async function boardPlanPut(){
  const S=boardPlan,id=S.id;S.dirty=false;clearTimeout(S.timer);boardPlanSay('Saving…',true);
  let v;
  try{v=await api('board_plan_save',{id,version:S.view.version,tasks:S.tasks.map(({folders,by,...t})=>t),note:S.note,moved:S.moved})}
  catch(e){
    if(S.id!==id)throw e;
    if(/^Conflict:|was started already|making a new plan|No plan waits/.test(e.message)){S.lost=true;boardPlanDraw()}
    S.dirty=true;boardPlanSay('Not saved: '+e.message);throw e;
  }
  if(S.id===id){boardPlanTake(v);if(!S.dirty)boardPlanSay('Saved',true)}
}
function boardPlanQueue(fn){const go=boardPlan.chain.then(fn);boardPlan.chain=go.catch(()=>{});return go}
function boardPlanFlush(){return boardPlanQueue(async()=>{if(boardPlan.dirty&&!boardPlan.lost)await boardPlanPut()})}
/* One press: what was typed goes first, then the change. When the hub refuses it (two tasks that would wait for each other), it is taken back. */
function boardPlanDo(what,change,focus){
  return boardPlanQueue(async()=>{
    const S=boardPlan,id=S.id;if(S.lost)throw Error('Load the newer plan first.');
    if(S.dirty)await boardPlanPut();
    if(S.id!==id)return;
    const was={tasks:boardPlanCopy(S.tasks),moved:S.moved,what};
    change(S.tasks);boardPlanDraw(focus);
    try{await boardPlanPut()}
    catch(e){if(S.id===id&&!S.lost){S.tasks=was.tasks;S.moved=was.moved;S.dirty=false;boardPlanDraw(focus);boardPlanSay('Not changed: '+e.message)}throw e}
    if(S.id!==id)return;
    S.undo=S.dirty?null:was;boardPlanDraw(focus);boardPlanSay(what);
  });
}
function boardPlanCopy(x){return JSON.parse(JSON.stringify(x))}
/* ---- drawing ---- */
function boardPlanTask(t,i){
  const S=boardPlan,v=S.view,alive=boardPlanAlive(S.tasks),n=alive.indexOf(t),name=t.title||'Task '+(i+1),li=el('li',undefined,'board-plan-task'+(t.dropped?' is-dropped':''));
  li.dataset.id=t.id;
  const btn=(text,act,fn,label)=>{const b=bButton(text,'sm ghost',fn);b.dataset.act=t.id+':'+act;b.setAttribute('aria-label',(label||text)+': '+name.slice(0,80));return b};
  if(t.dropped){
    li.append(el('p',name,'board-plan-name'),el('small',t.note&&t.note.startsWith('Joined into')?t.note:'Dropped. What waited for it now waits for what it waited for.','muted'));
    if(S.edit)li.append(' ',btn('Put back','back',()=>boardPlanDo('Put back: '+name,all=>{const x=all.find(y=>y.id===t.id);x.dropped=false;if(x.note.startsWith('Joined into'))x.note=''},t.id+':drop')));
    return li;
  }
  const det=el('details'),sum=el('summary');det.open=S.open.has(t.id);det.ontoggle=()=>{det.open?S.open.add(t.id):S.open.delete(t.id)};
  sum.append(el('strong',(n+1)+'. '+name,'board-plan-name'),el('small',boardPlanFacts(t,v),'muted'),el('small',boardPlanWaits(t,S.tasks),'muted'));if(t.note)sum.append(el('small','Your note: '+t.note,'board-plan-note'));
  det.append(sum);
  if(!S.edit){det.append(bPre(t.detail||'No more words.'));if(t.folders?.length)det.append(el('small','Needs these folders too: '+t.folders.join(', '),'muted'));li.append(det);return li}
  const title=bInput(t.title,'What the task is',200),words=bArea(t.detail,'What the agent should do',8000),note=bArea(t.note,'For the leader, when you ask for a new plan',2000),size=bSelect([['small','Small'],['big','Big']],t.size);
  words.rows=6;note.rows=2;title.spellcheck=words.spellcheck=note.spellcheck=true;
  title.oninput=()=>{t.title=title.value;boardPlanTyped()};words.oninput=()=>{t.detail=words.value;boardPlanTyped()};note.oninput=()=>{t.note=note.value;boardPlanTyped()};
  size.dataset.act=t.id+':size';size.onchange=run(()=>{const to=size.value;return boardPlanDo('Size changed',all=>{all.find(y=>y.id===t.id).size=to},t.id+':size')});
  const others=alive.filter(x=>x!==t),waits=el('fieldset',undefined,'board-plan-waits');waits.append(el('legend','Waits for'));
  if(!others.length)waits.append(el('p','There is no other task to wait for.','muted small-note'));
  for(const o of others){
    const [l,c]=bCheck(o.title||'Task without a title',t.depends.includes(o.id));c.dataset.act=t.id+':w:'+o.id;
    c.onchange=run(()=>{const on=c.checked;return boardPlanDo(on?`${name} now waits for ${o.title}`:`${name} no longer waits for ${o.title}`,all=>{const x=all.find(y=>y.id===t.id);x.depends=on?[...x.depends,o.id]:x.depends.filter(d=>d!==o.id)},t.id+':w:'+o.id)});
    waits.append(l);
  }
  det.append(bField('Title',title),bField('Words for the agent',words),bField('Size',size),waits);
  if(t.folders?.length)det.append(el('small','Needs these folders too: '+t.folders.join(', '),'muted'));
  det.append(bField('Your note on it (only for a new plan)',note));
  if(others.length){
    const pick=bSelect([['','Choose a task'],...others.map(o=>[o.id,o.title])],''),row=el('div',undefined,'actions start');
    row.append(bField('Join another task into this one',pick),btn('Join','join',()=>{if(!pick.value)throw Error('Choose the task to join first.');const b=pick.value;return boardPlanDo('Joined',all=>boardPlanJoin(all,t.id,b),t.id+':join')}));det.append(row);
  }
  const acts=el('div',undefined,'actions start board-plan-acts'),move=(d,word)=>{
    const b=btn(d<0?'Up':'Down',d<0?'up':'down',()=>boardPlanDo(`${name} is now ${n+1+d} of ${alive.length}`,all=>{const a=all.findIndex(y=>y.id===t.id),z=all.findIndex(y=>y.id===alive[n+d].id),[x]=all.splice(a,1);all.splice(z,0,x);S.moved=true},t.id+':'+(d<0?'up':'down')),word);
    b.disabled=n+d<0||n+d>=alive.length;return b};
  acts.append(move(-1,'Move up'),move(1,'Move down'),btn('Drop','drop',()=>boardPlanDo('Dropped: '+name,all=>{all.find(y=>y.id===t.id).dropped=true},t.id+':back')));
  li.append(det,acts);return li;
}
function boardPlanNew(){return 'n'+Math.random().toString(36).slice(2,10).replace(/[^a-z0-9]/g,'')+'0'}
function boardPlanDraw(focus){
  const S=boardPlan,d=S.dialog,v=S.view;if(!d||!v)return;
  const at=document.activeElement,held=focus||(at&&at.dataset&&d.contains&&d.contains(at)?at.dataset.act:'')||'',top=d.querySelector&&d.querySelector('.dialog-body')?.scrollTop||0;
  const alive=boardPlanAlive(S.tasks),head=el('div',undefined,'dialog-head'),h=el('h2','Plan: '+v.title);h.id='board-plan-title';
  const total=boardPlanCost(S.tasks,v.cost);
  head.append(h,el('p',[countNoun(alive.length,'task'),v.project_name||'No project',v.who?'planned by '+v.who:'',total?'together about '+boardPlanMoney(total):''].filter(Boolean).join(' · '),'muted'));
  const body=el('div',undefined,'dialog-body board-plan-body');
  if(S.lost){
    const p=el('div',undefined,'note');p.setAttribute('role','alert');p.append(el('p','This plan was changed or started on another screen, so your last change is not saved. It still stands below: copy what you need, then load the newer one.'),bButton('Load the newer plan','sm primary',()=>boardPlanOpen(S.id)));body.append(p);
  }
  if(v.said)body.append(el('p','About the new plan you asked for: '+v.said+(/[.!?]$/.test(v.said)?'':'.')+' Below is the one you had.','note'));
  body.append(el('p',S.edit?'Nothing goes to an agent before you press Start. Change what you like: it is saved by itself.':'Only an owner of the hub can change or start it.','small-note'));
  if(v.detail){const w=el('details');w.append(el('summary','What was asked for'),bPre(v.detail));body.append(w)}
  const list=el('ol',undefined,'board-plan-list');list.setAttribute('aria-label','Tasks of the plan, in their order');
  S.tasks.forEach((t,i)=>list.append(boardPlanTask(t,i)));body.append(list);
  if(!alive.length)body.append(el('p','Every task is dropped. Put one back or add one, or cancel the item.','note'));
  const bar=el('div',undefined,'actions start'),status=el('span','','small-note muted');status.id='board-plan-status';status.setAttribute('aria-hidden','true');
  if(S.edit){
    const add=bButton('Add a task','sm',()=>{const id=boardPlanNew();return boardPlanQueue(async()=>{
      if(S.lost)throw Error('Load the newer plan first.');if(boardPlanAlive(S.tasks).length>=v.max_tasks)throw Error(`A plan has at most ${v.max_tasks} tasks.`);
      if(S.dirty)await boardPlanPut();S.tasks.push({id,title:'New task',detail:'',size:'small',priority:2,depends:[],group:'',dropped:false,note:'',by:'you',folders:[]});S.open.add(id);await boardPlanPut();S.undo=null;boardPlanDraw(id+':title');boardPlanSay('Added at the end: give it a title and its words')})});
    add.dataset.act='add';const undo=bButton('Undo','sm ghost',()=>{const u=S.undo;if(!u)return;return boardPlanDo('Undone: '+u.what,()=>{S.tasks=u.tasks;S.moved=u.moved},'add')});undo.id='board-plan-undo';undo.hidden=!S.undo;bar.append(add,undo);
  }
  bar.append(status);body.append(bar);
  if(S.edit){const all=bArea(S.note,'For example: split off the tests, and leave the old page alone',4000);all.rows=3;all.spellcheck=true;all.oninput=()=>{S.note=all.value;boardPlanTyped()};body.append(bField('Your note on the whole plan (only for a new plan)',all))}
  const acts=el('div',undefined,'actions');
  if(S.edit&&!S.lost){
    const start=bButton(alive.length===1?'Start with 1 task':`Start with ${alive.length} tasks`,'primary',boardPlanStart);start.disabled=!alive.length;
    acts.append(start,bButton('Ask for a new plan','',boardPlanAgain),bButton('Cancel the item','danger-ghost',boardPlanCancel));
  }
  acts.append(bButton('Open the item','ghost',async()=>{await boardPlanFlush();const id=S.id;boardPlanAway();await boardOpen(id)}),bButton('Close','ghost',()=>shut(d)));
  for(const n of [...d.children])if(n.id!=='board-plan-live')n.remove();
  if(!d.children.length){const live=el('div','','sr-only');live.id='board-plan-live';live.setAttribute('role','status');live.setAttribute('aria-live','polite');d.append(live)}
  d.append(head,body,acts);body.scrollTop=top;
  if(held){
    const nodes=[...d.querySelectorAll('[data-act]')],[id,act]=held.split(':');
    let to=act==='title'?[...d.querySelectorAll('[data-id]')].find(n=>n.dataset.id===id)?.querySelector('input'):nodes.find(n=>n.dataset.act===held&&!n.disabled);
    if(!to&&(act==='up'||act==='down'))to=nodes.find(n=>n.dataset.act===id+':'+(act==='up'?'down':'up')&&!n.disabled);   // it reached the end: the focus stays on the task
    if(!to)to=nodes.find(n=>n.dataset.act.startsWith(id+':')&&!n.disabled);
    if(to){to.focus();if(act==='title'&&to.select)to.select()}
  }
}
/* ---- opening it, and what you decide ---- */
function boardPlanAway(){const d=boardPlan.dialog;if(d&&d.open){d._closing=false;d.close()}}
async function boardPlanOpen(key){
  const S=boardPlan,id=boardPlanId(key);if(!id)return;
  if(S.id===id&&S.dirty&&!S.lost)await boardPlanFlush();
  let v;
  try{v=await api('board_plan_get',{id})}
  catch(e){   // started, cancelled or being made again: the item itself says how it stands
    if(S.id===id)boardPlanAway();
    if(!/started already|making a new plan|No plan waits/.test(e.message)||typeof boardOpen!=='function')throw e;
    notice(e.message+'.');await boardOpen(id);return;
  }
  if(!S.dialog){
    const d=S.dialog=el('dialog',undefined,'wide decision-dialog board-plan-dialog');d.id='board-plan-dialog';d.setAttribute('aria-labelledby','board-plan-title');
    d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});
    d.addEventListener('close',()=>{const n=S.dirty&&!S.lost;Promise.resolve(n?boardPlanFlush():0).catch(e=>notice('Your last change to the plan was not saved: '+e.message,true)).then(()=>{if(!d.open){S.id='';d.replaceChildren()}});if(typeof routeWrite==='function')routeWrite()});
    document.body.append(d);
  }
  if(S.id!==id)S.open.clear();
  Object.assign(S,{id,view:v,tasks:boardPlanCopy(v.tasks),note:v.note,moved:v.moved,dirty:false,undo:null,lost:false,edit:boardPlanMay()});clearTimeout(S.timer);
  boardPlanDraw();if(!S.dialog.open)openDialog(S.dialog);
  if(typeof routeWrite==='function')routeWrite();
}
async function boardPlanDone(words){
  boardPlan.dirty=false;notice(words);boardPlanAway();
  if(typeof approvalsLoad==='function')await approvalsLoad().catch(()=>{});
  if(typeof currentView!=='undefined'&&currentView==='home'&&typeof homeRefresh==='function')await homeRefresh();else if(typeof boardRefresh==='function')await boardRefresh();
}
async function boardPlanStart(){
  const S=boardPlan;await boardPlanFlush();if(S.lost)return;
  const got=await api('board_plan_start',{id:S.id,version:S.view.version});
  await boardPlanDone(`Started: ${countNoun(got.tasks,'task')} on the board.`);
}
function boardPlanNth(n){return n+(n%100>10&&n%100<14?'th':['th','st','nd','rd'][n%10]||'th')}
async function boardPlanAgain(){
  const S=boardPlan;await boardPlanFlush();if(S.lost)return;
  if(!S.note.trim()&&!S.moved&&!S.tasks.some(t=>t.note||t.dropped||t.by))throw Error('Write a note on the plan or on one of its tasks first, so the leader knows what to change.');
  if(!await askYesNo({title:'Ask for a new plan?',text:`The leader gets this plan with your changes and notes, and makes a new one. That is one more planning run, the ${boardPlanNth(S.view.rounds+1)} for this item. The new plan waits for you as this one does, and this one stays if none comes.`,yes:'Ask again'}))return;
  await api('board_plan_again',{id:S.id,version:S.view.version});await boardPlanDone('Asked. The new plan comes to Needs you.');
}
async function boardPlanCancel(){
  const S=boardPlan;if(!await askYesNo({title:'Cancel this item?',text:'None of the plan goes on the board. Back to To do on the item starts it over.',yes:'Cancel item',no:'Keep it',danger:true}))return;
  await api('board_task_set',{id:S.id,status:'cancelled'});await boardPlanDone('Cancelled.');
}
/* ---- on the board, in Approvals and in the settings ---- */
function boardPlanWords(t){return t&&t.plan?`Plan ready: ${countNoun(t.plan.tasks,'task')}`:''}
function boardPlanButton(id,cls){return bButton('Look at the plan',cls||'sm primary',()=>boardPlanOpen(id))}
/* The Add box's tick. get() goes with the item. */
function boardPlanTick(){
  const [l,c]=bCheck('Look at the plan first: its tasks wait until you start them',false);
  return {box:l,get:()=>c.checked?{plan_first:true}:{},put:on=>{c.checked=!!on},tick:c};
}
/* The board's setting, saved with the others: {box, save()}. null when it cannot be read. */
async function boardPlanSetting(edit){
  if(typeof portalMay==='function'&&!portalMay('board_plan_settings'))return null;
  const s=await api('board_plan_settings').catch(()=>null);if(!s)return null;
  const words={never:'Never',big:'Big items',always:'Always'},pick=bSelect(s.choices.map(k=>[k,words[k]||k]),s.mode),num=bNum(s.more_than,...s.range),numL=bField('Big means more than this many tasks',num),pair=el('div',undefined,'field-pair');
  const show=()=>{numL.hidden=pick.value!=='big'};pick.onchange=show;show();pick.disabled=num.disabled=!edit;pair.append(bField('Look at the plan first',pick),numL);
  const box=el('div',undefined,'board-plan-setting');box.append(el('h3','Look at the plan first'),el('p','The leader\'s list of tasks for an item waits for you before any of it goes to an agent. You can also tick it for one item in Add. Work that you or somebody said yes to already goes on without it.','muted small-note'),pair);
  return {box,save:async()=>{
    const a={};if(pick.value!==s.mode)a.mode=pick.value;if(pick.value==='big'&&+num.value!==s.more_than)a.more_than=+num.value;
    if(Object.keys(a).length)await api('board_plan_settings_set',a)}};
}
if(typeof document!=='undefined'&&document.addEventListener)document.addEventListener('visibilitychange',()=>{if(document.hidden&&boardPlan.dirty)boardPlanFlush().catch(()=>{})});
