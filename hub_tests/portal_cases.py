"""Portal checks (syntax highlighter, layout in headless Chromium) and Linux client deployment checks."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

import shutil as _shutil
@unittest.skipUnless(_shutil.which('node'), 'node is not installed')
class PortalSyntaxTests(unittest.TestCase):
 def test_highlighter_languages_roundtrip_and_speed(self):
  import subprocess
  root=ROOT
  r=subprocess.run(['node',str(root/'portal_tests'/'syntax_test.js'),str(root/'static'/'js'/'highlight.js')],capture_output=True,text=True,timeout=120)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
 def test_markdown_preview_parser(self):
  """Markdown previews (hub 1.103.0): blocks, inline, where links may go, and speed on hostile input (portal_tests/markdown_test.js)."""
  import subprocess
  test=ROOT/'portal_tests'/'markdown_test.js'
  if not test.exists(): self.skipTest('portal_tests/markdown_test.js is not in this copy')
  r=subprocess.run(['node',str(test),str(ROOT/'static'/'js'/'markdown.js')],capture_output=True,text=True,timeout=120)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
class PortalLayoutTests(unittest.TestCase):
 """Every portal view in headless Chromium (portal_tests/layout_check.py). Skipped where Playwright or a Chromium is missing, or with AIHUB_SKIP_LAYOUT=1."""
 def test_portal_views_have_no_layout_problems(self):
  import subprocess
  if os.environ.get('AIHUB_SKIP_LAYOUT')=='1': self.skipTest('AIHUB_SKIP_LAYOUT=1')
  root=ROOT
  r=subprocess.run([sys.executable,str(root/'portal_tests'/'layout_check.py')],capture_output=True,text=True,timeout=900)
  if r.returncode==2: self.skipTest(r.stdout.strip())
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
@unittest.skipUnless(sys.platform.startswith('linux'), 'Linux client deployment checks')
class LinuxClientTests(unittest.TestCase):
 def test_client_suites(self):
  import subprocess
  for directory in ('client','client/tests'):
   with self.subTest(directory=directory):
    result=subprocess.run([sys.executable,'-m','unittest','discover','-s',directory],cwd=ROOT,capture_output=True,text=True,timeout=120)
    self.assertEqual(result.returncode,0,result.stdout+result.stderr)
