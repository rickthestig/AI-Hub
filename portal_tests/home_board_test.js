// Run with node portal_tests/home_board_test.js. No network or provider access.
// Home's own panels that wait in the picker (static/js/home.js, hub 1.285.0): each reads only what it needs, a failed read says so where it is
// needed with a Retry for that one, a panel that did not change is left alone, and what each row opens.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=name=>fs.readFileSync(__dirname+'/../static/js/'+name+'.js','utf8');
const {env:make,settle}=require('./portal_data_env.js');
const el=(tag,textContent='',cls='')=>({tag,textContent,cls,children:[],dataset:{},classList:{add(){}},setAttribute(){},append(...x){this.children.push(...x)}});
(async()=>{
  const p=make([],{ids:{'home-view':'section','home-overview':'div','home-state':'p','home-refresh':'button','page-header':'header'},pre:`currentView='home';var window=globalThis,on=[],opened=[],drawn=[],watch=null,broken=new Set(['list_projects']),mayNot=[];
    window.AIHubWidgets={arranged:()=>true,shown:()=>on,watch(fn){watch=fn},ready:Promise.resolve(),panels(page,map){for(const [id,n] of Object.entries(map)){let s=$('slot-'+id);if(!s){s=el('div');s.id='slot-'+id;$('home-view').append(s)}if(n.parentNode!==s){drawn.push(id);s.replaceChildren(n)}}}};
    function portalMay(op){return !mayNot.includes(op)}function portalDeadline(){}var BOARD_COLS=[['todo','To do']],BOARD_PILL={};
    function approvalsOpen(){opened.push('approvals')}function approvalsFocusOn(id){opened.push('focus '+id)}function openProject(id){opened.push('project '+id)}async function boardOpen(id){opened.push('task '+id)}function openHubSettings(t){opened.push(t)}
    function boardWorkerRow(w){return el('div',w.label)}function boardAdd(c){opened.push('add '+c.project)}
    auto=(op,a)=>{if(broken.has(op))throw Error('timeout');return {board_list:{columns:{todo:[{id:'q',title:'Check pickup',status:'todo',pickup:{alert:'unclaimed'}}],needs_you:[{id:'n',title:'Answer me',status:'needs_you'}],underway:[{id:'r',title:'Runs',status:'underway'}]}},
      decision_inbox:{incidents:[{key:'deploy:p',what:'Review release',kind:'deploy',repeats:2}],deferred:[{key:'later:x',what:'Later one',deferred_until:9e9}]},approvals_inbox:{waiting:[{id:'abc',what:'Deploy now',kind:'deploy'}]},
      board_insights:{workers:[{label:'eg'}],runs:[{id:'r',title:'Runs',elapsed:65,phase:'build'}],checks:[{project:'Project',stale:true,count:1,revision:4}],control:{running:false,parallel:2,review:'leader',max_fixes:1,controller:{backend:'none'},fallback:{backend:'none'}}},
      board_settings:{},home:0,      list_projects:[{id:'p',name:'Recovered',updated:5}],deploy_pipelines:{projects:Array.from({length:6},(_,i)=>({project:'d'+i,name:'Release '+i,revision:i,homes:[{state:i===5?'failed':'live',failed_step:i===5?'tested':''}]}))}}[op]};`});
  const plain=p.document.createElement;p.document.createElement=t=>{const n=plain(t);n.isEqualNode=o=>p.flat(o)===p.flat(n);return n};
  p.load('js/home.js');p.load('js/home-calm.js');
  const asked=()=>[...p.run('calls').splice(0)].map(c=>c[0]).sort(),has=t=>p.flat('home-view').includes(t),press=t=>p.walk(p.nodes['home-view']).find(n=>n.tag==='button'&&p.flat(n).includes(t)).onclick(),opened=()=>[...p.run('opened').splice(0)];
  const go=async ids=>{p.run('on='+JSON.stringify(ids)+';calls.length=0');await p.run('homeRefresh()');await settle()};
  // One widget: one read. An empty Home: none at all.
  await go(['home-deploys']);assert.deepEqual(asked(),['deploy_pipelines']);assert(has('Release 5')&&has('Failed at tested'));
  await go([]);assert.deepEqual(asked(),[]);
  // A failed read says so where it is needed, and Retry asks for that one only.
  await go(['home-recent','home-totals']);assert.deepEqual(asked(),['approvals_inbox','board_list','list_projects']);
  assert(has("We couldn't load projects.")&&p.nodes['home-state'].textContent==='Some parts could not load.');p.run('broken.clear()');
  await press('Retry');await settle();assert.deepEqual(asked(),['list_projects']);assert(has('Recovered')&&!has("couldn't load"));
  await press('New task');await settle();assert.deepEqual(opened(),['add p']);asked();
  // A panel that shows the same is not touched; one that changed is.
  p.run('drawn.length=0');await go(['home-recent','home-totals']);assert.deepEqual([...p.run('drawn')],[]);asked();
  // Everything that waits, by kind; each row opens its own thing. The decisions stand in for the approvals.
  p.run('function approvalsDecisionOpen(k){opened.push(k)}');await go(['home-attention']);
  assert(!asked().includes('approvals_inbox'));for(const t of ['Approvals (1)','Tasks (2)','Failed deployments (1)','Checks to run again (1)','Deferred (1)','No worker has taken it yet'])assert(has(t),t);
  await press('Review release');await press('Release 5');await press('Answer me');await settle();assert.deepEqual(opened(),['deploy:p','project d5','task n']);p.run("currentView='home'");
  p.run("mayNot=['decision_inbox'];for(const k in homeData){delete homeData[k];delete homeState[k]}");await go(['home-attention']);assert(has('Deploy now'));await press('Deploy now');assert.deepEqual(opened(),['focus abc','approvals']);
  // Running, the queue (what runs or needs you is not in it), checks and the board's own state.
  p.run("mayNot=[]");await go(['home-running','home-queue','home-checks','home-systems']);asked();
  assert(has('1m 05s')||has('1m 06s'));const queue=p.flat('slot-home-queue');assert.match(queue,/Waiting for pickup/);assert.doesNotMatch(queue,/Answer me|Runs/);assert(has('Retest')&&has('Paused')&&has('Not set up'));
  // Put on while Home is open: drawn, and what it needs is read.
  p.run("on=['home-running','home-recent'];watch()");await settle();assert(asked().includes('list_projects'));
  // Away from Home, or another page of widgets over it: nothing is read.
  p.run("currentView='board'");await go(['home-recent']);assert.deepEqual(asked(),[]);p.run("currentView='home';var wpShowing=()=>true");await go(['home-recent']);assert.deepEqual(asked(),[]);
  const env=p.env,box={dataset:{}};
  assert.equal(p.run("groupHome({columns:{needs_you:Array.from({length:9},()=>({status:'needs_you'}))}}).attention.items.length"),9);
  const board=source('board');
  const build=board.slice(board.indexOf('  const density=el('),board.indexOf('  const acts=',board.indexOf('  const density=el(')));
  const storage={getItem(){return this.value},setItem(k,v){this.value=v}};
  const render=()=>vm.runInNewContext('(()=>{'+build+' return density})()',{el,box,localStorage:storage});
  const field=render();field.value='compact';field.onchange();
  assert.equal(render().value,'compact');assert.equal(box.dataset.density,'compact');
  console.log('Panels of Home: one read each, a failed read with its Retry, what waits by kind, and the density of the board');
})().catch(e=>{console.error(e);process.exitCode=1});
