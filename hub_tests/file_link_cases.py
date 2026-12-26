"""A link to one file (hub 1.298.0, docs/file-editor.md, static/js/file-link.js): the address, the page's scripts, and the way back to it after a sign-in."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json as _json, re as _re, shutil as _shutil, subprocess as _subprocess, urllib.parse as _parse
import store
from hub_tests.admins_cases import AdminBase
__all__=['FileLinkTests','FileLinkLiveTests']
_read=lambda p:(ROOT/p).read_text(encoding='utf-8')

class FileLinkTests(unittest.TestCase):
 def test_the_page_loads_it_and_only_text_is_drawn(self):
  import server
  index=_read('static/index.html'); at=[index.index('static/js/'+n) for n in ('route.js','files.js','canvas-edit.js','file-link.js')]; self.assertEqual(at[-1],max(at)); self.assertLess(at[-1],index.index('static/app.js'))
  self.assertIn('js/file-link.js',server._core_js_files(index)); src=_read('static/js/file-link.js')
  for bad in ('innerHTML','insertAdjacentHTML','eval(','\\u'): self.assertNotIn(bad,src)
  for name in _re.findall(r'^(?:async )?(?:function|const|let|var) ([\w$]+)',src,_re.M): self.assertRegex(name,'^fileLink')
 def test_a_sign_in_comes_back_to_a_file(self):
  from hubweb import oauth_store as o
  path='docs/'+chr(0x8a08)*4+' 50% #1.md'; to=o.PREFIX+'/#file/0123456789abcdef0123456789abcdef/'+_parse.quote(path,safe=''); self.assertLess(len(to),300)
  back=lambda n:self._target(o,n); self.assertEqual(back(to),o.ORIGIN+to)
  for bad in ('https://elsewhere.test'+to,'//elsewhere.test/',o.PREFIX+'//elsewhere.test',o.PREFIX+'/'+'a'*2000): self.assertEqual(back(bad),o.ORIGIN+o.PREFIX+'/')
 def _target(self,o,path):
  rid=o.begin_portal(next_path=path)
  with store.connect() as c: return c.execute('SELECT * FROM oauth_requests WHERE id=?',(rid,)).fetchone()[2]
 @unittest.skipUnless(_shutil.which('node'),'needs node')
 def test_as_a_person_uses_it(self):
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/'file_link_test.js')],capture_output=True,text=True,timeout=300); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn('a link to one file: ok',r.stdout)

@unittest.skipUnless(_shutil.which('node'),'needs node')
class FileLinkLiveTests(AdminBase):
 def test_against_a_real_hub(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app); p=store.create_project('File links '+self.t)['id']; path='docs/'+chr(0x8a08)+' 50% #1 (a?)&b.md'; save(p,{path:'# Plan\n','Plan.canvas':'{"nodes":[],"edges":[]}\n'})
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/'file_link_test.js'),url,_json.dumps(dict(project=p,path=path))],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn('live: ok',r.stdout)
