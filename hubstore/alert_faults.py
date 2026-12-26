"""One alert for one fault, and a failure put right is over (hub 1.262.0; docs/phone-alerts.md, One alert for one fault).

- alert_faults holds what fails now: a deploy on a computer, a check before going live, the checks at the Git host. The same failure is the same project, thing,
  place and line, by the key that "Keeps coming back" makes (hubstore/again_key.py): a second time inside its open time says nothing, but for the 5th and the 25th
  ("Still failing, 5 times"). A different line is another fault and is told at once, also of the same deploy. A failure whose line says nothing to go by, or that
  nobody could be told, is always told.
- It is over when the thing works on that revision or a later one: "Works again" once, when the failure was told. One nobody saw for AF_OPEN days starts anew.
- failed_open is the other half: which failed device tasks still are a problem. Home, Status, the alert and the metrics take their number from it.
No word of an output is kept: a row holds the hash of the line, names of nothing, and numbers. A restart changes nothing: it is all in the table."""
import json, time
from hubstore.db import connect
from hubstore.formats import _cut, _info

AF_OPEN=14*86400; AF_KEEP=30*86400; AF_AT=(5,25)
AF_ALSO=dict(deploy=('deploys',),checks=('deploys','alerts'),git=('git','alerts','deploys'))   # who heard of a fault of each kind (the alerts' events)
FL_DAYS=7; FL_LOOK=2000; FL_NAMED=3
FL_KINDS=dict(sync='Deploy',check='Check',maint_test='Scheduled test',update='Client update',usage_backfill='Past usage',rehearse='Rehearsal')
with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS alert_faults(kind TEXT NOT NULL,project TEXT NOT NULL,place TEXT NOT NULL DEFAULT '',fp TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 0,first REAL NOT NULL,last REAL NOT NULL,
  times INTEGER NOT NULL DEFAULT 1,said REAL,closed REAL,PRIMARY KEY(kind,project,place,fp))''')
 c.execute('CREATE INDEX IF NOT EXISTS alert_faults_open ON alert_faults(closed,kind)')

# ---- one alert for one fault -------------------------------------------------------------------------------------------------------------------
def _af_print(kind,project_id,place,text,named):
 from hubstore.again import again_of   # here, not at the top: again comes later (store.py MODULES)
 from hubstore.again_key import _AK_TELLS, again_line, again_vague
 line=again_line(text)
 if not _AK_TELLS.search(line) or again_vague(line): return ''   # the last thing it printed, or "exit status 1" (each failed command ends with it here): not what went wrong
 try: a=again_of(dict(kind=kind if kind!='checks' else 'test',project=project_id,place=place,task=place,text=text,named=named))
 except Exception: a=None
 return a['fp'] if a else ''
def fault_failed(c,kind,project_id,place,text,revision=0,named='The deploy',now=None):
 """In the caller's transaction: it failed. Returns {say: 'new' | 'still' | '', times, key}: whether to tell somebody, and what fault_said needs once that is done."""
 now=now or time.time(); fp=_af_print(kind,project_id,place,text,named); key=(kind,project_id,place or '',fp)
 r=c.execute('SELECT * FROM alert_faults WHERE kind=? AND project=? AND place=? AND fp=?',key).fetchone()
 if not r or r['closed'] is not None or now-r['last']>AF_OPEN:
  c.execute('INSERT INTO alert_faults(kind,project,place,fp,revision,first,last,times,said,closed) VALUES(?,?,?,?,?,?,?,1,NULL,NULL) ON CONFLICT(kind,project,place,fp) DO UPDATE SET '
   'revision=excluded.revision,first=excluded.first,last=excluded.last,times=1,said=NULL,closed=NULL',(*key,revision or 0,now,now))
  return dict(say='new',times=1,key=key)
 times=r['times']+1
 c.execute('UPDATE alert_faults SET times=?,last=?,revision=CASE WHEN revision<? THEN ? ELSE revision END WHERE kind=? AND project=? AND place=? AND fp=?',(times,now,revision or 0,revision or 0,*key))
 return dict(say='new' if not fp or r['said'] is None else 'still' if times in AF_AT else '',times=times,key=key)
def fault_said(c,got,now=None): c.execute('UPDATE alert_faults SET said=? WHERE kind=? AND project=? AND place=? AND fp=?',(now or time.time(),*got['key']))
def fault_passed(c,kind,project_id,place='',revision=0,now=None):
 """In the caller's transaction: it works at this revision. Closes what failed there up to it; returns how often it had failed when somebody was told, else 0."""
 rows=c.execute('SELECT fp,times,said FROM alert_faults WHERE kind=? AND project=? AND place=? AND closed IS NULL AND revision<=?',(kind,project_id,place or '',revision or 0)).fetchall()
 for r in rows: c.execute('UPDATE alert_faults SET closed=? WHERE kind=? AND project=? AND place=? AND fp=?',(now or time.time(),kind,project_id,place or '',r['fp']))
 return sum(r['times'] for r in rows) if any(r['said'] is not None for r in rows) else 0
def fault_open(c,kind,project_id=''):
 """The open faults of a kind: [(project, place, the newest revision that failed)]."""
 return [tuple(r) for r in c.execute('SELECT project,place,max(revision) FROM alert_faults WHERE kind=? AND closed IS NULL'+(' AND project=?' if project_id else '')+' GROUP BY project,place',(kind,*((project_id,) if project_id else ()))).fetchall()]
def fault_heard(c,fp):
 """The events whose destinations were told of the failure with this fingerprint by its own alert, for the alert of "Keeps coming back"."""
 return sorted({e for r in c.execute('SELECT kind FROM alert_faults WHERE fp=? AND said IS NOT NULL',(fp,)).fetchall() for e in AF_ALSO.get(r['kind'],())})
def faults_tidy(c,now): c.execute('DELETE FROM alert_faults WHERE last<? OR project NOT IN (SELECT id FROM projects)',(now-AF_KEEP,))

# ---- which failures still are a problem -------------------------------------------------------------------------------------------------------
def _fl_said_right(c,target):
 """Whether this computer's client says "Already at revision N" only when nothing is owed there (aihub-1.90.0)."""
 from hubstore.prompt_handoffs import _client_version
 r=c.execute('SELECT info FROM tokens WHERE id=?',(target,)).fetchone(); v=_client_version(str(_info(r['info']).get('client') or '')) if r else None
 return bool(v and v>=(1,90))
def _fl_test(c,name):
 """(schedule, check) of a scheduled test: the name of its task is made anew for every run (maint_tests.py). The schedule is '' once its run is gone."""
 try: job=json.loads(name)
 except (TypeError,ValueError): job=None
 if not isinstance(job,dict): return '',str(name or '')
 r=c.execute('SELECT schedule FROM mt_runs WHERE id=?',(str(job.get('run') or ''),)).fetchone()
 return (r[0] if r else ''),str(job.get('check') or '')
def _fl_worked(c,r,test,kit):
 """Whether the same thing worked since, for all that is no deploy. A scheduled test: that check of that schedule, on whichever computer took it. A client update: any later one
 there, or its client is this hub's by now (somebody updated it by hand), unless it was the Agent Kit that failed."""
 if r['kind']=='maint_test':
  for d in c.execute("SELECT target,name FROM tasks WHERE status='done' AND kind='maint_test' AND project=? AND finished>=?",(r['project'],r['finished'])).fetchall():
   other=_fl_test(c,d['name'])
   if other[1]==test[1] and (other[0]==test[0] if other[0] and test[0] else d['target']==r['target']): return True
  return False
 if r['kind']=='update':
  if c.execute("SELECT 1 FROM tasks WHERE status='done' AND kind='update' AND target=? AND finished>=? LIMIT 1",(r['target'],r['finished'])).fetchone(): return True
  from hubweb.clients import _version, client_version   # hubweb imports store; here, not at the top
  mine,new=str(_info(r['info']).get('client') or ''),client_version()
  return bool(mine and new and _version(mine)>=_version(new) and not kit)
 return bool(c.execute("SELECT 1 FROM tasks WHERE status='done' AND kind=? AND name=? AND target=? AND project=? AND finished>=? LIMIT 1",(r['kind'],r['name'],r['target'],r['project'],r['finished'])).fetchone())
def failed_open(c,now=None):
 """The device tasks of the last FL_DAYS days that failed and did not work since: the newest failure of each computer, project, kind and name. A deploy is over when
 that revision or a later one went live there; anything else when the same thing worked later. [{id, project, project_name, target, computer, kind, name, revision, finished, words}]."""
 from hubstore.deploys import DEPLOY_ACTIONS
 now=now or time.time(); out=[]; seen=set(); right={}
 rows=c.execute("""SELECT t.id,t.project,t.target,t.kind,t.name,t.revision,t.finished,t.result,t.created_by,p.name AS project_name,k.label,k.info FROM tasks t LEFT JOIN projects p ON p.id=t.project LEFT JOIN tokens k ON k.id=t.target
  WHERE t.status='failed' AND t.kind NOT IN ('wake','undo','save_here') AND t.finished>? ORDER BY t.finished DESC LIMIT ?""",(now-FL_DAYS*86400,FL_LOOK)).fetchall()
 for r in rows:
  if r['kind']=='plan_login': continue   # a sign-in is tried once, and its page says how it went
  if r['created_by']=='experiment': continue   # 1.324.0: a run without a result is part of the experiment and is said on its page (hubstore/experiment_runs.py)
  if r['created_by']=='update-round': continue   # 1.265.0: Update by themselves says what became of it, and stops there (client_rounds.py)
  deploy=r['kind']=='sync' or r['kind']=='run' and r['name'] in DEPLOY_ACTIONS
  test=_fl_test(c,r['name']) if r['kind']=='maint_test' else None
  same=('' if test and test[0] else r['target'],r['project'],'deploy' if deploy else r['kind'],test or ('' if deploy or r['kind']=='update' else r['name']))
  if same in seen: continue
  seen.add(same)
  if deploy:
   h=c.execute('SELECT live,live_at FROM deploy_heads WHERE project=? AND target=?',(r['project'],r['target'])).fetchone()
   if h and (h['live'] or 0)>=(r['revision'] or 0) and ((h['live_at'] or 0)>=r['finished'] or (h['live'] or 0)>(r['revision'] or 0)): continue
   if r['kind']=='sync' and c.execute("SELECT 1 FROM tasks WHERE status='done' AND kind='sync' AND target=? AND project=? AND finished>=? AND coalesce(revision,0)>=? LIMIT 1",(r['target'],r['project'],r['finished'],r['revision'] or 0)).fetchone():
    if right.setdefault(r['target'],_fl_said_right(c,r['target'])): continue
  elif _fl_worked(c,r,test,'Agent Kit' in str(r['result'] or '')): continue
  what=FL_KINDS.get(r['kind']) or (_cut(r['name'],40) if r['kind']=='run' and r['name'] else 'Work'); what='Deploy' if deploy else what
  words=what+(f" of {_cut(r['project_name'],60)}" if r['project_name'] else '')+f" on {_cut(r['label'] or 'a computer that is gone',60)}"
  out.append(dict(id=r['id'],project=r['project'],project_name=r['project_name'] or '',target=r['target'],computer=r['label'] or '',kind=r['kind'],name=r['name'],revision=r['revision'],finished=r['finished'],deploy=deploy,words=words))
 return out
def failed_words(rows):
 """The line of the alert: "2 device tasks still fail: Deploy of Jobsite on eg-server, ...", or ''."""
 n=len(rows)
 if not n: return ''
 return f"{n} device task{' still fails' if n==1 else 's still fail'}: "+', '.join(r['words'] for r in rows[:FL_NAMED])+(f' and {n-FL_NAMED} more' if n>FL_NAMED else '')
def failed_told(c,rows):
 """Whether each of these is a deploy that was told by an alert of its own."""
 return bool(rows) and all(r['deploy'] and c.execute("SELECT 1 FROM alert_faults WHERE kind='deploy' AND project=? AND place=? AND closed IS NULL AND said IS NOT NULL",(r['project'],r['target'])).fetchone() for r in rows)
