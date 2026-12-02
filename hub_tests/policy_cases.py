"""Access settings for keys and apps (hubstore/policy.py): every default keeps today's behaviour; each setting, once the owner changes it,
limits new keys, apps, signatures, idle keys and new projects. Store and RPC. The rules on sending work are in sending_rules_cases.py."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

def _fp(): return sha(os.urandom(8))
def _bind(device_id,fingerprint):
 with store.connect() as c: c.execute('UPDATE tokens SET fingerprint=?,enrolled=? WHERE id=?',(fingerprint,time.time(),device_id))
def _app(name):
 """An approved app's key: an oc_ id with the label "Connector: <name>" (hubweb/oauth_store.py)."""
 k=store.tokens_create('Connector: '+name); oc='oc_'+tag()+tag()
 with store.connect() as c: c.execute('UPDATE tokens SET id=? WHERE id=?',(oc,k['id']))
 return oc

class _PolicyCase(unittest.TestCase):
 """Shared set-up for the access-settings tests here and in sending_rules_cases.py."""
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app); cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def tearDown(self):   # every test shares one database: put the settings back to the defaults
  with store.connect() as c:
   c.execute("DELETE FROM meta WHERE key='access_policy'"); c.execute('DELETE FROM inbox_rules'); c.execute('DELETE FROM deploy_rules')
   c.execute("UPDATE tasks SET status='skipped' WHERE status='held'")
 def key(self):
  t=store.tokens_create('pol-'+tag()); return t['id'],{'Authorization':'Bearer '+t['token']}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def setting(self,**kw): return self.ok(self.rpc(self.web,'access_settings_set',settings=kw))
 def row(self,key_id): return next(t for t in store.tokens_list() if t['id']==key_id)

class AccessSettingsTests(_PolicyCase):
 def test_defaults_are_todays_behaviour_and_only_the_portal_changes_them(self):
  s=self.ok(self.rpc(self.web,'access_settings'))
  self.assertEqual({k:s[k] for k in store.DEFAULTS},store.DEFAULTS); self.assertEqual((s['deploy_rules'],s['forced']),({},[]))
  a,ha=self.key(); row=self.row(a)
  self.assertEqual((row['read_only'],row['can_publish'],row['restricted'],row['paused']),(False,True,False,False))
  for op in ('access_settings','access_settings_set','deploys_held','inbox_set','key_wake'):
   self.assertEqual(self.rpc(ha,op).json()['error'],'Unknown operation',op)
  for bad in ({'new_keys':'everything'},{'require_fingerprint':'yes'},{'idle_key_days':-1},{'idle_key_days':True},{'colour':'red'}):
   self.assertEqual(self.rpc(self.web,'access_settings_set',settings=bad).status_code,400,bad)
  self.assertEqual(self.rpc(self.web,'access_settings_set',settings={}).status_code,400)
  self.assertEqual(self.setting(deploys='approve',idle_key_days=30)['deploys'],'approve')
  self.assertEqual(self.setting(deploys='auto',idle_key_days=0)['deploys'],'auto')
  with store.connect() as c: self.assertIsNone(c.execute("SELECT 1 FROM meta WHERE key='access_policy'").fetchone())   # back to defaults: nothing kept
  from hubweb.portal_login import STEPUP
  self.assertTrue({'access_settings_set','deploy_approve'}<=STEPUP)   # a signed-in portal confirms the sign-in first

 def test_new_keys_and_apps_start_with_the_owners_permissions(self):
  self.setting(new_keys='read',new_keys_scope='granted')
  a,ha=self.key(); row=self.row(a)
  self.assertEqual((row['read_only'],row['can_publish'],row['restricted']),(True,False,True))
  p=store.create_project('pol '+tag())['id']
  self.assertEqual(self.rpc(ha,'checkpoint',project_id=p,base_revision=0,summary='no',files={'a':enc('1')}).status_code,403)
  self.setting(new_keys='write',new_keys_scope='all'); b,_=self.key(); row=self.row(b)
  self.assertEqual((row['read_only'],row['can_publish'],row['restricted']),(False,False,False))
  # An app approved again keeps the grants of its earlier key with the same name, when apps start limited to granted projects.
  name='Pol'+tag(); old=_app(name); store.access_grant(p,old)
  self.setting(connectors='read',connectors_scope='granted')
  new='oc_'+tag()+tag()
  with store.connect() as c:
   c.execute('INSERT INTO tokens(id,label,hash,created) VALUES(?,?,?,?)',(new,'Connector: '+name,tag(),time.time())); store._new_key(c,new,connector=True)
  row=self.row(new); self.assertEqual((row['read_only'],row['restricted'],row['grants']),(True,True,[p]))
  self.assertEqual(self.row(old)['restricted'],False)   # existing keys are not changed

 def test_signatures_and_idle_keys(self):
  a,ha=self.key(); fp=_fp()
  self.assertEqual(store.token_auth(ha['Authorization'][7:])[0],a)   # unbound and no signature: works, as before
  self.setting(require_fingerprint=True)
  self.assertEqual(store.token_auth(ha['Authorization'][7:])[1],403)
  self.assertEqual(store.token_auth(ha['Authorization'][7:],fp)[0],a)   # binds on first use
  self.setting(require_fingerprint=False,idle_key_days=2)
  with store.connect() as c: c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time()-3*86400,a))
  self.assertTrue(self.row(a)['paused'])
  r=self.http.post('/api/rpc',json={'op':'list_projects','args':{}},headers={**ha,'X-AIHub-Fingerprint':fp}); self.assertEqual(r.status_code,401); self.assertIn('paused',r.json()['error'])
  self.assertEqual(self.ok(self.rpc(self.web,'key_wake',id=a)),{'awake':True})
  self.assertEqual(store.token_auth(ha['Authorization'][7:],fp)[0],a)
  app=_app('Idle'+tag())
  with store.connect() as c: c.execute('UPDATE tokens SET created=?,last_seen=NULL WHERE id=?',(time.time()-9*86400,app))
  self.assertFalse(self.row(app)['paused'])   # apps renew through their sign-in: never paused

 def test_new_projects_can_start_protected_for_their_creator(self):
  _,ha=self.key(); _,hb=self.key()
  p=self.ok(self.rpc(ha,'create_project',name='open '+tag()))['id']; self.assertNotIn(p,store.access_list()['protected'])
  self.setting(protect_new_projects=True)
  q=self.ok(self.rpc(ha,'create_project',name='guarded '+tag()))['id']
  self.assertIn(q,store.access_list()['protected'])
  self.assertEqual(self.ok(self.rpc(ha,'checkpoint',project_id=q,base_revision=0,summary='mine',files={'a':enc('1')}))['revision'],1)
  self.assertEqual(self.rpc(hb,'checkpoint',project_id=q,base_revision=1,summary='no',files={'a':enc('2')}).status_code,403)
