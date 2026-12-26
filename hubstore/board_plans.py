"""Look at the plan first (hub 1.264.0, docs/agent-board.md section 6): the leader's list of tasks for an item waits for a person, who corrects it before any of it
reaches the board.

Where it stands: hubstore/board.py _broken_down reads the leader's answer and asks plan_waits(); when the plan is to be looked at, it is kept here and the item goes to
Needs you with the note "Plan ready: 5 tasks". Whether a plan waits is worked out and never stored: the item is in Needs you, no task was made of it, and a plan is
kept. So everything else a person can do with such an item (Reply, Back to To do, Add as one task, Cancel) works as it always did, a restart of the hub changes
nothing, and a hub put back to an older version shows an ordinary item in Needs you. No agent can take any of it: nothing of a plan is a board task before Start.

When one waits: the board's setting (never as shipped, big: more than so many tasks, always) or the tick in the Add box for one item. Not for planning drafts,
profile choices and repeating jobs, and not for work that waited for a yes of its own and got it (from outside, from Git work, another person's, from a tracker):
one yes, not two. A plan that was asked for again always waits, whatever the setting says by then.

The plan: {tasks: [{id, title, detail, size, priority, depends: [ids], group, folders, dropped, note, by}], note, moved, answer}. Ids (p1, p2 ...) are the plan's own, so
an edit names a task whatever its place. A dropped task stays in the list (Undo is putting it back) and hands down what it waited for. answer: the leader's tools and
environment, used at Start as they would have been without a look. Every change names the version it was made on, so two screens never write over each other.

Owners only, in the portal: no operation of a key, of a person's own page or of the admin API. Start goes through the very function that puts a plan on the board
without a look (board._land), in the transaction that closes the plan, so pressing twice makes nothing twice. Rows go with the item, the project, and 90 days after
the item ended. New tables only; plain SQL."""
import json, secrets, time
from hubstore import board as _bd
from hubstore.approvals import _gone, approvals_decider, approvals_source
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.notify_send import notify_event
from hubstore.policy import Forbidden

BP_META='board_plan_look'
BP_MODES=('never','big','always'); BP_MORE=(1,29); BP_DEFAULTS=dict(mode='never',more_than=4)
BP_NOTE=2000; BP_WARN=14*86400; BP_KEEP=90*86400; BP_COST_DAYS=60; BP_COST_FEW=3
BP_CONFLICT='Conflict: this plan was changed or started somewhere else since you opened it. Load it again'
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS board_plans(item TEXT PRIMARY KEY,project TEXT NOT NULL DEFAULT '',plan TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,
  rounds INTEGER NOT NULL DEFAULT 1,since REAL NOT NULL,told INTEGER NOT NULL DEFAULT 0,started REAL,who TEXT NOT NULL DEFAULT '',updated REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS board_plans_open ON board_plans(started,since);
 CREATE TABLE IF NOT EXISTS board_plan_marks(task TEXT PRIMARY KEY,look INTEGER NOT NULL DEFAULT 0,yes INTEGER NOT NULL DEFAULT 0);
 ''')

def _bp_n(n,one): return f"{n} {one if n==1 else one+'s'}"
def _bp_text(v): return _bd._sound(v).replace('\r\n','\n').replace('\r','\n')
# ---- the setting, and what is marked on one item ---------------------------------------------------------------------------------------------------------
def _bp_settings(c):
 r=c.execute('SELECT value FROM meta WHERE key=?',(BP_META,)).fetchone()
 try: got=json.loads(r[0]) if r else {}
 except ValueError: got={}
 got=got if isinstance(got,dict) else {}; out=dict(BP_DEFAULTS)
 if got.get('mode') in BP_MODES: out['mode']=got['mode']
 if type(got.get('more_than')) is int: out['more_than']=min(BP_MORE[1],max(BP_MORE[0],got['more_than']))
 return out
def board_plan_settings():
 """Admin (portal): Look at the plan first. mode: never (as shipped), big (an item of more than more_than tasks) or always; waiting: how many plans wait now."""
 with connect() as c: return dict(_bp_settings(c),choices=list(BP_MODES),range=list(BP_MORE),waiting=len(_bp_open(c)))
def board_plan_settings_set(mode: str | None=None,more_than: int | None=None):
 """Admin (portal), fresh sign-in: when the leader's plan for an item waits for you before its tasks reach the board. A plan that waits now keeps waiting."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); s=_bp_settings(c)
  if mode is not None:
   if mode not in BP_MODES: raise ValueError('mode is never, big or always')
   s['mode']=mode
  if more_than is not None:
   if type(more_than) is not int or not BP_MORE[0]<=more_than<=BP_MORE[1]: raise ValueError(f'more_than is a whole number from {BP_MORE[0]} to {BP_MORE[1]}')
   s['more_than']=more_than
  c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(BP_META,json.dumps(s,sort_keys=True)))
 return board_plan_settings()
def plan_look(c,id,now):
 """The tick in the Add box, in the transaction that adds the item."""
 c.execute('INSERT INTO board_plan_marks(task,look) VALUES(?,1) ON CONFLICT(task) DO UPDATE SET look=1',(id,)); _bd._event(c,id,'You look at its plan first',now)
def plan_said_yes(c,id):
 """Somebody said yes to this very work, so its plan does not ask for a second one."""
 c.execute('INSERT INTO board_plan_marks(task,yes) VALUES(?,1) ON CONFLICT(task) DO UPDATE SET yes=1',(id,))

# ---- a plan arrives (inside the board's own transaction) -------------------------------------------------------------------------------------------------
def _bp_wants(c,p,n,now):
 """Whether this plan of n tasks waits for a person."""
 m=c.execute('SELECT look,yes FROM board_plan_marks WHERE task=?',(p['id'],)).fetchone(); had=c.execute('SELECT started FROM board_plans WHERE item=?',(p['id'],)).fetchone()
 if m and m['look'] or had and had['started'] is None: return True
 if c.execute('SELECT 1 FROM board_repeating WHERE task=?',(p['id'],)).fetchone(): return False
 s=_bp_settings(c)
 if s['mode']=='never' or s['mode']=='big' and n<=s['more_than']: return False
 if m and m['yes']: _bd._event(c,p['id'],'Its plan goes on without a look: somebody said yes to this work already',now); return False
 return True
def plan_waits(c,p,tasks,answer,reply,who,now):
 """board._broken_down, with the tasks it read from the leader's answer: True when the plan is kept for a person instead of going on the board."""
 if not _bp_wants(c,p,len(tasks),now): return False
 keep={k:answer[k] for k in ('tools','environment') if isinstance(answer,dict) and k in answer}
 plan=dict(tasks=[dict(id=f'p{i}',title=x['title'],detail=x['detail'],size=x['size'],priority=x['priority'],depends=[f'p{d}' for d in x['depends']],group=x['group'],folders=x['folders'],
  dropped=False,note='',by='') for i,x in enumerate(tasks,1)],note='',moved=False,answer=keep)
 had=c.execute('SELECT version,rounds FROM board_plans WHERE item=?',(p['id'],)).fetchone(); version=(had['version'] if had else 0)+1; rounds=(had['rounds'] if had else 0)+1
 c.execute('''INSERT INTO board_plans(item,project,plan,version,rounds,since,told,started,who,updated) VALUES(?,?,?,?,?,?,0,NULL,?,?) ON CONFLICT(item) DO UPDATE SET
  project=excluded.project,plan=excluded.plan,version=excluded.version,rounds=excluded.rounds,since=excluded.since,told=0,started=NULL,who=excluded.who,updated=excluded.updated''',
  (p['id'],p['project'] or '',json.dumps(plan,ensure_ascii=False),version,rounds,now,_cut(who,120),now))
 words=f"Plan ready: {_bp_n(len(tasks),'task')}"
 _bd._set(c,p['id'],now,status='needs_you',stage='',handoff='',tries=0,avoid='[]',note=words+'. Look at it, then start it',result=_cut(reply,_bd.RESULT_MAX),fix='')
 _bd._event(c,p['id'],f"Needs you: {words} from {who}. Nothing goes on the board before you start it",now)   # one such line for each plan: an event rule goes by it, so a correction starts nothing
 notify_event('approvals','Plan ready: '+_cut(p['title'],80),f"{_bp_n(len(tasks),'task')}. Nothing goes to agents before you start it.",open=f"#decision/{_bp_ref(p['id'],version)}")
 return True

# ---- reading one -----------------------------------------------------------------------------------------------------------------------------------------
def _bp_ref(item,version): return f'plan:{item}.{version}'
_BP_OPEN="SELECT b.*,t.title,t.detail AS words,t.note,t.priority,t.created_by,t.status FROM board_plans b JOIN board_tasks t ON t.id=b.item WHERE b.started IS NULL AND t.kind='product' AND t.status='needs_you' AND t.handoff='' AND NOT EXISTS (SELECT 1 FROM board_tasks k WHERE k.product=t.id)"
def _bp_open(c): return c.execute(_BP_OPEN+' ORDER BY b.since').fetchall()
def _bp_row(c,id,version=None):
 r=c.execute(_BP_OPEN+' AND b.item=?',(id if isinstance(id,str) else '',)).fetchone()
 if not r:
  x=c.execute('SELECT b.started,t.status FROM board_plans b JOIN board_tasks t ON t.id=b.item WHERE b.item=?',(id if isinstance(id,str) else '',)).fetchone()
  raise ValueError('This plan was started already: its tasks are on the board' if x and x['started'] else 'The leader is making a new plan now' if x and x['status'] in ('todo','underway') else 'No plan waits for you there')
 if version is not None and (type(version) is not int or version!=r['version']): raise ValueError(BP_CONFLICT)
 return r
def plan_view(c,t):
 """For a board card: {tasks, version, at} when the item's plan waits, else None."""
 if t['kind']!='product' or t['status']!='needs_you' or t['handoff']: return None
 r=c.execute(_BP_OPEN+' AND b.item=?',(t['id'],)).fetchone()
 return dict(tasks=sum(1 for x in json.loads(r['plan'])['tasks'] if not x['dropped']),version=r['version'],at=r['since']) if r else None
def _bp_cost(c,project,now):
 """{size: about how many US dollars such a task used here lately, all its runs together}, only where at least BP_COST_FEW finished ones were reported in full."""
 out={}
 try:
  rows=c.execute('''SELECT t.size AS size,a.task AS task,sum(a.cost) AS cost,sum(CASE WHEN a.cost IS NULL OR a.unpriced>0 THEN 1 ELSE 0 END) AS unknown FROM cl_attempts a JOIN board_tasks t ON t.id=a.task
   WHERE a.project=? AND t.kind='task' AND t.status='done' AND t.finished>? GROUP BY t.size,a.task''',(project or '',now-BP_COST_DAYS*86400)).fetchall()
 except Exception: return out
 for size in _bd.SIZES:
  got=sorted(r['cost'] for r in rows if r['size']==size and not r['unknown'] and r['cost'] is not None)
  if len(got)>=BP_COST_FEW: out[size]=round(got[len(got)//2],2)
 return out
def _bp_who(c,project,now):
 """{size: who the board would give such a task to now, or why nobody}: its own choice, for a task that stands in no table."""
 out={}
 try:
  s=_bd._settings(c); receivers,o=_bd._receivers(c,now); levels=_bd._levels(c,now); entries=_bd._entries(c); more=dict(ranks=_bd._ranks(c),uptimes=_bd._uptimes(c,now))
  for size in _bd.SIZES:
   t=dict(id='would',kind='task',project=project or '',product='',title='',detail='',size=size,priority=2,status='todo',depends='[]',assignee='',reviewer='',handoff='',stage='',avoid='[]',note='',fix='',needs_yes=0,created_by='web',created=now,updated=now)
   e,_=_bd._pick(c,t,'strong' if size=='big' else 'worker',entries,receivers,o,levels,{},s,now,tload={},**more)
   if e: out[size]=e.get('label') or _bd._target_label(c,e['target'])+(' · '+e['agent'] if e['agent'] else '')
 except Exception: pass
 return out
def _bp_view(c,r,now):
 plan=json.loads(r['plan']); p=c.execute('SELECT name FROM projects WHERE id=?',(r['project'],)).fetchone() if r['project'] else None
 return dict(id=r['item'],ref=_bp_ref(r['item'],r['version']),title=r['title'],detail=r['words'],project=r['project'],project_name=p[0] if p else '',version=r['version'],rounds=r['rounds'],since=r['since'],
  who=r['who'],tasks=[{k:x[k] for k in ('id','title','detail','size','priority','depends','group','dropped','note','by')}|dict(folders=[f.get('path') for f in x['folders'] if isinstance(f,dict)]) for x in plan['tasks']],
  note=plan['note'],moved=plan['moved'],said='' if r['note'].startswith('Plan ready') else r['note'],would=_bp_who(c,r['project'],now),cost=_bp_cost(c,r['project'],now),max_tasks=_bd.MAX_BREAKDOWN)
def board_plan_get(id: str):
 """Admin (portal): the plan of an item that waits for you: its tasks in their order, each with what it waits for (ids of this plan), your notes, who the board would
 give a small and a big task to now (would) and about what one used here lately (cost, US dollars, only where enough is known)."""
 with connect() as c: return _bp_view(c,_bp_row(c,id),time.time())

# ---- changing one ----------------------------------------------------------------------------------------------------------------------------------------
def _bp_circle(tasks):
 """The titles of two tasks that wait for each other, a group counting as one and dropped ones for what they hand down, or None."""
 alive={x['id']:x for x in tasks if not x['dropped']}; waits=_bp_waits(tasks); mates={}
 for x in alive.values():
  if x['group']: mates.setdefault(x['group'],[]).append(x['id'])
 same=lambda a,b: bool(alive[a]['group']) and alive[a]['group']==alive[b]['group']
 for a in alive:
  for first in waits[a]:
   seen=set(); todo=[first]; inside=same(a,first)
   while todo:
    x=todo.pop()
    if x==a: return alive[a]['title'],alive[first]['title']
    if x in seen: continue
    seen.add(x); todo+=waits[x]+([] if inside or not alive[x]['group'] else mates[alive[x]['group']])
 return None
def _bp_waits(tasks):
 """{id of a task that stays: the ids it waits for}, with a dropped one replaced by what that waited for."""
 by={x['id']:x for x in tasks}
 def real(ids,seen):
  out=[]
  for d in ids:
   if d in seen or d not in by: continue
   out+=real(by[d]['depends'],seen|{d}) if by[d]['dropped'] else [d]
  return out
 return {x['id']:[d for d in dict.fromkeys(real(x['depends'],frozenset())) if d!=x['id']] for x in tasks if not x['dropped']}
def _bp_clean(plan,tasks,note,moved):
 """The person's plan, checked: ids of the plan or new ones, and nothing of a leader's that a page may not change (folders, tools)."""
 if not isinstance(tasks,list) or not 1<=len(tasks)<=_bd.MAX_BREAKDOWN*2: raise ValueError('tasks is the list of the plan\'s tasks')
 old={x['id']:x for x in plan['tasks']}; out=[]; ids=set()
 for i,x in enumerate(tasks,1):
  if not isinstance(x,dict) or not isinstance(x.get('id'),str) or not 1<=len(x['id'])<=12 or not x['id'].isalnum() or x['id'] in ids: raise ValueError(f'Task {i} has no id of its own')
  ids.add(x['id']); was=old.get(x['id'])
  title,detail,note_=x.get('title'),x.get('detail') or '',x.get('note') or ''
  if not all(isinstance(v,str) for v in (title,detail,note_)): raise ValueError(f'Task {i}: title, detail and note are text')
  title=' '.join(_bp_text(title).split()); detail=_bp_text(detail).strip(); note_=_bp_text(note_).strip()
  if not title: raise ValueError(f'Task {i} needs a title')
  if len(title)>_bd.TITLE_MAX or len(detail)>_bd.DETAIL_MAX or len(note_)>BP_NOTE: raise ValueError(f'Task {i} is too long: up to {_bd.TITLE_MAX} characters for its title, {_bd.DETAIL_MAX} for its words and {BP_NOTE} for a note')
  deps=x.get('depends') or []
  if x.get('size') not in _bd.SIZES or x.get('priority') not in (1,2,3) or type(x.get('dropped',False)) is not bool or not isinstance(deps,list) or not all(isinstance(d,str) for d in deps): raise ValueError(f'Task {i}: size is small or big, priority 1 to 3, depends a list of ids')
  by='you' if was is None or was['by'] or (title,detail,x['size'])!=(was['title'],was['detail'],was['size']) else ''
  # joined: the ids of the plan's own tasks that were joined into this one, so what they needed outside their folder comes along
  from_=[old[j] for j in (x.get('joined') or []) if isinstance(j,str) and j in old] if isinstance(x.get('joined') or [],list) else []
  group=x.get('group') or ''
  if not isinstance(group,str): raise ValueError(f'Task {i}: group is a name')
  out.append(dict(id=x['id'],title=title,detail=detail,size=x['size'],priority=x['priority'],depends=list(dict.fromkeys(deps)),group=' '.join(_bp_text(group).split())[:_bd.GROUP_MAX],folders=[f for w in ([was] if was else [])+from_ for f in w['folders']][:20],
   dropped=bool(x.get('dropped')),note=note_,by=by))
 for i,x in enumerate(out,1):
  x['depends']=[d for d in x['depends'] if d in ids]
  if x['id'] in x['depends']: raise ValueError(f'Task {i} cannot wait for itself')
 if sum(1 for x in out if not x['dropped'])>_bd.MAX_BREAKDOWN: raise ValueError(f'A plan has at most {_bd.MAX_BREAKDOWN} tasks')
 if two:=_bp_circle(out): raise ValueError(f'"{_cut(two[0],80)}" and "{_cut(two[1],80)}" would wait for each other, so neither could start')
 if not isinstance(note,str) or len(note)>BP_NOTE*2: raise ValueError(f'note is up to {BP_NOTE*2} characters')
 if type(moved) is not bool: raise ValueError('moved is true or false')
 return dict(plan,tasks=out,note=_bp_text(note).strip(),moved=moved)
def _bp_put(c,r,plan,now):
 c.execute('UPDATE board_plans SET plan=?,version=version+1,updated=? WHERE item=?',(json.dumps(plan,ensure_ascii=False),now,r['item']))
 n=sum(1 for x in plan['tasks'] if not x['dropped']); c.execute('UPDATE board_tasks SET note=?,updated=? WHERE id=?',(f"Plan ready: {_bp_n(n,'task')}. Look at it, then start it",now,r['item']))
def board_plan_save(id: str,version: int,tasks: list,note: str='',moved: bool=False):
 """Admin (portal): keep your changes to a plan that waits: the whole list as it is to be, in its order, each {id, title, detail, size, priority, depends, group, dropped,
 note}; a new task brings an id of its own, one made of two names them in joined. note: on the whole plan. moved: you changed the order, so it counts before the
 leader's priorities. version: the one you read; a newer one is a conflict and nothing is saved. Tasks that would wait for each other are refused."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_bp_row(c,id,version); _bp_put(c,r,_bp_clean(json.loads(r['plan']),tasks,note,moved),now)
  return _bp_view(c,_bp_row(c,id),now)

# ---- what a person does with it --------------------------------------------------------------------------------------------------------------------------
def _bp_said(plan):
 """How the plan differs from the leader's, for the history: '' when it does not."""
 t=plan['tasks']; bits=[(sum(1 for x in t if x['dropped']),'dropped'),(sum(1 for x in t if x['by'] and not x['dropped']),'changed or added')]
 return ', '.join(f'{n} {w}' for n,w in bits if n)+(', in another order' if plan['moved'] else '')
def _bp_start(c,r,by,now):
 p=c.execute('SELECT * FROM board_tasks WHERE id=?',(r['item'],)).fetchone(); plan=json.loads(r['plan']); waits=_bp_waits(plan['tasks']); alive=[x for x in plan['tasks'] if not x['dropped']]
 if not alive: raise ValueError('Every task of this plan is dropped. Put one back, or cancel the item')
 if r['project'] and not c.execute('SELECT 1 FROM projects WHERE id=?',(r['project'],)).fetchone(): raise ValueError('Its project is gone: cancel the item')
 if two:=_bp_circle(plan['tasks']): raise ValueError(f'"{_cut(two[0],80)}" and "{_cut(two[1],80)}" wait for each other: change one of them first')
 if c.execute('UPDATE board_plans SET started=?,updated=? WHERE item=? AND started IS NULL AND version=?',(now,now,r['item'],r['version'])).rowcount!=1: raise ValueError(BP_CONFLICT)
 at={x['id']:i for i,x in enumerate(alive,1)}; prio=[x['priority'] for x in alive]
 if plan['moved']: prio=[min(prio[i:]) for i in range(len(prio))]   # what stands before a task goes at least as early as that task
 tasks=[dict(title=x['title'],detail=x['detail'],size=x['size'],priority=prio[i],depends=[at[d] for d in waits[x['id']]],folders=x['folders'],group=x['group'],loops=[],yours=x['by']=='you') for i,x in enumerate(alive)]
 said=_bp_said(plan); _bd._event(c,p['id'],by+' started the plan'+(f' ({said.strip(", ")})' if said else ''),now)
 _bd._land(c,p,tasks,plan['answer'],p['result'],now)
 return len(tasks)
def _bp_started(id,n):
 _bd.BOARD_WAKE.set(); return dict(id=id,started=True,tasks=n)
def board_plan_start(id: str,version: int):
 """Admin (portal): put the plan on the board as you see it (version). Its tasks go out as if you had added them: the project's policy, caps, pauses and approvals hold
 for each. A second press finds it started."""
 now=time.time()
 with connect() as c: c.execute('BEGIN IMMEDIATE'); n=_bp_start(c,_bp_row(c,id,version),'You',now)
 return _bp_started(id,n)
def _bp_message(plan):
 at={x['id']:i for i,x in enumerate(plan['tasks'],1)}; out=['I looked at your plan and want a new one.']
 for x in plan['tasks']:
  if x['dropped']: out.append(f"- Leave out task {at[x['id']]} ({_cut(x['title'],120)})."+(' '+x['note'] if x['note'] else ''))
  elif x['note']: out.append(f"- On task {at[x['id']]} ({_cut(x['title'],120)}): {x['note']}")
 if plan['note']: out+=['','On the whole plan: '+plan['note']]
 return '\n'.join(out)
def board_plan_again(id: str,version: int):
 """Admin (portal): ask the leader for a new plan. It gets your plan as it stands with your notes on it. That is one more planning run (rounds says how many there were);
 the plan it makes waits for you as this one did, and until it comes, or when it fails, this one is kept."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_bp_row(c,id,version); plan=json.loads(r['plan'])
  if not plan['note'] and not any(x['note'] or x['dropped'] or x['by'] for x in plan['tasks']) and not plan['moved']: raise ValueError('Write a note on the plan or on one of its tasks first, so the leader knows what to change')
  at={x['id']:i for i,x in enumerate(plan['tasks'],1)}
  mine=dict(tasks=[dict(title=x['title'],detail=x['detail'],size=x['size'],priority=x['priority'],depends=[at[d] for d in x['depends'] if d in at],group=x['group']) for x in plan['tasks']])
  p=c.execute('SELECT * FROM board_tasks WHERE id=?',(id,)).fetchone(); _bd._set(c,id,now,result=_cut(json.dumps(mine,ensure_ascii=False),_bd.RESULT_MAX),note='')
  _bd._reply_now(c,dict(p,result='x',review='',note=''),_cut(_bp_message(plan),_bd.RESULT_MAX),now)
  _bd._event(c,id,'You asked for a new plan',now)
 _bd.BOARD_WAKE.set(); return dict(id=id,asked=True,rounds=r['rounds'])

# ---- the approvals inbox (kind plan) ---------------------------------------------------------------------------------------------------------------------
def _bp_items():
 with connect() as c:
  out=[]
  for r in _bp_open(c):
   tasks=[x for x in json.loads(r['plan'])['tasks'] if not x['dropped']]; p=c.execute('SELECT name FROM projects WHERE id=?',(r['project'],)).fetchone() if r['project'] else None
   out.append(dict(id=_bp_ref(r['item'],r['version']),kind='plan',project=r['project'],project_name=p[0] if p else 'No project',what=_cut(f"Plan ready: {r['title']}, {_bp_n(len(tasks),'task')}",300),
    asked_by=r['who'] or 'The leader',at=r['since'],board_id=r['item'],tasks=len(tasks),titles=[_cut(x['title'],120) for x in tasks[:8]],decide=['approve','decline']))
  return out
def _bp_decide(ref,decision,by,actor):
 item,_,version=ref.rpartition('.')
 if actor and actor.get('role')!='owner': raise Forbidden('Only an owner starts or cancels board work')
 it=next((i for i in _bp_items() if i['board_id']==item),None)
 if not it: raise _gone()
 if it['id']!='plan:'+ref: raise ValueError('Conflict: the plan is not what you were shown any more. Open it, look, then start it')
 if decision=='approved':
  now=time.time()
  with connect() as c: c.execute('BEGIN IMMEDIATE'); n=_bp_start(c,_bp_row(c,item,int(version)),by,now)
  _bp_started(item,n); return dict(it,done=dict(state='started',result=_bp_n(n,'task')+' on the board'))
 _bd.board_task_set(item,status='cancelled'); return dict(it,done=dict(state='cancelled'))
approvals_source('plan',_bp_items); approvals_decider('plan',_bp_decide)

# ---- reminders and tidying -------------------------------------------------------------------------------------------------------------------------------
def plan_tick(now=None):
 """Background: one reminder for a plan that waited BP_WARN seconds, and nothing by itself. Rows of items that are gone, or ended BP_KEEP ago, go."""
 now=now or time.time()
 with connect() as c:
  late=[r for r in _bp_open(c) if not r['told'] and r['since']<now-BP_WARN]
  old=c.execute("SELECT b.item FROM board_plans b LEFT JOIN board_tasks t ON t.id=b.item WHERE t.id IS NULL OR (t.status IN ('done','cancelled') AND coalesce(t.finished,t.updated)<?) LIMIT 200",(now-BP_KEEP,)).fetchall()
  marks=c.execute('SELECT m.task FROM board_plan_marks m LEFT JOIN board_tasks t ON t.id=m.task WHERE t.id IS NULL LIMIT 200').fetchall()
  if not late and not old and not marks: return 0
  c.execute('BEGIN IMMEDIATE')
  for r in late:
   if c.execute('UPDATE board_plans SET told=1 WHERE item=? AND told=0 AND started IS NULL',(r['item'],)).rowcount: notify_event('approvals','A plan still waits: '+_cut(r['title'],80),'It has waited for two weeks. Nothing happens until you start it or cancel it.',open='#decision/'+_bp_ref(r['item'],r['version']))
  for r in old: c.execute('DELETE FROM board_plans WHERE item=?',(r[0],))
  for r in marks: c.execute('DELETE FROM board_plan_marks WHERE task=?',(r[0],))
 return len(late)
