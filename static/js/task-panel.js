/* The task panel (hub 1.213.0). Loaded after board.js and board-views.js, and before access-keys.js; it changes them only through
   boardShow (board.js asks it how to open the task) and by wrapping boardOpen, boardRefresh and view, the way board-views.js does.
   - On a wide window (1280 px and up), with the Board showing and no other pop-up open, a task opens as a side panel beside the board and
     not as a pop-up over it: the board stays usable and makes room, another card swaps what the panel shows, Escape or Close closes it,
     keyboard focus goes into the panel and back to the task's card, and a screen reader meets a region named Task details, not a modal.
     Anywhere else (a narrower window, a task opened from another page or from another pop-up) it is the pop-up it always was.
   - The footer keeps one main button for the likely next step, two or three common ones, and the rest under More (a menu button: arrow
     keys, Home, End, Escape, a press outside). Every button board.js and board-views.js made is still there, under the same name.
   - A reply being written stays with its task for this visit: redrawing the task, or looking at another one and coming back, keeps it,
     and the panel keeps its place when the same task is drawn again. So do the other boxes in it (hub 1.231.0: acceptance criteria, task
     group, a folder to allow, a note to a running agent), unless the hub's own text in one changed because you saved it.
   Every top-level name here starts with tp. Nothing here uses innerHTML. */
const TP_ID='board-task-dialog',TP_DOCK='(min-width:1280px)';
const TP_NAV=['Previous','Next'];
// The one main button: the first of these the task offers (Restart only when board.js marked it, which it does when settings changed).
const TP_MAIN=['Approve','Approve tools','Restart with current settings','Review again','Move to review','Resume'];
// The common ones, in the order they are worth the room; what is left goes under More.
const TP_COMMON=['Approve tools','Decline tools','Edit tools','Review again','Move to review','Edit','Mark done','Pause','Resume','Back to To do','Remove','Check again','Add as one task','Use again'];
const TP_OWN=['Save the list','Save changes','Back'];   // the tools list and the edit form (board-edit.js) have their own buttons: left as they are
const tpDrafts=typeof wdStore==='function'?wdStore('reply'):new Map();   // task id -> a reply not sent yet; 1.305.0: through a reload too (static/js/drafts.js)
const tpBoxes=new Map();   // task id -> what was typed or picked in its other boxes and not saved (hub 1.231.0)
let tpPressed='';   // the part of the panel whose button was pressed last
let tpTask='',tpInside=false,tpReshow=0,tpQuiet=false,tpMenuEsc=0;
function tpDialog(){return $(TP_ID)||null}
function tpIsModal(d){try{return !!d.matches(':modal')}catch(e){return false}}
function tpIsButton(n){return String(n&&(n.tagName||n.tag)||'').toLowerCase()==='button'}
/* ---- a panel beside the board, or a pop-up ---- */
// Pure (exported for the node test): beside the board only when there is room, the Board is the page, and nothing modal is open.
function tpMode(wide,onBoard,otherPopUp){return wide&&onBoard&&!otherPopUp?'docked':'modal'}
function tpWant(d){
  if(typeof bsTaskWant==='function'&&bsTaskWant())return bsTaskWant();   // held beside, or in the left half: static/js/beside.js
  const wide=typeof matchMedia==='function'&&!!matchMedia(TP_DOCK).matches;
  const other=document.querySelectorAll?[...document.querySelectorAll('dialog[open]')].some(x=>x!==d&&tpIsModal(x)):false;
  return tpMode(wide,typeof currentView==='undefined'||currentView==='board',other);
}
function tpSet(d,docked){
  d.classList.toggle('tp-docked',docked);
  // A region with a name of its own when it sits beside the board; the labelled dialog it always was when it is a pop-up.
  if(docked){d.setAttribute('role','complementary');d.setAttribute('aria-label','Task details');d.removeAttribute('aria-labelledby')}
  else{d.removeAttribute('role');d.removeAttribute('aria-label');d.setAttribute('aria-labelledby','board-task-title')}
  if(document.body&&document.body.classList)document.body.classList.toggle('tp-open',docked);
}
function tpParts(d){
  if(d.querySelector('.tp-x'))return;
  const head=d.querySelector('.dialog-head');if(!head)return;
  const x=el('button',undefined,'ghost sm tp-x');x.type='button';x.setAttribute('aria-label','Close task details');
  if(typeof icon==='function')x.append(icon('x'));else x.textContent='×';
  x.onclick=()=>shut(d);
  head.append(x);
}
function tpTitleFocus(){
  const t=$('board-task-title');if(!t)return;
  t.setAttribute('tabindex','-1');
  try{t.focus({preventScroll:true})}catch(e){}
  tpInside=true;
}
// board.js calls this (boardShow) where it used to call openDialog.
function tpShow(d){
  const want=tpWant(d);
  tpParts(d);
  if(d.open&&d._closing)d._closing=false;   // closing, and asked for again: it stays (shut() checks this before it closes)
  const body=$('board-task-body');
  let scroll=-1;
  if(d.open){
    // hub 1.226.0: a question (static/js/ask.js) is open over the task and waits for its answer. The task keeps the shape it has: a panel
    // turned into a pop-up now would open on top of the question and hide it.
    if(document.querySelectorAll&&[...document.querySelectorAll('dialog[open]')].some(x=>x!==d&&x.classList.contains('ask-dialog')))return;
    if((d.classList.contains('tp-docked')?'docked':'modal')===want)return;
    // The same task the other way (the window was resized across the width): closed and shown again, which is not a real close.
    scroll=body?body.scrollTop||0:0;
    tpReshow++;d.close();
  }
  tpSet(d,want==='docked');
  if(want==='docked'){
    d._closing=false;
    d.show();
    anim(d,[{opacity:0,transform:'translateX(24px)'},{opacity:1,transform:'none'}],{duration:240});
    tpTitleFocus();
  }else openDialog(d);
  if(scroll>=0&&body)body.scrollTop=scroll;
}
function tpCard(id){
  if(!id||!document.querySelectorAll)return null;
  return [...document.querySelectorAll('#board-panel .board-card, #board-panel .bt-open')].find(b=>b.dataset&&b.dataset.id===id)||null;
}
// The card whose task is open says so (aria-current), and shows it; cards are redrawn every few seconds, so this runs after each redraw.
function tpMark(id){
  if(!document.querySelectorAll)return;
  for(const b of document.querySelectorAll('#board-panel .board-card, #board-panel .bt-open')){   // 1.244.0: or the task's row in the table
    const on=!!id&&!!b.dataset&&b.dataset.id===id;
    b.classList.toggle('board-card-open',on);
    if(on)b.setAttribute('aria-current','true');else b.removeAttribute('aria-current');
  }
}
// The part of the panel a control stands in: the heading above it, without the state that may stand beside the heading's words.
function tpPart(n){
  const body=$('board-task-body');let x=n;
  while(x&&x.parentNode&&x.parentNode!==body&&!x.parentNode.classList?.contains('board-own'))x=x.parentNode;   // 1.323.0: the settings stand in a fold, each part under its own heading
  const box=x&&x.parentNode||body;for(;x;x=box.children[[...box.children].indexOf(x)-1])if(String(x.tagName||x.tag||'').toUpperCase()==='H3')return String((x.firstChild||x).textContent||'').trim();
  return '';
}
function tpControls(){
  const body=$('board-task-body');if(!body||!body.querySelectorAll)return [];
  const seen={};
  return [...body.querySelectorAll('input,select,textarea')].filter(n=>n.id!=='board-reply-text'&&n.type!=='file').map(n=>{
    const wrap=n.closest&&n.closest('label'),name=[tpPart(n),n.placeholder||(wrap?String((wrap.firstChild||wrap).textContent||'').trim():'')].join('\n');
    seen[name]=(seen[name]||0)+1;
    return {n,key:name+'\n'+seen[name],box:n.type==='checkbox'||n.type==='radio',get value(){return this.box?String(!!n.checked):n.value}};
  });
}
function tpBoxesKeep(){
  const kept=tpControls().filter(c=>c.n._tpWas!==undefined&&c.value!==c.n._tpWas).map(c=>({key:c.key,value:c.value,was:c.n._tpWas}));
  if(kept.length)tpBoxes.set(tpTask,kept);else tpBoxes.delete(tpTask);
}
function tpBoxesBack(id){
  const kept=new Map((tpBoxes.get(id)||[]).map(k=>[k.key,k]));
  for(const c of tpControls()){
    const k=kept.get(c.key);c.n._tpWas=c.value;
    if(!k||c.n.disabled||c.value===k.value)continue;
    // The hub's own value changed: saved from this part a moment ago, or a pick someone else changed. Typed text stays when it was neither.
    if(c.value!==k.was&&(tpPressed===tpPart(c.n)||c.box||String(c.n.tagName||c.n.tag).toUpperCase()==='SELECT'))continue;
    if(c.box)c.n.checked=k.value==='true';else c.n.value=k.value;
    const f=c.n.closest&&c.n.closest('details');if(f)f.open=true;
  }
  tpPressed='';
}
function tpKeep(){
  if(!tpTask)return;
  if(!$('board-task-body')?.querySelector('.board-tools-edit'))tpBoxesKeep();   // the tools list has boxes of its own: what was kept stays
  const box=$('board-reply-text');if(!box)return;   // not on show (the tools list): what was kept stays
  if(box.value&&box.value.trim())tpDrafts.set(tpTask,box.value);else tpDrafts.delete(tpTask);
}
function tpClosed(d){
  tpKeep();
  const id=tpTask,back=tpInside&&!tpQuiet;
  tpTask='';tpInside=false;tpQuiet=false;
  d.classList.remove('tp-docked');
  if(document.body&&document.body.classList)document.body.classList.remove('tp-open');
  tpMark('');
  if(!back||(typeof currentView!=='undefined'&&currentView!=='board'))return;
  // Focus was in the task: it goes back to that task's card, also when another card opened it first or the board redrew the card since.
  // A card that is gone is left to access-keys.js, which picks the next one and says why.
  const card=tpCard(id);
  if(card){try{card.focus({preventScroll:true})}catch(e){}}
}
/* ---- the footer: one main button, a few common ones, the rest under More ---- */
// Pure (exported for the node test). buttons: [{label, primary}] in the order they were made. Nothing is dropped: every label comes back
// once, as the main button, a shown one, one under More, Previous or Next, or Close.
function tpFooterPlan(buttons){
  const nav=buttons.filter(b=>TP_NAV.includes(b.label)).map(b=>b.label);
  const close=buttons.some(b=>b.label==='Close')?'Close':'';
  const rest=buttons.filter(b=>!TP_NAV.includes(b.label)&&b.label!=='Close');
  let main='';
  for(const l of TP_MAIN){const b=rest.find(x=>x.label===l);if(b&&(l!=='Restart with current settings'||b.primary)){main=l;break}}
  if(!main){const p=rest.find(b=>b.primary);if(p)main=p.label}   // a highlighted button this list does not know stays the main one
  const others=rest.filter(b=>b.label!==main).map(b=>b.label),room=main?2:3;
  let shown=others,more=[];
  if(others.length>room){
    shown=TP_COMMON.filter(l=>others.includes(l)).slice(0,room);
    for(const l of others){if(shown.length>=room)break;if(!shown.includes(l))shown.push(l)}   // room left: fill it in their own order
    more=others.filter(l=>!shown.includes(l));
    if(more.length===1){shown.push(more[0]);more=[]}   // a menu of one is only an extra press
    shown=others.filter(l=>shown.includes(l));
  }
  return {nav,main,shown,more,close};
}
// Pure (exported for the node test): what a key does in the open menu of n items with item i focused (-1: none).
function tpMenuKey(key,n,i){
  if(key==='Escape')return {close:true,focus:true};
  if(key==='Tab')return {close:true,focus:false};
  if(!n)return null;
  if(key==='ArrowDown')return {to:i<0||i>=n-1?0:i+1};
  if(key==='ArrowUp')return {to:i<=0?n-1:i-1};
  if(key==='Home')return {to:0};
  if(key==='End')return {to:n-1};
  return null;
}
function tpMenuPlace(wrap,menu){
  menu.classList.remove('tp-more-left');
  try{   // opens to the left of the button unless that would leave the panel
    const host=wrap.closest('dialog'),r=wrap.getBoundingClientRect(),h=host?host.getBoundingClientRect():{left:0};
    if(r.right-menu.offsetWidth<h.left+8)menu.classList.add('tp-more-left');
  }catch(e){}
}
function tpMore(items){
  const wrap=el('span',undefined,'tp-more'),b=el('button','More','sm tp-more-button'),menu=el('div',undefined,'tp-more-menu');
  b.type='button';b.id='board-task-more';b.setAttribute('aria-haspopup','menu');b.setAttribute('aria-expanded','false');b.setAttribute('aria-controls','board-task-more-menu');
  menu.id='board-task-more-menu';menu.setAttribute('role','menu');menu.setAttribute('aria-label','More actions');menu.hidden=true;
  for(const it of items){it.classList.remove('primary');it.classList.add('tp-item');it.setAttribute('role','menuitem');it.setAttribute('tabindex','-1');menu.append(it)}
  // hub 1.226.0: an item's action may ask a question (static/js/ask.js) and answer later. The menu closes and focus goes to More BEFORE the
  // action runs, so the question takes focus from a button that is still on show and can hand it back there; the item itself is hidden by then.
  for(const it of items){const act=it.onclick;if(typeof act==='function')it.onclick=function(e){show(false,true);return act.call(this,e)}}
  const list=()=>[...menu.children].filter(x=>!x.disabled);
  const show=(on,focus)=>{
    menu.hidden=!on;b.setAttribute('aria-expanded',String(!!on));
    if(on){tpMenuPlace(wrap,menu);const all=list(),to=focus==='last'?all[all.length-1]:all[0];if(to)to.focus()}
    else if(focus)b.focus();
  };
  wrap._menu=show;
  b.onclick=()=>show(menu.hidden,'first');
  b.onkeydown=e=>{if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();show(true,e.key==='ArrowUp'?'last':'first')}};
  menu.onkeydown=e=>{
    const all=list(),k=tpMenuKey(e.key,all.length,all.indexOf(document.activeElement));
    if(!k)return;
    if(k.close){
      if(k.focus){e.preventDefault();if(e.stopPropagation)e.stopPropagation();tpMenuEsc=Date.now()}   // Escape closes the menu, not the task
      show(false,k.focus);
    }else{e.preventDefault();if(all[k.to])all[k.to].focus()}
  };
  // A press on an item runs that button's own action (it keeps the handler board.js gave it); the menu closes behind it.
  menu.onclick=e=>{let t=e.target;while(t&&t!==menu&&!(t.getAttribute&&t.getAttribute('role')==='menuitem'))t=t.parentNode;if(t&&t!==menu)show(false,true)};
  if(wrap.addEventListener)wrap.addEventListener('focusout',e=>{if(!menu.hidden&&e.relatedTarget&&!wrap.contains(e.relatedTarget))show(false,false)});
  wrap.append(b,menu);
  return wrap;
}
function tpFooter(acts){
  if(acts.querySelector('.tp-more'))return;   // arranged already
  const btns=[...acts.children].filter(tpIsButton),kept=[...acts.children].filter(n=>!tpIsButton(n));
  if(btns.some(b=>TP_OWN.includes(b.textContent)))return;
  const plan=tpFooterPlan(btns.map(b=>({label:b.textContent,primary:b.classList.contains('primary')}))),by=l=>btns.find(b=>b.textContent===l);
  const out=[];
  plan.nav.forEach((l,i)=>{const b=by(l);b.classList.add('tp-nav');if(i===plan.nav.length-1)b.classList.add('tp-nav-end');out.push(b)});
  for(const l of plan.shown){const b=by(l);b.classList.remove('primary');out.push(b)}
  if(plan.more.length)out.push(tpMore(plan.more.map(by)));
  if(plan.main){const b=by(plan.main);b.classList.add('primary','tp-main');out.push(b)}
  if(plan.close)out.push(by(plan.close));
  acts.replaceChildren(...kept,...out);
  acts.classList.add('tp-footer');
}
/* ---- around each draw of a task (boardOpen) ---- */
function tpName(n){return {id:n.id||'',tag:String(n.tagName||n.tag||'').toLowerCase(),label:String((n.getAttribute&&n.getAttribute('aria-label'))||n.textContent||'').trim().slice(0,120)}}
function tpOnShow(n,d){for(let x=n;x&&x!==d;x=x.parentNode)if(x.hidden)return false;return !n.disabled}
function tpFind(d,name){
  if(name.id){const n=$(name.id);if(n&&d.contains(n)&&tpOnShow(n,d))return n}
  if(!name.label||!d.querySelectorAll)return null;
  return [...d.querySelectorAll('button,a,input,select,textarea,summary')].find(n=>tpName(n).tag===name.tag&&tpName(n).label===name.label&&tpOnShow(n,d))||null;
}
function tpBefore(id){
  const d=tpDialog(),open=!!(d&&d.open),state={same:open&&tpTask===id,scroll:0,inside:false,focus:null};
  if(!open)return state;
  tpKeep();
  const body=$('board-task-body');if(state.same&&body)state.scroll=body.scrollTop||0;
  const at=document.activeElement;
  if(at&&at!==document.body&&d.contains(at)){
    const item=at.getAttribute&&at.getAttribute('role')==='menuitem'&&$('board-task-more');   // pressed under More: More is what stays on show
    state.inside=true;state.focus=tpName(item||at);
  }
  return state;
}
function tpAfter(id,state){
  const d=tpDialog();if(!d||!d.open)return;
  tpTask=id;
  const acts=$('board-task-actions'),body=$('board-task-body'),box=$('board-reply-text'),draft=tpDrafts.get(id);
  if(acts&&typeof bsTaskButton==='function'){const b=bsTaskButton(id);if(b)acts.append(b)}   // Open beside (static/js/beside.js)
  if(acts)tpFooter(acts);
  if(box&&draft&&!box.value){box.value=draft;if(!state.same&&typeof wdBack==='function')(box.closest('label')||box).before(wdBack(()=>{tpDrafts.delete(id);box.value='';box.focus()}))}
  try{tpBoxesBack(id)}catch(e){}
  if(body)body.scrollTop=state.same?state.scroll:0;   // the same task keeps its place; another one starts at its top
  tpMark(id);
  // Focus: what was pressed in the task is gone with the old drawing, so the same control in the new one takes it, else the title. A card
  // pressed on the board while the panel is open moves focus into the panel, as opening it did.
  const at=document.activeElement;
  if(at&&at!==document.body&&d.contains(at))return;
  if(!state.inside&&(state.still||!d.classList.contains('tp-docked')))return;   // still (1.323.0): drawn again by itself, so the focus stays where the person is
  const to=state.inside&&state.focus?tpFind(d,state.focus):null;
  if(to){try{to.focus({preventScroll:true})}catch(e){}tpInside=true}else tpTitleFocus();
}
{
  const wrap=(name,fn)=>{const f=window[name];if(typeof f==='function')window[name]=fn(f)};
  wrap('boardOpen',f=>async function(id,...a){
    let state={same:false,scroll:0,inside:false,focus:null};
    try{state=tpBefore(id);state.still=!!a[0]?.still}catch(e){}
    const r=await f.call(this,id,...a);
    if(r===false)return r;   // 1.231.0: another task was asked for meanwhile, nothing was drawn
    try{tpAfter(id,state)}catch(e){}
    return r;
  });
  wrap('boardRefresh',f=>async function(...a){const r=await f.apply(this,a);try{const d=tpDialog();if(d&&d.open&&tpTask)tpMark(tpTask)}catch(e){}return r});
  // Leaving the Board closes the panel beside it (a pop-up cannot be left open: the page under it does not react).
  wrap('view',f=>function(name,...a){
    try{const d=tpDialog();if(name!=='board'&&d&&d.open&&d.classList.contains('tp-docked')&&!(typeof bsHeld==='function'&&bsHeld(d))){tpQuiet=true;d._closing=false;document.body.classList.remove('tp-open');d.close()}}catch(e){}
    return f.call(this,name,...a);
  });
  if(typeof document!=='undefined'&&document.addEventListener){
    // Registered before access-keys.js, so a close that is only the panel changing shape stops here.
    document.addEventListener('close',e=>{
      const d=e.target;if(!d||d.id!==TP_ID)return;
      if(tpReshow>0){tpReshow--;e.stopImmediatePropagation();return}
      tpClosed(d);
    },true);
    // Escape in the More menu closed the menu: the pop-up under it stays.
    document.addEventListener('cancel',e=>{if(e.target&&e.target.id===TP_ID&&Date.now()-tpMenuEsc<300){e.preventDefault();e.stopImmediatePropagation()}},true);
    document.addEventListener('click',e=>{const t=e.target,b=t&&t.closest&&t.closest('button'),body=$('board-task-body');if(b&&body&&body.contains(b))tpPressed=tpPart(b);else if(b&&tpDialog()?.contains(b))tpPressed=''},true);
    document.addEventListener('focusin',e=>{const d=tpDialog();if(d&&d.open)tpInside=d.contains(e.target)});
    document.addEventListener('input',e=>{const t=e.target;if(!t||t.id!=='board-reply-text'||!tpTask)return;if(t.value&&t.value.trim())tpDrafts.set(tpTask,t.value);else tpDrafts.delete(tpTask)});
    document.addEventListener('click',e=>{const m=$('board-task-more-menu'),w=m&&m.parentNode;if(w&&!m.hidden&&!w.contains(e.target)&&typeof w._menu==='function')w._menu(false,false)});
    // A panel beside the board is not a modal, so the browser does not close it on Escape: this does, unless something else took the key
    // (a menu, a search box being cleared), another pop-up is open over it, or the person is typing somewhere else on the board.
    document.addEventListener('keydown',e=>{
      if(e.key!=='Escape'||e.defaultPrevented||e.isComposing)return;
      const d=tpDialog();if(!d||!d.open||d._closing||!d.classList.contains('tp-docked'))return;
      if([...document.querySelectorAll('dialog[open]')].some(x=>x!==d&&tpIsModal(x)))return;
      const t=e.target;
      if(typeof accQueryBox==='function'&&accQueryBox(t))return;
      if(typeof bsHeld==='function'&&bsHeld(d)&&!d.contains(t))return;   // held beside: Escape at the left is for the left
      if(t&&!d.contains(t)&&/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName||''))return;
      e.preventDefault();shut(d);
    });
    if(typeof matchMedia==='function'){
      const q=matchMedia(TP_DOCK),turn=()=>{const d=tpDialog();if(d&&d.open&&!d._closing)tpShow(d)};
      if(q.addEventListener)q.addEventListener('change',turn);else if(q.addListener)q.addListener(turn);
    }
  }
}
