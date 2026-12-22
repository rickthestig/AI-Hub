"""Work Log P1, routing and recovery (hub 1.155.0; docs/work-log.md): failures classified by cause, retries bounded by cause and budget, and
route recommendations from comparable past work shown in the routing dry run only."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hub_tests.board_cases import _Base, _t
from hubstore import board_recovery as rc
__all__=['RecoveryCauseTests','RouteRecommendTests']

class RecoveryCauseTests(_Base):
 def test_causes(self):
  for text,cause in (('Error: 429 Too Many Requests from the API','provider'),('You are out of usage until 5pm','provider'),
   ('bash: uv: command not found','environment'),('OSError: [Errno 28] No space left on device','environment'),
   ('3 failed, 12 passed in 2.1s','check'),('AssertionError: expected 2','check'),
   ('Hunk #2 does not match the current file','code'),('SyntaxError: invalid syntax','code'),('it went wrong','unknown')):
   self.assertEqual(rc.rc_classify(text),cause,text)
 def flop(self,tid,text):
  hid=_t(tid)['handoff']
  key=next(k for k in (self.w1,self.w2,self.s) if any(w['id']==hid for w in store.prompt_handoffs_poll(k)['waiting']))
  store.prompt_handoff_claim(key,hid); store.prompt_handoff_reply(key,hid,text,failed=True); store.board_tick()
 def test_the_same_environment_failure_twice_stops_with_advice(self):
  self.roster(review='off'); store.board_settings_set(worker_attempts=10,failover=True)
  tid=store.board_task_add('Env '+self.t,'',kind='task')['id']; store.board_tick()
  self.flop(tid,'bash: uv: command not found')
  self.assertNotEqual(_t(tid)['status'],'needs_you')
  store.board_tick(); self.flop(tid,'bash: uv: command not found')
  t=_t(tid); self.assertEqual(t['status'],'needs_you'); self.assertIn('(environment)',t['note']); self.assertIn('Before dispatch',t['note'])
  self.assertIn('Failure cause: environment',' | '.join(e['text'] for e in t['events']))
  got=store.work_log_search('web',dict(failure='environment',text='Env '+self.t))
  self.assertEqual([x['id'] for x in got['items']],[tid]); self.assertEqual(got['items'][0]['cause'],'environment')
  store.board_task_set(tid,status='todo')   # you send it back: the count starts again
  with store.connect() as c: self.assertEqual(sum(rc.rc_counts(c,tid).values()),0)
 def test_the_budget_counts_every_cause(self):
  self.roster(review='off'); store.board_settings_set(worker_attempts=10,retry_budget=3)
  self.addCleanup(store.board_settings_set,retry_budget=8)
  tid=store.board_task_add('Budget '+self.t,'',kind='task')['id']; store.board_tick()
  for text in ('it went wrong','SyntaxError: bad','3 failed, 1 passed'):
   self.assertNotEqual(_t(tid)['status'],'needs_you'); store.board_tick(); self.flop(tid,text)
  t=_t(tid); self.assertEqual(t['status'],'needs_you'); self.assertIn('retry budget is 3',t['note'])
  with self.assertRaises(ValueError): store.board_settings_set(retry_budget=0)

class RouteRecommendTests(_Base):
 def test_recommendations_from_past_work_are_a_preview(self):
  self.roster(review='off')
  p=store.create_project('Routes '+self.t)['id']
  for i in range(4):
   tid=store.board_task_add(f'Job {i} '+self.t,'',project_id=p,kind='task')['id']; store.board_tick(); hid=_t(tid)['handoff']
   key=next(k for k in (self.w1,self.w2,self.s) if any(w['id']==hid for w in store.prompt_handoffs_poll(k)['waiting']))
   store.prompt_handoff_claim(key,hid); store.prompt_handoff_reply(key,hid,'Done.'); store.board_tick()
  with store.connect() as c: got=rc.rc_recommend(c,p,'simple')
  self.assertEqual(sum(r['tasks'] for r in got['routes']),4)
  self.assertIn('A recommendation only',got['preview_only'])
  ranked=[r for r in got['routes'] if not r['low_sample']]
  if ranked: self.assertEqual(got['recommended'],ranked[0]['entry']); self.assertIn('first-pass success',got['why'])
  else: self.assertIsNone(got['recommended'])
  dry=store.setup_route_dry_run(p,'simple'); self.assertIn('recommendation',dry)
