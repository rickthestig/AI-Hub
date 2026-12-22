"""Data environments for tests (hub 1.186.0, client aihub-1.88.0; FIXTURES of the roadmap's longer-term features; hubstore/fixtures.py,
docs/fixtures.md). Two incompatible migrations run side by side on two instances of one fixture; resetting one leaves the other unchanged;
volumes are removed after expiry; nothing connects to production. No computer: its answers are given by hand."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import fixtures as fx, maint_tests as mt
from hubweb import operations
__all__=['FixtureTests']

FIX=json.dumps(dict(version='3',services=[dict(name='db',image='postgres:16',env=dict(POSTGRES_PASSWORD='synthetic',POSTGRES_DB='shop'),data_path='/var/lib/postgresql/data')]))


class FixtureTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Fixtured '+self.t)['id']
  save(self.p,{'app.py':'x = 1\n','fixtures/shop/fixture.json':FIX,'fixtures/shop/customers.csv':'id,name\n1,Ada\n2,Lin\n'},'start')
  self.box=store.tokens_create('Docker box '+self.t)['id']
  with store.connect() as c:
   c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.p,self.box)); c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time(),self.box))
  self.sid=store.maint_tests_set(self.p,dict(check_name='tests',hosts=[self.box],schedule='every 6h',tz='UTC',image='python:3.12-slim'),approve=True)['saved']
  self.addCleanup(self.off)
 def off(self):
  with store.connect() as c: c.execute("UPDATE mt_schedules SET state='off' WHERE id=?",(self.sid,))
 def jobs(self):
  out=[]
  for t in store.tasks_claim(self.box):
   out.append(t)
   if t['kind']=='maint_test': store.tasks_report(self.box,t['id'],'done','Maintenance test: '+json.dumps(dict(outcome='passed',commands='fp1')))
   else: store.tasks_report(self.box,t['id'],'done','Removed fixture volumes')
  mt.mt_sweep()
  return out

 def test_two_migrations_side_by_side_and_a_reset_leaves_the_other_alone(self):
  f=store.fixtures_list(self.p)['fixtures'][0]
  self.assertEqual((f['name'],f['version'],f['files']),('shop','3',1))
  a=store.fixture_instance_create(self.p,'shop',self.box,owner='migration A')
  b=store.fixture_instance_create(self.p,'shop',self.box,owner='migration B')
  self.assertNotEqual(a['volumes'],b['volumes']); self.assertTrue(all(v.startswith('aihub-fx-') for v in a['volumes']+b['volumes']))
  store.fixture_instance_write(a['id'],'fixtures/shop/customers.csv','id,full_name\n1,Ada\n2,Lin\n')   # migration A renames a column
  store.fixture_instance_write(b['id'],'fixtures/shop/customers.csv','id,name,email\n1,Ada,a@example.test\n')   # migration B adds one
  store.fixture_test(a['id']); store.fixture_test(b['id'])
  jobs=[json.loads(t['name']) for t in self.jobs() if t['kind']=='maint_test']
  self.assertEqual(len(jobs),2)
  by={j['fixture']['instance']:j for j in jobs}
  self.assertNotEqual(by[a['id']]['overlay']['fixtures/shop/customers.csv'],by[b['id']]['overlay']['fixtures/shop/customers.csv'])   # no shared writable state
  self.assertEqual(by[a['id']]['fixture']['services'][0]['volume'],a['volumes'][0])
  self.assertEqual(set(by[a['id']]['fixture']['services'][0]),{'name','image','env','data_path','volume'})   # no host paths, ports or privileges
  r=store.fixture_instance_reset(a['id'])
  self.assertEqual(r['changed'],[]); self.assertTrue(r['cleanup_task'])
  cleaned=[json.loads(t['name']) for t in self.jobs() if t['kind']=='fixture_cleanup']
  self.assertEqual(cleaned[0]['volumes'],a['volumes'])   # only A's volumes
  bv=[i for i in store.fixture_instances(self.p)['instances'] if i['id']==b['id']][0]
  self.assertEqual(bv['changed'],['fixtures/shop/customers.csv'])   # B is unchanged
  with store.connect() as c:
   x=fx._instance(c,b['id']); text=fx._text(c,json.loads(x['writes'])['fixtures/shop/customers.csv'])
  self.assertIn('email',text)

 def test_volumes_are_removed_after_expiry(self):
  a=store.fixture_instance_create(self.p,'shop',self.box,hours=1)
  fx.fx_sweep(time.time()+3601)
  v=[i for i in store.fixture_instances(self.p)['instances'] if i['id']==a['id']][0]
  self.assertEqual(v['state'],'expired')
  cleaned=[json.loads(t['name']) for t in self.jobs() if t['kind']=='fixture_cleanup']
  self.assertEqual(cleaned[0]['volumes'],a['volumes']); self.assertEqual(cleaned[0]['why'],'expired')
  with self.assertRaises(ValueError): store.fixture_test(a['id'])

 def test_real_secrets_host_paths_and_bad_input_are_refused(self):
  bad=json.loads(FIX); bad['services'][0]['env']['API_KEY']='sk-'+'Ab1'*10
  save(self.p,{'fixtures/bad/fixture.json':json.dumps(bad)},'bad');
  got={f['name']:f for f in store.fixtures_list(self.p)['fixtures']}
  self.assertIn('real secret',got['bad']['error'])
  ports=json.loads(FIX); ports['services'][0]['ports']=['5432:5432']
  save(self.p,{'fixtures/bad/fixture.json':json.dumps(ports)},'ports')
  self.assertIn('no ports',{f['name']:f for f in store.fixtures_list(self.p)['fixtures']}['bad']['error'])
  with self.assertRaises(ValueError): store.fixture_instance_create(self.p,'nope',self.box)
  with self.assertRaises(ValueError): store.fixture_instance_create(self.p,'shop','nobody')
  a=store.fixture_instance_create(self.p,'shop',self.box)
  with self.assertRaises(ValueError): store.fixture_instance_write(a['id'],'app.py','y = 2\n')   # only its dataset
  for n in ('fixtures_list','fixture_instance_create','fixture_instance_write','fixture_instance_reset','fixture_test','fixture_instances'): self.assertIn(n,operations.ADMIN)
  self.assertIn('fixture',mt.SIDE_HOWS)
