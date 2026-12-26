// node portal_tests/catch_up_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.206.0 (UX-17, UX-18, UX-19; static/js/catch-up.js and static/js/blockers.js), in the notification pane since 1.285.0: Since you last
// looked counts only what happened after the marked point, keeps one line per incident, says which parts failed (and Mark as read waits for
// them); Mark as read and Undo move the point and nothing else does; Coming up shows conflicts and clock changes; each kind of stuck task gets its
// own next step, and no unknown computer is said to let this device go offline.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {nodes,mk,walk,text}=require('./stand_in_dom.js')();
const prefs={},counts={},went=[];for(const id of ['seen','next']){const n=mk('div');n.id='notes-'+id;n.contains=()=>false}
let up={now:0,hours:48,items:[{kind:'test',name:'unit',project_name:'App',at:2e9,zone:'UTC',hosts:['Runner'],estimate_label:'Length unknown',note:'The clocks in UTC move forward 60 minutes before this run.',conflict:['lint']}],conflicts:[{first:'unit',second:'lint'}]};
let fail=false;
const now=Date.now()/1000,at=now-3600;
const env={el:mk,$:id=>nodes[id],Date,Intl,JSON,Promise,
  prefGet:(k,f)=>prefs[k]??f,prefSet:(k,v)=>{prefs[k]=v;return 'browser'},window:{cuNoStart:true},run:f=>f,timeEl:()=>mk('time','then'),view(v){went.push(v)},boardOpen:async id=>{went.push(id)},recentShow(){},recentMark(){},recentCount(k,n){counts[k]=n},recentPart:id=>nodes['notes-'+id],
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
const box=()=>nodes['notes-seen'],next=()=>nodes['notes-next'];
(async()=>{
  prefs['aihub.catchup.seen']={at,prev:null};
  await env.cuRefresh();
  const t=text(box());
  for(const want of ['Since ','Waiting or stuck','Pick a plan','It asks: Which plan?','Open the task and reply to the agent.','Finished','Fix login','Decided','Deploy r9','Approved','Incidents','App','Board spending: $1.50 reported, $0.25 more estimated (2 runs)'])assert(t.includes(want),want);
  assert(!t.includes('Old')&&!t.includes('$9'),'only what happened after the point');assert.equal(counts.seen,4);assert.equal(counts.next,1);
  // A line opens what it is about.
  await walk(box()).find(n=>n.tag==='button'&&text(n).includes('Pick a plan')).onclick();assert.deepEqual(went,['b1'])   // 1.301.0: over the page;
  // The bell's dot: something came after the pane was last open.
  assert.equal(env.cuFresh(at),1);assert.equal(env.cuFresh(now+60),0);
  // Coming up, by day.
  for(const want of ['unit','App · on Runner · Length unknown','1 on the same computer at once.','Same computer at the same time as lint','The clocks in UTC move forward'])assert(text(next()).includes(want),want);
  assert.equal(env.cuDay(now),'Today');assert.equal(env.cuDay(now+86400),'Tomorrow');
  // Opening the pane does not move the point; Mark as read does, and Undo puts it back.
  await env.cuRefresh(true);assert.equal(prefs['aihub.catchup.seen'].at,at);
  const mark=()=>walk(box()).find(n=>n.tag==='button'&&n.textContent==='Mark as read');
  mark().onclick();await new Promise(r=>setTimeout(r,10));
  assert(prefs['aihub.catchup.seen'].at>at&&prefs['aihub.catchup.seen'].prev===at);assert(text(box()).includes("You're up to date"));assert(!mark(),'nothing to mark');
  walk(box()).find(n=>n.tag==='button'&&n.textContent==='Undo').onclick();await new Promise(r=>setTimeout(r,10));
  assert.equal(prefs['aihub.catchup.seen'].at,at);
  // 1.258.1: the hub sends the newest ones only. When all of them are new and it has older ones, the part says there may be more.
  const four=[1,2,3,4].map(i=>({at:at+i,decision:'approved',what:'r'+i})),got=x=>({decisions:{status:'fulfilled',value:x}}),line=x=>env.cuCatchUp({...env.cuSummary(at,got(x)),failed:[]},{at,prev:null},now).map(text).join(' ');
  assert.match(line({decided:four,decided_more:true}),/R4.*There may be more/);
  assert.doesNotMatch(line({decided:[...four.slice(0,3),{at:at-9,decision:'declined',what:'old'}],decided_more:true}),/Old|There may be more/);
  // A part that fails: said, Retry offered, and Mark as read waits.
  fail=true;await env.cuRefresh(true);
  assert(text(box()).includes('Could not load the Board')&&mark().disabled);
  // Someone who may not read what runs next is not asked for.
  env.portalMay=()=>false;let asked=0;const api=env.api;env.api=(...a)=>{asked++;return api(...a)};await env.cuRefresh(true);assert.equal(asked,0);
  console.log('Since you last looked: since the marked point only, one line per incident, failed parts block Mark as read, Undo; Coming up by day');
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
  // Hub 1.307.0: a paused project is the reason, and not "It waits its turn".
  const held=B({status:'todo',stopped:'Automation is paused for this project: tests',pickup:{}});assert.equal(held.kind,'held');assert.match(held.why,/paused for this project: tests\./);assert.match(held.who,/^You/);
  console.log('Why a task is stuck: healthy, stopped computer, usage hold, approval and missing folder each get their own next step');
})().catch(e=>{console.error(e);process.exitCode=1});
