"""Scheduled tests on a pinned revision (hub 1.167.0 with client aihub-1.84.0; MAINT-TEST in the next delivery sequence; hubstore/maint_tests.py,
docs/scheduled-tests.md). A disposable project passes, fails and times out on schedule; an offline host reports a missed run; a replayed tick
makes no second run; results name the tested revision and never touch the checks before going live; a clock change, a revision saved during a
run, a changed check definition and turning a schedule off. No computer: its answers are reported by hand."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import maint_tests as mt
from hubweb import operations
__all__=['MaintTestsTests']

DAY=86400
def rev(p): return store.get_project(p,history=False)['revision']
def line(outcome,**kw): return 'Maintenance test: '+json.dumps(dict(dict(outcome=outcome,commands='fp1'),**kw))


class MaintTestsTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Tested '+self.t)['id']
  save(self.p,{'app.py':'print(1)\n','.github/workflows/ci.yml':'name: CI\non:\n  push:\n  schedule:\n    - cron: "0 2 * * *"\n'},'start')
  self.a=store.tokens_create('Docker box '+self.t)['id']; self.b=store.tokens_create('Spare box '+self.t)['id']
  with store.connect() as c:
   for k in (self.a,self.b): c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.p,k))
  self.online(self.a)
  self.addCleanup(self.drop)
 def drop(self):
  with store.connect() as c:
   c.execute('DELETE FROM mt_runs WHERE project=?',(self.p,)); c.execute('DELETE FROM mt_schedules WHERE project=?',(self.p,))
 def online(self,k,ago=0):
  with store.connect() as c: c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time()-ago,k))
 def sched(self,**kw):
  s=dict(check_name='tests',hosts=[self.a],schedule='every 6h',tz='UTC',timeout=20,image='python:3.12-slim'); s.update(kw)
  return s
 def make(self,**kw):
  return store.maint_tests_set(self.p,self.sched(**kw),approve=True)['saved']
 def runs(self,sid):
  with store.connect() as c: return [dict(r) for r in c.execute('SELECT * FROM mt_runs WHERE schedule=? ORDER BY occurrence',(sid,))]
 def take(self,k=None):
  """The computer takes its waiting scheduled tests (claims them)."""
  return [t for t in store.tasks_claim(k or self.a) if t['kind']=='maint_test']
 def due(self,sid,back=5,times=1):
  """Make `times` occurrences of the schedule fall due, the newest `back` seconds ago; returns now."""
  now=time.time()
  with store.connect() as c: c.execute('UPDATE mt_schedules SET last_planned=? WHERE id=?',(now-back-times*6*3600,sid))
  return now
 def tick(self,sid,back=5,times=1):
  now=self.due(sid,back,times); mt.mt_sweep(now); return now

 def test_preview_shows_three_runs_and_the_overlapping_ci_and_saves_nothing_without_approval(self):
  inv=store.maint_tests_inventory(self.p)
  self.assertEqual(inv['workflows'][0]['crons'],['0 2 * * *']); self.assertIn('push',inv['workflows'][0]['triggers'])
  self.assertEqual({h['key'] for h in inv['hosts']},{self.a,self.b})
  got=store.maint_tests_set(self.p,self.sched(schedule='daily 02:10'))
  self.assertFalse(got['saved']); self.assertTrue(got['needs_approve'])
  self.assertEqual(len(got['next']),3); self.assertTrue(all('02:10' in n['local'] for n in got['next']))
  self.assertTrue(any('cron' in o and 'CI' in o for o in got['overlaps']),got['overlaps'])   # the CI job at 02:00 UTC is within the 20-minute window
  self.assertTrue(any('push' in o for o in got['overlaps']))
  self.assertEqual(store.maint_tests_get(self.p)['schedules'],[])
  with self.assertRaises(ValueError): store.maint_tests_set(self.p,self.sched(schedule='every 30m'),approve=True)   # at most every 2 hours
  with self.assertRaises(ValueError): store.maint_tests_set(self.p,self.sched(check_name='rm -rf /'),approve=True)
  outsider=store.tokens_create('Outsider '+self.t)['id']
  with self.assertRaises(ValueError): store.maint_tests_set(self.p,self.sched(hosts=[outsider]),approve=True)   # must hold the project

 def test_passes_fails_and_times_out_on_schedule_with_the_pinned_revision(self):
  sid=self.make(); r1=rev(self.p)
  t1=self.tick(sid)
  [task]=self.take(); job=json.loads(task['name'])
  self.assertEqual((task['revision'],job['check'],job['image'],job['network'],job['timeout']),(r1,'tests','python:3.12-slim',False,20))
  self.assertNotIn('python3',task['name'])   # the hub names the check, never a command
  store.tasks_report(self.a,task['id'],'done','$ pytest\n3 passed\n'+line('passed',digest='python@sha256:abc',seconds=4.2))
  mt.mt_sweep(t1+1)
  save(self.p,{'app.py':'print(2)\n'},'two'); r2=rev(self.p)
  self.tick(sid)
  [task]=self.take()
  store.tasks_report(self.a,task['id'],'failed','$ pytest\n1 failed\nexit status 1\n'+line('failed',digest='python@sha256:abc',seconds=3))
  self.tick(sid)
  [task]=self.take()
  store.tasks_report(self.a,task['id'],'failed','timed out after 20 minutes\n'+line('timed_out',seconds=1200))
  got=[(r['state'],r['revision']) for r in self.runs(sid)]
  self.assertEqual(got,[('passed',r1),('failed',r2),('timed_out',r2)])
  rep=store.maint_tests_get(self.p)['schedules'][0]
  self.assertEqual(rep['last_verified']['revision'],r1); self.assertEqual(rep['last']['state'],'timed_out')
  self.assertIn('longer than 20 minutes',rep['next_action']); self.assertIsNotNone(rep['result_age']); self.assertEqual(rep['duration'],1200)
  self.assertEqual(self.runs(sid)[0]['image_digest'],'python@sha256:abc')
  self.assertTrue(rep['bound'])   # the first run bound the commands
  with store.connect() as c:   # never the checks before going live, never a deploy
   self.assertEqual(c.execute('SELECT count(*) FROM live_check_results WHERE project=?',(self.p,)).fetchone()[0],0)

 def test_a_replayed_tick_makes_no_second_run(self):
  sid=self.make(); t=self.tick(sid)
  mt.mt_sweep(t); mt.mt_sweep(t+30)
  with store.connect() as c: c.execute('UPDATE mt_schedules SET last_planned=last_planned-? WHERE id=?',(6*3600,sid))   # a replayed trigger for the same time
  mt.mt_sweep(t+60)
  self.assertEqual(len(self.runs(sid)),1); self.assertEqual(len(self.take()),1)

 def test_an_offline_host_reports_a_missed_run_and_the_next_host_takes_over(self):
  sid=self.make(); self.online(self.a,ago=3*3600)
  self.tick(sid)
  [r]=self.runs(sid); self.assertEqual(r['state'],'missed'); self.assertIn('offline',r['detail'])
  self.assertIn('Turn on a computer',store.maint_tests_get(self.p)['schedules'][0]['next_action'])
  sid2=self.make(hosts=[self.a,self.b]); self.online(self.b)
  self.tick(sid2)
  [r]=self.runs(sid2); self.assertEqual((r['state'],r['device']),('dispatched',self.b)); self.assertIn('offline',r['detail'])
 def test_a_computer_that_never_picks_it_up_misses_it(self):
  sid=self.make(); t=self.tick(sid)
  with store.connect() as c: c.execute('UPDATE mt_runs SET created=created-? WHERE schedule=?',(mt.CLAIM_WAIT+60,sid))
  mt.mt_sweep(t+10)
  [r]=self.runs(sid); self.assertEqual(r['state'],'missed'); self.assertEqual(self.take(),[])   # its task is skipped too

 def test_the_hub_was_down_the_newest_missed_time_runs_once_and_a_clock_moving_back_adds_nothing(self):
  sid=self.make(); t=self.tick(sid,back=mt.LATE+60,times=4)   # four times passed while the hub was down
  states=[r['state'] for r in self.runs(sid)]
  self.assertEqual(states.count('missed'),3); self.assertEqual(states.count('dispatched'),1)
  self.assertEqual([r['how'] for r in self.runs(sid) if r['state']=='dispatched'],['missed_once'])
  n=len(self.runs(sid)); mt.mt_sweep(t-2*DAY)   # the clock moves back two days
  self.assertEqual(len(self.runs(sid)),n)
  sid2=self.make(missed='skip'); self.tick(sid2,back=mt.LATE+60,times=2)
  self.assertNotIn('dispatched',[r['state'] for r in self.runs(sid2)])

 def test_a_revision_saved_during_the_run_is_named_not_tested(self):
  sid=self.make(); r1=rev(self.p); t=self.tick(sid)
  [task]=self.take(); mt.mt_sweep(t+1)
  self.assertEqual(self.runs(sid)[0]['state'],'running')
  save(self.p,{'app.py':'print(9)\n'},'during'); r2=rev(self.p)
  store.tasks_report(self.a,task['id'],'done',line('passed'))
  [r]=self.runs(sid); self.assertEqual((r['revision'],r['newer']),(r1,r2)); self.assertIn(f'revision {r2} was saved meanwhile',r['detail'])
  with self.assertRaises(ValueError): store.tasks_report(self.a,task['id'],'done',line('failed'))   # a duplicate answer changes nothing
  self.assertEqual(self.runs(sid)[0]['state'],'passed')

 def test_changed_commands_pause_the_schedule_and_an_old_client_is_an_infrastructure_failure(self):
  sid=self.make(); t=self.tick(sid)
  [task]=self.take(); store.tasks_report(self.a,task['id'],'done',line('passed'))
  t=self.tick(sid)
  [task]=self.take(); self.assertEqual(json.loads(task['name'])['commands'],'fp1')   # the bound commands travel with the job
  store.tasks_report(self.a,task['id'],'skipped',"The commands of check 'tests' here are not the ones approved\n"+line('changed',commands='fp2'))
  rep=store.maint_tests_get(self.p)['schedules'][0]
  self.assertEqual(rep['state'],'paused'); self.assertIn('changed since this schedule was approved',rep['reason'])
  store.maint_tests_state(self.p,sid,'on'); self.assertFalse(store.maint_tests_get(self.p)['schedules'][0]['bound'])   # rebound at the next run
  t=self.tick(sid)
  [task]=self.take(); store.tasks_report(self.a,task['id'],'skipped','Unknown task kind maint_test')
  self.assertEqual(self.runs(sid)[-1]['state'],'infra'); self.assertIn('aihub-1.84.0',self.runs(sid)[-1]['detail'])

 def test_turning_it_off_keeps_the_history_and_cancels_what_waits(self):
  sid=self.make(); self.tick(sid)
  store.maint_tests_state(self.p,sid,'off')
  [r]=self.runs(sid); self.assertEqual(r['state'],'cancelled'); self.assertEqual(self.take(),[])
  self.tick(sid,times=3); self.assertEqual(len(self.runs(sid)),1)   # off: nothing new
  self.assertEqual(store.maint_tests_get(self.p)['schedules'][0]['state'],'off')
  with self.assertRaises(ValueError): store.maint_tests_run_now(self.p,sid)
  store.maint_tests_state(self.p,sid,'on'); store.maint_tests_run_now(self.p,sid)
  self.assertEqual([r['how'] for r in self.runs(sid)][-1],'now')
 def test_a_computer_that_took_it_and_went_silent_is_an_infrastructure_failure(self):
  sid=self.make(); t=self.tick(sid)
  self.take(); mt.mt_sweep(t+1)
  with store.connect() as c: c.execute('UPDATE mt_runs SET started=started-? WHERE schedule=?',(20*60+mt.GRACE+60,sid))
  mt.mt_sweep(t+2); self.assertEqual(self.runs(sid)[0]['state'],'infra')
 def test_the_portal_calls_are_admin_operations(self):
  for name in ('maint_tests_inventory','maint_tests_preview','maint_tests_set','maint_tests_state','maint_tests_run_now','maint_tests_get','maint_tests_runs'):
   self.assertIn(name,operations.ADMIN)
