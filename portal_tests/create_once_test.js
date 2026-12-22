// node portal_tests/create_once_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.203.0 (UX-12; static/js/projects.js): one request id per intent, kept through a retry; a lost answer leaves the form open as Still
// checking and asks the Hub about that request only (never a name match); Not created offers Send again with the same id; an older Hub that
// cannot confirm says so; starter files are written only on revision 0 and an answer lost after they were saved is recognised.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {nodes,mk,walk,text}=require('./stand_in_dom.js')();
const src=fs.readFileSync(__dirname+'/../static/js/projects.js','utf8');
const from=src.indexOf('let projectCreateIntent=null;'),to=src.indexOf('/* 1.197.0 (START-06): a project made');
const form=mk('form');form.id='create-form';const acts=mk('div',undefined,'actions');form.append(acts);form.querySelector=()=>acts;
acts.before=x=>{form.insertBefore(x,acts)};
const cancel=mk('button');cancel.id='cancel-project';cancel.addEventListener=()=>{};
const name=mk('input');name.id='name';const desc=mk('input');desc.id='description';
let submits=0;form.requestSubmit=()=>{submits++;return form.onsubmit()};form.reset=()=>{name.value='';desc.value='';starter.value=''};
const starter={value:''},creationField={hidden:true},creationProfile={value:''};
let calls=[],mode='ok',created=null,opened=null,notes=[],project={id:'p1',name:'Demo',revision:0,manifest:{}};
const env={el:mk,$:id=>id==='create-state'&&nodes[id]&&!nodes[id].parentNode?null:nodes[id],busyHandler:(b,f)=>f,notice:t=>notes.push(t),shut(){},refresh:async()=>{},openProject:async id=>{opened=id},
  projectStarterBanner(){},projectStarterRetry:null,projectStarters:{software:['Software project','Setup']},starter,creationField,creationProfile,
  crypto:require('node:crypto').webcrypto,btoa,atob,TextEncoder,
  api:async(op,args)=>{calls.push([op,args]);
    if(op==='create_project'){
      if(args.check_only){if(mode==='older')throw Error("create_project() got an unexpected keyword argument 'check_only'");if(mode==='down')throw Error('Failed to fetch');return created?{...created,state:'created',replayed:true}:{state:'not_found'}}
      if(mode==='lose'){created={...project};throw Error('Failed to fetch')}
      if(mode==='lose-before')throw Error('Failed to fetch');
      created={...project};return {...project,state:'created'}}
    if(op==='get_project')return project;
    if(op==='checkpoint'){if(mode==='lose-starter'){project={...project,revision:1,manifest:args.manifestAfter};throw Error('network')}project={...project,revision:1};return {revision:1}}
    return {}}};
vm.createContext(env);
vm.runInContext(src.slice(from,to),env);
const state=()=>nodes['create-state'];
const button=label=>walk(form).find(n=>n.tag==='button'&&n.textContent===label);
(async()=>{
  // A lost answer after the Hub made it: the form stays, Check status finds it by request, nothing is created twice.
  name.value='Demo';mode='lose';
  await form.onsubmit();
  const id1=calls.find(c=>c[0]==='create_project')[1].request_id;
  assert.match(id1,/^web-[0-9a-f]{24}$/);
  assert(calls.some(c=>c[1].check_only),'it asks about this request');
  assert(!calls.some(c=>c[0]==='list_projects'),'never a name match');
  assert.equal(opened,'p1','the confirmed project opens');
  assert.equal(calls.filter(c=>c[0]==='create_project'&&!c[1].check_only).length,1,'sent once');
  // Lost before the Hub saw it: Not created, and Send again uses the same id.
  calls=[];created=null;opened=null;name.value='Second';mode='lose-before';
  await form.onsubmit();
  assert(text(state()).includes('Not created'));
  const first=calls.find(c=>c[0]==='create_project'&&!c[1].check_only)[1].request_id;
  mode='ok';await button('Send again').onclick();
  const sent=calls.filter(c=>c[0]==='create_project'&&!c[1].check_only).map(c=>c[1].request_id);
  assert.equal(sent.length,2);assert.equal(sent[1],first,'the retry is the same request');
  assert.equal(opened,'p1');
  // A new intent with the same name is a new request.
  calls=[];name.value='Second';await form.onsubmit();
  assert.notEqual(calls[0][1].request_id,first,'a deliberate second Create gets its own id');
  // An older Hub: say it cannot confirm, and offer Projects instead of guessing.
  calls=[];created=null;name.value='Third';mode='lose-before';project={id:'p1',name:'Demo',revision:0,manifest:{}};
  mode='older';env.api=(orig=>async(op,args)=>{if(op==='create_project'&&!args.check_only)throw Error('Failed to fetch');return orig(op,args)})(env.api);
  await form.onsubmit();
  assert(text(state()).includes('Cannot confirm')&&button('Open Projects'),'an older Hub cannot confirm');
  console.log('Create once: one id per intent, Still checking by request, Send again reuses it, older hubs say so');
  // Starter files: written on revision 0 only; an answer lost after they were saved is recognised from the manifest.
  const files={'README.md':Buffer.from('# A\n').toString('base64')};
  project={id:'p2',revision:0,manifest:{}};mode='ok';
  assert.equal(await env.projectStarterSave({id:'p2',summary:'s',files}),'');
  const h=require('node:crypto').createHash('sha256').update('# A\n').digest('hex');
  project={id:'p2',revision:1,manifest:{'README.md':h}};
  assert.equal(await env.projectStarterSave({id:'p2',summary:'s',files}),'','already there: done, nothing written');
  project={id:'p2',revision:2,manifest:{'README.md':'other'}};calls=[];
  assert.match(await env.projectStarterSave({id:'p2',summary:'s',files}),/Nothing was overwritten/);
  assert(!calls.some(c=>c[0]==='checkpoint'),'a later save is never overwritten');
  project={id:'p2',revision:0,manifest:{}};mode='lose-starter';
  assert.match(await env.projectStarterSave({id:'p2',summary:'s',files}),/Retry checks whether they were saved/);
  console.log('Starter files: revision 0 only, recognised when already saved, never over a later save');
})().catch(e=>{console.error(e);process.exitCode=1});
