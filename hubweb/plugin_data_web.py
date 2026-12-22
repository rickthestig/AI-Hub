"""Data collector plugins reading what happens on the hub over HTTP (hub 1.113.0; what they read: hubstore/plugin_data.py; docs/plugins.md).

  GET /api/plugin-data?kinds=agents,board,responses,needs_you,handoffs&since=<now of the last answer>&limit=<1 to 500>
      Authorization: Bearer apd_...

Behind every proxy the hub ships this is https://<your hub>/remote/plugin-data, the path computers already use, so it needs no new proxy
block. A path of its own in the Guard (server.py): only a plugin's read key opens it, never the portal's web token, a session or a computer's
key, and that key opens nothing else; it only reads. An unknown key is a 401 recorded as a refused sign-in (capped per address); a good one
is not recorded each time (a collector reads often): the plugin's row shows when it last read and how many times. 403 says why a good key
reads nothing now (plugins off, the plugin off, a kind not approved)."""
import sqlite3
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from starlette.routing import Route
import store
from hubweb import audit_web
from hubstore.policy import Forbidden

PATH='/api/plugin-data'
DIRECT='/remote/plugin-data'   # a hub with no proxy in front gets the proxies' path as is
def is_plugin_data(path): return path in (PATH,DIRECT)

def _json(body,status=200): return JSONResponse(body,status_code=status,headers={'Cache-Control':'no-store'})
async def read(request):
 call=audit_web.of(request.scope)
 auth=request.headers.get('authorization','')
 token=auth[7:].strip() if auth[:7].lower()=='bearer ' else ''
 q=request.query_params
 try: out=await run_in_threadpool(store.plugin_data_read,token,q.get('kinds'),q.get('since'),q.get('limit'))
 except sqlite3.OperationalError as e: status,why,_=store.db_answer(e,'plugin data','The hub is busy: retry shortly'); return _json({'error':why},status)
 except Forbidden as e:
  if call: call.throttle=False; call.handled=True
  return _json({'error':str(e)},403)
 except ValueError as e:
  if call: call.throttle=False; call.handled=True
  return _json({'error':str(e)},400)
 if out is None:
  audit_web.note(request,'plugin_data_read','Plugin data read',kind='sign-in'); audit_web.refuse(request,'Unknown plugin read key' if token else 'No plugin read key')
  return _json({'error':'This is not a plugin read key on this hub (or it was removed or replaced): an owner makes one in Settings, Plugins'},401)
 if call: call.throttle=False; call.handled=True   # a good key: not recorded on every read
 return _json(out)

ROUTES=[Route(PATH,read,methods=['GET']),Route(DIRECT,read,methods=['GET'])]
