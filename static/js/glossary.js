/* Help on the hub's own words, in place (hub 1.225.0; Q-27 of docs/audits/qol-2026-12-21/usability.md). The words of
   static/js/glossary-terms.js get a quiet dotted underline where the portal's headings, labels, tab names and help sentences use them;
   pointing at one, moving to it with Tab or tapping it shows its one-sentence meaning and a "Learn more" link (static/js/help.js opens the
   guide or the Glossary). Settings, General, "Help with words" turns the underlines off; the choice follows the account ('aihub-gloss').

   What it marks: text straight inside h1-h6, label, legend, summary, dt, caption and a small table's column headings, and inside help text
   (p, span, small, li or dd with class muted, small-note, hint, eyebrow or settings-intro), within main, the sidebar and pop-ups. A tab
   name or a sidebar entry is marked too, but stays plain text inside its button: its tip shows while the button is pointed at or focused,
   and goes the moment the button is pressed (hub 1.227.0).
   What it never touches: fields, buttons, links, code, pre, table rows, lists of rows and cards (their text comes from projects, tasks,
   memories, notes and files), pop-up titles, messages, rendered Markdown and file previews, an element the page ships empty and fills
   later (#project-name ...), and anything under data-gloss="off". data-gloss="on" on an element says its text is the portal's own.
   A word is marked once in each panel, the first time it is used there.

   The page redraws often (the board every few seconds), so only what was added is looked at, a little later and in short slices; text is
   only ever wrapped (the word in <span class="gloss-term">, its sentence in a plain <span class="gloss-wrap">), never rewritten, and
   glossClear() puts everything back as it was.
   Every top-level name here starts with gloss or GLOSS. Nothing here uses innerHTML. portal_tests/glossary_help_test.js runs this file
   against a small stand-in page. */
const GLOSS_KEY='aihub-gloss';
const GLOSS_SKIP_TAGS=new Set(['INPUT','TEXTAREA','SELECT','OPTION','OPTGROUP','BUTTON','A','CODE','PRE','KBD','SAMP','VAR','SCRIPT','STYLE','SVG','svg','CANVAS','TIME',
  'TEMPLATE','IFRAME','MARK','ABBR','DFN','TBODY','TFOOT','DATALIST','OUTPUT','PROGRESS','METER','OBJECT','VIDEO','AUDIO','IMG','PICTURE','MATH','math']);
const GLOSS_SKIP_CLASSES=new Set(['gloss-term','gloss-tip','gloss-descs','toasts','toast','md-body','md-view','md-front','preview-box','preview-text','file-list','file-pane',
  'file','timeline','history-item','diff','resume','card','card-foot','card-tags','dialog-head','row-title','row-info','board-card','board-card-wrap','board-note','board-title',
  'board-pre','board-result','board-who','badge','badges','pill','status-chip','chip','count','sr-only','skel','note','project-goal','conv-line','conv-text','conv-title',
  'now-row','now-task','now-result','now-summary','glance-text','glance-summary','glance-name','newest-card','newest-name','newest-desc','tidy-item','tidy-text',
  'tidy-summary','tidy-name','widget-text','widget-note','widget-body','widget-preview','hit-title','po-text','ed-body','ed-note','ed-notes','fx-row','fx-name','fm-name',
  'fm-note','rv-file','memory-comparison','widget-card','cmdk-list','cmdk-item','similar-results','wl-output','wl-event','example-result','banner','error','result','pre-wrap','button','now-computer','hit-excerpt','results-note']);
const GLOSS_LIST_CLASSES=new Set(['rows','row','grid','tasks','board-list','bv-list','board-items','board-item-list','board-item-tasks','board-events','board-done-list',
  'board-as-list','now-list','glance-list','widget-list','tidy-list','wl-events','conv-lines','approvals-widget-list','removal-bulk-list','db-rows','fx-list','token-row','home-row','admins-row']);
const GLOSS_LIST_ROLES=new Set(['list','listitem','listbox','option','table','grid','row','feed','log','menu','menuitem','tree','treeitem']);
const GLOSS_HOST_TAGS=new Set(['H1','H2','H3','H4','H5','H6','LEGEND','LABEL','SUMMARY','DT','CAPTION','FIGCAPTION','TH']);
const GLOSS_HELP_TAGS=new Set(['P','SPAN','SMALL','LI','DD']);
const GLOSS_HELP_CLASSES=new Set(['muted','small-note','hint','eyebrow','settings-intro']);
const GLOSS_INLINE_TAGS=new Set(['SPAN','STRONG','EM','B','I','U','SMALL','Q','CITE','S','SUB','SUP']);
const GLOSS_PANEL_TAGS=new Set(['ARTICLE','DIALOG','DETAILS','SECTION','ASIDE','HEADER','NAV','MAIN']);   // not form or fieldset: a panel's form is part of the panel
const GLOSS_PANEL_CLASSES=new Set(['panel','pane','toolbar','subnav']);
const GLOSS_ROOT_TAGS=new Set(['MAIN','ASIDE','DIALOG']);
const GLOSS_TABLE_HEADS=8;   // a table with more column headings than this is a dense one: its headings stay plain
const GLOSS_SLICE_MS=8;      // how long one slice of marking may take before the page gets its turn again

const glossById=new Map(),glossWordTo=new Map();
let glossRe=null,glossQuick=null,glossOn=true,glossObs=null,glossTimer=0,glossDescBox=null;
const glossQueue=new Set(),glossDescs=new Map();
let glossSlots=typeof WeakSet==='function'?new WeakSet():{has:()=>false,add(){}};
const glossTableOk=typeof WeakMap==='function'?new WeakMap():null;
const glossStats={scans:0,marks:0,ms:0};
let glossSplit=typeof WeakSet==='function'?new WeakSet():{has:()=>false,add(){}};   // text nodes our own wrapping made

/* ---- The words: one pattern for all of them, longest first ---- */
function glossTerms(list){
  glossById.clear();glossWordTo.clear();
  for(const t of list||[]){
    if(!t||!t.id||!Array.isArray(t.match))continue;
    glossById.set(t.id,t);
    for(const w of t.match){const k=String(w).toLowerCase();if(k&&!glossWordTo.has(k))glossWordTo.set(k,t)}
  }
  const words=[...glossWordTo.keys()].sort((a,b)=>b.length-a.length||a.localeCompare(b)).map(w=>w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&').replace(/\s+/g,'\\s+'));
  const src=words.length?'(^|[^\\w-])('+words.join('|')+')(?![\\w-])':'(?!)';
  glossRe=new RegExp(src,'gi');glossQuick=new RegExp(src,'i');
  return glossWordTo.size;
}
function glossReadOn(){try{return localStorage.getItem(GLOSS_KEY)!=='off'}catch(e){return true}}

/* ---- What may be marked: one look at each element on the way down ---- */
function glossHas(cls,set){
  if(!cls||typeof cls!=='string')return false;
  if(cls.indexOf(' ')<0)return set.has(cls);
  for(const c of cls.split(' '))if(c&&set.has(c))return true;
  return false;
}
function glossTableSmall(table){
  if(!table||!table.querySelectorAll)return true;
  let ok=glossTableOk?glossTableOk.get(table):undefined;
  if(ok===undefined){ok=table.querySelectorAll('th').length<=GLOSS_TABLE_HEADS&&!glossHas(table.className,new Set(['dense','od-table','rv-split','rv-pair-table']));if(glossTableOk)glossTableOk.set(table,ok)}
  return ok;
}
/* The state for an element's own text and children, given its parent's; null when nothing under it may be touched.
   host: 0 no, 1 inside a tab or sidebar button (marked, but not a control of its own), 2 a heading, label or help text. */
function glossEnter(n,st){
  const tag=n.tagName;
  if(typeof tag!=='string')return null;
  const cls=n.className,flag=n.getAttribute('data-gloss');
  if(flag==='off'||glossSlots.has(n))return null;
  let host=-1,list=st.list,panel=st.panel,view=st.view,table=st.table;
  if(GLOSS_SKIP_TAGS.has(tag)){
    if(tag!=='BUTTON')return null;
    if(n.getAttribute('role')==='tab'||glossHas(cls,GLOSS_NAV))host=1;else return null;   // a tab's or sidebar entry's name; every other button is left alone
  }
  if(glossHas(cls,GLOSS_SKIP_CLASSES))return null;
  if(n.getAttribute('aria-hidden')==='true')return null;
  const edit=n.getAttribute('contenteditable');
  if(edit!==null&&edit!==undefined&&edit!=='false')return null;
  if(flag==='on'){host=2;list=false}
  else{
    const role=n.getAttribute('role');
    if(role&&GLOSS_LIST_ROLES.has(role))list=true;
    if(glossHas(cls,GLOSS_LIST_CLASSES))list=true;
    if(tag==='TABLE')table=n;
    if(host<0){
      if(GLOSS_HOST_TAGS.has(tag))host=list||(tag==='TH'&&!glossTableSmall(table))?0:2;
      else if(GLOSS_HELP_TAGS.has(tag)&&glossHas(cls,GLOSS_HELP_CLASSES))host=list?0:2;
      else host=GLOSS_INLINE_TAGS.has(tag)?st.host:0;
    }
  }
  if(GLOSS_PANEL_TAGS.has(tag)||glossHas(cls,GLOSS_PANEL_CLASSES)||n.getAttribute('role')==='tablist')panel=n;
  if(tag==='SECTION'&&typeof n.id==='string'&&n.id.slice(-5)==='-view')view=n.id.slice(0,-5);
  if(host===st.host&&list===st.list&&panel===st.panel&&view===st.view&&table===st.table)return st;
  return {host,list,panel,view,table};
}
const GLOSS_NAV=new Set(['nav']);
/* The state at an element that is already on the page: its ancestors, top down. null when it is outside main, the sidebar and pop-ups, or
   under something that must not be touched. */
function glossContext(n){
  const up=[];let c=n,root=null;
  while(c&&c.nodeType===1){up.push(c);if(GLOSS_ROOT_TAGS.has(c.tagName)){root=c}c=c.parentNode}
  if(!root)return null;
  let st={host:0,list:false,panel:root,view:glossView(),table:null};
  for(let i=up.indexOf(root);i>=0;i--){st=glossEnter(up[i],st);if(!st)return null}
  return st;
}
function glossView(){try{return document.body&&document.body.dataset&&document.body.dataset.view||''}catch(e){return ''}}
function glossApplies(t,view){
  if(t.skipIn&&t.skipIn.includes(view))return false;
  if(t.onlyIn&&!t.onlyIn.includes(view))return false;
  return true;
}
function glossScan(root,st,out){
  const kids=root.childNodes;
  if(!kids)return;
  for(let i=0;i<kids.length;i++){
    const n=kids[i];
    if(n.nodeType===3){if(st.host&&n.nodeValue.length>3&&glossQuick.test(n.nodeValue))out.push(n,st)}
    else if(n.nodeType===1){const s=glossEnter(n,st);if(s)glossScan(n,s,out)}
  }
}
/* ---- Marking: wrap the word, keep every character where it was ---- */
function glossDesc(t){
  const id='gloss-d-'+t.id;
  let d=glossDescs.get(id);
  if(d&&d.parentNode===glossDescBox&&glossDescBox.parentNode)return id;
  if(!glossDescBox||!glossDescBox.parentNode){
    glossDescBox=document.createElement('div');glossDescBox.className='gloss-descs';glossDescBox.setAttribute('hidden','');glossDescBox.setAttribute('data-gloss','off');
    document.body.appendChild(glossDescBox);glossDescs.clear();
  }
  d=document.createElement('span');d.id=id;d.textContent=t.short;
  glossDescBox.appendChild(d);glossDescs.set(id,d);
  return id;
}
function glossSpan(t,passive){
  const s=document.createElement('span');
  s.className=passive?'gloss-term gloss-passive':'gloss-term';
  s.setAttribute('data-term',t.id);
  if(!passive){s.setAttribute('tabindex','0');s.setAttribute('role','term');s.setAttribute('aria-describedby',glossDesc(t))}
  return s;
}
function glossSeen(panel,seen){
  let s=seen.get(panel);
  if(!s){
    s=new Set();
    if(panel&&panel.querySelectorAll)for(const x of panel.querySelectorAll('.gloss-term'))s.add(x.getAttribute('data-term'));
    seen.set(panel,s);
  }
  return s;
}
/* A project's own name is no word of the hub's (hub 1.307.0): "Test board (old)" gets no line under board. The places [from, to] in the text where one stands. A
   name that is just the word itself is left out: there it cannot be told from the word. */
function glossNamed(text){
  const out=[],low=text.toLowerCase();
  for(const p of typeof projects!=='undefined'&&Array.isArray(projects)?projects:[]){
    const name=String(p&&p.name||'').toLowerCase();if(name.length<4||glossWordTo.has(name))continue;
    for(let i=low.indexOf(name);i>=0;i=low.indexOf(name,i+name.length))out.push([i,i+name.length]);
  }
  return out;
}
function glossWrap(node,st,seen){
  const text=node.nodeValue,hits=[];let m,named=null;
  if(!node.parentNode)return 0;
  glossRe.lastIndex=0;
  while((m=glossRe.exec(text))){
    const t=glossWordTo.get(m[2].toLowerCase().replace(/\s+/g,' '));
    if(!t||!glossApplies(t,st.view))continue;
    const at=m.index+m[1].length;named=named||glossNamed(text);if(named.some(([a,b])=>at<b&&at+m[2].length>a))continue;
    const s=glossSeen(st.panel,seen);
    if(s.has(t.id))continue;
    s.add(t.id);hits.push([m.index+m[1].length,m[2].length,t]);
  }
  if(!hits.length)return 0;
  if(!(hits.length===1&&hits[0][0]===0&&hits[0][1]===text.length)){
    // The words around a marked word stay with it in one plain span. Straight inside a flex or grid box (a button, a tick-box label) each
    // piece of text would otherwise become an item of its own: the spaces between them would go and the box's gap would come between.
    const all=document.createElement('span');all.className='gloss-wrap';
    node.parentNode.insertBefore(all,node);all.appendChild(node);
  }
  for(let i=hits.length-1;i>=0;i--){
    const [at,len,t]=hits[i],mid=at?node.splitText(at):node;
    if(at)glossSplit.add(mid);
    if(mid.nodeValue.length>len)glossSplit.add(mid.splitText(len));
    const span=glossSpan(t,st.host===1);
    mid.parentNode.insertBefore(span,mid);span.appendChild(mid);
  }
  return hits.length;
}
/* Mark everything under these elements now. Returns how many words were marked. */
function glossMark(roots){
  if(!glossOn||!glossRe)return 0;
  const t0=typeof performance==='object'?performance.now():0,found=[],seen=new Map();let made=0;
  for(const r of roots){
    if(!r||r.nodeType!==1||r.isConnected===false)continue;
    const st=glossContext(r);
    if(st)glossScan(r,st,found);
  }
  for(let i=0;i<found.length;i+=2)made+=glossWrap(found[i],found[i+1],seen);
  glossStats.scans++;glossStats.marks+=made;if(t0)glossStats.ms+=performance.now()-t0;
  return made;
}
/* Put every marked word back as plain text (the switch in Settings, or before the words change). */
function glossClear(root){
  glossHide();
  const from=root||document,all=from.querySelectorAll('.gloss-term');
  for(const s of [...all,...from.querySelectorAll('.gloss-wrap')]){   // the words first, then the plain spans that held them
    const p=s.parentNode;
    if(!p)continue;
    while(s.firstChild)p.insertBefore(s.firstChild,s);
    p.removeChild(s);
    if(p.normalize)p.normalize();
  }
  return all.length;
}
/* The text a label shows without what is inside its controls, whole even when a word in it is marked (static/js/settings-page.js reads
   labels for Find a setting; it used the first text node, which marking cuts short). */
function glossOwnText(n){
  let out='';
  for(const c of n.childNodes||[]){
    if(c.nodeType===3)out+=c.nodeValue;
    else if(c.nodeType===1&&glossHas(c.className,GLOSS_OWN))out+=c.textContent;
    else if(c.nodeType===1&&out)break;   // text after the first control belongs to something else
  }
  return out;
}
const GLOSS_OWN=new Set(['gloss-term','gloss-wrap']);
const GLOSS_OWN_BOXES=new Set(['gloss-term','gloss-wrap','gloss-tip','gloss-descs']);

/* ---- Keeping up with a page that redraws: only what was added, a little later, in short slices ---- */
function glossRoots(){return [...document.querySelectorAll('main,aside,dialog')]}
function glossFlush(){
  glossTimer=0;
  if(!glossOn){glossQueue.clear();return}
  const t0=typeof performance==='object'?performance.now():0;
  try{
    while(glossQueue.size){
      const batch=[];
      for(const n of glossQueue){glossQueue.delete(n);batch.push(n);if(batch.length>=40)break}
      glossMark(batch);
      if(t0&&performance.now()-t0>GLOSS_SLICE_MS&&glossQueue.size){glossSchedule();return}
    }
  }catch(e){glossQueue.clear()}   // help on words is an extra: a page it cannot read is left as it is
}
function glossSchedule(){
  if(glossTimer)return;
  glossTimer=typeof requestIdleCallback==='function'?(requestIdleCallback(glossFlush,{timeout:400}),1):setTimeout(glossFlush,90);
}
function glossAdded(list){
  if(!glossOn)return;
  try{glossTake(list)}catch(e){}
  if(glossQueue.size)glossSchedule();
}
function glossTake(list){
  for(const r of list){
    const added=r.addedNodes;
    if(!added||!added.length)continue;
    const into=r.target&&r.target.nodeType===1?r.target:null;
    if(into&&glossHas(into.className,GLOSS_OWN_BOXES))continue;   // our own wrapping and tip are not news
    if(into&&(glossQueue.has(into)||added.length>6)){glossQueue.add(into);continue}   // a list redrawn whole: one look at the list, not one per row
    for(let i=0;i<added.length;i++){
      const n=added[i];
      if(n.nodeType===1){if(!glossHas(n.className,GLOSS_SKIP_CLASSES)&&!glossHas(n.className,GLOSS_OWN))glossQueue.add(n)}
      else if(n.nodeType===3&&into&&!glossSplit.has(n))glossQueue.add(into);
    }
  }
}
function glossWatch(){
  if(glossObs||typeof MutationObserver!=='function'||!document.body)return;
  glossObs=new MutationObserver(glossAdded);
  glossObs.observe(document.body,{childList:true,subtree:true});
}
/* Turn the underlines on or off. keep=false only applies it (a change that came from another device). */
function glossSet(on,keep){
  glossOn=!!on;
  if(keep!==false){try{if(glossOn)localStorage.removeItem(GLOSS_KEY);else localStorage.setItem(GLOSS_KEY,'off')}catch(e){}}
  if(glossOn){for(const r of glossRoots())glossQueue.add(r);glossSchedule()}else{glossQueue.clear();glossClear()}
  return glossOn;
}

/* ---- The tip ---- */
let glossTip=null,glossAt=null,glossShownAt=0,glossWait=0,glossLeave=0,glossPinned=false,glossSkipFocus=false;
let glossPressed=null;   // hub 1.227.0: the tab or menu entry that was just pressed, and what has not left it since: {host, pointer, focus}
function glossRect(n){const r=n.getBoundingClientRect();return {left:r.left,top:r.top,right:r.right,bottom:r.bottom,width:r.width,height:r.height}}
/* Where the tip goes: above the word when there is room, never over the control the word belongs to (a label's field, a tab) or the small
   box whose figure the word labels (glossTile, hub 1.227.0), inside the window. a: the word's box; size: the tip's {width,height}; vp: the
   window's {width,height}; avoid: the box to keep clear, or null. */
function glossPlace(a,size,vp,avoid){
  const gap=8,edge=8,w=Math.min(size.width,vp.width-edge*2),h=size.height;
  const left=Math.max(edge,Math.min(a.left+a.width/2-w/2,vp.width-w-edge));
  const hits=top=>!!avoid&&top<avoid.bottom&&top+h>avoid.top&&left<avoid.right&&left+w>avoid.left;
  const fits=top=>top>=edge&&top+h<=vp.height-edge;
  const tries=[['above',a.top-gap-h],['below',a.bottom+gap]];
  if(avoid)tries.push(['below',avoid.bottom+gap],['above',avoid.top-gap-h]);
  let pick=tries.find(([,top])=>fits(top)&&!hits(top))||tries.find(([,top])=>fits(top))||tries.find(([,top])=>!hits(top))||tries[0];
  const top=Math.max(edge,Math.min(pick[1],Math.max(edge,vp.height-h-edge)));
  return {left:Math.round(left),top:Math.round(top),side:pick[0]};
}
function glossAvoid(term){
  const host=term.closest('label,summary,[role=tab],button');
  if(!host)return glossTile(term);
  if(host.tagName==='LABEL'){const c=host.control||host.querySelector('input,select,textarea');return c&&c.getBoundingClientRect?glossRect(c):null}
  return glossRect(host);
}
/* hub 1.227.0: a word that is the caption under its figure (a count tile: "21" over "hub-wide", the tiles on Status). The tip opened above
   the word, over the very figure the word labels. The rule, by position only, so it holds for any such box whatever it is made of: going up
   from the word, the first box in which something sits straight above the word's line; when that line is a caption (a few words, not a
   sentence), what is above is at least as tall as the word (a figure or a line of text, not an eyebrow) and the box is a small one, the
   whole box is kept clear: the tip opens under it, or over it when there is no room under. Words in running text, headings of a panel and
   labels are not in such a box and keep what they had. Returns the box to keep clear, or null. */
const GLOSS_TILE={height:240,width:560,caption:48,gap:16,up:3};
function glossTile(term){
  const a=glossRect(term);
  let line=term;
  for(let i=0;i<=GLOSS_TILE.up;i++){
    const box=line.parentNode;
    if(!box||box.nodeType!==1||GLOSS_ROOT_TAGS.has(box.tagName)||box.tagName==='BODY'||box.tagName==='HTML')return null;
    if(glossHas(box.className,GLOSS_OWN)){line=box;i--;continue}   // our own wrapping is not a box: a caption that runs over two lines is still one caption
    const l=glossRect(line);let fig=null;
    for(const c of box.children||[]){
      if(c===line)break;
      const r=glossRect(c);
      if(r.width&&r.height&&r.bottom<=l.top+2)fig=r;   // the nearest one that ends where the line starts: stacked, not beside it
    }
    if(fig){
      if(l.top-fig.bottom>GLOSS_TILE.gap||fig.height<a.height-1)return null;
      if(String(line.textContent||'').trim().length>GLOSS_TILE.caption)return null;
      const b=glossRect(box);
      return b.width&&b.height&&b.height<=GLOSS_TILE.height&&b.width<=GLOSS_TILE.width?b:null;
    }
    line=box;
  }
  return null;
}
function glossBuildTip(){
  const tip=document.createElement('div');tip.className='gloss-tip';tip.id='gloss-tip';tip.setAttribute('role','tooltip');tip.setAttribute('data-gloss','off');
  const name=document.createElement('strong');name.className='gloss-tip-term';
  const text=document.createElement('span');text.className='gloss-tip-text';
  const more=document.createElement('a');more.className='gloss-tip-more';more.textContent='Learn more';
  tip.append(name,text,more);
  if(typeof tip.showPopover==='function')tip.setAttribute('popover','manual');   // above pop-ups and clipping panels alike
  tip.addEventListener('mouseenter',()=>{clearTimeout(glossLeave)});
  tip.addEventListener('mouseleave',()=>{if(!glossPinned)glossLeave=setTimeout(glossHide,220)});
  more.addEventListener('click',e=>{
    const id=glossAt&&glossAt.getAttribute('data-term');
    if(typeof helpOpen!=='function'||!id)return;   // without the Help script the link's own address still says where to go
    e.preventDefault();const back=glossAt;glossHide();helpOpen({term:id,guide:true,from:back});
  });
  more.addEventListener('keydown',e=>{
    if(e.key!=='Tab'||!glossAt)return;
    const term=glossAt;
    if(e.shiftKey){e.preventDefault();term.focus()}   // back to the word, the tip stays
    else{glossSkipFocus=true;term.focus();glossSkipFocus=false;glossHide()}   // on from the word: the browser's own Tab then moves to what follows it
  });
  more.addEventListener('blur',()=>{setTimeout(()=>{if(glossTip&&!glossTip.contains(document.activeElement)&&document.activeElement!==glossAt)glossHide()},0)});
  return tip;
}
function glossShow(term,pinned,plain){   // plain: no Learn more (a tab reached with the keyboard: the link could not be reached from it)
  const t=glossById.get(term.getAttribute('data-term'));
  if(!t||!term.isConnected)return;
  clearTimeout(glossWait);clearTimeout(glossLeave);
  if(!glossTip)glossTip=glossBuildTip();
  const host=term.closest('dialog')||document.body;
  if(glossTip.parentNode!==host)host.appendChild(glossTip);
  const [name,text,more]=glossTip.children;
  name.textContent=t.term;text.textContent=t.short;
  more.href='#help/term/'+encodeURIComponent(t.id);
  // A word inside a tab or a menu entry (no tabindex of its own): its tip is only a label. It must never take a click, because it opens
  // over the neighbouring tab or entry, and a press meant for that neighbour landed on the tip instead (found by the layout check at
  // revision 974: after Memories, Status could not be pressed). Such a tip lets every click through and has no link.
  const quiet=term.getAttribute('tabindex')==null;
  more.setAttribute('aria-label','Learn more about '+t.term);more.hidden=!!plain||quiet;
  glossTip.classList.toggle('is-quiet',quiet);
  glossAt=term;glossPinned=!!pinned;glossShownAt=Date.now();
  glossTip.classList.add('is-shown');
  try{if(glossTip.showPopover&&!glossTip.matches(':popover-open'))glossTip.showPopover()}catch(e){}
  glossMove();
}
function glossMove(){
  if(!glossTip||!glossAt)return;
  if(!glossAt.isConnected){glossHide();return}
  const a=glossRect(glossAt),vp={width:document.documentElement.clientWidth||innerWidth,height:innerHeight};
  if(a.bottom<0||a.top>vp.height||(!a.width&&!a.height)){glossHide();return}
  glossTip.style.maxWidth=Math.min(320,vp.width-16)+'px';
  const size=glossTip.getBoundingClientRect(),p=glossPlace(a,{width:size.width,height:size.height},vp,glossAvoid(glossAt));
  glossTip.style.left=p.left+'px';glossTip.style.top=p.top+'px';glossTip.dataset.side=p.side;
}
function glossHide(){
  clearTimeout(glossWait);clearTimeout(glossLeave);
  if(!glossTip||!glossAt)return;
  glossAt=null;glossPinned=false;
  glossTip.classList.remove('is-shown');
  try{if(glossTip.hidePopover&&glossTip.matches(':popover-open'))glossTip.hidePopover()}catch(e){}
  if(glossTip.parentNode)glossTip.parentNode.removeChild(glossTip);
}
function glossTermOf(target){return target&&target.closest?target.closest('.gloss-term'):null}
/* hub 1.227.0: a tab or menu entry whose name is a glossary word was pressed. Its tip is only a label and the press is the answer to it:
   the tip goes at once (it sat over the next entries until the pointer moved away, and a quick press even let it open afterwards), and it
   stays away until the pointer or the focus has left that entry and come back. */
function glossEntryOf(target){
  const b=target&&target.closest?target.closest('button'):null;
  return b&&b.querySelector&&b.querySelector('.gloss-passive')?b:null;
}
function glossPress(host,pointer){
  clearTimeout(glossWait);
  if(glossAt&&glossAt.classList.contains('gloss-passive'))glossHide();   // this entry's tip, or a neighbour's that reached over it
  const was=glossPressed&&glossPressed.host===host?glossPressed:null;
  glossPressed={host,pointer:pointer||!!(was&&was.pointer),focus:document.activeElement===host||!!(was&&was.focus)};
  if(!glossPressed.pointer&&!glossPressed.focus)glossPressed=null;   // nothing is on the entry any more: nothing to hold back
}
/* Is this entry still held back? by: 'pointer' or 'focus', the way the tip would come. */
function glossHeld(host,by){
  const p=glossPressed;
  if(!p||p.host!==host)return false;
  if(p.host.isConnected===false){glossPressed=null;return false}
  return !!p[by];
}
function glossLeft(host,by){
  const p=glossPressed;
  if(!p||p.host!==host)return;
  p[by]=false;
  if(!p.pointer&&!p.focus)glossPressed=null;
}
function glossListen(){
  const d={addEventListener:(type,fn,opt)=>document.addEventListener(type,e=>{try{fn(e)}catch(err){}},opt)};   // never an error from a hover, a key or a click
  d.addEventListener('pointerover',e=>{
    if(e.pointerType&&e.pointerType!=='mouse')return;   // a finger or pen taps instead
    const term=glossTermOf(e.target);
    if(!term)return;
    if(term===glossAt){clearTimeout(glossLeave);return}
    if(glossPressed&&term.classList.contains('gloss-passive')&&glossHeld(glossEntryOf(term),'pointer'))return;   // pressed, and the pointer has not left it since
    clearTimeout(glossWait);glossWait=setTimeout(()=>glossShow(term,false),280);
  });
  d.addEventListener('pointerdown',e=>{
    if(glossTip&&glossTip.contains(e.target))return;
    const host=glossEntryOf(e.target);
    if(host)glossPress(host,true);
    else if(glossAt&&glossAt.classList.contains('gloss-passive'))glossHide();   // a press anywhere else: a label-only tip is in nobody's way
  });
  d.addEventListener('pointerout',e=>{
    if(glossPressed){const h=glossPressed.host;if(h.contains(e.target)&&!(e.relatedTarget&&h.contains(e.relatedTarget)))glossLeft(h,'pointer')}   // the pointer left the pressed entry
    if(e.pointerType&&e.pointerType!=='mouse')return;
    const term=glossTermOf(e.target);
    if(!term)return;
    clearTimeout(glossWait);
    if(term===glossAt&&!glossPinned&&document.activeElement!==term)glossLeave=setTimeout(glossHide,220);
  });
  d.addEventListener('focusin',e=>{
    if(glossSkipFocus)return;
    const t=e.target;
    if(!t||!t.classList)return;
    if(t.classList.contains('gloss-term')&&!t.classList.contains('gloss-passive')){glossShow(t,false);return}
    if(t.tagName==='BUTTON'){   // a tab or sidebar entry reached with the keyboard: its word's meaning shows beside it
      let seen=false;try{seen=t.matches(':focus-visible')}catch(err){}
      const inner=seen&&!glossHeld(t,'focus')?t.querySelector('.gloss-passive'):null;   // not while it was pressed and focus has not left it since
      if(inner){glossShow(inner,false,true);return}
    }
    if(glossAt&&!(glossTip&&glossTip.contains(t)))glossHide();
  });
  d.addEventListener('focusout',e=>{
    if(glossPressed&&e.target===glossPressed.host&&e.relatedTarget!==e.target)glossLeft(e.target,'focus');   // focus left the pressed entry
    if(!glossAt)return;
    const to=e.relatedTarget;
    if(to&&(to===glossAt||glossTip&&glossTip.contains(to)))return;
    if(glossPinned&&!to)return;   // a pinned tip stays while focus is nowhere (another window); it goes when focus moves on
    if(e.target===glossAt||(e.target&&e.target.contains&&e.target.contains(glossAt)))glossLeave=setTimeout(()=>{if(!(glossTip&&glossTip.contains(document.activeElement)))glossHide()},120);
  });
  d.addEventListener('click',e=>{
    const term=glossTermOf(e.target),entry=glossEntryOf(e.target);
    if(entry)glossPress(entry,false);   // whether a pointer is on the entry was settled at pointerdown (a finger has lifted by now, a key never had one)
    if(!term){if(glossAt&&!(glossTip&&glossTip.contains(e.target)))glossHide();return}
    if(term.classList.contains('gloss-passive'))return;   // the tab or menu entry does its own thing
    e.preventDefault();   // a word inside a label or a summary must not tick the box or fold the section
    if(term===glossAt&&Date.now()-glossShownAt>450)glossHide();else glossShow(term,true);
  });
  d.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&glossAt){e.preventDefault();e.stopPropagation();glossHide();return}   // the tip goes first; a pop-up behind it stays
    const t=e.target;
    if((e.key==='Enter'||e.key===' ')&&t&&t.tagName==='BUTTON'&&glossEntryOf(t)===t){glossPress(t,false);return}   // the entry was pressed with the keyboard
    if(!t||!t.classList||!t.classList.contains('gloss-term')||t.classList.contains('gloss-passive'))return;
    if(e.key==='Enter'||e.key===' '){e.preventDefault();if(t===glossAt)glossHide();else glossShow(t,true);return}
    if(e.key==='Tab'&&!e.shiftKey&&t===glossAt&&glossTip){const more=glossTip.querySelector('.gloss-tip-more');if(more&&!more.hidden){e.preventDefault();more.focus()}}
  },true);
  let raf=0;
  const again=()=>{if(!glossAt||raf)return;raf=requestAnimationFrame(()=>{raf=0;glossMove()})};
  addEventListener('scroll',again,{capture:true,passive:true});addEventListener('resize',again,{passive:true});
}
/* ---- Start: after every other script has set the page up ---- */
let glossStarted=false;
function glossStart(){
  if(glossStarted||typeof GLOSSARY==='undefined'||!glossTerms(GLOSSARY))return;
  glossStarted=true;
  glossOn=glossReadOn();
  // What the page ships empty and fills later holds names and text from the hub, never the portal's own wording.
  try{for(const n of document.querySelectorAll('h1,h2,h3,h4,h5,h6,p,span,small,label,legend,summary,dt,dd,li,th'))if(!n.firstChild)glossSlots.add(n)}catch(e){}
  glossListen();glossWatch();
  addEventListener('aihub-prefs',e=>{const c=e.detail&&e.detail.changed;if(Array.isArray(c)&&c.includes(GLOSS_KEY)){glossSet(glossReadOn(),false);if(typeof helpPrefShown==='function')helpPrefShown()}});
  if(glossOn){for(const r of glossRoots())glossQueue.add(r);glossSchedule()}
}
if(typeof document!=='undefined'&&typeof module==='undefined'){
  const go=()=>{try{glossStart()}catch(e){}};
  if(document.readyState==='complete')setTimeout(go,0);
  else{document.addEventListener('DOMContentLoaded',go);addEventListener('load',go)}   // deferred scripts run before DOMContentLoaded; load is the net under it
}
if(typeof module!=='undefined'&&module.exports)module.exports={glossTerms,glossEnter,glossContext,glossMark,glossClear,glossPlace,glossTile,glossOwnText,glossSet};
