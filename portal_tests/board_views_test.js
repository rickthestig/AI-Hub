// node portal_tests/board_views_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.195.0 (UI-02 and UI-06, static/js/board-views.js) against a stand-in page: one status in words per card, the three-line card with its
// tick box beside it (not inside it), what a bulk action changes and leaves out, the task pop-up's summary, folded history and Previous/Next,
// and a pop-up that still opens with a Retry when the full detail cannot be read.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const read=name=>fs.readFileSync(__dirname+'/../static/js/'+name+'.js','utf8');
const {nodes,mk,walk,text,same}=require('./stand_in_dom.js')();
const now=Date.now()/1000,tasks=new Map();
const panel=mk('article',undefined,'panel');panel.id='board-panel';
const list=mk('div',undefined,'board-list');panel.append(list);
const env={el:mk,$:id=>nodes[id],document:{querySelectorAll:sel=>panel.querySelectorAll(sel)},localStorage:{getItem:()=>null,setItem(){}},innerWidth:390,
  boardTasks:tasks,bProjects:()=>[['p1','Jobsite']],notice(){},api:async()=>{throw Error('offline')},askText:async()=>'',askYesNo:async()=>true,confirm:()=>true,
  bButton:(label,cls,fn)=>{const b=mk('button',label,cls);b.onclick=fn;return b},openDialog:d=>{d.open=true},shut:d=>{d.open=false},Date,
  boardPanel:()=>panel,boardRefresh:async()=>{},boardCard:t=>{const b=mk('button',undefined,'board-card');b.dataset.id=t.id;b.setAttribute('role','listitem');
    b.append(mk('strong',t.title,'board-title'),mk('small','Big · First','muted'),mk('small','Nobody has taken it yet','board-pickup muted board-pickup-alert'),mk('time'));return b},
  boardDialog:()=>{let d=nodes['board-task-dialog'];if(d)return d;d=mk('dialog');d.id='board-task-dialog';
    const t=mk('h2');t.id='board-task-title';const m=mk('p');m.id='board-task-meta';const b=mk('div');b.id='board-task-body';const a=mk('div');a.id='board-task-actions';d.append(t,m,b,a);return d}};
env.window=env;
let failOpen='';
env.boardOpen=async id=>{
  if(failOpen)throw Error(failOpen);
  const d=env.boardDialog();d.open=true;nodes['board-task-title'].textContent=tasks.get(id).title;
  const body=nodes['board-task-body'];body.replaceChildren(mk('h3','Result'),mk('pre','Done'));
  const ev=mk('ol',undefined,'board-events');ev.append(mk('li','Added'),mk('li','Taken'));body.append(mk('h3','History'),ev);
  const acts=nodes['board-task-actions'];acts.replaceChildren(mk('button','Pause'),mk('button','Mark done'),mk('button','Close'));
};
vm.createContext(env);
vm.runInContext(read('board-views'),env);
(async()=>{
  // One status in words per card, with how long.
  const t1={id:'t1',title:'Fix the greeting',status:'underway',kind:'task',project:'p1',assignee_label:'opencode',pickup:{alert:'unclaimed',since:now-8*60}};
  const t2={id:'t2',title:'Rework layout',status:'todo',kind:'task',depends:['t1'],updated:now};
  const t3={id:'t3',title:'Answer ready',status:'needs_you',kind:'task',result:'Done'};
  const t4={id:'t4',title:'Paused one',status:'todo',kind:'task',paused:true};
  for(const t of [t1,t2,t3,t4])tasks.set(t.id,t);
  same(env.bvStatus(t1),{text:'Waiting for a worker · 8 min',kind:'warn'});
  assert.equal(env.bvStatus(t2).text,'Waiting for 1 prerequisite');
  same(env.bvStatus(t3),{text:'Ready for your review',kind:'warn'});
  same(env.bvStatus({...t3,note:'Stopped at about $1.00, your limit was $1.00',cost:{stopped:{}}}),{text:'Needs you: Stopped at about $1.00, your limit was $1.00',kind:'warn'});   // hub 1.323.0
  assert.equal(env.bvStatus(t4).text,'Paused · resume it to go on');assert.equal(env.bvStatus({...t4,flow_waits:'approval'}).text,'Waits for your approval in its flow');assert.equal(env.bvStatus({...t4,flow_waits:'person'}).text,'Waits for a person in its flow');
  assert.equal(env.bvStatus({status:'todo',kind:'product',parts:{done:1,todo:2}}).text,'1 of 3 tasks done');
  // Hub 1.307.0: what its project holds it for, in the words of a card, and no "Being broken into tasks" for an item nobody may start.
  const why='Automation is paused for this project: tests';
  same(env.bvStatus({status:'todo',kind:'product',stopped:why}),{text:'Its project is paused',kind:'warn'});assert.equal(env.bvStatus({status:'todo',kind:'task',stopped:"Outside the policy's time window (it opens Mon 09:00 UTC)"}).text,"Waits for its project's hours");
  assert.equal(env.bvStatus({status:'todo',kind:'task',stopped:"The project's policy does not let it hand board work out by itself"}).text,'Its project hands out nothing by itself');assert.equal(env.bvStatus({status:'todo',kind:'task',stopped:''}).text,'Queued');
  // The three-line card, with its tick box beside the card button, not inside it.
  env.bvPanel(panel);
  assert.equal(panel.dataset.view,'list','a phone starts on the list');
  const card=env.boardCard(t1);list.append(card);
  assert(card.classList.contains('board-card-wrap'),'the card sits in a wrapper');
  const box=card.children[0],button=card.children[1];
  assert(box.classList.contains('board-select'),'the tick box comes first');
  assert(button.classList.contains('board-card')&&!button.attrs.role,'the button keeps no list role inside its wrapper');
  assert.equal(walk(button).filter(x=>x.tag==='input').length,0,'nothing to press inside the card button');
  assert.equal(button.children[1].textContent,'Jobsite · opencode','line 2: project and who has it');
  assert(text(button.children[2]).includes('Waiting for a worker · 8 min'),'line 3: the status');
  const extras=button.children.filter(c=>c.classList.contains('board-extra'));
  assert(extras.some(c=>c.classList.contains('board-exception')),'an alert stays visible');
  assert(extras.some(c=>!c.classList.contains('board-exception')),'the rest folds away in Standard');
  // A bulk action says what changes and what is left out.
  const plan=env.bvBulkPlan('group',[t1,t2,t3]);
  same(plan.change.map(t=>t.id),['t2']);
  same(plan.skip.map(([t,why])=>t.id+':'+why),['t1:only a waiting task joins a task group','t3:only a waiting task joins a task group']);
  same(env.bvBulkPlan('resume',[t2,t4]).change.map(t=>t.id),['t4']);
  // The pop-up: summary first, history folded, Previous and Next through the cards as they show.
  list.append(env.boardCard(t2));
  await env.boardOpen('t1');
  const body=nodes['board-task-body'],acts=nodes['board-task-actions'];
  assert(body.children[0].classList.contains('bv-summary'),'the summary comes first');
  for(const want of ['What happened','What is blocking it','What you can do','No worker has taken it yet','Use Pause, Mark done below'])assert(text(body.children[0]).includes(want),'summary shows '+want);
  assert(body.children.some(c=>c.classList.contains('bv-history')),'the history folds');
  const labels=acts.children.map(b=>b.textContent);
  same(labels,['Check again','Pause','Mark done','Previous','Next','Close']);
  assert(acts.children[3].disabled&&!acts.children[4].disabled,'the first card has no Previous');
  // The full detail cannot be read: the pop-up opens anyway, with what the board holds and a Retry.
  failOpen='board_task_get timed out';
  await env.boardOpen('t3');
  assert.equal(nodes['board-task-title'].textContent,'Answer ready');
  assert(text(nodes['board-task-body']).includes('could not load: board_task_get timed out. What is shown is from the board.'));
  assert(text(nodes['board-task-body']).includes('Retry'));
  same(nodes['board-task-actions'].children.map(b=>b.textContent),['Close']);
  // The hub says it is gone: who asked hears it (an alert's link then shows the board), unless the board still has something of it to show.
  failOpen='No such board task';nodes['board-task-dialog'].open=false;
  await assert.rejects(env.boardOpen('bt_000000000000'),/No such board task/);
  assert.equal(nodes['board-task-dialog'].open,false,'no empty task');
  await env.boardOpen('t3');assert(nodes['board-task-dialog'].open);
  assert(text(nodes['board-task-body']).includes('No such board task. What is shown is from the board.'));
  console.log('Board views: status words, three-line card, bulk plan, pop-up summary, Previous/Next and a partial-failure Retry');
})().catch(e=>{console.error(e);process.exitCode=1});
