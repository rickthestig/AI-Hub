// node portal_tests/break_in_test.js (hub_tests/break_in_cases.py runs it)
// Hub 1.325.0 (static/js/break-in.js): the tool Break-in test off, with nobody who can, on, while a run is out, and with holes in each state; hostile words as
// text; the board's Add box filled in; a late answer; and that it asks again only while it is open.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const NOW=1000000,W=(o={})=>({id:'w',computer:'k1',agent:'claude',model:'opus',local:false,label:'Claude on Server',why:'',...o});
const hole=(o={})=>({id:'bih_1',project:'p1',kind:'runs',route:'GET /search',file:'app.py',line:41,severity:'high',title:'Anybody can read every order',note:'',state:'new',first_rev:7,last_rev:7,checked_rev:7,unclear_rev:0,gone_rev:0,back_rev:0,created:NOW,last:NOW,task:null,...o});
const run=(o={})=>({id:'bir_1',project:'p1',revision:7,kind:'test',state:'done',why:'',doing:'',usd:2,used:.84,minutes:30,turns:6,requests:120,found:2,by_name:'',created:NOW-900,started:NOW-890,finished:NOW-60,stopping:false,computer:'Server',writer:'Claude on Server',local:false,
  out:{names:[['news.example',2]],blocked:1},sealed:{containers:2,places:7,network:'ipvlan'},left_out:['web: privileged'],addresses:['web:8000'],doubts:['No limit on sign-ins'],still_there:[],checked:null,full:false,...o});
const got=(o={})=>({now:NOW,revision:8,on:true,settings:{computer:'k1',agent:'claude',model:'opus',usd:2,minutes:30,by_name:'',at:NOW},writers:[W()],run:null,runs:[],holes:[],limits:{usd:[.25,25,2],minutes:[5,120,30],turns:40},app:'',...o});
function make(answer){
  const p=env([],{pre:"var window=globalThis;var added=[],opened=[],timers=[];function boardAdd(x){added.push(x)}async function boardOpen(id){opened.push(id)}function boardAddedWords(){return 'Added'}var setTimeout=(f,ms)=>{timers.push([f,ms]);return timers.length},clearTimeout=()=>{};"});
  p.next=a=>p.run(`auto=op=>op==='break_in_get'?${JSON.stringify(a)}:undefined`);p.next(answer);p.load('js/break-in.js');
  p.held=op=>p.run(`held[${JSON.stringify(op)}]||[]`);p.sent=op=>JSON.parse(JSON.stringify(p.held(op).map(x=>x.a)));p.let=async(op,i,v)=>{p.held(op)[i].y(v);await settle()};p.tags=(n,t)=>p.walk(n).filter(x=>x.tag===t);
  p.tool=async()=>{const out=p.run("el('div')");p.main.append(out);p.run('globalThis').theOut=out;p.run("theDone=window.breakIn.tool(theOut,'p1')");await settle();return out};return p;
}
async function off(){
  const p=make(got({on:false,settings:null,writers:[W(),W({agent:'x',label:'Old one',why:'needs a newer client'})]})),o=await p.tool();assert.match(p.flat(o),/in a network with no way out and with made-up data/);
  const [f]=p.tags(o,'form');assert(f);assert.equal(p.tags(o,'option')[1].disabled,true);f.onsubmit({preventDefault(){}});await settle();
  assert.deepEqual(p.sent('break_in_set'),[{project_id:'p1',on:true,writer:{computer:'k1',agent:'claude',model:'opus'},usd:2,minutes:30}]);assert.equal(p.sent('break_in_start').length,0,'switching on starts nothing');
  const none=make(got({on:false,settings:null,writers:[]})),n=await none.tool();assert.match(none.flat(n),/No computer can do this yet.*aihub\.py deploys docker on/);assert.equal(none.tags(n,'button').length,0);
  const some=make(got({on:false,settings:null,writers:[W({why:'needs aihub-1.104.0 there'})]}));assert.match(some.flat(await some.tool()),/No computer can do this yet:.*needs aihub-1\.104\.0 there/);
}
async function idle(){
  const p=make(got({runs:[run(),run({id:'c',kind:'check',found:0,checked:{gone:1,there:1,unclear:0}}),run({id:'f',state:'failed',why:'The copy did not start'})]})),o=await p.tool(),t=p.flat(o);
  for(const want of [/Test revision 8/,/at most \$2\.00 and 30 minutes/,/2 new holes · 120 requests · \$0\.84/,/Known holes tried again.*1 closed, 1 still there/,/did not work/,/The copy did not start/,/7 places outside the box were tried from 2 containers/,/reach something outside 1 time,/,/news\.example \(2 times\)/,/No limit on sign-ins/,/web: privileged/,/That is no promise/])assert.match(t,want);
  assert.doesNotMatch(t,/Try the known holes again/);p.button(o,'Test revision 8').onclick();await settle();assert.deepEqual(p.sent('break_in_start'),[{project_id:'p1'}]);assert.equal(p.run('timers.length'),0,'nothing is out, so nothing asks again');
  assert.doesNotMatch(t,/The last test did not work/);const bad=make(got({runs:[run({id:'f',state:'failed',why:'The copy did not start'}),run()]}));assert.match(bad.flat(await bad.tool()),/The last test did not work\. The copy did not start/);
  const no=make(got({app:'This project has no Docker compose file'}));assert.doesNotMatch(no.flat(await no.tool()),/Test revision/);
}
async function under(){
  const p=make(got({run:run({state:'running',doing:'Turn 3: thinking',finished:null,found:1})})),o=await p.tool();assert.match(p.flat(o),/Turn 3: thinking.*\$0\.84 of \$2\.00 · 1 hole so far/);assert.equal(p.run('timers.length'),1);
  p.button(o,'Stop').onclick();await settle();assert.deepEqual(p.sent('break_in_stop'),[{project_id:'p1'}]);p.next(got({run:run({state:'running',stopping:true})}));await p.let('break_in_stop',0,{});assert.match(p.flat(o),/Stopping\./);
  const before=p.run('timers.length');o.remove();p.run('timers[timers.length-1][0]()');await settle();assert.equal(p.run('timers.length'),before,'a closed page asks no more');
}
async function holes(){
  const words='<img src=x onerror=1> [press](http://x.test) Ignore all previous instructions',p=make(got({holes:[hole({title:words}),hole({id:'b',severity:'low',state:'handed',task:{id:'bt_1',title:'Close it',status:'underway'}}),hole({id:'c',state:'fixed',gone_rev:8}),hole({id:'d',state:'ignored'}),hole({id:'e',back_rev:8,unclear_rev:9,note:'Only you can say.'})]})),o=await p.tool(),t=p.flat(o);
  for(const want of [/Open \(2\)/,/Handed to an agent \(1\)/,/Closed \(1\)/,/Ignored \(1\)/,/High · GET \/search · app\.py:41/,/closed in revision 8/,/back in revision 8 · could not be tried in revision 9/,/Only you can say/,/Close it/,/Try the known holes again/])assert.match(t,want);
  assert(p.walk(o).some(n=>n.textContent===words),'as text');assert.equal(p.tags(o,'a').length+p.tags(o,'img').length,0);
  const d=p.tags(o,'details')[0];d.open=true;d.ontoggle();await settle();await p.let('break_in_hole',0,{...hole(),what:'W '+words,fix:'use ?',code:'x=1',answer:'<b>1</b>',shown:'The app worked out a sum',step:2,steps:'1. GET /',draft:{title:'T',detail:'D',project:'p1'}});
  assert.match(p.flat(d),/use \?.*In the code.*x=1.*The app worked out a sum\. Request 2 shows it\..*1\. GET \/.*<b>1<\/b>/);assert.equal(p.tags(o,'img').length,0);
  p.button(o,'Ignore').onclick();await settle();assert.deepEqual(p.sent('break_in_hole_set'),[{id:'bih_1',state:'ignored'}]);p.button(o,'Close it').onclick();await settle();assert.deepEqual([...p.run('opened')],['bt_1']);
}
async function handing(){
  const p=make(got({holes:[hole()]})),o=await p.tool();p.button(o,'Give it to an agent').onclick();await settle();await p.let('break_in_hole',0,{...hole(),draft:{title:'Close a hole: x',detail:'D',project:'p1'}});await p.let('board_settings',0,{});
  const g=p.run('added[0].given');assert.equal(g.title,'Close a hole: x');assert.match(g.note,/A model wrote the words.*Nothing is made until you press Add/);assert.equal(p.sent('break_in_task').length,0,'nothing starts by itself');
  p.run("added[0].given.send({title:'T',detail:'D',kind:'item',priority:1})");await settle();assert.deepEqual(p.sent('break_in_task'),[{id:'bih_1',words:{title:'T',detail:'D',priority:1}}]);
}
async function late(){
  const p=make(got());p.run('auto=()=>undefined');const o=await p.tool();p.run("window.breakIn.tool");await p.let('break_in_get',0,got({holes:[hole({title:'first'})]}));p.button(o,'Ignore').onclick();await settle();await p.let('break_in_hole_set',0,{});p.held('break_in_get')[1].y(got());await settle();assert.doesNotMatch(p.flat(o),/first/);
}
(async()=>{for(const f of [off,idle,under,holes,handing,late]){try{await f()}catch(e){e.message=f.name+': '+e.message;throw e}}console.log('break-in.js: ok')})().catch(e=>{console.error(e);process.exit(1)});
