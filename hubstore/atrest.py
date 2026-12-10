"""Encryption at rest (hub 1.102.0, docs/encryption.md): the secrets the hub keeps for other services, its own backups and its deploy backups.

The data key. One random 256-bit key (the data key) encrypts what the hub keeps encrypted. It is never stored as it is: the table atrest_keys
keeps it twice, wrapped (AES-256-GCM) under two other keys:
- slot "token": a key derived (HKDF-SHA256) from the hub's web token, which lives on the secrets volume, never in the database or a backup.
  The running hub opens the data key with it, so nothing has to be typed after a restart.
- slot "recovery": the recovery key the owner writes down (the same one that opens off-disk copies, hubstore/offsite_crypt.py). With it the
  data key opens even when the web token is lost or replaced: `python -m hubstore.atrest unlock` wraps it again under the new token.
A copy of the database alone (a backup, a stolen disk image without the secrets volume) opens nothing.

What is encrypted when it is on (FIELDS, each module registers its own): the authenticator (TOTP) secret, the push sender key (VAPID) and
the recovery key itself. Stored text starts with "enc:v1:", and each value is bound to what it is for (purpose), so a value moved elsewhere
does not open. Reading always accepts values stored before (plain text), so turning it on, off or rolling forward never loses a secret. The
secrets the hub keeps for other services (alert and event webhook addresses, the audit trail webhook's header, bucket, sign-in provider, Git
link, tracker and chat secrets) are sealed with the web token alone (hubstore/sealed.py), whether this is on or off: they are entered again
if the web token is lost.

Backups: with it on and the recovery key written down, each scheduled backup is encrypted with the recovery key as soon as it passes its
check (hub-*.sqlite3.aihb, the format deploy/restore_backup.py opens), and the plain file is removed. Restores and off-disk copies open them
by themselves. Until the recovery key is written down, backups stay plain, so nobody is locked out of their own backups.

On or off: a new hub starts with it on. A hub that was in use before 1.102.0 keeps it off until the owner turns it on (Settings, Security,
Encryption), after writing down the recovery key, because an older hub version cannot read encrypted values: before going back to an older
version, turn it off (or run `python -m hubstore.atrest off`). The live database file itself is protected by encrypting the disk it is on
(docs/encryption.md gives the steps); the hub reports whether it sees an encrypted disk under its data folder.

Command line, in the hub's container (`docker compose exec hub python -m hubstore.atrest ...`):
  status                       what is on, whether the data key opens, the disk
  unlock                       the web token was replaced: type the recovery key, and the data key is wrapped again under the new token
  off                          decrypt every value back to plain text (before going back to a hub version older than 1.102.0)
  seal-stream / check-stream   used by deploy/home-deploy.py: encrypt stdin to stdout with the recovery key, or check such a stream"""
import base64, json, os, secrets, sys, threading, time
from pathlib import Path
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from hubstore.db import PG, connect
from hubstore.offsite_crypt import key_id, new_key, parse_recovery
from hubstore.settings import DATA

ENC_PREFIX='enc:v1:'
ATREST_DEFAULTS=dict(on=False,since=0,backups=True,plain_http='warn',hsts=False)
PLAIN_HTTP_MODES=('allow','warn','refuse')
RECOVERY_PURPOSE='recovery-key'
FIELDS=[]   # (name, fn(c, convert)): each module that keeps a secret registers how to rewrite its values; convert(stored, purpose) -> stored
_KEY=[None,None]   # ((token stamp, slot row), data key)
_KEY_LOCK=threading.Lock()
with connect() as _c:
 _c.execute('CREATE TABLE IF NOT EXISTS atrest_keys(slot TEXT PRIMARY KEY,kid TEXT NOT NULL,wrapped TEXT NOT NULL,created REAL NOT NULL)')
 _c.execute('CREATE TABLE IF NOT EXISTS transport_seen(who TEXT PRIMARY KEY,last REAL NOT NULL,count INTEGER NOT NULL,address TEXT NOT NULL DEFAULT \'\')')

class AtRestLocked(ValueError):
 """An encrypted value cannot be opened (the web token was replaced, or the database came from another hub) or a new one cannot be made."""

def _meta(c,key,default=''):
 r=c.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()
 return r[0] if r else default
def _meta_set(c,key,value): c.execute('INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,str(value)))
def _settings(c):
 out=dict(ATREST_DEFAULTS)
 try: saved=json.loads(_meta(c,'atrest') or '{}')
 except ValueError: saved={}
 if isinstance(saved,dict): out.update({k:v for k,v in saved.items() if k in ATREST_DEFAULTS})
 if out['plain_http'] not in PLAIN_HTTP_MODES: out['plain_http']='warn'
 return out
def _first_start(c):
 """A hub that has never been used starts with encryption on; one that was in use before 1.102.0 keeps it off until the owner turns it on."""
 if _meta(c,'atrest'): return
 used=c.execute('SELECT (SELECT count(*) FROM projects)+(SELECT count(*) FROM tokens)').fetchone()[0]
 _meta_set(c,'atrest',json.dumps(dict(ATREST_DEFAULTS,on=not used,since=time.time() if not used else 0)))
with connect() as _c: _first_start(_c)

# ---- the data key ------------------------------------------------------------------------------------------------------------------------
def _token_path(): return Path(os.environ.get('WEB_TOKEN_FILE','/run/secrets/web_token'))
def _token_kek(path=None):
 try: token=(path or _token_path()).read_text().strip().encode()
 except OSError: token=b''
 if not token: raise AtRestLocked('The hub cannot read its web token file, so it cannot open or make encrypted values')
 return HKDF(algorithm=hashes.SHA256(),length=32,salt=b'aihub-atrest-v1',info=b'data key').derive(token)
def _wrap(kek,key,slot):
 nonce=secrets.token_bytes(12)
 return base64.urlsafe_b64encode(nonce+AESGCM(kek).encrypt(nonce,key,b'aihub-atrest-slot:'+slot.encode())).decode('ascii')
def _unwrap(kek,text,slot):
 raw=base64.urlsafe_b64decode(text.encode('ascii'))
 return AESGCM(kek).decrypt(raw[:12],raw[12:],b'aihub-atrest-slot:'+slot.encode())
def _slot(c,slot): return c.execute('SELECT kid,wrapped FROM atrest_keys WHERE slot=?',(slot,)).fetchone()
def _forget(): _KEY[0]=None; _KEY[1]=None
def _data_key(c):
 """The data key, or None when the hub has none yet. Raises AtRestLocked when it is there but the web token does not open it."""
 row=_slot(c,'token')
 if not row: return None
 path=_token_path()
 try: st=path.stat(); stamp=(st.st_mtime_ns,st.st_size,row[0],row[1])
 except OSError: stamp=None
 with _KEY_LOCK:
  if stamp and _KEY[0]==stamp: return _KEY[1]
  try: key=_unwrap(_token_kek(path),row[1],'token')
  except AtRestLocked: raise
  except Exception: raise AtRestLocked('The encrypted values do not open with this hub\'s web token (it was replaced, or the database came from another hub): run "python -m hubstore.atrest unlock" in the hub\'s container with the recovery key') from None
  if key_id(key).hex()!=row[0]: raise AtRestLocked('The data key is damaged')
  if stamp: _KEY[0]=stamp; _KEY[1]=key
  return key
def _put_slot(c,slot,kek,key):
 c.execute('INSERT INTO atrest_keys(slot,kid,wrapped,created) VALUES(?,?,?,?) ON CONFLICT(slot) DO UPDATE SET kid=excluded.kid,wrapped=excluded.wrapped,created=excluded.created',(slot,key_id(key).hex(),_wrap(kek,key,slot),time.time()))
def _ensure_key(c):
 """The data key, made now (with the recovery key, if the hub has none yet) when there is none. Inside the caller's transaction. Never made
 when one is there and does not open (the deploy check's copy of the database runs with another web token): that raises AtRestLocked."""
 key=_data_key(c)
 if key and _recovery_raw(c) is not None: return key
 rk=_recovery_raw(c)
 if rk is None: rk=new_key()
 if not key: key=new_key(); _put_slot(c,'token',_token_kek(),key)
 _put_slot(c,'recovery',rk,key); _forget()
 _meta_set(c,'offsite_key',_enc(key,rk.hex(),RECOVERY_PURPOSE) if _settings(c)['on'] else rk.hex())
 return key

# ---- values ------------------------------------------------------------------------------------------------------------------------------
def _enc(key,text,purpose):
 nonce=secrets.token_bytes(12)
 return ENC_PREFIX+base64.urlsafe_b64encode(nonce+AESGCM(key).encrypt(nonce,text.encode('utf-8'),purpose.encode('utf-8'))).decode('ascii')
def _dec(key,stored,purpose):
 try:
  raw=base64.urlsafe_b64decode(stored[len(ENC_PREFIX):].encode('ascii'))
  return AESGCM(key).decrypt(raw[:12],raw[12:],purpose.encode('utf-8')).decode('utf-8')
 except Exception: raise AtRestLocked('An encrypted value does not open: it was made by another hub or for something else') from None
def atrest_on(c=None):
 """Whether new values are stored encrypted."""
 if c is None:
  with connect() as c: return _settings(c)['on']
 return _settings(c)['on']
def atrest_get(stored,purpose,c=None):
 """The plain value of what a module stored: encrypted values are opened, anything else comes back as it is."""
 if not isinstance(stored,str) or not stored.startswith(ENC_PREFIX): return stored
 if c is None:
  with connect() as c: return atrest_get(stored,purpose,c)
 key=_data_key(c)
 if key is None: raise AtRestLocked('This hub has no data key, so it cannot open an encrypted value (the database came from another hub)')
 return _dec(key,stored,purpose)
def atrest_put(value,purpose,c=None):
 """What to store for a secret: encrypted when encryption is on, as it is when off. Pass c inside a write transaction. '' and None stay."""
 if c is None:
  with connect() as c: return atrest_put(value,purpose,c)
 plain=atrest_get(value,purpose,c)
 if not isinstance(plain,str) or not plain or not _settings(c)['on']: return plain
 if atrest_sealed(value): return value   # already encrypted, and it opens
 try: key=_ensure_key(c)
 except AtRestLocked: return plain   # no web token to wrap a key with, or a key that does not open: keep working, the alert says why
 return _enc(key,plain,purpose)
def atrest_sealed(stored): return isinstance(stored,str) and stored.startswith(ENC_PREFIX)
def register(name,fn): FIELDS.append((name,fn))

# ---- the recovery key (shared with off-disk copies) ---------------------------------------------------------------------------------------
def _recovery_raw(c):
 text=_meta(c,'offsite_key')
 if not text: return None
 return bytes.fromhex(atrest_get(text,RECOVERY_PURPOSE,c))
def recovery_key(c,create=False):
 """The recovery key (32 bytes) that opens off-disk copies, encrypted backups and the data key; made now when create and there is none."""
 key=_recovery_raw(c)
 if key is not None or not create: return key
 if _settings(c)['on']: _ensure_key(c); return _recovery_raw(c)
 key=new_key(); _meta_set(c,'offsite_key',key.hex()); return key
def _recovery_field(c,convert):
 text=_meta(c,'offsite_key')
 if text: _meta_set(c,'offsite_key',convert(text,RECOVERY_PURPOSE))
register('recovery key',_recovery_field)

# ---- on and off --------------------------------------------------------------------------------------------------------------------------
def _rewrite(c):
 """Rewrite every registered value as the current setting says (encrypted when on, plain when off). Returns how many changed."""
 changed=[0]
 def convert(stored,purpose):
  new=atrest_put(stored,purpose,c)
  if new!=stored: changed[0]+=1
  return new
 for _,fn in FIELDS: fn(c,convert)
 return changed[0]
def atrest_set(on=None,backups=None,plain_http=None,hsts=None):
 """Admin (portal, fresh sign-in): encryption at rest and in transit. on: encrypt the secrets the hub keeps (and, with backups, its backups);
 turning it on needs the recovery key written down first (Status, Off-disk copies, or this panel), turning it off decrypts every value back.
 backups: encrypt each new backup with the recovery key. plain_http: what happens when a computer's or an app's key reaches the hub over
 plain HTTP from another machine (allow, warn: an alert, refuse: turned away; the portal and this computer itself are never refused).
 hsts: tell browsers to use only HTTPS for this hub's address (only sent on HTTPS requests)."""
 for name,v in (('on',on),('backups',backups),('hsts',hsts)):
  if v is not None and not isinstance(v,bool): raise ValueError(f'{name} must be true or false')
 if plain_http is not None and plain_http not in PLAIN_HTTP_MODES: raise ValueError('plain_http must be allow, warn or refuse')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); s=_settings(c); was=s['on']; changed=0
  if on and not was and not _meta(c,'offsite_key_saved'):
   raise ValueError('Write down the recovery key first (Show the recovery key, then I wrote it down): without it nothing encrypted can be opened if the web token is lost')
  for k,v in (('on',on),('backups',backups),('plain_http',plain_http),('hsts',hsts)):
   if v is not None: s[k]=v
  if on is not None and on!=was:
   s['since']=time.time() if on else 0
   _meta_set(c,'atrest',json.dumps(s))
   if on: _ensure_key(c)
   changed=_rewrite(c)
  else: _meta_set(c,'atrest',json.dumps(s))
 _transport_forget()
 out=atrest_status(); out['changed']=changed
 return out
def atrest_recovery_key():
 """Admin (portal, fresh sign-in): the recovery key, made now if the hub has none (the same key off-disk copies show). Mark it written down
 with offsite_set(key_saved=true)."""
 from hubstore.offsite_crypt import recovery_text
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); key=recovery_key(c,create=True); saved=bool(_meta(c,'offsite_key_saved'))
 return dict(recovery_key=recovery_text(key),key_id=key_id(key).hex()[:8],saved=saved)

def _count(c):
 """How many registered values are stored encrypted and how many plain (never the values)."""
 seen=dict(encrypted=0,plain=0)
 def look(stored,purpose):
  if isinstance(stored,str) and stored: seen['encrypted' if atrest_sealed(stored) else 'plain']+=1
  return stored
 for _,fn in FIELDS:
  try: fn(c,look)
  except Exception: pass
 return seen
def atrest_status():
 """Admin (portal): what is encrypted. on, since, backups, the data key (made, opens with the web token), the recovery key (made, written
 down), how many kept secrets are encrypted or plain, the backups kept (encrypted or plain), the disk under the data folder (encrypted, not
 encrypted or unknown) and transport (plain_http, hsts, keys seen over plain HTTP in the last 7 days). Never returns a key or a secret."""
 from hubstore.backups import backups_list
 with connect() as c:
  s=_settings(c); made=bool(_slot(c,'token')); opens=None; why=''
  if made:
   try: _data_key(c); opens=True
   except AtRestLocked as e: opens=False; why=str(e)
  counts=_count(c) if opens is not False else dict(encrypted=None,plain=None)
  key_made=bool(_meta(c,'offsite_key')); saved=bool(_meta(c,'offsite_key_saved'))
  seen=[dict(who=r['who'],last=r['last'],count=r['count'],address=r['address']) for r in c.execute('SELECT * FROM transport_seen WHERE last>? ORDER BY last DESC LIMIT 20',(time.time()-7*86400,))]
 kept=backups_list()
 return dict(on=s['on'],since=s['since'],backups=s['backups'],data_key=dict(made=made,opens=opens,error=why),recovery_key=dict(made=key_made,saved=saved),
  secrets=counts,backups_kept=dict(encrypted=sum(1 for b in kept if b['name'].endswith('.aihb')),plain=sum(1 for b in kept if not b['name'].endswith('.aihb'))),
  disk=disk_encryption(),database='postgresql' if PG else 'sqlite',transport=dict(plain_http=s['plain_http'],hsts=s['hsts'],plain_seen=seen))
def atrest_alerts(c,now):
 """For alerts(): (id, level, text) when the encrypted values do not open, the recovery key is not written down, or a key came over plain HTTP."""
 out=[]; s=_settings(c)
 if _slot(c,'token'):
  try: _data_key(c)
  except AtRestLocked as e: out.append(('atrest-locked','error',str(e)))
 elif s['on']:
  try: _token_kek()
  except AtRestLocked as e: out.append(('atrest-locked','error',str(e)+'; secrets are stored plain until it can'))
 if s['on'] and not _meta(c,'offsite_key_saved'):
  out.append(('atrest-key','warn','Write down the recovery key (Settings, Security, Encryption): it is the only way to open the encrypted secrets and backups if the web token is lost'))
 if s['plain_http']!='allow':
  n=c.execute('SELECT count(*) FROM transport_seen WHERE last>?',(now-7*86400,)).fetchone()[0]
  if n: out.append(('transport-plain','warn',f'{n} key(s) reached the hub over plain HTTP in the last 7 days, so they crossed the network unencrypted (Settings, Security, Encryption)'))
 return out

# ---- backups -----------------------------------------------------------------------------------------------------------------------------
def backup_encrypt_wanted(c):
 """The key to encrypt a new backup with (the recovery key), or None when backups stay plain: encryption off, backups off,
 or the recovery key not yet written down."""
 s=_settings(c)
 if not (s['on'] and s['backups']): return None
 if not _meta(c,'offsite_key_saved'): return None   # never seal a backup with a key nobody wrote down
 return recovery_key(c,create=True)

# ---- the disk under the data folder ------------------------------------------------------------------------------------------------------
def disk_encryption(path=None):
 """Whether the folder sits on an encrypted disk: 'encrypted' (dm-crypt/LUKS, or an encrypting file system such as gocryptfs or eCryptfs),
 'not encrypted', or 'unknown' (the hub cannot see, for example inside some containers), with what it saw."""
 path=Path(path or DATA)
 try:
  target=os.path.realpath(path); best=None
  with open('/proc/self/mountinfo') as f:
   for line in f:
    parts=line.split(); sep=parts.index('-')
    point=parts[4].replace('\\040',' '); fstype=parts[sep+1]; dev=parts[2]
    if (target==point or target.startswith(point.rstrip('/')+'/')) and (best is None or len(point)>len(best[0])): best=(point,fstype,dev)
 except (OSError,ValueError,IndexError): return dict(state='unknown',seen='the hub cannot read its mounts')
 if not best: return dict(state='unknown',seen='no mount found for the data folder')
 point,fstype,dev=best
 if fstype in ('fuse.gocryptfs','ecryptfs','fuse.cryfs','fuse.securefs'): return dict(state='encrypted',seen=fstype)
 try: uuid=Path(f'/sys/dev/block/{dev}/dm/uuid').read_text().strip()
 except OSError: uuid=None
 if uuid and uuid.startswith('CRYPT-'): return dict(state='encrypted',seen='dm-crypt '+uuid.split('-')[1].lower())
 if uuid is not None: return dict(state='not encrypted',seen=fstype+' on a device-mapper disk')
 if Path(f'/sys/dev/block/{dev}').exists():
  slaves=Path(f'/sys/dev/block/{dev}/slaves')
  return dict(state='not encrypted',seen=fstype+(' (partition)' if not slaves.exists() else ''))
 return dict(state='unknown',seen=fstype+': the hub cannot see the disk under it')

# ---- in transit --------------------------------------------------------------------------------------------------------------------------
_TRANSPORT=[0.0,None]   # (until, settings) cached for the request path
_SEEN={}   # who -> last time written, so a busy computer writes once in 10 minutes
def _transport_forget(): _TRANSPORT[0]=0.0
def transport_cached():
 """(plain_http, hsts) while the short cache is fresh, else None (the request path then loads it in a thread with transport_settings)."""
 return _TRANSPORT[1] if _TRANSPORT[0]>time.monotonic() else None
def transport_settings():
 """(plain_http, hsts) for the request path, read at most every 15 seconds."""
 now=time.monotonic()
 if _TRANSPORT[0]>now: return _TRANSPORT[1]
 try:
  with connect() as c: s=_settings(c)
  value=(s['plain_http'],s['hsts'])
 except Exception: value=('warn',False)
 _TRANSPORT[0]=now+15; _TRANSPORT[1]=value
 return value
def transport_record(who,address=''):
 """A key reached the hub over plain HTTP from another machine: remember who (a key id, never the key) and when, for the alert."""
 now=time.time()
 if now-_SEEN.get(who,0)<600: return
 _SEEN[who]=now
 with connect() as c:
  c.execute('INSERT INTO transport_seen(who,last,count,address) VALUES(?,?,1,?) ON CONFLICT(who) DO UPDATE SET last=excluded.last,count=transport_seen.count+1,address=excluded.address',(str(who)[:80],now,str(address)[:64]))

# ---- command line ------------------------------------------------------------------------------------------------------------------------
def _load_fields():
 import store   # noqa: F401  every hubstore module registers its fields
 try: import hubweb.login_creds   # noqa: F401  the authenticator secret
 except Exception: pass
def _cli_unlock(text):
 rk=parse_recovery(text)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); row=_slot(c,'recovery')
  if not row: raise SystemExit('This hub has no data key: nothing to unlock')
  try: key=_unwrap(rk,row[1],'recovery')
  except Exception: raise SystemExit('That recovery key does not open this hub\'s data key') from None
  c.execute('UPDATE atrest_keys SET kid=?,wrapped=?,created=? WHERE slot=?',(key_id(key).hex(),_wrap(_token_kek(),key,'token'),time.time(),'token'))
 _forget()
def atrest_main(argv=None):
 args=list(sys.argv[1:] if argv is None else argv); cmd=args[0] if args else 'status'
 if cmd=='status':
  _load_fields(); print(json.dumps(atrest_status(),indent=1)); return 0
 if cmd=='unlock':
  text=sys.stdin.readline() if not sys.stdin.isatty() else __import__('getpass').getpass('Recovery key: ')
  _cli_unlock(text); _load_fields(); s=atrest_status()
  print('Unlocked: the data key now opens with this hub\'s web token.' if s['data_key']['opens'] else 'Still locked: '+s['data_key']['error']); return 0 if s['data_key']['opens'] else 1
 if cmd=='off':
  _load_fields(); out=atrest_set(on=False); print(f"Encryption at rest is off; {out['changed']} value(s) decrypted. Backups already encrypted stay encrypted (deploy/restore_backup.py opens them)."); return 0
 if cmd in ('seal-stream','check-stream'):
  from hubstore.offsite_crypt import decrypt_stream, encrypt_stream
  with connect() as c:
   if cmd=='seal-stream': key=backup_encrypt_wanted(c)   # None when off, backups off or the recovery key not written down
   else: key=recovery_key(c)
  if cmd=='seal-stream':
   if key is None: print('off',file=sys.stderr); return 3   # deploy/home-deploy.py keeps the backup plain
   plain,_=encrypt_stream(sys.stdin.buffer,sys.stdout.buffer,key); sys.stdout.buffer.flush()
   print(plain,file=sys.stderr); return 0
  if key is None: print('no recovery key',file=sys.stderr); return 3
  print(decrypt_stream(sys.stdin.buffer,None,key),file=sys.stderr); return 0
 print(__doc__.split('Command line')[1],file=sys.stderr); return 2
if __name__=="__main__": sys.exit(atrest_main())
