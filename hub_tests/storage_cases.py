"""Files stored in parts, file sizes and storage totals."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

class PartsStoreTests(unittest.TestCase):
 def put(self,data,size=1000,skip=()):
  h=sha(data); pieces=[data[i:i+size] for i in range(0,len(data),size)]
  for seq,piece in enumerate(pieces):
   if seq not in skip: store.blob_part_put(h,seq,len(pieces),piece)
  return h
 def test_parts_are_validated_and_a_wrong_whole_file_is_discarded(self):
  h=sha(b'expected')
  for seq,parts in ((-1,2),(2,2),(0,0),(True,2),(0,store.MAX_PARTS+1)):
   with self.assertRaises(ValueError): store.blob_part_put(h,seq,parts,b'x')
  with self.assertRaisesRegex(ValueError,'1 byte'): store.blob_part_put(h,0,1,b'')
  with self.assertRaisesRegex(ValueError,'Parts are missing'): store.blob_finish(None,h)
  store.blob_part_put(h,0,1,b'something else')
  with self.assertRaisesRegex(ValueError,'does not match'): store.blob_finish(None,h)
  self.assertEqual(store.blob_parts(h),{'complete':False,'parts':0,'have':[]})  # nothing of the bad upload is kept
  self.assertIsNone(store.blob_size(h))
 def test_a_changed_part_count_starts_over_and_a_finished_file_is_final(self):
  data=os.urandom(3000); h=self.put(data,skip=(1,))
  self.assertEqual(store.blob_parts(h)['have'],[0,2])
  store.blob_part_put(h,0,2,data[:1500])  # the sender now uses another part size
  self.assertEqual(store.blob_parts(h),{'complete':False,'parts':2,'have':[0]})
  store.blob_part_put(h,1,2,data[1500:])
  self.assertEqual(store.blob_finish(None,h)['size'],3000)
  self.assertEqual(store.blob_part_put(h,0,2,b'late'),{'hash':h,'complete':True})  # nothing can be added to a finished file
  self.assertEqual(store.blob_finish(None,h),{'hash':h,'complete':True})
  self.assertEqual(b''.join(store.iter_blob(h,chunk=700)),data)
 def test_a_file_in_parts_is_versioned_measured_pruned_and_collected(self):
  p=store.create_project('parts '+tag())['id']; store.project_limit(p)
  data=os.urandom(5000); h=self.put(data)
  with self.assertRaisesRegex(ValueError,'not uploaded yet'): store.checkpoint(p,0,'early',hashes={'big.bin':h})  # unfinished
  store.blob_finish(None,h)
  self.assertEqual(store.checkpoint(p,0,'big',hashes={'big.bin':h},files={'a.txt':enc('one')})['revision'],1)
  self.assertEqual(store.project_stats(p)['bytes_current'],5003)
  self.assertEqual(store.diff_revisions(p,0,1,path='big.bin')['file']['binary'],True)
  self.assertEqual(store.checkpoint(p,1,'gone',deleted=['big.bin'])['revision'],2)
  self.assertEqual(store.checkpoints_prune(p,keep_last=1,dry_run=True)['bytes'],5000)
  store.checkpoints_prune(p,keep_last=1,dry_run=False)
  self.assertFalse(present(h)); self.assertEqual(store.blob_parts(h)['have'],[])  # the parts went with the pruned revision
  stale=self.put(os.urandom(2000),skip=(1,))  # an upload that was never finished
  with store.connect() as c: c.execute('UPDATE big_uploads SET created=created-30*86400 WHERE hash=?',(stale,))
  before=store.gc_blobs(dry_run=True)
  self.assertGreaterEqual(before['bytes'],1000); self.assertEqual(store.blob_parts(stale)['have'],[0])
  store.gc_blobs(dry_run=False)
  self.assertEqual(store.blob_parts(stale),{'complete':False,'parts':0,'have':[]})
  store.project_limit(p,False)  # other tests list the exempt projects
 def test_project_delete_frees_a_file_in_parts(self):
  p=store.create_project('parts del '+tag())['id']; store.project_limit(p)
  h=self.put(os.urandom(2500)); store.blob_finish(None,h); store.checkpoint(p,0,'big',hashes={'x.bin':h})
  self.assertEqual(store.project_delete(p,p)['bytes'],2500); self.assertFalse(present(h))
 def test_client_uploads_in_parts_and_resumes(self):
  from unittest.mock import patch
  data=os.urandom(2300); h=sha(data); path=client.Path(tempfile.mkdtemp())/'big.bin'; path.write_bytes(data); sent=[]
  def fake_open(req,timeout):
   q=dict(client.urllib.parse.parse_qsl(client.urllib.parse.urlsplit(req.full_url).query)); sent.append(int(q['part']))
   self.assertEqual(req.get_method(),'PUT'); self.assertEqual(q['project'],'demo')
   return store.blob_part_put(h,int(q['part']),int(q['parts']),req.data,None,q['sha'])
  def fake_api(op,**kw):
   kw={k:v for k,v in kw.items() if not k.startswith('_')}
   return store.blob_finish(None,**kw) if op=='blob_finish' else getattr(store,op)(**kw)
  cfg={'url':'http://hub.test','token':'t'}
  with patch.object(client,'PART_SIZE',1000),patch.object(client,'_open',fake_open),patch.object(client,'api',fake_api),patch.object(client,'fingerprint',return_value='f'*64):
   store.blob_part_put(h,1,3,data[1000:2000])  # an earlier, interrupted attempt left the middle part
   self.assertTrue(client._put_parts(cfg,path,h,'demo','big.bin'))
   self.assertEqual(sent,[0,2])  # only the missing parts travel
   self.assertEqual(b''.join(store.iter_blob(h)),data)
   self.assertTrue(client._put_parts(cfg,path,h,'demo','big.bin')); self.assertEqual(sent,[0,2])  # already complete: nothing is sent
   with patch.object(client,'api',side_effect=RuntimeError('Unknown operation')): self.assertFalse(client._put_parts(cfg,path,sha(b'other'),'demo'))  # older hub
 def test_read_only_key_still_registers_and_receives(self):
  key=store.tokens_create('reader '+tag())['id']; store.key_policy(key,True,True)
  for op in ('device_register','device_enroll','usage_report','agent_status_report','tasks_claim','handoff_claim','blob_parts','get_project'): store.authorize(key,op,{})
  for op in ('checkpoint','blob_put','blob_finish','memory_save','handoff_create','skill_publish'):
   with self.assertRaises(store.Forbidden): store.authorize(key,op,{})
class FileStorageTests(unittest.TestCase):
 def test_file_sizes_per_revision_and_parts(self):
  p=store.create_project('Sizes '+tag())['id']; store.project_limit(p); self.addCleanup(store.project_limit,p,False)
  store.checkpoint(p,0,'one',files={'a.txt':encoded('hello'),'img/x.png':base64.b64encode(bytes([0x89])+b'PNG'+bytes(95)).decode()})
  data=os.urandom(3000); h=sha(data)
  for seq in range(3): store.blob_part_put(h,seq,3,data[seq*1000:(seq+1)*1000])
  store.blob_finish(None,h)
  store.checkpoint(p,1,'two',files={'a.txt':encoded('hello world')},hashes={'big.bin':h})
  self.assertEqual(store.file_sizes(p,1),{'revision':1,'sizes':{'a.txt':5,'img/x.png':99},'parts_only':[]})
  latest=store.file_sizes(p)
  self.assertEqual((latest['revision'],latest['sizes']['a.txt'],latest['sizes']['big.bin']),(2,11,3000))
  self.assertEqual(latest['parts_only'],['big.bin'])  # read_file cannot return it: the portal offers a download instead
  with self.assertRaises(ValueError): store.file_sizes(p,9)
 def test_hub_status_counts_file_storage(self):
  before=store.hub_status()
  for k in ('file_bytes','file_bytes_latest','files_latest','upload_bytes'): self.assertIsInstance(before[k],int)
  p=store.create_project('Storage '+tag())['id']; store.project_limit(p); self.addCleanup(store.project_limit,p,False)
  body=os.urandom(4000); store.checkpoint(p,0,'one',files={'f.bin':base64.b64encode(body).decode()})
  mid=store.hub_status()
  self.assertEqual(mid['file_bytes']-before['file_bytes'],4000); self.assertEqual(mid['blobs']-before['blobs'],1)
  self.assertEqual(mid['file_bytes_latest']-before['file_bytes_latest'],4000); self.assertEqual(mid['files_latest']-before['files_latest'],1)
  store.checkpoint(p,1,'two',files={'f.bin':encoded('small')})  # the old version stays stored, the latest revisions shrink
  after=store.hub_status()
  self.assertEqual(after['file_bytes']-mid['file_bytes'],5); self.assertEqual(after['file_bytes_latest']-mid['file_bytes_latest'],5-4000)
  data=os.urandom(2500); h=sha(data)
  store.blob_part_put(h,0,2,data[:1250])  # an unfinished upload counts separately
  self.assertEqual(store.hub_status()['upload_bytes']-after['upload_bytes'],1250)
  store.blob_part_put(h,1,2,data[1250:]); store.blob_finish(None,h)
  done=store.hub_status()
  self.assertEqual((done['file_bytes']-after['file_bytes'],done['blobs']-after['blobs'],done['upload_bytes']-after['upload_bytes']),(2500,1,0))  # parts files count
 def test_file_sizes_access(self):
  p=store.create_project('Sizes access '+tag())['id']; other=store.create_project('Sizes other '+tag())['id']
  reader=store.tokens_create('sizes reader '+tag())['id']; store.key_policy(reader,True,True); store.authorize(reader,'file_sizes',{'project_id':p}); store.authorize(reader,'search_files',{})  # READ_OPS is one space-separated string: a missing space once merged two names
  limited=store.tokens_create('sizes limited '+tag())['id']; store.device_restrict(limited,True); store.access_grant(p,limited,True)
  store.authorize(limited,'file_sizes',{'project_id':p})
  with self.assertRaises(store.Forbidden): store.authorize(limited,'file_sizes',{'project_id':other})
class FileStorageServerTests(unittest.TestCase):
 def test_file_sizes_over_http_and_status(self):
  from starlette.testclient import TestClient
  import server
  http=TestClient(server.app); h={'Authorization':'Bearer '+store.tokens_create('sizes http '+tag())['token']}
  p=store.create_project('Sizes http '+tag())['id']; store.checkpoint(p,0,'one',files={'doc.md':encoded('# hi')})
  r=http.post('/api/rpc',json={'op':'file_sizes','args':{'project_id':p}},headers=h); self.assertEqual(r.status_code,200,r.text); self.assertEqual(r.json()['sizes'],{'doc.md':4})
  s=http.post('/api/rpc',json={'op':'hub_status','args':{}},headers=h).json(); self.assertEqual(s['version'],server.VERSION); self.assertGreaterEqual(s['file_bytes'],4)
class BlobRangeTests(unittest.TestCase):
 """A download cut short resumes with `Range: bytes=N-` (client aihub-1.18.1) instead of starting the whole file again."""
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app); cls.auth={'Authorization':'Bearer '+store.tokens_create('range '+tag())['token']}
 def parts(self,data,size):
  h=sha(data); pieces=[data[i:i+size] for i in range(0,len(data),size)]
  for seq,piece in enumerate(pieces): store.blob_part_put(h,seq,len(pieces),piece)
  store.blob_finish(None,h); return h
 def test_iter_blob_starts_at_any_byte_of_one_row_or_of_parts(self):
  data=os.urandom(5000); one=sha(data); store.put_blob(one,data); split=self.parts(os.urandom(5000),1000); split_data=b''.join(store.iter_blob(split))
  for h,whole in ((one,data),(split,split_data)):
   for start in (0,1,999,1000,1001,2500,4999,5000):
    self.assertEqual(b''.join(store.iter_blob(h,chunk=700,start=start)),whole[start:],(h==split,start))
 @unittest.skipIf(store.PG,'SQLite only')
 def test_a_download_read_by_several_threads_leaves_no_thread_with_an_old_copy_of_the_hub(self):
  """1.230.0: the web server asks for each chunk from whichever worker thread is free; the first of them then served an old revision as the latest."""
  import concurrent.futures as cf
  a,b=cf.ThreadPoolExecutor(1),cf.ThreadPoolExecutor(1); self.addCleanup(a.shutdown); self.addCleanup(b.shutdown)
  p=store.create_project('threads '+tag())['id']; data=os.urandom(3000); store.put_blob(sha(data),data)
  g=store.iter_blob(sha(data),chunk=1000); got=a.submit(next,g).result(); kept=None
  try:
   while block:=b.submit(next,g,b'').result(): got+=block
  except sqlite3.Error as e: kept=e   # what the web server holds on to while it reports the error
  store.checkpoint(p,0,'one',files={'f':base64.b64encode(b'1').decode()})
  self.assertEqual(a.submit(store.get_project,p).result()['revision'],1); self.assertIsNone(kept); self.assertEqual(got,data)
 def test_blob_get_answers_a_range_with_the_rest_of_the_file(self):
  one=os.urandom(4000); store.put_blob(sha(one),one)
  for h in (sha(one),self.parts(os.urandom(4000),1500)):
   whole=b''.join(store.iter_blob(h))
   g=self.http.get('/api/blob/'+h,headers=self.auth); self.assertEqual((g.status_code,g.content),(200,whole)); self.assertEqual(g.headers['accept-ranges'],'bytes')
   r=self.http.get('/api/blob/'+h,headers={**self.auth,'Range':'bytes=1700-'})
   self.assertEqual(r.status_code,206); self.assertEqual(r.content,whole[1700:])
   self.assertEqual(r.headers['content-range'],'bytes 1700-3999/4000'); self.assertEqual(r.headers['content-length'],'2300')
   past=self.http.get('/api/blob/'+h,headers={**self.auth,'Range':'bytes=4000-'})
   self.assertEqual(past.status_code,416); self.assertEqual(past.headers['content-range'],'bytes */4000')
   for other in ('bytes=0-99','bytes=-100','bytes=10-20,30-','items=5-','bytes=0-'):  # forms a resuming client never sends: the whole file
    o=self.http.get('/api/blob/'+h,headers={**self.auth,'Range':other}); self.assertEqual((o.status_code,o.content),(200,whole),other)
 def test_client_resumes_a_cut_download_from_the_hub(self):
  import io, urllib.error
  from unittest.mock import patch
  data=os.urandom(6000); h=self.parts(data,2500); dest=client.Path(tempfile.mkdtemp())/'big.bin'; part=dest.with_name('big.bin.part')
  part.write_bytes(data[:3100]); asked=[]
  def via_hub(req,timeout):  # the client's own request, answered by the real server
   wanted=req.get_header('Range'); asked.append(wanted)
   r=self.http.get('/api/blob/'+h,headers={**self.auth,**({'Range':wanted} if wanted else {})})
   if r.status_code>=400: raise urllib.error.HTTPError(req.full_url,r.status_code,'',r.headers,io.BytesIO(r.content))
   answer=io.BytesIO(r.content); answer.status=r.status_code; answer.headers=r.headers
   return answer
  with patch.object(client.urllib.request,'urlopen',via_hub),patch.object(client,'fingerprint',return_value='f'*64):
   client._download({'url':'http://hub.test','token':'t'},h,dest)
   self.assertEqual(asked,['bytes=3100-']); self.assertEqual(dest.read_bytes(),data); self.assertFalse(part.exists())
   part.write_bytes(data); dest.unlink()  # a part that already holds the whole file: the hub answers 416 and the part is used
   client._download({'url':'http://hub.test','token':'t'},h,dest)
   self.assertEqual(asked[-1],'bytes=6000-'); self.assertEqual(dest.read_bytes(),data); self.assertFalse(part.exists())
