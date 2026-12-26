// node portal_tests/people_tasks_live.js <hub address> <step> <json> (hub_tests/people_tasks_cases.py runs it, one step after another, against its own local hub)
// Hub 1.259.0: tasks for people (static/js/people-tasks.js) in the real board.js, and a person's own page (me-people-tasks.js), asking that hub over /api/rpc as the pages do.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,step,json]=process.argv,at=JSON.parse(json||'{}'),esc=t=>t.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
(async()=>{
  const p=env([],{now:Date.now(),pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button'}});let busy=0;
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  p.run('window=globalThis;innerWidth=390;history={state:null,replaceState(){},pushState(){}};removeEventListener=()=>{};said=[];notice=(t,e,o)=>{toasts.push(t);said.push(o||null)};askForm=async o=>{asked.push(o);return answer(o)};askChoice=askForm');
  const make=p.document.createElement;p.document.createElement=t=>{const n=make(t);if(t==='select'){Object.defineProperty(n,'options',{configurable:true,get(){return n.children}});Object.defineProperty(n,'selectedOptions',{get(){return n.children.filter(o=>o.selected)}});
    Object.defineProperty(n,'value',{get(){const o=n.children.includes(n._pick)?n._pick:n.children.find(o=>o.selected)||n.children[0];return o?o.value:''},set(v){n._pick=n.children.find(o=>o.value===String(v))}})}return n};
  const auth=at.cookie?{Cookie:at.cookie}:{Authorization:'Bearer web-secret'};
  const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',...auth},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error||'HTTP '+r.status);return d};
  const tick=async()=>{for(let still=0;still<3;){await p.advance(1);await settle();await new Promise(r=>setTimeout(r,5));still=busy?0:still+1}};
  const flat=n=>p.walk(n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' ').replace(/\s+/g,' '),said=()=>p.run('toasts').join(' | ');
  const press=async(root,label)=>{const b=p.button(root,label);assert(b,label+' is there: '+flat(root).slice(0,1500));if(b.type==='submit'){let f=b;while(f.tag!=='form')f=f.parentNode;f.onsubmit({preventDefault(){}})}else b.onclick({preventDefault(){}});await tick()};
  const field=(root,text)=>{const l=p.walk(root).find(n=>n.tag==='label'&&n.textContent===text);assert(l,text+': '+flat(root));return l.children[l.children.length-1]};
  p.run('window').hubAsk=async(op,args)=>{busy++;try{return await ask(op,args)}finally{busy--}};
  const own=['empty','own','quiet'].includes(step);
  if(own){p.run("for(const [i,t] of [['me-people-panel','section'],['me-people-h','h2'],['me-people-tasks','div']]){const x=el(t);x.id=i;(i==='me-people-panel'?document.body:$('me-people-panel')).append(x)}$('me-people-panel').hidden=true;button=(t,c,f)=>{const b=el('button',t,c);b.onclick=busyHandler(b,f);return b}");}
  else{p.run("fmtMoney=x=>'$'+x.toFixed(2)");for(const f of ['usage-cost','plans','cost-stop','people-tasks','board','board-edit','board-views'])p.load('js/'+f+'.js')}
  p.run('api=null;boardInsights=()=>{};api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');
  if(own){p.load('js/people-tasks.js');p.load('js/me-people-tasks.js');await tick()}
  const board=async()=>{p.run('pplState.at=0;boardRefresh()');await tick();return p.nodes['ppl-strip']};
  const card=()=>flat(p.run('boardCard')(p.run('boardTasks').get(at.work)));   // as the board draws it, also where a long To do is folded
  const steps={
    async give(){   // a person to do it by a day, and agent work that waits: the strip, the card and the task's own pop-up say so
      let s=await board();assert.match(flat(s),/Nothing waits for a person/);await press(s,'Give someone a task');const d=p.nodes['ppl-give-dialog'];
      field(d,'What').value=at.words;const who=field(d,'Who');assert.equal(p.walk(who).filter(x=>x.tag==='option'&&x.textContent===at.name).length,1,flat(who));who.value=at.user;who.onchange();p.button(d,'Tomorrow').onclick();
      const w=p.walk(d).find(x=>x.classList&&x.classList.contains('be-waits'));for(const i of p.walk(w).filter(x=>x.tag==='input'))i.checked=i._task===at.work;await press(d,'Give task');assert.equal(said(),`Given to ${at.name}. It is on their own page, under Your tasks.`);assert(!d.open);
      s=await board();assert.match(flat(s),new RegExp(`${at.words} ${esc(at.name)} . tomorrow . 1 agent task waits for this`));assert.match(card(),new RegExp('Waits for '+esc(at.name)));
      p.run(`boardOpen(${JSON.stringify(at.work)})`);await tick();assert.match(flat(p.nodes['board-task-body']),new RegExp(`Waits for a person ${esc(at.name)}: ${at.words}`));
    },
    async own(){const b=p.nodes['me-people-tasks'];assert.equal(p.nodes['me-people-panel'].hidden,false,said());assert.match(flat(b),new RegExp(`${at.words} By tomorrow`));assert.match(flat(b),/1 agent task waits until you are done/);p.run("answer=async()=>({answer:'It is 312 cm'})");await press(b,'Done')},
    async empty(){assert.equal(p.nodes['me-people-panel'].hidden,true)},
    async quiet(){assert.match(flat(p.nodes['me-people-tasks']),new RegExp(`Nothing waits for you\\. Done \\(1\\) ${at.words} ?: It is 312 cm`))},
    async after(){   // it is gone from the strip, and the work goes on; then one for yourself, ticked and put back
      let s=await board();assert.doesNotMatch(flat(s.children.find(x=>x.id==='ppl-fold')||s),new RegExp(at.words));assert.doesNotMatch(card(),/Waits for (a person|Person)/);
      await press(s,'Give someone a task');const d=p.nodes['ppl-give-dialog'];field(d,'What').value='Mine '+at.words;await press(d,'Give task');s=await board();
      const row=()=>p.walk(s).find(x=>x.classList&&x.classList.contains('ppl-row'));p.walk(row()).find(x=>x.classList&&x.classList.contains('ppl-tick')).onclick();await tick();assert(!row(),flat(s));
      p.run('said').at(-1).action.run();await tick();assert.match(flat(row()),new RegExp('Mine '+at.words));
    }};
  await steps[step]();console.log(step+' ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
