"""Portable profiles (hub 1.151.0, hubstore/profiles.py, docs/profiles.md): GENERALIZE section 5. A profile holds board, routing and local AI
settings with computers by hostname and no device ids; it is checked before it loads, loads all at once or not at all, never loosens a limit
this hub set, refuses settings a profile may not carry, remaps hosts, and any load can be rolled back."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, os, time, unittest
from unittest import mock
import store
from hubstore import profiles as pf, route_rules as rr, setup_models as sm
from hubweb import operations
from hubweb.portal_login import STEPUP
from hub_tests.board_cases import _clear
from hub_tests.teamwork_users_cases import single
__all__=['ProfileTests']

def _reset():
 with store.connect() as c:
  for t in ('route_rules','route_counts','setup_limits','profile_versions'): c.execute(f'DELETE FROM {t}')
 rr._cache.clear(); rr._ucache.clear()
def _computer(name):
 k=store.tokens_create(name)['id']; fp=os.urandom(16).hex()
 with store.connect() as c: c.execute('UPDATE tokens SET fingerprint=?,info=?,enrolled=?,last_seen=? WHERE id=?',(fp,json.dumps(dict(hostname=name)),time.time(),time.time(),k))
 return 'pc-'+fp[:12]
def _profile(settings): return json.dumps(dict(format='aihub-profile',schema=1,settings=settings))

class ProfileTests(unittest.TestCase):
 def setUp(self):
  single(); _clear(); _reset(); self.addCleanup(_clear); self.addCleanup(_reset); self.t=tag()
  self.ha,self.hb=f'alpha-{self.t}',f'beta-{self.t}'
  self.a,self.b=_computer(self.ha),_computer(self.hb)
  self.p=store.create_project('Profile project '+self.t)['id']
 def test_ops_are_owner_portal_ops_and_loads_need_a_fresh_sign_in(self):
  for op in ('profile_export','profile_starters','profile_check','profile_apply','profile_versions','profile_rollback'): self.assertIn(op,operations.ADMIN)
  self.assertTrue({'profile_apply','profile_rollback'}<=STEPUP); self.assertTrue({'profile_apply','profile_rollback'}<=store.ADMIN_ACTOR_OPS)
  self.assertNotIn('profile_apply',operations.UNAUDITED)
 def test_export_names_computers_by_hostname_and_checks_unchanged(self):
  store.setup_route_rules_set('',computers=[self.a,self.b],roles=dict(simple=dict(prefer=[f'any:opencode@{self.a}'])))
  store.setup_route_rules_set(self.p,data='no_cloud')
  sm.setup_limits_set(self.a,paused=True,quiet_start='22:00',quiet_end='07:00',keep_alive_minutes=5,max_download_gb=40)
  out=store.profile_export()
  self.assertNotIn(self.a,out['text']); self.assertNotIn(self.b,out['text']); self.assertIn('host:'+self.ha,out['text'])
  self.assertIn(f'any:opencode@host:{self.ha}',out['text']); self.assertNotIn('controller',out['text'])
  doc=json.loads(out['text']); self.assertEqual(sorted(doc['settings']),['board','local_ai','routing'])
  k=store.profile_check(text=out['text'])
  self.assertTrue(k['unchanged'],k['changes']); self.assertEqual(k['missing_hosts'],[]); self.assertIn(self.ha,k['hosts'])
 def test_a_profile_moves_to_other_hosts_with_a_map_and_loads(self):
  store.setup_route_rules_set('',computers=[self.a]); sm.setup_limits_set(self.a,quiet_start='23:00',quiet_end='06:00')
  text=store.profile_export(['routing','local_ai'])['text'].replace(self.ha,'old-server')
  _reset()
  self.assertIn('empty list means any computer',store.profile_check(text=text)['refused'][0])   # 1.329.0: the check answers, so the page can ask which computer is meant
  with self.assertRaisesRegex(ValueError,'empty list means any computer'): store.profile_apply(text=text)
  k=store.profile_check(text=text,map={'old-server':self.hb})
  self.assertFalse(k['unchanged']); self.assertEqual(k['missing_hosts'],[])
  out=store.profile_apply(text=text,map={'OLD-SERVER':self.hb},expect_sha256=k['sha256'],note='  moved   over ')
  self.assertEqual(sorted(out['sections']),['local_ai','routing'])
  self.assertEqual(store.setup_route_rules()['hub']['computers'],[self.b])
  with store.connect() as c: self.assertEqual(sm._limits_row(c,self.b)['quiet_start'],23*60)
  v=store.profile_versions()['versions'][0]; self.assertEqual((v['kind'],v['note'],v['source']),('load','moved over','file'))
 def test_a_missing_host_is_dropped_with_a_warning(self):
  text=_profile(dict(routing=dict(hub=dict(computers=['host:'+self.ha,'host:nowhere-'+self.t])),local_ai=[dict(computer='host:nowhere-'+self.t,paused=True)]))
  k=store.profile_check(text=text)
  self.assertEqual(k['missing_hosts'],['nowhere-'+self.t]); self.assertEqual(len(k['warnings']),2)
  store.profile_apply(text=text); self.assertEqual(store.setup_route_rules()['hub']['computers'],[self.a])
 def test_starters_preview_load_and_roll_back(self):
  names=[s['id'] for s in store.profile_starters()['starters']]
  self.assertEqual(names,['personal','dev_team','research','offline'])
  before=store.board_settings()['parallel']
  k=store.profile_check(starter='offline'); self.assertIn('Routing: the whole hub',[x['what'] for x in k['changes']])
  out=store.profile_apply(starter='offline',expect_sha256=k['sha256'])
  self.assertEqual(store.setup_route_rules()['hub']['data'],'no_cloud'); self.assertFalse(store.board_settings()['any_agent'])
  self.assertTrue(store.profile_check(starter='offline')['unchanged'])
  r=store.profile_rollback(out['version'])
  self.assertEqual(store.setup_route_rules()['hub'],rr._blank()); self.assertTrue(store.board_settings()['any_agent'])
  self.assertEqual(store.board_settings()['parallel'],before)
  self.assertEqual(store.profile_versions()['versions'][0]['kind'],'rollback')
  store.profile_rollback(r['version'])   # a rollback can be rolled back
  self.assertEqual(store.setup_route_rules()['hub']['data'],'no_cloud')
  with self.assertRaisesRegex(ValueError,'not the profile you checked'): store.profile_apply(starter='research',expect_sha256='0'*64)
  with self.assertRaisesRegex(ValueError,'No such profile version'): store.profile_rollback(10**6)
 def test_a_profile_never_loosens_this_hubs_limits(self):
  store.setup_route_rules_set('',data='no_cloud',computers=[self.a]); store.board_settings_set(merge_reviewed=False)
  text=_profile(dict(routing=dict(hub=dict(data='anywhere')),board=dict(merge_reviewed=True,parallel=7)))
  k=store.profile_check(text=text); self.assertEqual(len(k['warnings']),3,k['warnings'])
  store.profile_apply(text=text)
  hub=store.setup_route_rules()['hub']; self.assertEqual((hub['data'],hub['computers']),('no_cloud',[self.a]))
  s=store.board_settings(); self.assertFalse(s['merge_reviewed']); self.assertEqual(s['parallel'],7)
 def test_settings_a_profile_may_not_carry_are_refused(self):
  for bad,why in ((dict(board=dict(controller=dict(backend='api'))),'leader'),(dict(board=dict(add_by='members')),'multi-user'),
                  (dict(board=dict(nope=1)),'unknown setting'),(dict(board=dict(parallel=999)),'from 1 to 50'),(dict(access={}),'policy file'),
                  (dict(routing=dict(hub=dict(secret=1))),'unknown rule'),(dict(local_ai=[dict(computer='host:'+self.ha,shell='x')]),'unknown setting')):
   with self.assertRaisesRegex(ValueError,why,msg=bad): store.profile_check(text=_profile(bad))
  for bad in ('', 'x', json.dumps(dict(format='aihub-policy',schema=1,rules={})), json.dumps(dict(format='aihub-profile',schema=2,settings={}))):
   with self.assertRaises(ValueError,msg=bad): store.profile_check(text=bad)
  with self.assertRaises(ValueError): store.profile_check(text='x'*(pf.PF_TEXT_MAX+1))
  with self.assertRaises(ValueError): store.profile_check(starter='nope')
  with self.assertRaises(ValueError): store.profile_check(text=_profile({}),map={'a b':'c'})
  with self.assertRaises(ValueError): store.profile_apply(starter='personal',note='n'*(pf.PF_NOTE_MAX+1))
 def test_a_load_is_all_or_nothing(self):
  before=store.board_settings()['parallel']
  text=_profile(dict(board=dict(parallel=before+1),routing=dict(hub=dict(data='no_cloud')),local_ai=[dict(computer='host:'+self.ha,paused=True)]))
  with mock.patch.object(sm,'setup_limits_set',side_effect=ValueError('boom')):
   with self.assertRaisesRegex(ValueError,'Nothing was loaded'): store.profile_apply(text=text)
  self.assertEqual(store.board_settings()['parallel'],before); self.assertEqual(store.setup_route_rules()['hub'],rr._blank())
  self.assertEqual(store.profile_versions()['versions'],[])
