"""The per-device task queue (sync/run) that home devices poll."""
import json, secrets, time
from hubstore.db import connect
from hubstore.deploys import _forget, _record
from hubstore.holds import HELD_PROJECTS, rt_task_days
from hubstore.inbox import _inbox_check
from hubstore.lookups import _device, _foreign_work, _label, _restricted, project
from hubstore.policy import _held
from hubstore.redact import redact
from hubstore.settings import CLAIM_TTL, NAME_RE, TASK_KINDS

def _queue(c,project_id,target,kind,name,revision,created_by,writer=None):
 """Queue a task. A waiting task for the same device, project, kind and name is reused (a sync keeps the newest revision) so offline devices do not
 accumulate a backlog. `writer` is the key whose save or request this is: when the deploy setting holds its work, the task is 'held' until the
 owner approves it, and a pending one for the same device folds into it, so nothing pulls the unapproved revision. Once held, later work for the
 same device waits too (each save builds on the held one)."""
 find=lambda status: c.execute("SELECT id,revision FROM tasks WHERE project=? AND target=? AND kind=? AND name=? AND status=?",(project_id,target,kind,name,status)).fetchone()
 held=find('held')
 hold=bool(held) or (writer is not None and (_held(c,project_id,writer) or _foreign_work(c,writer,target)))   # _foreign_work: another person's save, someone else's computer
 row=held or find('pending')
 if row:
  if hold and not held: c.execute("UPDATE tasks SET status='held' WHERE id=?",(row['id'],)); _alert_held(c,project_id,target,kind,name,revision,writer)
  if revision and revision>(row['revision'] or 0): c.execute('UPDATE tasks SET revision=? WHERE id=?',(revision,row['id']))
  return row['id']
 id=secrets.token_hex(8)
 c.execute("INSERT INTO tasks(id,project,target,kind,name,revision,status,created,created_by) VALUES(?,?,?,?,?,?,?,?,?)",(id,project_id,target,kind,name,revision,'held' if hold else 'pending',time.time(),created_by))
 if hold: _alert_held(c,project_id,target,kind,name,revision,writer)
 return id
def _alert_held(c,project_id,target,kind,name,revision,writer):
 """Hub 1.43.0: a deploy just started waiting for the owner's yes, so the approvals alert goes out once (not for each save folded into it)."""
 from hubstore.notify_events import alert_deploy_held   # here, not at the top: notify_events comes later (store.py MODULES)
 alert_deploy_held(c,project_id,target,kind,name,revision,writer)
def task_create(project_id: str,target: str,kind: str='sync',name: str='',created_by: str=''):
 """Queue work for a device. kind 'sync' pulls the project to the device's local folder; kind 'run' runs the action called `name` from that device's own agent.json. The hub sends names only, never commands."""
 if kind not in TASK_KINDS: raise ValueError('kind must be one of: '+', '.join(TASK_KINDS))
 if not isinstance(name,str) or (kind=='run' and not NAME_RE.fullmatch(name)) or (kind=='sync' and name): raise ValueError('run tasks need an action name (letters, digits, . _ -); sync tasks take none')
 with connect() as c:
  p=project(c,project_id); _device(c,target); c.execute('BEGIN IMMEDIATE'); _inbox_check(c,target,created_by)
  id=_queue(c,project_id,target,kind,name,p['revision'],str(created_by)[:64],created_by)
  return {'id':id,'status':c.execute('SELECT status FROM tasks WHERE id=?',(id,)).fetchone()[0]}
def tasks_claim(device_id,limit=5):
 """Device: take the oldest pending tasks addressed to this device. Tasks claimed long ago by an agent that never reported are handed out again."""
 now=time.time(); limit=max(1,min(int(limit),20))
 from hubstore.guardrails import stopped_now   # here, not at the top: guardrails comes later (store.py MODULES)
 if stopped_now(): return []   # 1.42.0: every agent is stopped, so no computer takes new work (the tasks wait)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute("UPDATE tasks SET status='pending',claimed=NULL WHERE target=? AND status='running' AND claimed<?",(device_id,now-CLAIM_TTL))
  if c.execute(f"DELETE FROM tasks WHERE status IN ('done','failed','skipped') AND finished<? AND project NOT IN {HELD_PROJECTS}",(now-rt_task_days(c)*86400,)).rowcount: _forget(c)   # 1.55.0: retention and legal holds (hubstore/holds.py)
  rows=[dict(r) for r in c.execute("SELECT * FROM tasks WHERE target=? AND status='pending' AND (?=0 OR project IN (SELECT project FROM grants WHERE device=?)) ORDER BY created LIMIT ?",(device_id,int(_restricted(c,device_id)),device_id,limit))]
  for r in rows: c.execute("UPDATE tasks SET status='running',claimed=? WHERE id=?",(now,r['id'])); r['status']='running'
 return rows
def tasks_report(device_id,task_id,status,result=''):
 """Device: finish a task it claimed. status is done, failed or skipped. Secrets are stripped from the output; the task row keeps its last 8000
 characters and deploy_log the whole of it (hubstore/deploys.py)."""
 if status not in ('done','failed','skipped'): raise ValueError('status must be done, failed or skipped')
 text=redact(str(result))
 with connect() as c:
  if c.execute("UPDATE tasks SET status=?,finished=?,result=? WHERE id=? AND target=? AND status='running'",(status,time.time(),text[-8000:],task_id,device_id)).rowcount!=1: raise ValueError('No such running task for this device')
  _record(c,task_id,status,text)
 return {'reported':True}
def tasks_list(project_id: str='',target: str='',limit: int=50):
 with connect() as c: return [dict(r) for r in c.execute("SELECT * FROM tasks WHERE (?='' OR project=?) AND (?='' OR target=?) ORDER BY created DESC LIMIT ?",(project_id,project_id,target,target,max(1,min(int(limit),200))))]
# Deploys held by the deploy setting (hubstore/policy.py): the portal lists, approves or declines them.
def _held_savers(c,project_id,target,revision,meta):
 """Who saved the work a held deploy would send: everyone who saved after the revision that computer last pulled, up to `revision`, in order.
 A held deploy keeps later saves waiting under it (_queue), so naming only the newest save's author hid whose unapproved work was in it: in the
 two-person trial (hub 1.58.0) the owner's own save showed as the reason, with a team member's save underneath. Without a pulled revision on
 record it names the newest save's author, as before."""
 newest=str(meta.get('auth') or meta.get('device') or '')
 head=c.execute('SELECT pulled FROM deploy_heads WHERE project=? AND target=?',(project_id,target)).fetchone()
 if not head or head['pulled'] is None or not revision or head['pulled']>=revision: return newest
 names=[]
 for r in c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision>? AND revision<=? ORDER BY revision LIMIT 200',(project_id,head['pulled'],revision)):
  try: m=json.loads(r[0]) or {}
  except (TypeError,ValueError): m={}
  name=str(m.get('auth') or m.get('device') or '')
  if name and name not in names: names.append(name)
 if newest and newest not in names: names.append(newest)
 return ', '.join(names[:6])+(f' and {len(names)-6} more' if len(names)>6 else '')
def deploys_held():
 """Admin: work for home computers waiting for approval, oldest first: the project, the computer, the revision it would pull, that revision's
 summary and who saved the work it would send (everyone who saved since that computer's last pull)."""
 with connect() as c:
  out=[]
  for r in c.execute("SELECT t.*,p.name AS project_name FROM tasks t LEFT JOIN projects p ON p.id=t.project WHERE t.status='held' ORDER BY t.created").fetchall():
   meta=c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision=?',(r['project'],r['revision'])).fetchone()
   meta=json.loads(meta[0]) if meta else {}
   out.append(dict(id=r['id'],project=r['project'],project_name=r['project_name'] or r['project'],target=r['target'],target_label=_label(c,r['target']),kind=r['kind'],
    name=r['name'],revision=r['revision'],summary=meta.get('summary',''),saved_by=_held_savers(c,r['project'],r['target'],r['revision'],meta),created=r['created'],requested_by=r['created_by']))
  return out
def deploy_approve(id: str,revision: int):
 """Admin: let one held deploy go: the computer then pulls (or runs) it. `revision` must be the one you reviewed; a newer save waiting under the
 same deploy is never approved unseen."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute("SELECT revision FROM tasks WHERE id=? AND status='held'",(id,)).fetchone()
  if not r: raise ValueError('No such deploy waiting for approval')
  if r['revision']!=revision: raise ValueError(f"Conflict: a newer save is waiting (revision {r['revision']}); review it before approving")
  c.execute("UPDATE tasks SET status='pending',created=? WHERE id=?",(time.time(),id))
 return {'approved':True,'id':id,'revision':revision}   # names the deploy it let go
def deploy_reject(id: str):
 """Admin: decline a held deploy. The computer keeps what it has; the project's next save asks again."""
 with connect() as c:
  if c.execute("UPDATE tasks SET status='skipped',finished=?,result='Declined in the portal' WHERE id=? AND status='held'",(time.time(),id)).rowcount!=1: raise ValueError('No such deploy waiting for approval')
 return {'declined':True,'id':id}
