/* A shorter main menu, as a pilot (hub 1.210.0; UI-03 in docs/orchestration-roadmap.md).
   "Try the shorter menu" at the foot of the menu (or in the More list) switches to Home, Projects, Board and Review, then More for the rest
   (Connect devices, Skills, Memories, Status, Work Log); Settings and your account stay where they are. Review opens the decisions waiting
   for you (Approvals). The full menu is one press away, and every old page, link and route keeps working: nothing is removed, only folded
   into More. More lists only pages you may open, in their usual order. On a phone the menu row hides while you type, so it never sits
   over a form's button or the keyboard. The choice is kept per account (static/js/prefs.js).
   Every top-level name here starts with nv. Nothing here uses innerHTML. */
const NV_KEY='aihub.nav.layout';
const NV_MORE=[['connections-tab','Connect devices'],['skills-tab','Skills'],['memories-tab','Memories'],['status-tab','Status']];
function nvMode(){const v=typeof prefGet==='function'?prefGet(NV_KEY,''):'';return v==='simple'?'simple':'classic'}
function nvSet(mode){if(typeof prefSet==='function')prefSet(NV_KEY,mode);nvApply()}
// What More lists (pure: exported for the node test): the folded pages that are shown to you, in their order, then the Work Log.
function nvMoreItems(isHidden,haveWorkLog){
  const out=NV_MORE.filter(([id])=>!isHidden(id)).map(([id,label])=>({id,label}));
  if(haveWorkLog)out.push({id:'work-log',label:'Work Log'});
  return out;
}
function nvApply(){
  if(typeof document==='undefined'||!document.body)return;
  const mode=nvMode();document.body.dataset.nav=mode;
  const nav=document.querySelector('.nav-list');if(!nav)return;
  let review=$('review-tab'),more=$('more-tab');
  if(mode==='simple'&&!review){
    review=el('button',undefined,'nav nv-extra');review.id='review-tab';review.type='button';review.append(el('span','Review'));
    review.onclick=()=>{if(typeof approvalsOpen==='function')approvalsOpen()};
    const board=$('board-tab');board&&board.nextSibling?nav.insertBefore(review,board.nextSibling):nav.append(review);
    more=el('button',undefined,'nav nv-extra');more.id='more-tab';more.type='button';more.setAttribute('aria-haspopup','menu');more.setAttribute('aria-expanded','false');more.append(el('span','More'));
    more.onclick=()=>nvMore(more);
    const settings=$('settings-tab');settings?nav.insertBefore(more,settings):nav.append(more);
  }
  if(mode!=='simple'){review?.remove();more?.remove();$('nv-more-menu')?.remove()}
  if(typeof hubHealthBadge==='function')hubHealthBadge();   // 1.248.0: the number of Status, on More while Status is inside it
  let sw=$('nv-switch');
  if(!sw){sw=el('button',undefined,'link-button nv-switch');sw.id='nv-switch';sw.type='button';sw.onclick=()=>nvSet(nvMode()==='simple'?'classic':'simple');const phone=typeof matchMedia==='function'&&matchMedia('(max-width:760px)').matches;(phone?nav:(document.querySelector('.aside-bottom')||nav)).append(sw)}   // a phone hides the menu's foot
  sw.textContent=mode==='simple'?'Back to the full menu':'Try the shorter menu';
}
function nvMore(btn){
  let m=$('nv-more-menu');
  if(m){m.remove();btn.setAttribute('aria-expanded','false');return}
  m=el('div',undefined,'nv-more-menu');m.id='nv-more-menu';m.setAttribute('role','menu');m.setAttribute('aria-label','More pages');
  const hidden=id=>{const t=$(id);return !t||t.hidden};
  for(const it of nvMoreItems(hidden,typeof workLogOpen==='function')){
    const b=el('button',it.label);b.type='button';b.setAttribute('role','menuitem');
    b.onclick=()=>{m.remove();btn.setAttribute('aria-expanded','false');if(it.id==='work-log')workLogOpen();else $(it.id).click()};
    m.append(b);
  }
  const full=el('button','Back to the full menu','link-button');full.type='button';full.setAttribute('role','menuitem');full.onclick=()=>{m.remove();nvSet('classic')};m.append(full);
  m.addEventListener('keydown',e=>{
    const all=[...m.querySelectorAll('[role=menuitem]')],i=all.indexOf(document.activeElement);
    if(e.key==='Escape'){e.preventDefault();m.remove();btn.setAttribute('aria-expanded','false');btn.focus()}
    else if(e.key==='ArrowDown'){e.preventDefault();all[(i+1)%all.length]?.focus()}
    else if(e.key==='ArrowUp'){e.preventDefault();all[(i-1+all.length)%all.length]?.focus()}
  });
  btn.parentNode.insertBefore(m,btn.nextSibling);btn.setAttribute('aria-expanded','true');m.querySelector('[role=menuitem]')?.focus();
}
{
  if(typeof window!=='undefined'&&window.addEventListener&&typeof document!=='undefined'){
    // On a phone, the menu row steps aside while a field has the keyboard.
    document.addEventListener('focusin',e=>{const t=e.target;if(t&&/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName||'')&&!['checkbox','radio','button','submit'].includes(t.type))document.body.classList.add('nv-typing')});
    document.addEventListener('focusout',()=>document.body.classList.remove('nv-typing'));
    document.addEventListener('click',e=>{const m=$('nv-more-menu');if(m&&!m.contains(e.target)&&e.target!==$('more-tab')&&!$('more-tab')?.contains(e.target)){m.remove();$('more-tab')?.setAttribute('aria-expanded','false')}});
    if(document.readyState==='loading')window.addEventListener('DOMContentLoaded',()=>nvApply());else setTimeout(()=>nvApply(),0);
    if(typeof portalWho==='function')portalWho().then(()=>nvApply(),()=>{});   // the choice is per account
  }
}
