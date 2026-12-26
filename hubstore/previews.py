"""Working previews of a board task's candidate (hub 1.163.0; December 20 review, larger proposal 1, second part; docs/acceptance.md#previews).

An owner reviews the running application next to the diff: Preview on a board task brings up the exact candidate (the change its run staged
for approval, or the revisions it saved) in a private, expiring Docker preview on a computer that allows Docker deploys.

- The candidate's files go into a preview project of their own (no home but the preview, no secrets copied, no members added), named after
  the task and tied to the candidate's fingerprint (hubstore/board_verify.py). That project gets the computer as its deploy target with a
  stack of its own; the computer (client aihub-1.81.0, aihubclient/docker_deploy.py) starts it with every published port bound to 127.0.0.1
  on a port Docker picks, so nothing is reachable from outside the computer, and with AIHUB_PREVIEW=1 and AIHUB_SYNTHETIC_DATA=1 set in each
  service, so the project can seed sample data instead of real data. The deploy's answer names the local addresses.
- A preview expires (1 to 72 hours, default 4). On expiry, on Stop, when the task is cancelled, or when the candidate changes (a new round
  stages another change), the hub asks the computer to take the stack down with its volumes (deploy_teardown) and then deletes the preview
  project. A preview of an earlier candidate is marked stale at once, so nobody approves what they did not see.
- Nothing is public: the hub never opens a port, a proxy route or a share link for a preview. A signed-in person may open one on another device for a
  while where that is turned on (hub 1.246.0, hubstore/preview_open.py): its computer calls out for it, so this still holds.
- A project as it is now can run the same way, without a task (hub 1.312.0, project_preview_start): its row has task '' and the candidate
  rev:<n>. It goes on when the project moves on, and its title says which revision it shows. It goes when the project is deleted.

New table only; plain SQL (SQLite and PostgreSQL)."""
import json, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut

PV_HOURS=(1,72)
PV_DEFAULT_HOURS=4
PV_GRACE=24*3600   # a computer that never answers the teardown: the preview project goes after a day anyway
PV_STATES=('starting','running','stale','stopping','ended')
PV_COMPOSE=('deploy/compose.yaml','deploy/compose.yml','deploy/docker-compose.yaml','deploy/docker-compose.yml','compose.yaml','compose.yml','docker-compose.yaml','docker-compose.yml')   # client/aihubclient/docker_deploy.py COMPOSE_NAMES
PV_NO_COMPOSE='This project has no Docker compose file, so no computer knows how to run it. Add one, such as compose.yaml, and try again'

with connect() as c:
 c.execute("""CREATE TABLE IF NOT EXISTS board_previews(id TEXT PRIMARY KEY,task TEXT NOT NULL,project TEXT NOT NULL,preview TEXT NOT NULL,
  candidate TEXT NOT NULL,device TEXT NOT NULL,stack TEXT NOT NULL DEFAULT '',created REAL NOT NULL,expires REAL NOT NULL,state TEXT NOT NULL,
  why TEXT NOT NULL DEFAULT '',teardown TEXT NOT NULL DEFAULT '',stopping_since REAL,by TEXT NOT NULL DEFAULT '')""")

def _candidate_files(c,t,ev):
 """{path: hash} of the candidate: the staged change applied to its base, or the last revision the run saved."""
 from hubstore.board_verify import _manifest_at
 prop=ev.get('proposal')
 if prop and not prop.get('revision'):
  row=c.execute('SELECT edits,base_rev FROM change_proposals WHERE id=?',(prop['id'],)).fetchone()
  from hubstore.patches import _apply
  from hubstore.project_state import _put
  man,texts,_,conflicts,_=_apply(c,_manifest_at(c,t['project'],row['base_rev']),json.loads(row['edits'] or '[]'))
  if conflicts: raise ValueError('The staged change no longer applies to its base, so it cannot be previewed')
  out=dict(man)
  for p,text in texts.items(): out[p]=_put(c,text)
  return out
 if ev['saves']: return dict(_manifest_at(c,t['project'],ev['saves'][-1]))
 raise ValueError('There is no candidate to preview yet: the work has not handed anything back')

def _computer_for(c,project,device):
 from hubstore.deploy_targets import _report
 now=time.time()
 rows=[device] if device else [r['device'] for r in c.execute('SELECT device FROM deploy_found ORDER BY observed DESC')]
 for d in rows:
  rep=_report(c,d,now)
  if rep and rep.get('allowed') and not rep['stale'] and not rep.get('hidden'): return d
 if device: raise ValueError('That computer does not allow Docker deploys, or has not reported in the last day')
 raise ValueError('No computer allows Docker deploys: run `aihub.py deploys docker on` on one, then press Rescan in Deploy targets')

def board_preview_start(task: str,hours: int=PV_DEFAULT_HOURS,computer: str='',by: str='web'):
 """Admin: bring up a board task's candidate in a private preview on a computer that allows Docker deploys (computer: its key; left out,
 the one that reported most recently). hours: 1 to 72 before it is taken down. A task has one live preview: starting another stops the
 earlier one. Returns the preview."""
 if isinstance(hours,bool) or not isinstance(hours,int) or not PV_HOURS[0]<=hours<=PV_HOURS[1]: raise ValueError('hours is 1 to 72')
 if not isinstance(computer,str): raise ValueError('computer is a key id')
 from hubstore.board_verify import bv_evidence
 with connect() as c:
  t=c.execute('SELECT * FROM board_tasks WHERE id=?',(task,)).fetchone()
  if not t: raise ValueError('No such board task')
  if not t['project'] or not t['handoff']: raise ValueError('There is no candidate to preview yet: the work has not handed anything back')
  ev=bv_evidence(c,t)
  files=_candidate_files(c,t,ev); fp=ev['candidate']
  device=_computer_for(c,t['project'],computer)
 for old in _live(task): _stop(old['id'],'A newer preview of this task started')
 return _bring_up(t['project'],task,fp,files,device,hours,by,f"Preview: {t['title']}",f'board task {task} (candidate {fp})',f'board task {task}: its candidate {fp}')

def project_preview_start(project_id: str,hours: int=PV_DEFAULT_HOURS,computer: str='',by: str='web',revision: int=None):
 """Admin (through a plugin's screen, hubstore/plugin_previews.py): bring up a project as it is now in a private preview, as board_preview_start does for a
 task's candidate. A project has one of this kind: starting another stops the earlier one."""
 if isinstance(hours,bool) or not isinstance(hours,int) or not PV_HOURS[0]<=hours<=PV_HOURS[1]: raise ValueError('hours is 1 to 72')
 if not isinstance(computer,str): raise ValueError('computer is a key id')
 from hubstore.lookups import _manifest
 with connect() as c:
  p=c.execute('SELECT name,revision FROM projects WHERE id=?',(project_id,)).fetchone()
  if not p: raise ValueError('No such project')
  if c.execute('SELECT 1 FROM board_previews WHERE preview=?',(project_id,)).fetchone(): raise ValueError('This project is a preview itself')
  rev=p['revision']
  if revision is not None and revision!=rev: raise ValueError(f'The project was saved meanwhile and is at revision {rev} now. Look at what changed, then start it again')
  files=dict(_manifest(c,project_id,rev))
  if not any(f in files for f in PV_COMPOSE): raise ValueError(PV_NO_COMPOSE)
  device=_computer_for(c,project_id,computer)
 for old in _live('',project_id): _stop(old['id'],'A newer preview of this project started')
 return _bring_up(project_id,'',f'rev:{rev}',files,device,hours,by,f"Preview: {p['name']}, revision {rev}",f'revision {rev}',f'{project_id} at revision {rev}')

def _bring_up(project,task,fp,files,device,hours,by,name,what,summary):
 from hubstore.projects import create_project
 from hubstore.revisions import checkpoint
 from hubstore.deploy_targets import choose, stack_for
 p=create_project(_cut(name,110),f"A private preview of {what} from {project}. It runs only on the computer's own address and is taken down and deleted by itself.")
 pid=p['id']; now=time.time(); id='pv_'+secrets.token_hex(6)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  got=choose(c,pid,f'{device}:new',by)
  c.execute("UPDATE tasks SET name='preview' WHERE project=? AND target=? AND kind='deploy_setup' AND status IN ('pending','held')",(pid,device))
  c.execute('INSERT INTO board_previews(id,task,project,preview,candidate,device,stack,created,expires,state,by) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
            (id,task,project,pid,fp,device,got.get('stack') or stack_for(pid),now,now+hours*3600,'starting',str(by)[:80]))
 try: checkpoint(pid,0,f'Preview of {summary}',hashes=files,device='AI Hub',event_id='preview-'+id)
 except Exception:
  _stop(id,'It could not be set up'); raise   # nothing half made is left to wait for its time
 with connect() as c:
  c.execute("UPDATE tasks SET status='pending' WHERE project=? AND target=? AND kind='sync' AND status='held'",(pid,device))   # the owner's press is the yes
  if task:
   from hubstore.board import _event
   try: _event(c,task,f"Preview started on {got.get('name') or 'a computer'} for {hours} h (candidate {fp[:12]})",now)
   except Exception: pass
 return board_preview_get(id)

def pv_title(c,task,project,candidate):
 """What a preview shows, in words: its task's title, or the project and the revision."""
 if task: r=c.execute('SELECT title FROM board_tasks WHERE id=?',(task,)).fetchone(); return r['title'] if r else ''
 r=c.execute('SELECT name FROM projects WHERE id=?',(project,)).fetchone(); return f"{r['name'] if r else 'A project that is gone'}, revision {candidate[4:]}"
def _row_view(c,r):
 d=dict(r); now=time.time(); d['title']=pv_title(c,r['task'],r['project'],r['candidate'])
 last=c.execute("SELECT kind,status,result,finished FROM tasks WHERE project=? AND target=? AND kind IN ('deploy_setup','sync','deploy_teardown') ORDER BY created DESC LIMIT 1",
                (r['preview'],r['device'])).fetchone()
 d['last']=dict(kind=last['kind'],status=last['status'],result=(last['result'] or '')[-600:]) if last else None
 d['addresses']=[l.strip()[len('Preview at '):] for l in ((last['result'] or '') if last else '').splitlines() if l.strip().startswith('Preview at ')]
 d['left_seconds']=max(0,int(r['expires']-now)) if r['state'] in ('starting','running') else 0
 return d

def board_preview_get(id: str):
 """Admin: one preview: its task, candidate, computer, state, when it ends, the computer's last answer and the local addresses it named."""
 with connect() as c:
  r=c.execute('SELECT * FROM board_previews WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('No such preview')
  return _row_view(c,r)

def board_previews(task: str=''):
 """Admin: the previews of one board task (or all), newest first."""
 pv_sweep()
 with connect() as c:
  rows=c.execute("SELECT * FROM board_previews WHERE ?='' OR task=? ORDER BY created DESC LIMIT 50",(task,task)).fetchall()
  return [_row_view(c,r) for r in rows]

def _live(task,project=''):   # tst: the app tester's own copy, which ends with its run (hub 1.322.0, hubstore/app_tester.py)
 with connect() as c:
  return [dict(r) for r in c.execute("SELECT * FROM board_previews WHERE task=? AND (task!='' OR project=? AND candidate NOT LIKE 'tst:%') AND state IN ('starting','running','stale')",(task,project))]

def _stop(id,why):
 from hubstore.tasks import _queue
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM board_previews WHERE id=?',(id,)).fetchone()
  if not r or r['state'] in ('stopping','ended'): return
  c.execute("DELETE FROM tasks WHERE project=? AND target=? AND kind IN ('sync','deploy_setup') AND status IN ('pending','held')",(r['preview'],r['device']))
  tid=_queue(c,r['preview'],r['device'],'deploy_teardown','preview',0,'AI Hub')
  c.execute("UPDATE board_previews SET state='stopping',why=?,teardown=?,stopping_since=? WHERE id=?",(_cut(why,200),tid or '',time.time(),id))

def board_preview_stop(id: str):
 """Admin: take a preview down now: the computer removes its stack and volumes, then the hub deletes the preview project."""
 with connect() as c:
  if not c.execute('SELECT 1 FROM board_previews WHERE id=?',(id,)).fetchone(): raise ValueError('No such preview')
 _stop(id,'Stopped by you')
 pv_sweep()
 return board_preview_get(id)

def pv_sweep(now=None):
 """Expired previews, previews of a cancelled or finished task, and previews of a candidate that moved on: stopped. Stopping ones whose
 computer took the stack down (or never answered for a day): their project deleted. Returns how many changed."""
 now=now or time.time(); n=0
 from hubstore.board_verify import bv_evidence
 with connect() as c:
  rows=[dict(r) for r in c.execute("SELECT * FROM board_previews WHERE state IN ('starting','running','stale','stopping')")]
 for r in rows:
  if r['state']=='stopping':
   with connect() as c:
    t=c.execute('SELECT status FROM tasks WHERE id=?',(r['teardown'],)).fetchone() if r['teardown'] else None
   if (t and t['status'] in ('done','failed','skipped')) or now-(r['stopping_since'] or now)>PV_GRACE:
    from hubstore.revisions import project_delete
    try: project_delete(r['preview'],r['preview'])
    except Exception: pass
    with connect() as c:
     c.execute("UPDATE board_previews SET state='ended' WHERE id=?",(r['id'],))
    n+=1
   continue
  with connect() as c:
   t=c.execute('SELECT * FROM board_tasks WHERE id=?',(r['task'],)).fetchone(); gone=not r['task'] and not c.execute('SELECT 1 FROM projects WHERE id=?',(r['project'],)).fetchone()
   fp=''
   try: fp=bv_evidence(c,t)['candidate'] if t and t['handoff'] else ''
   except Exception: fp=r['candidate']
   sync=c.execute("SELECT status FROM tasks WHERE project=? AND target=? AND kind='sync' ORDER BY created DESC LIMIT 1",(r['preview'],r['device'])).fetchone()
   if r['state']=='starting' and sync and sync['status']=='done':
    c.execute("UPDATE board_previews SET state='running' WHERE id=?",(r['id'],)); n+=1
  why=('It expired' if r['expires']<=now else ('Its project was deleted' if gone else '') if not r['task'] else 'Its task ended' if not t or t['status'] in ('cancelled','done') else
       'The candidate changed: preview the new one' if fp and fp!=r['candidate'] else '')
  if why:
   if why.startswith('The candidate') and r['state']!='stale':
    with connect() as c: c.execute("UPDATE board_previews SET state='stale',why=? WHERE id=?",(why,r['id']))
   _stop(r['id'],why); n+=1
 from hubstore.preview_open import po_sweep   # 1.246.0: a preview opened on another device closes with it
 po_sweep(now)
 return n
