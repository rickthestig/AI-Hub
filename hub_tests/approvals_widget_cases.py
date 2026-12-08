"""Approvals on the Projects front page (hub 1.82.0, static/js/approvals-widget.js): a panel above Agents now that counts what waits for a yes
by kind and shows the oldest four with Settings, Approvals' own buttons (approvals.js approvalsRow), so a yes there asks the same question,
needs the same fresh sign-in and passes the same role checks on the hub (hub_tests/approvals_cases.py checks those). Pressing an item's name
opens Settings, Approvals at that item. portal_tests/approvals_widget_test.js runs both scripts under node against a stand-in page."""
import re, shutil, subprocess, unittest
from pathlib import Path
__all__=['ApprovalsWidgetTests']
ROOT=Path(__file__).resolve().parents[1]
def read(name): return (ROOT/name).read_text(encoding='utf-8')
class ApprovalsWidgetTests(unittest.TestCase):
 def test_the_page_loads_it_after_approvals_and_before_settings(self):
  text=read('static/index.html')   # /classic is made from it, so both looks get it
  self.assertEqual(text.count('<script src="static/js/approvals-widget.js" defer></script>'),1)
  order=[text.index('static/js/'+s) for s in ('approvals.js','approvals-widget.js','settings-page.js')]+[text.index('static/app.js')]
  self.assertEqual(order,sorted(order))
 def test_it_keeps_to_its_own_names_and_the_inbox_role_check(self):
  src=read('static/js/approvals-widget.js')
  for kind,name in re.findall(r'^(?:async\s+)?(const|let|var|class|function)\s+([A-Za-z_$][\w$]*)',src,re.M):
   self.assertTrue(name.startswith(('approvalsWidget','APPROVALS_WIDGET')),name)
  self.assertIn("portalMay('approvals_inbox',w)",src)
  self.assertLess(src.index("portalMay('approvals_inbox',w)"),src.index("api('approvals_inbox')"))   # asks only after the role check
  self.assertIn('approvalsRow(item)',src)   # Settings, Approvals' own buttons, never a second way to approve
  self.assertNotIn('approval_approve',src); self.assertNotIn('approval_decline',src)
  self.assertIn("'panel approvals-widget'",src)   # a .panel, so the see-through setting (1.77.0) applies
 def test_approvals_paints_it_and_opens_one_item(self):
  src=read('static/js/approvals.js')
  self.assertIn('row.dataset.approvalId=item.id',src)
  load=src[src.index('async function approvalsLoad'):]; load=load[:load.index('\n}\n')]
  self.assertIn('approvalsWidgetPaint(inbox)',load); self.assertIn('approvalsWidgetLoad()',load)
  self.assertIn('approvalsFocusShow(list)',src[src.index('function approvalsWaiting'):])
 def test_the_styles_are_there(self):
  css=read('static/style.css')
  for part in ('.approvals-widget{','.approvals-widget-row{','.approvals-widget-open{','.approval-flash{'): self.assertIn(part,css)
 def test_the_panel_works_in_node(self):
  node=shutil.which('node')
  if not node: self.skipTest('node is not installed')
  r=subprocess.run([node,str(ROOT/'portal_tests'/'approvals_widget_test.js'),str(ROOT/'static'/'js'/'approvals.js'),str(ROOT/'static'/'js'/'approvals-widget.js')],
                   capture_output=True,text=True,timeout=60)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
