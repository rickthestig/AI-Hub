"""Setup discovery and the routing preview (hub 1.142.0, hubstore/setup_discovery.py, static/js/setup-discovery.js, docs/setup-discovery.md):
the generalization plan's first milestone. The synthetic setups (no AI, local CPU, GPU host, cloud only, mixed) come out as the plan says; the
live preview agrees with the board's own pick; nothing makes a network request or writes to the database; auditors may read it."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import http.client, socket, unittest, urllib.request
from unittest import mock
import store
from hubstore import db, setup_discovery as sd
from hubstore import admins
from hubweb import operations
from hub_tests.board_cases import _clear, _listen
from hub_tests.teamwork_users_cases import single
__all__=['SetupDiscoveryFixtureTests','SetupDiscoveryLiveTests','SetupDiscoveryOpsTests','SetupFoundTests','SetupTestTests','LocalAiClientTests',
 'SetupModelJobTests','LocalModelJobClientTests']

class _NoNetwork:
 """Every way out of the process raises: the preview must never need one."""
 def __enter__(self):
  self.calls=[]
  def refuse(*a,**k): self.calls.append(a[:2]); raise AssertionError('setup discovery tried to reach the network')
  self.ps=[mock.patch.object(socket.socket,'connect',refuse),mock.patch.object(socket,'create_connection',refuse),
   mock.patch.object(socket,'getaddrinfo',refuse),mock.patch.object(urllib.request,'urlopen',refuse),
   mock.patch.object(http.client.HTTPConnection,'request',refuse)]
  for p in self.ps: p.start()
  return self
 def __exit__(self,*a):
  for p in self.ps: p.stop()
def roles(v): return {r['id']:r for r in v['roles']}
def checks(v): return {i['id']:i['ok'] for i in v['checklist']}

class SetupDiscoveryFixtureTests(unittest.TestCase):
 def test_every_fixture_runs_without_the_network(self):
  with _NoNetwork() as n:
   for f in sd.FIXTURES:
    with self.subTest(f=f):
     v=store.setup_discovery(fixture=f)
     self.assertEqual(v['fixture']['id'],f); self.assertEqual(v['source'],'fixture:'+f)
     self.assertEqual([r['id'] for r in v['roles']],[k for k,_,_ in sd.ROLES])
     self.assertEqual(roles(v)['summaries']['winner']['destination'],'none')   # start pages never need AI
     for r in v['roles']:
      for w in [r['winner'],*r['fallbacks'],*r['skipped']]:
       if w: self.assertIn(w['destination'],sd.DESTINATIONS); self.assertTrue(w['label'])
  self.assertEqual(n.calls,[])
 def test_no_ai(self):
  v=store.setup_discovery(fixture='no_ai'); r=roles(v); c=checks(v)
  self.assertFalse(v['complete'])
  for k in ('delegation','simple','complex','review','documentation'): self.assertIsNone(r[k]['winner'],k)
  self.assertFalse(c['computer']); self.assertFalse(c['leader']); self.assertFalse(c['worker'])
  self.assertTrue(all(i['action'] for i in v['checklist'] if not i['ok']))   # every missing step says what to do next
 def test_local_cpu_keeps_the_work_at_home(self):
  v=store.setup_discovery(fixture='local_cpu'); r=roles(v)
  self.assertTrue(v['complete']); self.assertTrue(checks(v)['private'])
  self.assertEqual(r['delegation']['winner']['destination'],'network')
  self.assertEqual(r['delegation']['winner']['states']['reachable']['value'],None)   # a local model server is not tested
  self.assertEqual(r['simple']['winner']['destination'],'local')
  self.assertIn('no supervisor is on the roster',r['complex']['note'])
  self.assertEqual(v['machines'][0]['fit'],'cpu')
 def test_gpu_host(self):
  v=store.setup_discovery(fixture='gpu_host'); r=roles(v)
  self.assertTrue(v['complete'])
  self.assertEqual(v['machines'][0]['fit'],'gpu')
  self.assertEqual(r['simple']['winner']['destination'],'local'); self.assertEqual(r['complex']['winner']['destination'],'cloud')
 def test_cloud_only(self):
  v=store.setup_discovery(fixture='cloud_only'); r=roles(v)
  self.assertTrue(v['complete']); self.assertFalse(checks(v)['private'])
  self.assertEqual(r['simple']['winner']['label'],'codex (worker) on Laptop')   # an entry any computer may take is placed
  for k in ('delegation','simple','complex'): self.assertEqual(r[k]['winner']['destination'],'cloud')
 def test_mixed_falls_back_and_says_why(self):
  v=store.setup_discovery(fixture='mixed'); r=roles(v)
  self.assertTrue(v['complete'])
  d=r['delegation']; self.assertEqual(d['winner']['id'],'leader:fallback')
  self.assertEqual(d['winner']['states']['reachable']['value'],None); self.assertIn('not tested',d['winner']['states']['reachable']['why'])
  self.assertIn('not running',d['skipped'][0]['skipped'])
  self.assertEqual(r['simple']['winner']['id'],'e-open'); self.assertEqual([f['id'] for f in r['simple']['fallbacks']],['e-ollama'])
  self.assertIn('failover',r['complex']['note']); self.assertEqual(r['complex']['skipped'][0]['id'],'e-claude')
  self.assertTrue(checks(v)['private'])   # the Ollama worker is a fallback that stays at home
  self.assertEqual(r['review']['winner']['id'],'leader:fallback')
 def test_review_off_and_unknown_fixture(self):
  inv=sd.fixture_inventory('cloud_only'); inv['settings']['review']='off'
  r=roles(sd.evaluate(inv)); self.assertTrue(r['review']['off']); self.assertIsNone(r['review']['winner']); self.assertTrue(r['review']['ready'])
  with self.assertRaises(ValueError): store.setup_discovery(fixture='nope')
 def test_api_leader_without_a_key_is_not_ready(self):
  inv=sd.fixture_inventory('mixed'); inv['leaders']['fallback']['key_stored']=False
  r=roles(sd.evaluate(inv)); self.assertIsNone(r['delegation']['winner'])
  self.assertIn('a key',r['delegation']['skipped'][-1]['next_action'])
 def test_destinations(self):
  self.assertEqual(sd.destination('claude','opus'),'cloud'); self.assertEqual(sd.destination('ollama','llama3'),'local')
  self.assertEqual(sd.destination('opencode','ollama/qwen'),'local'); self.assertEqual(sd.destination('opencode','deepseek flash free'),'cloud')
  self.assertEqual(sd.destination(base_url='http://ollama:11434/v1'),'network'); self.assertEqual(sd.destination(base_url='http://192.168.1.5:8080'),'network')
  self.assertEqual(sd.destination(base_url='https://api.deepseek.com/v1'),'cloud')

class SetupDiscoveryLiveTests(unittest.TestCase):
 def setUp(self):
  single(); _clear(); self.addCleanup(_clear); self.t=tag()
  self.w1,self.w2,self.s=(store.tokens_create(f'{n} {self.t}')['id'] for n in ('Worker one','Worker two','Supervisor'))
  _listen(self.w1,self.w2,self.s)
 def test_empty_board_agrees_and_writes_nothing(self):
  seq=db.write_seq()
  with _NoNetwork(): v=store.setup_discovery()
  self.assertEqual(db.write_seq(),seq)   # read-only: not one row written
  self.assertEqual(v['source'],'live'); self.assertIsNone(v['fixture'])
  self.assertEqual(v['agrees'],{'simple':True,'complex':True})
  self.assertGreaterEqual(v['took_ms'],0)
 def test_preview_matches_the_boards_pick(self):
  e1=store.board_agent_set(self.w1,'worker','opencode','deepseek flash free')['id']
  e2=store.board_agent_set(self.w2,'worker','codex')['id']
  es=store.board_agent_set(self.s,'strong','claude','opus')['id']
  with _NoNetwork(): v=store.setup_discovery()
  r=roles(v)
  self.assertEqual(v['agrees'],{'simple':True,'complex':True})
  self.assertEqual(r['simple']['winner']['id'],v['board']['simple']['entry']); self.assertEqual(r['simple']['winner']['id'],e1)
  self.assertEqual(r['complex']['winner']['id'],es)
  self.assertIn(e2,[f['id'] for f in r['simple']['fallbacks']])
  self.assertTrue(v['complete'])   # no leader: the supervisor breaks items down
  self.assertIn('supervisor',r['delegation']['note'])
 def test_a_kept_entry_and_an_api_leader(self):
  here=store.create_project('Setup preview '+self.t)['id']
  store.board_agent_set(self.w1,'worker','opencode',projects=[here])
  store.board_settings_set(any_agent=False,controller=dict(backend='api',base_url='https://api.example.com/v1',model='m1'))
  with _NoNetwork(): v=store.setup_discovery(project_id='elsewhere')
  r=roles(v)
  self.assertIsNone(r['simple']['winner']); self.assertEqual(r['simple']['skipped'][0]['skipped'],'kept to other projects')
  self.assertEqual(v['agrees'].get('simple'),True)
  d=r['delegation']; self.assertIsNone(d['winner'])   # no key stored for the API leader
  self.assertEqual(v['board']['delegation']['leader'],'controller')   # the board would still send it; the preview says the key is missing
  self.assertIn('a key',d['skipped'][0]['next_action'])
  text=repr(v)
  self.assertNotIn('/v1',text)   # only the address's host is shown
 def test_hardware_report_shows(self):
  with store.connect() as c:
   from hubstore import worker_status
   worker_status.record(c,self.w1,dict(ready=True,reason='ready',profiles=[],cpus=12,memory_mb=32768,load=0.5),time.time())
  v=store.setup_discovery()
  m=next(m for m in v['machines'] if self.w1 in m['keys'])
  self.assertEqual((m['cpus'],m['memory_mb'],m['fit']),(12,32768,'cpu')); self.assertIsNone(m['gpu'])
  with store.connect() as c: c.execute('DELETE FROM worker_status WHERE device=?',(self.w1,))
 def test_newest_computers_fill_the_cap(self):
  # the full suite leaves hundreds of old keys behind: the cap keeps the listening, most recently seen computers (1.145.0)
  with mock.patch.object(sd,'MAX_MACHINES',2):
   v=store.setup_discovery()
  self.assertEqual(len(v['machines']),2); self.assertTrue(all(m['listening'] for m in v['machines']))
  ms=[dict(id=str(i),listening=i%2==0,seen_ago=i) for i in range(6)]
  with mock.patch.object(sd,'MAX_MACHINES',3): self.assertEqual([m['id'] for m in sd._first(ms)],['0','2','4'])

class SetupDiscoveryOpsTests(unittest.TestCase):
 def test_portal_only_read_and_unaudited(self):
  self.assertIs(operations.ADMIN['setup_discovery'],store.setup_discovery)
  self.assertNotIn('setup_discovery',operations.OPS); self.assertNotIn('setup_discovery',operations.DEVICE)
  self.assertIn('setup_discovery',operations.UNAUDITED)
  self.assertIn('setup_discovery',admins.ROLE_OPS['auditor']); self.assertIn('setup_discovery',admins.ROLE_OPS['security'])
 def test_portal_files(self):
  root=Path(__file__).resolve().parents[1]
  self.assertIn('static/js/setup-discovery.js',(root/'static/index.html').read_text(encoding='utf-8'))
  js=(root/'static/js/setup-discovery.js').read_text(encoding='utf-8')
  self.assertIn("api('setup_discovery'",js)
  for word in ('fetch(','XMLHttpRequest','WebSocket'): self.assertNotIn(word,js)

# ---- 1.144.0: computers look for AI on themselves (hubstore/setup_found.py, client/aihubclient/local_ai.py) ----
from hubstore import setup_found as sf
from hubstore.policy import Forbidden
GPU_REPORT=dict(gpus=[dict(vendor='nvidia',name='GeForce RTX 4090',memory_mb=24576)],gpu_containers=True,os='linux',arch='x86_64',
 services=[dict(kind='ollama',port=11434,models=['qwen2.5-coder:32b','llama3.1:8b'])])

class SetupFoundTests(unittest.TestCase):
 def setUp(self):
  single(); _clear(); self.addCleanup(_clear); self.addCleanup(lambda: store.setup_look_set(False)); self.t=tag()
  self.k=store.tokens_create(f'Found {self.t}')['id']; _listen(self.k)
 def test_off_by_default_and_nothing_kept(self):
  store.setup_look_set(False)
  a=store.setup_found_report(self.k)
  self.assertEqual({k:a[k] for k in ('look','look_now','every','tests','jobs')},dict(look=False,look_now=False,every=sf.LOOK_EVERY,tests=[],jobs=[]))
  self.assertFalse(store.setup_found_report(self.k,GPU_REPORT)['kept'])
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM setup_found WHERE device=?',(self.k,)).fetchone())
  with self.assertRaises(ValueError): store.setup_rescan()
 def test_report_shows_on_the_screen_and_routes_nothing(self):
  store.setup_look_set(True)
  self.assertTrue(store.setup_found_report(self.k)['look_now'])
  self.assertTrue(store.setup_found_report(self.k,GPU_REPORT)['kept'])
  self.assertFalse(store.setup_found_report(self.k)['look_now'])   # just reported: not again for 30 minutes
  with _NoNetwork(): v=store.setup_discovery()
  self.assertTrue(v['look'])
  m=next(m for m in v['machines'] if self.k in m['keys'])
  self.assertEqual(m['gpu']['vram_mb'],24576); self.assertEqual(m['fit'],'gpu'); self.assertTrue(m['found']['gpu_containers'])
  s=m['found_services'][0]; self.assertEqual((s['kind'],s['used']),('ollama',False)); self.assertIn('Sub agents',s['action'])
  with store.connect() as c: self.assertEqual(c.execute('SELECT COUNT(*) FROM board_agents').fetchone()[0],0)   # finding a service turns nothing on
 def test_rescan_asks_again(self):
  store.setup_look_set(True); store.setup_found_report(self.k,GPU_REPORT)
  self.assertFalse(store.setup_found_report(self.k)['look_now'])
  time.sleep(0.01); store.setup_rescan()
  self.assertTrue(store.setup_found_report(self.k)['look_now'])
 def test_hide_until_new_and_forget(self):
  store.setup_look_set(True); store.setup_found_report(self.k,GPU_REPORT)
  self.assertEqual(store.setup_found_forget(self.k,hide=True)['changed'],1)
  self.assertNotIn(self.k,self._found_keys())
  store.setup_found_report(self.k,GPU_REPORT); self.assertNotIn(self.k,self._found_keys())   # the same report stays hidden
  store.setup_found_report(self.k,dict(GPU_REPORT,gpu_containers=False)); self.assertIn(self.k,self._found_keys())   # something new shows
  self.assertEqual(store.setup_found_forget(self.k)['changed'],1); self.assertNotIn(self.k,self._found_keys())
  with self.assertRaises(ValueError): store.setup_found_forget('no-such-computer')
 def test_turning_off_forgets_everything(self):
  store.setup_look_set(True); store.setup_found_report(self.k,GPU_REPORT); store.setup_look_set(False)
  with store.connect() as c: self.assertEqual(c.execute('SELECT COUNT(*) FROM setup_found').fetchone()[0],0)
 def test_bad_reports_refused(self):
  store.setup_look_set(True)
  for bad in ('x',dict(gpus=[dict(vendor='voodoo')]),dict(gpus=[dict(vendor='nvidia',memory_mb='lots')]),dict(services=[dict(kind='ftp',port=21)]),
              dict(services=[dict(kind='ollama',port=99999)]),dict(gpus=[dict(vendor='nvidia')]*9)):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.setup_found_report(self.k,bad)
  with self.assertRaises(Forbidden): store.setup_found_report('web')
  # only bounded fields are kept: no stray keys, long names cut
  store.setup_found_report(self.k,dict(GPU_REPORT,secret='sk-x',services=[dict(kind='ollama',port=11434,models=['m'*500,'m'*500,7],api_key='k')]))
  with store.connect() as c: rep=c.execute('SELECT report FROM setup_found WHERE device=?',(self.k,)).fetchone()[0]
  self.assertNotIn('sk-x',rep); self.assertNotIn('api_key',rep); self.assertNotIn('m'*121,rep)
 def test_ops_and_roles(self):
  self.assertIs(operations.DEVICE['setup_found_report'],store.setup_found_report)
  for op in ('setup_look_set','setup_rescan','setup_found_forget'):
   self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.UNAUDITED); self.assertNotIn(op,admins.ROLE_OPS['auditor'])
  from hubstore import access
  self.assertIn('setup_found_report',access.READ_OPS)
  src=(Path(__file__).resolve().parents[1]/'server.py').read_text(encoding='utf-8')
  line=next(l for l in src.splitlines() if l.startswith('COMPUTER_ONLY='))
  self.assertIn("'setup_found_report'",line)   # an agent's own key may not report for its computer
 def _found_keys(self):
  with store.connect() as c: return set(sf.found_by_key(c,time.time()))

class SetupTestTests(unittest.TestCase):
 """1.145.0 (plan section 2): an owner's Test of a found model, the computer's size, and model-size advice."""
 def setUp(self):
  single(); _clear(); self.addCleanup(_clear); self.addCleanup(lambda: store.setup_look_set(False)); self.t=tag()
  self.k=store.tokens_create(f'Tested {self.t}')['id']; self.other=store.tokens_create(f'Other {self.t}')['id']; _listen(self.k,self.other)
  store.setup_look_set(True); store.setup_found_report(self.k,dict(GPU_REPORT,cpus=16,memory_mb=65536,disk_free_gb=420))
 def test_request_run_and_show(self):
  with self.assertRaises(ValueError): store.setup_test_request(self.k,'ollama','not-listed')   # only a model the computer listed
  with self.assertRaises(ValueError): store.setup_test_request(self.other,'ollama','llama3.1:8b')
  tid=store.setup_test_request(self.k,'ollama','llama3.1:8b')['id']
  self.assertTrue(store.setup_test_request(self.k,'ollama','llama3.1:8b')['already'])   # pressed twice: one test
  self.assertEqual(store.setup_found_report(self.k)['tests'],[dict(id=tid,kind='ollama',port=11434,model='llama3.1:8b')])
  self.assertEqual(store.setup_found_report(self.other)['tests'],[])
  store.setup_found_report(self.other,tested=[dict(id=tid,ok=False,error='not mine')])   # another key cannot answer it
  store.setup_found_report(self.k,tested=[dict(id=tid,ok=True,seconds=2.0,tokens=8,error='',answer='ready')])
  self.assertEqual(store.setup_found_report(self.k)['tests'],[])
  with store.connect() as c: rep=c.execute('SELECT result FROM setup_tests WHERE id=?',(tid,)).fetchone()[0]
  self.assertNotIn('answer',rep)   # the reply text is never kept
  v=store.setup_discovery(); m=next(m for m in v['machines'] if self.k in m['keys'])
  s=m['found_services'][0]; self.assertTrue(s['ready']); self.assertEqual(s['test']['tokens_per_second'],4.0)
  self.assertEqual((m['cpus'],m['memory_mb'],m['found']['disk_free_gb']),(16,65536,420))
  self.assertIn('32B',m['size_advice'])
 def test_pending_cap_and_off(self):
  rep=dict(GPU_REPORT,services=[dict(kind='ollama',port=11434,models=['a','b','c','d'])])
  store.setup_found_report(self.k,rep)
  for x in 'abc': store.setup_test_request(self.k,'ollama',x)
  with self.assertRaises(ValueError): store.setup_test_request(self.k,'ollama','d')
  store.setup_look_set(False)
  with store.connect() as c: self.assertEqual(c.execute('SELECT COUNT(*) FROM setup_tests').fetchone()[0],0)
  with self.assertRaises(ValueError): store.setup_test_request(self.k,'ollama','a')
 def test_free_disk_alone_does_not_unhide(self):
  store.setup_found_forget(self.k,hide=True)
  store.setup_found_report(self.k,dict(GPU_REPORT,cpus=16,memory_mb=65536,disk_free_gb=419))
  with store.connect() as c: self.assertNotIn(self.k,sf.found_by_key(c,time.time()))
 def test_size_advice(self):
  self.assertIn('70B',sd.size_advice(dict(gpu=dict(vram_mb=49152))))
  self.assertIn('7B',sd.size_advice(dict(gpu=dict(vram_mb=8192))))
  self.assertIn('32B',sd.size_advice(dict(gpu=dict(shared=True),memory_mb=65536)))   # Apple silicon: about 60% of memory
  self.assertIn('CPU',sd.size_advice(dict(gpu=None,memory_mb=16384)))
  self.assertIn('no local model',sd.size_advice(dict(gpu=None,memory_mb=4096)))
  self.assertEqual(sd.size_advice(dict(gpu=None,memory_mb=None)),'')
 def test_op_registered(self):
  self.assertIs(operations.ADMIN['setup_test_request'],store.setup_test_request); self.assertNotIn('setup_test_request',operations.UNAUDITED)

def _local_ai():
 import importlib.util
 path=Path(__file__).resolve().parents[1]/'client'/'aihubclient'/'local_ai.py'
 spec=importlib.util.spec_from_file_location('aihub_local_ai_under_test',path); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
 return mod

class LocalAiClientTests(unittest.TestCase):
 """The client side, with no network and no real tools: it asks only its own loopback address, keeps model names only, and looks only when
 the hub says so and agent.json allows it."""
 def setUp(self): self.la=_local_ai()
 def test_only_loopback_and_names_only(self):
  asked=[]
  class R:
   def __init__(s,body): s.body=body
   def __enter__(s): return s
   def __exit__(s,*a): return False
   def read(s,n): return s.body
  def opener_open(self_,req,timeout=None):
   asked.append((req.full_url,timeout))
   if ':11434/' in req.full_url: return R(b'{"models":[{"name":"llama3.1:8b","digest":"abc","size":1}]}')
   if ':1234/' in req.full_url: return R(b'{"data":[{"id":"mistral-small","owned_by":"x"}]}')
   if ':8080/' in req.full_url: return R(b'<html>not a model service</html>')
   raise OSError('refused')
  with mock.patch('urllib.request.OpenerDirector.open',opener_open): out=self.la.services()
  self.assertEqual(out,[dict(kind='ollama',port=11434,models=['llama3.1:8b']),dict(kind='lm-studio',port=1234,models=['mistral-small'])])
  self.assertTrue(all(u.startswith('http://127.0.0.1:') for u,_ in asked)); self.assertTrue(all(t<=1 for _,t in asked))
 def test_gpus_from_tools(self):
  def run(cmd,timeout=6):
   if cmd[0]=='nvidia-smi': return 'NVIDIA GeForce RTX 4090, 24564'
   return None
  with mock.patch.object(self.la,'_run',run), mock.patch.object(self.la.sys,'platform','linux'):
   self.assertEqual(self.la.gpus(),[dict(vendor='nvidia',name='NVIDIA GeForce RTX 4090',memory_mb=24564,shared=False)])
  with mock.patch.object(self.la,'_run',lambda *a,**k: None): self.assertIsNone(self.la.gpu_containers())
  with mock.patch.object(self.la,'_run',lambda *a,**k: '{"runc":{},"nvidia":{}}'): self.assertTrue(self.la.gpu_containers())
 def test_report_asks_first_and_honours_agent_json(self):
  calls=[]
  class Hub:
   conf={}
   def agent_config(s): return s.conf
   def log(s,*a): pass
   def api(s,op,_retries=True,_timeout=60,**a):
    calls.append(a); return dict(look=True,look_now=not a)
  hub=Hub()
  with mock.patch.object(self.la,'look',lambda: dict(gpus=[],services=[])):
   hub.conf={'look_for_ai':False}; self.assertIsNone(self.la.report(hub,force=True)); self.assertEqual(calls,[])
   hub.conf={}; self.assertEqual(self.la.report(hub,force=True),dict(gpus=[],services=[]))
   self.assertEqual(calls,[{},{'found':dict(gpus=[],services=[])}])
   self.assertIsNone(self.la.report(hub)); self.assertEqual(len(calls),2)   # asked just now: not again within 9 minutes
 def test_run_test_only_listed_models_on_loopback(self):
  posted=[]
  with mock.patch.object(self.la,'services',lambda: [dict(kind='ollama',port=11434,models=['llama3.1:8b'])]):
   with mock.patch.object(self.la,'_post',lambda *a,**k: posted.append(a) or {}): r=self.la.run_test('ollama',11434,'qwen:72b')
   self.assertFalse(r['ok']); self.assertIn('nothing is downloaded',r['error']); self.assertEqual(posted,[])
   self.assertFalse(self.la.run_test('ollama',8080,'llama3.1:8b')['ok'])   # only the usual port for that kind
   def post(port,path,body,timeout):
    posted.append((port,path,body)); return dict(response='ready',eval_count=3)
   with mock.patch.object(self.la,'_post',post): r=self.la.run_test('ollama',11434,'llama3.1:8b')
  self.assertTrue(r['ok']); self.assertEqual(r['tokens'],3); self.assertNotIn('ready',repr(r))   # the answer is not passed on
  self.assertEqual(posted[0][2]['options'],dict(num_predict=8)); self.assertEqual(posted[0][2]['prompt'],self.la.TEST_PROMPT)
 def test_report_runs_asked_tests(self):
  calls=[]
  class Hub:
   conf={}
   def agent_config(s): return s.conf
   def log(s,*a): pass
   def api(s,op,_retries=True,_timeout=60,**a):
    calls.append(a); return dict(look=True,look_now=False,tests=[dict(id='st_1',kind='ollama',port=11434,model='m')]) if not a else {}
  hub=Hub()
  with mock.patch.object(self.la,'run_test',lambda k,p,m,**kw: dict(ok=True,seconds=1.0,tokens=4,error='')):
   self.la.report(hub,force=True)
   self.assertEqual(calls[1],dict(tested=[dict(id='st_1',ok=True,seconds=1.0,tokens=4,error='')]))
   calls.clear(); hub.conf={'test_local_ai':False}; self.la.report(hub,force=True)
   self.assertFalse(calls[1]['tested'][0]['ok'])
 def test_hardware(self):
  h=self.la.hardware(); self.assertEqual(set(h),{'cpus','memory_mb','disk_free_gb'})
  self.assertTrue(h['cpus'] is None or h['cpus']>0)
 def test_says_no_install(self):
  src=(Path(__file__).resolve().parents[1]/'client'/'aihubclient'/'local_ai.py').read_text(encoding='utf-8')
  for word in ('pip install','apt-get','apt install','brew ','ollama pull','docker run','docker pull','urlretrieve'): self.assertNotIn(word,src.split('"""',2)[2])


DETAILS=dict(size_bytes=2*1024**3,parameters='3.2B',quantization='Q4_K_M',family='llama',license_name='LLAMA 3.2 COMMUNITY LICENSE',license='LLAMA 3.2 ...')

class SetupModelJobTests(unittest.TestCase):
 """1.147.0 (plan section 2 part 2): models in a computer's own Ollama behind the owner's confirmation, and limits per computer."""
 def setUp(self):
  single(); _clear(); self.addCleanup(_clear); self.addCleanup(lambda: store.setup_look_set(False)); self.t=tag()
  self.k=store.tokens_create(f'Models {self.t}')['id']; self.other=store.tokens_create(f'Other {self.t}')['id']; _listen(self.k,self.other)
  store.setup_look_set(True); store.setup_found_report(self.k,dict(GPU_REPORT,cpus=16,memory_mb=65536,disk_free_gb=100))
 def _details(self,model='llama3.2:3b',details=DETAILS):
  jid=store.setup_model_job(self.k,'details',model)['job']
  self.assertEqual(store.setup_found_report(self.k)['jobs'],[dict(id=jid,action='details',model=model)])
  store.setup_found_report(self.k,jobs_done=[dict(id=jid,state='done',details=details)])
  return jid
 def test_details_then_confirmed_download_then_remove(self):
  for bad in ('', 'LLAMA', 'a b', 'https://x/y', '../x', 'a:b:c'):
   with self.assertRaises(ValueError): store.setup_model_job(self.k,'details',bad)
  with self.assertRaises(ValueError): store.setup_model_job(self.other,'details','llama3.2:3b')   # no Ollama reported there
  jid=self._details()
  self.assertTrue(store.setup_model_job(self.k,'details','llama3.2:3b')['job']!=jid)   # a new press after it finished asks again
  with self.assertRaises(ValueError): store.setup_model_job(job=jid,action='pull')   # no confirm: nothing asked
  pid=store.setup_model_job(job=jid,action='pull',confirm=True)['job']
  self.assertTrue(store.setup_model_job(job=jid,action='pull',confirm=True)['already'])
  ans=store.setup_found_report(self.k)['jobs']; self.assertIn(dict(id=pid,action='pull',model='llama3.2:3b'),ans)
  store.setup_found_report(self.other,jobs_done=[dict(id=pid,state='done')])   # another key cannot finish it
  store.setup_found_report(self.k,jobs_done=[dict(id=pid,state='running',completed=1,total=4)])
  self.assertNotIn(pid,[j['id'] for j in store.setup_found_report(self.k)['jobs']])   # started: not handed out twice
  v=store.setup_discovery(); m=next(m for m in v['machines'] if self.k in m['keys'])
  pj=next(j for j in m['jobs'] if j['id']==pid); self.assertEqual((pj['state'],pj['percent']),('running',25))
  dj=next(j for j in m['jobs'] if j['id']==jid); self.assertEqual(dj['license_name'],'LLAMA 3.2 COMMUNITY LICENSE'); self.assertGreater(dj['memory_mb'],2048)
  with self.assertRaises(ValueError): store.setup_model_job(self.k,'remove','llama3.2:3b',confirm=True)   # still downloading
  store.setup_found_report(self.k,jobs_done=[dict(id=pid,state='done')])
  m=next(m for m in store.setup_discovery()['machines'] if self.k in m['keys'])
  self.assertEqual([x['model'] for x in m['managed']],['llama3.2:3b'])
  with self.assertRaises(ValueError): store.setup_model_job(self.k,'remove','llama3.1:8b',confirm=True)   # pulled by the person: never
  with self.assertRaises(ValueError): store.setup_model_job(self.k,'remove','llama3.2:3b')   # no confirm
  rid=store.setup_model_job(self.k,'remove','llama3.2:3b',confirm=True)['job']
  store.setup_found_report(self.k,jobs_done=[dict(id=rid,state='done')])
  with store.connect() as c: self.assertEqual(c.execute('SELECT COUNT(*) FROM setup_managed WHERE device=?',(self.k,)).fetchone()[0],0)
 def test_download_limits_and_disk(self):
  big=self._details('qwen2.5:72b',dict(DETAILS,size_bytes=47*1024**3))
  with self.assertRaises(ValueError) as e: store.setup_model_job(job=big,action='pull',confirm=True)
  self.assertIn('download limit',str(e.exception))
  store.setup_limits_set(self.k,max_download_gb=200)
  self.assertEqual(store.setup_model_job(job=big,action='pull',confirm=True)['size_gb'],47.0)   # 47 GB and 10 to spare fit in 100 GB free
 def test_disk_margin(self):
  store.setup_found_report(self.k,dict(GPU_REPORT,cpus=16,memory_mb=65536,disk_free_gb=20))
  jid=self._details('mistral:7b',dict(DETAILS,size_bytes=12*1024**3))
  with self.assertRaises(ValueError) as e: store.setup_model_job(job=jid,action='pull',confirm=True)
  self.assertIn('to spare',str(e.exception))
  listed=self._details('llama3.1:8b')
  with self.assertRaises(ValueError): store.setup_model_job(job=listed,action='pull',confirm=True)   # already in Ollama there
  failed=store.setup_model_job(self.k,'details','nope:1')['job']
  store.setup_found_report(self.k,jobs_done=[dict(id=failed,state='done',error='HTTPError: 404',details={})])
  with self.assertRaises(ValueError): store.setup_model_job(job=failed,action='pull',confirm=True)
 def test_pause_quiet_and_limits(self):
  tid=store.setup_test_request(self.k,'ollama','llama3.1:8b')['id']
  jid=store.setup_model_job(self.k,'details','llama3.2:3b')['job']
  out=store.setup_limits_set(self.k,paused=True,quiet_start='22:00',quiet_end='07:00',keep_alive_minutes=5)
  self.assertEqual((out['paused'],out['quiet_start'],out['quiet_end'],out['max_download_gb']),(True,1320,420,sd_models().DEFAULT_MAX_GB))
  a=store.setup_found_report(self.k); self.assertEqual((a['tests'],a['jobs']),([],[]))   # paused: nothing handed out
  self.assertEqual(a['limits']['keep_alive_minutes'],5)
  with self.assertRaises(ValueError): store.setup_model_job(self.k,'details','mistral:7b')
  store.setup_limits_set(self.k)
  a=store.setup_found_report(self.k); self.assertEqual([t['id'] for t in a['tests']],[tid]); self.assertEqual([j['id'] for j in a['jobs']],[jid])
  for bad in (dict(quiet_start='22:00'),dict(quiet_start='25:00',quiet_end='01:00'),dict(keep_alive_minutes=-1),dict(max_download_gb=5000),
              dict(paused='yes'),dict(quiet_start='08:00',quiet_end='08:00')):
   with self.assertRaises(ValueError): store.setup_limits_set(self.k,**bad)
  with self.assertRaises(ValueError): store.setup_limits_set('no-such-computer')
  store.setup_model_job(action='cancel',job=jid)
  with self.assertRaises(ValueError): store.setup_model_job(action='cancel',job=jid)
 def test_silent_download_stops_and_forget_and_off(self):
  jid=self._details(); pid=store.setup_model_job(job=jid,action='pull',confirm=True)['job']
  store.setup_found_report(self.k,jobs_done=[dict(id=pid,state='running')])
  with store.connect() as c: c.execute('UPDATE setup_jobs SET updated=? WHERE id=?',(time.time()-3*3600,pid))
  store.setup_found_report(self.k)
  with store.connect() as c: st,res=c.execute('SELECT state,result FROM setup_jobs WHERE id=?',(pid,)).fetchone()
  self.assertEqual(st,'failed'); self.assertIn('two hours',res)
  store.setup_model_job(self.k,'details','mistral:7b'); store.setup_found_forget(self.k)
  with store.connect() as c: self.assertEqual(c.execute('SELECT COUNT(*) FROM setup_jobs WHERE device=?',(self.k,)).fetchone()[0],0)
  store.setup_look_set(False)
  with self.assertRaises(ValueError): store.setup_model_job(self.k,'details','mistral:7b')
 def test_multi_user_only_own_computers(self):
  with mock.patch('hubstore.board._owners',lambda c,t: False):
   with self.assertRaises(store.Forbidden): store.setup_model_job(self.k,'details','llama3.2:3b')
   with self.assertRaises(store.Forbidden): store.setup_limits_set(self.k,paused=True)
 def test_bad_job_reports_refused(self):
  for bad in ('x',[dict(id=1,state='done')],[dict(id='a',state='odd')],[dict(id=str(i),state='done') for i in range(7)]):
   with self.assertRaises(ValueError): store.setup_found_report(self.k,jobs_done=bad)
 def test_ops_registered_and_audited(self):
  for op in ('setup_model_job','setup_limits_set'):
   self.assertIs(operations.ADMIN[op],getattr(store,op)); self.assertNotIn(op,operations.UNAUDITED)
  self.assertIn('hubstore.setup_models',[m.__name__ for m in store.MODULES])

def sd_models():
 from hubstore import setup_models
 return setup_models

class LocalModelJobClientTests(unittest.TestCase):
 """1.147.0 client side (aihub-1.75.0): model jobs only in this computer's own Ollama, the owner's quiet hours, and agent.json's refusal."""
 def setUp(self): self.la=_local_ai()
 def test_quiet_hours_wrap(self):
  t=lambda h,m: time.mktime((2026,12,16,h,m,0,0,0,-1))
  q=dict(quiet_start=22*60,quiet_end=7*60)
  self.assertTrue(self.la.quiet_now(q,t(23,0))); self.assertTrue(self.la.quiet_now(q,t(6,59))); self.assertFalse(self.la.quiet_now(q,t(7,0)))
  self.assertTrue(self.la.quiet_now(dict(quiet_start=60,quiet_end=120),t(1,30))); self.assertFalse(self.la.quiet_now({},t(1,30)))
 def test_details_read_the_library_only(self):
  asked=[]
  man=json.dumps(dict(config=dict(digest='sha256:'+'a'*64),layers=[dict(mediaType='application/vnd.ollama.image.model',size=2000),
   dict(mediaType='application/vnd.ollama.image.license',digest='sha256:'+'b'*64,size=10)])).encode()
  def reg(path,accept,limit):
   asked.append(path)
   if '/manifests/' in path: return man
   if 'a'*64 in path: return b'{"model_family":"llama","model_type":"3.2B","file_type":"Q4_K_M"}'
   return b'LLAMA 3.2 COMMUNITY LICENSE AGREEMENT\nmore'
  with mock.patch.object(self.la,'_registry',reg): d=self.la.model_details('llama3.2:3b')
  self.assertEqual((d['ok'],d['size_bytes'],d['parameters'],d['quantization']),(True,2010,'3.2B','Q4_K_M'))   # every layer counts toward the download
  self.assertEqual(d['license_name'],'LLAMA 3.2 COMMUNITY LICENSE AGREEMENT'); self.assertEqual(asked[0],'/v2/library/llama3.2/manifests/3b')
  self.assertFalse(self.la.model_details('../etc')['ok'])
  self.assertTrue(self.la.REGISTRY.startswith('https://'))
 def test_jobs_follow_agent_json_and_pull_in_the_background(self):
  out=self.la.do_jobs([dict(id='sj_1',action='pull',model='llama3.2:3b')],{'manage_local_models':False})
  self.assertEqual(out[0]['state'],'failed'); self.assertIn('manage_local_models',out[0]['error'])
  started=[]
  with mock.patch.object(self.la,'services',lambda: [dict(kind='ollama',port=11434,models=[])]), \
       mock.patch.object(self.la.threading,'Thread',lambda target,args,**k: type('T',(),{'start':lambda s: started.append(args)})()):
   out=self.la.do_jobs([dict(id='sj_2',action='pull',model='llama3.2:3b')],{})
   self.la.do_jobs([dict(id='sj_2',action='pull',model='llama3.2:3b')],{})   # handed out twice: one download
  self.assertEqual(started,[('sj_2','llama3.2:3b')]); self.assertEqual(out,[dict(id='sj_2',state='running',error='',completed=None,total=None)])
 def test_pull_reads_progress_from_its_own_ollama(self):
  class R:
   def __enter__(s): return s
   def __exit__(s,*a): return False
   def __iter__(s): return iter([b'{"status":"pulling","total":100,"completed":40}\n',b'{"status":"success"}\n'])
  urls=[]
  def opener_open(self_,req,timeout=None): urls.append(req.full_url); return R()
  self.la._PULLS['sj_3']=dict(model='m',state='running',completed=None,total=None,error='')
  with mock.patch('urllib.request.OpenerDirector.open',opener_open): self.la._pull('sj_3','m')
  self.assertEqual(urls,['http://127.0.0.1:11434/api/pull']); self.assertEqual(self.la._PULLS['sj_3']['state'],'done')
  self.assertEqual(self.la._PULLS['sj_3']['total'],100)
 def test_report_holds_in_quiet_hours(self):
  calls=[]
  class Hub:
   conf={}
   def agent_config(s): return s.conf
   def log(s,*a): pass
   def api(s,op,_retries=True,_timeout=60,**a):
    calls.append(a); return dict(look=True,look_now=False,tests=[dict(id='st_1',kind='ollama',port=11434,model='m')],
     jobs=[dict(id='sj_1',action='details',model='m')],limits=dict(paused=False,quiet_start=0,quiet_end=1439)) if not a else {}
  ran=[]
  with mock.patch.object(self.la,'quiet_now',lambda l: True), mock.patch.object(self.la,'run_test',lambda *a,**k: ran.append(a)), \
       mock.patch.object(self.la,'model_details',lambda m: ran.append(m)):
   self.la.report(Hub(),force=True)
  self.assertEqual((ran,calls),([],[{}]))
