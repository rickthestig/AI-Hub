// The portal keeps its place in the address (hub 1.53.0): node portal_tests/route_test.js static/js/route.js (run by test_hub.py when node is
// installed). route.js runs here against small stand-ins for the portal's views, project tabs and tab bars, with no browser.
const fs=require('fs'),vm=require('vm');
const src=fs.readFileSync(process.argv[2],'utf8');
const ctx=vm.createContext({console,setTimeout,clearTimeout,Promise,encodeURIComponent,decodeURIComponent});
vm.runInContext(`
var window=globalThis,calls=[],listeners={},notices=[],els={};
var location={pathname:'/ai/',search:'',hash:''};
var history={state:null,replaceState(s,t,u){const i=u.indexOf('#');location.hash=i<0?'':u.slice(i);calls.push('url '+u)}};
function addEventListener(type,fn){listeners[type]=fn}
function $(id){return els[id]||null}
els['detail-tabs']={querySelectorAll:()=>['overview','files','history'].map(p=>({dataset:{pane:p},hidden:false}))};
els['status-tab']={hidden:false};
var currentView='projects',current=null,detailPane='overview';
function bar(keys){const t={current:keys[0],buttons:keys.map(k=>({dataset:{tab:k},hidden:false})),select(k){t.current=k;calls.push('tab '+k)}};tabBars.push(t);return t}
var tabBars=[];
var SETTINGS_TABS=[['general','General'],['security','Security'],['approvals','Approvals'],['people','People']];
var settingsTabs=bar(SETTINGS_TABS.map(x=>x[0]));
var viewTabSets={connections:bar(['computers','add','apps','tasks']),skills:bar(['library','add','sharing'])};
function view(name){currentView=name;calls.push('view '+name)}
function openProject(id,rev){
  if(id==='gone')return Promise.reject(new Error('No such project'));
  view('detail');current={id,revision:7,selected_revision:rev||7};detailPane='overview';calls.push('open '+id+(rev?' @'+rev:''));return Promise.resolve();
}
function showPane(p){detailPane=p;calls.push('pane '+p)}
function connections(){view('connections');return Promise.resolve()}
function skills(){view('skills');return Promise.resolve()}
function memories(){view('memories');return Promise.resolve()}
function statusPage(){view('status');return Promise.resolve()}
function openHubSettings(tab){view('settings');settingsTabs.select(tab||settingsTabs.current)}
function notice(text,bad){notices.push(text)}
`,ctx);
vm.runInContext(src,ctx);
const g=k=>vm.runInContext(k,ctx);
let failed=0;
function same(got,want,what){if(JSON.stringify(got)!==JSON.stringify(want)){failed++;console.log('FAIL '+what+': got '+JSON.stringify(got)+', want '+JSON.stringify(want))}}
/* Hub 1.231.0 (Q-06): Back and Forward, with a history that works like a browser's: entries with their own state, go() that lands a moment
   later, popstate then hashchange, and a link (location.hash=...) that adds an entry with no state. */
function browser(at,more){
  const c=vm.createContext({console,setTimeout,clearTimeout,encodeURIComponent,decodeURIComponent});
  vm.runInContext(`
var window=globalThis,calls=[],listeners={},notices=[],els={},scrollY=0,scrolled=[];
var stack=[{hash:${JSON.stringify(at||'')},state:null}],pos=0;
function addEventListener(type,fn){(listeners[type]=listeners[type]||[]).push(fn)}
function fire(type){for(const f of listeners[type]||[])f({})}
var location={pathname:'/ai/',search:'',get hash(){return stack[pos].hash},set hash(h){if(h===stack[pos].hash)return;stack.length=pos+1;stack.push({hash:h,state:null});pos++;setTimeout(()=>{fire('popstate');fire('hashchange')},0)}};
const cut=u=>{const i=u.indexOf('#');return i<0?'':u.slice(i)};
var history={get state(){return stack[pos].state},get length(){return stack.length},scrollRestoration:'auto',
  replaceState(s,t,u){stack[pos]={hash:cut(u),state:JSON.parse(JSON.stringify(s))}},
  pushState(s,t,u){stack.length=pos+1;stack.push({hash:cut(u),state:JSON.parse(JSON.stringify(s))});pos++},
  go(n){setTimeout(()=>{if(pos+n<0||pos+n>=stack.length)return;const was=stack[pos].hash;pos+=n;fire('popstate');if(stack[pos].hash!==was)fire('hashchange')},0)},
  back(){history.go(-1)},forward(){history.go(1)}};
function scrollTo(x,y){scrolled.push(y);if(y!==scrollY){scrollY=y;setTimeout(()=>fire('scroll'),0)}}
function $(id){return els[id]||null}
els['detail-tabs']={querySelectorAll:()=>['overview','files','history'].map(p=>({dataset:{pane:p},hidden:false}))};
var dialogs=[];
function dialog(id,cls){const d={id,open:false,_typed:false,on:[],classList:{contains:k=>(cls||'').split(' ').includes(k)},contains:()=>false,addEventListener(t,f){if(t==='close')d.on.push(f)},
  close(){if(!d.open)return;d.open=false;setTimeout(()=>d.on.forEach(f=>f()),0)},show(){d.open=true}};els[id]=d;dialogs.push(d);return d}
var document={querySelectorAll:q=>q==='dialog[open]'?dialogs.filter(d=>d.open):[]};
var currentView='projects',current=null,detailPane='overview',tabBars=[];
function bar(keys){const t={current:keys[0],buttons:keys.map(k=>({dataset:{tab:k},hidden:false})),select(k){t.current=k}};tabBars.push(t);return t}
var SETTINGS_TABS=[['general','General'],['security','Security'],['approvals','Approvals']],settingsTabs=bar(SETTINGS_TABS.map(x=>x[0])),settingsSubBars={security:bar(['main','access'])};
var viewTabSets={connections:bar(['computers','add']),skills:bar(['library','add']),board:bar(['tasks','completed'])};
function view(name){const prev=currentView;currentView=name;calls.push('view '+name);if(prev!==name)scrollTo(0,0)}
var held=[],hold=false;
async function openProject(id,rev){
  const prev=currentView;
  if(!current||current.id!==id)showPane('overview');
  view('detail');calls.push('open '+id);
  if(hold)await new Promise(y=>held.push(y));
  if(id==='gone'){view(prev==='detail'?'projects':prev);throw new Error('No such project')}
  current={id,revision:7,selected_revision:rev||7};renderDetail();
}
function renderDetail(){}
function showPane(p){detailPane=p}
async function connections(){view('connections')}async function skills(){view('skills')}async function memories(){view('memories')}async function statusPage(){view('status')}
function openHubSettings(tab){view('settings');settingsTabs.select(tab||settingsTabs.current)}
async function boardOpen(id){const d=els['board-task-dialog']||dialog('board-task-dialog');calls.push('task '+id);if(id==='late')return false;d.show();return}
var allowed='';function allowLinkHash(){return allowed&&currentView==='settings'?'#allow/'+allowed:''}
async function allowLinkOpen(t){openHubSettings();await routeTab(settingsTabs,'approvals');allowed=t}
function notice(text){notices.push(text)}
function edDirty(){return edText}var edText=false,edAsked=0;function edLeave(){edAsked++}function edClose(){els['file-editor'].open=false}
`+(more||''),c);
  vm.runInContext(src,c);
  const run=k=>vm.runInContext(k,c),wait=ms=>new Promise(r=>setTimeout(r,ms||30));
  return {run,wait,at:()=>run('location.hash'),stack:()=>run('stack.map(e=>e.hash)'),back:async()=>{run('history.back()');await wait()},forward:async()=>{run('history.forward()');await wait()}};
}
async function quickNotes(){   // hub 1.292.0: the pop-up of static/js/quick-notes.js at #notes, over whatever page you are on
  const code=fs.readFileSync(require('path').join(__dirname,'..','static','js','quick-notes.js'),'utf8'),i=code.indexOf('function qnRoutes('),routes=code.slice(i,code.indexOf('/* The installed app',i));
  const open=async at=>{const b=browser(at);b.run(`currentView='home';var from=[];function qnShown(){return !!els['qn-dialog'].open}async function qnOpen(o){from.push(o.from);els['qn-dialog'].show();routeWrite()}dialog('qn-dialog').addEventListener('close',()=>routeWrite());`+routes+';qnRoutes()');await b.run('routeStart()');await b.wait();return b};
  let b=await open('');b.run("view('board')");b.run("qnOpen({from:''})");await b.wait();same(b.stack(),['','#board','#notes'],'an entry of its own');
  b.run("els['qn-dialog'].close()");await b.wait();same([b.at(),b.run('currentView')],['#board','board'],'closed: back on the page under it');await b.forward();await b.wait();same([b.at(),b.run('qnShown()')],['#notes',true],'Forward opens it again');
  await b.back();await b.wait();same([b.at(),b.run('qnShown()')],['#board',false],'Back closes it');b.run("qnOpen({from:''})");await b.wait();b.run("location.hash='#board/task/t1'");await b.wait(60);same([b.at(),b.run('qnShown()')],['#board/task/t1',false],'a link from a note leaves it');
  b=await open('#notes/shared');same([b.run('from.join()'),b.at(),b.run('currentView')],['shared','#notes','home'],'what was shared opens over Home');b.run("els['qn-dialog'].close()");await b.wait();same(b.at(),'','and closes to Home');
}
async function workLog(){   // hub 1.307.0: the Work Log and one item of it have an address, over whatever page you are on
  const code=`var logged=[];function workLogOpen(){logged.push('all');(els['worklog-dialog']||dialog('worklog-dialog')).show();return Promise.resolve()}function workLogTask(id){logged.push(id);(els['worklog-dialog']||dialog('worklog-dialog')).show();return Promise.resolve()}`;
  let b=browser('',code);await b.run('routeStart()');b.run("view('board')");await b.run('workLogOpen()');await b.wait();same(b.stack(),['','#board','#work-log'],'an entry of its own');
  await b.run("workLogTask('bt 1')");await b.wait();same([b.at(),b.stack().length],['#work-log/bt%201',3],'one item changes it');b.run("els['worklog-dialog'].close()");await b.wait();same([b.at(),b.run('currentView')],['#board','board'],'closed: the page under it');
  b=browser('#work-log/bt_2',code);await b.run('routeStart()');await b.wait();same([b.run('logged.join()'),b.at(),b.run('currentView')],['bt_2','#work-log/bt_2','home'],'a reload opens it again');
  b.run("els['worklog-dialog'].close()");await b.wait();same(b.at(),'','and closes to Home');b.run("location.hash='#work-log'");await b.wait();same(b.run("logged.at(-1)+els['worklog-dialog'].open"),'alltrue');await b.back();await b.wait();same(b.run("els['worklog-dialog'].open"),false,'Back closes it');
}
async function backAndForward(){
  let b=browser();await b.run('routeStart()');
  same(b.stack(),[''],'the first page adds no entry');same(b.run('history.scrollRestoration'),'manual','the portal puts the scroll back itself');
  // one entry for each page and project; a tab changes the entry it is on
  b.run("view('projects')");await b.run("openProject('p1')");b.run("showPane('files')");
  same(b.stack(),['','#projects','#project/p1/files'],'a page, a project, and its tab on the same entry');
  await b.back();same([b.at(),b.run('currentView')],['#projects','projects'],'Back from a project tab goes to the list in one step');
  await b.back();same([b.at(),b.run('currentView')],['','home'],'and then Home');
  await b.forward();await b.forward();await b.wait();same([b.at(),b.run('currentView'),b.run('detailPane')],['#project/p1/files','detail','files'],'Forward comes back to the tab');
  same(b.stack().length,3,'moving along the history adds nothing');
  // pressing where you are already adds nothing either; a tab named by no entry is the first one
  b.run("viewTabSets.connections.select('add');connections()");b.run('connections()');same(b.stack().length,4,'the same page again is no new entry');
  b.run("viewTabSets.connections.select('computers');view('board')");b.run("connections();viewTabSets.connections.select('add')");
  await b.back();await b.back();same([b.at(),b.run('viewTabSets.connections.current')],['#connections','computers'],'an entry with no tab shows the first tab again');
  // Back twice at once, while a project still opens: neither is lost
  b=browser();await b.run('routeStart()');b.run("view('projects');view('board')");b.run("hold=true;openProject('slow')");
  same(b.stack(),['','#projects','#board','#project/slow'],'a project has its entry as soon as it is pressed');
  b.run('history.back();history.back()');await b.wait();same([b.at(),b.run('currentView')],['#projects','projects'],'two quick steps back');
  b.run('hold=false;held.splice(0).forEach(y=>y())');await b.wait();same([b.at(),b.run('currentView')],['#projects','projects'],'and the late project does not pull you back');
  b=browser('#board');await b.run('routeStart()');b.run("view('skills');view('memories')");b.run("hold=true;openProject('p2')");await b.wait();b.run("view('status')");
  b.run('hold=false;held.splice(0).forEach(y=>y())');await b.wait();same(b.stack(),['#board','#skills','#memories','#project/p2','#status'],'going on while a project opens keeps both');
  // a project that does not open leaves no entry to fall over
  await b.run("openProject('gone').catch(()=>{})");await b.wait();same([b.at(),b.stack().slice(0,5)],['#status',['#board','#skills','#memories','#project/p2','#status']],'a project that is gone takes its entry away');
  await b.back();same(b.at(),'#project/p2','so one Back is one step');
  // a task's pop-up: its own entry; closing it goes back to the Board's, and adds nothing
  b=browser();await b.run('routeStart()');b.run("view('board')");await b.run("boardOpen('t1')");await b.wait();
  same(b.stack(),['','#board','#board/task/t1'],'a task has an entry');
  b.run("els['board-task-dialog'].close()");await b.wait();same([b.at(),b.run('pos'),b.stack().length],['#board',1,3],'closing it goes back, the length stays');
  await b.run("boardOpen('t2')");await b.wait();same(b.stack(),['','#board','#board/task/t2'],'and the next task takes its place');
  await b.run("boardOpen('t3')");await b.wait();await b.back();same([b.at(),b.run("els['board-task-dialog'].open"),b.run('calls[calls.length-1]')],['#board/task/t2',true,'task t2'],'Back from one task to the one before');
  await b.forward();b.run("els['board-task-dialog'].close()");await b.wait();same([b.at(),b.run('pos')],['#board',1],'closing goes to the Board however many tasks were opened');
  await b.forward();await b.back();same([b.at(),b.run("els['board-task-dialog'].open")],['#board',false],'Back closes an open task');
  await b.run("boardOpen('t4')");await b.wait();await b.run("boardOpen('late')");await b.wait();same(b.at(),'#board/task/t4','a task that lost to a newer press writes nothing');
  b.run("view('skills')");b.run("els['board-task-dialog'].close()");await b.wait();same(b.stack(),['','#board','#board/task/t4','#skills'],'leaving the Board with a task open keeps its entry');
  // opened cold from an address: closing it has no entry to go back to
  b=browser('#board/task/t9');await b.run('routeStart()');await b.wait();b.run("els['board-task-dialog'].close()");await b.wait();same(b.stack(),['#board'],'a task opened from a link closes in place');
  // a link pressed on the Board to a task, then closed
  b.run("location.hash='#board/task/t5'");await b.wait();same(b.run("els['board-task-dialog'].open"),true,'a link opens it');b.run("els['board-task-dialog'].close()");await b.wait();same([b.at(),b.run('pos')],['#board',0],'and closing goes back too');
  // normalising an address adds nothing
  b=browser();await b.run('routeStart()');b.run("location.hash='#approvals'");await b.wait();same(b.stack(),['','#settings/approvals'],'#approvals becomes its own address');
  b.run("location.hash='#main'");await b.wait();same(b.stack().slice(0,2),['','#settings/approvals'],'a skip link leaves the place');same(b.at(),'#settings/approvals','a skip link is put back');
  // the scroll comes back
  b=browser();await b.run('routeStart()');b.run("view('board');scrollTo(0,640)");await b.wait();b.run("view('skills');scrollTo(0,90)");await b.wait(350);
  await b.back();same(b.run('scrollY'),640,'Back puts the page where it was');await b.forward();same(b.run('scrollY'),90,'and so does Forward');
  await b.back();b.run("scrollY=0;fire('wheel')");await b.wait(200);same(b.run('scrollY'),0,'but not against your own scrolling');
  // something typed in an open pop-up: Back leaves you where you are, with the pop-up; an editor with changes asks
  b=browser();await b.run('routeStart()');b.run("view('memories');var m=dialog('memory-dialog','wide');m.show();m._typed=true");
  await b.back();same([b.at(),b.run('pos'),b.run('m.open'),b.run('currentView')],['#memories',1,true,'memories'],'a pop-up with typed text stays');same(b.run('notices').length,1,'and says why');
  b.run('m._typed=false');await b.back();same([b.at(),b.run('m.open')],['',false],'with nothing typed it closes and Back goes on');
  b.run("view('memories');var f=dialog('file-editor','wide');f.show();edText=true");await b.back();same([b.at(),b.run('f.open'),b.run('edAsked')],['#memories',true,1],'the editor asks about its changes');
  b.run('edText=false');await b.back();same([b.at(),b.run('f.open')],['',false],'without changes it closes');
  // an Allow link's token is in no entry once you are past it
  const T='A'.repeat(20);
  b=browser('#allow/'+T);await b.run('routeStart()');await b.wait();same(b.at(),'#allow/'+T,'it is there while its panel is open, so a sign-in comes back to it');
  b.run("view('board')");await b.wait();same(b.stack(),['#settings/approvals','#board'],'going on takes it out');
  b=browser();await b.run('routeStart()');b.run(`location.hash='#allow/${T}'`);await b.wait();await b.back();await b.wait(60);
  same([b.at(),b.stack()],['',['','#settings/approvals']],'and so does Back');
  // an alert tapped on the phone while the portal is open: a new entry, so Back returns
  b=browser();b.run("var sw={};var navigator={serviceWorker:{addEventListener:(t,f)=>{sw[t]=f}}}");await b.run('routeStart()');b.run("view('skills');sw.message({data:{route:'#project/p7'}})");await b.wait();
  same(b.stack(),['','#skills','#project/p7'],'a tapped alert adds its page');await b.back();same(b.run('currentView'),'skills','and Back returns');
  // a reload keeps its entry and its scroll
  b=browser('#skills');b.run("stack[0].state={r:1,i:4,y:300}");await b.run('routeStart()');await b.wait();same([b.run('history.state.i'),b.run('scrollY')],[4,300],'a reload keeps the place and the scroll');
}
async function main(){
  // Nothing is written before the page has opened the place its address names.
  g("view('connections')");same(g('location.hash'),'','no write before routeStart');
  g("view('projects');calls.length=0;location.hash='#project/hub%201/files/3'");
  await g('routeStart()');
  same(g('calls.filter(c=>!c.startsWith("view")&&!c.startsWith("url"))'),['open hub 1 @3','pane files'],'a reload on a project tab at an older revision opens it');
  same(g('location.hash'),'#project/hub%201/files/3','the address stays');
  g("showPane('overview');current.selected_revision=7");g("showPane('overview')");same(g('location.hash'),'#project/hub%201','the latest overview is the project alone');
  g("connections()");same(g('location.hash'),'#connections','a view');
  g("viewTabSets.connections.select('tasks')");same(g('location.hash'),'#connections/tasks','a view tab');
  g("view('projects')");same(g('location.hash'),'#projects','Projects has a stable address');
  await g("routeRun('')");same(g('currentView'),'home','Home is first at the root');
  same(g('location.hash'),'','Home has no fragment');
  await g("routeRun('#projects')");same(g('currentView'),'projects','Projects opens from a direct link');
  g("openHubSettings('security')");same(g('location.hash'),'#settings/security','a Settings tab');
  g("memories()");same(g('location.hash'),'#memories','Memories');
  // Each place opens again from its address, as after a reload or a sign-in that came back.
  for(const [hash,want] of [['#connections/apps',['view connections','tab apps']],['#settings/people',['view settings','tab general','tab people']],
                            ['#skills',['view skills']],['#status',['view status']],['#project/abc',['view detail','open abc']]]){
    g("view('projects');settingsTabs.current='general';viewTabSets.connections.current='computers';calls.length=0");await g(`routeRun(${JSON.stringify(hash)})`);
    same(g('calls.filter(c=>!c.startsWith("url"))'),want,'opens '+hash);same(g('location.hash'),hash,'keeps '+hash);
  }
  // Hub 1.251.0: a waiting agent's question is a place of its own over Talk; other parts of Talk close it.
  g("var asked='',told=[];function talkShow(x){currentView='talk';told.push(x||'')}function talkHash(){return '#talk'}function agentAskHash(){return asked?'#talk/ask/'+asked:''}function agentAskGo(x){asked=x}function agentAskOpen(x){if(!/^aq_/.test(x||''))return false;asked=x;currentView='talk';return true}");
  await g("routeRun('#talk/ask/aq_1')");same(g('asked'),'aq_1','opens the question');same(g('location.hash'),'#talk/ask/aq_1','and keeps it');same(g("[routePlace('#talk/ask/aq_1'),routePlace('#talk/ask-hub'),routePlace('#talk/tk_1')]"),['talk/ask/aq_1','talk/ask-hub','talk/tk_1'],'places of Talk');
  await g("routeRun('#talk')");same(g('[asked,location.hash].join()'),',#talk','Talk alone has none');await g("routeRun('#talk/ask-hub')");same(g("told.pop()"),'ask-hub','what is not a question goes to Talk');
  // A link inside the page (the skip link's #main) opens nothing and the address goes back to the place.
  g("els.main={};viewTabSets.connections.current='computers';connections();calls.length=0;notices.length=0;location.hash='#main'");await g("listeners.hashchange()");await new Promise(r=>setTimeout(r,0));
  same(g('calls.filter(c=>!c.startsWith("url"))'),[],'#main opens nothing');same(g('location.hash'),'#connections','#main is put back');same(g('notices.length'),0,'and nothing is said');
  await g("routeRun('#nonsense')");same([g('notices.splice(0)'),g('location.hash')],[['That address is not a page you can open here.'],'#connections'],'an address of nothing says so (1.307.0)');
  await g("routeRun('#settings/nope')");same([g('notices.splice(0)'),g('currentView')],[['Settings has no page with that address.'],'settings'],'and so does one of Settings');
  // Push notification deep-link (#approvals): opens Settings, Approvals and normalizes to #settings/approvals.
  g("view('projects');settingsTabs.current='general';calls.length=0");await g("routeRun('#approvals')");
  same(g('calls.filter(c=>!c.startsWith("url"))'),['view settings','tab general','tab approvals'],'#approvals opens Settings, Approvals');
  same(g('location.hash'),'#settings/approvals','#approvals normalizes to #settings/approvals');
  g("view('projects');settingsTabs.current='general';calls.length=0;location.hash='#approvals'");await g("listeners.hashchange()");await new Promise(r=>setTimeout(r,0));
  same(g('currentView'),'settings','hashchange #approvals opens settings');same(g('settingsTabs.current'),'approvals','hashchange #approvals selects approvals');
  // A section the admin cannot use, and a project that is gone: Projects, with the reason.
  g("els['status-tab'].hidden=true;view('projects');calls.length=0");await g("routeRun('#status')");
  same(g('currentView'),'projects','a hidden section is not opened');g('notices.length=0');
  g("current=null");await g("routeRun('#project/gone')");same(g('notices'),['No such project'],'a gone project says so');
  same(g('location.hash'),'#projects','and the address is Projects again');
  await backAndForward();
  await quickNotes();await workLog();
  if(failed){console.log(failed+' failed');process.exit(1)}
  console.log('route.js: ok');
}
main().catch(e=>{console.log(e.stack);process.exit(1)});
