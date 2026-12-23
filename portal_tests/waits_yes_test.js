// node portal_tests/waits_yes_test.js (hub_tests/waits_yes_cases.py runs it)
// Hub 1.258.2: a card that waits for a yes. Its reply box says that a reply is not the yes, and it joins no task group before it (static/js/board.js, board-views.js).
const assert=require('node:assert/strict'),{env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
let done=false;process.on('exit',()=>{if(!done)process.exitCode=1});
(async()=>{
  const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button'}});
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  p.run('window=globalThis;innerWidth=1400;history={state:null,replaceState(){},pushState(){}}');for(const f of ['access-keys','markdown','board','prefs','board-views','board-filter'])p.load('js/'+f+'.js');
  p.run(`var one={};const T=(id,more)=>({id,title:'Task '+id,status:'todo',kind:'task',priority:2,product:'',project:'p1',updated:1766300000,created_by_label:'me',handoff:'',folders:[],group:'',...more});projects=[{id:'p1',name:'Jobsite'}];
   auto=(op,a)=>op==='board_list'?{items:[],columns:{todo:Object.values(one)},counts:{},completed_total:0,repeating:{jobs:[]}}:op==='board_task_get'?one[a.id]:op==='board_task_reply'?one[a.id]:op==='agent_results_list'||op==='board_previews'?[]:{};
   boardAgentsState={agents:[],installed:[]};boardSettingsState={};boardRoster=async()=>{};boardSettings=async()=>{};boardInsights=()=>{}`);
  const open=async id=>{await p.run(`boardOpen('${id}')`);await settle()},group=()=>p.walk(p.nodes['board-task-body']).find(n=>n.tag==='input'&&n.maxLength===60);
  p.run(`one.w=T('w',{needs_yes:true});one.o=T('o');one.g=T('g',{needs_yes:true,group:'x'})`);
  await open('w');const msg=p.nodes['board-reply-text'];assert.match(msg.placeholder,/still waits until you press Approve/);assert(p.button('board-task-actions','Approve'));assert.equal(group().disabled,true);assert.match(p.flat('board-task-body'),/waits for your yes: say it first, then put it in a group/);
  msg.value='What is this?';p.button('board-task-body','Keep this for the agent').onclick();await settle();same(p.run(`calls.filter(c=>c[0]==='board_task_reply').pop()[1]`),{id:'w',message:'What is this?'});assert.match(p.run('toasts').at(-1),/Nothing starts before your yes/);
  await open('o');assert.equal(group().disabled,false);assert(p.button('board-task-body','Send to the agent'));await open('g');assert.equal(group().disabled,false,'it may be taken out');
  p.load('js/outside.js');p.run(`one.s=T('s',{created_by:'outside:od_1',created_by_label:'the address "Bug"'})`);await open('s');assert.equal(group().disabled,true);assert.match(p.flat('board-task-body'),/came from outside, so it goes out by itself/);   // hub 1.261.0
  const plan=p.run(`bvBulkPlan('group',[one.w,one.o,one.g])`);same(plan.change.map(t=>t.id),['o','g']);same(plan.skip.map(x=>x[1]),['it waits for your yes first']);
  done=true;console.log('waits for a yes: ok');
})().catch(e=>{console.error(e);process.exit(1)});
