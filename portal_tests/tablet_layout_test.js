// node portal_tests/tablet_layout_test.js (hub_tests/tablet_layout_cases.py runs it)
// Hub 1.213.0: the task panel (static/js/task-panel.js) with the real board.js and board-views.js against a stand-in page, and the
// sidebar rail's script (static/js/rail.js).
// - A task opens beside the board on a wide window with the Board showing, and as a pop-up on a narrower one, from another page, or
//   while another pop-up is open; resizing across the width turns one into the other without a real close.
// - Another card swaps what the panel shows; Escape, the X and Close close it; focus goes into the panel and back to the task's card,
//   also after the board redrew its cards; a redraw leaves the panel, its place and a reply being written alone.
// - The footer keeps every action under its own name: one main button, a few common ones, the rest under More, a menu button that works
//   with the keyboard.
// - The rail: when it shows, an entry's words, and the choice to keep the full sidebar open.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const read=name=>fs.readFileSync(__dirname+'/../static/js/'+name+'.js','utf8');
const standIn=require('./stand_in_dom.js');

/* ---- a page: the shared stand-in, plus focus, dialogs and the document's events ---- */
function build(){
  const {nodes,mk:mk0,walk,text,same}=standIn();
  const listeners={};
  const doc={activeElement:null,readyState:'complete',documentElement:null,body:null,
    addEventListener(type,fn,capture){(listeners[type]=listeners[type]||[]).push({fn,capture:!!capture})},
    getElementById:id=>{const n=nodes[id];return n&&doc.body.contains(n)?n:null},
    createElement:tag=>mk(tag),
    querySelector:sel=>doc.querySelectorAll(sel)[0]||null,
    querySelectorAll:sel=>sel==='dialog[open]'?walk(doc.body).filter(x=>x.tag==='dialog'&&x.open):doc.body.querySelectorAll(sel)};
  // An event as the page delivers it to the document's listeners: the capture ones first, and none after one stops it.
  const fire=(type,init)=>{
    const e={type,defaultPrevented:false,stopped:false,preventDefault(){e.defaultPrevented=true},stopPropagation(){},stopImmediatePropagation(){e.stopped=true},...init};
    for(const l of [...(listeners[type]||[])].sort((x,y)=>(y.capture?1:0)-(x.capture?1:0))){if(e.stopped)break;l.fn(e)}
    return e;
  };
  function mk(tag,text,cls){
    const n=mk0(tag,text,cls);
    n.contains=x=>{for(;x;x=x.parentNode)if(x===n)return true;return false};
    n.focus=()=>{for(let x=n;x;x=x.parentNode)if(x.hidden||(x.tag==='dialog'&&!x.open))return;if(n.disabled)return;doc.activeElement=n;fire('focusin',{target:n})};
    n.getBoundingClientRect=()=>({left:0,right:100,top:0,width:100,height:20});
    n.offsetWidth=200;n.offsetHeight=20;
    if(tag==='dialog'){
      n.open=false;n.modal=false;n.shows=0;n.modals=0;n.closes=0;
      const match=n.matches;n.matches=sel=>sel===':modal'?n.open&&n.modal:match(sel);
      n.show=()=>{n.before=doc.activeElement;n.open=true;n.modal=false;n.shows++};
      n.showModal=()=>{n.before=doc.activeElement;n.open=true;n.modal=true;n.modals++;const first=walk(n).find(x=>x.tag==='button');if(first)first.focus()};
      // Closing: the browser hands focus back to what had it before (when focus was inside, or the dialog was modal), then tells the page.
      n.close=()=>{if(!n.open)return;const inside=n.contains(doc.activeElement),was=n.modal;n.open=false;n.modal=false;
        if(inside||was){doc.activeElement=n.before&&doc.body.contains(n.before)?n.before:doc.body;if(doc.activeElement!==doc.body)fire('focusin',{target:doc.activeElement})}
        n.closes++;fire('close',{target:n})};
    }
    return n;
  }
  doc.body=mk('body');doc.documentElement=mk('html');doc.activeElement=doc.body;
  return {nodes,walk,text,same,doc,fire,mk};
}

/* ---- the Board, with the real scripts ---- */
const now=Date.now()/1000;
function taskOf(id,title,more){return {id,title,status:'underway',kind:'task',project:'p1',created_by_label:'you',detail:'Do it',updated:now,events:[{at:1,text:'Added'}],replies:[],...more}}
function board(withPanel,opts={}){
  const P=build(),{nodes,walk,text,doc,fire,mk}=P;
  const full={
    t1:taskOf('t1','Fix the greeting',{handoff:'h1',use_tools:true,pickup:{since:now-60,taken_by:'a computer'}}),            // running on a computer: Move to review, Pause, Mark done...
    t2:taskOf('t2','Rework the layout',{status:'needs_you',result:'Done',note:'Please look'}),                  // an answer waits: Review again
    t3:taskOf('t3','Approve me',{status:'todo',needs_yes:true,use_tools:true,tools:{state:'needs_ok',tools:[{name:'make',new:true,kind:'command'}]}}),
    t4:taskOf('t4','Finished one',{status:'done'}),
    t5:taskOf('t5','Paused one',{status:'todo',paused:true})};
  const panel=mk('article',undefined,'panel');panel.id='board-panel';
  const list=mk('div',undefined,'board-list');list.id='board-list-todo';panel.append(list);
  doc.body.append(panel);
  const sent=[],state={wide:opts.wide!==false,mediaListeners:[]};
  const env={el:mk,$:id=>doc.getElementById(id),document:doc,Date,setTimeout,clearTimeout,Promise,Map,Set,String,Math,JSON,Object,Array,
    localStorage:{getItem:()=>null,setItem(){}},innerWidth:state.wide?1440:900,currentView:'board',
    matchMedia:q=>({get matches(){return /1280/.test(q)?state.wide:false},addEventListener(_,fn){state.mediaListeners.push(fn)}}),
    pill:t=>mk('span',t,'pill'),timeEl:()=>mk('time'),icon:()=>mk('svg'),anim:()=>null,run:f=>async e=>f(e),busyHandler:(_,fn)=>fn,
    Option:function(t){return mk('option',t)},notice(){},confirm:()=>true,prompt:()=>'',workLogTask(){},portalMay:()=>true,
    openDialog:d=>{if(d.open)return;d._closing=false;d.showModal()},shut:d=>{if(!d.open||d._closing)return;d.close()},
    api:async(op,args)=>{
      if(op==='board_task_get')return full[args.id];
      if(op==='board_task_reply'){sent.push(args);return {queued:true}}
      if(op==='board_previews')return [];
      return {};
    }};
  env.window=env;
  vm.createContext(env);
  const src=read('board');
  vm.runInContext(src.slice(0,src.indexOf('/* ---- skip review')),env);
  // The board's own redraw, as boardRefresh does it: every card is a new element.
  const draw=()=>{list.replaceChildren(...Object.values(full).map(t=>env.boardCard(t)))};
  vm.runInContext('boardTasks=new Map()',env);
  env.fill=()=>{for(const t of Object.values(full))vm.runInContext('boardTasks',env).set(t.id,t)};env.fill();
  env.boardRefresh=async()=>{env.redraws=(env.redraws||0)+1;draw()};
  env.view=name=>{env.currentView=name;vm.runInContext('currentView='+JSON.stringify(name),env)};
  vm.runInContext(read('board-views'),env);
  if(withPanel)vm.runInContext(read('task-panel'),env);
  draw();
  const card=id=>walk(list).find(x=>x.classList.contains('board-card')&&x.dataset.id===id);
  const dialog=()=>nodes['board-task-dialog'];
  const labels=()=>walk(nodes['board-task-actions']).filter(x=>x.tag==='button').map(b=>b.textContent);
  return {...P,env,full,sent,state,panel,list,card,dialog,labels,draw};
}
const flush=()=>new Promise(r=>setTimeout(r,0));

(async()=>{
  /* ---- pure parts ---- */
  const B=board(true),{env}=B;
  assert.equal(env.tpMode(true,true,false),'docked');
  assert.equal(env.tpMode(false,true,false),'modal','a narrower window: the pop-up');
  assert.equal(env.tpMode(true,false,false),'modal','from another page: the pop-up');
  assert.equal(env.tpMode(true,true,true),'modal','over another pop-up: a pop-up');
  const plan=ls=>env.tpFooterPlan(ls.map(l=>typeof l==='string'?{label:l,primary:false}:{label:l[0],primary:true}));
  B.same(plan(['Check again',['Move to review'],'Restart with current settings','Pause','Ask before it runs',"Don't use tools",'Mark done','Cancel task','Previous','Next','Close']),
    {nav:['Previous','Next'],main:'Move to review',shown:['Pause','Mark done'],more:['Check again','Restart with current settings','Ask before it runs',"Don't use tools",'Cancel task'],close:'Close'});
  B.same(plan([['Move to review'],['Restart with current settings'],'Pause','Mark done','Cancel task','Close']).main,'Restart with current settings','new settings wait: restarting is the next step');
  B.same(plan(['Check again',['Approve'],['Approve tools'],'Edit tools','Decline tools','Pause','Mark done','Cancel task','Close']),
    {nav:[],main:'Approve',shown:['Approve tools','Decline tools'],more:['Check again','Edit tools','Pause','Mark done','Cancel task'],close:'Close'});
  B.same(plan(['Back to To do','Remove','Close']),{nav:[],main:'',shown:['Back to To do','Remove'],more:[],close:'Close'},'few buttons: no menu');
  B.same(plan(['Check again','Resume','Ask before it runs','Mark done','Cancel task','Close']).main,'Resume','a paused task: Resume');
  B.same(plan(['Check again','Pause','Ask before it runs','Mark done','Close']),{nav:[],main:'',shown:['Check again','Pause','Ask before it runs','Mark done'],more:[],close:'Close'},'a menu of one is not made');
  B.same(plan([['Something new'],'A','B','C','D','Close']),{nav:[],main:'Something new',shown:['A','B'],more:['C','D'],close:'Close'},'buttons it does not know are kept');
  for(const ls of [['Check again',['Approve'],['Approve tools'],'Edit tools','Decline tools','Pause','Mark done','Cancel task','Previous','Next','Close'],['Close'],[]]){
    const p=plan(ls),all=[...p.nav,p.main,...p.shown,...p.more,p.close].filter(Boolean),want=ls.map(l=>typeof l==='string'?l:l[0]);
    B.same([...all].sort(),[...want].sort(),'every button comes back once');
  }
  B.same(env.tpMenuKey('ArrowDown',3,0),{to:1});B.same(env.tpMenuKey('ArrowDown',3,2),{to:0});B.same(env.tpMenuKey('ArrowUp',3,0),{to:2});
  B.same(env.tpMenuKey('ArrowUp',3,-1),{to:2});B.same(env.tpMenuKey('Home',3,2),{to:0});B.same(env.tpMenuKey('End',3,0),{to:2});
  B.same(env.tpMenuKey('Escape',3,1),{close:true,focus:true});B.same(env.tpMenuKey('Tab',3,1),{close:true,focus:false});
  assert.equal(env.tpMenuKey('a',3,1),null);assert.equal(env.tpMenuKey('ArrowDown',0,-1),null);

  /* ---- a wide window, the Board showing: beside the board ---- */
  B.card('t1').focus();
  await B.card('t1').onclick();
  const d=B.dialog();
  assert(d.open&&!d.modal,'open, and not modal: the board stays usable');
  assert.equal(d.shows,1);assert.equal(d.modals,0);
  assert(d.classList.contains('tp-docked')&&B.doc.body.classList.contains('tp-open'),'the page makes room for it');
  assert.equal(d.attrs.role,'complementary');assert.equal(d.attrs['aria-label'],'Task details');assert.equal(d.attrs['aria-labelledby'],undefined);
  assert.equal(B.doc.activeElement,B.nodes['board-task-title'],'focus moved into the panel, to its title');
  assert.equal(B.nodes['board-task-title'].attrs.tabindex,'-1');
  assert(B.card('t1').classList.contains('board-card-open')&&B.card('t1').attrs['aria-current']==='true','its card is marked');
  assert(B.walk(d).some(x=>x.classList.contains('tp-x')&&x.attrs['aria-label']==='Close task details'),'a Close button at the top');
  // The footer: nothing dropped, nothing renamed (the same task in a page without the panel script gives the same buttons).
  const plain=board(false);await plain.card('t1').onclick();
  const before=plain.labels(),acts=B.nodes['board-task-actions'];
  assert(before.length>=9,'the plain footer is long: '+before.join(', '));
  B.same(B.labels().filter(l=>l!=='More').sort(),[...before].sort(),'every action is still there under its own name');
  const top=acts.children.map(c=>c.tag==='button'?c.textContent:'[More]');
  B.same(top,['Previous','Next','Pause','Mark done','[More]','Move to review','Close']);
  assert.equal(B.walk(acts).filter(x=>x.tag==='button'&&x.classList.contains('primary')).length,1,'one main button');
  assert(acts.children[5].classList.contains('primary'));
  assert(acts.children[1].classList.contains('tp-nav-end'));
  // More is a menu button.
  const more=B.nodes['board-task-more'],menu=B.nodes['board-task-more-menu'];
  assert.equal(more.attrs['aria-haspopup'],'menu');assert.equal(more.attrs['aria-expanded'],'false');assert.equal(more.attrs['aria-controls'],'board-task-more-menu');
  assert.equal(menu.attrs.role,'menu');assert(menu.hidden);
  assert(menu.children.every(i=>i.attrs.role==='menuitem'&&i.attrs.tabindex==='-1'));
  B.same(menu.children.map(i=>i.textContent),['Check again','Restart with current settings','Ask before it runs',"Don't use tools",'Cancel task']);
  const key=(node,k)=>{const e={key:k,defaultPrevented:false,preventDefault(){e.defaultPrevented=true},stopPropagation(){e.stopped=true}};node.onkeydown(e);return e};
  more.onclick();
  assert(!menu.hidden&&more.attrs['aria-expanded']==='true');assert.equal(B.doc.activeElement,menu.children[0],'opens on its first item');
  key(menu,'ArrowDown');assert.equal(B.doc.activeElement,menu.children[1]);
  key(menu,'ArrowUp');key(menu,'ArrowUp');assert.equal(B.doc.activeElement,menu.children[4],'wraps to the last');
  key(menu,'Home');assert.equal(B.doc.activeElement,menu.children[0]);
  key(menu,'End');assert.equal(B.doc.activeElement,menu.children[4]);
  const esc=key(menu,'Escape');
  assert(menu.hidden&&more.attrs['aria-expanded']==='false'&&esc.defaultPrevented&&esc.stopped,'Escape closes the menu only');
  assert.equal(B.doc.activeElement,more,'and focus is back on More');
  assert(d.open,'the task stayed open');
  assert(B.fire('cancel',{target:d}).defaultPrevented,'a pop-up under the menu would not have closed either');
  key(more,'ArrowUp');assert(!menu.hidden);assert.equal(B.doc.activeElement,menu.children[4],'Arrow up on More opens on the last item');
  B.fire('click',{target:B.panel});assert(menu.hidden,'a press outside closes it');
  key(more,'ArrowDown');assert.equal(B.doc.activeElement,menu.children[0]);
  key(menu,'Tab');assert(menu.hidden,'Tab leaves and closes it');

  /* ---- another card swaps the panel ---- */
  B.card('t2').focus();
  await B.card('t2').onclick();
  assert(d.open&&d.shows===1&&d.closes===0,'the same panel, not closed and opened again');
  assert.equal(B.nodes['board-task-title'].textContent,'Rework the layout');
  assert(B.card('t2').classList.contains('board-card-open')&&!B.card('t1').classList.contains('board-card-open')&&B.card('t1').attrs['aria-current']===undefined);
  assert.equal(B.doc.activeElement,B.nodes['board-task-title'],'focus follows into the panel');
  B.same(acts.children.map(c=>c.tag==='button'?c.textContent:'[More]').slice(-2),['Review again','Close']);
  assert(acts.children[acts.children.length-2].classList.contains('primary'),'the main button for a task that waits on you');

  /* ---- the board redraws: the panel, its place and a reply being written stay ---- */
  const body=B.nodes['board-task-body'],replace=body.replaceChildren;
  body.replaceChildren=(...xs)=>{replace(...xs);body.scrollTop=0};   // a browser loses the place when the content is replaced
  let box=B.nodes['board-reply-text'];
  box.value='Half a reply';B.fire('input',{target:box});
  body.scrollTop=140;box.focus();
  const oldCard=B.card('t2');
  await env.boardRefresh();
  assert(env.redraws>=1&&B.card('t2')!==oldCard,'the cards are new elements');
  assert(d.open&&B.nodes['board-reply-text']===box&&box.value==='Half a reply'&&body.scrollTop===140,'nothing in the panel moved');
  assert.equal(B.doc.activeElement,box,'the reply box kept focus');
  assert(B.card('t2').classList.contains('board-card-open')&&B.card('t2').attrs['aria-current']==='true','the new card is marked');
  // The same task drawn again (Check again): the reply and the place come back.
  // Check again is under More for this task: pressing it there runs it, closes the menu and leaves focus on More.
  const more2=B.nodes['board-task-more'],menu2=B.nodes['board-task-more-menu'],again=menu2.children.find(x=>x.textContent==='Check again');
  more2.onclick();again.focus();
  const going=again.onclick();menu2.onclick({target:again});
  assert(menu2.hidden&&B.doc.activeElement===more2,'the menu closed behind the press');
  await going;
  box=B.nodes['board-reply-text'];
  assert.equal(box.value,'Half a reply','the reply being written is put back');
  assert.equal(body.scrollTop,140,'and the place');
  assert(B.doc.activeElement===B.nodes['board-task-more']&&B.doc.activeElement!==more2,'focus is on the same button in the new drawing');
  // Another task and back: each keeps its own.
  await B.card('t1').onclick();
  assert.equal(B.nodes['board-reply-text'].value,'');assert.equal(body.scrollTop,0,'another task starts at its top');
  await B.card('t2').onclick();
  assert.equal(B.nodes['board-reply-text'].value,'Half a reply');
  // Sent: it is no longer kept.
  const send=B.walk(body).find(x=>x.tag==='button'&&/^Send /.test(x.textContent));
  await send.onclick();
  B.same(B.sent.map(s=>s.message),['Half a reply']);
  assert.equal(B.nodes['board-reply-text'].value,'','a sent reply does not come back');

  /* ---- closing: Escape, focus back to the task's card (the one the board drew last) ---- */
  B.nodes['board-task-title'].focus();
  const escape=B.fire('keydown',{key:'Escape',target:B.nodes['board-task-title']});
  assert(escape.defaultPrevented&&!d.open,'Escape closes the panel');
  assert.equal(B.doc.activeElement,B.card('t2'),'focus is back on the card of the task that was showing');
  assert(!d.classList.contains('tp-docked')&&!B.doc.body.classList.contains('tp-open'),'the page has its width back');
  assert(!B.card('t2').classList.contains('board-card-open')&&B.card('t2').attrs['aria-current']===undefined);
  // The X at the top and Close in the footer close it too.
  await B.card('t4').onclick();assert(d.open&&!d.modal);
  B.same(B.labels(),['Previous','Next','Back to To do','Remove','Close'],'a short footer has no More');
  B.walk(d).find(x=>x.classList.contains('tp-x')).onclick();
  assert(!d.open);assert.equal(B.doc.activeElement,B.card('t4'));
  await B.card('t5').onclick();
  assert(B.walk(acts).find(x=>x.textContent==='Resume').classList.contains('primary'),'a paused task: Resume is the main button');
  B.walk(acts).find(x=>x.textContent==='Close').onclick();
  assert(!d.open);
  // Escape while typing elsewhere on the board, or when something else took the key, leaves the panel open.
  await B.card('t1').onclick();
  const search=B.mk('input');search.tagName='INPUT';B.panel.append(search);
  assert(!B.fire('keydown',{key:'Escape',target:search}).defaultPrevented&&d.open);
  assert(d.open&&(B.fire('keydown',{key:'Escape',target:B.panel,defaultPrevented:true}),d.open));
  // Focus left the panel for the board: closing does not pull it back.
  B.card('t3').focus();
  B.fire('keydown',{key:'Escape',target:B.card('t3')});
  assert(!d.open);assert.equal(B.doc.activeElement,B.card('t3'),'focus stays where the person put it');

  /* ---- leaving the Board closes the panel ---- */
  await B.card('t1').onclick();assert(d.open);
  env.view('home');
  assert(!d.open&&!B.doc.body.classList.contains('tp-open'),'closed with the page');
  assert.notEqual(B.doc.activeElement,B.card('t1'),'and focus is not sent to a card that is no longer showing');
  env.view('board');

  /* ---- resizing across the width: the same task, the other way, without a real close ---- */
  await B.card('t2').onclick();assert(d.open&&!d.modal);
  B.state.wide=false;for(const fn of B.state.mediaListeners)fn();
  assert(d.open&&d.modal&&!d.classList.contains('tp-docked')&&!B.doc.body.classList.contains('tp-open'),'now a pop-up');
  assert.equal(d.attrs.role,undefined);assert.equal(d.attrs['aria-labelledby'],'board-task-title');
  assert.equal(B.nodes['board-task-title'].textContent,'Rework the layout','still the same task');
  assert(B.card('t2').classList.contains('board-card-open'),'it was not treated as closed');
  B.state.wide=true;for(const fn of B.state.mediaListeners)fn();
  assert(d.open&&!d.modal&&d.classList.contains('tp-docked'),'and a panel again');
  env.shut(d);

  /* ---- a narrower window: the pop-up it always was ---- */
  const N=board(true,{wide:false});
  N.card('t1').focus();
  await N.card('t1').onclick();
  const nd=N.dialog();
  assert(nd.open&&nd.modal&&nd.modals===1&&nd.shows===0,'a modal pop-up');
  assert(!nd.classList.contains('tp-docked')&&!N.doc.body.classList.contains('tp-open'));
  assert.equal(nd.attrs.role,undefined);assert.equal(nd.attrs['aria-labelledby'],'board-task-title');
  assert(N.nodes['board-task-more'],'with the same footer');
  assert(!N.fire('keydown',{key:'Escape',target:nd}).defaultPrevented,'Escape is the browser\'s own there');
  N.env.shut(nd);
  assert.equal(N.doc.activeElement,N.card('t1'),'focus back on the card');
  // Wide, but opened from another page, or over another pop-up: a pop-up too.
  const H=board(true);H.env.view('home');
  await H.env.boardOpen('t1');assert(H.dialog().modal,'from another page');
  const O=board(true),other=O.mk('dialog');O.doc.body.append(other);other.showModal();
  await O.env.boardOpen('t1');assert(O.dialog().modal,'over another pop-up');

  /* ---- the rail ---- */
  const store={},R=build(),html=R.doc.documentElement;
  html.dataset={};
  const side=R.mk('aside');side.id='sidebar';const foot=R.mk('div',undefined,'aside-bottom');side.append(foot);R.doc.body.append(side);
  let moved=0,rw=900;
  const renv={el:R.mk,$:id=>R.doc.getElementById(id),document:R.doc,innerHeight:800,String,Math,
    localStorage:{getItem:k=>k in store?store[k]:null,setItem(k,v){store[k]=String(v)},removeItem(k){delete store[k]}},
    matchMedia:()=>({get matches(){return rw>=761&&rw<=1100}}),moveNavIndicator(){moved++}};
  renv.window={railNoStart:true};
  R.doc.querySelector=sel=>sel==='.aside-bottom'?foot:null;
  vm.createContext(renv);vm.runInContext(read('rail'),renv);
  assert(renv.railWanted(800,false)&&renv.railWanted(761,false)&&renv.railWanted(1100,false),'icons from 761 to 1100 px');
  assert(!renv.railWanted(760,false)&&!renv.railWanted(1101,false)&&!renv.railWanted(900,true),'not on a phone, a desktop, or when pinned open');
  const brand=R.mk('a',undefined,'brand'),mark=R.mk('span','','mark'),name=R.mk('span','Lab Hub');name.id='hub-name';brand.append(mark,name);
  assert.equal(renv.railLabel(brand),'Lab Hub','the hub\'s name, beside its mark');
  const nav=R.mk('button',undefined,'nav');nav.append(R.mk('svg'),R.mk('span','Connect devices'));
  assert.equal(renv.railLabel(nav),'Connect devices');
  const jump=R.mk('button',undefined,'cmdk-open');jump.append(R.mk('span','Jump to…'),R.mk('kbd','Ctrl K'));
  assert.equal(renv.railLabel(jump),'Jump to…','without the key hint');
  const custom=R.mk('button','Navigation');custom.setAttribute('aria-label','Customize navigation');
  assert.equal(renv.railLabel(custom),'Customize navigation');
  assert.equal(renv.railLabel(R.mk('button','More (3)')),'More (3)');
  renv.railPin();renv.railPin();
  const pin=R.nodes['rail-pin'];
  assert(pin&&foot.children.filter(c=>c===pin).length===1,'one button at the foot of the sidebar');
  renv.railApply();
  assert.equal(pin.children[0].textContent,'Keep the menu open');assert(renv.railOn(),'the rail shows at 900 px');
  pin.onclick();
  assert.equal(store['aihub-sidebar'],'full');assert.equal(html.dataset.sidebar,'full');assert.equal(pin.children[0].textContent,'Show icons only');
  assert(!renv.railOn()&&moved===1,'the full sidebar is back and the current page\'s mark was moved');
  pin.onclick();
  assert(!('aihub-sidebar' in store)&&html.dataset.sidebar===undefined&&renv.railOn(),'and icons again');
  // The label shows beside the rail for the entry, hidden from a screen reader (the entry has its words already); not at desktop width.
  side.append(nav);renv.railShow(nav);
  const tip=R.nodes['rail-tip'];
  assert(tip&&!tip.hidden&&tip.textContent==='Connect devices'&&tip.attrs['aria-hidden']==='true');
  renv.railHide();assert(tip.hidden);
  nav.setAttribute('aria-expanded','true');renv.railShow(nav);assert(tip.hidden,'no label over a menu it opened');
  nav.removeAttribute('aria-expanded');rw=1400;renv.railShow(nav);assert(tip.hidden,'no label beside the full sidebar');
  // Started the way the page starts it: the pin is there, a saved choice is applied, and a choice from another device is picked up.
  const S=build(),shtml=S.doc.documentElement,sstore={'aihub-sidebar':'full'},won={};
  shtml.dataset={};
  const sside=S.mk('aside');sside.id='sidebar';const sfoot=S.mk('div',undefined,'aside-bottom');sside.append(sfoot);S.doc.body.append(sside);
  S.doc.querySelector=sel=>sel==='.aside-bottom'?sfoot:null;
  const senv={el:S.mk,$:id=>S.doc.getElementById(id),document:S.doc,innerHeight:800,String,Math,
    localStorage:{getItem:k=>k in sstore?sstore[k]:null,setItem(k,v){sstore[k]=String(v)},removeItem(k){delete sstore[k]}},
    matchMedia:()=>({matches:true,addEventListener(){}}),moveNavIndicator(){}};
  senv.window={addEventListener(type,fn){won[type]=fn}};
  vm.createContext(senv);vm.runInContext(read('rail'),senv);
  assert(S.nodes['rail-pin']&&shtml.dataset.sidebar==='full'&&S.nodes['rail-pin'].children[0].textContent==='Show icons only','a saved choice is applied at the start');
  delete sstore['aihub-sidebar'];won['aihub-prefs']();
  assert(shtml.dataset.sidebar===undefined&&S.nodes['rail-pin'].children[0].textContent==='Keep the menu open','a choice made on another device arrives');
  S.fire('click',{target:S.doc.body});S.fire('keydown',{key:'Escape',target:S.doc.body});
  // The choice follows the account and is applied before the page is drawn.
  assert(/'aihub-sidebar'/.test(read('prefs-sync')),'the choice is synced');
  const boot={documentElement:{dataset:{}}};
  vm.runInNewContext(read('theme-boot'),{document:boot,matchMedia:()=>({matches:false,addEventListener(){}}),localStorage:{getItem:k=>k==='aihub-sidebar'?'full':null}});
  assert.equal(boot.documentElement.dataset.sidebar,'full');
  const boot2={documentElement:{dataset:{}}};
  vm.runInNewContext(read('theme-boot'),{document:boot2,matchMedia:()=>({matches:false,addEventListener(){}}),localStorage:{getItem:()=>null}});
  assert.equal(boot2.documentElement.dataset.sidebar,undefined);

  /* ---- the style sheet: labels are clipped, not removed; the panel makes room ---- */
  const css=fs.readFileSync(__dirname+'/../static/style.css','utf8'),at=css.indexOf('/* ---- Tablet layout and the task panel (hub 1.213.0) ---- */');
  assert(at>0,'the block is in style.css');
  const block=css.slice(at);
  assert(block.includes('@media (min-width:761px) and (max-width:1100px){'));
  for(const sel of [':root:not([data-sidebar=full]) .nav>span{',':root:not([data-sidebar=full]) #hub-name{']){
    const rule=block.slice(block.indexOf(sel),block.indexOf('}',block.indexOf(sel)));
    assert(block.includes(sel)&&/clip-path:inset\(50%\)/.test(rule)&&!/display:none|visibility:hidden/.test(rule),sel+' keeps its words for a screen reader');
  }
  assert(block.includes(':root:not([data-sidebar=full]) #settings-menu{position:fixed;'),'the Settings menu opens beside the rail');
  assert(block.includes('body.tp-open main{margin-right:var(--tp-w)}'),'the board makes room for the panel');
  assert(block.includes('#board-task-dialog.tp-docked[open]{position:fixed;'));
  assert(!/#[0-9a-f]{3,8}\b/i.test(block.replace(/url\("[^"]*"\)/g,'')),'no colours of its own');
  console.log('Tablet layout: the task opens beside the board or as a pop-up by width, swaps, closes and returns focus; the footer keeps every action behind one main button and More; the rail keeps its words and its pin');
})().catch(e=>{console.error(e);process.exitCode=1});
