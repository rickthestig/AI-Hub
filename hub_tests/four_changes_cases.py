"""Four design changes (hub 1.269.0): a short What's new card, Thinking as a panel of its own, the Tools menu of a project in groups, and the words over what waits
for a yes and under "When an agent goes in circles". The pages: portal_tests/four_changes_test.js, whats_new_test.js, look_five_test.js, project_tools_test.js, circles_test.js."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import re, shutil as _shutil, subprocess, unittest
from pathlib import Path
from hubstore import approvals, board, board_live, evals, release_notes
__all__=['FourChangesPageTests','FourChangesWordsTests','FourChangesStyleTests']
ROOT=Path(__file__).resolve().parents[1]
def _read(name): return (ROOT/name).read_text('utf-8')

@unittest.skipUnless(_shutil.which('node'),'node is not installed')
class FourChangesPageTests(unittest.TestCase):
 # what each kind of approval is called over the list: a new kind needs a word there too
 SAID=dict(deploy='deploys',removal='removals',signin='computers that ask to sign in',update='hub updates',skill='skill versions',memory='hub-wide memories',git='Git pushes and pull requests',tracker='work from an issue',
  tools='tools',change='proposed changes',clash='clashes',folder='folders',peer="another hub's changes",lesson='lessons',plan='plans')
 def test_the_pages(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'four_changes_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout+r.stderr); self.assertIn('four changes: ok',r.stdout)
  about=re.search('^WAITS (.*)$',r.stdout,re.M)[1]; self.assertEqual(set(self.SAID),set(approvals.KINDS))
  for kind,word in self.SAID.items(): self.assertIn(word,about,kind)
 def test_the_names_of_what_is_new_in_the_releases_there_are(self):
  """Every line the card can show, from the real notes: a short name without marks or a full stop."""
  lines=[l for p in sorted(release_notes._rel_files().values()) for l in release_notes._rel_lines(p.read_text('utf-8'))[:4]]; self.assertGreater(len(lines),60)
  code="const {page}=require(process.argv[1]);const p=page();p.env.whatsNewNoStart=true;p.load('js/whats-new.js');p.env.L=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(p.run('L.map(whatsNewName)')))"
  import json
  r=subprocess.run(['node','-e',code,str(ROOT/'portal_tests'/'smalls_env.js')],input=json.dumps(lines),capture_output=True,text=True,timeout=60); self.assertEqual(r.returncode,0,r.stderr); names=json.loads(r.stdout)
  for line,name in zip(lines,names): self.assertTrue(name and len(name)<=55 and '**' not in name and name[-1] not in '.,:;',(line,name))

class FourChangesWordsTests(unittest.TestCase):
 def test_thinking_is_said_to_be_where_it_is(self):
  wrong=re.compile(r'Setup and routing,\W*Thinking|Thinking\W* (?:in|under)\s+(?:Settings, General, )?Setup and routing|hard agents think[^.\n]{0,60}Setup and routing(?! ?\))',re.I); off={'history.md','work-items.md','plan-archive.md','in-progress.md','known-limits.md','open-items.md'}
  files=[*(ROOT/'hubstore').glob('*.py'),*(ROOT/'hubweb').glob('*.py'),*(ROOT/'static').rglob('*.js'),*(ROOT/'static').rglob('*.html'),*(p for p in (ROOT/'docs').glob('*.md') if p.name not in off)]
  self.assertEqual({str(p.relative_to(ROOT)):m[0] for p in files if (m:=wrong.search(p.read_text('utf-8')))},{})
  for name in ('docs/how-hard-agents-think.md','docs/evaluations.md','docs/setup-discovery.md','static/js/glossary-terms.js','hubstore/evals.py','hubstore/thinking.py'): self.assertRegex(_read(name),r'Settings, General, (?:\*\*)?Thinking',name)
  page=_read('static/js/settings-page.js'); self.assertLess(page.index('setupDiscoveryBuild();'),page.index('thinkBuild();')); self.assertLess(page.index('thinkBuild();'),page.index('profilesBuild();'))   # right after Setup and routing
  self.assertNotRegex(_read('static/js/setup-discovery.js'),r'(?i)thinking|think[A-Z]')
 def test_what_the_choice_about_circles_says_is_true(self):
  about=re.search(r"const CIRCLE_ABOUT=\{(.*?)\};",_read('static/js/circles.js'),re.S)[1]; self.assertEqual(re.findall(r'(\w+):\'',about),list(board.CHOICES['circles'])); self.assertIn(f'no answer for {board_live.PAUSE_HOURS} hours',about)
  guide=_read('docs/going-in-circles.md'); self.assertIn(f"**When you don't answer for {board_live.PAUSE_HOURS} hours** the run is stopped",guide); self.assertIn('no file changed in between',guide)

class FourChangesStyleTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls): cls.css=re.sub(r'/\*.*?\*/','',_read('static/style.css'),flags=re.S)
 def rule(self,selector,within=None):
  css=self.css if within is None else ''.join(m[1] for m in re.finditer(re.escape('@media '+within)+r'\{((?:[^{}]*\{[^{}]*\})*)\s*\}',self.css))
  got=re.findall(r'(?:^|[}\n])\s*'+re.escape(selector)+r'\{([^}]*)\}',css); self.assertEqual(len(got),1,selector); return dict(x.split(':',1) for x in got[0].split(';') if x)
 def test_the_card_stands_in_the_notification_pane(self):
  card=self.rule('.whats-new'); self.assertEqual((card['display'],card['padding']),('grid','var(--s3)')); self.assertEqual(self.rule('.whats-new-text')['min-width'],'0')   # 1.285.0
  names=self.rule('.whats-new-names'); self.assertEqual((names['font-size'],names['line-height'],names['overflow-wrap']),('var(--fs-sm)','1.5','anywhere')); self.assertNotIn('overflow',card); self.assertNotIn('.whats-new-list',self.css)
 def test_the_tools_menu_stays_inside_the_window(self):
  got=self.rule('.pt-menu','(min-width:601px)'); self.assertEqual((got['max-height'],got['overflow']),('var(--pt-room,70vh)','auto'))
  two=self.rule('.pt-menu.pt-two','(min-width:861px)'); self.assertEqual((two['grid-template-columns'],two['width']),('repeat(2,minmax(0,1fr))','min(720px,100vw - 300px)'))
  phone=self.rule('.hc-menu','(max-width:600px)'); self.assertEqual((phone['position'],phone['max-height'],phone['overflow']),('fixed','70vh','auto'))
 def test_thinking_keeps_its_rows_and_its_width(self): self.assertEqual(self.rule('#settings-thinking,#thinking-rules')['min-width'],'0'); self.assertNotIn('#setup-discovery-thinking',self.css)
