"""The per-device task queue (sync/run) that home devices poll."""
import json, secrets, time
from hubstore.db import connect
from hubstore.deploys import ERROR as _ERRORISH, _forget, _record
from hubstore.holds import HELD_PROJECTS, rt_task_days
from hubstore.inbox import _inbox_check
from hubstore.lookups import _device, _foreign_work, _key_person, _label, _restricted, project
from hubstore.policy import _held
from hubstore.redact import redact
from hubstore.settings import CLAIM_TTL, NAME_RE, TASK_KINDS

GATES=[]   # function(c,project_id) -> True when what a save sends to a computer waits for more than the owner (hubstore/git_link.py: CI checks)
GATED=[]   # function(c,task_id,project_id,owner_hold,was_held,gate) after a sync task was queued or folded into a waiting one (git_link.py)
GATE_HOLDS={}   # gate name -> function(c,task_id): True while that gate still holds the task (1.95.0: two gates on one deploy, gate_release)
ALERT_LATER=[]   # function(c,project_id) -> True while the owner's alert about a held deploy waits too (1.241.1: a save still coming in parts)
REPORTED=[]   # function(c,task row,status,output) inside tasks_report's transaction; may return a function to call once it is committed (live_checks.py)
def gate_others(c,task_id,me):
 """Whether a gate other than `me` still holds this task."""
 return any(fn(c,task_id) for name,fn in GATE_HOLDS.items() if name!=me)
def gate_release(c,task_id,me):
 """A gate's own hold on a task ended (its caller removed its own record and checked the owner's yes is not needed): the task goes once no
 other gate holds it (hub 1.95.0: the checks before going live and the Git link's CI gate on one deploy)."""
 if not gate_others(c,task_id,me): c.execute("UPDATE tasks SET status='pending',created=? WHERE id=? AND status='held'",(time.time(),task_id))
def _ensure_tasks_schema(c):
 """Ensure `tasks` has the `actors` column (JSON {"keys": [...], "users": [...]}) tracking every key and person who contributed to a task."""
 if 'actors' not in [r[1] for r in c.execute('PRAGMA table_info(tasks)')]:
  c.execute('ALTER TABLE tasks ADD COLUMN actors TEXT')
 c.execute('CREATE INDEX IF NOT EXISTS tasks_status_finished ON tasks(status, finished)')
 c.execute('CREATE TABLE IF NOT EXISTS board_deploy_once(task TEXT PRIMARY KEY REFERENCES tasks(id) ON DELETE CASCADE)')
with connect() as c: _ensure_tasks_schema(c)
def _actors_parse(raw):
 try: data=json.loads(raw) if raw else {}
 except (TypeError,ValueError): data={}
 if not isinstance(data,dict): data={}
 keys=[k for k in data.get('keys',[]) if isinstance(k,str) and k]
 users=[u for u in data.get('users',[]) if isinstance(u,str) and u]
 return keys,users
def _actors_merge(c,raw,new_keys):
 keys,users=_actors_parse(raw)
 for k in new_keys:
  if not k or k in ('web','checkpoint','home'): continue
  if k not in keys: keys.append(k)
  who=_key_person(c,k)
  if who and who not in users: users.append(who)
 return json.dumps({'keys':keys,'users':users}) if (keys or users) else raw
def _unpulled_keys(c,project_id,target,revision):
 """Distinct keys from file_versions between what `target` last pulled and `revision`, when a pulled head exists."""
 if not project_id or not revision: return []
 head=c.execute('SELECT pulled FROM deploy_heads WHERE project=? AND target=?',(project_id,target)).fetchone()
 if not head or head['pulled'] is None or head['pulled']>=revision: return []
 return [r[0] for r in c.execute('SELECT DISTINCT key FROM file_versions WHERE project=? AND revision>? AND revision<=?',(project_id,head['pulled'],revision)) if r[0]]
def _board_wait(c,project_id):
 return bool(c.execute("SELECT 1 FROM board_intent i JOIN board_tasks b ON b.id=i.task WHERE i.project=? AND i.purpose='deploy' AND b.status NOT IN ('cancelled','done')",(project_id,)).fetchone())

def _queue(c,project_id,target,kind,name,revision,created_by,writer=None):
 """Queue a task. A waiting task for the same device, project, kind and name is reused (a sync keeps the newest revision) so offline devices do not
 accumulate a backlog. `writer` is the key whose save or request this is: when the deploy setting holds its work, the task is 'held' until the
 owner approves it, and a pending one for the same device folds into it, so nothing pulls the unapproved revision. Once held, later work for the
 same device waits too (each save builds on the held one). A gate (hub 1.60.0: a Git link's CI gate) holds a sync the same way, without the
 owner's alert: the gate releases it itself."""
 find=lambda status: c.execute("SELECT id,revision,actors FROM tasks WHERE project=? AND target=? AND kind=? AND name=? AND status=?",(project_id,target,kind,name,status)).fetchone()
 held=find('held')
 owner_hold=writer is not None and (_held(c,project_id,writer) or _foreign_work(c,writer,target))   # _foreign_work: another person's save, someone else's computer
 board_wait=kind=='sync' and _board_wait(c,project_id)
 owner_hold=owner_hold or board_wait
 gate=kind=='sync' and any(g(c,project_id) for g in GATES)
 tell=owner_hold and not board_wait and not (kind=='sync' and any(f(c,project_id) for f in ALERT_LATER))
 hold=bool(held) or owner_hold or gate
 actor_key=writer if writer is not None else (created_by if created_by not in ('','web','checkpoint','home') else None)
 add_keys=([actor_key] if actor_key else [])+(_unpulled_keys(c,project_id,target,revision) if kind=='sync' else [])
 row=held or find('pending')
 if row:
  actors=_actors_merge(c,row['actors'],add_keys)
  if actors!=row['actors']: c.execute('UPDATE tasks SET actors=? WHERE id=?',(actors,row['id']))
  if hold and not held:
   c.execute("UPDATE tasks SET status='held' WHERE id=?",(row['id'],))
   if tell: _alert_held(c,project_id,target,kind,name,revision,writer,row['id'])
  if revision and revision>(row['revision'] or 0): c.execute('UPDATE tasks SET revision=? WHERE id=?',(revision,row['id']))
  id=row['id']
 else:
  id=secrets.token_hex(8)
  actors=_actors_merge(c,None,add_keys)
  c.execute("INSERT INTO tasks(id,project,target,kind,name,revision,status,created,created_by,actors) VALUES(?,?,?,?,?,?,?,?,?,?)",(id,project_id,target,kind,name,revision,'held' if hold else 'pending',time.time(),created_by,actors))
  if tell: _alert_held(c,project_id,target,kind,name,revision,writer,id)
 if board_wait: c.execute('INSERT OR IGNORE INTO board_deploy_once(task) VALUES(?)',(id,))
 if hold and kind=='sync':
  for fn in GATED: fn(c,id,project_id,owner_hold,bool(held),gate)
 return id
def _alert_held(c,project_id,target,kind,name,revision,writer,task=''):
 """Hub 1.43.0: a deploy just started waiting for the owner's yes, so the approvals alert goes out once (not for each save folded into it)."""
 from hubstore.notify_events import alert_deploy_held   # here, not at the top: notify_events comes later (store.py MODULES)
 alert_deploy_held(c,project_id,target,kind,name,revision,writer,task)
def task_create(project_id: str,target: str,kind: str='sync',name: str='',created_by: str=''):
 """Queue work for a device. kind 'sync' pulls the project to the device's local folder; kind 'run' runs the action called `name` from that device's own agent.json. The hub sends names only, never commands."""
 if kind not in TASK_KINDS: raise ValueError('kind must be one of: '+', '.join(TASK_KINDS))
 if not isinstance(name,str) or (kind=='run' and not NAME_RE.fullmatch(name)) or (kind=='sync' and name): raise ValueError('run tasks need an action name (letters, digits, . _ -); sync tasks take none')
 with connect() as c:
  p=project(c,project_id); _device(c,target); c.execute('BEGIN IMMEDIATE'); _inbox_check(c,target,created_by)
  id=_queue(c,project_id,target,kind,name,p['revision'],str(created_by)[:64],created_by)
  return {'id':id,'status':c.execute('SELECT status FROM tasks WHERE id=?',(id,)).fetchone()[0]}
NO_PROJECT_KINDS=('usage_backfill','update','plan_login','rehearse','wake','undo','save_here')   # what a computer is asked without a project: also for a restricted key and a person's own (hubstore/access.py scoped)
def tasks_claim(device_id,limit=5,running=None):
 """Device: take the oldest pending tasks addressed to this device. Tasks claimed long ago by an agent that never reported are handed out again,
 except those it names in `running` (hub 1.230.0, client aihub-1.90.0): the ids of tasks it took and still works on beside its check-ins.
 A project's next revision is handed out once the one before it is finished (hub 1.306.0). Until then it waits here, where _queue folds every newer
 save into it, so ten saves in a row are at most two deploys and not ten in a line. An action, or a deploy taken back, that was asked for after that
 revision waits with it: it would work on the files before it."""
 if running is not None and (not isinstance(running,list) or any(not isinstance(x,str) for x in running)): raise ValueError('running is a list of task ids')
 running=(running or [])[:200]; still=f" AND id NOT IN ({','.join('?'*len(running))})" if running else ''
 now=time.time(); limit=max(1,min(int(limit),20))
 from hubstore.guardrails import stopped_now   # here, not at the top: guardrails comes later (store.py MODULES)
 if stopped_now(): return []   # 1.42.0: every agent is stopped, so no computer takes new work (the tasks wait)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  # An interrupted deploy may already have changed the host. Do not repeat its side effects.
  c.execute("""UPDATE tasks SET status='failed',finished=?,result='Deployment receipt missing. Verify the host before retrying.'
               WHERE target=? AND status='running' AND claimed<? AND id IN (SELECT task FROM board_deploy_once)"""+still,(now,device_id,now-CLAIM_TTL,*running))
  c.execute("UPDATE tasks SET status='pending',claimed=NULL WHERE target=? AND status='running' AND claimed<?"+still,(device_id,now-CLAIM_TTL,*running))
  if c.execute(f"DELETE FROM tasks WHERE status IN ('done','failed','skipped') AND finished<? AND project NOT IN {HELD_PROJECTS}",(now-rt_task_days(c)*86400,)).rowcount: _forget(c)   # 1.55.0: retention and legal holds (hubstore/holds.py)
  rows=[dict(r) for r in c.execute(f"SELECT * FROM tasks WHERE target=? AND status='pending' AND (?=0 OR (project='' AND kind IN {NO_PROJECT_KINDS}) OR project IN (SELECT project FROM grants WHERE device=?)) AND NOT (kind='sync' AND EXISTS (SELECT 1 FROM tasks o WHERE o.target=tasks.target AND o.project=tasks.project AND o.kind='sync' AND o.status='running')) AND NOT (kind IN ('run','deploy_setup','deploy_teardown','deploy_rollback') AND EXISTS (SELECT 1 FROM tasks o WHERE o.target=tasks.target AND o.project=tasks.project AND o.kind='sync' AND o.status='running') AND EXISTS (SELECT 1 FROM tasks w WHERE w.target=tasks.target AND w.project=tasks.project AND w.kind='sync' AND w.status='pending' AND w.created<=tasks.created)) ORDER BY created LIMIT ?",(device_id,int(_restricted(c,device_id)),device_id,limit))]
  seen=set(); late=set(); got=[]   # one revision of a project at a time, and nothing that works in its folder before a revision that was asked for earlier
  for r in rows:
   if r['kind']=='sync' and r['project'] in seen: late.add(r['project']); continue
   if r['project'] in late and r['kind'] in ('run','deploy_setup','deploy_teardown','deploy_rollback'): continue
   if r['kind']=='sync': seen.add(r['project'])
   got.append(r)
  rows=got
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
  row=c.execute('SELECT * FROM tasks WHERE id=?',(task_id,)).fetchone()
  after=[got for fn in REPORTED if callable(got:=fn(c,row,status,text))]
  t=dict(row) if status=='failed' and row['kind'] not in ('check','wake','undo','save_here') else None   # save_here: 1.277.0, the same (hubstore/unsaved.py); a failed check is the checks' own alert (hubstore/live_checks.py); wake: 1.258.0, a try says itself what became of it (hubstore/wake_up.py); undo: 1.266.0, so does a request (hubstore/local_undo.py)
 for fn in after:
  try: fn()
  except Exception: pass
 if t: _task_failed(device_id,t,text)
 return {'reported':True}
def _task_failed(device_id,t,text):
 """1.83.0: a deploy, sync or run that failed on a computer goes in the audit trail under that computer's key, with the lines of its
 output that read as errors (already redacted) as the why, and who asked for it."""
 from hubstore.audit_trail import audit_trail_problem
 lines=[l.strip() for l in text.splitlines() if l.strip()]
 errs=[l for l in lines if _ERRORISH.search(l)][-3:] or lines[-3:]
 if t.get('created_by')=='experiment': return   # 1.324.0: a run without a result belongs to the experiment, which shows it (hubstore/experiment_runs.py)
 what=f"{t['kind']} {t['name']}".strip() if t['kind']=='run' else t['kind']
 asked=t.get('created_by') or ''
 if asked not in ('','checkpoint','home'):
  from hubstore.holders import _key_label
  try:
   with connect() as c: asked=_key_label(c,asked) if c.execute('SELECT 1 FROM tokens WHERE id=?',(asked,)).fetchone() else _label(c,asked)
  except Exception: asked='a key'
 audit_trail_problem('task_failed','failed','deploy',' | '.join(errs) or 'The computer reported the task failed without output',key=device_id,
  target=f"{what} revision {t['revision']}" if t.get('revision') else what,project=t.get('project') or '',via='computer',
  detail=dict(task=t['id'],kind=t['kind'],name=t.get('name') or '',revision=t.get('revision'),asked_by={'':'','checkpoint':'a save','home':'the computer itself'}.get(asked,asked)))
def _waits_words(c,rows):
 """Rows of tasks as dicts; a held one also says in one line what it waits for (`waits`, hub 1.241.1)."""
 from hubstore.deploys import HELD_NOTES   # here, not at the top: deploys comes later (store.py MODULES)
 out=[dict(r) for r in rows]
 for r in out:
  if r['status']!='held': continue
  said=[]
  for fn in HELD_NOTES:
   try:
    for v in (fn(c,r) or {}).values():
     if isinstance(v,dict): said.append(str(v.get('words') or v.get('note') or ''))
   except Exception: pass   # a note that fails leaves the row as it was
  r['waits']=' '.join(x for x in said if x) or ('Waits for its board task to finish' if r['kind']=='sync' and _board_wait(c,r['project']) else 'Waits for a yes in Settings, Approvals')
 return out
def tasks_list(project_id: str='',target: str='',limit: int=50,auth: str='',open_first: bool=False):
 # open_first (1.307.0): what still waits or runs before what is over, however old it is, for Status, which counts it
 order=("CASE WHEN status IN ('pending','running') THEN 0 ELSE 1 END," if open_first is True else '')+'created DESC'
 lim=max(1,min(int(limit),200))
 with connect() as c:
  mine=None
  if auth and auth!='web':
   from hubstore.access import _readable
   mine=_readable(c,auth)
  if mine is not None:
   if not mine or (project_id and project_id not in mine): return []
   if not project_id:
    if len(mine)<=500:
     ps=sorted(mine); marks=','.join('?'*len(ps))
     return _waits_words(c,c.execute(f"SELECT * FROM tasks WHERE project IN ({marks}) AND (?='' OR target=?) ORDER BY {order} LIMIT ?",(*ps,target,target,lim)).fetchall())
    out=[]
    for r in c.execute(f"SELECT * FROM tasks WHERE (?='' OR target=?) ORDER BY {order}",(target,target)):
     if r['project'] in mine:
      out.append(dict(r))
      if len(out)>=lim: break
    return _waits_words(c,out)
  return _waits_words(c,c.execute(f"SELECT * FROM tasks WHERE (?='' OR project=?) AND (?='' OR target=?) ORDER BY {order} LIMIT ?",(project_id,project_id,target,target,lim)).fetchall())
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
   if r['kind']=='sync' and _board_wait(c,r['project']): continue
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
  r=c.execute("SELECT revision,project,kind FROM tasks WHERE id=? AND status='held'",(id,)).fetchone()
  if not r: raise ValueError('No such deploy waiting for approval')
  if r['kind']=='sync' and _board_wait(c,r['project']): raise ValueError('Board work is not complete')
  if r['revision']!=revision: raise ValueError(f"Conflict: a newer save is waiting (revision {r['revision']}); review it before approving")
  c.execute("UPDATE tasks SET status='pending',created=? WHERE id=?",(time.time(),id))
 return {'approved':True,'id':id,'revision':revision}   # names the deploy it let go
def deploy_reject(id: str):
 """Admin: decline a held deploy. The computer keeps what it has; the project's next save asks again."""
 with connect() as c:
  if c.execute("UPDATE tasks SET status='skipped',finished=?,result='Declined in the portal' WHERE id=? AND status='held'",(time.time(),id)).rowcount!=1: raise ValueError('No such deploy waiting for approval')
 return {'declined':True,'id':id}
