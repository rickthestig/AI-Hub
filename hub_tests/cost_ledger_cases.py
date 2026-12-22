"""The cost ledger (hub 1.173.0; P0 COST-LEDGER of the ranked proposals; hubstore/cost_ledger.py, docs/cost-ledger.md). Each board attempt's
estimate, hold and reported cost are reconciled once: out-of-order, duplicate and corrected reports settle once, a retry has its own identity,
and unknown cost stays visible across restarts and a new month."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import time
import store
from hubstore import cost_ledger as cl, work_log
from hubweb import operations
__all__=['CostLedgerTests']


class CostLedgerTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Ledger '+self.t)['id']
  self.key=store.tokens_create('Worker '+self.t)['id']; self.other=store.tokens_create('Stranger '+self.t)['id']
  with store.connect() as c: c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.p,self.key))
  store.setup_route_rules_set(self.p,caps=dict(spend_month=50,reserve_usd=2))
  self.addCleanup(store.setup_route_rules_set,self.p,reset=True)
  self.task=store.board_add('web','Ledger task '+self.t,project_id=self.p,kind='task')['id']
  cl.cl_sweep()
 def send(self,at=None):
  """The board hands the task out once: a hand-off to the worker key and its attempt row."""
  hid='h'+tag()+tag(); now=time.time() if at is None else at
  with store.connect() as c:
   c.execute("INSERT INTO prompt_handoffs(id,from_device,from_pc,to_device,prompt,agent,created,status) VALUES(?,?,?,?,?,?,?,?)",(hid,'web','',self.key,'work','claude',now,'claimed'))
   c.execute("UPDATE board_tasks SET status='underway',handoff=? WHERE id=?",(hid,self.task))
   work_log.wl_attempt(c,self.task,hid,'work','',f'Handed to the worker',now)
  return hid
 def end(self,status='done'):
  with store.connect() as c: c.execute("UPDATE board_tasks SET status=?,handoff='' WHERE id=?",(status,self.task))
 def report(self,hid,event,seq=0,final=False,key=None,**kw):
  e=dict(dict(input=1000,output=500,model='claude-sonnet-4-5',event=event,handoff=hid,seq=seq,final=final),**kw)
  store.usage_tokens_report(key or self.key,[e])
 def attempt(self,hid):
  cl.cl_sweep()
  with store.connect() as c: r=c.execute('SELECT id FROM cl_attempts WHERE handoff=?',(hid,)).fetchone()
  return store.cost_ledger_attempt(r['id'])

 def test_out_of_order_duplicate_and_corrected_reports_settle_once(self):
  hid=self.send(); a=self.attempt(hid)
  self.assertEqual((a['state'],a['estimate'],a['cost']),('held',2.0,None))   # the estimate is held while the work is out
  self.report(hid,'run',seq=2,cost=0.40)
  self.report(hid,'run',seq=1,cost=9.00)   # an older report arriving late changes nothing
  self.report(hid,'run',seq=2,cost=9.00)   # the same report again changes nothing
  a=self.attempt(hid); self.assertEqual((a['state'],a['cost'],a['reports']),('held',0.4,1))
  self.report(hid,'run',seq=3,cost=0.55,final=True)   # a correction, and the last report
  self.end(); a=self.attempt(hid)
  self.assertEqual((a['state'],a['cost'],a['adjustments']),('settled',0.55,0)); settled=a['settled']
  self.report(hid,'run',seq=4,cost=0.60,final=True)   # a later correction adjusts the amount; it does not settle again
  a=self.attempt(hid); self.assertEqual((a['state'],a['cost'],a['adjustments'],a['settled']),('settled',0.6,1,settled))
  v=store.cost_ledger(project=self.p)['totals']
  self.assertEqual((v['settled'],v['settled_attempts'],v['estimated'],v['held']),(0.6,1,2.0,0))

 def test_a_retry_has_its_own_identity(self):
  first=self.send(); self.end('todo'); second=self.send()
  self.report(second,'r',cost=0.3,final=True)
  a1,a2=self.attempt(first),self.attempt(second)
  self.assertNotEqual(a1['id'],a2['id'])
  self.assertEqual((a1['state'],a1['cost']),('unknown',None))   # the first send ended and nothing came for it
  self.assertEqual(a2['cost'],0.3)
  v=store.cost_ledger(project=self.p)['totals']
  self.assertEqual((v['unknown_attempts'],v['unknown_estimate'],v['held_attempts'],v['settled_attempts']),(1,2.0,0,1))   # a final report replaces the hold

 def test_unknown_cost_stays_visible_across_a_restart_and_a_new_month(self):
  last_month=time.time()-40*86400
  hid=self.send(at=last_month); self.end()
  with store.connect() as c: c.execute("UPDATE cl_state SET value='0' WHERE name='last_attempt'")   # as after a restart that forgot nothing but its place
  cl.cl_sweep(); cl.cl_sweep()
  with store.connect() as c: self.assertEqual(c.execute('SELECT count(*) FROM cl_attempts WHERE handoff=?',(hid,)).fetchone()[0],1)
  v=store.cost_ledger(project=self.p)
  self.assertEqual(v['carried']['attempts'],1); self.assertEqual(v['carried']['items'][0]['handoff'],hid)
  self.assertEqual(v['totals']['attempts'],0)   # it belongs to its own month
  self.report(hid,'late',cost=0.2)   # it reports late: it settles once the reports go quiet
  cl.cl_sweep(time.time()+cl.SETTLE_QUIET+5)
  self.assertEqual(store.cost_ledger(project=self.p)['carried']['attempts'],0)
  self.assertEqual(self.attempt(hid)['state'],'settled')

 def test_only_the_key_holding_the_hand_off_reports_on_it(self):
  hid=self.send()
  with store.connect() as c: c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.p,self.other))
  self.report(hid,'x',cost=5.0,key=self.other)
  self.assertEqual(self.attempt(hid)['reports'],0)
  self.report(hid,'y',input=1000000,output=0,model='no-such-model-'+self.t,final=True); self.end()
  a=self.attempt(hid); self.assertEqual((a['state'],a['cost'],a['unpriced_tokens']),('settled',0.0,1000000))   # unpriced tokens are shown, not guessed
  with self.assertRaises(ValueError): self.report(hid,'z',seq=-1)

 def test_ops_are_admin_reads(self):
  for op in ('cost_ledger','cost_ledger_attempt'): self.assertIn(op,operations.ADMIN); self.assertIn(op,operations.UNAUDITED)
  self.assertIn('estimated',store.cost_ledger()['totals'])
