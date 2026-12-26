/* Panels that open (hub 1.289.0; docs/ui-redesign.md, How a page is laid out): on every Settings page, on a project's Settings tab and on its Overview a
   panel is one line with its name and what it is for. Pressing it opens the panel in place; the browser keeps what you opened (hub.settings.open.<id>).
   - Nothing moves in the page: the panel gets a class, its heading a button, and the line stands in data-said on the heading, so the scripts that fill a
     panel, now or later, find everything where they put it. What was typed in a panel stays when it is closed.
   - A panel that stands alone on its page or part is open and has nothing to press. PF_OPEN start open. On Overview one that has something to say starts open.
   - revealIn(node) in settings-page.js opens the panel around node, so every link, search and Jump to still arrives.
   Loads after settings-page.js. Every top-level name here starts with pf. Nothing here uses innerHTML. */
const PF_PLACES='#settings-view .pane,#pane-settings,#pane-overview';
const PF_SKIP=new Set(['updates','account']);   // Settings pages that are read as a whole
const PF_OPEN=new Set(['settings-approvals-waiting','project-state-panel','continue-panel']);
const pfState={all:false};
function pfKept(panel){try{const v=localStorage.getItem('hub.settings.open.'+pfKey(panel));return v===null?null:v==='true'}catch{return null}}
function pfHead(panel){
  const head=[...panel.children].find(n=>n.matches('h2,h3,.panel-heading')),h=head&&(head.matches('h2,h3')?head:head.querySelector('h2,h3'));
  return h?{head,h}:null;
}
function pfKey(panel){const at=pfHead(panel);return panel.id||(at?at.h.textContent.trim().toLowerCase().replace(/\W+/g,'-'):'')}
/* What the closed line says: the first sentence of the panel's own first grey line, never one of a row in it (1.307.0). */
function pfSaid(panel,head){
  const p=[...panel.querySelectorAll('p.muted,p.small-note')].find(n=>!n.hidden&&n.textContent.trim()&&!(n.closest&&n.closest('.rows,li,table')));
  if(!p||head.contains(p))return '';
  const text=p.textContent.trim().replace(/\s+/g,' '),first=(/^.+?[.!?](?= [A-Z]|$)/.exec(text)||[text])[0];
  return first.length>200?first.slice(0,199).replace(/\s+\S*$/,'')+'…':first;   // the style cuts it to one line
}
function pfShown(panel,place){
  if(panel.hidden||panel.classList.contains('hv-off'))return false;
  for(let n=panel.parentNode;n&&n!==place;n=n.parentNode)if(n.hidden)return false;
  return true;
}
function pfPart(panel,place){let n=panel;while(n.parentNode!==place)n=n.parentNode;return n.dataset.settingsSub||''}
function pfSet(panel,on){
  const b=panel.querySelector('.part-toggle');panel.classList.toggle('is-closed',!on);if(b)b.setAttribute('aria-expanded',String(on));
}
/* Open or close one, by the person (kept) or by a link to something in it (not kept). */
function pfOpen(panel,on,keep){
  pfSet(panel,on);panel.dataset.partSet='1';
  if(keep)try{localStorage.setItem('hub.settings.open.'+pfKey(panel),String(on))}catch{}
}
function pfPanel(panel,place,alone){
  const at=pfHead(panel);if(!at)return;
  const {head,h}=at;let b=[...h.children].find(n=>n.classList.contains('part-toggle'));
  if(!b){
    b=el('button',undefined,'part-toggle');b.type='button';b.append(...h.childNodes);h.append(b);
    h.classList.add('part-h');head.classList.add('part-head');
    b.onclick=()=>{if(!panel.classList.contains('is-alone'))pfOpen(panel,panel.classList.contains('is-closed'),true)};
    head.addEventListener('click',e=>{if(e.target===head||e.target===h)b.click()});
  }
  panel.classList.add('part-fold');panel.classList.toggle('is-alone',alone);
  if(alone){b.removeAttribute('aria-expanded');panel.classList.remove('is-closed');return}
  const said=pfSaid(panel,head);if((head.dataset.said||'')!==said)head.dataset.said=said;
  if(pfState.all)return pfSet(panel,true);
  if(panel.dataset.partSet)return pfSet(panel,!panel.classList.contains('is-closed'));
  const kept=pfKept(panel),busy=place.id==='pane-overview'&&panel.id!=='checkpoint-panel'&&!/^Nothing\b/.test(said||head.textContent.replace(h.textContent,'').trim());
  pfSet(panel,kept===null?PF_OPEN.has(panel.id)||busy:kept);
}
function pfDraw(){
  for(const place of document.querySelectorAll(PF_PLACES)){
    if(PF_SKIP.has(place.id.replace('settings-pane-','')))continue;
    const all=[...place.querySelectorAll('.panel')].filter(p=>!p.parentNode.closest('.panel,dialog')&&!p.classList.contains('settings-intro')),count={};
    for(const p of all)if(pfShown(p,place)){const k=pfPart(p,place);count[k]=(count[k]||0)+1}
    for(const p of all)if(p.classList.contains('settings-fold')){const h=[...p.children].find(n=>n.matches('h3')),said=h?pfSaid(p,h):'';if(h&&(h.dataset.said||'')!==said)h.dataset.said=said}   // folded before by settings-page.js: the same line
      else pfPanel(p,place,place.id!=='pane-overview'&&(count[pfPart(p,place)]||0)<2&&pfShown(p,place));
  }
}
/* Every panel open and staying so, for the layout check. */
function pfAll(on){pfState.all=on;if(on)for(const p of document.querySelectorAll('.settings-fold.is-closed'))p.querySelector('.settings-heading').click();pfDraw()}
if(typeof MutationObserver==='function'&&typeof document.querySelectorAll==='function'){
  // Before the next picture is drawn: a panel that was filled again has a new heading, which needs its button.
  const watch=new MutationObserver(()=>{pfDraw();watch.takeRecords()});
  for(const place of document.querySelectorAll('#settings-view,#pane-settings,#pane-overview'))watch.observe(place,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:['hidden','data-settings-sub']});
  pfDraw();watch.takeRecords();
}
