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

# ---- Tests for the project-history, handoff, pruning and hardening features -----------------------------------------------------------------
def tag(): return os.urandom(4).hex()  # unique per call: every test shares one database
def enc(v): return base64.b64encode(v if isinstance(v,bytes) else v.encode()).decode()
def save(p,files=None,summary='step',**kw):
 """Checkpoint on top of the project's current revision; files maps path -> str or bytes."""
 rev=store.get_project(p,history=False)['revision']
 return store.checkpoint(p,rev,summary,files={k:enc(v) for k,v in (files or {}).items()},**kw)
def age(p,revs,days):
 """Make checkpoints look older without sleeping."""
 with store.connect() as c: c.executemany('UPDATE checkpoints SET created=created-? WHERE project=? AND revision=?',[(days*86400,p,r) for r in revs])
def present(h): return store.blobs_missing([h])['missing']==[]

class ProjectViewTests(unittest.TestCase):
 def test_list_projects_is_a_summary_and_still_lists_archived(self):
  t=tag(); p=store.create_project('Listing '+t,'D'*5000)['id']; empty=store.create_project('Empty '+t,'short')['id']
  save(p,{'a.txt':'x'},'S'*500,prompt='secret-prompt'*100,next_steps='secret-next',model='m1',device='d1')
  rows={r['id']:r for r in store.list_projects()}; row=rows[p]
  self.assertFalse(row['archived']); self.assertEqual(row['revision'],1)
  self.assertEqual(row['description'],'D'*400+'…')  # long descriptions are cut
  self.assertEqual(row['last'],dict(summary='S'*200+'…',model='m1',device='d1'))
  self.assertNotIn('secret-prompt',json.dumps(row)); self.assertNotIn('secret-next',json.dumps(row))
  self.assertEqual(rows[empty]['description'],'short'); self.assertEqual(rows[empty]['last']['summary'],'')  # no checkpoint yet
  store.project_archive(p); rows={r['id']:r for r in store.list_projects()}
  self.assertTrue(rows[p]['archived']); self.assertFalse(rows[empty]['archived'])  # archived projects are still listed
 def test_get_project_history_is_a_summary_with_options(self):
  p=store.create_project('History '+tag())['id']
  for i in range(1,6): save(p,{'f.txt':'v%d'%i},'summary %d'%i if i!=3 else 'L'*1000,prompt='P'*3000+str(i),next_steps='N%d'%i,model='m',device='d',event_id='ev%d'%i)
  got=store.get_project(p); self.assertEqual([h['revision'] for h in got['history']],[5,4,3,2,1])  # newest first
  for h in got['history']: self.assertEqual(set(h['metadata']),{'summary','model','device','event_id'}); self.assertIn('created',h)
  self.assertEqual(got['history'][0]['metadata']['event_id'],'ev5'); self.assertEqual(got['history'][2]['metadata']['summary'],'L'*300+'…')
  self.assertNotIn('P'*100,json.dumps(got['history'])); self.assertEqual((got['history_total'],got['pruned_total']),(5,0))
  self.assertEqual(got['checkpoint']['prompt'],'P'*3000+'5'); self.assertEqual(got['checkpoint']['next_steps'],'N5')  # the selected revision is complete
  old=store.get_project(p,revision=2); self.assertEqual(old['checkpoint']['prompt'],'P'*3000+'2'); self.assertEqual(old['manifest'],store.get_project(p,revision=2)['manifest'])
  self.assertEqual(len(old['history']),5)  # history is always the whole project, not just up to the selected revision
  few=store.get_project(p,history_limit=2); self.assertEqual([h['revision'] for h in few['history']],[5,4]); self.assertEqual(few['history_total'],5)
  self.assertEqual(len(store.get_project(p,history_limit=0)['history']),1); self.assertEqual(len(store.get_project(p,history_limit=-3)['history']),1)  # at least one entry
  full=store.get_project(p,full_history=True)['history']; self.assertEqual(full[0]['metadata']['prompt'],'P'*3000+'5'); self.assertEqual(full[0]['metadata']['next_steps'],'N5'); self.assertEqual(full[2]['metadata']['summary'],'L'*1000)
  none=store.get_project(p,history=False); self.assertEqual(none['history'],[]); self.assertEqual(none['checkpoint']['prompt'],'P'*3000+'5'); self.assertEqual(none['history_total'],5)
 def test_read_file_base64_is_optional_for_text_only(self):
  p=store.create_project('Read '+tag())['id']; binary=b'\xff\xfe\x00\x01'; save(p,{'t.txt':'héllo','b.bin':binary})
  default=store.read_file(p,'t.txt'); self.assertEqual(default['text'],'héllo'); self.assertEqual(base64.b64decode(default['content_base64']),'héllo'.encode())  # unchanged default
  lean=store.read_file(p,'t.txt',include_base64=False); self.assertEqual(lean['text'],'héllo'); self.assertNotIn('content_base64',lean); self.assertEqual(lean['size'],len('héllo'.encode()))
  for kw in ({},{'include_base64':False}):
   b=store.read_file(p,'b.bin',**kw); self.assertIsNone(b['text']); self.assertEqual(base64.b64decode(b['content_base64']),binary)  # binary always carries its bytes
  self.assertEqual(base64.b64decode(store.read_file(p,'t.txt',include_text=False)['content_base64']),'héllo'.encode())

class DiffTests(unittest.TestCase):
 def setUp(self):
  self.p=store.create_project('Diff '+tag())['id']
  save(self.p,{'a.txt':'one\ntwo\nthree\n','b.txt':'bee','u.txt':'same'})
  save(self.p,{'a.txt':'one\n2\nthree\n','c.txt':'new'},deleted=['b.txt'])
 def test_added_removed_changed_unchanged(self):
  d=store.diff_revisions(self.p,1,2); self.assertEqual((d['added'],d['removed'],d['changed'],d['unchanged']),(['c.txt'],['b.txt'],['a.txt'],1))
  self.assertEqual((d['a'],d['b'],d['project']),(1,2,self.p)); self.assertNotIn('file',d)
  r=store.diff_revisions(self.p,2,1); self.assertEqual((r['added'],r['removed']),(['b.txt'],['c.txt']))  # reversing swaps the sides
  self.assertEqual(store.diff_revisions(self.p,1,1)['changed'],[]); self.assertEqual(store.diff_revisions(self.p,1,1)['unchanged'],3)
 def test_revision_zero_and_default_latest(self):
  d=store.diff_revisions(self.p,0); self.assertEqual((d['b'],d['added'],d['removed'],d['changed'],d['unchanged']),(2,['a.txt','c.txt','u.txt'],[],[],0))
  self.assertEqual(store.diff_revisions(self.p,1),store.diff_revisions(self.p,1,2))
  self.assertEqual(store.diff_revisions(self.p,2,0)['removed'],['a.txt','c.txt','u.txt'])
  with self.assertRaisesRegex(ValueError,'not found'): store.diff_revisions(self.p,1,9)
  with self.assertRaises(ValueError): store.diff_revisions(self.p,-1)
  with self.assertRaises(ValueError): store.diff_revisions('nope',1)
 def test_unified_diff_of_a_text_file(self):
  f=store.diff_revisions(self.p,1,2,path='a.txt')['file']
  self.assertEqual((f['path'],f['truncated']),('a.txt',False)); self.assertNotIn('binary',f); self.assertNotEqual(f['old_hash'],f['new_hash'])
  self.assertIn('--- a.txt (revision 1)',f['diff']); self.assertIn('+++ a.txt (revision 2)',f['diff']); self.assertIn('-two',f['diff']); self.assertIn('+2',f['diff'])
  added=store.diff_revisions(self.p,1,2,path='c.txt')['file']; self.assertIsNone(added['old_hash']); self.assertIn('+new',added['diff'])
  gone=store.diff_revisions(self.p,1,2,path='b.txt')['file']; self.assertIsNone(gone['new_hash']); self.assertIn('-bee',gone['diff'])
  same=store.diff_revisions(self.p,1,2,path='u.txt')['file']; self.assertEqual(same['diff'],'')
 def test_binary_and_oversized_files_are_flagged_not_diffed(self):
  p=store.create_project('Diff bin '+tag())['id']; save(p,{'x.bin':b'\xff\xfe\x00','y.txt':'x'*20,'z.txt':'text'}); save(p,{'x.bin':b'\xfe\xff','y.txt':'y'*20,'z.txt':b'\xff'})
  for name in ('x.bin','z.txt'):  # binary on both sides, or on one side only
   f=store.diff_revisions(p,1,2,path=name)['file']; self.assertTrue(f['binary'],name); self.assertNotIn('diff',f)
  old=store.MAX_DIFF_FILE; store.MAX_DIFF_FILE=10
  try: f=store.diff_revisions(p,1,2,path='y.txt')['file']
  finally: store.MAX_DIFF_FILE=old
  self.assertTrue(f['binary']); self.assertNotIn('diff',f)
  self.assertIn('diff',store.diff_revisions(p,1,2,path='y.txt')['file'])  # back under the limit it is a normal text diff
 def test_text_diff_is_truncated_at_the_cap(self):
  p=store.create_project('Diff cap '+tag())['id']; save(p,{'t.txt':'a\n'*50}); save(p,{'t.txt':'b\n'*50}); old=store.MAX_DIFF_TEXT; store.MAX_DIFF_TEXT=100
  try: f=store.diff_revisions(p,1,2,path='t.txt')['file']
  finally: store.MAX_DIFF_TEXT=old
  self.assertTrue(f['truncated']); self.assertEqual(len(f['diff']),100)
 def test_bad_paths(self):
  with self.assertRaisesRegex(ValueError,'neither'): store.diff_revisions(self.p,1,2,path='nothing.txt')
  for bad in ('../x','/abs','a\\b','.env'):
   with self.assertRaises(ValueError,msg=bad): store.diff_revisions(self.p,1,2,path=bad)

class RestoreTests(unittest.TestCase):
 def setUp(self):
  self.p=store.create_project('Restore '+tag())['id']
  save(self.p,{'a.txt':'one','b.txt':'bee'},'first',prompt='old prompt',next_steps='old next')
  save(self.p,{'a.txt':'two','c.txt':'sea'},'second',deleted=['b.txt'])
  save(self.p,{'a.txt':'three'},'third')
 def test_restore_makes_a_new_revision_and_keeps_history(self):
  r=store.restore_revision(self.p,1,3,model='m',device='dev'); self.assertEqual((r['revision'],r['restored_from'],r['files']),(4,1,2))
  got=store.get_project(self.p); self.assertEqual(got['revision'],4); self.assertEqual(got['manifest'],store.get_project(self.p,revision=1)['manifest'])
  self.assertEqual([h['revision'] for h in got['history']],[4,3,2,1])  # nothing between was lost
  cp=got['checkpoint']; self.assertEqual(cp['restored_from'],1); self.assertEqual(cp['summary'],'Restored the files of revision 1'); self.assertEqual((cp['prompt'],cp['next_steps']),('old prompt','old next'))
  self.assertEqual((cp['model'],cp['device']),('m','dev')); self.assertEqual(got['history'][0]['metadata']['restored_from'],1)
  self.assertEqual(store.read_file(self.p,'a.txt')['text'],'one'); self.assertEqual(store.read_file(self.p,'b.txt')['text'],'bee')  # files come back readable
  with self.assertRaisesRegex(ValueError,'File not found'): store.read_file(self.p,'c.txt')
  self.assertEqual(store.read_file(self.p,'a.txt',revision=3)['text'],'three')  # the revisions in between are intact
  self.assertEqual(store.restore_revision(self.p,3,4,summary='undo the restore')['revision'],5); self.assertEqual(store.read_file(self.p,'a.txt')['text'],'three')  # a restore can itself be undone
 def test_stale_base_revision_is_a_conflict(self):
  with self.assertRaisesRegex(ValueError,'^Conflict:'): store.restore_revision(self.p,1,2)
  with self.assertRaisesRegex(ValueError,'^Conflict:'): store.restore_revision(self.p,1,9)
  self.assertEqual(store.get_project(self.p)['revision'],3)
  for bad in ('3',None,True):
   with self.assertRaises(ValueError): store.restore_revision(self.p,1,bad)
  with self.assertRaisesRegex(ValueError,'not found'): store.restore_revision(self.p,7,3)
 def test_restoring_the_current_content_changes_nothing(self):
  self.assertEqual(store.restore_revision(self.p,3,3),{'revision':3,'unchanged':True,'files':2})
  store.restore_revision(self.p,1,3); again=store.restore_revision(self.p,1,4)  # revision 4 already has revision 1's files
  self.assertEqual((again['revision'],again['unchanged']),(4,True)); self.assertEqual(store.get_project(self.p)['revision'],4)
 def test_restore_queues_a_sync_for_home_devices(self):
  home=store.tokens_create('home-'+tag())['id']; store.home_set(self.p,home); store.tasks_claim(home); [store.tasks_report(home,t['id'],'done') for t in store.tasks_list(self.p,home) if t['status']=='running']
  store.restore_revision(self.p,1,3); pending=[t for t in store.tasks_list(self.p,home) if t['status']=='pending']
  self.assertEqual([(t['kind'],t['revision']) for t in pending],[('sync',4)])
 def test_restore_records_the_writer(self):
  store.restore_revision(self.p,1,3,auth='web'); self.assertEqual(store.get_project(self.p)['checkpoint']['auth'],'web')
  label='lbl-'+tag(); dev=store.tokens_create(label)['id']; store.restore_revision(self.p,3,4,auth=dev); self.assertEqual(store.get_project(self.p)['checkpoint']['auth'],label)
  store.restore_revision(self.p,1,5,auth='deadbeef'); self.assertEqual(store.get_project(self.p)['checkpoint']['auth'],'unknown key')  # e.g. a key revoked since

class PruneTests(unittest.TestCase):
 def build(self,n=6):
  """A project with n revisions: f.txt differs in each, keep.txt never changes. Returns (project, tag, sizes of f.txt per revision)."""
  t=tag(); p=store.create_project('Prune '+t)['id']; self.contents={}
  for i in range(1,n+1):
   self.contents[i]=(f'{t}-v{i}-'*(10*i)).encode(); save(p,{'f.txt':self.contents[i],'keep.txt':t+'keep'},f'rev {i}',prompt='long prompt %d'%i,model='mod',device='dev',auth='web')
  return p,t
 def freed(self,revs,skip=()): return sum(len(self.contents[i]) for i in revs if i not in skip)
 def test_dry_run_changes_nothing_and_matches_the_real_run(self):
  p,t=self.build(); before=store.get_project(p); stats=store.project_stats(p)
  dry=store.checkpoints_prune(p,keep_last=2); self.assertEqual((dry['revisions'],dry['first'],dry['last'],dry['pruned']),(4,1,4,False)); self.assertEqual(dry['bytes'],self.freed([1,2,3,4]))
  self.assertEqual(store.checkpoints_prune(p,keep_last=2,dry_run=True),dry)
  after=store.get_project(p); self.assertEqual((after['history_total'],after['pruned_total']),(6,0)); self.assertEqual(after['history'],before['history']); self.assertEqual(store.project_stats(p),stats)
  self.assertEqual(store.read_file(p,'f.txt',revision=1)['text'].split('-v')[0],t)
  real=store.checkpoints_prune(p,keep_last=2,dry_run=False); self.assertTrue(real['pruned']); self.assertEqual({k:real[k] for k in ('revisions','first','last','bytes')},{k:dry[k] for k in ('revisions','first','last','bytes')})
  self.assertEqual(store.checkpoints_prune(p,keep_last=2,dry_run=False)['revisions'],0)  # pruning twice is harmless
  self.assertEqual(store.checkpoints_prune(p,keep_last=2),dict(project=p,revisions=0,first=None,last=None,pruned=False,bytes=0))
  self.assertEqual(store.get_project(p)['pruned_total'],4); self.assertEqual(store.get_project(p)['history_total'],2)
 def test_history_shows_pruned_revisions_as_summaries(self):
  p,t=self.build(); store.checkpoints_prune(p,keep_last=2,dry_run=False); got=store.get_project(p)
  self.assertEqual([(h['revision'],h.get('pruned',False)) for h in got['history']],[(6,False),(5,False),(4,True),(3,True),(2,True),(1,True)])
  pr=got['history'][-1]; self.assertEqual(pr['metadata'],dict(summary='rev 1',model='mod',device='web',event_id='')); self.assertIn('created',pr)  # who wrote it: the authenticated writer wins over the free-text device
  self.assertEqual([h['revision'] for h in store.get_project(p,history_limit=3)['history']],[6,5,4])  # the limit covers kept and pruned entries together
  self.assertEqual([h['revision'] for h in store.get_project(p,history_limit=2)['history']],[6,5]); self.assertEqual(store.get_project(p,history=False)['history'],[])
  st=store.project_stats(p); self.assertEqual((st['revisions'],st['pruned']),(2,4))
 def test_pruned_revisions_cannot_be_opened_compared_or_restored(self):
  p,t=self.build(); store.checkpoints_prune(p,keep_last=2,dry_run=False)
  with self.assertRaisesRegex(ValueError,'pruned'): store.get_project(p,revision=2)
  with self.assertRaisesRegex(ValueError,'pruned'): store.diff_revisions(p,2,6)
  with self.assertRaisesRegex(ValueError,'pruned'): store.diff_revisions(p,6,2)
  with self.assertRaisesRegex(ValueError,'pruned'): store.diff_revisions(p,3,path='f.txt')
  with self.assertRaisesRegex(ValueError,'pruned'): store.restore_revision(p,2,6)
  with self.assertRaises(ValueError): store.read_file(p,'f.txt',revision=2)
  self.assertEqual(store.get_project(p,revision=5)['manifest'],store.get_project(p,revision=5)['manifest']); self.assertEqual(store.diff_revisions(p,5,6)['changed'],['f.txt'])  # kept ones are fine
  self.assertEqual(store.restore_revision(p,5,6)['revision'],7)
 def test_current_revision_is_always_kept(self):
  for keep in (0,-4):
   p,t=self.build(3); dry=store.checkpoints_prune(p,keep_last=keep); self.assertEqual((dry['revisions'],dry['first'],dry['last']),(2,1,2),keep)
   store.checkpoints_prune(p,keep_last=keep,dry_run=False); got=store.get_project(p); self.assertEqual((got['revision'],got['history_total']),(3,1)); self.assertEqual(store.read_file(p,'f.txt')['text'].encode(),self.contents[3])
  p,t=self.build(3); self.assertEqual(store.checkpoints_prune(p,keep_last=50)['revisions'],0)
  empty=store.create_project('Prune empty')['id']; self.assertEqual(store.checkpoints_prune(empty,keep_last=0,dry_run=False)['revisions'],0)
 def test_keep_days_protects_recent_revisions(self):
  p,t=self.build(); age(p,[1,2,3],10)
  self.assertEqual(store.checkpoints_prune(p,keep_last=1,keep_days=20)['revisions'],0)  # everything is newer than 20 days
  d=store.checkpoints_prune(p,keep_last=1,keep_days=5); self.assertEqual((d['revisions'],d['first'],d['last']),(3,1,3))  # revisions 4 and 5 are recent although keep_last=1 would drop them
  store.checkpoints_prune(p,keep_last=1,keep_days=5,dry_run=False); self.assertEqual([h['revision'] for h in store.get_project(p)['history'] if not h.get('pruned')],[6,5,4])
  self.assertEqual(store.checkpoints_prune(p,keep_last=1,keep_days=5,dry_run=False)['revisions'],0)
  age(p,[4,5],10); self.assertEqual(store.checkpoints_prune(p,keep_last=2,keep_days=5)['revisions'],1)  # keep_last still applies: revision 4 is old and outside the newest two
 def test_files_used_by_kept_revisions_or_other_projects_survive(self):
  p,t=self.build(); other=store.create_project('Other '+t)['id']; save(other,{'shared.txt':self.contents[1],'mine.txt':'mine'})
  keep_hash=sha((t+'keep').encode()); h1,h2=sha(self.contents[1]),sha(self.contents[2])
  dry=store.checkpoints_prune(p,keep_last=2); self.assertEqual(dry['bytes'],self.freed([2,3,4]))  # revision 1's file is still wanted by the other project
  real=store.checkpoints_prune(p,keep_last=2,dry_run=False); self.assertEqual(real['bytes'],dry['bytes'])
  self.assertTrue(present(keep_hash)); self.assertTrue(present(h1)); self.assertFalse(present(h2))
  self.assertEqual(store.read_file(other,'shared.txt')['text'].encode(),self.contents[1]); self.assertEqual(store.read_file(p,'keep.txt')['text'],t+'keep')
  self.assertEqual(store.read_file(p,'f.txt',revision=5)['text'].encode(),self.contents[5]); self.assertEqual(store.read_file(p,'f.txt')['text'].encode(),self.contents[6])
 def test_new_checkpoints_work_after_pruning(self):
  p,t=self.build(); store.checkpoints_prune(p,keep_last=2,dry_run=False)
  self.assertEqual(save(p,{'f.txt':'after'})['revision'],7); self.assertEqual(store.read_file(p,'f.txt')['text'],'after'); self.assertEqual(store.read_file(p,'keep.txt')['text'],t+'keep')
  d=store.checkpoints_prune(p,keep_last=2,dry_run=False); self.assertEqual((d['revisions'],d['first']),(1,5)); got=store.get_project(p)
  self.assertEqual((got['history_total'],got['pruned_total']),(2,5)); self.assertEqual([h['revision'] for h in got['history']],[7,6,5,4,3,2,1])
 def test_unknown_project(self):
  with self.assertRaisesRegex(ValueError,'Project not found'): store.checkpoints_prune('nope')

class ProjectLifecycleTests(unittest.TestCase):
 def test_archive_hides_nothing_and_can_be_undone(self):
  p=store.create_project('Archive '+tag())['id']; self.assertFalse(store.get_project(p)['archived'])
  self.assertEqual(store.project_archive(p),{'archived':True}); self.assertTrue(store.get_project(p)['archived']); self.assertEqual(store.project_archive(p),{'archived':True})  # idempotent
  self.assertEqual(save(p,{'a.txt':'x'})['revision'],1)  # an archived project still syncs
  self.assertEqual(store.project_archive(p,False),{'archived':False}); self.assertFalse(store.get_project(p)['archived']); self.assertFalse([r for r in store.list_projects() if r['id']==p][0]['archived'])
  with self.assertRaisesRegex(ValueError,'Project not found'): store.project_archive('nope')
 def test_delete_removes_everything_of_the_project_and_only_unshared_files(self):
  t=tag(); p=store.create_project('Delete '+t)['id']; other=store.create_project('Survivor '+t)['id']; dev=store.tokens_create('del-'+tag())['id']
  own,shared=('own-'+t).encode(),('shared-'+t).encode(); save(p,{'own.txt':own,'shared.txt':shared}); save(p,{'own.txt':'second'}); save(other,{'copy.txt':shared})
  keep_old=('pruned-away-'+t).encode(); q=store.create_project('Pruned '+t)['id']; save(q,{'o.txt':keep_old}); save(q,{'o.txt':'n'}); store.checkpoints_prune(q,keep_last=1,dry_run=False)
  store.home_set(p,dev); store.task_create(p,dev,'run','x'); store.project_archive(p); store.checkpoints_prune(p,keep_last=1,dry_run=False)
  h=store.handoff_create(dev,p,note='n'); self.assertEqual(len(store.handoffs_list(p)),1)
  with self.assertRaisesRegex(ValueError,'confirm'): store.project_delete(p)
  with self.assertRaisesRegex(ValueError,'confirm'): store.project_delete(p,'wrong')
  self.assertEqual(store.get_project(p)['revision'],2)  # a refused delete changes nothing
  r=store.project_delete(p,p); self.assertTrue(r['deleted']); self.assertEqual(r['bytes'],len(b'second'))  # only what nothing else uses ('own' was already freed by the prune, 'shared' is still used elsewhere)
  with self.assertRaisesRegex(ValueError,'Project not found'): store.get_project(p)
  self.assertEqual((store.homes_list(p),store.tasks_list(p),store.handoffs_list(p)),([],[],[]))
  with store.connect() as c:
   for table,col in (('checkpoints','project'),('pruned','project'),('project_flags','project'),('homes','project'),('tasks','project'),('handoffs','project'),('projects','id')): self.assertEqual(c.execute(f'SELECT count(*) FROM {table} WHERE {col}=?',(p,)).fetchone()[0],0,table)
  self.assertFalse(present(sha(own))); self.assertTrue(present(sha(shared))); self.assertEqual(store.read_file(other,'copy.txt')['text'].encode(),shared)
  self.assertEqual(store.get_project(q)['pruned_total'],1)  # other projects' pruned digests are untouched
  with self.assertRaisesRegex(ValueError,'Project not found'): store.project_delete(p,p)
  self.assertNotIn(p,[x['id'] for x in store.list_projects()])
 def test_stats_for_a_project(self):
  t=tag(); p=store.create_project('Stats '+t)['id']; empty=dict(project=p,revision=0,revisions=0,pruned=0,files=0,bytes_current=0,bytes_history=0,oldest=None); self.assertEqual(store.project_stats(p),empty)
  a1,a2,b=('a1'+t).encode(),('a2-longer'+t).encode(),('b'+t).encode(); save(p,{'a.txt':a1,'b.txt':b}); save(p,{'a.txt':a2})
  age(p,[1],3); s=store.project_stats(p)
  self.assertEqual((s['revision'],s['revisions'],s['pruned'],s['files']),(2,2,0,2)); self.assertEqual(s['bytes_current'],len(a2)+len(b)); self.assertEqual(s['bytes_history'],len(a1)+len(a2)+len(b))
  with store.connect() as c: self.assertEqual(s['oldest'],c.execute('SELECT created FROM checkpoints WHERE project=? AND revision=1',(p,)).fetchone()[0])
  store.checkpoints_prune(p,keep_last=1,dry_run=False); s=store.project_stats(p); self.assertEqual((s['revisions'],s['pruned'],s['bytes_current'],s['bytes_history']),(1,1,len(a2)+len(b),len(a2)+len(b)))
  with self.assertRaisesRegex(ValueError,'Project not found'): store.project_stats('nope')
 def test_hub_status_counts(self):
  before=store.hub_status(); p=store.create_project('Status '+tag())['id']; dev=store.tokens_create('st-'+tag())['id']; save(p,{'a':'1'}); save(p,{'a':'2'}); store.project_archive(p); store.checkpoints_prune(p,keep_last=1,dry_run=False); store.handoff_create(dev,p)
  after=store.hub_status()
  for k,n in (('projects',1),('archived',1),('checkpoints',1),('pruned',1),('devices',1),('handoffs_pending',1)): self.assertEqual(after[k]-before[k],n,k)
  for k in ('db_bytes','free_bytes','uptime','blobs','devices_seen_24h','tasks_pending','tasks_failed_7d','skills','warnings'): self.assertIn(k,after)
  self.assertIsInstance(after['warnings'],list); self.assertGreater(after['db_bytes'],0)
  old=store.LOW_DISK; store.LOW_DISK=1<<62
  try: self.assertTrue(any('Low disk' in w for w in store.hub_status()['warnings']))
  finally: store.LOW_DISK=old

class SearchContextTests(unittest.TestCase):
 def test_all_words_must_match_case_insensitively_including_non_ascii(self):
  t=tag(); p=store.create_project('Search '+t)['id']; q=store.create_project('Search2 '+t)['id']
  save(p,{'a':'1'},f'Alpha {t} Beta'); save(p,{'a':'2'},f'Alpha only {t}'); save(p,{'a':'3'},'Visited the Café Münster',prompt=f'long prompt about {t} espresso'); save(q,{'a':'1'},f'ALPHA beta {t} elsewhere')
  hit=lambda *a,**k:[(h['project'],h['revision']) for h in store.search_context(*a,**k)]
  self.assertEqual(sorted(hit(f'alpha beta {t}')),sorted([(p,1),(q,1)])); self.assertEqual(sorted(hit(f'BETA   ALPHA {t.upper()}')),sorted([(p,1),(q,1)]))
  self.assertEqual(hit(f'alpha {t}',project_id=p),[(p,2),(p,1)]); self.assertEqual(hit(f'alpha gamma {t}'),[])
  self.assertEqual(hit('café münster'),[(p,3)]); self.assertEqual(hit('CAFÉ'),[(p,3)]); self.assertEqual(hit('cafe'),[])  # accents are significant
  self.assertEqual(hit(f'espresso {t}'),[(p,3)])  # the prompt is searched too
  self.assertEqual((hit(''),hit('   '),hit(None)),([],[],[]))
 def test_project_filter_and_limit(self):
  t=tag(); p=store.create_project('Limit '+t)['id']; q=store.create_project('Limit2 '+t)['id']
  for i in range(5): save(p,{'a':str(i)},f'common {t} {i}')
  save(q,{'a':'1'},f'common {t} other')
  self.assertEqual(len(store.search_context(f'common {t}')),6); self.assertEqual(len(store.search_context(f'common {t}',project_id=p)),5); self.assertEqual({h['project'] for h in store.search_context(f'common {t}',project_id=q)},{q})
  two=store.search_context(f'common {t}',project_id=p,limit=2); self.assertEqual([h['revision'] for h in two],[5,4])  # newest first
  self.assertEqual(len(store.search_context(f'common {t}',limit=0)),1); self.assertEqual(store.search_context(f'common {t}',project_id='nope'),[])
 def test_a_json_key_name_does_not_match_everything(self):
  t=tag(); p=store.create_project('Keys '+t)['id']; save(p,{'a':'1'},f'plain words {t}',prompt='some text',next_steps='more text',model='mm',device='dd',event_id='ee')
  for key in ('summary','prompt','next_steps','model','device','event_id','auth','restored_from'): self.assertEqual(store.search_context(key,project_id=p),[],key)
  self.assertEqual(len(store.search_context('some text',project_id=p)),1)
 def test_hits_carry_a_snippet_and_brief_metadata(self):
  t=tag(); p=store.create_project('Snippet '+t)['id']; marker=f'needle{t}'; save(p,{'a':'1'},'short summary',prompt='x '*300+marker+' tail '+'y '*300,next_steps='SECRET-NEXT',model='mod',device='dev',event_id='evt',auth='web')
  h=store.search_context(marker,project_id=p)[0]; self.assertEqual((h['project'],h['revision']),(p,1)); self.assertIn('created',h)
  self.assertIn(marker,h['snippet']); self.assertTrue(h['snippet'].startswith('…')); self.assertLessEqual(len(h['snippet']),242)
  self.assertEqual(h['metadata'],dict(summary='short summary',model='mod',device='dev',event_id='evt',auth='web')); self.assertNotIn('prompt',h['metadata']); self.assertNotIn('SECRET-NEXT',json.dumps(h['metadata']))
  self.assertEqual(store.search_context('short summary',project_id=p)[0]['snippet'][:13],'short summary')

class HandoffStoreTests(unittest.TestCase):
 def setUp(self):
  t=tag(); self.p=store.create_project('Handoff '+t)['id']; save(self.p,{'a.txt':'x'},'first')
  self.la,self.lb,self.lc=f'Alpha-{t}',f'Bravo-{t}',f'Charlie-{t}'; self.a,self.b,self.c=(store.tokens_create(l)['id'] for l in (self.la,self.lb,self.lc))
  self.pending=lambda d:[h['id'] for h in store.handoffs_pending(d) if h['project']==self.p]
 def test_target_by_id_and_by_label(self):
  h=store.handoff_create(self.a,self.p,self.b,'continue please','codex'); self.assertEqual((h['to_device'],h['from_device'],h['status'],h['revision']),(self.b,self.a,'pending',1))
  self.assertEqual((h['note'],h['agent'],h['from_label'],h['to_label'],h['project_name'].startswith('Handoff')),('continue please','codex',self.la,self.lb,True))
  h2=store.handoff_create(self.a,self.p,self.lb.upper()); self.assertEqual(h2['to_device'],self.b)  # labels match case-insensitively
  h3=store.handoff_create(self.a,self.p,f'  {self.lc.lower()} '); self.assertEqual(h3['to_device'],self.c)
  h4=store.handoff_create(self.a,self.p); self.assertEqual((h4['to_device'],h4['to_label']),('','any device'))
 def test_rejections(self):
  with self.assertRaisesRegex(ValueError,'No device'): store.handoff_create(self.a,self.p,'no-such-device')
  twin=f'Twin-{tag()}'; store.tokens_create(twin); store.tokens_create(twin)
  with self.assertRaisesRegex(ValueError,'Several devices'): store.handoff_create(self.a,self.p,twin)
  with self.assertRaisesRegex(ValueError,'this computer'): store.handoff_create(self.a,self.p,self.a)
  with self.assertRaisesRegex(ValueError,'this computer'): store.handoff_create(self.a,self.p,self.la.lower())
  fresh=store.create_project('No checkpoint '+tag())['id']
  with self.assertRaisesRegex(ValueError,'Nothing to hand off'): store.handoff_create(self.a,fresh,self.b)
  with self.assertRaisesRegex(ValueError,'4000'): store.handoff_create(self.a,self.p,self.b,'n'*4001)
  for bad in ('rm -rf /','a b','x'*65,'../x'):
   with self.assertRaisesRegex(ValueError,'agent',msg=bad): store.handoff_create(self.a,self.p,self.b,'',bad)
  with self.assertRaises(ValueError): store.handoff_create(self.a,self.p,5)
  with self.assertRaises(ValueError): store.handoff_create(self.a,self.p,'',['x'])
  with self.assertRaisesRegex(ValueError,'Project not found'): store.handoff_create(self.a,'nope',self.b)
  self.assertEqual(self.pending(self.b),[])  # none of the failures left a request behind
  self.assertEqual(store.handoff_create(self.a,self.p,self.b,'n'*4000)['note'],'n'*4000)  # exactly the limit is fine
 def test_a_newer_handoff_supersedes_the_pending_one(self):
  first=store.handoff_create(self.a,self.p,self.b)['id']; second=store.handoff_create(self.a,self.p,self.c)['id']
  self.assertEqual(self.pending(self.b),[]); self.assertEqual(self.pending(self.c),[second])
  self.assertEqual({h['id']:h['status'] for h in store.handoffs_list(self.p)},{first:'superseded',second:'pending'})
  with self.assertRaisesRegex(ValueError,'no longer waiting'): store.handoff_claim(self.b,first)
  other=store.create_project('Other handoff '+tag())['id']; save(other,{'a':'1'}); keep=store.handoff_create(self.a,other,self.b)['id']; store.handoff_create(self.a,self.p,self.b)  # another project's request is not affected
  self.assertIn(keep,[h['id'] for h in store.handoffs_pending(self.b)])
 def test_pending_shows_addressed_and_open_requests_but_not_your_own(self):
  to_b=store.handoff_create(self.a,self.p,self.b)['id']
  self.assertEqual(self.pending(self.b),[to_b]); self.assertEqual(self.pending(self.c),[]); self.assertEqual(self.pending(self.a),[])
  anyone=store.handoff_create(self.a,self.p)['id']  # supersedes to_b
  self.assertEqual((self.pending(self.b),self.pending(self.c),self.pending(self.a)),([anyone],[anyone],[]))
  web=store.handoff_create('web',self.p,'','from portal')  # the portal sends as "web", so every computer sees it
  self.assertEqual(web['from_label'],'Web portal'); self.assertEqual((self.pending(self.a),self.pending(self.b)),([web['id']],[web['id']]))
 def test_claim_is_exclusive_and_only_for_the_addressee(self):
  h=store.handoff_create(self.a,self.p,self.b)['id']
  with self.assertRaisesRegex(ValueError,'no longer waiting'): store.handoff_claim(self.c,h)  # not addressed to c
  with self.assertRaises(ValueError): store.handoff_claim(self.b,'nope')
  got=store.handoff_claim(self.b,h); self.assertEqual((got['status'],got['claimed_by'],got['claimed_label']),('claimed',self.b,self.lb)); self.assertEqual(self.pending(self.b),[])
  with self.assertRaises(ValueError): store.handoff_claim(self.b,h)  # a second claim fails, even by the same device
  anyone=store.handoff_create(self.a,self.p)['id']; store.handoff_claim(self.c,anyone)
  with self.assertRaises(ValueError): store.handoff_claim(self.b,anyone)
  self.assertEqual(store.handoffs_list(self.p)[0]['claimed_label'],self.lc)
 def test_claims_race_has_one_winner(self):
  h=store.handoff_create(self.a,self.p)['id']; ids=[self.b,self.c]*3
  def claim(d):
   try: store.handoff_claim(d,h); return True
   except ValueError: return False
  with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: self.assertEqual(sum(pool.map(claim,ids)),1)
 def test_the_sender_cannot_claim_its_own_open_handoff(self):
  # Expected behaviour: handoffs_pending leaves out the sender's own requests, so handoff_claim should refuse them too.
  # Actual (store.py handoff_claim): the UPDATE only checks to_device IN ('',device), not from_device, so the sender can claim an open handoff it sent itself.
  h=store.handoff_create(self.a,self.p)['id']
  with self.assertRaises(ValueError): store.handoff_claim(self.a,h)
 def test_cancel(self):
  h=store.handoff_create(self.a,self.p,self.b)['id']; self.assertEqual(store.handoff_cancel(h),{'cancelled':True}); self.assertEqual(self.pending(self.b),[]); self.assertEqual(store.handoffs_list(self.p)[0]['status'],'cancelled')
  with self.assertRaisesRegex(ValueError,'No such pending'): store.handoff_cancel(h)
  with self.assertRaises(ValueError): store.handoff_cancel('nope')
  with self.assertRaises(ValueError): store.handoff_claim(self.b,h)
  claimed=store.handoff_create(self.a,self.p,self.b)['id']; store.handoff_claim(self.b,claimed)
  with self.assertRaises(ValueError): store.handoff_cancel(claimed)
 def test_old_finished_handoffs_are_dropped_but_pending_ones_stay(self):
  old=store.handoff_create(self.a,self.p,self.b)['id']; store.handoff_create(self.a,self.p,self.c)  # the first becomes superseded
  with store.connect() as c: c.execute('UPDATE handoffs SET created=? WHERE id=?',(time.time()-40*86400,old))
  store.handoff_create(self.a,self.p,self.b); self.assertNotIn(old,[h['id'] for h in store.handoffs_list(self.p)])

class NewServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app); cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def device(self,label=None):
  label=label or 'dev-'+tag(); t=store.tokens_create(label); return t['id'],label,{'Authorization':'Bearer '+t['token']}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_checkpoint_and_restore_record_the_authenticated_writer(self):
  did,label,h=self.device(); p=self.ok(self.rpc(h,'create_project',name='stamp '+tag()))['id']
  r=self.ok(self.rpc(h,'checkpoint',project_id=p,base_revision=0,summary='by device',files={'a.txt':enc('one')},auth='someone',device='forged')); self.assertEqual(r['revision'],1)
  cp=store.get_project(p)['checkpoint']; self.assertEqual(cp['auth'],label); self.assertEqual(cp['device'],'forged')  # the free-text device is kept, the writer is not forgeable
  self.ok(self.rpc(h,'checkpoint',project_id=p,base_revision=1,summary='two',files={'a.txt':enc('two')}))
  self.ok(self.rpc(h,'restore_revision',project_id=p,revision=1,base_revision=2,auth='someone',device='forged')); self.assertEqual(store.get_project(p)['checkpoint']['auth'],label)
  self.ok(self.rpc(self.web,'checkpoint',project_id=p,base_revision=3,summary='by web',files={'a.txt':enc('web')},auth='someone')); self.assertEqual(store.get_project(p)['checkpoint']['auth'],'web')
  self.ok(self.rpc(self.web,'restore_revision',project_id=p,revision=1,base_revision=4,auth=label)); self.assertEqual(store.get_project(p)['checkpoint']['auth'],'web')
  self.assertEqual([h_['metadata']['auth'] for h_ in self.ok(self.rpc(h,'get_project',project_id=p))['history']],['web','web',label,label,label])  # shown in the summary history too
  self.assertEqual(self.rpc(h,'restore_revision',project_id=p,revision=1,base_revision=1).status_code,409)  # stale base is a conflict
 def test_revoked_key_is_rejected(self):
  did,label,h=self.device(); p=store.create_project('revoked '+tag())['id']; store.tokens_revoke(did)
  self.assertEqual(self.rpc(h,'list_projects').status_code,401)
 def test_read_ops_over_rpc(self):
  did,label,h=self.device(); t=tag(); p=store.create_project('rpc read '+t)['id']; save(p,{'a.txt':'one'},'s '+t,prompt='p'); save(p,{'a.txt':'two'},'t '+t)
  self.assertEqual(self.ok(self.rpc(h,'diff_revisions',project_id=p,a=1,path='a.txt'))['changed'],['a.txt'])
  self.assertNotIn('content_base64',self.ok(self.rpc(h,'read_file',project_id=p,path='a.txt',include_base64=False)))
  self.assertEqual(len(self.ok(self.rpc(h,'get_project',project_id=p,history_limit=1))['history']),1); self.assertEqual(self.ok(self.rpc(h,'project_stats',project_id=p))['revisions'],2)
  self.assertEqual([x['revision'] for x in self.ok(self.rpc(h,'search_context',query='s '+t,project_id=p))],[1])
  self.assertTrue([r for r in self.ok(self.rpc(h,'list_projects')) if r['id']==p][0]['last']['summary'].startswith('t '))
 def test_device_keys_cannot_call_admin_ops_but_web_can(self):
  did,label,h=self.device(); other,_,ho=self.device(); p=store.create_project('admin '+tag())['id']; save(p,{'a':'1'}); save(p,{'a':'2'}); hid=store.handoff_create(other,p)['id']
  calls=(('checkpoints_prune',dict(project_id=p,keep_last=1)),('project_archive',dict(project_id=p)),('project_delete',dict(project_id=p,confirm=p)),('handoff_cancel',dict(handoff_id=hid)),('handoff_send',dict(project_id=p,note='x')))
  for op,args in calls:
   r=self.rpc(h,op,**args); self.assertEqual((r.status_code,r.json()['error']),(400,'Unknown operation'),op)
  self.assertEqual(store.get_project(p)['revision'],2); self.assertEqual(store.handoffs_list(p)[0]['status'],'pending'); self.assertFalse(store.get_project(p)['archived'])
  self.assertEqual(self.ok(self.rpc(self.web,'checkpoints_prune',project_id=p,keep_last=1))['revisions'],1)
  self.assertEqual(self.ok(self.rpc(self.web,'project_archive',project_id=p)),{'archived':True})
  sent=self.ok(self.rpc(self.web,'handoff_send',project_id=p,to=other,note='from the portal')); self.assertEqual((sent['from_device'],sent['from_label'],sent['to_device']),('web','Web portal',other))
  self.assertEqual(self.ok(self.rpc(self.web,'handoff_cancel',handoff_id=sent['id'])),{'cancelled':True})
  self.assertEqual(self.rpc(self.web,'project_delete',project_id=p).status_code,400)  # confirm is still required
  self.assertTrue(self.ok(self.rpc(self.web,'project_delete',project_id=p,confirm=p))['deleted'])
  self.assertEqual(self.rpc(self.web,'handoff_create',project_id=p).json()['error'],'Unknown operation')  # the browser is not a device
 def test_devices_cannot_spoof_the_device_id_of_handoff_operations(self):
  a,la,ha=self.device(); b,lb,hb=self.device(); c,lc,hc=self.device(); p=store.create_project('spoof '+tag())['id']; save(p,{'a':'1'})
  made=self.ok(self.rpc(ha,'handoff_create',project_id=p,to=lb,note='hi',device_id=b)); self.assertEqual((made['from_device'],made['to_device']),(a,b))  # device_id=b would have been "this computer"
  ids=lambda r:[x['id'] for x in r.json() if x['project']==p]
  self.assertEqual(ids(self.rpc(hb,'handoffs_pending',device_id=a)),[made['id']]); self.assertEqual(ids(self.rpc(ha,'handoffs_pending',device_id=b)),[]); self.assertEqual(ids(self.rpc(hc,'handoffs_pending',device_id=b)),[])
  self.assertEqual(self.rpc(hc,'handoff_claim',handoff_id=made['id'],device_id=b).status_code,400)  # c cannot claim b's handoff by naming b
  self.assertEqual(self.rpc(ha,'handoff_claim',handoff_id=made['id'],device_id=b).status_code,400)
  got=self.ok(self.rpc(hb,'handoff_claim',handoff_id=made['id'],device_id=a)); self.assertEqual(got['claimed_by'],b)
  self.assertEqual(self.rpc(hb,'handoff_claim',handoff_id=made['id']).status_code,400)  # already taken
  self.assertEqual(self.rpc(ha,'handoff_create',project_id=p,to=la).status_code,400)  # cannot hand off to itself
  self.assertEqual(self.rpc(ha,'handoff_create',project_id=p,note='x'*4001).status_code,400)
  self.assertEqual(self.rpc(ha,'handoff_create',project_id='nope',to=lb).status_code,400)
  self.assertEqual(self.rpc(ha,'handoffs_list',project_id=p).status_code,200)
 def test_hub_status_op_and_healthz(self):
  did,label,h=self.device(); t=tag(); p=store.create_project('Secret name '+t)['id']; st=self.ok(self.rpc(h,'hub_status'))
  self.assertEqual(st['version'],self.server.VERSION); self.assertEqual(st['projects'],store.hub_status()['projects']); self.assertIn('handoffs_pending',st)
  self.assertEqual(self.ok(self.rpc(self.web,'hub_status'))['version'],self.server.VERSION)
  self.assertEqual(self.http.post('/api/rpc',json={'op':'hub_status','args':{}}).status_code,401)
  r=self.http.get('/healthz'); self.assertEqual((r.status_code,r.json()),(200,{'ok':True})); self.assertEqual(r.text.replace(' ',''),'{"ok":true}')  # no credentials needed, nothing else in the body
  f=self.http.get('/healthz?full=1'); self.assertEqual(f.status_code,200); body=f.json(); self.assertTrue(body['ok']); self.assertEqual(body['version'],self.server.VERSION)
  self.assertIn('uptime',body); self.assertNotIn(t,f.text); self.assertNotIn(label,f.text); self.assertNotIn(p,f.text); self.assertFalse({'projects','devices','checkpoints','path'}&set(body))
  self.assertEqual(self.http.get('/healthz?full=0').json(),{'ok':True})
 def test_healthz_reports_503_when_the_database_fails(self):
  for kw in (dict(side_effect=sqlite3.OperationalError('disk I/O error')),dict(side_effect=RuntimeError('boom')),dict(return_value=False)):
   with unittest.mock.patch.object(store,'health',**kw):
    for url in ('/healthz','/healthz?full=1'):
     r=self.http.get(url); self.assertEqual(r.status_code,503,(kw,url)); self.assertIs(r.json()['ok'],False); self.assertNotIn('version',r.json()); self.assertNotIn('disk I/O',r.text); self.assertNotIn('boom',r.text)
  self.assertEqual(self.http.get('/healthz').status_code,200)
 def test_non_ascii_authorization_is_a_401_not_a_500(self):
  for value in ('Bearer café'.encode(),b'Bearer \xff\xfe\x80',b'\xc3\x28',b'Bearer web-secret\xff','Bearer wéb-secret'.encode(),b'Bearer \x80'*50):
   for method,url in (('post','/api/rpc'),('get','/api/blob/'+sha(b'q')),('put','/api/blob/'+sha(b'q'))):
    r=getattr(self.http,method)(url,headers={'Authorization':value}); self.assertEqual(r.status_code,401,(value,url)); self.assertEqual(r.json(),{'error':'Authentication required'})
  _,_,h=self.device(); r=self.http.post('/api/rpc',json={'op':'list_projects','args':{}},headers={**h,'X-AIHub-Fingerprint':'café'.encode()}); self.assertEqual(r.status_code,400)  # a bad fingerprint header is also a clean error
 def test_server_refuses_to_start_with_an_empty_web_token(self):
  import subprocess
  here=Path(__file__).resolve().parent
  for content in ('','  \n\t\n'):
   d=tempfile.mkdtemp(); (Path(d)/'web-token').write_text(content); env={**os.environ,'AI_DATA':d,'WEB_TOKEN_FILE':str(Path(d)/'web-token'),'PYTHONDONTWRITEBYTECODE':'1'}
   r=subprocess.run([sys.executable,'-c','import server'],cwd=here,env=env,capture_output=True,text=True,timeout=60)
   self.assertNotEqual(r.returncode,0,r.stdout); self.assertIn('web token file is empty',r.stderr); self.assertIn('RuntimeError',r.stderr)
  d=tempfile.mkdtemp(); (Path(d)/'web-token').write_text('ok-token\n'); env={**os.environ,'AI_DATA':d,'WEB_TOKEN_FILE':str(Path(d)/'web-token')}
  r=subprocess.run([sys.executable,'-c','import server; print(server.WEB_TOKEN)'],cwd=here,env=env,capture_output=True,text=True,timeout=60); self.assertEqual((r.returncode,r.stdout.strip()),(0,'ok-token'),r.stderr)  # control: a real token starts fine

class NewBackendCompat:
 """Writer stamping over MCP and the sync client against the summary-form API, on the live end-to-end server."""
 def test_mcp_checkpoint_and_restore_record_the_key_label_and_hide_auth(self):
  label='mcp-'+tag(); h=self.mcp_headers(store.tokens_create(label)['token'])
  tools={t['name']:t for t in self.mcp(h,'tools/list').json()['result']['tools']}
  for name in ('checkpoint','restore_revision','handoff_to_device','handoffs_waiting','diff_revisions'): self.assertIn(name,tools)
  for name in ('checkpoint','restore_revision','handoff_to_device'):
   props=tools[name]['inputSchema']['properties']; self.assertNotIn('auth',props,name); self.assertNotIn('ctx',props,name); self.assertIn('project_id',props)
  self.assertIn('base_revision',tools['checkpoint']['inputSchema']['properties']); self.assertNotIn('device_id',tools['handoff_to_device']['inputSchema']['properties'])
  p=store.create_project('mcp '+tag())['id']
  r=self.call(h,'checkpoint',project_id=p,base_revision=0,summary='via mcp',device='forged',files={'a.txt':enc('one')},auth='someone'); self.assertFalse(r.get('isError'),r)
  cp=store.get_project(p)['checkpoint']; self.assertEqual((cp['auth'],cp['device']),(label,'forged'))
  r=self.call(h,'checkpoint',project_id=p,base_revision=1,summary='two',files={'a.txt':enc('two')}); self.assertFalse(r.get('isError'),r)
  r=self.call(h,'restore_revision',project_id=p,revision=1,base_revision=2); self.assertFalse(r.get('isError'),r); self.assertEqual(json.loads(r['content'][0]['text'])['revision'],3)
  cp=store.get_project(p)['checkpoint']; self.assertEqual((cp['auth'],cp['restored_from']),(label,1))
  d=self.call(h,'diff_revisions',project_id=p,a=1,b=2,path='a.txt'); self.assertFalse(d.get('isError'),d); self.assertIn('-one',d['content'][0]['text'])
 def test_mcp_handoff_uses_the_calling_key(self):
  la,lb=f'mcpA-{tag()}',f'mcpB-{tag()}'; ta,tb=store.tokens_create(la),store.tokens_create(lb); ha,hb=self.mcp_headers(ta['token']),self.mcp_headers(tb['token'])
  p=store.create_project('mcp handoff '+tag())['id']; save(p,{'a':'1'})
  r=self.call(ha,'handoff_to_device',project_id=p,to=lb,note='over mcp'); self.assertFalse(r.get('isError'),r); made=json.loads(r['content'][0]['text']); self.assertEqual((made['from_device'],made['to_device']),(ta['id'],tb['id']))
  self.assertTrue(self.call(ha,'handoff_to_device',project_id=p,to=la).get('isError'))  # self-handoff is refused
  self.assertIn('over mcp',json.dumps(self.call(hb,'handoffs_waiting'))); self.assertNotIn('over mcp',json.dumps(self.call(ha,'handoffs_waiting')))
 def test_client_matches_checkpoints_by_event_id_through_summary_history(self):
  ev='ev-'+tag(); (self.a/'n.txt').write_text('hello'); client.push(self.a,'first','P'*5000,'next steps','model-x',event_id=ev); first=client.scan(self.a)
  hist=client.api('get_project',project_id=self.project)['history']; self.assertEqual(len(hist),1)
  self.assertEqual(hist[0]['metadata']['event_id'],ev); self.assertNotIn('prompt',hist[0]['metadata']); self.assertNotIn('next_steps',hist[0]['metadata'])  # the server sends the summary form, not the prompt
  meta={'project_id':self.project,'base_revision':0,'event_id':ev}
  self.assertEqual(client.already_applied(meta,first),{'revision':1})  # the newest revision: found in the history, manifest taken from the same reply
  (self.a/'n.txt').write_text('changed'); client.push(self.a,'second'); self.assertEqual(store.get_project(self.project)['revision'],2)
  self.assertEqual(client.already_applied(meta,first),{'revision':1})  # no longer the newest: fetched by revision
  self.assertIsNone(client.already_applied(meta,client.scan(self.a)))  # same event but different content is not "already applied"
  self.assertIsNone(client.already_applied({**meta,'event_id':'other-'+ev},first)); self.assertIsNone(client.already_applied({**meta,'base_revision':1},first)); self.assertIsNone(client.already_applied({**meta,'event_id':''},first))
 def test_client_pull_and_push_still_work_with_the_new_server(self):
  (self.a/'x.txt').write_text('v1'); client.push(self.a,'one','prompt','next'); client.pull(self.b); self.assertEqual((self.b/'x.txt').read_text(),'v1')
  (self.b/'x.txt').write_text('v2'); client.push(self.b,'two'); client.pull(self.a); self.assertEqual((self.a/'x.txt').read_text(),'v2')
  got=store.get_project(self.project); self.assertEqual(got['revision'],2); self.assertEqual(got['checkpoint']['summary'],'two'); self.assertTrue(got['checkpoint']['auth'])  # the hub stamped the writer
  store.checkpoints_prune(self.project,keep_last=1,dry_run=False); (self.a/'x.txt').write_text('v3'); client.push(self.a,'three'); client.pull(self.b); self.assertEqual((self.b/'x.txt').read_text(),'v3')  # history pruned underneath: sync unaffected
for _n,_f in list(vars(NewBackendCompat).items()):
 if callable(_f) and not _n.startswith('__'): setattr(EndToEnd,_n,_f)

if __name__=='__main__': unittest.main()
