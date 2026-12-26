"""FIPS mode (hub 1.281.0, docs/fips.md): run the hub's cryptography in a FIPS 140-validated OpenSSL module, and say honestly whether it does.

Two different things, kept apart here and in everything the hub shows:
- approved algorithms: AES, SHA-2, HMAC, PBKDF2, ECDSA and so on, whoever computes them;
- a validated module: the exact build of a library that NIST's CMVP tested and gave a certificate. Only that counts for SC-13.
The ordinary image uses approved algorithms almost everywhere and no validated module. The FIPS image (deploy/fips/Dockerfile) carries the OpenSSL FIPS
provider built from the validated source, turns it on for every program in the container (OPENSSL_CONF) and sets AI_HUB_FIPS=1.

What AI_HUB_FIPS=1 does (enforced()):
- the hub starts only when Python's own OpenSSL and the cryptography package's are the same library and both use only the FIPS provider: a hub that
  was told to run in FIPS mode never runs without it;
- random values for keys, tokens, salts and nonces come from the module's generator (secrets.* is pointed at it) instead of the kernel's;
- a new password is kept with PBKDF2-HMAC-SHA-256, since scrypt is not approved and the module refuses it (hubweb/login_creds.py);
- what the hub encrypts is written with AES-256-CCM. AES-GCM is approved for encrypting only when the module makes the nonce itself, and the
  cryptography package hands it one from outside. Opening AES-GCM values from before is approved, so nothing has to be rewritten to switch;
- what cannot be done with approved algorithms is refused in words: Web Push alerts to phones (RFC 8291 fixes AES-GCM with a derived nonce), carrying
  a conversation between computers (X25519) and md5 sign-in to PostgreSQL.
Without it nothing changes, except that this version can also read what a hub in FIPS mode wrote, so going back works.

This module never says the hub is compliant or certified: that is an assessor's word about a whole system. It opens no database when imported, because
hubstore/offsite_crypt.py (used without the hub by deploy/restore_backup.py) imports it."""
import base64, ctypes, os, random, secrets, ssl

FIPS_ENV='AI_HUB_FIPS'
FIPS_PREPARE='fips_prepare'   # meta row: '1' while the owner gets a hub ready before switching images
# The OpenSSL FIPS providers with an active FIPS 140-3 certificate, as NIST's CMVP pages showed them on 2026-12-24: version -> (certificate, active until).
FIPS_CERTIFICATES={'3.5.9':('5586','2031-11-12'),'3.1.2':('4985','2030-03-10')}
FIPS_PROVIDER='OpenSSL FIPS Provider'
CCM_MARK='c2.'   # in front of a value sealed with AES-256-CCM; '.' is not in base64, so no AES-GCM value can start with it
PBKDF2_ROUNDS=600_000
_ON=[False]      # the random source is in place

class FipsError(RuntimeError):
 """The hub was told to run in FIPS mode and cannot."""
class FipsRefused(ValueError):
 """Something that has no approved algorithm was asked of a hub in FIPS mode."""

def enforced(): return os.environ.get(FIPS_ENV,'').strip().lower() in ('1','on','true','yes')
def refuse(what):
 """Raise for something that cannot be done with approved algorithms, when the hub runs in FIPS mode."""
 if enforced(): raise FipsRefused(f'{what} (this hub runs in FIPS mode: docs/fips.md)')

# ---- the module --------------------------------------------------------------------------------------------------------------------------
class _Param(ctypes.Structure):   # OSSL_PARAM
 _fields_=[('key',ctypes.c_char_p),('data_type',ctypes.c_uint),('data',ctypes.c_void_p),('data_size',ctypes.c_size_t),('return_size',ctypes.c_size_t)]
_INT,_UTF8,_OCTETS,_UTF8_PTR=1,4,5,6
_LIB=[None]
def _lib():
 """The very libcrypto that Python's hashlib and ssl use, found through hashlib's own extension."""
 if _LIB[0] is None:
  import _hashlib
  lib=ctypes.CDLL(getattr(_hashlib,'__file__',None))
  for name,res,args in (('OSSL_PROVIDER_available',ctypes.c_int,[ctypes.c_void_p,ctypes.c_char_p]),('OSSL_PROVIDER_try_load',ctypes.c_void_p,[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_int]),
    ('OSSL_PROVIDER_unload',ctypes.c_int,[ctypes.c_void_p]),('OSSL_PROVIDER_get_params',ctypes.c_int,[ctypes.c_void_p,ctypes.POINTER(_Param)]),
    ('EVP_KDF_fetch',ctypes.c_void_p,[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_char_p]),('EVP_KDF_free',None,[ctypes.c_void_p]),('EVP_KDF_CTX_new',ctypes.c_void_p,[ctypes.c_void_p]),
    ('EVP_KDF_CTX_free',None,[ctypes.c_void_p]),('EVP_KDF_derive',ctypes.c_int,[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_size_t,ctypes.POINTER(_Param)])):
   f=getattr(lib,name); f.restype=res; f.argtypes=args
  _LIB[0]=lib
 return _LIB[0]
def _provider():
 """(name, version, running) of the FIPS provider loaded in this process, or None when there is none."""
 try:
  lib=_lib()
  if not lib.OSSL_PROVIDER_available(None,b'fips'): return None
  p=lib.OSSL_PROVIDER_try_load(None,b'fips',1)
  if not p: return None
  try:
   name=ctypes.c_char_p(); version=ctypes.c_char_p(); status=ctypes.c_int(0)
   params=(_Param*4)(_Param(b'name',_UTF8_PTR,ctypes.addressof(name),0,0),_Param(b'version',_UTF8_PTR,ctypes.addressof(version),0,0),
    _Param(b'status',_INT,ctypes.addressof(status),ctypes.sizeof(status),0),_Param(None,0,None,0,0))
   if not lib.OSSL_PROVIDER_get_params(p,params): return None
   text=lambda v:(v.value or b'').decode('utf-8','replace')
   return text(name),text(version),bool(status.value)
  finally: lib.OSSL_PROVIDER_unload(p)
 except (OSError,AttributeError,TypeError): return None
def module_state():
 """What does the cryptography in this process, from the process itself: python and package (OpenSSL's own words for each), same (one library),
 active (both use only the FIPS provider), provider and version (what the loaded module calls itself), certificate and until (when that name and
 version is one NIST lists), and problems: why it is not in FIPS mode, in plain words. It reports; it proves nothing about how the module was built."""
 problems=[]; python=ssl.OPENSSL_VERSION; package=''; py_on=pk_on=False
 try:
  import _hashlib
  py_on=bool(_hashlib.get_fips_mode())
 except Exception: pass
 try:
  from cryptography.hazmat.backends.openssl import backend
  from cryptography.hazmat.bindings._rust import openssl as rust
  package=backend.openssl_version_text(); pk_on=bool(rust.is_fips_enabled())
 except Exception: pass
 same=package==python; found=_provider()
 if not found: problems.append('No FIPS provider is loaded')
 elif not found[2]: problems.append('The FIPS provider is loaded but did not pass its own tests')
 if not py_on: problems.append('Python\'s OpenSSL also takes algorithms from outside a FIPS provider')
 if not pk_on: problems.append('The cryptography package\'s OpenSSL also takes algorithms from outside a FIPS provider')
 if not same: problems.append(f'The cryptography package brings an OpenSSL of its own ({package or "unknown"}), not the system\'s ({python})')
 name,version=(found[0],found[1]) if found else ('','')
 cert=FIPS_CERTIFICATES.get(version) if name==FIPS_PROVIDER else None
 return dict(python=python,package=package,same=same,active=not problems,provider=name,version=version,certificate=cert[0] if cert else '',until=cert[1] if cert else '',problems=problems)

# ---- starting in FIPS mode ---------------------------------------------------------------------------------------------------------------
class _ModuleRandom(random.SystemRandom):
 """SystemRandom's interface over the module's generator (RAND_bytes)."""
 def randbytes(self,n): return ssl.RAND_bytes(n) if n else b''
 def getrandbits(self,k):
  if k<0: raise ValueError('number of bits must be non-negative')
  n=(k+7)//8; return int.from_bytes(self.randbytes(n),'big')>>(n*8-k)
 def random(self): return (int.from_bytes(self.randbytes(7),'big')>>3)*2**-53
def _module_random():
 """Point the secrets module at the FIPS module's generator, for every token, key, salt and nonce this process makes from here on."""
 r=_ModuleRandom()
 secrets._sysrand=r; secrets.randbits=r.getrandbits; secrets.choice=r.choice; secrets.SystemRandom=_ModuleRandom
 secrets.token_bytes=lambda nbytes=None: r.randbytes(32 if nbytes is None else nbytes)
def start():
 """Called before the hub touches its data (hubstore/settings.py). Does nothing on a hub that is not told to run in FIPS mode; raises FipsError
 on one that is and cannot, so it never runs quietly without the module."""
 if _ON[0] or not enforced(): return
 s=module_state()
 if not s['active']: raise FipsError(f'{FIPS_ENV} is set, but this hub does not run in FIPS mode, so it does not start: '+'; '.join(s['problems'])+'. Use the image from deploy/fips/Dockerfile, or take the setting away (docs/fips.md)')
 _module_random(); _ON[0]=True

# ---- sealing values ----------------------------------------------------------------------------------------------------------------------
def box_seal(key,data,aad):
 """Encrypt bytes for one purpose (aad); returns text. AES-256-GCM as always, or in FIPS mode AES-256-CCM with CCM_MARK in front."""
 from cryptography.hazmat.primitives.ciphers.aead import AESCCM, AESGCM
 nonce=secrets.token_bytes(12)
 if enforced(): return CCM_MARK+base64.urlsafe_b64encode(nonce+AESCCM(key).encrypt(nonce,data,aad)).decode('ascii')
 return base64.urlsafe_b64encode(nonce+AESGCM(key).encrypt(nonce,data,aad)).decode('ascii')
def box_open(key,text,aad):
 """Open what box_seal made, on this hub or any other, in FIPS mode or not. Raises when it was changed, or is not for this key or purpose."""
 from cryptography.hazmat.primitives.ciphers.aead import AESCCM, AESGCM
 box=AESGCM
 if text.startswith(CCM_MARK): box=AESCCM; text=text[len(CCM_MARK):]
 raw=base64.urlsafe_b64decode(text.encode('ascii'))
 if len(raw)<28: raise ValueError('too short')
 return box(key).decrypt(raw[:12],raw[12:],aad)
def hkdf(secret,salt,info,length=32):
 """HKDF-SHA256. In FIPS mode the module derives the key as one service (EVP_KDF); otherwise the cryptography package does. The answer is the same."""
 if enforced(): return _module_hkdf(secret,salt,info,length)
 from cryptography.hazmat.primitives import hashes
 from cryptography.hazmat.primitives.kdf.hkdf import HKDF
 return HKDF(algorithm=hashes.SHA256(),length=length,salt=salt,info=info).derive(secret)
def _module_hkdf(secret,salt,info,length):
 lib=_lib(); out=ctypes.create_string_buffer(length); keep=[]
 def param(name,kind,value):
  buf=ctypes.create_string_buffer(value,len(value)); keep.append(buf)
  return _Param(name,kind,ctypes.addressof(buf),len(value),0)
 kdf=lib.EVP_KDF_fetch(None,b'HKDF',None)   # the process takes algorithms from the FIPS provider only (start)
 if not kdf: raise FipsError('The FIPS module offers no HKDF')
 ctx=lib.EVP_KDF_CTX_new(kdf)
 try:
  params=(_Param*5)(param(b'digest',_UTF8,b'SHA256'),param(b'key',_OCTETS,secret),param(b'salt',_OCTETS,salt),param(b'info',_OCTETS,info),_Param(None,0,None,0,0))
  if not ctx or lib.EVP_KDF_derive(ctx,out,length,params)!=1: raise FipsError('The FIPS module did not derive the key')
  return out.raw
 finally: lib.EVP_KDF_CTX_free(ctx); lib.EVP_KDF_free(kdf)

# ---- what the owner sees -----------------------------------------------------------------------------------------------------------------
def fips_preparing(c):
 r=c.execute('SELECT value FROM meta WHERE key=?',(FIPS_PREPARE,)).fetchone()
 return bool(r and r[0]=='1')
def _count(c,sql):
 try: return c.execute(sql).fetchone()[0]
 except Exception: return 0
def _short_token():
 try:
  with open(os.environ.get('WEB_TOKEN_FILE','/run/secrets/web_token'),encoding='utf-8') as f: return len(f.read().strip())<14
 except (OSError,ValueError): return False
def fips_status():
 """Admin (portal): whether the hub runs in FIPS mode, on which module, and what would stop working or has to be done first. mode: on (the hub was
 told to, and does) or off. module: see module_state. preparing: the password moves to PBKDF2 at the next sign-in with it. password: none, scrypt
 or pbkdf2. before: what to do before switching, stops: what does not work in FIPS mode and is in use here. Never returns a key or a secret."""
 import json
 from hubstore.db import connect
 with connect() as c:
  prep=fips_preparing(c); passkeys=_count(c,'SELECT count(*) FROM login_passkeys')
  try: r=c.execute("SELECT data FROM login_secrets WHERE kind='password'").fetchone()
  except Exception: r=None
  password='none' if not r else 'pbkdf2' if json.loads(r[0]).get('kdf')=='pbkdf2-sha256' else 'scrypt'
  push=_count(c,"SELECT count(*) FROM notify_targets WHERE kind='push'")+_count(c,"SELECT count(*) FROM notify_person_targets WHERE kind='push'")
  carry=_count(c,'SELECT count(*) FROM conv_carry_keys')
 before=[]; stops=[]
 if _short_token(): before.append('The web token is shorter than 14 characters. That is too little for an approved key derivation, though the hub would still run. After a change of the token, stored secrets for other services (webhooks, Git, chat and more) must be entered again: read "If the web token is lost or replaced" in docs/encryption.md first.')
 if password=='scrypt':
  before.append('Your password is kept with scrypt, which a FIPS module refuses. Press Get ready, then sign in once with your password. From then on a hub older than 1.281.0 does not take it.'
   +('' if passkeys else ' Do this before you switch: you have no passkey, so you could not sign in afterwards.'))
 if push: stops.append(f'Alerts to {push} phone{"" if push==1 else "s"} or browser{"" if push==1 else "s"} (Web Push has no approved form). Chat, webhook and desktop alerts go on.')
 if carry: stops.append(f'Carrying a conversation to another computer ({carry} computer{" accepts" if carry==1 else "s accept"} it now).')
 return dict(mode='on' if enforced() else 'off',module=module_state(),preparing=prep,password=password,passkeys=passkeys,before=before,stops=stops)
def fips_prepare(on: bool=True):
 """Admin (portal, fresh sign-in): get the hub ready for FIPS mode, or stop. While on, the next right sign-in with the password keeps it again with
 PBKDF2, and a new password is kept that way. Everybody goes on signing in as before, on either image."""
 if not isinstance(on,bool): raise ValueError('on must be true or false')
 from hubstore.db import connect
 with connect() as c: c.execute('INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(FIPS_PREPARE,'1' if on else '0'))
 return fips_status()
