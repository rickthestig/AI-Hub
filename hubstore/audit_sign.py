"""Signed audit entries (hub 1.284.0; docs/signed-audit-trail.md): somebody who can change the database, but does not have the hub's web token, cannot
rewrite the audit trail without it showing.

The trail's entries are chained (hubstore/audit_trail.py), and whoever can write to the database could rebuild that chain. So each entry also carries this
hub's signature of its hash: Ed25519, with a key made the first time it is needed. Its private half is sealed with the web token (hubstore/sealed.py),
which is not in the database, a backup or a project. A key counts as this hub's only when its private half opens with that token. Signed the same way:
- the start (meta audit_trail_signing): how far the trail had come when signing began, and where it started then. The entries before it have no signature
  of their own; the first signed one follows them in the chain.
- the anchor (meta audit_trail_anchor): the last entry that the hub itself removed for its age.
- the limits (meta audit_trail_limits): how long entries are kept, as the owner set it in the portal. When the database says something else, the hub removes
  nothing until the owner sets it again.
- the hub's own last check (meta audit_trail_check).
- the mark (audit-mark.json in the data folder, not in the database): how far the trail had come, the start and the limits, a few seconds old at most.

Before it writes an entry the hub looks whether the newest one it wrote, the start and the limits are as it left them (in memory, or after a restart from
the mark). If not, that itself becomes an entry (audit_trail_rewritten) and an alert, and the hub goes on. A restored backup looks the same, and the entry
says so. Once a day the hub checks the whole trail by itself. Nothing here keeps an entry from being written: what cannot be signed is written without a
signature, and the check says which ones those are.

What this cannot show: a change by somebody who has the web token as well; the database and the mark put back to the same older copy while the hub is off;
entries of the last seconds before a hub that broke off (a hub that is stopped writes the mark); and, while the hub is off, everything about signing taken out at once, the
mark included: the hub then begins again with another key, which the panel shows with its date. Copies sent to a syslog server or a webhook carry the
signatures too, and are the record such a person cannot reach."""
import base64, hashlib, json, os, secrets, threading, time
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
from hubstore.db import connect
from hubstore.settings import DATA

AS_START='audit_trail_signing'      # meta rows
AS_CHECK='audit_trail_check'
AS_LIMITS='audit_trail_limits'
AS_ANCHOR='audit_trail_anchor'
AS_OP='audit_trail_rewritten'       # the entry that says something was changed
AS_MARK=DATA/'audit-mark.json'
AS_CHECK_EVERY=86400                # seconds between the hub's own checks of the whole trail
AS_TOLD=7*86400                     # how long an alert about entries without a good signature, or a changed trail, stays
AS_SHUT=300                         # seconds before a key that did not open is tried again
AS_LATER='A backup that was put back looks like this too. Copies sent to a syslog server or a webhook show what was there.'
_LOCK=threading.RLock()
_OPEN={}                            # key id -> (its row's sealed text, the private key or None when it does not open, when it was tried)
_SIGNER=[None]                      # (key id, private key) this process signs with
_SEEN=[None]                        # (id, hash) of the newest entry this hub knows it wrote
_BEGUN=[None]                       # the start as its row's text
_MARK=dict(read=False,state='',head=None)   # state: ok, none (no file), first (none yet: signing has just begun) or strange (not this hub's own)
_CHECKED=[None]                     # what the last whole check in this process went through: signatures up to there are not worked out again
_LIMITS=[None]                      # the limits as their row's text: a row signed earlier does not count again
_ANCHOR=[None]                      # (id, hash) of the newest entry this process removed for its age
_UNSAID=[None]                      # what was wrong, when the database did not keep the entry that says so: (when, words)
_ONCE=set()                         # looks that failed and were said, in this process
_FILE=threading.Lock()              # one writer of the mark's file
_LAST=[None]                        # the last check by the hub itself, in this process
AS_FAULTS=[0,'']                    # times that signing or looking failed since the hub started, and the last reason
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS audit_trail_keys(id TEXT PRIMARY KEY,public TEXT NOT NULL,private TEXT NOT NULL,created REAL NOT NULL)')
def _fault(e): AS_FAULTS[0]+=1; AS_FAULTS[1]=type(e).__name__

# ---- keys and signatures ------------------------------------------------------------------------------------------------------------------
def as_canonical(v): return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def as_entry_message(id,hash): return f'aihub-audit-entry-v1\n{id}\n{hash}\n'.encode('utf-8')
def as_message(kind,v): return (f'aihub-audit-{kind}-v1\n'+as_canonical({k:x for k,x in v.items() if k!='sig'})+'\n').encode('utf-8')
def as_fingerprint(public):
 """A key as people compare it: SHA256:… of the public key's 32 bytes."""
 try: return 'SHA256:'+base64.b64encode(hashlib.sha256(base64.b64decode(public)).digest()).decode('ascii').rstrip('=')
 except ValueError: return 'not a key'
def _public(key): return base64.b64encode(key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)).decode('ascii')
def as_verify(public,message,sig):
 """Whether sig (base64) is this public key's (base64) signature of message."""
 try: ed25519.Ed25519PublicKey.from_public_bytes(base64.b64decode(public,validate=True)).verify(base64.b64decode(sig,validate=True),message); return True
 except Exception: return False   # a wrong signature, not base64, or a module without Ed25519
def _opened(kid,stored):
 """The private key of a row, or None when it does not open with this hub's web token."""
 from hubstore.sealed import unseal   # here: sealed comes later in store.MODULES
 with _LOCK:
  had=_OPEN.get(kid); now=time.monotonic()
  if had and had[0]==stored and (had[1] or now-had[2]<AS_SHUT): return had[1]
  try: key=ed25519.Ed25519PrivateKey.from_private_bytes(bytes.fromhex(unseal(stored,'audit-key:'+kid)))
  except Exception: key=None
  _OPEN[kid]=(stored,key,now); return key
def _rows(c):
 """Every key row, newest first, also when one holds bytes that are no text."""
 try: return [dict(r) for r in c.execute('SELECT id,public,private FROM audit_trail_keys ORDER BY created DESC,id DESC').fetchall()]
 except Exception:
  return [{k:bytes.fromhex(r[i]).decode('utf-8','replace') for i,k in enumerate(('id','public','private'))} for r in c.execute('SELECT hex(id),hex(public),hex(private) FROM audit_trail_keys ORDER BY created DESC').fetchall()]
def _find(c):
 """(key id, private key) of the newest row that opens, or None."""
 for r in _rows(c):
  key=_opened(r['id'],r['private'])
  if key and _public(key)==r['public']: return r['id'],key
def _signer(c,make=True):
 """The key to sign with: this process's, the newest row that opens, or a new one. Raises when there is no web token to seal one with."""
 from hubstore.sealed import seal
 s=_SIGNER[0]
 if s and c.execute('SELECT public FROM audit_trail_keys WHERE id=?',(s[0],)).fetchone(): return s
 found=_find(c)
 if found: _SIGNER[0]=found; return found
 if not make: return None
 kid,key=s or ('ak_'+secrets.token_hex(8),ed25519.Ed25519PrivateKey.generate())   # a row that was taken away comes back
 raw=key.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption()).hex()
 c.execute('INSERT INTO audit_trail_keys(id,public,private,created) VALUES(?,?,?,?)',(kid,_public(key),seal(raw,'audit-key:'+kid),time.time()))
 return kid,key
def _sign(c,message,make=True):
 """'<key id>:<signature>', or '' when the hub cannot sign now: nothing waits for a signature."""
 try:
  s=_signer(c,make)
  return s[0]+':'+base64.b64encode(s[1].sign(message)).decode('ascii') if s else ''
 except Exception as e:
  if type(e).__name__!='SealError': _fault(e)   # no web token: said in the panel, not a fault
  return ''
def _keys(c):
 """{key id: (public, whether it is this hub's)}."""
 out={}
 for r in _rows(c):
  key=_opened(r['id'],r['private']); out[r['id']]=(r['public'],bool(key) and _public(key)==r['public'])
 s=_SIGNER[0]
 if s: out[s[0]]=(_public(s[1]),True)
 return out
def _of(c,kind,v):
 """Whose signature a signed row carries: ours, other (it fits a key in the database that does not open here) or bad."""
 try: return _of_(c,kind,v)
 except Exception: return 'bad'   # not even a row that can be read
def _of_(c,kind,v):
 kid,_,raw=str(v.get('sig') or '').partition(':'); r=c.execute('SELECT public,private FROM audit_trail_keys WHERE id=?',(kid,)).fetchone(); s=_SIGNER[0]
 if s and s[0]==kid: public,ours=_public(s[1]),True
 elif r: key=_opened(kid,r['private']); public,ours=r['public'],bool(key) and _public(key)==r['public']
 else: return 'bad'
 return 'bad' if not as_verify(public,as_message(kind,v),raw) else 'ours' if ours else 'other'

# ---- rows of meta ---------------------------------------------------------------------------------------------------------------------------
def _raw(c,name):
 """The text of a row, None when there is none, '' when it is no text at all."""
 try: r=c.execute('SELECT value FROM meta WHERE key=?',(name,)).fetchone()
 except Exception:
  if c.execute('SELECT 1 FROM meta WHERE key=?',(name,)).fetchone(): return ''
  raise
 return r[0] if r else None
def _dict(text):
 try: v=json.loads(text) if text else {}
 except Exception: v={}   # not JSON, or nested without end
 return v if isinstance(v,dict) else {}
def _put(c,name,v): c.execute('INSERT OR REPLACE INTO meta VALUES(?,?)',(name,v if isinstance(v,str) else json.dumps(v,sort_keys=True)))
def _whole(v): return isinstance(v,int) and not isinstance(v,bool) and v>=0
def as_anchor_of(c):
 """The anchor, {} when there is none or it is no anchor at all (then the chain does not fit, and the check says so)."""
 a=_dict(_raw(c,AS_ANCHOR)); return a if _whole(a.get('id')) and isinstance(a.get('hash'),str) else {}
def _start(text):
 v=_dict(text); a=v.get('anchor')
 return v if _whole(v.get('id')) and isinstance(v.get('hash'),str) and isinstance(v.get('at'),(int,float)) and isinstance(a,list) and len(a)==2 else {}
def _start_of(c):
 """(the start's text, the start, whose it is: ours, other, bad or none)."""
 text=_raw(c,AS_START)
 if text is None: return None,{},'none'
 v=_start(text); return text,v,_of(c,'start',v) if v else 'bad'
def _plain(c):
 """(kept days, most entries) as the settings in the database say them, within what the portal allows. Never raises over what they hold."""
 from hubstore.audit_trail import AT_DEFAULTS, AT_LIMITS
 v=_dict(_raw(c,'audit_trail'))
 return tuple(min(max(v[k],AT_LIMITS[k][0]),AT_LIMITS[k][1]) if _whole(v.get(k)) else AT_DEFAULTS[k] for k in ('keep_days','max_rows'))
def _signed_limits(c):
 """(the text, the limits) that this hub signed last, from the database or, when that has none or an earlier one, from memory; (None, {}) without."""
 best=(None,{})
 for text in (_raw(c,AS_LIMITS),_LIMITS[0]):
  v=_dict(text)
  if _whole(v.get('keep_days')) and _whole(v.get('max_rows')) and isinstance(v.get('at'),(int,float)) and v['at']>best[1].get('at',0) and _of(c,'limits',v)=='ours': best=(text,v)
 return best
def as_limits(c):
 """(kept days, most entries) that a prune goes by, or None when the settings in the database are not what the owner set in the portal."""
 plain=_plain(c)
 if _raw(c,AS_START) is None and _BEGUN[0] is None: return plain   # nothing signed yet: as it always was
 v=_signed_limits(c)[1]; return plain if v and (v['keep_days'],v['max_rows'])==plain else None
def as_limits_known(c):
 """The signed limits as settings, for a change that names only one of them; {} when nothing was signed."""
 return {k:v for k,v in _signed_limits(c)[1].items() if k in ('keep_days','max_rows')}
def as_limits_set(c,days,rows):
 """The owner set how long entries are kept (audit_trail_settings_set), or the hub begins to sign. Returns the text for as_limits_took."""
 at=max(round(time.time(),3),float(_signed_limits(c)[1].get('at',0))+0.001); v=dict(keep_days=days,max_rows=rows,at=at); v['sig']=_sign(c,as_message('limits',v))
 if not v['sig']: return None
 text=json.dumps(v,sort_keys=True); _put(c,AS_LIMITS,text); return text
def as_limits_took(text):
 """After the commit."""
 if text: _LIMITS[0]=text; _MARK['head']=None

# ---- the mark beside the database ----------------------------------------------------------------------------------------------------------
def _mark(c):
 """Read the mark once, when this process first looks: what it says goes into memory when it carries this hub's own signature."""
 if _MARK['read']: return   # no lock: this runs for every entry
 with _LOCK:
  if _MARK['read']: return
  state='none'; d={}
  try: d=_dict(AS_MARK.read_text(encoding='utf-8')); state='strange'
  except FileNotFoundError: pass
  except (OSError,ValueError): state='strange'
  if _whole(d.get('id')) and isinstance(d.get('hash'),str) and _of(c,'mark',d)=='ours':
   state='ok'
   if _SEEN[0] is None: _SEEN[0]=(d['id'],d['hash'])
   if _BEGUN[0] is None and isinstance(d.get('start'),str): _BEGUN[0]=d['start']
   if _LIMITS[0] is None and isinstance(d.get('limits'),str): _LIMITS[0]=d['limits']
  _MARK.update(read=True,state=state)
def audit_mark_tick():
 """Write the mark when there are new entries. Run every few seconds by the background audit thread, and when the hub stops."""
 seen=_SEEN[0]
 if not seen or seen==_MARK['head']: return False
 with connect() as c:
  if as_wrong(c): return False   # the next entry says so first
  text,_,whose=_start_of(c)
  if whose not in ('ours','other'): return False
  d=dict(v=1,id=seen[0],hash=seen[1],at=round(time.time(),3),start=text,limits=_signed_limits(c)[0]); d['sig']=_sign(c,as_message('mark',d),make=False)
 if not d['sig']: return False
 with _FILE:
  tmp=AS_MARK.with_name(AS_MARK.name+'.new')
  with open(os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600),'w',encoding='utf-8') as f: f.write(json.dumps(d,indent=1)); f.flush(); os.fsync(f.fileno())
  os.replace(tmp,AS_MARK); _MARK.update(read=True,state='ok',head=seen)
 return True

# ---- writing entries (hubstore/audit_trail.py) ----------------------------------------------------------------------------------------------
def as_wrong(c):
 """'' while the trail is as this hub left it; else what is not, in words. Never raises."""
 return ' '.join(w for w in _wrong(c) if w)
def _look(c,name,f):
 """One look; one that fails is itself something to say, once."""
 try: out=f(c); _ONCE.discard(name); return out
 except Exception as e:
  _fault(e)
  if name in _ONCE: return ''
  return f'The hub could not look at {name} ({type(e).__name__}), so it cannot say whether that is as it left it.'
def _once(c,words):
 """Something the hub cannot put right by itself is said once a week, not with every entry."""
 return '' if any(words in str(_dict(r[0]).get('why')) for r in _recent(c)) else words
def _recent(c): return c.execute('SELECT detail FROM audit_trail WHERE at>=? AND op=?',(time.time()-AS_TOLD,AS_OP)).fetchall()
def _mine(a): m=_ANCHOR[0]; return bool(m) and (a.get('id'),a.get('hash'))==(m['id'],m['hash'])
def _gone(c):
 """The newest entry this hub knows of is no longer there: why, or ''."""
 seen=_SEEN[0]
 if not seen: return ''
 r=c.execute('SELECT hash FROM audit_trail WHERE id=?',(seen[0],)).fetchone()
 if r: return '' if r[0]==seen[1] else f'Entry {seen[0]} is not the one this hub wrote: the trail was rewritten. '+AS_LATER
 a=as_anchor_of(c)
 if a.get('id',-1)>=seen[0] and (_mine(a) or _of(c,'anchor',a)=='ours'): return ''   # removed for its age, by the hub
 return f'The trail had come to entry {seen[0]}, and that entry is gone: the newest entries were removed. '+AS_LATER
def _begun(c):
 text=_raw(c,AS_START)
 if _BEGUN[0] is not None: return '' if text==_BEGUN[0] else 'The note of when signing began was changed or taken away, and is put back.'
 if _start_of(c)[2] in ('ours','other') or (text is None and not c.execute('SELECT 1 FROM audit_trail_keys LIMIT 1').fetchone()): return ''
 return _once(c,'Signing had begun before, and the note of when is gone.')
def _marked(c):
 if _MARK['state']!='strange' and not (_MARK['state']=='none' and _raw(c,AS_START) is not None): return ''
 words=f'The mark that the hub keeps beside its database (audit-mark.json) is {"gone" if _MARK["state"]=="none" else "not this hub’s own"}, so it cannot say whether the newest entries are all there. A hub that was moved, put back from a backup, given a new web token or that takes over as the standby looks like this too.'
 try: able=bool(_signer(c,make=False))
 except Exception: able=False
 return words if able else _once(c,words)   # without a key no new mark can be written: say it once a week, not at every start
def _limited(c):
 if as_limits(c): return ''
 return _once(c,'How long entries are kept was changed in the database and not in the portal, or cannot be read with this web token. No old entry is removed until you set it again under Settings, Security, Audit trail.')
def _wrong(c):
 _look(c,'the mark',_mark); gone=_look(c,'the newest entry',_gone)
 return [gone,'' if gone else _look(c,'the note of when signing began',_begun),_look(c,'the mark\'s own word',_marked),_look(c,'how long entries are kept',_limited),'' if gone or not _UNSAID[0] else _UNSAID[0][1]]
def as_settle(c):
 """After the entry that says what was wrong, in the same transaction: put back what can be put back. as_wrote takes it up once it is committed."""
 try:
  if _gone(c): return   # an older copy of all of it
  if _BEGUN[0] is not None and _raw(c,AS_START)!=_BEGUN[0]: _put(c,AS_START,_BEGUN[0])
  text=_signed_limits(c)[0]
  if text and _raw(c,AS_LIMITS)!=text: _put(c,AS_LIMITS,text)
 except Exception as e: _fault(e)
def as_begin(c,head):
 """The first time the hub can sign: say, signed, how far the trail had come. head: (id, hash) of its newest entry."""
 try:
  _mark(c)
  if _raw(c,AS_START) is not None and (_BEGUN[0] is not None or _start_of(c)[2] in ('ours','other')): return
  a=as_anchor_of(c); v=dict(id=head[0],hash=head[1],at=round(time.time(),3),anchor=[a.get('id',0),a.get('hash','')]); v['sig']=_sign(c,as_message('start',v))
  if v['sig']:
   _put(c,AS_START,v); as_limits_set(c,*_plain(c))
   if _MARK['state']=='none': _MARK['state']='first'   # this process writes the first mark (as_wrote)
 except Exception as e: _fault(e)
def as_entry(c,id,hash): return _sign(c,as_entry_message(id,hash))
def as_anchor(c,anchor): return dict(anchor,sig=_sign(c,as_message('anchor',{k:v for k,v in anchor.items() if k!='sig'})))
def as_anchored(anchor):
 """After the commit."""
 _ANCHOR[0]=anchor
 if anchor.get('again'): _BEGUN[0]=None; _MARK['head']=None   # as_again: read the new start with the next entry
def as_again(c,anchor):
 """After a new web token the start carries a key that does not open here. Once everything up to it has gone, the hub signs a new one, from the anchor."""
 _,s,whose=_start_of(c)
 if whose!='other' or anchor['id']<s['id']: return False
 v=dict(id=anchor['id'],hash=anchor['hash'],at=round(time.time(),3),anchor=[anchor['id'],anchor['hash']]); v['sig']=_sign(c,as_message('start',v))
 if v['sig']: _put(c,AS_START,v)
 return bool(v['sig'])
def as_foreign(c,a,days):
 """What a new anchor has to go on saying: [id, when] of entries that something other than this hub removed before, or None; and whether that is new."""
 f=(_ANCHOR[0] if _mine(a) else a).get('foreign'); fresh=False
 if a and _raw(c,AS_START) is not None and _of(c,'anchor',a)!='ours' and [a['id'],a['hash']]!=(_start_of(c)[1].get('anchor') or []) and not _mine(a): f=[a['id'],round(time.time())]; fresh=True
 good=isinstance(f,list) and len(f)==2 and all(_whole(x) for x in f) and time.time()-f[1]<days*86400; return (f if good else None),fresh
def as_stored(c,row):
 """Whether the database kept an entry as it was written (a trigger in it could drop one)."""
 r=c.execute('SELECT hash FROM audit_trail WHERE id=?',(row['id'],)).fetchone(); return bool(r) and r[0]==row['hash']
def as_wrote(row):
 """After the commit, and before another entry can be written: an entry that was rolled back was never there. row: with told (what was wrong and was said
 with it) and lost (what the database did not keep)."""
 if row.get('lost'): _UNSAID[0]=(time.time(),row['lost']); return   # said again with the next entry, and by the alert until then
 _SEEN[0]=(row['id'],row['hash'])
 try:
  told=row.get('told')
  if told:
   _UNSAID[0]=None; _ONCE.update(n for n in ('the mark','the mark\'s own word','the newest entry','the note of when signing began','how long entries are kept') if f'could not look at {n} (' in told)
  if told or _BEGUN[0] is None:
   with connect() as c:
    text,_,whose=_start_of(c); _BEGUN[0]=text if whose in ('ours','other') else None
    _LIMITS[0]=_signed_limits(c)[0]   # the newest of the two: a row from before does not count again
   if told: _MARK.update(state='ok',head=None)
  if _MARK['state']!='ok' and _BEGUN[0] is not None: _MARK['state']='ok'; audit_mark_tick()   # the first one at once
 except Exception as e: _fault(e)

# ---- checking ------------------------------------------------------------------------------------------------------------------------------
class Look:
 """The signatures of one walk through the trail (audit_trail.at_check), entry by entry."""
 def __init__(self,c,anchor):
  self.keys=_keys(c); text,s,whose=_start_of(c); self.start=s if whose in ('ours','other') else {}; self.none=[0,0,0]; self.strange=[0,0,0]; self.signed=0; self.notes=[]
  self.first=self.end=self.last=None; self.early=0; self.sum=hashlib.sha256(); self.before=_CHECKED[0]; self.trust=True; self.used={}
  self.since=self.start.get('id')
  if whose=='bad' or (_BEGUN[0] is not None and text!=_BEGUN[0]): self.notes.append('the note of when signing began is not the hub\'s own')
  if whose=='other': self.notes.append('the note of when signing began carries a key that does not open here')
  if anchor and self.since is not None and [anchor['id'],anchor['hash']]!=self.start['anchor'] and _of(c,'anchor',anchor)!='ours': self.notes.append(f'the entries up to {anchor["id"]} were not removed by this hub, or by an older version of it, or before it got a new web token')
  elif anchor.get('foreign'): self.notes.append(f'the entries up to {anchor["foreign"][0]} were not removed by this hub, or by an older version of it, or before it got a new web token')
 def entry(self,r):
  """'' or why this entry's signature is wrong. A wrong one is a break; none at all, or one by a key that is not this hub's, is counted."""
  id,sig=r['id'],r['sig']; b=self.before
  if self.first is None:
   self.first=id
   if not b or b['first']!=id: self.trust=False
  if self.since is not None and id==self.since and r['hash']!=self.start['hash']: return 'the entries up to here were changed after signing began'
  if self.trust and id>b['last']:   # the part this process checked before must be the same, to the letter
   self.trust=False
   if (self.last,self.sum.hexdigest())!=(b['hash'],b['sum']): raise Again
  if not sig:
   if self.since is not None and id>self.since: _count(self.none,id)
  else:
   kid,_,raw=sig.partition(':'); public,ours=self.keys.get(kid,('',False))
   if public and not self.trust and not as_verify(public,as_entry_message(id,r['hash']),raw): return 'its signature does not fit (the entry or its signature was changed)'
   if public and ours: self.signed+=1
   else: _count(self.strange,id)
   self.used[kid]=public
   if self.since is not None and id<=self.since: self.early=self.early or id
  self.last=r['hash']; self.sum.update(f'{id}:{sig}\n'.encode('utf-8')); self.end=id
  return ''
 def result(self,ok):
  """What the portal shows: state signed, partly (something has no good signature), broken or none (nothing is signed yet)."""
  if ok and self.trust and self.first is not None and (self.end,self.last,self.sum.hexdigest())!=(self.before['last'],self.before['hash'],self.before['sum']): raise Again
  if ok and self.first is not None: _CHECKED[0]=dict(first=self.first,last=self.end,hash=self.last,sum=self.sum.hexdigest())
  gap=lambda n: dict(count=n[0],first=n[1],last=n[2]) if n[0] else None
  fps=sorted({as_fingerprint(p) for k,p in self.used.items() if p and not self.keys[k][1]}); words=list(self.notes)
  if self.early: words.append(f'entry {self.early} is signed, and the database says that signing began after entry {self.since}')
  if self.since is None and (self.signed or self.strange[0]) and not words: words.append('the note of when signing began is gone')
  if self.none[0]: words.append(_n(self.none)+' without a signature')
  if self.strange[0]: words.append(_n(self.strange)+' signed with a key that does not open here'+(' ('+', '.join(fps[:3])+')' if fps else ''))
  state='broken' if not ok else 'partly' if words else 'none' if self.since is None else 'signed'
  return dict(state=state,since=self.start.get('at'),start=self.since,signed=self.signed,without=gap(self.none),strange=gap(self.strange),words='; '.join(words))
class Again(Exception):
 """The part checked before is no longer the same: go through all of it."""
def _count(n,id): n[0]+=1; n[1]=n[1] or id; n[2]=id
def _n(n): return f'{n[0]} {"entry" if n[0]==1 else "entries"} ({n[1]}'+(f' to {n[2]}' if n[2]!=n[1] else '')+')'
def as_forget_check(): _CHECKED[0]=None
def as_fits(c,r,keys):
 """For a prune: whether an entry that is about to go carries a good signature, or none at all."""
 if not r['sig']: return True   # the check counts those
 kid,_,raw=r['sig'].partition(':'); public=keys.get(kid,('',False))[0]
 return not public or as_verify(public,as_entry_message(r['id'],r['hash']),raw)
def as_prune_keys(c): return _keys(c)
def audit_trail_check_tick(now=None,force=False):
 """Once a day: say what is wrong as an entry, check the whole trail and keep the answer for the panel and the alerts. Rests between pages."""
 from hubstore.audit_trail import at_check, at_notice
 now=time.time() if now is None else now
 with connect() as c: old=_kept(c)
 if not force and old and 0<=now-old['at']<AS_CHECK_EVERY: return None
 at_notice(); return as_keep(at_check(0.02),now)
def _kept(c):
 """What the last whole check found: from memory, or its signed row after a restart; {} when there is none that counts."""
 if _LAST[0]: return _LAST[0]
 v=_dict(_raw(c,AS_CHECK)); return v if isinstance(v.get('at'),(int,float)) and isinstance(v.get('since'),(int,float)) and _of(c,'check',v)=='ours' else {}
def as_keep(v,now=None):
 """Keep what a whole check found, and since when it is so. A cut trail is not kept: the next entry says it (as_wrong)."""
 now=time.time() if now is None else now; s=v['signing']
 if v.get('cut'): return None
 problem=f"entry {v['problem']['id']}: {v['problem']['why']}" if not v['ok'] else ''
 what=problem or s['words']; new=dict(at=now,ok=v['ok'],state=s['state'],checked=v['checked'],problem=problem,words=s['words'],what=what)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); old=_kept(c); new['since']=old['since'] if old and what and what==old.get('what') else now; _LAST[0]=new
  row=dict(new,sig=_sign(c,as_message('check',new),make=False))
  if row['sig']: _put(c,AS_CHECK,row)
 return new

# ---- what people see -----------------------------------------------------------------------------------------------------------------------
def _told(c,now): return c.execute('SELECT id,at,detail FROM audit_trail WHERE at>=? AND op=? ORDER BY id DESC LIMIT 1',(now-AS_TOLD,AS_OP)).fetchone()
def as_said(c,why):
 """Whether an entry said exactly this in the last week."""
 return not _once(c,why)
def as_view(c):
 """For the panel: since when entries are signed, with which key, the last check by the hub itself, and what was changed lately. why: token (the hub
 cannot read its web token) or first (nothing was recorded since signing came)."""
 _,s,whose=_start_of(c); k=_kept(c); r=_told(c,time.time()); key=_SIGNER[0] or _find(c); why=''
 if not key or whose not in ('ours','other'):
  try:
   from hubstore.sealed import seal
   seal('x','audit-key:look'); why='first'
  except ValueError: why='token'
 return dict(on=not why,why=why,since=s.get('at'),start=s.get('id'),key=as_fingerprint(_public(key[1])) if key else '',faults=AS_FAULTS[0],
  check={x:k.get(x) for x in ('at','ok','state','checked','problem','words')} if k else None,cut=dict(id=r['id'],at=r['at'],why=str(_dict(r['detail']).get('why',''))) if r else None)
def as_public(c):
 """For an export: the start and the public half of each key, so a copy can be checked away from the hub (deploy/check_audit_export.py)."""
 return dict(keys=[dict(id=k,public=p,fingerprint=as_fingerprint(p),known=ours) for k,(p,ours) in sorted(_keys(c).items())],signing=_start_of(c)[1] or None)
def audit_sign_alerts(c,now):
 """hubstore/alerts.py: the trail does not check out, was changed, or has entries without a good signature. Never raises."""
 out=[]; where=' (Settings, Security, Audit trail)'
 try:
  k=_kept(c); r=_told(c,now)
  if k and not k['ok']: out.append(('audit-changed','error','The audit trail was changed: '+k['problem']+where))
  elif k and k['words'] and now-k['since']<AS_TOLD: out.append(('audit-unsigned','warn','Not every entry of the audit trail has a good signature: '+k['words']+where))
  if _UNSAID[0]: out.append(('audit-cut','error',_UNSAID[0][1]+' The database did not keep the entry that says so.'+where))
  elif r: out.append(('audit-cut','error',str(_dict(r['detail']).get('why',''))+where))
 except Exception as e: _fault(e)
 return out
