// node portal_tests/home_calm_test.js (hub_tests/portal_cases.py runs it)
// What Home starts with (hub 1.196.0, the one Home since 1.285.0; static/js/home-calm.js with home.js): what goes in Needs attention, Continue
// and Recent changes; first use; "caught up" only after good reads; a failed read shows in its own widget with a Retry that reads only that
// source; the keyboard in a widget keeps it as it is; files not saved for long; and the one New menu.
const assert=require('node:assert/strict');
const {env:make,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const now=Date.now()/1000;
const data={
  board_list:{columns:{todo:[{id:'q',title:'Queued one',status:'todo',updated:now-50}],underway:[{id:'u',title:'Running one',status:'underway',updated:now-30,pickup:{alert:'unclaimed',since:now-600}}],
    needs_you:[{id:'n',title:'Answer ready',status:'needs_you',result:'ok',updated:now-10}],done:[{id:'d',title:'Done one',status:'done',updated:now-5}]}},
  decision_inbox:{incidents:[{key:'deploy:p',what:'Release 2',kind:'deploy',repeats:1}],deferred:[]},
  board_insights:{workers:[{label:'eg-server',age:30,ready:true,busy:0},{label:'old',age:99999}],checks:[{project:'P',stale:true,revision:4}],control:{running:true}},
  list_projects:[{id:'p',name:'Project P',revision:4,updated:now-100}]};
(async()=>{
  const p=make([],{ids:{'home-view':'section','home-overview':'div','home-state':'p','home-refresh':'button','page-header':'header','new-project':'button'},pre:`currentView='home';var window=globalThis,broken=new Set(['deploy_pipelines']),data=${JSON.stringify(data)},opened=[];
    function portalMay(op){return op!=='approvals_inbox'}function portalDeadline(){}function boardWorkerRow(w){return el('div',w.label)}function connections(){}function openProject(id){opened.push(id)}async function unsavedOpen(id){opened.push('unsaved '+id)}
    auto=op=>{if(broken.has(op))throw Error('timeout');return data[op]||{}}`.replace('${JSON.stringify(data)}',JSON.stringify(data))});
  const acts=p.make('div');acts.className='actions';p.nodes['page-header'].append(acts);
  p.document.querySelector=sel=>sel==='#page-header .actions'?acts:null;
  p.load('js/home.js');p.load('js/home-calm.js');const hcPlan=(...a)=>{p.run('globalThis').args=a;return JSON.parse(p.run('JSON.stringify(hcPlan(...args))'))};
  // The plan: what needs attention, where to pick up, what changed.
  const plan=hcPlan({board:data.board_list,incidents:data.decision_inbox,insights:data.board_insights,list:data.list_projects,
    deploys:{projects:[{project:'p',name:'Project P',revision:4,homes:[{state:'failed',failed_step:'tested'}]}]}},{board:true,incidents:true,insights:true,list:true,deploys:true});
  same(plan.attention.map(x=>x.kind+':'+x.title),['decision:Release 2','task:Running one','task:Answer ready','deploy:Project P','check:P']);
  assert.equal(plan.attention[1].why,'No worker has taken it yet');
  assert.equal(plan.continueWith.title,'Answer ready','continue with the newest open task');
  assert.equal(plan.recent[0].title,'Done one');
  assert.equal(plan.fresh,1,'only a fresh report counts as reporting');
  assert.equal(plan.caughtUp,false);
  const lessons=hcPlan({board:{columns:{}},list:[],incidents:{incidents:[{key:'lesson:p',what:'keep a lesson from board reviews as a memory of P',project_name:'P',kind:'lesson',waiting:16,repeats:32}]}},{board:true,list:true,incidents:true});
  assert.match(JSON.stringify(lessons),/16 lessons to keep or drop/);assert.doesNotMatch(JSON.stringify(lessons),/came 33 times/);   // 1.261.2
  const empty=hcPlan({board:{columns:{}},list:[],incidents:{incidents:[]}},{board:true,list:true,incidents:true});
  assert(empty.firstUse&&empty.caughtUp,'a new hub: first use, nothing waiting');
  assert(!hcPlan({board:{columns:{}},list:[]},{board:true,list:true},new Set(['board','list','incidents'])).caughtUp,'no "caught up" before the decisions are read');
  const waits=hcPlan({unsaved:{folders:[{late:true,device:'k1',folder:'f',project:'s',project_name:'Shop',name:'Laptop',changed:5,added:1,deleted:0},{late:false,project_name:'Quiet'}]}},{}).attention;
  same(waits.map(x=>[x.title,x.why]),[['Shop','6 files not saved on Laptop']]);   // 1.277.0
  // Drawing: every widget it starts with, the failed one with its own Retry. Without the widget section (an older hub) they stand in two columns.
  const box=()=>p.nodes['home-overview'],asked=()=>[...p.run('calls').splice(0)].map(c=>c[0]);
  await p.run('homeRefresh()');await settle();
  for(const want of ['Continue','Answer ready','Resume','Needs attention','Release 2','In progress','Running one','Recent changes','Done one','1 of 2 workers reporting · the board hands out work'])assert(p.flat(box()).includes(want),'Home shows '+want);
  assert(p.flat(box()).includes("We couldn't load deployments."));assert.equal(p.walk(box()).filter(n=>n.tag==='article').length,5);
  p.run('broken.clear()');asked();
  await p.button(box(),'Retry').onclick();await settle();
  same(asked(),['deploy_pipelines'],'Retry reads only that source');assert(!p.flat(box()).includes("couldn't load"));
  // The keyboard in a widget: it stays as it is, and is drawn once the keyboard has left.
  const cont=()=>p.walk(box()).find(n=>n.dataset&&n.dataset.part==='calm-continue'),was=cont();p.document.activeElement=p.button(was,'Resume');
  p.run("data.board_list.columns.needs_you[0].title='Another answer'");await p.run('homeRefresh()');await settle();assert.equal(cont(),was);
  p.document.activeElement=p.body;p.fire(was,'focusout');await p.advance(100);assert(p.flat(cont()).includes('Another answer'));
  // Someone new: how to start stands where Continue is.
  p.run("data.board_list={columns:{}};data.list_projects=[]");await p.run('homeRefresh()');await settle();assert(p.flat(cont()).includes('What would you like to do?')&&p.flat(cont()).includes('Start a project'));
  // One New menu.
  p.run('hcNewMenu();hcNewMenu()');assert.equal(p.walk(acts).filter(n=>n.id==='home-new').length,1,'one New menu on Home');
  console.log('What Home starts with: attention, continue, recent, first use, caught up, one Retry per source, the keyboard and the New menu');
})().catch(e=>{console.error(e);process.exitCode=1});
