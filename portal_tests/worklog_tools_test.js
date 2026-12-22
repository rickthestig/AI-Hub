// node portal_tests/worklog_tools_test.js
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const src=fs.readFileSync(__dirname+'/../static/js/board.js','utf8');
function el(tag,textContent){
  return {tag,textContent,children:[],classList:{toggle(){}},setAttribute(){},removeAttribute(){},focus(){this.focused=true},
    append(...xs){this.children.push(...xs)},replaceChildren(...xs){this.children=xs},remove(){},
    querySelectorAll(){return this.children.filter(b=>b.tag==='button'&&!b.hidden)}};
}
const env={el,bInput:()=>({...el('input'),value:''}),bButton:(title,cls,click)=>({...el('button',title),click})};
vm.runInNewContext(src.slice(src.indexOf('function wlTool('),src.indexOf('async function workLogOpen')),env);
async function test(){
  let finish,calls=0;
  const project=el('select');
  const box=env.wlToolbox(project,[
    env.wlTool('Tests','Find revision',true,'bisect',async out=>{calls++;await new Promise(done=>finish=done);out.append('stale')}),
    env.wlTool('Setup','Offline',false,'drafts',out=>out.append('current'))]);
  const [,query,hint,groups,panel]=box.children;
  const [tests,setup]=groups.children;
  const first=tests.children[1].children[0],second=setup.children[1].children[0];
  setup.open=true;query.value='BISECT';query.oninput();assert(tests.open&&setup.hidden);
  query.value='missing';query.oninput();assert.match(hint.textContent,/No tools/);
  query.onkeydown({key:'Escape',preventDefault(){},stopPropagation(){}});assert(!tests.open&&setup.open);
  await first.click();assert(project.focused);assert.equal(calls,0);
  project.value='demo';box.resetProject();
  const delayed=first.click();await second.click();finish();await delayed;
  assert.deepEqual(panel.children.at(-1).children,['current']);
  box.resetProject();assert.equal(panel.children.length,0);
  const sent=[];
  let reason=null;
  const controls={api:async(op,args)=>sent.push([op,args.reason]),askText:async()=>reason,wlControl:async()=>{}};
  vm.runInNewContext(src.slice(src.indexOf('async function wlPause('),src.indexOf('async function wlControl(')),controls);
  await controls.wlPause(null,'demo');assert.equal(sent.length,0);
  reason='';await controls.wlPause(null,'demo');assert.deepEqual(sent[0],['control_pause','']);
  console.log('Tool filtering, project selection, stale output and pause cancellation passed');
}
test().catch(e=>{console.error(e);process.exitCode=1});
