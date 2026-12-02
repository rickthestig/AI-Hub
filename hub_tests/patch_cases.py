"""patch_files (change part of a file), the text edit engine, and upload_part (a large file in pieces over MCP)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hubstore import textpatch

def text(p,path,rev=None): return store.read_file(p,path,rev,include_base64=False)['text']
class TextPatchTests(unittest.TestCase):
 def test_replace_and_its_errors(self):
  self.assertEqual(textpatch.replace('a b a','b','B'),('a B a',1))
  self.assertEqual(textpatch.replace('a b a','a','x',True),('x b x',2))
  with self.assertRaisesRegex(textpatch.PatchError,'occurs 2 times'): textpatch.replace('a b a','a','x')
  with self.assertRaisesRegex(textpatch.PatchError,'first line appears at line 2'): textpatch.replace('x\ndef f():\n  pass\n','def f():\n  return','y')
  with self.assertRaisesRegex(textpatch.PatchError,'not empty'): textpatch.replace('abc','','x')
  self.assertEqual(textpatch.replace('a\r\nb\r\nc','a\nb','A\nB'),('A\r\nB\r\nc',1))   # LF in the edit still matches a CRLF file and keeps CRLF
 def test_unified_diff_moves_keeps_endings_and_explains_misses(self):
  old=''.join(f'line {i}\r\n' for i in range(1,40))
  diff='--- a/f\n+++ b/f\n@@ -3,3 +3,4 @@\n line 2\n-line 3\n+LINE 3\n+inserted\n line 4\n@@ -30,2 +31,2 @@\n line 30\n-line 31\n+LINE 31\n'
  new,n=textpatch.apply_diff('first\r\n'+old,diff)   # the file gained a line on top since the diff was made: hunks are found anyway
  self.assertEqual(n,2); lines=new.split('\r\n')
  self.assertEqual(lines[1:6],['line 1','line 2','LINE 3','inserted','line 4']); self.assertIn('LINE 31',lines)
  self.assertNotIn('\n',new.replace('\r\n',''))   # every line, old or added, ends with CRLF
  with self.assertRaisesRegex(textpatch.PatchError,'Hunk 1 .*does not match'): textpatch.apply_diff('a\nb\n','@@ -1,1 +1,1 @@\n-zzz\n+y\n')
  with self.assertRaisesRegex(textpatch.PatchError,'one file'): textpatch.apply_diff('a\n','@@ -1 +1 @@\n-a\n+b\n+++ b/other\n')
  with self.assertRaisesRegex(textpatch.PatchError,'@@'): textpatch.apply_diff('a\n','just words')
 def test_end_of_file_markers_and_new_files(self):
  self.assertEqual(textpatch.apply_diff('x\ny','@@ -1,2 +1,2 @@\n x\n-y\n\\ No newline at end of file\n+Y\n')[0],'x\nY\n')
  self.assertEqual(textpatch.apply_diff('x\ny\n','@@ -1,2 +1,2 @@\n x\n-y\n+Y\n\\ No newline at end of file\n')[0],'x\nY')
  self.assertEqual(textpatch.apply_diff('x\ny','@@ -2 +2 @@\n-y\n+Y\n')[0],'x\nY')   # no marker: the ending stays as it was
  self.assertEqual(textpatch.apply_diff('','--- /dev/null\n+++ b/new.txt\n@@ -0,0 +1,2 @@\n+hello\n+world\n')[0],'hello\nworld\n')
class PatchFilesTests(unittest.TestCase):
 def setUp(self):
  self.p=store.create_project('Patch '+tag())['id']
  save(self.p,{'app.py':'def a():\n    return 1\n\ndef b():\n    return 2\n','win.txt':'one\r\ntwo\r\n','img.bin':b'\x89PNG\x00\x01'})
 def test_edits_of_every_kind_in_one_revision(self):
  r=store.patch_files(self.p,1,'patch',[
   {'path':'app.py','old':'return 1','new':'return 10'},
   {'path':'app.py','diff':'@@ -4,2 +4,2 @@\n def b():\n-    return 2\n+    return 20\n'},
   {'path':'win.txt','old':'two','new':'TWO'},
   {'path':'notes/new.md','content':'# New\n'},
   {'path':'img.bin','delete':True}],model='m',device='d',auth='web')
  self.assertEqual(r['revision'],2); self.assertEqual(r['changed']['app.py'],'1 replacement(s), 1 hunk(s)'); self.assertEqual(r['changed']['img.bin'],'deleted')
  self.assertEqual(text(self.p,'app.py'),'def a():\n    return 10\n\ndef b():\n    return 20\n')
  self.assertEqual(text(self.p,'win.txt'),'one\r\nTWO\r\n'); self.assertEqual(text(self.p,'notes/new.md'),'# New\n')
  proj=store.get_project(self.p); self.assertNotIn('img.bin',proj['manifest']); self.assertEqual(proj['checkpoint']['auth'],'web')
  self.assertEqual(r['hashes']['app.py'],proj['manifest']['app.py'])
  self.assertEqual(store.diff_revisions(self.p,1)['changed'],['app.py','win.txt'])
 def test_stale_base_dry_run_and_errors_save_nothing(self):
  save(self.p,{'other.txt':'x'})   # someone saved meanwhile
  with self.assertRaisesRegex(ValueError,'Conflict: server revision is 2'): store.patch_files(self.p,1,'late',[{'path':'app.py','old':'return 1','new':'return 3'}])
  d=store.patch_files(self.p,2,'try',[{'path':'app.py','old':'return 1','new':'return 3'}],dry_run=True)
  self.assertTrue(d['dry_run']); self.assertIn('-    return 1\n+    return 3\n',d['diff']); self.assertEqual(store.get_project(self.p)['revision'],2)
  for edit,why in (({'path':'app.py','old':'nope','new':'x'},'Edit 2 \\(app.py\\): `old` was not found'),({'path':'img.bin','old':'PNG','new':'x'},'not a UTF-8 text file'),
                   ({'path':'missing.py','old':'a','new':'b'},'add it with content'),({'path':'app.py','old':'a'},'old needs new'),({'path':'app.py'},'exactly one of'),
                   ({'path':'../x','content':'a'},'Invalid relative'),({'path':'.env','content':'a'},'Credential-like'),({'path':'gone','delete':True},'nothing to delete'),
                   ({'path':'big.bin','hash':'0'*64},'not uploaded yet')):
   with self.subTest(why=why), self.assertRaisesRegex(ValueError,why): store.patch_files(self.p,2,'bad',[{'path':'app.py','old':'return 1','new':'return 3'},edit])
  self.assertEqual(text(self.p,'app.py').count('return 1'),1); self.assertEqual(store.get_project(self.p)['revision'],2)   # all or nothing
  with self.assertRaisesRegex(ValueError,'summary'): store.patch_files(self.p,2,' ',[{'path':'a','content':'b'}])
  with self.assertRaisesRegex(ValueError,'edits'): store.patch_files(self.p,2,'s',[])
 def test_limits_paths_and_retries(self):
  with unittest.mock.patch.object(store,'MAX_FILE',10):
   with self.assertRaisesRegex(ValueError,'per file'): store.patch_files(self.p,1,'big',[{'path':'app.py','old':'return 1','new':'return 1000000'}])
  with self.assertRaisesRegex(ValueError,'Case-colliding'): store.patch_files(self.p,1,'case',[{'path':'APP.py','content':'x'}])
  first=store.patch_files(self.p,1,'once',[{'path':'a.txt','content':'1'}],event_id='ev-'+tag())
  again=store.patch_files(self.p,1,'once',[{'path':'a.txt','content':'1'}],event_id=store.get_project(self.p)['checkpoint']['event_id'])
  self.assertEqual(again,{'revision':first['revision'],'duplicate':True})   # a retried save is answered, not refused as stale
 def test_access_rules(self):
  edit=[{'path':'app.py','old':'return 1','new':'return 9'}]
  store.project_protect(self.p,True)
  plain=store.tokens_create('patcher '+tag())['id']
  with self.assertRaises(store.Forbidden): store.authorize(plain,'patch_files',{'project_id':self.p,'edits':edit})
  store.access_grant(self.p,plain); store.authorize(plain,'patch_files',{'project_id':self.p,'edits':edit})
  ro=store.tokens_create('ro patch '+tag())['id']; store.key_policy(ro,read_only=True,can_publish=True)
  with self.assertRaisesRegex(store.Forbidden,'read-only'): store.authorize(ro,'patch_files',{'project_id':self.p,'edits':edit})
  for op in ('brief_me','memory_find','deploy_status','deploy_log'): store.authorize(ro,op,{'project_id':self.p})   # reads stay open
  lim=store.tokens_create('limited patch '+tag())['id']; store.access_grant(self.p,lim); store.device_restrict(lim)
  data=b'restricted upload'; h=sha(data)
  with self.assertRaisesRegex(store.Forbidden,'Upload the referenced'): store.authorize(lim,'patch_files',{'project_id':self.p,'edits':[{'path':'x.bin','hash':h}]})
  store.upload_part(lim,h,0,1,enc(data)); store.authorize(lim,'patch_files',{'project_id':self.p,'edits':[{'path':'x.bin','hash':h}]})
class UploadPartTests(unittest.TestCase):
 def test_parts_in_any_order_resume_and_save(self):
  p=store.create_project('Upload '+tag())['id']; data=os.urandom(300_000); h=sha(data); chunks=[data[i:i+100_000] for i in range(0,len(data),100_000)]
  r=store.upload_part('web',h,2,3,enc(chunks[2])); self.assertEqual((r['complete'],r['missing']),(False,[0,1]))
  store.upload_part('web',h,0,3,enc(chunks[0])); store.upload_part('web',h,0,3,enc(chunks[0]))   # a part sent twice replaces itself
  r=store.upload_part('web',h,1,3,enc(chunks[1])); self.assertEqual((r['complete'],r['size']),(True,len(data)))
  self.assertEqual(store.upload_part('web',h,0,3,enc(b'x'))['complete'],True)   # already held: nothing more to send
  self.assertEqual(store.blob_parts(h)['complete'],True)
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM big_parts WHERE hash=?',(h,)).fetchone())   # stored as an ordinary file
  store.patch_files(p,0,'upload',[{'path':'data.bin','hash':h}])
  self.assertEqual(base64.b64decode(store.read_file(p,'data.bin')['content_base64']),data)
 def test_bad_uploads_are_discarded(self):
  data=b'abc'*10; h=sha(data)
  store.upload_part('web',h,0,2,enc(data[:10]))
  with self.assertRaisesRegex(ValueError,'do not add up'): store.upload_part('web',h,1,2,enc(b'wrong'))
  self.assertEqual(store.blob_parts(h),{'complete':False,'parts':0,'have':[]})
  with unittest.mock.patch.object(store,'MAX_FILE',5):
   with self.assertRaisesRegex(ValueError,'discarded'): store.upload_part('web',sha(b'0123456789'),0,2,enc(b'0123456'))
  for args,why in (((h,2,2,enc(b'a')),'part 0 to'),((h,0,0,enc(b'a')),'parts must'),((h,0,1,'%%%'),'base64'),((h,0,1,''),'1 byte'),(('nothex',0,1,enc(b'a')),'hash'),((h,True,1,enc(b'a')),'whole number')):
   with self.subTest(why=why), self.assertRaisesRegex(ValueError,why): store.upload_part('web',*args)
class PatchMcpTests:
 """MCP: the 1.21 tools are listed, and patch_files / upload_part work for a connector key. Copied onto EndToEnd (live server) by test_hub.py."""
 def test_patch_and_upload_over_mcp(self):
  k=store.tokens_create('Connector: Patch '+tag()); h=self.mcp_headers(k['token'])
  names={t['name'] for t in self.mcp(h,'tools/list').json()['result']['tools']}
  self.assertLessEqual({'patch_files','upload_part','deploy_status','deploy_log','memory_find','brief_me'},names)
  p=store.create_project('MCP patch '+tag())['id']; save(p,{'a.txt':'hello world\n'})
  r=self.call(h,'patch_files',project_id=p,base_revision=1,summary='via mcp',edits=[{'path':'a.txt','old':'world','new':'there'}])
  self.assertFalse(r.get('isError'),r)
  self.assertEqual(text(p,'a.txt'),'hello there\n'); self.assertIn('Connector: Patch',store.get_project(p)['checkpoint']['auth'])
  stale=self.call(h,'patch_files',project_id=p,base_revision=1,summary='late',edits=[{'path':'a.txt','content':'x'}])
  self.assertTrue(stale.get('isError')); self.assertIn('Conflict',stale['content'][0]['text'])
  data=os.urandom(5000); d=sha(data)
  self.assertFalse(self.call(h,'upload_part',hash=d,part=1,parts=2,content_base64=enc(data[2500:])).get('isError'))
  done=self.call(h,'upload_part',hash=d,part=0,parts=2,content_base64=enc(data[:2500]))
  self.assertIn('"complete":true',done['content'][0]['text'].replace(' ',''))
  self.assertFalse(self.call(h,'patch_files',project_id=p,base_revision=2,summary='file',edits=[{'path':'blob.bin','hash':d}]).get('isError'))
  self.assertEqual(base64.b64decode(store.read_file(p,'blob.bin')['content_base64']),data)
