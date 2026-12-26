/* The notification pane behind the bell (hub 1.285.0; Recent messages alone since 1.222.0; Q-22 and feature idea 4 in
   docs/audits/qol-2026-12-21/usability.md). On top a card says what is new after an update (static/js/whats-new.js); under it are three parts,
   one at a time: Since you last looked and Coming up (static/js/catch-up.js, which moved here from Home) and Messages, this file's own.
   Loaded after waiting-count.js and before app.js. Every top-level name starts with recent or RECENT.
   - Every message the portal shows (base.js notice, through noticeListeners) is kept, the last 20, newest first, with its time and whether
     it was an error, so one that vanished can be read again. Kept for this browser tab's visit only (sessionStorage), per hub address, and
     cleared with Clear; a browser that refuses storage keeps them until the page is left.
   - Never kept: a message from the hub's secret check ("Possible secret found…", secret-checks.js secretChecksNotice), and any message
     that holds something shaped like a key, a token or a password.
   - The bell sits in the quick tools (static/js/shortcuts.js hubToolButton) on every page, in both looks and on a phone. It is a button
     that says whether its list is open (aria-expanded); the list opens under it and takes focus, Escape or a press outside closes it and
     focus goes back to the bell. A dot, and the bell's name ("Notifications, new since you last opened them"), say when something came since the
     pane was last open: a message, an update, or something finished, stuck or decided. */
const RECENT_MAX=20,RECENT_KEY='aihub.recent-messages.';
const RECENT_PARTS=[['seen','Since you last looked'],['next','Coming up'],['messages','Messages']],RECENT_OPENED='aihub.notifications.opened';
let recentMem=null,recentSkip=0,recentUnseen=0,recentOn='',recentCounts={};
function recentKey(){return RECENT_KEY+encodeURIComponent((typeof location==='object'&&location.pathname)||'/')}
/* Does this text hold something shaped like a key, a token or a password? */
function recentLooksSecret(text){
  const s=String(text||'');
  if(/^Possible secrets? found/i.test(s))return true;
  if(/\b(eyJ[\w-]{8,}\.[\w-]{8,}|sk-[\w-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|glpat-[\w-]{16,}|xox[abprs]-[\w-]{10,}|AKIA[0-9A-Z]{16})/.test(s))return true;
  if(/-----BEGIN [A-Z ]*PRIVATE KEY-----/.test(s))return true;
  if(/\b(bearer|password|passwd|secret|token|api[ _-]?key|recovery key)\b["']?(?:\s*[:=]\s*["']?[^\s"']{6,}|\s+is\s+["']?(?=[^\s"']*\d)[^\s"']{6,})/i.test(s))return true;
  if(/[a-z][a-z0-9+.-]*:\/\/[^\s/:@]+:[^\s/@]+@/i.test(s))return true;   // a password inside an address
  return (s.match(/[A-Za-z0-9_+\/=-]{24,}/g)||[]).some(w=>/[A-Za-z]/.test(w)&&/\d/.test(w));   // a long run of mixed letters and digits
}
function recentRead(){
  if(recentMem)return recentMem;
  try{const v=JSON.parse(sessionStorage.getItem(recentKey())||'[]');return Array.isArray(v)?v.filter(m=>m&&typeof m.text==='string'&&m.t>0).slice(0,RECENT_MAX):[]}catch(e){return []}
}
function recentWrite(list){
  try{if(list.length)sessionStorage.setItem(recentKey(),JSON.stringify(list));else sessionStorage.removeItem(recentKey());recentMem=null}catch(e){recentMem=list}
}
/* One message was shown. Returns true when it was kept. */
function recentHeard(text,error){
  const t=String(text==null?'':text).trim();
  if(!t||recentSkip>0||recentLooksSecret(t))return false;
  // a repeat the offline banner takes down as it appears (static/js/offline-banner.js) was never really shown
  if(error&&typeof ofb==='object'&&ofb&&ofb.down&&typeof ofbQuietText==='function'&&ofbQuietText(t)&&Date.now()-ofb.gesture>OFB_GESTURE_MS)return false;
  const list=recentRead(),now=Date.now(),top=list[0];
  if(top&&top.text===t&&!!top.error===!!error){top.t=now;top.n=(top.n||1)+1}   // the same message again: one line, counted
  else list.unshift({t:now,text:t.slice(0,600),error:!!error});
  recentWrite(list.slice(0,RECENT_MAX));
  if(!recentOpenNow()){recentUnseen++;recentMark()}else recentDraw();
  return true;
}
function recentClear(){recentWrite([]);recentUnseen=0;recentMark();recentDraw()}
function recentWhen(t){
  const d=new Date(t),today=new Date();
  const clock=d.toLocaleTimeString([],{hour:'numeric',minute:'2-digit'});
  return d.toDateString()===today.toDateString()?clock:d.toLocaleDateString([],{month:'short',day:'numeric'})+', '+clock;
}
function recentOpened(){const v=typeof prefGet==='function'?prefGet(RECENT_OPENED,0):0;return typeof v==='number'?v:0}
function recentMark(){
  const b=document.getElementById('hub-tool-bell');
  if(!b)return;
  const news=recentUnseen>0||!recentOpenNow()&&(typeof cuFresh==='function'&&cuFresh(recentOpened())||document.getElementById('whats-new'));
  b.classList.toggle('has-dot',!!news);
  const name='Notifications'+(recentUnseen>0?', '+recentUnseen+(recentUnseen===1?' new message':' new messages'):news?', new since you last opened them':'');
  b.setAttribute('aria-label',name);b.title=name;
}
function recentOpenNow(){const p=document.getElementById('recent-messages');return !!p&&!p.hidden}
/* A part's box, for the script that fills it; null where the person has no such part. */
function recentPart(id){recentPanel();return document.getElementById('notes-'+id)}
function recentCount(id,n){
  recentCounts[id]=n;const t=document.getElementById('notes-tab-'+id);if(!t)return;
  const c=t.querySelector('.count');c.textContent=n?String(n):'';c.hidden=!n;
}
function recentHas(id){return id==='messages'||typeof cuMay!=='function'||cuMay()}
function recentPick(id,focus){
  recentOn=id;
  for(const [k] of RECENT_PARTS){
    const t=document.getElementById('notes-tab-'+k),box=document.getElementById('notes-'+k),on=k===id;if(!t||!box)continue;
    t.setAttribute('aria-selected',String(on));t.tabIndex=on?0:-1;box.hidden=!on;if(on&&focus)t.focus({preventScroll:true});
  }
}
function recentPanel(){
  let p=document.getElementById('recent-messages');
  if(p)return p;
  p=el('div',undefined,'hub-pop recent-messages');p.id='recent-messages';p.hidden=true;p.tabIndex=-1;
  p.setAttribute('role','dialog');p.setAttribute('aria-labelledby','recent-messages-title');
  const head=el('div',undefined,'hub-pop-head'),h=el('h2','Notifications'),x=el('button','Close','ghost sm');
  h.id='recent-messages-title';x.type='button';x.id='recent-messages-close';x.onclick=()=>recentShow(false,true);head.append(h,x);
  const fresh=el('div',undefined,'notes-new');fresh.id='notes-new';
  const tabs=el('div',undefined,'notes-tabs');tabs.id='notes-tabs';tabs.setAttribute('role','tablist');tabs.setAttribute('aria-label','Notifications');
  p.append(head,fresh,tabs);
  for(const [id,name] of RECENT_PARTS){
    const t=el('button',undefined,'notes-tab'),c=el('span','','count'),box=el('div',undefined,'notes-part');
    t.type='button';t.id='notes-tab-'+id;t.setAttribute('role','tab');t.setAttribute('aria-controls','notes-'+id);c.hidden=true;t.append(el('span',name),c);t.onclick=()=>recentPick(id);
    box.id='notes-'+id;box.hidden=true;box.tabIndex=-1;box.setAttribute('role','tabpanel');box.setAttribute('aria-labelledby',t.id);
    if(id!=='messages')box.append(el('p','Loading…','muted note-none'));
    tabs.append(t);p.append(box);
  }
  tabs.addEventListener('keydown',e=>{
    const all=RECENT_PARTS.map(r=>r[0]).filter(recentHas),i=all.indexOf(recentOn),to={ArrowRight:i+1,ArrowLeft:i-1,Home:0,End:all.length-1}[e.key];if(to===undefined)return;
    e.preventDefault();recentPick(all[(to+all.length)%all.length],true);
  });
  const mine=p.children[p.children.length-1],list=el('ol',undefined,'recent-list'),foot=el('div',undefined,'notes-foot'),clear=el('button','Clear','ghost sm');
  list.id='recent-messages-list';clear.type='button';clear.id='recent-messages-clear';clear.onclick=()=>recentClear();
  foot.append(el('p','The last '+RECENT_MAX+' messages this tab showed. They are forgotten when you close it.','muted small-note'),clear);mine.append(list,foot);
  p.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();recentShow(false,true)}});
  const bell=document.getElementById('hub-tool-bell');
  if(bell&&bell.parentNode)bell.parentNode.append(p);else document.body.append(p);
  return p;
}
function recentDraw(){
  const p=recentPanel(),list=p.querySelector('.recent-list'),items=recentRead();
  const rows=items.map(m=>{
    const li=el('li',undefined,'recent-item'+(m.error?' recent-error':'')),when=el('time',recentWhen(m.t),'recent-time');
    try{when.dateTime=new Date(m.t).toISOString()}catch(e){}
    li.append(when);
    if(m.error)li.append(el('strong','Error','recent-kind'));
    li.append(el('span',m.text,'recent-text'));
    if(m.n>1)li.append(el('span','shown '+m.n+' times','recent-times muted'));
    return li;
  });
  if(!rows.length){const none=el('li','No messages yet.','recent-none muted');rows.push(none)}
  list.replaceChildren(...rows);
  const clear=document.getElementById('recent-messages-clear')||p.querySelector('#recent-messages-clear');
  if(clear)clear.hidden=!items.length;
  recentCount('messages',items.length);
}
function recentShow(on,focusBack){
  const p=recentPanel(),bell=document.getElementById('hub-tool-bell');
  if(on===!p.hidden)return;
  if(on){
    for(const [k] of RECENT_PARTS){const t=document.getElementById('notes-tab-'+k);if(t)t.hidden=!recentHas(k)}
    const tabs=document.getElementById('notes-tabs');if(tabs)tabs.hidden=!recentHas('seen');
    recentDraw();recentPick(!recentHas('seen')||recentUnseen>0&&!recentCounts.seen?'messages':recentOn||'seen');
    p.hidden=false;recentUnseen=0;if(typeof prefSet==='function')prefSet(RECENT_OPENED,Math.round(Date.now()/1000));recentMark();
    if(typeof cuRefresh==='function')cuRefresh().catch(()=>{});
    if(bell)bell.setAttribute('aria-expanded','true');
    try{p.focus({preventScroll:true})}catch(e){}
  }else{
    p.hidden=true;
    if(bell){bell.setAttribute('aria-expanded','false');if(focusBack)try{bell.focus({preventScroll:true})}catch(e){}}
  }
}
function recentStart(){
  if(Array.isArray(noticeListeners))noticeListeners.push(recentHeard);
  // The hub's secret check tells through notice() too: its message is never kept, whatever it says.
  if(typeof window.secretChecksNotice==='function'){
    const f=window.secretChecksNotice;
    window.secretChecksNotice=function(...a){recentSkip++;try{return f.apply(this,a)}finally{recentSkip--}};
  }
  if(typeof hubToolButton!=='function')return;
  const bell=hubToolButton({id:'hub-tool-bell',label:'Notifications',order:30,run:()=>recentShow(!recentOpenNow(),false),
    paths:['M6.5 16.5v-5.2a5.5 5.5 0 0 1 11 0v5.2l1.5 2h-14z','M10 20.5a2.1 2.1 0 0 0 4 0']});
  if(!bell)return;
  bell.setAttribute('aria-expanded','false');bell.setAttribute('aria-haspopup','dialog');bell.setAttribute('aria-controls','recent-messages');
  recentPanel();
  document.addEventListener('click',e=>{
    if(!recentOpenNow())return;
    const t=e.target,p=document.getElementById('recent-messages');
    if(t&&(p.contains(t)||bell.contains(t)))return;
    recentShow(false,false);
  });
  document.addEventListener('focusin',e=>{   // focus moved on with Tab: close it behind the person
    if(!recentOpenNow())return;
    const t=e.target,p=document.getElementById('recent-messages');
    if(t&&(p.contains(t)||bell.contains(t)))return;
    recentShow(false,false);
  });
  bell.addEventListener('keydown',e=>{if(e.key==='Escape'&&recentOpenNow()){e.preventDefault();recentShow(false,true)}});
}
if(typeof document!=='undefined'&&typeof window!=='undefined'&&!window.recentNoStart)recentStart();
