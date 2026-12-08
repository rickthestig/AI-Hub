"""Usage reports, the admin audit log and per-project retention."""
import time
from hubstore.db import connect
from hubstore.lookups import project
from hubstore.revisions import checkpoints_prune
from hubstore.settings import NAME_RE

def usage_report(device_id,agent,resets=None):
 if not isinstance(agent,str) or not NAME_RE.fullmatch(agent): raise ValueError('Invalid agent name')
 if resets is not None and not 0<float(resets)<253402300800: raise ValueError('Invalid reset time')
 with connect() as c:
  c.execute('INSERT OR REPLACE INTO usage_reports VALUES(?,?,?,?)',(device_id,agent,time.time(),resets))
 return {'saved':True}
def usage_list():
 from hubstore.task_routing import spent_scopes   # hub 1.81.0: where each report counts (per person on a hub for more than one person)
 with connect() as c:
  where=spent_scopes(c)
  return [dict(r,counts=where.get(r['device'],'')) for r in c.execute('SELECT label,agent,observed,resets,device FROM usage_reports JOIN tokens ON device=tokens.id ORDER BY observed DESC')]
def audit_record(operation,target,actor='web'):
 """The older portal log (Settings, Security): actor 'web' for the hub's own account, else who acted (a hub admin by name, hub 1.45.0)."""
 with connect() as c: c.execute('INSERT INTO audit(at,actor,operation,target) VALUES(?,?,?,?)',(time.time(),str(actor or 'web')[:120],operation,str(target)[:160]))
def audit_list():
 with connect() as c: return [dict(r) for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 100')]
def retention_set(project_id: str,enabled: bool):
 with connect() as c:
  project(c,project_id)
  if enabled: c.execute('INSERT OR IGNORE INTO retention VALUES(?)',(project_id,))
  else: c.execute('DELETE FROM retention WHERE project=?',(project_id,))
 return {'enabled':enabled}
def retention_tick():
 with connect() as c: projects=[r[0] for r in c.execute('SELECT project FROM retention')]
 for pid in projects: checkpoints_prune(pid,dry_run=False,weekly=True)
