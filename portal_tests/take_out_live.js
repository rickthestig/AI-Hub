// node portal_tests/take_out_live.js <hub address> <json> (hub_tests/take_out_cases.py runs it against its own local hub)
// Hub 1.271.0: a finished task opened in the real board.js, its work taken back out with a choice for the file that later work changed, approved on the real hub, and put back.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,json]=process.argv,at=JSON.parse(json);
(async()=>{
  const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button','board-settings':'section'}});let busy=0;
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  p.run('window=globalThis;innerWidth=390;history={state:null,replaceState(){},pushState(){}};removeEventListener=()=>{};decided=[];approvalsDecisionOpen=async k=>{decided.push(k)}');
  const make=p.document.createElement;p.document.createElement=t=>{const n=make(t);if(t==='select'){Object.defineProperty(n,'options',{configurable:true,get(){return n.children}});Object.defineProperty(n,'selectedOptions',{get(){return n.children.filter(o=>o.selected)}});
    Object.defineProperty(n,'value',{get(){const o=n.children.includes(n._pick)?n._pick:n.children.find(o=>o.selected)||n.children[0];return o?o.value:''},set(v){n._pick=n.children.find(o=>o.value===String(v))}})}return n};
  for(const f of ['usage-cost','plans','cost-stop','circles','take-out','board'])p.load('js/'+f+'.js');p.run('api=null;boardInsights=()=>{}');
  const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Authorization:'Bearer web-secret',Origin:'https://hub.test'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error||'HTTP '+r.status);return d};
  p.run('window').hubAsk=async(op,args)=>{busy++;try{return await ask(op,args)}finally{busy--}};p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');
  const tick=async()=>{for(let still=0;still<3;){await p.advance(1);await settle();await new Promise(r=>setTimeout(r,5));still=busy?0:still+1}};
  const flat=n=>p.flat(n).replace(/ \| /g,' ').replace(/\s+/g,' '),press=async(root,label)=>{const b=p.button(root,label);assert(b,label+' is there: '+flat(root).slice(0,1500));b.onclick({preventDefault(){}});await tick()};
  const open=async()=>{p.run(`boardOpen(${JSON.stringify(at.task)})`);await tick()};
  await open();await press('board-task-body','Take this work back out');let s=flat('take-out-body');assert(/1 file needs your choice/.test(s)&&/by Later one/.test(s)&&/note\.txt changed back/.test(s),s);assert.equal(p.button('take-out-actions','Make the change').disabled,true);
  const r=p.walk(p.nodes['take-out-body']).find(n=>n.tag==='input'&&n.value==='leave');r.checked=true;r.onchange();await press('take-out-actions','Make the change');
  const change=p.run('decided')[0];assert(/^change:/.test(change),p.run('toasts').join());assert(/waits for a yes/.test(flat('board-task-body')),p.run('toasts').join());await ask('approval_approve',{id:change});
  await open();s=flat('board-task-body');assert(/Taken back out in revision \d+/.test(s),s);assert(/Taken back out in revision/.test(flat(p.run('boardCard')(await ask('board_task_get',{id:at.task})))));
  await press('board-task-body','Put it back');assert(/note\.txt changed back/.test(flat('take-out-body')));await press('take-out-actions','Make the change');await ask('approval_approve',{id:p.run('decided')[1]});await open();assert(p.button('board-task-body','Take this work back out'),'it can be taken out again');
  console.log('ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
