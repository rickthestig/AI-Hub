"""Contract rehearsal before approval (hub 1.177.0; P1 CONTRACTS of the ranked proposals; hubstore/contracts.py, docs/contracts.md). A
breaking response field names the failing consumer and test before approval; unavailable consumers are unverified; a rehearsal runs in a
disposable container and nothing reaches a running service."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import contracts as ct, maint_tests as mt
from hubweb import operations
__all__=['ContractTests']

CONTRACT=dict(endpoints={'GET /orders/{id}':dict(response=dict(id='string',total='number',items='array',customer=dict(name='string')))})


class ContractTests(unittest.TestCase):
 def setUp(self):
  self.t=tag()
  self.api=store.create_project('Orders API '+self.t)['id']
  save(self.api,{'contracts/provides.json':json.dumps(CONTRACT),'pyproject.toml':f'[project]\nname = "orders-api-{self.t}"\nversion = "1.0.0"\n'},'api')
  self.shop=store.create_project('Shop '+self.t)['id']
  save(self.shop,{f'contracts/uses/{self.api}.json':json.dumps(dict(provider=self.api,check='contract',endpoints={'GET /orders/{id}':dict(fields=['id','total','customer.name'],test='tests/test_orders.py')}))},'shop')
  self.ship=store.create_project('Shipping '+self.t)['id']
  save(self.ship,{f'contracts/uses/{self.api}.json':json.dumps(dict(provider=self.api,endpoints={'GET /orders/{id}':dict(fields=['items'],test='tests/test_ship.py')}))},'ship')
  self.bill=store.create_project('Billing '+self.t)['id']   # uses the package, says nothing about the fields it reads
  save(self.bill,{'pyproject.toml':f'[project]\nname = "billing-{self.t}"\ndependencies = ["orders-api-{self.t}>=1"]\n'},'bill')
  self.box=store.tokens_create('Docker box '+self.t)['id']; self.agent=store.tokens_create('Agent '+self.t)['id']
  with store.connect() as c:
   c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.shop,self.box)); c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.api,self.agent))
   c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time(),self.box))
  self.sid=store.maint_tests_set(self.shop,dict(check_name='contract',hosts=[self.box],schedule='every 6h',tz='UTC',image='python:3.12-slim'),approve=True)['saved']
  self.addCleanup(self.drop)
 def drop(self):
  with store.connect() as c:
   c.execute("UPDATE change_proposals SET state='declined' WHERE project=? AND state='open'",(self.api,))
   c.execute("UPDATE mt_schedules SET state='off' WHERE id=?",(self.sid,))
 def propose(self,contract):
  return store.propose_change(self.api,store.get_project(self.api,history=False)['revision'],'Change the orders API',[{'path':'contracts/provides.json','content':json.dumps(contract)}],auth=self.agent)['id']
 def by_name(self,v): return {x['project']:x for x in v['consumers']}

 def test_a_breaking_field_names_the_consumer_and_its_test_before_approval(self):
  new=json.loads(json.dumps(CONTRACT)); del new['endpoints']['GET /orders/{id}']['response']['total']; new['endpoints']['GET /orders/{id}']['response']['note']='string'
  cid=self.propose(new)
  v=store.contracts_check(self.api,cid); got=self.by_name(v)
  self.assertEqual(v['breaking'],1); self.assertIn(dict(endpoint='GET /orders/{id}',field='total',change='removed',before='number',after=''),v['changes'])
  self.assertEqual(got[self.shop]['state'],'breaks'); self.assertEqual(got[self.shop]['breaks'][0]['test'],'tests/test_orders.py')
  self.assertEqual(got[self.ship]['state'],'ok')
  self.assertEqual(got[self.bill]['state'],'unverified'); self.assertIn('no contracts/uses',got[self.bill]['why'])   # found through the graph, says nothing
  item=[i for i in store.approvals_inbox()['waiting'] if i['id']==cid][0]   # Approvals shows it before anyone says yes
  self.assertEqual(item['contracts']['breaks'][0]['tests'],['tests/test_orders.py']); self.assertIn('Billing '+self.t,item['contracts']['unverified'])

 def test_a_type_change_and_a_removed_endpoint_break_too(self):
  new=json.loads(json.dumps(CONTRACT)); new['endpoints']['GET /orders/{id}']['response']['customer']=dict(name='number')
  got=self.by_name(store.contracts_check(self.api,self.propose(new)))
  self.assertEqual(got[self.shop]['breaks'][0]['change'],'type_changed'); self.assertEqual(got[self.ship]['state'],'ok')
  got=self.by_name(store.contracts_check(self.api,self.propose(dict(endpoints={}))))
  self.assertEqual({got[self.shop]['state'],got[self.ship]['state']},{'breaks'})

 def test_a_rehearsal_runs_in_a_disposable_container_and_nothing_else(self):
  new=json.loads(json.dumps(CONTRACT)); new['endpoints']['GET /orders/{id}']['response']['extra']='string'   # adds only: nothing breaks statically
  cid=self.propose(new)
  with store.connect() as c: before=c.execute("SELECT count(*) FROM tasks WHERE kind<>'maint_test'").fetchone()[0]
  r=store.contracts_rehearse(self.api,cid)
  self.assertEqual([x['project'] for x in r['sent']],[self.shop]); self.assertTrue(any(x['project']==self.ship for x in r['skipped']))
  [t]=[t for t in store.tasks_claim(self.box) if t['kind']=='maint_test']
  job=json.loads(t['name']); self.assertEqual(list(job['overlay']),[f'contracts/candidate/{self.api}.json']); self.assertFalse(job['network'])
  h=job['overlay'][f'contracts/candidate/{self.api}.json']; self.assertEqual(store.allowed_hashes(self.box,[h]),{h})
  store.tasks_report(self.box,t['id'],'failed','Maintenance test: '+json.dumps(dict(outcome='failed',commands='fp')))
  mt.mt_sweep()
  got=self.by_name(store.contracts_check(self.api,cid))
  self.assertEqual(got[self.shop]['state'],'breaks'); self.assertIn('rehearsal failed',got[self.shop]['why'])
  with store.connect() as c:
   self.assertEqual(c.execute("SELECT count(*) FROM tasks WHERE kind<>'maint_test'").fetchone()[0],before)   # no deploy, no service touched
   self.assertEqual(c.execute('SELECT count(*) FROM mf_repairs WHERE schedule=?',(self.sid,)).fetchone()[0],0)
  self.assertTrue(all(x['how']!='contract' for x in store.maint_tests_get(self.shop)['schedules'][0]['runs']))

 def test_a_hidden_consumer_is_left_out_and_ops(self):
  reader=store.tokens_create('Reader '+self.t)['id']
  with store.connect() as c:
   c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.api,reader))
   c.execute('UPDATE tokens SET restricted=? WHERE id=?',(time.time(),reader))
  v=store.contracts_check(self.api,'',auth=reader)
  self.assertEqual(v['consumers'],[])   # projects it may not read are not named or counted
  self.assertEqual(ct.diff_contracts(CONTRACT,CONTRACT),[])
  self.assertIn('contracts_check',operations.OPS); self.assertIn('contracts_rehearse',operations.ADMIN)
