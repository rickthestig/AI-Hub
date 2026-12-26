"""The break-glass page (hub 1.45.0; storage and checks: hubstore/admins.py).

GET  /oauth/break-glass   the form: the sealed code (one box, or two when it was sealed in two parts)
POST /oauth/break-glass   checks the code. Right: the browser is signed in as the hub's own account for one hour (admins.BG_SESSION), fresh
                          the whole hour so it can enrol a new passkey or password; the code is spent. Wrong: the try is recorded.
A public path (oauth_web.is_public): it must load for someone locked out. It works only on a multi-user hub with portal sign-in on and a code
sealed; the sign-in page links it only then (admins.break_glass_offered). A plain form (no script), so it has its own Content-Security-Policy
that lets the form post back here. The code is never kept: only its HMAC was stored when it was sealed. Every use and every wrong try goes to
the audit trail (op break_glass, a sign-in) and raises an alert; the session's calls are recorded as the "Break-glass account" (server.py)."""
import html, urllib.parse
from starlette.concurrency import run_in_threadpool
from starlette.responses import HTMLResponse
from starlette.routing import Route
import store
from hubweb import audit_web, oauth_page, oauth_store as o, portal_login
from hubweb.oauth_web import NOSTORE

PATH='/oauth/break-glass'
CSP="default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
def _page(page,status=200):
 return HTMLResponse(page,status_code=status,headers={**NOSTORE,'Content-Security-Policy':CSP,'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'})
def _form(parts,error=''):
 boxes=''.join(f'<label for="code{i}">{"Code" if parts==1 else ("First part" if i==1 else "Second part")}</label>'
               f'<input id="code{i}" name="code{i}" autocomplete="off" autocapitalize="characters" spellcheck="false" required maxlength="200">' for i in range(1,parts+1))
 body=(f'<h1>Break-glass sign-in</h1><p>For when no owner of {html.escape(store.hub_name())} can sign in. It signs this browser in as the hub\'s own '
       'account for one hour, so you can add a new passkey or password. The code works once. Every owner and admin is alerted, and the audit trail '
       'records what is done.</p>'+(f'<p class="err" role="alert">{html.escape(error)}</p>' if error else '')+
       f'<form method="post" action="break-glass" autocomplete="off">{boxes}<button type="submit">Use the break-glass code</button></form>'
       '<p><small><a href="portal">Back to sign-in</a></small></p>')
 return oauth_page.shell('Break-glass sign-in',oauth_page.with_notice(body))
def _closed(text,status=403):
 return _page(oauth_page.note('Break-glass sign-in',text,o.ISSUER+'/oauth/portal','Back to sign-in',error=True),status)
def _ready():
 """'' when the page may take a code, else why not."""
 if not portal_login.required(): return "Portal sign-in is off on this hub, so the proxy's login in front of it is the way in."
 if not store.break_glass_offered(): return 'There is no break-glass code to use on this hub (none is sealed, it was used already, or this is a one-person hub).'
 return ''
async def break_glass_page(request):
 why=await run_in_threadpool(_ready)
 if why: return _closed(why,404)
 status=await run_in_threadpool(store.break_glass_status)
 return _page(_form(status.get('parts') or 1))
async def break_glass_post(request):
 audit_web.note(request,'break_glass','portal',method='break-glass')
 if request.headers.get('origin') not in (None,o.ORIGIN):
  audit_web.refuse(request,'bad origin'); return _closed('This form must be sent from the hub\'s own page.',403)
 why=await run_in_threadpool(_ready)
 if why: audit_web.refuse(request,why); return _closed(why,404)
 body=b''
 async for chunk in request.stream():
  body+=chunk
  if len(body)>4096: audit_web.refuse(request,'request too large'); return _closed('That request is too large.',413)
 form=urllib.parse.parse_qs(body.decode('utf-8','replace'),keep_blank_values=True)
 parts=[form.get(f'code{i}',[''])[0] for i in (1,2) if f'code{i}' in form]
 call=audit_web.of(request.scope)
 try: sealed=await run_in_threadpool(store.break_glass_use,parts,call.address if call else '')
 except store.BreakGlassRefused as e:
  audit_web.refuse(request,e.why)
  status=await run_in_threadpool(store.break_glass_status)
  if status.get('state')!='sealed': return _closed(str(e),403)
  return _page(_form(status.get('parts') or 1,str(e)),403)
 token=await run_in_threadpool(portal_login.create_session,store.BG_SESSION)
 await run_in_threadpool(store.break_glass_session_add,token)
 old=portal_login.cookie_value(dict(request.headers.raw))
 if old: await run_in_threadpool(portal_login.end_session,old); await run_in_threadpool(store.sso_session_end,old)
 if call:
  call.key='web'; call.key_label='Break-glass account'; call.throttle=False
  call.detail['sealed_by']=str(sealed.get('sealed_by',''))[:120]
 portal=o.ISSUER+'/'
 response=_page(oauth_page.note('Signed in with break-glass','You are signed in as the hub\'s own account for one hour. Add a new passkey or password '
  'now (Settings, Sign-in and passkeys), then have an owner check the audit trail and acknowledge this use.',portal,'Open the portal',refresh=portal))
 response.set_cookie(portal_login.COOKIE,token,max_age=store.BG_SESSION,path=portal_login.PREFIX or '/',httponly=True,secure=True,samesite='strict')
 return response

ROUTES=[Route(PATH,break_glass_page,methods=['GET']),Route(PATH,break_glass_post,methods=['POST'])]
