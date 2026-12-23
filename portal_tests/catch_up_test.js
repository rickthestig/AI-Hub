// node portal_tests/catch_up_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.206.0 (UX-17, UX-18, UX-19; static/js/catch-up.js and static/js/blockers.js): the catch-up counts only what happened after the
// reviewed point, keeps one line per incident, says which parts failed (and Mark reviewed waits for them); Mark reviewed and Undo move the
// point and nothing else does; What runs next shows conflicts and clock changes and says it sends nothing; each kind of stuck task gets its
// own next step, and no unknown computer is said to let this device go offline.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {nodes,mk,walk,text}=require('./stand_in_dom.js')();
const prefs={};let up={now:0,hours:48,items:[{kind:'test',name:'unit',project_name:'App',at:2e9,zone:'UTC',hosts:['Runner'],estimate_label:'Length unknown',note:'The clocks in UTC move forward 60 minutes before this run.',conflict:['lint']}],conflicts:[{first:'unit',second:'lint'}]};
let fail=false;
const now=Date.now()/1000,at=now-3600;
const ov=mk('div');ov.id='home-overview';const page=mk('section');page.append(ov);ov.before=x=>page.insertBefore(x,ov);
const env={el:mk,$:id=>nodes[id],Date,Intl,JSON,Promise,
  prefGet:(k,f)=>prefs[k]??f,prefSet:(k,v)=>{prefs[k]=v;return 'browser'},window:{},
  api:async(op)=>{
    if(op==='board_completed')return {rows:[{status:'done',title:'Old',finished:at-10},{status:'done',title:'Fix login',finished:at+10}]};
    if(op==='board_list'){if(fail)throw Error('timeout');return {columns:{needs_you:[{id:'b1',title:'Pick a plan',status:'needs_you',note:'Which plan?',updated:at+20}],underway:[{id:'b2',title:'Quiet',status:'underway',updated:at-50,pickup:{}}]}}}
    if(op==='approvals_inbox')return {decided:[{at:at+5,decision:'approved',what:'deploy r9'},{at:at-5,decision:'declined',what:'old'}]};
    if(op==='incidents_list')return {incidents:[{created:at+30,projects:['App'],state:'open'},{created:at-30,projects:['Old'],state:'open'}]};
    if(op==='cost_ledger')return {attempts:[{at:at+1,state:'settled',cost:1.5},{at:at+2,state:'held',estimate:0.25},{at:at-1,state:'settled',cost:9}]};
    if(op==='upcoming_runs')return up;
    throw Error('unknown')}};
vm.createContext(env);
for(const f of ['blockers.js','catch-up.js'])vm.runInContext(fs.readFileSync(__dirname+'/../static/js/'+f,'utf8'),env);
const box=()=>nodes['home-catchup'];
(async()=>{
  prefs['aihub.catchup.seen']={at,prev:null};
  await env.cuRefresh();
  const t=text(box());
  for(const want of ['4 new','1 task finished: Fix login','Pick a plan','It asks: Which plan?','Next step: Reply to the agent in its pop-up.','1 decision made','Incident opened for App','Board spending: $1.50 reported, $0.25 more estimated (2 runs)'])assert(t.includes(want),want);
  assert(!t.includes('Old')&&!t.includes('$9'),'only what happened after the point');
  // What runs next.
  for(const want of ['What runs next (48 hours): 1, 1 on the same computer at once','Same computer at the same time as lint','The clocks in UTC move forward','Length unknown','Reading this sends nothing.'])assert(t.includes(want),want);
  // Opening Home again does not move the point; Mark reviewed does, and Undo puts it back.
  await env.cuRefresh(true);assert.equal(prefs['aihub.catchup.seen'].at,at);
  const mark=()=>walk(box()).find(n=>n.tag==='button'&&n.textContent==='Mark reviewed');
  mark().onclick();await new Promise(r=>setTimeout(r,10));
  assert(prefs['aihub.catchup.seen'].at>at&&prefs['aihub.catchup.seen'].prev===at);
  walk(box()).find(n=>n.tag==='button'&&n.textContent==='Undo').onclick();await new Promise(r=>setTimeout(r,10));
  assert.equal(prefs['aihub.catchup.seen'].at,at);
  // 1.258.1: the hub sends the newest decisions only. When all of them are new and it has older ones, the count says "or more"; past three, "and more".
  const four=[1,2,3,4].map(i=>({at:at+i,decision:'approved',what:'r'+i})),got=x=>({decisions:{status:'fulfilled',value:x}}),line=x=>text(env.cuCatchUp({...env.cuSummary(at,got(x)),failed:[]},{at,prev:null},now));
  assert.match(line({decided:four,decided_more:true}),/: 4 or more new.*4 or more decisions made: approved r1; approved r2; approved r3 and more/);
  assert.match(line({decided:[...four.slice(0,3),{at:at-9,decision:'declined',what:'old'}],decided_more:true}),/: 3 new.*3 decisions made: approved r1; approved r2; approved r3(?! and more)/);
  assert.match(line({decided:four}),/: 4 new.*4 decisions made/);
  // A part that fails: said, Retry offered, and Mark reviewed waits.
  fail=true;await env.cuRefresh(true);
  assert(text(box()).includes('Could not load the Board')&&mark().disabled);
  console.log('Catch up: since the reviewed point only, one line per incident, failed parts block Mark reviewed, Undo; what runs next');
  // Why a task is stuck: one next step per kind.
  const N=1e9,B=t=>env.uxBlocker(t,N);
  const healthy=B({status:'underway',pickup:{taken_by:'eg-server',heartbeat:N-60}});
  const stopped=B({status:'underway',pickup:{taken_by:'eg-server',heartbeat:N-3*3600,lease:'lost'}});
  const budget=B({status:'todo',pickup:{retry_at:N+3600,retry_reason:'out of usage',since:N-60}});
  const approval=B({status:'todo',needs_yes:true,pickup:{}});
  const mount=B({status:'todo',pickup:{retry_reason:'No such file or directory: /srv/data',taken_by:'laptop'}});
  const kinds=[healthy,stopped,budget,approval,mount].map(b=>b.kind);
  assert.deepEqual(kinds,['healthy','receiver','budget','approval','mount']);
  assert.equal(new Set([healthy,stopped,budget,approval,mount].map(b=>b.action)).size,5,'a different next step for each');
  assert.match(healthy.offline,/can go on without this device/);
  assert.match(stopped.offline,/^Unknown/,'no recent sign: never says this device may go offline');
  assert.match(B({status:'underway',pickup:{alert:'unclaimed'}}).offline,/cannot say/);
  assert.equal(B({status:'done'}),null);
  console.log('Why a task is stuck: healthy, stopped computer, usage hold, approval and missing folder each get their own next step');
})().catch(e=>{console.error(e);process.exitCode=1});
