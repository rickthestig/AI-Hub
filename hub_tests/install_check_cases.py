"""Portable installation checks (hub 1.166.0 with client aihub-1.83.0; December 20 review, larger proposal 4; hubstore/install_check.py,
docs/install-checks.md). What a setup needs on one computer (providers, local folders, secrets by name, plugins, GPU, Docker), where its
work would go, and a rehearsal on the computer whose answer is compared with it, failing on any unexpected outbound connection."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json
import store
from hub_tests.board_cases import _Base
__all__=['InstallCheckTests']


class InstallCheckTests(_Base):
 def setUp(self):
  super().setUp()
  self.box=store.tokens_create('Blank box '+self.t)['id']
  with store.connect() as c:
   c.execute('UPDATE tokens SET info=?,fingerprint=? WHERE id=?',(json.dumps(dict(hostname='blank-'+self.t,agents='claude:terminal')),'ab'+self.t[:10].ljust(10,'0'),self.box))
   c.execute('INSERT OR REPLACE INTO setup_found(device,observed,report) VALUES(?,?,?)',(self.box,time.time(),json.dumps(dict(gpus=[],services=[dict(kind='ollama',models=['tiny'])],cpus=4,memory_mb=8192))))
  self.addCleanup(self.drop)
  self.p=store.create_project('Portable '+self.t)['id']; save(self.p,{'app.py':'print(1)\n'},'start')
  self.claude=store.board_agent_set(self.box,'worker','claude','sonnet')['id']
  store.setup_route_rules_set(self.p,data='no_cloud',roles=dict(simple=dict(prefer=[self.claude,f'any:ollama@pc-{"ab"+self.t[:10].ljust(10,"0")}'])))
  store.project_secrets_set(self.p,['API_TOKEN'])
 def drop(self):
  store.setup_route_rules_set(self.p,reset=True)
  with store.connect() as c:
   c.execute('DELETE FROM setup_found WHERE device=?',(self.box,)); c.execute('DELETE FROM install_rehearsals')
 def test_the_plan_maps_what_the_setup_needs_and_where_its_work_goes(self):
  plan=store.install_check_plan(self.box,projects=[self.p])
  need={(n['kind'],n['name']):n for n in plan['needs']}
  self.assertTrue(need[('provider','claude')]['found']); self.assertTrue(need[('provider','ollama')]['found'])
  self.assertFalse(need[('path',f'Portable {self.t}')]['found']); self.assertIn('aihub.py link',need[('path',f'Portable {self.t}')]['fix'])
  self.assertFalse(need[('secret','API_TOKEN')]['found']); self.assertNotIn('value',json.dumps(plan['projects']))   # by name only
  self.assertFalse(need[('gpu','local models')]['found']); self.assertIn('CPU',need[('gpu','local models')]['fix'])
  goes={w['agent']:w for w in plan['where'] if w.get('agent')}
  self.assertEqual(goes['ollama']['goes'],'local'); self.assertEqual(goes['claude']['goes'],'cloud'); self.assertIn('refused',goes['claude']['text'])
  self.assertFalse(plan['local_only'])
  self.assertIn('needs',store.install_check_plan(self.box,starter='personal'))   # a starter profile maps too
  with self.assertRaisesRegex(ValueError,'No such computer'): store.install_check_plan('nope')
 def test_a_rehearsal_offline_passes_only_with_nothing_missing_and_nothing_leaving(self):
  r=store.install_rehearsal_start(self.box,projects=[self.p])
  self.assertEqual(r['state'],'waiting'); self.assertEqual(r['mode'],'offline')
  task=[t for t in store.tasks_claim(self.box) if t['kind']=='rehearse'][0]; self.assertEqual(task['name'],'offline')
  facts=dict(offline=True,blank_home=True,agents=dict(claude=True,ollama=False),services=[dict(kind='ollama')],gpus=[],docker=dict(daemon=False,permission=False),
             outbound=[dict(host='telemetry.example.com',port=443,allowed=False)],cpus=4,memory_mb=8192,python='3.12.1')
  store.tasks_report(self.box,task['id'],'done','Rehearsal in a blank folder\nRehearsal: '+json.dumps(facts))
  got=store.install_rehearsal_get(r['id']); res=got['result']
  self.assertEqual(got['state'],'needs_work'); self.assertFalse(res['ok']); self.assertTrue(res['cpu_only'])
  self.assertEqual([x['host'] for x in res['outbound']],['telemetry.example.com'])
  self.assertTrue(any('API_TOKEN' in l for l in res['summary'])); self.assertTrue(any('CPU-only' in l for l in res['summary']))
  # the same computer once its folder and secret are there, with nothing leaving: it passes (CPU-only is a note, not a failure)
  with store.connect() as c:
   c.execute('INSERT OR IGNORE INTO homes VALUES(?,?)',(self.p,self.box))
   c.execute('INSERT OR REPLACE INTO secret_presence(device,project,name,has,store,reported) VALUES(?,?,?,?,?,?)',(self.box,self.p,'API_TOKEN',1,'keyring',time.time()))
  r2=store.install_rehearsal_start(self.box,projects=[self.p])
  task=[t for t in store.tasks_claim(self.box) if t['kind']=='rehearse'][0]
  store.tasks_report(self.box,task['id'],'done','Rehearsal: '+json.dumps(dict(facts,docker=dict(daemon=True,permission=True),outbound=[dict(host='127.0.0.1',port=11434,allowed=True)])))
  got=store.install_rehearsal_get(r2['id']); self.assertEqual(got['state'],'passed',got['result']['summary'])
  self.assertEqual(len(store.install_rehearsals(self.box)),2)
  r3=store.install_rehearsal_start(self.box,offline=False)
  task=[t for t in store.tasks_claim(self.box) if t['kind']=='rehearse'][0]; self.assertEqual(task['name'],'online')
  store.tasks_report(self.box,task['id'],'skipped','Unknown task kind rehearse')
  self.assertEqual(store.install_rehearsal_get(r3['id'])['state'],'skipped')   # an older client
  with self.assertRaises(ValueError): store.install_rehearsal_start(self.box,offline='yes')
