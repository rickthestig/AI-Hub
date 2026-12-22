// node portal_tests/task_panel_last_test.js (hub_tests/portal_data_cases.py runs it)
// Hub 1.231.0: the task panel ends on the card pressed last, whichever answer comes first; an action on one task never takes the panel back
// from another, nor opens it again after it was closed; what is typed in the panel's other boxes survives a redraw as a reply does.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
(async()=>{
  const p=env([],{pre:`currentView='board';`,ids:{'board-view':'section','board-tab':'button'}});
  p.run('window=globalThis');p.load('js/board.js');p.load('js/board-views.js');p.load('js/task-panel.js');
  p.run(`matchMedia=()=>({matches:true,addEventListener(){}});boardRefresh=async()=>{};`);
  const T=(id,more='')=>`{id:'${id}',title:'Task ${id}',status:'todo',kind:'task',created_by_label:'me',detail:'d',group:'',folders:[],acceptance:{total:0,met:0,unmet:0,waiting:0,criteria:[]}${more}}`;
  p.run(`for(const t of [${T('one')},${T('two')}])boardTasks.set(t.id,t)`);
  const title=()=>p.nodes['board-task-title'].textContent,dlg=()=>p.nodes['board-task-dialog'],acts=()=>p.nodes['board-task-actions'],body=()=>p.nodes['board-task-body'];
  const get=(i,t)=>{p.run(`held.board_task_get[${i}].y(${t})`)};
  // Two cards, the first answer last.
  p.run(`boardOpen('one');boardOpen('two')`);get(1,T('two'));await settle();assert.equal(title(),'Task two');
  get(0,T('one'));await settle();assert.equal(title(),'Task two');
  const late=p.run(`boardOpen('one')`),next=p.run(`boardOpen('two')`);get(3,T('two'));get(2,T('one'));assert.equal(await late,false,'route.js and the others are told that nothing was drawn');assert.notEqual(await next,false);p.run('held.board_task_get.length=2');
  p.run(`boardOpen('one');boardOpen('two')`);get(3,T('two'));await settle();p.run(`held.board_task_get[2].n(Error('gone'))`);await settle();
  assert.equal(title(),'Task two','a late refusal does not replace it either');
  // An action on two, then card one pressed while it runs: one stays.
  p.button(dlg(),'Pause').onclick();p.run(`boardOpen('one')`);get(4,T('one'));await settle();
  assert.equal(p.run('calls.filter(c=>c[0]==="board_task_set")[0][1].id'),'two');
  p.run('held.board_task_set[0].y({})');await settle();
  assert.equal(title(),'Task one');assert.equal(p.run('held.board_task_get.length'),5,'the other task is not even read again');
  // An action, then Close: it stays closed.
  p.button(dlg(),'Pause').onclick();p.run(`shut($('board-task-dialog'))`);p.run('held.board_task_set[1].y({})');await settle();
  assert.equal(dlg().open,false);assert.equal(p.run('held.board_task_get.length'),5);
  // A card pressed, then closed before its answer: it stays closed too.
  p.run(`boardOpen('one')`);get(5,T('one'));await settle();assert(dlg().open);
  p.run(`boardOpen('two');shut($('board-task-dialog'))`);get(6,T('two'));await settle();assert.equal(dlg().open,false);
  // Closing (its animation) and another card pressed: that card's task opens.
  p.run(`boardOpen('one')`);get(7,T('one'));await settle();
  p.run(`$('board-task-dialog')._closing=true;boardOpen('two');$('board-task-dialog')._closing=false;$('board-task-dialog').close()`);get(8,T('two'));await settle();
  assert(dlg().open);assert.equal(title(),'Task two');
  // Another page opened before the answer: nothing pops up there.
  p.run(`shut($('board-task-dialog'))`);p.run(`boardOpen('one');currentView='home'`);get(9,T('one'));await settle();assert.equal(dlg().open,false);p.run(`currentView='board'`);
  // What is typed stays through a redraw caused by another button.
  p.run(`boardOpen('one')`);get(10,T('one'));await settle();
  const box=ph=>p.walk(body()).find(x=>(x.placeholder||'').startsWith(ph));
  box('One criterion').value='It works';box('none').value='g1';box('/absolute').value='/srv/data';p.nodes['board-reply-text'].value='half';
  const press=label=>{const b=p.button(dlg(),label);p.fire(p.document,'click',{target:b});b.onclick()};
  press('Pause');p.run('held.board_task_set[2].y({})');await settle();get(11,T('one',",paused:true"));await settle();
  assert.equal(box('One criterion').value,'It works');assert.equal(box('none').value,'g1');assert.equal(box('/absolute').value,'/srv/data');assert.equal(p.nodes['board-reply-text'].value,'half');
  assert.equal(box('/absolute').closest('details').open,true,'and its fold is open');
  // Another task and back.
  p.run(`boardOpen('two')`);get(12,T('two'));await settle();assert.equal(box('One criterion').value,'');
  p.run(`boardOpen('one')`);get(13,T('one'));await settle();assert.equal(box('One criterion').value,'It works');
  // Saved: the hub's own wording of it is what shows, and it is no longer kept.
  press('Save criteria');p.run('held.board_acceptance_set[0].y({})');await settle();
  const saved=T('one').replace('criteria:[]',"criteria:[{id:'c',kind:'manual',text:'It works.',state:'waiting'}]");get(14,saved);await settle();
  assert.equal(box('One criterion').value,'It works.');assert.equal(box('none').value,'g1','the others stay');
  // Allowed: the folder box is empty again.
  press('Allow it');p.run('held.board_folder_allow[0].y({})');await settle();get(15,saved);await settle();assert.equal(box('/absolute').value,'');
  // The tools list being edited is not wiped by an action that ends meanwhile; Back brings the task and what was typed back.
  const tools=T('one',",tools:{state:'needs_ok',tools:[{name:'make',new:true,kind:'command'}],harness:[]}");
  p.run(`boardOpen('one')`);get(16,tools);await settle();
  press('Pause');p.button(dlg(),'Edit tools').onclick();await settle();p.run('held.board_task_set[3].y({})');await settle();
  assert.equal(p.run('held.board_task_get.length'),17);assert(p.button(dlg(),'Save the list'));
  p.button(dlg(),'Back').onclick();await settle();get(17,tools);await settle();assert.equal(box('none').value,'g1');
  console.log('task panel, last pressed wins: ok');
})().catch(e=>{console.error(e);process.exit(1)});
