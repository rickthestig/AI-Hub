// node portal_tests/project_objectives_test.js
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const source=fs.readFileSync(__dirname+'/../static/js/board.js','utf8');
function el(tag,textContent){
  return {tag,textContent,isConnected:true,children:[],setAttribute(){},
    append(...items){this.children.push(...items)},replaceChildren(){this.children=[]},
    addEventListener(name,fn){this[name]=fn}};
}
let release,allowed=false;
const calls=[];
const ctx={el,countNoun:(n,w)=>n+' '+w+(n===1?'':'s'),portalMay:()=>allowed,bSelect:()=>({value:'small',addEventListener(){}}),
  bField:(_,input)=>input,bButton:(_,cls,click)=>({click}),api:(op,args)=>{
    calls.push([op,args]);return new Promise(resolve=>{release=resolve});
  }};
vm.runInNewContext(source.slice(source.indexOf('function boardReadinessPreview'),source.indexOf('function boardAdd(context')),ctx);
const tasks=Array.from({length:16},(_,id)=>({id,kind:'task',product:'a'}));
const groups=ctx.projectWorkGroups([...tasks,{kind:'product',id:'a'},{id:17,product:'missing'},{id:18}]);
assert.equal(groups.goals.length,1);assert.equal(groups.goals[0].children.length,16);assert.equal(groups.other.length,2);
(async()=>{
  const form=el('form'),project=el('select');project.value='A';
  ctx.boardReadinessPreview(form,project);assert.equal(form.children.length,0);
  allowed=true;ctx.boardReadinessPreview(form,project);
  const [,,size,button,result]=form.children[0].children;
  const first=button.click();project.value='B';project.change();release({});await first;
  assert.equal(result.children.length,0);
  size.value='big';const second=button.click();
  release({missing:['Missing image'],agents_ready:1,hosts:[]});await second;
  assert.equal(result.children[1].textContent,'Missing image.');
  // hub 1.307.0: what holds the whole project comes first, and no computer is called ready under it
  const third=button.click();release({held:{why:'Automation is paused for this project',where:'project'},missing:['Automation is paused for this project'],agents_ready:1,hosts:[{label:'eg',eligible:true,why:[]}]});await third;
  assert.deepEqual(result.children.map(n=>n.textContent),['Nothing starts there now.','Automation is paused for this project.']);
  assert.equal(calls[1][1].project_id,'B');assert.equal(calls[1][1].size,'big');
  assert(calls.every(([op])=>op==='board_preflight'));
  console.log('Objective membership, readiness permissions and stale response handling passed');
})().catch(e=>{console.error(e);process.exitCode=1});
