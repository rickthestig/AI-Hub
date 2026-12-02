"""The computer side of off-disk copies (hubstore/offsite.py): the one computer the owner picked fetches each new encrypted copy from the hub's
outbox and reports its SHA-256 (client: aihub.py backups pull). Every other key gets nothing: no list, no file. The download itself is
GET /api/offsite/<name> (hubweb/offsite_web.py), which asks offsite_file here."""
import time
from hubstore.db import connect
from hubstore.lookups import _restricted
from hubstore.offsite import _offsite_settings
from hubstore.offsite_targets import COPY_RE, OUTBOX, prune

def _my_targets(c,device_id):
 """The computer targets this key is, if it may still hold copies (a key later limited to some projects may not)."""
 if not device_id or str(device_id).startswith('oc_') or _restricted(c,device_id): return []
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
