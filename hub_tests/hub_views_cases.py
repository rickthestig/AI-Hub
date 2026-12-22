"""One-person and team views (hub 1.212.0, static/js/hub-views.js). The portal adds no operation for this: it reads what the
hub already answers. These cases hold the answers it relies on (the mode in portal_whoami, whose each key is in tokens_list, who may read
that list, and the three quiet reads behind "needs a look" on the closed group) and run the portal's own test (portal_tests/hub_views_test.js)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import shutil as _shutil
import store
from hubstore import admins
from hubweb import operations
__all__=['HubViewsTests']

def _single():
 """Back to a one-person hub, whatever a test left behind (every test shares one database)."""
 if store.portal_whoami()['mode']!='single': store.hub_mode_set('single',confirm=True)

class HubViewsTests(unittest.TestCase):
 def setUp(self): self.t=tag(); _single(); self.addCleanup(_single)
 def test_the_portal_learns_the_kind_of_hub_from_who_it_is(self):
  """portal_whoami carries the mode, and follows a switch at once: the fold and Mine or Everyone hang on it."""
  self.assertEqual(store.portal_whoami()['mode'],'single')
  store.hub_mode_set('multi')
  w=store.portal_whoami(); self.assertEqual((w['mode'],w['hub_account']),('multi',True))
  store.hub_mode_set('single',confirm=True)
  self.assertEqual(store.portal_whoami()['mode'],'single')
  for op in ('portal_whoami','tokens_list'): self.assertIn(op,operations.UNAUDITED)
 def test_every_key_says_whose_it_is(self):
  """Mine and Everyone: a person's key carries their id and name, the hub account's key neither; only roles that could already read every
  key get the list (nobody's access widens), and every role may ask who it is."""
  store.hub_mode_set('multi')
  sam=store.person_add('Sam '+self.t,'member')
  own=store.tokens_create('Desk '+self.t); theirs=store.tokens_create('Laptop '+self.t,sam['id'])
  self.addCleanup(store.tokens_revoke,own['id']); self.addCleanup(store.tokens_revoke,theirs['id'])
  rows={r['id']:r for r in store.tokens_list()}
  self.assertEqual((rows[theirs['id']]['user'],rows[theirs['id']]['person']),(sam['id'],'Sam '+self.t))
  self.assertNotIn('user',rows[own['id']]); self.assertNotIn('person',rows[own['id']])
  self.assertEqual({role for role,ops in admins.ROLE_OPS.items() if 'tokens_list' in ops},{'auditor','people','security'})
  for role,ops in admins.ROLE_OPS.items(): self.assertIn('portal_whoami',ops,role)
  self.assertNotIn('tokens_list',admins.HUB_ACCOUNT_ONLY)
 def test_what_needs_a_look_inside_the_closed_group(self):
  """A legal hold in force, an open detection case and an expired admin API key are counted from reads the hub already has, none of them
  written to the audit log."""
  for op in ('data_settings','detection_cases','admin_api_list'):
   self.assertIn(op,operations.ADMIN); self.assertIn(op,operations.UNAUDITED)
  before=len(store.data_settings()['holds'])
  p=store.create_project('Views hold '+self.t,'views test')['id']
  hold=store.legal_hold_place('project',p,'Matter '+self.t)
  self.assertEqual(len(store.data_settings()['holds']),before+1)
  store.legal_hold_end(hold['id'],'Test over')
  self.assertEqual(len(store.data_settings()['holds']),before)
  cases=store.detection_cases(state='open',limit=1)
  self.assertIsInstance(cases['counts']['open'],int)
  for k in store.admin_api_list()['keys']: self.assertIn(k['state'],('ok','expired','needs an end date'))
 @unittest.skipUnless(_shutil.which('node'),'node is not installed')
 def test_the_fold_and_mine_or_everyone_in_the_portal(self):
  """portal_tests/hub_views_test.js: the fold, what opens it, what it says while closed, Mine and Everyone, and the shared scripts it
  relies on; and no shared script calls a helper that a wrapped script keeps to itself."""
  import subprocess
  for name in ('hub_views_test.js','private_names_test.js'):
   with self.subTest(test=name):
    r=subprocess.run(['node',str(ROOT/'portal_tests'/name)],capture_output=True,text=True,timeout=120)
    self.assertEqual(r.returncode,0,r.stdout+r.stderr)
