// Run with node portal_tests/home_board_test.js. No network or provider access.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=name=>fs.readFileSync(__dirname+'/../static/js/'+name+'.js','utf8');
const nodes={},calls=[];
function el(tag,textContent='',cls=''){
  return {tag,textContent,cls,children:[],dataset:{},classList:{add(){}},
    setAttribute(){},append(...items){this.children.push(...items)},prepend(...items){this.children.unshift(...items)},
    get childElementCount(){return this.children.length},replaceChildren(fragment){this.children=fragment.children},
    contains(){return false},querySelector(){return null},blur(){}};
}
function walk(node){return [node,...(node.children||[]).flatMap(walk)]}
const box=nodes['home-overview']=el('div');
const has=text=>walk(box).some(n=>n.textContent===text);
let finish,broken=true,focused,opened,chosen;
const slow=new Promise(resolve=>{finish=resolve});
const env={setTimeout,clearTimeout,AbortController,el,$:id=>nodes[id],run:f=>f,window:{},currentView:'home',portalWho:async()=>({}),portalMay:()=>true,
  document:{createDocumentFragment:()=>el('fragment'),querySelectorAll:()=>[]},portalDeadline(){},
  BOARD_COLS:[],BOARD_PILL:{},pill:el.bind(null,'span'),approvalsOpen(){opened=true},approvalsFocusOn(id){focused=id},
  busyHandler:(_,fn)=>fn,boardAdd:ctx=>{chosen=ctx.project},ago:()=>'',timeEl:()=>el('time'),
  api:async op=>{
    calls.push(op);
    if(op==='board_list')return {columns:{todo:[{title:'Check pickup',status:'todo',pickup:{alert:'unclaimed'}}]}};
    if(op==='decision_inbox')return {incidents:[{key:'deploy:p',what:'Review release',kind:'deploy',repeats:2}],deferred:[]};
    if(op==='approvals_inbox')return {waiting:[{id:'abc',what:'Deploy now',kind:'deploy'}]};
    if(op==='board_insights')return {workers:[],runs:[],checks:[{project:'Project',stale:true,count:1}]};
    if(op==='list_projects'){if(broken)throw Error('timeout');return [{id:'p',name:'Recovered'}]}
    return slow;
  }};
vm.createContext(env);
vm.runInContext(source('home'),env);
nodes['home-state']=el('p');nodes['home-refresh']=el('button');
(async()=>{
  const loading=env.homeRefresh();
  await new Promise(resolve=>setImmediate(resolve));
  assert(has('Waiting for pickup'));
  finish({projects:Array.from({length:6},(_,i)=>({name:'Release '+i,homes:[{state:i===5?'failed':'live'}]}))});
  await loading;
  assert(has('Release 5')&&has('Projects unavailable'));
  assert.equal(calls.filter(op=>op==='decision_inbox').length,1);
  const beforeRetry=calls.length;
  broken=false;
  await walk(box).find(n=>n.textContent==='Retry').onclick();
  assert(has('Recovered')&&!has('Projects unavailable'));
  assert.deepEqual(calls.slice(beforeRetry),['list_projects']);
  assert(has('Failed deployments (1)')&&has('Tasks (1)')&&has('Checks to rerun (1)')&&has('Approvals (1)'));
  const approval=walk(box).find(n=>n.tag==='button'&&walk(n).some(x=>x.textContent==='Deploy now'));
  approval.onclick();assert.equal(focused,'abc');assert(opened);
  await walk(box).find(n=>n.textContent==='New task').onclick();assert.equal(chosen,'p');
  let incident;
  env.approvalsDecisionOpen=key=>{incident=key};
  await env.homeRefresh();
  assert(has('Review release')&&!has('Deploy now'));
  walk(box).find(n=>n.tag==='button'&&walk(n).some(x=>x.textContent==='Review release')).onclick();
  assert.equal(incident,'deploy:p');
  env.portalMay=op=>!['board_task_add','approvals_inbox','decision_inbox'].includes(op);
  await env.homeRefresh();
  assert(!has('Review release')&&!has('New task')&&!has('Deploy now')&&!has('Checks to rerun (1)'));
  assert.equal(env.groupHome({columns:{needs_you:Array.from({length:9},()=>({status:'needs_you'}))}}).attention.items.length,9);
  const board=source('board');
  const build=board.slice(board.indexOf('  const density=el('),board.indexOf('  const acts=',board.indexOf('  const density=el(')));
  const storage={getItem(){return this.value},setItem(k,v){this.value=v}};
  const render=()=>vm.runInNewContext('(()=>{'+build+' return density})()',{el,box,localStorage:storage});
  const field=render();field.value='compact';field.onchange();
  assert.equal(render().value,'compact');assert.equal(box.dataset.density,'compact');
  console.log('Progressive Home, pickup alert, failed deploy, section retry and board preference passed');
})().catch(e=>{console.error(e);process.exitCode=1});
