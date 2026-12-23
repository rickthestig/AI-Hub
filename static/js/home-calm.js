/* A calmer Home (hub 1.196.0; UI-01, UI-07 and UX-HOME in docs/orchestration-roadmap.md). Home answers "what needs me, and where do I pick
   up?" in five parts, in reading order: Continue (the last task or project you can open, with Resume), Needs attention (decisions, tasks that
   need you, work nobody took, failed deploys and checks to rerun: three rows and View all), In progress (five active tasks), Recent changes
   (three) and one line about the computers, with the detail folded under it. It reads the same permission-scoped data as the classic Home
   (static/js/home.js), each source on its own: one that fails says so in its own part with a Retry for just that read, and the rest stays.
   An empty part after a good read hides, or says you're caught up; an unknown stays unknown (never a green "all clear" from missing data).
   While you read lower down, new attention rows wait behind "N new updates" instead of moving the page; while a Home control has focus,
   Home does not redraw.
   It is a pilot behind a reversible choice, kept in this browser (aihub.home.layout): Simpler Home or Classic Home, from a chip on Home.
   A single New menu (New task, New project, and Try an example once that exists) replaces the two header buttons while it is on.
   Every top-level name here starts with hc. Nothing here uses innerHTML. */
const HC_KEY='aihub.home.layout';
let hcGen=0,hcBusy=false,hcHeld=null,hcLastUrgent=0,hcData={},hcState={};
function hcMode(){let v='';if(typeof prefGet==='function')v=prefGet(HC_KEY,'');else try{v=localStorage.getItem(HC_KEY)||''}catch(e){}return v==='simple'?'simple':'classic'}   // 1.205.0: per account (static/js/prefs.js)
function hcSetMode(mode){
  if(typeof prefSet==='function')prefSet(HC_KEY,mode);else try{localStorage.setItem(HC_KEY,mode)}catch(e){}
  document.body.dataset.home=mode;
  const box=$('home-overview');if(box)box.replaceChildren();
  hcSwitch();hcNewMenu();
  if(window.AIHubWidgets&&AIHubWidgets.redraw)AIHubWidgets.redraw();   // 1.236.0: an arranged Home shows this Home's panels
  if(typeof homeRefresh==='function')homeRefresh();
}
function hcSwitch(){
  const head=$('home-refresh')?.parentNode;if(!head)return;
  let b=$('home-layout');
  if(!b){b=el('button','','chip');b.id='home-layout';b.type='button';head.insertBefore(b,$('home-refresh'))}
  const simple=hcMode()==='simple';
  b.textContent=simple?'Classic Home':'Try the simpler Home';
  b.title=simple?'Go back to the Home with every panel':'A calmer Home: what needs you, where to pick up, and the rest folded. You can switch back.';
  b.onclick=()=>hcSetMode(simple?'classic':'simple');
}
/* ---- UI-07: one New menu ---- */
function hcNewMenu(){
  const acts=document.querySelector('#page-header .actions');if(!acts)return;
  let wrap=$('home-new-wrap');
  if(hcMode()!=='simple'){wrap?.remove();return}
  if(wrap)return;
  wrap=el('div',undefined,'hc-new');wrap.id='home-new-wrap';
  const b=el('button','New','primary');b.id='home-new';b.type='button';b.setAttribute('aria-haspopup','menu');b.setAttribute('aria-expanded','false');
  const menu=el('div',undefined,'hc-menu');menu.id='home-new-menu';menu.setAttribute('role','menu');menu.hidden=true;
  const close=focus=>{menu.hidden=true;b.setAttribute('aria-expanded','false');if(focus)b.focus()};
  const item=(label,note,fn)=>{const i=el('button',undefined,'hc-menu-item');i.type='button';i.setAttribute('role','menuitem');i.append(el('strong',label),el('small',note,'muted'));
    i.onclick=run(async()=>{close(false);await fn()});return i};
  b.onclick=async()=>{
    if(!menu.hidden)return close(false);
    const who=typeof portalWho==='function'?await portalWho():null,items=[];
    if(!who||typeof portalMay!=='function'||portalMay('board_task_add',who))items.push(item('New task','Ask an agent to do something in a project',()=>homeContinueProject()));
    items.push(item('New project','A place for your files, notes and tasks',()=>$('new-project').click()));
    if(typeof pplGive==='function'&&(!who||portalMay('people_task_add',who)))items.push(item('Task for a person','For you, somebody here or somebody without an account',()=>pplGive()));   // 1.259.0
    if(typeof exampleOpen==='function')items.push(item('Try an example','A practice project in this browser: nothing is saved or spent',()=>exampleOpen()));
    menu.replaceChildren(...items);menu.hidden=false;b.setAttribute('aria-expanded','true');items[0]?.focus();
  };
  menu.addEventListener('keydown',e=>{
    const all=[...menu.querySelectorAll('[role=menuitem]')],i=all.indexOf(document.activeElement);
    if(e.key==='Escape'){e.preventDefault();close(true)}
    else if(e.key==='ArrowDown'){e.preventDefault();all[(i+1)%all.length]?.focus()}
    else if(e.key==='ArrowUp'){e.preventDefault();all[(i-1+all.length)%all.length]?.focus()}
  });
  document.addEventListener('click',e=>{if(!menu.hidden&&!wrap.contains(e.target))close(false)});
  wrap.append(b,menu);acts.prepend(wrap);
}
/* ---- what goes where (pure: exported for the node test) ---- */
function hcOpenTasks(board){
  if(!board)return [];
  const seen=new Set(),out=[];
  for(const t of [...Object.values(board.columns||{}).flat(),...(board.items||[]),...(board.repeating?.open||[])]){if(!t||seen.has(t.id))continue;seen.add(t.id);out.push(t)}
  return out;
}
function hcPlan(d,ok,asked=new Set(Object.keys(ok))){
  const tasks=hcOpenTasks(d.board),open=tasks.filter(t=>!['done','cancelled'].includes(t.status));
  const attention=[];
  for(const r of (d.asks?.rows||[]).filter(r=>r.mine&&r.state==='open'))attention.push({kind:'ask',id:r.id,title:agentAskTitle(r),why:[r.computer,r.project_name||r.folder].filter(Boolean).join(' · '),urgent:true});   // 1.251.0
  if(typeof pplDue==='function')for(const t of pplDue(d.people?.tasks))attention.push({kind:'person',id:t.id,title:t.words,why:pplWhen(t),t,urgent:true});   // 1.259.0: your own tasks that are due, and what came back to you
  if(d.incidents)for(const e of d.incidents.incidents||[])attention.push({kind:'decision',key:e.key,title:e.kind==='lesson'&&e.waiting>1?e.waiting+' lessons to keep or drop':e.what||'Approval requested',why:[e.project_name!==e.what&&e.project_name,e.kind==='lesson'&&e.waiting>1?'from board reviews':e.repeats?'came '+(e.repeats+1)+' times':'',e.invalidated?'changed since you looked':''].filter(Boolean).join(' · ')||'Waiting for your decision',urgent:true});
  else if(d.inbox)for(const w of d.inbox.waiting||[])attention.push({kind:'approval',id:w.id,title:w.what||w.title||w.project_name||'Approval requested',why:[w.project_name,w.asked_by].filter(Boolean).join(' · ')||'Waiting for your yes',urgent:true});
  for(const t of open){
    if(t.status==='needs_you')attention.push({kind:'task',id:t.id,title:t.title,why:t.result?'Ready for your review':t.note||'Needs your answer',urgent:true});
    else if(t.pickup?.alert==='unclaimed')attention.push({kind:'task',id:t.id,title:t.title,why:'No worker has taken it yet',urgent:true});
    else if(t.pickup?.alert==='stalled')attention.push({kind:'task',id:t.id,title:t.title,why:'The agent has gone quiet',urgent:true});
  }
  for(const p of d.deploys?.projects||[])for(const h of p.homes||[])if(h.state==='failed')attention.push({kind:'deploy',project:p.project,title:p.name,why:'Deploy failed'+(h.failed_step?' at '+h.failed_step:'')+' · revision '+p.revision,urgent:true});
  for(const c of d.insights?.checks||[])if(c.stale)attention.push({kind:'check',title:c.project,why:'A check to run again on revision '+c.revision});
  const active=open.filter(t=>['underway','review'].includes(t.status)).sort((a,b)=>(b.updated||0)-(a.updated||0));
  const pick=open.filter(t=>['needs_you','review','underway'].includes(t.status)).sort((a,b)=>(b.updated||0)-(a.updated||0))[0];
  const projectsList=(d.list||[]).filter(p=>!p.archived).sort((a,b)=>b.updated-a.updated);
  const recent=[];
  for(const t of (d.board?.columns?.done||[]).slice(0,5))recent.push({kind:'task',id:t.id,title:t.title,why:'Finished',at:t.updated});
  for(const p of d.deploys?.projects||[])for(const h of p.homes||[])if(h.state==='live')recent.push({kind:'deploy',project:p.project,title:p.name,why:'Live at revision '+p.revision+(p.homes.length>1?' on '+h.label:''),at:h.at||h.finished||0});
  for(const p of projectsList.slice(0,5))recent.push({kind:'project',project:p.id,title:p.name,why:'Saved revision '+p.revision,at:p.updated});
  recent.sort((a,b)=>(b.at||0)-(a.at||0));
  const workers=d.insights?.workers;
  const fresh=workers?workers.filter(w=>w.age!=null&&w.age<900).length:null;
  return {attention,active,continueWith:pick?{kind:'task',id:pick.id,title:pick.title,status:pick.status,t:pick}:projectsList[0]?{kind:'project',id:projectsList[0].id,title:projectsList[0].name}:null,
    recent:recent.slice(0,3),recentTotal:recent.length,fresh,workers,control:d.insights?.control,
    firstUse:!!(ok.list&&ok.board&&!(d.list||[]).length&&!tasks.length),
    caughtUp:!attention.length&&!!ok.board&&['incidents','inbox','deploys','asks','people'].every(k=>!asked.has(k)||ok[k])};
}
/* ---- drawing ---- */
function hcOpen(x){
  if(x.kind==='ask')return agentAskOpen(x.id);   // 1.251.0 (static/js/agent-asks.js)
  if(x.kind==='decision'&&typeof approvalsDecisionOpen==='function')return approvalsDecisionOpen(x.key);
  if(x.kind==='approval'){if(x.id&&typeof approvalsFocusOn==='function')approvalsFocusOn(x.id);return approvalsOpen()}
  if(x.kind==='task')return (async()=>{view('board');await boardOpen(x.id)})();
  if(x.kind==='deploy'||x.kind==='project')return openProject(x.project||x.id);
  if(x.kind==='check')return approvalsOpen();
}
function hcSection(cls,title,link,label){
  const s=el('section',undefined,'panel hc-part '+cls),h=el('div',undefined,'panel-heading');
  const t=el('h2',title);t.id='hc-'+cls.replace('hc-','');s.setAttribute('aria-labelledby',t.id);h.append(t);
  if(link){const b=el('button',label,'ghost sm');b.type='button';b.onclick=run(link);h.append(b)}
  s.append(h);return s;
}
function hcFailed(name,source,again){
  const n=el('div',undefined,'home-retry hc-failed');n.setAttribute('role','status');
  const b=el('button','Retry '+name.toLowerCase(),'ghost sm');b.type='button';b.onclick=run(async()=>{b.disabled=true;await again(source)});
  n.append(el('span',"We couldn't load "+name.toLowerCase()+'. Your other work is available.'),b);
  return n;
}
function hcRow(x){
  if(x.kind==='person')return pplRow(x.t,'group');   // 1.259.0: with its tick (static/js/people-tasks.js)
  const s=typeof bvStatus==='function'&&x.t?bvStatus(x.t):null;
  const badge=x.at?timeEl(x.at):s&&typeof bvChip==='function'?bvChip(s.text,s.kind):el('span');
  return homeRow(x.title,x.why||'',badge,()=>hcOpen(x));
}
function hcPaint(sources,again){
  const box=$('home-overview');if(!box)return;
  const d=hcData,ok={},fail=new Set();
  for(const [key] of sources){if(hcState[key]==='ok')ok[key]=true;else if(hcState[key]==='failed')fail.add(key)}
  const plan=hcPlan(d,ok,new Set(sources.map(x=>x[0]))),root=el('div',undefined,'hc-root home-grid'),name=Object.fromEntries(sources.map(([k,,n])=>[k,n])),src=Object.fromEntries(sources.map(s=>[s[0],s]));
  // Continue
  const cont=hcSection('hc-continue','Continue');cont.dataset.part='calm-continue';
  if(plan.firstUse){
    cont.querySelector('h2').textContent='Welcome';
    const p=el('div',undefined,'hc-first');p.append(el('p','Start with an example or bring in your work.','muted'));
    const acts=el('div',undefined,'actions start');
    if(typeof exampleOpen==='function'){const ex=el('button','Try an example','primary sm');ex.type='button';ex.onclick=run(()=>exampleOpen());acts.append(ex)}
    const np=el('button','New project','sm');np.type='button';np.onclick=()=>$('new-project').click();acts.append(np);
    p.append(acts);cont.append(p);
  }else if(plan.continueWith){
    const c=plan.continueWith,row=el('div',undefined,'hc-continue-row');
    const words=c.kind==='task'?[typeof bvProject==='function'?bvProject(c.t):'',typeof bvStatus==='function'?bvStatus(c.t).text:''].filter(Boolean).join(' · '):'Your latest project';
    const info=el('div',undefined,'hc-continue-info');info.append(el('strong',c.title),el('small',words,'muted'));
    const go=el('button','Resume','primary sm');go.type='button';go.setAttribute('aria-label','Resume '+c.title);go.onclick=run(()=>hcOpen(c.kind==='task'?{kind:'task',id:c.id}:{kind:'project',project:c.id}));
    row.append(info,go);cont.append(row);
  }else if(fail.has('board')||fail.has('list'))cont.append(hcFailed(fail.has('board')?name.board:name.list,src[fail.has('board')?'board':'list'],again));
  else if(hcState.board!=='ok'||hcState.list!=='ok')cont.append(el('p','Loading…','muted'));
  else cont.append(el('p','Nothing open. Start a task or a project with New.','muted'));
  root.append(cont);
  // Needs attention
  const att=hcSection('hc-attention','Needs attention');att.dataset.part='calm-attention';
  const urgent=plan.attention.filter(x=>x.urgent).length;
  if(plan.attention.length){
    att.querySelector('h2').textContent='Needs attention ('+plan.attention.length+')';
    for(const x of plan.attention.slice(0,3))att.append(hcRow(x));
    if(plan.attention.length>3){const more=el('details',undefined,'home-more');more.append(el('summary','View all '+plan.attention.length),...plan.attention.slice(3).map(hcRow));att.append(more)}
  }
  for(const k of ['incidents','inbox','deploys','insights','asks','people'])if(fail.has(k))att.append(hcFailed(name[k],src[k],again));
  if(!plan.attention.length&&![...fail].some(k=>['incidents','inbox','deploys','insights','asks','people'].includes(k))){
    if(plan.caughtUp)att.append(el('p',"You're caught up.",'muted hc-caught'));else att.append(el('p','Loading…','muted'));
  }
  root.append(att);
  // In progress
  const prog=hcSection('hc-progress','In progress',()=>view('board'),'View all');prog.dataset.part='calm-progress';
  if(plan.active.length){
    for(const t of plan.active.slice(0,5))prog.append(hcRow({kind:'task',id:t.id,title:t.title,why:[typeof bvProject==='function'?bvProject(t):'',t.assignee_label||t.reviewer_label||''].filter(Boolean).join(' · '),t}));
    if(plan.active.length>5)prog.append(el('p',plan.active.length-5+' more on the board','muted small-note'));
  }else if(fail.has('board'))prog.append(hcFailed(name.board,src.board,again));
  else if(hcState.board==='ok'){
    if(plan.workers&&!plan.fresh){const p=el('p','No computer can take a task yet.','muted');const b=el('button',"Show what's missing",'link-button');b.type='button';b.onclick=()=>connections();p.append(' ',b);prog.append(p)}
    else prog.append(el('p','Nothing running right now.','muted'));
  }
  root.append(prog);
  // Recent changes
  const rec=hcSection('hc-recent','Recent changes',()=>view('projects'),'View all');rec.dataset.part='calm-recent';
  if(plan.recent.length)for(const x of plan.recent)rec.append(hcRow(x));
  else if(fail.has('list'))rec.append(hcFailed(name.list,src.list,again));
  else rec.append(el('p',hcState.list==='ok'?'No recent changes.':'Loading…','muted'));
  root.append(rec);
  // One line about the computers; the detail folded
  const sys=el('details',undefined,'panel hc-system');sys.dataset.part='calm-system';
  const bits=[];
  if(plan.workers)bits.push(plan.fresh+' of '+plan.workers.length+' computer'+(plan.workers.length===1?'':'s')+' reporting');
  else bits.push(fail.has('insights')?'Computers: could not be read':'Computers: not known');
  if(plan.control)bits.push(plan.control.running?'board handing out work':'board paused');
  const failing=(d.deploys?.projects||[]).reduce((n,p)=>n+(p.homes||[]).filter(h=>h.state==='failed').length,0);
  if(d.deploys)bits.push(failing?failing+' deploy'+(failing===1?'':'s')+' failing':'deploys fine');
  sys.append(el('summary',bits.join(' · ')));
  const prev=($('home-view')||box).querySelector('.hc-system');sys.open=!!prev?.open;
  for(const w of (plan.workers||[]).slice(0,6))if(typeof boardWorkerRow==='function')sys.append(boardWorkerRow(w));
  if(plan.workers&&!plan.workers.length)sys.append(el('p','No computer has reported yet.','muted small-note'));
  root.append(sys);
  // Do not move the page under someone reading lower down: hold new urgent rows behind a button.
  const reading=typeof scrollY==='number'&&scrollY>120&&box.childElementCount;
  if(reading&&urgent>hcLastUrgent){
    hcHeld=root;
    let n=$('hc-new-updates');
    if(!n){n=el('button','','hc-updates sm');n.id='hc-new-updates';n.type='button';box.prepend(n)}
    n.textContent=(urgent-hcLastUrgent)+' new update'+(urgent-hcLastUrgent===1?'':'s');
    n.onclick=()=>{const held=hcHeld;hcHeld=null;if(held){hcLastUrgent=urgent;hcShow(box,held);scrollTo({top:0})}};
    return;
  }
  hcLastUrgent=urgent;
  hcShow(box,root);
}
function hcShow(box,root){if(typeof homeShow==='function')homeShow(box,root);else box.replaceChildren(root)}   // 1.236.0: on an arranged Home each part is a widget
async function hcRefresh(){
  if(hcBusy||currentView!=='home'||document.hidden)return;
  const box=$('home-overview'),state=$('home-state'),reload=$('home-refresh');if(!box)return;
  const gen=++hcGen;hcBusy=true;if(reload)reload.disabled=true;
  try{
    const who=await portalWho();
    if(!who){box.replaceChildren();state.textContent='Could not verify your session. Refresh to reconnect.';return}
    const sources=[['board','board_list','Tasks',{done:5}],['incidents','decision_inbox','Decisions'],['inbox','approvals_inbox','Approvals'],
      ['insights','board_insights','Computers'],['list','list_projects','Projects'],['deploys','deploy_pipelines','Deployments'],...(typeof agentAskOpen==='function'?[['asks','agent_asks_list','Waiting agents']]:[]),...(typeof pplRow==='function'?[['people','people_tasks_list','Tasks for people',{done:0}]]:[])]   // 1.251.0; people: 1.259.0
      .filter(([,op])=>portalMay(op,who));
    const use=sources.filter(s=>!(s[0]==='inbox'&&sources.some(x=>x[0]==='incidents')));   // the decision inbox, where it can be read, holds the approvals
    const paint=()=>{if(gen!==hcGen||currentView!=='home')return;if(box.childElementCount&&(typeof homeFocused==='function'?homeFocused():box.contains(document.activeElement)))return;hcPaint(use,again)};
    if(typeof homeKnown==='function')await homeKnown();
    if(typeof homeDraw!=='undefined')homeDraw=paint;
    const fetch=async([key,op,,args={}])=>{
      try{hcData[key]=await api(op,args,typeof portalDeadline==='function'?portalDeadline():undefined);hcState[key]='ok'}
      catch(e){hcState[key]='failed'}
      paint();
    };
    async function again(source){await fetch(source);state.textContent='Updated '+(typeof fmtTime==='function'?fmtTime(new Date()):new Date().toLocaleTimeString())}
    state.textContent='Updating Home…';
    if(!box.querySelector('.hc-root'))paint();
    await Promise.all(use.map(fetch));
    const bad=use.filter(([k])=>hcState[k]==='failed').length;
    state.textContent=bad?'Some parts could not load.':'Updated '+(typeof fmtTime==='function'?fmtTime(new Date()):new Date().toLocaleTimeString());
  }catch(e){state.textContent='Home could not load. Refresh to retry.'}
  finally{hcBusy=false;if(reload)reload.disabled=false}
}
// static/js/home.js hands its refresh to hcRefresh while Simpler Home is on (the first line of homeRefresh).
if(document.body)document.body.dataset.home=hcMode();
if($('home-refresh')){hcSwitch();hcNewMenu()}
