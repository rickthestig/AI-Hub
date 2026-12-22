"""The places an off-disk backup copy can go (hubstore/offsite.py runs them): a folder on another disk, a storage bucket, or another computer.

folder    a folder the server's environment offers (AI_BACKUP_COPY_DIRS), such as a second disk mounted into the container. The copy is written
          beside the others and the oldest beyond `keep` are deleted; only files named like a copy (hub-YYYYmmdd-HHMMSS.sqlite3.aihb) are touched.
bucket    an S3-compatible bucket (hubstore/offsite_bucket.py). Only objects this hub uploaded (rows of offsite_copies) are ever deleted.
computer  one of the owner's computers, by its key. The hub keeps the newest copy in an outbox (<data>/offsite-outbox) and that computer's
          client fetches it (aihub.py backups pull) and reports its SHA-256, which must match. The client keeps its own number of copies.

Every copy is recorded in offsite_copies, with the SHA-256 of the encrypted file and of the backup inside it, for the restore drill.
New table only, so a rollback is safe.
"""
import json, os, re, secrets, shutil, threading
from pathlib import Path
from hubstore.db import connect
from hubstore.lookups import _key_person, _label, _multi_user, _restricted
from hubstore.offsite_bucket import Bucket, check_endpoint, check_prefix
from hubstore.offsite_crypt import SUFFIX
from hubstore.partials import partial_file, partials_sweep
from hubstore.settings import COPY_DIRS, DATA

COPY_RE=re.compile(r'hub-\d{8}-\d{6}\.sqlite3'+re.escape(SUFFIX))
TARGET_KINDS=('folder','bucket','computer')
class Waiting(ValueError): pass   # a computer has not fetched a copy yet: nothing to drill, and nothing wrong
OUTBOX=DATA/'offsite-outbox'
OUTBOX_LOCK=threading.RLock()
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS offsite_copies(target TEXT NOT NULL,name TEXT NOT NULL,bytes INTEGER NOT NULL,sha256 TEXT NOT NULL,plain TEXT NOT NULL,made REAL NOT NULL,received REAL,PRIMARY KEY(target,name))')

def _inside(path,root):
 try: path.resolve().relative_to(root.resolve()); return True
 except (ValueError,OSError): return False
def _folder(t):
 """A folder target's path, checked against what the environment offers now (the list can change between restarts)."""
 path=Path(t['path'])
 if not any(_inside(path,root) for root in COPY_DIRS): raise ValueError(f'the folder {path} is no longer offered (AI_BACKUP_COPY_DIRS)')
 if not path.is_dir(): raise ValueError(f'the folder {path} is missing (is the disk mounted?)')
 return path
def same_disk(t):
 """True when a folder target sits on the hub's own disk (often: the other disk is not mounted), so one dead drive would lose both."""
 try: return os.stat(t['path']).st_dev==os.stat(DATA).st_dev
 except (OSError,KeyError): return False
def bucket(t): return Bucket(t['endpoint'],t['bucket'],t['region'],t['access_key'],_open_secret(t),t.get('prefix',''))
def _open_secret(t):
 """A bucket's secret: sealed in the settings since 1.99.0 (hubstore/sealed.py, bound to the target), plain when an older hub saved it."""
 from hubstore.sealed import SEAL_PREFIX, SealError, unseal
 v=t.get('secret','') or ''
 if not v.startswith(SEAL_PREFIX): return v
 try: return unseal(v,'offsite-bucket:'+t['id'])
 except SealError: raise ValueError('the hub can no longer open this bucket\'s secret (its web token was replaced): enter it again') from None

def check_target(raw,old):
 """One target as the owner sent it, checked; `old` is the saved target with the same id (its secret is kept when none is sent)."""
 if not isinstance(raw,dict) or raw.get('kind') not in TARGET_KINDS: raise ValueError('Each place needs a kind: folder, bucket or computer')
 kind=raw['kind']; t=dict(id=str(raw.get('id') or '') if (old or {}).get('kind')==kind else '',kind=kind)
 if not re.fullmatch(r't[0-9a-f]{6}',t['id']): t['id']='t'+secrets.token_hex(3)
 if kind=='folder':
  path=str(raw.get('path') or '').strip()
  if not path or not os.path.isabs(path): raise ValueError('Pick one of the folders the server offers')
  if not any(_inside(Path(path),root) for root in COPY_DIRS): raise ValueError('That folder is not offered: whoever runs the server lists folders in AI_BACKUP_COPY_DIRS')
  if _inside(Path(path),DATA): raise ValueError("That folder is inside the hub's own data folder")
  t['path']=str(Path(path))
 elif kind=='bucket':
  t.update(endpoint=check_endpoint(raw.get('endpoint','')),bucket=str(raw.get('bucket') or '').strip(),region=str(raw.get('region') or 'auto').strip().lower(),
   prefix=check_prefix(raw.get('prefix','aihub/')),access_key=str(raw.get('access_key') or '').strip())
  given=str(raw.get('secret') or '')
  t['secret']=given or ((old or {}).get('secret','') if old and old.get('access_key')==t['access_key'] and old.get('id')==t['id'] else '')
  if len(t['access_key'])>128 or len(given)>256: raise ValueError('That access key or secret is too long')
  bucket(t)   # every field checked the way it will be used
  if given:
   from hubstore.sealed import seal
   t['secret']=seal(given,'offsite-bucket:'+t['id'])   # 1.99.0: never stored plain
 else:
  t['device']=str(raw.get('device') or '').strip()
  with connect() as c:
   if not c.execute('SELECT 1 FROM tokens WHERE id=?',(t['device'],)).fetchone() or t['device'].startswith('oc_'): raise ValueError('Pick one of your computers (a device key)')
   if _restricted(c,t['device']): raise ValueError('That key is limited to some projects, so it may not hold copies of the whole hub')
   if _multi_user(c) and _key_person(c,t['device']): raise ValueError("On a hub for more than one person, copies of the whole hub go only to the owner's own computers")
 return t
def same_place(a,b):
 keys={'folder':('path',),'bucket':('endpoint','bucket','prefix'),'computer':('device',)}[a['kind']]
 return a['kind']==b['kind'] and all(a.get(k)==b.get(k) for k in keys)
def label(c,t):
 if t['kind']=='folder': return 'folder '+t['path']
 if t['kind']=='bucket': return f"bucket {t['bucket']} at {t['endpoint'].split('://')[1]}"
 return 'computer '+_label(c,t['device'])
def public(t):
 """A target as the portal sees it: the bucket secret never leaves the hub."""
 out={k:v for k,v in t.items() if k!='secret'}
 if t['kind']=='bucket': out['secret_set']=bool(t.get('secret'))
 return out

def _copy_row(c,t,copy):
 c.execute('INSERT OR REPLACE INTO offsite_copies(target,name,bytes,sha256,plain,made,received) VALUES(?,?,?,?,?,?,NULL)',(t['id'],copy['name'],copy['bytes'],copy['sha256'],copy['plain'],copy['made']))
def delivered(t,name):
 with connect() as c: return bool(c.execute('SELECT 1 FROM offsite_copies WHERE target=? AND name=?',(t['id'],name)).fetchone())
def deliver(t,copy,keep):
 """Put the encrypted copy (copy: path, name, bytes, sha256, plain, made) at the target, record it, and drop the oldest beyond `keep`."""
 if t['kind']=='folder':
  folder=_folder(t); partials_sweep(folder)   # 1.228.0
  with partial_file(folder,share=True) as tmp:
   shutil.copyfile(copy['path'],tmp)
   with open(tmp,'rb') as f: os.fsync(f.fileno())
   if tmp.stat().st_size!=copy['bytes']: raise ValueError('the copy in the folder came out the wrong size')
   os.replace(tmp,folder/copy['name'])
 elif t['kind']=='bucket': bucket(t).put_file(copy['name'],copy['path'],copy['sha256'],copy['bytes'])
 else:
  with OUTBOX_LOCK:   # outbox_tidy (also run when a computer reports a fetch) must not delete a copy before its row exists
   OUTBOX.mkdir(parents=True,exist_ok=True); dst=OUTBOX/copy['name']
   if not dst.exists():
    partials_sweep(OUTBOX)
    with partial_file(OUTBOX) as tmp: shutil.copyfile(copy['path'],tmp); os.replace(tmp,dst)
   with connect() as c: _copy_row(c,t,copy)
  return prune(t,keep)
 with connect() as c: _copy_row(c,t,copy)
 prune(t,keep)
def prune(t,keep):
 """Drop what is beyond keep: files named like a copy in a folder, this hub's own objects in a bucket. For a computer the hub keeps the
 newest copy and the newest one it fetched; the computer keeps its own number."""
 with connect() as c: rows=[dict(r) for r in c.execute('SELECT * FROM offsite_copies WHERE target=? ORDER BY name DESC',(t['id'],))]
 if t['kind']=='computer':
  got=next((r['name'] for r in rows if r['received']),None)
  drop=[r for r in rows[1:] if r['name']!=got]
 else: drop=rows[keep:]
 if t['kind']=='folder':
  folder=_folder(t)
  for old in sorted((f.name for f in folder.iterdir() if COPY_RE.fullmatch(f.name)),reverse=True)[keep:]: (folder/old).unlink()
 elif t['kind']=='bucket':
  b=bucket(t)
  for r in drop: b.delete(r['name'])
 with connect() as c: c.executemany('DELETE FROM offsite_copies WHERE target=? AND name=?',[(t['id'],r['name']) for r in drop])
 outbox_tidy()
def computer_ids(c):
 """The ids of the saved computer targets (read from the settings, so a removed computer's copies leave the outbox)."""
 r=c.execute("SELECT value FROM meta WHERE key='offsite'").fetchone()
 try: targets=json.loads(r[0]).get('targets',[]) if r else []
 except (ValueError,AttributeError): targets=[]
 return [t['id'] for t in targets if isinstance(t,dict) and t.get('kind')=='computer' and isinstance(t.get('id'),str)]
def outbox_tidy():
 """Delete outbox files that no computer target still needs."""
 if not OUTBOX.is_dir(): return
 with OUTBOX_LOCK:
  with connect() as c:
   ids=computer_ids(c)
   wanted={r[0] for r in c.execute(f"SELECT name FROM offsite_copies WHERE target IN ({','.join('?'*len(ids))})",ids)} if ids else set()
  for f in OUTBOX.iterdir():
   if f.name not in wanted: f.unlink()

def fetch_newest(t,work):
 """For the restore drill: the newest copy at the target as a local file, and its record (None when the hub has none, as for a folder
 another hub also writes to). Raises ValueError when there is nothing to check yet."""
 with connect() as c:
  rows=[dict(r) for r in c.execute('SELECT * FROM offsite_copies WHERE target=? ORDER BY name DESC',(t['id'],))]
 if t['kind']=='folder':
  folder=_folder(t); names=sorted((f.name for f in folder.iterdir() if COPY_RE.fullmatch(f.name)),reverse=True)
  if not names: raise ValueError('there is no copy in the folder yet')
  return folder/names[0],next((r for r in rows if r['name']==names[0]),None)
 if t['kind']=='bucket':
  if not rows: raise ValueError('there is no copy in the bucket yet')
  dst=work/('drill-'+secrets.token_hex(4)+SUFFIX); bucket(t).get_file(rows[0]['name'],dst)
  return dst,rows[0]
 got=next((r for r in rows if r['received']),None)
 if not got: raise Waiting('waiting for the computer to fetch its first copy')
 if not (OUTBOX/got['name']).is_file(): raise ValueError('the copy the computer fetched is no longer in the outbox')
 return OUTBOX/got['name'],got
