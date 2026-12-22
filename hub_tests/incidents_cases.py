"""Service recovery workspace (hub 1.188.0; INCIDENT of the roadmap's longer-term features; hubstore/incidents.py, docs/incidents.md).
A simulated outage of three services that use one another: duplicate alerts are grouped, the last healthy revisions found, evidence kept apart
from suspected causes, and a remediation runs only after approval. No computer: its answers are given by hand."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import maint_tests as mt
from hubweb import operations
__all__=['IncidentTests']


class IncidentTests(unittest.TestCase):
 def setUp(self):
  self.t=tag()
  self.box=store.tokens_create('Docker box '+self.t)['id']
  self.api=store.create_project('Orders API '+self.t)['id']
  save(self.api,{'contracts/provides.json':json.dumps(dict(endpoints={})),'api.py':'v1\n'},'api')
  self.shop=store.create_project('Shop '+self.t)['id']
  save(self.shop,{f'contracts/uses/{self.api}.json':json.dumps(dict(provider=self.api,endpoints={}))},'shop')
  self.mail=store.create_project('Mailer '+self.t)['id']
  save(self.mail,{f'contracts/uses/{self.shop}.json':json.dumps(dict(provider=self.shop,endpoints={}))},'mail')
  self.blog=store.create_project('Blog '+self.t)['id']; save(self.blog,{'post.md':'hi'},'blog')
  self.sids={}
  with store.connect() as c: c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time(),self.box))
  for p in (self.api,self.shop,self.mail,self.blog):
   with store.connect() as c: c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(p,self.box))
   self.sids[p]=store.maint_tests_set(p,dict(check_name='tests',hosts=[self.box],schedule='every 6h',tz='UTC',image='python:3.12-slim'),approve=True)['saved']
  self.addCleanup(self.off)
  self.run_all('passed')   # all healthy on revision 1
  save(self.api,{'api.py':'v2 breaks the orders endpoint\n'},'rename a field')
  self.run_all('failed',[self.api,self.shop,self.mail,self.blog])
  for n in (1,2,3): store.incident_alert(self.shop,f'GET /orders/{1000+n} timed out after {30+n} s',source='monitor')
 def off(self):
  with store.connect() as c:
   for s in self.sids.values(): c.execute("UPDATE mt_schedules SET state='off' WHERE id=?",(s,))
   c.execute("UPDATE in_incidents SET state='closed' WHERE state='open'")
 def run_all(self,out,which=None):
  for p in which or self.sids:
   store.maint_tests_run_now(p,self.sids[p])
   for t in [t for t in store.tasks_claim(self.box) if t['kind']=='maint_test']:
    store.tasks_report(self.box,t['id'],'done' if out=='passed' else 'failed','test_orders failed\nMaintenance test: '+json.dumps(dict(outcome=out,commands='fp1')))
   mt.mt_sweep()

 def incident(self):
  got=store.incident_scan(2)['incidents']
  mine=[i for i in got if any(p['project']==self.api for p in i['projects'])]
  self.assertEqual(len(mine),1)
  return mine[0],got

 def test_three_services_are_one_incident_with_duplicates_grouped(self):
  inc,got=self.incident()
  self.assertEqual(sorted(p['project'] for p in inc['projects']),sorted([self.api,self.shop,self.mail]))
  self.assertTrue(any(any(p['project']==self.blog for p in i['projects']) and i['id']!=inc['id'] for i in got))   # the unrelated failure is its own
  shop=[p for p in inc['projects'] if p['project']==self.shop][0]
  alerts=[s for s in shop['signals'] if s['kind']=='alert']
  self.assertEqual((len(alerts),alerts[0]['count']),(1,3))   # three alerts, one signal
  api=[p for p in inc['projects'] if p['project']==self.api][0]
  self.assertEqual((api['healthy'],[x['revision'] for x in api['changes_since']]),(1,[2]))
  self.assertTrue(inc['evidence']); self.assertTrue(all('cause' in s and 'why' in s for s in inc['suspected']))
  causes=' '.join(s['cause'] for s in inc['suspected'])
  self.assertIn('its provider',causes); self.assertIn('revisions 2',causes)
  self.assertIn('Orders API',inc['runbook'][0])   # the provider that fails first
  self.assertEqual(store.incident_scan(2)['incidents'][0]['id'] in [i['id'] for i in got],True)   # a second scan adds no new incident
  self.assertEqual(len([i for i in store.incidents_list()['incidents'] if self.api in json.dumps(i) or 'Orders API '+self.t in i['projects']]),1)

 def test_remediation_needs_approval(self):
  inc,_=self.incident()
  r=store.incident_remediation_propose(inc['id'],self.api,'restore')
  self.assertEqual((r['state'],r['revision']),('proposed',1))
  self.assertEqual(store.get_project(self.api,history=False)['revision'],2)   # nothing changed yet
  done=store.incident_remediation_approve(inc['id'],r['id'])
  self.assertEqual(done['state'],'done')
  self.assertEqual(store.get_project(self.api,history=False)['revision'],3)
  self.assertEqual(store.read_file(self.api,'api.py')['text'],'v1\n')
  with self.assertRaises(ValueError): store.incident_remediation_approve(inc['id'],r['id'])   # once
  p=store.incident_remediation_propose(inc['id'],self.shop,'pause')
  self.assertEqual(store.incident_remediation_approve(inc['id'],p['id'],approve=False)['state'],'declined')
  with self.assertRaises(ValueError): store.incident_remediation_propose(inc['id'],self.blog,'pause')   # not part of it
  with self.assertRaises(ValueError): store.incident_close(inc['id'],'ok')
  closed=store.incident_close(inc['id'],'A renamed field broke two users; the contract check now runs before merge.')
  self.assertEqual(closed['state'],'closed'); self.assertTrue(any('remediation' in t['what'] for t in closed['timeline']))

 def test_wiring(self):
  for n in ('incident_alert','incident_scan','incident_get','incidents_list','incident_remediation_propose','incident_remediation_approve','incident_close'): self.assertIn(n,operations.ADMIN)
  from hubweb.portal_login import STEPUP
  self.assertIn('incident_remediation_approve',STEPUP)
