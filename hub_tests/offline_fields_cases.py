"""Offline edits settled field by field (hub 1.209.0; UX-23 in docs/orchestration-roadmap.md; hubstore/offline.py).
A title edited offline while another member edits the same title and an unrelated field: the title is a conflict, a field only you changed
is yours_only, and keeping only the conflicting field leaves the hub's unrelated change in place; a field you did not change is refused,
and a refused choice settles nothing."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import time
import store
__all__=['OfflineFieldTests']

def did(): return 'd-'+tag()+tag()

class OfflineFieldTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Fields '+self.t)['id']
  self.task=store.board_task_add('Write the email','Draft it.',project_id=self.p,kind='task')['id']
  self.dev=store.offline_device_add('Laptop',[self.p])['id']
 def test_field_by_field(self):
  pack=store.offline_pack(self.dev); t=next(x for x in pack['projects'][0]['tasks'] if x['id']==self.task)
  time.sleep(0.01)
  store.board_task_set(self.task,title='Email (hub)',priority=1)   # someone edits the same title and an unrelated field
  q=[dict(id=did(),kind='task_edit',project=self.p,task=self.task,base_version=t['version'],
          fields=dict(title='Email (laptop)',detail='Draft it today.'),base_fields=dict(title=t['title'],detail='Draft it.'))]
  for _ in range(2): r=store.offline_sync(self.dev,q)['results'][0]   # reconnect twice
  self.assertEqual(r['outcome'],'conflict'); cid=r['detail']['conflict']
  c=[x for x in store.offline_devices()['conflicts'] if x['id']==cid][0]
  rows={x['field']:x for x in c['fields']}
  self.assertEqual((rows['title']['kind'],rows['title']['base'],rows['title']['mine'],rows['title']['hub']),('conflict','Write the email','Email (laptop)','Email (hub)'))
  self.assertEqual(rows['detail']['kind'],'yours_only')
  with self.assertRaisesRegex(ValueError,'Not a field you changed'): store.offline_resolve(cid,'mine',fields=['priority'])
  self.assertEqual([x['state'] for x in store.offline_devices()['conflicts'] if x['id']==cid],['open'])   # a refused choice settles nothing
  got=store.offline_resolve(cid,'mine',fields=['detail'])
  self.assertEqual(got['fields'],['detail'])
  now=store.board_task_get('web',self.task)
  self.assertEqual((now['title'],now['detail'],now['priority']),('Email (hub)','Draft it today.',1))   # the hub's title and priority stay
