"""HTTP side of the OAuth authorization server: discovery documents, client registration, the approval page and the token endpoint.
These routes are public by design (nothing here trusts the portal's web token); every state change is protected by the operator's own
sign-in (password + authenticator code, or a passkey) or by PKCE. Mounted by server.py before the MCP app."""
import html, json, urllib.parse
from starlette.concurrency import run_in_threadpool
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from starlette.routing import Route
import store
from hubweb import app_icons, audit_web, first_run, login_creds, oauth_page, oauth_store as o, portal_login
NOSTORE={'Cache-Control':'no-store','Pragma':'no-cache'}
PAGE_CSP="default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
def is_public(path): return path.startswith('/oauth/') or path.startswith('/.well-known/oauth-') or path.startswith('/.well-known/openid-configuration')
async def _body(request,limit=65536):
 size=0; parts=[]
 async for chunk in request.stream():
  size+=len(chunk)
  if size>limit: raise o.OAuthError('invalid_request','Request too large',413)
  parts.append(chunk)
 return b''.join(parts)
async def _json(request):
 if request.headers.get('origin') not in (None,o.ORIGIN): raise o.OAuthError('invalid_request','Bad origin',403)   # these are called from our own page
 try: data=json.loads(await _body(request))
 except (ValueError,RecursionError): raise o.OAuthError('invalid_request','Invalid JSON')
 if not isinstance(data,dict): raise o.OAuthError('invalid_request','Invalid JSON')
 return data
def _ip(request):
 peer=request.client.host if request.client else ''
 real=request.headers.get('x-real-ip','').strip()
 forwarded=request.headers.get('cf-connecting-ip','').strip()
 return store.key_request_ip(peer,real,forwarded) or peer or 'unknown'
async def _finish(request,rid):
 """The operator signed in. A connector request becomes an authorization code; a portal request becomes a browser session (a cookie the page cannot read)."""
 req=await run_in_threadpool(o.get_request,rid)
 if req: _signed_in(request,req)
 if req and o.is_portal(req):
  target=await run_in_threadpool(o.consume_portal,rid); old=portal_login.cookie_value(dict(request.headers.raw))
  if old: await run_in_threadpool(portal_login.end_session,old)   # first, so it does not count toward the owner's limit on browsers (1.282.0)
  token=await run_in_threadpool(portal_login.create_session)
  response=JSONResponse(dict(redirect=target),headers=NOSTORE)
  response.set_cookie(portal_login.COOKIE,token,max_age=portal_login.ABSOLUTE,path=portal_login.PREFIX or '/',httponly=True,secure=True,samesite='strict')
  return response
 return JSONResponse(dict(redirect=await run_in_threadpool(o.approve,rid)),headers=NOSTORE)
def _client_name(req):
 client=o.get_client(req['client_id']) if req and not o.is_portal(req) else None
 return (client or {}).get('name','') or 'an app'
def _signed_in(request,req):
 """Audit trail: whom the sign-in was for (the portal, or an app asking to connect)."""
 call=audit_web.of(request.scope)
 if not call: return
 if o.is_portal(req): call.target='portal'; call.key='web'; call.detail['for']='portal'+(' (confirming it is you)' if req['client_id']=='portal-stepup' else '')
 else: call.target=_client_name(req)[:200]; call.detail['for']='connecting an app'
def _err(e): return JSONResponse(dict(error=e.code,error_description=e.description),status_code=e.status if e.status!=302 else 400,headers=NOSTORE)
def _page(page,status=200): return HTMLResponse(page,status_code=status,headers={**NOSTORE,'Content-Security-Policy':PAGE_CSP,'X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer'})
async def metadata(request):
 doc=o.metadata_protected_resource() if request.url.path.startswith('/.well-known/oauth-protected-resource') else o.metadata_authorization_server()
 return JSONResponse(doc,headers={'Cache-Control':'public, max-age=300'})
def _validate_client_meta(meta):
 """Validate RFC 7591 client metadata before spending a registration-window slot."""
 uris=meta.get('redirect_uris') if isinstance(meta,dict) else None
 if not isinstance(uris,list) or not 1<=len(uris)<=5 or not all(o.redirect_allowed(u) for u in uris):
  raise o.OAuthError('invalid_redirect_uri','Redirect URIs must be Claude callbacks or loopback addresses')
 method=meta.get('token_endpoint_auth_method','none')
 if method not in ('none','client_secret_post','client_secret_basic'):
  raise o.OAuthError('invalid_client_metadata','Unsupported token_endpoint_auth_method')
async def register(request):
 try:
  meta=await _json_any(request)
  audit_web.note(request,'app_register',' '.join(str((meta or {}).get('client_name') or 'Unnamed client').split())[:80] if isinstance(meta,dict) else '')
  _validate_client_meta(meta)
  if not await run_in_threadpool(portal_login.take_registration): raise o.OAuthError('access_denied','New connectors can be added only while you have opened a registration window in the portal (Connect devices, Apps, Allow a new app)',403)
  return JSONResponse(await run_in_threadpool(o.register_client,meta),status_code=201,headers=NOSTORE)
 except o.OAuthError as e: return _err(e)
async def _json_any(request):   # registration comes from the connector's servers, not our page: no Origin rule
 try: data=json.loads(await _body(request))
 except ValueError: raise o.OAuthError('invalid_client_metadata','Invalid JSON')
 return data
async def authorize(request):
 q=dict(request.query_params)
 try: rid,client=await run_in_threadpool(o.begin_request,q)
 except o.OAuthError as e:
  if e.status==302 and q.get('redirect_uri'):   # the redirect URI was already verified, so the client may be told
   sep='&' if '?' in q['redirect_uri'] else '?'
   return Response(status_code=302,headers={**NOSTORE,'Location':q['redirect_uri']+sep+urllib.parse.urlencode(dict(error=e.code,error_description=e.description,iss=o.ISSUER,**({'state':q['state']} if q.get('state') else {})))})
  return _page(oauth_page.shell('Cannot sign in',f'<h1>Cannot sign in</h1><p class="err">{html.escape(e.description)}</p>'),400)
 methods=await run_in_threadpool(login_creds.methods)
 host=urllib.parse.urlsplit(q['redirect_uri']).netloc
 return _page(oauth_page.consent(rid,client['name'],host,methods,await run_in_threadpool(_team_buttons)))
async def sign_in_password(request):
 audit_web.note(request,'sign_in',method='password')
 try:
  data=await _json(request)
  if not o.get_request(data.get('req','')): raise o.OAuthError('invalid_request','This sign-in request expired; start again from Claude')
  if not (await run_in_threadpool(login_creds.methods))['password']: raise o.OAuthError('access_denied','This hub takes passkeys only' if login_creds.passkey_only() else 'Password sign-in is not set up',403)
  if not await run_in_threadpool(login_creds.password_login,data.get('password'),data.get('code'),_ip(request)): raise o.OAuthError('access_denied','Sign-in failed',403)
  return await _finish(request,data['req'])
 except login_creds.Locked as e: return JSONResponse(dict(error='locked',error_description=f'Too many failed attempts. Try again in {e.args[0]} seconds.'),status_code=429,headers=NOSTORE)
 except o.OAuthError as e: return _err(e)
async def passkey_begin(request):
 try:
  data=await _json(request)
  if not o.get_request(data.get('req','')): raise o.OAuthError('invalid_request','This sign-in request expired; start again from Claude')
  allowed=await run_in_threadpool(login_creds.passkey_allowed)
  if not allowed: raise o.OAuthError('access_denied','No passkey is registered',403)
  import secrets; challenge=login_creds.b64u(secrets.token_bytes(32))
  await run_in_threadpool(o.set_passkey_challenge,data['req'],challenge)
  return JSONResponse(dict(challenge=challenge,rp_id=login_creds.RP_ID,allow=allowed),headers=NOSTORE)
 except o.OAuthError as e: return _err(e)
async def passkey_finish(request):
 audit_web.note(request,'sign_in',method='passkey')
 try:
  data=await _json(request); rid=data.get('req','')
  challenge=await run_in_threadpool(o.take_passkey_challenge,rid)
  if not challenge: raise o.OAuthError('invalid_request','Passkey request expired; try again')
  ok=await run_in_threadpool(login_creds.passkey_verify,challenge,data.get('id'),data.get('client_data_json'),data.get('authenticator_data'),data.get('signature'))
  if not ok: raise o.OAuthError('access_denied','Passkey sign-in failed',403)
  return await _finish(request,rid)
 except login_creds.Locked as e: return JSONResponse(dict(error='locked',error_description=f'Too many failed attempts. Try again in {e.args[0]} seconds.'),status_code=429,headers=NOSTORE)
 except o.OAuthError as e: return _err(e)
async def deny(request):
 try:
  data=await _json(request)
  req=await run_in_threadpool(o.get_request,data.get('req',''))
  if req and not o.is_portal(req): audit_web.note(request,'sign_in_denied',await run_in_threadpool(_client_name,req))
  url=await run_in_threadpool(o.deny_url,data.get('req',''))
  return JSONResponse(dict(redirect=url or o.ISSUER),headers=NOSTORE)
 except o.OAuthError as e: return _err(e)
async def token(request):
 try:
  try: form={k:v for k,v in urllib.parse.parse_qsl((await _body(request)).decode('utf-8'),keep_blank_values=True)}
  except UnicodeDecodeError: raise o.OAuthError('invalid_request','Invalid form body')
  client_id,secret=form.get('client_id'),form.get('client_secret')
  basic=request.headers.get('authorization','')
  if basic.startswith('Basic '):
   import base64
   try: client_id,secret=(urllib.parse.unquote(x) for x in base64.b64decode(basic[6:]).decode().split(':',1))
   except (ValueError,UnicodeDecodeError): raise o.OAuthError('invalid_client','Bad Basic credentials',401)
  kind=form.get('grant_type')
  audit_web.note(request,'app_connected' if kind=='authorization_code' else 'app_key_refreshed' if kind=='refresh_token' else 'app_token')
  client=await run_in_threadpool(o.authenticate_client,client_id,secret)
  audit_web.note(request,'app_connected' if kind=='authorization_code' else 'app_key_refreshed' if kind=='refresh_token' else 'app_token',client.get('name',''))
  if kind=='authorization_code': out=await run_in_threadpool(o.exchange_code,client,form.get('code'),form.get('redirect_uri'),form.get('code_verifier'),form.get('resource',''))
  elif kind=='refresh_token': out=await run_in_threadpool(o.refresh_token,client,form.get('refresh_token'))
  else: raise o.OAuthError('unsupported_grant_type','Use authorization_code or refresh_token')
  return JSONResponse(out,headers=NOSTORE)
 except o.OAuthError as e:
  if e.code in ('invalid_grant','invalid_client'): audit_web.refuse(request,e.description)   # a wrong, used or reused code or refresh token
  return _err(e)
def _team_buttons():
 """Team sign-in's providers (hubstore/sso.py), offered only while portal sign-in is on: it is what keeps people's browsers apart from yours.
 On a one-person hub, the providers its owner linked their own account at (hub 1.47.0)."""
 return store.sso_buttons() if portal_login.required() else []
async def portal_page(request):
 """The portal's sign-in page. Reachable by anyone (it must be); it only ever asks for the passkey or password + code, or offers team sign-in."""
 stepup=request.query_params.get('stepup')=='1'
 rid=await run_in_threadpool(o.begin_portal,stepup,request.query_params.get('next',''))
 known=stepup and (await run_in_threadpool(portal_login.session,portal_login.cookie_value(dict(request.headers.raw))))[0]
 offer=not stepup and await run_in_threadpool(lambda: portal_login.required() and store.break_glass_offered())   # hub 1.45.0 (hubweb/break_glass_web.py)
 return _page(oauth_page.portal(rid,await run_in_threadpool(login_creds.methods),stepup,await run_in_threadpool(first_run.is_open),await run_in_threadpool(_team_buttons),offer,
                                request.query_params.get('next','')[:300],known))   # next: where the owner's own provider brings them back (hub 1.47.0)
async def portal_logout(request):
 try:
  await _json(request); audit_web.note(request,'portal_sign_out','portal'); cookie=portal_login.cookie_value(dict(request.headers.raw))
  portal_login.end_session(cookie); await run_in_threadpool(store.sso_session_end,cookie)   # the owner's session, or a person's (team sign-in)
  response=JSONResponse(dict(redirect=o.ISSUER+'/oauth/portal'),headers=NOSTORE); response.delete_cookie(portal_login.COOKIE,path=portal_login.PREFIX or '/'); return response
 except o.OAuthError as e: return _err(e)
async def asset(request):
 name=request.path_params['name']
 if name in app_icons.OWN_ASSETS:   # 1.50.0: the owner's own logo or icon under the tab icon's names, when they set one
  own=await run_in_threadpool(app_icons.own_asset,name)
  if own:
   data,kind,tag=own; etag=f'"{tag}"'
   headers={'Cache-Control':'no-cache','X-Content-Type-Options':'nosniff','ETag':etag}
   if request.headers.get('if-none-match')==etag: return Response(status_code=304,headers=headers)
   return Response(data,media_type=kind,headers=headers)
 if name not in oauth_page.ASSETS: return PlainTextResponse('Not found',status_code=404)
 text,kind=oauth_page.ASSETS[name]
 return Response(text,media_type=kind,headers={'Cache-Control':'no-cache','X-Content-Type-Options':'nosniff'})
ROUTES=[Route('/.well-known/oauth-protected-resource',metadata),Route('/.well-known/oauth-protected-resource/{rest:path}',metadata),
 Route('/.well-known/oauth-authorization-server',metadata),Route('/.well-known/oauth-authorization-server/{rest:path}',metadata),Route('/.well-known/openid-configuration',metadata),
 Route('/oauth/register',register,methods=['POST']),Route('/oauth/authorize',authorize,methods=['GET']),Route('/oauth/signin/password',sign_in_password,methods=['POST']),
 Route('/oauth/signin/passkey/begin',passkey_begin,methods=['POST']),Route('/oauth/signin/passkey/finish',passkey_finish,methods=['POST']),Route('/oauth/signin/deny',deny,methods=['POST']),
 Route('/oauth/token',token,methods=['POST']),Route('/oauth/portal',portal_page,methods=['GET']),Route('/oauth/portal/logout',portal_logout,methods=['POST']),Route('/oauth/assets/{name}',asset)]
