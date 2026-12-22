"""Routing shadow runs (hub 1.181.0; P2 SHADOW of the ranked proposals; hubstore/route_shadow.py, docs/routing-shadow.md).
A shadow run replays recorded hand-outs under the current and proposed rules without calling anything, reports changed routes, violations,
cost ranges and unknown quality, and adoption is explicit."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubweb import operations
__all__=['RouteShadowTests']


class RouteShadowTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Shadow project '+self.t)['id']
  now=time.time(); self.cloud='sh-cloud-'+self.t; self.local='sh-local-'+self.t
  with store.connect() as c:
   c.execute("INSERT INTO board_agents(id,target,agent,model,tier,label,created) VALUES(?,?,?,?,?,?,?)",(self.cloud,'pc-c'+self.t+'abc','claude','sonnet','sub','Claude Sonnet '+self.t,now))
   c.execute("INSERT INTO board_agents(id,target,agent,model,tier,label,created) VALUES(?,?,?,?,?,?,?)",(self.local,'pc-l'+self.t+'abc','ollama','llama3','sub','Ollama '+self.t,now+1))
   for i in range(6):
    tid=f'sht{self.t}{i}'; entry=self.cloud if i<4 else self.local; h=f'shh{self.t}{i}'; at=now-3600*(6-i)
    c.execute("INSERT INTO board_tasks(id,project,title,size,status,created,updated) VALUES(?,?,?,?,?,?,?)",(tid,self.p,f'Small job {i}','small','done',at,at))
    c.execute("INSERT INTO board_attempts(task,handoff,stage,entry,label,at) VALUES(?,?,?,?,?,?)",(tid,h,'',entry,entry,at))
    if i!=3:   # one cloud hand-out has no cost report: unknown, not zero
     c.execute("INSERT INTO cl_attempts(task,project,handoff,stage,label,at,month,estimate,state,updated,cost,reports) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
               (tid,self.p,h,'',entry,at,time.strftime('%Y-%m',time.gmtime(at)),0,'settled',at,0.10 if entry==self.cloud else 0.02,1))
  store.setup_route_rules_set(self.p,roles={'simple':{'prefer':[self.cloud,self.local]}})
  self.proposed=dict(data='no_cloud',roles={'simple':{'prefer':[self.local]}})

 def _counts(self):
  with store.connect() as c: return [c.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ('handoffs','tasks','board_attempts')]

 def test_replay_reports_changes_violations_costs_and_unknown_quality(self):
  before=self._counts(); rules=store.setup_route_rules(self.p)['project_rules']
  r=store.route_shadow_run(self.proposed,project_id=self.p,days=2)
  self.assertEqual(self._counts(),before)   # no provider call, nothing handed out
  self.assertEqual(store.setup_route_rules(self.p)['project_rules'],rules)   # no rule changed
  self.assertEqual(r['hand_outs'],6)
  self.assertEqual(r['changed'],6)   # the current rules give every hand-out to the cloud route, the proposal to the local one
  self.assertEqual(r['violation_count'],4); self.assertIn('cloud',r['violations'][0]['why'])
  m=r['moves'][0]; self.assertEqual((m['current'],m['proposed'],m['hand_outs']),(self.cloud,self.local,6))
  self.assertFalse(m['quality']['known']); self.assertIn('unknown quality',m['quality']['text'])
  self.assertEqual(r['unknown_quality'],[self.local])
  self.assertAlmostEqual(r['cost']['recorded_known'],0.34); self.assertEqual(r['cost']['recorded_unknown'],1)
  self.assertAlmostEqual(r['cost']['proposed_low'],0.12); self.assertAlmostEqual(r['cost']['proposed_high'],0.12)   # six hand-outs at the local route's recorded 0.02
  self.assertEqual(r['cost']['proposed_unknown'],0)
  self.assertTrue(r['suggest_evaluation']['tasks']); self.assertIn(self.local,r['suggest_evaluation']['variants'])
  self.assertEqual(store.route_shadow_list(self.p)['runs'][0]['id'],r['id'])

 def test_adoption_is_explicit_and_checks_quality_and_freshness(self):
  r=store.route_shadow_run(self.proposed,project_id=self.p,days=2)
  plan=store.route_shadow_adopt(r['id'])
  self.assertFalse(plan['approved']); self.assertIn('blocked',plan)
  self.assertNotEqual(store.setup_route_rules(self.p)['project_rules']['data'],'no_cloud')
  with self.assertRaises(ValueError): store.route_shadow_adopt(r['id'],approve=True)
  done=store.route_shadow_adopt(r['id'],approve=True,accept_unknown_quality=True)
  self.assertTrue(done['approved'])
  pr=store.setup_route_rules(self.p)['project_rules']
  self.assertEqual((pr['data'],pr['roles']['simple']['prefer']),('no_cloud',[self.local]))
  with self.assertRaises(ValueError): store.route_shadow_adopt(r['id'],approve=True,accept_unknown_quality=True)   # once
  r2=store.route_shadow_run(dict(roles={'simple':{'prefer':[self.cloud]}}),project_id=self.p,days=2)
  store.setup_route_rules_set(self.p,roles={'simple':{'prefer':[self.local,self.cloud]}})   # changed since the run
  with self.assertRaises(ValueError): store.route_shadow_adopt(r2['id'],approve=True,accept_unknown_quality=True)

 def test_quality_comes_from_an_evaluation_of_the_route(self):
  from unittest import mock
  eid='ev'+self.t; now=time.time()
  with store.connect() as c:
   c.execute("INSERT INTO eval_runs(id,set_name,set_version,variants,budget,created,expires,state) VALUES(?,?,?,?,?,?,?,?)",
             (eid,'shadow-'+self.t,1,json.dumps([dict(id='a',entry=self.cloud),dict(id='b',entry=self.local)]),'{}',now+5,now+3600,'done'))
  fake=dict(variants=[dict(entry=self.cloud,quality=0.9,finished=3,passed=3,cases=3),dict(entry=self.local,quality=0.8,finished=3,passed=2,cases=3)])
  with mock.patch('hubstore.evals.board_eval_compare',return_value=fake):
   r=store.route_shadow_run(self.proposed,project_id=self.p,days=2)
  self.assertEqual(r['unknown_quality'],[]); self.assertIsNone(r['suggest_evaluation'])
  self.assertTrue(r['moves'][0]['quality']['known']); self.assertIn('80%',r['moves'][0]['quality']['text'])
  self.assertTrue(store.route_shadow_adopt(r['id'],approve=True)['approved'])   # nothing unknown: no extra flag

 def test_bad_input(self):
  with self.assertRaises(ValueError): store.route_shadow_run(dict(data='everywhere'),project_id=self.p)
  with self.assertRaises(ValueError): store.route_shadow_run(self.proposed,project_id=self.p,days=0)
  with self.assertRaises(ValueError): store.route_shadow_run(self.proposed,project_id='no-such-'+self.t)
  with self.assertRaises(ValueError): store.route_shadow_get('rs_nothing')

 def test_wiring(self):
  for n in ('route_shadow_run','route_shadow_get','route_shadow_list','route_shadow_adopt'): self.assertIn(n,operations.ADMIN)
  self.assertIn('route_shadow_list',operations.UNAUDITED); self.assertNotIn('route_shadow_adopt',operations.UNAUDITED)
