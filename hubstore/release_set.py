"""Coordinated releases (hub 1.187.0; RELEASE-SET of the roadmap's longer-term features, docs/orchestration-roadmap.md; docs/release-sets.md).

A release set is one versioned plan for releasing several projects (services) together:

- release_set_plan orders the projects so that every provider comes before the projects that use it (the project graph and contract files,
  hubstore/graph.py and hubstore/contracts.py), and gives each step its revision, its owners (the hub's owner and the project's maintainers),
  its compatibility window (whether every user of it still finds the contract fields it reads, from contracts_check), its rollback limit
  (whether the revision changes the data schema without saying it is reversible, deploy/release.json, hubstore/release_guard.py), and the
  gates and Git actions that already apply to it (release safeguards, checks before going live, the Git link). Saving a plan again with the
  same name makes a new version; old versions never change.
- release_set_rehearse runs the plan in order, one step at a time, with each project's own scheduled test on the step's revision (a run of
  kind 'release'). A step whose revision cannot be rolled back waits for an owner's decision (release_set_decide) before it runs. When a step
  fails, every later step is stopped and never runs, and the evidence of the steps before it (their runs and results) is kept as it was.
- A step runs once per rehearsal: a step that has a run is never sent again, and a plan version has one rehearsal at a time, so nothing is
  launched twice. A rehearsal deploys nothing: real deploys stay with each project's own gates and Git actions.

New tables only; plain SQL."""
import json, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _manifest, project

RS_PROJECTS=12; RS_KEEP=50
NAME=re.compile(r'^[A-Za-z0-9][A-Za-z0-9 ._-]{0,79}$')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS relset_plans(id TEXT PRIMARY KEY,name TEXT NOT NULL,version INTEGER NOT NULL,steps TEXT NOT NULL,created REAL NOT NULL,
  by TEXT NOT NULL DEFAULT '',UNIQUE(name,version));
 CREATE TABLE IF NOT EXISTS relset_runs(id TEXT PRIMARY KEY,plan TEXT NOT NULL,state TEXT NOT NULL,steps TEXT NOT NULL,created REAL NOT NULL,
  updated REAL NOT NULL,by TEXT NOT NULL DEFAULT '',why TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS relset_runs_plan ON relset_runs(plan,state);
 ''')

def _order(c,ids):
 """Providers before the projects that use them (a stable topological order); ValueError on a cycle."""
 from hubstore.contracts import _consumers
 uses={p:set() for p in ids}
 for p in ids:
  for cid,_n,_how in _consumers(c,p,''):
   if cid in uses and cid!=p: uses[cid].add(p)
 out=[]; left=list(ids)
 while left:
  ready=[p for p in left if not (uses[p]-set(out))]
  if not ready: raise ValueError('These projects use each other in a circle: no order can release them safely ('+', '.join(left)+')')
  out.append(ready[0]); left.remove(ready[0])
 return out,uses

def _owners(c,pid):
 owners=['the hub owner']
 try:
  for r in c.execute("SELECT u.name FROM project_members m JOIN users u ON u.id=m.user WHERE m.project=? AND m.role='maintainer'",(pid,)): owners.append(r['name'])
 except Exception: pass
 return owners

def _previous(c,pid,rev):
 """The revision this one would replace: the newest that went live and passed its observation, else the one before it."""
 r=c.execute('SELECT max(revision) FROM release_good WHERE project=? AND revision<?',(pid,rev)).fetchone()
 return (r[0] if r and r[0] else max(rev-1,0))

def _step(c,pid,uses):
 from hubstore.release_guard import _release_info, _rules
 p=project(c,pid); rev=p['revision']
 if not rev: raise ValueError(f"{p['name']} has no saved revision")
 prev=_previous(c,pid,rev)
 schema,reversible,_comp=_release_info(c,pid,rev)
 old_schema=_release_info(c,pid,prev)[0] if prev else schema
 if schema is None: limit=dict(rollback=False,why='deploy/release.json could not be read: rolling back is not known to be safe')
 elif prev and old_schema!=schema and not reversible: limit=dict(rollback=False,why=f'the data schema goes from {old_schema} to {schema} and is not marked reversible: once it runs, going back may not read the data')
 else: limit=dict(rollback=True,why='same data schema as the version it replaces' if old_schema==schema else 'the schema change is marked reversible')
 window=dict(state='no contract users',users=[])
 if CONTRACT_OF(c,pid,rev):
  try:
   from hubstore.contracts import contracts_check
   v=contracts_check(pid,'')
   cons=v.get('consumers') or []
   window=dict(state='compatible' if all(x.get('state')=='ok' for x in cons) else 'check users',users=[dict(project=x.get('name'),state=x.get('state')) for x in cons])
  except Exception as e: window=dict(state='unknown',why=_cut(str(e),200),users=[])
 gates=[]
 rules=_rules(c,pid) or {}
 if rules.get('stage_device'): gates.append('release safeguards: staged promotion')
 if rules.get('observe_minutes'): gates.append(f"release safeguards: {rules['observe_minutes']} minute observation")
 try:
  if c.execute('SELECT 1 FROM live_checks WHERE project=?',(pid,)).fetchone(): gates.append('checks before going live')
 except Exception: pass
 try:
  if c.execute('SELECT 1 FROM git_links WHERE project=?',(pid,)).fetchone(): gates.append('Git link: its own Git actions')
 except Exception: pass
 test=c.execute("SELECT id,check_name FROM mt_schedules WHERE project=? AND state='on' ORDER BY created LIMIT 1",(pid,)).fetchone()
 return dict(project=pid,name=p['name'],revision=rev,replaces=prev,after=sorted(uses[pid]),owners=_owners(c,pid),compatibility=window,rollback=limit,
             gates=gates,test=dict(schedule=test['id'],check=test['check_name']) if test else None)

def CONTRACT_OF(c,pid,rev):
 man=_manifest(c,pid,rev) or {}
 return 'contracts/provides.json' in man

def release_set_plan(name: str,projects: list,by: str='web'):
 """Admin: a versioned release plan for several projects released together: their order (providers first), and per step the revision,
 owners, compatibility window, rollback limit, the gates and Git actions that apply and the scheduled test a rehearsal runs. Saving the same
 name again makes the next version."""
 if not isinstance(name,str) or not NAME.match(name.strip()): raise ValueError('name is up to 80 letters, digits, spaces, dots, dashes and underscores')
 if not isinstance(projects,list) or not 2<=len(projects)<=RS_PROJECTS or len(set(projects))!=len(projects): raise ValueError(f'projects lists 2 to {RS_PROJECTS} different projects')
 now=time.time(); name=name.strip()
 with connect() as c:
  for p in projects: project(c,p)
  order,uses=_order(c,projects)
  steps=[dict(_step(c,p,uses),n=i+1) for i,p in enumerate(order)]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  v=(c.execute('SELECT max(version) FROM relset_plans WHERE name=?',(name,)).fetchone()[0] or 0)+1
  pid='rset_'+secrets.token_hex(6)
  c.execute('INSERT INTO relset_plans(id,name,version,steps,created,by) VALUES(?,?,?,?,?,?)',(pid,name,v,json.dumps(steps),now,str(by)[:64]))
 return release_set_get(pid)

def release_set_get(id: str):
 """Admin: a release plan version with its steps, and its rehearsals newest first (each step's state, run and result)."""
 rs_sweep()
 with connect() as c:
  r=c.execute('SELECT * FROM relset_plans WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('No such release plan')
  runs=[dict(id=x['id'],state=x['state'],why=x['why'],steps=json.loads(x['steps']),created=x['created'],updated=x['updated'])
        for x in c.execute('SELECT * FROM relset_runs WHERE plan=? ORDER BY created DESC LIMIT 10',(id,))]
 steps=json.loads(r['steps'])
 return dict(id=r['id'],name=r['name'],version=r['version'],steps=steps,created=r['created'],by=r['by'],rehearsals=runs,
             irreversible=[s['name'] for s in steps if not s['rollback']['rollback']],
             note='A rehearsal runs each project\'s scheduled test on its step\'s revision, in order; it deploys nothing.')

def release_sets():
 """Admin: release plans, newest first (every version)."""
 with connect() as c:
  return dict(plans=[dict(id=r['id'],name=r['name'],version=r['version'],projects=[s['name'] for s in json.loads(r['steps'])],created=r['created'])
                     for r in c.execute('SELECT * FROM relset_plans ORDER BY created DESC LIMIT 50')])

def release_set_rehearse(id: str,by: str='web'):
 """Admin: rehearse a plan version: its steps run in order with each project's scheduled test. One rehearsal of a version at a time."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM relset_plans WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('No such release plan')
  if c.execute("SELECT 1 FROM relset_runs WHERE plan=? AND state IN ('running','waiting')",(id,)).fetchone(): raise ValueError('This plan is already being rehearsed: one rehearsal at a time')
  steps=[dict(n=s['n'],project=s['project'],name=s['name'],revision=s['revision'],state='waiting',run='',result='',decision='') for s in json.loads(r['steps'])]
  rid='rrun_'+secrets.token_hex(6)
  c.execute('INSERT INTO relset_runs(id,plan,state,steps,created,updated,by) VALUES(?,?,?,?,?,?,?)',(rid,id,'running',json.dumps(steps),now,now,str(by)[:64]))
 rs_sweep()
 return release_set_get(id)

def release_set_decide(id: str,step: int,decision: str,by: str='web'):
 """Admin: an owner's decision on a step whose revision cannot be rolled back: go (it runs) or stop (the rehearsal ends there, later steps
 never run)."""
 if decision not in ('go','stop'): raise ValueError('decision is go or stop')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute("SELECT * FROM relset_runs WHERE plan=? AND state='waiting' ORDER BY created DESC LIMIT 1",(id,)).fetchone()
  if not r: raise ValueError('No rehearsal of this plan waits for a decision')
  steps=json.loads(r['steps'])
  s=next((x for x in steps if x['n']==step),None)
  if not s or s['state']!='needs_decision': raise ValueError('That step does not wait for a decision')
  s['decision']=f'{decision} by {str(by)[:60]}'
  if decision=='go': s['state']='waiting'; state='running'; why=''
  else:
   s['state']='stopped'; s['result']='The owner stopped it before an irreversible migration'
   for x in steps:
    if x['n']>step and x['state']=='waiting': x['state']='stopped'; x['result']='Not run: an earlier step was stopped'
   state='stopped'; why=f"Stopped by the owner at step {step} ({s['name']})"
  c.execute('UPDATE relset_runs SET steps=?,state=?,why=?,updated=? WHERE id=?',(json.dumps(steps),state,why,now,r['id']))
 rs_sweep()
 return release_set_get(id)

def rs_sweep(now=None):
 """The background look: move each running rehearsal on by one step at a time."""
 from hubstore import maint_tests as _mt
 now=time.time() if now is None else now; moved=0
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  for r in c.execute("SELECT * FROM relset_runs WHERE state='running'").fetchall():
   plan=c.execute('SELECT steps FROM relset_plans WHERE id=?',(r['plan'],)).fetchone()
   pinfo={s['n']:s for s in json.loads(plan['steps'])}
   steps=json.loads(r['steps']); state='running'; why=''
   for s in steps:
    if s['state'] in ('passed','stopped'): continue
    if s['state']=='running':
     x=c.execute('SELECT state,detail FROM mt_runs WHERE id=?',(s['run'],)).fetchone()
     if x and x['state'] in ('planned','dispatched','running'): break
     s['result']=_cut((x['detail'] if x else 'The run was lost') or '',300)
     if x and x['state']=='passed': s['state']='passed'; moved+=1; continue
     s['state']='failed'; moved+=1
    if s['state']=='failed':
     for y in steps:
      if y['n']>s['n'] and y['state']=='waiting': y['state']='stopped'; y['result']='Not run: an earlier step failed'
     state='failed'; why=f"Step {s['n']} ({s['name']}) failed: the later steps were stopped; the earlier steps' evidence is kept"
     break
    # waiting: decide, then send it once
    info=pinfo[s['n']]
    if not info['rollback']['rollback'] and not s['decision']:
     s['state']='needs_decision'; s['result']=info['rollback']['why']; state='waiting'; why=f"Step {s['n']} ({s['name']}) waits for an owner's decision: {info['rollback']['why']}"; break
    if s['run']: break   # never sent twice
    t=info.get('test')
    sch=c.execute("SELECT * FROM mt_schedules WHERE id=? AND state='on'",(t['schedule'],)).fetchone() if t else None
    if not sch:
     s['state']='failed'; s['result']='The project has no scheduled test that is on, so the step cannot be rehearsed'
     for y in steps:
      if y['n']>s['n'] and y['state']=='waiting': y['state']='stopped'; y['result']='Not run: an earlier step failed'
     state='failed'; why=f"Step {s['n']} ({s['name']}) could not be rehearsed: no scheduled test is on"; moved+=1; break
    sch=_mt._row(sch); seq=c.execute('SELECT count(*) FROM mt_runs WHERE schedule=?',(sch['id'],)).fetchone()[0]
    run=_mt._plan(c,sch,now+(seq+1)*1e-3,'release',now,revision=s['revision'])
    s['run']=run or ''; s['state']='running' if run else 'failed'; moved+=1
    if not run:
     s['result']='Could not plan a run'; state='failed'; why=f"Step {s['n']} ({s['name']}) could not be planned"
    break
   else:
    state='passed'; why='Every step passed in order'
   c.execute('UPDATE relset_runs SET steps=?,state=?,why=?,updated=? WHERE id=?',(json.dumps(steps),state,why or r['why'],now,r['id']))
 return moved
