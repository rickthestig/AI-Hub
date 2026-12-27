"""The sign-in page a connector sends you to, and its script and stylesheet. Served by oauth_web under /oauth/assets/ because the portal's /static
tree sits behind the SWAG login and this page must load for a browser that has not signed in there. No inline script or style (strict CSP).
The page follows the portal's look in this browser: the same Theme (Auto, Dark, Light), Colours and texture. Its stylesheet uses the
portal's design-token names with style.css's default values (keep them in step), static/palettes.css retints them, and
static/js/theme-boot.js sets the saved choices before the page is drawn; both are served here as assets too."""
import html, urllib.parse
from pathlib import Path
import store   # the hub's name (hubstore/identity.py)
STATIC=Path(__file__).resolve().parents[1]/'static'
CSS=''':root{color-scheme:dark;--bg:#0e1014;--surface:#171b21;--line:#262c35;--line-2:#363e4a;--text:#e9eef4;--muted:#98a4b4;--accent:#a7e8c3;--accent-strong:#c4f5d8;--on-accent:#0f2a1c;--accent-ink:#a7e8c3;--danger:#ff9b9b}
@media (prefers-color-scheme:light){:root:not([data-theme=dark]){color-scheme:light;--bg:#f5f6f8;--surface:#fff;--line:#dfe3e9;--line-2:#cdd3dc;--text:#14181e;--muted:#555f6c;--accent:#1e7a4c;--accent-strong:#166640;--on-accent:#fff;--accent-ink:#17683f;--danger:#b4231b}}
:root[data-theme=light]{color-scheme:light;--bg:#f5f6f8;--surface:#fff;--line:#dfe3e9;--line-2:#cdd3dc;--text:#14181e;--muted:#555f6c;--accent:#1e7a4c;--accent-strong:#166640;--on-accent:#fff;--accent-ink:#17683f;--danger:#b4231b}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:16px;background:var(--bg);color:var(--text);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{width:100%;max-width:25rem;background:var(--surface);border:1px solid var(--line-2);border-radius:14px;padding:24px;box-shadow:0 28px 70px -24px rgb(0 0 0/.45)}
h1{font-size:1.25rem;margin:0 0 4px}p{margin:8px 0;color:var(--muted)}b{color:var(--text)}a{color:var(--accent-ink)}label{display:block;margin:14px 0 4px;font-size:.9rem}
input{width:100%;padding:10px 12px;font:inherit;color:inherit;background:transparent;border:1px solid var(--line-2);border-radius:8px}input:focus-visible,button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
button{width:100%;margin-top:16px;padding:11px;font:inherit;font-weight:600;border-radius:8px;border:1px solid var(--accent);background:var(--accent);color:var(--on-accent);cursor:pointer}button:hover:not(:disabled){background:var(--accent-strong);border-color:var(--accent-strong)}
button.alt{background:transparent;color:var(--text);border-color:var(--line-2)}button.alt:hover:not(:disabled){background:transparent;border-color:var(--accent)}button:disabled{opacity:.6;cursor:wait}hr{border:0;border-top:1px solid var(--line-2);margin:20px 0 4px}
.err{color:var(--danger)}#msg{min-height:1.4em;margin-top:12px}small{color:var(--muted)}
.hub-logo{display:block;height:40px;width:auto;max-width:100%;margin:0 0 16px;object-fit:contain}
.notice{margin:0 0 18px;padding:12px 14px;border:1px solid var(--line-2);border-radius:8px}.notice p{margin:0 0 8px;color:var(--text);white-space:pre-line}.notice p:last-child{margin:0}
a.sso{display:block;margin-top:12px;padding:11px;text-align:center;font-weight:600;text-decoration:none;border-radius:8px;border:1px solid var(--line-2);color:var(--text)}a.sso:hover{border-color:var(--accent)}[hidden]{display:none!important}'''
JS='''(()=>{
const $=id=>document.getElementById(id),yes=$('notice-yes');
if(yes)yes.onclick=()=>{$('after-notice').hidden=false;yes.hidden=true;const next=$('after-notice').querySelector('button,input,a');if(next)next.focus()};
const req=document.body.dataset.req,msg=$('msg');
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
def _static(name):
 """A portal file the sign-in pages share, read once at start (empty if missing: the page then keeps its default look)."""
 try: return (STATIC/name).read_text(encoding='utf-8')
 except OSError: return ''
def _static_bytes(name):
 """The same for a binary file (the PNG tab icons); empty if missing, so the browser falls back to the SVG icon."""
 try: return (STATIC/name).read_bytes()
 except OSError: return b''
ASSETS={'consent.css':(CSS,'text/css'),'consent.js':(JS,'text/javascript'),'palettes.css':(_static('palettes.css'),'text/css'),'theme-boot.js':(_static('js/theme-boot.js'),'text/javascript'),
        'favicon.svg':(_static('favicon.svg'),'image/svg+xml'),'favicon-32.png':(_static_bytes('favicon-32.png'),'image/png'),
        'apple-touch-icon.png':(_static_bytes('apple-touch-icon.png'),'image/png'),
        'person-passkey.js':(_static('js/person-passkey.js'),'text/javascript'),   # 1.332.0: hubweb/invite_web.py's pages
        'keep-place.js':(_static('js/keep-place.js'),'text/javascript')}   # 1.72.0: the sign-in redirect keeps the place after the # (server.py's Guard)
# The portal's look on every page that uses consent.css (these sign-in pages and hubweb/setup_page.py): LOOK_HEAD goes after consent.css in
# <head>, LOOK_LAYER (the texture layer) first in <body>. ICON_HEAD is the tab icon, the same files as the portal's static/favicon.svg,
# favicon-32.png and apple-touch-icon.png (the PNG comes first with its size so browsers that read SVG icons still pick the SVG). Since 1.50.0
# oauth_web serves the owner's own icon under the same names when they set one (Settings, then Name, logo and links; hubweb/app_icons.py).
ICON_HEAD=('<link rel="icon" href="assets/favicon-32.png" sizes="32x32" type="image/png"><link rel="icon" href="assets/favicon.svg" type="image/svg+xml">'
           '<link rel="apple-touch-icon" href="assets/apple-touch-icon.png">')
LOOK_HEAD='<link rel="stylesheet" href="assets/palettes.css"><script src="assets/theme-boot.js"></script>'+ICON_HEAD
LOOK_LAYER='<div class="hub-texture" aria-hidden="true"><i></i></div>'
def logo_tag():
 """The owner's own logo (or, without one, their own icon) at the top of a sign-in page; nothing while the hub uses its own (1.50.0)."""
 b=store.hub_branding()
 if not (b['logo'] or b['icon']): return ''
 src='assets/'+('logo.png' if b['logo'] else 'apple-touch-icon.png')+'?v='+b['version']
 return f'<img class="hub-logo" src="{html.escape(src)}" alt="{html.escape(store.hub_name())}">'
def shell(title,body,req=''):
 return f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><title>{html.escape(title)} · {html.escape(store.hub_name())}</title><link rel="stylesheet" href="assets/consent.css">{LOOK_HEAD}</head><body data-req="{html.escape(req)}">{LOOK_LAYER}<main>{logo_tag()}{body}</main><script src="assets/consent.js"></script></body></html>'
def _factors(methods,cancel=True):
 parts=[]
 if methods['passkey']: parts.append('<button id="passkey" type="button">Sign in with a passkey</button>')
 if methods['password']:
  if methods['passkey']: parts.append('<hr><p>Or use your password</p>')
  parts.append('<form id="pw-form" autocomplete="off"><label for="password">Password</label><input id="password" type="password" autocomplete="current-password" required maxlength="256"><label for="code">Authenticator code</label><input id="code" inputmode="numeric" pattern="[0-9 ]{6,7}" autocomplete="one-time-code" required maxlength="7"><button type="submit">Continue</button></form>')
 if cancel: parts.append('<button id="deny" class="alt" type="button">Cancel</button>')
 parts.append('<div id="msg" role="status" aria-live="polite"></div>')
 return ''.join(parts)
NONE_SET_UP='<p class="err">No sign-in method is set up on this hub yet, so nothing can be approved. In the portal, open <b>Settings</b>, then <b>Sign-in and passkeys</b>, add a passkey or a password, and try again.</p>'
def sso_links(buttons,req='',lead='Or, if the owner added you',more=''):
 """Team sign-in (hub 1.44.0, hubweb/sso_web.py): one link per sign-in provider on a multi-user hub. Plain links (sso-start, next to this
 page), so they work under the pages' Content-Security-Policy. `req`: the connector request a person approves for themselves. On a one-person
 hub the buttons are the owner's own provider (owner: true, hub 1.47.0); more: the rest of their query (&stepup=1, &next=)."""
 if not buttons: return ''
 if any(b.get('owner') for b in buttons): lead='Or use your own sign-in provider'
 extra=('&notice='+store.notice_mark() if store.signin_notice() else '')+(('&req='+urllib.parse.quote(req,safe='')) if req else '')+more
 links=''.join(f'<a class="sso" href="sso-start?p={urllib.parse.quote(b["id"],safe="")}{html.escape(extra)}">Sign in with {html.escape(b["name"])}</a>' for b in buttons)
 return f'<hr><p>{html.escape(lead)}</p>{links}'
def with_notice(body):
 """1.282.0: the owner's use notice (Settings, Security, Sign-in rules) above a page's ways to sign in; when it must be accepted, they show after
 the button. Plain text only. Without the rule the page is what it was."""
 n=store.signin_notice()
 if not n: return body
 box=f'<section class="notice" aria-label="{html.escape(n["title"])}"><p><b>{html.escape(n["title"])}</b></p><p>{html.escape(n["text"])}</p></section>'
 if not n['accept']: return box+body
 return box+f'<button id="notice-yes" type="button">I accept</button><noscript><p class="err">Signing in needs JavaScript.</p></noscript><div id="after-notice" hidden>{body}</div>'
def note(title,text,link='',link_text='',refresh='',error=False):
 """A short page for team sign-in: what happened and where to go next. refresh: go there at once (a page, not a redirect, so the browser
 sends the strict session cookie it was just given)."""
 body=f'<h1>{html.escape(title)}</h1><p class="{"err" if error else ""}">{html.escape(text)}</p>'+(f'<p><a href="{html.escape(link)}">{html.escape(link_text or "Continue")}</a></p>' if link else '')
 page=shell(title,body)
 return page.replace('<head>',f'<head><meta http-equiv="refresh" content="0;url={html.escape(refresh)}">',1) if refresh else page
def consent(req,client_name,redirect_host,methods,buttons=()):
 """The approval form. `client_name` is whatever the connector claimed when it registered, so it is escaped and shown next to where you will be sent.
 buttons: team sign-in providers, so a person on a multi-user hub approves the app for themselves (it becomes their key)."""
 head=f'<h1>Connect to {html.escape(store.hub_name())}</h1><p><b>{html.escape(client_name)}</b> wants to use this hub: read and write projects, memories and skills as a new key you can revoke in the portal.</p><p><small>The app registered itself under that name; you will be sent back to <b>{html.escape(redirect_host)}</b>. Only continue if you started this connection.</small></p>'
 team=sso_links(buttons,req,'Or connect it as yours, if the owner added you')
 if not (methods['password'] or methods['passkey']): return shell('Sign in',with_notice(head+(team or NONE_SET_UP)),req)
 return shell('Sign in',with_notice(head+_factors(methods)+team),req)
SETUP_FIRST='<p>This hub has no sign-in yet. <a href="setup">Create it now</a> with the setup code your install printed.</p>'
BREAK_GLASS='<p><small>Locked out, and no owner can sign in? <a href="break-glass">Use the break-glass code</a>.</small></p>'
def portal(req,methods,stepup=False,setup=False,buttons=(),break_glass=False,next_path='',known=True):
 """The portal's own sign-in page (also used to re-verify before adding a client). buttons: team sign-in providers (never on the step-up page,
 which is the owner's), or on a one-person hub the owner's own provider (owner: true, hub 1.47.0), which the step-up page offers too and which
 comes back to next_path. known: this browser is signed in, so its step-up page needs no notice again (1.282.0). break_glass: link the break-glass page (hub 1.45.0: a sealed code on a multi-user hub; never on the step-up page)."""
 head=f'<h1>Sign in to {html.escape(store.hub_name())}</h1><p>'+('Confirm it is you again to continue: this action admits a new client or changes how you sign in.' if stepup else ('Use your passkey, or your password and authenticator code.' if methods['password'] or not methods['passkey'] else 'Use your passkey.'))+'</p>'
 own=[b for b in buttons if b.get('owner')]
 nxt='&next='+urllib.parse.quote(next_path,safe='/') if isinstance(next_path,str) and next_path else ''
 if stepup: team=sso_links(own,more='&stepup=1'+nxt)
 else: team=sso_links(buttons,more=nxt)+(BREAK_GLASS if break_glass else '')
 if not (methods['password'] or methods['passkey']): return shell('Sign in',with_notice(head+(SETUP_FIRST if setup else (team or NONE_SET_UP))),req)
 return shell('Sign in',(str if stepup and known else with_notice)(head+_factors(methods,cancel=False)+team),req)   # confirming it is you: the notice was there when you signed in
