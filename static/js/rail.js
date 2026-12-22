/* The sidebar as a rail of icons on a tablet or in a half window (hub 1.213.0). The layout itself is CSS (the end of static/style.css):
   between 761 and 1100 px the sidebar shows icons only, unless html[data-sidebar=full] is set. This script adds what CSS cannot:
   - the words of the entry under the pointer, or with keyboard focus, shown beside the rail. The entry keeps its words for a screen
     reader (they are clipped, not removed), so the label on show is hidden from it and is never read twice;
   - "Keep the menu open", a small button at the foot of the sidebar that pins the full sidebar at these widths, and "Show icons only"
     to go back. The choice is kept in this browser and follows the account (static/js/prefs-sync.js); static/js/theme-boot.js applies
     it before the page is drawn, so a reload does not flash the other layout;
   - the shorter menu's More list (static/js/nav-simple.js) opens beside its button, not inside the rail.
   Loaded after nav-simple.js. Every top-level name here starts with rail. Nothing here uses innerHTML. */
const RAIL_KEY='aihub-sidebar',RAIL_Q='(min-width:761px) and (max-width:1100px)';
let railTipFor=null;
// Pure (exported for the node test): icons only at tablet widths, unless the person pinned the full sidebar.
function railWanted(width,pinned){return width>=761&&width<=1100&&!pinned}
function railPinned(){
  try{return localStorage.getItem(RAIL_KEY)==='full'}catch(e){return document.documentElement.dataset.sidebar==='full'}
}
function railOn(){
  return typeof matchMedia==='function'&&!!matchMedia(RAIL_Q).matches&&document.documentElement.dataset.sidebar!=='full';
}
// The words an entry goes by (exported for the node test): its aria-label, else the words in it (the hub's name beside its mark, a
// menu entry's label beside its icon, without a key hint), else its own text.
function railLabel(n){
  if(!n)return '';
  const a=n.getAttribute&&n.getAttribute('aria-label');
  if(a&&a.trim())return a.trim();
  for(const c of n.children||[]){
    if(String(c.tagName||c.tag||'').toLowerCase()==='span'&&c.textContent&&c.textContent.trim())return c.textContent.trim();
  }
  return String(n.textContent||'').trim();
}
function railHide(){const tip=$('rail-tip');if(tip)tip.hidden=true;railTipFor=null}
function railShow(n){
  if(!n||!railOn()||(n.getAttribute&&n.getAttribute('aria-expanded')==='true'))return railHide();   // an open menu sits where the label would
  const text=railLabel(n),side=$('sidebar');
  if(!text||!side)return railHide();
  let tip=$('rail-tip');
  if(!tip){tip=el('div',undefined,'rail-tip');tip.id='rail-tip';tip.setAttribute('aria-hidden','true');document.body.append(tip)}
  tip.textContent=text;tip.hidden=false;railTipFor=n;
  try{
    const r=n.getBoundingClientRect(),s=side.getBoundingClientRect(),h=tip.offsetHeight||28,max=(typeof innerHeight==='number'?innerHeight:800)-h-4;
    tip.style.left=Math.round(s.right+8)+'px';
    tip.style.top=Math.round(Math.max(4,Math.min(max,r.top+r.height/2-h/2)))+'px';
  }catch(e){}
}
// The rail's own buttons and links; what is inside a menu the rail opened has its words on show already.
function railTarget(t){
  const side=$('sidebar');
  for(let n=t;n&&n!==side&&n.nodeType===1;n=n.parentNode){
    if(n.id==='settings-menu'||n.id==='nv-more-menu')return null;
    if(/^(button|a)$/i.test(n.tagName||''))return n;
  }
  return null;
}
function railApply(full=railPinned()){
  const root=document.documentElement;
  if(full)root.dataset.sidebar='full';else delete root.dataset.sidebar;
  const b=$('rail-pin');
  if(b&&b.firstChild)b.firstChild.textContent=full?'Show icons only':'Keep the menu open';
  railHide();railPlaceMore();
}
function railMoved(){if(typeof moveNavIndicator==='function'){try{moveNavIndicator()}catch(e){}}}   // the current page's mark follows the new layout
function railSet(full){
  try{if(full)localStorage.setItem(RAIL_KEY,'full');else localStorage.removeItem(RAIL_KEY)}catch(e){}   // a browser that keeps nothing: for this visit
  railApply(!!full);railMoved();
}
function railPin(){
  const foot=document.querySelector('.aside-bottom');
  if(!foot||$('rail-pin'))return;
  const b=el('button',undefined,'ghost sm rail-pin');b.id='rail-pin';b.type='button';
  b.append(el('span','Keep the menu open'));
  b.onclick=()=>railSet(document.documentElement.dataset.sidebar!=='full');
  foot.append(b);
}
function railPlaceMore(){
  const m=$('nv-more-menu'),b=$('more-tab');
  if(!m||!b||!m.style)return;
  if(!railOn()){m.style.top='';return}
  try{
    const r=b.getBoundingClientRect(),max=(typeof innerHeight==='number'?innerHeight:800)-(m.offsetHeight||0)-8;
    m.style.top=Math.round(Math.max(8,Math.min(max,r.top)))+'px';
  }catch(e){}
}
{
  if(typeof window!=='undefined'&&typeof document!=='undefined'&&document.addEventListener&&!window.railNoStart){
    const start=()=>{
      railPin();railApply();
      const side=$('sidebar');
      if(side&&side.addEventListener){
        side.addEventListener('mouseover',e=>{const n=railTarget(e.target);if(n)railShow(n);else railHide()});
        side.addEventListener('mouseleave',railHide);
        side.addEventListener('focusin',e=>{const n=railTarget(e.target);let seen=true;try{seen=!n||n.matches(':focus-visible')}catch(x){}if(n&&seen)railShow(n);else railHide()});
        side.addEventListener('focusout',railHide);
        side.addEventListener('scroll',railHide);
      }
      document.addEventListener('keydown',e=>{if(e.key==='Escape'&&railTipFor)railHide()});
      document.addEventListener('click',()=>{railHide();railPlaceMore()});   // nav-simple.js has added or removed its More list by now
      if(typeof matchMedia==='function'){
        const q=matchMedia(RAIL_Q),turn=()=>{railHide();railPlaceMore()};
        if(q.addEventListener)q.addEventListener('change',turn);else if(q.addListener)q.addListener(turn);
      }
      window.addEventListener('aihub-prefs',()=>{railApply();railMoved()});   // the choice arrived from another device
    };
    if(document.readyState==='loading')window.addEventListener('DOMContentLoaded',start);else start();
  }
}
