"""Ready for agents? (hub 1.254.0; hubstore/project_ready.py, docs/ready-for-agents.md): what is missing in projects of many kinds and, as important,
what is not asked for; that a save closes its line, two presses make one task, who may see and do what, and that a large project stays quick."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, hashlib, json, shutil, subprocess, threading, time, unittest
from pathlib import Path
from unittest import mock
import store
from hubstore import demo, environments, project_ready as pr
from hub_tests import board_cases as bc
from hub_tests.admins_cases import AdminBase
from hub_tests.cloud_agents_cases import _serve
from hubweb import operations
__all__=['ReadyFilesTests','ReadyListTests','ReadyWhoTests','ReadyTaskTests','ReadyRightsTests','ReadyPageTests']
ROOT=Path(__file__).resolve().parents[1]
def sql(q,*a):
 with store.connect() as c: return [tuple(r) for r in c.execute(q,a).fetchall()]
def put(q,*a):
 with store.connect() as c: c.execute(q,a)

# name: (files with their text, what is missing besides the start page and how the hub checks a change). A project that is not code has no line for `run`.
_DOC='Run `{}` to test it.'
KINDS={
 'python, bare':({'app.py':'x','README.md':'# It'},{'how','tests'}),
 'python, all there':({'app.py':'x','tests/test_app.py':'x','README.md':'```\npython -m pytest\n```','pyproject.toml':'[project]\ndependencies=["a"]','uv.lock':'x','AGENTS.md':'be kind'},set()),
 'python, tests beside the code, no packages':({'pkg/a.py':'x','pkg/a_test.py':'x','setup.py':'x','README.rst':'We run pytest before a release.'},{'rules'}),
 'python, requirements beside':({'pyproject.toml':'[project]\ndependencies=["a"]','requirements.txt':'a==1','m.py':'x','test_m.py':'x','README.md':_DOC.format('tox')},{'rules'}),
 'python, a poetry project without its lock':({'pyproject.toml':'[tool.poetry.dependencies]\npython="^3"\na="1"','m.py':'x','test_m.py':'x','README.md':_DOC.format('poetry run pytest')},{'rules','locked'}),
 'python, only the python version named':({'pyproject.toml':'[tool.poetry.dependencies]\npython="^3"','m.py':'x','test_m.py':'x','README.md':_DOC.format('pytest')},{'rules'}),
 'typescript with .spec.ts':({'src/a.ts':'x','src/a.spec.ts':'x','package.json':'{"dependencies":{"a":"1"}}','pnpm-lock.yaml':'x','README.md':_DOC.format('pnpm test'),'CLAUDE.md':'x'},set()),
 'typescript without tests or lock':({'src/a.tsx':'x','package.json':'{"devDependencies":{"a":"1"}}','README.md':_DOC.format('npm run dev')},{'tests','locked','rules'}),
 'javascript, a package without packages':({'index.js':'x','index.test.mjs':'x','package.json':'{"name":"a"}','README.md':_DOC.format('node --test')},{'rules'}),
 'a package.json nobody can read':({'index.js':'x','__tests__/a.js':'x','package.json':'{oops','README.md':_DOC.format('yarn test')},{'rules'}),
 'java':({'pom.xml':'<x/>','src/main/java/A.java':'x','src/test/java/ATest.java':'x','README.md':_DOC.format('./mvnw -q test')},{'rules'}),
 'kotlin without tests':({'build.gradle.kts':'x','src/main/kotlin/Attest.kt':'x','README.md':'./gradlew build'},{'tests','rules'}),
 'go':({'go.mod':'module a\nrequire b v1','go.sum':'x','a.go':'x','a_test.go':'x','README.md':'    go test ./...'},{'rules'}),
 'go without its sums':({'go.mod':'module a\n\nrequire (\n b v1\n)','a.go':'x','a_test.go':'x','README.md':_DOC.format('go run .')},{'locked','rules'}),
 'go, words that are no command':({'go.mod':'module a','a.go':'x','a_test.go':'x','README.md':'Go test it yourself, make sure it works, then just run it. We go build things.'},{'how'}),
 'rust, tests inside the code':({'Cargo.toml':'[dependencies]\na="1"','Cargo.lock':'x','src/lib.rs':'#[cfg(test)]\nmod t {}','README.md':_DOC.format('cargo test')},{'rules'}),
 'rust without tests':({'Cargo.toml':'[package]\nname="a"','src/main.rs':'fn main(){}','README.md':_DOC.format('cargo run')},{'tests','rules'}),
 'c#':({'A.sln':'x','A/A.csproj':'x','A/P.cs':'x','A.Tests/B.cs':'x','README.md':_DOC.format('dotnet test')},{'rules'}),
 'c# with what the compiler made':({'A/A.csproj':'x','A/P.cs':'x','A/PTests.cs':'x','A/obj/x.cs':'x','A/bin/Debug/a.dll':'x','README.md':_DOC.format('dotnet run')},{'ignore','rules'}),
 'php':({'composer.json':'{}','src/A.php':'x','tests/ATest.php':'x','README.md':_DOC.format('composer test')},{'rules'}),
 'ruby':({'Gemfile':'x','lib/a.rb':'x','spec/a_spec.rb':'x','CONTRIBUTING.md':'bundle exec rspec'},{'rules'}),
 'c with make':({'Makefile':'x','a.c':'x','test_a.c':'x','README':'To build it:\n\n    make check\n'},{'rules'}),
 'a monorepo with one lock above':({'package.json':'{"devDependencies":{"a":"1"}}','yarn.lock':'x','packages/a/package.json':'{"dependencies":{"b":"1"}}','packages/a/i.ts':'x','packages/a/i.test.ts':'x','README.md':_DOC.format('yarn test')},{'rules'}),
 'a monorepo with one package left out':({'web/package.json':'{"dependencies":{"b":"1"}}','web/i.ts':'x','web/i.test.ts':'x','api/package.json':'{"dependencies":{"b":"1"}}','api/package-lock.json':'x','README.md':_DOC.format('npm test')},{'locked','rules'}),
 'tests only in a bundled copy':({'app.py':'x','vendor/lib/tests/test_a.py':'x','README.md':_DOC.format('python app.py')},{'tests','rules'}),
 'packages saved with it':({'i.js':'x','i.test.js':'x','package.json':'{}','bower_components/a/i.js':'x','bower_components/a/test/a.test.js':'x','README.md':_DOC.format('npm test')},{'ignore','rules'}),
 'folders with names of their own':({'app.py':'x','test_app.py':'x','build/steps.py':'x','dist/list.txt':'x','target/plan.md':'x','bin/run.py':'x','README.md':_DOC.format('pytest')},{'rules'}),
 'a thesis':({'thesis.md':'x','chapters/1.md':'x','chapters/2.md':'x','refs.bib':'x'},set()),
 'a thesis with a script':({**{f'chapters/{i}.tex':'x' for i in range(9)},'plot.py':'x'},set()),
 'notebooks and data':({'a.ipynb':'x','b.ipynb':'x','data.csv':'x','notes.md':'x'},set()),
 'only a zip':({'all.zip':'x'},set()),
 'a page of html':({'index.html':'x','style.css':'x'},set()),
 'scripts':({'backup.sh':'x','restore.sh':'x'},{'how','tests'}),
 'settings only':({'a.yaml':'x','b.json':'{}'},set()),
 'coursework with a cache':({'essay.md':'x','__pycache__/a.cpython-312.pyc':'x'},{'ignore'}),
}
class _Base(unittest.TestCase):
 def setUp(self): self.t=tag(); self.p=self.make('Ready '+self.t)
 def make(self,name):
  p=store.create_project(name)['id']; self.addCleanup(self.gone,p); return p
 def gone(self,p):
  for t in [r[0] for r in sql('SELECT id FROM board_tasks WHERE project=?',p)]: self.forget(t)
  if sql('SELECT 1 FROM projects WHERE id=?',p): store.project_delete(p,confirm=p)
 def forget(self,t):
  for x,k in (('board_tasks','id'),('board_events','task'),('board_acceptance','task')): put(f'DELETE FROM {x} WHERE {k}=?',t)
 def save(self,files,p=None,deleted=None):
  p=p or self.p; enc=lambda v: base64.b64encode(v if isinstance(v,bytes) else v.encode()).decode()
  return store.checkpoint(p,store.get_project(p)['revision'],'save',files={k:enc(v) for k,v in files.items()},deleted=deleted or [])['revision']
 def ids(self,p=None,**k): return [x['id'] for x in store.project_ready(p or self.p,**k)['missing']]
 def line(self,item,p=None): return next((x for x in store.project_ready(p or self.p)['missing'] if x['id']==item),None)

class ReadyFilesTests(_Base):
 def test_what_is_missing_in_many_kinds_of_project_and_what_is_not_asked(self):
  self.assertGreaterEqual(len(KINDS),30)
  for name,(files,want) in KINDS.items():
   with self.subTest(name):
    p=self.make(name[:60]); self.save(files,p); got=store.project_ready(p); code=got['kind']=='code'
    self.assertEqual({x['id'] for x in got['missing']}-{'start','run'},want,[x.get('looked') for x in got['missing']])
    self.assertEqual({x['id'] for x in got['missing']}&{'start','run'},{'start','run'} if code else {'start'}); self.assertFalse({'how','tests','run','rules','locked'}&{x['id'] for x in got['fine']} if not code else set())
    for x in got['missing']:
     self.assertTrue(x['why'] and x['looked']); self.assertEqual('draft' in x,x['fix']=='task')
     if 'draft' in x: pr._pr_accept._clean(pr._pr_keep(pr._pr_draft(x['id'],'n',pr._PR_FILES[p][1],dict(state_file='AI_CONTEXT.md',archive_file='docs/history.md',state_limit=8000))['criteria'],x['draft']['detail'])); self.assertNotIn(chr(0x2014),x['draft']['detail'])
 def test_commands_in_code_in_words_and_in_broken_text(self):
  for t,want in (('Run `make`','make'),('```\nmake test\n```','make test'),('$ make -j4 all',''),('please make sure','' ),('just do it',''),('`just check`','just check'),('Then npm run build:all now','npm run build:all'),('use pytest-xdist',''),('python3 tools/run.py --all','python3 tools/run.py'),('We go run a lot',''),
   ('run pytest before you save','pytest'),('We will add pytest later',''),('We use jest and tox.',''),('```npm test```','npm test'),('`python -m venv .venv`',''),('needs `node 18.x`, `python >=3.9` and `java 17`',''),('```\n$ pip install -r r.txt && FOO=1 pytest -q\n```','pytest -q'),
   ('`go build`','go build'),('docker compose up -d','docker compose up'),('./scripts/test.sh','./scripts/test.sh'),('uv run pytest -q','uv run pytest'),('gradle is slow',''),('',''),(None,'')): self.assertEqual(pr.ready_command(t),want,t)
  t=time.thread_time()
  for x in ('python '*9000,'mvn '+'-a '*20000,'./'+'a/'*30000,'`make '*12000,' '*64000+'make','uv run '*9000): pr.ready_command(x)
  self.assertLess(time.thread_time()-t,3,'one odd file may not hold up the page')
  self.save({'a.py':'x','README.md':b'\xff\xfe broken \x00 text\nrun pytest \xe2\x82'}); self.assertNotIn('how',self.ids()); self.save({'README.md':b'\xff\xfe\x00\x01'}); self.assertIn('how',self.ids())
 def test_run_commands_that_people_write_and_the_lines_beside_them(self):
  for x in ('go run main.go','go run cmd/server/main.go','flask run','streamlit run app.py','uvicorn main:app','docker compose -f dev.yml up','yarn build','cargo check','dotnet watch run','jest','php -S localhost:8000','ruby app.rb','java -jar app.jar'):
   for t in (f'# It\n\n```sh\n{x}\n```\n',f'Start it with `{x}`.',f'To start it:\n\n    {x}\n'): self.assertTrue(pr.ready_command(t),(x,t))
  for x in ('pip install -r requirements.txt','python -m venv .venv','python3 -m pip install x','npm install','yarn install','yarn add x','go get x','go mod tidy','go func() {','node --version','python 3.12','php -v','docker pull x','bun add x','git clone x','make sure it works','bash: not found','node = 5','flask init'): self.assertEqual(pr.ready_command(f'```\n{x}\n```'),'',x)
  self.save({'main.go':'x','a_test.go':'x','README.md':'# It\n\n```\ngo run main.go\n```\n'}); self.assertNotIn('how',self.ids()); self.assertIn('rules',self.ids(),'rules for agents are offered once it is known how to run it')
 def test_names_are_data(self):
  odd='it`s '+chr(0x1f600)*60+' <b>x</b>'; self.save({'a.py':'x','web '+odd+'/bower_components/a.js':'x',**{f'n{i}/bower_components/{j}.js':'x' for i in range(8) for j in range(i+1)}})
  x=self.line('ignore'); self.assertIn('9 folders made by tools',x['looked']); self.assertIn('and 4 more',x['looked']); self.assertEqual(len(x['files']),5); self.assertEqual(x['files'][0],'n7/bower_components'); json.dumps(x,ensure_ascii=False).encode('utf-8')
  self.save({},deleted=[f'n{i}/bower_components/{j}.js' for i in range(8) for j in range(i+1)]); x=self.line('ignore'); self.assertEqual(x['draft']['detail'].count('`')%2,0); json.dumps(x,ensure_ascii=False).encode('utf-8'); self.assertLessEqual(len(x['draft']['detail']),8000)
 def test_twenty_thousand_files(self):
  h=hashlib.sha256(b'x').hexdigest(); self.save({'a.txt':'x'}); m={f'src/m{i//100}/file_{i}.py':h for i in range(20000)}; put('UPDATE checkpoints SET manifest=? WHERE project=? AND revision=1',json.dumps(m),self.p)
  pr._PR_FILES.pop(self.p,None); t=time.thread_time(); got=store.project_ready(self.p); first=time.thread_time()-t; self.assertEqual((got['files'],got['kind']),(20000,'code')); self.assertIn('No file named like a test in 20,000 files',[x['looked'] for x in got['missing']])
  t=time.thread_time(); store.project_ready(self.p); self.assertLess(time.thread_time()-t,1); self.assertLess(first,3,'about 0.2 s on a quiet computer')

class ReadyListTests(_Base):
 def test_nothing_to_say(self):
  got=store.project_ready(self.p); self.assertEqual((got['empty'],got['missing'],got['fine']),(True,[],[])); self.save({'a.py':'x'}); store.project_archive(self.p); got=store.project_ready(self.p); self.assertEqual((got['archived'],got['missing']),(True,[]))
  for bad in ('',None,5): self.assertRaises(ValueError,store.project_ready,bad)
  self.assertRaises(ValueError,store.project_ready,'no-such-project')
 def test_the_start_page_in_its_states(self):
  self.save({'a.md':'x'}); x=self.line('start'); self.assertEqual((x['fix'],x['looked']),('add','No AI_CONTEXT.md')); self.save({'AI_CONTEXT.md':'# Mine\n'}); self.assertEqual(self.line('start')['fix'],'add')
  store.start_page_write(self.p); self.assertIsNone(self.line('start')); page=store.read_file(self.p,'AI_CONTEXT.md',include_base64=False)['text']
  self.save({'AI_CONTEXT.md':page.replace('Where the work stands','Where we are')}); self.assertIsNone(self.line('start'),'edited by hand counts as in place')
  self.save({'AI_CONTEXT.md':'# Mine again\n'}); x=self.line('start'); self.assertEqual((x['fix'],x['open']),('setting','start'),'taken out by hand: the hub does not put it back by a press on Add it')
  store.project_state_configure(self.p,start_page='off'); self.assertIsNone(self.line('start')); self.save({},deleted=['AI_CONTEXT.md']); x=self.line('start'); self.assertEqual((x['fix'],x['open']),('setting','state'),'the Start page box is hidden while it is off: the form in Settings');  store.project_state_configure(self.p,start_page='live'); self.assertIsNone(self.line('start'))
 def test_a_way_to_check_a_change(self):
  self.save({'a.py':'x'}); x=self.line('run'); self.assertEqual(x['fix'],'setting'); self.assertIn(x['open'],('checks','environment')); now=time.time(); s='mts_'+self.t; self.addCleanup(put,'DELETE FROM mt_schedules WHERE id=?',s); self.addCleanup(put,'DELETE FROM mt_runs WHERE schedule=?',s)
  put("INSERT INTO mt_schedules(id,project,name,check_name,hosts,schedule,timeout,created,updated) VALUES(?,?,'Nightly','tests','[]','every 1h',60,?,?)",s,self.p,now,now); self.assertIsNone(self.line('run'))
  for i,(state,how) in enumerate((('passed','schedule'),('failed','reproduce'),('missed','schedule'))): put('INSERT INTO mt_runs(id,schedule,project,occurrence,how,state,created,finished) VALUES(?,?,?,?,?,?,?,?)',f'mtr_{self.t}{i}',s,self.p,now-9+i,how,state,now-9,now-9+i)
  self.assertEqual({k:v for k,v in store.project_ready(self.p)['last'].items() if k!='at'},dict(name='Nightly',state='passed')); put("UPDATE mt_schedules SET state='off' WHERE id=?",s); self.assertIsNotNone(self.line('run'))
  put("INSERT INTO live_checks(project,settings,since) VALUES(?,?,?)",self.p,json.dumps(dict(checks=[dict(id='a',name='Tests',kind='computer',on=True),dict(id='b',name='Size',kind='size_limit',on=True)])),now); self.addCleanup(put,'DELETE FROM live_checks WHERE project=?',self.p); self.assertIsNone(self.line('run'))
  put('UPDATE live_checks SET settings=? WHERE project=?',json.dumps(dict(checks=[dict(id='b',name='Size',kind='size_limit',on=True)])),self.p); self.assertIsNotNone(self.line('run'),'a check of names or sizes runs nothing')
 def test_a_chosen_check_counts_only_while_docker_runs_board_work_here(self):
  self.save({'a.py':'x'}); environments.project_environment_set(self.p,'python','python'); real=environments.defaults; docker=lambda on: mock.patch.object(environments,'defaults',lambda c: dict(real(c),enabled=on))
  with docker(True): self.assertIsNone(self.line('run')); self.assertIn('board work is checked with the python tests',[f['said'] for f in store.project_ready(self.p)['fine']])
  with docker(False): x=self.line('run')
  self.assertIn('The python tests are chosen, but board work does not run in Docker here',x['looked']); self.assertEqual((x['fix'],x['open']),('setting','environment'))
  put("UPDATE dev_projects SET profile='scratch' WHERE project=?",self.p)
  with docker(True): x=self.line('run')
  self.assertIn('are chosen, but',x['looked']); self.assertEqual(x['open'],'environment')
 def test_too_long_to_read_whole(self):
  big='x = 1\n'*80000; self.save({'a.py':'x','big.py':big,'data.json':big,'lib.min.js':big,'CHANGELOG.md':big,'web/bower_components/a.js':big,'nb.ipynb':big}); x=self.line('size'); self.assertEqual(x['files'],['big.py']); self.assertIn('1 file over 400 KB: big.py (480 KB)',x['looked']); self.assertIn('Split',x['draft']['title'])
  self.save({'big.py':'x','AI_CONTEXT.md':'y'*9000}); x=self.line('size'); self.assertEqual((x['files'],x['draft']['title']),(['AI_CONTEXT.md'],'Shorten AI_CONTEXT.md')); self.assertIn('1,000 over its target',x['looked']); store.project_state_configure(self.p,state_limit=9500); self.assertIsNone(self.line('size'))
 def test_the_newest_revision_is_read_and_a_hub_that_forgot_works_it_out_again(self):
  self.save({'a.py':'x'}); self.assertIn('tests',self.ids()); self.save({'test_a.py':'x'}); self.assertNotIn('tests',self.ids()); pr._PR_FILES.clear(); self.assertNotIn('tests',self.ids()); self.save({},deleted=['test_a.py']); self.assertIn('tests',self.ids())

class ReadyWhoTests(bc._Base):
 """"Somebody can take work" is the board's own choice: each case is compared with what the board does with a real task right after."""
 def setUp(self): super().setUp(); self.p=self.project(); bc._info(self.w1,client='aihub-1.33.0'); bc._agents(self.w1,codex=['gpt-sol'])
 def project(self):
  p=store.create_project('Who '+tag())['id']; self.addCleanup(store.project_delete,p,confirm=p); store.checkpoint(p,0,'save',files={'a.md':base64.b64encode(b'x').decode()}); self.addCleanup(self.free,p); return p
 def free(self,p):
  from hubstore import route_rules
  put("DELETE FROM route_rules WHERE scope=?",'project:'+p); put('DELETE FROM ac_policies WHERE project=?',p); route_rules._cache.clear(); bc._clear()
 def who(self,**k):
  """(can somebody take it, the words, the page they point to); asking writes nothing."""
  rows=lambda: [sql(f'SELECT count(*) FROM {t}')[0][0] for t in ('board_tasks','board_events','prompt_handoffs','cl_attempts','ready_marks')]; before=rows(); v=store.project_ready(self.p,True,**k); self.assertEqual(rows(),before)
  [(ok,x)]=[(k=='fine',x) for k in ('fine','missing') for x in v[k] if x['id']=='who']; return ok,x.get('said') or x['looked'],x.get('open','')
 def then(self):
  """What the board does with a real one."""
  t=store.board_task_add('T','',self.p,kind='task')['id']; store.board_tick(); t=bc._t(t); return t['status']=='underway',t['note']
 def only_codex(self,**k): store.board_settings_set(review='off',any_agent=False); return store.board_agent_set(self.w1,'worker','codex',**k)['id']
 def test_only_when_asked(self): v=store.project_ready(self.p); self.assertNotIn('who',[x['id'] for x in v['missing']+v['fine']+v['left']])
 def test_nobody_on_the_list_and_any_agent_of_yours_may(self):
  ok,said,_=self.who(); self.assertTrue(ok,said); self.assertIn('codex',said); self.assertTrue(self.then()[0])
  bc._clear(); store.board_settings_set(any_agent=False); self.assertEqual(self.who(),(False,"No agent is on the board's roster yet (Board, Sub agents)",'agents')); self.assertFalse(self.then()[0])
 def test_an_agent_that_listens_and_may_not_have_this_work(self):
  self.only_codex(projects=[self.project()]); ok,said,where=self.who(); self.assertEqual((ok,where),(False,'agents')); self.assertIn('kept to other projects',said); got=self.then(); self.assertFalse(got[0]); self.assertEqual(got[1],said)
  bc._clear(); self.only_codex(); self.assertTrue(self.who()[0]); store.setup_route_rules_set(self.p,data='no_cloud'); ok,said,_=self.who(); self.assertFalse(ok); self.assertIn('the rules keep this work off cloud services',said); got=self.then(); self.assertFalse(got[0]); self.assertEqual(got[1],said)
 def test_a_pause_the_stop_switch_and_a_board_that_is_off(self):
  self.only_codex(); store.control_pause(self.p,'exam'); self.assertEqual(self.who(),(False,'Automation is paused for this project: exam','project')); self.assertFalse(self.then()[0]); store.control_resume(self.p); self.assertTrue(self.who()[0])
  store.agents_stop(reason='x'); self.addCleanup(store.agents_resume); ok,said,where=self.who(); self.assertEqual((ok,where),(False,'stop')); self.assertIn('stop switch',said); store.agents_resume()
  store.board_settings_set(running=False); self.assertEqual(self.who()[::2],(False,'board'))
 def test_all_at_work_is_a_turn_to_wait_for(self):
  self.only_codex(); self.assertTrue(self.then()[0]); ok,said,_=self.who(); self.assertTrue(ok,said); self.assertIn('waits its turn',said); self.assertFalse(self.then()[0])
  store.board_settings_set(parallel=1); self.assertIn('waits its turn',self.who()[1])
class ReadyTaskTests(_Base):
 def setUp(self): super().setUp(); self.save({'a.py':'x','README.md':'# It'})
 def test_a_task_from_its_draft_until_the_save_closes_the_line(self):
  x=self.line('tests'); self.assertIsNone(x['task']); t=store.project_ready_task(self.p,'tests',x['draft']['title'],x['draft']['detail'],dict(project_id=self.p,priority=1)); self.assertFalse(t['already']); self.assertEqual((t['project'],t['priority'],t['kind']),(self.p,1,'product'))
  self.assertEqual([(k['kind'],k['path']) for k in store.board_acceptance_get(t['id'])['criteria']],[('file','tests/test_basics.py')]); self.assertEqual(self.line('tests')['task'],dict(id=t['id'],title='Write first tests',status='todo'))
  again=store.project_ready_task(self.p,'tests','Other','x'); self.assertEqual((again['id'],again['already']),(t['id'],True)); self.assertEqual(sql('SELECT count(*) FROM board_tasks WHERE project=?',self.p),[(1,)])
  put("UPDATE board_tasks SET status='done' WHERE id=?",t['id']); x=self.line('tests'); self.assertEqual(x['task']['status'],'done','done, but it is still not there'); two=store.project_ready_task(self.p,'tests','Once more','x'); self.assertFalse(two['already']); self.assertEqual(self.line('tests')['task']['id'],two['id'])
  put("UPDATE board_tasks SET status='cancelled' WHERE id=?",two['id']); self.assertIsNone(self.line('tests')['task']); three=store.project_ready_task(self.p,'tests','Third','x'); self.forget(three['id']); self.assertIsNone(self.line('tests')['task'],'a deleted task frees the line')
  self.save({'tests/test_basics.py':'x'}); self.assertIsNone(self.line('tests')); self.assertIn('tests',[f['id'] for f in store.project_ready(self.p)['fine']]); self.assertRaises(ValueError,store.project_ready_task,self.p,'tests','x','x')
 def test_a_criterion_goes_with_the_words_that_name_it(self):
  t=store.project_ready_task(self.p,'tests','Tests elsewhere','Put them in checks/a_test.py'); self.assertEqual(store.board_acceptance_get(t['id'])['criteria'],[])
  t=store.project_ready_task(self.p,'how',*[self.line('how')['draft'][k] for k in ('title','detail')]); self.assertEqual([(k['kind'],k['path'],k['contains']) for k in store.board_acceptance_get(t['id'])['criteria']],[('text','README.md','How to run and test it')])
 def test_two_people_press_at_once(self):
  gate=threading.Barrier(4); out=[]; x=self.line('how')['draft']
  def press(): gate.wait(); out.append(store.project_ready_task(self.p,'how',x['title'],x['detail']))
  ts=[threading.Thread(target=press) for _ in range(4)]; [t.start() for t in ts]; [t.join(60) for t in ts]
  self.assertEqual((len(out),len({t['id'] for t in out}),sorted(t['already'] for t in out)),(4,1,[False,True,True,True])); self.assertEqual(sql('SELECT count(*) FROM board_tasks WHERE project=?',self.p),[(1,)])
 def test_what_is_refused(self):
  for a in ((self.p,'nothing','x'),(self.p,'start','x'),(self.p,'run','x'),(self.p,'who','x'),(self.p,'ignore','x'),(self.p,'tests',''),('no-such','tests','x')):
   self.assertRaises(ValueError,store.project_ready_task,*a)
  for add in (dict(device='web'),dict(project_id=''),5): self.assertRaises(ValueError,store.project_ready_task,self.p,'tests','x','x',add)
  self.assertEqual(sql('SELECT count(*) FROM board_tasks WHERE project=?',self.p),[(0,)]); self.assertEqual(sql('SELECT count(*) FROM ready_marks WHERE project=?',self.p),[(0,)])
  for a in ((self.p,'tests',1),(self.p,'x',True),('no-such','tests',True)): self.assertRaises(ValueError,store.project_ready_set,*a)
 def test_not_needed_here_with_undo(self):
  got=store.project_ready_set(self.p,'tests',True,True,_actor=dict(user='u1',name='Ann',role='owner')); v=store.project_ready(self.p); self.assertNotIn('tests',[x['id'] for x in v['missing']]); [l]=v['left']; self.assertEqual(l['id'],'tests'); self.assertIn('Ann',l['by']); self.assertNotIn('undo',store.project_ready_set(self.p,'tests',True,True))
  store.undo_restore(got['undo']); self.assertIsNotNone(self.line('tests')); t=store.project_ready_task(self.p,'tests','T','x'); got=store.project_ready_set(self.p,'tests',True,True); self.assertIsNone(self.line('tests')); store.undo_restore(got['undo']); self.assertEqual(self.line('tests')['task']['id'],t['id'],'the task is linked again')
  got=store.project_ready_set(self.p,'tests',True,True); store.project_ready_set(self.p,'tests',False); self.assertRaises(ValueError,store.undo_restore,got['undo']); store.project_ready_set(self.p,'tests',True); self.save({'test_a.py':'x'}); self.assertIn('tests',[f['id'] for f in store.project_ready(self.p)['fine']])
 def test_the_marks_go_with_the_project_and_into_its_export(self):
  store.project_ready_set(self.p,'tests',True); self.assertEqual([r['item'] for r in json.loads(store.project_export(self.p)['content'])['ready_marks']],['tests']); store.project_delete(self.p,confirm=self.p); self.assertEqual(sql('SELECT count(*) FROM ready_marks WHERE project=?',self.p),[(0,)])

class ReadyRightsTests(AdminBase):
 def setUp(self):
  super().setUp(); enc=base64.b64encode(b'x').decode()
  for p in (self.p,self.q): store.checkpoint(p,store.get_project(p)['revision'],'s',files={'a.py':enc})
 def test_who_reads_and_who_acts(self):
  toks={r:self.member(r) for r in ('auditor','security','people','owner')}; plain=self.session('pla-'+self.t); code=lambda tok,op,**a: self.me(tok,op,**a).status_code
  self.assertEqual([code(toks[r],'project_ready',project_id=self.p) for r in ('auditor','security','owner','people')]+[code(plain,'project_ready',project_id=self.p)],[200,200,200,403,400])
  got=self.me(toks['auditor'],'project_ready',project_id=self.p,who=True).json(); self.assertIn('tests',[x['id'] for x in got['missing']]); self.assertIn('who',[x['id'] for x in got['missing']+got['fine']],'over HTTP the portal has no key')
  for op,a in (('project_ready_task',dict(item='tests',title='x')),('project_ready_set',dict(item='tests',left=True))):
   for r in ('auditor','security','people'): self.assertEqual(code(toks[r],op,project_id=self.p,**a),403,(r,op))
   self.assertEqual(code(plain,op,project_id=self.p,**a),400); self.assertNotIn(op,operations.DEVICE); self.assertNotIn(op,operations.UNAUDITED); self.assertNotIn(op,demo.VISITOR_OPS)
  self.assertEqual(code(toks['owner'],'project_ready_set',project_id=self.p,item='tests',left=True),200); [l]=store.project_ready(self.p)['left']; self.assertIn('co-owner',l['by']); self.assertIn('project_ready',demo.VISITOR_READS); self.assertIn('project_ready',operations.UNAUDITED)
 def member(self,r): tok,u=self.make_admin(r[:3]+'-'+self.t,r); store.project_member_set(self.p,u,'viewer'); return tok
 def test_an_admin_who_is_no_owner_reads_only_their_own_projects(self):
  store.checkpoint(self.q,store.get_project(self.q)['revision'],'s',files={'data/Layoffs-2027.py':base64.b64encode(b'#'*401000).decode()})
  for r in ('auditor','security'):
   tok=self.member(r); self.assertEqual(self.me(tok,'project_ready',project_id=self.p).status_code,200); self.assertEqual(self.me(tok,'get_project',project_id=self.q).status_code,403)
   got=self.me(tok,'project_ready',project_id=self.q,who=True); self.assertEqual((got.status_code,got.json()['error']),(400,'Project not found')); self.assertNotIn('Layoffs',got.text); self.assertEqual(self.me(tok,'project_ready',project_id=self.q,_actor=None).status_code,400,'the hub says who asks')
  self.assertEqual(self.me(self.make_admin('two-'+self.t,'owner')[0],'project_ready',project_id=self.q).status_code,200,'an owner reads every project'); self.assertIn('Layoffs',json.dumps(self.admin('project_ready',project_id=self.q)))
 def test_a_key_reads_its_projects_and_nothing_more(self):
  self.session('mem-'+self.t); m=self.person('mem-'+self.t); store.project_member_set(self.p,m,'member'); k=store.tokens_create('Key '+self.t,m); self.addCleanup(store.tokens_revoke,k['id'])
  store.project_ready_set(self.p,'how',True); got=store.project_ready(self.p,True,k['id']); self.assertEqual([sorted(x) for x in got['left']],[['id','title']]); self.assertIn('tests',[x['id'] for x in got['missing']]); self.assertNotIn('draft',json.dumps(got)); self.assertNotIn('who',[x['id'] for x in got['missing']+got['fine']]); self.assertIn('project_ready',store.READ_OPS)
  with self.assertRaisesRegex(ValueError,'Project not found'): store.project_ready(self.q,False,k['id'])

class ReadyPageTests(_Base):
 """The real page script asking a real local server, with the board's own Add box."""
 def test_the_script_is_on_the_page(self):
  self.assertIn('static/js/project-ready.js',(ROOT/'static/index.html').read_text('utf-8')); self.assertNotIn('innerHTML',(ROOT/'static/js/project-ready.js').read_text('utf-8')); self.assertTrue((ROOT/'docs/ready-for-agents.md').is_file())
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_from_the_folded_line_to_a_linked_task(self):
  self.save({'a.py':'x','README.md':'run pytest','web/bower_components/<b>x.js':'x'}); url=_serve(self)
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'project_ready_test.js'),url,json.dumps(dict(project=self.p))],capture_output=True,text=True,timeout=180); self.assertEqual(r.returncode,0,r.stderr[-3500:]+r.stdout[-500:])
  self.assertEqual([x[0] for x in sql('SELECT title FROM board_tasks WHERE project=?',self.p)],['Write first tests, by hand'])
