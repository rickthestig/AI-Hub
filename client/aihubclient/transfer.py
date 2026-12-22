"""Moving file bytes to and from the hub: one file in one request or in numbered parts that resume, and a download that resumes where a
cut connection left it (hub 1.18 onward).

Moved out of aihub.py in client aihub-1.57.0, unchanged. Each function takes `hub`, the running aihub program, and reads its settings and
helpers through it (hub._open, hub.auth_headers, hub.PART_SIZE, ...), so tests can patch them on aihub; aihub.py keeps the names.
"""
import contextlib
import hashlib
import http.client
import os
import socket
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def _put_blob(hub,cfg,path,h,timeout,project=''):
 """Stream one file as raw bytes (no base64, no JSON). The hub checks the bytes against the hash in the URL. ?project names the project
 this upload is for, so a project the portal exempted from the file-size limits may exceed the default per-file cap."""
 if not hub.valid_hash(h): raise RuntimeError('Invalid blob hash: '+repr(h))
 with open(path,'rb') as f:
  headers={**hub.auth_headers(cfg),'Content-Type':'application/octet-stream','Content-Length':str(os.fstat(f.fileno()).st_size)}
  url=cfg['url'].rstrip('/')+'/remote/blob/'+h+(('?project='+urllib.parse.quote(project)) if project else '')
  return hub._open(urllib.request.Request(url,data=f,headers=headers,method='PUT'),timeout)
def _put_parts(hub,cfg,path,h,project,label=''):
 """Upload one large file as numbered parts and finish it. The hub is asked first which parts it already holds, so an interrupted upload
 continues where it stopped. Returns False when the hub predates uploads in parts (the caller then sends the file in one request)."""
 if not hub.valid_hash(h): raise RuntimeError('Invalid blob hash: '+repr(h))
 size=path.stat().st_size; parts=max(1,-(-size//hub.PART_SIZE))
 try: state=hub.api('blob_parts',hash=h)
 except RuntimeError as e:
  if 'Unknown operation' in str(e): return False
  raise
 if state.get('complete'): return True
 have=set(state.get('have',[])) if state.get('parts')==parts else set()
 if have: hub.log(f'{label}: resuming, {len(have)} of {parts} part(s) already on the hub')
 base=cfg['url'].rstrip('/')+'/remote/blob/'+h+'?project='+urllib.parse.quote(project)+f'&parts={parts}'
 with open(path,'rb') as f:
  for seq in range(parts):
   if seq in have: continue
   f.seek(seq*hub.PART_SIZE); data=f.read(hub.PART_SIZE)
   req=lambda: hub._open(urllib.request.Request(base+f'&part={seq}&sha='+hashlib.sha256(data).hexdigest(),data=data,headers={**hub.auth_headers(cfg),'Content-Type':'application/octet-stream'},method='PUT'),600)
   hub._retrying(req,f'upload {label} part {seq+1}/{parts}')
 hub.api('blob_finish',_timeout=min(3600,120+(size>>20)),hash=h)
 return True
def _download(hub,cfg,h,dest,timeout=300,part=None):
 """Stream a blob to `dest`, verifying its hash on the fly. Raises Unsupported if the hub has no blob endpoint. The bytes go to `part` first
 (default: dest + '.part'), which a network failure leaves in place: the next attempt asks the hub for the rest only (an HTTP Range), so a cut
 connection or a restarted service resumes a large download instead of starting it again. A hub without ranges sends the whole file."""
 if not hub.valid_hash(h): raise RuntimeError('Invalid blob hash: '+repr(h))
 dest=Path(dest); part=Path(part) if part else dest.with_name(dest.name+'.part')
 headers=dict(hub.auth_headers(cfg)); have=0
 with contextlib.suppress(OSError): have=part.stat().st_size
 if have: headers['Range']=f'bytes={have}-'
 req=urllib.request.Request(cfg['url'].rstrip('/')+'/remote/blob/'+h,headers=headers)
 digest=hashlib.sha256()
 try:
  with urllib.request.urlopen(req,timeout=timeout) as r:
   resume=bool(have) and getattr(r,'status',200)==206 and str(r.headers.get('Content-Range','')).startswith(f'bytes {have}-')
   whole=str(r.headers.get('Content-Range','')).rpartition('/')[2] if resume else str(r.headers.get('Content-Length') or '')
   total=int(whole) if whole.isdigit() else None  # the file's full size, when the hub says it
   if resume:
    hub.log(f'Resuming a download at {have>>20} MiB')
    with open(part,'rb') as old:
     for block in iter(lambda:old.read(1<<20),b''): digest.update(block)
   with open(part,'ab' if resume else 'wb') as out:
    for block in iter(lambda:r.read(1<<20),b''): digest.update(block); out.write(block)
 except urllib.error.HTTPError as e:
  if e.code==416 and have:  # the part already holds every byte, or is longer than the file
   e.close()
   if hub.sha256_file(part)==h: os.replace(part,dest); return
   part.unlink(missing_ok=True); raise hub.TransientError('partial download did not match; starting it again') from e
  if e.code in (403,404,405): e.close(); raise hub.Unsupported('no blob endpoint') from e
  raise hub._fail(e) from e
 except (urllib.error.URLError,socket.timeout,TimeoutError,ConnectionError,http.client.HTTPException) as e:
  raise hub.TransientError('network error: '+str(e)) from e
 got=part.stat().st_size
 if total is not None and got<total:  # the answer ended early without an error (a hub restart, a dropped line): keep it, ask for the rest
  raise hub.TransientError(f'the download was cut off at {got>>20} of {total>>20} MiB')
 if digest.hexdigest()!=h:
  part.unlink(missing_ok=True)
  if resume: raise hub.TransientError('resumed download did not match; starting it again')
  raise RuntimeError('Download checksum mismatch')
 os.replace(part,dest)
def _fetch_blob(hub,cfg,h,dest,label,part=None):
 """_download with retries, for a file that takes hours on a slow line: each round of tries that got further starts the count of retries
 over, so the download survives any number of cuts (a hub restart, a dropped connection) and only gives up when a round brings nothing."""
 part=Path(part) if part else Path(dest).with_name(Path(dest).name+'.part')
 def have():
  try: return part.stat().st_size
  except OSError: return 0
 while True:
  before=have()
  try: return hub._retrying(lambda:hub._download(cfg,h,dest,part=part),label)
  except RuntimeError:
   if have()<=before: raise
   hub.log(f'{label}: the connection keeps dropping, but the download got further ({have()>>20} MiB so far); going on')
