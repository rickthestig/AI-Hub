"""Changed parts only (client aihub-1.20.0, hub 1.39.0): send and fetch just the parts of a file that changed, instead of the whole file.

The hub gives the fingerprints of a stored file's blocks (blob_signature): an Adler-32 checksum, which slides along a file one byte at a time,
and an 8-byte BLAKE2b hash that confirms a match. This computer does the searching:
  - push: it fetches the fingerprints of the hub's copy of a file it changed (the base), finds the base's blocks in the new file and sends a
    delta, "copy these bytes of the base" with the new bytes in between (a PUT of /blob/<new hash>?base=<base hash>&size=<size>). The hub
    builds the file, checks its SHA-256 and stores it like a whole upload.
  - pull and sync: it fetches the fingerprints of the hub's new file, finds those blocks in the copy it already has on disk, and asks only for
    the byte ranges it lacks (a POST of /blob/<hash>/ranges). It assembles the file and checks its SHA-256.
Anything that goes wrong (an older hub, a file that changed too much, a broken connection, a checksum that does not match) falls back to the
whole file, so this can only save time, never cost a wrong file. Settings live in aihub.py (DELTA_*), like every client module's.
"""
import base64
import hashlib
import http.client
import json
import mmap
import os
import struct
import urllib.error
import urllib.parse
import urllib.request
import zlib
from pathlib import Path


def delta_signature(hub,h):
 """The hub's block fingerprints of stored file `h`: {size, block, count, weak: [int], strong: [bytes]}. Raises hub.Unsupported when the hub
 predates changed-parts transfers (remembered for this run), RuntimeError on any other failure."""
 cfg=hub.load(hub.CONFIG); url=cfg['url']
 if url in hub._NO_DELTA: raise hub.Unsupported('the hub sends whole files only')
 try: r=hub.api('blob_signature',hash=h)
 except RuntimeError as e:
  if 'Unknown operation' in str(e): hub._NO_DELTA.add(url); raise hub.Unsupported('the hub sends whole files only') from e
  raise
 count=int(r['count']); weak=base64.b64decode(r['weak']); strong=base64.b64decode(r['strong'])
 if len(weak)!=4*count or len(strong)!=8*count or int(r['block'])<=0: raise RuntimeError('the hub sent damaged block fingerprints')
 return {'size':int(r['size']),'block':int(r['block']),'count':count,'weak':list(struct.unpack(f'>{count}I',weak)),
         'strong':[strong[i:i+8] for i in range(0,len(strong),8)]}


def delta_matches(hub,data,sig,stats):
 """Yield (position, block, length) for each block of the signed file found in `data` (bytes or an mmap), left to right, never overlapping.
 After a match the search jumps past it and first tries the signed file's next block in place, which costs one hash per block, so long
 unchanged stretches go at disk speed; only the bytes in between are searched one position at a time. stats: limit, the most positions to
 search one at a time; quiet, give up after that many positions without any match (0: never). Sets stats['rolled']."""
 B=sig['block']; n=len(data); count=sig['count']; weak=sig['weak']; strong=sig['strong']
 last=sig['size']-(count-1)*B if count else 0
 full=count if last==B else count-1   # blocks of the full block size (the last may be shorter)
 index={}
 for j in range(full): index.setdefault(weak[j],[]).append(j)
 adler=zlib.adler32; blake=hashlib.blake2b; M=65521
 limit=stats.get('limit',n); quiet=stats.get('quiet',0); rolled=0; matched=False; p=0
 while full and p+B<=n:
  w=adler(data[p:p+B]); a=w&0xffff; b=w>>16; j=None
  while True:
   cands=index.get((b<<16)|a)
   if cands:
    s=blake(data[p:p+B],digest_size=8).digest()
    for c in cands:
     if strong[c]==s: j=c; break
    if j is not None: break
   if p+B>=n or rolled>=limit or (quiet and not matched and rolled>=quiet): break
   out=data[p]; a=(a-out+data[p+B])%M; b=(b-B*out+a-1)%M; p+=1; rolled+=1
  if j is None: break
  matched=True
  yield p,j,B; p+=B
  while p+B<=n and j+1<full and blake(data[p:p+B],digest_size=8).digest()==strong[j+1]: j+=1; yield p,j,B; p+=B
 stats['rolled']=rolled
 if count and last<B:   # a shorter last block is looked for at the very end only, where an unchanged end of the file has it
  t=n-last
  if t>=p and adler(data[t:n])==weak[count-1] and blake(data[t:n],digest_size=8).digest()==strong[count-1]: yield t,count-1,last


def delta_encode(hub,path,sig):
 """The delta that builds the file at `path` from the signed base, or None when sending the whole file is about as cheap (little in common,
 or more than hub.DELTA_MAX). Returns (body, bytes copied from the base)."""
 n=path.stat().st_size; B=sig['block']
 if not n or not sig['count']: return None
 with open(path,'rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
  stats={'limit':int(n*hub.DELTA_SHARE)+B,'quiet':hub.DELTA_QUIET}
  ops=[]; at=0; copied=0
  for p,j,length in hub.delta_matches(data,sig,stats):
   if p>at: ops.append(['L',at,p])
   offset=j*B
   if ops and ops[-1][0]=='C' and ops[-1][1]+ops[-1][2]==offset: ops[-1][2]+=length
   else: ops.append(['C',offset,length])
   at=p+length; copied+=length
  if at<n: ops.append(['L',at,n])
  literal=n-copied
  if not copied or literal>n*hub.DELTA_SHARE or literal+17*len(ops)+16>hub.DELTA_MAX: return None
  body=bytearray(b'AIHD1')
  for op in ops:
   if op[0]=='C': body+=b'C'+struct.pack('>QQ',op[1],op[2])
   else: body+=b'L'+struct.pack('>Q',op[2]-op[1])+data[op[1]:op[2]]
  body+=b'E'
 return bytes(body),copied


def delta_upload(hub,cfg,path,h,base,project,label):
 """Send only the changed parts of the file at `path` (SHA-256 `h`) against `base`, the hub's copy of the earlier version. True when the hub
 stored it; False when the whole file should be sent instead. Raises RuntimeError('... does not match its hash') when the file changed while
 it was being sent, which the caller reports as a file changed during push."""
 size=path.stat().st_size
 if size<hub.DELTA_MIN or not base or base==h: return False
 try:
  sig=hub.delta_signature(base); plan=hub.delta_encode(path,sig)
 except hub.Unsupported: return False
 except (RuntimeError,OSError,ValueError,KeyError) as e: hub.log(f'{label}: sending the whole file ({e})'); return False
 if not plan: hub.log(f'{label}: mostly new content, sending the whole file'); return False
 body,copied=plan
 query=urllib.parse.urlencode({'project':project,'base':base,'size':size}) if project else urllib.parse.urlencode({'base':base,'size':size})
 url=cfg['url'].rstrip('/')+'/remote/blob/'+h+'?'+query
 headers={**hub.auth_headers(cfg),'Content-Type':'application/octet-stream','Content-Length':str(len(body))}
 timeout=min(1800,60+(len(body)>>20)*15+(size>>20))
 try: hub._retrying(lambda:hub._open(urllib.request.Request(url,data=body,headers=headers,method='PUT'),timeout),f'upload {label} (changed parts)')
 except RuntimeError as e:
  if 'does not match its hash' in str(e) and hub.sha256_file(path)!=h: raise   # the file changed while it was sent
  hub.log(f'{label}: sending the whole file ({e})'); return False
 hub.log(f'{label}: sent {len(body)/1048576:.2f} MiB of {size/1048576:.1f} MiB (only the changed parts)')
 return True


def delta_locate(hub,path,sig):
 """Where each block of the signed file is in the file at `path`: a list with the offset of each block there, or None for a block to fetch."""
 count=sig['count']; found=[None]*count; left=count
 if not count: return found
 same={}
 for j,s in enumerate(sig['strong']): same.setdefault(s,[]).append(j)   # identical blocks (runs of zeros, repeated records) are found together
 n=path.stat().st_size
 if not n: return found
 with open(path,'rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
  B=sig['block']; last=sig['size']-(count-1)*B
  stats={'limit':hub.DELTA_ROLL_MAX,'quiet':hub.DELTA_QUIET}
  for p,j,length in hub.delta_matches(data,sig,stats):
   if found[j] is not None: continue
   for k in same[sig['strong'][j]]:
    if found[k] is None and (B if k<count-1 else last)==length: found[k]=p; left-=1
   if not left: break
 return found


def delta_download(hub,cfg,h,basis,dest,label):
 """Fetch the file `h` into `dest` using the copy of an earlier version at `basis`: only the blocks that are not in `basis` are downloaded.
 True when `dest` holds the file (SHA-256 checked); False when it should be downloaded whole instead. Raises hub.Unsupported for an older hub."""
 basis=Path(basis) if basis else None
 try:
  if not basis or not basis.is_file() or basis.stat().st_size<hub.DELTA_MIN: return False
 except OSError: return False
 try: sig=hub.delta_signature(h)
 except RuntimeError as e:
  if isinstance(e,hub.Unsupported): raise
  hub.log(f'{label}: downloading the whole file ({e})'); return False
 size=sig['size']; B=sig['block']; count=sig['count']
 try: found=hub.delta_locate(basis,sig)
 except (OSError,ValueError) as e: hub.log(f'{label}: downloading the whole file ({e})'); return False
 lengths=[B]*count
 if count: lengths[-1]=size-(count-1)*B
 missing=sum(lengths[i] for i in range(count) if found[i] is None)
 if missing>size*hub.DELTA_SHARE: return False
 # Runs of the new file, in order: ('have', start, length, offset in basis) or ('get', start, length).
 # Never coalesce a single 'get' run beyond the per-request byte cap (hub RANGES_MAX is 64 MiB).
 cap=min(hub.DELTA_BATCH,64*1024*1024)
 runs=[]; at=0
 for i in range(count):
  if found[i] is None:
   left_b=lengths[i]; pos=at
   while left_b:
    if runs and runs[-1][0]=='get' and runs[-1][2]<cap:
     take_b=min(left_b,cap-runs[-1][2]); runs[-1][2]+=take_b; pos+=take_b; left_b-=take_b
    else:
     take_b=min(left_b,cap); runs.append(['get',pos,take_b]); pos+=take_b; left_b-=take_b
  elif runs and runs[-1][0]=='have' and runs[-1][3]+runs[-1][2]==found[i]: runs[-1][2]+=lengths[i]
  else: runs.append(['have',at,lengths[i],found[i]])
  at+=lengths[i]
 # Segments of runs, each with at most cap bytes (and DELTA_BATCH_RANGES ranges) to fetch: one request each, retried on its own.
 segments=[]; seg=[]; want=0; ranges=0
 for run in runs:
  if run[0]=='get' and seg and (want+run[2]>cap or ranges>=hub.DELTA_BATCH_RANGES):
   segments.append(seg); seg=[]; want=0; ranges=0
  seg.append(run)
  if run[0]=='get':
   want+=run[2]; ranges+=1
   if want>=cap or ranges>=hub.DELTA_BATCH_RANGES: segments.append(seg); seg=[]; want=0; ranges=0
 if seg: segments.append(seg)
 out=Path(dest); out=out.with_name(out.name+'.delta')
 url=cfg['url'].rstrip('/')+'/remote/blob/'+h+'/ranges'
 def fill(f,data,segment):
  start=segment[0][1]; f.seek(start); f.truncate()
  gets=[[r[1],r[2]] for r in segment if r[0]=='get']
  response=None
  try:
   if gets:
    body=json.dumps({'ranges':gets}).encode()
    req=urllib.request.Request(url,data=body,headers={**hub.auth_headers(cfg),'Content-Type':'application/json','Content-Length':str(len(body))},method='POST')
    try: response=urllib.request.urlopen(req,timeout=300)
    except urllib.error.HTTPError as e: raise hub._fail(e) from e
    except (urllib.error.URLError,OSError,http.client.HTTPException) as e: raise hub.TransientError('network error: '+str(e)) from e
   for run in segment:
    if run[0]=='have': f.write(data[run[3]:run[3]+run[2]]); continue
    left=run[2]
    while left:
     try: chunk=response.read(min(left,1<<20))
     except (OSError,ValueError,http.client.HTTPException) as e: raise hub.TransientError('network error: '+str(e)) from e
     if not chunk: raise hub.TransientError('the answer ended early')
     f.write(chunk); left-=len(chunk)
  finally:
   if response: response.close()
 try:
  with open(basis,'rb') as b, mmap.mmap(b.fileno(),0,access=mmap.ACCESS_READ) as data, open(out,'wb') as f:
   for k,segment in enumerate(segments,1):
    hub._retrying(lambda:fill(f,data,segment),f'{label} (changed parts {k}/{len(segments)})')
  if hub.sha256_file(out)!=h: raise RuntimeError('the assembled file does not match its checksum')
 except (RuntimeError,OSError,ValueError,http.client.HTTPException) as e:
  out.unlink(missing_ok=True); hub.log(f'{label}: downloading the whole file ({e})'); return False
 os.replace(out,dest)
 hub.log(f'{label}: fetched {missing/1048576:.2f} MiB of {size/1048576:.1f} MiB (only the changed parts)')
 return True
