// node portal_tests/portal_nav_test.js (hub_tests/portal_nav_cases.py runs it)
// Hub 1.231.0, the portal's own scripts against the small page of smalls_env.js:
// N6 a slow save, import or backup never pulls you back to the page it started on; N7 a read a timer makes gives up after 20 seconds, so
// the next one asks again, and a change is never cut off; Q-07 a panel that cannot be read says so with a Retry and keeps what it shows, and
// is quiet for an older hub, a role, offline and signed out; Q-15 a second press of a button while the first runs does nothing.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {page,STATIC}=require('./smalls_env.js');
const read=f=>fs.readFileSync(path.join(STATIC,f),'utf8');
const settle=async()=>{for(let i=0;i<120;i++)await Promise.resolve()};
let finished=false;
process.on('exit',()=>{if(!finished){console.error('The test stopped before its end: something it waited for never came.');process.exitCode=1}});
const cut=(src,a,b)=>{const i=src.indexOf(a),j=src.indexOf(b,i);assert(i>=0&&j>i,'found: '+a);return src.slice(i,j)};
const Aborts={AbortSignal:undefined,AbortController:class{constructor(){const s=this.signal={aborted:false,on:[]};s.fire=()=>{s.aborted=true;for(const f of s.on)f()}}abort(){this.signal.fire()}}};
const say=[];

/* ---- N6: loading apart from showing ---- */
async function stayPut(){
  const make=(more='')=>{
    const p=page({globals:{Option:function(t,v){return {text:t,value:v}}}});
    p.run(`var currentView='memories',views=[],calls=[],held=[],memoryList=[1],skillList=[1],skillTagList=[],projects=[1],latestClient='',connDetails=new Map(),statusSeq=0,memoryStaleDays=0;
      function view(n){currentView=n;views.push(n)}
      function api(op,a){calls.push(op);return new Promise(y=>held.push([op,y]))}
      function free(op,v){for(const h of held.filter(h=>h[0]===op)){held.splice(held.indexOf(h),1);h[1](v)}}
      function staleOption(){}function fillScopeSelects(){}function renderMemories(){}function renderMemorySummary(){}async function memoryTidyRefresh(){}function skelCards(){return []}
      function renderSkillTags(){}function renderSkills(){}async function renderSkillSubs(){}${more}`);
    return p;
  };
  // memories
  let p=make();p.run(cut(read('js/memories.js'),'async function memories(){','// "Not touched lately" in the scope menu'));
  p.run(`var saved=(async()=>{await api('memory_save');await memoriesAgain()})();view('board');free('memory_save',{})`);await settle();
  assert.deepEqual([...p.env.views],['board'],'a slow save does not pull the page back to Memories');assert(p.env.calls.includes('memory_catalog'),'its list is read again all the same');
  p.run("free('memory_catalog',[2,3]);free('memory_settings',{stale_days:1})");await settle();assert.equal(p.env.memoryList.length,2);assert.equal(p.env.currentView,'board');
  p.run('memories()');assert.equal(p.env.currentView,'memories','the way in still shows it');
  // skills
  p=make();p.run(cut(read('js/skills.js'),'async function skills(){','{\n  const s=document.createElement'));
  p.run("currentView='skills';(async()=>{await api('skill_import_git');await skillsAgain()})();view('home');free('skill_import_git',{})");await settle();
  assert.deepEqual([...p.env.views],['home']);p.run('skills()');assert.equal(p.env.currentView,'skills');
  // Connect devices and Status: read again only while on screen
  p=make();p.run(cut(read('js/connections.js'),'async function connections(){','async function connectionsLoad(){')+'async function connectionsLoad(){loads.push("connections")}var loads=[];');
  p.run("currentView='connections';(async()=>{await api('tokens_revoke');await connectionsAgain()})();view('board');free('tokens_revoke',{})");await settle();
  assert.deepEqual([...p.env.views],['board']);assert.deepEqual([...p.env.loads],[]);
  p.run("connections()");await p.run('connectionsAgain()');assert.deepEqual([...p.env.loads],['connections','connections']);
  p=make();p.run(cut(read('js/status.js'),'async function statusPage(){','async function statusLoad(){')+'async function statusLoad(){loads.push("status")}var loads=[];');
  p.run("currentView='status';(async()=>{await api('backup_now');await statusAgain()})();view('home');free('backup_now',{})");await settle();
  assert.deepEqual([...p.env.views],['home']);assert.deepEqual([...p.env.loads],[]);p.run('statusPage()');assert.equal(p.env.currentView,'status');
  // No write in the portal ends in one of the four ways in: they are for going there.
  for(const f of ['memories.js','memory-keep.js','memory-tidy.js','memory-history.js','connections.js','skills.js','status.js','signin.js','files.js'])
    assert(!/await (memories|connections|skills|statusPage)\(\)/.test(read('js/'+f)),f+' reloads without going there');
  say.push('a slow save stays where you are');
}

/* ---- base.js with a network the test holds ---- */
function based(){
  const p=page({globals:{matchMedia:()=>({matches:false,addEventListener(){}}),...Aborts,Symbol,Error,TypeError,URL,encodeURIComponent}});
  const box=p.make('div');box.id='notice';const icons=p.make('template');icons.id='icons';icons.content={querySelector:()=>null};p.main.append(box);p.body.append(icons);
  delete p.env.el;delete p.env.$;delete p.env.run;
  p.run(`var net={calls:[],signals:{}};function fetch(url,o){const q=JSON.parse(o.body);net.calls.push(q.op);net.signals[q.op]=o.signal;
    return new Promise((y,n)=>{if(o.signal)o.signal.on.push(()=>{const e=new Error('The operation was aborted.');e.name='AbortError';n(e)});net.answer=v=>y({ok:true,status:200,json:()=>Promise.resolve(v)})})}
    var currentView='board';`);
  p.load('js/reauth.js');p.load('js/base.js');
  return {...p,box,toasts:()=>box.children.filter(t=>!t.removed).map(t=>t.querySelector('.toast-text').textContent)};
}

/* ---- N7: a read that never answers ---- */
async function deadlines(){
  const p=based();
  p.run(`var busy=false,errors=[];async function tick(){if(busy)return;busy=true;try{await api('board_list')}catch(e){errors.push([e.name,e.message])}finally{busy=false}}tick()`);await settle();
  p.run('tick()');await settle();assert.equal(p.env.net.calls.length,1,'one at a time');
  await p.advance(19000);p.run('tick()');await settle();assert.equal(p.env.net.calls.length,1);
  await p.advance(1500);assert.equal(JSON.stringify(p.env.errors),JSON.stringify([['TimeoutError','The hub has not answered for 20 seconds.']]));
  p.run('tick()');await settle();assert.equal(p.env.net.calls.length,2,'after the deadline the next tick asks again');
  // a change is never cut off, and neither is a read that is not on the list
  p.run("api('checkpoint').catch(()=>{});api('get_project').catch(()=>{})");await settle();
  assert.equal(p.env.net.signals.checkpoint,undefined);assert.equal(p.env.net.signals.get_project,undefined);
  // the answer that starts and never ends counts too
  p.run(`fetch=(u,o)=>Promise.resolve({ok:true,status:200,json:()=>new Promise((y,n)=>o.signal.on.push(()=>{const e=new Error('x');e.name='AbortError';n(e)}))});var late=null;api('routines_list').catch(e=>{late=e})`);
  await p.advance(20500);assert.equal(p.env.late.name,'TimeoutError');
  say.push('a read that never answers is given up after 20 s, a change never');
}

/* ---- Q-15: one press at a time ---- */
async function onePress(){
  const p=based(),b=p.make('button'),b2=p.make('button');p.main.append(b,b2);p.env.b=b;
  p.run(`var done=[],n=0,free=[];var press=run(async()=>{n++;await new Promise((y,x)=>free.push([y,x]));done.push(n)})`);
  const ev=t=>({currentTarget:t,preventDefault(){}});
  p.env.press(ev(b));p.env.press(ev(b));p.env.press(ev(b));await settle();assert.equal(p.env.n,1,'three presses, one call');
  p.env.press(ev(b2));await settle();assert.equal(p.env.n,2,'another button is not held back');
  p.env.free[0][1](new Error('Refused.'));await settle();assert.deepEqual(p.toasts(),['Refused.']);
  p.env.press(ev(b));await settle();assert.equal(p.env.n,3,'a refusal frees the button');
  p.env.free[2][0]();await settle();p.env.press(ev(b));await settle();assert.equal(p.env.n,4);
  // a form sent twice: the button that sent it, or the form when there is none
  const form=p.make('form');p.env.press({submitter:b2,currentTarget:form,preventDefault(){}});await settle();assert.equal(p.env.n,4,'the same button through its form');
  p.env.press(ev(form));p.env.press(ev(form));await settle();assert.equal(p.env.n,5);
  // a choice or a tick is never held back, nor a call with no event
  const box=p.make('input');p.env.press(ev(box));p.env.press(ev(box));p.env.press();p.env.press();await settle();assert.equal(p.env.n,9);
  // a way in: pressed, gone somewhere else, pressed again
  p.run(`var went=[],go=run(async()=>{currentView='memories';went.push(currentView);await new Promise(()=>{})}),card=run(async()=>{went.push('card');await new Promise(()=>{})},true)`);
  const tab=p.make('button');p.env.go(ev(tab));p.env.go(ev(tab));assert.equal(p.env.went.length,1);p.run("currentView='board'");p.env.go(ev(tab));assert.equal(p.env.went.length,2,'back to Memories while its first load still runs');
  p.env.card(ev(tab));p.env.card(ev(tab));assert.equal(p.env.went.length,4,'the last card pressed wins');
  // after a minute with no answer the button works again
  p.setNow(p.now()+61000);p.env.go(ev(tab));assert.equal(p.env.went.length,5);
  say.push('a second press of a running button does nothing');
}

/* ---- Q-07: panels that cannot be read ---- */
const PANELS=[
  {file:'js/agents-now.js',view:'connections',op:'agent_status_list',go:'agentsNow()',box:'now-devices',name:'the agents',ok:[],ids:{'computers-panel':'article','toggle-archived':'button'}},
  {file:'js/task-inbox.js',view:'connections',op:'task_inbox_list',go:'inboxRefresh(true)',box:'task-inbox',name:'the task inbox',ok:[],pre:"answers.routing_get={receivers:[],rules:[],options:{},agents:[]};",ids:{'prompt-handoffs':'article'}},
  {file:'js/routines.js',view:'connections',op:'routines_list',go:'routinesRefresh(true)',box:'routines',name:'the routines',ok:{routines:[]},ids:{'prompt-handoffs':'article'}},
  {file:'js/prompt-handoffs.js',view:'connections',op:'prompt_handoffs_list',go:'promptRefresh(true)',box:'prompt-handoffs',name:'the quick tasks',ok:[]},
  {file:'js/offsite.js',view:'status',op:'offsite_get',go:'offsiteRefresh(true)',box:'offsite',name:'the off-disk copies',ok:{targets:[],enabled:false,plan:{}},pre:'answers.backup_full_get={backups:[]};'},
  {file:'js/approvals-widget.js',view:'home',op:'approvals_inbox',go:'approvalsWidgetLoad()',box:'approvals-widget',name:'what waits for your yes',ok:{waiting:[],count:0},pre:'function approvalsRow(){}',ids:{'toggle-archived':'button','home-view':'section'}},
];
async function silentPanels(){
  const helpers=read('js/helpers.js')+'\0end';
  for(const spec of PANELS){
    const p=page({globals:{Error,TypeError,MutationObserver:class{observe(){}}}});
    const plain=p.document.createElement;p.document.createElement=t=>{const n=plain(t);if(!('parentElement' in n))Object.defineProperty(n,'parentElement',{get:()=>n.parentNode});if(t==='select')Object.defineProperty(n,'options',{get:()=>n.children});return n};
    p.env.el=(t,x,c)=>{const n=p.document.createElement(t);if(x!==undefined)n.textContent=x;if(c)n.className=c;return n};
    p.env.Option=function(t,v){const o=p.make('option');o.textContent=t;o.value=v;return o};
    for(const id of ['connections-view','status-view',...Object.keys(spec.ids||{})]){const n=p.make((spec.ids||{})[id]||'section');n.id=id;const w=p.make('div');w.append(n);p.main.append(w)}
    p.run(`var currentView='nowhere',answers={},calls=[],projects=[];async function api(op,a){calls.push(op);const v=answers[op];if(v instanceof Error)throw v;return v===undefined?[]:v}
      function fold(){}function pill(t){return el('span',t)}function emptyState(a,t){return el('p',t)}function timeEl(){return el('time')}function ago(){return ''}function anim(){return null}function motionOK(){return false}function busyHandler(b,f){return run(f)}
      async function portalWho(){return {hub_account:true}}function openProject(){}function fmtBytes(){return ''}window.__AIHUB_BUNDLED=true;${spec.pre||''}`);
    p.run(cut(helpers,'/* ---- A list the hub sends','/* ---- Long lists')+cut(helpers,'/* ---- A panel that could not be read','\0end'));
    p.load(spec.file);await settle();
    p.run(`currentView='${spec.view}'`);
    const go=async()=>{await p.run(spec.go);await settle()},box=()=>p.document.getElementById(spec.box),note=()=>box()&&box().children.find(n=>n.className==='panel-note');
    const fail=m=>{p.env.answers[spec.op]=p.run(`new Error(${JSON.stringify(m)})`)};
    // an older hub, or a role that may not read it: no word
    for(const quiet of ['Unknown operation','Not allowed for a people admin: ask an owner (Settings, People, Admins)',"Only the hub's own account does this"]){fail(quiet);await go();assert(!note()&&(!box()||box().hidden),spec.file+' is quiet: '+quiet)}
    // a real failure on the first read: the heading and one line with Retry
    fail('Database busy; retry shortly');await go();
    assert(note(),spec.file+' says so');assert.equal(box().hidden,false);assert(box().classList.contains('panel-unread'));
    assert.equal(p.text(note()),`Couldn't load ${spec.name}: Database busy; retry shortly. Retry`);assert.equal(note().getAttribute('role'),'status');
    const same=note();await go();assert.equal(note(),same,'the same line stays, so it is said once');
    // offline or signed out: the banner says it, so this does not
    p.run('var ofb={down:true}');await go();assert(!note(),spec.file+' is quiet while offline');p.run('ofb.down=false;var reauth={out:true}');await go();assert(!note(),spec.file+' is quiet while signed out');p.run('reauth.out=false');
    // Retry reads it again; once it was read the note goes
    await go();p.env.answers[spec.op]=spec.ok;p.env.calls.length=0;
    await note().children[1].onclick();await settle();
    assert(p.env.calls.includes(spec.op));assert(!note(),spec.file+': gone once it was read');assert(!box().classList.contains('panel-unread'));
    // read before, failing now: what it shows stays, with the note over it
    const had=box().children.length,hidden=box().hidden;fail('Request failed (500)');await go();
    if(!hidden){assert.equal(box().children.length,had+1,spec.file+' keeps what it shows');assert(!box().classList.contains('panel-unread'))}
    assert.match(p.text(note()),/^Couldn't load .*: Request failed \(500\)\. Retry$/);
  }
  // The Board's own parts and Lessons use the same note, and none of them empties itself or goes away on a failed read any more.
  const board=read('js/board.js'),lessons=read('js/lessons.js');
  for(const name of ['the sub agents','the board settings','the agents\\\' results','the finished tasks'])assert(board.includes(`failed,'${name}'`),'board.js: '+name);
  assert(lessons.includes("failed,'the lessons'"));assert(!/if\(!(r|s|rows|got)\)\{(box\.replaceChildren\(\)|(box|sec)\.hidden=true);return\}/.test(cut(board,'async function boardRoster(','/* ---- hub 1.89.0')+cut(board,'async function boardDoneDraw(','function boardPagePanel(')+lessons));
  const css=read('style.css');assert(css.includes('.panel-unread>*:not(h2):not(h3):not(.panel-heading):not(.panel-note){display:none!important}'));
  say.push('a panel that cannot be read says so, and is quiet where a banner or an older hub explains it');
}
/* ---- the Board's plain-looking buttons ---- */
function outlined(){
  const board=read('js/board.js'),lessons=read('js/lessons.js');
  for(const [label,cls] of [['Look now','sm'],['Work Log','sm'],['Check readiness','sm'],['Show more','sm']])assert(!board.includes(`('${label}','${cls} ghost',`)&&board.includes(`('${label}','${cls}',`),label+' is outlined');
  assert(board.includes("bButton('Refresh','sm',renderBoardWork)")&&board.includes("el('button','Refresh','sm')"));assert(lessons.includes("lessonsButton('Look now','',"));
  say.push('the Board\'s small buttons are outlined');
}
(async()=>{
  await stayPut();await deadlines();await onePress();await silentPanels();outlined();
  finished=true;console.log('ok: '+say.join('; '));
})().catch(e=>{console.error(e);finished=true;process.exit(1)});
