"""Content-addressed file storage: single-row blobs, sizes, streaming reads, garbage collection."""
import hashlib, json, os, shutil, sqlite3, time
from hubstore.db import connect
from hubstore.lookups import _restricted
from hubstore.settings import DATA, HASH_RE, LOW_DISK, MAX_FILE, MAX_FILES

# The largest single value SQLite stores (1 GB unless compiled otherwise). A file is one blob row, so this is the real ceiling even for a project
# exempt from the file-size limits: refuse it with a clear message instead of failing inside the insert.
with connect() as c: MAX_BLOB=c.getlimit(sqlite3.SQLITE_LIMIT_LENGTH)
def _sizes(c,hashes):
 """Size of every stored file among these hashes: single-row blobs and finished files stored in parts."""
 hashes=sorted(set(hashes)); out={}
 for i in range(0,len(hashes),500):
  part=hashes[i:i+500]; marks=','.join('?'*len(part))
  out.update(c.execute('SELECT hash,length(data) FROM blobs WHERE hash IN (%s)'%marks,part).fetchall())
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
  if device_id and _restricted(c,device_id): c.execute('INSERT OR IGNORE INTO staged_by VALUES(?,?)',(device_id,h))
  stored=c.execute('INSERT OR IGNORE INTO blobs(hash,data,created) VALUES(?,?,?)',(h,data,time.time())).rowcount==1
 return {'hash':h,'size':len(data),'stored':stored}
def put_blob_file(h: str,path,device_id=None):
 """Store one file's raw bytes under its SHA-256, streaming from a spooled upload in chunks so a file of any size is never held in memory. Only the
 blob endpoint calls this, for a project the portal exempted from the file-size limits; it checks the hash the same way put_blob does."""
 _check_hash(h)
 size=os.path.getsize(path)
 if size>MAX_BLOB: raise ValueError(f'Limit: {MAX_BLOB>>20} MiB per file (the largest single file the database can hold)')
 if shutil.disk_usage(DATA).free<LOW_DISK+size: raise ValueError('Low disk space: upload refused')
 with connect() as c: known=bool(c.execute('SELECT 1 FROM blobs WHERE hash=?',(h,)).fetchone())
 if known:
  # Already stored: the upload still has to match its hash before it counts as this key's, or a restricted key that only knows a hash could
  # claim the file by sending any bytes and then read it (allowed_hashes).
  digest=hashlib.sha256()
  with open(path,'rb') as f:
   for block in iter(lambda:f.read(1<<20),b''): digest.update(block)
  if digest.hexdigest()!=h: raise ValueError('Blob content does not match its hash')
  with connect() as c:
   if device_id and _restricted(c,device_id): c.execute('INSERT OR IGNORE INTO staged_by VALUES(?,?)',(device_id,h))
  return {'hash':h,'size':size,'stored':False}
 with connect() as c:
  if c.execute('SELECT 1 FROM blobs WHERE hash=?',(h,)).fetchone(): return put_blob_file(h,path,device_id)   # stored meanwhile: check it as above
  row=c.execute('INSERT INTO blobs(hash,data,created) VALUES(?,zeroblob(?),?)',(h,size,time.time()))
  digest=hashlib.sha256()
  with c.blobopen('blobs','data',row.lastrowid) as b, open(path,'rb') as f:
   for block in iter(lambda:f.read(1<<20),b''):
    digest.update(block); b.write(block)
  if digest.hexdigest()!=h: raise ValueError('Blob content does not match its hash')  # the rollback discards the partial row
  if device_id and _restricted(c,device_id): c.execute('INSERT OR IGNORE INTO staged_by VALUES(?,?)',(device_id,h))   # only once the bytes matched
 return {'hash':h,'size':size,'stored':True}
def upload_limit(project_id: str=''):
 """The per-file cap a staged upload must respect: MAX_FILE, or None when the portal has exempted this project from the file-size limits.
 An unknown or empty project id means the default cap."""
 if not project_id: return MAX_FILE
 with connect() as c: return None if c.execute('SELECT 1 FROM project_limits WHERE project=?',(project_id,)).fetchone() else MAX_FILE
def blob_size(h):
 """Size in bytes of a stored blob, or None. length() reads the record header, not the data."""
 with connect() as c: return _sizes(c,[_check_hash(h)]).get(h)
def _blob_rows(c,h):
 """(table, rowid) of the stored pieces of a file: its single blobs row, or, for a file uploaded in parts (blob_part_put), each part in order."""
 r=c.execute('SELECT rowid FROM blobs WHERE hash=?',(_check_hash(h),)).fetchone()
 if r: return [('blobs',r[0])]
 return [('big_parts',x[0]) for x in c.execute('SELECT p.rowid FROM big_parts p JOIN big_blobs b ON b.hash=p.hash WHERE p.hash=? AND b.complete IS NOT NULL ORDER BY p.seq',(h,)).fetchall()]
def _read_row(c,table,rowid,chunk,skip=0):
 with c.blobopen(table,'data',rowid,readonly=True) as b:
  if skip: b.seek(skip)
  while block:=b.read(chunk): yield block
def iter_blob(h,chunk=1<<20,start=0):
 """Yield a stored blob in chunks using SQLite incremental I/O, so a download never holds the whole file in memory. `start` skips that many
 bytes (a download resumed with an HTTP Range) without reading them: whole parts by their stored length, then a seek within the next one."""
 c=connect()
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
  for (m,) in c.execute('SELECT manifest FROM checkpoints'): used.update(json.loads(m).values())
  orphans=[(h,s) for h,s in c.execute('SELECT hash,length(data) FROM blobs WHERE created IS NOT NULL AND created<?',(cutoff,)) if h not in used]
  # Files stored in parts: unreferenced ones, and uploads that were started but never finished.
  orphans+=[(h,s) for h,s in c.execute('SELECT b.hash,(SELECT coalesce(sum(length(data)),0) FROM big_parts p WHERE p.hash=b.hash) FROM big_blobs b WHERE b.created<?',(cutoff,)).fetchall() if h not in used]
  if not dry_run: _drop_blobs(c,[h for h,_ in orphans],True)
 return {'orphans':len(orphans),'bytes':sum(s for _,s in orphans),'deleted':not dry_run}
def _b64_size(encoded):
 if not isinstance(encoded,str) or len(encoded)%4: raise ValueError('Invalid base64 content')
 return len(encoded)//4*3-(encoded.endswith('=')+encoded.endswith('=='))
def _unreferenced(c,hashes):
 """Of these blob hashes, the ones no remaining checkpoint in any project uses."""
 hashes=set(hashes)
 if hashes:
  for (m,) in c.execute('SELECT manifest FROM checkpoints'):
   hashes.difference_update(json.loads(m).values())
   if not hashes: break
 return hashes
def _drop_blobs(c,hashes,delete):
 total=0; hashes=sorted(hashes)
 for i in range(0,len(hashes),500):
  part=hashes[i:i+500]; marks=','.join('?'*len(part))
  total+=c.execute('SELECT coalesce(sum(length(data)),0) FROM blobs WHERE hash IN (%s)'%marks,part).fetchone()[0]
  total+=c.execute('SELECT coalesce(sum(length(data)),0) FROM big_parts WHERE hash IN (%s)'%marks,part).fetchone()[0]
  if delete:
   for table in ('blobs','big_parts','big_blobs'): c.execute('DELETE FROM %s WHERE hash IN (%s)'%(table,marks),part)
 return total
