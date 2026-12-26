/* Small accessibility and convenience helpers on top of the portal (hub 1.210.1, the quality-of-life pass; docs/audits/qol-2026-12-21/).
   Loaded after route.js and before app.js. Nothing here calls the hub or keeps anything in the browser's storage. Every top-level name
   starts with polish.
   1. The tab's title says where you are ("Board · AI Hub", "Jobsite · AI Hub"), so tabs, history and bookmarks can be told apart.
   2. What you typed in a project's checkpoint and handoff boxes stays with that project: opening another project no longer shows (and
      could save) the first one's text; coming back brings it back, for this visit.
   3. A field that has no label gets its placeholder as its accessible name, so a screen reader still names it once text is typed.
   4. A row marked as selected by its look alone (a file, a revision) also says so to assistive technology (aria-current).
   5. Home's "Updated 14:03:07" line is not read out every few seconds; only its problems are. */

/* ---- 1. Page title ---- */
let polishHub='',polishCount=0;
const POLISH_PLACES={home:'',projects:'Projects',connections:'Connect devices',board:'Board',talk:'Talk',skills:'Skills',memories:'Memories',status:'Status',settings:'Settings'};
function polishPlace(){
  const v=typeof currentView==='string'?currentView:'home';
  if(v==='detail')return typeof current==='object'&&current&&current.name?String(current.name):'Project';
  if(v==='settings'&&typeof settingsTabs==='object'&&settingsTabs&&settingsTabs.current==='approvals'&&document.getElementById('review-tab'))return 'Review';   // 1.307.0
  return POLISH_PLACES[v]||'';
}
function polishTitle(name){
  if(typeof name==='string'&&name)polishHub=name;
  if(!polishHub)polishHub=String(document.title||'').split(' · ').pop()||'AI Hub';
  const place=polishPlace(),t=(polishCount>0?'('+polishCount+') ':'')+(place?place+' · '+polishHub:polishHub);
  if(document.title!==t)document.title=t;
  return t;
}
/* Hub 1.222.0: how many things wait for you goes in front, "(2) Board · AI Hub"; none shows no count (static/js/waiting-count.js). */
function polishTitleCount(n){polishCount=Math.max(0,Math.floor(+n)||0);return polishTitle()}

/* ---- 2. Drafts stay with their project ---- */
const POLISH_DRAFT_FIELDS=['summary','prompt','next-steps','handoff-note','handoff-agent'];
const polishDrafts=typeof wdStore==='function'?wdStore('project'):new Map();   // project id -> {field id: text}; 1.305.0: through a reload too (static/js/drafts.js)
let polishDraftLine=null;
function polishDraftSwitch(from,to){
  if(!to||from===to)return;
  const keep={};let any=false;
  for(const id of POLISH_DRAFT_FIELDS){const f=document.getElementById(id);if(f&&f.value){keep[id]=f.value;any=true}}
  if(from){if(any)polishDrafts.set(from,keep);else polishDrafts.delete(from)}
  const back=polishDrafts.get(to)||{};
  for(const id of POLISH_DRAFT_FIELDS){const f=document.getElementById(id);if(f)f.value=back[id]||''}
  polishDraftSay(to,back);
  if(typeof wdWho==='function'&&!wdWho())wdReady().then(()=>{   // opened before the hub said who you are
    const late=polishDrafts.get(to),none=!POLISH_DRAFT_FIELDS.some(id=>document.getElementById(id)?.value);
    if(late&&none&&typeof current==='object'&&current&&current.id===to){for(const id of POLISH_DRAFT_FIELDS){const f=document.getElementById(id);if(f)f.value=late[id]||''}polishDraftSay(to,late)}
  });
}
/* 1.305.0: one line over the box that got its words back, and what is typed is kept at once. */
function polishDraftSay(id,back){
  if(polishDraftLine){polishDraftLine.remove();polishDraftLine=null}
  if(typeof wdBack!=='function'||!Object.values(back).some(Boolean))return;
  const own=['summary','prompt','next-steps'].some(k=>back[k]),at=document.getElementById(own?'checkpoint-form':'handoff-note'),to=own?at:at&&(at.closest('label')||at);if(!to)return;
  polishDraftLine=wdBack(()=>{polishDraftLine=null;for(const k of POLISH_DRAFT_FIELDS){const f=document.getElementById(k);if(f)f.value=''}polishDrafts.delete(id);const f=document.getElementById(own?'summary':'handoff-note');if(f)f.focus()});
  const fold=own&&document.getElementById('checkpoint-panel');if(fold&&fold.classList.contains('is-closed')&&typeof pfOpen==='function')pfOpen(fold,true);
  if(own)to.prepend(polishDraftLine);else to.before(polishDraftLine);
}
function polishDraftKeep(){
  const id=typeof current==='object'&&current&&current.id;if(!id)return;
  const keep={};for(const k of POLISH_DRAFT_FIELDS){const f=document.getElementById(k);if(f&&f.value)keep[k]=f.value}
  if(Object.keys(keep).length)polishDrafts.set(id,keep);else{polishDrafts.delete(id);if(polishDraftLine){polishDraftLine.remove();polishDraftLine=null}}
}

/* ---- 3. Names for fields that have none ---- */
const polishNamed=new WeakSet();
function polishNeedsName(c){
  const type=(c.getAttribute('type')||'').toLowerCase();
  if(['hidden','checkbox','radio','file','button','submit','reset','image','range','color'].includes(type))return false;
  if(c.getAttribute('aria-label')||c.getAttribute('aria-labelledby')||c.getAttribute('title'))return false;
  const wrap=c.closest&&c.closest('label');
  if(wrap){
    let own='';for(const n of wrap.childNodes)if(n!==c&&!(n.contains&&n.contains(c)))own+=n.textContent||'';
    if(own.trim())return false;
  }
  if(c.id&&c.ownerDocument.querySelector){
    let found=null;try{found=c.ownerDocument.querySelector('label[for="'+String(c.id).replace(/["\\]/g,'\\$&')+'"]')}catch(e){}
    if(found&&found.textContent.trim())return false;
  }
  return true;
}
function polishNameFor(c){
  const ph=(c.getAttribute('placeholder')||'').trim();
  if(ph)return ph;
  if(c.tagName==='SELECT'&&c.options&&c.options.length){
    const first=c.options[0];
    if(first&&(first.value===''||first.disabled))return (first.textContent||'').trim();   // "Any project", "Choose…": the prompt option names the menu
  }
  return '';
}
function polishNameFields(root){
  let n=0;
  for(const c of (root||document).querySelectorAll('input,select,textarea')){
    if(polishNamed.has(c))continue;
    polishNamed.add(c);
    if(!polishNeedsName(c))continue;
    const name=polishNameFor(c);
    if(name){c.setAttribute('aria-label',name);c.dataset.polishNamed='1';n++}
  }
  return n;
}

/* ---- 4. Selected rows say so ---- */
const POLISH_SELECTABLE='.file,.fx-row,.history-item',POLISH_SELECTED='.file.selected,.fx-row.selected,.history-item.selected';
function polishMarkSelected(node){
  if(!node||!node.matches||!node.matches(POLISH_SELECTABLE))return;
  if(node.classList.contains('selected'))node.setAttribute('aria-current','true');
  else if(node.getAttribute('aria-current')==='true')node.removeAttribute('aria-current');
}

/* ---- 5. Home's update line ---- */
/* Home rewrites "Updating Home… / Updated 14:03:07" every few seconds; as a live region that was read out each time. The line itself is
   no longer live (static/index.html); what is worth hearing (a part that could not load, updates paused, a lost session) is copied to a
   hidden status line beside it. */
function polishHomeSaid(text){
  const t=String(text||'').trim();
  return /^(updating|updated|loading)\b/i.test(t)?'':t;
}
function polishHomeWatch(){
  const line=document.getElementById('home-state'),said=document.getElementById('home-state-said');
  if(!line||!said||typeof MutationObserver!=='function')return;
  const copy=()=>{const t=polishHomeSaid(line.textContent);if(said.textContent!==t)said.textContent=t};
  new MutationObserver(copy).observe(line,{childList:true,characterData:true,subtree:true});
  copy();
}

/* ---- Wiring ---- */
function polishStart(){
  const after=(name,fn)=>{const f=window[name];if(typeof f==='function')window[name]=fn(f)};
  after('view',f=>function(...args){const r=f.apply(this,args);try{polishTitle()}catch(e){}return r});
  after('openProject',f=>function(id,...rest){
    const from=typeof current==='object'&&current?current.id:null;
    try{polishDraftSwitch(from,id)}catch(e){}
    const p=f.call(this,id,...rest);
    Promise.resolve(p).then(()=>{try{polishTitle()}catch(e){}},()=>{
      // the project did not open: the page is still on the one before, so give it its own text back
      try{const now=typeof current==='object'&&current?current.id:null;if(now!==id)polishDraftSwitch(id,now||from)}catch(e){}
    });
    return p;
  });
  polishTitle();
  if(document.addEventListener)document.addEventListener('input',e=>{if(e.target&&POLISH_DRAFT_FIELDS.includes(e.target.id))polishDraftKeep()});
  try{polishHomeWatch()}catch(e){}
  if(typeof MutationObserver!=='function'||!document.body)return;
  let timer=0;
  const sweep=()=>{timer=0;try{polishNameFields(document)}catch(e){}};
  new MutationObserver(list=>{
    for(const m of list){
      if(m.type==='attributes'){polishMarkSelected(m.target);continue}
      for(const n of m.addedNodes){
        if(n.nodeType!==1)continue;
        polishMarkSelected(n);
        if(n.querySelectorAll)for(const s of n.querySelectorAll(POLISH_SELECTED))polishMarkSelected(s);
      }
      if(!timer&&m.addedNodes.length)timer=setTimeout(sweep,350);
    }
  }).observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['class']});
  sweep();
}
if(typeof document!=='undefined'&&typeof window!=='undefined'&&!window.polishNoStart)polishStart();
