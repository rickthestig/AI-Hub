// node portal_tests/project_bin_test.js <hub address> <json> (hub_tests/project_bin_cases.py runs it, against its own local hub with two projects).
// Hub 1.328.0: the bin for deleted projects (static/js/project-bin.js) asking that hub over /api/rpc as the page does: Delete with its question, Undo, the
// list, Bring back, Remove for good and Empty; then with answers held back: a list that cannot be read, a late one, a legal hold, what the message says of a
// project that is back, and somebody who may not remove.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,json]=process.argv,at=JSON.parse(json||'{}'),J=JSON.stringify;
const make=(pre='')=>{
  const p=env([],{now:Date.now(),pre:`var said=[];notice=(t,e,o)=>{toasts.push(t);said.push(o||{})};var opened=[];async function openProject(id){opened.push(id)}async function refresh(){}currentView='projects';
    function busyHandler(b,f){return async()=>{if(b.disabled)return;b.disabled=true;try{return await f()}catch(e){notice(e.message,true)}finally{b.disabled=false}}}window=globalThis;${pre}`});
  p.load('js/project-bin.js');return p;
};
const box=p=>p.walk(p.html).find(n=>n.tag==='dialog'),flat=(p,n)=>p.walk(n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' ').replace(/\s+/g,' ');
const rows=p=>p.walk(box(p)).filter(n=>n.classList.contains('project-bin-row')),press=(p,root,label)=>{const b=p.button(root,label);assert(b,'no button '+label);return b.onclick({})};
const row=(o={})=>({id:'p1',name:'Thesis',description:'',deleted:1,until:Date.now()/1000+86400*29.5,by:'Ana',bytes:2048,revision:3,revisions:3,memories:1,tasks:2,held:'',...o});
(async()=>{
  { // against the hub
    const p=make(),ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Authorization:'Bearer web-secret',Origin:'https://hub.test'},body:J({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d};
    let busy=0;p.run('globalThis').hubAsk=async(op,a)=>{busy++;try{return await ask(op,a)}finally{busy--}};p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');
    const tick=async()=>{for(let still=0;still<3;){await settle();await new Promise(r=>setTimeout(r,5));still=busy?0:still+1}},here=async id=>(await ask('list_projects')).some(x=>x.id===id),mine=()=>rows(p).filter(r=>flat(p,r).includes(at.name)||flat(p,r).includes(at.other_name));
    p.run('answer=async()=>false');assert.equal(await p.run(`projectBinDelete(${J(at.project)},${J(at.name)})`),false);assert(await here(at.project),'Cancel deletes nothing');
    p.run('answer=async()=>true');assert.equal(await p.run(`projectBinDelete(${J(at.project)},${J(at.name)})`),true);const q=p.run('asked').at(-1);assert.equal(q.expect,at.name);assert.match(q.text,/30 days/);assert.doesNotMatch(q.text,/cannot be undone/);assert(!await here(at.project));
    p.run(`projectBinGone(${J(at.project)},${J(at.name)})`);assert.match(p.run('toasts').at(-1),/in the bin for 30 days: Projects, More, Bin\./);await p.run('said').at(-1).action.run();await tick();assert(await here(at.project),'Undo');assert.equal(p.run('opened').at(-1),at.project);assert.match(p.run('toasts').at(-1),/is back\.$/);
    await p.run(`projectBinDelete(${J(at.project)},${J(at.name)})`);await p.run(`projectBinDelete(${J(at.other)},${J(at.other_name)})`);await p.run('projectBinOpen()');await tick();assert(box(p).open);assert.equal(mine().length,2);assert(flat(p,mine()[0]).includes(at.other_name),'newest first');assert.match(flat(p,mine()[0]),/30 days left/);
    press(p,mine()[1],'Bring back');await tick();assert(await here(at.project));assert.equal(mine().length,1);p.run('said').at(-1).action.run();await tick();assert.equal(p.run('opened').at(-1),at.project);
    p.run('answer=async()=>false');press(p,mine()[0],'Remove for good');await tick();assert.equal(mine().length,1,'Cancel');p.run('answer=async()=>true');press(p,mine()[0],'Remove for good');await tick();assert.equal(mine().length,0);assert.match(p.run('toasts').at(-1),/^Removed .* for good\./);
    await assert.rejects(ask('project_bin_back',{project_id:at.other}),/not in the bin/);
  }
  { // answers held back
    const p=make(),go=async(op,v)=>{p.run(`held.${op}`).shift().y(v);await settle()};
    p.run('projectBinOpen()');await settle();p.run('held.project_bin_list').shift().n(Error('No answer'));await settle();assert.match(flat(p,box(p)),/Couldn't load the bin\. No answer/);press(p,box(p),'Retry');await settle();await go('project_bin_list',{projects:[],days:30});assert.match(flat(p,box(p)),/The bin is empty\./);assert(p.button(box(p),'Empty the bin').hidden);
    p.run('projectBinOpen()');p.run('projectBinOpen()');await settle();const [one,two]=p.run('held.project_bin_list').splice(0);two.y({projects:[row({name:'<b>New</b>'})],days:30});await settle();one.y({projects:[],days:30});await settle();assert.match(flat(p,box(p)),/<b>New<\/b> 30 days left/,'the late one changes nothing, and a name is text');assert.match(flat(p,box(p)),/by Ana · 3 revisions · 1 memory · 2 board tasks/);
    p.run('projectBinOpen()');await settle();await go('project_bin_list',{projects:[row({id:'a',name:'A'}),row({id:'b',name:'B',held:'A legal hold covers this project'}),row({id:'c',name:'C',until:Date.now()/1000+3600})],days:30});
    assert(!p.button(rows(p)[1],'Remove for good'),'held');assert.match(flat(p,rows(p)[1]),/Kept by a legal hold/);assert.match(flat(p,rows(p)[2]),/Last day/);press(p,box(p),'Empty the bin');await settle();const q=p.run('asked').at(-1);assert.deepEqual([...q.lines],['A','C']);assert.match(q.text,/One under a legal hold stays/);
    const h=p.run('held.project_bin_remove').shift();assert.deepEqual([...h.a.project_ids],['a','c']);h.y({removed:['A'],left:[{name:'C',why:'A legal hold covers this project'}],bytes:5});await settle();assert.match(p.run('toasts').join(' '),/Removed A for good\. 5 B freed\..*C stays: A legal hold covers this project\./);
    const said=o=>p.run(`projectBinSaid(${J({id:'a',name:'A',renamed:false,paused:[],left_out:0,...o})})`);assert.equal(said({}),'A is back.');assert.equal(said({name:'A (restored)',renamed:true}),'It is back as A (restored), because another project has its name now.');assert.match(said({paused:['x','y','z']}),/Runs by itself: x, y and z\./);assert.match(said({left_out:2}),/stayed out/);
  }
  { // somebody who may bring back but not remove
    const p=make(`var portalMay=op=>op!=='project_bin_remove';`);p.run('projectBinOpen()');await settle();p.run('held.project_bin_list').shift().y({projects:[row(),row({id:'p2'})],days:30});await settle();assert(p.button(rows(p)[0],'Bring back'));assert(!p.button(rows(p)[0],'Remove for good'));assert(p.button(box(p),'Empty the bin').hidden);
  }
  console.log('The bin: delete with its question, Undo, the list, Bring back, Remove for good, Empty, late and failed answers, a legal hold, no rights');
})().catch(e=>{console.error(e);process.exit(1)});
