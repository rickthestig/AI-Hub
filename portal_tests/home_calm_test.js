// node portal_tests/home_calm_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.196.0 (UI-01, UI-07, UX-HOME; static/js/home-calm.js) against a stand-in page: what goes in Needs attention, Continue and Recent
// changes; first use; "caught up" only after good reads; a failed read shows in its own part with a Retry that reads only that source;
// and the classic Home hands its refresh over while Simpler Home is on.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const read=name=>fs.readFileSync(__dirname+'/../static/js/'+name+'.js','utf8');
const {nodes,mk,walk,text,same}=require('./stand_in_dom.js')();
const now=Date.now()/1000;
const store={value:'simple',getItem(){return this.value},setItem(k,v){this.value=v}};
const box=mk('div');box.id='home-overview';box.contains=n=>walk(box).includes(n);
const state=mk('p');state.id='home-state';const refreshBtn=mk('button');refreshBtn.id='home-refresh';
const head=mk('div',undefined,'panel-heading');head.append(state,refreshBtn);
const header=mk('header');header.id='page-header';const acts=mk('div',undefined,'actions');header.append(acts);
let broken=new Set(['deploy_pipelines']),calls=[];
const data={
  board_list:{columns:{todo:[{id:'q',title:'Queued one',status:'todo',updated:now-50}],underway:[{id:'u',title:'Running one',status:'underway',updated:now-30,pickup:{alert:'unclaimed',since:now-600}}],
    needs_you:[{id:'n',title:'Answer ready',status:'needs_you',result:'ok',updated:now-10}],done:[{id:'d',title:'Done one',status:'done',updated:now-5}]}},
  decision_inbox:{incidents:[{key:'deploy:p',what:'Release 2',kind:'deploy',repeats:1}],deferred:[]},
  board_insights:{workers:[{label:'eg-server',age:30,ready:true,busy:0},{label:'old',age:99999}],checks:[{project:'P',stale:true,revision:4}],control:{running:true}},
  list_projects:[{id:'p',name:'Project P',revision:4,updated:now-100}]};
const env={el:mk,$:id=>nodes[id],document:{body:mk('body'),activeElement:null,querySelector:sel=>sel==='#page-header .actions'?acts:null,addEventListener(){}},
  localStorage:store,currentView:'home',scrollY:0,portalWho:async()=>({}),portalMay:op=>op!=='approvals_inbox',portalDeadline(){},
  run:f=>async()=>f(),timeEl:t=>mk('time'),homeRow:(t,d,badge,fn)=>{const b=mk('button',undefined,'home-row');b.append(mk('strong',t),mk('small',d),badge);b.onclick=fn;return b},
  api:async op=>{calls.push(op);if(broken.has(op))throw Error('timeout');return data[op]}};
env.window=env;
vm.createContext(env);
vm.runInContext(read('home-calm'),env);
(async()=>{
  // The plan: what needs attention, where to pick up, what changed.
  const plan=env.hcPlan({board:data.board_list,incidents:data.decision_inbox,insights:data.board_insights,list:data.list_projects,
    deploys:{projects:[{project:'p',name:'Project P',revision:4,homes:[{state:'failed',failed_step:'tested'}]}]}},{board:true,incidents:true,insights:true,list:true,deploys:true});
  same(plan.attention.map(x=>x.kind+':'+x.title),['decision:Release 2','task:Running one','task:Answer ready','deploy:Project P','check:P']);
  assert.equal(plan.attention[1].why,'No worker has taken it yet');
  assert.equal(plan.continueWith.title,'Answer ready','continue with the newest open task');
  assert.equal(plan.recent[0].title,'Done one');
  assert.equal(plan.fresh,1,'only a fresh report counts as reporting');
  assert.equal(plan.caughtUp,false);
  const lessons=env.hcPlan({board:{columns:{}},list:[],incidents:{incidents:[{key:'lesson:p',what:'keep a lesson from board reviews as a memory of P',project_name:'P',kind:'lesson',waiting:16,repeats:32}]}},{board:true,list:true,incidents:true});
  assert.match(JSON.stringify(lessons),/16 lessons to keep or drop/);assert.doesNotMatch(JSON.stringify(lessons),/came 33 times/);   // 1.261.2
  const empty=env.hcPlan({board:{columns:{}},list:[],incidents:{incidents:[]}},{board:true,list:true,incidents:true});
  assert(empty.firstUse&&empty.caughtUp,'a new hub: first use, nothing waiting');
  assert(!env.hcPlan({board:{columns:{}},list:[]},{board:true,list:true},new Set(['board','list','incidents'])).caughtUp,'no "caught up" before the decisions are read');
  // Drawing: every part, the failed one with its own Retry.
  await env.hcRefresh();
  for(const want of ['Continue','Answer ready','Resume','Needs attention (4)','Release 2','View all 4','In progress','Running one','Recent changes','Done one','1 of 2 computers reporting · board handing out work'])
    assert(text(box).includes(want),'Home shows '+want);
  assert(text(box).includes("We couldn't load deployments. Your other work is available."));
  broken.clear();calls=[];
  await walk(box).find(n=>n.textContent==='Retry deployments').onclick();
  same(calls,['deploy_pipelines'],'Retry reads only that source');
  assert(!text(box).includes("couldn't load"));
  // The switch and the New menu.
  env.hcSwitch();
  assert.equal(nodes['home-layout'].textContent,'Classic Home');
  env.hcNewMenu();
  assert(nodes['home-new'],'one New menu on Home');
  // static/js/home.js gives its refresh to Simpler Home while it is on.
  assert(read('home').includes("if(typeof hcMode==='function'&&hcMode()==='simple')return hcRefresh();"));
  console.log('Simpler Home: attention, continue, recent, first use, caught up, one Retry per source, switch and New menu');
})().catch(e=>{console.error(e);process.exitCode=1});
