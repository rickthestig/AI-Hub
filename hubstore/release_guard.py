"""Release safeguards for projects that deploy to Docker stacks (hub 1.165.0 with client aihub-1.82.0; December 20 review, larger proposal 3;
docs/release-safeguards.md).

Per project, an owner sets (Work Log, Release safeguards, or release_rules_set):

- Staged promotion: a stage computer (one that allows Docker deploys; a disposable host is best). Each new revision first runs there as a
  private stage of its own (a copy of the revision's files in a stage project, started like a preview: ports only on 127.0.0.1, sample-data
  flags, client aihub-1.81.0+). What a save sends to the project's home computers waits (a deploy gate, like the checks before going live)
  until the stage started healthy, then goes. A stage that fails keeps the homes on what they run and tells the owner; a newer save stages
  again. The stage is taken down with its volumes and its project deleted once it has answered.
- An observation window: for 1 to 120 minutes after a home went live, its computer watches the stack (deploy_observe, client aihub-1.82.0).
- Per-service rules for a service that turns unhealthy or stops in that window: rollback (the default), pause or ignore.

A rollback only goes to a KNOWN COMPATIBLE version: the newest revision that went live and passed its observation here, when the failed
revision kept its compose file and its data schema the same. A project states its schema in deploy/release.json, {"schema": 3,
"reversible": false}: a revision that changes the schema and does not say it is reversible cannot be rolled back over, since the earlier
version might not read the data. With no such version, or a service whose rule is pause, the hub PAUSES for the owner: the failing version
keeps running as it is, new saves wait, and the owner resumes (release_resume) once it is fixed. The computer puts back the noted images of
that revision (deploy_rollback) and confirms each service runs one of them and is healthy; a rollback it cannot confirm pauses too.

New tables only; plain SQL (SQLite and PostgreSQL)."""
import json, re, time
from hubstore import deploys as _deploys, tasks as _tasks
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.save_hooks import register_after

RG_RULES=('rollback','pause','ignore')
RG_OBSERVE=(0,120)
RG_STAGE_HOURS=2        # a stage that has not answered after this long fails
RG_GRACE=24*3600        # a stage whose computer never answers the teardown: its project goes after a day anyway
RG_SERVICES=30
RG_SERVICE=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,62}')
COMPOSE_NAMES=('deploy/compose.yaml','deploy/compose.yml','deploy/docker-compose.yaml','deploy/docker-compose.yml',
               'compose.yaml','compose.yml','docker-compose.yaml','docker-compose.yml')   # the client's order (aihubclient/docker_deploy.py)
RELEASE_FILE='deploy/release.json'
UNHEALTHY=re.compile(r'^Unhealthy: (\S+)(.*)$',re.M)

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS release_rules(project TEXT PRIMARY KEY,rules TEXT NOT NULL,updated REAL NOT NULL,by TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS release_runs(project TEXT NOT NULL,revision INTEGER NOT NULL,phase TEXT NOT NULL,stage_project TEXT NOT NULL DEFAULT '',
  stage_device TEXT NOT NULL DEFAULT '',stage_state TEXT NOT NULL DEFAULT '',teardown TEXT NOT NULL DEFAULT '',stage_since REAL,home TEXT NOT NULL DEFAULT '',
  task TEXT NOT NULL DEFAULT '',known_good INTEGER,reason TEXT NOT NULL DEFAULT '',started REAL NOT NULL,updated REAL NOT NULL,PRIMARY KEY(project,revision));
 CREATE TABLE IF NOT EXISTS release_good(project TEXT NOT NULL,revision INTEGER NOT NULL,home TEXT NOT NULL DEFAULT '',at REAL NOT NULL,PRIMARY KEY(project,revision,home));
 CREATE TABLE IF NOT EXISTS release_holds(task TEXT PRIMARY KEY,project TEXT NOT NULL,since REAL NOT NULL);
 ''')

# ---- rules ---------------------------------------------------------------------------------------------------------------------------------
def _rules(c,pid):
 r=c.execute('SELECT rules FROM release_rules WHERE project=?',(pid,)).fetchone()
 try: return json.loads(r[0]) if r else None
 except ValueError: return None

def release_rules_get(project_id: str):
 """Admin: a project's release safeguards (stage computer, observation minutes, rules per service) and where its releases stand."""
 return release_status(project_id)

def release_rules_set(project_id: str,stage_device: str='',observe_minutes: int=0,default_rule: str='rollback',services: dict | None=None,by: str='web'):
 """Admin: set a project's release safeguards. stage_device: a computer that allows Docker deploys where each new revision runs first as a
 private stage before the homes get it ('' for none). observe_minutes: 0 to 120 minutes a home watches the stack after it went live (0 for
 none). default_rule and services ({service: rule}): what a service that turns unhealthy in that window gets: rollback (only to a known
 compatible version, otherwise a pause), pause (wait for the owner) or ignore. With no stage computer and no observation the safeguards
 are removed."""
 from hubstore.lookups import project
 if not isinstance(stage_device,str): raise ValueError('stage_device is a computer key id')
 if isinstance(observe_minutes,bool) or not isinstance(observe_minutes,int) or not RG_OBSERVE[0]<=observe_minutes<=RG_OBSERVE[1]: raise ValueError('observe_minutes is 0 to 120')
 if default_rule not in RG_RULES: raise ValueError('a rule is rollback, pause or ignore')
 services=services or {}
 if not isinstance(services,dict) or len(services)>RG_SERVICES or not all(isinstance(k,str) and RG_SERVICE.fullmatch(k) and v in RG_RULES for k,v in services.items()):
  raise ValueError(f'services maps up to {RG_SERVICES} service names to rollback, pause or ignore')
 with connect() as c:
  project(c,project_id)
  if stage_device:
   from hubstore.previews import _computer_for
   _computer_for(c,project_id,stage_device)
  if not stage_device and not observe_minutes:
   c.execute('DELETE FROM release_rules WHERE project=?',(project_id,))
  else:
   rules=dict(stage_device=stage_device,observe_minutes=observe_minutes,default_rule=default_rule,services=dict(sorted(services.items())))
   c.execute('INSERT INTO release_rules(project,rules,updated,by) VALUES(?,?,?,?) ON CONFLICT(project) DO UPDATE SET rules=excluded.rules,updated=excluded.updated,by=excluded.by',
             (project_id,json.dumps(rules),time.time(),str(by)[:80]))
  if not stage_device:   # no stage any more: nothing waits for one
   for (t,) in c.execute("SELECT h.task FROM release_holds h WHERE h.project=?",(project_id,)).fetchall():
    if not _paused(c,project_id): _release(c,t)
 return release_status(project_id)

# ---- the gate on deploys -------------------------------------------------------------------------------------------------------------------
def _paused(c,pid):
 return c.execute("SELECT revision,reason FROM release_runs WHERE project=? AND phase='paused' ORDER BY revision DESC LIMIT 1",(pid,)).fetchone()

def _rg_gate(c,pid):
 r=_rules(c,pid)
 return bool(r and r.get('stage_device')) or bool(_paused(c,pid))
def _rg_gated(c,task_id,pid,owner_hold,was_held,gate):
 if _rg_gate(c,pid): c.execute('INSERT OR IGNORE INTO release_holds(task,project,since) VALUES(?,?,?)',(task_id,pid,time.time()))
_tasks.GATES.append(_rg_gate); _tasks.GATED.append(_rg_gated)
_tasks.GATE_HOLDS['release']=lambda c,task_id:bool(c.execute('SELECT 1 FROM release_holds WHERE task=?',(task_id,)).fetchone())
def _release(c,task_id):
 c.execute('DELETE FROM release_holds WHERE task=?',(task_id,))
 _tasks.gate_release(c,task_id,'release')

def _held_view(c,task):
 h=c.execute('SELECT 1 FROM release_holds WHERE task=?',(task['id'],)).fetchone()
 if not h: return {}
 p=_paused(c,task['project'])
 if p: return dict(release=dict(state='paused',note=f"Releases are paused after revision {p['revision']}: {p['reason']}"))
 r=c.execute('SELECT revision,phase,reason FROM release_runs WHERE project=? ORDER BY revision DESC LIMIT 1',(task['project'],)).fetchone()
 note=(f"Waiting for the stage of revision {r['revision']}: {r['phase'].replace('_',' ')}"+(f" ({r['reason']})" if r['reason'] else '')) if r else 'Waiting for its stage to start'
 return dict(release=dict(state=r['phase'] if r else 'queued',note=note))
_deploys.HELD_NOTES.append(_held_view)

@register_after
def _rg_after(c,project_id,revision,old,new,holder):
 """A save to a project with a stage computer: its revision is queued for a stage (the sweep starts it)."""
 r=_rules(c,project_id)
 if r and r.get('stage_device'):
  now=time.time()
  c.execute("INSERT OR IGNORE INTO release_runs(project,revision,phase,stage_device,started,updated) VALUES(?,?,'queued',?,?,?)",(project_id,revision,r['stage_device'],now,now))

# ---- compatibility -------------------------------------------------------------------------------------------------------------------------
def _release_info(c,pid,rev):
 """(schema, reversible, compose hash) of a revision."""
 from hubstore.lookups import _manifest
 from hubstore.project_state import _text
 man=_manifest(c,pid,rev) or {}
 compose=next((man[n] for n in COMPOSE_NAMES if n in man),'')
 schema,reversible=0,False
 if RELEASE_FILE in man:
  try:
   d=json.loads(_text(c,man[RELEASE_FILE]) or '{}')
   schema=int(d.get('schema') or 0); reversible=d.get('reversible') is True
  except (TypeError,ValueError): schema,reversible=None,False   # unreadable: never treated as compatible
 return schema,reversible,compose

def rg_compatible(c,pid,good,bad):
 """(ok, why) whether going back from revision `bad` to revision `good` is known to be safe."""
 gs,_,gc=_release_info(c,pid,good); bs,brev,bc=_release_info(c,pid,bad)
 if gs is None or bs is None: return False,f'{RELEASE_FILE} could not be read, so whether the data still fits revision {good} is unknown'
 if gs!=bs and not brev: return False,f'revision {bad} changed the data schema from {gs} to {bs} and does not say it is reversible ({RELEASE_FILE}), so revision {good} might not read the data'
 if gc!=bc: return False,f'the compose file changed since revision {good}, so its images may not fit it'
 return True,f'revision {good} passed its observation and has the same compose file and data schema'

# ---- runs ----------------------------------------------------------------------------------------------------------------------------------
def _run(c,pid,rev):
 return c.execute('SELECT * FROM release_runs WHERE project=? AND revision=?',(pid,rev)).fetchone()
def _set(c,pid,rev,**kw):
 kw['updated']=time.time()
 c.execute('UPDATE release_runs SET '+','.join(f'{k}=?' for k in kw)+' WHERE project=? AND revision=?',(*kw.values(),pid,rev))
def _alert(title,body,pid):
 try:
  from hubstore.notify_send import notify_event
  from hubstore.places import place_project
  notify_event('deploys',_cut(title,120),_cut(body,600),also=('alerts',),open=place_project(pid))
 except Exception: pass

def _pause(c,pid,rev,why,home=''):
 if not _run(c,pid,rev):
  now=time.time(); c.execute("INSERT INTO release_runs(project,revision,phase,home,started,updated) VALUES(?,?,'paused',?,?,?)",(pid,rev,home,now,now))
 _set(c,pid,rev,phase='paused',reason=_cut(why,400)); why+=_rg_log(c,pid,rev)
 return lambda: _alert(f'Releases paused on revision {rev}',f'{why}. The version that is running stays as it is and new saves wait until you resume (Work Log, Release safeguards).',pid)

def _rg_log(c,pid,rev):
 from hubstore.app_errors import ae_note   # 1.278.0, here: app_errors comes later (store.py MODULES)
 return ae_note(c,pid,rev)
def _good(c,pid,rev,home):
 c.execute('INSERT OR IGNORE INTO release_good(project,revision,home,at) VALUES(?,?,?,?)',(pid,rev,home,time.time()))

def _known_good(c,pid,rev,home):
 r=c.execute('SELECT max(revision) FROM release_good WHERE project=? AND home=? AND revision<?',(pid,home,rev)).fetchone()
 return r[0] if r and r[0] else None

def _docker_home(c,pid,device):
 return bool(c.execute('SELECT 1 FROM deploy_targets WHERE project=? AND device=?',(pid,device)).fetchone())

def _rg_reported(c,task,status,text):
 """tasks_report: a home's deploy, a stage's answer, a watch or a rollback."""
 kind=task['kind']; pid=task['project']
 if kind=='deploy_setup' and status!='done':
  st=c.execute("SELECT project,revision FROM release_runs WHERE stage_project=? AND phase='staging'",(pid,)).fetchone()
  if st: return _stage_answered(c,st['project'],st['revision'],status,text)
  return None
 if kind=='sync':
  st=c.execute("SELECT project,revision FROM release_runs WHERE stage_project=? AND phase='staging'",(pid,)).fetchone()
  if st: return _stage_answered(c,st['project'],st['revision'],status,text)
  rules=_rules(c,pid)
  if not rules or status!='done' or not task['revision']: return None
  rev=task['revision']; now=time.time()
  if not _run(c,pid,rev): c.execute("INSERT INTO release_runs(project,revision,phase,started,updated) VALUES(?,?,'live',?,?)",(pid,rev,now,now))
  if rules.get('observe_minutes') and _docker_home(c,pid,task['target']):
   tid=_tasks._queue(c,pid,task['target'],'deploy_observe',str(rules['observe_minutes']),rev,'AI Hub')
   _set(c,pid,rev,phase='observing',home=task['target'],task=tid or '')
  else:
   _set(c,pid,rev,phase='kept',home=task['target'],reason='live; no observation window' if not rules.get('observe_minutes') else 'live; this home is not a Docker stack, so it was not watched')
   _good(c,pid,rev,task['target'])
  return None
 if kind=='deploy_observe':
  run=c.execute("SELECT * FROM release_runs WHERE task=?",(task['id'],)).fetchone()
  if not run: return None
  rev,home=run['revision'],run['home']
  if status=='done': _set(c,pid,rev,phase='kept',reason='passed its observation window'); _good(c,pid,rev,home); return None
  if status=='skipped':
   last=[l for l in (text or '').splitlines() if l.strip()][-1:]
   _set(c,pid,rev,phase='unobserved',reason=_cut('the computer could not watch it'+(': '+last[0] if last else ''),300)); return None
  return _unhealthy(c,pid,rev,home,text)
 if kind=='deploy_rollback':
  run=c.execute("SELECT * FROM release_runs WHERE task=?",(task['id'],)).fetchone()
  if not run: return None
  if status=='done' and 'Recovery: confirmed' in (text or ''):
   _set(c,pid,run['revision'],phase='rolled_back',reason=f"went back to revision {run['known_good']}, which runs and is healthy")
   rev,kg=run['revision'],run['known_good']; said=_rg_log(c,pid,rev)
   return lambda: _alert(f'Rolled back revision {rev}',f'Revision {rev} turned unhealthy after it went live, so its computer went back to revision {kg}, which runs and is healthy{said}. Fix the revision and save again.',pid)
  last=[l for l in (text or '').splitlines() if l.strip()][-1:] or ['no answer']
  return _pause(c,pid,run['revision'],'going back to revision '+str(run['known_good'])+' could not be confirmed: '+_cut(last[0],200),run['home'])
 return None
_tasks.REPORTED.append(_rg_reported)

def _unhealthy(c,pid,rev,home,text):
 """A watch saw services turn unhealthy: each gets its rule; a rollback only to a known compatible version, otherwise a pause."""
 rules=_rules(c,pid) or {}
 found=[(m.group(1),m.group(2).strip()) for m in UNHEALTHY.finditer(text or '')] or [('(all)','the watch failed')]
 rule={s:(rules.get('services') or {}).get(s,rules.get('default_rule','rollback')) for s,_ in found}
 what=', '.join(f'{s} {w}'.strip() for s,w in found)
 if all(v=='ignore' for v in rule.values()):
  _set(c,pid,rev,phase='kept_unhealthy',reason=_cut(f'unhealthy but its rule is ignore: {what}',300)); return None
 if any(v=='pause' for v in rule.values()):
  return _pause(c,pid,rev,f"{what}; the rule for {', '.join(s for s,v in rule.items() if v=='pause')} is pause",home)
 kg=_known_good(c,pid,rev,home)
 if not kg: return _pause(c,pid,rev,f'{what}; no earlier version passed its observation on this computer, so there is nothing known to go back to',home)
 ok,why=rg_compatible(c,pid,kg,rev)
 if not ok: return _pause(c,pid,rev,f'{what}; {why}',home)
 tid=_tasks._queue(c,pid,home,'deploy_rollback',f'r{kg}',rev,'AI Hub')
 _set(c,pid,rev,phase='rolling_back',task=tid or '',known_good=kg,reason=_cut(f'{what}; going back to revision {kg}: {why}',400))
 return None

# ---- stages --------------------------------------------------------------------------------------------------------------------------------
def _stage_answered(c,pid,rev,status,text):
 """The stage of a revision answered: on success the homes' held deploys of that revision go; on failure they keep waiting."""
 if status=='done':
  _set(c,pid,rev,phase='staged',reason='its stage started healthy')
  if not _paused(c,pid):
   for r in c.execute("SELECT h.task FROM release_holds h JOIN tasks t ON t.id=h.task WHERE h.project=? AND t.status='held' AND t.revision<=?",(pid,rev)).fetchall():
    _release(c,r['task'])
  return None
 last=[l for l in (text or '').splitlines() if l.strip()][-3:]
 why=' | '.join(last) or 'no output'
 _set(c,pid,rev,phase='stage_failed',reason=_cut(why,400))
 return lambda: _alert(f'Stage of revision {rev} failed',f'The stage did not start healthy, so the home computers keep what they run: {why}. Save a fix, or send it anyway (Work Log, Release safeguards).',pid)

def _stage_start(pid,rev,device):
 """Make the stage project from the revision's files and point it at the stage computer as a preview-like stack of its own."""
 from hubstore.projects import create_project
 from hubstore.revisions import checkpoint
 from hubstore.deploy_targets import choose
 from hubstore.lookups import _manifest
 with connect() as c:
  files=_manifest(c,pid,rev); name=c.execute('SELECT name FROM projects WHERE id=?',(pid,)).fetchone()
 p=create_project(_cut(f"Stage: {name[0] if name else pid} r{rev}",110),f'A private stage of revision {rev} of {pid}. It runs only on the computer\'s own address and is taken down and deleted by itself.')
 spid=p['id']
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  choose(c,spid,f'{device}:new','AI Hub')
  c.execute("UPDATE tasks SET name='preview' WHERE project=? AND target=? AND kind='deploy_setup' AND status IN ('pending','held')",(spid,device))
  _set(c,pid,rev,phase='staging',stage_project=spid,stage_device=device,stage_state='running',stage_since=time.time())
 checkpoint(spid,0,f'Stage of revision {rev} of {pid}',hashes=files,device='AI Hub',event_id=f'stage-{pid}-{rev}')
 with connect() as c:
  c.execute("UPDATE tasks SET status='pending' WHERE project=? AND target=? AND kind='sync' AND status='held'",(spid,device))   # the owner's rule is the yes
 return spid

def _stage_stop(c,r):
 """Queue the teardown of a run's stage (inside the caller's transaction)."""
 if not r['stage_project'] or r['stage_state'] not in ('running',): return
 c.execute("DELETE FROM tasks WHERE project=? AND target=? AND kind IN ('sync','deploy_setup') AND status IN ('pending','held')",(r['stage_project'],r['stage_device']))
 tid=_tasks._queue(c,r['stage_project'],r['stage_device'],'deploy_teardown','preview',0,'AI Hub')
 c.execute("UPDATE release_runs SET stage_state='stopping',teardown=?,stage_since=? WHERE project=? AND revision=?",(tid or '',time.time(),r['project'],r['revision']))

def rg_sweep(now=None):
 """Start the stage of the newest queued revision of each project (older queued ones are replaced), fail a stage that has not answered in
 time, take down stages that answered, and delete their projects once their computer took them down (or after a day). Returns changes."""
 now=now or time.time(); n=0
 with connect() as c:
  queued=[dict(r) for r in c.execute("SELECT * FROM release_runs WHERE phase='queued' ORDER BY project,revision")]
 newest={}
 for r in queued: newest[r['project']]=r
 with connect() as c:
  for r in queued:
   if newest[r['project']]['revision']!=r['revision']: _set(c,r['project'],r['revision'],phase='replaced',reason=f"revision {newest[r['project']]['revision']} was saved before its stage started"); n+=1
  for r in [dict(x) for x in c.execute("SELECT * FROM release_runs WHERE phase='staging'")]:
   later=[x for x in newest.values() if x['project']==r['project'] and x['revision']>r['revision']]
   if later: _set(c,r['project'],r['revision'],phase='replaced',reason=f"revision {later[0]['revision']} was saved meanwhile"); _stage_stop(c,dict(r,phase='replaced')); n+=1
   elif now-(r['stage_since'] or now)>RG_STAGE_HOURS*3600:
    _set(c,r['project'],r['revision'],phase='stage_failed',reason='the stage computer did not answer in time'); _stage_stop(c,r); n+=1
  for r in [dict(x) for x in c.execute("SELECT * FROM release_runs WHERE stage_state='running' AND phase NOT IN ('staging')")]:
   _stage_stop(c,r); n+=1
 for r in newest.values():
  rules=None
  with connect() as c: rules=_rules(c,r['project'])
  if not rules or not rules.get('stage_device'):
   with connect() as c: _set(c,r['project'],r['revision'],phase='replaced',reason='the stage computer was taken off'); continue
  try: _stage_start(r['project'],r['revision'],rules['stage_device']); n+=1
  except Exception as e:
   with connect() as c: _set(c,r['project'],r['revision'],phase='stage_failed',reason=_cut('the stage could not start: '+str(e),300))
   _alert(f"Stage of revision {r['revision']} could not start",str(e),r['project'])
 with connect() as c:
  stopping=[dict(x) for x in c.execute("SELECT * FROM release_runs WHERE stage_state='stopping'")]
 from hubstore.revisions import project_delete
 for r in stopping:
  with connect() as c:
   t=c.execute('SELECT status FROM tasks WHERE id=?',(r['teardown'],)).fetchone() if r['teardown'] else None
  if (t and t['status'] in ('done','failed','skipped')) or now-(r['stage_since'] or now)>RG_GRACE or not r['teardown']:
   try: project_delete(r['stage_project'],r['stage_project'])
   except Exception: pass
   with connect() as c: c.execute("UPDATE release_runs SET stage_state='gone' WHERE project=? AND revision=?",(r['project'],r['revision']))
   n+=1
 return n

# ---- the owner's part ----------------------------------------------------------------------------------------------------------------------
def release_resume(project_id: str,note: str=''):
 """Admin: end a pause: the deploys that waited go (unless a stage still has to pass), and the next unhealthy window is judged afresh."""
 with connect() as c:
  p=_paused(c,project_id)
  if not p: raise ValueError('Releases of this project are not paused')
  _set(c,project_id,p['revision'],phase='resumed',reason=_cut('resumed by the owner'+(': '+str(note).strip() if str(note or '').strip() else ''),300))
  if not (_rules(c,project_id) or {}).get('stage_device'):
   for (t,) in c.execute('SELECT task FROM release_holds WHERE project=?',(project_id,)).fetchall(): _release(c,t)
 return release_status(project_id)

def release_send_anyway(project_id: str):
 """Admin: send the deploys that wait for a stage now, without it (a pause still has to be resumed first)."""
 with connect() as c:
  if _paused(c,project_id): raise ValueError('Releases are paused: resume them first')
  held=c.execute('SELECT task FROM release_holds WHERE project=?',(project_id,)).fetchall()
  for (t,) in held: _release(c,t)
  for r in c.execute("SELECT revision FROM release_runs WHERE project=? AND phase IN ('queued','staging','stage_failed')",(project_id,)).fetchall():
   _set(c,project_id,r['revision'],phase='sent_anyway',reason='sent to the homes without a stage by the owner')
 return dict(release_status(project_id),sent=len(held))

def release_status(project_id: str):
 """Admin: a project's release safeguards, whether releases are paused, deploys waiting for them, and the latest releases with their phase:
 queued, staging, staged, stage_failed, replaced, sent_anyway, live, observing, kept, kept_unhealthy, unobserved, rolling_back, rolled_back,
 paused or resumed."""
 from hubstore.lookups import project
 with connect() as c:
  project(c,project_id)
  rules=_rules(c,project_id); p=_paused(c,project_id)
  runs=[dict(r) for r in c.execute('SELECT * FROM release_runs WHERE project=? ORDER BY revision DESC LIMIT 15',(project_id,))]
  good=[r[0] for r in c.execute('SELECT DISTINCT revision FROM release_good WHERE project=? ORDER BY revision DESC LIMIT 5',(project_id,))]
  waiting=c.execute("SELECT count(*) FROM release_holds h JOIN tasks t ON t.id=h.task WHERE h.project=? AND t.status='held'",(project_id,)).fetchone()[0]
 from hubstore.app_errors import ae_count   # 1.278.0
 with connect() as c:
  for r in runs: r['errors']=ae_count(c,project_id,r['revision'])
 for r in runs:
  for k in ('stage_since','teardown'): r.pop(k,None)
 return dict(project=project_id,rules=rules,paused=dict(revision=p['revision'],reason=p['reason']) if p else None,waiting=waiting,
  known_good=good,runs=runs,release_file=RELEASE_FILE,
  note='A rollback goes only to a revision that passed its observation here with the same compose file and data schema; otherwise releases pause for you.')

def rg_health(project_id):
 """Lines for project health: a pause, a failed stage, a rollback."""
 out=[]
 with connect() as c:
  p=_paused(c,project_id)
  if p: out.append(f"Releases are paused after revision {p['revision']}: {p['reason']}")
  r=c.execute('SELECT revision,phase,reason FROM release_runs WHERE project=? ORDER BY revision DESC LIMIT 1',(project_id,)).fetchone()
  if r and r['phase']=='stage_failed': out.append(f"The stage of revision {r['revision']} failed: {r['reason']}")
  if r and r['phase']=='rolled_back': out.append(f"Revision {r['revision']} was rolled back: {r['reason']}")
 return out
