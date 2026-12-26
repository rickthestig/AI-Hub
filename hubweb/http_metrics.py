"""Request counts for the metrics endpoint (hub 1.65.0; hubweb/admin_api_web.py serves them, docs/admin-api.md): every answer the hub gives, by
the kind of path and the status class, and the time each took. Kept in this process since it started (a restart starts them at 0, which
Prometheus handles as a counter reset). No path, key, person or address is kept, so the labels stay few: about a dozen routes and five classes.
server.py wraps the whole app in Counted, outside the Guard, so refused requests count too."""
import threading, time

ROUTES=(('/mcp','mcp'),('/api/rpc','rpc'),('/oauth/preview/','preview'),('/api/preview-line/','preview'),('/api/find-line/','preview'),('/api/blob/','files'),('/api/project/','files'),('/api/','api'),('/oauth/','sign_in'),('/.well-known/','sign_in'),
 ('/scim/','scim'),('/chat/','chat'),('/admin-api/','admin_api'),('/static/','static'),('/client/','static'),('/app-icon/','static'),('/healthz','health'))
_COUNTS={}; _TIME={}; _LOCK=threading.Lock()

def route_of(path):
 """The kind of path, never the path itself: mcp, rpc, files, api, preview, sign_in, scim, chat, admin_api, static, health or portal."""
 for prefix,name in ROUTES:
  if path==prefix.rstrip('/') or path.startswith(prefix): return name
 return 'portal'
def record(route,status,seconds):
 cls=f'{status//100}xx' if 200<=status<600 else '1xx' if 100<=status<200 else '5xx'   # no answer at all (an error before it) counts as 5xx
 with _LOCK:
  _COUNTS[(route,cls)]=_COUNTS.get((route,cls),0)+1
  total,n=_TIME.get(route,(0.0,0)); _TIME[route]=(total+max(0.0,seconds),n+1)
def forget():
 """Start the counts again (tests)."""
 with _LOCK: _COUNTS.clear(); _TIME.clear()

class Counted:
 """ASGI middleware: count each HTTP answer and its time. Anything else (lifespan) passes straight through."""
 def __init__(self,app): self.app=app
 async def __call__(self,scope,receive,send):
  if scope['type']!='http': return await self.app(scope,receive,send)
  start=time.perf_counter(); status=[0]
  async def sent(message):
   if message['type']=='http.response.start': status[0]=message['status']
   await send(message)
  try: await self.app(scope,receive,sent)
  finally: record(route_of(scope.get('path','')),status[0],time.perf_counter()-start)

def families():
 """The two families for hubstore/admin_api.py metrics_text: aihub_http_requests_total (counter) and aihub_http_request_duration_seconds
 (summary: _sum and _count per route)."""
 with _LOCK: counts=dict(_COUNTS); times=dict(_TIME)
 reqs=[('',dict(route=r,code=c),n) for (r,c),n in sorted(counts.items())]
 dur=[]
 for r,(total,n) in sorted(times.items()): dur+= [('_sum',dict(route=r),round(total,6)),('_count',dict(route=r),n)]
 return [dict(name='aihub_http_requests_total',type='counter',help='HTTP answers since the hub started, by kind of path and status class',samples=reqs),
  dict(name='aihub_http_request_duration_seconds',type='summary',help='Time to answer HTTP requests since the hub started, by kind of path',samples=dur)]
