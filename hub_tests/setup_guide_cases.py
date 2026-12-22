"""The setup guide (hub 1.94.0, hubweb/setup_guide.py, static/setup-guide.html): offered on a fresh hub only, reading it changes nothing, each
choice calls a real portal operation, the team steps appear only on a multi-user hub, and only owners use it."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import re
from hubstore import admins as adm
from hubweb import login_creds as lc, operations, portal_login, setup_guide as sg
__all__=['SetupGuideTests']
WEB={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
SINGLE=['mode','name','signin','access','board','updates','safety','git','kit','copy']
TEAM=['people','admins','sharing','teamwork','records']

class SetupGuideTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
 def setUp(self):
  with store.connect() as c:   # the tests share one database: every setting a choice here changes goes back exactly as it was
   c.execute("DELETE FROM meta WHERE key='setup_guide'")
   saved=(c.execute('SELECT key,value FROM meta').fetchall(),c.execute('SELECT subject,kind,mode,since FROM approval_rules').fetchall())
  self.addCleanup(self._back,*saved)
  store.access_settings_set(dict(sg.OPEN)); store.board_settings_set(running=True,ask_first=False); store.updates_settings_set(install='ask')
 def _back(self,meta,rules):
  if store.teamwork_settings()['mode']!='single': store.hub_mode_set('single',confirm=True)
  with store.connect() as c:
   c.execute('DELETE FROM meta'); c.executemany('INSERT INTO meta(key,value) VALUES(?,?)',[tuple(r) for r in meta])
   c.execute('DELETE FROM approval_rules'); c.executemany('INSERT INTO approval_rules(subject,kind,mode,since) VALUES(?,?,?,?)',[tuple(r) for r in rules])
 def rpc(self,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=WEB)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def snapshot(self):
  return dict(access=store.access_settings(),board=store.board_settings(),updates=store.updates_status()['settings'],teamwork=store.teamwork_settings(),
              identity=store.hub_identity()['name'],approvals=store.approvals_settings()['content'],methods=lc.methods(),portal=portal_login.required())

 def test_only_a_hub_that_is_not_in_use_is_offered_the_guide(self):
  c=sqlite3.connect(':memory:')
  for t in ('CREATE TABLE tokens(id TEXT)','CREATE TABLE users(id TEXT)','CREATE TABLE projects(id TEXT)'): c.execute(t)
  self.assertFalse(sg._in_use(c))
  c.execute("INSERT INTO projects VALUES('builtin-ai-hub-agent-kit')"); self.assertFalse(sg._in_use(c))   # the built-in projects every hub gets do not count
  c.execute("INSERT INTO projects VALUES('notes-1a2b3c')"); self.assertTrue(sg._in_use(c))
  c.execute('DELETE FROM projects'); c.execute("INSERT INTO tokens VALUES('k')"); self.assertTrue(sg._in_use(c))
  c.execute('DELETE FROM tokens'); c.execute("INSERT INTO users VALUES('u')"); self.assertTrue(sg._in_use(c))
  c.close()
 def test_the_first_start_decides_once(self):
  with unittest.mock.patch.object(sg,'_in_use',return_value=False): self.assertEqual(sg.start(),'open')
  with unittest.mock.patch.object(sg,'_in_use',return_value=True): self.assertEqual(sg.start(),'open')   # a key made later does not take the offer back
  self.assertTrue(self.ok(self.rpc('setup_guide_offered'))['offered'])
  with store.connect() as c: c.execute("DELETE FROM meta WHERE key='setup_guide'")
  self.assertEqual(sg.start(),'existing')   # this test hub has keys and projects: a hub already in use is never pushed into the guide
  self.assertFalse(self.ok(self.rpc('setup_guide_offered'))['offered'])
  d=self.ok(self.rpc('setup_guide')); self.assertEqual(d['state'],'existing'); self.assertEqual(len(d['steps']),d['total'])   # still opens by hand

 def test_reading_the_guide_changes_no_setting(self):
  before=self.snapshot()
  d=self.ok(self.rpc('setup_guide'))
  self.assertEqual(self.snapshot(),before)
  self.assertEqual(d['mode'],'single'); self.assertEqual([s['id'] for s in d['steps']],SINGLE); self.assertEqual(d['looked'],0)
  for s in d['steps']:
   self.assertTrue(s['title'] and s['why'],s['id']); self.assertFalse(s['team'])
   self.assertLessEqual(sum(c['current'] for c in s['choices']),1,s['id'])
   for c in s['choices']:
    for call in c['apply']: self.assertIn(call['op'],operations.ADMIN,call)
   for _,href in s['links']: self.assertRegex(href,r'^(\.\./(#[\w/-]*)?|[\w-]+\.html(#[\w-]*)?)$')
  steps={s['id']:s for s in d['steps']}
  self.assertEqual([c['id'] for c in steps['access']['choices'] if c['current']],['open'])   # as installed
  self.assertEqual([c['id'] for c in steps['board']['choices'] if c['current']],['background'])
  self.assertEqual([c['id'] for c in steps['updates']['choices'] if c['current']],['ask'])
  self.assertEqual(steps['name']['field']['op'],'hub_identity_set')
  self.assertIn('../#settings/account/signin/sso',[h for _,h in steps['signin']['links']])   # one person may link their own provider for their one account
  text=json.dumps(d)
  for word in ('php'+'wizard','eg-'+'server','funny'+'pc','crin'+'geus','sch'+'ewl'): self.assertNotIn(word,text.lower())   # spelled in pieces: the release check refuses these words in shipped files

 def test_each_choice_runs_the_settings_own_operation(self):
  steps={s['id']:s for s in self.ok(self.rpc('setup_guide'))['steps']}
  careful=[c for c in steps['access']['choices'] if c['id']=='careful'][0]
  for call in careful['apply']: self.ok(self.rpc(call['op'],**call['args']))
  self.assertEqual({k:store.access_settings()[k] for k in sg.CAREFUL},sg.CAREFUL)
  ask=[c for c in steps['board']['choices'] if c['id']=='ask'][0]
  for call in ask['apply']: self.ok(self.rpc(call['op'],**call['args']))
  self.assertTrue(store.board_settings()['ask_first'])
  self.ok(self.rpc('setup_guide_mark',step='access',mark='changed'))
  steps={s['id']:s for s in self.ok(self.rpc('setup_guide'))['steps']}
  self.assertEqual([c['id'] for c in steps['access']['choices'] if c['current']],['careful']); self.assertEqual(steps['access']['mark'],'changed')
  self.assertEqual([c['id'] for c in steps['board']['choices'] if c['current']],['ask'])
  store.access_settings_set({'new_keys':'read'})   # a mix of its own: neither set is current, and the step says so
  steps={s['id']:s for s in self.ok(self.rpc('setup_guide'))['steps']}
  self.assertFalse(any(c['current'] for c in steps['access']['choices'])); self.assertTrue(steps['access']['notes'])

 def test_a_team_hub_gets_the_team_steps(self):
  store.hub_mode_set('multi')
  d=self.ok(self.rpc('setup_guide')); ids=[s['id'] for s in d['steps']]
  self.assertEqual(d['mode'],'multi'); self.assertTrue(set(TEAM)<=set(ids)); self.assertTrue(set(SINGLE)<=set(ids))
  steps={s['id']:s for s in d['steps']}
  for t in TEAM: self.assertTrue(steps[t]['team'],t)
  self.assertNotIn('auto',[c['id'] for c in steps['updates']['choices']])   # a team hub never installs by itself
  self.assertEqual({c['id'] for c in steps['sharing']['choices']},{'off','others','all'})
  store.teamwork_settings_set({'locks':'warn'})   # a single-user choice that carried over
  steps={s['id']:s for s in self.ok(self.rpc('setup_guide'))['steps']}; team=steps['teamwork']['choices'][0]
  self.assertFalse(team['current']); self.assertIn('locks warn',' '.join(steps['teamwork']['notes']))
  for call in team['apply']: self.ok(self.rpc(call['op'],**call['args']))
  self.assertEqual(store.teamwork_settings()['settings']['locks'],'enforce')
  others=[c for c in steps['sharing']['choices'] if c['id']=='others'][0]
  for call in others['apply']: self.ok(self.rpc(call['op'],**call['args']))
  self.assertEqual((store.approvals_settings()['content']['skills'],store.approvals_settings()['content']['memories']),('others','others'))
  for kind in ('skills','memories'): store.approval_rule_set(kind,'off')
  store.hub_mode_set('single',confirm=True)
  self.assertEqual([s['id'] for s in self.ok(self.rpc('setup_guide'))['steps']],SINGLE)

 def test_marks_and_finishing(self):
  with unittest.mock.patch.object(sg,'_in_use',return_value=False): sg.start()
  self.assertGreaterEqual(self.rpc('setup_guide_mark',step='nonsense',mark='kept').status_code,400)
  self.assertGreaterEqual(self.rpc('setup_guide_mark',step='access',mark='maybe').status_code,400)
  self.assertGreaterEqual(self.rpc('setup_guide_mark',step='people',mark='kept').status_code,400)   # a team step on a one-person hub
  d=self.ok(self.rpc('setup_guide_mark',step='board',mark='kept')); self.assertEqual(d['looked'],1)
  d=self.ok(self.rpc('setup_guide_mark',step='git',mark='skipped')); self.assertEqual({s['id']:s['mark'] for s in d['steps'] if s['mark']},{'board':'kept','git':'skipped'})
  d=self.ok(self.rpc('setup_guide_mark',step='git',mark='')); self.assertEqual(d['looked'],1)
  self.assertEqual(self.ok(self.rpc('setup_guide_finish',state='done'))['state'],'done'); self.assertFalse(sg.offered())
  self.assertEqual(self.ok(self.rpc('setup_guide_finish',state='open'))['state'],'open'); self.assertTrue(sg.offered())
  self.assertEqual(self.ok(self.rpc('setup_guide'))['looked'],1)   # answers are kept
  self.assertGreaterEqual(self.rpc('setup_guide_finish',state='gone').status_code,400)

 def test_only_owners_and_only_the_portal(self):
  ops=('setup_guide','setup_guide_mark','setup_guide_finish','setup_guide_offered')
  for op in ops:
   self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE)
   for role in ('security','people','auditor'): self.assertFalse(adm.admin_may(role,op),(role,op))
   self.assertTrue(adm.admin_may('owner',op))
  self.assertIn('setup_guide',operations.UNAUDITED); self.assertNotIn('setup_guide_mark',operations.UNAUDITED)
  key=store.tokens_create('guide '+tag())['token']
  r=self.http.post('/api/rpc',json={'op':'setup_guide','args':{}},headers={'Authorization':'Bearer '+key,'X-AI-Request':'1'})
  self.assertIn(r.status_code,(400,403))

 def test_the_page_and_its_links(self):
  r=self.http.get('/static/setup-guide.html',headers=WEB); self.assertEqual(r.status_code,200)
  page=(ROOT/'static/setup-guide.html').read_text(encoding='utf-8')
  self.assertNotRegex(page,r'<script>|<script [^>]*>[^<]'); self.assertNotIn(' style=',page); self.assertNotIn('onclick=',page)
  head=page.split('</head>',1)[0]
  self.assertEqual(sorted(re.findall(r'<link rel="(?:icon|apple-touch-icon)" href="([^"]+)"',head)),['../oauth/assets/apple-touch-icon.png','../oauth/assets/favicon-32.png','../oauth/assets/favicon.svg'])
  js=(ROOT/'static/setup-guide.js').read_text(encoding='utf-8'); self.assertNotIn('innerHTML',js)
  for op in ("api('setup_guide')","api('setup_guide_mark'","api('setup_guide_finish'"): self.assertIn(op,js)
  nudge=(ROOT/'static/js/setup-guide-nudge.js').read_text(encoding='utf-8'); self.assertNotIn('innerHTML',nudge); self.assertIn("api('setup_guide_offered')",nudge)
  self.assertIn('<script src="static/js/setup-guide-nudge.js" defer></script>',(ROOT/'static/index.html').read_text(encoding='utf-8'))
  self.assertIn("'static/setup-guide.html'",(ROOT/'static/js/settings-page.js').read_text(encoding='utf-8'))
  build=(ROOT/'release/build_package.py')
  if build.is_file():
   text=build.read_text(encoding='utf-8')
   for f in ('static/setup-guide.html','static/setup-guide.css','static/setup-guide.js','docs/setup-guide.md'): self.assertIn(f"'{f}'",text)
  self.assertTrue((ROOT/'docs/setup-guide.md').is_file())
