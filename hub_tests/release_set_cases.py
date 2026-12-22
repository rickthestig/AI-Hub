"""Coordinated releases (hub 1.187.0; RELEASE-SET of the roadmap's longer-term features; hubstore/release_set.py, docs/release-sets.md).
During a three-service rehearsal the second stage fails: the third is stopped, the first's evidence is kept, nothing is sent twice, and an
irreversible migration waits for an owner's decision. No computer: its answers are given by hand."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import maint_tests as mt, release_set as rs
from hubweb import operations
__all__=['ReleaseSetTests']


class ReleaseSetTests(unittest.TestCase):
 def setUp(self):
  self.t=tag()
  self.box=store.tokens_create('Docker box '+self.t)['id']
  self.api=store.create_project('Orders API '+self.t)['id']
  save(self.api,{'contracts/provides.json':json.dumps(dict(endpoints={'GET /orders/{id}':dict(fields={'id':'string'})})),'deploy/release.json':json.dumps(dict(schema=1))},'api')
  self.shop=store.create_project('Shop '+self.t)['id']
  save(self.shop,{f'contracts/uses/{self.api}.json':json.dumps(dict(provider=self.api,endpoints={'GET /orders/{id}':dict(fields=['id'])}))},'shop')
  self.mail=store.create_project('Mailer '+self.t)['id']
  save(self.mail,{f'contracts/uses/{self.shop}.json':json.dumps(dict(provider=self.shop,endpoints={}))},'mail')
  self.sids=[]
  with store.connect() as c: c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time(),self.box))
  for p in (self.api,self.shop,self.mail):
   with store.connect() as c: c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(p,self.box))
   self.sids.append(store.maint_tests_set(p,dict(check_name='tests',hosts=[self.box],schedule='every 6h',tz='UTC',image='python:3.12-slim'),approve=True)['saved'])
  self.addCleanup(self.off)
 def off(self):
  with store.connect() as c:
   for s in self.sids: c.execute("UPDATE mt_schedules SET state='off' WHERE id=?",(s,))
 def answer(self,judge):
  """The computer: judge(project) gives each run's outcome. Returns the projects it ran."""
  ran=[]
  for t in [t for t in store.tasks_claim(self.box) if t['kind']=='maint_test']:
   out=judge(t['project']); ran.append(t['project'])
   store.tasks_report(self.box,t['id'],'done' if out=='passed' else 'failed','Maintenance test: '+json.dumps(dict(outcome=out,commands='fp1')))
  mt.mt_sweep(); rs.rs_sweep()
  return ran
 def drive(self,judge,limit=10):
  allran=[]
  for _ in range(limit):
   got=self.answer(judge)
   if not got: break
   allran+=got
  return allran

 def test_the_plan_orders_providers_first_with_owners_windows_and_limits(self):
  p=store.release_set_plan('Orders '+self.t,[self.mail,self.api,self.shop])
  self.assertEqual([s['project'] for s in p['steps']],[self.api,self.shop,self.mail])
  self.assertEqual(p['version'],1); self.assertTrue(all(s['owners'] and s['test'] for s in p['steps']))
  self.assertEqual(p['steps'][0]['compatibility']['state'] in ('compatible','check users','unknown'),True)
  self.assertTrue(p['steps'][0]['rollback']['rollback'])
  self.assertEqual(store.release_set_plan('Orders '+self.t,[self.api,self.shop])['version'],2)   # a new version; the old one stays

 def test_a_failing_second_stage_stops_the_third_and_keeps_the_first(self):
  p=store.release_set_plan('Three '+self.t,[self.api,self.shop,self.mail])
  store.release_set_rehearse(p['id'])
  with self.assertRaises(ValueError): store.release_set_rehearse(p['id'])   # one rehearsal at a time
  ran=self.drive(lambda proj:'failed' if proj==self.shop else 'passed')
  self.assertEqual(ran,[self.api,self.shop])   # the third never ran
  r=store.release_set_get(p['id'])['rehearsals'][0]
  st=[s['state'] for s in r['steps']]
  self.assertEqual((r['state'],st),('failed',['passed','failed','stopped']))
  self.assertTrue(r['steps'][0]['run'])   # the first step's evidence is kept
  with store.connect() as c: self.assertEqual(c.execute('SELECT state FROM mt_runs WHERE id=?',(r['steps'][0]['run'],)).fetchone()[0],'passed')
  rs.rs_sweep(); rs.rs_sweep()
  self.assertEqual(self.answer(lambda proj:'passed'),[])   # nothing is sent again
  self.assertTrue(all(x['how']!='release' for x in store.maint_tests_get(self.api)['schedules'][0]['runs']))

 def test_an_irreversible_migration_waits_for_the_owner(self):
  save(self.api,{'deploy/release.json':json.dumps(dict(schema=2))},'schema 2, not reversible')
  p=store.release_set_plan('Migrate '+self.t,[self.api,self.shop,self.mail])
  self.assertEqual(p['irreversible'],[p['steps'][0]['name']])
  store.release_set_rehearse(p['id'])
  self.assertEqual(self.answer(lambda proj:'passed'),[])   # nothing runs before the decision
  r=store.release_set_get(p['id'])['rehearsals'][0]
  self.assertEqual((r['state'],r['steps'][0]['state']),('waiting','needs_decision'))
  store.release_set_decide(p['id'],1,'stop')
  r=store.release_set_get(p['id'])['rehearsals'][0]
  self.assertEqual((r['state'],[s['state'] for s in r['steps']]),('stopped',['stopped','stopped','stopped']))
  store.release_set_rehearse(p['id'])
  store.release_set_decide(p['id'],1,'go')
  self.assertEqual(self.drive(lambda proj:'passed'),[self.api,self.shop,self.mail])
  self.assertEqual(store.release_set_get(p['id'])['rehearsals'][0]['state'],'passed')

 def test_bad_input_and_wiring(self):
  with self.assertRaises(ValueError): store.release_set_plan('One '+self.t,[self.api])
  with self.assertRaises(ValueError): store.release_set_plan('Bad name!',[self.api,self.shop])
  with self.assertRaises(ValueError): store.release_set_decide('rset_none',1,'go')
  for n in ('release_set_plan','release_set_get','release_sets','release_set_rehearse','release_set_decide'): self.assertIn(n,operations.ADMIN)
  self.assertIn('release',mt.SIDE_HOWS)
