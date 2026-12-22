"""Signed provenance (hub 1.128.0, docs/provenance.md): every save carries a signed record of who made it, checked and shown in history.

What a record says. Each revision a save writes (checkpoint, patch_files, restore_revision: every way of saving goes through
hubstore/revisions._commit) gets one record, made inside the save's own transaction by an after-save hook (hubstore/save_hooks.py). Its
statement is canonical JSON with two kinds of facts, kept apart on purpose:
- verified: what the hub itself knows, from the key that signed in: the key and its name (the computer's name for a computer's key), the
  agent its agent key names (hub 1.115.0, never what the caller says), the person behind it on a multi-user hub, whether the key is bound to
  its computer, and how the call came in (mcp, rpc, the portal, or the hub itself).
- reported: what the caller said about itself (the model, the device text, the session, the agent name it gave). Shown, never vouched for.
It also binds the save's content: the SHA-256 of the revision's whole file list, the files added, removed and changed (with a digest over
every change), the summary's hash, and, when the save was merged or restored, from what.

Signed twice:
1. By the hub, always: an Ed25519 key made the first time it is needed, its private half kept sealed with the web token
   (hubstore/sealed.py), so a copy of the database alone cannot sign. The signature is an SSH signature (SSHSIG, namespace
   "aihub-provenance"), so anyone can check an export offline with `ssh-keygen -Y verify`. Rotating the key keeps the old one for checking.
2. By the agent's computer, when its client signs requests (aihub-1.61.0 and later): each save request carries X-AIHub-Signature, an SSH
   signature (namespace "aihub-request") over a timestamp and the SHA-256 of the exact request body, made with a key the computer
   registered for that agent (signing_key_set; only the computer's own key registers keys, never an agent key). The hub checks it against
   the body it received and puts the result in the statement: verified, a bad signature, an unknown key, too old, or none.
A record that cannot be signed (no web token file) is still written and chained, marked unsigned with the reason: provenance never stops a
save. An owner may turn on require_signed: then a computer that has registered a signing key may only save with a good signature from it,
so a stolen computer key alone cannot save as that computer.

Chained per project: each statement names its number in the project (seq) and the hash of the record before it, so a removed or changed
record shows. provenance_verify checks the whole chain, every hub and agent signature, and that each kept revision's files still match the
digest. Revisions saved before this version have no record; they are counted, never treated as a break.

Who sees what: a record is part of its project's history, so any key that may read the project reads its records (provenance,
provenance_verify, provenance_export; an MCP tool too). On a multi-user hub that is the member check, so each person sees the projects they
are in, and their own page lists their own signed saves (me_provenance). The keys and settings are the portal's: owners rotate the hub's
key and change the setting, owners and security admins retire a computer's signing key, auditors read. New tables only; plain SQL that
runs on SQLite and PostgreSQL."""
import base64, contextvars, hashlib, json, re, secrets, struct, threading, time
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.save_hooks import Refused, register_after, register_check

PV_NAMESPACE='aihub-provenance'
PV_REQUEST_NAMESPACE='aihub-request'
PV_REQUEST_PREFIX='aihub-request-v1'
PV_META='provenance'
PV_DEFAULTS=dict(require_signed=False)
PV_SKEW=600            # seconds a request's signature may be old (or ahead of the hub's clock)
PV_PATHS=100           # paths of each kind (added, removed, changed) named in a statement; the digest covers all of them
PV_LIST_MAX=200
PV_EXPORT_MAX=20000
PV_SIGNERS_MAX=24      # live signing keys one computer may hold (itself and its agents)
PV_HEADER_MAX=2048
PV_KINDS=('verified','bad signature','unknown key','too old','none')
# The verified caller of the save being made: (the request's audit record, how it came in). hubweb/audit_web.audited sets it for MCP tools and
# server._rpc_call for /api/rpc and /remote/rpc; a save the hub makes itself has none.
PV_CALLER=contextvars.ContextVar('provenance_caller',default=None)
_PV_LOCK=threading.Lock()
_PV_SIGNERS={}         # key id -> loaded hub signer (the unsealed private key stays in memory only)
_PV_AGENT_RE=re.compile(r'[a-z0-9][a-z0-9._-]{0,39}')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS provenance_keys(id TEXT PRIMARY KEY,public TEXT NOT NULL,fingerprint TEXT NOT NULL,private TEXT NOT NULL,
  created REAL NOT NULL,retired REAL);
 CREATE TABLE IF NOT EXISTS provenance_signers(id TEXT PRIMARY KEY,device TEXT NOT NULL,agent TEXT NOT NULL DEFAULT '',public TEXT NOT NULL,
  fingerprint TEXT NOT NULL,created REAL NOT NULL,retired REAL,retired_why TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS provenance_signers_device ON provenance_signers(device,agent);
 CREATE INDEX IF NOT EXISTS provenance_signers_fp ON provenance_signers(fingerprint);
 CREATE TABLE IF NOT EXISTS provenance_records(project TEXT NOT NULL,revision INTEGER NOT NULL,seq INTEGER NOT NULL,at REAL NOT NULL,
  statement TEXT NOT NULL,hash TEXT NOT NULL,prev TEXT NOT NULL,key_id TEXT NOT NULL DEFAULT '',signature TEXT NOT NULL DEFAULT '',
  unsigned_why TEXT NOT NULL DEFAULT '',agent_state TEXT NOT NULL DEFAULT 'none',person_id TEXT NOT NULL DEFAULT '',device TEXT NOT NULL DEFAULT '',
  agent TEXT NOT NULL DEFAULT '',PRIMARY KEY(project,revision));
 CREATE INDEX IF NOT EXISTS provenance_records_seq ON provenance_records(project,seq);
 CREATE INDEX IF NOT EXISTS provenance_records_person ON provenance_records(person_id,at);
 ''')

# ---- SSH signatures (SSHSIG) ----------------------------------------------------------------------------------------------------------------
def _pv_str(b): return struct.pack('>I',len(b))+b
def _pv_take(buf,i):
 if i+4>len(buf): raise ValueError('cut short')
 n=struct.unpack('>I',buf[i:i+4])[0]; j=i+4+n
 if j>len(buf): raise ValueError('cut short')
 return buf[i+4:j],j
def pv_public_blob(line):
 """The key blob of an OpenSSH public key line ("ssh-ed25519 AAAA... comment"); ValueError unless it is a whole Ed25519 key."""
 if not isinstance(line,str) or len(line)>1000: raise ValueError('public: an OpenSSH public key line')
 parts=line.strip().split()
 if len(parts)<2 or parts[0]!='ssh-ed25519': raise ValueError('public: an Ed25519 key ("ssh-ed25519 AAAA...")')
 try: blob=base64.b64decode(parts[1],validate=True)
 except ValueError: raise ValueError('public: the key is not base64') from None
 try:
  kind,i=_pv_take(blob,0); key,i=_pv_take(blob,i)
 except ValueError: raise ValueError('public: not a whole key') from None
 if kind!=b'ssh-ed25519' or len(key)!=32 or i!=len(blob): raise ValueError('public: not a whole Ed25519 key')
 return blob
def pv_fingerprint(blob): return 'SHA256:'+base64.b64encode(hashlib.sha256(blob).digest()).decode('ascii').rstrip('=')
def pv_armor(blob):
 text=base64.b64encode(blob).decode('ascii')
 return '\n'.join(['-----BEGIN SSH SIGNATURE-----']+[text[i:i+70] for i in range(0,len(text),70)]+['-----END SSH SIGNATURE-----'])+'\n'
def pv_unarmor(text):
 lines=[x.strip() for x in str(text).strip().splitlines()]
 if len(lines)<3 or lines[0]!='-----BEGIN SSH SIGNATURE-----' or lines[-1]!='-----END SSH SIGNATURE-----': raise ValueError('not an armored SSH signature')
 return base64.b64decode(''.join(lines[1:-1]),validate=True)
def _pv_parse(blob):
 if blob[:6]!=b'SSHSIG' or len(blob)<10 or struct.unpack('>I',blob[6:10])[0]!=1: raise ValueError('not an SSH signature')
 i=10; pub,i=_pv_take(blob,i); ns,i=_pv_take(blob,i); _res,i=_pv_take(blob,i); alg,i=_pv_take(blob,i); sig,i=_pv_take(blob,i)
 if i!=len(blob): raise ValueError('extra bytes after the signature')
 salg,j=_pv_take(sig,0); raw,j=_pv_take(sig,j)
 return dict(pub=pub,ns=ns,alg=alg,salg=salg,raw=raw)
def pv_sshsig_verify(blob,message,namespace,public_blob):
 """True when blob (an SSHSIG, unarmored) is an Ed25519 signature of message, in namespace, by the key public_blob."""
 try: p=_pv_parse(blob)
 except (ValueError,struct.error): return False
 h={b'sha512':hashlib.sha512,b'sha256':hashlib.sha256}.get(p['alg'])
 if h is None or p['pub']!=public_blob or p['ns']!=namespace.encode('ascii') or p['salg']!=b'ssh-ed25519': return False
 try:
  kind,i=_pv_take(public_blob,0); key,i=_pv_take(public_blob,i)
  if kind!=b'ssh-ed25519' or len(key)!=32: return False
  signed=b'SSHSIG'+_pv_str(p['ns'])+_pv_str(b'')+_pv_str(p['alg'])+_pv_str(h(message).digest())
  ed25519.Ed25519PublicKey.from_public_bytes(key).verify(p['raw'],signed)
  return True
 except (InvalidSignature,ValueError): return False
def pv_request_message(ts,body_sha256): return f'{PV_REQUEST_PREFIX}\n{int(ts)}\n{body_sha256}\n'.encode('ascii')
def pv_parse_header(value):
 """(timestamp, signature blob) from X-AIHub-Signature ("v1 <unix seconds> <base64 SSHSIG>"), or None when it is not one."""
 if not isinstance(value,str) or len(value)>PV_HEADER_MAX: return None
 parts=value.split()
 if len(parts)!=3 or parts[0]!='v1' or not parts[1].isdigit(): return None
 try: return int(parts[1]),base64.b64decode(parts[2],validate=True)
 except ValueError: return None

# ---- the hub's own key ----------------------------------------------------------------------------------------------------------------------
def _pv_settings(c):
 r=c.execute('SELECT value FROM meta WHERE key=?',(PV_META,)).fetchone()
 try: saved=json.loads(r[0]) if r else {}
 except (TypeError,ValueError): saved={}
 s=dict(PV_DEFAULTS); s.update({k:v for k,v in (saved if isinstance(saved,dict) else {}).items() if k in PV_DEFAULTS})
 return s
def _pv_new_key(c):
 """A new hub signing key, its private half sealed with the web token. SealError (a ValueError) when the token cannot be read."""
 from hubstore.git_sign import Signer
 from hubstore.sealed import seal
 key=ed25519.Ed25519PrivateKey.generate(); signer=Signer(key); kid='pk_'+secrets.token_hex(8)
 raw=key.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption()).hex()
 c.execute('INSERT INTO provenance_keys(id,public,fingerprint,private,created) VALUES(?,?,?,?,?)',(kid,signer.public,signer.fingerprint,seal(raw,'provenance-key:'+kid),time.time()))
 with _PV_LOCK: _PV_SIGNERS[kid]=signer
 return kid,signer
def _pv_open(kid,stored):
 from hubstore.git_sign import Signer
 from hubstore.sealed import unseal
 with _PV_LOCK:
  if kid in _PV_SIGNERS: return _PV_SIGNERS[kid]
 signer=Signer(ed25519.Ed25519PrivateKey.from_private_bytes(bytes.fromhex(unseal(stored,'provenance-key:'+kid))))
 with _PV_LOCK: _PV_SIGNERS[kid]=signer
 return signer
def _pv_current(c,make=True):
 """(key id, signer) of the hub's current key, made when there is none. ValueError (a sealed-secret error) when it cannot be opened or made."""
 r=c.execute('SELECT id,private FROM provenance_keys WHERE retired IS NULL ORDER BY created DESC,id DESC LIMIT 1').fetchone()
 if r: return r['id'],_pv_open(r['id'],r['private'])
 if not make: raise ValueError('The hub has no signing key yet')
 return _pv_new_key(c)
def _pv_keys(c):
 return {r['id']:dict(id=r['id'],public=r['public'],fingerprint=r['fingerprint'],created=r['created'],retired=r['retired'])
  for r in c.execute('SELECT id,public,fingerprint,created,retired FROM provenance_keys ORDER BY created')}

# ---- the agent's signature on its request ---------------------------------------------------------------------------------------------------
def _pv_computer_key(key): return bool(key) and key!='web' and not key.startswith(('oc_','ps_')) and ':' not in key
def _pv_live_signers(c,device,agent):
 return c.execute('SELECT * FROM provenance_signers WHERE device=? AND agent=? AND retired IS NULL ORDER BY created DESC',(device,agent)).fetchall()
def _pv_agent_signature(c,caller,holder,now):
 """What the save's request signature shows: dict(state, ...). state is one of PV_KINDS. Never raises."""
 call=caller[0] if caller else None
 header=getattr(call,'sig','') if call is not None else ''
 if not header: return dict(state='none')
 parsed=pv_parse_header(header)
 hasher=getattr(call,'body',None)
 if not parsed or hasher is None: return dict(state='bad signature',why='The signature header is not one the hub reads')
 ts,blob=parsed; body=hasher.hexdigest()
 out=dict(ts=ts,body=body,signature=base64.b64encode(blob).decode('ascii'))
 try: p=_pv_parse(blob)
 except (ValueError,struct.error): return dict(out,state='bad signature',why='Not an SSH signature')
 fp=pv_fingerprint(p['pub']); out['fingerprint']=fp
 device=(holder or {}).get('key','') or ''; agent=getattr(call,'agent','') or ''
 rows=[r for r in _pv_live_signers(c,device,agent)]+([r for r in _pv_live_signers(c,device,'')] if agent else [])
 row=next((r for r in rows if r['fingerprint']==fp),None)
 if row is None: return dict(out,state='unknown key',why='This computer has not registered that signing key with the hub')
 out.update(signer=row['id'],signer_agent=row['agent'])
 if abs(now-ts)>PV_SKEW: return dict(out,state='too old',why=f'Signed more than {PV_SKEW//60} minutes from the hub\'s clock')
 if not pv_sshsig_verify(blob,pv_request_message(ts,body),PV_REQUEST_NAMESPACE,base64.b64decode(row['public'].split()[1])): return dict(out,state='bad signature',why='The signature does not match the request')
 return dict(out,state='verified')

@register_check
def _pv_require(c,project_id,base_manifest,new_manifest,holder,settings):
 """require_signed: a computer that registered a signing key saves only with a good signature from it (agent keys included)."""
 caller=PV_CALLER.get()
 if not caller or not _pv_settings(c)['require_signed']: return []
 key=(holder or {}).get('key','') or ''
 if not _pv_computer_key(key): return []
 if not c.execute('SELECT 1 FROM provenance_signers WHERE device=? AND retired IS NULL LIMIT 1',(key,)).fetchone(): return []
 got=_pv_agent_signature(c,caller,holder,time.time())
 if got['state']!='verified':
  raise Refused(f"This computer signs its saves, and this save's signature is {'missing' if got['state']=='none' else got['state']}: the hub requires signed saves from it (Settings, Security, Signed provenance). Update its AI Hub client (aihub.py update).",dict(provenance=got['state']))
 return []

# ---- the record ---------------------------------------------------------------------------------------------------------------------------------
def _pv_canon(obj): return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def _pv_changes(old,new):
 added=sorted(set(new)-set(old)); removed=sorted(set(old)-set(new)); changed=sorted(p for p in set(old)&set(new) if old[p]!=new[p])
 lines=[f'+ {p} {new[p]}' for p in added]+[f'- {p} {old[p]}' for p in removed]+[f'~ {p} {old[p]} {new[p]}' for p in changed]
 cap=lambda xs: xs[:PV_PATHS]
 return dict(added=cap(added),removed=cap(removed),changed=cap(changed),counts=[len(added),len(removed),len(changed)],
  digest=hashlib.sha256('\n'.join(sorted(lines)).encode('utf-8')).hexdigest())
def pv_manifest_digest(manifest): return hashlib.sha256(_pv_canon(manifest or {}).encode('utf-8')).hexdigest()
def _pv_verified(c,holder,caller):
 key=(holder or {}).get('key','') or ''
 call=caller[0] if caller else None
 agent=(getattr(call,'agent','') or '') if call is not None else ''
 out=dict(key=key or 'hub',key_label=(holder or {}).get('label','') or ('hub' if not key else ''),via=caller[1] if caller else 'hub',agent=agent)
 if (holder or {}).get('user'): out.update(user=holder['user'],person=holder.get('person',''))
 if _pv_computer_key(key):
  r=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(key,)).fetchone()
  out['bound']=bool(r and r['fingerprint'])
  if agent:
   a=c.execute('SELECT id FROM agent_keys WHERE parent=? AND agent=? AND revoked IS NULL',(key,agent)).fetchone()
   if a: out['agent_key']=a['id']
 return out
@register_after
def _pv_after(c,project_id,revision,old_manifest,new_manifest,holder):
 """Write the revision's signed record, inside the save's transaction. Signing problems leave the record unsigned, never the save refused."""
 now=time.time(); caller=PV_CALLER.get()
 row=c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision=?',(project_id,revision)).fetchone()
 try: meta=json.loads(row[0]) if row else {}
 except (TypeError,ValueError): meta={}
 meta=meta if isinstance(meta,dict) else {}
 head=c.execute('SELECT seq,hash FROM provenance_records WHERE project=? ORDER BY seq DESC LIMIT 1',(project_id,)).fetchone()
 seq=(head['seq'] if head else 0)+1; prev=head['hash'] if head else ''
 try: agent_sig=_pv_agent_signature(c,caller,holder,now)
 except Exception: agent_sig=dict(state='none')
 txt=lambda k,n=200: _cut(str(meta.get(k) or ''),n)
 st=dict(v=1,kind='aihub-provenance',project=project_id,revision=revision,seq=seq,prev=prev,at=round(now,3),
  files=dict(count=len(new_manifest or {}),manifest=pv_manifest_digest(new_manifest)),changes=_pv_changes(old_manifest or {},new_manifest or {}),
  summary=dict(text=txt('summary',300),sha256=hashlib.sha256(str(meta.get('summary') or '').encode('utf-8')).hexdigest()),
  verified=_pv_verified(c,holder,caller),reported={k:txt(k) for k in ('model','device','session') if meta.get(k)},
  agent_signature={k:v for k,v in agent_sig.items() if k!='why'})
 if (holder or {}).get('agent'): st['reported']['agent']=_cut(str(holder['agent']),80)
 for k in ('merged_base','restored_from','restored_files'):
  if meta.get(k) not in (None,''): st[k]=meta[k]
 text=_pv_canon(st); digest=hashlib.sha256(text.encode('utf-8')).hexdigest()
 kid=''; signature=''; why=''
 try:
  kid,signer=_pv_current(c)
  signature=signer.sign(text.encode('utf-8'),PV_NAMESPACE.encode('ascii'))
 except Exception as e:
  kid=''; why=_cut(str(e) or 'The hub could not sign this record',200)
 v=st['verified']
 c.execute('INSERT INTO provenance_records(project,revision,seq,at,statement,hash,prev,key_id,signature,unsigned_why,agent_state,person_id,device,agent) '
  'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(project_id,revision,seq,st['at'],text,digest,prev,kid,signature,why,agent_sig['state'],v.get('user') or '',
  v['key'] if v['key']!='hub' else '',v.get('agent') or ''))

# ---- reading and checking ---------------------------------------------------------------------------------------------------------------------
def _pv_signer_rows(c): return {r['fingerprint']:r for r in c.execute('SELECT * FROM provenance_signers ORDER BY created')}
def _pv_check(c,r,keys,signers,manifest=None,have_manifest=False):
 """One record checked on its own: its hash, the hub's signature, the agent's signature and (when the revision is kept) its files."""
 out=dict(hash='ok' if hashlib.sha256(r['statement'].encode('utf-8')).hexdigest()==r['hash'] else 'changed')
 try: st=json.loads(r['statement'])
 except ValueError: st={}
 out['statement_matches']=bool(st) and st.get('project')==r['project'] and st.get('revision')==r['revision'] and st.get('seq')==r['seq'] and st.get('prev')==r['prev']
 if not r['signature']: out['hub']='unsigned'
 elif r['key_id'] not in keys: out['hub']='unknown key'
 else:
  try: good=pv_sshsig_verify(pv_unarmor(r['signature']),r['statement'].encode('utf-8'),PV_NAMESPACE,base64.b64decode(keys[r['key_id']]['public'].split()[1]))
  except ValueError: good=False
  out['hub']='valid' if good else 'invalid'
 a=st.get('agent_signature') or {}
 state=a.get('state') or 'none'; out['agent']=state
 if state=='verified':
  row=signers.get(a.get('fingerprint',''))
  try: good=bool(row) and pv_sshsig_verify(base64.b64decode(a.get('signature','')),pv_request_message(a.get('ts',0),a.get('body','')),PV_REQUEST_NAMESPACE,base64.b64decode(row['public'].split()[1]))
  except (ValueError,TypeError): good=False
  if not good: out['agent']='invalid'
 if have_manifest: out['files']='pruned' if manifest is None else 'match' if pv_manifest_digest(manifest)==(st.get('files') or {}).get('manifest') else 'differ'
 out['ok']=out['hash']=='ok' and out['statement_matches'] and out['hub']=='valid' and out['agent']!='invalid' and out.get('files') in (None,'match','pruned')
 return out,st
def _pv_view(c,r,keys,signers,manifest=None,have_manifest=False,full=True):
 check,st=_pv_check(c,r,keys,signers,manifest,have_manifest)
 v=st.get('verified') or {}; rep=st.get('reported') or {}; a=st.get('agent_signature') or {}
 out=dict(project=r['project'],revision=r['revision'],seq=r['seq'],at=r['at'],hash=r['hash'],prev=r['prev'],key=keys.get(r['key_id'],{}).get('fingerprint') if r['key_id'] else None,
  unsigned_why=r['unsigned_why'] or None,check=check,who=dict(key_label=v.get('key_label') or None,agent=v.get('agent') or None,person=v.get('person') or None,
  via=v.get('via'),bound=v.get('bound'),model=rep.get('model') or None,device=rep.get('device') or None,session=rep.get('session') or None,said_agent=rep.get('agent') or None),
  agent_signature=dict(state=check['agent'],fingerprint=a.get('fingerprint'),signer_agent=(signers.get(a.get('fingerprint',''))['agent'] if signers.get(a.get('fingerprint','')) else None)),
  changes=dict(added=(st.get('changes') or {}).get('counts',[0,0,0])[0],removed=(st.get('changes') or {}).get('counts',[0,0,0])[1],changed=(st.get('changes') or {}).get('counts',[0,0,0])[2]),
  summary=(st.get('summary') or {}).get('text') or None)
 if full: out.update(statement=r['statement'],signature=r['signature'] or None)
 return out
def pv_brief_for(c,project_id,revisions):
 """{revision: short provenance} for history lists (get_project, file_history), read from the stored columns without checking signatures."""
 revisions=[int(x) for x in revisions if isinstance(x,int)]
 if not revisions: return {}
 out={}
 for i in range(0,len(revisions),500):
  part=revisions[i:i+500]
  for r in c.execute(f"SELECT revision,signature,agent_state,agent FROM provenance_records WHERE project=? AND revision IN ({','.join('?'*len(part))})",(project_id,*part)):
   out[r['revision']]=dict(signed=bool(r['signature']),agent_signed=r['agent_state'],**(dict(agent=r['agent']) if r['agent'] else {}))
 return out
def _pv_manifests(c,project_id,revisions):
 got={}
 for i in range(0,len(revisions),500):
  part=revisions[i:i+500]
  for r in c.execute(f"SELECT revision,manifest FROM checkpoints WHERE project=? AND revision IN ({','.join('?'*len(part))})",(project_id,*part)): got[r['revision']]=json.loads(r['manifest'])
 return got
def _pv_int(v,lo,hi,name):
 if isinstance(v,bool) or not isinstance(v,int) or not lo<=v<=hi: raise ValueError(f'{name} is a whole number from {lo} to {hi}')
 return v
def _pv_project(c,project_id):
 if not isinstance(project_id,str) or not project_id: raise ValueError('project_id: name a project')
 r=c.execute('SELECT id,name,revision FROM projects WHERE id=?',(project_id,)).fetchone()
 if not r: raise KeyError('No such project')
 return r

def provenance(project_id: str,revision: int | None=None,limit: int=20,before: int | None=None):
 """The signed provenance of a project's saves, newest first: for each revision who saved it (what the hub verified from the key: the key's
 name, the agent its agent key names, the person; and, apart, what the caller reported: model, device, session), how many files it added,
 removed and changed, and each record checked on its own (its hash, the hub's signature, the agent's request signature, and whether the
 kept revision's files still match). Pass revision for one record with its full statement and signature; page back with before (the
 lowest revision shown). provenance_verify checks the whole chain."""
 with connect() as c:
  p=_pv_project(c,project_id); keys=_pv_keys(c); signers=_pv_signer_rows(c)
  if revision is not None:
   revision=_pv_int(revision,1,2**31,'revision')
   r=c.execute('SELECT * FROM provenance_records WHERE project=? AND revision=?',(project_id,revision)).fetchone()
   if not r:
    first=c.execute('SELECT MIN(revision) FROM provenance_records WHERE project=?',(project_id,)).fetchone()[0]
    why='saved before signed provenance began on this hub (hub 1.128.0)' if first is None or revision<first else 'it has no record (it may have been copied in by a restore)'
    return dict(project=project_id,revision=revision,record=None,why=f'Revision {revision} has no provenance record: {why}')
   m=_pv_manifests(c,project_id,[revision])
   return dict(project=project_id,name=p['name'],revision=revision,record=_pv_view(c,r,keys,signers,m.get(revision),True,True),hub_keys=list(keys.values()))
  limit=_pv_int(limit,1,PV_LIST_MAX,'limit')
  where,args='project=?',[project_id]
  if before is not None: where+=' AND revision<?'; args.append(_pv_int(before,1,2**31,'before'))
  rows=c.execute(f'SELECT * FROM provenance_records WHERE {where} ORDER BY revision DESC LIMIT ?',(*args,limit)).fetchall()
  m=_pv_manifests(c,project_id,[r['revision'] for r in rows])
  out=[_pv_view(c,r,keys,signers,m.get(r['revision']),True,False) for r in rows]
  total=c.execute('SELECT COUNT(*) FROM provenance_records WHERE project=?',(project_id,)).fetchone()[0]
 return dict(project=project_id,name=p['name'],records=out,total=total,more=len(out)==limit,before=out[-1]['revision'] if out else None)

def provenance_verify(project_id: str):
 """Check a project's whole provenance chain: every record in order (none missing, each naming the hash of the one before), every hub and
 agent signature, and that each kept revision's files still match the digest its record signed. ok, how many records were checked, the first
 problem if any, the newest record's hash (to copy somewhere else), and the revisions with no record (saved before this version, or copied in
 by a restore: listed, not counted as a break)."""
 with connect() as c:
  _pv_project(c,project_id); keys=_pv_keys(c); signers=_pv_signer_rows(c)
  prev=''; expect=1; checked=0; problems=[]; counts=dict(signed=0,unsigned=0,agent_verified=0); last=None; after=0
  while True:
   rows=c.execute('SELECT * FROM provenance_records WHERE project=? AND seq>? ORDER BY seq LIMIT 1000',(project_id,after)).fetchall()
   if not rows: break
   m=_pv_manifests(c,project_id,[r['revision'] for r in rows])
   for r in rows:
    check,st=_pv_check(c,r,keys,signers,m.get(r['revision']),True)
    why=None
    if r['seq']!=expect: why=f'record {expect} is missing (a record was removed)'
    elif r['prev']!=prev: why='it does not follow the record before it (a record was removed or changed)'
    elif check['hash']!='ok' or not check['statement_matches']: why='its statement was changed after it was signed'
    elif check['hub']=='invalid': why='the hub\'s signature does not match it'
    elif check['hub']=='unknown key': why='it names a hub key this hub does not have'
    elif check['agent']=='invalid': why='the agent\'s signature in it does not check'
    elif check.get('files')=='differ': why='the revision\'s files no longer match what was signed'
    if why and len(problems)<20: problems.append(dict(revision=r['revision'],seq=r['seq'],why=why))
    if check['hub']=='valid': counts['signed']+=1
    else: counts['unsigned']+=1
    if check['agent']=='verified': counts['agent_verified']+=1
    prev=r['hash']; expect=r['seq']+1; checked+=1; after=r['seq']; last=r
  revs=[x[0] for x in c.execute('SELECT revision FROM checkpoints WHERE project=? ORDER BY revision',(project_id,))]
  recorded={x[0] for x in c.execute('SELECT revision FROM provenance_records WHERE project=?',(project_id,))}
  first=min(recorded) if recorded else None
  before=[x for x in revs if first is None or x<first]; missing=[x for x in revs if first is not None and x>first and x not in recorded]
 return dict(project=project_id,ok=not problems,checked=checked,problems=problems,counts=counts,
  head=dict(revision=last['revision'],seq=last['seq'],hash=last['hash']) if last else None,
  before_provenance=dict(count=len(before),newest=before[-1] if before else None),unrecorded=missing[:200],unrecorded_count=len(missing),
  note='Unsigned records (the hub could not open its key when they were made) are chained but not signed.' if counts['unsigned'] else None)

def _pv_allowed(keys,signers,labels):
 lines=[f'aihub-hub namespaces="{PV_NAMESPACE}" {k["public"].split()[0]} {k["public"].split()[1]}' for k in keys.values()]
 for r in signers.values():
  who=re.sub(r'[^A-Za-z0-9._@-]+','-',(labels.get(r['device'],r['device'])+('-'+r['agent'] if r['agent'] else '')))[:80] or 'computer'
  lines.append(f'{who} namespaces="{PV_REQUEST_NAMESPACE}" {r["public"].split()[0]} {r["public"].split()[1]}')
 return '\n'.join(lines)+'\n'
def provenance_export(project_id: str):
 """A project's provenance as evidence (JSON): every record oldest first with its statement and the hub's SSH signature, the hub's public
 keys, the computers' registered signing keys, an allowed_signers file for `ssh-keygen -Y verify`, the chain check, and the SHA-256 of the
 export itself. Each record checks offline: save its statement (exactly, no newline added) and its signature, then run
 ssh-keygen -Y verify -f allowed_signers -I aihub-hub -n aihub-provenance -s record.sig < record.json"""
 check=provenance_verify(project_id)
 with connect() as c:
  p=_pv_project(c,project_id); keys=_pv_keys(c); signers=_pv_signer_rows(c)
  labels={r['id']:r['label'] for r in c.execute('SELECT id,label FROM tokens')}
  rows=c.execute('SELECT * FROM provenance_records WHERE project=? ORDER BY seq LIMIT ?',(project_id,PV_EXPORT_MAX+1)).fetchall()
 cut=len(rows)>PV_EXPORT_MAX; rows=rows[:PV_EXPORT_MAX]
 data=dict(made=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),project=project_id,name=p['name'],count=len(rows),cut=cut,
  hub_keys=list(keys.values()),signers=[dict(id=r['id'],computer=labels.get(r['device'],r['device']),agent=r['agent'] or None,public=r['public'],
  fingerprint=r['fingerprint'],created=r['created'],retired=r['retired']) for r in signers.values()],allowed_signers=_pv_allowed(keys,signers,labels),
  chain=dict(ok=check['ok'],checked=check['checked'],head=check['head'],problems=check['problems']),
  how=('Each record: statement is canonical JSON (sorted keys, no spaces); hash is its SHA-256; prev is the hash of the record before it in '
   'this project; signature is an SSH signature of the statement (namespace aihub-provenance) by the hub key in hub_keys. agent_signature in '
   'a statement is the agent computer\'s SSH signature (namespace aihub-request) of "aihub-request-v1\\n<ts>\\n<body>\\n", body being the '
   'SHA-256 of the save request the hub received.'),
  records=[dict(revision=r['revision'],seq=r['seq'],hash=r['hash'],prev=r['prev'],key=(keys.get(r['key_id']) or {}).get('fingerprint'),statement=r['statement'],signature=r['signature'] or None,
   unsigned_why=r['unsigned_why'] or None) for r in rows])
 text=json.dumps(data,indent=1,ensure_ascii=False)
 return dict(name=f"provenance-{project_id}-{time.strftime('%Y%m%d-%H%M%S',time.gmtime())}.json",count=len(rows),cut=cut,
  sha256=hashlib.sha256(text.encode('utf-8')).hexdigest(),text=text)

# ---- a computer's signing keys (the client registers them) ----------------------------------------------------------------------------------
def signing_key_set(device_id,public,agent=''):
 """Device (the computer's own key, never an agent key: server.py refuses it): register the Ed25519 public key this computer signs its save
 requests with, for itself (agent '') or for one of its agents. It replaces that agent's earlier key here, which is kept for checking old
 records. The same key again changes nothing. Returns its id and fingerprint."""
 if not _pv_computer_key(device_id if isinstance(device_id,str) else ''): raise ValueError("Only a computer's own key registers signing keys")
 if agent is None: agent=''
 if not isinstance(agent,str): raise ValueError('agent: a short agent name, or empty for the computer itself')
 agent=agent.strip().lower()
 if agent and not _PV_AGENT_RE.fullmatch(agent): raise ValueError('agent: a short name such as claude, codex or opencode (letters, digits, . _ -)')
 blob=pv_public_blob(public); fp=pv_fingerprint(blob); line='ssh-ed25519 '+base64.b64encode(blob).decode('ascii')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  live=_pv_live_signers(c,device_id,agent)
  same=next((r for r in live if r['fingerprint']==fp),None)
  if same: return dict(id=same['id'],agent=agent,fingerprint=fp,created=same['created'],changed=False)
  others=c.execute('SELECT COUNT(DISTINCT agent) FROM provenance_signers WHERE device=? AND agent<>? AND retired IS NULL',(device_id,agent)).fetchone()[0]
  if others>=PV_SIGNERS_MAX: raise ValueError(f'A computer registers signing keys for at most {PV_SIGNERS_MAX} agents')
  c.execute("UPDATE provenance_signers SET retired=?,retired_why='replaced' WHERE device=? AND agent=? AND retired IS NULL",(now,device_id,agent))
  sid='sk_'+secrets.token_hex(8)
  c.execute('INSERT INTO provenance_signers(id,device,agent,public,fingerprint,created) VALUES(?,?,?,?,?,?)',(sid,device_id,agent,line,fp,now))
 return dict(id=sid,agent=agent,fingerprint=fp,created=now,changed=True)
def _pv_signers_move(c,old,new):
 """key_hygiene._retire_in: a computer's replaced key retires; its signing keys now belong to the new key."""
 c.execute('UPDATE provenance_signers SET device=? WHERE device=?',(new,old))

# ---- the portal: keys and the setting ---------------------------------------------------------------------------------------------------------
def provenance_settings():
 """Admin (portal): signed provenance's setting, the hub's signing keys (public halves and fingerprints; the current one first), every
 computer's registered signing keys, how many records the hub keeps and how many carry a verified agent signature, and an allowed_signers
 file for checking exports offline."""
 with connect() as c:
  s=_pv_settings(c); keys=_pv_keys(c)
  labels={r['id']:r['label'] for r in c.execute('SELECT id,label FROM tokens')}
  signers=[dict(id=r['id'],key=r['device'],computer=labels.get(r['device'],'(removed key)'),agent=r['agent'] or None,fingerprint=r['fingerprint'],
   public=r['public'],created=r['created'],retired=r['retired'],retired_why=r['retired_why'] or None) for r in c.execute('SELECT * FROM provenance_signers ORDER BY retired IS NOT NULL,device,agent,created DESC')]
  n=c.execute("SELECT COUNT(*),SUM(CASE WHEN signature<>'' THEN 1 ELSE 0 END),SUM(CASE WHEN agent_state='verified' THEN 1 ELSE 0 END),MIN(at) FROM provenance_records").fetchone()
  allowed=_pv_allowed(keys,_pv_signer_rows(c),labels)
  try:
   from hubstore.sealed import _seal_key
   _seal_key(); can_sign=True
  except Exception: can_sign=False
 current=next((k for k in sorted(keys.values(),key=lambda k:-k['created']) if not k['retired']),None)
 return dict(s,current=current,hub_keys=sorted(keys.values(),key=lambda k:-k['created']),signers=signers,records=n[0] or 0,signed=n[1] or 0,
  agent_verified=n[2] or 0,since=n[3],can_sign=can_sign,allowed_signers=allowed)
def provenance_settings_set(require_signed: bool | None=None):
 """Owner (portal): require_signed: a computer that has registered a signing key may only save with a good signature from it (an older
 client, or a stolen computer key used elsewhere, is refused). Computers that never registered a key, apps and the portal are not affected."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  s=_pv_settings(c)
  if require_signed is not None:
   if not isinstance(require_signed,bool): raise ValueError('require_signed is true or false')
   s['require_signed']=require_signed
  c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(PV_META,json.dumps(s,sort_keys=True)))
 return provenance_settings()
def provenance_key_rotate():
 """Owner (portal): make a new hub signing key for the records from now on. The old key retires but stays, so older records still check."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('UPDATE provenance_keys SET retired=? WHERE retired IS NULL',(time.time(),))
  kid,signer=_pv_new_key(c)
 return dict(provenance_settings(),rotated=dict(id=kid,fingerprint=signer.fingerprint))
def provenance_signer_retire(id: str):
 """Owner or security admin (portal): retire a computer's signing key (lost or no longer trusted). Saves signed with it from now on show
 "unknown key"; records it signed before still check. The computer registers a new key the next time its client runs."""
 if not isinstance(id,str) or not id.startswith('sk_'): raise ValueError('Name a signing key')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT retired FROM provenance_signers WHERE id=?',(id,)).fetchone()
  if not r: raise KeyError('No such signing key')
  if not r['retired']: c.execute("UPDATE provenance_signers SET retired=?,retired_why='retired in the portal' WHERE id=?",(time.time(),id))
 return provenance_settings()

# ---- a person's own page --------------------------------------------------------------------------------------------------------------------------
def provenance_mine(user,before=None,limit=50):
 """A person's own signed saves (any of their keys), newest first: project, revision, when, the agent, and the stored signature states."""
 limit=_pv_int(limit,1,PV_LIST_MAX,'limit')
 with connect() as c:
  where,args='person_id=?',[user]
  if before is not None: where+=' AND at<?'; args.append(float(before))
  rows=c.execute(f'SELECT project,revision,at,signature,agent_state,agent,statement FROM provenance_records WHERE {where} ORDER BY at DESC LIMIT ?',(*args,limit)).fetchall()
  names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}
 out=[]
 for r in rows:
  try: st=json.loads(r['statement'])
  except ValueError: st={}
  out.append(dict(project=r['project'],project_name=names.get(r['project'],r['project']),revision=r['revision'],at=r['at'],signed=bool(r['signature']),
   agent_signed=r['agent_state'],agent=r['agent'] or None,computer=(st.get('verified') or {}).get('key_label') or None,model=(st.get('reported') or {}).get('model') or None,
   summary=(st.get('summary') or {}).get('text') or None))
 return dict(records=out,more=len(out)==limit,before=out[-1]['at'] if out else None)
