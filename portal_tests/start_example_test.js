// node portal_tests/start_example_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.197.0 (the first vertical slice, START-01 to START-05; static/js/start-example.js) against a stand-in page: the sample check fails
// before the fix and passes after, a deliberately wrong sample fails the same check, sample text is shown as text, the whole example runs
// with no request to the hub at all, Undo and Try again work, and Home's welcome card shows only after good, empty reads and stays skipped.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const read=name=>fs.readFileSync(__dirname+'/../static/js/'+name+'.js','utf8');
const {nodes,mk,walk,text,same}=require('./stand_in_dom.js')();
const store={v:{},getItem(k){return this.v[k]??null},setItem(k,v){this.v[k]=String(v)}};
let calls=[],projectsAnswer=[],boardAnswer={columns:{}},fail=false,newProject=0;
const body=mk('body');const box=mk('div');box.id='home-overview';const host=mk('section');host.append(box);
const np=mk('button');np.id='new-project';np.click=()=>{newProject++};
const conn=mk('button');conn.id='connections-tab';
const env={el:mk,$:id=>nodes[id],document:{body},localStorage:store,currentView:'home',openDialog:d=>{d.open=true},shut:d=>{d.open=false},
  run:f=>async()=>f(),notice(){},portalWho:async()=>({}),portalMay:()=>true,connections(){},view:name=>{env.currentView=name},
  api:async(op)=>{calls.push(op);if(fail)throw Error('timeout');return op==='list_projects'?projectsAnswer:boardAnswer}};
body.append=x=>{x.parentNode=body};
env.window=env;
vm.createContext(env);
vm.runInContext(read('start-example'),env);
const g=name=>vm.runInContext(name,env);
const click=label=>{const b=walk(nodes['example-dialog']).find(n=>n.tag==='button'&&n.textContent===label);assert(b,'button '+label);b.onclick()};
(async()=>{
  // The sample check: broken before, fixed after; a wrong sample fails it the same way.
  const before=env.exampleCheck(g("EXAMPLE_FILES"));
  assert.equal(before.passed,false);
  same(before.broken.map(b=>b.target),['docs/getting-start.md']);
  assert(env.exampleCheck(env.exampleApply(g("EXAMPLE_FILES"),g("EXAMPLE_FIX"))).passed);
  const wrong={...g("EXAMPLE_FILES"),'docs/install.md':'See [setup](../missing.md) and [<img src=x onerror=alert(1)>](nowhere.md)'};
  const r=env.exampleCheck(wrong);
  assert(!r.passed&&r.broken.length===3,'a wrong sample fails the same check');
  assert.equal(env.exampleApply({'README.md':'other'},g("EXAMPLE_FIX")),null,'the fix only applies to the line it names');
  // The whole example, with no request to the hub.
  calls=[];
  env.exampleOpen();
  const d=nodes['example-dialog'];
  assert(d.open&&text(d).includes('Practice project')&&text(d).includes("The Getting started link points to a page that doesn't exist."));
  click('See proposed fix');assert(text(d).includes('+ - [Getting started](docs/getting-started.md)'));
  click('Check the change');assert(text(d).includes('Sample check passed:')&&text(d).includes('all 2 links point at files that exist.'));
  click('Accept in example');assert(text(d).includes('You reviewed a change and checked the result.')&&text(d).includes('Nothing was published.'));
  click('Undo');assert(text(d).includes('Accept in example'),'Undo goes back a step');
  click('Accept in example');click('Try again');assert(text(d).includes('See proposed fix'),'Try again starts over');
  click('See proposed fix');click('Check the change');click('Accept in example');click('Start my project');
  assert.equal(newProject,1,'Start my project opens the ordinary New project form');
  assert(!d.open);
  same(calls,[],'the example asked the hub for nothing');
  assert(!read('start-example').includes('innerHTML ='),'sample text is never HTML');
  // The welcome card: only after good, empty reads; never on a failed read; skipped stays skipped.
  fail=true;await env.exampleWelcome();assert(!nodes['home-welcome'],'a failed read is never a new hub');
  fail=false;projectsAnswer=[{id:'p'}];await env.exampleWelcome();assert(!nodes['home-welcome'],'a hub with a project gets no card');
  projectsAnswer=[];await env.exampleWelcome();
  const card=nodes['home-welcome'];assert(card&&text(card).includes('What would you like to do?'));
  for(const want of ['Try an example','Start a project','Open existing work','Skip for now'])assert(text(card).includes(want),want);
  await walk(card).find(n=>n.textContent==='Skip for now').onclick();
  assert.equal(store.v['aihub.example.skip'],'1');
  delete nodes['home-welcome'];await env.exampleWelcome();assert(!nodes['home-welcome'],'skipped stays skipped');
  console.log('Try an example: check fails then passes, no hub requests, Undo/Try again/Start my project, welcome card only for a new hub');
})().catch(e=>{console.error(e);process.exitCode=1});
