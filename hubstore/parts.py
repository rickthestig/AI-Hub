"""Files uploaded and stored in numbered parts (exempt projects, files too big for one blob)."""
import hashlib, secrets, shutil, time
from hubstore.blobs import _check_hash, _has_device_id, _sizes
from hubstore.db import connect
from hubstore.lookups import _needs_staged, _restricted
from hubstore.settings import DATA, LOW_DISK, MAX_PARTS, PART_MAX

# Files uploaded and stored in parts (1.10.0, new tables only):
# - big_blobs / big_parts keep the original schema UNTOUCHED for completed big files (zero-copy O(1) startup, 100% rollback-safe).
# - big_uploads / big_upload_parts hold per-device in-progress uploads keyed by (device_id, hash) so another device cannot hijack blob_finish
#   or overwrite/wipe in-progress parts.
# - big_finishing (1.60.1) names the one blob_finish call moving an upload into big_parts. The move goes one part per short transaction, so a
#   file of many gigabytes never holds the database's write lock (other writers wait at most 30 s) or grows the WAL by its whole size. While it
#   runs, big_blobs has the file's row with complete NULL, so gc_blobs still collects a finish that was abandoned.
def _ensure_parts_schema(c):
 """Create big_blobs/big_parts (original schema, never rewritten or dropped) and big_uploads/big_upload_parts for per-device in-progress uploads."""
 c.execute('CREATE TABLE IF NOT EXISTS big_blobs(hash TEXT PRIMARY KEY,size INTEGER NOT NULL,parts INTEGER NOT NULL,created REAL NOT NULL,complete REAL,device TEXT)')
 c.execute('CREATE TABLE IF NOT EXISTS big_parts(hash TEXT NOT NULL,seq INTEGER NOT NULL,data BLOB NOT NULL,PRIMARY KEY(hash,seq))')
 c.execute('CREATE TABLE IF NOT EXISTS big_uploads(device_id TEXT NOT NULL,hash TEXT NOT NULL,size INTEGER NOT NULL,parts INTEGER NOT NULL,created REAL NOT NULL,device TEXT,PRIMARY KEY(device_id,hash))')
 c.execute('CREATE TABLE IF NOT EXISTS big_upload_parts(device_id TEXT NOT NULL,hash TEXT NOT NULL,seq INTEGER NOT NULL,data BLOB NOT NULL,PRIMARY KEY(device_id,hash,seq))')
 c.execute('CREATE TABLE IF NOT EXISTS big_finishing(hash TEXT PRIMARY KEY,device_id TEXT NOT NULL,token TEXT NOT NULL,parts INTEGER NOT NULL,beat REAL NOT NULL)')
_migrate_parts_schema=_ensure_parts_schema
with connect() as c:
 _ensure_parts_schema(c)
FINISH_STALE=900   # seconds: a finish that has not moved a part for this long was abandoned, and another device's finish may take the file over
def _scope(device_id):
 """Portal/owner uploads (None, '', 'web') share ''; each device key gets its own isolated upload scope."""
 return '' if not device_id or device_id=='web' else str(device_id)
def _has_visible_blob(device_id,h):
 """Size in bytes of stored blob `h` if it exists AND `device_id` may read it, else None. Hides inaccessible blobs from restricted and
 multi-user keys so multipart endpoints neither leak existence/size nor lock them out from uploading matching content."""
 with connect() as c:
  size=_sizes(c,[h]).get(h)
  if size is None: return None
  scoped=_needs_staged(c,device_id)
 if scoped:
  from hubstore.access import allowed_hashes
  if h not in allowed_hashes(device_id,[h]): return None
 return size
def _only(c,table):
 # A hub that briefly ran per-device big_blobs/big_parts tables (device_id column) keeps other devices' rows there; new rows use device_id ''.
 return " AND device_id=''" if _has_device_id(c,table) else ''
def _upload(c,scope,h):
 """This scope's upload of h: (parts, created, device) and {seq: (rowid, length)} of its parts."""
 row=c.execute('SELECT parts,created,device FROM big_uploads WHERE device_id=? AND hash=?',(scope,h)).fetchone()
 ups={r[0]:(r[1],r[2]) for r in c.execute('SELECT seq,rowid,length(data) FROM big_upload_parts WHERE device_id=? AND hash=?',(scope,h))}
 return (tuple(row) if row else None),ups
def _claim(c,h):
 """The finish under way for h, as (scope, token, parts, last move), or None. A big_blobs row with complete NULL and no big_finishing row is an
 upload stored the older way, straight into big_parts."""
 b=c.execute('SELECT parts,created,device FROM big_blobs WHERE hash=? AND complete IS NULL'+_only(c,'big_blobs'),(h,)).fetchone()
 if not b: return None
 f=c.execute('SELECT device_id,token,parts,beat FROM big_finishing WHERE hash=?',(h,)).fetchone()
 return tuple(f) if f else (_scope(b[2]),'',b[0],b[1])
def _moved(c,scope,h,parts):
 """{seq: (rowid, length)} of the parts this scope's earlier finish already moved into big_parts (it stopped before the end), else {}."""
 cl=_claim(c,h)
 if not cl or cl[0]!=scope or cl[2]!=parts: return {}
 return {r[0]:(r[1],r[2]) for r in c.execute('SELECT seq,rowid,length(data) FROM big_parts WHERE hash=? AND seq<?'+_only(c,'big_parts'),(h,parts))}
def _drop_rows(table,where,args,still=None):
 """Delete the matching rows about one part's worth per transaction, so dropping a file of many gigabytes never holds the write lock for long.
 still(c), when given, runs inside each transaction and stops the drop when it returns False."""
 while True:
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   if still and not still(c): return False
   take=[]; total=0
   for rowid,size in c.execute(f'SELECT rowid,length(data) FROM {table} WHERE {where} LIMIT 64',args).fetchall():
    if take and total+size>PART_MAX: break
    take.append(rowid); total+=size
   if not take: return True
   c.execute(f'DELETE FROM {table} WHERE rowid IN ({",".join("?"*len(take))})',take)
def _drop_upload(scope,h):
 _drop_rows('big_upload_parts','device_id=? AND hash=?',(scope,h))
 with connect() as c: c.execute('DELETE FROM big_upload_parts WHERE device_id=? AND hash=?',(scope,h)); c.execute('DELETE FROM big_uploads WHERE device_id=? AND hash=?',(scope,h))
def _drop_finish(h,token):
 """Remove a finish this call holds, with the parts it moved (a mismatch, or the file got stored another way meanwhile)."""
 def mine(c):
  f=c.execute('SELECT token FROM big_finishing WHERE hash=?',(h,)).fetchone()
  return bool(f and f[0]==token)
 with connect() as c: only=_only(c,'big_parts')
 if not _drop_rows('big_parts','hash=?'+only+' AND NOT EXISTS (SELECT 1 FROM big_blobs b WHERE b.hash=big_parts.hash AND b.complete IS NOT NULL)',(h,),mine): return
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if mine(c):
   c.execute('DELETE FROM big_blobs WHERE hash=? AND complete IS NULL'+_only(c,'big_blobs'),(h,)); c.execute('DELETE FROM big_finishing WHERE hash=?',(h,))
def blob_part_put(h: str,seq: int,parts: int,data,device_id=None,sha: str=''):
 """Store part `seq` (0-based) of a file being uploaded in `parts` pieces. `sha` is the SHA-256 of this part (checked when given).
 Only the blob endpoint calls this, for an exempt project the calling key may write."""
 _check_hash(h)
 if not all(isinstance(v,int) and not isinstance(v,bool) for v in (seq,parts)) or not 0<=seq<parts<=MAX_PARTS: raise ValueError('Invalid part number')
 if not data or len(data)>PART_MAX: raise ValueError(f'A part holds 1 byte to {PART_MAX>>20} MiB')
 if sha and hashlib.sha256(data).hexdigest()!=sha: raise ValueError('Part content does not match its hash')
 if shutil.disk_usage(DATA).free<LOW_DISK+len(data): raise ValueError('Low disk space: upload refused')
 if _has_visible_blob(device_id,h) is not None: return {'hash':h,'complete':True}
 scope=_scope(device_id)
 with connect() as c: row=c.execute('SELECT parts FROM big_uploads WHERE device_id=? AND hash=?',(scope,h)).fetchone()
 if row and row[0]!=parts: _drop_rows('big_upload_parts','device_id=? AND hash=?',(scope,h))  # the sender changed its part size: start over
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  row=c.execute('SELECT parts FROM big_uploads WHERE device_id=? AND hash=?',(scope,h)).fetchone()
  if row and row[0]!=parts: c.execute('DELETE FROM big_upload_parts WHERE device_id=? AND hash=?',(scope,h))
  c.execute('INSERT INTO big_uploads(device_id,hash,size,parts,created,device) VALUES(?,?,0,?,?,?) ON CONFLICT(device_id,hash) DO UPDATE SET parts=excluded.parts,created=excluded.created,device=excluded.device',(scope,h,parts,time.time(),device_id))
  c.execute('INSERT OR REPLACE INTO big_upload_parts(device_id,hash,seq,data) VALUES(?,?,?,?)',(scope,h,seq,data))
 return {'hash':h,'seq':seq,'stored':True}
def blob_parts(hash: str,device_id=None):
 """Upload in parts: which parts of this file the hub already holds (`have`) and the part count it was started with, so an interrupted
 upload continues where it stopped. complete=true means the hub has the whole file (and this key may use it)."""
 _check_hash(hash)
 if _has_visible_blob(device_id,hash) is not None: return {'complete':True,'parts':0,'have':[]}
 scope=_scope(device_id)
 with connect() as c:
  row,ups=_upload(c,scope,hash)
  if not row: return {'complete':False,'parts':0,'have':[]}
  return {'complete':False,'parts':row[0],'have':sorted(set(ups)|set(_moved(c,scope,hash,row[0])))}
def blob_finish(device_id,hash: str):
 """Device: finish a file uploaded in parts. Every part must be there and the whole file must match its SHA-256; a mismatch discards the upload.
 The hash is checked without a write lock, then the parts move into big_parts one per short transaction. Any change meanwhile (a part sent
 again, another call taking over) stops it with 'retry blob_finish'; the retry continues from the parts already moved."""
 h=_check_hash(hash)
 if _has_visible_blob(device_id,h) is not None: return {'hash':h,'complete':True}
 scope=_scope(device_id)
 c=connect()
 try:
  c.execute('BEGIN')   # one read snapshot for the checks and the hash; it does not block writers
  row,ups=_upload(c,scope,h)
  if not row: raise ValueError('Parts are missing: ask blob_parts which, and upload them first')
  n,created,dev=row
  moved=_moved(c,scope,h,n)
  if set(ups)|set(moved)!=set(range(n)): raise ValueError('Parts are missing: ask blob_parts which, and upload them first')
  claim=_claim(c,h)
  digest=hashlib.sha256(); size=0
  for seq in range(n):  # a part sent again after a stopped finish replaces the one already moved
   table,rowid=('big_upload_parts',ups[seq][0]) if seq in ups else ('big_parts',moved[seq][0])
   with c.blobopen(table,'data',rowid,readonly=True) as b:
    for block in iter(lambda:b.read(1<<20),b''): digest.update(block); size+=len(block)
 finally: c.close()
 if digest.hexdigest()!=h:
  if claim and claim[0]==scope:   # this scope's stopped finish: its moved parts go too
   token=secrets.token_hex(8)
   with connect() as c:
    c.execute('BEGIN IMMEDIATE')
    if _claim(c,h)==claim: c.execute('INSERT OR REPLACE INTO big_finishing(hash,device_id,token,parts,beat) VALUES(?,?,?,?,?)',(h,scope,token,claim[2],time.time()))
   _drop_finish(h,token)
  _drop_upload(scope,h)
  raise ValueError('Blob content does not match its hash')
 token=secrets.token_hex(8)
 with connect() as c:   # take the finish: nothing may have changed since the hash was read
  c.execute('BEGIN IMMEDIATE')
  if _upload(c,scope,h)!=(row,ups) or _moved(c,scope,h,n)!=moved: raise ValueError('Upload changed while finishing; retry blob_finish')
  stored=bool(_sizes(c,[h]))
  if not stored:
   cur=_claim(c,h)
   if cur and cur[0]!=scope and time.time()-cur[3]<FINISH_STALE: raise ValueError('Another upload of this file is being finished; retry blob_finish in a few minutes')
   now=created=time.time()   # created doubles as the heartbeat that keeps gc_blobs away, and any part sent meanwhile changes it
   c.execute('UPDATE big_uploads SET created=? WHERE device_id=? AND hash=?',(now,scope,h))
   c.execute('INSERT OR REPLACE INTO big_finishing(hash,device_id,token,parts,beat) VALUES(?,?,?,?,?)',(h,scope,token,n,now))
   if cur: c.execute('UPDATE big_blobs SET size=0,parts=?,created=?,device=? WHERE hash=? AND complete IS NULL'+_only(c,'big_blobs'),(n,now,dev,h))
   else:
    c.execute('DELETE FROM big_blobs WHERE hash=? AND complete IS NULL'+_only(c,'big_blobs'),(h,))
    c.execute('INSERT INTO big_blobs(hash,size,parts,created,complete,device) VALUES(?,0,?,?,NULL,?)',(h,n,now,dev))
  elif _needs_staged(c,device_id): c.execute('INSERT OR IGNORE INTO staged_by VALUES(?,?)',(device_id,h))   # the file is already stored
 if stored:
  _drop_upload(scope,h)
  return {'hash':h,'size':size,'complete':True}
 def hold(c):   # inside each step: this call still holds the finish and no part was sent since
  f=c.execute('SELECT token FROM big_finishing WHERE hash=?',(h,)).fetchone()
  if not f or f[0]!=token or not c.execute('SELECT 1 FROM big_blobs WHERE hash=? AND complete IS NULL'+_only(c,'big_blobs'),(h,)).fetchone():
   raise ValueError('Another call took over finishing this file; retry blob_finish')
  u=c.execute('SELECT parts,created FROM big_uploads WHERE device_id=? AND hash=?',(scope,h)).fetchone()
  if not u or tuple(u)!=(n,created): raise ValueError('Upload changed while finishing; retry blob_finish')
  return True
 def beat(c):
  nonlocal created
  created=time.time()
  c.execute('UPDATE big_uploads SET created=? WHERE device_id=? AND hash=?',(created,scope,h))
  c.execute('UPDATE big_finishing SET beat=? WHERE hash=?',(created,h))
  c.execute('UPDATE big_blobs SET created=? WHERE hash=? AND complete IS NULL'+_only(c,'big_blobs'),(created,h))
 for seq in sorted(ups):
  rowid,length=ups[seq]
  if shutil.disk_usage(DATA).free<LOW_DISK+length: raise ValueError('Low disk space: finish stopped; free some space and retry blob_finish')
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   hold(c)
   if c.execute('INSERT OR REPLACE INTO big_parts(hash,seq,data) SELECT hash,seq,data FROM big_upload_parts WHERE rowid=? AND device_id=? AND hash=? AND seq=?',(rowid,scope,h,seq)).rowcount!=1:
    raise ValueError('Upload changed while finishing; retry blob_finish')
   c.execute('DELETE FROM big_upload_parts WHERE rowid=?',(rowid,))
   beat(c)
 with connect() as c: only=_only(c,'big_parts')
 _drop_rows('big_parts','hash=? AND seq>=?'+only,(h,n),hold)   # pieces of an older, abandoned finish with more parts
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  hold(c)
  if tuple(c.execute('SELECT count(*),coalesce(sum(length(data)),0) FROM big_parts WHERE hash=?'+only,(h,)).fetchone())!=(n,size):
   raise ValueError('Upload changed while finishing; retry blob_finish')
  stored=bool(_sizes(c,[h]))
  if not stored:
   now=time.time()
   c.execute('UPDATE big_blobs SET size=?,parts=?,created=?,complete=?,device=? WHERE hash=? AND complete IS NULL'+_only(c,'big_blobs'),(size,n,now,now,dev,h))
   c.execute('DELETE FROM big_finishing WHERE hash=?',(h,))
  if _needs_staged(c,device_id): c.execute('INSERT OR IGNORE INTO staged_by VALUES(?,?)',(device_id,h))
  c.execute('DELETE FROM big_upload_parts WHERE device_id=? AND hash=?',(scope,h))
  c.execute('DELETE FROM big_uploads WHERE device_id=? AND hash=?',(scope,h))
 if stored: _drop_finish(h,token)   # stored another way meanwhile: the moved copy is not needed
 return {'hash':h,'size':size,'complete':True}
