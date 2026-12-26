/* Synced look and view choices (hub 1.107.0, hubstore/accounts.py, docs/accounts.md). The portal keeps small choices in each browser's
   localStorage (theme, colours, texture, see-through panels, motion, the last Settings tab and which Settings sections are open, how files and
   Markdown show, the side-by-side diff, pinned projects and the project order). This script copies the ones in SYNCED to your account when they
   change here, and picks up what changed on your other devices: when the page opens, when it comes back into view and every minute while it
   shows. The newest change wins. With syncing off for the account (Settings, General, Your account; or on your own page) it does nothing more.
   Nothing already in this browser is sent until it changes, or until you press "Use this browser's look everywhere" (static/js/account.js,
   static/js/me-account.js call prefsSyncSeed). Loaded early, without waiting for the rest, on the portal (static/index.html) and on a person's
   own page (static/me.html), which use the me_ operations. Errors are kept quiet: the choices then simply stay in this browser. */
'use strict';
const prefsSync=(()=>{
  const ME=!!(document.body&&document.body.classList.contains('me-page'));
  const OPS=ME?{get:'me_prefs_get',set:'me_prefs_set'}:{get:'account_prefs_get',set:'account_prefs_set'};
  const SYNCED=new Set(['aihub-theme','aihub-palette','aihub-texture','aihub-texture-strength','aihub-glass','aihub-glass-blur','aihub-motion',
    'aihub-strip-range','aihub-pins','aihub-project-sort','aihub-diff-side','aihub.md.view','aihub.files.mode','aihub.projects.mode','hub.settings.tab','aihub.computers.scope',   // Mine or Everyone on Connect devices (hub 1.212.0, static/js/hub-views.js)
    // 1.213.0 the sidebar kept open at tablet widths (rail.js); 1.215.0 how Memories is sorted (memory-keep.js); 1.217.0 dates, times and money
    // (display.js); 1.224.0 the last version whose What's new card was seen (whats-new.js)
    'aihub-sidebar','aihub-memory-sort','aihub-display','aihub-seen-version']);
  const PREFIXES=['hub.settings.open.','hub.settings.sub.'];   // 1.115.0: the part each Settings tab last showed
  const LOOK=new Set(['aihub-theme','aihub-palette','aihub-texture','aihub-texture-strength','aihub-glass','aihub-glass-blur']);
  const STATE='aihub-prefs-state',POLL=60000,WAIT=800;
  SYNCED.add('aihub-review-order');   // 1.243.0: a change's files in reading order or by name (static/js/guided-review.js)
  SYNCED.add('aihub-project-groups');   // 1.295.0: the order of the project groups, the closed ones and the offer you sent away (static/js/project-groups.js)
  SYNCED.add('aihub-gloss');   // 1.225.0: underline the hub's own words or not (static/js/glossary.js)
  const synced=k=>typeof k==='string'&&(SYNCED.has(k)||PREFIXES.some(p=>k.startsWith(p)&&/^[a-z0-9._-]{1,60}$/.test(k.slice(p.length))));
  let store=null;
  try{store=window.localStorage}catch(e){}
  const S=window.Storage&&Storage.prototype;
  // Scripted browsers (navigator.webdriver: test runs, the hub's own layout check) never sync, so they can't change a person's choices.
  if(!store||!S||navigator.webdriver)return {seed(){return Promise.resolve({on:false,why:'This browser is run by a script, so it does not sync.',sent:0})},pull(){return Promise.resolve(null)},status(){return {on:false}}};
  const rawSet=S.setItem,rawRemove=S.removeItem,rawGet=S.getItem;
  const readState=()=>{try{const s=JSON.parse(rawGet.call(store,STATE)||'{}');return {account:typeof s.account==='string'?s.account:'',seq:Number.isInteger(s.seq)?s.seq:0}}catch(e){return {account:'',seq:0}}};
  let state=readState(),pending={},timer=0,busy=false,on=true,applying=false,why='';
  const keep=()=>{try{rawSet.call(store,STATE,JSON.stringify(state))}catch(e){}};
  S.setItem=function(k,v){rawSet.call(this,k,v);if(this===store&&!applying&&synced(k))queue(k,String(v))};
  S.removeItem=function(k){rawRemove.call(this,k);if(this===store&&!applying&&synced(k))queue(k,null)};
  async function call(op,args,keepalive){
    const r=await fetch('api/rpc',{method:'POST',keepalive:!!keepalive,headers:{'Content-Type':'application/json','X-AI-Request':'1'},body:JSON.stringify({op,args})});
    if(!r.ok)throw Error('not synced ('+r.status+')');
    return r.json();
  }
  function queue(k,v){if(!on)return;pending[k]=v;clearTimeout(timer);timer=setTimeout(push,WAIT)}
  // The look on <html>, as static/js/theme-boot.js sets it; the portal's own buttons catch up on the aihub-prefs event (static/app.js).
  function applyLook(){
    const root=document.documentElement,get=k=>rawGet.call(store,k)||'',id=v=>/^[a-z]{2,24}$/.test(v)?v:'';
    const theme=get('aihub-theme'),palette=id(get('aihub-palette')),texture=id(get('aihub-texture')),glass=get('aihub-glass');
    if(theme==='dark'||theme==='light')root.dataset.theme=theme;else delete root.dataset.theme;
    const t=root.dataset.theme;root.dataset.scheme=t==='light'||(t!=='dark'&&matchMedia('(prefers-color-scheme: light)').matches)?'light':'dark';
    if(palette&&palette!=='default')root.dataset.palette=palette;else delete root.dataset.palette;
    root.dataset.texture=texture||'none';root.dataset.textureStrength=get('aihub-texture-strength')==='bold'?'bold':'subtle';
    root.dataset.glass=['light','medium','strong'].includes(glass)?glass:'off';root.dataset.glassBlur=get('aihub-glass-blur')==='off'?'off':'on';
  }
  function take(r){
    if(!r||typeof r!=='object')return false;
    if(r.sync===false){on=false;why=r.why||'';pending={};state={account:r.account||state.account,seq:r.seq||0};keep();return false}
    on=true;why='';
    if(state.account&&r.account!==state.account&&!r.full){state={account:r.account,seq:0};keep();return true}   // another account in this browser: start over
    const changed=[];
    applying=true;
    try{
      for(const [k,v] of Object.entries(r.prefs||{})){
        if(!synced(k)||k in pending)continue;   // a change made here and not sent yet wins
        if(v===null){if(rawGet.call(store,k)!==null){rawRemove.call(store,k);changed.push(k)}}
        else if(rawGet.call(store,k)!==v){rawSet.call(store,k,v);changed.push(k)}
      }
    }catch(e){}finally{applying=false}
    state={account:r.account,seq:r.seq};keep();
    if(changed.some(k=>LOOK.has(k)))applyLook();
    if(changed.includes('aihub-motion'))dispatchEvent(new CustomEvent('aihub-motion',{detail:{on:rawGet.call(store,'aihub-motion')!=='off'}}));
    if(changed.length)dispatchEvent(new CustomEvent('aihub-prefs',{detail:{changed}}));
    return false;
  }
  async function push(keepalive){
    if(busy){clearTimeout(timer);timer=setTimeout(push,WAIT);return}
    const changes=pending;pending={};
    if(!Object.keys(changes).length||!on)return;
    busy=true;
    try{take(await call(OPS.set,{changes,base:state.seq,device:ME?'own page':'portal'},keepalive))}
    catch(e){pending=Object.assign(changes,pending)}   // kept for the next try
    finally{busy=false}
  }
  async function pull(){
    if(busy||(typeof reauth==='object'&&reauth.out))return null;   // 1.231.0: signed out: nothing to ask until you are back (static/js/reauth.js)
    busy=true;let again=false,r=null;
    try{r=await call(OPS.get,{since:state.seq});again=take(r)}catch(e){}finally{busy=false}
    if(again)return pull();
    if(Object.keys(pending).length)push();
    return r;
  }
  // Send everything synced that this browser holds now (its look becomes the account's; other devices pick it up).
  async function seed(){
    on=true;let sent=0;
    for(let i=0;i<store.length;i++){const k=store.key(i);if(synced(k)){pending[k]=rawGet.call(store,k);sent++}}
    clearTimeout(timer);await push();
    return {on,why,sent:Object.keys(pending).length?0:sent};
  }
  pull();
  setInterval(()=>{if(document.visibilityState==='visible'&&on)pull()},POLL);
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')pull();else if(Object.keys(pending).length){clearTimeout(timer);push(true)}});
  addEventListener('pagehide',()=>{if(Object.keys(pending).length){clearTimeout(timer);push(true)}});
  return {seed,pull,status:()=>({on,why,seq:state.seq,account:state.account})};
})();
function prefsSyncSeed(){return prefsSync.seed()}
