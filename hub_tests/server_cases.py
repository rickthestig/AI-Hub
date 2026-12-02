"""The HTTP server: RPC, blobs, body limits, auth and method rules."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

class ServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app); cls.token=store.tokens_create('server-test')['token']; cls.auth={'Authorization':'Bearer '+cls.token}
  cls.web={'Authorization':'Bearer web-secret'}; cls.web_post={**cls.web,'X-AI-Request':'1','Origin':'https://hub.test'}
 def rpc(self,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=self.auth)
 def test_archive_and_content_search_follow_selected_revision(self):
  import io,zipfile
  p=store.create_project('Archive search')['id']
  store.checkpoint(p,0,'one',files={'a/file.py':encoded('amber maple')})
  hit=self.rpc('search_files',project_id=p,query='amber').json()[0]
  self.assertEqual((hit['path'],hit['revision']),('a/file.py',1))
  store.checkpoint(p,1,'two',files={'a/file.py':encoded('green')})
  self.assertEqual(self.rpc('search_files',project_id=p,query='amber').json(),[])
  url=f'/api/project/{p}/1/zip'
  self.assertEqual(self.http.get(url,headers=self.auth).status_code,403)
  with zipfile.ZipFile(io.BytesIO(self.http.get(url,headers=self.web).content)) as z:
   self.assertEqual(z.read('a/file.py'),b'amber maple')

 def test_key_policy_covers_rpc_and_blob_and_expires(self):
  k=store.tokens_create('limited'); headers={'Authorization':'Bearer '+k['token']}
  store.key_policy(k['id'],True,False)
  data=b'blocked'
  self.assertEqual(self.http.put('/api/blob/'+sha(data),content=data,headers=headers).status_code,403)
  self.assertEqual(self.http.post('/api/rpc',headers=headers,json={'op':'create_project','args':{'name':'blocked'}}).status_code,403)
  store.key_policy(k['id'],False,False)
  with self.assertRaises(store.Forbidden): store.authorize(k['id'],'skill_publish',{})
  store.key_policy(k['id'],False,True,time.time()-1)
  self.assertEqual(store.token_auth(k['token'])[1],401)

 def test_weekly_retention_preserves_nonconsecutive_anchors(self):
  p=store.create_project('Retention weeks')['id']
  for rev in range(36): store.checkpoint(p,rev,'save',files={'f':encoded(str(rev))})
  base=4*86400
  with store.connect() as c:
   for rev in range(1,37): c.execute('UPDATE checkpoints SET created=? WHERE project=? AND revision=?',(base+(rev//3)*604800,p,rev))
  store.retention_set(p,True); store.retention_tick()
  kept=[r['revision'] for r in store.get_project(p,history_limit=100)['history'] if not r.get('pruned')]
  self.assertEqual(set(kept),{2,5,6,*range(7,37)})
  self.assertEqual(store.read_file(p,'f',2)['text'],'1')

 def test_project_memory_audit_usage(self):
  p=store.create_project('Memory')['id']
  self.rpc('memory_save',project_id=p,name='choice',body='Use SQLite')
  self.assertEqual(self.rpc('memory_search',project_id=p,query='sqlite').json()[0]['name'],'choice')
  self.http.post('/api/rpc',headers=self.web_post,json={'op':'project_protect','args':{'project_id':p}})
  self.assertTrue(any(r['target']==p and r['operation']=='project_protect' for r in store.audit_list()))
  self.assertEqual(self.rpc('usage_report',agent='codex',resets=None).status_code,200)
  self.assertTrue(any(r['agent']=='codex' for r in store.usage_list()))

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
 def test_project_without_file_limit_stages_oversized_blobs(self):
  p=self.http.post('/api/rpc',json={'op':'create_project','args':{'name':'unlimited'}},headers=self.web_post).json()['id']
  q=self.http.post('/api/rpc',json={'op':'create_project','args':{'name':'limited'}},headers=self.web_post).json()['id']
  self.assertEqual(self.rpc('project_limit',project_id=p,no_file_limit=True).status_code,400)  # the rule is admin-only; a device key cannot set it
  self.assertEqual(self.http.post('/api/rpc',json={'op':'project_limit','args':{'project_id':p,'no_file_limit':True}},headers=self.web_post).status_code,200)
  self.assertEqual(self.rpc('project_rule',project_id=p).json(),{'no_file_limit':True})  # every key can read the rule
  self.assertEqual([r['id'] for r in self.rpc('list_projects').json() if r['no_file_limit']],[p])
  old=store.MAX_FILE; store.MAX_FILE=100
  try:
   data=b'x'*200
   self.assertEqual(self.http.put('/api/blob/'+sha(data),content=data,headers=self.auth).status_code,413)  # no project named: the default cap
   self.assertEqual(self.http.put('/api/blob/'+sha(data)+'?project='+q,content=data,headers=self.auth).status_code,413)  # a project without the rule keeps the cap
   r=self.http.put('/api/blob/'+sha(data)+'?project='+p,content=data,headers=self.auth)
   self.assertEqual(r.status_code,200); self.assertTrue(r.json()['stored'])
   self.assertEqual(self.rpc('checkpoint',project_id=p,base_revision=0,summary='s',hashes={'big.bin':sha(data)}).json()['revision'],1)
   real=store.MAX_BLOB; store.MAX_BLOB=150  # the database's largest single value still applies to an exempt project
   try:
    r=self.http.put('/api/blob/'+sha(b'y'*200)+'?project='+p,content=b'y'*200,headers=self.auth)
    self.assertEqual(r.status_code,413); self.assertIn('in parts',r.json()['error'])
   finally: store.MAX_BLOB=real
   self.assertEqual([f.name for f in store.DATA.glob('upload-*')],[])  # no spooled upload is left behind
   self.assertEqual(self.http.post('/api/rpc',json={'op':'project_delete','args':{'project_id':q,'confirm':q}},headers=self.web_post).status_code,200)
  finally: store.MAX_FILE=old
 def test_large_file_goes_up_in_parts_over_http(self):
  p=self.http.post('/api/rpc',json={'op':'create_project','args':{'name':'parts http'}},headers=self.web_post).json()['id']
  data=os.urandom(2500); h=sha(data); pieces=[data[i:i+1000] for i in range(0,len(data),1000)]
  url=lambda seq,extra='': f'/api/blob/{h}?project={p}&parts=3&part={seq}{extra}'
  self.assertEqual(self.http.put(url(0),content=pieces[0],headers=self.auth).status_code,400)  # not an exempt project: no uploads in parts
  self.http.post('/api/rpc',json={'op':'project_limit','args':{'project_id':p,'no_file_limit':True}},headers=self.web_post)
  self.assertEqual(self.http.put(url(0,'&sha='+sha(b'wrong')),content=pieces[0],headers=self.auth).status_code,400)  # the part's own hash is checked
  for seq in (0,2): self.assertEqual(self.http.put(url(seq,'&sha='+sha(pieces[seq])),content=pieces[seq],headers=self.auth).status_code,200)
  self.assertEqual(self.rpc('blob_parts',hash=h).json(),{'complete':False,'parts':3,'have':[0,2]})  # what an interrupted upload asks before resuming
  self.assertEqual(self.rpc('blobs_missing',hashes=[h]).json(),{'missing':[h]})  # unfinished: not a stored file yet
  self.assertEqual(self.rpc('blob_finish',hash=h).status_code,400)  # a part is missing
  self.assertEqual(self.http.put(url(1),content=pieces[1],headers=self.auth).status_code,200)
  self.assertEqual(self.rpc('blob_finish',hash=h).json(),{'hash':h,'size':2500,'complete':True})
  self.assertEqual(self.rpc('blobs_missing',hashes=[h]).json(),{'missing':[]})
  self.assertEqual(self.rpc('checkpoint',project_id=p,base_revision=0,summary='big',hashes={'big.bin':h,'note.txt':sha(b'')} if False else {'big.bin':h}).json()['revision'],1)
  g=self.http.get('/api/blob/'+h,headers=self.auth); self.assertEqual(g.content,data); self.assertEqual(g.headers['content-length'],'2500')
  z=self.http.get(f'/api/project/{p}/1/zip',headers=self.web); self.assertEqual(z.status_code,200)
  import zipfile,io as _io
  self.assertEqual(zipfile.ZipFile(_io.BytesIO(z.content)).read('big.bin'),data)  # the ZIP download reads a file stored in parts
  r=self.rpc('read_file',project_id=p,path='big.bin'); self.assertEqual(r.status_code,400); self.assertIn('stored in parts',r.json()['error'])
  self.http.post('/api/rpc',json={'op':'project_limit','args':{'project_id':p,'no_file_limit':False}},headers=self.web_post)  # other tests list the exempt projects
 def test_unlimited_project_blob_passes_the_body_cap(self):
  p=self.http.post('/api/rpc',json={'op':'create_project','args':{'name':'unlimited body'}},headers=self.web_post).json()['id']
  self.http.post('/api/rpc',json={'op':'project_limit','args':{'project_id':p,'no_file_limit':True}},headers=self.web_post)
  old_body,old_file=self.server.MAX_BODY,store.MAX_FILE; self.server.MAX_BODY=150; store.MAX_FILE=100
  try:
   data=b'y'*200
   self.assertEqual(self.http.put('/api/blob/'+sha(data),content=data,headers=self.auth).status_code,413)  # the general body cap refuses first
   r=self.http.put('/api/blob/'+sha(data)+'?project='+p,content=data,headers=self.auth)
   self.assertEqual(r.status_code,200); self.assertEqual(r.json()['size'],200)  # the exempt project's upload passes and is spooled, not buffered
   self.assertEqual(b''.join(store.iter_blob(sha(data))),data)
  finally: self.server.MAX_BODY=old_body; store.MAX_FILE=old_file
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
 def test_portal_pages_and_scripts_are_revalidated_so_a_deploy_shows_at_once(self):
  for path in ('/','/classic'):
   r=self.http.get(path,headers=self.web)
   self.assertEqual(r.status_code,200); self.assertEqual(r.headers['cache-control'],'no-cache')
  first=self.http.get('/static/app.js',headers=self.web)
  self.assertEqual(first.status_code,200); self.assertEqual(first.headers['cache-control'],'no-cache')
  again=self.http.get('/static/app.js',headers={**self.web,'If-None-Match':first.headers['etag']})
  self.assertEqual(again.status_code,304); self.assertEqual(again.headers['cache-control'],'no-cache')
  self.assertEqual(self.http.get('/client/aihub.py',headers=self.web).headers['cache-control'],'no-cache')
 def test_large_bodies_wait_for_room_in_the_memory_budget(self):
  import asyncio
  from hubweb.bodies import BodyBudget
  b=BodyBudget(100,10,0.3)
  self.assertEqual([b.size('5',50),b.size('60',50),b.size('60',None),b.size('',50,True),b.size('',50),BodyBudget(0,10).size('60',50)],[0,50,0,50,0,0])
  async def run():
   self.assertTrue(await b.acquire(60)); self.assertTrue(await b.acquire(40))   # 100 fits exactly
   started=time.monotonic(); self.assertFalse(await b.acquire(1)); self.assertGreaterEqual(time.monotonic()-started,0.25)   # full: the wait runs out
   waiter=asyncio.ensure_future(b.acquire(60)); await asyncio.sleep(0.1); self.assertFalse(waiter.done())
   b.release(60); self.assertTrue(await waiter); b.release(40); b.release(60)
   self.assertTrue(await b.acquire(500)); b.release(500)   # larger than the whole budget: runs alone
   self.assertEqual((b.used,b.running,len(b.queue)),(0,0,0))
  asyncio.run(run())
  saved=self.server.BODIES; self.server.BODIES=BodyBudget(1,1,0.2)
  try:
   asyncio.run(self.server.BODIES.acquire(1))   # another large upload is being stored
   r=self.rpc('list_projects'); self.assertEqual((r.status_code,r.headers['retry-after']),(503,'5')); self.assertIn('busy',r.json()['error'])
   self.server.BODIES.release(1); self.assertEqual(self.rpc('list_projects').status_code,200)
   self.assertEqual((self.server.BODIES.used,self.server.BODIES.running),(0,0))   # released when the request ended
  finally: self.server.BODIES=saved
