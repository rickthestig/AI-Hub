/* The hub cannot be reached: one quiet banner that recovers by itself (hub 1.221.0; Q-11 and feature idea 19 in
   docs/audits/qol-2026-12-21/usability.md). Loaded after shortcuts.js and before app.js. Every top-level name starts with ofb or OFB.
   - It shows when the browser says it is offline, or when a request never reached the hub (base.js apiUnreachable: e.unreachable), came
     back from a gateway in front of it (502, 503, 504: the hub is restarting), or lost its answer (pending-outcomes.js). It says "You are
     offline." or "Cannot reach the hub. Trying again…", when the hub was last reached, and has a Try now button.
   - It tries again by itself with the cheapest read every signed-in page may make (portal_whoami), 3 seconds after the first failure and
     then twice as long each time up to a minute, only while the tab is visible, and at once when the browser says it is back online.
   - When the hub answers, the banner goes, the view on screen is refreshed once, lost answers under Waiting to confirm are checked (a
     read only, pending-outcomes.js poCheck), and both changes are said once, politely, to a screen reader. If you were typing, or a
     pop-up is open, nothing is redrawn under you: the banner offers Refresh this page instead.
   - While it shows, the refresh timers of the views would each raise the same "Could not reach the hub" message again and again. Those
     repeats are taken down as they appear, unless you pressed something in the last few seconds: a button you press still says plainly
     that the hub cannot be reached, and what you typed stays where it is (every form clears its fields only after the hub answered).
     Any other error is left alone.
   A sign-in that ended is not offline: the hub answered, so the banner goes and static/js/reauth.js takes over as before.
   Drafts for the desktop app (offline-reconcile.js) and lost answers (pending-outcomes.js) keep their own lists; nothing here stores
   anything. */
const OFB_STEPS=[3000,6000,12000,24000,45000,60000];   // the wait before each try, in milliseconds; the last one repeats
const OFB_GESTURE_MS=6000;   // an error this soon after a press or a key is taken as the answer to it
const OFB_QUIET=[/^You are offline\. Check your connection, then try again\.$/,/^Could not reach the hub\. Check your connection, then try again\.$/,/^Request failed \((502|503|504)\)$/];
const ofb={down:false,kind:'',lastOk:0,tries:0,timer:0,trying:false,stale:false,gesture:0,typed:false};
/* Did this error mean the hub was not reached? 'offline' or 'unreachable', or '' when the hub answered (a refusal, a missing sign-in) or
   the request was cancelled or timed out. */
function ofbLost(e){
  if(!e||e.name==='AbortError'||e.name==='TimeoutError')return '';
  const m=String(e.message||'');
  if(e.unreachable)return /^You are offline/.test(m)||(typeof navigator==='object'&&navigator.onLine===false)?'offline':'unreachable';
  if(/^Request failed \((502|503|504)\)$/.test(m)||/^The connection dropped before the Hub answered/.test(m))return 'unreachable';
  return '';
}
function ofbQuietText(text){return OFB_QUIET.some(r=>r.test(String(text||'')))}
function ofbClock(t){try{return new Date(t).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})}catch(e){return ''}}
function ofbWords(){
  const last=ofb.lastOk?' Last reached the hub '+ofbClock(ofb.lastOk)+'.':'';
  if(ofb.stale)return (ofb.kind==='signedin'?'Signed in again':'Back online')+'. This page may be out of date: what you typed is still here.';
  return (ofb.kind==='offline'?'You are offline.':'Cannot reach the hub. Trying again…')+last;
}
function ofbSay(text){
  const said=document.getElementById('offline-said');
  if(said)said.textContent=text;
}
function ofbBox(){
  let box=document.getElementById('offline-banner');
  if(box)return box;
  box=el('div',undefined,'banner banner-warn offline-banner');box.id='offline-banner';box.hidden=true;
  box.setAttribute('role','region');box.setAttribute('aria-label','Connection');
  const text=el('span',undefined,'offline-text'),again=el('button','Try now','sm');
  again.type='button';again.id='offline-try';
  box.append(icon('alert'),text,again);
  const main=document.getElementById('main')||document.body,tools=document.getElementById('hub-tools');
  if(tools&&tools.parentNode===main)main.insertBefore(box,tools.nextSibling);else main.prepend(box);
  return box;
}
function ofbPaint(){
  const box=ofbBox(),on=ofb.down||ofb.stale,again=box.querySelector('#offline-try')||box.lastChild;
  box.hidden=!on;
  if(!on)return;
  box.classList.toggle('banner-warn',!ofb.stale);box.classList.toggle('banner-info',ofb.stale);
  box.querySelector('.offline-text').textContent=ofbWords();
  again.textContent=ofb.stale?'Refresh this page':'Try now';
  again.disabled=ofb.trying;
  if(ofb.trying)again.setAttribute('aria-busy','true');else again.removeAttribute('aria-busy');
  again.onclick=ofb.stale?()=>{ofb.stale=false;ofbPaint();ofbRefreshView()}:()=>ofbTry(true);
}
function ofbSchedule(){
  clearTimeout(ofb.timer);
  if(!ofb.down)return;
  const wait=OFB_STEPS[Math.min(ofb.tries,OFB_STEPS.length-1)];
  ofb.timer=setTimeout(()=>ofbTry(false),wait);
}
/* The hub was not reached. */
function ofbDown(kind){
  const was=ofb.down?ofb.kind:'';
  ofb.kind=kind||'unreachable';
  if(!ofb.down){ofb.down=true;ofb.stale=false;ofb.tries=0;ofb.typed=false;ofbSchedule()}
  ofbPaint();
  if(was!==ofb.kind)ofbSay(ofb.kind==='offline'?'You are offline. This page will catch up by itself when the connection is back.':'Cannot reach the hub. This page will catch up by itself when it answers.');
}
/* The hub answered (anything at all). */
function ofbUp(){
  ofb.lastOk=Date.now();
  if(!ofb.down)return;
  ofb.down=false;ofb.trying=false;ofb.tries=0;clearTimeout(ofb.timer);
  ofbClearToasts();
  if(ofbBusyTyping()){ofb.stale=true;ofbPaint();ofbSay('Back online. This page may be out of date. What you typed is still here.')}
  else{ofbPaint();ofbSay('Back online. This page is up to date again.');ofbRefreshView()}
  ofbCheckLost();
}
/* One try with the cheapest read. by: true when the person pressed Try now. */
async function ofbTry(by){
  if(!ofb.down||ofb.trying)return false;
  if(!by&&document.hidden){ofbSchedule();return false}   // a tab nobody looks at waits; coming back to it tries at once
  ofb.trying=true;clearTimeout(ofb.timer);ofbPaint();
  let ok=false;
  try{await api('portal_whoami',{},typeof portalDeadline==='function'?portalDeadline():undefined);ok=true}
  catch(e){ok=!ofbLost(e)&&e.name!=='AbortError'&&e.name!=='TimeoutError'}   // a refusal is an answer too; the wrapper below has seen it
  ofb.trying=false;
  if(ok){if(ofb.down)ofbUp();return true}
  ofb.tries++;ofbSchedule();ofbPaint();
  if(by)ofbSay(ofb.kind==='offline'?'Still offline.':'Still cannot reach the hub.');
  return false;
}
/* Is something being typed, or a pop-up open? Then nothing is redrawn under the person. */
function ofbBusyTyping(){
  if(ofb.typed||(typeof reauthTyped==='function'&&reauthTyped()))return true;   // 1.231.0: also what was typed before, in a box you have left since
  if(typeof document.querySelector==='function'&&document.querySelector('dialog[open]:not(.bs-held)'))return true;
  const at=document.activeElement;
  return !!at&&(!!at.isContentEditable||(/^(TEXTAREA|INPUT)$/.test(at.tagName||'')&&!/^(checkbox|radio|button|submit)$/.test(at.type||'')&&!!at.value));
}
/* Bring the view on screen up to date, once: each view's own way of loading itself. */
function ofbRefreshView(){
  const v=typeof currentView==='string'?currentView:'';
  const call=(name,...a)=>{const f=window[name];return typeof f==='function'?f(...a):null};
  const how={
    home:()=>call('homeRefresh'),projects:()=>call('refresh'),connections:()=>call('connections'),board:()=>call('boardRefresh'),
    skills:()=>call('skills'),memories:()=>call('memories'),status:()=>call('statusPage'),
    detail:()=>typeof current==='object'&&current&&current.id?call('openProject',current.id,current.selected_revision!==current.revision?current.selected_revision:undefined):null,
    settings:()=>typeof settingsTabs==='object'&&settingsTabs&&typeof settingsTabs.select==='function'?settingsTabs.select(settingsTabs.current):null,
  }[v];
  if(!how)return false;
  try{Promise.resolve(how()).catch(()=>{})}catch(e){}
  if(typeof portalWho==='function'&&typeof portalWhoData!=='undefined'&&!portalWhoData)portalWho(true);
  return true;
}
/* Signed in again (static/js/reauth.js, hub 1.231.0): the page stood still meanwhile, so it is brought up to date once, or offers to when
   something is being typed. */
function ofbSignedIn(){
  if(ofb.down)return;   // that recovery does the same
  if(ofbBusyTyping()){ofb.stale=true;ofb.kind='signedin';ofbPaint();return}
  ofbRefreshView();
}
/* Lost answers kept by pending-outcomes.js: ask what became of each, with its own read. Nothing is sent again. */
function ofbCheckLost(){
  if(typeof poRead!=='function'||typeof poCheck!=='function'||typeof PO_OPS!=='object')return 0;
  let n=0;
  for(const r of poRead())if(r&&r.state==='waiting'&&PO_OPS[r.op]&&PO_OPS[r.op].check){n++;Promise.resolve(poCheck(r.key)).catch(()=>{})}
  return n;
}
/* Messages that only repeat "the hub cannot be reached". */
function ofbToasts(){
  const box=document.getElementById('notice');
  if(!box||!box.querySelectorAll)return [];
  return [...box.querySelectorAll('.toast')].filter(t=>t.classList.contains('error')&&ofbQuietText((t.querySelector('.toast-text')||{}).textContent));
}
function ofbClearToasts(){for(const t of ofbToasts()){if(typeof dismissToast==='function')dismissToast(t);else t.remove()}}
/* Every message passes here (base.js noticeListeners) just before it is drawn. */
function ofbHeard(text,error){
  if(!error||!ofb.down||!ofbQuietText(text))return false;
  if(Date.now()-ofb.gesture<=OFB_GESTURE_MS)return false;   // the answer to something just pressed: it stays
  Promise.resolve().then(()=>{for(const t of ofbToasts())if((t.querySelector('.toast-text')||{}).textContent===text)t.remove()});
  return true;
}
function ofbStart(){
  // Hear how every request ends. The wrappers under this one (pending-outcomes.js) and over it (the Animated layer) are left as they are.
  const f=typeof api==='function'?api:null;
  if(f&&!f.ofbWrapped){
    const wrapped=async function(op,args,signal){
      let r;
      try{r=await f(op,args,signal)}
      catch(e){const kind=ofbLost(e);if(kind)ofbDown(kind);else if(e&&e.name!=='AbortError'&&e.name!=='TimeoutError'&&!e.held)ofbUp();throw e}   // held: signed out, so it was never sent
      ofbUp();
      return r;
    };
    wrapped.ofbWrapped=true;
    window.api=wrapped;
  }
  if(Array.isArray(noticeListeners))noticeListeners.push(ofbHeard);
  if(typeof reauth==='object'&&reauth){reauth.probe=()=>portalWho(true);reauth.back=ofbSignedIn}
  const said=el('p',undefined,'sr-only');said.id='offline-said';said.setAttribute('role','status');said.setAttribute('aria-live','polite');
  (document.getElementById('main')||document.body).append(said);
  ofbBox();
  // What counts as "you pressed something": a click or a tap, Enter or Space, a form being sent. Typing letters does not, and neither
  // does the banner's own button.
  const press=e=>{
    if(e&&e.type==='keydown'&&e.key!=='Enter'&&e.key!==' ')return;
    if(e&&e.target&&e.target.closest&&e.target.closest('#offline-banner'))return;
    ofb.gesture=Date.now();
  };
  for(const t of ['pointerdown','keydown','submit'])document.addEventListener(t,press,true);
  document.addEventListener('input',()=>{if(ofb.down)ofb.typed=true},true);
  window.addEventListener('offline',()=>ofbDown('offline'));
  window.addEventListener('online',()=>{if(ofb.down){ofb.kind='unreachable';ofbPaint();ofbTry(true)}});
  document.addEventListener('visibilitychange',()=>{if(ofb.down&&!document.hidden)ofbTry(false)});
  if(typeof navigator==='object'&&navigator.onLine===false)ofbDown('offline');
}
if(typeof document!=='undefined'&&typeof window!=='undefined'&&!window.ofbNoStart)ofbStart();
