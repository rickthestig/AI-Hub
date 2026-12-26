"""Two things side by side (docs/beside.md, static/js/beside.js): the page's script, its place, and a person's way through it on a stand-in page."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import re as _re, shutil as _shutil, subprocess as _subprocess
__all__=['BesideTests']
_read=lambda p:(ROOT/p).read_text(encoding='utf-8')

class BesideTests(unittest.TestCase):
 def test_the_page_loads_it_early_and_only_nodes_are_drawn(self):
  import server
  index=_read('static/index.html'); at=[index.index('static/js/'+n) for n in ('base.js','beside.js','files.js','talk.js','task-panel.js','access-keys.js','route.js')]
  self.assertEqual(at,sorted(at)); self.assertIn('js/beside.js',server._core_js_files(index)); self.assertIn('data-i="beside"',index)
  src=_read('static/js/beside.js')
  for bad in ('innerHTML','insertAdjacentHTML','eval(','new Function','iframe',"setAttribute('style'"): self.assertNotIn(bad,src.replace('Nothing here uses innerHTML',''))
  for own in _re.findall(r'^(?:async )?(?:function|const|let|var) ([\w$]+)',src,_re.M): self.assertRegex(own,'^(bs|BS_)')
  self.assertIn("frame-ancestors 'none'",server.PORTAL_CSP)   # it needs no frame, so the page still lets nobody frame it
 def test_every_other_script_does_without_it(self):
  for name in ('base','files','task-panel','route','file-link','rail','talk'):
   for line in _read(f'static/js/{name}.js').splitlines():
    for call in _re.findall(r'(?<![\w.])bs[A-Z]\w*(?=\()',line): self.assertTrue(f'typeof {call}' in line or 'ui.beside' in line,(name,line[:160]))
 def test_its_styles_and_the_script_agree_on_the_width(self):
  css,src=_read('static/style.css'),_read('static/js/beside.js'); self.assertIn('BS_FROM=1180',src); self.assertIn('@media (max-width:1179.9px){.bs-put{display:none}}',css)
 def test_people_are_told(self):
  from hubweb import help_docs
  self.assertEqual(help_docs.help_group('docs/beside.md'),'guide'); guide=_read('docs/beside.md')
  for word in ('Open beside','Swap','Escape','1180'): self.assertIn(word,guide)
 @unittest.skipUnless(_shutil.which('node'),'needs node')
 def test_as_a_person_uses_it(self):
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/'beside_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn('beside: ok',r.stdout)
