"""Easier to read (hub 1.302.0, docs/easier-to-read.md): the pages' own test, the scripts' place and names, which pictures a change gives, and the way to a
long file and a picture on a real local hub."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64 as _b64, json as _json, re as _re, shutil as _shutil, subprocess as _subprocess
import store
from hub_tests.admins_cases import AdminBase
__all__=['EasierToReadTests','EasierToReadLiveTests']
_read=lambda p:(ROOT/p).read_text(encoding='utf-8')
_NEW=('math-lite','read-view','file-tree-view','long-text','print-one','picture-pair')
_ONE=_b64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='); _TWO=_b64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
_enc=lambda b:_b64.b64encode(b if isinstance(b,bytes) else b.encode()).decode()

class EasierToReadTests(unittest.TestCase):
 def test_html_in_markdown(self):
  "Hub 1.306.0 (static/js/md-html.js): loaded before markdown.js on both pages, names of its own, and its own test."
  for page in ('static/index.html','static/me.html'): t=_read(page); self.assertLess(t.index('static/js/md-html.js'),t.index('static/js/markdown.js'),page)
  src=_read('static/js/md-html.js')
  for bad in ('innerHTML=','insertAdjacentHTML','eval(','new Function',"setAttribute("): self.assertNotIn(bad,src)
  for name in _re.findall(r'^(?:async )?(?:function|const|let|var) ([\w$]+)',src,_re.M): self.assertRegex(name,'^(mh|MH)',name)
  css=_read('static/style.css'); self.assertRegex(css,r'\.md-body \.md-table\{[^}]*overflow-wrap:break-word')   # a column was one letter wide
  if _shutil.which('node'): r=_subprocess.run(['node',str(ROOT/'portal_tests/md_html_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,(r.stdout+r.stderr)[-3000:])
 def test_the_pages_load_it_and_only_text_is_drawn(self):
  import server
  index=_read('static/index.html'); core=server._core_js_files(index)
  for n in _NEW:
   self.assertEqual(index.count(f'static/js/{n}.js'),1,n); self.assertIn(f'js/{n}.js',core); src=_read(f'static/js/{n}.js')
   for bad in ('innerHTML','insertAdjacentHTML','eval(','new Function','\\u','blob:',"setAttribute('style'"): self.assertNotIn(bad,src,n)
   for name in _re.findall(r'^(?:async )?(?:function|const|let|var) ([\w$]+)',src,_re.M): self.assertRegex(name,'^(rd|RD)',n)
  me=_read('static/me.html')   # a person's own page draws Markdown too
  for n in ('math-lite','read-view'): self.assertEqual(me.count(f'static/js/{n}.js'),1)
 def test_a_change_names_its_pictures(self):
  p=store.create_project('Pictures '+tag())['id']; svg='<svg xmlns="http://www.w3.org/2000/svg"/>'
  store.checkpoint(p,0,'One',files={'a.png':_enc(_ONE),'gone.png':_enc(_ONE),'move.png':_enc(_ONE+b'x'),'l.svg':_enc(svg),'d.zip':_enc(b'\x00\xff'),'t.txt':_enc('x')})
  store.checkpoint(p,1,'Two',files={'a.png':_enc(_TWO),'new.gif':_enc(_TWO),'moved.png':_enc(_ONE+b'x'),'l.svg':_enc(svg.replace('/>',' width="9"/>')),'d.zip':_enc(b'\x00\xfe'),'t.txt':_enc('y')},deleted=['gone.png','move.png'])
  a,b=(store.get_project(p,r)['manifest'] for r in (1,2)); at={f['path']:f for s in store.review_guide(project_id=p,a=1,b=2)['sections'] for f in s['files']}
  self.assertEqual({k:f.get('pic') for k,f in at.items()},{'a.png':[a['a.png'],b['a.png']],'new.gif':['',b['new.gif']],'gone.png':[a['gone.png'],''],'moved.png':None,'l.svg':[a['l.svg'],b['l.svg']],'d.zip':None,'t.txt':None})
  self.assertTrue(at['l.svg']['diff']); d=store.diff_revisions(p,1,2,'a.png')['file']; self.assertEqual((d['binary'],d['old_hash'],d['new_hash']),(True,a['a.png'],b['a.png']))
 def test_a_proposed_picture_written_as_text_waits_without_one(self):
  """A proposed text is stored when it is saved, so there is nothing to load yet: the words are shown, and no picture that would be missing."""
  from hubstore import review_guide as rg
  with store.connect() as c:
   s=rg._rvg_fill(c,{},{},{},{'n.svg':'<svg/>'}); path,status,old,new=s['files'][0]; self.assertEqual((path,status,old),('n.svg','added','')); self.assertFalse(s['pic'](old,new))
 @unittest.skipUnless(_shutil.which('node'),'needs node')
 def test_as_a_person_uses_it(self):
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/'easier_to_read_test.js')],capture_output=True,text=True,timeout=300); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn('easier to read: ok',r.stdout)

@unittest.skipUnless(_shutil.which('node'),'needs node')
class EasierToReadLiveTests(AdminBase):
 def test_against_a_real_hub(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app); p=store.create_project('Easier to read '+self.t)['id']; pad=' '*40
  big=''.join(('ERROR at 59000\n' if i==59000 else 'INFO 60000' if i==60000 else f'INFO {i}{pad}\n') for i in range(1,60001)); self.assertGreater(len(big),2*1024*1024)
  store.checkpoint(p,0,'One',files={'a.png':_enc(_ONE),'big.log':_enc(big),'big.dat':_enc(b'\xff\xfe\x00'*900000)}); store.checkpoint(p,1,'Two',files={'a.png':_enc(_TWO)})
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/'easier_to_read_test.js'),url,_json.dumps(dict(project=p,revision=2,big=len(big)))],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn('live: ok',r.stdout)
