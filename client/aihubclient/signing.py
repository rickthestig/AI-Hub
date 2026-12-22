"""Signed provenance (hub 1.128.0, client aihub-1.61.0): this computer, and each agent on it, signs the save requests it sends to the hub, so the
hub's provenance record for that save can show the agent itself vouched for it, not only that its key was used.

How it works:
- One Ed25519 key per signer: the computer itself ('') and each agent that has its own hub key (claude, codex, ...). The private halves stay in
  signing-keys.json beside the client config (owner-only file, like the config itself); only the public halves go to the hub, through
  signing_key_set, which only the computer's own key may call.
- A save request (checkpoint, patch_files, restore_revision, by /remote/rpc (aihub.py _request) or the MCP bridge (agents.py)) carries the header
  X-AIHub-Signature: v1 <unix seconds> <base64 SSH signature> over "aihub-request-v1\\n<seconds>\\n<sha256 of the body>\\n" in the
  namespace aihub-request: the same SSHSIG format ssh-keygen -Y sign makes, so the hub (hubstore/provenance.py) checks it with standard code.
- Signing never stops a save: any trouble here sends the request unsigned, and the hub's record then says so. A hub that has "require
  signed saves" on refuses an unsigned save from a computer that registered a key, which is the point of that setting.

The client has no packages beyond Python's own, and ssh-keygen is not on every computer (Windows), so Ed25519 is written out here from RFC 8032
section 5.1 (checked against its test vectors in hub_tests/provenance_cases.py). Signing uses the secret scalar in plain Python arithmetic,
which is not constant-time: fine for a key that only vouches for this computer's own save requests, and not meant for anything else.
"""
import base64
import contextlib
import hashlib
import json
import os
import re
import struct
import time

# ---- Ed25519 (RFC 8032, 5.1) ----------------------------------------------------------------------------------------------------------------
_P=2**255-19
_Q=2**252+27742317777372353535851937790883648493
_D=-121665*pow(121666,_P-2,_P)%_P
_I=pow(2,(_P-1)//4,_P)
def _inv(x): return pow(x,_P-2,_P)
def _recover_x(y,sign):
 if y>=_P: return None
 x2=(y*y-1)*_inv(_D*y*y+1)%_P
 if x2==0: return None if sign else 0
 x=pow(x2,(_P+3)//8,_P)
 if (x*x-x2)%_P: x=x*_I%_P
 if (x*x-x2)%_P: return None
 if (x&1)!=sign: x=_P-x
 return x
_GY=4*_inv(5)%_P
_GX=_recover_x(_GY,0)
_G=(_GX,_GY,1,_GX*_GY%_P)
def _add(a,b):
 A=(a[1]-a[0])*(b[1]-b[0])%_P; B=(a[1]+a[0])*(b[1]+b[0])%_P
 C=2*a[3]*b[3]*_D%_P; D=2*a[2]*b[2]%_P
 E,F,G,H=B-A,D-C,D+C,B+A
 return (E*F%_P,G*H%_P,F*G%_P,E*H%_P)
def _mul(s,pt):
 q=(0,1,1,0)
 while s:
  if s&1: q=_add(q,pt)
  pt=_add(pt,pt); s>>=1
 return q
def _encode(pt):
 zi=_inv(pt[2]); x=pt[0]*zi%_P; y=pt[1]*zi%_P
 return int.to_bytes(y|((x&1)<<255),32,'little')
def _decode(b):
 if len(b)!=32: return None
 y=int.from_bytes(b,'little'); sign=y>>255; y&=(1<<255)-1
 x=_recover_x(y,sign)
 return None if x is None else (x,y,1,x*y%_P)
def _equal(a,b): return (a[0]*b[2]-b[0]*a[2])%_P==0 and (a[1]*b[2]-b[1]*a[2])%_P==0
def _h(m): return int.from_bytes(hashlib.sha512(m).digest(),'little')
def _expand(seed):
 if len(seed)!=32: raise ValueError('an Ed25519 private key is 32 bytes')
 h=hashlib.sha512(seed).digest(); a=int.from_bytes(h[:32],'little')
 a&=(1<<254)-8; a|=1<<254
 return a,h[32:]
def ed25519_public(seed):
 """The 32-byte public key of a 32-byte private key (seed)."""
 return _encode(_mul(_expand(seed)[0],_G))
def ed25519_sign(seed,message):
 """The 64-byte Ed25519 signature of message (bytes)."""
 a,prefix=_expand(seed); A=_encode(_mul(a,_G))
 r=_h(prefix+message)%_Q; R=_encode(_mul(r,_G))
 s=(r+_h(R+A+message)*a)%_Q
 return R+int.to_bytes(s,32,'little')
def ed25519_verify(public,message,signature):
 """Whether signature is a valid Ed25519 signature of message by public (used by the tests)."""
 if len(public)!=32 or len(signature)!=64: return False
 A=_decode(public); R=_decode(signature[:32]); s=int.from_bytes(signature[32:],'little')
 if A is None or R is None or s>=_Q: return False
 k=_h(signature[:32]+public+message)%_Q
 return _equal(_mul(s,_G),_add(R,_mul(k,A)))

# ---- SSH signatures (the SSHSIG format of ssh-keygen -Y sign) ---------------------------------------------------------------------------------
REQUEST_NAMESPACE=b'aihub-request'
REQUEST_PREFIX='aihub-request-v1'
HEADER='X-AIHub-Signature'
SAVE_OPS=('checkpoint','patch_files','restore_revision')
def _string(b): return struct.pack('>I',len(b))+b
def public_blob(seed): return _string(b'ssh-ed25519')+_string(ed25519_public(seed))
def public_line(seed): return 'ssh-ed25519 '+base64.b64encode(public_blob(seed)).decode('ascii')
def fingerprint(seed): return 'SHA256:'+base64.b64encode(hashlib.sha256(public_blob(seed)).digest()).decode('ascii').rstrip('=')
def sshsig(seed,message,namespace=REQUEST_NAMESPACE):
 """The raw SSHSIG blob (not armored) of message with this key, hash sha512."""
 signed=b'SSHSIG'+_string(namespace)+_string(b'')+_string(b'sha512')+_string(hashlib.sha512(message).digest())
 sig=_string(b'ssh-ed25519')+_string(ed25519_sign(seed,signed))
 return b'SSHSIG'+struct.pack('>I',1)+_string(public_blob(seed))+_string(namespace)+_string(b'')+_string(b'sha512')+_string(sig)
def request_message(ts,digest): return f'{REQUEST_PREFIX}\n{int(ts)}\n{digest}\n'.encode('ascii')
def header_value(seed,body,now=None,digest=None):
 """The X-AIHub-Signature value for a request body (bytes), or for the SHA-256 (hex) of one that is spooled to a file."""
 ts=int(time.time() if now is None else now)
 digest=digest or hashlib.sha256(body).hexdigest()
 return f'v1 {ts} '+base64.b64encode(sshsig(seed,request_message(ts,digest))).decode('ascii')

# ---- keys on this computer -----------------------------------------------------------------------------------------------------------------
_NAME=re.compile(r'[a-z0-9][a-z0-9._-]{0,39}')
def keys_file(hub): return hub.CONFIG.with_name('signing-keys.json')
def _load_keys(hub):
 path=keys_file(hub)
 try: data=json.loads(path.read_text()) if path.exists() else {}
 except (ValueError,OSError): data={}
 return data if isinstance(data,dict) else {}
def _save_keys(hub,data):
 """Written owner-only, the way the config is: the file holds private keys."""
 path=keys_file(hub); tmp=path.with_name(path.name+'.tmp')
 fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
 with os.fdopen(fd,'w') as f: json.dump(data,f,indent=1)
 with contextlib.suppress(OSError): os.chmod(tmp,0o600)
 os.replace(tmp,path)
def _seed_of(entry):
 try: seed=bytes.fromhex(entry.get('seed','')) if isinstance(entry,dict) else b''
 except ValueError: return None
 return seed if len(seed)==32 else None
def key_for(hub,name,make=False):
 """The private key (32 bytes) that signs for name ('' = the computer), or None. make=True creates one when it is missing."""
 if name and not _NAME.fullmatch(name): return None
 keys=_load_keys(hub); entry=(keys.get('keys') or {}).get(name or '-')
 seed=_seed_of(entry)
 if seed or not make: return seed
 seed=os.urandom(32)
 keys.setdefault('keys',{})[name or '-']={'seed':seed.hex(),'created':int(time.time())}
 _save_keys(hub,keys)
 return seed
def signing_register(hub,force=False):
 """Make a signing key for this computer and for each agent with its own hub key, and register any the hub has not seen with
 signing_key_set (hub 1.128.0). Runs with agent_keys_ensure (enroll, update, each check-in): cheap, since it calls the hub only for a key
 not registered under the computer's current hub key. Only the computer's own key does this. Never raises. Returns the names registered."""
 if getattr(hub,'AGENT_KEY_FOR',''): return []
 try:
  cfg=hub.load(hub.CONFIG); token=cfg.get('token','') if isinstance(cfg.get('token'),str) else ''
  if not token: return []
  keys=_load_keys(hub); now=time.time()
  if not force and now<keys.get('quiet_until',0): return []
  mark=hashlib.sha256(token.encode()).hexdigest()[:16]   # which hub key registered them: a re-paired computer registers again
  agents=cfg.get('agent_keys') if isinstance(cfg.get('agent_keys'),dict) else {}
  done=[]
  for name in ['']+sorted(a for a in agents if _NAME.fullmatch(str(a))):
   seed=key_for(hub,name,make=True); keys=_load_keys(hub); entry=keys['keys'][name or '-']
   if not force and entry.get('registered')==mark: continue
   try: r=hub.api('signing_key_set',_retries=False,_timeout=30,public=public_line(seed),agent=name)
   except RuntimeError as e:
    if 'Unknown operation' in str(e): keys['quiet_until']=now+86400; _save_keys(hub,keys); break   # a hub older than 1.128.0
    hub.log(f'Could not register the signing key for {name or "this computer"}: '+str(e)[:200]); continue
   entry['registered']=mark; entry['fingerprint']=(r or {}).get('fingerprint','') if isinstance(r,dict) else ''
   _save_keys(hub,keys); done.append(name or 'this computer')
  if done: hub.log('AI Hub: signing keys registered for '+', '.join(done))
  return done
 except Exception as e:
  with contextlib.suppress(Exception): hub.log('Could not set up signing keys: '+str(e)[:200])
  return []
def signature_header(hub,body,agent=None,digest=None):
 """{X-AIHub-Signature: ...} for this body signed by the run's own key (its agent's, or the computer's), or {} when there is none or
 anything goes wrong: a save is never held up by signing."""
 try:
  name=getattr(hub,'AGENT_KEY_FOR','') if agent is None else agent
  cfg=hub.load(hub.CONFIG)
  own=(cfg.get('agent_keys') or {}).get(name) if name else None
  if name and not (isinstance(own,dict) and str(own.get('token','')).startswith('aih_')): name=''   # this run signs in with the computer's key
  entry=(_load_keys(hub).get('keys') or {}).get(name or '-')
  if not isinstance(entry,dict) or not entry.get('registered'): return {}
  seed=_seed_of(entry)
  return {HEADER:header_value(seed,None if body is None else bytes(body),digest=digest)} if seed else {}
 except Exception:
  return {}
