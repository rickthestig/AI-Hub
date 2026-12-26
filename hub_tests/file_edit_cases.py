"""The portal's code editor (hub 1.133.0, docs/file-editor.md): who may edit, how a save from the editor lands, and the editor's text helpers."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import shutil as _shutil, subprocess as _subprocess
import store
from hubweb import operations
from hub_tests.teamwork_users_cases import UsersBase
__all__=['FileEditAccessTests','FileEditUsersTests','FileEditServerTests','FileEditSaveTests','FileEditorScriptTests']

class FileEditAccessTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Editor '+self.t)['id']; save(self.p,{'a.py':'x = 1\n'})
 def test_portal_and_owner_key_may_edit(self):
  for auth in ('web',''):
   got=store.file_edit_access(self.p,'a.py',auth=auth)
   self.assertTrue(got['may_edit'],got); self.assertEqual(got['review'],'save'); self.assertEqual(got['why'],'')
   self.assertEqual(got['revision'],store.get_project(self.p,history=False)['revision'])
   self.assertEqual(got['edit_max'],1024*1024); self.assertIn(got['locks'],('off','warn','enforce')); self.assertFalse(got['archived'])
  k=store.tokens_create('Editor key '+self.t)
  self.assertTrue(store.file_edit_access(self.p,'a.py',auth=k['id'])['may_edit'])
 def test_read_only_key_is_told_no(self):
  k=store.tokens_create('Read only '+self.t); store.key_policy(k['id'],True,True)
  got=store.file_edit_access(self.p,'a.py',auth=k['id'])
  self.assertFalse(got['may_edit']); self.assertIn('read-only',got['why']); self.assertEqual(got['review'],'save')
 def test_change_review_makes_a_key_propose_but_not_the_portal(self):
  store.change_review_set(self.p,True)
  try:
   k=store.tokens_create('Reviewed '+self.t)
   got=store.file_edit_access(self.p,'a.py',auth=k['id'])
   self.assertTrue(got['may_edit']); self.assertEqual(got['review'],'propose')
   self.assertEqual(store.file_edit_access(self.p,'a.py',auth='web')['review'],'save')
  finally: store.change_review_set(self.p,False)
 def test_changes_nothing_and_checks_its_arguments(self):
  before=(store.get_project(self.p,history=False)['revision'],len(store.audit_list()),len(store.locks_list(self.p)['locks']))
  store.file_edit_access(self.p,'a.py',auth='web')
  self.assertEqual(before,(store.get_project(self.p,history=False)['revision'],len(store.audit_list()),len(store.locks_list(self.p)['locks'])))
  with self.assertRaises(ValueError): store.file_edit_access('nope-'+self.t,'a.py',auth='web')
  with self.assertRaises(ValueError): store.file_edit_access(self.p,'x'*2000,auth='web')

class FileEditUsersTests(UsersBase):
 def test_roles(self):
  self.assertFalse(store.file_edit_access(self.p,'a.txt',auth=self.v)['may_edit'])   # a viewer reads only
  self.assertTrue(store.file_edit_access(self.p,'a.txt',auth=self.s)['may_edit'])
  self.assertTrue(store.file_edit_access(self.p,'a.txt',auth=self.m)['may_edit'])
  self.assertTrue(store.file_edit_access(self.p,'a.txt',auth=self.o)['multi'])
  from hubstore import access
  with self.assertRaises(PermissionError): access.authorize(self.s,'file_edit_access',{'project_id':self.q,'path':'q.txt'})   # not their project
  access.authorize(self.v,'file_edit_access',{'project_id':self.p,'path':'a.txt'})   # a viewer may ask, and is told no

class FileEditServerTests(UsersBase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  from hubweb import login_creds as lc
  import server
  cls.server=server; cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def h(self,who): return {'Authorization':'Bearer '+self.keys[who]['token']}
 def test_rpc_names_the_caller(self):
  self.assertIn('file_edit_access',operations.OPS)
  self.assertGreaterEqual(tuple(map(int,self.server.VERSION.split('.'))),(1,133,0))
  got=self.rpc(self.web,'file_edit_access',project_id=self.p,path='a.txt'); self.assertEqual(got.status_code,200,got.text); self.assertTrue(got.json()['may_edit'])
  got=self.rpc(self.h('vic'),'file_edit_access',project_id=self.p,path='a.txt',auth='web')   # the hub names the caller, whatever it sent
  self.assertEqual(got.status_code,200,got.text); self.assertFalse(got.json()['may_edit'])
  got=self.rpc(self.h('sam'),'file_edit_access',project_id=self.p,path='a.txt'); self.assertTrue(got.json()['may_edit'])
  self.assertEqual(self.rpc(self.h('sam'),'file_edit_access',project_id=self.q,path='q.txt').status_code,403)   # not their project
 def test_page_loads_the_editor(self):
  page=(ROOT/'static'/'index.html').read_text(encoding='utf-8')
  self.assertEqual(page.count('<script src="static/js/file-editor.js" defer></script>'),1)
  self.assertLess(page.index('static/js/file-explorer.js'),page.index('static/js/file-editor.js'))

class FileEditSaveTests(unittest.TestCase):
 """The calls the editor makes, in its order: lock on the first change, check, dry run for the diff, then a merged save."""
 def test_who_is_refused_over_somebody_elses_lock(self):
  """Hub 1.307.0: the editor asks this before it hides Save. The answer goes by the rule that hubstore/locks.py applies to the save itself."""
  t=tag(); p=store.create_project('Lock refusal '+t)['id']; save(p,{'w.txt':'one\n'}); key=store.tokens_create('Lock key '+t)['id']; was=store.teamwork_settings()['settings']['locks']
  self.addCleanup(store.teamwork_settings_set,dict(locks=was))
  for mode,web,other in (('warn',False,False),('off',False,False),('enforce',False,True)):
   store.teamwork_settings_set(dict(locks=mode)); self.assertEqual([store.file_edit_access(p,auth=a)['locks_refuse'] for a in ('web',key)],[web,other],mode)
  store.lock_files(p,[{'path':'w.txt'}],session='s',agent='codex',auth=key); two=store.tokens_create('Lock key two '+t)['id']; edit=[{'path':'w.txt','content':'two\n'}]
  with self.assertRaises(store.Refused): store.patch_files(p,1,'x',edit,session='z',auth=two)
  self.assertTrue(store.patch_files(p,1,'x',edit,session='portal-edit-1',auth='web')['warnings'])
 def test_editor_sequence(self):
  t=tag(); p=store.create_project('Editor save '+t)['id']; save(p,{'w.txt':'one\r\ntwo\r\n','other.txt':'o\n'})
  base=store.get_project(p,history=False)['revision']; s='portal-edit-'+t
  self.assertTrue(store.lock_files(p,[{'path':'w.txt','note':'Editing in the portal'}],minutes=30,session=s,agent='portal editor',auth='web')['ok'])
  save(p,{'other.txt':'changed\n'})   # someone else saves meanwhile
  new='one\r\nTWO\r\n'
  chk=store.check_interference(p,base,edits=[{'path':'w.txt','content':new}],session=s,agent='portal editor',auth='web')
  self.assertIn(chk['verdict'],('clear','changed'),chk)
  dry=store.patch_files(p,base,'Edit w.txt in the portal',[{'path':'w.txt','content':new}],dry_run=True,merge=True,session=s,auth='web')
  self.assertTrue(dry['dry_run']); self.assertIn('+TWO',dry['diff']); self.assertIn('-two',dry['diff']); self.assertEqual(store.get_project(p,history=False)['revision'],base+1)   # a dry run saves nothing
  got=store.patch_files(p,base,'Edit w.txt in the portal',[{'path':'w.txt','content':new}],merge=True,session=s,device='Portal editor',event_id='portal-edit-'+t,auth='web')
  self.assertEqual(got['revision'],base+2)
  import base64
  def text(path): return base64.b64decode(store.read_file(p,path)['content_base64']).decode()
  self.assertEqual(text('w.txt'),new)   # Windows line endings kept
  self.assertEqual(text('other.txt'),'changed\n')   # the other save is kept
  store.unlock_files(p,session=s,auth='web')
  self.assertEqual([l for l in store.locks_list(p)['locks'] if l.get('path')=='w.txt'],[])

@unittest.skipUnless(_shutil.which('node'),'node is not installed')
class FileEditorScriptTests(unittest.TestCase):
 def test_editor_text_helpers(self):
  test=ROOT/'portal_tests'/'file_editor_test.js'
  r=_subprocess.run(['node',str(test),str(ROOT/'static'/'js'/'file-editor.js')],capture_output=True,text=True,timeout=120)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
