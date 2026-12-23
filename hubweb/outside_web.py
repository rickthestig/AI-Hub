"""The address behind Start from outside (hub 1.261.0; hubstore/outside.py says what becomes of a call, docs/start-from-outside.md).

  POST /remote/in/<odt_...>    a script, a phone shortcut or an automation: the address is the secret
  POST /remote/in              the same with Authorization: Bearer odt_..., so that it stands in no log on the way
  POST /remote/in/<od_...>     a service that signs its messages (Standard Webhooks, or GitHub's X-Hub-Signature-256): the id is no secret

Behind every proxy the hub ships, /remote/X goes to /api/X without the proxy's own sign-in, as for a share link. A path of its own in the Guard
(server.py): only its own token or signature opens it, never the portal's web token, a session or a key, and it opens nothing else.
JSON, form fields or plain text, at most BODY_MAX, read within BODY_SECONDS. What was received is answered with 202 and the same words whatever becomes of it.
GET never does anything: mail scanners and link previews open every address they see. An unknown, turned-off or replaced address is a plain 404, a wrong
signature a 401; both are recorded as refused (capped per address, never with the token). What a call starts is recorded by hubstore/outside.py."""
import asyncio, sqlite3
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
import store
from hubweb import audit_web

PATHS=('/api/in','/remote/in')   # a hub with no proxy in front gets the proxies' path as is
BODY_MAX=64*1024; BODY_SECONDS=20
HEADERS={'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','X-Robots-Tag':'noindex, nofollow, noarchive',
 'Content-Security-Policy':"default-src 'none'; sandbox",'Cross-Origin-Resource-Policy':'same-origin'}
def is_outside(path): return path in PATHS or path.startswith(tuple(p+'/' for p in PATHS))

class _TooBig(Exception): pass
async def _raw(request):
 size=0; parts=[]
 async for chunk in request.stream():
  size+=len(chunk)
  if size>BODY_MAX: raise _TooBig()   # counted as it is read: a length may be missing, or wrong
  parts.append(chunk)
 return b''.join(parts)
def _said(text,status,**headers): return Response(text+'\n',status_code=status,media_type='text/plain',headers=dict(HEADERS,**headers))
def _refused(request,why):
 audit_web.note(request,'outside_call','Start from outside',kind='sign-in'); audit_web.refuse(request,why)

async def take(request):
 if request.method!='POST': return _said('Send it with POST.',405,Allow='POST')
 call=audit_web.of(request.scope); auth=request.headers.get('authorization','')
 name=request.path_params.get('name') or (auth[7:].strip() if auth[:7].lower()=='bearer ' else '')
 try:
  door=await run_in_threadpool(store.outside_find,name)
  if door is None: _refused(request,'Unknown, replaced or turned-off address'); return _said('This address is not active.',404)
  if (length:=request.headers.get('content-length','')).isdigit() and int(length[:12])>BODY_MAX: raise _TooBig()
  raw=await asyncio.wait_for(_raw(request),BODY_SECONDS)
  await run_in_threadpool(store.outside_take,door,raw,request.headers.get('content-type',''),{k.lower():v for k,v in request.headers.items()})
 except store.OutsideRefused as e:
  if e.proven and call: call.throttle=False; call.handled=True
  else: _refused(request,e.why)
  return _said({400:f'Not taken: {e.why}. Send a JSON object, form fields or plain text.',401:'The signature does not match.',404:'This address is not active.',429:'Too many calls. Try again later.'}.get(e.status,'Not ready. Try again later.'),
   e.status,**({'Retry-After':str(e.wait or 60)} if e.status in (429,503) else {}))
 except _TooBig: return _said(f'Too large: at most {BODY_MAX//1024} KB.',413)
 except asyncio.TimeoutError: return _said('The message took too long to arrive.',408)
 except ClientDisconnect: return _said('Gone.',400)
 except sqlite3.OperationalError as e:
  status,_why,_=store.db_answer(e,'a call from outside','The hub is busy. Try again in a moment.')
  return _said('The hub is busy. Try again later.',status,**{'Retry-After':'60'})
 if call: call.throttle=False; call.handled=True   # received: what it starts is recorded, a call is not
 return JSONResponse({'received':True},status_code=202,headers=HEADERS)

METHODS=['GET','HEAD','POST','PUT','PATCH','DELETE','OPTIONS']   # each answered here, or the ones left out would go on to /mcp's own routes
ROUTES=[Route(p+tail,take,methods=METHODS) for p in PATHS for tail in ('','/{name}')]
