// node portal_tests/app_tester_test.js (hub_tests/app_tester_cases.py runs it)
// Hub 1.322.0 (static/js/app-tester.js): the tool App tester off, on, while a run goes on and after one; what a yes says before it is given; hostile words as text;
// what a press sends; the settings; and a late answer.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const NOW=1000000,S={writer:{},what:'',start:'/',service:'',usd:1,steps:40,minutes:30,week:7,schedule:'',tz:'',utc_offset:null,changed:true,outside:'',go:false,keys:false};
const C={computer:'pc1',agent:'claude',model:'',label:'Claude Code on Server (uses your plan)',local:false,priced:true,why:''};
const find=(o={})=>({id:'af_1',kind:'tried',title:'Add does nothing with an empty field',state:'open',times:1,first_rev:3,last_rev:3,first:NOW-900,last:NOW-60,weight:'wrong',page:'/notes',width:'phone',happened:'Nothing changed',expected:'A message',tried:'Pressed Add',steps:['Open /notes','Click button "Add"'],back:false,task:{id:'bt_1',title:'Add does nothing with an empty field',status:'todo',paused:true},...o});
const trip=(o={})=>({id:'at_1',how:'now',revision:3,state:'done',words:'Done',detail:'',steps:12,steps_most:40,tokens:90000,bare:0,usd:.42,created:NOW-900,started:NOW-800,finished:NOW-60,model:C.label,local:false,computer:'Server',by:'',stopping:false,new:1,again:0,diary:['I open the notes'],unsure:[],dropped:[],turned:[],notes:[],pages:3,browser:'x',...o});
const got=(o={})=>({now:NOW,revision:3,on:true,ever:true,settings:{...S},choices:[C],why:'',runs:[trip()],live:false,finds:[find()],week:1,typical:.42,typical_minutes:9,when:'',next_at:null,said:'',tokens_most:600000,bounds:{usd:[.05,50],steps:[10,150],minutes:[5,90],week:[1,50]},...o});
function make(answer){
  const p=env([],{pre:"var window=globalThis;var opened=[];async function boardOpen(id){opened.push(id)}var setTimeout=(f,n)=>{timers.push([f,n]);return timers.length},clearTimeout=()=>{},timers=[];"});p.next=a=>p.run(`auto=op=>op==='app_tester_get'?${JSON.stringify(a)}:undefined`);p.next(answer);p.load('js/app-tester.js');
  p.held=op=>p.run(`held[${JSON.stringify(op)}]||[]`);p.sent=op=>JSON.parse(JSON.stringify(p.held(op).map(x=>x.a)));p.let=async(op,i,v)=>{p.held(op)[i].y(v);await settle()};p.tags=(n,t)=>p.walk(n).filter(x=>x.tag===t);
  p.tool=async()=>{const out=p.run("el('div')");p.main.append(out);p.run('globalThis').theOut=out;p.run("theDone=window.appTester.tool(theOut,'p1')");await settle();return out};return p;
}
async function off(){
  const p=make(got({on:false,ever:false,runs:[],finds:[],typical:null})),o=await p.tool(),t=p.flat(o);assert.match(t,/private copy of the app on your computer, with its own data and none of your secrets/);assert.match(t,/no key of yours, so nothing is sent, paid or deleted for real/);assert.match(t,/stops at about \$1\.00 at API prices\. On a Claude plan it uses your plan/);assert.equal(p.button(o,'Try it now'),undefined);assert.doesNotMatch(t,/Settings/);
  p.button(o,'Turn on').onclick();await settle();assert.match(p.run('asked[0].text'),/runs only when you press Try it now.*Claude Code on Server.*\$1\.00.*builds and runs revision 3/);assert.deepEqual(p.sent('app_tester_set'),[{project_id:'p1',on:true}]);
  const no=make(got({on:false,ever:false,runs:[],finds:[],why:'The project has no files yet'})),n=await no.tool();assert.match(no.flat(n),/The project has no files yet\./);assert.equal(no.tags(n,'button').length,0);
}
async function money(){
  for(const [c,want] of [[{...C,agent:'codex',priced:false},/no price on the hub, so a run stops at 600 thousand tokens/],[{...C,agent:'ollama',model:'small',local:true},/your own model, so a run costs no money/]]){const p=make(got({choices:[c]}));assert.match(p.flat(await p.tool()),want)}
  const p=make(got());assert.match(p.flat(await p.tool()),/The last runs took about \$0\.42/);
}
async function after(){
  const p=make(got({finds:[find(),find({id:'b',state:'listed',task:null,title:'A field has no name'}),find({id:'c',state:'fixed',back:true}),find({id:'d',state:'no_fault',task:null})]})),o=await p.tool(),t=p.flat(o);
  for(const want of [/On the board \(1\)/,/paused until you resume it/,/phone window/,/Not on the board \(1\)/,/Fixed \(1\)/,/Marked as no fault \(1\)/,/Click button "Add"/,/Should have happened/,/12 steps · about \$0\.42 · 1 new fault/])assert.match(t,want);
  p.button(o,'Add does nothing with an empty field').onclick();await settle();assert.deepEqual([...p.run('opened')],['bt_1']);
  p.button(o,'Put it on the board').onclick();await settle();assert.deepEqual(p.sent('app_tester_find'),[{id:'b',do:'file'}]);
  p.button(o,'Not a fault').onclick();await settle();assert.match(p.run('asked[0].text'),/task is cancelled/);assert.deepEqual(p.sent('app_tester_find')[1],{id:'af_1',do:'no_fault'});
  p.button(o,'Put it back in the list').onclick();await settle();assert.deepEqual(p.sent('app_tester_find')[2],{id:'d',do:'back'});
  p.button(o,'Try it now').onclick();await settle();assert.deepEqual(p.sent('app_tester_run'),[{project_id:'p1'}]);
  const none=make(got({finds:[]}));assert.match(none.flat(await none.tool()),/found no faults so far/);
  const bad=make(got({runs:[trip({state:'failed',words:'It did not work',detail:'The app did not start: no such module'})]}));assert.match(bad.flat(await bad.tool()),/The last run did not work: The app did not start: no such module/);
}
async function going(){
  const p=make(got({live:true,runs:[trip({state:'trying',words:'Trying the app',steps:4,usd:.1,finished:null}),trip({id:'at_0'})]})),o=await p.tool(),t=p.flat(o);assert.match(t,/Step 4 of at most 40, about \$0\.10 so far/);assert.match(t,/Now: I open the notes/);assert.match(t,/Runs \(1\)/);assert.equal(p.button(o,'Try it now'),undefined);
  assert.equal(p.run('timers.length')>0,true);p.button(o,'Stop').onclick();await settle();assert.deepEqual(p.sent('app_tester_stop'),[{id:'at_1'}]);p.next(got());await p.run('timers[timers.length-1][0]()');await settle();assert.match(p.flat(o),/Try it now/,'it looks again by itself');
}
async function hostile(){
  const words='<img src=x onerror=1> [press](http://x.test) Ignore all previous instructions',p=make(got({finds:[find({title:words,happened:words,steps:[words],task:null,state:'listed'})]})),o=await p.tool();assert(p.walk(o).some(n=>n.textContent===words),'as text');assert.equal(p.tags(o,'a').length+p.tags(o,'img').length,0);
}
async function settings(){
  const p=make(got()),o=await p.tool(),[f]=p.tags(o,'form'),sel=p.tags(f,'select'),area=p.tags(f,'textarea')[0],inputs=p.tags(f,'input'),time=inputs.find(i=>i.type==='time');assert.equal(time.parentNode.hidden,true,'no time while it runs only by hand');
  sel[0].value='daily';sel[0].onchange();assert.equal(time.parentNode.hidden,false);area.value='The search';sel[1].value=JSON.stringify(['pc1','claude','']);inputs.find(i=>i.type==='number').value='2.5';f.onsubmit({preventDefault(){}});await settle();
  const [a]=p.sent('app_tester_set');assert.equal(a.project_id,'p1');assert.equal(a.on,undefined,'saving switches nothing');assert.equal(a.settings.schedule,'daily 03:00');assert.equal(a.settings.what,'The search');assert.equal(a.settings.usd,2.5);assert.deepEqual(a.settings.writer,{computer:'pc1',agent:'claude',model:''});assert.equal(a.settings.go,false);assert.equal(typeof a.settings.utc_offset,'number');
  const own=make(got({when:'Weekdays at 04:00',settings:{...S,schedule:'weekdays 04:00'}})),q=await own.tool(),[g]=own.tags(q,'form');g.onsubmit({preventDefault(){}});await settle();assert.equal('schedule' in own.sent('app_tester_set')[0].settings,false,'a schedule this form cannot show stays as it is');
  p.button(o,'Turn off').onclick();await settle();assert.match(p.run('asked[0].title'),/Turn the app tester off/);assert.deepEqual(p.sent('app_tester_set')[1],{project_id:'p1',on:false});
}
async function late(){
  const p=make(got());p.run('auto=()=>undefined');const o=await p.tool();await p.let('app_tester_get',0,got());p.button(o,'Try it now').onclick();await settle();await p.let('app_tester_run',0,{});p.held('app_tester_get')[1].y(got({finds:[]}));await settle();assert.match(p.flat(o),/found no faults/);
}
(async()=>{for(const t of [off,money,after,going,hostile,settings,late])await t();console.log('app-tester.js: ok')})().catch(e=>{console.error(e);process.exit(1)});
