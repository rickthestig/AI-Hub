"""Files uploaded and stored in numbered parts (exempt projects, files too big for one blob)."""
import hashlib, shutil, time
from hubstore.blobs import _check_hash, _sizes
from hubstore.db import connect
from hubstore.lookups import _restricted
from hubstore.settings import DATA, LOW_DISK, MAX_PARTS, PART_MAX

# Files uploaded and stored in parts (1.10.0, new tables only): big_blobs is one row per file (complete = when the whole file was verified),
# big_parts holds its numbered pieces. No single database value has to hold the file, and an interrupted upload continues with the missing parts.
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS big_blobs(hash TEXT PRIMARY KEY,size INTEGER NOT NULL,parts INTEGER NOT NULL,created REAL NOT NULL,complete REAL,device TEXT);
 CREATE TABLE IF NOT EXISTS big_parts(hash TEXT NOT NULL,seq INTEGER NOT NULL,data BLOB NOT NULL,PRIMARY KEY(hash,seq));
 ''')
def blob_part_put(h: str,seq: int,parts: int,data,device_id=None,sha: str=''):
 """Store part `seq` (0-based) of a file being uploaded in `parts` pieces. `sha` is the SHA-256 of this part (checked when given).
 Only the blob endpoint calls this, for an exempt project the calling key may write."""
 _check_hash(h)
 if not all(isinstance(v,int) and not isinstance(v,bool) for v in (seq,parts)) or not 0<=seq<parts<=MAX_PARTS: raise ValueError('Invalid part number')
 if not data or len(data)>PART_MAX: raise ValueError(f'A part holds 1 byte to {PART_MAX>>20} MiB')
 if sha and hashlib.sha256(data).hexdigest()!=sha: raise ValueError('Part content does not match its hash')
 if shutil.disk_usage(DATA).free<LOW_DISK+len(data): raise ValueError('Low disk space: upload refused')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if _sizes(c,[h]): return {'hash':h,'complete':True}
  row=c.execute('SELECT parts FROM big_blobs WHERE hash=?',(h,)).fetchone()
  if row and row[0]!=parts: c.execute('DELETE FROM big_parts WHERE hash=?',(h,))  # the sender changed its part size: start over
  c.execute('INSERT INTO big_blobs VALUES(?,0,?,?,NULL,?) ON CONFLICT(hash) DO UPDATE SET parts=excluded.parts,device=excluded.device',(h,parts,time.time(),device_id))
  c.execute('INSERT OR REPLACE INTO big_parts VALUES(?,?,?)',(h,seq,data))
 return {'hash':h,'seq':seq,'stored':True}
def blob_parts(hash: str):
 """Upload in parts: which parts of this file the hub already holds (`have`) and the part count it was started with, so an interrupted
 upload continues where it stopped. complete=true means the hub has the whole file."""
 _check_hash(hash)
 with connect() as c:
  if _sizes(c,[hash]): return {'complete':True,'parts':0,'have':[]}
  row=c.execute('SELECT parts FROM big_blobs WHERE hash=?',(hash,)).fetchone()
  return {'complete':False,'parts':row[0] if row else 0,'have':[r[0] for r in c.execute('SELECT seq FROM big_parts WHERE hash=? ORDER BY seq',(hash,))]}
def blob_finish(device_id,hash: str):
 """Device: finish a file uploaded in parts. Every part must be there and the whole file must match its SHA-256; a mismatch discards the upload."""
 h=_check_hash(hash)
 c=connect()
 try:
  if _sizes(c,[h]): return {'hash':h,'complete':True}
  row=c.execute('SELECT parts FROM big_blobs WHERE hash=?',(h,)).fetchone()
  rows=c.execute('SELECT seq,rowid FROM big_parts WHERE hash=? ORDER BY seq',(h,)).fetchall()
  if not row or [r[0] for r in rows]!=list(range(row[0])): raise ValueError('Parts are missing: ask blob_parts which, and upload them first')
  digest=hashlib.sha256(); size=0
  for _,rowid in rows:  # read without a write transaction: hashing a large file must not block other writers
   with c.blobopen('big_parts','data',rowid,readonly=True) as b:
    for block in iter(lambda:b.read(1<<20),b''): digest.update(block); size+=len(block)
 finally: c.close()
 ok=digest.hexdigest()==h
 with connect() as c:
  if ok:
   c.execute('UPDATE big_blobs SET size=?,complete=?,created=? WHERE hash=? AND complete IS NULL',(size,time.time(),time.time(),h))
   if device_id and _restricted(c,device_id): c.execute('INSERT OR IGNORE INTO staged_by VALUES(?,?)',(device_id,h))
  else: c.execute('DELETE FROM big_parts WHERE hash=?',(h,)); c.execute('DELETE FROM big_blobs WHERE hash=?',(h,))
 if not ok: raise ValueError('Blob content does not match its hash')
 return {'hash':h,'size':size,'complete':True}
