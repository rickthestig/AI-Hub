"""Scheduled tests on a pinned revision (hub 1.167.0 with client aihub-1.84.0; MAINT-TEST, the first of the four requested priorities in the
next delivery sequence, docs/orchestration-roadmap.md; docs/scheduled-tests.md).

A project's owner picks one of the project's tests and has a Docker host run it on a schedule, also on days with no save, on the newest revision
at that time, pinned so a save during the run changes nothing about what was tested:

- What runs. A computer check (docs/live-checks.md): a named list of commands the computer itself keeps in its own agent.json (`aihub.py checks
  add tests "python3 -m pytest -q"`). The hub only names the check, never sends a command. maint_tests_inventory lists the checks the project
  already has, the Git workflows it carries (so a schedule does not double a CI job) and the computers that may run it.
- Where. One to three computers in order (host policy "first online": the first that checked in within ONLINE seconds and still holds the
  project). In a container of an image the owner names (no Docker socket, no network unless allowed, no project secrets, all capabilities
  dropped), or directly in a temporary folder when no image is named (a note says it is not isolated). The image is resolved to its digest
  before the run and the digest is recorded with the result.
- Consent. A schedule is saved only with approve=true, after maint_tests_preview showed the next three runs, the computers, image, network
  and any overlapping CI job. Its consent covers the check's name, the computers, the image, the network choice and the time limit; the
  commands themselves are bound at the first run (their fingerprint, reported by the computer) and a later run whose commands differ is not
  run: the schedule pauses for review. A computer that loses the project pauses it too.
- When. The routines' schedule words ("daily 02:00", "weekdays 07:30", "every 6h", 2 to 7 days), in an IANA time zone. Each occurrence is
  recorded before anything is sent, keyed by the schedule and its intended time, so a replayed tick, a restart or a second hub thread never
  makes a second run. A time the hub missed (it was down, or its clock jumped) is recorded as missed; missed "once" (the default) still runs
  the newest missed one when the hub is back within a day, missed "skip" waits for the next time.
- Results. passed, failed (the test failed), timed_out, infra (the host, Docker, the image, the download or the client failed), skipped (the
  computer has no such check, or the previous run still runs), missed (no host online, or the host did not pick it up before CLAIM_WAIT or the
  next run) and cancelled. Each names the revision it tested, the image digest, how long it took and the end of its output (redacted, cut).
  A revision saved during the run is named, never tested by that run. These results are kept in their own tables: they never change the
  checks before going live or a deploy.
- The report (maint_tests_get): per schedule its last verified revision (the newest that passed), the result's age, its duration, the next run
  and the next action. Turning a schedule off keeps its history; nothing here deletes results but the RUNS_KEEP limit per schedule.

New tables only; plain SQL (SQLite and PostgreSQL)."""
import datetime, hashlib, json, re, secrets, threading, time
from hubstore import tasks as _tasks
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _label, project
from hubstore.routines import _canon, _next, _parse, _when, _zone, TZ_RE
from hubstore.settings import NAME_RE

MT_MAX=10                 # schedules per project
MT_HOSTS=3
MT_TIMEOUT=(1,240,30)     # minutes a run may take (low, high, default)
MT_MISSED=('once','skip')
MT_STATES=('on','paused','off')
EVERY_MIN=120             # a scheduled test runs at most every 2 hours
ONLINE=10*60              # a computer that checked in this recently counts as online
CLAIM_WAIT=15*60          # a run nobody picked up after this long was missed (the computer is off)
GRACE=15*60               # after its time limit, a run a computer claimed but never answered is an infrastructure failure
LATE=15*60                # an occurrence the hub sees later than this after its time was missed
CATCHUP=24*3600           # missed "once": the newest missed time still runs when it is at most this old
MISSED_KEEP=20            # at most this many missed times recorded at once (a long outage or a clock jump)
RUNS_KEEP=200             # results kept per schedule
OUTPUT_KEEP=6000
IMAGE_RE=re.compile(r'[a-z0-9][a-z0-9._/:@-]{0,199}')
OUTCOMES=('passed','failed','timed_out','infra','skipped','missed','cancelled')
REPAIR_HOWS=('reproduce','verify_test','verify_suite','bisect','contract','merge','repro','fixture','release')   # runs a repair asks for (hubstore/maint_fix.py, hub 1.168.0): kept out of the schedule's own report
SIDE_HOWS=REPAIR_HOWS   # 1.176.0: and the runs a search for the breaking revision asks for (hubstore/regress_bisect.py): none is the schedule's own
OUTCOME_WORDS=dict(passed='Passed',failed='Test failed',timed_out='Timed out',infra='Infrastructure failure',skipped='Skipped',missed='Missed',
                   cancelled='Cancelled',planned='Planned',dispatched='Waiting for the computer',running='Running')
REPORT_RE=re.compile(r'^Maintenance test: (\{.*\})\s*$',re.M)
WAKE=threading.Event()
_TICK=threading.Lock()

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS mt_schedules(id TEXT PRIMARY KEY,project TEXT NOT NULL,name TEXT NOT NULL,check_name TEXT NOT NULL,hosts TEXT NOT NULL,
  schedule TEXT NOT NULL,tz TEXT NOT NULL DEFAULT '',utc_offset INTEGER,timeout INTEGER NOT NULL,missed TEXT NOT NULL DEFAULT 'once',
  network INTEGER NOT NULL DEFAULT 0,image TEXT NOT NULL DEFAULT '',state TEXT NOT NULL DEFAULT 'on',reason TEXT NOT NULL DEFAULT '',
  consent TEXT NOT NULL DEFAULT '',commands_fp TEXT NOT NULL DEFAULT '',last_planned REAL,created REAL NOT NULL,updated REAL NOT NULL,
  by TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS mt_schedules_project ON mt_schedules(project);
 CREATE TABLE IF NOT EXISTS mt_runs(id TEXT PRIMARY KEY,schedule TEXT NOT NULL,project TEXT NOT NULL,occurrence REAL NOT NULL,how TEXT NOT NULL DEFAULT 'schedule',
  revision INTEGER NOT NULL DEFAULT 0,device TEXT NOT NULL DEFAULT '',task TEXT NOT NULL DEFAULT '',state TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',
  image_digest TEXT NOT NULL DEFAULT '',commands_fp TEXT NOT NULL DEFAULT '',output TEXT NOT NULL DEFAULT '',newer INTEGER,
  created REAL NOT NULL,started REAL,finished REAL,seconds REAL,UNIQUE(schedule,occurrence));
 CREATE INDEX IF NOT EXISTS mt_runs_schedule ON mt_runs(schedule,occurrence);
 ''')

# ---- settings ------------------------------------------------------------------------------------------------------------------------------
def _clean(c,pid,given,old=None):
 """A schedule as stored, from what the owner sent. ValueError with a plain reason otherwise."""
 if not isinstance(given,dict): raise ValueError('schedule must be an object')
 g=dict(old or {}); g.update({k:v for k,v in given.items() if v is not None})
 name=' '.join(str(g.get('name') or g.get('check_name') or '').split())[:60]
 check=str(g.get('check_name') or '').strip()
 if not check or not NAME_RE.fullmatch(check): raise ValueError('check_name is the name of a computer check (letters, digits, dot, dash, underscore), as in `aihub.py checks add tests "COMMAND"`')
 hosts=g.get('hosts')
 if isinstance(hosts,str): hosts=[h for h in hosts.split(',') if h.strip()]
 if not isinstance(hosts,list) or not 1<=len(hosts)<=MT_HOSTS: raise ValueError(f'hosts is a list of 1 to {MT_HOSTS} computers, in the order to try them')
 hosts=[str(h).strip() for h in hosts]
 for h in hosts:
  if not c.execute('SELECT 1 FROM tokens WHERE id=?',(h,)).fetchone(): raise ValueError('No such computer: '+h)
  if not mt_holds(c,h,pid): raise ValueError(f'{_label(c,h)} does not hold this project: grant it access in the project\'s Settings tab, or make it the project\'s home (aihub.py link there)')
 if len(set(hosts))!=len(hosts): raise ValueError('A computer is named twice')
 p=_parse(str(g.get('schedule') or ''))
 if p[0]=='': raise ValueError('A scheduled test needs a schedule, such as "daily 02:00" or "every 12h"')
 if p[0]=='every' and p[1]<EVERY_MIN: raise ValueError(f'A scheduled test runs at most every {EVERY_MIN//60} hours')
 tz=str(g.get('tz') or '')
 if tz and not TZ_RE.fullmatch(tz): raise ValueError('tz is a time zone name such as Europe/Berlin or America/New_York')
 off=g.get('utc_offset')
 if off is not None and (not isinstance(off,int) or isinstance(off,bool) or not -14*60<=off<=14*60): raise ValueError('utc_offset is minutes east of UTC')
 lo,hi,dflt=MT_TIMEOUT
 timeout=g.get('timeout',dflt)
 if not isinstance(timeout,int) or isinstance(timeout,bool) or not lo<=timeout<=hi: raise ValueError(f'timeout is {lo} to {hi} minutes')
 missed=g.get('missed') or 'once'
 if missed not in MT_MISSED: raise ValueError('missed is once (run the newest missed time when back) or skip')
 image=str(g.get('image') or '').strip()
 if image and (not IMAGE_RE.fullmatch(image) or '..' in image): raise ValueError('image is a Docker image reference such as python:3.12-slim (lower case)')
 network=bool(g.get('network'))
 return dict(name=name or check,check_name=check,hosts=hosts,schedule=_canon(p),tz=tz,utc_offset=off,timeout=timeout,missed=missed,image=image,network=network)
def _consent(s):
 """What the owner's approval covers. A change to any of it needs a new approval (and resets the bound commands)."""
 return hashlib.sha256(json.dumps([s['check_name'],s['hosts'],s['image'],bool(s['network']),s['timeout']],separators=(',',':')).encode()).hexdigest()[:24]
def _row(r):
 d=dict(r); d['hosts']=json.loads(d['hosts']); d['network']=bool(d['network']); return d

# ---- when ----------------------------------------------------------------------------------------------------------------------------------
def _occurrences(s,after,until,limit=200):
 """The schedule's times after `after` up to `until` (inclusive), oldest first."""
 p=_parse(s['schedule']); zone=_zone(s['tz'],s['utc_offset'])[0]
 out=[]; prev=s.get('last_planned'); t=after
 while len(out)<limit:
  t=_next(p,zone,t,prev)
  if t is None or t>until: break
  out.append(t); prev=t
 return out
def _iso(t,s):
 zone,name,_=_zone(s['tz'],s['utc_offset'])
 return datetime.datetime.fromtimestamp(t,zone).strftime('%a %Y-%m-%d %H:%M ')+name

# ---- what the project already has ----------------------------------------------------------------------------------------------------------
def _workflows(c,pid):
 """The project's own CI: GitHub workflows and a GitLab pipeline, with their triggers and cron lines (read from the newest revision)."""
 from hubstore.lookups import _manifest
 from hubstore.live_checks import _text_of
 rev=project(c,pid)['revision']
 try: files=_manifest(c,pid,rev) if rev else {}
 except ValueError: return []
 out=[]
 for path,h in sorted(files.items()):
  if not (re.fullmatch(r'\.github/workflows/[^/]+\.ya?ml',path) or path in ('.gitlab-ci.yml','.gitlab-ci.yaml')): continue
  try: text=_text_of(c,h,[1<<20]) or ''
  except Exception: text=''
  crons=re.findall(r'''cron:\s*['"]?([^'"\n#]+?)['"]?\s*(?:#.*)?$''',text,re.M)
  name=(re.search(r'^name:\s*(.+)$',text,re.M) or [None,path.rsplit('/',1)[-1]])[1]
  triggers=sorted({t for t in ('push','pull_request','schedule','workflow_dispatch','merge_request') if re.search(r'(^|\s|\[|,)'+t+r'\b',text)})
  out.append(dict(path=path,name=_cut(str(name).strip().strip('"\''),80),triggers=triggers,crons=[x.strip() for x in crons][:5]))
 return out
def _cron_field(f,lo,hi):
 vals=set()
 for part in f.split(','):
  step=1
  if '/' in part: part,st=part.split('/',1); step=max(1,int(st))
  if part in ('*',''): a,b=lo,hi
  elif '-' in part: a,b=(int(x) for x in part.split('-',1))
  else: a=b=int(part)
  vals.update(range(a,b+1,step))
 return vals
def _cron_hits(expr,start,end):
 """UTC minutes in [start, end) that a five-field cron line (GitHub's, always UTC) names; [] for a line it cannot read."""
 try:
  mi,ho,dm,mo,dw=expr.split()
  M,H,D,MO=_cron_field(mi,0,59),_cron_field(ho,0,23),_cron_field(dm,1,31),_cron_field(mo,1,12)
  W={x%7 for x in _cron_field(dw.replace('7','0'),0,6)}
 except Exception: return []
 hits=[]; t=int(start//60)*60
 while t<end and len(hits)<3:
  d=datetime.datetime.fromtimestamp(t,datetime.timezone.utc)
  if d.minute in M and d.hour in H and d.month in MO and (d.day in D or dm=='*') and ((d.weekday()+1)%7 in W or dw=='*'): hits.append(t)
  t+=60
 return hits
def _overlaps(c,pid,s,times):
 """CI jobs and other scheduled tests that would run while one of these times runs (its time limit as the window)."""
 window=s['timeout']*60; out=[]
 for w in _workflows(c,pid):
  for cron in w['crons']:
   for t in times:
    if _cron_hits(cron,t-window,t+window): out.append(f"{w['name']} ({w['path']}) runs on cron \"{cron}\" (UTC) near {_iso(t,s)}"); break
  if 'push' in w['triggers'] or 'pull_request' in w['triggers']:
   out.append(f"{w['name']} ({w['path']}) also tests on {' and '.join(x for x in ('push','pull_request') if x in w['triggers'])}: this schedule adds days without saves")
 for r in c.execute("SELECT * FROM mt_schedules WHERE project=? AND state='on' AND id<>?",(pid,s.get('id') or '')).fetchall():
  o=_row(r)
  if not set(o['hosts'])&set(s['hosts']): continue
  for t in times:
   if any(abs(x-t)<window for x in _occurrences(o,t-window-1,t+window,5)): out.append(f"Scheduled test {o['name']} runs on the same computer near {_iso(t,s)}"); break
 return out[:12]
def mt_holds(c,key,pid,owner=''):
 """1.329.0: whether a computer may be asked to test this project: it was let in by hand (a grant) or is the project's home, or it is an enrolled computer
 of the hub's owner whose key may use every project, as a key may unless the owner said otherwise. Only the first counted before, so a hub that never gave
 a grant found no computer at all. Another person's computer counts by a grant or as a home alone, but for work of that person's own (owner)."""
 if c.execute('SELECT 1 FROM grants WHERE device=? AND project=? UNION ALL SELECT 1 FROM homes WHERE device=? AND project=?',(key,pid,key,pid)).fetchone(): return True
 if key.startswith(('oc_','ps_')) or not c.execute('SELECT 1 FROM tokens WHERE id=? AND enrolled IS NOT NULL',(key,)).fetchone(): return False
 from hubstore.access import _readable
 from hubstore.users import _key_person
 if _key_person(c,key)!=owner: return False
 mine=_readable(c,key); return mine is None or pid in mine
def _hosts_view(c,pid,owner=''):
 now=time.time(); out=[]
 for r in c.execute('SELECT id,label,last_seen,info FROM tokens ORDER BY label').fetchall():
  if not mt_holds(c,r['id'],pid,owner): continue
  docker=None
  f=c.execute('SELECT report FROM deploy_found WHERE device=?',(r['id'],)).fetchone()
  if f:
   try: docker=bool(json.loads(f['report']).get('docker'))
   except ValueError: pass
  out.append(dict(key=r['id'],label=r['label'],online=bool(r['last_seen'] and now-r['last_seen']<=ONLINE),last_seen=r['last_seen'],docker=docker))
 return out
def maint_tests_inventory(project_id: str):
 """Admin: what a scheduled test can use in this project. checks: the computer checks the project names before going live, with their
 computer; seen: check names computers already ran for it; workflows: its Git CI files and their triggers; hosts: computers that hold the
 project, whether they are online and whether they reported Docker."""
 with connect() as c:
  project(c,project_id)
  from hubstore.live_checks import _effective
  checks=[dict(name=ch.get('check') or '',label=ch.get('name') or '',computer=ch.get('computer') or '') for _,ch in _effective(c,project_id) if ch['kind']=='computer']
  seen=sorted({r[0] for r in c.execute("SELECT name FROM tasks WHERE project=? AND kind='check'",(project_id,)) if r[0] and NAME_RE.fullmatch(r[0])})
  return dict(project=project_id,checks=checks,seen=seen,workflows=_workflows(c,project_id),hosts=_hosts_view(c,project_id),
              how='To add one, on a computer in the project folder: aihub.py checks add NAME "COMMAND". The hub never sends a command.')

def maint_tests_preview(project_id: str,schedule: dict):
 """Admin: what a schedule would do before it is turned on: the next three runs (in its time zone), the computers in order, image, network
 and time limit, the CI jobs and other scheduled tests it would overlap, and notes. Saves nothing."""
 with connect() as c:
  project(c,project_id)
  old=None
  if isinstance(schedule,dict) and schedule.get('id'):
   r=c.execute('SELECT * FROM mt_schedules WHERE id=? AND project=?',(schedule['id'],project_id)).fetchone()
   if not r: raise ValueError('No such scheduled test')
   old=_row(r)
  s=_clean(c,project_id,schedule,old); s['id']=(old or {}).get('id','')
  now=time.time(); s['last_planned']=None
  times=_occurrences(s,now,now+60*86400,3)
  hosts=_hosts_view(c,project_id); by={h['key']:h for h in hosts}
  notes=[]
  if not s['image']: notes.append('No image: the commands run directly on the computer, in a temporary folder, without a container. Name an image to isolate them.')
  else: notes.append(f"Runs in {s['image']} (pinned to its digest at each run), with {'network access' if s['network'] else 'no network'}, no Docker socket, no project secrets and all capabilities dropped.")
  for h in s['hosts']:
   x=by.get(h) or {}
   if not x.get('online'): notes.append(f"{_label(c,h)} is not online now: a run it cannot take is recorded as missed.")
   if s['image'] and x.get('docker') is False: notes.append(f"{_label(c,h)} reported no Docker: a containerized run fails there as an infrastructure failure.")
  if s['image'] and s['network']: notes.append('Network access lets the test reach the internet: allow it only for tests that need to download.')
  _,zone_name,znote=_zone(s['tz'],s['utc_offset'])
  if znote: notes.append(znote)
  return dict(schedule=dict(s,when=_when(_parse(s['schedule']),zone_name),consent=_consent(s)),next=[dict(at=t,local=_iso(t,s)) for t in times],
              hosts=[dict(key=h,label=_label(c,h),online=(by.get(h) or {}).get('online',False),docker=(by.get(h) or {}).get('docker')) for h in s['hosts']],
              overlaps=_overlaps(c,project_id,s,times),notes=notes,
              approves=f"Run check {s['check_name']} of this project {_when(_parse(s['schedule']),zone_name).lower()}, on "+', then '.join(_label(c,h) for h in s['hosts'])+
                       f", for at most {s['timeout']} minutes"+(f" in {s['image']}" if s['image'] else ' directly on the computer')+'.')

def maint_tests_set(project_id: str,schedule: dict,approve: bool=False,by: str='web'):
 """Admin: add a scheduled test, or change one (schedule.id). Without approve it only answers maint_tests_preview; with approve=true it saves
 and turns it on. A change to what the approval covers (check, computers, image, network, time limit) asks for the commands to be bound again
 at the next run. Changing only the times keeps them."""
 if approve is not True:
  return dict(maint_tests_preview(project_id,schedule),saved=False,needs_approve=True)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  project(c,project_id)
  old=None; sid=(schedule or {}).get('id') if isinstance(schedule,dict) else None
  if sid:
   r=c.execute('SELECT * FROM mt_schedules WHERE id=? AND project=?',(sid,project_id)).fetchone()
   if not r: raise ValueError('No such scheduled test')
   old=_row(r)
  elif c.execute('SELECT count(*) FROM mt_schedules WHERE project=?',(project_id,)).fetchone()[0]>=MT_MAX: raise ValueError(f'A project has at most {MT_MAX} scheduled tests')
  s=_clean(c,project_id,schedule,old); consent=_consent(s); now=time.time()
  if old:
   fp=old['commands_fp'] if old['consent']==consent else ''
   keep=old['last_planned'] if old['schedule']==s['schedule'] and old['tz']==s['tz'] else now
   c.execute('''UPDATE mt_schedules SET name=?,check_name=?,hosts=?,schedule=?,tz=?,utc_offset=?,timeout=?,missed=?,network=?,image=?,state='on',reason='',
                consent=?,commands_fp=?,last_planned=?,updated=?,by=? WHERE id=?''',
             (s['name'],s['check_name'],json.dumps(s['hosts']),s['schedule'],s['tz'],s['utc_offset'],s['timeout'],s['missed'],int(s['network']),s['image'],
              consent,fp,keep,now,str(by)[:64],sid))
  else:
   sid='mt_'+secrets.token_hex(8)
   c.execute('''INSERT INTO mt_schedules(id,project,name,check_name,hosts,schedule,tz,utc_offset,timeout,missed,network,image,state,consent,last_planned,created,updated,by)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'on',?,?,?,?,?)''',
             (sid,project_id,s['name'],s['check_name'],json.dumps(s['hosts']),s['schedule'],s['tz'],s['utc_offset'],s['timeout'],s['missed'],int(s['network']),s['image'],
              consent,now,now,now,str(by)[:64]))
 WAKE.set()
 return dict(maint_tests_get(project_id),saved=sid)

def maint_tests_state(project_id: str,id: str,state: str,by: str='web'):
 """Admin: turn a scheduled test on, pause it or turn it off. Off and paused keep every result. Turning on again after a pause for a changed
 definition accepts the computer's current commands (they are bound again at the next run)."""
 if state not in MT_STATES: raise ValueError('state is on, paused or off')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM mt_schedules WHERE id=? AND project=?',(id,project_id)).fetchone()
  if not r: raise ValueError('No such scheduled test')
  now=time.time()
  if state=='on':
   for h in json.loads(r['hosts']):
    if not mt_holds(c,h,project_id): raise ValueError(f'{_label(c,h)} no longer holds this project: change the computers first')
   fp=r['commands_fp'] if r['state']=='on' or not r['reason'].startswith('The commands') else ''
   c.execute("UPDATE mt_schedules SET state='on',reason='',commands_fp=?,last_planned=?,updated=?,by=? WHERE id=?",(fp,max(r['last_planned'] or 0,now),now,str(by)[:64],id))
  else:
   c.execute('UPDATE mt_schedules SET state=?,reason=?,updated=?,by=? WHERE id=?',(state,'Turned off' if state=='off' else 'Paused by hand',now,str(by)[:64],id))
   for x in c.execute("SELECT id,task FROM mt_runs WHERE schedule=? AND state IN ('planned','dispatched')",(id,)).fetchall():
    _finish(c,x['id'],'cancelled','The schedule was '+('turned off' if state=='off' else 'paused')+' before a computer took it',now)
    if x['task']: c.execute("UPDATE tasks SET status='skipped',finished=?,result=? WHERE id=? AND status IN ('pending','held')",(now,'The scheduled test was cancelled',x['task']))
 WAKE.set()
 return maint_tests_get(project_id)

def maint_tests_run_now(project_id: str,id: str,by: str='web'):
 """Admin: one run of a scheduled test now, on the newest revision, by its own rules (its computers, image, network and time limit)."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM mt_schedules WHERE id=? AND project=?',(id,project_id)).fetchone()
  if not r: raise ValueError('No such scheduled test')
  if r['state']!='on': raise ValueError('Turn the scheduled test on first ('+(r['reason'] or r['state'])+')')
  run=_plan(c,_row(r),time.time(),'now')
 WAKE.set()
 return dict(run=run,report=maint_tests_get(project_id))

# ---- runs ----------------------------------------------------------------------------------------------------------------------------------
def _finish(c,run_id,state,detail,now,**extra):
 sets=dict(state=state,detail=_cut(detail,500),finished=now); sets.update(extra)
 r=c.execute('SELECT started FROM mt_runs WHERE id=?',(run_id,)).fetchone()
 if r and r['started'] and 'seconds' not in sets: sets['seconds']=round(max(0,now-r['started']),1)
 c.execute('UPDATE mt_runs SET '+','.join(k+'=?' for k in sets)+' WHERE id=?',(*sets.values(),run_id))
def _insert(c,s,occurrence,how,now,state='planned',detail=''):
 rid='mtr_'+secrets.token_hex(8)
 got=c.execute('INSERT INTO mt_runs(id,schedule,project,occurrence,how,state,detail,created) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(schedule,occurrence) DO NOTHING',
               (rid,s['id'],s['project'],occurrence,how,state,_cut(detail,500),now)).rowcount
 if state!='planned' and got: c.execute('UPDATE mt_runs SET finished=? WHERE id=?',(now,rid))
 return rid if got else None
def _pick_host(c,s,now):
 """The first computer of the schedule that is online and still holds the project; with why the others were not."""
 why=[]; sleeps=[]
 for h in s['hosts']:
  t=c.execute('SELECT last_seen FROM tokens WHERE id=?',(h,)).fetchone()
  if not t: why.append(f'{h} is gone'); continue
  if not mt_holds(c,h,s['project']): why.append(f'{_label(c,h)} no longer holds the project'); continue
  if not t['last_seen'] or now-t['last_seen']>ONLINE:
   ago='never checked in' if not t['last_seen'] else f"last checked in {int((now-t['last_seen'])//60)} minutes ago"
   why.append(f'{_label(c,h)} is offline ({ago})'); sleeps.append(h); continue
  return h,why
 from hubstore.wake_up import wake_can   # 1.258.0: none is on, but the owner lets the hub wake one when work waits: it goes there, and CLAIM_WAIT is long enough for all three signals
 for h in sleeps:
  if wake_can(c,h,now): return h,why+['the hub wakes it for this']
 return None,why
def _plan(c,s,occurrence,how,now=None,revision=None,overlay=None,check=None,commands=None,extra=None):
 """Record one occurrence and send it to a computer, inside the caller's transaction. Returns the run's id, or None when that occurrence
 already exists (a replayed tick). A repair's run (hub 1.168.0) names its own revision, an overlay of changed files ({path: hash or None},
 readable by that computer only) and the check to run, and never displaces the schedule's own runs."""
 now=now or time.time()
 repair=how in REPAIR_HOWS
 busy=[] if repair else c.execute("SELECT id,state,task FROM mt_runs WHERE schedule=? AND state IN ('planned','dispatched','running') AND how NOT IN ('reproduce','verify_test','verify_suite','bisect','contract','merge','repro','fixture','release') ORDER BY occurrence",(s['id'],)).fetchall()
 if any(b['state']=='running' for b in busy):
  return _insert(c,s,occurrence,how,now,'skipped','The previous run of this test was still running')
 rid=_insert(c,s,occurrence,how,now)
 if not rid: return None
 for b in busy:   # the computer never took the earlier one: it was missed, and only the newest is sent
  _finish(c,b['id'],'missed','The computer did not pick it up before the next run (is it off?)',now)
  if b['task']: c.execute("UPDATE tasks SET status='skipped',finished=?,result=? WHERE id=? AND status IN ('pending','held')",(now,'Replaced by a newer scheduled test',b['task']))
 host,why=_pick_host(c,s,now)
 if not host:
  _finish(c,rid,'missed','No computer could take it: '+'; '.join(why),now)
  if any('no longer holds' in w for w in why) and all(('no longer holds' in w or 'is gone' in w) for w in why):
   c.execute("UPDATE mt_schedules SET state='paused',reason=?,updated=? WHERE id=?",('No computer of this schedule holds the project any more: change the computers',now,s['id']))
  return rid
 rev=revision or project(c,s['project'])['revision']
 if not rev:
  _finish(c,rid,'skipped','The project has no saved revision yet',now); return rid
 job=dict(run=rid,check=check or s['check_name'],image=s['image'],network=bool(s['network']),timeout=s['timeout'],commands=commands if commands is not None else s['commands_fp'] if not check or check==s['check_name'] else '')
 if extra: job.update(extra)   # 1.186.0: a fixture instance's services and volumes (hubstore/fixtures.py)
 if overlay:
  job['overlay']=overlay
  for h in {h for h in overlay.values() if h}: c.execute('INSERT OR IGNORE INTO staged_by(device,hash) VALUES(?,?)',(host,h))   # only this computer may read the candidate's files
 task=_tasks._queue(c,s['project'],host,'maint_test',json.dumps(job,separators=(',',':')),rev,'AI Hub')
 note=f"Sent to {_label(c,host)}"+(' ('+'; '.join(why)+')' if why else '')
 c.execute("UPDATE mt_runs SET state='dispatched',revision=?,device=?,task=?,detail=? WHERE id=?",(rev,host,task,_cut(note,500),rid))
 return rid

def _reported(c,task,status,text):
 """tasks_report: a computer answered a scheduled test. A duplicate or late answer changes nothing (the task is no longer running)."""
 if task['kind']!='maint_test': return None
 r=c.execute("SELECT * FROM mt_runs WHERE task=? AND state IN ('dispatched','running')",(task['id'],)).fetchone()
 if not r: return None
 now=time.time()
 m=None
 for m in REPORT_RE.finditer(text or ''): pass
 rep={}
 if m:
  try: rep=json.loads(m.group(1))
  except ValueError: rep={}
 outcome=rep.get('outcome') if rep.get('outcome') in ('passed','failed','timed_out','infra','skipped','changed') else None
 if outcome is None:
  if status=='skipped' and 'Unknown task kind' in (text or ''): outcome,why='infra',f'{_label(c,task["target"])} has a client older than aihub-1.84.0: run aihub.py update there'
  elif status=='done': outcome,why='passed',''
  elif status=='skipped': outcome,why='skipped',''
  else: outcome,why='infra','The computer answered without a result line'
 else: why=''
 body=REPORT_RE.sub('',text or '').strip()
 lines=[l.strip() for l in body.splitlines() if l.strip()]
 if not why: why=' | '.join(lines[-3:]) or OUTCOME_WORDS.get(outcome,outcome)
 s=c.execute('SELECT * FROM mt_schedules WHERE id=?',(r['schedule'],)).fetchone()
 fp=str(rep.get('commands') or '')[:64]
 if outcome=='changed' and r['how']=='verify_suite': outcome,why='skipped','Not run: the suite check\'s commands are not the approved ones'
 if outcome=='changed':
  reason=f"The commands of check {s['check_name']} on {_label(c,task['target'])} changed since this schedule was approved: review them there (aihub.py checks list) and turn the schedule on again"
  c.execute("UPDATE mt_schedules SET state='paused',reason=?,updated=? WHERE id=?",(reason,now,s['id']))
  outcome,why='skipped','Not run: '+reason
 elif s and fp and not s['commands_fp'] and outcome!='skipped' and r['how'] not in ('verify_suite',):
  c.execute('UPDATE mt_schedules SET commands_fp=? WHERE id=?',(fp,s['id']))   # the first run binds the approved commands
 newer=project(c,r['project'])['revision']
 detail=f"{OUTCOME_WORDS[outcome]} on revision {r['revision']}: {why}"
 if newer>r['revision']: detail+=f' (revision {newer} was saved meanwhile; this result is for {r["revision"]})'
 secs=rep.get('seconds')
 _finish(c,r['id'],outcome,detail,now,image_digest=str(rep.get('digest') or '')[:120],commands_fp=fp,output=_cut(body[-OUTPUT_KEEP:],OUTPUT_KEEP),
         newer=newer if newer>r['revision'] else None,**({'seconds':round(float(secs),1)} if isinstance(secs,(int,float)) else {}))
 return WAKE.set
_tasks.REPORTED.append(_reported)

def mt_sweep(now=None):
 """The background look (the board's thread, every few seconds): record and send the occurrences that are due, mark the missed ones, follow
 runs a computer took, and time out runs nobody answered. Safe to run twice: each occurrence is recorded once. Returns how many runs changed."""
 if not _TICK.acquire(blocking=False): return 0
 try: return _sweep(time.time() if now is None else now)
 finally: _TICK.release()
def _sweep(now):
 n=0
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  for r in c.execute("SELECT * FROM mt_schedules WHERE state='on'").fetchall():
   s=_row(r)
   if not c.execute('SELECT 1 FROM projects WHERE id=?',(s['project'],)).fetchone():
    c.execute("UPDATE mt_schedules SET state='paused',reason='The project is gone',updated=? WHERE id=?",(now,s['id'])); continue
   due=_occurrences(s,s['last_planned'] or s['created'],now)
   if not due: continue
   late=[t for t in due if now-t>LATE]; fresh=[t for t in due if now-t<=LATE]
   run_late=late[-1] if late and not fresh and s['missed']=='once' and now-late[-1]<=CATCHUP else None
   for t in late[-MISSED_KEEP:]:
    if t==run_late: continue
    if _insert(c,s,t,'schedule',now,'missed','The hub was not running at that time, or its clock moved'): n+=1
   if len(late)>MISSED_KEEP:
    if _insert(c,s,late[-MISSED_KEEP-1],'schedule',now,'missed',f'{len(late)-MISSED_KEEP} more times were missed before this one'): n+=1
   for t in ([run_late] if run_late else [])+fresh:
    if _plan(c,s,t,'missed_once' if t==run_late else 'schedule',now): n+=1
   c.execute('UPDATE mt_schedules SET last_planned=? WHERE id=?',(due[-1],s['id']))
  for r in c.execute("SELECT m.*,t.status AS tstatus,t.claimed AS tclaimed,s.timeout AS tlimit FROM mt_runs m LEFT JOIN tasks t ON t.id=m.task "
                     "LEFT JOIN mt_schedules s ON s.id=m.schedule WHERE m.state IN ('dispatched','running')").fetchall():
   limit=(r['tlimit'] or MT_TIMEOUT[2])*60
   if r['tstatus'] is None:
    _finish(c,r['id'],'infra','Its task is gone (the hub restarted from a backup, or the task was pruned), so the run cannot resume: the next time runs as planned',now); n+=1
   elif r['tstatus']=='running':
    if r['state']=='dispatched':
     c.execute("UPDATE mt_runs SET state='running',started=? WHERE id=?",(r['tclaimed'] or now,r['id'])); n+=1
    elif now-(r['started'] or now)>limit+GRACE:
     _finish(c,r['id'],'infra',f"{_label(c,r['device'])} took it but did not answer within {limit//60} minutes and {GRACE//60} more (it stopped or lost the hub)",now); n+=1
   elif r['tstatus'] in ('pending','held'):
    if now-r['created']>CLAIM_WAIT and r['state']=='dispatched':
     _finish(c,r['id'],'missed',f"{_label(c,r['device'])} did not pick it up within {CLAIM_WAIT//60} minutes (is it off?)",now)
     c.execute("UPDATE tasks SET status='skipped',finished=?,result=? WHERE id=?",(now,'Missed: the computer did not pick up the scheduled test in time',r['task'])); n+=1
    elif r['state']=='running':   # its claim lapsed and the hub handed it out again: the computer resumes the same run on the same revision
     c.execute("UPDATE mt_runs SET state='dispatched',detail=? WHERE id=?",(_cut('Resumed: the computer stopped during the run, so it is handed out again on the same revision',500),r['id'])); n+=1
   else:   # done/failed/skipped without our hook (an older hub thread): read the stored result
    t=c.execute('SELECT * FROM tasks WHERE id=?',(r['task'],)).fetchone()
    if t: _reported(c,t,t['status'],t['result'] or ''); n+=1
  for (sid,) in c.execute('SELECT id FROM mt_schedules').fetchall():
   c.execute('DELETE FROM mt_runs WHERE schedule=? AND id NOT IN (SELECT id FROM mt_runs WHERE schedule=? ORDER BY occurrence DESC LIMIT ?)',(sid,sid,RUNS_KEEP))
 return n

# ---- the report ----------------------------------------------------------------------------------------------------------------------------
def _run_view(c,r):
 d={k:r[k] for k in ('id','occurrence','how','revision','state','detail','image_digest','started','finished','seconds','newer')}
 d.update(device=r['device'],device_label=_label(c,r['device']) if r['device'] else '',outcome=OUTCOME_WORDS.get(r['state'],r['state']),
          output=r['output'] or '')
 return d
def _next_action(s,last,verified,nxt):
 if s['state']=='paused': return s['reason'] or 'Paused: turn it on again when ready'
 if s['state']=='off': return 'Turned off: its results stay here'
 if not last: return 'Nothing yet: the first run is '+(nxt or 'not scheduled')
 st=last['state']
 if st=='failed': return f"Revision {last['revision']} fails {s['check_name']}: read the output"+(f"; revision {verified['revision']} was the last that passed" if verified else '')
 if st=='timed_out': return f"The test took longer than {s['timeout']} minutes: raise the limit or look for a hang"
 if st=='infra': return 'Fix the computer or its Docker: '+last['detail']
 if st=='missed': return 'Turn on a computer of this schedule, or add another: '+last['detail']
 if st=='skipped': return last['detail']
 if st in ('planned','dispatched','running'): return 'A run is under way'
 return 'Nothing: the next run is '+(nxt or 'not scheduled')
def maint_tests_get(project_id: str):
 """Admin: a project's scheduled tests and where each stands: last verified revision (the newest that passed), how old the last result is,
 how long it took, the next run, the next action, and the latest runs (newest first)."""
 now=time.time()
 with connect() as c:
  project(c,project_id)
  out=[]
  for r in c.execute('SELECT * FROM mt_schedules WHERE project=? ORDER BY created',(project_id,)).fetchall():
   s=_row(r)
   runs=[_run_view(c,x) for x in c.execute("SELECT * FROM mt_runs WHERE schedule=? AND how NOT IN ('reproduce','verify_test','verify_suite','bisect','contract','merge','repro','fixture','release') ORDER BY occurrence DESC LIMIT 15",(s['id'],))]
   done=[x for x in runs if x['state'] in OUTCOMES and x['state']!='cancelled']
   last=done[0] if done else None
   verified=c.execute("SELECT revision,finished,seconds FROM mt_runs WHERE schedule=? AND state='passed' AND how NOT IN ('reproduce','verify_test','verify_suite','bisect','contract','merge','repro','fixture','release') ORDER BY occurrence DESC LIMIT 1",(s['id'],)).fetchone()
   verified=dict(verified) if verified else None
   nt=None
   if s['state']=='on':
    q=_occurrences(dict(s,last_planned=s['last_planned']),max(now,s['last_planned'] or 0),now+60*86400,1)
    nt=q[0] if q else None
   _,zone_name,_=_zone(s['tz'],s['utc_offset'])
   out.append(dict(id=s['id'],name=s['name'],check_name=s['check_name'],hosts=[dict(key=h,label=_label(c,h)) for h in s['hosts']],schedule=s['schedule'],
                   when=_when(_parse(s['schedule']),zone_name),tz=s['tz'],timeout=s['timeout'],missed=s['missed'],image=s['image'],network=s['network'],
                   state=s['state'],reason=s['reason'],bound=bool(s['commands_fp']),
                   last=last,last_verified=verified,result_age=int(now-last['finished']) if last and last['finished'] else None,
                   duration=last['seconds'] if last else None,next_at=nt,next_local=_iso(nt,s) if nt else '',
                   next_action=_next_action(s,last,verified,_iso(nt,s) if nt else ''),runs=runs))
  return dict(project=project_id,schedules=out)
def maint_tests_runs(project_id: str,id: str,limit: int=50):
 """Admin: the runs of one scheduled test, newest first (up to RUNS_KEEP are kept), each with its revision, outcome, digest and output."""
 limit=max(1,min(int(limit),RUNS_KEEP))
 with connect() as c:
  if not c.execute('SELECT 1 FROM mt_schedules WHERE id=? AND project=?',(id,project_id)).fetchone(): raise ValueError('No such scheduled test')
  return dict(runs=[_run_view(c,r) for r in c.execute('SELECT * FROM mt_runs WHERE schedule=? ORDER BY occurrence DESC LIMIT ?',(id,limit))])
