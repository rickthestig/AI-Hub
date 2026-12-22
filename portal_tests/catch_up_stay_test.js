// node portal_tests/catch_up_stay_test.js (hub_tests/portal_data_cases.py runs it)
// Hub 1.231.0: Home's Since you last looked and What runs next stay open through a refresh, are read at most once a minute and only on
// Home, wait while you are in one of them, and say "50 or more" when the hub's answer was cut at 50.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
(async()=>{
  const p=env(['js/catch-up.js'],{pre:`currentView='home';async function homeRefresh(){}`,ids:{'home-overview':'div','home-refresh':'button'}});
  p.run(`var full=50;auto=op=>op==='board_completed'?{rows:Array.from({length:full},(_,i)=>({title:'t'+i,status:'done',finished:Date.now()/1000})),total:240,more:full===50}:op==='upcoming_runs'?{items:[]}:op==='board_list'?{columns:{}}:op==='approvals_inbox'?{decided:[]}:op==='incidents_list'?{incidents:[]}:{attempts:[]}`);
  const box=()=>p.nodes['home-catchup'],mark=()=>p.button(box(),'Mark reviewed');
  await p.run('homeRefresh()');await settle();
  assert.match(p.flat(box()),/50 or more new/);assert.match(p.flat(box()),/50 or more tasks finished: t0, t1, t2 and more/);
  box().children[0].open=true;
  // Within the minute: nothing is asked and nothing moves.
  p.run('calls.length=0');const kept=box().children[0];
  await p.run('homeRefresh()');await settle();assert.equal(p.run('calls.length'),0);assert.equal(box().children[0],kept);
  // After it: read again, still open.
  await p.advance(61000);await p.run('homeRefresh()');await settle();
  assert.equal(p.run('calls.length'),6);assert.notEqual(box().children[0],kept);assert.equal(box().children[0].open,true);assert(!box().children[1].open);
  // Another page on screen, or a hidden tab: not read.
  await p.advance(61000);p.run(`calls.length=0;currentView='board'`);await p.run('homeRefresh()');p.run(`currentView='home';document.hidden=true`);await p.run('homeRefresh()');await settle();
  assert.equal(p.run('calls.length'),0);p.run('document.hidden=false');
  // While you are on a button in it the sections stay; they are renewed once you have left.
  const here=box().children[0];p.document.activeElement=mark();
  await p.run('homeRefresh()');await settle();assert.equal(p.run('calls.length'),6);assert.equal(box().children[0],here);
  p.document.activeElement=p.body;p.fire(box(),'focusout');await p.advance(500);assert.notEqual(box().children[0],here);assert.equal(box().children[0].open,true);
  // Mark reviewed asks at once, and Home's own Refresh too.
  p.run('calls.length=0');mark().onclick();await settle();assert.equal(p.run('calls.length'),6);
  p.nodes['home-refresh'].click();await settle();assert.equal(p.run('calls.length'),12);
  p.run('full=3');p.nodes['home-refresh'].click();await settle();assert.match(p.flat(box()),/: 3 new/);assert.doesNotMatch(p.flat(box()),/or more/);
  console.log('catch up stays: ok');
})().catch(e=>{console.error(e);process.exit(1)});
