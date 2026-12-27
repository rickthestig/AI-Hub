"""The full restore test of one backup file (hub 1.104.0), with no other part of the hub: hubstore/backup_full.py runs it on the hub's own
backups and the off-disk restore drill, and deploy/verify_backup.py --full runs it on any computer. Importing it opens no database.

A backup's label is the meta row `backup_label` (JSON) that hubstore/backup_full.py writes into each copy: format, kind, hub version,
created, storage, counts, encrypted, key_id (the recovery key's id, never the key) and secrets ('carried' or 'enter again')."""
import hashlib, json, sqlite3
from pathlib import Path

LABEL_FORMAT=1
LABEL_ROW='backup_label'; CARRY_ROW='backup_carry'   # meta rows inside a backup copy
TEST_SAMPLE=64; TEST_SAMPLE_BYTES=256<<20; TEST_BIG_SAMPLE=2   # files read back and hashed in a test: how many, at most how many bytes, files stored in parts

# ---- the label --------------------------------------------------------------------------------------------------------------------------
LABEL_COUNTS=dict(projects='SELECT count(*) FROM projects',checkpoints='SELECT count(*) FROM checkpoints',files='SELECT count(*) FROM blobs',
 file_bytes='SELECT coalesce(sum(size),0) FROM blob_sizes',big_files='SELECT count(DISTINCT hash) FROM big_blobs WHERE complete IS NOT NULL',
 people='SELECT count(*) FROM users',keys='SELECT count(*) FROM tokens',skills='SELECT count(*) FROM skills',
 memories='SELECT (SELECT count(*) FROM memories)+(SELECT count(*) FROM hub_memories)')   # 1.329.0: the ones for the whole hub too
def _backup_counts(c):
 out={}
 for name,sql in LABEL_COUNTS.items():
  try: out[name]=c.execute(sql).fetchone()[0] or 0
  except sqlite3.Error: out[name]=None   # a table this hub version does not have
 return out
def _backup_label(c):
 """The label inside a backup copy, or None (a backup made before 1.104.0)."""
 try: r=c.execute('SELECT value FROM meta WHERE key=?',(LABEL_ROW,)).fetchone()
 except sqlite3.Error: return None
 try: label=json.loads(r[0]) if r else None
 except ValueError: return None
 return label if isinstance(label,dict) else None

# ---- the full restore test --------------------------------------------------------------------------------------------------------------
def _bf_has(c,table,column):
 return column in [r[1] for r in c.execute(f'PRAGMA table_info({table})')]
def _bf_parts(c,h):
 """The rowids of big_parts holding a file stored in parts, in order (hubstore/blobs.py _blob_rows, on the copy)."""
 if _bf_has(c,'big_blobs','device_id') and _bf_has(c,'big_parts','device_id'):
  b=c.execute('SELECT device_id FROM big_blobs WHERE hash=? AND complete IS NOT NULL ORDER BY complete LIMIT 1',(h,)).fetchone()
  return [r[0] for r in c.execute('SELECT rowid FROM big_parts WHERE device_id=? AND hash=? ORDER BY seq',(b[0],h))] if b else []
 return [r[0] for r in c.execute('SELECT rowid FROM big_parts WHERE hash=? ORDER BY seq',(h,))]
def _bf_hash(c,table,rowids):
 h=hashlib.sha256(); size=0
 for rowid in rowids:
  with c.blobopen(table,'data',rowid,readonly=True) as b:
   while block:=b.read(1<<20): h.update(block); size+=len(block)
 return h.hexdigest(),size
def _bf_wanted(c):
 """Every stored file the newest revision of each project uses: {hash: (project, path)}."""
 out={}
 for project,manifest in c.execute('SELECT project,manifest FROM checkpoints k WHERE revision=(SELECT max(revision) FROM checkpoints WHERE project=k.project)'):
  try: files=json.loads(manifest)
  except ValueError: raise ValueError(f'the newest revision of project {project} has a damaged file list') from None
  for path,h in (files.items() if isinstance(files,dict) else ()):
   if isinstance(h,str): out.setdefault(h,(project,path))
 return out
def deep_check(path,label_required=False):
 """The full restore test of one plain backup file: it opens on its own, passes SQLite's integrity check, matches its label, holds every file
 of each project's newest revision, and a sample of stored files hashes to their SHA-256. Returns what was checked; raises ValueError."""
 c=sqlite3.connect(Path(path).as_uri()+'?mode=ro&immutable=1',uri=True)
 try:
  if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise ValueError('the copy failed the integrity check')
  label=_backup_label(c); counts=_backup_counts(c)
  if label_required and not label: raise ValueError('the copy has no label (it was made before hub 1.104.0)')
  if label:
   for k in ('projects','checkpoints','files','big_files'):
    want=(label.get('counts') or {}).get(k)
    if isinstance(want,int) and counts.get(k)!=want: raise ValueError(f'the copy holds {counts.get(k)} {k}, but its label says {want}')
  wanted=_bf_wanted(c); missing=[]; hashes=list(wanted)
  big=_bf_has(c,'big_blobs','hash')
  for i in range(0,len(hashes),500):
   batch=hashes[i:i+500]; q=','.join('?'*len(batch))
   found={r[0] for r in c.execute(f'SELECT hash FROM blobs WHERE hash IN ({q})',batch)}
   if big: found|={r[0] for r in c.execute(f'SELECT hash FROM big_blobs WHERE complete IS NOT NULL AND hash IN ({q})',batch)}
   missing+=[h for h in batch if h not in found]
  if missing:
   project,where=wanted[missing[0]]
   raise ValueError(f'{len(missing)} file(s) of the newest revisions are missing from the copy (first: {where} in project {project})')
  read=0; nbytes=0
  for h,rowid,size in c.execute('SELECT b.hash,b.rowid,coalesce(s.size,0) FROM blobs b LEFT JOIN blob_sizes s ON s.hash=b.hash ORDER BY random() LIMIT ?',(TEST_SAMPLE,)).fetchall():
   if nbytes+size>TEST_SAMPLE_BYTES and read: continue
   got,n=_bf_hash(c,'blobs',[rowid])
   if got!=h: raise ValueError(f'a stored file does not match its SHA-256 ({h[:12]})')
   read+=1; nbytes+=n
  big_read=0
  if big:
   for (h,) in c.execute('SELECT DISTINCT hash FROM big_blobs WHERE complete IS NOT NULL ORDER BY random() LIMIT ?',(TEST_BIG_SAMPLE,)).fetchall():
    rows=_bf_parts(c,h)
    if not rows: raise ValueError(f'a file stored in parts has no parts ({h[:12]})')
    got,n=_bf_hash(c,'big_parts',rows)
    if got!=h: raise ValueError(f'a file stored in parts does not match its SHA-256 ({h[:12]})')
    big_read+=1; nbytes+=n
  return dict(projects=counts['projects'],revisions=counts['checkpoints'],files_checked=len(wanted),rehashed=read+big_read,rehashed_bytes=nbytes,
   labelled=bool(label),hub=(label or {}).get('hub',''),secrets=(label or {}).get('secrets',''))
 finally: c.close()
