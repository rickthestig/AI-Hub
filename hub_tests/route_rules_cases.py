"""Roles and routing without code (hub 1.149.0, hubstore/route_rules.py, docs/setup-discovery.md "Rules for where work goes"): section 3
part 1 of the generalization plan. A project only tightens the hub; a route that breaks a rule is skipped with the reason on the board and in
the preview alike; caps count per UTC day, and unknown pricing is not zero cost; the dry run reads only and agrees with the board."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import time, unittest
import store
from hubstore import db, route_rules as rr
from hubweb import operations
from hub_tests.board_cases import _clear, _listen, _task, _t
from hub_tests.teamwork_users_cases import single
__all__=['RouteRulesPureTests','RouteRulesBoardTests','RouteRulesOpsTests']

def B(**k):
 r=rr._blank(); r.update(k); return r
def _reset():
 with store.connect() as c:
  c.execute('DELETE FROM route_rules'); c.execute('DELETE FROM route_counts')
 rr._cache.clear(); rr._ucache.clear()

class RouteRulesPureTests(unittest.TestCase):
 def test_a_project_only_tightens_the_hub(self):
  eff,conf=rr.effective(B(data='no_cloud',computers=['pc-a','pc-b'],caps=dict(tokens_day=1000)),
                        B(data='anywhere',computers=['pc-b','pc-c'],caps=dict(tokens_day=5000,requests_day=9)))
  self.assertEqual(eff['data'],'no_cloud'); self.assertEqual(eff['computers'],['pc-b']); self.assertFalse(eff['no_computer'])
  self.assertEqual(eff['caps'],dict(tokens_day=1000,requests_day=9))
  self.assertEqual(len(conf),3)   # cloud allowed, an extra computer, a higher cap: each shown, the hub's rule holds
  eff,conf=rr.effective(B(computers=['pc-a']),B(computers=['pc-z']))
  self.assertTrue(eff['no_computer']); self.assertIn('No computer is allowed by both',' '.join(conf))
  eff,conf=rr.effective(rr._blank(),B(data='no_cloud',computers=['pc-z']))
  self.assertEqual((eff['data'],eff['computers'],conf),('no_cloud',['pc-z'],[]))
 def test_preferences_come_from_the_project_and_role_caps_take_the_lower(self):
  eff,_=rr.effective(B(roles=dict(simple=dict(prefer=['a','b'],caps=dict(requests_day=5)),review=dict(prefer=['r']))),
                     B(roles=dict(simple=dict(prefer=['c'],caps=dict(requests_day=3)))))
  self.assertEqual(eff['roles']['simple'],dict(prefer=['c'],caps=dict(requests_day=3)))
  self.assertEqual(eff['roles']['review']['prefer'],['r'])
  self.assertEqual([rr.prefer_rank(eff,'simple',x) for x in ('c','a')],[0,1])
 def test_roles(self):
  self.assertEqual(rr.role_of(dict(status='review')),'review'); self.assertEqual(rr.role_of(dict(kind='item')),'delegation')
  self.assertEqual(rr.role_of(dict(stage='breakdown')),'delegation'); self.assertEqual(rr.role_of(dict(title='README refresh for 1.2')),'documentation')
  self.assertEqual(rr.role_of(dict(size='big')),'complex'); self.assertEqual(rr.role_of(dict(size='small')),'simple')
 def test_judge(self):
  cloud=dict(id='e1',agent='codex',model='',machine='pc-a',destination='cloud')
  local=dict(id='e2',agent='opencode',model='ollama/qwen',machine='pc-a',destination='local')
  r,_=rr.effective(rr._blank(),B(data='no_cloud'))
  self.assertIn('off cloud services',rr.judge(r,{},'simple',cloud)); self.assertEqual(rr.judge(r,{},'simple',local),'')
  self.assertIn('paused',rr.judge(r,{},'simple',dict(local,paused=True)))
  r,_=rr.effective(B(computers=['pc-b']),rr._blank())
  self.assertIn('not on a computer',rr.judge(r,{},'simple',local))
  self.assertEqual(rr.judge(r,{},'simple',dict(local,machine='')),'')   # an entry any computer may take: judged once it is placed
 def test_caps(self):
  r,_=rr.effective(B(caps=dict(requests_day=2,tokens_day=100,minutes_day=10,spend_day=1.5),roles=dict(review=dict(caps=dict(requests_day=1)))),rr._blank())
  self.assertEqual(rr.over_cap(r,dict(requests=1,tokens=5,minutes=1,spend=0.1),'simple'),'')
  self.assertIn('2 requests a day',rr.over_cap(r,dict(requests=2),'simple'))
  self.assertIn('1 review requests',rr.over_cap(r,dict(requests=1,by_role=dict(review=1)),'review'))
  self.assertEqual(rr.over_cap(r,dict(requests=1,by_role=dict(review=1)),'simple'),'')
  self.assertIn('100 tokens',rr.over_cap(r,dict(tokens=100),'simple')); self.assertIn('10 minutes',rr.over_cap(r,dict(minutes=10),'simple'))
  self.assertIn('$1.5 spend',rr.over_cap(r,dict(spend=1.5),'simple'))
  self.assertIn('no price',rr.over_cap(r,dict(spend=0,unpriced_tokens=40),'simple'))   # unknown pricing is not zero cost
  self.assertEqual(rr.over_cap(dict(caps=dict(tokens_day=10),roles={}),dict(unpriced_tokens=40),'simple'),'')   # without a spend cap it does not matter
 def test_monthly_spend_and_inherited_limits(self):
  rules=rr._clean(dict(caps=dict(spend_month='1.25')),False)
  for invalid in ('nan','inf',-1):
   with self.assertRaises(ValueError): rr._clean(dict(caps=dict(spend_month=invalid)),False)
  u=dict(month='2026-12',month_spend=1.24999)
  self.assertEqual(rr.over_cap(rules,u,'review'),'')
  self.assertIn('monthly cap',rr.over_cap(rules,dict(u,month_spend=1.25),'review'))
  self.assertIn('no price',rr.over_cap(rules,dict(u,month_unpriced=2),'simple'))
  self.assertIn('expired',rr.over_cap(rules,dict(u,month_incomplete=True),'simple'))
  self.assertIn('hub:',rr.over_cap(rules,dict(u,hub_limits=rules,hub_usage=dict(u,month_spend=2)),'simple'))
 def test_reservation_boundaries(self):
  for bad in [dict(reserve_usd=1),dict(spend_month=1,reserve_usd=2)]:
   with self.assertRaises(ValueError): rr._clean(dict(caps=bad),False)
  rules=rr._clean(dict(caps=dict(spend_month=0.3,reserve_usd=0.1)),False)
  usage=dict(month='2026-12',month_spend=0.1,active_assignments=1)
  self.assertEqual(rr.over_cap(rules,usage,'simple'),'')
  self.assertIn('cannot reserve',rr.over_cap(rules,dict(usage,active_assignments=2),'review'))
  self.assertEqual(rr.over_cap(B(caps=dict(spend_month=0.3)),dict(usage,active_assignments=99),'simple'),'')
 def test_clean(self):
  with self.assertRaisesRegex(ValueError,'anywhere or no_cloud'): rr._clean(dict(data='mars'),True)
  with self.assertRaisesRegex(ValueError,'caps are'): rr._clean(dict(caps=dict(weekly=1)),True)
  with self.assertRaisesRegex(ValueError,'a number'): rr._clean(dict(caps=dict(tokens_day='lots')),True)
  with self.assertRaisesRegex(ValueError,"leader order"): rr._clean(dict(roles=dict(delegation=dict(prefer=['x']))),True)
  with self.assertRaisesRegex(ValueError,'computer ids'): rr._clean(dict(computers=['bad id!']),True)
  got=rr._clean(dict(data='anywhere',caps=dict(tokens_day=0,spend_day='2.5'),roles=dict(simple=dict(prefer=['a','a'],caps=dict(requests_day='4')))),False)
  self.assertEqual(got,dict(data='',computers=[],caps=dict(spend_day=2.5),roles=dict(simple=dict(prefer=['a'],caps=dict(requests_day=4)))))
 def test_the_preview_moves_barred_routes_to_skipped(self):
  view=dict(machines=[dict(id='pc-a',limits=dict(paused=True))],roles=[
   dict(id='simple',winner=dict(id='c',destination='cloud'),fallbacks=[dict(id='l',destination='local',machine='pc-b'),dict(id='p',destination='local',machine='pc-a')],skipped=[]),
   dict(id='delegation',winner=dict(id='c',destination='cloud'),fallbacks=[],skipped=[]),
   dict(id='summaries',winner=dict(id='hub',destination='none'),fallbacks=[],skipped=[])])
  r,_=rr.effective(rr._blank(),B(data='no_cloud'))
  v=rr.apply_to_view(view,r,{})
  s=v['roles'][0]; self.assertEqual(s['winner']['id'],'l'); self.assertEqual(s['fallbacks'],[])
  self.assertEqual(sorted(x['id'] for x in s['skipped']),['c','p']); self.assertTrue(all(x['skipped'].startswith('rules: ') for x in s['skipped']))
  d=v['roles'][1]; self.assertIsNone(d['winner']); self.assertFalse(d['ready']); self.assertIn('the work waits',d['note'])
  self.assertEqual(v['roles'][2]['winner']['id'],'hub')   # summaries need no route

class RouteRulesBoardTests(unittest.TestCase):
 def setUp(self):
  single(); _clear(); _reset(); self.addCleanup(_clear); self.addCleanup(_reset); self.t=tag()
  self.w1,self.w2,self.w3,self.s=(store.tokens_create(f'{n} {self.t}')['id'] for n in ('Cloud one','Cloud two','Home','Supervisor'))
  _listen(self.w1,self.w2,self.w3,self.s)
  self.e1=store.board_agent_set(self.w1,'worker','opencode','deepseek flash free')['id']
  self.e2=store.board_agent_set(self.w2,'worker','codex')['id']
  self.e3=store.board_agent_set(self.w3,'worker','opencode','ollama/qwen')['id']
  self.es=store.board_agent_set(self.s,'strong','claude','opus')['id']
  store.board_settings_set(review='off',failover=False,any_agent=False)
  self.p=store.create_project('Routing rules '+self.t)['id']
 def test_no_rules_change_nothing(self):
  t=store.board_task_add('Write docs','',project_id=self.p,kind='task'); store.board_tick()
  self.assertEqual(_t(t['id'])['assignee'],self.e1)
 def test_a_no_cloud_project_stays_at_home(self):
  store.setup_route_rules_set(self.p,data='no_cloud')
  t=store.board_task_add('Write docs','',project_id=self.p,kind='task'); store.board_tick()
  got=_t(t['id']); self.assertEqual((got['status'],got['assignee']),('underway',self.e3))
  _task(self.w3)   # the one hand-out went to the computer with the local model
  u=store.board_task_add('Other work','',kind='task'); store.board_tick()
  self.assertEqual(_t(u['id'])['assignee'],self.e1)   # another project keeps its own route
 def test_no_allowed_route_waits_with_the_reason(self):
  store.setup_route_rules_set(self.p,data='no_cloud',computers=[self.w1,self.w2])
  before={x['id'] for x in store.prompt_handoffs_poll(self.w3)['waiting']}   # 1.159.0: hand-offs to any computer other tests left open
  t=store.board_task_add('Write docs','',project_id=self.p,kind='task'); store.board_tick()
  got=_t(t['id']); self.assertEqual(got['status'],'todo'); self.assertIn('the rules keep this work off cloud services',got['note'])
  self.assertEqual([x for x in store.prompt_handoffs_poll(self.w3)['waiting'] if x['id'] not in before],[])   # never sent outside the rules
 def test_hub_computers_and_project_preferences(self):
  store.setup_route_rules_set('',computers=[self.w2,self.w3])
  store.setup_route_rules_set(self.p,roles=dict(simple=dict(prefer=[self.e3])))
  t=store.board_task_add('Write docs','',project_id=self.p,kind='task'); store.board_tick()
  self.assertEqual(_t(t['id'])['assignee'],self.e3)   # preferred, and allowed
  u=store.board_task_add('Other work','',kind='task'); store.board_tick()
  self.assertEqual(_t(u['id'])['assignee'],self.e2)   # the hub bars Cloud one for every project
 def test_only_one_assignment_fits_then_cancel_releases_budget(self):
  store.setup_route_rules_set(self.p,caps=dict(spend_month=1,reserve_usd=0.6))
  ids=[store.board_task_add(title,'',project_id=self.p,kind='task')['id'] for title in ('One','Two')]
  store.board_tick()
  tasks=sorted((_t(i) for i in ids),key=lambda t:t['status'])
  self.assertEqual([t['status'] for t in tasks],['todo','underway'])
  self.assertIn('cannot reserve',tasks[0]['note'])
  self.assertEqual(store.setup_route_rules(self.p)['today']['active_assignments'],1)
  store.board_task_set(tasks[1]['id'],status='cancelled')
  store.board_tick()
  self.assertEqual(_t(tasks[0]['id'])['status'],'underway')
 def test_send_gap_holds_budget_and_failure_releases_it(self):
  store.setup_route_rules_set(self.p,caps=dict(spend_month=1,reserve_usd=1))
  ids=[store.board_task_add(title,'',project_id=self.p,kind='task')['id'] for title in ('First','Next')]
  a,b=[dict(id=i,project=self.p,size='small') for i in ids]
  with store.connect() as c:
   c.execute('BEGIN IMMEDIATE')
   self.assertFalse(rr.begin_dispatch(c,a,time.time(),'work',True))
   self.assertIn('cannot reserve',rr.begin_dispatch(c,b,time.time(),'fix',True))
   rr.end_dispatch(c,a['id'])
   self.assertFalse(rr.begin_dispatch(c,b,time.time(),'fix',True))
   c.execute('UPDATE route_sending SET expires=0 WHERE task=?',(b['id'],))
   self.assertFalse(rr.begin_dispatch(c,a,time.time(),'work',True))
   rr.end_dispatch(c,a['id'])
 def test_a_requests_cap_counts_hand_outs(self):
  store.setup_route_rules_set(self.p,caps=dict(requests_day=1))
  a=store.board_task_add('One','',project_id=self.p,kind='task'); b=store.board_task_add('Two','',project_id=self.p,kind='task')
  store.board_tick(); store.board_tick()
  got=sorted((_t(a['id'])['status'],_t(b['id'])['status'])); self.assertEqual(got,['todo','underway'])
  waiting=_t(a['id']) if _t(a['id'])['status']=='todo' else _t(b['id'])
  self.assertIn('project: the cap of 1 requests a day is reached',waiting['note'])
  with store.connect() as c: self.assertEqual(rr.usage_today(c,self.p)['requests'],1)
 def test_a_paused_computer_takes_no_local_work(self):
  store.setup_route_rules_set(self.p,data='no_cloud')
  store.setup_limits_set(self.w3,paused=True); self.addCleanup(store.setup_limits_set,self.w3,paused=False)
  t=store.board_task_add('Write docs','',project_id=self.p,kind='task'); store.board_tick()
  got=_t(t['id']); self.assertEqual(got['status'],'todo'); self.assertIn('paused',got['note'])

class RouteRulesOpsTests(unittest.TestCase):
 def setUp(self):
  single(); _clear(); _reset(); self.addCleanup(_clear); self.addCleanup(_reset); self.t=tag()
  self.w1,self.w3=(store.tokens_create(f'{n} {self.t}')['id'] for n in ('Cloud','Home'))
  _listen(self.w1,self.w3)
  self.e1=store.board_agent_set(self.w1,'worker','codex')['id']
  self.e3=store.board_agent_set(self.w3,'worker','opencode','ollama/qwen')['id']
  self.p=store.create_project('Routing ops '+self.t)['id']
 def test_monthly_retry_reports_checked_again_before_dispatch(self):
  store.setup_route_rules_set(self.p,caps=dict(spend_month=1.25))
  task=dict(project=self.p,size='small')
  with db.connect() as c: self.assertEqual(rr.cap_reached(c,task,stage='fix'),'')
  for event in ('initial','retry','retry'):
   store.usage_report_one(self.w1,100,1,'model',cost_usd=0.625,project_id=self.p,event_id=self.t+event)
  with db.connect() as c:
   self.assertIn('monthly cap',rr.cap_reached(c,task,stage='fix'))
   self.assertIn('monthly cap',rr.cap_reached(c,task,stage='review'))
   self.assertEqual(rr.cap_reached(c,dict(project='',size='small'),stage='work'),'')
  self.assertEqual(store.setup_route_rules(self.p)['today']['month_spend'],1.25)
  from hubstore import usage_cost as uc
  with db.connect() as c:
   end=uc._month('',uc._uc_conf(c)['tz_minutes'])[2]
   self.assertEqual(rr.cap_reached(c,task,end,stage='fix'),'')
  store.setup_route_rules_set(self.p,reset=True)
  with db.connect() as c: self.assertEqual(rr.cap_reached(c,task,stage='fix'),'')
 def test_set_view_and_reset(self):
  v=store.setup_route_rules_set('',data='no_cloud',caps=dict(spend_day=3))
  self.assertEqual(v['effective']['data'],'no_cloud'); self.assertIn('never goes to a cloud service',v['effective']['data_text'])
  v=store.setup_route_rules_set(self.p,data='anywhere')
  self.assertEqual(v['effective']['data'],'no_cloud'); self.assertEqual(len(v['conflicts']),1)
  self.assertIsNotNone(v['hub_today']); self.assertEqual(v['today']['requests'],0)
  self.assertEqual(store.setup_route_rules(self.p)['project_rules']['data'],'anywhere')
  store.setup_route_rules_set(self.p,reset=True); store.setup_route_rules_set('',reset=True)
  self.assertEqual(store.setup_route_rules()['hub'],rr._blank())
  with self.assertRaisesRegex(ValueError,'unknown project'): store.setup_route_rules_set('nope-'+self.t,data='no_cloud')
 def test_dry_run_reads_only_and_matches_the_preview(self):
  store.setup_route_rules_set(self.p,data='no_cloud')
  seq=db.write_seq()
  d=store.setup_route_dry_run(self.p,'simple')
  self.assertEqual(db.write_seq(),seq)   # nothing sent, nothing written
  self.assertEqual(d['winner']['id'],self.e3)
  barred=next(r for r in d['routes'] if r['id']==self.e1)
  self.assertIn('off cloud services',barred['rules']); self.assertFalse(barred['layers'][1]['ok']); self.assertTrue(barred['layers'][0]['ok'])
  self.assertEqual([l['layer'] for l in barred['layers']],['Hub rules','Project rules','What it can run','Budget','Ready now'])
  self.assertIn('sends nothing',d['sends_nothing'])
  v=store.setup_discovery(project_id=self.p)
  self.assertEqual(next(r for r in v['roles'] if r['id']=='simple')['winner']['id'],self.e3)   # the preview keeps the same rules
  with self.assertRaisesRegex(ValueError,'role is'): store.setup_route_dry_run(self.p,'nope')
 def test_ops_are_admin_only(self):
  for n in ('setup_route_rules','setup_route_rules_set','setup_route_dry_run'):
   self.assertIn(n,operations.ADMIN); self.assertNotIn(n,operations.DEVICE)
  self.assertIn('setup_route_dry_run',operations.UNAUDITED); self.assertNotIn('setup_route_rules_set',operations.UNAUDITED)

if __name__=='__main__': unittest.main()
