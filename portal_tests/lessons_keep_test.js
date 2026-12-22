// node portal_tests/lessons_keep_test.js (hub_tests/portal_data_cases.py runs it)
// Hub 1.231.0: keeping one lesson, or the look every 30 seconds, leaves the words you typed in another, and changed settings, alone.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
(async()=>{
  const fs=require('node:fs'),src=fs.readFileSync(__dirname+'/../static/js/board.js','utf8'),cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b));
  const p=env([],{pre:`currentView='board';function undoOffer(){}function undoText(a){return a}`+cut('function bField(','function bButton('),ids:{'board-view':'div'}});
  p.run('window=globalThis');p.load('js/lessons.js');
  p.run(`var L=(i,more)=>({id:'l'+i,name:'L'+i,text:'text '+i,target:'memory',project:'P',project_name:'P',examples:[],source:'review',seen:2,skill:'',...more}),lessons=[L(1),L(2),L(3)],S={on:true,review:true,owner:true,failure:false,in_prompts:true,choices:{auto:['off','project_memories']},auto:'off',ranges:{min_seen:[1,9]},min_seen:2};
   auto=(op,a)=>op==='board_lessons'?(a.state?{lessons:[]}:{lessons:[...lessons],counts:{offered:lessons.length},settings:S,skills:['s']}):op==='board_lesson_accept'?(lessons=lessons.filter(l=>l.id!==a.id),{result:'ok'}):{}`);
  const list=()=>p.nodes['lessons-list'],row=i=>list().children.find(r=>r.dataset.lesson==='l'+i),area=i=>p.walk(row(i)).find(n=>n.tag==='textarea');
  await p.run('lessonsRefresh(true)');await settle();assert.equal(list().children.length,3);
  const r2=row(2),r3=row(3);area(2).value='my careful rewording';
  p.button(row(1),'Keep').onclick();await settle();
  assert.equal(row(1),undefined);assert(row(2)===r2&&row(3)===r3);assert.equal(area(2).value,'my careful rewording');
  // The timer's look with the same answer, then with other words from the hub for the edited one and for one nobody edited.
  await p.run('lessonsRefresh()');await settle();assert(row(3)===r3);
  p.run(`lessons=[L(2,{text:'newer',seen:3}),L(3,{text:'newer 3'})]`);await p.run('lessonsRefresh()');await settle();
  assert.equal(area(2).value,'my careful rewording');assert.match(p.flat(row(2)),/Your text is kept/);assert.equal(area(3).value,'newer 3');
  // Gone while edited: still there to copy, without Keep; an unedited one just goes.
  p.run(`lessons=[]`);await p.run('lessonsRefresh()');await settle();
  assert.equal(row(3),undefined);assert.equal(area(2).value,'my careful rewording');assert.equal(p.button(row(2),'Keep').parentNode.hidden,true);assert.match(p.flat(row(2)),/no longer waits/);
  await p.run('lessonsRefresh()');await settle();assert.equal(p.walk(row(2)).filter(n=>n.classList.contains('lesson-gone')).length,1);
  // Back (an Undo elsewhere): its buttons come back.
  p.run(`lessons=[L(2)]`);await p.run('lessonsRefresh()');await settle();assert.equal(p.button(row(2),'Keep').parentNode.hidden,false);assert.equal(area(2).value,'my careful rewording');
  p.run(`lessons=[]`);await p.run('lessonsRefresh()');await settle();p.button(row(2),'Remove it').onclick();await settle();assert.equal(row(2),undefined);
  // Its own Keep, with edited words, does not leave it behind.
  p.run(`lessons=[L(4)]`);await p.run('lessonsRefresh()');await settle();area(4).value='edited';p.button(row(4),'Keep').onclick();await settle();
  assert.equal(p.run(`calls.filter(c=>c[0]==='board_lesson_accept').pop()[1].text`),'edited');assert.equal(row(4),undefined);
  // Settings: a changed box stays until it is saved.
  const tick=()=>p.walk(p.nodes['lessons-settings']).filter(n=>n.type==='checkbox')[0];tick().checked=false;await p.run('lessonsRefresh()');await settle();assert.equal(tick().checked,false);
  p.button('lessons-settings','Save settings').onclick();p.run('S.on=false');await settle();assert.equal(p.run(`calls.filter(c=>c[0]==='board_lessons_set').pop()[1].on`),false);
  p.run('S={...S,review:false}');await p.run('lessonsRefresh()');await settle();assert.equal(p.walk(p.nodes['lessons-settings']).filter(n=>n.type==='checkbox')[1].checked,false,'saved: follows the hub again');
  console.log('lessons keep edits: ok');
})().catch(e=>{console.error(e);process.exit(1)});
