"""The try-it demo hub (hubstore/demo.py, docs/demo-hub.md, 1.125.0): its own folder only (a real hub's folder is refused, never wiped),
the nightly reset at start and its timing, the sample data, the visitor's list of calls (nothing that reaches outside, holds a key or a
secret, or changes the hub's settings), the Guard and rpc for a visitor, write caps, and no connections out."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import demo
__all__=['DemoFolderTests','DemoVisitorTests']
DAY=86400
def at(h,m=0,day=15):   # a Unix time on Dec <day> 2026, UTC
 import datetime
 return datetime.datetime(2026,12,day,h,m,tzinfo=datetime.timezone.utc).timestamp()
class demo_on:
 def __init__(self,**env): self.env={'AI_DEMO':'1',**env}
 def __enter__(self):
  self.old={k:os.environ.get(k) for k in self.env}; os.environ.update(self.env); demo._forget(); return self
 def __exit__(self,*a):
  for k,v in self.old.items():
   if v is None: os.environ.pop(k,None)
   else: os.environ[k]=v
  demo._forget()
@unittest.skipIf(os.environ.get('AIHUB_TEST_POSTGRES'),'the demo hub keeps its data in SQLite and says so (docs/demo-hub.md)')
class DemoFolderTests(unittest.TestCase):
 def folder(self): return Path(tempfile.mkdtemp())
 def test_off_does_nothing_and_on_refuses_a_real_hubs_folder(self):
  d=self.folder(); (d/'hub.sqlite3').write_text('real')
  self.assertIsNone(demo.prepare_at_start(d,outbound=False))
  with demo_on():
   with self.assertRaisesRegex(RuntimeError,'not a demo'): demo.prepare_at_start(d,outbound=False)
  self.assertEqual((d/'hub.sqlite3').read_text(),'real'); self.assertFalse((d/demo.MARKER).exists())
 def test_new_kept_and_reset_at_the_set_time_keeping_the_marker(self):
  d=self.folder()
  with demo_on(AI_DEMO_RESET_AT='09:00'):
   self.assertEqual(demo.prepare_at_start(d,now=at(10),outbound=False),'new')
   (d/'hub.sqlite3').write_text('day one'); (d/'backups').mkdir(); (d/'backups'/'b.sqlite3').write_text('x'); (d/'lost+found').mkdir()
   self.assertEqual(demo.prepare_at_start(d,now=at(23),outbound=False),'kept')   # same day, before the next 09:00
   self.assertEqual(demo.prepare_at_start(d,now=at(8,59,16),outbound=False),'kept')
   self.assertEqual(demo.prepare_at_start(d,now=at(9,1,16),outbound=False),'reset')
   self.assertEqual(sorted(p.name for p in d.iterdir()),sorted([demo.MARKER,'lost+found']))
   m=json.loads((d/demo.MARKER).read_text()); self.assertEqual((m['resets'],m['seeded']),(1,False))
   self.assertEqual(demo.prepare_at_start(d,now=at(12,0,16),outbound=False),'kept')
   demo.reset_now(d); self.assertEqual(demo.prepare_at_start(d,now=at(12,5,16),outbound=False),'reset')
 def test_reset_times_and_bad_settings(self):
  with demo_on(AI_DEMO_RESET_AT='09:30'):
   self.assertEqual(demo.last_reset(at(10)),at(9,30)); self.assertEqual(demo.last_reset(at(9)),at(9,30,14)); self.assertEqual(demo.next_reset(at(10)),at(9,30,16))
  for bad in ('25:00','9','nine','09:60'):
   with demo_on(AI_DEMO_RESET_AT=bad), self.assertRaisesRegex(RuntimeError,'AI_DEMO_RESET_AT'): demo.prepare_at_start(self.folder(),outbound=False)
  with demo_on(), unittest.mock.patch.object(demo,'DB_URL','postgres://x'), self.assertRaisesRegex(RuntimeError,'SQLite'): demo.prepare_at_start(self.folder(),outbound=False)
 def test_the_reset_loop_stops_the_hub_at_the_reset_time(self):
  with demo_on(AI_DEMO_RESET_AT='09:00'):
   now=[at(8,59)]; codes=[]
   class Stop:
    def is_set(self): return bool(codes)
    def wait(self,t): now[0]+=t
   demo.reset_loop(Stop(),exit=codes.append,clock=lambda:now[0])
   self.assertEqual(codes,[demo.EXIT_CODE]); self.assertGreaterEqual(now[0],at(9))
 def test_no_connections_out_but_loopback(self):
  import socket as s
  demo.block_outbound()
  try:
   self.assertTrue(demo.outbound_blocked())
   for addr in (('93.184.216.34',443),('example.com',80),('10.0.0.5',5432)):
    with s.socket() as sock, self.assertRaises(demo.OutboundBlocked): sock.connect(addr)
    with s.socket() as sock: self.assertEqual(sock.connect_ex(addr),111)
   srv=s.socket(); srv.bind(('127.0.0.1',0)); srv.listen(1)
   with s.socket() as sock: sock.connect(srv.getsockname())   # loopback still works
   srv.close()
  finally: demo.allow_outbound()
  self.assertFalse(demo.outbound_blocked())
 def test_the_sample_data(self):
  d=self.folder()
  with demo_on():
   self.assertIsNone(demo.seed_if_needed(d))   # no marker: not a demo folder
   demo.prepare_at_start(d,outbound=False)
   with unittest.mock.patch.object(store,'create_project',wraps=store.create_project) as made, unittest.mock.patch.object(store,'hub_identity_set') as named:
    out=demo.seed_if_needed(d)   # the hub's name is left alone here: every test shares one database
   self.assertEqual(made.call_count,3); self.assertFalse({'skill_error','board_errors','scratchpad_error','impact_error'}&set(out),out)
   self.assertTrue(json.loads((d/demo.MARKER).read_text())['seeded']); self.assertIsNone(demo.seed_if_needed(d))   # once per reset
  w=store.get_project(out['weather'],history=False); self.assertEqual(w['revision'],3)
  page=base64.b64decode(store.read_file(out['weather'],'app.js')['content_base64']).decode(); self.assertIn('Green Bay',page)
  self.assertEqual(store.get_project(out['invoice'],history=False)['revision'],2)
  self.assertTrue(any(m['name']=='Units' for m in store.memory_search(out['weather'],'Celsius')))
  named.assert_called_once_with(name=demo.NAME)
  self.assertIsNone(demo.seed_if_needed(d))   # demo mode off: nothing
class DemoVisitorTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app,base_url='https://hub.test')
  cls.web={'X-AI-Request':'1','Origin':'https://hub.test'}
 def rpc(self,op,headers=None,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=self.web if headers is None else headers)
 def test_the_visitor_list_names_real_calls_and_nothing_that_reaches_out_or_holds_secrets(self):
  from hubweb import operations
  allowed=operations.OPS|operations.ADMIN
  self.assertEqual(demo.VISITOR_OPS-set(allowed),set())
  self.assertFalse(demo.VISITOR_READS&demo.VISITOR_WRITES)
  never=('tokens_','login_','hub_secrets','project_secrets','notify_','webhook','offsite_','audit_','git_link_set','peer_','plugin_install','update_','handoff_send',
         'prompt_handoff','backup','sso_','scim_','admin_','person_','people_','access_','guardrail','key_','keys_','chat_','tracker_','share_link','approval_','break_glass',
         'routine','widget_save','widget_share','hub_identity_set','portal_look_set','hub_mode','board_run_now','board_task_reply','memory_delete','project_delete',
         'project_archive','project_member_set','task_create','lock_break','agent_key','connector','device_code','atrest','legal_hold','storage_quota','skill_import_git')
  for op in demo.VISITOR_OPS:
   self.assertNotIn('delete',op)
   for bad in never: self.assertFalse(op.startswith(bad),f'{op} is on the demo visitor list but starts with {bad}')
  self.assertTrue({'portal_whoami','list_projects','read_file','checkpoint','patch_files','demo_info','board_list'}<=demo.VISITOR_OPS)
  self.assertIn('demo_info',operations.OPS); self.assertIn('demo_info',store.READ_OPS)
 def test_off_nothing_changes(self):
  r=self.http.get('/'); self.assertEqual(r.status_code,401)   # a hub without the demo: no key, no portal
  self.assertEqual(self.rpc('demo_info',headers={**self.web,'Authorization':'Bearer web-secret'}).json(),{'demo':False})
 def test_a_visitor_gets_the_portal_and_only_the_demo_calls(self):
  p=store.create_project('Demo visit '+tag())['id']; save(p,{'a.txt':'one\n'},'first')
  with demo_on():
   self.assertEqual(self.http.get('/').status_code,200)
   for path in ('/oauth/portal','/oauth/setup','/me','/api/offsite/x','/scim/v2/Users','/.well-known/oauth-authorization-server'):
    self.assertEqual(self.http.get(path).status_code,404,path)
   self.assertEqual(self.http.post('/mcp',json={}).status_code,403)
   self.assertEqual(self.http.put('/api/blob/'+'0'*64,content=b'x',headers=self.web).status_code,403)
   w=self.rpc('portal_whoami').json(); self.assertEqual((w['role'],w['demo'],w['hub_account']),('demo',True,False)); self.assertIn('checkpoint',w['ops']); self.assertNotIn('tokens_create',w['ops'])
   info=self.rpc('demo_info').json(); self.assertTrue(info['demo']); self.assertIn('nightly',info['notice'].replace('every night','nightly'))
   self.assertEqual(self.rpc('read_file',project_id=p,path='a.txt').status_code,200)
   r=self.rpc('patch_files',project_id=p,base_revision=1,summary='visitor edit',edits=[{'path':'a.txt','old':'one','new':'two'}]); self.assertEqual(r.status_code,200,r.text)
   self.assertEqual(r.json()['revision'],2)
   for op,args in (('tokens_create',{'label':'x'}),('hub_secrets_get',{}),('notify_configure',{}),('webhook_add',{'url':'https://example.com'}),('project_delete',{'project_id':p}),
                   ('audit_list',{}),('hub_identity_set',{'name':'Mine'}),('login_status',{}),('handoff_send',{}),('memory_delete',{'project_id':p,'name':'x'}),('no_such_op',{})):
    r=self.rpc(op,**args); self.assertEqual(r.status_code,403,op); self.assertIn(demo.REFUSED,r.json()['error'])
   self.assertEqual(self.http.post('/api/rpc',json={'op':'list_projects','args':{}},headers={'X-AI-Request':'1','Origin':'https://evil.test'}).status_code,403)   # still only from the portal's own page
   big=self.rpc('checkpoint',project_id=p,base_revision=2,summary='big',files={'b.bin':enc(os.urandom(1<<20))}); self.assertEqual(big.status_code,413)
   self.assertEqual(self.http.get('/',headers={'Authorization':'Bearer web-secret'}).status_code,200)   # the operator's web token is still the hub's own account
   self.assertEqual(self.rpc('tokens_list',headers={**self.web,'Authorization':'Bearer web-secret'}).status_code,200)
  self.assertEqual(store.get_project(p,history=False)['revision'],2)
 def test_write_caps(self):
  with demo_on(AI_DEMO_WRITES_PER_HOUR='2',AI_DEMO_BYTES_PER_DAY='100000',AI_DEMO_MAX_PROJECTS='1000000'):
   self.assertEqual(demo.visitor_refusal('checkpoint',10,'1.2.3.4',now=at(10)),'')
   self.assertEqual(demo.visitor_refusal('list_projects',10,'1.2.3.4',now=at(10)),'')   # reads are never counted
   self.assertEqual(demo.visitor_refusal('checkpoint',10,'1.2.3.4',now=at(10,1)),'')
   self.assertIn('Too many',demo.visitor_refusal('checkpoint',10,'1.2.3.4',now=at(10,2)))
   self.assertEqual(demo.visitor_refusal('checkpoint',10,'1.2.3.4',now=at(11,5)),'')   # an hour later
   self.assertIn('taken all',demo.visitor_refusal('checkpoint',99990,'5.6.7.8',now=at(11,6)))
   self.assertEqual(demo.visitor_refusal('checkpoint',10,'5.6.7.8',now=at(1,0,16)),'')   # a new day
   r=self.rpc('memory_save',project_id='',name='x',body='y',hub_wide=True); self.assertEqual(r.status_code,200,r.text)
   r=self.rpc('memory_save',project_id='',name='x2',body='y',hub_wide=True); self.assertEqual(r.status_code,200,r.text)
   r=self.rpc('memory_save',project_id='',name='x3',body='y',hub_wide=True); self.assertEqual(r.status_code,429)
  with demo_on(AI_DEMO_MAX_PROJECTS='0'):
   self.assertIn('projects',demo.visitor_refusal('create_project',10,'9.9.9.9'))
