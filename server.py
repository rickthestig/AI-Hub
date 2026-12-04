"""AI Hub server: the Starlette app (uvicorn server:app). Read top-down: settings, MCP, /api/rpc, small routes, app wiring, the Guard.

The pieces live in hubweb/ (map: hubweb/__init__.py) and the storage in hubstore/ (through store.py).
The hub's public address and starting name come from hubstore/identity.py (PUBLIC_ORIGIN, AI_HUB_NAME); release/build_package.py rewrites the
'ai-hub:8790' host in the MCP allowlist below by exact text: keep it as it is.
"""
import contextlib, json, os, secrets, shutil, sqlite3, time
import urllib.parse
from pathlib import Path
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, FileResponse, Response
from starlette.routing import Route, Mount
from starlette.staticfiles import StaticFiles
import store
from hubweb import audit_web, break_glass_web, device_signin_web, first_run, mcp_tools, oauth_store, oauth_web, offsite_web, portal_login, portal_look, scim_web, setup_web, sso_web
from starlette.responses import HTMLResponse
from hubweb.archive import project_zip
from hubweb.bodies import BodyTooLarge, budget_from_env, busy_bodies, read_body, too_large
from hubweb.clients import _latest, _noticed, _version, client_version  # noqa: F401  (_version: used by the tests)
__all__=['app','OPS','VERSION','WEB_TOKEN','MAX_BODY','client_version','_version']  # what other code and the tests use
from hubweb.maintenance import _alert_send, _audit, _maintenance, _routines
from hubweb.operations import ADMIN, DEVICE, OPS, UNAUDITED
from hubweb.sso_ops import PERSON, PERSON_STEPUP
from hubweb.uploads import blob_get, blob_put, blob_ranges
from hubweb.app_icons import ICONS, app_icon, own_asset
store.notify_origin(oauth_store.ISSUER)   # the contact push services see when the owner set none (hubstore/notify_send.py)

VERSION='1.58.0'  # shown by /healthz?full=1 and hub_status; bump with each release
WEB_TOKEN=Path(os.environ.get('WEB_TOKEN_FILE','/run/secrets/web_token')).read_text().strip()
if not WEB_TOKEN: raise RuntimeError('The web token file is empty: refusing to start, because an empty token would make every request without a key an administrator')
ORIGIN=store.ORIGIN   # the public address: PUBLIC_ORIGIN, or the default in hubstore/identity.py
# Largest request body accepted: a full checkpoint (base64 inflates 50 MiB by a third) plus metadata. Keep nginx client_max_body_size at or above this.
MAX_BODY=int(os.environ.get('AI_MAX_BODY_BYTES',72*1024*1024))
BODIES=budget_from_env(os.environ)   # how many bytes of large bodies are held in memory at once (hubweb/bodies.py; the container has 512 MiB)
mcp=FastMCP(store.DEFAULT_NAME,instructions=mcp_tools.INSTRUCTIONS,stateless_http=True,json_response=True,transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,allowed_hosts=[urllib.parse.urlsplit(ORIGIN).netloc,'localhost:*','127.0.0.1:*','hub:8790'],allowed_origins=[ORIGIN]))
mcp_tools.register(mcp)

def hub_status():
 """State of the hub: version, database size, free disk space, counts, device and task activity, warnings."""
 out=dict(version=VERSION,client=client_version(),**store.hub_status())
 if first_run.is_open(): out['warnings']=list(out.get('warnings',[]))+[f'First-run setup is open: create your sign-in at {oauth_store.ISSUER}/oauth/setup.']
 elif not portal_login.required(): out['warnings']=list(out.get('warnings',[]))+['Portal sign-in is off: the portal is protected only by the proxy login. Turn it on under Connect devices.']
 return out
OPS['hub_status']=hub_status

SERVER_ARGS=frozenset({'_actor','_break_glass','_session_fresh'})   # arguments only the hub sets (rpc below), dropped from what a caller sends
def _rpc_args(op,args,device):
 """The arguments a call really runs with: the hub, not the caller, names the acting device and the writer."""
 if op in DEVICE or op in PERSON: args=dict(args,device_id=device)   # PERSON: a person's own page (team sign-in, hubweb/sso_ops.py)
 if op=='task_create': args=dict(args,created_by=device or 'web')
 if op in ('checkpoint','patch_files','restore_revision','lock_files','unlock_files','locks_list','scratchpad_post','scratchpad_read','check_interference','project_members','project_member_set','lock_break'): args=dict(args,auth=device or 'web')  # the writer (or lock holder, or scratchpad author) is the authenticated key, whatever the caller sent
 if op in ('memory_save','memory_delete'): args=dict(args,author=device or 'web')   # 1.52.0: a delete too, for the memory review rule
 if op in ('project_state_configure','project_notes_merge'): args=dict(args,by=device or 'web')
 return args
def _rpc_call(op,args,device,admin,choices,call=None,actor=None,by=''):
 """Run one operation (blocking SQLite work, so it runs in a thread) and apply the after-effects: audit log, webhook, notices. `call` is the
 request's audit trail record (hubweb/audit_web.py): the operation is reported to it, done or refused or failed. actor: the hub admin making
 a portal call (hubstore/admins.py), by: who to name for it ('' for the hub's own account)."""
 seen=audit_web.prepare(args) if call else None   # file names before a save empties its files dict
 watch=admin and op in store.ADMIN_WATCH   # 1.45.0: may change who is a hub admin or who can sign in: recorded and alerted below
 before=store.admins_snapshot() if watch else None
 try:
  if device and not admin: store.count_call(device,op)   # 1.42.0: the key's calls per minute and hour (hubstore/guardrails.py)
  result=_rpc_run(op,args,device,admin,choices,actor,by)
 except Exception as e:
  audit_web.done(call,op,seen,None,e); raise
 audit_web.done(call,op,seen,result)
 if watch:
  try: store.admins_changed(before,by,call.key if call else 'web',call.address if call else '',label=call.key_label if call else '')
  except Exception: pass   # recording never stops a call (the audit trail counts its own failures)
 return result
def _rpc_run(op,args,device,admin,choices,actor=None,by=''):
 if actor and op in ADMIN: store.admin_preflight(actor,op,args)   # a narrower hub admin never acts on an admin or the hub account's keys
 store.authorize(device,op,args)  # protected projects and restricted keys; the portal is not limited
 if admin and op in ('login_passkey_remove','login_totp_remove'): portal_login.revoke_all()   # a removed factor must not leave sessions behind
 result=store.scoped(device,op,choices[op](**args))
 if admin and op in ADMIN and op not in UNAUDITED:
  target=args.get('project_id') or args.get('id') or args.get('name') or args.get('device_id')
  store.audit_record(op,target or (result.get('id','') if isinstance(result,dict) else ''),by or 'web')
 if op=='handoff_report' and args.get('state') in ('opened','done','failed'):
  _alert_send(f"Handoff {args['handoff_id']} {args['state']}")
 if op=='prompt_handoff_reply': _alert_send(f"Prompt handoff {args['handoff_id']} {'failed' if args.get('failed') else 'answered'}")
 if device and op=='blobs_missing':
  have=store.allowed_hashes(device,set(args['hashes'])-set(result['missing']))
  result={'missing':[h for h in args['hashes'] if h not in have]}
 # Living project state (hubstore/project_state.py): a project set to merge its pending notes "on_save" or "on_deploy" does it now.
 if op in ('checkpoint','patch_files') and isinstance(result,dict) and result.get('revision') and not result.get('duplicate'): store.state_after_save(args['project_id'],result['revision'])
 if op=='tasks_report' and args.get('status')=='done': store.state_after_sync(device,args['task_id'])
 if device and op in ('checkpoint','patch_files','get_project'): result=_noticed(result,device)
 if op in ('device_register','device_enroll'): result=_latest(result,args.get('info'))
 return result
async def rpc(request):
 try:
  raw=await read_body(request,MAX_BODY)
  if raw is None: return too_large(MAX_BODY)
  data=json.loads(raw); del raw; op=data.get('op'); args=data.get('args',{})
  device=request.scope.get('device_id'); admin=request.scope.get('web_admin'); person=request.scope.get('person')
  role=(person or {}).get('admin') or ''   # 1.45.0: a hub admin signed in with team sign-in (hubstore/admins.py)
  choices=OPS | (ADMIN if admin or role else {}) | (DEVICE if device and not person else {}) | (PERSON if person else {})   # a person's browser: their own page's calls, never a computer's
  if op not in choices: return JSONResponse({'error':'Unknown operation'},status_code=400)
  if isinstance(args,dict): args={k:v for k,v in args.items() if k not in SERVER_ARGS}   # the hub decides these, never the caller
  actor=None; by='the break-glass account' if admin and request.scope.get('break_glass') else ''
  if role and op not in PERSON:   # what a hub admin's portal call runs as
   why=store.admin_refusal(role,op) if op in ADMIN else ''
   if (op in ADMIN and not why) or (role=='owner' and op in OPS):   # a co-owner: everything as the portal; a narrower admin: their role's operations
    actor=store.admin_actor(person); by=store.admin_name(actor); device,admin=None,True
   elif op in OPS: choices=OPS   # anything else they may do as a person, through their own key (the member check, their roles, the guardrails)
   else:
    await run_in_threadpool(audit_web.done,audit_web.of(request.scope),op,args,None,PermissionError(why or 'Not allowed for your admin role'))
    return JSONResponse({'error':why or 'Not allowed for your admin role'},status_code=403)
  if person and ((op in PERSON_STEPUP and op in PERSON) or (actor and op in portal_login.STEPUP)) and not person['fresh']:   # team sign-in's step-up: sign in with the provider again first
   await run_in_threadpool(audit_web.done,audit_web.of(request.scope),op,args,None,PermissionError('Needs a fresh sign-in first'))
   url=f"{oauth_store.ISSUER}/oauth/sso-start?p={urllib.parse.quote(person['provider'],safe='')}&stepup=1"
   return JSONResponse({'error':'Confirm it is you again: sign in with your provider, then retry','stepup':True,'url':url},status_code=403)
  if admin and op in portal_login.STEPUP and request.scope.get('web_session') and not request.scope.get('web_fresh'):   # a signed-in browser must re-verify before admitting a client or changing how it signs in
   await run_in_threadpool(audit_web.done,audit_web.of(request.scope),op,args,None,PermissionError('Needs a fresh sign-in first'))
   return JSONResponse({'error':f'Confirm it is you again: open {oauth_store.ISSUER}/oauth/portal?stepup=1 (a new tab), sign in, then retry','stepup':True},status_code=403)
  if op=='login_portal_set': args=dict(args,_session_fresh=bool(request.scope.get('web_session') and request.scope.get('web_fresh')))   # decided here, never by the caller
  if admin and op in store.ADMIN_ACTOR_OPS: args=dict(args,_actor=actor)   # which admin decides (None: the hub's own account)
  if op=='portal_whoami' and admin: args=dict(args,_break_glass=bool(request.scope.get('break_glass')))
  # Store calls are blocking SQLite work: keep them off the event loop so one big checkpoint does not stall every other request.
  return JSONResponse(await run_in_threadpool(_rpc_call,op,_rpc_args(op,args,device),device,admin,choices,audit_web.of(request.scope),actor,by))
 except store.RateLimited as e: return JSONResponse({'error':str(e)},status_code=429,headers={'Retry-After':str(e.retry_after)})   # the AI Hub client retries a 429
 except store.Forbidden as e: return JSONResponse({'error':str(e)},status_code=403)
 except (ValueError,TypeError,KeyError,AttributeError) as e: return JSONResponse({'error':str(e),**({'details':e.details} if getattr(e,'details',None) else {})},status_code=409 if str(e).startswith(('Conflict:','Locked:')) else 400)   # details: a merge's conflicts or the locks in the way (hubstore/save_hooks.Refused)
 except sqlite3.IntegrityError as e:   # 1.55.0: a trigger (hubstore/data_rules.py) kept what a legal hold covers; any other is a real fault
  if 'legal hold' not in str(e): raise
  return JSONResponse({'error':str(e)+'. Settings, Data shows the hold; ending it is an owner\'s call'},status_code=400)
 except sqlite3.OperationalError: return JSONResponse({'error':'Database busy; retry shortly'},status_code=503,headers={'Retry-After':'2'})

async def plugin(request): return FileResponse('client/opencode-plugin.js')
# The portal's pages and scripts carry no version in their names, so a browser must ask again each time (no-cache: it revalidates,
# and an unchanged file costs a 304) or it keeps running the old portal after a deploy. Proxies in front may add stricter rules.
REVALIDATE={'Cache-Control':'no-cache'}
async def home(request): return FileResponse('static/index.html',headers=REVALIDATE)
async def me_page(request): return FileResponse('static/me.html',headers=REVALIDATE)   # a person's own page (team sign-in, 1.44.0)
async def service_worker(request):
 """The portal's service worker (alerts and the installable app): served from the portal's own folder so it may act for every portal page."""
 return FileResponse('static/sw.js',media_type='application/javascript',headers=REVALIDATE)
async def app_manifest(request):
 """The installable app's manifest (Install app, Add to Home Screen): the hub's own name (Settings, then Name and links), so a renamed hub installs
 under its name. Its addresses are relative to the portal, so it works under any path. With the owner's own icon (1.50.0) it lists only the
 plain ones, with the icon's version so an installed app fetches the new one; their square is not drawn to survive a maskable crop."""
 name,brand=await run_in_threadpool(lambda:(store.hub_name(),store.hub_branding()))
 icons=[dict(src='app-icon/'+f+(f'?v={brand["version"]}' if brand['icon'] else ''),sizes=f'{s}x{s}',type='image/png',purpose='maskable' if m else 'any')
        for f,(s,m) in ICONS.items() if not (m and brand['icon'])]
 return JSONResponse(dict(name=name,short_name=name,description='Projects, handoffs, agents and alerts.',start_url='./',scope='./',display='standalone',
  background_color='#0f2a1c',theme_color='#1e7a4c',icons=icons),media_type='application/manifest+json',headers=REVALIDATE)
async def app_icon_png(request):
 """One of the installable app's icons: the owner's own when they set one (1.50.0), else the hub's, drawn the first time it is asked for
 (hubweb/app_icons.py)."""
 name=request.path_params['name']
 if name not in ICONS: return JSONResponse({'error':'No such icon'},status_code=404)
 own=await run_in_threadpool(own_asset,name)
 if own: return Response(own[0],media_type=own[1],headers={**REVALIDATE,'ETag':f'"{own[2]}"','X-Content-Type-Options':'nosniff'})
 return Response(await run_in_threadpool(app_icon,name),media_type='image/png',headers=REVALIDATE)
_CLASSIC=[None,b'']   # (mtime of static/index.html, the classic page made from it)
async def classic(request):
 """The classic view: the main page without the look layers (hubweb/portal_look.classic_page), made again whenever static/index.html changes."""
 at=os.stat('static/index.html').st_mtime_ns
 if _CLASSIC[0]!=at:
  with open('static/index.html',encoding='utf-8') as f: _CLASSIC[1]=portal_look.classic_page(f.read()).encode('utf-8')
  _CLASSIC[0]=at
 return Response(_CLASSIC[1],media_type='text/html; charset=utf-8',headers=REVALIDATE)
class Revalidated(StaticFiles):
 """StaticFiles whose answers (200 or 304) tell the browser to check with the hub before reusing a cached copy."""
 async def get_response(self,path,scope):
  response=await super().get_response(path,scope)
  response.headers.setdefault('cache-control',REVALIDATE['Cache-Control'])
  return response
async def health(request):
 """Unauthenticated liveness probe. The plain form answers exactly {"ok": true} while the database responds (deploy checks compare that body) and 503 otherwise.
 ?full=1 adds the version, uptime and a low-disk flag; nothing here names projects, devices or paths. Details need a key: the hub_status operation."""
 try: ok=await run_in_threadpool(store.health)
 except Exception: ok=False
 if not ok: return JSONResponse({'ok':False,'error':'database unavailable'},status_code=503)
 if request.query_params.get('full')!='1': return JSONResponse({'ok':True})
 try: low=shutil.disk_usage(store.DATA).free<store.LOW_DISK
 except OSError: low=None
 return JSONResponse({'ok':True,'version':VERSION,'uptime':round(time.time()-store.STARTED),'database':True,'disk_low':low})

@contextlib.asynccontextmanager
async def lifespan(app):
 import threading
 stop=threading.Event()
 for stale in store.DATA.glob('upload-*'):  # spooled uploads orphaned by a crash or restart
  with contextlib.suppress(OSError): stale.unlink()
 for line in await run_in_threadpool(first_run.on_start): print(line,flush=True)   # first-run setup notice, or a sign-in that must now be required
 if os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_maintenance,args=(stop,),daemon=True,name='aihub-maintenance').start()
 if os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_routines,args=(stop,),daemon=True,name='aihub-routines').start()   # the owner's scheduled routines
 if os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_audit,args=(stop,),daemon=True,name='aihub-audit').start()   # audit trail: forwarding, retention (hubweb/audit_web.py)
 try:
  async with mcp.session_manager.run(): yield
 finally: stop.set()
inner=Starlette(routes=[Route('/healthz',health),Route('/',home),Route(sso_web.ME,me_page),Route('/classic',classic),Route('/sw.js',service_worker),Route('/manifest.webmanifest',app_manifest),Route('/app-icon/{name}',app_icon_png),Route('/api/rpc',rpc,methods=['POST']),Route('/api/blob/{hash}',blob_put,methods=['PUT']),Route('/api/blob/{hash}',blob_get,methods=['GET']),Route('/api/blob/{hash}/ranges',blob_ranges,methods=['POST']),Route('/api/project/{project}/{revision:int}/zip',project_zip),Route('/api/client-plugin',plugin),*oauth_web.ROUTES,*sso_web.ROUTES,*break_glass_web.ROUTES,*setup_web.ROUTES,*device_signin_web.ROUTES,*offsite_web.ROUTES,*scim_web.ROUTES,Mount('/static',Revalidated(directory='static')),Mount('/client',Revalidated(directory='client')),Mount('/',mcp.streamable_http_app())],lifespan=lifespan)

PORTAL_PAGES=('/','/classic','/sw.js')   # the portal's own pages, for a hub admin's browser (1.45.0)
DOWNLOADS=('/api/blob/','/api/project/','/client/')   # a file, a project ZIP, the client: the portal's downloads, for a co-owner too
class Guard:
 """Every request passes here first: who is calling (portal token or client key), whether it may use this path and method, and the body cap."""
 def __init__(self,app): self.app=app
 async def __call__(self,scope,receive,send):
  if scope['type']!='http' or scope['path']=='/healthz': return await self.app(scope,receive,send)
  headers=dict(scope['headers']); path=scope['path']
  call=scope['aihub_call']=audit_web.Call(scope)   # the audit trail's view of this request (hubweb/audit_web.py)
  async def sent(message):
   if message['type']=='http.response.start': call.status=message['status']
   await send(message)
  if oauth_web.is_public(path):  # OAuth discovery, registration, sign-in and token endpoints: public, each protected by its own sign-in or PKCE, never by the portal's web token
   scope['web_admin']=False; scope['device_id']=None; call.throttle=True   # anyone can call these: what they record is capped per address
   await self.app(scope,receive,sent)
   if call.op: await run_in_threadpool(audit_web.finish,call,path)
   return
  if scim_web.is_scim(path):   # 1.46.0: the identity provider's provisioning (SCIM), protected by its own provisioning token, never by the portal's or a computer's
   scope['web_admin']=False; scope['device_id']=None; scope['person']=None; call.throttle=True   # refused calls are capped per address; a good token lifts it
   await self.app(scope,receive,sent)
   if call.op and not call.handled: await run_in_threadpool(audit_web.finish,call,path)
   return
  auth=headers.get(b'authorization',b'').decode('utf-8','replace')
  token=auth[7:] if auth[:7].lower()=='bearer ' else ''   # another scheme (SWAG's Basic) is no key at all
  token_is_web=secrets.compare_digest(token.encode(),WEB_TOKEN.encode())  # bytes: compare_digest rejects non-ASCII text
  web=fresh=by_session=False
  if token_is_web or not token: web,fresh,by_session=await run_in_threadpool(portal_login.web_auth,headers,token_is_web)
  glass=by_session and await run_in_threadpool(store.break_glass_session,portal_login.cookie_value(headers))   # 1.45.0: signed in with the break-glass code
  if glass: call.key_label='Break-glass account'
  person=await run_in_threadpool(sso_web.person_auth,headers) if not web and (token_is_web or not token) else None   # 1.44.0: a person signed in with team sign-in (behind the proxy, which adds the web token it no longer honours)
  if person and path=='/' and scope['method']=='GET' and not person.get('admin'):   # their page, not the owner's portal (a hub admin's is the portal, 1.45.0)
   return await Response(status_code=302,headers={'Location':oauth_store.ISSUER+sso_web.ME,'Cache-Control':'no-store'})(scope,receive,send)
  device=None
  target=await run_in_threadpool(first_run.entry) if not web and not token and not person and path in ('/',sso_web.ME) and scope['method']=='GET' else None   # first-run setup, or the sign-in page
  if target:
   return await HTMLResponse(f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={target}"><title>Sign in</title><a href="{target}">Sign in</a>',status_code=401,headers={'Cache-Control':'no-store'})(scope,receive,send)
  if person:
   device=person['key']
   if person['refused'] and path=='/api/rpc':   # the stop switch, or the owner paused this person's portal key
    call.key=device; await run_in_threadpool(audit_web.request_refused,call,path,person['refused'])
    return await JSONResponse({'error':person['refused']},status_code=403)(scope,receive,send)
  elif not web:
   device,status,message=await run_in_threadpool(store.token_auth,token,headers.get(b'x-aihub-fingerprint',b'').decode('ascii','replace').strip().lower())
   if device is None:
    if token and not token_is_web: await run_in_threadpool(audit_web.key_refused,call,token,status,message,path)   # a key was presented and turned away
    challenge={'WWW-Authenticate':f'Bearer resource_metadata="{oauth_store.ISSUER}/.well-known/oauth-protected-resource"'} if path=='/mcp' and status==401 else {}
    return await JSONResponse({'error':message},status_code=status,headers=challenge)(scope,receive,send)
  call.key=device or ('web' if web else '')
  if device and not person and not web:   # 1.49.0: a key used from a network it had not used before raises the networks alert (hubstore/key_networks.py)
   net,shown=store.key_network_of(call.address,headers.get(b'cf-connecting-ip',b'').decode('ascii','replace'))
   if net and not store.key_network_known(device,net): await run_in_threadpool(store.key_network_seen,device,net,shown,call.address)
   client=scope.get('client'); ip=store.key_request_ip(client[0] if client else '',headers.get(b'x-real-ip',b'').decode('ascii','replace').strip(),headers.get(b'cf-connecting-ip',b'').decode('ascii','replace').strip())
   limited=store.key_nets_on()   # 1.51.0: where a key may be used from (hubstore/key_hygiene.py); None when its short cache is stale
   if limited is None: limited=await run_in_threadpool(store.key_nets_load)
   if limited:
    why=await run_in_threadpool(store.key_net_refusal,device,ip)
    if why:
     await run_in_threadpool(audit_web.request_refused,call,path,why)
     return await JSONResponse({'error':why},status_code=403)(scope,receive,send)
   if store.key_use_due(device,ip): await run_in_threadpool(store.key_use_seen,device,ip)   # 1.51.0: each key's last use, at most once a minute per key and address
  refused=self.refusal(scope,headers,path,web,device,person)
  if refused:
   await run_in_threadpool(audit_web.request_refused,call,path,_why(refused))
   return await refused(scope,receive,send)
  if person and person.get('admin')=='owner' and path.startswith(DOWNLOADS): device=None   # a co-owner downloads as the portal does (1.45.0)
  scope['web_admin']=web; scope['device_id']=device; scope['web_session']=by_session; scope['web_fresh']=fresh; scope['person']=person; scope['break_glass']=bool(glass)
  declared=headers.get(b'content-length',b'')
  cap=await self.body_cap(scope,path,declared)
  scope['body_cap']=cap
  if cap is not None and declared.isdigit() and int(declared)>cap: return await too_large(cap)(scope,receive,send)  # refuse before reading a byte
  size=0
  async def bounded_receive():
   nonlocal size
   msg=await receive(); size+=len(msg.get('body',b''))
   if cap is not None and size>cap: raise BodyTooLarge()  # backstop for chunked bodies that do not declare a length; the handlers turn it into a 413
   return msg
  held=BODIES.size(declared.decode('ascii','replace'),cap,b'chunked' in headers.get(b'transfer-encoding',b'').lower()) if scope['method'] in ('POST','PUT','PATCH') else 0
  if not await BODIES.acquire(held): return await busy_bodies(BODIES.wait)(scope,receive,send)   # before reading a byte of it
  try: await self.app(scope,bounded_receive,sent)
  finally: BODIES.release(held)
  if not call.handled and (call.op or call.status in (401,403)): await run_in_threadpool(audit_web.finish,call,path)
 @staticmethod
 def refusal(scope,headers,path,web,device=None,person=None):
  """The 403 answer for a request this caller may not make, or None. person: a person's browser session (team sign-in, hubweb/sso_web.py)."""
  if (web or person) and scope['method'] not in ('GET','HEAD','OPTIONS'):  # every state-changing method, not only POST
   if headers.get(b'x-ai-request')!=b'1' or headers.get(b'origin',b'').decode()!=ORIGIN:
    return JSONResponse({'error':'Invalid web request origin'},status_code=403)
  if person:   # their own page, its files, and /api/rpc: never the owner's portal, /mcp, blobs or downloads
   if (scope['method'] in ('GET','HEAD') and (path in (sso_web.ME,'/manifest.webmanifest','/sw.js') or path.startswith(('/static/','/app-icon/')))) or (path=='/api/rpc' and scope['method']=='POST'): return None   # /sw.js: their own alerts (1.49.0)
   # 1.45.0: a hub admin also gets the portal's pages (its calls are checked against their role in rpc); a co-owner also its downloads
   if person.get('admin') and scope['method'] in ('GET','HEAD') and (path in PORTAL_PAGES or (person['admin']=='owner' and path.startswith(DOWNLOADS))): return None
   return JSONResponse({'error':'Not available with team sign-in: use your page'},status_code=403)
  if oauth_store.is_connector(device) and path!='/mcp': return JSONResponse({'error':'This key is a connector key and may only use /mcp'},status_code=403)
  if not web and path not in ('/mcp','/api/rpc','/api/client-plugin') and not path.startswith(('/api/blob/','/api/offsite/')):
   return Response(status_code=403)
  return None
 @staticmethod
 async def body_cap(scope,path,declared):
  """MAX_BODY, or None (no cap) for a blob staged for a project the portal exempted from the file-size limits: the blob handler applies that project's own rule."""
  if scope['method']=='PUT' and path.startswith('/api/blob/') and (not declared.isdigit() or int(declared)>MAX_BODY):
   project=urllib.parse.parse_qs(scope.get('query_string',b'').decode('ascii','replace')).get('project',[''])[0]
   if project and await run_in_threadpool(store.upload_limit,project) is None: return None
  return MAX_BODY
def _why(response):
 """The reason a refusal gives (its JSON error), for the audit trail."""
 try: return json.loads(response.body).get('error') or 'Not allowed'
 except (ValueError,AttributeError): return 'Not allowed on this path'
app=Guard(inner)
