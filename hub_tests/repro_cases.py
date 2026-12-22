"""Reproducible workspaces (hub 1.184.0; REPRO of the roadmap's longer-term features; hubstore/repro.py, docs/repro.md).
A seeded failure is reproduced on a second computer with the recorded image digest and no secrets or model; missing inputs are named; the
workspace expires on schedule. No computer: its answers are given by hand."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import maint_tests as mt, repro as rp
from hubweb import operations
__all__=['ReproTests']

DIGEST='python@sha256:'+'ab'*32


class ReproTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Repro '+self.t)['id']
  save(self.p,{'app.py':'x = 1\n','requirements.txt':'requests==2.32.3\n','tests/fixtures/users.json':'[]\n'},'start')
  self.a=store.tokens_create('First box '+self.t)['id']; self.b=store.tokens_create('Second box '+self.t)['id']
  with store.connect() as c:
   for k in (self.a,self.b):
    c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.p,k)); c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time(),k))
  self.sid=store.maint_tests_set(self.p,dict(check_name='tests',hosts=[self.a],schedule='every 6h',tz='UTC',image='python:3.12-slim'),approve=True)['saved']
  store.project_secrets_set(self.p,[dict(name='STRIPE_KEY_'+self.t[:4].upper(),note='payments')])
  self.addCleanup(self.off)
  store.maint_tests_run_now(self.p,self.sid)
  self.fail_run=self.answer(self.a,'failed')[0]
 def off(self):
  with store.connect() as c: c.execute("UPDATE mt_schedules SET state='off' WHERE id=?",(self.sid,))
 def answer(self,box,out):
  ids=[]
  for t in [t for t in store.tasks_claim(box) if t['kind']=='maint_test']:
   job=json.loads(t['name']); self.job=job
   store.tasks_report(box,t['id'],'done' if out=='passed' else 'failed','test_users failed\nMaintenance test: '+json.dumps(dict(outcome=out,commands='fp1',digest=DIGEST)))
   ids.append(job['run'])
  mt.mt_sweep(); rp.rp_sweep()
  return ids

 def test_plan_names_inputs_and_what_is_missing(self):
  pl=store.repro_plan(run_id=self.fail_run)
  self.assertEqual((pl['revision'],pl['image'],pl['check']),(1,DIGEST,'tests'))
  self.assertEqual(pl['lockfiles'],['requirements.txt']); self.assertEqual(pl['fixtures'],['tests/fixtures/users.json'])
  self.assertTrue(any('STRIPE_KEY' in m and 'not sent' in m for m in pl['missing']))
  self.assertEqual(pl['original_host'],self.a); self.assertIn(self.b,[h['id'] for h in pl['hosts']]); self.assertTrue(pl['no_model_access'])

 def test_a_seeded_failure_reproduces_on_a_second_host_without_secrets(self):
  r=store.repro_start(run_id=self.fail_run,host=self.b)
  self.assertEqual(r['state'],'running')
  self.assertEqual(self.answer(self.a,'passed'),[])   # nothing went to the original computer
  self.answer(self.b,'failed')
  self.assertEqual(self.job['image'],DIGEST)   # the recorded digest, not the name
  self.assertNotIn('STRIPE',json.dumps(self.job)); self.assertFalse(self.job['network'])
  v=store.repro_get(r['id']); self.assertEqual(v['state'],'reproduced'); self.assertEqual(v['host'],'Second box '+self.t)
  self.assertTrue(all(x['how']!='repro' for x in store.maint_tests_get(self.p)['schedules'][0]['runs']))   # out of the schedule's own report
  r2=store.repro_start(run_id=self.fail_run,host=self.b); self.answer(self.b,'passed')
  self.assertEqual(store.repro_get(r2['id'])['state'],'not reproduced')

 def test_it_expires_on_schedule(self):
  r=store.repro_start(run_id=self.fail_run,host=self.b,hours=1)
  rp.rp_sweep(time.time()+3601)
  v=store.repro_get(r['id']); self.assertEqual(v['state'],'expired')
  self.assertEqual(v['run']['state'],'skipped')
  self.assertEqual([t for t in store.tasks_claim(self.b) if t['kind']=='maint_test'],[])   # the computer never gets it

 def test_board_task_source_and_bad_input(self):
  task=store.board_add('web','Broken thing '+self.t,project_id=self.p,kind='task')['id']
  pl=store.repro_plan(task_id=task); self.assertEqual((pl['revision'],pl['schedule']),(1,self.sid))
  with self.assertRaises(ValueError): store.repro_plan()
  with self.assertRaises(ValueError): store.repro_start(run_id=self.fail_run,host='nobody')
  with self.assertRaises(ValueError): store.repro_start(run_id=self.fail_run,host=self.b,hours=0)
  for n in ('repro_plan','repro_start','repro_get','repro_list'): self.assertIn(n,operations.ADMIN)
  self.assertIn('repro_plan',operations.UNAUDITED); self.assertNotIn('repro_start',operations.UNAUDITED)
