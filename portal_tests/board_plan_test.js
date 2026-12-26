// node portal_tests/board_plan_test.js (hub_tests/board_plan_cases.py runs it)
// Hub 1.264.0: the page of a plan that waits (static/js/board-plan.js) and what the agent assumed (static/js/board-assumed.js).
const assert=require('node:assert/strict'),fs=require('node:fs');
const {env,settle}=require('./portal_data_env.js');
const src=fs.readFileSync(__dirname+'/../static/js/board.js','utf8'),cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b));
const helpers=cut('function bField(','function bButton(')+`function bButton(t,c,f){const b=el('button',t,c);b.type='button';b.onclick=busyHandler(b,f);return b}function bPre(t){return el('pre',t)}`;
const task=(id,title,more)=>({id,title,detail:'Do '+title,size:'small',priority:2,depends:[],group:'',dropped:false,note:'',by:'',folders:[],...more});
(async()=>{
  let p=env(['js/board-plan.js','js/board-assumed.js'],{pre:helpers+`var may=true,opened=[],hidden=0;function portalMay(){return may}async function boardOpen(id){opened.push(id)}async function boardRefresh(){}`});
  p.run(`var server={id:'bt_1',ref:'plan:bt_1.1',title:'Shop page',detail:'Sell shoes',project:'P',project_name:'Shop',version:1,rounds:1,since:5,who:'The leader',note:'',moved:false,said:'',would:{small:'Codex on laptop'},cost:{small:0.4},max_tasks:30,
    tasks:${JSON.stringify([task('p1','Draw the page'),task('p2','Read the cart'),task('p3','Pay',{depends:['p2']}),task('p4','Test it',{depends:['p1','p3']})])}},refuse='',
    copy=x=>JSON.parse(JSON.stringify(x));
    auto=(op,a)=>{if(op==='board_plan_get'){if(refuse)throw Error(refuse);return copy(server)}
      if(op==='board_plan_save'){if(refuse){const e=refuse;throw Error(e)}if(a.version!==server.version)throw Error('Conflict: this plan was changed or started somewhere else since you opened it. Load it again');
        server={...server,version:server.version+1,tasks:a.tasks.map(t=>({folders:[],by:'',...t})),note:a.note,moved:a.moved};return copy(server)}
      if(op==='board_plan_start')return {started:true,tasks:3};if(op==='board_plan_settings')return {mode:'never',more_than:4,choices:['never','big','always'],range:[1,29]};return {}}`);
  const d=()=>p.run('boardPlan.dialog'),flat=()=>p.flat(d()),last=op=>JSON.parse(p.run(`JSON.stringify((calls.filter(c=>c[0]==='${op}').pop()||[])[1]||null)`)),count=op=>p.run(`calls.filter(c=>c[0]==='${op}').length`);
  const act=k=>p.walk(d()).find(n=>n.dataset&&n.dataset.act===k),press=async k=>{act(k).onclick();await settle()},names=()=>last('board_plan_save').tasks.map(t=>t.id+(t.dropped?'-':'')).join(' ');
  await p.run(`boardPlanOpen('plan:bt_1.1')`);
  assert.equal(p.run('boardPlanHash()'),'#decision/plan%3Abt_1');assert.match(flat(),/4 tasks · Shop · planned by The leader · together about \$1\.60/);
  assert.match(flat(),/1\. Draw the page/);assert.match(flat(),/likely Codex on laptop · about \$0\.40/);assert.match(flat(),/Waits for: Draw the page, Pay/);assert.match(flat(),/Nothing goes to an agent before you press Start/);
  // Move, drop, undo, put back: each kept at once, the place said, the focus kept on the task.
  assert.equal(act('p1:up').disabled,true);assert.equal(act('p4:down').disabled,true);await press('p1:down');assert.equal(names(),'p2 p1 p3 p4');assert.equal(last('board_plan_save').moved,true);
  assert.equal(p.nodes['board-plan-status'].textContent,'Draw the page is now 2 of 4');assert.equal(p.nodes['board-plan-live'].textContent,'Draw the page is now 2 of 4');assert.equal(p.nodes['board-plan-live'].getAttribute('aria-live'),'polite');assert.equal(p.document.activeElement.dataset.act,'p1:down');
  await press('p1:down');await press('p1:down');assert.equal(names(),'p2 p3 p4 p1');assert.equal(p.document.activeElement.dataset.act,'p1:up');   // at the end Down is off, so the focus goes to Up
  await press('p4:drop');assert.equal(names(),'p2 p3 p4- p1');assert.match(flat(),/Dropped\. What waited for it/);assert.equal(p.document.activeElement.dataset.act,'p4:back');assert.equal(p.nodes['board-plan-undo'].hidden,false);
  p.nodes['board-plan-undo'].onclick();await settle();assert.equal(names(),'p2 p3 p4 p1');await press('p4:drop');await press('p4:back');assert.equal(names(),'p2 p3 p4 p1');
  // Join: the words, the size and the waits come along, and what waited for the other waits for this one.
  const join=p.walk(p.walk(d()).find(n=>n.dataset&&n.dataset.id==='p2')).filter(n=>n.tag==='select').pop();join.value='p3';await press('p2:join');
  let sent=last('board_plan_save'),by=id=>sent.tasks.find(t=>t.id===id);assert.deepEqual(by('p2').joined,['p3']);assert.equal(by('p2').title,'Read the cart and Pay');assert.match(by('p2').detail,/Do Read the cart\n\nPay:\nDo Pay/);
  assert.equal(by('p3').dropped,true);assert.deepEqual(by('p4').depends,['p1','p2']);assert.deepEqual(by('p2').depends,[]);assert.match(flat(),/Joined into: Read the cart and Pay/);
  // A circle is refused by the hub with words, and the tick goes back.
  const tick=act('p2:w:p4');p.run(`refuse='"Read the cart" and "Test it" would wait for each other, so neither could start'`);tick.checked=true;tick.onchange();await settle();
  assert.match(p.nodes['board-plan-status'].textContent,/^Not changed: .*wait for each other/);assert.equal(act('p2:w:p4').checked,false);p.run(`refuse=''`);
  // Typing is kept after a pause, in one save; Start sends what is typed first.
  const field=(id,tag,i)=>p.walk(p.walk(d()).find(n=>n.dataset&&n.dataset.id===id)).filter(n=>n.tag===tag)[i||0],n0=count('board_plan_save'),words=field('p1','textarea');
  for(const w of ['Use','Use blue']){words.value=w;words.oninput()}assert.equal(count('board_plan_save'),n0);await p.advance(1000);await settle();assert.equal(count('board_plan_save'),n0+1);assert.equal(last('board_plan_save').tasks.find(t=>t.id==='p1').detail,'Use blue');
  p.button(d(),'Add a task').onclick();await settle();sent=last('board_plan_save');assert.equal(sent.tasks.length,5);assert.match(sent.tasks[4].id,/^[a-z0-9]{2,12}$/);assert.equal(p.document.activeElement.selected,true);
  // Another screen changed it: nothing is written over, what was typed stays in view, and the newer one can be loaded.
  p.run('server.version+=5');words.value='Mine';field('p1','textarea').value='Mine';field('p1','textarea').oninput();await p.advance(1000);await settle();
  assert.match(flat(),/changed or started on another screen/);assert.equal(field('p1','textarea').value,'Mine');assert(!p.button(d(),/^Start with/));p.button(d(),'Load the newer plan').onclick();await settle();assert.equal(field('p1','textarea').value,'Use blue');
  // A new plan asks for a note, says that it is one more run, and Start closes the page.
  p.run(`server={...server,rounds:2,note:'',moved:false,tasks:server.tasks.slice(0,1).map(t=>({...t,by:''}))}`);await p.run(`boardPlanOpen('bt_1')`);p.button(d(),'Ask for a new plan').onclick();await settle();assert.match(p.run('toasts.at(-1)'),/Write a note/);assert.equal(count('board_plan_again'),0);
  const note=p.walk(d()).filter(n=>n.tag==='textarea').pop();note.value='Fewer steps';note.oninput();p.button(d(),'Ask for a new plan').onclick();await settle();
  assert.match(p.run('asked.at(-1).text'),/one more planning run, the 3rd for this item/);assert.equal(last('board_plan_save').note,'Fewer steps');assert.equal(last('board_plan_again').version,p.run('server.version'));assert.equal(d().open,false);
  await p.run(`boardPlanOpen('bt_1')`);p.button(d(),'Start with 1 task').onclick();await settle();assert.equal(last('board_plan_start').version,p.run('server.version'));assert.equal(d().open,false);assert.equal(p.run('boardPlanHash()'),'');
  // Closing keeps what was just typed. A plan that waits no more opens its item instead.
  await p.run(`boardPlanOpen('bt_1')`);field('p2','textarea').value='At the last moment';field('p2','textarea').oninput();p.button(d(),'Close').onclick();await settle();assert.equal(last('board_plan_save').tasks[0].detail,'At the last moment');
  p.run(`refuse='This plan was started already: its tasks are on the board'`);await p.run(`boardPlanOpen('bt_1')`);assert.equal(p.run('opened.at(-1)'),'bt_1');p.run(`refuse=''`);
  // Someone who may only read it has no buttons that change it.
  p.run('may=false');await p.run(`boardPlanOpen('bt_1')`);assert(!p.button(d(),/^Start with/)&&!p.button(d(),'Add a task')&&!p.button(d(),'Drop'));assert.match(flat(),/Only an owner/);p.run('may=true');
  assert.deepEqual([1,2,3,4,11,12,13,21,112].map(n=>p.run(`boardPlanNth(${n})`)),['1st','2nd','3rd','4th','11th','12th','13th','21st','112th']);
  // The tick in Add and the setting.
  assert.equal(p.run(`JSON.stringify([boardPlanTick().get(),(()=>{const t=boardPlanTick();t.put(true);return t.get()})()])`),'[{},{"plan_first":true}]');
  p.run(`var s;boardPlanSetting(true).then(x=>s=x)`);await settle();const pick=p.walk(p.run('s.box')).find(n=>n.tag==='select'),num=p.walk(p.run('s.box')).find(n=>n.type==='number');assert.equal(num.parentNode.hidden,true);
  pick.value='never';await p.run('s.save()');assert.equal(count('board_plan_settings_set'),0);pick.value='big';pick.onchange();assert.equal(num.parentNode.hidden,false);num.value='6';await p.run('s.save()');assert.deepEqual(last('board_plan_settings_set'),{mode:'big',more_than:6});

  // What the agent assumed.
  p.run(`var rows=[{id:'a1',text:'Prices are in euros',state:'',said:''},{id:'a2',text:'Round up',state:'wrong',said:'to the cent'}],t={id:'bt_2',project:'P',status:'done',handoff:'',assumed:rows},again=0,ruled=null;
    function agentRulesOwner(){return true}function agentRulesAdd(pid,g,done){ruled=[pid,g];return done()}answer=async()=>'dollars';
    var paint=()=>{const b=el('div');b.append(...boardAssumedPart(t,async()=>{again++}));return b}`);
  assert.equal(p.run(`boardAssumedPart({assumed:[]},()=>{}).length`),0);let box=p.run('paint()');assert.match(p.flat(box),/What the agent assumed/);assert.match(p.flat(box),/It should be: to the cent/);
  assert.equal(p.walk(box).filter(n=>n.tag==='button').length,3);   // the one that went back has none
  const right=p.button(box,'Right');assert.equal(right.getAttribute('aria-label'),'Right: Prices are in euros');right.onclick();await settle();assert.deepEqual(last('board_assumed_answer'),{id:'a1',answer:'right'});
  p.button(box,'Wrong').onclick();await settle();assert.deepEqual(last('board_assumed_answer'),{id:'a1',answer:'wrong',words:'dollars'});p.run('answer=async()=>null');const c=count('board_assumed_answer');p.button(box,'Wrong').onclick();await settle();assert.equal(count('board_assumed_answer'),c);
  p.button(box,'Keep as a rule').onclick();await settle();assert.deepEqual(JSON.parse(p.run('JSON.stringify(ruled)')),['P',{text:'Prices are in euros',evidence:[{kind:'item',ref:'bt_2'}],button:'Keep as a rule'}]);assert.deepEqual(last('board_assumed_answer'),{id:'a1',answer:'rule'});
  p.run(`t.status='review';t.handoff='h1'`);box=p.run('paint()');assert(!p.button(box,'Wrong'));assert(p.button(box,'Right'));p.run('may=false');assert.equal(p.walk(p.run('paint()')).filter(n=>n.tag==='button').length,0);
  console.log('plan first: ok');
})().catch(e=>{console.error(e);process.exit(1)});
