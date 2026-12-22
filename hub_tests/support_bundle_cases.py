"""Support bundles (hub 1.182.0; P2 SUPPORT of the ranked proposals; hubstore/support_bundle.py, docs/support-bundles.md).
A fixture holding keys, prompts, file contents and private paths exports none of them by default; sections can be removed before export;
the hub sends nothing."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import flight_recorder as fr
from hubweb import operations
__all__=['SupportBundleTests']

KEY='ghp_'+'Zz9Yy8Xx7Ww6Vv5Uu4Tt3Ss2Rr1Qq0Pp9Oo8'


class SupportBundleTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.name='Payroll service '+self.t; self.p=store.create_project(self.name)['id']
  self.host='secret-host-'+self.t
  k=store.tokens_create('Laptop '+self.t)['id']
  with store.connect() as c:
   c.execute('UPDATE tokens SET info=?,last_seen=? WHERE id=?',(json.dumps(dict(hostname=self.host,client='aihub-1.87.0',agents='claude,codex')),time.time(),k))
  self.prompt='Write the salary export for the finance team '+self.t
  self.file='def pay_everyone(): return SALARIES_'+self.t
  self.path='/home/erek/private/notes-'+self.t+'.txt'
  self.task=store.board_add('web','Fix the salary export '+self.t,detail=self.prompt+'\n'+self.file,project_id=self.p,kind='task')['id']
  with store.connect() as c:
   c.execute('BEGIN IMMEDIATE')
   fr._fr_insert(c,dict(prompt=self.prompt,file=self.file,token=KEY,path=self.path,mail='erek@example.com'),source='board',kind='board',op='board_dispatch',
                 outcome='sent to '+self.host,project=self.p,task=self.task,agent='claude',model='sonnet',computer=self.host,key=k,key_label='Laptop '+self.t)

 def _bad(self,text):
  return [x for x in (KEY,self.prompt,self.file,'/home/erek',self.host,self.name,self.p,'erek@example.com') if x in text]

 def test_default_export_holds_no_keys_prompts_files_or_private_paths(self):
  pv=store.support_bundle_preview(task_id=self.task,hours=2)
  ids={s['id']:s for s in pv['sections']}
  self.assertFalse(ids['flight_bodies']['default']); self.assertFalse(ids['work_text']['default']); self.assertFalse(ids['deploy_log']['default'])
  self.assertTrue(ids['flight']['default']); self.assertNotIn('flight_bodies',pv['default'])
  e=store.support_bundle_export(pv['id'])
  self.assertEqual(self._bad(e['text']),[])
  doc=json.loads(e['text'])
  self.assertEqual(doc['format'],'aihub-support-bundle')
  self.assertTrue(doc['sections']['flight']); self.assertEqual(doc['sections']['flight'][0]['op'],'board_dispatch')
  self.assertIn('computer',doc['sections']['flight'][0]['computer'])   # a placeholder, not the hostname
  self.assertTrue(any(w['client']=='aihub-1.87.0' for w in doc['sections']['workers']))
  self.assertIn('work_log',doc['sections']); self.assertIn('flight_bodies',doc['left_out'])

 def test_sections_can_be_removed_and_opted_in_ones_stay_redacted(self):
  pv=store.support_bundle_preview(project_id=self.p,task_id=self.task,hours=2)
  only=json.loads(store.support_bundle_export(pv['id'],sections=['hub'])['text'])
  self.assertEqual(list(only['sections']),['hub'])
  full=store.support_bundle_export(pv['id'],sections=['flight_bodies','work_text'])['text']
  self.assertIn(self.prompt,full)   # turned on by hand: prompts may show
  for x in (KEY,'/home/erek',self.host,'erek@example.com'): self.assertNotIn(x,full)
  self.assertEqual(store.support_bundles()['bundles'][0]['exported'],2)
  with self.assertRaises(ValueError): store.support_bundle_export(pv['id'],sections=['everything'])

 def test_the_hub_sends_nothing(self):
  with store.connect() as c: before=[c.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ('handoffs','tasks')]
  pv=store.support_bundle_preview(task_id=self.task,hours=2); store.support_bundle_export(pv['id'])
  with store.connect() as c: self.assertEqual([c.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ('handoffs','tasks')],before)

 def test_bad_input_and_wiring(self):
  with self.assertRaises(ValueError): store.support_bundle_preview(hours=0)
  with self.assertRaises(ValueError): store.support_bundle_preview(task_id='nope-'+self.t)
  with self.assertRaises(ValueError): store.support_bundle_export('sb_missing')
  for n in ('support_bundle_preview','support_bundle_export','support_bundles'): self.assertIn(n,operations.ADMIN)
  self.assertIn('support_bundles',operations.UNAUDITED); self.assertNotIn('support_bundle_export',operations.UNAUDITED)
