"""Removals need the owner's yes (hub 1.36.0, hubstore/removal_guard.py)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

import hubstore.removal_guard as rg
from hubstore import notify
from hubweb import operations

def _rev(p): return store.get_project(p,history=False)['revision']
class RemovalGuardTests(unittest.TestCase):
 def setUp(self):
  self.key=store.tokens_create('Guard key '+tag()); self.p=store.create_project('Guard '+tag())['id']
  save(self.p,{'a.txt':'one\n','b.txt':'bee\n','c.txt':'sea\n'})
 def test_off_by_default_keys_remove_as_before(self):
  self.assertEqual(store.removal_guard_get(self.p)['on'],False)
  self.assertEqual(store.project_rule(self.p),{'no_file_limit':False,'removals_need_yes':False,'removals_allowed_until':None,'secret_checks':'warn'})
  r=store.checkpoint(self.p,_rev(self.p),'drop c',deleted=['c.txt'],auth=self.key['id']); self.assertEqual(r['revision'],2)
  store.patch_files(self.p,2,'drop b',[{'path':'b.txt','delete':True}],auth=self.key['id'])
  self.assertEqual(store.restore_revision(self.p,1,3,auth=self.key['id'])['revision'],4)
 def test_on_a_key_may_not_remove_or_restore_but_still_saves(self):
  store.removal_guard_set(self.p,True); k=self.key['id']; rev=_rev(self.p)
  with self.assertRaises(store.Forbidden) as e: store.checkpoint(self.p,rev,'drop c',deleted=['c.txt'],auth=k)
  self.assertIn("needs the owner's yes",str(e.exception)); self.assertIn('remove 1 file (c.txt)',str(e.exception))
  with self.assertRaises(store.Forbidden): store.patch_files(self.p,rev,'drop',[{'path':'a.txt','old':'one','new':'uno'},{'path':'b.txt','delete':True}],auth=k)
  self.assertEqual(_rev(self.p),rev)   # nothing was saved
  # Everything else still saves: new files, changed files, patches without a delete.
  r=store.checkpoint(self.p,rev,'add',files={'d.txt':enc('dee')},auth=k); r=store.patch_files(self.p,r['revision'],'edit',[{'path':'a.txt','old':'one','new':'uno'}],auth=k)
  self.assertEqual(r['revision'],rev+2)
  asks=store.removal_guard_get(self.p)['asks']
  self.assertEqual([a['what'] for a in asks],['remove 1 file (b.txt)','remove 1 file (c.txt)'])   # newest first
  self.assertTrue(all(a['who'].startswith('Guard key ') for a in asks))   # the key's label, not its id
 def test_restore_is_asked_for_and_names_the_revision(self):
  save(self.p,{'a.txt':'two\n'}); store.removal_guard_set(self.p,True)
  with self.assertRaises(store.Forbidden) as e: store.restore_revision(self.p,1,2,auth=self.key['id'])
  self.assertIn('restore revision 1',str(e.exception))
  self.assertEqual(store.removal_guard_get(self.p)['asks'][0]['what'],'restore revision 1')
  self.assertTrue(store.restore_revision(self.p,2,2,auth=self.key['id'])['unchanged'])   # restoring the latest changes nothing and needs no yes
 def test_the_portal_and_the_hub_itself_are_never_stopped(self):
  store.removal_guard_set(self.p,True)
  r=store.checkpoint(self.p,_rev(self.p),'portal drop',deleted=['c.txt'],auth='web')
  r=store.patch_files(self.p,r['revision'],'hub drop',[{'path':'b.txt','delete':True}])
  self.assertEqual(store.restore_revision(self.p,1,r['revision'],auth='web')['restored_from'],1)
  self.assertEqual(store.removal_guard_get(self.p)['asks'],[])
 def test_a_dry_run_is_refused_without_recording_an_ask(self):
  store.removal_guard_set(self.p,True)
  with self.assertRaises(store.Forbidden): store.patch_files(self.p,_rev(self.p),'try',[{'path':'b.txt','delete':True}],dry_run=True,auth=self.key['id'])
  with self.assertRaises(store.Forbidden): store.checkpoint(self.p,_rev(self.p),'try',deleted=['b.txt'],dry_run=True,auth=self.key['id'])
  self.assertEqual(store.removal_guard_get(self.p)['asks'],[])
 def test_a_window_allows_removals_until_it_ends(self):
  store.removal_guard_set(self.p,True); k=self.key['id']
  with self.assertRaises(store.Forbidden): store.checkpoint(self.p,_rev(self.p),'drop',deleted=['c.txt'],auth=k)
  before=time.time(); got=store.removal_allow(self.p,15)
  self.assertGreaterEqual(got['allowed_until'],before+15*60-1); self.assertEqual(store.removal_guard_get(self.p)['asks'],[])   # opening a window answers the asks
  self.assertEqual(store.project_rule(self.p)['removals_allowed_until'],got['allowed_until'])
  r=store.checkpoint(self.p,_rev(self.p),'drop',deleted=['c.txt'],auth=k); self.assertEqual(r['revision'],2)
  store.removal_allow(self.p,0); self.assertIsNone(store.removal_guard_get(self.p)['allowed_until'])
  with self.assertRaises(store.Forbidden): store.patch_files(self.p,2,'drop',[{'path':'b.txt','delete':True}],auth=k)
  with store.connect() as c: c.execute('UPDATE removal_guard SET allow_until=? WHERE project=?',(time.time()-1,self.p))
  self.assertIsNone(store.removal_guard_get(self.p)['allowed_until'])   # an ended window counts as closed
  with self.assertRaises(store.Forbidden): store.patch_files(self.p,2,'drop',[{'path':'b.txt','delete':True}],auth=k)
 def test_bad_values_and_turning_it_off(self):
  for bad in (-1,rg.RG_MAX_MINUTES+1,True,1.5,'15'):
   with self.assertRaises(ValueError): store.removal_allow(self.p,bad)
  with self.assertRaises(ValueError): store.removal_allow(self.p,15)   # not on yet
  with self.assertRaises(ValueError): store.removal_guard_set(self.p,'yes')
  with self.assertRaises(ValueError): store.removal_guard_set('no-such-project-'+tag(),True)
  store.removal_guard_set(self.p,True); store.removal_guard_set(self.p,True)   # turning it on twice keeps one row
  with self.assertRaises(store.Forbidden): store.checkpoint(self.p,_rev(self.p),'drop',deleted=['c.txt'],auth=self.key['id'])
  self.assertEqual(store.removal_guard_set(self.p,False),{'on':False,'allowed_until':None})
  self.assertEqual(store.removal_guard_get(self.p)['asks'],[])   # turning it off forgets the asks
  self.assertEqual(store.checkpoint(self.p,_rev(self.p),'drop',deleted=['c.txt'],auth=self.key['id'])['revision'],2)
 def test_asks_are_capped_and_many_paths_are_summed_up(self):
  store.removal_guard_set(self.p,True)
  for i in range(rg.RG_ASKS_KEPT+5):
   with self.assertRaises(store.Forbidden): store.checkpoint(self.p,_rev(self.p),'drop',deleted=['a.txt','b.txt','c.txt','d.txt','e.txt'],auth=self.key['id'])
  asks=store.removal_guard_get(self.p)['asks']
  self.assertEqual(len(asks),rg.RG_ASKS_KEPT); self.assertEqual(asks[0]['what'],'remove 5 files (a.txt, b.txt, c.txt and 2 more)')
 def test_deleting_the_project_forgets_the_setting(self):
  store.removal_guard_set(self.p,True)
  with self.assertRaises(store.Forbidden): store.checkpoint(self.p,_rev(self.p),'drop',deleted=['c.txt'],auth=self.key['id'])
  store.project_delete(self.p,self.p)
  with store.connect() as c:
   self.assertIsNone(c.execute('SELECT 1 FROM removal_guard WHERE project=?',(self.p,)).fetchone())
   self.assertIsNone(c.execute('SELECT 1 FROM removal_asks WHERE project=?',(self.p,)).fetchone())
 def test_the_alert_is_on_by_default_for_alert_destinations(self):
  self.assertIn('removal_asked',notify.NT_EVENTS); self.assertIn('removal_asked',notify._nt_events(None))
class RemovalGuardServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  from hubweb import login_creds as lc
  import server
  cls.server=server; cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_only_the_portal_sets_it_and_a_key_gets_403(self):
  self.assertGreaterEqual(tuple(map(int,self.server.VERSION.split('.'))),(1,36,0))
  for op in ('removal_guard_set','removal_allow','removal_guard_get'): self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS)
  self.assertIn('removal_guard_get',operations.UNAUDITED); self.assertNotIn('removal_allow',operations.UNAUDITED)
  key=store.tokens_create('Guard http '+tag()); h={'Authorization':'Bearer '+key['token']}
  p=store.create_project('Guard http '+tag())['id']; save(p,{'a.txt':'1','b.txt':'2'})
  r=self.rpc(h,'removal_guard_set',project_id=p,on=False); self.assertEqual((r.status_code,r.json()),(400,{'error':'Unknown operation'}))
  r=self.rpc(self.web,'removal_guard_set',project_id=p,on=True); self.assertEqual(r.status_code,200,r.text)
  r=self.rpc(h,'checkpoint',project_id=p,base_revision=1,summary='drop',deleted=['b.txt']); self.assertEqual(r.status_code,403,r.text)
  self.assertIn("owner's yes",r.json()['error'])
  r=self.rpc(h,'project_rule',project_id=p); self.assertEqual(r.json()['removals_need_yes'],True)   # a key can see the rule before it tries
  got=self.rpc(self.web,'removal_guard_get',project_id=p).json(); self.assertEqual(got['asks'][0]['what'],'remove 1 file (b.txt)')
  self.assertEqual(self.rpc(self.web,'removal_allow',project_id=p,minutes=15).status_code,200)
  r=self.rpc(h,'checkpoint',project_id=p,base_revision=1,summary='drop',deleted=['b.txt']); self.assertEqual(r.status_code,200,r.text)
 def test_the_settings_tab_has_the_panel(self):
  for page in ('static/index.html',):   # /classic is made from it (hubweb/portal_look.classic_page)
   html=(ROOT/page).read_text()
   self.assertIn('<div id="removal-guard"></div>',html,page)
   self.assertLess(html.index('static/js/removal-guard.js'),html.index('static/js/handoffs.js'),page)
  self.assertIn("renderRemovalGuard()",(ROOT/'static/js/handoffs.js').read_text())
  js=(ROOT/'static/js/removal-guard.js').read_text()
  for call in ("api('removal_guard_get'","api('removal_guard_set'","api('removal_allow'"): self.assertIn(call,js)
