// node portal_tests/review_surface_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.201.0 (UI-05, UX-REVIEW; static/js/review-surface.js over static/js/approvals.js's decision page) against a stand-in page: the page
// starts with what changed, why it matters, what passed, what is unknown and what the button does; outcomes stay separate (accepting is not
// live); the yes is named for what it does and is off while the evidence is out of date; your note survives a redraw and a decision made
// elsewhere; after a decision, Next decision and Back to list.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {nodes,mk,walk,text,same}=require('./stand_in_dom.js')();
const src=fs.readFileSync(__dirname+'/../static/js/approvals.js','utf8');
const from=src.indexOf('function approvalsDecisionHash'),to=src.indexOf('function approvalsDecisionRefresh');
const session={v:{},getItem(k){return this.v[k]??null},setItem(k,v){this.v[k]=String(v)},removeItem(k){delete this.v[k]}};
let page,opened=null,calls=[],sent=null,notes=[];
const env={el:mk,$:id=>nodes[id],document:{body:mk('body')},sessionStorage:session,location:{pathname:'/ai/'},portalWhoData:{hub_account:false,user:'ana'},run:f=>async()=>f(),notice:t=>notes.push(t),openDialog:d=>{d.open=true},
  approvalsOpen:()=>{opened='list'},
  api:async(op,args)=>{calls.push(op);if(op==='decision_request_changes'){sent=args;return {sent:true,to:'Fixer'}}if(op==='decision_page')return page;if(op==='decision_inbox')return {incidents:[{key:'deploy:p'},{key:'change:q'}]};if(op==='approval_approve'){page={...page,state:'approved',history:[...page.history,{at:2,what:'Approved'}]}}return {}}};
env.document.body.append=x=>{x.parentNode=env.document.body};
env.window=env;
vm.createContext(env);
vm.runInContext('let approvalsDecisionKey="",approvalsDecisionDialog=null;'+src.slice(from,to),env);
vm.runInContext(fs.readFileSync(__dirname+'/../static/js/review-surface.js','utf8'),env);
const dlg=()=>vm.runInContext('approvalsDecisionDialog',env);
const btn=label=>walk(dlg()).find(n=>n.tag==='button'&&n.textContent===label);
(async()=>{
  page={key:'change:q',kind:'change',what:'Fix the greeting',state:'open',repeats:0,latest_revision:8,invalidated:'',risk:['Touches the sign-in page'],next:'Review the fix',
    evidence:{repair:{state:'verified',failure:{state:'failed',revision:7},test:{state:'passed',revision:8}},files:[{path:'src/app.py',status:'changed',diff:'-a\n+b'}]},
    cost:{attempts:1,settled:0.1,unknown:1,estimated:0.2},owner:{decides:'The owner'},history:[{at:1,what:'Asked'}],items:[{id:'a1'}]};
  await env.approvalsDecisionOpen('change:q');
  const top=walk(dlg()).find(n=>n.classList&&n.classList.contains('rv-top'));
  assert(top,'the summary comes first');
  for(const want of ['What changed','1 file: src/app.py (changed)','Why it matters','Touches the sign-in page','What passed','The fix: passed on revision 8',
    'What remains unknown','The whole suite was not run','1 cost not reported yet','What this button does','It does not deploy it','Proposed: yes','Checked: yes','Deployed: not shown here'])
    assert(text(top).includes(want),'shows '+want);
  assert(btn('Approve change')&&!btn('Approve change').disabled,'the yes is named for what it does');
  // 1.207.0 (UX-20): checks side by side, the changes, what can be undone, and Request changes.
  const all=text(dlg());
  for(const want of ['Checks before and after','The failing check','Failed on revision 7','Passed on revision 8','Image not recorded','The whole suite','Not run on the base','Missing',
    'Changes','1 file: 1 line added, 1 removed.','src/app.py (changed) · +1 −1','To go back later, restore the previous revision'])assert(all.includes(want),want);
  const unified=walk(dlg()).find(n=>n.tag==='button'&&n.textContent==='Unified');unified.onclick();
  assert(walk(dlg()).some(n=>n.classList&&n.classList.contains('rv-unified')),'Unified view');
  page.items=[{id:'change:q1'}];await env.approvalsDecisionOpen('change:q');
  await btn('Request changes').onclick();
  assert(text(dlg()).includes('Goes to: The owner')||text(dlg()).includes('Goes to:'),'the recipient is shown');
  assert(text(dlg()).includes('Your private note is not included'));
  await btn('Send to the author').onclick();assert.equal(sent,null,'an empty message is not sent');
  walk(dlg()).find(n=>n.tag==='textarea'&&n.placeholder&&n.placeholder.startsWith('What should')).value='Add a test';
  await btn('Send to the author').onclick();
  assert.equal(JSON.stringify(sent),JSON.stringify({key:'change:q',item:'change:q1',message:'Add a test'}));
  assert(notes.some(t=>t.includes('keeps waiting')));
  assert(text(dlg()).includes('Full evidence, cost and history')&&text(dlg()).includes('Next safe action'),'the full evidence follows');
  // Your note survives a redraw.
  const note=walk(top).find(n=>n.tag==='textarea');note.value='Check the sign-in copy';note.oninput();
  await env.approvalsDecisionOpen('change:q');
  assert.equal(walk(dlg()).find(n=>n.tag==='textarea').value,'Check the sign-in copy');
  // 1.204.0 (UX-13): the note is keyed by hub address, account and decision, with the revision it was written on; another account sees nothing.
  const keys=Object.keys(session.v).filter(k=>k.startsWith('aihub.review.note.'));
  assert.equal(keys.length,1);assert(keys[0].includes('%2Fai%2F|ana|change:q'),keys[0]);
  assert.equal(JSON.parse(session.v[keys[0]]).rev,8);
  assert(text(dlg()).includes('Private note')&&text(dlg()).includes('Kept in this tab for your account only.'));
  env.portalWhoData={hub_account:false,user:'ben'};await env.approvalsDecisionOpen('change:q');
  assert.equal(walk(dlg()).find(n=>n.tag==='textarea').value,'','another account never sees it');
  env.portalWhoData={hub_account:false,user:'ana'};await env.approvalsDecisionOpen('change:q');
  assert.equal(walk(dlg()).find(n=>n.tag==='textarea').value,'Check the sign-in copy');
  // A newer revision: the note says which revision it was written on.
  page={...page,latest_revision:9};await env.approvalsDecisionOpen('change:q');
  assert(text(dlg()).includes('while revision 8 was the latest; it is now 9'));
  page={...page,latest_revision:8};await env.approvalsDecisionOpen('change:q');
  // A 1.201.0 note without an account is removed unread.
  session.v['aihub.review.note.change:q']='old text';await env.approvalsDecisionOpen('change:q');
  assert(!('aihub.review.note.change:q' in session.v));
  // Approving: the page shows it decided, keeps the note, and offers Next decision and Back to list.
  await btn('Approve change').onclick();
  assert(text(dlg()).includes('Accepted: yes')&&text(dlg()).includes('Deployed: not shown here'),'accepting is not shown as live');
  assert(text(dlg()).includes('Your note is still here to copy.'));
  await btn('Next decision').onclick();
  assert(calls.includes('decision_inbox'));
  await btn('Back to list').onclick();assert.equal(opened,'list');
  // Out of date: the yes is off, with the reason.
  page={...page,key:'deploy:p',kind:'deploy',state:'open',invalidated:'Revision 9 arrived after you looked at this on revision 8: the earlier verification no longer counts',history:[]};
  await env.approvalsDecisionOpen('deploy:p');
  const yes=btn('Approve deployment');
  assert(yes&&yes.disabled,'the stale yes is off');
  assert(text(dlg()).includes('Approve is off')&&walk(dlg()).some(n=>n.classList&&n.classList.contains('rv-stale')),'and says why');
  assert(text(walk(dlg()).find(n=>n.classList&&n.classList.contains('rv-top'))).includes('lets this save go live'));
  // Storage refused: the note is kept for this visit, the page says so, and Discard clears it.
  vm.runInContext('rvStore=false;rvMem.clear();',env);
  session.setItem=()=>{throw Error('denied')};
  page={...page,key:'change:z',kind:'change',state:'open',invalidated:'',history:[]};
  await env.approvalsDecisionOpen('change:z');
  const t2=walk(dlg()).find(n=>n.tag==='textarea');t2.value='keep me';t2.oninput();
  assert(text(dlg()).includes('This browser will not keep notes'));
  assert(vm.runInContext('rvUnsaved()',env),'leaving the page asks first');
  btn('Discard note').onclick();assert.equal(t2.value,'');assert(!vm.runInContext('rvUnsaved()',env));
  console.log('Review page: summary first, separate outcomes, named and stale-aware yes, kept note, Next decision and Back to list');
})().catch(e=>{console.error(e);process.exitCode=1});
