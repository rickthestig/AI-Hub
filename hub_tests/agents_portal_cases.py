"""Hub 1.323.0: what running real agents from the Board showed in the portal. portal_tests/agents_portal_test.js does the pages; here are the style rules of the lists of buttons."""
import os, re, shutil as _shutil, subprocess, unittest
from hub_tests.fixtures import ROOT

class AgentsPortalStyleTests(unittest.TestCase):
 def test_a_row_that_is_a_button_fills_its_list(self):
  """button centres what is in it, so a row of several lines must say otherwise: a conversation's row was 547 px wide in a list of 290, its text in the middle."""
  css=re.sub(r'/\*.*?\*/','',(ROOT/'static'/'style.css').read_text('utf-8'),flags=re.S)
  self.assertRegex(css,r'\nbutton,\.button\{display:inline-flex;align-items:center;justify-content:center')
  rule=lambda c: re.search(r'(?:^|[}\n])\s*'+re.escape(c)+r'\{([^}]*)\}',css).group(1)
  self.assertIn('align-items:stretch',rule('.talk-item')); self.assertIn('justify-content:flex-start',rule('.talk-item'))
  for c in ('.cv-choice','.askhub-source','.widget-ready-one','.file.hit','.board-card','.card'): self.assertRegex(rule(c),'align-items:(stretch|flex-start)',c)
  for c in ('.week-item','.si-item','.hc-menu-item'): self.assertIn('justify-content:start',rule(c),c)

@unittest.skipUnless(_shutil.which('node'),'node is not installed')
class AgentsPortalPageTests(unittest.TestCase):
 def test_the_pages(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'agents_portal_test.js')],capture_output=True,text=True,timeout=120,env=dict(os.environ,TZ='UTC')); self.assertEqual(r.returncode,0,r.stdout+r.stderr); self.assertIn('agents, the portal side: ok',r.stdout)
