"""Setup packages (hub 1.180.0; P2 PORTABLE of the ranked proposals; hubstore/setup_package.py, docs/setup-packages.md).
A package carries files, template, decisions and policy without credentials, machine ids or history; a clean import makes the project,
a tampered package is refused, and undo takes the import back."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, json
import store
from hubweb import operations
__all__=['SetupPackageTests']


class SetupPackageTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Portable project '+self.t)['id']
  save(self.p,{'app.py':'print("one")\n','README.md':'# App\n'},'start')
  save(self.p,{'app.py':'print("two")\n','secrets.yaml':'db: abc\n','certs/client.p12':'binary-ish',
               'config.py':'TOKEN = "ghp_'+'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"\n'},'more')
  store.decision_add(self.p,'Keep the public API stable',[dict(kind='revision',ref='1'),dict(kind='file',ref='app.py')],owner='Erek')
  store.control_set(self.p,dict(actions=dict(hand_out=True,merge=False,deploy=False),stop=dict(failures_in_row=3)))

 def _export(self,**kw):
  return store.setup_package_export(self.p,**kw)

 def test_export_leaves_out_credentials_ids_and_history(self):
  e=self._export()
  doc=json.loads(e['text'])
  self.assertEqual(sorted(doc['files']),['README.md','app.py'])
  self.assertEqual(base64.b64decode(doc['files']['app.py']).decode(),'print("two")\n')   # the latest revision only
  out={x['path'] for x in e['left_out']}
  self.assertTrue({'secrets.yaml','certs/client.p12','config.py'}<=out)
  self.assertNotIn('print("one")',e['text']); self.assertNotIn('abc',json.dumps(doc['files']))
  self.assertEqual(len(doc['decisions']),1)
  self.assertEqual([x['kind'] for x in doc['decisions'][0]['evidence']],['file'])   # this hub's revision numbers stay here
  self.assertTrue(doc['policy']['actions']['hand_out'])
  self.assertIsNone(doc['profile']); self.assertNotIn('revision',set(doc))
  with store.connect() as c: ids=[r['id'] for r in c.execute('SELECT id FROM tokens')]
  self.assertFalse([i for i in ids if len(i)>=8 and i in e['text']])

 def test_preview_changes_nothing_and_import_makes_the_project(self):
  e=self._export()
  before=len(store.list_projects()['projects']) if isinstance(store.list_projects(),dict) else len(store.list_projects())
  pv=store.setup_package_preview(e['text'],name='Copied '+self.t)
  after=len(store.list_projects()['projects']) if isinstance(store.list_projects(),dict) else len(store.list_projects())
  self.assertEqual(before,after)
  self.assertEqual((pv['files'],pv['decisions'],pv['name']),(2,1,'Copied '+self.t))
  self.assertIn('computers',pv); self.assertIn('needs',pv)
  with self.assertRaises(ValueError): store.setup_package_import(e['text'],'0'*64,name='Copied '+self.t)
  got=store.setup_package_import(e['text'],pv['sha256'],name='Copied '+self.t)
  q=got['project']
  self.assertEqual(store.read_file(q,'app.py')['text'],'print("two")\n')
  ds=store.decisions_list(q)['decisions']; self.assertEqual([d['text'] for d in ds],['Keep the public API stable'])
  self.assertTrue(store.control_get(q)['policy']['actions']['hand_out'])
  self.assertEqual(store.setup_package_imports()['imports'][0]['project'],q)
  again=store.setup_package_preview(e['text'],name='Copied '+self.t)
  self.assertEqual(again['name'],'Copied '+self.t+' (2)')   # names are never taken over

 def test_tampered_or_credential_packages_are_refused(self):
  e=self._export(); doc=json.loads(e['text'])
  doc['files']['app.py']=base64.b64encode(b'print("evil")\n').decode()
  with self.assertRaises(ValueError): store.setup_package_preview(json.dumps(doc))
  doc=json.loads(e['text']); doc['files']['deploy/id_rsa']=base64.b64encode(b'X=1').decode()
  from hubstore import setup_package as sp
  doc['sha256']=sp._sha({k:v for k,v in doc.items() if k!='sha256'})
  with self.assertRaises(ValueError) as cm: store.setup_package_preview(json.dumps(doc))
  self.assertIn('credentials',str(cm.exception))
  with self.assertRaises(ValueError): store.setup_package_preview('{"format":"something else"}')

 def test_undo_deletes_and_asks_again_when_the_project_changed(self):
  e=self._export(); pv=store.setup_package_preview(e['text'],name='Undo me '+self.t)
  a=store.setup_package_import(e['text'],pv['sha256'],name='Undo me '+self.t)
  save(a['project'],{'later.py':'x = 1\n'},'later work')
  with self.assertRaises(ValueError): store.setup_package_undo(a['id'])
  r=store.setup_package_undo(a['id'],confirm=a['project'])
  self.assertTrue(r['undone'])
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM projects WHERE id=?',(a['project'],)).fetchone())
  with self.assertRaises(ValueError): store.setup_package_undo(a['id'],confirm=a['project'])   # already taken back
  b=store.setup_package_import(e['text'],store.setup_package_preview(e['text'],name='Undo clean '+self.t)['sha256'],name='Undo clean '+self.t)
  self.assertTrue(store.setup_package_undo(b['id'])['undone'])   # unchanged: no confirm needed

 def test_a_rule_that_names_a_device_never_puts_its_id_in_a_profile_or_a_package(self):
  """Hub 1.213.1: a project's allowed computers may be device ids (ModelPoolTests leaves such rules behind). The profile wrote them as they
  were, so a package with the profile was refused by its own guard, now and then, depending on which class ran first."""
  from hubstore.profiles import profile_export
  k=store.tokens_create('Rule box '+self.t)['id']; other=store.create_project('Routed '+self.t)['id']
  store.setup_route_rules_set(other,data='no_cloud',computers=[k])
  got=profile_export()
  self.assertNotIn(k,got['text']); self.assertTrue(any('left out of the allowed computers' in w for w in got['warnings']),got['warnings'])
  e=self._export(include_profile=True)
  self.assertTrue(e['profile']); self.assertNotIn(k,e['text'])

 def test_profile_goes_in_only_when_asked_and_is_previewed(self):
  e=self._export(include_profile=True); doc=json.loads(e['text'])
  self.assertTrue(e['profile']); self.assertIn('aihub-profile',doc['profile'])
  pv=store.setup_package_preview(e['text'])
  self.assertIn('profile',pv); self.assertNotIn('error',pv['profile'])
  self.assertIn('template',pv); self.assertNotIn('error',pv['template'])

 def test_wiring(self):
  for n in ('setup_package_export','setup_package_preview','setup_package_import','setup_package_imports','setup_package_undo'):
   self.assertIn(n,operations.ADMIN); self.assertNotIn(n,operations.OPS)
  self.assertIn('setup_package_preview',operations.UNAUDITED); self.assertNotIn('setup_package_import',operations.UNAUDITED)
  from hubweb.portal_login import STEPUP
  self.assertIn('setup_package_import',STEPUP); self.assertIn('setup_package_undo',STEPUP)
