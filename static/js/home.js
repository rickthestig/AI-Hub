/* Home (one Home since hub 1.285.0). Everything on it is a widget: this script reads the sources the widgets on the page need, each with the
   viewer's own permissions, and draws Home's own panels (hubstore/widgets.py WG_HOME). static/js/widgets.js keeps which ones are on the page and
   where; static/js/home-calm.js has the five a new Home starts with, and the New menu; the rest are below and wait in the picker.

   - A widget says what it reads in HOME_NEEDS and is drawn by HOME_DRAW, so a panel nobody put on the page makes no request.
   - A source that fails says so in the widgets that need it, with a Retry for that one read. Everything else stays.
   - A widget is replaced only when what it shows changed, and never while the keyboard is in it: it is drawn when the keyboard leaves.
   - A widget somebody chose always shows, with one quiet line when it has nothing.
   When the hub cannot say which widgets are on the page (an older hub), Home shows the five it starts with. */
const HOME_EVERY=15000;
const HOME_SOURCES=[['board','board_list','Tasks',{done:5}],['incidents','decision_inbox','Decisions'],['inbox','approvals_inbox','Approvals'],['insights','board_insights','Workers and runs'],
  ['list','list_projects','Projects'],['deploys','deploy_pipelines','Deployments'],['asks','agent_asks_list','Waiting agents'],['people','people_tasks_list','Tasks for people',{done:0}],
  ['leads','leads_waiting','Project leads',{},60000],   // 1.320.0
  ['notes','quick_notes_list','Quick notes',{limit:5}],   // 1.292.0
  ['unsaved','unsaved_list','Work not saved yet',{},60000]];   // the last: at most once a minute
const HOME_WAITING=['board','incidents','inbox','insights','deploys','asks','people','unsaved','leads'];
const HOME_NEEDS={'calm-attention':HOME_WAITING,'calm-continue':['board','list'],'calm-progress':['board','insights'],'calm-recent':['board','list','deploys'],'calm-system':['insights','deploys'],
  'home-totals':['board','inbox'],'home-attention':HOME_WAITING,'home-running':['insights'],'home-queue':['board','insights'],'home-checks':['insights'],'home-deploys':['deploys'],'home-recent':['list'],'home-systems':['insights'],'home-notes':['notes'],'home-canvas':[],
  'home-days':[]};   // 1.296.0: static/js/day-by-day.js reads and draws it
const HOME_START=['calm-attention','calm-continue','calm-progress','calm-recent','calm-system'];
const homeData={},homeState={},homeAt={},homeNodes={};   // what each source said, 'ok' or 'failed', when it was read; and the panel each widget shows now
let homeBusy=false,homeWho=null,homeWatching=false,homeOnPage='';

function homeArranged(){const w=window.AIHubWidgets;return !!(w&&w.arranged&&w.arranged('projects'))}
/* Home's own panels on the page now. */
function homeParts(){const w=window.AIHubWidgets,on=homeArranged()&&w.shown?w.shown('projects'):null;return (on||HOME_START).filter(id=>HOME_NEEDS[id])}
function homeKnown(){   // which widgets are on the page first, so Home is not drawn twice; a slow answer holds nothing up
  const w=window.AIHubWidgets;if(!w||!w.arranged)return Promise.resolve();
  if(!homeWatching){homeWatching=true;w.watch(()=>{   // a widget was put on, taken off or brought back: draw it, and read what it needs
    const now=homeParts().join();if(now===homeOnPage||currentView!=='home')return;
    homePaint();if(homeUse().some(([k])=>!homeState[k]))homeRefresh();
  })}
  return Promise.race([Promise.resolve(w.ready).catch(()=>{}),new Promise(r=>setTimeout(r,1500))]);
}
/* The sources the widgets on the page need and this person may read. The decision inbox holds the approvals, so what waits is read once. */
function homeUse(){
  const parts=homeParts(),may=op=>portalMay(op,homeWho),counts=parts.includes('home-totals');
  const need=new Set(parts.flatMap(id=>HOME_NEEDS[id]));
  if(!counts&&may('decision_inbox'))need.delete('inbox');
  if(typeof agentAskOpen!=='function')need.delete('asks');   // 1.251.0 (static/js/agent-asks.js)
  if(typeof pplRow!=='function')need.delete('people');   // 1.259.0 (static/js/people-tasks.js)
  if(typeof leadGo!=='function')need.delete('leads');   // 1.320.0 (static/js/lead.js)
  if(typeof qnOpen!=='function')need.delete('notes');   // 1.292.0 (static/js/quick-notes.js)
  if(typeof window.unsavedOpen!=='function')need.delete('unsaved');   // 1.277.0 (static/js/unsaved.js)
  return HOME_SOURCES.filter(([k,op])=>need.has(k)&&may(op));
}
function groupHome(board){
  const rows=[...Object.values(board.columns).flat(),...(board.repeating?.open||[]),...(board.items||[]).filter(t=>t.status==='needs_you')];
  const group=states=>{
    const filtered=rows.filter(t=>states.includes(t.status)).sort((a,b)=>Number(!!b.pickup?.alert)-Number(!!a.pickup?.alert));
    return {total:filtered.length,items:filtered.filter((t,i)=>i<5||t.status==='needs_you'||t.pickup?.alert)};
  };
  return {attention:group(['needs_you']),active:group(['underway','review']),queued:group(['todo'])};
}
/* ---- the pieces every panel is made of ---- */
function homeButton(label,action,cls='ghost sm'){
  const b=el('button',label,cls);
  b.type='button';b.onclick=run(action);
  return b;
}
function homePanel(title,action,label,count){
  const panel=el('article',undefined,'panel home-widget'),head=el('div',undefined,'home-head'),h=el('h2',title);
  if(count){h.append(' ');h.append(el('span',String(count),'home-count'))}
  head.append(h);
  if(action){const b=homeButton(label,action);b.setAttribute('aria-label',label+': '+title);head.append(b)}
  panel.append(head);
  return panel;
}
function homeRow(title,detail,badge,action){
  const row=homeButton('',action,'home-row ghost'),copy=el('span');
  copy.append(el('strong',title));if(detail)copy.append(el('small',detail));
  row.append(copy);if(badge)row.append(badge);
  return row;
}
/* 1.295.0: a project's own mark before its name; on a task's row before the line that names the project (static/js/project-groups.js). */
function homeMarked(row,project,small){if(project&&typeof pgBefore==='function'&&row.querySelector)pgBefore(row.querySelector(small?'small':'strong'),project);return row}
/* The first few rows, and the rest behind one line. */
function homeRows(panel,rows,most,rest){
  panel.append(...rows.slice(0,most));
  if(rows.length>most){const more=el('details',undefined,'home-more');more.dataset.keep='more';more.append(el('summary',rest||'Show '+(rows.length-most)+' more'),...rows.slice(most));panel.append(more)}
}
/* What a panel says beside its rows: a source that failed, with its Retry; still reading; or that there is nothing. */
function homeSays(panel,c,keys,rows,nothing){
  const bad=keys.filter(k=>c.failed(k)&&k!=='unsaved');
  for(const k of bad)panel.append(homeFailed(k));
  if(rows||bad.length)return;
  if(keys.some(k=>c.reading(k)&&k!=='unsaved'))panel.append(el('p','Loading…','muted home-none'));
  else panel.append(...(typeof nothing==='string'?[el('p',nothing,'muted home-none')]:nothing()));
}
function homeFailed(key){
  const source=HOME_SOURCES.find(s=>s[0]===key),name=source[2].toLowerCase(),n=el('div',undefined,'home-retry'),b=el('button','Retry','ghost sm');n.setAttribute('role','status');
  b.type='button';b.setAttribute('aria-label','Retry '+name);
  b.onclick=run(async()=>{b.disabled=true;await homeRead(source);homeSaid()});
  n.append(el('span',"We couldn't load "+name+'.'),b);
  return n;
}
/* ---- the panels that wait in the picker (home-calm.js has the ones a Home starts with) ---- */
const HOME_KINDS=[['ask','Agents'],['person','For you'],['approval','Approvals'],['decision','Approvals'],['task','Tasks'],['deploy','Failed deployments'],['check','Checks to run again'],['unsaved','Not saved yet'],['deferred','Deferred']];
const HOME_DRAW={
  'home-days'(){return ddWidget()},   // 1.296.0
  'home-totals'(c){
    const strip=el('div',undefined,'home-totals'),board=()=>view('board'),groups=c.d.board?groupHome(c.d.board):null;
    for(const [label,n,kind,action] of [['Needs you',groups?.attention.total,'warn',board],['In progress',groups?.active.total,'info',board],['Queued',groups?.queued.total,'neutral',board],
      ...(c.may('approvals_inbox')?[['Approvals',c.d.inbox?.waiting?.length,'success',approvalsOpen]]:[])]){
      const b=homeButton('',action,'home-total ghost');b.append(el('span',label),el('strong',n==null?'–':String(n),n?'home-'+kind:''));strip.append(b);
    }
    for(const k of ['board','inbox'])if(c.failed(k))strip.append(homeFailed(k));
    return strip;
  },
  'home-attention'(c){
    const all=[...c.plan.attention,...(c.d.incidents?.deferred||[]).map(e=>({kind:'deferred',key:e.key,title:e.what||'Deferred decision',why:'until '+new Date(e.deferred_until*1000).toLocaleString()}))];
    const panel=homePanel('Needs attention, by kind',...typeof nxHomeHead==='function'?nxHomeHead(c.plan.attention):[null,''],c.plan.attention.length),groups=new Map();
    for(const x of all){const g=HOME_KINDS.find(k=>k[0]===x.kind)?.[1]||'Other';groups.set(g,[...(groups.get(g)||[]),x])}
    for(const g of new Set(HOME_KINDS.map(k=>k[1]))){
      const xs=groups.get(g);if(!xs)continue;
      const box=el('section',undefined,'home-group');box.append(el('h3',g+' ('+xs.length+')'));homeRows(box,xs.map(hcRow),4);panel.append(box);
    }
    homeSays(panel,c,HOME_WAITING,all.length,"You're caught up.");
    const most=typeof lookMostStrip==='function'?lookMostStrip(c.d.board?.look):null;if(most)panel.append(most);   // 1.273.0: where agents start nothing new until you decide (static/js/look-limit.js)
    return panel;
  },
  'home-running'(c){
    const runs=c.d.insights?.runs||[],panel=homePanel('Running now',()=>view('board'),'All tasks',runs.length);
    homeRows(panel,runs.map(r=>{
      const bits=[r.phase,r.model,r.limit&&r.used+'/'+r.limit+' requests',r.retries&&r.retries+' retries',r.fixes&&r.fixes+' fixes',r.checkpoint_at&&'Draft saved '+ago(r.checkpoint_at)];
      const from=c.at.insights-1000*r.elapsed,timer=pill(homeElapsed(from),r.limit&&r.used>=r.limit?'warn':'info');timer.dataset.started=String(from);
      return homeRow(r.title,bits.filter(Boolean).join(' · '),timer,()=>boardOpen(r.id));
    }),6);
    homeSays(panel,c,['insights'],runs.length,'Nothing running right now.');
    return panel;
  },
  'home-queue'(c){
    const panel=homePanel('Work queue',()=>view('board'),'Open board'),running=new Set((c.d.insights?.runs||[]).map(r=>r.id));
    const tasks=c.d.board?Object.values(groupHome(c.d.board)).flatMap(g=>g.items).filter(t=>!running.has(t.id)&&t.status!=='needs_you'):[];
    homeRows(panel,tasks.map(t=>{
      const alert=t.pickup?.alert,why=alert==='unclaimed'?'Waiting for pickup':alert==='stalled'?'Worker check-in overdue':'';
      return homeRow(t.title,why||t.note||t.assignee_label||t.project||'Unassigned',pill(BOARD_COLS.find(([k])=>k===t.status)?.[1]||t.status,alert?'warn':BOARD_PILL[t.status]),()=>boardOpen(t.id));
    }),7);
    homeSays(panel,c,['board'],tasks.length,running.size?'Every open task is running.':'No open tasks. New starts one.');
    return panel;
  },
  'home-checks'(c){
    const checks=c.d.insights?.checks||[],panel=homePanel('Integration checks',c.may('approvals_inbox')?approvalsOpen:null,'Approvals',checks.length);
    homeRows(panel,checks.map(x=>homeRow(x.project,'Revision '+x.revision+' · '+x.count+' staged · '+ago(x.checked),pill(x.stale?'Retest':'Worker passed',x.stale?'warn':'success'),approvalsOpen)),5);
    homeSays(panel,c,['insights'],checks.length,'No change waits with a check.');
    return panel;
  },
  'home-deploys'(c){   // 1.159.0: saved, pulled, tested and live, and the step that failed (hubstore/deploy_steps.py)
    const panel=homePanel('Deploys',()=>view('projects'),'All projects'),rows=[];
    for(const p of c.d.deploys?.projects||[])for(const h of p.homes||[]){
      const coming=h.state==='approval'&&h.parts,steps=coming?coming.words:(h.steps||[]).filter(x=>x.state!=='done').map(x=>x.step+' '+x.state).join(' · ');   // 1.241.1: a save still coming in parts asks nothing of anybody
      const detail=(h.failed_step?'Failed at '+h.failed_step+' · ':'')+'Revision '+p.revision+(p.homes.length>1?' on '+h.label:'')+(steps?' · '+steps:'');
      rows.push([h.state==='failed',homeMarked(homeRow(p.name,detail,pill(coming?'saving':h.state,h.state==='live'?'success':h.state==='failed'?'danger':'info'),()=>typeof wdOverview==='function'?wdOverview(p.project):openProject(p.project)),p.project)]);
    }
    homeRows(panel,rows.sort((a,b)=>b[0]-a[0]).map(r=>r[1]),5);
    homeSays(panel,c,['deploys'],rows.length,'No project deploys from this hub yet.');
    return panel;
  },
  'home-recent'(c){
    const list=[...(c.d.list||[])].filter(p=>!p.archived).sort((a,b)=>b.updated-a.updated).slice(0,5),panel=homePanel('Recent projects',()=>view('projects'),'All projects');
    for(const p of list){
      const entry=el('div',undefined,'home-project');entry.append(homeMarked(homeRow(p.name,'Revision '+p.revision,timeEl(p.updated),()=>openProject(p.id)),p.id));
      if(c.may('board_task_add')){const start=el('button','New task','ghost sm');start.type='button';start.setAttribute('aria-label','New task for '+p.name);start.onclick=busyHandler(start,()=>homeContinueProject(p.id));entry.append(start)}
      panel.append(entry);
    }
    homeSays(panel,c,['list'],list.length,'Create a project to start sharing work.');
    return panel;
  },
  'home-systems'(c){
    const g=c.d.insights,panel=homePanel('Workers and orchestration',()=>openHubSettings('infrastructure'),'Infrastructure');
    if(g?.control){
      const k=g.control,configure=()=>openHubSettings('tasks','board-settings'),describe=e=>e.backend==='none'?'Not set up':e.backend+' · '+(e.model||'Default model');
      panel.append(homeRow('Board',k.parallel+' slots · '+k.review+' review · '+k.max_fixes+' fix rounds',pill(k.running?'Enabled':'Paused',k.running?'success':'warn'),configure),
        homeRow('Controller',describe(k.controller)+' · fallback '+describe(k.fallback),pill(k.controller.backend==='none'?'Set up':'Configured','info'),configure));
    }
    homeRows(panel,(g?.workers||[]).map(boardWorkerRow),4);
    homeSays(panel,c,['insights'],g?.workers?.length,'No worker reports yet.');
    return panel;
  },
  'home-canvas'(){return cvHomePanel()}   // 1.294.0: one canvas of a project, drawn small (static/js/canvas-view.js)
};
/* ---- drawing ---- */
function homePaint(){
  if(currentView!=='home'||typeof wpShowing==='function'&&wpShowing())return;
  const box=$('home-overview'),parts=homeParts();if(!box)return;
  homeOnPage=parts.join();
  const use=new Set(homeUse().map(s=>s[0])),ok={};for(const k of use)if(homeState[k]==='ok')ok[k]=true;
  const c={d:Object.fromEntries(Object.entries(homeData).filter(([k])=>use.has(k)||homeState[k]==='ok')),at:homeAt,may:op=>portalMay(op,homeWho),failed:k=>use.has(k)&&homeState[k]==='failed',reading:k=>use.has(k)&&!homeState[k]};
  c.plan=hcPlan(c.d,ok,use);
  const map={};
  for(const id of parts){
    const was=homeNodes[id],now=HOME_DRAW[id](c);now.dataset.part=id;
    if(was&&was.isConnected!==false){
      for(const d of was.querySelectorAll?.('details[data-keep]')||[])if(d.open){const same=now.querySelector('details[data-keep="'+d.dataset.keep+'"]');if(same)same.open=true}   // what was open stays open
      if(was.contains(document.activeElement)){if(!was.homeWaits){was.homeWaits=true;was.addEventListener('focusout',()=>setTimeout(()=>{was.homeWaits=false;homePaint()},50),{once:true})}map[id]=was;continue}
      if(was.isEqualNode?.(now)){map[id]=was;continue}
    }
    map[id]=homeNodes[id]=now;
  }
  for(const id of Object.keys(homeNodes))if(!map[id])delete homeNodes[id];
  if(homeArranged()){if(box.childElementCount)box.replaceChildren();AIHubWidgets.panels('projects',map)}
  else{
    let grid=box.querySelector('.home-grid');if(!grid){grid=el('div',undefined,'home-grid');box.replaceChildren(grid)}
    grid.replaceChildren(...parts.map(id=>map[id]));
  }
}
function homeSaid(){
  const bad=homeUse().filter(([k])=>k!=='unsaved'&&homeState[k]==='failed').length;
  $('home-state').textContent=bad?'Some parts could not load.':'Updated '+(typeof fmtTime==='function'?fmtTime(new Date()):new Date().toLocaleTimeString());
}
/* Settings, Approvals says how many wait in its name: it follows what Home read. */
function homeWaitingSaid(key,got){
  if(typeof approvalsCount!=='function'||key!=='inbox'&&key!=='incidents'||!got)return;
  approvalsCount(key==='inbox'?got.count:[...(got.incidents||[]),...(got.deferred||[])].reduce((n,i)=>n+(i.waiting||0),0));
}
async function homeRead([key,op,,args={}]){
  try{homeData[key]=await api(op,args,typeof portalDeadline==='function'?portalDeadline():undefined);homeState[key]='ok';homeWaitingSaid(key,homeData[key])}
  catch(e){homeState[key]='failed'}
  homeAt[key]=Date.now();homePaint();
}
async function homeRefresh(){
  if(typeof wpShowing==='function'&&wpShowing())return;   // 1.244.0: a page of widgets is open over Home (static/js/widget-pages.js)
  if(homeBusy||currentView!=='home'||document.hidden)return;
  const box=$('home-overview'),state=$('home-state'),reload=$('home-refresh');if(!box)return;
  homeBusy=true;reload.disabled=true;
  try{
    homeWho=await portalWho();
    if(!homeWho){box.replaceChildren();state.textContent='Could not verify your session. Refresh to reconnect.';return}
    const add=$('home-task');if(add)add.onclick=busyHandler(add,()=>homeContinueProject());
    await homeKnown();
    homePaint();
    await Promise.all(homeUse().filter(([k,,,,every])=>!every||homeState[k]!=='ok'||Date.now()-homeAt[k]>=every).map(homeRead));
    homeSaid();
  }catch(e){state.textContent='Home could not load. Refresh to retry.'}
  finally{homeBusy=false;reload.disabled=false}
}
async function homeContinueProject(project=''){
  const who=await portalWho();
  if(!who||!portalMay('board_task_add',who))throw Error('Task creation is unavailable.');
  const signal=portalDeadline();
  const [choices,queue,settings]=await Promise.all([api('list_projects',{},signal),api('board_list',{done:0},signal),portalMay('board_settings',who)?api('board_settings',{},signal):null]);
  const available=choices.filter(p=>!p.archived).map(p=>[p.id,p.name]);
  if(!available.length)throw Error('Create a project first.');
  if(project&&!available.some(([id])=>id===project))throw Error('Project unavailable. Refresh Home.');
  boardAdd({available,queue,settings,project});
}
function homeElapsed(from){const s=Math.max(0,Math.floor((Date.now()-from)/1000));return Math.floor(s/60)+'m '+String(s%60).padStart(2,'0')+'s'}
function homeClock(){
  if(currentView!=='home'||document.hidden)return;
  for(const n of document.querySelectorAll('#home-view [data-started]'))n.textContent=homeElapsed(Number(n.dataset.started));
}
if($('home-tab')){
  setInterval(homeClock,1000);
  $('home-tab').onclick=()=>view('home');
  $('home-refresh').onclick=()=>homeRefresh();
  setInterval(()=>{if(currentView==='home'&&!document.hidden)homeRefresh()},HOME_EVERY);
  document.addEventListener('visibilitychange',()=>homeRefresh());
}
