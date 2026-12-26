// node portal_tests/setting_why_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.208.0 (UX-21; static/js/setting-why.js): the pop-up says what holds, where it comes from, who may change it (and who to ask when
// you may not), the work it affects and a reset preview that changes nothing; Reset first checks nothing changed; an Automation or Internet
// form opened before someone else's change cannot save over it, and its own saves keep working.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {nodes,mk,walk,text}=require('./stand_in_dom.js')();
let version='v1',calls=[],may=true;
const page={setting:'automation',value:[{action:'Hand board work out',allowed:false,why:'Automation is paused for this project'}],
  sources:[{name:'This project paused',value:'yes',wins:true},{name:'Automation policy',value:'everything',wins:false}],conflicts:[],
  who_changes:'Hub owners: the project\'s Tools, Automation.',affected:[{id:'t1',title:'Fix login',how:'wait: paused'}],
  reset:[{action:'Hand board work out',allowed:true,why:'Allowed by the policy'}]};
const body=mk('body');body.append=x=>{x.parentNode=body};
const env={el:mk,$:id=>nodes[id],document:{body},run:f=>async()=>f(),notice(){},openDialog:d=>{d.open=true},askYesNo:async()=>true,portalMay:()=>may,projects:[{id:'p1',name:'App'}],
  api:async(op,args)=>{calls.push([op,args]);if(op==='setting_effective')return {...page,version};if(op==='control_get')return {policy:{}};if(op==='control_set'){version='v'+(+version.slice(1)+1);return {ok:true}}return {}}};
env.window=env;
vm.createContext(env);
vm.runInContext(fs.readFileSync(__dirname+'/../static/js/setting-why.js','utf8'),env);
const dlg=()=>nodes['se-dialog'];
const btn=l=>walk(dlg()).find(n=>n.tag==='button'&&n.textContent===l);
(async()=>{
  await env.seOpen('automation','p1');
  const t=text(dlg());
  assert.equal(dlg().children[0].className,'dialog-head');assert.equal(dlg().children[0].children[0].id,'se-title','the title stands in the head of the pop-up (hub 1.307.0)');
  for(const want of ['What runs by itself · App','What holds now','Hand board work out: not now (Automation is paused for this project)','Where it comes from','This project paused','Who can change it','Work it affects','Fix login: wait: paused'])assert(t.includes(want),want);
  btn('Preview reset').onclick();assert(text(dlg()).includes('After a reset: Hand board work out: allowed'));
  assert(!calls.some(c=>c[0]==='control_set'),'a preview changes nothing');
  // Reset when something changed meanwhile: stopped, nothing saved.
  version='v9';await btn('Reset to default').onclick();
  assert(!calls.some(c=>c[0]==='control_set'));
  // Someone who may not change it: who to ask, and no Reset button.
  may=false;await env.seOpen('automation','p1');
  assert(text(dlg()).includes('You cannot change this yourself')&&!btn('Reset to default'));may=true;
  // The form guard: opened at v9, someone else saves (v10), our save is stopped; then a fresh open saves, and our own next save works too.
  calls=[];version='v9';await env.api('control_get',{project_id:'p1'});await new Promise(r=>setTimeout(r,5));
  version='v10';
  await assert.rejects(env.api('control_set',{project_id:'p1',policy:{}}),/changed since you opened it/);
  assert(!calls.some(c=>c[0]==='control_set'),'the stale save is stopped');
  await env.api('control_get',{project_id:'p1'});await new Promise(r=>setTimeout(r,5));
  await env.api('control_set',{project_id:'p1',policy:{}});
  await env.api('control_set',{project_id:'p1',policy:{}});
  assert.equal(calls.filter(c=>c[0]==='control_set').length,2,'its own saves keep working');
  console.log('Why a setting wins: sources, who may change it, reset preview, stale saves stopped');
})().catch(e=>{console.error(e);process.exitCode=1});
