// node portal_tests/pending_outcomes_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.205.0 (UX-15; static/js/pending-outcomes.js): a watched write whose answer is lost is listed under Waiting to confirm instead of
// being forgotten; Check status asks with a read only and says done, no longer waiting, not done or unknown; nothing is sent again; another
// tab sees the same result; an action the Hub cannot be asked about stays unknown; other errors and other operations pass through unchanged.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {nodes,mk,walk,text}=require('./stand_in_dom.js')();
const store={},local={getItem:k=>store[k]??null,setItem:(k,v)=>{store[k]=String(v)},removeItem:k=>{delete store[k]}};
let writes=[],down=false,inbox={waiting:[{id:'deploy:9'}]};
const main=mk('main');main.id='main';
const env={el:mk,$:id=>id==='pending-outcomes'&&nodes[id]&&!nodes[id].parentNode?null:nodes[id],document:{querySelector:()=>main,body:main},localStorage:local,location:{pathname:'/'},
  portalWhoData:{hub_account:true},Date,JSON,setTimeout:()=>{},
  api:async(op,args)=>{if(['approval_approve','board_add','approval_decline'].includes(op)){writes.push(op);if(down)throw Error('Failed to fetch');return {ok:true}}
    if(op==='approvals_inbox'){if(down)throw Error('Failed to fetch');return inbox}if(op==='board_task_get')return {status:'todo'};throw Error('Unknown operation')}};
env.window=env;
vm.createContext(env);
vm.runInContext(fs.readFileSync(__dirname+'/../static/js/pending-outcomes.js','utf8'),env);
const box=()=>{const n=nodes['pending-outcomes'];return n&&n.parentNode?n:null};
const row=()=>walk(box()).find(n=>n.classList&&n.classList.contains('po-row'));
(async()=>{
  // An answer that comes back is untouched.
  assert.deepEqual(JSON.parse(JSON.stringify(await env.api('approval_approve',{id:'deploy:9'}))),{ok:true});
  assert(!box(),'nothing listed when the Hub answered');
  // A lost answer: listed, with a plain error, and nothing is sent again.
  down=true;
  await assert.rejects(env.api('approval_approve',{id:'deploy:9'}),/Waiting to confirm/);
  assert.equal(writes.length,2);
  assert(text(box()).includes('Waiting to confirm')&&text(box()).includes('Approve deploy:9'));
  // Check status while still down: still waiting; nothing written.
  const key=row().dataset.key;await env.poCheck(key);
  assert(row().className.includes('po-waiting'));assert.equal(writes.length,2,'a check never writes');
  // Back up, still waiting in the Hub: not done.
  down=false;await env.poCheck(key);assert(row().className.includes('po-not'));assert(text(box()).includes('You can do it again yourself'));
  // Decided meanwhile: no longer waiting.
  inbox={waiting:[]};await env.poCheck(key);assert(row().className.includes('po-gone'));
  // Another tab of the same account reads the same result from storage.
  const scope=Object.keys(store).find(k=>k.startsWith('aihub.pending.'));assert(scope&&scope.includes('hub-account'));
  assert.equal(JSON.parse(store[scope])[0].state,'gone');
  // An action the Hub cannot be asked about stays unknown, with where to look.
  down=true;await assert.rejects(env.api('board_add',{title:'Fix the login'}));
  const bad=walk(box()).filter(n=>n.classList&&n.classList.contains('po-row'))[1];
  assert(text(bad).includes('Outcome unknown')&&text(bad).includes('Look in the Board'));
  assert(!walk(bad).some(n=>n.tag==='button'&&n.textContent==='Check status'),'no check where none exists');
  // Other errors and other operations pass through unchanged.
  down=false;await assert.rejects(env.api('nope'),/Unknown operation/);
  // Dismiss removes it everywhere.
  env.poDismiss(key);env.poDismiss(bad.dataset.key);assert(!box());assert(!Object.keys(store).some(k=>k.startsWith('aihub.pending.')));
  // Storage refused: the list lives for this visit.
  local.setItem=()=>{throw Error('denied')};down=true;
  await assert.rejects(env.api('approval_decline',{id:'x'}));assert(text(box()).includes('Decline x'));
  console.log('Waiting to confirm: lost answers listed, read-only checks, nothing resent, shared across tabs, unknowns stay unknown');
})().catch(e=>{console.error(e);process.exitCode=1});
