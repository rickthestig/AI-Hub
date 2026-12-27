"""Issue tracker webhooks over HTTP (hub 1.66.0; what they do: hubstore/trackers.py; setup: docs/trackers.md).

  POST /trackers/jira/<link id>     a Jira webhook (issue created or updated, comment created), signed with the link's secret (X-Hub-Signature)
  POST /trackers/linear/<link id>   a Linear webhook (Issue and Comment events), signed with the webhook's secret (Linear-Signature)
  POST /trackers/azure/<link id>    an Azure DevOps service hook (work item created, updated or commented on; 1.330.0), which carries the link's secret as
                                    the password of its Basic sign-in, since Azure signs nothing

Behind the bundled proxy they are https://<your hub>/ai/trackers/jira/<link id> and /ai/trackers/linear/<link id>, which need the proxy's
/ai/trackers/ block (no login of its own, and the Authorization header passed on, for Azure). A public path in the Guard (server.py): never the portal's web token, a person's session or a
computer's key. Each request is proven by the link's secret (over the exact body, for Jira and Linear), checked before anything is read from it; one that
fails is a 401 recorded as a refused sign-in (tracker_signature, capped per address). A link that does not exist, is paused or has no signing
secret answers 404. A webhook only says where to look: the hub reads the issue itself with the link's token. Bodies are at most BODY_MAX."""
import sqlite3
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
import store
from hubweb import audit_web

PREFIX='/trackers'
BODY_MAX=1024*1024
def is_tracker(path): return path==PREFIX or path.startswith(PREFIX+'/')

class _TooBig(Exception): pass
async def _raw(request):
 size=0; parts=[]
 async for chunk in request.stream():
  size+=len(chunk)
  if size>BODY_MAX: raise _TooBig()
  parts.append(chunk)
 return b''.join(parts)
def _plain(text,status): return Response(text,status_code=status,media_type='text/plain; charset=utf-8',headers={'Cache-Control':'no-store'})

async def hook(request):
 call=audit_web.of(request.scope)
 kind=request.path_params.get('kind',''); link=request.path_params.get('link','')
 if kind not in store.TK_KINDS or not link.startswith('tl_') or len(link)>40: return _plain('Not found',404)
 try: raw=await _raw(request)
 except _TooBig: return _plain('Too large',413)
 headers={k.lower():v for k,v in request.headers.items()}
 try: out=await run_in_threadpool(store.tracker_hook,kind,link,raw,headers)
 except store.TrackerRefused as e:
  if e.status in (401,400):
   audit_web.note(request,'tracker_signature',f'{kind} webhook',kind='sign-in'); audit_web.refuse(request,e.why)
  return _plain('Refused' if e.status==401 else e.why,e.status)
 except sqlite3.OperationalError as e: status,why,_=store.db_answer(e,'a tracker webhook','The hub is busy: retry shortly'); return _plain(why,status)
 if out is None: return _plain('Not found',404)   # no such link, paused, or no signing secret: as if there were nothing here
 if call: call.throttle=False; call.handled=True   # a good signature: what it starts is recorded by hubstore/trackers.py
 return JSONResponse(out,headers={'Cache-Control':'no-store'})

ROUTES=[Route(PREFIX+'/{kind}/{link}',hook,methods=['POST'])]
