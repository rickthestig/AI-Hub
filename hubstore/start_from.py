"""Start a new hub from a saved backup (hub 1.106.0, docs/start-from-backup.md).

A new hub (no projects of its own yet, no computer or app keys) can take a full backup of another hub (hubstore/backup_full.py) as its
whole database: every project, revision and stored file, the people and their keys, skills, memories and settings. The owner does it in
first-run setup (hubweb/setup_web.py and setup_page.py) or with `python -m hubstore.start_from stage FILE` where the hub runs. Four steps:

1. begin: a staging folder <data>/start-from/ is emptied and the backup arrives there in parts (upload.part), so a browser, a proxy and a
   dropped connection can all cope with a file of many GiB. A part sent again replaces what came after its offset.
2. open: an encrypted backup (.aihb, recognised by its header) is opened with the recovery key into backup.sqlite3; a plain one is renamed.
   The full restore test (hubstore/backup_check.py deep_check) must pass, and its label says what the backup holds. Then the copy is made
   ready for this hub, without writing any key to disk: the data key of encryption at rest is wrapped again under this hub's web token
   (the old hub's token never travels), and the sealed-secrets key the backup carries, if the old hub chose to carry it, is kept wrapped
   under this hub's own seal key (meta row sealed_carried; hubstore/sealed.py opens old values with it). A backup whose hub had a data key
   needs its recovery key even when the backup itself is plain, because without it the authenticator secret would not open.
3. use: the owner says yes, optionally removing the old hub's passkeys, password and authenticator (a passkey only works at the same web
   address), and ready.json is written. The hub then stops; Docker's restart policy or the service starts it again.
4. apply_at_start (server.py, before the database is opened): if the live database is still new, it is moved to start-from/replaced-<time>/
   and the prepared copy takes its place. The result is kept in applied.json for the setup page. A live database that is no longer new
   (someone saved a project or made a key meanwhile) is left alone and the staged copy is kept for the owner to decide.

Only for SQLite hubs: a hub on PostgreSQL takes a backup with `python -m hubstore.pg_move --from FILE --replace` (docs/start-from-backup.md).
Importing this module opens no database; only hubstore.settings is read, so server.py can call apply_at_start before `import store`."""
import argparse, base64, json, os, secrets, shutil, sqlite3, sys, threading, time
from pathlib import Path
from hubstore.backup_check import CARRY_ROW, _backup_label, deep_check
from hubstore.offsite_crypt import MAGIC, decrypt_file, key_id, parse_recovery
from hubstore.settings import DATA, DB, DB_URL

STAGE=DATA/'start-from'
NAMES=dict(UPLOAD='upload.part',PLAIN='backup.sqlite3',STATE='state.json',READY='ready.json',APPLIED='applied.json')
def _f(what): return STAGE/NAMES[what]   # read each time, so the tests can point STAGE and DB at a throwaway hub
PART=8<<20                    # the setup page sends 8 MiB a request (under the gateways' body limits: nginx 72 MiB, Caddy none, SWAG 15 GB)
MAX_SIZE=4<<40                # 4 TiB: a sanity bound, not a policy
CARRY_AAD=b'aihub-backup-carry-v1'   # hubstore/backup_full.py: the carried key inside a backup, wrapped with the recovery key
EXIT_CODE=3                   # the stop after "use": not 0, so a systemd unit with Restart=on-failure starts the hub again too

class NotNew(ValueError):
 """This hub is already in use: starting it from a backup would replace its own work."""

# ---- what the live hub is -----------------------------------------------------------------------------------------------------------------
def _count(c,sql):
 try: return c.execute(sql).fetchone()[0] or 0
 except sqlite3.Error: return 0   # a table this database does not have yet
def in_use(db=None):
 """What makes a hub not new: its own projects (the two built-in ones do not count) and its computer and app keys. {} when new."""
 db=Path(db or DB)
 if not db.exists(): return {}
 c=sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=30)
 try: got=dict(projects=_count(c,"SELECT count(*) FROM projects WHERE id NOT LIKE 'builtin-%'"),keys=_count(c,'SELECT count(*) FROM tokens'))
 finally: c.close()
 return {k:v for k,v in got.items() if v}
def available():
 """Whether this hub may start from a backup now: SQLite storage and nothing of its own yet."""
 return not DB_URL and not in_use()
def _need_available():
 if DB_URL: raise ValueError('This hub keeps its data in PostgreSQL: start it from a backup with python -m hubstore.pg_move --from FILE --replace, after opening an encrypted one with deploy/restore_backup.py (docs/start-from-backup.md)')
 if in_use(): raise NotNew('This hub is already in use (it has projects or keys of its own), so it cannot start from a backup')

# ---- the staging folder ------------------------------------------------------------------------------------------------------------------
def _read(path):
 try: value=json.loads(path.read_text(encoding='utf-8'))
 except (OSError,ValueError): return None
 return value if isinstance(value,dict) else None
def _write(path,value):
 STAGE.mkdir(parents=True,exist_ok=True)
 tmp=path.with_name(path.name+'.tmp'); tmp.write_text(json.dumps(value,sort_keys=True),encoding='utf-8'); os.replace(tmp,path)
def _state():
 st=_read(_f('STATE'))
 if not st: raise ValueError('No backup is being sent: start again')
 return st
def _clear():
 """Empty the staging folder, keeping what an earlier start reported (applied.json) and the database it replaced."""
 if not STAGE.is_dir(): return
 for f in STAGE.iterdir():
  if f.is_file() and f.name!=NAMES['APPLIED']: f.unlink()

def begin(name='',size=0):
 """Get ready for a backup of `size` bytes. Checks the hub is new and the disk can hold it (twice, when it is encrypted). Returns the part size."""
 _need_available()
 if isinstance(size,bool) or not isinstance(size,int) or not 0<size<=MAX_SIZE: raise ValueError('The backup file is empty or too large')
 STAGE.mkdir(parents=True,exist_ok=True); _clear()
 if shutil.disk_usage(STAGE).free<int(size*2.2)+(64<<20): raise ValueError('There is not enough free disk space for this backup (it needs about twice its size while it is opened)')
 _f('UPLOAD').write_bytes(b'')
 _write(_f('STATE'),dict(name=Path(str(name or 'backup')).name[:120],size=size,received=0,started=time.time()))
 return dict(part=PART,received=0)
def put_part(offset,data):
 """Write one part at `offset`. Sending a part again (after a dropped connection) is fine: what came after it is cut first."""
 st=_state()
 if st.get('opened'): raise ValueError('This backup is already opened')
 if isinstance(offset,bool) or not isinstance(offset,int) or not 0<=offset<=st['received']: raise ValueError(f"Send the part that starts at byte {st['received']}")
 if not data or len(data)>PART or offset+len(data)>st['size']: raise ValueError('That part does not fit the backup')
 with open(_f('UPLOAD'),'r+b') as f: f.truncate(offset); f.seek(offset); f.write(data)
 st['received']=offset+len(data); _write(_f('STATE'),st)
 return dict(received=st['received'],size=st['size'])

# ---- opening and preparing the copy ------------------------------------------------------------------------------------------------------
def _rk(text):
 if not str(text or '').strip(): return None
 try: return parse_recovery(text)
 except ValueError: raise ValueError('That is not a recovery key (52 letters and digits)') from None
def _table(c,name): return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone())
def _sign_in(c):
 """What sign-in the backup brings (no secret): passkeys, a password with an authenticator, a team sign-in owner."""
 out=dict(passkeys=_count(c,'SELECT count(*) FROM login_passkeys'),password=False,sso=bool(_count(c,'SELECT count(*) FROM sso_owner')))
 if _table(c,'login_secrets'): out['password']=bool(c.execute("SELECT 1 FROM login_secrets WHERE kind='password'").fetchone())
 return out
def _token_kek():
 """This hub's key for wrapping the data key (the same as hubstore/atrest.py, which opens the live database when imported)."""
 from hubstore.fips import hkdf
 try: token=Path(os.environ.get('WEB_TOKEN_FILE','/run/secrets/web_token')).read_text().strip().encode()
 except OSError: token=b''
 if not token: raise ValueError('The hub cannot read its web token file, so it cannot take over this backup\'s encrypted values')
 return hkdf(token,b'aihub-atrest-v1',b'data key')
def _slot_box(kek,key,slot,open_=False):
 from hubstore.fips import box_open, box_seal
 aad=b'aihub-atrest-slot:'+slot.encode()
 return box_open(kek,key,aad) if open_ else box_seal(kek,key,aad)
def _prepare(path,rk):
 """Make the opened copy work under this hub's web token (see the module text). Writes nothing until every key has opened."""
 from hubstore.fips import box_open
 from hubstore.sealed import CARRIED_ROW, SealError, _seal_key, carried_open, carried_wrap
 c=sqlite3.connect(path)
 try:
  rewrap=carried=None
  has_keys=_table(c,'atrest_keys')
  row=c.execute("SELECT wrapped FROM atrest_keys WHERE slot='recovery'").fetchone() if has_keys else None
  if row:
   if not rk: raise ValueError('The hub this backup came from encrypts stored secrets: enter its recovery key')
   try: data_key=_slot_box(rk,row[0],'recovery',open_=True)
   except Exception: raise ValueError('That recovery key does not open this backup\'s stored secrets') from None
   rewrap=(key_id(data_key).hex(),_slot_box(_token_kek(),data_key,'token'),time.time())
  elif has_keys and c.execute("SELECT 1 FROM atrest_keys WHERE slot='token'").fetchone():
   raise ValueError('The stored secrets in this backup cannot be opened on a new hub: it has no recovery key slot')
  r=c.execute('SELECT value FROM meta WHERE key=?',(CARRY_ROW,)).fetchone()
  if r and rk:
   try: old_seal=box_open(rk,r[0],CARRY_AAD)
   except Exception: raise ValueError('That recovery key does not open the secrets this backup carries') from None
   try: mine=_seal_key()
   except SealError as e: raise ValueError(str(e)) from None
   carried=[carried_wrap(old_seal,mine)]
   old=c.execute('SELECT value FROM meta WHERE key=?',(CARRIED_ROW,)).fetchone()   # the old hub had itself started from a backup
   try: kept=[e for e in json.loads(old[0]) if isinstance(e,str)] if old else []
   except ValueError: kept=[]
   for e in kept:
    try: carried.append(carried_wrap(carried_open(e,old_seal),mine))
    except Exception: pass
  if rewrap: c.execute("UPDATE atrest_keys SET kid=?,wrapped=?,created=? WHERE slot='token'",rewrap)
  if r: c.execute('DELETE FROM meta WHERE key=?',(CARRY_ROW,))
  if carried: c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(CARRIED_ROW,json.dumps(carried)))
  c.commit()
  return dict(stored_secrets='opened' if rewrap else 'none',carried='kept' if carried else ('not opened' if r else 'none'))
 finally: c.close()

def _summary(label,check,signin,prepared,encrypted):
 counts=(label or {}).get('counts') or {}
 return dict(made=(label or {}).get('created'),hub=(label or {}).get('hub') or check.get('hub',''),storage=(label or {}).get('storage',''),
  labelled=bool(label),encrypted=encrypted,projects=check['projects'],revisions=check['revisions'],files_checked=check['files_checked'],
  rehashed=check['rehashed'],people=counts.get('people'),keys=counts.get('keys'),skills=counts.get('skills'),memories=counts.get('memories'),
  secrets=(label or {}).get('secrets') or check.get('secrets') or 'enter again',sign_in=signin,**prepared)
def open_backup(recovery=''):
 """Open the backup that arrived (with the recovery key when it is encrypted, or when its hub encrypted stored secrets), run the full
 restore test and prepare it for this hub. Returns what it holds. The arrived file is kept until this works, so a wrong key costs no upload."""
 _need_available(); st=_state(); rk=_rk(recovery)
 if st.get('opened'): return st['opened']
 if not _f('PLAIN').exists():
  if st['received']!=st['size']: raise ValueError(f"The backup has not fully arrived yet ({st['received']} of {st['size']} bytes)")
  with open(_f('UPLOAD'),'rb') as f: encrypted=f.read(len(MAGIC))==MAGIC
  if encrypted:
   if not rk: raise ValueError('This backup is encrypted: enter its recovery key')
   tmp=STAGE/('opening-'+secrets.token_hex(4))
   try: decrypt_file(_f('UPLOAD'),tmp,rk); os.replace(tmp,_f('PLAIN'))
   except (OSError,ValueError) as e: raise ValueError('The backup did not open: '+(str(e) or 'wrong recovery key')) from None
   finally:
    if tmp.exists(): tmp.unlink()
  else: os.replace(_f('UPLOAD'),_f('PLAIN'))
  if _f('UPLOAD').exists(): _f('UPLOAD').unlink()
  st['encrypted']=encrypted; _write(_f('STATE'),st)
 if not st.get('check'):
  try: st['check']=deep_check(_f('PLAIN'))
  except (ValueError,sqlite3.Error) as e:
   _clear(); raise ValueError('This backup did not pass the full restore test: '+str(e)+'. Nothing was changed; send another backup.') from None
  _write(_f('STATE'),st)
 c=sqlite3.connect(_f('PLAIN').resolve().as_uri()+'?mode=ro',uri=True)
 try: label=_backup_label(c); signin=_sign_in(c)
 finally: c.close()
 prepared=_prepare(_f('PLAIN'),rk)
 st['opened']=_summary(label,st['check'],signin,prepared,bool(st.get('encrypted'))); _write(_f('STATE'),st)
 return st['opened']

_OPENING=dict(thread=None,error='')   # the setup page's open runs in the background: a big backup takes longer than a proxy waits for an answer
_OPEN_LOCK=threading.Lock()
def open_soon(recovery='',wait=20):
 """For the setup page: open the backup as open_backup does, answering within `wait` seconds with what it holds, or {opening: true}
 while it is still being opened and tested (the page then asks status until `opened` or `open_error` is there). Never two at once."""
 _rk(recovery)   # a key that is not one is refused at once
 with _OPEN_LOCK:
  t=_OPENING['thread']
  if not (t and t.is_alive()):
   _need_available(); _state(); _OPENING['error']=''
   def work():
    try: open_backup(recovery)
    except Exception as e: _OPENING['error']=(str(e) or type(e).__name__)[:400]
   t=_OPENING['thread']=threading.Thread(target=work,name='start-from-open',daemon=True); t.start()
 t.join(wait)
 if t.is_alive(): return dict(opening=True)
 if _OPENING['error']: raise ValueError(_OPENING['error'])
 return (_read(_f('STATE')) or {}).get('opened')

def _reset_sign_in(path):
 """The same as python -m hubweb.recover --reset-factors, on the staged copy: the new hub opens its first-run setup again."""
 c=sqlite3.connect(path)
 try:
  for sql in ("DELETE FROM login_secrets WHERE kind IN ('portal_login','register_window','password','totp','reg_challenge','setup_more')",'DELETE FROM login_passkeys',
              'DELETE FROM sso_owner','DELETE FROM portal_sessions','DELETE FROM sso_sessions','DELETE FROM sso_requests','DELETE FROM break_glass_sessions','DELETE FROM oauth_requests'):
   try: c.execute(sql)
   except sqlite3.OperationalError: pass   # a table an older hub did not have
  c.commit()
 finally: c.close()
def _end_invites(path):
 """1.332.0: a backup may hold an invite link as open that was used or taken back since it was made, so every one ends in the staged copy (hubstore/invites.py)."""
 c=sqlite3.connect(path)
 try:
  for sql in ("UPDATE invite_links SET state='ended',ended=strftime('%s','now')+0.0,why='the hub started from a backup',code='' WHERE state='open'",'DELETE FROM person_ceremonies'):
   try: c.execute(sql)
   except sqlite3.OperationalError: pass   # a backup from before 1.332.0
  c.commit()
 finally: c.close()
def use(reset_sign_in=False):
 """The owner's yes: this hub starts from the opened backup at its next start. Returns what will happen."""
 _need_available(); st=_state()
 if not st.get('opened') or not _f('PLAIN').exists(): raise ValueError('Open the backup first')
 if not isinstance(reset_sign_in,bool): raise ValueError('reset_sign_in must be true or false')
 if reset_sign_in: _reset_sign_in(_f('PLAIN'))
 _end_invites(_f('PLAIN'))
 _write(_f('READY'),dict(at=time.time(),name=st['name'],reset_sign_in=reset_sign_in,summary=st['opened']))
 return dict(ready=True,restart=True)
def restart_soon(delay=1.5):
 """Stop the hub a moment after the answer has gone, so it starts again from the backup (Docker's restart policy, or the service)."""
 print('Stopping so the hub starts again from the chosen backup.',flush=True)
 t=threading.Timer(delay,os._exit,(EXIT_CODE,)); t.daemon=True; t.start()
def cancel():
 """Forget the backup that was sent: the hub starts fresh."""
 _clear(); return dict(cancelled=True)
def status():
 """For the setup page (behind the setup code): whether a backup can be used, the one in progress, and what the last start did. No path."""
 st=_read(_f('STATE')) or {}; t=_OPENING['thread']
 return dict(available=available(),opening=bool(t and t.is_alive()),open_error=_OPENING['error'],postgres=bool(DB_URL),sending=dict(name=st['name'],size=st['size'],received=st['received']) if st and not st.get('opened') else None,
  opened=st.get('opened'),ready=_f('READY').exists(),applied=_read(_f('APPLIED')))

# ---- at start ----------------------------------------------------------------------------------------------------------------------------
def apply_at_start(log=lambda line: print(line,flush=True)):
 """server.py, before the database is opened: put a backup the owner chose in place of this new hub's database. Never raises."""
 ready=_read(_f('READY'))
 if not ready: return None
 out=dict(at=time.time(),ok=False,name=ready.get('name',''),summary=ready.get('summary'),reset_sign_in=bool(ready.get('reset_sign_in')),error='')
 try:
  if DB_URL: raise ValueError('this hub keeps its data in PostgreSQL')
  if not _f('PLAIN').exists(): raise ValueError('the opened backup is no longer in the staging folder')
  busy=in_use()
  if busy: raise NotNew('this hub has projects or keys of its own now ('+', '.join(f'{v} {k}' for k,v in busy.items())+'), so it was left as it is')
  old=STAGE/time.strftime('replaced-%Y%m%d-%H%M%S',time.gmtime())
  for d in STAGE.glob('replaced-*'):
   if d.is_dir(): shutil.rmtree(d,ignore_errors=True)   # only the newest replaced database is kept
  moved=[f for f in (DB,DB.with_name(DB.name+'-wal'),DB.with_name(DB.name+'-shm')) if f.exists()]
  if moved: old.mkdir(parents=True)
  for f in moved: os.replace(f,old/f.name)
  os.replace(_f('PLAIN'),DB)
  DB.with_name('audit-mark.json').unlink(missing_ok=True)   # 1.284.0: it named this new hub's own audit trail (hubstore/audit_sign.py)
  out['ok']=True
  for f in (_f('STATE'),_f('UPLOAD')): f.unlink(missing_ok=True)
 except (OSError,ValueError,sqlite3.Error) as e:
  out['error']=(str(e) or type(e).__name__)[:300]
 try: _write(_f('APPLIED'),out); _f('READY').unlink(missing_ok=True)
 except OSError: pass
 s=out.get('summary') or {}
 log(f"Started from the saved backup {out['name']}: {s.get('projects')} projects, {s.get('revisions')} revisions." if out['ok'] else f"The saved backup was not used: {out['error']}")
 return out

# ---- command line ------------------------------------------------------------------------------------------------------------------------
def stage(path,recovery='',reset_sign_in=False,out=print):
 """Send a backup file from this machine through the same steps as the setup page. The hub uses it when it next starts."""
 path=Path(path); size=path.stat().st_size; begin(path.name,size)
 with open(path,'rb') as f:
  offset=0
  while chunk:=f.read(PART): put_part(offset,chunk); offset+=len(chunk)
 s=open_backup(recovery); use(reset_sign_in)
 out(f"Ready: {s['projects']} projects, {s['revisions']} revisions (made by hub {s['hub'] or 'unknown'}). Restart the hub to start from it.")
 return s
def main(argv=None):
 ap=argparse.ArgumentParser(prog='python -m hubstore.start_from',description='Start this new hub from a saved backup of another hub (docs/start-from-backup.md).')
 sub=ap.add_subparsers(dest='cmd',required=True)
 s=sub.add_parser('stage',help='send a backup file; the hub uses it when it next starts'); s.add_argument('file',type=Path)
 s.add_argument('--key-file',type=Path,help='a file holding the recovery key (otherwise it is asked for when needed)')
 s.add_argument('--reset-sign-in',action='store_true',help="remove the old hub's passkeys, password and authenticator: make a new sign-in in setup")
 sub.add_parser('status',help='show what is staged and what the last start did'); sub.add_parser('cancel',help='forget the staged backup')
 args=ap.parse_args(argv)
 try:
  if args.cmd=='status': print(json.dumps(status(),indent=1)); return 0
  if args.cmd=='cancel': cancel(); print('The staged backup was removed.'); return 0
  text=args.key_file.read_text() if args.key_file else ''
  try: stage(args.file,text,args.reset_sign_in)
  except ValueError as e:
   if text or 'recovery key' not in str(e) or not sys.stdin.isatty(): raise
   import getpass; stage(args.file,getpass.getpass('Recovery key: '),args.reset_sign_in)
  return 0
 except (OSError,ValueError) as e: print('Not staged: '+str(e),file=sys.stderr); return 1
if __name__=='__main__': sys.exit(main())
