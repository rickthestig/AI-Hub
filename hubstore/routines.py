"""Routines and saved prompts: the owner keeps tasks they send often and sends one with a press, or has the hub send it on a schedule.

A routine is a quick task kept for later: a name, the prompt, where it goes (a computer, one client, an app, "auto" or "auto:tags" for the hub
to pick, or empty for whoever takes it first), the agent to ask for there, and a schedule. With no schedule it is a saved prompt, sent only
with Send now. A schedule is "every 30m" or "every 6h" (15 minutes to 7 days), or a time of day on chosen days: "daily 02:00",
"weekdays 07:30", "weekends 09:00" or "mon,wed,fri 18:00", in the owner's time zone (the portal sends the browser's; where the hub has no
time zone data it keeps the browser's offset from UTC, so it does not follow summer time).

Every run is an ordinary prompt handoff from the web portal, so nothing new runs anywhere: a computer asks its person first unless its own
agent.json lets that agent run tasks unattended, and an app sees it when it checks its handoffs. The answer shows on the routine (its last run
and its runs) and in the quick tasks list. Only the owner makes routines (portal: Connect devices, Routines). A new hub has none, so nothing
runs until the owner adds one. A scheduled run is skipped while the routine's previous run still waits or runs, so an offline computer does
not pile up copies, and a time missed while the hub was down runs once when it is back. Skips in a row are one row with a count (hub 1.238.0);
from the second one it is a hub alert, and an event rule on a failed routine counts it (hubstore/event_rules.py). Own tables, so a release
without this module only stops sending them.
"""
import datetime, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _label
from hubstore.prompt_handoffs import AUTO_RE, PROMPT_MAX, WAITING, _auto, _target, _target_label, prompt_handoff_create
from hubstore.secret_checks import secret_gate, with_secrets
from hubstore.settings import HANDOFF_DAYS, NAME_RE
from hubstore.undo import undo_keep, undo_kind, undo_put, undo_rows, undo_tick

MAX_ROUTINES=100; NAME_MAX=80; RUNS_KEEP=50; RUN_REPLY=1500
EVERY_MIN=15; EVERY_MAX=7*24*60   # minutes
DAYS=('mon','tue','wed','thu','fri','sat','sun')
DAY_SETS={'daily':tuple(range(7)),'weekdays':tuple(range(5)),'weekends':(5,6)}
DAY_NAMES=('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday')
TZ_RE=re.compile(r'[A-Za-z0-9_+\-/]{1,64}')
SKIPPED='Skipped: the previous run had not finished'
SKIPPED_MANY='Skipped %d times in a row: the previous run had not finished'; SKIPPED_LIKE='Skipped % times in a row: the previous run had not finished'   # 1.238.0
SKIPPED_RE=re.compile(r'Skipped(?: (\d+) times in a row)?: the previous run had not finished')
# 1.150.0: automation recipes (hubstore/recipes.py) hook in here, so recipes run on the routines' own schedule and background look.
SAVERS=[]; VIEWS=[]; DELETES=[]; SENDERS=[]; TICKS=[]; PROMPTLESS=[]
UNDO_TABLES=[('routine_runs','routine')]   # 1.214.0: the tables whose rows go with a routine (table, the column naming it), kept for Undo; recipes add theirs
TICKS.append(undo_tick)   # 1.214.0: the background look also clears what can no longer be undone (hubstore/undo.py)
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS routines(id TEXT PRIMARY KEY,name TEXT NOT NULL,prompt TEXT NOT NULL,target TEXT NOT NULL DEFAULT '',
  agent TEXT NOT NULL DEFAULT '',schedule TEXT NOT NULL DEFAULT '',tz TEXT NOT NULL DEFAULT '',utc_offset INTEGER,enabled INTEGER NOT NULL DEFAULT 1,
  created REAL NOT NULL,updated REAL NOT NULL,next_run REAL);
 CREATE TABLE IF NOT EXISTS routine_runs(id INTEGER PRIMARY KEY AUTOINCREMENT,routine TEXT NOT NULL REFERENCES routines(id) ON DELETE CASCADE,
  at REAL NOT NULL,how TEXT NOT NULL,outcome TEXT NOT NULL,handoff TEXT NOT NULL DEFAULT '',detail TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS routine_runs_routine ON routine_runs(routine,id);
 ''')

# ---- schedules ---------------------------------------------------------------------------------------------------------------------------
def _parse(text):
 """A schedule as ('', ) for none, ('every', minutes) or ('at', days, hour, minute); ValueError with a plain reason otherwise."""
 s=' '.join(text.strip().casefold().split()) if isinstance(text,str) else None
 if s is None: raise ValueError('schedule must be text')
 if s in ('','none','never','manual'): return ('',)
 if s=='hourly': s='every 1h'
 m=re.fullmatch(r'every (\d{1,5}) ?(m|min|mins|minutes?|h|hrs?|hours?|d|days?)',s)
 if m:
  n=int(m.group(1)); unit=m.group(2)[0]; minutes=n*(1440 if unit=='d' else 60 if unit=='h' else 1)
  if not EVERY_MIN<=minutes<=EVERY_MAX: raise ValueError(f'A routine runs at most every {EVERY_MIN} minutes and at least once every 7 days')
  return ('every',minutes)
 m=re.fullmatch(r'(?:(every day|daily|weekdays|weekends|[a-z]{3}(?: ?, ?[a-z]{3})*) )?(?:at )?(\d{1,2}):(\d{2})',s)
 if not m: raise ValueError('A schedule is empty (send it yourself), "every 30m", "every 6h", or a time such as "daily 02:00", "weekdays 07:30" or "mon,thu 18:00"')
 word=(m.group(1) or 'daily').replace('every day','daily')
 if word in DAY_SETS: days=DAY_SETS[word]
 else:
  names=[d.strip() for d in word.split(',')]
  if any(d not in DAYS for d in names): raise ValueError('Days are mon, tue, wed, thu, fri, sat and sun, separated by commas')
  days=tuple(sorted({DAYS.index(d) for d in names}))
 hour,minute=int(m.group(2)),int(m.group(3))
 if hour>23 or minute>59: raise ValueError('The time is hours 0 to 23 and minutes 0 to 59, such as 02:00')
 return ('at',days,hour,minute)
def _canon(p):
 """The schedule as stored: the same text whichever way it was written."""
 if p[0]=='': return ''
 if p[0]=='every': n=p[1]; return f'every {n//1440}d' if n%1440==0 else f'every {n//60}h' if n%60==0 else f'every {n}m'
 days=p[1]; word=next((w for w,d in DAY_SETS.items() if d==days),','.join(DAYS[d] for d in days))
 return f'{word} {p[2]:02d}:{p[3]:02d}'
def _tzdata():
 """Whether this hub has time zone data (a slim container may have none)."""
 try:
  import zoneinfo
  return bool(zoneinfo.available_timezones())
 except Exception: return False
def _zone(tz,utc_offset):
 """The routine's clock, its name for people, and a note: its IANA zone where this hub has time zone data, else the browser's offset from
 UTC (which does not follow summer time), else UTC."""
 if tz and tz.upper()!='UTC':
  try:
   import zoneinfo
   return zoneinfo.ZoneInfo(tz),tz,''
  except Exception: pass
  if utc_offset is not None:
   name=f"UTC{'+' if utc_offset>=0 else '-'}{abs(utc_offset)//60:02d}:{abs(utc_offset)%60:02d}"
   return datetime.timezone(datetime.timedelta(minutes=utc_offset)),name,f'This hub has no time zone data for {tz}, so times follow {name} all year'
 return datetime.timezone.utc,'UTC',''
def _next(p,zone,after,prev=None):
 """The first time after `after` that the schedule names. An interval keeps its rhythm from `prev` (the last planned time) when it has one."""
 if p[0]=='': return None
 if p[0]=='every':
  step=p[1]*60
  if prev is None or prev>after: return after+step
  return prev+step*(int((after-prev)//step)+1)
 _,days,hour,minute=p
 day=datetime.datetime.fromtimestamp(after,zone).date()
 for k in range(9):
  d=day+datetime.timedelta(days=k)
  if d.weekday() not in days: continue
  t=datetime.datetime(d.year,d.month,d.day,hour,minute,tzinfo=zone).timestamp()
  if t>after: return t
 return None
def _when(p,zone_name):
 if p[0]=='': return 'Only when you send it'
 if p[0]=='every':
  n=p[1]; unit=(n//1440,'day') if n%1440==0 else (n//60,'hour') if n%60==0 else (n,'minute')
  return 'Every '+(unit[1] if unit[0]==1 else f'{unit[0]} {unit[1]}s')
 days=p[1]; at=f'{p[2]:02d}:{p[3]:02d}'
 word={DAY_SETS['daily']:'Every day',DAY_SETS['weekdays']:'Weekdays',DAY_SETS['weekends']:'Weekends'}.get(days) or ', '.join(DAY_NAMES[d] for d in days)
 return f'{word} at {at} ({zone_name})'

# ---- views -------------------------------------------------------------------------------------------------------------------------------
def _run_view(c,r):
 d=dict(id=r['id'],at=r['at'],how=r['how'],outcome=r['outcome'],detail=r['detail'],handoff=r['handoff'],status=r['outcome'],reply='',claimed_label='',finished=None)
 m=SKIPPED_RE.fullmatch(r['detail']) if r['outcome']=='skipped' else None
 if m: d['skips']=int(m.group(1) or 1)   # 1.238.0: this row stands for so many
 if r['handoff']:
  h=c.execute('SELECT status,reply,claimed_by,finished,created FROM prompt_handoffs WHERE id=?',(r['handoff'],)).fetchone()
  if not h: d['status']='gone'   # quick tasks are kept 30 days
  else:
   d['status']='expired' if h['status'] in WAITING and h['created']<time.time()-HANDOFF_DAYS*86400 else h['status']
   d.update(reply=_cut(h['reply'] or '',RUN_REPLY),reply_length=len(h['reply'] or ''),claimed_label=_label(c,h['claimed_by']) if h['claimed_by'] else '',finished=h['finished'])
 return d
def _target_text(c,target):
 if AUTO_RE.fullmatch(target or ''): return 'Auto'+(': needs '+target.split(':',1)[1] if ':' in target else ' (the hub picks)')
 try: return _target_label(c,target)
 except Exception: return target
def _view(c,r):
 p=_parse(r['schedule']); _,zone_name,note=_zone(r['tz'],r['utc_offset'])
 last=c.execute('SELECT * FROM routine_runs WHERE routine=? ORDER BY id DESC LIMIT 1',(r['id'],)).fetchone()
 runs=c.execute('SELECT count(*) FROM routine_runs WHERE routine=?',(r['id'],)).fetchone()[0]
 d=dict(id=r['id'],name=r['name'],prompt=r['prompt'],to=r['target'],to_label=_target_text(c,r['target']),agent=r['agent'],schedule=r['schedule'],
  tz=r['tz'],utc_offset=r['utc_offset'],enabled=bool(r['enabled']),created=r['created'],updated=r['updated'],
  next_run=r['next_run'] if r['enabled'] and p[0] else None,when=_when(p,zone_name),runs=runs,last_run=_run_view(c,last) if last else None)
 d['plan']=dict(kind=p[0],minutes=p[1] if p[0]=='every' else None,days=[DAYS[x] for x in p[1]] if p[0]=='at' else [],at=f'{p[2]:02d}:{p[3]:02d}' if p[0]=='at' else '')
 if note: d['note']=note
 for fn in VIEWS: d.update(fn(c,r))
 return d
def _get(c,routine_id):
 r=c.execute('SELECT * FROM routines WHERE id=?',(routine_id,)).fetchone() if isinstance(routine_id,str) and routine_id else None
 if not r: raise ValueError('No such routine')
 return r

# ---- the owner's operations (portal) -------------------------------------------------------------------------------------------------------
def routines_list():
 """Admin: every routine and saved prompt, with its schedule in words, next run, last run (its status and the start of the answer) and limits."""
 with connect() as c:
  rows=c.execute('SELECT * FROM routines ORDER BY enabled DESC,lower(name),id').fetchall()
  return dict(routines=[_view(c,r) for r in rows],now=time.time(),limits=dict(max=MAX_ROUTINES,every_minutes=[EVERY_MIN,EVERY_MAX],prompt=PROMPT_MAX,name=NAME_MAX))
def routine_save(id: str='',name: str='',prompt: str='',to: str='',agent: str='',schedule: str='',tz: str='',utc_offset=None,enabled: bool=True,recipe: dict | None=None):
 """Admin: add a routine (no id) or change one. `to` is where each run goes (a computer, client or app by name or id, "auto" or
 "auto:tag,tag", or empty for whoever takes it first); computers and keys are stored by id, so renaming one keeps the routine.
 `schedule`: empty for a saved prompt you send yourself, "every 30m" / "every 6h" (15 minutes to 7 days), or "daily 02:00",
 "weekdays 07:30", "weekends 09:00", "mon,thu 18:00". `tz` is an IANA zone such as America/Chicago; `utc_offset` (minutes east of UTC) is
 used where this hub has no time zone data. A changed schedule or a routine turned back on counts from now.
 recipe (1.150.0, docs/recipes.md): an automation recipe for the routine ({kind, project, trigger, paths, exclude, role, approval,
 destination, output, max_day, quiet}); {} or kind "" removes it, and leaving it out keeps the routine's recipe as it is. A recipe needs no
 prompt: the prompt is added to it as extra instructions."""
 if not isinstance(name,str) or not name.strip() or len(name.strip())>NAME_MAX: raise ValueError(f'A routine needs a name of up to {NAME_MAX} characters')
 if not isinstance(prompt,str): raise ValueError('The prompt is empty')
 if recipe is not None and not isinstance(recipe,dict): raise ValueError('recipe: an object with kind and project, or {} to remove it')
 if len(prompt)>PROMPT_MAX: raise ValueError(f'The prompt is limited to {PROMPT_MAX} characters')
 if not isinstance(agent,str) or (agent.strip() and not NAME_RE.fullmatch(agent.strip())): raise ValueError('agent must be a short name such as codex')
 if not isinstance(enabled,bool): raise ValueError('enabled is true or false')
 if not isinstance(tz,str) or (tz and not TZ_RE.fullmatch(tz)): raise ValueError('tz is a time zone name such as Europe/Berlin or America/New_York')
 if utc_offset=='': utc_offset=None
 if utc_offset is not None and (isinstance(utc_offset,bool) or not isinstance(utc_offset,int) or not -14*60<=utc_offset<=14*60): raise ValueError('utc_offset is minutes east of UTC, from -840 to 840')
 if not isinstance(to,str): raise ValueError('Invalid target')
 p=_parse(schedule); agent=agent.strip(); now=time.time()
 if tz and tz.upper()!='UTC':
  zone,_,note=_zone(tz,utc_offset)
  if zone is datetime.timezone.utc or (note and _tzdata()): raise ValueError('Unknown time zone: '+tz)
 found=secret_gate('handoffs','web',dict(prompt=prompt)) if prompt.strip() else {}   # the owner's own routine: warned only (hubstore/secret_checks.py)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  needs=_auto(to)
  target=('auto'+(':'+','.join(needs) if needs else '')) if needs is not None else _target(c,to,'web')   # stored resolved, so a rename keeps it
  old=c.execute('SELECT * FROM routines WHERE id=?',(id,)).fetchone() if id else None
  if id and not old: raise ValueError('No such routine')
  if not prompt.strip() and not any(fn(c,id,recipe) for fn in PROMPTLESS): raise ValueError('The prompt is empty')
  canon=_canon(p); zone=_zone(tz,utc_offset)[0]
  if old and old['enabled'] and enabled and old['schedule']==canon and old['tz']==tz and old['utc_offset']==utc_offset and old['next_run']: nxt=old['next_run']
  else: nxt=_next(p,zone,now) if enabled else None
  if old:
   c.execute('UPDATE routines SET name=?,prompt=?,target=?,agent=?,schedule=?,tz=?,utc_offset=?,enabled=?,updated=?,next_run=? WHERE id=?',
    (name.strip(),prompt,target,agent,canon,tz,utc_offset,int(enabled),now,nxt,id))
  else:
   if c.execute('SELECT count(*) FROM routines').fetchone()[0]>=MAX_ROUTINES: raise ValueError(f'A hub keeps up to {MAX_ROUTINES} routines: delete one first')
   id=secrets.token_hex(6)
   c.execute('INSERT INTO routines(id,name,prompt,target,agent,schedule,tz,utc_offset,enabled,created,updated,next_run) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
    (id,name.strip(),prompt,target,agent,canon,tz,utc_offset,int(enabled),now,now,nxt))
  for fn in SAVERS: fn(c,id,recipe,target,enabled)
  return with_secrets(_view(c,_get(c,id)),found)
def routine_delete(id: str,undo: bool=False):
 """Admin: delete a routine and its list of runs. Quick tasks it already sent stay in the quick tasks list. undo (hub 1.214.0, the portal's
 Undo; hubstore/undo.py): keep the routine, its runs and its recipe for an hour and answer with `undo`, the value undo_restore takes to
 bring it back as it was (same id, schedule, next run and runs)."""
 if not isinstance(undo,bool): raise ValueError('undo must be true or false')
 token=''
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_get(c,id)
  if undo: token=undo_keep(c,'routine',r['name'],dict(routine=dict(r),tables={t:undo_rows(c,t,f'{col}=?',(id,)) for t,col in UNDO_TABLES}),who='web')
  for fn in DELETES: fn(c,id)
  c.execute('DELETE FROM routine_runs WHERE routine=?',(id,)); c.execute('DELETE FROM routines WHERE id=?',(id,))
 return {'deleted':True,'undo':token,'name':r['name']} if token else {'deleted':True}
def _routine_restore(c,p,ctx,row):
 """Undo of a delete (hubstore/undo.py): the routine and the rows that went with it, as they were. A time it missed meanwhile runs once."""
 r=p['routine']
 if c.execute('SELECT 1 FROM routines WHERE id=?',(r['id'],)).fetchone(): raise ValueError('it is already back')
 if c.execute('SELECT count(*) FROM routines').fetchone()[0]>=MAX_ROUTINES: raise ValueError(f'a hub keeps up to {MAX_ROUTINES} routines: delete one first')
 known={t for t,_ in UNDO_TABLES}
 undo_put(c,'routines',r)
 for t,rows in (p.get('tables') or {}).items():
  if t not in known: continue   # a table of a module this hub no longer loads
  for x in rows: undo_put(c,t,x)
undo_kind('routine',_routine_restore,owner=True,noun=('routine','routines'))
def routine_runs(id: str,limit: int=20):
 """Admin: a routine's runs, newest first: when, how (schedule or send now), the quick task's status, who took it, and the start of the answer."""
 with connect() as c:
  _get(c,id)
  return [_run_view(c,r) for r in c.execute('SELECT * FROM routine_runs WHERE routine=? ORDER BY id DESC LIMIT ?',(id,max(1,min(int(limit),RUNS_KEEP)))).fetchall()]
def routine_run(id: str):
 """Admin: send a routine now (Send now on a saved prompt), whether or not it has a schedule or is turned on. Its schedule is unchanged."""
 with connect() as c: r=_get(c,id)
 return _send(r,'now',time.time())

def routine_run_rule(id: str,now=None):
 """1.233.0 (hubstore/event_rules.py): an event rule runs this routine now, by itself. The run's how is 'rule', so no rule runs on what comes of
 it. Skipped while the routine's previous run still waits or runs, as a scheduled run is."""
 now=now or time.time()
 with connect() as c: r=_get(c,id); busy=_busy(c,id,now)
 return dict(routine=id,outcome='skipped',detail='its previous run had not finished') if busy else _send(r,'rule',now)

def _send(r,how,now):
 """One run: the routine's prompt as a quick task from the web portal, recorded in its runs (a refusal is recorded as failed, not raised).
 A routine with a recipe runs the recipe instead (hubstore/recipes.py)."""
 for fn in SENDERS:
  got=fn(r,how,now)
  if got is not None: return got
 try:
  from hubstore.thinking import think_routine
  h=think_routine(r['prompt'],r['target'],r['agent']) or prompt_handoff_create('web',r['prompt'],r['target'],r['agent'])   # 1.268.0: with the step the rule gives routines, if any
  outcome,handoff,detail='sent',h['id'],h.get('warning') or ''
 except (ValueError,PermissionError) as e:   # gone, or its inbox does not take work from the portal
  outcome,handoff,detail='failed','',str(e)
  from hubstore.audit_trail import audit_trail_problem, audit_trail_reason
  audit_trail_problem('routine_failed',audit_trail_reason(e)[0],'routine',detail,key='web',target=r['name'] if 'name' in r.keys() else r['id'],agent=r['agent'] or '',
   key_label='Routine',via='routine',detail=dict(routine=r['id'],how=how,sent_to=r['target'] or ''))   # 1.83.0
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM routines WHERE id=?',(r['id'],)).fetchone(): return dict(routine=r['id'],outcome=outcome,handoff=handoff,detail=detail)   # deleted meanwhile
  n=c.execute('INSERT INTO routine_runs(routine,at,how,outcome,handoff,detail) VALUES(?,?,?,?,?,?)',(r['id'],now,how,outcome,handoff,detail)).lastrowid
  _trim(c,r['id'])
  return dict(_run_view(c,c.execute('SELECT * FROM routine_runs WHERE id=?',(n,)).fetchone()),routine=r['id'])
def _trim(c,routine_id):
 """Keep the newest RUNS_KEEP runs, and always the newest one sent (hub 1.238.0): _busy goes by it, and with it gone an offline computer got
 another copy each time."""
 c.execute("DELETE FROM routine_runs WHERE routine=? AND id<=(SELECT id FROM routine_runs WHERE routine=? ORDER BY id DESC LIMIT 1 OFFSET ?) "
           "AND id<>(SELECT COALESCE(max(id),0) FROM routine_runs WHERE routine=? AND outcome='sent')",(routine_id,routine_id,RUNS_KEEP,routine_id))
def _skipped(r,now):
 """Record a scheduled run skipped because the last one is not over: one row for all in a row (hub 1.238.0). Returns how many there are now."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); last=c.execute('SELECT id,outcome,detail FROM routine_runs WHERE routine=? ORDER BY id DESC LIMIT 1',(r['id'],)).fetchone()
  if not c.execute('SELECT 1 FROM routines WHERE id=?',(r['id'],)).fetchone(): return 0   # deleted meanwhile
  m=SKIPPED_RE.fullmatch(last['detail']) if last and last['outcome']=='skipped' else None
  if m:
   n=int(m.group(1) or 1)+1; c.execute('UPDATE routine_runs SET at=?,detail=? WHERE id=?',(now,SKIPPED_MANY%n,last['id'])); return n
  c.execute('INSERT INTO routine_runs(routine,at,how,outcome,detail) VALUES(?,?,?,?,?)',(r['id'],now,'schedule','skipped',SKIPPED)); _trim(c,r['id'])
 return 1
def _stuck_words(c,r):
 """Why a routine is skipped again and again: where its last run is, in words."""
 h=c.execute("SELECT h.status,h.created,h.claimed_by FROM routine_runs x JOIN prompt_handoffs h ON h.id=x.handoff WHERE x.routine=? AND x.outcome='sent' ORDER BY x.id DESC LIMIT 1",(r['id'],)).fetchone()
 where=_target_text(c,r['target']) if r['target'] else 'any computer'; by=_label(c,h['claimed_by']) if h and h['claimed_by'] else ''
 since=time.strftime('%Y-%m-%d %H:%M UTC',time.gmtime(h['created'])) if h else ''
 return (f'its run of {since} is still marked as running on {by or where}' if h and h['status']=='claimed' else f'its run of {since} still waits for {where}')+', so the next ones are skipped until it ends (Connect devices, Routines)'
def _skipped_twice(r):
 """Hub 1.238.0: skipped twice in a row, a routine stands still until its last run is over: once for all skips in a row, in the audit trail (and
 while it lasts among the hub's alerts, routine_alerts). It used to stop without a word when a computer lost power during a run."""
 with connect() as c: why='Skipped twice in a row: '+_stuck_words(c,r)
 from hubstore.audit_trail import audit_trail_problem
 audit_trail_problem('routine_failed','failed','routine',why,key='web',target=r['name'],agent=r['agent'] or '',key_label='Routine',via='routine',detail=dict(routine=r['id'],how='schedule',sent_to=r['target'] or ''))
ROUTINE_STUCK='routine-skipped:'
def routine_alerts(c):
 """For the hub's alerts (hubstore/alerts.py): the scheduled routines that are on, were skipped at least twice in a row and
 still wait for their last run: (id, level, text)."""
 out=[]
 for r in c.execute("SELECT * FROM routines t WHERE enabled=1 AND schedule!='' AND EXISTS(SELECT 1 FROM routine_runs x WHERE x.routine=t.id AND x.outcome='skipped' AND x.detail LIKE ? AND x.id=(SELECT max(y.id) FROM routine_runs y WHERE y.routine=t.id)) ORDER BY lower(name)",(SKIPPED_LIKE,)).fetchall():
  if _busy(c,r['id'],time.time()): out.append((ROUTINE_STUCK+r['id'],'warn',f"The routine \"{_cut(r['name'],80)}\" was skipped twice or more in a row: {_stuck_words(c,r)}"))
 return out
def _busy(c,routine_id,now):
 """Whether the routine's last sent run is still waiting or running (not expired, and not sent to a key that has since been removed)."""
 h=c.execute("SELECT h.status,h.created,h.to_device FROM routine_runs r JOIN prompt_handoffs h ON h.id=r.handoff WHERE r.routine=? AND r.outcome='sent' ORDER BY r.id DESC LIMIT 1",(routine_id,)).fetchone()
 if not h or h['status'] not in WAITING or h['created']<now-HANDOFF_DAYS*86400: return False
 key=h['to_device']
 return not key or key=='route' or key.startswith(('pc-','label:')) or bool(c.execute('SELECT 1 FROM tokens WHERE id=?',(key,)).fetchone())
def routines_tick(now=None):
 """Background (every 30 s): send the routines that are due. Each due routine's next time is moved on first, in one transaction, so a run is
 never sent twice; a time missed while the hub was down runs once. Returns the runs it made."""
 now=now or time.time(); due=[]; extra=[]
 for fn in TICKS:   # recipes a save, a failed check or a retry made due, and their answers (hubstore/recipes.py)
  try: extra+=fn(now)
  except Exception: pass
 with connect() as c:
  if not c.execute("SELECT 1 FROM routines WHERE enabled=1 AND schedule!='' AND next_run<=? LIMIT 1",(now,)).fetchone(): return extra   # the usual case: a read, no lock
  c.execute('BEGIN IMMEDIATE')
  for r in c.execute("SELECT * FROM routines WHERE enabled=1 AND schedule!='' AND next_run IS NOT NULL AND next_run<=?",(now,)).fetchall():
   try: p=_parse(r['schedule']); zone=_zone(r['tz'],r['utc_offset'])[0]
   except ValueError: c.execute('UPDATE routines SET next_run=NULL WHERE id=?',(r['id'],)); continue
   c.execute('UPDATE routines SET next_run=? WHERE id=?',(_next(p,zone,now,r['next_run']),r['id']))
   due.append((r,_busy(c,r['id'],now)))
 out=[]
 for r,busy in due:
  if not busy: out.append(_send(r,'schedule',now)); continue
  if _skipped(r,now)==2: _skipped_twice(r)
  out.append(dict(routine=r['id'],outcome='skipped'))
 return extra+out
def routine_names(handoff_ids):
 """The routine that sent each of these quick tasks, by handoff id (for the quick tasks list)."""
 ids=[i for i in handoff_ids if isinstance(i,str)][:500]
 if not ids: return {}
 with connect() as c:
  return {r[0]:r[1] for r in c.execute(f"SELECT r.handoff,t.name FROM routine_runs r JOIN routines t ON t.id=r.routine WHERE r.handoff IN ({','.join('?'*len(ids))})",ids)}
