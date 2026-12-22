// node portal_tests/controller_plan_test.js
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const src=fs.readFileSync(__dirname+'/../static/js/board.js','utf8');
function el(tag,textContent){
  return {tag,textContent,isConnected:true,children:[],append(...xs){this.children.push(...xs)},
    focus(){},setAttribute(){},replaceChildren(){this.children=[]}};
}
const tree=node=>[node,...(node.children||[]).flatMap(tree)];
const find=(box,text)=>tree(box).find(n=>n.textContent===text);
let allowed=true,confirm=false,loaded=null;
const calls=[],steps=[{kind:'task',title:'Check',size:'small'}];
// hub 1.226.0: the two questions here are the portal's own (askYesNo), so they answer later and prepareRecovery is awaited
const env={el,document:{createElement:el},portalMay:()=>allowed,askYesNo:async()=>confirm,
  bField:(name,input)=>input,bButton:(textContent,cls,click)=>({textContent,click}),pill:el,BOARD_PILL:{},
  api:async(op,args)=>{
    calls.push({op,args});
    if(op==='board_task_add')return {id:'one'};
    if(op==='recipe_flow_get')return {project:'p',plans:[{title:'Goal',steps,status:'done'}]};
    throw Error(op);
  }};
vm.runInNewContext(src.slice(src.indexOf('function rfPlanner'),src.indexOf('async function recipeFlowOpen')),env);
const open=()=>env.rfPlanner({id:'recipe'},'p',[],draft=>{loaded=draft});
(async()=>{
  const box=open();tree(box).find(n=>n.tag==='textarea').value='Prototype';
  const bad={id:'test',kind:'task',title:'Test',task:'abc',state:'failed',task_status:'needs_you',note:'private'};
  const run={state:'failed',project:'p',pinned:true,id:'run1',revision:7,steps:[bad,{id:'build',state:'done'},{id:'ship',state:'blocked'}]};
  const draft=env.rfRecovery(run,'p');
  assert.match(draft,/test .*abc/);assert.match(draft,/build/);assert.match(draft,/ship/);assert(!draft.includes('private'));
  for(const change of [{project:'other'},{state:'running'},{pinned:false}])assert.equal(env.rfRecovery({...run,...change},'p'),'');
  for(const change of [{kind:'deploy'},{kind:'approval'},{task_status:'cancelled'},{task_status:'done'}])
    assert.equal(env.rfRecovery({...run,steps:[{...bad,...change}]},'p'),'');
  await box.prepareRecovery(draft);assert.equal(tree(box).find(n=>n.tag==='textarea').value,'Prototype');
  confirm=true;await box.prepareRecovery(draft);confirm=false;
  assert.equal(tree(box).find(n=>n.tag==='textarea').value,draft);
  const ask=find(box,'Request a plan');
  await ask.click();assert.equal(calls.length,0);
  confirm=true;await ask.click();
  assert.equal(calls[0].args.plan_only,true);assert.equal(calls[0].args.use_tools,false);
  assert.equal(calls[0].args.project_id,'p');assert.equal(loaded,null);
  find(box,'Load into editor').click();assert.deepEqual(loaded,steps);
  assert.deepEqual(calls.map(c=>c.op),['board_task_add','recipe_flow_get']);
  allowed=false;assert(!find(open(),'Request a plan'));
  console.log('Draft confirmation, refresh, manual import and permissions passed');
})().catch(e=>{console.error(e);process.exitCode=1});
