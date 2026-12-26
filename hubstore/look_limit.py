"""Waiting for you: at most N (hub 1.273.0; hubweb/look_ops.py, static/js/look-limit.js, docs/waiting-for-you.md).

An owner says how many things of a project may wait for a person's look. While that many wait, agents start nothing new there: they finish and repair what is open.
As installed there is no such number and nothing changes. One number for the hub (every project, and work that names none) and one of its own per project; 0 there is
no limit.

What counts, per project (look_counts), each once as a person sees it: tasks and items in Needs you (a plan that waits for a look is one), a run that is paused because
it goes in circles, proposed changes nobody but a person looks at any more, clashes, and held deploys (one for a project, as the decision list has them). Not: what you
paused, what waits for another person, what you put off in the decision list, reviews an agent does, lessons and memories, offers to push, folder questions.

A place is taken by what waits and by new work that is being done: a decision frees one place, so one new thing starts and not a burst. Work that only waits itself (for
another task, a time, your Resume) holds none (_ll_next): two that wait for each other's place would never start. An item counts once however
many tasks it has, and so does a run of a flow. The board asks at one point (board._plan, once a task's prerequisites are done): look_pass() reads the counts once a
look, .hold() says why a task waits, .took() counts what goes out.

Never held: work that has been out before (a fix, another try, a review), the rest of an item or flow that has begun, repairs, work you added in the portal with the
priority First, and what you send yourself (board_task_go, Send it now). An item you added is planned at once and its tasks wait; one that a rule, a routine, an issue
or an agent added waits before it is planned. So whatever is counted ends by your decision or by the work already open, and nothing waits for itself.

Own tables; plain SQL (SQLite and PostgreSQL). An older hub ignores them: work goes out as it did."""
import json, re, time
from hubstore import board as _bd
from hubstore.db import connect
from hubstore.fair_queue import REPAIR_TITLE
from hubstore.formats import _cut
from hubstore.notify_send import notify_event
from hubstore.places import place, place_task
from hubstore.policy import Forbidden

LOOK_MOST=50; LOOK_LISTED=50
LOOK_NOTE=re.compile(r'^Waits: \d+ things? (?:in this project|without a project|(?:is|are) being worked on)')
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS look_limits(project TEXT PRIMARY KEY,most INTEGER NOT NULL,updated REAL NOT NULL,by TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS look_told(project TEXT PRIMARY KEY,at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS board_go(task TEXT PRIMARY KEY REFERENCES board_tasks(id) ON DELETE CASCADE,at REAL NOT NULL,by TEXT NOT NULL DEFAULT '');
 ''')

# ---- the numbers an owner set --------------------------------------------------------------------------------------------------------------------------------
def _ll_limits(c): return {r['project']:r['most'] for r in c.execute('SELECT project,most FROM look_limits')}
def _ll_most(limits,pid): return limits.get(pid,limits.get('',0)) if pid else limits.get('',0)

# ---- what waits, and what is being worked on -----------------------------------------------------------------------------------------------------------------
def _ll_put_off(c,now):
 """The items of the approvals inbox a person put off for now (hubstore/decision_inbox.py), as 'change:..', 'clash:..', 'deploy:..', 'plan:..', and the keys of their pages."""
 out=set()
 for r in c.execute("SELECT p.key,i.item FROM di_pages p LEFT JOIN di_items i ON i.key=p.key WHERE p.state='deferred' AND p.deferred_until>?",(now,)): out|={r[0],r[1]}
 return out
def look_waits(c,now=None,only=None):
 """What waits for a person now: [dict(project, kind: task|plan|circle|change|clash|deploy, id, title, at)]. only: these projects (a set), else all."""
 now=now or time.time(); off=_ll_put_off(c,now); out=[]; seen=set(); mine=lambda p: only is None or (p or '') in only
 def add(r,kind,id,title,at):
  if mine(r['project']): out.append(dict(project=r['project'] or '',kind=kind,id=id,title=title,at=at))
 for r in c.execute("""SELECT id,project,kind,title,updated,note FROM board_tasks t WHERE status='needs_you' AND NOT EXISTS(SELECT 1 FROM board_paused p WHERE p.task=t.id OR p.task=t.product) ORDER BY updated"""):
  seen.add(r['id'])
  if 'plan:'+r['id'] in off: continue
  add(r,'plan' if r['kind']=='product' and r['note'].startswith('Plan ready') else 'task',r['id'],r['title'],r['updated'])
 for r in c.execute("SELECT t.id,t.project,t.title,s.asked FROM circle_runs s JOIN board_tasks t ON t.handoff=s.handoff AND t.handoff<>'' WHERE s.state='asked' AND t.status='underway' ORDER BY s.asked"):
  seen.add(r['id']); add(r,'circle',r['id'],r['title'],r['asked'])
 for r in c.execute("SELECT id,project,title,created FROM change_proposals WHERE state='open' ORDER BY created").fetchall():
  if not mine(r['project']) or 'change:'+r['id'] in off: continue
  tasks=c.execute("SELECT t.id,t.status FROM prompt_handoffs h JOIN board_attempts a ON a.handoff=h.id JOIN board_tasks t ON t.id=a.task WHERE h.worker_proposal=?",(r['id'],)).fetchall()
  if any(t['id'] in seen or t['status'] in ('todo','underway','review') for t in tasks): continue   # the task that made it stands here already, or agents still look at it
  add(r,'change',r['id'],r['title'],r['created'])
 for r in c.execute("SELECT id,project,summary,created FROM clashes WHERE state='open' ORDER BY created"):
  if 'clash:'+r['id'] not in off: add(r,'clash',r['id'],r['summary'] or 'A save that clashed',r['created'])
 held=c.execute("SELECT id,project,kind,revision,created FROM tasks WHERE status='held' AND project IS NOT NULL ORDER BY created").fetchall()
 if held:
  from hubstore.approvals import deploys_by_themselves
  from hubstore.tasks import _board_wait
  alone=deploys_by_themselves(c); had=set()
  for r in held:
   if not mine(r['project']) or r['project'] in had or r['id'] in alone or {'deploy:'+r['id'],'deploy:'+r['project']}&off or r['kind']=='sync' and _board_wait(c,r['project']): continue
   had.add(r['project']); add(r,'deploy',r['id'],f"Send revision {r['revision']} to its computers" if r['revision'] else 'Work for its computers',r['created'])
 return out
def _ll_auto(t):
 """Whether no person added it on a page there and then: a rule, a flow, a job, an issue, an address, a computer's or an agent's key did."""
 by=t['created_by'] or 'web'; return by!='web' and not by.startswith('ps_')   # ps_: a person's own page
def _ll_next(c,now):
 """The tasks in To do that go out as soon as an agent is free. What you paused, what has a time, what waits for room in a plan (1.274.0) or for another task is none of
 them, so it holds no place: the task that it waits for may need that place."""
 rows=c.execute("""SELECT t.id,t.project,t.product,t.sent,t.depends FROM board_tasks t WHERE t.kind='task' AND t.status='todo' AND NOT EXISTS(SELECT 1 FROM board_paused z WHERE z.task IN (t.id,t.product))
  AND NOT EXISTS(SELECT 1 FROM board_not_before n WHERE n.task IN (t.id,t.product) AND n.at>?)
  AND NOT EXISTS(SELECT 1 FROM room_marks m WHERE m.task IN (t.id,t.product) AND m.at>COALESCE(t.sent,0))""",(now,)).fetchall()
 deps={r['id']:[x for x in _bd._json(r['depends'],[]) if isinstance(x,str)] for r in rows if r['depends']!='[]'}; ids=list(dict.fromkeys(x for d in deps.values() for x in d)); left=set()
 for k in range(0,len(ids),400): left|={x['id'] for x in _bd._unfinished(c,ids[k:k+400])}
 return [r for r in rows if not left.intersection(deps.get(r['id'],()))]
def _ll_flows(c):
 """{task: the running flow run it is a step of} (hubstore/recipe_flows.py)."""
 out={}
 for r in c.execute("SELECT id,steps FROM recipe_flow_runs WHERE state='running'"):
  try: out.update((x['task'],r['id']) for x in json.loads(r['steps']).values() if isinstance(x,dict) and x.get('task'))
  except (ValueError,AttributeError): pass
 return out

class LookPass:
 """One look at the board: the counts of every project with a limit, read once, and what this look sends out."""
 def __init__(self,c,now,limits=None):
  self.c=c; self.now=now; self.limits=_ll_limits(c) if limits is None else limits; self.on=any(self.limits.values()); self.held={}
  if not self.on: return
  self.waits={}; self.works={}; self.flows=_ll_flows(c); runs=set(self.flows.values()); self.begun=set()
  for w in look_waits(c,now): self.waits.setdefault(w['project'],[]).append(w)
  asked={w['id'] for ws in self.waits.values() for w in ws}
  ready=_ll_next(c,now)
  for t in [*c.execute("SELECT id,project,product FROM board_tasks WHERE kind='task' AND status IN ('underway','review')"),*(t for t in ready if t['sent'])]:
   if t['id'] not in asked: self._work(t)
  if self.flows:
   ids=list(self.flows)
   for k in range(0,len(ids),400):
    part=ids[k:k+400]; self.begun|={self.flows[r[0]] for r in c.execute(f"SELECT id FROM board_tasks WHERE (sent IS NOT NULL OR status='done') AND id IN ({','.join('?'*len(part))})",part)}   # done without being sent: a person's step, or one you approved
  # an item that has begun keeps its place while a task of it can go; one that came by itself has it from its planning on.
  next_={t['product'] for t in ready if t['product']}
  for p in c.execute("""SELECT p.id,p.project,p.created_by,EXISTS(SELECT 1 FROM board_tasks k WHERE k.product=p.id) AS planned,EXISTS(SELECT 1 FROM board_tasks k WHERE k.product=p.id AND k.sent IS NOT NULL) AS begun
    FROM board_tasks p WHERE p.kind='product' AND p.status='underway' AND NOT EXISTS(SELECT 1 FROM board_paused z WHERE z.task=p.id)"""):
   if p['begun']: self.begun.add(p['id'])
   if p['id'] in next_ and (p['begun'] or _ll_auto(p)) or not p['planned'] and _ll_auto(p): self.works.setdefault(p['project'] or '',set()).add(p['id'])
 def _unit(self,t): return t['product'] or self.flows.get(t['id']) or t['id']
 def _work(self,t): self.works.setdefault(t['project'] or '',set()).add(self._unit(t))
 def why(self,pid):
  """'' while a place is free in this project, else the words for the task that waits."""
  most=_ll_most(self.limits,pid)
  if not self.on or not most: return ''
  waits=len(self.waits.get(pid,())); works=len(self.works.get(pid,()))
  if waits+works<most: return ''
  here='in this project' if pid else 'without a project'   # LOOK_NOTE goes by these words
  said=f"{waits} thing{'' if waits==1 else 's'} {here} wait{'s' if waits==1 else ''} for you" if waits else ''
  if works and waits<most: said+=(' and ' if said else '')+(f"{works} more {'is' if works==1 else 'are'} being worked on" if said else f"{works} thing{' is' if works==1 else 's are'} being worked on {here}")+f' (at most {most} at a time)'
  return 'Waits: '+said
 def hold(self,t,group=()):
  """Why this task of the board, that has not been out yet, waits; '' when it may go."""
  pid=t['project'] or ''
  if not self.on or not _ll_most(self.limits,pid): return ''
  if any(x['sent'] or x['stage'] or x['tries'] for x in (t,*group)) or REPAIR_TITLE.match(t['title'] or ''): return ''   # a group goes together
  units={self._unit(x) for x in (t,*group)}
  if units&self.begun or units&self.works.get(pid,set()): return ''
  why=self.why(pid)
  if not why: return ''
  item=self.c.execute('SELECT * FROM board_tasks WHERE id=?',(t['product'],)).fetchone() if t['product'] else None; own=item or t
  if own['priority']==1 and own['created_by'] in ('web','',None): return ''
  if look_go(self.c,t,group): return ''
  self.held[pid]=self.held.get(pid,0)+1
  return why
 def hold_item(self,p):
  """Why an item waits before the leader plans it: only one that nobody added in the portal."""
  pid=p['project'] or ''
  if not self.on or not _ll_auto(p) or p['tries'] or p['sent'] or look_go(self.c,p): return ''
  why=self.why(pid)
  if why: self.held[pid]=self.held.get(pid,0)+1
  return why
 def took(self,t):
  if not self.on: return
  self._work(t); self.begun.add(self._unit(t))
 def took_item(self,p):
  if self.on and _ll_auto(p): self.works.setdefault(p['project'] or '',set()).add(p['id'])
 def tell(self):
  """One alert when the number is reached and work waits for it; none again until it was below."""
  if not self.on and not self.c.execute('SELECT 1 FROM look_told LIMIT 1').fetchone(): return
  told={r[0] for r in self.c.execute('SELECT project FROM look_told')}
  full={p for p,ws in (self.waits.items() if self.on else ()) if 0<_ll_most(self.limits,p)<=len(ws)}
  for p in told-full: self.c.execute('DELETE FROM look_told WHERE project=?',(p,))
  for p in full-told:
   if not self.held.get(p): continue
   r=self.c.execute('SELECT name FROM projects WHERE id=?',(p,)).fetchone() if p else None; n=len(self.waits[p])
   self.c.execute('INSERT INTO look_told(project,at) VALUES(?,?) ON CONFLICT(project) DO UPDATE SET at=excluded.at',(p,self.now))
   notify_event('board',_cut(f"{n} things wait for you"+(f" in {r[0]}" if r else ''),120),'Agents start nothing new there until you decide one. What is open goes on.',open=place('board'))
def look_held(note):
 """What a waiting task waits for by its note: 'look' (a place, here), 'room' (hub 1.274.0, hubstore/plan_room.py) or ''."""
 return 'look' if LOOK_NOTE.match(note or '') else 'room' if (note or '').startswith('Waits for room') else ''
def look_go(c,t,group=()):
 """Whether a person pressed Send it now on this task, its item or a task of its group."""
 ids=[x for x in (t['id'],t['product'],*(m['id'] for m in group)) if x]
 return bool(c.execute(f"SELECT 1 FROM board_go WHERE task IN ({','.join('?'*len(ids))})",ids).fetchone())
def look_run_waits(c,project_id,now):
 """Why new work that starts now would wait, or '': for a recipe's run that starts by itself (hubstore/recipes.py), and "Ready for agents?" (board.board_would)."""
 p=LookPass(c,now); return p.why(project_id) if p.on else ''

# ---- what a page shows ---------------------------------------------------------------------------------------------------------------------------------------
def look_state(c,now=None,pids=None):
 """The projects where the number is reached or work waits for a place: [dict(project, name, waiting, working, most, held)], the fullest first."""
 p=LookPass(c,now or time.time())
 if not p.on: return []
 held={}
 for r in c.execute("SELECT project,note FROM board_tasks WHERE status='todo' AND note LIKE 'Waits: %' AND handoff=''"):
  if LOOK_NOTE.match(r['note']): held[r['project'] or '']=held.get(r['project'] or '',0)+1
 names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}; out=[]
 for pid in {*p.waits,*p.works,*held}:
  most=_ll_most(p.limits,pid); n=len(p.waits.get(pid,()))
  if most and (n>=most or held.get(pid) and p.why(pid)) and (pids is None or pid in pids): out.append(dict(project=pid,name=names.get(pid,'No project' if not pid else pid),waiting=n,working=len(p.works.get(pid,())),most=most,held=held.get(pid,0)))
 return sorted(out,key=lambda x:(-x['waiting'],x['name'].casefold()))
def _ll_view(c,pid):
 limits=_ll_limits(c); now=time.time(); own=limits.get(pid) if pid else None; most=_ll_most(limits,pid)
 p=LookPass(c,now,limits if most else {**limits,pid:LOOK_MOST})   # with no limit it still says how many wait, to choose a number by
 return dict(project=pid,most=limits.get('',0) if not pid else most,hub=limits.get('',0),own=own,range=[1,LOOK_MOST],waiting=len(p.waits.get(pid,())) if pid else sum(len(x) for x in p.waits.values()),working=len(p.works.get(pid,())) if pid else sum(len(x) for x in p.works.values()))
def look_limit_get(project_id: str=''):
 """Admin (portal): Waiting for you: at most N. With no project: the hub's number for every project (most, 0 for none). With one: its own (own, None when it follows
 the hub, 0 for no limit), what holds there (most), and how many things wait for a person (waiting) and are being worked on (working) now."""
 with connect() as c:
  if project_id: _ll_project(c,project_id)
  return _ll_view(c,project_id or '')
def _ll_project(c,pid):
 if not isinstance(pid,str) or not c.execute('SELECT 1 FROM projects WHERE id=?',(pid,)).fetchone(): raise ValueError('Project not found')
def _ll_set(c,pid,most,by,now):
 if most is not None and (type(most) is not int or not 0<=most<=LOOK_MOST): raise ValueError(f'most is 1 to {LOOK_MOST}, 0 for no limit'+(', or none to follow the hub' if pid else ''))
 if pid: _ll_project(c,pid)
 was=_ll_limits(c).get(pid)
 if most is None or not pid and not most: c.execute('DELETE FROM look_limits WHERE project=?',(pid,)); most=None if pid else 0
 else: c.execute('INSERT INTO look_limits(project,most,updated,by) VALUES(?,?,?,?) ON CONFLICT(project) DO UPDATE SET most=excluded.most,updated=excluded.updated,by=excluded.by',(pid,most,now,_cut(by,120)))
 if pid and most!=was:
  from hubstore.automation_control import _event
  _event(c,pid,'Waiting for you: '+('follows the hub' if most is None else 'no limit here' if not most else f'at most {most}'),by,now)
def look_limit_set(most: int | None=None,project_id: str='',_actor=None):
 """Admin (portal): how many things may wait for a person before agents start nothing new. most: 1 to 50, 0 for no limit; for a project, none follows the hub's
 number. Holds from the next look; nothing that is out is stopped."""
 from hubstore.admins import admin_name
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _ll_set(c,project_id or '',most,admin_name(_actor) if _actor else 'You (portal)',time.time()); out=_ll_view(c,project_id or '')
 _bd.BOARD_WAKE.set(); return out
def _ll_open(w): return place_task(w['id']) if w['kind'] in ('task','circle') else '#decision/plan:'+w['id'] if w['kind']=='plan' else f"#decision/{w['kind']}:{w['id']}"
def look_waiting(project_id: str=''):
 """Admin (portal): what waits for a person in a project ('' for work without a project), as the limit counts it, oldest first: [{kind, id, title, at, open}]."""
 with connect() as c:
  if project_id: _ll_project(c,project_id)
  got=sorted(look_waits(c,only={project_id or ''}),key=lambda w:w['at'] or 0)
 return dict(project=project_id or '',items=[dict(w,title=_cut(w['title'],200),open=_ll_open(w)) for w in got[:LOOK_LISTED]],total=len(got))
def board_task_go(id: str,_actor=None):
 """Admin (portal), Send it now: this task (or every task of this item) in To do no longer waits for a place (Waiting for you: at most N) or for room in a plan (When
 there is room). What else decides when work goes out still holds: prerequisites, pauses, times, the project's policy, spending, a free agent."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_bd._row(c,id)
  if r['status']!='todo' and not (r['kind']=='product' and r['status']=='underway'): raise ValueError('Only work that still waits in To do can be sent now')
  if not c.execute('SELECT 1 FROM board_go WHERE task=?',(id,)).fetchone():
   c.execute('INSERT INTO board_go(task,at,by) VALUES(?,?,?)',(id,now,'web')); _bd._event(c,id,'Send it now: set by you',now)
  if LOOK_NOTE.match(r['note'] or '') or (r['note'] or '').startswith('Waits for room'): _bd._set(c,id,now,note='')
  out=_bd._view(c,_bd._row(c,id),True)
 _bd.BOARD_WAKE.set(); return out

# ---- a maintainer's own page ---------------------------------------------------------------------------------------------------------------------------------
def _ll_me(c,key,project_id=''):
 """The person behind a team sign-in and the projects they maintain."""
 from hubstore.lookups import _multi_user
 from hubstore.users import _effective, _person
 who=_person(c,key) if key and key!='web' else None
 if who is None or who['disabled'] or not _multi_user(c): raise Forbidden('This page is for people signed in with team sign-in')
 if project_id:
  role=_effective(c,who,project_id) if isinstance(project_id,str) else ''
  if not role: raise ValueError('Project not found')
  if role!='maintainer': raise Forbidden(f"{who['name']} is not a maintainer of this project, so cannot change this here")
 return who,[dict(id=r['id'],name=r['name']) for r in c.execute('SELECT id,name FROM projects WHERE id NOT IN (SELECT project FROM project_flags) ORDER BY lower(name),id').fetchall() if _effective(c,who,r['id'])=='maintainer']
def me_look_limit_of(key,project_id=''):
 with connect() as c:
  _,rows=_ll_me(c,key,project_id); pid=project_id or (rows[0]['id'] if rows else '')
  return dict(projects=rows,**(_ll_view(c,pid) if pid else dict(project='')))
def me_look_limit_set_of(key,project_id,most=None):
 if not project_id: raise ValueError('Name the project')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); who,_=_ll_me(c,key,project_id); _ll_set(c,project_id,most,who['name'],time.time())
 _bd.BOARD_WAKE.set(); return me_look_limit_of(key,project_id)
