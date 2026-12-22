"""Model and workflow evaluations from redacted replays (hub 1.164.0; December 20 review, larger proposal 2; hubstore/evals.py,
docs/evaluations.md). A versioned set from a finished task, two routes on identical inputs, independent checks by the hub, cost with its
coverage, an explicit budget, the owner's approval before a route is adopted, and a cheaper model that loses on quality."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hub_tests.board_cases import _Base, _t, _task
from hubstore import evals
__all__=['EvaluationTests']

def rev(p): return store.get_project(p,history=False)['revision']


class EvaluationTests(_Base):
 def setUp(self):
  super().setUp()
  self.cheap=store.board_agent_set(self.w1,'worker','opencode','cheap-model-'+self.t)['id']
  self.dear=store.board_agent_set(self.w2,'worker','claude','dear-model-'+self.t)['id']
  store.board_settings_set(review='off',any_agent=False,merge_reviewed=False)
  store.usage_price_set('cheap-model-'+self.t,input=0.1,output=0.4); store.usage_price_set('dear-model-'+self.t,input=3.0,output=15.0)
  self.addCleanup(self.drop)
  self.p=store.create_project('Evaluated '+self.t)['id']; save(self.p,{'app.py':'print(1)\n'},'start')
  self.tid=store.board_task_add('Add a README '+self.t,'Write README.md saying how to run it.\npassword=hunter22secret',project_id=self.p,kind='task')['id']
  store.board_acceptance_set(self.tid,['Reads well',dict(kind='file',path='README.md',text='There is a README'),
                                       dict(kind='text',path='README.md',contains='python app.py',text='It says how to start the app')])
  store.board_tick(); hid=_t(self.tid)['handoff']; key=self.key_for(hid); store.prompt_handoff_claim(key,hid)
  store.patch_files(self.p,rev(self.p),'worker edits',[dict(path='README.md',content='Run it with python app.py\n')],event_id='task-'+hid)
  store.prompt_handoff_reply(key,hid,'Wrote README.md.'); store.board_tick()
 def drop(self):
  with store.connect() as c:
   for t in ('eval_sets','eval_runs','eval_results'): c.execute(f'DELETE FROM {t}')
   c.execute('DELETE FROM usage_prices WHERE model LIKE ?',('%-model-'+self.t,))
 def key_for(self,hid):
  return next(k for k in (self.w1,self.w2,self.s) if any(w['id']==hid for w in store.prompt_handoffs_poll(k)['waiting']))
 def answer(self,key,model,readme,cost=None,tokens=(20000,4000)):
  """The worker behind key does its evaluation run: saves README.md in its preview, reports usage for the run and replies."""
  hid,prompt,_,_=_task(key); store.prompt_handoff_claim(key,hid)
  with store.connect() as c: pid=c.execute('SELECT project FROM board_tasks WHERE handoff=?',(hid,)).fetchone()[0]
  store.patch_files(pid,rev(pid),'worker edits',[dict(path='README.md',content=readme)],event_id='task-'+hid)
  store.usage_report_one(key,input_tokens=tokens[0],output_tokens=tokens[1],model=model,cost_usd=cost,session=hid,event_id='ev-'+hid)
  store.prompt_handoff_reply(key,hid,'Wrote README.md.'); store.board_tick()
  return prompt

 def test_a_cheaper_model_loses_on_quality_and_only_the_owners_press_adopts_a_route(self):
  s=store.board_eval_set_save('readme-'+self.t[:8].lower(),[self.tid],note='README tasks')
  self.assertEqual(s['version'],1); case=s['cases'][0]
  self.assertEqual([x['id'] for x in case['criteria']],['c2','c3'])   # only what the hub can check itself
  self.assertNotIn('hunter22secret',case['detail'])   # redacted
  self.assertEqual(store.board_eval_set_save(s['name'],[self.tid])['fingerprint'],s['fingerprint'])   # identical inputs, new version
  with self.assertRaisesRegex(ValueError,'needs 2 runs'):
   store.board_eval_run(s['name'],[dict(entry=self.dear),dict(entry=self.cheap)],dict(runs=1,cost_usd=5,hours=2),version=1)
  with self.assertRaisesRegex(ValueError,'cost_usd'): store.board_eval_run(s['name'],[dict(entry=self.dear),dict(entry=self.cheap)],dict(runs=2,cost_usd=0))
  got=store.board_eval_run(s['name'],[dict(entry=self.dear,label='Dear'),dict(entry=self.cheap,label='Cheap',prompt='Keep it short.')],dict(runs=2,cost_usd=5,hours=2),version=1)
  run=got['id']; self.assertEqual(got['state'],'running')
  with self.assertRaisesRegex(ValueError,'still running'): store.board_eval_adopt(run,'v1')
  good=self.answer(self.w2,'dear-model-'+self.t,'Run it with python app.py\n')
  short=self.answer(self.w1,'cheap-model-'+self.t,'A small app.\n')
  self.assertIn('Keep it short.',short); self.assertNotIn('Keep it short.',good)   # the prompt change goes only to its variant
  self.assertIn('Evaluation note',good)
  cmp=store.board_eval_compare(run)
  self.assertEqual(cmp['state'],'done'); self.assertEqual(cmp['fingerprint'],s['fingerprint'])
  v={x['id']:x for x in cmp['variants']}
  self.assertEqual((v['v1']['quality'],v['v1']['passed']),(1.0,1)); self.assertEqual((v['v2']['quality'],v['v2']['passed']),(0.5,0))
  self.assertEqual(v['v1']['cost_coverage'],'1 of 1'); self.assertGreater(v['v1']['cost'],v['v2']['cost'])   # estimated from prices
  vd=cmp['verdicts'][0]; self.assertTrue(vd['cheaper']); self.assertTrue(vd['loses_on_quality']); self.assertIn('loses on quality',vd['text'])
  self.assertEqual(cmp['recommended'],'v1')
  self.assertEqual(cmp['cases'][0]['results']['v2']['criteria'][1]['state'],'unmet')
  with self.assertRaisesRegex(ValueError,'loses on quality'): store.board_eval_adopt(run,'v2',approve=True)
  plan=store.board_eval_adopt(run,'v1',role='simple',project_id=self.p)
  self.assertFalse(plan['approved']); self.assertEqual(plan['prefer_after'],[self.dear])
  self.assertEqual(store.setup_route_rules(self.p)['project_rules']['roles'],{})   # a preview changes nothing
  self.assertTrue(store.board_eval_adopt(run,'v1',role='simple',project_id=self.p,approve=True)['approved'])
  self.assertEqual(store.setup_route_rules(self.p)['project_rules']['roles']['simple']['prefer'],[self.dear])
  self.assertEqual(store.board_eval_sets()['runs'][0]['adopted']['variant'],'v1')
  store.setup_route_rules_set(self.p,reset=True)

 def test_runs_not_started_stop_at_the_spending_budget(self):
  away=store.tokens_create('Never listens '+self.t)['id']   # its runs wait, held to their agent
  idle=store.board_agent_set(away,'worker','claude','dear-model-'+self.t)['id']
  s=store.board_eval_set_save('budget-'+self.t[:8].lower(),[self.tid])
  run=store.board_eval_run(s['name'],[dict(entry=self.cheap),dict(entry=idle)],dict(runs=2,cost_usd=0.001,hours=1))['id']
  self.answer(self.w1,'cheap-model-'+self.t,'Run it with python app.py\n',cost=0.01)
  cmp=store.board_eval_compare(run)
  self.assertTrue(cmp['budget_hit']); self.assertEqual(cmp['state'],'done')
  self.assertEqual(cmp['variants'][1]['skipped'],1); self.assertEqual(cmp['variants'][0]['cost'],0.01)
  self.assertTrue(any('budget' in n for n in cmp['notes']))
  with self.assertRaisesRegex(ValueError,'finished 0 of 1'): store.board_eval_adopt(run,'v2')

 def test_bad_sets_and_variants(self):
  bare=store.board_task_add('No criteria '+self.t,project_id=self.p,kind='task')['id']
  with self.assertRaisesRegex(ValueError,'no acceptance criteria'): store.board_eval_set_save('x-'+self.t[:6].lower(),[bare])
  for bad in ('Has Caps','',None):
   with self.subTest(name=bad), self.assertRaises(ValueError): store.board_eval_set_save(bad,[self.tid])
  s=store.board_eval_set_save('v-'+self.t[:8].lower(),[self.tid])
  for bad in ([dict(entry=self.dear)],[dict(entry=self.dear),dict(entry='nope')],[dict(entry=self.dear),dict(entry=self.cheap,skills=['no-such-skill'])],
              [dict(entry=self.dear,label='A'),dict(entry=self.cheap,label='A')],[dict(entry=self.dear),dict(entry=self.cheap,prompt='x'*2001)]):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.board_eval_run(s['name'],bad,dict(runs=4,cost_usd=1))
  with self.assertRaisesRegex(ValueError,'explicit budget'): store.board_eval_run(s['name'],[dict(entry=self.dear),dict(entry=self.cheap)],None)
  with self.assertRaisesRegex(ValueError,'No such evaluation set'): store.board_eval_set_get(s['name'],9)
