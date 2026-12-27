"""Content-addressed file storage: single-row blobs, sizes, streaming reads, garbage collection."""
import hashlib, json, os, shutil, sqlite3, time
from hubstore import db
from hubstore.db import connect
from hubstore.lookups import _needs_staged, _restricted
from hubstore.settings import DATA, HASH_RE, LOW_DISK, MAX_FILE, MAX_FILES

# The largest single value SQLite stores (1 GB unless compiled otherwise). A file is one blob row, so this is the real ceiling even for a project
# exempt from the file-size limits: refuse it with a clear message instead of failing inside the insert.
with connect() as c:
 MAX_BLOB=c.getlimit(sqlite3.SQLITE_LIMIT_LENGTH)
 # 1.328.0: the history of a project in the bin (hubstore/project_bin.py) stands here, with the columns of checkpoints. Its files are in use like any other's.
 c.execute('CREATE TABLE IF NOT EXISTS project_bin_history(project TEXT NOT NULL,revision INTEGER NOT NULL,created REAL,metadata TEXT NOT NULL,manifest TEXT NOT NULL,PRIMARY KEY(project,revision))')
_MANIFESTS='SELECT manifest FROM checkpoints UNION ALL SELECT manifest FROM project_bin_history'
def _blob_sizes_ready(c):
 """True when blob_sizes has been backfilled for this DB and triggers keep it in sync with blobs."""
 try:
  r=c.execute("SELECT value FROM meta WHERE key='blob_sizes_ready'").fetchone()
  return bool(r and r[0]=='1')
 except sqlite3.OperationalError:
  return False
def _ensure_blob_sizes(c):
 """Ensure blob_sizes(hash, size) exists, has sync triggers on blobs, and is backfilled once without copying blob bytes."""
 if _blob_sizes_ready(c): return True
 try:
  if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'").fetchone(): return False
  in_tx=c.in_transaction
  c.execute('CREATE TABLE IF NOT EXISTS blob_sizes(hash TEXT PRIMARY KEY,size INTEGER NOT NULL)')
  c.execute('CREATE TRIGGER IF NOT EXISTS blobs_ai AFTER INSERT ON blobs BEGIN INSERT OR REPLACE INTO blob_sizes(hash,size) VALUES(NEW.hash,length(NEW.data)); END')
  c.execute('CREATE TRIGGER IF NOT EXISTS blobs_ad AFTER DELETE ON blobs BEGIN DELETE FROM blob_sizes WHERE hash=OLD.hash; END')
  c.execute('CREATE TRIGGER IF NOT EXISTS blobs_au AFTER UPDATE OF data ON blobs BEGIN INSERT OR REPLACE INTO blob_sizes(hash,size) VALUES(NEW.hash,length(NEW.data)); END')
  c.execute('INSERT OR IGNORE INTO blob_sizes(hash,size) SELECT hash,length(data) FROM blobs')
  c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('blob_sizes_ready','1')")
  if not in_tx: c.commit()
  return True
 except sqlite3.OperationalError:
  return False
def _sizes(c,hashes):
 """Size of every stored file among these hashes: single-row blobs and finished files stored in parts."""
 hashes=sorted(set(hashes)); out={}
 if not hashes: return out
 fast=_blob_sizes_ready(c)
 for i in range(0,len(hashes),500):
  part=hashes[i:i+500]; marks=','.join('?'*len(part))
  if fast: out.update(c.execute('SELECT hash,size FROM blob_sizes WHERE hash IN (%s)'%marks,part).fetchall())
  else: out.update(c.execute('SELECT hash,length(data) FROM blobs WHERE hash IN (%s)'%marks,part).fetchall())
  out.update(c.execute('SELECT hash,size FROM big_blobs WHERE complete IS NOT NULL AND hash IN (%s)'%marks,part).fetchall())
 return out
def _check_hash(h):
 if not isinstance(h,str) or not HASH_RE.fullmatch(h): raise ValueError('Invalid blob hash')
 return h
def blobs_missing(hashes: list[str]):
 """Staged uploads: return the subset of these SHA-256 hashes the hub does not hold yet, so interrupted uploads resume instead of restarting."""
 if not isinstance(hashes,list) or len(hashes)>MAX_FILES: raise ValueError('Too many hashes')
 hashes=[_check_hash(h) for h in hashes]; have=set()
 with connect() as c:
  have.update(_sizes(c,hashes))
 return {'missing':[h for h in hashes if h not in have]}
def put_blob(h: str,data,device_id=None):
 """Store one file's raw bytes under its SHA-256 (staged upload). It joins a project only when a checkpoint references it."""
 _check_hash(h)
 if len(data)>MAX_FILE: raise ValueError(f'Limit: {MAX_FILE>>20} MiB per file')
 if hashlib.sha256(data).hexdigest()!=h: raise ValueError('Blob content does not match its hash')
 with connect() as c:
  if _needs_staged(c,device_id): c.execute('INSERT OR IGNORE INTO staged_by VALUES(?,?)',(device_id,h))
  if c.execute('SELECT 1 FROM big_blobs WHERE hash=? AND complete IS NOT NULL',(h,)).fetchone(): stored=False
  else: stored=c.execute('INSERT OR IGNORE INTO blobs(hash,data,created) VALUES(?,?,?)',(h,data,time.time())).rowcount==1
 return {'hash':h,'size':len(data),'stored':stored}
def put_blob_file(h: str,path,device_id=None):
 """Store one file's raw bytes under its SHA-256, streaming from a spooled upload in chunks so a file of any size is never held in memory. Only the
 blob endpoint calls this, for a project the portal exempted from the file-size limits; it checks the hash the same way put_blob does."""
 _check_hash(h)
 size=os.path.getsize(path)
 if size>MAX_BLOB: raise ValueError(f'Limit: {MAX_BLOB>>20} MiB per file (the largest single file the database can hold)')
 if shutil.disk_usage(DATA).free<LOW_DISK+size: raise ValueError('Low disk space: upload refused')
 with connect() as c: known=bool(c.execute('SELECT 1 FROM blobs WHERE hash=?',(h,)).fetchone() or c.execute('SELECT 1 FROM big_blobs WHERE hash=? AND complete IS NOT NULL',(h,)).fetchone())
 if known:
  # Already stored: the upload still has to match its hash before it counts as this key's, or a restricted key that only knows a hash could
  # claim the file by sending any bytes and then read it (allowed_hashes).
  digest=hashlib.sha256()
  with open(path,'rb') as f:
   for block in iter(lambda:f.read(1<<20),b''): digest.update(block)
  if digest.hexdigest()!=h: raise ValueError('Blob content does not match its hash')
  with connect() as c:
   if _needs_staged(c,device_id): c.execute('INSERT OR IGNORE INTO staged_by VALUES(?,?)',(device_id,h))
  return {'hash':h,'size':size,'stored':False}
 with connect() as c:
  if c.execute('SELECT 1 FROM blobs WHERE hash=?',(h,)).fetchone() or c.execute('SELECT 1 FROM big_blobs WHERE hash=? AND complete IS NOT NULL',(h,)).fetchone(): return put_blob_file(h,path,device_id)   # stored meanwhile: check it as above
  row=c.execute('INSERT INTO blobs(hash,data,created) VALUES(?,zeroblob(?),?)',(h,size,time.time()))
  digest=hashlib.sha256()
  with c.blobopen('blobs','data',row.lastrowid) as b, open(path,'rb') as f:
   for block in iter(lambda:f.read(1<<20),b''):
    digest.update(block); b.write(block)
  if digest.hexdigest()!=h: raise ValueError('Blob content does not match its hash')  # the rollback discards the partial row
  if _needs_staged(c,device_id): c.execute('INSERT OR IGNORE INTO staged_by VALUES(?,?)',(device_id,h))   # only once the bytes matched
 return {'hash':h,'size':size,'stored':True}
def upload_limit(project_id: str=''):
 """The per-file cap a staged upload must respect: MAX_FILE, or None when the portal has exempted this project from the file-size limits.
 An unknown or empty project id means the default cap."""
 if not project_id: return MAX_FILE
 with connect() as c: return None if c.execute('SELECT 1 FROM project_limits WHERE project=?',(project_id,)).fetchone() else MAX_FILE
def blob_size(h):
 """Size in bytes of a stored blob, or None. length() reads the record header, not the data."""
 with connect() as c: return _sizes(c,[_check_hash(h)]).get(h)
def _has_device_id(c,table):
 return 'device_id' in [r[1] for r in c.execute(f'PRAGMA table_info({table})')]
def _blob_rows(c,h):
 """(table, rowid) of the stored pieces of a file: its single blobs row, or, for a file uploaded in parts (blob_part_put), each part in order."""
 r=c.execute('SELECT rowid FROM blobs WHERE hash=?',(_check_hash(h),)).fetchone()
 if r: return [('blobs',r[0])]
 if _has_device_id(c,'big_blobs') and _has_device_id(c,'big_parts'):
  b=c.execute('SELECT device_id FROM big_blobs WHERE hash=? AND complete IS NOT NULL ORDER BY complete LIMIT 1',(h,)).fetchone()
  if not b: return []
  return [('big_parts',x[0]) for x in c.execute('SELECT rowid FROM big_parts WHERE device_id=? AND hash=? ORDER BY seq',(b[0],h)).fetchall()]
 if not c.execute('SELECT 1 FROM big_blobs WHERE hash=? AND complete IS NOT NULL LIMIT 1',(h,)).fetchone(): return []
 return [('big_parts',x[0]) for x in c.execute('SELECT rowid FROM big_parts WHERE hash=? ORDER BY seq',(h,)).fetchall()]
def _read_row(c,table,rowid,chunk,skip=0):
 with c.blobopen(table,'data',rowid,readonly=True) as b:
  if skip: b.seek(skip)
  while block:=b.read(chunk): yield block
def iter_blob(h,chunk=1<<20,start=0):
 """Yield a stored blob in chunks using SQLite incremental I/O, so a download never holds the whole file in memory. `start` skips that many
 bytes (a download resumed with an HTTP Range) without reading them: whole parts by their stored length, then a seek within the next one.
 The web server asks for each chunk from whichever worker thread is free, so this has a connection of its own that any thread may use (1.230.0): on a
 thread's kept one, SQLite refused the second thread and the half-read file stayed open, and that thread then answered from an old copy of the
 hub (an earlier revision as the latest, saves refused as busy) until it was cleared away."""
 c=connect() if db.PG else sqlite3.connect(db.DB,timeout=30,check_same_thread=False)
 try:
  for table,rowid in _blob_rows(c,h):
   if start:
    size=c.execute(f'SELECT length(data) FROM {table} WHERE rowid=?',(rowid,)).fetchone()[0]  # table: blobs or big_parts, from _blob_rows
    if start>=size: start-=size; continue
   yield from _read_row(c,table,rowid,chunk,start); start=0
 finally: c.close()
def gc_blobs(dry_run: bool=True,min_age_days: float=7):
 """Admin: delete staged blobs that no checkpoint references and that were uploaded more than min_age_days ago (at least one hour). Defaults to a dry run."""
 cutoff=time.time()-max(float(min_age_days),1/24)*86400
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); used=set()
  for (m,) in c.execute(_MANIFESTS): used.update(json.loads(m).values())
  blob_orphans=[(h,s) for h,s in c.execute('SELECT hash,length(data) FROM blobs WHERE created IS NOT NULL AND created<?',(cutoff,)) if h not in used]
  # Files stored in parts: unreferenced completed ones, legacy unfinished rows in big_blobs, and unfinished per-device uploads in big_uploads.
  scoped=_has_device_id(c,'big_blobs') and _has_device_id(c,'big_parts')
  if scoped:
   big_orphans=[(d,h,s) for d,h,comp,s in c.execute('SELECT b.device_id,b.hash,b.complete,(SELECT coalesce(sum(length(data)),0) FROM big_parts p WHERE p.device_id=b.device_id AND p.hash=b.hash) FROM big_blobs b WHERE b.created<?',(cutoff,)).fetchall() if comp is None or h not in used]
  else:
   big_orphans=[(None,h,s) for h,comp,s in c.execute('SELECT b.hash,b.complete,(SELECT coalesce(sum(length(data)),0) FROM big_parts p WHERE p.hash=b.hash) FROM big_blobs b WHERE b.created<?',(cutoff,)).fetchall() if comp is None or h not in used]
  upload_orphans=[(d,h,s) for d,h,s in c.execute('SELECT u.device_id,u.hash,(SELECT coalesce(sum(length(data)),0) FROM big_upload_parts p WHERE p.device_id=u.device_id AND p.hash=u.hash) FROM big_uploads u WHERE u.created<?',(cutoff,)).fetchall()]
  if not dry_run:
   hs=sorted(h for h,_ in blob_orphans)
   for i in range(0,len(hs),500):
    part=hs[i:i+500]; marks=','.join('?'*len(part))
    c.execute('DELETE FROM blobs WHERE hash IN (%s)'%marks,part)
   for d,h,_ in big_orphans:
    if scoped:
     c.execute('DELETE FROM big_parts WHERE device_id=? AND hash=?',(d,h))
     c.execute('DELETE FROM big_blobs WHERE device_id=? AND hash=?',(d,h))
    else:
     c.execute('DELETE FROM big_parts WHERE hash=?',(h,))
     c.execute('DELETE FROM big_blobs WHERE hash=?',(h,))
   for d,h,_ in upload_orphans:
    c.execute('DELETE FROM big_upload_parts WHERE device_id=? AND hash=?',(d,h))
    c.execute('DELETE FROM big_uploads WHERE device_id=? AND hash=?',(d,h))
 return {'orphans':len(blob_orphans)+len(big_orphans)+len(upload_orphans),'bytes':sum(s for _,s in blob_orphans)+sum(s for _,_,s in big_orphans)+sum(s for _,_,s in upload_orphans),'deleted':not dry_run}
def _b64_size(encoded):
 if not isinstance(encoded,str) or len(encoded)%4: raise ValueError('Invalid base64 content')
 return len(encoded)//4*3-(encoded.endswith('=')+encoded.endswith('=='))
def _unreferenced(c,hashes):
 """Of these blob hashes, the ones no remaining checkpoint in any project uses, one in the bin included."""
 hashes=set(hashes)
 if hashes:
  for (m,) in c.execute(_MANIFESTS):
   hashes.difference_update(json.loads(m).values())
   if not hashes: break
 return hashes
def _drop_blobs(c,hashes,delete):
 total=0; hashes=sorted(hashes); scoped=_has_device_id(c,'big_blobs') and _has_device_id(c,'big_parts'); fast=_blob_sizes_ready(c)
 for i in range(0,len(hashes),500):
  part=hashes[i:i+500]; marks=','.join('?'*len(part))
  if fast: total+=c.execute('SELECT coalesce(sum(size),0) FROM blob_sizes WHERE hash IN (%s)'%marks,part).fetchone()[0]
  else: total+=c.execute('SELECT coalesce(sum(length(data)),0) FROM blobs WHERE hash IN (%s)'%marks,part).fetchone()[0]
  if scoped:
   total+=c.execute('SELECT coalesce(sum(length(p.data)),0) FROM big_parts p JOIN big_blobs b ON b.device_id=p.device_id AND b.hash=p.hash WHERE b.complete IS NOT NULL AND p.hash IN (%s)'%marks,part).fetchone()[0]
  else:
   total+=c.execute('SELECT coalesce(sum(length(p.data)),0) FROM big_parts p JOIN big_blobs b ON b.hash=p.hash WHERE b.complete IS NOT NULL AND p.hash IN (%s)'%marks,part).fetchone()[0]
  if delete:
   c.execute('DELETE FROM blobs WHERE hash IN (%s)'%marks,part)
   if scoped:
    c.execute('DELETE FROM big_parts WHERE hash IN (%s) AND EXISTS (SELECT 1 FROM big_blobs b WHERE b.device_id=big_parts.device_id AND b.hash=big_parts.hash AND b.complete IS NOT NULL)'%marks,part)
   else:
    c.execute('DELETE FROM big_parts WHERE hash IN (%s) AND EXISTS (SELECT 1 FROM big_blobs b WHERE b.hash=big_parts.hash AND b.complete IS NOT NULL)'%marks,part)
   c.execute('DELETE FROM big_blobs WHERE complete IS NOT NULL AND hash IN (%s)'%marks,part)
 return total
