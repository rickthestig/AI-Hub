// node portal_tests/offline_reconcile_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.209.0 (UX-23; static/js/offline-reconcile.js): each changed field shows the saved, your and the hub's value; only fields you alone
// changed start ticked; Use mine sends only the ticked fields; Keep the hub's sends nothing of yours; Copy my draft keeps your text; the
// status line counts drafts and says when the hub was last reached.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {mk,walk,text}=require('./stand_in_dom.js')();
let calls=[],copied='',notes=[];
const env={el:mk,run:f=>async()=>f(),notice:t=>notes.push(t),tell:async()=>{},navigator:{clipboard:{writeText:async t=>{copied=t}}},Date,
  api:async(op,args)=>{calls.push([op,args]);return {}}};
vm.createContext(env);
vm.runInContext(fs.readFileSync(__dirname+'/../static/js/offline-reconcile.js','utf8'),env);
const c={id:'odc_1',task:'t1',fields:[{field:'title',base:'Write the email',base_known:true,mine:'Email (laptop)',hub:'Email (hub)',kind:'conflict'},
  {field:'detail',base:'Draft it.',base_known:true,mine:'Draft it today.',hub:'Draft it.',kind:'yours_only'}]};
(async()=>{
  const li=env.odConflict(c,()=>{});
  const t=text(li);
  for(const want of ['Write the email','Email (laptop)','Email (hub)','Both changed it','Only you changed it','1 field changed on both sides'])assert(t.includes(want),want);
  const boxes=walk(li).filter(n=>n.tag==='input');assert.equal(JSON.stringify(boxes.map(b=>b.checked)),'[false,true]','only yours-alone starts ticked');
  const b=l=>walk(li).find(n=>n.tag==='button'&&n.textContent===l);
  await b('Copy my draft').onclick();assert.equal(copied,'title: Email (laptop)\ndetail: Draft it today.');
  await b('Use mine for ticked fields').onclick();
  assert.equal(JSON.stringify(calls.pop()),JSON.stringify(['offline_resolve',{id:'odc_1',keep:'mine',fields:['detail']}]));
  await b("Keep the hub's").onclick();
  assert.equal(JSON.stringify(calls.pop()),JSON.stringify(['offline_resolve',{id:'odc_1',keep:'theirs'}]));
  assert.match(env.odStatusLine({queue:[1,2]}),/^2 drafts waiting on this desktop\. Not reached the hub/);
  assert.match(env.odStatusLine({queue:[],contact:1.8e9}),/^0 drafts waiting.*Last reached the hub/);
  console.log('Offline conflicts: field by field, only yours ticked, only ticked fields sent, draft copied, drafts and last contact shown');
})().catch(e=>{console.error(e);process.exitCode=1});
