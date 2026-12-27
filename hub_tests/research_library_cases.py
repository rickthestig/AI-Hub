"""Research library (hub 1.310.0, docs/research-library.md, builtin/plugins/research-library): the plugin's manifest and files, and its own scripts run in node."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json as _json, re as _re, shutil as _shutil, subprocess as _subprocess
__all__=['ResearchLibraryTests']
_DIR=ROOT/'builtin'/'plugins'/'research-library'
_read=lambda p:p.read_text(encoding='utf-8')
_SCRIPTS=lambda:sorted((_DIR/'js').glob('*.mjs'))

class ResearchLibraryTests(unittest.TestCase):
 def setUp(self): self.m=_json.loads(_read(_DIR/'plugin.json')); self.app=self.m['app']
 def test_the_manifest_asks_for_little_and_is_off_at_first(self):
  self.assertEqual((self.m['format'],self.m['id'],self.m['default'],self.app['api']),(1,'research-library','off',1))
  self.assertEqual(self.app['files'],dict(read=['*.pdf','*.bib'],write=['library/'])); self.assertNotIn('previews',self.app)
  self.assertEqual({d['name']:d['agents'] for d in self.app['data']},dict(papers='write',highlights='write',notes='write',pages='write',shelves='write',views='none',indexed='none',asks='none'))
  self.assertEqual([(s['host'],s['optional']) for s in self.app['sites']],[('api.crossref.org',True)]); self.assertIn('Only the DOI is sent',self.app['sites'][0]['why'])
  for s in self.app['screens']: self.assertTrue((_DIR/s['entry']).is_file())
  self.assertEqual({o['screen'] for o in self.app['opens']},{s['key'] for s in self.app['screens']})
 def test_pdf_js_is_pinned_and_not_in_the_repository(self):
  [part]=self.app['parts']; self.assertRegex(part['sha256'],'^[0-9a-f]{64}$'); self.assertTrue(part['url'].startswith('https://registry.npmjs.org/pdfjs-dist/')); self.assertEqual(part['license'],'Apache-2.0')
  for to,src in part['files'].items(): self.assertTrue(to.startswith('vendor/') and src.startswith('package/') and to.endswith('/')==src.endswith('/'),to); self.assertNotRegex(src,'sandbox|quickjs')
  self.assertFalse((_DIR/'vendor').exists())
  self.assertEqual({p.suffix for p in _DIR.rglob('*') if p.is_file()},{'.json','.html','.css','.mjs'})
 def test_nothing_reaches_outside_the_frame_but_through_the_hub(self):
  page=_read(_DIR/'index.html'); self.assertNotRegex(page,r'<script>|<style|\son\w+=|https?:')
  hosts=set()
  for p in _SCRIPTS():
   src=_read(p)
   for bad in ('innerHTML','outerHTML','insertAdjacentHTML','document.write','eval(','new Function','localStorage','sessionStorage','document.cookie','window.open'): self.assertNotIn(bad,src,p.name)
   if 'fetch(' in src: self.assertEqual(p.name,'details.mjs'); hosts|=set(_re.findall(r"fetch\('https://([\w.]+)/",src))
   for f in _re.findall(r"from '\./([\w.]+)'",src): self.assertTrue((_DIR/'js'/f).is_file(),f'{p.name}: {f}')
  self.assertEqual(hosts,{'api.crossref.org'})
 def test_people_are_told(self):
  from hubweb import help_docs
  self.assertEqual(help_docs.help_group('docs/research-library.md'),'guide'); guide=_read(ROOT/'docs'/'research-library.md')
  for w in ('api.crossref.org','plugin_data_save','OCR','library/notes/'): self.assertIn(w,guide)
 def node(self,name,says):
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/name)],capture_output=True,text=True,timeout=300); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn(says,r.stdout)
 @unittest.skipUnless(_shutil.which('node'),'needs node')
 def test_its_parts(self): self.node('research_library_test.js','research library, its parts: ok')   # PDFJS_PACKAGE names the unpacked pdfjs-dist package; without it no real PDF is read
 @unittest.skipUnless(_shutil.which('node'),'needs node')
 def test_as_a_person_uses_it(self): self.node('research_library_page_test.js','research library on a page: ok')
