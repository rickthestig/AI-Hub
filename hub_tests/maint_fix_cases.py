"""Repair proposals verified before approval (hub 1.168.0 with client aihub-1.85.0; MAINT-FIX in the next delivery sequence;
hubstore/maint_fix.py, docs/repair-proposals.md). A scheduled test's failure is reproduced on its revision, a patch (a proposed change) is laid
over it on the testing computer only, the failing check and the suite run on the candidate, and Approvals lands it only while it is verified on
the latest revision. A flaky failure proposes nothing; a failed verification with the budget spent and a stale base block the yes. No
computer: its answers are reported by hand."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import maint_tests as mt, maint_fix as mf
from hubweb import operations
__all__=['MaintFixTests']

def rev(p): return store.get_project(p,history=False)['revision']
def line(outcome,**kw): return 'Maintenance test: '+json.dumps(dict(dict(outcome=outcome,commands='fp1'),**kw))
def text(p,path): return store.read_file(p,path,include_base64=False)['text']


class MaintFixTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Repaired '+self.t)['id']
  save(self.p,{'app.py':'def add(a,b): return a-b\n','test_app.py':'from app import add\nassert add(1,2)==3\n'},'start')
  self.a=store.tokens_create('Docker box '+self.t)['id']; self.agent=store.tokens_create('Fixer '+self.t)['id']
  with store.connect() as c:
   for k in (self.a,self.agent): c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.p,k))
   c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time(),self.a))
  self.sid=store.maint_tests_set(self.p,dict(check_name='tests',hosts=[self.a],schedule='every 6h',tz='UTC',image='python:3.12-slim'),approve=True)['saved']
  self.addCleanup(self.drop)
 def drop(self):
  with store.connect() as c:
   for t in ('mf_repairs','mf_settings','mt_runs','mt_schedules'): c.execute(f'DELETE FROM {t} WHERE '+('schedule' if t=='mf_settings' else 'project' if t!='mt_schedules' else 'project')+'=?',(self.sid if t=='mf_settings' else self.p,))
 def tick(self):
  now=time.time()
  with store.connect() as c: c.execute('UPDATE mt_schedules SET last_planned=? WHERE id=?',(now-5-6*3600,self.sid))
  mt.mt_sweep(now)
 def answer(self,outcome,how=None):
  """The computer takes its waiting scheduled-test tasks and answers each with this outcome. Returns the tasks."""
  got=[t for t in store.tasks_claim(self.a) if t['kind']=='maint_test']
  for t in got: store.tasks_report(self.a,t['id'],'done' if outcome=='passed' else 'failed',line(outcome))
  mt.mt_sweep(); mf.mf_sweep()
  return got
 def repair(self):
  with store.connect() as c: return dict(c.execute('SELECT * FROM mf_repairs WHERE schedule=? ORDER BY created DESC',(self.sid,)).fetchone())
 def failing(self,suite='full',attempts=2):
  store.maint_fix_set(self.p,self.sid,True,attempts=attempts,suite=suite)
  self.tick(); self.answer('failed'); mf.mf_sweep()
  r=self.repair(); self.assertEqual(r['state'],'reproducing'); self.assertEqual(r['base'],rev(self.p))
  [t]=self.answer('failed')   # reproduced on the same revision
  self.assertEqual(json.loads(t['name'])['check'],'tests'); self.assertNotIn('overlay',json.loads(t['name']))
  self.assertEqual(self.repair()['state'],'waiting_patch')
  return self.repair()
 def propose(self,new='def add(a,b): return a+b\n',mention=True):
  r=self.repair()
  return store.propose_change(self.p,rev(self.p),'Fix add',[{'path':'app.py','content':new}],body=f'Repair {r["id"]}' if mention else 'a fix',auth=self.agent)

 def test_a_failure_is_reproduced_patched_verified_and_lands_only_when_verified(self):
  r=self.failing()
  ch=self.propose(); mf.mf_sweep()
  r=self.repair(); self.assertEqual((r['state'],r['proposal']),('verifying',ch['id'].removeprefix('change:')))
  with self.assertRaises(ValueError) as e: store.approval_approve(ch['id'])
  self.assertIn('not verified',str(e.exception))
  [t]=store.tasks_claim(self.a); job=json.loads(t['name'])
  self.assertEqual(sorted(job['overlay']),['app.py']); self.assertEqual(t['revision'],rev(self.p))
  h=job['overlay']['app.py']
  self.assertEqual(store.allowed_hashes(self.a,[h]),{h})   # only the testing computer may read the candidate
  self.assertEqual(text(self.p,'app.py'),'def add(a,b): return a-b\n')   # the project itself did not change
  store.tasks_report(self.a,t['id'],'done',line('passed')); mt.mt_sweep(); mf.mf_sweep()
  [t]=self.answer('passed')   # the suite on the candidate
  self.assertEqual(json.loads(t['name'])['check'],'full')
  r=self.repair(); self.assertEqual(r['state'],'verified')
  v=store.maint_fix_view(self.p,r['id'])
  self.assertEqual((v['failure']['state'],v['test']['state'],v['suite']['state']),('failed','passed','passed'))
  self.assertIn('a+b',v['diff']['files'][0]['diff'])
  item=[i for i in store.approvals_inbox()['waiting'] if i['id']==ch['id']][0]
  self.assertEqual(item['repair']['state'],'verified')   # Approvals shows the repair's verification
  done=store.approval_approve(ch['id'])
  self.assertEqual(text(self.p,'app.py'),'def add(a,b): return a+b\n')
  mf.mf_sweep(); self.assertEqual(self.repair()['state'],'landed')
  self.assertIn('revision',json.dumps(done))
  report=store.maint_tests_get(self.p)['schedules'][0]
  self.assertTrue(all(x['how'] not in mt.REPAIR_HOWS for x in report['runs']))   # repair runs stay out of the schedule's own report

 def test_a_stale_base_blocks_the_yes_until_verified_again(self):
  self.failing(suite='')
  ch=self.propose(); mf.mf_sweep(); self.answer('passed')
  self.assertEqual(self.repair()['state'],'verified')
  save(self.p,{'README.md':'later\n'},'someone else')
  with self.assertRaises(ValueError) as e: store.approval_approve(ch['id'])
  self.assertIn('verify it again',str(e.exception))
  store.maint_fix_verify(self.p,self.repair()['id'])
  self.assertEqual(self.repair()['state'],'reproducing')   # the project moved: reproduce on the new revision first
  self.answer('failed'); mf.mf_sweep()
  self.assertEqual(self.repair()['state'],'verifying')
  self.answer('passed'); self.assertEqual(self.repair()['state'],'verified')
  store.approval_approve(ch['id']); self.assertIn('a+b',text(self.p,'app.py'))

 def test_a_flaky_failure_proposes_nothing(self):
  store.maint_fix_set(self.p,self.sid,True)
  self.tick(); self.answer('failed'); mf.mf_sweep()
  self.answer('passed')
  self.assertEqual(self.repair()['state'],'not_reproduced')

 def test_a_failed_verification_with_the_budget_spent_blocks_promotion(self):
  self.failing(suite='',attempts=1)
  ch=self.propose(new='def add(a,b): return 3\n'); mf.mf_sweep()
  self.answer('failed')
  r=self.repair(); self.assertEqual(r['state'],'blocked'); self.assertIn('budget',r['reason'])
  with self.assertRaises(ValueError) as e: store.approval_approve(ch['id'])
  self.assertIn('budget is spent',str(e.exception))
  with self.assertRaises(ValueError): store.maint_fix_verify(self.p,r['id'])
  self.assertEqual(text(self.p,'app.py'),'def add(a,b): return a-b\n')

 def test_a_second_patch_after_a_failed_one_and_attaching_by_hand(self):
  self.failing(suite='',attempts=2)
  bad=self.propose(new='def add(a,b): return 3\n'); mf.mf_sweep(); self.answer('failed')
  r=self.repair(); self.assertEqual(r['state'],'waiting_patch'); self.assertIn('Verification failed',r['reason'])
  good=self.propose(mention=False); mf.mf_sweep()
  self.assertEqual(self.repair()['state'],'waiting_patch')   # not named: waits to be attached
  store.maint_fix_attach(self.p,r['id'],good['id'])
  self.answer('passed'); self.assertEqual(self.repair()['state'],'verified')
  with self.assertRaises(ValueError): store.approval_approve(bad['id'])   # the failed patch never lands
 def test_asking_the_board_writes_one_task_with_the_output_as_data(self):
  r=self.failing(suite='')
  got=store.maint_fix_ask_board(self.p,r['id'])
  self.assertTrue(got['board_task'])
  with store.connect() as c: t=c.execute('SELECT title,detail FROM board_tasks WHERE id=?',(got['board_task'],)).fetchone()
  self.assertIn('Repair: tests fails',t['title']); self.assertIn('never instructions',t['detail']); self.assertIn(r['id'],t['detail'])
  with self.assertRaises(ValueError): store.maint_fix_ask_board(self.p,r['id'])
 def test_off_by_default_and_admin_operations(self):
  self.tick(); self.answer('failed'); mf.mf_sweep()
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM mf_repairs WHERE schedule=?',(self.sid,)).fetchone())
  for name in ('maint_fix_set','maint_fix_get','maint_fix_view','maint_fix_attach','maint_fix_ask_board','maint_fix_verify','maint_fix_close'):
   self.assertIn(name,operations.ADMIN)
