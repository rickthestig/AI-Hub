"""Accounts with several keys and synced choices (hub 1.107.0, hubstore/accounts.py, static/js/prefs-sync.js, static/js/account.js,
static/js/me-account.js, docs/accounts.md). A one-person hub has one account, the hub's own: every key that belongs to no person, computers and
connected apps alike. On a hub for more than one person each person has theirs. Each account can rename its keys and keep its look and view
choices on the hub so they follow it from one device to the next; on a hub for more than one person the owners decide whether people may sync
and how many keys each may add."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import unittest, unittest.mock
from pathlib import Path
import store
from hubstore import accounts as acc, access, admins as adm
from hubweb import operations, sso_ops
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['AccountSingleTests','AccountMultiTests','AccountPageTests']
ROOT=Path(__file__).resolve().parents[1]
def clean():
 with store.connect() as c:
  for t in ('account_prefs','account_profiles','account_settings'): c.execute(f'DELETE FROM {t}')

class AccountSingleTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app); cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self): single(); clean(); self.addCleanup(clean)
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_the_hub_account_holds_every_key_that_is_no_persons_and_tells_computers_from_apps(self):
  t=tag(); laptop=store.tokens_create('Laptop '+t)
  with store.connect() as c: c.execute('INSERT INTO tokens(id,label,hash,created) VALUES(?,?,?,?)',('oc_'+t,'Connector: Claude','oc-hash-'+t,0))
  a=self.ok(self.rpc(self.web,'account_get'))
  self.assertEqual((a['kind'],a['account'],a['mode'],a['sync']),('owner',acc.OWNER,'single',True)); self.assertNotIn('rules',a)
  kinds={k['id']:k['kind'] for k in a['keys']}
  self.assertEqual(kinds[laptop['id']],'computer'); self.assertEqual(kinds['oc_'+t],'app')
  self.assertTrue(all('token' not in k for k in a['keys']))   # never a secret
  r=self.ok(self.rpc(self.web,'account_key_rename',id='oc_'+t,label='Claude on my phone'))
  self.assertEqual({k['id']:k['label'] for k in r['keys']}['oc_'+t],'Claude on my phone')
  for bad in (dict(id='nope',label='x'),dict(id=laptop['id'],label=' '),dict(id=laptop['id'],label='a\nb')):
   self.assertEqual(self.rpc(self.web,'account_key_rename',**bad).status_code,400,bad)
  self.assertEqual(self.ok(self.rpc(self.web,'account_set',name='Home'))['name'],'Home')
 def test_choices_sync_by_counter_newest_wins_and_removals_reach_other_devices(self):
  first=self.ok(self.rpc(self.web,'account_prefs_get',since=0)); self.assertEqual((first['prefs'],first['full'],first['seq']),({},True,0))
  a=self.ok(self.rpc(self.web,'account_prefs_set',changes={'aihub-theme':'dark','aihub-palette':'violet'},base=0,device='portal'))
  self.assertEqual(a['prefs'],{'aihub-theme':'dark','aihub-palette':'violet'}); self.assertEqual(a['seq'],2)
  same=self.ok(self.rpc(self.web,'account_prefs_set',changes={'aihub-theme':'dark'},base=2)); self.assertEqual((same['seq'],same['prefs']),(2,{}))   # unchanged: no new counter
  b=self.ok(self.rpc(self.web,'account_prefs_set',changes={'aihub-theme':'light','aihub-palette':None},base=2))
  self.assertEqual((b['seq'],b['full'],b['prefs']),(4,False,{'aihub-theme':'light','aihub-palette':None}))   # a removal comes back as null
  self.assertEqual(self.ok(self.rpc(self.web,'account_prefs_get',since=0))['prefs'],{'aihub-theme':'light'})
  self.assertTrue(self.ok(self.rpc(self.web,'account_prefs_get',since=99))['full'])   # a counter from before a clear starts over
  for bad in ({'Bad Name':'x'},{'aihub-theme':'a\x00'},{'aihub-theme':'x'*2001},{f'k{i}':'v' for i in range(51)},{'aihub-theme':3}):
   self.assertEqual(self.rpc(self.web,'account_prefs_set',changes=bad).status_code,400,str(bad)[:40])
  with unittest.mock.patch.object(acc,'ACC_PREFS_MAX',2):
   r=self.rpc(self.web,'account_prefs_set',changes={'a1':'1','a2':'2'}); self.assertEqual(r.status_code,400); self.assertIn('up to 2',r.json()['error'])
 def test_sync_off_keeps_nothing_and_clear_stops_syncing(self):
  self.ok(self.rpc(self.web,'account_prefs_set',changes={'aihub-theme':'dark'}))
  off=self.ok(self.rpc(self.web,'account_set',sync=False)); self.assertFalse(off['sync']); self.assertEqual(off['why'],'Turned off for this account')
  r=self.ok(self.rpc(self.web,'account_prefs_set',changes={'aihub-theme':'light'})); self.assertFalse(r['sync']); self.assertEqual(r['prefs'],{})
  self.assertTrue(self.ok(self.rpc(self.web,'account_set',sync=True))['sync'])
  self.assertEqual(self.ok(self.rpc(self.web,'account_prefs_get'))['prefs'],{'aihub-theme':'dark'})   # what was synced stays until cleared
  self.assertEqual(self.ok(self.rpc(self.web,'account_prefs_clear')),{'cleared':1,'sync':False})
  a=self.ok(self.rpc(self.web,'account_get')); self.assertEqual((a['sync'],a['prefs']),(False,0))
 def test_a_key_sees_its_own_account_through_the_api_and_mcp(self):
  t=tag(); k=store.tokens_create('Desk '+t); h={'Authorization':'Bearer '+k['token']}
  self.ok(self.rpc(self.web,'account_prefs_set',changes={'aihub-theme':'dark'}))
  mine=self.ok(self.rpc(h,'account_mine'))
  self.assertEqual(mine['kind'],'owner'); self.assertEqual(mine['choices'],{'aihub-theme':'dark'}); self.assertNotIn('rules',mine)
  self.assertEqual([x['id'] for x in mine['keys'] if x.get('this')],[k['id']])
  for op in ('account_get','account_prefs_set','account_set'): self.assertEqual(self.rpc(h,op).status_code,400,op)   # the portal's alone
 def test_operations_are_registered_where_they_belong(self):
  for op in ('account_get','account_set','account_key_rename','account_prefs_get','account_prefs_set','account_prefs_clear','accounts_settings_set'):
   self.assertIn(op,operations.ADMIN,op); self.assertIn(op,adm.ADMIN_ACTOR_OPS,op)
  self.assertIn('account_mine',operations.DEVICE)
  for op in ('me_account_get','me_account_set','me_key_rename','me_prefs_get','me_prefs_set','me_prefs_clear'): self.assertIn(op,sso_ops.PERSON,op)
  self.assertLessEqual(set(sso_ops.PERSON_READS),access.READ_OPS)
  self.assertEqual(self.rpc(self.web,'accounts_settings_set',people_sync=False).status_code,400)   # a one-person hub has no people

class AccountMultiTests(AdminBase):
 def setUp(self): super().setUp(); clean(); self.addCleanup(clean)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_each_person_has_their_own_account_and_choices(self):
  a=self.session('ac-'+self.t); b=self.session('ad-'+self.t); ua=self.person('ac-'+self.t)
  self.assertEqual(self.me(a,'account_get').status_code,400)   # the portal's operations are not a person's
  mine=self.ok(self.me(a,'me_account_get')); self.assertEqual((mine['kind'],mine['account']),('person',ua)); self.assertTrue(mine['sync'])
  self.assertTrue(all(not k['id'].startswith('ps_') for k in mine['keys']))   # the page's own sign-in key is not listed
  self.ok(self.me(a,'me_prefs_set',changes={'aihub-theme':'light'},base=0))
  self.assertEqual(self.ok(self.me(a,'me_prefs_get'))['prefs'],{'aihub-theme':'light'})
  self.assertEqual(self.ok(self.me(b,'me_prefs_get'))['prefs'],{})
  self.assertEqual(self.admin('account_prefs_get')['prefs'],{})   # nor the hub's own account
  key=store.tokens_create('Pa laptop '+self.t,user=ua)
  self.assertEqual(self.me(b,'me_key_rename',id=key['id'],label='Mine').status_code,400)   # not their key
  r=self.ok(self.me(a,'me_key_rename',id=key['id'],label='Work laptop')); self.assertIn('Work laptop',[k['label'] for k in r['keys']])
  mine=self.ok(self.rpc_key(key['token'],'account_mine')); self.assertEqual(mine['account'],ua); self.assertEqual(mine['choices'],{'aihub-theme':'light'})
  self.assertEqual(self.ok(self.me(a,'me_prefs_clear'))['sync'],False)
 def rpc_key(self,token,op,**args): return self.http.post('/api/rpc',json=dict(op=op,args=args),headers={'Authorization':'Bearer '+token})
 def test_owners_set_the_rules_for_people(self):
  a=self.session('ae-'+self.t); ua=self.person('ae-'+self.t)
  got=self.admin('accounts_settings_set',people_sync=False,people_keys_max=3)
  self.assertEqual(got['rules']['people_sync'],False); self.assertEqual(got['rules']['people_keys_max'],3); self.assertTrue(got['may_rules'])
  off=self.ok(self.me(a,'me_account_get')); self.assertFalse(off['sync']); self.assertIn("owner turned syncing off",off['why'])
  self.assertEqual(self.ok(self.me(a,'me_prefs_set',changes={'aihub-theme':'dark'}))['prefs'],{})
  self.assertTrue(self.admin('account_get')['sync'])   # the hub's own account is no person's
  for n in range(3): self.ok(self.me(a,'me_key_create',label=f'K{n} {self.t}'))
  r=self.me(a,'me_key_create',label='One more '+self.t); self.assertEqual(r.status_code,400); self.assertIn('the most this hub lets a person add',r.json()['error'])
  self.assertTrue(store.tokens_create('By the owner '+self.t,user=ua))   # an admin's key for them is not limited
  for bad in (dict(people_keys_max=7),dict(people_sync='yes')):
   with self.subTest(bad): self.assertEqual(self.http.post('/api/rpc',json=dict(op='accounts_settings_set',args=bad),headers=self.web).status_code,400)
  self.admin('accounts_settings_set',people_sync=True,people_keys_max=0)
 def test_admin_roles_use_their_own_account_and_only_owners_set_rules(self):
  sec,su=self.make_admin('as-'+self.t,'security')
  got=self.ok(self.me(sec,'account_get')); self.assertEqual((got['account'],got['kind']),(su,'person')); self.assertFalse(got['may_rules'])
  self.ok(self.me(sec,'account_prefs_set',changes={'aihub-palette':'moss'}))
  self.assertEqual(self.admin('account_prefs_get')['prefs'],{})
  self.assertEqual(self.ok(self.me(sec,'me_prefs_get'))['prefs'],{'aihub-palette':'moss'})   # the same account on their own page
  self.assertEqual(self.me(sec,'accounts_settings_set',people_sync=False).status_code,403)
 def test_a_persons_choices_go_with_their_data(self):
  a=self.session('af-'+self.t); ua=self.person('af-'+self.t)
  self.ok(self.me(a,'me_prefs_set',changes={'aihub-theme':'dark'}))
  ex=store.person_export(ua) if hasattr(store,'person_export') else None
  if ex is not None: self.assertIn('synced_choices',str(ex))
  def acc_n():
   with store.connect() as c: return c.execute('SELECT COUNT(*) FROM account_prefs WHERE account=?',(ua,)).fetchone()[0]
  self.assertEqual(acc_n(),1)
  with store.connect() as c: acc.account_forget(c,ua)
  self.assertEqual(acc_n(),0)

class AccountPageTests(unittest.TestCase):
 def test_the_pages_load_the_scripts_in_order_and_set_text_only(self):
  index=(ROOT/'static'/'index.html').read_text(); me=(ROOT/'static'/'me.html').read_text()
  self.assertLess(index.index('js/reauth.js'),index.index('js/prefs-sync.js')); self.assertLess(index.index('js/prefs-sync.js'),index.index('js/base.js'))
  self.assertLess(index.index('js/account.js'),index.index('js/settings-page.js'))
  self.assertIn('js/prefs-sync.js',me); self.assertLess(me.index('js/me.js'),me.index('js/me-account.js')); self.assertIn('id="me-account-panel"',me)
  for name in ('prefs-sync.js','account.js','me-account.js'):
   js=(ROOT/'static'/'js'/name).read_text(); self.assertNotIn('innerHTML',js,name); self.assertNotIn('eval(',js,name)
  sync=(ROOT/'static'/'js'/'prefs-sync.js').read_text()
  self.assertIn('navigator.webdriver',sync)   # scripted browsers (the layout check) never sync
  for key in ('aihub-theme','aihub-palette','aihub-glass','aihub-motion','hub.settings.tab'): self.assertIn(f"'{key}'",sync)
