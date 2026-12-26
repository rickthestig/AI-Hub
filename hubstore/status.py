"""Health, disk use and hub status figures for the portal and health checks."""
import json, shutil, sqlite3, threading, time
from hubstore.alerts import alerts
from hubstore.alert_faults import failed_open
from hubstore.backups import _backup_state
from hubstore.offsite import offsite_summary
from hubstore.blobs import _blob_sizes_ready, _drop_blobs, _ensure_blob_sizes, _has_device_id, _sizes
from hubstore import ha as _ha
from hubstore.db import PG, cache_token, connect
from hubstore.faults import loop_problems, loop_words
from hubstore.formats import file_size
from hubstore.lookups import _manifest, project
from hubstore.settings import DATA, DB, STARTED

_STORAGE_TTL=15.0
_STORAGE_LOCK=threading.Lock()
_STORAGE_CACHE=None   # (monotonic_ts, (cache_token, data_version), dict)
def invalidate_storage_cache():
 """Drop the cached _file_storage snapshot immediately."""
 global _STORAGE_CACHE
 with _STORAGE_LOCK: _STORAGE_CACHE=None
with connect() as _c:
 try: _c.execute('CREATE INDEX IF NOT EXISTS big_blobs_incomplete ON big_blobs(complete) WHERE complete IS NULL')
 except sqlite3.OperationalError: pass

def project_stats(project_id: str):
 """Size of a project: revisions kept and pruned, files and bytes in the latest revision, and bytes of all stored file versions its history uses."""
 with connect() as c:
  p=project(c,project_id); current=set(); every=set(); oldest=None; kept=0
  for rev,created,m in c.execute('SELECT revision,created,manifest FROM checkpoints WHERE project=? ORDER BY revision',(project_id,)):
   values=set(json.loads(m).values()); every|=values; kept+=1; oldest=created if oldest is None else oldest
   if rev==p['revision']: current=values
  return dict(project=project_id,revision=p['revision'],revisions=kept,pruned=c.execute('SELECT count(*) FROM pruned WHERE project=?',(project_id,)).fetchone()[0],
   files=len(_manifest(c,project_id,p['revision'])),bytes_current=_drop_blobs(c,current,False),bytes_history=_drop_blobs(c,every,False),oldest=oldest)
def health():
 """Cheap liveness check used by /healthz: can the database answer?"""
 with connect() as c: return c.execute('SELECT 1').fetchone()[0]==1
def _file_storage(c):
 """Bytes of file content the hub stores (1.12.0). file_bytes: every stored file version once (identical files are stored once), single-row and
 finished files stored in parts. file_bytes_latest / files_latest: the files of every project's latest revision (a file shared by several projects
 counts once). upload_bytes: parts of uploads not finished yet (removed by gc_blobs after 7 days)."""
 global _STORAGE_CACHE
 cacheable=not c.in_transaction
 if cacheable:
  dv=c.execute('PRAGMA data_version').fetchone()[0]
  key=(cache_token(),dv)
  with _STORAGE_LOCK:
   hit=_STORAGE_CACHE
   if hit is not None and hit[1]==key and time.monotonic()-hit[0]<_STORAGE_TTL: return dict(hit[2])
 use_sizes=_ensure_blob_sizes(c)
 one=lambda sql: c.execute(sql).fetchone()[0] or 0
 latest=set()
 for (m,) in c.execute('SELECT k.manifest FROM projects p CROSS JOIN checkpoints k ON k.project=p.id AND k.revision=p.revision'): latest.update(json.loads(m).values())
 sizes=_sizes(c,latest)
 legacy_join='b.device_id=p.device_id AND b.hash=p.hash' if _has_device_id(c,'big_blobs') and _has_device_id(c,'big_parts') else 'b.hash=p.hash'
 blob_bytes=one('SELECT sum(size) FROM blob_sizes') if use_sizes else one('SELECT sum(length(data)) FROM blobs')
 out=dict(file_bytes=blob_bytes+one('SELECT sum(size) FROM big_blobs WHERE complete IS NOT NULL'),
  file_bytes_latest=sum(sizes.values()),files_latest=len(sizes),
  upload_bytes=one('SELECT sum(length(data)) FROM big_upload_parts')+one(f'SELECT sum(length(p.data)) FROM big_blobs b CROSS JOIN big_parts p ON {legacy_join} WHERE b.complete IS NULL'))
 if cacheable and not c.in_transaction:
  key=(cache_token(),c.execute('PRAGMA data_version').fetchone()[0])
  with _STORAGE_LOCK: _STORAGE_CACHE=(time.monotonic(),key,dict(out))
 return out
def file_sizes(project_id: str,revision: int | None=None):
 """Size in bytes of every file in a project revision (default the latest), as {path: size}; parts_only lists files stored in parts, which
 read_file cannot return (download them instead). Feeds the portal file list and previews."""
 with connect() as c:
  p=project(c,project_id); rev=p['revision'] if revision is None else int(revision)
  manifest=_manifest(c,project_id,rev); sizes=_sizes(c,manifest.values())
  parts={h for (h,) in c.execute('SELECT hash FROM big_blobs WHERE complete IS NOT NULL')} & set(manifest.values()) if manifest else set()
  return dict(revision=rev,sizes={path:sizes.get(h) for path,h in manifest.items()},parts_only=sorted(path for path,h in manifest.items() if h in parts))
def hub_status(device_id=None,include_storage: bool=True):
 """State of the hub itself: database size, free disk space, how much is stored, device and task activity, and any warnings.
 When called for a restricted key or another person's key on a multi-user hub, hides hub-wide alerts and operational counts.
 Pass include_storage=False to omit _file_storage byte totals (fast path for dashboard tiles)."""
 size=0 if PG else sum(file_size(f) for f in (DB,DB.with_name(DB.name+'-wal'))); free=shutil.disk_usage(DATA).free; now=time.time()
 if device_id and device_id!='web':
  from hubstore.access import _readable
  with connect() as c: mine=_readable(c,device_id)
  if mine is not None: return dict(uptime=round(now-STARTED),projects=len(mine),alerts=[],warnings=[])
 with connect() as c:
  one=lambda sql,*a: c.execute(sql,a).fetchone()[0]
  if PG: size=one('SELECT pg_database_size(current_database())')   # the hub's whole PostgreSQL database
  blob_count=one('SELECT count(*) FROM blob_sizes') if _blob_sizes_ready(c) else one('SELECT count(*) FROM blobs')
  out=dict(db_bytes=size,free_bytes=free,uptime=round(now-STARTED),projects=one('SELECT count(*) FROM projects'),archived=one('SELECT count(*) FROM project_flags'),
   checkpoints=one('SELECT count(*) FROM checkpoints'),pruned=one('SELECT count(*) FROM pruned'),
   blobs=blob_count+one('SELECT count(*) FROM big_blobs WHERE complete IS NOT NULL'),  # files stored in parts count too (1.12.0)
   devices=one('SELECT count(*) FROM tokens'),devices_seen_24h=one('SELECT count(*) FROM tokens WHERE last_seen>?',now-86400),
   tasks_pending=one("SELECT count(*) FROM tasks WHERE status IN ('pending','running')"),tasks_failed_7d=len(failed_open(c,now)),
   handoffs_pending=one("SELECT count(*) FROM handoffs WHERE status='pending'"),skills=one('SELECT count(*) FROM skills'),memories=one('SELECT (SELECT count(*) FROM hub_memories)+(SELECT count(*) FROM memories)'))
  out['backup']=_backup_state(c); out['offsite']=offsite_summary(c)
  out['storage']=_ha.status(c if PG else None)   # 1.67.0: SQLite or PostgreSQL, and with a standby who is active and who waits
  if include_storage: out.update(_file_storage(c))
  from hubstore.hub_health import clients_late
  out['clients_late']=clients_late(c,now)   # 1.307.0: Checks counts an older client when What is wrong does
 out['alerts']=alerts(); out['warnings']=[a['text'] for a in out['alerts']]  # warnings: the same list as plain text, for older portals and clients
 out['background']=loop_problems()   # 1.228.0: background jobs whose last run failed; one that failed twice in a row warns here before it alerts
 out['warnings']+=[loop_words(p) for p in out['background'] if p['times']>1 and not p['alert']]
 return out
