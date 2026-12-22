"""The Board's yes or no questions (hub 1.226.0; step 2 of 2 for Q-05 and Q-10 of docs/audits/qol-2026-12-21/usability.md): board.js and
board_live.js ask with the portal's own pop-up (static/js/ask.js, askYesNo) where they called the browser's confirm(), and the task panel
(static/js/task-panel.js) closes its More menu before an action that may ask and keeps its shape while a question is open over it.
portal_tests/ask_confirms_board_test.js runs the real scripts under node against a stand-in page with yes and no for each main question."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

import shutil as _shutil, subprocess as _subprocess, re as _re
class AskConfirmsBoardTests(unittest.TestCase):
 @unittest.skipUnless(_shutil.which('node'),'node is not installed')
 def test_the_board_questions_under_node(self):
  """Yes and no for the task's questions, from the panel beside the board, the pop-up and a card; the same task after a redraw; the More
  menu; the Work Log's policy, plan and draft questions (their own tests got a stand-in for askYesNo in place of confirm)."""
  for name in ('ask_confirms_board_test.js','ask_confirms_am_test.js','ask_confirms_nz_test.js','controller_plan_test.js','window_state_test.js','tablet_layout_test.js','board_views_test.js'):
   with self.subTest(test=name):
    r=_subprocess.run(['node',str(ROOT/'portal_tests'/name)],capture_output=True,text=True,timeout=180)
    self.assertEqual(r.returncode,0,(r.stdout+r.stderr)[-6000:])
 def test_no_board_script_calls_the_browsers_box(self):
  js=ROOT/'static'/'js'
  names=sorted(p.name for p in js.glob('board*.js'))+['blockers.js','task-panel.js']
  self.assertIn('board.js',names); self.assertIn('board_live.js',names); self.assertIn('board-views.js',names)
  for name in names:
   with self.subTest(script=name):
    code=(js/name).read_text(encoding='utf-8')
    self.assertIsNone(_re.search(r'(?<![\w$./])confirm\s*\(',code),name+' asks with askYesNo, not the browser\'s confirm()')
  board=(js/'board.js').read_text(encoding='utf-8')
  self.assertGreaterEqual(len(_re.findall(r'await askYesNo\(\{title:',board)),32)   # the 32 converted here, each with a title that names the act
  self.assertNotRegex(board,r'(?<!await )askYesNo\(')   # a question that is not awaited is always "yes"
  self.assertIn("await askYesNo({title:'Take this task over?'",(js/'board_live.js').read_text(encoding='utf-8'))
