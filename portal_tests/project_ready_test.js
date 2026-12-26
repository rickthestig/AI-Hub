// node portal_tests/project_ready_test.js <hub address> <json> (hub_tests/project_ready_cases.py runs it, against its own local hub with one project that
// lacks tests). Hub 1.254.0: Ready for agents? on a project's Overview (static/js/project-ready.js) asking that hub over /api/rpc as the page does, with
// the board's own Add box: opening the box and leaving it makes nothing, Add makes one linked task; then with answers held back: a late one for the project
// just left is thrown away, and the keyboard stays where it was.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,json]=process.argv,at=JSON.parse(json||'{}'),J=JSON.stringify;
const make=(pre='',files=['js/project-ready.js'],ids={})=>{
  const p=env([],{pre:`function fmtDateTime(){return 'a date'}var undone=[];function undoOffer(t,g,f){undone.push([t,g.undo,f]);toasts.push(t)}var shown=[];function showPane(n){shown.push(n)}window=globalThis;${pre}`,ids:{'pane-overview':'div',...ids}});
  p.document.createTextNode=t=>{const n=p.document.createElement('#text');n.textContent=t;return n};
  const mk=p.document.createElement;p.document.createElement=t=>{const n=mk(t);n.querySelectorAll=s=>p.walk(n).slice(1).filter(x=>x.tag!=='#text'&&x.matches(s));n.querySelector=s=>n.querySelectorAll(s)[0]||null;
    if(t==='select'){Object.defineProperty(n,'options',{configurable:true,get(){return n.children}}),Object.defineProperty(n,'selectedOptions',{get(){return n.children.filter(o=>o.selected)}});Object.defineProperty(n,'value',{get(){const o=n.children.find(o=>o===n._pick)||n.children[0];return o?o.value:''},set(v){n._pick=n.children.find(o=>o.value===String(v))||null}})}return n};
  for(const f of files)p.load(f);return p;
};
const flat=(p,n)=>p.walk(n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' ').replace(/\s+/g,' ');
const box=p=>p.walk(p.nodes['pane-overview']).find(n=>n.id==='project-ready'),by=(p,key)=>p.walk(box(p)).find(n=>n.dataset&&n.dataset.ready===key),line=(p,id)=>p.walk(box(p)).find(n=>n.dataset&&n.dataset.readyLine===id);
const open=p=>{box(p).open=true;box(p).dispatchEvent({type:'toggle'})};
const miss=(id,o={})=>({id,title:'Title '+id,why:'Why.',looked:'No '+id,files:[],fix:'task',open:'',nice:false,task:null,draft:{title:'T',detail:'D',project:'p1'},...o});
const view=(missing,o={})=>({project:'p1',revision:3,kind:'code',files:3,missing,fine:[],left:[],last:null,archived:false,empty:false,...o});
(async()=>{
  { // against the hub, with the board's own Add box
    const p=make('',['js/send-later.js','js/board.js','js/project-ready.js'],{'board-view':'section','board-tab':'button'});let busy=0;
    const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Authorization:'Bearer web-secret',Origin:'https://hub.test'},body:J({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d};
    p.run('globalThis').hubAsk=async(op,a)=>{busy++;try{return await ask(op,a)}finally{busy--}};p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');p.run(`projects=[{id:${J(at.project)},name:'It'}];current={id:${J(at.project)},revision:1,selected_revision:1}`);
    const tick=async()=>{for(let still=0;still<3;){await settle();await new Promise(r=>setTimeout(r,5));still=busy?0:still+1}},made=()=>[...p.run('calls')].filter(c=>/task_add|ready_task/.test(c[0])).length;
    p.run('renderProjectReady()');await tick();let t=flat(p,box(p));assert.equal(box(p).hidden,false);assert(!box(p).open,'folded');assert.match(t,/Ready for agents\? 5 things would help\./);assert(!line(p,'who'));
    open(p);await tick();t=flat(p,box(p));assert(line(p,'who'),'who could take work is asked for now');assert.match(t,/5 things would help\./,'and not counted');assert.match(t,/No file named like a test in 2 files\./);assert.match(t,/1 folder made by tools: web\/bower_components \(1 file\)\./);assert.match(t,/In place \(3\)/);assert.match(t,/README\.md names "pytest"/);assert.match(t,/Nice to have/);
    by(p,'task:tests').onclick({});await tick();const add=()=>p.nodes['board-add-dialog']||p.walk(p.html).find(n=>n.id==='board-add-dialog');assert(add()&&add().open);const field=l=>{const x=p.walk(add()).find(n=>n.tag==='label'&&flat(p,n).startsWith(l));return p.walk(x).find(n=>['input','textarea','select'].includes(n.tag))};
    assert.equal(field('Title').value,'Write first tests');assert.match(field('Detail').value,/Don't aim for a percentage/);assert.equal(field('Project').value,at.project);p.button(add(),'Cancel').onclick({});await tick();assert.equal(made(),0,'leaving makes nothing');
    by(p,'task:tests').onclick({});await tick();field('Title').value='Write first tests, by hand';p.walk(add()).find(n=>n.tag==='form').onsubmit({preventDefault(){}});await tick();assert.equal(made(),1);
    const sent=[...p.run('calls')].find(c=>c[0]==='project_ready_task')[1];assert(!('kind' in sent.add));assert.equal(sent.item,'tests');t=flat(p,box(p));assert.match(t,/5 things would help, 1 underway\./);assert.match(flat(p,line(p,'tests')),/Task: Write first tests, by hand \. To do\./);assert(!by(p,'task:tests'));assert(!by(p,'leave:tests'));
    by(p,'leave:rules').focus();by(p,'leave:rules').onclick({});await tick();assert(!line(p,'rules'));t=flat(p,box(p));assert.match(t,/4 things would help/);assert.match(t,/Left out by you \(1\)/);assert.equal(p.run('undone.length'),1);assert(box(p).contains(p.document.activeElement),'the keyboard goes to the next line');
    by(p,'back:rules').onclick({});await tick();assert(line(p,'rules'));
    by(p,'add:start').onclick({});await tick();assert.match(p.run('toasts').join(),/Made AI_CONTEXT\.md as revision 2\./);
  }
  { // answers held back
    const p=make();p.run(`current={id:'p1',revision:3,selected_revision:3}`);const go=async r=>{const h=p.run('held.project_ready');h.shift().y(r);await settle()};
    p.run('renderProjectReady()');await settle();p.run(`current={id:'p2',revision:1,selected_revision:1};renderProjectReady()`);await settle();const [one,two]=p.run('held.project_ready').splice(0);two.y(view([],{project:'p2'}));await settle();one.y(view([miss('tests')]));await settle();
    assert.match(flat(p,box(p)),/Ready: an agent can find its way, run the tests and see what to do next\./,'the late answer for the project just left changes nothing');open(p);await settle();await go(view([],{project:'p2',kind:'other',last:{name:'Nightly',state:'failed',at:5}}));assert.match(flat(p,box(p)),/Ready: an agent can find its way and see what to do next\..*Last scheduled test, Nightly: failed,/);
    p.run('projectReadyRefresh()');await settle();await go(view([miss('how',{title:'<b>x</b>'}),miss('tests',{task:{id:'t1',title:'Old',status:'done'}}),miss('size',{task:{id:'t2',title:'New',status:'review'}})]));
    assert.match(flat(p,line(p,'how')),/<b>x<\/b>/);assert.match(flat(p,line(p,'tests')),/Done, but it is still not there: Old \./);assert(by(p,'task:tests'));assert.match(flat(p,line(p,'size')),/Task: New \. In review\./);assert(!by(p,'task:size'));
    by(p,'leave:tests').focus();p.run('projectReadyRefresh()');await settle();await go(view([miss('tests'),miss('how')]));assert.equal(p.document.activeElement.dataset.ready,'leave:tests');
    p.run('projectReadyRefresh()');await settle();p.run('held.project_ready').shift().n(Error('away'));await settle();assert.match(flat(p,box(p)),/said earlier.*away/);assert(line(p,'how'));
    p.run('projectReadyRefresh()');await settle();await go(view([],{empty:true}));assert.match(flat(p,box(p)),/Save some files first\./);assert(!/In place/.test(flat(p,box(p))));
    p.run('current.selected_revision=0;renderProjectReady()');await settle();assert.equal(box(p).hidden,true,'an older revision has no line');
    p.run(`current={id:'p3',revision:1,selected_revision:1};renderProjectReady()`);await settle();p.run('held.project_ready').shift().n(Error('Unknown operation'));await settle();assert.equal(box(p).hidden,true,'an older hub shows nothing');assert(!box(p).open);
  }
  { // what was left out is still not there; where each button goes
    const p=make(`var gone=[];function openHubSettings(...a){gone.push(a.join())}async function ptOpen(k){gone.push('tool:'+k)}var location={hash:''};`,['js/project-ready.js'],{'project-state-settings':'article','start-page-box':'details'});p.run(`current={id:'p1',revision:3,selected_revision:3}`);const go=async r=>{p.run('held.project_ready').shift().y(r);await settle()};
    const left=['start','how','tests'].map(id=>({id,title:id,by:'',at:1})),words=async v=>{p.run('projectReadyRefresh()');await settle();await go(v);return flat(p,p.walk(box(p)).find(n=>n.tag==='summary'))};
    assert.match(await words(view([],{left})),/Nothing else would help\. 3 left out by you\.$/);assert.match(await words(view([],{left:[...left.slice(0,1),{id:'who',title:'w',by:'',at:1}]})),/ 1 left out by you\./,'who can take work is never counted');assert.match(await words(view([miss('tests')],{left})),/1 thing would help\./);assert.match(await words(view([],{left:[{id:'who',title:'w',by:'',at:1}]})),/Ready: an agent/);
    const form=p.nodes['project-state-settings'],pick=p.document.createElement('select');pick.id='state-start-page';form.append(pick);p.nodes['start-page-box'].hidden=true;const press=async o=>{await words(view([miss('start',{fix:'setting',open:o})]));const b=by(p,'open:start');b.onclick({});await settle();return b.textContent};
    assert.equal(await press('state'),'Open the setting');assert.equal(p.run('shown').at(-1),'settings');assert.equal(p.document.activeElement,pick,'the choice itself');assert(!/not on this page/.test(p.run('toasts').join()));
    form.hidden=true;await press('state');assert.match(p.run('toasts').join(),/not on this page now/);
    for(const [o,label,check] of [['agents','Open Sub agents',()=>p.run('location.hash')==='#board/agents'],['stop','Open the stop switch',()=>p.run('location.hash')==='#settings/security'],['board','Open the board settings',()=>p.run('gone').at(-1)==='tasks,board-settings'],['project','Open Runs by itself',()=>p.run('gone').at(-1)==='tool:automation']]){assert.equal(await press(o),label);assert(check(),o)}
  }
  { // an auditor reads, and is offered nothing they may not do
    const p=make(`var portalMay=op=>op==='project_ready';`);p.run(`current={id:'p1',revision:3,selected_revision:3};renderProjectReady()`);await settle();p.run('held.project_ready').shift().y(view([miss('tests'),miss('start',{fix:'add'}),miss('run',{fix:'setting',open:'checks'})],{left:[{id:'how',title:'How',by:'Ann (co-owner)',at:1}]}));await settle();
    assert(!by(p,'task:tests')&&!by(p,'leave:tests')&&!by(p,'add:start')&&!by(p,'back:how'));assert.match(flat(p,box(p)),/How by Ann \(co-owner\)/);by(p,'open:run').onclick({});await settle();assert.match(p.run('toasts').join(),/not on this page now/);
  }
  console.log('Ready for agents?: folded, listed, a task from the board\'s own box, left out and back, late answers, no rights');
})().catch(e=>{console.error(e);process.exit(1)});
