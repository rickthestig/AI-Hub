// The portal keeps its place in the address (hub 1.53.0): node portal_tests/route_test.js static/js/route.js (run by test_hub.py when node is
// installed). route.js runs here against small stand-ins for the portal's views, project tabs and tab bars, with no browser.
const fs=require('fs'),vm=require('vm');
const src=fs.readFileSync(process.argv[2],'utf8');
const ctx=vm.createContext({console,setTimeout,Promise,encodeURIComponent,decodeURIComponent});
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
async function main(){
  // Nothing is written before the page has opened the place its address names.
  g("view('connections')");same(g('location.hash'),'','no write before routeStart');
  g("view('projects');calls.length=0;location.hash='#project/hub%201/files/3'");
  await g('routeStart()');
  same(g('calls.filter(c=>!c.startsWith("view"))'),['open hub 1 @3','pane files'],'a reload on a project tab at an older revision opens it');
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
  // A link inside the page (the skip link's #main) opens nothing and the address goes back to the place.
  g("viewTabSets.connections.current='computers';connections();calls.length=0;location.hash='#main'");await g("listeners.hashchange()");await new Promise(r=>setTimeout(r,0));
  same(g('calls.filter(c=>!c.startsWith("url"))'),[],'#main opens nothing');same(g('location.hash'),'#connections','#main is put back');
  // Push notification deep-link (#approvals): opens Settings, Approvals and normalizes to #settings/approvals.
  g("view('projects');settingsTabs.current='general';calls.length=0");await g("routeRun('#approvals')");
  same(g('calls.filter(c=>!c.startsWith("url"))'),['view settings','tab general','tab approvals'],'#approvals opens Settings, Approvals');
  same(g('location.hash'),'#settings/approvals','#approvals normalizes to #settings/approvals');
  g("view('projects');settingsTabs.current='general';calls.length=0;location.hash='#approvals'");await g("listeners.hashchange()");await new Promise(r=>setTimeout(r,0));
  same(g('currentView'),'settings','hashchange #approvals opens settings');same(g('settingsTabs.current'),'approvals','hashchange #approvals selects approvals');
  // A section the admin cannot use, and a project that is gone: Projects, with the reason.
  g("els['status-tab'].hidden=true;view('projects');calls.length=0");await g("routeRun('#status')");
  same(g('currentView'),'projects','a hidden section is not opened');
  g("current=null");await g("routeRun('#project/gone')");same(g('notices'),['No such project'],'a gone project says so');
  same(g('location.hash'),'#projects','and the address is Projects again');
  if(failed){console.log(failed+' failed');process.exit(1)}
  console.log('route.js: ok');
}
main().catch(e=>{console.log(e.stack);process.exit(1)});
