"""ZIP download of one project revision (/api/project/{project}/{revision}/zip), streamed with bounded memory."""
import urllib.parse
import zipfile

from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, StreamingResponse

import store
from hubweb import audit_web, manage_ops


class ZipSink:
 """Sequential destination for zipfile. Drain after each input block to bound memory."""
 def __init__(self): self.pending = bytearray()
 def write(self, data):
  self.pending.extend(data)
  return len(data)
 def flush(self): pass
 def drain(self):
  block=bytes(self.pending)
  self.pending.clear()
  return block


def _file_blocks(c,archive,sink,path,digest):
 """Add one stored file to the archive, yielding compressed output as it is produced."""
 if not store._sizes(c,[digest]): raise ValueError('Revision contents are no longer available')
 with archive.open(store.clean_path(path),'w',force_zip64=True) as dest:
  for block in store.iter_blob(digest,256*1024):  # single-row files and files stored in parts alike
   dest.write(block)
   if sink.pending: yield sink.drain()
 yield sink.drain()


def revision_archive(manifest):
 sink=ZipSink()
 with store.connect() as c, zipfile.ZipFile(sink,'w',compression=zipfile.ZIP_DEFLATED) as archive:
  c.execute('BEGIN')
  for path,digest in sorted(manifest.items()): yield from _file_blocks(c,archive,sink,path,digest)
 yield sink.drain()


async def project_zip(request):
 project_id=request.path_params['project']
 revision=request.path_params['revision']
 device=request.scope.get('device_id')
 try:
  if device: await run_in_threadpool(store.authorize,device,'get_project',{'project_id':project_id})
  project=await run_in_threadpool(store.get_project,project_id,revision,False)
 except store.Forbidden as exc: return JSONResponse({'error':str(exc)},status_code=403)
 except ValueError as exc: return JSONResponse({'error':str(exc)},status_code=404)
 manifest,pick=project['manifest'],request.query_params.get('pick')
 if pick:   # 1.299.0: only the files that were chosen (hubweb/manage_ops.py zip_pick)
  try: manifest=manage_ops.zip_picked(pick,project_id,revision,manifest)
  except ValueError as exc: return JSONResponse({'error':str(exc)},status_code=404)
 audit_web.note(request,'project_download',project_id,kind='read',revision=revision)   # a whole project leaving the hub: always recorded
 filename=urllib.parse.quote(f'{project_id}-r{revision}'+(f'-{len(manifest)}-files' if pick else '')+'.zip',safe='')
 return StreamingResponse(revision_archive(manifest),media_type='application/zip',
  headers={'Content-Disposition':"attachment; filename*=UTF-8''"+filename})
