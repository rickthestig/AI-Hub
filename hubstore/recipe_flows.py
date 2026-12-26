"""Recipe flows (hub 1.157.0; Work Log P2, "extend recipes with a visual editor for conditions, parallel steps, approvals and recovery";
docs/recipes.md#flows).

A recipe (hubstore/recipes.py) can carry a flow: up to 20 steps that run as board tasks in the recipe's project.

- A step is one of: task (an agent does the work its title and detail say), approval (waits for a person to approve it in the flow's run;
  no agent takes it), person (1.276.0: a person gets it as a task, and the flow waits for them: hubstore/person_steps.py) or deploy (an agent prepares the work and the board's usual deployment follows, held for approval as always).
- after: the steps it waits for. Steps that wait for the same steps run side by side (parallel).
- when: success (the default: runs once every step it waits for finished), failure (a recovery step: runs only when one of the steps it
  waits for failed) or always (runs once they have all ended, however they ended).
- paths: a condition: the step runs only when the save the run starts from changed a matching path (patterns like src/*.py); otherwise it is
  skipped, and steps after it treat it as done.
- A step that fails (its board task needs you or was cancelled) blocks every success step after it, deploy steps included, until a person
  sends it back; its recovery steps start.

recipe_flow_preview walks a flow without running it: pick steps to fail (a failed branch) and the paths a save changed, and it says which
steps run, are skipped, wait for approval, run as recovery, are not needed or stay blocked, and lists every deploy step that stays blocked.
recipe_flow_run starts a run (since 1.242.0 a flow can also start by itself: hubstore/flow_starts.py); recipe_flow_runs shows runs with each step's state; recipe_flow_approve approves an approval step.
New tables only; plain SQL (SQLite and PostgreSQL)."""
import fnmatch, json, re, secrets, threading, time
from hubstore.db import connect
from hubstore.formats import _cut

RF_KINDS=('task','approval','deploy','person'); RF_WHEN=('success','failure','always'); RF_MAX=20; RF_ID=re.compile(r'^[a-z0-9][a-z0-9-]{0,29}$')
RF_RUNS_KEEP=50

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS recipe_flows(routine TEXT PRIMARY KEY,steps TEXT NOT NULL,updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS recipe_flow_limits(routine TEXT PRIMARY KEY,max_agents INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS recipe_flow_runs(id TEXT PRIMARY KEY,routine TEXT NOT NULL,project TEXT NOT NULL,revision INTEGER NOT NULL,
  started REAL NOT NULL,state TEXT NOT NULL,steps TEXT NOT NULL,changed TEXT NOT NULL DEFAULT '[]');
 CREATE INDEX IF NOT EXISTS recipe_flow_runs_routine ON recipe_flow_runs(routine,started);
 ''')

def rf_clean(steps):
 """A flow's steps checked and tidied: [{id, kind, title, detail, after, when, paths, size}], in an order where each step comes after the
 steps it waits for. One for a person comes out as it is kept: kind approval with ask (hubstore/person_steps.py). Raises ValueError with what is wrong."""
 if not isinstance(steps,list) or not 1<=len(steps)<=RF_MAX: raise ValueError(f'A flow has 1 to {RF_MAX} steps')
 out=[]; ids=set()
 for s in steps:
  if not isinstance(s,dict): raise ValueError('Each step is an object')
  sid=str(s.get('id') or '').strip().lower()
  if not RF_ID.match(sid): raise ValueError(f'Step id {sid!r}: 1 to 30 lowercase letters, digits or dashes')
  if sid in ids: raise ValueError(f'Two steps are called {sid}')
  ids.add(sid)
  kind=s.get('kind') or 'task'
  if kind not in RF_KINDS: raise ValueError(f"Step {sid}: kind is one of {', '.join(RF_KINDS)}")
  title=' '.join(str(s.get('title') or '').split())
  if not title or len(title)>200: raise ValueError(f'Step {sid}: a title of 1 to 200 characters')
  detail=str(s.get('detail') or '')
  if len(detail)>8000: raise ValueError(f'Step {sid}: the detail is at most 8000 characters')
  after=s.get('after') or []
  if not isinstance(after,list) or not all(isinstance(a,str) for a in after): raise ValueError(f'Step {sid}: after is a list of step ids')
  when=s.get('when') or 'success'
  if when not in RF_WHEN: raise ValueError(f"Step {sid}: when is one of {', '.join(RF_WHEN)}")
  if when!='success' and not after: raise ValueError(f'Step {sid}: a {when} step must wait for at least one step')
  paths=s.get('paths') or []
  if not isinstance(paths,list) or len(paths)>20 or not all(isinstance(p,str) and 0<len(p)<=200 for p in paths): raise ValueError(f'Step {sid}: paths is up to 20 patterns')
  size=s.get('size') or 'small'
  if size not in ('small','big'): raise ValueError(f'Step {sid}: size is small or big')
  out.append(dict(id=sid,kind=kind,title=title,detail=detail,after=sorted(set(a.strip().lower() for a in after)),when=when,paths=paths,size=size))
  if kind=='person':
   from hubstore.person_steps import ps_step
   out[-1]=ps_step(out[-1],s,sid)
 for s in out:
  for a in s['after']:
   if a not in ids: raise ValueError(f"Step {s['id']} waits for {a}, which is not in the flow")
   if a==s['id']: raise ValueError(f"Step {s['id']} cannot wait for itself")
 order=[]; done=set(); left=list(out)
 while left:
  ready=[s for s in left if set(s['after'])<=done]
  if not ready: raise ValueError('The steps wait for each other in a loop: '+', '.join(s['id'] for s in left))
  for s in ready: order.append(s); done.add(s['id']); left.remove(s)
 return order

def _depth(steps):
 d={}
 for s in steps: d[s['id']]=1+max([d[a] for a in s['after']] or [-1])
 return d

def _matches(paths,changed):
 if not paths: return True
 if changed is None: return True   # no save to compare with: a condition cannot hold anything back
 return any(fnmatch.fnmatch(p,pat) or p.startswith(pat.rstrip('/')+'/') for p in changed for pat in paths)

def rf_simulate(steps,failed=(),changed=None,approved=True):
 """Walk a flow: {step id: state}. States: runs (would run and, in a preview, finish), failed (picked to fail), skipped (its paths did not
 match), approval (waits for a person; approved=True treats it as approved further on), recovery (a failure step that runs), not_needed (a
 failure step whose steps all succeeded), blocked (a step it needs failed or is blocked)."""
 st={}; failed=set(failed)
 for s in steps:
  ups=[st[a] for a in s['after']]
  bad=[u for u in ups if u in ('failed','blocked')]
  if s['when']=='failure':
   st[s['id']]='recovery' if 'failed' in ups else 'not_needed'
   if st[s['id']]=='recovery' and s['id'] in failed: st[s['id']]='failed'
   continue
  if s['when']=='success' and bad: st[s['id']]='blocked'; continue
  if s['when']=='success' and any(u in ('approval','person') for u in ups) and not approved: st[s['id']]='blocked'; continue
  if not _matches(s['paths'],changed): st[s['id']]='skipped'; continue
  if s['id'] in failed: st[s['id']]='failed'; continue
  st[s['id']]='person' if s.get('ask') else 'approval' if s['kind']=='approval' else 'runs'
 return st

RF_WORDS=dict(runs='runs',failed='fails (picked to fail)',skipped='skipped: its paths did not change',approval='waits for your approval',person='a person gets a task, and the flow waits for them',
 recovery='runs to recover',not_needed='not needed: nothing it watches failed',blocked='blocked: a step it needs failed')
def _shown(s):
 from hubstore.person_steps import ps_shown
 return ps_shown(s)
def _routine(c,routine_id):
 r=c.execute('SELECT r.id,r.name,x.project FROM routines r LEFT JOIN recipes x ON x.routine=r.id WHERE r.id=?',(routine_id,)).fetchone()
 if not r: raise ValueError('No such routine')
 if not r['project']: raise ValueError('A flow belongs to a recipe: give this routine a recipe and a project first')
 return r

def rf_plan_draft(answer):
 """Translate the controller's bounded proposal into work and approval steps only."""
 milestones=answer.get('milestones') if isinstance(answer,dict) else None
 if not isinstance(milestones,list) or not 1<=len(milestones)<=6:
  raise ValueError('Expected one to six milestones')
 steps=[]; previous=[]
 for n,m in enumerate(milestones,1):
  if not isinstance(m,dict) or not isinstance(m.get('title'),str) or not m['title'].strip():
   raise ValueError('Each milestone needs a review title')
  tasks=m.get('tasks')
  if not isinstance(tasks,list) or not tasks or len(steps)+len(tasks)+1>RF_MAX:
   raise ValueError('Include work in every milestone and keep the plan within 20 steps')
  ids=[]
  for i,t in enumerate(tasks,1):
   if not isinstance(t,dict) or not isinstance(t.get('title'),str) or not isinstance(t.get('detail',''),str):
    raise ValueError('Give each task a title and written instructions')
   sid=f'm{n}-task-{i}'
   steps.append(dict(id=sid,kind='task',title=t['title'],detail=t.get('detail',''),size=t.get('size','small'),
    after=previous if not ids or m.get('parallel') is True else [ids[-1]]))
   ids.append(sid)
  gate=f'm{n}-review'
  steps.append(dict(id=gate,kind='approval',title=m['title'],after=ids))
  previous=[gate]
 return rf_clean(steps)

def _plan_requests(c,project):
 rows=c.execute("""SELECT t.id,t.title,t.status,t.result,t.note FROM board_tasks t JOIN board_intent i ON i.task=t.id
  WHERE i.purpose='plan' AND t.project=? AND i.project=? AND t.status!='cancelled'
  ORDER BY t.created DESC LIMIT 5""",(project,project)).fetchall()
 out=[]
 for row in rows:
  draft=[]
  if row['status']=='done':
   try:
    parsed=rf_clean(json.loads(row['result']))
    if all(s['kind'] in ('task','approval') and not s.get('ask') for s in parsed): draft=parsed
   except (TypeError,ValueError): pass
  out.append(dict(id=row['id'],title=row['title'],status=row['status'],note=row['note'],steps=draft))
 return out

def _flow_limit(c,id):
 row=c.execute('SELECT max_agents FROM recipe_flow_limits WHERE routine=?',(id,)).fetchone()
 return row[0] if row else 0

def recipe_flow_get(id: str,_actor=None):
 """Admin: the flow of a recipe (routine id): its steps, each with its lane (how many steps come before it), or steps [] when it has none. What a
 person is asked is there for owners alone."""
 from hubstore.person_steps import _pt, ps_hidden, ps_hides, ps_people
 hide=ps_hides(_actor); shown=(lambda s: ps_hidden(_shown(s))) if hide else _shown
 with connect() as c:
  people=[] if hide else ps_people(c,_routine(c,id)['project']); multi=_pt._multi_user(c)   # 1.276.0: who a step for a person can ask
  r=_routine(c,id); limit=_flow_limit(c,id); plans=_plan_requests(c,r['project']); row=c.execute('SELECT steps,updated FROM recipe_flows WHERE routine=?',(id,)).fetchone()
 steps=json.loads(row['steps']) if row else []
 lanes=_depth(steps) if steps else {}
 return dict(routine=id,name=r['name'],project=r['project'],plans=plans,steps=[dict(shown(s),lane=lanes[s['id']]) for s in steps],updated=row['updated'] if row else None,
  kinds=RF_KINDS,when=RF_WHEN,max_steps=RF_MAX,max_agents=limit,people=people,multi=multi)

def recipe_flow_set(id: str,steps: list | None=None,max_agents: int | None=None):
 """Admin: save the flow. Empty steps remove it. Omit max_agents to preserve the cap, or pass zero to disable it."""
 if max_agents is not None and (type(max_agents) is not int or not 0<=max_agents<=RF_MAX):
  raise ValueError(f'Agent step limit must be an integer from 0 to {RF_MAX}')
 clean=rf_clean(steps) if steps else []
 asks=[s for s in clean if s.get('ask')]
 from hubstore.person_steps import ps_check
 from hubstore.secret_checks import secret_gate, with_secrets
 found=secret_gate('handoffs','web',{f"{k} of {s['id']}":s[k] for s in asks for k in ('title','detail') if s[k]}) if asks else {}   # an owner's own words: warned only, as a task for a person
 with connect() as c:
  ps_check(c,asks,_routine(c,id)['project'])
  if not clean or max_agents==0:
   c.execute('DELETE FROM recipe_flow_limits WHERE routine=?',(id,))
  elif max_agents is not None:
   c.execute('INSERT INTO recipe_flow_limits(routine,max_agents) VALUES(?,?) ON CONFLICT(routine) DO UPDATE SET max_agents=excluded.max_agents',(id,max_agents))
  if not clean:
   c.execute('DELETE FROM recipe_flows WHERE routine=?',(id,)); return dict(routine=id,steps=[],max_agents=0)
  c.execute('INSERT INTO recipe_flows(routine,steps,updated) VALUES(?,?,?) ON CONFLICT(routine) DO UPDATE SET steps=excluded.steps,updated=excluded.updated',
   (id,json.dumps(clean),time.time()))
 return with_secrets(recipe_flow_get(id),found)

def _project_samples(c,project,now):
 """Project-only historical medians. Count a task once across retries and review."""
 import math, statistics
 result={}
 for size in ('small','big'):
  rows=c.execute("""SELECT id FROM board_tasks WHERE project=? AND kind='task' AND size=?
   AND status='done' AND finished BETWEEN ? AND ? ORDER BY finished DESC,id DESC LIMIT 100""",
   (project,size,now-90*86400,now)).fetchall()
  tasks={row[0]:{} for row in rows}
  times=[]; costs=[]
  if tasks:
   marks=','.join('?' for _ in tasks)
   attempts=c.execute(f"""SELECT DISTINCT a.task,a.handoff,h.claimed,h.finished
    FROM board_attempts a LEFT JOIN prompt_handoffs h ON h.id=a.handoff
    WHERE a.task IN ({marks})""",tuple(tasks)).fetchall()
   reports={}
   if attempts:
    # Restrict the scan to this project's sessions. A missing cost never implies a free call.
    reports={r[0]:r[1] for r in c.execute(f"""SELECT session,
     CASE WHEN COUNT(cost)=COUNT(*) AND MIN(cost)>=0 THEN SUM(cost) ELSE NULL END
     FROM usage_tokens WHERE project=? AND session IN
      (SELECT handoff FROM board_attempts WHERE task IN ({marks}))
     GROUP BY session""",(project,*tasks))}
   for task,hid,start,end in attempts:
    tasks[task][hid]=(start,end)
   for work in tasks.values():
    if not work or '' in work or 'api' in work: continue
    if all(a and b and b>a for a,b in work.values()):
     times.append(sum(b-a for a,b in work.values())/60)
    if all(reports.get(k) is not None and math.isfinite(reports[k]) for k in work):
     costs.append(sum(reports[k] for k in work))
  result[size]=dict(total=len(tasks),timed=len(times),priced=len(costs),
   minutes=statistics.median(times) if len(times)>=5 else None,
   dollars=statistics.median(costs) if len(costs)>=5 else None)
 return result

def recipe_flow_preview(id: str='',steps: list | None=None,fail: list | None=None,changed: list | None=None,_actor=None):
 """Admin: walk a flow without running it: the saved flow of recipe `id`, or `steps` as given. fail: steps to treat as failed (a failed
 branch); changed: the paths a save changed (for steps with paths; left out, every condition holds). Returns each step's state and why,
 deploys_blocked (every deploy step that stays blocked) and deploys_run. Nothing runs."""
 if steps is None:
  got=recipe_flow_get(id,_actor); steps=[{k:v for k,v in s.items() if k!='lane'} for s in got['steps']]
  if not steps: raise ValueError('This recipe has no flow yet')
 clean=rf_clean(steps)
 fail=list(fail or [])
 if not all(isinstance(x,str) for x in fail): raise ValueError('fail is a list of step ids')
 unknown=[x for x in fail if x not in {s['id'] for s in clean}]
 if unknown: raise ValueError('Not in the flow: '+', '.join(unknown))
 if changed is not None and (not isinstance(changed,list) or not all(isinstance(p,str) for p in changed)): raise ValueError('changed is a list of paths')
 st=rf_simulate(clean,fail,changed)
 lanes=_depth(clean)
 history={}
 if id:
  with connect() as c: history=_project_samples(c,_routine(c,id)['project'],time.time())
 rows=[dict(id=s['id'],kind=_shown(s)['kind'],size=s['size'],title=s['title'],when=s['when'],after=s['after'],lane=lanes[s['id']],state=st[s['id']],words=RF_WORDS[st[s['id']]]) for s in clean]
 return dict(history=history,steps=rows,deploys_blocked=[r['id'] for r in rows if r['kind']=='deploy' and r['state']=='blocked'],
  deploys_run=[r['id'] for r in rows if r['kind']=='deploy' and r['state']=='runs'],sends_nothing='A preview runs nothing.')

def _changed(c,project,revision,since=None):
 """The paths that differ between a revision and the one before it, or `since` (1.242.0: several saves in a row start one run)."""
 from hubstore.lookups import _manifest
 before=revision-1 if since is None else min(max(since,0),revision)
 try:
  new=_manifest(c,project,revision); old=_manifest(c,project,before) if before>0 else {}
 except ValueError: return None
 return sorted(p for p in set(old)|set(new) if old.get(p)!=new.get(p))

def _run_plan(c,run):
 # New runs carry their validated definitions alongside their per-step state.
 # Older runs only recorded ids and still need the recipe.
 state=json.loads(run['steps'])
 if state and all('plan' in x for x in state.values()):
  return [x['plan'] for x in state.values()]
 row=c.execute('SELECT steps FROM recipe_flows WHERE routine=?',(run['routine'],)).fetchone()
 return json.loads(row['steps']) if row else []

def _can_approve(c,run,step):
 state=json.loads(run['steps'])
 x=state.get(step)
 if not x or not x.get('task') or x['state']!='started' or run['state']!='running': return False
 definition=next((s for s in _run_plan(c,run) if s['id']==step),None)
 if not definition or definition['kind']!='approval' or definition.get('ask'): return False   # a person's step is theirs to do, not yours to approve
 if definition['when']=='success':
  for key in definition['after']:
   dep=state.get(key,{})
   if dep.get('state') in ('skipped','not_needed'): continue
   if not dep.get('task') or _task_state(c,dep['task'])!='done': return False
 row=c.execute('SELECT status FROM board_tasks WHERE id=?',(x['task'],)).fetchone()
 return bool(row and row['status']=='todo')

STARTED_BY=[]   # 1.242.0: function(c, run id) -> what a run that started by itself writes on its tasks as who added them, or '' (hubstore/flow_starts.py)
def recipe_flow_run(id: str):
 """Admin: start a run of a recipe's flow on its project's latest revision. Steps become board tasks in the project: those that wait for
 nothing start at once, side by side; the rest wait for theirs (a failed step keeps them waiting); approval steps wait for
 recipe_flow_approve; recovery steps start only if a step they watch fails. Steps whose paths did not change in that revision are skipped."""
 return rf_start(id)
def rf_start(id,rid='',by='web',since=None):
 """recipe_flow_run's work. For a run that starts by itself (1.242.0): the id its start was recorded under, who its tasks are added by, and
 the revision before the saves it is for (0: the one before the latest), which the steps' paths are compared with."""
 from hubstore import board
 with connect() as c:
  r=_routine(c,id)
  row=c.execute('SELECT f.steps,l.max_agents FROM recipe_flows f LEFT JOIN recipe_flow_limits l ON f.routine=l.routine WHERE f.routine=?',(id,)).fetchone()
  if not row: raise ValueError('This recipe has no flow yet')
  rev=c.execute('SELECT revision FROM projects WHERE id=?',(r['project'],)).fetchone()[0]
  changed=_changed(c,r['project'],rev,since)
 steps=json.loads(row['steps'])
 count=sum(s['kind']!='approval' for s in steps)
 if row['max_agents'] and count>row['max_agents']:
  raise ValueError(f"Flow has {count} agent steps including conditional branches. Saved limit is {row['max_agents']}. No tasks started.")
 state={}; rid=rid or 'rf_'+secrets.token_hex(6); now=time.time()
 try:   # 1.242.0: all of the run or nothing: its tasks are held (paused by the flow) until the last one is there, and go again when one cannot be added
  for s in steps:
   if s['when']!='success': state[s['id']]=dict(state='later'); continue
   if not _matches(s['paths'],changed): state[s['id']]=dict(state='skipped'); continue
   deps=[state[a]['task'] for a in s['after'] if state[a].get('task')]
   if any(state[a]['state']=='later' for a in s['after']):   # waits for an always step: it is added when that one is
    state[s['id']]=dict(state='later'); continue
   state[s['id']]=dict(state='started',task=_add(board,r,s,deps,rid,by,True))
  for s in steps: state[s['id']]['plan']=s
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   c.execute('INSERT INTO recipe_flow_runs(id,routine,project,revision,started,state,steps,changed) VALUES(?,?,?,?,?,?,?,?)',
    (rid,id,r['project'],rev,now,'running',json.dumps(state),json.dumps((changed or [])[:200])))
   c.execute('DELETE FROM recipe_flow_runs WHERE routine=? AND id NOT IN (SELECT id FROM recipe_flow_runs WHERE routine=? ORDER BY started DESC LIMIT ?)',(id,id,RF_RUNS_KEEP))
   for s in steps:
    if s['kind']!='approval' and state[s['id']].get('task'): c.execute('DELETE FROM board_paused WHERE task=? AND by=?',(state[s['id']]['task'],'recipe flow'))
 except Exception as e:
  left=0
  for x in reversed([x['task'] for x in state.values() if x.get('task')]):
   try: board.board_task_remove(x)
   except Exception: left+=1
  if left: raise ValueError(f"{e}. {left} of its tasks could not be taken off the board again: they are paused there, so remove them") from e
  raise
 board.BOARD_WAKE.set()
 try: rf_tick()
 except Exception: pass   # the run has started; a fault in bringing the runs forward is the board's next look's to say
 return _run_view(rid)

def _by(run_id):
 with connect() as c: return next((b for b in (fn(c,run_id) for fn in STARTED_BY) if b),'web')
def _add(board,r,s,deps,rid,by='web',held=False):
 detail='\n\n'.join(x for x in ('' if s.get('ask') else s['detail'],f"Step {s['id']} of the flow of recipe \"{r['name']}\" (run {rid}).") if x)
 title='For a person: step '+s['id'] if s.get('ask') else ('Approve: ' if s['kind']=='approval' else '')+s['title']   # 1.276.0: what a person is asked is for them, not for the board
 t=board.board_add(by,_cut(title,200),detail,project_id=r['project'],size=s['size'],depends=deps,kind='task',_flow_gate=held or s['kind']=='approval')
 if s['kind']=='deploy':   # once it is done, the board's usual deployment follows, held for approval as always
  try:
   with connect() as c: c.execute('INSERT INTO board_intent VALUES(?,?,?) ON CONFLICT(task) DO NOTHING',(t['id'],r['project'],'deploy'))
  except Exception: board.board_task_remove(t['id']); raise   # never a deploy step that would not deploy
 return t['id']

def _task_state(c,tid):
 t=c.execute('SELECT status FROM board_tasks WHERE id=?',(tid,)).fetchone()
 if not t: return 'failed'
 return {'done':'done','needs_you':'failed','cancelled':'failed'}.get(t['status'],'started')

_RF_LOCK=threading.Lock()   # 1.228.0: the board's thread and a page that shows the runs both tick: one at a time, or a recovery step started twice
def rf_tick():
 """Bring running flows forward: note each step's task state, start recovery steps for failed steps and always steps once theirs ended,
 and end a run when nothing in it can move."""
 with _RF_LOCK: _rf_tick()
def _asks(steps): return any(s.get('ask') for s in steps)
def _rf_tick():
 from hubstore import board
 from hubstore.person_steps import ps_move, ps_revive, ps_stopped
 with connect() as c:
  ps_revive(c)
  runs=c.execute("SELECT * FROM recipe_flow_runs WHERE state='running'").fetchall()
 fault=None
 for run in runs:
  with connect() as c:
   steps=_run_plan(c,run)
   r=c.execute('SELECT r.id,r.name,x.project FROM routines r LEFT JOIN recipes x ON x.routine=r.id WHERE r.id=?',(run['routine'],)).fetchone()
   state=json.loads(run['steps'])
   for sid,x in state.items():
    if x.get('task') and x['state'] in ('started','done','failed'): x['state']=_task_state(c,x['task'])
  if not r or not r['project'] or r['project']!=run['project']:
   with connect() as c:
    c.execute('BEGIN IMMEDIATE'); c.execute("UPDATE recipe_flow_runs SET state='stopped' WHERE id=?",(run['id'],))
    if _asks(steps): ps_stopped(c,run['id'],time.time())
   continue
  if _asks(steps):   # 1.276.0
   try: ps_move(run,steps,state,_by(run['id']))
   except Exception as e: fault=fault or e
  changed=json.loads(run['changed'] or '[]')
  def step(s,state=state,run=run,r=r,changed=changed):
   x=state.get(s['id'])
   if not x or x['state'] not in ('started','later'): return
   ups=[state.get(a,{}).get('state') for a in s['after']]
   if x['state']=='started':
    if s['when']=='success' and any(u in ('failed','blocked') for u in ups): x['state']='blocked'
    return
   if s['when']=='failure':
    if 'failed' in ups: x.update(state='started',task=_add(board,r,s,[],run['id'],_by(run['id'])))
    elif all(u in ('done','skipped','not_needed','blocked') for u in ups): x['state']='not_needed'
   elif s['when']=='always':
    if all(u in ('done','failed','skipped','not_needed','blocked') for u in ups): x.update(state='started',task=_add(board,r,s,[],run['id'],_by(run['id'])))
   else:   # a success step after an always step
    if any(u in ('failed','blocked') for u in ups): x['state']='blocked'
    elif all(u in ('done','skipped','not_needed') for u in ups):
     if not _matches(s['paths'],changed): x['state']='skipped'
     else: x.update(state='started',task=_add(board,r,s,[state[a]['task'] for a in s['after'] if state[a].get('task')],run['id'],_by(run['id'])))
  for s in steps:   # 1.242.0: a step that cannot be added now is tried again next time, and what the others came to is kept, or they were added twice
   try: step(s)
   except Exception as e: fault=fault or e
  moving=any(x['state'] in ('started','later') for x in state.values())
  with connect() as c:
   c.execute('UPDATE recipe_flow_runs SET steps=?,state=? WHERE id=?',(json.dumps(state),'running' if moving else
    ('failed' if any(x['state'] in ('failed','blocked') for x in state.values()) else 'done'),run['id']))
 if fault: raise fault

def _run_view(rid,hide=False):
 with connect() as c:
  run=c.execute('SELECT * FROM recipe_flow_runs WHERE id=?',(rid,)).fetchone()
  if not run: raise ValueError('No such flow run')
  defs={s['id']:s for s in _run_plan(c,run)}
  state=json.loads(run['steps'])
  steps=[]
  for sid,x in state.items():
   d=defs.get(sid,{})
   t=c.execute('SELECT id,title,status,note FROM board_tasks WHERE id=?',(x['task'],)).fetchone() if x.get('task') else None
   waiting=d.get('kind')=='approval' and _can_approve(c,run,sid)
   steps.append(dict(id=sid,kind=_shown(d).get('kind'),title=d.get('title'),state='approval' if waiting else x['state'],task=x.get('task'),
    task_status=t['status'] if t else None,note=t['note'] if t else ''))
   if d.get('ask'):
    from hubstore.person_steps import ps_run_view
    steps[-1].update(ps_run_view(c,d,x,time.time()))
    if hide: steps[-1].update(title='For a person',who_label='A person')
    if x['state']=='started' and (steps[-1]['asked'] or steps[-1]['held']): steps[-1]['state']='person'
 return dict(id=rid,pinned=all(x.get("plan") for x in state.values()),routine=run['routine'],project=run['project'],revision=run['revision'],started=run['started'],state=run['state'],steps=steps)

def recipe_flow_runs(id: str,limit: int=10,_actor=None):
 """Admin: a recipe's latest flow runs (1 to 50), each step with its state and board task."""
 if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=RF_RUNS_KEEP: raise ValueError(f'limit is 1 to {RF_RUNS_KEEP}')
 rf_tick()
 with connect() as c: ids=[r[0] for r in c.execute('SELECT id FROM recipe_flow_runs WHERE routine=? ORDER BY started DESC LIMIT ?',(id,limit))]
 from hubstore.person_steps import ps_hides
 return [_run_view(i,ps_hides(_actor)) for i in ids]

def recipe_flow_approve(run: str,step: str):
 """Admin: approve an approval step of a flow run: its board task is marked done, so the steps after it can start."""
 from hubstore import board
 with connect() as c:
  r=c.execute('SELECT * FROM recipe_flow_runs WHERE id=?',(run,)).fetchone()
  if not r: raise ValueError('No such flow run')
  x=json.loads(r['steps']).get(step)
  if not _can_approve(c,r,step): raise ValueError('Approval unavailable. Check the step and its prerequisites.')
 board.board_task_set(x['task'],status='done',paused=False)
 rf_tick()
 return _run_view(run)
