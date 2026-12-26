/* Widgets (hub 1.92.0; hubstore/widgets.py, docs/widgets.md): a section of panels at the top of Projects and Status in the portal, and of a
   person's own page, that each person arranges for themselves, with widgets they build.

   - The section holds the page's built-in panels (Right now, Approvals and Agents now on Projects; Checks on Status; Your usage and Waiting
     for your yes on a person's own page) and the widgets placed there. Customize (under the section) reorders it, makes a widget small or
     wide, takes a built-in panel off or puts it back, adds a widget and resets the page. Every change is saved at once, for this person only.
   - Build a widget: live data (a read the hub already offers, with a few filters, shown as a number, list, bars, table, text or a chart), a
     list of links (https only) or a note. 1.97.0: a data widget keeps only the rows where a column has a value (Only rows where), and a chart
     counts the rows (or adds up their numbers) by day or by a column, as bars, a line over days or a donut.
   - 1.97.0: Right now's four tiles each come off on their own (Customize, the chips under Right now); AIHubWidgets.hidden(id) says which,
     and AIHubWidgets.watch(fn) tells a panel when the layout changed, so it draws again. The browser reads a widget's data with the viewer's own rights when it shows, so a widget never shows anyone
     more than they could read anyway; one they may not read says why instead.
   - On a hub for more than one person, the hub's owners also get For everyone: whether people build widgets, what people may build on on
     their own page, the layout people start with (for everyone or a group), locks (a locked widget stays on everyone's page) and sharing.
   - 1.236.0: Arrange (beside Customize) lets the person drag widgets anywhere on a page of twelve columns and resize them, with a mouse, a
     finger or the keys (static/js/widgets-arrange.js; the sums are in widget-grid.js). An arranged page keeps a place for each widget.
   - 1.285.0: Home is always such a page, and everything on it is a widget: its own panels (home.js hands them over with AIHubWidgets.panels()),
     the built-in ones above and the ones people build. Add widget opens the picker: every built-in one with a line on what it shows, yours, shared
     ones and ready-made ones. Home starts with a few; someone whose Home was arranged before gets that arrangement offered back.
   - 1.240.0: a row, a number, a bar or a part of a chart opens what is behind it (static/js/widgets-open.js says where; a reader gives each row
     its go). The builder starts from ready-made widgets the hub offers (state.ready: ordinary specs). A number may have limits, a widget may be
     copied beside itself, and cost and tokens are a source.
   - 1.244.0: pages a person makes (ids d_...) and the section on a project's Overview (page project) are pages like the others here; the tabs, New
     page and Page options are static/js/widget-pages.js. Only the open page is drawn. A widget's project may be "@this", the project it is on.
   - The panels that were already on these pages place themselves through window.AIHubWidgets.place(id, box) and skip their reads while a
     person has taken them off (AIHubWidgets.off(id)). A page without this script, or a hub that refuses the read, keeps them as they were.
   - Both looks and a person's own page load this script. Everything people wrote is set as text, never as HTML, and links open with
     rel=noopener. Every name it adds is under window.AIHubWidgets. */
(function(){
'use strict';
const ME=document.body.classList.contains('me-page');
const OP=ME?{get:'me_widgets_get',save:'me_widget_save',del:'me_widget_delete',set:'me_widget_layout_set',reset:'me_widget_layout_reset'}
  :{get:'widgets_get',save:'widget_save',del:'widget_delete',set:'widget_layout_set',reset:'widget_layout_reset'};
const ALL_BUILT_IN={projects:['right-now','approvals','agents-now'],status:['checks'],project:[],me:['me-usage','me-approvals']};
const BUILT_IN=ME?{me:ALL_BUILT_IN.me}:{projects:ALL_BUILT_IN.projects,status:ALL_BUILT_IN.status,project:[]};
const BUILT_IN_NAMES={'right-now':'Right now',approvals:'Approvals','agents-now':'Agents now',checks:'Checks','me-usage':'Their usage','me-approvals':'Waiting for their yes'};
const STATIC_BOX=ME?{'me-usage':'me-usage-panel','me-approvals':'me-approvals-panel'}:{};   // panels written in the page itself
const NAMES={projects:'Home',status:'Status',project:'Overview',me:'Your page'};   // and each page someone made, by its id (widget-pages.js)
const THIS='@this';   // 1.244.0: a widget's project when it is the one whose Overview it is on
const REFRESH=[[0,'Never'],[30,'Every 30 seconds'],[60,'Every minute'],[300,'Every 5 minutes'],[900,'Every 15 minutes'],[3600,'Every hour']];
const DISPLAY_NAMES={number:'A number',list:'A list',bars:'Bars per day',table:'A table',text:'Text',chart:'A chart'};
const CHART_NAMES={bars:'Bars',line:'A line over days',donut:'A donut'};
const HOW_NAMES={has:'contains',is:'is',not:'is not',lacks:'does not contain'};
const DAYS_SHOWN=14,WIDE_READ=200,COUNT_READ=500;   // the most entries of the audit trail one read gives
const MEASURE_NAMES={cost:'Cost',tokens:'Tokens'};
const LIMIT_WORDS={ok:['✓','Fine'],warn:['▲','Warning'],bad:['✕','Bad'],unknown:['?','Not known']},NO_AMOUNT=new Set(['when','cost','tokens']);
const CACHE_FOR=25000,STALE_AFTER=60000,ONLINE_FOR=600;
const SVG='http://www.w3.org/2000/svg';
const arranger=window.AIHubArrange&&window.AIHubGrid?window.AIHubArrange({h,btn,say,field,choose,NAMES,area,slot,titleOf,idsOf,itemsOf,modeOf,placeOf,sizeOf,layOut,blend,keep,isFree,
  layout:page=>state&&state.layouts[page],widgetOf,defaultOf,known:(page,id)=>!!(ownOf(page,id)||widgetOf(id)),locked:(page,id)=>!!((ownOf(page,id)||widgetOf(id)||{}).locked),
  show(page,lay){state.layouts[page]=lay;paint()},drawn(){const got=parked;parked=null;if(got)take(got);else if(later)paint()},reset:page=>keep(page,null),
  ready:()=>state?Promise.resolve(state):load(true),frame,customize:page=>openPicker(page),edit:(page,w)=>openBuilder(page,w),mayCopy,copy:copyWidget}):null;   // static/js/widgets-arrange.js
const opens=window.AIHubOpens?window.AIHubOpens({h,btn,say,frame,ME,off,resting:()=>!!(arranger&&arranger.arranging()),close(){if(dialog&&dialog.open)dialog.close()}}):null;   // static/js/widgets-open.js
const pageKit=window.AIHubWidgetPages?window.AIHubWidgetPages({h,btn,say,field,choose,frame,call,ME,NAMES,names,area,take,deleted,close(){if(dialog&&dialog.open)dialog.close()},state:()=>state,ready:()=>state?Promise.resolve(state):load(true),draw:page=>{if(state&&state.layouts[page]){arrange(page);tick(true)}},
  build:page=>openReady(page),customize:page=>openPicker(page),arranging:()=>!!(arranger&&arranger.arranging()),arrangeStop(){const p=arranger&&arranger.arranging();if(p)arranger.start(p)}}):null;   // static/js/widget-pages.js
let state=null,loading=null,projectNames=null,hubPick={who:'',page:''},listN=0;
const watchers=[];
const areas={},cards=new Map(),cache=new Map();   // cards: page+' '+id, so one widget may sit on two pages

/* ---- small helpers of its own (the portal and a person's page have different globals) ---- */
function h(tag,text,cls){const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=String(text);if(cls)n.className=cls;return n}
function btn(text,cls,fn){const b=h('button',text,'sm'+(cls?' '+cls:''));b.type='button';if(fn)b.onclick=async e=>{e.preventDefault();const had=document.activeElement===b;b.disabled=true;try{await fn()}catch(x){say(x.message,true)}finally{b.disabled=false;if(had&&b.isConnected&&(!document.activeElement||document.activeElement===document.body))b.focus({preventScroll:true})}};return b}   // 1.258.1: resting for a moment does not lose the keyboard
function say(text,bad){if(typeof notice==='function')notice(text,bad);else if(bad)console.warn('[widgets]',text)}
function call(op,args){return api(op,args||{})}
/* 1.214.0: 'Deleted "title".' with Undo for ten seconds (hubstore/undo.py). The portal shows it with its shared message helper
   (static/js/undo.js). A person's own page has no such helper, so the message is built here, in its message area. */
function deleted(title,got,then,says){
  const text=says||'Deleted "'+title+'".',token=got&&typeof got.undo==='string'?got.undo:'';
  const back=async()=>{take(await call(OP.get));if(then)then()};
  if(!token){say(text);return}
  if(!ME&&typeof undoOffer==='function'){undoOffer(text,got,back);return}
  const host=$('me-notice')||(typeof noticeBox==='function'?noticeBox():$('notice'));if(!host){say(text);return}
  const t=h('div',undefined,'toast has-action');t.setAttribute('role','status');
  const undo=h('button','Undo','toast-action');undo.type='button';
  let timer=0;const arm=()=>{clearTimeout(timer);timer=setTimeout(()=>t.remove(),10000)};
  undo.onclick=async()=>{
    clearTimeout(timer);t.remove();
    try{await call(ME?'me_undo_restore':'undo_restore',{id:token});await back();say('Brought back "'+title+'".')}catch(x){say(x.message,true)}
  };
  t.addEventListener('focusin',()=>clearTimeout(timer));t.addEventListener('focusout',arm);
  t.onmouseenter=()=>clearTimeout(timer);t.onmouseleave=arm;
  t.append(h('span',text,'toast-text'),undo);host.append(t);arm();
}
function ago(t){
  if(typeof fmtWhen==='function')return fmtWhen(t,{never:'never'});   // hub 1.217.0: static/js/display.js formats, with the person's choices
  if(!t)return 'never';const s=Math.max(0,Date.now()/1000-t);
  if(s<60)return 'just now';if(s<3600)return Math.round(s/60)+' min ago';if(s<86400)return Math.round(s/3600)+' h ago';return Math.round(s/86400)+' d ago';
}
function plural(n,one,many){return n+' '+(n===1?one:(many||one+'s'))}
function shown(page){const v=document.body.dataset.view;if(pageKit&&pageKit.made(page))return page===pageKit.open()&&(ME||v==='home');if(pageKit&&pageKit.open()&&page===(ME?'me':'projects'))return false;return ME||v===page||page==='projects'&&v==='home'||page==='project'&&v==='detail'}   // 1.236.0: Home holds the 'projects' section, so its widgets are read again there too
function field(label,input,note){const l=h('label',label,'widget-field');l.append(input);if(note)l.append(h('small',note,'muted'));return l}
function choose(options,value){const s=h('select');for(const [v,t] of options){const o=h('option',t);o.value=v;s.append(o)}s.value=value;return s}
function safeUrl(u){try{const p=new URL(u);return p.protocol==='https:'&&p.hostname?p.href:''}catch(e){return ''}}

/* ---- the section on each page ---- */
function anchorFor(page){
  if(page==='projects'){const r=$('home-overview')||$('search-results');return r?['after',r]:null}
  if(page==='status'){const g=$('status-grid');return g?['after',g]:null}
  if(page==='me'){const a=$('me-allow-panel')||$('me-notice');return a?['after',a]:null}
  if(page==='project'){const p=$('pane-overview'),c=p&&p.querySelector('.columns');return c&&pageKit?['after',c]:null}
  if(pageKit&&pageKit.made(page)){const at=pageKit.host();return at?['append',at]:null}
  return null;
}
function area(page){
  if(areas[page])return areas[page];
  const at=anchorFor(page);if(!at)return null;
  const box=h('section',undefined,'widgets-area');box.id='widgets-'+page;box.dataset.page=page;box.setAttribute('aria-label',NAMES[page]+' widgets');
  const grid=h('div',undefined,'widgets-grid');
  const bar=h('div',undefined,'widgets-bar');bar.hidden=true;
  const add=h('button','Add widget','chip widgets-add');add.type='button';add.setAttribute('aria-haspopup','dialog');add.onclick=()=>openPicker(page);
  const move=h('button','Arrange','chip widgets-arrange');move.type='button';move.hidden=!arranger;
  move.title='Drag the widgets of '+NAMES[page]+' where you want them and resize them. Only you see your layout.';
  move.onclick=()=>arranger.start(page,move);
  const custom=h('button','Customize','chip widgets-customize');custom.type='button';custom.setAttribute('aria-haspopup','dialog');
  custom.title='Arrange '+NAMES[page]+': reorder, resize, take a panel off or add a widget. Only you see your layout.';
  custom.onclick=()=>openCustomize(page);
  bar.append(add,...(arranger?[move]:[]),custom);box.append(grid,bar);
  at[1][at[0]](box);
  const top=page==='projects'&&$('home-refresh');if(top)top.parentNode.append(bar);   // 1.285.0: Home's own buttons stand above its widgets
  return areas[page]={box,grid,bar,slots:new Map()};
}
function slot(page,id){
  const a=area(page);if(!a)return null;
  let s=a.slots.get(id);
  if(!s){
    s=h('div',undefined,'widget-slot');s.dataset.widgetId=id;a.slots.set(id,s);
    const builtIn=BUILT_IN[page]||[],at=builtIn.indexOf(id);
    if(at<0)a.grid.append(s);
    else{const after=[...a.grid.children].find(n=>{const i=builtIn.indexOf(n.dataset.widgetId);return i>at});after?after.before(s):a.grid.append(s)}
    if(at>=0&&!state)s.classList.add('is-wide');
    const lay=state&&state.layouts&&state.layouts[page];if(lay&&!lay.order.includes(id))s.dataset.widgetOff='';   // a panel that comes in later than the layout, and is not on the page
  }
  return s;
}
function pageOf(id){for(const [p,ids] of Object.entries(BUILT_IN))if(ids.includes(id))return p;
  if(state)for(const [p,l] of Object.entries(state.layouts||{}))if(l.order.includes(id))return p;return ''}
/* A built-in panel asks for its place. True: it is in the section (where it goes and whether it shows is the person's layout). */
function place(id,box){
  const page=pageOf(id);if(!page||!box)return false;
  const s=slot(page,id);if(!s)return false;
  if(box.parentNode!==s)s.append(box);
  if(arranger)arranger.dress(page);
  return true;
}
function off(id){
  if(!state)return false;
  const page=pageOf(id),l=(state.layouts||{})[page];if(l&&!l.order.includes(id))return true;   // 1.285.0: Home starts without some of them, and they read nothing
  return Object.values(state.layouts||{}).some(x=>x.removed.includes(id));
}
/* The parts of a built-in panel this person took off (Right now's tiles), [] when none or before the layout is known. */
function hidden(id){
  if(!state)return [];
  for(const l of Object.values(state.layouts||{}))if(l.hidden&&Array.isArray(l.hidden[id]))return l.hidden[id].slice();
  return [];
}
/* A panel asks to hear when the layout changes (taken off, put back, a part hidden): fn() runs after every new layout. */
function watch(fn){if(typeof fn==='function')watchers.push(fn)}

/* ---- arranging a page from the layout the hub sent ---- */
function widgetOf(id){return (state&&state.widgets||[]).find(w=>w.id===id)||null}
function defaultOf(page,id){return ((state&&state.defaults||{})[page]||[]).find(d=>d.id===id)||null}
/* One of Home's own panels, or any built-in widget of the page. */
function homeOf(page,id){return ((state&&state.home||{})[page]||[]).find(p=>p.id===id)||null}
function ownOf(page,id){return defaultOf(page,id)||homeOf(page,id)}
function titleOf(page,id){const d=ownOf(page,id);if(d)return d.title;const w=widgetOf(id);return w?w.spec.title:'A widget'}
function sizeOf(page,id,lay){return page===HOME?(placeOf(page,id).w>6?'wide':'small'):lay.size[id]||(defaultOf(page,id)?'wide':(widgetOf(id)||{spec:{}}).spec.size||'small')}
function arrange(page){
  const a=area(page),lay=state&&state.layouts&&state.layouts[page];if(!a||!lay)return;
  const free=isFree(page),ids=idsOf(page),keep=new Set(ids),want=[];
  for(const id of ids){
    const s=slot(page,id),own=ownOf(page,id);
    s.classList.toggle('is-wide',sizeOf(page,id,lay)==='wide');
    delete s.dataset.widgetOff;want.push(s);
    if(!own)card(page,id,s);
    else if(free&&parts[id]&&empty(s))content(s,parts[id]);   // put back: what it last showed, until Home reads again
  }
  for(const [id,s] of a.slots){
    if(keep.has(id))continue;
    if((BUILT_IN[page]||[]).includes(id)||homeOf(page,id)){s.dataset.widgetOff='';want.push(s)}
    else{s.remove();a.slots.delete(id);cards.delete(page+' '+id)}
  }
  inOrder(a.grid,want);
  a.grid.classList.toggle('is-free',free);
  if(free)layOut(page);else plain(a);
  a.bar.hidden=false;a.box.classList.add('is-ready');if(page===HOME)offerBack(page,a,lay);
  if(pageKit){pageKit.bar(page,a);pageKit.empty(page,a,lay)}
  if(arranger)arranger.dress(page);
}

/* ---- 1.236.0: an arranged page (widget-grid.js) ---- */
const Grid=window.AIHubGrid||null,ROW=4;   // the page's rows are 4 px, so a widget takes as many as it is tall
const HOME='projects';   // the page's id from when these panels stood on Projects
function isFree(page){const l=state&&state.layouts&&state.layouts[page];return !!(Grid&&l&&l.place&&(page===HOME&&l.v||Object.keys(l.place).length))}
/* The widgets on the page now, in order. */
function idsOf(page){return state.layouts[page].order.slice()}
/* Put the slots in this order, moving none that is right already: moving one takes the keyboard's focus and a list's scrolling away. */
function inOrder(grid,want){
  const now=[...grid.children].filter(n=>n.dataset&&n.dataset.widgetId);
  if(now.length===want.length&&now.every((n,i)=>n===want[i]))return;
  const had=document.activeElement;grid.append(...want);
  if(had&&had!==document.activeElement&&typeof grid.contains==='function'&&grid.contains(had))had.focus({preventScroll:true});
}
function plain(a){for(const s of a.slots.values())if(s.style){s.style.gridColumn=s.style.gridRow='';s.classList.remove('has-height')}a.grid.classList.remove('is-one')}
function empty(s){return ![...s.children].some(n=>!n.hidden&&!n.classList.contains('widget-frame')&&!n.classList.contains('widget-quiet'))}
function placeOf(page,id){
  const l=state.layouts[page],own=page===HOME&&ownOf(page,id);if(l.place[id])return l.place[id];
  if(own)return {x:own.x||0,w:own.w||Grid.COLS,h:0};
  return {w:(page===HOME?(l.size[id]||(widgetOf(id)||{spec:{}}).spec.size):sizeOf(page,id,l))==='wide'?Grid.COLS:page===HOME?6:4,h:0};
}
/* 1.285.0: a widget somebody put on Home always shows. One whose panel has nothing to show now (no approvals, no agents) says so in a line. */
let quietFrom=0;
function quiet(page){
  if(!quietFrom){quietFrom=Date.now()+4000;setTimeout(()=>{if(state&&area(HOME).grid.clientWidth&&!(arranger&&arranger.holding()))layOut(HOME)},4100)}   // the panels read first
  for(const id of idsOf(page)){
    const s=slot(page,id),was=[...s.children].find(n=>n.classList.contains('widget-quiet'));
    if(!empty(s)||Date.now()<quietFrom){if(was)was.remove();continue}
    if(was)continue;
    const box=h('article',undefined,'panel home-widget widget-quiet'),head=h('div',undefined,'home-head');head.append(h('h2',titleOf(page,id)));box.append(head,h('p','Nothing here right now.','muted home-none'));s.append(box);
  }
}
/* Home as someone had it before 1.285.0, offered back until they choose. */
function offerBack(page,a,lay){
  let n=a.back;if(!lay.earlier||arranger&&arranger.arranging()){if(n){n.remove();a.back=null}return}
  if(n)return;
  n=a.back=h('div',undefined,'home-earlier');
  const keepIt=l=>keep(page,Object.assign({},l,{earlier:null,forget:true}));
  n.append(h('span','Home now starts with fewer widgets. The rest are in Add widget, and yours from before is kept.'),
    btn('Bring mine back','',()=>keepIt(state.layouts[page].earlier)),btn('Keep this one','ghost',()=>keepIt(state.layouts[page])));
  a.grid.before(n);
}
/* The page as widget-grid.js wants it: each widget with its place and how tall it is now. */
function itemsOf(page){
  const a=area(page);
  return idsOf(page).map(id=>({id,place:placeOf(page,id),px:Math.ceil((slot(page,id).offsetHeight||0)/ROW)*ROW}));
}
function modeOf(page){return Grid.modeOf(area(page).grid.clientWidth||1200,page==='me'?640:undefined)}   // a person's own page is one narrow column of the screen
let watching=null;const due=new Set(),watched=new WeakSet();
function layOut(page){
  const a=area(page),mode=modeOf(page);
  a.grid.classList.toggle('is-one',mode==='one');if(page===HOME)quiet(page);
  for(const id of idsOf(page)){
    const s=slot(page,id),tall=placeOf(page,id).h,on=!!tall&&(!empty(s)||a.grid.classList.contains('is-arranging'));
    s.classList.toggle('has-height',on);if(on)s.style.setProperty('--wh',tall*Grid.STEP+'px');
    const c=Grid.cells(placeOf(page,id),mode);s.style.gridColumn=mode==='one'?'1 / -1':(c.x===null?'':c.x+1+' / ')+'span '+c.w;   // its width first: how tall it is depends on it
  }
  const items=itemsOf(page),{at}=Grid.pack(items,mode);
  for(const it of items){
    const s=slot(page,it.id),c=at[it.id],col=mode==='one'?'1 / -1':c.x+1+' / span '+c.w,row=c.top/ROW+1+' / span '+Math.max(1,it.px/ROW);
    if(s.style.gridColumn!==col)s.style.gridColumn=col;
    if(s.style.gridRow!==row)s.style.gridRow=row;
  }
  if(!watching&&typeof ResizeObserver==='function')watching=new ResizeObserver(list=>{for(const e of list){const p=e.target.closest('.widgets-area');if(p)due.add(p.dataset.page)}requestAnimationFrame(again)});
  if(watching)for(const n of [a.grid,...idsOf(page).map(id=>slot(page,id))])if(!watched.has(n)){watched.add(n);watching.observe(n)}
  return at;
}
function again(){for(const p of due)if(state&&isFree(p)&&area(p).grid.clientWidth&&!(arranger&&arranger.holding()))layOut(p);due.clear()}
/* Home's own panels, handed over by home.js: {id: the panel}. True: they are placed. */
function panels(page,map){
  if(!isFree(page)||!area(page))return false;
  const on=new Set(idsOf(page));parts=map;
  for(const p of (state.home||{})[page]||[]){
    if(on.has(p.id))content(slot(page,p.id),map[p.id]||null);
    else{const s=area(page).slots.get(p.id);if(s)content(s,null)}   // taken off
  }
  layOut(page);if(arranger)arranger.dress(page);
  return true;
}
/* What a slot shows. A widget with a height of its own scrolls inside, and Home draws its panels again every 15 seconds: where someone was reading stays. */
function content(s,node){
  let at=0;for(const n of [...s.children])if(!n.classList.contains('widget-frame')&&n!==node){at=at||n.scrollTop||0;n.remove()}
  if(node&&node.parentNode!==s){s.append(node);if(at)node.scrollTop=at}
}
/* A change made on the page itself shows at once. Saves go to the hub one at a time, so they arrive in the order they were made: a change made
   meanwhile waits, and only the newest one of a page is sent. lay null: the person's own layout is forgotten. */
let later=null,parked=null,parts={},going=null,saving='',kept={};const waiting=new Map();   // parked: an answer that came while someone held a widget; kept: each page as the hub last said it is
function keep(page,lay){
  if(lay){state.layouts[page]=Object.assign({},lay,{came:'yours'});paint()}
  waiting.set(page,lay);
  return going=going||send().finally(()=>{going=null});
}
async function send(){
  while(waiting.size){
    const [page,lay]=waiting.entries().next().value;waiting.delete(page);saving=page;
    try{const got=lay?await call(OP.set,{page,layout:sendable(lay)}):await call(OP.reset,{page});saving='';take(got)}
    catch(e){
      saving='';if(waiting.has(page))continue;   // a newer change is on its way and says so itself if it fails too
      say('Your layout was not saved: '+e.message,true);
      if(kept[page])take(Object.assign({},state,{layouts:Object.assign({},state.layouts,{[page]:JSON.parse(kept[page])})}));   // the page as the hub has it
      await load(true);
    }
  }
}
function sendable(lay){return Object.assign({order:lay.order,size:lay.size,removed:lay.removed,hidden:lay.hidden||{},place:lay.place||{}},lay.v?{v:lay.v}:{},lay.forget?{forget_earlier:true}:{})}
function placeStatic(){for(const [id,boxId] of Object.entries(STATIC_BOX)){const b=$(boxId);if(b)place(id,b)}}
async function load(fresh){
  if(loading&&!fresh)return loading;
  loading=(async()=>{
    try{take(await call(OP.get))}
    catch(e){for(const a of Object.values(areas))a.box.classList.add('is-ready');return state}   // an older hub, or one that refuses: the page stays as it was
    return state;
  })();
  return loading;
}
function paint(){
  if(!state)return;
  if(arranger&&arranger.holding()){later=true;return}   // someone holds a widget: drawn when they let go
  later=null;
  if(pageKit)pageKit.drawn();   // 1.244.0: names, tabs, and the page that is open
  for(const p of state.pages||[])if(p.id!=='project'||pageKit&&pageKit.project())arrange(p.id);
  for(const [key,c] of cards)if(!widgetOf(key.slice(c.page.length+1)))cards.delete(key);
  for(const fn of watchers){try{fn()}catch(e){console.warn('[widgets]',e)}}
}
function take(answer){
  if(!answer||!answer.layouts)return answer;
  if(arranger&&arranger.holding()){parked=answer;return answer}   // someone holds a widget: taken when they let go
  for(const [p,l] of Object.entries(answer.layouts)){
    if(state&&state.layouts[p]&&(waiting.has(p)||saving===p))answer.layouts[p]=state.layouts[p];   // changed here since: that change is on its way
    else kept[p]=JSON.stringify(l);
  }
  state=answer;paint();return answer;
}

/* ---- a built widget on the page ---- */
function card(page,id,s){
  const w=widgetOf(id);if(!w)return;
  let c=cards.get(page+' '+id);const project=page==='project'&&pageKit?pageKit.project():'';
  if(!c||c.updated!==w.updated||c.project!==project){
    const box=h('article',undefined,'panel widget-card');box.setAttribute('aria-label',w.spec.title);
    const head=h('div',undefined,'widget-head');head.append(h('h2',w.spec.title));
    if(w.plugin)head.append(h('span','from '+w.by,'muted widget-meta'));   // 1.100.0: a plugin's widget
    else if(!w.mine&&state.mode==='multi')head.append(h('span','shared by '+w.by,'muted widget-meta'));
    const body=h('div',undefined,'widget-body');
    box.append(head,body);content(s,box);
    c={page,id,box,body,project,updated:w.updated,loaded:0,busy:false};cards.set(page+' '+id,c);
    fill(c,w).catch(()=>{});
  }else if(c.box.parentNode!==s)content(s,c.box);
}
async function fill(c,w,quiet){
  if(c.busy)return;c.busy=true;
  const free=async()=>{while(quiet&&dialog&&dialog.open)await new Promise(done=>dialog.addEventListener('close',done,{once:true}))};   // 1.240.0: a read that was on its way when a pop-up opened waits for it to close, so the keyboard finds what opened it
  try{
    const spec=w.spec;
    if(!w.usable){c.body.replaceChildren(h('p',w.why||'You may not read what this widget shows','muted small-note'));return}
    if(spec.kind==='links'){c.body.replaceChildren(linksView(spec.links||[]));return}
    if(spec.kind==='note'){c.body.replaceChildren(noteView(spec.text||''));return}
    if(!quiet&&!c.loaded)c.body.replaceChildren(h('p','Reading…','muted small-note'));
    const view=await dataView(about(spec,c.project),null,true),came=Date.now();await free();
    const press=()=>[...c.body.querySelectorAll('a,button,[tabindex]')],at=document.activeElement?press().indexOf(document.activeElement):-1;
    c.body.replaceChildren(view);c.loaded=came;
    if(at>=0){const all=press(),n=all[Math.min(at,all.length-1)];if(n)n.focus({preventScroll:true})}   // read again under the keyboard: it stays where it was
  }catch(e){await free();c.body.replaceChildren(h('p','Could not read it: '+e.message,'muted small-note'))}
  finally{c.busy=false}
}
function linksView(links){
  const ul=h('ul',undefined,'widget-links');
  for(const l of links){
    const url=safeUrl(l.url);if(!url)continue;
    const li=h('li'),a=h('a',l.label||new URL(url).hostname);a.href=url;a.target='_blank';a.rel='noopener noreferrer';
    li.append(a);ul.append(li);
  }
  return ul;
}
function noteView(text){
  const box=h('div',undefined,'widget-note');
  for(const para of text.split(/\n\s*\n/))box.append(h('p',para));
  return box;
}

/* ---- reading a source with the viewer's own rights ---- */
function sourceOf(id){return (state&&state.sources||[]).find(s=>s.id===id)||null}
/* The same read by several widgets is one call, also while it is under way; one that failed is not kept. */
async function read(op,args){
  const key=op+' '+JSON.stringify(args||{}),hit=cache.get(key);
  if(hit&&Date.now()-hit.at<CACHE_FOR)return hit.data;
  const one={at:Date.now(),data:call(op,args)};cache.set(key,one);
  if(cache.size>60)cache.delete(cache.keys().next().value);
  try{return await one.data}catch(e){if(cache.get(key)===one)cache.delete(key);throw e}
}
function names(){   // a promise, kept as it is: twelve widgets that ask at once share one list; after a failure the next one asks again
  if(projectNames&&Date.now()-projectNames.at<CACHE_FOR*4)return projectNames.map;
  const mine=projectNames={at:Date.now(),map:read('list_projects').then(list=>new Map(list.map(p=>[p.id,p.name]))).catch(()=>{if(projectNames===mine)projectNames=null;return new Map()})};
  return mine.map;
}
function has(text,words){if(!words)return true;const t=String(text||'').toLowerCase();return words.toLowerCase().split(/\s+/).filter(Boolean).every(w=>t.includes(w))}
function dayKey(t){const d=new Date(t*1000);return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')}
function lastDays(n){const out=[],d=new Date();d.setHours(12,0,0,0);for(let i=n-1;i>=0;i--){const x=new Date(d);x.setDate(d.getDate()-i);out.push(dayKey(x.getTime()/1000))}return out}
/* What a source answers, as one shape every display draws: rows [{label, detail, cells (in the order of the source's columns, which the hub
   sends), at (a time) or times, perDay (with dayKeys), value (a number a chart adds up; otherwise a row counts 1)}], number(rows) {value,
   caption}, noun [one, many], text, note (words, or note(rows)), empty, more (the hub has more than it sent) and read (how many it sent). A reader gets opts.wide when the widget filters or charts, and then reads more rows. */
const NOWHERE=()=>null;   // 1.240.0: go(kind, id) in a reader gives where a row opens, or null; in a preview nothing opens
/* fine: with more figures, where two amounts that differ would read the same. */
function shortNumber(n,fine){const one=(x,unit)=>x.toFixed(1).replace(/\.0$/,'')+unit;return fine?Number(n).toLocaleString():n>=999.95e6?one(n/1e9,'B'):n>=999500?one(n/1e6,'M'):n>=1e4?Math.round(n/1e3)+'K':Number(n).toLocaleString()}
function moneyText(x,fine){return typeof fmtMoney==='function'?fmtMoney(x,fine?{max:4}:{under:true}):'$'+Number(x).toFixed(fine?4:2)}
function daysAgo(n){const d=new Date();d.setHours(0,0,0,0);d.setDate(d.getDate()-n+1);return d.getTime()/1000}   // the start of the first of the last n days, today included
function total(rows){return rows.reduce((a,r)=>a+(typeof r.value==='number'?r.value:1),0)}
const READERS={
  async saves(f,op,{go}){
    const days=f.days||14,got=await read(op,{days}),map=await names(),since=Date.now()/1000-days*86400,rows=[];
    for(const [pid,times] of Object.entries(got||{})){
      if(f.project&&pid!==f.project)continue;
      const mine=(times||[]).filter(t=>t>=since);if(!mine.length)continue;
      const name=map.get(pid)||pid;
      rows.push({label:name,detail:plural(mine.length,'save'),cells:[name,String(mine.length)],value:mine.length,times:mine,go:go('project',pid),one:n=>({cells:[name,String(n)],value:n})});
    }
    rows.sort((a,b)=>b.value-a.value);
    return {rows,span:days,noun:['save','saves'],number:r=>{const n=total(r);return {value:n,caption:(n===1?'save':'saves')+' in the last '+plural(days,'day')}}};
  },
  async projects(f,op,{go}){
    const list=(await read(op)).filter(p=>!p.archived&&has(p.name+' '+(p.description||''),f.words));
    list.sort((a,b)=>(b.updated||0)-(a.updated||0));
    return {rows:list.map(p=>({label:p.name,detail:'r'+p.revision+' · '+ago(p.updated)+(p.last&&p.last.summary?' · '+p.last.summary:''),cells:[p.name,'r'+p.revision,ago(p.updated)],at:p.updated,go:go('project',p.id)})),
      noun:['project','projects'],number:r=>({value:r.length,caption:r.length===1?'project':'projects'})};
  },
  async computers(f,op,{go}){
    const now=Date.now()/1000,list=(await read(op)).filter(p=>has(p.name,f.words));
    const rows=list.map(p=>{const on=!!(p.last_seen&&now-p.last_seen<ONLINE_FOR);
      return {label:p.name,detail:(on?'online':'seen '+ago(p.last_seen))+' · '+plural((p.clients||[]).length,'client'),cells:[p.name,on?'online':'offline',ago(p.last_seen)],on,go:go('computer',p.id,(p.clients||[]).map(c=>c.id))}});
    return {rows,noun:['computer','computers'],number:r=>{const on=r.filter(x=>x.on);return {value:on.length,caption:'of '+plural(r.length,'computer')+' online',rows:on}}};
  },
  async agents(f,op,{go}){
    const states={working:'working',asking:'needs you',stopped:'stopped'};
    const list=(await read(op)).filter(r=>(!f.project||r.project===f.project)&&has(r.computer_name+' '+r.computer,f.computer)&&has(r.person||'',f.person)
      &&has([r.agent,r.task,r.project_name,r.folder].join(' '),f.words));
    const rows=list.map(r=>{const st=r.stale?'no news':states[r.state]||r.state;
      return {label:r.agent+' on '+r.computer_name,detail:st+(r.task?' · '+r.task:'')+' · '+ago(r.updated),cells:[r.agent,r.computer_name||'',st,r.project_name||r.folder||'',r.task||''],
        at:r.updated,busy:r.state!=='stopped'&&!r.stale,go:go('project',r.project)||go('computer',r.computer,[r.client])}});
    return {rows,noun:['agent','agents'],number:r=>{const on=r.filter(x=>x.busy),busy=on.length;return {value:busy,caption:busy===1?'agent working or asking':'agents working or asking',rows:on}}};
  },
  async waiting(f,op,{go}){
    const got=await read(op);const list=(Array.isArray(got&&got.waiting)?got.waiting:[]).filter(i=>!f.project||i.project===f.project);
    return {rows:list.map(i=>({label:i.what||i.kind,detail:[i.project_name,i.asked_by?'asked by '+i.asked_by:'',ago(i.at)].filter(Boolean).join(' · '),
      cells:[i.what||i.kind||'',i.project_name||'',i.asked_by||'',ago(i.at)],at:i.at,go:go('approval',i.id)})),
      noun:['item waiting','items waiting'],number:r=>({value:r.length,caption:'waiting for a yes'}),empty:got&&got.allowed===false?got.why:''};
  },
  async handoffs(f,op,o){
    // A number asks for the ones still open first: with a finished one among them, or fewer than it asked for, it has them all.
    const most=o.wide?WIDE_READ:50,first=o.count&&!o.where.length,got=await read(op,first?{limit:most,waiting_first:true}:{limit:most}),list=got.filter(r=>has(r.prompt,f.words)),isOpen=r=>r.status==='pending'||r.status==='claimed';
    return {read:got.length,more:got.length>=most&&!(first&&got.some(r=>!isOpen(r))),rows:list.map(r=>({label:r.prompt||'(no prompt)',detail:[r.status,r.to_label?'to '+r.to_label:'',ago(r.created)].filter(Boolean).join(' · '),
      cells:[r.prompt||'(no prompt)',r.status||'',r.to_label||'',ago(r.created)],at:r.created,open:isOpen(r),go:o.go('handoff',r.id)})),
      noun:['quick task','quick tasks'],number:r=>{const on=r.filter(x=>x.open),open=on.length;return {value:open,caption:open===1?'quick task waiting':'quick tasks waiting',rows:on}}};
  },
  async activity(f,op){
    const days=f.days||14,got=await read(op,{days,tz_minutes:-new Date().getTimezoneOffset()});
    const sum=d=>Object.values(d||{}).reduce((a,b)=>a+(typeof b==='number'?b:0),0);
    const rows=(got.rows||[]).filter(r=>has(r.who,f.person)).map(r=>{const perDay=(r.per_day||[]).map(sum),n=perDay.reduce((a,b)=>a+b,0);
      return {label:r.who,detail:plural(n,'thing')+' done',cells:[r.who,String(n)],value:n,perDay,one:v=>({cells:[r.who,String(v)],value:v})}});
    return {rows,dayKeys:got.days||[],noun:['thing done','things done'],
      number:r=>({value:total(r),caption:'saves, handoffs, tasks and skill uses in '+plural(days,'day')})};
  },
  async memories(f,op,{go}){
    const list=await read(op,{project_id:f.project||'',query:f.words||'',limit:20});
    return {rows:list.map(m=>{const text=String(m.body||'').slice(0,160);return {label:m.name,detail:(m.hub_wide?'hub-wide · ':'')+text,cells:[m.name,m.hub_wide?'hub-wide':'project',text],go:go('memory',m)}}),
      noun:['memory','memories']};
  },
  async skills(f,op,{go}){
    const list=await read(op,{query:f.words||'',limit:20});
    return {rows:list.map(s=>({label:s.name,detail:s.description||'',cells:[s.name,s.description||''],go:go('skill',s.name)})),noun:['skill','skills']};
  },
  async state(f,op,{go}){
    const s=await read(op,{project_id:f.project});
    const text=s.state&&s.state.text?s.state.text:'This project has no state page yet ('+((s.state&&s.state.file)||'AI_CONTEXT.md')+').'+(s.latest?'\n\nLatest save r'+s.latest.revision+': '+(s.latest.summary||''):'');
    return {text,go:go('project',f.project),to:'Open the project'};
  },
  async file(f,op,{go}){
    const r=await read(op,{project_id:f.project,path:f.path,include_base64:false,line_count:80});
    return {text:(r.text||'')+(r.total_lines>80?'\n… '+(r.total_lines-80)+' more lines':''),note:f.path+' · r'+r.revision,go:go('file',{project:f.project,revision:r.revision,path:f.path}),to:ME?'Open the project':'Open the file'};
  },
  async deploy(f,op,{go}){const d=await read(op,{project_id:f.project});return {text:'r'+d.revision+': '+(d.message||d.state),go:go('project',f.project),to:'Open the project'}},
  async board(f,op,{go}){
    const b=await read(op,{project_id:f.project||''}),cols={todo:'to do',underway:'underway',review:'in review',needs_you:'needs you'};
    const list=[];for(const k of Object.keys(cols))for(const t of (b.columns||{})[k]||[])list.push([t,k]);
    return {rows:list.map(([t,k])=>({label:t.title||t.id,detail:cols[k]+(t.updated?' · '+ago(t.updated):''),cells:[t.title||t.id,cols[k],t.updated?ago(t.updated):''],at:t.updated,go:go('task',t.id)})),
      noun:['open task','open tasks'],number:r=>({value:r.length,caption:r.length===1?'open task':'open tasks'})};
  },
  async audit(f,op,o){
    // A condition on Outcome that names one outcome is asked of the hub too, so the newest matching entries come back, not the newest of all.
    const args={project:f.project||'',who:f.person||'',q:f.words||'',limit:o.count?COUNT_READ:o.wide?WIDE_READ:20};
    if(f.days)args.since=daysAgo(f.days);
    for(const w of o.where){
      if(w.column!=='outcome')continue;
      const v=String(w.value).trim().toLowerCase(),how=w.how||'has',all=['ok','refused','failed'];
      const fit=all.filter(x=>how==='is'?x===v:how==='has'?x.includes(v):how==='not'?x!==v:!x.includes(v));
      if(fit.length===1)args.outcome=fit[0];
      else if(fit.length===2&&!fit.includes('ok'))args.outcome='problems';   // refused or failed: the hub's own word for both
    }
    const got=await read(op,args);
    const list=got.entries||[];
    return {span:f.days,more:!!got.more,read:list.length,rows:list.map(e=>({label:e.op+(e.target?' '+e.target:''),detail:[e.outcome,e.person||e.key_label||'',ago(e.at)].filter(Boolean).join(' · '),
      cells:[e.op+(e.target?' '+e.target:''),e.outcome||'',e.person||e.key_label||'',ago(e.at)],at:e.at,go:o.go('audit',e)})),noun:['entry','entries'],
      ...(f.days?{number:r=>({value:r.length,caption:(r.length===1?'entry':'entries')+' in the last '+plural(f.days,'day')})}:{})};
  },
  // 1.240.0: what agents reported, a row for each project, agent and model (usage_cost, or me_usage on a person's own page). measure: what is added up.
  async cost(f,op,{go,measure}){
    const days=f.days||14,got=await read(op,f.project?{days,project:f.project}:{days}),money=measure!=='tokens',at=money?1:2,fmt=money?moneyText:shortNumber;
    const cells=(r,cost,tokens)=>[r.project_name,r.agent,r.model,moneyText(cost),shortNumber(tokens)];
    const rows=(got.rows||[]).filter(r=>!f.project||r.project===f.project).map(r=>{
      const perDay=(got.days||[]).map(()=>0),both={};for(const x of r.per_day||[]){perDay[x[0]]=x[at];both[x[0]]=x}
      return {label:r.project_name,detail:r.agent+' · '+r.model+' · '+moneyText(r.cost),cells:cells(r,r.cost,r.tokens),value:money?r.cost:r.tokens,unpriced:r.unpriced_tokens||0,perDay,go:go('project',r.project),
        one:(n,i)=>({cells:cells(r,both[i][1],both[i][2]),value:n})};
    });
    rows.sort((a,b)=>b.value-a.value);
    return {rows,dayKeys:got.days||[],fmt,top:'highest',noun:['row','rows'],empty:got.shown===false?got.why:'',
      number:r=>({value:total(r),caption:(money?'':'tokens ')+'in the last '+plural(days,'day')+(money?', at list prices':'')}),
      note:r=>{const n=r.reduce((a,x)=>a+x.unpriced,0);return n&&money?shortNumber(n)+' tokens have no price and are not in the cost':''}};   // of the rows this widget counts
  }
};
/* Keep the rows where every condition holds: has (contains), is, not (is not), lacks (does not contain); case does not matter. */
function matching(rows,cols,where){
  if(!where.length)return rows;
  const tests=where.map(w=>[cols.findIndex(c=>c.id===w.column),w.how||'has',String(w.value).trim().toLowerCase()]);
  return rows.filter(r=>tests.every(([i,how,v])=>{
    if(i<0)return false;
    const x=(r.cells||[])[i],cell=String(x==null?'':x).trim().toLowerCase();
    return how==='is'?cell===v:how==='not'?cell!==v:how==='lacks'?!cell.includes(v):cell.includes(v);
  }));
}
/* Per day, oldest first: from rows' times (or their one time), or from per-day counts the source gave with its own day names. */
function daySeries(got,rows){
  if(got.dayKeys)return got.dayKeys.map((d,i)=>[d,rows.reduce((a,r)=>a+((r.perDay||[])[i]||0),0)]);
  const m=new Map(lastDays(got.span||DAYS_SHOWN).map(k=>[k,0]));
  for(const r of rows)for(const t of (r.times||(r.at?[r.at]:[]))){const k=dayKey(t);if(m.has(k))m.set(k,m.get(k)+1)}
  return [...m];
}
function whereText(where,cols){
  return 'Only where '+where.map(w=>{const c=cols.find(x=>x.id===w.column);return (c?c.label:w.column)+' '+(HOW_NAMES[w.how]||w.how)+' "'+w.value+'"'}).join(' and ');
}
/* 1.240.0: the rows of one day, each with what it did that day alone. */
function rowsOn(got,rows,day){
  const i=got.dayKeys?got.dayKeys.indexOf(day):-1,out=[];
  for(const r of rows){
    const n=got.dayKeys?(r.perDay||[])[i]||0:(r.times||(r.at?[r.at]:[])).filter(t=>dayKey(t)===day).length;
    if(n)out.push(r.one?Object.assign({},r,r.one(n,i)):r);
  }
  return out;
}
/* A number against its limits: 'bad', 'warn' or 'ok'. way: at or above them (up) or at or below (down). more: not everything was counted, so
   the number can only be higher: one that is past an upper limit, or above a lower one, stays so, and anything else is 'unknown'. */
function limitOf(l,v,more){
  const hit=x=>typeof x==='number'&&(l.way==='down'?v<=x:v>=x),level=hit(l.bad)?'bad':hit(l.warn)?'warn':'ok';
  return more&&(level==='ok')===(l.way!=='down')?'unknown':level;
}
/* fmt(x, fine) writes an amount. fine in the answer: the number and a limit would read the same though they differ, so both show more figures. */
function limitView(l,v,fmt,got){
  const fine=[l.warn,l.bad].some(x=>typeof x==='number'&&x!==v&&fmt(x)===fmt(v)),level=limitOf(l,v,got.more),[mark,word]=LIMIT_WORDS[level],near=typeof l.warn==='number'?l.warn:l.bad,down=l.way==='down';
  const p=h('p',undefined,'widget-limit is-'+level),sign=h('span',mark,'widget-limit-mark');sign.setAttribute('aria-hidden','true');
  p.append(sign,h('span',word+': '+(level==='unknown'?'only the newest '+got.read+' were counted':(level==='ok'?(down?'above ':'below '):down?'at or below ':'at or above ')+fmt(level==='ok'?near:l[level],fine))));
  return {level,p,fine};
}
/* 1.244.0: "this project" becomes the project whose Overview the widget is on; anywhere else such a widget says where it belongs. */
function about(spec,project){
  if(!spec.filters||spec.filters.project!==THIS)return spec;
  if(!project)throw Error('it is about "this project", so it shows on a project\'s Overview. Edit it to pick one project');
  return Object.assign({},spec,{filters:Object.assign({},spec.filters,{project})});
}
async function dataView(spec,seen,live){
  const src=sourceOf(spec.source);
  if(!src||!READERS[spec.source])throw Error('This hub does not offer that here');
  const cols=src.columns||[],where=(spec.where||[]).filter(w=>w&&w.column&&String(w.value||'').trim());
  const to=live&&opens?opens.places(await names()):{},go=live&&opens?(kind,...a)=>to[kind]?to[kind](...a):null:NOWHERE,count=spec.display==='number';
  const got=await READERS[spec.source](spec.filters||{},src.op,{wide:!!where.length||spec.display==='chart'||count,count,where,go,measure:spec.measure||(src.measures||[])[0]});
  const rows=matching(got.rows||[],cols,where),show=spec.rows||5;
  if(seen)seen(got.rows||[]);
  const wrap=h('div',undefined,'widget-data'),noun=got.noun||['item','items'],fmt=got.fmt||String;
  // What a number, a bar, a part or "+3 more" opens: the rows behind it. only: a condition of its own, said with the widget's; what: words for it.
  const behind=(list,only,what)=>opens.rows({title:spec.title||src.label,list,cols,source:spec.source,noun,more:got.more,
    says:[what||'',where.length||only?whereText([...where,...(only?[only]:[])],cols)+'.':''].filter(Boolean).join(' ')||src.label+': every row this widget reads.'});
  const press=live&&opens?(cls,parts,name,fn)=>{const b=opens.link({here:true,run:fn},undefined,cls);b.append(...parts);if(name)b.setAttribute('aria-label',name);b.setAttribute('aria-haspopup','dialog');return b}:null;
  const day=press?d=>behind(rowsOn(got,rows,d),null,'On '+d+'.'):null,all=press?()=>behind(rows):null;
  const more=n=>{const p=h('p',press?undefined:'+'+n+' more','muted small-note');if(press)p.append(press('widget-go',['+'+n+' more'],n+' more: show every row',all));return p};
  const first=r=>r.go&&opens?opens.link(r.go,r.label):null;
  if(count){
    const n=where.length&&!got.fmt?(t=>({value:t,caption:(t===1?noun[0]:noun[1])+' that match'}))(total(rows))
      :got.number?got.number(rows):{value:rows.length,caption:rows.length===1?noun[0]:noun[1]};
    const limit=spec.limits?limitView(spec.limits,Math.round(n.value*1e4)/1e4,fmt,got):null;   // as exact as the hub keeps a limit: eight times $0.10 is $0.80
    const big=h('p',undefined,'widget-number'),words=[h('strong',fmt(n.value,limit&&limit.fine)+(got.more?'+':'')),' ',h('span',n.caption,'muted')],list=n.rows||rows;
    big.append(...(press&&list.length?[press('widget-go',words,'',()=>behind(list,null,words[0].textContent+' '+n.caption+'.'))]:words));wrap.append(big);
    if(limit){big.className+=' is-'+limit.level;wrap.append(limit.p)}
  }else if(spec.display==='bars')wrap.append(bars(daySeries(got,rows),got,press,day,all));
  else if(spec.display==='chart')wrap.append(chartView(spec,got,rows,cols,press,behind,day,all));
  else if(spec.display==='table'){
    const list=rows.slice(0,show);
    if(!list.length)wrap.append(h('p',got.empty||(where.length?'No rows match.':'Nothing to show.'),'muted small-note'));
    else{
      const t=h('table',undefined,'widget-table'),head=h('tr');for(const c of cols.length?cols.map(x=>x.label):['Name','Detail'])head.append(h('th',c));
      const th=h('thead');th.append(head);const tb=h('tbody');
      for(const r of list){if(opens){tb.append(opens.line(r));continue}const tr=h('tr');for(const c of r.cells||[r.label,r.detail])tr.append(h('td',c));tb.append(tr)}
      t.append(th,tb);wrap.append(t);if(rows.length>list.length)wrap.append(more(rows.length-list.length));
    }
  }else if(spec.display==='text'){const pre=h('pre',got.text||'','widget-text');wrap.append(pre);if(got.go){const p=h('p',undefined,'small-note');p.append(opens.link(got.go,got.to));wrap.append(p)}}
  else{
    const list=rows.slice(0,show);
    if(!list.length)wrap.append(h('p',got.empty||(where.length?'No rows match.':'Nothing to show.'),'muted small-note'));
    else{
      const ul=h('ul',undefined,'widget-list');
      for(const r of list){const li=h('li'),name=first(r),b=h('strong',name?undefined:r.label);if(name)b.append(name);li.append(b);if(r.detail)li.append(h('small',r.detail,'muted'));ul.append(li)}
      wrap.append(ul);if(rows.length>list.length)wrap.append(more(rows.length-list.length));
    }
  }
  if(where.length)wrap.append(h('p',whereText(where,cols),'muted small-note widget-where'));
  const note=typeof got.note==='function'?got.note(rows):got.note;if(note)wrap.append(h('p',note,'muted small-note'));
  return wrap;
}
function svgEl(tag,attrs){const n=document.createElementNS(SVG,tag);for(const [k,v] of Object.entries(attrs||{}))n.setAttribute(k,v);return n}
/* 1.240.0: each day that has something is a button over its bar or its part of the line, with a name of its own. One stop for the keyboard: the
   arrows, Home and End go through the days, Enter or Space opens one. A press beside them opens the nearest, since many days are narrow. xOf gives a day's left edge and its width. */
function dayHits(svg,days,high,xOf,fmt,press,day){
  if(!press)return;
  const hits=[],dayOf=new Map(),open=d=>{if(!(arranger&&arranger.arranging()))day(d)};
  days.forEach(([d,n],i)=>{
    if(!n)return;
    const [x,wide]=xOf(i),r=svgEl('rect',{x,y:0,width:wide,height:high,class:'widget-hit',role:'button',tabindex:-1,'aria-label':d+': '+fmt(n),'aria-haspopup':'dialog'}),t=svgEl('title');
    t.textContent=d+': '+fmt(n);r.append(t);
    r.addEventListener('click',()=>open(d));
    r.addEventListener('keydown',e=>{
      if(e.key==='Enter'||e.key===' '){e.preventDefault();open(d);return}
      const at=hits.indexOf(r),next={ArrowRight:at+1,ArrowLeft:at-1,Home:0,End:hits.length-1}[e.key];
      if(next===undefined)return;
      e.preventDefault();const to=hits[Math.max(0,Math.min(hits.length-1,next))];r.setAttribute('tabindex','-1');to.setAttribute('tabindex','0');to.focus();
    });
    hits.push(r);dayOf.set(r,d);svg.append(r);
  });
  if(!hits.length)return;
  hits[hits.length-1].setAttribute('tabindex','0');svg.setAttribute('role','group');   // the newest day first
  svg.addEventListener('click',e=>{
    if(dayOf.has(e.target))return;
    const far=r=>{const b=r.getBoundingClientRect();return Math.max(b.left-e.clientX,e.clientX-b.right,0)};
    open(dayOf.get(hits.reduce((a,r)=>far(r)<far(a)?r:a)));
  });
}
/* The line under bars and lines: what they add up to. Press it for the rows of every day. */
function daySum(days,got,press,all){
  const fmt=got.fmt||String,sum=days.reduce((a,d)=>a+d[1],0),text=fmt(sum)+' in '+plural(days.length,'day')+' · '+(got.top||'busiest')+' '+fmt(Math.max(0,...days.map(d=>d[1])));
  const p=h('p',press&&sum?undefined:text,'muted small-note');if(press&&sum)p.append(press('widget-go',[text],'',all));return p;
}
function bars(days,got={},press,day,all){
  const box=h('div',undefined,'widget-bars'),fmt=got.fmt||String;
  if(!days.length){box.append(h('p',got.empty||'Nothing to show.','muted small-note'));return box}
  const most=Math.max(0,...days.map(d=>d[1]))||1,w=8,gap=3,hgt=56;
  const svg=svgEl('svg',{viewBox:`0 0 ${days.length*(w+gap)} ${hgt}`,class:'widget-bars-svg',role:'img','aria-label':days.map(([d,n])=>d+': '+fmt(n)).join(', ')});
  days.forEach(([d,n],i)=>{
    const bh=n?Math.max(2,Math.round(n/most*(hgt-2))):1;
    const r=svgEl('rect',{x:i*(w+gap),y:hgt-bh,width:w,height:bh,rx:2});
    if(!n)r.setAttribute('class','is-zero');
    const t=svgEl('title');t.textContent=d+': '+fmt(n);r.append(t);svg.append(r);
  });
  dayHits(svg,days,hgt,i=>[i*(w+gap)-gap/2,w+gap],fmt,press,day);
  box.append(svg,daySum(days,got,press,all));
  return box;
}
/* A chart: by day (bars or a line) or by a column's values (bars across, or a donut), the biggest first, the rest as Other. */
function chartView(spec,got,rows,cols,press,behind,day,all){
  const by=spec.by||'day',type=spec.chart||'bars';
  if(by==='day'){const days=daySeries(got,rows);return (type==='line'?lineChart:bars)(days,got,press,day,all)}
  const i=cols.findIndex(c=>c.id===by),groups=new Map(),keyOf=r=>{const x=(r.cells||[])[i];return String(x==null||x===''?'(none)':x)};
  for(const r of rows){const k=keyOf(r);groups.set(k,(groups.get(k)||0)+(typeof r.value==='number'?r.value:1))}
  let list=[...groups].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]));
  const most=type==='donut'?6:8;
  if(list.length>most){const rest=list.slice(most-1).reduce((a,x)=>a+x[1],0);list=[...list.slice(0,most-1),['Other',rest]]}
  const what=i<0?by:cols[i].label,named=new Set(list.map(x=>x[0])),rest=k=>k==='Other'&&!groups.has(k);
  const pick=press?k=>behind(rest(k)?rows.filter(r=>!named.has(keyOf(r))):rows.filter(r=>keyOf(r)===k),rest(k)?null:{column:by,how:'is',value:k},rest(k)?what+' is none of those shown.':''):null;
  if(!list.length){const box=h('div',undefined,'widget-chart');box.append(h('p',got.empty||'Nothing to show.','muted small-note'));return box}
  return (type==='donut'?donut:acrossBars)(list,what,got.fmt||String,press,pick);
}
function acrossBars(list,what,fmt,press,pick){
  const box=h('div',undefined,'widget-chart'),ul=h('ul',undefined,'widget-hbars'),most=Math.max(0,...list.map(x=>x[1]))||1;
  ul.setAttribute('aria-label','By '+what);
  for(const [k,n] of list){
    const track=h('span',undefined,'widget-hbar-track'),fill=h('span',undefined,'widget-hbar-fill');
    if(fill.style)fill.style.width=Math.max(2,Math.round(n/most*100))+'%';
    track.append(fill);
    const kids=[h('span',k,'widget-hbar-label'),track,h('span',fmt(n),'widget-hbar-n')],li=h('li',undefined,press?undefined:'widget-hbar');
    li.append(...(press?[press('widget-hbar',kids,what+' '+k+': '+fmt(n),()=>pick(k))]:kids));ul.append(li);
  }
  box.append(ul,h('p','By '+what.toLowerCase()+' · '+fmt(list.reduce((a,x)=>a+x[1],0))+' in all','muted small-note'));
  return box;
}
function donut(list,what,fmt,press,pick){
  const box=h('div',undefined,'widget-chart widget-donut'),sum=list.reduce((a,x)=>a+x[1],0)||1;
  const svg=svgEl('svg',{viewBox:'0 0 42 42',class:'widget-donut-svg',role:'img','aria-label':'By '+what+': '+list.map(([k,n])=>k+' '+fmt(n)).join(', ')});
  svg.append(svgEl('circle',{cx:21,cy:21,r:15.9155,class:'widget-donut-hole'}));
  // 1.312.6: a colour goes by the name, not by the rank: two outcomes that change places keep theirs
  const names=list.map(x=>x[0]).filter(k=>k!=='Other').sort(),colour=k=>k==='Other'?'wc-other':'wc-'+names.indexOf(k);
  let at=0;
  list.forEach(([k,n])=>{
    const part=n/sum*100,c=svgEl('circle',{cx:21,cy:21,r:15.9155,class:'widget-donut-part '+colour(k),'stroke-dasharray':part.toFixed(2)+' '+(100-part).toFixed(2),'stroke-dashoffset':(25-at).toFixed(2)});
    const t=svgEl('title');t.textContent=k+': '+fmt(n);c.append(t);svg.append(c);at+=part;
    if(pick){c.setAttribute('class',c.getAttribute('class')+' is-live');c.addEventListener('click',()=>{if(!(arranger&&arranger.arranging()))pick(k)})}   // for a mouse; the names beside it are the buttons
  });
  const legend=h('ul',undefined,'widget-legend');
  list.forEach(([k,n])=>{const li=h('li'),kids=[h('i',undefined,'widget-swatch '+colour(k)),h('span',k,'widget-legend-name'),h('span',fmt(n)+' · '+Math.round(n/sum*100)+'%','muted')];
    li.append(...(press?[press('widget-legend-go',kids,what+' '+k+': '+fmt(n),()=>pick(k))]:kids));legend.append(li)});
  box.append(svg,legend);
  return box;
}
function lineChart(days,got={},press,day,all){
  const box=h('div',undefined,'widget-chart widget-line'),fmt=got.fmt||String;
  if(!days.length){box.append(h('p',got.empty||'Nothing to show.','muted small-note'));return box}
  const W=Math.max(60,days.length*10),H=56,most=Math.max(0,...days.map(d=>d[1]))||1,n=days.length;
  const x=i=>n===1?W/2:2+i/(n-1)*(W-4),y=v=>H-3-v/most*(H-8);
  const line='M'+days.map(([,v],i)=>x(i).toFixed(1)+','+y(v).toFixed(1)).join('L');
  const svg=svgEl('svg',{viewBox:`0 0 ${W} ${H}`,preserveAspectRatio:'none',class:'widget-line-svg',role:'img','aria-label':days.map(([d,v])=>d+': '+fmt(v)).join(', ')});
  svg.append(svgEl('path',{d:line+`L${x(n-1).toFixed(1)},${H}L${x(0).toFixed(1)},${H}Z`,class:'widget-line-area'}),svgEl('path',{d:line,class:'widget-line-stroke'}));
  dayHits(svg,days,H,i=>{const half=n===1?W/2:(W-4)/(n-1)/2;return [Math.max(0,x(i)-half),Math.min(W,x(i)+half)-Math.max(0,x(i)-half)]},fmt,press,day);
  box.append(svg,daySum(days,got,press,all));
  return box;
}

/* ---- keeping widgets fresh: only while their page shows and the tab is visible ---- */
function tick(force){
  if(!state||document.hidden||dialog&&dialog.open)return;   // 1.240.0: not under an open pop-up, so closing it goes back to what opened it
  for(const c of cards.values()){
    const w=widgetOf(c.id);if(!w||!shown(c.page)||w.spec.kind!=='data'||!w.usable||(c.page==='project'&&c.project!==(pageKit?pageKit.project():'')))continue;
    const every=(w.spec.refresh||0)*1000,old=Date.now()-c.loaded;
    if((every&&old>=every)||(force&&old>=STALE_AFTER))fill(c,w,true);
  }
}
setInterval(()=>tick(false),15000);
document.addEventListener('visibilitychange',()=>tick(true));
if(!ME)new MutationObserver(()=>tick(true)).observe(document.body,{attributes:true,attributeFilter:['data-view']});

/* The whole order with these widgets in their new order; any other keeps its place in it. */
function blend(order,shownIds){const on=new Set(shownIds),next=[...shownIds];return order.map(id=>on.has(id)?next.shift():id)}

/* ---- Customize: one page's layout, for this person ---- */
let dialog=null;
function dlg(){
  if(dialog)return dialog;
  dialog=h('dialog',undefined,'wide widgets-dialog');dialog.setAttribute('aria-labelledby','widgets-dialog-title');
  dialog.addEventListener('close',()=>{dialog.replaceChildren();showAdded()});
  document.body.append(dialog);return dialog;
}
function frame(title,sub){
  const d=dlg(),head=h('div',undefined,'dialog-head'),t=h('h2',title);t.id='widgets-dialog-title';head.append(t);if(sub)head.append(h('p',sub,'muted'));
  const body=h('div',undefined,'dialog-body widgets-dialog-body'),actions=h('div',undefined,'actions');
  const close=btn('Close','ghost',()=>d.close());actions.append(close);
  const was=d.open;d.replaceChildren(head,body,actions);if(!was)d.showModal();
  else if(document.activeElement===document.body||document.activeElement&&!document.activeElement.isConnected){t.tabIndex=-1;t.focus({preventScroll:true})}   // 1.258.1: the pressed button went with the page before: the keyboard goes to the new heading
  return {d,body,actions};
}
const CAME={shared:"This is how its owner arranged it: your first change makes the layout yours.",yours:'This is your own layout.',group:"This is the layout the hub's owners set for your group: your first change makes it yours.",
  everyone:"This is the layout the hub's owners set for everyone: your first change makes it yours.",'built-in':'This is the built-in layout.'};
async function setLayout(page,lay){if(going)await going;const got=take(await call(OP.set,{page,layout:sendable(lay)}));if(arranger)arranger.touched(page);return got}
async function openCustomize(page,keepTab){
  if(!state)await load(true);
  if(!state){say('This hub does not keep widget layouts yet',true);return}
  const lay=state.layouts[page];
  const own=pageKit&&pageKit.made(page),hubToo=state.may&&state.may.hub&&!own;   // a page someone made is shared from its Page options
  const {body,actions}=frame('Customize '+NAMES[page],own&&pageKit.mine(page)?'':page==='project'?'The same widgets show on every project. '+(CAME[lay.came]||''):CAME[lay.came]||'');
  const tabs=h('div',undefined,'widgets-tabs'),mine=h('div'),hub=h('div');
  const pick=(which)=>{mine.hidden=which!=='mine';hub.hidden=which!=='hub';for(const b of tabs.children)b.setAttribute('aria-pressed',String(b.dataset.tab===which))};
  if(hubToo){
    for(const [k,t] of [['mine','Your layout'],['hub','For everyone']]){const b=h('button',t,'chip');b.type='button';b.dataset.tab=k;b.onclick=()=>pick(k);tabs.append(b)}
    body.append(tabs);
  }
  body.append(mine,hub);
  customizeMine(page,mine);
  if(hubToo)hubPane(page,hub);
  pick(keepTab||'mine');
  actions.prepend(btn('Add widget','',()=>openPicker(page)));
  if(!(own&&pageKit.mine(page)))actions.prepend(btn(own?'Reset to how it was shared':state.mode==='multi'?'Reset to the hub\'s layout':'Reset to the built-in layout','ghost',async()=>{
    if(going)await going;
    take(await call(OP.reset,{page}));say('Reset '+NAMES[page]);openCustomize(page);
  }));
}
function customizeMine(page,box){
  const lay=state.layouts[page],locked=new Set([...[...(state.defaults[page]||[]),...((state.home||{})[page]||[])].filter(d=>d.locked).map(d=>d.id),...state.widgets.filter(w=>w.locked).map(w=>w.id)]);
  const list=h('ol',undefined,'widgets-order');list.setAttribute('aria-label','On this page, top first');
  const redo=async next=>{await setLayout(page,next);openCustomize(page)};
  const free=isFree(page),ids=idsOf(page);
  ids.forEach((id,i)=>{
    const li=h('li',undefined,'widgets-order-row'),d=ownOf(page,id),w=widgetOf(id);
    const info=h('span',undefined,'row-info');info.append(h('strong',titleOf(page,id)));
    info.append(h('small',d?'Built in'+(d.locked||locked.has(id)?' · locked by the hub\'s owners':''):w?(w.mine?'Yours':w.plugin?'From '+w.by:'Shared by '+w.by)+(w.usable?'':' · '+w.why)+(locked.has(id)?' · locked by the hub\'s owners':''):'','muted'));
    const size=sizeOf(page,id,lay);
    const move=to=>{   // on an arranged page one step is the next place above or below it, not the next in the list
      if(free){const got=Grid.step(itemsOf(page),id,to,modeOf(page));return got?redo({...lay,order:blend(lay.order,got.map(x=>x.id))}):undefined}
      const o=[...ids],j=i+to;[o[j],o[i]]=[o[i],o[j]];return redo({...lay,order:o});
    };
    const acts=h('span',undefined,'row-actions');
    const up=btn('Up','ghost',()=>move(-1));up.disabled=i===0;up.setAttribute('aria-label','Move '+titleOf(page,id)+' up');
    const down=btn('Down','ghost',()=>move(1));down.disabled=i===ids.length-1;down.setAttribute('aria-label','Move '+titleOf(page,id)+' down');
    const grow=btn(size==='wide'?'Make small':'Make wide','ghost',()=>redo({...lay,size:{...lay.size,[id]:size==='wide'?'small':'wide'},
      ...(free?{place:{...lay.place,[id]:Grid.widen({x:0,...placeOf(page,id)},size==='wide'?4:Grid.COLS,'wide')}}:{})}));
    const drop=btn(d?'Take off':'Remove','ghost',()=>redo({...lay,order:lay.order.filter(x=>x!==id),removed:d?[...lay.removed,id]:lay.removed}));
    if(locked.has(id)){drop.disabled=true;drop.title="Locked by the hub's owners"}
    acts.append(up,down,grow);
    if(w&&w.mine)acts.append(btn('Edit','ghost',()=>openBuilder(page,w)));
    if(w&&mayCopy(w)){const copy=btn('Duplicate','ghost',async()=>{await copyWidget(page,w);openCustomize(page)});copy.setAttribute('aria-label','Duplicate '+titleOf(page,id));acts.append(copy)}
    acts.append(drop);li.append(info,acts);
    if(d&&(d.parts||[]).length)li.append(partChips(d,lay,redo));
    list.append(li);
  });
  box.append(h('h3','On this page'),list);
  if(!state.may.build)box.append(h('p',"The hub's owners have turned off building widgets for people.",'muted small-note'));
  else if(state.count.mine>=state.count.max)box.append(h('p','You keep up to '+state.count.max+' widgets: delete one to build another.','muted small-note'));
  else box.append(h('p',(arranger?'Close this and press Arrange to drag widgets and resize them on the page. ':'')+'Only you see your layout and the widgets you build'+(state.mode==='multi'?", unless an owner shares one":'')+'. A widget reads with your own rights.','muted small-note'));
}

/* ---- Add widget (1.285.0): everything that can stand on the page, with what it shows. A press puts it on, or takes it off again. ---- */
let added='';
function showAdded(){   // the pop-up closed: the page shows the widget added last
  const [page,id]=added?added.split(' '):[];added='';if(!id||!state||!idsOf(page).includes(id)||!shown(page))return;
  const s=slot(page,id);if(typeof s.scrollIntoView==='function')s.scrollIntoView({block:'center'});
  s.classList.add('is-new');setTimeout(()=>s.classList.remove('is-new'),2200);
}
/* Where a widget goes when it is added: under the shorter half of the page, so nothing already there moves. */
function freshPlace(page,id){
  if(!isFree(page))return null;
  const own=ownOf(page,id),w=own&&own.w||((widgetOf(id)||{spec:{}}).spec.size==='wide'?Grid.COLS:page===HOME?6:4);if(w>6)return {x:0,w,h:0};
  const items=itemsOf(page),{at}=Grid.pack(items,'wide'),low=x=>Math.max(0,...items.filter(i=>at[i.id].x<x+w&&at[i.id].x+at[i.id].w>x).map(i=>at[i.id].top+i.px));
  let best=0;for(let x=0;x+w<=Grid.COLS;x+=w)if(low(x)<low(best))best=x;
  return {x:best,w,h:0};
}
function aboutWidget(w){
  const s=w.spec,src=sourceOf(s.source),what=s.kind==='note'?'A note':s.kind==='links'?plural((s.links||[]).length,'link'):(src?src.label:'Live data')+' · '+(DISPLAY_NAMES[s.display]||'').toLowerCase();
  return what+(w.mine?'':' · '+(w.plugin?'from '+w.by:'shared by '+w.by));
}
async function openPicker(page){
  if(!state)await load(true);
  if(!state){say('This hub does not keep widget layouts yet',true);return}
  const {body,actions}=frame('Add widgets','To '+(NAMES[page]||'this page')+'. Press one to put it on, and again to take it off. Only you see your layout.');
  const find=h('input'),none=h('p','No widget matches those words.','muted'),groups=[];find.type='search';find.placeholder='Search widgets';find.setAttribute('aria-label','Search widgets');none.hidden=true;
  body.append(find,none);
  const card=(title,text,press,id,locked)=>{
    const li=h('li'),b=btn(undefined,'widget-ready-one',press),mark=h('span','','widget-pick-state');
    b.append(h('strong',title),h('small',text||'','muted'),mark);li.append(b);
    const draw=()=>{const on=id&&state.layouts[page].order.includes(id);if(id)b.setAttribute('aria-pressed',String(!!on));mark.textContent=on?locked?'Locked on':'✓ On the page':id?'+ Add':'Change and add';b.classList.toggle('is-on',!!on)};
    draw();if(locked){b.disabled=true;b.title="The hub's owners keep it on the page"}
    return {li,draw,words:(title+' '+(text||'')).toLowerCase()};
  };
  const group=(name,cards)=>{if(!cards.length)return;const t=h('h3',name),ul=h('ul',undefined,'widget-ready widget-picks');ul.append(...cards.map(c=>c.li));body.append(t,ul);groups.push({t,ul,cards})};
  const toggle=id=>async()=>{
    if(going)await going;
    const lay=state.layouts[page],on=lay.order.includes(id),own=ownOf(page,id),place=Object.assign({},lay.place);
    if(on)delete place[id];else{const p=freshPlace(page,id);if(p)place[id]=p}
    await setLayout(page,{...lay,order:on?lay.order.filter(x=>x!==id):[...lay.order,id],removed:on&&own?[...lay.removed,id]:lay.removed.filter(x=>x!==id),place});
    added=on?'':page+' '+id;for(const g of groups)for(const c of g.cards)c.draw();
    say(titleOf(page,id)+(on?' is off the page':' is on the page'));
  };
  const own=[...((state.home||{})[page]||[]),...(state.defaults[page]||[])],mine=state.widgets.filter(w=>w.mine),others=state.widgets.filter(w=>!w.mine);
  const pick=w=>card(w.spec.title,aboutWidget(w),toggle(w.id),w.id,w.locked);
  group('Built in',own.map(d=>card(d.title,d.text,toggle(d.id),d.id,d.locked)));
  group('Yours',mine.map(pick));group('Shared with you',others.map(pick));
  const may=state.may&&state.may.build&&state.count.mine<state.count.max;
  if(may)group('Ready-made, yours to change',(state.ready||[]).map(r=>card(r.spec.title,r.text,()=>openBuilder(page,null,here(page,r.spec)))));
  find.oninput=()=>{const words=find.value.toLowerCase().split(/\s+/).filter(Boolean);let any=false;
    for(const g of groups){let n=0;for(const c of g.cards){const hit=words.every(w=>c.words.includes(w));c.li.hidden=!hit;if(hit)n++}g.t.hidden=g.ul.hidden=!n;any=any||n>0}none.hidden=any};
  if(may)actions.prepend(btn('Build your own','',()=>openBuilder(page,null)));
  else if(state.may&&!state.may.build)body.append(h('p',"The hub's owners have turned off building widgets for people.",'muted small-note'));
  if(!(typeof matchMedia==='function'&&matchMedia('(pointer: coarse)').matches))find.focus({preventScroll:true});   // 1.307.0: typing searches at once; on a phone the keyboard waits to be asked for
}

/* The tiles of a built-in panel (Right now): each chip shows or hides one; the last one shown stays (take the panel off to hide it all). */
function partChips(d,lay,redo){
  const off=new Set((lay.hidden||{})[d.id]||[]),row=h('div',undefined,'widget-parts');
  row.setAttribute('role','group');row.setAttribute('aria-label',d.title+': its parts');
  row.append(h('small','Shows:','muted'));
  for(const part of d.parts){
    const on=!off.has(part.id),b=btn(part.title,'chip widget-part',()=>{
      const next=new Set(off);if(on)next.add(part.id);else next.delete(part.id);
      const hid=Object.assign({},lay.hidden||{});if(next.size)hid[d.id]=d.parts.map(x=>x.id).filter(x=>next.has(x));else delete hid[d.id];
      return redo({...lay,hidden:hid});
    });
    b.setAttribute('aria-pressed',String(on));b.title=(on?'Take ':'Put back ')+part.title+(on?' off ':' on ')+d.title;
    if(on&&d.parts.length-off.size<=1){b.disabled=true;b.title='The last part shown stays: take '+d.title+' off to hide it all'}
    row.append(b);
  }
  return row;
}

/* ---- a copy of a widget, beside it (1.240.0): one of yours, or a shared one you may read. The copy is yours to change. ---- */
function mayCopy(w){return !!(state.may&&state.may.build&&state.count.mine<state.count.max&&w.usable&&state.ready)}
async function copyWidget(page,w){
  if(going)await going;
  const title=[...w.spec.title].slice(0,73).join('').trim()+' (copy)';   // whole characters: an emoji is two units
  take(await call(OP.save,{spec:Object.assign({},w.spec,{title}),page,beside:w.id}));
  if(arranger)arranger.touched(page);
  say('Added '+title);
}

/* ---- the builder ---- */
/* 1.240.0: start from a ready-made widget, or an empty one. A hub that offers none (an older one, or a role that reads none) goes straight on. */
function openReady(page){
  const ready=state.ready||[];if(!ready.length)return openBuilder(page,null);
  const {body}=frame('Build a widget','Start from one of these and change what you like, or from an empty one.'),ul=h('ul',undefined,'widget-ready');
  for(const r of [{text:'Choose everything yourself',spec:null},...ready]){
    const li=h('li'),b=btn(undefined,'widget-ready-one',()=>openBuilder(page,null,here(page,r.spec)));
    b.append(h('strong',r.spec?r.spec.title:'Empty'),h('small',r.text,'muted'));li.append(b);ul.append(li);
  }
  body.append(ul);
}
/* On a project's Overview a new widget is about that project until you say otherwise. */
function here(page,spec){return page==='project'&&spec&&(sourceOf(spec.source)||{filters:[]}).filters.includes('project')?Object.assign({},spec,{filters:Object.assign({},spec.filters,{project:THIS})}):spec}
function emptySpec(){const first=(state.sources||[])[0];return {kind:first?'data':'note',title:'',size:'small',source:first?first.id:'',filters:{},display:'',refresh:0,rows:5,links:[{label:'',url:''}],text:'',where:[],chart:'bars',by:'',measure:'',limits:null}}
/* What a chart may count by on a source: day (its rows carry a time) and its columns, but not one that only says how long ago. */
function countsBy(src){return [...(src.days?[['day','Day']]:[]),...(src.columns||[]).filter(c=>!NO_AMOUNT.has(c.id)).map(c=>[c.id,c.label])]}
async function openBuilder(page,w,from){
  const spec=Object.assign(here(page,emptySpec()),w||from?JSON.parse(JSON.stringify(w?w.spec:from)):{});
  if(!Array.isArray(spec.links)||!spec.links.length)spec.links=[{label:'',url:''}];
  if(!Array.isArray(spec.where))spec.where=[];
  spec.limits=Object.assign({way:'up'},spec.limits);
  let seenRows=[],fillers=[],wait=null;
  const later=()=>{clearTimeout(wait);wait=setTimeout(()=>show(),450)};   // the preview follows what you change
  const {body,actions}=frame(w?'Edit '+w.spec.title:'Build a widget',w?'':'It goes at the top of '+NAMES[page]+'. Only you see it'+(state.mode==='multi'?', unless an owner shares it':'')+'.');
  const form=h('form',undefined,'widget-builder'),preview=h('div',undefined,'widget-preview panel');
  const kinds=[['data','Live data from this hub'],['links','A list of links'],['note','A note']].filter(k=>k[0]!=='data'||(state.sources||[]).length);
  const kind=choose(kinds,spec.kind),title=h('input');title.maxLength=80;title.required=true;title.value=spec.title;title.placeholder='Saves this week';
  const size=choose([['small','Small'],['wide','Wide']],spec.size);
  const parts=h('div',undefined,'widget-builder-parts');
  form.append(field('What it shows',kind),field('Title',title),field('Size',size),parts);
  const projects=await names().catch(()=>new Map());
  const draw=()=>{
    parts.replaceChildren();
    if(kind.value==='data'){
      const src=choose(state.sources.map(s=>[s.id,s.label]),sourceOf(spec.source)?spec.source:state.sources[0].id);
      const about=h('small','','muted'),filters=h('div',undefined,'widget-builder-filters'),display=h('select'),rows=h('input'),refresh=choose(REFRESH.map(([v,t])=>[String(v),t]),String(spec.refresh||0));
      const where=h('fieldset',undefined,'widget-where-box'),chartBox=h('div',undefined,'widget-builder-chart'),limitBox=h('fieldset',undefined,'widget-where-box'),measure=h('select'),measureField=field('Adds up',measure);
      // 1.240.0: a number's limits, and for a source with amounts what to add up
      const drawLimits=()=>{
        limitBox.hidden=spec.display!=='number';if(limitBox.hidden)return;
        const row=h('div',undefined,'widget-limit-row'),way=choose([['up','At or above'],['down','At or below']],spec.limits.way||'up'),one=(k,name)=>{
          const i=h('input');i.type='number';i.min=0;i.step='any';i.inputMode='decimal';i.value=typeof spec.limits[k]==='number'?spec.limits[k]:'';i.placeholder='None';
          i.oninput=()=>{const n=parseFloat(i.value);if(Number.isFinite(n))spec.limits[k]=n;else delete spec.limits[k];later()};return field(name,i)};
        way.onchange=()=>{spec.limits.way=way.value;later()};
        row.append(field('When it is',way),one('warn','Warn at'),one('bad','Bad at'));
        limitBox.replaceChildren(h('legend','Limits (optional)'),row,h('small','The number shows a color, a mark and a word when it gets there.'+(spec.measure==='cost'?' In US dollars.':''),'muted'));
      };
      measure.onchange=()=>{spec.measure=measure.value;drawLimits();later()};
      rows.type='number';rows.min=1;rows.max=20;rows.value=spec.rows||5;
      const drawChart=()=>{
        chartBox.replaceChildren();const s=sourceOf(spec.source);
        if(spec.display!=='chart'||!s)return;
        const can=countsBy(s),kinds=Object.keys(CHART_NAMES).filter(k=>k==='line'?s.days:k==='donut'?can.some(c=>c[0]!=='day'):true);
        if(!kinds.includes(spec.chart))spec.chart=kinds[0];
        const pickChart=choose(kinds.map(k=>[k,CHART_NAMES[k]]),spec.chart);
        const allowed=can.filter(([k])=>spec.chart==='line'?k==='day':spec.chart==='donut'?k!=='day':true);
        if(!allowed.some(([k])=>k===spec.by))spec.by=allowed.some(([k])=>k===s.by)?s.by:(allowed[0]||[''])[0];
        const pickBy=choose(allowed,spec.by);pickBy.disabled=allowed.length<2;
        pickChart.onchange=()=>{spec.chart=pickChart.value;drawChart();later()};pickBy.onchange=()=>{spec.by=pickBy.value;later()};
        chartBox.append(field('Chart',pickChart),field('Count by',pickBy,spec.by==='day'?'Rows per day over the last '+((spec.filters.days)||DAYS_SHOWN)+' days.':'Rows per value'+(s.id==='saves'||s.id==='activity'||s.measures?', adding up their numbers.':'.')));
      };
      const drawWhere=()=>{
        where.replaceChildren(h('legend','Only rows where (optional)'));fillers=[];const s=sourceOf(spec.source),cols=(s&&s.columns)||[];
        if(!cols.length){where.hidden=true;spec.where=[];return}
        where.hidden=false;
        spec.where.forEach((w,i)=>{
          const row=h('div',undefined,'widget-where-row'),col=choose(cols.map(c=>[c.id,c.label]),cols.some(c=>c.id===w.column)?w.column:cols[0].id),how=choose(Object.entries(HOW_NAMES),w.how||'has'),val=h('input'),list=h('datalist');
          w.column=col.value;w.how=how.value;
          list.id='widget-values-'+(++listN);val.setAttribute('list',list.id);val.maxLength=120;val.value=w.value||'';val.placeholder='failed';
          const fillList=()=>{const at=cols.findIndex(c=>c.id===col.value),seen=new Set();list.replaceChildren();
            for(const r of seenRows){const x=(r.cells||[])[at];if(x!=null&&x!==''&&!seen.has(String(x))&&seen.size<30){seen.add(String(x));const o=h('option');o.value=String(x);list.append(o)}}};
          fillList();fillers.push(fillList);
          col.setAttribute('aria-label','Column '+(i+1));how.setAttribute('aria-label','How it matches '+(i+1));val.setAttribute('aria-label','Value '+(i+1));
          col.onchange=()=>{w.column=col.value;fillList();later()};how.onchange=()=>{w.how=how.value;later()};val.oninput=()=>{w.value=val.value;later()};
          row.append(col,how,val,list,btn('Remove','ghost',()=>{spec.where.splice(i,1);drawWhere();later()}));where.append(row);
        });
        if(spec.where.length<3)where.append(btn(spec.where.length?'Add another condition':'Add a condition','ghost',()=>{spec.where.push({column:cols[0].id,how:'has',value:''});drawWhere()}));
        where.append(h('small',spec.where.length?'A row stays when every condition holds. Case does not matter.':'Keep only some rows, such as Outcome contains failed.','muted'));
      };
      const redo=()=>{
        const s=sourceOf(src.value);spec.source=s.id;about.textContent=s.text;filters.replaceChildren();
        for(const k of s.filters){
          let input;const need=s.needs.includes(k);
          if(k==='project'){input=choose([['',need?'Choose a project':'Any project'],...(page==='project'||spec.filters.project===THIS?[[THIS,'This project (the one you look at)']]:[]),...[...projects].sort((a,b)=>a[1].localeCompare(b[1]))],spec.filters[k]||'');}
          else{input=h('input');input.value=spec.filters[k]||'';if(k==='days'){input.type='number';input.min=1;input.max=90;input.placeholder='14'}else input.maxLength=k==='path'?300:120}
          input.dataset.filter=k;input.required=need;
          input.oninput=input.onchange=()=>{const v=input.value.trim();if(v)spec.filters[k]=k==='days'?Number(v):v;else delete spec.filters[k];later()};
          const label={project:'Project',computer:'Computer (part of its name)',person:'Person (part of their name)',
            words:s.id==='audit'?'Words anywhere in an entry, its details too':'Words to look for',days:'Days',path:'File path, such as docs/notes.md'}[k]||k;
          filters.append(field(label+(need?'':' (optional)'),input));
        }
        for(const k of Object.keys(spec.filters))if(!s.filters.includes(k))delete spec.filters[k];
        display.replaceChildren();for(const v of s.displays){const o=h('option',DISPLAY_NAMES[v]||v);o.value=v;display.append(o)}
        display.value=s.displays.includes(spec.display)?spec.display:s.displays[0];spec.display=display.value;
        const adds=s.measures||[];measure.replaceChildren(...adds.map(v=>{const o=h('option',MEASURE_NAMES[v]||v);o.value=v;return o}));
        measureField.hidden=!adds.length;spec.measure=adds.includes(spec.measure)?spec.measure:adds[0]||'';measure.value=spec.measure;drawLimits();
        const ids=new Set((s.columns||[]).map(c=>c.id));spec.where=spec.where.filter(w=>ids.has(w.column));
        seenRows=[];drawWhere();drawChart();
      };
      src.onchange=()=>{if(!w)spec.filters=here(page,{source:src.value,filters:spec.filters}).filters;redo();later()};display.onchange=()=>{spec.display=display.value;drawChart();drawLimits();later()};rows.onchange=()=>{spec.rows=Number(rows.value)||5;later()};refresh.onchange=()=>{spec.refresh=Number(refresh.value)};
      parts.append(field('From',src,''),about,filters,measureField,field('Shown as',display),chartBox,limitBox,where,field('Rows',rows),field('Read it again',refresh));
      redo();
    }else if(kind.value==='links'){
      const list=h('div',undefined,'widget-builder-links');
      const paint=()=>{list.replaceChildren();spec.links.forEach((l,i)=>{
        const row=h('div',undefined,'widget-builder-link'),label=h('input'),url=h('input');
        label.placeholder='Label';label.maxLength=80;label.value=l.label||'';label.oninput=()=>{l.label=label.value};label.setAttribute('aria-label','Link '+(i+1)+' label');
        url.placeholder='https://…';url.type='url';url.maxLength=500;url.value=l.url||'';url.oninput=()=>{l.url=url.value};url.setAttribute('aria-label','Link '+(i+1)+' address');
        const drop=btn('Remove','ghost',()=>{spec.links.splice(i,1);if(!spec.links.length)spec.links.push({label:'',url:''});paint()});
        row.append(label,url,drop);list.append(row);
      })};
      paint();
      const more=btn('Add a link','ghost',()=>{if(spec.links.length<20){spec.links.push({label:'',url:''});paint()}});
      parts.append(h('p','Links open in a new tab. Only https:// addresses.','muted small-note'),list,more);
    }else{
      const text=h('textarea');text.rows=6;text.maxLength=4000;text.value=spec.text||'';text.oninput=()=>{spec.text=text.value};
      parts.append(field('Note',text,'Plain text. The hub checks it for secrets like any memory.'));
    }
  };
  kind.onchange=()=>{spec.kind=kind.value;draw();later()};title.oninput=()=>{spec.title=title.value;later()};size.onchange=()=>{spec.size=size.value};
  draw();
  const clean=()=>{
    const out={kind:spec.kind,title:spec.title.trim(),size:spec.size};
    if(spec.kind==='data'){
      Object.assign(out,{source:spec.source,filters:spec.filters,display:spec.display,refresh:spec.refresh||0,rows:spec.rows||5});
      const where=spec.where.filter(w=>w.column&&String(w.value||'').trim()).map(w=>({column:w.column,how:w.how||'has',value:String(w.value).trim()}));
      if(where.length)out.where=where;
      if(spec.display==='chart')Object.assign(out,{chart:spec.chart||'bars',by:spec.by||'day'});
      if(spec.measure)out.measure=spec.measure;
      if(spec.display==='number'&&['warn','bad'].some(k=>typeof spec.limits[k]==='number'))out.limits=Object.assign({},spec.limits);
    }
    else if(spec.kind==='links')out.links=spec.links.filter(l=>(l.url||'').trim()).map(l=>({label:(l.label||'').trim(),url:l.url.trim()}));
    else out.text=spec.text;
    return out;
  };
  let previewSeq=0;
  const show=async()=>{
    const mine=++previewSeq,s=clean(),body_=h('div',undefined,'widget-body');let view;
    try{view=s.kind==='data'?await dataView(about(s,pageKit?pageKit.project():''),r=>{if(mine===previewSeq){seenRows=r;for(const f of fillers)f()}}):s.kind==='links'?linksView(s.links):noteView(s.text||'')}
    catch(e){view=h('p','Could not read it: '+e.message,'muted small-note')}
    if(mine!==previewSeq)return;   // a newer preview is on its way
    body_.append(view);preview.replaceChildren(h('h2',s.title||'Preview'),body_);
  };
  body.append(form,h('h3','Preview'),preview);
  show();
  actions.prepend(btn('Preview','ghost',show));
  if(!w&&(state.ready||[]).length)actions.prepend(btn('Start from another','ghost',()=>openReady(page)));
  if(w&&w.mine){
    actions.prepend(btn('Delete','danger',async()=>{   // 1.214.0: your own widget goes at once, with Undo; a shared one still asks, since it leaves everyone's pages
      if(w.shared&&!await askYesNo({title:'Delete '+w.spec.title+'?',text:'It leaves every page it is on, including everyone\'s. You can undo this for a few seconds.',yes:'Delete widget',danger:true}))return;
      const got=take(await call(OP.del,{id:w.id,undo:true}));deleted(w.spec.title,got);openCustomize(page);
    }));
    if(state.may.share)actions.prepend(btn(w.shared?'Stop sharing':'Share with everyone','ghost',async()=>{
      take(await call('widget_share',{id:w.id,shared:!w.shared}));say(w.shared?'No longer shared':'Shared: everyone may add it to their pages');openCustomize(page);
    }));
  }
  const save=btn(w?'Save':'Save and add','primary',async()=>{
    if(!form.reportValidity())return;
    const args={spec:clean()};if(w)args.id=w.id;else args.page=page;
    const got=take(await call(OP.save,args));
    say(w?'Saved '+args.spec.title:'Added '+args.spec.title+' to '+NAMES[page]);openCustomize(page);
  });
  actions.append(save);
}

/* ---- For everyone (owners, multi-user hubs) ---- */
function hubPane(page,box){
  const s=state.settings;if(!s)return;
  const set=async(args,done)=>{take(await call('widgets_hub_set',args));if(done)say(done);openCustomize(page,'hub')};
  const build=h('input');build.type='checkbox';build.checked=!!s.members_build;
  const bl=h('label',undefined,'inline');bl.append(build,' People build their own widgets');
  build.onchange=()=>set({members_build:build.checked},build.checked?'People may build widgets':'Only owners build widgets now').catch(e=>say(e.message,true));
  box.append(h('h3','Building'),bl,h('p','Off: only owners build. Widgets people already built stay, and they still arrange their pages.','muted small-note'));
  const offer=h('fieldset',undefined,'widgets-offer');offer.append(h('legend',"What people may build on on their own page"));
  const ticks=[];
  for(const o of s.offerable){const c=h('input');c.type='checkbox';c.value=o.id;c.checked=s.member_sources.includes(o.id);ticks.push(c);const l=h('label',undefined,'inline');l.append(c,' '+o.label);offer.append(l)}
  offer.append(btn('Save','',()=>{const on=ticks.filter(c=>c.checked).map(c=>c.value);return set({member_sources:on.length===ticks.length?'all':on},'Saved what people build on')}));
  box.append(offer,h('p','Each reads with the person\'s own rights: their projects, their computers.','muted small-note'));
  // The layout people start with: for everyone or a group, on any page (people's own page too).
  box.append(h('h3','The layout people start with'),h('p',"Someone's own layout always wins. Only built-in and shared widgets go in it. A locked widget stays on everyone's page, whatever their layout.",'muted small-note'));
  const who=choose([['','Everyone'],...s.groups.map(g=>[g.id,'Group: '+g.name])],hubPick.who),where=choose(s.pages.map(p=>[p.id,p.id==='me'?"People's own page":p.name]),hubPick.page||page);
  if(!s.groups.some(g=>g.id===who.value))who.value='';
  const pickRow=h('div',undefined,'actions start');pickRow.append(field('For',who),field('Page',where));box.append(pickRow);
  const editor=h('div');box.append(editor);
  const drawEditor=()=>{
    hubPick.who=who.value;hubPick.page=where.value;
    const p=where.value,g=who.value,saved=g?((s.group_layouts[g]||{})[p]):s.default_layouts[p];
    const homes=(state.home||{})[p]||[],builtIn=[...homes.map(d=>d.id),...(ALL_BUILT_IN[p]||[])],cand=[...builtIn,...s.shared.map(w=>w.id)];
    const usual=i=>{const d=ownOf(p,i);return d&&d.w?{x:d.x||0,w:d.w,h:0}:{x:0,w:6,h:0}},at=i=>saved&&saved.place&&saved.place[i]||usual(i);
    const order=saved?saved.order.filter(i=>cand.includes(i)):homes.length?homes.filter(d=>d.start).map(d=>d.id):[...builtIn],size=saved&&saved.size||{},removed=new Set(saved?saved.removed||[]:[]);
    const rows=[...order,...cand.filter(i=>!order.includes(i))];
    const title=id=>{const w=s.shared.find(x=>x.id===id);return w?w.title+(w.plugin?' (from '+w.by+')':' (shared by '+w.by+')'):(homeOf(p,id)||{}).title||BUILT_IN_NAMES[id]||id};
    const on={},wide={},partOn={},list=h('ol',undefined,'widgets-order'),hid=saved&&saved.hidden||{};
    const saveStart=async(ordered)=>{
      const o=ordered.filter(i=>on[i].checked);
      const sizes={};for(const i of o)sizes[i]=wide[i].checked?'wide':'small';
      const hidden={};for(const [i,boxes] of Object.entries(partOn)){const offParts=boxes.filter(([,c])=>!c.checked).map(([k])=>k);if(offParts.length)hidden[i]=offParts}
      // 1.236.0: an arranged start layout keeps its places; ticking Wide or not sets that widget's width
      const place=JSON.parse(JSON.stringify(saved&&saved.place||{}));
      if(homes.length)for(const i of o)if(!place[i])place[i]=usual(i);
      for(const i of o)if(place[i]&&(place[i].w>6)!==wide[i].checked)Object.assign(place[i],wide[i].checked?{x:0,w:12}:{w:homes.length?6:4});
      await saveLayout({order:o,size:sizes,removed:builtIn.filter(i=>!on[i].checked),hidden,place});
    };
    const saveLayout=async layout=>{
      if(layout.place)for(const i of Object.keys(layout.place))if(!layout.order.includes(i))delete layout.place[i];
      const got=take(await call('widgets_hub_set',{page:p,group:g,layout}));
      say('Saved the layout people start with'+(got&&got.left_out&&got.left_out.length?'. Widgets you did not share stay out of it.':''));openCustomize(page,'hub');
    };
    rows.forEach((id,i)=>{
      const li=h('li',undefined,'widgets-order-row'),show=h('input'),big=h('input'),lock=h('input');
      show.type=big.type=lock.type='checkbox';
      show.checked=order.includes(id)||(!homes.length&&builtIn.includes(id)&&!removed.has(id));   // a built-in one neither placed nor taken off joins the end, but on Home
      big.checked=homes.length?at(id).w>6:(size[id]||(builtIn.includes(id)?'wide':'small'))==='wide';lock.checked=s.locked.includes(id);
      on[id]=show;wide[id]=big;
      const l1=h('label',undefined,'inline'),l2=h('label',undefined,'inline'),l3=h('label',undefined,'inline');
      l1.append(show,' '+title(id));l2.append(big,' Wide');l3.append(lock,' Locked');
      lock.onchange=()=>set({locked:lock.checked?[...s.locked,id]:s.locked.filter(x=>x!==id)},lock.checked?'Locked: it stays on everyone\'s page':'Unlocked').catch(e=>say(e.message,true));
      const acts=h('span',undefined,'row-actions');
      const up=btn('Up','ghost',()=>{const r=[...rows];[r[i-1],r[i]]=[r[i],r[i-1]];return saveStart(r)});up.disabled=i===0;up.setAttribute('aria-label','Move '+title(id)+' up');
      const down=btn('Down','ghost',()=>{const r=[...rows];[r[i+1],r[i]]=[r[i],r[i+1]];return saveStart(r)});down.disabled=i===rows.length-1;down.setAttribute('aria-label','Move '+title(id)+' down');
      acts.append(up,down,l2,l3);li.append(l1,acts);
      const parts=(state.parts||{})[id];
      if(builtIn.includes(id)&&parts&&parts.length){
        const row=h('div',undefined,'widget-parts');row.append(h('small','Shows:','muted'));partOn[id]=[];
        for(const part of parts){const c=h('input');c.type='checkbox';c.checked=!(hid[id]||[]).includes(part.id);partOn[id].push([part.id,c]);
          const l=h('label',undefined,'inline');l.append(c,' '+part.title);row.append(l)}
        li.append(row);
      }
      list.append(li);
    });
    const acts=h('div',undefined,'actions start');
    acts.append(btn('Save this start layout','',()=>saveStart(rows)));
    if(isFree(p)){const same=btn('Use the page as I arranged it','ghost',()=>saveLayout(JSON.parse(JSON.stringify(sendable(state.layouts[p])))));same.title='People start with '+NAMES[p]+' as you see it, with your built-in and shared widgets where you put them';acts.append(same)}
    if(saved)acts.append(btn('Clear it','ghost',()=>set({page:p,group:g,clear:true},'Cleared: '+(g?"that group starts with everyone's layout":'people start with the built-in layout'))));
    editor.replaceChildren(list,acts,h('p',saved?'Saved for '+(g?'this group':'everyone')+'. Ticked widgets show, top first; Locked applies on every page and for everyone.':'Not set: '+(g?"this group starts with everyone's layout.":'people start with the built-in layout.'),'muted small-note'));
  };
  who.onchange=drawEditor;where.onchange=drawEditor;drawEditor();
  // Shared widgets: any owner stops sharing any of them.
  box.append(h('h3','Shared widgets'));
  if(!s.shared.length)box.append(h('p','None yet. Share one of yours from its Edit.','muted small-note'));
  else{const l=h('div',undefined,'rows');for(const w of s.shared){const r=h('div',undefined,'token-row'),i=h('span',undefined,'row-info');i.append(h('strong',w.title),h('small','by '+w.by,'muted'));
    const a=h('span',undefined,'row-actions');a.append(btn('Stop sharing','ghost',async()=>{take(await call('widget_share',{id:w.id,shared:false}));say('No longer shared');openCustomize(page,'hub')}));r.append(i,a);l.append(r)}box.append(l)}
}

/* ---- start ---- */
window.AIHubWidgets=Object.freeze({place,off,hidden,watch,panels,arranged:isFree,shown:page=>idsOf(page),redraw:paint,load:()=>load(true),get ready(){return loading||load()}});
for(const p of Object.keys(BUILT_IN))area(p);
placeStatic();
if(pageKit)pageKit.host();
const begin=()=>load().then(placeStatic);
if(document.readyState==='complete')setTimeout(begin,0);else addEventListener('load',()=>setTimeout(begin,0));
})();
