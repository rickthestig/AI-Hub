"""Raw file upload and download by SHA-256 (/api/blob/{hash}). No base64 and no JSON wrapper; the sync client streams files from disk.

An upload takes one of three paths: a numbered part of a large file, a file under the size limit (held in memory),
or a file for a project exempt from the limits (spooled to disk, then streamed into the database).
"""
import contextlib, os, shutil, sqlite3, tempfile

from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, Response, StreamingResponse

import store
from hubweb.bodies import BodyTooLarge, read_body, too_large


def _error(message,status): return JSONResponse({'error':message},status_code=status)
def _busy(): return JSONResponse({'error':'Database busy; retry shortly'},status_code=503,headers={'Retry-After':'2'})


async def blob_put(request):
 """Raw bytes of one file, addressed by SHA-256.
 ?project=<id> names the project the upload is for: when the portal has exempted that project from the file-size limits, a file of any size may be
 staged — spooled to disk and streamed into the database, never held in memory. The calling key must be allowed to write that project."""
 h=request.path_params['hash']
 if not store.HASH_RE.fullmatch(h): return _error('Invalid blob hash',400)
 project=request.query_params.get('project',''); device=request.scope.get('device_id')
 try: await run_in_threadpool(store.authorize,device,'blob_put',{'project_id':project})
 except store.Forbidden as e: return _error(str(e),403)
 limit=await run_in_threadpool(store.upload_limit,project) if project else store.MAX_FILE
 if limit is None:
  try: await run_in_threadpool(store.authorize,device,'checkpoint',{'project_id':project})
  except store.Forbidden as e: return _error(str(e),403)
 if 'part' in request.query_params: return await _put_part(request,h,limit,device)
 if limit is not None: return await _put_limited(request,h,limit,device)
 return await _put_exempt(request,h,device)


async def _put_part(request,h,limit,device):
 """One numbered part of a large file (store.blob_part_put): each part is its own request, so a proxy that caps request bodies is no obstacle,
 and an interrupted upload resumes with the parts that are missing. Only for a project exempt from the file-size limits."""
 if limit is not None: return _error('Uploads in parts are for projects exempt from the file-size limits',400)
 try: seq=int(request.query_params['part']); parts=int(request.query_params['parts'])
 except (KeyError,ValueError): return _error('Invalid part number',400)
 body=await read_body(request,store.PART_MAX)
 if body is None: return _error(f'Limit: {store.PART_MAX>>20} MiB per part',413)
 try: return JSONResponse(await run_in_threadpool(store.blob_part_put,h,seq,parts,body,device,request.query_params.get('sha','')))
 except ValueError as e: return _error(str(e),507 if str(e).startswith('Low disk') else 400)
 except sqlite3.OperationalError: return _busy()


async def _put_limited(request,h,limit,device):
 """A file under the project's (or the hub's) size limit: held in memory, refused as soon as it passes the limit."""
 def over(): return _error(f'Limit: {limit>>20} MiB per file',413)
 declared=request.headers.get('content-length','')
 if declared.isdigit() and int(declared)>limit: return over()
 buf=bytearray()
 try:
  async for chunk in request.stream():
   buf+=chunk
   if len(buf)>limit: return over()
 except BodyTooLarge: return too_large(request.scope.get('body_cap') or 0)
 try: return JSONResponse(await run_in_threadpool(store.put_blob,h,buf,device))
 except ValueError as e: return _error(str(e),400)
 except sqlite3.OperationalError: return _busy()


async def _put_exempt(request,h,device):
 """Exempt project: no policy limit, but two physical ones. A file is one database value (store.MAX_BLOB), and the spooled copy plus the stored
 copy must fit on the disk: refuse early from the declared length, and keep checking while the body streams in (it may not declare one)."""
 refusals={'size':(f'Limit: {store.MAX_BLOB>>20} MiB in one request: update the sync client (aihub-1.9 or newer uploads larger files in parts)',413),
           'disk':('Low disk space: upload refused',507)}
 declared=request.headers.get('content-length','')
 if declared.isdigit():
  if int(declared)>store.MAX_BLOB: return _error(*refusals['size'])
  if shutil.disk_usage(store.DATA).free<store.LOW_DISK+2*int(declared): return _error(*refusals['disk'])
 fd,tmp=tempfile.mkstemp(dir=str(store.DATA),prefix='upload-')
 try:
  refused=await _spool(request,fd)
  if refused: return _error(*refusals[refused])
  return JSONResponse(await run_in_threadpool(store.put_blob_file,h,tmp,device))
 except ValueError as e: return _error(str(e),400)
 except sqlite3.OperationalError: return _busy()
 finally:
  with contextlib.suppress(OSError): os.unlink(tmp)


async def _spool(request,fd):
 """Stream the body into the open temp file. Returns 'size' or 'disk' when the upload must be refused, else None."""
 size=checked=0
 with os.fdopen(fd,'wb') as out:
  async for chunk in request.stream():
   size+=len(chunk)
   if size>store.MAX_BLOB: return 'size'
   if size-checked>=32<<20:
    checked=size
    if shutil.disk_usage(store.DATA).free<store.LOW_DISK: return 'disk'
   out.write(chunk)
 return None


def _range_start(value):
 """The first byte of a `Range: bytes=N-` header (what a client resuming a download sends), else None: other range forms get the whole file."""
 value=(value or '').strip()
 if not value.startswith('bytes=') or not value.endswith('-'): return None
 first=value[6:-1].strip()
 return int(first) if first.isdigit() else None
async def blob_get(request):
 """Download one file. `Range: bytes=N-` resumes an interrupted download: 206 with the bytes from N on, or 416 when N is past the end."""
 h=request.path_params['hash']
 if not store.HASH_RE.fullmatch(h): return _error('Invalid blob hash',400)
 if not await run_in_threadpool(store.allowed_hashes,request.scope.get('device_id'),[h]): return _error('Blob not found',404)
 size=await run_in_threadpool(store.blob_size,h)
 if size is None: return _error('Blob not found',404)
 headers={'Accept-Ranges':'bytes','Content-Disposition':'attachment','X-Content-Type-Options':'nosniff'}
 start=_range_start(request.headers.get('range'))
 if start is not None and start>=size: return Response(status_code=416,headers={**headers,'Content-Range':f'bytes */{size}'})
 if start:
  return StreamingResponse(store.iter_blob(h,start=start),status_code=206,media_type='application/octet-stream',
                           headers={**headers,'Content-Length':str(size-start),'Content-Range':f'bytes {start}-{size-1}/{size}'})
 return StreamingResponse(store.iter_blob(h),media_type='application/octet-stream',headers={**headers,'Content-Length':str(size)})
