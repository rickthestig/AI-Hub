"""Deploy status and full task logs. A project's home device applies each new revision itself (a sync task: pull, then the after-pull commands that
computer configured, such as a deploy); this module keeps what those tasks printed, in full and with secrets stripped, and answers whether a saved
revision went live. Nothing here is specific to one setup: any project with a home device gets it, whatever its after-pull commands do.
New tables only (1.21.0), so an older hub ignores them after a rollback."""
import re, time
from hubstore.db import connect
from hubstore.lookups import _label, project
from hubstore.notify_events import alert_deploy_failed, alert_deploy_works
from hubstore.redact import redact

LOG_MAX=2_000_000; LOG_HEAD=200_000   # characters kept per task: the start and the end of a longer log
DEPLOY_ACTIONS=('deploy',)            # `run` tasks with this action name count as a deploy of what the home device has pulled
PULLED=re.compile(r'^Pulled revision (\d+) -> (\d+)',re.M)
ERROR=re.compile(r'(?i)(error|exception|traceback|failed|failure|fatal|refus|exit status [1-9]|timed out|not found)')
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS task_logs(task TEXT PRIMARY KEY,project TEXT,target TEXT,kind TEXT,name TEXT,revision INTEGER,status TEXT,finished REAL,size INTEGER NOT NULL,log TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS deploy_heads(project TEXT NOT NULL,target TEXT NOT NULL,pulled INTEGER,live INTEGER,live_at REAL,live_task TEXT,failed INTEGER,failed_at REAL,failed_task TEXT,PRIMARY KEY(project,target));
 ''')
def _keep(text):
 if len(text)<=LOG_MAX: return text
 cut=len(text)-LOG_MAX
 return text[:LOG_HEAD]+f'\n… {cut} characters cut from the middle of this log …\n'+text[-(LOG_MAX-LOG_HEAD):]
def _record(c,task_id,status,text):
 """Inside tasks_report's transaction: keep the whole (already redacted) output and move the project's deploy head for that device."""
 t=c.execute('SELECT * FROM tasks WHERE id=?',(task_id,)).fetchone()
 if not t: return
 now=time.time(); log=_keep(text)
 c.execute('INSERT OR REPLACE INTO task_logs VALUES(?,?,?,?,?,?,?,?,?,?)',(task_id,t['project'],t['target'],t['kind'],t['name'],t['revision'],status,now,len(text),log))
 if t['kind']=='sync': deploy=True
 elif t['kind']=='run' and t['name'] in DEPLOY_ACTIONS: deploy=False
 else: return
 head=c.execute('SELECT * FROM deploy_heads WHERE project=? AND target=?',(t['project'],t['target'])).fetchone()
 pulled=head['pulled'] if head else None
 m=PULLED.search(log)
 if m: pulled=max(pulled or 0,int(m.group(2)))
 if deploy: applied=int(m.group(2)) if m else (t['revision'] if status=='failed' else None)   # "Already at revision N" deployed nothing
 else: applied=pulled
 c.execute('INSERT INTO deploy_heads(project,target,pulled) VALUES(?,?,?) ON CONFLICT(project,target) DO UPDATE SET pulled=excluded.pulled',(t['project'],t['target'],pulled))
 if applied is None and status=='done' and deploy and t['revision']:   # 1.262.0: nothing to do there, said by a client that knows: what failed is over
  from hubstore.alert_faults import _fl_said_right
  if _fl_said_right(c,t['target']): alert_deploy_works(c,t['project'],t['target'],t['revision'])
 if applied is None or status not in ('done','failed'): return
 if status=='done':
  c.execute('UPDATE deploy_heads SET live=max(coalesce(live,0),?),live_at=?,live_task=? WHERE project=? AND target=?',(applied,now,task_id,t['project'],t['target'])); alert_deploy_works(c,t['project'],t['target'],applied)
 else:
  c.execute('UPDATE deploy_heads SET failed=?,failed_at=?,failed_task=? WHERE project=? AND target=?',(applied,now,task_id,t['project'],t['target']))
  if (head and head['live'] or 0)<=applied: alert_deploy_failed(c,t['project'],t['target'],applied,log)   # 1.262.0: not for a word that comes late, when a later one is live already; the owner's phone or chat, when alerts are on (hubstore/notify.py)
def _forget(c):
 """Logs go with their task (tasks_claim removes finished tasks after 14 days); heads go with their project."""
 c.execute('DELETE FROM task_logs WHERE task NOT IN (SELECT id FROM tasks)')
 c.execute('DELETE FROM deploy_heads WHERE project NOT IN (SELECT id FROM projects)')
def _lines(log,count=25):
 rows=[l for l in log.splitlines() if l.strip()]
 return dict(log_tail=rows[-count:],errors=[l[:400] for l in rows if ERROR.search(l)][-8:])
def _covers(t,rev):
 return (t['kind']=='sync' and (t['revision'] or 0)>=rev) or (t['kind']=='run' and t['name'] in DEPLOY_ACTIONS)
def _task(t): return {k:t[k] for k in ('id','kind','name','status','revision','created','claimed','finished')}
def _home(c,project_id,device,rev):
 head=c.execute('SELECT * FROM deploy_heads WHERE project=? AND target=?',(project_id,device)).fetchone()
 head=dict(head) if head else {}
 tasks=[t for t in c.execute('SELECT * FROM tasks WHERE project=? AND target=? ORDER BY created DESC LIMIT 30',(project_id,device)).fetchall() if _covers(t,rev)]
 seen=c.execute('SELECT last_seen FROM tokens WHERE id=?',(device,)).fetchone()
 out=dict(device=device,label=_label(c,device),last_seen=seen[0] if seen else None,live_revision=head.get('live'),pulled_revision=head.get('pulled'))
 live=(head.get('live') or 0)>=rev
 failed=(head.get('failed') or 0)>=rev and (head.get('failed_at') or 0)>(head.get('live_at') or 0)
 running,pending,held=([t for t in tasks if t['status']==s] for s in ('running','pending','held'))   # held: the deploy setting waits for approval
 declined=bool(tasks) and tasks[0]['status']=='skipped' and (tasks[0]['result'] or '').startswith('Declined')
 state='live' if live else 'deploying' if running else 'waiting' if pending else 'approval' if held else 'declined' if declined else 'failed' if failed else 'unknown'
 if state=='approval':
  for fn in HELD_NOTES:
   try: out.update(fn(c,held[0]) or {})
   except Exception: pass   # a note that fails leaves the state as it was
 shown=running or pending or held
 task_id=head.get('live_task') if live else head.get('failed_task') if state=='failed' or (failed and shown) else None
 if shown: out['task']=_task(shown[0])
 if task_id:
  log=c.execute('SELECT * FROM task_logs WHERE task=?',(task_id,)).fetchone()
  if log:
   out['last_attempt' if shown else 'task']=dict(id=log['task'],kind=log['kind'],name=log['name'],status=log['status'],revision=log['revision'],finished=log['finished'],log_size=log['size'])
   if state=='failed' or not live:
    out.update(_lines(log['log']))
    rec=_recovery(log['log'])   # 1.154.0: what putting the earlier version back came to (client aihub-1.80.0)
    if rec: out['recovery']=rec
 if failed and state!='failed': out['note']='The last attempt failed; a newer one is queued or running.'
 if state=='waiting':   # 1.323.0: a computer that works on something else takes one job at a time, and is not off
  busy=c.execute("SELECT kind,name,project,revision FROM tasks WHERE target=? AND status='running' ORDER BY claimed DESC LIMIT 1",(device,)).fetchone()
  if busy: out['busy_with']='another project' if busy['project']!=project_id else f"revision {busy['revision']}" if busy['revision'] else 'another job'
 out['state']=state
 try:   # 1.159.0: saved, pulled, tested and live, and the step that failed (hubstore/deploy_steps.py)
  from hubstore.deploy_steps import pipeline
  tid=head.get('failed_task') if state=='failed' else head.get('live_task') if live else None
  row=c.execute('SELECT log,revision FROM task_logs WHERE task=?',(tid,)).fetchone() if tid else None
  out.update(pipeline(rev,out,row[0] if row else '',row[1] if row else None))
 except Exception: pass   # the steps are extra; deploy_status answers as before without them
 return out
RECOVERY_RE=re.compile(r'^Recovery: (confirmed|failed|unknown|none) - (.*)$',re.M)
RECOVERY_NEXT=dict(confirmed='The earlier version runs again and is healthy. Fix the revision and save again to deploy it.',
 none='Nothing ran before, and the new services were stopped. Fix the revision and save again.',
 failed='Putting the earlier version back did not work: the service may be down or still on the failed version. Check it on that computer '
  '(docker compose ps and logs) and restart it by hand, then save a fix.',
 unknown='Whether the earlier version runs again could not be confirmed. Check it on that computer (docker compose ps) before anything else.')
def _recovery(log):
 """{state, detail, next} from a Docker deploy's log: the last "Recovery: ..." line its client wrote (aihub-1.80.0), or None."""
 found=RECOVERY_RE.findall(log or '')
 if not found: return None
 state,detail=found[-1]
 return dict(state=state,detail=detail.strip()[:500],next=RECOVERY_NEXT[state])
HELD_NOTES=[]   # function(c,held task) returning facts about why it waits (hubstore/git_link.py: `checks`, the CI gate; live_checks.py: `live_checks`)
STATUS_EXTRAS=[]   # function(c,project_id,revision) returning facts to add to deploy_status's answer (1.95.0, hubstore/live_checks.py)
MESSAGES=dict(
 live_checks="Waiting for the checks before going live: this project's checks run on each new revision, and what a save sends to its home computers waits until they pass (`live_checks` says how each stands). A check that fails keeps it waiting: fix it and save again, or the owner sends it anyway from the portal (Settings, Approvals).",
 checks="Waiting for the Git checks: the project's Git link holds what a save sends to its home computers until the checks on its commit pass (`checks` on each home says how they stand). The owner can send it anyway from the portal (Settings, Approvals).",
 live='Revision {rev} is live: every home device applied it (or a newer revision) and its after-pull commands succeeded.',
 deploying='A home device is applying it now. Ask again in a minute (wait_seconds waits for you); deploy_log shows the output so far once it finishes.',
 waiting='Queued: the home device takes it the next time it checks in (usually within a minute). If it stays queued, that computer may be off or its AI Hub agent stopped.',
 approval="Waiting for approval: this hub's deploy setting holds the save until the owner approves it in the portal (Settings, Approvals), or a maintainer of the project does on their own page where the owner allows that. Nothing pulls it before then.",
 declined='The owner declined this deploy in the portal, so the home device kept what it had. The next save asks again.',
 failed='The deploy failed. `errors` and `log_tail` show why; deploy_log with the task id gives the whole log. The revision stays pulled there, so a fix saved as a new revision deploys again (or queue a run task named deploy to retry).',
 unknown='No deploy of this revision is recorded: logs are kept 14 days, and a home device added later only gets revisions saved after it.',
 no_home='This project has no home device, so nothing applies its revisions automatically. A computer becomes its home with the AI Hub client: `aihub.py link --after-pull "COMMAND"` in the project folder there, then `aihub.py agent` keeps it applying each revision.')
def deploy_status(project_id: str,revision: int | None=None):
 """Did a saved revision go live? For each home device of the project (the computer that applies every new revision itself, with its own
 after-pull commands, such as a deploy): state live (applied, commands succeeded), deploying (running now), waiting (queued), approval (held
 for the owner's approval by the deploy setting), declined (the owner said no), failed (with `errors`, the end of the log and the task id for
 deploy_log) or unknown. `revision` defaults to the latest; a later revision that went live
 counts, because it contains the earlier ones. state no_home: nothing deploys this project."""
 with connect() as c:
  p=project(c,project_id); rev=p['revision'] if revision is None else revision
  if isinstance(rev,bool) or not isinstance(rev,int) or not 0<rev<=p['revision']: raise ValueError(f"revision must be 1 to {p['revision']}")
  homes=[r[0] for r in c.execute('SELECT device FROM homes WHERE project=? ORDER BY device',(project_id,))]
  rows=[_home(c,project_id,d,rev) for d in homes]
  extra={}
  for fn in STATUS_EXTRAS:
   try: extra.update(fn(c,project_id,rev) or {})
   except Exception: pass   # an extra that fails leaves the answer as it was
 states=[r['state'] for r in rows]
 state='no_home' if not rows else 'live' if all(s=='live' for s in states) else next(s for s in ('failed','deploying','waiting','approval','declined','unknown') if s in states)
 message=MESSAGES[state].format(rev=rev)
 waiting=[r for r in rows if r['state']=='approval']
 if state=='approval' and all((r.get('checks') or r.get('live_checks')) and all((r.get(k) or {}).get('ci_only',True) for k in ('checks','live_checks')) for r in waiting):
  message=MESSAGES['live_checks' if any(r.get('live_checks') for r in waiting) else 'checks']   # held only by a gate that lets it go on its own
 if state=='approval' and waiting and all(r.get('parts') for r in waiting) and 'parts' in MESSAGES: message=MESSAGES['parts']   # 1.154.0: a save in parts
 bad=[r['recovery'] for r in rows if r.get('recovery') and r['recovery']['state'] in ('failed','unknown')]
 if state=='failed' and bad: message+=' Recovery '+bad[0]['state']+': '+bad[0]['next']   # 1.154.0: never shown as recovered until confirmed
 busy=next((r['busy_with'] for r in rows if r.get('busy_with')),'')
 if state=='waiting' and busy: message=f'Queued: the home device is busy with {busy} and takes this one when that has ended.'   # 1.323.0
 where=[r['failed_step'] for r in rows if r.get('failed_step')]
 if state=='failed' and where: message+=' Failed at '+where[0]+'.'   # 1.159.0: the step that failed (hubstore/deploy_steps.py)
 return dict(project=project_id,revision=rev,latest=p['revision'],state=state,message=message,homes=rows,**extra)
def deploy_log(task_id: str,offset: int | None=None,limit: int=20000,find: str=''):
 """The whole output of a device task (a deploy, a sync, a run action), with secrets stripped: deploy_status names the task. By default the last
 `limit` characters (up to 200000); pass offset to read from that character on (next_offset continues). `find` instead lists the lines that
 contain that text (up to 200, with line numbers). Kept while the task is (14 days after it finished)."""
 if not isinstance(task_id,str) or not task_id: raise ValueError('Supply the task id (deploy_status or tasks_list shows it)')
 if isinstance(limit,bool) or not isinstance(limit,int): raise ValueError('limit must be a whole number')
 limit=max(1000,min(limit,200000))
 with connect() as c:
  r=c.execute('SELECT * FROM task_logs WHERE task=?',(task_id,)).fetchone()
  if not r:
   t=c.execute('SELECT status FROM tasks WHERE id=?',(task_id,)).fetchone()
   if not t: raise ValueError('Task not found')
   raise ValueError('No log for this task yet: it is '+t['status'] if t['status'] in ('pending','running','held') else 'No full log for this task: it finished before this hub kept full logs; tasks_list has the end of its output')
  out=dict(task=r['task'],project=r['project'],device=r['target'],label=_label(c,r['target']),kind=r['kind'],name=r['name'],status=r['status'],revision=r['revision'],finished=r['finished'],size=r['size'],stored=len(r['log']))
  log=r['log']
 if isinstance(find,str) and find.strip():
  needle=find.strip().casefold()
  out['matches']=[{'line':n,'text':l[:400]} for n,l in enumerate(log.splitlines(),1) if needle in l.casefold()][:200]
  return out
 if offset is None: start=max(0,len(log)-limit)
 elif isinstance(offset,bool) or not isinstance(offset,int): raise ValueError('offset must be a whole number')
 else: start=max(0,min(offset,len(log)))
 text=log[start:start+limit]
 out.update(offset=start,text=text,next_offset=start+len(text) if start+len(text)<len(log) else None)
 return out
