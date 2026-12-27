/* Agents now: what each agent on each computer is doing (working, asking, stopped), on which task and what it last did, from agent_status_list.
   Two places: a compact panel on the Projects front page (up to 6 rows, then "+N more") and the full list on Connect devices.
   Both show live sessions only: a stopped one leaves a minute after it stopped (its next prompt brings it back), a stale one after
   two hours, so the panel stays small however many sessions have run. Rows are kept by key and updated in place, so a state change
   only recolours its dot; a new row fades in once, a leaving row fades out. Refreshes every 20 s while one of the two views is
   showing and the tab is visible. A session whose save at the end of the turn failed stays listed, first, until a later save works (hub 1.230.0).
   Both looks load this script. */
const NOW_STATES={working:['Working','success'],asking:['Needs you','warn'],stopped:['Stopped','neutral']};
const NOW_NAMES={claude:'Claude',codex:'Codex',opencode:'OpenCode',gemini:'Gemini',copilot:'Copilot',qwen:'Qwen',crush:'Crush',amp:'Amp',pi:'Pi','codex-cloud':'Codex Cloud','claude-cloud':'Claude Code in the cloud'};
const NOW_ORDER={asking:0,working:1,stopped:2};   // what needs you first, then what is running
const NOW_STOPPED_FOR=60,NOW_STALE_FOR=7200,NOW_FRONT=6;   // seconds a stopped / stale row stays listed; rows on the front page
const nowPanels={};
function nowPanel(id,where,compact){
  if(nowPanels[id])return nowPanels[id];
  const box=el('article',undefined,'panel now-panel'+(compact?' now-compact':''));box.id=id;box.hidden=true;box.setAttribute('aria-label','Agents now');
  const head=el('div',undefined,'panel-heading'),title=el('div');
  title.append(el('h2','Agents now'),el('p','','muted now-summary'));
  head.append(title);
  if(compact){const all=el('button','All agents','sm ghost');all.type='button';all.onclick=()=>$('connections-tab').click();head.append(all)}
  const list=el('div',undefined,'now-list');list.setAttribute('role','list');
  box.append(head,list);where(box);
  return nowPanels[id]={box,list,rows:new Map(),shown:false,last:[],timer:0};
}
const nowUnsaved=r=>/^Save failed/.test(r.save_problem||'');   // hub 1.230.0: the save at the end of its turn did not work, and none has since
function nowLabel(r){if(r.state==='stopped'&&nowUnsaved(r))return ['Not saved','danger'];const s=NOW_STATES[r.state]||[r.state,'neutral'];return r.stale?[s[0]+' · no news','neutral']:s}
function nowRow(){
  const row=el('div',undefined,'now-row');row.setAttribute('role','listitem');
  const dot=el('span',undefined,'now-dot'),main=el('div',undefined,'now-main'),top=el('div',undefined,'now-top'),task=el('p','','now-task'),side=el('div',undefined,'now-side');
  const done=el('p','','now-task now-result');done.hidden=true;   // hub 1.61.0: what it last did (its result), from client aihub-1.27.0
  const unsaved=el('p','','now-task now-unsaved');unsaved.hidden=true;   // hub 1.230.0: what went wrong with the save at the end of its turn
  dot.setAttribute('aria-hidden','true');
  main.append(top,task,done,unsaved);row.append(dot,main,side);
  return row;
}
function nowPaint(row,r){
  const [text,kind]=nowLabel(r),was=row.dataset.state,state=r.stale?'stale':r.state==='stopped'&&nowUnsaved(r)?'unsaved':r.state;
  row.dataset.state=state;row.classList.remove('is-working','is-asking','is-stopped','is-stale','is-unsaved');row.classList.add('is-'+state);
  const [dot,main,side]=row.children,[top,task,done,unsaved]=main.children;
  dot.title=text;
  const where=r.project_name||r.folder||'';
  top.replaceChildren(el('strong',NOW_NAMES[r.agent]||r.agent,'now-agent'),el('span',(r.person?r.person+' · ':'')+'Key: '+r.client_label,'muted now-client'));
  if(r.locks)top.append(el('span',r.locks===1?'holds 1 lock':`holds ${r.locks} locks`,'muted now-client now-locks'));   // hub 1.30.0
  if(r.intents)top.append(el('span',r.intents===1?'1 open intent':`${r.intents} open intents`,'muted now-client now-intents'));   // hub 1.31.0: what it said it is about to change
  if(where){
    const p=r.project&&r.project_name?el('button',where,'now-project link-button'):el('span',where,'now-project');
    if(p.tagName==='BUTTON'){p.type='button';p.title='Open '+where;p.onclick=run(()=>openProject(r.project))}
    top.append(p);
  }
  task.textContent=r.task||'No prompt reported yet.';task.title=r.task||'';
  done.textContent=r.result?'Last done: '+r.result:'';done.title=r.result||'';done.hidden=!r.result;
  unsaved.textContent=r.save_problem?r.save_problem.replace(/[.\s]+$/,'')+(nowUnsaved(r)?'. The work is still in the folder on that computer, which tries again by itself.':''):'';unsaved.title=unsaved.textContent;unsaved.hidden=!r.save_problem;
  const held=side.contains(document.activeElement)?document.activeElement:null,at=held?held.textContent:'';side.replaceChildren(pill(text,kind),timeEl(r.updated),...nowActions(r));
  if(at)(side.contains(held)?held:[...side.querySelectorAll('button')].find(b=>b.textContent===at))?.focus({preventScroll:true});   // hub 1.251.0: a refresh leaves the keyboard on the button it was on
  if(was&&was!==state&&motionOK()){row.classList.remove('now-changed');void row.offsetWidth;row.classList.add('now-changed')}   // one soft flash on a real change
}
/* hub 1.251.0: what a person can press on a row. Each entry is a function (row) that gives a button, or null when it does not apply to that row.
   Another script adds its own with NOW_ACTIONS.push(fn), or unshift(fn) for what comes first; a function that fails leaves the row as it is. */
const NOW_ACTIONS=[r=>nowTask(r),r=>nowReply(r)];
function nowActions(r){const out=[];for(const f of NOW_ACTIONS){try{const b=f(r);if(b)out.push(b)}catch(e){}}return out}
/* hub 1.323.0: work the board has out is listed too (board: its task). Its button opens that task, where it can be watched, steered and answered. */
function nowTask(r){
  if(!r.board||typeof boardOpen!=='function'||(typeof portalMay==='function'&&!portalMay('board_task_get')))return null;
  const b=el('button','Open the task','sm ghost');b.type='button';b.setAttribute('aria-label','Open the task: '+(r.task||NOW_NAMES[r.agent]||r.agent));
  b.onclick=run(()=>boardOpen(r.board),true);return b;
}
/* hub 1.241.0: write back to an agent about what it last did, as a conversation (static/js/talk.js). Its session on that computer's screen is not
   touched: the conversation is a new one, and begins with that result quoted. Not for another person's agent, whose computers take no work from you. */
function nowReply(r){
  const there=nowSes(r);if(there)return there;
  if(!r.result||r.board||r.person||typeof talkNew!=='function'||(typeof portalMay==='function'&&!portalMay('talk_send')))return null;
  const b=el('button','Reply','sm ghost now-reply');b.type='button';b.setAttribute('aria-label','Reply to '+(NOW_NAMES[r.agent]||r.agent)+' about what it last did');
  b.onclick=()=>nowTalk(r);return b;
}
/* hub 1.337.0: the conversation itself, in Talk (static/js/talk-sessions.js): what was said, the files it saved, and a reply that goes on in it where that can be; the page there says when it cannot. */
function nowSes(r){
  if(!r.conversation||r.board||r.person||!window.talkSes||typeof talkOpen!=='function'||(typeof portalMay==='function'&&!portalMay('session_get')))return null;
  const b=el('button','Reply','sm ghost now-reply');b.type='button';b.setAttribute('aria-label','Read and reply to the conversation of '+(NOW_NAMES[r.agent]||r.agent)+(r.task?': '+r.task:''));
  b.onclick=()=>{view('talk');talkOpen(r.conversation)};return b;
}
function nowTalk(r){
  const text=String(r.result||'').replace(/\s+/g,' ').trim(),chars=[...text];
  talkNew({about:{client:r.client,agent:r.agent,session:r.session},note:'About what '+(NOW_NAMES[r.agent]||r.agent)+' last did on '+(r.computer_name||r.client_label)+': '+(chars.length>220?chars.slice(0,220).join('')+String.fromCodePoint(8230):text)});
}
function nowGroups(rows){
  const groups=new Map();
  for(const r of rows){const k=r.computer||'key:'+r.client;if(!groups.has(k))groups.set(k,{name:r.computer_name||r.client_label,rows:[]});groups.get(k).rows.push(r)}
  return [...groups.values()];
}
const nowKey=r=>[r.client,r.agent,r.session].join('|');
function nowLive(rows,now){return rows.filter(r=>nowUnsaved(r)||now-r.updated<(r.state==='stopped'?NOW_STOPPED_FOR:r.stale?NOW_STALE_FOR:Infinity))}
function nowSummary(p,live){
  const busy=live.filter(r=>!r.stale&&r.state==='working').length,asking=live.filter(r=>!r.stale&&r.state==='asking').length,unsaved=live.filter(nowUnsaved).length;
  const quiet=live.filter(r=>r.stale&&r.state!=='stopped'&&!nowUnsaved(r)).length;   // 1.307.0: the rows below that say "no news"
  p.box.querySelector('.now-summary').textContent=busy||asking||unsaved||quiet?[unsaved?unsaved+(unsaved===1?' save failed':' saves failed'):'',busy?busy+' working':'',asking?asking+' waiting for you':'',quiet?quiet+' without news':''].filter(Boolean).join(' · '):'No agent reports work right now.';
}
// When the next stopped row is due to leave: fade the rows that are due, then redraw from the same answer (no extra request).
function nowSchedule(p,live,compact,now){
  clearTimeout(p.timer);
  const due=live.filter(r=>r.state==='stopped'&&!nowUnsaved(r)).map(r=>r.updated+NOW_STOPPED_FOR-now);
  if(!due.length)return;
  p.timer=setTimeout(()=>{
    const t=Date.now()/1000,leaving=live.filter(r=>r.state==='stopped'&&!nowUnsaved(r)&&t-r.updated>=NOW_STOPPED_FOR-0.2).map(r=>p.rows.get(nowKey(r))).filter(Boolean);
    const fades=leaving.map(row=>anim(row,[{opacity:1},{opacity:0}],{duration:150,fill:'forwards'})).filter(Boolean);
    Promise.all(fades.map(a=>a.finished.catch(()=>{}))).then(()=>nowRender(p,p.last,compact));
  },Math.max(0,Math.min(...due))*1000+50);
}
function nowRender(p,rows,compact){
  p.last=rows;
  const now=Date.now()/1000;
  const live=nowLive([...rows].sort((a,b)=>nowUnsaved(b)-nowUnsaved(a)||(a.stale?3:NOW_ORDER[a.state]??2)-(b.stale?3:NOW_ORDER[b.state]??2)||b.updated-a.updated),now);
  const shown=compact?live.slice(0,NOW_FRONT):live;
  nowSummary(p,live);
  p.box.hidden=compact&&!rows.length;   // the front page stays quiet until an agent has ever reported; then it is one line when idle
  const keep=new Map(),nodes=[];
  for(const g of nowGroups(shown)){
    const h=el('div',undefined,'now-computer');h.append(icon('device','now-ico'),el('span',g.name));nodes.push(h);
    for(const r of g.rows){
      const key=nowKey(r),fresh=!p.rows.has(key),row=p.rows.get(key)||nowRow();
      row.getAnimations?.().forEach(a=>a.cancel());   // a row that was fading out but came back
      nowPaint(row,r);keep.set(key,row);nodes.push(row);
      if(fresh&&p.shown)anim(row,[{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:220});
    }
  }
  if(compact&&live.length>shown.length){const more=el('button','+'+(live.length-shown.length)+' more','sm ghost now-more');more.type='button';more.onclick=()=>$('connections-tab').click();nodes.push(more)}
  if(!shown.length&&!compact)nodes.push(el('p',rows.length?'No agent is active. A finished session leaves this list a minute after it stops.':'No agent has reported yet. Agents in hub projects report here once their computer has client aihub-1.14 and has run: aihub.py install claude (or codex, opencode).','muted now-empty'));
  p.list.replaceChildren(...nodes);p.list.hidden=!nodes.length;p.rows=keep;
  nowSchedule(p,live,compact,now);
  if(!p.shown&&!p.box.hidden){p.shown=true;anim(p.box,[{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:260})}
}
let nowBusy=false;
async function agentsNow(){
  if(nowBusy||document.hidden)return;
  const front=currentView===($('home-view')?'home':'projects')&&!(window.AIHubWidgets&&AIHubWidgets.off('agents-now')),devices=currentView==='connections';   // 1.92.0: a person may take it off Projects (static/js/widgets.js)
  if(!front&&!devices)return;
  nowBusy=true;
  const panels=[];   // 1.231.0: the ones on screen, made first so a read that fails can say so in them
  try{
    const w=typeof portalWho==='function'?await portalWho():null;
    if(typeof portalMay==='function'&&!portalMay('agent_status_list',w))return;
    if(front)panels.push([nowPanel('now-front',b=>(window.AIHubWidgets&&AIHubWidgets.place('agents-now',b))||$('toggle-archived').parentNode.before(b),true),true]);
    if(devices)panels.push([nowPanel('now-devices',b=>$('computers-panel').after(b),false),false]);
    const rows=await api('agent_status_list');
    for(const [p,compact] of panels){if(typeof panelNote==='function')panelNote(p.box,null);nowRender(p,rows,compact)}
  }catch(e){for(const [p] of panels)panelNote(p.box,e,'the agents',agentsNow)}   // an older hub has no agent_status_list: nothing shows (panelQuiet)
  finally{nowBusy=false}
}
setInterval(agentsNow,20000);
document.addEventListener('visibilitychange',agentsNow);
new MutationObserver(()=>agentsNow()).observe(document.body,{attributes:true,attributeFilter:['data-view']});
if(window.AIHubWidgets?.watch)AIHubWidgets.watch(()=>{if(!$('now-front'))agentsNow()});   // 1.285.0: put on Home just now: read at once
addEventListener('load',()=>setTimeout(agentsNow,300));   // the portal opens on Projects without calling view()
