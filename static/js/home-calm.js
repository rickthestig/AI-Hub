/* What Home starts with (hub 1.196.0 as Simpler Home; the one Home since 1.285.0; UI-01, UI-07 and UX-HOME in docs/orchestration-roadmap.md).
   Home answers "what needs me, and where do I pick up?" in five widgets: Needs attention (decisions, tasks that need you, work nobody took,
   failed deploys, checks to run again and files not saved for long), Continue (the last task or project you can open, with Resume, or how to
   start on a new hub), In progress, Recent changes and Computers. static/js/home.js reads for them and puts them on the page.
   An unknown stays unknown: never "caught up" from data that is missing.
   One New menu (task, project, task for a person, idea, your work, example, page of widgets) stands in for the header's two buttons on Home.
   Every top-level name here starts with hc. Nothing here uses innerHTML. */
/* ---- UI-07: one New menu ---- */
function hcNewMenu(){
  const acts=document.querySelector('#page-header .actions');if(!acts)return;
  let wrap=$('home-new-wrap');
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
    if(typeof fpOpen==='function'&&fpMay(who))items.push(item('Say what you want to make','From an idea to a plan, a project and its first work',()=>fpOpen()));   // 1.331.0
    if(!who||typeof portalMay!=='function'||portalMay('board_task_add',who))items.push(item('New task','Ask an agent to do something in a project',()=>homeContinueProject()));
    items.push(item('New project','A place for your files, notes and tasks',()=>$('new-project').click()));
    if(typeof pplGive==='function'&&(!who||portalMay('people_task_add',who)))items.push(item('Task for a person','For you, somebody here or somebody without an account',()=>pplGive()));   // 1.259.0
    if(typeof qnOpen==='function'&&qnMay('quick_note_add',who))items.push(item('Quick note','Keep a thought, a link or a picture, and sort it later',()=>qnOpen()));   // 1.292.0
    if(typeof bwOpen==='function'&&bwMay(who))items.push(item('Bring your work over','From Notion, Trello, a spreadsheet or a pasted list',()=>bwOpen()));   // 1.331.0
    if(typeof exampleOpen==='function')items.push(item('Try an example','A practice project in this browser: nothing is saved or spent',()=>exampleOpen()));
    if(typeof wpNew==='function'&&wpNew.can())items.push(item('Page of widgets','A page of its own beside Home',()=>wpNew()));   // 1.244.0 (static/js/widget-pages.js)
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
  for(const r of d.leads?.rows||[])attention.push({kind:'lead',id:r.project,project:r.project,title:r.first||(r.starts?countNoun(r.starts,'piece')+' of work to start':'The project lead stopped'),why:[r.name,r.paused?'could not go on':r.asks>1?r.asks+' questions':'the project lead asks'].join(' · '),urgent:true});   // 1.320.0
  if(d.incidents)for(const e of d.incidents.incidents||[])attention.push({kind:'decision',key:e.key,title:e.kind==='lesson'&&e.waiting>1?e.waiting+' lessons to keep or drop':hcCap(e.what||'Approval requested'),why:[e.project_name!==e.what&&e.project_name,e.kind==='lesson'&&e.waiting>1?'from board reviews':e.repeats?'came '+(e.repeats+1)+' times':'',e.invalidated?'changed since you looked':''].filter(Boolean).join(' · ')||'Waiting for your decision',urgent:true});
  else if(d.inbox)for(const w of d.inbox.waiting||[])attention.push({kind:'approval',id:w.id,title:hcCap(w.what||w.title||w.project_name||'Approval requested'),why:[w.project_name,w.asked_by].filter(Boolean).join(' · ')||'Waiting for your yes',urgent:true});
  for(const t of open){
    if(t.plan&&(d.incidents||d.inbox))continue;   // 1.264.0: a plan to look at stands once, with Approvals
    if(t.status==='needs_you')attention.push({kind:'task',id:t.id,title:t.title,why:t.result&&!t.circle?.waits&&!t.cost?.stopped?'Ready for your review':t.note||'Needs your answer',urgent:true});
    else if(t.pickup?.alert==='unclaimed')attention.push({kind:'task',id:t.id,title:t.title,why:'No worker has taken it yet',urgent:true});
    else if(t.pickup?.alert==='stalled')attention.push({kind:'task',id:t.id,title:t.title,why:'The agent has gone quiet',urgent:true});
  }
  for(const p of d.deploys?.projects||[])for(const h of p.homes||[])if(h.state==='failed')attention.push({kind:'deploy',project:p.project,title:p.name,why:'Deploy failed'+(h.failed_step?' at '+h.failed_step:'')+' · revision '+p.revision,urgent:true});
  for(const c of d.insights?.checks||[])if(c.stale)attention.push({kind:'check',title:c.project,why:'A check to run again on revision '+c.revision});
  for(const x of (d.unsaved?.folders||[]).filter(x=>x.late))attention.push({kind:'unsaved',id:x.device+'/'+x.folder,project:x.project,title:x.project_name,why:(n=>n+(n===1?' file':' files'))(x.changed+x.added+x.deleted)+' not saved on '+x.name});   // 1.277.0
  const active=open.filter(t=>['underway','review'].includes(t.status)).sort((a,b)=>(b.updated||0)-(a.updated||0));
  const pick=open.filter(t=>['needs_you','review','underway'].includes(t.status)).sort((a,b)=>(b.updated||0)-(a.updated||0))[0];
  const projectsList=(d.list||[]).filter(p=>!p.archived).sort((a,b)=>b.updated-a.updated);
  const recent=[];
  for(const t of (d.board?.columns?.done||[]).slice(0,5))recent.push({kind:'task',id:t.id,title:t.title,why:'Finished',at:t.updated});
  for(const p of d.deploys?.projects||[])for(const h of p.homes||[])if(h.state==='live')recent.push({kind:'deploy',project:p.project,title:p.name,why:'Live at revision '+p.revision+(p.homes.length>1?' on '+h.label:''),at:h.at||h.finished||0});
  for(const p of projectsList.slice(0,5))recent.push({kind:'project',project:p.id,title:p.name,why:p.revision?'Saved revision '+p.revision:'New project',at:p.updated});
  recent.sort((a,b)=>(b.at||0)-(a.at||0));
  const workers=d.insights?.workers;
  const fresh=workers?workers.filter(w=>w.age!=null&&w.age<900).length:null;
  return {attention,active,continueWith:pick?{kind:'task',id:pick.id,title:pick.title,status:pick.status,t:pick}:projectsList[0]?{kind:'project',id:projectsList[0].id,title:projectsList[0].name}:null,
    recent:recent.slice(0,5),recentTotal:recent.length,fresh,workers,control:d.insights?.control,
    firstUse:!!(ok.list&&ok.board&&!(d.list||[]).length&&!tasks.length),
    caughtUp:!attention.length&&!!ok.board&&['incidents','inbox','deploys','asks','people'].every(k=>!asked.has(k)||ok[k])};
}
/* What is asked for, as the hub says it in the middle of a sentence ("save the change"), at the start of a line. */
function hcCap(s){const a=[...String(s)];return a.length?a[0].toUpperCase()+a.slice(1).join(''):''}
/* ---- drawing ---- */
function hcOpen(x){
  if(x.kind==='lead')return leadGo(x.id);   // 1.320.0 (static/js/lead.js)
  if(x.kind==='ask')return agentAskOpen(x.id);   // 1.251.0 (static/js/agent-asks.js)
  if((x.kind==='decision'||x.kind==='deferred')&&typeof approvalsDecisionOpen==='function')return approvalsDecisionOpen(x.key);
  if(x.kind==='approval'){if(x.id&&typeof approvalsFocusOn==='function')approvalsFocusOn(x.id);return approvalsOpen()}
  if(x.kind==='task')return boardOpen(x.id);   // 1.301.0: over the page
  if(x.kind==='unsaved')return window.unsavedOpen(x.project);
  if(x.kind==='deploy'&&typeof wdOverview==='function')return wdOverview(x.project||x.id);   // 1.305.0: what failed stands there
  if(x.kind==='deploy'||x.kind==='project')return openProject(x.project||x.id);
  if(x.kind==='check')return approvalsOpen();
}
const HC_BADGE={ask:['Answer','warn'],lead:['Answer','warn'],decision:['Decide','warn'],approval:['Decide','warn'],deploy:['Failed','danger'],check:['Run again','warn'],unsaved:['Not saved','warn'],deferred:['Later','neutral']};
function hcRow(x){
  if(x.kind==='person')return pplRow(x.t,'group');   // 1.259.0: with its tick (static/js/people-tasks.js)
  const s=typeof bvStatus==='function'&&x.t?bvStatus(x.t):null,badge=s?pill(s.text,s.kind):x.at?timeEl(x.at):HC_BADGE[x.kind]?pill(...HC_BADGE[x.kind]):x.kind==='task'?pill('Needs you','warn'):null;
  const row=homeMarked(homeRow(x.title,x.why,badge,()=>hcOpen(x)),x.project||x.t?.project,!x.project);row.dataset.key=x.kind+':'+(x.key||x.id||x.project||x.title);return row;
}
Object.assign(HOME_DRAW,{
  'calm-attention'(c){
    const all=c.plan.attention,panel=homePanel('Needs attention',...typeof nxHomeHead==='function'?nxHomeHead(all):[null,''],all.length);if(all.length)panel.classList.add('is-waiting');
    homeRows(panel,all.map(hcRow),5);
    homeSays(panel,c,HOME_WAITING,all.length,()=>[c.plan.caughtUp?el('p',"You're caught up.",'muted home-none hc-caught'):el('p','Nothing waits for you in what could be read.','muted home-none')]);
    const most=typeof lookMostStrip==='function'?lookMostStrip(c.d.board?.look):null;if(most)panel.append(most);   // 1.273.0 (static/js/look-limit.js)
    return panel;
  },
  'calm-continue'(c){
    const on=c.plan.continueWith;
    if(c.plan.firstUse)return hcWelcome();
    const panel=homePanel('Continue');
    if(on){
      const row=el('div',undefined,'hc-continue-row'),info=el('div',undefined,'hc-continue-info'),go=homeButton('Resume',()=>hcOpen(on.kind==='task'?{kind:'task',id:on.id}:{kind:'project',project:on.id}),'primary sm');
      const words=on.kind==='task'?[typeof bvProject==='function'?bvProject(on.t):'',typeof bvStatus==='function'?bvStatus(on.t).text:''].filter(Boolean).join(' · '):'Your latest project';
      info.append(el('strong',on.title),el('small',words,'muted'));go.setAttribute('aria-label','Resume '+on.title);row.dataset.key=on.kind+':'+on.id;
      row.append(info,go);panel.append(row);
    }
    homeSays(panel,c,['board','list'],!!on,'Nothing open. Start a task or a project with New.');
    return panel;
  },
  'calm-progress'(c){
    const all=c.plan.active,panel=homePanel('In progress',()=>view('board'),'Open board',all.length);
    panel.append(...all.slice(0,5).map(t=>hcRow({kind:'task',id:t.id,title:t.title,why:[typeof bvProject==='function'?bvProject(t):'',t.assignee_label||t.reviewer_label||''].filter(Boolean).join(' · '),t})));
    if(all.length>5)panel.append(el('p',all.length-5+' more on the board','muted small-note'));
    homeSays(panel,c,['board'],all.length,()=>{
      if(!c.plan.workers||c.plan.fresh)return [el('p','Nothing running right now.','muted home-none')];
      const p=el('p','No computer can take a task yet. ','muted home-none');p.append(homeButton("Show what's missing",()=>connections(),'link-button'));return [p];
    });
    return panel;
  },
  'calm-recent'(c){
    const panel=homePanel('Recent changes',()=>view('projects'),'All projects');
    panel.append(...c.plan.recent.map(hcRow));
    homeSays(panel,c,['list','board','deploys'],c.plan.recent.length,'No recent changes.');
    return panel;
  },
  'calm-system'(c){
    const panel=homePanel('Computers',()=>connections(),'All computers'),workers=c.plan.workers,bits=[];
    if(workers)bits.push(c.plan.fresh+' of '+workers.length+(workers.length===1?' worker':' workers')+' reporting');
    if(c.plan.control)bits.push(c.plan.control.running?'the board hands out work':'the board is paused');
    const failing=(c.d.deploys?.projects||[]).reduce((n,p)=>n+(p.homes||[]).filter(h=>h.state==='failed').length,0);
    if(failing)bits.push(failing+(failing===1?' deploy failing':' deploys failing'));
    if(workers?.length)panel.append(el('p',bits.join(' · '),'muted home-line'));
    homeRows(panel,(workers||[]).map(boardWorkerRow),3);
    homeSays(panel,c,['insights'],workers?.length,'No computer has reported work yet. Connect one to hand it tasks.');
    return panel;
  }
});
/* Someone new: nothing to continue yet. */
function hcWelcome(){
  const panel=homePanel('What would you like to do?'),acts=el('div',undefined,'actions start');panel.classList.add('hc-first');
  const say=typeof fpOpen==='function'&&fpMay();   // 1.331.0: one clear way in; the rest stands beside it
  panel.append(el('p',say?'Say what you want to make. You get a short plan to correct first, then a project with its first work.':'Try a practice project first (no agent, no cost, nothing saved), start your own, or connect a computer that already has work.','muted'));
  if(say)acts.append(homeButton('Say what you want to make',()=>fpOpen(),'primary sm'));
  if(typeof exampleOpen==='function')acts.append(homeButton('Try an example',()=>exampleOpen(),say?'sm':'primary sm'));
  if(!say)acts.append(homeButton('Start a project',()=>typeof exampleStartProject==='function'?exampleStartProject():$('new-project').click(),'sm'));
  if($('connections-tab')&&!$('connections-tab').hidden)acts.append(homeButton('Open existing work',()=>connections()));
  panel.append(acts);return panel;
}
if($('home-refresh'))hcNewMenu();
