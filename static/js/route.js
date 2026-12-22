/* Where you are, kept in the page's address (hub 1.53.0). The portal writes the view, the open project and its tab, and the tab of Connect
   devices, Skills or Settings after the # as you move (history.replaceState, so moving around adds no history entries), and opens the same
   place again when the page loads: a reload, a sign-in that comes back (base.js stepUp and the sign-in after a session ends pass the whole
   address as next), or an address someone kept. #project/<id>/<tab>/<revision> (the tab and revision only when not the overview or the
   latest), #connections/<tab>, #board/<tab>, #board/task/<id> (1.223.0: a board task's pop-up while it is open), #skills/<tab>, #settings/<tab>[/<part>[/<section>]] (1.115.0), #memories, #status; Projects uses #projects and Home has none. #decision/<key> (1.174.0) is one incident's review page. #allow/<token> (hub
   1.72.0) is a removal alert's Allow link: allow-link.js opens it on Settings, Approvals and it stays in the address while its panel is open. Loaded before app.js, which calls
   routeStart once the page is set up. Every top-level name here starts with route. */
let routeReady=false,routeBusy=false,routeTask='';   // routeTask (1.223.0): the board task whose pop-up is open
// The address part for where the page is now, or null while a project is still opening (nothing is written then).
function routeHash(){
  if(typeof allowLinkHash==='function'){const a=allowLinkHash();if(a)return a}
 if(typeof approvalsDecisionHash==='function'){const a=approvalsDecisionHash();if(a)return a}   // 1.174.0: an open decision page
  const v=currentView;
  if(v==='detail'){
    if(!current||!current.id)return null;
    const old=current.selected_revision!==current.revision;
    let h='#project/'+encodeURIComponent(current.id);
    if(detailPane!=='overview'||old)h+='/'+encodeURIComponent(detailPane);
    if(old)h+='/'+current.selected_revision;
    return h;
  }
  if(v==='settings'){
    const tab=settingsTabs?settingsTabs.current:SETTINGS_TABS[0][0],sub=typeof settingsSubBars==='object'?settingsSubBars[tab]:null;   // 1.115.0: and the tab's part
    const part=sub&&sub.current&&sub.current!==sub.buttons[0].dataset.tab?'/'+encodeURIComponent(sub.current):'';
    return '#settings'+(tab!==SETTINGS_TABS[0][0]||part?'/'+encodeURIComponent(tab):'')+part;
  }
  if(v==='board'&&routeTask)return '#board/task/'+encodeURIComponent(routeTask);   // 1.223.0
  const t=typeof viewTabSets==='object'?viewTabSets[v]:null;
  if(t)return '#'+v+(t.current!==t.buttons[0].dataset.tab?'/'+encodeURIComponent(t.current):'');
  return v==='home'?'':'#'+v;
}
function routeWrite(){
  if(!routeReady||routeBusy)return;
  const h=routeHash();
  if(h===null||h===location.hash)return;
  try{history.replaceState(history.state,'',location.pathname+location.search+h)}catch(e){}
}
// Write after each move: a view, a project (once it has opened), a project tab, and the tabs of Connect devices, Skills and Settings.
{
  const after=(name,fn)=>{const f=window[name];if(typeof f==='function')window[name]=fn(f)};
  after('view',f=>function(name,...rest){const r=f.call(this,name,...rest);if(name!=='detail')routeWrite();return r});   // a project writes once it has opened
  after('openProject',f=>function(...args){const p=f.apply(this,args);Promise.resolve(p).then(routeWrite,routeWrite);return p});
  after('showPane',f=>function(...args){const r=f.apply(this,args);routeWrite();return r});
  const watch=t=>{if(!t||t.routeWatched)return t;const s=t.select;t.select=(...args)=>{s(...args);routeWrite()};t.routeWatched=true;return t};
  // 1.223.0: a board task's pop-up is part of the address while it is open, and leaves it when the pop-up closes.
  after('boardOpen',f=>function(id,...rest){
    const p=f.call(this,id,...rest);
    Promise.resolve(p).then(()=>{
      const d=$('board-task-dialog');
      if(!d||!d.open)return;
      routeTask=String(id);
      if(!d.routeWatched){d.routeWatched=true;d.addEventListener('close',()=>{routeTask='';routeWrite()})}
      routeWrite();
    },()=>{});
    return p;
  });
  if(typeof tabBars==='object')tabBars.forEach(watch);
  after('tabBar',f=>function(...args){return watch(f.apply(this,args))});   // a tab bar a later script makes
}
// A tab that shows only once the hub answers (Settings, People on a hub for more than one person) is waited for, up to three seconds.
async function routeTab(t,key){
  const b=t&&key&&t.buttons.find(x=>x.dataset.tab===key);
  if(!b)return;
  for(let i=0;i<20&&b.hidden;i++)await new Promise(r=>setTimeout(r,150));
  if(!b.hidden&&t.current!==key)t.select(key);
}
// Open the place an address names; false when it names none of the portal's places (a skip link's #main, say).
async function routeGo(hash){
  const [kind,one,two,three]=String(hash||'').replace(/^#/,'').split('/').map(s=>{try{return decodeURIComponent(s)}catch(e){return ''}});
  const nav=$(kind+'-tab');
  if(nav&&nav.hidden)return false;   // a section this admin cannot use
  if(kind==='project'&&one){
    await openProject(one,/^\d+$/.test(three||'')?+three:undefined);
    const bar=$('detail-tabs'),b=two&&bar&&[...bar.querySelectorAll('[role=tab]')].find(x=>x.dataset.pane===two);
    if(b&&!b.hidden&&detailPane!==two)showPane(two);
    return true;
  }
  if(kind==='allow'&&typeof allowLinkOpen==='function'){await allowLinkOpen(one);return true}
 if(kind==='decision'&&one&&typeof approvalsDecisionOpen==='function'){view('home');await approvalsDecisionOpen(one);return true}   // 1.174.0: one incident's review page
  if(kind==='approvals'&&typeof openHubSettings==='function'){openHubSettings();await routeTab(settingsTabs,'approvals');return true}
  if(kind==='settings'&&typeof openHubSettings==='function'){
    openHubSettings();await routeTab(settingsTabs,one);
    if(two&&typeof settingsSubBars==='object')await routeTab(settingsSubBars[one],two);   // 1.115.0: #settings/<tab>/<part>
    if(one==='account'&&two==='signin'&&three&&typeof signinSettingsGo==='function')signinSettingsGo(three);   // a sign-in comes back to its section
    return true;
  }
  if(kind==='board'&&one==='task'&&two&&typeof boardOpen==='function'){view('board');await boardOpen(two);return true}   // 1.223.0: a board task's pop-up
  const open={home:()=>view('home'),projects:()=>view('projects'),connections:()=>connections(),board:()=>view('board'),skills:()=>skills(),memories:()=>memories(),status:()=>statusPage()}[kind];
  if(!open)return false;
  const p=open();   // each view shows at once and fills in when the hub answers
  if(viewTabSets[kind])await routeTab(viewTabSets[kind],one);
  await p;
  return true;
}
async function routeRun(hash){
  routeBusy=true;
  try{if(!hash||hash==='#')view('home');else if(!await routeGo(hash)&&currentView==='home')view('home')}
  catch(e){notice(e.message,true);if(currentView==='detail'&&!(current&&current.id))view('projects')}
  finally{routeBusy=false;routeReady=true;routeWrite()}
}
// app.js calls this last. Editing the address by hand, or a link to a place, opens it too.
function routeStart(){
  addEventListener('hashchange',()=>{if(!routeBusy&&location.hash!==routeHash())routeRun(location.hash)});
  // Hub 1.109.0: a phone or computer alert tapped while the portal is open (static/sw.js) opens its page here.
  if(typeof navigator==='object'&&'serviceWorker' in navigator)navigator.serviceWorker.addEventListener('message',e=>{
    const r=e.data&&e.data.route;
    if(typeof r==='string'&&/^#[A-Za-z0-9_.\/%-]{1,160}$/.test(r)&&!r.includes('..')&&r!==location.hash&&!routeBusy)routeRun(r);
  });
  return routeRun(location.hash);
}
