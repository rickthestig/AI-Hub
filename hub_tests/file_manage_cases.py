"""Rename, move, copy and remove files (hub 1.299.0; hubstore/file_moves.py, hubweb/manage_ops.py, static/js/file-manage.js, docs/file-editor.md)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import io as _io, json as _json, re as _re, shutil as _shutil, subprocess as _subprocess, zipfile as _zipfile
import store
from hubstore import file_moves as fm
from hub_tests.admins_cases import AdminBase
__all__=['FileMovesTests','FileManagePageTests','FileManageHttpTests']

class FileMovesTests(unittest.TestCase):
 def setUp(self): self.p=store.create_project('Moves '+tag())['id']; self.m={}
 def put(self,*edits,summary='s'):
  rev=store.get_project(self.p,history=False)['revision']; return store.patch_files(self.p,rev,summary,[dict(e) for e in edits])['revision']
 def move(self,*pairs):
  m=store.get_project(self.p,history=False)['manifest']; return self.put(*[dict(path=b,hash=m[a]) for a,b in pairs],*[dict(path=a,delete=True) for a,_ in pairs])
 def of(self,path): return [(v['revision'],v['op'],v.get('moved_from'),v.get('moved_to')) for v in store.file_history(self.p,path)['versions']]
 def test_a_move_is_known_from_both_ends_whoever_made_it(self):
  self.put(dict(path='docs/a.md',content='one\ntwo\n'),dict(path='b.md',content='b\n')); self.put(dict(path='docs/a.md',content='one\nTWO\n')); r=self.move(('docs/a.md','notes/a.md'))
  self.assertEqual(self.of('notes/a.md'),[(r,'add','docs/a.md',None)]); self.assertEqual(self.of('docs/a.md'),[(r,'delete',None,'notes/a.md'),(2,'change',None,None),(1,'add',None,None)])
  got=store.file_lines(self.p,'notes/a.md'); self.assertEqual(got['revisions'][str(r)]['moved_from'],'docs/a.md'); self.assertTrue(got['revisions'][str(r)]['added'])
  self.assertNotIn('moved_from',store.file_lines(self.p,'b.md')['revisions']['1'])
  store.checkpoint(self.p,r,'an agent does it with a whole save',files={'c.md':__import__('base64').b64encode(b'b\n').decode()},deleted=['b.md']); self.assertEqual(self.of('c.md')[0][2],'b.md')
 def test_a_copy_a_new_file_and_a_removal_are_no_move(self):
  self.put(dict(path='a.md',content='a\n'),dict(path='b.md',content='b\n')); m=store.get_project(self.p,history=False)['manifest']; self.put(dict(path='copy.md',hash=m['a.md'])); self.put(dict(path='b.md',delete=True),dict(path='n.md',content='new\n'))
  for path in ('copy.md','n.md','b.md'): self.assertEqual(self.of(path)[0][2:],(None,None),path)
 def test_files_that_are_alike_are_told_apart_or_not_named(self):
  self.put(*[dict(path=f'src/{d}/__init__.py',content='') for d in 'abc'],dict(path='x1.txt',content='same'),dict(path='x2.txt',content='same'),dict(path='old.txt',content=''))
  r=self.move(*[(f'src/{d}/__init__.py',f'lib/{d}/__init__.py') for d in 'abc']); self.assertEqual(self.of('lib/b/__init__.py'),[(r,'add','src/b/__init__.py',None)])
  self.move(('x1.txt','y1.txt'),('x2.txt','y2.txt')); self.assertEqual([self.of(p)[0][2] for p in ('y1.txt','y2.txt')],[None,None])   # which one went where cannot be told
  self.move(('old.txt','quite-other.md')); self.assertIsNone(self.of('quite-other.md')[0][2])   # empty files are all alike
 def test_which_files_name_a_file(self):
  odd=chr(0x8a08)+' plan.md'
  self.put(dict(path='README.md',content=f'# x\n\nSee [notes](docs/notes.md).\n[p](docs/{__import__("urllib.parse").parse.quote(odd)})\n'),dict(path='other.md',content='my-notes.md, notes.mdx and notes_md\n'),dict(path='a/deep.txt',content='notes.md\n'),
   dict(path='docs/notes.md',content='I am notes.md\n'),dict(path='bin.dat',content='notes.md\0'),dict(path='docs/'+odd,content='x'),dict(path='code.py',content='open("docs/x")\n'))
  got=store.file_mentions(self.p,['notes.md'],['docs/notes.md']); self.assertEqual((got['files'],got['count'],got['complete']),([dict(path='README.md',line=3),dict(path='a/deep.txt',line=1)],2,True))
  self.assertEqual([f['path'] for f in store.file_mentions(self.p,[odd])['files']],['README.md']); self.assertEqual([f['path'] for f in store.file_mentions(self.p,['docs/'])['files']],['README.md','code.py'])
  self.assertEqual(store.file_mentions(self.p,['docs/'],['a/','README.md'])['count'],1)
  for bad in ([],['']*2,['x']*51,'notes.md',[3]):
   with self.assertRaises(ValueError): store.file_mentions(self.p,bad)
 def test_a_budget_says_so(self):
  self.put(dict(path='a.txt',content='notes.md'))
  was=fm.FM_SECONDS; fm.FM_SECONDS=-1
  try: self.assertEqual((store.file_mentions(self.p,['notes.md'])['complete'],),(False,))
  finally: fm.FM_SECONDS=was

class FileManagePageTests(unittest.TestCase):
 def test_the_page_loads_it_and_only_text_is_drawn(self):
  import server
  read=lambda p:(ROOT/p).read_text(encoding='utf-8'); index=read('static/index.html'); self.assertLess(index.index('static/js/file-link.js'),index.index('static/js/file-manage.js')); self.assertLess(index.index('static/js/file-manage.js'),index.index('static/app.js'))
  self.assertIn('js/file-manage.js',server._core_js_files(index)); src=read('static/js/file-manage.js')
  for bad in ('innerHTML','insertAdjacentHTML','eval(','\\u',"setAttribute('style'"): self.assertNotIn(bad,src)
  for name in _re.findall(r'^(?:async )?(?:function|const|let|var) ([\w$]+)',src,_re.M): self.assertRegex(name,'^(fm|FM_)')
 @unittest.skipUnless(_shutil.which('node'),'needs node')
 def test_as_a_person_uses_it(self):
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/'file_manage_test.js')],capture_output=True,text=True,timeout=300); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn('files, like on your own computer: ok',r.stdout)

class FileManageHttpTests(AdminBase):
 def test_download_of_a_choice(self):
  p=store.create_project('Choice '+self.t)['id']; save(p,{'a.txt':'A','docs/b.txt':'B','docs/c/d.txt':'D','e.txt':'E'}); rev=store.get_project(p)['revision']
  own,_=self.make_admin('fm-own-'+self.t,'owner'); aud,_=self.make_admin('fm-aud-'+self.t,'auditor')
  r=self.me(own,'zip_pick',project_id=p,revision=rev,paths=['a.txt','docs/','gone.txt']); self.assertEqual(r.status_code,200,r.text); got=r.json(); self.assertEqual(got['files'],3)
  z=self.page(own,f'/api/project/{p}/{rev}/zip?pick='+got['pick']); self.assertEqual(z.status_code,200); self.assertIn('3-files',z.headers['content-disposition'])
  with _zipfile.ZipFile(_io.BytesIO(z.content)) as f: self.assertEqual((sorted(f.namelist()),f.read('docs/c/d.txt')),(['a.txt','docs/b.txt','docs/c/d.txt'],b'D'))
  self.assertEqual(self.page(aud,f'/api/project/{p}/{rev}/zip?pick='+got['pick']).status_code,403)   # a pick gives no access
  self.assertEqual(self.me(aud,'zip_pick',project_id=p,revision=rev,paths=['a.txt']).status_code,403); self.assertEqual(self.me(aud,'file_mentions',project_id=p,names=['a.txt']).status_code,403)
  for bad in (f'/api/project/{p}/{rev}/zip?pick=nope',f'/api/project/{self.q}/1/zip?pick='+got['pick']): self.assertEqual(self.page(own,bad).status_code,404,bad)
  self.assertEqual(self.me(own,'zip_pick',project_id=p,revision=rev,paths=['gone.txt']).status_code,400)
 @unittest.skipUnless(_shutil.which('node'),'needs node')
 def test_against_a_real_hub(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app); p=store.create_project('Manage '+self.t)['id']
  save(p,{'README.md':'See docs/notes.md\n','docs/notes.md':'# Notes\n','docs/other.md':'x\n','img.bin':'\0\1','a (1).txt':'one\n'})
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/'file_manage_test.js'),url,p],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn('live: ok',r.stdout)
  m=store.get_project(p,history=False)['manifest']; self.assertEqual(sorted(m),['README.md','a (1).txt','docs/notes.md','docs/other.md','img.bin'])   # all of it was undone
  self.assertEqual(store.file_history(p,'docs/notes.md')['versions'][0].get('moved_from'),'text/notes.md')
