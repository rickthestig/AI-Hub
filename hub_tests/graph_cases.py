"""The project knowledge graph (hub 1.170.0; GRAPH in the next delivery sequence; hubstore/graph.py, docs/project-graph.md). From a changed
file the trace reaches the package, the projects that use it, the tests that import it, the service built from it, the checks and where it
deploys; every edge names its evidence; two revisions compare; a project the caller may not read never shows, not even as a count."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json
import store
from hubstore import graph as gr
__all__=['GraphTests']

def rev(p): return store.get_project(p,history=False)['revision']
def pyproject(name): return f'[project]\nname = "{name}"\nversion = "1.0.0"\n'
COMPOSE='services:\n  api:\n    build: ./api\n    ports: ["8000:8000"]\n  db:\n    image: postgres:16\n'


class GraphTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.pkg='corelib'+self.t
  self.lib=store.create_project('Graph lib '+self.t)['id']
  save(self.lib,{'pyproject.toml':pyproject(self.pkg),'corelib/__init__.py':'','corelib/maths.py':'def add(a,b): return a+b\n',
                 'tests/test_maths.py':'from corelib.maths import add\n\ndef test_add():\n    assert add(1,2)==3\n',
                 'api/main.py':'from corelib.maths import add\n','compose.yaml':COMPOSE},'start')
  self.user=store.create_project('Graph user '+self.t)['id']
  save(self.user,{'requirements.txt':f'{self.pkg}==1.0.0\n','app.py':'import corelib\n'},'uses lib')
  self.hidden=store.create_project('Graph secret '+self.t)['id']
  save(self.hidden,{'requirements.txt':f'{self.pkg}==1.0.0\n'},'uses lib too')
  self.home=store.tokens_create('Graph home '+self.t)['id']; store.home_set(self.lib,self.home)

 def test_view_names_every_edge_with_its_evidence(self):
  v=store.graph_view(self.lib)
  kinds={n['kind'] for n in v['nodes']}
  self.assertTrue({'project','package','folder','test','file','service','release'}<=kinds,kinds)
  for e in v['edges']:
   self.assertTrue('path' in e['evidence'] and 'revision' in e['evidence'] or 'record' in e['evidence'],e)
  pub=[e for e in v['edges'] if e['kind']=='publishes' and e['source']=='project:'+self.lib][0]
  self.assertEqual((pub['evidence']['path'],pub['evidence']['revision']),('pyproject.toml',rev(self.lib)))
  self.assertTrue(any(e['kind']=='tests' and e['source']=='test:tests/test_maths.py' and e['target']=='file:corelib/maths.py' for e in v['edges']))
  self.assertTrue(any(e['kind']=='built from' and e['source']=='service:api' and e['target']=='folder:api/' for e in v['edges']))
  only=store.graph_view(self.lib,kinds=['service'])
  self.assertEqual({n['kind'] for n in only['nodes']},{'service'})

 def test_trace_from_a_changed_file_reaches_package_users_tests_services_and_releases(self):
  t=store.graph_trace(self.lib,['corelib/maths.py'])
  a=t['affected']
  self.assertIn(f'{self.pkg} (pypi)',a['packages'])
  self.assertIn('tests/test_maths.py',a['tests'])
  self.assertTrue(any('Graph user' in p for p in a['projects']))
  self.assertTrue(any('Graph home' in r for r in a['releases']))
  self.assertTrue(all('evidence' in s for s in t['steps']))
  t=store.graph_trace(self.lib,['api/'])
  self.assertIn('api',t['affected']['services'])
  t=store.graph_trace(self.lib,['compose.yaml'])
  self.assertEqual(set(t['affected']['services']),{'api','db'})

 def test_a_project_the_caller_may_not_read_never_shows(self):
  key=store.tokens_create('Graph limited '+self.t)['id']
  for p in (self.lib,self.user): store.access_grant(p,key)
  store.device_restrict(key)
  t=store.graph_trace(self.lib,['corelib/maths.py'],auth=key)
  text=json.dumps(t)+json.dumps(store.graph_view(self.lib,auth=key))
  self.assertNotIn('Graph secret',text); self.assertNotIn(self.hidden,text)
  self.assertTrue(any('Graph user' in p for p in t['affected']['projects']))
  self.assertIn('Graph secret',json.dumps(store.graph_trace(self.lib,['corelib/maths.py'])))   # the owner sees it
  with self.assertRaises(ValueError): store.graph_view(self.hidden,auth=key)

 def test_two_revisions_compare_and_old_revisions_stay_readable(self):
  r1=rev(self.lib)
  save(self.lib,{'tests/test_more.py':'from corelib.maths import add\n','compose.yaml':COMPOSE+'  worker:\n    build: ./worker\n'},'more')
  d=store.graph_compare(self.lib,r1)
  added={(e['source'],e['kind']) for e in d['added']}
  self.assertIn(('test:tests/test_more.py','tests'),added); self.assertIn(('service:worker','built from'),added)
  self.assertEqual(d['removed'],[]); self.assertGreater(d['same'],0)
  old=store.graph_view(self.lib,revision=r1)
  self.assertNotIn('service:worker',{n['id'] for n in old['nodes']})
  with self.assertRaises(ValueError): store.graph_view(self.lib,revision=r1+50)

 def test_compose_without_yaml_is_read_line_by_line(self):
  with unittest.mock.patch('hubstore.live_checks._yaml',return_value=None):
   self.assertEqual(gr._compose(COMPOSE+'  web:\n    build:\n      context: ./web\n'),{'api':'./api','db':'','web':'./web'})
  self.assertEqual(gr._folder('deploy/compose.yaml','./api'),'deploy/api/')   # a build folder is relative to the compose file
