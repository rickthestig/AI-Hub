"""A fair queue for board work (hub 1.178.0; P1 QUEUE of the ranked proposals, docs/orchestration-roadmap.md; docs/fair-queue.md).

The board used to try waiting tasks by priority and age alone, so one project's long backlog, or a pile of maintenance runs, could fill
every slot. With the fair queue on (the default):

- Work a person asked for (interactive) is tried before maintenance (runs of a repeating job such as a README refresh or a dependency scan,
  and repair asks), and projects take turns: each project's next task comes after one from every other waiting project, counting what each
  already has running.
- Some board slots are kept for interactive work (reserve, default 1 of the board's parallel slots), and maintenance holds at most a share of
  them (default half), so a large maintenance backlog cannot starve an interactive task.
- A place you give a task by hand on the board goes before all of this (hub 1.239.0, hubstore/board_places.py).
- A task that has waited longer than the aging time (default 24 hours) goes first whatever its priority, project or kind, so an old
  low-priority job eventually runs.

queue_explain says, for one waiting task, its place, the resource that limits it (board slots, the reserved room, a computer's capacity, busy
agents, spending or request caps, a pause), an estimated wait, and how one more eligible computer would change that wait. It plugs into the
board through board.ORDER_HOOKS and board.PLAN_HOLDS. New tables only; plain SQL."""
import json, math, re, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore import board as _board

DEFAULTS=dict(on=True,reserve_interactive=1,maintenance_share=0.5,aging_hours=24)
AVG_DEFAULT=15*60
REPAIR_TITLE=re.compile(r'^Repair: ')

with connect() as c:
 c.executescript('CREATE TABLE IF NOT EXISTS fq_settings(id INTEGER PRIMARY KEY CHECK(id=1),value TEXT NOT NULL,updated REAL NOT NULL);')

def _conf(c):
 r=c.execute('SELECT value FROM fq_settings WHERE id=1').fetchone()
 try: saved=json.loads(r[0]) if r else {}
 except ValueError: saved={}
 out=dict(DEFAULTS); out.update({k:v for k,v in saved.items() if k in DEFAULTS})
 return out
def _maint_ids(c):
 sql,args=_board._runs(True)
 return {r[0] for r in c.execute(f"SELECT id FROM board_tasks WHERE status IN ('todo','underway','review','needs_you') AND {sql}",args)}   # 1.275.0: open ones, since the queue is about nothing else
def _kind(t,maint):
 return 'maintenance' if t['id'] in maint or REPAIR_TITLE.match(t['title'] or '') else 'interactive'
def _running(c):
 """Running board work: by project and by kind."""
 maint=_maint_ids(c); per={}; kinds=dict(interactive=0,maintenance=0)
 for r in c.execute("SELECT id,project,title FROM board_tasks WHERE kind='task' AND status IN ('underway','review') AND handoff<>''"):
  per[r['project'] or '']=per.get(r['project'] or '',0)+1; kinds[_kind(r,maint)]+=1
 return per,kinds,maint

def _order(c,rows,now):
 """board.ORDER_HOOKS: aged first (oldest first), then interactive before maintenance, then by priority, then projects in turns."""
 conf=_conf(c)
 if not conf['on'] or not rows: return rows
 per,_k,maint=_running(c); aging=conf['aging_hours']*3600; seen={}; keyed=[]
 for t in sorted(rows,key=lambda r:(r['priority'],r['created'])):
  waited=now-(t['created'] or now); aged=aging>0 and waited>=aging
  p=t['project'] or ''; turn=per.get(p,0)+seen.get(p,0); seen[p]=seen.get(p,0)+1
  keyed.append(((0,-waited) if aged else (1,0),0 if _kind(t,maint)=='interactive' else 1,t['priority'],turn,t['created'],t))
 keyed.sort(key=lambda k:k[:5])
 return [k[5] for k in keyed]
_PASS=dict(now=None,maint=0)   # maintenance let through in the board's current planning pass (its tasks are not underway until it sends them)
def _hold(c,t,busy,s,now):
 """board.PLAN_HOLDS: maintenance holds at most the slots not kept for work a person asked for, and at most its share."""
 conf=_conf(c)
 if not conf['on'] or t['status']=='review': return ''
 per,kinds,maint=_running(c)
 if _kind(t,maint)!='maintenance': return ''
 if _PASS['now']!=now: _PASS.update(now=now,maint=0)
 par=s['parallel']; reserve=min(conf['reserve_interactive'],max(0,par-1)); held=kinds['maintenance']+_PASS['maint']
 if held>=par-reserve: return f'Waits: {reserve} of the board\'s {par} slots are kept for work a person asked for'
 share=max(1,math.floor(par*conf['maintenance_share']))
 if held>=share: return f'Waits: maintenance already has {held} of the {share} slots it may hold at once'
 _PASS['maint']+=1
 return ''
_board.ORDER_HOOKS.append(_order); _board.PLAN_HOLDS.append(_hold)

def queue_settings():
 """Admin: the fair queue's settings: on, reserve_interactive (board slots kept for work a person asked for), maintenance_share (the most of
 the slots maintenance may hold, 0.1 to 1), aging_hours (after this long a waiting task goes first; 0 never)."""
 with connect() as c: return _conf(c)
def queue_settings_set(on: bool | None=None,reserve_interactive: int | None=None,maintenance_share: float | None=None,aging_hours: float | None=None):
 """Admin: change the fair queue's settings (see queue_settings). Only what you pass changes."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); cur=_conf(c)
  if on is not None:
   if not isinstance(on,bool): raise ValueError('on is true or false')
   cur['on']=on
  if reserve_interactive is not None:
   if isinstance(reserve_interactive,bool) or not isinstance(reserve_interactive,int) or not 0<=reserve_interactive<=49: raise ValueError('reserve_interactive is 0 to 49 slots')
   cur['reserve_interactive']=reserve_interactive
  if maintenance_share is not None:
   if isinstance(maintenance_share,bool) or not isinstance(maintenance_share,(int,float)) or not 0.1<=maintenance_share<=1: raise ValueError('maintenance_share is 0.1 to 1')
   cur['maintenance_share']=float(maintenance_share)
  if aging_hours is not None:
   if isinstance(aging_hours,bool) or not isinstance(aging_hours,(int,float)) or not 0<=aging_hours<=24*30: raise ValueError('aging_hours is 0 (never) to 720')
   cur['aging_hours']=aging_hours
  c.execute('INSERT INTO fq_settings(id,value,updated) VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET value=excluded.value,updated=excluded.updated',(json.dumps(cur),time.time()))
 return cur

# ---- why it waits ---------------------------------------------------------------------------------------------------------------------------
def _resource(note,status,later=''):
 if later: return 'the time set for it ('+later[0].lower()+later[1:]+')'   # 1.242.0: hubstore/send_later.py
 n=(note or '').lower()
 from hubstore.look_limit import look_held
 if look_held(note)=='look': return 'what waits for you there (Waiting for you: at most N)'   # 1.273.0
 if look_held(note)=='room': return 'room in a plan (When there is room)'   # 1.274.0
 if 'kept for work a person asked for' in n or 'maintenance already has' in n: return 'reserved room for work a person asked for'
 if 'tasks at once' in n: return 'the board\'s slots (Settings, Tasks and board)'
 if re.search(r'cpu|gpu|memory|disk|under load',n): return 'a computer\'s capacity'
 if 'cap' in n or 'spend' in n or 'requests' in n or 'cannot reserve' in n: return 'spending or request caps'
 if 'paused' in n or 'policy' in n or 'time window' in n: return 'a pause or the project\'s automation policy'
 if 'depends' in n: return 'the tasks it depends on'
 if 'busy' in n or 'no agent' in n or 'nobody' in n or 'free agent' in n: return 'agents busy or none listening'
 return 'a free agent' if status=='todo' else 'its review'
def _later(c,t,now):
 """1.242.0: (when, in words) this waiting task may go out, with its group's, or None when it may now."""
 if t['status']!='todo': return None
 group=[m for m in _board._group_members(c,t) if m['id']!=t['id'] and m['status']=='todo' and not m['handoff']] if not t['stage'] else []
 at=[x[0] for m in (t,*group) for x in [_board.send_later.not_before_at(c,m['id'],m['product'],now)] if x]
 return (max(at),_board.send_later.not_before_wait(c,t,now,group)) if at else None
def _avg(c):
 r=c.execute("SELECT avg(finished-sent) FROM (SELECT finished,sent FROM board_tasks WHERE status='done' AND sent IS NOT NULL AND finished IS NOT NULL AND finished>sent ORDER BY finished DESC LIMIT 50)").fetchone()[0]
 return float(r) if r else float(AVG_DEFAULT)
def _hosts(c,t):
 """The computers on the roster that could take the task, and what each lacks now."""
 from hubstore import board_capacity as _cap
 out={}
 for e in _board._entries(c):
  tgt=e.get('target') or ''
  if not tgt or tgt in out or tgt.startswith('any'): continue
  row=c.execute('SELECT label,last_seen FROM tokens WHERE id=?',(tgt,)).fetchone()
  if not row: continue
  online=bool(row['last_seen'] and time.time()-row['last_seen']<600)
  try: fits=_cap.cap_fits(c,t,tgt)
  except Exception: fits=''
  out[tgt]=dict(computer=row['label'],online=online,blocks=('it is offline' if not online else fits) or '')
 return list(out.values())
def _waiting(c,now):
 rows=c.execute("SELECT * FROM board_tasks WHERE kind='task' AND ((status='todo' AND needs_yes=0) OR (status='review' AND handoff='')) ORDER BY priority,created").fetchall()
 for h in _board.ORDER_HOOKS: rows=_board._hooked_order(h,c,rows,now)   # 1.239.0: with the places you gave (hubstore/board_places.py), as the board tries them
 return rows
def queue_explain(task_id: str):
 """Admin: why one board task waits: its place in the queue and kind (interactive or maintenance), how long it waited and whether aging
 lets it go first, the resource that limits it, an estimated wait at the board's pace, and how one more eligible computer changes it."""
 now=time.time()
 with connect() as c:
  t=c.execute('SELECT * FROM board_tasks WHERE id=?',(task_id,)).fetchone()
  if not t: raise ValueError('No such board task')
  s=_board._settings(c); conf=_conf(c); order=_waiting(c,now); ids=[r['id'] for r in order]
  if t['id'] not in ids:
   return dict(id=t['id'],title=t['title'],waiting=False,state=t['status'],note=t['note'] or '')
  per,kinds,maint=_running(c)
  pos=ids.index(t['id'])+1; avg=_avg(c); slots=max(1,s['parallel']); busy=sum(per.values())
  hosts=_hosts(c,t); free=[h for h in hosts if not h['blocks']]
  waves=math.ceil(max(0,pos-max(0,slots-busy))/slots)
  est=round(waves*avg); nb=_later(c,t,now)
  if nb: est=max(est,round(nb[0]-now))
  limiting=_resource(t['note'],t['status'],nb[1] if nb else '')
  if limiting.startswith("a computer") or limiting.startswith('agents'):
   more=round(math.ceil(max(0,pos-max(0,slots-busy)-1)/slots)*avg)
   what_if=f'One more eligible computer that is on and free could take it about {max(0,est-more)//60} minutes sooner'+(' (it could start at once)' if pos==1 else '')
  elif limiting.startswith('the board'):
   what_if='Another computer does not help while the board\'s slots are full: raise how many tasks it runs at once in Settings, Tasks and board, or wait for a running task to finish'
  elif limiting.startswith('reserved'):
   what_if='Another computer does not help: the board keeps slots for work a person asked for; lower the reserve to let maintenance use them'
  else:
   what_if='Another computer does not change this wait'
  aged=conf['aging_hours'] and now-t['created']>=conf['aging_hours']*3600
  placed=bool(c.execute('SELECT 1 FROM board_places WHERE task=?',(t['id'],)).fetchone())
 return dict(id=t['id'],title=t['title'],waiting=True,project=t['project'],kind=_kind(t,maint),position=pos,of=len(ids),placed=placed,
             waited_minutes=round((now-t['created'])/60),aged=bool(aged),limiting=limiting,note=t['note'] or '',
             estimated_minutes=round(est/60),average_task_minutes=round(avg/60),slots=slots,busy=busy,hosts=hosts,eligible_free=len(free),what_if=what_if)
def queue_view():
 """Admin: the board's waiting tasks in the order it will try them (up to 50), each with its kind, project, wait and limiting resource; what
 runs now per project and kind; and the queue's settings."""
 now=time.time()
 with connect() as c:
  order=_waiting(c,now); per,kinds,maint=_running(c); conf=_conf(c); names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}; placed={r[0] for r in c.execute('SELECT task FROM board_places')}
  items=[dict(id=t['id'],title=t['title'],project=names.get(t['project'],t['project'] or ''),kind=_kind(t,maint),priority=t['priority'],placed=t['id'] in placed,
              waited_minutes=round((now-t['created'])/60),aged=bool(conf['aging_hours'] and now-t['created']>=conf['aging_hours']*3600),
              limiting=_resource(t['note'],t['status'],(_later(c,t,now) or ('',''))[1]),note=_cut(t['note'] or '',160)) for t in order[:50]]
  s=_board._settings(c)
 return dict(settings=conf,parallel=s['parallel'],running=dict(by_project={names.get(k,k) or '(no project)':v for k,v in per.items()},by_kind=kinds),
             waiting=items,more=max(0,len(order)-50))
