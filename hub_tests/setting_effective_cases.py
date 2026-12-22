"""Why a setting has its value (hub 1.208.0; UX-21 in docs/orchestration-roadmap.md; hubstore/setting_effective.py).
The value comes from the code that runs work; the hub's cap wins over a looser project cap; a reset preview changes nothing; the version
changes when any source changes, so a stale page can be stopped."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json
import store
from hubstore import environments
from hubweb import operations
__all__=['SettingEffectiveTests']

class SettingEffectiveTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Effective '+self.t)['id']
  self.addCleanup(self.drop)
 def drop(self):
  with store.connect() as c:
   c.execute('DELETE FROM ac_policies WHERE project=?',(self.p,)); c.execute('DELETE FROM route_rules WHERE scope=?',('project:'+self.p,)); c.execute('DELETE FROM dev_egress WHERE project=?',(self.p,))
 def rules(self,scope,caps):
  with store.connect() as c: c.execute('INSERT INTO route_rules(scope,rules,updated) VALUES(?,?,?) ON CONFLICT(scope) DO UPDATE SET rules=excluded.rules,updated=excluded.updated',(scope,json.dumps(dict(caps=caps)),1.0))
  from hubstore import route_rules as rr; rr._cache.clear()
 def test_budget_the_lower_cap_holds_and_reset_previews(self):
  v0=store.setting_effective(self.p,'budget')['version']
  self.rules('project:'+self.p,{'spend_day':5})
  got=store.setting_effective(self.p,'budget')
  self.assertNotEqual(got['version'],v0)   # a change anywhere moves the version
  day=[s for s in got['sources'] if s['name']=='spend a day (USD)'][0]
  self.assertEqual((day['project'],day['holds'],day['wins']),(5,5,'project'))
  self.assertEqual(got['reset'],'No cap')
  self.assertEqual(store.setting_effective(self.p,'budget')['version'],got['version'])   # reading changes nothing
 def test_network_and_automation(self):
  n=store.setting_effective(self.p,'network')
  self.assertEqual(n['value'],'Offline apart from the model gateway')
  environments.project_egress_set(self.p,True,presets=['pypi'],hosts=['example.org'])
  n2=store.setting_effective(self.p,'network')
  self.assertIn('example.org',n2['value']); self.assertNotEqual(n['version'],n2['version'])
  a=store.setting_effective(self.p,'automation')
  self.assertEqual([x['allowed'] for x in a['value']],[True,True,True])
  store.control_pause(self.p,'testing')
  b=store.setting_effective(self.p,'automation')
  self.assertFalse(any(x['allowed'] for x in b['value'])); self.assertNotEqual(a['version'],b['version'])
  self.assertTrue([s for s in b['sources'] if s['name']=='This project paused'][0]['wins'])
 def test_refusals_and_wiring(self):
  with self.assertRaises(ValueError): store.setting_effective(self.p,'colour')
  with self.assertRaises(ValueError): store.setting_effective('nope-'+self.t,'budget')
  self.assertIn('setting_effective',operations.ADMIN); self.assertIn('setting_effective',operations.UNAUDITED)
