"""upload_part: send one file in pieces over MCP. Agents and connectors (Claude Duet and others) reach the hub only through MCP, where one call can
carry only so much, so a large file goes up part by part. The parts wait in big_upload_parts (the same per-device staging table the sync client's part uploads use, cleaned
by gc_blobs when abandoned) and become an ordinary stored file once the last one arrives and the whole matches its SHA-256. A later checkpoint
(hashes) or patch_files ({"path", "hash"} edit) then uses it, like a file the sync client staged."""
import base64, binascii, hashlib
from hubstore.blobs import _check_hash, put_blob
from hubstore.db import connect
from hubstore.holders import _holder_text
from hubstore.parts import _has_visible_blob, _scope, blob_part_put
from hubstore.settings import MAX_FILE

CHUNK_MAX=4*1024*1024; MAX_CHUNKS=1024
def _drop(c,scope,h):
 c.execute('DELETE FROM big_upload_parts WHERE device_id=? AND hash=?',(scope,h)); c.execute('DELETE FROM big_uploads WHERE device_id=? AND hash=?',(scope,h))
def _number(name,value):
 if isinstance(value,bool) or not isinstance(value,int): raise ValueError(f'{name} must be a whole number')
 return value
def upload_part(device_id,hash: str,part: int,parts: int,content_base64: str,session: str=''):
 """Upload one file in `parts` pieces (part = 0 … parts-1, any order, each up to 4 MiB of data as base64), for a file too large to put in a single
 checkpoint or patch_files call. `hash` is the SHA-256 (hex) of the WHOLE file. When the last part arrives the hub checks the whole file against
 the hash and keeps it (complete=true); then save it with patch_files ({"path": ..., "hash": ...}) or checkpoint (hashes). A part sent again
 replaces itself, so an interrupted upload just sends the missing parts. If the hub already has the file, the first call answers complete=true:
 nothing more to send. Up to 20 MiB per file. session: your agent session id (the one you give agent_status); the save that uses the file records it."""
 _holder_text('session',session)
 h=_check_hash(hash); part=_number('part',part); parts=_number('parts',parts)
 if not 1<=parts<=MAX_CHUNKS or not 0<=part<parts: raise ValueError(f'parts must be 1 to {MAX_CHUNKS} and part 0 to parts-1')
 have_size=_has_visible_blob(device_id,h)
 if have_size is not None: return {'hash':h,'complete':True,'size':have_size}
 try: data=base64.b64decode(content_base64,validate=True)
 except (binascii.Error,TypeError,ValueError): raise ValueError('content_base64 is not valid base64') from None
 if not data or len(data)>CHUNK_MAX: raise ValueError(f'A part holds 1 byte to {CHUNK_MAX>>20} MiB')
 blob_part_put(h,part,parts,data,device_id)
 scope=_scope(device_id)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  got=[r[0] for r in c.execute('SELECT seq FROM big_upload_parts WHERE device_id=? AND hash=? ORDER BY seq',(scope,h))]
  size=c.execute('SELECT coalesce(sum(length(data)),0) FROM big_upload_parts WHERE device_id=? AND hash=?',(scope,h)).fetchone()[0]
  if size>MAX_FILE:
   _drop(c,scope,h); c.execute('COMMIT')   # committed before raising: leaving the block on an exception rolls back
   raise ValueError(f'Limit: {MAX_FILE>>20} MiB per file; the upload was discarded')
  if got!=list(range(parts)): return {'hash':h,'complete':False,'received':len(got),'parts':parts,'missing':[i for i in range(parts) if i not in set(got)][:50]}
  whole=b''.join(bytes(r[0]) for r in c.execute('SELECT data FROM big_upload_parts WHERE device_id=? AND hash=? ORDER BY seq',(scope,h)))
  if hashlib.sha256(whole).hexdigest()!=h:
   _drop(c,scope,h); c.execute('COMMIT')
   raise ValueError('The parts do not add up to a file with this SHA-256; the upload was discarded: send every part again')
 put_blob(h,whole,device_id)
 with connect() as c: _drop(c,scope,h)
 return {'hash':h,'complete':True,'size':len(whole)}
