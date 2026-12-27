// node portal_tests/first_plan_test.js [<hub address> <json>] (hub_tests/first_plan_cases.py runs it, alone and against its own local hub)
// Hub 1.331.0: Say what you want to make (static/js/first-plan.js) on a stand-in page. Alone: the questions, no writer, what is refused, a late answer, steps moved, taken
// out and put back, a limit that can't be empty, what stands there afterwards. With a hub: from the first word to a project whose first step is out.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
function page(){
  const p=env([],{now:Date.now(),ids:{'new-project':'button','connections-tab':'button','project-dialog':'dialog','project-dialog-title':'h2'},pre:"var window=globalThis;var portalMay=()=>true;var said=[],opened=[];function refresh(){return Promise.resolve()}function openProject(id){opened.push(['project',id])}function boardOpen(id){opened.push(['task',id])}function connections(){opened.push(['connect'])}var ptOpen=k=>{opened.push(['tool',k])},leadMay=()=>true;"});
  p.load('js/first-plan.js');p.run("notice=(t,bad,o)=>{said.push([t,!!bad]);globalThis.undo_=o&&o.action&&o.action.run}");return p;
}
const [,,url,json]=process.argv;
const PLAN={name:'Recipes',goal:'A page.',steps:[{title:'One',detail:'d1',check:'c1'},{title:'Two <b>',detail:'d2',check:'c2'},{title:'Three',detail:'d3',check:''}],guesses:['No accounts.'],later:['Pictures.']};
const IDEA={id:'fp_1',answers:{what:'A page with recipes',kind:'site',whom:'',done:''},state:'ready',why:'',writer:'',plan:PLAN,project:'',item:'',at:1,making:null};
const LOOK={kinds:[{id:'site',label:'A website or web page'},{id:'app',label:'An app or a tool'}],whom:[{id:'me',label:'Just me'}],usd:{offers:[2,5,10],first:5},steps:4,writers:[],last:null};
async function alone(){
  const p=page(),answers={};p.env.answer_=(op,a)=>{const f=answers[op];return typeof f==='function'?f(a):f};p.run('auto=(op,a)=>answer_(op,a)');const box=()=>p.nodes['fp-dialog'],flat=()=>p.flat(box());
  const press=async(label,n=0)=>{const all=box().querySelectorAll('button').filter(b=>b.textContent===label);assert(all[n]&&!all[n].disabled,label+' in '+flat());p.fire(all[n],'click');await settle()},sent=op=>p.run(`calls.filter(c=>c[0]==='${op}').map(c=>JSON.parse(JSON.stringify(c[1])))`),type=(id,v)=>{const n=p.nodes[id];n.value=v;n.oninput&&n.oninput()};
  // The questions. Only the first is needed, and with no writer the usual steps are what there is.
  answers.first_plan_look=()=>LOOK;p.run('fpOpen()');await settle();assert.match(flat(),/What it should be or do/);assert.match(flat(),/No computer of yours can write one now/);
  await press('Show me a plan');assert.match(flat(),/Say in a few words/);same(sent('first_plan_plain'),[]);
  type('fp-what','A page with recipes');const kind=box().querySelectorAll('input').find(i=>i.value==='site');kind.checked=true;kind.onclick();answers.first_plan_plain=()=>{throw Error('The hub is busy')};await press('Show me a plan');assert.match(flat(),/The hub is busy/);assert.equal(p.nodes['fp-what'].value,'A page with recipes');
  answers.first_plan_plain=()=>IDEA;await press('Show me a plan');same(sent('first_plan_plain').pop(),{answers:{what:'A page with recipes',kind:'site',whom:'',done:''},id:''});
  // The plan: guesses on top, text as text, nothing made yet.
  assert.match(flat(),/No accounts\./);assert.match(flat(),/Nothing is made yet/);assert.match(flat(),/Good after that: Pictures\./);const titles=()=>box().querySelectorAll('.fp-step').map(li=>li.children[0].value);same(titles(),['One','Two <b>','Three']);
  await press('Down');same(titles(),['Two <b>','One','Three']);await press('Take out',2);same(titles(),['Two <b>','One']);p.run('undo_()');await settle();same(titles(),['Two <b>','One','Three']);
  await press('Add a step');assert.equal(box().querySelectorAll('button').find(b=>b.textContent==='Add a step').disabled,true);await press('Make it and start');assert.match(flat(),/Step 4 has no words yet/);same(sent('first_plan_make'),[]);type('fp-step-3','Four');
  // The limit can't be left out.
  type('fp-usd','');await press('Make it and start');assert.match(flat(),/Say about how much it may use/);type('fp-usd','7.5');assert.match(flat(),/All steps together stop at about \$7\.50/);type('fp-name','Mine');
  // Closed, a look that fails, and back: what was changed is there. So it is after a look at the answers.
  await press('Close');answers.first_plan_look=()=>{throw Error('Offline')};p.run('fpOpen()');await settle();assert.match(flat(),/cannot be opened now: Offline/);answers.first_plan_look=()=>({...LOOK,last:IDEA});await press('Try again');assert.equal(p.nodes['fp-name'].value,'Mine');same(titles(),['Two <b>','One','Three','Four']);
  await press('Change my answers');await press('Back to the plan');assert.equal(p.nodes['fp-name'].value,'Mine');type('fp-usd','7.5');
  answers.first_plan_get=()=>IDEA;answers.first_plan_make=()=>{throw Error('That name is taken')};await press('Make it, start later');assert.match(flat(),/That name is taken/);assert.equal(p.nodes['fp-name'].value,'Mine');
  // Stopped halfway: its project is there, so its name and goal stand, and both buttons work again.
  answers.first_plan_get=()=>({...IDEA,project:'pr',making:{name:'Was mine',goal:'G'}});answers.first_plan_make=()=>{throw Error('Busy')};await press('Make it, start later');assert.match(flat(),/Busy/);assert.match(flat(),/Its project is there already/);assert.equal(p.nodes['fp-name'].value,'Was mine');assert.equal(p.nodes['fp-name'].readOnly,true);assert(!box().querySelectorAll('button').some(b=>b.textContent==='Change my answers'));
  answers.first_plan_make=()=>({...IDEA,state:'made',project:'pr',item:'bt'});let after={gone:false,project:'pr',name:'Mine',item:'bt',status:'underway',paused:true,usd:7.5,used:0,tasks:[{id:'a',title:'One',status:'todo'}],note:'',goes:'',busy:false,why:'No agent is on the roster',where:'agents'};answers.first_plan_after=()=>after;
  await press('Make it, start later');same(sent('first_plan_make').pop(),{id:'fp_1',name:'Was mine',goal:'G',steps:[{title:'Two <b>',detail:'d2',check:'c2'},{title:'One',detail:'d1',check:'c1'},{title:'Three',detail:'d3',check:''},{title:'Four',detail:'',check:''}],usd:7.5,start:false});
  assert.match(flat(),/Mine is there/);assert.match(flat(),/Nothing runs yet/);answers.board_task_set=()=>({});answers.board_task_set=()=>{throw Error('Not now')};await press('Start now');assert.match(flat(),/Not now/);
  // It goes on looking, also after a press or a look that failed, and keeps the page then.
  const keep=after;answers.first_plan_after=()=>{throw Error('Offline')};await p.advance(7000);await settle();assert.match(flat(),/Open the project/);answers.first_plan_after=()=>after;after={...keep,tasks:[{id:'a',title:'One',status:'done'},{id:'b',title:'Two',status:'todo'}],paused:false,goes:'Laptop'};await p.advance(14000);await settle();assert.match(flat(),/The next step goes to Laptop/);after=keep;await p.advance(14000);await settle();
  answers.board_task_set=()=>({});after={...after,paused:false};await press('Start now');same(sent('board_task_set').pop(),{id:'bt',paused:false});assert.match(flat(),/No agent can start yet: No agent is on the roster/);await press('Connect a computer');same(p.run('opened'),[['connect']]);assert.equal(box().open,false);
  // Opened again: a fresh start; a slow answer of before never draws over it.
  answers.first_plan_look=()=>undefined;p.run('fpOpen()');await settle();p.run('fpOpen()');await settle();const held=p.run('held.first_plan_look');held[held.length-1].y(LOOK);await settle();held[held.length-2].y({...LOOK,last:IDEA});await settle();assert.match(flat(),/What it should be or do/);assert.equal(p.nodes['fp-what'].value,'');
  // Left halfway, it is there again; one that failed says why and keeps what was said.
  p.run('fpClose()');p.run("fp.step=''");answers.first_plan_look=()=>({...LOOK,last:{...IDEA,state:'failed',why:'No plan left',plan:null}});p.run('fpOpen()');await settle();assert.match(flat(),/did not work out: No plan left/);assert.equal(p.nodes['fp-what'].value,'A page with recipes');
  // Writing: a stop that fails does not end the looking.
  const w={...IDEA,state:'working',writer:'small',plan:null};answers.first_plan_look=()=>({...LOOK,last:w});p.run("fp.at='';fpOpen()");await settle();assert.match(flat(),/small is writing your plan/);answers.first_plan_stop=()=>{throw Error('No answer')};await press('Stop');assert.match(flat(),/No answer/);answers.first_plan_get=()=>IDEA;await p.advance(5000);await settle();assert.match(flat(),/What it guessed/);
  // Thrown away: nothing of it stays.
  answers.first_plan_forget=()=>({forgotten:true});await press('Change my answers');await press('Throw this idea away');same(sent('first_plan_forget'),[{id:'fp_1'}]);assert.equal(p.nodes['fp-what'].value,'');
  assert(p.nodes['fp-instead'],'the empty project points here');await press('Start with an empty project');assert.equal(box().open,false);
  console.log('Say what you want to make: questions, plan, limit, afterwards');
}
async function live(){
  const at=JSON.parse(json);let busy=0;const rpc=async(op,args,auth={Authorization:'Bearer web-secret'})=>{busy++;try{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',...auth},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d}finally{busy--}};
  const p=page();Object.assign(p.env,{hubAsk:(op,a)=>rpc(op,JSON.parse(JSON.stringify(a||{})))});p.run('api=(op,a)=>hubAsk(op,a)');const box=()=>p.nodes['fp-dialog'],flat=()=>p.flat(box());
  const tick=async()=>{for(let still=0;still<4;){await settle();await new Promise(r=>setTimeout(r,10));still=busy?0:still+1}},press=async(label,n=0)=>{const all=box().querySelectorAll('button').filter(b=>b.textContent===label);assert(all[n]&&!all[n].disabled,label+' in '+flat());p.fire(all[n],'click');await tick()},type=(id,v)=>{const n=p.nodes[id];n.value=v;n.oninput&&n.oninput()};
  p.run('fpOpen()');await tick();type('fp-what','A page with our family recipes');await press('Show me a plan');assert.match(flat(),/Waiting for small on/);
  const [w]=(await rpc('prompt_handoffs_poll',{},at.writer)).waiting,h=await rpc('prompt_handoff_claim',{handoff_id:w.id,lease:true},at.writer);await rpc('prompt_handoff_reply',{handoff_id:h.id,reply:JSON.stringify(at.plan),failed:false},at.writer);
  await p.advance(3000);await tick();assert.match(flat(),/What it guessed/);type('fp-name','Family recipes, all of them');await press('Down');await press('Add a step');type('fp-step-2','Print one');type('fp-usd','7.5');
  await press('Make it and start');assert.match(flat(),/Family recipes, all of them is there/);assert.match(flat(),/No agent can start yet/);assert.match(flat(),/Print one/);assert(!p.run('said.some(x=>x[1])'));console.log('live ok');process.exit(0);
}
(url?live():alone()).catch(e=>{console.error(e);process.exit(1)});
