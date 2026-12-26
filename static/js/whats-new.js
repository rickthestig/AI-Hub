/* What's new after an update (hub 1.224.0; feature idea 13 in docs/audits/qol-2026-12-21/usability.md). Loaded after view-link.js and before
   app.js. Every top-level name starts with whatsNew or WHATS_NEW.
   - After the hub's version changed, the bell shows a dot, and the notification pane (static/js/recent-messages.js) starts with a small card that
     names up to four things from the release notes of the versions since the one the person last saw, with See all changes (the notes themselves,
     drawn by the portal's Markdown renderer, static/js/markdown.js) and Dismiss. It never takes room on a page or focus (1.285.0; it stood above
     the page's heading before). Since hub 1.269.0 it holds only the names, in one run of text; what each does is in the notes.
   - The notes are the hub's own docs/releases/<version>.md, read with release_notes (hubstore/release_notes.py). A hub installed without
     that folder answers none, and then nothing shows.
   - "The version I last saw" is the choice aihub-seen-version, which static/js/prefs-sync.js copies to the account: the card shows once
     per person, on whichever browser they open first, and Dismiss or See all changes there settles it for their other browsers too. With
     syncing off it is once per browser. Someone new has no last version: they start at the one running and get no backlog.
   - Jump to has "What's new in this hub", which opens the notes again later. So do the Settings menu (What's new, just above Help) and
     the Help pop-up (hub 1.227.0), for everyone who may read the notes.
   The words follow Settings, Updates (static/js/updates.js): "this hub", "version 1.224.0". */
const WHATS_NEW_KEY='aihub-seen-version',WHATS_NEW_SYNC_WAIT=8000,WHATS_NEW_NAME=54,WHATS_NEW_WORDS=7;   // a name on the card: letters at most, and words where the notes give no name
let whatsNewMem='',whatsNewShown=null,whatsNewLast=null,whatsNewFrom=null;
function whatsNewParts(v){const m=/^(\d{1,5})\.(\d{1,5})\.(\d{1,5})$/.exec(String(v||''));return m?[+m[1],+m[2],+m[3]]:null}
/* -1, 0 or 1 by the numbers (1.9.0 is before 1.10.0); a version that cannot be read counts as before everything. */
function whatsNewCompare(a,b){
  const x=whatsNewParts(a),y=whatsNewParts(b);
  if(!x||!y)return x?1:y?-1:0;
  for(let i=0;i<3;i++)if(x[i]!==y[i])return x[i]<y[i]?-1:1;
  return 0;
}
function whatsNewBefore(v){const p=whatsNewParts(v);if(!p)return '';return p[2]>0?[p[0],p[1],p[2]-1].join('.'):p[1]>0?[p[0],p[1]-1,0].join('.'):p[0]>0?[p[0]-1,0,0].join('.'):''}
function whatsNewSeen(){
  let v='';
  try{v=localStorage.getItem(WHATS_NEW_KEY)||''}catch(e){v=whatsNewMem}
  return whatsNewParts(v)?v:'';
}
function whatsNewMark(v){
  if(!whatsNewParts(v))return;
  whatsNewMem=v;
  try{if(localStorage.getItem(WHATS_NEW_KEY)!==v)localStorage.setItem(WHATS_NEW_KEY,v)}catch(e){}
}
/* Wait until the account's choices have arrived in this browser (or it is clear they will not), so a version seen on another device is
   known before anything is decided here. */
async function whatsNewSynced(){
  const state=()=>{try{return typeof prefsSync==='object'&&prefsSync&&typeof prefsSync.status==='function'?prefsSync.status():null}catch(e){return null}};
  const until=Date.now()+WHATS_NEW_SYNC_WAIT;
  for(;;){
    const s=state();
    if(!s||s.on===false||s.account)return s;
    if(Date.now()>=until)return s;
    await new Promise(r=>setTimeout(r,250));
  }
}
/* hub 1.269.0: a line of the notes as the name of the thing: its bold lead without the full stop, or its first few words. Plain words: the
   marks of Markdown are out. A long one ends at a word with three dots, so that four of them always fit the card (style.css, .whats-new). */
function whatsNewName(text){
  const lead=/^\*\*(.+?[.!?:])\*\*/.exec(String(text||'').trim());   // 1.312.6: "**On a phone** the menu ..." is a sentence, not a name
  const words=(lead?lead[1]:String(text||'')).replace(/\[([^\]]*)\]\([^)]*\)/g,'$1').replace(/\*\*|`/g,'').replace(/[\s.:;,…]+$/,'').trim().split(/\s+/);
  let n=1;
  while(n<words.length&&(lead||n<WHATS_NEW_WORDS)&&words.slice(0,n+1).join(' ').length<=WHATS_NEW_NAME)n++;
  return n<words.length?words.slice(0,n).join(' ').replace(/[.:;,]+$/,'')+'…':words.join(' ');
}
/* What stands before the names when nothing in these versions is new: a name such as "Sub agents" is then something that changed. */
function whatsNewKind(notes){
  const has=w=>(notes||[]).some(n=>new RegExp('^## +(?:'+w+')\\s*$','im').test(n.text));
  return has('New|Added')?'':has('Changed|Improved')?'Changed: ':has('Fixed')?'Fixed: ':'';
}
/* A note's Markdown under the pop-up's own headings: its "# title" line is dropped (the title is drawn as a heading here) and every other
   heading moves one level down (markdown.js already draws "##" as a third-level heading), outside code blocks. */
function whatsNewShift(text){
  let fenced=false,first=true;const out=[];
  for(const line of String(text).split('\n')){
    if(/^ {0,3}(```|~~~)/.test(line))fenced=!fenced;
    else if(!fenced&&/^#{1,6}\s/.test(line)){
      if(first&&/^#\s/.test(line)){first=false;continue}
      first=false;out.push(('#'+line).replace(/^#{7,}/,'######'));continue;
    }
    if(line.trim())first=false;
    out.push(line);
  }
  return out.join('\n');
}
function whatsNewNote(n){
  const sec=el('section',undefined,'whats-new-note');
  sec.append(el('h3',n.title||'Version '+n.version));
  if(typeof mdParse==='function'&&typeof mdBuild==='function'){
    try{sec.append(mdBuild(mdParse(whatsNewShift(n.text)),{path:'docs/releases/'+n.version+'.md',has:()=>false,open:async()=>{}}))}
    catch(e){sec.append(el('pre',n.text,'preview-text'))}
  }else sec.append(el('pre',n.text,'preview-text'));
  if(n.cut)sec.append(el('p','This note is longer than fits here. The rest is in docs/releases/'+n.version+'.md.','muted small-note'));
  return sec;
}
function whatsNewAll(r){
  if(!r||!r.notes||!r.notes.length)return false;
  if(typeof document.querySelector==='function'&&document.querySelector('dialog[open]:not(.bs-held)'))return false;
  let d=document.getElementById('whats-new-dialog');
  if(!d){
    d=el('dialog',undefined,'wide whats-new-dialog');d.id='whats-new-dialog';d.setAttribute('aria-labelledby','whats-new-all-title');
    const head=el('div',undefined,'dialog-head'),h=el('h2','What changed in this hub');h.id='whats-new-all-title';
    const sub=el('p',undefined,'muted');sub.id='whats-new-all-sub';head.append(h,sub);
    const body=el('div',undefined,'dialog-body');body.id='whats-new-all-body';
    const acts=el('div',undefined,'actions'),close=el('button','Close');close.type='button';close.onclick=()=>shut(d);acts.append(close);
    d.append(head,body,acts);
    d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});
    d.addEventListener('click',e=>{if(e.target===d)shut(d)});
    d.addEventListener('close',()=>{   // hub 1.227.0: opened from the Settings menu (which closed behind it) or from a card that is gone now: focus is not left nowhere
      const from=d._from;d._from=null;
      setTimeout(()=>{
        const at=document.activeElement;
        if(at&&at!==document.body&&at.offsetParent)return;   // the browser already put focus back somewhere that shows
        const back=[from,document.getElementById('main')].find(n=>n&&(n.id==='main'||n.isConnected!==false&&n.offsetParent));
        if(back)try{back.focus({preventScroll:true})}catch(e){}
      },30);
    });
    document.body.append(d);
  }
  d._from=whatsNewFrom;whatsNewFrom=null;
  document.getElementById('whats-new-all-sub').textContent='Version '+r.version+' runs now. These are the release notes'+(r.after?' after version '+r.after:'')+', newest first.';
  const parts=r.notes.map(whatsNewNote);
  if(r.more>0)parts.push(el('p',(r.more===1?'One earlier version is':r.more+' earlier versions are')+' not shown here. Every note is in the hub\'s docs/releases folder.','muted small-note'));
  document.getElementById('whats-new-all-body').replaceChildren(...parts);
  openDialog(d);
  return true;
}
function whatsNewDismiss(){
  if(whatsNewShown)whatsNewMark(whatsNewShown.version);
  const card=document.getElementById('whats-new');
  if(card)card.remove();
  whatsNewShown=null;
  if(typeof recentMark==='function')recentMark();
}
function whatsNewCard(r){
  let card=document.getElementById('whats-new');
  if(card)card.remove();
  card=el('section',undefined,'whats-new');card.id='whats-new';card.setAttribute('aria-labelledby','whats-new-title');
  const box=el('div',undefined,'whats-new-text'),h=el('h3','What\'s new in version '+r.version);h.id='whats-new-title';h.title='You last saw version '+r.after+'.';
  const names=(r.highlights||[]).slice(0,4).map(line=>whatsNewName(line.text)).filter(Boolean);
  box.append(h);if(names.length)box.append(el('p',whatsNewKind(r.notes)+names.join(' · '),'whats-new-names'));
  const acts=el('div',undefined,'actions start'),all=el('button','See all changes','sm');all.type='button';all.id='whats-new-all';
  all.onclick=()=>{whatsNewFrom=document.getElementById('hub-tool-bell');if(typeof recentShow==='function')recentShow(false,false);if(whatsNewAll(r))whatsNewDismiss();whatsNewFrom=null};
  const x=el('button','Dismiss','ghost sm');x.type='button';x.id='whats-new-dismiss';x.onclick=()=>whatsNewDismiss();
  acts.append(all,x);card.append(box,acts);
  if(typeof recentPanel==='function')recentPanel();
  const at=document.getElementById('notes-new');if(!at)return null;
  at.replaceChildren(card);whatsNewShown=r;
  if(typeof recentMark==='function')recentMark();
  return card;
}
/* Decide once per page load. Returns what it did, for the node test: 'card', 'new', 'same', 'none', 'refused' or 'failed'. */
async function whatsNewCheck(){
  const who=typeof portalWho==='function'?await portalWho():null;
  if(!who||!portalMay('release_notes',who))return 'refused';
  await whatsNewSynced();
  const seen=whatsNewSeen();
  let r=null;
  try{r=await api('release_notes',{after:seen},typeof portalDeadline==='function'?portalDeadline():undefined)}catch(e){return 'failed'}
  if(!r||!whatsNewParts(r.version))return 'failed';
  whatsNewLast=r;
  if(!seen){whatsNewMark(r.version);return 'new'}                  // someone new starts here: no backlog
  if(whatsNewCompare(seen,r.version)>=0)return 'same';              // nothing newer (or the hub went back a version)
  if(!r.notes||!r.notes.length){whatsNewMark(r.version);return 'none'}   // an update with no notes on this install: nothing to show
  whatsNewCard(r);
  return 'card';
}
/* Jump to, the Settings menu and Help: the notes again, whenever wanted. o.from: what gets focus back when the notes close; o.before: waited
   for once there are notes to show and before they open (Help closes itself there, because one pop-up never opens over another). */
async function whatsNewAgain(o){
  let r=whatsNewShown;
  if(!r){
    const now=whatsNewLast&&whatsNewLast.version||'';
    r=await api('release_notes',{after:whatsNewBefore(now||whatsNewSeen())});
  }
  if(!r.notes||!r.notes.length){notice(r.available===false?'This hub was installed without its release notes.':'There are no release notes for version '+r.version+' on this hub.');return false}
  if(o&&typeof o.before==='function')await o.before();
  whatsNewFrom=o&&o.from||null;
  if(whatsNewAll(r)&&whatsNewShown)whatsNewDismiss();
  whatsNewFrom=null;
  return true;
}
/* The Settings menu at the foot of the sidebar (hub 1.227.0): "What's new" sits just above Help, added the way Keyboard shortcuts
   (static/js/shortcuts.js) and Help (static/js/help.js) add theirs. The menu is the same in the Animated and the Classic look and with the
   shorter menu. Only someone who may read release notes sees it; who that is can arrive after the page, so it is asked each time the
   menu opens. Pressing it closes the menu and hands focus to the Settings button, which gets it back when the notes close. */
function whatsNewPlaces(){
  const menu=document.getElementById('settings-menu'),toggle=document.getElementById('settings-toggle');
  if(!menu||document.getElementById('whats-new-open'))return null;
  const b=el('button','What\'s new','ghost sm');b.id='whats-new-open';b.type='button';b.setAttribute('aria-haspopup','dialog');
  b.onclick=run(()=>{
    menu.hidden=true;
    if(toggle){toggle.setAttribute('aria-expanded','false');try{toggle.focus({preventScroll:true})}catch(e){}}
    return whatsNewAgain({from:toggle});
  });
  const place=()=>{
    b.hidden=!portalMay('release_notes');
    const help=document.getElementById('help-open');
    if(help&&help.parentNode===menu){if(menu.lastElementChild!==help)menu.append(help);menu.insertBefore(b,help)}   // Help stays last, this one just above it
    else if(menu.lastElementChild!==b)menu.append(b);
  };
  place();
  if(toggle)toggle.addEventListener('click',place);   // static/app.js puts its own entries in order each time the menu opens: this runs after it
  if(typeof portalWho==='function')Promise.resolve(portalWho()).then(()=>{b.hidden=!portalMay('release_notes')},()=>{});
  return b;
}
function whatsNewStart(){
  window.jumpToExtras=window.jumpToExtras||[];
  window.jumpToExtras.push(()=>portalMay('release_notes')?[{label:'What\'s new in this hub',hint:'Help',run:run(()=>whatsNewAgain())}]:[]);
  // Seen on another device meanwhile: the card goes here too.
  window.addEventListener('aihub-prefs',()=>{if(whatsNewShown&&whatsNewCompare(whatsNewSeen(),whatsNewShown.version)>=0){const c=document.getElementById('whats-new');if(c)c.remove();whatsNewShown=null;if(typeof recentMark==='function')recentMark()}});
  const go=()=>{whatsNewCheck().catch(()=>{})};
  if(document.readyState==='complete')setTimeout(go,1500);else window.addEventListener('load',()=>setTimeout(go,1500));
  // The menu entry: once every script has set the page up (static/app.js builds the menu, Help adds its entry on DOMContentLoaded just before this).
  const places=()=>{try{whatsNewPlaces()}catch(e){}};
  if(document.readyState==='complete')setTimeout(places,0);
  else{document.addEventListener('DOMContentLoaded',places);window.addEventListener('load',places)}
}
if(typeof document!=='undefined'&&typeof window!=='undefined'&&!window.whatsNewNoStart)whatsNewStart();
