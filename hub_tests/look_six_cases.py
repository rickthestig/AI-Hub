"""Faults found by looking at the live hub 1.280.0 (hub 1.280.1): the pages by portal_tests/look_six_test.js, and the style rules of rows of buttons. The others are
in the tests of their own scripts."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import os, shutil as _shutil, subprocess, unittest
from pathlib import Path
from hub_tests.look_five_cases import LookFiveWordsTests as _Words
__all__=['LookSixPageTests','LookSixStyleTests']
ROOT=Path(__file__).resolve().parents[1]

@unittest.skipUnless(_shutil.which('node'),'node is not installed')
class LookSixPageTests(unittest.TestCase):
 def test_the_pages(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'look_six_test.js')],capture_output=True,text=True,timeout=120,env=dict(os.environ,TZ='UTC')); self.assertEqual(r.returncode,0,r.stdout+r.stderr); self.assertIn('all checks passed',r.stdout)

class LookSixStyleTests(unittest.TestCase):
 setUpClass=classmethod(_Words.setUpClass.__func__); rule=_Words.rule
 def test_buttons_stand_under_what_they_belong_to(self):
  for rule in ('.tool-form>.row-actions','.open-door>.row-actions,.self-run>.row-actions'): got=self.rule(rule); self.assertEqual((got['max-width'],got['justify-content']),('none','flex-start'))
 def test_find_a_conversation_is_there_while_there_is_no_list_beside_it(self):
  self.assertIn('.talk-start-find{display:none}',self.css); self.assertRegex(self.css,r'@media \(max-width:900px\)\{\s*\.talk\{[^@]*\.talk-start-find\{display:block')
