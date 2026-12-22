"""Find the revision that broke a scheduled test (hub 1.176.0; P1 BISECT of the ranked proposals; hubstore/regress_bisect.py, docs/bisect.md).
A seeded fault resolves to the revision that introduced it within budget; flaky results, revisions that cannot be tested and pruned history
give a range instead of a false culprit. No computer: its answers are reported by hand."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import maint_tests as mt, regress_bisect as bs
from hubweb import operations
__all__=['BisectTests']


class BisectTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Bisected '+self.t)['id']
  for i in range(1,17): save(self.p,{'n.txt':str(i)},f'step {i}')   # revisions 1 to 16; the fault comes in at revision 11
  self.a=store.tokens_create('Docker box '+self.t)['id']
  with store.connect() as c:
   c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.p,self.a))
   c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time(),self.a))
  self.sid=store.maint_tests_set(self.p,dict(check_name='tests',hosts=[self.a],schedule='every 6h',tz='UTC',image='python:3.12-slim'),approve=True)['saved']
  self.addCleanup(self.off)
 def off(self):
  with store.connect() as c: c.execute("UPDATE mt_schedules SET state='off' WHERE id=?",(self.sid,))
 def answer(self,judge):
  """Run every waiting test task: judge(revision, nth time that revision ran) gives the outcome. Returns how many ran."""
  n=0
  for t in [t for t in store.tasks_claim(self.a) if t['kind']=='maint_test']:
   self.seen[t['revision']]=self.seen.get(t['revision'],0)+1
   out=judge(t['revision'],self.seen[t['revision']])
   store.tasks_report(self.a,t['id'],'done' if out=='passed' else 'failed',
                      'Maintenance test: '+json.dumps(dict(outcome=out,commands='fp1')))
   n+=1
  mt.mt_sweep(); bs.bs_sweep()
  return n
 def drive(self,judge,limit=60):
  self.seen={}
  for _ in range(limit):
   if not self.answer(judge): break
  return store.bisect_get(self.bid)
 def start(self,**kw):
  e=store.bisect_estimate(self.p,self.sid,good=2,bad=16)
  v=store.bisect_start(self.p,self.sid,good=2,bad=16,**kw); self.bid=v['id']
  return e

 def test_a_seeded_fault_resolves_to_its_revision_within_budget(self):
  e=self.start()
  self.assertEqual((e['revisions_between'],e['runs']),(13,8)); self.assertTrue(e['minutes']>0)
  v=self.drive(lambda rev,n:'failed' if rev>=11 else 'passed')
  self.assertEqual((v['state'],v['culprit']),('found',11)); self.assertIn('run twice',v['why'])
  self.assertLessEqual(v['used'],e['budget_suggested'])
  report=store.maint_tests_get(self.p)['schedules'][0]
  self.assertTrue(all(x['how']!='bisect' for x in report['runs']))   # its runs stay out of the schedule's own report
  with store.connect() as c: self.assertEqual(c.execute("SELECT count(*) FROM mf_repairs WHERE schedule=?",(self.sid,)).fetchone()[0],0)

 def test_a_flaky_answer_gives_a_range_not_a_culprit(self):
  self.start()
  v=self.drive(lambda rev,n:'failed' if rev>=11 and not (rev==11 and n==2) else 'passed')   # revision 11 passes when run again
  self.assertEqual(v['state'],'range'); self.assertIsNone(v['culprit']); self.assertIn('flaky',v['why'])
  self.assertEqual((v['range']['after'],v['range']['up_to']),(10,11))

 def test_untestable_and_pruned_revisions_stay_in_the_range(self):
  self.start()
  v=self.drive(lambda rev,n:'infra' if rev==10 else 'failed' if rev>=11 else 'passed')
  self.assertEqual(v['state'],'range'); self.assertIn('could not be tested',v['why']); self.assertEqual(v['untestable'],{'10':'infra'})
  self.assertEqual((v['range']['after'],v['range']['up_to']),(9,11))
  with self.assertRaises(ValueError): store.bisect_start(self.p,self.sid,good=16,bad=2)

 def test_pruned_history_stays_in_the_range(self):
  with store.connect() as c:   # revision 10 was pruned: it has no files to test
   c.execute('DELETE FROM checkpoints WHERE project=? AND revision=10',(self.p,))
   c.execute('INSERT OR REPLACE INTO pruned(project,revision,created,summary,model,device) VALUES(?,?,?,?,?,?)',(self.p,10,time.time(),'gone','',''))
  self.assertEqual(store.bisect_estimate(self.p,self.sid,good=2,bad=16)['pruned_between'],[10])
  self.start()
  v=self.drive(lambda rev,n:'failed' if rev>=10 else 'passed')   # the fault came in with the pruned revision
  self.assertEqual(v['state'],'range'); self.assertIn('pruned',v['why']); self.assertEqual((v['range']['after'],v['range']['up_to']),(9,11))

 def test_the_budget_ends_it_with_a_range(self):
  self.start(budget=4)
  v=self.drive(lambda rev,n:'failed' if rev>=11 else 'passed')
  self.assertEqual((v['state'],v['used']),('range',4)); self.assertIn('ran out',v['why'])
  self.assertTrue(v['range']['after']<11<=v['range']['up_to'])

 def test_wrong_ends_and_ops(self):
  self.start()
  v=self.drive(lambda rev,n:'passed')   # the bad end passes: nothing to look for
  self.assertEqual(v['state'],'failed'); self.assertIn('did not fail',v['why'])
  with self.assertRaises(ValueError): store.bisect_estimate(self.p,self.sid)   # no runs to go by
  for op in ('bisect_estimate','bisect_start','bisect_get','bisect_list','bisect_cancel'): self.assertIn(op,operations.ADMIN)
  self.assertNotIn('bisect_start',operations.UNAUDITED)
