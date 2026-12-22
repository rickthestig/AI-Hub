"""Find the revision that broke a scheduled test (hub 1.176.0; P1 BISECT of the ranked proposals, docs/orchestration-roadmap.md;
docs/bisect.md).

A scheduled test (hubstore/maint_tests.py) that passed on one revision and fails on a later one is run on saved revisions in between, halving
the range each time, on the schedule's own computers, image and rules (the run kind 'bisect', kept out of the schedule's own report and never
displacing its runs). Before it starts, bisect_estimate gives the number of runs and the time it may take; the owner's start sets the budget.

It names one revision only when the evidence holds: both ends were checked, the last good and first bad revisions are next to each other
among the revisions that could be tested, and a second run of each agreed. Otherwise it answers with a range and why:
- flaky: a second run disagreed with the first;
- incompatible: a revision could not be tested (an infrastructure failure, a time-out, a skip or changed commands): it stays in the range;
- missing history: a pruned revision has no files to test: it stays in the range;
- budget: the runs ran out first.
New tables only; plain SQL."""
import json, math, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import project
from hubstore import maint_tests as _mt

BUDGET_MAX=40
STATES=('running','found','range','failed','cancelled')
OK_OUTCOMES=('passed','failed')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS bs_runs(id TEXT PRIMARY KEY,project TEXT NOT NULL,schedule TEXT NOT NULL,good INTEGER NOT NULL,bad INTEGER NOT NULL,
  lo INTEGER NOT NULL,hi INTEGER NOT NULL,state TEXT NOT NULL,phase TEXT NOT NULL,budget INTEGER NOT NULL,used INTEGER NOT NULL DEFAULT 0,
  probe TEXT NOT NULL DEFAULT '',probe_rev INTEGER,untestable TEXT NOT NULL DEFAULT '{}',results TEXT NOT NULL DEFAULT '[]',
  culprit INTEGER,why TEXT NOT NULL DEFAULT '',created REAL NOT NULL,updated REAL NOT NULL,by TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS bs_runs_project ON bs_runs(project,created);
 ''')

def _sched(c,pid,sid):
 r=c.execute('SELECT * FROM mt_schedules WHERE id=? AND project=?',(sid,pid)).fetchone()
 if not r: raise ValueError('No such scheduled test')
 return _mt._row(r)
def _revs(c,pid,lo,hi):
 """Saved revisions strictly between lo and hi that still have their files, and those pruned (no files)."""
 have=[r[0] for r in c.execute('SELECT revision FROM checkpoints WHERE project=? AND revision>? AND revision<? ORDER BY revision',(pid,lo,hi))]
 try: gone=[r[0] for r in c.execute('SELECT revision FROM pruned WHERE project=? AND revision>? AND revision<? ORDER BY revision',(pid,lo,hi))]
 except Exception: gone=[]
 return have,gone
def _defaults(c,pid,sid):
 """The last revision the schedule passed on and the first it failed on after that."""
 own=f"how NOT IN ({','.join(repr(h) for h in _mt.SIDE_HOWS)})"
 bad=c.execute(f"SELECT revision FROM mt_runs WHERE schedule=? AND state='failed' AND {own} ORDER BY occurrence DESC LIMIT 1",(sid,)).fetchone()
 if not bad: return None,None
 good=c.execute(f"SELECT revision FROM mt_runs WHERE schedule=? AND state='passed' AND revision<? AND {own} ORDER BY revision DESC LIMIT 1",(sid,bad[0])).fetchone()
 return (good[0] if good else None),bad[0]
def _avg_seconds(c,s):
 r=c.execute("SELECT avg(seconds) FROM mt_runs WHERE schedule=? AND state IN ('passed','failed') AND seconds IS NOT NULL",(s['id'],)).fetchone()[0]
 return float(r) if r else float(s['timeout'])*60
def _ends(c,pid,sid,good,bad):
 d_good,d_bad=_defaults(c,pid,sid)
 good=d_good if good in (None,0) else good; bad=d_bad if bad in (None,0) else bad
 if good is None or bad is None: raise ValueError('Name the revision it passed on (good) and the one it fails on (bad): the schedule has no passing and failing runs to go by')
 for v in (good,bad):
  if isinstance(v,bool) or not isinstance(v,int) or v<1: raise ValueError('good and bad are revision numbers')
 if good>=bad: raise ValueError('The good revision must come before the bad one')
 for v in (good,bad):
  if not c.execute('SELECT 1 FROM checkpoints WHERE project=? AND revision=?',(pid,v)).fetchone(): raise ValueError(f'Revision {v} has no files to test (pruned or missing)')
 return good,bad

def bisect_estimate(project_id: str,schedule_id: str,good: int=0,bad: int=0):
 """Admin: before starting, how many runs finding the breaking revision takes and how long, on the schedule's own computers: both ends
 checked, about log2 of the revisions between, and two runs to confirm. good and bad default to the schedule's last pass and its failure."""
 with connect() as c:
  project(c,project_id); s=_sched(c,project_id,schedule_id); good,bad=_ends(c,project_id,schedule_id,good,bad)
  have,gone=_revs(c,project_id,good,bad); secs=_avg_seconds(c,s)
 n=len(have)+1
 runs=2+math.ceil(math.log2(n))+2 if n>1 else 4
 return dict(project=project_id,schedule=schedule_id,check=s['check_name'],good=good,bad=bad,revisions_between=len(have),pruned_between=gone,
             runs=runs,budget_suggested=min(BUDGET_MAX,runs+2),seconds_each=round(secs),minutes=round(runs*secs/60,1),
             computers=len(s['hosts']),note='Runs go one at a time on the schedule\'s computers, each pinned to its revision, without network unless the schedule allows it.')

def bisect_start(project_id: str,schedule_id: str,good: int=0,bad: int=0,budget: int=0,by: str='web'):
 """Admin: start finding the breaking revision (see bisect_estimate first). budget: the most runs it may use (default the estimate plus
 two, at most 40). One search per scheduled test at a time."""
 est=bisect_estimate(project_id,schedule_id,good,bad)
 budget=budget or est['budget_suggested']
 if isinstance(budget,bool) or not isinstance(budget,int) or not 2<=budget<=BUDGET_MAX: raise ValueError(f'budget is 2 to {BUDGET_MAX} runs')
 now=time.time(); bid='bs_'+secrets.token_hex(6)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  s=_sched(c,project_id,schedule_id)
  if s['state']!='on': raise ValueError('Turn the scheduled test on first')
  if c.execute("SELECT 1 FROM bs_runs WHERE schedule=? AND state='running'",(schedule_id,)).fetchone(): raise ValueError('A search is already running for this test')
  c.execute('INSERT INTO bs_runs(id,project,schedule,good,bad,lo,hi,state,phase,budget,created,updated,by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (bid,project_id,schedule_id,est['good'],est['bad'],est['good'],est['bad'],'running','check_bad',budget,now,now,str(by)[:64]))
  r=_get(c,bid); _probe(c,r,s,r['bad'],now)
 return bisect_get(bid)

def _get(c,bid):
 r=c.execute('SELECT * FROM bs_runs WHERE id=?',(bid,)).fetchone()
 if not r: raise ValueError('No such search')
 d=dict(r); d['untestable']=json.loads(d['untestable']); d['results']=json.loads(d['results']); return d
def _save(c,r,now,**sets):
 r.update(sets)
 c.execute('''UPDATE bs_runs SET lo=?,hi=?,state=?,phase=?,used=?,probe=?,probe_rev=?,untestable=?,results=?,culprit=?,why=?,updated=? WHERE id=?''',
           (r['lo'],r['hi'],r['state'],r['phase'],r['used'],r['probe'],r['probe_rev'],json.dumps(r['untestable']),json.dumps(r['results']),r['culprit'],r['why'],now,r['id']))
def _probe(c,r,s,rev,now):
 if r['used']>=r['budget']: return _end(c,r,now,'budget')
 seq=c.execute('SELECT count(*) FROM mt_runs WHERE schedule=?',(s['id'],)).fetchone()[0]
 run=_mt._plan(c,s,now+(seq+1)*1e-3,'bisect',now,revision=rev)
 _save(c,r,now,probe=run or '',probe_rev=rev,used=r['used']+1)
 if not run: _end(c,r,now,'failed','Could not plan a run')
def _between(c,r):
 have,_gone=_revs(c,r['project'],r['lo'],r['hi'])
 return [v for v in have if str(v) not in r['untestable']]
def _end(c,r,now,why,detail=''):
 have,gone=_revs(c,r['project'],r['lo'],r['hi'])
 if why=='failed':
  _save(c,r,now,state='failed',phase='done',probe='',why=_cut(detail,300)); return
 reasons={'budget':'The runs ran out before it could narrow it further','flaky':'A second run disagreed with the first: the test is flaky here',
          'untestable':'Some revisions in the range could not be tested','missing':'Some revisions in the range were pruned and have no files'}
 parts=[reasons[why]]
 if why!='untestable' and r['untestable']: parts.append(reasons['untestable'])
 if why!='missing' and gone: parts.append(reasons['missing'])
 _save(c,r,now,state='range',phase='done',probe='',why='; '.join(parts))
def _note(r,rev,outcome,how,detail):
 r['results'].append(dict(revision=rev,outcome=outcome,how=how,detail=_cut(detail or '',200),at=time.time()))

def bs_sweep(now=None):
 """The background look (the board's thread): read each running search's last run and plan the next. Safe to run twice."""
 now=time.time() if now is None else now; moved=0
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  for bid in [x[0] for x in c.execute("SELECT id FROM bs_runs WHERE state='running'")]:
   r=_get(c,bid)
   x=c.execute('SELECT state,detail FROM mt_runs WHERE id=?',(r['probe'],)).fetchone() if r['probe'] else None
   if x and x['state'] in ('planned','dispatched','running'): continue
   s_row=c.execute('SELECT * FROM mt_schedules WHERE id=?',(r['schedule'],)).fetchone()
   if not s_row or s_row['state']!='on':
    _end(c,r,now,'failed','The scheduled test was paused or turned off'); moved+=1; continue
   s=_mt._row(s_row); outcome=x['state'] if x else 'missed'; rev=r['probe_rev']
   _note(r,rev,outcome,r['phase'],x['detail'] if x else ''); moved+=1
   _step(c,r,s,rev,outcome,now)
 return moved
def _step(c,r,s,rev,outcome,now):
 ph=r['phase']; testable=outcome in OK_OUTCOMES
 if ph=='check_bad':
  if outcome!='failed':
   return _end(c,r,now,'failed',f'Revision {rev} did not fail ('+outcome+'): nothing to look for' if testable else f'Revision {rev} could not be tested ({outcome})')
  _save(c,r,now,phase='check_good'); return _probe(c,r,s,r['good'],now)
 if ph=='check_good':
  if outcome!='passed':
   return _end(c,r,now,'failed',f'Revision {rev} did not pass ('+outcome+'): name an earlier good revision' if testable else f'Revision {rev} could not be tested ({outcome})')
  _save(c,r,now,phase='halve'); return _next(c,r,s,now)
 if ph=='halve':
  if outcome=='passed': r['lo']=rev
  elif outcome=='failed': r['hi']=rev
  else: r['untestable'][str(rev)]=outcome
  _save(c,r,now); return _next(c,r,s,now)
 if ph=='confirm_bad':
  if outcome!='failed': return _end(c,r,now,'flaky' if testable else 'untestable')
  _save(c,r,now,phase='confirm_good'); return _probe(c,r,s,r['lo'],now)
 if ph=='confirm_good':
  if outcome!='passed': return _end(c,r,now,'flaky' if testable else 'untestable')
  have,gone=_revs(c,r['project'],r['lo'],r['hi'])
  if r['untestable'] and any(str(v) in r['untestable'] for v in have): return _end(c,r,now,'untestable')
  if gone: return _end(c,r,now,'missing')
  return _save(c,r,now,state='found',phase='done',probe='',culprit=r['hi'],why=f"Revision {r['hi']} fails and revision {r['lo']}, the one before it, passes; each was run twice")
def _next(c,r,s,now):
 left=_between(c,r)
 if not left:   # last good and first bad are next to each other among what can be tested: confirm both once more
  _save(c,r,now,phase='confirm_bad'); return _probe(c,r,s,r['hi'],now)
 mid=left[len(left)//2]
 return _probe(c,r,s,mid,now)

def _view(r):
 rng=None if r['state']=='found' else dict(after=r['lo'],up_to=r['hi'])
 return dict(id=r['id'],project=r['project'],schedule=r['schedule'],good=r['good'],bad=r['bad'],state=r['state'],phase=r['phase'],
             culprit=r['culprit'],range=rng if r['state'] in ('range','running') else None,why=r['why'],budget=r['budget'],used=r['used'],
             untestable=r['untestable'],results=r['results'],created=r['created'],updated=r['updated'])
def bisect_get(id: str):
 """Admin: one search: its state (running, found, range, failed, cancelled), the breaking revision when found, else the range it lies in and
 why, the runs used of the budget and each result."""
 with connect() as c: return _view(_get(c,id))
def bisect_list(project_id: str):
 """Admin: a project's searches, newest first."""
 with connect() as c:
  project(c,project_id)
  return dict(searches=[_view(_get(c,x[0])) for x in c.execute('SELECT id FROM bs_runs WHERE project=? ORDER BY created DESC LIMIT 20',(project_id,))])
def bisect_cancel(id: str,by: str='web'):
 """Admin: stop a search. A run already sent finishes; its result is kept and nothing more is sent."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_get(c,id)
  if r['state']!='running': raise ValueError('This search is not running')
  if r['probe']:
   t=c.execute('SELECT task FROM mt_runs WHERE id=?',(r['probe'],)).fetchone()
   if t and t['task']: c.execute("UPDATE tasks SET status='skipped',finished=?,result=? WHERE id=? AND status IN ('pending','held')",(now,'The search was cancelled',t['task']))
  _save(c,r,now,state='cancelled',phase='done',probe='',why=_cut('Cancelled by '+str(by),120))
 return bisect_get(id)
