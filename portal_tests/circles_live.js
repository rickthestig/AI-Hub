// node portal_tests/circles_live.js <hub address> <step> <json> (hub_tests/circles_cases.py runs it, one step after another, against its own local hub)
// Hub 1.267.0: a run that goes in circles (static/js/circles.js) in the real board.js, asking that hub over /api/rpc as the page does.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,step,json]=process.argv,at=JSON.parse(json||'{}');
(async()=>{
  const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button','board-settings':'section'}});let busy=0;
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  p.run('window=globalThis;innerWidth=390;history={state:null,replaceState(){},pushState(){}};removeEventListener=()=>{}');
  const make=p.document.createElement;p.document.createElement=t=>{const n=make(t);if(t==='select'){Object.defineProperty(n,'options',{configurable:true,get(){return n.children}});Object.defineProperty(n,'selectedOptions',{get(){return n.children.filter(o=>o.selected)}});
    Object.defineProperty(n,'value',{get(){const o=n.children.includes(n._pick)?n._pick:n.children.find(o=>o.selected)||n.children[0];return o?o.value:''},set(v){n._pick=n.children.find(o=>o.value===String(v))}})}return n};
  p.run("fmtMoney=x=>'$'+x.toFixed(2)");for(const f of ['usage-cost','plans','cost-stop','circles','board'])p.load('js/'+f+'.js');
  p.run('api=null;boardInsights=()=>{}');
  const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Authorization:'Bearer web-secret',Origin:'https://hub.test'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error||'HTTP '+r.status);return d};
  p.run('window').hubAsk=async(op,args)=>{busy++;try{return await ask(op,args)}finally{busy--}};
  p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');
  const tick=async()=>{for(let still=0;still<3;){await p.advance(1);await settle();await new Promise(r=>setTimeout(r,5));still=busy?0:still+1}};
  const flat=n=>p.walk(n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' ').replace(/\s+/g,' '),said=()=>p.run('toasts').join(' | ');
  const press=async(root,label)=>{const b=p.button(root,label);assert(b,label+' is there: '+flat(root).slice(0,1500));if(b.type==='submit'){let f=b;while(f.tag!=='form')f=f.parentNode;await f.onsubmit({preventDefault(){}})}else b.onclick({preventDefault(){}});await tick()};
  const field=(root,text)=>{const l=p.walk(root).find(n=>n.tag==='label'&&n.textContent===text);assert(l,text+': '+flat(root));return l.children[l.children.length-1]};
  const open=async id=>{p.run(`boardOpen(${JSON.stringify(id)})`);await tick();return p.nodes['board-task-body']};
  const circle=async()=>(await ask('board_task_get',{id:at.task})).circle;
  const steps={
    async told(){const b=await open(at.task);assert.match(flat(b),/May be going in circles: ran npm test 6 times with the same error ?\. *Nothing is stopped/);assert.equal(p.button(b,'Go on'),undefined);
      const card=p.run('boardCard')(await ask('board_task_get',{id:at.task}));assert.match(flat(card),/May be going in circles/)},
    async on(){
      p.run('boardRefresh()');await tick();const l=await ask('board_list');assert(l.columns.needs_you.some(t=>t.id===at.task),'it stands in Needs you');assert.match(flat(p.run('boardCard')(l.columns.needs_you[0])),/Paused, because it goes in circles: ran `npm test` 9 times/);
      const b=await open(at.task),acts=p.nodes['board-task-actions'];assert.match(flat(b),/Going in circles The agent ran npm test 9 times with the same error/);for(const w of ['Back to To do','Review again'])assert.equal(p.button(acts,w),undefined,w);assert(p.button(acts,'Restart with current settings'));
      await press(b,'Go on');assert.match(said(),/It goes on\. You are not asked about this step again/);assert.equal((await circle()).state,'going');assert.match(flat(p.nodes['board-task-body']),/You let it go on\. Its computer hears it within half a minute/);
    },
    async note(){const b=await open(at.task);p.walk(b).find(n=>n.tag==='textarea'&&n.id==='circle-note').value='Look at the build file.';await press(b,'Send a note');assert.match(said(),/The agent gets your note/);assert.equal((await circle()).state,'noting')},
    async review(){const b=await open(at.task);await press(b,'Move to review');assert.match(said(),/What it has so far goes to review/);assert.equal((await circle()).state,'moving')},
    async stop(){const b=await open(at.task);await press(b,'Stop');assert.match(said(),/The task needs you with what it said last/);assert.equal((await circle()).state,'stopping')},
    async setting(){
      const root=p.nodes['board-settings'];root.append(p.document.createElement('div'));p.run('boardSettings()');await tick();const l=p.walk(root).find(n=>n.tag==='label'&&/^When an agent goes in circles/.test(n.textContent||''));assert(l,'the choice is there');const s=l.children[l.children.length-1];assert.equal(s.value,'ask');s.value='tell';await press(root,'Save settings');assert.match(said(),/Board settings saved/);
    }};
  await steps[step]();console.log(step+' ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
