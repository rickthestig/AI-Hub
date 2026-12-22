// node portal_tests/board_edit_test.js (hub_tests/board_arrange_cases.py runs it)
// Hub 1.239.0: Edit in a task's pop-up (static/js/board-edit.js) with the real board.js and task-panel.js: only what changed is sent, with what was
// read; a refused save shows both texts; a draft comes back; work that is out offers Save and restart; an item's priority reaches its tasks.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
(async()=>{
  const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button'}});
  p.run('window=globalThis');for(const f of ['access-keys','board','board-views','board-edit','board-arrange','task-panel'])p.load('js/'+f+'.js');
  p.run(`var full={},refuse='',also=0;
   const T=(id,more)=>full[id]={id,title:'Task '+id,detail:'Words of '+id,size:'small',priority:2,depends:[],status:'todo',kind:'task',updated:1,created_by_label:'me',handoff:'',events:[],...more};
   var rows=()=>{const c={todo:[],underway:[],review:[],needs_you:[]};for(const t of Object.values(full))if(t.kind==='task')c[t.status].push(t);return c};
   auto=(op,a)=>{if(op==='board_list'){const c=rows();return {items:Object.values(full).filter(t=>t.kind==='product'),columns:c,counts:Object.fromEntries(Object.entries(c).map(([k,v])=>[k,v.length])),completed_total:0,repeating:{jobs:[]}}}
     if(op==='board_task_get')return {...full[a.id]};if(op==='board_task_set'){if(refuse){const m=refuse;refuse='';throw Error(m)}const {id,was,with_tasks,restart,...rest}=a;Object.assign(full[id],rest);return {...full[id],...(with_tasks?{also}:{})}}
     if(op==='board_completed')return {rows:[],total:0};if(op==='agent_results_list')return [];if(op==='board_shown')return {};throw Error('Unknown operation')}`);
  p.run(`boardAgentsState={};boardRoster=async()=>{};boardSettings=async()=>{};boardInsights=()=>{};{const f=bSelect;bSelect=(o,v,m)=>{const s=f(o,v,m);if(!m)s.value=String(v??'');return s}}`);   // the stand-in select has no value of its own
  const draw=async()=>{await p.run('boardRefresh()');await p.advance(1);await settle()};
  const body=()=>p.nodes['board-task-body'],acts=()=>p.nodes['board-task-actions'],press=async(root,label)=>{const b=p.button(root,label);assert(b,'a button '+label);await b.onclick({preventDefault(){},currentTarget:b});await p.advance(1);await settle()};
  const open=async id=>{await p.run(`boardOpen('${id}')`);await settle();await press(acts(),'Edit')};
  const box=label=>{const l=p.walk(body()).find(n=>n.tag==='label'&&p.flat(n).startsWith(label));assert(l,'a box '+label);return p.walk(l).find(n=>['input','textarea','select'].includes(n.tag))};
  const type=(n,v)=>{n.value=v;p.fire(p.walk(body()).find(x=>x.classList.contains('be-form')),'input')};
  const sets=()=>p.run(`JSON.stringify(calls.filter(c=>c[0]==='board_task_set').map(c=>c[1]))`),last=()=>JSON.parse(sets()).pop();
  p.run(`T('a');T('b',{title:'The other one'});T('i',{kind:'product',title:'An item',tasks:[{id:'k',title:'Kid',status:'todo'}],parts:{todo:1}});T('k',{product:'i'});T('u',{status:'underway',handoff:'h'})`);
  await draw();
  // Only what changed goes, with what was read; the history line and the rest are the hub's (hub_tests/board_arrange_cases.py).
  await open('a');assert.equal(box('Title').value,'Task a');assert.equal(box('What to do').value,'Words of a');
  type(box('Title'),'Better words');const wait=p.walk(body()).find(n=>n.type==='checkbox'&&n._task==='b');assert(wait,'it may wait for another open task');assert(!p.walk(body()).some(n=>n._task==='a'),'not for itself');
  wait.checked=true;type(box('What to do'),'Words of a');await press(acts(),'Save changes');
  same(last(),{id:'a',was:{title:'Task a',depends:[]},title:'Better words',depends:['b']});assert.equal(p.nodes['board-task-title'].textContent,'Better words','the pop-up shows the task again');
  assert(p.button(acts(),'Edit')&&!p.button(acts(),'Save changes'));
  // Refused: both texts show, the box you did not touch takes the new words, and the next save is made from what the hub holds now.
  await open('a');type(box('Title'),'Mine');p.run(`refuse='This task changed since you opened it (title), so nothing was saved';full.a.title='Theirs';full.a.detail='New detail';`);
  let n=JSON.parse(sets()).length;await press(acts(),'Save changes');assert.equal(JSON.parse(sets()).length,n+1);
  const clash=()=>p.walk(body()).find(x=>x.classList.contains('be-clash'));assert(!clash().hidden);for(const w of ['On the hub now','Theirs','What you wrote','Mine'])assert(p.flat(clash()).includes(w),w);
  assert.equal(box('What to do').value,'New detail');assert.equal(box('Title').value,'Mine');await press(clash(),'Keep mine');await press(acts(),'Save changes');
  same(last(),{id:'a',was:{title:'Theirs'},title:'Mine'});
  // Closed without saving: what was typed is back, and Back throws it away.
  await open('b');type(box('Title'),'Half typed');p.nodes['board-task-dialog'].close();await open('b');assert.equal(box('Title').value,'Half typed');assert(p.flat(body()).includes('What you typed before is back'));
  await draw();assert.equal(box('Title').value,'Half typed','a refresh leaves the form alone');await press(acts(),'Back');await open('b');assert.equal(box('Title').value,'The other one');
  // An item: its priority with its waiting tasks; it does not ask for a size, nor what it waits for once it has tasks.
  await open('i');assert(!p.walk(body()).some(x=>x.tag==='label'&&p.flat(x).startsWith('Size')));assert(!p.walk(body()).some(x=>x._task));
  type(box('Priority'),'1');p.run('also=1');await press(acts(),'Save changes');same(last(),{id:'i',was:{priority:2},priority:1,with_tasks:true});assert(p.run('toasts.join()').includes('1 waiting task got the priority too'));
  // Its work is out: the form says the run keeps what it was given, and Save and restart asks the question the board always asked.
  await open('u');assert(p.flat(body()).includes('That run keeps what it was given'));type(box('What to do'),'Newer');await press(acts(),'Save and restart');
  same(JSON.parse(sets()).slice(-2),[{id:'u',was:{detail:'Words of u'},detail:'Newer'},{id:'u',restart:true}]);assert.equal(p.run('asked[asked.length-1].yes'),'Stop and send again');
  // An empty title is not sent.
  await open('b');n=JSON.parse(sets()).length;type(box('Title'),'  ');await press(acts(),'Save changes');assert.equal(JSON.parse(sets()).length,n);
  // A detail an older hub kept with Windows line ends is not a change: the box gives \n.
  await p.run(`T('w',{detail:'one\\r\\ntwo'});boardRefresh()`);same(p.run(`beFields(full.w).detail`),'one\ntwo');
  console.log('board edit: ok');
})().catch(e=>{console.error(e);process.exit(1)});
