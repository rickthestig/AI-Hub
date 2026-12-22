"""The admin API and the metrics endpoint over HTTP (hub 1.65.0; keys, scopes and the metrics themselves: hubstore/admin_api.py; setup:
docs/admin-api.md). Scripts call the hub's address plus /admin-api/v1 (https://<your hub>/ai/admin-api/v1 behind the bundled proxy, which needs
its /ai/admin-api/ block):

  GET  /admin-api/v1/whoami      this key: its name, scopes, end date, calls a minute, and the hub's version and mode
  GET  /admin-api/v1/ops         the operations this key may call, each with its scope and what it does
  POST /admin-api/v1/ops/{op}    call one: the body is its arguments as a JSON object ({} or nothing for none); the answer is its result
  GET  /admin-api/v1/metrics     Prometheus text format, or OpenMetrics when the Accept header asks for it; needs the metrics scope

Every request needs Authorization: Bearer aia_... A public path in the Guard (server.py): never the portal's web token, a person's session or a
computer's key, and a key from here reaches nothing else. A request without a good key is a 401, recorded as refused (capped per address).
Every call to an operation is an audit trail entry as "Admin API: <key name>" with via admin-api, refused ones too; whoami, ops and metrics
are not recorded unless refused. Errors are JSON {"error": ...}: 400 bad arguments, 401 no key, 403 not allowed (scope, a multi-user rule, the
network, the end date), 404 no such operation, 409 conflict, 413 a body over 1 MB, 429 over the key's calls a minute (Retry-After), 503 busy."""
import json, math, sqlite3
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
import store
from hubweb import audit_web, http_metrics
from hubweb.operations import ADMIN, OPS, UNAUDITED

PREFIX='/admin-api/v1'
BODY_MAX=1<<20
VERSION=['']   # server.py puts the hub's version here
PROM='text/plain; version=0.0.4; charset=utf-8'
OPENMETRICS='application/openmetrics-text; version=1.0.0; charset=utf-8'
def is_admin_api(path): return path=='/admin-api' or path.startswith('/admin-api/')
def _json(data,status=200,headers=None): return JSONResponse(data,status_code=status,headers={'Cache-Control':'no-store',**(headers or {})})
class _TooLarge(Exception): pass

def _refused(request,why,op='admin_api_key',key=None,count='refused'):
 call=audit_web.of(request.scope)
 if call: audit_web.note(request,op,request.url.path,kind='sign-in' if op=='admin_api_key' else None); audit_web.refuse(request,why)
 if key: store.admin_api_count(key,count)
async def _key(request):
 """(key, None) for a good key, else (None, the answer to send)."""
 call=audit_web.of(request.scope)
 auth=request.headers.get('authorization','')
 secret=auth[7:].strip() if auth[:7].lower()=='bearer ' else ''
 key,why=await run_in_threadpool(store.admin_api_auth,secret,call.address if call else '')
 if not key:
  _refused(request,'No valid admin API key')
  return None,_json({'error':'An admin API key is required (Authorization: Bearer aia_...): an owner makes one in Settings, Security, Admin API'},401,{'WWW-Authenticate':'Bearer realm="admin-api"'})
 if call: call.throttle=False; call.key=key['id']; call.key_label='Admin API: '+key['label']
 if why:
  _refused(request,why,key=key); return None,_json({'error':why},403)
 try: store.admin_api_rate(key)
 except store.RateLimited as e:
  _refused(request,str(e),key=key,count='limited'); return None,_json({'error':str(e)},429,{'Retry-After':str(max(1,math.ceil(e.retry_after)))})
 return key,None
def _read_done(request):
 call=audit_web.of(request.scope)
 if call: call.handled=True   # a successful read is not recorded

async def _body(request):
 size=0; parts=[]
 async for chunk in request.stream():
  size+=len(chunk)
  if size>BODY_MAX: raise _TooLarge()
  parts.append(chunk)
 raw=b''.join(parts).strip()
 if not raw: return {}
 data=json.loads(raw)
 if not isinstance(data,dict): raise ValueError('The body must be a JSON object of the operation\'s arguments')
 return data

def _run(key,op,args,call):
 """Blocking: one operation as this key, written to the audit trail (via admin-api) and counted for the metrics."""
 seen=audit_web.prepare(args); by='admin API key '+key['label']
 watch=op in store.ADMIN_WATCH
 before=store.admins_snapshot() if watch else None
 try:
  why=store.admin_api_refusal(key,op)
  if why: raise store.Forbidden(why)
  bad=[k for k in args if not isinstance(k,str) or k.startswith('_') or k in store.API_SERVER_ARGS.get(op,())]
  if bad: raise ValueError(f'{bad[0]} is set by the hub, not by the caller')
  store.admin_api_preflight(key,op,args)
  run=dict(args)
  if op in store.API_AUTH_OPS: run['auth']='web'   # the portal's view, as server._rpc_args gives the portal
  if op in store.ADMIN_ACTOR_OPS: run['_actor']=store.admin_api_actor(key)
  store.authorize(None,op,run)   # as for the portal (server._rpc_run)
  result=store.scoped(None,op,(ADMIN.get(op) or OPS[op])(**run))
  if op in ADMIN and op not in UNAUDITED:
   target=args.get('project_id') or args.get('id') or args.get('name') or args.get('device_id')
   store.audit_record(op,target or (result.get('id','') if isinstance(result,dict) else ''),by)
 except Exception as e:
  audit_web.done(call,op,seen,None,e,'admin-api'); store.admin_api_count(key,'refused' if isinstance(e,PermissionError) else 'failed')
  if watch: _changed(before,by,key,call)
  raise
 audit_web.done(call,op,seen,result,None,'admin-api'); store.admin_api_count(key,'ok')
 if watch: _changed(before,by,key,call)
 return result
def _changed(before,by,key,call):
 try: store.admins_changed(before,by,key['id'],call.address if call else '',label='Admin API: '+key['label'])
 except Exception: pass   # recording never stops a call

async def whoami(request):
 key,answer=await _key(request)
 if answer: return answer
 _read_done(request)
 info=await run_in_threadpool(store.admin_api_whoami,key)
 return _json(dict(info,version=VERSION[0]))
async def ops(request):
 key,answer=await _key(request)
 if answer: return answer
 _read_done(request)
 out=[]
 for op,scope in sorted(store.admin_api_ops_of(key).items()):
  fn=ADMIN.get(op) or OPS.get(op)
  if fn is None: continue
  doc=' '.join((fn.__doc__ or '').split())
  out.append(dict(op=op,scope=scope,text=doc[:600]))
 return _json(dict(ops=out,call='POST '+PREFIX+'/ops/{op} with its arguments as a JSON object'))
async def call_op(request):
 key,answer=await _key(request)
 if answer: return answer
 op=request.path_params['op']; call=audit_web.of(request.scope)
 if op not in ADMIN and op not in OPS:
  _refused(request,'No such operation',op='admin_api_call',key=key,count='failed')
  return _json({'error':'No such operation: GET '+PREFIX+'/ops lists what this key may call'},404)
 try:
  try: args=await _body(request)
  except _TooLarge:
   await run_in_threadpool(audit_web.done,call,op,{},None,ValueError('The body is larger than 1 MB'),'admin-api')
   return _json({'error':'The body is larger than 1 MB'},413)
  except ValueError as e:
   await run_in_threadpool(audit_web.done,call,op,{},None,ValueError('The body is not a JSON object'),'admin-api')
   return _json({'error':str(e) if 'JSON object' in str(e) else 'The body is not JSON'},400)
  result=await run_in_threadpool(_run,key,op,args,call)
  return _json(result)
 except store.Forbidden as e: return _json({'error':str(e)},403)
 except PermissionError as e: return _json({'error':str(e)},403)
 except (ValueError,TypeError,KeyError,AttributeError) as e:
  return _json({'error':str(e),**({'details':e.details} if getattr(e,'details',None) else {})},409 if str(e).startswith(('Conflict:','Locked:')) else 400)
 except sqlite3.IntegrityError as e:
  if 'legal hold' not in str(e): return _json({'error':'The hub could not do that'},500)
  return _json({'error':str(e)+". Settings, Data shows the hold; ending it is an owner's call"},400)
 except sqlite3.OperationalError as e: status,why,headers=store.db_answer(e,'the admin API','The hub is busy: retry shortly'); return _json({'error':why},status,headers)
 except Exception: return _json({'error':'The hub could not do that'},500)   # a bug: never a trace
async def metrics(request):
 key,answer=await _key(request)
 if answer: return answer
 if 'metrics' not in key['scopes']:
  _refused(request,'This admin API key does not have the metrics scope',op='admin_api_metrics',key=key)
  return _json({'error':'This admin API key does not have the metrics scope'},403)
 _read_done(request)
 try: db=await run_in_threadpool(store.admin_api_metrics_db)
 except sqlite3.OperationalError as e: status,why,headers=store.db_answer(e,'the admin API','The hub is busy: retry shortly'); return _json({'error':why},status,headers)
 fams=[dict(name='aihub_build_info',type='info',help="The hub's version and mode",samples=[('',dict(version=VERSION[0],mode='multi' if key['multi'] else 'single'),1)]),
  *db,*http_metrics.families(),
  dict(name='aihub_audit_unwritten_total',type='counter',help='Audit trail entries that could not be written since the hub started',samples=[('',{},audit_web.FAILED[0])]),
  dict(name='aihub_admin_api_calls_total',type='counter',help='Admin API calls since the hub started, by key name and outcome',
   samples=[('',dict(key=k,outcome=o),n) for (k,o),n in sorted(store.API_CALL_COUNTS.items())])]
 om='application/openmetrics-text' in request.headers.get('accept','')
 return Response(store.metrics_text(fams,om),media_type=OPENMETRICS if om else PROM,headers={'Cache-Control':'no-store'})
async def not_found(request):
 key,answer=await _key(request)
 if answer: return answer
 _read_done(request)
 return _json({'error':'No such admin API path: '+PREFIX+'/whoami, /ops, /ops/{op} or /metrics'},404)

ROUTES=[Route(PREFIX+'/whoami',whoami),Route(PREFIX+'/ops',ops),Route(PREFIX+'/ops/{op}',call_op,methods=['POST']),Route(PREFIX+'/metrics',metrics),
 Route('/admin-api',not_found,methods=['GET','POST','PUT','PATCH','DELETE']),Route('/admin-api/{rest:path}',not_found,methods=['GET','POST','PUT','PATCH','DELETE'])]
