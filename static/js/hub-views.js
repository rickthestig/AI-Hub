/* One-person and team views (hub 1.212.0; section E of docs/audits/qol-2026-12-21/generic.md).
   The portal already knows which kind of hub it is on: portal_whoami answers mode 'single' or 'multi' (portalWho in static/js/base.js).
   - A one-person hub: the Settings panels only an organisation needs (HV_FOLD below) are gathered under one group, "For teams and audits",
     at the foot of their tab (Security, Data, Plugins). The group is closed until you open it, and opening it is remembered for your
     account (hub.settings.open.for-teams, synced like the other Settings folds). Nothing is removed or switched off: Find a setting, a
     link, Jump to or an address that names one of those panels opens the group on the way, for that visit. While the group is closed it
     says what inside needs a look (a legal hold in force, an open detection case, an expired admin API key).
   - A multi-user hub: nothing is folded. Connect devices gets Mine and Everyone above the list of computers (default Mine, remembered for
     your account as aihub.computers.scope); Everyone says whose each row is. A few sentences that say "your" where a team hub means
     everyone's are reworded (HV_SWAPS, hvWords).
   Until the hub has answered, nothing is folded or filtered, so a multi-user hub never flashes a fold. Loaded after settings-page.js and
   settings-groups.js; static/js/connections.js, board.js, status.js and static/ui/command-palette.js call in here only when it loaded.
   Every top-level name here starts with hv or HV. Nothing here uses innerHTML. */
const HV_OPEN_KEY='hub.settings.open.for-teams',HV_SCOPE_KEY='aihub.computers.scope';
// The panels folded on a one-person hub: [Settings tab, panel id, its name, its name in Jump to]. Each is there for an organisation and none
// is needed to run a hub alone: legal holds answer a legal request to keep records; the admin API and metrics are for IT tools and
// scrapers; detections, the flight recorder, signed provenance, policy as code and compliance evidence are what a security team and an
// auditor read; "What this hub publishes" is this hub's own marketplace feed for other hubs. Left where they are, because one person uses
// them too: the audit trail, guardrails, secret checks, key hygiene, share links, issue trackers, chat actions, and browsing and installing
// from other hubs' marketplaces. People, roles, groups, team sign-in, provisioning and hub admins already show only on a multi-user hub.
const HV_FOLD=[
  ['data','settings-data-holds','Legal holds','Legal holds'],
  ['security','settings-admin-api','Admin API and metrics','Admin API and metrics'],
  ['security','settings-detections','Detections','Detections'],
  ['security','settings-flight','Flight recorder','Flight recorder'],
  ['security','settings-provenance','Signed provenance','Signed provenance'],
  ['security','settings-policy-code','Policy as code','Policy as code'],
  ['security','settings-compliance','Compliance evidence','Compliance evidence'],
  ['plugins','market-publish','What this hub publishes','Marketplace: what this hub publishes']];
// What can need a look inside the closed group: one of the hub's existing reads, none of them written to the audit log, and how to count it.
const HV_NEEDS=[
  {op:'data_settings',args:{},tab:'data',panel:'settings-data-holds',count:r=>(r&&r.holds||[]).length,one:'legal hold is in force',many:'legal holds are in force'},
  {op:'detection_cases',args:{state:'open',limit:1},tab:'security',panel:'settings-detections',count:r=>r&&r.counts&&r.counts.open||0,one:'detection case is open',many:'detection cases are open'},
  {op:'admin_api_list',args:{},tab:'security',panel:'settings-admin-api',count:r=>(r&&r.keys||[]).filter(k=>k.state==='expired').length,one:'admin API key has expired',many:'admin API keys have expired'}];
// Sentences that say "you" or "your" where a team hub means more people: [where, on a one-person hub, on a multi-user hub].
const HV_SWAPS=[
  ['#update-note','Asks every enrolled computer seen','Asks every enrolled computer on this hub, other people\'s too, seen'],
  ['#removal-guard-panel p','until you allow it for a while','until someone who may approve it allows it for a while'],
  ['#change-review-panel p','only after you approve it in Settings, Approvals','only after someone who may approve it says yes in Settings, Approvals'],
  ['#popup-tasks .dialog-head p','sent to your computers','sent to this hub\'s computers']];
const HV_INTENT={say:'Show the settings for teams and audits',hv:true,tab:'security',panel:'hv-fold-security',where:'Security › For teams and audits',
  words:'show settings teams team audits audit auditor organisation organization company compliance evidence legal hold holds detections flight recorder provenance policy admin api metrics publish missing hidden folded advanced',
  why:'On a one-person hub the settings only an organisation needs sit in one closed group at the foot of Security, Data and Plugins. They all still work, and opening the group is remembered for your account.'};
let hvMode='';          // '' until the hub answers, then 'single' or 'multi'
let hvVisit=false;      // the group was opened on the way to a panel: for this visit only
let hvNeeds=[],hvNeedsAt=0,hvNeedsSeq=0;
let hvWho=null,hvSeen={total:0,mine:0},hvScopeVisit='';
const hvWas=new Map(),hvWatch={},hvMoves={};
const hvHash0=typeof location!=='undefined'?location.hash:'';   // the address as it was given, before static/js/route.js rewrites it

/* ---- the rules, on plain values (portal_tests/hub_views_test.js) ---- */
function hvFolds(mode){return mode==='single'}
function hvOpenNow(mode,pref,visit){return !hvFolds(mode)||!!pref||!!visit}
function hvTabs(list=HV_FOLD){return [...new Set(list.map(f=>f[0]))]}
function hvList(names){return names.length<2?names.join(''):names.slice(0,-1).join(', ')+' and '+names[names.length-1]}
function hvAbout(names){
  return (names.length?'Inside: '+hvList(names)+'. ':'')+'These are for an organisation with several people or an auditor to answer to, and everything in here still works on a one-person hub.';
}
// A part of a tab (settings-page.js SETTINGS_SUBS) that holds folded panels and nothing else: it leaves the tab's menu while the group is closed.
function hvPartFolded(tab,part,subs,subOf,list=HV_FOLD){
  const parts=subs&&subs[tab];if(!parts||!part||parts[0][0]===part||!parts.some(p=>p[0]===part))return false;
  const folded=list.filter(f=>f[0]===tab).map(f=>f[1]);
  const here=Object.keys(subOf||{}).filter(id=>subOf[id]===part);
  return here.some(id=>folded.includes(id))&&here.every(id=>folded.includes(id));
}
// Does an address name a folded part (#settings/security/detect)?
function hvHashFolded(hash,subs,subOf,list=HV_FOLD){
  const [kind,tab,part]=String(hash||'').replace(/^#/,'').split('/');
  return kind==='settings'&&hvPartFolded(tab,part,subs,subOf,list);
}
function hvNeedText(n,one,many){return n+' '+(n===1?one:many)}
function hvNeedCount(needs){return needs.reduce((a,x)=>a+x.n,0)}
function hvNeedLabel(total){return total===1?'1 needs a look':total+' need a look'}
// Whose a key is, for the reader: the hub's own account holds the keys of no person; a hub admin holds their own person's keys.
function hvMineKey(t,w){return w&&!w.hub_account?!!t.user&&t.user===w.user:!t.user}
function hvScopeKeys(all,scope,w,mode){
  if(mode!=='multi'||scope!=='mine')return all;
  return all.filter(t=>String(t.id).startsWith('oc_')||hvMineKey(t,w));   // approved apps have their own panel: left as they are
}
function hvHeading(scope,mode){return mode==='multi'&&scope==='everyone'?'All computers':'Your computers'}
function hvScopeNote(scope,seen){
  const all=seen.total+' key'+(seen.total===1?'':'s');
  return scope==='mine'?`Showing your ${seen.mine} of ${all} on this hub.`:`Showing all ${all} on this hub. Each row says whose it is.`;
}
// The mark on a key's row: [text, hover text], or null for none.
function hvWhoseText(t,w,scope,mode){
  const theirs=t.person?[t.person+'\'s',t.person+'\'s key (Settings, People)']:null;
  if(mode!=='multi')return theirs;
  if(scope==='mine')return null;   // every row is yours
  if(hvMineKey(t,w))return ['yours','A key of the account you are signed in with'];
  return theirs||['hub account\'s','A key of the hub\'s own account, not of a person'];
}
function hvSwap(text,from,to,multi){
  const [a,b]=multi?[from,to]:[to,from];
  return String(text).includes(a)&&!(multi&&String(text).includes(b))?String(text).split(a).join(b):String(text);
}
// "your computers" in a sentence built by another script (the Board, Status): everyone's computers on a multi-user hub.
function hvWords(text,mode=hvMode){
  return mode==='multi'?String(text).replace(/\byour computers\b/g,'this hub\'s computers').replace(/\bYour computers\b/g,'This hub\'s computers'):text;
}

/* ---- Settings: the group "For teams and audits" ---- */
function hvPrefOpen(){try{return localStorage.getItem(HV_OPEN_KEY)==='true'}catch(e){return false}}
function hvIsOpen(){return hvOpenNow(hvMode,hvPrefOpen(),hvVisit)}
function hvSubs(){return typeof SETTINGS_SUBS==='undefined'?{}:SETTINGS_SUBS}
function hvSubOf(){return typeof SETTINGS_SUB_OF==='undefined'?{}:SETTINGS_SUB_OF}
function hvBars(){return typeof settingsSubBars==='undefined'?{}:settingsSubBars}
function hvPanels(tab){   // the tab's folded panels that are on the page and shown to this reader
  const pane=$('settings-pane-'+tab);
  return HV_FOLD.filter(f=>f[0]===tab).map(f=>({id:f[1],name:f[2],node:$(f[1])})).filter(p=>p.node&&p.node.parentNode===pane);
}
function hvGo(tab,panel){if(typeof openHubSettings==='function')openHubSettings(tab,panel)}
function hvToggle(){
  const open=!hvIsOpen();
  hvVisit=false;
  try{localStorage.setItem(HV_OPEN_KEY,String(open))}catch(e){hvVisit=open}   // a browser that keeps nothing: for this visit
  if(hvPrefOpen()!==open)hvVisit=open;
  hvApply();
  if(!open)hvAttention(true);
}
function hvHide(n,off){if(n.hidden!==off)n.hidden=off}   // only on a change: setting it again is one more thing for the page's watchers
function hvHeader(tab){
  let h=$('hv-fold-'+tab);
  if(h)return h;
  // settings-fold gives it the look of the other Settings folds; settings-intro keeps it on every part of a tab that has parts.
  h=el('article',undefined,'panel settings-fold settings-intro hv-fold');h.id='hv-fold-'+tab;
  const head=el('h3'),b=el('button',undefined,'settings-heading'),body=el('div',undefined,'hv-inside');
  b.type='button';b.id='hv-fold-'+tab+'-toggle';body.id='hv-fold-'+tab+'-body';b.setAttribute('aria-controls',body.id);
  const count=el('span','','pill pill-warn hv-count');count.hidden=true;
  b.append(el('span','For teams and audits','hv-title'),' ',count);
  b.onclick=hvToggle;
  head.append(b);
  const needs=el('div',undefined,'hv-needs'),about=el('p','','muted small-note hv-about');needs.hidden=true;
  h.append(head,about,needs,body);
  h.hvParts={toggle:b,count,about,needs,body};
  return h;
}
function hvDrawHeader(tab,open){
  const h=hvHeader(tab),here=hvPanels(tab).filter(p=>!p.node.hidden);
  const {toggle,count,about,needs,body}=h.hvParts;
  hvHide(h,!here.length);
  h.classList.toggle('is-closed',!open);
  toggle.setAttribute('aria-expanded',String(open));
  const says=hvAbout(here.map(p=>p.name));
  if(about.textContent!==says)about.textContent=says;
  // Closed: what inside needs a look, on any tab, each a way straight to it.
  const total=hvNeedCount(hvNeeds),show=!open&&total>0;
  hvHide(count,!show);count.textContent=show?hvNeedLabel(total):'';
  hvHide(needs,!show);
  needs.replaceChildren(...(show?hvNeeds.map(x=>{
    const go=el('button',hvNeedText(x.n,x.one,x.many),'link-button');go.type='button';go.onclick=()=>hvGo(x.tab,x.panel);return go;
  }):[]));
  // Open: the way to each panel of this tab (some are parts of their own), and to the same group on the other tabs.
  hvHide(body,!open);
  if(!open){body.replaceChildren();return}
  const row=el('div',undefined,'actions start');
  for(const p of here){const go=el('button',p.name,'sm');go.type='button';go.onclick=()=>hvGo(tab,p.id);row.append(go)}
  const others=hvTabs().filter(t=>t!==tab&&hvPanels(t).length&&$('settings-tabs-'+t)&&!$('settings-tabs-'+t).hidden);
  const more=el('p',undefined,'muted small-note hv-more');
  if(others.length){
    more.append('The same group is at the foot of ');
    others.forEach((t,i)=>{
      const go=el('button',(typeof SETTINGS_TABS!=='undefined'&&SETTINGS_TABS.find(x=>x[0]===t)||[t,t])[1],'link-button');go.type='button';go.onclick=()=>hvGo(t,'hv-fold-'+t);
      more.append(i?(i===others.length-1?' and ':', '):'',go);
    });
    more.append('. Closing it here closes it there too.');
  }
  body.replaceChildren(row,...(others.length?[more]:[]));
}
// The group and its panels sit last on their tab, the group first. A panel is moved once and remembers where it was.
function hvArrange(tab){
  const pane=$('settings-pane-'+tab);if(!pane)return;
  const h=hvHeader(tab),open=hvIsOpen(),here=hvPanels(tab);
  const want=[h,...here.map(p=>p.node)],kids=[...pane.children],tail=kids.slice(-want.length);
  if(h.parentNode!==pane||tail.length!==want.length||want.some((n,i)=>n!==tail[i])){
    const m=hvMoves[tab]=hvMoves[tab]||{n:0,at:0},now=Date.now();
    if(now-m.at>2000){m.n=0;m.at=now}
    if(++m.n<=20||h.parentNode!==pane)   // something else keeps taking the last place: leave the order be, the group still works
      for(const n of want){if(n!==h&&!hvWas.has(n))hvWas.set(n,n.nextElementSibling||null);pane.append(n)}
  }
  for(const p of here)p.node.classList.toggle('hv-off',!open);
  hvDrawHeader(tab,open);
}
function hvSettle(tab){   // the tab's menu of parts follows: a part with nothing left to show goes, and comes back when the group opens
  const t=hvBars()[tab];if(!t)return;
  if(typeof t.sort==='function')t.sort();
  if(hvFolds(hvMode)&&!hvIsOpen()&&hvPartFolded(tab,t.current,hvSubs(),hvSubOf()))t.select(hvSubs()[tab][0][0]);
}
function hvUnfold(tab){   // a multi-user hub: everything as it was
  const pane=$('settings-pane-'+tab),h=$('hv-fold-'+tab);
  if(h)h.remove();
  const here=HV_FOLD.filter(f=>f[0]===tab).map(f=>$(f[1])).filter(Boolean);
  for(const n of here)n.classList.remove('hv-off');
  for(const n of here.slice().reverse()){
    const next=hvWas.get(n);hvWas.delete(n);
    if(pane&&next&&next.parentNode===pane&&n.parentNode===pane)pane.insertBefore(n,next);
  }
}
function hvApply(){
  const fold=hvFolds(hvMode);
  for(const tab of hvTabs()){
    const pane=$('settings-pane-'+tab);if(!pane)continue;
    if(fold){
      hvArrange(tab);
      if(!hvWatch[tab]&&typeof MutationObserver==='function'){   // panels that arrive later, or a script that rebuilds the tab
        hvWatch[tab]=new MutationObserver(records=>{
          if(!hvFolds(hvMode))return;
          const h=$('hv-fold-'+tab);   // the tab's own children coming, going or being shown; never what this script draws inside the group
          if(records.some(r=>r.type==='childList'?r.target===pane:r.target.parentNode===pane&&r.target!==h)){hvArrange(tab);hvSettle(tab)}
        });
        hvWatch[tab].observe(pane,{childList:true,subtree:true,attributes:true,attributeFilter:['hidden']});
      }
    }else hvUnfold(tab);
    hvSettle(tab);
  }
  hvIntent(fold);
  if(fold&&!hvIsOpen()&&typeof currentView!=='undefined'&&currentView==='settings')hvAttention();
}
// Find a setting (static/js/settings-intents.js) offers the group by what it is for, only while there is a group.
function hvIntent(on){
  if(typeof SI_INTENTS==='undefined'||!Array.isArray(SI_INTENTS))return;
  const at=SI_INTENTS.findIndex(x=>x&&x.hv);
  if(on&&at<0)SI_INTENTS.push(HV_INTENT);
  if(!on&&at>=0)SI_INTENTS.splice(at,1);
}
// On the way to a panel inside the closed group (revealIn: the search, a link, Jump to), the group opens for this visit.
function hvRevealFold(node){
  if(!hvFolds(hvMode)||hvIsOpen()||!node||!node.closest||!node.closest('.hv-off'))return;
  hvVisit=true;hvApply();
}
// What needs a look inside the closed group. Asked at most once a minute, and only while the group is closed on a one-person hub.
async function hvAttention(force){
  if(!hvFolds(hvMode)||hvIsOpen()||typeof api!=='function')return;
  const now=Date.now();
  if(!force&&now-hvNeedsAt<60000)return;
  hvNeedsAt=now;
  const seq=++hvNeedsSeq,may=op=>typeof portalMay!=='function'||portalMay(op);
  const found=await Promise.all(HV_NEEDS.filter(x=>may(x.op)).map(async x=>{
    let n=0;try{n=x.count(await api(x.op,x.args))||0}catch(e){}
    return {...x,n};
  }));
  if(seq!==hvNeedsSeq)return;
  hvNeeds=found.filter(x=>x.n>0);
  if(hvFolds(hvMode))for(const tab of hvTabs())if($('hv-fold-'+tab))hvDrawHeader(tab,hvIsOpen());
}
// Jump to (static/ui/command-palette.js): each of these panels by name, on either kind of hub.
function hvJump(){
  return HV_FOLD.filter(([tab])=>{const b=$('settings-tabs-'+tab);return !!b&&!b.hidden}).map(([tab,id,,label])=>({label,run:()=>hvGo(tab,id)}));
}

/* ---- Connect devices: Mine and Everyone on a multi-user hub ---- */
function hvScope(){
  let v=hvScopeVisit;
  if(!v)try{v=localStorage.getItem(HV_SCOPE_KEY)||''}catch(e){}
  return v==='everyone'?'everyone':'mine';
}
function hvScopeSet(scope){
  hvScopeVisit='';
  try{localStorage.setItem(HV_SCOPE_KEY,scope)}catch(e){hvScopeVisit=scope}
}
function hvScopeDraw(multi){
  const tokens=$('tokens'),panel=$('computers-panel');
  const h=panel&&panel.querySelector?panel.querySelector('h2'):null,scope=hvScope();
  if(h&&['Your computers','All computers'].includes(h.textContent))h.textContent=hvHeading(scope,multi?'multi':'single');
  let box=$('hv-scope');
  if(!multi||!tokens||!tokens.parentNode){if(box)box.remove();return}
  if(!box){
    box=el('div',undefined,'hv-scope');box.id='hv-scope';box.setAttribute('role','group');box.setAttribute('aria-label','Which computers to show');
    for(const [k,label,title] of [['mine','Mine','The computers and keys of the account you are signed in with'],['everyone','Everyone','Every computer and key on this hub, with whose each one is']]){
      const b=el('button',label,'chip');b.type='button';b.id='hv-scope-'+k;b.dataset.scope=k;b.title=title;
      b.onclick=async()=>{
        if(hvScope()===k)return;
        hvScopeSet(k);hvScopeDraw(true);
        try{if(typeof connectionsAgain==='function')await connectionsAgain()}catch(e){if(typeof notice==='function')notice(e.message,true)}
      };
      box.append(b);
    }
    const note=el('small','','muted hv-scope-note');note.id='hv-scope-note';box.append(note);
    tokens.parentNode.insertBefore(box,tokens);
  }
  for(const b of box.children)if(b.dataset&&b.dataset.scope)b.setAttribute('aria-pressed',String(b.dataset.scope===scope));
  const note=$('hv-scope-note');if(note)note.textContent=hvScopeNote(scope,hvSeen);
}
// connections() hands over every key it read and who is reading; it gets back the ones to list.
function hvComputers(all,w){
  hvWho=w||null;
  if(w&&(w.mode==='multi'||w.mode==='single')&&w.mode!==hvMode){hvMode=w.mode;hvVisit=false;hvApply();hvWordsApply()}
  const multi=hvMode==='multi';
  if(multi){
    const keys=all.filter(t=>!String(t.id).startsWith('oc_'));
    hvSeen={total:keys.length,mine:keys.filter(t=>hvMineKey(t,hvWho)).length};
  }
  hvScopeDraw(multi);
  return hvScopeKeys(all,hvScope(),hvWho,hvMode);
}
function hvWhose(t){return hvWhoseText(t,hvWho,hvScope(),hvMode)}
function hvComputersEmpty(){
  if(hvMode!=='multi'||hvScope()!=='mine'||!hvSeen.total||typeof emptyState!=='function')return null;
  return emptyState('ill-inbox','None of the computers here are yours.','Choose Everyone to see all '+hvSeen.total+'.',true);
}

/* ---- wording that depends on the kind of hub ---- */
function hvSwapIn(node,from,to,multi){
  if(!node)return;
  for(const n of node.childNodes||[]){   // text only: a sentence's own buttons and links stay
    if(n.nodeType!==3)continue;
    const next=hvSwap(n.nodeValue,from,to,multi);
    if(next!==n.nodeValue)n.nodeValue=next;
  }
}
function hvWordsApply(){
  if(typeof document==='undefined'||!document.querySelector)return;
  for(const [where,single,multi] of HV_SWAPS){let n=null;try{n=document.querySelector(where)}catch(e){}hvSwapIn(n,single,multi,hvMode==='multi')}
}
// Settings, Teamwork, Hub mode saved a new mode (static/js/settings-page.js): follow it without a reload.
function hvModeChanged(mode){
  if(mode!=='single'&&mode!=='multi')return;
  hvMode=mode;hvVisit=false;hvNeeds=[];hvNeedsAt=0;
  if(typeof portalWho==='function')portalWho(true);   // the next read of who you are carries the new mode
  hvApply();hvWordsApply();hvScopeDraw(mode==='multi');
}
function hvStart(){
  if(typeof portalWho!=='function')return;
  portalWho().then(w=>{
    if(!w||(w.mode!=='single'&&w.mode!=='multi'))return;   // an older hub, or no answer: everything shows as before
    hvMode=w.mode;
    if(hvFolds(hvMode)&&hvHashFolded(hvHash0,hvSubs(),hvSubOf()))hvVisit=true;   // the address named a folded part: open the group on the way
    hvApply();hvWordsApply();
  }).catch(()=>{});
}
{
  const w=typeof window!=='undefined'?window:null;
  if(w&&typeof w.revealIn==='function'){const f=w.revealIn;w.revealIn=function(node,...rest){try{hvRevealFold(node)}catch(e){}return f.call(this,node,...rest)}}
  if(w&&typeof w.openHubSettings==='function'){const f=w.openHubSettings;w.openHubSettings=function(...a){const r=f.apply(this,a);try{hvAttention()}catch(e){}return r}}
  if(w&&w.addEventListener){
    // An address typed or followed that names a folded part: open the group before static/js/route.js looks for the part.
    w.addEventListener('hashchange',()=>{if(hvFolds(hvMode)&&!hvIsOpen()&&hvHashFolded(location.hash,hvSubs(),hvSubOf())){hvVisit=true;hvApply()}});
    // The choice changed on another of your devices (static/js/prefs-sync.js).
    w.addEventListener('aihub-prefs',e=>{
      const changed=e&&e.detail&&e.detail.changed||[];
      if(changed.includes(HV_OPEN_KEY))hvApply();
      if(changed.includes(HV_SCOPE_KEY)&&hvMode==='multi'&&typeof currentView!=='undefined'&&currentView==='connections'&&typeof connectionsAgain==='function')Promise.resolve(connectionsAgain()).catch(()=>{});
    });
  }
  hvStart();
}
