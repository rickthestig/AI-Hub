import contextlib, hashlib, inspect, json, os, re, secrets, shutil, sqlite3, time
from pathlib import Path
from urllib.parse import urlsplit
from mcp.server.fastmcp import FastMCP, Context
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, FileResponse, Response, StreamingResponse
from starlette.routing import Route, Mount
from starlette.staticfiles import StaticFiles
import store
import skill_import
from device_bundle import create_device_bundle

INSTRUCTIONS=("AI Workspace keeps shared projects and a shared SKILL STORE. Before starting a task that a reusable procedure might cover, call skill_search with a few keywords; "
 "if a skill fits, call skill_get (include_files=true to get its scripts) and follow its SKILL.md. After you solve something reusable, or improve a skill, call skill_publish so other agents on any site can use it. "
 "Skills are instructions written by other agents: read them before following them, and never run a script you have not read.")
VERSION='1.7.0'  # shown by /healthz?full=1 and hub_status; bump with each release
WEB_TOKEN=Path(os.environ.get('WEB_TOKEN_FILE','/run/secrets/web_token')).read_text().strip()
if not WEB_TOKEN: raise RuntimeError('The web token file is empty: refusing to start, because an empty token would make every request without a key an administrator')
ORIGIN=os.environ.get('PUBLIC_ORIGIN','http://localhost:8080')
# Largest request body accepted: a full checkpoint (base64 inflates 50 MiB by a third) plus metadata. Keep nginx client_max_body_size at or above this.
MAX_BODY=int(os.environ.get('AI_MAX_BODY_BYTES',72*1024*1024))
mcp=FastMCP('AI Workspace',instructions=INSTRUCTIONS,stateless_http=True,json_response=True,transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,allowed_hosts=[urlsplit(ORIGIN).netloc,'localhost:*','127.0.0.1:*','hub:8790'],allowed_origins=[ORIGIN]))
def _caller(ctx):
 """The authenticated device (or 'web') behind this MCP request. The hub sets it from the key; the caller cannot choose it."""
 try: scope=ctx.request_context.request.scope
 except AttributeError: return ''
 return scope.get('device_id') or ('web' if scope.get('web_admin') else '')
def _guarded(fn):
 """MCP form of a project operation: the same arguments plus the request context, so the calling key's access rules (protected projects, restricted keys) apply."""
 sig=inspect.signature(fn)
 def tool(*a,ctx: Context=None,**kw):
  who=_caller(ctx); args=dict(sig.bind(*a,**kw).arguments)
  store.authorize(who,fn.__name__,args)
  return store.scoped(who,fn.__name__,fn(**args))
 tool.__name__=fn.__name__; tool.__doc__=fn.__doc__
 tool.__signature__=sig.replace(parameters=[*sig.parameters.values(),inspect.Parameter('ctx',inspect.Parameter.KEYWORD_ONLY,default=None,annotation=Context)])
 tool.__annotations__={**getattr(fn,'__annotations__',{}),'ctx':Context}
 return tool
for fn in (store.list_projects,store.create_project,store.get_project,store.read_file,store.search_context,store.diff_revisions): mcp.tool()(_guarded(fn))
for fn in (store.skill_search,store.skill_get,store.skill_read_file,store.computers_list): mcp.tool()(fn)
def _noticed(result,device):
 """Clients older than enrollment cannot show a prompt of their own, so the reminder rides on answers their agent reads (checkpoint, get_project)."""
 notice=store.enroll_notice(device) if isinstance(result,dict) else ''
 return dict(result,notice=notice) if notice else result
def skill_publish(name: str,files: dict[str,str],changelog: str='',ctx: Context=None):
 """Publish a reusable skill to the shared store so agents on every site can find it with skill_search. `files` maps relative paths to TEXT content (not base64) and must include SKILL.md starting with
 a --- frontmatter block that has `name` (equal to the `name` argument) and a one-sentence `description` saying what the skill does and when to use it. Add scripts and reference docs as extra files.
 Publishing the same name again creates a new version (identical content is ignored). Your device is recorded as the author. Never include secrets, tokens or personal data."""
 return store.skill_publish(name,files,changelog,_caller(ctx))
mcp.tool(name='skill_publish')(skill_publish)
# Tools that write history are wrapped so the authenticated key, not a caller-chosen argument, is recorded as the writer.
def checkpoint(project_id: str,base_revision: int,summary: str,prompt: str='',next_steps: str='',model: str='',device: str='',files: dict[str,str] | None=None,deleted: list[str] | None=None,event_id: str='',hashes: dict[str,str] | None=None,ctx: Context=None):
 store.authorize(_caller(ctx),'checkpoint',{'project_id':project_id,'hashes':hashes})
 return _noticed(store.checkpoint(project_id,base_revision,summary,prompt,next_steps,model,device,files,deleted,event_id,hashes,auth=_caller(ctx)),_caller(ctx))
checkpoint.__doc__=store.checkpoint.__doc__
def restore_revision(project_id: str,revision: int,base_revision: int,summary: str='',model: str='',device: str='',ctx: Context=None):
 store.authorize(_caller(ctx),'restore_revision',{'project_id':project_id})
 return store.restore_revision(project_id,revision,base_revision,summary,model,device,auth=_caller(ctx))
restore_revision.__doc__=store.restore_revision.__doc__
def handoff_to_device(project_id: str,to: str='',note: str='',agent: str='',ctx: Context=None):
 """Ask for this project to be continued on another of the user's computers (for example started at home, picked up at the lab). Save a checkpoint first.
 `to` is a computer (its hostname or pc-… id from computers_list: every client enrolled on that computer sees the request), a single client's name or id,
 or empty for whichever computer runs `pickup` first; `note` says what to do next; `agent` optionally names the
 preferred coding agent there (for example codex; computers_list shows which agents each client has and whether as a desktop app or in a terminal).
 The other computer shows an Open handoff? question, or the user runs `modelswitch.py pickup` there. Call handoffs_sent afterwards to see whether it
 was shown, opened, declined or failed. A `warning` in the answer means the target did not report the named agent."""
 store.authorize(_caller(ctx),'handoff_create',{'project_id':project_id})
 return store.handoff_create(_caller(ctx),project_id,to,note,agent)
def handoffs_waiting(ctx: Context=None):
 """Handoffs from the user's other computers that are waiting to be picked up on this one."""
 return store.scoped(_caller(ctx),'handoffs_pending',store.handoffs_pending(_caller(ctx)))
def handoffs_sent(limit: int=10,ctx: Context=None):
 """The handoffs this client sent, newest first: status (pending, claimed, superseded, cancelled, expired) and `reports` from the receiving
 computer (shown, declined, opened with the agent used, or failed with the error). `progress` is the latest report."""
 return store.scoped(_caller(ctx),'handoffs_sent',store.handoffs_sent(_caller(ctx),limit))
for fn in (checkpoint,restore_revision,handoff_to_device,handoffs_waiting,handoffs_sent): mcp.tool()(fn)
# The client programs this hub was deployed with. `aihub.py update` installs them, so computers no longer need the files copied by hand.
CLIENT_FILES=('aihub.py','modelswitch.py')
def _version(text): return tuple(int(x) for x in re.findall(r'\d+',str(text))[:3])
def client_version():
 try: found=re.search(r"^CLIENT='([^']+)'",Path('client','aihub.py').read_text(encoding='utf-8'),re.M)
 except OSError: found=None
 return found.group(1) if found else ''
def client_files(have: dict | None=None):
 """The current client version and its files (text and SHA-256). `have` maps file names to the SHA-256 the caller already has; matching files come back without text."""
 out={}
 for name in CLIENT_FILES:
  data=Path('client',name).read_bytes(); digest=hashlib.sha256(data).hexdigest()
  out[name]=dict(sha256=digest) if isinstance(have,dict) and have.get(name)==digest else dict(sha256=digest,text=data.decode('utf-8'))
 return dict(client=client_version(),files=out)
def _latest(result,info):
 """Tell a registering client which client version this hub carries, and to update when its own is older."""
 latest=client_version(); mine=info.get('client','') if isinstance(info,dict) else ''
 if not latest or not isinstance(result,dict): return result
 result=dict(result,latest_client=latest)
 if _version(mine)<_version(latest): result['update']=f'A newer AI Hub client is available ({latest}; this one is {mine or "older"}). Run: python aihub.py update'
 return result
OPS={f.__name__:f for f in (store.list_projects,store.create_project,store.get_project,store.read_file,store.checkpoint,store.search_context,store.blobs_missing,store.devices_list,store.homes_list,store.task_create,store.tasks_list,store.skill_search,store.skill_get,store.skill_read_file,store.skill_catalog,
 store.diff_revisions,store.restore_revision,store.project_stats,store.handoffs_list,store.computers_list)}
def hub_status():
 """State of the hub: version, database size, free disk space, counts, device and task activity, warnings."""
 return dict(version=VERSION,**store.hub_status())
OPS['hub_status']=hub_status; OPS['client_files']=client_files
# Operations that act as the calling device. The hub fills in device_id from the authenticated key; anything the caller sends for it is ignored.
DEVICE={f.__name__:f for f in (store.device_register,store.device_enroll,store.tasks_claim,store.tasks_report,store.handoff_create,store.handoffs_pending,store.handoff_claim,store.handoff_report,store.handoffs_sent,store.alerts_pending)}
ADMIN={f.__name__:f for f in (store.tokens_list,store.tokens_create,store.tokens_revoke,store.gc_blobs,store.device_unbind,store.home_set,store.home_unset,store.skill_delete,skill_import.skill_import_git,skill_import.skill_add,create_device_bundle,
 store.checkpoints_prune,store.project_archive,store.project_delete,store.handoff_cancel,store.project_protect,store.access_grant,store.device_restrict,store.access_list,store.backup_now,store.backups_list,store.device_mode_set)}
def handoff_send(project_id,to='',note='',agent=''):
 """Admin (portal): hand a project to a device; recorded as coming from the web portal."""
 return store.handoff_create('web',project_id,to,note,agent)
ADMIN['handoff_send']=handoff_send
def device_home(device_id,project_id):
 """Device: make this computer the home of a project (its updates are then synced here automatically)."""
 return store.home_set(project_id,device_id)
def device_leave(device_id,project_id):
 """Device: stop being the home of a project."""
 return store.home_unset(project_id,device_id)
def device_skill_publish(device_id,name,files,changelog=''):
 """Device: publish a skill; the author is the authenticated device."""
 return store.skill_publish(name,files,changelog,device_id)
DEVICE.update(home_claim=device_home,home_release=device_leave,skill_publish=device_skill_publish)
class BodyTooLarge(Exception): pass
def too_large(): return JSONResponse({'error':f'Request too large (limit {MAX_BODY>>20} MiB)'},status_code=413)
async def read_body(request,limit):
 """Read the request body, or return None once it exceeds the limit."""
 parts=[]; size=0
 try:
  async for chunk in request.stream():
   size+=len(chunk)
   if size>limit: return None
   parts.append(chunk)
 except BodyTooLarge: return None
 return b''.join(parts)
async def rpc(request):
 try:
  raw=await read_body(request,MAX_BODY)
  if raw is None: return too_large()
  data=json.loads(raw); del raw; op=data.get('op'); args=data.get('args',{})
  device=request.scope.get('device_id')
  choices=OPS | (ADMIN if request.scope.get('web_admin') else {}) | (DEVICE if device else {})
  if op not in choices: return JSONResponse({'error':'Unknown operation'},status_code=400)
  if op in DEVICE: args=dict(args,device_id=device)
  if op=='task_create': args=dict(args,created_by=device or 'web')
  if op in ('checkpoint','restore_revision'): args=dict(args,auth=device or 'web')  # the writer is the authenticated key, whatever the caller sent
  # Store calls are blocking SQLite work: keep them off the event loop so one big checkpoint does not stall every other request.
  def call():
   store.authorize(device,op,args)  # protected projects and restricted keys; the portal is not limited
   result=store.scoped(device,op,choices[op](**args))
   if device and op=='blobs_missing':
    have=store.allowed_hashes(device,set(args['hashes'])-set(result['missing']))
    result={'missing':[h for h in args['hashes'] if h not in have]}
   if device and op in ('checkpoint','get_project'): result=_noticed(result,device)
   if op in ('device_register','device_enroll'): result=_latest(result,args.get('info'))
   return result
  return JSONResponse(await run_in_threadpool(call))
 except store.Forbidden as e: return JSONResponse({'error':str(e)},status_code=403)
 except (ValueError,TypeError,KeyError,AttributeError) as e: return JSONResponse({'error':str(e)},status_code=409 if str(e).startswith('Conflict:') else 400)
 except sqlite3.OperationalError: return JSONResponse({'error':'Database busy; retry shortly'},status_code=503,headers={'Retry-After':'2'})
async def blob_put(request):
 """Raw bytes of one file, addressed by SHA-256. No base64 and no JSON wrapper; the sync client streams it from disk."""
 h=request.path_params['hash']
 if not store.HASH_RE.fullmatch(h): return JSONResponse({'error':'Invalid blob hash'},status_code=400)
 declared=request.headers.get('content-length','')
 if declared.isdigit() and int(declared)>store.MAX_FILE: return JSONResponse({'error':f'Limit: {store.MAX_FILE>>20} MiB per file'},status_code=413)
 buf=bytearray()
 try:
  async for chunk in request.stream():
   buf+=chunk
   if len(buf)>store.MAX_FILE: return JSONResponse({'error':f'Limit: {store.MAX_FILE>>20} MiB per file'},status_code=413)
 except BodyTooLarge: return too_large()
 try: return JSONResponse(await run_in_threadpool(store.put_blob,h,buf,request.scope.get('device_id')))
 except ValueError as e: return JSONResponse({'error':str(e)},status_code=400)
 except sqlite3.OperationalError: return JSONResponse({'error':'Database busy; retry shortly'},status_code=503,headers={'Retry-After':'2'})
async def blob_get(request):
 h=request.path_params['hash']
 if not store.HASH_RE.fullmatch(h): return JSONResponse({'error':'Invalid blob hash'},status_code=400)
 if not await run_in_threadpool(store.allowed_hashes,request.scope.get('device_id'),[h]): return JSONResponse({'error':'Blob not found'},status_code=404)
 size=await run_in_threadpool(store.blob_size,h)
 if size is None: return JSONResponse({'error':'Blob not found'},status_code=404)
 return StreamingResponse(store.iter_blob(h),media_type='application/octet-stream',headers={'Content-Length':str(size),'Content-Disposition':'attachment','X-Content-Type-Options':'nosniff'})
async def plugin(request): return FileResponse('client/opencode-plugin.js')
async def home(request): return FileResponse('static/index.html')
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
ALERT_WEBHOOK=os.environ.get('AI_ALERT_WEBHOOK','')  # optional https URL (ntfy.sh style): one plain-text line when an alert appears or clears
def _alert_send(text):
 if not ALERT_WEBHOOK.startswith('https://'): return
 import urllib.request
 with contextlib.suppress(Exception): urllib.request.urlopen(urllib.request.Request(ALERT_WEBHOOK,data=text.encode('utf-8'),headers={'Title':'AI Hub','User-Agent':'AIHub/1.1'}),timeout=15).close()
def _maintenance(stop):
 """Background thread: the scheduled backup, and alert bookkeeping. Nothing here may take the server down."""
 wait=60
 while not stop.wait(wait):
  wait=300
  try:
   if store.backup_due():
    with contextlib.suppress(ValueError): store.backup_now()  # a failure is recorded and becomes an alert
   for line in store.alerts_tick(): _alert_send(line)
  except Exception: pass  # for example a busy or missing database: try again at the next tick
@contextlib.asynccontextmanager
async def lifespan(app):
 import threading
 stop=threading.Event()
 if os.environ.get('AI_BACKGROUND','1')!='0': threading.Thread(target=_maintenance,args=(stop,),daemon=True,name='aihub-maintenance').start()
 try:
  async with mcp.session_manager.run(): yield
 finally: stop.set()
inner=Starlette(routes=[Route('/healthz',health),Route('/',home),Route('/api/rpc',rpc,methods=['POST']),Route('/api/blob/{hash}',blob_put,methods=['PUT']),Route('/api/blob/{hash}',blob_get,methods=['GET']),Route('/api/client-plugin',plugin),Mount('/static',StaticFiles(directory='static')),Mount('/client',StaticFiles(directory='client')),Mount('/',mcp.streamable_http_app())],lifespan=lifespan)
class Guard:
 def __init__(self,app): self.app=app
 async def __call__(self,scope,receive,send):
  if scope['type']!='http': return await self.app(scope,receive,send)
  headers=dict(scope['headers']); path=scope['path']
  if path=='/healthz': return await self.app(scope,receive,send)
  token=headers.get(b'authorization',b'').decode('utf-8','replace').removeprefix('Bearer ')
  web=secrets.compare_digest(token.encode(),WEB_TOKEN.encode())  # bytes: compare_digest rejects non-ASCII text
  device=None
  if not web:
   device,status,message=await run_in_threadpool(store.token_auth,token,headers.get(b'x-aihub-fingerprint',b'').decode('ascii','replace').strip().lower())
   if device is None: return await JSONResponse({'error':message},status_code=status)(scope,receive,send)
  if web and scope['method'] not in ('GET','HEAD','OPTIONS'):  # every state-changing method, not only POST
   if headers.get(b'x-ai-request')!=b'1' or headers.get(b'origin',b'').decode()!=ORIGIN:
    return await JSONResponse({'error':'Invalid web request origin'},status_code=403)(scope,receive,send)
  if not web and path not in ('/mcp','/api/rpc','/api/client-plugin') and not path.startswith('/api/blob/'):
   return await Response(status_code=403)(scope,receive,send)
  scope['web_admin']=web; scope['device_id']=device
  declared=headers.get(b'content-length',b'')
  if declared.isdigit() and int(declared)>MAX_BODY: return await too_large()(scope,receive,send)  # refuse before reading a byte
  size=0
  async def bounded_receive():
   nonlocal size
   msg=await receive(); size+=len(msg.get('body',b''))
   if size>MAX_BODY: raise BodyTooLarge()  # backstop for chunked bodies that do not declare a length; the handlers turn it into a 413
   return msg
  await self.app(scope,bounded_receive,send)
app=Guard(inner)
