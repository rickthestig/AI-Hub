/* Move the board's cards (hub 1.239.0; docs/agent-board.md, "Your own order"). Loaded after board-views.js; it wraps boardCard to put one small
   button (⠿) beside each open card, and board.js calls baFoldGrip, baDrawn and baHolding. The ways are those of Arrange on Home
   (static/js/widgets-arrange.js):
   - Mouse, finger or pen: drag ⠿. In To do a line shows where the card lands; that is its place in the order the hub hands tasks out, kept by
     the hub (board_task_place, hubstore/board_places.py). A task group moves as one, an item's tasks move inside their item, and the item
     moves whole by its heading. Over another column the card says what letting go does there, or why it cannot go there: only the moves the
     hub already has, each with the question it always asked. The list and the page scroll near their edges; Escape puts the card back.
   - Keys, on ⠿: up and down move it one place, left and right go to the column beside it, Enter opens the menu. Each step is said.
   - The menu (press ⠿) does all of that without dragging, and sets the priority.
   Every change of place or priority offers Undo. The board is not redrawn while a card or its ⠿ is held, and moves go to the hub one at a time, in
   the order you made them.
   A task group goes out with its first task, so it stands where that one stands (goes_with in the hub's answer).
   Every top-level name here starts with ba. Nothing here uses innerHTML. */
const BA_SLOP=5,BA_EDGE=48;
let baHold=null,baOpen=null,baToast=null;   // the card held, the open menu, and the last move's message
let baTurns=Promise.resolve(),baMoves=0,baLate=false;   // the moves on their way, how many the hub has answered, and an order that waits for the held card
function baHolding(moving){return !!baHold&&(!moving||baHold.live)}
// The next move waits for the ones before it: each says where from the order they leave.
function baTurn(fn){const r=baTurns.then(fn);baTurns=r.catch(()=>{});return r}
function baMayPlace(){return typeof portalMay!=='function'||portalMay('board_task_place')}
function baMay(){return baMayPlace()&&(typeof portalMay!=='function'||portalMay('board_task_set'))}
function baTitle(id){return boardTasks.get(id)?.title||'The task'}
/* ---- the order, as the column shows it ---- */
// Pure (exported for the node test). The waiting tasks in line, as lists of units: one list for each item, a task group is one unit.
function baLists(rows,order){
  const lists=[],line=new Set(order||[]);
  for(const t of rows){
    if(!line.has(t.id))continue;   // it waits for your yes, or an older hub
    const item=t.product||'',group=boardGroupOf(t);let l=lists.find(x=>x.item===item);if(!l)lists.push(l={item,units:[]});
    const u=group&&l.units.find(x=>x.group===group);if(u)u.ids.push(t.id);else l.units.push({group,ids:[t.id]});
  }
  return lists;
}
// Pure: what to ask for so that unit i of a list stands at place k (counted without it), or null when that is where it is.
function baWhere(units,i,k){
  const left=units.filter((_,n)=>n!==i);k=Math.max(0,Math.min(left.length,k));
  if(k===i||!left.length)return null;
  return k?{ids:units[i].ids,after:left[k-1].ids[left[k-1].ids.length-1]}:{ids:units[i].ids,before:left[0].ids[0]};
}
// Pure: the same for a whole item among the items: before the first task of the one that comes next, or at the end. ids: all its tasks in line,
// where a filter shows only some of them.
function baWhereItem(lists,i,k,ids=lists[i].units.flatMap(u=>u.ids)){
  const left=lists.filter((_,n)=>n!==i);k=Math.max(0,Math.min(left.length,k));
  if(k===i||!left.length)return null;
  return k<left.length?{ids,before:left[k].units[0].ids[0]}:{ids,last:true};
}
function baRows(all){
  const b=boardLast;if(!b||!b.queue)return [];
  const rows=b.columns.todo||[];return boardInLine(!all&&typeof bfOn==='function'&&bfOn()?rows.filter(bfFits):rows);
}
function baItemIds(item){return (baLists(baRows(true),boardLast?.queue?.order).find(l=>l.item===item)?.units||[]).flatMap(u=>u.ids)}   // the filter's or not
function baLine(){return (boardLast?.queue?.order||[]).filter(id=>boardTasks.has(id))}   // the runs of repeating jobs have their own part of the page
function baFind(id){   // where a waiting task stands: its list, its unit, and the lists around it
  const lists=baLists(baRows(),boardLast?.queue?.order),n=lists.findIndex(l=>l.units.some(u=>u.ids.includes(id)));
  return n<0?null:{lists,n,units:lists[n].units,i:lists[n].units.findIndex(u=>u.ids.includes(id))};
}
/* ---- another column: the move the hub has for it, or why there is none ---- */
function baTo(t,col){
  if(col===t.status)return {same:true};
  if(t.circle?.waits)return {why:'It is paused because it goes in circles. Open it and say how it goes on.'};   // hub 1.267.0
  if(col==='underway')return {why:t.status==='todo'?'The hub hands it to an agent by itself. Put it first in To do to have it go next.':'An agent takes it from To do. To send it back to work with your words, open it and reply.'};
  if(col==='needs_you')return {why:'Tasks come to Needs you by themselves, when they wait for you.'};
  if(t.kind!=='task')return {why:'An item moves with its tasks.'};
  if(col==='review'){
    if(boardCanMove(t))return {label:'Move to review',run:()=>boardMoveToReview(t.id,baRefresh)};
    if(t.status==='needs_you'&&t.result)return {label:'Review again',run:async()=>{await api('board_task_set',{id:t.id,status:'review'});notice('Sent back for review.');await baRefresh()}};
    return {why:t.status==='underway'?'No computer is running it now, so there is no work to hand to a reviewer.':'It has no finished work to review yet.'};
  }
  if(t.status==='needs_you')return {label:'Back to To do',run:async()=>{if(typeof boardCloudAgain==='function'&&!await boardCloudAgain(t))return;await api('board_task_set',{id:t.id,status:'todo'});notice('Back in To do: the board hands it out again.');await baRefresh()}};
  if(typeof boardInCloud==='function'&&boardInCloud(t))return {why:'It is in the cloud. Press Stop on the card first.'};   // hub 1.247.0
  if(t.status==='underway'&&t.handoff)return {label:'Stop it and send it again',run:async()=>{if(await boardRestart(t.id))await baRefresh()}};
  return {why:'Its work is being reviewed. Open it to reply to its agent, or to cancel it.'};
}
async function baRefresh(){while(typeof boardBusy!=='undefined'&&boardBusy)await new Promise(r=>setTimeout(r,50));await boardRefresh()}   // one under way read the board before this change
function baSay(text){const n=$('ba-said');if(n)n.textContent=text}
/* ---- a new place ---- */
function baTook(got){   // the hub's answer, drawn at once
  baMoves++;
  if(boardLast&&got)boardLast.queue={order:got.order,next:got.next,runs_ahead:got.runs_ahead,goes_with:got.goes_with,placed:got.placed};
  if(baHold)baLate=true;else if(boardLast)boardDraw();   // the held card stays where it was picked up: drawn when it is let go
}
const baLimit=()=>typeof portalDeadline==='function'?portalDeadline(20000):undefined;   // a hub that never answers does not hold up the next move
async function baPlace(args,text){
  if(!args)return false;
  try{
    const got=await api('board_task_place',args,baLimit());baTook(got);baSay(text);
    if(baToast&&baToast.isConnected&&baToast._leave)baToast._leave(false);   // one message for a row of steps; Undo takes back the last
    baToast=notice(text,false,{ms:10000,action:{label:'Undo',run:()=>baTurn(async()=>{
      try{baTook(await api('board_task_place',{undo:got.undo},baLimit()))}catch(e){baRefresh();throw e}   // somebody moved it again since
      baSay('Undone.');notice('It is back where it was.')})}});
    return true;
  }catch(e){
    notice(e.message,true);baSay(e.message);baRefresh();return false;
  }
}
function baPlaced(ids,name){   // said once it is there
  const order=baLine();return `${name} is ${order.indexOf(ids[0])+1} of ${order.length} in line.`;
}
function baPut(args,name){return args&&baTurn(()=>baPutNow(args,name))}
async function baPutNow(args,name){
  const text=args.first?name+' goes first.':args.last?name+' goes last.':args.before?`${name} goes before "${baTitle(args.before)}".`:`${name} goes after "${baTitle(args.after)}".`;
  if(!await baPlace(args,text))return;
  baSay(text+' '+baPlaced(args.ids,'It'));
  baButton(args.ids[0])?.closest('[data-id]').scrollIntoView({block:'nearest'});
}
function baStep(id,by){return baTurn(()=>baStepNow(id,by))}   // one place up or down in its own list
function baStepNow(id,by){
  const at=baFind(id);if(!at)return baSay(boardTasks.get(id)?.status==='todo'?'It waits for your yes before it stands in line.':'Only To do has an order. Left and right go to another column.');
  const to=baWhere(at.units,at.i,at.i+by),item=at.lists[at.n].item,where=item?baTitle(item):'';
  if(!to)return baSay((by<0?'Already the first':'Already the last')+(where&&at.lists.length>1?' of '+where+'. The heading of '+where+' moves the whole item.':'.'));
  return baPutNow(to,baName(at.units[at.i]));
}
function baName(u){return u.group&&u.ids.length>1?'Task group '+u.group:'"'+baTitle(u.ids[0])+'"'}
function baItemName(item){return item?'"'+baTitle(item)+'"':'Tasks on their own'}
const BA_YES='Its tasks wait for your yes before they stand in line.';
function baStepItem(item,by){return baTurn(()=>baStepItemNow(item,by))}
function baStepItemNow(item,by){
  const lists=baLists(baRows(),boardLast?.queue?.order),i=lists.findIndex(l=>l.item===item);if(i<0)return baSay(BA_YES);
  const to=baWhereItem(lists,i,i+by,baItemIds(item));if(!to)return baSay(by<0?'Already the first.':'Already the last.');
  return baPutNow(to,baItemName(item));
}
async function baAside(id,by){   // the column beside it, by key
  const t=boardTasks.get(id),k=BOARD_OPEN_COLS.findIndex(c=>c[0]===t?.status),to=BOARD_OPEN_COLS[k+by];if(!t||k<0||!to)return notice('There is no column there.');   // 1.307.0: on screen too, not only spoken
  const move=baTo(t,to[0]);if(move.why)return notice(to[1]+': '+move.why);
  await move.run();
}
async function baReset(ids){await baTurn(()=>baPlace({ids,reset:true},ids.length?'Back in the hub\'s own order.':'To do is in the hub\'s own order again.'))}
/* ---- the button on a card, and on an item's heading ---- */
function baGrip(label){
  const b=el('button',undefined,'ba-grip');b.type='button';
  const dots=el('span','⠿');dots.setAttribute('aria-hidden','true');b.append(dots);
  b.setAttribute('aria-label',label);b.setAttribute('aria-haspopup','menu');b.title='Drag to move, press for the menu';
  return b;
}
function baCard(node,t){
  if(!['todo','underway','review','needs_you'].includes(t.status)||!boardTasks.has(t.id)||!baMay())return node;   // a repeating job's run is not in the columns: the hub orders those
  const w=node.classList.contains('board-card-wrap')?node:null;if(!w)return node;
  const b=baGrip((t.kind==='product'?'Set the priority of ':'Move or set the priority of ')+t.title);
  b.onclick=()=>baMenu(b,t.id);
  b.onkeydown=e=>{
    const by={ArrowUp:-1,ArrowDown:1,ArrowLeft:-1,ArrowRight:1}[e.key];if(!by||t.kind!=='task'||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey)return;
    e.preventDefault();run(()=>/Up|Down/.test(e.key)?baStep(t.id,by):baAside(t.id,by))();
  };
  if(t.kind==='task')b.addEventListener('pointerdown',e=>baDown(e,{id:t.id}));else{b.classList.add('ba-still');b.title='Set its priority'}
  w.classList.add('ba-has');w.append(b);
  return node;
}
function baFoldGrip(sum,item,name){
  if(!baMay())return;
  const b=baGrip('Move '+name);b.dataset.item=item;b.classList.add('ba-fold-grip');
  b.onclick=e=>{e.preventDefault();e.stopPropagation();baMenu(b,null,item)};   // a press on the heading itself still folds it
  b.onkeydown=e=>{const by={ArrowUp:-1,ArrowDown:1}[e.key];if(!by||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey)return;e.preventDefault();run(()=>baStepItem(item,by))()};
  b.addEventListener('pointerdown',e=>baDown(e,{item}));
  sum.append(b);
}
/* What the card shows about its place: Next, a priority that is not Normal, and a place of yours. */
function baMarks(t){
  const q=boardLast?.queue,out=[];
  if(q&&t.status==='todo'){
    if(q.next===t.id)out.push(['Next','next',q.runs_ahead?'The first to go, after '+countNoun(q.runs_ahead,'repeating run'):'The first to go once an agent is free']);
    if(q.placed&&q.placed[t.id])out.push(['Placed by '+(['','web','you'].includes(q.placed[t.id].by)?'you':q.placed[t.id].by),'own','It keeps this place until its work is finished or it is reset'+(q.placed[t.id].last?'; what comes in later goes before it':'')]);
  }
  if(t.priority===1||t.priority===3)if(!['done','cancelled'].includes(t.status))out.push(['Priority: '+(t.priority===1?'First':'Later'),'prio','']);
  return out;
}
/* ---- the menu ---- */
function baMenuShut(focus){
  const m=baOpen;if(!m)return;baOpen=null;
  m.menu.remove();for(const [type,fn] of m.on)removeEventListener(type,fn,true);
  const b=m.button();if(b){b.setAttribute('aria-expanded','false');if(focus)b.focus({preventScroll:true})}
}
function baButton(id,item){return [...document.querySelectorAll('#board-panel .ba-grip')].find(b=>id?b.closest('[data-id]')?.dataset.id===id:b.dataset.item===item)||null}   // a redraw may have made a new one
function baMenu(opener,id,item){
  if(baOpen){const same=baOpen.key===(id||'item:'+item);baMenuShut(true);if(same)return}
  const t=id?boardTasks.get(id):null;if(id&&!t)return;
  const menu=el('div',undefined,'hc-menu ba-menu'),kids=t&&t.kind==='product'?beWaiting(t):0;let also=kids>0;
  menu.setAttribute('role','menu');menu.setAttribute('aria-label',t?t.title:'Move '+(item?baTitle(item):'the tasks on their own'));
  const head=text=>{const h=el('div',text,'ba-menu-head muted');h.setAttribute('role','presentation');menu.append(h)};
  const add=(label,fn,{role='menuitem',on,off}={})=>{
    const b=el('button',label,'hc-menu-item');b.type='button';b.tabIndex=-1;b.setAttribute('role',role);
    if(on!==undefined)b.setAttribute('aria-checked',String(!!on));
    if(off){b.setAttribute('aria-disabled','true');b.classList.add('ba-off')}
    b.onclick=run(async()=>{if(off)return;if(role==='menuitemcheckbox'){also=!also;b.setAttribute('aria-checked',String(also));return}baMenuShut(true);await fn()});
    menu.append(b);return b;
  };
  if(t){
    head('Priority');
    for(const [v,word] of BOARD_PRIORITY)add(word,()=>bePriority(id,+v,also),{role:'menuitemradio',on:String(t.priority)===v});
    if(kids)add('Also its '+(kids===1?'waiting task':kids+' waiting tasks'),null,{role:'menuitemcheckbox',on:true});
  }
  const q=boardLast?.queue;
  if(t&&t.kind==='task'&&q&&q.order.includes(id)){
    const at=baFind(id),unit=at?at.units[at.i]:{ids:[id],group:''},name=baName(unit);
    const line=baLine();head('In line: '+(line.indexOf(id)+1)+' of '+line.length);
    add('First of all',()=>baPut({ids:unit.ids,first:true},name),{off:q.order[0]===unit.ids[0]&&!!q.placed[id]});
    if(at)add('Up one',()=>baStep(id,-1),{off:!at.i});
    if(at)add('Down one',()=>baStep(id,1),{off:at.i===at.units.length-1});
    add('Last of all',()=>baPut({ids:unit.ids,last:true},name),{off:q.order[q.order.length-1]===unit.ids[unit.ids.length-1]&&!!q.placed[id]?.last});
    if(q.placed[id])add("Back to the hub's own order",()=>baReset(unit.ids));
  }
  if(!t){
    const lists=baLists(baRows(),q?.order),i=lists.findIndex(l=>l.item===item),l=lists[i];if(!l){baSay(BA_YES);notice(BA_YES);return}
    const ids=baItemIds(item),name=baItemName(item),hid=ids.length-l.units.flatMap(u=>u.ids).length;
    head(countNoun(ids.length,'waiting task')+', moved together'+(hid?' ('+hid+' not on show)':''));
    add('First of all',()=>baPut({ids,first:true},name));
    add('Up one',()=>baStepItem(item,-1),{off:!i});
    add('Down one',()=>baStepItem(item,1),{off:i===lists.length-1});
    add('Last of all',()=>baPut({ids,last:true},name),{off:i===lists.length-1});
    if(ids.some(x=>q.placed[x]))add("Back to the hub's own order",()=>baReset(ids.filter(x=>q.placed[x])));
  }
  if(t&&t.kind==='task'){
    const moves=BOARD_OPEN_COLS.map(([k])=>baTo(t,k)).filter(m=>m.run);
    if(moves.length)head('Move');for(const m of moves)add(m.label,m.run);
  }
  const all=()=>[...menu.querySelectorAll('button')];
  menu.addEventListener('keydown',e=>{
    const list=all(),i=list.indexOf(document.activeElement),to={ArrowDown:(i+1)%list.length,ArrowUp:(i-1+list.length)%list.length,Home:0,End:list.length-1}[e.key];
    if(e.key==='Escape'){e.preventDefault();e.stopPropagation();baMenuShut(true)}
    else if(e.key==='Tab')baMenuShut(true);
    else if(to!==undefined){e.preventDefault();list[to].focus()}
  });
  const m=baOpen={menu,key:id||'item:'+item,button:()=>opener.isConnected?opener:baButton(id,item),on:[]};
  const on=(type,fn)=>{addEventListener(type,fn,true);m.on.push([type,fn])};
  on('pointerdown',e=>{if(!menu.contains(e.target)&&!m.button()?.contains(e.target))baMenuShut(false)});
  on('scroll',e=>{if(!menu.contains(e.target)&&innerWidth>600)baMenuShut(false)});
  on('resize',()=>baMenuShut(false));
  opener.setAttribute('aria-expanded','true');document.body.append(menu);
  if(innerWidth>600){   // under the button, inside the window; a phone has it as a sheet at the bottom (the style of .hc-menu)
    const r=opener.getBoundingClientRect(),w=menu.offsetWidth,h=menu.offsetHeight;
    menu.style.left=Math.max(8,Math.min(innerWidth-w-8,r.right-w))+'px';menu.style.top=Math.max(8,r.bottom+h+12>innerHeight?r.top-h-6:r.bottom+6)+'px';
  }
  (menu.querySelector('[aria-checked=true]')||all()[0])?.focus({preventScroll:true});
}
/* ---- holding a card ---- */
function baDown(e,what){
  if(baHold&&!baHold.live&&e.isPrimary!==false)baRelease();   // its end never reached the page
  if(baHold||e.button||e.isPrimary===false||(what.id&&boardTasks.get(what.id)?.kind!=='task'))return;
  baHold={...what,pointer:e.pointerId,x:e.clientX,y:e.clientY,from:[e.clientX,e.clientY],grip:e.currentTarget,live:false};
  addEventListener('pointermove',baMove,{passive:false});addEventListener('pointerup',baUp);addEventListener('pointercancel',baCancel);addEventListener('keydown',baKey,true);
}
function baIds(n){return [...(n.dataset.id?[n]:n.querySelectorAll('.board-card-wrap[data-id]'))].map(x=>x.dataset.id)}
function baLift(){
  const h=baHold,g=h.grip;baMenuShut(false);
  h.node=h.id?g.closest('.board-group')||g.closest('.board-card-wrap'):g.closest('.board-fold');
  h.t=h.id?boardTasks.get(h.id):null;if(!h.node?.parentNode||(h.id&&!h.t)){baRelease();baRefresh();return}   // the card left the page meanwhile
  h.at=h.id?baFind(h.id):null;h.list=h.node.parentNode;
  const line=new Set(boardLast?.queue?.order||[]);
  // The others it can stand between: the units of its own list that are in line, on show.
  h.mates=h.id?(h.at?[...h.list.children].filter(n=>n!==h.node&&(n.classList.contains('board-group')||n.classList.contains('board-card-wrap'))&&baIds(n).some(x=>line.has(x))):[])
    :[...h.list.children].filter(n=>n!==h.node&&n.classList.contains('board-fold'));
  h.live=true;h.key='';
  h.mark=el('div',undefined,'ba-landing');h.mark.setAttribute('aria-hidden','true');
  h.ghost=el('div',undefined,'ba-ghost');h.ghost.setAttribute('aria-hidden','true');
  h.ghost.append(el('strong',h.id?(h.node.classList.contains('board-group')?'Task group '+h.t.group:h.t.title):h.item?baTitle(h.item):'Tasks on their own'),h.hint=el('small',''));
  document.body.append(h.ghost);h.node.classList.add('ba-held');document.body.classList.add('ba-dragging');
  try{g.setPointerCapture(h.pointer)}catch(x){}
  addEventListener('click',baSwallow,true);
  h.frame=requestAnimationFrame(baTick);
}
function baSwallow(e){e.stopPropagation();e.preventDefault()}   // letting go is not a press
function baMove(e){
  const h=baHold;if(!h||e.pointerId!==h.pointer)return;
  if(e.pointerType==='mouse'&&e.buttons===0)return baCancel();   // it was let go where the page could not see it
  h.x=e.clientX;h.y=e.clientY;
  if(!h.live){if(Math.hypot(h.x-h.from[0],h.y-h.from[1])<BA_SLOP)return;baLift();if(!baHold)return}
  if(e.cancelable)e.preventDefault();
}
function baTick(){
  const h=baHold;if(!h||!h.live)return;
  const near=(v,a,b)=>v<a+BA_EDGE?v-a-BA_EDGE:v>b-BA_EDGE?v-b+BA_EDGE:0,pace=d=>Math.max(-16,Math.min(16,d/3));
  const col=baOver(h.x,h.y),box=col&&col.querySelector('.board-list');
  if(box&&box.scrollHeight>box.clientHeight+1){const r=box.getBoundingClientRect(),d=near(h.y,Math.max(r.top,0),Math.min(r.bottom,innerHeight));if(d)box.scrollTop+=pace(d)}
  const page=near(h.y,0,innerHeight);if(page)scrollBy(0,pace(page));
  baFollow();h.frame=requestAnimationFrame(baTick);
}
function baOver(x,y){return [...document.querySelectorAll('#board-panel .board-col')].find(c=>{const r=c.getBoundingClientRect();return x>=r.left&&x<=r.right&&y>=r.top&&y<=r.bottom})||null}
/* Where it would land if they let go now, and what that means in words. */
function baFollow(){
  const h=baHold,col=baOver(h.x,h.y),to=col?col.dataset.col:'';let drop=null,hint='',before;
  const own=h.id?h.t.status:'todo';
  if(!col)hint='Let go here to leave it where it is';
  else if(to!==own){
    if(!h.id)hint='An item moves inside To do';
    else{const m=baTo(h.t,to);if(m.run){drop={run:m.run};hint='Let go: '+m.label}else hint=m.why}
  }
  else if(own!=='todo')hint='Only To do has an order';
  else if(h.id&&!h.at)hint='It waits for your yes before it stands in line';
  else if(!h.id&&!baItemIds(h.item).length)hint=BA_YES.replace('.','');
  else{
    const r=h.list.getBoundingClientRect(),inside=!h.list.classList.contains('board-fold')||(h.y>=r.top-12&&h.y<=r.bottom+12);
    if(!inside)hint='It moves inside '+(h.t.product?baTitle(h.t.product):'Tasks on their own')+'. That heading moves the whole item';
    else if(!h.mates.length)hint='Nothing else to put it before or after';
    else{
      const k=h.mates.filter(n=>{const m=n.getBoundingClientRect();return h.y>m.top+m.height/2}).length;before=h.mates[k]||null;
      const args=h.id?baBetween(h,k):baBetweenItems(h,k);
      if(args)drop={args};
      hint=k?'After '+baLabel(h.mates[k-1]):'Before '+baLabel(h.mates[0]);if(!args)hint='Where it is now';
    }
  }
  const key=[to,hint,before===undefined?'':before?baIds(before)[0]||before.textContent:'end'].join('|');
  if(key!==h.key){
    h.key=key;h.drop=drop;h.hint.textContent=hint;baSay(hint);
    if(before===undefined)h.mark.remove();
    else if(before)h.list.insertBefore(h.mark,before);
    else h.mates[h.mates.length-1].after(h.mark);
    for(const c of document.querySelectorAll('#board-panel .board-col')){c.classList.toggle('ba-can',c===col&&to!==own&&!!drop);c.classList.toggle('ba-cannot',c===col&&to!==own&&!drop)}
  }
  const w=h.ghost.offsetWidth,tall=h.ghost.offsetHeight;
  h.ghost.style.transform=`translate(${Math.round(Math.max(4,Math.min(innerWidth-w-4,h.x+14)))}px,${Math.round(Math.max(4,Math.min(innerHeight-tall-4,h.y+14)))}px)`;
}
function baLabel(n){const g=n.classList.contains('board-group'),f=n.classList.contains('board-fold');return '"'+(f?n.querySelector('.board-fold-name')?.textContent:g?(n.getAttribute('aria-label')||''):baTitle(n.dataset.id))+'"'}
function baBetween(h,k){
  const ids=h.mates.map(baIds),mine=h.at.units[h.at.i].ids;
  const was=[...h.list.children].filter(n=>n===h.node||h.mates.includes(n)).indexOf(h.node);if(k===was)return null;
  const line=boardLast.queue.order,first=l=>l.filter(x=>line.includes(x));
  if(k)return {ids:mine,after:first(ids[k-1]).pop()};
  return {ids:mine,before:first(ids[0])[0]};
}
function baBetweenItems(h,k){
  const lists=baLists(baRows(),boardLast?.queue?.order),i=lists.findIndex(l=>l.item===h.item);return i<0?null:baWhereItem(lists,i,k,baItemIds(h.item));
}
function baRelease(){
  const h=baHold;baHold=null;if(!h)return null;
  removeEventListener('pointermove',baMove,{passive:false});removeEventListener('pointerup',baUp);removeEventListener('pointercancel',baCancel);removeEventListener('keydown',baKey,true);
  if(h.live){
    cancelAnimationFrame(h.frame);h.mark.remove();h.ghost.remove();h.node.classList.remove('ba-held');document.body.classList.remove('ba-dragging');
    for(const c of document.querySelectorAll('#board-panel .board-col'))c.classList.remove('ba-can','ba-cannot');
    setTimeout(()=>removeEventListener('click',baSwallow,true),50);
  }
  if(baLate)setTimeout(()=>{if(baLate&&!baHold){baLate=false;if(boardLast)boardDraw()}},0);   // after the press that ends here has reached its button
  return h;
}
function baUp(e){
  const h=baHold;if(!h||e.pointerId!==h.pointer)return;
  if(h.live){h.x=e.clientX;h.y=e.clientY;baFollow()}
  baRelease();if(!h.live)return;
  const at=h.at&&h.at.units[h.at.i],name=h.id?(at?baName(at):''):baItemName(h.item);
  if(h.drop?.args)run(()=>baPut(h.drop.args,name))();
  else if(h.drop?.run)run(h.drop.run)();
  else{baSay('It stays where it was.');baRefresh()}   // what moved meanwhile was not drawn
}
function baCancel(e){
  const h=baHold;if(!h||(e&&e.pointerId!==undefined&&e.pointerId!==h.pointer))return;
  baRelease();if(h.live){baSay('Put back.');baRefresh()}
}
function baKey(e){if(e.key!=='Escape'||!baHolding(true))return;e.preventDefault();e.stopPropagation();baCancel()}
/* ---- after each drawing: how many places are yours, with Reset ---- */
function baDrawn(){
  const col=document.querySelector('#board-panel .board-col[data-col="todo"]');if(!col)return;
  let said=$('ba-said');if(!said){said=el('p','','sr-only');said.id='ba-said';said.setAttribute('role','status');$('board-panel').append(said)}
  let n=$('ba-own');const k=Object.keys(boardLast?.queue?.placed||{}).length;
  if(!k||!baMay()){n?.remove();return}
  if(!n){n=el('p',undefined,'ba-own small-note muted');n.id='ba-own';col.querySelector('.board-list').before(n);
    n.append(el('span'),' ',bButton('Reset','link-button',async()=>{
      if(!await askYesNo({title:"Go back to the hub's own order?",text:"The places you gave are taken off, and To do goes out by the hub's own order again: what has waited very long, then what you asked for, by priority.",yes:'Reset the order'}))return;
      await baReset([])}))}
  const text='Your order: '+countNoun(k,'task')+'.';if(n.firstChild.textContent!==text)n.firstChild.textContent=text;
}
{
  const f=window.boardCard;
  if(typeof f==='function')window.boardCard=function(t,...a){const n=f.call(this,t,...a);try{return baCard(n,t)}catch(e){return n}};
}
