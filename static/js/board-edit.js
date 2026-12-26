/* Change a task where you see it (hub 1.239.0; docs/agent-board.md, "Change a task"). Loaded after board.js and before task-panel.js; board.js
   puts Edit in the task's pop-up and calls beOpen, board-arrange.js calls bePriority from a card's menu.
   - Edit shows the title, the detail, the size, the priority and what it waits for as boxes in the same pop-up. Save sends only what you
     changed, with those fields as you read them (was), so the hub refuses the save when someone else, or the leader, changed one meanwhile:
     then both texts show, and you pick. What you typed and did not save comes back when you open Edit again, for this visit.
   - While its work is out, the run keeps what it was given; the form says so and offers Save and restart, which asks the existing question.
   - An item's priority can go to its tasks that still wait in To do.
   Every top-level name here starts with be. Nothing here uses innerHTML. */
const BE_OPEN=['todo','underway','review','needs_you'],BE_NAMES={title:'Title',detail:'Detail',size:'Size',priority:'Priority',depends:'Waits for'};
const beDrafts=typeof wdStore==='function'?wdStore('edit'):new Map();   // task id -> {base, values}: typed and not saved; 1.305.0: through a reload too (static/js/drafts.js)
function beOut(t){return !!t.handoff&&['underway','review'].includes(t.status)}
function beKids(t){return [...boardTasks.values()].filter(k=>k.product===t.id&&k.status==='todo')}
function beWaiting(t){return t.kind!=='product'?0:t.tasks?t.tasks.filter(k=>k.status==='todo').length:(t.parts||{}).todo||0}
function beFields(t){return {title:t.title||'',detail:(t.detail||'').replace(/\r\n?/g,'\n'),size:t.size||'small',priority:t.priority||2,depends:[...(t.depends||[])].sort()}}
function beSame(a,b){return JSON.stringify(a)===JSON.stringify(b)}
function beText(k,v){
  if(k==='priority')return BOARD_PRIORITY.find(p=>p[0]===String(v))?.[1]||String(v);
  if(k==='size')return v==='big'?'Big':'Small';
  if(k==='depends')return v.length?v.map(id=>boardTasks.get(id)?.title||'A task outside this view').join('\n'):'Nothing';
  return v||'(empty)';
}
// What the form may ask about: an item that has its tasks no longer waits for anything itself, and an item has no size.
function beAsks(t){const split=t.kind==='product'&&(t.tasks?t.tasks.length:Object.keys(t.parts||{}).length);return ['title','detail',...(t.kind==='task'?['size']:[]),'priority',...(split?[]:['depends'])]}
/* The tasks it may wait for, as boxes to tick: nothing finished, not itself, its own item or its own tasks. */
function beWaits(t,value,from,label='Waits for'){   // from (1.307.0): the tasks to choose from, for Add to the board and, with a label of its own, Give someone a task
  const list=el('div',undefined,'be-waits'),box=el('div'),boxes=[];list.setAttribute('role','group');list.setAttribute('aria-label',label);
  const rows=(from||[...boardTasks.values()]).filter(x=>x.id!==t.id&&x.id!==t.product&&x.product!==t.id&&(value.includes(x.id)||!['done','cancelled'].includes(x.status)));
  for(const id of value)if(!boardTasks.has(id)&&!rows.some(x=>x.id===id))rows.push({id,title:'A task outside this view',status:''});
  rows.sort((a,b)=>value.includes(b.id)-value.includes(a.id)||(b.product===t.product)-(a.product===t.product)||a.title.localeCompare(b.title));
  for(const x of rows){const [l,i]=bCheck(x.title,value.includes(x.id));i._task=x.id;l.classList.add('be-wait');if(x.status)l.append(el('small',' '+(BOARD_COLS.find(c=>c[0]===x.status)?.[1]||''),'muted'));boxes.push(i);list.append(l)}
  if(!rows.length)list.append(el('p','No other open task on the board.','muted small-note'));
  if(rows.length>8){
    const find=bInput('','Find a task',100,'search');find.setAttribute('aria-label','Find a task to wait for');
    find.addEventListener('input',()=>{const q=find.value.trim().toLowerCase();for(const i of boxes)i.parentNode.hidden=!!q&&!i.checked&&!i.parentNode.textContent.toLowerCase().includes(q)});
    box.append(find);
  }
  box.append(list);
  return {box,get:()=>boxes.filter(i=>i.checked).map(i=>i._task).sort(),set:v=>{for(const i of boxes)i.checked=v.includes(i._task)}};
}
/* after() draws the task again, as board.js does after its own actions. */
function beOpen(t,after){
  if(typeof tpKeep==='function')tpKeep();   // a reply being written comes back with the task
  boardToolsOpen=true;   // a refresh leaves the form alone
  const body=$('board-task-body'),acts=$('board-task-actions'),asks=beAsks(t),draft=beDrafts.get(t.id),form=el('div',undefined,'board-tools-edit be-form'),out=beOut(t),item=t.kind==='product';
  let base=draft?draft.base:beFields(t);
  const start=draft?draft.values:base,wait=beWaiting(t),prio=bSelect(BOARD_PRIORITY,String(start.priority));
  const title=bInput(start.title,'',200),detail=bArea(start.detail,'What it is for, what done looks like',8000);detail.rows=8;
  const size=bSelect([['small','Small: a worker can do it'],['big','Big: for the supervisor']],start.size),waits=beWaits(t,start.depends);
  const [alsoL,also]=bCheck('Also '+(wait===1?'its waiting task':'its '+wait+' waiting tasks'),true);alsoL.hidden=!wait;
  const set={title:v=>{title.value=v},detail:v=>{detail.value=v},size:v=>{size.value=v},priority:v=>{prio.value=String(v)},depends:v=>waits.set(v)};
  const get={title:()=>title.value,detail:()=>detail.value,size:()=>size.value,priority:()=>+prio.value,depends:()=>waits.get()};
  const values=()=>Object.fromEntries(Object.keys(BE_NAMES).map(k=>[k,asks.includes(k)?get[k]():base[k]])),mine=k=>!beSame(k==='title'||k==='detail'?get[k]().trim():get[k](),base[k]);
  const keep=()=>{const v=values();alsoL.hidden=!wait||!mine('priority');if(asks.some(mine))beDrafts.set(t.id,{base,values:v});else beDrafts.delete(t.id)};
  const clash=el('div',undefined,'be-clash');clash.hidden=true;
  if(draft){
    const fresh=el('button','Start fresh','sm');fresh.type='button';fresh.onclick=()=>{beDrafts.delete(t.id);beOpen(t,after)};
    const p=el('p','What you typed before is back. ','muted small-note');p.append(fresh);form.append(p);
  }
  form.append(clash,bField('Title',title),bField(item?'What you asked for':'What to do',detail));
  const pair=el('div',undefined,'field-pair');if(asks.includes('size'))pair.append(bField('Size',size));pair.append(bField('Priority',prio));form.append(pair,alsoL);
  if(asks.includes('depends')){form.append(el('h3','Waits for'),el('p','It goes out once these are finished.','muted small-note'),waits.box)}
  if(item&&wait)form.append(el('p','Its tasks keep the words they were given: open one to change it.','muted small-note'));
  if(out)form.append(el('p','Its work is out now. That run keeps what it was given, and the change reaches the next one; a review that goes out later reads the new words. To use them now, press Save and restart.','board-note'));
  form.addEventListener('input',keep);form.addEventListener('change',keep);keep();
  const leave=()=>{boardToolsOpen=false};
  async function clashed(){   // someone changed it meanwhile: what you did not touch takes the new words, and where both changed you pick
    const now=beFields(await api('board_task_get',{id:t.id})),both=[];
    for(const k of asks){if(beSame(now[k],base[k]))continue;if(!mine(k))set[k](now[k]);else if(!beSame(get[k](),now[k]))both.push(k)}
    base=now;keep();
    clash.replaceChildren(el('strong','This task changed while you were editing it. Nothing is saved yet.'));clash.setAttribute('role','alert');
    for(const k of both){
      const row=el('div',undefined,'be-both'),pick=el('div',undefined,'actions'),done=text=>{pick.replaceChildren(el('small',text,'muted'));keep()};
      const side=(h,v)=>{const d=el('div');d.append(el('small',h,'muted'),el('pre',beText(k,v),'preview-text'));return d};
      row.append(side('On the hub now',now[k]),side('What you wrote',get[k]()));
      pick.append(bButton("Use the hub's",'sm',()=>{set[k](now[k]);done("The hub's words are in the box.")}),bButton('Keep mine','sm',()=>done('Yours stays: Save replaces what is on the hub.')));
      clash.append(el('h4',BE_NAMES[k]),row,pick);
    }
    clash.append(el('p',both.length?'Then press Save changes again.':'The other changes are in the boxes now. Press Save changes to add yours.','muted small-note'));
    clash.hidden=false;body.scrollTop=0;
  }
  async function save(restart){
    const v=values(),changed=asks.filter(mine);
    if(!v.title.trim()){title.focus();throw Error('Give it a title.')}
    if(changed.length){
      const args={id:t.id,was:{}};for(const k of changed){args[k]=v[k];args.was[k]=base[k]}
      if(changed.includes('priority')&&wait&&also.checked)args.with_tasks=true;
      let got;
      try{got=await api('board_task_set',args)}
      catch(e){if(/^This task changed since you opened it/.test(e.message||'')){await clashed();return}throw e}
      beDrafts.delete(t.id);
      notice('Saved.'+(got&&got.also?' '+countNoun(got.also,'waiting task')+' got the priority too.':'')+(out&&!restart?' The run out now keeps what it was given.':''));
    }else if(!restart)notice('Nothing changed.');
    leave();
    if(restart&&await boardRestart(t.id))return after();
    await after();
  }
  body.replaceChildren(form);body.scrollTop=0;
  acts.replaceChildren(bButton('Save changes','sm primary',()=>save(false)),...(out?[bButton('Save and restart','sm',()=>save(true))]:[]),bButton('Back','sm',async()=>{beDrafts.delete(t.id);leave();return after()}));
  boardShow(boardDialog());title.focus({preventScroll:true});
}
/* One press on a card's menu. An item's waiting tasks go with it when you leave that ticked. Undo puts each back as it was. */
async function bePriority(id,priority,also){
  const t=boardTasks.get(id);if(!t||(t.priority===priority&&!also))return;
  const kids=also?beKids(t).filter(k=>k.priority!==priority):[],was=[[id,t.priority],...kids.map(k=>[k.id,k.priority])],word=beText('priority',priority);
  await api('board_task_set',{id,priority,was:{priority:t.priority},...(also?{with_tasks:true}:{})});
  const lead=boardLast?.queue?.goes_with?.[id];   // it goes out with the first task of its group, whatever its own priority
  notice(`"${t.title}" is ${word} now`+(kids.length?', with '+countNoun(kids.length,'waiting task'):'')+(beOut(t)?'. The run out now goes on.':lead?`. It goes out with "${boardTasks.get(lead)?.title||'the first task'}", the first of its task group.`:'.'),false,{ms:10000,action:{label:'Undo',run:async()=>{
    for(const [k,p] of was)await api('board_task_set',{id:k,priority:p});
    notice('The priority is as it was.');await boardRefresh();
  }}});
  await boardRefresh();
}
