/* Ready for agents? (hub 1.254.0; hubstore/project_ready.py, docs/ready-for-agents.md): one folded line on a project's Overview. It says how many things
   would help an agent find its way; open, it lists them, each with why it helps, what was looked for and one button: Add it, Open the setting, or Make a
   task (the board's own Add box, filled in). Below, folded: what is in place, and what a person took away for this project.
   - Nothing is made by looking or by opening that box. Who could take work now is only asked for when the line is open, and never counted.
   - A late answer never shows on another project or over a newer one (projectReady.seq). A redraw keeps the keyboard's place.
   Every top-level name starts with projectReady. File names and commands are the project's: shown as text, never as HTML. */
const projectReady={seq:0,id:'',last:null};
const PROJECT_READY_OPEN={agents:'Open Sub agents',project:'Open Runs by itself',board:'Open the board settings',stop:'Open the stop switch'};   // where the reason stands why nobody takes work
const PROJECT_READY_STATUS={todo:'To do',underway:'Underway',review:'In review',needs_you:'Needs you',done:'Done'};
function projectReadyMay(op){return typeof portalMay!=='function'||portalMay(op)}
function projectReadyBox(){
  let d=$('project-ready');if(d)return d;
  d=el('details',undefined,'panel project-ready');d.id='project-ready';d.hidden=true;
  const s=el('summary');s.dataset.ready='head';s.append(el('strong','Ready for agents?'),el('span','','muted'));d.append(s,el('div'));
  d.addEventListener('toggle',()=>{if(d.open&&projectReady.last&&!projectReady.last.who)projectReadyRefresh().catch(()=>{})});
  const pane=$('pane-overview'),line=$('again-overview');if(line&&line.parentNode===pane)line.after(d);else pane.prepend(d);
  return d;
}
async function renderProjectReady(){   // with the rest of a project's page (static/js/handoffs.js renderDetailExtras)
  if(!$('pane-overview')||!current)return;
  const id=current.id,who=typeof portalWho==='function'?await portalWho():null;if(!current||current.id!==id)return;
  if(typeof portalMay==='function'&&!portalMay('project_ready',who)||current.archived||current.selected_revision!==current.revision){++projectReady.seq;const d=$('project-ready');if(d)d.hidden=true;return}
  await projectReadyRefresh();
}
async function projectReadyRefresh(){
  const id=current&&current.id;if(!id)return;
  if(projectReady.id!==id){projectReady.id=id;projectReady.last=null;const d=$('project-ready');if(d){d.hidden=true;d.open=false}}
  const mine=++projectReady.seq,open=!!($('project-ready')&&$('project-ready').open);let v;
  try{v=await api('project_ready',{project_id:id,...(open?{who:true}:{})})}
  catch(e){
    if(mine!==projectReady.seq||!projectReady.last)return;   // an older hub, or the first look failed: no line
    const s=$('project-ready-said');if(s)s.textContent='This is what the hub said earlier. It cannot be asked now: '+e.message;return;
  }
  if(mine!==projectReady.seq||!current||current.id!==id)return;
  projectReady.last={...v,who:open};projectReadyDraw();
  if(!open&&$('project-ready').open)return projectReadyRefresh();   // opened meanwhile: now with who could take work
}
/* The words beside the name of the line. What changes by the minute is left out. */
function projectReadyCount(v){
  if(v.empty)return 'Save some files first.';
  const all=v.missing.filter(x=>x.id!=='who'),n=all.length,on=all.filter(x=>x.task&&x.task.status!=='done').length;
  const left=v.left.filter(x=>x.id!=='who').length;
  if(!n&&left)return `Nothing else would help. ${left} left out by you.`;   // what was left out is still not there: no word on what an agent can do
  if(!n)return v.kind==='code'?'Ready: an agent can find its way, run the tests and see what to do next.':'Ready: an agent can find its way and see what to do next.';
  return `${countNoun(n,'thing')} would help${on?`, ${on} underway`:''}.`;
}
function projectReadyDraw(){
  const d=projectReadyBox(),v=projectReady.last,at=document.activeElement,inside=!!at&&d.contains(at),key=inside?at.dataset.ready||'':'',body=d.lastElementChild;
  const lines=[...d.querySelectorAll('[data-ready-line]')],was=inside?lines.findIndex(l=>l.contains(at)):-1,folds=new Set([...body.querySelectorAll('details')].filter(x=>x.open).map(x=>x.dataset.readyFold));
  d.hidden=!!v.archived;d.querySelector('summary').lastElementChild.textContent=projectReadyCount(v);
  const said=el('p',v.empty?'When the project has files, this says what would help an agent to find its way in it.':'The hub looked at the names, the commands and the settings of this project. It did not run anything, so this does not say that the tests pass.','muted small-note');said.id='project-ready-said';
  body.replaceChildren(said);
  if(!v.empty){
    if(v.last){const p=el('p',`Last scheduled test, ${v.last.name}: ${v.last.state==='passed'?'passed':v.last.state==='failed'?'failed':'took too long'}, `,v.last.state==='passed'?'':'warn-text');p.append(timeEl(v.last.at),'.');body.append(p)}
    if(v.missing.length){const ul=el('ul',undefined,'hh-list');ul.setAttribute('aria-label','What would help');ul.append(...v.missing.map(projectReadyLine));body.append(ul)}
    if(v.fine.length)body.append(projectReadyFold('fine',`In place (${v.fine.length})`,folds,v.fine.map(f=>{const li=el('li');li.append(el('span',f.title),el('small',f.said,'muted'));return li})));
    if(v.left.length)body.append(projectReadyFold('left',`Left out by you (${v.left.length})`,folds,v.left.map(f=>{
      const li=el('li'),words=el('span',f.title);if(f.by&&f.by!=='You (portal)')words.append(el('small',' by '+f.by,'muted'));li.append(words);
      if(projectReadyMay('project_ready_set'))li.append(projectReadyButton('Bring it back','ghost','back:'+f.id,f.title,()=>projectReadyLeave(f,false)));return li})));
    const a=el('a','What this looks at');a.href='#help/guide/docs/ready-for-agents.md';const p=el('p',undefined,'small-note');p.append(a);body.append(p);
  }
  if(!inside)return;
  const now=[...d.querySelectorAll('[data-ready-line]')],next=was>=0&&now[Math.min(was,now.length-1)];
  const to=(key&&[...d.querySelectorAll('[data-ready]')].find(n=>n.dataset.ready===key))||next&&(next.querySelector('button')||next)||d.querySelector('summary');
  if(to&&typeof to.focus==='function')to.focus({preventScroll:true});
}
function projectReadyFold(key,title,open,items){
  const d=el('details',undefined,'hh-fold'),ul=el('ul'),s=el('summary',title);s.dataset.ready='fold:'+key;d.dataset.readyFold=key;d.open=open.has(key);ul.append(...items);d.append(s,ul);return d;
}
function projectReadyButton(label,cls,key,title,fn){
  const b=el('button',label,'sm'+(cls?' '+cls:''));b.type='button';b.dataset.ready=key;b.setAttribute('aria-label',label+': '+title);b.onclick=busyHandler(b,fn);return b;
}
function projectReadyLine(x){
  const under=x.task&&x.task.status!=='done',li=el('li',undefined,'hh-line hh-'+(under?'wait':'warn')),dot=el('i',undefined,'hh-dot'),words=el('div',undefined,'hh-words'),acts=el('div',undefined,'hh-acts'),head=el('span',undefined,'hh-title');
  li.dataset.readyLine=x.id;li.tabIndex=-1;dot.setAttribute('aria-hidden','true');
  head.append(el('strong',x.title));if(x.nice)head.append(' ',el('span','Nice to have','pill pill-neutral'));
  words.append(head,el('p',x.why),el('small',x.looked+'.','muted hh-detail'));
  if(x.task){
    const p=el('p',under?'Task: ':'Done, but it is still not there: ',under?'hh-wait':'warn-text');
    if(projectReadyMay('board_task_get')){const a=el('a',x.task.title);a.href='#board/task/'+encodeURIComponent(x.task.id);p.append(a)}else p.append(x.task.title);
    p.append(under?'. '+(PROJECT_READY_STATUS[x.task.status]||x.task.status)+'.':'.');words.append(p);
  }
  if(x.fix==='add'&&projectReadyMay('start_page_write'))acts.append(projectReadyButton('Add it','primary','add:'+x.id,x.title,()=>projectReadyAdd()));
  if(x.fix==='setting')acts.append(projectReadyButton(PROJECT_READY_OPEN[x.open]||'Open the setting','primary','open:'+x.id,x.title,()=>projectReadyOpen(x.open)));
  if(x.fix==='task'&&!under&&x.draft&&projectReadyMay('project_ready_task'))acts.append(projectReadyButton('Make a task','primary','task:'+x.id,x.title,()=>projectReadyMake(x)));
  if(!under&&projectReadyMay('project_ready_set'))acts.append(projectReadyButton('Not needed here','ghost','leave:'+x.id,x.title,()=>projectReadyLeave(x,true)));
  li.append(dot,words,acts);return li;
}
async function projectReadyAdd(){   // the same as on the Current state panel (static/js/start-page.js)
  const id=current.id,r=await api('start_page_write',{project_id:id});
  notice(r.revision?`${r.created?'Made':'Added it to'} ${r.file} as revision ${r.revision}.`:'It was there already.');
  if(r.revision)await projectReload(id);else await projectReadyRefresh();
}
/* The board's Add box (static/js/board.js), filled in. Only Add makes something, and the hub links the task as it makes it. */
async function projectReadyMake(x){
  const id=projectReady.id,settings=typeof boardSettingsState==='object'&&boardSettingsState||await api('board_settings').catch(()=>null);
  if(!current||current.id!==id)return;
  boardAdd({given:{title:x.draft.title,detail:x.draft.detail,project:x.draft.project,settings,note:'About what this project could use. Read it and change what you like: nothing is made until you press Add.',
    send:sent=>{const {title,detail,kind,...add}=sent;return api('project_ready_task',{project_id:id,item:x.id,title,detail,add})},
    done:async t=>{notice(t.already?'There is a task for it already.':t.needs_yes?'Added: it waits for a yes, then the leader breaks it into tasks.':'Added: the leader breaks it into tasks.');
      if(current&&current.id===id){await projectReadyRefresh();if(typeof renderBoardWork==='function')await renderBoardWork()}}}});
}
async function projectReadyLeave(x,left){
  const id=projectReady.id,got=await api('project_ready_set',{project_id:id,item:x.id,left,undo:true}),again=()=>projectReadyRefresh();
  undoOffer(left?'Left out for this project. It is under Left out by you.':'It is on the list again.',got,again);await again();
}
function projectReadyOpen(where){
  if(where==='agents'||where==='stop'){location.hash=where==='stop'?'#settings/security':'#board/agents';return}
  if(where==='board'&&typeof openHubSettings==='function'){openHubSettings('tasks','board-settings');return}
  if(where==='project'&&typeof ptOpen==='function'&&projectReadyMay('control_get'))return ptOpen('automation');   // static/js/project-tools.js
  const id={start:'start-page-box',state:'project-state-settings',environment:'project-environment',checks:'live-checks-panel'}[where],n=id&&$(id);
  if(!n||n.hidden){notice('That setting is not on this page now. If you may change it, it stands in this project\'s Settings tab.');return}
  showPane(where==='start'?'overview':'settings');if(typeof revealIn==='function')revealIn(n);if(n.tagName==='DETAILS'||n.tag==='details')n.open=true;
  const to=where==='state'&&$('state-start-page')||n.querySelector('summary')||n;if(to===n)n.tabIndex=-1;to.focus({preventScroll:true});n.scrollIntoView({block:'start'});
}
