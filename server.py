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
from hubweb import device_signin_web, first_run, mcp_tools, oauth_store, oauth_web, offsite_web, portal_login, setup_web
from starlette.responses import HTMLResponse
from hubweb.archive import project_zip
from hubweb.bodies import BodyTooLarge, budget_from_env, busy_bodies, read_body, too_large
from hubweb.clients import _latest, _noticed, _version, client_version  # noqa: F401  (_version: used by the tests)
__all__=['app','OPS','VERSION','WEB_TOKEN','MAX_BODY','client_version','_version']  # what other code and the tests use
from hubweb.maintenance import _alert_send, _maintenance, _routines
from hubweb.operations import ADMIN, DEVICE, OPS, UNAUDITED
from hubweb.uploads import blob_get, blob_put
from hubweb.app_icons import ICONS, app_icon
store.notify_origin(oauth_store.ISSUER)   # the contact push services see when the owner set none (hubstore/notify_send.py)

VERSION='1.32.1'  # shown by /healthz?full=1 and hub_status; bump with each release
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

def _rpc_args(op,args,device):
 """The arguments a call really runs with: the hub, not the caller, names the acting device and the writer."""
 if op in DEVICE: args=dict(args,device_id=device)
 if op=='task_create': args=dict(args,created_by=device or 'web')
 if op in ('checkpoint','patch_files','restore_revision','lock_files','unlock_files','locks_list','scratchpad_post','scratchpad_read','check_interference','project_members','project_member_set','lock_break'): args=dict(args,auth=device or 'web')  # the writer (or lock holder, or scratchpad author) is the authenticated key, whatever the caller sent
 if op=='memory_save': args=dict(args,author=device or 'web')
 if op in ('project_state_configure','project_notes_merge'): args=dict(args,by=device or 'web')
 return args
def _rpc_call(op,args,device,admin,choices):
 """Run one operation (blocking SQLite work, so it runs in a thread) and apply the after-effects: audit log, webhook, notices."""
 store.authorize(device,op,args)  # protected projects and restricted keys; the portal is not limited
 if admin and op in ('login_passkey_remove','login_totp_remove'): portal_login.revoke_all()   # a removed factor must not leave sessions behind
 result=store.scoped(device,op,choices[op](**args))
 if admin and op in ADMIN and op not in UNAUDITED:
  target=args.get('project_id') or args.get('id') or args.get('name') or args.get('device_id')
  store.audit_record(op,target or (result.get('id','') if isinstance(result,dict) else ''))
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
  device=request.scope.get('device_id'); admin=request.scope.get('web_admin')
  choices=OPS | (ADMIN if admin else {}) | (DEVICE if device else {})
  if op not in choices: return JSONResponse({'error':'Unknown operation'},status_code=400)
  if admin and op in portal_login.STEPUP and request.scope.get('web_session') and not request.scope.get('web_fresh'):   # a signed-in browser must re-verify before admitting a client or changing how it signs in
   return JSONResponse({'error':f'Confirm it is you again: open {oauth_store.ISSUER}/oauth/portal?stepup=1 (a new tab), sign in, then retry','stepup':True},status_code=403)
  if op=='login_portal_set': args=dict(args,_session_fresh=bool(request.scope.get('web_session') and request.scope.get('web_fresh')))   # decided here, never by the caller
  # Store calls are blocking SQLite work: keep them off the event loop so one big checkpoint does not stall every other request.
  return JSONResponse(await run_in_threadpool(_rpc_call,op,_rpc_args(op,args,device),device,admin,choices))
 except store.Forbidden as e: return JSONResponse({'error':str(e)},status_code=403)
 except (ValueError,TypeError,KeyError,AttributeError) as e: return JSONResponse({'error':str(e),**({'details':e.details} if getattr(e,'details',None) else {})},status_code=409 if str(e).startswith(('Conflict:','Locked:')) else 400)   # details: a merge's conflicts or the locks in the way (hubstore/save_hooks.Refused)
 except sqlite3.OperationalError: return JSONResponse({'error':'Database busy; retry shortly'},status_code=503,headers={'Retry-After':'2'})

async def plugin(request): return FileResponse('client/opencode-plugin.js')
# The portal's pages and scripts carry no version in their names, so a browser must ask again each time (no-cache: it revalidates,
# and an unchanged file costs a 304) or it keeps running the old portal after a deploy. Proxies in front may add stricter rules.
REVALIDATE={'Cache-Control':'no-cache'}
async def home(request): return FileResponse('static/index.html',headers=REVALIDATE)
async def service_worker(request):
 """The portal's service worker (alerts and the installable app): served from the portal's own folder so it may act for every portal page."""
 return FileResponse('static/sw.js',media_type='application/javascript',headers=REVALIDATE)
async def app_manifest(request):
 """The installable app's manifest (Install app, Add to Home Screen): the hub's own name (Settings, then Name and links), so a renamed hub installs
 under its name. Its addresses are relative to the portal, so it works under any path."""
 name=await run_in_threadpool(store.hub_name)
 return JSONResponse(dict(name=name,short_name=name,description='Projects, handoffs, agents and alerts.',start_url='./',scope='./',display='standalone',
  background_color='#0f2a1c',theme_color='#1e7a4c',icons=[dict(src='app-icon/'+f,sizes=f'{s}x{s}',type='image/png',purpose='maskable' if m else 'any') for f,(s,m) in ICONS.items()]),
  media_type='application/manifest+json',headers=REVALIDATE)
async def app_icon_png(request):
 """One of the installable app's icons, drawn the first time it is asked for (hubweb/app_icons.py)."""
 name=request.path_params['name']
 if name not in ICONS: return JSONResponse({'error':'No such icon'},status_code=404)
 return Response(await run_in_threadpool(app_icon,name),media_type='image/png',headers=REVALIDATE)
async def classic(request): return FileResponse('static/classic.html',headers=REVALIDATE)   # the saved pre-animation portal (hubweb/portal_look.py)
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
 try:
  async with mcp.session_manager.run(): yield
 finally: stop.set()
inner=Starlette(routes=[Route('/healthz',health),Route('/',home),Route('/classic',classic),Route('/sw.js',service_worker),Route('/manifest.webmanifest',app_manifest),Route('/app-icon/{name}',app_icon_png),Route('/api/rpc',rpc,methods=['POST']),Route('/api/blob/{hash}',blob_put,methods=['PUT']),Route('/api/blob/{hash}',blob_get,methods=['GET']),Route('/api/project/{project}/{revision:int}/zip',project_zip),Route('/api/client-plugin',plugin),*oauth_web.ROUTES,*setup_web.ROUTES,*device_signin_web.ROUTES,*offsite_web.ROUTES,Mount('/static',Revalidated(directory='static')),Mount('/client',Revalidated(directory='client')),Mount('/',mcp.streamable_http_app())],lifespan=lifespan)

class Guard:
 """Every request passes here first: who is calling (portal token or client key), whether it may use this path and method, and the body cap."""
 def __init__(self,app): self.app=app
 async def __call__(self,scope,receive,send):
  if scope['type']!='http' or scope['path']=='/healthz': return await self.app(scope,receive,send)
  headers=dict(scope['headers']); path=scope['path']
  if oauth_web.is_public(path):  # OAuth discovery, registration, sign-in and token endpoints: public, each protected by its own sign-in or PKCE, never by the portal's web token
   scope['web_admin']=False; scope['device_id']=None
   return await self.app(scope,receive,send)
  auth=headers.get(b'authorization',b'').decode('utf-8','replace')
  token=auth[7:] if auth[:7].lower()=='bearer ' else ''   # another scheme (SWAG's Basic) is no key at all
  token_is_web=secrets.compare_digest(token.encode(),WEB_TOKEN.encode())  # bytes: compare_digest rejects non-ASCII text
  web=fresh=by_session=False
  if token_is_web or not token: web,fresh,by_session=await run_in_threadpool(portal_login.web_auth,headers,token_is_web)
  device=None
  target=await run_in_threadpool(first_run.entry) if not web and not token and path=='/' and scope['method']=='GET' else None   # first-run setup, or the sign-in page
  if target:
   return await HTMLResponse(f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={target}"><title>Sign in</title><a href="{target}">Sign in</a>',status_code=401,headers={'Cache-Control':'no-store'})(scope,receive,send)
  if not web:
   device,status,message=await run_in_threadpool(store.token_auth,token,headers.get(b'x-aihub-fingerprint',b'').decode('ascii','replace').strip().lower())
   if device is None:
    challenge={'WWW-Authenticate':f'Bearer resource_metadata="{oauth_store.ISSUER}/.well-known/oauth-protected-resource"'} if path=='/mcp' and status==401 else {}
    return await JSONResponse({'error':message},status_code=status,headers=challenge)(scope,receive,send)
  refused=self.refusal(scope,headers,path,web,device)
  if refused: return await refused(scope,receive,send)
  scope['web_admin']=web; scope['device_id']=device; scope['web_session']=by_session; scope['web_fresh']=fresh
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
  try: await self.app(scope,bounded_receive,send)
  finally: BODIES.release(held)
 @staticmethod
 def refusal(scope,headers,path,web,device=None):
  """The 403 answer for a request this caller may not make, or None."""
  if web and scope['method'] not in ('GET','HEAD','OPTIONS'):  # every state-changing method, not only POST
   if headers.get(b'x-ai-request')!=b'1' or headers.get(b'origin',b'').decode()!=ORIGIN:
    return JSONResponse({'error':'Invalid web request origin'},status_code=403)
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
app=Guard(inner)
