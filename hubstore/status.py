"""Health, disk use and hub status figures for the portal and health checks."""
import json, shutil, time
from hubstore.alerts import alerts
from hubstore.backups import _backup_state
from hubstore.offsite import offsite_summary
from hubstore.blobs import _drop_blobs, _sizes
from hubstore.db import connect
from hubstore.formats import file_size
from hubstore.lookups import _manifest, project
from hubstore.settings import DATA, DB, STARTED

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
 one=lambda sql: c.execute(sql).fetchone()[0] or 0
 latest=set()
 for (m,) in c.execute('SELECT k.manifest FROM projects p JOIN checkpoints k ON k.project=p.id AND k.revision=p.revision'): latest.update(json.loads(m).values())
 sizes=_sizes(c,latest)
 return dict(file_bytes=one('SELECT sum(length(data)) FROM blobs')+one('SELECT sum(size) FROM big_blobs WHERE complete IS NOT NULL'),
  file_bytes_latest=sum(sizes.values()),files_latest=len(sizes),
  upload_bytes=one('SELECT sum(length(p.data)) FROM big_parts p JOIN big_blobs b ON b.hash=p.hash WHERE b.complete IS NULL'))
def file_sizes(project_id: str,revision: int | None=None):
 """Size in bytes of every file in a project revision (default the latest), as {path: size}; parts_only lists files stored in parts, which
 read_file cannot return (download them instead). Feeds the portal file list and previews."""
 with connect() as c:
  p=project(c,project_id); rev=p['revision'] if revision is None else int(revision)
  manifest=_manifest(c,project_id,rev); sizes=_sizes(c,manifest.values())
  parts={h for (h,) in c.execute('SELECT hash FROM big_blobs WHERE complete IS NOT NULL')} & set(manifest.values()) if manifest else set()
  return dict(revision=rev,sizes={path:sizes.get(h) for path,h in manifest.items()},parts_only=sorted(path for path,h in manifest.items() if h in parts))
def hub_status():
 """State of the hub itself: database size, free disk space, how much is stored, device and task activity, and any warnings."""
 size=sum(file_size(f) for f in (DB,DB.with_name(DB.name+'-wal'))); free=shutil.disk_usage(DATA).free; now=time.time()
 with connect() as c:
  one=lambda sql,*a: c.execute(sql,a).fetchone()[0]
  out=dict(db_bytes=size,free_bytes=free,uptime=round(now-STARTED),projects=one('SELECT count(*) FROM projects'),archived=one('SELECT count(*) FROM project_flags'),
   checkpoints=one('SELECT count(*) FROM checkpoints'),pruned=one('SELECT count(*) FROM pruned'),
   blobs=one('SELECT count(*) FROM blobs')+one('SELECT count(*) FROM big_blobs WHERE complete IS NOT NULL'),  # files stored in parts count too (1.12.0)
   devices=one('SELECT count(*) FROM tokens'),devices_seen_24h=one('SELECT count(*) FROM tokens WHERE last_seen>?',now-86400),
   tasks_pending=one("SELECT count(*) FROM tasks WHERE status IN ('pending','running')"),tasks_failed_7d=one("SELECT count(*) FROM tasks WHERE status='failed' AND finished>?",now-7*86400),
   handoffs_pending=one("SELECT count(*) FROM handoffs WHERE status='pending'"),skills=one('SELECT count(*) FROM skills'),memories=one('SELECT (SELECT count(*) FROM hub_memories)+(SELECT count(*) FROM memories)'))
  out['backup']=_backup_state(c); out['offsite']=offsite_summary(c)
  out.update(_file_storage(c))
 out['alerts']=alerts(); out['warnings']=[a['text'] for a in out['alerts']]  # warnings: the same list as plain text, for older portals and clients
 return out
