// node portal_tests/thinking_live.js <hub address> <step> <json> (hub_tests/thinking_cases.py runs it, one step after another, against its own local hub)
// Hub 1.268.0: how hard agents think (static/js/thinking.js) in the real board.js and on its own, asking that hub over /api/rpc as the page does.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,step,json]=process.argv,at=JSON.parse(json||'{}');
(async()=>{
  const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button'}});let busy=0;
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  p.run('window=globalThis;innerWidth=390;history={state:null,replaceState(){},pushState(){}};removeEventListener=()=>{}');
  const make=p.document.createElement;p.document.createElement=t=>{const n=make(t);if(t==='select'){Object.defineProperty(n,'options',{configurable:true,get(){return n.children}});Object.defineProperty(n,'selectedOptions',{get(){return n.children.filter(o=>o.selected)}});
    Object.defineProperty(n,'value',{get(){const o=n.children.includes(n._pick)?n._pick:n.children.find(o=>o.selected)||n.children[0];return o?o.value:''},set(v){n._pick=n.children.find(o=>o.value===String(v))}})}return n};
  p.run("fmtMoney=x=>'$'+x.toFixed(2)");for(const f of ['usage-cost','plans','cost-stop','thinking','board'])p.load('js/'+f+'.js');
  p.run('api=null;boardInsights=()=>{}');
  const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Authorization:'Bearer web-secret',Origin:'https://hub.test'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error||'HTTP '+r.status);return d};
  p.run('window').hubAsk=async(op,args)=>{busy++;try{return await ask(op,args)}finally{busy--}};
  p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');
  const tick=async()=>{for(let still=0;still<3;){await p.advance(1);await settle();await new Promise(r=>setTimeout(r,5));still=busy?0:still+1}};
  const flat=n=>p.walk(n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' ').replace(/\s+/g,' '),said=()=>p.run('toasts').join(' | ');
  const press=async(root,label)=>{const b=p.button(root,label);assert(b,label+' is there: '+flat(root).slice(0,1500));if(b.type==='submit'){let f=b;while(f.tag!=='form')f=f.parentNode;await f.onsubmit({preventDefault(){}})}else b.onclick({preventDefault(){}});await tick()};
  const selects=n=>p.walk(n).filter(x=>x.tag==='select'),named=(n,w)=>selects(n).find(x=>(x.getAttribute?.('aria-label')||x.attrs?.['aria-label'])===w);
  const steps={
    async rules(){
      const box=p.document.createElement('div');p.document.body.append(box);await p.run('thinkRules')(box);await tick();await press(box,'Suggest');assert((await ask('thinking_get')).kinds.every(k=>!k.level),'Suggest saves nothing');
      await press(box,'Save');assert.match(said(),/holds from the next work/);const got=Object.fromEntries((await ask('thinking_get')).kinds.map(k=>[k.id,k.level]));assert.equal(got.small,'low');assert.equal(got.review,'high');assert.equal(got.fix,'');
    },
    async add(){
      p.run('boardAdd()');await tick();const d=p.nodes['board-add-dialog'],t=p.walk(d).find(n=>n.tag==='label'&&n.textContent==='Title');t.children[t.children.length-1].value=at.title;named(d,'Thinking').value='highest';await press(d,'Add');
      const l=await ask('board_list'),x=[...(l.items||[]),...Object.values(l.columns).flat()].find(x=>x.title===at.title);assert(x,said());assert.equal(x.thinking.own,'highest');
    },
    async task(){
      p.run(`boardOpen(${JSON.stringify(at.task)})`);await tick();let b=p.nodes['board-task-body'];assert.match(flat(b),/Next time: low \(your rule for small tasks\)/);named(b,'Thinking').value='medium';await press(b,'Save thinking');
      assert.match(flat(p.nodes['board-task-body']),/Next time: medium \(you chose it for this task\)/);assert.match(flat(p.run('boardCard')(await ask('board_task_get',{id:at.task}))),/Thinking: medium/);
    },
    async ran(){p.run(`boardOpen(${JSON.stringify(at.task)})`);await tick();assert.match(flat(p.nodes['board-task-body']),/Its last run thinks at medium \(you chose it for this task\)/);assert.match(flat(p.run('boardCard')(await ask('board_task_get',{id:at.task}))),/Thinking: medium/)}};
  await steps[step]();console.log(step+' ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
