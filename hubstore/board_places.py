"""Your own order for the board's waiting tasks (hub 1.239.0; docs/fair-queue.md, docs/agent-board.md).

To do shows waiting tasks in the order the hub tries them (hubstore/fair_queue.py). Dragging a card there, or its Move menu, gives it a kept
place: right behind the task it was put behind. The place holds before aging, priority and turns, and only for that task: everything else keeps
the hub's order, and what comes in later is ordered as always. When the task it stands behind has gone out, it stands behind the one before that,
and so on, so a task put second is first once the first has gone. "Last of all" stays behind what comes in later too. A place is given up when
the work is finished or cancelled, or by hand. Moving, changing or finishing one task never moves the others among themselves (places_let_go).

A task group goes out as one, with its first task, so it stands where that one stands: the others are shown right behind it (_goes_with).

It plugs into the board through board.ORDER_HOOKS, after the fair queue. With no place given it hands back the very list it got, so the board
hands out exactly what it did before. The table (board_places) is made in hubstore/board.py, beside the pauses; it holds task ids and the key that gave the place."""
import hashlib, json, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore import board as _board
from hubstore import fair_queue as _fair   # its hook comes first
from hubstore import route_rules

PLACE_MANY=200     # tasks one move may place (a whole item)
PLACE_BEHIND=300   # the tasks in front that are remembered, nearest last
PLACE_LAST='last'  # in place of the tasks in front: last of all, whatever comes in later

def places_order(c,rows,now):
 """board.ORDER_HOOKS: the tasks with a place of yours go to it; the others keep the order they came in. No places: the same list."""
 mine=[p for p in c.execute('SELECT task,behind FROM board_places ORDER BY seq,task').fetchall()]
 if not mine: return rows
 by={t['id']:t for t in rows}; mine=[p for p in mine if p['task'] in by]
 if not mine: return rows
 own={p['task'] for p in mine}; ids=[t['id'] for t in rows if t['id'] not in own]; front={p['task']:json.loads(p['behind']) for p in mine}
 ids+=[x for x,behind in front.items() if PLACE_LAST in behind]; there=set(ids)
 for x,behind in front.items():
  if x in there: continue
  near=next((y for y in reversed(behind) if y in there),None)   # the nearest one in front that still waits
  ids.insert(ids.index(near)+1 if near else 0,x); there.add(x)
 return [by[x] for x in ids]
_board.ORDER_HOOKS.append(places_order)

def _goes_with(c,rows):
 """{task: the task whose run does it too} for the waiting tasks that go out with their group's first one (_group_follows). One sent back on its
 own runs on its own. Where the group's first task is out already, the rest stand together at the oldest of them."""
 todo={t['id'] for t in rows if t['status']=='todo'}; groups={}; out={}
 for r in c.execute("SELECT g.scope,g.name,t.id,t.stage FROM board_groups g JOIN board_tasks t ON t.id=g.task WHERE t.id IN (SELECT task FROM board_groups) AND t.kind='task' AND t.status<>'cancelled' ORDER BY t.created,t.id"):
  groups.setdefault((r['scope'],r['name']),[]).append(r)
 for ms in groups.values():
  rest=[m['id'] for m in ms[1:] if m['id'] in todo and not m['stage']]
  head=ms[0]['id'] if ms[0]['id'] in todo else rest[0] if rest else ''
  out.update({x:head for x in rest if x!=head})
 return out
def _together(ids,mates):
 """ids with each group's tasks right behind the one they go with."""
 rest={}
 for x,head in mates.items(): rest.setdefault(head,[]).append(x)
 return [y for x in ids if x not in mates for y in (x,*rest.get(x,()))]

def _places_next(c,rows,now):
 """The first task a person asked for that can go as soon as an agent is free, and how many runs of repeating jobs that can go are ahead of it.
 The checks are those of the board's own plan (board._plan)."""
 from hubstore.look_limit import look_held
 stops={}; sql,args=_board._runs(True); runs={r[0] for r in c.execute(f"SELECT id FROM board_tasks WHERE status='todo' AND {sql}",args)}; ahead=0
 for t in rows:
  if t['status']!='todo' or _board._paused(c,t) or _board.folders_wait(c,t): continue
  group=_board._group_members(c,t); lead=len(group)<2 or group[0]['id']==t['id']
  if not lead and not t['stage']: continue   # goes with its group's first task
  rest=[m for m in group[1:] if m['status']=='todo' and not m['stage'] and not m['handoff']] if lead else []
  if any(_board._paused(c,m) or m['needs_yes'] or _board.folders_wait(c,m) for m in rest): continue
  if _board.send_later.not_before_wait(c,t,now,rest): continue   # 1.242.0
  if t['project'] not in stops: stops[t['project']]=route_rules.held(c,dict(project=t['project']),now) if t['project'] else ''
  if stops[t['project']]: continue   # 1.307.0: its project is paused, or its policy lets nothing start now
  if look_held(t['note']): continue   # 1.273.0, 1.274.0: it waits for a place or for room, by the board's last look
  if not (_board._group_ready(c,[t]+rest) if rest else _board._ready(c,t)): continue
  if t['id'] in runs: ahead+=1; continue
  return t['id'],ahead
 return '',0
def places_queue(c,now=None):
 """What board_list says about the order of To do: {order, next, runs_ahead, goes_with: {task: the task it goes out with}, placed: {task: {by, at,
 last}}}. by: 'you' to whoever gave the place, else their name."""
 now=now or time.time(); rows=_fair._waiting(c,now); first,ahead=_places_next(c,rows,now); todo={t['id'] for t in rows if t['status']=='todo'}; mates=_goes_with(c,rows); names={}
 def by(key):
  if key not in names: names[key]=_places_by(c,key)
  return names[key]
 return dict(order=_together([t['id'] for t in rows if t['status']=='todo'],mates),next=first,runs_ahead=ahead,goes_with=mates,
  placed={p['task']:dict(by=by(p['by']),at=p['at'],last=PLACE_LAST in json.loads(p['behind'])) for p in c.execute('SELECT task,by,at,behind FROM board_places') if p['task'] in todo})
def _places_by(c,key):
 """Who gave a place, for whoever looks now: the hub's own account is kept as 'web', a co-owner as their sign-in's key, another way in by its label."""
 me=_board.board_verify.bv_caller_key()
 if key in ('','web'): return 'you' if me=='web' else 'the hub account'
 if key==me: return 'you'
 return _board.board_verify.bv_name(c,key) or ('someone else' if key.startswith('ps_') else key)

def _places_now(c,ids):
 return {x:(dict(seq=r['seq'],behind=json.loads(r['behind']),at=r['at'],by=r['by']) if r else None)
  for x in ids for r in [c.execute('SELECT * FROM board_places WHERE task=?',(x,)).fetchone()]}
def _places_mark(p):
 """A place in short, to see later whether it is still that one: which place it is, then what it stands behind."""
 return f"{p['seq']}/{float(p['at'])!r}:"+hashlib.sha256(json.dumps(p['behind']).encode()).hexdigest()[:12] if p else ''
def places_let_go(c,ids):
 """Call it just before these tasks move elsewhere (a new place, no place, another priority) or leave the line: what stands behind one of them
 keeps its place among the others, as the line is now. Returns the places it changed, as they were."""
 gone=set(ids); had=[(r,json.loads(r['behind'])) for r in c.execute('SELECT * FROM board_places').fetchall()]; was={}
 had=[(r,behind) for r,behind in had if r['task'] not in gone and gone.intersection(behind)]
 if not had: return was
 line=[t['id'] for t in _fair._waiting(c,time.time())]; at={x:i for i,x in enumerate(line)}
 for r,behind in had:
  x=r['task']; front=line[:at[x]] if x in at else behind; was[x]=dict(seq=r['seq'],behind=behind,at=r['at'],by=r['by'])
  c.execute('UPDATE board_places SET behind=? WHERE task=?',(json.dumps([y for y in front if y not in gone][-PLACE_BEHIND:]),x))
 return was
def _places_ok(p):
 num=lambda v,most: isinstance(v,(int,float)) and not isinstance(v,bool) and 0<=v<=most
 return p is None or isinstance(p,dict) and isinstance(p.get('seq'),int) and num(p['seq'],2**53) and num(p.get('at'),2**53) and isinstance(p.get('by'),str) and len(p['by'])<=200 \
  and isinstance(p.get('behind'),list) and len(p['behind'])<=PLACE_BEHIND and all(isinstance(b,str) and len(b)<=64 for b in p['behind'])
def _places_back(c,undo,now):
 """Undo: the places as they were before a move (was), as its answer gave them, where they are still what the move made them (now)."""
 was,then=(undo.get('was'),undo.get('now')) if isinstance(undo,dict) else (None,None)
 if not isinstance(was,dict) or not was or len(was)>1000 or not isinstance(then,dict) or set(then)!=set(was) or any(not isinstance(m,str) for m in then.values()) or not all(_places_ok(p) for p in was.values()):
  raise ValueError('undo is what an earlier move answered')
 same=lambda a,b: a.split(':')[0]==b.split(':')[0]; moved=[]; back=[]
 for x in was:
  t=c.execute("SELECT title FROM board_tasks WHERE id=? AND status NOT IN ('done','cancelled')",(x,)).fetchone()
  if not t: continue   # finished or removed since
  cur=_places_mark(_places_now(c,[x])[x])
  if not same(then[x],_places_mark(was[x])):   # the move gave it this place, or took it
   if not same(cur,then[x]): raise ValueError(f"The place of \"{_cut(t['title'],80)}\" was changed again since, so nothing was undone")
   moved.append(x); back.append(x)
  elif cur==then[x]: back.append(x)   # it only kept its place when another one moved
 places_let_go(c,moved)
 for x in back:
  p=was[x]; c.execute('DELETE FROM board_places WHERE task=?',(x,))
  if p is not None: c.execute('INSERT INTO board_places(task,seq,behind,at,by) VALUES(?,?,?,?,?)',(x,p['seq'],json.dumps(p['behind']),p['at'],p['by']))
 for x in moved: _board._event(c,x,'Its place in line is as it was before (Undo)',now)
def board_task_place(ids: list | None=None,before: str='',after: str='',first: bool=False,last: bool=False,reset: bool=False,undo: dict | None=None):
 """Admin (hub 1.239.0): give waiting board tasks a place of your own in the order the hub hands them out. ids: the tasks, in the order you want
 them (the tasks of one task group always go together). Say where with one of: before (a waiting task's id), after (one's id), first or last. A
 place holds before aging, priority and turns until the work is finished or the place is reset; last stays behind what comes in later too. reset=true gives the tasks back to the hub's own
 order (no ids: every one). undo: the undo of an earlier answer, to put places back as they were; refused when one of them was moved again since. Answers the order (task ids, first to go
 first), and undo."""
 if undo is None and (not isinstance(ids if ids is not None else [],list) or any(not isinstance(x,str) for x in ids or [])): raise ValueError('ids is a list of board task ids')
 ids=list(dict.fromkeys(ids or [])); now=time.time(); key=_board.board_verify.bv_caller_key()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); who=_board.board_verify.bv_caller_label(c); was={}
  if key!='web' and not key.startswith('ps_') or who!='you' and key=='web': key=who   # a way in that is no person's: by its label
  if undo is not None: _places_back(c,undo,now)
  elif reset:
   have=[r[0] for r in c.execute('SELECT task FROM board_places ORDER BY seq')]; ids=[x for x in have if not ids or x in ids]; was={**places_let_go(c,ids),**_places_now(c,ids)}
   for x in ids: c.execute('DELETE FROM board_places WHERE task=?',(x,)); _board._event(c,x,f"Back in the hub's own order: set by {who}",now)
  else:
   if sum((bool(before),bool(after),first is True,last is True))!=1: raise ValueError('Say where: before, after, first or last')
   if not ids or len(ids)>PLACE_MANY: raise ValueError(f'ids: 1 to {PLACE_MANY} waiting tasks')
   rows=_fair._waiting(c,now); line=[t['id'] for t in rows]; todo={t['id'] for t in rows if t['status']=='todo'}; mates=_goes_with(c,rows); move=[]
   for x in ids:
    t=_board._row(c,x)
    if x not in todo: raise ValueError(f"\"{_cut(t['title'],80)}\" does not wait in line now"+(': it waits for your yes first' if t['needs_yes'] and t['status']=='todo' else ''))
    head=mates.get(x,x); move+=[m for m in _together([head],mates) if m not in move]   # one agent does a group together: it moves as one
   at=before or after; at=mates.get(at,at)   # beside a group: it stands where its first task stands
   if at and at in move: raise ValueError('That is where it is already')
   if at and at not in line: raise ValueError('The task next to that place has gone out meanwhile: look again')
   seq=(c.execute('SELECT max(seq) FROM board_places').fetchone()[0] or 0)+1; was={**places_let_go(c,move),**_places_now(c,move)}
   line=[x for x in line if x not in move]; front=line[:0 if first else len(line) if last else line.index(at)+(0 if before else 1)]
   for n,x in enumerate(move):
    c.execute('DELETE FROM board_places WHERE task=?',(x,))
    c.execute('INSERT INTO board_places(task,seq,behind,at,by) VALUES(?,?,?,?,?)',(x,seq+n,json.dumps([PLACE_LAST] if last else (front+move[:n])[-PLACE_BEHIND:]),now,_cut(key,200)))
   ahead=c.execute('SELECT title FROM board_tasks WHERE id=?',(front[-1],)).fetchone() if front else None
   for x in move: _board._event(c,x,f'Placed by {who}: '+('last of all' if last else 'behind "'+_cut(ahead['title'],120)+'"' if ahead else 'first in line'),now)
  out=dict(places_queue(c,now),undo=dict(was=was,now={x:_places_mark(p) for x,p in _places_now(c,was).items()}))
 _board.BOARD_WAKE.set()
 return out
