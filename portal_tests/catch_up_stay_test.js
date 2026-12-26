// node portal_tests/catch_up_stay_test.js (hub_tests/portal_data_cases.py runs it)
// Hub 1.231.0, in the notification pane since 1.285.0 (static/js/recent-messages.js, catch-up.js): the pane's three parts and their tabs; what
// they show is read at most once a minute, never in a hidden tab; a part waits while you are in it; what is new after an update stands on
// top; the bell's dot goes when the pane opens; and someone without the right sees messages only.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const PRE=`var window=globalThis,prefs={},may=true,noticeListeners=[];cuNoStart=true;function portalMay(){return may}function prefGet(k,f){return k in prefs?prefs[k]:f}function prefSet(k,v){prefs[k]=v}
  var full=50;auto=op=>op==='board_completed'?{rows:Array.from({length:full},(_,i)=>({id:'i'+i,title:'t'+i,status:'done',finished:Date.now()/1000})),total:240,more:full===50}:op==='upcoming_runs'?{items:[]}:op==='board_list'?{columns:{}}:op==='approvals_inbox'?{decided:[]}:op==='incidents_list'?{incidents:[]}:{attempts:[]};`;
const make=()=>{const p=env([],{pre:PRE});p.env.shortcutsNoStart=true;for(const f of ['shortcuts','catch-up','recent-messages'])p.load('js/'+f+'.js');return p};
(async()=>{
  const p=make(),box=()=>p.document.getElementById('notes-seen'),tab=id=>p.document.getElementById('notes-tab-'+id),bell=p.document.getElementById('hub-tool-bell'),mark=()=>p.button(box(),'Mark as read');
  await p.run('cuRefresh()');await settle();
  assert.equal(p.run('calls').length,6);assert.match(p.flat(box()),/Show 45 more/);assert.match(p.flat(box()),/There may be more/);assert.equal(tab('seen').querySelector('.count').textContent,'50');
  assert(bell.classList.contains('has-dot'));assert.match(bell.getAttribute('aria-label'),/new since you last opened them/);
  // Opening: this part first, the dot goes, and nothing is asked again within the minute.
  p.run('calls.length=0');const kept=box().children[0];bell.click();await settle();
  assert.equal(p.document.getElementById('recent-messages').hidden,false);assert.equal(box().hidden,false);assert.equal(tab('seen').getAttribute('aria-selected'),'true');assert(!bell.classList.contains('has-dot'));
  assert.equal(p.run('calls').length,0);assert.equal(box().children[0],kept);
  // The tabs: a press, and the arrow keys.
  tab('next').click();assert.equal(box().hidden,true);assert.match(p.flat('notes-next'),/Nothing is scheduled/);
  p.fire(p.document.getElementById('notes-tabs'),'keydown',{key:'ArrowRight'});assert.equal(tab('messages').getAttribute('aria-selected'),'true');p.fire(p.document.getElementById('notes-tabs'),'keydown',{key:'Home'});assert.equal(box().hidden,false);
  // After the minute it is read again, but never in a hidden tab.
  await p.advance(61000);p.run('document.hidden=true');await p.run('cuRefresh()');assert.equal(p.run('calls').length,0);p.run('document.hidden=false');
  // While you are on a button in it the part stays; it is renewed once you have left.
  const here=box().children[0];p.document.activeElement=mark();
  await p.run('cuRefresh()');await settle();assert.equal(p.run('calls').length,6);assert.equal(box().children[0],here);
  p.document.activeElement=p.body;p.fire(box(),'focusout');await p.advance(500);assert.notEqual(box().children[0],here);
  // Mark as read asks at once.
  p.run('calls.length=0;full=3');mark().onclick();await settle();assert.equal(p.run('calls').length,6);
  // Without the right to what runs next: messages alone, no tabs.
  const q=make();q.run('may=false');q.document.getElementById('hub-tool-bell').click();await settle();
  assert.equal(q.document.getElementById('notes-tabs').hidden,true);assert.equal(q.document.getElementById('notes-messages').hidden,false);assert.equal(q.run('calls').length,0);
  console.log('catch up stays: ok');
})().catch(e=>{console.error(e);process.exit(1)});
