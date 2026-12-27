/* People's own passkeys in the browser (hub 1.332.0; hubweb/invite_web.py, hubweb/person_keys.py; docs/invite-links.md): the page an invite link opens,
   the page that signs somebody in with the passkey they made, and the two calls their own page uses (static/js/me-passkeys.js). The invite stands after
   the # of the address: it is read here and sent only in the body of this hub's own calls. */
const personPasskey=(()=>{
const b64u=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
const unb64u=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-s.length%4)%4)),c=>c.charCodeAt(0));
const list=ids=>(ids||[]).map(id=>({type:'public-key',id:unb64u(id)}));
const can=()=>!!(window.PublicKeyCredential&&navigator.credentials);
function said(x,making){
  if(x&&x.name==='InvalidStateError')return Error('This device already has a passkey for you here.');
  if(x&&(x.name==='NotAllowedError'||x.name==='AbortError'))return Error(making?'No passkey was made. You can try again.':'Nothing was confirmed. You can try again.');
  if(x&&(x.name==='NotSupportedError'||x.name==='ConstraintError'))return Error('This device cannot keep a passkey. Use one with a fingerprint, face or PIN, or a password manager.');
  if(x&&x.name==='SecurityError')return Error('Passkeys work only at the hub\'s own https address.');
  return x;
}
// make: o is what hubweb/person_keys.create_options gave; the answer is what new_passkey takes.
async function make(o){
  if(!can())throw Error('This browser cannot make a passkey. Open the link in an up-to-date one.');
  let c;
  try{c=await navigator.credentials.create({publicKey:{challenge:unb64u(o.challenge),rp:{id:o.rp_id,name:o.rp_name},user:{id:unb64u(o.user_id),name:o.user_name,displayName:o.user_name},
    pubKeyCredParams:[{type:'public-key',alg:-7},{type:'public-key',alg:-257}],authenticatorSelection:{residentKey:'required',requireResidentKey:true,userVerification:'required'},attestation:'none',timeout:240000,excludeCredentials:list(o.exclude)}})}
  catch(x){throw said(x,true)}
  if(!c)throw said({name:'NotAllowedError'},true);
  return {ask:o.ask,id:b64u(c.rawId),client_data_json:b64u(c.response.clientDataJSON),attestation_object:b64u(c.response.attestationObject)};
}
async function use(o){
  if(!can())throw Error('This browser cannot use a passkey. Open the hub in an up-to-date one.');
  let c;
  try{c=await navigator.credentials.get({publicKey:{challenge:unb64u(o.challenge),rpId:o.rp_id,userVerification:'required',timeout:240000,allowCredentials:list(o.allow)}})}
  catch(x){throw said(x,false)}
  if(!c)throw said({name:'NotAllowedError'},false);
  const r=c.response;
  return {ask:o.ask,id:b64u(c.rawId),client_data_json:b64u(r.clientDataJSON),authenticator_data:b64u(r.authenticatorData),signature:b64u(r.signature),user_handle:r.userHandle&&r.userHandle.byteLength?b64u(r.userHandle):''};
}
async function post(path,body){
  let r;try{r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})}catch(x){throw Error('The hub did not answer. Check your connection and try again.')}
  const d=await r.json().catch(()=>({}));
  if(!r.ok){const e=Error(d.error_description||'That did not work. Try again.');e.gone=!!d.gone;throw e}
  return d;
}
return {make,use,post,can};
})();
(()=>{
const $=id=>document.getElementById(id),msg=$('msg');
const say=(t,bad)=>{msg.textContent=t;msg.className=bad?'err':''};
const busy=on=>document.querySelectorAll('button').forEach(b=>{b.disabled=on});
// ---- signing in ----
const box=$('pp'),go=$('pp-go');
if(box&&go)go.onclick=async()=>{
  busy(true);say('Waiting for your passkey...');
  try{
    const o=await personPasskey.post('person/begin',{req:box.dataset.req,stepup:!!box.dataset.stepup,next:box.dataset.next});
    const d=await personPasskey.post('person/finish',await personPasskey.use(o));
    say('Signed in. Going on...');location.assign(d.redirect);
  }catch(x){say(x.message,true);busy(false)}
};
// ---- an invite ----
const form=$('iv-form');
if(!form)return;
const invite=location.hash.slice(1),lines=$('iv');
const line=(...parts)=>{const p=document.createElement('p');for(const t of parts){if(typeof t==='string')p.append(t);else{const b=document.createElement('b');b.textContent=t.b;p.append(b)}}lines.append(p)};
const clear=()=>lines.replaceChildren();
const left=m=>m<60?m+(m===1?' minute':' minutes'):m<2880?Math.round(m/60)+(m<90?' hour':' hours'):Math.round(m/1440)+' days';
function over(text){form.hidden=true;clear();line(text);say('');const a=$('iv-open');a.textContent='Joined already? Sign in';a.hidden=false}
function show(d){
  clear();
  line(d.kind==='join'?'This invite is for ':'This link is a new way in for ',{b:d.name},'. '+(d.by==='the hub account'?'The hub\'s owner':d.by)+' made it.');
  line('You make a passkey on this device: your fingerprint, face or PIN instead of a password. Next time you sign in with it.');
  if(d.here)line('This browser is signed in as ',{b:d.here},'. Going on signs that out. If you made this link for '+d.name+', send it to them and do not go on here.');
  line('It works once, for '+left(d.minutes)+' more.');
  $('iv-code-box').hidden=!d.code;$('iv-code').required=!!d.code;form.hidden=false;
  if(!personPasskey.can()){say('This browser cannot make a passkey. Open the link in an up-to-date one.',true);$('iv-go').disabled=true}
}
form.onsubmit=async e=>{
  e.preventDefault();busy(true);say('Checking...');
  try{
    const o=await personPasskey.post('invite/begin',{invite,code:$('iv-code').value});
    say('Your device asks you to make a passkey...');
    const d=await personPasskey.post('invite/finish',{...await personPasskey.make(o),invite,label:personDevice()});
    form.hidden=true;clear();say('');
    line({b:'You are in, '+d.name+'.'});line('Next time, open ',{b:d.address},' and choose "Sign in with your own passkey".');line('Lost devices happen: on your page you can add a second passkey, on another device.');
    history.replaceState(null,'',location.pathname);
    const a=$('iv-open');a.href=d.redirect;a.textContent='Open your page';a.hidden=false;a.focus();
  }catch(x){if(x.gone)over(x.message);else{say(x.message,true);$('iv-code').value=''}busy(false)}
};
$('iv-no').onclick=async()=>{
  busy(true);
  try{await personPasskey.post('invite/refuse',{invite});over('Thank you. The invite does not work any more, and the hub shows its owner that it went to the wrong person.');$('iv-open').hidden=true}
  catch(x){if(x.gone)over(x.message);else say(x.message,true);busy(false)}
};
function personDevice(){
  const u=navigator.userAgent||'';const on=/iPhone/.test(u)?'iPhone':/iPad/.test(u)?'iPad':/Android/.test(u)?'Android':/Windows/.test(u)?'Windows':/Macintosh|Mac OS/.test(u)?'Mac':/CrOS/.test(u)?'Chromebook':/Linux/.test(u)?'Linux':'';
  return on?'Passkey made on '+on:'Passkey';
}
if(!invite)over('This page needs the whole address from your invite. Copy it again, with everything after the #.');
else personPasskey.post('invite/look',{invite}).then(show).catch(x=>over(x.message));
})();
