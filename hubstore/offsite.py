"""Off-disk backup copies: the hub's verified backups (hubstore/backups.py) also go, encrypted, to places the owner picks, so one dead drive
cannot lose the hub and its backups together. Off by default; a new hub, or one whose owner never opens Status, Off-disk copies, copies nothing.

The owner picks up to four places (hubstore/offsite_targets.py: a folder on another disk, an S3-compatible bucket, or another computer that
fetches its copies), how often to copy (every `hours`, default 24) and how many copies each folder or bucket keeps (`keep`, default 7).
Each run takes the newest backup (making one first when the newest is older than `hours`), encrypts it once with the hub's key
(hubstore/offsite_crypt.py) and delivers it to every place. The key stays in the hub's database; the owner keeps it as the recovery key
(offsite_key, shown after a fresh sign-in), which opens a copy on any computer (deploy/restore_backup.py).

The restore drill proves a copy can be restored: it reads the newest copy back from the place, decrypts it, checks that the backup inside is
byte for byte what was sent and passes SQLite's integrity check. It runs after the first copy to each place, every `drill_days` after that
(default 30), and when the owner presses Run the drill. Failures and overdue copies are alerts like a failed backup.

Settings are one JSON value in meta('offsite'); copies are rows of offsite_copies; run, error and drill results are meta values. New table only,
so a rollback is safe.
"""
import hashlib, json, shutil, sqlite3, threading, time
from hubstore.backups import BACKUP_RE, _meta, _meta_set, backup_now, backups_list
from hubstore.backup_full import deep_check
from hubstore.atrest import recovery_key
from hubstore.db import connect
from hubstore.offsite_crypt import SUFFIX, decrypt_file, decrypt_stream, encrypt_file, key_id, new_key, recovery_text
from hubstore.offsite_targets import Waiting, check_target, deliver, delivered, fetch_newest, label, outbox_tidy, public, same_disk, same_place
from hubstore.settings import BACKUP_DIR, COPY_DIRS, DATA, STARTED

OFFSITE_DEFAULTS=dict(enabled=False,hours=24,keep=7,drill_days=30,targets=[])
OFFSITE_MAX_PLACES=4
WORK=DATA/'offsite-work'
_RUN=threading.Lock()

def _json_meta(c,key,default):
 try: value=json.loads(_meta(c,key)) if _meta(c,key) else default
 except ValueError: value=default
 return value if isinstance(value,type(default)) else default
def _offsite_settings(c):
 out=dict(OFFSITE_DEFAULTS); saved=_json_meta(c,'offsite',{})
 out.update({k:v for k,v in saved.items() if k in OFFSITE_DEFAULTS})
 out['targets']=[t for t in out['targets'] if isinstance(t,dict) and t.get('id')][:OFFSITE_MAX_PLACES]
 return out
def _copy_key(c,create=False): return recovery_key(c,create)   # also opens the data key for encrypted secrets and backups (hubstore/atrest.py)

def _bounded(name,value,low,high,whole=False):
 if isinstance(value,bool) or not isinstance(value,(int,float)) or not low<=value<=high or (whole and int(value)!=value): raise ValueError(f'{name} must be {"a whole number " if whole else ""}from {low} to {high}')
 return int(value) if whole else float(value)
def _targets(raw,old):
 if not isinstance(raw,list) or len(raw)>OFFSITE_MAX_PLACES: raise ValueError(f'Pick up to {OFFSITE_MAX_PLACES} places')
 out=[]; known={t['id']:t for t in old}
 for item in raw:
  t=check_target(item,known.get(str((item or {}).get('id') or '')) if isinstance(item,dict) else None)
  if any(same_place(t,o) for o in out): raise ValueError('The same place is listed twice')
  out.append(t)
 return out
def offsite_set(enabled=None,hours=None,keep=None,drill_days=None,targets=None,key_saved=None):
 """Admin (fresh sign-in): change off-disk copies. Only the values sent change. targets replaces the whole list: each {kind: folder, path} |
 {kind: bucket, endpoint, bucket, region, prefix, access_key, secret} | {kind: computer, device}; send a saved target's id to keep it (and its
 bucket secret, which is never shown again). key_saved: the owner wrote the recovery key down. Copies already made stay where they are."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); cfg=_offsite_settings(c); was=cfg['enabled']
  if hours is not None: cfg['hours']=_bounded('hours',hours,1,720)
  if keep is not None: cfg['keep']=_bounded('keep',keep,1,90,True)
  if drill_days is not None: cfg['drill_days']=_bounded('drill_days',drill_days,0,365,True)
  if targets is not None: cfg['targets']=_targets(targets,cfg['targets'])
  if enabled is not None:
   if not isinstance(enabled,bool): raise ValueError('enabled must be true or false')
   cfg['enabled']=enabled
  if cfg['enabled'] and not cfg['targets']: raise ValueError('Add a place for the copies before turning them on')
  if key_saved is not None: _meta_set(c,'offsite_key_saved',time.time() if key_saved else '')
  if cfg['enabled'] and not was: _meta_set(c,'offsite_on',time.time()); _copy_key(c,create=True)
  ids={t['id'] for t in cfg['targets']}   # a removed place: forget its records (what was put there stays there)
  for row in c.execute('SELECT DISTINCT target FROM offsite_copies').fetchall():
   if row[0] not in ids: c.execute('DELETE FROM offsite_copies WHERE target=?',(row[0],))
  for row in c.execute("SELECT key FROM meta WHERE key LIKE 'offsite_err:%' OR key LIKE 'offsite_drill:%' OR key LIKE 'offsite_held:%'").fetchall():
   if row[0].split(':',1)[1] not in ids: c.execute('DELETE FROM meta WHERE key=?',(row[0],))
  _meta_set(c,'offsite',json.dumps(cfg))
 outbox_tidy()
 return offsite_get()
def offsite_key():
 """Admin (fresh sign-in): the recovery key that opens every off-disk copy. Made now if the hub has none yet. Keep it somewhere other than
 this server: without it no copy can be opened."""
 with connect() as c: key=_copy_key(c,create=True); saved=bool(_meta(c,'offsite_key_saved'))
 return dict(recovery_key=recovery_text(key),key_id=key_id(key).hex()[:8],saved=saved)

def _target_view(c,t):
 out=public(t); out['label']=label(c,t)
 newest=c.execute('SELECT name,bytes,made,received FROM offsite_copies WHERE target=? ORDER BY name DESC LIMIT 1',(t['id'],)).fetchone()
 out['newest']=dict(newest) if newest else None
 out['copies']=c.execute('SELECT count(*) FROM offsite_copies WHERE target=?',(t['id'],)).fetchone()[0]
 out['error']=_meta(c,'offsite_err:'+t['id']); out['drill']=_json_meta(c,'offsite_drill:'+t['id'],{}) or None
 if t['kind']=='folder': out['same_disk']=same_disk(t)
 if t['kind']=='computer':
  got=c.execute('SELECT name,received FROM offsite_copies WHERE target=? AND received IS NOT NULL ORDER BY name DESC LIMIT 1',(t['id'],)).fetchone()
  out['fetched']=dict(got) if got else None
  out['held']=_json_meta(c,'offsite_held:'+t['id'],{}) or None   # 1.104.0: what the computer reports it keeps (aihub.py backups pull or check)
 return out
def offsite_get():
 """Admin: off-disk copy settings and how each place is doing (newest copy, last error, last restore drill). Bucket secrets and the key are never
 returned. folders: the folders the server offers (AI_BACKUP_COPY_DIRS)."""
 with connect() as c:
  cfg=_offsite_settings(c); run=_json_meta(c,'offsite_run',{})
  cfg['targets']=[_target_view(c,t) for t in cfg['targets']]
  cfg.update(folders=[str(p) for p in COPY_DIRS],key_made=bool(_meta(c,'offsite_key')),key_saved=bool(_meta(c,'offsite_key_saved')),
   last_attempt=run.get('attempt',0),last_ok=run.get('ok',0),last_error=run.get('error',''),running=_RUN.locked())
 return cfg
def offsite_summary(c):
 """For hub_status: on or off, the last good copy and the last error."""
 cfg=_offsite_settings(c); run=_json_meta(c,'offsite_run',{})
 return dict(enabled=cfg['enabled'],places=len(cfg['targets']),last_ok=run.get('ok',0),last_error=run.get('error',''),key_saved=bool(_meta(c,'offsite_key_saved')))

def _fresh_backup(hours,now):
 kept=backups_list()
 if not kept or now-kept[0]['created']>hours*3600: return BACKUP_DIR/backup_now()['name']
 return BACKUP_DIR/kept[0]['name']
def _copy_name(source): return source.name if source.name.endswith(SUFFIX) else source.name+SUFFIX
def _encrypt(source,key,now):
 size=source.stat().st_size
 if shutil.disk_usage(DATA).free<2*size: raise OSError('not enough free disk space to encrypt a copy')
 WORK.mkdir(parents=True,exist_ok=True); name=_copy_name(source); path=WORK/name
 if source.name.endswith(SUFFIX):   # 1.102.0: the backup is already encrypted with the recovery key (hubstore/atrest.py): check it opens, send it as it is
  shutil.copyfile(source,path)
  with open(path,'rb') as f: plain=decrypt_stream(f,None,key)
  return dict(path=path,name=name,bytes=path.stat().st_size,sha256=_sha(path),plain=plain,made=now)
 plain,sealed=encrypt_file(source,path,key)
 return dict(path=path,name=name,bytes=path.stat().st_size,sha256=sealed,plain=plain,made=now)
def _deliver_all(cfg,source,key,now):
 """Encrypt once and deliver to every place that does not have this backup yet. Returns {target id: error}."""
 need=[t for t in cfg['targets'] if not delivered(t,_copy_name(source))]
 if not need: return {}
 copy=_encrypt(source,key,now); errors={}
 try:
  for t in need:
   try: deliver(t,copy,cfg['keep'])
   except (OSError,ValueError,sqlite3.Error) as e: errors[t['id']]=(str(e) or type(e).__name__)[:300]
 finally:
  if copy['path'].exists(): copy['path'].unlink()
 return errors
def _tidy_work():
 if WORK.is_dir():
  for f in WORK.iterdir(): f.unlink()
def _run(now,drill_all=False):
 with connect() as c: cfg=_offsite_settings(c); key=_copy_key(c,create=True)
 _tidy_work(); errors={}
 try:
  source=_fresh_backup(cfg['hours'],now)
  if not BACKUP_RE.fullmatch(source.name): raise ValueError('no backup to copy')
  errors=_deliver_all(cfg,source,key,now)
 except (OSError,ValueError,sqlite3.Error) as e: errors={'':(str(e) or type(e).__name__)[:300]}
 with connect() as c:
  for t in cfg['targets']: _meta_set(c,'offsite_err:'+t['id'],errors.get(t['id'],''))
  names={t['id']:label(c,t) for t in cfg['targets']}
 for t in cfg['targets']:
  if t['id'] not in errors and (drill_all or _drill_due(t,cfg['drill_days'],now)): _drill(t,now)
 text='; '.join((names[k]+': ' if k in names else '')+v for k,v in errors.items())
 with connect() as c:
  run=_json_meta(c,'offsite_run',{}); run.update(attempt=now,error=text)
  if not errors: run['ok']=now
  _meta_set(c,'offsite_run',json.dumps(run))
 return dict(copied=not errors,error=text)
def offsite_run(now=None,drill_all=False,force=False):
 """Make the off-disk copies now (the schedule calls this; so does Copy now, with force, which works before copies are turned on, to try a
 place). Returns {copied, error}, or {running: true} when a run is already going, or {skipped: ...} when copies are off."""
 with connect() as c: cfg=_offsite_settings(c)
 if not cfg['targets'] or not (cfg['enabled'] or force): return dict(skipped='Off-disk copies are off')
 if not _RUN.acquire(blocking=False): return dict(running=True)
 try: return _run(time.time() if now is None else now,drill_all)
 finally: _RUN.release()
def offsite_due(now=None):
 """Background: copies are on and the last run is `hours` old (an hour, after a run that failed)."""
 now=time.time() if now is None else now
 with connect() as c: cfg=_offsite_settings(c); run=_json_meta(c,'offsite_run',{})
 if not cfg['enabled'] or not cfg['targets']: return False
 wait=cfg['hours']*3600 if not run.get('error') else min(cfg['hours'],1)*3600
 return now-run.get('attempt',0)>=wait
def offsite_copy_now(wait: bool=False):
 """Admin: copy now (a fresh backup first when the newest is older than `hours`), then run the drill at every place. Works before copies are
 turned on, to try a place. In the background unless wait is true: the portal shows the result in offsite_get."""
 with connect() as c: cfg=_offsite_settings(c)
 if not cfg['targets']: raise ValueError('Add a place for the copies first')
 if wait: return offsite_run(drill_all=True,force=True)
 if _RUN.locked(): return dict(running=True)
 threading.Thread(target=offsite_run,kwargs=dict(drill_all=True,force=True),daemon=True,name='aihub-offsite').start()
 return dict(started=True)

def _drill_due(t,days,now):
 with connect() as c: last=_json_meta(c,'offsite_drill:'+t['id'],{})
 return not last.get('ok') or (days>0 and now-last.get('at',0)>days*86400)
def _drill(t,now):
 """The restore drill at one place: fetch the newest copy back, decrypt it, compare it with what was sent, and open it."""
 result=dict(at=now,ok=False,name='',error='')
 WORK.mkdir(parents=True,exist_ok=True); fetched=None; out=WORK/('drill-'+str(int(now*1000))+'.sqlite3')
 try:
  with connect() as c: key=_copy_key(c)
  if not key: raise ValueError('the hub has no key for its copies')
  fetched,row=fetch_newest(t,WORK); result['name']=fetched.name
  if row and _sha(fetched)!=row['sha256']: raise ValueError('the copy that came back is not the one that was sent')
  plain=decrypt_file(fetched,out,key)
  if row and plain!=row['plain']: raise ValueError('the backup inside the copy is not the one that was sent')
  result['check']=deep_check(out); result['ok']=True   # 1.104.0: the full restore test (hubstore/backup_full.py), not only the integrity check
 except Waiting as e: result.update(error=str(e),waiting=True)
 except (OSError,ValueError,sqlite3.Error) as e: result['error']=(str(e) or type(e).__name__)[:300]
 finally:
  for f in (out,fetched if fetched and fetched.parent==WORK else None):
   if f and f.exists(): f.unlink()
 with connect() as c: _meta_set(c,'offsite_drill:'+t['id'],json.dumps(result))
 return result
def _sha(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for block in iter(lambda:f.read(1<<20),b''): h.update(block)
 return h.hexdigest()
def offsite_drill(target: str='',wait: bool=False):
 """Admin: run the restore drill now at one place (its id) or at all of them. In the background unless wait is true."""
 with connect() as c: cfg=_offsite_settings(c)
 targets=[t for t in cfg['targets'] if not target or t['id']==target]
 if not targets: raise ValueError('No such place')
 def run():
  if not _RUN.acquire(blocking=False): return dict(running=True)   # a copy or another drill is using the work folder
  try: return {t['id']:_drill(t,time.time()) for t in targets}
  finally: _RUN.release()
 if wait: return run()
 if _RUN.locked(): return dict(running=True)
 threading.Thread(target=run,daemon=True,name='aihub-offsite-drill').start()
 return dict(started=True)

def offsite_alerts(c,now):
 """For alerts(): (id, level, text) for each off-disk copy problem. Nothing while copies are off."""
 cfg=_offsite_settings(c)
 if not cfg['enabled']: return []
 out=[]; run=_json_meta(c,'offsite_run',{}); hours=cfg['hours']
 if run.get('error') and run.get('attempt',0)>=run.get('ok',0): out.append(('offsite-failed','error','The last off-disk backup copy failed: '+run['error']))
 else:
  since=max(run.get('ok',0),float(_meta(c,'offsite_on','0') or 0),STARTED)
  if now-since>2*hours*3600+3600: out.append(('offsite-stale','warn',f'No off-disk backup copy has succeeded for {round((now-since)/3600)} hours'))
 for t in cfg['targets']:
  drill=_json_meta(c,'offsite_drill:'+t['id'],{})
  if drill and not drill.get('ok') and not drill.get('waiting'): out.append(('offsite-drill:'+t['id'],'error',f"The restore drill failed at {label(c,t)}: {drill.get('error','')}"))
  if t['kind']=='folder' and same_disk(t): out.append(('offsite-same-disk:'+t['id'],'warn',f"Off-disk copies go to {label(c,t)}, which is on the hub's own disk (is the other disk mounted?)"))
  if t['kind']=='computer':
   r=c.execute('SELECT made,received FROM offsite_copies WHERE target=? ORDER BY name DESC LIMIT 1',(t['id'],)).fetchone()
   if r and not r['received'] and now-r['made']>2*hours*3600+3600:
    out.append(('offsite-fetch:'+t['id'],'warn',f"The {label(c,t)} has not fetched its off-disk backup copy for {round((now-r['made'])/3600)} hours (aihub.py backups pull)"))
   held=_json_meta(c,'offsite_held:'+t['id'],{})
   if held.get('damaged'): out.append(('offsite-held:'+t['id'],'error',f"The {label(c,t)} reports {len(held['damaged'])} off-disk backup copy file(s) that no longer match what arrived (newest {held['damaged'][-1]}): its disk may be failing, and those copies cannot be trusted for a restore"))
 if not _meta(c,'offsite_key_saved'): out.append(('offsite-key','warn','Write down the recovery key for off-disk copies (Settings, Data, Off-disk copies): without it no copy can be opened'))
 return out
