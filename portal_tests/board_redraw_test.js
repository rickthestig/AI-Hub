// node portal_tests/board_redraw_test.js (hub_tests/portal_data_cases.py runs it)
// Hub 1.231.0: the board's redraw keeps what did not change. Same answer: the same card elements. One task changed: only that card. Focus
// stays on its card, also in another column, and goes to the next one when it is gone. A press that began before the redraw is waited for.
// With the small check (board_stamp) answering, the board is read only when it moved; a read that failed does not count as seen.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const is=(a,b,m)=>assert(a===b,m||'the same element');   // never printed: a page is a large thing to print
(async()=>{
  const p=env([],{pre:`currentView='board'`,ids:{'board-view':'section','board-tab':'button'}});
  p.run('window=globalThis');for(const f of ['access-keys','board','board-views','task-panel'])p.load('js/'+f+'.js');
  // focus as a browser has it: one element, the body when it leaves the page
  let at=p.body;Object.defineProperty(p.document,'activeElement',{get(){return p.html.contains(at)?at:p.body},set(n){at=n}});
  const focus=n=>{at=n};
  p.run(`var rows={todo:[],underway:[],review:[],needs_you:[]},refuse=false,noStamp=false,stamp='s1',mins=1;
   const T=(id,more)=>({id,title:'Task '+id,status:'todo',kind:'task',updated:1,created_by_label:'me',...more});
   bvMins=()=>mins+' min';
   auto=(op,a)=>{if(op==='board_list'){if(refuse)throw Error('Busy');const c={todo:[],underway:[],review:[],needs_you:[],...rows};return {items:[],columns:c,counts:Object.fromEntries(Object.entries(c).map(([k,v])=>[k,v.length])),completed_total:0,repeating:{jobs:[]}}}
     if(op==='board_stamp'){if(noStamp)throw Error('Unknown operation');return {stamp}}if(op==='board_completed')return {rows:[],total:0};if(op==='agent_results_list')return [];if(op==='board_shown')return {};throw Error('Unknown operation')}`);
  p.run(`boardAgentsState={};boardRoster=async()=>{};boardSettings=async()=>{};boardInsights=()=>{}`);
  const draw=async()=>{await p.run('boardRefresh()');await p.advance(1);await settle()};
  const cards=()=>p.walk(p.nodes['board-cols']).filter(n=>n.classList.contains('board-card')),card=id=>cards().find(n=>n.dataset.id===id);
  const col=k=>p.walk(p.nodes['board-cols']).find(n=>n.dataset&&n.dataset.col===k),ids=k=>p.walk(col(k)).filter(n=>n.classList.contains('board-card')).map(n=>n.dataset.id).join();
  p.run(`rows={todo:[T('a'),T('b'),T('c')],underway:[T('u',{status:'underway',handoff:'h',pickup:{label:'Running',phase:'run',since:1,taken_by:'pc'}})]}`);
  await draw();assert.equal(ids('todo'),'a,b,c');
  // The same answer: every element is the one that was there.
  const first=new Map(cards().map(n=>[n.dataset.id,n]));await draw();
  for(const [id,n] of first)is(card(id),n,id);
  // Only the minute moved: the card stays, its words change.
  assert.match(p.flat(first.get('u')),/1 min/);p.run('mins=2');await draw();is(card('u'),first.get('u'));assert.match(p.flat(card('u')),/2 min/);assert.match(card('u').attrs['aria-label'],/2 min/);
  // One changed (a note came): that one is drawn anew, the others stay, and focus stays on it.
  focus(card('b'));p.run(`rows.todo=[T('a'),T('b',{note:'Look here'}),T('c')]`);await draw();
  is(card('b')===first.get('b'),false);is(card('a'),first.get('a'));is(card('c'),first.get('c'));is(at,card('b'));
  // A card ticked for a bulk action, no longer selected after it: its tick goes though the card stays.
  const tick=p.walk(card('a').parentNode).find(x=>x.tag==='input'),kept=card('a');tick.checked=true;await draw();is(card('a'),kept);assert.equal(tick.checked,false);
  // Another card goes to another column and the order changes: focus stays where it was, on the same element.
  const b=card('b');p.run(`rows={...rows,todo:[T('c'),T('b',{note:'Look here'})],review:[T('a',{status:'review'})]}`);await draw();
  assert.equal(ids('todo'),'c,b');assert.equal(ids('review'),'a');is(card('b'),b);is(at,b);
  // The focused task itself moves: focus goes with it.
  p.run(`rows={...rows,todo:[T('c')],review:[T('a',{status:'review'}),T('b',{status:'review'})]}`);await draw();is(at,card('b'));assert.equal(ids('review'),'a,b');
  // It is gone: the next card in its list, not the top of the page.
  p.run(`rows={...rows,review:[T('a',{status:'review'})]}`);await draw();is(at,card('a'));
  // Folds: long column, three shown; the fold and its Show more button stay, and Show more brings the newest cards.
  p.run(`rows={todo:Array.from({length:14},(_,i)=>T('f'+i,{group:'g'+i}))}`);await draw();
  const fold=()=>p.walk(col('todo')).find(n=>n.classList.contains('board-fold')),more=()=>p.walk(fold()).find(n=>n.classList.contains('board-fold-more'));
  const f=fold(),m=more();assert(m);p.run(`rows.todo[13].title='Renamed'`);await draw();is(fold(),f);is(more(),m);
  m.onclick();assert.match(p.flat(fold()),/Renamed/);const n14=cards().length;assert.equal(n14,14);await draw();assert.equal(cards().length,14);is(fold(),f);
  // A press under way: the redraw waits for its end.
  const c0=card('f0');p.run(`rows.todo=[T('z')]`);p.fire(p.document,'pointerdown',{target:c0});
  const going=p.run('boardRefresh()');await p.advance(300);is(card('f0'),c0,'the pressed card is still there');
  p.fire(p.document,'pointerup',{target:c0});await p.advance(100);await going;assert.equal(ids('todo'),'z');
  // The small check: nothing moved, nothing read; moved, read once; a read that failed is tried again.
  const reads=()=>p.run(`calls.filter(c=>c[0]==='board_list').length`);
  await p.advance(3100);let n=reads();await p.advance(45000);assert.equal(reads(),n,'nothing moved: not read again');
  p.run(`stamp='s2'`);await p.advance(3100);assert.equal(reads(),n+1);
  p.run(`stamp='s3';refuse=true`);await p.advance(3100);assert.equal(reads(),n+2);p.run('refuse=false');await p.advance(16000);assert.equal(reads(),n+3,'the failed one did not count as seen');
  await p.advance(9000);assert.equal(reads(),n+3);
  // No small check (an older hub): every 20 seconds, as before.
  p.run('noStamp=true');await p.advance(16000);n=reads();await p.advance(60000);assert.equal(reads(),n+3);
  console.log('board redraw: ok');
})().catch(e=>{console.error(e);process.exit(1)});
