"""SCIM 2.0 provisioning over HTTP (hub 1.46.0, RFC 7644; what is stored: hubstore/scim.py). The identity provider calls it at the hub's address
plus /scim/v2 (https://<your hub>/ai/scim/v2 behind the bundled proxy, which needs its /ai/scim/ block: docs/provisioning.md).

  GET                 /scim/v2/ServiceProviderConfig, /ResourceTypes[/{id}], /Schemas[/{id}]
  GET, POST           /scim/v2/Users   (filter: userName, externalId, id or emails eq "..."; startIndex, count)
  GET, PUT, PATCH, DELETE  /scim/v2/Users/{id}
  GET, POST           /scim/v2/Groups  (filter: displayName, externalId, id or members[value eq "..."]; excludedAttributes=members)
  GET, PUT, PATCH, DELETE  /scim/v2/Groups/{id}

Every call needs Authorization: Bearer scim_... (a provisioning token an owner made in the portal; hashed at rest). A public path in the Guard
(server.py): never the portal's web token, a person's session or a computer's key. A call without a good token is a 401, recorded as refused
(capped per address, like the OAuth pages). Each change is written to the audit trail as its own entries (scim_user_created, scim_user_offboarded,
scim_group_patched, ...), with the token's name as "Provisioning: <name>", the address and via "scim"; reads are not recorded. A change to a
person that takes away a hub admin role is also an admin_change entry and alert (hubstore/admins.py). Bodies are JSON of up to 1 MB; answers
are application/scim+json."""
import json, sqlite3
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response
from starlette.routing import Route
import store
from hubweb import audit_web, oauth_store as o

PREFIX='/scim/v2'
BODY_MAX=1<<20
TYPE='application/scim+json'
def is_scim(path): return path==PREFIX or path.startswith(PREFIX+'/')
def base(): return o.ISSUER+PREFIX

def _answer(data,status=200,headers=None):
 return Response(json.dumps(data,ensure_ascii=False),status_code=status,media_type=TYPE,headers={'Cache-Control':'no-store',**(headers or {})})
def _error(e,headers=None): return _answer(store.scim_error_body(e),e.status,headers)
async def _body(request):
 size=0; parts=[]
 async for chunk in request.stream():
  size+=len(chunk)
  if size>BODY_MAX: raise store.ScimError(413,'The body is larger than 1 MB','tooLarge')
  parts.append(chunk)
 try: data=json.loads(b''.join(parts) or b'null')
 except ValueError: raise store.ScimError(400,'The body is not JSON','invalidSyntax')
 if not isinstance(data,dict): raise store.ScimError(400,'The body must be a JSON object','invalidSyntax')
 return data

def _token(request):
 auth=request.headers.get('authorization','')
 return auth[7:].strip() if auth[:7].lower()=='bearer ' else ''
def _record(call,token,entries,outcome='ok'):
 """Write the store's (op, target, detail) entries to the audit trail as the provider's token. Blocking: run it in a thread."""
 for op,target,detail in entries:
  audit_web._write(dict(op=op,outcome=outcome,kind='change',key=token['id'],key_label='Provisioning: '+token['label'],target=str(target)[:200],
   address=call.address if call else '',via='scim',detail=detail))
 if call: call.handled=True
def _changed(before,token,call):
 try: store.admins_changed(before,f"the identity provider ({token['label']})",token['id'],call.address if call else '',label='Provisioning: '+token['label'])
 except Exception: pass   # recording never stops a call

async def _guarded(request,run,change=None,watch=False):
 """Check the token and the hub mode, run the call in a thread and answer it. change: the op name a failed change is recorded under."""
 call=audit_web.of(request.scope)
 token=await run_in_threadpool(store.scim_auth,_token(request))
 if not token:
  if call: audit_web.note(request,'scim_auth',request.url.path,kind='sign-in'); audit_web.refuse(request,'No valid provisioning token')
  return _answer(store.scim_error_body(store.ScimError(401,'A provisioning token is required (Authorization: Bearer scim_...)')),401,{'WWW-Authenticate':'Bearer realm="scim"'})
 if call: call.throttle=False; call.key=token['id']; call.key_label='Provisioning: '+token['label']
 by=f"the identity provider ({token['label']})"
 try:
  why=await run_in_threadpool(store.scim_ready)
  if why: raise store.ScimError(403,why)
  body=await _body(request) if request.method in ('POST','PUT','PATCH') else None
  before=await run_in_threadpool(store.admins_snapshot) if watch else None
  try: data,entries,status=await run_in_threadpool(run,body,by)
  finally:
   if watch: await run_in_threadpool(_changed,before,token,call)
  if entries: await run_in_threadpool(_record,call,token,entries)
  if status==204: return Response(status_code=204,headers={'Cache-Control':'no-store'})
  return _answer(data,status,{'Location':data['meta']['location']} if status==201 and isinstance(data,dict) and data.get('meta') else None)
 except store.ScimError as e:
  if change and e.status not in (401,404) and call:
   audit_web.note(request,change,request.url.path,why=e.detail,status=e.status); call.outcome='refused' if e.status in (403,409) else 'failed'
  return _error(e)
 except sqlite3.OperationalError as e:
  status,why,headers=store.db_answer(e,'provisioning (SCIM)','The hub is busy: retry shortly'); return _error(store.ScimError(status,why),headers)
 except Exception as e:   # a bug: answer in SCIM's shape, never with a trace
  if call: audit_web.note(request,change or 'scim_call',request.url.path,why=type(e).__name__); call.outcome='failed'
  return _error(store.ScimError(500,'The hub could not do that'))

def _q(request,name): return request.query_params.get(name) or request.query_params.get(name.lower()) or ''
def _members(request):
 return 'members' not in {a.strip().lower() for a in _q(request,'excludedAttributes').split(',')}

async def service_provider_config(request):
 return await _guarded(request,lambda body,by:(store.scim_service_provider_config(base()),None,200))
async def resource_types(request):
 rid=request.path_params.get('id')
 def run(body,by):
  types=store.scim_resource_types(base())
  if rid is None: return {'schemas':[store.S_LIST],'totalResults':len(types),'startIndex':1,'itemsPerPage':len(types),'Resources':types},None,200
  for t in types:
   if t['id']==rid: return t,None,200
  raise store.ScimError(404,'No such resource type')
 return await _guarded(request,run)
async def schemas(request):
 sid=request.path_params.get('id')
 def run(body,by):
  items=store.scim_schemas(base())
  if sid is None: return {'schemas':[store.S_LIST],'totalResults':len(items),'startIndex':1,'itemsPerPage':len(items),'Resources':items},None,200
  for s in items:
   if s['id']==sid: return s,None,200
  raise store.ScimError(404,'No such schema')
 return await _guarded(request,run)

async def users(request):
 if request.method=='GET':
  return await _guarded(request,lambda body,by:(store.scim_users_list(base(),_q(request,'filter'),_q(request,'startIndex'),_q(request,'count') or None),None,200))
 def create(body,by):
  res,entries=store.scim_user_create(base(),body,by); return res,entries,201
 return await _guarded(request,create,'scim_user_create',watch=True)
async def user(request):
 uid=request.path_params['id']
 if request.method=='GET': return await _guarded(request,lambda body,by:(store.scim_user_get(base(),uid),None,200))
 if request.method=='DELETE':
  return await _guarded(request,lambda body,by:(None,store.scim_user_delete(uid,by),204),'scim_user_delete',watch=True)
 fn=store.scim_user_replace if request.method=='PUT' else store.scim_user_patch
 def change(body,by):
  res,entries=fn(base(),uid,body,by); return res,entries,200
 return await _guarded(request,change,'scim_user_replace' if request.method=='PUT' else 'scim_user_patch',watch=True)
async def groups(request):
 if request.method=='GET':
  return await _guarded(request,lambda body,by:(store.scim_groups_list(base(),_q(request,'filter'),_q(request,'startIndex'),_q(request,'count') or None,_members(request)),None,200))
 def create(body,by):
  res,entries=store.scim_group_create(base(),body,by); return res,entries,201
 return await _guarded(request,create,'scim_group_create')
async def group(request):
 gid=request.path_params['id']
 if request.method=='GET': return await _guarded(request,lambda body,by:(store.scim_group_get(base(),gid,_members(request)),None,200))
 if request.method=='DELETE':
  return await _guarded(request,lambda body,by:(None,store.scim_group_delete(gid,by),204),'scim_group_delete')
 fn=store.scim_group_replace if request.method=='PUT' else store.scim_group_patch
 def change(body,by):
  res,entries=fn(base(),gid,body,by); return res,entries,200
 return await _guarded(request,change,'scim_group_replace' if request.method=='PUT' else 'scim_group_patch')

ROUTES=[Route(PREFIX+'/ServiceProviderConfig',service_provider_config),Route(PREFIX+'/ResourceTypes',resource_types),Route(PREFIX+'/ResourceTypes/{id}',resource_types),
 Route(PREFIX+'/Schemas',schemas),Route(PREFIX+'/Schemas/{id:path}',schemas),Route(PREFIX+'/Users',users,methods=['GET','POST']),
 Route(PREFIX+'/Users/{id}',user,methods=['GET','PUT','PATCH','DELETE']),Route(PREFIX+'/Groups',groups,methods=['GET','POST']),
 Route(PREFIX+'/Groups/{id}',group,methods=['GET','PUT','PATCH','DELETE'])]
