"""The tablet layout and the task panel (hub 1.213.0: static/js/rail.js, static/js/task-panel.js, the end of static/style.css) and the
layout check's advisory tablet pass (portal_tests/layout_check.py)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

import shutil as _shutil
def _read(name): return (ROOT/name).read_text(encoding='utf-8')
def _layout_check():
 spec=importlib.util.spec_from_file_location('layout_check_tablet',ROOT/'portal_tests'/'layout_check.py'); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
 return m
class _FakePage:
 """A stand-in for a Playwright page: it records what the pass does, answers the probe with given problems, and can fail at a step."""
 def __init__(self,log,found=(),fail_on=None,sidebar=60): self.log=log; self.found=list(found); self.fail_on=fail_on; self.sidebar=sidebar; self.closed=False
 def set_default_timeout(self,ms): self.log.append(('timeout',ms))
 def on(self,name,fn): self.log.append(('on',name))
 def goto(self,url): self.log.append(('goto',url))
 def wait_for_load_state(self,state): pass
 def wait_for_timeout(self,ms): pass
 def query_selector(self,sel): return True
 def click(self,sel,**kw):
  self.log.append(('click',sel))
  if self.fail_on and self.fail_on in sel: raise TimeoutError('Timeout 10000ms exceeded.\nwaiting for '+sel)
 def screenshot(self,path,full_page=False): self.log.append(('shot',Path(path).name))
 def evaluate(self,script,arg=None): return list(self.found) if arg is not None else self.sidebar
 def close(self): self.closed=True
class _FakeBrowser:
 def __init__(self,**kw): self.kw=kw; self.pages=[]; self.log=[]
 def new_page(self,**opts): self.log.append(('page',opts['viewport']['width'],opts['color_scheme'])); p=_FakePage(self.log,**self.kw); self.pages.append(p); return p
class TabletLayoutTests(unittest.TestCase):
 @unittest.skipUnless(_shutil.which('node'),'node is not installed')
 def test_task_panel_footer_menu_and_rail(self):
  """portal_tests/tablet_layout_test.js: a task opens beside the board or as a pop-up by width, swaps, closes and returns focus; the footer
  keeps every action; the rail keeps its words and its pin. The two older board tests still pass with the new scripts in the tree."""
  import subprocess
  test=ROOT/'portal_tests'/'tablet_layout_test.js'
  if not test.exists(): self.skipTest('portal_tests/tablet_layout_test.js is not in this copy')
  for name in ('tablet_layout_test.js','board_open_test.js','board_views_test.js','private_names_test.js'):
   if not (ROOT/'portal_tests'/name).exists(): continue
   with self.subTest(test=name):
    r=subprocess.run(['node',str(ROOT/'portal_tests'/name)],capture_output=True,text=True,timeout=120)
    self.assertEqual(r.returncode,0,r.stdout+r.stderr)
 def test_scripts_and_styles_are_in_place(self):
  index=_read('static/index.html')
  at=lambda name: index.index(f'<script src="static/js/{name}" defer></script>')
  self.assertLess(at('board.js'),at('board-views.js')); self.assertLess(at('board-views.js'),at('task-panel.js'))
  self.assertLess(at('task-panel.js'),at('access-keys.js'))   # its close listener must come first: a panel that only changes shape is not a close
  self.assertLess(at('nav-simple.js'),at('rail.js')); self.assertLess(at('rail.js'),at('route.js'))
  board=_read('static/js/board.js')
  self.assertIn("function boardShow(d){if(typeof tpShow==='function')tpShow(d);else openDialog(d)}",board)
  self.assertEqual(board.count('boardShow(d)'),3)   # its definition, the task and the tools list
  self.assertIn('boardShow:openDialog)(d)',_read('static/js/board-views.js'))
  panel=_read('static/js/task-panel.js')
  for part in ("d.setAttribute('role','complementary')","d.show();","aria-haspopup','menu'","'Close task details'","e.stopImmediatePropagation()"):
   self.assertIn(part,panel)
  self.assertNotIn('.innerHTML',panel); self.assertNotIn('.innerHTML',_read('static/js/rail.js'))
  self.assertIn("'aihub-sidebar'",_read('static/js/prefs-sync.js')); self.assertIn("get('aihub-sidebar')==='full'",_read('static/js/theme-boot.js'))
  self.assertEqual(_read('static/ui/command-palette.js').count("dialog[open]:not(.tp-docked)"),2)   # Jump to still opens beside the panel
  css=_read('static/style.css'); block=css[css.index('/* ---- Tablet layout and the task panel (hub 1.213.0) ---- */'):]
  for part in ('@media (min-width:761px) and (max-width:1100px){',':root:not([data-sidebar=full]) aside#sidebar{width:60px',':root:not([data-sidebar=full]) main{margin-left:60px}',
               'body.tp-open main{margin-right:var(--tp-w)}','body.tp-open main>.toasts{right:calc(var(--tp-w) + 20px)}','.tp-more-menu[hidden]{display:none}'):
   self.assertIn(part,block)
  self.assertNotIn('style=',block)
 def test_layout_check_tablet_pass_is_advisory(self):
  """The 900 px pass returns notes and never raises; main() prints them with the prefix and the exit status follows the real problems alone."""
  import contextlib, io, types
  lc=_layout_check()
  self.assertEqual(lc.TABLET_WIDTH,900); self.assertEqual(lc.WIDTHS,(2560,1400,390))   # the widths that can fail are as they were
  with tempfile.TemporaryDirectory() as td:
   out=Path(td)
   # A clean run: both schemes, the main views, the Settings page from the rail's menu and one project; no tab sweep.
   b=_FakeBrowser(); notes,views=lc.tablet_pass(b,'http://127.0.0.1:1/',out)
   self.assertEqual((notes,views),([],18)); self.assertEqual([x for x in b.log if x[0]=='page'],[('page',900,'dark'),('page',900,'light')])
   self.assertTrue(all(p.closed for p in b.pages)); self.assertIn(('timeout',10000),b.log)
   shots=[x[1] for x in b.log if x[0]=='shot']; self.assertEqual(len(shots),18); self.assertIn('900-dark-board.png',shots); self.assertIn('900-light-settings.png',shots)
   self.assertFalse([x for x in b.log if x[0]=='click' and ('-tabs-' in x[1] or 'popup' in x[1])])
   # Problems are notes, with where they were seen; a sidebar that is not a rail is one too.
   b=_FakeBrowser(found=['page scrolls sideways (960px wide in a 900px window)'],sidebar=212); notes,views=lc.tablet_pass(b,'u',out)
   self.assertEqual(views,18); self.assertEqual(len(notes),18+2)
   self.assertIn('900px dark home: page scrolls sideways (960px wide in a 900px window)',notes); self.assertIn('900px light: the sidebar is 212px wide, not a rail of icons',notes)
   # A step that fails ends that scheme's pass with a note, closes its page and goes on to the next scheme.
   b=_FakeBrowser(fail_on='#settings-all'); notes,views=lc.tablet_pass(b,'u',out)
   self.assertEqual(views,14); self.assertEqual(len(notes),2); self.assertTrue(all(p.closed for p in b.pages))
   self.assertTrue(notes[0].startswith('900px dark: this pass stopped early (TimeoutError: Timeout 10000ms exceeded.'),notes[0])
   class Broken:
    def new_page(self,**kw): raise RuntimeError('browser has gone')
   self.assertEqual(lc.tablet_pass(Broken(),'u',out),(['900px dark: this pass stopped early (RuntimeError: browser has gone)','900px light: this pass stopped early (RuntimeError: browser has gone)'],0))
   # The lines main() prints.
   self.assertEqual(lc.advisory_lines([],0),['advisory (tablet): the 900 px pass did not run.'])
   self.assertEqual(lc.advisory_lines([],18),['advisory (tablet): 900 px, 18 views, nothing to report. This pass never fails the check.'])
   lines=lc.advisory_lines(['900px dark board: x overlaps y'],18)
   self.assertEqual(lines,['advisory (tablet): 900 px, 1 note(s) in 18 views. They do not fail the check.','advisory (tablet): 900px dark board: x overlaps y'])
   self.assertTrue(all(l.startswith(lc.ADVISORY) for l in lines))
   # main(): the exit status is the real check's; the notes come first, so the result is the last thing printed.
   def main_with(problems,notes,views,crash=False):
    def side_by_side(o,given):   # hub 1.303.0: what the parts saw, put together
     return dict(problems=problems,arranged=[],tablet=dict(notes=notes,views=views),views=120,crashed='part base ended with 1'+chr(10)+'RuntimeError: boom' if crash else '',none=False)
    fake={'playwright':types.ModuleType('playwright'),'uvicorn':types.ModuleType('uvicorn')}
    so,se=io.StringIO(),io.StringIO()
    with unittest.mock.patch.object(lc,'side_by_side',side_by_side),unittest.mock.patch.dict(sys.modules,fake),unittest.mock.patch.object(sys,'argv',['layout_check.py','--out',str(out)]),contextlib.redirect_stdout(so),contextlib.redirect_stderr(se):
     code=lc.main()
    return code,so.getvalue().splitlines(),se.getvalue()
   many=[f'900px dark view{i}: something' for i in range(40)]
   code,lines,_=main_with([],many,18)
   self.assertEqual(code,0); self.assertTrue(lines[-1].startswith('Portal layout check passed: 120 views, no problems.'),lines[-1])
   self.assertEqual(len(lines),18); self.assertTrue(all(l.startswith('advisory (tablet): ') for l in lines[:-1])); self.assertIn('and 25 more in',lines[-2])
   self.assertEqual(len((out/'tablet-advisory.txt').read_text().splitlines()),41)
   self.assertEqual((out/'problems.txt').read_text().splitlines(),[lines[-1]])   # the advisory notes are not in the problems file
   code,lines,err=main_with(['1400px dark board: a overlaps b'],[],18)
   self.assertEqual(code,1); self.assertEqual(lines[0],'advisory (tablet): 900 px, 18 views, nothing to report. This pass never fails the check.')
   self.assertTrue(lines[1].startswith('Portal layout check FAILED: 1 problem(s) in 120 views.')); self.assertEqual(lines[2],'  1400px dark board: a overlaps b')
   self.assertIn('FAILED: 1 problem(s)',err); self.assertNotIn('advisory',err)
   code,lines,_=main_with([],[],0)
   self.assertEqual(code,0); self.assertEqual(lines[0],'advisory (tablet): the 900 px pass did not run.')
   code,lines,err=main_with([],['900px dark: x'],18,crash=True)
   self.assertEqual(code,1); self.assertEqual(lines[-1],'Portal layout check CRASHED'); self.assertIn('CRASHED',err); self.assertIn('RuntimeError: boom',err)   # a part that must finish did not
  # In passes(): after the passes that can fail, guarded, and never added to problems.
  src=_read('portal_tests/layout_check.py'); body=src[src.index('def tablet_pass('):src.index('def advisory_lines(')]
  self.assertNotIn('problems',body.replace('the problems that fail','')); self.assertNotIn('checked[0]',body)
  self.assertIn("('home', lambda: home_pass(b, u, o, p)), ('tablet', tablet_too)",src); self.assertIn("try: tablet['notes'], tablet['views'] = tablet_pass(b, u, o)",src)
