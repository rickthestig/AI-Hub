"""A better editor (hub 1.304.0, hubweb/edit_ops.py, static/js/editor-tools.js, docs/file-editor.md): the places where two changes meet, who may ask for them, and the page's part."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json as _json, re as _re, shutil as _shutil, subprocess as _subprocess
import store
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import UsersBase
from hubweb.edit_ops import file_edit_regions as _regions
__all__=['EditorRegionsTests','EditorRegionsAccessTests','EditorToolsPageTests','EditorToolsLiveTests']
_read=lambda p:(ROOT/p).read_text(encoding='utf-8')

class EditorRegionsTests(unittest.TestCase):
 def setUp(self): self.p=store.create_project('Editor '+tag())['id']
 def put(self,files): return store.patch_files(self.p,store.get_project(self.p,history=False)['revision'],'Save',[{'path':k,**({'delete':True} if v is None else {'content':v})} for k,v in files.items()],auth='web')['revision']
 def test_the_places_are_what_the_save_refuses(self):
  base=self.put({'a.md':'one\ntwo\nthree\nfour\nfive\n'}); self.put({'a.md':'ONE\ntwo\nthree theirs\nfour\nfive\n'}); mine='one\ntwo\nthree mine\nfour\nfive mine\n'
  self.assertFalse(store.patch_files(self.p,base,'x',[{'path':'a.md','content':mine}],dry_run=True,merge=True,auth='web')['would_merge'])
  got=_regions(self.p,'a.md',base,mine); self.assertEqual(got['revision'],base+1); self.assertEqual(got['latest'],'ONE\ntwo\nthree theirs\nfour\nfive\n')
  self.assertEqual(got['pieces'],[{'same':'ONE\ntwo\n'},dict(clash=[3,3],base='three\n',mine='three mine\n',theirs='three theirs\n'),{'same':'four\nfive mine\n'}])   # what only one side changed is settled
  self.assertEqual(store.get_project(self.p,history=False)['revision'],base+1)   # a read
  done=''.join(p.get('same') or p['theirs']+p['mine'] for p in got['pieces']); self.assertIn('diff',store.patch_files(self.p,got['revision'],'x',[{'path':'a.md','content':done}],dry_run=True,merge=True,auth='web'))
 def test_line_ends_new_files_and_deleted_ones(self):
  base=self.put({'w.txt':'a\r\nb\r\n','x.md':'x'}); self.put({'w.txt':'a\r\nB\r\n','new.md':'theirs\n'}); got=_regions(self.p,'w.txt',base,'a\r\nb mine\r\n')
  self.assertEqual(got['pieces'][1]['mine'],'b mine\r\n'); self.assertEqual(got['pieces'][1]['theirs'],'B\r\n')
  got=_regions(self.p,'new.md',base,'mine\n'); self.assertEqual([(p['mine'],p['theirs']) for p in got['pieces']],[('mine\n','theirs\n')])   # both made it
  r=self.put({'x.md':None}); self.assertEqual(_regions(self.p,'x.md',base,'y'),dict(project_id=self.p,path='x.md',revision=r,deleted=True))
 def test_refusals(self):
  base=self.put({'a.md':'a\n'}); store.checkpoint(self.p,base,'bin',files={'b.bin':base64.b64encode(b'\x00\x01').decode()})
  for args,why in ((('../a',base,'x'),''),(('a.md',True,'x'),'Integer'),(('a.md','1','x'),'Integer'),(('a.md',base,None),'at most'),(('a.md',base,'x'*(1024*1024+1)),'at most'),(('a.md',99,'x'),''),(('b.bin',base,'x'),'not a text file')):
   with self.subTest(args[0],why=why), self.assertRaisesRegex(ValueError,why): _regions(self.p,*args)
  with self.assertRaises(ValueError): _regions('0'*32,'a.md',1,'x')

class EditorRegionsAccessTests(UsersBase):
 def test_as_reading_the_file(self):
  from hubstore import access
  from hubweb import operations
  self.assertIn('file_edit_regions',operations.OPS)
  access.authorize(self.v,'file_edit_regions',{'project_id':self.p,'path':'a.txt'})
  with self.assertRaises(PermissionError): access.authorize(self.s,'file_edit_regions',{'project_id':self.q,'path':'q.txt'})   # not their project
 def test_over_the_wire(self):
  from starlette.testclient import TestClient
  from hubweb import login_creds as lc
  import server
  http=TestClient(server.app,raise_server_exceptions=False); web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
  ask=lambda h,p,path: http.post('/api/rpc',json=dict(op='file_edit_regions',args=dict(project_id=p,path=path,base_revision=1,text='mine')),headers=h); key=lambda who: {'Authorization':'Bearer '+self.keys[who]['token']}
  self.assertEqual(ask(web,self.p,'a.txt').status_code,200); self.assertEqual(ask(key('vic'),self.p,'a.txt').status_code,200); self.assertEqual(ask(key('sam'),self.q,'q.txt').status_code,403)

class EditorToolsPageTests(unittest.TestCase):
 def test_the_page_loads_it_and_only_text_is_drawn(self):
  import server
  index=_read('static/index.html'); at=[index.index('static/js/'+n) for n in ('markdown.js','file-editor.js','who-wrote.js','drop-upload.js','editor-tools.js')]; self.assertEqual(at,sorted(at)); self.assertLess(at[-1],index.index('static/app.js'))
  self.assertIn('js/editor-tools.js',server._core_js_files(index)); src=_read('static/js/editor-tools.js')
  for bad in ('innerHTML','insertAdjacentHTML','eval(','\\u','createObjectURL',"setAttribute('style'"): self.assertNotIn(bad,src)
  for name in _re.findall(r'^(?:async )?(?:function|const|let|var) ([\w$]+)',src,_re.M): self.assertRegex(name,'^(ed2|ED2)')
  self.assertEqual(set(_re.findall(r'\bed2\w+(?=\()',_read('static/js/file-editor.js')))-set(_re.findall(r'function (ed2\w+)',src)),set())   # what the editor calls is there
 @unittest.skipUnless(_shutil.which('node'),'needs node')
 def test_as_a_person_uses_it(self):
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/'editor_tools_test.js')],capture_output=True,text=True,timeout=300); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn('editor tools: ok',r.stdout)

@unittest.skipUnless(_shutil.which('node'),'needs node')
class EditorToolsLiveTests(AdminBase):
 def test_against_a_real_hub(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app); p=store.create_project('Editor '+self.t)['id']; save(p,{'notes/day.md':'# Day\r\n\r\ntwo\r\nthree\r\nfour\r\nfive\r\n'})
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/'editor_tools_test.js'),url,_json.dumps(dict(project=p))],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn('live: ok',r.stdout)
