"""Reproducible workspaces (hub 1.184.0; REPRO of the roadmap's longer-term features, docs/orchestration-roadmap.md; docs/repro.md).

From a failed attempt in the Work Log (a board task) or a failed scheduled test run, an owner reopens the exact inputs on another computer:

- repro_plan reads, without changing anything: the revision to reopen (the last revision the attempt saved, else the one it started from,
  or the run's own revision), the image by digest from the run that failed (or the newest run of that test), the dependency lockfiles in
  that revision, the test command (the scheduled test's check, with the fingerprint of the commands that ran), the fixtures the revision
  declares (fixtures/ or tests/fixtures/), and what is missing, named one by one: no lockfile, an image known only by a local id, no recorded
  image, secrets the project expects (named, never their values: the reproduction runs without them), a pruned revision.
- repro_start sends it to a computer you pick (a second host), with the owner's existing Docker setup of that test (its image pinned to the
  digest, no network unless the test allows it, no secrets, no model access), as a scheduled-test run of kind 'repro' that stays out of the
  schedule's own report. When that computer's commands for the check differ from those that ran, it does not run and says so.
- The reproduction answers reproduced (it fails as the original did), not reproduced (it passes) or could not run (with why). It expires on
  schedule (default 24 hours): a run not taken by then is cancelled, and its output is dropped once it expires.

New table only; plain SQL."""
import json, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _manifest, project

RP_HOURS=(1,168); RP_KEEP=100
LOCKFILES=re.compile(r'(^|/)(package-lock\.json|npm-shrinkwrap\.json|yarn\.lock|pnpm-lock\.yaml|poetry\.lock|uv\.lock|Pipfile\.lock|requirements[^/]*\.txt|'
                     r'go\.sum|Cargo\.lock|Gemfile\.lock|composer\.lock|gradle\.lockfile|packages\.lock\.json|mix\.lock|pubspec\.lock)$')
FIXTURES=re.compile(r'(^|/)(tests?/)?fixtures/')
OUTCOMES=dict(failed='reproduced',passed='not reproduced')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS rp_runs(id TEXT PRIMARY KEY,project TEXT NOT NULL,source TEXT NOT NULL,schedule TEXT NOT NULL,revision INTEGER NOT NULL,
  image TEXT NOT NULL DEFAULT '',plan TEXT NOT NULL,host TEXT NOT NULL DEFAULT '',run TEXT NOT NULL DEFAULT '',state TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL,expires REAL NOT NULL,finished REAL,by TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS rp_runs_project ON rp_runs(project,created);
 ''')

def _source(c,task_id,run_id):
 """(project, revision, schedule id or '', failed run row or None, words) for a board task's last attempt or a scheduled-test run."""
 if run_id:
  r=c.execute('SELECT * FROM mt_runs WHERE id=?',(run_id,)).fetchone()
  if not r: raise ValueError('No such scheduled-test run')
  return r['project'],r['revision'],r['schedule'],r,f"scheduled-test run {run_id} ({r['state']} on revision {r['revision']})"
 t=c.execute('SELECT id,project,title,status FROM board_tasks WHERE id=?',(task_id,)).fetchone()
 if not t: raise ValueError('Name a board task (task_id) or a scheduled-test run (run_id)')
 if not t['project']: raise ValueError('That task has no project to reopen')
 a=c.execute('SELECT * FROM board_attempts WHERE task=? ORDER BY id DESC LIMIT 1',(t['id'],)).fetchone()
 rev=None
 if a and a['handoff']:
  h=c.execute('SELECT * FROM prompt_handoffs WHERE id=?',(a['handoff'],)).fetchone()
  if h:
   from hubstore.work_log import _tagged_saves
   saved=_tagged_saves(c,t['project'],h)
   rev=saved[-1] if saved else None
  if not rev:
   b=c.execute('SELECT max(revision) FROM checkpoints WHERE project=? AND created<=?',(t['project'],a['at'])).fetchone()
   rev=b[0] if b and b[0] else None
 rev=rev or project(c,t['project'])['revision']
 return t['project'],rev,'',None,f"board task {t['id']} ({t['title'][:80]}), last attempt" if a else f"board task {t['id']} (no attempt recorded)"

def _image(c,schedule,revision,failed):
 """(image to run, where it came from, a missing input or '') from the failed run, else the newest run of that test that recorded one."""
 rows=([failed] if failed is not None and failed['image_digest'] else [])+list(c.execute(
  "SELECT image_digest,revision FROM mt_runs WHERE schedule=? AND image_digest<>'' ORDER BY (revision=?) DESC,finished DESC LIMIT 1",(schedule,revision)))
 if not rows:
  s=c.execute('SELECT image FROM mt_schedules WHERE id=?',(schedule,)).fetchone()
  img=(s['image'] if s else '') or ''
  return img,'the scheduled test\'s image by name (no run recorded its digest)','No run recorded the image digest: the image is used by name and may have changed' if img else 'The test runs without an image: the second computer\'s own tools are used'
 d=rows[0]['image_digest']
 if '@sha256:' in d: return d,f"digest recorded on revision {rows[0]['revision']}",''
 s=c.execute('SELECT image FROM mt_schedules WHERE id=?',(schedule,)).fetchone()
 return (s['image'] if s else ''),'the image by name',f'The recorded image is a local image id ({_cut(d,30)}), not a pullable digest: another computer uses the image by name'

def repro_plan(task_id: str='',run_id: str='',schedule_id: str=''):
 """Admin, read-only: what reopening a failed attempt (task_id: a board task) or a failed scheduled-test run (run_id) needs: the revision, the
 image by digest, the dependency lockfiles, the test command, the fixtures, and every missing input by name. schedule_id picks the test for a
 board task (default the project's first scheduled test that is on). Sends nothing."""
 with connect() as c:
  pid,rev,sid,failed,words=_source(c,task_id,run_id)
  sid=sid or schedule_id
  if not sid:
   r=c.execute("SELECT id FROM mt_schedules WHERE project=? AND state='on' ORDER BY created LIMIT 1",(pid,)).fetchone()
   if not r: raise ValueError('The project has no scheduled test that is on: its check is the test command to reproduce with (Work Log, Scheduled tests)')
   sid=r['id']
  s=c.execute('SELECT * FROM mt_schedules WHERE id=? AND project=?',(sid,pid)).fetchone()
  if not s: raise ValueError('No such scheduled test in that project')
  missing=[]
  try: man=_manifest(c,pid,rev)
  except ValueError: man=None
  if man is None:
   missing.append(f'Revision {rev} was pruned: its files cannot be reopened'); man={}
  locks=sorted(p for p in man if LOCKFILES.search(p))
  if man and not locks: missing.append('No dependency lockfile in the revision: dependencies resolve to whatever is newest when it runs')
  fixtures=sorted(p for p in man if FIXTURES.search(p))[:50]
  image,image_from,why=_image(c,sid,rev,failed)
  if why: missing.append(why)
  from hubstore.project_secrets import _ss_merged
  names=[e['name'] for e in _ss_merged(c,pid)]
  if names: missing.append('Secrets the project expects are not sent (the reproduction runs without them): '+', '.join(names[:20]))
  fp=(failed['commands_fp'] if failed is not None else '') or s['commands_fp']
  hosts=[dict(id=r['id'],label=r['label'],holds=bool(c.execute('SELECT 1 FROM grants WHERE device=? AND project=?',(r['id'],pid)).fetchone()))
         for r in c.execute('SELECT id,label FROM tokens WHERE last_seen IS NOT NULL ORDER BY last_seen DESC LIMIT 30')]
  original=(failed['device'] if failed is not None else '')
 return dict(project=pid,source=words,revision=rev,schedule=sid,check=s['check_name'],commands_fingerprint=fp,network=bool(s['network']),
             timeout_minutes=s['timeout'],image=image,image_from=image_from,lockfiles=locks,fixtures=fixtures,missing=missing,
             original_host=original,hosts=[h for h in hosts if h['holds']],no_model_access=True,
             note='The reproduction runs the test only: no agent, no model and no secrets. Pick a computer other than the original to show it is not tied to that host.')

def repro_start(task_id: str='',run_id: str='',host: str='',schedule_id: str='',hours: int=24,by: str='web'):
 """Admin: reopen the failed inputs on `host` (a computer that holds the project) and run the test there, as repro_plan shows; it expires
 after `hours` (1 to 168). Returns the reproduction; repro_get follows it."""
 if not isinstance(hours,int) or isinstance(hours,bool) or not RP_HOURS[0]<=hours<=RP_HOURS[1]: raise ValueError('hours is 1 to 168')
 pl=repro_plan(task_id,run_id,schedule_id)
 if any('was pruned' in m for m in pl['missing']): raise ValueError(pl['missing'][0])
 if host not in {h['id'] for h in pl['hosts']}: raise ValueError('Pick a computer that holds the project and has checked in (repro_plan lists them)')
 from hubstore import maint_tests as _mt
 now=time.time(); rid='rp_'+secrets.token_hex(6)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  s=_mt._row(c.execute('SELECT * FROM mt_schedules WHERE id=?',(pl['schedule'],)).fetchone())
  s=dict(s,hosts=[host],image=pl['image'] or s['image'])   # this run only: the chosen computer and the pinned image
  seq=c.execute('SELECT count(*) FROM mt_runs WHERE schedule=?',(s['id'],)).fetchone()[0]
  run=_mt._plan(c,s,now+(seq+1)*1e-3,'repro',now,revision=pl['revision'],commands=pl['commands_fingerprint'])
  state='running' if run else 'could not run'
  c.execute('INSERT INTO rp_runs(id,project,source,schedule,revision,image,plan,host,run,state,detail,created,expires,by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (rid,pl['project'],pl['source'],pl['schedule'],pl['revision'],pl['image'],json.dumps(pl),host,run or '',state,'' if run else 'Could not plan a run',now,now+hours*3600,str(by)[:64]))
  old=[r['id'] for r in c.execute('SELECT id FROM rp_runs ORDER BY created DESC').fetchall()[RP_KEEP:]]
  for i in old: c.execute('DELETE FROM rp_runs WHERE id=?',(i,))
 rp_sweep()
 return repro_get(rid)

def rp_sweep(now=None):
 """The background look: read finished reproduction runs, and expire the old ones (a run not taken is cancelled, output is dropped)."""
 now=time.time() if now is None else now; moved=0
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  for r in c.execute("SELECT * FROM rp_runs WHERE state IN ('running','reproduced','not reproduced','could not run')").fetchall():
   x=c.execute('SELECT state,detail,task FROM mt_runs WHERE id=?',(r['run'],)).fetchone() if r['run'] else None
   if r['expires']<=now:
    if x and x['state'] in ('planned','dispatched','running'):
     c.execute("UPDATE mt_runs SET state='skipped',detail=?,finished=? WHERE id=?",('The reproduction expired before it ran',now,r['run']))
     if x['task']: c.execute("UPDATE tasks SET status='skipped',finished=?,result=? WHERE id=? AND status IN ('pending','held')",(now,'The reproduction expired',x['task']))
    if r['run']: c.execute("UPDATE mt_runs SET output='' WHERE id=?",(r['run'],))
    c.execute("UPDATE rp_runs SET state='expired',detail=?,finished=coalesce(finished,?) WHERE id=?",(_cut(('Expired. '+(r['detail'] or '')).strip(),400),now,r['id'])); moved+=1; continue
   if r['state']!='running' or not x or x['state'] in ('planned','dispatched','running'): continue
   state=OUTCOMES.get(x['state'],'could not run')
   c.execute('UPDATE rp_runs SET state=?,detail=?,finished=? WHERE id=?',(state,_cut(x['detail'] or '',400),now,r['id'])); moved+=1
 return moved

def repro_get(id: str):
 """Admin: one reproduction: its plan (revision, image, lockfiles, fixtures, missing inputs), the computer, the run and its result."""
 rp_sweep()
 with connect() as c:
  r=c.execute('SELECT * FROM rp_runs WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('No such reproduction')
  x=c.execute('SELECT state,detail,output,image_digest,seconds FROM mt_runs WHERE id=?',(r['run'],)).fetchone() if r['run'] else None
  label=c.execute('SELECT label FROM tokens WHERE id=?',(r['host'],)).fetchone()
 return dict(id=r['id'],project=r['project'],source=r['source'],state=r['state'],detail=r['detail'],revision=r['revision'],image=r['image'],
             host=(label['label'] if label else r['host']),plan=json.loads(r['plan']),created=r['created'],expires=r['expires'],finished=r['finished'],
             run=dict(x) if x else None)
def repro_list(project_id: str=''):
 """Admin: recent reproductions, newest first (one project, or all)."""
 rp_sweep()
 with connect() as c:
  q='SELECT id,project,source,state,revision,host,created,expires FROM rp_runs'+(' WHERE project=?' if project_id else '')+' ORDER BY created DESC LIMIT 50'
  return dict(repros=[dict(r) for r in c.execute(q,(project_id,) if project_id else ())])
