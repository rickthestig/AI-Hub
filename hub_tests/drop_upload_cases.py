"""Drop or paste files to upload, with a preview (hub 1.219.0, audit Q-34; static/js/drop-upload.js, get_project's upload_limits).

The portal shows the hub's own rules before it sends anything, so these cases hold the two together: the limits get_project reports are the
ones the blob endpoint and checkpoint enforce, the portal's copy of the path rule agrees with clean_path on every path of a table, and the
portal's way of saving (each file to /api/blob, then one checkpoint by hash) makes exactly one revision or none."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import subprocess
import store
__all__=['DropUploadLimitsTests','DropUploadPathTests','DropUploadSaveTests','DropUploadPortalTests']

NODE_TEST=ROOT/'portal_tests'/'drop_upload_test.js'

class DropUploadLimitsTests(unittest.TestCase):
 def setUp(self): self.limits=store.MAX_FILE,store.MAX_CHECKPOINT
 def tearDown(self): store.MAX_FILE,store.MAX_CHECKPOINT=self.limits
 def test_get_project_reports_the_limits_a_save_meets(self):
  p=store.create_project('Limits shown '+tag())['id']
  self.assertEqual(store.get_project(p,history=False)['upload_limits'],dict(file=store.MAX_FILE,save=store.MAX_CHECKPOINT,files=store.MAX_FILES))
  store.MAX_FILE=1000; store.MAX_CHECKPOINT=1500   # an install with its own AI_MAX_FILE_BYTES and AI_MAX_CHECKPOINT_BYTES
  got=store.get_project(p,history=False)['upload_limits']
  self.assertEqual((got['file'],got['save']),(1000,1500))
  # what is shown is what is enforced, with the words the portal's preview uses for one file
  self.assertEqual(store.upload_limit(p),got['file'])
  with self.assertRaisesRegex(ValueError,'Limit: 0 MiB per file'): store.put_blob(sha(b'z'*1001),b'z'*1001)
  a,b=b'a'*900,b'b'*900
  for data in (a,b): store.put_blob(sha(data),data)
  with self.assertRaisesRegex(ValueError,'Limit'): store.checkpoint(p,0,'both',hashes={'a.bin':sha(a),'b.bin':sha(b)})   # together over the limit for one save
  self.assertEqual(store.checkpoint(p,0,'one',hashes={'a.bin':sha(a)})['revision'],1)
  # a project the owner exempted has no limit to show
  store.project_limit(p,True); self.addCleanup(store.project_limit,p,False)
  got=store.get_project(p,history=False)
  self.assertEqual((got['no_file_limit'],got['upload_limits']),(True,dict(file=None,save=None,files=store.MAX_FILES)))

@unittest.skipUnless(__import__('shutil').which('node'), 'node is not installed')   # the deploy gate's container has no node (fix after revision 970)
class DropUploadPathTests(unittest.TestCase):
 PATHS=['a.txt','docs/a.txt','docs/api/v2/index.md','.github/workflows/ci.yml','my file (1).txt','environment.md','keys/readme.md','a~1.txt','x'*500,'ünï/çødé.txt',
  'a/b.pem.txt','.envelope','.gitignore','.gitattributes','node_modules.txt','id_rsa.pub','GITHUB~1/x','ab~cd.txt',
  '','/abs/a.txt','a//b.txt','a/./b','a/../b','..','docs/..','a\\b.txt','C:/a.txt','a:b','x'*501,'a/ /b','a/.../b','a/b/','.','a\x00b',
  '.git/config','a/.GIT/x','node_modules/x/index.js','.aihub/state.json','.ssh/known_hosts','a/.git./x','GIT~1/config','NODE_M~1/x','AIHUB~1/x','a/.git /x',
  '.env','.env.local','a/.ENV','id_rsa','keys/id_ed25519','credentials.json','server.pem','tls/site.key','site.KEY.','ENV~1','CREDEN~1.JSO','ID_ED2~1']
 def test_the_portal_refuses_the_paths_the_hub_refuses_and_no_others(self):
  r=subprocess.run(['node',str(NODE_TEST),'--paths'],input=json.dumps(self.PATHS),capture_output=True,text=True,timeout=120)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
  portal=json.loads(r.stdout)
  def hub(p):
   try: store.clean_path(p); return True
   except ValueError: return False
  self.assertEqual({p:ok for p,ok in zip(self.PATHS,portal)},{p:hub(p) for p in self.PATHS})
  self.assertIn(True,portal); self.assertIn(False,portal)

class DropUploadSaveTests(unittest.TestCase):
 """The portal's way of saving, over the real routes: PUT /api/blob/<sha256>?project=..., then one checkpoint that names the files by hash."""
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self):
  self.p=store.create_project('Drop here '+tag())['id']; save(self.p,{'README.md':'old\n','docs/guide.md':'guide\n'})
 def put(self,data): return self.http.put(f'/api/blob/{sha(data)}?project={self.p}',content=data,headers={**self.web,'Content-Type':'application/octet-stream'})
 def rpc(self,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=self.web)
 def rev(self): return store.get_project(self.p,history=False)['revision']
 def test_several_files_become_one_revision_in_the_chosen_folder(self):
  files={'docs/guide.md':b'new guide\n','docs/site/index.html':b'<p>hi</p>\n','docs/site/css/main.css':b'p{}\n'}
  for data in files.values(): self.assertEqual(self.put(data).status_code,200)
  r=self.rpc('checkpoint',project_id=self.p,base_revision=1,summary='Uploaded 3 files to docs/ (1 replaced)',hashes={k:sha(v) for k,v in files.items()},device='Web browser')
  self.assertEqual(r.status_code,200,r.text); self.assertEqual(r.json()['revision'],2); self.assertEqual(self.rev(),2)
  got=store.get_project(self.p,history=True,history_limit=1)
  self.assertEqual(got['history'][0]['metadata']['summary'],'Uploaded 3 files to docs/ (1 replaced)')
  self.assertEqual(sorted(got['manifest']),['README.md','docs/guide.md','docs/site/css/main.css','docs/site/index.html'])
  self.assertEqual(store.read_file(self.p,'docs/guide.md')['text'],'new guide\n'); self.assertEqual(store.read_file(self.p,'README.md')['text'],'old\n')
 def test_a_file_that_was_not_sent_leaves_no_revision(self):
  sent,missing=b'arrived\n',b'never arrived\n'
  self.assertEqual(self.put(sent).status_code,200)
  r=self.rpc('checkpoint',project_id=self.p,base_revision=1,summary='Uploaded 2 files to the top folder',hashes={'a.txt':sha(sent),'b.txt':sha(missing)},device='Web browser')
  self.assertEqual(r.status_code,400); self.assertIn('Blobs not uploaded yet',r.json()['error'])   # the words the portal reads to send the files again
  self.assertEqual(self.rev(),1); self.assertNotIn('a.txt',store.get_project(self.p,history=False)['manifest'])
 def test_a_save_made_on_an_older_revision_is_refused_so_the_list_is_shown_again(self):
  data=b'mine\n'; self.put(data); save(self.p,{'fresh.txt':'theirs\n'})
  r=self.rpc('checkpoint',project_id=self.p,base_revision=1,summary='Uploaded fresh.txt to the top folder',hashes={'fresh.txt':sha(data)},device='Web browser')
  self.assertEqual(r.status_code,409); self.assertTrue(r.json()['error'].startswith('Conflict:'))   # static/js/drop-upload.js checks its list again on these words
  self.assertEqual(store.read_file(self.p,'fresh.txt')['text'],'theirs\n')
 def test_the_hub_refuses_what_the_preview_refuses(self):
  data=b'KEY=1\n'; self.put(data)
  for path in ('.env','.git/config','../up.txt','docs//x.txt'):
   r=self.rpc('checkpoint',project_id=self.p,base_revision=1,summary='Uploaded',hashes={path:sha(data)},device='Web browser')
   self.assertEqual(r.status_code,400,path)
  self.assertEqual(self.rev(),1)
  real=store.MAX_FILE; store.MAX_FILE=1000
  try:
   r=self.put(b'z'*1001); self.assertEqual(r.status_code,413); self.assertIn('Limit:',r.json()['error'])
  finally: store.MAX_FILE=real

@unittest.skipUnless(__import__('shutil').which('node'), 'node is not installed')   # the deploy gate's container has no node (fix after revision 970)
class DropUploadPortalTests(unittest.TestCase):
 def test_the_preview(self):
  """portal_tests/drop_upload_test.js: new or replaces, limits, the target folder, path safety, pasted names, dropped folders, the pop-up."""
  for args in ([str(NODE_TEST)],['--check',str(ROOT/'static'/'js'/'drop-upload.js')],['--check',str(ROOT/'static'/'js'/'projects.js')],[str(ROOT/'portal_tests'/'private_names_test.js')]):
   r=subprocess.run(['node',*args],capture_output=True,text=True,timeout=120)
   self.assertEqual(r.returncode,0,' '.join(args)+': '+r.stdout+r.stderr)
 def test_the_page_loads_the_script_after_what_it_uses(self):
  page=(ROOT/'static'/'index.html').read_text(encoding='utf-8')
  self.assertEqual(page.count('static/js/drop-upload.js'),1)
  for before in ('static/js/projects.js','static/js/detail.js','static/js/file-explorer.js'): self.assertLess(page.index(before),page.index('static/js/drop-upload.js'),before)
  self.assertLess(page.index('static/js/drop-upload.js'),page.index('static/app.js'))
  old=(ROOT/'static'/'js'/'projects.js').read_text(encoding='utf-8')
  self.assertNotIn("summary:'Uploaded '+Object.keys(hashes)",old)   # the old button path, which replaced files without saying so, is gone
  self.assertIn('duPicked(picked',old)
