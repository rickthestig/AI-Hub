// node portal_tests/plan_room_live.js <hub address> <step> <json> (hub_tests/plan_room_cases.py runs it, one step after another, against its own local hub)
// Hub 1.274.0: When there is room (static/js/plan-room.js) in the real board.js and on its own, asking that hub over /api/rpc as the page does.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,step,json]=process.argv,at=JSON.parse(json||'{}');
(async()=>{
  const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button'}});let busy=0;
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  p.run('window=globalThis;innerWidth=390;history={state:null,replaceState(){},pushState(){}};removeEventListener=()=>{}');
  const make=p.document.createElement;p.document.createElement=t=>{const n=make(t);if(t==='select'){Object.defineProperty(n,'options',{configurable:true,get(){return n.children}});Object.defineProperty(n,'selectedOptions',{get(){return n.children.filter(o=>o.selected)}});
    Object.defineProperty(n,'value',{get(){const o=n.children.includes(n._pick)?n._pick:n.children.find(o=>o.selected)||n.children[0];return o?o.value:''},set(v){n._pick=n.children.find(o=>o.value===String(v))}})}return n};
  p.run("fmtMoney=x=>'$'+x.toFixed(2)");for(const f of ['usage-cost','plans','look-limit','send-later','plan-room','week','board'])p.load('js/'+f+'.js');
  p.run('api=null;boardInsights=()=>{}');
  const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Authorization:'Bearer web-secret',Origin:'https://hub.test'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error||'HTTP '+r.status);return d};
  p.run('window').hubAsk=async(op,args)=>{busy++;try{return await ask(op,args)}finally{busy--}};
  p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');
  const tick=async()=>{for(let still=0;still<3;){await p.advance(1);await settle();await new Promise(r=>setTimeout(r,5));still=busy?0:still+1}};
  const flat=n=>p.walk(n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' ').replace(/\s+/g,' '),said=()=>p.run('toasts').join(' | ');
  const press=async(root,label)=>{const b=p.button(root,label);assert(b,label+' is there: '+flat(root).slice(0,1500));if(b.type==='submit'){let f=b;while(f.tag!=='form')f=f.parentNode;await f.onsubmit({preventDefault(){}})}else b.onclick({preventDefault(){}});await tick()};
  const selects=n=>p.walk(n).filter(x=>x.tag==='select'),named=(n,w)=>selects(n).find(x=>(x.getAttribute?.('aria-label')||x.attrs?.['aria-label'])===w);
  const label=(n,w)=>p.walk(n).find(x=>x.tag==='label'&&x.textContent.startsWith(w)),field=(n,w)=>{const l=label(n,w);return l&&l.children[l.children.length-1]};
  const box=(n,w)=>p.walk(n).find(x=>x.tag==='label'&&flat(x).includes(w))?.children.find(x=>x.tag==='input');
  const steps={
    async empty(){
      for(const id of ['settings-pane-tasks'])if(!p.nodes[id]){const n=p.document.createElement('section');n.id=id;p.document.body.append(n)}
      p.run("settingsPanel=(k,id,t,s)=>{const n=el('section');n.id=id;n.append(el('h3',t),el('p',s));$('settings-pane-'+k).append(n);return n}");
      await p.run('roomLoad()');await tick();const s=flat(p.document.getElementById('room-settings'));assert.match(s,/Claude Code/);assert.match(s,/Nothing is marked yet/);assert.match(flat(p.document.getElementById('settings-room')),/Until you tick one, nothing you mark goes out/);
    },
    async add(){
      p.run('boardAdd()');await tick();const d=p.nodes['board-add-dialog']||p.document.querySelectorAll('dialog').find(x=>x.open),on=box(d,'When there is room');assert(on);assert(on.type==='checkbox');
      const last=field(d,'Or from this day');assert(last.parentNode.hidden);on.checked=true;on.onchange();for(const f of on._listeners?.change||[])f({});await tick();assert(!last.parentNode.hidden);
      field(d,'Title').value=at.title;last.value='2020-01-01';await press(d,'Add');assert.match(said(),/Pick a day after today/);last.value='';await press(d,'Add');
      const t=(await ask('board_list')).items.find(x=>x.title===at.title);assert(t);assert(t.room.own);
    },
    async task(){
      await p.run('boardRefresh()');await tick();p.run(`boardOpen(${JSON.stringify(at.task)})`);await tick();const b=p.nodes['board-task-body'],s=flat(b);assert.match(s,/When there is room/);assert.match(s,/no plan may be used this way yet/);
      assert.match(p.run('boardLabel')(await ask('board_task_get',{id:at.task})),/When there is room/);
      const on=box(b,'When there is room');assert(on.checked);on.checked=false;on.onchange();await press(b,'Save');assert.equal((await ask('board_task_get',{id:at.task})).room,null);
      await p.run('boardRefresh()');await tick();p.run(`askChoice=async()=>'on'`);assert.equal(await p.run('roomBulk')([p.run('boardTasks').get(at.task)]),true);assert.match(said(),/No plan may be used this way yet/);assert((await ask('board_task_get',{id:at.task})).room.own);
    },
    async settings(){
      await steps.empty.call(null).catch(()=>{});await p.run('roomLoad()');await tick();const s=p.document.getElementById('room-settings');assert.match(flat(s),/Week: \d+ percent left, resets/);assert.match(flat(s),/1 task or routine is marked/);
      box(s,'Claude Code').checked=true;box(s,'Only at these hours').checked=true;box(s,'Only at these hours').onchange();assert(s._unsaved());await press(s,'Save');assert.match(said(),/goes out when there is room/);assert(!s._unsaved());
      let g=await ask('plan_room_get');assert.deepEqual(g.hours,{start:'22:00',end:'07:00'});const only=box(s,'Only at these hours');assert(only.checked);only.checked=false;only.onchange();await press(s,'Save');g=await ask('plan_room_get');assert.equal(g.hours,null);assert.deepEqual(g.ticked,['agent:claude']);
    },
    async week(){
      const g=await ask('week_runs',{tz:'UTC'}),n=p.document.createElement('div');p.run('weekDraw')(n,g,()=>{});assert.match(flat(n),new RegExp('When there is room .*'+at.name));assert(p.button(n,at.name));
      const u=await ask('upcoming_runs',{hours:48});assert(u.when_room.some(x=>x.name===at.name));
    },
    async go(){
      p.run(`boardOpen(${JSON.stringify(at.task)})`);await tick();const b=p.nodes['board-task-body'];await press(b,'Send it now');const t=await ask('board_task_get',{id:at.task});assert(!t.room?.waits,JSON.stringify(t.room));
    }};
  await steps[step]();console.log(step+' ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
