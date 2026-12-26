"""How hard an agent thinks, by kind of work (hub 1.268.0, client aihub-1.98.0; hubweb/thinking_ops.py, static/js/thinking.js, docs/how-hard-agents-think.md).

An owner says once which kind of work gets little thinking and which much: low, medium, high or highest. As installed nothing is said, and every run
goes as it is set on its computer. The hub keeps only the step. Which option of which agent that is, the computer's client knows
(client/aihubclient/effort.py), and so does what its agent can do at all.

- Which step (think_level): the first of these that says something: the task's own (the highest of its task group), its item's, its roster entry's, the
  rule for its kind of work. 'set' says something too: as set on the computer, on purpose. With "One step higher after a failed try" on, work that a
  review sent back or that failed goes one step up, never higher than highest. Planning and reviews don't.
- It is written down in the transaction that makes the hand-off (think_link) and given to the computer with the claim (think_claim: `effort`), only to a
  client that knows it and an agent that computer said can do it. What really happened comes back (thinking_report). A hand-off without a row ran as set
  on its computer.
- An agent that refuses the option runs once more without it, and is not asked again on that computer until its client says that it can.
- Only the portal sets a step. No key can, no text of an agent does; the leader proposes a size, as before, and the rule goes by the size.
- Not here: a provider's cloud, a leader through its API, quick tasks and talks. They run as before.

New tables only; plain SQL. None names a project: a pick goes with its task or roster entry, and a run's row holds no words of a person."""
import time
from hubstore import board as _bd, route_rules as _rr
from hubstore.agent_catalog import is_cloud
from hubstore.db import connect
from hubstore.formats import _info, _pc

STEPS=('low','medium','high','highest')
SET='set'                          # as set on the computer, said on purpose
THINK_CLIENT=(1,98); THINK_NEEDS='aihub-1.98.0'
THINK_AGENTS=('claude','codex','opencode')
THINK_KEPT=400*86400               # how long a run's row stays
KINDS=dict(planning='Planning: breaking work into tasks',small='Small tasks',big='Big tasks',fix='Fixes: work that was sent back',review='Reviews',
 readme='README refreshes',routine='Routines')
KIND_WORDS=dict(planning='planning',small='small tasks',big='big tasks',fix='fixes',review='reviews',readme='README refreshes',routine='routines')
STATES=('ran','none','own','refused','refused_step')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS thinking_rules(kind TEXT PRIMARY KEY,level TEXT NOT NULL,updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS thinking_picks(what TEXT NOT NULL,id TEXT NOT NULL,level TEXT NOT NULL,at REAL NOT NULL,PRIMARY KEY(what,id));
 CREATE TABLE IF NOT EXISTS thinking_runs(handoff TEXT PRIMARY KEY,task TEXT NOT NULL DEFAULT '',kind TEXT NOT NULL DEFAULT '',level TEXT NOT NULL,why TEXT NOT NULL DEFAULT '',
  state TEXT NOT NULL,used TEXT NOT NULL DEFAULT '',at REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS thinking_runs_task ON thinking_runs(task,at);
 CREATE TABLE IF NOT EXISTS thinking_ready(device TEXT NOT NULL REFERENCES tokens(id) ON DELETE CASCADE,agent TEXT NOT NULL,at REAL NOT NULL,PRIMARY KEY(device,agent));
 ''')

# ---- which step ----
def _rules(c): return {r[0]:r[1] for r in c.execute('SELECT kind,level FROM thinking_rules')}
def _pick(c,what,id):
 r=c.execute('SELECT level FROM thinking_picks WHERE what=? AND id=?',(what,id)).fetchone() if id else None
 return r[0] if r else ''
def _rank(level): return STEPS.index(level)+1 if level in STEPS else 0
def _sent_back(t):
 """Whether this is work sent back with something to fix. Work that only goes on (a folder was allowed, a price limit raised) carries a fix text too."""
 from hubstore.board_folders import FOLDER_CARRY_ON
 from hubstore.cost_stops import COST_GO_ON
 return t['stage']=='fix' and bool(t['fix']) and not t['fix'].startswith((FOLDER_CARRY_ON,COST_GO_ON))
def _kind(t,rules,group=()):
 if t['kind']=='product': return 'planning' if t['status']=='todo' or t['stage']=='breakdown' else 'review'
 role=_rr.role_of(t)
 if role=='review': return 'review'
 if rules.get('fix') and _sent_back(t): return 'fix'
 return 'readme' if role=='documentation' else 'big' if any(x['size']=='big' for x in [t,*group]) else 'small'
def think_level(c,t,entry=''):
 """(step, why, kind) for the next hand-out of task or item t to this roster entry. step '' or 'set': as set on the computer."""
 rules=_rules(c); group=[m for m in _bd._group_members(c,t) if m['id']!=t['id']] if t['kind']=='task' else []; kind=_kind(t,rules,group)
 own=max((_pick(c,'task',x['id']) for x in [t,*group]),key=lambda x:(_rank(x),x==SET))
 level,why=next(((l,w) for l,w in ((own,'you chose it for this '+('item' if t['kind']=='product' else 'task')),(_pick(c,'task',t['product']),'you chose it for its item'),
  (_pick(c,'entry',entry),'you chose it for this agent'),(rules.get(kind,''),'your rule for '+KIND_WORDS[kind])) if l),('',''))
 if level in STEPS[:-1] and rules.get('step_up')=='on' and kind not in ('planning','review') and (_sent_back(t) or c.execute('SELECT 1 FROM board_failures WHERE task=?',(t['id'],)).fetchone()):
  level=STEPS[STEPS.index(level)+1]; why+=', and one step higher after a failed try'
 return level,why,kind
def _on(c): return bool(c.execute('SELECT 1 FROM thinking_rules UNION ALL SELECT 1 FROM thinking_picks LIMIT 1').fetchone())
def _write(task,kind,level,why):
 """What prompt_new runs in the transaction that makes the hand-off."""
 def link(c,id):
  now=time.time(); c.execute('DELETE FROM thinking_runs WHERE at<?',(now-THINK_KEPT,))
  c.execute("INSERT INTO thinking_runs(handoff,task,kind,level,why,state,at) VALUES(?,?,?,?,?,'sent',?)",(id,task,kind,level,why,now))
 return link
def think_link(c,t,e):
 """hubstore/board.py _send: what writes this hand-off's step down, or None when it runs as set on the computer (always, as installed)."""
 if not _on(c) or is_cloud(e.get('agent')): return None
 level,why,kind=think_level(c,t,e.get('id') or '')
 return _write(t['id'],kind,level,why) if level in STEPS else None
def think_routine(prompt,to,agent):
 """A routine's or an automation recipe's run with the step the rule gives routines, or None: then it is sent as before."""
 with connect() as c: level=_rules(c).get('routine','')
 if level not in STEPS: return None
 from hubstore.prompt_handoffs import prompt_new
 return prompt_new('web',prompt,to,agent,link=_write('','routine',level,'your rule for routines'))

# ---- the computer ----
def _client(c,key):
 from hubstore.prompt_handoffs import _client_version
 r=c.execute('SELECT info FROM tokens WHERE id=?',(key,)).fetchone() if key else None
 return _client_version(str(_info(r['info']).get('client') or '')) if r else None
def _new(c,key): v=_client(c,key); return bool(v and v>=THINK_CLIENT)
def think_ready_saved(c,device_id,agents,now):
 """hubstore/agent_catalog.py: which of the agents a computer reports take a step, by its client's own look."""
 c.execute('DELETE FROM thinking_ready WHERE device=?',(device_id,))
 for a in THINK_AGENTS:
  if isinstance(agents.get(a),dict) and agents[a].get('thinks') is True: c.execute('INSERT INTO thinking_ready(device,agent,at) VALUES(?,?,?)',(device_id,a,now))
def think_claim(c,task,device_id,again=False):
 """hubstore/prompt_handoffs.py, when a computer takes a hand-off: `effort`, the step wanted, for a client that knows it and an agent there that can. In
 the project's Docker environment the image's own agents run, which the computer's report says nothing about: its client tries, and says what came of it.
 again: the same take, asked for twice. Any other one starts anew: what a computer before said of its own run is not said of this one."""
 r=c.execute('SELECT level FROM thinking_runs WHERE handoff=?',(task['id'],)).fetchone()
 if not r or task.get('cloud'): return
 agent=task.get('agent') or ''
 state='old' if not _new(c,device_id) else 'told' if task.get('environment') or c.execute('SELECT 1 FROM thinking_ready WHERE device=?'+(' AND agent=?' if agent else ''),(device_id,*([agent] if agent else []))).fetchone() else 'none'
 if state=='told': task['effort']=r['level']
 if again: c.execute("UPDATE thinking_runs SET state=? WHERE handoff=? AND state IN ('sent','told')",(state,task['id']))
 else: c.execute("UPDATE thinking_runs SET state=?,used='' WHERE handoff=?",(state,task['id']))
def thinking_report(device_id,handoff_id: str,agent: str,state: str,used: str='',docker: bool=False):
 """Device: what became of the thinking step a claim named (`effort`), from the AI Hub client that runs the hand-off. state: ran (used: the step it ran at,
 which can be a lower one the model has), none (this agent or model has none), own (the computer's own command for this agent says how hard to think), refused
 (the agent did not take the option and ran once more without it: not offered there until the client says it can again), refused_step (it did not take that step
 for this model). docker: it ran in the project's Docker environment, so it says nothing about the agent on the computer."""
 if state not in STATES: raise ValueError('state is one of: '+', '.join(STATES))
 if state=='ran' and used not in STEPS: raise ValueError('used is one of: '+', '.join(STEPS))
 if agent not in THINK_AGENTS or not isinstance(docker,bool): raise ValueError('agent is one of: '+', '.join(THINK_AGENTS))
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  h=c.execute('SELECT claimed_by FROM prompt_handoffs WHERE id=?',(handoff_id,)).fetchone() if isinstance(handoff_id,str) else None
  if not h or not device_id or h['claimed_by']!=device_id: raise ValueError('That prompt handoff is not yours')
  r=c.execute('SELECT * FROM thinking_runs WHERE handoff=?',(handoff_id,)).fetchone()
  if not r: return dict(saved=False)
  c.execute('UPDATE thinking_runs SET state=?,used=? WHERE handoff=?',(state,used if state=='ran' else '',handoff_id))
  if state=='refused' and not docker: c.execute('DELETE FROM thinking_ready WHERE device=? AND agent=?',(device_id,agent))
  if state in ('refused','refused_step') and r['state']!=state and r['task'] and c.execute('SELECT 1 FROM board_tasks WHERE id=?',(r['task'],)).fetchone():
   _bd._event(c,r['task'],f"{agent} there did not take the thinking step {r['level']}, so it ran once more without it",now)
 return dict(saved=True)

# ---- what a page shows ----
def _shown(r):
 """The step a run really had: 'set' for as set on the computer, 'unknown' when its computer has not said (yet)."""
 if r is None: return SET
 return r['used'] if r['state']=='ran' else 'unknown' if r['state'] in ('sent','told') else SET
def think_of(c,handoffs):
 """{hand-off id: the step it really had}, for the Work Log and the cost ledger. A hand-off that is not in it ran as set on its computer."""
 ids=[h for h in dict.fromkeys(handoffs) if h and h!='api']; out={}
 for k in range(0,len(ids),400): part=ids[k:k+400]; out.update((r['handoff'],_shown(r)) for r in c.execute(f"SELECT * FROM thinking_runs WHERE handoff IN ({','.join('?'*len(part))})",part))
 return out
def think_view(c,t,full=False):
 """hubstore/board.py _view: None when nothing was ever said about this task. now: the run that is out, else its last piece of work; next: what its next one gets."""
 own=_pick(c,'task',t['id']); item=_pick(c,'task',t['product']) if t['product'] else ''
 r=c.execute('SELECT * FROM thinking_runs WHERE handoff=?',(t['handoff'],)).fetchone() if t['handoff'] and t['status'] in ('underway','review') else None
 if r is None and not (t['handoff'] and t['status'] in ('underway','review')) and t['status']!='todo': r=c.execute("SELECT * FROM thinking_runs WHERE task=? AND kind<>'review' ORDER BY at DESC LIMIT 1",(t['id'],)).fetchone()
 nxt=think_level(c,t) if (full or t['status']=='todo') and t['status'] not in ('done','cancelled') and not t['handoff'] and _on(c) else ('','','')
 if not (own or item or r or nxt[0]) and not full: return None
 if nxt[0] and not (own or item) and c.execute("SELECT 1 FROM thinking_picks WHERE what='entry' LIMIT 1").fetchone(): nxt=(nxt[0],nxt[1]+', unless the agent that gets it has its own',nxt[2])
 now=dict(level=r['level'],state=r['state'],used=_shown(r),why=r['why'],kind=r['kind'],at=r['at']) if r else None
 return dict(own=own,item=item,now=now,next=dict(level=nxt[0],why=nxt[1],kind=nxt[2]) if nxt[0] else None)
def _where(c):
 """[{target, label, agent, ok, why}]: for each computer and each of its agents, whether it takes a step now."""
 from hubstore.prompt_handoffs import _target_label
 ready={(r[0],r[1]) for r in c.execute('SELECT device,agent FROM thinking_ready')}; out={}
 for r in c.execute("SELECT m.device,m.agent,m.name,t.fingerprint FROM agent_models m JOIN tokens t ON t.id=m.device WHERE m.unattended=1 AND (t.expires IS NULL OR t.expires>?) ORDER BY m.agent,m.device",(time.time(),)):
  target=_pc(r['fingerprint']) if r['fingerprint'] else r['device']; ok=(r['device'],r['agent']) in ready and _new(c,r['device'])
  why='' if ok else 'this agent has no such setting' if r['agent'] not in THINK_AGENTS else f'needs {THINK_NEEDS} there' if not _new(c,r['device']) else 'its version there has no such setting'
  if ok or (target,r['agent']) not in out: out[target,r['agent']]=dict(target=target,label=_target_label(c,target).replace(' (computer)',''),agent=r['agent'],name=r['name'] or r['agent'],ok=ok,why=why)
 return list(out.values())
def _get(c):
 rules=_rules(c); where=_where(c)
 docker=bool(c.execute("SELECT 1 FROM dev_projects LIMIT 1").fetchone()) and any(_new(c,r[0]) for r in c.execute('SELECT device FROM worker_status'))
 return dict(kinds=[dict(id=k,title=v,level=rules.get(k,'')) for k,v in KINDS.items()],step_up=rules.get('step_up')=='on',steps=list(STEPS),agents=list(THINK_AGENTS),where=where,
  can=docker or any(x['ok'] for x in where),needs=THINK_NEEDS,entries={r[0]:r[1] for r in c.execute("SELECT id,level FROM thinking_picks WHERE what='entry'")})
def thinking_get():
 """Admin, read-only: how hard agents think, by kind of work (Settings, General, Thinking): the step for each kind ('' is as set on the computer, for
 fix as for its size), whether work goes one step higher after a failed try, the steps chosen for roster entries, the agents that have such steps at all (agents), and which agent on which computer can (where)."""
 with connect() as c: return _get(c)

# ---- an owner sets it ----
def _level(level):
 if level not in ('',SET,*STEPS): raise ValueError("Thinking is low, medium, high, highest, set (as set on the computer) or '' (by the rule)")
 return level
def think_put(c,what,id,level,now):
 """Inside the caller's transaction: the step of a task, an item or a roster entry; '' goes back to the rule. Returns whether it changed."""
 level=_level(level); was=_pick(c,what,id)
 if level==was: return False
 c.execute("DELETE FROM thinking_picks WHERE what='task' AND id NOT IN (SELECT id FROM board_tasks)")   # tasks that went with their project
 if not level: c.execute('DELETE FROM thinking_picks WHERE what=? AND id=?',(what,id))
 else: c.execute('INSERT INTO thinking_picks(what,id,level,at) VALUES(?,?,?,?) ON CONFLICT(what,id) DO UPDATE SET level=excluded.level,at=excluded.at',(what,id,level,now))
 if what=='task': _bd._event(c,id,'Thinking: '+('by the rule for its kind of work' if not level else 'as set on the computer' if level==SET else level)+': set by you',now)
 return True
def thinking_rules_set(levels: dict | None=None,step_up: bool | None=None):
 """Admin (portal): how hard agents think, by kind of work. levels: {planning, small, big, fix, review, readme, routine: low, medium, high, highest, or '' for as set
 on the computer}; kinds left out keep theirs. fix: '' follows the size of the task, set is as set on the computer. step_up: work that was sent back or failed goes
 one step higher. Holds from the next hand-out; what is out now goes on as it is."""
 levels=levels or {}
 if not isinstance(levels,dict) or set(levels)-set(KINDS): raise ValueError('levels are '+', '.join(KINDS))
 if step_up is not None and not isinstance(step_up,bool): raise ValueError('step_up is true or false')
 rows={k:'' if _level(v)==SET and k!='fix' else v for k,v in levels.items()}
 if step_up is not None: rows['step_up']='on' if step_up else ''
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  for k,v in rows.items():
   if v: c.execute('INSERT INTO thinking_rules(kind,level,updated) VALUES(?,?,?) ON CONFLICT(kind) DO UPDATE SET level=excluded.level,updated=excluded.updated',(k,v,now))
   else: c.execute('DELETE FROM thinking_rules WHERE kind=?',(k,))
  return _get(c)
def thinking_task_set(task: str,level: str=''):
 """Admin (portal): how hard agents think on this board task or item, its reviews and (for an item) all its tasks and its planning included: low, medium, high, highest,
 set (as set on the computer) or '' (by the rule). Holds from its next hand-out; the run that is out now goes on as it is."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); t=_bd._row(c,task)
  if t['status'] in ('done','cancelled'): raise ValueError('That is already finished')
  think_put(c,'task',task,level,time.time()); return think_view(c,_bd._row(c,task),True)
def think_forget(c,what,id): c.execute('DELETE FROM thinking_picks WHERE what=? AND id=?',(what,id))

# ---- what each step cost, and whether the work passed ----
def think_first_look(c,tasks):
 """{task id: whether its work passed at the first look, None while it is not finished}: done without a fix and without a failed try."""
 from hubstore.work_log import wl_kind
 ids=list(dict.fromkeys(tasks)); out={}
 for k in range(0,len(ids),400):
  part=ids[k:k+400]; marks=','.join('?'*len(part)); bad={r['task'] for r in c.execute(f'SELECT task,text FROM board_events WHERE task IN ({marks})',part) if 'FIX' in r['text'] or wl_kind(r['text'])=='failure'}
  out.update((r['id'],r['id'] not in bad if r['status']=='done' else None) for r in c.execute(f'SELECT id,status FROM board_tasks WHERE id IN ({marks})',part))
 return out
def think_ledger(c,rows):
 """hubstore/cost_ledger.py: its attempts of a month by the step they had. cost is what was reported for `known` of the attempts; the rest is not known, and None
 when nothing is. first: of `looked` tasks whose first piece of work had this step, how many passed at the first look. A task counts in the month of that
 first piece: a fix that came in a later month says nothing of the step the work was done at."""
 if not any(r['handoff'] not in ('','api') for r in rows): return []
 steps=think_of(c,[r['handoff'] for r in rows]); out={}; first={}
 for r in sorted(rows,key=lambda r:r['id']):
  if r['handoff'] in ('','api'): continue   # a leader through its API: no computer, no step
  key=steps.get(r['handoff'],SET); g=out.setdefault(key,dict(key=key,attempts=0,known=0,cost=0.0,looked=0,first=0)); g['attempts']+=1
  if r['cost'] is not None and not r['unpriced']: g['known']+=1; g['cost']+=r['cost']
  if r['stage'] in ('','work','fix'): first.setdefault(r['task'],(r['id'],key))
 began={}; ids=list(first)
 for k in range(0,len(ids),400):
  part=ids[k:k+400]; began.update((r[0],r[1]) for r in c.execute(f"SELECT task,min(id) FROM cl_attempts WHERE task IN ({','.join('?'*len(part))}) AND stage IN ('','work','fix') AND handoff NOT IN ('','api') GROUP BY task",part))
 first={t:key for t,(id,key) in first.items() if began.get(t)==id}
 for task,ok in think_first_look(c,first).items():
  if ok is not None: out[first[task]]['looked']+=1; out[first[task]]['first']+=ok
 order=[SET,*STEPS,'unknown']
 return sorted((dict(g,cost=round(g['cost'],6) if g['known'] else None) for g in out.values()),key=lambda g:order.index(g['key']))
