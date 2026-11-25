"""The per-device task queue (sync/run) that home devices poll."""
import secrets, time
from hubstore.db import connect
from hubstore.lookups import _device, _restricted, project
from hubstore.settings import CLAIM_TTL, NAME_RE, TASK_KINDS

def _queue(c,project_id,target,kind,name,revision,created_by):
 """Queue a task. A pending task for the same device, project, kind and name is reused (a sync keeps the newest revision) so offline devices do not accumulate a backlog."""
 row=c.execute("SELECT id,revision FROM tasks WHERE project=? AND target=? AND kind=? AND name=? AND status='pending'",(project_id,target,kind,name)).fetchone()
 if row:
  if revision and revision>(row['revision'] or 0): c.execute('UPDATE tasks SET revision=? WHERE id=?',(revision,row['id']))
  return row['id']
 id=secrets.token_hex(8)
 c.execute("INSERT INTO tasks(id,project,target,kind,name,revision,status,created,created_by) VALUES(?,?,?,?,?,?,'pending',?,?)",(id,project_id,target,kind,name,revision,time.time(),created_by))
 return id
def task_create(project_id: str,target: str,kind: str='sync',name: str='',created_by: str=''):
 """Queue work for a device. kind 'sync' pulls the project to the device's local folder; kind 'run' runs the action called `name` from that device's own agent.json. The hub sends names only, never commands."""
 if kind not in TASK_KINDS: raise ValueError('kind must be one of: '+', '.join(TASK_KINDS))
 if not isinstance(name,str) or (kind=='run' and not NAME_RE.fullmatch(name)) or (kind=='sync' and name): raise ValueError('run tasks need an action name (letters, digits, . _ -); sync tasks take none')
 with connect() as c:
  p=project(c,project_id); _device(c,target); c.execute('BEGIN IMMEDIATE')
  return {'id':_queue(c,project_id,target,kind,name,p['revision'],str(created_by)[:64]),'status':'pending'}
def tasks_claim(device_id,limit=5):
 """Device: take the oldest pending tasks addressed to this device. Tasks claimed long ago by an agent that never reported are handed out again."""
 now=time.time(); limit=max(1,min(int(limit),20))
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute("UPDATE tasks SET status='pending',claimed=NULL WHERE target=? AND status='running' AND claimed<?",(device_id,now-CLAIM_TTL))
  c.execute("DELETE FROM tasks WHERE status IN ('done','failed','skipped') AND finished<?",(now-14*86400,))
  rows=[dict(r) for r in c.execute("SELECT * FROM tasks WHERE target=? AND status='pending' AND (?=0 OR project IN (SELECT project FROM grants WHERE device=?)) ORDER BY created LIMIT ?",(device_id,int(_restricted(c,device_id)),device_id,limit))]
  for r in rows: c.execute("UPDATE tasks SET status='running',claimed=? WHERE id=?",(now,r['id'])); r['status']='running'
 return rows
def tasks_report(device_id,task_id,status,result=''):
 """Device: finish a task it claimed. status is done, failed or skipped; only the last 8000 characters of the output are kept."""
 if status not in ('done','failed','skipped'): raise ValueError('status must be done, failed or skipped')
 with connect() as c:
  if c.execute("UPDATE tasks SET status=?,finished=?,result=? WHERE id=? AND target=? AND status='running'",(status,time.time(),str(result)[-8000:],task_id,device_id)).rowcount!=1: raise ValueError('No such running task for this device')
 return {'reported':True}
def tasks_list(project_id: str='',target: str='',limit: int=50):
 with connect() as c: return [dict(r) for r in c.execute("SELECT * FROM tasks WHERE (?='' OR project=?) AND (?='' OR target=?) ORDER BY created DESC LIMIT ?",(project_id,project_id,target,target,max(1,min(int(limit),200))))]
