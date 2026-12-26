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
  unclaimed_alert_minutes:'Warn when nobody has taken a sent task within (minutes, 0 turns it off)',   // hub 1.141.0
  stalled_alert_minutes:'Warn when an agent working on a task has not checked in for (minutes, 0 turns it off)',
  quiet_alert_minutes:'Warn when an agent checks in but has printed nothing for (minutes, 0 turns it off; longer during a build)',   // hub 1.154.0
  circles:'When an agent goes in circles',   // hub 1.267.0
  retry_budget:'Failed tries of one task before it stops and asks you (any cause; each cause also has its own limit)',   // hub 1.155.0
  ui_review:"The reviewer reads the code itself, and checks the UI of work that changes one with your hub's UI skills as the bar",
  skill_hints:"Name the skills from your hub's skill store that may fit each task in its prompt",
  ui_shots:'Screenshots: workers on UI work take before and after pictures of the pages they change, shown to the reviewer and in the task (no headless browser on a computer: the review says so and judges the code)',
  failover:'Fail over: when the agents meant for a job are out of usage, offline or have failed, another agent on the board takes it (a supervisor for a worker task and the other way round, the supervisor when neither leader can break an item down, an agent that has not tried it yet before it needs you)'};   // hub 1.117.0   // hub 1.110.0   // hub 1.105.0   // hub 1.98.0 (ask_tools, 1.87.0, is gone)
const BOARD_TOOL_KINDS=[['command','Command'],['mcp','MCP server'],['network','Network host'],['credential','Credential (a variable name, never its value)']];
const BOARD_TOOL_STATES={needs_ok:['Needs your OK','warn'],approved:['Added','success'],declined:['Declined: runs without the new ones','danger'],nothing_new:['Nothing new','success'],not_asked:['Not approved: asking is off','neutral'],not_used:['Not used: Use tools is off','neutral']};
const BOARD_FOLDER_STATES={needs_ok:['Needs your OK','warn'],allowed:['Allowed','success'],declined:['Declined','neutral']};   // hub 1.98.0
const BOARD_CHOICES={leader:'The leader, one review for each item',worker:'A worker, each task on its own',strong:'The supervisor, each task on its own',off:'Nobody: done when it is finished',owner:'Only you',maintainers:"A project's maintainers",
  members:'Project members (not viewers)',none:'None',api:'A model API with your key',local:'A model on this server or your own network (no key needed)',
  computer:'An agent on one of your computers (Claude Code, Codex, OpenCode …)',preference:'Your preference, then usage left',usage:'Usage left, then your preference'};
const BOARD_LEADERS=[['controller','Leader','Breaks every new item into tasks, sizes them and puts them in order.'],
  ['fallback','Fallback leader','Does the same when the leader is not available or has just failed on an item.']];
const BOARD_TIERS=[['worker','Worker (a lesser model: small tasks and reviews)'],['strong','Supervisor (big tasks, and what fails review)']];
const BOARD_PRIORITY=[['1','First'],['2','Normal'],['3','Later']];
let boardDoneShown=8;   // hub 1.89.0: how many finished cards the Completed row shows (Show more adds a dozen, up to 100)
let boardTasks=new Map(),boardAgentsState=null,boardSettingsState=null,boardBusy=false,boardEditing='';
const boardFoldShut=new Set(),boardFoldMore=new Set(),BOARD_FOLD_SHOWN=6;   // hub 1.108.0: To do folds by item and task group (1.112.0: Underway, Review and Needs you too); which you closed or opened up
const BOARD_FOLDED=['todo','underway','review','needs_you'];   // hub 1.112.0
function bField(label,input){const l=el('label',label);l.append(input);return l}
function bInput(value,ph,max=200,type='text'){const i=document.createElement('input');i.type=type;i.value=value??'';i.placeholder=ph||'';i.maxLength=max;i.autocomplete=type==='password'?'new-password':'off';i.spellcheck=false;if(type==='password')Object.assign(i.dataset,{'1pIgnore':'true',lpignore:'true',bwignore:'true'});return i}   // 1.323.0: a key is no sign-in: password managers leave the box, and the page, alone
function bNum(value,min,max){const i=document.createElement('input');i.type='number';i.min=min;i.max=max;i.step=1;i.value=value??'';return i}
function bArea(value,ph,max){const t=document.createElement('textarea');t.value=value||'';t.placeholder=ph||'';t.maxLength=max;t.rows=4;return t}
function bSelect(options,value,multi){const s=document.createElement('select');if(multi)s.multiple=true;for(const [v,t] of options){const o=new Option(t,v);o.selected=multi?(value||[]).includes(v):v===String(value??'');s.append(o)}return s}
function bCheck(label,checked){const i=document.createElement('input');i.type='checkbox';i.checked=!!checked;const l=el('label');l.append(i,' '+label);return [l,i]}
function bButton(text,cls,fn){const b=el('button',text,cls||'sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
function bPre(text){const p=el('pre',text,'preview-text board-pre');return p}
const bProjects=()=>(typeof projects!=='undefined'&&Array.isArray(projects)?projects:[]).filter(p=>!p.archived).map(p=>[p.id,p.name]);
/* A project's name (hub 1.323.0). One made after this page was loaded is not in the list yet: boardNames reads the list again, once for each id it does not know, and says whether
   a name came of it. '' while there is none. */
const boardNamesAsked=new Set();
function boardProjectName(id){const p=(typeof projects!=='undefined'&&Array.isArray(projects)?projects:[]).find(x=>x.id===id);return p?p.name:typeof bvNames!=='undefined'&&bvNames&&bvNames.get(id)||''}
async function boardNames(ids){
  const miss=[...new Set(ids)].filter(id=>id&&!boardProjectName(id)&&!boardNamesAsked.has(id));
  if(!miss.length||typeof portalMay==='function'&&!portalMay('list_projects'))return false;
  for(const id of miss)boardNamesAsked.add(id);
  try{const list=await api('list_projects');if(Array.isArray(list))projects=list}catch(e){return false}
  return miss.some(boardProjectName);
}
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
  t.append(el('h2','Tasks'),el('p','Open a card for details, history and actions. ⠿ on a card moves it or sets its priority.','muted small-note'));
  const density=el('select');
  density.setAttribute('aria-label','Card detail');
  for(const [key,label] of [['standard','Standard'],['compact','Compact'],['detailed','Detailed']]){
    const option=el('option',label);option.value=key;density.append(option);
  }
  try{
    const saved=localStorage.getItem('aihub.board.density');
    if(['standard','compact','detailed'].includes(saved))density.value=saved;
  }catch{}
  box.dataset.density=density.value;
  density.onchange=()=>{
    box.dataset.density=density.value;
    try{localStorage.setItem('aihub.board.density',density.value)}catch{}
  };
  const selector=el('label','Card detail ','board-density');selector.append(density);
  const acts=el('div',undefined,'actions');
  const more=typeof moreMenu==='function'?moreMenu('board-more','More','More for the board'):null,rest=more?more.menu:acts;   // hub 1.286.0: only the views, Select and Add stay in sight
  acts.append(bButton('Add','sm primary',()=>boardAdd()));
  rest.append(bButton('Look now','sm',async()=>{await api('board_run_now');await boardRefresh(true)}),
    bButton('Work Log','sm',()=>workLogOpen()),   // hub 1.155.0
    ...(typeof ttOpen==='function'&&(typeof portalMay!=='function'||portalMay('task_templates_list'))?[bButton('Templates','sm',()=>ttOpen())]:[]),   // hub 1.244.0 (static/js/task-templates.js)
    ...(typeof caOpen==='function'&&caMay('cloud_agents_get')?[bButton('Cloud agents','sm',()=>caOpen())]:[]));   // hub 1.247.0 (static/js/cloud-agents.js)
  rest.append(selector);if(more){more.button.className='sm';acts.append(more.wrap)}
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
  box.append(el('h2','What agents last did'),el('p','The result each agent sent when it last finished (computers with client aihub-1.27.0 or newer send it). Reply to have that agent fix something: your message goes back to the same computer with its result, runs there under that computer\'s own rules, and you can go back and forth on the Talk page.','muted small-note'));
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
    bits.push(where||(n?`${done} of ${n} tasks done`:t.stopped?'Not broken into tasks yet':'Being broken into tasks'));if(where&&n)bits.push(`${done} of ${n} tasks done`);
  }else{
    if(t.size==='big')bits.push('Big');
    if(t.product&&boardTasks.has(t.product))bits.push('Part of '+boardTasks.get(t.product).title);
  }
  if(t.priority===1)bits.push('First');else if(t.priority===3)bits.push('Later');
  if(t.kind==='product'&&t.stage==='breakdown'&&t.reviewer_label)bits.push(t.reviewer_label);
  else if(t.kind==='product'&&t.stage==='review'&&t.reviewer_label)bits.push('Reviewing its tasks: '+t.reviewer_label);   // hub 1.79.0: one review of the whole item
  else if(t.status==='review'&&t.reviewer_label)bits.push('Review: '+t.reviewer_label);
  else if(t.assignee_label)bits.push(t.assignee_label);
  if(typeof outsideFrom==='function'&&outsideFrom(t))bits.push(outsideFrom(t));   // hub 1.261.0 (static/js/outside.js)
  if(t.needs_yes)bits.push('Waits for your yes');
  if(t.plan&&typeof boardPlanWords==='function')bits.push(boardPlanWords(t));   // hub 1.264.0 (static/js/board-plan.js)
  if(t.paused)bits.push('Paused');   // hub 1.108.0
  if(t.not_before&&typeof laterWhen==='function')bits.push('Not before '+laterWhen(t.not_before));   // hub 1.242.0
  if(t.room?.waits)bits.push('When there is room');   // hub 1.274.0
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
  if(t.note&&!t.stopped)b.append(el('small',t.note,'board-note'));
  if(t.cost&&typeof costStopCard==='function'){const c=costStopCard(t);if(c)b.append(c)}   // hub 1.257.0
  if(t.circle&&typeof circleCard==='function'){const c=circleCard(t);if(c)b.append(c)}   // hub 1.267.0
  if(t.thinking&&typeof thinkCard==='function'){const c=thinkCard(t);if(c)b.append(c)}   // hub 1.268.0: how hard its agent thinks (static/js/thinking.js)
  if(t.taken_out&&typeof takeOutCard==='function')b.append(takeOutCard(t));   // hub 1.271.0 (static/js/take-out.js)
  if(t.settings_newer)b.append(el('small','Settings changed since it started ('+t.settings_newer+'): open it to restart with them','board-note board-note-settings'));   // hub 1.112.0
  if(t.took_over&&['underway','review'].includes(t.status))b.append(el('small',boardTakeover(t.took_over),'muted board-takeover'));   // hub 1.117.0
  if(t.pickup){
    const line=boardPickupLine(t.pickup);
    if(!t.pickup.alert&&!['late','lost'].includes(t.pickup.lease)&&!t.pickup.retry_reason){
      line.classList.add('board-technical');
      b.append(el('small',t.pickup.label,'board-phase muted'));
    }
    b.append(line);
  }   // hub 1.141.0: who has the work and since when
  if(t.verified?.verdict&&t.verified.verdict!=='unverified')b.append(el('small',boardVerifiedWord(t.verified),'board-verified board-verified-'+t.verified.verdict));   // hub 1.154.0
  const cloud=t.cloud&&typeof caChip==='function';if(cloud)b.append(caChip(t));   // hub 1.247.0: in a provider's cloud (static/js/cloud-agents.js)
  b.append(timeEl(t.updated,undefined,t.status==='done'?'finished ':''));
  b.onclick=run(()=>boardOpen(t.id),true);   // 1.231.0: every press counts, the last one wins (base.js run)
  if(t.kind==='task'&&t.skip_review?.choice==='skip')b.insertBefore(el('small','Skips review','muted'),b.children[1]||null);   // hub 1.134.0
  if(!boardCanMove(t)&&!cloud)return b;
  const w=el('div',undefined,'board-card-wrap');w.setAttribute('role','listitem');w.dataset.id=t.id;b.removeAttribute('role');   // hub 1.134.0: a button can't hold a button
  if(cloud){w.append(b,caCardActs(t));w._k='t:'+t.id+':'+t.cloud.url+(t.cloud.can_stop?'':':over')}   // its own key: a card made anew when its link moved
  else w.append(b,bButton('Move to review','sm board-card-act',async()=>boardMoveToReview(t.id)));
  return w;
}
/* hub 1.141.0 (P0 of the Docker plan, "Show who has the work"): one line on every open card from the hub's own record of the hand-off:
   its phase, since when, who took it, its last heartbeat and last real output, the model it runs on, what it waits for, and a warning
   when nobody has taken it or the agent has gone quiet past the times in Board settings. */
function boardAgo(at){
  if(!at)return '';
  if(typeof fmtAgo==='function')return fmtAgo(at);   // hub 1.217.0: static/js/display.js (one wording for every "ago")
  const m=Math.max(0,Math.round((Date.now()/1000-at)/60));
  return m<1?'just now':m<60?m+' min ago':m<2880?Math.round(m/60)+' h ago':Math.round(m/1440)+' days ago';   // 1.210.1: days after two days, not "168 h ago"
}
function boardPickupLine(p){
  const n=el('small',undefined,'board-pickup muted'+(p.alert?' board-pickup-alert':''));
  const bits=[p.label+(p.since?' ('+boardAgo(p.since)+')':'')];
  if(p.blocking?.length)bits.push((p.phase==='waiting_batch'?'its item still has ':'waits for ')+p.blocking.map(b=>b.title||b.id).join(', '));
  if(p.taken_by)bits.push('taken by '+(p.computer||p.taken_by));   // 1.239.0: the computer's name, not its key's id
  if(p.heartbeat)bits.push('last check-in '+boardAgo(p.heartbeat));
  if(p.progress)bits.push('last output '+boardAgo(p.progress));
  if(p.lease)bits.push({healthy:'lease healthy',late:'lease late',lost:'lease lost'}[p.lease]||'');   // hub 1.154.0: lease health apart from output
  if(p.quiet_for!=null&&!p.progress&&p.quiet_for>=60)bits.push('no output for '+Math.round(p.quiet_for/60)+' min');
  if(p.model)bits.push(p.model);
  if(p.retry_reason)bits.push('last try: '+p.retry_reason);
  if(p.retry_at)bits.push('next try '+(p.retry_at>Date.now()/1000?'at '+new Date(p.retry_at*1000).toLocaleTimeString([], {hour:'numeric',minute:'2-digit'}):'now'));
  n.textContent=bits.join(', ');
  if(p.alert==='unclaimed')n.textContent+='. Nobody has taken it yet.';
  else if(p.alert==='stalled')n.textContent+='. The agent has not checked in for a while.';
  else if(p.alert==='quiet')n.textContent+='. It still checks in but has printed nothing for a while (it may be on a long build).';
  n.title='Phase: '+p.phase;
  return n;
}
/* hub 1.154.0 (Work Log P0, "verify what happened"): each claim of a finished answer next to the evidence the hub holds itself (its saves,
   the change it staged, the checks and the deploy): verified, does not match (the exact difference) or no evidence. */
function boardVerifiedWord(v){
  const n=v.counts||{};
  if(v.verdict==='mismatch')return (n.mismatch||0)+' claim'+(n.mismatch===1?'':'s')+' do not match what was saved';
  if(v.verdict==='verified')return 'Claims checked: all '+(n.verified||0)+' verified';
  if(v.verdict==='stale')return 'Claims checked earlier: changed since';
  return 'Claims not checked: no evidence';
}
function boardVerifiedPart(v){
  const out=[el('h3','Claims checked')];
  const head=el('p',undefined,'muted');head.append(timeEl(v.at),' '+boardVerifiedWord(v)+(v.stale_why?' ('+v.stale_why+')':''));
  out.push(head);
  if(v.closed_by)out.push(el('p','Closed by hand by '+v.closed_by+(v.findings?.some(f=>f.state==='mismatch')?', with findings unresolved':''),'muted'));
  if(v.findings?.length){
    const list=el('ul',undefined,'board-claims');
    const word={verified:'Verified',mismatch:'Does not match',unverified:'No evidence'};
    for(const f of v.findings){
      const li=el('li',undefined,'board-claim board-claim-'+f.state);
      li.append(el('strong',(word[f.state]||f.state)+': '),'Claimed '+f.claim+'. ',el('span',f.evidence||'','muted'));
      if(f.said)li.title='It said: '+f.said;
      list.append(li);
    }
    out.push(list);
  }else out.push(el('p','Its answer makes no claim the hub can check (files, tests, a revision or a deploy).','muted small-note'));
  return out;
}
/* Acceptance criteria (hub 1.163.0, hubstore/acceptance.py, docs/acceptance.md): what done means for this task, each read against its candidate
   (the change it staged or the revisions it saved); a manual one is marked by an owner for that candidate only. */
const AC_WORD={met:'Met',unmet:'Not met',waiting:'Waiting'};
/* Criteria as lines of text and back (a task template has them too: static/js/task-templates.js) */
function acLines(list){
  return list.map(x=>x.kind==='file'?`file: ${x.path}${x.absent?' (absent)':''} | ${x.text}`:x.kind==='text'?`text: ${x.path} | ${x.contains} | ${x.text}`:x.kind==='check'?`check: ${x.check} | ${x.text}`:x.kind==='claims'?`claims: | ${x.text}`:x.text).join('\n');
}
function acRead(line){
  const m=/^(file|text|check|claims):\s*(.*)$/i.exec(line);if(!m)return {text:line,kind:'manual'};
  const kind=m[1].toLowerCase(),p=m[2].split('|').map(s=>s.trim());
  if(kind==='file'){const absent=/\(absent\)\s*$/.test(p[0]);const path=p[0].replace(/\(absent\)\s*$/,'').trim();return {kind,path,absent,text:p[1]||('the candidate has '+path)}}
  if(kind==='text')return {kind,path:p[0],contains:p[1]||'',text:p[2]||(p[0]+' contains the given text')};
  if(kind==='check')return {kind,check:p[0],text:p[1]||('the check '+p[0]+' passes')};
  return {kind,text:p[1]||p[0]||'the hub verified what the worker claimed'};
}
function boardAcceptancePart(t,reload){
  const a=t.acceptance,out=[el('h3','Acceptance criteria')];
  out.push(el('p',a.total?`${a.met} of ${a.total} met`+(a.unmet?`, ${a.unmet} not met`:'')+(a.waiting?`, ${a.waiting} waiting`:'')+'. Each is read against the change this task handed back; a change after a mark asks again.':'None yet. Say what done means, one line each; the worker sees them in its prompt.','muted small-note'));
  if(a.criteria.length){
    const list=el('ul',undefined,'board-claims');
    for(const x of a.criteria){
      const li=el('li',undefined,'board-claim board-claim-'+(x.state==='met'?'verified':x.state==='unmet'?'mismatch':'unverified'));
      li.append(el('strong',(AC_WORD[x.state]||x.state)+': '),x.text+' ',el('span',x.evidence||'','muted'));
      if(x.kind==='manual'&&a.candidate&&!['done','cancelled'].includes(t.status)){
        li.append(' ',bButton('Met','sm ghost',async()=>{const note=await askText({title:'Mark it as met',label:'What did you look at?',yes:'Mark as met'});if(note===null)return;await api('board_acceptance_mark',{task:t.id,criterion:x.id,met:true,note});await reload()}),
          ' ',bButton('Not met','sm ghost',async()=>{const note=await askText({title:'Mark it as not met',label:'What is missing?',yes:'Mark as not met'});if(note===null)return;await api('board_acceptance_mark',{task:t.id,criterion:x.id,met:false,note});await reload()}));
      }
      list.append(li);
    }
    out.push(list);
  }
  if(!['done','cancelled'].includes(t.status)){
    const box=el('textarea');box.rows=3;box.placeholder='One criterion a line. Start a line with file: path, text: path | words, or check: name to have the hub read it.';
    box.value=acLines(a.criteria);
    const row=el('div',undefined,'actions');
    row.append(bButton('Save criteria','sm',async()=>{const criteria=box.value.split('\n').map(s=>s.trim()).filter(Boolean).map(acRead);
      await api('board_acceptance_set',{task:t.id,criteria});notice(criteria.length?criteria.length+' acceptance criteria saved.':'Acceptance criteria removed.');await reload()}));
    out.push(box,row);
  }
  return out;
}
/* Previews (hub 1.163.0, hubstore/previews.py): the task's candidate running on a computer that allows Docker deploys, only on that
   computer's own address, with sample-data flags; it is taken down when it expires, the task ends or the candidate changes. */
const PV_WORD={starting:'Starting',running:'Running',stale:'Out of date',stopping:'Being taken down',ended:'Ended'};
function boardPreviewPart(t,reload){
  const box=el('div'),out=[el('h3','Preview'),box];
  const hours=el('select');for(const h of [1,4,24,72]){const o=el('option',h+' h');o.value=String(h);hours.append(o)}hours.value='4';
  const start=bButton('Start a preview','sm',async()=>{await api('board_preview_start',{task:t.id,hours:+hours.value});notice('The preview is starting on the computer.');await reload()});
  box.append(el('p','Runs this task\'s change on a computer that allows Docker deploys, only on that computer\'s own address (127.0.0.1), with AIHUB_SYNTHETIC_DATA=1 so it can use sample data. Open the address on that computer, or press Open on this device once that is turned on (Settings, Projects).','muted small-note'));
  api('board_previews',{task:t.id}).then(list=>{
    for(const p of list.filter(p=>p.state!=='ended').slice(0,3)){
      const row=el('p');row.append(el('strong',(PV_WORD[p.state]||p.state)+': '),p.addresses.length?p.addresses.join(', '):(p.last?.result?.split('\n').pop()||'waiting for the computer'),
        p.left_seconds?` (${Math.ceil(p.left_seconds/3600)} h left)`:'',p.why?' '+p.why+'.':'');
      if(['starting','running','stale'].includes(p.state))row.append(' ',bButton('Stop','sm ghost',async()=>{await api('board_preview_stop',{id:p.id});await reload()}));
      if(typeof previewOpenRow==='function')row.append(previewOpenRow(p,reload));   // hub 1.246.0: on your phone or another computer
      box.append(row);
    }
  }).catch(()=>{});
  if(!['done','cancelled'].includes(t.status)){const r=el('div',undefined,'actions');r.append(bField('Keep it for',hours),start);box.append(r)}
  return out;
}
const boardCloudRun=t=>!t.cloud?null:t.cloud.agents?t.cloud.run:t.cloud,boardInCloud=t=>!!boardCloudRun(t)?.open;   // hub 1.247.0: a card has the run itself, a task's window {run, agents}
/* Hub 1.247.0: Back to To do on a task whose cloud work may still be going on: an agent starts over, so it asks first. True to go on. */
async function boardCloudAgain(t){
  const r=boardCloudRun(t);
  if(t.status!=='needs_you'||!r||!(r.state==='wait_result'||(r.state==='stopped'&&r.started)))return true;
  return await askYesNo({title:'Start this task over?',text:r.name+' may still be working on it, or may have finished it. The hub no longer waits for that result, and an agent does the task again. If that is a cloud agent, it uses your plan a second time. To keep what was done, open the task and press Bring its result back.',yes:'Start over',no:'Keep waiting',danger:true});
}
function boardCanMove(t){   // hub 1.134.0: an Underway task whose work a computer is running
  return t.kind==='task'&&t.status==='underway'&&!!t.handoff&&t.handoff!=='api'&&!boardInCloud(t)&&['','work','fix'].includes(t.stage||'')&&!t.early;
}
async function boardMoveToReview(id,after){
  if(!await askYesNo({title:'Move this task to review now?',text:'Its agent stops and hands back what it has done so far, and that is reviewed as it is (it may be unfinished).',yes:'Move to review',danger:true}))return;   // hub 1.226.0: the portal's own question; the task's id came in before it was asked
  await api('board_task_set',{id,to_review:true});
  notice('Moving to review: the agent stops and hands back what it has so far.');
  if(typeof after==='function')await after();else await boardRefresh();
}
async function boardRestart(id){   // hub 1.112.0; true once it was restarted
  if(!await askYesNo({title:'Stop the work out now and send it again?',text:"The next agent gets a fresh prompt with the project's settings as they are now (Docker environment, internet allow list, tools). What this run did so far is not kept.",yes:'Stop and send again',danger:true}))return false;
  await api('board_task_set',{id,restart:true});notice("Restarted: it goes out again at the board's next look, with the current settings.");return true;
}
function boardTakeover(o){   // hub 1.117.0: which agent took over and why
  return o.again?'Tried again on '+o.took+', since no other agent could take it ('+o.why+')':o.took+' took over from '+(o.gone||'the last agent')+': '+o.why;
}
/* ---- a redraw that leaves alone what did not change (hub 1.231.0) ----
   The board is read again when something moved, and its cards were all made anew each time: focus, selected text, and a press that began before
   the redraw were lost. boardPut puts freshly made nodes in a list, and keeps the node that is there when it is the same card: untouched
   when it looks the same, its words brought up to date in place when only those moved, replaced only when its lines are other ones.
   A node's key (_k, or a card's data-id) names what its buttons act on, so a kept button always acts on what it says. */
function boardKids(n){return [...(n.childNodes||n.children||[])]}
function boardTag(n){return String(n.tagName||n.tag||'')}
function boardTimeTag(n){return /^time$/i.test(boardTag(n))}
function boardSig(n){   // how it looks; a time counts as its moment, since display.js keeps its words fresh
  const kids=boardKids(n);
  return [boardTag(n),n.className||'',n.title&&!boardTimeTag(n)?n.title:'',n.getAttribute&&n.getAttribute('aria-label')||'',boardTimeTag(n)&&n.dataset?.t?n.dataset.t+(n.dataset.prefix||''):kids.length?kids.map(boardSig).join('\u0001'):n.textContent||''].join('\u0002');
}
function boardShape(n){return boardTag(n)+'('+(boardTimeTag(n)?'':boardKids(n).map(boardShape).join())+')'}
function boardCopy(old,now){
  if(old.setAttribute){
    const cls=(now.className||'')+(old.classList.contains('board-card-open')?' board-card-open':'');   // task-panel.js marks the open one
    if(old.className!==cls)old.className=cls;
    if((old.title||'')!==(now.title||''))old.title=now.title||'';
    const label=now.getAttribute('aria-label');if(label!=null&&label!==old.getAttribute('aria-label'))old.setAttribute('aria-label',label);
    if(boardTimeTag(old)){Object.assign(old.dataset,now.dataset);const at=now.getAttribute('datetime');if(at)old.setAttribute('datetime',at)}
  }
  const a=boardKids(old),b=boardKids(now);
  if(a.length&&!boardTimeTag(old))a.forEach((k,i)=>boardCopy(k,b[i]));
  else if(old.textContent!==now.textContent)old.textContent=now.textContent;
}
function boardPut(list,nodes){
  const key=(n,i)=>n._k||(n.dataset&&n.dataset.id?'t:'+n.dataset.id:'i:'+i),have=new Map([...list.children].map((n,i)=>[key(n,i),n]));
  const want=nodes.map((n,i)=>{
    const old=have.get(key(n,i)),sig=n._list?'':boardSig(n);
    n._sig=sig;
    if(!old||old===n||!old._list!==!n._list)return n;
    if(n._list){boardPut(old,[...n.children]);old._rest=n._rest;return old}   // a fold, a group, a job: kept, and its own rows put the same way
    if((old._sig===undefined?boardSig(old):old._sig)===sig)return old;
    if(boardShape(old)!==boardShape(n))return n;
    boardCopy(old,n);old._sig=sig;return old;
  });
  const stay=new Set(want);for(const n of [...list.children])if(!stay.has(n))n.remove();
  let at=list.firstChild;
  for(const n of want){if(n===at)at=at.nextSibling;else list.insertBefore(n,at)}
}
// What had focus on the board has it after a redraw: the same control on the same task, also in another column; the next one when it is gone.
function boardKeepFocus(fn){
  const box=$('board-panel'),at=document.activeElement,saved=at&&box&&box.contains(at)&&typeof accRemember==='function'?accRemember(at):null;
  const id=at&&at.closest&&at.closest('[data-id]')?.dataset.id,row=()=>[...box.querySelectorAll('[data-id]')].find(n=>n.dataset.id===id),of=n=>n?[n,...accAll(n,()=>true)].filter(accControl):[],i=saved&&id?of(row()).indexOf(at):-1;
  const list=i<0?null:at.closest('.board-list,.board-item-list,.board-done-list'),near=list?[...new Set([...list.querySelectorAll('[data-id]')].map(n=>n.dataset.id))]:[];
  fn();
  if(!saved||document.activeElement===at&&box.contains(at))return;
  // by its place in the task's row first (the words on a card move with its state), then as when a pop-up closes (access-keys.js)
  const now=i<0?[]:of(row()),card=k=>[...box.querySelectorAll('.board-card')].find(n=>n.dataset.id===k),k=near.indexOf(id);
  const next=now.length?null:near.slice(k+1).concat(near.slice(0,Math.max(0,k)).reverse()).map(card).find(Boolean);   // gone: the next card of its list, else the one before
  const to=now[Math.min(i,now.length-1)]||next||accBackTarget(saved,document);if(!to)return;
  delete to.accGone;try{to.focus({preventScroll:true})}catch(e){}
}
// A press that is going on (button down, not yet up) is waited for, two seconds at most, so its card is still there when it ends.
let boardPressAt=0;
async function boardPressOver(){while((boardPressAt&&Date.now()-boardPressAt<2000)||boardHeld())await new Promise(r=>setTimeout(r,50))}
function boardHeld(moving){return typeof baHolding==='function'&&baHolding(moving)}   // 1.239.0: a card's ⠿ is pressed, or (moving) the card is being dragged (static/js/board-arrange.js)
let boardDrawnAt=0;   // when the board was last drawn from an answer
let boardAsked=false;   // 1.258.1: whether it was ever asked for
let boardLast=null;   // 1.239.0: that answer, to draw it again when only the filter or the order changed
/* To do in the order the hub tries its tasks (1.239.0; board_list's queue, hubstore/board_places.py). What is not in that line (it waits for your
   yes) comes after, as before; an answer without a queue keeps its own order. */
function boardInLine(rows){
  const at=new Map((boardLast?.queue?.order||[]).map((id,i)=>[id,i]));if(!at.size)return rows;
  return rows.map((t,i)=>[at.has(t.id)?at.get(t.id):at.size+i,t]).sort((a,b)=>a[0]-b[0]).map(x=>x[1]);
}
function boardDraw(){   // the items, the repeating jobs and the columns, from boardLast; only what the filter lets through (static/js/board-filter.js)
  const b=boardLast,box=boardPanel(),on=typeof bfOn==='function'&&bfOn(),pick=l=>on?l.filter(bfFits):l,count=(n,all)=>on?n+' of '+all:String(all);
  const items=$('board-items'),all=(b.items||[]).filter(t=>!['done','cancelled'].includes(t.status)),live=pick(all);   // finished items are on the Completed row (1.89.0)
  items.hidden=!all.length||(on&&!live.length);items.querySelector('.board-count').textContent=count(live.length,all.length);
  boardKeepFocus(()=>{
  boardPut(items.querySelector('.board-item-list'),live.map(boardCard));
  boardRunsDraw(on&&b.repeating?{...b.repeating,open:pick(b.repeating.open||[]),open_all:(b.repeating.open||[]).length}:b.repeating);
  boardDependenciesDraw();
  for(const [k] of BOARD_OPEN_COLS){
    const col=box.querySelector(`.board-col[data-col="${k}"]`),rows=k==='todo'?boardInLine(pick(b.columns[k]||[])):pick(b.columns[k]||[]);
    col.querySelector('.board-count').textContent=count(rows.length,b.counts[k]||0);
    const list=col.querySelector('.board-list');
    boardPut(list,rows.length?(BOARD_FOLDED.includes(k)?boardFolds(rows,k):rows.map(boardCard)):[el('p',on&&b.counts[k]?'None match.':k==='todo'?'Nothing waiting.':'—','muted small-note board-empty')]);
    col.classList.toggle('board-col-quiet',(k==='cancelled'||k==='needs_you')&&!rows.length);
  }
  });
  if(typeof baDrawn==='function')baDrawn();
  if(typeof bfDrawn==='function')bfDrawn();
  if(typeof pplDraw==='function'&&$('ppl-strip'))pplDraw();   // hub 1.259.0: the filter holds for these too
}
async function boardRefresh(drawSettings){
  if(document.hidden&&!boardAsked&&currentView==='board'&&typeof viewTabSets==='object')viewTabSets.board?.waiting?.(true);   // 1.323.0: a tab in the background asks when it is looked at: until then nothing is known
  if(boardBusy||boardHeld(true)||document.hidden||currentView!=='board')return;
  boardBusy=true;const moves=typeof baMoves==='number'?baMoves:0,tabs=typeof viewTabSets==='object'?viewTabSets.board:null;
  if(!boardAsked&&tabs?.waiting)tabs.waiting(true);   // 1.258.1: the first read: "Nothing here yet." is not known yet
  boardAsked=true;
  try{
    const w=typeof portalWho==='function'?await portalWho():null;
    if(typeof portalMay==='function'&&!portalMay('board_list',w))return;
    let failed=null;
    const b=await api('board_list',{done:30}).catch(e=>{failed=e;return null});
    const box=boardPanel();
    // 1.210.1: a read that fails says so with a Retry, and a board already on the page stays there (it used to vanish with no word)
    if(!b){if(!boardTasks.size||boardLoadMissing(failed))box.hidden=true;boardLoadNote(failed);return}
    if(typeof termPlain==='function')termPlain(b);   // 1.323.0
    await boardPressOver();
    boardLoadNote(null);
    box.hidden=false;
    boardTasks=new Map();for(const t of b.items||[])boardTasks.set(t.id,t);for(const k in b.columns)for(const t of b.columns[k])boardTasks.set(t.id,t);
    if(moves!==(typeof baMoves==='number'?baMoves:0)&&boardLast?.queue)b.queue=boardLast.queue;   // 1.239.0: asked before a move whose answer is here already: the newer order stays
    boardLast=b;boardDraw();
    boardNames([...boardTasks.values()].map(t=>t.project)).then(got=>{if(got&&!boardHeld())boardDraw()});   // 1.323.0
    if(typeof pplBoard==='function')pplBoard();   // hub 1.259.0: For people, over the columns (static/js/people-tasks.js)
    boardDrawnAt=Date.now();
    api('board_shown',{cards:[...boardTasks.values()].slice(0,500).map(t=>({id:t.id,updated:t.updated}))}).catch(()=>{});   // hub 1.155.0: the cards this browser drew
    const c=b.counts,ic=b.item_counts||{},open=c.todo+c.underway+c.review,you=c.needs_you+(ic.needs_you||0)+(b.repeating?.counts?.needs_you||0)+[...(b.items||[]),...(b.columns?.todo||[])].filter(t=>boardFolderAsked(t,true)&&!t.stopped).length,held=(b.items||[]).filter(t=>t.status==='todo'&&t.stopped).length,broken=Math.max(0,(ic.todo||0)-held),waits=held+(b.columns?.todo||[]).filter(t=>t.stopped).length;
    $('board-summary').textContent=[open?`${open} open`:waits||broken||you?'':'Nothing open',broken?`${broken} being broken into tasks`:'',waits?`${waits} held by ${waits===1?'its':'their'} project`:'',you?`${you} need${you===1?'s':''} you`:'',c.underway?`${c.underway} with an agent`:''].filter(Boolean).join(' · ');
    if(typeof lookMostBoard==='function')lookMostBoard(b.look);   // hub 1.273.0: where as many things wait for you as you set (static/js/look-limit.js)
    await boardDoneDraw(b.completed_total);
    if(drawSettings||!boardAgentsState){await boardRoster();await boardSettings()}
    if(typeof portalMay!=='function'||portalMay('agent_results_list',w))await boardResults();
    boardInsights(w);
    return true;
  }finally{boardBusy=false;if(tabs?.waiting)tabs.waiting(false)}
}
/* hub 1.108.0 (Erek, Dec 15: "To do's need to scale better"): To do folds by item, and inside an item by task group, so a long To do
   stays readable. A fold shows its first few cards and Show more opens the rest; a fold you close stays closed across refreshes. A short To do
   with tasks of one item only stays a plain list. Hub 1.112.0: Underway, Review and Needs you fold the same way, each column on its own. */
function boardFoldWhy(col,ts,it){
  const n=(f)=>ts.filter(f).length,say=(k,w)=>k?k+' '+w:'';
  if(col==='todo'){const paused=n(t=>!t.waits_person&&(t.paused||/^Paused/.test(t.note||'')));return [it?.waits_person?'waits for a person':it?.paused?'paused':'',paused&&!it?.paused?paused+' paused':'',it?.waits_person?'':say(n(t=>t.waits_person),'waiting for a person'),say(n(t=>/^Waits for the tasks/.test(t.note||'')),'waiting on others')]}
  if(col==='underway')return [say(n(t=>t.settings_newer),'on older settings'),say(n(t=>/^Still running/.test(t.note||'')),'running long')];
  if(col==='review')return [say(n(t=>t.stage==='batch'),'waiting to be reviewed together'),say(n(t=>t.settings_newer),'on older settings')];
  return [say(n(t=>t.result),'with an answer to look at')];
}
// 1.239.0: the task group a card stands with, '' for none: a waiting task that was sent back on its own goes out on its own, at its own place.
function boardGroupOf(t){const w=boardLast?.queue?.goes_with;return t.group&&!(w&&t.status==='todo'&&t.stage&&!w[t.id]&&!Object.values(w).includes(t.id))?t.group:''}
function boardFolds(rows,col='todo'){
  const keyOf=t=>t.product||'',byItem=new Map(),fk=item=>(col==='todo'?'':col+':')+(item||'-');
  for(const t of rows){if(!byItem.has(keyOf(t)))byItem.set(keyOf(t),[]);byItem.get(keyOf(t)).push(t)}
  if(rows.length<=BOARD_FOLD_SHOWN&&byItem.size<=1&&!rows.some(t=>t.group))return rows.map(boardCard);
  const out=[];
  for(const [item,ts] of byItem){
    const it=item&&boardTasks.get(item),name=item?(it?.title||'An item'):'Tasks on their own';
    const f=el('details',undefined,'board-fold');f._k='f:'+fk(item);f._list=true;f.open=!boardFoldShut.has(fk(item));
    f.ontoggle=()=>{f.open?boardFoldShut.delete(fk(item)):boardFoldShut.add(fk(item))};
    const sum=el('summary');sum.append(el('span',name,'board-fold-name'),el('span',String(ts.length),'board-count'));
    const why=boardFoldWhy(col,ts,it).filter(Boolean).join(' · ');
    if(why)sum.append(el('small',why,'muted board-fold-why'));
    if(col==='todo'&&byItem.size>1&&typeof baFoldGrip==='function')baFoldGrip(sum,item,name);   // 1.239.0: the whole item moves by its heading
    sum._k='sum';f.append(sum);
    const groups=new Map(),cards=[];   // 1.239.0: each card where it stands in line, a task group at its first one
    for(const t of ts){
      const g=boardGroupOf(t);let box=groups.get(g);
      if(!g){cards.push(boardCard(t));continue}
      if(!box){box=el('div',undefined,'board-group');box._k='g:'+g;box._list=true;box.setAttribute('role','group');box.setAttribute('aria-label','Task group '+g);
        box.append(el('small','Task group '+g+': one agent does these together','muted board-group-head'));groups.set(g,box);cards.push(box)}
      box.append(boardCard(t));
    }
    const shown=boardFoldMore.has(fk(item))?cards:cards.slice(0,BOARD_FOLD_SHOWN);
    f.append(...shown);
    if(cards.length>shown.length){
      const more=el('button',`Show ${cards.length-shown.length} more`,'link-button board-fold-more');more.type='button';
      more._k='more';f._rest=cards.slice(shown.length);   // on the fold: a redraw that keeps this button brings the newest cards for it
      more.onclick=()=>{const rest=more.parentNode._rest||[];boardFoldMore.add(fk(item));more.replaceWith(...rest);const first=rest[0]&&(rest[0].querySelector('.board-card')||rest[0]);if(first&&first.focus)first.focus()};f.append(more);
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
    const refresh=el('button','Refresh','sm');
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
  const specs=[r.opencode_stack&&'OpenCode stack',r.busy+' active',r.containers&&r.reason!=='stale'&&r.containers.build+' builds / '+r.containers.opencode+' OpenCode / '+r.containers.gateway+' gateways',r.worker_image&&('worker tools '+r.worker_image.tools+(r.worker_image.up_to_date?'':' (rebuild: provision.py --build)')),r.cpus&&r.cpus+' CPUs',r.memory_mb&&fmtBytes(r.memory_mb*1048576)+' RAM',r.load!=null&&Math.round(r.load)+'% load',r.ready&&r.profiles.join(', ')];
  const row=boardInsightRow(r.label,specs.filter(Boolean).join(' \u00b7 '),badge);
  row.querySelector('small').append(' \u00b7 ',timeEl(Date.now()/1000-r.age,'','Reported '));
  return row;
}
function boardResultRow(r){
  const duration=r.mean_minutes<1?'<1 min':Math.round(r.mean_minutes)+' min';
  return boardInsightRow(r.label,r.completed+' completed \u00b7 '+r.first_pass+' on first pass \u00b7 '+duration+' average');
}
/* ---- one task ---- */
/* One long text of a task (1.258.1). The leader's answer to a new item is JSON for the board: what it holds is listed below it (Its tasks, the tools), so
   the text itself is folded. A review is written in Markdown and shown as such. */
/* A result as a worker in a container hands it in (hub 1.323.0; client/aihubclient/project_worker.py puts it together): which change it staged, the reviewer's words, which model
   worked, its report file and its last words. Told apart only when every line stands where the client puts it, and null otherwise: the text is then shown whole. */
const BOARD_RESULT_BY=/^OpenCode (\S+) \| source revision (\d+)$/;
function boardResultRead(text){
  const ls=String(text||'').replace(/\r\n?/g,'\n').split('\n'),heads=ls.flatMap((l,i)=>BOARD_RESULT_BY.test(l)?[i]:[]),out={change:'',by:'',revision:'',notes:[],left:'',review:'',said:'',report:''};
  const staged=/^Staged (\S+) for approval\.$/.exec(ls[0]);let at=0;
  if(staged){
    if(!/^OpenCode worker_\S+ from revision \d+$/.test(ls[1]||''))return null;
    const r=ls.indexOf('Independent review (advisory)',2),reviewed=r>0&&heads[0]===r+1;
    if(heads.length!==(reviewed?2:1))return null;
    at=heads[heads.length-1];out.change=staged[1];
    let mid=ls.slice(reviewed?r+1:2,at).join('\n');
    const cut=mid.search(/(^|\n)Left out because another task changed the same lines while this one ran: /);if(cut>=0){out.left=mid.slice(cut).trim();mid=mid.slice(0,cut)}
    if(reviewed){out.review=mid.trim();out.notes=ls.slice(2,r)}else out.notes=mid.split('\n');
    out.notes=out.notes.filter(x=>x.trim());
  }else if(heads.length!==1||heads[0]!==0)return null;
  [,out.by,out.revision]=BOARD_RESULT_BY.exec(ls[at]);
  let from=at+1;if(/^Fell back from /.test(ls[from]||''))out.notes.push(ls[from++]);
  let body=ls.slice(from).join('\n').trim();const tail=[],mark='Worker report (unverified)\n',reported=body.startsWith(mark);if(reported)body=body.slice(mark.length).trim();
  for(let m;(m=/\n\n((?:Sites the worker was refused, because|\((?:OpenCode then asked for a permission|Moved to review early:|Stopped because it went in circles:|Stopped at its price:|The worker's patch (?:did not fit|could not be read)|The project check of this change failed))[^\n]*)$/.exec(body));body=body.slice(0,m.index).trim())tail.unshift(m[1]);
  out.notes.push(...tail);if(!body)return null;
  const end=reported&&body.length>500?boardResultEnd(body):0;
  out.said=body.slice(end);out.report=body.slice(0,end).trim();
  return out;
}
/* Where the last words of a long answer begin: its last paragraph, with what it cannot stand without (the start of its list, table or code, the heading or the line over it). */
function boardResultEnd(body){
  const starts=[];let at=0,fence=false,gap=true;
  for(const l of body.split('\n')){
    if(!fence&&gap&&l.trim())starts.push([at,l]);
    if(/^ {0,3}(`{3,}|~{3,})/.test(l))fence=!fence;
    gap=!l.trim();at+=l.length+1;
  }
  let i=starts.length-1;const before=k=>body.slice(starts[k-1][0],starts[k][0]).trim();
  while(i>0&&(/^(\s|[-*+] |\d+[.)] |\||>|`{3}|~{3})/.test(starts[i][1])||/(^|\n)#{1,6} [^\n]*$|:$/.test(before(i))||body.length-starts[i][0]<80))i--;
  return starts[i]?.[0]||0;
}
function boardResultPart(t){
  const md=text=>{if(typeof mdParse!=='function')return bPre(text);const n=mdBuild(mdParse(text),{});n.classList.add('board-review');return n};
  const r=boardResultRead(t.result),out=[el('h3','Result')];if(!r)return [...out,md(t.result)];
  const fold=(name,text)=>{const d=el('details',undefined,'bv-history');d.append(el('summary',name),md(text));return d},say=text=>el('p',text,'muted small-note');
  out.push(md(r.said),say(`By ${r.by}, from revision ${r.revision}.`+(r.change&&t.take_out&&!t.take_out.saved&&!t.take_out.out&&!['done','cancelled'].includes(t.status)?` Its change is not in the project yet (${r.change}).`:'')),...r.notes.map(say));
  if(r.left)out.push(fold('Left out of its change',r.left));
  if(r.review)out.push(fold('Independent review',r.review));
  if(r.report)out.push(fold("Worker's report",r.report));
  return out;
}
function boardText(label,text){
  if(label==="The leader's answer"){
    let sent=null;try{sent=JSON.parse(text.trim().replace(/^```\w*\s*|\s*```$/g,''))}catch(e){}
    if(sent&&typeof sent==='object'){const d=el('details',undefined,'bv-history');d.append(el('summary','What the leader sent'),bPre(text));return [d]}
  }
  if(label==='Review'&&typeof mdParse==='function'){const n=mdBuild(mdParse(text),{});n.classList.add('board-review');return [el('h3',label),n]}
  return [el('h3',label),bPre(text),...(typeof dgUnder==='function'?dgUnder(text):[])];   // 1.303.0: its diagrams, drawn under it
}
function boardDialog(){
  let d=$('board-task-dialog');
  if(d)return d;
  d=el('dialog',undefined,'wide');d.id='board-task-dialog';d.setAttribute('aria-labelledby','board-task-title');
  const head=el('div',undefined,'dialog-head'),title=el('h2'),meta=el('p',undefined,'muted');title.id='board-task-title';meta.id='board-task-meta';head.append(title,meta);
  const body=el('div',undefined,'dialog-body');body.id='board-task-body';
  const acts=el('div',undefined,'actions');acts.id='board-task-actions';
  d.append(head,body,acts);d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});document.body.append(d);
  d.addEventListener('close',()=>{if(boardOpenPast){boardOpenPast=false;return}boardOpenSeq++;boardWanted='';boardToolsOpen=false});   // 1.231.0
  return d;
}
/* Which task the pop-up is for (hub 1.231.0): the card pressed last wins, whichever answer comes first, and closing it wins over an answer on its
   way. An action that finishes redraws its own task only while that task is still the one wanted (again), so it never takes the pop-up back
   from another task, opens it again after it was closed, or wipes a tools list you are editing. A call that drew nothing answers false:
   the scripts around boardOpen (board-views.js, task-panel.js, view-link.js, route.js) stop there. */
let boardOpenSeq=0,boardWanted='',boardOpenPast=false,boardToolsOpen=false;
// hub 1.213.0: beside the board on a wide window (static/js/task-panel.js decides, and opens it there), a pop-up everywhere else
function boardShow(d){if(typeof tpShow==='function')tpShow(d);else openDialog(d)}
async function boardOpen(id,{again:redo=false}={}){
  const was=$('board-task-dialog'),place=typeof currentView==='undefined'?'':currentView;
  if(redo&&(boardWanted!==id||boardToolsOpen||!was||!was.open||was._closing))return false;
  const seq=++boardOpenSeq;boardWanted=id;boardOpenPast=!!(was&&was.open&&was._closing);
  let t;
  try{t=await api('board_task_get',{id});if(typeof termPlain==='function')termPlain(t)}catch(e){if(seq!==boardOpenSeq)return false;throw e}
  if(seq!==boardOpenSeq||(typeof currentView!=='undefined'&&currentView!==place))return false;
  const d=boardDialog();boardToolsOpen=false;
  $('board-task-title').textContent=t.title;
  const meta=$('board-task-meta'),where=BOARD_COLS.find(c=>c[0]===t.status)?.[1]||t.status;meta.replaceChildren(pill(where,BOARD_PILL[t.status]));
  const bits=[...boardLabel(t).split(' · ').filter((x,i)=>i||x!==where),'added by '+t.created_by_label].filter(Boolean);
  if(t.intent==='deploy')bits.push('Deployment requires approval');
  if(t.intent==='plan')bits.push('Planning only');
  if(t.intent==='profile')bits.push('Profile selection only');
  const named=()=>' '+[...bits,t.project&&'project '+(t.project_name||boardProjectName(t.project)||t.project)].filter(Boolean).join(' · '),facts=el('span',named());meta.append(facts);
  if(t.project&&!t.project_name)boardNames([t.project]).then(got=>{if(got)facts.textContent=named()});   // 1.323.0
  const body=$('board-task-body');body.replaceChildren();
  if(t.note&&!t.circle?.waits&&!t.stopped&&!(/^Not before /.test(t.note)&&t.not_before))body.append(el('p',t.note,'note'));   // 1.307.0: what its project holds it for, and its time, stand once, in the parts below
  body.append(...boardFolderAskPart(t,async()=>{await boardRefresh();await boardOpen(id,{again:true})}));   // 1.323.0: Allow and Decline first
  if(t.circle&&typeof circlePart==='function')body.append(...circlePart(t,async()=>{await boardRefresh();await boardOpen(id,{again:true})}));   // hub 1.267.0: it goes in circles (static/js/circles.js)
  if(t.plan&&typeof boardPlanButton==='function')body.append(boardPlanButton(id));   // hub 1.264.0: the leader's list of tasks waits for you
  if(t.git_work&&typeof gitWorkOut==='function'){const w=t.git_work,p=el('p',undefined,'small-note');p.append('Came from '+w.forge+': ',gitWorkOut(w.url,gitWorkName(w)),w.note?'. '+w.note:'');body.append(p)}   // hub 1.245.0 (static/js/git-work.js)
  if(typeof outsideFrom==='function'&&outsideFrom(t))body.append(el('p','The quoted part of the text was written by somebody outside. Read it before you say yes.','small-note'));   // hub 1.261.0
  const item=t.kind==='product';
  if(t.cloud&&typeof caTaskPart==='function')body.append(...caTaskPart(t,async()=>{await boardRefresh();await boardOpen(id,{again:true})}));   // hub 1.247.0
  if(t.early?.state==='review')body.append(el('p','Moved to review early: the reviewer is told the work may be unfinished.','muted small-note'));   // hub 1.134.0
  if(t.live?.out&&typeof boardLivePart==='function')body.append(...boardLivePart(t));   // hub 1.122.0: watch and steer (static/js/board_live.js); 1.323.0: up here, since it is what a running task is opened for
  for(const [label,text] of [[item?'What you asked for':'What to do',t.detail],[item?'The leader\'s answer':'Result',t.result],['Review',t.review],['What it goes back with',t.fix]])if(text)body.append(...(label==='Result'?boardResultPart(t):boardText(label,text)));
  if(typeof boardAssumedPart==='function')body.append(...boardAssumedPart(t,async()=>{await boardRefresh();await boardOpen(id,{again:true})}));   // hub 1.264.0 (static/js/board-assumed.js)
  if(t.packages&&typeof newPackagesTask==='function')body.append(...newPackagesTask(t,async()=>{await boardRefresh();await boardOpen(id,{again:true})}));   // hub 1.272.0 (static/js/new-packages.js)
  if(item&&t.tasks?.length){
    const list=el('ul',undefined,'board-item-tasks');
    for(const k of t.tasks){const li=el('li'),go=el('button',k.title,'link-button');go.type='button';go.onclick=run(()=>boardOpen(k.id),true);   // 1.81.0: open a task to reply to its agent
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
      link.onclick=run(()=>boardOpen(key),true);
      row.append(pill(BOARD_COLS.find(c=>c[0]===task.status)?.[1]||task.status,BOARD_PILL[task.status]),' ');
      row.append(link);
      list.append(row);
    }
    body.append(el('h3',title),list);
  }
  related('Prerequisites',t.depends||[]);
  related('Depends on this task',[...boardTasks.values()].filter(task=>task.depends?.includes(id)).map(task=>task.id));
  if(t.held&&typeof lookMostTaskPart==='function')body.append(...lookMostTaskPart(t,async()=>{await boardRefresh();await boardOpen(id,{again:true})}));   // hub 1.273.0
  const own=[];   // 1.323.0: its settings, in one fold
  if(t.kind==='task'&&(t.status==='todo'&&!t.handoff||t.group)){   // hub 1.108.0: a task group goes to one agent as one prompt
    const g=bInput(t.group,'none',60),alone=typeof outsideFrom==='function'&&!!outsideFrom(t),fixed=t.status!=='todo'||!!t.handoff||(alone||!!t.needs_yes)&&!t.group;g.disabled=fixed;
    const row=el('div',undefined,'actions board-group-edit');row.append(bField('Task group',g));
    if(!fixed)row.append(bButton('Save group','sm',async()=>{await api('board_task_set',{id,group:g.value.trim()});notice(g.value.trim()?'In task group '+g.value.trim()+'.':'Out of its task group.');await boardRefresh();await boardOpen(id,{again:true})}));
    own.push(el('h3','Task group'),el('p','Tasks of one item with the same group name go to one agent as one prompt: it does them together in one copy of the project and saves once, so they never clash. Leave it empty to run this task on its own.'+(alone?' This one came from outside, so it goes out by itself.':t.needs_yes?' This one waits for your yes: say it first, then put it in a group.':''),'muted small-note'),row);
  }
  if(typeof laterTaskPart==='function')own.push(...laterTaskPart(t,async()=>{await boardRefresh();await boardOpen(id,{again:true})}));   // hub 1.242.0
  if(typeof roomPart==='function')own.push(...roomPart(t,async()=>{await boardRefresh();await boardOpen(id,{again:true})}));   // hub 1.274.0: when there is room (static/js/plan-room.js)
  if(typeof pplTaskPart==='function')own.push(...pplTaskPart(t,async()=>{await boardRefresh();await boardOpen(id,{again:true})}));   // hub 1.259.0: wait for a person (static/js/people-tasks.js)
  if(typeof costStopPart==='function')own.push(...costStopPart(t,async()=>{await boardRefresh();await boardOpen(id,{again:true})}));   // hub 1.257.0
  if(typeof thinkPart==='function')own.push(...thinkPart(t,async()=>{await boardRefresh();await boardOpen(id,{again:true})}));   // hub 1.268.0
  if(t.skip_review&&!['done','cancelled'].includes(t.status))own.push(...boardSkipPart(t,id,async()=>{await boardRefresh();await boardOpen(id,{again:true})}));   // hub 1.134.0
  if(t.folders&&(t.folders.length||!['done','cancelled'].includes(t.status)))own.push(...boardFoldersPart(t,async()=>{await boardRefresh();await boardOpen(id,{again:true})}));   // hub 1.98.0
  if(own.length)body.append(boardOwnFold(t,own));
  if(t.tools)body.append(...boardToolsPart(t,async()=>{await boardRefresh();await boardOpen(id,{again:true})}));   // hub 1.87.0: the tools it needs
  if(t.took_over){const p=el('p');p.append(timeEl(t.took_over.at),' '+boardTakeover(t.took_over));body.append(el('h3','Who has it now'),p)}   // hub 1.117.0
  if(t.verified)body.append(...boardVerifiedPart(t.verified));   // hub 1.154.0: its claims next to what the hub found
  if(t.acceptance)body.append(...boardAcceptancePart(t,async()=>{await boardRefresh();await boardOpen(id,{again:true})}));   // hub 1.163.0: what done means
  if(t.kind==='task'&&t.project&&t.handoff&&t.handoff!=='api')body.append(...boardPreviewPart(t,async()=>{await boardOpen(id,{again:true})}));   // hub 1.163.0: a private preview
  {const go=el('button','Whole history in the Work Log','link-button'),line=el('p',undefined,'small-note');go.type='button';go.onclick=run(()=>workLogTask(t.id));line.append(go);body.append(line);const read=typeof gvTaskLink==='function'&&gvTaskLink(t);if(read)body.append(read);
    if(typeof takeOutPart==='function')body.append(...takeOutPart(t,async()=>{await boardRefresh();await boardOpen(id,{again:true})}))}   // take back out: hub 1.271.0 (static/js/take-out.js); 1.243.0: read its change (static/js/guided-review.js); hub 1.155.0 (1.194.1: append() returns nothing, so chaining it threw and no card opened)
  if(t.files?.length&&typeof rfShown==='function')body.append(el('h3','Files that came with it'),rfShown(t.files,id=>api('talk_file_read',{id})));   // hub 1.241.0
  if(t.shots?.length)body.append(...boardShotsPart(t));   // hub 1.121.0: before and after pictures from its last try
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
  const after=async()=>{await boardRefresh();await boardOpen(id,{again:true})};
  const asked=!!t.circle?.waits,out=t.handoff&&(asked||['underway','review'].includes(t.status));   // asked: hub 1.267.0, paused and waiting for you: the run is still out
  if(out&&t.settings_newer)body.append(el('p','Settings changed since this run started ('+t.settings_newer+'). This run keeps the settings it started with: Restart with current settings to use the new ones now.','board-note'));   // hub 1.112.0
  const split=item&&t.tasks?.length;
  if(t.status!=='cancelled'&&!split){   // hub 1.81.0: reply to the agent from any task (or an item not broken down yet), whatever its state
    const answered=!!(t.result||t.review);
    const waits=out||boardInCloud(t);   // hub 1.247.0: a reply to a cloud task goes with its result
    const msg=bArea('',waits?'Your words go to the agent with the answer that is out now':t.needs_yes?'What to tell the agent when it starts. It still waits until you press Approve':answered?'What should be fixed or done next, in your words':t.note?'What to tell the agent before it tries again, for example where to look':'What to tell the agent when it picks this up',4000);msg.id='board-reply-text';
    const send=bButton(waits?'Send with the answer':t.needs_yes?'Keep this for the agent':answered?'Send back with this':'Send to the agent','sm primary',async()=>{
      if(!msg.value.trim())throw Error('Write your reply first.');
      const r=await api('board_task_reply',{id,message:msg.value});msg.value='';if(typeof tpDrafts!=='undefined')tpDrafts.delete(id);   // 1.213.0: sent, so no longer a reply being written
      notice(r.queued?'Saved: it goes to the agent with the answer that is out now.':r.needs_yes?'Saved: it goes with the task. Nothing starts before your yes (Approve).':'Sent: the board hands it out again with your reply.');await after()});
    const f=el('div',undefined,'board-fix');
    if(t.replies?.length){
      const w=el('ul',undefined,'board-events');for(const x of t.replies){const li=el('li');li.append(timeEl(x.at),' '+x.message);w.append(li)}
      f.append(el('p',waits||t.status!=='needs_you'?'Waiting to go with the answer that is out now:':'Waiting until you send the task back to work:','muted small-note'),w);
    }
    f.append(bField('Reply to the agent',msg),send);body.append(f);
  }else if(split&&t.status!=='cancelled')body.append(el('p','To reply to an agent, open one of the tasks above.','muted small-note'));
  if(t.needs_yes)acts.append(bButton('Approve','sm primary',async()=>{await api('board_task_set',{id,approve:true});await after()}));
  if(t.tools?.state==='needs_ok'&&t.status!=='cancelled'){   // hub 1.87.0: Needs your OK on tools
    const names=t.tools.tools.filter(x=>x.new).map(x=>x.name).join(', ');
    acts.append(bButton('Approve tools','sm primary',async()=>{
      if(!await askYesNo({title:'Approve these tools?',text:`Board work in this project may then use ${names}. Claude Code gets them as allow rules in each task's folder; later items that need only these do not ask again.`,yes:'Approve tools'}))return;
      await api('approval_approve',{id:'tools:'+id});notice('Approved. Its tasks go out at the board\'s next look.');await after()}),
     bButton('Edit tools','sm',async()=>boardToolsEdit(t,after)),
     bButton('Decline tools','sm danger-ghost',async()=>{
      if(!await askYesNo({title:'Decline these tools?',text:`Its tasks go ahead without ${names}, and the agent is told they were not approved. Cancel the item instead to stop the work.`,yes:'Decline tools',danger:true}))return;
      await api('approval_decline',{id:'tools:'+id});notice('Declined. Its tasks go ahead without them.');await after()}));
  }
  if(item&&!t.tasks?.length&&!t.handoff&&['todo','needs_you'].includes(t.status))acts.append(bButton('Add as one task','sm',async()=>{
    if(!await askYesNo({title:'Add it as one task?',text:'It goes on the board as one task, as you wrote it, without the leader breaking it down.',yes:'Add as one task'}))return;
    await api('board_task_set',{id,as_task:true});notice('On the board as one task.');await after()}));
  if(boardCanMove(t))acts.append(bButton('Move to review','sm primary',async()=>boardMoveToReview(id,after)));   // hub 1.134.0
  if(out&&!boardInCloud(t))acts.append(bButton('Restart with current settings',t.settings_newer?'sm primary':'sm',async()=>{if(await boardRestart(id))await after()}));   // hub 1.112.0
  if(typeof beOpen==='function'&&BE_OPEN.includes(t.status))acts.append(bButton('Edit','sm',()=>beOpen(t,after)));   // hub 1.239.0 (static/js/board-edit.js)
  if(!t.flow_waits&&['todo','underway','review','needs_you'].includes(t.status))acts.append(bButton(t.paused?'Resume':'Pause','sm',async()=>{   // hub 1.108.0
    const r=await api('board_task_set',{id,paused:!t.paused});notice(t.paused?(r?.waits_person?'Your pause is over. It still waits for a person.':'Resumed: it goes out when its turn comes.'):item?'Paused: its tasks wait in To do until you resume it. Work out now finishes.':'Paused: it waits in To do until you resume it. Work out now finishes.');await after()}));
  if(t.waits_person&&!t.paused_too&&['todo','underway'].includes(t.status))acts.append(bButton('Pause it too','sm',async()=>{   // hub 1.259.0
    await api('board_task_set',{id,paused:true});notice('Paused: when the person is done it stays here until you resume it.');await after()}));
  if(['todo','underway','review','needs_you'].includes(t.status))acts.append(bButton(t.ask?'Run in the background':'Ask before it runs','sm',async()=>{   // hub 1.76.0
    await api('board_task_set',{id,ask:!t.ask});notice(t.ask?'Its work runs in the background from now on.':'Its computer asks before its work runs from now on.');await after()}));
  if(['todo','underway','review','needs_you'].includes(t.status)&&typeof t.use_tools==='boolean')acts.append(bButton(t.use_tools?"Don't use tools":'Use tools','sm',async()=>{   // hub 1.98.0
    await api('board_task_set',{id,use_tools:!t.use_tools});notice(t.use_tools?'Its work gets no tools beyond its folder from now on.':'Its work gets the tools its leader names from now on.');await after()}));
  const again=item?(t.tasks||[]).filter(k=>k.status==='needs_you'&&k.answered).length:(t.status==='needs_you'&&t.result?1:0);   // hub 1.82.1
  if(again&&!asked)acts.append(bButton('Review again','sm primary',async()=>{
    if(item&&!await askYesNo({title:again===1?'Send its task back for review?':`Send its ${again} tasks back for review?`,text:again===1?'Its task in Needs you goes back for review.':`Its ${again} tasks in Needs you go back for review, together.`,yes:'Send for review'}))return;
    await api('board_task_set',{id,status:'review'});notice('Sent back for review.');await after()}));
  if(['needs_you','done','cancelled'].includes(t.status)&&!asked)acts.append(bButton('Back to To do','sm',async()=>{if(!await boardCloudAgain(t))return;await api('board_task_set',{id,status:'todo'});await after()}));
  if(['todo','underway','review','needs_you'].includes(t.status)){
    acts.append(bButton('Mark done','sm',async()=>{if(!await askYesNo({title:item?'Mark this item done?':'Mark this task done?',text:'It is accepted as it is.',yes:'Mark done'}))return;await api('board_task_set',{id,status:'done'});await after()}),
      bButton(item?'Cancel item':'Cancel task','sm',async()=>{if(!await askYesNo({title:item?'Cancel this item?':'Cancel this task?',text:boardInCloud(t)?'The hub stops waiting for the cloud task. Stop it on its page too, or it goes on using your plan.':out?'The work that is out now is withdrawn.':item?'Its open tasks are cancelled too.':'',yes:item?'Cancel item':'Cancel task',no:'Keep it',danger:true}))return;await api('board_task_set',{id,status:'cancelled'});await after()}));
  }
  if(['done','cancelled'].includes(t.status)&&!out)acts.append(bButton('Remove','sm danger',async()=>{
    if(!await askYesNo({title:item?'Remove this item?':'Remove this task?',text:item?'Its tasks and their history are removed too.':'Its history is removed too.',yes:item?'Remove item':'Remove task',danger:true}))return;
    await api('board_task_remove',{id});if(boardWanted===id)shut(d);await boardRefresh()}));
  if(['done','cancelled'].includes(t.status)&&typeof wdTaskAgain==='function'&&portalMay('board_task_add'))acts.append(bButton('Use again','sm',()=>wdTaskAgain(t)));   // 1.305.0: a new one like it (static/js/use-again.js)
  const close=el('button','Close','sm');close.type='button';close.onclick=()=>shut(d);acts.append(close);
  boardShow(d);boardOpenPast=false;
  return t;   // 1.258.1: what was read, for the summary at its top (board-views.js)
}
/* ---- the settings of a task in one fold (hub 1.323.0): open when one of them is set or needs an answer; drawn again it stays as you left it, unless something more was set ---- */
let boardOwnLast={id:'',why:'',box:null};
function boardOwnWhy(t){return [t.group,t.not_before,t.room&&'room',t.waits_person&&'person',t.cost&&(t.cost.stopped?'stopped':'limit'),t.thinking?.own,t.skip_review?.choice,...(t.folders||[]).filter(x=>x.state!=='needs_ok').map(x=>x.id)].filter(Boolean).join('|')}
function boardOwnFold(t,parts){
  const d=el('details',undefined,'bv-history board-own'),why=boardOwnWhy(t),was=boardOwnLast.id===t.id?boardOwnLast:null;
  d.open=was?was.box.open||!!why&&why!==was.why:!!why;
  d.append(el('summary','Settings of this '+(t.kind==='product'?'item':'task')),...parts);boardOwnLast={id:t.id,why,box:d};return d;
}
/* It stands still until you say Allow or Decline (1.323.0; the hub says folder_ask from then on). own: the ask is its own, not its item's, so that one ask counts once. */
function boardFolderAsked(t,own){const rows=(t.folders||[]).filter(x=>x.state==='needs_ok'&&(!own||!x.from_item));return !!rows.length&&(t.folder_ask===undefined?t.status==='todo':t.folder_ask)}
/* What waits for a yes, over everything else in the pop-up (1.323.0). One its item asked for is answered there. */
function boardFolderAskPart(t,after){
  const rows=['done','cancelled'].includes(t.status)?[]:(t.folders||[]).filter(x=>x.state==='needs_ok');if(!rows.length)return [];
  const list=el('ul',undefined,'board-tools');
  for(const x of rows){
    const li=el('li');li.append(el('strong',x.path),' '+(x.access==='read'?'read only':'read and change')+(x.reason?': '+x.reason:''),' ');
    if(x.from_item)li.append(bButton('Open its item to answer','sm',()=>boardOpen(t.product)));
    else li.append(bButton('Allow','sm primary',async()=>{
      if(!await askYesNo({title:'Allow this folder?',text:`This task may then ${x.access==='read'?'read':'read and change'} ${x.path}.`+(x.access==='write'?' It may also delete files there.':''),yes:'Allow folder'}))return;
      await api('approval_approve',{id:'folder:'+x.id});notice("Allowed. The task goes out at the board's next look.");await after()}),
      ' ',bButton('Decline','sm danger-ghost',async()=>{await api('approval_decline',{id:'folder:'+x.id});notice('Declined. The task goes ahead without it.');await after()}));
    list.append(li);
  }
  return [el('h3',rows.length===1?'Needs your OK on a folder':'Needs your OK on '+rows.length+' folders'),list];
}
/* ---- skip review (hub 1.134.0, hubstore/board_fast.py): put working code first ---- */
function boardSkipPart(t,id,after){
  const sk=t.skip_review,item=t.kind==='product';
  const pick=bSelect([['','Follow '+(item?'its project':'its item and project')],['skip','Skip review: Done once its checks pass'],['review','Always review it']],sk.choice||'');
  const why=sk.required?'Its project requires review, so it is reviewed whatever you pick here.':item?'Its tasks follow this unless they have their own choice.':
    sk.on?'Its finished work goes to Done without a review ('+sk.why+').':sk.why||'';
  const row=el('div',undefined,'actions board-group-edit');row.append(bField('Review',pick),bButton('Save','sm',async()=>{
    await api('board_task_set',{id,skip_review:pick.value});
    notice(pick.value==='skip'?(sk.required?'Saved, but its project requires review, which wins.':'Saved: its finished work goes to Done once its checks pass.'):pick.value==='review'?'Saved: it is always reviewed.':'Saved: it follows '+(item?'its project.':'its item and project.'));await after()}));
  const out=[el('h3','Skip review'),row];if(why)out.push(el('p',why,'muted small-note'));
  return out;
}
/* ---- folders outside a task's own (hub 1.98.0, hubstore/board_folders.py) ---- */
function boardFoldersPart(t,after){
  const rows=(t.folders||[]).filter(x=>x.state!=='needs_ok'||['done','cancelled'].includes(t.status)),waits=(t.folders||[]).length-rows.length,list=el('ul',undefined,'board-tools'),out=[el('h3','Folders outside its own')];
  for(const x of rows){
    const [word,tone]=BOARD_FOLDER_STATES[x.state]||[x.state,'neutral'],li=el('li');
    li.append(pill(word,tone),' ',el('strong',x.path),' '+(x.access==='read'?'read only':'read and change')+(x.reason?': '+x.reason:'')+(x.from_item?' (allowed on its item)':''));
    if(!['declined','needs_ok'].includes(x.state)&&!x.from_item)li.append(' ',bButton('Remove','sm ghost',async()=>{
      if(!await askYesNo({title:'Take this folder off?',text:`Work handed out from now on no longer gets ${x.path}.`,yes:'Take it off',danger:true}))return;
      await api('board_folder_remove',{id:x.id});await after()}));
    list.append(li);
  }
  out.push(rows.length?list:el('p',waits?'What it asked for waits for you at the top.':'None. Its agent works in its own task folder; it can ask for another folder, and you decide.','muted small-note'));
  if(!['done','cancelled'].includes(t.status)){
    const det=document.createElement('details');det.className='board-tools-how';
    const path=bInput('','/absolute/path or C:/path',400),acc=bSelect([['write','Read and change'],['read','Read only']],'write'),why=bInput('','Why (optional)',200);
    const pair=el('div',undefined,'field-pair');pair.append(bField('Folder',path),bField('Access',acc),bField('Why',why));
    det.append(el('summary',t.kind==='product'?'Allow a folder for all its tasks':'Allow a folder'),pair,bButton('Allow it','sm',async()=>{
      if(!path.value.trim())throw Error('Type the folder first.');
      await api('board_folder_allow',{id:t.id,path:path.value.trim(),access:acc.value,reason:why.value.trim()});path.value=why.value='';notice('Allowed.');await after()}));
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
  if(typeof tpKeep==='function')tpKeep();   // what is typed in the panel's boxes comes back with Back
  boardToolsOpen=true;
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
    const r=await api('board_tools_edit',{id:t.id,tools});notice(r.state==='not_used'?'Saved. Use tools is off for it, so none were added.':'Saved. New ones are on its project now.');boardToolsOpen=false;await after()}),
    bButton('Back','sm',async()=>{boardToolsOpen=false;return after()}));
  boardShow(d);
}
function boardReadinessPreview(form,proj){
  if(!portalMay('board_preflight'))return;
  const panel=el('details'),result=el('div');
  result.setAttribute('aria-live','polite');
  const size=bSelect([['small','Small task'],['big','Large task']],'small');
  let generation=0;
  function clear(){generation++;result.replaceChildren()}
  proj.addEventListener('change',clear);
  size.addEventListener('change',clear);
  const check=bButton('Check readiness','sm',async()=>{
    const seq=++generation;
    result.replaceChildren();
    const p=await api('board_preflight',{project_id:proj.value,size:size.value});
    if(seq!==generation||!panel.isConnected)return;
    const lines=[...p.missing];
    if(!p.agents_ready&&!lines.length)lines.push('No agent can take work now');
    // 1.307.0: what holds everything there comes first, and nothing is called ready under it
    const n=p.agents_ready;result.append(el('p',p.held?'Nothing starts there now.':countNoun(n,'agent')+' can take work now'+(p.containers?`, and ${countNoun(p.eligible.length,'computer')} can run it in Docker`:'')+'.'));
    for(const line of lines)result.append(el('p',line.replace(/[.]?$/,'.'),'muted'));
    if(!p.held)for(const host of p.hosts)result.append(el('p',host.label+': '+(host.eligible?'can take it':host.why.join(', ')),'small-note'));
  });
  panel.append(el('summary','Check before adding'),el('p','Who could take work for this project now. Nothing is sent. The leader decides how big each task is.','muted small-note'),bField('Example size',size),check,result);
  form.append(panel);
}

function projectWorkGroups(open){
  const goals=new Map();
  for(const task of open)if(task.kind==='product')goals.set(task.id,{task,children:[]});
  const other=[];
  for(const task of open){
    if(task.kind==='product')continue;
    const group=goals.get(task.product);
    if(group)group.children.push(task);else other.push(task);
  }
  return {goals:[...goals.values()],other};
}
/* 1.210.1: the board could not be read. An older hub that has no board stays quiet; anything else is said above the board, with a Retry. */
function boardLoadMissing(err){return !err||/unknown operation/i.test(err.message||'')}
function boardLoadNote(err){
  let n=$('board-load-note');
  if(boardLoadMissing(err)||(typeof panelAway==='function'&&panelAway(err))){if(n)n.remove();return}   // 1.231.0: offline or signed out, a banner says it
  const box=$('board-panel');
  if(!box||!box.parentNode)return;
  if(!n){n=el('div',undefined,'banner banner-warn');n.id='board-load-note';n.setAttribute('role','status')}
  const retry=el('button','Retry','sm');retry.type='button';retry.onclick=()=>{n.remove();boardRefresh()};
  const text=el('span',(boardTasks.size?'The board could not be updated, so this may be out of date: ':'The board could not be loaded: ')+(err.message||'no answer')+' ');
  n.replaceChildren(text,retry);
  if(n.nextSibling!==box)box.before(n);
}
/* 1.210.1: what was typed in Add stays when the pop-up is closed without sending (Escape, Cancel), for this visit; sending it clears it. */
let boardAddDraft=null;   // 1.305.0: and through a reload (static/js/drafts.js)
function boardAdd(context=null){   // hub 1.73.0: one way in: every item goes to the leader, which breaks it into tasks before they reach the board
  let d=$('board-add-dialog');
  if(!d){d=el('dialog');d.id='board-add-dialog';d.setAttribute('aria-labelledby','board-add-title');d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});document.body.append(d)}
  const form=el('form');
  const title=bInput('','What you want done, in a line',200),detail=bArea('','More about it (optional): what it is for, what done looks like. The leader breaks it into tasks from this; a small item stays one task.',8000);
  const given=context?.given||null,at=given?given.keep||'':'add',keeps=at&&typeof wdDraftGet==='function'?at:'',was=keeps?wdDraftAll(keeps):null;   // 1.305.0: given.keep: its changes are kept too
  if(!given&&was&&!boardAddDraft)boardAddDraft=was.v;   // given, 1.249.0: opened filled in by another page (static/js/again.js), which also says how it is sent
  const fromHome=!!context?.available,settings=fromHome?context.settings:given?.settings||boardSettingsState;
  const proj=bSelect([['',fromHome?'Choose a project':'No project'],...(fromHome?context.available:bProjects())],fromHome?(context.project||''):'');
  const has=v=>v!==undefined&&[...(proj.options||[])].some(o=>o.value===v);
  if(!given&&!proj.value&&typeof wdProject==='function'){const p=wdProject();if(has(p))proj.value=p}   // 1.305.0: where you are, the Board's filter, the last one
  const first=proj.value;let files=null;
  proj.required=fromHome;
  const prio=bSelect(BOARD_PRIORITY,'2');
  const rows=fromHome?[...(context.queue.items||[]),...Object.values(context.queue.columns).flat()]:[...boardTasks.values()];
  const open=rows.filter(t=>!['done','cancelled'].includes(t.status));
  const waits=typeof beWaits==='function'?beWaits({id:null,product:null},[],open):null,deps=waits?null:bSelect(open.map(t=>[t.id,t.title]),[],true),waitsFor=()=>waits?waits.get():[...deps.selectedOptions].map(o=>o.value);   // 1.307.0: boxes to tick, as Edit has them (static/js/board-edit.js)
  if(deps)deps.size=Math.min(5,Math.max(2,open.length));
  title.required=true;
  const kept=el('p','','muted small-note');kept.hidden=true;
  if(given){
    title.value=given.title||'';detail.value=given.detail||'';if([...proj.options].some(o=>o.value===given.project))proj.value=given.project;if(given.priority)prio.value=String(given.priority);
    kept.append(given.note||'');kept.hidden=!given.note;
    if(was){title.value=was.v.title||'';detail.value=was.v.detail||'';if(has(was.v.project))proj.value=was.v.project;if(was.v.prio)prio.value=was.v.prio;
      kept.replaceChildren(wdBack(()=>{wdDraftPut(keeps,null);if(given.fresh)run(given.fresh)();else boardAdd(context)}));kept.hidden=false}
  }else if(boardAddDraft){
    title.value=boardAddDraft.title||'';detail.value=boardAddDraft.detail||'';if(boardAddDraft.project!==undefined)proj.value=has(boardAddDraft.project)?boardAddDraft.project:'';if(boardAddDraft.prio)prio.value=boardAddDraft.prio;
    const clear=el('button','Start fresh','sm');clear.type='button';clear.onclick=()=>{if(files)files.clear();proj.value=first;proj.onchange();goes?.draw();prio.value='2';title.value='';detail.value='';later?.put(null);stopAt?.put('');think?.put('');planTick?.put(false);room?.put(null);boardAddDraft=null;if(keeps)wdDraftPut(keeps,null);kept.hidden=true;title.focus()};   // last: emptying a box keeps what still stands in the others
    kept.append('What you typed before is back'+(proj.value&&proj.value!==first&&proj.options?', for '+proj.options[proj.selectedIndex].textContent:'')+'. '+(boardAddDraft.project&&!has(boardAddDraft.project)?'Its project is not in the list now. ':'')+'Check the choices below before you add it. ',clear);kept.hidden=false;
  }
  let later=null,stopAt=null,think=null,planTick=null,room=null;   // 1.258.1: when it goes out, its limit and the look at the plan are kept with the text
  const keepDraft=()=>{
    const own=files?files.kept():[],more={project:proj.value,...(prio.value!=='2'?{prio:prio.value}:{}),...(own.length?{files:own}:{})};   // 1.305.0
    if(given){if(keeps)wdDraftPut(keeps,{title:title.value,detail:detail.value,project:proj.value,prio:prio.value,files:own});return}
    const at=later?.keep()||null,stop=stopAt?.keep()||'',hard=think?.keep()||'',plan=!!planTick?.tick.checked,wait=room?.keep()||null;boardAddDraft=title.value||detail.value||at||stop||hard||plan||wait?{title:title.value,detail:detail.value,at,stop,hard,plan,wait,...more}:own.length?{title:'',detail:'',...more}:null;if(keeps)wdDraftPut(keeps,boardAddDraft)};
  title.addEventListener('input',keepDraft);detail.addEventListener('input',keepDraft);
  const h=el('h2',fromHome?'New task':'Add to the board');h.id='board-add-title';
  // hub 1.160.0: a "Needs:" line in the detail is read back the way the board reads it (hubstore/board_capacity.py board_needs_preview)
  const needsNote=el('p','','muted small-note');needsNote.hidden=true;needsNote.setAttribute('aria-live','polite');let needsSeq=0,needsTimer=0;
  detail.addEventListener('input',()=>{clearTimeout(needsTimer);needsTimer=setTimeout(async()=>{
    const seq=++needsSeq;
    if(!/^\s*needs\s*:/im.test(detail.value)||(typeof portalMay==='function'&&!portalMay('board_needs_preview'))){needsNote.hidden=true;return}
    const got=await api('board_needs_preview',{detail:detail.value}).catch(()=>null);
    if(seq!==needsSeq||!got)return;
    needsNote.textContent='The board reads this as '+got.summary+'.'+[...got.notes,...got.problems].map(x=>' '+x+'.').join('');
    needsNote.hidden=false;
  },400)});
  // hub 1.241.0: pictures and files for whoever works on it (static/js/request-files.js); they stay with the item and are not saved in the project
  files=typeof rfBox==='function'&&(typeof portalMay!=='function'||portalMay('talk_file_put'))?rfBox({put:(name,data)=>api('talk_file_put',{name,data}),drop:id=>api('talk_file_drop',{id}),changed:()=>{if(ready)keepDraft()}}):null;
  let ready=false;if(files)files.on(form,detail);const saved=given?was?.v:boardAddDraft,mine=saved?.files||[],late=mine.length&&!(was&&Date.now()-was.at<WD_FILES);   // 1.305.0: files wait at the hub for a day
  if(files&&mine.length&&!late)files.have(mine);else if(mine.length)kept.append('Its files are not here any more: add them again. ');
  if(files&&!saved&&given?.files?.length)files.have(given.files);ready=true;   // 1.292.0: a quick note's files come along
  const tpl=!given&&typeof ttAddBox==='function'?ttAddBox({title,detail,proj,prio}):null;   // hub 1.244.0: start from a template (static/js/task-templates.js)
  form.append(h,kept,...(tpl?[tpl.box]:[]),bField('Title',title),bField('Detail',detail),...(files?[files.button,files.node]:[]),needsNote,bField('Project (agents save their work there)',proj));
  boardReadinessPreview(form,proj);
  const pair=el('div',undefined,'field-pair');pair.append(bField('Priority',prio));form.append(pair);
  const more=el('details',undefined,'board-add-more'),moreSaid=el('summary','More choices'),rest=el('div');more.append(moreSaid,rest);form.append(more);   // hub 1.291.0: what is seldom changed; the line names what is
  form.addEventListener('invalid',()=>{more.open=true},true);
  const askFirst=!!settings?.ask_first,[askL,askC]=bCheck('Ask on the computer before its work runs (otherwise it runs in the background)',askFirst);rest.append(askL);
  const useFirst=settings?.use_tools!==false,[useL,useC]=bCheck('Use tools: its agents get the tools the leader names',useFirst);rest.append(useL);   // hub 1.98.0
  planTick=!given&&typeof boardPlanTick==='function'?boardPlanTick():null;if(planTick)rest.append(planTick.box);   // hub 1.264.0: look at the plan first (static/js/board-plan.js)
  const [skipL,skipC]=bCheck('Skip review (working code first): its tasks go to Done once their checks pass',false);if(!fromHome)rest.append(skipL);   // hub 1.134.0
  const [deployLabel,deploy]=bCheck('Request deployment after completion',false);
  const note=el('p','Holds new project syncs until this work ends. Each configured home agent needs approval to deploy the reviewed revision using its local steps.','muted small-note');
  // hub 1.153.0: where it deploys (static/js/deploy-targets.js, hubstore/deploy_targets.py): the project's home, or a Docker stack on a computer
  // that allows Docker deploys, new or existing. Owners only; others keep the home computers the project already has.
  const where=el('select');where.id='board-add-deploy-to';const whereL=bField('Deploy to',where),whereNote=el('p','','muted small-note');
  whereL.hidden=whereNote.hidden=true;let whereSeq=0;
  const fillWhere=async()=>{
    const seq=++whereSeq;where.replaceChildren();whereNote.textContent='';
    if(!deploy.checked||!proj.value||typeof deployTargetOptions!=='function'||(typeof portalMay==='function'&&!portalMay('deploy_targets_list'))){whereL.hidden=whereNote.hidden=true;return}
    const got=await deployTargetOptions(proj.value).catch(e=>({options:[],note:e.message}));
    if(seq!==whereSeq)return;
    for(const [v,t] of got.options){const o=el('option',t);o.value=v;where.append(o)}
    whereL.hidden=!got.options.length;whereNote.textContent=got.note||'';whereNote.hidden=!got.note;
  };
  note.hidden=true;deploy.onchange=()=>{note.hidden=!deploy.checked;fillWhere()};
  const goes=typeof wdGoes==='function'?wdGoes(proj,fromHome):null;for(const x of [proj,prio])x.addEventListener('change',keepDraft);   // 1.305.0: static/js/use-again.js
  proj.onchange=()=>{goes?.draw();deploy.disabled=!proj.value;deploy.checked=false;note.hidden=true;fillWhere()};proj.onchange();
  rest.append(deployLabel,note,whereL,whereNote);
  tpl?.oneTask(one=>{if(planTick){planTick.box.hidden=one;if(one)planTick.put(false)}deployLabel.hidden=one;if(one&&deploy.checked){deploy.checked=false;deploy.onchange()}});   // one ready task cannot ask for a deploy
  if(open.length&&waits){const box=el('div',undefined,'board-add-waits');box.append(el('p','Waits for these (optional)'),waits.box);rest.append(box)}else if(open.length)rest.append(bField('Waits for these (optional)',deps));
  later=typeof laterTaskField==='function'?laterTaskField():null;if(later)rest.append(later.box);   // hub 1.242.0: not before a time (static/js/send-later.js)
  stopAt=typeof costStopField==='function'?costStopField():null;if(stopAt)rest.append(stopAt.box);   // hub 1.257.0: stop at a price (static/js/cost-stop.js)
  think=typeof thinkField==='function'?thinkField():null;if(think)rest.append(think.box);   // hub 1.268.0: how hard agents think on it (static/js/thinking.js)
  room=!given&&typeof roomField==='function'?roomField():null;if(room)rest.append(room.box);   // hub 1.274.0: when there is room (static/js/plan-room.js)
  if(!given&&boardAddDraft){if(boardAddDraft.at)later?.put(boardAddDraft.at);if(boardAddDraft.stop)stopAt?.put(boardAddDraft.stop);if(boardAddDraft.hard)think?.put(boardAddDraft.hard);if(boardAddDraft.plan)planTick?.put(true);if(boardAddDraft.wait)room?.put(boardAddDraft.wait)}
  for(const x of [later,stopAt,think,planTick,room])if(x)x.box.addEventListener('input',keepDraft);
  const moreSay=()=>{
    const said=[askC.checked!==askFirst&&(askC.checked?'asks on the computer first':'runs in the background'),useC.checked!==useFirst&&(useC.checked?'with tools':'without tools'),planTick?.tick.checked&&'plan first',skipC.checked&&'no review',deploy.checked&&'deploys after',
      (!waits&&!deps.selectedOptions?0:waitsFor().length)&&'waits for others',later?.keep()&&'goes out later',stopAt?.keep()&&'price limit',think?.keep()&&'thinking set',room?.keep()&&'when there is room'].filter(Boolean);
    moreSaid.textContent='More choices'+(said.length?': '+said.join(', '):'');
  };
  rest.addEventListener('input',moreSay);rest.addEventListener('change',moreSay);proj.addEventListener('change',moreSay);moreSay();
  const acts=el('div',undefined,'actions'),cancel=el('button','Cancel');cancel.type='button';cancel.onclick=()=>shut(d);
  const go=el('button','Add','primary');go.type='submit';acts.append(...(goes?[goes.node]:[]),cancel,go);form.append(acts);
  form.onsubmit=run(()=>withBusy(go,async()=>{
    if(files&&files.busy())throw Error('A file is still being added. Press Add again in a moment.');
    const ids=files?files.ids():[];
    const sent={...(ids.length?{files:ids}:{}),title:title.value,detail:detail.value,project_id:proj.value,priority:+prio.value,
      depends:waitsFor(),kind:'item',...(deploy.checked?{deploy_after:true}:{}),...(deploy.checked&&!whereL.hidden&&where.value?{deploy_target:where.value}:{}),...(askC.checked!==askFirst?{ask:askC.checked}:{}),...(useC.checked!==useFirst?{use_tools:useC.checked}:{}),...(skipC.checked?{skip_review:true}:{}),...(later?later.get():{}),...(stopAt?stopAt.get():{}),...(think?think.get():{}),...(planTick?planTick.get():{}),...(room?room.get():{})};
    if(given){const t=await given.send(sent);if(keeps)wdDraftPut(keeps,null);if(typeof wdProjectUsed==='function')wdProjectUsed(sent.project_id);shut(d);return given.done(t)}
    const t=tpl?.on()?await tpl.add(sent):await api('board_task_add',sent);
    boardAddDraft=null;if(keeps)wdDraftPut(keeps,null);if(typeof wdProjectUsed==='function')wdProjectUsed(sent.project_id);shut(d);notice(boardAddedWords(t,sent.plan_first));if(fromHome){
      if(currentView==='detail'&&current?.id===proj.value)await renderBoardWork();
      else await homeRefresh();
    }else await boardRefresh();
  }));
  d.replaceChildren(form);openDialog(d);title.focus();
}
/* ---- the roster and usage ---- */
function bTeamWords(s){return typeof hvWords==='function'?hvWords(s):s}   // hub 1.212.0: "your computers" are everyone's on a multi-user hub (static/js/hub-views.js)
const rosterOpen={installed:false,level:false};
function installedBlock(r){   // the agents your computers report, each with its models and a way onto the roster
  const list=[...(r.installed||[])].map(d=>({...d,on:d.computers.filter(p=>p.listening).length})).sort((a,b)=>!!b.on-!!a.on),ready=list.filter(d=>d.on).length;
  const box=el('details',undefined,'board-installed');box.open=!!rosterOpen.installed;box.ontoggle=()=>{rosterOpen.installed=box.open};   // hub 1.291.0: one line until it is needed, listening ones first
  box.append(el('summary',bTeamWords('Agents on your computers')+(list.length?` (${list.length}, ${ready} listening now)`:'')),el('p','What each computer\'s AI Hub client reports (aihub-1.32.0 or newer lists the models of nearly every agent). Add any of them as a worker or the supervisor: on one computer, or on any computer that has it.','muted small-note'));
  const rows=el('div',undefined,'rows');
  for(const d of list){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    const on=d.on;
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
  let failed=null;const r=boardAgentsState=await api('board_agents').catch(e=>{failed=e;return null});
  if(typeof panelNote==='function')panelNote(panel,failed,'the sub agents',boardRoster);   // 1.231.0: said, and what is there stays
  if(!r)return;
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
      ...(typeof caIs==='function'&&caIs(a.agent)?[pill('Cloud','info'),' ']:[]),   // hub 1.247.0
      ...(a.rank?[pill('Choice '+(pos+1),'neutral'),' ']:[]),
      pill(!a.enabled?'Off':a.listening?'Can take work':'Not now',!a.enabled?'neutral':a.listening?'success':'warn'));
    info.append(head,el('small',[a.label||!anyPc?(anyPc?'any computer that has it':a.target_label):'',a.agent?bAgentName(a.agent):'any agent',a.model&&'model '+a.model,a.thinking&&typeof thinkWord==='function'&&'thinking '+thinkWord(a.thinking).toLowerCase(),`${a.load} of ${a.max_parallel} out`,bPct(a.usage_left),bUp(a.uptime),a.projects.length&&a.projects.length+' project'+(a.projects.length===1?'':'s')].filter(Boolean).join(' · '),'muted'));
    if(anyPc&&a.goes_to_label)info.append(el('small','Goes to '+a.goes_to_label+' now','muted'));
    if(a.why)info.append(el('small',a.why,'muted'));
    const acts=el('span',undefined,'row-actions');
    const up=bButton('Move up','sm',async()=>move(a,-1)),down=bButton('Move down','sm',async()=>move(a,1));
    up.disabled=pos<=0;down.disabled=pos>=same.length-1;
    acts.append(bButton('Edit','sm',async()=>typeof caIs==='function'&&caIs(a.agent)?caEdit(a.id):boardAgentForm(a)));
    const off=bButton('Remove','sm',async()=>{if(!await askYesNo({title:'Take this agent off the board?',text:'Work it holds now finishes.',yes:'Remove agent',danger:true}))return;await api('board_agent_remove',{id:a.id});await boardRoster()});off.dataset.danger='1';
    if(typeof rowMore==='function')rowMore(acts,'board-agent-more-'+a.id,a.label||bAgentName(a.agent)||'this agent',up,down,off);else acts.append(up,down,off);   // hub 1.291.0
    row.append(icon('device','row-ico'),info,acts);rows.append(row);
  }
  const fb=r.any_agent;   // hub 1.79.0: what happens to a task none of these can take
  if(fb)rows.append(el('p',bTeamWords(!fb.on?'When none of these can take a task, it waits (any agent on your computers is off in Settings, Tasks and board).':
    fb.goes_to?`When none of these can take a task, any agent on your computers may: now ${bAgentName(fb.agent)} on ${fb.goes_to_label.replace(/ \(computer\)$/,'')}.`:
    'When none of these can take a task, any agent on your computers may, but none can now: '+fb.why+'.'),'muted small-note'));
  if(!r.agents.length)rows.append(el('p',bTeamWords('No sub agent is on the list yet. Add one to choose who takes board work; until then, any agent on your computers takes it if that is on.'),'muted small-note'));
  const add=bButton('Add an agent','sm primary',async()=>boardAgentForm(null));
  const usage=el('div',undefined,'board-usage');
  usage.append(el('h3','Usage left'));
  if(r.usage.length){const ul=el('ul',undefined,'board-usage-list');for(const u of r.usage){const li=el('li',`${u.target_label} · ${u.agent?bAgentName(u.agent):'any agent'} · ${u.meter.replace('_',' ')}: ${Math.round(u.left)}% left${u.source==='owner'?' (typed in)':''}`);li.append(' ',timeEl(u.at));ul.append(li)}usage.append(ul)}
  else usage.append(el('p','Nothing reported yet. Computers with client aihub-1.27.0 report Claude Code\'s meters by themselves; agents can call usage_left_report; or type a level in.','muted small-note'));
  const tg=bSelect([...new Map([...r.agents.filter(a=>a.target).map(a=>[a.target,a.target_label]),...r.listening.map(x=>[x.target,x.label])]).entries()],''),ag=bInput('','claude',40),left=bNum('',0,100),hours=bNum('0',0,744);
  const set=bButton('Save level','sm',async()=>{await api('board_usage_set',{target:tg.value,agent:ag.value.trim(),left:+left.value,resets_hours:+hours.value||0});await boardRoster()});
  const f=el('div',undefined,'field-pair board-usage-form');f.append(bField('Computer or app',tg),bField('Agent',ag),bField('Percent left',left),bField('Resets in (hours, 0 unknown)',hours));
  if(tg.options.length){const d=el('details',undefined,'board-usage-type');d.open=!!rosterOpen.level;d.ontoggle=()=>{rosterOpen.level=d.open};d.append(el('summary','Type in a level'),f,set);usage.append(d)}
  const form=el('div');form.id='board-agent-form';
  const cloud=typeof caOpen==='function'&&caMay('cloud_agents_get')?[' ',bButton('Cloud agents','sm',()=>caOpen())]:[];   // hub 1.247.0
  box.replaceChildren(rows,add,...cloud,form,installedBlock(r),usage);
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
  const think=typeof thinkAgentField==='function'?thinkAgentField(a,()=>({target:target.value,agent:agent.value})):null;   // hub 1.268.0
  const fill=()=>{model.setModels(bModels(agent.value,target.value));think?.look()};fill();
  agent.onchange=fill;target.onchange=fill;
  const rank=bNum(a?.rank||'',0,50);rank.placeholder='none';
  const par=bNum(a?.max_parallel||1,1,10),proj=bSelect(bProjects(),a?.projects||[],true);proj.size=Math.min(5,Math.max(2,proj.options.length));
  const [onL,on]=bCheck('On the board (takes work)',a?a.enabled:true);
  const f=el('div',undefined,'board-agent-form');
  const p1=el('div',undefined,'field-pair');p1.append(bField('Computer',target),bField('Not listed?',typed));
  const p2=el('div',undefined,'field-pair');p2.append(bField('Tier',tier),bField('Tasks at once',par),bField('Preference (1 first; empty: none)',rank));
  const p3=el('div',undefined,'field-pair');p3.append(bField('Agent',agent),bField('Model',model.wrap),...(think?[think.box]:[]));
  f.append(el('h3',a?'Change this agent':'Add an agent'),p1,p3,p2,bField('Label',label),bField('Only these projects (none picked: any)',proj),onL,
    el('p','The models listed are the ones your computers report for that agent: Claude Code\'s (opus, sonnet …), Codex\'s, or what OpenCode lists, a bridge\'s Mistral and GLM models included. Any computer that has it: the board picks the one with that agent and model that is listening, has the most usage left and is online most.','muted small-note'));
  const acts=el('div',undefined,'actions start');
  acts.append(bButton(a?'Save':'Add','sm primary',async()=>{
    const where=typed.value.trim()||target.value;
    if(!where&&!agent.value)throw Error('Pick the agent for an entry that any computer may take.');
    await api('board_agent_set',{target:where,tier:tier.value,agent:agent.value,model:model.value.trim(),label:label.value.trim(),
      max_parallel:+par.value||1,projects:[...proj.selectedOptions].map(o=>o.value),enabled:on.checked,rank:+rank.value||0,...(think?think.get():{}),...(a?{id:a.id}:{})});
    boardEditing='';await boardRoster();
  }),bButton('Cancel','sm',async()=>{boardEditing='';await boardRoster()}));
  f.append(acts);box.replaceChildren(f);(start.agent?model:target).focus();
  box.scrollIntoView?.({block:'nearest'});
}
/* ---- settings, the leader and the fallback ---- */
function leaderBlock(which,name,about,ctl,s){
  const c={};
  c.backend=bSelect(s.choices.backend.map(v=>[v,BOARD_CHOICES[v]]),ctl.backend);
  c.base_url=bInput(ctl.base_url,'https://api.example.com/v1',300);c.model=bInput(ctl.model,'model-name',100);
  c.key=bInput('',ctl.key_set?(ctl.key_ok?'Stored: type a new one to replace it':'Stored but it cannot be opened: type it again'):'Not set',500,'password');
  const [localL,localC]=bCheck('The model server is on my own network',ctl.allow_local);c.allow_local=localC;
  const [dropL,dropC]=bCheck('Remove the stored key',false);c.drop=dropC;
  const known=new Map((boardAgentsState?.listening||[]).filter(x=>!x.app).map(x=>[x.target,x.label+(x.uptime!=null?' · '+bUp(x.uptime):'')]));
  if(ctl.computer&&!known.has(ctl.computer))known.set(ctl.computer,ctl.computer);
  for(const d of bInstalled())for(const p of d.computers)if(!known.has(p.target))known.set(p.target,p.label+' (not listening now)');
  c.computer=bSelect([['','Auto: the usually-on computer that has this agent (and model)'],...known],ctl.computer);
  c.agent=bAgentSelect(ctl.agent,ctl.agent?'':'Choose an agent');c.computer_model=bModelInput(ctl.computer_model,'pick one, or type a name (empty: that computer chooses)');
  const fill=()=>c.computer_model.setModels(bModels(c.agent.value,c.computer.value));fill();c.agent.onchange=fill;c.computer.onchange=fill;
  const apiBox=el('div',undefined,'board-ctl'),pcBox=el('div',undefined,'board-ctl');
  const a1=el('div',undefined,'field-pair');a1.append(bField('API address (OpenAI-compatible or Anthropic)',c.base_url),bField('Model',c.model));
  const keyNote=el('p','','muted small-note');
  apiBox.append(a1,bField('API key (yours; stored sealed, never shown again)',c.key),localL,ctl.key_set?dropL:el('span'),keyNote);
  const c1=el('div',undefined,'field-pair');c1.append(bField('Agent',c.agent),bField('Model',c.computer_model.wrap));
  pcBox.append(bField('Computer',c.computer),c1,el('p','No key: the leader\'s work goes to that computer as a quick task, run by the agent and model you pick from what your computers report (Claude Code, Codex or OpenCode, say, each with the models it has). Auto picks the computer that is online most of the week and has that agent and model listening now.','muted small-note'));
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
  let failed=null;const s=boardSettingsState=await api('board_settings').catch(e=>{failed=e;return null});
  if(typeof panelNote==='function')panelNote(panel,failed,'the board settings',boardSettings);
  if(!s)return;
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
  const [failL,failC]=bCheck(BOARD_WORDS.failover,s.failover!==false);f.failover=failC;   // hub 1.117.0
  const [shotL,shotC]=bCheck(BOARD_WORDS.ui_shots,s.ui_shots!==false);f.ui_shots=shotC;   // hub 1.121.0
  const grid=el('div',undefined,'field-pair board-settings-grid');
  f.review=bSelect(s.choices.review.map(v=>[v,BOARD_CHOICES[v]]),s.review);grid.append(bField(BOARD_WORDS.review,f.review));
  f.pick_by=bSelect((s.choices.pick_by||[]).map(v=>[v,BOARD_CHOICES[v]]),s.pick_by);grid.append(bField(BOARD_WORDS.pick_by,f.pick_by));
  if(s.choices.leader_order){
    const choices={standard:'Leader first',review_fallback:'Fallback first for reviews',large_fallback:'Fallback first for large tasks',local_first:'Local provider first'};
    f.leader_order=bSelect(s.choices.leader_order.map(k=>[k,choices[k]||k]),s.leader_order);
    grid.append(bField('Model preference (both leaders remain eligible)',f.leader_order));
  }
  if(s.choices.circles&&typeof circleSetting==='function'){f.circles=circleSetting(s.circles);grid.append(circleChoice(bField(BOARD_WORDS.circles,f.circles),f.circles,s.circles))}   // hub 1.267.0
  const nums=['max_fixes','checkin_minutes','lease_minutes','worker_attempts','min_left','parallel','opencode_stacks','mostly_online','usually_on','unclaimed_alert_minutes','stalled_alert_minutes','quiet_alert_minutes','retry_budget'].filter(k=>s.ranges[k]);
  for(const k of nums){f[k]=bNum(s[k],...s.ranges[k]);grid.append(bField(BOARD_WORDS[k],f[k]))}
  const parts=[runL,askL,anyL,failL,toolL,mergeL,uiL,shotL,hintL,grid];
  if(s.multi){
    f.add_by=bSelect(s.choices.add_by.map(v=>[v,BOARD_CHOICES[v]]),s.add_by);const [yl,yc]=bCheck(BOARD_WORDS.people_need_yes,s.people_need_yes);f.people_need_yes=yc;
    parts.push(bField(BOARD_WORDS.add_by,f.add_by),yl,el('p',"On a hub for more than one person, board work goes only to your own computers and apps; people see only their projects' tasks.",'muted small-note'));
  }
  const leaders=BOARD_LEADERS.filter(([k])=>s[k]).map(([k,name,about])=>[k,name,leaderBlock(k,name,about,s[k],s)]);
  for(const [,,b] of leaders)parts.push(b.box);
  const plan=typeof boardPlanSetting==='function'?await boardPlanSetting(edit):null;if(plan)parts.push(plan.box);   // hub 1.264.0: look at the plan first
  const most=typeof lookMostSetting==='function'?await lookMostSetting(edit):null;if(most)parts.push(most.box);   // hub 1.273.0: at most so many waiting for you
  parts.push(await boardSkipProjects(edit));   // hub 1.134.0
  if(edit){
    const acts=el('div',undefined,'actions start');
    acts.append(bButton('Save settings','sm primary',async()=>{
      const args={running:f.running.checked,ask_first:f.ask_first.checked,any_agent:f.any_agent.checked,use_tools:f.use_tools.checked,merge_reviewed:f.merge_reviewed.checked,ui_review:f.ui_review.checked,skill_hints:f.skill_hints.checked,failover:f.failover.checked,ui_shots:f.ui_shots.checked,review:f.review.value};
      if(f.pick_by.options.length)args.pick_by=f.pick_by.value;
      if(f.leader_order)args.leader_order=f.leader_order.value;
      if(f.circles)args.circles=f.circles.value;
      for(const k of nums)args[k]=+f[k].value;
      for(const [k,,b] of leaders)args[k]=b.collect();
      if(s.multi){args.add_by=f.add_by.value;args.people_need_yes=f.people_need_yes.checked}
      await api('board_settings_set',args);if(plan)await plan.save();if(most)await most.save();notice('Board settings saved.');box._unsaved=null;await boardSettings();
    }));
    for(const [k,name,b] of leaders)acts.append(bButton('Test the '+name.toLowerCase(),'sm',async()=>{
      const kind=b.c.backend.value;
      if(kind==='none')throw Error('Pick one for the '+name.toLowerCase()+' first.');
      if(kind==='api'&&!await askYesNo({title:'Test the '+name.toLowerCase()+'?',text:'This sends one short question to the API with your key, which may cost a few tokens. Save first if you changed anything.',yes:'Send the test'}))return;
      const r=await api('board_controller_test',{which:k});
      notice(r.ok?(r.note||'The '+name.toLowerCase()+' answered: '+(r.answer||'OK')):(r.answer?'The '+name.toLowerCase()+' answered, but not as the board needs: ':'Not sent: ')+(r.why||''),!r.ok);
    }));
    parts.push(acts);
  }else for(const n of parts)for(const i of n.querySelectorAll?.('input,select,textarea')||[])i.disabled=true;
  if(box._unsaved?.())return;   // a choice not saved yet stays when the board or this tab is read again
  box.replaceChildren(...parts);
  const now=()=>JSON.stringify([...box.querySelectorAll('input,select,textarea')].filter(n=>!n.closest('.board-skip-projects')).map(n=>n.type==='checkbox'?n.checked:n.value)),was=now();
  box._unsaved=()=>now()!==was;
}
async function boardSkipProjects(edit){   // hub 1.134.0: projects whose tasks skip review
  const box=el('div',undefined,'board-skip-projects'),r=await api('board_skip_projects').catch(()=>({projects:[]}));
  const again=async()=>box.replaceWith(await boardSkipProjects(edit));   // this part alone: the settings above may not be saved yet
  box.append(el('h3','Projects that skip review'),el('p','Tasks in these projects go to Done once their checks pass, with no review. A task or item can still ask to be reviewed, and a project that requires review is always reviewed.','muted small-note'));
  const names=new Map(bProjects()),list=el('ul',undefined,'board-tools');
  for(const x of r.projects||[]){
    const li=el('li');li.append(el('strong',names.get(x.project)||x.project),x.required?' (requires review, so it is still reviewed)':'');
    if(edit)li.append(' ',bButton('Review it again','sm',async()=>{await api('board_skip_project_set',{project_id:x.project,skip:false});notice('Its tasks are reviewed again.');await again()}));
    list.append(li);
  }
  if(!r.projects?.length)list.append(el('li','None: every project follows the review setting above.','muted'));
  box.append(list);
  const free=bProjects().filter(([id])=>!(r.projects||[]).some(x=>x.project===id));
  if(edit&&free.length){
    const pick=bSelect([['','Choose a project'],...free],''),row=el('div',undefined,'actions start board-group-edit');
    row.append(bField('Add a project',pick),bButton('Skip review there','sm',async()=>{
      if(!pick.value)throw Error('Choose a project first.');
      const got=await api('board_skip_project_set',{project_id:pick.value,skip:true});notice(got.note||'Its tasks go to Done once their checks pass.');await again()}));
    box.append(row);
  }
  return box;
}
/* ---- what agents last did ---- */
function boardWorth(r){   // hub 1.253.0: Worth keeping? (static/js/suggestions.js), for your own agents
  const b=typeof suggestButton==='function'&&(typeof portalMay!=='function'||portalMay('suggestion_look'))?suggestButton({client:r.client,agent:r.agent,session:r.session,person:r.person},'sm'):null;
  return b?[' ',b]:[];
}
async function boardResults(){
  let failed=null;const rows=await api('agent_results_list',{limit:20}).catch(e=>{failed=e;return null}),box=resultsPanel();
  if(typeof panelNote==='function')panelNote(box,failed,'the agents\' results',boardResults);
  if(!rows)return;
  box.hidden=false;
  const list=$('results-list'),open=new Set([...list.querySelectorAll('details[open]')].map(d=>d.dataset.key));
  if(list.querySelector('textarea:focus')||[...list.querySelectorAll('textarea')].some(t=>t.value))return;   // a reply being written stays
  list.replaceChildren(...rows.map(r=>{
    const key=[r.client,r.agent,r.session].join('|'),d=document.createElement('details');d.className='board-result';d.dataset.key=key;d.open=open.has(key);
    const s=el('summary');s.append(el('strong',(typeof NOW_NAMES!=='undefined'&&NOW_NAMES[r.agent])||r.agent),' ',el('span',(r.computer_name||r.client_label)+(r.project_name||r.folder?' · '+(r.project_name||r.folder):''),'muted'),' ',timeEl(r.at));
    const talk=typeof nowTalk==='function'&&typeof talkNew==='function'&&(typeof portalMay!=='function'||portalMay('talk_send'));   // hub 1.241.0: Reply opens a conversation
    if(talk){d.append(s,el('p',r.task?'Task: '+r.task:'','muted small-note'),bPre(r.result),bButton('Reply','sm primary',async()=>nowTalk(r)),...boardWorth(r));return d}
    const msg=bArea('','What should it fix?',4000);
    const send=bButton('Send to that agent','sm primary',async()=>{
      if(!msg.value.trim())throw Error('Say what to fix first.');
      const h=await api('agent_reply',{client:r.client,agent:r.agent,session:r.session,message:msg.value});
      msg.value='';notice('Sent to '+(h.to_label||'that computer')+(h.warning?': '+h.warning:'.'));
    });
    d.append(s,el('p',r.task?'Task: '+r.task:'','muted small-note'),bPre(r.result),bField('Reply',msg),send,...boardWorth(r));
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
  const section=$('board-dependencies'),fits=t=>typeof bfOn!=='function'||!bfOn()||bfFits(t);   // 1.307.0: what the search and the filters let through
  const groups=[[],[],[]],limit=12;
  let blocked=0,uncertain=0,total=0;
  for(const task of boardTasks.values()){
    if(task.status!=='todo'||!task.depends?.length||!fits(task))continue;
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
  const grid=section.lastElementChild,cols=[];
  if(!section.open){grid.replaceChildren();return}
  function link(task,label,tone){
    const b=el('button',undefined,'board-card');b.type='button';
    b.append(pill(label,tone),el('strong',task.title,'board-title'));
    b.onclick=run(()=>boardOpen(task.id),true);
    return b;
  }
  for(const {task,group,edges} of groups.flat().slice(0,limit)){
    const col=el('div',undefined,'board-run-job board-list');col._k=[task,...edges].map(p=>p?p.id:'-').join();
    col.append(link(task,['Blocked','Status unknown','Prerequisites met'][group],['warn','neutral','success'][group]),
      el('small','Requires','muted'));
    for(const p of edges.slice(0,3)){
      if(!p){col.append(el('p','Unavailable or outside this view','muted small-note'));continue}
      const batch=p.status==='review'&&p.stage==='batch';
      col.append(link(p,batch?'Awaiting batch review':BOARD_COLS.find(c=>c[0]===p.status)?.[1]||p.status,batch?'success':BOARD_PILL[p.status]));
    }
    if(edges.length>3)col.append(bButton('View all '+edges.length,'sm ghost',()=>boardOpen(task.id)));
    cols.push(col);
  }
  boardPut(grid,cols);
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
  d.querySelector('summary .board-count').textContent=(r.open_all?`${open.length} of ${r.open_all} open`:open.length?`${open.length} open`:'nothing open')+(you?` · ${you} need${you===1?'s':''} you`:'');
  d.classList.toggle('board-runs-you',!!you);
  boardPut(d.querySelector('.board-run-jobs'),jobs.map(j=>{
    const box=el('section',undefined,'board-run-job');box._k='j:'+j.job;box._list=true;box.setAttribute('aria-label',j.label);
    const h=el('h4',undefined,'board-col-head');
    const bits=[j.open?`${j.open} open`:'',j.needs_you?`${j.needs_you} need${j.needs_you===1?'s':''} you`:'',j.done?`${j.done} done`:'',j.cancelled?`${j.cancelled} cancelled`:''].filter(Boolean);
    h.append(el('span',j.label),el('span',bits.join(' · '),'board-count'));box.append(h);
    const mine=open.filter(t=>t.job===j.job);
    if(mine.length){const l=el('div',undefined,'board-list board-scroll');l.setAttribute('role','list');l.append(...mine.map(boardCard));l._k='list';l._list=true;box.append(l)}
    if(j.last){const p=el('p',undefined,'muted small-note');p.append(`Last ${j.last.status==='done'?'finished':'cancelled'}: ${j.last.title} `,timeEl(j.last.at));box.append(p)}
    const all=el('button','All its runs','link-button');all.type='button';all.onclick=run(()=>boardPageShow('runs',j.job));all._k='all';box.append(all);
    return box;
  }));
}
function boardDoneSection(){
  const sec=el('section',undefined,'board-done');sec.id='board-done';sec.hidden=true;sec.setAttribute('aria-label','Completed');
  const h=el('h3',undefined,'board-col-head');h.append(el('span','Completed'),el('span','0','board-count'));
  const list=el('div',undefined,'board-done-list');list.setAttribute('role','list');
  const acts=el('div',undefined,'actions start board-done-acts');
  const more=bButton('Show more','sm',async()=>{boardDoneShown=Math.min(boardDoneShown+12,100);await boardDoneDraw(null,true)});more.dataset.role='more';
  const page=el('button','Open the Completed tab','link-button');page.type='button';page.onclick=run(()=>boardPageShow('projects'));
  acts.append(more,page);sec.append(h,list,acts);
  return sec;
}
async function boardDoneDraw(total,force){
  const sec=$('board-done');if(!sec)return;
  if(total===0&&!force){sec.hidden=true;return}
  let failed=null;const r=await api('board_completed',{view:'all',limit:boardDoneShown}).catch(e=>{failed=e;return null});
  if(typeof panelNote==='function')panelNote(sec,failed,'the finished tasks',()=>boardDoneDraw(total,true));
  if(!r)return;
  sec.hidden=!r.total;
  sec.querySelector('.board-count').textContent=String(r.total);
  await boardPressOver();boardKeepFocus(()=>boardPut(sec.querySelector('.board-done-list'),r.rows.map(boardCard)));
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
  const more=bButton('Show more','sm',async()=>{await page(list.children.length)});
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
    const heading=el('div',undefined,'panel-heading');
    heading.append(el('h3','Board work'),bButton('Refresh','sm',renderBoardWork));
    p.append(heading,el('div'));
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
  if(!current||current.id!==project)return;
  p.hidden=!open.length&&!done.total&&!runsDone.total;p.dataset.needs=String(open.filter(t=>t.status==='needs_you').length);   // 1.305.0: the mark on the Overview tab
  const jump=$('project-tasks-jump');if(jump)jump.hidden=p.hidden;
  const box=p.lastElementChild,parts=[];
  const row=t=>{const li=el('li');const go=el('button',t.title,'link-button');go.type='button';go.onclick=run(()=>boardOpen(t.id));
    li.append(pill(BOARD_COLS.find(c=>c[0]===t.status)?.[1]||t.status,BOARD_PILL[t.status]),' ',go);if(t.job_label)li.append(' ',el('small',t.job_label,'muted'));return li};
  const {goals,other}=projectWorkGroups(open);
  const list=tasks=>{
    const ul=el('ul',undefined,'board-item-tasks');
    for(const task of tasks){
      const li=row(task);
      if(task.note||task.pickup?.alert)li.append(el('p',task.note||task.pickup.label,'small-note muted'));
      ul.append(li);
    }
    return ul;
  };
  if(goals.length)parts.push(el('h4','Active objectives ('+goals.length+')'));
  for(const {task,children} of goals){
    const group=el('details',undefined,'project-goal');
    const alert=task.status==='needs_you'||children.some(t=>t.status==='needs_you'||t.pickup?.alert);
    group.open=alert||goals.length===1;
    group.append(el('summary',task.title+' / '+boardLabel(task)+(alert?' / Needs attention':'')));
    group.append(bButton('Review objective','sm ghost',()=>boardOpen(task.id)));
    if(task.note)group.append(el('p',task.note,'muted'));
    if(children.length)group.append(list(children));
    parts.push(group);
  }
  if(other.length)parts.push(el('h4','Open tasks ('+other.length+')'),list(other));
  if(!open.length)parts.push(el('p','Nothing open','muted'));
  parts.push(el('h4',`Finished (${done.total})`));
  if(done.rows.length){const ul=el('ul',undefined,'board-item-tasks');ul.append(...done.rows.map(row));parts.push(ul)}
  if(done.total>done.rows.length||runsDone.total){
    const all=el('button','See all on the Board, Completed','link-button');all.type='button';
    all.onclick=run(async()=>{view('board');$('board-page-query')&&($('board-page-query').value='');await boardPageShow('all','',project)});
    parts.push(all);
  }
  box.replaceChildren(...parts);
}
/* Every 20 seconds only where the small check below gives no answer (an older hub, or a role without it); where it does, a change or a new
   minute redraws the board, and this only catches a check that stopped (1.231.0). */
let boardStampAt=0,boardStampTried=0;
setInterval(()=>{if(Date.now()-boardStampAt>15000||Date.now()-boardDrawnAt>90000)boardRefresh()},20000);   // only while the Board shows (boardRefresh looks at currentView)
let boardStampSeen='',boardStampBusy=false;   // hub 1.141.0: a small check every 3 seconds redraws the board as soon as something moves
setInterval(async()=>{
  if(boardStampBusy||boardBusy||document.hidden||currentView!=='board')return;
  if(typeof portalMay==='function'&&typeof portalWho==='function'&&!portalMay('board_stamp',await portalWho()))return;
  boardStampBusy=true;
  try{
    const r=await api('board_stamp',{}).catch(()=>null);
    if(!r?.stamp)return;
    boardStampAt=Date.now();
    if(r.stamp===boardStampSeen)return;
    if(!boardStampSeen&&boardDrawnAt){boardStampSeen=r.stamp;return}   // the board was drawn a moment ago, when the page opened
    if(Date.now()-boardStampTried<12000)return;   // the last try failed: not every 3 seconds
    if(await boardRefresh()===true){boardStampSeen=r.stamp;boardStampTried=0}   // 1.231.0: seen only once it is drawn
    else if(!boardBusy)boardStampTried=Date.now();   // (busy: another look was under way, so ask again at the next check)
  }finally{boardStampBusy=false}
},3000);
document.addEventListener('visibilitychange',()=>boardRefresh());
document.addEventListener('pointerdown',e=>{if(e.target&&e.target.closest&&e.target.closest('#board-panel'))boardPressAt=Date.now()},true);
for(const type of ['pointerup','pointercancel'])document.addEventListener(type,()=>setTimeout(()=>{boardPressAt=0},0),true);
new MutationObserver(()=>{if(document.body.dataset.view==='board'){boardEditing='';boardRefresh(true)}}).observe(document.body,{attributes:true,attributeFilter:['data-view']});
$('board-tab').onclick=()=>view('board');
// ---- hub 1.121.0: screenshots in the board's UI review (hubstore/board_shots.py) ----
function boardShotsPart(t){
  // Before and after side by side for each page; each picture is read when the pop-up opens and opens full size in a new view when clicked.
  const grid=el('div',undefined,'board-shots');
  for(const p of t.shots){
    const row=el('div',undefined,'board-shot-row');
    row.append(el('div',p.page,'board-shot-page'));
    for(const [side,label] of [['before','Before'],['after','After']]){
      const fig=el('figure',undefined,'board-shot');const cap=el('figcaption',label);
      if(!p[side]){fig.append(el('div','No picture','muted small-note'),cap);row.append(fig);continue}
      const img=el('img');img.alt=label+' of '+p.page;img.loading='lazy';
      const open=el('button',undefined,'board-shot-open');open.type='button';open.title='Show '+label.toLowerCase()+' of '+p.page+' full size';open.append(img);
      open.addEventListener('click',()=>{if(!img.src)return;const big=el('img',undefined,'board-shot-big');big.src=img.src;big.alt=img.alt;boardShotView(big,open)});
      api('board_shot_read',{task:t.id,name:p[side].name}).then(x=>{if(x?.data&&/^image\/(png|jpeg|webp)$/.test(x.mime))img.src='data:'+x.mime+';base64,'+x.data}).catch(()=>{fig.prepend(el('div','Could not load it','muted small-note'))});
      fig.append(open,cap);row.append(fig);
    }
    grid.append(row);
  }
  return [el('h3','Screenshots'),el('p','Pictures the agent took of the pages it changed, before and after; the reviewer saw them too.','muted small-note'),grid];
}
function boardShotView(img,from){
  // A picture full size over the task pop-up (inside it, since the pop-up is in the top layer); Escape, a click on it or Close closes it.
  const back=el('div',undefined,'board-shot-overlay');back.tabIndex=-1;back.setAttribute('role','dialog');back.setAttribute('aria-label',img.alt);
  const close=el('button','Close','btn sm');close.type='button';
  const done=()=>{back.remove();from?.focus()};
  close.addEventListener('click',done);back.addEventListener('click',e=>{if(e.target===back||e.target===img)done()});
  back.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();done()}});
  back.append(close,img);(from?.closest('dialog')||document.body).append(back);close.focus();
}

/* ---- the Work Log (hub 1.155.0; Work Log P1, docs/work-log.md): what changed, who verified it, what runs and what needs attention ---- */
const WL_OUTCOMES=[['','Any outcome'],['waiting','Not finished yet'],['partial','Partly done'],['failed','Failed or stopped'],['closed_by_hand','Closed by hand'],['unverified','Done, not verified'],['verified','Done and verified']];
const WL_PILL={verified:'success',unverified:'neutral',closed_by_hand:'warn',failed:'danger',partial:'warn',waiting:'neutral',live:'success',failed_deploy:'danger',rolled_back:'warn'};
const WL_KIND_WORDS={dispatch:'Sent',pickup:'Taken',save:'Saved',attempt:'Attempt',finish:'Finished',check:'Checked',review:'Review',fix:'Fix',approval:'Approval',
  provider:'Provider',failure:'Failure',deploy:'Deploy',rollback:'Recovery',close:'Closed',note:'Note'};
/* What a line of the timeline says after its kind: the hub's words often start with that word themselves ("Taken: ...", "Saved revision 5"), and it is not said twice (1.312.6). */
function wlSaid(e){
  const word=WL_KIND_WORDS[e.kind]||e.kind,text=String(e.text||''),next=text.slice(word.length);
  return text.toLowerCase().startsWith(word.toLowerCase())&&/^:? /.test(next)?next.replace(/^:? +/,''):text;
}
function wlDialog(){
  let d=$('worklog-dialog');
  if(d)return d;
  d=el('dialog',undefined,'wide');d.id='worklog-dialog';d.setAttribute('aria-labelledby','worklog-title');
  const head=el('div',undefined,'dialog-head'),title=el('h2','Work Log');title.id='worklog-title';head.append(title);
  const body=el('div',undefined,'dialog-body');body.id='worklog-body';
  const acts=el('div',undefined,'actions'),close=el('button','Close');close.type='button';close.onclick=()=>shut(d);acts.append(close);
  d.append(head,body,acts);d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});document.body.append(d);
  return d;
}
function wlOutcome(o){
  const n=el('span');n.append(pill(o.label||o.state,WL_PILL[o.state]));
  if(o.deployment&&o.deployment!=='none')n.append(' ',pill('Deploy: '+o.deployment.replace('_',' '),WL_PILL[o.deployment==='failed'?'failed_deploy':o.deployment]));
  if(o.reviewed)n.append(' ',pill('Reviewed','success'));
  return n;
}
async function workLogTask(id){
  const w=await api('work_log_task',{id}).then(x=>typeof termPlain==='function'?termPlain(x):x),d=wlDialog(),body=$('worklog-body');
  $('worklog-title').textContent='Work Log: '+w.title;
  const head=el('p',undefined,'muted');head.append(wlOutcome(w.outcome));
  if(w.revisions.length)head.append(' · revisions '+w.revisions.join(', '));
  if(w.outcome.closed_by)head.append(' · closed by '+w.outcome.closed_by);
  body.replaceChildren(head);
  if(typeof takeOutPart==='function')body.append(...takeOutPart({id:w.id,kind:w.kind,status:w.status,take_out:w.take_out},()=>workLogTask(id)));   // hub 1.271.0
  if(w.outcome.unresolved?.length){
    const u=el('ul',undefined,'board-claims');for(const f of w.outcome.unresolved){const li=el('li',undefined,'board-claim board-claim-mismatch');li.append(el('strong','Unresolved: '),'Claimed '+f.claim+'. ',el('span',f.evidence,'muted'));u.append(li)}
    body.append(el('h3','Still unresolved'),u);
  }
  if(w.attempts.length){
    body.append(el('h3','Attempts'));
    for(const a of w.attempts){
      const det=el('details',undefined,'wl-attempt'),sum=el('summary');
      sum.append(el('strong',(a.stage||'work')+': '),[a.agent,a.model,a.thinking&&!['set','unknown'].includes(a.thinking)&&'thinking '+a.thinking,a.host&&'on '+a.host].filter(Boolean).join(' · '),
        el('span',' · '+a.status+(a.seconds!=null?' after '+Math.round(a.seconds/6)/10+' min':''),'muted'));
      det.append(sum);
      for(const r of a.revisions)det.append(el('p',r.kept?`Revision ${r.revision}: ${r.summary||'saved'} (${r.counts[0]} added, ${r.counts[1]} removed, ${r.counts[2]} changed${[...r.added,...r.removed,...r.changed].length?': '+[...r.added.map(x=>'+'+x),...r.removed.map(x=>'-'+x),...r.changed].slice(0,12).join(', '):''})`:`Revision ${r.revision} is no longer kept`,'small-note'));
      if(a.reply)det.append(el('h4','Its answer'),bPre(a.reply));
      if(a.output_tail)det.append(el('h4','The end of its output'),bPre(a.output_tail));
      if(a.shots)det.append(el('p',a.shots+' screenshot'+(a.shots===1?'':'s')+' (in the task pop-up)','muted small-note'));
      body.append(det);
    }
  }
  if(typeof boardAssumedPart==='function')body.append(...boardAssumedPart({id:w.id||id,project:w.project||'',assumed:w.assumed},()=>workLogTask(id)));   // hub 1.264.0
  if(w.deploys.length){
    const u=el('ul');for(const x of w.deploys){const li=el('li');li.append(pill(x.state,WL_PILL[x.state==='failed'?'failed_deploy':x.state]),` revision ${x.revision} on ${x.home}`+(x.recovery?`; recovery ${x.recovery.state}: ${x.recovery.next}`:''));u.append(li)}
    body.append(el('h3','Deployment'),u);
  }
  const kinds=el('div',undefined,'wl-kinds'),list=el('ol',undefined,'wl-events');
  const shown=new Set(w.kinds);
  const draw=()=>list.replaceChildren(...w.events.filter(e=>shown.has(e.kind)).map(e=>{
    const li=el('li',undefined,'wl-event wl-'+e.kind);li.append(timeEl(e.at),' ',el('strong',(WL_KIND_WORDS[e.kind]||e.kind)+': '),wlSaid(e));return li}));
  for(const k of w.kinds){const [l,i]=bCheck(WL_KIND_WORDS[k]||k,true);i.onchange=()=>{i.checked?shown.add(k):shown.delete(k);draw()};kinds.append(l)}
  draw();
  body.append(el('h3','Timeline'),kinds,list);
  if(w.tasks?.length){
    const u=el('ul',undefined,'board-item-tasks');
    for(const k of w.tasks){const li=el('li'),go=el('button',k.title,'link-button');go.type='button';go.onclick=run(()=>workLogTask(k.id));li.append(pill(k.outcome,WL_PILL[k.outcome]),' ',go);u.append(li)}
    body.append(el('h3','Its tasks'),u);
  }
  if(w.kind==='task')body.append(...await wlReplayPart(w));   // hub 1.156.0
  const back=el('button','Back to the search','link-button');back.type='button';back.onclick=run(()=>workLogOpen());const foot=el('p');foot.append(back);body.append(foot);   // 1.312.6: append() answers nothing
  openDialog(d);
}
async function wlReplayPart(w){   // hub 1.156.0: replay, retry, compare and regression tests, each in an isolated preview that expires
  const box=el('div'),out=el('div'),list=el('div',undefined,'rows');
  const ago=x=>x.seconds!=null?(x.seconds<120?Math.round(x.seconds)+' s':Math.round(x.seconds/6)/10+' min'):'';
  async function drawList(){
    const r=await api('board_replays',{task:w.id}).catch(()=>({replays:[]}));
    list.replaceChildren(...r.replays.map(x=>{const row=el('div',undefined,'row');
      row.append(pill(x.state==='running'?(x.outcome?(WL_OUTCOMES.find(o=>o[0]===x.outcome)?.[1]||x.outcome):x.status||'running'):x.state,WL_PILL[x.outcome]||'neutral'),' ',
        el('strong',(x.kind==='retry'?'Retry':x.kind==='compare'?'Compare':'Replay')+' from revision '+x.revision),' ',
        el('small',[x.agent,x.status,ago(x),x.revisions?.length?'saved '+x.revisions.join(', '):'',x.claims?'claims '+x.claims:''].filter(Boolean).join(' · '),'muted'),' ',
        el('small',x.state==='running'?'deleted '+new Date(x.expires*1000).toLocaleString():'','muted'));return row}));
  }
  const go=async(args,what)=>{const got=await api('board_replay_start',Object.assign({id:w.id},args));notice(what+': '+got.replays.length+' preview'+(got.replays.length===1?'':'s'));await drawList()};
  const acts=el('div',undefined,'actions');
  acts.append(bButton('Replay from its first revision','sm ghost',()=>go({mode:'replay'},'Replay started')));
  if(w.revisions.length)acts.append(bButton('Retry from revision '+w.revisions[w.revisions.length-1],'sm ghost',()=>go({mode:'retry'},'Retry started')));
  const roster=(await api('board_agents').catch(()=>({agents:[]}))).agents?.filter(a=>a.enabled&&a.id)||[];
  const ticks=roster.slice(0,12).map(a=>{const [l,i]=bCheck([a.label||a.agent,a.model].filter(Boolean).join(' · '),false);i.dataset.id=a.id;return [l,i]});
  const cmp=el('div',undefined,'wl-kinds');for(const [l] of ticks)cmp.append(l);
  acts.append(bButton('Compare the ticked agents','sm ghost',async()=>{const ids=ticks.filter(([,i])=>i.checked).map(([,i])=>i.dataset.id);
    if(ids.length<2||ids.length>3)throw new Error('Tick 2 or 3 agents to compare');await go({mode:'replay',entries:ids},'Comparison started')}));
  acts.append(bButton('Add to an evaluation set','sm ghost',async()=>{   // hub 1.164.0: a case for model and workflow evaluations
    const name=((await askText({title:'Add to an evaluation set',label:'Evaluation set name',hint:'Lower case letters, digits and dashes. A new version is saved with this task added.',required:true,yes:'Add to the set'}))||'').trim();if(!name)return;
    const r=await api('board_eval_set_save',{name,tasks:[w.id],append:true});notice(`Saved ${r.name} version ${r.version} with ${r.cases.length} case${r.cases.length===1?'':'s'}.`)}));
  if(['failed','closed_by_hand'].includes(w.outcome.state)||w.outcome.unresolved?.length)
    acts.append(bButton('Ask for a regression test','sm ghost',async()=>{const r=await api('board_replay_regression',{id:w.id});out.replaceChildren(el('p','Added a board task: '+r.title,'small-note'))}));
  box.append(el('h3','Replay'),el('p','Each run is a project of its own made from the revision it starts at, with no home computer, deploy step or secrets. It is deleted when it expires (a day).','muted small-note'),acts,cmp,out,list);
  await drawList();
  return [box];
}
let wlLast={days:'30'};
// 1.200.0 (UX-STATE): one part of the Work Log that could not be read says so in its place, with a Retry that reads only that part again;
// the other parts and what was typed stay as they are.
function wlRetry(name,again,err){
  const n=el('div',undefined,'home-retry wl-retry');n.setAttribute('role','status');
  const b=el('button','Retry','sm ghost');b.type='button';b.setAttribute('aria-label','Retry '+name.toLowerCase());
  b.onclick=run(async()=>{b.disabled=true;await again()});
  n.append(el('span',name+' could not load'+(err&&err.message?': '+err.message:'')+'. The rest of the Work Log is unaffected.'),b);
  return n;
}
function wlTool(group,label,requiresProject,keywords,open){
  return {group,label,requiresProject,open,keywords};
}
function wlToolbox(project,tools){
  const box=el('details',undefined,'wl-tools'),summary=el('summary','Tools ('+tools.length+')');
  const query=bInput('','Find a tool, e.g. tests, costs or rollback',100,'search');
  query.setAttribute('aria-label','Find a Work Log tool');
  const groups=el('div',undefined,'wl-groups'),hint=el('small','','muted'),panel=el('div');
  hint.setAttribute('role','status');
  const entries=[],sections=new Map();
  let active=null;
  function clearPanel(){
    if(active)active.removeAttribute('aria-current');
    active=null;panel.replaceChildren();
  }
  for(const tool of tools){
    if(!sections.has(tool.group)){
      const group=el('details',undefined,'wl-group'),head=el('summary'),items=el('div',undefined,'wl-choices');
      group.append(head,items);groups.append(group);sections.set(tool.group,{group,head,items,expanded:false});
    }
    const section=sections.get(tool.group);
    const button=bButton(tool.label,'sm ghost',async()=>{
      if(tool.requiresProject&&!project.value){project.focus();return}
      clearPanel();active=button;button.setAttribute('aria-current','true');
      // Give each invocation its own output. A slow response cannot replace another tool's view.
      const output=el('div'),heading=el('h4',tool.label);
      heading.tabIndex=-1;
      const back=bButton('Back to tools','sm ghost',()=>{clearPanel();query.focus()});
      const loading=el('p','Loading...','muted small-note');loading.setAttribute('role','status');
      panel.replaceChildren(heading,back,loading,output);heading.focus();
      try{await tool.open(output)}
      catch(err){loading.textContent='Could not open '+tool.label+'. '+(err.message||'Try again.');return}
      loading.remove();
      if(active===button&&heading.scrollIntoView)heading.scrollIntoView({block:'start'});   // 1.307.0: what it says, and not the end of the list of tools
    });
    section.items.append(button);
    entries.push({tool,button,terms:[tool.group,tool.label,tool.keywords].join(' ').toLowerCase()});
  }
  let filtering=false;
  function refresh(){
    const words=query.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
    let matches=0,locked=0;
    for(const {tool,button,terms} of entries){
      button.hidden=!words.every(word=>terms.includes(word));
      const blocked=tool.requiresProject&&!project.value;
      button.setAttribute('aria-label',blocked?tool.label+' (select project first)':tool.label);
      button.classList.toggle('wl-locked',blocked);
      button.title=blocked?'Select a project above first':'';
      button.textContent=tool.label+(blocked?' (select project)':'');
      if(!button.hidden){matches++;if(blocked)locked++}
    }
    for(const [name,{group,head,items}] of sections){
      const count=items.querySelectorAll('button:not([hidden])').length;
      head.textContent=name+' ('+count+')';group.hidden=!count;
      const state=sections.get(name);
      if(words.length){if(!filtering)state.expanded=group.open;group.open=!!count}
      else if(filtering)group.open=state.expanded;
    }
    filtering=!!words.length;
    hint.textContent=!matches?'No tools match. Try another word.':
      (filtering?matches+' of '+tools.length+' tools. ':'')+(locked?'Select a project above to unlock '+locked+' tools.':'');
  }
  query.oninput=refresh;
  query.onkeydown=e=>{if(e.key==='Escape'&&query.value){e.preventDefault();e.stopPropagation();query.value='';refresh()}};
  box.append(summary,query,hint,groups,panel);
  box.resetProject=()=>{clearPanel();refresh()};
  refresh();return box;
}
async function workLogOpen(){
  const d=wlDialog(),body=$('worklog-body');$('worklog-title').textContent='Work Log';
  const f={days:bSelect([['1','Last day'],['7','Last 7 days'],['30','Last 30 days'],['90','Last 90 days']],wlLast.days),project_id:bSelect([['','Every project'],...bProjects()],wlLast.project_id||''),
    outcome:bSelect(WL_OUTCOMES,wlLast.outcome||''),file:bInput(wlLast.file,'a path or part of one'),agent:bInput(wlLast.agent,'agent or computer'),
    model:bInput(wlLast.model,'model'),provider:bInput(wlLast.provider,'provider'),failure:bInput(wlLast.failure,'words of a failure'),text:bInput(wlLast.text,'words of the task')};
  const grid=el('div',undefined,'field-pair board-settings-grid wl-search');
  const more=el('details',undefined,'wl-more'),advanced=grid.cloneNode(false);
  const extra=['file','agent','model','provider','failure'];
  more.append(el('summary','More filters'),advanced);
  function showFilters(){more.open=extra.some(k=>f[k].value)}
  showFilters();
  for(const [k,label] of [['days','When'],['project_id','Project'],['outcome','Outcome'],['file','File'],['agent','Agent'],['model','Model'],['provider','Provider'],['failure','Failure'],['text','Words']])(extra.includes(k)?advanced:grid).append(bField(label,f[k]));
  const filters=()=>{const out={};for(const k of ['project_id','outcome','file','agent','model','provider','failure','text'])if(f[k].value.trim())out[k]=f[k].value.trim();
    out.since=Date.now()/1000-(+f.days.value)*86400;return out};
  const results=el('div',undefined,'rows'),status=el('p','','muted small-note');status.setAttribute('role','status');
  let searchVersion=0;
  async function search(){
    const version=++searchVersion;
    wlLast=Object.fromEntries(Object.entries(f).map(([k,i])=>[k,i.value]));
    status.textContent='Searching...';results.replaceChildren();
    let got;
    try{got=await api('work_log_search',{filters:filters(),limit:100})}
    catch(err){if(version===searchVersion)status.textContent='Search failed. Try Search again. '+(err.message||'');return}
    if(version===searchVersion&&got.items.some(x=>x.project&&!projects.some(p=>p.id===x.project)))try{projects=await api('list_projects')}catch(e){}   // 1.307.0: one made since the page opened has a name too
    if(version!==searchVersion)return;
    status.textContent=got.total?`${got.total} found`+(got.total>got.items.length?`, ${got.items.length} shown`:''):'Nothing matches.';
    results.replaceChildren(...got.items.map(x=>{const r=el('div',undefined,'row wl-found'),go=el('button',x.title,'link-button');go.type='button';go.onclick=run(()=>workLogTask(x.id));
      const meta=el('small',[x.project&&(projects.find(p=>p.id===x.project)?.name||x.project),x.models.join(', '),x.agents.join(', '),x.failure].filter(Boolean).join(' · '),'muted');
      r.append(pill(WL_OUTCOMES.find(o=>o[0]===x.outcome)?.[1]||x.outcome,WL_PILL[x.outcome]),' ',go,' ',timeEl(x.finished||x.created),el('br'),meta);return r}));
  }
  const saved=el('div',undefined,'wl-saved');
  async function drawSaved(){
    let list;try{list=await api('work_log_filters',{})}catch(e){saved.replaceChildren(wlRetry('Saved filters',drawSaved,e));return}   // 1.200.0 (UX-STATE): its own failure and Retry
    saved.replaceChildren(...(list.length?[el('small','Saved: ','muted')]:[]),...list.map(s=>{const b=el('button',s.name,'sm ghost');b.type='button';
      b.onclick=run(async()=>{for(const k of ['project_id','outcome','file','agent','model','provider','failure','text'])f[k].value=s.filters[k]||'';showFilters();ops.resetProject();await search()});
      const x=el('button','Remove','link-button');x.type='button';x.onclick=run(async()=>{await api('work_log_filter_remove',{id:s.id});await drawSaved()});
      const span=el('span');span.append(b,' ',x,' ');return span}));
  }
  const name=bInput('','name for these filters',80);
  const acts=el('div',undefined,'actions');
  const searchBtn=bButton('Search','sm primary',search);
  const saveBox=el('details',undefined,'wl-more');
  name.setAttribute('aria-label','Name for saved filters');
  saveBox.append(el('summary','Save filters or export'),acts);
  acts.append(name,bButton('Save filters','sm ghost',async()=>{await api('work_log_filter_save',{name:name.value,filters:filters()});name.value='';await drawSaved();notice('Saved')}));
  for(const fmt of ['md','csv','json'])acts.append(bButton('Export '+fmt.toUpperCase(),'sm ghost',async()=>{
    const out=await api('work_log_export',{format:fmt,filters:filters()});
    const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([out.text],{type:fmt==='json'?'application/json':fmt==='csv'?'text/csv':'text/markdown'}));
    a.download='work-log.'+fmt;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),5000)}));
  const today=el('div'),perf=el('div'),by=bSelect([['model','By model'],['provider','By provider'],['agent','By agent'],['computer','By computer'],['type','By task type'],...(typeof thinkWord==='function'?[['thinking','By thinking']]:[])],'model'),shown=el('div');
  by.setAttribute('aria-label','Group by');
  async function drawToday(){
    let t;try{t=await api('work_log_daily',{hours:24})}catch(e){today.replaceChildren(wlRetry("Today's summary",drawToday,e));return}
    const u=el('ul');for(const a of t.actions)u.append(el('li',a));
    today.replaceChildren(el('h3','Today'),t.actions.length?u:el('p','Nothing needs attention from the last day.','muted small-note'));
    if((t.repeated_failures||[]).length&&typeof againShow==='function'){const a=el('a','See every failure that keeps coming back');a.href='#status/again';today.append(a)}   // 1.249.0
  }
  async function drawPerf(){
    const want=by.value,there=by.parentNode===perf;   // the choice stays where it is, so it keeps the focus
    let p;try{p=await api('work_log_performance',{days:Math.max(1,+f.days.value),by:want})}catch(e){if(want===by.value)(there?shown:perf).replaceChildren(wlRetry('How work went',drawPerf,e));return}
    if(want!==by.value)return;   // chosen again meanwhile: that answer counts
    const tbl=el('table',undefined,'wl-perf'),hr=el('tr');
    const hard=p.by==='thinking';   // hub 1.268.0 (static/js/thinking.js)
    for(const h of [hard?'Thinking':'Group','Tasks',...(hard?['Runs']:[]),'First pass','Fixes','Needed you','Retries','Fallbacks','Wait','Run','Cost'])hr.append(el('th',h));tbl.append(hr);
    const m=s=>s==null?'—':s<120?Math.round(s)+' s':Math.round(s/6)/10+' min';
    for(const g of p.groups){const tr=el('tr');for(const v of [(hard?thinkWord(g.key):g.key)+(g.low_sample?' (few samples)':''),g.tasks,...(hard?[g.attempts]:[]),g.first_pass_rate==null?'—':Math.round(g.first_pass_rate*100)+'%',g.corrections,g.interventions,g.retries,g.fallbacks,m(g.wait_median_s),m(g.run_median_s),hard?thinkCost(g.cost,g.cost_tasks,g.tasks):g.cost==null?'—':fmtMoney(g.cost,{min:0,max:4})+' reported'])tr.append(el('td',String(v)));tbl.append(tr)}
    shown.replaceChildren(p.groups.length?tbl:el('p','No board work in this time.','muted small-note'),el('p',p.note,'muted small-note'));
    if(by.parentNode!==perf)perf.replaceChildren(el('h3','How work went'),by,shown);
  }
  by.onchange=run(drawPerf);
  const list=(title,items,none='Nothing.')=>{const u=el('ul');for(const x of items)u.append(el('li',x));return [el('h4',title),...(items.length?[u]:none?[el('p',none,'muted small-note')]:[])]};
  const needProject=()=>{if(!f.project_id.value)throw new Error('Pick a project first');return f.project_id.value};
  const ops=wlToolbox(f.project_id,[
    wlTool('Projects','Project health',true,'',async opsOut=>{const h=await api('project_health',{project_id:needProject()});
      opsOut.replaceChildren(...list(h.ok?'Healthy: nothing needs attention':'Needs attention',h.attention,''),
        ...list('Homes',h.homes.map(x=>`${x.home}: ${x.state}, running revision ${x.live_revision??'none'} of ${h.revision}`+(x.recovery?`; recovery ${x.recovery.state}`:''))),
        ...(h.backups?list('Backups',[h.backups.on?`${h.backups.kept} kept`+(h.backups.stale?', none recent':''):'Backups are off']):[]))}),
    wlTool('Agents and costs','Before dispatch',false,'preflight',async opsOut=>{const p=await api('board_preflight',{project_id:f.project_id.value,size:'small'});
      opsOut.replaceChildren(...list(p.ok?'Ready: nothing is missing':p.held?'Nothing starts there now':'Missing',p.missing,''),
        ...list('Workers',p.hosts.map(x=>`${x.label}: ${x.eligible?'can take it':'cannot ('+x.why.join('; ')+')'}`+(x.cpus?`, ${x.cpus} CPUs`:'')+(x.memory_mb?`, ${Math.round(x.memory_mb/1024)} GB`:''))),
        ...list('Agents that cannot take work now',p.agents_blocked.map(a=>`${a.agent}: ${a.why}`)))}),
    wlTool('Projects','Tidy preview',true,'context cleanup',async opsOut=>{const t=await api('project_context_tidy',{project_id:needProject(),batch:25});
      opsOut.replaceChildren(el('p',`${t.state_file}: ${t.state_bytes.toLocaleString()} of ${t.state_limit.toLocaleString()} bytes; ${t.notes_total} pending notes. ${t.merge_words}`,'small-note'),
        ...list('What to do',t.advice),...list('Biggest sections',t.sections.map(x=>`${x.heading}: ${x.bytes.toLocaleString()} bytes`)),
        ...list('Notes with open actions (kept)',t.open_actions.map(a=>a.path+': '+a.lines[0])),...list('Empty notes',t.empty),
        el('p',t.batches.length?`${t.batches.reduce((n,b)=>n+b.length,0)} notes ready to merge in ${t.batches.length} batch${t.batches.length===1?'':'es'}. Nothing changes until someone merges them.`:'No notes ready to merge.','muted small-note'))}),
    wlTool('Agents and costs','Capacity',false,'',async opsOut=>{const v=await api('board_capacity_view');   // hub 1.156.0
      const gb=m=>m==null?'?':Math.round(m/102.4)/10+' GB';
      opsOut.replaceChildren(...list('Computers',v.hosts.map(h=>`${h.computer}: ${h.free.cpus??'?'} of ${h.cpus??'?'} CPUs and ${gb(h.free.memory_mb)} of ${gb(h.memory_mb)} free`+
        (h.gpus!=null?`, ${h.gpus} GPU${h.gpus===1?'':'s'}`:'')+(h.load!=null?`, load ${Math.round(h.load)}%`:'')+(h.held.tasks?`, ${h.held.tasks} board task${h.held.tasks===1?'':'s'} running`:''))),
        ...list('Waiting for room',v.waiting.map(x=>`${x.title}: ${x.why}`)),el('p',`A small task needs ${v.rules.small.cpus} CPU and ${gb(v.rules.small.memory_mb)}, a big one ${v.rules.big.cpus} CPU and ${gb(v.rules.big.memory_mb)}; a line such as "${v.rules.needs_line}" asks for more. A computer at ${v.rules.busy_load}% load takes only small tasks.`,'muted small-note'))}),
    wlTool('Releases and recovery','Recovery drill',false,'',async opsOut=>{   // hub 1.162.0: a disposable project through claim loss, shutdown, fallback, approval and deploy
      const res=el('div');   // 1.307.0: the name opens it, and Run starts it
      opsOut.replaceChildren(el('p','Takes a made up project through a lost claim, a shutdown, a fallback, an approval and a deploy, in a data folder of its own. It changes nothing on this hub and takes up to two minutes.','muted small-note'),bButton('Run the drill','sm primary',async()=>{
      res.replaceChildren(el('p','Running…','muted small-note'));let r;
      try{r=await api('recovery_drill_run',{timeout:120})}catch(e){res.replaceChildren();throw e}
      res.replaceChildren(el('p',r.ok?`Passed: ${r.steps.length} steps in ${r.wall_seconds??r.seconds} s, one result accepted and one deploy.`:'The drill stopped: '+((r.steps.find(s=>!s.ok)||{}).step||'error'),'small-note'),
        ...list('Steps',r.steps.map(s=>(s.ok?'OK ':'FAILED ')+s.step+(s.detail?': '+s.detail:''))))}),res)}),
    wlTool('Agents and costs','Evaluations',false,'',opsOut=>wlEvals(opsOut)),   // hub 1.164.0: model and workflow evaluations
    wlTool('Releases and recovery','Release safeguards',true,'rollback deploy',opsOut=>wlRelease(opsOut,needProject())),   // hub 1.165.0: stage, watch, roll back or pause
    wlTool('Setup and sharing','Installation check',false,'',opsOut=>wlInstall(opsOut)),   // hub 1.166.0: what a setup needs on a computer, and a rehearsal there
    wlTool('Tests and changes','Scheduled tests',true,'CI automation',opsOut=>wlTests(opsOut,needProject())),   // hub 1.167.0: a project's test on a schedule, on a pinned revision
    wlTool('Projects','Project graph',true,'',opsOut=>wlGraph(opsOut,needProject())),   // hub 1.170.0: packages, tests, services, checks and releases, each edge with its evidence
    wlTool('Releases and recovery','Live demonstration',false,'',opsOut=>wlLive(opsOut)),   // hub 1.172.0: the roadmap's first demonstration, on one always-on Docker computer
    wlTool('Agents and costs','Cost ledger',false,'budget costs spending',opsOut=>wlLedger(opsOut)),   // hub 1.173.0: estimates, holds and reported cost per attempt, kept apart
    wlTool('Setup and sharing','Automation control',true,'',opsOut=>wlControl(opsOut,needProject())),   // hub 1.175.0: what may happen by itself in a project, when, within which spending
    wlTool('Tests and changes','Find the breaking revision',true,'bisect regression',opsOut=>wlBisect(opsOut,needProject())),   // hub 1.176.0: a scheduled test run on saved revisions in between
    wlTool('Agents and costs','Queue',false,'fair scheduling',opsOut=>wlQueue(opsOut)),   // hub 1.178.0: the fair queue: who goes next and why the rest wait
    wlTool('Projects','Rules for agents',true,'decisions project memory instructions',opsOut=>agentRulesInto(opsOut,needProject())),   // 1.263.0 (static/js/agent-rules.js); Decisions since 1.179.0
    wlTool('Setup and sharing','Setup package',false,'',opsOut=>wlPackage(opsOut,f.project_id.value)),   // hub 1.180.0: carry one configured project to another hub
    wlTool('Agents and costs','Routing shadow',false,'simulate routing',opsOut=>wlShadow(opsOut,f.project_id.value)),   // hub 1.181.0: try proposed routing rules on recorded hand-outs before adopting them
    wlTool('Setup and sharing','Support bundle',false,'',opsOut=>wlSupport(opsOut,f.project_id.value)),   // hub 1.182.0: a redacted incident bundle for a bug report, never sent by the hub
    wlTool('Tests and changes','Merge queue',true,'',opsOut=>wlMergeQueue(opsOut,needProject())),   // hub 1.183.0: queued changes tested together in their intended order
    wlTool('Tests and changes','Reproduce',false,'replay workspace',opsOut=>wlRepro(opsOut,f.project_id.value)),   // hub 1.184.0: reopen a failed attempt's exact inputs on another computer
    wlTool('Tests and changes','Take over',false,'takeover handoff',opsOut=>wlTakeover(opsOut)),   // hub 1.185.0: take a board task over, correct it and hand it back
    wlTool('Tests and changes','Fixtures',true,'test data',opsOut=>wlFixtures(opsOut,needProject())),   // hub 1.186.0: private test data and services per piece of work
    wlTool('Releases and recovery','Release set',false,'',opsOut=>wlReleaseSet(opsOut)),   // hub 1.187.0: one release plan across projects, rehearsed in order
    wlTool('Releases and recovery','Incidents',false,'',opsOut=>wlIncidents(opsOut)),   // hub 1.188.0: failures and alerts across services in one place
    wlTool('Releases and recovery','Drift',false,'environment configuration',opsOut=>wlDrift(opsOut)),   // hub 1.189.0: desired and actual environments
    wlTool('Releases and recovery','Recovery targets',false,'',opsOut=>wlContinuity(opsOut)),   // hub 1.190.0: recovery objectives by project
    wlTool('Agents and costs','Model pool',false,'',opsOut=>wlModelPool(opsOut)),   // hub 1.191.0: shared local inference
    wlTool('Setup and sharing','Jobs between hubs',false,'peer jobs',opsOut=>wlPeerJobs(opsOut)),   // hub 1.192.0: delegation between independent hubs
    wlTool('Setup and sharing','Plugin lab',false,'',opsOut=>wlExtLab(opsOut)),   // hub 1.193.0: plugin development and compatibility
    wlTool('Setup and sharing','Offline',false,'',opsOut=>wlOffline(opsOut)),   // hub 1.194.0: disconnected review and planning
    ...wlPortfolio(list,needProject),   // hub 1.157.0
    wlTool('Projects','Lessons said twice',false,'duplicate lessons',async opsOut=>{const g=await api('board_lesson_groups',{state:'all',project_id:f.project_id.value});
      opsOut.replaceChildren(...list(`${g.duplicate_groups} lesson${g.duplicate_groups===1?'':'s'} said more than once`,g.groups.filter(x=>x.duplicates).map(x=>`${x.name} (asked ${x.seen} times, in ${x.occurrences.map(o=>o.project_name||'the hub').join(', ')})`)))})]);

  const askBox=el('div');await wlAsk(askBox);   // hub 1.157.0: the hub assistant
  f.project_id.onchange=run(async()=>{ops.resetProject();await search()});
  f.text.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();run(search)()}};
  perf.classList.add('wl-reports');
  const bar=el('div',undefined,'wl-bar');
  bar.append(searchBtn,more,saveBox);
  body.replaceChildren(grid,bar,saved,ops,askBox,status,results,today,perf);
  openDialog(d);
  await Promise.all([search(),drawSaved(),drawToday(),drawPerf().catch(()=>{})]);
}

/* ---- model and workflow evaluations (hub 1.164.0, hubstore/evals.py, docs/evaluations.md): a versioned set of redacted replays, run once per
   variant (agent and model, extra instructions, skills) within an explicit budget, checked by the hub against each case's criteria ---- */
async function wlEvals(out){
  const v=await api('board_eval_sets'),roster=(await api('board_agents').catch(()=>({agents:[]}))).agents?.filter(a=>a.enabled&&a.id)||[];
  const nodes=[el('p','A set holds board tasks as cases: each is replayed from its original revision, with secrets taken out, and checked by the hub against its acceptance criteria. Add a task to a set from its Work Log page (Replay).','muted small-note')];
  if(!v.sets.length){nodes.push(el('p','No evaluation sets yet.','muted small-note'));out.replaceChildren(...nodes);return}
  const setSel=bSelect(v.sets.map(x=>[x.name,`${x.name} (version ${x.versions.at(-1).version}, ${x.versions.at(-1).cases} case${x.versions.at(-1).cases===1?'':'s'})`]),v.sets[0].name);
  const rows=[0,1,2,3].map(i=>{const a=bSelect([['','(none)'],...roster.map(r=>[r.id,[r.label||r.agent,r.model].filter(Boolean).join(' · ')])],roster[i]?.id&&i<2?roster[i].id:'');
    const p=el('input');p.placeholder='Extra instructions (optional)';const k=el('input');k.placeholder='Skills, comma separated (optional)';
    const h=typeof thinkSelect==='function'?thinkSelect([['','By your rules'],['set',THINK_SET]],'','Thinking for '+(i?'variant '+(i+1):'the baseline')):null;   // hub 1.268.0: one model at two steps
    const r=el('div',undefined,'actions');r.append(bField(i?'Variant '+(i+1):'Baseline',a),...(h?[bField('Thinking',h)]:[]),p,k);return {r,a,p,k,h}});
  const runs=bNum(10,1,40),cost=bNum(5,0,1000),hours=bNum(24,1,168);cost.step='0.5';
  const go=bButton('Run the evaluation','sm',async()=>{
    const variants=rows.filter(x=>x.a.value).map(x=>({entry:x.a.value,...(x.h?.value?{thinking:x.h.value}:{}),prompt:x.p.value.trim(),skills:x.k.value.split(',').map(s=>s.trim()).filter(Boolean)}));
    const r=await api('board_eval_run',{name:setSel.value,variants,budget:{runs:+runs.value,cost_usd:+cost.value,hours:+hours.value}});
    notice('The evaluation started: '+r.variants.length+' variants.');await wlEvalShow(out,r.id)});
  const budget=el('div',undefined,'actions');budget.append(bField('Most runs',runs),bField('Most known spend (USD)',cost),bField('Previews kept (hours)',hours),go);
  nodes.push(el('h4','Run a set'),bField('Set',setSel),...rows.map(x=>x.r),budget);
  if(v.runs.length){nodes.push(el('h4','Runs'));const u=el('ul');
    for(const r of v.runs){const li=el('li'),b=el('button',`${r.set} v${r.version}: ${r.variants.join(' vs ')}`,'link-button');b.type='button';b.onclick=run(()=>wlEvalShow(out,r.id));
      li.append(pill(r.state,r.state==='done'?'success':'neutral'),' ',b,r.adopted?` (adopted ${r.adopted.label} for ${r.adopted.role})`:'');u.append(li)}nodes.push(u)}
  out.replaceChildren(...nodes);
}
async function wlEvalShow(out,id){
  const r=await api('board_eval_compare',{id}),pct=x=>Math.round((x||0)*100)+'%',money=x=>x==null?'unknown':fmtMoney(x,{min:4,max:4});
  const tbl=el('table',undefined,'data');const head=el('tr');for(const h of ['Variant','Passed','Criteria met','Median run','Retries','Known cost','Cost known for'])head.append(el('th',h));tbl.append(head);
  for(const x of r.variants){const tr=el('tr');for(const v of [x.label+(x.id===r.variants[0].id?' (baseline)':'')+(x.id===r.recommended?' (recommended)':''),`${x.passed} of ${x.cases}`,pct(x.quality),
    x.median_seconds==null?'':x.median_seconds+' s',String(x.retries),money(x.cost),x.cost_coverage+' runs'])tr.append(el('td',v));tbl.append(tr)}
  const nodes=[el('h4',`${r.set} version ${r.version}: ${r.state==='done'?'ended':'running'}`),tbl];
  for(const v of r.verdicts)nodes.push(el('p',`${v.label}: ${v.text}.`,v.loses_on_quality?'small-note warn':'small-note'));
  for(const n of r.notes)nodes.push(el('p',n,'muted small-note'));
  if(r.state==='running')nodes.push(bButton('Stop it','sm ghost',async()=>{await api('board_eval_stop',{id});await wlEvalShow(out,id)}));
  if(r.state==='done'&&!r.adopted){
    const pick=bSelect(r.variants.map(x=>[x.id,x.label]),r.recommended||r.variants[0].id),role=bSelect([['simple','Simple work'],['complex','Complex work'],['review','Review'],['documentation','Documentation']],'simple');
    const scope=bSelect([['','The whole hub'],...bProjects()],'');
    const adopt=bButton('Adopt its route','sm',async()=>{const args={id,variant:pick.value,role:role.value,project_id:scope.value};
      const plan=await api('board_eval_adopt',args);
      if(!await askYesNo({title:'Adopt this route?',text:`${plan.label} becomes the first preferred route for ${role.selectedOptions[0].text}${scope.value?' in that project':' on the hub'}.`+(plan.not_adopted.length?'\n\nNot adopted (add these to the project instructions yourself): '+plan.not_adopted.join('; '):''),yes:'Adopt route'}))return;
      await api('board_eval_adopt',Object.assign(args,{approve:true}));notice('Route adopted in Setup and routing.');await wlEvalShow(out,id)});
    const a=el('div',undefined,'actions');a.append(bField('Variant',pick),bField('For',role),bField('Where',scope),adopt);nodes.push(a);
  }
  const back=el('button','All evaluations','link-button');back.type='button';back.onclick=run(()=>wlEvals(out));nodes.push(back);
  out.replaceChildren(...nodes);
}

/* ---- release safeguards (hub 1.165.0, hubstore/release_guard.py, docs/release-safeguards.md): a stage before the homes, a watch after a
   deploy went live, rules per service, a rollback only to a known compatible version, otherwise a pause for the owner ---- */
const RG_WORDS={queued:'Waiting for its stage',staging:'On the stage',staged:'Passed its stage',stage_failed:'Failed its stage',replaced:'Replaced',
  sent_anyway:'Sent without a stage',live:'Live',observing:'Being watched',kept:'Kept',kept_unhealthy:'Kept, unhealthy (ignored)',unobserved:'Not watched',
  rolling_back:'Going back',rolled_back:'Rolled back',paused:'Paused',resumed:'Resumed'};
async function wlRelease(out,projectId){
  const v=await api('release_status',{project_id:projectId}),r=v.rules||{};
  const computers=(await api('deploy_targets_list',{project_id:projectId}).catch(()=>({computers:[]}))).computers||[];
  const stage=bSelect([['','No stage'],...computers.filter(x=>x.allowed&&!x.stale).map(x=>[x.key,x.name||x.key_label||x.key])],r.stage_device||'');
  const watch=bNum(r.observe_minutes||0,0,120),rule=bSelect([['rollback','Roll back'],['pause','Pause for me'],['ignore','Ignore']],r.default_rule||'rollback');
  const per=el('input');per.placeholder='Per service: db=pause, worker=ignore';per.value=Object.entries(r.services||{}).map(([k,x])=>k+'='+x).join(', ');
  const save=bButton('Save','sm',async()=>{const services={};for(const part of per.value.split(',').map(s=>s.trim()).filter(Boolean)){const [k,x]=part.split('=').map(s=>s.trim());services[k]=x}
    await api('release_rules_set',{project_id:projectId,stage_device:stage.value,observe_minutes:+watch.value,default_rule:rule.value,services});notice('Release safeguards saved.');await wlRelease(out,projectId)});
  const form=el('div',undefined,'actions');form.append(bField('Stage computer',stage),bField('Watch after going live (minutes)',watch),bField('An unhealthy service',rule),per,save);
  const nodes=[el('p',`Each new revision can run first on a stage computer (a disposable one is best), only on its own address. After a home goes live it can be watched; a service that turns unhealthy is rolled back only to a revision that passed its watch with the same compose file and data schema (${v.release_file}), otherwise releases pause for you.`,'muted small-note'),form];
  if(v.paused){nodes.push(el('p',`Paused after revision ${v.paused.revision}: ${v.paused.reason}`,'small-note warn'),
    bButton('Resume releases','sm',async()=>{if(!await askYesNo({title:'Resume releases?',text:'Deploys that waited go now.',yes:'Resume releases'}))return;await api('release_resume',{project_id:projectId});await wlRelease(out,projectId)}))}
  else if(v.waiting)nodes.push(el('p',`${v.waiting} deploy(s) wait for a stage.`,'small-note'),bButton('Send them anyway','sm ghost',async()=>{if(!await askYesNo({title:'Send the waiting deploys anyway?',text:'They go to the homes without a stage.',yes:'Send them anyway',danger:true}))return;await api('release_send_anyway',{project_id:projectId});await wlRelease(out,projectId)}));
  if(v.runs.length){const u=el('ul');for(const x of v.runs)u.append(el('li',`Revision ${x.revision}: ${RG_WORDS[x.phase]||x.phase}`+(x.reason?` (${x.reason})`:'')+(x.errors?`. ${x.errors} new error${x.errors===1?'':'s'} in the app's log (Tools, New errors)`:'')));nodes.push(el('h4','Latest releases'),u)}
  if(v.known_good.length)nodes.push(el('p','Known good: revision '+v.known_good.join(', '),'muted small-note'));
  out.replaceChildren(...nodes);
}

/* ---- scheduled tests on a pinned revision (hub 1.167.0, hubstore/maint_tests.py, docs/scheduled-tests.md): one of the project's computer
   checks run on a schedule on one of up to three computers, in a container of a pinned image, each time recorded once before it is sent ---- */
const MT_WORDS={passed:'Passed',failed:'Test failed',timed_out:'Timed out',infra:'Infrastructure failure',skipped:'Skipped',missed:'Missed',cancelled:'Cancelled',
  planned:'Planned',dispatched:'Waiting for the computer',running:'Running'};
const MT_KIND={passed:'success',failed:'danger',timed_out:'warning',infra:'warning',missed:'warning'};
/* repair proposals verified before approval (hub 1.168.0, hubstore/maint_fix.py, docs/repair-proposals.md): a failure reproduced, a patch laid
   over the revision on the testing computer only, the failing check and the suite run on it; Approvals lands it only while verified */
async function wlRepairs(out,projectId,s){
  const v=await api('maint_fix_get',{project_id:projectId,id:s.id}),st=v.settings,box=el('div');
  const [onL,on]=bCheck('Propose repairs when it fails',st.on),tries=bNum(st.attempts,1,5),suite=el('input');suite.value=st.suite;suite.placeholder='Suite check (optional)';
  const save=bButton('Save','sm ghost',async()=>{await api('maint_fix_set',{project_id:projectId,id:s.id,on:on.checked,attempts:+tries.value,suite:suite.value.trim()});notice('Repair settings saved.');await wlTests(out,projectId)});
  const form=el('div',undefined,'actions');form.append(onL,bField('Patches to verify',tries),bField('Suite',suite),save);box.append(form);
  for(const r of v.repairs.slice(0,3)){
    const li=el('div',undefined,'wl-attempt');li.append(pill(r.words,r.state==='verified'||r.state==='landed'?'success':r.state==='blocked'?'warning':'neutral'),' ',
      el('span',`${r.id}: failed on revision ${r.reproduced??r.base}`+(r.proposal?`, patch change:${r.proposal}`:'')+(r.reason?` (${r.reason})`:''),'small-note'));
    const a=el('div',undefined,'actions'),again=()=>wlTests(out,projectId);
    if(r.state==='waiting_patch'&&!r.board_task)a.append(bButton('Ask the board for a patch','sm ghost',async()=>{await api('maint_fix_ask_board',{project_id:projectId,id:r.id});notice('A board task asks for the patch.');await again()}));
    if(r.state==='waiting_patch'||r.state==='blocked'){const id=el('input');id.placeholder='change:… id';a.append(id,bButton('Attach the patch','sm ghost',async()=>{await api('maint_fix_attach',{project_id:projectId,id:r.id,proposal:id.value.trim()});await again()}))}
    if(r.proposal&&['verified','blocked','waiting_patch'].includes(r.state))a.append(bButton('Verify again','sm ghost',async()=>{await api('maint_fix_verify',{project_id:projectId,id:r.id});await again()}));
    const ev=el('div');a.append(bButton('Evidence','sm ghost',async()=>{const x=await api('maint_fix_view',{project_id:projectId,id:r.id});const res=(t,y)=>y?el('p',`${t}: ${MT_WORDS[y.state]||y.state} on revision ${y.revision}. ${y.detail}`,'small-note'):null;
      const parts=[res('The failure',x.failure),res('Reproduced',x.reproduce),res('With the patch',x.test),res('The suite with the patch',x.suite)].filter(Boolean);
      if(x.diff&&x.diff.files)for(const f of x.diff.files){const d=el('details');d.append(el('summary',`${f.status} ${f.path}`),el('pre',f.diff,'wl-output'));parts.push(d)}
      else if(x.diff&&x.diff.error)parts.push(el('p',x.diff.error,'muted small-note'));
      ev.replaceChildren(...parts)}));
    if(!['landed','declined','closed','not_reproduced'].includes(r.state))a.append(bButton('Close','sm ghost',async()=>{if(!await askYesNo({title:'Close this repair?',yes:'Close repair',no:'Keep it open',danger:true}))return;await api('maint_fix_close',{project_id:projectId,id:r.id});await again()}));
    li.append(a,ev);box.append(li);
  }
  return box;
}
async function wlTests(out,projectId){
  const [v,inv]=await Promise.all([api('maint_tests_get',{project_id:projectId}),api('maint_tests_inventory',{project_id:projectId})]);
  const age=s=>s==null?'':s<3600?Math.round(s/60)+' min ago':s<172800?Math.round(s/3600)+' h ago':Math.round(s/86400)+' days ago';
  const nodes=[el('p','A test of this project runs on a schedule, also on days without saves, on the newest revision at that time, pinned so a save during the run changes nothing. The hub only names the check: the computer runs the commands it keeps itself. '+inv.how+' Results never change the checks before going live or a deploy.','muted small-note')];
  for(const s of v.schedules){
    const box=el('div',undefined,'wl-attempt');
    const last=s.last?`${MT_WORDS[s.last.state]||s.last.state} on revision ${s.last.revision}${s.result_age!=null?', '+age(s.result_age):''}${s.duration!=null?', took '+Math.round(s.duration)+' s':''}`:'No result yet';
    box.append(el('h5',`${s.name}: ${s.when}`),pill(s.state==='on'?'on':s.state,s.state==='on'?'success':'neutral'),' ',
      el('span',`Check ${s.check_name} on ${s.hosts.map(h=>h.label).join(', then ')}; ${s.image?s.image+(s.network?' with network':' without network'):'no container'}; at most ${s.timeout} min`,'small-note'),
      el('p',`Last: ${last}. Last verified revision: ${s.last_verified?s.last_verified.revision:'none yet'}.${s.next_local?' Next: '+s.next_local+'.':''}`,'small-note'),
      el('p','Next action: '+s.next_action,s.state==='paused'||(s.last&&s.last.state!=='passed')?'small-note warn':'muted small-note'));
    const acts=el('div',undefined,'actions');
    if(s.state==='on')acts.append(bButton('Run now','sm ghost',async()=>{await api('maint_tests_run_now',{project_id:projectId,id:s.id});notice('Sent to its computer.');await wlTests(out,projectId)}),' ',
      bButton('Pause','sm ghost',async()=>{await api('maint_tests_state',{project_id:projectId,id:s.id,state:'paused'});await wlTests(out,projectId)}),' ');
    else acts.append(bButton('Turn on','sm ghost',async()=>{if(s.reason&&!await askYesNo({title:'Turn this scheduled test on again?',text:s.reason,yes:'Turn on'}))return;await api('maint_tests_state',{project_id:projectId,id:s.id,state:'on'});await wlTests(out,projectId)}),' ');
    if(s.state!=='off')acts.append(bButton('Turn off','sm ghost',async()=>{if(!await askYesNo({title:'Turn this scheduled test off?',text:'Its results stay.',yes:'Turn off'}))return;await api('maint_tests_state',{project_id:projectId,id:s.id,state:'off'});await wlTests(out,projectId)}));
    box.append(acts,await wlRepairs(out,projectId,s));
    if(s.runs.length){const u=el('ul');for(const r of s.runs.slice(0,8)){const li=el('li');li.append(pill(MT_WORDS[r.state]||r.state,MT_KIND[r.state]||'neutral'),' ',
      `${new Date(r.occurrence*1000).toLocaleString()}${r.revision?' · revision '+r.revision:''}${r.device_label?' · '+r.device_label:''}${r.image_digest?' · '+r.image_digest:''}: ${r.detail}`);
      if(r.output){const d=el('details');d.append(el('summary','Output'),el('pre',r.output,'wl-output'));li.append(d)}u.append(li)}box.append(u)}
    nodes.push(box);
  }
  // a new schedule: pick a check, computers, a schedule and its limits, look at the preview, then approve it
  const names=[...new Set([...inv.checks.map(c=>c.name),...inv.seen])].filter(Boolean);
  const check=el('input');check.placeholder='Check name, such as tests';check.value=names[0]||'';check.setAttribute('list','mt-checks');
  const dl=el('datalist');dl.id='mt-checks';for(const n of names)dl.append(new Option(n,n));
  const hostSel=[0,1,2].map(i=>bSelect([['',i?'(none)':'Pick a computer'],...inv.hosts.map(h=>[h.key,`${h.label}${h.online?'':' (offline)'}${h.docker===false?' (no Docker)':''}`])],i===0&&inv.hosts[0]?inv.hosts[0].key:''));
  const when=el('input');when.value='daily 02:30';when.placeholder='daily 02:30, weekdays 06:00, every 12h';
  const tz=el('input');tz.value=Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC';
  const image=el('input');image.value='python:3.12-slim';image.placeholder='Docker image (empty: no container)';
  const limit=bNum(30,1,240),missed=bSelect([['once','Run the newest missed time once'],['skip','Skip missed times']],'once');
  const [netL,net]=bCheck('Allow network access in the container',false);
  const prev=el('div');
  const args=()=>({project_id:projectId,schedule:{check_name:check.value.trim(),hosts:hostSel.map(x=>x.value).filter(Boolean),schedule:when.value,tz:tz.value.trim(),
    timeout:+limit.value,missed:missed.value,image:image.value.trim(),network:net.checked}});
  const show=bButton('Preview','sm',async()=>{const p=await api('maint_tests_preview',args());
    const items=[el('p',p.approves,'small-note'),el('h5','The next three runs'),(()=>{const u=el('ul');for(const n of p.next)u.append(el('li',n.local));return u})()];
    if(p.overlaps.length){items.push(el('h5','Overlaps with'));const u=el('ul');for(const o of p.overlaps)u.append(el('li',o));items.push(u)}
    for(const n of p.notes)items.push(el('p',n,'muted small-note'));
    items.push(bButton('Approve and turn on','sm',async()=>{if(!await askYesNo({title:'Approve this scheduled test?',text:p.approves,yes:'Approve and turn on'}))return;
      await api('maint_tests_set',Object.assign(args(),{approve:true}));notice('Scheduled test approved.');await wlTests(out,projectId)}));
    prev.replaceChildren(...items)});
  const form=el('div',undefined,'field-pair board-settings-grid'),go=el('div',undefined,'actions start');
  form.append(bField('Check',check),...hostSel.map((x,i)=>bField(['Computer','Second computer','Third computer'][i],x)),bField('When',when),bField('Time zone',tz),bField('Image',image),bField('Minutes at most',limit),bField('A missed time',missed));go.append(netL,show);
  nodes.push(el('h4','Add a scheduled test'),form,dl,go,prev);
  if(inv.workflows.length)nodes.push(el('p','This project\'s own CI: '+inv.workflows.map(w=>`${w.name} (${w.triggers.join(', ')||'no triggers found'}${w.crons.length?'; cron '+w.crons.join(', '):''})`).join('; '),'muted small-note'));
  out.replaceChildren(...nodes);
}

/* ---- the project knowledge graph (hub 1.170.0, hubstore/graph.py, docs/project-graph.md): one revision's packages, tests, services, checks,
   releases and linked items, each edge with the file and revision (or hub record) it comes from; a trace from changed files; two revisions
   compared. The drawing is a picture of the list under it: every node is a button reachable with Tab, and the list says the same in words ---- */
const GR_COLS=['item','check','test','file','folder','package','project','service','release'];
const GR_WORDS={item:'Linked items',check:'Checks',test:'Tests',file:'Files',folder:'Folders',package:'Packages',project:'Projects',service:'Services',release:'Releases'};
function grEvidence(e){const v=e.evidence||{};return v.path?`${v.path} at revision ${v.revision}`+(v.project&&v.project!==grEvidence.pid?` (${v.project})`:''):v.record?`${v.record.replace('_',' ')} ${v.id}`+(v.passed_on?`, passed on revision ${v.passed_on}`:'')+(v.live_revision?`, runs revision ${v.live_revision}`:''):''}
async function wlGraph(out,projectId,opts={}){
  let v=await api('graph_view',{project_id:projectId,revision:opts.revision||0,project_filter:opts.filter||''});grEvidence.pid=projectId;
  const whole=v;if(typeof grFocus==='function')v=grFocus(v,opts);   // 1.209.0 (UX-22): start at the selected change, one hop; the list shows the same
  const revSel=bSelect(v.revisions.map(r=>[String(r),'Revision '+r+(r===v.latest?' (latest)':'')]),String(v.revision));
  const others=v.nodes.filter(n=>n.kind==='project'&&n.project!==projectId);
  const filt=bSelect([['','Every related project'],...others.map(n=>[n.project,n.label])],opts.filter||'');
  const cmp=bSelect([['','Compare with…'],...v.revisions.filter(r=>r!==v.revision).map(r=>[String(r),'Revision '+r])],'');
  const paths=el('input');paths.placeholder='Changed files or folders/, comma separated';paths.value=opts.paths||'';
  const res=el('div');
  const trace=async(list)=>{const t=await api('graph_trace',{project_id:projectId,revision:v.revision,paths:list});const a=t.affected;
    const sec=(title,xs)=>xs.length?[el('h5',`${title} (${xs.length})`),(()=>{const u=el('ul');for(const x of xs)u.append(el('li',x));return u})()]:[];
    const steps=el('ol');for(const st of t.steps){const li=el('li',st.step);li.append(el('span',' · '+grEvidence({evidence:st.evidence}),'muted small-note'));steps.append(li)}
    res.replaceChildren(el('h4',`What ${t.files.join(', ')}${t.more_files?' and '+t.more_files+' more':''} reach at revision ${t.revision}`),...sec('Packages',a.packages),...sec('Tests',a.tests),...sec('Services',a.services),
      ...sec('Checks',a.checks),...sec('Projects',a.projects),...sec('Releases',a.releases),...sec('Linked items',a.items),el('h5','How'),t.steps.length?steps:el('p','Nothing found to follow.','muted small-note'))};
  const go=bButton('Trace','sm',async()=>trace(paths.value.split(',').map(x=>x.trim()).filter(Boolean)));
  revSel.onchange=run(()=>wlGraph(out,projectId,Object.assign({},opts,{revision:+revSel.value})));
  filt.onchange=run(()=>wlGraph(out,projectId,Object.assign({},opts,{filter:filt.value})));
  cmp.onchange=run(async()=>{if(!cmp.value)return;const d=await api('graph_compare',{project_id:projectId,a:+cmp.value,b:v.revision});
    const li=(e,sign)=>el('li',`${sign} ${e.source} ${e.kind} ${e.target} · ${grEvidence(e)}`);
    const u=el('ul');for(const e of d.added)u.append(li(e,'+'));for(const e of d.removed)u.append(li(e,'−'));
    res.replaceChildren(el('h4',`Revision ${d.a} to ${d.b}: ${d.added.length} edge(s) added, ${d.removed.length} removed, ${d.same} the same`),u)});
  // the drawing: one column per kind, nodes as buttons; Enter or a click traces from a file, folder or test
  const cols=GR_COLS.filter(k=>v.nodes.some(n=>n.kind===k)),W=Math.max(640,cols.length*150),per={},pos={};
  for(const n of v.nodes)(per[n.kind]=per[n.kind]||[]).push(n);
  const H=Math.min(1200,40+22*Math.max(1,...cols.map(k=>Math.min(per[k].length,50))));
  const NS='http://www.w3.org/2000/svg',svg=document.createElementNS(NS,'svg');svg.setAttribute('viewBox',`0 0 ${W} ${H}`);svg.setAttribute('class','gr-svg');svg.setAttribute('role','group');svg.setAttribute('aria-label','Project graph drawing; the same edges are listed below');
  const mk=(t,a)=>{const n=document.createElementNS(NS,t);for(const [k,x] of Object.entries(a))n.setAttribute(k,x);return n};
  cols.forEach((k,i)=>{const x=20+i*(W-40)/Math.max(1,cols.length-1||1);svg.append(Object.assign(mk('text',{x,y:16,'text-anchor':'middle',class:'gr-head'}),{textContent:GR_WORDS[k]}));
    per[k].slice(0,50).forEach((n,j)=>{pos[n.id]=[x,36+j*22]})});
  for(const e of v.edges){const a=pos[e.source],b=pos[e.target];if(!a||!b)continue;svg.append(mk('line',{x1:a[0],y1:a[1],x2:b[0],y2:b[1],class:'gr-edge'}))}
  for(const n of v.nodes){const p=pos[n.id];if(!p)continue;const g=mk('g',{tabindex:'0',role:'button','aria-label':`${GR_WORDS[n.kind]||n.kind}: ${n.label}`,class:'gr-node gr-'+n.kind});
    g.append(mk('circle',{cx:p[0],cy:p[1],r:5}),Object.assign(mk('text',{x:p[0]+8,y:p[1]+4}),{textContent:n.label.length>22?n.label.slice(0,21)+'…':n.label}));
    const act=()=>{const pth=n.path||(n.kind==='folder'&&n.label.endsWith('/')?n.label:'');if(pth){paths.value=pth;trace([pth])}else res.replaceChildren(el('p',`${n.label}: `+v.edges.filter(e=>e.source===n.id||e.target===n.id).map(e=>`${e.source===n.id?'':'← '}${e.kind} ${e.source===n.id?e.target:e.source}`).join('; '),'small-note'))};
    g.addEventListener('click',run(act));g.addEventListener('keydown',ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();run(act)()}});svg.append(g)}
  const list=el('details');list.append(el('summary',`Every edge, with its evidence (${v.edges.length})`));const ul=el('ul');
  for(const e of v.edges)ul.append(el('li',`${e.source} ${e.kind} ${e.target} · ${grEvidence(e)}`));list.append(ul);
  const form=el('div',undefined,'actions');form.append(bField('Revision',revSel),bField('Show',filt),bField('Compare',cmp),paths,go);
  const focusBar=typeof grFocusBar==='function'?grFocusBar(whole,v,opts,o=>run(()=>wlGraph(out,projectId,Object.assign({},opts,o)))()):'';
  if(v.focus_found===false){out.replaceChildren(focusBar);return}   // 1.307.0: nothing to draw around a file the graph does not know
  out.replaceChildren(focusBar,el('p',`${Object.entries(v.counts).map(([k,n])=>{const w=(GR_WORDS[k]||k).toLowerCase();return countNoun(n,n===1?w.replace(/s$/,''):w,w)}).join(', ')}. Every edge says the file and revision, or the hub record, it comes from. Projects you may not read are left out.`+(v.cut?' The graph is cut at its node limit.':''),'muted small-note'),
    form,svg,list,res);
}

/* ---- portable installation checks (hub 1.166.0, hubstore/install_check.py, docs/install-checks.md): what this hub's setup, a starter or a
   profile file needs on one computer, where its work would go, and a rehearsal there that changes nothing and lets nothing leave ---- */
// hub 1.172.0: the live demonstration (hubstore/run_live.py, docs/run-live.md). A disposable project with a regression, a scheduled test that
// catches it, a verified repair and one decision in Approvals. Starting it is the owner's approval of its scheduled test.
const RL_STATE={running:'Running',waiting:'Waiting for your decision',failed:'Stopped',done:'Cleaned up'};
async function wlLive(out){
  const comps=(await api('computers_list').catch(()=>[])).flatMap(g=>g.clients.map(k=>[k.id,`${g.name}: ${k.name||k.label||k.id}`]));
  const who=bSelect(comps,comps[0]?.[0]||''),img=el('input');img.value='python:3.12-slim';img.setAttribute('aria-label','Docker image with Python 3');
  const list=el('div');
  const show=async()=>{const {runs}=await api('run_live_list');
    list.replaceChildren(...(runs.length?runs.map(r=>{
      const box=el('div','','wl-output');const ol=el('ol');
      for(const s of r.steps)ol.append(el('li',`${s.ok?'Done':'Stopped'}: ${s.words}. ${s.detail}`));
      const facts=el('p',`${RL_STATE[r.state]||r.state} on ${r.host_label}. Restarts seen: hub ${r.restarts.controller}, receiver ${r.restarts.receiver}. Provider calls: ${r.cost.provider_calls}. Next: ${r.next}.`,'muted small-note');
      const acts=el('div');
      if(r.state!=='done')acts.append(bButton('Clean up','sm ghost',async()=>{if(!await askYesNo({title:'Clean up this demonstration?',text:'Its project, its key and its waiting change are deleted.',yes:'Delete them',danger:true}))return;await api('run_live_cleanup',{id:r.id});show()}));
      if(r.state==='running')acts.append(' ',bButton('Refresh','sm ghost',show));
      box.append(el('h5',`Demonstration ${r.id}`),facts,ol,acts);return box}):[el('p','No demonstration yet.','muted small-note')]))};
  const start=bButton('Start the demonstration','sm',async()=>{if(!who.value)throw new Error('Pick a computer that is on');
    await api('run_live_start',{computer:who.value,image:img.value.trim()});show()});
  out.replaceChildren(el('p','Runs the roadmap\'s first demonstration on one Docker computer that is on, with your desktop off: a disposable project with a regression, a scheduled test (approved by pressing Start) that catches it, a repair reproduced and verified on that computer, a dropped reply that must change nothing, then one decision for you in Approvals. You may restart the computer\'s receiver or the hub meanwhile. The computer needs client aihub-1.87.0 and "allow_drills": true in its agent.json. No agent or model is used; nothing deploys. Clean up deletes what it made.','muted small-note'),
    bField('Computer',who),bField('Image',img),' ',start,list);
  await show();
}
function wlLedgerTask(a){   // 1.258.1: the task, with the agent it went to below it
  const td=el('td',a.title||a.task),hard=a.thinking&&!['set','unknown'].includes(a.thinking)?'thinking '+a.thinking:'',more=[a.label,hard].filter(Boolean).join(' · ');if(more)td.append(el('br'),el('small',more,'muted'));return td;
}
// hub 1.173.0: the cost ledger (hubstore/cost_ledger.py, docs/cost-ledger.md): estimated, held, settled and unknown kept apart, per attempt
const CL_STATE={held:'Held',settled:'Settled',unknown:'Unknown'};
async function wlLedger(out,month=''){
  const v=await api('cost_ledger',{month}),t=v.totals,$$=x=>fmtMoney(+x||0);
  const m=el('input');m.type='month';m.value=v.month;m.setAttribute('aria-label','Month');m.onchange=run(()=>wlLedger(out,m.value));
  const tbl=el('table',undefined,'data');const head=el('tr');for(const h of ['When','Task','Stage','Estimate','State','Cost','Reports'])head.append(el('th',h));tbl.append(head);
  for(const a of v.attempts){const tr=el('tr');
    tr.append(el('td',new Date(a.at*1000).toLocaleString()),wlLedgerTask(a),el('td',a.stage),el('td',a.estimate==null?'none':$$(a.estimate)),
      el('td',(CL_STATE[a.state]||a.state)+(a.adjustments?` (corrected ${a.adjustments}x)`:'')),el('td',a.cost==null?a.state==='held'?'not reported yet':'unknown':$$(a.cost)+(a.unpriced_tokens?` + ${a.unpriced_tokens} unpriced tokens`:'')),el('td',String(a.reports)));tbl.append(tr)}
  const nodes=[el('p','Each hand-out of board work is one attempt (a retry is its own). Its estimate is held while the work is out; reports that name the hand-off settle it once. Estimates are never added to costs.','muted small-note'),m,
    el('p',`Estimated ${$$(t.estimated)} over ${t.attempts} attempt(s)${t.no_estimate?` (${t.no_estimate} without an estimate)`:''}. Held now ${$$(t.held)} for ${t.held_attempts}. Settled ${$$(t.settled)} for ${t.settled_attempts}${t.unpriced_tokens?`, plus ${t.unpriced_tokens} tokens without a price`:''}${t.adjusted_attempts?`, ${t.adjusted_attempts} corrected after settling`:''}. Unknown: ${t.unknown_attempts} attempt(s), estimated ${$$(t.unknown_estimate)}.`)];
  if(v.carried.attempts)nodes.push(el('p',`Still unknown from earlier months: ${v.carried.attempts} attempt(s) since ${v.carried.oldest}, estimated ${$$(v.carried.estimate)}.`,'note'));
  if(typeof thinkLedger==='function')nodes.push(...thinkLedger(v.by_thinking));   // hub 1.268.0
  nodes.push(v.attempts.length?tbl:el('p','No attempts this month.','muted small-note'));
  if(v.attempts.some(a=>a.state==='unknown'&&!a.reports))nodes.splice(-1,0,el('p','Cost unknown means that no usage report named that hand-off, so its cost cannot be told apart from the rest of Usage and cost. A computer names it for tasks with a price limit, and for all board work once Count it from now on is pressed under Does my plan pay off?','muted small-note'));
  if(v.more)nodes.push(el('p',`${v.more} older attempts not shown.`,'muted small-note'));
  out.replaceChildren(...nodes);
}
// hub 1.175.0: automation control per project (hubstore/automation_control.py, docs/automation-control.md)
const AC_DAYS=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
async function wlPause(out,projectId){
  const why=await askText({title:'Pause automation for this project?',label:'Why pause? (optional)',yes:'Pause'});
  if(why===null)return;
  await api('control_pause',{project_id:projectId,reason:why});
  await wlControl(out,projectId);
}
async function wlControl(out,projectId){
  const v=await api('control_get',{project_id:projectId}),p=v.policy;
  const acts={};const actBox=el('div');
  for(const [k,label] of [['hand_out','Hand board work out'],['merge','Merge reviewed work'],['deploy','Deploy saves to the home computers']]){const [l,i]=bCheck(label+' by itself',p.actions[k]);acts[k]=i;actBox.append(l,el('br'))}
  const [wl,wOn]=bCheck('Only in a time window',!!p.window),w=p.window||{days:[0,1,2,3,4],start:'09:00',end:'17:00',tz_minutes:-new Date().getTimezoneOffset()};
  const days={},dayBox=el('div',undefined,'actions start ac-days');dayBox.setAttribute('role','group');dayBox.setAttribute('aria-label','Days');for(let d=0;d<7;d++){const [l,i]=bCheck(AC_DAYS[d],w.days.includes(d));l.className='inline';days[d]=i;dayBox.append(l)}
  const inp=(v,type)=>{const i=el('input');i.type=type||'text';i.value=v;return i};
  // 1.200.0 (UX-SAFETY): an exact end (23:59 stays 23:59) apart from the end of the day (24:00), and a window that follows a time zone's local
  // time through clock changes apart from a fixed offset; the next three windows show in the dry run, and Save shows it before it saves.
  const here=(()=>{try{return Intl.DateTimeFormat().resolvedOptions().timeZone||''}catch(e){return ''}})();
  const start=inp(w.start,'time'),end=inp(w.end==='24:00'?'':w.end,'time'),tz=inp(String(w.tz_minutes),'number');
  const [eodL,eod]=bCheck('Until the end of the day',w.end==='24:00');end.disabled=eod.checked;eod.onchange=()=>{end.disabled=eod.checked;if(!eod.checked&&!end.value)end.value='23:59'};
  const zones=[...(here?[['zone:'+here,"This browser's time zone ("+here+'), following its clock changes']]:[]),...(w.tz&&w.tz!==here?[['zone:'+w.tz,w.tz+', following its clock changes']]:[]),['fixed','A fixed offset from UTC (does not follow clock changes)']];
  const zone=bSelect(zones,w.tz?'zone:'+w.tz:(p.window||!here?'fixed':'zone:'+here));
  const tzL=el('label','Minutes east of UTC');tz.setAttribute('aria-label','Minutes east of UTC');const showTz=()=>{tzL.hidden=tz.hidden=zone.value!=='fixed'};zone.onchange=showTz;showTz();
  const sd=inp(String(p.spending.spend_day),'number'),sm=inp(String(p.spending.spend_month),'number');
  const fr=inp(String(p.stop.failures_in_row),'number'),uc=inp(String(p.stop.unknown_cost_usd),'number');const [fdl,fd]=bCheck('Stop when a deploy fails',p.stop.failed_deploy);
  const res=el('div');
  const pol=()=>({actions:Object.fromEntries(Object.entries(acts).map(([k,i])=>[k,i.checked])),
    window:wOn.checked?{days:Object.keys(days).filter(d=>days[d].checked).map(Number),start:start.value,end:eod.checked?'24:00':end.value,
      tz_minutes:zone.value==='fixed'?(+tz.value||0):-new Date().getTimezoneOffset(),...(zone.value.startsWith('zone:')?{tz:zone.value.slice(5)}:{})}:null,
    spending:{spend_day:+sd.value||0,spend_month:+sm.value||0},stop:{failures_in_row:+fr.value||0,unknown_cost_usd:+uc.value||0,failed_deploy:fd.checked}});
  const nextOpen=d=>{   // the next windows in words, the same in the dry run and in Save's question (1.307.0)
    const fmt=(t,zoneName)=>{try{return new Date(t*1000).toLocaleString([], {weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',...(zoneName?{timeZone:zoneName}:{})})}catch(e){return new Date(t*1000).toLocaleString()}};
    const zn=d.window.zone&&d.window.zone.includes('/')?d.window.zone:'';
    return (d.window.next||[]).map(x=>(x.open_now?'Open now, until ':fmt(x.opens,zn)+' to ')+fmt(x.closes,zn)+(zn?' '+zn:'')+(zn&&zn!==here?' (your time: '+fmt(x.opens)+' to '+fmt(x.closes)+')':''));
  };
  const showDry=d=>{const u=el('ul');for(const a of d.actions)u.append(el('li',`${a.words}: ${a.allowed?'allowed':'not by itself'}. ${a.why}.`));
    const extra=[];if(d.window.set)extra.push(`The window is ${d.window.inside?'open':'closed'}${d.window.next_change?'; it changes '+d.window.next_change:''}.`+(d.window.follows?` It follows ${d.window.follows} (${d.window.zone}).`:''));
    const nx=el('ul');for(const x of nextOpen(d))nx.append(el('li',x));
    for(const s of d.spending)extra.push(`Spent ${fmtMoney(s.spent)} of ${fmtMoney(s.limit,{min:0})} ${s.cap}${s.over?' (reached)':''}.`);
    for(const s of d.stops_met)extra.push('Stop condition met: '+s+'.');
    const t=el('ul');for(const x of d.ready_tasks)t.append(el('li',`${x.title}: would ${x.would}.`));
    res.replaceChildren(el('h5','Dry run: '+d.summary),u,...extra.map(x=>el('p',x,'muted small-note')),...((d.window.next||[]).length?[el('h5','The next windows'),nx]:[]),...(d.ready_tasks.length?[el('h5','Waiting tasks'),t]:[]))};
  const running=el('div');const r=v.running;
  running.append(el('h5','Still running'),el('p',`${r.board.length} board task(s) out on computers, ${r.tasks.filter(t=>t.status==='running').length} computer task(s) running, ${r.tasks.filter(t=>t.status!=='running').length} waiting, ${r.deploys_held_by_policy.length} deploy(s) held by the policy.`,'muted small-note'));
  const acts2=el('div');
  acts2.append(bButton('Dry run','sm ghost',async()=>showDry(await api('control_dry_run',{project_id:projectId,policy:pol()}))),' ',
    bButton('Save policy','sm',async()=>{   // 1.200.0: what it allows, and the next windows, before anything is saved; Cancel sends nothing
      const d=await api('control_dry_run',{project_id:projectId,policy:pol()});showDry(d);
      const lines=[d.summary,...d.actions.map(a=>`${a.words}, at this moment: ${a.allowed?'allowed':'not by itself. '+a.why}.`),...nextOpen(d).map(x=>'Window: '+x)];
      if(!await askYesNo({title:'Save this policy?',text:lines[0],lines:lines.slice(1),yes:'Save policy'}))return;
      await api('control_set',{project_id:projectId,policy:pol()});notice('Policy saved.');wlControl(out,projectId)}),' ');
  if(v.state==='paused')acts2.append(bButton('Resume','sm',async()=>{const x=await api('control_resume',{project_id:projectId});
      if(!x.resumed&&await askYesNo({title:'Resume anyway?',text:'Not resumed: '+x.why.join(' ')+' Resuming anyway goes past the window and spending checks.',yes:'Resume anyway',danger:true}))await api('control_resume',{project_id:projectId,anyway:true});wlControl(out,projectId)}));
  else acts2.append(bButton('Pause','sm danger',()=>wlPause(out,projectId)));
  const winBox=el('div');winBox.append(dayBox,bField('From',start),bField('To',end),eodL,bField('Time zone',zone),tzL,tz);   // 1.307.0: only while there is a window
  const showWin=()=>{winBox.hidden=!wOn.checked};wOn.onchange=showWin;showWin();
  const hist=el('ul');for(const h of v.history.slice(0,8))hist.append(el('li',`${new Date(h.at*1000).toLocaleString()}: ${h.what}`));
  out.replaceChildren(el('p',v.state==='paused'?`Paused${v.reason?': '+v.reason:''}. Nothing new happens by itself; work already out keeps running.`:v.set?'On: the policy below decides what happens by itself.':'No policy: everything the board does by itself is allowed, as before.','muted small-note'),
    actBox,wl,winBox,
    bField('Spend cap a day ($, 0 none)',sd),bField('Spend cap a month ($, 0 none)',sm),
    bField('Stop after this many failures in a row (0 off)',fr),bField('Stop at this much unknown cost ($, 0 off)',uc),fdl,
    acts2,res,...(typeof lookMostProject==='function'?[(()=>{const b=el('div');lookMostProject(b,projectId);return b})()]:[]),running,...(v.history.length?[el('h5','History'),hist]:[]));   // lookMostProject: hub 1.273.0
}
// hub 1.176.0: find the revision that broke a scheduled test (hubstore/regress_bisect.py, docs/bisect.md)
const BS_STATE={running:'Running',found:'Found',range:'Narrowed to a range',failed:'Stopped',cancelled:'Cancelled'};
async function wlBisect(out,projectId){
  const mt=await api('maint_tests_get',{project_id:projectId}),list=(await api('bisect_list',{project_id:projectId})).searches;
  const sched=bSelect(mt.schedules.map(s=>[s.id,s.name||s.check_name]),mt.schedules[0]?.id||'');
  const num=ph=>{const i=el('input');i.type='number';i.min='1';i.placeholder=ph;return i};
  const good=num('Passed on (blank: its last pass)'),bad=num('Fails on (blank: its failure)'),res=el('div');
  const args=()=>({project_id:projectId,schedule_id:sched.value,good:+good.value||0,bad:+bad.value||0});
  const est=bButton('Estimate','sm ghost',async()=>{const e=await api('bisect_estimate',args());
    res.replaceChildren(el('p',`Revision ${e.good} passed and ${e.bad} fails, with ${e.revisions_between} saved revision(s) between${e.pruned_between.length?' and '+e.pruned_between.length+' pruned':''}. About ${e.runs} runs of ${e.check}, about ${e.minutes} minutes one at a time. ${e.note}`),
      bButton(`Start (up to ${e.budget_suggested} runs)`,'sm',async()=>{await api('bisect_start',Object.assign(args(),{good:e.good,bad:e.bad}));wlBisect(out,projectId)}))});
  const rows=list.map(b=>{const box=el('div','','wl-output'),u=el('ol');
    for(const r of b.results)u.append(el('li',`Revision ${r.revision}: ${r.outcome}${r.how.startsWith('confirm')?' (again)':''}`));
    const head=b.state==='found'?`Revision ${b.culprit} broke it.`:b.range?`Somewhere after revision ${b.range.after}, up to ${b.range.up_to}.`:'';
    box.append(el('h5',`${BS_STATE[b.state]||b.state}: ${b.good} to ${b.bad}`),el('p',`${head} ${b.why} Runs used: ${b.used} of ${b.budget}.`,'muted small-note'),u);
    if(b.state==='running')box.append(bButton('Cancel','sm ghost',async()=>{await api('bisect_cancel',{id:b.id});wlBisect(out,projectId)}),' ',bButton('Refresh','sm ghost',()=>wlBisect(out,projectId)));
    return box});
  out.replaceChildren(el('p','Runs a scheduled test on the saved revisions between one it passed on and one it fails on, halving the range each time. It names a revision only when both ends and the answer were each run twice; otherwise it gives the range and why.','muted small-note'),
    ...(mt.schedules.length?[bField('Scheduled test',sched),bField('Good revision',good),bField('Bad revision',bad),' ',est,res]:[el('p','This project has no scheduled test yet (Scheduled tests).','muted small-note')]),...rows);
}
// hub 1.178.0: the fair queue (hubstore/fair_queue.py, docs/fair-queue.md)
async function wlQueue(out){
  const v=await api('queue_view'),st=v.settings,res=el('div');
  const [onL,on]=bCheck('Fair queue on',st.on);
  const num=(val,step)=>{const i=el('input');i.type='number';i.step=step||'1';i.value=val;return i};
  const reserve=num(st.reserve_interactive),share=num(st.maintenance_share,'0.1'),aging=num(st.aging_hours);
  const save=bButton('Save','sm ghost',async()=>{await api('queue_settings_set',{on:on.checked,reserve_interactive:+reserve.value,maintenance_share:+share.value,aging_hours:+aging.value});wlQueue(out)});
  const tbl=el('table',undefined,'data'),head=el('tr');for(const h of ['#','Task','Project','Kind','Waited','Held by',''])head.append(el('th',h));tbl.append(head);
  v.waiting.forEach((w,i)=>{const tr=el('tr');
    tr.append(el('td',String(i+1)),el('td',w.title),el('td',w.project),el('td',w.kind+(w.aged?' (aged: goes first)':'')),el('td',w.waited_minutes<120?w.waited_minutes+' min':Math.round(w.waited_minutes/60)+' h'),el('td',w.limiting),
      el('td','',''));tr.lastChild.append(bButton('Why','sm ghost',async()=>{const e=await api('queue_explain',{task_id:w.id});
        const u=el('ul');for(const h of e.hosts)u.append(el('li',`${h.computer}: ${h.blocks||'could take it now'}`));
        res.replaceChildren(el('h5',`${e.title}: ${e.waiting?`place ${e.position} of ${e.of}`:'not waiting'}`),
          el('p',e.waiting?`Held by ${e.limiting}. About ${e.estimated_minutes} minutes at the board's pace (${e.average_task_minutes} minutes a task, ${e.busy} of ${e.slots} slots busy). ${e.what_if}.`:(e.note||e.state)),u)}));
    tbl.append(tr)});
  const run=v.running;
  out.replaceChildren(el('p','The board tries waiting work in this order: anything waiting longer than the aging time first, then work a person asked for before maintenance, then by priority, with projects taking turns. Some slots stay for work a person asked for.','muted small-note'),
    onL,bField('Slots kept for work a person asked for',reserve),bField('Most of the slots maintenance may hold (0.1 to 1)',share),bField('Hours after which a waiting task goes first (0: never)',aging),' ',save,
    el('p',`Running now: ${run.by_kind.interactive} asked for, ${run.by_kind.maintenance} maintenance, of ${v.parallel} slots. `+Object.entries(run.by_project).map(([p,n])=>`${p}: ${n}`).join(', '),'muted small-note'),
    v.waiting.length?tbl:el('p','Nothing waits.','muted small-note'),res);
}
async function wlPackage(out,projectId){
  // hub 1.180.0 (hubstore/setup_package.py, docs/setup-packages.md): export one project as a setup package, or preview, import and undo one
  const [pl,pc]=bCheck('Include this hub\'s profile (board, routing and local AI settings)',false);
  const exp=bButton('Download package','sm',async()=>{if(!projectId){notice('Pick a project first.',true);return}
    const e=await api('setup_package_export',{project_id:projectId,include_profile:pc.checked});
    const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([e.text],{type:'application/json'}));a.download='aihub-setup-package.json';document.body.append(a);a.click();a.remove();
    expOut.replaceChildren(el('p',`${e.files} file(s), ${e.decisions} decision(s)${e.policy?', the automation policy':''}${e.profile?', the profile':''}. sha256 ${e.sha256.slice(0,16)}…`,'small-note'),
      ...(e.left_out.length?[el('p','Left out:','small-note'),wlUl(e.left_out.map(x=>el('li',`${x.path}: ${x.why}`)))]:[]),
      ...(e.warnings.length?[wlUl(e.warnings.map(w=>el('li',w,'muted')))]:[]))});
  const expOut=el('div');
  const text=el('textarea');text.rows=3;text.placeholder='Paste a setup package (aihub-setup-package JSON), or pick its file';
  const file=el('input');file.type='file';file.accept='.json,application/json';file.onchange=async()=>{if(file.files[0])text.value=await file.files[0].text()};
  const name=el('input');name.placeholder='Name for the new project (optional)';
  const map=el('input');map.placeholder='Host map for the profile, such as old-pc=new-pc, other=this (optional)';
  const mapOf=()=>Object.fromEntries(map.value.split(',').map(x=>x.split('=').map(y=>y.trim())).filter(x=>x.length===2&&x[0]&&x[1]));
  const [al,ac]=bCheck('Also load its profile on this hub (kept for rollback)',false);
  const pv=el('div');
  const preview=bButton('Preview','sm ghost',async()=>{const v=await api('setup_package_preview',{text:text.value,name:name.value,map:mapOf()});
    const fits=v.computers.length?v.computers.map(c=>el('li',`${c.computer}: ${c.fits?'fits':'missing '+c.missing.join(', ')}`)):[el('li','No computer has reported yet','muted')];
    const imp=bButton('Import as '+v.name,'sm',async()=>{const r=await api('setup_package_import',{text:text.value,expect_sha256:v.sha256,name:name.value,apply_profile:ac.checked,map:mapOf()});
      pv.replaceChildren(el('p',`Made ${r.name} at revision ${r.revision}: ${r.files} file(s), ${r.decisions} decision(s)${r.policy?', its policy':''}${r.profile_version?', profile version '+r.profile_version:''}.`,'small-note'));wlPackageImports(list)});
    pv.replaceChildren(el('p',`${v.name}: ${v.files} file(s), about ${Math.round(v.bytes/1024)} KiB, ${v.decisions} decision(s)${v.policy?', an automation policy':''}; exported ${v.exported_at||'undated'}.`,'small-note'),
      el('p',`Template sections: ${v.template.error||v.template.sections.join(', ')||'none'}`,'small-note'),
      ...(v.profile?[el('p',v.profile.error||`Profile: ${v.profile.changes.length} change(s)${v.profile.missing_hosts.length?'; hosts to map: '+v.profile.missing_hosts.join(', '):''}`,'small-note')]:[]),
      el('p',`Needs: ${[v.needs.docker?'Docker':'',v.needs.browser?'a browser':'',...(v.needs.agents||[])].filter(Boolean).join(', ')||'nothing special'}`,'small-note'),
      wlUl(fits),el('p',v.rehearse,'muted small-note'),imp)});
  const list=el('div');
  out.replaceChildren(el('p','One project carried to another hub: its files at the latest revision, its setup as a template, its decisions and automation policy, and the profile if you tick it. No keys, computer ids or history go in.','muted small-note'),
    pl,' ',exp,expOut,el('h5','Import'),text,file,name,map,al,' ',preview,pv,el('h5','Imports on this hub'),list);
  wlPackageImports(list);
}
async function wlPackageImports(list){
  const v=await api('setup_package_imports');
  list.replaceChildren(v.imports.length?wlUl(v.imports.map(i=>{const li=el('li',`${i.name} · ${new Date(i.at*1000).toLocaleString()} · ${i.state}${i.note?' ('+i.note+')':''}`);
    if(i.state==='imported')li.append(' ',bButton('Undo','sm ghost',async()=>{try{await api('setup_package_undo',{id:i.id})}catch(e){if(!/confirm/.test(e.message)||!await askYesNo({title:'Delete it anyway?',text:e.message,yes:'Delete anyway',danger:true}))return;await api('setup_package_undo',{id:i.id,confirm:i.project})}wlPackageImports(list)}));return li})):el('p','None yet.','muted small-note'));
}
function wlUl(items){const u=el('ul');u.append(...items);return u}
async function wlShadow(out,projectId){
  // hub 1.181.0 (hubstore/route_shadow.py, docs/routing-shadow.md): replay recorded hand-outs under proposed rules; adopt only on a press
  const cur=await api('setup_route_rules',{project_id:projectId||''});
  const mine=(projectId?cur.project_rules:cur.hub)||{data:'',computers:[],roles:{},caps:{}};
  const rules=el('textarea');rules.rows=8;rules.value=JSON.stringify({data:mine.data,computers:mine.computers,roles:mine.roles,caps:mine.caps},null,1);
  const days=el('input');days.type='number';days.min='1';days.max='90';days.value='14';
  const res=el('div'),runs=el('div');
  const go=bButton('Run shadow','sm',async()=>{let pr;try{pr=JSON.parse(rules.value)}catch(e){notice('The rules are not JSON.',true);return}
    const r=await api('route_shadow_run',{proposed:pr,project_id:projectId||'',days:+days.value||14});wlShadowShow(res,r);wlShadowRuns(runs,projectId,res)});
  out.replaceChildren(el('p',`Edit the routing rules for ${projectId?'this project':'the hub'} and replay the board's recorded hand-outs under them. Nothing is called or handed out, and no rule changes until you adopt.`,'muted small-note'),
    rules,bField('Days of hand-outs to replay (1 to 90)',days),' ',go,res,el('h5','Recent shadow runs'),runs);
  wlShadowRuns(runs,projectId,res);
}
function wlShadowShow(res,r){
  const moves=r.moves.map(m=>el('li',`${m.hand_outs} hand-out(s) of ${m.roles.join(', ')}: ${m.current} to ${m.proposed_label} · ${m.quality.text}`));
  const viol=r.violations.slice(0,20).map(v=>el('li',`${v.title} (${v.role}, recorded on ${v.recorded}): ${v.why}`));
  const [ul,uc]=bCheck('Adopt even though some routes have unknown quality',false);
  const adopt=bButton('Adopt these rules','sm',async()=>{const plan=await api('route_shadow_adopt',{id:r.id});
    if(plan.blocked&&!uc.checked){notice(plan.blocked,true);return}
    if(!await askYesNo({title:'Set these routing rules?',text:`${plan.changed} hand-out(s) would have gone elsewhere; ${plan.cost}`,yes:'Adopt rules'}))return;
    await api('route_shadow_adopt',{id:r.id,approve:true,accept_unknown_quality:uc.checked});res.prepend(el('p','Adopted.','small-note'))});
  res.replaceChildren(el('p',`${r.hand_outs} hand-out(s) in ${r.days} day(s): ${r.changed} would go elsewhere, ${r.waits} would wait, ${r.violation_count} broke the proposed rules.`,'small-note'),
    el('p',r.cost.text,'small-note'),
    ...(moves.length?[el('h5','Changed routes'),wlUl(moves)]:[]),
    ...(viol.length?[el('h5','Policy violations'),wlUl(viol)]:[]),
    ...(r.suggest_evaluation?[el('p',`${r.suggest_evaluation.text} Tasks: ${r.suggest_evaluation.tasks.join(', ')}`,'muted small-note')]:[]),
    ...(r.conflicts.length?[wlUl(r.conflicts.map(x=>el('li',x,'muted')))]:[]),
    wlUl(r.notes.map(x=>el('li',x,'muted small-note'))),...(r.unknown_quality.length?[ul]:[]),' ',adopt);
}
async function wlShadowRuns(list,projectId,res){
  const v=await api('route_shadow_list',{project_id:projectId||''});
  list.replaceChildren(v.runs.length?wlUl(v.runs.map(x=>{const li=el('li',`${new Date(x.created*1000).toLocaleString()} · ${x.changed} of ${x.hand_outs} changed, ${x.violations} violation(s) · ${x.cost}${x.adopted?' · adopted':''}`);
    li.append(' ',bButton('Open','sm ghost',async()=>wlShadowShow(res,await api('route_shadow_get',{id:x.id}))));return li})):el('p','None yet.','muted small-note'));
}
async function wlSupport(out,projectId){
  // hub 1.182.0 (hubstore/support_bundle.py, docs/support-bundles.md): preview each redacted section, untick what you don't want, download
  const task=el('input');task.placeholder='Board task id (optional): its Work Log goes in';
  const hours=el('input');hours.type='number';hours.min='1';hours.max='336';hours.value='24';
  const res=el('div');
  const go=bButton('Preview bundle','sm',async()=>{const pv=await api('support_bundle_preview',{project_id:projectId||'',task_id:task.value.trim(),hours:+hours.value||24});
    const boxes=pv.sections.map(sec=>{const [l,c]=bCheck(`${sec.title}: ${sec.holds}${sec.default?'':' (off by default)'}`,sec.default&&!sec.empty);c.disabled=sec.empty;
      const d=el('details');d.append(el('summary',sec.about),el('pre',sec.preview));const box=el('div');box.append(l,d);return [sec.id,c,box]});
    const dl=bButton('Download bundle','sm',async()=>{const e=await api('support_bundle_export',{id:pv.id,sections:boxes.filter(b=>b[1].checked).map(b=>b[0])});
      const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([e.text],{type:'application/json'}));a.download=e.name;document.body.append(a);a.click();a.remove();
      res.append(el('p',`${e.sections.length} section(s), ${Math.round(e.size/1024)} KiB. ${e.note}`,'small-note'))});
    res.replaceChildren(el('p',pv.note,'muted small-note'),...boxes.map(b=>b[2]),dl)});
  out.replaceChildren(el('p',`A redacted incident bundle for a bug report${projectId?' for this project':''}: the hub's version, worker versions, the flight recorder, the deployment gate and a task's Work Log. Keys, private paths, emails and this hub's names are replaced; sections that can hold prompts or file contents are off unless you tick them. The hub never sends it.`,'muted small-note'),
    task,bField('Hours to look back (1 to 336)',hours),' ',go,res);
}
async function wlMergeQueue(out,projectId){
  // hub 1.183.0 (hubstore/merge_queue.py, docs/merge-queue.md): queued changes tested alone and together on temporary revisions
  const v=await api('merge_queue_view',{project_id:projectId});
  const sched=(await api('maint_tests_get',{project_id:projectId}).catch(()=>({schedules:[]}))).schedules.filter(s=>s.state==='on');
  const pick=bSelect(sched.map(s=>[s.id,s.check_name+' ('+s.id+')']),v.schedule||sched[0]?.id||'');
  const on=bButton(v.on?'Save':'Turn on','sm',async()=>{await api('merge_queue_set',{project_id:projectId,schedule_id:pick.value,on:true});wlMergeQueue(out,projectId)});
  const off=bButton('Turn off','sm ghost',async()=>{await api('merge_queue_set',{project_id:projectId,on:false});wlMergeQueue(out,projectId)});off.hidden=!v.on;
  const add=el('input');add.placeholder='A waiting change, such as change:1a2b3c';
  const addB=bButton('Add to queue','sm ghost',async()=>{await api('merge_queue_add',{project_id:projectId,proposal_id:add.value.trim()});wlMergeQueue(out,projectId)});
  const ids=v.entries.map(e=>e.proposal),none='No scheduled test is on in this project yet, and the queue runs one on every change. Make one in Tools under Tests, then come back here.';
  if(!sched.length&&!v.on&&!v.entries.length&&!v.tests.length){out.replaceChildren(el('p',none,'muted small-note'));return}   // 1.312.6: no empty box and no button that can only fail
  const move=(i,d)=>async()=>{const o=ids.slice();[o[i],o[i+d]]=[o[i+d],o[i]];await api('merge_queue_order',{project_id:projectId,order:o});wlMergeQueue(out,projectId)};
  const rows=v.entries.map((e,i)=>{const li=el('li',`${i+1}. ${e.title||e.proposal} · ${e.words}${e.partner?' with '+e.partner:''}${e.why?' ('+e.why+')':''}`);
    if(i>0)li.append(' ',bButton('Up','sm ghost',move(i,-1)));if(i<ids.length-1)li.append(' ',bButton('Down','sm ghost',move(i,1)));
    li.append(' ',bButton('Remove','sm ghost',async()=>{await api('merge_queue_remove',{project_id:projectId,proposal_id:e.proposal});wlMergeQueue(out,projectId)}));return li});
  const tests=v.tests.map(t=>{const li=el('li',`${t.changes.join(' + ')}: ${t.outcome}${t.detail?' · '+t.detail:''}`);
    li.append(' ',bButton('Evidence','sm ghost',async()=>{const x=await api('merge_queue_test',{project_id:projectId,id:t.id});li.append(el('pre',JSON.stringify(x,null,1)))}));return li});
  out.replaceChildren(el('p',`Revision ${v.revision}. ${v.note}${v.stale_results?` ${v.stale_results} result(s) from older revisions are stale.`:''}`,'muted small-note'),
    ...(sched.length?[bField('Scheduled test that runs the queue',pick),' ',on,' ']:[el('p',none,'muted small-note')]),off,el('h5','Queue, first to land first'),rows.length?wlUl(rows):el('p','Empty.','muted small-note'),add,' ',addB,
    el('h5','Tests on this revision'),tests.length?wlUl(tests):el('p','None yet.','muted small-note'));
}
async function wlRepro(out,projectId){
  // hub 1.184.0 (hubstore/repro.py, docs/repro.md): a failed attempt or test run reopened on another computer, without secrets or models
  const src=el('input');src.placeholder='A failed scheduled-test run (mtr_...) or a board task id';
  const res=el('div'),list=el('div');
  const args=()=>{const v=src.value.trim();return v.startsWith('mtr_')?{run_id:v}:{task_id:v}};
  const plan=bButton('Plan','sm',async()=>{const pl=await api('repro_plan',args());
    const host=bSelect(pl.hosts.filter(h=>h.id!==pl.original_host).concat(pl.hosts.filter(h=>h.id===pl.original_host)).map(h=>[h.id,h.label+(h.id===pl.original_host?' (the original)':'')]),'');
    const hours=el('input');hours.type='number';hours.min='1';hours.max='168';hours.value='24';
    const go=bButton('Reproduce there','sm',async()=>{const r=await api('repro_start',{...args(),host:host.value,hours:+hours.value||24});res.append(el('p',`Started: ${r.state}. It expires ${new Date(r.expires*1000).toLocaleString()}.`,'small-note'));wlReproList(list,projectId)});
    res.replaceChildren(el('p',`${pl.source}: revision ${pl.revision}, check ${pl.check}, image ${pl.image||'none'} (${pl.image_from}).`,'small-note'),
      el('p',`Lockfiles: ${pl.lockfiles.join(', ')||'none'}. Fixtures: ${pl.fixtures.length}.`,'small-note'),
      ...(pl.missing.length?[el('h5','Missing inputs'),wlUl(pl.missing.map(m=>el('li',m)))]:[]),el('p',pl.note,'muted small-note'),
      bField('Computer',host),bField('Expires after hours',hours),' ',go)});
  out.replaceChildren(el('p','Reopen a failed attempt\'s exact revision, image digest, lockfiles, test and fixtures on another computer. No secrets, agents or models go with it.','muted small-note'),src,' ',plan,res,el('h5','Recent reproductions'),list);
  wlReproList(list,projectId);
}
async function wlReproList(list,projectId){
  const v=await api('repro_list',{project_id:projectId||''});
  list.replaceChildren(v.repros.length?wlUl(v.repros.map(r=>el('li',`${new Date(r.created*1000).toLocaleString()} · ${r.source} · revision ${r.revision} · ${r.state}`))):el('p','None yet.','muted small-note'));
}
let wlTk=null,wlTkTimer=0;   // hub 1.185.0: {id, token} of the takeover this tab holds
async function wlTakeover(out,id){
  // hub 1.185.0 (hubstore/takeover.py, docs/takeover.md): one writer at a time; every edit is kept on the hub as it is made
  const task=el('input');task.placeholder='Board task id';
  const res=el('div');
  const show=(v)=>{
    const mine=wlTk&&wlTk.id===v.id;
    const path=el('input');path.placeholder='File path, such as src/app.py';const text=el('textarea');text.rows=12;
    const ins=el('textarea');ins.rows=3;ins.placeholder='Instructions for the next worker';ins.value=v.instructions||'';
    const load=bButton('Load','sm ghost',async()=>{const f=v.file_texts&&v.file_texts[path.value];if(f!==undefined){text.value=f;return}
      try{const r=await api('read_file',{project_id:v.project,path:path.value,revision:v.revision});text.value=r.text||''}catch(e){text.value=''}});
    const save=bButton('Save to the takeover','sm',async()=>{const r=await api('takeover_edit',{id:v.id,token:wlTk.token,path:path.value,content:text.value,instructions:ins.value});show(Object.assign(await api('takeover_get',{id:v.id}),{}))});
    const back=bButton('Hand it back','sm',async()=>{await api('takeover_return',{id:v.id,token:wlTk.token,instructions:ins.value});wlTk=null;show(await api('takeover_get',{id:v.id}))});
    const claim=bButton('Hold it to edit','sm',async()=>{const r=await api('takeover_claim',{id:v.id});wlTk={id:r.id,token:r.token};show(await api('takeover_get',{id:v.id}))});
    const end=bButton('End without a correction','sm ghost',async()=>{await api('takeover_cancel',{id:v.id});wlTk=null;show(await api('takeover_get',{id:v.id}))});
    res.replaceChildren(el('p',`Task ${v.task}, revision ${v.revision}: ${v.state}${v.state==='held'?`, held by ${v.holder}${mine?' (this tab)':''}`:''}.`,'small-note'),
      ...(v.worker_draft?[el('h5','The worker\'s unsaved draft'),el('pre',v.worker_draft)]:[]),
      ...(v.staged&&v.staged.length?[el('p',`Its staged change touched ${v.staged.map(e=>e.path).join(', ')}.`,'small-note')]:[]),
      ...(v.diff?[el('h5','Your correction'),el('pre',v.diff)]:[]),
      ...(v.state==='held'?(mine?[path,' ',load,text,ins,save,' ',back,' ',end]:[claim,' ',end]):[]));
  };
  const go=bButton('Take it over','sm',async()=>{const which=task.value.trim();if(!await askYesNo({title:'Stop its agent now and take it over?',text:'The agent can no longer save.',yes:'Take it over',danger:true}))return;
    const r=await api('takeover_begin',{task:which});wlTk={id:r.id,token:r.token};show(await api('takeover_get',{id:r.id}))});
  const open=bButton('Open its takeover','sm ghost',async()=>show(await api('takeover_get',{task:task.value.trim()})));
  if(!wlTkTimer)wlTkTimer=setInterval(()=>{if(wlTk)api('takeover_heartbeat',{id:wlTk.id,token:wlTk.token}).catch(()=>{wlTk=null})},60000);
  out.replaceChildren(el('p','Stop an agent\'s task, correct it here and hand it back. Its worker can no longer save, its unsaved work comes along, one person edits at a time, and the next worker starts from your correction.','muted small-note'),task,' ',go,' ',open,res);
}
async function wlFixtures(out,projectId){
  // hub 1.186.0 (hubstore/fixtures.py, docs/fixtures.md): fixtures/<name>/fixture.json in the project; one private instance per piece of work
  const f=await api('fixtures_list',{project_id:projectId}),v=await api('fixture_instances',{project_id:projectId});
  const comps=(await api('computers_list').catch(()=>[])).flatMap(g=>g.clients.map(k=>[k.id,`${g.name}: ${k.name||k.label||k.id}`]));
  const name=bSelect(f.fixtures.filter(x=>!x.error).map(x=>[x.name,`${x.name} (version ${x.version}, ${x.services.length} service(s), ${x.files} file(s))`]),'');
  const host=bSelect(comps,comps[0]?.[0]||'');const owner=el('input');owner.placeholder='Such as a task id';
  const make=bButton('Make an instance','sm',async()=>{await api('fixture_instance_create',{project_id:projectId,name:name.value,host:host.value,owner:owner.value});wlFixtures(out,projectId)});
  const rows=v.instances.map(i=>{const li=el('li',`${i.name} · ${i.owner||i.id} · ${i.state}${i.changed.length?' · changed '+i.changed.join(', '):''} · volumes ${i.volumes.join(', ')||'none'} · expires ${new Date(i.expires*1000).toLocaleString()}`);
    if(i.state==='ready'){li.append(' ',bButton('Run the test','sm ghost',async()=>{const r=await api('fixture_test',{id:i.id});li.append(el('small',' sent as '+r.run,'muted'))}),
      ' ',bButton('Reset','sm ghost',async()=>{await api('fixture_instance_reset',{id:i.id});wlFixtures(out,projectId)}))}return li});
  out.replaceChildren(el('p',`Revision ${f.revision} declares ${f.fixtures.length} fixture(s) in fixtures/<name>/fixture.json. Each instance is a private copy with its own volumes, its services on an internal network with no way out, removed when it expires.`,'muted small-note'),
    ...f.fixtures.filter(x=>x.error).map(x=>el('p',`${x.name}: ${x.error}`,'note')),
    ...(name.options.length&&comps.length?[bField('Fixture',name),bField('Computer',host),bField('What it is for (optional)',owner),make]:[el('p',name.options.length?'No computer is connected yet, so an instance has nowhere to run. Add one under Connect devices.':f.fixtures.length?'None of its fixtures can be used yet: see above.':'This project has no fixtures yet. Save a folder fixtures/<name>/ with a fixture.json in it, and you can make an instance here.','muted small-note')]),el('h5','Instances'),rows.length?wlUl(rows):el('p','None yet.','muted small-note'));
}
async function wlReleaseSet(out,openId){
  // hub 1.187.0 (hubstore/release_set.py, docs/release-sets.md): providers first; a rehearsal runs each project's scheduled test in order
  const projects=(await api('list_projects').catch(()=>({projects:[]})));const list=Array.isArray(projects)?projects:(projects.projects||[]);
  const picks=list.map(p=>{const [l,c]=bCheck(p.name,false);c.value=p.id;return [l,c]});
  const name=el('input');name.placeholder='Plan name, such as Orders release';
  const make=bButton('Make the plan','sm',async()=>{const r=await api('release_set_plan',{name:name.value,projects:picks.filter(x=>x[1].checked).map(x=>x[1].value)});wlReleaseSet(out,r.id)});
  const plans=await api('release_sets');const view=el('div');
  const show=async id=>{const p=await api('release_set_get',{id});
    const steps=p.steps.map(s=>el('li',`${s.n}. ${s.name} revision ${s.revision} (replaces ${s.replaces}) · owners ${s.owners.join(', ')} · contract users: ${s.compatibility.state} · rollback: ${s.rollback.rollback?'possible':'not possible: '+s.rollback.why}${s.gates.length?' · gates: '+s.gates.join(', '):''}${s.test?'':' · no scheduled test on'}`));
    const reh=p.rehearsals.map(r=>{const li=el('li',`${new Date(r.created*1000).toLocaleString()} · ${r.state}${r.why?': '+r.why:''}`);const ul=wlUl(r.steps.map(s=>{const x=el('li',`${s.n}. ${s.name}: ${s.state}${s.result?' · '+s.result:''}${s.decision?' · '+s.decision:''}`);
      if(s.state==='needs_decision')x.append(' ',bButton('Go ahead','sm',async()=>{if(await askYesNo({title:'Rehearse this step anyway?',text:'This step cannot be rolled back.',yes:'Rehearse anyway',danger:true})){await api('release_set_decide',{id,step:s.n,decision:'go'});show(id)}}),' ',bButton('Stop here','sm ghost',async()=>{await api('release_set_decide',{id,step:s.n,decision:'stop'});show(id)}));return x}));li.append(ul);return li});
    view.replaceChildren(el('h5',`${p.name}, version ${p.version}`),wlUl(steps),el('p',p.note,'muted small-note'),bButton('Rehearse','sm',async()=>{await api('release_set_rehearse',{id});show(id)}),' ',bButton('Refresh','sm ghost',()=>show(id)),
      el('h5','Rehearsals'),reh.length?wlUl(reh):el('p','None yet.','muted small-note'))};
  out.replaceChildren(el('p','One versioned plan for releasing several projects together: providers first, with owners, contract users, rollback limits and gates. A rehearsal runs each project\'s scheduled test in order and deploys nothing.','muted small-note'),
    name,...picks.map(x=>x[0]),make,el('h5','Plans'),plans.plans.length?wlUl(plans.plans.map(p=>{const li=el('li',`${p.name} v${p.version}: ${p.projects.join(' then ')}`);li.append(' ',bButton('Open','sm ghost',()=>show(p.id)));return li})):el('p','None yet.','muted small-note'),view);
  if(openId)show(openId);
}
// hub 1.194.0 (hubstore/offline.py, docs/offline.md): this desktop's offline pack and draft queue live in its own storage
const OD_KEY='aihub_offline';
function odState(){try{return JSON.parse(localStorage.getItem(OD_KEY)||'null')}catch(e){return null}}
function odSave(st){if(st)localStorage.setItem(OD_KEY,JSON.stringify(st));else localStorage.removeItem(OD_KEY)}
function odId(){const a=new Uint8Array(12);crypto.getRandomValues(a);return 'd-'+Array.from(a,b=>b.toString(16).padStart(2,'0')).join('')}
async function wlOfflineSync(){const st=odState();if(!st||!st.queue.length||!navigator.onLine)return null;
  const r=await api('offline_sync',{device:st.device,drafts:st.queue});st.results=(st.results||[]).concat(r.results).slice(-50);
  st.queue=[];st.contact=Date.now()/1000;try{st.pack=await api('offline_pack',{device:st.device})}catch(e){st.pack=null;st.note=e.message}odSave(st);return r}   // 1.209.0: last contact
window.addEventListener('online',()=>{wlOfflineSync().catch(()=>{})});
async function wlOffline(out){
  let st=odState();const online=navigator.onLine;const when=t=>t?new Date(t*1000).toLocaleString():'';
  const head=[el('p','Keep summaries of chosen projects on this desktop, and queue comments, task edits and plans while the connection is gone. They are sent when it is back; anything that changed on the hub meanwhile becomes a conflict to settle once. Approvals and running work stay on the hub.','muted small-note'),
    el('p',(online?'Connected.':'Offline: drafts wait on this desktop.')+(typeof odStatusLine==='function'?' '+odStatusLine(odState()):''),'small-note')];   // 1.209.0 (UX-OFFLINE): drafts and last contact
  if(!st){if(!online){out.replaceChildren(...head,el('p','This desktop has no offline pack.','muted small-note'));return}
    const ps=await api('list_projects');const box=el('div');(Array.isArray(ps)?ps:(ps.projects||[])).forEach(p=>{const l=el('label',' '+p.name);const cb=el('input');cb.type='checkbox';cb.value=p.id;l.prepend(cb);box.append(l,el('br'))});
    const label=el('input');label.placeholder='A name for this desktop';
    out.replaceChildren(...head,label,box,bButton('Keep these projects on this desktop','sm',async()=>{const ids=[...box.querySelectorAll('input:checked')].map(x=>x.value);
      try{const d=await api('offline_device_add',{label:label.value.trim()||'This desktop',projects:ids});odSave({device:d.id,label:d.label,queue:[],pack:await api('offline_pack',{device:d.id})})}catch(e){notice(e.message,true)}wlOffline(out)}));return}
  if(online&&st.queue.length){await wlOfflineSync();st=odState()}
  const add=d=>{st.queue.push(Object.assign({id:odId()},d));odSave(st);wlOffline(out)};
  const projs=(st.pack&&st.pack.projects||[]).map(p=>{const box=el('div');box.append(el('h5',`${p.name} (revision ${p.revision})`),el('p',p.summary||'','muted small-note'));
    const c=el('input');c.placeholder='A comment';box.append(c,' ',bButton('Queue comment','sm ghost',()=>c.value.trim()&&add({kind:'comment',project:p.id,text:c.value.trim()})));
    const pt=el('input');pt.placeholder='A plan for the board';box.append(' ',pt,' ',bButton('Queue plan','sm ghost',()=>pt.value.trim()&&add({kind:'plan',project:p.id,title:pt.value.trim()})));
    box.append(wlUl(p.tasks.map(t=>{const li=el('li',`${t.title} · ${t.status} · priority ${t.priority}`);li.append(' ',bButton('Edit','sm ghost',async()=>{const title=await askText({title:'Edit the task',label:'Title',value:t.title,yes:'Queue the edit'});if(title===null)return;
      add({kind:'task_edit',project:p.id,task:t.id,base_version:t.version,fields:{title},base_fields:{title:t.title}})}));return li})));return box});
  const tail=[el('h5',`Waiting to send: ${st.queue.length}`),wlUl(st.queue.map(q=>el('li',`${q.kind} · ${q.text||q.title||(q.fields&&q.fields.title)||''}`))),
    el('h5','Last results'),wlUl((st.results||[]).slice(-10).map(r=>el('li',`${r.outcome}: ${typeof r.detail==='string'?r.detail:(r.detail&&r.detail.why)||''}`)))];
  let hub=[];
  if(online){const v=await api('offline_devices',{});
    hub=[el('h5','Conflicts to settle'),v.conflicts.length?wlUl(v.conflicts.map(c=>typeof odConflict==='function'?odConflict(c,()=>wlOffline(out)):el('li',`Task ${c.task}`))):el('p','None.','muted small-note'),
      el('h5','Plans written offline'),v.plans.length?wlUl(v.plans.map(p=>{const li=el('li',p.title);li.append(' ',bButton('Add to the board','sm',async()=>{await api('offline_plan_start',{id:p.id});wlOffline(out)}),' ',bButton('Drop','sm ghost',async()=>{await api('offline_plan_start',{id:p.id,start:false});wlOffline(out)}));return li})):el('p','None.','muted small-note'),
      el('h5','Desktops'),wlUl(v.devices.map(d=>{const li=el('li',`${d.label}${d.revoked?' · revoked':''} · last sync ${when(d.last_sync)}`);if(!d.revoked)li.append(' ',bButton('Revoke','sm ghost',async()=>{await api('offline_device_set',{id:d.id,revoke:true});wlOffline(out)}));return li})),
      bButton('Refresh the pack','sm ghost',async()=>{try{st.pack=await api('offline_pack',{device:st.device});odSave(st)}catch(e){notice(e.message,true)}wlOffline(out)}),' ',
      bButton('Forget on this desktop','sm ghost',async()=>{if(st.queue.length&&!await askYesNo({title:'Forget what this desktop keeps?',text:'Drafts that were not sent are lost.',yes:'Forget anyway',danger:true}))return;odSave(null);wlOffline(out)})]}
  out.replaceChildren(...head,el('p',`This desktop: ${st.label}${st.note?' · '+st.note:''}`,'small-note'),...projs,...tail,...hub);
}
async function wlExtLab(out){
  // hub 1.193.0 (hubstore/extension_lab.py, docs/extension-lab.md): check a plugin.json before installing, try it in a hub of its own, review updates
  const [st,runs,pl]=await Promise.all([api('ext_settings',{}),api('ext_runs_list',{}),api('plugins_list',{})]);const when=t=>t?new Date(t*1000).toLocaleString():'';
  const text=el('textarea');text.rows=8;text.placeholder='Paste a plugin.json';const res=el('div');const vers=el('input');vers.value=st.versions.join(', ');
  const parsed=()=>{try{return JSON.parse(text.value)}catch(e){notice('That is not JSON: '+e.message,true);return null}};
  const show=r=>{if(!r.accepted){res.replaceChildren(el('p','This hub would refuse it: '+r.problem,'small-note'));return}
    res.replaceChildren(el('h5',`${r.name} ${r.version}`),el('p','Asks for: '+r.permissions.map(p=>p.text).join('; '),'small-note'),
      wlUl(r.compatibility.map(v=>el('li',`Hub ${v.version}${v.this_hub?' (this hub)':''}: ${v.ok?'works':'does not work: '+v.problems.join('; ')}${v.note?' · '+v.note:''}`))),
      el('p',r.evidence?`Lab evidence: ${r.evidence.ok?'passed':'failed'} on hub ${r.evidence.hub}, ${when(r.evidence.at)}`:'Not tried in the lab yet.','small-note'),
      ...(r.installed?[el('p',`Installed: ${r.installed.version}. New permissions: ${r.installed.added.map(x=>x.text).join('; ')||'none'}${r.installed.words_changed?' · its words changed':''}`,'small-note')]:[]))};
  const ups=pl.plugins.filter(p=>p.pending).map(p=>{const li=el('li',`${p.name||p.id}: an update waits`);li.append(' ',bButton('Review','sm ghost',async()=>{const r=await api('ext_update_review',{id:p.id});
    li.append(el('p',`${r.version} → ${r.new_version} from ${r.source} · new access: ${r.added.map(x=>x.text).join('; ')||'none'} · removed: ${r.removed.join(', ')||'none'}${r.words_changed?' · its words changed':''} · ${r.goes_in_by_itself?'goes in by itself':'waits for your yes'}${r.blocked_here?' · '+r.blocked_here:''} · lab: ${r.evidence?(r.evidence.ok?'passed':'failed'):'not tried'}. ${r.keeps_running}`,'small-note'))}));return li});
  out.replaceChildren(el('p','Check a plugin before installing it, try it in a test hub of its own (nothing here changes), and review waiting updates with what they add.','muted small-note'),
    text,bButton('Check','sm',async()=>{const m=parsed();if(m)show(await api('ext_check',{manifest:m}))}),' ',
    bButton('Try in the lab','sm ghost',async()=>{const m=parsed();if(!m)return;try{const r=await api('ext_lab_run',{manifest:m,timeout:120});await tell({title:r.ok?'The lab run passed':'The lab run failed',lines:r.steps.map(s=>`${s.step} ${s.ok?'ok':'failed'} (${s.detail})`)});show(await api('ext_check',{manifest:m}))}catch(e){notice(e.message,true)}}),res,
    el('h5','Hub versions to check against'),vers,' ',bButton('Save','sm ghost',async()=>{try{await api('ext_settings_set',{versions:vers.value.split(',').map(x=>x.trim()).filter(Boolean)})}catch(e){notice(e.message,true)}wlExtLab(out)}),
    el('h5','Updates waiting'),ups.length?wlUl(ups):el('p','None.','muted small-note'),
    el('h5','Lab evidence'),runs.length?wlUl(runs.slice(0,10).map(r=>el('li',`${r.plugin} ${r.version} on hub ${r.hub}: ${r.ok?'passed':'failed'} · ${when(r.at)}`))):el('p','None yet.','muted small-note'));
}
async function wlPeerJobs(out){
  // hub 1.192.0 (hubstore/peer_jobs.py, docs/peer-jobs.md): offer a job on approved files; take one from another hub
  const [mine,inbound,ps]=await Promise.all([api('peer_jobs_list',{}),api('peer_jobs_inbound',{}),api('list_projects')]);const when=t=>t?new Date(t*1000).toLocaleString():'';
  const projSel=el('select');projSel.setAttribute('aria-label','Project');(Array.isArray(ps)?ps:(ps.projects||[])).forEach(p=>{const o=el('option',p.name);o.value=p.id;projSel.append(o)});
  const partner=el('input');partner.placeholder='Partner hub name';const files=el('input');files.placeholder='Approved files, comma separated';
  const instr=el('textarea');instr.rows=3;instr.placeholder='Instructions';const fields=el('input');fields.placeholder='Result fields, e.g. passed,failures,summary';
  const hours=el('input');hours.type='number';hours.min='1';hours.max='72';hours.value='24';const codeBox=el('div');
  const offer=bButton('Offer the job','sm',async()=>{try{const r=await api('peer_job_create',{project_id:projSel.value,partner:partner.value,files:files.value.split(',').map(x=>x.trim()).filter(Boolean),
    instructions:instr.value,contract:{fields:fields.value.split(',').map(x=>x.trim()).filter(Boolean)},hours:+hours.value});const ta=el('textarea');ta.rows=3;ta.readOnly=true;ta.value=r.code;
    codeBox.replaceChildren(el('p',r.note,'small-note'),ta)}catch(e){notice(e.message,true)}});
  const rows=mine.map(j=>{const li=el('li',`${j.name} → ${j.partner} · ${j.state} · until ${when(j.expires)} · files ${j.files.join(', ')}${j.transferred.length?' · fetched '+j.transferred.length+'×':''}`);
    if(j.result)li.append(el('pre',JSON.stringify(j.result,null,1),'small-note'));
    if(j.state==='received'){const path=el('input');path.placeholder='Publish as (optional), e.g. reports/result.json';
      li.append(path,' ',bButton('Accept','sm',async()=>{await api('peer_job_review',{id:j.id,accept:true,publish_path:path.value.trim()});wlPeerJobs(out)}),' ',bButton('Reject','sm ghost',async()=>{await api('peer_job_review',{id:j.id,accept:false});wlPeerJobs(out)}))}
    if(['offered','fetched','received'].includes(j.state))li.append(' ',bButton('Revoke','sm ghost',async()=>{if(!await askYesNo({text:'End this job now?',yes:'End the job'}))return;const r=await api('peer_job_revoke',{id:j.id});await tell({title:'The job is ended',text:r.explain});wlPeerJobs(out)}));return li});
  const code=el('input');code.placeholder='Paste a job code from another hub';
  const inb=inbound.map(j=>{const li=el('li',`${j.name} from ${j.from_hub} · ${j.state} · until ${when(j.expires)} · result fields ${(j.contract.fields||[]).join(', ')}`);
    if(j.state==='working'){const res=el('textarea');res.rows=2;res.placeholder='Result as JSON, with exactly those fields';
      li.append(res,' ',bButton('Send result','sm',async()=>{try{await api('peer_job_submit',{id:j.id,result:JSON.parse(res.value)})}catch(e){notice(e.message,true)}wlPeerJobs(out)}))}return li});
  out.replaceChildren(el('p','Offer another hub one time-limited job on the files you approve; its key can only fetch that job and send one result, which you review before anything is published. Or take a job another hub offered.','muted small-note'),
    el('h5','Offer a job'),projSel,' ',partner,' ',files,instr,fields,' ',bField('Hours',hours),' ',offer,codeBox,
    el('h5','Jobs this hub offered'),rows.length?wlUl(rows):el('p','None.','muted small-note'),
    el('h5','Jobs from other hubs'),code,' ',bButton('Take the job','sm ghost',async()=>{try{await api('peer_job_accept',{code:code.value.trim()})}catch(e){notice(e.message,true)}wlPeerJobs(out)}),inb.length?wlUl(inb):el('p','None.','muted small-note'));
}
async function wlModelPool(out){
  // hub 1.191.0 (hubstore/model_pool.py, docs/model-pool.md): consenting GPU hosts share local models; never a cloud fallback
  const v=await api('model_pool_view',{});const when=t=>t?new Date(t*1000).toLocaleString():'never';
  const hosts=v.hosts.map(h=>{const li=el('li',`${h.name||h.computer}: ${h.consent?(h.online?(h.paused?'paused':'online'):'offline'):'not sharing'} · ${h.capacity_mb} MB · models ${h.models.join(', ')||'none'} · loaded ${Object.keys(h.loaded).join(', ')||'none'}${h.busy?` · ${h.busy} interactive`:''} · seen ${when(h.seen)}`);
    li.append(' ',bButton(h.consent?'Stop sharing':'Share','sm ghost',async()=>{await api('model_pool_host_set',{computer:h.computer,consent:!h.consent});wlModelPool(out)}));return li});
  const comp=el('input');comp.placeholder='Computer id from Setup and routing';
  const reqs=v.requests.map(r=>{const li=el('li',`${r.model} for ${r.project} · ${r.interactive?'interactive':'maintenance'}${r.private?' · stays local':''} · ${r.state}${r.host?' on '+r.host:''}${r.moved?' · moved '+r.moved:''}${r.reason?' · '+r.reason:''}`);
    if(r.state==='waiting'||r.state==='placed')li.append(' ',bButton('Cancel','sm ghost',async()=>{await api('model_pool_cancel',{id:r.id});wlModelPool(out)}));return li});
  out.replaceChildren(el('p','Computers you let share their local models run local work for the hub. A request goes where its model is already loaded, else where it fits; when a host goes away its work moves to another allowed host or waits. Nothing is ever sent to a cloud service instead.','muted small-note'),
    bButton(v.on?'Turn the pool off':'Turn the pool on','sm',async()=>{await api('model_pool_settings_set',{on:!v.on});wlModelPool(out)}),' ',bButton('Place waiting work now','sm ghost',async()=>{await api('model_pool_tick',{});wlModelPool(out)}),
    el('h5','Hosts'),hosts.length?wlUl(hosts):el('p','No computer shares its models yet.','muted small-note'),comp,' ',bButton('Share this computer','sm ghost',async()=>{try{await api('model_pool_host_set',{computer:comp.value.trim(),consent:true})}catch(e){notice(e.message,true)}wlModelPool(out)}),
    el('h5','Requests'),reqs.length?wlUl(reqs):el('p','None.','muted small-note'));
}
async function wlContinuity(out){
  // hub 1.190.0 (hubstore/continuity.py, docs/continuity.md): targets per project; a rehearsal runs on a copy of the newest backup, never on this hub
  const v=await api('continuity_status',{});const when=t=>t?new Date(t*1000).toLocaleString():'never';
  const ps=await api('list_projects');const projSel=el('select');projSel.setAttribute('aria-label','Project');(Array.isArray(ps)?ps:(ps.projects||[])).forEach(p=>{const o=el('option',p.name);o.value=p.id;projSel.append(o)});
  const rto=el('input');rto.type='number';rto.min='1';rto.value='60';const rpo=el('input');rpo.type='number';rpo.min='1';rpo.value='1440';
  const rows=v.projects.map(p=>{const m=p.measured;const li=el('li',`${p.name}: ${p.state==='meets'?'meets its targets':p.state==='misses'?'would miss':'cannot tell yet'} · recovery ${m.recovery_minutes??'?'} of ${p.rto_minutes} min · work at risk ${m.loss_minutes??'?'} of ${p.rpo_minutes} min`);
    li.append(wlUl([...p.misses.map(x=>el('li',x)),...p.notes.map(x=>el('li',x,'muted small-note'))]),bButton('Remove targets','sm ghost',async()=>{await api('continuity_clear',{project_id:p.project});wlContinuity(out)}));return li});
  const last=v.rehearsals[0];
  out.replaceChildren(el('p','How long a recovery may take and how much recent work may be lost, per project, against the newest backup and the last rehearsal. A rehearsal opens a copy of the newest backup in a folder of its own and never touches this hub.','muted small-note'),
    projSel,' ',bField('Recovery time (min)',rto),' ',bField('Data loss (min)',rpo),' ',bButton('Set targets','sm',async()=>{try{await api('continuity_set',{project_id:projSel.value,rto_minutes:+rto.value,rpo_minutes:+rpo.value})}catch(e){notice(e.message,true)}wlContinuity(out)}),
    el('div',''),bButton('Rehearse losing the host','sm',async()=>{if(!await askYesNo({text:'Open a copy of the newest backup in an isolated folder and measure the recovery?',yes:'Rehearse'}))return;try{const r=await api('continuity_rehearse',{timeout:300});await tell(r.ok?{title:'The rehearsal passed',text:`Recovered: first verified task after ${r.first_task_seconds} s`}:{title:'The rehearsal failed',lines:r.steps.filter(s=>!s.ok).map(s=>s.detail)})}catch(e){notice(e.message,true)}wlContinuity(out)}),
    el('p',`Newest backup: ${v.newest_backup?v.newest_backup.name+' ('+when(v.newest_backup.created)+')':'none'} · backups every ${v.backup_hours} h${v.standby?' · standby hub on':''} · last rehearsal: ${last?when(last.started)+(last.ok?`, first verified task after ${last.first_task_seconds} s`:', failed'):'never'}`,'small-note'),
    v.projects.length?wlUl(rows):el('p','No project has recovery targets yet.','muted small-note'));
}
async function wlDrift(out,fresh){
  // hub 1.189.0 (hubstore/drift.py, docs/drift.md): compares only; changes happen when you approve a plan
  const v=fresh||await api('drift_get',{});const when=t=>new Date(t*1000).toLocaleString();
  const row=f=>{const li=el('li',`${f.name||f.subject} · ${f.kind}: ${f.text}`);
    if(f.exception)li.append(el('span',` · exception until ${when(f.exception.until)}: ${f.exception.reason}`,'muted small-note'));
    else if(f.state==='open')li.append(' ',bButton('Add exception','sm ghost',async()=>{const x=await askForm({title:'Add an exception',yes:'Add exception',fields:[{name:'reason',label:'Why accept this for now?',required:true},{name:'days',label:'For how many days (1 to 30)?',type:'number',value:'7',required:true,min:1,max:30,whole:true}]});if(!x)return;const reason=x.reason,days=+x.days;
      try{await api('drift_exception_add',{kind:f.kind,subject:f.subject,reason,days});wlDrift(out,await api('drift_check',{}))}catch(e){notice(e.message,true)}}));return li};
  const projSel=el('select');projSel.setAttribute('aria-label','Project');const ps=await api('list_projects');(Array.isArray(ps)?ps:(ps.projects||[])).forEach(p=>{const o=el('option',p.name);o.value=p.id;projSel.append(o)});
  const plan=v.plans.find(p=>p.state==='proposed');let planBox=el('div');
  if(plan){const picks={};planBox=el('div');planBox.append(el('h5','Proposed reconciliation'));
    plan.steps.forEach(s=>{const sel=el('select');s.options.forEach(o=>{const x=el('option',o);x.value=o;if(o===s.suggested)x.selected=true;sel.append(x)});picks[s.id]=sel;
      const li=el('div',`${s.name||s.subject} · ${s.kind}: ${s.text} `);li.append(sel);planBox.append(li)});
    planBox.append(bButton('Approve plan','sm',async()=>{if(!await askYesNo({text:'Carry out these steps now?',yes:'Carry them out'}))return;const choices={};for(const k in picks)choices[k]=picks[k].value;
      const r=await api('drift_plan_decide',{id:plan.id,choices});await tell({title:'What was done',lines:r.steps.map(s=>`${s.name||s.subject}: ${s.result}`)});wlDrift(out)}),' ',
      bButton('Decline','sm ghost',async()=>{await api('drift_plan_decide',{id:plan.id,approve:false});wlDrift(out)}))}
  out.replaceChildren(el('p','Compares each project\'s desired environment (Docker profile, internet allow list) and each computer\'s client, worker stack and worker image with what the hub hands out. Secret values are never read.','muted small-note'),
    bButton('Check now','sm',async()=>wlDrift(out,await api('drift_check',{}))),' ',
    bButton('Propose a plan','sm ghost',async()=>{try{await api('drift_plan',{})}catch(e){notice(e.message,true)}wlDrift(out)}),
    el('div','',''),projSel,' ',bButton('Record as desired','sm ghost',async()=>{await api('drift_baseline_set',{project_id:projSel.value});wlDrift(out,await api('drift_check',{}))}),
    el('h5','Drift that counts'),v.open.length?wlUl(v.open.map(row)):el('p','None.','muted small-note'),
    ...(v.excepted.length?[el('h5','Under an exception'),wlUl(v.excepted.map(row))]:[]),
    ...(v.waiting.length?[el('h5','Waiting for a fresh report'),wlUl(v.waiting.map(row))]:[]),
    ...(v.verified.length?[el('h5','Verified fixed'),wlUl(v.verified.map(f=>el('li',`${f.name||f.subject} · ${f.kind} · ${when(f.closed)}`)))]:[]),
    planBox,el('h5','Projects with a desired environment'),v.baselines.length?wlUl(v.baselines.map(b=>el('li',`${b.name}: profile ${b.baseline.profile}, internet ${b.baseline.network.enabled?b.baseline.network.allow.join(', ')||'on':'off'}`))):el('p','None yet.','muted small-note'));
}
async function wlIncidents(out,openId){
  // hub 1.188.0 (hubstore/incidents.py, docs/incidents.md): read-only observation; remediation only on the owner's approval
  const hours=el('input');hours.type='number';hours.min='1';hours.max='168';hours.value='24';const view=el('div');
  const show=async id=>{const v=await api('incident_get',{id});
    const projs=v.projects.map(p=>{const li=el('li',`${p.name} at revision ${p.revision} · healthy: ${p.healthy??'unknown'} (${p.healthy_how})${p.changes_since.length?' · changed since: '+p.changes_since.map(x=>x.revision).join(', '):''}`);
      li.append(wlUl(p.signals.map(s=>el('li',`${s.kind}: ${s.text}${s.count>1?' ×'+s.count:''}`,'small-note'))));
      if(v.state==='open'){li.append(bButton('Propose pause','sm ghost',async()=>{await api('incident_remediation_propose',{id,project_id:p.project,action:'pause'});show(id)}),' ',
        bButton('Propose healthy revision','sm ghost',async()=>{try{await api('incident_remediation_propose',{id,project_id:p.project,action:'restore'})}catch(e){notice(e.message,true)}show(id)}))}return li});
    const rem=v.remedies.map(r=>{const li=el('li',`${r.action} ${r.project}${r.revision?' to revision '+r.revision:''}: ${r.state}${r.result?' · '+r.result:''} · ${r.why}`);
      if(r.state==='proposed'){li.append(' ',bButton('Approve','sm',async()=>{if(await askYesNo({title:'Carry out this remediation now?',yes:'Carry it out'})){await api('incident_remediation_approve',{id,remedy:r.id});show(id)}}),' ',bButton('Decline','sm ghost',async()=>{await api('incident_remediation_approve',{id,remedy:r.id,approve:false});show(id)}))}return li});
    const note=el('textarea');note.rows=3;note.placeholder='Follow-up: what happened and what changes';
    view.replaceChildren(el('h5',`Incident ${v.id}: ${v.state}`),el('p',v.note,'muted small-note'),wlUl(projs),
      el('h5','Evidence'),wlUl(v.evidence.map(e=>el('li',`${e.project}: ${e.what}`))),el('h5','Suspected causes'),wlUl(v.suspected.map(s=>el('li',`${s.project}: ${s.cause} (${s.why})`))),
      el('h5','Runbook'),wlUl(v.runbook.map(x=>el('li',x))),el('h5','Remediation'),rem.length?wlUl(rem):el('p','None proposed.','muted small-note'),
      el('h5','Timeline'),wlUl(v.timeline.map(t=>el('li',`${new Date(t.at*1000).toLocaleString()} · ${t.what}`))),
      ...(v.state==='open'?[note,bButton('Close with this follow-up','sm',async()=>{await api('incident_close',{id,follow_up:note.value});show(id)})]:[el('p','Follow-up: '+v.follow_up,'small-note')]))};
  const scan=bButton('Look for incidents','sm',async()=>{await api('incident_scan',{hours:+hours.value||24});wlIncidents(out)});
  const list=await api('incidents_list',{state:'all'});
  out.replaceChildren(el('p','Failures, paused releases and alerts of services that use one another, grouped into one incident. It changes nothing until you approve a remediation.','muted small-note'),
    bField('Hours to look back',hours),' ',scan,list.incidents.length?wlUl(list.incidents.map(i=>{const li=el('li',`${new Date(i.created*1000).toLocaleString()} · ${i.state} · ${i.projects.join(', ')}`);li.append(' ',bButton('Open','sm ghost',()=>show(i.id)));return li})):el('p','None.','muted small-note'),view);
  if(openId)show(openId);
}
const IR_WORDS={waiting:'Waiting for the computer',passed:'Ready',needs_work:'Not ready',failed:'Failed',skipped:'Skipped (older client)'};
async function wlInstall(out){
  const comps=(await api('computers_list').catch(()=>[])).flatMap(g=>g.clients.map(k=>[k.id,`${g.name}: ${k.name||k.label||k.id}`]));
  const who=bSelect(comps,comps[0]?.[0]||''),from=bSelect([['','This hub\'s own setup'],['personal','Starter: personal'],['dev_team','Starter: development team'],['research','Starter: research'],['offline','Starter: offline'],['file','A profile file']],'');
  const file=el('textarea');file.rows=3;file.placeholder='Paste a profile file (aihub-profile JSON)';file.hidden=true;from.onchange=()=>{file.hidden=from.value!=='file'};
  const [offL,off]=bCheck('Offline: nothing may leave the computer',true),res=el('div');
  const args=()=>{const a={computer:who.value};if(from.value==='file')a.text=file.value;else if(from.value)a.starter=from.value;return a};
  const map=bButton('Map it','sm ghost',async()=>{const p=await api('install_check_plan',args());
    const u=el('ul');for(const n of p.needs)u.append(el('li',`${n.found===false?'Missing':n.found?'Found':'Check'}: ${n.kind} ${n.name}`+(n.found===false&&n.fix?` (${n.fix})`:'')+` · ${n.why}`));
    const w=el('ul');for(const x of p.where)w.append(el('li',`${x.scope}, ${x.role}: ${x.agent||x.route} ${x.text}`));
    res.replaceChildren(el('p',`${p.missing} need(s) missing on ${p.computer.hostname||p.computer.label}. ${p.hardware.words||''} ${p.note}`,'small-note'),el('h4','Needs'),u,el('h4','Where the work goes'),w)});
  const go=bButton('Rehearse on that computer','sm',async()=>{const r=await api('install_rehearsal_start',Object.assign(args(),{offline:off.checked}));notice('Asked the computer to rehearse; its answer shows below.');await draw()});
  const list=el('div');
  async function draw(){const rows=await api('install_rehearsals',{computer:who.value}).catch(()=>[]);
    list.replaceChildren(...rows.map(r=>{const d=el('details'),s=el('summary');s.append(pill(IR_WORDS[r.state]||r.state,r.state==='passed'?'success':r.state==='needs_work'||r.state==='failed'?'danger':'neutral'),` ${r.source}, ${r.mode}`);
      d.append(s);const u=el('ul');for(const l of r.result.summary||[])u.append(el('li',l));d.append(u);return d}))}
  who.onchange=run(draw);
  const row=el('div',undefined,'actions');row.append(bField('Computer',who),bField('Setup',from),offL,map,go);
  out.replaceChildren(el('p','Maps what a setup needs on a computer (providers, local folders, secrets by name, plugins, GPU, Docker) and where its work would go. A rehearsal runs on that computer in a blank folder, changes nothing and records every connection that tries to leave it.','muted small-note'),row,file,res,el('h4','Rehearsals'),list);
  await draw();
}

/* ---- recipe flows, the portfolio and the hub assistant (hub 1.157.0; Work Log P2, docs/recipes.md#flows, docs/impact-map.md#links) ---- */
const RF_WORD={person:'waits for a person',approval:'waits for your approval',not_needed:'not needed',later:'comes later'};   // hub 1.276.0
const RF_PILL={person:'info',runs:'success',done:'success',started:'info',failed:'danger',blocked:'danger',skipped:'neutral',approval:'warn',recovery:'warn',not_needed:'neutral',later:'neutral'};
function rfOrder(steps){
  const out=[],done=new Set();let left=[...steps];
  while(left.length){const ready=left.filter(s=>s.after.every(a=>done.has(a)));if(!ready.length)return [...out,...left];
    for(const s of ready){out.push(s);done.add(s.id)}left=left.filter(s=>!done.has(s.id))}
  return out;
}
function rfMilestone(steps,title){
  let n=1;
  while(steps.some(s=>s.id==='milestone-'+n))n++;
  const after=steps.filter(s=>s.when==='success').map(s=>s.id);
  if(!after.length)throw Error('Add a regular work step before a milestone.');
  return {id:'milestone-'+n,title,kind:'approval',after,when:'success',paths:[],size:'small'};
}
function rfGateCandidates(steps){
  return steps.filter(s=>s.kind==='deploy'&&s.when==='success'&&!s.after.some(id=>{
    const parent=steps.find(x=>x.id===id);
    return parent?.kind==='approval'&&parent.when==='success'&&
      (!parent.paths?.length||JSON.stringify(parent.paths)===JSON.stringify(s.paths));
  }));
}
function rfGateDraft(steps,target,limit){
  if(steps.length>=limit)throw Error('This flow is full.');
  if(!rfGateCandidates(steps).includes(target))throw Error('Check the current deployment dependencies.');
  let n=1;
  while(steps.some(s=>s.id==='review-'+n))n++;
  const gate={id:'review-'+n,title:('Review before '+target.title).slice(0,200),kind:'approval',
    after:[...target.after],when:'success',paths:[...(target.paths||[])],size:'small',detail:''};
  return [...steps.map(s=>s===target?{...s,after:[...s.after,gate.id]}:s),gate];
}
function rfForecast(rows,minutes,dollars,history={}){
  const end=new Map(),plan=[],sizes=new Set();
  let count=0,gates=0,serial=0,total=0,missingTime=false,missingCost=false;
  for(const row of rows){
    const parents=row.after.map(k=>end.get(k));
    const start=parents.includes(null)?null:Math.max(0,...parents);
    const active=['runs','failed','recovery'].includes(row.state)&&row.kind!=='approval'&&row.kind!=='person';
    if(row.state==='approval')gates++;
    let duration=0,price=0;
    if(active){
      count++;
      const size=row.size||'small',sample=history[size];
      sizes.add(size);
      duration=minutes>0?minutes:sample?.minutes??null;
      price=dollars!==''?Number(dollars):sample?.dollars??null;
      if(duration===null)missingTime=true;else serial+=duration;
      if(price===null)missingCost=true;else total+=price;
    }
    const finish=start===null||duration===null?null:start+duration;
    end.set(row.id,finish);
    plan.push({row,active,start,finish,price});
  }
  return {count,gates,parallel:missingTime?null:Math.max(0,...end.values()),serial:missingTime?null:serial,
    cost:missingCost?null:total,plan,sizes:[...sizes]};
}
function rfExplain(report,f,history,minutes,cost){
  report.replaceChildren();
  if(!minutes||cost===''){
    report.append(el('p','Project history / last 90 days / up to 100 completed tasks per size. Each estimate needs 5 usable tasks.','muted small-note'));
    for(const size of f.sizes){
      const sample=history?.[size];
      if(!sample)continue;
      const parts=[size==='big'?'Large':'Small'];
      if(!minutes)parts.push(sample.timed+'/'+sample.total+' timed');
      if(cost==='')parts.push(sample.priced+'/'+sample.total+' with reported costs');
      report.append(el('p',parts.join(' / '),'small-note'));
    }
  }
  const lines=el('ol');
  for(const {row,active,start,finish,price} of f.plan){
    const parts=[row.id+' - '+row.words];
    if(row.after.length)parts.push('after '+row.after.join(', '));
    if(active){
      parts.push(finish===null?'time unknown':Number(start.toFixed(2))+' to '+Number(finish.toFixed(2))+' min');
      parts.push(price===null?'cost unknown':typeof fmtMoney==='function'?fmtMoney(price,{min:4,max:4}):'$'+price.toFixed(4));
    }
    lines.append(el('li',parts.join(' / ')));
  }
  const detail=el('details');
  detail.append(el('summary','Step timing and branch decisions'),lines);report.append(detail);
}
function rfPlanner(recipe,project,initial,loadDraft){
  const box=el('details'),goal=document.createElement('textarea'),requests=el('div');
  goal.rows=3;goal.maxLength=4000;goal.placeholder='What should this project achieve, and how will you verify it?';
  const status=el('p','','muted small-note');status.setAttribute('role','status');
  let version=0;
  function render(plans){
    requests.replaceChildren();
    for(const plan of plans){
      const row=el('div',undefined,'row');
      row.append(el('strong',plan.title),pill(plan.status,BOARD_PILL[plan.status]||'neutral'));
      if(plan.note)row.append(el('p',plan.note,'muted small-note'));
      if(plan.steps.length){
        const summary=el('details'),list=el('ol');
        summary.append(el('summary','Review '+plan.steps.length+' steps'));
        for(const step of plan.steps){
          const li=el('li',step.kind==='approval'?'Approval: '+step.title:step.title+' ('+step.size+')');
          if(step.detail)li.append(el('p',step.detail,'small-note'));
          list.append(li);
        }
        summary.append(list,bButton('Load into editor','sm ghost',()=>loadDraft(plan.steps)));
        row.append(summary);
      }
      requests.append(row);
    }
  }
  async function refresh(){
    const seq=++version;
    const updated=await api('recipe_flow_get',{id:recipe.id});
    if(seq!==version||!box.isConnected)return;
    if(updated.project!==project)throw Error('Project changed. Reopen the flow.');
    render(updated.plans||[]);
  }
  const ask=bButton('Request a plan','sm primary',async()=>{
    const text=goal.value.trim();
    if(!text)throw Error('Enter a project goal first.');
    if(!await askYesNo({title:'Send this goal to the board controller?',text:'Planning may use provider credits. No proposed steps will run.',yes:'Send the goal'}))return;
    const task=await api('board_task_add',{project_id:project,kind:'item',plan_only:true,use_tools:false,
      title:'Plan: '+text.replace(/\s+/g,' ').slice(0,175),detail:text});
    status.textContent='Request '+task.id+' saved. Check the board or refresh drafts when planning finishes.';
    if(goal.value.trim()===text)goal.value='';
    try{await refresh()}catch{status.textContent+=' Could not refresh drafts. Refresh without submitting again.'}
  });
  box.append(el('summary','Plan with the controller'),
    el('p','Drafts are shared across recipes in this project. Review the latest five requests here. Loading a draft does not save it or run it.','muted small-note'));
  if(portalMay('board_task_add'))box.append(bField('Project goal',goal),ask);
  box.append(bButton('Refresh drafts','sm ghost',refresh),status,requests);
  if(portalMay('board_task_add'))box.prepareRecovery=async text=>{   // hub 1.226.0: asks with the portal's own question, so it answers later (its caller is a board button, which waits)
    if(goal.value.trim()&&!await askYesNo({title:'Replace the goal you are editing?',text:'This recovery draft takes its place.',yes:'Replace the goal',danger:true}))return;
    goal.value=text;box.open=true;goal.focus();
    status.textContent='Review the draft and check existing board tasks before requesting a plan. Nothing has been sent.';
  };
  render(initial);
  return box;
}
function rfRecovery(run,project){
  if(!run.pinned||run.state!=='failed'||run.project!==project)return '';
  const failed=run.steps.filter(s=>s.state==='failed'&&s.kind==='task'&&s.task_status==='needs_you');
  if(!failed.length)return '';
  const ids=state=>run.steps.filter(s=>s.state===state).map(s=>s.id).join(', ')||'none';
  return [
    'Review run '+run.id+' at revision '+run.revision+'. Diagnose these tasks before proposing fixes.',
    ...failed.map(s=>s.id+' ('+s.task+'): '+String(s.title).replace(/\s+/g,' ').slice(0,60)),
    'Preserve completed steps: '+ids('done')+'.',
    'Leave blocked steps waiting: '+ids('blocked')+'.',
    'Check for existing fixes or queued work first. Propose only missing repair and verification steps, then human review. Never repeat completed or cancelled tasks, approvals or deployments.'
  ].join('\n');
}
async function recipeFlowOpen(r){
  const got=await api('recipe_flow_get',{id:r.id}),d=wlDialog(),body=$('worklog-body');
  $('worklog-title').textContent='Flow: '+r.name;
  let steps=got.steps.map(({lane,...s})=>s),states={},blocked=[];
  const lanes=el('div',undefined,'rf-lanes'),note=el('p','','muted small-note'),runs=el('div',undefined,'rows');note.setAttribute('role','status');
  const report=el('div'),pathsPreview=document.createElement('textarea');
  pathsPreview.rows=2;pathsPreview.placeholder='One changed file per line. Leave blank to match all paths.';
  const cap=bNum(got.max_agents||0,0,got.max_steps),usage=el('p','','muted small-note');
  const countAgents=()=>steps.filter(s=>s.kind!=='approval'&&s.kind!=='person').length;
  function showLimit(){
    const n=countAgents(),limit=Number(cap.value);
    usage.textContent=n+' agent steps including all branches and deploys. '+(limit&&n>limit?'Over limit. Save for editing only.':'Human approvals are free of this limit.');
  }
  cap.required=true;cap.oninput=showLimit;
  const estimates=el('details'),minutes=bNum('',0,100000),cost=bNum('',0,100000);
  minutes.step=cost.step='any';
  estimates.append(el('summary','Step limit and estimates'),el('p','Leave either field blank to use project medians for that estimate. Enter a value to override all agent steps. Times include recorded attempts and exclude queueing, human waits and rollout. Costs use reported amounts only. Costs are estimates only.','muted small-note'),
    bField('Agent step limit per run (0 disables)',cap),usage,bField('Minutes per step',minutes),bField('USD per step',cost));
  const milestone=bInput('','Example: Review the working prototype',200);
  const suggestions=el('div'),milestoneBox=el('details');
  milestoneBox.append(el('summary','Add milestone'),el('p','Wait for all preceding success steps, then pause for your approval. New steps can depend on this milestone.','muted small-note'),
    bField('What will you verify?',milestone),bButton('Add approval milestone','sm ghost',()=>{
      const name=milestone.value.trim();
      if(!name)throw Error('Describe the milestone first.');
      if(steps.length>=got.max_steps)throw Error('This flow is full.');
      steps.push(rfMilestone(steps,name));milestone.value='';draw();
    }));
  milestoneBox.append(suggestions);
  const fail=bSelect([],[],true);fail.setAttribute('aria-label','Steps to fail in the preview');
  function draw(preview=false){
    showLimit();
    if(!preview){states={};note.textContent='';report.replaceChildren()}
    const selected=new Set([...fail.selectedOptions].map(o=>o.value));
    suggestions.replaceChildren();
    for(const target of rfGateCandidates(steps)){
      const why=target.after.length?'After '+target.after.join(', '):'Before any work on this deployment';
      suggestions.append(el('p',why+' / '+(target.paths?.length?'Uses the same changed paths':'All changes'),'muted small-note'),
        bButton('Draft approval before '+target.id,'sm ghost',()=>{
          steps=rfGateDraft(steps,target,got.max_steps);
          draw();note.textContent='Approval added to the draft. Preview the branches, then save to keep it.';
        }));
    }
    const order=rfOrder(steps),lane={};for(const s of order)lane[s.id]=1+Math.max(-1,...s.after.map(a=>lane[a]??0));
    const cols=[];for(const s of order)(cols[lane[s.id]]??=[]).push(s);
    lanes.replaceChildren(...cols.map((col,i)=>{const c=el('div',undefined,'rf-lane');c.append(el('h4',i?`Then (${i})`:'First'));
      for(const s of col){
        const card=el('div',undefined,'rf-step rf-'+s.kind),head=el('div',undefined,'rf-head');
        const kind=bSelect(got.kinds.map(k=>[k,k==='task'?'Task for an agent':k==='person'?'Task for a person':k[0].toUpperCase()+k.slice(1)]),s.kind);kind.setAttribute('aria-label','Who does '+s.id);kind.onchange=()=>{s.kind=kind.value;draw()};
        const id=bInput(s.id,'step id',30);id.onchange=()=>{const old=s.id;s.id=id.value.trim().toLowerCase();for(const x of steps)x.after=x.after.map(a=>a===old?s.id:a);draw()};
        head.append(kind,id);if(states[s.id])head.append(pill(RF_WORD[states[s.id]]||states[s.id].replace('_',' '),RF_PILL[states[s.id]]));
        const title=bInput(s.title,'what this step does',200);title.onchange=()=>{s.title=title.value};
        const detail=document.createElement('textarea');detail.value=s.detail||'';detail.rows=2;detail.placeholder=s.kind==='person'?'More for the person (optional)':'Detail for the agent (optional)';detail.onchange=()=>{s.detail=detail.value};
        const when=bSelect([['success','When the steps before succeed'],['failure','Only if a step before fails (recovery)'],['always','Once the steps before end, however they end']],s.when);when.onchange=()=>{s.when=when.value;draw()};
        const paths=bInput((s.paths||[]).join(', '),'only when these paths change (optional)',400);paths.onchange=()=>{s.paths=paths.value.split(',').map(x=>x.trim()).filter(Boolean)};
        const after=el('div',undefined,'wl-kinds');after.append(el('small','After: ','muted'));
        for(const o of steps.filter(o=>o!==s)){const [l,i]=bCheck(o.id,s.after.includes(o.id));i.onchange=()=>{s.after=i.checked?[...s.after,o.id]:s.after.filter(a=>a!==o.id);draw()};after.append(l)}
        const del=bButton('Remove','sm ghost',()=>{steps=steps.filter(x=>x!==s);for(const x of steps)x.after=x.after.filter(a=>a!==s.id);draw()});
        const size=bSelect([['small','Small task'],['big','Large task']],s.size||'small');
        size.setAttribute('aria-label','Size for '+s.id);
        size.onchange=()=>{s.size=size.value};
        card.append(head,title,detail);
        if(s.kind==='person'&&window.selfRuns){   // hub 1.276.0: who, by when, and what if they are late or can't (static/js/self-runs.js)
          const who=window.selfRuns.person(s,got.people,got.multi,true,v=>Object.assign(s,v));if(s.days===undefined)Object.assign(s,who.get());card.append(...who.nodes,el('p','They get it as a task once the steps before it are done. What they write goes to the next agent as a quote.','muted small-note'));
        }else if(s.kind!=='approval')card.append(size);
        card.append(when,paths,after,del);c.append(card);
      }return c}));
    fail.replaceChildren(...steps.map(s=>new Option(s.id,s.id,false,selected.has(s.id))));
  }
  const clean=()=>steps.map(s=>({id:s.id,kind:s.kind,title:s.title,detail:s.detail||'',after:s.after,when:s.when,paths:s.paths||[],size:s.size||'small',
    ...(s.kind==='person'?{who:s.who||'',who_name:s.who_name||'',days:s.days??3,otherwise:s.otherwise||'stop',tz:s.tz||'',utc_offset:s.utc_offset??null}:{})}));
  const snapshot=()=>JSON.stringify([clean(),cap.value]);
  let saved=snapshot();
  const signature=()=>JSON.stringify([clean(),[...fail.selectedOptions].map(o=>o.value),minutes.value,cost.value,pathsPreview.value]);
  function invalidate(){report.replaceChildren();note.textContent='';states={};for(const node of lanes.querySelectorAll('.rf-head .pill'))node.remove()}
  for(const field of [fail,minutes,cost,lanes,pathsPreview])field.addEventListener('input',invalidate);
  const planner=Array.isArray(got.plans)?rfPlanner(r,got.project,got.plans,async draft=>{
      if(steps.length&&!await askYesNo({title:'Replace the steps in this editor?',text:'Unsaved edits will be lost. The saved flow stays unchanged until you save.',yes:'Replace the steps',danger:true}))return;
      steps=draft.map(s=>({...s,after:[...s.after],paths:[...s.paths]}));
      fail.replaceChildren();draw();
      note.textContent='Draft loaded. Check the instructions and approval steps, then preview before saving.';
    }):null;
  let runVersion=0;
  async function drawRuns(){
    const seq=++runVersion;
    const recent=await api('recipe_flow_runs',{id:r.id,limit:5}).catch(()=>null);
    if(seq!==runVersion)return;
    if(!recent){runs.replaceChildren(el('p','Could not load runs. Refresh to try again.'));return}
    runs.replaceChildren(...recent.map(x=>{const row=el('div',undefined,'row');row.append(pill(x.state,RF_PILL[x.state]||'info'),' ',el('strong','Run from revision '+x.revision),' ',timeEl(x.started),el('br'));
      for(const s of x.steps){row.append(pill(s.id+': '+(RF_WORD[s.state]||s.state.replace('_',' ')),RF_PILL[s.state]||'neutral'),' ');
        if(s.state==='person')row.append(el('small',s.held?'Nobody is asked yet: '+s.held+'.':s.who_label+' has it'+(s.day?', until '+fmtDate(new Date(s.day+'T12:00').getTime()/1000):'')+'. It is under Tasks for people.','muted'),' ');
        if(s.state==='approval')row.append(bButton('Approve '+s.id,'sm primary',async()=>{await api('recipe_flow_approve',{run:x.id,step:s.id});await drawRuns()}),' ')}
      const issues=x.steps.filter(s=>['failed','blocked'].includes(s.state));
      if(issues.length){
        const details=el('details');
        details.append(el('summary','Inspect '+issues.length+' failed or blocked steps'));
        for(const s of issues){
          details.append(el('p',s.id+' / '+s.title+' / '+s.state+(s.task?' / '+s.task+' ('+(s.task_status||'missing')+')':'')));
          if(s.note)details.append(el('p',s.note,'muted small-note'));
        }
        row.append(details);
        const brief=rfRecovery(x,got.project);
        if(brief&&planner?.prepareRecovery)row.append(bButton('Review recovery draft','sm ghost',()=>planner.prepareRecovery(brief)));
      }
      return row}));
  }
  const acts=el('div',undefined,'actions');
  acts.append(bButton('Add a step','sm ghost',()=>{const last=steps[steps.length-1];let n=steps.length+1;while(steps.some(s=>s.id==='step-'+n))n++;
      steps.push({id:'step-'+n,kind:'task',title:'New step',detail:'',after:last?[last.id]:[],when:'success',paths:[]});states={};draw()}),
    bButton('Preview','sm ghost',async()=>{const before=signature();if(!minutes.checkValidity()||!cost.checkValidity())throw Error('Use non-negative numbers for the estimate.');const paths=pathsPreview.value.split('\n').map(x=>x.trim()).filter(Boolean);
      const p=await api('recipe_flow_preview',{id:r.id,steps:clean(),...(paths.length?{changed:paths}:{}),fail:[...fail.selectedOptions].map(o=>o.value)});
      if(before!==signature())return;
      states=Object.fromEntries(p.steps.map(s=>[s.id,s.state]));draw(true);
      const f=rfForecast(p.steps,Number(minutes.value),cost.value,p.history);
      rfExplain(report,f,p.history,Number(minutes.value),cost.value);
      note.textContent=(p.deploys_blocked.length?`Deploy steps that stay blocked: ${p.deploys_blocked.join(', ')}. `:p.deploys_run.length?`Deploy steps that run: ${p.deploys_run.join(', ')}. `:'')+p.sends_nothing+' '+f.count+' agent steps, '+f.gates+' approvals. '+
        (f.parallel===null?'Duration unknown. ':Number(f.parallel.toFixed(2))+' min parallel / '+Number(f.serial.toFixed(2))+' min sequential. ')+
        (f.cost===null?'Cost unknown.':'Estimated $'+f.cost.toFixed(4)+'.')}),

    bButton('Save the flow','sm primary',async()=>{if(!cap.checkValidity())throw Error('Enter a whole step limit from 0 to '+got.max_steps+'.');const sent=snapshot();const g=await api('recipe_flow_set',{id:r.id,steps:clean(),max_agents:Number(cap.value)});if(sent!==snapshot()){saved=null;notice('Earlier version saved. Save your newer edits before running.');return}cap.value=g.max_agents||0;steps=g.steps.map(({lane,...s})=>s);saved=snapshot();draw();notice('Flow saved')}),
    bButton('Run it now','sm ghost',async()=>{if(saved!==snapshot())throw Error('Save the edited flow before running it.');if(Number(cap.value)&&countAgents()>Number(cap.value))throw Error('Over the saved agent step limit. Edit the flow or its limit.');await api('recipe_flow_run',{id:r.id});await drawRuns();notice('Flow run started on the board')}));
  body.replaceChildren(el('p','Steps run as board tasks in the recipe\'s project. Steps in the same column run side by side. A failed step blocks every step after it, deploys included, and starts its recovery steps. Approval steps wait for you. A task for a person waits for them.','muted small-note'),
    ...(planner?[planner]:[]),
    lanes,milestoneBox,estimates,bField('Changed paths for preview',pathsPreview),bField('Steps to fail in the preview (a failed branch)',fail),acts,note,report,...(typeof flowStartsPart==='function'?[flowStartsPart(r,()=>saved===snapshot())]:[]),el('h3','Runs'),bButton('Refresh runs','sm ghost',drawRuns),runs);
  draw();openDialog(d);await drawRuns();
}
async function wlAsk(box){   // the hub assistant: answers from the hub's records with links; an action is only a preview until you press it
  const q=bInput('','Ask the hub, like "what needs attention today" or "who changed src/app.py in my-project"',500),out=el('div');out.setAttribute('aria-live','polite');
  const ask=bButton('Ask','sm',async()=>{const a=await api('hub_assistant_ask',{question:q.value});
    const p=el('p',a.answer),ev=el('div',undefined,'wl-kinds');
    for(const e of a.evidence){if(e.kind==='task'){const b=el('button',e.label,'link-button');b.type='button';b.onclick=run(()=>workLogTask(e.ref));ev.append(b)}else ev.append(el('small',e.label,'muted'))}
    out.replaceChildren(p,ev);
    if(a.proposed)out.append(bButton(a.proposed.does,'sm primary',async()=>{await api(a.proposed.op,a.proposed.args);notice('Done');out.replaceChildren(el('p','Done: '+a.proposed.does,'small-note'))}));
  });
  q.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();ask.click()}};
  const row=el('div',undefined,'actions');row.append(q,ask);box.append(row,out);
  if(typeof askHubOpen==='function'&&askHubOpen.may()){const b=bButton('Ask a real question instead','link-button',async()=>askHubOpen(q.value));b.title='Talk, Ask the hub: finds what the hub holds about it, and an agent can write the answer';box.append(b)}   // hub 1.252.0
}
function wlPortfolio(list,projectId){   // impact links and the portfolio
  return [wlTool('Projects','Portfolio',false,'',async opsOut=>{const p=await api('impact_portfolio');
      opsOut.replaceChildren(...list(`${p.open_items} open item${p.open_items===1?'':'s'} across projects`,p.projects.map(x=>`${x.name}: ${x.defects.length} defect${x.defects.length===1?'':'s'}, ${x.requirements.length} requirement${x.requirements.length===1?'':'s'}, ${x.releases.length} release${x.releases.length===1?'':'s'}`+
        (x.failed_checks?`, ${x.failed_checks} failed check${x.failed_checks===1?'':'s'}`:'')+(x.flags.length?`, ${x.flags.length} impact flag${x.flags.length===1?'':'s'}`:'')+(x.reaches.length?`; reaches ${x.reaches.join(', ')}`:''))))}),
    wlTool('Projects','Impact items',true,'',async opsOut=>{const pid=projectId();const items=await api('impact_items',{project_id:pid,state:'all'});
      const kind=bSelect([['requirement','Requirement'],['decision','Decision'],['defect','Defect'],['release','Release'],['note','Note']],'defect'),title=bInput('','title',200),paths=bInput('','files or patterns, comma separated',600),revs=bInput('','revisions, comma separated',200);
      const rows=items.map(x=>{const r=el('div',undefined,'row');r.append(pill(x.kind,x.kind==='defect'?'danger':'info'),' ',x.title+' ',el('small',x.state,'muted'),' ',bButton('Trace','sm ghost',async()=>{const t=await api('impact_trace',{id:x.id});
        opsOut.replaceChildren(el('h4',t.title),...list('Responsible changes',t.changes.map(ch=>`Revision ${ch.revision}: ${ch.summary}`+(ch.checks.length?` (checks: ${ch.checks.map(k=>k.name+' '+k.state).join(', ')})`:''))),
          ...list('Projects it reaches',t.affected.map(a=>`${a.name}: ${a.how.join('; ')}`)),...list('Linked items',t.linked.map(l=>`${l.kind}: ${l.title} (${l.state})`)),...list('Board tasks',t.board_tasks.map(b=>`${b.title}: ${b.outcome}`)))}));return r});
      opsOut.replaceChildren(el('h4','Impact items'),...rows,bField('Kind',kind),bField('Title',title),bField('Files',paths),bField('Responsible revisions',revs),
        bButton('Add the item','sm primary',async()=>{await api('impact_item_set',{project_id:pid,kind:kind.value,title:title.value,paths:paths.value.split(',').map(x=>x.trim()).filter(Boolean),
          revisions:revs.value.split(',').map(x=>parseInt(x,10)).filter(n=>n>0)});notice('Added');}))})];
}
