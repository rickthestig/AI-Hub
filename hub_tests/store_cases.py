"""Store basics: history, conflicts, tokens, client round trips, file-size limits."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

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
  saved=client.api,client._request,client.fetch_file; client.api=lambda op,**args:getattr(store,op)(**{k:v for k,v in args.items() if not k.startswith('_')}); client._request=fake_request
  try:
   p=store.create_project('Client')['id']; roots=[]
   for _ in range(2):
    r=client.Path(tempfile.mkdtemp()); client.save(r/'.aihub'/'state.json',{'project':p,'revision':0,'manifest':{}}); roots.append(r)
   a,b=roots; (a/'hello.txt').write_text('first'); (a/'.env').write_text('excluded')
   client.push(a,'first','prompt','continue','test')
   client.fetch_file=lambda project,name,h,revision,dest,caps,part=None,basis=None:dest.write_bytes(base64.b64decode(store.read_file(project,name,revision)['content_base64']))
   client.pull(b)
   self.assertEqual((b/'hello.txt').read_text(),'first'); self.assertFalse((b/'.env').exists())
   (a/'hello.txt').write_text('remote'); client.push(a,'second'); (b/'hello.txt').write_text('local')
   with self.assertRaisesRegex(RuntimeError,'Local edits'): client.pull(b)
   self.assertEqual((b/'hello.txt').read_text(),'local')
   with self.assertRaisesRegex(ValueError,'Conflict'): client.push(b,'conflicting')
   self.assertTrue((b/'.aihub'/'pending.json').exists())
  finally: client.api,client._request,client.fetch_file=saved
 def test_scan_and_rule_for_a_project_without_file_limit(self):
  p=store.create_project('ClientRule')['id']
  root=client.Path(tempfile.mkdtemp()); client.save(root/'.aihub'/'state.json',{'project':p,'revision':0,'manifest':{}})
  real=client.api; client.api=lambda op,**kw:getattr(store,op)(**{k:v for k,v in kw.items() if not k.startswith('_')})
  try:
   self.assertFalse(client.project_rule(root))
   store.project_limit(p,True); self.assertTrue(client.project_rule(root))
   old=client.MAX_FILE; client.MAX_FILE=100
   try:
    (root/'big.bin').write_bytes(b'z'*200)
    with self.assertRaisesRegex(RuntimeError,'limit'): client.scan(root)
    self.assertIn('big.bin',client.scan(root,True))  # the exempt project scans the same tree
   finally: client.MAX_FILE=old
   def unknown(op,**kw): raise RuntimeError('Unknown operation')
   client.api=unknown; self.assertFalse(client.project_rule(root))  # an older hub: the default limits apply
   self.assertFalse(client.project_rule(root,offline=True))
  finally: client.api=real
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
  r=client.Path(tempfile.mkdtemp())
  try: (r/'link').symlink_to(tempfile.gettempdir(),target_is_directory=True)
  except OSError: self.skipTest('creating symlinks needs a privilege this account lacks (Windows without developer mode)')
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
 def test_no_file_limit_is_a_per_project_rule(self):
  p=store.create_project('NoLimit')['id']; q=store.create_project('Limited')['id']
  store.MAX_FILE=1000; store.MAX_CHECKPOINT=1500
  self.assertEqual(store.project_rule(p)['no_file_limit'],False); self.assertEqual(store.upload_limit(p),1000)
  self.assertEqual(store.project_limit(p),{'no_file_limit':True}); self.assertEqual(store.project_rule(p)['no_file_limit'],True)
  self.assertEqual(store.upload_limit(p),None); self.assertEqual(store.upload_limit(q),1000); self.assertEqual(store.upload_limit(''),1000)
  big=b'z'*1001
  with self.assertRaisesRegex(ValueError,'Limit'): store.checkpoint(q,0,'x',files={'a':base64.b64encode(big).decode()})  # without the rule the default limits stay
  self.assertEqual(store.checkpoint(p,0,'big',files={'a':base64.b64encode(big).decode()})['revision'],1)  # the exempt project saves the same file
  big2=b'q'*2000
  spool=client.Path(tempfile.mkdtemp())/'spool'; spool.write_bytes(big2)  # a closed file: Windows cannot reopen an open NamedTemporaryFile
  self.assertEqual(store.put_blob_file(sha(big2),spool)['stored'],True)
  with self.assertRaisesRegex(ValueError,'does not match'): store.put_blob_file(sha(b'other'),spool)
  real=store.MAX_BLOB; store.MAX_BLOB=1999
  try:
   with self.assertRaisesRegex(ValueError,'largest single file'): store.put_blob_file(sha(big2),spool)  # the database's own ceiling holds even when exempt
  finally: store.MAX_BLOB=real
  self.assertIsNone(store.blob_size(sha(b'other')))  # a mismatching spooled upload stored nothing
  self.assertEqual(store.checkpoint(p,1,'by hash',hashes={'b.bin':sha(big2)})['revision'],2)  # over both default caps: fine while exempt
  self.assertEqual(b''.join(store.iter_blob(sha(big2))),big2)
  self.assertEqual(store.project_limit(p,False),{'no_file_limit':False})
  with self.assertRaisesRegex(ValueError,'Limit'): store.checkpoint(p,2,'x',hashes={'c.bin':sha(big2)})  # rule lifted: the limits apply again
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
