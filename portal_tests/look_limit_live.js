// node portal_tests/look_limit_live.js <hub address> <step> <json> (hub_tests/look_limit_cases.py runs it, one step after another, against its own local hub)
// Hub 1.273.0: Waiting for you: at most N (static/js/look-limit.js) in the real board.js and on its own, asking that hub over /api/rpc as the page does.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,step,json]=process.argv,at=JSON.parse(json||'{}');
(async()=>{
  const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button'}});let busy=0;
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  p.run('window=globalThis;innerWidth=390;history={state:null,replaceState(){},pushState(){}};removeEventListener=()=>{}');
  const make=p.document.createElement;p.document.createElement=t=>{const n=make(t);if(t==='select'){Object.defineProperty(n,'options',{configurable:true,get(){return n.children}});Object.defineProperty(n,'selectedOptions',{get(){return n.children.filter(o=>o.selected)}});
    Object.defineProperty(n,'value',{get(){const o=n.children.includes(n._pick)?n._pick:n.children.find(o=>o.selected)||n.children[0];return o?o.value:''},set(v){n._pick=n.children.find(o=>o.value===String(v))}})}return n};
  p.run("fmtMoney=x=>'$'+x.toFixed(2)");for(const f of ['usage-cost','plans','look-limit','board'])p.load('js/'+f+'.js');
  p.run('api=null;boardInsights=()=>{}');
  const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Authorization:'Bearer web-secret',Origin:'https://hub.test'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error||'HTTP '+r.status);return d};
  p.run('window').hubAsk=async(op,args)=>{busy++;try{return await ask(op,args)}finally{busy--}};
  p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');
  const tick=async()=>{for(let still=0;still<3;){await p.advance(1);await settle();await new Promise(r=>setTimeout(r,5));still=busy?0:still+1}};
  const flat=n=>p.walk(n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' ').replace(/\s+/g,' '),said=()=>p.run('toasts').join(' | ');
  const press=async(root,label)=>{const b=p.button(root,label);assert(b,label+' is there: '+flat(root).slice(0,1500));if(b.type==='submit'){let f=b;while(f.tag!=='form')f=f.parentNode;await f.onsubmit({preventDefault(){}})}else b.onclick({preventDefault(){}});await tick()};
  const selects=n=>p.walk(n).filter(x=>x.tag==='select'),named=(n,w)=>selects(n).find(x=>(x.getAttribute?.('aria-label')||x.attrs?.['aria-label'])===w);
  const label=(n,w)=>p.walk(n).find(x=>x.tag==='label'&&x.textContent.startsWith(w)),field=(n,w)=>{const l=label(n,w);return l&&l.children[l.children.length-1]};
  const steps={
    async settings(){
      const c=await p.run('lookMostSetting')(true);await tick();p.document.body.append(c.box);assert.match(flat(c.box),/agents start nothing new there/);const pick=field(c.box,'Waiting for you');
      assert(field(c.box,'At most').parentNode.hidden);pick.value='most';pick.onchange();assert(!field(c.box,'At most').parentNode.hidden);field(c.box,'At most').value='0';await assert.rejects(c.save(),/whole number from 1 to 50/);field(c.box,'At most').value='2';await c.save();
      assert.equal((await ask('look_limit_get')).most,2);
    },
    async project(){
      const box=p.document.createElement('div');p.document.body.append(box);await p.run('lookMostProject')(box,at.project);await tick();const pick=field(box,'Waiting for you');assert.equal(pick.children[0].textContent,'As the hub: at most 2');assert.equal(pick.value,'hub');
      pick.value='none';await press(box,'Save the number');assert.equal((await ask('look_limit_get',{project_id:at.project})).own,0);field(box,'Waiting for you').value='hub';await press(box,'Save the number');assert.equal((await ask('look_limit_get',{project_id:at.project})).own,null);
    },
    async board(){
      await p.run('boardRefresh()');await tick();const strip=p.nodes['board-look-most'];assert.match(flat(strip),new RegExp('In '+at.name+' 2 things wait for you \\(at most 2\\)\\. 1 task waits for a place\\.'));
      await press(strip,'Show them');const d=p.nodes['look-most-dialog'];assert(d.open);const links=p.walk(d).filter(x=>x.tag==='a');assert.deepEqual(links.map(a=>a.href).sort(),at.open.map(x=>'#board/task/'+x).sort());links[0].dispatchEvent?.({type:'click'});
    },
    async task(){
      p.run(`boardOpen(${JSON.stringify(at.task)})`);await tick();const b=p.nodes['board-task-body'];assert.match(flat(b),/Waits for a place 2 things in this project wait for you\. It goes out by itself/);await press(b,'Send it now');
      const t=await ask('board_task_get',{id:at.task});assert.equal(t.held,'');assert(t.events.some(e=>/Send it now/.test(e.text)));assert(!/Waits for a place/.test(flat(p.nodes['board-task-body'])));
    }};
  await steps[step]();console.log(step+' ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
