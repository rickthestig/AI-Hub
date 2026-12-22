"""Scheduled, verified copies of the database. On PostgreSQL (hub 1.67.0) each copy is the same SQLite file, written from one snapshot of the
PostgreSQL database by hubstore/pg_copy.py, so every backup tool and restore works the same on both kinds of storage."""
import os, re, shutil, sqlite3, time
from hubstore.atrest import AtRestLocked, backup_encrypt_wanted
from hubstore.db import PG, connect
from hubstore.offsite_crypt import SUFFIX, encrypt_file
from hubstore.formats import file_size
from hubstore.partials import partial_file, partials_sweep
from hubstore.settings import BACKUP_DIR, BACKUP_HOURS, BACKUP_KEEP, DB

BACKUP_RE=re.compile(r'hub-\d{8}-\d{6}\.sqlite3(\.aihb)?')   # .aihb: encrypted with the recovery key (hub 1.102.0, hubstore/atrest.py)
def _meta(c,key,default=''):
 r=c.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()
 return r[0] if r else default
def _meta_set(c,key,value): c.execute('INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,str(value)))
def backups_list():
 """Admin: the verified backups kept, newest first: file name, size and time. Contents and paths are never returned."""
 try: files=sorted((f for f in BACKUP_DIR.iterdir() if BACKUP_RE.fullmatch(f.name)),key=lambda f:f.name,reverse=True)
 except OSError: return []
 return [dict(name=f.name,bytes=f.stat().st_size,created=f.stat().st_mtime) for f in files]
def _backup_state(c):
 kept=backups_list()
 return dict(enabled=BACKUP_HOURS>0,hours=BACKUP_HOURS,last_ok=float(_meta(c,'backup_ok','0')),last_attempt=float(_meta(c,'backup_attempt','0')),last_error=_meta(c,'backup_error'),count=len(kept),bytes=sum(b['bytes'] for b in kept))
def _backup_check(path,live):
 """The restore check: the copy must open on its own, pass SQLite's integrity check and hold at least what the live database held when the copy began."""
 c=sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True)
 try:
  if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise ValueError('the copy failed the integrity check')
  got=tuple(c.execute('SELECT (SELECT count(*) FROM projects),(SELECT count(*) FROM checkpoints)').fetchone())
  if got[0]<live[0] or got[1]<live[1]: raise ValueError(f'the copy is incomplete ({got[0]} projects, {got[1]} checkpoints; expected at least {live[0]}, {live[1]})')
 finally: c.close()
def backup_now():
 """Admin: copy the database now, check that the copy can be restored, and keep the newest AI_BACKUP_KEEP copies. Also run on a schedule."""
 now=time.time(); error=''; name=''
 try:
  BACKUP_DIR.mkdir(parents=True,exist_ok=True); partials_sweep(BACKUP_DIR)   # 1.228.0: what a killed backup left goes first, so it does not cost this one its room
  if PG:
   with connect() as c: size=c.execute('SELECT pg_database_size(current_database())').fetchone()[0]
  else: size=sum(file_size(f) for f in (DB,DB.with_name(DB.name+'-wal')))
  if shutil.disk_usage(BACKUP_DIR).free<2*size: raise OSError('not enough free disk space for a backup')
  with partial_file(BACKUP_DIR) as tmp:
   if PG:
    from hubstore.pg_copy import export_sqlite
    live=export_sqlite(tmp)
   else:
    src=sqlite3.connect(DB,timeout=30); dst=sqlite3.connect(tmp)
    try:
     live=tuple(src.execute('SELECT (SELECT count(*) FROM projects),(SELECT count(*) FROM checkpoints)').fetchone())
     src.backup(dst); dst.execute('PRAGMA journal_mode=DELETE'); dst.commit()  # one self-contained file, no -wal beside it
    finally: dst.close(); src.close()
   name=time.strftime('hub-%Y%m%d-%H%M%S.sqlite3',time.gmtime(now))
   try:
    with connect() as c: key=backup_encrypt_wanted(c)
   except AtRestLocked: key=None   # the data key does not open (another web token): keep this backup plain rather than none
   from hubstore.backup_full import stamp_backup   # here, not at the top: backup_full imports this module
   label=stamp_backup(tmp,key,now)   # 1.104.0: the label (version, counts, encryption) inside the copy, before it is checked and sealed
   _backup_check(tmp,live)
   if key:   # 1.102.0: encrypted with the recovery key as soon as it passed its check; the plain copy never reaches its name
    with partial_file(BACKUP_DIR,SUFFIX) as sealed: encrypt_file(tmp,sealed,key); os.replace(sealed,BACKUP_DIR/(name+SUFFIX)); name+=SUFFIX
   else: os.replace(tmp,BACKUP_DIR/name)
  for old in backups_list()[BACKUP_KEEP:]: (BACKUP_DIR/old['name']).unlink()
  from hubstore.backup_full import record_backup
  record_backup(name,label)
 except (OSError,sqlite3.Error,ValueError) as e: error=(str(e) or type(e).__name__)[:300]
 with connect() as c:
  _meta_set(c,'backup_attempt',now); _meta_set(c,'backup_error',error)
  if not error: _meta_set(c,'backup_ok',now)
 if error: raise ValueError('Backup failed: '+error)
 return dict(name=name,kept=len(backups_list()))
def backup_due():
 if BACKUP_HOURS<=0: return False
 with connect() as c: return time.time()-max(float(_meta(c,'backup_ok','0')),float(_meta(c,'backup_attempt','0')))>BACKUP_HOURS*3600
