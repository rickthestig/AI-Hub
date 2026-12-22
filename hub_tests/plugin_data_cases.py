"""Data collector plugins (hub 1.113.0, hubstore/plugin_data.py, hubweb/plugin_data_web.py, docs/plugins.md): a plugin asks to read agents,
board tasks, answers, what needs you and hand-offs; each kind is its own permission an owner approves; an owner makes it a read key; the key
reads only while the plugin is on, only approved kinds, only in the projects picked, and opens nothing else. The sample collector is
docs/plugin-example/collector (plugin.json and collect.py)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import copy, importlib.util, json, tempfile, time, unittest
from pathlib import Path
import store
from hubstore import plugins as pl, plugin_data as pd
from hubstore.policy import Forbidden
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
from hub_tests.plugin_cases import SAMPLE, clean as pl_clean
__all__=['PluginDataManifestTests','PluginDataReadTests','PluginDataServerTests','PluginDataRoleTests','PluginDataSampleTests']
ROOT=Path(__file__).resolve().parents[1]
COLLECTOR=json.loads((ROOT/'docs'/'plugin-example'/'collector'/'plugin.json').read_text(encoding='utf-8'))
READS=['read_agents','read_board','read_responses','read_needs_you','read_handoffs']
SECRET='ghp_'+'Q'*36

def collector(**kw):
 m=copy.deepcopy(COLLECTOR); m.update(kw); return m
def clean():
 with store.connect() as c: c.execute('DELETE FROM plugin_data_keys')
 pl_clean()
def task(project,title,status='todo',result='',review='',note='',kind='task',product='',updated=None):
 tid='bt_'+tag()+tag()[:4]; now=updated or time.time()
 with store.connect() as c:
  c.execute('INSERT INTO board_tasks(id,kind,project,product,title,status,result,review,note,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
   (tid,kind,project,product,title,status,result,review,note,now,now))
 return tid
def drop_tasks(*ids):
 with store.connect() as c:
  for i in ids: c.execute('DELETE FROM board_tasks WHERE id=?',(i,))


def drop_quick(*ids):
 with store.connect() as c:
  for h in ids: c.execute('DELETE FROM prompt_handoffs WHERE id=?',(h,))

class PluginDataManifestTests(unittest.TestCase):
 def test_the_sample_collector_asks_for_each_kind_by_name(self):
  m=pl._pl_manifest(COLLECTOR)
  self.assertEqual(pl._pl_perms(m),READS)
  self.assertEqual(m['collect']['reads'],list(pl.PL_READS))
  for k in READS: self.assertIn(k,pl.PL_PERMS)
 def test_a_bad_collect_is_refused_with_its_reason(self):
  bad=[(collector(collect={'reads':['agents']}),'why'),(collector(collect={'reads':[],'why':'x'}),'reads'),(collector(collect={'reads':['files'],'why':'x'}),'files'),
       (collector(collect={'reads':['agents'],'why':'x','send':'y'}),'collect'),(collector(collect=['agents']),'collect'),(collector(collect={'reads':'agents','why':'x'}),'reads')]
  for m,why in bad:
   with self.assertRaises(ValueError,msg=why) as e: pl._pl_manifest(m)
   self.assertIn(why.lower(),str(e.exception).lower(),m)
 def test_older_manifests_are_unchanged_and_reads_come_in_a_fixed_order(self):
  self.assertNotIn('collect',pl._pl_manifest(SAMPLE))   # a plugin that collects nothing keeps the manifest it had (bundled ones compare equal)
  m=pl._pl_manifest(collector(collect={'reads':['handoffs','agents','agents'],'why':'x'}))
  self.assertEqual(m['collect']['reads'],['agents','handoffs']); self.assertEqual(pl._pl_perms(m),['read_agents','read_handoffs'])
  both=pl._pl_manifest(dict(copy.deepcopy(SAMPLE),collect={'reads':['board'],'why':'x'}))
  self.assertEqual(pl._pl_perms(both),['widgets','agents','board','read_board'])
 def test_reading_more_or_saying_something_new_is_never_a_safe_update(self):
  old=pl._pl_manifest(collector(collect={'reads':['agents'],'why':'Keeps a log.'}))
  p=dict(m=old,approved=['read_agents'])
  self.assertTrue(pl._pl_safe(p,pl._pl_manifest(collector(version='1.0.1',collect={'reads':['agents'],'why':'Keeps a log.'}))))
  self.assertFalse(pl._pl_safe(p,pl._pl_manifest(collector(version='1.0.1',collect={'reads':['agents','responses'],'why':'Keeps a log.'}))))
  self.assertFalse(pl._pl_safe(p,pl._pl_manifest(collector(version='1.0.1',collect={'reads':['agents'],'why':'Sends it to a server.'}))))

class PluginDataReadTests(unittest.TestCase):
 def setUp(self):
  single(); clean(); self.addCleanup(clean)
  self.p=store.create_project('Collected '+tag())['id']; self.q=store.create_project('Not collected '+tag())['id']
  self.a=store.tokens_create('collector pc '+tag())['id']; self.b=store.tokens_create('other pc '+tag())['id']
  self.ids=[]; self.addCleanup(lambda: drop_tasks(*self.ids))
 def on(self,m=None,approve=None,projects=None):
  m=m or COLLECTOR
  store.plugin_install(manifest=m); store.plugin_turn_on(m['id'],approve=approve if approve is not None else pl._pl_perms(pl._pl_manifest(m)))
  store.plugin_settings_set(m['id'],data_projects=[self.p] if projects is None else projects)
  return store.plugin_data_key_new(m['id'])['key']
 def test_nothing_is_read_until_the_owner_turns_it_on_and_picks_projects(self):
  store.plugin_install(manifest=COLLECTOR)
  key=store.plugin_data_key_new('activity-collector')['key']
  self.assertTrue(key.startswith('apd_')); self.assertTrue(pd.PD_TOKEN_RE.fullmatch(key))
  with self.assertRaisesRegex(Forbidden,'is off'): store.plugin_data_read(key)
  with self.assertRaises(ValueError): store.plugin_turn_on('activity-collector',approve=['read_agents'])   # each read is approved by name
  store.plugin_turn_on('activity-collector',approve=READS)
  store.agent_status_report(self.a,'claude','working',session='s1',project_id=self.p,task='Fix the login page')
  got=store.plugin_data_read(key)
  self.assertEqual(got['projects'],[]); self.assertIn('note',got); self.assertEqual(got['agents'],[])   # no project picked yet: nothing
  self.assertEqual(got['kinds'],list(pl.PL_READS))
  with store.connect() as c: self.assertNotIn(key,json.dumps([dict(r) for r in c.execute('SELECT * FROM plugin_data_keys')]))   # only its hash is kept
 def test_each_kind_reads_only_the_picked_projects_with_secrets_removed(self):
  key=self.on()
  store.agent_status_report(self.a,'claude','working',session='s1',project_id=self.p,task='Fix the login page')
  store.agent_status_report(self.b,'codex','asking',session='s2',project_id=self.p,task='Which database?')
  store.agent_status_report(self.b,'codex','working',session='s3',project_id=self.q,task='Secret work elsewhere')
  store.agent_status_report(self.a,'claude','stopped',session='s4',project_id=self.p,result='Done. Used token='+SECRET)
  item=task(self.p,'Build the report page',kind='product'); self.ids.append(item)
  t1=task(self.p,'Write the page',status='review',result='Wrote it. '+SECRET,review='Looks fine',product=item)
  t2=task(self.p,'Pick a chart library',status='needs_you',note='Which library may it use?',product=item)
  t3=task(self.q,'Not yours',status='needs_you',result='hidden')
  self.ids+=[t1,t2,t3]
  save(self.p,{'a.txt':'1'}); save(self.q,{'a.txt':'1'})
  store.handoff_create(self.a,self.p,self.b,note='Carry on with the page')
  store.handoff_create(self.a,self.q,self.b,note='Elsewhere')
  quick=store.prompt_handoff_create('web','Run the tests',self.b,'claude',project=self.p)['id']   # only the portal and its board name a project
  store.prompt_handoff_reply(self.b,quick,'All 40 pass')
  other=store.prompt_handoff_create(self.a,'Somewhere else',self.b,'claude')['id']   # no project: only read with 'all'
  self.addCleanup(drop_quick,quick,other)   # the shared database keeps no extra tasks for the portal list's tests
  got=store.plugin_data_read(key)
  flat=json.dumps(got)
  self.assertNotIn(SECRET,flat); self.assertNotIn('Secret work elsewhere',flat); self.assertNotIn('Not yours',flat); self.assertNotIn('Elsewhere',flat); self.assertNotIn('Somewhere else',flat)
  self.assertEqual(sorted(a['session'] for a in got['agents']),['s1','s2','s4'])
  self.assertTrue(all(a['project']==self.p and a['computer_name'] for a in got['agents']))
  self.assertEqual({b['id']:(b['kind'],b['status'],b['item']) for b in got['board']},{item:('item','todo',''),t1:('task','review',item),t2:('task','needs_you',item)})
  [r]=got['responses']['tasks']; self.assertEqual((r['id'],r['review']),(t1,'Looks fine')); self.assertIn('[redacted]',r['result'])
  [ar]=got['responses']['agents']; self.assertEqual(ar['session'],'s4'); self.assertIn('[redacted]',ar['result'])
  self.assertEqual([x['id'] for x in got['needs_you']['tasks']],[t2]); self.assertEqual(got['needs_you']['tasks'][0]['why'],'Which library may it use?')
  self.assertEqual([x['session'] for x in got['needs_you']['agents']],['s2'])
  self.assertEqual([h['note'] for h in got['handoffs']['projects']],['Carry on with the page'])
  [q]=got['handoffs']['quick']; self.assertEqual((q['id'],q['prompt'],q['reply']),(quick,'Run the tests','All 40 pass'))
  self.assertNotIn('folder',got['agents'][0])   # computers' folders never leave
  for k in ('client','token'): self.assertNotIn(k,got['agents'][0])
  # since: only what changed after the last answer; agents and needs_you stay the whole current list
  again=store.plugin_data_read(key,since=got['now'])
  self.assertEqual((again['board'],again['responses']['tasks'],again['handoffs']['projects']),([],[],[]))
  self.assertEqual(len(again['agents']),3); self.assertEqual(len(again['needs_you']['tasks']),1)
  store.board_task_set(t2,status='todo')
  later=store.plugin_data_read(key,kinds='board,needs_you',since=got['now'])
  self.assertEqual([b['id'] for b in later['board']],[t2]); self.assertEqual(later['needs_you']['tasks'],[]); self.assertNotIn('agents',later)
  # 'all' reads every project and what belongs to none
  store.plugin_settings_set('activity-collector',data_projects='all')
  wide=json.dumps(store.plugin_data_read(key)); self.assertIn('Not yours',wide); self.assertIn('Somewhere else',wide)
  with store.connect() as c: self.assertGreaterEqual(c.execute('SELECT reads FROM plugin_data_keys').fetchone()[0],4)
 def test_only_approved_kinds_and_only_while_everything_is_on(self):
  m=collector(id='agents-only',collect={'reads':['agents'],'why':'Counts who works.'})
  key=self.on(m)
  self.assertIn('agents',store.plugin_data_read(key))
  for kinds in ('board',['responses'],'agents,handoffs'):
   with self.assertRaisesRegex(Forbidden,'may not read'): store.plugin_data_read(key,kinds=kinds)
  for bad in (dict(kinds='files'),dict(limit=0),dict(limit=501),dict(limit='x'),dict(since='later')):
   with self.assertRaises(ValueError,msg=bad): store.plugin_data_read(key,**bad)
  store.plugins_hub_set(on=False)
  with self.assertRaisesRegex(Forbidden,'off on this hub'): store.plugin_data_read(key)
  store.plugins_hub_set(on=True); store.plugin_turn_off('agents-only')
  with self.assertRaisesRegex(Forbidden,'is off'): store.plugin_data_read(key)
  store.plugin_turn_on('agents-only',approve=['read_agents'])
  self.assertIn('agents',store.plugin_data_read(key))
 def test_a_new_key_replaces_the_old_and_remove_ends_it(self):
  key=self.on()
  newer=store.plugin_data_key_new('activity-collector')['key']
  self.assertIsNone(store.plugin_data_read(key)); self.assertIn('agents',store.plugin_data_read(newer))
  row=next(p for p in store.plugins_list()['plugins'] if p['id']=='activity-collector')
  self.assertEqual(row['collect']['reads'],list(pl.PL_READS)); self.assertIsNotNone(row['collect']['key']); self.assertEqual(row['settings']['data_projects'],[self.p])
  self.assertTrue(any(x['event']=='read key made' for x in row['log']))
  store.plugin_data_key_remove('activity-collector'); self.assertIsNone(store.plugin_data_read(newer))
  for bad in ('','apd_short','aid_'+'y'*43,'apd_'+'y'*43,None,123): self.assertIsNone(store.plugin_data_read(bad))
  again=store.plugin_data_key_new('activity-collector')['key']; store.plugin_remove('activity-collector')
  self.assertIsNone(store.plugin_data_read(again))
  with self.assertRaises(ValueError): store.plugin_data_key_new('release-helper-missing')
 def test_settings_and_keys_only_for_collectors(self):
  store.plugin_install(manifest=SAMPLE)
  with self.assertRaisesRegex(ValueError,'collects no data'): store.plugin_data_key_new('release-helper')
  with self.assertRaisesRegex(ValueError,'collects no data'): store.plugin_settings_set('release-helper',data_projects='all')
  store.plugin_install(manifest=COLLECTOR)
  for bad in ('some',[123],['no-such-project']):
   with self.assertRaises(ValueError): store.plugin_settings_set('activity-collector',data_projects=bad)
 def test_preview_shows_what_it_would_read_before_approval(self):
  store.plugin_install(manifest=COLLECTOR); store.plugin_settings_set('activity-collector',data_projects=[self.p])
  store.agent_status_report(self.a,'claude','working',session='pv',project_id=self.p,task='Look first')
  got=store.plugin_data_preview('activity-collector')
  self.assertEqual(got['approved'],[]); self.assertEqual([a['session'] for a in got['agents']],['pv'])
  self.assertEqual(store.plugin_data_preview('activity-collector',kinds=['agents'])['kinds'],['agents'])

class PluginDataServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self): single(); clean(); self.addCleanup(clean)
 def rpc(self,op,**a): return self.http.post('/api/rpc',json={'op':op,'args':a},headers=self.web)
 def test_only_the_plugins_read_key_opens_it_and_it_opens_nothing_else(self):
  from hubweb import operations, portal_login
  for op in ('plugin_data_key_new','plugin_data_key_remove','plugin_data_preview'): self.assertIn(op,operations.ADMIN)
  self.assertIn('plugin_data_key_new',portal_login.STEPUP)
  self.assertEqual(self.rpc('plugin_install',manifest=COLLECTOR).status_code,200)
  self.assertEqual(self.rpc('plugin_turn_on',id='activity-collector',approve=READS).status_code,200)
  r=self.rpc('plugin_data_key_new',id='activity-collector'); self.assertEqual(r.status_code,200,r.text); key=r.json()['key']
  self.assertNotIn(key,self.rpc('audit_list').text)
  auth={'Authorization':'Bearer '+key}
  made=store.tokens_create('Plugin data server '+tag())
  for headers in ({},self.web,{'Authorization':'Bearer '+made['token']},{'Authorization':'Bearer apd_'+'y'*43},{'Authorization':'Basic '+key}):
   with self.subTest(headers=headers):
    r=self.http.get('/api/plugin-data',headers=headers); self.assertEqual(r.status_code,401); self.assertEqual(r.headers['cache-control'],'no-store')
  for path in ('/api/plugin-data','/remote/plugin-data'):
   r=self.http.get(path+'?kinds=agents,board&since=0&limit=5',headers=auth); self.assertEqual(r.status_code,200,r.text)
   self.assertEqual(r.headers['cache-control'],'no-store'); self.assertEqual(sorted(k for k in r.json() if k in pl.PL_READS),['agents','board'])
  self.assertEqual(self.http.get('/api/plugin-data?kinds=files',headers=auth).status_code,400)
  self.assertIn(self.http.post('/api/plugin-data',headers=auth).status_code,(404,405))
  for path in ('/api/rpc','/mcp','/'):   # the key opens nothing else
   r=self.http.post(path,json={'op':'plugins_list','args':{}},headers=dict(auth,**{'X-AI-Request':'1','Origin':'https://hub.test'}))
   self.assertIn(r.status_code,(401,403),path)
  self.rpc('plugin_turn_off',id='activity-collector')
  r=self.http.get('/api/plugin-data',headers=auth); self.assertEqual(r.status_code,403); self.assertIn('is off',r.json()['error'])

class PluginDataRoleTests(AdminBase):
 def setUp(self): super().setUp(); clean(); self.addCleanup(clean)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_owners_make_keys_security_removes_them_auditors_only_see_the_row(self):
  sec,_=self.make_admin('pds-'+self.t,'security'); aud,_=self.make_admin('pda-'+self.t,'auditor'); own,_=self.make_admin('pdo-'+self.t,'owner')
  self.ok(self.me(own,'plugin_install',manifest=COLLECTOR)); self.ok(self.me(own,'plugin_turn_on',id='activity-collector',approve=READS))
  key=self.ok(self.me(own,'plugin_data_key_new',id='activity-collector'))['key']
  self.ok(self.me(own,'plugin_data_preview',id='activity-collector'))
  for tok in (sec,aud):
   self.assertNotEqual(self.me(tok,'plugin_data_key_new',id='activity-collector').status_code,200)
   self.assertNotEqual(self.me(tok,'plugin_data_preview',id='activity-collector').status_code,200)
   row=next(p for p in self.ok(self.me(tok,'plugins_list'))['plugins'] if p['id']=='activity-collector')
   self.assertIsNotNone(row['collect']['key']); self.assertNotIn(key,json.dumps(row))
  self.assertNotEqual(self.me(aud,'plugin_data_key_remove',id='activity-collector').status_code,200)
  self.assertIsNotNone(store.plugin_data_read(key))
  self.ok(self.me(sec,'plugin_data_key_remove',id='activity-collector'))
  self.assertIsNone(store.plugin_data_read(key))

class PluginDataSampleTests(unittest.TestCase):
 def test_the_sample_collector_writes_what_it_reads(self):
  spec=importlib.util.spec_from_file_location('sample_collect',ROOT/'docs'/'plugin-example'/'collector'/'collect.py'); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
  got=dict(now=5.0,agents=[{'agent':'claude'}],board=[{'id':'bt_1'}],responses=dict(tasks=[{'id':'bt_1','result':'ok'}],agents=[]),
   needs_you=dict(tasks=[],agents=[],approvals=[{'kind':'deploy'}]),handoffs=dict(projects=[],quick=[{'id':'q1'}]))
  with tempfile.TemporaryDirectory() as d:
   out=Path(d); self.assertEqual(mod.keep(out,got),5)
   self.assertEqual(json.loads((out/'board.jsonl').read_text())['id'],'bt_1')
   self.assertEqual(json.loads((out/'handoffs.jsonl').read_text())['of'],'quick')
   self.assertEqual(sorted(p.name for p in out.iterdir()),['agents.jsonl','board.jsonl','handoffs.jsonl','needs_you.jsonl','responses.jsonl'])
