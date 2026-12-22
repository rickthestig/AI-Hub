"""The marketplace over HTTP (hub 1.138.0; what it serves: hubstore/marketplace.py; docs/marketplace.md).

  GET  /api/market/feed                        the hub's signed feed: what it lists, with reviews
  GET  /api/market/item?kind=skill&name=NAME   one listed item, signed, with its content
  POST /api/market/review                      a signed review from another hub ({statement, signature, public})
       Authorization: Bearer mkt_...   (the feed key an owner made; no key only when the owner made the feed public)

Behind every proxy the hub ships these are https://<your hub>/remote/market/..., the path computers already use, so they need no new proxy
block. A path of its own in the Guard (server.py): only a feed key opens it (or nothing, for a public feed), never the portal's web token, a
session or a computer's key, and the key opens nothing else. While the hub does not publish, every path is a 404. An unknown key is a 401
recorded as a refused sign-in (capped per address); a good one is not recorded each time: the key's row shows when it last read and how often."""
import json, sqlite3
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from starlette.routing import Route
import store
from hubweb import audit_web
from hubstore.policy import Forbidden

PATHS=('/api/market/feed','/api/market/item','/api/market/review')
DIRECT=tuple('/remote'+p[4:] for p in PATHS)   # a hub with no proxy in front gets the proxies' path as is
def is_market(path): return path in PATHS or path in DIRECT

def _json(body,status=200): return JSONResponse(body,status_code=status,headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
def _token(request):
 auth=request.headers.get('authorization','')
 return auth[7:].strip() if auth[:7].lower()=='bearer ' else ''
def _good(request):
 call=audit_web.of(request.scope)
 if call: call.throttle=False; call.handled=True
def _refused(request,token,op):
 audit_web.note(request,op,'Marketplace read' if op!='market_review' else 'Marketplace review',kind='sign-in')
 audit_web.refuse(request,'Unknown marketplace feed key' if token else 'No marketplace feed key')
 return _json({'error':'This is not a feed key of this hub (or it was removed): ask its owner for one'},401)
async def _run(request,fn,*args,op):
 token=_token(request)
 try: out=await run_in_threadpool(fn,token,*args)
 except sqlite3.OperationalError as e: status,why,_=store.db_answer(e,'the marketplace','The hub is busy: retry shortly'); return _json({'error':why},status)
 except Forbidden as e:
  _good(request)
  if 'does not publish' in str(e): return _json({'error':'Not found'},404)   # a hub that does not publish says nothing about it
  return _json({'error':str(e)},403)
 except ValueError as e:
  _good(request); return _json({'error':str(e)},400 if op=='market_review' else 404)
 if out is None: return _refused(request,token,op)
 _good(request)
 return _json(out)
async def feed(request): return await _run(request,store.market_feed_read,op='market_feed')
async def item(request):
 q=request.query_params
 return await _run(request,store.market_item_read,q.get('kind',''),q.get('name',''),op='market_item')
async def review(request):
 raw=await request.body()
 if len(raw)>store.MK_REVIEW_BODY_MAX: return _json({'error':'A review is up to 16 KiB'},413)
 try: body=json.loads(raw)
 except ValueError: return _json({'error':'A review is JSON: {statement, signature, public}'},400)
 return await _run(request,store.market_review_receive,body,op='market_review')

ROUTES=[*(Route(p,feed,methods=['GET']) for p in (PATHS[0],DIRECT[0])),*(Route(p,item,methods=['GET']) for p in (PATHS[1],DIRECT[1])),
 *(Route(p,review,methods=['POST']) for p in (PATHS[2],DIRECT[2]))]
