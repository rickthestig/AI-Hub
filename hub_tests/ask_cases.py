"""In-portal questions (hub 1.211.0; Q-05 and Q-10 of docs/audits/qol-2026-12-21/usability.md): static/js/ask.js asks in the portal's own
pop-ups where the scripts used the browser's prompt() and alert(). portal_tests/ask_test.js runs the helpers under node against a stand-in
page and guards every portal script; the cases here check that the hub serves the script to every page that asks."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

import shutil as _shutil, subprocess as _subprocess, re as _re
class AskQuestionsTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret'}
 @unittest.skipUnless(_shutil.which('node'),'node is not installed')
 def test_the_questions_and_the_guards_under_node(self):
  """Every helper's answers, focus and stacking; no browser prompt() or alert() left in the portal's scripts; every question awaited. Also
  the Work Log pause (its reason is asked in the portal now) and the check that no shared script calls a wrapped script's private helper."""
  for name in ('ask_test.js','worklog_tools_test.js','private_names_test.js'):
   with self.subTest(test=name):
    r=_subprocess.run(['node',str(ROOT/'portal_tests'/name)],capture_output=True,text=True,timeout=180)
    self.assertEqual(r.returncode,0,(r.stdout+r.stderr)[-6000:])
 def test_the_script_is_plain_and_safe_for_the_page_rules(self):
  js=(ROOT/'static'/'js'/'ask.js').read_text(encoding='utf-8')
  for bad in ('innerHTML','eval(','insertAdjacentHTML','document.write','style='): self.assertNotIn(bad,js)   # script-src 'self'; style-src 'self'
  self.assertNotIn("type='password'",js); self.assertIn("if(type==='password')throw",js)   # never a way to ask for a secret
  for name in ('askYesNo','askText','askChoice','askForm','askTyped','tell'): self.assertRegex(js,r'(?m)^function '+name+r'\(')
  css=(ROOT/'static'/'style.css').read_text(encoding='utf-8')
  block=css[css.index('/* ---- In-portal questions (hub 1.211.0) ---- */'):]
  self.assertIn('dialog.ask-dialog{',block)
  self.assertIsNone(_re.search(r'#[0-9a-fA-F]{3,8}\b|rgb\(',block),'the pop-up takes its colours from the theme')
 def test_the_hub_serves_it_to_every_page_that_asks(self):
  r=self.http.get('/static/js/ask.js',headers=self.web)
  self.assertEqual(r.status_code,200); self.assertIn('javascript',r.headers['content-type']); self.assertIn('function askYesNo(',r.text)
  # the portal's one bundle (and so the Classic look, which is the same page): right after base.js, before every script that may ask
  core=self.http.get(f'/static/bundle-core.js?v={self.server.asset_hash()}',headers=self.web).text
  at=[core.index(f'// === js/{n} ===') for n in ('base.js','ask.js','views.js')]
  self.assertEqual(at,sorted(at)); self.assertNotIn('// === ',core[at[0]+1:at[1]])
  files=self.server._core_js_files((ROOT/'static'/'index.html').read_text(encoding='utf-8'))
  self.assertEqual(files[files.index('js/base.js')+1],'js/ask.js')
  for late in ('js/locks.js','js/scratchpad.js','js/groups.js'): self.assertLess(files.index('js/ask.js'),files.index(late))   # scripts added to the bundle that ask too
  # the separate pages, which do not load base.js
  for page in ('alerts.html','clashes.html','setup-guide.html','login-setup.html'):
   with self.subTest(page=page):
    r=self.http.get('/static/'+page,headers=self.web)
    self.assertEqual(r.status_code,200); self.assertEqual(r.text.count('<script src="js/ask.js" defer></script>'),1)
    self.assertLess(r.text.index('js/ask.js'),r.text.index(page.replace('.html','.js')))
  me=(ROOT/'static'/'me.html').read_text(encoding='utf-8')
  self.assertEqual(me.count('<script src="static/js/ask.js" defer></script>'),1); self.assertLess(me.index('<script src="static/js/ask.js"'),me.index('<script src="static/js/me.js"'))
  self.assertIn('static/js/ask.js?v=',self.server._asset_state()['me_html'].decode('utf-8'))   # a person's own page gets it with the version stamp
