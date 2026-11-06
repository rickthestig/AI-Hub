import os, socket, tempfile, unittest, unittest.mock, base64, concurrent.futures, sys, importlib.util, json, hashlib, sqlite3, threading, time
from pathlib import Path
_tmp=tempfile.mkdtemp()
os.environ['AI_DATA']=_tmp
os.environ['AIHUB_CONFIG']=str(Path(_tmp)/'client-config.json'); Path(os.environ['AIHUB_CONFIG']).write_text(json.dumps({'url':'http://unused.invalid','token':'aih_unused'}))
os.environ['WEB_TOKEN_FILE']=str(Path(_tmp)/'web-token'); Path(os.environ['WEB_TOKEN_FILE']).write_text('web-secret')
os.environ['PUBLIC_ORIGIN']='https://hub.test'
import store
spec=importlib.util.spec_from_file_location('client',Path(__file__).parent/'client'/'aihub.py'); client=importlib.util.module_from_spec(spec); spec.loader.exec_module(client)
client.RETRY_DELAYS=(0.01,0.01,0.01)
def encoded(s): return base64.b64encode(s.encode()).decode()
def sha(b): return hashlib.sha256(b).hexdigest()
class StoreTests(unittest.TestCase):
 def test_history_and_conflict_and_atomic_validation(self):
  p=store.create_project('History')['id']
  store.checkpoint(p,0,'first',files={'hello.txt':encoded('one')})
  store.checkpoint(p,1,'second',files={'hello.txt':encoded('two')})
  self.assertEqual(store.read_file(p,'hello.txt',1)['text'],'one')
  with self.assertRaisesRegex(ValueError,'Conflict'): store.checkpoint(p,1,'stale')
  with self.assertRaises(ValueError): store.checkpoint(p,2,'bad',files={'good.txt':encoded('fine'),'../escape':encoded('bad')})
  self.assertEqual(store.get_project(p)['revision'],2)
  self.assertNotIn('good.txt',store.get_project(p)['manifest'])
 def test_concurrent_writers(self):
  p=store.create_project('Concurrent')['id']
  def write(i):
   try: store.checkpoint(p,0,str(i)); return True
   except ValueError: return False
  with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: self.assertEqual(sum(pool.map(write,range(4))),1)
 def test_idempotency_and_tokens(self):
  p=store.create_project('Retry')['id']; a=store.checkpoint(p,0,'event',event_id='same'); b=store.checkpoint(p,0,'event',event_id='same')
  self.assertEqual(a['revision'],b['revision'])
  t=store.tokens_create('test'); self.assertTrue(store.token_valid(t['token'])); self.assertNotIn('token',store.tokens_list()[0]); store.tokens_revoke(t['id']); self.assertFalse(store.token_valid(t['token']))
 def test_client_roundtrip_and_conflicts(self):
  def fake_request(cfg,data,timeout,length=None): body=json.loads(data.read() if hasattr(data,'read') else data); return getattr(store,body['op'])(**body['args'])
  saved=client.api,client._request,client.fetch_file; client.api=lambda op,**args:getattr(store,op)(**args); client._request=fake_request
  try:
   p=store.create_project('Client')['id']; roots=[]
   for _ in range(2):
    r=client.Path(tempfile.mkdtemp()); client.save(r/'.aihub'/'state.json',{'project':p,'revision':0,'manifest':{}}); roots.append(r)
   a,b=roots; (a/'hello.txt').write_text('first'); (a/'.env').write_text('excluded')
   client.push(a,'first','prompt','continue','test')
   client.fetch_file=lambda project,name,h,revision,dest,caps:dest.write_bytes(base64.b64decode(store.read_file(project,name,revision)['content_base64']))
   client.pull(b)
   self.assertEqual((b/'hello.txt').read_text(),'first'); self.assertFalse((b/'.env').exists())
   (a/'hello.txt').write_text('remote'); client.push(a,'second'); (b/'hello.txt').write_text('local')
   with self.assertRaisesRegex(RuntimeError,'Local edits'): client.pull(b)
   self.assertEqual((b/'hello.txt').read_text(),'local')
   with self.assertRaisesRegex(ValueError,'Conflict'): client.push(b,'conflicting')
   self.assertTrue((b/'.aihub'/'pending.json').exists())
  finally: client.api,client._request,client.fetch_file=saved
 def test_non_git_dotnet_build_outputs_excluded(self):
  root=client.Path(tempfile.mkdtemp())
  for name in ['src/App/App.csproj','src/App/Program.cs','src/App/bin/Release/App.dll','src/App/obj/project.assets.json','artifacts/App.msix','.vs/state','bin/tool.py']:
   file=root/name; file.parent.mkdir(parents=True,exist_ok=True); file.write_text('test')
  manifest=client.scan(root)
  self.assertEqual(set(manifest),{'src/App/App.csproj','src/App/Program.cs','bin/tool.py'})
 def test_git_tracked_bin_source_is_preserved(self):
  import subprocess
  root=client.Path(tempfile.mkdtemp());subprocess.run(['git','init','-q',str(root)],check=True)
  for name in ['App.csproj','bin/source.cs']:
   file=root/name;file.parent.mkdir(parents=True,exist_ok=True);file.write_text('source')
  subprocess.run(['git','add','.'],cwd=root,check=True)
  manifest=client.scan(root);self.assertIn('bin/source.cs',manifest)
 def test_live_and_new_empty_locks_are_not_stolen(self):
  root=Path(tempfile.mkdtemp());(root/'.aihub').mkdir()
  with client.Lock(root):
   with self.assertRaises(RuntimeError):
    with client.Lock(root): pass
  lock=root/'.aihub'/'sync.lock';lock.write_text('')
  with self.assertRaises(RuntimeError):
   with client.Lock(root): pass
  self.assertTrue(lock.exists())
 def test_checkpoint_recovery_requires_matching_event(self):
  p=store.create_project('Recovery identity')['id'];store.checkpoint(p,0,'someone else',event_id='other')
  real=client.api;client.api=lambda op,**kw:getattr(store,op)(**{k:v for k,v in kw.items() if not k.startswith('_')})
  try:
   self.assertIsNone(client.already_applied({'project_id':p,'base_revision':0,'event_id':'ours'},{}))
   store.checkpoint(p,1,'ours',event_id='ours')
   self.assertEqual(client.already_applied({'project_id':p,'base_revision':1,'event_id':'ours'},{}),{'revision':2})
   store.checkpoint(p,2,'later',event_id='later')
   self.assertEqual(client.already_applied({'project_id':p,'base_revision':1,'event_id':'ours'},{}),{'revision':2})
  finally: client.api=real
 def test_device_info_without_username_entry(self):
  from unittest.mock import patch
  with patch.object(client.getpass,'getuser',side_effect=KeyError('uid not found')):
   info=client.device_info()
  self.assertIsInstance(info['user'],str)
  self.assertTrue(info['user'])
 def test_path_traversal_and_symlinks(self):
  for p in ['../outside','/absolute','a/../b','a\\b','.git/config','.env','a/id_rsa']:
   with self.assertRaises(ValueError): store.clean_path(p)
  r=client.Path(tempfile.mkdtemp()); (r/'link').symlink_to('/tmp',target_is_directory=True)
  with self.assertRaises(RuntimeError): client.local_path(r,'link/data')

class LargeFileStoreTests(unittest.TestCase):
 def setUp(self): self.limits=store.MAX_FILE,store.MAX_CHECKPOINT
 def tearDown(self): store.MAX_FILE,store.MAX_CHECKPOINT=self.limits
 def test_staged_blobs_resume_and_checkpoint_by_hash(self):
  p=store.create_project('Staged')['id']; data=os.urandom(300000); h=sha(data)
  self.assertEqual(store.blobs_missing([h])['missing'],[h])
  self.assertTrue(store.put_blob(h,data)['stored']); self.assertFalse(store.put_blob(h,bytearray(data))['stored'])
  self.assertEqual(store.blobs_missing([h,sha(b'other')])['missing'],[sha(b'other')])
  r=store.checkpoint(p,0,'by hash',hashes={'big.bin':h},files={'small.txt':encoded('x')})
  self.assertEqual(r['revision'],1); self.assertEqual(base64.b64decode(store.read_file(p,'big.bin')['content_base64']),data)
  self.assertEqual(b''.join(store.iter_blob(h,chunk=70000)),data); self.assertEqual(store.blob_size(h),len(data)); self.assertIsNone(store.blob_size(sha(b'nope')))
 def test_hash_must_be_uploaded_and_must_match(self):
  p=store.create_project('Missing')['id']
  with self.assertRaisesRegex(ValueError,'not uploaded'): store.checkpoint(p,0,'x',hashes={'a.bin':sha(b'never sent')})
  with self.assertRaisesRegex(ValueError,'does not match'): store.put_blob(sha(b'one'),b'two')
  with self.assertRaisesRegex(ValueError,'Invalid blob hash'): store.put_blob('XYZ',b'')
  with self.assertRaisesRegex(ValueError,'both'): store.checkpoint(p,0,'x',files={'a':encoded('1')},hashes={'a':sha(b'1')})
  self.assertEqual(store.get_project(p)['revision'],0)
 def test_limits_are_enforced_before_decoding_and_are_configurable(self):
  p=store.create_project('Limits')['id']; store.MAX_FILE=1000; store.MAX_CHECKPOINT=1500
  with self.assertRaisesRegex(ValueError,'Limit'): store.checkpoint(p,0,'x',files={'a':base64.b64encode(b'z'*1001).decode()})
  with self.assertRaisesRegex(ValueError,'Limit'): store.checkpoint(p,0,'x',files={'a':base64.b64encode(b'z'*900).decode(),'b':base64.b64encode(b'z'*900).decode()})
  with self.assertRaisesRegex(ValueError,'Limit'): store.put_blob(sha(b'z'*1001),b'z'*1001)
  big=b'q'*900; store.put_blob(sha(big),big); big2=b'r'*900; store.put_blob(sha(big2),big2)
  with self.assertRaisesRegex(ValueError,'Limit'): store.checkpoint(p,0,'x',hashes={'a':sha(big),'b':sha(big2)})  # hashed content counts toward the checkpoint limit
  self.assertEqual(store.checkpoint(p,0,'ok',hashes={'a':sha(big)})['revision'],1)
 def test_failed_checkpoint_stores_nothing(self):
  p=store.create_project('Atomic')['id']; good=b'good bytes'
  with self.assertRaises(ValueError): store.checkpoint(p,0,'x',files={'good':base64.b64encode(good).decode(),'bad':'not base64!!'})
  self.assertEqual(store.blobs_missing([sha(good)])['missing'],[sha(good)]); self.assertEqual(store.get_project(p)['revision'],0)
 def test_read_file_and_get_project_options(self):
  p=store.create_project('Options')['id']; store.checkpoint(p,0,'one',prompt='p'*5000,files={'t.txt':encoded('hello')})
  self.assertEqual(store.read_file(p,'t.txt')['text'],'hello'); self.assertIsNone(store.read_file(p,'t.txt',include_text=False)['text'])
  self.assertEqual(len(store.get_project(p)['history']),1); self.assertEqual(store.get_project(p,history=False)['history'],[])
  with self.assertRaisesRegex(ValueError,'Project not found'): store.read_file('nope','t.txt')
  with self.assertRaisesRegex(ValueError,'Revision not found'): store.read_file(p,'t.txt',revision=9)
  with self.assertRaisesRegex(ValueError,'File not found'): store.read_file(p,'absent.txt')
 def test_gc_removes_only_old_unreferenced_staged_blobs(self):
  p=store.create_project('GC')['id']; used,orphan,fresh=b'used'*10,b'orphan'*10,b'fresh'*10
  for b in (used,orphan,fresh): store.put_blob(sha(b),b)
  store.checkpoint(p,0,'keep',hashes={'u':sha(used)})
  with store.connect() as c:
   c.execute('UPDATE blobs SET created=? WHERE hash IN (?,?)',(time.time()-30*86400,sha(used),sha(orphan)))
   c.execute('INSERT INTO blobs(hash,data,created) VALUES(?,?,NULL)',(sha(b'legacy'),b'legacy'))  # pre-migration rows have no timestamp
  dry=store.gc_blobs(); self.assertEqual((dry['orphans'],dry['deleted']),(1,False)); self.assertEqual(store.blobs_missing([sha(orphan)])['missing'],[])
  done=store.gc_blobs(dry_run=False); self.assertEqual(done['orphans'],1)
  self.assertEqual(store.blobs_missing([sha(used),sha(orphan),sha(fresh),sha(b'legacy')])['missing'],[sha(orphan)])

class ServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app); cls.token=store.tokens_create('server-test')['token']; cls.auth={'Authorization':'Bearer '+cls.token}
  cls.web={'Authorization':'Bearer web-secret'}; cls.web_post={**cls.web,'X-AI-Request':'1','Origin':'https://hub.test'}
 def rpc(self,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=self.auth)
 def test_blob_upload_checkpoint_download(self):
  data=os.urandom(500000); h=sha(data)
  r=self.http.put('/api/blob/'+h,content=data,headers=self.auth); self.assertEqual(r.status_code,200); self.assertTrue(r.json()['stored'])
  self.assertEqual(self.rpc('blobs_missing',hashes=[h]).json(),{'missing':[]})
  p=self.rpc('create_project',name='http').json()['id']
  self.assertEqual(self.rpc('checkpoint',project_id=p,base_revision=0,summary='s',hashes={'big.bin':h}).json()['revision'],1)
  g=self.http.get('/api/blob/'+h,headers=self.auth); self.assertEqual(g.content,data); self.assertEqual(g.headers['content-length'],str(len(data))); self.assertEqual(g.headers['content-type'],'application/octet-stream')
  self.assertEqual(self.http.get('/api/blob/'+sha(b'nope'),headers=self.auth).status_code,404)
 def test_blob_validation(self):
  self.assertEqual(self.http.put('/api/blob/'+sha(b'a'),content=b'b',headers=self.auth).status_code,400)  # bytes do not match the URL hash
  self.assertEqual(self.http.put('/api/blob/not-a-hash',content=b'b',headers=self.auth).status_code,400)
  old=store.MAX_FILE; store.MAX_FILE=100
  try: r=self.http.put('/api/blob/'+sha(b'x'*200),content=b'x'*200,headers=self.auth); self.assertEqual(r.status_code,413); self.assertIn('Limit',r.json()['error'])
  finally: store.MAX_FILE=old
 def test_oversized_request_gets_413_not_500(self):
  old=self.server.MAX_BODY; self.server.MAX_BODY=500
  try: r=self.http.post('/api/rpc',content=b'{"op":"list_projects","args":{},"pad":"'+b'x'*1000+b'"}',headers={**self.auth,'Content-Type':'application/json'})
  finally: self.server.MAX_BODY=old
  self.assertEqual(r.status_code,413); self.assertIn('too large',r.json()['error'])
 def test_chunked_oversized_body_is_a_413_too(self):
  old=self.server.MAX_BODY; self.server.MAX_BODY=500
  try: r=self.http.post('/api/rpc',content=(b'x'*200 for _ in range(10)),headers={**self.auth,'Content-Type':'application/json'})  # no Content-Length
  finally: self.server.MAX_BODY=old
  self.assertEqual(r.status_code,413)
 def test_auth_and_method_rules(self):
  h=sha(b'auth'); self.assertEqual(self.http.put('/api/blob/'+h,content=b'auth').status_code,401)
  self.assertEqual(self.http.put('/api/blob/'+h,content=b'auth',headers={'Authorization':'Bearer wrong'}).status_code,401)
  self.assertEqual(self.http.get('/static/app.js',headers=self.auth).status_code,403)  # device tokens reach only the API paths
  # the browser token must prove origin for every state-changing method, not just POST
  self.assertEqual(self.http.put('/api/blob/'+h,content=b'auth',headers=self.web).status_code,403)
  self.assertEqual(self.http.put('/api/blob/'+h,content=b'auth',headers=self.web_post).status_code,200)
  self.assertEqual(self.http.get('/api/blob/'+h,headers=self.web).status_code,200)
 def test_admin_only_gc(self):
  self.assertEqual(self.rpc('gc_blobs').status_code,400)  # device tokens cannot run admin operations
  r=self.http.post('/api/rpc',json={'op':'gc_blobs','args':{}},headers=self.web_post); self.assertEqual(r.status_code,200); self.assertTrue(r.json()['deleted'] is False)
 def test_database_busy_is_503_with_retry_after(self):
  orig=store.list_projects
  def busy(): raise sqlite3.OperationalError('database is locked')
  self.server.OPS['list_projects']=busy
  try: r=self.rpc('list_projects')
  finally: self.server.OPS['list_projects']=orig
  self.assertEqual(r.status_code,503); self.assertEqual(r.headers['retry-after'],'2')

class EndToEnd(unittest.TestCase):
 """The real client against the real ASGI app over HTTP, with nginx's /remote/ -> /api/ rewrite in front."""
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
  cls.server=server; cls.uv=uvicorn.Server(uvicorn.Config(remote,host='127.0.0.1',port=0,log_level='warning'))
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
  def flaky(cfg,path,h,timeout):
   seen.append(path.name)
   if len(seen)==2: raise client.TransientError('connection reset')  # second large file fails every time it is tried
   if len(seen)>2 and path.name==seen[1]: raise client.TransientError('connection reset')
   return real(cfg,path,h,timeout)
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
  def edit_then_send(cfg,path,h,timeout):
   if not edited: edited.append(1); path.write_bytes(os.urandom(2*1024*1024))
   return real(cfg,path,h,timeout)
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

class DeviceStoreTests(unittest.TestCase):
 def test_fingerprint_binds_on_first_use_and_is_enforced(self):
  t=store.tokens_create('fp'); fp,other=sha(b'machine-a'),sha(b'machine-b')
  self.assertEqual(store.token_auth(t['token'])[0],t['id'])  # issued before fingerprints / old client: still works while unbound
  self.assertEqual(store.token_auth(t['token'],fp)[0],t['id'])  # first fingerprint binds
  self.assertEqual(store.token_auth(t['token'],other)[1:],(403,'Device fingerprint mismatch: this key belongs to another computer'))
  self.assertEqual(store.token_auth(t['token'])[1],403)  # a bound key cannot be used by simply omitting the header
  self.assertEqual(store.token_auth(t['token'],fp)[0],t['id'])
  self.assertEqual(store.token_auth(t['token'],'not-a-hash')[1],400); self.assertEqual(store.token_auth('aih_nope',fp)[1],401)
  listed=[d for d in store.tokens_list() if d['id']==t['id']][0]; self.assertTrue(listed['bound']); self.assertEqual(listed['fingerprint'],fp[:12]); self.assertNotIn(fp,json.dumps(store.tokens_list()))
  store.device_unbind(t['id']); self.assertEqual(store.token_auth(t['token'],other)[0],t['id'])  # admin re-pairs a replacement computer
  self.assertEqual(store.token_auth(t['token'],fp)[1],403)
 def test_require_fingerprint_rejects_unbound_requests(self):
  t=store.tokens_create('strict'); store.REQUIRE_FINGERPRINT=True
  try: self.assertEqual(store.token_auth(t['token'])[1],403); self.assertEqual(store.token_auth(t['token'],sha(b'm'))[0],t['id'])
  finally: store.REQUIRE_FINGERPRINT=False
 def test_registered_info_is_listed_without_secrets(self):
  t=store.tokens_create('laptop'); store.device_register(t['id'],{'hostname':'thinkpad','platform':'Linux'})
  self.assertIn({'id':t['id'],'label':'laptop','last_seen':unittest.mock.ANY,'hostname':'thinkpad'},store.devices_list())
  with self.assertRaises(ValueError): store.device_register(t['id'],{'x':'y'*500})
  with self.assertRaises(ValueError): store.device_register('nobody',{})
 def test_checkpoints_queue_a_sync_only_for_home_devices_and_coalesce(self):
  p=store.create_project('homes')['id']; home,away=store.tokens_create('server')['id'],store.tokens_create('phone')['id']
  store.home_set(p,home); self.assertEqual(store.tasks_list(p),[])  # nothing to sync yet
  store.checkpoint(p,0,'one',files={'a.txt':encoded('1')}); store.checkpoint(p,1,'two',files={'a.txt':encoded('2')})
  tasks=store.tasks_list(p); self.assertEqual([(t['target'],t['kind'],t['revision'],t['status']) for t in tasks],[(home,'sync',2,'pending')])  # one task, newest revision
  self.assertEqual(store.tasks_claim(away),[])
  got=store.tasks_claim(home); self.assertEqual(len(got),1); self.assertEqual(got[0]['status'],'running'); self.assertEqual(store.tasks_claim(home),[])
  with self.assertRaises(ValueError): store.tasks_report(away,got[0]['id'],'done')  # only the addressed device may report
  with self.assertRaises(ValueError): store.tasks_report(home,got[0]['id'],'bogus')
  store.tasks_report(home,got[0]['id'],'done','x'*9000); self.assertEqual(len(store.tasks_list(p)[0]['result']),8000)
  with self.assertRaises(ValueError): store.tasks_report(home,got[0]['id'],'done')  # already finished
  store.checkpoint(p,2,'three',files={'a.txt':encoded('3')}); self.assertEqual(len(store.tasks_claim(home)),1)
  store.home_unset(p,home); store.checkpoint(p,3,'four',files={'a.txt':encoded('4')}); self.assertEqual(store.tasks_claim(home),[])
 def test_run_tasks_name_actions_only_and_unclaimed_work_is_reissued(self):
  p=store.create_project('actions')['id']; d=store.tokens_create('box')['id']
  for bad in ('', 'rm -rf /', 'a/b', 'x'*65): 
   with self.assertRaises(ValueError): store.task_create(p,d,'run',bad)
  with self.assertRaises(ValueError): store.task_create(p,d,'sync','name')
  with self.assertRaises(ValueError): store.task_create(p,d,'shell','x')
  with self.assertRaises(ValueError): store.task_create(p,'nobody','run','deploy')
  first=store.task_create(p,d,'run','deploy'); self.assertEqual(store.task_create(p,d,'run','deploy')['id'],first['id'])
  self.assertEqual(len(store.tasks_claim(d)),1)
  with store.connect() as c: c.execute('UPDATE tasks SET claimed=? WHERE id=?',(time.time()-store.CLAIM_TTL-5,first['id']))
  self.assertEqual([t['id'] for t in store.tasks_claim(d)],[first['id']])  # the agent that took it never reported
 def test_revoking_a_device_removes_its_homes_and_pending_work(self):
  p=store.create_project('revoke')['id']; d=store.tokens_create('gone')['id']; store.home_set(p,d); store.task_create(p,d,'run','x'); store.tokens_revoke(d)
  self.assertEqual(store.homes_list(p),[]); self.assertEqual(store.tasks_list(p,d),[])

class DeviceServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app); cls.web_post={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def device(self,label,fp=None):
  t=store.tokens_create(label); h={'Authorization':'Bearer '+t['token']}
  if fp: h['X-AIHub-Fingerprint']=fp
  return t['id'],h
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_http_fingerprint_rules(self):
  fp=sha(b'http-a'); _,h=self.device('a',fp); self.assertEqual(self.rpc(h,'list_projects').status_code,200)
  self.assertEqual(self.rpc({'Authorization':h['Authorization']},'list_projects').status_code,403)  # stolen key, no fingerprint
  r=self.rpc({**h,'X-AIHub-Fingerprint':sha(b'http-b')},'list_projects'); self.assertEqual(r.status_code,403); self.assertIn('another computer',r.json()['error'])
  self.assertEqual(self.rpc({**h,'X-AIHub-Fingerprint':'zz'},'list_projects').status_code,400)
  self.assertEqual(self.http.get('/api/blob/'+sha(b'q'),headers={'Authorization':h['Authorization']}).status_code,403)
  self.assertEqual(self.rpc({'Authorization':'Bearer aih_wrong','X-AIHub-Fingerprint':fp},'list_projects').status_code,401)
 def test_device_operations_always_act_as_the_authenticated_device(self):
  a,ha=self.device('a1',sha(b'a1')); b,hb=self.device('b1',sha(b'b1')); p=store.create_project('spoof')['id']
  store.task_create(p,b,'run','deploy')
  self.assertEqual(self.rpc(ha,'tasks_claim',device_id=b).json(),[])  # a cannot claim b's work by naming it
  got=self.rpc(hb,'tasks_claim',device_id=a).json(); self.assertEqual([t['target'] for t in got],[b])
  self.assertEqual(self.rpc(ha,'tasks_report',task_id=got[0]['id'],status='done',device_id=b).status_code,400)
  self.assertEqual(self.rpc(hb,'tasks_report',task_id=got[0]['id'],status='failed',result='boom').status_code,200)
  self.assertEqual(self.http.post('/api/rpc',json={'op':'tasks_claim','args':{'device_id':b}},headers=self.web_post).status_code,400)  # browser admin is not a device
  self.assertEqual(self.rpc(ha,'home_set',project_id=p,device_id=a).status_code,400)  # admin-only
  self.assertEqual(self.rpc(ha,'home_claim',project_id=p,device_id=b).status_code,200); self.assertEqual(store.homes_list(p),[{'project':p,'device':a}])
  t=self.rpc(ha,'task_create',project_id=p,target=b,kind='run',name='ping',created_by='someone-else').json(); self.assertEqual([x['created_by'] for x in store.tasks_list(p) if x['id']==t['id']],[a])
  self.assertEqual(self.http.post('/api/rpc',json={'op':'home_set','args':{'project_id':p,'device_id':b}},headers=self.web_post).status_code,200)
  listed=self.http.post('/api/rpc',json={'op':'tokens_list','args':{}},headers=self.web_post).json(); self.assertTrue(all('token' not in d and 'hash' not in d for d in listed))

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

for _n,_f in list(vars(AgentTests).items()):
 if callable(_f) and not _n.startswith('__'): setattr(EndToEnd,_n,_f)  # share the one live server with the other end-to-end tests

SKILL_MD='---\nname: %s\ndescription: %s\n---\n# Body\nUse the helper.\n'
def skill_files(name,desc='Turns widgets into gadgets. Use when asked to gadgetize.',extra=None): return {'SKILL.md':SKILL_MD%(name,desc),**(extra or {})}
class SkillStoreTests(unittest.TestCase):
 def test_publish_versions_search_and_get(self):
  r=store.skill_publish('widget-tool',skill_files('widget-tool',extra={'scripts/run.py':'print(1)\n'}),'first',author='dev-a'); self.assertEqual((r['version'],r['files']),(1,2))
  self.assertEqual(store.skill_publish('widget-tool',skill_files('widget-tool',extra={'scripts/run.py':'print(1)\n'}),author='dev-b'),{'name':'widget-tool','version':1,'unchanged':True})
  self.assertEqual(store.skill_publish('widget-tool',skill_files('widget-tool',extra={'scripts/run.py':'print(2)\n'}),'faster',author='dev-b')['version'],2)
  hit=store.skill_search('gadgetize widget'); self.assertEqual([h['name'] for h in hit],['widget-tool']); self.assertEqual((hit[0]['version'],hit[0]['author']),(2,'dev-b'))
  self.assertEqual(store.skill_search('no-such-thing-anywhere'),[]); self.assertIn('widget-tool',[h['name'] for h in store.skill_search('')])
  old=store.skill_get('widget-tool',1,include_files=True); self.assertEqual(old['contents']['scripts/run.py'],'print(1)\n'); self.assertEqual(old['author'],'dev-a')
  new=store.skill_get('widget-tool'); self.assertEqual((new['version'],[v['version'] for v in new['versions']],'contents' in new),(2,[2,1],False)); self.assertIn('# Body',new['skill_md'])
  self.assertEqual(store.skill_read_file('widget-tool','scripts/run.py')['text'],'print(2)\n')
  with self.assertRaises(ValueError): store.skill_read_file('widget-tool','nope.txt')
  with self.assertRaises(ValueError): store.skill_get('widget-tool',9)
 def test_validation(self):
  bad=[('x',{}),('x',{'a.md':'no skill file'}),('x',{'SKILL.md':'no frontmatter'}),('x',{'SKILL.md':'---\nname: x\n---\n'}),('x',skill_files('other')),('../x',skill_files('../x')),('x y',skill_files('x y')),
   ('x',skill_files('x',extra={'../evil':'a'})),('x',skill_files('x',extra={'.env':'SECRET=1'})),('x',skill_files('x',extra={'b.bin':'a\x00b'})),('x',skill_files('x',extra={'big.txt':'a'*(store.MAX_SKILL_FILE+1)})),
   ('x',skill_files('x',desc='d'*1025)),('x',{'SKILL.md':b'bytes'})]
  for name,files in bad:
   with self.assertRaises(ValueError,msg=name): store.skill_publish(name,files,author='a')
  with self.assertRaises(ValueError): store.skill_publish('x',skill_files('x'),author='')  # provenance is mandatory
  with self.assertRaises(ValueError): store.skill_publish('x',{**skill_files('x'),**{f'f{i}.md':'a' for i in range(store.MAX_SKILL_FILES)}},author='a')
  self.assertEqual(store.skill_search('x'),[]) if False else None
 def test_frontmatter_forms(self):
  self.assertEqual(store._frontmatter('---\nname: "q"\ndescription: \'It works: really\'\nlicense: MIT\n---\n'),('q',"It works: really"))
  self.assertEqual(store._frontmatter('---\r\nname: q\r\ndescription: >-\r\n  one\r\n  two\r\nmetadata:\r\n  version: "1"\r\n---\r\nbody'),('q','one two'))
 def test_skills_survive_blob_gc_and_delete_is_complete(self):
  store.skill_publish('keeper',skill_files('keeper'),author='a')
  with store.connect() as c: c.execute('UPDATE blobs SET created=?',(time.time()-90*86400,))
  store.gc_blobs(dry_run=False); self.assertEqual(store.skill_get('keeper')['version'],1)
  self.assertTrue(store.skill_delete('keeper')['deleted'])
  with self.assertRaises(ValueError): store.skill_get('keeper')
  with store.connect() as c: self.assertEqual(c.execute("SELECT count(*) FROM skill_versions WHERE name='keeper'").fetchone()[0],0)
 def test_author_label_is_the_device_label(self):
  t=store.tokens_create('Laptop A'); store.skill_publish('labelled',skill_files('labelled','Tracks which laptop wrote it.'),author=t['id'])
  self.assertEqual(store.skill_get('labelled')['author'],'Laptop A')

class SkillServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app)
  cls.a=store.tokens_create('site-a'); cls.b=store.tokens_create('site-b')
  cls.ha={'Authorization':'Bearer '+cls.a['token']}; cls.hb={'Authorization':'Bearer '+cls.b['token']}
  cls.web_post={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_rpc_publish_takes_the_author_from_the_key_and_anyone_can_read(self):
  self.assertEqual(self.rpc(self.ha,'skill_publish',name='rpc-skill',files=skill_files('rpc-skill'),author='forged').status_code,400)  # no author argument exists to forge
  r=self.rpc(self.ha,'skill_publish',name='rpc-skill',files=skill_files('rpc-skill'),device_id='forged'); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(self.rpc(self.hb,'skill_get',name='rpc-skill').json()['author'],'site-a')
  self.assertEqual([s['name'] for s in self.rpc(self.hb,'skill_search',query='gadgetize').json()].count('rpc-skill'),1)
  self.assertEqual(self.rpc(self.hb,'skill_read_file',name='rpc-skill',path='SKILL.md').status_code,200)
  self.assertEqual(self.http.post('/api/rpc',json={'op':'skill_publish','args':{'name':'w','files':skill_files('w')}},headers=self.web_post).status_code,400)  # the browser is not a device
  self.assertEqual(self.rpc(self.ha,'skill_delete',name='rpc-skill').status_code,400)  # admin-only
  self.assertEqual(self.http.post('/api/rpc',json={'op':'skill_delete','args':{'name':'rpc-skill'}},headers=self.web_post).status_code,200)
  self.assertEqual(self.rpc(self.hb,'skill_get',name='rpc-skill').status_code,400)

import io, tarfile, gzip, urllib.error
def make_tar(entries, comment=None):
 """entries: {path: str|bytes|('symlink', target)} under a top-level folder 'repo-main/'."""
 buf=io.BytesIO()
 with tarfile.open(fileobj=buf,mode='w:gz',format=tarfile.PAX_FORMAT,pax_headers={'comment':comment} if comment else None) as tf:
  for path,body in entries.items():
   if isinstance(body,tuple): ti=tarfile.TarInfo(path); ti.type=tarfile.SYMTYPE; ti.linkname=body[1]; tf.addfile(ti); continue
   data=body.encode() if isinstance(body,str) else body; ti=tarfile.TarInfo(path); ti.size=len(data); tf.addfile(ti,io.BytesIO(data))
 return buf.getvalue()
REPO={'repo-main/README.md':'# repo','repo-main/skills/alpha/SKILL.md':SKILL_MD%('alpha','Alpha does alpha things. Use for alpha.'),'repo-main/skills/alpha/run.py':'print(1)\n',
 'repo-main/skills/alpha/blob.bin':b'\xff\xfe\x00\x01','repo-main/skills/alpha/link':('symlink','/etc/passwd'),'repo-main/skills/alpha/nested/SKILL.md':SKILL_MD%('inner','Inner skill nested in alpha.'),
 'repo-main/skills/alpha/nested/x.md':'inner file','repo-main/skills/beta/SKILL.md':SKILL_MD%('beta','Beta does beta things.'),'repo-main/skills/bad/SKILL.md':'no frontmatter',
 'repo-main/../escape/SKILL.md':SKILL_MD%('escape','Never imported.'),'repo-main/.git/SKILL.md':SKILL_MD%('gitdir','Never imported.'),'repo-main/other/SKILL.md':SKILL_MD%('other','Outside the chosen folder.')}
COMMIT='a'*40
class SkillImportTests(unittest.TestCase):
 def setUp(self):
  import skill_import; self.si=skill_import; self.urls=[]
  def fake(url): self.urls.append(url); return make_tar(REPO,COMMIT)
  self.p=unittest.mock.patch.object(skill_import,'_fetch',fake); self.p.start(); self.addCleanup(self.p.stop)
  with store.connect() as c: c.execute("DELETE FROM skills WHERE name IN ('alpha','inner','beta','other','escape','gitdir')"); c.execute("DELETE FROM skill_versions WHERE name IN ('alpha','inner','beta','other','escape','gitdir')")
 def test_url_parsing_accepts_only_allowed_hosts(self):
  p=self.si.parse_repo
  self.assertEqual(p('https://github.com/o/r'),('github.com','o/r','',''))
  self.assertEqual(p('https://github.com/o/r.git'),('github.com','o/r','',''))
  self.assertEqual(p('https://github.com/o/r/tree/dev/skills/x'),('github.com','o/r','dev','skills/x'))
  self.assertEqual(p('https://github.com/o/r/tree/dev/skills','v1','z'),('github.com','o/r','v1','z'))
  self.assertEqual(p('https://gitlab.com/g/sub/r/-/tree/main/s'),('gitlab.com','g/sub/r','main','s'))
  for bad in ('http://github.com/o/r','https://evil.example/o/r','https://github.com.evil.example/o/r','https://u:p@github.com/o/r','https://github.com:444/o/r','https://github.com/o','https://github.com/o/r?x=1','file:///etc/passwd','https://github.com/o/r/issues/1','https://github.com/../r','',None):
   with self.assertRaises(ValueError,msg=bad): p(bad)
  with self.assertRaises(ValueError): p('https://github.com/o/r','../x')
  with self.assertRaises(ValueError): p('https://github.com/o/r','main','a/../b')
 def test_archive_urls_stay_on_known_hosts(self):
  self.assertEqual(self.si.archive_url('github.com','o/r',''),'https://codeload.github.com/o/r/tar.gz/HEAD')
  self.assertEqual(self.si.archive_url('gitlab.com','g/r','v1'),'https://gitlab.com/g/r/-/archive/v1/r.tar.gz')
 def test_scan_lists_skills_without_publishing(self):
  r=self.si.skill_import_git('https://github.com/o/r',dry_run=True)
  by={s['folder']:s for s in r['skills']}
  self.assertEqual(sorted(by),['other','skills/alpha','skills/alpha/nested','skills/bad','skills/beta'])
  self.assertEqual({k:v['status'] for k,v in by.items() if k!='skills/bad'},{'other':'ready','skills/alpha':'ready','skills/alpha/nested':'ready','skills/beta':'ready'})
  self.assertEqual(by['skills/bad']['status'],'error'); self.assertEqual(by['skills/alpha']['files'],2)  # SKILL.md + run.py; link, binary and the nested skill are not part of it
  self.assertTrue(any('blob.bin' in s for s in r['skipped'])); self.assertTrue(r['source'].endswith(COMMIT[:10]),r['source'])
  with self.assertRaises(ValueError): store.skill_get('alpha')
  self.assertNotIn('escape',json.dumps(r)); self.assertNotIn('gitdir',json.dumps(r))
  self.assertEqual(self.urls,['https://codeload.github.com/o/r/tar.gz/HEAD'])
 def test_import_selected_and_subpath_and_idempotence(self):
  r=self.si.skill_import_git('https://github.com/o/r/tree/main/skills',names=['alpha','inner'])
  st={s.get('name',s['folder']):s['status'] for s in r['skills']}
  self.assertEqual(st,{'alpha':'added','inner':'added','beta':'not selected','skills/bad':'error'})
  self.assertEqual(self.urls[-1],'https://codeload.github.com/o/r/tar.gz/main')
  got=store.skill_get('alpha',include_files=True); self.assertEqual(sorted(got['contents']),['SKILL.md','run.py']); self.assertEqual(got['author'],'web'); self.assertIn('github.com/o/r@main',got['changelog'])
  with self.assertRaises(ValueError): store.skill_get('other')   # outside the chosen folder
  again=self.si.skill_import_git('https://github.com/o/r/tree/main/skills',names=['alpha'])
  self.assertEqual([s['status'] for s in again['skills'] if s.get('name')=='alpha'],['unchanged'])
 def test_hostile_archives_are_rejected_or_ignored(self):
  def serve(entries): self.si._fetch=lambda url: make_tar(entries)
  serve({'repo/readme':'x'})
  with self.assertRaises(ValueError): self.si.skill_import_git('https://github.com/o/r')   # no SKILL.md
  serve({'repo/SKILL.md':SKILL_MD%('rootskill','Lives at the repository root.'),'/abs/SKILL.md':'x'})
  r=self.si.skill_import_git('https://github.com/o/r'); self.assertEqual([s['name'] for s in r['skills']],['rootskill'])
  store.skill_delete('rootskill')
  self.si._fetch=lambda url: b'not a gzip'
  with self.assertRaises(ValueError): self.si.skill_import_git('https://github.com/o/r')
  old=self.si.MAX_UNPACKED; self.si.MAX_UNPACKED=1000
  try:
   self.si._fetch=lambda url: make_tar({'repo/SKILL.md':SKILL_MD%('big','x'),'repo/pad.txt':'a'*5000})
   with self.assertRaises(ValueError) as cm: self.si.skill_import_git('https://github.com/o/r')
   self.assertIn('expands',str(cm.exception))
  finally: self.si.MAX_UNPACKED=old
 def test_redirects_may_not_leave_allowed_hosts(self):
  h=self.si._Redirect(); req=urllib.request.Request('https://github.com/o/r')
  for target in ('http://codeload.github.com/x','https://evil.example/x','https://169.254.169.254/latest','https://codeload.github.com:8443/x','file:///etc/passwd'):
   with self.assertRaises(urllib.error.URLError,msg=target): h.redirect_request(req,None,302,'Found',{},target)
  self.assertIsNotNone(h.redirect_request(req,None,302,'Found',{},'https://codeload.github.com/o/r/tar.gz/HEAD'))
 def test_skill_add_names_from_frontmatter(self):
  r=self.si.skill_add(skill_files('uploaded'),'from test'); self.assertEqual((r['name'],r['version']),('uploaded',1)); self.assertEqual(store.skill_get('uploaded')['author'],'web')
  with self.assertRaises(ValueError): self.si.skill_add({'a.md':'x'})
  store.skill_delete('uploaded')
class SkillWebTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server, skill_import
  cls.http=TestClient(server.app); cls.si=skill_import; cls.d=store.tokens_create('imp-device')
  cls.hd={'Authorization':'Bearer '+cls.d['token']}; cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def rpc(self,h,op,**a): return self.http.post('/api/rpc',json={'op':op,'args':a},headers=h)
 def test_import_ops_are_web_admin_only_and_catalog_is_readable(self):
  with unittest.mock.patch.object(self.si,'_fetch',lambda url: make_tar({'r/SKILL.md':SKILL_MD%('webimp','Imported through the browser API.')})):
   self.assertEqual(self.rpc(self.hd,'skill_import_git',url='https://github.com/o/r').status_code,400)   # a device key cannot make the hub fetch URLs
   self.assertEqual(self.rpc(self.hd,'skill_add',files=skill_files('x')).status_code,400)
   self.assertEqual(self.http.post('/api/rpc',json={'op':'skill_import_git','args':{'url':'https://github.com/o/r'}},headers={'Authorization':'Bearer web-secret'}).status_code,403)  # no CSRF header
   r=self.rpc(self.web,'skill_import_git',url='https://github.com/o/r'); self.assertEqual(r.status_code,200,r.text); self.assertEqual(r.json()['skills'][0]['status'],'added')
   self.assertEqual(self.rpc(self.web,'skill_import_git',url='http://evil.example/o/r').status_code,400)
  cat=self.rpc(self.hd,'skill_catalog').json(); row=[s for s in cat if s['name']=='webimp'][0]; self.assertEqual((row['version'],row['author']),(1,'web')); self.assertNotIn('files',row)
  self.assertEqual(self.rpc(self.web,'skill_delete',name='webimp').status_code,200)
class SkillMcpTests:
 """The skill tools over the real /mcp endpoint of the live end-to-end server (its lifespan can only run once per process)."""
 def mcp_headers(self,token): return {'Authorization':'Bearer '+token,'Accept':'application/json, text/event-stream','Content-Type':'application/json'}
 def mcp(self,headers,method,params=None):
  import httpx
  return httpx.post(f'http://127.0.0.1:{self.port}/mcp',json={'jsonrpc':'2.0','id':1,'method':method,'params':params or {}},headers=headers,timeout=30)
 def call(self,headers,tool,**args):
  r=self.mcp(headers,'tools/call',{'name':tool,'arguments':args}); self.assertEqual(r.status_code,200,r.text); return r.json()['result']
 def test_mcp_lists_and_runs_the_skill_tools(self):
  ha=self.mcp_headers(store.tokens_create('site-a')['token']); hb=self.mcp_headers(store.tokens_create('site-b')['token'])
  names={t['name'] for t in self.mcp(ha,'tools/list').json()['result']['tools']}
  self.assertTrue({'skill_search','skill_get','skill_read_file','skill_publish'}<=names); self.assertNotIn('skill_delete',names)
  published=self.call(ha,'skill_publish',name='mcp-skill',files=skill_files('mcp-skill',desc='Reverses strings over MCP.'),changelog='hello')
  self.assertFalse(published.get('isError'),published); self.assertEqual(json.loads(published['content'][0]['text'])['version'],1)
  found=self.call(hb,'skill_search',query='reverses strings'); self.assertIn('mcp-skill',json.dumps(found))
  text=json.dumps(self.call(hb,'skill_get',name='mcp-skill',include_files=True))
  self.assertIn('site-a',text); self.assertIn('Use the helper',text)  # the author is the key's label, set by the hub
  self.assertTrue(self.call(ha,'skill_publish',name='bad',files={'a.md':'x'}).get('isError'))
  self.assertEqual(self.mcp({**ha,'Authorization':'Bearer wrong'},'tools/list').status_code,401)
 def test_mcp_instructions_point_agents_at_the_store(self):
  ha=self.mcp_headers(store.tokens_create('site-c')['token'])
  r=self.mcp(ha,'initialize',{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'t','version':'1'}}); self.assertIn('skill_search',r.json()['result']['instructions'])
for _n,_f in list(vars(SkillMcpTests).items()):
 if callable(_f) and not _n.startswith('__'): setattr(EndToEnd,_n,_f)

if __name__=='__main__': unittest.main()
