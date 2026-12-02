"""The first-run setup page and its script (hubweb/setup_web.py serves them under /oauth/setup). It reuses the sign-in page's stylesheet.
No inline script or style, so it works under the sign-in pages' strict CSP. Like the sign-in page, it follows the portal's look in this browser."""
import html
import store   # the hub's name (hubstore/identity.py)
from hubweb.oauth_page import LOOK_HEAD, LOOK_LAYER
OPEN='''<p>First, create the sign-in that protects this hub. Nothing else opens until you do.</p>
<section id="s-code"><label for="setup-code">Setup code</label><input id="setup-code" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="40">
<p><small>Your install printed it when it started. Lost it? The hub's README says how to show it again on the server.</small></p><button id="code-go" type="button">Continue</button></section>
<section id="s-look" hidden><p>Choose how the portal looks. You can switch later with <b>Look</b> at the bottom of the portal's sidebar.</p>
<button id="look-animated" type="button">Animations and graphs</button><p><small>A live map of your computers, health graphs and short explainer videos.</small></p>
<button id="look-classic" class="alt" type="button">Classic</button><p><small>The plain portal from before the animations.</small></p></section>
<section id="s-pick" hidden><p>Choose how you will sign in. You can add the other way later in the portal: <b>Settings</b>, then <b>Sign-in and passkeys</b>.</p>
<label for="key-name">Passkey name</label><input id="key-name" maxlength="80" value="My passkey"><button id="key-add" type="button">Create a passkey</button>
<hr><p>Or use a password and an authenticator app</p>
<label for="pw1">Password (12 or more characters)</label><input id="pw1" type="password" autocomplete="new-password" maxlength="256">
<label for="pw2">Password again</label><input id="pw2" type="password" autocomplete="new-password" maxlength="256"><button id="pw-go" class="alt" type="button">Use a password</button></section>
<section id="s-totp" hidden><p>Add this account to your authenticator app, then type the code it shows.</p><p>Secret: <b id="totp-secret"></b></p>
<p><a id="totp-link" href="#">Open it in an authenticator app on this device</a></p>
<label for="totp-code">Code from the app</label><input id="totp-code" inputmode="numeric" maxlength="7" autocomplete="one-time-code"><button id="totp-go" type="button">Confirm</button></section>
<div id="msg" role="status" aria-live="polite"></div>'''
CLOSED='<p>Sign in with your passkey, or your password and authenticator code.</p><p><a href="portal">Sign in</a></p>'
JS='''(()=>{
const $=id=>document.getElementById(id),msg=$('msg');let code='';
const say=(t,bad)=>{msg.textContent=t;msg.className=bad?'err':''};
const b64u=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=+$/,'');
const unb64u=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-s.length%4)%4)),c=>c.charCodeAt(0));
async function post(step,body){const r=await fetch('setup/'+step,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...body,code})});const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.error_description||'Setup failed');return d}
const show=id=>['s-code','s-look','s-pick','s-totp'].forEach(s=>$(s).hidden=s!==id);
const busy=on=>document.querySelectorAll('button').forEach(b=>b.disabled=on);
const run=f=>async()=>{busy(true);say('');try{await f()}catch(x){say(x.name==='NotAllowedError'?'Passkey creation was cancelled.':x.message,true)}busy(false)};
const done=d=>{if(!d.done)return;say('Your sign-in is ready. Now sign in with it once...');setTimeout(()=>location.assign(d.redirect),1500)};
$('code-go').onclick=run(async()=>{code=$('setup-code').value.trim();await post('check',{});show('s-look')});
['animated','classic'].forEach(look=>$('look-'+look).onclick=run(async()=>{await post('look',{look});show('s-pick')}));
$('key-add').onclick=run(async()=>{
 const o=await post('passkey_options',{});
 const c=await navigator.credentials.create({publicKey:{challenge:unb64u(o.challenge),rp:{id:o.rp_id,name:o.rp_name},user:{id:unb64u(o.user_id),name:'operator',displayName:o.rp_name+' operator'},
  pubKeyCredParams:[{type:'public-key',alg:-7},{type:'public-key',alg:-257}],authenticatorSelection:{residentKey:'preferred',userVerification:'required'},attestation:'none',timeout:120000}});
 const r=c.response;let pk='';try{const k=r.getPublicKey&&r.getPublicKey();if(k)pk=b64u(k)}catch(e){}
 done(await post('passkey_add',{label:$('key-name').value.trim()||'Passkey',credential_id:b64u(c.rawId),client_data_json:b64u(r.clientDataJSON),attestation_object:b64u(r.attestationObject),public_key:pk}))});
$('pw-go').onclick=run(async()=>{if($('pw1').value!==$('pw2').value)throw Error('The two passwords are different');
 const t=await post('password',{password:$('pw1').value});$('pw1').value='';$('pw2').value='';$('totp-secret').textContent=t.secret;$('totp-link').href=t.uri;show('s-totp')});
$('totp-go').onclick=run(async()=>done(await post('totp',{totp:$('totp-code').value.trim()})));
})();'''
def page(open_):
 name=html.escape(store.hub_name())
 body=(f'<h1>Set up {name}</h1>'+OPEN) if open_ else (f'<h1>{name} is set up</h1>'+CLOSED)
 return f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>Set up · {name}</title><link rel="stylesheet" href="assets/consent.css">{LOOK_HEAD}</head><body>{LOOK_LAYER}<main>{body}</main>'+('<script src="setup/app.js"></script>' if open_ else '')+'</body></html>'
