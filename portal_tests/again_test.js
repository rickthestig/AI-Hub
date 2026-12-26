// node portal_tests/again_test.js <hub address> <json> (hub_tests/again_cases.py runs it, against its own local hub with two failures that keep coming
// back). Hub 1.249.0: Keeps coming back on Status (static/js/again.js) asking that hub over /api/rpc as the page does, with the board's own Add box:
// opening the box and leaving it makes nothing, Add makes one linked task; then with answers held back: a late list never closes an open line.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,json]=process.argv,at=JSON.parse(json||'{}'),J=JSON.stringify;
const make=(pre='',files=['js/again.js'],ids={})=>{
  const p=env([],{pre:`currentView='status';function timeEl(t){return el('time','a time')}function fmtDateTime(){return 'a date'}var undone=[];function undoOffer(t,g,f){undone.push([t,g.undo,f]);toasts.push(t)}async function askChoice(o){asked.push(o);return 7}window=globalThis;${pre}`,ids:{again:'section',...ids}});
  p.nodes.again.hidden=true;for(const box of p.walk(p.html))box.querySelectorAll=s=>p.walk(box).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));
  p.document.createTextNode=t=>{const n=p.document.createElement('#text');n.textContent=t;return n};
  const mk=p.document.createElement;p.document.createElement=t=>{const n=mk(t);if(t==='select'){Object.defineProperty(n,'options',{configurable:true,get(){return n.children}}),Object.defineProperty(n,'selectedOptions',{get(){return n.children.filter(o=>o.selected)}});Object.defineProperty(n,'value',{get(){const o=n.children.find(o=>o===n._pick&&n.children.includes(o))||n.children.find(o=>o.selected)||n.children[0];return o?o.value:''},set(v){for(const o of n.children)o.selected=false;n._pick=n.children.find(o=>o.value===String(v))||null}})}return n};
  for(const f of files)p.load(f);return p;
};
const flat=(p,n)=>p.walk(n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' ').replace(/\s+/g,' ');
const line=(p,id)=>p.walk(p.nodes.again).find(n=>n.dataset&&n.dataset.againLine===id),by=(p,key)=>p.walk(p.nodes.again).find(n=>n.dataset&&n.dataset.again===key),more=(p,id)=>p.walk(line(p,id)).find(n=>n.tag==='details');
const open=(p,id)=>{const d=more(p,id);d.open=true;d.dispatchEvent({type:'toggle'});return d};
const label=(p,root,t)=>{const l=p.walk(root).find(n=>n.tag==='label'&&flat(p,n).startsWith(t));return p.walk(l).find(n=>['input','textarea','select'].includes(n.tag))};
const problem=(id,o={})=>({id,project:'p1',project_name:'Jobsite',title:'uv: command not found',cause:'environment',kind:'board',kind_name:'Board task',state:'open',total:9,runs:9,spots:6,work:true,since:5,first:5,last:9,bars:[0,0,0,0,0,0,0,0,0,0,1,2,0,6],returned:0,fixed_at:null,until:null,task:null,before:null,also:0,...o});
const view=(problems,o={})=>({problems,more:0,days:14,least:3,advice:{},...o});
const whole=(p,o={})=>({...p,sample:'the message',runs_list:[{at:5,kind:'board',kind_name:'Board task',what:'Task A',open:'#board/task/a',place:'laptop',agent:'Claude Code',revision:4}],past:[],joined:[],helps:'Install it.',draft:{title:'Keeps failing: x',detail:'d',project:'p1'},...o});
(async()=>{
  { // against the hub, with the board's own Add box
    const p=make('',['js/send-later.js','js/board.js','js/again.js'],{'board-view':'section','board-tab':'button'});let busy=0;
    const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Authorization:'Bearer web-secret',Origin:'https://hub.test'},body:J({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d};
    p.run('globalThis').hubAsk=async(op,a)=>{busy++;try{return await ask(op,a)}finally{busy--}};p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');p.run(`projects=[{id:${J(at.project)},name:'It'}]`);
    const tick=async()=>{for(let still=0;still<3;){await settle();await new Promise(r=>setTimeout(r,5));still=busy?0:still+1}},box=p.nodes.again,made=()=>[...p.run('calls')].filter(c=>/task_add|again_task/.test(c[0])).length;
    p.run('againRefresh()');await tick();let t=flat(p,box);assert.equal(box.hidden,false);assert.match(t,/Keeps coming back 2 failures keep coming back: three times or more in 14 days/);t=flat(p,line(p,at.id));assert.match(t,/uv: command not found 3 times in 3 tasks, .* · Board task in Again/);assert.match(t,/Make a task/);
    assert.equal(p.walk(line(p,at.id)).filter(n=>/^again-b\d/.test(n.className)).length,14);
    open(p,at.id);await tick();t=flat(p,more(p,at.id));assert.match(t,/The message, as it came last uv: command not found All 3 runs/);assert.match(t,/What usually helps The computer or container lacks/);const link=p.walk(more(p,at.id)).find(n=>n.tag==='a');assert.match(link.href,/^#board\/task\/bt_/);
    p.run(`boardAddDraft={title:'Mine',detail:'typed before'}`);by(p,'task:'+at.id).onclick({});await tick();const add=()=>p.nodes['board-add-dialog'];assert(add().open,J([p.run('toasts'),[...p.run('calls')].map(c=>c[0]),flat(p,add())]));assert.equal(label(p,add(),'Title').value,'Keeps failing: uv: command not found');
    const detail=label(p,add(),'Detail').value;assert.match(detail,/fix the cause, not one case/);assert.match(detail,/\n> uv: command not found\n/);assert.equal(label(p,add(),'Project').value,at.project);assert.match(flat(p,add()),/nothing is made until you press Add/);
    p.button(add(),'Cancel').onclick({});await tick();assert.equal(made(),0,'leaving makes nothing');assert.equal((await ask('again_list')).problems.find(x=>x.id===at.id).state,'open');assert.equal(p.run('boardAddDraft.title'),'Mine','and what was typed before is still there');
    by(p,'task:'+at.id).onclick({});await tick();label(p,add(),'Title').value='Keeps failing: uv, in the image';await p.walk(add()).find(n=>n.tag==='form').onsubmit({preventDefault(){}});await tick();
    const sent=[...p.run('calls')].find(c=>c[0]==='again_task');assert.equal(sent[1].title,'Keeps failing: uv, in the image');assert(!('kind' in sent[1].add));assert.equal(made(),1);assert.match(p.run('toasts').join(),/Added: the leader breaks it into tasks/);
    t=flat(p,line(p,at.id));assert.match(t,/Task: Keeps failing: uv, in the image \. To do\./);assert(!by(p,'task:'+at.id));assert(more(p,at.id).open,'the open line stays open');assert.equal(p.run('boardAddDraft.title'),'Mine');
    const other=(await ask('again_list')).problems.find(x=>x.id!==at.id&&x.state==='open').id;by(p,'leave:'+other).onclick({});await tick();assert.match(flat(p,box),/Left for now \(1\)/);assert(by(p,'open:'+other));assert.equal(p.run('undone.length'),1);by(p,'open:'+other).onclick({});await tick();
    open(p,other);await tick();label(p,line(p,other),'The same problem as');assert.equal((await ask('again_list')).problems.length,2);by(p,'join:'+other).onclick({});await tick();assert.equal((await ask('again_list')).problems.length,1);assert.equal((await ask('again_list')).problems[0].total,6);
  }
  { // answers held back
    const p=make(),box=p.nodes.again;p.run('againRefresh()');p.run('held.again_list').shift().y(view([problem('a',{title:'<b>x</b>',returned:1,before:{id:'t0',title:'Old fix',status:'done',how:'came back',revision:3}}),problem('b',{kind:'test',kind_name:'Scheduled test',work:false,runs:3})]));await settle();
    let t=flat(p,line(p,'a'));assert.match(t,/Came back <b>x<\/b> 9 times in 6 tasks, first 3 days ago, last today · Board task in Jobsite .*It is back after Old fix/);assert.match(flat(p,line(p,'b')),/3 times, first 3 days ago, last today · Scheduled test in Jobsite 14 days ago today/);
    assert.equal(p.walk(line(p,'a')).find(n=>n.attrs&&n.attrs.role==='img').attrs['aria-label'],'Runs in the last 14 days: 6 today, 2 from 2 days ago, 1 from 3 days ago');
    const d=open(p,'a');p.run('againRefresh()');const late=p.run('held.again_list').shift();p.run('held.again_get').shift().y(whole(problem('a'),{also:2,past:[{id:'t0',title:'Old fix',status:'done',how:'came back',revision:3}]}));await settle();
    t=flat(p,d);assert.match(t,/the message Also in 2 other projects\. The latest 1 of 9 runs a time · Board task · Task A · revision 4 · laptop · Claude Code What usually helps Install it\. What was done about it Old fix · done, and it came back · revision 3/);
    by(p,'task:b').focus();p.run('againRefresh()');p.run('held.again_list').shift().y(view([problem('b'),problem('a')]));await settle();assert.equal(more(p,'a'),d);assert(d.open);assert.match(flat(p,d),/the message/,'a new list does not close the open line');assert.equal(p.document.activeElement.dataset.again,'task:b');
    late.y(view([]));await settle();assert(line(p,'a'),'the older list changes nothing');p.run('againRefresh()');p.run('held.again_list').shift().n(Error('The hub is away'));await settle();assert.match(flat(p,box),/said earlier.*The hub is away/);assert(line(p,'a'));
    p.run('againRefresh()');p.run('held.again_list').shift().y(view([problem('b',{state:'watching',task:{id:'t1',title:'Fix it',status:'done'}}),problem('c',{state:'fixed',task:{id:'t2',title:'Other',status:'gone'}})]));await settle();
    assert.match(flat(p,line(p,'b')),/Fixed\? Watching: 14 days without it and it counts as fixed\. Task: Fix it/);assert(!by(p,'task:b'));assert.match(flat(p,box),/Fixed lately \(1\).*Fixed by a board task that was deleted/);
    p.run('againRefresh()');p.run('held.again_list').shift().y(view([]));await settle();assert.match(flat(p,box),/Nothing keeps failing\. When the same failure shows up in three runs, it is listed here\./);p.run('againShow()');assert.equal(p.document.activeElement.id,'again-h');
  }
  { // in plain words, and what went quiet set apart (hub 1.287.0)
    const p=make(),box=p.nodes.again,say=(title,o={})=>p.run(`againPlain(${J(problem('q',{title,...o}))})`),D={kind:'deploy'},old={bars:[0,0,3,2,0,0,0,0,0,0,0,0,0,0]};
    assert.equal(say('RuntimeError: Tests failed (exit 1) after 287 s',D),'The tests failed, so the update did not go live');
    assert.equal(say('test_a_slow_save_stays_put (hub_tests.portal_nav_cases.NavTests) fails',D),'A test failed, so the update did not go live: a slow save stays put');
    assert.equal(say("subprocess.CalledProcessError: Command '('docker', 'run', '--rm', '-v', '/srv/x/snapshot:/app:ro'",D),'The command docker run failed');
    assert.equal(say("subprocess.TimeoutExpired: Command '('docker', 'run', '--rm'",D),'The command docker run took too long and was stopped');
    assert.equal(say('Error: Provider request failed with HTTP 402'),'The AI provider wants to be paid first (HTTP 402)');
    assert.equal(say('Error: Request failed with HTTP 500'),'Request failed with HTTP 500');
    assert.equal(say('Could not do it on box: OpenCode stack failed to start.'),'OpenCode stack failed to start (on box)');
    assert.equal(say('Read the file and make the diff again. (now cf6dff76296a540282f5c9c1ba130817); docs/A.md (edit 10)'),'A file had changed before an agent could save its edit');
    assert.equal(say('ModuleNotFoundError: No module named x in /home/me/work/app.py'),'No module named x in app.py');assert.equal(say('uv: command not found'),'uv: command not found');
    p.run('againRefresh()');p.run('held.again_list').shift().y(view([problem('a'),problem('b',old),problem('c',{...old,state:'task',task:{id:'t',title:'T',status:'todo'}})]));await settle();
    const fold=p.walk(box).find(n=>n.dataset&&n.dataset.againFold==='quiet');assert(!fold.open);assert.match(flat(p,box),/2 failures keep coming back/);assert.match(flat(p,fold),/Quiet for three days or more \(1\) These may be over\. One that stays away for 14 days counts as fixed\./);
    assert(p.walk(fold).includes(line(p,'b'))&&!p.walk(fold).includes(line(p,'a'))&&!p.walk(fold).includes(line(p,'c')),'one with a task stays in sight');assert.match(flat(p,line(p,'b')),/first 11 days ago, last 10 days ago/);assert(by(p,'task:b'));
    fold.open=true;p.run('againRefresh()');p.run('held.again_list').shift().y(view([problem('b',old)]));await settle();assert.match(flat(p,box),/Nothing failed again in the last three days\./);assert(p.walk(box).find(n=>n.dataset&&n.dataset.againFold==='quiet').open,'an open fold stays open');
  }
  { // who only reads; and a project's Overview
    const p=make(`var portalMay=op=>/list|get/.test(op);`,['js/again.js'],{'pane-overview':'div'});p.run('againRefresh()');p.run('held.again_list').shift().y(view([problem('a')]));await settle();assert(!by(p,'task:a')&&!by(p,'leave:a'));
    p.run(`current={id:'p1'};renderAgain()`);await settle();assert.equal(p.run('calls[calls.length-1][1].project_id'),'p1');p.run('held.again_list').shift().y(view([problem('a'),problem('z',{state:'fixed'})]));await settle();assert.match(flat(p,p.nodes['pane-overview']),/1 failure keeps coming back in this project\. See them on Status/);
    p.run('renderAgain()');await settle();p.run('held.again_list').shift().y(view([]));await settle();assert.equal(p.nodes['again-overview'].hidden,true);
  }
  { // a person's own page
    const p=make(`function when(){return 'then'}function act(b,f){return async e=>{if(e&&e.preventDefault)e.preventDefault();await f()}}busyHandler=undefined;`,[],{'me-again':'section'});p.nodes.again.remove();delete p.nodes.again;p.nodes['me-again'].querySelectorAll=s=>p.walk(p.nodes['me-again']).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));
    p.load('js/again.js');const box=p.nodes['me-again'];p.run('held.me_again_list').shift().y(view([]));await settle();assert.equal(box.hidden,true);p.run('againRefresh()');p.run('held.me_again_list').shift().y(view([problem('a')]));await settle();assert.equal(box.hidden,false);
    const f=k=>p.walk(box).find(n=>n.dataset&&n.dataset.again===k);assert(!f('leave:a'));p.walk(box).filter(n=>n.dataset&&n.dataset.againLine).forEach(n=>n.querySelector=()=>null);f('task:a').onclick({});await settle();p.run('held.me_again_get').shift().y(whole(problem('a')));await settle();
    const form=p.walk(box).find(n=>n.tag==='form');assert(form);assert.equal(p.run('calls').filter(c=>c[0]==='me_again_task').length,0);form.onsubmit({preventDefault(){}});await settle();assert.equal(J(p.run('held.me_again_task')[0].a),J({id:'a',title:'Keeps failing: x',detail:'d'}));
    p.run('held.me_again_task').shift().y({id:'t',already:false});await settle();assert.match(p.run('toasts').join(),/Added to the board of Jobsite/);
  }
  console.log('again: ok');
  process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
