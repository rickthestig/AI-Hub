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
 def test_board_card_opens_and_home_draws(self):
  """A board card's pop-up and Home against a stand-in page (hub 1.194.1: portal_tests/board_open_test.js, home_board_test.js)."""
  import subprocess
  for name in ('board_open_test.js','home_board_test.js','board_views_test.js','home_calm_test.js','start_example_test.js','project_tools_test.js','settings_intents_test.js','window_state_test.js','review_surface_test.js','access_keys_test.js','create_once_test.js','pending_outcomes_test.js','prefs_test.js','catch_up_test.js','setting_why_test.js','offline_reconcile_test.js','graph_focus_test.js','nav_settings_pilots_test.js'):   # 1.195.0-1.210.0: the UI redesign (docs/ui-redesign.md)
   with self.subTest(test=name):
    r=subprocess.run(['node',str(ROOT/'portal_tests'/name)],capture_output=True,text=True,timeout=120)
    self.assertEqual(r.returncode,0,r.stdout+r.stderr)
 def test_quality_of_life_helpers(self):
  """The quality-of-life pass (hub 1.210.1: portal_tests/polish_test.js): title per view, drafts per project, names for bare fields, toasts
  inside pop-ups, plain network errors."""
  import subprocess
  test=ROOT/'portal_tests'/'polish_test.js'
  if not test.exists(): self.skipTest('portal_tests/polish_test.js is not in this copy')
  r=subprocess.run(['node',str(test)],capture_output=True,text=True,timeout=120)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
  names=ROOT/'portal_tests'/'private_names_test.js'   # no shared portal script calls a helper that a wrapped script keeps to itself
  if names.exists():
   r=subprocess.run(['node',str(names)],capture_output=True,text=True,timeout=120)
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
# 1.262.0: the client's own tests in six parts beside each other, each a class of its own: as one test they took three minutes, near where the runner takes a test for stuck.
_CLIENT_PARTS=6
_RUN_PART="""import sys,unittest
folder,names=sys.argv[1],sys.argv[2:]; sys.path.insert(0,folder)
suite=unittest.TestSuite(unittest.TestLoader().discover(folder,pattern=n) for n in names)
r=unittest.TextTestRunner().run(suite); sys.exit(0 if r.wasSuccessful() and r.testsRun else 1)"""
class ClientPart:
 part=0
 def test_client_suites(self):
  import subprocess
  for directory in ('client','client/tests'):
   files=sorted((ROOT/directory).glob('test*.py'),key=lambda f:(-f.stat().st_size,f.name)); names=[f.name for f in files][self.part::_CLIENT_PARTS]
   if not names: continue
   with self.subTest(directory=directory):
    result=subprocess.run([sys.executable,'-c',_RUN_PART,directory,*names],cwd=ROOT,capture_output=True,text=True,timeout=220)
    self.assertEqual(result.returncode,0,result.stdout+result.stderr)
@unittest.skipUnless(sys.platform.startswith('linux'),'Linux client deployment checks')
class LinuxClient1Tests(ClientPart,unittest.TestCase): part=0
@unittest.skipUnless(sys.platform.startswith('linux'),'Linux client deployment checks')
class LinuxClient2Tests(ClientPart,unittest.TestCase): part=1
@unittest.skipUnless(sys.platform.startswith('linux'),'Linux client deployment checks')
class LinuxClient3Tests(ClientPart,unittest.TestCase): part=2
@unittest.skipUnless(sys.platform.startswith('linux'),'Linux client deployment checks')
class LinuxClient4Tests(ClientPart,unittest.TestCase): part=3
@unittest.skipUnless(sys.platform.startswith('linux'),'Linux client deployment checks')
class LinuxClient5Tests(ClientPart,unittest.TestCase): part=4
@unittest.skipUnless(sys.platform.startswith('linux'),'Linux client deployment checks')
class LinuxClient6Tests(ClientPart,unittest.TestCase): part=5
