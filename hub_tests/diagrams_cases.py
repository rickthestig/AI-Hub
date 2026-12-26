"""Diagrams in Markdown (hub 1.303.0, docs/diagrams.md, static/js/diagram-read.js, diagram-lay.js, diagram-draw.js): the page's scripts, the corpus, a page, and a file an agent saved."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json as _json, re as _re, shutil as _shutil, subprocess as _subprocess
import store
from hub_tests.admins_cases import AdminBase
__all__=['DiagramTests','DiagramLiveTests']
_read=lambda p:(ROOT/p).read_text(encoding='utf-8')
_NAMES=('diagram-read.js','diagram-lay.js','diagram-draw.js')

class DiagramTests(unittest.TestCase):
 def test_the_page_loads_them_and_only_nodes_are_drawn(self):
  import server
  index=_read('static/index.html'); at=[index.index('static/js/'+n) for n in ('markdown.js','canvas-view.js',*_NAMES)]; self.assertEqual(at,sorted(at)); self.assertLess(at[-1],index.index('static/app.js'))
  for name in _NAMES:
   self.assertIn('js/'+name,server._core_js_files(index)); src=_read('static/js/'+name)
   for bad in ('innerHTML','insertAdjacentHTML','eval(','new Function','\\u',"setAttribute('style'",'foreignObject'): self.assertNotIn(bad,src)
   for own in _re.findall(r'^(?:async )?(?:function|const|let|var) ([\w$]+)',src,_re.M): self.assertRegex(own,'^(dg|DG_)')
 def test_agents_and_people_are_told(self):
  from hubweb import help_docs, mcp_tools
  self.assertIn('mermaid',mcp_tools.INSTRUCTIONS); self.assertEqual(help_docs.help_group('docs/diagrams.md'),'guide'); guide=_read('docs/diagrams.md')
  for kind in ('flowchart','sequenceDiagram','stateDiagram-v2','classDiagram','erDiagram','pie','gantt','mindmap','timeline'): self.assertIn(kind,guide)
 @unittest.skipUnless(_shutil.which('node'),'needs node')
 def test_every_diagram_of_the_corpus_is_read_and_laid_out(self):
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/'diagram_read_test.js')],capture_output=True,text=True,timeout=300); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertRegex(r.stdout,r'corpus (4[89]|[5-9]\d)')
 @unittest.skipUnless(_shutil.which('node'),'needs node')
 def test_as_a_person_uses_it(self):
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/'diagram_draw_test.js')],capture_output=True,text=True,timeout=300); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn('diagrams on a page: ok',r.stdout)

@unittest.skipUnless(_shutil.which('node'),'needs node')
class DiagramLiveTests(AdminBase):
 def test_a_file_an_agent_saved_on_a_real_hub(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app); p=store.create_project('Diagrams '+self.t)['id']; save(p,{'docs/plan.md':'# Plan\r\n\r\n```mermaid\r\ngraph TD\r\n A[Plan it] --> B\r\n```\r\n\r\n```mermaid\ngitGraph\n commit\n```\n'})
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/'diagram_draw_test.js'),url,_json.dumps(dict(project=p))],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn('live: ok',r.stdout)
