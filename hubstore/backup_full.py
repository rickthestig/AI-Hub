"""Full backups (hub 1.104.0, docs/full-backups.md): every scheduled backup is a whole hub, labelled, and tested by a real restore check.

A backup (hubstore/backups.py) is already one SQLite file that holds every project, revision and stored file, the people, keys, skills and
memories. This module adds what makes it a full backup that someone can trust and start a hub from:

- The label. Each copy carries a meta row `backup_label` (JSON, format 1): the hub version that made it, when, the storage it came from,
  counts (projects, revisions, stored files and their bytes, files stored in parts, people, keys, skills, memories), whether it is
  encrypted and by which recovery key (its 8-byte id, never the key), and whether it carries the sealed-secrets key. The same label is kept
  in the live database (table backup_info) for each backup kept, so the portal can show it without opening an encrypted file.
- Carried secrets (owner's choice, off by default). The secrets the hub keeps for other services are sealed with a key derived from the web
  token (hubstore/sealed.py), which is never in the database, so a backup alone cannot open them on a new hub. With carry_secrets on, an
  encrypted backup also carries that derived key (never the web token), wrapped with the recovery key (row `backup_carry`), so whoever holds
  the backup and the recovery key can reopen them (open_carry). A plain backup never carries it.
- The full restore test (deep_check). Beyond SQLite's integrity check, every file of each project's newest revision must be present, the
  counts must match the label, and a sample of stored files is read back and hashed against its SHA-256. backup_test runs it on a kept
  backup (decrypting an encrypted one into a work folder first), on a schedule (every test_days, default 7) and when the owner presses
  Test now; the off-disk restore drill (hubstore/offsite.py) uses it too. A failed test is an alert.

Settings: meta('backup_full') = {test_days, carry_secrets}. New table only (backup_info), so a rollback is safe."""
import base64, hashlib, json, os, re, secrets, shutil, sqlite3, threading, time
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from hubstore.atrest import AtRestLocked, recovery_key
from hubstore.backups import BACKUP_RE, _meta, _meta_set, backups_list
from hubstore.backup_check import CARRY_ROW, LABEL_FORMAT, LABEL_ROW, _backup_counts, deep_check
from hubstore.db import PG, connect
from hubstore.offsite_crypt import SUFFIX, decrypt_file, key_id
from hubstore.settings import BACKUP_DIR, DATA

CARRY_AAD=b'aihub-backup-carry-v1'
FULL_DEFAULTS=dict(test_days=7,carry_secrets=False)
TEST_WORK=DATA/'backup-test'
_TEST_LOCK=threading.Lock()
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS backup_info(name TEXT PRIMARY KEY,created REAL NOT NULL,info TEXT NOT NULL)')

def _bf_version():
 if os.environ.get('AI_HUB_VERSION'): return os.environ['AI_HUB_VERSION'][:40]
 try: m=re.search(r"^VERSION='([^']+)'",(Path(__file__).resolve().parents[1]/'server.py').read_text(encoding='utf-8'),re.M)
 except OSError: m=None
 return m.group(1) if m else ''
def _bf_json(c,key,default):
 try: value=json.loads(_meta(c,key)) if _meta(c,key) else default
 except ValueError: value=default
 return value if isinstance(value,type(default)) else default
def _full_settings(c):
 out=dict(FULL_DEFAULTS); saved=_bf_json(c,'backup_full',{})
 out.update({k:v for k,v in saved.items() if k in FULL_DEFAULTS and type(v)==type(FULL_DEFAULTS[k])})
 return out

# ---- the label --------------------------------------------------------------------------------------------------------------------------
def stamp_backup(path,key,now):
 """backups.backup_now: write the label (and, when the owner chose it and the copy is to be encrypted, the carried secrets key) into the
 fresh copy at `path` before it is checked and encrypted. `key` is the recovery key it will be encrypted with, or None. Returns the label."""
 with connect() as live: carry=bool(key) and _full_settings(live)['carry_secrets']
 wrapped=''
 if carry:
  from hubstore.sealed import SealError, _seal_key
  try:
   nonce=secrets.token_bytes(12)
   wrapped=base64.urlsafe_b64encode(nonce+AESGCM(key).encrypt(nonce,_seal_key(),CARRY_AAD)).decode('ascii')
  except SealError: carry=False   # the hub cannot read its web token: nothing to carry
 c=sqlite3.connect(path)
 try:
  label=dict(format=LABEL_FORMAT,kind='full',hub=_bf_version(),created=now,storage='postgresql' if PG else 'sqlite',counts=_backup_counts(c),
   encrypted=bool(key),key_id=key_id(key).hex()[:16] if key else '',secrets='carried' if carry else 'enter again')
  c.execute('DELETE FROM meta WHERE key IN (?,?)',(LABEL_ROW,CARRY_ROW))   # a hub restored from a backup may still hold the old rows
  c.execute('INSERT INTO meta(key,value) VALUES(?,?)',(LABEL_ROW,json.dumps(label,sort_keys=True)))
  if carry: c.execute('INSERT INTO meta(key,value) VALUES(?,?)',(CARRY_ROW,wrapped))
  c.commit()
 finally: c.close()
 return label
def record_backup(name,label):
 """backups.backup_now: keep the label of a kept backup in the live database, and forget the labels of backups no longer kept."""
 kept={b['name'] for b in backups_list()}
 with connect() as c:
  c.execute('INSERT INTO backup_info(name,created,info) VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET created=excluded.created,info=excluded.info',(name,label.get('created',time.time()),json.dumps(label)))
  for r in c.execute('SELECT name FROM backup_info').fetchall():
   if r[0] not in kept: c.execute('DELETE FROM backup_info WHERE name=?',(r[0],))
def open_carry(path,key):
 """The sealed-secrets key a backup carries (32 bytes), opened with the recovery key, or None when it carries none. For a new hub started
 from a backup: values sealed by the old hub open with this key. `path` is the plain (decrypted) backup."""
 c=sqlite3.connect(Path(path).as_uri()+'?mode=ro&immutable=1',uri=True)
 try: r=c.execute('SELECT value FROM meta WHERE key=?',(CARRY_ROW,)).fetchone()
 finally: c.close()
 if not r: return None
 raw=base64.urlsafe_b64decode(r[0].encode('ascii'))
 try: return AESGCM(key).decrypt(raw[:12],raw[12:],CARRY_AAD)
 except Exception: raise ValueError('This recovery key does not open the secrets this backup carries') from None

# ---- the full restore test --------------------------------------------------------------------------------------------------------------
def _bf_pick(name):
 kept=backups_list()
 if not kept: raise ValueError('There is no backup to test yet')
 if not name: return BACKUP_DIR/kept[0]['name']
 if not BACKUP_RE.fullmatch(str(name)) or name not in {b['name'] for b in kept}: raise ValueError('No such backup')
 return BACKUP_DIR/name
def _test_tidy():
 if TEST_WORK.is_dir():
  for f in TEST_WORK.iterdir():
   if f.is_file(): f.unlink()
def _bf_test(source,now):
 result=dict(at=now,ok=False,name=source.name,error='')
 out=None
 try:
  if source.name.endswith(SUFFIX):
   try:
    with connect() as c: key=recovery_key(c)
   except AtRestLocked: key=None
   if not key: raise ValueError('the hub has no recovery key to open its encrypted backups')
   if shutil.disk_usage(DATA).free<2*source.stat().st_size: raise OSError('not enough free disk space to open the backup for its test')
   TEST_WORK.mkdir(parents=True,exist_ok=True); out=TEST_WORK/('test-'+secrets.token_hex(4)+'.sqlite3')
   decrypt_file(source,out,key); plain=out
  else: plain=source
  result.update(deep_check(plain)); result['ok']=True
 except (OSError,ValueError,sqlite3.Error) as e: result['error']=(str(e) or type(e).__name__)[:300]
 finally:
  if out and out.exists(): out.unlink()
 result['seconds']=round(time.time()-now,1)
 with connect() as c: _meta_set(c,'backup_test',json.dumps(result))
 return result
def backup_test(name: str='',wait: bool=False):
 """Admin: the full restore test of a kept backup (the newest when no name is given): it is opened (decrypted first when encrypted), checked
 file by file against each project's newest revision and against its label, and a sample of files is hashed. In the background unless wait
 is true: backup_full_get shows the result."""
 source=_bf_pick(name)
 def run():
  if not _TEST_LOCK.acquire(blocking=False): return dict(running=True)
  try: _test_tidy(); return _bf_test(source,time.time())
  finally: _TEST_LOCK.release()
 if wait: return run()
 if _TEST_LOCK.locked(): return dict(running=True)
 threading.Thread(target=run,daemon=True,name='aihub-backup-test').start()
 return dict(started=True)
def backup_test_tick(now=None):
 """Background: the scheduled full restore test, every test_days (0: never), once there is a backup."""
 now=time.time() if now is None else now
 with connect() as c: days=_full_settings(c)['test_days']; last=_bf_json(c,'backup_test',{})
 if days<=0 or not backups_list() or _TEST_LOCK.locked(): return False
 if now-last.get('at',0)<days*86400: return False
 backup_test(); return True

def backup_full_get():
 """Admin: the full backup settings, the last restore test and the label of each kept backup (newest first). No path, key or secret."""
 with connect() as c:
  out=_full_settings(c)
  out['last_test']=_bf_json(c,'backup_test',{}) or None
  info={r['name']:r['info'] for r in c.execute('SELECT name,info FROM backup_info')}
 kept=[]
 for b in backups_list():
  try: label=json.loads(info[b['name']]) if b['name'] in info else None
  except ValueError: label=None
  kept.append(dict(b,label=label))
 out.update(backups=kept,running=_TEST_LOCK.locked())
 return out
def backup_full_set(test_days=None,carry_secrets=None):
 """Admin (fresh sign-in): how often the full restore test runs (days, 0 to 90; 0 turns it off), and whether encrypted backups carry the
 key that reopens the hub's sealed secrets (wrapped with the recovery key)."""
 with connect() as c:
  cfg=_full_settings(c)
  if test_days is not None:
   if isinstance(test_days,bool) or not isinstance(test_days,int) or not 0<=test_days<=90: raise ValueError('test_days must be a whole number from 0 to 90')
   cfg['test_days']=test_days
  if carry_secrets is not None:
   if not isinstance(carry_secrets,bool): raise ValueError('carry_secrets must be true or false')
   cfg['carry_secrets']=carry_secrets
  _meta_set(c,'backup_full',json.dumps(cfg))
 return cfg

def backup_full_alerts(c,now):
 """For alerts(): the last full restore test failed."""
 last=_bf_json(c,'backup_test',{})
 if last and not last.get('ok') and last.get('error'):
  return [('backup-test','error',f"The full restore test of backup {last.get('name','')} failed: {last['error']}")]
 return []
