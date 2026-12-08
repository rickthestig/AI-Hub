"""The removal guard for several projects at once (hub 1.75.0, hubstore/removal_guard.py removal_guard_list and removal_guard_set_many,
static/js/removal-guard-bulk.js)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

import hubstore.admins as adm
import hubstore.removal_guard as rg
from hubweb import operations
from hubweb import portal_login


def _listed(pid): return next(x for x in store.removal_guard_list()['projects'] if x['project_id'] == pid)


class RemovalGuardBulkTests(unittest.TestCase):
 def setUp(self):
  self.ps=[store.create_project('Bulk guard '+tag())['id'] for _ in range(3)]
  for p in self.ps: save(p,{'a.txt':'one'+chr(10),'b.txt':'two'+chr(10)})   # chr(10): no backslashes, so the file travels unchanged
 def test_turns_it_on_and_off_for_several_and_says_which_changed(self):
  a,b,c=self.ps
  store.removal_guard_set(a,True)
  got=store.removal_guard_set_many([a,b,c,b],True)   # a repeat counts once
  self.assertEqual((got['on'],got['changed'],got['unchanged']),(True,[b,c],[a]))
  for p in self.ps: self.assertTrue(store.removal_guard_get(p)['on'])
  got=store.removal_guard_set_many([b,c],False)
  self.assertEqual((got['changed'],got['unchanged']),([b,c],[]))
  self.assertEqual([store.removal_guard_get(p)['on'] for p in self.ps],[True,False,False])
 def test_the_guard_it_sets_stops_a_key_as_one_set_by_hand_does(self):
  key=store.tokens_create('Bulk key '+tag())
  store.removal_guard_set_many(self.ps[:2],True)
  with self.assertRaises(store.Forbidden): store.checkpoint(self.ps[0],1,'drop',deleted=['b.txt'],auth=key['id'])
  store.checkpoint(self.ps[2],1,'drop',deleted=['b.txt'],auth=key['id'])   # not picked: removes as before
  self.assertEqual(_listed(self.ps[0])['asks'],1)
  store.removal_guard_set_many([self.ps[0]],False)   # turning it off forgets the asks, as it does for one project
  store.removal_guard_set(self.ps[0],True); self.assertEqual(store.removal_guard_get(self.ps[0])['asks'],[])
 def test_all_or_nothing_when_an_id_is_not_a_project(self):
  with self.assertRaises(ValueError) as e: store.removal_guard_set_many([self.ps[0],'no-such-project-'+tag()],True)
  self.assertIn('Project not found',str(e.exception))
  self.assertFalse(store.removal_guard_get(self.ps[0])['on'])
 def test_refuses_bad_arguments(self):
  for ids,on in (([],True),('not-a-list',True),([1],True),([''],True),(self.ps,'yes')):
   with self.assertRaises(ValueError): store.removal_guard_set_many(ids,on)
  with self.assertRaises(ValueError): store.removal_guard_set_many(['p%d'%i for i in range(rg.RG_BULK_MAX+1)],True)
 def test_the_list_shows_every_project_with_its_state(self):
  a,b,c=self.ps
  store.removal_guard_set_many([a,b],True); store.removal_allow(b,15); store.project_archive(c,True)
  d=store.removal_guard_list()
  self.assertEqual(d['max'],rg.RG_BULK_MAX); self.assertIn('multi_user',d)
  self.assertEqual(d['on'],sum(1 for x in d['projects'] if x['on']))
  x,y,z=_listed(a),_listed(b),_listed(c)
  self.assertEqual((x['on'],x['allowed_until'],x['archived']),(True,None,False))
  self.assertTrue(y['on']); self.assertGreater(y['allowed_until'],time.time())
  self.assertEqual((z['on'],z['archived'],z['asks']),(False,True,0))
  self.assertEqual(set(x),{'project_id','name','archived','on','since','allowed_until','asks'})
  self.assertFalse(any('no-such' in p['project_id'] for p in d['projects']))
  store.project_archive(c,False)


class RemovalGuardBulkServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  from hubweb import login_creds as lc
  import server
  cls.server=server; cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_portal_only_with_the_same_rights_as_one_project(self):
  self.assertGreaterEqual(tuple(map(int,self.server.VERSION.split('.'))),(1,75,0))
  for op in ('removal_guard_set_many','removal_guard_list'): self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS)
  self.assertIn('removal_guard_list',operations.UNAUDITED); self.assertNotIn('removal_guard_set_many',operations.UNAUDITED)
  self.assertIn('removal_guard_set_many',portal_login.STEPUP)   # as removal_guard_set: a fresh sign-in on a signed-in browser
  # Who may change it on a multi-user hub: the same roles as for one project (owners and security admins); an auditor reads the list.
  for role in ('owner','security','people','auditor'):
   self.assertEqual(adm.admin_may(role,'removal_guard_set_many'),adm.admin_may(role,'removal_guard_set'),role)
  self.assertTrue(adm.admin_may('security','removal_guard_set_many')); self.assertFalse(adm.admin_may('auditor','removal_guard_set_many'))
  self.assertTrue(adm.admin_may('auditor','removal_guard_list')); self.assertFalse(adm.admin_may('people','removal_guard_list'))
  key=store.tokens_create('Bulk http '+tag()); h={'Authorization':'Bearer '+key['token']}
  ps=[store.create_project('Bulk http '+tag())['id'] for _ in range(2)]
  for op,args in (('removal_guard_set_many',dict(project_ids=ps,on=False)),('removal_guard_list',{})):
   r=self.rpc(h,op,**args); self.assertEqual((r.status_code,r.json()),(400,{'error':'Unknown operation'}),op)   # an agent never changes it
  r=self.rpc(self.web,'removal_guard_set_many',project_ids=ps,on=True); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(r.json()['changed'],ps)
  lines=[a for a in store.audit_list() if a['operation']=='removal_guard_set_many']
  self.assertEqual({a['target'] for a in lines[:2]},set(ps))   # one audit line for each project it changed
  r=self.rpc(self.web,'removal_guard_list'); self.assertEqual(r.status_code,200,r.text)
  self.assertTrue(all(x['on'] for x in r.json()['projects'] if x['project_id'] in ps))
  r=self.rpc(self.web,'removal_guard_set_many',project_ids=ps+['missing-'+tag()],on=False); self.assertEqual(r.status_code,400,r.text)
  self.assertTrue(all(store.removal_guard_get(p)['on'] for p in ps))
 def test_the_projects_page_and_settings_have_it(self):
  html=(ROOT/'static/index.html').read_text()   # /classic is made from it
  self.assertIn('id="removal-bulk-open"',html)
  self.assertLess(html.index('static/js/removal-guard.js'),html.index('static/js/removal-guard-bulk.js'))
  js=(ROOT/'static/js/removal-guard-bulk.js').read_text()
  for call in ("api('removal_guard_list'","api('removal_guard_set_many'","popupMake('removal-bulk'","settingsSlot('removal-bulk-panel')","portalMay('removal_guard_set_many'"):
   self.assertIn(call,js)
  self.assertIn("['removal-bulk-panel','projects']",(ROOT/'static/js/settings-page.js').read_text())
  self.assertIn("removalBulkMark()",(ROOT/'static/js/projects.js').read_text())
  self.assertIn('card.dataset.pid=p.id',(ROOT/'static/js/projects.js').read_text())
