"""Plugins (hub 1.100.0, hubstore/plugins.py, docs/plugins.md): widgets, agents and repeating board jobs added without changing the hub's code.
A plugin is installed off and works only after an owner approves each permission it needs; the hub-wide switch stops them all; updates from
GitHub go in by themselves only when they ask for nothing new (one-person hubs); plugins that come with the hub (the Agent Kit) may put files
on computers, and nobody else's may. The sample plugin is docs/plugin-example/plugin.json."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, copy, io, json, tempfile, time, unittest, unittest.mock, zipfile
from pathlib import Path
import store
from hubstore import plugins as pl, widgets as wg
from hubstore.policy import Forbidden
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['PluginManifestTests','PluginSingleTests','PluginBundledTests','PluginUpdateTests','PluginRoleTests','PluginPageTests']
ROOT=Path(__file__).resolve().parents[1]
SAMPLE=json.loads((ROOT/'docs'/'plugin-example'/'plugin.json').read_text(encoding='utf-8'))
ALL=['widgets','agents','board']

def sample(**kw):
 m=copy.deepcopy(SAMPLE); m.update(kw); return m
def clean():
 with store.connect() as c:
  for t in ('plugin_pending','plugin_runs','plugin_log','widget_defs','widget_layouts','widget_settings'): c.execute(f'DELETE FROM {t}')
  c.execute('DELETE FROM plugins'); c.execute("DELETE FROM meta WHERE key='plugins'")
 pl.plugins_sync_bundled()   # the bundled ones come back as a new hub has them
def zipped(m,top='release-helper-1.0.0/'):
 b=io.BytesIO()
 with zipfile.ZipFile(b,'w') as z: z.writestr(top+'plugin.json',json.dumps(m)); z.writestr(top+'README.md','# hi\n')
 return base64.b64encode(b.getvalue()).decode()
def mine(answer,pid): return next(p for p in answer['plugins'] if p['id']==pid)

class PluginManifestTests(unittest.TestCase):
 def test_the_sample_is_a_valid_plugin(self):
  m=pl._pl_manifest(SAMPLE)
  self.assertEqual(pl._pl_perms(m),ALL)
  self.assertEqual([w['key'] for w in m['widgets']],['board-now','release-links'])
  self.assertEqual(m['jobs'][0]['schedule'],'mon 09:00')
 def test_a_bad_manifest_is_refused_with_its_reason(self):
  bad=[(sample(id='A b'),'id'),(sample(colour='red'),'colour'),(sample(format=2),'format'),(sample(version='one'),'version'),
       (sample(widgets=[{'key':'x','spec':{'kind':'links','title':'L','links':[{'label':'x','url':'javascript:alert(1)'}]}}]),'https://'),
       (sample(jobs=[dict(SAMPLE['jobs'][0],schedule='every 15m')]),'every 60 minutes'),
       (sample(jobs=[dict(SAMPLE['jobs'][0],agent='nobody')]),'agent'),
       (sample(computer={'dir':'builtin/agent-kit','run':'install_kit.py'}),'computer'),
       (sample(widgets=[SAMPLE['widgets'][0]]*2),'share the key')]
  for m,why in bad:
   with self.assertRaises(ValueError,msg=why) as e: pl._pl_manifest(m)
   self.assertIn(why.lower(),str(e.exception).lower(),m)
 def test_a_zip_holds_plugin_json_at_its_root_or_in_one_folder(self):
  for top in ('','release-helper-1.0.0/'):
   m=pl._pl_read(None,zipped(SAMPLE,top)); self.assertEqual(json.loads(m)['id'] if isinstance(m,str) else m['id'],'release-helper')
  with self.assertRaises(ValueError): pl._pl_read(None,base64.b64encode(b'not a zip').decode())

class PluginSingleTests(unittest.TestCase):
 def setUp(self):
  single(); clean(); self.addCleanup(clean)
  self.p=store.create_project('Plugin project '+tag())['id']
 def test_installed_off_then_turned_on_with_each_permission(self):
  got=store.plugin_install(manifest=SAMPLE)
  p=mine(got,'release-helper'); self.assertEqual((p['state'],p['active'],p['missing']),('off',False,ALL))
  self.assertFalse([w for w in store.widgets_get()['widgets'] if w.get('plugin')])   # nothing works while it is off
  with self.assertRaises(ValueError): store.plugin_turn_on('release-helper',approve=['widgets'])   # each permission is named
  with self.assertRaises(ValueError): store.plugin_install(manifest=SAMPLE)   # one copy of an id
  p=mine(store.plugin_turn_on('release-helper',approve=ALL),'release-helper'); self.assertTrue(p['active'])
  ws=[w for w in store.widgets_get()['widgets'] if w.get('plugin')]
  self.assertEqual([w['id'] for w in ws],['p_release-helper_board-now','p_release-helper_release-links'])
  self.assertTrue(all(not w['mine'] and w['by']=='the Release helper plugin' for w in ws))
  lay=store.widget_layout_set('projects',dict(v=2,order=['p_release-helper_board-now','right-now']))
  self.assertEqual(lay['layouts']['projects']['order'][0],'p_release-helper_board-now')
  for op in (lambda: store.widget_delete('p_release-helper_board-now'),lambda: store.widget_save(dict(kind='note',title='x',text='y'),id='p_release-helper_board-now')):
   with self.assertRaises((ValueError,Forbidden)): op()
  store.plugin_turn_off('release-helper')
  self.assertFalse([w for w in store.widgets_get()['widgets'] if w.get('plugin')])
  self.assertNotIn('p_release-helper_board-now',store.widgets_get()['layouts']['projects']['order'])
 def test_the_hub_switch_stops_every_plugin(self):
  store.plugin_install(manifest=SAMPLE); store.plugin_turn_on('release-helper',approve=ALL)
  store.plugins_hub_set(on=False)
  self.assertFalse([w for w in store.widgets_get()['widgets'] if w.get('plugin')])
  self.assertFalse(store.plugin_computer_get('k1')['on'])
  with self.assertRaises(ValueError): store.plugin_agent_task('release-helper','notes-writer','x')
  store.plugins_hub_set(on=True,upload=False)
  with self.assertRaises(Forbidden): store.plugin_install(zip_b64=zipped(sample(id='other-one')))
 def test_a_zip_installs_and_removing_takes_its_widgets_off_every_layout(self):
  store.plugin_install(zip_b64=zipped(sample(id='zip-helper')))
  store.plugin_turn_on('zip-helper',approve=ALL)
  store.widget_layout_set('projects',dict(v=2,order=['p_zip-helper_release-links']))
  store.plugin_remove('zip-helper')
  self.assertNotIn('p_zip-helper_release-links',store.widgets_get()['layouts']['projects']['order'])
  with self.assertRaises(ValueError): store.plugin_remove('agent-kit')   # bundled ones are turned off instead
 def test_board_jobs_plan_first_run_when_due_and_skip_while_the_last_is_open(self):
  store.plugin_install(manifest=sample(jobs=[dict(SAMPLE['jobs'][0],schedule='every 2h')])); store.plugin_turn_on('release-helper',approve=ALL)
  self.assertEqual(store.plugins_tick(),0)   # no project picked: it runs nowhere
  with self.assertRaises(ValueError): store.plugin_job_run_now('release-helper','weekly-check',self.p)
  store.plugin_settings_set('release-helper',projects=[self.p])
  now=time.time()
  self.assertEqual(store.plugins_tick(now),0)   # the first look only plans
  [run]=mine(store.plugins_list(),'release-helper')['jobs'][0]['runs']; self.assertGreater(run['next'],now)
  self.assertEqual(store.plugins_tick(run['next']+1),1)
  [run]=mine(store.plugins_list(),'release-helper')['jobs'][0]['runs']
  self.assertTrue(run['task'],run['note'])
  self.assertEqual(store.plugins_tick(run['next']+1),0)   # the last run is still open: skipped and planned again
  [run]=mine(store.plugins_list(),'release-helper')['jobs'][0]['runs']; self.assertIn('still on the board',run['note'])
  store.plugin_settings_set('release-helper',jobs={'weekly-check':{'off':True}})
  self.assertEqual(store.plugins_tick(run['next']+7200),0)
  got=store.plugin_job_run_now('release-helper','weekly-check',self.p); self.assertTrue(got['task'])
  with self.assertRaises(ValueError): store.plugin_settings_set('release-helper',jobs={'weekly-check':{'schedule':'every 10m'}})
 def test_an_agent_sends_work_with_its_instructions_first(self):
  store.plugin_install(manifest=SAMPLE); store.plugin_turn_on('release-helper',approve=ALL)
  got=store.plugin_agent_task('release-helper','notes-writer','Write the 2.0 notes',detail='Keep it short.',project_id=self.p)
  self.assertTrue(got['task'])
  with self.assertRaises(ValueError): store.plugin_agent_task('release-helper','nobody','x')
  with self.assertRaises(ValueError): store.plugin_turn_on('release-helper',approve=['widgets','board'])   # every permission it needs, or it stays as it is
  self.assertIn('Release notes writer',store.plugins_list()['plugins'][-1]['log'][0]['detail'])
 def test_board_names_a_plugins_tasks_by_the_plugin(self):
  store.plugin_install(manifest=SAMPLE); store.plugin_turn_on('release-helper',approve=ALL)
  with store.connect() as c:
   self.assertEqual(pl.plugin_label(c,'release-helper'),'The Release helper plugin')
   self.assertEqual(pl.plugin_job_label(c,'pl-release-helper-weekly-check'),'Weekly release check (Release helper)')

class PluginBundledTests(unittest.TestCase):
 def setUp(self): single(); clean(); self.addCleanup(clean)
 def test_the_agent_kit_comes_on_and_hands_computers_its_files(self):
  kit=mine(store.plugins_list(),'agent-kit')
  self.assertEqual((kit['origin'],kit['state'],kit['approved'],kit['removable'],kit['computer']),('bundled','on',['computers'],False,True))
  a=store.plugin_computer_get('pc-key')
  self.assertTrue(a['on']); self.assertEqual((a['source'],a['run']),('bundled','install_kit.py'))
  self.assertIn('install_kit.py',a['files']); self.assertTrue(all(len(f['hash'])==64 for f in a['files'].values()))
  raw=base64.b64decode(a['files']['install_kit.py']['data'])
  self.assertEqual(raw,(ROOT/'builtin'/'agent-kit'/'install_kit.py').read_bytes())
  b=store.plugin_computer_get('pc-key',files=False); self.assertNotIn('files',b); self.assertEqual(b['digest'],a['digest'])
 def test_off_other_computers_and_a_project_source(self):
  store.plugin_settings_set('agent-kit',computers=['pc-somewhere'])
  self.assertIn('not set for this computer',store.plugin_computer_get('pc-key')['why'])
  store.plugin_settings_set('agent-kit',computers='all')
  p=store.create_project('Kit project '+tag())['id']
  store.plugin_settings_set('agent-kit',kit_source=p)
  self.assertEqual(store.plugin_computer_get('pc-key'),dict(id='agent-kit',name='AI Hub Agent Kit',version=mine(store.plugins_list(),'agent-kit')['version'],run='install_kit.py',on=True,source='project',project=p))
  store.plugin_turn_off('agent-kit')
  self.assertIn('turned off',store.plugin_computer_get('pc-key')['why'])
  self.assertFalse(store.plugin_computer_get('pc-key',id='release-helper')['on'])
 def test_a_newer_bundled_version_keeps_choices_and_waits_for_a_new_permission(self):
  with tempfile.TemporaryDirectory() as d:
   kit=json.loads((ROOT/'builtin'/'plugins'/'agent-kit'/'plugin.json').read_text(encoding='utf-8'))
   (Path(d)/'agent-kit').mkdir(); (Path(d)/'agent-kit'/'plugin.json').write_text(json.dumps(dict(kit,version='9.0.0',widgets=SAMPLE['widgets'][1:])),encoding='utf-8')
   with unittest.mock.patch.object(pl,'PL_BUNDLED_DIR',Path(d)):
    store.plugin_settings_set('agent-kit',computers=['pc-a'])
    k=mine(store.plugins_list(),'agent-kit')
    self.assertEqual((k['version'],k['missing'],k['settings']['computers']),('9.0.0',['widgets'],['pc-a']))
    self.assertFalse([w for w in store.widgets_get()['widgets'] if w.get('plugin')=='agent-kit'])
 def test_only_bundled_plugins_put_files_on_computers(self):
  with self.assertRaises(ValueError) as e: store.plugin_install(manifest=sample(id='sneaky',computer={'dir':'builtin/agent-kit','run':'install_kit.py'}))
  self.assertIn('computer',str(e.exception).lower())

class PluginUpdateTests(unittest.TestCase):
 def setUp(self):
  single(); clean(); self.addCleanup(clean); self.rel={}
  def fetch(url):
   if url.endswith('/releases/latest'): return 200,json.dumps(dict(tag_name='v'+self.rel['version'],assets=[dict(name='plugin.zip',size=100,browser_download_url='https://github.com/o/r/releases/download/x/plugin.zip')])).encode()
   return 200,base64.b64decode(zipped(self.rel))
  p=unittest.mock.patch.object(pl,'PL_FETCH',fetch); p.start(); self.addCleanup(p.stop)
 def test_a_safe_update_goes_in_by_itself_and_a_new_permission_waits(self):
  self.rel=sample(source={'github':'o/r'})
  got=store.plugin_install(github='o/r'); self.assertEqual(mine(got,'release-helper')['origin'],'github')
  store.plugin_turn_on('release-helper',approve=ALL)
  self.rel=sample(version='1.0.1',source={'github':'o/r'})
  p=mine(store.plugin_update_check('release-helper'),'release-helper'); self.assertEqual((p['version'],p['pending']),('1.0.1',None))
  self.rel=sample(version='1.1.0',source={'github':'o/r'},agents=[dict(SAMPLE['agents'][0],instructions='Do something else.')])
  p=mine(store.plugin_update_check('release-helper'),'release-helper')
  self.assertEqual(p['version'],'1.0.1'); self.assertTrue(p['pending']['text_changed'])
  p=mine(store.plugin_update_apply('release-helper'),'release-helper'); self.assertEqual((p['version'],p['pending']),('1.1.0',None))
 def test_ask_and_multi_user_hubs_wait_for_an_owner(self):
  self.rel=sample(source={'github':'o/r'}); store.plugin_install(github='o/r'); store.plugin_turn_on('release-helper',approve=ALL)
  store.plugins_hub_set(updates='ask')
  self.rel=sample(version='1.0.2',source={'github':'o/r'})
  p=mine(store.plugin_update_check(),'release-helper'); self.assertEqual((p['version'],p['pending']['version']),('1.0.0','1.0.2'))
 def test_github_off_refuses_it(self):
  store.plugins_hub_set(github=False)
  with self.assertRaises(Forbidden): store.plugin_install(github='o/r')
  self.assertEqual(store.plugins_update_tick(),0)

class PluginRoleTests(AdminBase):
 def setUp(self): super().setUp(); clean(); self.addCleanup(clean)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_owners_manage_security_turns_off_auditors_read(self):
  sec,_=self.make_admin('pls-'+self.t,'security'); aud,_=self.make_admin('pla-'+self.t,'auditor'); own,_=self.make_admin('plo-'+self.t,'owner')
  ppl,_=self.make_admin('plp-'+self.t,'people')
  self.ok(self.me(own,'plugin_install',manifest=SAMPLE)); self.ok(self.me(own,'plugin_turn_on',id='release-helper',approve=ALL))
  for tok in (sec,aud): self.assertEqual(len(self.ok(self.me(tok,'plugins_list'))['plugins'])>=2,True)
  self.assertNotEqual(self.me(ppl,'plugins_list').status_code,200)
  for tok in (sec,aud,ppl):
   self.assertEqual(self.me(tok,'plugin_install',manifest=sample(id='nope-'+self.t)).status_code,403)
   self.assertNotEqual(self.me(tok,'plugin_turn_on',id='release-helper',approve=ALL).status_code,200)
  self.assertNotEqual(self.me(aud,'plugin_turn_off',id='release-helper').status_code,200)
  self.assertEqual(self.me(sec,'plugins_hub_set',on=True,upload=False).status_code,403)   # security admins may only turn plugins off
  self.ok(self.me(sec,'plugin_turn_off',id='release-helper'))
  self.assertEqual(self.me(sec,'plugin_turn_on',id='release-helper',approve=ALL).status_code,403)
  self.ok(self.me(sec,'plugins_hub_set',on=False))
 def test_widgets_reach_the_groups_an_owner_picks(self):
  own,_=self.make_admin('plo2-'+self.t,'owner')
  self.ok(self.me(own,'plugin_install',manifest=SAMPLE)); self.ok(self.me(own,'plugin_turn_on',id='release-helper',approve=ALL))
  a=self.session('plw-'+self.t)
  see=lambda tok:[w['id'] for w in self.ok(self.me(tok,'me_widgets_get'))['widgets'] if w.get('plugin')]
  self.assertIn('p_release-helper_release-links',see(a))
  g=store.group_add('Plugin group '+self.t)['id']
  self.ok(self.me(own,'plugin_settings_set',id='release-helper',widgets_for=[g]))
  self.assertEqual(see(a),[])

class PluginPageTests(unittest.TestCase):
 def test_the_settings_tab_and_the_page_script(self):
  js=(ROOT/'static'/'js'/'plugins.js').read_text(encoding='utf-8')
  for name in ('function pluginsBuild','function pluginsLoad','plugins_list','plugin_turn_on','plugin_check'): self.assertIn(name,js)
  page=(ROOT/'static'/'js'/'settings-page.js').read_text(encoding='utf-8')
  self.assertIn("['plugins','Plugins']",page)
  self.assertIn('static/js/plugins.js',(ROOT/'static'/'index.html').read_text(encoding='utf-8'))
 def test_operations_are_registered_with_roles(self):
  from hubweb import operations
  from hubstore import admins
  for op in ('plugins_list','plugin_check','plugin_install','plugin_turn_on','plugin_turn_off','plugin_remove','plugin_settings_set','plugins_hub_set',
             'plugin_update_check','plugin_update_apply','plugin_job_run_now','plugin_agent_task'):
   self.assertIn(op,operations.ADMIN,op); self.assertIn(op,admins.ADMIN_ACTOR_OPS,op)
  self.assertIn('plugin_computer_get',operations.DEVICE)
