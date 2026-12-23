/* Arrange (hub 1.236.0, docs/widgets.md): move and resize the widgets on the page itself, as on a dashboard. widgets.js calls
   AIHubArrange(kit) once and start(page) from the Arrange button; widget-grid.js does the sums.

   - Each widget gets a bar with its name and handles on its right edge, its lower edge and the corner. Its own buttons rest meanwhile.
   - Mouse: drag a widget from anywhere on it. Finger or pen: drag its bar, so the page still scrolls everywhere else. The others make room
     while you drag, a dashed box shows where it lands, the page scrolls when you come near its edge, and Escape puts the widget back.
   - Keys, on the bar: the arrows move it, Shift with the arrows resizes it, Enter opens Options. Each step is said by a screen reader.
   - Options (press the bar, or ...): width, height, up, down, top, take it off, edit it. All that dragging does works from here too.
   - Every change is saved at once, for this person only, like Customize. Undo takes back one step at a time, "Put it all back" all of them.
   On a phone the widgets are one column: dragging changes the order and the height; the width is for wider screens and is in Options. */
(function(){
'use strict';
window.AIHubArrange=function(kit){
  const G=window.AIHubGrid,{h,btn}=kit,WIDTHS=[[3,'A quarter'],[4,'A third'],[6,'Half'],[8,'Two thirds'],[9,'Three quarters'],[12,'The whole row']];
  const HEIGHTS=[[0,'As tall as what is in it'],[4,'Short'],[8,'Medium'],[12,'Tall'],[18,'Very tall']],SLOP=5,EDGE=64;
  let on=null,hold=null;   // on: {page, first (the layout before), past: [layouts], had: the widgets then, bar, said, undo, back}; hold: the widget someone holds
  const copy=o=>JSON.parse(JSON.stringify(o)),grid=()=>kit.area(on.page).grid,calm=()=>typeof matchMedia==='function'&&matchMedia('(prefers-reduced-motion: reduce)').matches;
  const gapOf=()=>parseFloat(getComputedStyle(grid()).columnGap)||0;

  /* ---- in and out ---- */
  /* A page nobody arranged yet starts as it looks now: Home's own panels first, then the rest, wide ones across and small ones in thirds. */
  function begin(page,lay){
    const next=copy(lay),place={},home=kit.home(page).filter(p=>!next.removed.includes(p.id)),third=page==='me'?6:4;let x=0;
    next.order=[...home.map(p=>p.id),...next.order.filter(id=>!home.some(p=>p.id===id))];
    for(const p of home)place[p.id]={x:p.x,w:p.w,h:0};
    for(const id of next.order){
      if(place[id])continue;
      if(kit.sizeOf(page,id,lay)==='wide'){place[id]={x:0,w:G.COLS,h:0};x=0}
      else{place[id]={x,w:third,h:0};x=(x+third)%G.COLS}
    }
    next.place=place;return next;
  }
  async function start(page,opener){
    if(on)return on.page===page?stop():undefined;
    if(!await kit.ready()){kit.say('This hub does not keep widget layouts yet',true);return}
    const first=copy(kit.layout(page));
    on={page,first,past:[],opener,changed:false};
    kit.area(page).grid.classList.add('is-arranging');
    if(!kit.isFree(page))kit.show(page,begin(page,first));else kit.show(page,kit.layout(page));
    bar();dress(page);
    document.addEventListener('keydown',escape);
    const one=grid().querySelector('.widget-grip');if(one)one.focus({preventScroll:true});
  }
  function stop(){
    if(!on)return;if(hold)cancel();
    const {page,first,opener,changed,bar}=on,a=kit.area(page);
    document.removeEventListener('keydown',escape);
    for(const s of a.slots.values()){s.querySelector('.widget-frame')?.remove();for(const n of s.children)n.inert=false}
    a.grid.classList.remove('is-arranging');bar.remove();on=null;
    kit.show(page,changed?kit.layout(page):first);   // nothing changed: the page as it was, and nothing was saved
    if(opener&&opener.isConnected)opener.focus({preventScroll:true});
  }
  function escape(e){if(e.key!=='Escape'||e.defaultPrevented||document.querySelector('dialog[open]'))return;e.preventDefault();if(hold)cancel();else stop()}
  function bar(){
    const box=h('div',undefined,'widgets-arrange-bar'),tip=h('p',undefined,'muted');box.setAttribute('role','toolbar');box.setAttribute('aria-label','Arranging '+kit.NAMES[on.page]);
    tip.id='widgets-arrange-tip';
    tip.append(h('span','Drag a widget by its bar, and its edges to resize it. '),h('span','With the keys: the arrows move it, Shift and the arrows resize it.','widgets-arrange-keys'));
    on.said=h('p','','sr-only');on.said.setAttribute('role','status');
    on.undo=stay(btn('Undo','ghost',()=>undo()));on.back=stay(btn('Put it all back','ghost',()=>back()));on.done=btn('Done','primary',()=>stop());
    box.append(tip,on.said,on.undo,on.back,btn('Add or take off','ghost',()=>kit.customize(on.page)),on.done);
    on.bar=box;grid().after(box);buttons();
  }
  /* 1.258.1: Undo and Put it all back rest again when nothing is left to undo; the keyboard then goes on to Done beside them, not to nowhere. */
  function stay(b){const go=b.onclick;b.onclick=async e=>{const had=document.activeElement===b;await go(e);if(!on)return;buttons();if(had&&b.disabled)on.done.focus({preventScroll:true})};return b}
  function buttons(){on.undo.disabled=!on.past.length;on.back.disabled=!on.changed}
  /* Every slot on show has its bar and handles, and what is in it rests. Called after each drawing, since panels come and go. */
  function dress(page){
    if(!on||on.page!==page)return;
    if(!kit.isFree(page)){on.first=copy(kit.layout(page));on.past=[];on.changed=on.mixed=false;on.had=null;kit.show(page,begin(page,on.first));return buttons()}   // a widget was built, or the page reset, before anything moved
    meanwhile();
    const ids=new Set(kit.idsOf(page));
    for(const [id,s] of kit.area(page).slots){
      let f=s.querySelector('.widget-frame');
      if(!ids.has(id)){f?.remove();continue}
      if(!f){f=frameOf(id);s.prepend(f)}
      for(const n of s.children)if(n!==f)n.inert=true;
    }
  }
  function frameOf(id){
    const f=h('div',undefined,'widget-frame'),title=kit.titleOf(on.page,id),grip=h('button',undefined,'widget-grip'),more=h('button','⋯','widget-more');
    grip.type=more.type='button';grip.append(h('span','⠿','widget-dots'),h('span',title,'widget-grip-name'));grip.firstChild.setAttribute('aria-hidden','true');
    grip.setAttribute('aria-label',title+': move or resize');grip.setAttribute('aria-describedby','widgets-arrange-tip');
    more.setAttribute('aria-label','Options for '+title);more.title='Options for '+title;more.tabIndex=-1;   // the bar opens them with Enter: one stop for each widget
    grip.onclick=more.onclick=()=>options(id);
    grip.onkeydown=e=>keys(e,id);
    f.append(grip,more);
    for(const d of ['e','s','se']){const n=h('div',undefined,'widget-handle at-'+d);n.dataset.dir=d;n.setAttribute('aria-hidden','true');if(d!=='e')n.ondblclick=()=>change(id,{h:0});f.append(n)}
    f.parentWidget=id;
    f.addEventListener('pointerdown',down);
    return f;
  }

  /* ---- changes ---- */
  function commit(next,what){
    on.past.push(copy(kit.layout(on.page)));if(on.past.length>50){on.past.shift();on.mixed=true}
    on.changed=true;on.had=next.order;kit.keep(on.page,next);buttons();if(what)announce(what);
  }
  /* Customize or the builder put a widget on the page, or deleted one, while it was being arranged: that is saved and is no step of this
     Undo, so the layouts to go back to get the new widget too and lose the one that is gone (the hub would refuse them for it). */
  function meanwhile(){
    const lay=kit.layout(on.page),had=on.had;on.had=lay.order;if(!had)return;
    const added=lay.order.filter(id=>!had.includes(id)&&kit.widgetOf(id)),gone=had.filter(id=>!kit.known(on.page,id));
    if(!added.length&&!gone.length)return;
    for(const old of [...on.past,on.first]){
      old.order=old.order.filter(id=>!gone.includes(id));for(const id of gone)if(old.place)delete old.place[id];
      for(const id of added)if(!old.order.includes(id)&&!old.removed.includes(id)){old.order.push(id);if(old.place&&Object.keys(old.place).length&&lay.place[id])old.place[id]=copy(lay.place[id]);old.came='yours'}
    }
    on.changed=on.mixed=true;buttons();
  }
  /* Customize changed the layout meanwhile: it is saved, so leaving keeps it, and Undo only takes back what was done here. */
  function touched(page){if(on&&on.page===page){on.changed=on.mixed=true;buttons()}}
  function undo(){
    if(on.past.length===1&&!on.mixed)return back();   // the first step: the page is as it was before
    const lay=on.past.pop();if(!lay)return;
    on.had=lay.order;kit.keep(on.page,lay);buttons();announce('Undone');
  }
  async function back(){
    const {page,first}=on;on.past=[];on.changed=on.mixed=false;on.had=null;buttons();
    if(first.came==='yours')await kit.keep(page,copy(first));else await kit.reset(page);
    if(!on)return;
    dress(page);   // still arranging: the same page, ready to move again
    buttons();announce('As it was before');
  }
  const mine=id=>{const p=kit.placeOf(on.page,id);return {x:typeof p.x==='number'?p.x:where(id).x,w:p.w,h:p.h||0}};
  function where(id){return G.pack(kit.itemsOf(on.page),kit.modeOf(on.page)).at[id]}
  function withPlace(id,p,ids){const lay=copy(kit.layout(on.page));lay.place[id]={x:p.x,w:p.w,h:p.h};if(ids)lay.order=kit.blend(lay.order,ids);return lay}
  /* A new width or height; a widget that grew over its neighbours is measured where it is now, and the order follows what is seen. */
  function change(id,to,quiet){
    let p=mine(id);
    if(to.w!==undefined)p=G.widen(p,to.w,'wide');
    if(to.x!==undefined)p=G.placeAt(p,to.x,'wide');
    if(to.h!==undefined)p.h=G.tall(to.h);
    if(JSON.stringify(p)===JSON.stringify(mine(id)))return false;
    commit(withPlace(id,p),quiet?'':describe(id,p));return true;
  }
  function describe(id,p){
    const mode=kit.modeOf(on.page),items=kit.itemsOf(on.page),seen=G.sorted(items,mode).map(i=>i.id);
    return kit.titleOf(on.page,id)+': '+(seen.indexOf(id)+1)+' of '+seen.length+' from the top, '+(mode==='one'?'':'columns '+(p.x+1)+' to '+(p.x+p.w)+' of '+G.COLS+', ')+(p.h?p.h*G.STEP+' pixels tall':'as tall as what is in it');
  }
  function announce(text){if(on)on.said.textContent=text}
  function keys(e,id){
    const arrow={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];if(!arrow||e.altKey||e.ctrlKey||e.metaKey)return;
    e.preventDefault();
    const mode=kit.modeOf(on.page),p=mine(id),items=kit.itemsOf(on.page);
    if(e.shiftKey){
      if(arrow[0]){
        if(mode==='one'){announce('On this screen every widget has the whole width. Options sets it for wider screens.');return}
        const w=mode==='mid'?(arrow[0]>0===p.w>6?p.w:arrow[0]>0?G.COLS:6):p.w+arrow[0];if(!change(id,{w}))announce(arrow[0]>0?'As wide as it goes':'As narrow as it goes');
      }else{const now=p.h||Math.round((kit.slot(on.page,id).offsetHeight-gapBelow(id)-barOf(id))/G.STEP);if(!change(id,{h:Math.max(G.MIN_H,now+arrow[1])}))announce('No further')}
      return;
    }
    if(arrow[1]){
      const got=G.step(items,id,arrow[1],mode);if(!got){announce(arrow[1]<0?'Already at the top':'Already at the end');return}
      commit(withPlace(id,p,got.map(i=>i.id)));announce(describe(id,p));see(id);return;
    }
    if(mode==='one'){announce('One column on this screen: the up and down arrows move it.');return}
    const x=mode==='mid'?(arrow[0]<0?0:G.COLS):p.x+arrow[0],to=G.placeAt(p,x,mode,where(id).x);
    if(to.x===p.x){announce(arrow[0]<0?'Already at the left edge':'Already at the right edge');return}
    const got=G.drop(items,id,to,where(id).top,mode);commit(withPlace(id,to,got.map(i=>i.id)));announce(describe(id,to));see(id);
  }
  function gapBelow(id){const s=kit.slot(on.page,id),f=s.querySelector('.widget-frame');return f?s.offsetHeight-f.offsetHeight:0}
  function barOf(id){const b=kit.slot(on.page,id).querySelector('.widget-grip');return b&&b.offsetHeight||0}   // 1.258.1: the bar stands above the widget and is no part of its height
  function see(id){const s=kit.slot(on.page,id);if(typeof s.scrollIntoView==='function')s.scrollIntoView({block:'nearest',behavior:calm()?'auto':'smooth'})}

  /* ---- Options: everything dragging does, without dragging ---- */
  function options(id){
    if(!on||hold)return;
    const page=on.page,title=kit.titleOf(page,id),p=mine(id),{d,body,actions}=kit.frame(title,'Only you see your layout.');
    const widthChoices=WIDTHS.some(([w])=>w===p.w)?WIDTHS:[...WIDTHS,[p.w,p.w+' of '+G.COLS+' columns']].sort((a,b)=>a[0]-b[0]),heightChoices=HEIGHTS.some(([n])=>n===p.h)?HEIGHTS:[...HEIGHTS,[p.h,p.h*G.STEP+' pixels']].sort((a,b)=>a[0]-b[0]);
    const width=kit.choose(widthChoices.map(([w,t])=>[String(w),t]),String(p.w)),height=kit.choose(heightChoices.map(([n,t])=>[String(n),t]),String(p.h));
    width.onchange=()=>change(id,{w:Number(width.value)});height.onchange=()=>change(id,{h:Number(height.value)});
    body.append(kit.field('Width',width,'On a wide screen. A small window or a tablet shows halves, and a phone one column.'),kit.field('Height',height,'What does not fit scrolls inside the widget.'));
    const moves=h('div',undefined,'actions start'),go=dir=>()=>{const got=G.step(kit.itemsOf(page),id,dir,kit.modeOf(page));if(got){commit(withPlace(id,mine(id),got.map(i=>i.id)));announce(describe(id,mine(id)));see(id)}else kit.say(dir<0?'It is at the top already':'It is at the end already')};
    moves.append(btn('Move up','ghost',go(-1)),btn('Move down','ghost',go(1)),btn('To the top','ghost',()=>{const got=G.drop(kit.itemsOf(page),id,mine(id),0,kit.modeOf(page));commit(withPlace(id,mine(id),got.map(i=>i.id)));see(id)}));
    body.append(moves);
    const w=kit.widgetOf(id);
    if(w&&w.mine)actions.prepend(btn('Edit it','ghost',()=>kit.edit(page,w)));
    if(w&&kit.mayCopy(w))actions.prepend(btn('Duplicate','ghost',async()=>{d.close();await kit.copy(page,w)}));   // 1.240.0: a copy beside it
    const off=btn(w?'Remove from this page':'Take it off','ghost',()=>{
      const lay=copy(kit.layout(page));lay.order=lay.order.filter(x=>x!==id);delete lay.place[id];if(!w)lay.removed=[...lay.removed,id];
      const seen=G.sorted(kit.itemsOf(page),kit.modeOf(page)).map(i=>i.id),at=seen.indexOf(id),next=seen[at+1]||seen[at-1];
      d.close();commit(lay,title+' is off the page. Add or take off puts it back.');
      (next?kit.slot(page,next).querySelector('.widget-grip'):on.undo)?.focus();   // the keyboard goes on from the next one
    });
    if(kit.locked(page,id)){off.disabled=true;off.title="Locked by the hub's owners"}
    actions.prepend(off);
    d.addEventListener('close',()=>{if(on&&kit.idsOf(page).includes(id))kit.slot(page,id).querySelector('.widget-grip')?.focus({preventScroll:true})},{once:true});
  }

  /* ---- holding a widget ---- */
  function down(e){
    if(!on||hold||e.button||e.isPrimary===false)return;
    const handle=e.target.closest('.widget-handle'),grip=e.target.closest('.widget-grip');
    if(e.target.closest('.widget-more')||(!handle&&!grip&&e.pointerType!=='mouse'))return;
    const id=e.currentTarget.parentWidget,s=kit.slot(on.page,id);
    hold={id,s,dir:handle?handle.dataset.dir:'',pointer:e.pointerId,x:e.clientX,y:e.clientY,from:[e.clientX,e.clientY],live:false};
    addEventListener('pointermove',move);addEventListener('pointerup',up);addEventListener('pointercancel',cancel);
  }
  function lift(){
    const g=grid().getBoundingClientRect(),r=hold.s.getBoundingClientRect(),mode=kit.modeOf(on.page),p=mine(hold.id);
    Object.assign(hold,{live:true,mode,p,to:p,items:kit.itemsOf(on.page),lay:copy(kit.layout(on.page)),grab:[hold.from[0]-r.left,hold.from[1]-r.top],col:(g.width+gapOf())/G.COLS,seen:where(hold.id).x,wide:r.width+gapOf(),tall:r.height-gapBelow(hold.id)-barOf(hold.id),scroll:scrollY});
    hold.mark=h('div',undefined,'widget-landing');hold.mark.setAttribute('aria-hidden','true');
    try{hold.s.setPointerCapture(hold.pointer)}catch(x){}
    hold.s.classList.add('is-held');grid().classList.add('has-held');
    if(!hold.dir)grid().append(hold.mark);
    addEventListener('click',swallow,true);
    hold.frame=requestAnimationFrame(tick);
  }
  function swallow(e){e.stopPropagation();e.preventDefault()}   // letting go is not a press
  function move(e){
    if(!hold||e.pointerId!==hold.pointer)return;
    hold.x=e.clientX;hold.y=e.clientY;
    if(!hold.live){if(Math.hypot(hold.x-hold.from[0],hold.y-hold.from[1])<SLOP)return;lift()}
    e.preventDefault();
  }
  function tick(){
    if(!hold||!hold.live)return;
    const over=hold.y<EDGE?hold.y-EDGE:hold.y>innerHeight-EDGE?hold.y-innerHeight+EDGE:0;
    if(over)scrollBy(0,Math.max(-18,Math.min(18,over/3)));
    follow();hold.frame=requestAnimationFrame(tick);
  }
  /* What the page would be if they let go now: worked out from the page as it was when they took hold, so nothing builds up on the way. */
  function follow(){
    const g=grid().getBoundingClientRect(),{id,s,p,mode}=hold;
    if(hold.dir){
      const to={...p};
      if(hold.dir!=='s'&&mode!=='one'){const w=Math.round((hold.wide+hold.x-hold.from[0])/hold.col);to.w=mode==='mid'?(w>9===p.w>6?p.w:w>9?G.COLS:6):Math.min(G.COLS-p.x,Math.max(G.MIN_W,w));to.x=Math.min(p.x,G.COLS-to.w)}
      const dy=hold.y-hold.from[1]+scrollY-hold.scroll;
      if(hold.dir!=='e'&&(p.h||Math.abs(dy)>G.STEP/2))to.h=G.tall(Math.max(G.MIN_H,Math.round((hold.tall+dy)/G.STEP)));
      if(same(to,hold.to))return;
      hold.to=to;slide(()=>{kit.layout(on.page).place[id]=to;kit.layOut(on.page)});announce(kit.titleOf(on.page,id)+': '+(to.w+' of '+G.COLS+' columns')+(to.h?', '+to.h*G.STEP+' pixels tall':''));
      return;
    }
    const left=hold.x-g.left-hold.grab[0],top=hold.y-g.top-hold.grab[1],to=G.placeAt(p,Math.round(left/hold.col),mode,hold.seen),list=G.drop(hold.items,id,to,top,mode),key=list.map(i=>i.id).join()+to.x;
    if(key!==hold.key){
      hold.key=key;hold.to=to;hold.list=list;
      slide(()=>{const lay=kit.layout(on.page);lay.place[id]=to;lay.order=kit.blend(lay.order,list.map(i=>i.id));kit.layOut(on.page);hold.mark.style.gridColumn=s.style.gridColumn;hold.mark.style.gridRow=s.style.gridRow});
    }
    s.style.transform='none';const r=s.getBoundingClientRect();
    s.style.transform=`translate(${Math.round(g.left+left-r.left)}px,${Math.round(g.top+top-r.top)}px)`;
  }
  const same=(a,b)=>a.x===b.x&&a.w===b.w&&a.h===b.h;
  /* The others glide to where they go. */
  function slide(fn){
    const all=kit.idsOf(on.page).map(id=>kit.slot(on.page,id)).filter(s=>!hold||s!==hold.s),was=all.map(s=>[s.offsetLeft,s.offsetTop]);fn();
    if(calm())return;
    all.forEach((s,i)=>{const dx=was[i][0]-s.offsetLeft,dy=was[i][1]-s.offsetTop;if((dx||dy)&&typeof s.animate==='function')s.animate([{transform:`translate(${dx}px,${dy}px)`},{transform:'none'}],{duration:170,easing:'ease-out'})});
  }
  function release(){
    removeEventListener('pointermove',move);removeEventListener('pointerup',up);removeEventListener('pointercancel',cancel);
    const was=hold;hold=null;if(!was)return null;
    if(was.live){
      cancelAnimationFrame(was.frame);was.mark.remove();was.s.classList.remove('is-held');grid().classList.remove('has-held');was.s.style.transform='';
      setTimeout(()=>removeEventListener('click',swallow,true),50);
    }
    return was;
  }
  function up(e){
    if(!hold||e.pointerId!==hold.pointer)return;
    if(hold.live){hold.x=e.clientX;hold.y=e.clientY;follow()}
    const was=release();if(!was.live)return;
    const next=copy(kit.layout(on.page));put(was.lay);
    if(same(was.to,was.p)&&JSON.stringify(next.order)===JSON.stringify(was.lay.order)){kit.show(on.page,was.lay);kit.drawn();return}
    if(was.dir)next.order=was.lay.order;
    commit(next);announce(describe(was.id,was.to));kit.drawn();
  }
  function put(lay){const l=kit.layout(on.page);l.place=lay.place;l.order=lay.order}
  function cancel(e){
    if(e&&e.pointerId!==undefined&&hold&&e.pointerId!==hold.pointer)return;
    const was=release();if(!was||!was.live||!on)return;
    put(was.lay);kit.show(on.page,kit.layout(on.page));kit.drawn();announce('Put back');
  }
  if(!document.body.classList.contains('me-page')&&typeof MutationObserver==='function')new MutationObserver(()=>{if(on&&!kit.area(on.page).box.offsetParent)stop()}).observe(document.body,{attributes:true,attributeFilter:['data-view']});   // another page of the portal: done here
  return {start,dress,touched,holding:()=>!!(hold&&hold.live),arranging:()=>on&&on.page};
};
})();
