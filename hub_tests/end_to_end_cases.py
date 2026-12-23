"""One live hub server shared by the end-to-end tests (mixin tests are copied onto EndToEnd in test_hub.py)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

class EndToEnd(unittest.TestCase):
 """The real client against the real ASGI app over HTTP, with nginx's /remote/ -> /api/ rewrite in front."""
 lifespan='auto'
 @classmethod
 def setUpClass(cls):
  import uvicorn, server
  from starlette.responses import Response
  cls.log=[]; cls.block_blob_get=False
  async def remote(scope,receive,send):
   if scope['type']=='http':
    if scope['path'].startswith('/remote/'): scope=dict(scope,path='/api/'+scope['path'][8:],raw_path=('/api/'+scope['path'][8:]).encode())
    cls.log.append((scope['method'],scope['path']))
    if cls.block_blob_get and scope['method']=='GET' and scope['path'].startswith('/api/blob/'): return await Response(status_code=403)(scope,receive,send)
   await server.app(scope,receive,send)
  cls.server=server; cls.uv=uvicorn.Server(uvicorn.Config(remote,host='127.0.0.1',port=0,log_level='warning',lifespan=cls.lifespan))   # the MCP part starts once in a process, so a second class in the same worker goes without
  cls.thread=threading.Thread(target=cls.uv.run,daemon=True); cls.thread.start()
  while not (cls.uv.started and cls.uv.servers and cls.uv.servers[0].sockets): time.sleep(0.02)
  cls.port=cls.uv.servers[0].sockets[0].getsockname()[1]
 @classmethod
 def tearDownClass(cls): cls.uv.should_exit=True; cls.thread.join(10)
 def setUp(self):
  token=store.tokens_create('e2e')['token']; Path(os.environ['AIHUB_CONFIG']).write_text(json.dumps({'url':f'http://127.0.0.1:{self.port}','token':token}))
  self.project=store.create_project('E2E')['id']; self.log.clear(); EndToEnd.block_blob_get=False
  self.a,self.b=Path(tempfile.mkdtemp()),Path(tempfile.mkdtemp())
  for r in (self.a,self.b): client.save(r/'.aihub'/'state.json',{'project':self.project,'revision':0,'manifest':{}})
 def calls(self,method,prefix): return [p for m,p in self.log if m==method and p.startswith(prefix)]
 def files(self):
  data={'big1.bin':os.urandom(3*1024*1024+7),'big2.bin':os.urandom(5*1024*1024),'small.txt':b'tiny','dir/ünï.json':b'{}'}
  for n,d in data.items(): (self.a/n).parent.mkdir(parents=True,exist_ok=True); (self.a/n).write_bytes(d)
  return data
 def test_large_files_are_staged_then_pulled_by_streaming(self):
  data=self.files(); client.push(self.a,'big push')
  self.assertEqual(len(self.calls('PUT','/api/blob/')),2)  # only the two large files go separately; small ones ride inline
  client.pull(self.b)
  for n,d in data.items(): self.assertEqual((self.b/n).read_bytes(),d,n)
  self.assertEqual(len(self.calls('GET','/api/blob/')),4); self.assertFalse((self.b/'.aihub'/'staging').exists())
  self.assertIn(('POST','/api/rpc'),self.log)
 def test_interrupted_push_resumes_without_resending_finished_files(self):
  data=self.files(); real=client._put_blob; seen=[]
  def flaky(cfg,path,h,timeout,project=''):
   seen.append(path.name)
   if len(seen)==2: raise client.TransientError('connection reset')  # second large file fails every time it is tried
   if len(seen)>2 and path.name==seen[1]: raise client.TransientError('connection reset')
   return real(cfg,path,h,timeout,project)
  client._put_blob=flaky
  try:
   with self.assertRaises(RuntimeError): client.push(self.a,'will fail')
  finally: client._put_blob=real
  self.assertTrue((self.a/'.aihub'/'pending.json').exists()); self.assertEqual(store.get_project(self.project)['revision'],0)
  self.log.clear()
  with client.Lock(self.a): client.finish_pending(self.a,client.load(self.a/'.aihub'/'state.json'))
  self.assertEqual(len(self.calls('PUT','/api/blob/')),1)  # the file that already arrived is not sent again
  client.pull(self.b); self.assertEqual((self.b/'big1.bin').read_bytes(),data['big1.bin']); self.assertEqual((self.b/'big2.bin').read_bytes(),data['big2.bin'])
 def test_push_without_file_changes_saves_nothing_unless_allowed(self):
  self.files(); client.push(self.a,'first'); rev=store.get_project(self.project)['revision']
  client.push(self.a,'chat reply that changed no files'); self.assertEqual(store.get_project(self.project)['revision'],rev)
  client.push(self.a,'explicit empty checkpoint',allow_empty=True); self.assertEqual(store.get_project(self.project)['revision'],rev+1)
 def test_changed_large_file_only_uploads_the_new_version(self):
  self.files(); client.push(self.a,'first'); (self.a/'big2.bin').write_bytes(os.urandom(2*1024*1024)); self.log.clear(); client.push(self.a,'second')
  self.assertEqual(len(self.calls('PUT','/api/blob/')),1)
 def test_file_edited_between_scan_and_upload_is_rejected(self):
  self.files(); real=client._put_blob; edited=[]
  def edit_then_send(cfg,path,h,timeout,project=''):
   if not edited: edited.append(1); path.write_bytes(os.urandom(2*1024*1024))
   return real(cfg,path,h,timeout,project)
  client._put_blob=edit_then_send
  try:
   with self.assertRaisesRegex(RuntimeError,'File changed during push'): client.push(self.a,'racy')
  finally: client._put_blob=real
 def test_older_hub_without_blob_endpoints_still_works(self):
  ops=dict(self.server.OPS); self.server.OPS.pop('blobs_missing'); EndToEnd.block_blob_get=True; client._NO_ARG.clear()
  orig=store.get_project; store_read=store.read_file
  def old_get_project(project_id,revision=None): return orig(project_id,revision)  # signature of the previous release
  def old_read_file(project_id,path,revision=None): return store_read(project_id,path,revision)
  self.server.OPS['get_project']=old_get_project; self.server.OPS['read_file']=old_read_file
  try:
   data=self.files(); client.push(self.a,'legacy push'); client.pull(self.b)
   for n,d in data.items(): self.assertEqual((self.b/n).read_bytes(),d,n)
   self.assertEqual(self.calls('PUT','/api/blob/'),[])
  finally: self.server.OPS.update(ops); client._NO_ARG.clear()
class AgentTests:
 """A home device applies hub updates by itself and runs only the commands its own agent.json defines."""
 def agent_setup(self):
  self.conf=Path(tempfile.mkdtemp())/'agent.json'; client.AGENT_CONFIG=self.conf; self.addCleanup(setattr,client,'AGENT_CONFIG',Path(os.environ['AIHUB_CONFIG']).with_name('agent.json'))
  self.device=client.api('device_register',info=client.device_info())['id']
  self.marker=[client.shlex.join([sys.executable,'-c','open("after.txt","a").write("x")'])]
 def push_from_a(self,text,summary='update'):
  (self.a/'note.txt').write_text(text); client.push(self.a,summary)
 def last(self,kind): return [t for t in store.tasks_list(self.project,self.device) if t['kind']==kind][0]
 def test_home_device_syncs_and_runs_its_after_pull_command(self):
  self.agent_setup()
  client.link(self.b,self.marker,['mark='+client.shlex.join([sys.executable,'-c','open("action.txt","w").write("ok")'])])
  self.assertEqual(store.homes_list(self.project),[{'project':self.project,'device':self.device}])
  self.push_from_a('v1'); client.agent(once=True)
  self.assertEqual((self.b/'note.txt').read_text(),'v1'); self.assertEqual((self.b/'after.txt').read_text(),'x')
  t=self.last('sync'); self.assertEqual(t['status'],'done'); self.assertIn('Pulled revision 0 -> 1',t['result'])
  client.agent(once=True); self.assertEqual((self.b/'after.txt').read_text(),'x')  # nothing new: nothing re-run
  store.task_create(self.project,self.device,'run','mark'); client.agent(once=True)
  self.assertEqual((self.b/'action.txt').read_text(),'ok'); self.assertEqual(self.last('run')['status'],'done')
 def test_hub_cannot_make_a_device_run_anything_it_did_not_configure(self):
  self.agent_setup()
  client.link(self.b,[],[])
  store.task_create(self.project,self.device,'run','deploy'); client.agent(once=True)
  t=self.last('run'); self.assertEqual(t['status'],'skipped'); self.assertIn('not defined',t['result'])
  other=store.create_project('unlinked')['id']; store.task_create(other,self.device,'sync'); client.agent(once=True)
  self.assertEqual(store.tasks_list(other)[0]['status'],'skipped')
 def test_failed_commands_and_local_edits_are_reported_not_forced(self):
  self.agent_setup()
  client.link(self.b,[client.shlex.join([sys.executable,'-c','import sys; print("nope"); sys.exit(3)'])],[])
  self.push_from_a('v1'); client.agent(once=True)
  t=self.last('sync'); self.assertEqual(t['status'],'failed'); self.assertIn('exit status 3',t['result']); self.assertIn('nope',t['result'])
  (self.b/'note.txt').write_text('local edit'); self.push_from_a('v2'); client.agent(once=True)
  t=self.last('sync'); self.assertEqual(t['status'],'failed'); self.assertIn('Local edits would be overwritten',t['result']); self.assertEqual((self.b/'note.txt').read_text(),'local edit')
 def test_unlink_stops_automatic_sync(self):
  self.agent_setup()
  client.link(self.b,[],[]); client.unlink(self.b); self.assertEqual(store.homes_list(self.project),[]); self.push_from_a('v1'); client.agent(once=True)
  self.assertFalse((self.b/'note.txt').exists())
 def test_client_sends_a_stable_fingerprint_the_hub_binds_to(self):
  self.agent_setup()
  fp=client.fingerprint(); self.assertRegex(fp,'^[0-9a-f]{64}$'); self.assertEqual(fp,client.fingerprint())
  me=[d for d in store.tokens_list() if d['id']==self.device][0]; self.assertTrue(me['bound']); self.assertEqual(me['fingerprint'],fp[:12]); self.assertEqual(me['info']['hostname'],socket.gethostname())
  self.assertNotIn(fp,json.dumps(me))
  real=client.fingerprint
  client.fingerprint=lambda:sha(b'another machine')
  try:
   with self.assertRaises(RuntimeError) as cm: client.api('list_projects',_retries=False)
  finally: client.fingerprint=real
  self.assertIn('another computer',str(cm.exception))

 def test_client_enrolls_under_its_computer_and_is_prompted_until_then(self):
  self.agent_setup(); pc='pc-'+client.fingerprint()[:12]; cfg=client.load(client.CONFIG); cfg.pop('enrolled',None); cfg.pop('integrations',None); client.save(client.CONFIG,cfg)
  self.assertIn('enroll',client.api('device_register',info=client.device_info())['notice'])
  with unittest.mock.patch.object(client,'log') as said, unittest.mock.patch.object(client.sys,'stdin',None): client.enroll_prompt()
  self.assertIn('enroll',said.call_args[0][0])
  with unittest.mock.patch.object(client,'detected_agents',lambda:['claude','codex']): r=client.enroll('claude')
  self.assertEqual((r['computer']['id'],r['enrolled']),(pc,True)); self.assertEqual((client.load(client.CONFIG)['enrolled'],client.load(client.CONFIG)['integrations']),(client.ENROLL_REV,['claude']))
  me=[c for g in client.api('computers_list') if g['id']==pc for c in g['clients'] if c['id']==self.device][0]
  self.assertEqual((me['agent'],me['agents'],me['client'],me['enrolled']),('claude',['claude','codex'],client.CLIENT,True))
  with unittest.mock.patch.object(client,'log') as said: client.enroll_prompt()
  said.assert_not_called(); self.assertNotIn('notice',client.api('device_register',info=client.device_info()))
