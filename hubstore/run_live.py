"""The live demonstration on the always-on host (hub 1.172.0 with client aihub-1.87.0; RUN-LIVE, the fourth of
the four requested priorities in the next delivery sequence, docs/orchestration-roadmap.md; docs/run-live.md).

The roadmap's first demonstration, run for real on one Docker computer the owner picks, with the desktop off: an approved scheduled test runs
on that host, catches a regression and leaves one verified repair for the owner, while a reply is dropped and the receiver and the hub
(the controller) may be restarted in the middle. Everything it touches is disposable: a project of its own (deleted by Clean up), a key of
its own that proposes the fix, and a scheduled test of that project. No production project, deployment or provider is involved.

run_live_start(computer, image) does, and the sweep (the board's thread) carries on after a restart from what it recorded:

1. setup: the project with a small module and its unit test, then a save that breaks it (the regression); the computer is given the project.
2. scheduled: a scheduled test of the built-in drill check "aihub-drill" (`python3 -m unittest -q` in a container of the image without
   network, run only by a computer whose own agent.json says "allow_drills": true, client aihub-1.87.0), approved by the owner's press, with
   repairs on, and one run now.
3. caught: that run fails on the regression's revision (an infrastructure failure stops the demonstration with the computer's words).
4. reproduced: the repair reproduces it on the same revision.
5. patched: the demonstration's own key proposes the fix (a hub-written patch: no agent, no provider call) naming the repair.
6. verified: the computer runs the test on the candidate and it passes.
7. dropped_reply: the hub drops the computer's reply to that run once (the task is handed out again, as after a lost answer); the second
   answer must change nothing.
8. one_each: exactly one active controller, one proposal, one waiting decision in Approvals, one verification result and no deploy.
9. waiting: the owner's decision: approve or decline the repair in Approvals.

A restart of the receiver (the computer stops checking in, then checks in again) and of the hub (a new process) are recorded when they happen
during the demonstration; the owner can do either at any time, and the report says whether each was seen and that nothing was repeated.

New tables only; plain SQL (SQLite and PostgreSQL)."""
import json, os, secrets, threading, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _label, project

DRILL_CHECK='aihub-drill'
STEPS=('setup','scheduled','caught','reproduced','patched','verified','dropped_reply','one_each','waiting')
STEP_WORDS=dict(setup='A disposable project with a regression',scheduled='An approved scheduled test on the host',caught='The scheduled run caught the regression',
                reproduced='The repair reproduced it',patched='A fix was proposed',verified='The fix passed on the host',dropped_reply='A dropped reply changed nothing',
                one_each='One controller, one proposal, one decision, no deploy',waiting='Waiting for your decision')
ONLINE=10*60
STEP_HOURS=2              # a step that does not move on in this long fails the demonstration
REDELIVER_WAIT=45*60      # the dropped reply's second answer must come within this long
BOOT=f'{os.getpid()}-{time.time():.0f}'   # this hub process: a different value after a restart
_TICK=threading.Lock()
GOOD='def add(a, b):\n    return a + b\n'
BAD='def add(a, b):\n    return a - b\n'
TEST='import unittest\nfrom calc import add\n\n\nclass AddTest(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n\n\nif __name__ == "__main__":\n    unittest.main()\n'

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS rl_runs(id TEXT PRIMARY KEY,state TEXT NOT NULL,host TEXT NOT NULL,image TEXT NOT NULL,project TEXT NOT NULL DEFAULT '',
  drill_key TEXT NOT NULL DEFAULT '',schedule TEXT NOT NULL DEFAULT '',repair TEXT NOT NULL DEFAULT '',proposal TEXT NOT NULL DEFAULT '',
  steps TEXT NOT NULL DEFAULT '[]',facts TEXT NOT NULL DEFAULT '{}',step_since REAL NOT NULL,created REAL NOT NULL,updated REAL NOT NULL,
  by TEXT NOT NULL DEFAULT '',boots TEXT NOT NULL DEFAULT '[]');
 ''')

def _row(c,id):
 r=c.execute('SELECT * FROM rl_runs WHERE id=?',(id,)).fetchone()
 if not r: raise ValueError('No such demonstration')
 d=dict(r); d['steps']=json.loads(d['steps']); d['facts']=json.loads(d['facts']); d['boots']=json.loads(d['boots']); return d
def _save(c,r,**sets):
 r.update(sets); now=time.time()
 c.execute('UPDATE rl_runs SET state=?,project=?,drill_key=?,schedule=?,repair=?,proposal=?,steps=?,facts=?,step_since=?,updated=?,boots=? WHERE id=?',
           (r['state'],r['project'],r['drill_key'],r['schedule'],r['repair'],r['proposal'],json.dumps(r['steps']),json.dumps(r['facts']),r['step_since'],now,json.dumps(r['boots']),r['id']))
def _done(c,r,step,detail,ok=True):
 """Record a step once (a step already recorded is never done again: a restart resumes after it)."""
 if any(s['step']==step for s in r['steps']): return
 r['steps'].append(dict(step=step,words=STEP_WORDS[step],ok=bool(ok),detail=_cut(detail,300),at=time.time()))
 _save(c,r,step_since=time.time())
def _fail(c,r,step,detail):
 r['steps'].append(dict(step=step,words=STEP_WORDS[step],ok=False,detail=_cut(detail,300),at=time.time()))
 _save(c,r,state='failed',step_since=time.time())
def _has(r,step): return any(s['step']==step and s['ok'] for s in r['steps'])

def run_live_start(computer: str,image: str='python:3.12-slim',by: str='web'):
 """Admin: start the live demonstration on one Docker computer that is online and whose agent.json has "allow_drills": true (client
 aihub-1.87.0). Pressing it is the owner's approval of the demonstration's scheduled test. Creates a disposable project and key."""
 from hubstore.maint_tests import IMAGE_RE
 image=str(image or '').strip()
 if not image or not IMAGE_RE.fullmatch(image): raise ValueError('image is a Docker image with Python 3, such as python:3.12-slim')
 with connect() as c:
  t=c.execute('SELECT label,last_seen FROM tokens WHERE id=?',(computer,)).fetchone()
  if not t: raise ValueError('No such computer')
  if not t['last_seen'] or time.time()-t['last_seen']>ONLINE: raise ValueError(f"{t['label']} is not online: the demonstration runs on a computer that is on")
  if c.execute("SELECT 1 FROM rl_runs WHERE state='running'").fetchone(): raise ValueError('A demonstration is already running')
  rid='rl_'+secrets.token_hex(6); now=time.time()
  c.execute('INSERT INTO rl_runs(id,state,host,image,step_since,created,updated,by,boots) VALUES(?,?,?,?,?,?,?,?,?)',(rid,'running',computer,image,now,now,now,str(by)[:64],json.dumps([BOOT])))
 _setup(rid)
 return run_live_get(rid)

def _setup(rid):
 """Steps 1 and 2, each once: a restart in the middle finds what was made and goes on."""
 from hubstore.projects import create_project
 from hubstore.revisions import checkpoint
 from hubstore.tokens import tokens_create
 from hubstore.maint_tests import maint_tests_set, maint_tests_run_now
 from hubstore.maint_fix import maint_fix_set
 import base64
 enc=lambda s:base64.b64encode(s.encode()).decode()
 with connect() as c: r=_row(c,rid)
 try:
  if not r['project']:
   p=create_project(_cut(f'RUN-LIVE demonstration {time.strftime("%Y-%m-%d %H:%M")}',110),'A disposable project of the live demonstration (docs/run-live.md). Clean up deletes it.')
   with connect() as c:
    r=_row(c,rid); _save(c,r,project=p['id'])
   checkpoint(p['id'],0,'A small module and its test',files={'calc.py':enc(GOOD),'test_calc.py':enc(TEST)},device='AI Hub',event_id=f'{rid}-good')
   checkpoint(p['id'],1,'The regression: add subtracts',files={'calc.py':enc(BAD)},device='AI Hub',event_id=f'{rid}-bad')
   k=tokens_create(f'RUN-LIVE drill {rid[3:]}')['id']
   with connect() as c:
    c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(p['id'],r['host']))
    c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(p['id'],k))
    r=_row(c,rid); _save(c,r,drill_key=k)
    _done(c,r,'setup',f"Project saved at revision 1 (works) and revision 2 (breaks add); {_label(c,r['host'])} holds it")
  with connect() as c: r=_row(c,rid)
  if not r['schedule']:
   got=maint_tests_set(r['project'],dict(check_name=DRILL_CHECK,hosts=[r['host']],schedule='daily 03:00',tz='UTC',image=r['image'],timeout=20,missed='skip'),approve=True,by=r['by'] or 'web')
   sid=got['saved']; maint_fix_set(r['project'],sid,True,attempts=1)
   with connect() as c:
    r=_row(c,rid); _save(c,r,schedule=sid)
   maint_tests_run_now(r['project'],sid)
   with connect() as c:
    r=_row(c,rid); _done(c,r,'scheduled',f"Scheduled test {DRILL_CHECK} approved with repairs on; one run sent to {_label(c,r['host'])}")
 except Exception as e:
  with connect() as c:
   r=_row(c,rid); _fail(c,r,'setup' if not r['project'] or not r['drill_key'] else 'scheduled','Could not set up: '+str(e))

# ---- the sweep -----------------------------------------------------------------------------------------------------------------------------
def rl_sweep(now=None):
 """The background look (the board's thread): move a running demonstration on from what the hub recorded. Safe to run twice."""
 if not _TICK.acquire(blocking=False): return 0
 try:
  with connect() as c: ids=[r[0] for r in c.execute("SELECT id FROM rl_runs WHERE state='running'")]
  for rid in ids: _step(rid,time.time() if now is None else now)
  return len(ids)
 finally: _TICK.release()
def _step(rid,now):
 from hubstore import maint_fix as mf
 with connect() as c:
  r=_row(c,rid)
  if BOOT not in r['boots']:   # the hub restarted during the demonstration: noted, and the demonstration goes on from its records
   r['boots'].append(BOOT); r['facts']['controller_restarts']=len(r['boots'])-1; _save(c,r)
  t=c.execute('SELECT last_seen FROM tokens WHERE id=?',(r['host'],)).fetchone()
  if t and t['last_seen']:
   gap=r['facts'].get('last_seen')
   looked=r['facts'].get('last_look')
   # it went quiet, then checked in again (only counted when the hub itself was looking all along, so a hub restart is not taken for it)
   if gap and looked and now-looked<150 and t['last_seen']-gap>3*60: r['facts']['receiver_restarts']=r['facts'].get('receiver_restarts',0)+1
   r['facts']['last_seen']=t['last_seen']
  r['facts']['last_look']=now; _save(c,r)
  if not r['project'] or not r['schedule']:
   if now-r['created']>600: _fail(c,r,'setup','The setup did not finish')
   return
  if now-r['step_since']>STEP_HOURS*3600:
   nxt=next((s for s in STEPS if not _has(r,s)),'waiting'); _fail(c,r,nxt,f'Nothing moved for {STEP_HOURS} hours'); return
  runs=[dict(x) for x in c.execute('SELECT * FROM mt_runs WHERE schedule=? ORDER BY created',(r['schedule'],))]
  own=[x for x in runs if x['how'] not in ('reproduce','verify_test','verify_suite')]
  if not _has(r,'caught'):
   if not own or own[0]['state'] in ('planned','dispatched','running'): return
   x=own[0]
   if x['state']=='failed': _done(c,r,'caught',f"Revision {x['revision']} failed {DRILL_CHECK} on {_label(c,r['host'])}"+(f" in {x['image_digest']}" if x['image_digest'] else ''))
   else:
    hint=(f" ({_label(c,r['host'])} needs client aihub-1.87.0 and \"allow_drills\": true in its agent.json)" if x['state'] in ('skipped','infra') else '')
    _fail(c,r,'caught',f"The run ended {x['state']}: {x['detail']}{hint}"); return
 mf.mf_sweep(now)
 with connect() as c:
  r=_row(c,rid)
  rep=c.execute('SELECT * FROM mf_repairs WHERE schedule=? ORDER BY created DESC LIMIT 1',(r['schedule'],)).fetchone()
  if rep and not r['repair']: _save(c,r,repair=rep['id'])
  if not _has(r,'reproduced'):
   if not rep: return
   if rep['state'] in ('not_reproduced','blocked'): _fail(c,r,'reproduced',f"The repair ended {rep['state']}: {rep['reason']}"); return
   if rep['reproduced'] is None: return
   _done(c,r,'reproduced',f"Reproduced on revision {rep['reproduced']}")
 if not _has(r,'patched'):
  from hubstore.proposals import propose_change
  try:
   got=propose_change(r['project'],project_c(r['project']),f'Fix add for repair {r["repair"]}',[{'path':'calc.py','content':GOOD}],
                      body=f'The demonstration\'s own fix for repair {r["repair"]}: add adds again.',auth=r['drill_key'],session=rid)
  except Exception as e:
   with connect() as c: _fail(c,_row(c,rid),'patched','Could not propose the fix: '+str(e))
   return
  with connect() as c:
   r=_row(c,rid); _save(c,r,proposal=got['id'].removeprefix('change:')); _done(c,r,'patched',f"Proposed change {got['id']} by the demonstration's own key (no agent, no provider call)")
  mf.mf_sweep(now)
 with connect() as c:
  r=_row(c,rid)
  rep=c.execute('SELECT * FROM mf_repairs WHERE id=?',(r['repair'],)).fetchone()
  if not _has(r,'verified'):
   if rep['state']=='blocked': _fail(c,r,'verified','The repair was blocked: '+rep['reason']); return
   if rep['state']!='verified': return
   v=c.execute('SELECT * FROM mt_runs WHERE id=?',(rep['test_run'],)).fetchone()
   _done(c,r,'verified',f"{DRILL_CHECK} passed with the fix on revision {rep['candidate_base']}")
   # step 7, started at once: the computer's reply to the verify run is dropped once, so its task is handed out again
   c.execute("UPDATE tasks SET status='running',claimed=?,finished=NULL WHERE id=? AND status='done'",(now-7200,v['task']))
   r['facts'].update(redelivered_task=v['task'],redelivered_at=now,verify_results=1); _save(c,r)
   return
  if not _has(r,'dropped_reply'):
   task=c.execute('SELECT status,finished FROM tasks WHERE id=?',(r['facts'].get('redelivered_task'),)).fetchone()
   results=c.execute("SELECT count(*) FROM mt_runs WHERE schedule=? AND how='verify_test' AND state IN ('passed','failed','timed_out','infra')",(r['schedule'],)).fetchone()[0]
   if task and task['status'] in ('done','failed','skipped') and task['finished'] and task['finished']>r['facts']['redelivered_at']:
    rep2=c.execute('SELECT state FROM mf_repairs WHERE id=?',(r['repair'],)).fetchone()
    ok=results==1 and rep2['state']=='verified'
    if ok: _done(c,r,'dropped_reply',f"The computer answered the dropped run again; still one verification result and the repair stays verified")
    else: _fail(c,r,'dropped_reply',f'The second answer changed things: {results} results, repair {rep2["state"]}'); return
   elif now-r['facts']['redelivered_at']>REDELIVER_WAIT:
    _done(c,r,'dropped_reply',f'The computer did not answer the handed-out run again within {REDELIVER_WAIT//60} minutes; nothing changed meanwhile',ok=True)
   else: return
  if not _has(r,'one_each'):
   from hubstore import ha
   st=ha.status(c); controllers=1 if not st.get('failover') else (1 if st.get('active') else 0)
   proposals=c.execute("SELECT count(*) FROM change_proposals WHERE project=?",(r['project'],)).fetchone()[0]
   waiting=c.execute("SELECT count(*) FROM change_proposals WHERE project=? AND state='open'",(r['project'],)).fetchone()[0]
   results=c.execute("SELECT count(*) FROM mt_runs WHERE schedule=? AND how='verify_test' AND state IN ('passed','failed','timed_out','infra')",(r['schedule'],)).fetchone()[0]
   deploys=c.execute("SELECT count(*) FROM tasks WHERE project=? AND kind IN ('sync','deploy_setup','deploy_observe','deploy_rollback')",(r['project'],)).fetchone()[0]
   r['facts'].update(controllers=controllers,proposals=proposals,decisions_waiting=waiting,verify_results=results,deploys=deploys)
   ok=(controllers,proposals,waiting,results,deploys)==(1,1,1,1,0)
   if not ok: _fail(c,r,'one_each',f'{controllers} controller(s), {proposals} proposal(s), {waiting} waiting, {results} verification result(s), {deploys} deploy task(s)'); return
   _done(c,r,'one_each','One active controller, one proposal, one decision waiting, one verification result, no deploy')
   _done(c,r,'waiting',f"Approve or decline change:{r['proposal']} in Approvals. Approving lands the fix in the disposable project; nothing deploys")
   _save(c,r,state='waiting')
def project_c(pid):
 with connect() as c: return project(c,pid)['revision']

# ---- views and clean-up --------------------------------------------------------------------------------------------------------------------
def _view(c,r):
 rep=c.execute('SELECT state,reason FROM mf_repairs WHERE id=?',(r['repair'],)).fetchone() if r['repair'] else None
 prop=c.execute('SELECT state,revision FROM change_proposals WHERE id=?',(r['proposal'],)).fetchone() if r['proposal'] else None
 f=r['facts']
 nxt=('Decide the repair in Approvals' if r['state']=='waiting' and prop and prop['state']=='open' else
      'Clean up when you are done' if r['state'] in ('waiting','failed','done') else 'Nothing: it runs on its own; you may restart the computer\'s receiver or the hub meanwhile')
 return dict(id=r['id'],state=r['state'],host=r['host'],host_label=_label(c,r['host']),image=r['image'],project=r['project'],schedule=r['schedule'],
             repair=r['repair'],repair_state=rep['state'] if rep else '',proposal=('change:'+r['proposal']) if r['proposal'] else '',proposal_state=prop['state'] if prop else '',
             landed_revision=prop['revision'] if prop and prop['state']=='approved' else None,steps=r['steps'],
             restarts=dict(controller=f.get('controller_restarts',0),receiver=f.get('receiver_restarts',0)),counts={k:f[k] for k in ('controllers','proposals','decisions_waiting','verify_results','deploys') if k in f},
             cost=dict(provider_calls=0,note='No agent or model was used: the fix was written by the hub.'),next=nxt,created=r['created'],updated=r['updated'])
def run_live_get(id: str):
 """Admin: one demonstration: each step with its result, restarts seen, the counts checked, the cost, and the decision waiting."""
 with connect() as c: return _view(c,_row(c,id))
def run_live_list():
 """Admin: the demonstrations, newest first."""
 with connect() as c: return dict(runs=[_view(c,_row(c,r[0])) for r in c.execute('SELECT id FROM rl_runs ORDER BY created DESC LIMIT 10')])
def run_live_cleanup(id: str,by: str='web'):
 """Admin: end a demonstration and remove what it made: its project (with its scheduled test and repair), its key and its waiting
 proposal. The record of the demonstration stays."""
 from hubstore.revisions import project_delete
 from hubstore.tokens import tokens_revoke
 with connect() as c:
  r=_row(c,id)
  if r['proposal']: c.execute("UPDATE change_proposals SET state='declined',edits='[]',decided_by=?,updated=? WHERE id=? AND state='open'",('Clean up of the demonstration',time.time(),r['proposal']))
  if r['schedule']:
   c.execute("UPDATE mt_schedules SET state='off',reason='The demonstration was cleaned up',updated=? WHERE id=?",(time.time(),r['schedule']))
   c.execute("UPDATE tasks SET status='skipped',finished=?,result='The demonstration was cleaned up' WHERE project=? AND status IN ('pending','held')",(time.time(),r['project']))
 if r['project']:
  try: project_delete(r['project'],r['project'])
  except Exception: pass
 if r['drill_key']:
  try: tokens_revoke(r['drill_key'])
  except Exception: pass
 with connect() as c:
  r=_row(c,id); _save(c,r,state='done' if r['state']!='failed' else 'failed')
 return run_live_get(id)
