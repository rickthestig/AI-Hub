"""Merge queue: combined change testing (hub 1.183.0; MERGE-QUEUE of the roadmap's longer-term features; hubstore/merge_queue.py,
docs/merge-queue.md). Two changes that pass alone and touch different files fail together: the queue finds the pair, leaves both intact,
lets an unrelated change through and tests again when the project moves on. No computer: its answers are given by hand."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import maint_tests as mt, merge_queue as mq
from hubweb import operations
__all__=['MergeQueueTests','MergeQueuePlanTests']


class MergeQueuePlanTests(unittest.TestCase):
 def run_plan(self,entries,bad):
  """Drive plan() to its verdict: a combination fails when it holds a pair in `bad`. Returns (verdict, tests run)."""
  known={}; ran=[]
  while True:
   kind,what=mq.plan(entries,known.get)
   if kind=='done': return what,ran
   ran.append(what); known[what]='failed' if any(set(p)<=set(what) for p in bad) else 'passed'

 def test_the_pair_is_found_and_the_rest_proceeds(self):
  v,ran=self.run_plan(['a','b','c','d'],[('b','d')])
  self.assertEqual({k:x[0] for k,x in v.items()},dict(a='ready',b='incompatible',c='ready',d='incompatible'))
  self.assertEqual((v['b'][1],v['d'][1]),('d','b'))
  self.assertIn(('b','d'),ran)

 def test_own_failures_and_group_failures(self):
  known={('a',):'passed',('b',):'failed',('c',):'passed',('a','c'):'passed'}
  kind,v=mq.plan(['a','b','c'],known.get)
  self.assertEqual((kind,v['b'][0],v['a'][0],v['c'][0]),('done','failed','ready','ready'))
  v,_=self.run_plan(['a','b','c'],[('a','b','c')])   # only the three together fail
  self.assertEqual(v['c'][0],'incompatible'); self.assertEqual(v['c'][1],'a+b'); self.assertEqual((v['a'][0],v['b'][0]),('ready','ready'))


class MergeQueueTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Queued '+self.t)['id']
  save(self.p,{'api.py':'def get(): return 1\n','consumer.py':'from api import get\n','docs.md':'# Docs\n'},'start')
  self.box=store.tokens_create('Docker box '+self.t)['id']; self.agent=store.tokens_create('Agent '+self.t)['id']
  with store.connect() as c:
   for k in (self.box,self.agent): c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.p,k))
   c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time(),self.box))
  self.sid=store.maint_tests_set(self.p,dict(check_name='tests',hosts=[self.box],schedule='every 6h',tz='UTC',image='python:3.12-slim'),approve=True)['saved']
  self.addCleanup(self.drop)
  rev=lambda:store.get_project(self.p,history=False)['revision']
  self.a=store.propose_change(self.p,rev(),'Rename get to fetch',[{'path':'api.py','content':'def fetch(): return 1\n'}],auth=self.agent)['id']
  self.b=store.propose_change(self.p,rev(),'Add a second consumer',[{'path':'report.py','content':'from api import get\nprint(get())\n'}],auth=self.agent)['id']
  self.d=store.propose_change(self.p,rev(),'Docs',[{'path':'docs.md','content':'# Docs\nMore.\n'}],auth=self.agent)['id']
 def drop(self):
  with store.connect() as c:
   c.execute("UPDATE change_proposals SET state='declined' WHERE project=? AND state='open'",(self.p,))
   c.execute("UPDATE mt_schedules SET state='off' WHERE id=?",(self.sid,)); c.execute('DELETE FROM mq_entries WHERE project=?',(self.p,))
 def answer(self):
  """The computer: a test fails when the temporary revision has fetch() in api.py and a file that still imports get."""
  n=0
  for t in [t for t in store.tasks_claim(self.box) if t['kind']=='maint_test']:
   job=json.loads(t['name']); ov=job.get('overlay') or {}
   renamed='api.py' in ov; uses_get='report.py' in ov
   out='failed' if renamed and uses_get else 'passed'
   self.runs.append(sorted(ov)); store.tasks_report(self.box,t['id'],'done' if out=='passed' else 'failed','Maintenance test: '+json.dumps(dict(outcome=out,commands='fp1')))
   n+=1
  mt.mt_sweep(); mq.mq_sweep()
  return n
 def drive(self,limit=40):
  self.runs=[]
  mq.mq_sweep()
  for _ in range(limit):
   if not self.answer(): break
  return store.merge_queue_view(self.p)

 def test_two_green_changes_that_break_together_are_held_and_the_rest_proceeds(self):
  store.merge_queue_set(self.p,self.sid)
  for x in (self.a,self.b,self.d): store.merge_queue_add(self.p,x)
  v=self.drive()
  st={e['proposal']:e for e in v['entries']}
  self.assertEqual(st[self.a]['state'],'incompatible'); self.assertEqual(st[self.a]['partner'],self.b)
  self.assertEqual(st[self.b]['state'],'incompatible'); self.assertEqual(st[self.b]['partner'],self.a)
  self.assertEqual(st[self.d]['state'],'ready')
  failing=[t for t in v['tests'] if t['outcome']=='failed']
  self.assertTrue(failing); self.assertEqual(sorted(failing[0]['changes']),sorted([self.a,self.b]))
  ev=store.merge_queue_test(self.p,failing[0]['id']); self.assertIn('Revision',ev['reproduce'])
  with store.connect() as c:   # nothing was edited, declined or saved
   self.assertEqual({r['state'] for r in c.execute('SELECT state FROM change_proposals WHERE id IN (?,?,?)',(self.a[7:],self.b[7:],self.d[7:]))},{'open'})
  self.assertEqual(store.get_project(self.p,history=False)['revision'],1)
  self.assertTrue(all(x['how']!='merge' for x in store.maint_tests_get(self.p)['schedules'][0]['runs']))   # out of the schedule's own report
  from hubstore import proposals
  self.assertIn(mq._extras,proposals.ITEM_EXTRAS)
  with store.connect() as c: x=mq._extras(c,dict(id=self.a[7:]))
  self.assertEqual((x['merge_queue']['state'],x['merge_queue']['partner']),('incompatible',self.b))   # Approvals shows it beside the change

 def test_results_go_stale_when_the_base_moves(self):
  store.merge_queue_set(self.p,self.sid)
  store.merge_queue_add(self.p,self.d)
  v=self.drive(); self.assertEqual(v['entries'][0]['state'],'ready'); self.assertEqual(v['stale_results'],0)
  save(self.p,{'other.txt':'x'},'someone saved')
  v=store.merge_queue_view(self.p)
  self.assertGreater(v['stale_results'],0); self.assertEqual(v['entries'][0]['state'],'testing')
  v=self.drive(); self.assertEqual(v['entries'][0]['state'],'ready'); self.assertEqual(v['entries'][0]['revision'],2)

 def test_a_landed_change_leaves_and_bad_input(self):
  with self.assertRaises(ValueError): store.merge_queue_add(self.p,self.a)   # not on yet
  with self.assertRaises(ValueError): store.merge_queue_set(self.p,'no-such')
  store.merge_queue_set(self.p,self.sid); store.merge_queue_add(self.p,self.a)
  with self.assertRaises(ValueError): store.merge_queue_add(self.p,self.a)
  with self.assertRaises(ValueError): store.merge_queue_order(self.p,[self.a,self.b])
  with store.connect() as c: c.execute("UPDATE change_proposals SET state='declined' WHERE id=?",(self.a[7:],))
  self.assertEqual(store.merge_queue_view(self.p)['entries'],[])

 def test_wiring(self):
  for n in ('merge_queue_set','merge_queue_add','merge_queue_remove','merge_queue_order','merge_queue_view','merge_queue_test'): self.assertIn(n,operations.ADMIN)
  self.assertIn('merge_queue_view',operations.UNAUDITED); self.assertNotIn('merge_queue_set',operations.UNAUDITED)
  self.assertIn('merge',mt.SIDE_HOWS)
