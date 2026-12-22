"""What runs next (hub 1.206.0; UX-18 in docs/orchestration-roadmap.md; hubstore/upcoming.py upcoming_runs).
Scheduled tests, routines and automation windows in one time-ordered list with their zone and computer; an estimate only from a past run and
labelled as one; two runs on one computer at once named as a conflict; a clock change before a run said; nothing is changed."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import time
import store
from hubweb import operations
__all__=['UpcomingTests']

class UpcomingTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Upcoming '+self.t)['id']
  save(self.p,{'app.py':'print(1)\n'},'start')
  self.a=store.tokens_create('Runner '+self.t)['id']
  with store.connect() as c: c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.p,self.a)); c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time(),self.a))
  self.addCleanup(self.drop)
 def drop(self):
  with store.connect() as c:
   c.execute('DELETE FROM mt_runs WHERE project=?',(self.p,)); c.execute('DELETE FROM mt_schedules WHERE project=?',(self.p,)); c.execute('DELETE FROM ac_policies WHERE project=?',(self.p,))
 def mine(self,got): return [i for i in got['items'] if i.get('project')==self.p]
 def test_tests_on_one_computer_at_once_conflict_and_estimates_are_labelled(self):
  for name in ('unit','lint'):
   store.maint_tests_set(self.p,dict(name=name,check_name=name,hosts=[self.a],schedule='every 6h',tz='UTC',timeout=20,image='python:3.12-slim'),approve=True)
  with store.connect() as c: c.execute('UPDATE mt_schedules SET last_planned=NULL WHERE project=?',(self.p,))
  before=self.mine(store.upcoming_runs(48))
  tests=[i for i in before if i['kind']=='test']
  self.assertGreaterEqual(len(tests),2,before)
  self.assertEqual([i['at'] for i in tests],sorted(i['at'] for i in tests))
  self.assertEqual(tests[0]['estimate_label'],'Length unknown')   # no run yet: no number is made up
  self.assertTrue(all(t['hosts']==['Runner '+self.t] and t['zone']=='UTC' for t in tests))
  first=[i for i in tests if i['at']==tests[0]['at']]
  if len(first)>1: self.assertTrue(first[0]['conflict'] and first[1]['conflict'])
 def test_windows_and_the_read_changes_nothing(self):
  store.control_set(self.p,dict(window=dict(days=[0,1,2,3,4,5,6],start='00:00',end='00:30',tz='America/Chicago')))
  got=store.upcoming_runs(48)
  w=[i for i in self.mine(got) if i['kind']=='window']
  self.assertTrue(w); self.assertEqual(w[0]['zone'],'America/Chicago'); self.assertEqual(w[0]['estimate_label'],'')
  with store.connect() as c: before=(c.execute('SELECT count(*) FROM ac_events').fetchone()[0],c.execute('SELECT count(*) FROM mt_runs').fetchone()[0])
  store.upcoming_runs(48)
  with store.connect() as c: after=(c.execute('SELECT count(*) FROM ac_events').fetchone()[0],c.execute('SELECT count(*) FROM mt_runs').fetchone()[0])
  self.assertEqual(before,after)   # a read: nothing written, nothing started
 def test_clock_change_words_and_limits(self):
  from hubstore.upcoming import _clock_change
  import datetime
  t1=datetime.datetime(2027,3,13,12,tzinfo=datetime.timezone.utc).timestamp(); t2=datetime.datetime(2027,3,15,12,tzinfo=datetime.timezone.utc).timestamp()
  self.assertIn('forward 60 minutes',_clock_change('America/Chicago',t1,t2))
  self.assertEqual(_clock_change('UTC',t1,t2),''); self.assertEqual(_clock_change('',t1,t2),'')
  self.assertEqual(store.upcoming_runs(0)['hours'],1.0); self.assertEqual(store.upcoming_runs(10**6)['hours'],168.0)
  with self.assertRaises(ValueError): store.upcoming_runs('soon')
 def test_wiring(self):
  self.assertIn('upcoming_runs',operations.ADMIN); self.assertNotIn('upcoming_runs',operations.OPS); self.assertIn('upcoming_runs',operations.UNAUDITED)
