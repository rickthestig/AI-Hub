/* The agent board (hub 1.61.0; its own view with tabs Tasks, Agents, Leader and settings, Agent results since hub 1.62.0; hubstore/board.py,
   docs/agent-board.md). The backlog in columns (To do, Underway, Review, Needs you, Done, Cancelled); adding an item, which the leader breaks
   into tasks before they reach the columns (hub 1.73.0: items show apart, above the columns, while they are broken down and while their tasks
   run; a small item becomes one task); a task's whole story with Send back with a fix, Approve, Cancel, Mark done, Back to To do and Remove; the agents installed
   on your computers with their models (hub 1.64.0: what each AI Hub client reports), to add as a worker or the supervisor; the roster of agents
   that may take board work (supervisor or worker, a computer or any computer that has the agent, agent, model, preference, limit, projects)
   with each one's usage left and uptime; the settings, the leader and the fallback leader (an agent and model on one of your computers, or a
   model API: an API key goes into a password box, is stored sealed and is never shown again); and what each agent last did, with a reply that
   hands the fix back to its computer.
   The columns and the results refresh every 20 s while the Board shows; the roster and the settings redraw on opening the view and after a
   save, so an edit in progress is never wiped. Nothing here uses innerHTML: every text the hub sends is set as text.
   Hub 1.89.0: the columns are To do, Underway, Review and Needs you, each scrolling on its own; finished work sits on a Completed row under
   them (newest first, Show more) and on the Completed tab (by project, each task on its own, repeating jobs, with a search); runs of
   repeating jobs (README refreshes, dependency scans, anything added with repeating) wait in one folded Repeating jobs group; and each
   project's Overview has a Board work panel with its open and finished board work. */
const BOARD_COLS=[['todo','To do'],['underway','Underway'],['review','Review'],['needs_you','Needs you'],['done','Done'],['cancelled','Cancelled']];
const BOARD_OPEN_COLS=BOARD_COLS.slice(0,4);   // hub 1.89.0: Done and Cancelled moved to the Completed row and the Completed tab
const BOARD_PILL={todo:'neutral',underway:'info',review:'info',needs_you:'warn',done:'success',cancelled:'neutral'};
const BOARD_WORDS={running:'Hand board tasks to agents',review:'Who reviews finished work',max_fixes:'Fix rounds before a task moves up (a supervisor\'s: to you)',
  worker_attempts:'Maximum worker attempts including the first (failed or expired work)',
  lease_minutes:'Retry interrupted work after missed heartbeats (minutes, 0 disables retries). Use only for repeatable tasks.',
  checkin_minutes:'Offer a task elsewhere when nobody takes it within (minutes)',min_left:'Skip an agent with less usage left than (percent)',
  parallel:'Board tasks out at once, in all',add_by:'Who may add tasks',people_need_yes:"Other people's tasks wait for a maintainer's yes",
  pick_by:'Pick among agents that can take a task by',usually_on:'A leader picked by itself runs on a computer online at least (percent of the week)',
  mostly_online:'Workers and supervisors run on computers online at least (percent of the week; 0 for any)',
  ask_first:'Ask on the computer before board work runs (otherwise it runs in the background, with no question or notification)',
  any_agent:'When no sub agent on the list can take a task, any agent on your computers may (one task at a time on each, or several OpenCode containers in a Docker project, only where its AI Hub client is aihub-1.33.0 or newer)',
  use_tools:"Use tools: give board work the commands and MCP servers its leader names (added to the project's list without asking; off: only the hub's own tools)",
  merge_reviewed:"Merge each task's work into the project by itself once its run and review are done (off: it waits in Approvals; deploying always asks)",
  opencode_stacks:'OpenCode containers one computer may run at once (Docker projects)',
  ui_review:"The reviewer reads the code itself, and checks the UI of work that changes one with your hub's UI skills as the bar",
  skill_hints:"Name the skills from your hub's skill store that may fit each task in its prompt"};   // hub 1.110.0   // hub 1.105.0   // hub 1.98.0 (ask_tools, 1.87.0, is gone)
const BOARD_TOOL_KINDS=[['command','Command'],['mcp','MCP server'],['network','Network host'],['credential','Credential (a variable name, never its value)']];
const BOARD_TOOL_STATES={needs_ok:['Needs your OK','warn'],approved:['Added','success'],declined:['Declined: runs without the new ones','danger'],nothing_new:['Nothing new','success'],not_asked:['Not approved: asking is off','neutral'],not_used:['Not used: Use tools is off','neutral']};
const BOARD_FOLDER_STATES={needs_ok:['Needs your OK','warn'],allowed:['Allowed','success'],declined:['Declined','neutral']};   // hub 1.98.0
const BOARD_CHOICES={leader:"The leader: all of an item's finished tasks in one review",worker:'A worker, each task on its own',strong:'The supervisor, each task on its own',off:'Nobody: done when it is finished',owner:'Only you',maintainers:"A project's maintainers",
  members:'Project members (not viewers)',none:'None',api:'A model API with your key',local:'A model on this server or your own network (no key needed)',
  computer:'An agent on one of your computers (Claude Code, Codex, OpenCode …)',preference:'Your preference, then usage left',usage:'Usage left, then your preference'};
const BOARD_LEADERS=[['controller','Leader','Breaks every new item into tasks, sizes them and puts them in order.'],
  ['fallback','Fallback leader','Does the same when the leader is not available or has just failed on an item.']];
const BOARD_TIERS=[['worker','Worker (a lesser model: small tasks and reviews)'],['strong','Supervisor (big tasks, and what fails review)']];
const BOARD_PRIORITY=[['1','First'],['2','Normal'],['3','Later']];
let boardDoneShown=8;   // hub 1.89.0: how many finished cards the Completed row shows (Show more adds a dozen, up to 100)
let boardTasks=new Map(),boardAgentsState=null,boardSettingsState=null,boardBusy=false,boardEditing='';
const boardFoldShut=new Set(),boardFoldMore=new Set(),BOARD_FOLD_SHOWN=6;   // hub 1.108.0: To do folds by item and task group; which you closed or opened up
function bField(label,input){const l=el('label',label);l.append(input);return l}
function bInput(value,ph,max=200,type='text'){const i=document.createElement('input');i.type=type;i.value=value??'';i.placeholder=ph||'';i.maxLength=max;i.autocomplete=type==='password'?'new-password':'off';i.spellcheck=false;return i}
function bNum(value,min,max){const i=document.createElement('input');i.type='number';i.min=min;i.max=max;i.step=1;i.value=value??'';return i}
function bArea(value,ph,max){const t=document.createElement('textarea');t.value=value||'';t.placeholder=ph||'';t.maxLength=max;t.rows=4;return t}
function bSelect(options,value,multi){const s=document.createElement('select');if(multi)s.multiple=true;for(const [v,t] of options){const o=new Option(t,v);o.selected=multi?(value||[]).includes(v):v===String(value??'');s.append(o)}return s}
function bCheck(label,checked){const i=document.createElement('input');i.type='checkbox';i.checked=!!checked;const l=el('label');l.append(i,' '+label);return [l,i]}
function bButton(text,cls,fn){const b=el('button',text,cls||'sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
function bPre(text){const p=el('pre',text,'preview-text board-pre');return p}
const bProjects=()=>(typeof projects!=='undefined'&&Array.isArray(projects)?projects:[]).filter(p=>!p.archived).map(p=>[p.id,p.name]);
const bPct=v=>v==null?'not reported':Math.round(v)+'% left';
const bUp=v=>v==null?'':'online '+Math.round(v*100)+'% of the week';
/* The agents installed on your computers (hub 1.64.0): [{agent, name, models, computers: [{target, label, listening, uptime, models, unattended}]}] */
const bInstalled=()=>boardAgentsState?.installed||boardSettingsState?.installed||[];
const bAgentName=a=>bInstalled().find(x=>x.agent===a)?.name||(typeof NOW_NAMES!=='undefined'&&NOW_NAMES[a])||a;
function bModels(agent,target){
  const d=bInstalled().find(x=>x.agent===agent);if(!d)return [];
  const pcs=target?d.computers.filter(p=>p.target===target):d.computers;
  return [...new Set(pcs.flatMap(p=>p.models||[]))];
}
let bListN=0;
function bModelInput(value,ph){   // a text box with the agent's models to pick from (any other name may be typed)
  const i=bInput(value,ph,100),list=document.createElement('datalist');list.id='board-models-'+(++bListN);i.setAttribute('list',list.id);
  i.setModels=models=>list.replaceChildren(...models.map(m=>new Option(m,m)));
  const l=el('span',undefined,'board-model');l.append(i,list);i.wrap=l;return i;
}
function bAgentSelect(value,empty){   // the installed agents, by name, with how many computers have each
  const opts=bInstalled().map(d=>[d.agent,(d.name||bAgentName(d.agent))+' ('+d.computers.length+' computer'+(d.computers.length===1?'':'s')+(d.models.length?', '+d.models.length+' model'+(d.models.length===1?'':'s'):'')+')']);
  if(value&&!opts.some(o=>o[0]===value))opts.push([value,bAgentName(value)+' (not reported by any computer now)']);
  return bSelect([...(empty?[['',empty]]:[]),...opts],value||'');
}
function boardPanel(){
  let box=$('board-panel');
  if(box)return box;
  box=el('article',undefined,'panel');box.id='board-panel';box.hidden=true;   // shown once the hub answers (an older hub has no board)
  const head=el('div',undefined,'panel-heading'),t=el('div');
  t.append(el('h2','Tasks'),el('p','Add what you want done: the leader breaks each item into tasks before they reach the board, and a small item stays one task. A worker on a lesser model takes the small tasks and reviews the work; the supervisor takes the big ones and whatever keeps failing review. Work goes to the agent you prefer that can take it now, then the one with the most usage left.','muted small-note'));
  const acts=el('div',undefined,'actions');
  acts.append(bButton('Add','sm primary',()=>boardAdd()),
    bButton('Look now','sm ghost',async()=>{await api('board_run_now');await boardRefresh(true)}));
  head.append(t,acts);
  const sum=el('p','','muted small-note board-summary');sum.id='board-summary';
  const items=el('section',undefined,'board-items');items.id='board-items';items.hidden=true;items.setAttribute('aria-label','Items');
  const ih=el('h3',undefined,'board-col-head');ih.append(el('span','Items'),el('span','0','board-count'));
  const il=el('div',undefined,'board-item-list');il.setAttribute('role','list');items.append(ih,il);
  const runs=boardRunsSection();   // hub 1.89.0: runs of repeating jobs wait here, folded, instead of in the columns
  const cols=el('div',undefined,'board-cols');cols.id='board-cols';
  for(const [k,name] of BOARD_OPEN_COLS){
    const c=el('section',undefined,'board-col');c.dataset.col=k;c.setAttribute('aria-label',name);
    const h=el('h3',undefined,'board-col-head');h.append(el('span',name),el('span','0','board-count'));
    const list=el('div',undefined,'board-list');list.setAttribute('role','list');
    c.append(h,list);cols.append(c);
  }
  box.append(head,sum,items,runs,boardDependencies(),cols,boardDoneSection());
  const view=$('board-view');view.append(box);
  setTimeout(()=>boardPagePanel(),0);   // hub 1.89.0: the Completed tab's panel, made once the Tasks panel is in place
  for(const [id,title,note] of [['board-roster','Sub agents','The agents that take board work, in the order you prefer them (Move up, Move down). Of those that can take a task now (listening, under their limit, on a computer online enough that has the agent and model it names), the board picks the first in your order, then the one with the most usage left. When none of them can take a task, any agent on your computers may (Settings, Tasks and board).'],
    ['board-settings','Leader and settings','The leader breaks every new item into tasks before they reach the board, and once an item\'s tasks are finished it reviews them all in one go; the fallback does both when the leader is not available. With neither set up, the supervisor on Sub agents does it. The hub itself hands the tasks out and checks in on them.']]){
    const p=el('article',undefined,'panel');p.id=id;p.hidden=true;p.append(el('h2',title),el('p',note,'muted small-note'),el('div'));
    const slot=id==='board-settings'&&typeof settingsSlot==='function'&&settingsSlot('board-settings');   // 1.74.0: on Settings, Tasks and board
    (slot||view).append(p);
  }
  if(typeof settingsSlot==='function'&&settingsSlot('board-settings')&&!$('board-moved')){   // say where the leader and settings went, under Agents
    const n=el('p',undefined,'muted small-note moved-note');n.id='board-moved';
    const go=el('button','Settings, Tasks and board','link-button');go.type='button';go.dataset.settingsLink='tasks';
    n.append('The leader, the fallback and the board\'s settings are in ',go,'.');view.append(n);
  }
  let wasOff=true;   // the Tasks tab was just picked: look at once (only on that change, since the tabs re-mark panels often)
  new MutationObserver(()=>{const off=box.classList.contains('tab-off');if(wasOff&&!off)setTimeout(()=>boardRefresh(),0);wasOff=off}).observe(box,{attributes:true,attributeFilter:['class']});
  return box;
}
function resultsPanel(){
  let box=$('board-results');
  if(box)return box;
  box=el('article',undefined,'panel');box.id='board-results';box.hidden=true;
  box.append(el('h2','What agents last did'),el('p','The result each agent sent when it last finished (computers with client aihub-1.27.0 or newer send it). Reply to have that agent fix something: your message goes back to the same computer as a quick task, with its result, and runs there under that computer\'s own rules.','muted small-note'));
  const list=el('div',undefined,'rows');list.id='results-list';
  box.append(list);
  boardPanel();$('board-view').append(box);
  return box;
}
function boardLabel(t){
  const bits=[];
  if(t.kind==='product'){
    const n=Object.values(t.parts||{}).reduce((a,b)=>a+b,0),done=(t.parts||{}).done||0;
    const where={needs_you:'Needs you',done:'Done',cancelled:'Cancelled'}[t.status];
    bits.push(where||(n?`${done} of ${n} tasks done`:'Being broken into tasks'));if(where&&n)bits.push(`${done} of ${n} tasks done`);
  }else{
    if(t.size==='big')bits.push('Big');
    if(t.product&&boardTasks.has(t.product))bits.push('Part of '+boardTasks.get(t.product).title);
  }
  if(t.priority===1)bits.push('First');else if(t.priority===3)bits.push('Later');
  if(t.kind==='product'&&t.stage==='breakdown'&&t.reviewer_label)bits.push(t.reviewer_label);
  else if(t.kind==='product'&&t.stage==='review'&&t.reviewer_label)bits.push('Reviewing its tasks: '+t.reviewer_label);   // hub 1.79.0: one review of the whole item
  else if(t.status==='review'&&t.reviewer_label)bits.push('Review: '+t.reviewer_label);
  else if(t.assignee_label)bits.push(t.assignee_label);
  if(t.needs_yes)bits.push('Waits for your yes');
  if(t.paused)bits.push('Paused');   // hub 1.108.0
  if(t.group)bits.push('Task group '+t.group);
  if(t.tools?.state==='needs_ok')bits.push('Needs your OK on tools');   // hub 1.87.0
  if(t.ask&&!boardSettingsState?.ask_first)bits.push('Asks on the computer first');
  return bits.join(' · ');
}
function boardCard(t){
  const b=el('button',undefined,'board-card'+(t.paused?' board-card-paused':''));b.type='button';b.setAttribute('role','listitem');b.dataset.id=t.id;
  b.append(el('strong',t.title,'board-title'));
  const meta=boardLabel(t);if(meta)b.append(el('small',meta,'muted'));
  if(t.depends?.length)b.append(el('small',t.depends.length+' prerequisite'+(t.depends.length===1?'':'s'),'muted'));
  if(t.note)b.append(el('small',t.note,'board-note'));
  b.append(timeEl(t.updated,undefined,t.status==='done'?'finished ':''));
  b.onclick=run(()=>boardOpen(t.id));
  return b;
}
async function boardRefresh(drawSettings){
  if(boardBusy||document.hidden||currentView!=='board')return;
  boardBusy=true;
  try{
    const w=typeof portalWho==='function'?await portalWho():null;
    if(typeof portalMay==='function'&&!portalMay('board_list',w))return;
    const b=await api('board_list',{done:30}).catch(()=>null);
    const box=boardPanel();
    if(!b){box.hidden=true;return}
    box.hidden=false;
    boardTasks=new Map();for(const t of b.items||[])boardTasks.set(t.id,t);for(const k in b.columns)for(const t of b.columns[k])boardTasks.set(t.id,t);
    const items=$('board-items'),live=(b.items||[]).filter(t=>!['done','cancelled'].includes(t.status));   // finished items are on the Completed row (1.89.0)
    items.hidden=!live.length;items.querySelector('.board-count').textContent=String(live.length);
    items.querySelector('.board-item-list').replaceChildren(...live.map(boardCard));
    boardRunsDraw(b.repeating);
    boardDependenciesDraw();
    for(const [k] of BOARD_OPEN_COLS){
      const col=box.querySelector(`.board-col[data-col="${k}"]`),rows=b.columns[k]||[];
      col.querySelector('.board-count').textContent=String(b.counts[k]||0);
      const list=col.querySelector('.board-list');
      list.replaceChildren(...(rows.length?(k==='todo'?boardTodoFolds(rows):rows.map(boardCard)):[el('p',k==='todo'?'Nothing waiting.':'—','muted small-note board-empty')]));
      col.classList.toggle('board-col-quiet',(k==='cancelled'||k==='needs_you')&&!rows.length);
    }
    const c=b.counts,ic=b.item_counts||{},open=c.todo+c.underway+c.review,you=c.needs_you+(ic.needs_you||0)+(b.repeating?.counts?.needs_you||0),broken=ic.todo||0;
    $('board-summary').textContent=[open?`${open} open`:'Nothing open',broken?`${broken} being broken into tasks`:'',you?`${you} need${you===1?'s':''} you`:'',c.underway?`${c.underway} with an agent`:''].filter(Boolean).join(' · ');
    await boardDoneDraw(b.completed_total);
    if(drawSettings||!boardAgentsState){await boardRoster();await boardSettings()}
    if(typeof portalMay!=='function'||portalMay('agent_results_list',w))await boardResults();
    boardInsights(w);
  }finally{boardBusy=false}
}
/* hub 1.108.0 (Erek, Dec 15: "To do's need to scale better"): To do folds by item, and inside an item by task group, so a long To do
   stays readable. A fold shows its first few cards and Show more opens the rest; a fold you close stays closed across refreshes. A short To do
   with tasks of one item only stays a plain list. */
function boardTodoFolds(rows){
  const keyOf=t=>t.product||'',byItem=new Map();
  for(const t of rows){if(!byItem.has(keyOf(t)))byItem.set(keyOf(t),[]);byItem.get(keyOf(t)).push(t)}
  if(rows.length<=BOARD_FOLD_SHOWN&&byItem.size<=1&&!rows.some(t=>t.group))return rows.map(boardCard);
  const out=[];
  for(const [item,ts] of byItem){
    const it=item&&boardTasks.get(item),name=item?(it?.title||'An item'):'Tasks on their own';
    const f=el('details',undefined,'board-fold');f.open=!boardFoldShut.has(item||'-');
    f.ontoggle=()=>{f.open?boardFoldShut.delete(item||'-'):boardFoldShut.add(item||'-')};
    const sum=el('summary');sum.append(el('span',name,'board-fold-name'),el('span',String(ts.length),'board-count'));
    const waiting=ts.filter(t=>/^Waits for the tasks/.test(t.note||'')).length,paused=ts.filter(t=>t.paused||/^Paused/.test(t.note||'')).length;
    const why=[it?.paused?'paused':'',paused&&!it?.paused?paused+' paused':'',waiting?waiting+' waiting on others':''].filter(Boolean).join(' · ');
    if(why)sum.append(el('small',why,'muted board-fold-why'));
    f.append(sum);
    const groups=new Map();for(const t of ts){const g=t.group||'';if(!groups.has(g))groups.set(g,[]);groups.get(g).push(t)}
    const cards=[];
    for(const [g,gs] of groups){
      if(!g){cards.push(...gs.map(boardCard));continue}
      const box=el('div',undefined,'board-group');box.setAttribute('role','group');box.setAttribute('aria-label','Task group '+g);
      box.append(el('small','Task group '+g+': one agent does these together','muted board-group-head'),...gs.map(boardCard));cards.push(box);
    }
    const shown=boardFoldMore.has(item||'-')?cards:cards.slice(0,BOARD_FOLD_SHOWN);
    f.append(...shown);
    if(cards.length>shown.length){
      const more=el('button',`Show ${cards.length-shown.length} more`,'link-button board-fold-more');more.type='button';
      more.onclick=()=>{boardFoldMore.add(item||'-');more.replaceWith(...cards.slice(shown.length))};f.append(more);
    }
    out.push(f);
  }
  return out;
}
// Keep these disclosures outside the lists replaced by the board's regular refresh.
function boardInsights(w){
  const allowed=(w?.hub_account||w?.role==='owner')&&portalMay('board_insights',w);
  for(const [key,parent,title] of [['workers','board-roster','Worker health'],['results','board-results','Results (30 days)']]){
    const box=$(parent),id='board-insights-'+key,old=$(id);
    if(!allowed){old?.remove();continue}
    if(!box||old)continue;
    const section=el('details',undefined,'board-result'),bar=el('div',undefined,'panel-heading'),status=el('p','','muted small-note'),rows=el('div',undefined,'rows');
    section.id=id;
    status.setAttribute('role','status');
    const refresh=el('button','Refresh','sm ghost');
    refresh.type='button';
    refresh.setAttribute('aria-label','Refresh '+title.toLowerCase());
    async function load(){
      if(refresh.disabled||!section.isConnected)return;
      refresh.disabled=true;
      status.textContent='Loading...';
      try{
        const data=(await api('board_insights',{}))[key];
        rows.replaceChildren(...data.map(key==='workers'?boardWorkerRow:boardResultRow));
        status.textContent=key==='workers'?(data.length?'Host capacity and Docker availability':'No workers have reported yet.'):(data.length?'First pass counts tasks completed without fixes.':'No tasks completed in the last 30 days.');
      }catch{
        rows.replaceChildren();
        status.textContent='Could not load this report. Try refreshing.';
      }finally{refresh.disabled=false}
    }
    refresh.onclick=load;
    section.ontoggle=()=>{if(section.open)load()};
    bar.append(status,refresh);
    section.append(el('summary',title),bar,rows);
    box.lastElementChild.before(section);
  }
}
function boardInsightRow(label,description,badge){
  const row=el('div',undefined,'token-row'),info=el('div',undefined,'row-info'),title=el('div',undefined,'row-title');
  title.append(el('strong',label));
  if(badge)title.append(badge);
  info.append(title,el('small',description));
  row.append(info);
  return row;
}
function boardWorkerRow(r){
  const reasons={missing:'Docker missing',unavailable:'Engine offline',denied:'Access denied',root:'Requires non-root user',unsupported:'Unsupported engine',stale:'Report outdated'};
  const badge=pill(r.ready?'Docker ready':reasons[r.reason]||'Docker unavailable',r.ready?'success':'warn');
  const specs=[r.opencode_stack&&'OpenCode stack',r.busy+' active',r.containers&&r.reason!=='stale'&&r.containers.build+' builds / '+r.containers.opencode+' OpenCode / '+r.containers.gateway+' gateways',r.cpus&&r.cpus+' CPUs',r.memory_mb&&fmtBytes(r.memory_mb*1048576)+' RAM',r.load!=null&&Math.round(r.load)+'% load',r.ready&&r.profiles.join(', ')];
  const row=boardInsightRow(r.label,specs.filter(Boolean).join(' \u00b7 '),badge);
  row.querySelector('small').append(' \u00b7 ',timeEl(Date.now()/1000-r.age,'','Reported '));
  return row;
}
function boardResultRow(r){
  const duration=r.mean_minutes<1?'<1 min':Math.round(r.mean_minutes)+' min';
  return boardInsightRow(r.label,r.completed+' completed \u00b7 '+r.first_pass+' on first pass \u00b7 '+duration+' average');
}
/* ---- one task ---- */
function boardDialog(){
  let d=$('board-task-dialog');
  if(d)return d;
  d=el('dialog',undefined,'wide');d.id='board-task-dialog';d.setAttribute('aria-labelledby','board-task-title');
  const head=el('div',undefined,'dialog-head'),title=el('h2'),meta=el('p',undefined,'muted');title.id='board-task-title';meta.id='board-task-meta';head.append(title,meta);
  const body=el('div',undefined,'dialog-body');body.id='board-task-body';
  const acts=el('div',undefined,'actions');acts.id='board-task-actions';
  d.append(head,body,acts);d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});document.body.append(d);
  return d;
}
async function boardOpen(id){
  const t=await api('board_task_get',{id}),d=boardDialog();
  $('board-task-title').textContent=t.title;
  const meta=$('board-task-meta');meta.replaceChildren(pill(BOARD_COLS.find(c=>c[0]===t.status)?.[1]||t.status,BOARD_PILL[t.status]));
  const bits=[boardLabel(t),'added by '+t.created_by_label].filter(Boolean);
  if(t.intent==='deploy')bits.push('Deployment requires approval');
  if(t.intent==='profile')bits.push('Profile selection only');
  if(t.project){const p=bProjects().find(x=>x[0]===t.project);bits.push('project '+(p?p[1]:t.project))}
  meta.append(' '+bits.join(' · '));
  const body=$('board-task-body');body.replaceChildren();
  if(t.note)body.append(el('p',t.note,'note'));
  const item=t.kind==='product';
  for(const [label,text] of [[item?'What you asked for':'What to do',t.detail],[item?'The leader\'s answer':'Result',t.result],['Review',t.review],['What it goes back with',t.fix]])if(text)body.append(el('h3',label),bPre(text));
  if(item&&t.tasks?.length){
    const list=el('ul',undefined,'board-item-tasks');
    for(const k of t.tasks){const li=el('li'),go=el('button',k.title,'link-button');go.type='button';go.onclick=()=>boardOpen(k.id);   // 1.81.0: open a task to reply to its agent
      li.append(pill(BOARD_COLS.find(c=>c[0]===k.status)?.[1]||k.status,BOARD_PILL[k.status]),' ',go);list.append(li)}
    body.append(el('h3','Its tasks'),list);
  }
  function related(title,ids){
    if(!ids.length)return;
    const list=el('ul',undefined,'board-item-tasks');
    for(const key of ids){
      const task=boardTasks.get(key),row=el('li');
      if(!task){list.append(el('li','Prerequisite unavailable or outside this view','muted'));continue}
      const link=el('button',task.title,'link-button');
      link.type='button';
      link.onclick=run(()=>boardOpen(key));
      row.append(pill(BOARD_COLS.find(c=>c[0]===task.status)?.[1]||task.status,BOARD_PILL[task.status]),' ');
      row.append(link);
      list.append(row);
    }
    body.append(el('h3',title),list);
  }
  related('Prerequisites',t.depends||[]);
  related('Depends on this task',[...boardTasks.values()].filter(task=>task.depends?.includes(id)).map(task=>task.id));
  if(t.kind==='task'&&(t.status==='todo'&&!t.handoff||t.group)){   // hub 1.108.0: a task group goes to one agent as one prompt
    const g=bInput(t.group,'none',60),fixed=t.status!=='todo'||!!t.handoff;g.disabled=fixed;
    const row=el('div',undefined,'actions board-group-edit');row.append(bField('Task group',g));
    if(!fixed)row.append(bButton('Save group','sm',async()=>{await api('board_task_set',{id,group:g.value.trim()});notice(g.value.trim()?'In task group '+g.value.trim()+'.':'Out of its task group.');await boardRefresh();await boardOpen(id)}));
    body.append(el('h3','Task group'),el('p','Tasks of one item with the same group name go to one agent as one prompt: it does them together in one copy of the project and saves once, so they never clash. Leave it empty to run this task on its own.','muted small-note'),row);
  }
  if(t.tools)body.append(...boardToolsPart(t,async()=>{await boardRefresh();await boardOpen(id)}));   // hub 1.87.0: the tools it needs
  if(t.folders&&(t.folders.length||!['done','cancelled'].includes(t.status)))body.append(...boardFoldersPart(t,async()=>{await boardRefresh();await boardOpen(id)}));   // hub 1.98.0
  if(t.last_failure?.text){   // hub 1.106.1: what the last failed try reported; the next try is told the same
    const box=el('div');box.append(timeEl(t.last_failure.at),' '+(t.last_failure.who||'An agent')+' reported:');
    body.append(el('h3','Last failed try'),box,el('pre',t.last_failure.text,'board-failure'));
  }
  if(t.events?.length){
    const list=el('ol',undefined,'board-events');
    for(const e of t.events){const li=el('li');li.append(timeEl(e.at),' '+e.text);list.append(li)}
    body.append(el('h3','History'),list);
  }
  const acts=$('board-task-actions');acts.replaceChildren();
  const after=async()=>{await boardRefresh();await boardOpen(id)};
  const out=t.handoff&&['underway','review'].includes(t.status);
  const split=item&&t.tasks?.length;
  if(t.status!=='cancelled'&&!split){   // hub 1.81.0: reply to the agent from any task (or an item not broken down yet), whatever its state
    const answered=!!(t.result||t.review);
    const msg=bArea('',out?'Your words go to the agent with the answer that is out now':answered?'What should be fixed or done next, in your words':t.note?'What to tell the agent before it tries again, for example where to look':'What to tell the agent when it picks this up',4000);msg.id='board-reply-text';
    const send=bButton(out?'Send with the answer':answered?'Send back with this':'Send to the agent','sm primary',async()=>{
      if(!msg.value.trim())throw Error('Write your reply first.');
      const r=await api('board_task_reply',{id,message:msg.value});
      notice(r.queued?'Saved: it goes to the agent with the answer that is out now.':'Sent: the board hands it out again with your reply.');await after()});
    const f=el('div',undefined,'board-fix');
    if(t.replies?.length){
      const w=el('ul',undefined,'board-events');for(const x of t.replies){const li=el('li');li.append(timeEl(x.at),' '+x.message);w.append(li)}
      f.append(el('p','Waiting to go with the answer that is out now:','muted small-note'),w);
    }
    f.append(bField('Reply to the agent',msg),send);body.append(f);
  }else if(split&&t.status!=='cancelled')body.append(el('p','To reply to an agent, open one of the tasks above.','muted small-note'));
  if(t.needs_yes)acts.append(bButton('Approve','sm primary',async()=>{await api('board_task_set',{id,approve:true});await after()}));
  if(t.tools?.state==='needs_ok'&&t.status!=='cancelled'){   // hub 1.87.0: Needs your OK on tools
    const names=t.tools.tools.filter(x=>x.new).map(x=>x.name).join(', ');
    acts.append(bButton('Approve tools','sm primary',async()=>{
      if(!confirm(`Let board work in this project use ${names}? Claude Code gets them as allow rules in each task's folder; later items that need only these do not ask again.`))return;
      await api('approval_approve',{id:'tools:'+id});notice('Approved. Its tasks go out at the board\'s next look.');await after()}),
     bButton('Edit tools','sm',async()=>boardToolsEdit(t,after)),
     bButton('Decline tools','sm danger-ghost',async()=>{
      if(!confirm(`Decline ${names}? Its tasks go ahead without them, and the agent is told they were not approved. Cancel the item instead to stop the work.`))return;
      await api('approval_decline',{id:'tools:'+id});notice('Declined. Its tasks go ahead without them.');await after()}));
  }
  if(item&&!t.tasks?.length&&!t.handoff&&['todo','needs_you'].includes(t.status))acts.append(bButton('Add as one task','sm',async()=>{
    if(!confirm('Put it on the board as one task, as you wrote it, without the leader breaking it down?'))return;
    await api('board_task_set',{id,as_task:true});notice('On the board as one task.');await after()}));
  if(['todo','underway','review','needs_you'].includes(t.status))acts.append(bButton(t.paused?'Resume':'Pause','sm',async()=>{   // hub 1.108.0
    await api('board_task_set',{id,paused:!t.paused});notice(t.paused?'Resumed: it goes out when its turn comes.':item?'Paused: its tasks wait in To do until you resume it. Work out now finishes.':'Paused: it waits in To do until you resume it. Work out now finishes.');await after()}));
  if(['todo','underway','review','needs_you'].includes(t.status))acts.append(bButton(t.ask?'Run in the background':'Ask before it runs','sm',async()=>{   // hub 1.76.0
    await api('board_task_set',{id,ask:!t.ask});notice(t.ask?'Its work runs in the background from now on.':'Its computer asks before its work runs from now on.');await after()}));
  if(['todo','underway','review','needs_you'].includes(t.status)&&typeof t.use_tools==='boolean')acts.append(bButton(t.use_tools?"Don't use tools":'Use tools','sm',async()=>{   // hub 1.98.0
    await api('board_task_set',{id,use_tools:!t.use_tools});notice(t.use_tools?'Its work gets no tools beyond its folder from now on.':'Its work gets the tools its leader names from now on.');await after()}));
  const again=item?(t.tasks||[]).filter(k=>k.status==='needs_you'&&k.answered).length:(t.status==='needs_you'&&t.result?1:0);   // hub 1.82.1
  if(again)acts.append(bButton('Review again','sm primary',async()=>{
    if(item&&!confirm(again===1?'Send its task in Needs you back for review?':`Send its ${again} tasks in Needs you back for review, together?`))return;
    await api('board_task_set',{id,status:'review'});notice('Sent back for review.');await after()}));
  if(['needs_you','done','cancelled'].includes(t.status))acts.append(bButton('Back to To do','sm',async()=>{await api('board_task_set',{id,status:'todo'});await after()}));
  if(['todo','underway','review','needs_you'].includes(t.status)){
    acts.append(bButton('Mark done','sm',async()=>{if(!confirm('Accept this task as it is?'))return;await api('board_task_set',{id,status:'done'});await after()}),
      bButton(item?'Cancel item':'Cancel task','sm',async()=>{if(!confirm(out?'Cancel it and withdraw the work out now?':item?'Cancel this item and its open tasks?':'Cancel this task?'))return;await api('board_task_set',{id,status:'cancelled'});await after()}));
  }
  if(['done','cancelled'].includes(t.status)&&!out)acts.append(bButton('Remove','sm danger',async()=>{
    if(!confirm(item?'Remove this item, its tasks and their history?':'Remove this task and its history?'))return;
    await api('board_task_remove',{id});shut(d);await boardRefresh()}));
  const close=el('button','Close','sm');close.type='button';close.onclick=()=>shut(d);acts.append(close);
  openDialog(d);
}
/* ---- folders outside a task's own (hub 1.98.0, hubstore/board_folders.py) ---- */
function boardFoldersPart(t,after){
  const rows=t.folders||[],list=el('ul',undefined,'board-tools'),out=[el('h3','Folders outside its own')];
  for(const x of rows){
    const [word,tone]=BOARD_FOLDER_STATES[x.state]||[x.state,'neutral'],li=el('li');
    li.append(pill(word,tone),' ',el('strong',x.path),' '+(x.access==='read'?'read only':'read and change')+(x.reason?': '+x.reason:'')+(x.from_item?' (allowed on its item)':''));
    if(x.state==='needs_ok'&&!x.from_item)li.append(' ',bButton('Allow','sm primary',async()=>{
      if(!confirm(`Let this task ${x.access==='read'?'read':'read and change'} ${x.path}?`+(x.access==='write'?' It may also delete files there.':'')))return;
      await api('approval_approve',{id:'folder:'+x.id});notice("Allowed. The task goes out at the board's next look.");await after()}),
      ' ',bButton('Decline','sm danger-ghost',async()=>{await api('approval_decline',{id:'folder:'+x.id});notice('Declined. The task goes ahead without it.');await after()}));
    else if(x.state!=='declined'&&!x.from_item)li.append(' ',bButton('Remove','sm ghost',async()=>{
      if(!confirm(`Take ${x.path} off? Work handed out from now on no longer gets it.`))return;
      await api('board_folder_remove',{id:x.id});await after()}));
    list.append(li);
  }
  out.push(rows.length?list:el('p','None. Its agent works in its own task folder; it can ask for another folder, and you decide.','muted small-note'));
  if(!['done','cancelled'].includes(t.status)){
    const det=document.createElement('details');det.className='board-tools-how';
    const path=bInput('','/absolute/path or C:/path',400),acc=bSelect([['write','Read and change'],['read','Read only']],'write'),why=bInput('','Why (optional)',200);
    const pair=el('div',undefined,'field-pair');pair.append(bField('Folder',path),bField('Access',acc),bField('Why',why));
    det.append(el('summary',t.kind==='product'?'Allow a folder for all its tasks':'Allow a folder'),pair,bButton('Allow it','sm',async()=>{
      if(!path.value.trim())throw Error('Type the folder first.');
      await api('board_folder_allow',{id:t.id,path:path.value.trim(),access:acc.value,reason:why.value.trim()});notice('Allowed.');await after()}));
    out.push(det);
  }
  out.push(el('p','Only Claude Code on a computer with client aihub-1.38.0 or newer gets these folders. Reviews and breakdowns get them read only. System folders, whole home folders and folders that hold keys are refused.','muted small-note'));
  return out;
}
/* ---- the tools board work needs (hub 1.87.0, hubstore/board_tools.py) ---- */
function boardToolsPart(t,after){
  const v=t.tools,[word,tone]=BOARD_TOOL_STATES[v.state]||[v.state,'neutral'];
  const head=el('h3','Tools it needs ');head.append(pill(word,tone));
  const list=el('ul',undefined,'board-tools');
  for(const x of v.tools||[]){
    const li=el('li');li.append(pill(x.new?(v.state==='approved'?'Added':'Not given'):'On the project',x.new&&v.state!=='approved'?'neutral':'success'),' ',el('strong',x.name),' '+(BOARD_TOOL_KINDS.find(k=>k[0]===x.kind)?.[1].split(' (')[0]||x.kind).toLowerCase()+(x.reason?': '+x.reason:''));
    if(x.broad)li.append(el('small',' It can run other code, so a yes lets the agent do nearly anything that program can.','muted'));
    list.append(li);
  }
  const who=[v.asked_by?'asked by '+v.asked_by:'',v.decided_by?'decided by '+v.decided_by:''].filter(Boolean).join(' · ');
  const how=el('details',undefined,'board-tools-how');how.append(el('summary','What each agent does with the list'));
  for(const h of v.harness||[])how.append(el('p',h.name+': '+h.note,'muted small-note'));
  return [head,list,...(who?[el('p',who,'muted small-note')]:[]),how];
}
function boardToolsEdit(t,after){
  const d=boardDialog(),body=$('board-task-body'),acts=$('board-task-actions');
  const rows=el('div',undefined,'board-tools-edit');
  const add=x=>{
    const r=el('div',undefined,'field-pair board-tool-row'),k=bSelect(BOARD_TOOL_KINDS,x.kind||'command'),n=bInput(x.name||'','Name',100),why=bInput(x.reason||'','Why it is needed',200);
    k.setAttribute('aria-label','Kind');n.setAttribute('aria-label','Name');why.setAttribute('aria-label','Why it is needed');
    r.append(k,n,why,bButton('Remove','sm ghost',async()=>r.remove()));rows.append(r);
  };
  for(const x of t.tools.tools||[])add(x);
  body.replaceChildren(el('p','Change the tools this item names. New ones are added to its project; shells and wildcards are refused.','muted small-note'),rows,
    bButton('Add a tool','sm',async()=>add({})));
  acts.replaceChildren(bButton('Save the list','sm primary',async()=>{
    const tools=[...rows.children].map(r=>{const [k,n,w]=r.querySelectorAll('select,input');return {kind:k.value,name:n.value.trim(),reason:w.value.trim()}}).filter(x=>x.name);
    const r=await api('board_tools_edit',{id:t.id,tools});notice(r.state==='not_used'?'Saved. Use tools is off for it, so none were added.':'Saved. New ones are on its project now.');await after()}),
    bButton('Back','sm',async()=>after()));
  if(!d.open)openDialog(d);
}
function boardAdd(context=null){   // hub 1.73.0: one way in: every item goes to the leader, which breaks it into tasks before they reach the board
  let d=$('board-add-dialog');
  if(!d){d=el('dialog');d.id='board-add-dialog';d.setAttribute('aria-labelledby','board-add-title');d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});document.body.append(d)}
  const form=el('form');
  const title=bInput('','What you want done, in a line',200),detail=bArea('','More about it (optional): what it is for, what done looks like. The leader breaks it into tasks from this; a small item stays one task.',8000);
  const fromHome=!!context?.available,settings=fromHome?context.settings:boardSettingsState;
  const proj=bSelect([['',fromHome?'Choose a project':'No project'],...(fromHome?context.available:bProjects())],'');
  proj.required=fromHome;
  const prio=bSelect(BOARD_PRIORITY,'2');
  const rows=fromHome?[...(context.queue.items||[]),...Object.values(context.queue.columns).flat()]:[...boardTasks.values()];
  const open=rows.filter(t=>!['done','cancelled'].includes(t.status));
  const deps=bSelect(open.map(t=>[t.id,t.title]),[],true);deps.size=Math.min(5,Math.max(2,open.length));
  title.required=true;
  const h=el('h2',fromHome?'Continue a project':'Add to the board');h.id='board-add-title';
  form.append(h,bField('Title',title),bField('Detail',detail),bField('Project (agents save their work there)',proj));
  const pair=el('div',undefined,'field-pair');pair.append(bField('Priority',prio));form.append(pair);
  const askFirst=!!settings?.ask_first,[askL,askC]=bCheck('Ask on the computer before its work runs (otherwise it runs in the background)',askFirst);form.append(askL);
  const useFirst=settings?.use_tools!==false,[useL,useC]=bCheck('Use tools: its agents get the tools the leader names',useFirst);form.append(useL);   // hub 1.98.0
  const [deployLabel,deploy]=bCheck('Request deployment after completion',false);
  const note=el('p','Holds new project syncs until this work ends. Each configured home agent needs approval to deploy the reviewed revision using its local steps.','muted small-note');
  note.hidden=true;deploy.onchange=()=>{note.hidden=!deploy.checked};
  proj.onchange=()=>{deploy.disabled=!proj.value;deploy.checked=false;note.hidden=true};proj.onchange();
  form.append(deployLabel,note);
  if(open.length)form.append(bField('Waits for these (optional)',deps));
  const acts=el('div',undefined,'actions'),cancel=el('button','Cancel');cancel.type='button';cancel.onclick=()=>shut(d);
  const go=el('button','Add','primary');go.type='submit';acts.append(cancel,go);form.append(acts);
  form.onsubmit=run(()=>withBusy(go,async()=>{
    const t=await api('board_task_add',{title:title.value,detail:detail.value,project_id:proj.value,priority:+prio.value,
      depends:[...deps.selectedOptions].map(o=>o.value),kind:'item',...(deploy.checked?{deploy_after:true}:{}),...(askC.checked!==askFirst?{ask:askC.checked}:{}),...(useC.checked!==useFirst?{use_tools:useC.checked}:{})});
    shut(d);notice(t.needs_yes?'Added: it waits for a yes, then the leader breaks it into tasks.':'Added: the leader breaks it into tasks.');if(fromHome)await homeRefresh();else await boardRefresh();
  }));
  d.replaceChildren(form);openDialog(d);title.focus();
}
/* ---- the roster and usage ---- */
function installedBlock(r){   // the agents your computers report, each with its models and a way onto the roster
  const box=el('div',undefined,'board-installed');
  box.append(el('h3','Agents on your computers'),el('p','What each computer\'s AI Hub client reports (aihub-1.32.0 or newer lists the models of nearly every agent). Add any of them as a worker or the supervisor: on one computer, or on any computer that has it.','muted small-note'));
  const rows=el('div',undefined,'rows');
  for(const d of r.installed||[]){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    const on=d.computers.filter(p=>p.listening).length;
    head.append(el('strong',d.name||bAgentName(d.agent)),' ',pill(on?on+' listening':'Not listening now',on?'success':'neutral'));
    info.append(head,el('small',d.computers.map(p=>p.label.replace(/ \(computer\)$/,'')+(p.unattended===false?' (not unattended)':'')).join(', '),'muted'));
    if(d.models.length){
      const det=document.createElement('details'),sum=el('summary',d.models.length+' model'+(d.models.length===1?'':'s')+': '+d.models.slice(0,4).join(', ')+(d.models.length>4?' …':''));
      det.append(sum,el('small',d.models.join(', '),'muted board-model-list'));info.append(det);
    }else{   // 1.73.0: say when the computer's client is too old to list models at all
      const old=d.computers.filter(p=>p.reported===false).map(p=>p.label.replace(/ \(computer\)$/,''));
      info.append(el('small',old.length?'No model list yet: update the AI Hub client on '+old.join(', ')+' (Connect devices, Update all computers) and it lists the models. Or type the exact name.':'No model list reported: the computer picks the model, or type its exact name.','muted'));
    }
    const acts=el('span',undefined,'row-actions');
    acts.append(bButton('Add as worker','sm',async()=>boardAgentForm(null,{agent:d.agent,tier:'worker'})),bButton('Add as supervisor','sm',async()=>boardAgentForm(null,{agent:d.agent,tier:'strong'})));
    row.append(icon('device','row-ico'),info,acts);rows.append(row);
  }
  if(!(r.installed||[]).length)rows.append(el('p','No computer has reported its agents yet. Computers list them once their AI Hub client is aihub-1.29.0 or newer (Connect devices, Update all computers).','muted small-note'));
  box.append(rows);
  return box;
}
async function boardRoster(){
  const panel=$('board-roster'),box=panel?.lastElementChild;
  if(!box||boardEditing)return;
  const r=boardAgentsState=await api('board_agents').catch(()=>null);
  if(!r){box.replaceChildren();return}
  panel.hidden=false;
  const rows=el('div',undefined,'rows'),order=r.agents.map(a=>a.id);
  const move=async(a,by)=>{   // hub 1.79.0: swap with the next agent of the same tier, then send the whole order
    const same=r.agents.filter(x=>x.tier===a.tier),i=same.indexOf(a),j=i+by;
    if(j<0||j>=same.length)return;
    const ids=[...order],x=ids.indexOf(a.id),y=ids.indexOf(same[j].id);[ids[x],ids[y]]=[ids[y],ids[x]];
    await api('board_agent_order',{ids});await boardRoster();
  };
  for(const a of r.agents){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    const anyPc=a.target==='',same=r.agents.filter(x=>x.tier===a.tier),pos=same.indexOf(a);
    head.append(el('strong',a.label||(anyPc?bAgentName(a.agent)+' on any computer that has it':a.target_label)),' ',pill(a.tier==='strong'?'Supervisor':'Sub agent',a.tier==='strong'?'info':'neutral'),' ',
      ...(a.rank?[pill('Choice '+(pos+1),'neutral'),' ']:[]),
      pill(!a.enabled?'Off':a.listening?'Can take work':'Not now',!a.enabled?'neutral':a.listening?'success':'warn'));
    info.append(head,el('small',[a.label||!anyPc?(anyPc?'any computer that has it':a.target_label):'',a.agent?bAgentName(a.agent):'any agent',a.model&&'model '+a.model,`${a.load} of ${a.max_parallel} out`,bPct(a.usage_left),bUp(a.uptime),a.projects.length&&a.projects.length+' project'+(a.projects.length===1?'':'s')].filter(Boolean).join(' · '),'muted'));
    if(anyPc&&a.goes_to_label)info.append(el('small','Goes to '+a.goes_to_label+' now','muted'));
    if(a.why)info.append(el('small',a.why,'muted'));
    const acts=el('span',undefined,'row-actions');
    const up=bButton('Move up','sm',async()=>move(a,-1)),down=bButton('Move down','sm',async()=>move(a,1));
    up.disabled=pos<=0;down.disabled=pos>=same.length-1;
    acts.append(up,down,bButton('Edit','sm',async()=>boardAgentForm(a)),bButton('Remove','sm',async()=>{if(!confirm('Take this agent off the board? Work it holds now finishes.'))return;await api('board_agent_remove',{id:a.id});await boardRoster()}));
    row.append(icon('device','row-ico'),info,acts);rows.append(row);
  }
  const fb=r.any_agent;   // hub 1.79.0: what happens to a task none of these can take
  if(fb)rows.append(el('p',!fb.on?'When none of these can take a task, it waits (any agent on your computers is off in Settings, Tasks and board).':
    fb.goes_to?`When none of these can take a task, any agent on your computers may: now ${bAgentName(fb.agent)} on ${fb.goes_to_label.replace(/ \(computer\)$/,'')}.`:
    'When none of these can take a task, any agent on your computers may, but none can now: '+fb.why+'.','muted small-note'));
  if(!r.agents.length)rows.append(el('p','No sub agent is on the list yet. Add one to choose who takes board work; until then, any agent on your computers takes it if that is on.','muted small-note'));
  const add=bButton('Add an agent','sm primary',async()=>boardAgentForm(null));
  const usage=el('div',undefined,'board-usage');
  usage.append(el('h3','Usage left'));
  if(r.usage.length){const ul=el('ul',undefined,'board-usage-list');for(const u of r.usage){const li=el('li',`${u.target_label} · ${u.agent?bAgentName(u.agent):'any agent'} · ${u.meter.replace('_',' ')}: ${Math.round(u.left)}% left${u.source==='owner'?' (typed in)':''}`);li.append(' ',timeEl(u.at));ul.append(li)}usage.append(ul)}
  else usage.append(el('p','Nothing reported yet. Computers with client aihub-1.27.0 report Claude Code\'s meters by themselves; agents can call usage_left_report; or type a level in.','muted small-note'));
  const tg=bSelect([...new Map([...r.agents.filter(a=>a.target).map(a=>[a.target,a.target_label]),...r.listening.map(x=>[x.target,x.label])]).entries()],''),ag=bInput('','claude',40),left=bNum('',0,100),hours=bNum('0',0,744);
  const set=bButton('Save level','sm',async()=>{await api('board_usage_set',{target:tg.value,agent:ag.value.trim(),left:+left.value,resets_hours:+hours.value||0});await boardRoster()});
  const f=el('div',undefined,'field-pair board-usage-form');f.append(bField('Computer or app',tg),bField('Agent',ag),bField('Percent left',left),bField('Resets in (hours, 0 unknown)',hours));
  if(tg.options.length)usage.append(f,set);
  const form=el('div');form.id='board-agent-form';
  box.replaceChildren(rows,add,form,installedBlock(r),usage);
}
function boardAgentForm(a,start){
  const r=boardAgentsState||{listening:[],agents:[],installed:[]},box=$('board-agent-form');
  boardEditing=a?a.id:'new';start=start||{};
  const opts=new Map([['','Any computer that has the agent (and model)']]);
  for(const x of r.listening)opts.set(x.target,x.label+(x.agents?.length?' ('+x.agents.map(bAgentName).join(', ')+')':'')+(x.uptime!=null?' · '+bUp(x.uptime):''));
  for(const d of r.installed||[])for(const p of d.computers)if(!opts.has(p.target))opts.set(p.target,p.label+' (not listening now)');
  if(a&&!opts.has(a.target))opts.set(a.target,a.target_label);
  const target=bSelect([...opts],a?a.target:(start.agent?'':'')),typed=bInput('','or type a computer, client or connector name',200);
  const tier=bSelect(BOARD_TIERS,a?.tier||start.tier||'worker'),agent=bAgentSelect(a?.agent??start.agent??'','Let that computer choose');
  const model=bModelInput(a?.model||'','pick one, or type a name (empty: that computer chooses)'),label=bInput(a?.label||'','a name for this entry (optional)',80);
  const fill=()=>model.setModels(bModels(agent.value,target.value));fill();
  agent.onchange=fill;target.onchange=fill;
  const rank=bNum(a?.rank||'',0,50);rank.placeholder='none';
  const par=bNum(a?.max_parallel||1,1,10),proj=bSelect(bProjects(),a?.projects||[],true);proj.size=Math.min(5,Math.max(2,proj.options.length));
  const [onL,on]=bCheck('On the board (takes work)',a?a.enabled:true);
  const f=el('div',undefined,'board-agent-form');
  const p1=el('div',undefined,'field-pair');p1.append(bField('Computer',target),bField('Not listed?',typed));
  const p2=el('div',undefined,'field-pair');p2.append(bField('Tier',tier),bField('Tasks at once',par),bField('Preference (1 first; empty: none)',rank));
  const p3=el('div',undefined,'field-pair');p3.append(bField('Agent',agent),bField('Model',model.wrap));
  f.append(el('h3',a?'Change this agent':'Add an agent'),p1,p3,p2,bField('Label',label),bField('Only these projects (none picked: any)',proj),onL,
    el('p','The models listed are the ones your computers report for that agent: Claude Code\'s (opus, sonnet …), Codex\'s, or what OpenCode lists, a bridge\'s Mistral and GLM models included. Any computer that has it: the board picks the one with that agent and model that is listening, has the most usage left and is online most.','muted small-note'));
  const acts=el('div',undefined,'actions start');
  acts.append(bButton(a?'Save':'Add','sm primary',async()=>{
    const where=typed.value.trim()||target.value;
    if(!where&&!agent.value)throw Error('Pick the agent for an entry that any computer may take.');
    await api('board_agent_set',{target:where,tier:tier.value,agent:agent.value,model:model.value.trim(),label:label.value.trim(),
      max_parallel:+par.value||1,projects:[...proj.selectedOptions].map(o=>o.value),enabled:on.checked,rank:+rank.value||0,...(a?{id:a.id}:{})});
    boardEditing='';await boardRoster();
  }),bButton('Cancel','sm',async()=>{boardEditing='';await boardRoster()}));
  f.append(acts);box.replaceChildren(f);(start.agent?model:target).focus();
  box.scrollIntoView?.({block:'nearest'});
}
/* ---- settings, the leader and the fallback ---- */
function leaderBlock(which,name,about,ctl,s){
  const c={};
  c.backend=bSelect(s.choices.backend.map(v=>[v,BOARD_CHOICES[v]]),ctl.backend);
  c.base_url=bInput(ctl.base_url,'https://api.deepseek.com',300);c.model=bInput(ctl.model,'deepseek-chat',100);
  c.key=bInput('',ctl.key_set?(ctl.key_ok?'Stored: type a new one to replace it':'Stored but it cannot be opened: type it again'):'Not set',500,'password');
  const [localL,localC]=bCheck('The model server is on my own network',ctl.allow_local);c.allow_local=localC;
  const [dropL,dropC]=bCheck('Remove the stored key',false);c.drop=dropC;
  const known=new Map((boardAgentsState?.listening||[]).filter(x=>!x.app).map(x=>[x.target,x.label+(x.uptime!=null?' · '+bUp(x.uptime):'')]));
  if(ctl.computer&&!known.has(ctl.computer))known.set(ctl.computer,ctl.computer);
  for(const d of bInstalled())for(const p of d.computers)if(!known.has(p.target))known.set(p.target,p.label+' (not listening now)');
  c.computer=bSelect([['','Auto: the usually-on computer that has this agent (and model)'],...known],ctl.computer);
  c.agent=bAgentSelect(ctl.agent||'opencode','');c.computer_model=bModelInput(ctl.computer_model,'pick one, or type a name (empty: that computer chooses)');
  const fill=()=>c.computer_model.setModels(bModels(c.agent.value,c.computer.value));fill();c.agent.onchange=fill;c.computer.onchange=fill;
  const apiBox=el('div',undefined,'board-ctl'),pcBox=el('div',undefined,'board-ctl');
  const a1=el('div',undefined,'field-pair');a1.append(bField('API address (OpenAI-compatible or Anthropic)',c.base_url),bField('Model',c.model));
  const keyNote=el('p','','muted small-note');
  apiBox.append(a1,bField('API key (yours; stored sealed, never shown again)',c.key),localL,ctl.key_set?dropL:el('span'),keyNote);
  const c1=el('div',undefined,'field-pair');c1.append(bField('Agent',c.agent),bField('Model',c.computer_model.wrap));
  pcBox.append(bField('Computer',c.computer),c1,el('p','No key: the leader\'s work goes to that computer as a quick task, run by the agent and model you pick from what your computers report (Claude Code on opus or fable, Codex on a GPT model, OpenCode on its free DeepSeek model …). Auto picks the computer that is online most of the week and has that agent and model listening now.','muted small-note'));
  const show=()=>{
    const b=c.backend.value;apiBox.hidden=!['api','local'].includes(b);pcBox.hidden=b!=='computer';localL.hidden=b!=='api';
    keyNote.textContent=b==='local'?'A model server on this machine or your network, such as Ollama (http://ollama:11434/v1 when it runs beside the hub in Docker). It needs no key; type one only if your server asks for it.':'Any service with an OpenAI-style chat API works. The hub calls it only to break products into tasks, and only with the key you give it.';
  };
  c.backend.onchange=show;show();
  const presets=el('div',undefined,'actions start board-presets');
  for(const p of s.presets){const b=el('button',p.name,'sm ghost');b.type='button';b.onclick=()=>{c.backend.value=p.backend;
    if(p.agent&&![...c.agent.options].some(o=>o.value===p.agent))c.agent.append(new Option(bAgentName(p.agent),p.agent));
    for(const k of ['base_url','model','agent','computer_model','computer'])if(p[k]!==undefined)c[k].value=p[k];fill();show()};presets.append(b)}
  const now=(s.leaders_now||[]).find(x=>x.which===which);
  const nowText=!now?'Off.':now.backend!=='computer'?'Calls '+(now.target_label||'its address')+'.':now.target?'Would run now on '+now.target_label+(now.uptime!=null?', '+bUp(now.uptime):'')+'.':'Not available now: '+now.why+'.';
  const box=el('div',undefined,'board-leader');
  box.append(el('h3',name),el('p',about,'muted small-note'),presets,bField(name,c.backend),apiBox,pcBox,el('p',nowText,'small-note board-now'+(now&&now.backend==='computer'&&!now.target?' note':' muted')));
  const collect=()=>{
    const o={backend:c.backend.value,allow_local:c.allow_local.checked,base_url:c.base_url.value.trim(),model:c.model.value.trim(),
      computer:c.computer.value,agent:c.agent.value,computer_model:c.computer_model.value.trim()};
    if(c.key.value.trim())o.key=c.key.value.trim();else if(c.drop.checked)o.key='';
    return o;
  };
  return {box,collect,c};
}
async function boardSettings(){
  const panel=$('board-settings'),box=panel?.lastElementChild;
  if(!box)return;
  const s=boardSettingsState=await api('board_settings').catch(()=>null);
  if(!s){box.replaceChildren();return}
  panel.hidden=false;
  const w=typeof portalWho==='function'?await portalWho():null,edit=typeof portalMay!=='function'||portalMay('board_settings_set',w);
  const f={};
  const [runL,runC]=bCheck(BOARD_WORDS.running,s.running);f.running=runC;
  const [askL,askC]=bCheck(BOARD_WORDS.ask_first,s.ask_first);f.ask_first=askC;
  const [anyL,anyC]=bCheck(BOARD_WORDS.any_agent,s.any_agent);f.any_agent=anyC;
  const [toolL,toolC]=bCheck(BOARD_WORDS.use_tools,s.use_tools!==false);f.use_tools=toolC;   // hub 1.98.0
  const [mergeL,mergeC]=bCheck(BOARD_WORDS.merge_reviewed,s.merge_reviewed!==false);f.merge_reviewed=mergeC;   // hub 1.105.0
  const [uiL,uiC]=bCheck(BOARD_WORDS.ui_review,s.ui_review!==false);f.ui_review=uiC;   // hub 1.110.0
  const [hintL,hintC]=bCheck(BOARD_WORDS.skill_hints,s.skill_hints!==false);f.skill_hints=hintC;   // hub 1.110.0
  const grid=el('div',undefined,'field-pair board-settings-grid');
  f.review=bSelect(s.choices.review.map(v=>[v,BOARD_CHOICES[v]]),s.review);grid.append(bField(BOARD_WORDS.review,f.review));
  f.pick_by=bSelect((s.choices.pick_by||[]).map(v=>[v,BOARD_CHOICES[v]]),s.pick_by);grid.append(bField(BOARD_WORDS.pick_by,f.pick_by));
  if(s.choices.leader_order){
    const choices={standard:'Leader first',review_fallback:'Fallback first for reviews',large_fallback:'Fallback first for large tasks',local_first:'Local provider first'};
    f.leader_order=bSelect(s.choices.leader_order.map(k=>[k,choices[k]||k]),s.leader_order);
    grid.append(bField('Model preference (both leaders remain eligible)',f.leader_order));
  }
  const nums=['max_fixes','checkin_minutes','lease_minutes','worker_attempts','min_left','parallel','opencode_stacks','mostly_online','usually_on'].filter(k=>s.ranges[k]);
  for(const k of nums){f[k]=bNum(s[k],...s.ranges[k]);grid.append(bField(BOARD_WORDS[k],f[k]))}
  const parts=[runL,askL,anyL,toolL,mergeL,uiL,hintL,grid];
  if(s.multi){
    f.add_by=bSelect(s.choices.add_by.map(v=>[v,BOARD_CHOICES[v]]),s.add_by);const [yl,yc]=bCheck(BOARD_WORDS.people_need_yes,s.people_need_yes);f.people_need_yes=yc;
    parts.push(bField(BOARD_WORDS.add_by,f.add_by),yl,el('p',"On a hub for more than one person, board work goes only to your own computers and apps; people see only their projects' tasks.",'muted small-note'));
  }
  const leaders=BOARD_LEADERS.filter(([k])=>s[k]).map(([k,name,about])=>[k,name,leaderBlock(k,name,about,s[k],s)]);
  for(const [,,b] of leaders)parts.push(b.box);
  if(edit){
    const acts=el('div',undefined,'actions start');
    acts.append(bButton('Save settings','sm primary',async()=>{
      const args={running:f.running.checked,ask_first:f.ask_first.checked,any_agent:f.any_agent.checked,use_tools:f.use_tools.checked,merge_reviewed:f.merge_reviewed.checked,ui_review:f.ui_review.checked,skill_hints:f.skill_hints.checked,review:f.review.value};
      if(f.pick_by.options.length)args.pick_by=f.pick_by.value;
      if(f.leader_order)args.leader_order=f.leader_order.value;
      for(const k of nums)args[k]=+f[k].value;
      for(const [k,,b] of leaders)args[k]=b.collect();
      if(s.multi){args.add_by=f.add_by.value;args.people_need_yes=f.people_need_yes.checked}
      await api('board_settings_set',args);notice('Board settings saved.');await boardSettings();
    }));
    for(const [k,name,b] of leaders)acts.append(bButton('Test the '+name.toLowerCase(),'sm',async()=>{
      const kind=b.c.backend.value;
      if(kind==='none')throw Error('Pick one for the '+name.toLowerCase()+' first.');
      if(kind==='api'&&!confirm('This sends one short question to the API with your key, which may cost a few tokens. Save first if you changed anything. Go ahead?'))return;
      const r=await api('board_controller_test',{which:k});
      notice(r.ok?(r.note||'The '+name.toLowerCase()+' answered: '+(r.answer||'OK')):(r.answer?'The '+name.toLowerCase()+' answered, but not as the board needs: ':'Not sent: ')+(r.why||''),!r.ok);
    }));
    parts.push(acts);
  }else for(const n of parts)for(const i of n.querySelectorAll?.('input,select,textarea')||[])i.disabled=true;
  box.replaceChildren(...parts);
}
/* ---- what agents last did ---- */
async function boardResults(){
  const rows=await api('agent_results_list',{limit:20}).catch(()=>null),box=resultsPanel();
  if(!rows){box.hidden=true;return}
  box.hidden=false;
  const list=$('results-list'),open=new Set([...list.querySelectorAll('details[open]')].map(d=>d.dataset.key));
  if(list.querySelector('textarea:focus')||[...list.querySelectorAll('textarea')].some(t=>t.value))return;   // a reply being written stays
  list.replaceChildren(...rows.map(r=>{
    const key=[r.client,r.agent,r.session].join('|'),d=document.createElement('details');d.className='board-result';d.dataset.key=key;d.open=open.has(key);
    const s=el('summary');s.append(el('strong',(typeof NOW_NAMES!=='undefined'&&NOW_NAMES[r.agent])||r.agent),' ',el('span',(r.computer_name||r.client_label)+(r.project_name||r.folder?' · '+(r.project_name||r.folder):''),'muted'),' ',timeEl(r.at));
    const msg=bArea('','What should it fix?',4000);
    const send=bButton('Send to that agent','sm primary',async()=>{
      if(!msg.value.trim())throw Error('Say what to fix first.');
      const h=await api('agent_reply',{client:r.client,agent:r.agent,session:r.session,message:msg.value});
      msg.value='';notice('Sent to '+(h.to_label||'that computer')+(h.warning?': '+h.warning:'.'));
    });
    d.append(s,el('p',r.task?'Task: '+r.task:'','muted small-note'),bPre(r.result),bField('Reply',msg),send);
    return d;
  }));
  if(!rows.length)list.append(el('p','No results yet.','muted small-note'));
}
/* ---- hub 1.89.0: repeating jobs, the Completed row, the Completed tab and a project's Board work ---- */
// Preview direct edges only. Older completions and inaccessible projects can both be absent.
function boardDependencies(){
  const section=el('details',undefined,'board-runs');
  section.id='board-dependencies';section.hidden=true;
  section.append(el('summary'),el('div',undefined,'board-done-list'));
  section.ontoggle=()=>{if(section.open)boardDependenciesDraw()};
  return section;
}
function boardDependenciesDraw(){
  const section=$('board-dependencies');
  const groups=[[],[],[]],limit=12;
  let blocked=0,uncertain=0,total=0;
  for(const task of boardTasks.values()){
    if(task.status!=='todo'||!task.depends?.length)continue;
    // Mirror _ready in hubstore/board.py. Batch review does not block dependent tasks.
    const waiting=[],unknown=[],met=[];
    for(const key of task.depends){
      const p=boardTasks.get(key);
      if(!p)unknown.push(null);
      else if(p.status==='done'||(p.status==='review'&&p.stage==='batch'))met.push(p);
      else waiting.push(p);
    }
    const group=waiting.length?0:unknown.length?1:2;
    if(group===0)blocked++;
    if(group===1)uncertain++;
    total++;
    if(section.open&&groups[group].length<limit)groups[group].push({task,group,edges:[...waiting,...unknown,...met]});
  }
  section.hidden=!total;
  section.firstElementChild.textContent=['Dependencies',blocked&&blocked+' blocked',uncertain&&uncertain+' unknown',
    total>limit&&'showing '+limit+' of '+total].filter(Boolean).join(' \u00b7 ');
  const grid=section.lastElementChild;
  grid.replaceChildren();
  if(!section.open)return;
  function link(task,label,tone){
    const b=el('button',undefined,'board-card');b.type='button';
    b.append(pill(label,tone),el('strong',task.title,'board-title'));
    b.onclick=run(()=>boardOpen(task.id));
    return b;
  }
  for(const {task,group,edges} of groups.flat().slice(0,limit)){
    const col=el('div',undefined,'board-run-job board-list');
    col.append(link(task,['Blocked','Status unknown','Prerequisites met'][group],['warn','neutral','success'][group]),
      el('small','Requires','muted'));
    for(const p of edges.slice(0,3)){
      if(!p){col.append(el('p','Unavailable or outside this view','muted small-note'));continue}
      const batch=p.status==='review'&&p.stage==='batch';
      col.append(link(p,batch?'Awaiting batch review':BOARD_COLS.find(c=>c[0]===p.status)?.[1]||p.status,batch?'success':BOARD_PILL[p.status]));
    }
    if(edges.length>3)col.append(bButton('View all '+edges.length,'sm ghost',()=>boardOpen(task.id)));
    grid.append(col);
  }
}
function boardRunsSection(){
  const d=document.createElement('details');d.className='board-runs';d.id='board-runs';d.hidden=true;
  const s=el('summary',undefined,'board-col-head');s.append(el('span','Repeating jobs'),el('span','','board-count'));
  d.append(s,el('p','Runs of jobs that come back again and again, such as README refreshes and dependency scans, wait here so they do not crowd the columns. Each run still belongs to its own project.','muted small-note'),el('div',undefined,'board-run-jobs'));
  return d;
}
function boardRunsDraw(r){
  const d=$('board-runs');if(!d)return;
  const jobs=r?.jobs||[],open=r?.open||[];
  d.hidden=!jobs.length;if(!jobs.length)return;
  const you=r.counts?.needs_you||0;
  d.querySelector('summary .board-count').textContent=(open.length?`${open.length} open`:'nothing open')+(you?` · ${you} need${you===1?'s':''} you`:'');
  d.classList.toggle('board-runs-you',!!you);
  d.querySelector('.board-run-jobs').replaceChildren(...jobs.map(j=>{
    const box=el('section',undefined,'board-run-job');box.setAttribute('aria-label',j.label);
    const h=el('h4',undefined,'board-col-head');
    const bits=[j.open?`${j.open} open`:'',j.needs_you?`${j.needs_you} need${j.needs_you===1?'s':''} you`:'',j.done?`${j.done} done`:'',j.cancelled?`${j.cancelled} cancelled`:''].filter(Boolean);
    h.append(el('span',j.label),el('span',bits.join(' · '),'board-count'));box.append(h);
    const mine=open.filter(t=>t.job===j.job);
    if(mine.length){const l=el('div',undefined,'board-list board-scroll');l.setAttribute('role','list');l.append(...mine.map(boardCard));box.append(l)}
    if(j.last){const p=el('p',undefined,'muted small-note');p.append(`Last ${j.last.status==='done'?'finished':'cancelled'}: ${j.last.title} `,timeEl(j.last.at));box.append(p)}
    const all=el('button','All its runs','link-button');all.type='button';all.onclick=run(()=>boardPageShow('runs',j.job));box.append(all);
    return box;
  }));
}
function boardDoneSection(){
  const sec=el('section',undefined,'board-done');sec.id='board-done';sec.hidden=true;sec.setAttribute('aria-label','Completed');
  const h=el('h3',undefined,'board-col-head');h.append(el('span','Completed'),el('span','0','board-count'));
  const list=el('div',undefined,'board-done-list');list.setAttribute('role','list');
  const acts=el('div',undefined,'actions start board-done-acts');
  const more=bButton('Show more','sm ghost',async()=>{boardDoneShown=Math.min(boardDoneShown+12,100);await boardDoneDraw(null,true)});more.dataset.role='more';
  const page=el('button','Open the Completed tab','link-button');page.type='button';page.onclick=run(()=>boardPageShow('projects'));
  acts.append(more,page);sec.append(h,list,acts);
  return sec;
}
async function boardDoneDraw(total,force){
  const sec=$('board-done');if(!sec)return;
  if(total===0&&!force){sec.hidden=true;return}
  const r=await api('board_completed',{view:'all',limit:boardDoneShown}).catch(()=>null);
  if(!r){sec.hidden=true;return}
  sec.hidden=!r.total;
  sec.querySelector('.board-count').textContent=String(r.total);
  sec.querySelector('.board-done-list').replaceChildren(...r.rows.map(boardCard));
  const more=sec.querySelector('[data-role="more"]');more.hidden=!r.more||boardDoneShown>=100;
}
function boardPagePanel(){
  let box=$('board-done-page');
  if(box)return box;
  box=el('article',undefined,'panel');box.id='board-done-page';box.hidden=true;
  box.append(el('h2','Completed'),el('p','Finished and cancelled board work, newest first: grouped by project, each task on its own, or the runs of repeating jobs. Open one to see its whole story.','muted small-note'));
  const bar=el('div',undefined,'actions start board-page-bar');
  const pick=bSelect([['projects','By project'],['all','Everything'],['tasks','Individual tasks'],['runs','Repeating jobs']],'projects');pick.id='board-page-view';pick.setAttribute('aria-label','Show');
  const q=bInput('','Search titles',200,'search');q.id='board-page-query';q.setAttribute('aria-label','Search titles');
  bar.append(pick,q);
  const out=el('div',undefined,'board-page-out');out.id='board-page-out';
  box.append(bar,out);
  let timer=0;
  pick.onchange=()=>boardPageLoad();q.oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>boardPageLoad(),300)};
  boardPanel();$('board-view').append(box);box.hidden=false;
  let wasOff=true;
  new MutationObserver(()=>{const off=box.classList.contains('tab-off');if(wasOff&&!off)setTimeout(()=>boardPageLoad(),0);wasOff=off}).observe(box,{attributes:true,attributeFilter:['class']});
  return box;
}
let boardPageJob='',boardPageProject='',boardPageGen=0;   // the Completed tab narrowed to one job or one project (from a job's All its runs, a project's Board work)
async function boardPageShow(viewName,job,project){
  boardPagePanel();$('board-page-view').value=viewName;boardPageJob=job||'';boardPageProject=project||'';
  if(typeof viewTabSets!=='undefined'&&viewTabSets.board)viewTabSets.board.select('completed');
  await boardPageLoad();
}
function boardPageList(args,into){   // one page of finished work, with Show more for the next
  const list=el('div',undefined,'board-done-list');list.setAttribute('role','list');
  const acts=el('div',undefined,'actions start');
  const more=bButton('Show more','sm ghost',async()=>{await page(list.children.length)});
  acts.append(more);into.append(list,acts);
  async function page(offset){
    const r=await api('board_completed',{...args,offset,limit:30});
    list.append(...r.rows.map(t=>{const c=boardCard(t);const where=[t.project_name,t.product_title?'Part of '+t.product_title:'',t.job_label].filter(Boolean).join(' · ');if(where)c.insertBefore(el('small',where,'muted'),c.children[1]||null);return c}));
    more.hidden=!r.more;
    if(!offset&&!r.rows.length)list.append(el('p','Nothing finished here yet.','muted small-note board-empty'));
    return r;
  }
  return page(0);
}
async function boardPageLoad(){
  const out=$('board-page-out');if(!out)return;
  const v=$('board-page-view').value,query=$('board-page-query').value.trim(),job=v==='runs'?boardPageJob:'',project_id=boardPageProject;
  const gen=++boardPageGen;   // a newer load (a tab switch and a search at once) wins: an older one draws nothing
  out.replaceChildren();
  for(const [on,what,clear] of [[job,'One job only. ','Show every job'],[project_id,'One project only. ','Show every project']]){
    if(!on)continue;
    const n=el('p',undefined,'muted small-note'),all=el('button',clear,'link-button');all.type='button';
    all.onclick=run(()=>{if(on===job)boardPageJob='';else boardPageProject='';return boardPageLoad()});n.append(what,all);out.append(n);
  }
  if(v!=='projects'||query||project_id){await boardPageList({view:v==='projects'?'all':v,query,job,project_id},out);return}
  const r=await api('board_completed',{view:'projects'});
  if(gen!==boardPageGen)return;
  if(!r.projects.length){out.append(el('p','Nothing finished yet.','muted small-note'));return}
  for(const g of r.projects){
    const d=document.createElement('details');d.className='board-page-group';
    const s=el('summary');s.append(el('strong',g.name),' ',el('span',[g.done?`${g.done} done`:'',g.cancelled?`${g.cancelled} cancelled`:''].filter(Boolean).join(' · '),'muted small-note'),' ',timeEl(g.last));
    d.append(s);let loaded=false;
    d.ontoggle=()=>{if(d.open&&!loaded){loaded=true;boardPageList({view:'all',project_id:g.project_id},d).catch(e=>notice(e.message,true))}};
    out.append(d);
  }
}
/* A project's Overview: its board work, open and finished (the project page, static/js/handoffs.js renderDetailExtras) */
async function renderBoardWork(){
  const pane=$('pane-overview');if(!pane||typeof current==='undefined'||!current)return;
  let p=$('board-work-panel');
  if(!p){
    p=el('article',undefined,'panel');p.id='board-work-panel';p.hidden=true;
    p.append(el('h3','Board work'),el('p','What the board is doing for this project and what it finished. Runs of repeating jobs are marked.','muted small-note'),el('div'));
    pane.append(p);
  }
  const project=current.id;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('board_list',w)){p.hidden=true;return}
  const [b,done]=await Promise.all([api('board_list',{project_id:project,done:0}).catch(()=>null),api('board_completed',{view:'tasks',project_id:project,limit:5}).catch(()=>null)]);
  if(!current||current.id!==project)return;
  if(!b||!done){p.hidden=true;return}
  const open=[...(b.items||[]).filter(t=>!['done','cancelled'].includes(t.status)),...BOARD_OPEN_COLS.flatMap(([k])=>b.columns[k]||[]),...(b.repeating?.open||[])];
  const runsDone=await api('board_completed',{view:'runs',project_id:project,limit:1}).catch(()=>({total:0}));
  p.hidden=!open.length&&!done.total&&!runsDone.total;
  const box=p.lastElementChild,parts=[];
  const row=t=>{const li=el('li');const go=el('button',t.title,'link-button');go.type='button';go.onclick=run(()=>{view('board');return boardOpen(t.id)});
    li.append(pill(BOARD_COLS.find(c=>c[0]===t.status)?.[1]||t.status,BOARD_PILL[t.status]),' ',go);if(t.job_label)li.append(' ',el('small',t.job_label,'muted'));return li};
  parts.push(el('h4',open.length?`Open (${open.length})`:'Nothing open'));
  if(open.length){const ul=el('ul',undefined,'board-item-tasks');ul.append(...open.slice(0,12).map(row));parts.push(ul)}
  parts.push(el('h4',`Finished (${done.total})`));
  if(done.rows.length){const ul=el('ul',undefined,'board-item-tasks');ul.append(...done.rows.map(row));parts.push(ul)}
  if(done.total>done.rows.length||runsDone.total){
    const all=el('button','See all on the Board, Completed','link-button');all.type='button';
    all.onclick=run(async()=>{view('board');$('board-page-query')&&($('board-page-query').value='');await boardPageShow('all','',project)});
    parts.push(all);
  }
  box.replaceChildren(...parts);
}
setInterval(()=>boardRefresh(),20000);   // only while the Board shows (boardRefresh looks at currentView)
document.addEventListener('visibilitychange',()=>boardRefresh());
new MutationObserver(()=>{if(document.body.dataset.view==='board'){boardEditing='';boardRefresh(true)}}).observe(document.body,{attributes:true,attributeFilter:['data-view']});
$('board-tab').onclick=()=>view('board');
