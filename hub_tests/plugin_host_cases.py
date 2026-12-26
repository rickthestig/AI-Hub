"""Plugins with screens, the browser's side (hub 1.310.0, docs/plugins.md): the locked frame and what the hub's page does for it (static/js/plugin-host.js), the screen's own script and
look (static/plugin-sdk.js, plugin-ui.css), where screens show (plugin-tabs.js, plugin.html, me-plugins.js) and Settings, Plugins (plugin-app.js). The hub's side has cases of its own."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import re, shutil, subprocess
__all__=['PluginHostTests']
_read=lambda p:(ROOT/p).read_text(encoding='utf-8')
OURS=('js/plugin-host.js','js/plugin-tabs.js','js/plugin-app.js','js/me-plugins.js','plugin-page.js','plugin-sdk.js')

class PluginHostTests(unittest.TestCase):
 def test_the_frame_has_no_rights_and_text_stays_text(self):
  host=_read('static/js/plugin-host.js'); self.assertEqual(re.findall(r"setAttribute\('sandbox','([^']*)'\)",host),['allow-scripts allow-forms'])
  self.assertIn("setAttribute('allow','')",host); self.assertIn("e.source!==frame.contentWindow||e.origin!=='null'",host)
  for f in OURS:
   src=_read('static/'+f)
   for bad in ('innerHTML','insertAdjacentHTML','outerHTML','eval(','document.write','\\u','allow-same-origin'): self.assertNotIn(bad,src,f)
 def test_the_pages_load_it(self):
  import server
  index=_read('static/index.html'); at=[index.index('static/js/'+n) for n in ('files.js','plugins.js','plugin-app.js','plugin-host.js','plugin-tabs.js','route.js')]; self.assertEqual(at,sorted(at)); self.assertLess(at[-1],index.index('static/app.js'))
  for n in ('plugin-app.js','plugin-host.js','plugin-tabs.js'): self.assertIn('js/'+n,server._core_js_files(index))
  me=_read('static/me.html'); at=[me.index('static/js/'+n) for n in ('me.js','plugin-host.js','me-plugins.js')]; self.assertEqual(at,sorted(at)); self.assertIn('id="me-plugins-panel"',me)
  page=_read('static/plugin.html'); self.assertNotRegex(page,r'<script(?![^>]*\bsrc=)|<style|\son\w+='); at=[page.index('src="'+n) for n in ('js/ask.js','js/plugin-host.js','plugin-page.js')]; self.assertEqual(at,sorted(at))
  for f in re.findall(r'(?:src|href)="((?:js/)?[\w.-]+\.(?:js|css))"',page): self.assertTrue((ROOT/'static'/f).is_file(),f)
  for f,names in (('plugin-host.js','(plugin|PLUGIN_)(Host|HOST_|Mount$|Params)'),('plugin-tabs.js','(pluginTabs|PLUGIN_TABS)'),('plugin-app.js','pluginApp')):
   for name in re.findall(r'^(?:async )?(?:function|const|let|var) ([\w$]+)',_read('static/js/'+f),re.M): self.assertRegex(name,'^'+names)
 def test_the_look_is_the_hubs_own(self):
  css=_read('static/plugin-ui.css'); style=_read('static/style.css'); sent=set(''.join(re.search(r"PLUGIN_HOST_LOOK=\('([^']*)'\s*\+'([^']*)'\)",_read('static/js/plugin-host.js')).groups()).split())
  used=set(re.findall(r'var\(--([\w-]+)',css))-{'c'}; self.assertEqual(used-sent,set(),'the page sends every variable the look uses')
  for v in sent: self.assertRegex(style,r'--'+re.escape(v)+':',v)
  self.assertEqual(re.findall(r'(?<![\w&-])#[0-9a-f]{3,8}\b|\brgba?\([^)]*\)',css),['#fff'],'colours come from the hub: the white on a pressed danger button is what style.css has too')
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_as_a_person_and_an_attacker_use_it(self):
  for name,said in (('plugin_host','the host: ok'),('plugin_tabs','their places: ok'),('plugin_settings','their settings: ok')):
   with self.subTest(name):
    r=subprocess.run(['node',str(ROOT/'portal_tests'/(name+'_test.js'))],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn(said,r.stdout)
