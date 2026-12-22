/* Choices the portal remembers, and how long each lasts (hub 1.205.0; UX-16 in docs/orchestration-roadmap.md).
   prefGet(key, fallback) and prefSet(key, value) keep a choice (the Board's view, the Home layout, project pins, skipping the example) in
   this browser, under the signed-in account, so two people on one computer keep their own. When the browser will not keep it (private
   mode, storage blocked or full), the choice still works for this visit and prefLasts() says so; the caller tells the person once.
   Values from before 1.205.0 (no account in the key) are read once and moved under the account that reads them first.
   Every top-level name here starts with pref. Nothing here uses innerHTML. */
const prefMem=new Map();
let prefOk=null,prefTold=false;
function prefAccount(){
  const w=typeof portalWhoData!=='undefined'?portalWhoData:null;
  return w?(w.hub_account?'hub-account':String(w.user||w.name||'')):'';
}
function prefKey(key){const a=prefAccount();return key+(a?'|'+encodeURIComponent(a):'')}
function prefStorage(){
  if(prefOk!==null)return prefOk;
  try{localStorage.setItem('aihub.prefs.probe','1');localStorage.removeItem('aihub.prefs.probe');prefOk=true}catch(e){prefOk=false}
  return prefOk;
}
function prefGet(key,fallback){
  const k=prefKey(key);
  if(prefMem.has(k))return prefMem.get(k);
  if(prefStorage()){
    try{
      let v=localStorage.getItem(k);
      if(v===null&&k!==key){const old=localStorage.getItem(key);if(old!==null){localStorage.setItem(k,old);localStorage.removeItem(key);v=old}}   // a pre-1.205.0 choice
      if(v!==null){try{return JSON.parse(v)}catch(e){return v}}   // a pre-1.205.0 choice may be a plain word
    }catch(e){}
  }
  return fallback;
}
// Keep a choice: 'browser' when this browser keeps it for this account, 'visit' when it lasts only until the page is closed.
function prefSet(key,value){
  const k=prefKey(key);
  if(prefStorage()){try{localStorage.setItem(k,JSON.stringify(value));prefMem.delete(k);return 'browser'}catch(e){prefOk=false}}
  prefMem.set(k,value);
  if(!prefTold&&typeof notice==='function'){prefTold=true;notice('This browser does not keep settings, so your choice lasts for this visit only.')}
  return 'visit';
}
function prefLasts(){return prefStorage()?'Kept in this browser for your account.':'For this visit only: this browser does not keep settings.'}
