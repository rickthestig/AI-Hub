"""Operator sign-in factors for the OAuth approval page (the page a connector such as Claude Duet sends you to).
Two independent ways to prove it is you: a password plus an authenticator-app code (TOTP), or a WebAuthn passkey. Either one is enough, and
neither depends on the other. Nothing is enrolled by default, and with nothing enrolled the approval page refuses everyone (fail closed).
Enrollment happens in the portal (behind the SWAG login) through the admin operations in OPS. New tables only, so a rollback is safe."""
import base64, hashlib, hmac, json, os, secrets, struct, threading, time, urllib.parse
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa
import sqlite3
import store
from hubstore import fips
from hubweb import webauthn_cose
ORIGIN=store.ORIGIN   # PUBLIC_ORIGIN, or the default address (hubstore/identity.py)
RP_ID=urllib.parse.urlparse(ORIGIN).hostname
MAX_FAILS,MAX_FAILS_ALL,FAIL_WINDOW=5,30,600   # five wrong answers from one address, or thirty from anywhere, lock password sign-in for ten minutes (passkeys cannot be guessed and are never locked)
class Locked(Exception): pass
with store.connect() as _c:
 _c.executescript('''
 CREATE TABLE IF NOT EXISTS login_secrets(kind TEXT PRIMARY KEY,data TEXT NOT NULL,updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS login_passkeys(id TEXT PRIMARY KEY,label TEXT NOT NULL,cred_id TEXT UNIQUE NOT NULL,public_key TEXT NOT NULL,counter INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,last_used REAL);
 CREATE TABLE IF NOT EXISTS login_failures(ts REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS login_ip_failures(ip TEXT NOT NULL,ts REAL NOT NULL);
 ''')
TOTP_PURPOSE='login-totp'   # hubstore/atrest.py purpose
def _totp_field(c,convert):
 """hubstore/atrest.py: the authenticator app's secret, rewritten encrypted or plain."""
 r=c.execute("SELECT data FROM login_secrets WHERE kind='totp'").fetchone()
 if not r: return
 data=json.loads(r['data']); new=convert(data.get('secret',''),TOTP_PURPOSE)
 if new!=data.get('secret'): data['secret']=new; c.execute("UPDATE login_secrets SET data=? WHERE kind='totp'",(json.dumps(data),))
store.register('authenticator secret',_totp_field)
def b64u(raw): return base64.urlsafe_b64encode(raw).rstrip(b'=').decode()
def unb64u(text):
 if not isinstance(text,str) or len(text)>20000: raise ValueError('Invalid encoding')
 return base64.urlsafe_b64decode(text+'='*(-len(text)%4))
def _get(kind):
 with store.connect() as c: r=c.execute('SELECT data FROM login_secrets WHERE kind=?',(kind,)).fetchone()
 return json.loads(r['data']) if r else None
def _put(kind,data):
 with store.connect() as c: c.execute('INSERT OR REPLACE INTO login_secrets(kind,data,updated) VALUES(?,?,?)',(kind,json.dumps(data),time.time()))
# ---- lockout -----------------------------------------------------------------------------------------------------------------------------
def _lock_wait(rows,limit): return int(rows[-limit]+FAIL_WINDOW-time.time())+1 if len(rows)>=limit else 0
def lockout_seconds(ip=''):
 """Seconds until password sign-in works again for `ip`, 0 when it is not locked. Per address first, so a stranger hammering the public login page cannot keep the owner out; a high global ceiling stops a spread-out guess."""
 since=time.time()-FAIL_WINDOW
 with store.connect() as c:
  every=[r[0] for r in c.execute('SELECT ts FROM login_failures WHERE ts>? ORDER BY ts',(since,))]
  mine=[r[0] for r in c.execute('SELECT ts FROM login_ip_failures WHERE ip=? AND ts>? ORDER BY ts',(ip,since))]
 return max(_lock_wait(mine,MAX_FAILS),_lock_wait(every,MAX_FAILS_ALL))
def note_failure(ip=''):
 with store.connect() as c:
  c.execute('DELETE FROM login_failures WHERE ts<?',(time.time()-FAIL_WINDOW,)); c.execute('DELETE FROM login_ip_failures WHERE ts<?',(time.time()-FAIL_WINDOW,))
  c.execute('INSERT INTO login_failures(ts) VALUES(?)',(time.time(),)); c.execute('INSERT INTO login_ip_failures(ip,ts) VALUES(?,?)',(ip,time.time()))
def clear_failures(ip=None):
 """Forget failures: one address's after it signs in, or everyone's (recovery, tests)."""
 with store.connect() as c:
  if ip is None: c.execute('DELETE FROM login_failures'); c.execute('DELETE FROM login_ip_failures')
  else: c.execute('DELETE FROM login_ip_failures WHERE ip=?',(ip,))
# ---- password (scrypt, or PBKDF2 for FIPS mode) and TOTP (RFC 6238) -----------------------------------------------------------------------------------------------
SCRYPT=dict(n=2**15,r=8,p=1,maxmem=96*1024*1024,dklen=32)
# Each password check takes 32 MiB for scrypt, and the sign-in page is public: without a limit, many parallel attempts could exhaust the
# container's memory, and could all pass the lockout check before any failure is counted. So at most two checks run at once.
_CHECKS=threading.BoundedSemaphore(2)
CHECK_WAIT=10   # seconds an attempt waits for a free slot before it is told to try again
def _scrypt(password,salt): return hashlib.scrypt(password.encode(),salt=salt,**SCRYPT)
# 1.281.0 (docs/fips.md): a FIPS module refuses scrypt, so a hub in FIPS mode, or one whose owner gets it ready for that, keeps the password with
# PBKDF2-HMAC-SHA-256. The row says which (kdf); one without the word is scrypt, as every hub before this version wrote it.
PBKDF2='pbkdf2-sha256'
def _pbkdf2(password,salt,rounds): return hashlib.pbkdf2_hmac('sha256',password.encode(),salt,rounds)
def _wants_pbkdf2():
 if fips.enforced(): return True
 with store.connect() as c: return fips.fips_preparing(c)
def _password_row(password):
 salt=secrets.token_bytes(16)
 if _wants_pbkdf2(): return dict(kdf=PBKDF2,rounds=fips.PBKDF2_ROUNDS,salt=b64u(salt),hash=b64u(_pbkdf2(password,salt,fips.PBKDF2_ROUNDS)))
 return dict(salt=b64u(salt),hash=b64u(_scrypt(password,salt)))
def password_set(password: str):
 """Set the sign-in password (at least 12 characters). It is usable only together with a confirmed authenticator app."""
 if not isinstance(password,str) or len(password)<12 or len(password)>256: raise ValueError('Use a password of 12 to 256 characters')
 store.password_check(password,(store.hub_name(),RP_ID))   # 1.282.0: not a well-known word or pattern and, when the owner wants it, not in a known leak (hubstore/signin_rules.py)
 _put('password',_password_row(password)); return login_status()
def _password_ok(password):
 row=_get('password'); salt=unb64u(row['salt']) if row else b'\0'*16
 typed=password if isinstance(password,str) and len(password)<=256 else ''
 if (row.get('kdf')==PBKDF2 if row else _wants_pbkdf2()): digest=_pbkdf2(typed,salt,row['rounds'] if row else fips.PBKDF2_ROUNDS)
 elif fips.enforced(): _pbkdf2(typed,salt,fips.PBKDF2_ROUNDS); return False   # kept with scrypt, which the module refuses: a passkey still signs in (docs/fips.md)
 else: digest=_scrypt(typed,salt)   # always computed, so timing does not reveal whether a password exists
 return bool(row) and hmac.compare_digest(digest,unb64u(row['hash']))
def _password_text():
 with store.connect() as c: r=c.execute("SELECT data FROM login_secrets WHERE kind='password'").fetchone()
 return r['data'] if r else ''
def _password_move(password,was):
 """After a right sign-in: keep the password again with PBKDF2 when the owner gets the hub ready for FIPS mode. was: the row as it stood before
 the check. Only that very row is replaced, so a password changed or removed meanwhile stays changed or removed."""
 if not was or json.loads(was).get('kdf')==PBKDF2 or not _wants_pbkdf2(): return
 new=json.dumps(_password_row(password))
 with store.connect() as c: c.execute("UPDATE login_secrets SET data=?,updated=? WHERE kind='password' AND data=?",(new,time.time(),was))
def _totp_code(secret,step):
 mac=hmac.new(base64.b32decode(secret),struct.pack('>Q',step),'sha1').digest(); o=mac[-1]&15
 return '%06d'%((struct.unpack('>I',mac[o:o+4])[0]&0x7fffffff)%10**6)
def totp_begin():
 """Start enrolling an authenticator app: returns the secret and an otpauth:// URI. It counts only after totp_confirm."""
 secret=base64.b32encode(secrets.token_bytes(20)).decode().rstrip('=')
 _put('totp',dict(secret=store.atrest_put(secret,TOTP_PURPOSE),active=False,last_step=0))   # encrypted when encryption at rest is on
 name=store.hub_name(); label=urllib.parse.quote(f'{name} ({RP_ID})')   # what the authenticator app lists this code under
 return dict(secret=secret,uri=f'otpauth://totp/{label}?secret={secret}&issuer={urllib.parse.quote(name)}&digits=6&period=30')
def _totp_take(code,activate=False,burn=True):
 """True when `code` is the current (±1 step) code and its step was not used before; a used step is burned (when burn=True) so a shoulder-surfed code is worthless."""
 code=str(code or '').strip().replace(' ','')
 if not (code.isdigit() and len(code)==6): return False
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute("SELECT data FROM login_secrets WHERE kind='totp'").fetchone()
  if not r: return False
  data=json.loads(r['data']); now=int(time.time()//30)
  if data['active']==activate: return False   # confirming needs a pending secret; signing in needs a confirmed one
  try: secret=store.atrest_get(data['secret'],TOTP_PURPOSE,c)   # opened here only; the stored value stays as it is
  except store.AtRestLocked: return False
  hit=[s for s in (now-1,now,now+1) if s>data['last_step'] and hmac.compare_digest(_totp_code(secret,s),code)]
  if not hit: return False
  if burn:
   data.update(last_step=max(hit),active=True); c.execute("UPDATE login_secrets SET data=?,updated=? WHERE kind='totp'",(json.dumps(data),time.time()))
 return True
def totp_confirm(code: str):
 """Finish enrolling the authenticator app with a code it shows."""
 if not _totp_take(code,activate=True): raise ValueError('That code is not right; check the clock and try the next code')
 return login_status()
def totp_remove():
 with store.connect() as c: c.execute("DELETE FROM login_secrets WHERE kind IN ('totp','password')")
 return login_status()
def password_login(password,code,ip=''):
 """Check password and authenticator code together. Raises Locked while locked out (or while two other checks are running); False for any
 wrong answer, without saying which part."""
 if not _CHECKS.acquire(timeout=CHECK_WAIT): raise Locked(CHECK_WAIT)
 try:
  wait=lockout_seconds(ip)
  if wait: raise Locked(wait)
  was=_password_text(); pw_ok=_password_ok(password); ok=_totp_take(code,burn=pw_ok) and pw_ok   # both checks always run, but only a good password burns the TOTP step
  if ok: clear_failures(ip); _password_move(password,was)
  else: note_failure(ip)
  return ok
 finally: _CHECKS.release()
# ---- passkeys (WebAuthn) -----------------------------------------------------------------------------------------------------------------
def _verify_signature(public_key_der,signature,data):
 key=serialization.load_der_public_key(public_key_der)
 try:
  if isinstance(key,ec.EllipticCurvePublicKey): key.verify(signature,data,ec.ECDSA(hashes.SHA256()))
  elif isinstance(key,rsa.RSAPublicKey): key.verify(signature,data,padding.PKCS1v15(),hashes.SHA256())
  elif isinstance(key,ed25519.Ed25519PublicKey): key.verify(signature,data)
  else: return False
 except InvalidSignature: return False
 return True
def _client_data(raw,kind,challenge):
 data=json.loads(raw)
 if data.get('type')!=kind or data.get('origin')!=ORIGIN or not hmac.compare_digest(str(data.get('challenge','')),challenge): raise ValueError('Passkey response does not match this request')
 if data.get('crossOrigin'): raise ValueError('Passkey response came from another frame')
def passkey_options():
 """Admin: a fresh challenge for registering a passkey in the portal's browser."""
 challenge=b64u(secrets.token_bytes(32)); _put('reg_challenge',dict(c=challenge,exp=time.time()+300))
 # exclude (1.115.0): the passkeys already registered, so a device that holds one says so instead of quietly replacing it
 return dict(challenge=challenge,rp_id=RP_ID,rp_name=store.hub_name(),user_id=b64u(b'ai-hub-operator'),exclude=passkey_allowed())
def passkey_add(label: str,credential_id: str,client_data_json: str,public_key: str='',attestation_object: str=''):
 """Admin: store a passkey the browser just created. The key is read from `attestation_object` (every provider returns it); `public_key` (SPKI from getPublicKey(), which some password managers lack) is only a cross-check."""
 if not isinstance(label,str) or not label.strip() or len(label)>80: raise ValueError('Passkey name required')
 pending=_get('reg_challenge')
 if not pending or pending['exp']<time.time(): raise ValueError('Registration expired; start again')
 with store.connect() as c: c.execute("DELETE FROM login_secrets WHERE kind='reg_challenge'")   # one attempt per challenge
 _client_data(unb64u(client_data_json),'webauthn.create',pending['c'])
 if attestation_object:
  cred,spki=webauthn_cose.key_from_attestation(unb64u(attestation_object),RP_ID)
  if cred!=unb64u(credential_id): raise ValueError('Passkey id does not match its attestation')
  if public_key and unb64u(public_key)!=spki: raise ValueError('Passkey keys disagree')
 elif public_key: spki=unb64u(public_key)
 else: raise ValueError('The browser returned no public key; the passkey cannot be registered')
 serialization.load_der_public_key(spki)
 with store.connect() as c:
  if c.execute('SELECT 1 FROM person_passkeys WHERE cred_id=?',(credential_id.rstrip('='),)).fetchone(): raise ValueError('That passkey signs somebody else in on this hub')   # 1.332.0 (hubstore/person_passkeys.py)
  try: c.execute('INSERT INTO login_passkeys(id,label,cred_id,public_key,created) VALUES(?,?,?,?,?)',(secrets.token_hex(8),label.strip(),credential_id,b64u(spki),time.time()))
  except sqlite3.IntegrityError: raise ValueError('That passkey is already registered')
 return login_status()
def passkey_remove(id: str):
 if passkey_only() and _passkeys_proven()==[id]: raise ValueError('This is the only passkey that has signed in here and the hub is set to passkeys only: sign in with another one first, or turn that off in Settings, Security, Sign-in rules')
 with store.connect() as c: c.execute('DELETE FROM login_passkeys WHERE id=?',(id,))
 return login_status()
def passkey_allowed():
 with store.connect() as c: return [r[0] for r in c.execute('SELECT cred_id FROM login_passkeys')]
def passkey_verify(challenge,credential_id,client_data_json,authenticator_data,signature):
 """True when the assertion is a fresh, user-verified signature by a registered passkey for this hub's origin."""
 try:
  with store.connect() as c: row=c.execute('SELECT * FROM login_passkeys WHERE cred_id=?',(credential_id,)).fetchone()
  if not row: raise ValueError('Unknown passkey')
  raw_client=unb64u(client_data_json); auth=unb64u(authenticator_data)
  _client_data(raw_client,'webauthn.get',challenge)
  if len(auth)<37 or auth[:32]!=hashlib.sha256(RP_ID.encode()).digest(): raise ValueError('Wrong relying party')
  if not auth[32]&1 or not auth[32]&4: raise ValueError('User presence and verification are required')
  if not _verify_signature(unb64u(row['public_key']),unb64u(signature),auth+hashlib.sha256(raw_client).digest()): raise ValueError('Bad signature')
  counter=struct.unpack('>I',auth[33:37])[0]
  if (counter or row['counter']) and counter<=row['counter']: raise ValueError('Passkey counter went backwards (cloned key?)')
  with store.connect() as c: c.execute('UPDATE login_passkeys SET counter=?,last_used=? WHERE id=?',(max(counter,row['counter']),time.time(),row['id']))
 except (ValueError,KeyError,TypeError):  # includes bad base64 and JSON
  return False   # no lockout and no failure count for passkeys: the challenge is single-use and a signature cannot be guessed, so strangers cannot lock the owner out this way
 return True
# ---- status and admin operations ---------------------------------------------------------------------------------------------------------
def _passkeys_proven():
 with store.connect() as c: return [r[0] for r in c.execute('SELECT id FROM login_passkeys WHERE last_used IS NOT NULL')]
def passkey_only():
 """1.282.0: whether the owner's rule turns the password away (hubstore/signin_rules.py). Never while no passkey that has signed in here is
 registered, so a reset, a restored backup or a new passkey that does not work after all leaves the password as the way in."""
 return store.signin_rules()['passkeys_only'] and bool(_passkeys_proven())
def methods():
 """Which sign-in methods currently work. Password needs both the password and a confirmed authenticator app, and no passkeys-only rule."""
 totp=_get('totp'); passkeys=len(passkey_allowed())
 return dict(password=bool(_get('password') and totp and totp['active'] and not passkey_only()),passkey=passkeys>0)
def login_status():
 """Admin: what is enrolled (never a secret)."""
 totp=_get('totp')
 with store.connect() as c: keys=[dict(r) for r in c.execute('SELECT id,label,created,last_used FROM login_passkeys ORDER BY created')]
 return dict(methods=methods(),password_set=_get('password') is not None,totp='active' if totp and totp['active'] else 'pending' if totp else 'none',passkeys=keys,locked_seconds=lockout_seconds(),passkeys_only=passkey_only(),rp_id=RP_ID,origin=ORIGIN)
OPS={'login_status':login_status,'login_password_set':password_set,'login_totp_begin':totp_begin,'login_totp_confirm':totp_confirm,'login_totp_remove':totp_remove,
     'login_passkey_options':passkey_options,'login_passkey_add':passkey_add,'login_passkey_remove':passkey_remove}
