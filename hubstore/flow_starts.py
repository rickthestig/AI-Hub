"""Flows that start by themselves (hub 1.242.0; docs/recipes.md, "Let a flow start by itself").

A recipe's flow (hubstore/recipe_flows.py) starts when a person presses Run it now. With this a person can also let it start on a schedule (the
routines' own schedule forms), after a save to its project once the project is quiet, and as what an event rule does (hubstore/event_rules.py,
then: flow). Nothing starts by itself until a person turns it on for that flow, or makes such a rule.

- One look every 30 seconds (flow_starts_tick, in the routines' background thread) reads the saves and the clock: nothing here sits in the path of
  a save. Each start has a unique (flow, event) row written before anything is done: a planned time, a revision or a rule's event starts one run at
  most, whoever else looks. A time missed while the hub was off starts one run when it is back, not one for each.
- The run is the one Run it now makes: board tasks with the flow's own approvals and step limit, which the project's policy, pause, budgets and
  routing rules hold as they hold any board work. On top of that a start is left out, or waits, while every agent is stopped, while the project is
  archived, paused or outside its window, while the routine is off, while the last run still goes, and over the most starts in 24 hours.
- No loops: a save that any flow or any event rule had a part in never starts a flow, traced as event rules trace theirs (event_rules._made). What
  a run that started by itself adds to the board is added by flow:<routine>, or rule:<rule> when a rule started it, so no rule runs on that.
- Every decision is kept for a while (flow_start_log): started, left out and why, not a match, made by a flow. A run that ends well says nothing;
  a step that waits for approval sends one alert, and a step that fails is the board's own alert. Three starts in a row that fail turn it off.
Own tables; plain SQL (SQLite and PostgreSQL). An older hub ignores them after a rollback."""
import datetime, json, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holds import HELD_PROJECTS
from hubstore.notify_send import notify_event
from hubstore.places import place
from hubstore import recipe_flows as _rf, recipes as _fs_recipes, routines as _fs_routines
from hubstore.routines import _canon, _next, _parse, _tzdata, _when, _zone, TZ_RE

FS_DAY=(1,24,4); FS_QUIET=(1,240,10); FS_MAX_WAIT=6*3600   # lowest, highest, default: starts in 24 hours, quiet minutes after a save
FS_KEEP_DAYS=30; FS_KEEP=200; FS_KEEP_OTHER=60; FS_SHOWN=10; FS_STUCK=900; FS_FAILS_OFF=3; FS_LATE=600; FS_SAVES=60
FS_TRY_DAYS=(1,60,14); FS_TRY_SAVES=200; FS_TRY_ROWS=100
FS_COUNT=('running','started','failed','unknown')   # the starts that count for the most in 24 hours
FLOW_MARK='flow:'   # board_tasks.created_by of what a flow that started by itself added

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS flow_starts(routine TEXT PRIMARY KEY,enabled INTEGER NOT NULL DEFAULT 0,schedule TEXT NOT NULL DEFAULT '',tz TEXT NOT NULL DEFAULT '',
  utc_offset INTEGER,on_save INTEGER NOT NULL DEFAULT 0,paths TEXT NOT NULL DEFAULT '[]',quiet INTEGER NOT NULL DEFAULT 10,max_day INTEGER NOT NULL DEFAULT 4,
  only_new INTEGER NOT NULL DEFAULT 0,next_run REAL,seen INTEGER NOT NULL DEFAULT 0,pending INTEGER NOT NULL DEFAULT 0,pending_from INTEGER NOT NULL DEFAULT 0,
  pending_first REAL,pending_last REAL,fails INTEGER NOT NULL DEFAULT 0,off_why TEXT NOT NULL DEFAULT '',by_name TEXT NOT NULL DEFAULT '',updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS flow_start_log(id INTEGER PRIMARY KEY AUTOINCREMENT,routine TEXT NOT NULL,project TEXT NOT NULL,event TEXT NOT NULL,how TEXT NOT NULL,
  at REAL NOT NULL,revision INTEGER NOT NULL DEFAULT 0,state TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',run TEXT NOT NULL DEFAULT '',times INTEGER NOT NULL DEFAULT 1,
  told TEXT NOT NULL DEFAULT '[]',UNIQUE(routine,event));
 CREATE INDEX IF NOT EXISTS flow_start_log_run ON flow_start_log(run);
 ''')

# ---- reading -----------------------------------------------------------------------------------------------------------------------------------
def _fs_row(c,id): return c.execute('SELECT * FROM flow_starts WHERE routine=?',(id,)).fetchone()
def _fs_flow(c,id):
 """The recipe with a flow behind this routine: {id, name, enabled, project, steps}, or None."""
 r=c.execute('SELECT r.id,r.name,r.enabled,x.project,f.steps FROM routines r JOIN recipes x ON x.routine=r.id JOIN recipe_flows f ON f.routine=r.id WHERE r.id=?',(id,)).fetchone()
 return dict(r,steps=json.loads(r['steps'])) if r else None
def _fs_paths(r):
 try: p=json.loads(r['paths'])
 except (TypeError,ValueError): p=[]
 return p if isinstance(p,list) else []
def flow_tasks(c):
 """The board tasks of every flow run the hub still has, whoever started it: what they save never starts a flow."""
 out=set()
 for (steps,) in c.execute('SELECT steps FROM recipe_flow_runs').fetchall():
  try: out.update(x['task'] for x in json.loads(steps).values() if x.get('task'))
  except (TypeError,ValueError,AttributeError): pass
 return out
def _fs_made(c,now,days=31,id=''):
 from hubstore.event_rules import _made
 return dict(_made(c,now,days,flow_tasks(c)),mine=_fs_worked(c,id) if id else [])
def _fs_worked(c,id):
 """When an agent worked on a run of this flow, whoever started it: [(from, to or None)]."""
 ids=set()
 for (steps,) in c.execute('SELECT steps FROM recipe_flow_runs WHERE routine=?',(id,)).fetchall(): ids|={x['task'] for x in _fs_json(steps).values() if isinstance(x,dict) and x.get('task')}
 ids=sorted(ids); out=[]
 for k in range(0,len(ids),200):
  part=ids[k:k+200]; marks=','.join('?'*len(part))
  out+=[(r[0],r[1]) for r in c.execute(f"SELECT claimed,finished FROM prompt_handoffs WHERE claimed IS NOT NULL AND (id IN (SELECT handoff FROM board_attempts WHERE task IN ({marks})) OR id IN (SELECT handoff FROM board_tasks WHERE id IN ({marks})))",(*part,*part)).fetchall()]
 return out
def _fs_own(c,pid,rev,worked):
 """Whether a save may be the work of a run of this flow though nothing in it says so: a key or an app saved it, naming no hand-off, while an agent
 worked for the flow (an agent can save with another key than the one that took its task). One made in the portal is a person's."""
 from hubstore.event_rules import _TAG
 r=c.execute('SELECT created,metadata FROM checkpoints WHERE project=? AND revision=?',(pid,rev)).fetchone(); m=_fs_json(r['metadata']) if r else {}
 if m.get('auth') in (None,'','web'): return False
 tag=_TAG.fullmatch(str(m.get('event_id') or '').split('/',1)[0])
 if tag and c.execute('SELECT 1 FROM prompt_handoffs WHERE id=?',(tag.group(1),)).fetchone(): return False
 return any(a-5<=r['created']<=(b or r['created'])+120 for a,b in worked)
FS_OWN='Saved with a key or an app while an agent worked for this flow, so it counts as its own work'
def _fs_wait(c,f,now):
 """Why this flow may not start by itself now, though it is on: '' when it may. Run it now by hand is held at the board for the same reasons."""
 from hubstore.guardrails import _stop
 from hubstore.automation_control import _why
 if not c.execute('SELECT 1 FROM projects WHERE id=?',(f['project'],)).fetchone(): return 'Its project was deleted'
 if _stop(c): return 'Every agent is stopped (Settings, Security, Agent guardrails)'
 if c.execute('SELECT 1 FROM project_flags WHERE project=?',(f['project'],)).fetchone(): return 'Its project is archived'
 return _why(c,f['project'],'hand_out',now) or ('' if f['enabled'] else 'The routine is turned off')
def _fs_busy(c,id):
 """Why another run may not start: the last one still goes, or work of it is still out. '' when it may."""
 run=c.execute("SELECT * FROM recipe_flow_runs WHERE routine=? AND state='running' ORDER BY started DESC LIMIT 1",(id,)).fetchone()
 if run:
  gate=next((s for s in json.loads(run['steps']) if _rf._can_approve(c,run,s)),'')
  if not gate and any(x.get('ask') and not x.get('over') for x in json.loads(run['steps']).values()): return 'Its last run still waits for a person'   # 1.276.0
  return f'Its last run still waits for your approval of {gate}' if gate else 'Its last run is still going'
 run=c.execute('SELECT steps FROM recipe_flow_runs WHERE routine=? ORDER BY started DESC LIMIT 1',(id,)).fetchone()
 ids=[x['task'] for x in json.loads(run['steps']).values() if x.get('task')] if run else []
 if ids and c.execute(f"SELECT 1 FROM board_tasks WHERE id IN ({','.join('?'*len(ids))}) AND status IN ('underway','review') LIMIT 1",ids).fetchone(): return 'Work of its last run is still going'
 return ''
def _fs_times(n): return 'once' if n==1 else f'{n} times'
def _fs_full(c,id,cap,now):
 n=c.execute(f"SELECT count(*) FROM flow_start_log WHERE routine=? AND at>? AND state IN ({','.join('?'*len(FS_COUNT))})",(id,now-86400,*FS_COUNT)).fetchone()[0]
 return f'It already started {_fs_times(n)} in 24 hours (its limit)' if n>=cap else ''
def _fs_opens(c,id,cap,now):
 """When its limit in 24 hours lets it start again: now when it does."""
 r=c.execute(f"SELECT at FROM flow_start_log WHERE routine=? AND state IN ({','.join('?'*len(FS_COUNT))}) ORDER BY at DESC LIMIT 1 OFFSET ?",(id,*FS_COUNT,cap-1)).fetchone()
 return max(now,r[0]+86400) if r else now
def _fs_due(c,r,now):
 """When the saves a flow waits with start it, as far as the hub knows: once the project is quiet and its limit lets it."""
 return max(min((r['pending_last'] or now)+r['quiet']*60,(r['pending_first'] or now)+FS_MAX_WAIT),_fs_opens(c,r['routine'],r['max_day'],now) if _fs_full(c,r['routine'],r['max_day'],now) else 0)
def _fs_new(c,f,made):
 """The newest revision since this flow's last run that neither the hub's upkeep nor a flow or rule made, or 0."""
 from hubstore.event_rules import _made_revision
 last=c.execute('SELECT max(revision) FROM recipe_flow_runs WHERE routine=? AND project=?',(f['id'],f['project'])).fetchone()[0] or 0
 for x in c.execute('SELECT revision,metadata FROM checkpoints WHERE project=? AND revision>? ORDER BY revision DESC LIMIT ?',(f['project'],last,FS_SAVES)).fetchall():
  if not _fs_recipes._hub_own(_fs_json(x['metadata'])) and not _made_revision(c,f['project'],x['revision'],made): return x['revision']
 return 0
def _fs_json(t):
 try: v=json.loads(t)
 except (TypeError,ValueError): v={}
 return v if isinstance(v,dict) else {}

# ---- the log -----------------------------------------------------------------------------------------------------------------------------------
def _fs_note(c,id,pid,event,how,now,state,detail,revision=0,run=''):
 """Write one decision, once per event. The same answer again and again (a schedule that meets a pause, saves that do not match) is one row with
 a count. Returns the row's id, or None when this event was decided before."""
 if c.execute('SELECT 1 FROM flow_start_log WHERE routine=? AND event=?',(id,event)).fetchone(): return None
 detail=_cut(detail,400)
 if state in ('skipped','nomatch','ignored'):
  last=c.execute('SELECT id,how,state,detail FROM flow_start_log WHERE routine=? ORDER BY id DESC LIMIT 1',(id,)).fetchone()
  if last and (last['how'],last['state'],last['detail'])==(how,state,detail):
   c.execute('UPDATE flow_start_log SET event=?,at=?,revision=?,times=times+1 WHERE id=?',(event,now,revision,last['id'])); return last['id']
 return c.execute('INSERT INTO flow_start_log(routine,project,event,how,at,revision,state,detail,run) VALUES(?,?,?,?,?,?,?,?,?)',(id,pid,event,how,now,revision,state,detail,run)).lastrowid
def _fs_started_by(c,run_id):
 """recipe_flows.STARTED_BY: who added the tasks of a run that started by itself."""
 r=c.execute('SELECT routine,how,event FROM flow_start_log WHERE run=?',(run_id,)).fetchone()
 if not r: return ''
 return ':'.join(r['event'].split(':')[:2]) if r['how']=='rule' else FLOW_MARK+r['routine']
_rf.STARTED_BY.append(_fs_started_by)

# ---- starting ----------------------------------------------------------------------------------------------------------------------------------
def _fs_start(f,how,event,now,since=None,detail='',cap=FS_DAY[2]):
 """Start one run, or say why not: {state, detail, run}. The row is written first, in one transaction with the checks, so two looks (or two
 hubs on one database) start one run at most."""
 rid='rf_'+secrets.token_hex(6)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  rev=(c.execute('SELECT revision FROM projects WHERE id=?',(f['project'],)).fetchone() or [0])[0]
  why=_fs_wait(c,f,now) or _fs_busy(c,f['id']) or _fs_full(c,f['id'],cap,now)
  n=_fs_note(c,f['id'],f['project'],event,how,now,'skipped' if why else 'running',why or detail,rev,'' if why else rid)
  if n is None: return dict(state='seen',detail='It was decided before',run='')
  if why: return dict(state='skipped',detail=why,run='')
 by=':'.join(event.split(':')[:2]) if how=='rule' else FLOW_MARK+f['id']
 try: _rf.rf_start(f['id'],rid,by,since); state,said='started',detail
 except Exception as e: state,said='failed',str(e) or type(e).__name__
 off=''
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('UPDATE flow_start_log SET state=?,detail=? WHERE id=?',(state,_cut(said,400),n))
  if how!='rule':   # a rule counts its own failures and turns itself off
   if state=='started': c.execute('UPDATE flow_starts SET fails=0 WHERE routine=?',(f['id'],))
   else:
    c.execute('UPDATE flow_starts SET fails=fails+1 WHERE routine=?',(f['id'],)); r=_fs_row(c,f['id'])
    if r and r['enabled'] and r['fails']>=FS_FAILS_OFF: off=_fs_off(c,f['id'],f'It could not start {FS_FAILS_OFF} times in a row, the last time: {said}',now)
 _fs_trail(f,how,state,event,rid if state=='started' else '',said if state=='failed' else '')
 if off: notify_event('board','A flow no longer starts by itself',f"{f['name']}: {off}",open=place('connections','flow',f['id']))
 return dict(state=state,detail=said,run=rid if state=='started' else '')
def _fs_off(c,id,why,now):
 why=_cut(why,300)
 c.execute('UPDATE flow_starts SET enabled=0,off_why=?,pending=0,pending_first=NULL,pending_last=NULL,next_run=NULL,updated=? WHERE routine=?',(why,now,id)); return why
def _fs_trail(f,how,state,event,run,why):
 """An audit trail entry for a start nobody pressed. Never a step's text."""
 try:
  from hubstore.audit_trail import audit_trail_record
  audit_trail_record('flow_started_itself','failed' if state=='failed' else 'ok','change',key='',key_label='Flows',target=f['id'],project=f['project'],via='flows',
   detail={k:v for k,v in dict(how=how,event=event,run=run,why=_cut(why,200),reason='error' if state=='failed' else '').items() if v})
 except Exception: pass   # recording never stops a start
def flow_start_rule(rule_id,event,flow_id,now,since=None):
 """An event rule starts a flow (hubstore/event_rules.py). The rule's own cool-down and cap were checked; the flow's own limit holds as well."""
 with connect() as c:
  f=_fs_flow(c,flow_id); r=_fs_row(c,flow_id)
  if not f: raise ValueError('The flow it starts was deleted, or has no steps')
  if event.startswith('save:') and _fs_own(c,f['project'],int(event[5:]),_fs_worked(c,flow_id)): return dict(state='skipped',detail=FS_OWN,run='')
 return _fs_start(f,'rule',f'rule:{rule_id}:{event}',now,since,'By an event rule',r['max_day'] if r else FS_DAY[2])

def flow_start_would(c,project_id,flow_id,now):
 """For an event rule's Try it: the flow's name and why it would not start now, or ''."""
 f=_fs_flow(c,flow_id); r=_fs_row(c,flow_id)
 if not f or f['project']!=project_id: return 'The flow was deleted','The flow it starts was deleted, has no steps, or is another project\'s now'
 return f['name'],_fs_wait(c,f,now) or _fs_busy(c,flow_id) or _fs_full(c,flow_id,r['max_day'] if r else FS_DAY[2],now)

def flow_starts_tick(now=None):
 """Background (every 30 seconds): start the flows that are due, and tell about approvals that runs nobody started wait for. Returns the starts:
 [{routine, state, detail, run}]. One flow's fault does not keep the others from starting; it is raised at the end."""
 now=now or time.time(); out=[]; fault=None
 with connect() as c:
  rows=c.execute('SELECT * FROM flow_starts WHERE enabled=1 ORDER BY routine').fetchall()   # none on a new hub
 for r in rows:
  try: out+=_fs_look(r,now)
  except Exception as e: fault=fault or e
 try: _fs_tell(now); _fs_tidy(now)
 except Exception as e: fault=fault or e
 if fault: raise fault
 return out
def _fs_look(r,now):
 """One flow's look: the saves since the last look, then the clock, then a save that waited for quiet."""
 id=r['routine']; out=[]; due=None
 with connect() as c:
  f=_fs_flow(c,id)
  if not f:
   c.execute('BEGIN IMMEDIATE')
   if c.execute('SELECT 1 FROM routines WHERE id=?',(id,)).fetchone(): _fs_off(c,id,'The flow has no steps any more',now)
   else: c.execute('DELETE FROM flow_starts WHERE routine=?',(id,))
   return out
  if not c.execute('SELECT 1 FROM projects WHERE id=?',(f['project'],)).fetchone():
   c.execute('BEGIN IMMEDIATE'); _fs_off(c,id,'Its project was deleted',now); return out
  if r['on_save']: _fs_saves(c,r,f,now)
 if r['schedule'] and r['next_run'] is not None and r['next_run']<=now:
  with connect() as c:   # its next time first, in one transaction: a planned time starts once
   c.execute('BEGIN IMMEDIATE'); x=_fs_row(c,id)
   if x and x['enabled'] and x['next_run'] is not None and x['next_run']<=now:
    due=x['next_run']; c.execute('UPDATE flow_starts SET next_run=? WHERE routine=?',(_next(_parse(x['schedule']),_zone(x['tz'],x['utc_offset'])[0],now,due),id))
 if due is not None:
  late=f"It was due {_fs_ago(now-due)} earlier, while the hub was off or busy" if now-due>FS_LATE else ''
  with connect() as c:
   nothing=r['only_new'] and not _fs_wait(c,f,now) and not _fs_new(c,f,_fs_made(c,now)); last=c.execute('SELECT max(revision) FROM recipe_flow_runs WHERE routine=? AND project=?',(id,f['project'])).fetchone()[0]
   if nothing: c.execute('BEGIN IMMEDIATE'); _fs_note(c,id,f['project'],f'at:{int(due)}','schedule',now,'skipped','Nothing new was saved since its last run',last or 0)
  if nothing: out.append(dict(routine=id,state='skipped',detail='Nothing new was saved since its last run',run=''))
  else:
   got=_fs_start(f,'schedule',f'at:{int(due)}',now,last,late,r['max_day'])
   if got['state']!='seen': out.append(dict(got,routine=id))
 with connect() as c:
  x=_fs_row(c,id)
  if not x or not x['enabled'] or not x['pending'] or not _fs_quiet(x,now): return out
  if _fs_wait(c,f,now) or _fs_busy(c,id) or _fs_full(c,id,x['max_day'],now): return out   # it waits: the view says why, and one start covers every save meanwhile
 got=_fs_start(f,'save',f"save:{x['pending']}",now,x['pending_from'],_fs_saved_words(x),r['max_day'])
 with connect() as c:   # a save that came in between waits for its own quiet
  c.execute('UPDATE flow_starts SET pending=0,pending_first=NULL,pending_last=NULL WHERE routine=? AND pending=?',(id,x['pending']))
 if got['state']!='seen': out.append(dict(got,routine=id))
 return out
def _fs_quiet(x,now): return now-(x['pending_last'] or 0)>=x['quiet']*60 or now-(x['pending_first'] or now)>=FS_MAX_WAIT
def _fs_saved_words(x): return f"For revision {x['pending']}" if x['pending']<=x['pending_from']+1 else f"For revisions {x['pending_from']+1} to {x['pending']}"
def _fs_ago(s): return f'{int(s//60)} minutes' if s<7200 else f'{int(s//3600)} hours' if s<172800 else f'{int(s//86400)} days'
def _fs_judge(c,f,paths,x,made,old=None):
 """What one save means to a flow: ('match', files) or ('ignored' or 'nomatch', why). x: its checkpoint row (revision, metadata)."""
 from hubstore.event_rules import _made_revision
 pid=f['project']; rev=x['revision']
 if _fs_recipes._hub_own(_fs_json(x['metadata'])): return 'nomatch',"The hub's own upkeep (its start page, merged notes)"
 if _made_revision(c,pid,rev,made): return 'ignored','A flow or an event rule made that save'
 if _fs_own(c,pid,rev,made.get('mine') or ()): return 'ignored',FS_OWN
 if not paths: return 'match',''
 try: new=_fs_recipes._manifest(c,pid,rev); was=_fs_recipes._manifest(c,pid,rev-1) if rev>1 else {}
 except ValueError: return 'nomatch','What it changed is no longer known'
 changed=sorted(p for p in set(was)|set(new) if was.get(p)!=new.get(p))
 if any(_fs_recipes._match(p,paths) for p in changed): return 'match',''
 return 'nomatch','It changed '+(', '.join(changed[:3])+(f' and {len(changed)-3} more' if len(changed)>3 else '') if changed else 'no file')+'; none of these match '+', '.join(paths[:5])
def _fs_saves(c,r,f,now):
 """The saves since the last look: those that count mark the flow as due once the project is quiet, the others are noted with why."""
 rev=c.execute('SELECT revision FROM projects WHERE id=?',(f['project'],)).fetchone()[0]
 if rev<=r['seen']: return
 made=_fs_made(c,now,id=r['routine']); paths=_fs_paths(r); hit=[]; notes=[]; seen=r['seen']
 for x in c.execute('SELECT revision,created,metadata FROM checkpoints WHERE project=? AND revision>? ORDER BY revision LIMIT ?',(f['project'],r['seen'],FS_SAVES)).fetchall():
  seen=x['revision']; state,why=_fs_judge(c,f,paths,x,made)
  if state=='match': hit.append((x['revision'],x['created']))
  else: notes.append((x['revision'],state,f"Revision {x['revision']}: {why}" if paths and state=='nomatch' else why))
 c.execute('BEGIN IMMEDIATE')
 if not c.execute('UPDATE flow_starts SET seen=? WHERE routine=? AND enabled=1 AND seen=?',(max(seen,r['seen']),r['routine'],r['seen'])).rowcount: return   # another look was first
 for n,state,why in notes: _fs_note(c,r['routine'],f['project'],f'save:{n}','save',now,state,why,n)
 if hit:
  c.execute('UPDATE flow_starts SET pending=?,pending_from=CASE WHEN pending>0 THEN pending_from ELSE ? END,pending_first=COALESCE(pending_first,?),pending_last=? WHERE routine=?',
   (hit[-1][0],hit[0][0]-1,hit[0][1],hit[-1][1],r['routine']))
def _fs_tell(now):
 """One alert for each approval that a run nobody pressed Run for waits for. A run that needs nothing from you says nothing."""
 tell=[]
 with connect() as c:
  for l in c.execute("SELECT l.id,l.told,l.run,r.name FROM flow_start_log l JOIN recipe_flow_runs x ON x.id=l.run JOIN routines r ON r.id=l.routine WHERE x.state='running'").fetchall():
   run=c.execute('SELECT * FROM recipe_flow_runs WHERE id=?',(l['run'],)).fetchone(); told=json.loads(l['told'])
   fresh=[s for s in json.loads(run['steps']) if s not in told and _rf._can_approve(c,run,s)]
   if fresh: plan={s['id']:s['title'] for s in _rf._run_plan(c,run)}; tell.append((l['id'],told+fresh,l['name'],[plan[s] for s in fresh if s in plan],run['routine']))
  if tell: c.execute('BEGIN IMMEDIATE')
  for n,told,*_ in tell: c.execute('UPDATE flow_start_log SET told=? WHERE id=?',(json.dumps(told),n))
 for _,_,name,titles,routine in tell: notify_event('board','A flow waits for your approval',_cut(f"{name}: {', '.join(titles)} (Connect devices, Routines, Flow)",240),open=place('connections','flow',routine))
def _fs_tidy(now):
 with connect() as c:
  c.execute("UPDATE flow_start_log SET state='unknown',detail='The hub stopped while it started this run: look at the board before you run it again' WHERE state='running' AND at<?",(now-FS_STUCK,))
  c.execute(f"DELETE FROM flow_start_log WHERE at<? AND project NOT IN {HELD_PROJECTS} AND run NOT IN (SELECT id FROM recipe_flow_runs WHERE state='running') AND (at<? OR id<=COALESCE((SELECT x.id FROM flow_start_log x WHERE x.routine=flow_start_log.routine ORDER BY x.id DESC LIMIT 1 OFFSET ?),0))",
   (now-86400,now-FS_KEEP_DAYS*86400,FS_KEEP))
  c.execute(f"DELETE FROM flow_start_log WHERE at<? AND project NOT IN {HELD_PROJECTS} AND state IN ('nomatch','ignored') AND id<=COALESCE((SELECT x.id FROM flow_start_log x WHERE x.routine=flow_start_log.routine AND x.state IN ('nomatch','ignored') ORDER BY x.id DESC LIMIT 1 OFFSET ?),0)",(now-86400,FS_KEEP_OTHER))   # saves that did not match never push the starts out

# ---- settings and views ------------------------------------------------------------------------------------------------------------------------
def _fs_log_view(c,x):
 run=c.execute('SELECT state FROM recipe_flow_runs WHERE id=?',(x['run'],)).fetchone() if x['run'] else None
 return dict(id=x['id'],at=x['at'],how=x['how'],state=x['state'],detail=x['detail'],revision=x['revision'],run=x['run'],run_state=run['state'] if run else '',times=x['times'])
def _fs_rules(c,f):
 """The event rules that start this flow: [{id, sentence, on}]."""
 from hubstore.event_rules import _params, _sentence
 return [dict(id=r['id'],sentence=_sentence(c,r),on=bool(r['enabled'])) for r in c.execute("SELECT * FROM event_rules WHERE action='flow' ORDER BY created").fetchall() if _params(r).get('flow')==f['id']]
def _fs_view(c,id,now=None):
 now=now or time.time(); _rf._routine(c,id); f=_fs_flow(c,id); r=_fs_row(c,id)
 d=dict(routine=id,flow=bool(f),on=bool(r and r['enabled']),schedule=r['schedule'] if r else '',tz=r['tz'] if r else '',utc_offset=r['utc_offset'] if r else None,on_save=bool(r and r['on_save']),
  paths=_fs_paths(r) if r else [],quiet=r['quiet'] if r else FS_QUIET[2],max_day=r['max_day'] if r else FS_DAY[2],only_new=bool(r and r['only_new']),off_why=r['off_why'] if r else '',by=r['by_name'] if r else '')
 p=_parse(d['schedule']); _,zone,note=_zone(d['tz'],d['utc_offset'])
 d['plan']=dict(kind=p[0],minutes=p[1] if p[0]=='every' else None,days=[_fs_routines.DAYS[x] for x in p[1]] if p[0]=='at' else [],at=f'{p[2]:02d}:{p[3]:02d}' if p[0]=='at' else '')
 d.update(when=_when(p,zone) if p[0] else '',next_run=r['next_run'] if r and r['enabled'] and p[0] else None,note=note)
 if p[0]=='every' and 1440/p[1]>d['max_day']: d['note']=(note+'. ' if note else '')+f"This schedule comes round {1440//p[1]} times a day and at most {d['max_day']} of them start a run"
 d['limits']=dict(max_day=list(FS_DAY),quiet=list(FS_QUIET),days=list(FS_TRY_DAYS))
 d['held']=(_fs_wait(c,f,now) or _fs_busy(c,id) or _fs_full(c,id,r['max_day'],now)) if f and d['on'] else ''
 d['waiting']=dict(revision=r['pending'],since=r['pending_first'],at=_fs_due(c,r,now)) if r and r['enabled'] and r['pending'] else None
 d['rules']=_fs_rules(c,dict(id=id))
 d['log']=[_fs_log_view(c,x) for x in c.execute('SELECT * FROM flow_start_log WHERE routine=? ORDER BY id DESC LIMIT ?',(id,FS_SHOWN)).fetchall()]
 d['started_today']=c.execute(f"SELECT count(*) FROM flow_start_log WHERE routine=? AND at>? AND state IN ({','.join('?'*len(FS_COUNT))})",(id,now-86400,*FS_COUNT)).fetchone()[0]
 return d
def _fs_whole(v,what,lo,hi,default):
 if v is None or v=='': return default
 if isinstance(v,bool) or not isinstance(v,int) or not lo<=v<=hi: raise ValueError(f'{what} is a whole number from {lo} to {hi}')
 return v
def _fs_clean(schedule,tz,utc_offset,on_save,paths,quiet,max_day,only_new):
 p=_parse(schedule)
 if not isinstance(tz,str) or (tz and not TZ_RE.fullmatch(tz)): raise ValueError('tz is a time zone name such as Europe/Berlin or America/New_York')
 if utc_offset is not None and (isinstance(utc_offset,bool) or not isinstance(utc_offset,int) or not -840<=utc_offset<=840): raise ValueError('utc_offset is minutes east of UTC, from -840 to 840')
 if tz and tz.upper()!='UTC' and (_zone(tz,utc_offset)[0] is datetime.timezone.utc or _zone(tz,utc_offset)[2] and _tzdata()): raise ValueError('Unknown time zone: '+tz)
 for k,v in (('on_save',on_save),('only_new',only_new)):
  if not isinstance(v,bool): raise ValueError(f'{k} is true or false')
 return dict(schedule=_canon(p),tz=tz,utc_offset=utc_offset,on_save=on_save,paths=_fs_recipes._pats(paths,'paths') if on_save else [],quiet=_fs_whole(quiet,'quiet (minutes)',*FS_QUIET),
  max_day=_fs_whole(max_day,'max_day',*FS_DAY),only_new=only_new)
def flow_starts_get(id: str):
 """Admin (portal): how a recipe's flow (its routine's id) starts by itself: whether it is on, its schedule in words and next time, whether a save
 starts it, what it waits for now, its limit in 24 hours, the event rules that start it, and the last 10 decisions with each run's state."""
 with connect() as c: return _fs_view(c,id)
def flow_starts_set(id: str,on: bool,schedule: str='',tz: str='',utc_offset: int | None=None,on_save: bool=False,paths: list | None=None,quiet: int | None=None,
 max_day: int | None=None,only_new: bool=False,_actor=None):
 """Admin (portal): let a recipe's flow start by itself, or stop that (on=false keeps the settings). schedule: as for a routine ("every 6h",
 "weekdays 07:30"), or empty. on_save: also after a save to its project, once nothing was saved for `quiet` minutes (10); paths: only when a save
 changed a matching file. max_day: the most starts in 24 hours, event rules' included (4). only_new: leave a planned time out when nobody saved
 anything since its last run. It looks only at saves from now on. The run is the one Run it now makes: approvals, step limit, policy, pause and
 budgets hold the same."""
 if not isinstance(on,bool): raise ValueError('on is true or false')
 s=_fs_clean(schedule,tz,utc_offset,on_save,paths,quiet,max_day,only_new); now=time.time()
 if on and not s['schedule'] and not on_save: raise ValueError('Choose a time, or After a save, for the flow to start by itself')
 from hubstore.admins import admin_name
 by=admin_name(_actor) if _actor else 'You (portal)'
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _rf._routine(c,id); f=_fs_flow(c,id); old=_fs_row(c,id)
  if on and not f: raise ValueError('Save the flow with at least one step first')
  p=_parse(s['schedule']); same=old and old['enabled'] and on
  nxt=old['next_run'] if same and old['next_run'] and (old['schedule'],old['tz'],old['utc_offset'])==(s['schedule'],tz,utc_offset) else _next(p,_zone(tz,utc_offset)[0],now) if on else None
  keep=same and old['on_save'] and on_save and _fs_paths(old)==s['paths']   # the same saves count: what waits for quiet keeps waiting
  rev=c.execute('SELECT revision FROM projects WHERE id=?',(f['project'],)).fetchone() if f else None
  vals=(int(on),s['schedule'],tz,utc_offset,int(on_save),json.dumps(s['paths'],ensure_ascii=False),s['quiet'],s['max_day'],int(only_new),nxt,old['seen'] if keep else (rev[0] if rev else 0),_cut(by,120),now)
  c.execute('INSERT INTO flow_starts(enabled,schedule,tz,utc_offset,on_save,paths,quiet,max_day,only_new,next_run,seen,by_name,updated,routine) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(routine) DO UPDATE SET '
   'enabled=excluded.enabled,schedule=excluded.schedule,tz=excluded.tz,utc_offset=excluded.utc_offset,on_save=excluded.on_save,paths=excluded.paths,quiet=excluded.quiet,max_day=excluded.max_day,'
   "only_new=excluded.only_new,next_run=excluded.next_run,seen=excluded.seen,by_name=excluded.by_name,updated=excluded.updated,fails=0,off_why=''",(*vals,id))
  if not keep: c.execute('UPDATE flow_starts SET pending=0,pending_from=0,pending_first=NULL,pending_last=NULL WHERE routine=?',(id,))
  return _fs_view(c,id)
def flow_starts_log(id: str,limit: int=50):
 """Admin (portal): what a flow that starts by itself decided, newest first (up to 200, kept 30 days): each start with its run's state, and each
 planned time, save or rule that did not start one, with why."""
 if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=FS_KEEP: raise ValueError(f'limit is 1 to {FS_KEEP}')
 with connect() as c: _rf._routine(c,id); return [_fs_log_view(c,x) for x in c.execute('SELECT * FROM flow_start_log WHERE routine=? ORDER BY id DESC LIMIT ?',(id,limit)).fetchall()]

# ---- trying it over the past -------------------------------------------------------------------------------------------------------------------
def flow_starts_try(id: str,schedule: str='',tz: str='',utc_offset: int | None=None,on_save: bool=False,paths: list | None=None,quiet: int | None=None,max_day: int | None=None,
 only_new: bool=False,days: int | None=None):
 """Admin (portal): when these settings would have started the flow over the last `days` (14, up to 60), from the saves the hub still holds, and the
 next planned times. Each row says what it would have done, or which condition stopped it. Starts, adds and records nothing. Pauses, windows and
 how long a run took back then are not known, so they are not counted."""
 s=_fs_clean(schedule,tz,utc_offset,on_save,paths,quiet,max_day,only_new); days=_fs_whole(days,'days',*FS_TRY_DAYS); now=time.time(); lo=now-days*86400
 if not s['schedule'] and not on_save: raise ValueError('Choose a time, or After a save, to try')
 with connect() as c:
  f=_fs_flow(c,id)
  if not f: _rf._routine(c,id); raise ValueError('Save the flow with at least one step first')
  p=_parse(s['schedule']); zone=_zone(tz,utc_offset)[0]
  saves=c.execute('SELECT revision,created,metadata FROM checkpoints WHERE project=? AND created>=? ORDER BY revision DESC LIMIT ?',(f['project'],lo,FS_TRY_SAVES+1)).fetchall() if on_save or only_new else []
  cut=len(saves)>FS_TRY_SAVES; saves=list(reversed(saves[:FS_TRY_SAVES])); made=_fs_made(c,now,31+days,id); judged=[]
  for x in saves:
   state,why=_fs_judge(c,f,s['paths'],x,made); judged.append((x['revision'],x['created'],state,why))
  first=c.execute('SELECT min(created) FROM checkpoints WHERE project=?',(f['project'],)).fetchone()[0]
 looked=max(lo,saves[0]['created']) if cut else lo
 rows=[]
 if on_save:
  wait=None   # [first save, last save, newest revision, revision before the first]
  def settle(until):
   nonlocal wait
   if wait:
    at=min(wait[1]+s['quiet']*60,wait[0]+FS_MAX_WAIT)
    if at<=until: rows.append(dict(at=at,how='save',what=_fs_saved_words(dict(pending=wait[2],pending_from=wait[3])),state='start',why='',revision=wait[2],since=wait[3])); wait=None
  for rev,at,state,why in judged:
   settle(at)
   if state=='match': wait=[wait[0],at,rev,wait[3]] if wait else [at,at,rev,rev-1]
   else: rows.append(dict(at=at,how='save',what=f'Revision {rev} was saved',state=state,why=why,revision=rev))
  settle(now)
  if wait: rows.append(dict(at=min(wait[1]+s['quiet']*60,wait[0]+FS_MAX_WAIT),how='save',what=_fs_saved_words(dict(pending=wait[2],pending_from=wait[3])),state='start',why='',revision=wait[2],since=wait[3]))
 t=lo; planned=0
 while p[0] and planned<1000:
  t=_next(p,zone,t)
  if t is None or t>now: break
  rows.append(dict(at=t,how='schedule',what='A planned time',state='start',why='',revision=0)); planned+=1
 rows.sort(key=lambda x:x['at']); began=[]; fresh=[(at,state) for _,at,state,_ in judged if state!='ignored']
 i=0
 while i<len(rows):
  x=rows[i]; i+=1
  if x['state']!='start': continue
  if only_new and x['how']=='schedule' and began and not any(began[-1]<at<=x['at'] for at,_ in fresh): x.update(state='skipped',why='Nothing new was saved since the run before'); continue
  full=sum(b>x['at']-86400 for b in began)>=s['max_day']
  if full and x['how']=='save':   # it waits for the limit, and the saves until then go with it
   at=began[-s['max_day']]+86400; more=[y for y in rows[i:] if y['how']=='save' and y['state']=='start' and y['at']<=at]
   if more: x['revision']=more[-1]['revision']
   x.update(at=at,what=_fs_saved_words(dict(pending=x['revision'],pending_from=x['since'])),why=f"It waited: it had already started {_fs_times(s['max_day'])} in 24 hours (its limit)")
   i-=1; rows=[y for k,y in enumerate(rows) if k!=i and not any(y is m for m in more)]; k=next((k for k in range(i,len(rows)) if rows[k]['at']>at),len(rows)); rows.insert(k,x); continue
  if full: x.update(state='skipped',why=f"It would already have started {_fs_times(s['max_day'])} in 24 hours (its limit)"); continue
  began.append(x['at'])
 nxt=[]; t=now
 while p[0] and len(nxt)<5:
  t=_next(p,zone,t)
  if t is None: break
  nxt.append(t)
 work=[s_ for s_ in f['steps'] if s_['kind']!='approval']; gates=[s_ for s_ in f['steps'] if s_['kind']=='approval' and not s_.get('ask')]; people=[s_ for s_ in f['steps'] if s_.get('ask')]
 does=f"Each start would add {len(work)} task{'' if len(work)==1 else 's'} to the board"+(f" and wait for your approval {_fs_times(len(gates))}" if gates else '')+(f" and ask a person {_fs_times(len(people))}" if people else '')+': '+', '.join(s_['title'] for s_ in f['steps'][:6])+(' and more' if len(f['steps'])>6 else '')
 return dict(id=id,days=days,looked_from=looked,held_from=first,cut=cut,starts=len(began),left_out=len(rows)-len(began),rows=[{k:v for k,v in x.items() if k!='since'} for x in reversed(rows)][:FS_TRY_ROWS],more=max(0,len(rows)-FS_TRY_ROWS),next=nxt,does=does)

# ---- with the routine it belongs to ------------------------------------------------------------------------------------------------------------
def _fs_deleted(c,routine_id):
 c.execute('DELETE FROM flow_starts WHERE routine=?',(routine_id,)); c.execute('DELETE FROM flow_start_log WHERE routine=?',(routine_id,))
_fs_routines.UNDO_TABLES+=[('flow_starts','routine'),('flow_start_log','routine')]   # Undo of a deleted routine brings back how its flow starts too (hubstore/undo.py)
_fs_routines.DELETES.append(_fs_deleted)
def _fs_routine_view(c,r):
 """routines._view: how the routine's flow starts by itself, in words, while that is on."""
 x=c.execute('SELECT schedule,tz,utc_offset,on_save FROM flow_starts WHERE routine=? AND enabled=1',(r['id'],)).fetchone()
 if not x: return {}
 p=_parse(x['schedule']); return dict(flow_starts=', and '.join(w for w in (_when(p,_zone(x['tz'],x['utc_offset'])[1]) if p[0] else '','after a save' if x['on_save'] else '') if w))
_fs_routines.VIEWS.append(_fs_routine_view)
