"""Work Log P3, project templates (hub 1.158.0; docs/project-templates.md): starters for web apps, APIs, mobile, research and
infrastructure; a preview of the changes to checks, routing and the Docker environment before applying; no secrets; rollback."""
import json
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hub_tests.board_cases import _Base
from hubstore import project_templates as tp, environments as env, route_rules as rr
__all__=['ProjectTemplateTests']

class ProjectTemplateTests(_Base):
 def setUp(self):
  super().setUp()
  self.p=store.create_project('Tpl '+self.t)['id']; save(self.p,{'app.js':'1\n'},'start')
 def env(self):
  with store.connect() as c: return env.describe(c,self.p)
 def test_starters_are_valid_and_hold_no_secrets(self):
  got={t['id'] for t in store.project_templates()['templates'] if t['starter']}
  self.assertEqual(got,{'starter:web_app','starter:api','starter:mobile','starter:research','starter:infrastructure'})
  for k in tp.TP_STARTERS:
   doc=tp.tp_parse(store.project_template_export('starter:'+k)['text'])
   self.assertEqual(doc['kind'],k); self.assertTrue(doc['settings']['checks'])
 def test_preview_changes_nothing_and_apply_makes_exactly_those_changes(self):
  store.live_checks_set(self.p,dict(checks=[dict(name='Readme',kind='files_present',patterns=['README*'])]))
  before=store.live_checks_get(self.p)['settings']['checks']
  pv=store.project_template_preview(self.p,'starter:web_app')
  self.assertFalse(pv['unchanged']); self.assertTrue(pv['loosens'])   # it turns the internet on for npm
  secs={c['section'] for c in pv['changes']}; self.assertEqual(secs,{'checks','environment'})
  self.assertEqual(store.live_checks_get(self.p)['settings']['checks'],before)   # a preview changes nothing
  with self.assertRaises(ValueError): store.project_template_apply(self.p,'starter:web_app',expect_sha256='0'*64)
  got=store.project_template_apply(self.p,'starter:web_app',expect_sha256=pv['sha256'])
  self.assertEqual(len(got['changes']),len(pv['changes']))
  names={c['name'] for c in store.live_checks_get(self.p)['settings']['checks']}
  self.assertIn('Readme',names); self.assertIn('No keys or passwords',names)   # merged by name: the project's own check stays
  e=self.env(); self.assertEqual((e['choice'],e['check_preset']),('node','node')); self.assertTrue(e['egress']['enabled'])
  self.assertIn('registry.npmjs.org',e['egress']['allow'])
  self.assertTrue(store.project_template_preview(self.p,'starter:web_app')['unchanged'])   # applied twice changes nothing more
  h=store.project_template_history(self.p)['history']; self.assertEqual(h[0]['kind'],'apply')
  store.project_template_rollback(self.p,h[0]['id'])
  self.assertEqual(store.live_checks_get(self.p)['settings']['checks'],before)
  e=self.env(); self.assertFalse(e['egress']['enabled']); self.assertNotEqual(e['choice'],'node')
  self.assertEqual(store.project_template_history(self.p)['history'][0]['kind'],'rollback')
 def test_routing_is_only_tightened(self):
  store.setup_route_rules_set(self.p,data='no_cloud',caps=dict(requests_day=10))
  doc=json.loads(store.project_template_export('starter:research')['text'])
  doc['settings']['routing']=dict(data='anywhere',caps=dict(requests_day=50,tokens_day=1000))
  text=json.dumps(doc); pv=store.project_template_preview(self.p,text=text)
  rc=[c for c in pv['changes'] if c['section']=='routing']
  self.assertEqual([c['what'] for c in rc],['Daily cap tokens_day'])   # data stays off cloud; requests stay at 10
  self.assertTrue(any('never loosens' in w for w in pv['warnings'])); self.assertTrue(any('only lowers' in w for w in pv['warnings']))
  store.project_template_apply(self.p,text=text,expect_sha256=pv['sha256'])
  with store.connect() as c: r=rr._read(c,'project:'+self.p)
  self.assertEqual((r['data'],r['caps']),('no_cloud',dict(requests_day=10,tokens_day=1000)))
  pv=store.project_template_preview(self.p,'starter:infrastructure')
  self.assertFalse([c for c in pv['changes'] if c['section']=='routing'])   # already off cloud
 def test_secrets_and_other_fields_are_refused(self):
  doc=json.loads(store.project_template_export('starter:api')['text'])
  for bad in (dict(doc,env=dict(OPENAI_API_KEY='x')),dict(doc,settings=dict(doc['settings'],secrets=['A'])),
              dict(doc,settings=dict(doc['settings'],routing=dict(computers=['pc-1']))),
              dict(doc,text='use the key AKIA'+'ABCDEFGHIJKLMNOP')):
   with self.assertRaises(ValueError): store.project_template_preview(self.p,text=json.dumps(bad))
  with self.assertRaises(ValueError): store.project_template_preview(self.p,text='{"format":"x"}')
 def test_a_project_setup_is_kept_as_a_template_and_loads_elsewhere(self):
  store.live_checks_set(self.p,dict(checks=[dict(name='Readme',kind='files_present',patterns=['README*'])]))
  env.project_egress_set(self.p,True,presets=['pypi'],hosts=['example.org'])
  got=store.project_template_save(name='Our way '+self.t,project_id=self.p,kind='api')
  self.assertIn(got['id'],[t['id'] for t in store.project_templates()['templates']])
  q=store.create_project('Tpl2 '+self.t)['id']
  pv=store.project_template_preview(q,got['id'])
  store.project_template_apply(q,got['id'],expect_sha256=pv['sha256'])
  self.assertEqual([c['name'] for c in store.live_checks_get(q)['settings']['checks']],['Readme'])
  with store.connect() as c: self.assertIn('example.org',env.describe(c,q)['egress']['allow'])
  text=store.project_template_export(got['id'])['text']
  self.assertEqual(store.project_template_save(text=text)['name'],'Our way '+self.t)
  store.project_template_remove(got['id'])
  with self.assertRaises(ValueError): store.project_template_preview(q,got['id'])
  with self.assertRaises(ValueError): store.project_template_remove('starter:api')
 def test_a_failed_change_puts_everything_back(self):
  before=store.live_checks_get(self.p)['settings']['checks']
  pv=store.project_template_preview(self.p,'starter:api')
  real=store.setup_route_rules_set
  def boom(*a,**k): raise ValueError('broken')
  orig=env.project_egress_set; env.project_egress_set=boom
  try:
   with self.assertRaises(ValueError) as e: store.project_template_apply(self.p,'starter:api',expect_sha256=pv['sha256'])
  finally: env.project_egress_set=orig
  self.assertIn('Nothing was applied',str(e.exception))
  self.assertEqual(store.live_checks_get(self.p)['settings']['checks'],before)
  self.assertNotEqual(self.env()['choice'],'python'); self.assertEqual(real,store.setup_route_rules_set)
  for op in ('project_template_apply','project_template_rollback'):
   from hubweb import portal_login, operations
   from hubstore import admins
   self.assertIn(op,portal_login.STEPUP); self.assertIn(op,operations.ADMIN); self.assertIn(op,admins.ADMIN_ACTOR_OPS)
