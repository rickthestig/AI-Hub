"""The computer side of off-disk copies (hubstore/offsite.py): the one computer the owner picked fetches each new encrypted copy from the hub's
outbox and reports its SHA-256 (client: aihub.py backups pull). Every other key gets nothing: no list, no file. The download itself is
GET /api/offsite/<name> (hubweb/offsite_web.py), which asks offsite_file here."""
import json, re, time
from hubstore.backups import _meta_set
from hubstore.db import connect
from hubstore.lookups import _key_person, _multi_user, _restricted
from hubstore.offsite import _offsite_settings
from hubstore.offsite_targets import COPY_RE, OUTBOX, prune

def _my_targets(c,device_id):
 """The computer targets this key is, if it may still hold copies (a key later limited to some projects may not)."""
 if not device_id or str(device_id).startswith('oc_') or _restricted(c,device_id): return []
 if _multi_user(c) and _key_person(c,device_id): return []   # 1.104.0: on a multi-user hub only the owner's own computers hold copies of the whole hub
 return [t for t in _offsite_settings(c)['targets'] if t['kind']=='computer' and t.get('device')==device_id]
def offsite_pending(device_id):
 """Device: the newest off-disk copy waiting for this computer to fetch ({name, bytes, sha256}), or none. Only the computer the owner picked
 gets one; it downloads GET /api/offsite/<name>, checks the SHA-256 and reports it with offsite_received."""
 out={}
 with connect() as c:
  for t in _my_targets(c,device_id):
   r=c.execute('SELECT name,bytes,sha256,received FROM offsite_copies WHERE target=? ORDER BY name DESC LIMIT 1',(t['id'],)).fetchone()
   if r and not r['received'] and (OUTBOX/r['name']).is_file(): out[r['name']]=dict(name=r['name'],bytes=r['bytes'],sha256=r['sha256'])
 return dict(copies=list(out.values()))
def offsite_received(device_id,name: str,sha256: str):
 """Device: this computer fetched the copy `name` and its SHA-256 is `sha256`, which must be the one the hub sent."""
 with connect() as c:
  targets=_my_targets(c,device_id); found=0
  for t in targets:
   r=c.execute('SELECT sha256 FROM offsite_copies WHERE target=? AND name=?',(t['id'],name)).fetchone()
   if not r: continue
   if r[0]!=str(sha256).lower(): raise ValueError('That is not the copy the hub sent (its SHA-256 differs): fetch it again')
   c.execute('UPDATE offsite_copies SET received=coalesce(received,?) WHERE target=? AND name=?',(time.time(),t['id'],name)); found+=1
 if not found: raise ValueError('No such copy for this computer')
 for t in targets: prune(t,1)   # the hub keeps the newest copy and the newest one fetched
 return dict(ok=True)
def offsite_file(device_id,name):
 """For GET /api/offsite/<name>: the outbox file, if this computer may fetch it; else None."""
 if not COPY_RE.fullmatch(str(name or '')): return None
 with connect() as c:
  for t in _my_targets(c,device_id):
   if c.execute('SELECT 1 FROM offsite_copies WHERE target=? AND name=?',(t['id'],name)).fetchone():
    path=OUTBOX/name
    return path if path.is_file() else None
 return None
HELD_MAX=1000
def offsite_held(device_id,count: int,newest: str='',checked: int=0,damaged=None,dest_free: int=-1):
 """Device (aihub-1.54.0): what this computer keeps of its off-disk copies after `aihub.py backups pull` or `backups check`: how many copy files,
 the newest one's name, how many it re-hashed now against the SHA-256 they arrived with, the names of any that no longer match, and the free
 space where they are kept (bytes, -1 unknown). The hub shows it beside the place and alerts on damage. No path is sent."""
 if isinstance(count,bool) or not isinstance(count,int) or not 0<=count<=HELD_MAX: raise ValueError('count must be a whole number from 0 to 1000')
 if isinstance(checked,bool) or not isinstance(checked,int) or not 0<=checked<=count: raise ValueError('checked must be a whole number from 0 to count')
 if newest and not COPY_RE.fullmatch(str(newest)): raise ValueError('newest must be the name of a copy')
 bad=damaged or []
 if not isinstance(bad,list) or len(bad)>count or not all(isinstance(n,str) and COPY_RE.fullmatch(n) for n in bad): raise ValueError('damaged must list names of copies')
 if isinstance(dest_free,bool) or not isinstance(dest_free,int) or dest_free<-1: raise ValueError('dest_free must be a number of bytes, or -1')
 report=dict(at=time.time(),count=count,newest=str(newest),checked=checked,damaged=sorted(set(bad))[:20],free=dest_free)
 with connect() as c:
  targets=_my_targets(c,device_id)
  if not targets: raise ValueError('This computer does not hold off-disk copies for the hub')
  for t in targets: _meta_set(c,'offsite_held:'+t['id'],json.dumps(report))
 return dict(ok=True)
