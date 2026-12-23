// node portal_tests/project_copy_test.js <hub address> <json> (hub_tests/project_copy_cases.py runs it, against its own local hub with one project of two
// revisions). Hub 1.255.0: Copy this project (static/js/project-copy.js) asking that hub over /api/rpc as the page does: the button, the box with its two
// lists, a copy of an earlier revision, Undo, and the line under a copy's title; then with answers held back: a lost answer keeps the same request, a late
// one for another revision changes nothing, and somebody who may not copy sees no button.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,json]=process.argv,at=JSON.parse(json||'{}'),J=JSON.stringify;
const make=(pre='')=>{
  const p=env([],{pre:`var said=[];notice=(t,e,o)=>{toasts.push(t);said.push(o)};var opened=[];async function openProject(id){opened.push(id);current={id,revision:1,selected_revision:1};await renderProjectCopy()}async function refresh(){}
    function busyHandler(b,f){return ()=>withBusy(b,f)}async function withBusy(b,f){if(b.disabled)return;b.disabled=true;try{return await f()}finally{b.disabled=false}}window=globalThis;var crypto={getRandomValues(a){for(let i=0;i<a.length;i++)a[i]=(seedN=(seedN*7+3)%251);return a}},seedN=1;${pre}`,
    ids:{'project-description':'p','project-edit':'button','settings-project-edit':'button'}});
  const mk=p.document.createElement;p.document.createElement=t=>{const n=mk(t);if(t==='select')Object.defineProperty(n,'value',{get(){const o=n.children.find(o=>o===n._pick)||n.children[0];return o?o.value:''},set(v){n._pick=n.children.find(o=>o.value===String(v))||null}});return n};
  p.load('js/project-copy.js');return p;
};
const flat=(p,n)=>p.walk(n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' ').replace(/\s+/g,' '),find=(p,id)=>p.walk(p.html).find(n=>n.id===id),box=p=>p.walk(p.html).find(n=>n.tag==='dialog');
const send=p=>p.walk(box(p)).find(n=>n.tag==='form').onsubmit({preventDefault(){}});
const plan=(o={})=>({project:'p1',source:'Thesis',name:'Thesis (copy)',revision:3,latest:3,revisions:[{revision:3,created:1,name:'',summary:'x'},{revision:2,created:1,name:'sent',summary:''}],memories:0,along:['2 files of revision 3'],starts:['history'],notes:[],...o});
(async()=>{
  { // against the hub
    const p=make();let busy=0;
    const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Authorization:'Bearer web-secret',Origin:'https://hub.test'},body:J({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d};
    p.run('globalThis').hubAsk=async(op,a)=>{busy++;try{return await ask(op,a)}finally{busy--}};p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');p.run(`current={id:${J(at.project)},revision:2,selected_revision:2}`);
    const tick=async()=>{for(let still=0;still<3;){await settle();await new Promise(r=>setTimeout(r,5));still=busy?0:still+1}},made=()=>[...p.run('calls')].filter(c=>c[0]==='project_copy').length;
    p.run('renderProjectCopy()');await tick();assert.equal(find(p,'project-copy').hidden,false);assert.equal(find(p,'settings-project-copy').hidden,false);assert(!find(p,'project-copied-from'),'no copy itself');
    find(p,'project-copy').onclick({});await tick();const d=box(p);assert(d&&d.open);let t=flat(p,d);assert.equal(find(p,'project-copy-name').value,at.name+' (copy)');assert.match(t,/Comes along 2 files of revision 2/);assert.match(t,/Starts empty or off history board/);assert.match(t,/Its memories, 1/);assert.match(t,/2, the latest: <b>second<\/b>/,'names are text');assert.equal(made(),0);
    const rev=find(p,'project-copy-revision');rev.value='1';rev.onchange();await tick();assert.match(flat(p,d),/2 files of revision 1/);find(p,'project-copy-name').value='  ';send(p);await tick();assert.equal(made(),0);assert.match(flat(p,d),/Give the copy a name\./);
    find(p,'project-copy-name').value='Kept copy';find(p,'project-copy-name').oninput();send(p);send(p);await tick();assert.equal(made(),1,'a double press');assert(!d.open);const id=p.run('opened[opened.length-1]');assert.notEqual(id,at.project);assert.match(p.run('toasts').join(),/Made Kept copy, a copy of revision 1\./);
    t=flat(p,find(p,'project-copied-from'));assert.match(t,/A copy of Thesis .* , revision 1\. Changes here do not go back by themselves\./);assert.equal(p.walk(find(p,'project-copied-from')).find(n=>n.tag==='a').href,'#project/'+at.project);
    p.run(`openProject(${J(at.project)})`);await tick();assert.equal(find(p,'project-copied-from').hidden,true);find(p,'project-copy').onclick({});await tick();find(p,'project-copy-name').value='Gone copy';send(p);await tick();assert.equal(made(),2);
    await p.run('said[said.length-1]').action.run();await tick();assert.match(p.run('toasts').join(),/Gone copy is gone again\./);assert.equal(p.run('opened[opened.length-1]'),at.project,'back to the first project');
  }
  { // answers held back
    const p=make();p.run(`current={id:'p1',revision:3,selected_revision:3}`);const go=async(op,v)=>{p.run(`held.${op}`).shift().y(v);await settle()};
    p.run('renderProjectCopy()');await settle();p.run(`current={id:'p2',revision:1,selected_revision:1};renderProjectCopy()`);await settle();const [one,two]=p.run('held.project_copy_of').splice(0);two.y({copy:false});await settle();one.y({copy:true,source:'x',source_name:'X',source_revision:1});await settle();assert(!find(p,'project-copied-from')||find(p,'project-copied-from').hidden,'late, for the project just left');
    p.run(`current={id:'p1',revision:3,selected_revision:3};renderProjectCopy()`);await settle();await go('project_copy_of',{copy:true,source:'',source_name:'',source_revision:7});assert.match(flat(p,find(p,'project-copied-from')),/A copy of a project that was deleted since , revision 7\./);
    find(p,'project-copy').onclick({});await settle();await go('project_copy_plan',plan());const rev=find(p,'project-copy-revision');rev.value='2';rev.onchange();rev.value='3';rev.onchange();await settle();const [a,b]=p.run('held.project_copy_plan').splice(0);b.y(plan());await settle();a.y(plan({along:['1 file of revision 2']}));await settle();assert.match(flat(p,box(p)),/2 files of revision 3/);assert(p.walk(box(p)).find(n=>n.className==='project-copy-tick').hidden,'no memories, no tick');
    send(p);await settle();let h=p.run('held.project_copy').shift();const first=h.a.request_id;assert.equal(h.a.memories,false);h.n(Object.assign(Error('x'),{unreachable:true}));await settle();assert.match(flat(p,box(p)),/did not answer\. Press Copy again: it makes one copy/);assert(box(p).open);
    send(p);await settle();h=p.run('held.project_copy').shift();assert.equal(h.a.request_id,first,'the same request again');h.n(Error('This team\'s plan allows 3 projects'));await settle();assert.match(flat(p,box(p)),/Not copied\. This team's plan allows 3 projects/);
    find(p,'project-copy-name').value='Other';find(p,'project-copy-name').oninput();send(p);await settle();assert.notEqual(p.run('held.project_copy').shift().a.request_id,first,'another copy, another request');
  }
  { // Cancel while the copy is on its way: nobody is moved, and nothing is said into a closed box
    const p=make();p.run(`current={id:'p1',revision:3,selected_revision:3};renderProjectCopy()`);await settle();p.run('held.project_copy_of').shift().y({copy:false});await settle();const cancel=()=>p.button(box(p),'Cancel').onclick({}),open=async()=>{find(p,'project-copy').onclick({});await settle();p.run('held.project_copy_plan').shift().y(plan());await settle()},on=()=>p.run('opened').length;
    await open();send(p);await settle();cancel();p.run(`current={id:'p9',revision:1,selected_revision:1}`);p.run('held.project_copy').shift().y({id:'new',name:'Thesis (copy)',source_revision:3,undo:'u1'});await settle();
    assert.equal(on(),0,'the page stays where the person is');assert.match(p.run('toasts').at(-1),/Thesis \(copy\) was made before you cancelled\. It is under Projects\./);assert.equal(p.run('said').at(-1).action.label,'Undo');
    p.run(`current={id:'p1',revision:3,selected_revision:3}`);await open();send(p);await settle();cancel();p.run('held.project_copy').shift().n(Error('No room'));await settle();assert.match(p.run('toasts').at(-1),/was not made\. No room/);
    await open();assert.equal(p.button(box(p),'Copy').disabled,false);send(p);await settle();cancel();await open();const [old]=p.run('held.project_copy').splice(0);old.n(Error('Late'));await settle();assert(!/Late/.test(flat(p,box(p))),'an answer to the box before this one');
    send(p);await settle();const rev=find(p,'project-copy-revision');rev.value='2';rev.onchange();await settle();p.run('held.project_copy').shift().y({id:'new2',name:'N',source_revision:3,undo:'u2'});await settle();assert.equal(on(),1,'another revision looked at meanwhile is no Cancel');
  }
  { // somebody who may only read, and an older hub
    const h=make(`var portalMay=op=>op==='project_copy_of';`);h.run(`current={id:'p1',revision:3,selected_revision:3};renderProjectCopy()`);await settle();h.run('held.project_copy_of').shift().y({copy:true,hidden:true,source:'',source_name:'',source_revision:2});await settle();assert.match(flat(h,find(h,'project-copied-from')),/A copy of a project you are not a member of , revision 2\./);
    const p=make(`var portalMay=op=>op==='project_copy_of';`);p.run(`current={id:'p1',revision:3,selected_revision:3};renderProjectCopy()`);await settle();p.run('held.project_copy_of').shift().y({copy:true,source:'s',source_name:'<i>S</i>',source_revision:2});await settle();assert.equal(find(p,'project-copy').hidden,true);assert.match(flat(p,find(p,'project-copied-from')),/<i>S<\/i>/);
    const q=make();q.run(`current={id:'p1',revision:3,selected_revision:3};renderProjectCopy()`);await settle();q.run('held.project_copy_of').shift().n(Error('Unknown operation'));await settle();assert.equal(find(q,'project-copy').hidden,true);
  }
  console.log('Copy this project: the box, another revision, one copy for two presses, Undo, the line under the title, late and lost answers, no rights');
})().catch(e=>{console.error(e);process.exit(1)});
