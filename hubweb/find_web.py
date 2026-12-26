"""The two calls of a computer that lets its conversations be searched (hub 1.280.0; hubweb/find_line.py, client/aihubclient/talk_find.py): it waits for a question at
POST /remote/find-line/wait and sends what it found to /remote/find-line/answer/<question>. Its own key alone; neither call is written to the audit trail or a log."""
import asyncio, json, time
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse
from starlette.routing import Route
from hubweb import audit_web, find_line as fl, preview_relay
from hubweb.bodies import read_body
from hubweb.preview_web import _not_a_computer
AT='/api/find-line/'; WAIT=25.0; BODY=256<<10   # seconds one call waits, under every proxy's own limit; bytes of an answer

async def find_wait(request):
 """A computer waits here, up to 25 seconds, for a question of its owner."""
 call=audit_web.of(request.scope)
 if call: call.handled=True
 if _not_a_computer(request): return JSONResponse({'error':'Only a computer\'s own key may do this'},status_code=403)
 device=request.scope['device_id']; me=(asyncio.get_running_loop(),asyncio.Event()); end=time.monotonic()+WAIT
 fl.waits(device,me,True)
 try:
  while True:
   me[1].clear(); asks=fl.take(device,time.monotonic()); left=end-time.monotonic()
   if asks or left<=0 or preview_relay._STOP: return JSONResponse({'asks':asks,'again':5 if preview_relay._STOP else 0},headers={'Cache-Control':'no-store'})
   try: await asyncio.wait_for(me[1].wait(),min(left,2.0))   # short looks, so that a hub that is told to stop does not wait for it
   except asyncio.TimeoutError: pass
 finally: fl.waits(device,me,False)
async def find_answer(request):
 call=audit_web.of(request.scope)
 if call: call.handled=True
 if _not_a_computer(request): return JSONResponse({'error':'Only a computer\'s own key may do this'},status_code=403)
 raw=await read_body(request,BODY)
 try:
  got=json.loads(raw) if raw is not None else None
  if not isinstance(got,dict): raise ValueError
 except ValueError: return JSONResponse({'error':'Not an answer'},status_code=400)
 return JSONResponse({'wanted':await run_in_threadpool(fl.settle,request.scope['device_id'],request.path_params['id'],got)},headers={'Cache-Control':'no-store'})
ROUTES=[Route(AT+'wait',find_wait,methods=['POST']),Route(AT+'answer/{id}',find_answer,methods=['POST'])]
