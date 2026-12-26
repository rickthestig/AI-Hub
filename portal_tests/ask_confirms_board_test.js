// node portal_tests/ask_confirms_board_test.js (hub_tests/ask_confirms_board_cases.py runs it)
// Hub 1.226.0: the Board's yes or no questions are the portal's own (static/js/ask.js, askYesNo) and no longer the browser's confirm().
// The real board.js, board_live.js, board-views.js and task-panel.js against a stand-in page, with a stand-in askYesNo whose answer the
// test gives when it likes, so the board can redraw, the window can change width and another task can be opened while a question waits.
// - Each main question of a task has a title that names the act, a named yes button and, where it stops, cancels or removes, the risk mark.
// - No sends nothing and redraws nothing; yes sends the request for the task that asked, also after the board drew its cards again, after
//   the card that was pressed is gone, and after another task was shown meanwhile.
// - A question asked from the More menu of the task panel: the menu closes and focus is on More before the question opens.
// - The task panel keeps its shape while a question is open over it (a pop-up opened now would cover the question).
// - The Work Log's questions that used the browser's box (save a policy, resume past the checks, a plan for the controller, a draft over
//   what is being edited, a scheduled test, a take-over) with yes and no.
// - No script of the Board calls the browser's confirm() any more, and every question there has a title and a named yes button.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const read=name=>fs.readFileSync(__dirname+'/../static/js/'+name+'.js','utf8');
const standIn=require('./stand_in_dom.js');

/* ---- a page: the shared stand-in, plus focus, dialogs and the document's events (as tablet_layout_test.js builds it) ---- */
function build(){
  const {nodes,mk:mk0,walk,text,same}=standIn();
  const listeners={};
  const doc={activeElement:null,readyState:'complete',documentElement:null,body:null,
    addEventListener(type,fn,capture){(listeners[type]=listeners[type]||[]).push({fn,capture:!!capture})},
    getElementById:id=>{const n=nodes[id];return n&&doc.body.contains(n)?n:null},
    createElement:tag=>mk(tag),
    querySelector:sel=>doc.querySelectorAll(sel)[0]||null,
    querySelectorAll:sel=>sel==='dialog[open]'?walk(doc.body).filter(x=>x.tag==='dialog'&&x.open):doc.body.querySelectorAll(sel)};
  const fire=(type,init)=>{
    const e={type,defaultPrevented:false,stopped:false,preventDefault(){e.defaultPrevented=true},stopPropagation(){},stopImmediatePropagation(){e.stopped=true},...init};
    for(const l of [...(listeners[type]||[])].sort((x,y)=>(y.capture?1:0)-(x.capture?1:0))){if(e.stopped)break;l.fn(e)}
    return e;
  };
  function mk(tag,text,cls){
    const n=mk0(tag,text,cls);
    n.contains=x=>{for(;x;x=x.parentNode)if(x===n)return true;return false};
    // Focus as a browser gives it: not to something hidden, disabled, in a closed pop-up or off the page.
    n.focus=()=>{for(let x=n;x;x=x.parentNode)if(x.hidden||(x.tag==='dialog'&&!x.open))return;if(n.disabled||!doc.body.contains(n))return;doc.activeElement=n;fire('focusin',{target:n})};
    n.getBoundingClientRect=()=>({left:0,right:100,top:0,width:100,height:20});
    n.offsetWidth=200;n.offsetHeight=20;
    if(tag==='dialog'){
      n.open=false;n.modal=false;n.shows=0;n.modals=0;n.closes=0;
      const match=n.matches;n.matches=sel=>sel===':modal'?n.open&&n.modal:match(sel);
      n.show=()=>{n.before=doc.activeElement;n.open=true;n.modal=false;n.shows++};
      n.showModal=()=>{n.before=doc.activeElement;n.open=true;n.modal=true;n.modals++;const first=walk(n).find(x=>x.tag==='button');if(first)first.focus()};
      n.close=()=>{if(!n.open)return;const inside=n.contains(doc.activeElement),was=n.modal;n.open=false;n.modal=false;
        if(inside||was){doc.activeElement=n.before&&doc.body.contains(n.before)&&!n.before.hidden&&!n.before.disabled?n.before:doc.body;if(doc.activeElement!==doc.body)fire('focusin',{target:doc.activeElement})}
        n.closes++;fire('close',{target:n})};
    }
    return n;
  }
  doc.body=mk('body');doc.documentElement=mk('html');doc.activeElement=doc.body;
  return {nodes,walk,text,same,doc,fire,mk};
}

/* ---- the Board, with the real scripts and questions the test answers ---- */
const now=Date.now()/1000;
function taskOf(id,title,more){return {id,title,status:'underway',kind:'task',project:'p1',created_by_label:'you',detail:'Do it',updated:now,events:[{at:1,text:'Added'}],replies:[],...more}}
function board(opts={}){
  const P=build(),{nodes,walk,doc,mk}=P;
  const full={
    t1:taskOf('t1','Fix the greeting',{handoff:'h1',use_tools:true,pickup:{since:now-60,taken_by:'a computer'},live:{out:true}}),   // out on a computer
    t2:taskOf('t2','Rework the layout',{status:'needs_you',result:'Done',note:'Please look'}),                                      // an answer waits
    t3:taskOf('t3','Needs a tool and a folder',{status:'todo',use_tools:true,tools:{state:'needs_ok',tools:[{name:'make',new:true,kind:'command'},{name:'git',kind:'command'}]},
      folders:[{id:'f1',path:'/srv/shared/data',access:'write',state:'needs_ok',reason:'the fixtures'},{id:'f2',path:'/srv/shared/logs',access:'read',state:'allowed'}]}),
    t4:taskOf('t4','Finished one',{status:'done'}),
    i1:taskOf('i1','A whole feature',{kind:'product',status:'needs_you',tasks:[{id:'k1',title:'Part one',status:'needs_you',answered:true},{id:'k2',title:'Part two',status:'needs_you',answered:true},{id:'k3',title:'Part three',status:'done'}]}),
    i2:taskOf('i2','Not broken down yet',{kind:'product',status:'todo'})};
  const panel=mk('article',undefined,'panel');panel.id='board-panel';
  const list=mk('div',undefined,'board-list');list.id='board-list-todo';panel.append(list);
  doc.body.append(panel);
  const calls=[],asked=[],said=[],state={wide:opts.wide!==false,mediaListeners:[]};
  // The question: a pop-up over everything, as ask.js opens it; the test answers it. What it took focus from is noted, and focus goes back there.
  const askYesNo=o=>new Promise(resolve=>{
    const q=mk('dialog',undefined,'ask-dialog'),ok=mk('button','yes');q.append(ok);doc.body.append(q);
    const from=doc.activeElement,menu=nodes['board-task-more-menu'];
    q.showModal();
    asked.push({o:typeof o==='string'?{text:o}:o,from,menuHidden:menu?!!menu.hidden:null,open:()=>q.open,
      answer(v){q.close();q.remove();resolve(v);return new Promise(r=>setTimeout(r,0))}});
  });
  const env={el:mk,$:id=>doc.getElementById(id),document:doc,Date,setTimeout,clearTimeout,setInterval:()=>1,clearInterval(){},Promise,Map,Set,String,Math,JSON,Object,Array,
    localStorage:{getItem:()=>null,setItem(){}},innerWidth:state.wide?1440:900,currentView:'board',
    matchMedia:q=>({get matches(){return /1280/.test(q)?state.wide:false},addEventListener(_,fn){state.mediaListeners.push(fn)}}),
    pill:t=>mk('span',t,'pill'),timeEl:()=>mk('time'),icon:()=>mk('svg'),anim:()=>null,run:f=>async e=>f(e),
    // helpers.js: the button is disabled while its work, the question included, runs
    busyHandler:(btn,fn)=>async e=>{const was=btn.disabled;btn.disabled=true;try{return await fn(e)}finally{btn.disabled=was}},
    Option:function(t){return mk('option',t)},notice:(t,bad)=>said.push([t,!!bad]),askYesNo,workLogTask(){},portalMay:()=>true,
    confirm(){throw Error('the browser\'s confirm() was called')},
    openDialog:d=>{if(d.open)return;d._closing=false;d.showModal()},shut:d=>{if(!d.open||d._closing)return;d.close()},
    api:async(op,args)=>{
      if(op==='board_task_get')return full[args.id];
      if(op==='board_previews')return [];
      if(op==='board_live_get')return {state:'running',steerable:true,text:'',total:0,steers:[],handoff:'h1'};
      if(op==='list_projects')return [{id:'p1',name:'Sample app'}];
      calls.push([op,args]);   // everything else changes something: the test checks each one
      return {};
    }};
  env.window=env;
  vm.createContext(env);
  const src=read('board');
  vm.runInContext(src.slice(0,src.indexOf('/* Every 20 seconds only where')),env);
  vm.runInContext(read('board_live'),env);
  const draw=()=>{list.replaceChildren(...Object.values(full).map(t=>env.boardCard(t)))};
  vm.runInContext('boardTasks=new Map()',env);
  for(const t of Object.values(full))vm.runInContext('boardTasks',env).set(t.id,t);
  env.boardRefresh=async()=>{env.redraws=(env.redraws||0)+1;draw()};
  env.view=name=>{env.currentView=name;vm.runInContext('currentView='+JSON.stringify(name),env)};
  vm.runInContext(read('board-views'),env);
  if(opts.panel!==false)vm.runInContext(read('task-panel'),env);
  draw();
  const card=id=>walk(list).find(x=>x.classList.contains('board-card')&&x.dataset.id===id);
  const dialog=()=>nodes['board-task-dialog'];
  const button=label=>walk(dialog()).find(x=>x.tag==='button'&&x.textContent===label);
  const title=()=>nodes['board-task-title'].textContent;
  return {...P,env,full,calls,asked,said,state,panel,list,card,dialog,button,title,draw};
}
const flush=()=>new Promise(r=>setTimeout(r,0));
const words=s=>String(s).trim().split(/\s+/).length;
// What every question must have: a short title that names the act and ends as a question, and a yes button named for the act.
function wellAsked(q,what){
  const o=q.o;
  assert(o&&typeof o.title==='string'&&/\?$/.test(o.title)&&o.title.length<=60,what+': a short title that asks ('+JSON.stringify(o.title)+')');
  assert(typeof o.yes==='string'&&words(o.yes)>=1&&words(o.yes)<=4&&!/^(yes|ok)$/i.test(o.yes),what+': a yes button named for the act ('+JSON.stringify(o.yes)+')');
  assert(o.text===undefined||typeof o.text==='string',what+': its explanation is text');
}
// Press a button of the open task, answer its question, and say what was asked and what was sent.
async function pressAndAnswer(B,label,answer,how){
  const b=typeof label==='string'?B.button(label):label;
  assert(b,'the button is there: '+label);
  const n=B.asked.length,sent=B.calls.length,going=b.onclick();
  await flush();
  assert.equal(B.asked.length,n+1,(how||label)+' asks first');
  const q=B.asked[n];
  assert.equal(B.calls.length,sent,(how||label)+': nothing is sent before the answer');
  assert(b.disabled,'its button is busy while the question waits');
  await q.answer(answer);await going;
  return {q,sent:B.calls.slice(sent)};
}

(async()=>{
  /* ---- a task in the panel beside the board: yes and no for each of its main questions ---- */
  const B=board(),{env}=B;
  await B.card('t1').onclick();
  const d=B.dialog();
  assert(d.open&&!d.modal&&d.classList.contains('tp-docked'),'the task is beside the board');
  // Mark done: no, then yes.
  let redraws=env.redraws||0;
  let r=await pressAndAnswer(B,'Mark done',false);
  wellAsked(r.q,'Mark done');
  B.same([r.q.o.title,r.q.o.text,r.q.o.yes,!!r.q.o.danger],['Mark this task done?','It is accepted as it is.','Mark done',false]);
  B.same(r.sent,[],'No sends nothing');assert.equal(env.redraws||0,redraws,'and draws nothing again');
  assert(!B.button('Mark done').disabled,'the button can be pressed again');
  r=await pressAndAnswer(B,'Mark done',true);
  B.same(r.sent,[['board_task_set',{id:'t1',status:'done'}]],'Yes marks this task done');
  assert(env.redraws>redraws&&d.open&&B.title()==='Fix the greeting','the board and the task are drawn again');
  // Move to review (the main button): it stops the agent, so it is marked as a risk.
  r=await pressAndAnswer(B,'Move to review',false);
  wellAsked(r.q,'Move to review');
  B.same([r.q.o.title,r.q.o.yes,r.q.o.danger],['Move this task to review now?','Move to review',true]);
  assert(/hands back what it has done so far/.test(r.q.o.text)&&/may be unfinished/.test(r.q.o.text),'the explanation is kept');
  B.same(r.sent,[]);
  r=await pressAndAnswer(B,'Move to review',true);
  B.same(r.sent,[['board_task_set',{id:'t1',to_review:true}]]);
  // Restart with current settings and Cancel task are under More: the menu closes and focus is on More before the question opens.
  const underMore=async(label,answer)=>{
    const more=B.nodes['board-task-more'],menu=B.nodes['board-task-more-menu'],item=menu.children.find(x=>x.textContent===label);
    assert(item,label+' is under More');
    more.onclick();assert(!menu.hidden);item.focus();assert.equal(B.doc.activeElement,item);
    const n=B.asked.length,sent=B.calls.length,going=item.onclick();
    menu.onclick({target:item});   // the press reaches the menu after the item, as in a browser
    await flush();
    const q=B.asked[n];assert(q,label+' asks first');
    assert.equal(q.menuHidden,true,'the menu was closed before the question opened');
    assert.equal(q.from,more,'and the question took focus from More, which stays on show');
    await q.answer(answer);await going;
    return {q,sent:B.calls.slice(sent),more};
  };
  r=await underMore('Cancel task',false);
  wellAsked(r.q,'Cancel task');
  B.same([r.q.o.title,r.q.o.text,r.q.o.yes,r.q.o.no,r.q.o.danger],['Cancel this task?','The work that is out now is withdrawn.','Cancel task','Keep it',true],'the other button is not called Cancel');
  B.same(r.sent,[]);
  assert.equal(B.doc.activeElement,r.more,'after No, focus is back on More');
  r=await underMore('Cancel task',true);
  B.same(r.sent,[['board_task_set',{id:'t1',status:'cancelled'}]]);
  assert.equal(B.doc.activeElement,B.nodes['board-task-more'],'after Yes and the redraw, focus is on More in the new drawing');
  assert.notEqual(B.doc.activeElement,r.more,'which is a new button');
  r=await underMore('Restart with current settings',false);
  wellAsked(r.q,'Restart');
  B.same([r.q.o.title,r.q.o.yes,r.q.o.danger],['Stop the work out now and send it again?','Stop and send again',true]);
  assert(/What this run did so far is not kept\.$/.test(r.q.o.text));B.same(r.sent,[]);
  r=await underMore('Restart with current settings',true);
  B.same(r.sent,[['board_task_set',{id:'t1',restart:true}]]);
  // Take over, in Watch and steer (board_live.js).
  r=await pressAndAnswer(B,'Take over',false);
  wellAsked(r.q,'Take over');
  B.same([r.q.o.title,r.q.o.yes,r.q.o.danger],['Take this task over?','Take over',true]);
  assert(/its folder stays on that computer/.test(r.q.o.text)&&/aihub\.py task takeover/.test(r.q.o.text));B.same(r.sent,[]);
  r=await pressAndAnswer(B,'Take over',true);
  B.same(r.sent,[['board_steer',{task:'t1',kind:'takeover',text:''}]]);

  /* ---- while a question waits: the board redraws, the window changes width, another task is shown ---- */
  // The card's own Move to review button; the board draws every card again before the answer.
  env.shut(d);
  const wrap=B.walk(B.list).find(x=>x.classList.contains('board-card-wrap')&&x.dataset.id==='t1'),own=B.walk(wrap).find(x=>x.tag==='button'&&x.textContent==='Move to review');
  assert(own,'a task that is out has its own Move to review button on the card');
  own.focus();
  let n=B.asked.length,sent=B.calls.length,going=own.onclick();await flush();
  assert.equal(B.asked.length,n+1);assert(!d.open,'the press did not open the task');
  await env.boardRefresh();
  assert(!B.doc.body.contains(own)&&B.card('t1'),'the card that was pressed is gone, a new one is there');
  redraws=env.redraws;
  await B.asked[n].answer(true);await going;
  B.same(B.calls.slice(sent),[['board_task_set',{id:'t1',to_review:true}]],'the answer still moves that task');
  assert(env.redraws>redraws,'and the board is drawn again');
  assert(B.said.some(s=>/^Moving to review/.test(s[0])&&!s[1]));
  n=B.asked.length;sent=B.calls.length;
  const own2=B.walk(B.list).find(x=>x.tag==='button'&&x.textContent==='Move to review');
  going=own2.onclick();await flush();await env.boardRefresh();await B.asked[n].answer(false);await going;
  B.same(B.calls.slice(sent),[],'No after a redraw sends nothing');
  // The panel keeps its shape while a question is open over it.
  await B.card('t1').onclick();
  assert(d.open&&!d.modal);
  n=B.asked.length;sent=B.calls.length;
  going=B.button('Mark done').onclick();await flush();
  const modals=d.modals,closes=d.closes;
  B.state.wide=false;for(const fn of B.state.mediaListeners)fn();
  assert(d.open&&!d.modal&&d.modals===modals&&d.closes===closes&&d.classList.contains('tp-docked'),'a narrower window does not put the task over the question');
  assert(B.asked[n].open(),'the question is still open');
  B.state.wide=true;for(const fn of B.state.mediaListeners)fn();
  // Another task is shown meanwhile (a link followed in the browser): the answer still acts on the task that asked.
  await env.boardOpen('t2');
  assert.equal(B.title(),'Rework the layout');
  await B.asked[n].answer(true);await going;
  B.same(B.calls.slice(sent),[['board_task_set',{id:'t1',status:'done'}]],'the task that asked, not the one on show');
  assert.equal(B.title(),'Rework the layout','and the one on show stays (hub 1.231.0): it was opened last');
  // With no question open the width still turns the panel into a pop-up and back.
  B.state.wide=false;for(const fn of B.state.mediaListeners)fn();
  assert(d.open&&d.modal&&!d.classList.contains('tp-docked'),'a pop-up on a narrower window');
  // ...and a question over the pop-up leaves it a pop-up.
  n=B.asked.length;going=B.button('Mark done').onclick();await flush();
  B.state.wide=true;for(const fn of B.state.mediaListeners)fn();
  assert(d.open&&d.modal,'not turned into a panel under the question');
  await B.asked[n].answer(false);await going;
  for(const fn of B.state.mediaListeners)fn();
  assert(d.open&&!d.modal&&d.classList.contains('tp-docked'),'the next change of width is followed again');

  /* ---- the other tasks ---- */
  // A finished task: Remove.
  await B.card('t4').onclick();
  r=await pressAndAnswer(B,'Remove',false);
  wellAsked(r.q,'Remove');
  B.same([r.q.o.title,r.q.o.text,r.q.o.yes,r.q.o.danger],['Remove this task?','Its history is removed too.','Remove task',true]);
  B.same(r.sent,[]);assert(d.open,'No leaves the task open');
  r=await pressAndAnswer(B,'Remove',true);
  B.same(r.sent,[['board_task_remove',{id:'t4'}]]);assert(!d.open,'removed: its panel is closed');
  // A task whose answer waits: Review again sends at once (it never asked); an item with two such tasks asks, and says how many.
  await B.card('t2').onclick();
  n=B.asked.length;sent=B.calls.length;
  await B.button('Review again').onclick();
  assert.equal(B.asked.length,n,'one task: no question, as before');
  B.same(B.calls.slice(sent),[['board_task_set',{id:'t2',status:'review'}]]);
  await B.card('i1').onclick();
  r=await pressAndAnswer(B,'Review again',false);
  wellAsked(r.q,'Review again');
  B.same([r.q.o.title,r.q.o.text,r.q.o.yes],['Send its 2 tasks back for review?','Its 2 tasks in Needs you go back for review, together.','Send for review']);
  B.same(r.sent,[]);
  r=await pressAndAnswer(B,'Review again',true);
  B.same(r.sent,[['board_task_set',{id:'i1',status:'review'}]]);
  r=await pressAndAnswer(B,'Mark done',false);
  assert.equal(r.q.o.title,'Mark this item done?');
  r=await pressAndAnswer(B,'Cancel item',false);
  B.same([r.q.o.title,r.q.o.text,r.q.o.yes,r.q.o.no,r.q.o.danger],['Cancel this item?','Its open tasks are cancelled too.','Cancel item','Keep it',true]);
  r=await pressAndAnswer(B,'Cancel item',true);
  B.same(r.sent,[['board_task_set',{id:'i1',status:'cancelled'}]]);
  // An item not broken down yet: Add as one task.
  await B.card('i2').onclick();
  r=await pressAndAnswer(B,'Add as one task',false);
  wellAsked(r.q,'Add as one task');
  B.same([r.q.o.title,r.q.o.yes,!!r.q.o.danger],['Add it as one task?','Add as one task',false]);
  assert(/without the leader breaking it down\.$/.test(r.q.o.text));B.same(r.sent,[]);
  r=await pressAndAnswer(B,'Add as one task',true);
  B.same(r.sent,[['board_task_set',{id:'i2',as_task:true}]]);
  // Tools that wait for an OK, and folders outside the task's own.
  await B.card('t3').onclick();
  r=await pressAndAnswer(B,'Approve tools',false);
  wellAsked(r.q,'Approve tools');
  B.same([r.q.o.title,r.q.o.yes,!!r.q.o.danger],['Approve these tools?','Approve tools',false]);
  assert(/may then use make\./.test(r.q.o.text)&&!/git/.test(r.q.o.text)&&/do not ask again\.$/.test(r.q.o.text),'only the new tools are named');
  B.same(r.sent,[]);
  r=await pressAndAnswer(B,'Approve tools',true);
  B.same(r.sent,[['approval_approve',{id:'tools:t3'}]]);
  r=await pressAndAnswer(B,'Decline tools',false);
  wellAsked(r.q,'Decline tools');
  B.same([r.q.o.title,r.q.o.yes,r.q.o.danger],['Decline these tools?','Decline tools',true]);
  assert(/go ahead without make,/.test(r.q.o.text)&&/Cancel the item instead to stop the work\.$/.test(r.q.o.text));B.same(r.sent,[]);
  r=await pressAndAnswer(B,'Decline tools',true);
  B.same(r.sent,[['approval_decline',{id:'tools:t3'}]]);
  r=await pressAndAnswer(B,'Allow',false);
  wellAsked(r.q,'Allow a folder');
  B.same([r.q.o.title,r.q.o.text,r.q.o.yes],['Allow this folder?','This task may then read and change /srv/shared/data. It may also delete files there.','Allow folder']);
  B.same(r.sent,[]);
  r=await pressAndAnswer(B,'Allow',true);
  B.same(r.sent,[['approval_approve',{id:'folder:f1'}]]);
  const off=B.walk(B.nodes['board-task-body']).filter(x=>x.tag==='button'&&x.textContent==='Remove');
  assert.equal(off.length,1,'the allowed folder can be taken off');
  r=await pressAndAnswer(B,off[0],false,'Remove a folder');
  wellAsked(r.q,'Remove a folder');
  B.same([r.q.o.title,r.q.o.text,r.q.o.yes,r.q.o.danger],['Take this folder off?','Work handed out from now on no longer gets /srv/shared/logs.','Take it off',true]);
  B.same(r.sent,[]);
  r=await pressAndAnswer(B,B.walk(B.nodes['board-task-body']).find(x=>x.tag==='button'&&x.textContent==='Remove'),true,'Remove a folder');
  B.same(r.sent,[['board_folder_remove',{id:'f2'}]]);

  /* ---- the pop-up it always was (a narrower window), and a page without the panel script ---- */
  for(const [name,opts] of [['a pop-up',{wide:false}],['no panel script',{panel:false}]]){
    const N=board(opts);
    await N.card('t1').onclick();
    const nd=N.dialog();assert(nd.open&&nd.modal,name+': a modal pop-up');
    let x=await pressAndAnswer(N,'Cancel task',false);
    N.same(x.sent,[]);assert(nd.open,name+': No leaves it open');
    x=await pressAndAnswer(N,'Cancel task',true);
    N.same(x.sent,[['board_task_set',{id:'t1',status:'cancelled'}]],name+': Yes cancels this task');
    assert(nd.open&&N.title()==='Fix the greeting');
    assert.equal(N.asked.filter(q=>q.open()).length,0,'no question is left open');
  }

  /* ---- the Work Log: its questions with yes and no (the functions cut from board.js, as its own tests do) ---- */
  const src=read('board');
  const cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
  {
    // Saving an automation policy shows what it allows as lines; resuming past the checks is a risk.
    const W=build(),make=tag=>{const x=W.mk(tag);if(tag==='select')Object.defineProperty(x,'value',{get(){return (x.children.find(o=>o.selected)||x.children[0]||{}).value??''},set(v){for(const o of x.children)o.selected=o.value===v}});return x};
    const got=[],wcalls=[];let answer=false,state='on',resumed=false;
    const policy={actions:{hand_out:true,merge:true,deploy:true},window:{days:[0,1,2,3,4],start:'09:00',end:'17:00',tz_minutes:0,tz:'Europe/Lisbon'},spending:{spend_day:0,spend_month:0},stop:{failures_in_row:0,unknown_cost_usd:0,failed_deploy:false}};
    const wenv={el:W.mk,$:id=>W.nodes[id],document:{createElement:make},Option:function(t,v){const o=W.mk('option',t);o.value=v;return o},
      busyHandler:(_,fn)=>fn,run:f=>async()=>f(),askYesNo:async o=>{got.push(o);return answer},askText:async()=>null,notice(){},Intl:{DateTimeFormat:()=>({resolvedOptions:()=>({timeZone:'Europe/Lisbon'})})},
      confirm(){throw Error('the browser\'s confirm() was called')},
      api:async(op,args)=>{wcalls.push([op,args]);
        if(op==='control_get')return {state,set:true,policy,running:{board:[],tasks:[],deploys_held_by_policy:[]},history:[]};
        if(op==='control_dry_run')return {summary:'everything by itself',actions:[{words:'Hand board work out',allowed:true,why:'Allowed by the policy'}],window:{set:true,inside:true,next_change:'',zone:'Europe/Lisbon',follows:'local time',next:[{opens:1,closes:2,open_now:true}]},spending:[],stops_met:[],ready_tasks:[]};
        if(op==='control_resume')return args.anyway?{resumed:true}:{resumed,why:['Outside the window.','Over the day\'s spending.']};
        return {}}};
    vm.createContext(wenv);
    vm.runInContext(cut('function bField','function bPre')+cut('function wlRetry(','function wlTool(')+cut('const AC_DAYS','// hub 1.176.0'),wenv);
    const press=(out,label)=>W.walk(out).find(x=>x.tag==='button'&&x.textContent===label).onclick();
    const ops=()=>wcalls.map(c=>c[0]);
    let out=W.mk('div');await wenv.wlControl(out,'p1');
    wcalls.length=0;await press(out,'Save policy');
    wellAsked({o:got[0]},'Save policy');
    W.same([got[0].title,got[0].text,got[0].yes],['Save this policy?','everything by itself','Save policy']);
    assert(Array.isArray(got[0].lines)&&got[0].lines[0]==='Hand board work out, at this moment: allowed.'&&/^Window: Open now, until /.test(got[0].lines[1])&&got[0].lines.length===2,'what it allows and the next windows are a list');
    W.same(ops(),['control_dry_run'],'No saves nothing');
    answer=true;wcalls.length=0;await press(out,'Save policy');await flush();
    assert(ops().includes('control_set'),'Yes saves it');
    state='paused';out=W.mk('div');await wenv.wlControl(out,'p1');
    got.length=0;answer=false;wcalls.length=0;await press(out,'Resume');await flush();
    wellAsked({o:got[0]},'Resume anyway');
    W.same([got[0].title,got[0].yes,got[0].danger],['Resume anyway?','Resume anyway',true]);
    assert(/^Not resumed: Outside the window\. Over the day's spending\./.test(got[0].text)&&/past the window and spending checks\.$/.test(got[0].text));
    W.same(wcalls.filter(c=>c[0]==='control_resume').map(c=>!!c[1].anyway),[false],'No leaves it paused');
    answer=true;wcalls.length=0;await press(out,'Resume');await flush();
    W.same(wcalls.filter(c=>c[0]==='control_resume').map(c=>!!c[1].anyway),[false,true],'Yes resumes past the checks');
    resumed=true;got.length=0;wcalls.length=0;await press(out,'Resume');await flush();
    assert.equal(got.length,0,'resumed at once: no question');
  }
  {
    // A plan for the controller, and a draft over what is being edited: both answer later now, and their callers wait.
    const el=(tag,textContent)=>({tag,textContent,isConnected:true,children:[],append(...xs){this.children.push(...xs)},focus(){this.focused=true},setAttribute(){},replaceChildren(){this.children=[]}});
    const tree=node=>[node,...(node.children||[]).flatMap(tree)];
    const got=[],pcalls=[];let answer=false,loaded=null;
    const penv={el,document:{createElement:el},portalMay:()=>true,askYesNo:async o=>{got.push(o);return answer},confirm(){throw Error('the browser\'s confirm() was called')},
      bField:(name,input)=>input,bButton:(textContent,cls,click)=>({textContent,click}),pill:el,BOARD_PILL:{},
      api:async(op,args)=>{pcalls.push([op,args]);if(op==='board_task_add')return {id:'one'};if(op==='recipe_flow_get')return {project:'p',plans:[]};throw Error(op)}};
    vm.runInNewContext(src.slice(src.indexOf('function rfPlanner'),src.indexOf('async function recipeFlowOpen')),penv);
    const box=penv.rfPlanner({id:'recipe'},'p',[],draft=>{loaded=draft}),goal=tree(box).find(x=>x.tag==='textarea');
    goal.value='Prototype';
    const waiting=box.prepareRecovery('A recovery draft');
    assert(waiting&&typeof waiting.then==='function','it answers later, so its caller (a board button) waits for it');
    assert.equal(goal.value,'Prototype','nothing is replaced before the answer');
    await waiting;
    wellAsked({o:got[0]},'Recovery draft');
    B.same([got[0].title,got[0].text,got[0].yes,got[0].danger],['Replace the goal you are editing?','This recovery draft takes its place.','Replace the goal',true]);
    assert.equal(goal.value,'Prototype','No keeps the goal being edited');
    answer=true;await box.prepareRecovery('A recovery draft');
    assert.equal(goal.value,'A recovery draft');
    goal.value='';got.length=0;await box.prepareRecovery('Another');
    assert.equal(got.length,0,'an empty goal is filled without a question');assert.equal(goal.value,'Another');
    const ask=tree(box).find(x=>x.textContent==='Request a plan');
    got.length=0;answer=false;await ask.click();
    wellAsked({o:got[0]},'Request a plan');
    B.same([got[0].title,got[0].text,got[0].yes],['Send this goal to the board controller?','Planning may use provider credits. No proposed steps will run.','Send the goal']);
    B.same(pcalls,[],'No sends nothing');
    answer=true;await ask.click();
    assert.equal(pcalls[0][0],'board_task_add');assert.equal(pcalls[0][1].detail,'Another');assert.equal(loaded,null);
  }

  /* ---- the scripts themselves ---- */
  const dir=__dirname+'/../static/js/',mine=fs.readdirSync(dir).filter(f=>/^board.*\.js$/.test(f)||f==='blockers.js'||f==='task-panel.js').sort();
  assert(mine.includes('board.js')&&mine.includes('board_live.js')&&mine.includes('board-views.js')&&mine.includes('blockers.js')&&mine.includes('task-panel.js'),'the Board\'s scripts were found');
  let questions=0,titled=0;
  for(const f of mine){
    const code=fs.readFileSync(dir+f,'utf8');
    assert.doesNotThrow(()=>new vm.Script(code,{filename:f}),f+' parses');
    const left=[...code.matchAll(/(?<![\w$.\/])confirm\s*\(/g)].map(m=>code.slice(0,m.index).split('\n').length);
    B.same(left,[],f+' still calls the browser\'s confirm() on line '+left.join(', '));
    assert(!/\b(?:window|globalThis|self)\s*\??\.\s*confirm\s*\(/.test(code),f+' does not reach confirm() through window either');
    // every question written out here: an object with a title and a named yes button, and awaited
    for(const m of code.matchAll(/(?<![\w$.])askYesNo\(/g)){
      questions++;
      const line=code.slice(0,m.index).split('\n').length,rest=code.slice(m.index,m.index+900),before=code.slice(Math.max(0,m.index-12),m.index);
      assert(/await\s*$/.test(before),`${f}:${line} awaits its question`);
      assert(/^askYesNo\(\{/.test(rest),`${f}:${line} passes its question as an object`);
      if(f==='board-views.js')continue;   // the bulk question of hub 1.211.0: its text and its button's name are built by the caller
      // a title that names the act (three questions of hub 1.211.0 have one sentence only, which then names the pop-up)
      assert(/^askYesNo\(\{(?:title|text):/.test(rest),`${f}:${line} says what it asks`);
      if(/^askYesNo\(\{title:/.test(rest))titled++;
      const yes=/[,{]yes:(?:[\w.]+\?)?'([^']+)'/.exec(rest);
      assert(yes&&words(yes[1])<=4&&!/^(yes|ok)$/i.test(yes[1]),`${f}:${line} names its yes button`);
    }
  }
  assert(questions>=34,'the Board asks '+questions+' questions with the portal\'s own pop-up');
  assert(titled>=33,'the 33 questions converted in hub 1.226.0 have a title ('+titled+')');
  // The menu closes before an item's action in the panel script, and the panel does not change shape under a question.
  const tp=read('task-panel');
  assert(/show\(false,true\);return act\.call\(this,e\)/.test(tp)&&/classList\.contains\('ask-dialog'\)/.test(tp));
  console.log(`Board questions: ${B.asked.length} asked from the task panel and the cards with yes and no, the same task after a redraw, another task and a change of width; More closes first; the Work Log's policy, resume, plan and draft questions; ${mine.length} board scripts call no browser confirm() and name every yes button (${questions} questions)`);
})().catch(e=>{console.error(e);process.exitCode=1});
