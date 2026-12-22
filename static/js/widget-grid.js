/* Where the widgets of an arranged page sit (hub 1.236.0; static/js/widgets.js draws them, widgets-arrange.js moves them, docs/widgets.md).
   Only sums: nothing here touches the page, so portal_tests/widget_grid_test.js checks it alone.

   A page has twelve columns. A layout keeps, for each widget, its first column x, its width w in columns and its height h in steps of 40 px
   (0: as tall as what is in it), and the order of the widgets. How far down one sits is never kept: each takes its columns and drops as high
   as the ones before it in the order allow, so widgets never overlap and never leave holes, whatever is in them and on any screen.
   - wide: the twelve columns as arranged.
   - mid (a tablet, or a small window): two halves; up to half a page wide is a half, on the side where most of it was, wider is the whole row.
   - one (a phone): one under the other, in order.
   A move is found by trying every place in the order and taking the one that puts the widget nearest to where it is held. */
(function(){
'use strict';
const COLS=12,STEP=40,MIN_W=3,MIN_H=2,MAX_H=30,WIDE_FROM=860,MID_FROM=560;
const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
function modeOf(width,wide){return width>=(wide||WIDE_FROM)?'wide':width>=MID_FROM?'mid':'one'}
/* The columns a widget takes on this kind of screen; x null: wherever it gets highest. */
function cells(p,mode){
  if(mode==='one')return {x:0,w:COLS};
  const w=clamp(p&&p.w||4,MIN_W,COLS),x=p&&typeof p.x==='number'?clamp(p.x,0,COLS-w):null;
  if(mode==='wide')return {x,w};
  if(w>6)return {x:0,w:COLS};
  const middle=x===null?6:x+w/2;
  return {x:middle<6?0:middle>6?6:null,w:6};
}
/* items: [{id, place, px (how tall it is, its gap included)}] in order -> {at: {id: {x, w, top}}, height} */
function pack(items,mode){
  const down=new Array(COLS).fill(0),at={};
  for(const it of items){
    const c=cells(it.place,mode);let x=c.x;
    const under=from=>Math.max(...down.slice(from,from+c.w));
    if(x===null){x=0;for(let i=0;i+c.w<=COLS;i+=mode==='mid'?6:1)if(under(i)<under(x))x=i}
    const top=under(x);at[it.id]={x,w:c.w,top};
    if(it.px>0)for(let i=x;i<x+c.w;i++)down[i]=top+it.px;
  }
  return {at,height:Math.max(0,...down)};
}
/* The same page, its order as it reads: from the top, then from the left. The places stay the same. One with nothing in it now (px 0) stays
   just before the one it was before, so it comes back where it was. */
function readingOrder(items,mode){
  const {at}=pack(items,mode),was=new Map(items.map((it,i)=>[it.id,i])),before=new Map();let empty=[];
  for(const it of items)if(it.px>0){before.set(it.id,empty);empty=[]}else empty.push(it);
  const seen=items.filter(it=>it.px>0).sort((a,b)=>at[a.id].top-at[b.id].top||at[a.id].x-at[b.id].x||was.get(a.id)-was.get(b.id));
  return [...seen.flatMap(it=>[...before.get(it.id),it]),...empty];
}
function sameAt(a,b){return Object.keys(a).every(id=>b[id]&&a[id].x===b[id].x&&a[id].w===b[id].w&&a[id].top===b[id].top)}
function without(items,id){return items.filter(it=>it.id!==id)}
/* Put widget id, held with its top at `top`, where it comes nearest; place: its new columns. */
function drop(items,id,place,top,mode){
  const it=Object.assign({},items.find(x=>x.id===id),{place}),rest=without(items,id);let best=null;
  for(let i=0;i<=rest.length;i++){
    const list=[...rest.slice(0,i),it,...rest.slice(i)],off=Math.abs(pack(list,mode).at[id].top-top);
    if(!best||off<best.off-0.5)best={off,list};
  }
  return readingOrder(best.list,mode);
}
/* Where a widget held at column x of the page goes. On a screen of halves only its side counts: `seen` is the column it was drawn at, and on the
   same side its place for wide screens stays as it is. */
function placeAt(p,x,mode,seen){
  const w=p.w;
  if(mode==='wide')return Object.assign({},p,{x:clamp(x,0,COLS-w)});
  if(mode==='mid'&&w<=6)return Object.assign({},p,(x<3)===(seen<3)?{}:{x:x<3?0:COLS-w});
  return Object.assign({},p);
}
/* One step up or down with the keys: the next place in the order that moves it that way. */
function step(items,id,dir,mode){
  const at=items.findIndex(it=>it.id===id),me=items[at],rest=without(items,id),now=pack(items,mode).at[id].top;let best=null;
  for(let i=0;i<=rest.length;i++){
    const list=[...rest.slice(0,i),me,...rest.slice(i)],top=pack(list,mode).at[id].top;
    if(dir<0?top>=now:top<=now)continue;
    if(!best||(dir<0?top>best.top:top<best.top))best={top,list};
  }
  return best?readingOrder(best.list,mode):null;
}
/* A new width, the left edge kept when there is room. On halves a width is a half or the whole row. */
function widen(p,w,mode){
  w=mode==='mid'?(w>6?COLS:6):clamp(w,MIN_W,COLS);
  return Object.assign({},p,{w,x:clamp(p.x,0,COLS-w)});
}
function heightStep(h){return h?clamp(h,MIN_H,MAX_H):0}
window.AIHubGrid=Object.freeze({COLS,STEP,MIN_W,MIN_H,MAX_H,modeOf,cells,pack,sorted:readingOrder,sameAt,drop,placeAt,step,widen,tall:heightStep});
})();
