"""AI Hub server: the Starlette app (uvicorn server:app). Read top-down: settings, MCP, /api/rpc, small routes, app wiring, the Guard.

The pieces live in hubweb/ (map: hubweb/__init__.py) and the storage in hubstore/ (through store.py).
release/build_package.py rewrites the PUBLIC_ORIGIN and allowed_hosts lines below by exact text: keep them as they are.
"""
import contextlib, json, os, secrets, shutil, sqlite3, time
import urllib.parse
from pathlib import Path
from urllib.parse import urlsplit
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, FileResponse, Response
from starlette.routing import Route, Mount
from starlette.staticfiles import StaticFiles
import store
from hubweb import device_signin_web, first_run, mcp_tools, oauth_store, oauth_web, portal_login, setup_web
from starlette.responses import HTMLResponse
from hubweb.archive import project_zip
from hubweb.bodies import BodyTooLarge, read_body, too_large
from hubweb.clients import _latest, _noticed, _version, client_version  # noqa: F401  (_version: used by the tests)
__all__=['app','OPS','VERSION','WEB_TOKEN','MAX_BODY','client_version','_version']  # what other code and the tests use
from hubweb.maintenance import _alert_send, _maintenance
from hubweb.operations import ADMIN, DEVICE, OPS, UNAUDITED
from hubweb.uploads import blob_get, blob_put

VERSION='1.18.0'  # shown by /healthz?full=1 and hub_status; bump with each release
WEB_TOKEN=Path(os.environ.get('WEB_TOKEN_FILE','/run/secrets/web_token')).read_text().strip()
if not WEB_TOKEN: raise RuntimeError('The web token file is empty: refusing to start, because an empty token would make every request without a key an administrator')
ORIGIN=os.environ.get('PUBLIC_ORIGIN','http://localhost:8080')
# Largest request body accepted: a full checkpoint (base64 inflates 50 MiB by a third) plus metadata. Keep nginx client_max_body_size at or above this.
MAX_BODY=int(os.environ.get('AI_MAX_BODY_BYTES',72*1024*1024))
mcp=FastMCP('AI Workspace',instructions=mcp_tools.INSTRUCTIONS,stateless_http=True,json_response=True,transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,allowed_hosts=[urlsplit(ORIGIN).netloc,'localhost:*','127.0.0.1:*','hub:8790'],allowed_origins=[ORIGIN]))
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
 if op in ('checkpoint','restore_revision'): args=dict(args,auth=device or 'web')  # the writer is the authenticated key, whatever the caller sent
 if op=='memory_save': args=dict(args,author=device or 'web')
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
 if device and op=='blobs_missing':
  have=store.allowed_hashes(device,set(args['hashes'])-set(result['missing']))
  result={'missing':[h for h in args['hashes'] if h not in have]}
 if device and op in ('checkpoint','get_project'): result=_noticed(result,device)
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
 except (ValueError,TypeError,KeyError,AttributeError) as e: return JSONResponse({'error':str(e)},status_code=409 if str(e).startswith('Conflict:') else 400)
 except sqlite3.OperationalError: return JSONResponse({'error':'Database busy; retry shortly'},status_code=503,headers={'Retry-After':'2'})

async def plugin(request): return FileResponse('client/opencode-plugin.js')
async def home(request): return FileResponse('static/index.html')
async def classic(request): return FileResponse('static/classic.html')   # the saved pre-animation portal (hubweb/portal_look.py)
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
 try:
  async with mcp.session_manager.run(): yield
 finally: stop.set()
inner=Starlette(routes=[Route('/healthz',health),Route('/',home),Route('/classic',classic),Route('/api/rpc',rpc,methods=['POST']),Route('/api/blob/{hash}',blob_put,methods=['PUT']),Route('/api/blob/{hash}',blob_get,methods=['GET']),Route('/api/project/{project}/{revision:int}/zip',project_zip),Route('/api/client-plugin',plugin),*oauth_web.ROUTES,*setup_web.ROUTES,*device_signin_web.ROUTES,Mount('/static',StaticFiles(directory='static')),Mount('/client',StaticFiles(directory='client')),Mount('/',mcp.streamable_http_app())],lifespan=lifespan)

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
  await self.app(scope,bounded_receive,send)
 @staticmethod
 def refusal(scope,headers,path,web,device=None):
  """The 403 answer for a request this caller may not make, or None."""
  if web and scope['method'] not in ('GET','HEAD','OPTIONS'):  # every state-changing method, not only POST
   if headers.get(b'x-ai-request')!=b'1' or headers.get(b'origin',b'').decode()!=ORIGIN:
    return JSONResponse({'error':'Invalid web request origin'},status_code=403)
  if oauth_store.is_connector(device) and path!='/mcp': return JSONResponse({'error':'This key is a connector key and may only use /mcp'},status_code=403)
  if not web and path not in ('/mcp','/api/rpc','/api/client-plugin') and not path.startswith('/api/blob/'):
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
