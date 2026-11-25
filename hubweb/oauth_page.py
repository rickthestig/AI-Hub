"""The sign-in page a connector sends you to, and its script and stylesheet. Served by oauth_web under /oauth/assets/ because the portal's /static
tree sits behind the SWAG login and this page must load for a browser that has not signed in there. No inline script or style (strict CSP)."""
import html
CSS=''':root{color-scheme:light dark;--bg:#f5f7fa;--card:#fff;--text:#14181f;--muted:#586374;--line:#cfd6e0;--accent:#1f6f4a;--on:#fff;--err:#b3261e}
@media (prefers-color-scheme:dark){:root{--bg:#0e1014;--card:#171b21;--text:#e9eef4;--muted:#98a4b4;--line:#363e4a;--accent:#a7e8c3;--on:#0f2a1c;--err:#ff9b9b}}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:16px;background:var(--bg);color:var(--text);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{width:100%;max-width:25rem;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:24px}
h1{font-size:1.25rem;margin:0 0 4px}p{margin:8px 0;color:var(--muted)}b{color:var(--text)}label{display:block;margin:14px 0 4px;font-size:.9rem}
input{width:100%;padding:10px 12px;font:inherit;color:inherit;background:transparent;border:1px solid var(--line);border-radius:8px}input:focus-visible,button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
button{width:100%;margin-top:16px;padding:11px;font:inherit;font-weight:600;border-radius:8px;border:1px solid var(--accent);background:var(--accent);color:var(--on);cursor:pointer}
button.alt{background:transparent;color:var(--text);border-color:var(--line)}button:disabled{opacity:.6;cursor:wait}hr{border:0;border-top:1px solid var(--line);margin:20px 0 4px}
.err{color:var(--err)}#msg{min-height:1.4em;margin-top:12px}small{color:var(--muted)}'''
JS='''(()=>{
const $=id=>document.getElementById(id),req=document.body.dataset.req,msg=$('msg');
const say=(t,bad)=>{msg.textContent=t;msg.className=bad?'err':''};
const b64u=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=+$/,'');
const unb64u=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-s.length%4)%4)),c=>c.charCodeAt(0));
async function post(path,body){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.error_description||'Sign-in failed');return d}
const go=d=>{say('Approved. Returning to the app...');location.assign(d.redirect)};
const busy=on=>document.querySelectorAll('button').forEach(b=>b.disabled=on);
const pw=$('pw-form');if(pw)pw.onsubmit=async e=>{e.preventDefault();busy(true);say('Checking...');try{go(await post('signin/password',{req,password:$('password').value,code:$('code').value}))}catch(x){say(x.message,true);$('password').value='';$('code').value='';busy(false)}};
const pk=$('passkey');if(pk)pk.onclick=async()=>{busy(true);say('Waiting for your passkey...');try{
 const o=await post('signin/passkey/begin',{req});
 const c=await navigator.credentials.get({publicKey:{challenge:unb64u(o.challenge),rpId:o.rp_id,userVerification:'required',timeout:120000,allowCredentials:o.allow.map(id=>({type:'public-key',id:unb64u(id)}))}});
 const r=c.response;go(await post('signin/passkey/finish',{req,id:b64u(c.rawId),client_data_json:b64u(r.clientDataJSON),authenticator_data:b64u(r.authenticatorData),signature:b64u(r.signature)}))
}catch(x){say(x.name==='NotAllowedError'?'Passkey sign-in was cancelled.':x.message,true);busy(false)}};
const no=$('deny');if(no)no.onclick=async()=>{busy(true);try{go(await post('signin/deny',{req}))}catch(x){say(x.message,true);busy(false)}};
})();'''
ASSETS={'consent.css':(CSS,'text/css'),'consent.js':(JS,'text/javascript')}
def shell(title,body,req=''):
 return f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{html.escape(title)} · AI Hub</title><link rel="stylesheet" href="assets/consent.css"></head><body data-req="{html.escape(req)}"><main>{body}</main><script src="assets/consent.js"></script></body></html>'
def _factors(methods,cancel=True):
 parts=[]
 if methods['passkey']: parts.append('<button id="passkey" type="button">Sign in with a passkey</button>')
 if methods['password']:
  if methods['passkey']: parts.append('<hr><p>Or use your password</p>')
  parts.append('<form id="pw-form" autocomplete="off"><label for="password">Password</label><input id="password" type="password" autocomplete="current-password" required maxlength="256"><label for="code">Authenticator code</label><input id="code" inputmode="numeric" pattern="[0-9 ]{6,7}" autocomplete="one-time-code" required maxlength="7"><button type="submit">Continue</button></form>')
 if cancel: parts.append('<button id="deny" class="alt" type="button">Cancel</button>')
 parts.append('<div id="msg" role="status" aria-live="polite"></div>')
 return ''.join(parts)
NONE_SET_UP='<p class="err">No sign-in method is set up on this hub yet, so nothing can be approved. Open the portal, run <b>Connector sign-in</b> setup, then try again.</p>'
def consent(req,client_name,redirect_host,methods):
 """The approval form. `client_name` is whatever the connector claimed when it registered, so it is escaped and shown next to where you will be sent."""
 head=f'<h1>Connect to AI Hub</h1><p><b>{html.escape(client_name)}</b> wants to use your AI Hub: read and write projects, memories and skills as a new key you can revoke in the portal.</p><p><small>The app registered itself under that name; you will be sent back to <b>{html.escape(redirect_host)}</b>. Only continue if you started this connection.</small></p>'
 if not (methods['password'] or methods['passkey']): return shell('Sign in',head+NONE_SET_UP,req)
 return shell('Sign in',head+_factors(methods),req)
SETUP_FIRST='<p>This hub has no sign-in yet. <a href="setup">Create it now</a> with the setup code your install printed.</p>'
def portal(req,methods,stepup=False,setup=False):
 """The portal's own sign-in page (also used to re-verify before adding a client)."""
 head='<h1>Sign in to AI Hub</h1><p>'+('Confirm it is you again to continue: this action admits a new client or changes how you sign in.' if stepup else 'Use your passkey, or your password and authenticator code.')+'</p>'
 if not (methods['password'] or methods['passkey']): return shell('Sign in',head+(SETUP_FIRST if setup else NONE_SET_UP),req)
 return shell('Sign in',head+_factors(methods,cancel=False),req)
