"""GET /api/offsite/<name>: the one computer the owner picked for off-disk backup copies downloads an encrypted copy (hubstore/offsite_pull.py).

Only a client key that is a computer target gets the file; every other caller, the portal included, gets 404, as for a copy that does not
exist. The copy is encrypted with the hub's key, which this route never sends: the computer holds copies it cannot open by itself."""
import os

from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route

import store

def _chunks(f):
 try:
  for block in iter(lambda:f.read(1<<20),b''): yield block
 finally: f.close()
async def offsite_download(request):
 device=request.scope.get('device_id'); name=request.path_params['name']
 path=await run_in_threadpool(store.offsite_file,device,name) if device else None
 try: f=open(path,'rb') if path else None   # opened here, so the outbox tidying cannot take it away mid-download
 except OSError: f=None
 if not f: return JSONResponse({'error':'Not found'},status_code=404)
 size=os.fstat(f.fileno()).st_size
 return StreamingResponse(_chunks(f),media_type='application/octet-stream',headers={'Content-Length':str(size),'Content-Disposition':'attachment','X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})
ROUTES=[Route('/api/offsite/{name}',offsite_download,methods=['GET'])]
