"""Signatures on the client that this hub hands out (hub 1.283.0, client aihub-1.100.0; docs/signed-updates.md, client/aihubclient/update_signing.py).

The hub hands out the program that runs on every computer. A computer can be told to take it only when a key of its owner's signed it, a key this hub never
has. The hub's part is small: it keeps the signatures (client_signature_put, by a computer's own key), gives them out (client_signatures), and knows which
computers wait for one (what they say in device_info: update_keys), so that a round of updates waits for it as well (client_rounds.py) and an alert says so.
Nothing here decides anything for a computer: each checks every signature by itself, and the hub cannot switch that off there."""
import base64, hashlib, json, re, struct, time
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ed25519
from hubstore.db import connect
from hubstore.formats import _info
from hubstore.lookups import _key_person
from hubstore.settings import UPDATE_SEEN_DAYS

CS_NAMESPACE='aihub-client-update'
CS_KEEP=6            # signatures kept for one key: the newest
CS_KEYS_MAX=20       # keys of one person (or the hub's own computers) that may have signatures here
CS_STATEMENT_MAX=400000
CS_SK='sk-ssh-ed25519@openssh.com'
CS_HOW='run aihub.py signed-updates sign on the computer with your key'
with connect() as c:
 c.execute("""CREATE TABLE IF NOT EXISTS client_signatures(fingerprint TEXT NOT NULL,made INTEGER NOT NULL,who TEXT NOT NULL DEFAULT '',device TEXT NOT NULL,key TEXT NOT NULL,version TEXT NOT NULL,
  files TEXT NOT NULL,statement TEXT NOT NULL,signature TEXT NOT NULL,at REAL NOT NULL,PRIMARY KEY(who,fingerprint,made))""")

def _cs_take(b,i):
 n=struct.unpack('>I',b[i:i+4])[0]
 if i+4+n>len(b): raise ValueError('cut short')
 return b[i+4:i+4+n],i+4+n
def cs_key(line):
 """(the key's line without its comment, blob, the 32 bytes, the application of a security key or None) of an OpenSSH public key line."""
 parts=line.strip().split() if isinstance(line,str) and len(line)<=2000 else []
 try:
  if len(parts)<2 or parts[0] not in ('ssh-ed25519',CS_SK): raise ValueError
  blob=base64.b64decode(parts[1],validate=True); kind,i=_cs_take(blob,0); raw,i=_cs_take(blob,i); app=None
  if parts[0]==CS_SK: app,i=_cs_take(blob,i)
  if kind.decode('ascii')!=parts[0] or len(raw)!=32 or i!=len(blob): raise ValueError
 except (ValueError,struct.error): raise ValueError('key: an OpenSSH public key that starts with ssh-ed25519 or '+CS_SK) from None
 return parts[0]+' '+base64.b64encode(blob).decode('ascii'),blob,raw,app
def cs_fingerprint(blob): return 'SHA256:'+base64.b64encode(hashlib.sha256(blob).digest()).decode('ascii').rstrip('=')
def cs_verify(line,message,armored):
 """Whether armored (ssh-keygen -Y sign) is this key's signature of message in the namespace of client updates."""
 try:
  _,blob,raw,app=cs_key(line); lines=[x.strip() for x in str(armored).strip().splitlines()]
  if len(lines)<3 or lines[0]!='-----BEGIN SSH SIGNATURE-----' or lines[-1]!='-----END SSH SIGNATURE-----': return False
  sig=base64.b64decode(''.join(lines[1:-1]),validate=True)
  if sig[:6]!=b'SSHSIG' or struct.unpack('>I',sig[6:10])[0]!=1: return False
  i,part=10,[]
  for _ in range(5): got,i=_cs_take(sig,i); part.append(got)
  h={b'sha512':hashlib.sha512,b'sha256':hashlib.sha256}.get(part[3])
  if i!=len(sig) or part[0]!=blob or part[1]!=CS_NAMESPACE.encode() or h is None: return False
  signed=b'SSHSIG'+b''.join(struct.pack('>I',len(x))+x for x in (part[1],part[2],part[3],h(message).digest()))
  kind,j=_cs_take(part[4],0); one,j=_cs_take(part[4],j); rest=part[4][j:]
  if kind!=_cs_take(blob,0)[0] or (len(rest)!=5 or not rest[0]&1 if app is not None else rest): return False
  if app is not None: signed=hashlib.sha256(app).digest()+rest+hashlib.sha256(signed).digest()
  ed25519.Ed25519PublicKey.from_public_bytes(raw).verify(one,signed); return True
 except (InvalidSignature,ValueError,struct.error): return False

def _cs_now():
 """{name: SHA-256} of the client files as this hub hands them out."""
 from hubweb.clients import client_files   # hubweb imports store; here, not at the top
 return {n:f['sha256'] for n,f in client_files()['files'].items()}
def _cs_digest(files): return hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
def client_signature_put(device_id,key,statement,signature):
 """Device (a computer's own key): keep the signature that its owner's key made of the client this hub carries now (aihub.py signed-updates sign). The hub refuses one that does
 not fit; every computer checks it again by itself."""
 if not isinstance(statement,str) or len(statement)>CS_STATEMENT_MAX or not isinstance(signature,str) or len(signature)>4000: raise ValueError('statement and signature: as aihub.py signed-updates sign sends them')
 line,blob,_,_=cs_key(key)
 if not cs_verify(line,statement.encode('utf-8'),signature): raise ValueError('That signature does not fit the key')
 try: st=json.loads(statement); made=st['made']; files=st['files']; version=str(st['client'])
 except (ValueError,TypeError,KeyError): raise ValueError('statement: as aihub.py signed-updates sign makes it') from None
 now=time.time(); fp=cs_fingerprint(blob)
 if not isinstance(files,dict) or not isinstance(made,int) or isinstance(made,bool) or not 0<made<now+86400: raise ValueError('The time of that signature cannot be right: look at the clock of the computer that signs')
 if files!=_cs_now(): raise ValueError('The hub carries another client by now than the one you signed. Look at it again: aihub.py signed-updates sign')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); who=_key_person(c,device_id)
  mine=[r[0] for r in c.execute('SELECT DISTINCT fingerprint FROM client_signatures WHERE who=?',(who,)).fetchall()]
  if fp not in mine and len(mine)>=CS_KEYS_MAX: raise ValueError(f'At most {CS_KEYS_MAX} keys sign here')
  c.execute("""INSERT INTO client_signatures(fingerprint,made,who,device,key,version,files,statement,signature,at) VALUES(?,?,?,?,?,?,?,?,?,?)
   ON CONFLICT(who,fingerprint,made) DO UPDATE SET device=excluded.device,version=excluded.version,files=excluded.files,statement=excluded.statement,signature=excluded.signature,at=excluded.at""",
   (fp,made,who,device_id,line,version[:40],_cs_digest(files),statement,signature,now))
  c.execute('DELETE FROM client_signatures WHERE who=? AND fingerprint=? AND made NOT IN (SELECT made FROM client_signatures WHERE who=? AND fingerprint=? ORDER BY made DESC LIMIT ?)',(who,fp,who,fp,CS_KEEP))
  # a computer that was asked before the signature was there, and said so, is asked again
  c.execute("DELETE FROM client_round_keys WHERE who=? AND state='left' AND note LIKE '%signed%'",(who,))
 return dict(fingerprint=fp,client=version,made=made)
def client_signatures(device_id,keys: list | None=None):
 """Device: the newest signatures by these keys (fingerprints) that computers of the same person, or of the hub's owner, put here, with their statements; without keys, which keys signed: {signatures, keys}."""
 if keys is not None and (not isinstance(keys,list) or len(keys)>50 or not all(isinstance(k,str) and re.fullmatch(r'SHA256:[A-Za-z0-9+/]{43}',k) for k in keys)): raise ValueError('keys: up to 50 fingerprints')
 with connect() as c:
  who=_key_person(c,device_id)
  rows=[dict(r) for r in c.execute("SELECT * FROM client_signatures WHERE who IN (?,'') ORDER BY made DESC",(who,)).fetchall()]
  names={r['id']:r['label'] for r in c.execute('SELECT id,label FROM tokens').fetchall()} if keys is None else {}
 if keys is None:
  out={}
  for r in rows:
   if r['who']==who: out.setdefault(r['fingerprint'],dict(fingerprint=r['fingerprint'],key=r['key'],client=r['version'],at=r['at'],computer=names.get(r['device'],'a computer that is gone')))
  return dict(signatures=[],keys=list(out.values()))
 return dict(signatures=[dict(key=r['key'],statement=r['statement'],signature=r['signature'],client=r['version'],made=r['made']) for r in rows if r['fingerprint'] in keys][:CS_KEEP*2],keys=[])
def cs_wants(info):
 """The fingerprints a computer takes its client from, by its own word; [] when it asks for no signature."""
 return [k for k in str(info.get('update_keys') or '').split(',') if k]
def cs_signed(c,who,wants):
 """Whether one of these keys signed the client that this hub carries now."""
 if not wants: return True
 rows=c.execute(f"SELECT files FROM client_signatures WHERE who IN (?,'') AND fingerprint IN ({','.join('?'*len(wants[:8]))})",(who,*wants[:8])).fetchall()
 return bool(rows) and _cs_digest(_cs_now()) in {r[0] for r in rows}
def cs_waiting(c,who,latest,version_of):
 """The names of this person's (or, '', the hub's own) computers with an older client that wait for a signature."""
 out={}
 for r in c.execute("SELECT id,label,info FROM tokens WHERE enrolled IS NOT NULL AND restricted IS NULL AND last_seen>=? AND (expires IS NULL OR expires=0 OR expires>?) AND info LIKE '%\"update_keys\"%' ORDER BY label,id",(time.time()-UPDATE_SEEN_DAYS*86400,time.time())).fetchall():
  info=_info(r['info'])
  if _key_person(c,r['id'])==who and version_of(info.get('client') or '')<version_of(latest) and not info.get('client_pin') and info.get('updates')!='off' and not cs_signed(c,who,cs_wants(info)): out[r['label']]=1
 return list(out)
def cs_counts(c,now):
 """(computers that ask for a signature, with every client on them; all) of those seen lately, for the compliance report."""
 pcs={}
 for r in c.execute("SELECT id,fingerprint,info FROM tokens WHERE enrolled IS NOT NULL AND last_seen>=? AND substr(id,1,3) NOT IN ('oc_','ps_')",(now-UPDATE_SEEN_DAYS*86400,)).fetchall(): pcs.setdefault(r['fingerprint'] or r['id'],[]).append(bool(cs_wants(_info(r['info']))))
 return sum(all(x) for x in pcs.values()),len(pcs)
def cs_forget_person(c,user): c.execute('DELETE FROM client_signatures WHERE who=?',(user,))
