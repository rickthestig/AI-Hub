"""The pages of an invite link and of signing in with the passkey made from it (hub 1.332.0; docs/invite-links.md; storage: hubstore/invites.py and
hubstore/person_passkeys.py, signatures: hubweb/person_keys.py, the owner's side: hubweb/invite_ops.py, the browser's part: static/js/person-passkey.js).

GET  /oauth/invite            the page an invite opens: the same for everyone. The invite itself stands after the # of the address, which a browser never sends, so
                              no proxy, log or link preview sees it, and nothing is used up by opening the page.
POST /oauth/invite/look       what the invite is (its person, who made it, until when, whether it asks for a code), for whoever holds it
POST /oauth/invite/begin      the code, then a question for the browser's passkey window
POST /oauth/invite/finish     the new passkey: kept, the link used up, and this browser signed in as that person
POST /oauth/invite/refuse     "This is not me": the link ends and the owners are told
GET  /oauth/person            sign in with that passkey later: to the hub, with &req= to approve an app for yourself, with &stepup=1 to confirm it is you.
                              /oauth/sso-start?p=hub:passkey, where the sign-in pages and the step-up window point, comes here.
POST /oauth/person/begin, /oauth/person/finish

Public paths (oauth_web.is_public), each proven by the invite's own 256 bits or by a passkey's signature, never by a key. A POST must come from the hub's own page
(its exact Origin). They answer only on a hub for more than one person, with invite links and the portal's own sign-in on. What is wrong with an invite (unknown,
used, ended, taken back) is one answer; the audit trail says which."""
import html, time, urllib.parse
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
import store
from hubweb import audit_web, oauth_page, oauth_store as o, person_keys as pk, portal_login, sso_web
from hubweb.oauth_web import NOSTORE, _err, _ip, _json, _page

PAGE='/oauth/person'
OFF='Signing in with a passkey of your own is not on here. Ask the hub\'s owner.'
SCRIPT='<script src="assets/person-passkey.js"></script></body>'
def _say(status,text,**more): return JSONResponse(dict(error='refused',error_description=text,**more),status_code=status,headers=NOSTORE)
def _offered():
 if not portal_login.required(): return False
 with store.connect() as c: return store.hub_mode(c)=='multi' and store.pk_on(c)
def _shell(title,body): return oauth_page.shell(title,body).replace('</body>',SCRIPT,1)
async def _asked(request):
 if request.headers.get('origin')!=o.ORIGIN: raise o.OAuthError('invalid_request','Open this page at the hub\'s own address',403)
 return await _json(request)
def _answers(op,refused=403):
 """A handler of these pages: note it for the audit trail, turn every refusal into one short answer, and say nothing while links are off."""
 def wrap(fn):
  async def run(request):
   audit_web.note(request,op,kind='sign-in')
   try:
    data=await _asked(request)
    if not await run_in_threadpool(_offered): audit_web.refuse(request,'invite links or the portal\'s own sign-in are off'); return _say(404,store.INV_GONE if op.startswith('invite') else OFF,gone=True)
    return await fn(request,data)
   except store.InviteRefused as e: audit_web.refuse(request,e.why); return _say(refused,str(e),gone=str(e)==store.INV_GONE or 'last try' in str(e))
   except pk.PasskeyRefused as e: audit_web.refuse(request,e.why); return _say(403,str(e))
   except store.SSORefused as e: audit_web.refuse(request,e.why); return _say(403,str(e))
   except o.OAuthError as e: return _err(e)
   except (ValueError,RecursionError): audit_web.refuse(request,'what was sent cannot be read'); return _say(400,'That did not work. Try again.')
  return run
 return wrap
def _who_here(request):
 """Who this browser is signed in as now, for the invite's page: opening somebody's invite on your own browser is easily done."""
 token=portal_login.cookie_value(dict(request.headers.raw))
 if not token: return ''
 if portal_login.session(token)[0]: return "the hub's own account"
 p=store.sso_session(token); return p['name'] if p else ''
def _sign_in(request,user,passkey):
 """A browser session for a person whose passkey just answered, in place of whoever was signed in here: (cookie value, where they land)."""
 token,key=store.sso_session_create(user,store.PASSKEY,passkey=passkey); old=portal_login.cookie_value(dict(request.headers.raw))
 if old: portal_login.end_session(old); store.sso_session_end(old)
 admin=bool(store.admin_role_of(user)); call=audit_web.of(request.scope)
 if call: call.key=key
 return token,o.ISSUER+('/' if admin else sso_web.ME),admin
def _with_cookie(response,token):
 response.set_cookie(portal_login.COOKIE,token,max_age=store.SSO_ABSOLUTE,path=portal_login.PREFIX or '/',httponly=True,secure=True,samesite='strict'); return response

# ---- the invite ----------------------------------------------------------------------------------------------------------------------------------
async def invite_page(request):
 hub=html.escape(await run_in_threadpool(store.hub_name))
 body=(f'<h1>Join {hub}</h1><div id="iv" aria-live="polite"><p id="iv-text">Checking your invite...</p></div>'
  '<form id="iv-form" autocomplete="off" hidden><div id="iv-code-box" hidden><label for="iv-code">The code you were told</label><input id="iv-code" inputmode="numeric" autocomplete="one-time-code" maxlength="9" pattern="[0-9 ]{6,9}"></div>'
  '<button type="submit" id="iv-go">Make my passkey</button><button type="button" class="alt" id="iv-no">This is not me</button></form>'
  '<div id="msg" role="status" aria-live="polite"></div><a id="iv-open" class="sso" hidden href="portal">Open the hub</a>'
  '<noscript><p class="err">Joining needs JavaScript.</p></noscript>')
 return _page(_shell('Join',await run_in_threadpool(oauth_page.with_notice,body)))
def _token(data): return data.get('invite') if isinstance(data.get('invite'),str) else ''
@_answers('invite_opened',404)
async def invite_look(request,data):
 got=await run_in_threadpool(store.invite_look,_token(data)); audit_web.note(request,'invite_opened',got['name'],kind='sign-in')
 return JSONResponse(dict(name=got['name'],by=got['by'],role=got['role'],projects=got['projects'],minutes=max(1,int((got['expires']-time.time())//60)),code=got['code'],kind=got['kind'],
  here=await run_in_threadpool(_who_here,request)),headers=NOSTORE)
@_answers('invite_code')
async def invite_begin(request,data):
 got=await run_in_threadpool(store.invite_code,_token(data),data.get('code','')); audit_web.note(request,'invite_code',got['name'],kind='sign-in')
 ask,challenge=await run_in_threadpool(store.pk_ask,'join',got['user'],got['id'])
 return JSONResponse(await run_in_threadpool(pk.create_options,ask,challenge,got['user'],got['name']),headers=NOSTORE)
@_answers('invite_joined')
async def invite_finish(request,data):
 q=await run_in_threadpool(pk.asked,data,'join'); cred,key=await run_in_threadpool(pk.new_passkey,q,data)
 before=await run_in_threadpool(store.admins_snapshot)
 got=await run_in_threadpool(store.invite_join,_token(data),q['ref'],data.get('label') or 'From the invite',cred,key,_ip(request))
 audit_web.note(request,'invite_joined',got['name'],kind='sign-in',person=got['name'])
 await run_in_threadpool(store.admins_changed,before,'an invite link'); token,home,_=await run_in_threadpool(_sign_in,request,got['user'],got['passkey'])
 return _with_cookie(JSONResponse(dict(joined=True,name=got['name'],redirect=home,address=o.ISSUER),headers=NOSTORE),token)
@_answers('invite_refused')
async def invite_no(request,data):
 got=await run_in_threadpool(store.invite_refuse,_token(data)); audit_web.note(request,'invite_refused',got['name'],kind='sign-in')
 return JSONResponse(dict(ended=True),headers=NOSTORE)

# ---- signing in later ----------------------------------------------------------------------------------------------------------------------------
async def person_page(request):
 q=request.query_params; rid=q.get('req',''); stepup=q.get('stepup')=='1'; nxt=sso_web._next(q.get('next',''))
 if not await run_in_threadpool(_offered): return sso_web._note('Cannot sign in',OFF,404)
 if not rid and not stepup and not store.notice_seen(q.get('notice','')) and await run_in_threadpool(store.signin_notice):   # as sso_start: the use notice comes first
  return Response(status_code=302,headers={**NOSTORE,'Location':o.ISSUER+'/oauth/portal'+('?next='+urllib.parse.quote(nxt,safe='/') if nxt else '')})
 hub=html.escape(await run_in_threadpool(store.hub_name)); title,text,go=f'Sign in to {hub}','<p>Use the passkey you made when you joined.</p>','Use my passkey'
 if rid:
  req=await run_in_threadpool(o.get_request,rid)
  if not req or o.is_portal(req): return sso_web._note('Cannot connect','This connection request expired. Start again from your app.',400)
  app=((await run_in_threadpool(o.get_client,req['client_id'])) or {}).get('name') or 'An app'; host=urllib.parse.urlsplit(req['redirect_uri']).netloc
  title=f'Connect to {hub}'; go='Connect it with my passkey'
  text=(f'<p><b>{html.escape(app)}</b> wants to use this hub as you: read and change what you may, with a key you can take back on your page.</p>'
        f'<p><small>The app gave itself that name; you will be sent back to <b>{html.escape(host)}</b>. Only go on if you started this connection.</small></p>')
 elif stepup:
  who=await run_in_threadpool(store.sso_session,portal_login.cookie_value(dict(request.headers.raw)))
  if not who or who['provider']!=store.PASSKEY: return sso_web._note('Sign in first','Your session ended. Sign in again.',401)
  title='Confirm it is you'; text=f'<p>You are signed in as <b>{html.escape(who["name"])}</b>. This step needs your passkey again.</p>'
 body=(f'<h1>{title}</h1>{text}<div id="pp" data-req="{html.escape(rid)}" data-stepup="{"1" if stepup and not rid else ""}" data-next="{html.escape(nxt)}"></div><button id="pp-go" type="button">{go}</button>'
  '<div id="msg" role="status" aria-live="polite"></div>'+('' if stepup or rid else '<p><small>Lost your passkey? Only the hub\'s owner can let you back in, with a new link.</small></p>'))
 if rid and not store.notice_seen(q.get('notice','')): body=await run_in_threadpool(oauth_page.with_notice,body)
 return _page(_shell('Sign in',body))
@_answers('sign_in')
async def person_begin(request,data):
 call=audit_web.of(request.scope); rid=data.get('req') or ''; user=''
 if rid:
  req=await run_in_threadpool(o.get_request,rid if isinstance(rid,str) else '')
  if not req or o.is_portal(req): raise pk.PasskeyRefused('This connection request expired. Start again from your app.','the connection request expired')
  purpose,ref='connector',rid
 elif data.get('stepup'):
  token=portal_login.cookie_value(dict(request.headers.raw)); who=await run_in_threadpool(store.sso_session,token)
  if not who or who['provider']!=store.PASSKEY: raise pk.PasskeyRefused('Your session ended. Sign in again.','no passkey session to confirm')
  purpose,ref,user='stepup',store.sso_session_ref(token)+' '+sso_web._next(data.get('next','')),who['user']
 else: purpose,ref='portal',sso_web._next(data.get('next',''))
 ask,challenge=await run_in_threadpool(store.pk_ask,purpose,user,ref)
 if call: call.op=''   # only the answer is worth a line in the audit trail
 return JSONResponse(await run_in_threadpool(pk.get_options,ask,challenge,user),headers=NOSTORE)
def _may(user):
 with store.connect() as c: return store.pk_refusal(c,user)
def _still(user,passkey):
 """After an app was approved: whether that passkey still counts. Taking one away withdraws the approvals it finds, so one made a moment later is withdrawn here."""
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not store.pk_refusal(c,user) and c.execute('SELECT 1 FROM person_passkeys WHERE id=? AND user=?',(passkey,user)).fetchone(): return True
  store.person_codes_gone(c,user); return False
@_answers('sign_in')
async def person_finish(request,data):
 audit_web.note(request,'sign_in','portal',kind='sign-in',method='own passkey')
 q=await run_in_threadpool(pk.asked,data,'portal','connector','stepup'); row=await run_in_threadpool(pk.signed_by,q,data); user=row['user']; call=audit_web.of(request.scope)
 who=await run_in_threadpool(store.pk_person,user)
 if call: call.detail['person']=who
 no=await run_in_threadpool(_may,user)
 if no: raise pk.PasskeyRefused('You cannot sign in with this passkey any more. Ask the hub\'s owner.',f'{who}: {no}')
 if q['purpose']=='connector':
  if call: call.target='an app'; call.detail['for']='connecting an app'
  url=await run_in_threadpool(o.approve,q['ref'],user)
  if not await run_in_threadpool(_still,user,row['id']): raise pk.PasskeyRefused('You cannot sign in with this passkey any more. Ask the hub\'s owner.',f'{who}: the passkey went meanwhile')
  return JSONResponse(dict(redirect=url),headers=NOSTORE)
 if q['purpose']=='stepup':
  if call: call.detail['for']='portal (confirming it is you)'
  ref,_,nxt=q['ref'].partition(' ')
  if not await run_in_threadpool(store.sso_session_refresh,ref,user): raise pk.PasskeyRefused('Your session ended. Sign in again.','confirmed, but the session is gone')
  return JSONResponse(dict(redirect=o.ORIGIN+nxt if nxt else o.ISSUER+('/' if await run_in_threadpool(store.admin_role_of,user) else sso_web.ME)),headers=NOSTORE)
 token,home,admin=await run_in_threadpool(_sign_in,request,user,row['id']); nxt=q['ref']
 if nxt and sso_web.lands(nxt,admin): home=o.ORIGIN+nxt
 return _with_cookie(JSONResponse(dict(redirect=home),headers=NOSTORE),token)

ROUTES=[Route('/oauth/invite',invite_page,methods=['GET']),Route('/oauth/invite/look',invite_look,methods=['POST']),Route('/oauth/invite/begin',invite_begin,methods=['POST']),
 Route('/oauth/invite/finish',invite_finish,methods=['POST']),Route('/oauth/invite/refuse',invite_no,methods=['POST']),
 Route(PAGE,person_page,methods=['GET']),Route(PAGE+'/begin',person_begin,methods=['POST']),Route(PAGE+'/finish',person_finish,methods=['POST'])]
