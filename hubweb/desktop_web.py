"""The AI Hub desktop app's alerts over HTTP (hub 1.111.0; what they are: hubstore/notify_desktop.py; the app: desktop/).

  GET /api/desktop/alerts?after=<number>&app=<version and system>   Authorization: Bearer aid_...

Behind every proxy the hub ships this is https://<your hub>/remote/desktop/alerts, the path computers already use, so it needs no new proxy
block. A path of its own in the Guard (server.py): only a desktop app's alert token opens it, never the portal's web token, a session or a
computer's key, and that token opens nothing else. An unknown token is a 401 recorded as a refused sign-in (capped per address); a good one
is not recorded each time (the app looks every few seconds): the portal shows when each app last looked."""
import sqlite3
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from starlette.routing import Route
import store
from hubweb import audit_web

PATH='/api/desktop/alerts'
DIRECT='/remote/desktop/alerts'   # 1.111.1: a hub with no proxy in front gets the proxies' path as is (the app tries it first)
def is_desktop(path): return path in (PATH,DIRECT)

def _json(body,status=200): return JSONResponse(body,status_code=status,headers={'Cache-Control':'no-store'})
async def alerts(request):
 call=audit_web.of(request.scope)
 auth=request.headers.get('authorization','')
 token=auth[7:].strip() if auth[:7].lower()=='bearer ' else ''
 try: out=await run_in_threadpool(store.desktop_alerts,token,request.query_params.get('after'),request.query_params.get('app',''))
 except sqlite3.OperationalError as e: status,why,_=store.db_answer(e,'desktop alerts','The hub is busy: retry shortly'); return _json({'error':why},status)
 if out is None:
  audit_web.note(request,'desktop_alerts','Desktop app alerts',kind='sign-in'); audit_web.refuse(request,'Unknown desktop app token' if token else 'No desktop app token')
  return _json({'error':'This app is not set up for alerts on this hub (or was removed): set it up again from Alerts and notifications'},401)
 if call: call.throttle=False; call.handled=True   # a good token: not recorded on every look
 return _json(out)

ROUTES=[Route(PATH,alerts,methods=['GET']),Route(DIRECT,alerts,methods=['GET'])]
