"""The first-run setup page and its script (hubweb/setup_web.py serves them under /oauth/setup). It reuses the sign-in page's stylesheet.
No inline script or style, so it works under the sign-in pages' strict CSP. Like the sign-in page, it follows the portal's look in this browser.
1.106.0: after the setup code, a new hub may start from a saved backup instead (hubstore/start_from.py, docs/start-from-backup.md).
The file goes up in 8 MiB parts (a part sent again after a dropped connection is fine), then the hub opens it, tests it, and restarts into it."""
import html
import store   # the hub's name (hubstore/identity.py)
from hubweb.oauth_page import LOOK_HEAD, LOOK_LAYER
OPEN='''<p>First, create the sign-in that protects this hub. Nothing else opens until you do.</p>
<section id="s-code"><label for="setup-code">Setup code</label><input id="setup-code" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="40">
<p><small>Your install printed it when it started. Lost it? The hub's README says how to show it again on the server.</small></p><button id="code-go" type="button">Continue</button></section>
<section id="s-start" hidden><p>How do you want to start?</p>
<button id="start-fresh" type="button">Start fresh</button><p><small>An empty hub: you create its sign-in next.</small></p>
<button id="start-backup" class="alt" type="button">Start from a saved backup</button><p><small>Move another hub here: every project, revision and stored file, its people, keys, skills, memories and settings, from a backup it made (Settings, Data, Backups).</small></p></section>
<section id="s-backup" hidden><p>Choose the backup file (<b>hub-....sqlite3</b> or <b>hub-....sqlite3.aihb</b>). The hub checks it before anything changes.</p>
<label for="bk-file">Backup file</label><input id="bk-file" type="file" accept=".aihb,.sqlite3">
<label for="bk-key">Recovery key of the hub it came from</label><input id="bk-key" autocomplete="off" spellcheck="false" maxlength="80">
<p><small>Needed when the backup is encrypted (.aihb) or its hub encrypted stored secrets. It is used to open the backup here and is not saved.</small></p>
<button id="bk-go" type="button">Send and check</button> <button id="bk-back" class="alt" type="button">Back</button><p id="bk-progress"></p></section>
<section id="s-backup-ok" hidden><p>This backup passed the full restore test.</p><ul id="bk-summary"></ul>
<label><input id="bk-reset" type="checkbox"> Make a new sign-in here instead of the old hub's</label>
<p><small>Passkeys only work at the web address they were made for. If this hub has a different address, or you do not have the old password and authenticator, tick this: you create a new sign-in after the restart.</small></p>
<button id="bk-use" type="button">Start from this backup</button> <button id="bk-cancel" class="alt" type="button">Use another file</button></section>
<section id="s-wait" hidden><p id="wait-text">The hub is starting again with your backup...</p></section>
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
const show=id=>['s-code','s-start','s-backup','s-backup-ok','s-wait','s-look','s-pick','s-totp'].forEach(s=>$(s).hidden=s!==id);
const busy=on=>document.querySelectorAll('button').forEach(b=>b.disabled=on);
const run=f=>async()=>{busy(true);say('');try{await f()}catch(x){say(x.name==='NotAllowedError'?'Passkey creation was cancelled.':x.message,true)}busy(false)};
const done=d=>{if(!d.done)return;say('Your sign-in is ready. Now sign in with it once...');setTimeout(()=>location.assign(d.redirect),1500)};
const li=t=>{const e=document.createElement('li');e.textContent=t;return e};
const summary=o=>{const u=$('bk-summary'),n=v=>v==null?'?':v;u.replaceChildren(li(`${n(o.projects)} projects, ${n(o.revisions)} revisions, ${n(o.files_checked)} stored files checked`),
 li(`${n(o.people)} people, ${n(o.keys)} computer and app keys, ${n(o.skills)} skills, ${n(o.memories)} memories`),
 li(o.made?`Made ${new Date(o.made*1000).toLocaleString()}${o.hub?' by hub '+o.hub:''}`:'Made before hub 1.104.0 (no label)'),
 li(o.carried==='kept'?'Chat and webhook secrets come along':'Chat app secrets and webhook signing secrets: enter them again after the move'),
 li(o.sign_in.passkeys||o.sign_in.password?`Old sign-in: ${o.sign_in.passkeys} passkeys${o.sign_in.password?', a password and authenticator':''}`:'No sign-in in the backup: you create one after the restart'));
 $('bk-reset').checked=!!o.sign_in.passkeys&&!o.sign_in.password;show('s-backup-ok')};
const after=st=>{const a=st&&st.applied;if(a&&!a.ok)say('The backup was not used: '+a.error,true);else if(a&&a.ok)say('This hub now holds the backup. Create its new sign-in.');show(a&&a.ok?'s-pick':st&&st.opened?'s-backup-ok':st&&st.available?'s-start':'s-look');if(st&&st.opened)summary(st.opened)};
$('code-go').onclick=run(async()=>{code=$('setup-code').value.trim();const d=await post('check',{});after(d.start_from)});
$('start-fresh').onclick=()=>{say('');show('s-look')};$('start-backup').onclick=()=>{say('');show('s-backup')};$('bk-back').onclick=()=>show('s-start');
async function send(f){const p=$('bk-progress');let st=(await post('check',{})).start_from,at=0;
 if(st.sending&&st.sending.name===f.name&&st.sending.size===f.size)at=st.sending.received;else at=(await post('backup_begin',{name:f.name,size:f.size})).received;
 let tries=0;while(at<f.size){const part=f.slice(at,at+8388608);
  try{const r=await fetch('setup/part/'+at,{method:'POST',headers:{'X-Setup-Code':code,'Content-Type':'application/octet-stream'},body:part});const d=await r.json().catch(()=>({}));
   if(!r.ok)throw Object.assign(Error(d.error_description||'The upload failed'),{final:r.status<500});at=d.received;tries=0}
  catch(x){if(x.final||++tries>5)throw x;await new Promise(z=>setTimeout(z,2000*tries))}
  p.textContent=`Sent ${Math.floor(at*100/f.size)}% of ${(f.size/1048576).toFixed(1)} MiB`}
 p.textContent='Opening and testing the backup (this can take a while for a big hub)...'}
$('bk-go').onclick=run(async()=>{const f=$('bk-file').files[0];if(!f)throw Error('Choose the backup file first');
 const st=(await post('check',{})).start_from;if(!(st.sending&&st.sending.received===st.sending.size&&st.sending.name===f.name))await send(f);
 try{let o=await post('backup_open',{recovery_key:$('bk-key').value.trim()});
  while(o&&o.opening){await new Promise(z=>setTimeout(z,3000));const s=(await post('check',{})).start_from;if(s.open_error)throw Error(s.open_error);o=s.opening?o:s.opened;if(!s.opening&&!o)throw Error('The backup did not open: try again')}
  summary(o)}finally{$('bk-progress').textContent=''}});
$('bk-cancel').onclick=run(async()=>{await post('backup_cancel',{});$('bk-file').value='';show('s-backup')});
$('bk-use').onclick=run(async()=>{const reset=$('bk-reset').checked;await post('backup_use',{reset_sign_in:reset});$('bk-key').value='';show('s-wait');
 for(let i=0;i<120;i++){await new Promise(z=>setTimeout(z,3000));let r;try{r=await fetch('setup/check',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code})})}catch(e){continue}
  const d=await r.json().catch(()=>null);if(!d)continue;
  if(r.status===403){$('wait-text').textContent='Done: this hub now holds the backup. Sign in the way you did on the old hub...';setTimeout(()=>location.assign('portal'),2500);return}
  const a=r.ok&&d.start_from&&d.start_from.applied;if(a&&!d.start_from.ready){after(d.start_from);return}}
 $('wait-text').textContent='The hub has not come back yet. If it was started by hand, start it again, then reload this page.'});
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
