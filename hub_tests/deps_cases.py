"""The dependency tracker (hub 1.90.0, hubstore/deps.py, docs/dependencies.md): a project's dependencies typed in, read from its own manifests
or found by an agent on the board; checked after a save (once the project is quiet) or on a schedule for newer versions and known security
issues, against fake registries and a fake OSV (nothing leaves the test); alerts once per new issue; muting; the hub's alert; the portal
panel and the operations wiring."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, os, time
import store
from hubstore import dep_remote, deps
from hubweb import operations
__all__=['DepVersionTests','DepListTests','DepCheckTests','DepWhenTests','DepScanTests','DepPortalTests']

ADVISORY={'id':'GHSA-test-0001','summary':'Session cookie sent to the wrong host','aliases':['CVE-2018-18074'],'database_specific':{'severity':'MODERATE'},
 'affected':[{'package':{'ecosystem':'PyPI','name':'requests'},'ranges':[{'type':'ECOSYSTEM','events':[{'introduced':'0'},{'fixed':'2.20.0'}]}]}]}
LATEST={'https://pypi.org/pypi/requests/json':{'info':{'version':'2.32.3'}},'https://pypi.org/pypi/flask/json':{'info':{'version':'3.0.3'}},
 'https://registry.npmjs.org/react/latest':{'version':'18.3.1'},'https://registry.npmjs.org/@types%2Fnode/latest':{'version':'22.1.0'},
 'https://crates.io/api/v1/crates/serde':{'crate':{'max_stable_version':'1.0.210','newest_version':'1.0.211-rc.1'}},
 'https://proxy.golang.org/github.com/!burnt!sushi/toml/@latest':{'Version':'v1.4.0'}}

class FakeRegistries:
 """Stands in for dep_remote._dep_http: the registries and OSV answer from the tables above, and every request is recorded."""
 def __init__(self): self.calls=[]; self.vulnerable={('requests','2.19.0')}
 def __call__(self,method,url,body=None,headers=None):
  self.calls.append((method,url))
  if url=='https://api.osv.dev/v1/querybatch':
   q=json.loads(body)['queries']
   return 200,json.dumps({'results':[{'vulns':[{'id':ADVISORY['id']}]} if (x['package']['name'],x['version']) in self.vulnerable else {} for x in q]}).encode()
  if url=='https://api.osv.dev/v1/vulns/'+ADVISORY['id']: return 200,json.dumps(ADVISORY).encode()
  if url in LATEST: return 200,json.dumps(LATEST[url]).encode()
  return 404,b'{}'

class Base(unittest.TestCase):
 def setUp(self):
  self.fake=FakeRegistries(); self._http=dep_remote._dep_http; dep_remote._dep_http=self.fake
  self.sent=[]; self._notify=deps.notify_event; deps.notify_event=lambda event,title,body='',**kw: self.sent.append((event,title,body))
  with store.connect() as c: c.execute('DELETE FROM dep_cache')
  self.p=store.create_project('Deps '+tag())['id']
 def tearDown(self):
  dep_remote._dep_http=self._http; deps.notify_event=self._notify
  os.environ.pop('AI_DEP_LOOKUPS',None)
 def entry(self,name):
  return next(e for e in store.deps_get(self.p)['entries'] if e['name']==name)

class DepVersionTests(unittest.TestCase):
 def test_versions(self):
  self.assertEqual(dep_remote.dep_pinned('==2.19.0'),'2.19.0'); self.assertEqual(dep_remote.dep_pinned('^18.2.0'),'18.2.0')
  self.assertEqual(dep_remote.dep_pinned('>=1.4,<2'),'1.4'); self.assertEqual(dep_remote.dep_pinned('v1.3.0'),'1.3.0')
  for none in ('','*','latest','git+https://example.com/x.git','file:../x','workspace:*'): self.assertEqual(dep_remote.dep_pinned(none),'',none)
  self.assertEqual(dep_remote.dep_update_kind('2.19.0','2.32.3'),'minor'); self.assertEqual(dep_remote.dep_update_kind('1.0.0','2.0.0'),'major')
  self.assertEqual(dep_remote.dep_update_kind('1.0.0','1.0.1'),'patch'); self.assertEqual(dep_remote.dep_update_kind('2.0.0','2.0.0'),'')
  self.assertEqual(dep_remote.dep_update_kind('2.0.0','1.9.9'),''); self.assertEqual(dep_remote.dep_update_kind('1.9','1.10'),'minor')   # numbers, not text
  self.assertTrue(dep_remote.dep_newer('1.0.0rc1','1.0.0')); self.assertEqual(dep_remote._dep_best(['1.0.0','1.1.0-beta.1','0.9.0']),'1.0.0')
 def test_ecosystem_names(self):
  for said,want in (('Python','pypi'),('PyPI','pypi'),('node','npm'),('Rust','cargo'),('golang','go'),('docker','other'),('','other')):
   self.assertEqual(dep_remote.dep_ecosystem(said),want,said)
 def test_the_scan_answer(self):
  answer=('I read the manifests.\n\n**BEGIN DEPENDENCIES**\n- pypi | Flask | 2.0.1 | requirements.txt\nnpm | react | ^18.2.0 | web/package.json\n'
   'ecosystem | name | version | file\nother | postgres (Docker image) | 16 | compose.yml\npypi | flask | 2.0.1 | requirements.txt\n**END DEPENDENCIES**')
  got=deps.dep_parse_block(answer)
  self.assertEqual(got,[('pypi','flask','2.0.1','requirements.txt',''),('npm','react','^18.2.0','web/package.json',''),('other','postgres (Docker image)','16','compose.yml','')])
  self.assertIsNone(deps.dep_parse_block('No block here'))
 def test_the_hub_reads_the_usual_manifests(self):
  p=store.create_project('Deps files '+tag())['id']
  save(p,{'requirements.txt':'# pinned\nrequests==2.19.0\nflask>=2.0 ; python_version>"3.8"\n-r other.txt\ngit+https://example.com/x.git\n',
   'web/package.json':json.dumps({'dependencies':{'react':'^18.2.0'},'devDependencies':{'@types/node':'~20.1.0'}}),
   'pyproject.toml':'[project]\nname="x"\ndependencies=["httpx[http2]>=0.27"]\n[tool.poetry.dependencies]\npython="^3.11"\nrich="13.7.1"\n',
   'Cargo.toml':'[dependencies]\nserde = { version = "1.0.190", features = ["derive"] }\nlocal = { path = "../local" }\n',
   'go.mod':'module x\n\nrequire (\n\tgithub.com/BurntSushi/toml v1.3.2\n\tgolang.org/x/text v0.14.0 // indirect\n)\n',
   'build/left-pad/package.json':json.dumps({'dependencies':{'nope':'1.0.0'}})})
  r=store.deps_read_files(p); names={(e['ecosystem'],e['name'],e['version'],e['path']) for e in r['entries']}
  self.assertEqual(r['read']['added'],len(names))
  for want in (('pypi','requests','==2.19.0','requirements.txt'),('pypi','flask','>=2.0','requirements.txt'),('npm','react','^18.2.0','web/package.json'),
   ('npm','@types/node','~20.1.0','web/package.json'),('pypi','httpx','>=0.27','pyproject.toml'),('pypi','rich','13.7.1','pyproject.toml'),
   ('cargo','serde','1.0.190','Cargo.toml'),('go','github.com/BurntSushi/toml','v1.3.2','go.mod'),('go','golang.org/x/text','v0.14.0','go.mod')):
   self.assertIn(want,names)
  self.assertFalse([n for n in names if n[1] in ('nope','local','python')])
  self.assertTrue(all(e['source']=='file' for e in r['entries']))
  save(p,{'requirements.txt':'requests==2.32.3\n'})   # a version bump and a dependency dropped
  r=store.deps_read_files(p); self.assertEqual(r['read'],dict(added=0,changed=1,removed=1))
  self.assertEqual({(e['name'],e['version']) for e in r['entries'] if e['path']=='requirements.txt'},{('requests','==2.32.3')})

class DepListTests(Base):
 def test_hand_entries(self):
  g=store.deps_entry_set(self.p,{'ecosystem':'Python','name':'Requests','version':'2.19.0','path':'requirements.txt','note':'pinned for the old server'})
  e=g['entries'][0]; self.assertEqual((e['ecosystem'],e['name'],e['source'],e['note']),('pypi','requests','hand','pinned for the old server'))
  for bad in ({'name':''},{'name':'x','path':'../etc/passwd'},{'name':['x']}):
   with self.assertRaises(ValueError): store.deps_entry_set(self.p,bad)
  store.deps_entry_set(self.p,{'id':e['id'],'version':'2.20.0'}); self.assertEqual(self.entry('requests')['version'],'2.20.0')
  save(self.p,{'requirements.txt':'requests==2.32.3\n'})
  store.deps_read_files(self.p); self.assertEqual(self.entry('requests')['version'],'2.20.0')   # a typed entry wins over the file
  store.deps_entry_remove(self.p,e['id']); self.assertEqual(store.deps_get(self.p)['entries'],[])
  with self.assertRaises(ValueError): store.deps_entry_remove(self.p,e['id'])
 def test_settings(self):
  g=store.deps_get(self.p); self.assertFalse(g['on']); self.assertEqual(g['settings']['check'],'save')
  for bad in ({'check':'often'},{'alert':'loud'},{'quiet':-1},{'schedule':'every 15m','check':'schedule'},{'check':'schedule','schedule':''},{'colour':'red'},{'on':'yes'}):
   with self.assertRaises(ValueError,msg=str(bad)): store.deps_set(self.p,bad)
  g=store.deps_set(self.p,{'check':'both','schedule':'Daily at 6:30','tz':'UTC','alert':'all','quiet':0})
  self.assertEqual(g['settings']['schedule'],'daily 06:30'); self.assertIn('06:30',g['schedule_words']); self.assertIsNone(g['next_check'])   # still off

class DepCheckTests(Base):
 def test_a_check_finds_newer_versions_and_known_issues(self):
  for name,ver in (('requests','2.19.0'),('flask','3.0.3'),('left-pad-unknown','1.0.0')): store.deps_entry_set(self.p,{'ecosystem':'pypi','name':name,'version':ver})
  store.deps_entry_set(self.p,{'ecosystem':'other','name':'postgres','version':'16'})
  store.deps_entry_set(self.p,{'ecosystem':'npm','name':'react','version':''})
  r=store.dep_check(self.p,'web')
  self.assertEqual((r['total'],r['outdated'],r['vulnerable'],r['issues']),(5,1,1,1))
  e=self.entry('requests'); self.assertEqual((e['latest'],e['update'],e['open_issues']),('2.32.3','minor',1))
  v=e['vulns'][0]; self.assertEqual((v['id'],v['severity'],v['fixed']),('GHSA-test-0001','moderate','2.20.0')); self.assertIn('CVE-2018-18074',v['aliases'])
  self.assertTrue(v['link'].startswith('https://osv.dev/vulnerability/'))
  self.assertIsNone(self.entry('flask')['update']); self.assertIn('Not found',self.entry('left-pad-unknown')['error'])
  self.assertIn('Listed only',self.entry('postgres')['error']); self.assertIn('No version given',self.entry('react')['error'])
  self.assertFalse([u for _,u in self.fake.calls if 'postgres' in u])   # "other" is never looked up
  self.assertEqual(len(self.sent),1); self.assertEqual(self.sent[0][0],'dependencies'); self.assertIn('requests 2.19.0: GHSA-test-0001 (moderate), fixed in 2.20.0',self.sent[0][2])
  n=len(self.fake.calls); store.dep_check(self.p,'web')
  self.assertEqual(len(self.sent),1)   # told once per issue
  self.assertEqual(len(self.fake.calls),n)   # answers are kept for a while
  g=store.deps_get(self.p); self.assertEqual(g['counts'],dict(total=5,outdated=1,vulnerable=1,issues=1)); self.assertEqual(len(g['checks']),2)
 def test_muting_and_the_hub_alert(self):
  e=store.deps_entry_set(self.p,{'ecosystem':'pypi','name':'requests','version':'==2.19.0'})['entries'][0]
  store.deps_set(self.p,{'on':True,'check':'manual'}); store.dep_check(self.p,'web')
  name=store.get_project(self.p,history=False)['name']
  self.assertTrue([a for a in store.alerts() if a['id']=='deps-issues' and name in a['text']])
  self.assertEqual(store.project_deps_get('web',self.p)['dependencies'][0]['issues'][0]['id'],'GHSA-test-0001')
  g=store.deps_mute(self.p,e['id'],'GHSA-test-0001')
  self.assertEqual(g['counts']['issues'],0); self.assertTrue(g['entries'][0]['vulns'][0]['muted'])
  self.assertFalse([a for a in store.alerts() if a['id']=='deps-issues' and name in a['text']])
  self.assertEqual(store.project_deps_get('web',self.p)['dependencies'][0]['issues'],[])
  self.assertEqual(store.deps_mute(self.p,e['id'],'GHSA-test-0001',False)['counts']['issues'],1)
  store.deps_set(self.p,{'alert':'off'}); self.assertFalse([a for a in store.alerts() if a['id']=='deps-issues' and name in a['text']])
 def test_all_also_tells_of_newer_versions(self):
  store.deps_entry_set(self.p,{'ecosystem':'cargo','name':'serde','version':'1.0.190'})
  store.deps_entry_set(self.p,{'ecosystem':'go','name':'github.com/BurntSushi/toml','version':'v1.3.2'})
  store.deps_set(self.p,{'alert':'all','check':'manual'}); store.dep_check(self.p,'web')
  self.assertEqual(self.entry('serde')['latest'],'1.0.210')   # a stable version, not the release candidate
  self.assertEqual(self.entry('github.com/BurntSushi/toml')['update'],'minor')
  self.assertEqual(len(self.sent),1); self.assertIn('Newer versions',self.sent[0][1]); self.assertIn('serde 1.0.190 -> 1.0.210 (patch)',self.sent[0][2])
  store.dep_check(self.p,'web'); self.assertEqual(len(self.sent),1)
 def test_lookups_can_be_off_hub_wide(self):
  os.environ['AI_DEP_LOOKUPS']='0'
  store.deps_entry_set(self.p,{'ecosystem':'pypi','name':'requests','version':'2.19.0'})
  r=store.dep_check(self.p,'web'); self.assertIn('turned off',r['summary']); self.assertEqual(self.fake.calls,[])
  self.assertFalse(store.deps_get(self.p)['lookups'])
 def test_nothing_leaves_the_hub_while_it_is_off(self):
  save(self.p,{'requirements.txt':'requests==2.19.0\n'})
  store.deps_tick(time.time()+3600); self.assertEqual(self.fake.calls,[]); self.assertEqual(store.deps_get(self.p)['checks'],[])

class DepWhenTests(Base):
 def test_after_a_save_once_the_project_is_quiet(self):
  save(self.p,{'requirements.txt':'requests==2.19.0\n'})
  g=store.deps_set(self.p,{'on':True,'quiet':5}); self.assertTrue(g['queued'])
  now=time.time(); store.deps_tick(now)   # turning it on checks at once
  g=store.deps_get(self.p); self.assertEqual(len(g['checks']),1); self.assertEqual(g['checks'][0]['why'],'on'); self.assertEqual(g['counts']['issues'],1)
  save(self.p,{'requirements.txt':'requests==2.32.3\n'},'part 1 of 2'); save(self.p,{'notes.md':'x'},'part 2 of 2')
  store.deps_tick(now+60); self.assertEqual(len(store.deps_get(self.p)['checks']),1)   # still within the quiet minutes
  store.deps_tick(now+6*60); g=store.deps_get(self.p)
  self.assertEqual(len(g['checks']),2); self.assertEqual(g['checks'][0]['why'],'save'); self.assertEqual(g['checked_revision'],store.get_project(self.p,history=False)['revision'])
  self.assertEqual(g['counts']['issues'],0); self.assertEqual(self.entry('requests')['version'],'==2.32.3')   # the file was read again
  store.deps_tick(now+20*60); self.assertEqual(len(store.deps_get(self.p)['checks']),2)   # nothing new saved
 def test_on_a_schedule(self):
  store.deps_entry_set(self.p,{'ecosystem':'pypi','name':'flask','version':'3.0.3'})
  store.deps_set(self.p,{'on':True,'check':'schedule','schedule':'every 2h'})
  now=time.time(); store.deps_tick(now)   # the first check when it is turned on
  g=store.deps_get(self.p); self.assertEqual(len(g['checks']),1); self.assertTrue(now+2*3600-120<=g['next_check']<=now+2*3600+120)
  save(self.p,{'a.txt':'x'}); store.deps_tick(now+30*60); self.assertEqual(len(store.deps_get(self.p)['checks']),1)   # a save does not check on this setting
  store.deps_tick(now+2*3600+60); g=store.deps_get(self.p); self.assertEqual(len(g['checks']),2); self.assertEqual(g['checks'][0]['why'],'schedule')
 def test_check_now(self):
  store.deps_entry_set(self.p,{'ecosystem':'pypi','name':'flask','version':'3.0.3'})
  self.assertTrue(store.deps_check_now(self.p)['queued']); store.deps_tick()
  g=store.deps_get(self.p); self.assertFalse(g['queued']); self.assertEqual(g['checks'][0]['why'],'web')

class DepScanTests(Base):
 def scans(self):
  with store.connect() as c: return [dict(r) for r in c.execute("SELECT * FROM board_tasks WHERE project=? AND created_by='dependency-scan' ORDER BY created",(self.p,))]
 def finish(self,task_id,answer):
  with store.connect() as c: c.execute('UPDATE board_tasks SET result=? WHERE id=?',(answer,task_id))
  store.board_task_set(task_id,status='done')
 def test_an_agent_finds_them_on_the_board(self):
  store.deps_entry_set(self.p,{'ecosystem':'pypi','name':'requests','version':'2.19.0','path':'requirements.txt','note':'mine'})
  g=store.deps_find(self.p); self.assertEqual(g['find']['state'],'on_board')
  t=self.scans(); self.assertEqual(len(t),1); self.assertIn('BEGIN DEPENDENCIES',t[0]['detail']); self.assertEqual(t[0]['kind'],'task')
  with self.assertRaises(ValueError): store.deps_find(self.p)   # one scan at a time
  self.finish(t[0]['id'],'Read the files.\nBEGIN DEPENDENCIES\npypi | requests | 2.25.0 | requirements.txt\npypi | flask | 3.0.3 | requirements.txt\n'
   'other | postgres (Docker image) | 16 | compose.yml\nEND DEPENDENCIES')
  store.deps_tick()
  g=store.deps_get(self.p); self.assertEqual(g['find']['state'],'done'); self.assertIn('Found 2',g['find']['why'])
  got={e['name']:(e['version'],e['source']) for e in g['entries']}
  self.assertEqual(got,{'requests':('2.19.0','hand'),'flask':('3.0.3','agent'),'postgres (Docker image)':('16','agent')})
  self.assertEqual(g['checks'],[])   # the tracker is off: the list is kept, nothing is looked up
  store.deps_find(self.p); t=self.scans()[-1]
  self.finish(t['id'],'BEGIN DEPENDENCIES\nnpm | react | 18.3.1 | package.json\nEND DEPENDENCIES')
  store.deps_tick(); got={e['name'] for e in store.deps_get(self.p)['entries']}
  self.assertEqual(got,{'requests','react'})   # a new scan replaces what the last one found; typed entries stay
 def test_a_scan_with_no_list_changes_nothing(self):
  store.deps_set(self.p,{'on':True,'check':'manual'}); store.deps_tick()
  store.deps_find(self.p); t=self.scans()[-1]
  self.finish(t['id'],'I could not find any manifests.')
  store.deps_tick(); g=store.deps_get(self.p); self.assertEqual(g['find']['state'],'failed'); self.assertEqual(g['entries'],[])
 def test_a_finished_scan_is_checked_when_it_is_on(self):
  store.deps_set(self.p,{'on':True,'check':'manual'}); store.deps_tick()
  store.deps_find(self.p); t=self.scans()[-1]
  self.finish(t['id'],'BEGIN DEPENDENCIES\npypi | requests | 2.19.0 | requirements.txt\nEND DEPENDENCIES')
  store.deps_tick(); g=store.deps_get(self.p); self.assertEqual(g['checks'][0]['why'],'scan'); self.assertEqual(g['counts']['issues'],1)
 def test_a_cancelled_scan(self):
  store.deps_find(self.p); t=self.scans()[-1]
  store.board_task_set(t['id'],status='cancelled'); store.deps_tick()
  self.assertEqual(store.deps_get(self.p)['find']['state'],'cancelled'); store.deps_find(self.p)   # and another can go on the board

class DepPortalTests(unittest.TestCase):
 def test_the_panel_and_the_operations_are_wired(self):
  root=os.path.dirname(store.__file__); html=open(os.path.join(root,'static','index.html')).read()
  self.assertIn('id="deps-panel"',html); self.assertIn('<div id="deps"></div>',html)
  self.assertLess(html.index('static/js/git-link.js'),html.index('static/js/deps.js')); self.assertLess(html.index('static/js/deps.js'),html.index('static/js/handoffs.js'))
  js=open(os.path.join(root,'static','js','deps.js')).read()
  for op in ('deps_get','deps_set','deps_entry_set','deps_entry_remove','deps_mute','deps_read_files','deps_find','deps_check_now'):
   self.assertIn(f"'{op}'",js); self.assertIn(op,operations.ADMIN)
  self.assertIn('renderDeps()',open(os.path.join(root,'static','js','handoffs.js')).read())
  self.assertIn('deps_get',operations.UNAUDITED); self.assertNotIn('deps_set',operations.UNAUDITED)
  self.assertIn('project_deps_get',operations.DEVICE); self.assertIn('project_deps_get',store.READ_OPS)
  from hubstore import notify as _nt
  self.assertIn('dependencies',_nt.NT_EVENTS); self.assertIn('dependencies',_nt.NT_PERSON_EVENTS)
 def test_the_mcp_tool_reads_a_project(self):
  p=store.create_project('Deps mcp '+tag())['id']
  store.deps_entry_set(p,{'ecosystem':'npm','name':'react','version':'18.3.1'})
  out=store.project_deps_get('web',p); self.assertEqual(out['dependencies'][0]['name'],'react')
  with self.assertRaises(ValueError): store.project_deps_get('web','')
  from hubweb import mcp_board; self.assertTrue(callable(mcp_board.project_deps_get))
