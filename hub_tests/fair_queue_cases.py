"""A fair queue for board work (hub 1.178.0; P1 QUEUE of the ranked proposals; hubstore/fair_queue.py, docs/fair-queue.md). A large
maintenance backlog cannot starve an interactive task; an older low-priority job eventually runs; projects take turns; the wait names the
limiting resource and what one more eligible computer changes."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import time
import store
from hub_tests.board_cases import _Base
from hubstore import fair_queue as fq
from hubweb import operations
__all__=['FairQueueTests']


class FairQueueTests(_Base):
 def setUp(self):
  super().setUp(); self.roster()
  with store.connect() as c: c.execute('DELETE FROM fq_settings')
  self.addCleanup(lambda: store.queue_settings_set(on=True,reserve_interactive=1,maintenance_share=0.5,aging_hours=24))
 def add(self,title,project='',maint=False,priority=2,age=0):
  tid=store.board_add('web',title+' '+self.t,'',project_id=project,kind='task',priority=priority)['id']
  with store.connect() as c:
   if maint: c.execute("UPDATE board_tasks SET created_by='readme-refresh' WHERE id=?",(tid,))
   if age: c.execute('UPDATE board_tasks SET created=created-? WHERE id=?',(age,tid))
  return tid
 def status(self,tid): return store.board_task_get('web',tid)['status']

 def test_a_maintenance_backlog_cannot_starve_a_task_a_person_asked_for(self):
  store.board_settings_set(parallel=3)
  maint=[self.add(f'Refresh {i}',maint=True,age=3600) for i in range(6)]   # older and waiting first
  mine=self.add('Fix the login page')
  store.board_tick()
  self.assertEqual(self.status(mine),'underway')
  self.assertEqual(sum(self.status(m)=='underway' for m in maint),1)   # maintenance holds at most its share, a free slot stays
  note=store.board_task_get('web',maint[-1])['note']
  self.assertIn('maintenance already has 1 of the 1',note)
  e=store.queue_explain(maint[-1])
  self.assertEqual((e['kind'],e['limiting']),('maintenance','reserved room for work a person asked for'))
  self.assertIn('lower the reserve',e['what_if'])

 def test_a_reserved_slot_waits_for_a_person_s_work_that_comes_later(self):
  store.queue_settings_set(maintenance_share=1); store.board_settings_set(parallel=2)
  maint=[self.add(f'Scan {i}',maint=True) for i in range(5)]
  store.board_tick()
  self.assertEqual(sum(self.status(m)=='underway' for m in maint),1)
  self.assertIn('kept for work a person asked for',store.board_task_get('web',maint[-1])['note'])
  mine=self.add('Answer the customer')   # comes in later, while the backlog waits
  store.board_tick()
  self.assertEqual(self.status(mine),'underway')

 def test_projects_take_turns(self):
  store.board_settings_set(parallel=2)
  a=store.create_project('Busy '+self.t)['id']; b=store.create_project('Quiet '+self.t)['id']
  first=[self.add(f'A{i}',project=a,age=600-i) for i in range(3)]
  lone=self.add('B0',project=b)
  store.board_tick()
  self.assertEqual(self.status(first[0]),'underway'); self.assertEqual(self.status(lone),'underway')   # not A0 and A1
  v=store.queue_view(); self.assertEqual(v['running']['by_project'],{'Busy '+self.t:1,'Quiet '+self.t:1})

 def test_an_old_low_priority_task_eventually_goes_first(self):
  store.board_settings_set(parallel=1)
  for i in range(3): self.add(f'Urgent {i}',priority=1)
  old=self.add('Tidy the docs',priority=3,age=2*86400)
  store.board_tick()
  self.assertEqual(self.status(old),'underway')
  store.queue_settings_set(aging_hours=0)   # without aging it would keep waiting behind newer urgent work
  with store.connect() as c: rows=fq._waiting(c,time.time())
  self.assertTrue(all(r['priority']==1 for r in rows))

 def test_the_wait_names_its_resource_and_what_another_computer_changes(self):
  store.board_settings_set(parallel=1)
  a=self.add('One'); b=self.add('Two')
  store.board_tick()
  waiting=b if self.status(a)=='underway' else a
  e=store.queue_explain(waiting)
  self.assertTrue(e['waiting']); self.assertEqual(e['position'],1); self.assertIn('slots',e['limiting'])
  self.assertIn('at once in Settings, Tasks and board',e['what_if']); self.assertTrue(e['hosts'])
  self.assertGreaterEqual(e['estimated_minutes'],0)
  self.assertIn('computer',fq._resource('needs 2 CPUs, 1 free on box','todo')+fq._resource('box is under load (93%)','todo'))

 def test_off_keeps_the_old_order_and_settings_are_checked(self):
  store.queue_settings_set(on=False); store.board_settings_set(parallel=2)
  maint=[self.add(f'Refresh {i}',maint=True,age=3600) for i in range(3)]
  mine=self.add('Mine')
  store.board_tick()
  self.assertEqual(self.status(mine),'todo'); self.assertEqual(sum(self.status(m)=='underway' for m in maint),2)
  for bad in (dict(reserve_interactive=-1),dict(maintenance_share=0),dict(aging_hours='x'),dict(on='yes')):
   with self.assertRaises(ValueError): store.queue_settings_set(**bad)
  for op in ('queue_view','queue_explain','queue_settings','queue_settings_set'): self.assertIn(op,operations.ADMIN)
