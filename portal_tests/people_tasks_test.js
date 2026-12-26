// node portal_tests/people_tasks_test.js (hub_tests/people_tasks_cases.py runs it)
// Hub 1.259.0, static/js/people-tasks.js and me-people-tasks.js on a stand-in page: the strip in each state, a tick by the button and by Space, two ticks at once, a slow
// answer, Undo, where focus goes, the filter, giving and changing, an agent task that waits, Home and the tab's count, and a person's own page.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
let n=0;const T=(words,o={})=>({id:'pt_'+(++n),words,more:'',state:'open',who:'',who_name:'',who_label:'You',mine:true,away:false,by_label:'You',by_mine:true,yours:false,outside:false,project:'',project_name:'',day:'',time:'',days:null,late:false,zone:'',remind:true,answer:'',why:'',waits:[],made:1,updated:1.25,finished:null,...o});
const L=(tasks,o={})=>({tasks,cancelled:[],done:[],people:[{id:'u_maya',name:'Maya'}],account:'',me:'',multi:true,...o});
const W=(id,title)=>({id,title,item:false,status:'todo'});
function make(list,{pre='',may='()=>true',files=['js/people-tasks.js']}={}){
  const p=env([],{ids:{'board-panel':'div','board-items':'div'},now:Date.UTC(2027,0,4,12)});
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(x=>x.tag!=='#text'&&x.matches(s));p.document.querySelector=s=>p.document.querySelectorAll(s)[0]||null;
  const mk=p.document.createElement;p.document.createElement=t=>{const x=mk(t);x.isConnected=true;const old=x.remove;x.remove=()=>{x.isConnected=false;old()};
    if(t==='select'){const pickOf=()=>x.children.find(o=>o.value===x._v)||x.children.find(o=>o.selected)||x.children[0];Object.defineProperty(x,'options',{configurable:true,get(){return x.children}});Object.defineProperty(x,'value',{configurable:true,get(){const o=pickOf();return o?o.value:''},set(v){x._v=v}})}return x};
  p.run(`window=globalThis;currentView='board';var said=[],opened=[];portalMay=${may};displayZone=()=>'UTC';displayBrowserZone=()=>'UTC';displayHourCycle=()=>'h23';undoText=n=>'Deleted "'+n+'".';undoOffer=(t,r,after)=>{toasts.push(t);undone=after};
    notice=(t,e,o)=>{toasts.push(t);said.push([t,!!e,o||null])};boardTasks=new Map();boardLast=null;boardDraw=()=>{};boardRefresh=async()=>{calls.push(['refresh'])};boardOpen=async id=>{opened.push(id)};
    askForm=async o=>{asked.push(o);return answer(o)};askChoice=askForm;bfNow={};bProjects=()=>[['p1','Thesis']];list=${JSON.stringify(list)};auto=op=>op==='people_tasks_list'||op==='me_people_tasks'?list:op==='board_list'?{columns:{}}:undefined;
    bField=(l,i)=>{const x=el('label',l);x.append(i);return x};bInput=(v,ph,max,type)=>{const i=el('input');i.type=type||'text';i.value=v||'';return i};bArea=(v)=>{const i=el('textarea');i.value=v||'';return i};
    bSelect=(o,v,m)=>{const s=el('select');s.multiple=!!m;for(const [k,t] of o){const x=new Option(t,k);x.selected=k===v;s.append(x)}if(!m)s.value=v;return s};bCheck=(l,c)=>{const i=el('input');i.type='checkbox';i.checked=!!c;const x=el('label',l);x.append(i);return [x,i]};bButton=(t,c,f)=>{const b=el('button',t,c);b.onclick=busyHandler(b,f);return b};`+pre);
  const be=require('node:fs').readFileSync(require('node:path').join(__dirname,'../static/js/board-edit.js'),'utf8');p.run(be.slice(be.indexOf('function beWaits('),be.indexOf('/* after() draws the task again')));   // the boxes of Add to the board
  for(const f of files)p.load(f);
  const flat=p.flat;p.flat=n=>flat(n).split('|').map(x=>x.trim()).filter(Boolean).join(' | ');
  p.rows=()=>p.walk(p.html).filter(x=>x.classList&&x.classList.contains('ppl-row'));p.words=()=>p.rows().map(r=>p.walk(r).find(x=>x.classList&&x.classList.contains('ppl-words')).textContent);
  p.line=i=>p.walk(p.rows()[i]).find(x=>x.classList&&x.classList.contains('ppl-line'));p.tick=i=>p.walk(p.rows()[i]).find(x=>x.classList&&x.classList.contains('ppl-tick'));
  p.next=l=>p.run(`list=${JSON.stringify(l)}`);p.sent=op=>p.run('calls').filter(c=>c[0]===op).map(c=>c[1]);p.toast=()=>p.run('toasts').at(-1);p.live=async()=>{await p.advance(50);return p.nodes['ppl-live']?.textContent};
  p.board=async()=>{p.run('pplState.at=0;pplBoard()');await settle()};p.on=()=>p.document.activeElement;
  p.let=async(op,v,i=0)=>{const h=p.run('held')[op][i];v instanceof Error?h.n(v):h.y(v);await settle()};
  return p;
}
const waits=(p,root)=>p.walk(p.walk(root).find(x=>x.classList&&x.classList.contains('be-waits'))).filter(x=>x.tag==='input');
const label=(p,root,text)=>{const l=p.walk(root).find(x=>x.tag==='label'&&x.textContent===text);assert(l,text+': '+p.flat(root));return p.walk(l).slice(1).find(x=>['input','select','textarea'].includes(x.tag))};
(async()=>{
  /* ---- 1. nothing: one line that says what to do; no read and no strip for who may not ---- */
  let p=make(L([]));await p.board();let s=p.nodes['ppl-strip'];assert.equal(s.hidden,false);assert.equal(p.nodes['ppl-none'].hidden,false);assert.equal(p.nodes['ppl-fold'].hidden,true);assert.match(p.flat(p.nodes['ppl-none']),/For people \| Nothing waits for a person\./);assert(p.button(s,'Give someone a task'));
  p=make(L([T('secret')]),{may:"op=>op!=='people_tasks_list'"});await p.board();assert.equal(p.sent('people_tasks_list').length,0);assert.equal(p.nodes['ppl-strip'],undefined);
  p=make(L([]));p.run("auto=()=>{throw Error('Unknown operation')}");await p.board();assert.equal(p.nodes['ppl-strip'].hidden,true,'an older hub');await p.board();assert.equal(p.sent('people_tasks_list').length,1);
  /* ---- 2. the lines ---- */
  const late=T('Call the printer',{days:-2,late:true,day:'2027-01-02'}),today=T('Sign it',{days:0,day:'2027-01-04',time:'14:30'}),maya=T('Draw it',{who:'u_maya',who_label:'Maya',mine:false,days:4,day:'2027-01-08',project:'p1',project_name:'Thesis',waits:[W('bt_1','a'),W('bt_2','b')]}),
    sam=T('Bring keys',{who:'name',who_label:'Sam',mine:false}),out=T('Look at it',{outside:true,by_label:'From outside: Report a bug',by_mine:false}),back=T('Measure',{who:'u_maya',who_label:'Maya',mine:false,state:'back',why:'no access to the drawing',yours:true});
  p=make(L([back,late,today,maya,sam,out]));await p.board();const f=i=>p.flat(p.rows()[i]).replace(/ \| /g,' ');
  assert.match(f(0),/Maya can't: no access to the drawing\. Give it to someone else, change it, or do it yourself\./);assert.match(f(1),/You · 2 days late/);assert.match(f(2),/today at 14:30/);assert.match(f(3),/Maya · .*8.* · Thesis · 2 agent tasks wait for this/);assert.match(f(4),/Sam, no account/);assert.match(f(5),/From outside: Report a bug/);
  assert.match(p.nodes['ppl-said'].textContent,/^6 tasks open, 1 late$/);assert.equal(p.walk(p.rows()[1]).filter(x=>x.className==='ppl-late').length,1);assert.equal(p.tick(1).getAttribute('aria-label'),'Done: Call the printer');
  // the filter
  p.run("bfNow={me:'1'};pplDraw()");same(p.words(),['Measure','Call the printer','Sign it','Look at it']);assert.match(p.nodes['ppl-said'].textContent,/4 of 6 open/);p.run("bfNow={project:'p1'};pplDraw()");same(p.words(),['Draw it']);p.run("bfNow={q:'keys sam'};pplDraw()");same(p.words(),['Bring keys']);
  /* ---- 3. ticked at once, with Undo; focus on the next line; spoken ---- */
  let a=T('One'),b=T('Two'),c=T('Three');p=make(L([a,b,c]));await p.board();p.line(1).focus();let e={type:'keydown',key:' ',target:p.line(1)},stopped=false;p.fire(p.line(1),'keydown',{key:' ',preventDefault(){stopped=true}});await settle();
  assert(stopped);same(p.sent('people_task_done'),[{id:b.id,answer:''}]);assert.equal(p.tick(1).disabled,true);p.fire(p.line(1),'keydown',{key:' '});p.tick(1).onclick();await settle();assert.equal(p.sent('people_task_done').length,1,'pressed again while it is on its way');
  p.next(L([a,c],{done:[{...b,state:'done'}]}));await p.let('people_task_done',{...b,state:'done',went_on:0});same(p.words(),['One','Three']);assert.equal(p.on(),p.line(1),'the next line has focus');assert.equal(await p.live(),'Done: Two. 2 open.');
  const undo=p.run('said').at(-1);assert.equal(undo[0],'Done: Two');assert.equal(undo[2].action.label,'Undo');undo[2].action.run();await settle();p.next(L([a,b,c]));await p.let('people_task_back',{...b,held:0,gone_on:0});same(p.words(),['One','Two','Three']);
  p.fire(p.line(2),'keydown',{key:' '});await settle();p.line(2).focus();p.next(L([a,b]));await p.let('people_task_done',{...c,state:'done',went_on:0},1);assert.equal(p.on(),p.line(1),'the last one: the line before');
  // held down, or with Ctrl: nothing
  p.fire(p.line(0),'keydown',{key:' ',repeat:true});p.fire(p.line(0),'keydown',{key:' ',ctrlKey:true});await settle();assert.equal(p.sent('people_task_done').length,2);
  // refused: it stays, and says why
  p.tick(0).onclick();await settle();await p.let('people_task_done',Error('The hub is busy'),2);assert.equal(p.toast(),'The hub is busy');same(p.words(),['One','Two']);assert.equal(p.tick(0).disabled,false);
  /* ---- 4. two ticks at once, and a list from before them that comes late ---- */
  a=T('One');b=T('Two');c=T('Three');p=make(L([a,b,c]));await p.board();p.run("auto=()=>undefined");p.run('pplLoad(true)');await settle();p.tick(0).onclick();p.tick(1).onclick();await settle();
  await p.let('people_task_done',{...b,state:'done',went_on:0},1);same(p.words(),['One','Three']);await p.let('people_tasks_list',L([a,b,c]),0);same(p.words(),['One','Three'],'asked for before the change');
  await p.let('people_task_done',{...a,state:'done',went_on:0},0);same(p.words(),['Three']);const asks=p.run('held').people_tasks_list;await p.let('people_tasks_list',L([a,c]),1);same(p.words(),['Three'],'asked for while the other was on its way');await p.let('people_tasks_list',L([c]),asks.length-1);same(p.words(),['Three']);
  p=make(L([a,b]));await p.board();p.run("auto=()=>undefined");p.run('pplLoad(true)');await settle();p.tick(0).onclick();await settle();await p.let('people_tasks_list',L([c]),0);same(p.words(),['One','Two'],'it came while a tick was on its way');await p.let('people_task_done',{...a,state:'done',went_on:0});await p.let('people_tasks_list',L([b,c]),1);same(p.words(),['Two','Three']);
  /* ---- 5. agent work waits: what came of it is asked, and said who reads it ---- */
  p=make(L([maya]));await p.board();p.run('answer=async()=>null');p.tick(0).onclick();await settle();assert.equal(p.sent('people_task_done').length,0,'Cancel ticks nothing');let q=p.run('asked').at(-1);assert.match(q.text,/2 agent tasks wait for this\. Done lets them go, unless something else still holds them\./);assert.equal(q.fields[0].hint,'The agents that wait read these words.');
  p.run("answer=async()=>({answer:'312 cm'})");p.tick(0).onclick();await settle();same(p.sent('people_task_done').at(-1),{id:maya.id,answer:'312 cm'});p.next(L([]));await p.let('people_task_done',{...maya,state:'done',waits:[],went_on:2});assert.equal(p.toast(),'Done. 2 agent tasks no longer wait for it.');
  { // 1.307.0: it can be taken back from the message, and later from Done lately
    const n=p.run('toasts.length');p.next(L([],{done:[{...maya,state:'done',waits:[],finished:5}]}));await p.run('pplLoad(true)');const box=p.nodes['ppl-done'];assert.equal(box.hidden,false);assert.match(p.flat(box),/Done lately \(1\)/);assert(p.run('toasts.length')===n);
    p.button(box,'Put back').onclick();await settle();same(p.sent('people_task_back').at(-1),{id:maya.id});p.next(L([maya]));await p.let('people_task_back',{...maya,state:'open',held:2,gone_on:0});await settle();assert.equal(box.hidden,true);same(p.words(),[maya.words]);p.next(L([]));await p.run('pplLoad(true)');
  }
  assert.match(p.run('String(pplTick)'),/no longer[\s\S]*action:\{label:'Undo'/);assert(p.run('calls').some(x=>x[0]==='refresh'));assert.equal(p.nodes['ppl-none'].hidden,false);
  /* ---- 6. giving one ---- */
  p=make(L([]));p.run("boardTasks.set('bt_9',{id:'bt_9',kind:'task',title:'Plot it',status:'todo',handoff:''});boardTasks.set('bt_8',{id:'bt_8',kind:'task',title:'Out',status:'underway',handoff:'h'})");await p.board();p.button(p.nodes['ppl-strip'],'Give someone a task').onclick();await settle();
  let d=p.nodes['ppl-give-dialog'];assert(d.open);same(label(p,d,'Who').options.map(o=>o.textContent),['You','Maya','Somebody without an account']);const nm=label(p,d,'Their name');assert.equal(nm.parentNode.hidden,true);same(waits(p,d).map(i=>i.parentNode.textContent),['Plot it']);same(p.walk(d).filter(x=>x.tag==='select'&&x.multiple).length,0,'no list that needs Ctrl');
  label(p,d,'What').value='Bring the keys';const who=label(p,d,'Who');who.value='name';who.onchange();assert.equal(nm.parentNode.hidden,false);assert.match(p.flat(d),/The hub can't write to them\. It reminds you to ask\./);nm.value='Sam';
  const day=p.walk(d).find(x=>x.type==='date'),time=p.walk(d).find(x=>x.type==='time');assert.equal(time.disabled,true);p.button(d,'Friday').onclick();assert.equal(day.value,'2027-01-08');assert.equal(time.disabled,false);p.button(d,'Tomorrow').onclick();assert.equal(day.value,'2027-01-05');p.button(d,'In a week').onclick();assert.equal(day.value,'2027-01-11');time.value='09:30';
  waits(p,d)[0].checked=true;const form=p.walk(d).find(x=>x.tag==='form');form.onsubmit({preventDefault(){}});await settle();
  const sent=p.sent('people_task_add')[0];same([sent.text,sent.who_text,sent.name_text,sent.due_text,sent.tz,sent.waits,sent.remind,sent.project_id],['Bring the keys','name','Sam','2027-01-11T09:30','UTC',['bt_9'],true,'']);
  await p.let('people_task_add',Error('Say who it is for'));assert(d.open,'what was typed stays');assert.equal(p.toast(),'Say who it is for');form.onsubmit({preventDefault(){}});await settle();const made=T('Bring the keys',{who:'name',who_label:'Sam',mine:false});p.next(L([made]));await p.let('people_task_add',made,1);assert(!d.open);assert.match(p.toast(),/Ask Sam/);same(p.words(),['Bring the keys']);
  assert.equal(p.run("pplFriday('2027-01-08')"),'2027-01-15');assert.equal(p.run("pplDays('2026-12-31',1)"),'2027-01-01');
  /* ---- 7. one that came back: given on, with what was seen ---- */
  p=make(L([back]));await p.board();p.button(p.rows()[0],"I'll do it").onclick();await settle();same(p.sent('people_task_set')[0],{id:back.id,who_text:'me',seen:1.25});await p.let('people_task_set',{...back,state:'open',mine:true,who_label:'You',yours:false});
  p=make(L([{...back,why:'Sam, who has the card, left the hub',hub_says:false}]));await p.board();assert.match(p.flat(p.rows()[0]),/Maya can't: Sam, who has the card, left the hub\./);
  p=make(L([{...back,why:'Maya left the hub',away:true,hub_says:true}],{people:[]}));await p.board();assert.doesNotMatch(p.flat(p.rows()[0]),/can't:/);assert.match(p.flat(p.rows()[0]),/Maya left the hub\. Give it/);p.button(p.rows()[0],'Give it to someone else').onclick();await settle();same(label(p,p.nodes['ppl-give-dialog'],'Who').options.map(o=>o.textContent),['You',"Maya (can't sign in now)",'Somebody without an account']);
  /* ---- 8. opened with Enter (the button's own press), and cancelled with work waiting ---- */
  p=make(L([maya]));await p.board();p.line(0).onclick();await settle();await p.let('people_task_get',maya);d=p.nodes['ppl-dialog'];assert(d.open);assert.match(p.flat(d),/For Maya · by .*8.* · Thesis · from you/);p.button(d,'a').onclick();await settle();same(p.run('opened'),['bt_1']);
  p.run("answer=async()=>'go'");p.button(d,'Cancel task').onclick();await settle();q=p.run('asked').at(-1);assert.match(q.text,/2 agent tasks wait for it\. Let them go on without it\?/);same(p.sent('people_task_cancel')[0],{id:maya.id,let_go:true});p.next(L([]));await p.let('people_task_cancel',{...maya,state:'cancelled',waits:[],went_on:2});assert.equal(p.rows().length,0);
  p.next(L([],{cancelled:[{...maya,state:'cancelled'}]}));await p.board();assert.match(p.flat(p.nodes['ppl-more']),/"Draw it" was cancelled, and 2 agent tasks still wait for it\./);p.button(p.nodes['ppl-more'],'Let them go on').onclick();await settle();same(p.sent('people_task_let_go')[0],{id:maya.id});
  // from outside: marked, and as a quote
  p=make(L([out]));p.run(`pplOpen(${JSON.stringify(out.id)})`);await settle();await p.let('people_task_get',{...out,more:'see https://evil.example <b>now</b>'});d=p.nodes['ppl-dialog'];const bq=p.walk(d).find(x=>x.tag==='blockquote');assert.equal(bq.textContent,'see https://evil.example <b>now</b>');assert(!p.walk(d).some(x=>x.tag==='a'));assert.match(p.flat(d),/Somebody outside this hub wrote these words/);
  /* ---- 9. an agent task's pop-up, its card and what bulk Resume leaves ---- */
  p=make(L([maya]));await p.board();let part=p.run("pplTaskPart({id:'bt_1',kind:'task',status:'todo',handoff:'',title:'a',project:'p1',waits_person:true},async()=>{})")[0];await settle();assert.match(p.flat(part),/Waits for a person \| .*Maya: .*Draw it/);assert.match(p.flat(part),/Resume lets it go now, without them/);
  p.button(part,'Let it wait for another person too').onclick();await settle();same(waits(p,p.nodes['ppl-give-dialog']).filter(i=>i.checked).map(i=>i._task),['bt_1'],'once, though this board did not read it');assert.equal(p.run("pplWho('bt_1')"),'Maya');assert.equal(p.run("pplWho('bt_x')"),'a person');
  part=p.run("pplTaskPart({id:'bt_1',kind:'task',status:'todo',handoff:'',title:'a',project:'p1',paused:true,waits_person:true,paused_too:true},async()=>{})")[0];await settle();assert.match(p.flat(part),/You paused it as well\. Resume ends your pause, and it still waits/);
  assert.equal(p.run("pplTaskPart({id:'x',kind:'task',status:'underway',handoff:'h',waits_person:false},0).length"),0);assert.equal(p.run("pplTaskPart({id:'x',kind:'task',status:'done',waits_person:false},0).length"),0);
  p.run("BOARD_PRIORITY=[];boardSettingsState=null");p.load('js/board-views.js');assert.equal(p.run("bvStatus({id:'bt_1',status:'todo',paused:true,waits_person:true}).text"),'Waits for Maya');const plan=p.run("bvBulkPlan('resume',[{id:'bt_1',status:'todo',paused:true,waits_person:true},{id:'z',status:'todo',paused:true}])");same([plan.change.map(t=>t.id),plan.skip.map(x=>x[1].slice(0,18))],[['z'],['waits for a person']]);
  const both={id:'bt_1',status:'todo',paused:true,waits_person:true,paused_too:true},only={...both,id:'bt_2',paused_too:false},ids=(k,ts)=>p.run(`bvBulkPlan('${k}',${JSON.stringify(ts)})`).change.map(t=>t.id);
  assert.equal(p.run(`bvStatus(${JSON.stringify(both)}).text`),'Paused, and waits for Maya');same([ids('resume',[both,only]),ids('pause',[both,only])],[['bt_1'],['bt_2']]);p.load('js/blockers.js');assert.match(p.run(`uxBlocker(${JSON.stringify(both)}).why`),/^It is paused, and it waits for a person/);
  /* ---- 10. what counts as due for you, in the tab's title and on Home ---- */
  same(p.run(`pplDue(${JSON.stringify([back,late,today,maya,sam,out])})`).map(t=>t.words),['Measure','Call the printer','Sign it']);
  p=make(L([late,today]),{pre:'window.waitingNoStart=true;polishTitleCount=n=>{shown=n};var shown=0;'});p.load('js/waiting-count.js');p.run(`waitingHeard('people_tasks_list',{done:0},list)`);assert.equal(p.run('shown'),2);
  // on Home a row that was ticked goes at once, and focus to the next
  p=make(L([late,today]));const home=p.make('section');home.className='home-widget';p.main.append(home);p.run('pplLoad(true)');await settle();for(const t of [late,today])home.append(p.run(`pplRow(${JSON.stringify(t)},'group')`));p.nodes['ppl-strip']?.remove();
  p.line(0).focus();p.tick(0).onclick();await settle();p.next(L([today]));await p.let('people_task_done',{...late,state:'done',went_on:0});same(p.walk(home).filter(x=>x.classList.contains('ppl-words')).map(x=>x.textContent),['Sign it']);assert.equal(p.on(),p.walk(home).find(x=>x.classList.contains('ppl-line')));
  /* ---- 11. a person's own page ---- */
  const mine={id:'pt_m',words:'Draw it',more:'With a pencil',state:'open',day:'2027-01-05',time:'09:00',days:1,late:false,zone:'Asia/Tokyo',answer:'',made:1,updated:1,finished:null,outside:false,from_label:'Erin',project:'p1',project_name:'Thesis',waits:1};
  const ME=`$('board-panel').remove();for(const [i,t] of [['me-people-panel','section'],['me-people-h','h2'],['me-people-tasks','div']]){const x=el(t);x.id=i;(i==='me-people-panel'?document.body:$('me-people-panel')).append(x)}button=(t,c,f)=>{const b=el('button',t,c);b.onclick=busyHandler(b,f);return b};`;
  p=make({tasks:[mine],done:[]},{pre:ME,files:['js/people-tasks.js','js/me-people-tasks.js']});await settle();const box=p.nodes['me-people-tasks'];assert.equal(p.nodes['me-people-panel'].hidden,false);assert.match(p.flat(box).replace(/ \| /g,' '),/Draw it .*By tomorrow at 09:00 · From Erin · Thesis .*\(Asia\/Tokyo\).*With a pencil .*1 agent task waits until you are done\./);
  p.run("answer=async()=>null");p.button(box,'Done').onclick();await settle();assert.equal(p.sent('me_people_done').length,0);assert.match(p.run('asked').at(-1).fields[0].hint,/agents that wait read these words/);
  p.run("answer=async()=>({answer:'Here',why:'No pencil'})");p.button(box,'Done').onclick();await settle();same(p.sent('me_people_done')[0],{id:'pt_m',answer:'Here'});await p.let('me_people_done',Error('That task is not here any more'));assert.match(p.toast(),/not here any more/);
  p.button(box,'Done').onclick();await settle();await p.let('me_people_done',{...mine,state:'done',already:true,added:true},1);assert.equal(p.toast(),'It was marked done already. Your words are added to it.');
  p.button(box,"I can't do this").onclick();await settle();same(p.sent('me_people_cant')[0],{id:'pt_m',why_text:'No pencil'});p.next({tasks:[],done:[]});await p.let('me_people_cant',{id:'pt_m',state:'back'});assert.equal(p.nodes['me-people-panel'].hidden,true);
  p=make({tasks:[],done:[]},{pre:ME+"auto=()=>{throw Error('Unknown operation')};",files:['js/people-tasks.js','js/me-people-tasks.js']});p.run("$('me-people-panel').hidden=true");await settle();assert.equal(p.nodes['me-people-panel'].hidden,true);
  console.log('Tasks for people: the strip, ticks, late answers, Undo, focus, giving, waiting work, Home and the own page');
})().catch(x=>{console.error(x);process.exit(1)});
