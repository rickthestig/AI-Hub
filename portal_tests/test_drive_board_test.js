// node portal_tests/test_drive_board_test.js (hub_tests/test_drive_board_cases.py runs it)
// Hub 1.307.0: what the test drive found on the Board, in reviews and in pop-ups, on a stand-in page: buttons stay clear of a new message, what is said after adding,
// the sign-in before the question, a question for Decline all, the marks on a change, a drill that waits for Run, tick boxes for what a task waits for, and the rest.
const fs=require('node:fs'),assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const read=f=>fs.readFileSync(__dirname+'/../static/'+f,'utf8'),between=(s,a,b)=>{const i=s.indexOf(a);assert(i>=0,a);return s.slice(i,s.indexOf(b,i))};
(async()=>{
  { // a pop-up that scrolls: a new message at its foot pushes the buttons up when they were on show, and moves nothing for who reads further up
    const p=env([]),src=read('js/base.js');p.run(between(src,'function toastClear','function dismissToast'));const clear=p.env.toastClear;
    const d={tagName:'DIALOG',scrollHeight:900,clientHeight:500,scrollTop:340},box={parentNode:d,offsetHeight:60};clear(box);assert.equal(d.scrollTop,900);
    d.scrollTop=100;clear(box);assert.equal(d.scrollTop,100);const still={tagName:'DIALOG',scrollHeight:500,clientHeight:500,scrollTop:0};clear({parentNode:still,offsetHeight:60});assert.equal(still.scrollTop,0);clear({parentNode:{tagName:'MAIN'}});clear(null);
    assert.equal((src.match(/box\.append\(t\);toastClear\(box\)/g)||[]).length,2);
  }
  { // Added: only what is going to happen
    const say=env([]).env.boardAddedWords,later=Date.now()/1000+9e6;
    assert.equal(say({}),'Added: the leader breaks it into tasks.');assert.equal(say({},true),'Added: the leader plans it, and the plan waits for you.');assert.equal(say({kind:'task'}),'Added as one ready task.');
    assert.equal(say({stopped:'Automation is paused for this project: exams'}),'Added. Nothing starts yet: its project is paused: exams.');assert.equal(say({stopped:"The project's policy does not let it hand board work out by itself"}),"Added. Nothing starts yet: the project's policy does not let it hand board work out by itself.");
    assert.match(say({not_before:later}),/^Added\. It does not go out before /);assert.equal(say({depends:['a']}),'Added. It waits for 1 other task first.');assert.equal(say({needs_yes:true,stopped:'x'}),'Added: it waits for a yes, then the leader breaks it into tasks.');
    for(const f of ['again','app-errors','project-ready','use-again','file-notes','quick-notes','canvas-edit','board'])assert(read(`js/${f}.js`).includes('boardAddedWords('),f);
  }
  const page=(pre='')=>env(['js/approvals.js'],{ids:{'approvals-waiting':'div','approvals-decided':'div'},pre:`var portalMay=()=>true,steps=[];async function approvalsNotes(){return true}function stepUp(u){steps.push(u)}approvalsManyTicked=new Set();${pre}`});
  const item=(o={})=>({id:'change:1',kind:'change',what:'change 1 file',project_name:'Hub',asked_by:'agent',at:1,...o});
  { // a yes: the sign-in first, then the question; a hub that does not say goes on as before
    const p=page();p.run(`who={step_up:{url:'x'}};auto=op=>op==='portal_whoami'?who:op==='approvals_inbox'?{waiting:[],decided:[],count:0}:undefined`);
    const row=()=>p.run('approvalsRow')(item());await assert.rejects(row().approvalsYes(),/Confirm it is you/);assert.equal(JSON.stringify(p.run('steps')),'["x"]');assert.equal(p.run('asked.length'),0,'no question before the sign-in');
    p.run('who={}');row().approvalsYes().catch(()=>{});await settle();assert.equal(p.run('asked.length'),1);
    assert.match(p.flat(p.run('approvalsRow')(item({asked_changes:{at:5,times:1}}))),/Changes asked for[^]*You asked for changes/);assert.doesNotMatch(p.flat(row()),/asked for/i);
  }
  { // the decision page: Decline all asks once, a single one does not; a decided page has no empty headings
    const p=page('function el2(){}'),base={key:'k',what:'Two changes',state:'open',risk:[],evidence:{},cost:{attempts:0,note:'No board work.'},owner:{decides:'You'},history:[],next:'Approve or decline.',items:[{id:'change:1',what:'One'},{id:'change:2',what:'Two'}]};
    p.run(`page=${JSON.stringify(base)};auto=(op,a)=>op==='decision_page'?page:op==='approval_decline'||op==='decision_looked'?{}:undefined;answer=async()=>false;window.addEventListener=()=>{}`);
    await p.run('approvalsDecisionOpen')('k');const d=p.run('approvalsDecisionDialog');p.button(d,'Decline all 2').onclick();await settle();
    const q=p.run('asked').at(-1);assert.equal(q.title,'Decline all 2?');assert.equal(q.lines.join(),'One,Two');assert.equal(p.run('calls').filter(c=>c[0]==='approval_decline').length,0);
    p.run('answer=async()=>true');p.button(d,'Decline all 2').onclick();await settle();assert.equal(p.run('calls').filter(c=>c[0]==='approval_decline').length,2);
    p.run('page.state="declined";page.items=[];page.history=[{at:1,what:"Declined by You"}]');await p.run('approvalsDecisionOpen')('k');const t=p.flat(d);assert.doesNotMatch(t,/Evidence|Who decides|Cost/);assert.match(t,/Declined by You/);
    p.run('page.state="open";page.items=[{id:"change:1",what:"One",asked_changes:{at:3,times:1}}]');await p.run('approvalsDecisionOpen')('k');assert.match(p.flat(d),/You asked for changes[^]*still waits/);
  }
  { // Work Log, Recovery drill: opening it runs nothing
    const src=read('js/board.js'),p=env([],{pre:`function bButton(t,c,f){const b=el('button',t);b.onclick=f;return b}var list=(t,i)=>[el('h4',t),...i.map(x=>el('p',x))];function wlTool(a,b,c,d,open){return open}`});
    const open=p.run('('+between(src,"wlTool('Releases and recovery','Recovery drill'","    wlTool('Agents and costs','Evaluations'").trim().replace(/,$/,'')+')'),out=p.make('div');await open(out);assert.equal(p.run('calls.length'),0);
    p.run("auto=()=>({ok:true,steps:[{step:'claim',ok:true}],seconds:3})");await p.button(out,'Run the drill').onclick();assert.equal(JSON.stringify(p.run('calls')),'[["recovery_drill_run",{"timeout":120}]]');assert.match(p.flat(out),/Passed: 1 steps in 3 s/);
  }
  { // a graph that does not know the file says so and draws nothing
    const p=env(['js/graph-focus.js']);const v={revision:7,nodes:[{id:'a',kind:'file',path:'a'}],edges:[]},bar=o=>p.flat(p.env.grFocusBar(v,p.env.grFocus(v,o),o,()=>{}));
    assert.match(bar({focus:['new.py']}),/The graph of revision 7 does not know this file\. A new file comes in once the change is approved\./);assert.doesNotMatch(bar({focus:['new.py']}),/Showing 0/);assert.match(bar({focus:['a']}),/Showing 1 of 1/);
  }
  { // bulk buttons with nothing ticked say what to do; a project's name keeps its words
    assert(read('js/board-views.js').includes("if(!tasks.length)throw Error('Tick the cards first.');   // 1.307.0"));
    const p=env([]);p.run('glossWordTo=new Map([["board",1]]);'+between(read('js/glossary.js'),'function glossNamed','function glossWrap'));p.run("projects=[{name:'Test board (old)'},{name:'Board'}]");
    assert.equal(JSON.stringify(p.env.glossNamed('Open Test Board (old) on the board')),'[[5,21]]');
  }
  { // what an item waits for: boxes to tick, from the tasks given
    const p=env([],{pre:`boardTasks=new Map();var BOARD_COLS=[['todo','To do']];function bCheck(t,c){const i=el('input');i.type='checkbox';i.checked=c;const l=el('label',t);l.append(i);return [l,i]}function bInput(){return el('input')}`});
    p.run(between(read('js/board-edit.js'),'function beWaits','/* after() draws'));const w=p.env.beWaits({id:null,product:null},[],[{id:'b',title:'B',status:'todo',product:''},{id:'a',title:'A',status:'todo',product:''}]),boxes=p.walk(w.box).filter(n=>n.tag==='input');
    assert.equal(boxes.length,2);boxes[0].checked=true;assert.equal(w.get().join(),'a');assert(!/deps\.selectedOptions\]\.map\(o=>o\.value\),kind/.test(read('js/board.js')));
  }
  console.log('test drive, board: ok');
})().catch(e=>{console.error(e);process.exitCode=1});
