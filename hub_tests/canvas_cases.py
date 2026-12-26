"""Canvas (hub 1.294.0, docs/canvas.md): the page's scripts, the way they reach the page, and the whole of it against a real local hub."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json as _json, re as _re, shutil as _shutil, subprocess as _subprocess
import store
from hub_tests.admins_cases import AdminBase
__all__=['CanvasPageTests','CanvasScriptTests','CanvasLiveTests']
_read=lambda p:(ROOT/p).read_text(encoding='utf-8')
FILES=('core','view','edit')

class CanvasPageTests(unittest.TestCase):
 def test_the_page_loads_the_scripts_in_order(self):
  import server
  index=_read('static/index.html'); names=[f'js/canvas-{n}.js' for n in FILES]
  at=[index.index('static/'+n) for n in ('js/file-editor.js','js/home.js',*names,'app.js')]; self.assertEqual(at,sorted(at))
  files=server._core_js_files(index); self.assertTrue(set(names)<=set(files))
 def test_nothing_from_a_file_becomes_markup_or_code(self):
  for n in FILES:
   src=_read(f'static/js/canvas-{n}.js')
   for bad in ('innerHTML','outerHTML','insertAdjacentHTML','document.write','eval(','new Function',"setAttribute('style'",'iframe','createObjectURL','\\u'): self.assertNotIn(bad,src,n)
   for name in _re.findall(r'^(?:async )?(?:function|const|let|var) ([\w$]+)',src,_re.M): self.assertRegex(name,r'^(cv|CV_)',n)   # one scope for every script of the page
 def test_every_class_it_draws_has_a_look(self):
  css=_read('static/style.css'); css=css[css.index('/* Canvas (hub 1.294.0'):]; src=''.join(_read(f'static/js/canvas-{n}.js') for n in FILES[1:])
  for c in ('cv-world','cv-card','cv-group','cv-label-group','cv-in','cv-peek','cv-line','cv-hit','cv-frame','cv-grip','cv-dot','cv-guide','cv-marquee','cv-write','cv-tools','cv-strip','cv-news','cv-list','cv-home','cv-dialog','cv-chooser','cv-make-row'):
   self.assertIn('.'+c,css); self.assertIn(c,src)
 def test_ways_in(self):
  self.assertIn("e==='canvas'?'canvas'",_read('static/js/file-views.js')); self.assertIn('cvShow(box,file,text)',_read('static/js/file-views.js'))
  self.assertIn('cvIs(file.path)',_read('static/js/file-editor.js')); self.assertIn("{key:'canvas',group:'share'",_read('static/js/project-tools.js')); self.assertIn("'home-canvas'(){return cvHomePanel()}",_read('static/js/home.js'))
  from hubstore import widgets
  row,=[r for r in widgets.WG_HOME['projects'] if r[0]=='home-canvas']; self.assertFalse(row[3])   # it waits in the picker: Home starts as it did
 def test_the_rules_an_agent_gets_are_those_of_the_guide(self):
  guide=_read('docs/canvas.md')
  for word in ('fromNode','toNode','fromSide','toEnd','width','height','JSON Canvas 1.0','one line'): self.assertIn(word,guide)

@unittest.skipUnless(_shutil.which('node'),'needs node')
class CanvasScriptTests(unittest.TestCase):
 def node(self,name):
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/name)],capture_output=True,text=True,timeout=300); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); return r.stdout
 def test_the_file_merging_and_tidying(self): self.assertIn('canvas core: ok',self.node('canvas_core_test.js'))
 def test_as_a_person_uses_it(self): self.assertIn('canvas on a page: ok',self.node('canvas_test.js'))

@unittest.skipUnless(_shutil.which('node'),'needs node')
class CanvasLiveTests(AdminBase):
 """The page's scripts and a real hub: a map of a project, two people at once, a lost answer, a card that becomes a task."""
 def test_against_a_real_hub(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app); p=store.create_project('Canvas '+self.t)['id']; save(p,{'README.md':'# Clocks\n\nHow long it takes to read a clock.\n','src/a.py':'x=1\n','src/b.py':'y=2\n'})
  w=store.board_task_add('Measure it','',p)['id']; self.addCleanup(self._gone,p)
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/'canvas_live.js'),url,_json.dumps(dict(project=p,task=w))],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn('canvas live: ok',r.stdout)
  got=store.file_history(p,'Plan.canvas')['versions']; self.assertEqual(got[-1]['summary'],'Add Plan.canvas'); self.assertTrue(got[-1]['session'].startswith('portal-canvas-'))
  text=store.read_file(p,'Plan.canvas',revision=got[1]['revision'])['text']; doc=_json.loads(text)
  self.assertEqual(text.count('\n\t\t{'),len(doc['nodes'])+len(doc['edges']))   # one card or arrow on a line
 def _gone(self,p):
  for t in [x for col in store.board_list(project_id=p)['columns'].values() for x in col]+store.board_list(project_id=p)['items']:
   if t['status'] not in ('done','cancelled'): store.board_task_set(t['id'],status='cancelled')
