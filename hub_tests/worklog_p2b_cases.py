"""Work Log P2, workflows across projects (hub 1.157.0; docs/recipes.md#flows, docs/impact-map.md#links, docs/work-log.md): recipe flows
with parallel steps, conditions, approvals and recovery (a failed branch keeps dependent deployments blocked), impact items linking
requirements, decisions, defects and releases to files, changes and checks with a portfolio across projects, and the hub assistant
(answers with permitted evidence; actions only as previews)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hub_tests.board_cases import _Base, _t
from hubstore import recipe_flows as rf
__all__=['RecipeFlowTests','ImpactLinkTests','HubAssistantTests']

def rev(p): return store.get_project(p,history=False)['revision']
FLOW=[dict(id='build',title='Build it'),dict(id='test',title='Test it',after=['build']),dict(id='lint',title='Lint it',after=['build'],paths=['src/*']),
 dict(id='ok',kind='approval',title='OK to ship',after=['test','lint']),dict(id='ship',kind='deploy',title='Ship it',after=['ok']),
 dict(id='fix',title='Recover the tests',after=['test'],when='failure')]

class RecipeFlowTests(_Base):
 def setUp(self):
  super().setUp(); self.roster(review='off')
  self.p=store.create_project('Flow '+self.t)['id']; save(self.p,{'src/app.py':'x=1\n','README.md':'# A\n'},'start')
  self.r=store.routine_save(name='Flow '+self.t,prompt='',to=self.w1,recipe=dict(project=self.p,kind='status'))
  self.addCleanup(store.routine_delete,self.r['id'])
 def test_controller_draft_waits_for_explicit_import(self):
  import json,time
  from hubstore import board
  item=store.board_task_add('Plan a prototype',project_id=self.p,plan_only=True,use_tools=False)
  with self.assertRaises(ValueError): store.board_task_set(item['id'],as_task=True)
  with self.assertRaises(ValueError): store.board_task_add('Cannot deploy',project_id=self.p,plan_only=True,deploy_after=True)
  answer=dict(milestones=[dict(title='Check build',parallel=True,tasks=[dict(title='API'),dict(title='UI',kind='deploy')]),
    dict(title='Check tests',tasks=[dict(title='Test'),dict(title='Document')])])
  with rf.connect() as c:
   row=board._row(c,item['id'])
   self.assertIn('milestones',board._breakdown_prompt(c,row))
   board._broken_down(c,row,json.dumps(answer),time.time())
   self.assertEqual(c.execute('SELECT COUNT(*) FROM board_tasks WHERE product=?',(item['id'],)).fetchone()[0],0)
   self.assertEqual(rf._plan_requests(c,'another-project'),[])
  got=store.recipe_flow_get(self.r['id'])
  self.assertFalse(got['steps'])
  steps=got['plans'][0]['steps']
  self.assertEqual([s['kind'] for s in steps],['task','task','approval','task','task','approval'])
  self.assertEqual(steps[1]['after'],[])
  self.assertEqual(steps[2]['after'],['m1-task-1','m1-task-2'])
  self.assertEqual(steps[3]['after'],['m1-review'])
  self.assertEqual(steps[4]['after'],['m2-task-1'])
  self.assertFalse(store.recipe_flow_runs(self.r['id']))
 def test_plan_limits(self):
  for answer in (None,dict(milestones=[]),dict(milestones=[dict(title='test',tasks=[])]),
    dict(milestones=[dict(title='test',tasks=[dict(title='task')]*20)])):
   with self.assertRaises(ValueError): rf.rf_plan_draft(answer)
 def test_forecast_counts_completed_tasks_not_attempts(self):
  import sqlite3
  c=sqlite3.connect(':memory:')
  self.addCleanup(c.close)
  c.executescript("""
   CREATE TABLE board_tasks(id,project,kind,size,status,finished);
   CREATE TABLE board_attempts(task,handoff);
   CREATE TABLE prompt_handoffs(id,claimed,finished);
   CREATE TABLE usage_tokens(project,session,cost);
  """)
  now=10000000
  for i in range(7):
   c.execute("INSERT INTO board_tasks VALUES(?,?,'task','small','done',?)",(i,'other' if i==6 else 'p',now))
   c.execute("INSERT INTO board_attempts VALUES(?,?)",(i,str(i)))
   c.execute("INSERT INTO prompt_handoffs VALUES(?,60,120)",(str(i),))
   c.execute("INSERT INTO usage_tokens VALUES('p',?,?)",(str(i),i))
  c.execute("INSERT INTO usage_tokens VALUES('p','0',NULL)")
  c.execute("INSERT INTO usage_tokens VALUES('other','3',100)")
  c.execute("INSERT INTO board_attempts VALUES(1,'retry')")
  c.execute("INSERT INTO prompt_handoffs VALUES('retry',120,180)")
  def sample():return rf._project_samples(c,'p',now)['small']
  s=sample()
  self.assertEqual((s['total'],s['timed'],s['priced']),(6,6,4))
  self.assertIsNone(s['dollars'])
  self.assertEqual(s['minutes'],1)
  c.execute("INSERT INTO usage_tokens VALUES('p','retry',3)")
  self.assertEqual(sample()['dollars'],4)
  c.execute("UPDATE board_tasks SET finished=1 WHERE id IN (2,3)")
  self.assertIsNone(sample()['minutes'])
 def test_agent_limit_precedes_board_writes(self):
  from unittest.mock import patch
  key=self.r['id']
  for invalid in (-1,21,True,1.5,'2'):
   with self.assertRaises(ValueError): store.recipe_flow_set(key,FLOW,max_agents=invalid)
  store.recipe_flow_set(key,FLOW,max_agents=4)
  self.assertEqual(store.recipe_flow_set(key,FLOW)['max_agents'],4)
  with patch.object(rf,'_add') as add:
   with self.assertRaisesRegex(ValueError,'5 agent steps'): store.recipe_flow_run(key)
   add.assert_not_called()
  self.assertEqual(store.recipe_flow_runs(key),[])
  store.recipe_flow_set(key,FLOW,max_agents=5)
  self.assertTrue(store.recipe_flow_run(key)['pinned'])
  self.assertEqual(store.recipe_flow_set(key,FLOW,max_agents=0)['max_agents'],0)
 def test_blocked_parent_does_not_leave_recovery_waiting(self):
  key=self.r['id']
  store.recipe_flow_set(key,[FLOW[0],FLOW[1],FLOW[-1]])
  run=store.recipe_flow_run(key)
  store.board_task_set(run['steps'][0]['task'],status='cancelled')
  current=store.recipe_flow_runs(key)[0]
  self.assertEqual(current['state'],'failed')
  self.assertEqual({s['id']:s['state'] for s in current['steps']},dict(build='failed',test='blocked',fix='not_needed'))
 def test_a_flow_is_checked_and_kept_in_lanes(self):
  got=store.recipe_flow_set(self.r['id'],FLOW)
  self.assertEqual({s['id']:s['lane'] for s in got['steps']},dict(build=0,test=1,lint=1,ok=2,fix=2,ship=3))   # test and lint side by side
  for bad in ([dict(id='a',title='A',after=['b']),dict(id='b',title='B',after=['a'])],[dict(id='a',title='A',after=['zz'])],
              [dict(id='a',title='A',when='failure')],[dict(id='A B',title='x')],[dict(id='a',title='A'),dict(id='a',title='B')]):
   with self.assertRaises(ValueError): store.recipe_flow_set(self.r['id'],bad)
  self.assertEqual(store.recipe_flow_set(self.r['id'],[])['steps'],[])
 def test_preview_of_a_failed_branch_keeps_the_deploy_blocked(self):
  store.recipe_flow_set(self.r['id'],FLOW)
  p=store.recipe_flow_preview(self.r['id'],fail=['test'])
  st={s['id']:s['state'] for s in p['steps']}
  self.assertEqual(st,dict(build='runs',test='failed',lint='runs',ok='blocked',fix='recovery',ship='blocked'))
  self.assertEqual(p['deploys_blocked'],['ship'])
  ok=store.recipe_flow_preview(self.r['id'],changed=['README.md'])
  st={s['id']:s['state'] for s in ok['steps']}
  self.assertEqual((st['lint'],st['ok'],st['ship'],st['fix']),('skipped','approval','runs','not_needed'))
  with self.assertRaises(ValueError): store.recipe_flow_preview(self.r['id'],fail=['nope'])
 def test_milestone_keeps_the_saved_run_plan(self):
  key=self.r['id']
  store.recipe_flow_set(key,[dict(id='a',title='Build'),dict(id='gate',kind='approval',title='Check',after=['a'])])
  run=store.recipe_flow_run(key)
  store.recipe_flow_set(key,[dict(id='gate',title='Changed')])
  with self.assertRaises(ValueError): store.recipe_flow_approve(run['id'],'gate')
  store.board_task_set(run['steps'][0]['task'],status='done')
  self.assertEqual(store.recipe_flow_runs(key)[0]['steps'][1]['state'],'approval')
  self.assertEqual(store.recipe_flow_approve(run['id'],'gate')['state'],'done')
  with self.assertRaises(ValueError): store.recipe_flow_approve(run['id'],'gate')
 def test_a_run_waits_for_approval_and_a_failure_starts_recovery_and_blocks_the_deploy(self):
  store.recipe_flow_set(self.r['id'],FLOW)
  save(self.p,{'src/app.py':'x=2\n'},'change the app')
  run=store.recipe_flow_run(self.r['id'])
  st={s['id']:s for s in run['steps']}
  self.assertEqual(st['fix']['state'],'later')
  self.assertTrue(all(st[k]['task'] for k in ('build','test','lint','ok','ship')))
  self.assertEqual(_t(st['ship']['task'])['depends'],[st['ok']['task']])
  self.assertNotEqual(st['ok']['state'],'approval')
  with self.assertRaises(ValueError): store.recipe_flow_approve(run['id'],'ok')
  store.board_task_set(st['build']['task'],status='done'); store.board_task_set(st['lint']['task'],status='done')
  store.board_task_set(st['test']['task'],status='cancelled')   # the test step fails
  got={s['id']:s for s in store.recipe_flow_runs(self.r['id'])[0]['steps']}
  self.assertEqual(got['fix']['state'],'started'); self.assertTrue(got['fix']['task'])   # recovery starts
  self.assertEqual(got['ship']['state'],'blocked'); self.assertEqual(_t(got['ship']['task'])['status'],'todo')   # the deploy stays blocked
  with self.assertRaises(ValueError): store.recipe_flow_approve(run['id'],'ok')
  self.assertEqual(_t(got['ok']['task'])['status'],'todo')
  self.assertEqual(_t(got['ship']['task'])['status'],'todo')   # still blocked by the failed test step
  with self.assertRaises(ValueError): store.recipe_flow_approve(run['id'],'build')

class ImpactLinkTests(_Base):
 def setUp(self):
  super().setUp()
  self.lib=store.create_project('Lib '+self.t)['id']; save(self.lib,{'api/v1.py':'def f(): pass\n','README.md':'# Lib\n'},'start')
  self.app=store.create_project('App '+self.t)['id']; save(self.app,{'main.py':'import lib\n'},'start')
  store.impact_use_set(self.app,self.lib,'the API',['api/'])
 def test_trace_follows_changes_checks_and_projects_it_reaches(self):
  req=store.impact_item_set(self.lib,'requirement','API stays stable',paths=['api/*'])
  save(self.lib,{'api/v1.py':'def f(x): pass\n'},'change the API')
  bad=rev(self.lib)
  save(self.lib,{'README.md':'# Lib 2\n'},'docs only')
  d=store.impact_item_set(self.lib,'defect','f() broke callers',paths=['api/v1.py'],revisions=[bad],links=[req['id']])
  t=store.impact_trace(d['id'])
  self.assertEqual([ch['revision'] for ch in t['changes']],[bad])   # the docs save is not responsible
  self.assertEqual([a['project'] for a in t['affected']],[self.app])
  self.assertEqual([l['id'] for l in t['linked']],[req['id']])
  self.assertIn(d['id'],[l['id'] for l in store.impact_trace(req['id'])['linked']])   # linked both ways
  other=store.impact_item_set(self.lib,'note','Readme wording',paths=['README.md'])
  self.assertEqual(store.impact_trace(other['id'])['affected'],[])   # the app uses api/ only
  port=store.impact_portfolio()
  me=next(p for p in port['projects'] if p['project']==self.lib)
  self.assertEqual(len(me['defects']),1); self.assertIn('App '+self.t,me['reaches'])
  with self.assertRaises(ValueError): store.impact_item_set(self.lib,'wish','x')
  with self.assertRaises(ValueError): store.impact_item_set(self.lib,'defect','x',revisions=[999])
  store.impact_item_remove(req['id']); self.assertEqual(store.impact_trace(d['id'])['linked'],[])

class HubAssistantTests(_Base):
 def setUp(self):
  super().setUp(); self.roster(review='off')
  self.p=store.create_project('Assist '+self.t)['id']; save(self.p,{'src/app.py':'x=1\n'},'start')
  self.tid=store.board_task_add('Tune the parser '+self.t,'',project_id=self.p,kind='task')['id']; store.board_tick()
 def test_answers_with_evidence_and_actions_are_previews(self):
  a=store.hub_assistant_ask('web',f'what happened to task {self.tid}')
  self.assertIn('Tune the parser',a['answer']); self.assertEqual(a['evidence'][0],dict(kind='task',ref=self.tid,label='Tune the parser '+self.t))
  a=store.hub_assistant_ask('web','what is running')
  self.assertIn(self.tid,[e['ref'] for e in a['evidence']])
  before=_t(self.tid)['status']
  a=store.hub_assistant_ask('web',f'send back {self.tid}')
  self.assertEqual(a['proposed']['op'],'board_task_set'); self.assertEqual(a['proposed']['args'],dict(id=self.tid,status='todo'))
  self.assertEqual(_t(self.tid)['status'],before)   # nothing was done
  a=store.hub_assistant_ask('web',f'who changed src/app.py in Assist {self.t}')
  self.assertIn('revision 1',a['answer'])
  a=store.hub_assistant_ask('web',f'is Assist {self.t} healthy')
  self.assertIn('Assist '+self.t,a['answer'])
  with self.assertRaises(ValueError): store.hub_assistant_ask('web','')
 def test_a_key_sees_only_projects_it_may_read(self):
  store.hub_mode_set('multi'); self.addCleanup(store.hub_mode_set,'single',True)
  sam=store.person_add('Sam '+self.t,'member'); k=store.tokens_create('Sam laptop '+self.t,sam['id'])['id']
  self.assertNotIn(self.tid,[e['ref'] for e in store.hub_assistant_ask(k,'what is running')['evidence']])
  self.assertIn('not one you may read',store.hub_assistant_ask(k,f'who changed src/app.py in Assist {self.t}')['answer'])
  with self.assertRaises(ValueError): store.hub_assistant_ask(k,f'replay {self.tid}')
