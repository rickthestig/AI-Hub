// node portal_tests/board_open_test.js (hub_tests/portal_cases.py runs it)
// A board card's pop-up (boardOpen, static/js/board.js) drawn against a stand-in page: a task like the README refresh run that needs you,
// with a claim that does not match, a failed try and a computer's hand-off, must open without a script error. Hub 1.194.1: the Work Log
// link was appended to the return value of append(), which is undefined, so every card failed with "reading 'append'" and none opened.
// Also: the same error twice keeps one toast (static/js/base.js notice).
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const read=name=>fs.readFileSync(__dirname+'/../static/js/'+name+'.js','utf8');
const nodes={};
function el(tag,text,cls){
  const n={tag,textContent:text,className:cls||'',children:[],dataset:{},style:{},
    classList:{add(...c){n.className=(n.className+' '+c.join(' ')).trim()},remove(){},toggle(){},contains:c=>n.className.split(' ').includes(c)},
    setAttribute(k,v){n['@'+k]=v},removeAttribute(){},addEventListener(){},remove(){n.removed=true},
    append(...xs){n.children=n.children.filter(c=>!xs.includes(c));n.children.push(...xs)},prepend(...xs){n.children.unshift(...xs)},replaceChildren(...xs){n.children=xs},
    insertBefore(x){n.children.unshift(x)},
    querySelector(sel){return walk(n).slice(1).find(x=>typeof x==='object'&&sel.startsWith('.')&&x.classList.contains(sel.slice(1)))||null},
    querySelectorAll(sel){const want=sel.split('.').filter(Boolean);return walk(n).slice(1).filter(x=>typeof x==='object'&&want.every(c=>x.classList.contains(c)))}};
  Object.defineProperty(n,'id',{get(){return n._id},set(v){n._id=v;nodes[v]=n}});
  return n;
}
function walk(n){return [n,...(n&&n.children||[]).flatMap(walk)]}
const text=n=>walk(n).map(x=>typeof x==='string'?x:x.textContent||'').join(' ');
const task={id:'t1',title:'Refresh the README for 1.159.0',status:'needs_you',kind:'task',project:'p1',handoff:'h1',created_by_label:'repeating job',
  note:'opencode on eg-server (computer) could not do it',detail:'Refresh the README',result:'Done',
  verified:{verdict:'mismatch',at:1,counts:{mismatch:1},findings:[{state:'mismatch',claim:'changes only the README files',evidence:'the save also changed docs'}]},
  last_failure:{at:1,who:'opencode',text:'worker exit'},events:[{at:1,text:'Added'}],replies:[]};
let opened=0,worklog=null;
const env={el,$:id=>nodes[id],pill:t=>el('span',t,'pill'),timeEl:()=>el('time'),run:f=>async e=>f(e),busyHandler:(_,fn)=>fn,
  document:{createElement:tag=>el(tag),body:el('body')},Option:function(t,v){return el('option',t)},
  api:async(op,args)=>op==='board_task_get'?(assert.equal(args.id,'t1'),task):op==='board_previews'?[]:{},
  openDialog:d=>{d.open=true;opened++},shut(){},notice(){},workLogTask:id=>{worklog=id},portalMay:()=>true};
vm.createContext(env);
const board=read('board');
vm.runInContext(board.slice(0,board.indexOf('/* ---- skip review')),env);
(async()=>{
  await env.boardOpen('t1');
  assert.equal(opened,1,'the pop-up opened');
  const body=nodes['board-task-body'],all=text(body);
  for(const want of ['Does not match: ','Last failed try','History','Whole history in the Work Log'])assert(all.includes(want),'shows '+want);
  await walk(body).find(x=>x.textContent==='Whole history in the Work Log').onclick();
  assert.equal(worklog,'t1');
  // A second open of the same card (the dialog is reused) works too.
  await env.boardOpen('t1');
  assert.equal(opened,2);
  // static/js/base.js: an error shown again is not stacked.
  const base=read('base'),toasts=el('div');nodes.notice=toasts;
  const t={el,$:id=>nodes[id],icon:()=>el('svg'),anim:()=>null,SPRING:'',setTimeout,clearTimeout};
  vm.runInNewContext(base.slice(base.indexOf('const TOAST_MS'),base.indexOf('const API_BAD'))+';this.notice=notice',t);
  t.notice("Cannot read properties of undefined (reading 'append')",true);
  t.notice("Cannot read properties of undefined (reading 'append')",true);
  t.notice("Cannot read properties of undefined (reading 'append')",true);
  assert.equal(toasts.children.length,1,'one toast for the same error');
  t.notice('Another error',true);
  assert.equal(toasts.children.length,2,'a different error still shows');
  console.log('Board card opens with claims, failure and Work Log link; repeated errors keep one toast');
})().catch(e=>{console.error(e);process.exitCode=1});
