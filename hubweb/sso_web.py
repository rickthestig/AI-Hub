"""Team sign-in's pages (hub 1.44.0; storage: hubstore/sso.py, protocol: hubweb/oidc.py, operations: hubweb/sso_ops.py).

GET /oauth/sso-start?p=<provider>   sends the browser to the provider (authorization code, PKCE, nonce, state). With &req=<id> a person approves
                                     an app's connection for themselves (the consent page's team links); with &stepup=1 a signed-in person
                                     confirms it is them again before a step that admits a client or decides for others.
GET /oauth/sso-callback             where the provider sends the browser back: the request is taken (once, only in the browser that started
                                     it: a binding cookie), the ID token checked, the person found or created and their groups applied. Then a
                                     browser session (the portal's cookie, a person's session), a fresher one (step-up), or the app's code.
Both are public paths (oauth_web.is_public): each is protected by its own state, binding cookie and the provider's signature, never by a key.
Every sign-in, and every one refused, goes to the audit trail (sign_in, method sso).

person_auth is the Guard's view: the person a request's session cookie signs in, with their hub admin role (1.45.0), or None. A hub admin
lands on the portal after signing in; everyone else on their page. Team sign-in works only while the portal's own sign-in
is on (portal_login.required): with only the proxy's login in front of the portal, everyone past it is the owner.

A one-person hub (hub 1.47.0) has no team: there a provider signs in only the account its owner linked (hubstore/sso.py, sso_owner_*), and that
sign-in is the owner's own portal session (portal_login.create_session), the owner's step-up, or the owner approving an app. &link=1 links the
account, only from a fresh portal session. &next= (a path under the hub) is where the owner lands, as on the portal's own sign-in page."""
import urllib.parse
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response
from starlette.routing import Route
import store
from hubweb import audit_web, oauth_page, oauth_store as o, oidc, portal_login
from hubweb.oauth_web import NOSTORE, _page
from hubweb.sso_ops import CALLBACK

BINDING='__Secure-aihub_sso'   # ties a sign-in to the browser that started it (SameSite=Lax: it must come back with the provider's redirect)
ME='/me'
def _redirect_uri(): return o.ISSUER+CALLBACK
def _binding_path(): return (portal_login.PREFIX or '')+'/oauth/'
def person_auth(headers):
 """For the Guard: {user, name, key, provider, fresh, refused} for a person's browser session (hubstore/sso.sso_session), or None. None while
 portal sign-in is off: then only the proxy's login stands in front of the portal and it lets in the owner alone."""
 token=portal_login.cookie_value(headers)
 return store.admin_person(token,store.idle_from(headers.get(b'x-ai-idle'))) if token and portal_login.required() else None   # admin_person: sso_session plus the person's admin role (1.45.0)
def _note(title,text,status=400,link='',link_text=''):
 return _page(oauth_page.note(title,text,link or o.ISSUER+'/oauth/portal',link_text or 'Back to sign-in',error=True),status)

def _next(value):
 """A path under the hub to land on after the owner's sign-in (as oauth_store.begin_portal allows), or ''. Short, so it fits beside a session ref."""
 ok=isinstance(value,str) and value.startswith(o.PREFIX+'/') and '//' not in value[len(o.PREFIX):] and len(value)<=130 and value.isprintable() and not any(ch in value for ch in '\\"<> ')
 return value if ok else ''
def lands(nxt,is_admin):
 """Whether a person who signs in lands on this path: an admin on any page of the hub, everyone else on their own page and the pages under /static."""
 return is_admin or nxt==o.PREFIX+ME or nxt.startswith((o.PREFIX+ME+'#',o.PREFIX+ME+'?',o.PREFIX+'/static/'))
async def _owner_start(request,pid,rid,stepup,link):
 """A one-person hub: the purpose and ref of the owner's own sign-in, or a page saying why not (hub 1.47.0)."""
 token=portal_login.cookie_value(dict(request.headers.raw)); nxt=_next(request.query_params.get('next',''))
 if link:
  valid,fresh=await run_in_threadpool(portal_login.session,token)
  if not valid: return None,None,_note('Sign in first','Sign in to the portal with your passkey or password, then link your account from Sign-in and passkeys.',401)
  if not fresh: return None,None,_note('Confirm it is you first','Linking a new way to sign in needs a sign-in from the last few minutes. Confirm it is you, then press Link again.',403,
                                       o.ISSUER+'/oauth/portal?stepup=1&next='+o.PREFIX+'/static/login-setup.html%23sso','Confirm it is you')
  try: await run_in_threadpool(store.sso_owner_check,pid)
  except ValueError as e: return None,None,_note('Cannot link',str(e),403)
  return 'owner_link',portal_login.session_ref(token),None
 if not await run_in_threadpool(store.sso_owner_linked,pid): return None,None,_note('Cannot sign in','This sign-in option is not available on this hub.',404)
 if rid:
  req=await run_in_threadpool(o.get_request,rid)
  if not req or o.is_portal(req): return None,None,_note('Cannot connect','This connection request expired. Start again from your app.',400)
  return 'connector',rid,None
 if stepup:
  if not (await run_in_threadpool(portal_login.session,token))[0]: return None,None,_note('Sign in first','Your session ended. Sign in again.',401)
  return 'owner_stepup',portal_login.session_ref(token)+' '+nxt,None
 return 'portal',nxt,None
async def sso_start(request):
 q=request.query_params; pid=q.get('p',''); rid=q.get('req',''); stepup=q.get('stepup')=='1'; link=q.get('link')=='1'
 if pid==store.PASSKEY:   # 1.332.0: no provider: the passkey somebody made from their invite link (hubweb/invite_web.py)
  keep={k:q[k] for k in ('req','stepup','next','notice') if q.get(k)}
  return Response(status_code=302,headers={**NOSTORE,'Location':o.ISSUER+'/oauth/person'+('?'+urllib.parse.urlencode(keep) if keep else '')})
 cfg=await run_in_threadpool(store.sso_provider_config,pid)
 if not cfg: return _note('Cannot sign in','This sign-in option is not available on this hub.',404)
 one=await run_in_threadpool(store.sso_one_person)
 if not await run_in_threadpool(portal_login.required):
  return _note('Cannot sign in yet',('Signing in with your own provider needs the portal\'s own sign-in turned on (Sign-in and passkeys, Portal sign-in).' if one else
                                     'Team sign-in needs the hub\'s own portal sign-in turned on. Ask the hub\'s owner.'),403)
 ref=''
 if not rid and not stepup and not link and not store.notice_seen(q.get('notice','')) and await run_in_threadpool(store.signin_notice):   # 1.282.0: the use notice comes before any sign-in, also for a saved link to this address
  return Response(status_code=302,headers={**NOSTORE,'Location':o.ISSUER+'/oauth/portal'+('?next='+urllib.parse.quote(_next(q.get('next','')),safe='/') if _next(q.get('next','')) else '')})
 if one:
  purpose,ref,refused=await _owner_start(request,pid,rid,stepup,link)
  if refused: return refused
 elif link: return _note('Cannot link','On a hub for more than one person the hub\'s own account signs in with its passkey or password. People sign in with team sign-in.',403)
 elif rid:
  req=await run_in_threadpool(o.get_request,rid)
  if not req or o.is_portal(req): return _note('Cannot connect','This connection request expired. Start again from your app.',400)
  purpose,ref='connector',rid
 elif stepup:
  token=portal_login.cookie_value(dict(request.headers.raw)); who=await run_in_threadpool(store.sso_session,token)
  if not who or who['provider']!=pid: return _note('Sign in first','Your session ended. Sign in again.',401)
  purpose,ref='stepup',store.sso_session_ref(token)+' '+_next(q.get('next',''))   # next: the page (and #view) to come back to (hub 1.53.0)
 else: purpose,ref='portal',_next(q.get('next',''))
 try: doc=await run_in_threadpool(oidc.discover,cfg['issuer'])
 except oidc.OIDCError as e: return _note('Cannot sign in',str(e),502)
 state,nonce,verifier,binding=await run_in_threadpool(store.sso_request_begin,pid,purpose,ref)
 is_stepup=purpose in ('stepup','owner_stepup')
 response=Response(status_code=302,headers={**NOSTORE,'Location':oidc.auth_url(cfg,doc,_redirect_uri(),state,nonce,verifier,'login' if is_stepup else '',0 if is_stepup else None)})
 response.set_cookie(BINDING,binding,max_age=store.SSO_REQUEST_SECONDS,path=_binding_path(),httponly=True,secure=True,samesite='lax')
 return response

def _refused(request,why,title,text,status=403,link='',link_text=''):
 audit_web.refuse(request,why)
 response=_note(title,text,status,link,link_text); response.delete_cookie(BINDING,path=_binding_path()); return response
async def sso_callback(request):
 q=request.query_params
 audit_web.note(request,'sign_in','portal',method='sso')
 req=await run_in_threadpool(store.sso_request_take,q.get('state',''),request.cookies.get(BINDING,''))
 if not req: return _refused(request,'sign-in request unknown, expired, used or started in another browser','Sign-in expired','This sign-in expired or was started in another browser. Start again.',400)
 cfg=await run_in_threadpool(store.sso_provider_config,req['provider'])
 if not cfg: return _refused(request,'provider off or removed','Cannot sign in','This sign-in option is not available on this hub.',404)
 call=audit_web.of(request.scope)
 if call:
  call.detail['provider']=cfg['name']
  if req['purpose']=='connector': call.target='an app'; call.detail['for']='connecting an app'
  if req['purpose']=='stepup': call.detail['for']='portal (confirming it is you)'
 if q.get('error'): return _refused(request,'the provider answered '+q['error'][:60],'Not signed in',f"{cfg['name']} did not sign you in.",403)
 if q.get('iss') and q['iss']!=cfg['issuer']: return _refused(request,'the answer came from another issuer','Cannot sign in','The answer came from another sign-in provider.',400)
 is_stepup=req['purpose'] in ('stepup','owner_stepup')
 try: claims=await run_in_threadpool(oidc.claims_for,cfg,q.get('code'),req['verifier'],req['nonce'],_redirect_uri(),oidc.FRESH_AUTH_MAX if is_stepup else None)
 except oidc.OIDCError as e: return _refused(request,str(e),'Cannot sign in',str(e),502)
 if req['purpose'] in OWNER_PURPOSES or await run_in_threadpool(store.sso_one_person): return await _owner_callback(request,req,cfg,claims,call)
 before=await run_in_threadpool(store.admins_snapshot)   # 1.45.0: a provider's group rules can make or unmake a hub admin
 try: who=await run_in_threadpool(store.sso_resolve,req['provider'],claims)
 except store.SSORefused as e: return _refused(request,e.why,'Not let in',str(e),403)
 await run_in_threadpool(store.admins_changed,before,f"Team sign-in ({cfg['name']})",'',call.address if call else '',who.get('changes') or ())
 is_admin=bool(await run_in_threadpool(store.admin_role_of,who['user']))
 home=o.ISSUER+('/' if is_admin else ME)   # a hub admin lands on the portal, everyone else on their page
 if call:
  call.detail['person']=who['name']
  if who['changes']: call.detail['changes']='; '.join(who['changes'])[:200]
 if req['purpose']=='connector':
  try: url=await run_in_threadpool(o.approve,req['ref'],who['user'])
  except o.OAuthError as e: return _refused(request,e.description,'Cannot connect',e.description,400)
  response=Response(status_code=302,headers={**NOSTORE,'Location':url})
 elif req['purpose']=='stepup':
  ref,_,nxt=req['ref'].partition(' ')   # a request from before hub 1.53.0 holds the session ref alone
  if not await run_in_threadpool(store.sso_session_refresh,ref,who['user'],oidc.fresh_until(claims,store.SSO_FRESH)):
   return _refused(request,f"{who['name']} confirmed, but the session is gone or another person's",'Sign in again','You signed in as someone else, or your session ended. Sign in again.',403,o.ISSUER+'/oauth/portal')
  back=o.ORIGIN+nxt if _next(nxt) else home   # the page the change was made on, with its #view
  response=_page(oauth_page.note('Confirmed','Make the change again.',back,'Back to where you were' if back!=home else 'Back to the portal' if home.endswith('/') else 'Back to your page',refresh=back))
 else:
  token,key=await run_in_threadpool(store.sso_session_create,who['user'],req['provider'],oidc.fresh_until(claims,store.SSO_FRESH))
  if call: call.key=key
  nxt=req['ref'] if req['purpose']=='portal' and _next(req['ref']) else ''
  dest=o.ORIGIN+nxt if nxt and lands(nxt,is_admin) else home
  response=_page(oauth_page.note('Signed in',f"Welcome, {who['name']}.",dest,'Continue' if dest!=home else ('Open the portal' if is_admin else 'Open your page'),refresh=dest))
  response.set_cookie(portal_login.COOKIE,token,max_age=store.SSO_ABSOLUTE,path=portal_login.PREFIX or '/',httponly=True,secure=True,samesite='strict')
 response.delete_cookie(BINDING,path=_binding_path())
 return response

OWNER_PURPOSES=('owner_link','owner_stepup')
def _cookie_session(response,token):
 response.set_cookie(portal_login.COOKIE,token,max_age=portal_login.ABSOLUTE,path=portal_login.PREFIX or '/',httponly=True,secure=True,samesite='strict')
async def _owner_callback(request,req,cfg,claims,call):
 """A one-person hub (hub 1.47.0): the provider vouched for someone. Link them as the hub's own account (from the fresh portal session that
 started it), or, when they are the account linked, sign the owner in, confirm it is them, or approve their app."""
 purpose=req['purpose']; portal_page=o.ISSUER+'/'
 if call:
  call.key='web'; call.detail['person']='the hub\'s own account'
  call.detail['for']={'owner_link':'linking your own sign-in','owner_stepup':'portal (confirming it is you)','connector':'connecting an app'}.get(purpose,'portal')
 if purpose=='owner_link':
  if not await run_in_threadpool(portal_login.session_ref_valid,req['ref']):
   return _refused(request,'the portal session that started the link ended','Sign in again','Your portal session ended before the link finished. Sign in and link again.',401)
  try: got=await run_in_threadpool(store.sso_owner_link,req['provider'],claims)
  except store.SSORefused as e: return _refused(request,e.why,'Not linked',str(e),403)
  if call: call.detail['changes']='linked'+(', replacing another account' if got['replaced'] else '')
  back=o.ISSUER+'/static/login-setup.html#sso'
  response=_page(oauth_page.note('Linked',f"You can now sign in to this hub with {cfg['name']}"+(f" as {got['email']}" if got['email'] else '')+'. Your passkey or password keep working.',back,'Back to Sign-in and passkeys',refresh=back))
  response.delete_cookie(BINDING,path=_binding_path()); return response
 try: who=await run_in_threadpool(store.sso_owner_resolve,req['provider'],claims)
 except store.SSORefused as e: return _refused(request,e.why,'Not let in',str(e),403)
 if purpose=='connector':
  try: url=await run_in_threadpool(o.approve,req['ref'])
  except o.OAuthError as e: return _refused(request,e.description,'Cannot connect',e.description,400)
  response=Response(status_code=302,headers={**NOSTORE,'Location':url})
 elif purpose in ('owner_stepup','stepup'):   # stepup: a person's step-up from before the hub became one person's, never the owner's session
  ref,_,nxt=req['ref'].partition(' ')
  if purpose=='stepup' or not await run_in_threadpool(portal_login.refresh_session_ref,ref,oidc.fresh_until(claims,portal_login.FRESH)):
   return _refused(request,'confirmed, but the portal session is gone','Sign in again','Your session ended. Sign in again.',401)
  home=o.ORIGIN+nxt if _next(nxt) else portal_page
  response=_page(oauth_page.note('Confirmed','Go back and try again.',home,'Back to the portal',refresh=home))
 else:
  token=await run_in_threadpool(portal_login.create_session,None,oidc.fresh_until(claims,portal_login.FRESH))
  home=o.ORIGIN+req['ref'] if purpose=='portal' and _next(req['ref']) else portal_page
  response=_page(oauth_page.note('Signed in','Welcome back.',home,'Open the portal',refresh=home)); _cookie_session(response,token)
 response.delete_cookie(BINDING,path=_binding_path())
 return response

ROUTES=[Route('/oauth/sso-start',sso_start,methods=['GET']),Route(CALLBACK,sso_callback,methods=['GET'])]
