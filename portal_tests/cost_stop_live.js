// node portal_tests/cost_stop_live.js <hub address> <step> <json> (hub_tests/cost_stops_cases.py runs it, one step after another, against its own local hub)
// Hub 1.257.0: Stop at a price (static/js/cost-stop.js) in the real board.js, asking that hub over /api/rpc as the page does.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,step,json]=process.argv,at=JSON.parse(json||'{}');
(async()=>{
  const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button'}});let busy=0;
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  p.run('window=globalThis;innerWidth=390;history={state:null,replaceState(){},pushState(){}};removeEventListener=()=>{}');
  const make=p.document.createElement;p.document.createElement=t=>{const n=make(t);if(t==='select'){Object.defineProperty(n,'options',{configurable:true,get(){return n.children}});Object.defineProperty(n,'selectedOptions',{get(){return n.children.filter(o=>o.selected)}});
    Object.defineProperty(n,'value',{get(){const o=n.children.includes(n._pick)?n._pick:n.children.find(o=>o.selected)||n.children[0];return o?o.value:''},set(v){n._pick=n.children.find(o=>o.value===String(v))}})}return n};
  p.run("fmtMoney=x=>'$'+x.toFixed(2)");for(const f of ['usage-cost','plans','cost-stop','board'])p.load('js/'+f+'.js');
  p.run('api=null;boardInsights=()=>{}');
  const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Authorization:'Bearer web-secret',Origin:'https://hub.test'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error||'HTTP '+r.status);return d};
  p.run('window').hubAsk=async(op,args)=>{busy++;try{return await ask(op,args)}finally{busy--}};
  p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');
  const tick=async()=>{for(let still=0;still<3;){await p.advance(1);await settle();await new Promise(r=>setTimeout(r,5));still=busy?0:still+1}};
  const flat=n=>p.walk(n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' ').replace(/\s+/g,' '),said=()=>p.run('toasts').join(' | ');
  const press=async(root,label)=>{const b=p.button(root,label);assert(b,label+' is there: '+flat(root).slice(0,1500));if(b.type==='submit'){let f=b;while(f.tag!=='form')f=f.parentNode;await f.onsubmit({preventDefault(){}})}else b.onclick({preventDefault(){}});await tick()};
  const field=(root,text)=>{const l=p.walk(root).find(n=>n.tag==='label'&&n.textContent===text);assert(l,text+': '+flat(root));return l.children[l.children.length-1]};
  const open=async id=>{p.run(`boardOpen(${JSON.stringify(id)})`);await tick();return p.nodes['board-task-body']};
  const steps={
    async add(){
      p.run('boardAdd()');await tick();const d=p.nodes['board-add-dialog'];field(d,'Title').value=at.title;field(d,'Stop at $ (optional)').value='0.01';
      await press(d,'Add');assert.match(said(),/from \$0\.10 to \$1,000/);assert(d.open,'nothing was sent, and what was typed is there');
      field(d,'Stop at $ (optional)').value='1.5';await press(d,'Add');const l=await ask('board_list'),t=[...(l.items||[]),...Object.values(l.columns).flat()].find(x=>x.title===at.title);assert(t,said());assert.equal(t.cost.own,1.5);
      const b=await open(t.id);assert.match(flat(b),/All its tasks together: *nothing was counted yet, of \$1\.50/);
    },
    async set(){   // a run that is out and had no limit
      let b=await open(at.task);field(b,'Stop at $').value='1';await press(b,'Save limit');assert.match(said(),at.loose?/The run that is out now is not counted, so it stops at about \$1\.00 from the next one on/:/Saved: it stops at about \$1\.00\./);
      b=await open(at.task);if(at.loose){assert.match(flat(b),/The run that is out now is not counted: .* needs aihub-1\.97\.0\. The limit holds from the next one\. Start it again/)}else assert.doesNotMatch(flat(b),/is not counted/);
    },
    async lower(){const b=await open(at.task);assert.equal(field(b,'Stop at $').value,'2');field(b,'Stop at $').value='1';await press(b,'Save limit');assert.match(said(),/stops at about \$1\.00/);assert.equal((await ask('cost_view',{task:at.task})).cost.own,1)},
    async on(){
      const b=await open(at.task);assert.match(flat(b),/It stopped at about \$1\.\d\d\. Let it use some more/);await press(b,'Go on');assert.match(said(),/It goes on, with about \$1\.00 more/);
      assert.equal((await ask('board_task_get',{id:at.task})).status,'todo');const card=p.run('boardCard')(await ask('board_task_get',{id:at.task}));assert.match(flat(card),/About \$1\.\d\d of \$2\.\d\d used/);
    }};
  await steps[step]();console.log(step+' ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
