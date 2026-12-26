/* Signing in again without losing the page. Loaded first, on the portal, a person's own page (/me) and, since hub 1.231.0, the four separate
   pages (Alerts, Clashes, Setup guide, Sign-in and passkeys), whose own helpers are private to them: so nothing here needs the portal's.
   - stepUp(url): a change that needs a fresh sign-in (the hub's 403) asks for it in a window, as it always did.
   - sessionEnded(target) (hub 1.231.0, Q-04): the session ran out (the hub's 401). Something you pressed in the last few seconds opens that
     window; a timer never does: it leaves one banner with a Sign in button, and Cancel leaves it too. While it shows, reads nobody asked for
     are not sent (reauthHeld), but for one small check a minute and one when the tab is looked at again, which notices a sign-in made in
     another tab. The first answer from the hub takes the banner away and brings the page up to date, unless something you typed is on it.
   Every top-level name but the three above starts with reauth or REAUTH. */
const REAUTH_GESTURE_MS=6000,REAUTH_CHECK_MS=60000,REAUTH_WORDS='Sign in to continue, then retry.';
const REAUTH_PRESS='button,a,select,summary,label,[role=button],[role=tab],[role=option],[role=menuitem],input[type=checkbox],input[type=radio],input[type=submit],input[type=button],input[type=file]';
const reauth={at:0,out:false,target:'',asked:0,timer:0,probe:null,back:null,typed:new Set()};   // probe: a small read that tells whether you are in; back: what to do once you are
function reauthEl(tag,text,cls){
  if(typeof el==='function')return el(tag,text,cls);
  const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;
}
function reauthById(id){return typeof $==='function'?$(id):document.getElementById(id)}
function reauthSay(text){
  if(typeof notice==='function'){notice(text);return}
  const n=document.getElementById&&document.getElementById('note');if(n){n.textContent=text;n.className='ok'}   // the separate pages' own line
}
function reauthPressed(){return Date.now()-reauth.at<=REAUTH_GESTURE_MS}
/* What counts as asking for something: a press on a control, Enter in a field, a form sent, a file or a choice picked. Writing in a box or
   selecting text does not, and neither do the sign-in window's and the banner's own buttons. */
function reauthHear(e){
  const t=e&&e.target;
  if(!t||typeof t.closest!=='function'||t.closest('#signed-out')||t.closest('#hub-reauth'))return;
  if(e.type==='keydown'){
    if(e.key!=='Enter'&&e.key!==' ')return;
    if(e.key==='Enter'&&(e.ctrlKey||e.metaKey||t.tagName==='INPUT')){reauth.at=Date.now();return}
  }
  if((e.type==='pointerdown'||e.type==='keydown')&&!t.closest(REAUTH_PRESS))return;
  if(e.type==='change'&&(t.tagName==='TEXTAREA'||(t.tagName==='INPUT'&&/^(|text|search)$/.test(t.type||''))))return;   // a box you typed in and left
  reauth.at=Date.now();
}
function reauthError(held){const e=Error(REAUTH_WORDS);e.signedOut=true;if(held)e.held=true;return e}
// A request nobody asked for while signed out: not sent. The one check a minute, and the offline banner's own tries, go through.
function reauthHeld(op){
  if(!reauth.out||reauthPressed())return false;
  if(op!=='portal_whoami')return true;
  if(typeof ofb==='object'&&ofb&&ofb.down)return false;
  if(Date.now()-reauth.asked<REAUTH_CHECK_MS)return true;
  reauth.asked=Date.now();return false;
}
function reauthQuiet(text){   // said already: by the banner, or (1.312.6) by the sign-in window that this very press opened
  if(/^(Confirm it is you|Sign in to continue, then retry)/.test(String(text))&&document.getElementById&&document.getElementById('hub-reauth'))return true;
  return reauth.out&&text===REAUTH_WORDS&&!reauthPressed();
}
/* Is there text on the page that was typed and not sent? A form that was sent is empty again, and a box that was redrawn is gone. */
function reauthTyped(){
  for(const n of [...reauth.typed])if(n.isConnected===false||!n.value||n.value===n.defaultValue)reauth.typed.delete(n);
  return [...reauth.typed].some(n=>n.offsetParent!==null);
}
function reauthProbe(){
  if(!reauth.out||typeof reauth.probe!=='function'||(typeof ofb==='object'&&ofb&&ofb.down))return;   // the hub is away: the offline banner asks
  reauth.asked=0;
  try{Promise.resolve(reauth.probe()).catch(()=>{})}catch(e){}
}
function reauthPlace(box){   // a modal pop-up covers the page, so the banner sits in the one in use (as base.js toastHost does for messages)
  let host=null;
  try{const open=[...document.querySelectorAll('dialog[open]')].filter(d=>{if(d.id==='hub-reauth')return false;try{return d.matches(':modal')}catch(e){return false}});
    host=open.find(d=>d.contains(document.activeElement))||open[open.length-1]||null}catch(e){}
  if(host){
    if(box.parentNode!==host){host.prepend(box);host.addEventListener('close',()=>{if(reauth.out&&box.parentNode===host)reauthPlace(box)},{once:true})}
    return;
  }
  const main=document.querySelector('main')||document.body,tools=document.getElementById('hub-tools');
  if(box.parentNode===main)return;
  if(tools&&tools.parentNode===main)main.insertBefore(box,tools.nextSibling);else main.prepend(box);
}
function reauthBanner(){
  let box=document.getElementById('signed-out');
  if(!box){
    box=reauthEl('div',undefined,'banner banner-warn offline-banner');box.id='signed-out';box.setAttribute('role','status');
    const go=reauthEl('button','Sign in','sm');go.type='button';go.onclick=()=>stepUp('',reauth.target);
    box.append(reauthEl('span','You are signed out. This page has stopped updating. What you typed is still here.','offline-text'),go);
  }
  reauthPlace(box);
}
function sessionEnded(target){
  reauth.out=true;reauth.asked=Date.now();if(target)reauth.target=target;
  reauthBanner();
  if(!reauth.timer)reauth.timer=setInterval(()=>{if(!document.hidden)reauthProbe()},REAUTH_CHECK_MS);
  if(reauthPressed())stepUp('',reauth.target);
}
// The hub answered as someone signed in: here, in the sign-in window or in another tab.
function reauthOk(){
  if(!reauth.out)return;
  reauth.out=false;clearInterval(reauth.timer);reauth.timer=0;
  const box=document.getElementById('signed-out'),d=document.getElementById('hub-reauth');
  if(box)box.remove();
  if(d&&d.reauthEnded)d.close();
  if(typeof reauth.back==='function')try{reauth.back()}catch(e){}
}
if(typeof document==='object'&&typeof document.addEventListener==='function'){
  for(const t of ['pointerdown','keydown','submit','change','drop'])document.addEventListener(t,reauthHear,true);
  document.addEventListener('input',e=>{const t=e.target;if(t&&/^(TEXTAREA|INPUT)$/.test(t.tagName||'')&&!/^(checkbox|radio|search|range|file|password)$/.test(t.type||''))reauth.typed.add(t)},true);
  document.addEventListener('visibilitychange',()=>{if(reauth.out&&!document.hidden&&Date.now()-reauth.asked>5000)reauthProbe()});
}
function stepUpTarget(url){
  let target='oauth/portal?stepup=1';
  if(typeof url==='string'&&url){
    try{
      const p=new URL(url,location.href);
      if(p.origin===location.origin&&p.pathname===new URL('oauth/sso-start',location.href).pathname)target=p.pathname+p.search;
    }catch{}
  }
  return target+(target.includes('?')?'&':'?')+'next='+encodeURIComponent(location.pathname+location.hash);
}
function stepUp(url,expiredTarget=''){
  if(reauthById('hub-reauth'))return;
  const d=reauthEl('dialog'),title=reauthEl('h2',expiredTarget?'Sign in again':'Confirm your identity'),actions=reauthEl('div',undefined,'actions');
  d.id='hub-reauth';title.id='reauth-title';d.setAttribute('aria-labelledby',title.id);
  d.reauthEnded=!!expiredTarget;
  // The desktop app has one window and opens no second one (desktop/src-tauri/src/main.rs): it signs in there and comes back to this place.
  const here=!!window.aihubDesktop;
  const note=reauthEl('p',here?'The app signs you in in this window, then comes back to this page. Copy anything you typed and have not saved first.'
    :'A separate window will open for sign-in. Your changes will stay here. Retry the action after signing in.');
  const cancel=reauthEl('button','Cancel','ghost'),sign=reauthEl('button','Sign in','primary');cancel.type=sign.type='button';
  let popup,timer;
  cancel.onclick=()=>{reauth.at=0;d.close()};   // closing it is not asking again
  d.onclose=()=>{clearInterval(timer);if(popup&&!popup.closed)popup.close();d.remove()};
  sign.onclick=()=>{
    if(here){location.assign(new URL(expiredTarget||stepUpTarget(url),location.href).href);return}
    if(popup&&!popup.closed){popup.focus();return}
    popup=window.open('about:blank','_blank','popup,width=520,height=700');
    if(!popup){note.textContent='Allow pop-ups for this Hub, then select Sign in again.';return}
    popup.opener=null;
    popup.location.replace(new URL(expiredTarget||stepUpTarget(url),location.href).href);
    sign.textContent='Show sign-in window';
    clearInterval(timer);
    timer=setInterval(()=>{
      if(popup.closed){clearInterval(timer);sign.textContent='Sign in';note.textContent='Window closed. Retry your action if you signed in, or sign in again.';cancel.textContent='Return';return}
      try{
        if(popup.location.origin===location.origin&&popup.location.pathname===location.pathname){
          clearInterval(timer);d.close();reauth.at=0;reauth.asked=0;reauthSay('Sign-in returned. Retry your action.');
          if(typeof portalWho==='function')portalWho(true);else reauthOk();
        }
      }catch{} // Identity provider is on another origin.
    },400);
  };
  actions.append(cancel,sign);d.append(title,note,actions);document.body.append(d);d.showModal();sign.focus();
}
