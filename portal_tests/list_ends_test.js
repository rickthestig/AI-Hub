// node portal_tests/list_ends_test.js (hub_tests/portal_data_cases.py runs it)
// Hub 1.231.0: a list that holds the newest part says so, with Show more while the hub has more to give: Quick tasks (the waiting ones asked
// for first), a project's handoffs, Status's device tasks and handoffs, and a file's history.
const assert=require('node:assert/strict'),fs=require('node:fs');
const {env,settle}=require('./portal_data_env.js');
const read=f=>fs.readFileSync(__dirname+'/../static/js/'+f,'utf8'),between=(s,a,b)=>s.slice(s.indexOf(a),s.indexOf(b));
(async()=>{
  const ids={'handoff-list':'div','count-handoff':'span','task-list':'div','status-handoffs':'div','prompt-list':'div','prompt-to':'select','file-box':'div'};for(const i of ['restore','handoff-send','handoff-device'])ids[i]='button';
  const p=env(['js/handoffs.js'],{pre:`var window=globalThis;window.__AIHUB_BUNDLED=true;`,ids});
  p.run(`var have=0,H=i=>({id:'h'+i,status:i===0?'pending':'done',revision:i,to_label:'d'+i,from_label:'x',reports:[]});auto=(op,a)=>op==='handoffs_list'||op==='prompt_handoffs_list'||op==='tasks_list'?Array.from({length:Math.min(have,a.limit)},(_,i)=>H(i)):op==='file_history'?{complete:true,versions:Array.from({length:Math.min(have,a.limit)},(_,i)=>({revision:have-i,op:'change',created:1,by:'me'}))}:[]`);
  const more=()=>p.button(p.main,'Show more'),rows=id=>p.walk(p.nodes[id]).filter(n=>n.classList.contains('token-row')).length,asked=()=>p.run('calls[calls.length-1][1].limit');
  // A project's handoffs: 10 shown, 11 asked for; exactly 10 there: nothing is said.
  p.run(`current={id:'A',revision:1,selected_revision:1};have=10`);await p.run('refreshHandoffs()');await settle();assert.equal(asked(),11);assert.equal(rows('handoff-list'),10);assert.equal(more(),undefined);
  p.run('have=75');await p.run('refreshHandoffs()');await settle();assert.equal(rows('handoff-list'),10);assert.match(p.flat(p.main),/Newest 10 handoffs shown\./);
  more().onclick();await settle();assert.equal(rows('handoff-list'),60);assert.equal(p.document.activeElement,more());more().onclick();await settle();assert.equal(rows('handoff-list'),75);assert.equal(more(),undefined);
  // Another project starts at its first ten again.
  p.run(`current={id:'B',revision:1,selected_revision:1}`);await p.run('refreshHandoffs()');await settle();assert.equal(rows('handoff-list'),10);
  // The most the hub sends: said, with no button. A refused read keeps the button for another try.
  p.run(`have=900;listShown.set('handoffs:B',160)`);await p.run('refreshHandoffs()');await settle();const was=p.run('auto');p.run(`auto=()=>{throw Error('Busy')}`);more().onclick();await settle();assert.equal(p.run('toasts.pop()'),'Busy');assert.equal(p.run(`listN('handoffs:B',10)`),160);assert(more());
  p.env.auto=was;more().onclick();await settle();assert.equal(rows('handoff-list'),200);assert.equal(more(),undefined);assert.match(p.flat(p.main),/Newest 200 handoffs shown\. Older ones/);
  p.nodes['handoff-list'].remove();for(const n of p.main.children.filter(n=>n.classList.contains('list-end')))n.remove();
  // Quick tasks: asks for the waiting ones first.
  const q=read('prompt-handoffs.js');p.run(`currentView='connections';have=30;function promptPanel(){return $('prompt-list')}function promptTargets(){}function promptRow(h){const r=el('div',h.id,'token-row');return r}`+between(q,'let promptBusy=false','setInterval(()=>promptRefresh'));
  await p.run('promptRefresh(false)');await settle();
  assert.equal(p.run(`JSON.stringify(calls.filter(c=>c[0]==='prompt_handoffs_list').pop()[1])`),'{"limit":21,"waiting_first":true}');assert.equal(rows('prompt-list'),20);
  more().onclick();await settle();assert.equal(rows('prompt-list'),30);assert.equal(more(),undefined);
  // Status.
  const st=read('status.js');p.run(`have=130;function renderTasks(t){$('task-list').replaceChildren(...t.map(x=>el('div',x.id,'token-row')))}`+between(st,'function statusTasksDraw','function renderTasks'));
  await p.run(`(async()=>{statusTasksDraw(await api('tasks_list',{limit:listWant('status-tasks',100,200)}),[]);statusHandoffsDraw(await api('handoffs_list',{limit:listWant('status-handoffs',30,200)}))})()`);await settle();
  assert.equal(rows('task-list'),100);assert.equal(rows('status-handoffs'),30);
  const [a,b]=p.walk(p.main).filter(n=>n.textContent==='Show more');a.onclick();await settle();assert.equal(rows('task-list'),130);b.onclick();await settle();assert.equal(rows('status-handoffs'),80);
  // A file's history.
  const f=read('files.js');p.run(`function renderPreview(){}`+between(f,'function fileHistoryLine','fileHistoryButton($('));p.run(`have=120;showFileHistory($('file-box'),{project_id:'A',path:'a.txt'})`);await settle();
  assert.equal(rows('file-box'),50);p.button('file-box','Show older versions').onclick();await settle();assert.equal(rows('file-box'),120);assert.equal(p.button('file-box','Show older versions'),undefined);
  console.log('list ends: ok');
})().catch(e=>{console.error(e);process.exit(1)});
