"""Capacity across computers (hub 1.156.0; Work Log P2, "schedule CPU, GPU, memory and model capacity across hosts"; docs/work-log.md).

Each board task needs some capacity: a small task 1 CPU and 512 MB of memory, a big one 1 CPU and 2 GB (agents mostly wait on a model's
service, so the work itself is light), unless its detail has a line such as
"Needs: 4 CPUs, 16 GB memory, GPU, 20 GB disk". A computer's capacity comes from what it reports: its worker's capability report (CPUs,
memory, load: hubstore/worker_status.py) and what Setup found on it (GPUs, CPUs, memory, free disk: hubstore/setup_found.py). The work
already handed to that computer and not finished counts against it.

- A task goes to a computer only when its CPUs, memory, GPU and disk fit what is free there; otherwise it waits, and its note says why
  ("needs 2 CPUs, 1 free on eg-server"). The board's own limits (an agent's max_parallel, the board's parallel) still apply as before.
- A computer under load (90% or more) takes only small tasks, so big work never holds small work up: small tasks keep moving.
- A task that needs a GPU goes only to a computer that reported one, one GPU task per GPU.
- A computer that reports nothing is not limited (as before 1.156.0), except for GPU work.
- The models a computer's worker reported (worker_status models) limit which model may run there, as the board already checks.

board_capacity_view shows each computer's capacity, what is reserved and free, and the tasks that wait for capacity and why.

Hub 1.160.0 (December 20 review, reliability items 2 and 3; docs/capacity.md):
- Disk is reserved like CPUs and memory. Before, two tasks that each need 15 GB both went to a computer with 20 GB free in one plan. Now
  work handed to a computer holds its disk until it ends (done, cancelled, sent back, its lease recovered), and a reading of free disk taken
  after that work started counts only the disk it has not used yet: when a task starts, the free disk then is kept (board_disk_holds); a
  later reading that is lower is taken as disk that work already used, so it is not counted twice. Holds of work that ended are dropped at
  each plan, so a restart needs nothing.
- Needs lines are read strictly: "1.5 CPUs" is 2 CPUs (a part CPU rounds up, and the task says so), not 5; "0 GPUs" or "no GPU" needs
  none; a negative number, or one past the largest a request may name, is refused with a reason (the task keeps its size's needs and says
  why). board_needs_preview shows what a detail asks for before it is added.
- Setup's reports count for capacity only while fresh: CPUs, memory and GPUs for a day (setup_found.FOUND_DAYS), free disk for two hours.
  Several keys on one computer (its agents) report the same GPUs: they count once.
Plain SQL (SQLite and PostgreSQL); one new table, board_disk_holds."""
import json, math, re, time
from collections import Counter
from hubstore.db import connect
from hubstore.formats import _pc

with connect() as _c:
 _c.execute("""CREATE TABLE IF NOT EXISTS board_disk_holds(task TEXT PRIMARY KEY,target TEXT NOT NULL,disk_gb REAL NOT NULL,free_at_start REAL,
  started REAL NOT NULL)""")   # 1.160.0: the free disk on the computer when a task that needs disk started there
DISK_FRESH=2*3600   # a free-disk reading older than this does not count
LIMITS=dict(cpus=256,memory_gb=4096,gpu=16,disk_gb=1048576)
_NUM=r'(?<![\d.\-])(-?\d+(?:\.\d+)?)'

CAP_NEEDS=dict(small=dict(cpus=1,memory_mb=512),big=dict(cpus=1,memory_mb=2048))
CAP_BUSY_LOAD=90
CAP_NEEDS_LINE=re.compile(r'(?im)^\s*needs\s*:\s*(.+)$')
_PLAN=[None]   # the capacity snapshot of the board's current plan (hubstore/board.py _plan), so tasks planned together count against each other

def needs_check(detail, size=''):
 """{needs: {cpus, memory_mb, gpu, disk_gb}, notes: [...], problems: [...]} for a task's size and detail: what it asks for, read strictly.
 notes say how a value was taken ("1.5 CPUs rounds up to 2"); problems say what was refused and why, and the size's own needs stay."""
 need=dict(CAP_NEEDS.get(size or 'small',CAP_NEEDS['small']),gpu=0,disk_gb=0); notes=[]; problems=[]
 m=CAP_NEEDS_LINE.search(str(detail or ''))
 if not m: return dict(needs=need,notes=notes,problems=problems)
 line=m.group(1).lower()
 def number(pattern,what,limit):
  n=re.search(_NUM+pattern,line)
  if not n: return None
  v=float(n.group(1))
  if v<0: problems.append(f'{what}: {n.group(1)} is below zero, so it was left out'); return None
  if v>limit: problems.append(f'{what}: {n.group(1)} is more than the {limit} a request may name, so it was left out'); return None
  return v
 v=number(r'\s*(?:cpus?|cores?)\b','CPUs',LIMITS['cpus'])
 if v is not None:
  if v==0: problems.append('CPUs: 0 is not a request, so the size\'s CPUs stay')
  else:
   c=max(1,math.ceil(v))
   if c!=v: notes.append(f'{v:g} CPUs rounds up to {c}')
   need['cpus']=c
 v=number(r'\s*gb\s*(?:of\s*)?(?:memory|ram)\b','memory (GB)',LIMITS['memory_gb'])
 if v is not None:
  if v==0: problems.append('memory: 0 GB is not a request, so the size\'s memory stays')
  else: need['memory_mb']=max(128,int(math.ceil(v*1024)))
 if re.search(r'\bno\s+gpus?\b',line): need['gpu']=0
 elif re.search(r'\d\s*gpus?\b',line):   # a number of GPUs: 0 needs none
  v=number(r'\s*gpus?\b','GPUs',LIMITS['gpu'])
  if v is not None:
   g=math.ceil(v)
   if g!=v: notes.append(f'{v:g} GPUs rounds up to {g}')
   need['gpu']=g
 elif re.search(r'\bgpus?\b',line): need['gpu']=1   # a bare "GPU"
 v=number(r'\s*gb\s*(?:of\s*)?(?:free\s*)?disk\b','disk (GB)',LIMITS['disk_gb'])
 if v is not None: need['disk_gb']=v
 return dict(needs=need,notes=notes,problems=problems)

def cap_needs(t):
 """{cpus, memory_mb, gpu, disk_gb} a board task needs: by its size, or by a "Needs:" line in its detail (read by needs_check)."""
 size=(t['size'] if 'size' in t.keys() else '') if hasattr(t,'keys') else ''
 detail=(t['detail'] if hasattr(t,'keys') and 'detail' in t.keys() else '') or ''
 return needs_check(detail,size)['needs']

def board_needs_preview(detail: str = '', size: str = 'small'):
 """Admin (the board's Add box): what a task with this detail and size would need, read the way the board reads it, with notes on how
 values were taken and problems with values that were refused. Changes nothing."""
 if size not in CAP_NEEDS: raise ValueError('size: small or big')
 if not isinstance(detail,str) or len(detail)>20000: raise ValueError('detail: text of up to 20000 characters')
 out=needs_check(detail,size)
 n=out['needs']
 out['summary']=f"{n['cpus']} CPU{'s' if n['cpus']!=1 else ''}, {round(n['memory_mb']/1024,1):g} GB memory" + \
  (f", {n['gpu']} GPU{'s' if n['gpu']!=1 else ''}" if n['gpu'] else '') + (f", {n['disk_gb']:g} GB disk" if n['disk_gb'] else '')
 return out

def _keys(c,target):
 return [r[0] for r in c.execute('SELECT id,fingerprint FROM tokens') if r[0]==target or (r[1] and _pc(r[1])==target)]

def cap_host(c,target,now=None):
 """What one computer (a target: its computer id or key) reports: {cpus, memory_mb, load, gpus, disk_free_gb, models, reported}, or None
 when it reports nothing."""
 now=now or time.time()
 keys=_keys(c,target)
 if not keys: return None
 from hubstore.worker_status import FRESH_SECONDS
 marks=','.join('?'*len(keys))
 out=dict(cpus=None,memory_mb=None,load=None,gpus=None,disk_free_gb=None,models=[],reported=[])
 for dev,observed,rep in c.execute(f'SELECT device,observed,report FROM worker_status WHERE device IN ({marks})',keys).fetchall():
  if not 0<=now-observed<=FRESH_SECONDS: continue
  r=json.loads(rep)
  if r.get('cpus'): out['cpus']=max(out['cpus'] or 0,r['cpus'])
  if r.get('memory_mb'): out['memory_mb']=max(out['memory_mb'] or 0,r['memory_mb'])
  if r.get('load') is not None: out['load']=max(out['load'] or 0,r['load'])
  out['models']+=[m for m in r.get('models') or [] if m not in out['models']]
  out['reported'].append('worker')
 try:
  from hubstore.setup_found import FOUND_DAYS
  gpus=Counter(); seen_gpus=False; disk_at=0
  for (observed,rep) in c.execute(f'SELECT observed,report FROM setup_found WHERE device IN ({marks}) ORDER BY observed',keys).fetchall():
   age=now-observed
   if not 0<=age<=FOUND_DAYS*86400: continue   # 1.160.0: an old report says nothing about capacity now
   r=json.loads(rep)
   if out['cpus'] is None and r.get('cpus'): out['cpus']=r['cpus']
   if out['memory_mb'] is None and r.get('memory_mb'): out['memory_mb']=r['memory_mb']
   if isinstance(r.get('gpus'),list):   # the same computer's agents report the same GPUs: each kind counts at most as often as one report has it
    seen_gpus=True
    mine=Counter((g.get('vendor'),g.get('name'),g.get('memory_mb')) for g in r['gpus'] if isinstance(g,dict) and not g.get('shared'))
    gpus|=mine
   if r.get('disk_free_gb') is not None and age<=DISK_FRESH and observed>=disk_at: out['disk_free_gb']=r['disk_free_gb']; out['disk_at']=disk_at=observed
   out['reported'].append('setup')
  if seen_gpus: out['gpus']=[dict(vendor=v,name=n,memory_mb=mb) for (v,n,mb),k in gpus.items() for _ in range(k)]
 except Exception: pass   # Setup's report table is missing on a very old hub
 return out if out['reported'] else None

def _held(c,target,now,skip=()):
 """The capacity held on a computer by board work handed to it and not finished: {cpus, memory_mb, gpu, tasks: [ids]}."""
 keys=_keys(c,target)
 held=dict(cpus=0,memory_mb=0,gpu=0,disk_gb=0.0,disk_starts=[],tasks=[])
 if not keys: return held
 marks=','.join('?'*len(keys))
 for t in c.execute(f"""SELECT t.* FROM board_tasks t JOIN prompt_handoffs h ON h.id=t.handoff WHERE t.kind='task' AND t.status IN ('underway','review')
    AND h.status IN ('pending','claimed') AND (h.to_device IN ({marks}) OR h.claimed_by IN ({marks}))""",(*keys,*keys)).fetchall():
  if t['id'] in skip: continue
  n=cap_needs(t); held['cpus']+=n['cpus']; held['memory_mb']+=n['memory_mb']; held['gpu']+=n['gpu']; held['tasks'].append(t['id'])
  if n['disk_gb']:
   held['disk_gb']+=n['disk_gb']
   row=c.execute('SELECT free_at_start,started FROM board_disk_holds WHERE task=?',(t['id'],)).fetchone()
   held['disk_starts'].append((row[0],row[1]) if row else (None,None))
 return held

def disk_outstanding(host,held):
 """GB of disk still held on a computer: what its running work asked for, less what a reading taken since that work started shows it
 already used (the drop in free disk since the highest free reading at a start), never below zero. Work with no start reading counts whole."""
 if not held.get('disk_gb'): return 0.0
 free=host.get('disk_free_gb') if host else None
 starts=[f for f,at in held.get('disk_starts',[]) if f is not None and at is not None and host.get('disk_at',0)>=at]
 used=max(0.0,max(starts)-free) if starts and free is not None else 0.0
 return max(0.0,held['disk_gb']-used)

def cap_begin(c,now):
 """The board starts a plan: capacity is read once and tasks planned now count against it."""
 _PLAN[0]=dict(now=now,hosts={},held={},names={})
 try:   # 1.160.0: holds of work that ended (done, cancelled, sent back, lease recovered) go; nothing else to put right after a restart
  c.execute("DELETE FROM board_disk_holds WHERE task NOT IN (SELECT id FROM board_tasks WHERE status IN ('underway','review'))")
 except Exception: pass
def cap_end(): _PLAN[0]=None

def _state(c,target,now):
 p=_PLAN[0]
 if p is None: return cap_host(c,target,now),_held(c,target,now)
 if target not in p['hosts']: p['hosts'][target]=cap_host(c,target,now); p['held'][target]=_held(c,target,now)
 return p['hosts'][target],p['held'][target]

def _name(c,target):
 from hubstore.lookups import _label, _pc_clients, _pc_name
 try: return (_pc_name(_pc_clients(c,target),target) if target.startswith('pc-') else _label(c,target)) or 'its computer'
 except Exception: return 'its computer'

def cap_fits(c,t,target,now=None):
 """'' when the task fits what is free on that computer now, else why it waits there."""
 if not target or target=='*': return ''
 now=now or time.time()
 host,held=_state(c,target,now)
 need=cap_needs(t)
 if host is None:
  return f'needs a GPU, and {_name(c,target)} reports none' if need['gpu'] else ''
 where=_name(c,target); why=[]
 if need['gpu']:
  gpus=len(host['gpus'] or [])
  if not gpus: why.append(f'needs a GPU, and {where} reports none' if host['gpus'] is not None else f'needs a GPU, and {where} has not reported its GPUs (Settings, Setup, Look for tools)')
  elif held['gpu']+need['gpu']>gpus: why.append(f"needs {need['gpu']} GPU{'s' if need['gpu']>1 else ''}, {max(0,gpus-held['gpu'])} free on {where}")
 if host['load'] is not None and host['load']>=CAP_BUSY_LOAD and (t['size'] if 'size' in t.keys() else '')=='big':
  why.append(f"{where} is under load ({round(host['load'])}%), so it takes only small tasks now")
 if host['cpus'] and held['cpus']+need['cpus']>host['cpus'] and held['tasks']:
  why.append(f"needs {need['cpus']} CPU{'s' if need['cpus']>1 else ''}, {max(0,host['cpus']-held['cpus'])} free on {where}")
 elif host['cpus'] and need['cpus']>host['cpus']: why.append(f"needs {need['cpus']} CPUs, and {where} has {host['cpus']}")
 if host['memory_mb'] and held['memory_mb']+need['memory_mb']>host['memory_mb'] and held['tasks']:
  why.append(f"needs {round(need['memory_mb']/1024,1):g} GB of memory, {max(0,round((host['memory_mb']-held['memory_mb'])/1024,1)):g} GB free on {where}")
 elif host['memory_mb'] and need['memory_mb']>host['memory_mb']: why.append(f"needs {round(need['memory_mb']/1024,1):g} GB of memory, and {where} has {round(host['memory_mb']/1024,1):g} GB")
 if need['disk_gb'] and host['disk_free_gb'] is not None:
  holding=disk_outstanding(host,held); free=max(0.0,host['disk_free_gb']-holding)
  if free<need['disk_gb']:
   why.append(f"needs {need['disk_gb']:g} GB of free disk, {round(free,1):g} GB free on {where}"+
    (f" ({round(holding,1):g} GB held by work running there)" if holding else ''))
 return '; '.join(why)

def cap_take(c,t,target):
 """A planned task holds its capacity on that computer for the rest of the plan."""
 p=_PLAN[0]
 if p is None or not target: return
 _state(c,target,p['now'])
 h=p['held'][target]; n=cap_needs(t)
 h['cpus']+=n['cpus']; h['memory_mb']+=n['memory_mb']; h['gpu']+=n['gpu']; h['tasks'].append(t['id'])
 if n['disk_gb']:   # 1.160.0: disk is held too, with the free disk when it started
  host=p['hosts'].get(target) or {}
  free=host.get('disk_free_gb'); at=p['now']
  h['disk_gb']=h.get('disk_gb',0.0)+n['disk_gb']; h.setdefault('disk_starts',[]).append((free,at))
  c.execute("""INSERT INTO board_disk_holds(task,target,disk_gb,free_at_start,started) VALUES(?,?,?,?,?)
   ON CONFLICT(task) DO UPDATE SET target=excluded.target,disk_gb=excluded.disk_gb,free_at_start=excluded.free_at_start,started=excluded.started""",
   (t['id'],target,n['disk_gb'],free,at))

CAP_WORDS=re.compile(r'needs \d+ (?:CPU|GPU)|GB of (?:memory|free disk)|needs a GPU|under load')
def board_capacity_view():
 """Admin: each computer that reports its capacity (CPUs, memory, GPUs, free disk, load), what board work holds there and what is free, and
 the board tasks that wait for capacity with why."""
 now=time.time()
 with connect() as c:
  targets=[]
  for (dev,) in c.execute('SELECT device FROM worker_status').fetchall(): targets.append(dev)
  try: targets+=[r[0] for r in c.execute('SELECT device FROM setup_found').fetchall()]
  except Exception: pass
  pcs={}
  for dev in dict.fromkeys(targets):
   fp=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(dev,)).fetchone()
   tgt=_pc(fp[0]) if fp and fp[0] else dev
   pcs.setdefault(tgt or dev,dev)
  hosts=[]
  for tgt in pcs:
   h=cap_host(c,tgt,now)
   if not h: continue
   held=_held(c,tgt,now)
   hosts.append(dict(computer=_name(c,tgt),cpus=h['cpus'],memory_mb=h['memory_mb'],gpus=len(h['gpus'] or []) if h['gpus'] is not None else None,
    disk_free_gb=h['disk_free_gb'],load=h['load'],models=h['models'],held=dict(cpus=held['cpus'],memory_mb=held['memory_mb'],gpu=held['gpu'],tasks=len(held['tasks']),
     disk_gb=round(disk_outstanding(h,held),1)),
    free=dict(cpus=None if h['cpus'] is None else max(0,h['cpus']-held['cpus']),memory_mb=None if h['memory_mb'] is None else max(0,h['memory_mb']-held['memory_mb']),
     disk_gb=None if h['disk_free_gb'] is None else round(max(0.0,h['disk_free_gb']-disk_outstanding(h,held)),1)),
    busy=h['load'] is not None and h['load']>=CAP_BUSY_LOAD))
  waiting=[dict(id=t['id'],title=t['title'],size=t['size'],needs=cap_needs(t),why=t['note'],problems=needs_check(t['detail'],t['size'])['problems'])
   for t in c.execute("SELECT * FROM board_tasks WHERE kind='task' AND status='todo' ORDER BY priority,created LIMIT 500").fetchall() if CAP_WORDS.search(t['note'] or '')]
 return dict(hosts=hosts,waiting=waiting,rules=dict(small=CAP_NEEDS['small'],big=CAP_NEEDS['big'],busy_load=CAP_BUSY_LOAD,
  needs_line='Needs: 4 CPUs, 16 GB memory, GPU, 20 GB disk (a line in the task detail)'))
