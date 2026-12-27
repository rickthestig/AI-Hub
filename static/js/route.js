/* Where you are, kept in the page's address (hub 1.53.0). The portal writes the view, the open project and its tab, and the tab of Connect
   devices, Skills or Settings after the # as you move, and opens the same
   place again when the page loads: a reload, a sign-in that comes back (base.js stepUp and the sign-in after a session ends pass the whole
   address as next), or an address someone kept. #project/<id>/<tab>/<revision> (the tab and revision only when not the overview or the
   latest), #connections/<tab>, #board/<tab>, one thing inside a page (1.262.0, static/js/alert-place.js), a plugin's screen on a project as its tab, plugin.<plugin>.<screen>, with /~<what it keeps in the address> at the end (1.310.0, static/js/plugin-tabs.js), #board/find/<filter> (1.239.0, static/js/board-filter.js), #projects/find/<search> (1.300.0, static/js/search-narrow.js), #talk[/new or /<conversation>] (1.241.0, static/js/talk.js), #talk/ask/<id> (1.251.0: a waiting agent's question, static/js/agent-asks.js), #board/task/<id> (1.223.0: a board task's pop-up while it is open), #file/<project>/<path as one part> (1.298.0: a file open large, static/js/file-link.js), #page/<id> (1.244.0: a page of widgets over Home), #skills/<tab>, #settings/<tab>[/<part>[/<section>]] (1.115.0), #memories, #status, #status/wrong and #status/tasks (1.248.0: What is wrong, static/js/hub-health.js, and the device tasks); Projects uses #projects and Home has none. #decision/<key> (1.174.0) is one incident's review page. #allow/<token> (hub
   1.72.0) is a removal alert's Allow link: allow-link.js opens it on Settings, Approvals and it stays in the address while its panel is open. Loaded before app.js, which calls
   routeStart once the page is set up. Every top-level name here starts with route.
   Back and Forward (1.231.0; Q-06 in docs/audits/qol-2026-12-21/usability.md): each page, project, board task, decision and Help gets a history
   entry of its own; a tab, a part or a revision only changes the entry it is on. Each entry's state holds {r, i: its place in the order,
   y: how far it was scrolled, pp: the place before it, and for a pop-up the page under it (base) and that page's entry (bi)}, so closing a
   pop-up goes back to that entry instead of adding one. Going somewhere by Back closes what is open over the page first, but a pop-up or
   an editor with something typed in it stays, and you stay with it. An Allow link's token is taken out of an entry before it is left. */
let routeReady=false,routeTask='';   // routeTask (1.223.0): the board task whose pop-up is open
let routeLog='';   // 1.307.0: #work-log, or #work-log/<item>, while the Work Log is open
let routeSeq=0,routeHold=0;          // the newest move, and the one still on its way (0: none): the address is written when it has arrived
let routeAt={i:0,hash:''},routeWas=null;   // the entry you are on, and the one before the browser made this one
let routeOwn=null,routeOwnTimer=0,routeY=0,routeYTimer=0,routeExact=false,routeWaits=[];
// The address part for where the page is now, or null while a project is still opening (nothing is written then).
function routeHash(){
  if(typeof allowLinkHash==='function'){const a=allowLinkHash();if(a)return a}
 if(typeof approvalsDecisionHash==='function'){const a=approvalsDecisionHash();if(a)return a}   // 1.174.0: an open decision page
  if(routeTask)return '#board/task/'+encodeURIComponent(routeTask);   // 1.223.0; 1.301.0: over any page
  if(typeof fileLinkNow==='function'&&fileLinkNow())return fileLinkNow();   // 1.298.0: a file open large (static/js/file-link.js)
  if(routeLog)return routeLog;   // 1.307.0
  return routeViewHash();
}
function routeViewHash(){   // the page itself, whatever is open over it
  const v=currentView;
  if(v==='home'&&typeof wpHash==='function'&&wpHash())return wpHash();   // 1.244.0: a page of widgets over Home
  if(v==='detail'){
    if(!current||!current.id)return null;
    const old=current.selected_revision!==current.revision;
    let h='#project/'+encodeURIComponent(current.id);
    const at=typeof pluginTabsPlace==='function'?pluginTabsPlace():null;   // 1.310.0
    if(detailPane!=='overview'||old)h+='/'+encodeURIComponent(at?at.pane:detailPane);
    if(old)h+='/'+current.selected_revision;
    return at&&at.params?h+'/'+at.params:h;
  }
  if(v==='settings'){
    const tab=settingsTabs?settingsTabs.current:SETTINGS_TABS[0][0],sub=typeof settingsSubBars==='object'?settingsSubBars[tab]:null;   // 1.115.0: and the tab's part
    const part=sub&&sub.current&&sub.current!==sub.buttons[0].dataset.tab?'/'+encodeURIComponent(sub.current):'';
    return '#settings'+(tab!==SETTINGS_TABS[0][0]||part?'/'+encodeURIComponent(tab):'')+part;
  }
  if(v==='status'&&typeof statusAt==='string'&&statusAt)return '#status/'+statusAt;   // 1.248.0: What is wrong
  if(v==='talk'&&typeof agentAskHash==='function'&&agentAskHash())return agentAskHash();   // 1.251.0: a waiting agent's question, open at the top of Talk
  if(v==='talk'&&typeof talkHash==='function')return talkHash();   // 1.241.0: the list, a new one, or one conversation
  const t=typeof viewTabSets==='object'?viewTabSets[v]:null;
  if(v==='board'&&typeof bfHash==='function'&&bfHash()&&(!t||t.current===t.buttons[0].dataset.tab))return bfHash();   // 1.239.0
  if(v==='projects'&&typeof fdHash==='function'&&fdHash())return fdHash();   // 1.300.0: what you search for (static/js/search-narrow.js)
  if(t)return '#'+v+(t.current!==t.buttons[0].dataset.tab?'/'+encodeURIComponent(t.current):'');
  return v==='home'?'':'#'+v;
}
// The part of an address that makes a history entry of its own: tabs, parts and revisions are left out.
function routePlace(hash){
  const [kind,one,two,...more]=String(hash||'').replace(/^#/,'').split('/');
  if(!kind)return 'home';
  if(kind==='project')return 'project/'+(one||'');
  if(kind==='talk'&&one==='ask')return 'talk/ask/'+(two||'');   // 1.251.0 (static/js/agent-asks.js)
  if(kind==='talk')return 'talk/'+(one||'');   // 1.241.0: each conversation is a place, so Back on a phone goes to the list
  if(kind==='page')return 'page/'+(one||'');   // 1.244.0
  if(kind==='board'&&one==='task')return 'board/task/'+(two||'');
  if(kind==='decision')return 'decision/'+(one||'');
  if(kind==='file')return ['file',one||'',two||'',...more].map(s=>{try{return decodeURIComponent(s)}catch(e){return s}}).join('/');   // 1.298.0: however its name was written
  return kind==='allow'||kind==='approvals'?'settings':kind;   // both open Settings, Approvals
}
function routeOver(place){return /^(board\/task\/|decision\/|file\/)|^(help|make|notes|work-log)$/.test(place)}   // a pop-up over a page
function routeEntry(){const s=typeof history==='object'?history.state:null;return s&&s.r?s:null}
function routeUrl(hash){return location.pathname+location.search+hash}
function routeKeep(state,hash){try{history.replaceState(state,'',routeUrl(hash))}catch(e){}}
function routeNote(){const s=routeEntry();routeAt={i:s?s.i:routeAt.i,hash:location.hash}}
function routePut(hash,push){
  const at=routeEntry()||{r:1,i:routeAt.i},to=routePlace(hash),from=routePlace(location.hash),under=routePlace(routeViewHash()||'');
  if(push&&typeof history.pushState==='function'){
    routeKeep({...at,y:routeY},/^#allow\//.test(location.hash)?'#settings/approvals':location.hash);   // the entry left: where it was scrolled, and no token
    const next={r:1,i:at.i+1,y:0,pp:from};
    if(routeOver(to)){next.y=routeY;next.base=under;if(from===under)next.bi=at.i;else if(routeOver(from)&&at.base===under)next.bi=at.bi}
    try{history.pushState(next,'',routeUrl(hash))}catch(e){return}
    if(!routeOver(to))routeY=0;
  }else{
    const next={...at};
    if(!routeOver(to)){delete next.base;delete next.bi}
    else if(next.base===undefined){next.base=under;if(routeWas&&routeWas.i<at.i&&routePlace(routeWas.hash)===under)next.bi=routeWas.i}
    routeKeep(next,hash);
  }
  routeWas=null;routeNote();if(typeof fdSeenHash==='function')fdSeenHash(hash);   // 1.300.0: Recently opened (static/js/find-names.js)
}
/* One move of our own along the history (closing a pop-up, staying where you are) to entry number to: then() runs once the browser is there. */
function routeTravel(to,then){
  const s=routeEntry(),by=to-(s?s.i:routeAt.i+1);   // an entry the browser just made has no number yet
  if(!by||typeof history.go!=='function'){then(false);return}
  const done=went=>{clearTimeout(routeOwnTimer);routeOwn=null;routeNote();then(went)};
  routeOwn=()=>{   // true: this event was ours
    const at=routeEntry();
    if(at&&at.i===to){done(true);return true}
    if(location.hash===routeAt.hash&&at&&at.i===routeAt.i)return true;   // the echo of the move before
    clearTimeout(routeOwnTimer);routeOwn=null;return false;   // you went somewhere yourself in the same moment: that wins
  };
  routeOwnTimer=setTimeout(()=>{if(routeOwn)done(false)},700);   // a browser that did not go
  history.go(by);
}
function routeWrite(how){
  if(!routeReady||routeHold||routeOwn)return;
  const h=routeHash();
  if(h===null)return;
  const at=routeEntry(),from=routePlace(location.hash),to=routePlace(h);
  if(h===location.hash){if(!at)routePut(h);return}
  if(how==='replace'||from===to||routeOver(from)&&routeOver(to)&&typeof nxOn==='function'&&nxOn()){routePut(h);return}   // 1.301.0: one after another (static/js/go-through.js) is one step, so Back leaves it
  if(routeOver(from)&&at){   // a pop-up closed: back to the entry it was opened from
    const back=at.pp===to&&at.i>0&&(to===at.base||routeOver(to))?at.i-1:to===at.base?at.bi:undefined;
    if(back!==undefined&&typeof history.go==='function'){routeTravel(back,went=>routeWrite(went?'':'replace'));return}
    if(to===at.base){routePut(h);return}   // opened cold, from an address: there is no entry under it
  }
  routePut(h,true);
}
// A project's page is there once it is drawn (renderDetail); its extras still load after that.
function routeDrawn(){if(current&&current.id)routeWaits=routeWaits.filter(w=>!w(current.id))}   // a wait for another project stays
// Write after each move: a view, a project (once it has opened), a project tab, and the tabs of Connect devices, Skills and Settings.
{
  const after=(name,fn)=>{const f=window[name];if(typeof f==='function')window[name]=fn(f)};
  after('view',f=>function(name,...rest){const r=f.call(this,name,...rest);if(name!=='detail')routeWrite();return r});   // a project writes once it has opened
  // 1.231.0: a project gets its entry when it is pressed, so Back works while it loads; one that does not open takes the entry away again.
  after('openProject',f=>function(id,...rest){
    const to='#project/'+encodeURIComponent(id),own=routeReady&&!routeHold&&!routeOwn&&routePlace(location.hash)!==routePlace(to);
    if(!own){const p=f.call(this,id,...rest);Promise.resolve(p).then(()=>routeWrite(),()=>routeWrite());return p}
    routePut(to,true);
    const mine=routeHold=++routeSeq,done=ok=>{
      if(routeHold!==mine)return;   // drawn already, or you went somewhere else meanwhile
      routeHold=0;
      const at=routeEntry();
      if(!ok&&at&&location.hash===to&&at.pp===routePlace(routeViewHash()||''))routeTravel(at.i-1,went=>routeWrite(went?'':'replace'));
      else routeWrite(ok?'':'replace');
    };
    routeWaits.push(got=>got===id&&(done(true),true));
    const p=f.call(this,id,...rest);
    Promise.resolve(p).then(()=>done(true),()=>done(false));
    return p;
  });
  after('renderDetail',f=>function(...args){const r=f.apply(this,args);routeDrawn();return r});
  after('showPane',f=>function(...args){const r=f.apply(this,args);routeWrite();return r});
  const watch=t=>{if(!t||t.routeWatched)return t;const s=t.select;t.select=(...args)=>{s(...args);routeWrite()};t.routeWatched=true;return t};
  // 1.223.0: a board task's pop-up is part of the address while it is open, and leaves it when the pop-up closes.
  after('boardOpen',f=>function(id,...rest){
    const p=f.call(this,id,...rest);
    Promise.resolve(p).then(got=>{
      const d=$('board-task-dialog');
      if(got===false||!d||!d.open||typeof bsHeld==='function'&&bsHeld(d))return;   // held beside another page: the address is that page's
        // false: another task was asked for meanwhile
      routeTask=String(id);
      if(!d.routeWatched){d.routeWatched=true;d.addEventListener('close',()=>{routeTask='';routeWrite()})}
      routeWrite();
    },()=>{});
    return p;
  });
  // 1.307.0: the Work Log, and one item of it, the same way.
  for(const [name,place] of [['workLogOpen',()=>'#work-log'],['workLogTask',id=>'#work-log/'+encodeURIComponent(id)]])after(name,f=>function(...args){
    const p=f.apply(this,args);
    Promise.resolve(p).then(()=>{
      const d=$('worklog-dialog');if(!d||!d.open)return;
      routeLog=place(...args);if(!d.routeWatched){d.routeWatched=true;d.addEventListener('close',()=>{routeLog='';routeWrite()})}
      routeWrite();
    },()=>{});
    return p;
  });
  if(typeof tabBars==='object')tabBars.forEach(watch);
  after('tabBar',f=>function(...args){return watch(f.apply(this,args))});   // a tab bar a later script makes
}
// A tab that shows only once the hub answers (Settings, People on a hub for more than one person) is waited for, up to three seconds, unless
// another move began meanwhile.
async function routeTab(t,key){
  const b=t&&key&&t.buttons.find(x=>x.dataset.tab===key),mine=routeSeq;
  if(!b)return;
  for(let i=0;i<20&&b.hidden;i++)await new Promise(r=>setTimeout(r,150));
  if(!b.hidden&&t.current!==key&&mine===routeSeq)t.select(key);
}
const routeFirst=t=>t&&t.buttons&&t.buttons[0]?t.buttons[0].dataset.tab:'';
/* 1.301.0: the page that belongs under a pop-up of this entry: the one that shows (Forward), or the one it was opened from (a reload). False: neither, so the
   caller shows the page it stands for. */
async function routeUnder(){
  const at=routeEntry(),mine=routeSeq,show=()=>routePlace(routeViewHash()||'');
  if(!at||at.base===undefined)return false;
  if(routeReady&&at.base===show())return true;
  if(routeReady||at.base==='board'||routeOver(at.base))return false;
  try{await routeGo('#'+at.base)}catch(e){return false}
  return mine!==routeSeq||at.base===show();
}
// Open the place an address names; false when it names none of the portal's places (a skip link's #main, say).
async function routeGo(hash){
  const parts=String(hash||'').replace(/^#/,'').split('/').map(s=>{try{return decodeURIComponent(s)}catch(e){return ''}}),[kind,one,two,three,four]=parts;
  const nav=$(kind+'-tab');
  if(nav&&nav.hidden)return false;   // a section this admin cannot use
  const mine=routeSeq,exact=routeExact;   // exact: an entry of the history, where no tab named means the first one
  const at=typeof alertPlaceGo==='function'?alertPlaceGo(parts):null;   // 1.262.0: one thing inside a page, where an alert goes: static/js/alert-place.js
  if(at){await at;return true}
  if(kind==='project'&&one){
    // There once it is drawn: the extras under its tabs load on, and say themselves what goes wrong.
    let drawn=false;
    const here=new Promise(y=>routeWaits.push(id=>id===one&&(drawn=true,y(),true))),opening=Promise.resolve((()=>{if(typeof wdLinked==='boolean')wdLinked=true;try{return openProject(one,/^\d+$/.test(three||'')?+three:undefined)}finally{if(typeof wdLinked==='boolean')wdLinked=false}})());   // wdLinked, 1.305.0: an address names the tab, or means Overview (static/js/use-again.js)
    opening.catch(e=>{if(drawn&&mine===routeSeq)notice(e.message,true)});
    await Promise.race([opening,here]);
    if(mine!==routeSeq)return true;
    if(exact&&!two&&detailPane!=='overview')showPane('overview');
    if(/^plugin(s$|\.)/.test(two||'')&&typeof pluginTabsGo==='function'){await pluginTabsGo(one,two,String(hash).split('/').pop(),mine);return true}   // 1.310.0
    const bar=$('detail-tabs'),b=two&&bar&&[...bar.querySelectorAll('[role=tab]')].find(x=>x.dataset.pane===two);
    if(two==='lead'&&typeof leadOpen==='function')leadOpen();   // 1.320.0: its tab shows once the hub said that it is on; until then, and when it is off, Overview (static/js/lead.js)
    if(b&&!b.hidden&&detailPane!==two)showPane(two);
    if(three==='at'&&typeof alertPlacePanel==='function')alertPlacePanel(four);   // 1.262.0: a panel of it, which may still be loading
    return true;
  }
  if(kind==='page'&&one&&typeof wpGo==='function'){await wpGo(one);return true}   // 1.244.0: a page of widgets over Home (static/js/widget-pages.js)
  if(kind==='allow'&&typeof allowLinkOpen==='function'){await allowLinkOpen(one);return true}
 if(kind==='decision'&&one&&typeof approvalsDecisionOpen==='function'){if(!await routeUnder())view('home');if(mine===routeSeq)await approvalsDecisionOpen(one);return true}   // 1.174.0: one incident's review page
  if(kind==='approvals'&&typeof openHubSettings==='function'){openHubSettings();await routeTab(settingsTabs,'approvals');return true}
  if(kind==='settings'&&typeof openHubSettings==='function'){
    if(one&&!SETTINGS_TABS.some(([k])=>k===one))notice('Settings has no page with that address.',true);   // 1.307.0
    openHubSettings();const tab=one||(exact?SETTINGS_TABS[0][0]:'');await routeTab(settingsTabs,tab);
    if(mine!==routeSeq)return true;
    const bar=tab&&typeof settingsSubBars==='object'?settingsSubBars[tab]:null;
    if(two||(exact&&bar))await routeTab(bar,two||routeFirst(bar));   // 1.115.0: #settings/<tab>/<part>
    if(one==='account'&&two==='signin'&&three&&typeof signinSettingsGo==='function')signinSettingsGo(three);   // a sign-in comes back to its section
    return true;
  }
  if(kind==='talk'&&one==='ask'&&typeof agentAskOpen==='function'&&agentAskOpen(two))return true;   // 1.251.0 (static/js/agent-asks.js)
  if(kind==='talk'&&typeof agentAskGo==='function')agentAskGo('');
  if(kind==='talk'&&typeof talkShow==='function'){if(/^tk_/.test(one||'')&&typeof alertPlaceGo==='function')await api('talk_get',{id:one});talkShow(one);return true}   // 1.241.0 (static/js/talk.js)
  if(kind==='board'&&one==='task'&&two&&typeof boardOpen==='function'){if(!await routeUnder())view('board');if(mine===routeSeq)await boardOpen(two);return true}   // 1.223.0: a board task's pop-up
  if(kind==='work-log'&&typeof workLogOpen==='function'&&(typeof portalMay!=='function'||portalMay('work_log_search'))){if(!await routeUnder())view('home');if(mine===routeSeq)await (one?workLogTask(one):workLogOpen());return true}   // 1.307.0
  if(kind==='file'&&one&&typeof fileLinkGo==='function'){await fileLinkGo(one,parts.slice(2).join('/'));return true}   // 1.298.0
  if(kind==='board'&&one==='find'&&typeof bfGo==='function'){bfGo(two);return true}   // 1.239.0: the board with a filter
  if(kind==='projects'&&typeof fdGo==='function'&&fdGo(one==='find'?two:''))return true;   // 1.300.0: #projects/find/<search>, and Projects before it
  const open={home:()=>view('home'),projects:()=>view('projects'),connections:()=>connections(),board:()=>view('board'),skills:()=>skills(),memories:()=>memories(),status:()=>typeof statusGo==='function'?statusGo(one):statusPage()}[kind];
  if(!open)return false;
  const p=open();   // each view shows at once and fills in when the hub answers
  Promise.resolve(p).catch(e=>notice(e.message,true));
  if(viewTabSets[kind])await routeTab(viewTabSets[kind],one||(exact?routeFirst(viewTabSets[kind]):''));
  return true;
}
/* ---- going somewhere: what is open over the page, the move itself, and where the page was scrolled ---- */
function routeDialogs(){return typeof document==='object'&&document.querySelectorAll?[...document.querySelectorAll('dialog[open]')].filter(d=>!(typeof bsHeld==='function'&&bsHeld(d))):[]}
function routeTyped(d){   // a reply to a task is kept with its task (static/js/task-panel.js)
  if(d.id==='help-dialog'||d.id==='cmdk'||d.id==='qn-dialog'||d.id==='fp-dialog')return false;   // a search, nothing to lose; a quick note and Say what you want to make keep what you typed
  if(d._typed)return true;
  return typeof reauthTyped==='function'&&reauthTyped()&&[...reauth.typed].some(n=>n.id!=='board-reply-text'&&d.contains(n));
}
/* Something that must not be closed under you: gives what to do about it once you are back where you were, or null. */
function routeStop(){
  for(const d of routeDialogs()){
    if(d.id==='hub-reauth'||d.classList.contains('ask-dialog'))return ()=>notice('Answer the open question first.',true);
    if(d.id==='file-editor'){if(typeof edDirty==='function'&&edDirty())return ()=>edLeave();continue}
    if(routeTyped(d))return ()=>notice('Close the open pop-up first: it holds something you typed.',true);
  }
  return null;
}
function routeClear(hash){   // close what is open, but for a pop-up the address itself names
  const to=routePlace(hash);
  for(const d of routeDialogs()){
    if((d.id==='board-task-dialog'&&/^board\/task\//.test(to))||(d.id==='help-dialog'&&to==='help')||(d.id==='worklog-dialog'&&to==='work-log')||(d.id==='qn-dialog'&&to==='notes')||(d.id==='fp-dialog'&&to==='make')||(d.classList.contains('decision-dialog')&&/^decision\//.test(to)))continue;
    if(typeof fileLinkKeeps==='function'&&fileLinkKeeps(d,hash))continue;   // 1.298.0
    if(d.id==='hub-reauth'||d.classList.contains('ask-dialog')||routeTyped(d))continue;
    if(d.id==='file-editor'&&typeof edClose==='function'){if(!edDirty())edClose();continue}
    if(d.id==='board-task-dialog')routeTask='';
    d._closing=false;d.close();
  }
}
// Put the page back where it was scrolled: at once, and again while it fills in, until it is there or you scroll yourself.
function routeScroll(y,mine){
  if(typeof scrollTo!=='function'||!Number.isFinite(y))return;
  let n=0,own=false;
  const stop=()=>{own=true},go=()=>{
    if(own||mine!==routeSeq)return;
    scrollTo(0,y);routeY=y;
    if(Math.abs((window.scrollY||0)-y)>2&&n++<20)setTimeout(go,150);
  };
  for(const t of ['wheel','touchstart','keydown','pointerdown'])addEventListener(t,stop,{once:true,passive:true,capture:true});
  go();
}
async function routeRun(hash,back){   // back: the browser is on that entry already, and it is one of ours
  const mine=routeHold=++routeSeq,there=(hash||'')===location.hash,was=routeReady?routePlace(routeViewHash()||''):null,y=back&&routeEntry()?routeEntry().y:undefined;
  let ok=true;
  routeWaits=[];routeExact=!!back;
  try{
    if(routeReady)routeClear(hash);
    if(!hash||hash==='#')view('home');else{ok=await routeGo(hash);if(!ok&&mine===routeSeq){if(currentView==='home')view('home');if(/^#[a-z]/i.test(hash)&&!$(hash.slice(1))){const t=notice('That address is not a page you can open here.',true);if(t)t._from=true}}}   // _from (1.312.7): it leaves when you go to another page
  }catch(e){
    ok=false;
    const list=mine===routeSeq&&typeof alertPlaceList==='function'?alertPlaceList(hash,e):null;   // 1.262.0: the hub says it is gone: the list it stood in, and one word about it
    if(list){
      try{await list()}catch(x){}
      if(mine===routeSeq)notice(/^#project\//.test(hash)?/^revision /i.test(e.message)?'That revision is not here any more.':'That project is not here. It may have been removed or renamed.':'That is already settled.',/^#project\//.test(hash));
    }else if(mine===routeSeq){notice(e.message,true);if(currentView==='detail'&&!(current&&current.id))view('projects')}
  }finally{
    if(mine===routeSeq){   // else a newer move took over, and it writes
      routeHold=0;routeExact=false;routeReady=true;
      const h=routeHash(),moved=ok&&h!==null&&routePlace(h)!==routePlace(hash)&&!(typeof bsHolds==='function'&&bsHolds('talk')&&/^#talk\//.test(hash));   // you went on while it opened: that is an entry of its own
      routeWrite(there&&!moved?'replace':'');
      if(y!==undefined&&!moved&&routePlace(routeViewHash()||'')!==was)routeScroll(y,mine);
    }
  }
}
/* The browser went to another entry: Back, Forward, a link to a place, or the address edited by hand. */
function routeArrive(){
  if(routeOwn&&routeOwn())return;
  const at=routeEntry(),i=at?at.i:routeAt.i+1,was=routeAt;
  if(location.hash===was.hash&&(!at||i===was.i))return;   // seen already
  const stop=routeReady?routeStop():null;
  if(stop&&typeof history.go==='function'){routeTravel(was.i,()=>stop());return}
  const go=()=>{
    routeAt={i,hash:location.hash};routeWas=at?null:was;clearTimeout(routeYTimer);
    if(at&&!routeHold&&/^#(file|board\/task|decision)\//.test(was.hash)&&location.hash===(routeViewHash()||'')){++routeSeq;routeClear(location.hash);return}   // 1.298.0: back from a file (1.301.0: a task, a decision) to the page under it: that is there as you left it
    if(routeHold||location.hash!==routeHash())routeRun(location.hash,!!at);else routeWrite();
  };
  if(at&&/^#allow\//.test(was.hash)&&typeof history.go==='function'){   // the entry just left holds an Allow link's token: take it out, then go on
    routeTravel(was.i,went=>{if(went)routeKeep(routeEntry(),'#settings/approvals');routeNote();routeTravel(i,go)});return;
  }
  go();
}
// app.js calls this last. Editing the address by hand, or a link to a place, opens it too.
function routeStart(){
  addEventListener('hashchange',()=>{if(routeOwn||location.hash!==routeAt.hash)routeArrive()});
  addEventListener('popstate',()=>{if(routeOwn)routeArrive();else if(location.hash===routeAt.hash)routeNote()});   // a move between two entries with one address
  try{if('scrollRestoration' in history)history.scrollRestoration='manual'}catch(e){}   // the page fills in later than the browser looks
  addEventListener('scroll',()=>{
    routeY=window.scrollY||0;clearTimeout(routeYTimer);
    routeYTimer=setTimeout(()=>{const at=routeEntry();if(at&&!routeHold&&!routeOwn&&location.hash===routeAt.hash)routeKeep({...at,y:routeY},location.hash)},300);
  },{passive:true});
  // Hub 1.109.0: a phone or computer alert tapped while the portal is open (static/sw.js) opens its page here.
  if(typeof navigator==='object'&&'serviceWorker' in navigator)navigator.serviceWorker.addEventListener('message',e=>{
    const r=e.data&&e.data.route;
    if(typeof r!=='string'||!/^#[A-Za-z0-9_.\/%-]{1,160}$/.test(r)||r.includes('..')||r===location.hash)return;
    const stop=routeStop();
    if(stop)stop();else routeRun(r);
  });
  const at=routeEntry();routeNote();
  return routeRun(location.hash,!!at);   // a reload keeps its entry, and where it was scrolled
}
