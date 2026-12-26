// node portal_tests/polish_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.210.1, the quality-of-life pass (static/js/polish.js and the toast and request helpers in static/js/base.js) against small stand-ins:
// the tab title says where you are; checkpoint and handoff text stays with its project; a field with no label takes its placeholder as its
// name; a selected row says so; Home's update line is not read out; a toast shows inside the open pop-up and returns to the page; a long
// message stays longer; a request that never reached the hub says so in plain words and still reads as a lost answer.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=__dirname+'/../static/js/';

/* ---- polish.js ---- */
const fields={};
for(const id of ['summary','prompt','next-steps','handoff-note','handoff-agent'])fields[id]={id,value:''};
const doc={title:'AI Hub',body:null,getElementById:id=>fields[id]||null};
const env={document:doc,window:{polishNoStart:true},currentView:'home',current:null,setTimeout,Promise,WeakSet,Map};
env.window.window=env.window;
vm.createContext(env);
vm.runInContext(fs.readFileSync(root+'polish.js','utf8'),env);
const run=code=>vm.runInContext(code,env);

// 1. The title: the hub's name alone on Home, the place first elsewhere, a project by its name; a renamed hub is picked up.
assert.equal(run('polishTitle()'),'AI Hub');
run("currentView='board'");assert.equal(run('polishTitle()'),'Board · AI Hub');assert.equal(doc.title,'Board · AI Hub');
run("currentView='detail';current={id:'p1',name:'Jobsite'}");assert.equal(run('polishTitle()'),'Jobsite · AI Hub');
run("current=null");assert.equal(run('polishTitle()'),'Project · AI Hub');
run("currentView='settings'");assert.equal(run("polishTitle('Mission Control')"),'Settings · Mission Control');
run("currentView='home'");assert.equal(run('polishTitle()'),'Mission Control');
// A title that already has a place in it (a reload on another view) still yields the hub's name.
const env2={document:{title:'Skills · Lab Hub',getElementById:()=>null},window:{polishNoStart:true},currentView:'memories',current:null,setTimeout,Promise,WeakSet,Map};
vm.createContext(env2);vm.runInContext(fs.readFileSync(root+'polish.js','utf8'),env2);
assert.equal(vm.runInContext('polishTitle()',env2),'Memories · Lab Hub');

// 2. Drafts stay with their project: A's text leaves when B opens, B's own text is kept apart, and A's comes back.
fields.summary.value='Fixed the parser';fields['handoff-note'].value='Stopped at step 3';
run("polishDraftSwitch('A','B')");
assert.equal(fields.summary.value,'');assert.equal(fields['handoff-note'].value,'');
fields.summary.value='B work';
run("polishDraftSwitch('B','A')");
assert.equal(fields.summary.value,'Fixed the parser');assert.equal(fields['handoff-note'].value,'Stopped at step 3');
run("polishDraftSwitch('A','B')");assert.equal(fields.summary.value,'B work');
// The same project again (a refresh, another revision) changes nothing; with no project named nothing moves.
run("polishDraftSwitch('B','B')");assert.equal(fields.summary.value,'B work');
run("polishDraftSwitch('B',null)");assert.equal(fields.summary.value,'B work');
// Emptied text is forgotten, not brought back.
fields.summary.value='';run("polishDraftSwitch('B','C')");run("polishDraftSwitch('C','B')");assert.equal(fields.summary.value,'');
// The first project opened (nothing open before) keeps what is in the boxes out of the others.
fields.prompt.value='typed early';run("polishDraftSwitch(null,'D')");assert.equal(fields.prompt.value,'');

// 3. Names for fields with none.
const label=(text,kids=[])=>({tag:'label',textContent:text,childNodes:kids,contains:x=>kids.includes(x)});
const input=(o={})=>{const a={...o.attrs};const n={tagName:o.tag||'INPUT',id:o.id||'',dataset:{},options:o.options,
  getAttribute:k=>a[k]===undefined?null:a[k],setAttribute:(k,v)=>{a[k]=String(v)},closest:()=>o.label||null,
  ownerDocument:{querySelector:()=>o.forLabel||null},attrs:a};return n};
env.inp=input;
const need=n=>{env.n=n;return run('polishNeedsName(n)')},name=n=>{env.n=n;return run('polishNameFor(n)')};
assert.equal(need(input({attrs:{placeholder:'Filter tasks'}})),true);
assert.equal(name(input({attrs:{placeholder:'  Filter tasks '}})),'Filter tasks');
assert.equal(need(input({attrs:{placeholder:'x','aria-label':'Search'}})),false,'a label of its own is kept');
assert.equal(need(input({attrs:{placeholder:'x',title:'Search'}})),false);
assert.equal(need(input({attrs:{type:'checkbox'}})),false,'tick boxes are named by their label text');
assert.equal(need(input({attrs:{type:'hidden'}})),false);
const inner=input({attrs:{placeholder:'x'}});
assert.equal(need(Object.assign(inner,{closest:()=>label('Title',[{textContent:'Title'},inner])})),false,'a wrapping label with words names it');
const bare=input({attrs:{placeholder:'x'}});
assert.equal(need(Object.assign(bare,{closest:()=>label('',[bare])})),true,'a wrapping label with no words does not');
assert.equal(need(input({id:'q',attrs:{placeholder:'x'},forLabel:{textContent:'Search your hub'}})),false,'a label for it names it');
assert.equal(name(input({tag:'SELECT',options:[{value:'',textContent:'Any project'},{value:'p',textContent:'P'}]})),'Any project');
assert.equal(name(input({tag:'SELECT',options:[{value:'a',textContent:'Alpha'}]})),'','a real first choice is not a name');
assert.equal(name(input({})),'');
// The sweep names each field once and leaves a later label alone.
const a1=input({attrs:{placeholder:'Reason'}}),a2=input({attrs:{placeholder:'x','aria-label':'Mine'}}),a3=input({});
env.rootEl={querySelectorAll:()=>[a1,a2,a3]};
assert.equal(run('polishNameFields(rootEl)'),1);
assert.equal(a1.attrs['aria-label'],'Reason');assert.equal(a1.dataset.polishNamed,'1');assert.equal(a2.attrs['aria-label'],'Mine');assert.equal(a3.attrs['aria-label'],undefined);
assert.equal(run('polishNameFields(rootEl)'),0,'a field is looked at once');

// 4. A selected row says so, and stops saying so.
const row=cls=>{const a={};return {className:cls,matches:s=>s.split(',').some(x=>cls.split(' ').includes(x.trim().slice(1))),
  classList:{contains:c=>row.cur.className.split(' ').includes(c)},getAttribute:k=>a[k],setAttribute:(k,v)=>{a[k]=v},removeAttribute:k=>{delete a[k]},attrs:a}};
let r=row('file selected');row.cur=r;env.r=r;run('polishMarkSelected(r)');assert.equal(r.attrs['aria-current'],'true');
r.className='file';run('polishMarkSelected(r)');assert.equal(r.attrs['aria-current'],undefined);
r=row('panel selected');row.cur=r;env.r=r;run('polishMarkSelected(r)');assert.equal(r.attrs['aria-current'],undefined,'only rows the portal marks by look');

// 5. Home's update line: routine ticks are not read out; problems are.
assert.equal(run("polishHomeSaid('Updating Home…')"),'');
assert.equal(run("polishHomeSaid('Updating Home...')"),'');
assert.equal(run("polishHomeSaid('Updated 14:03:07')"),'');
assert.equal(run("polishHomeSaid('Loading your workspace…')"),'');
assert.equal(run("polishHomeSaid('Some sections could not load.')"),'Some sections could not load.');
assert.equal(run("polishHomeSaid('Updates paused while using Home controls.')"),'Updates paused while using Home controls.');

// Wiring: view and openProject are wrapped; a project that fails to open gives the page its text back.
{
  const f={};for(const id of ['summary','prompt','next-steps','handoff-note','handoff-agent'])f[id]={id,value:''};
  const w={};const d={title:'AI Hub',body:null,getElementById:id=>f[id]||null};
  const e={document:d,window:w,currentView:'home',current:{id:'A',name:'Alpha'},setTimeout,Promise,WeakSet,Map};
  w.view=name=>{e.currentView=name};
  let fail=false;
  w.openProject=id=>fail?Promise.reject(Error('gone')):Promise.resolve().then(()=>{vm.runInContext("current={id:'"+id+"',name:'Beta'};currentView='detail'",e)});
  vm.createContext(e);
  vm.runInContext('var view=window.view,openProject=window.openProject;',e);
  vm.runInContext(fs.readFileSync(root+'polish.js','utf8'),e);
  w.view('board');
  assert.equal(d.title,'Board · AI Hub');
  f.summary.value='alpha text';
  (async()=>{
    await w.openProject('B');await new Promise(r=>setTimeout(r,0));
    assert.equal(f.summary.value,'','B opens without A\'s text');assert.equal(d.title,'Beta · AI Hub');
    f.summary.value='beta text';fail=true;
    await w.openProject('C').catch(()=>{});await new Promise(r=>setTimeout(r,0));
    assert.equal(f.summary.value,'beta text','a project that did not open leaves the page with its own text');
    fail=false;vm.runInContext("current={id:'B',name:'Beta'}",e);
    w.openProject=null;
    after();
  })().catch(err=>{console.error(err);process.exit(1)});
}

function after(){
/* ---- base.js: toasts and requests ---- */
const base=fs.readFileSync(root+'base.js','utf8');
const mk=(tag)=>{const n={tag,children:[],parentNode:null,listeners:{},
  get nextSibling(){const p=n.parentNode;if(!p)return null;return p.children[p.children.indexOf(n)+1]||null},
  append(x){if(x.parentNode)x.parentNode.children=x.parentNode.children.filter(c=>c!==x);x.parentNode=n;n.children.push(x)},
  insertBefore(x,ref){if(x.parentNode)x.parentNode.children=x.parentNode.children.filter(c=>c!==x);x.parentNode=n;n.children.splice(n.children.indexOf(ref),0,x)},
  contains(x){return x===n||n.children.some(c=>c.contains&&c.contains(x))},matches:s=>s===':modal'&&n.modal,
  addEventListener(t,fn){(n.listeners[t]=n.listeners[t]||[]).push(fn)},fire(t){for(const fn of (n.listeners[t]||[]).splice(0))fn()}};return n};
const main=mk('main'),box=mk('div'),afterBox=mk('section'),dlg=mk('dialog'),dlg2=mk('dialog');
main.append(box);main.append(afterBox);
let open=[];
const tdoc={activeElement:null,querySelectorAll:()=>open};
const t={document:tdoc,navigator:{onLine:true},setTimeout,clearTimeout,TypeError,Error};
vm.createContext(t);
const from=base.indexOf('const TOAST_MS'),to=base.indexOf('function dismissToast');
vm.runInContext(base.slice(from,to),t);
vm.runInContext(base.slice(base.indexOf('function apiUnreachable'),base.indexOf('async function api(')),t);
t.box=box;
// No pop-up: the toasts stay where they are.
vm.runInContext('toastHost(box)',t);assert.equal(box.parentNode,main);
// A modal pop-up opens: the toasts move into it; when it closes they go back to their place in the page.
dlg.modal=true;open=[dlg];vm.runInContext('toastHost(box)',t);assert.equal(box.parentNode,dlg);
open=[];dlg.fire('close');assert.equal(box.parentNode,main);assert.equal(main.children[0],box,'back before what followed it');
// Two open: the one in use (it holds the focus) gets them; a pop-up that is not modal never does.
dlg2.modal=true;open=[dlg,dlg2];tdoc.activeElement=dlg;vm.runInContext('toastHost(box)',t);assert.equal(box.parentNode,dlg);
tdoc.activeElement=null;vm.runInContext('toastHost(box)',t);assert.equal(box.parentNode,dlg2);
dlg.modal=dlg2.modal=false;vm.runInContext('toastHost(box)',t);assert.equal(box.parentNode,main);
// 1.306.2: a pop-up that clears itself when it closes (Add widgets) takes the box with it; it goes back to the page all the same, and is found again.
dlg.addEventListener('close',()=>{dlg.children=[];box.parentNode=null});
dlg.modal=true;open=[dlg];vm.runInContext('toastHost(box)',t);assert.equal(box.parentNode,dlg);open=[];dlg.fire('close');assert.equal(box.parentNode,main);assert.equal(main.children[0],box);
open=[dlg];vm.runInContext('toastHost(box)',t);assert.equal(box.parentNode,dlg);
t.$=()=>box;assert.equal(vm.runInContext('noticeBox()',t),box);
dlg.children=[];box.parentNode=null;t.$=()=>null;assert.equal(vm.runInContext('noticeBox()',t),box,'the box that left the page is brought back');assert.equal(box.parentNode,dlg);
open=[];dlg.modal=false;vm.runInContext('toastHost(box)',t);assert.equal(box.parentNode,main);
// A fault in a script is said in plain words; what the hub answers is left as it is.
{const from=base.indexOf('const SCRIPT_FAULT'),c={console:{error(){}}};vm.createContext(c);vm.runInContext(base.slice(from,base.indexOf('/* Scripts that want to hear',from)),c);
 for(const bad of ["Cannot read properties of null (reading 'querySelector')",'x is not defined','a.b is not a function','undefined is not an object'])assert.match(c.plainError(bad),/^Something went wrong on this page/,bad);
 for(const good of ['The board is not defined for this project','Name the files','Cannot read the file: it is binary','Sign in to continue, then retry.'])assert.equal(c.plainError(good),good)}
// Reading time: a short message keeps the base time, a long one stays longer, never past 15 s.
const toast=n=>({querySelector:()=>({textContent:'x'.repeat(n)})});
t.toast=toast;
assert.equal(vm.runInContext('toastMs(toast(20))',t),5200);
assert(vm.runInContext('toastMs(toast(160))',t)>9000);
assert.equal(vm.runInContext('toastMs(toast(2000))',t),15000);
assert.equal(vm.runInContext('toastMs(null)',t),5200);
// A request that never left: plain words, still a TypeError, still read as a lost answer by the create form and the waiting list.
const lost=/fetch|network|timed? ?out|connection|abort|failed to load|502|503|504|gateway/i;   // projects.js projectLost, pending-outcomes.js poLost
for(const f of ['projects.js','pending-outcomes.js'])assert(fs.readFileSync(root+f,'utf8').includes(String(lost).slice(1,-2)),f+' still reads a lost answer this way');
const e1=vm.runInContext("apiUnreachable(new TypeError('Failed to fetch'))",t);
assert(e1 instanceof t.TypeError);assert.match(e1.message,/Could not reach the hub/);assert(lost.test(e1.message));assert.equal(e1.cause.message,'Failed to fetch');
t.navigator.onLine=false;const e2=vm.runInContext("apiUnreachable(new TypeError('Load failed'))",t);
assert.match(e2.message,/offline/);assert(lost.test(e2.message));
// A cancelled or timed-out request, and an ordinary error, pass through unchanged.
const ab=vm.runInContext("(()=>{const e=new Error('The operation was aborted');e.name='AbortError';return apiUnreachable(e)===e})()",t);assert(ab);
const ord=vm.runInContext("(()=>{const e=new Error('Not allowed');return apiUnreachable(e)===e})()",t);assert(ord);
console.log('Polish: title per view, drafts per project, names for bare fields, selected rows, quiet Home line, toasts inside pop-ups, plain network errors');
}
