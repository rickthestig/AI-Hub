"""The live demonstration on the always-on host (hub 1.172.0 with client aihub-1.87.0; RUN-LIVE in the next delivery sequence;
hubstore/run_live.py, docs/run-live.md). A disposable project with a regression, an approved scheduled test that catches it, a repair that
reproduces it, the hub's own fix verified on the host, a dropped reply that changes nothing, one controller, one proposal and one decision, then
Clean up. No computer: its answers are reported by hand."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import run_live as rl
from hubweb import operations
__all__=['RunLiveTests']

def line(outcome,**kw): return 'Maintenance test: '+json.dumps(dict(dict(outcome=outcome,commands='drillfp'),**kw))


class RunLiveTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.host=store.tokens_create('Always-on '+self.t)['id']
  self.online()
  with store.connect() as c: c.execute("UPDATE rl_runs SET state='done' WHERE state IN ('running','waiting')")   # one at a time: earlier tests' runs end
 def online(self,when=None):
  with store.connect() as c: c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time() if when is None else when,self.host))
 def answer(self,outcome,status=None):
  """The host takes its waiting demonstration tasks and answers each; then the hub's sweep looks."""
  got=[t for t in store.tasks_claim(self.host) if t['kind']=='maint_test']
  for t in got: store.tasks_report(self.host,t['id'],status or ('done' if outcome=='passed' else 'failed'),line(outcome))
  self.online(); store.mt_sweep(); store.rl_sweep()
  return got
 def view(self): return store.run_live_get(self.rid)
 def steps(self): return [s['step'] for s in self.view()['steps'] if s['ok']]
 def start(self):
  v=store.run_live_start(self.host,'python:3.12-slim',by='owner')
  self.rid=v['id']; self.addCleanup(store.run_live_cleanup,v['id'])
  return v

 def test_the_whole_demonstration_ends_in_one_verified_decision(self):
  v=self.start()
  self.assertEqual(self.steps(),['setup','scheduled'])
  p=v['project']
  self.assertEqual(store.read_file(p,'calc.py',include_base64=False)['text'],rl.BAD)   # the regression is the latest revision
  [t]=self.answer('failed')   # the approved scheduled run catches it
  job=json.loads(t['name']); self.assertEqual((job['check'],job['image'],bool(job.get('network'))),('aihub-drill','python:3.12-slim',False))
  self.assertIn('caught',self.steps())
  [t]=self.answer('failed')   # the repair reproduces it
  self.assertEqual(json.loads(t['name']).get('overlay'),None)
  self.assertIn('reproduced',self.steps()); self.assertIn('patched',self.steps())
  [t]=self.answer('passed')   # the fix laid over the revision passes on the host
  self.assertEqual(sorted(json.loads(t['name'])['overlay']),['calc.py'])
  self.assertIn('verified',self.steps()); self.assertNotIn('dropped_reply',self.steps())
  self.assertEqual(store.read_file(p,'calc.py',include_base64=False)['text'],rl.BAD)   # nothing landed yet
  again=self.answer('failed')   # the dropped reply: the task is handed out again and a different answer comes back
  self.assertEqual([x['id'] for x in again],[t['id']])
  v=self.view()
  self.assertEqual(v['state'],'waiting'); self.assertEqual(self.steps(),list(rl.STEPS))
  self.assertEqual(v['counts'],dict(controllers=1,proposals=1,decisions_waiting=1,verify_results=1,deploys=0))
  self.assertEqual(v['repair_state'],'verified')   # the late, different answer changed nothing
  self.assertEqual(v['cost']['provider_calls'],0)
  self.assertIn('Approvals',v['next'])
  item=[i for i in store.approvals_inbox()['waiting'] if i['id']==v['proposal']]
  self.assertEqual(len(item),1); self.assertEqual(item[0]['repair']['state'],'verified')
  store.approval_approve(v['proposal'])   # the owner's yes lands the fix in the disposable project only
  self.assertEqual(store.read_file(p,'calc.py',include_base64=False)['text'],rl.GOOD)
  v=self.view(); self.assertEqual(v['proposal_state'],'approved'); self.assertTrue(v['landed_revision'])
  store.rl_sweep(); self.assertEqual(self.view()['state'],'waiting')   # nothing moves on after the decision
  key=self.view()  # clean up removes what it made
  store.run_live_cleanup(self.rid)
  with store.connect() as c:
   self.assertIsNone(c.execute('SELECT 1 FROM projects WHERE id=?',(p,)).fetchone())
   self.assertIsNone(c.execute("SELECT 1 FROM tokens WHERE label LIKE 'RUN-LIVE drill%' AND id IN (SELECT drill_key FROM rl_runs WHERE id=?)",(self.rid,)).fetchone())
  self.assertEqual(store.run_live_get(self.rid)['state'],'done')
  self.assertTrue(key['steps'])

 def test_start_is_refused_for_an_offline_computer_a_bad_image_or_a_second_run(self):
  self.online(time.time()-3600)
  with self.assertRaises(ValueError) as e: store.run_live_start(self.host)
  self.assertIn('not online',str(e.exception))
  self.online()
  with self.assertRaises(ValueError): store.run_live_start(self.host,'Not An Image')
  with self.assertRaises(ValueError): store.run_live_start('nobody')
  self.start()
  with self.assertRaises(ValueError) as e: store.run_live_start(self.host)
  self.assertIn('already running',str(e.exception))

 def test_a_host_without_the_drill_stops_it_with_the_steps_to_take(self):
  self.start()
  self.answer('skipped',status='skipped')
  v=self.view(); self.assertEqual(v['state'],'failed')
  self.assertIn('allow_drills',v['steps'][-1]['detail']); self.assertEqual(v['steps'][-1]['step'],'caught')

 def test_restarts_are_noted_and_nothing_is_done_twice(self):
  self.start()
  self.answer('failed')
  old=rl.BOOT; rl.BOOT='another-process'
  try:
   store.rl_sweep(); store.rl_sweep()
  finally: rl.BOOT=old
  self.assertEqual(self.view()['restarts']['controller'],1)
  with store.connect() as c:
   self.assertEqual(c.execute('SELECT count(*) FROM mf_repairs WHERE schedule=?',(self.view()['schedule'],)).fetchone()[0],1)
   seen=c.execute('SELECT facts FROM rl_runs WHERE id=?',(self.rid,)).fetchone()[0]
  # the receiver went quiet for five minutes while the hub kept looking, then checked in again
  facts=json.loads(seen); facts['last_seen']=time.time()-300; facts['last_look']=time.time()-30
  with store.connect() as c: c.execute('UPDATE rl_runs SET facts=? WHERE id=?',(json.dumps(facts),self.rid))
  self.online(); store.rl_sweep()
  self.assertEqual(self.view()['restarts']['receiver'],1)
  self.assertEqual([s['step'] for s in self.view()['steps']].count('caught'),1)

 def test_a_step_that_does_not_move_fails_the_demonstration(self):
  self.start()
  with store.connect() as c: c.execute('UPDATE rl_runs SET step_since=? WHERE id=?',(time.time()-3*3600,self.rid))
  store.rl_sweep()
  v=self.view(); self.assertEqual(v['state'],'failed'); self.assertIn('Nothing moved',v['steps'][-1]['detail'])
  self.assertIn('Clean up',v['next'])

 def test_operations_are_admin_only_and_reads_are_listed(self):
  for op in ('run_live_start','run_live_get','run_live_list','run_live_cleanup'): self.assertIn(op,operations.ADMIN)
  self.assertIn('run_live_get',operations.UNAUDITED); self.assertNotIn('run_live_start',operations.UNAUDITED)
  self.start(); self.assertIn(self.rid,[r['id'] for r in store.run_live_list()['runs']])
