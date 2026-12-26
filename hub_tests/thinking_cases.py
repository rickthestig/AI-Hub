"""How hard agents think, by kind of work (hub 1.268.0; hubstore/thinking.py, hubweb/thinking_ops.py, docs/how-hard-agents-think.md): which step wins, what the claim
gives to whom, what comes back, older clients, what each step cost, who may set it, and nothing at all changes without a rule. Computers are stood in for by the
calls they make; client/tests/test_effort.py has the other side, and the last classes run the real client with stand-in agents over this hub's own HTTP."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import inspect, json, os, secrets, shutil, signal, subprocess, sys, tempfile, time
import store
from hubstore import board as _board, thinking as th
from hub_tests.admins_cases import AdminBase
from hub_tests.board_cases import _Base, _t
from hub_tests.teamwork_users_cases import single
from hub_tests.usage_cost_cases import reset_usage
__all__=['ThinkingStepTests','ThinkingClaimTests','ThinkingSumsTests','ThinkingRightsTests','ThinkingPageTests','ThinkingLivePageTests','ThinkingRealRunTests','ThinkingRealClaudeTests']
ROOT=Path(__file__).resolve().parents[1]
NEW,OLD='aihub-1.98.0','aihub-1.97.0'
def _x(q,*a):
 with store.connect() as c: return [dict(r) for r in c.execute(q,a).fetchall()]
class _Think(_Base):
 def setUp(self):
  super().setUp(); single(); reset_usage(); self.addCleanup(reset_usage); self.gone(); self.addCleanup(self.gone)
  for k in (self.w1,self.w2,self.s): self.client(k,NEW); self.can(k)
 def gone(self):
  for t in ('thinking_rules','thinking_picks','thinking_runs','thinking_ready','cl_reports','cl_attempts','board_attempts'): _x(f'DELETE FROM {t}')
  _x("DELETE FROM cl_state WHERE name='last_attempt'")
 def client(self,key,version): _x('UPDATE tokens SET info=? WHERE id=?',json.dumps(dict(client=version)),key)
 def can(self,key,agents=('claude','codex'),thinks=True): store.agent_models_report(key,{a:dict(name=a,models=[],unattended=True,**({'thinks':True} if thinks else {})) for a in agents})
 def crew(self,review='off',**more):
  self.e1=store.board_agent_set(self.w1,'worker','claude')['id']; self.es=store.board_agent_set(self.s,'strong','claude')['id']; store.board_settings_set(review=review,**more)
 def task(self,**kw): return store.board_task_add(kw.pop('title','Tidy '+secrets.token_hex(3)),'Make it short.',kind=kw.pop('kind','task'),**kw)['id']
 def take(self,tid):
  store.board_tick(); hid=_t(tid)['handoff']; self.assertTrue(hid,_t(tid)['note']); key=next(k for k in (self.w1,self.w2,self.s) for w in store.prompt_handoffs_poll(k)['waiting'] if w['id']==hid)
  return key,hid,store.prompt_handoff_claim(key,hid,lease=False)
 def step(self,tid,**kw):
  """(step, kind) for the task's next hand-out."""
  with store.connect() as c: got=th.think_level(c,_board._row(c,tid),kw.get('entry','')); return got[0],got[2]
 def run_of(self,hid): return (_x('SELECT * FROM thinking_runs WHERE handoff=?',hid) or [None])[0]

class ThinkingStepTests(_Think):
 def test_nothing_changes_until_an_owner_says_so(self):
  self.crew(); tid=self.task(); key,hid,got=self.take(tid); self.assertNotIn('effort',got); self.assertIsNone(_t(tid)['thinking']['now']); self.assertEqual(_x('SELECT * FROM thinking_runs'),[])
  self.assertIsNone(next(t for col in store.board_list()['columns'].values() for t in col if t['id']==tid)['thinking'])
  got=store.thinking_get(); self.assertEqual(({k['level'] for k in got['kinds']},got['step_up'],got['can']),({''},False,True)); self.assertEqual(got['agents'],['claude','codex','opencode'])
 def test_the_most_exact_word_wins(self):
  self.crew(); p=store.create_project('Think '+self.t)['id']; tid=self.task(project_id=p)
  store.thinking_rules_set(dict(small='low',big='medium',review='high',planning='highest',readme='low')); self.assertEqual(self.step(tid),('low','small'))
  store.board_agent_set(self.w1,'worker','claude',id=self.e1,thinking='medium'); self.assertEqual((self.step(tid),self.step(tid,entry=self.e1),self.step(tid,entry=self.es)),(('low','small'),('medium','small'),('low','small')))
  item=self.task(kind='item'); _x('UPDATE board_tasks SET product=? WHERE id=?',item,tid); store.thinking_task_set(item,'high'); self.assertEqual(self.step(tid,entry=self.e1),('high','small')); self.assertEqual(self.step(item),('high','planning'))
  store.thinking_task_set(tid,'set'); self.assertEqual(self.step(tid,entry=self.e1),('set','small')); store.thinking_task_set(tid,'highest'); self.assertEqual(self.step(tid,entry=self.e1),('highest','small'))
  store.thinking_task_set(tid,''); store.thinking_task_set(item,''); self.assertEqual(self.step(tid,entry=self.e1),('medium','small')); self.assertEqual(self.step(item),('highest','planning'))
  _x("UPDATE board_tasks SET size='big' WHERE id=?",tid); self.assertEqual(self.step(tid),('medium','big')); _x("UPDATE board_tasks SET title='README refresh: Think' WHERE id=?",tid); self.assertEqual(self.step(tid),('low','readme'))
  _x("UPDATE board_tasks SET status='review' WHERE id=?",tid); self.assertEqual(self.step(tid),('high','review')); _x("UPDATE board_tasks SET status='underway' WHERE id=?",item); self.assertEqual(self.step(item),('high','review'))
  store.board_agent_remove(self.e1); self.assertEqual(_x('SELECT * FROM thinking_picks'),[])
 def test_a_fix_follows_the_size_until_it_has_a_word_of_its_own_and_goes_one_step_up_when_ticked(self):
  self.crew(); tid=self.task(); store.thinking_rules_set(dict(small='low')); _x("UPDATE board_tasks SET stage='fix',fix='Close the file.' WHERE id=?",tid); self.assertEqual(self.step(tid),('low','small'))
  store.thinking_rules_set(step_up=True); self.assertEqual(self.step(tid),('medium','small')); store.thinking_rules_set(dict(fix='highest')); self.assertEqual(self.step(tid),('highest','fix')); store.thinking_rules_set(dict(fix='set')); self.assertEqual(self.step(tid),('set','fix'))
  from hubstore.board_folders import FOLDER_CARRY_ON
  store.thinking_rules_set(dict(fix='high')); _x('UPDATE board_tasks SET fix=? WHERE id=?',FOLDER_CARRY_ON,tid); self.assertEqual(self.step(tid),('low','small'))   # it only goes on: nothing was wrong
  _x("UPDATE board_tasks SET stage='',fix='' WHERE id=?",tid); _x("INSERT INTO board_failures(task,at,who,text) VALUES(?,1,'x','It broke')",tid); self.assertEqual(self.step(tid),('medium','small'))
  store.thinking_rules_set(dict(small='',review='low')); self.assertEqual(self.step(tid),('','small')); _x("UPDATE board_tasks SET status='review' WHERE id=?",tid); self.assertEqual(self.step(tid),('low','review'))
 def test_a_task_group_gets_the_most_any_of_it_was_given(self):
  self.crew(); p=store.create_project('Think '+self.t)['id']; a,b=(self.task(project_id=p,title=x) for x in ('One','Two'))
  for t in (a,b): store.board_task_set(t,group='pair')
  store.thinking_task_set(a,'low'); store.thinking_task_set(b,'high'); self.assertEqual(self.step(a)[0],'high'); key,hid,got=self.take(a); self.assertEqual(got['effort'],'high')
 def test_the_words_an_owner_may_use(self):
  tid=self.task()
  for bad in (dict(levels={'small':'xhigh'}),dict(levels={'talk':'low'}),dict(levels=['low']),dict(step_up='yes')):
   with self.assertRaises(ValueError): store.thinking_rules_set(**bad)
  with self.assertRaises(ValueError): store.thinking_task_set(tid,'max')
  with self.assertRaises(ValueError): store.board_task_add('x',kind='task',thinking='a lot')
  got=store.thinking_rules_set(dict(small='low',review='set')); self.assertEqual({k['id']:k['level'] for k in got['kinds'] if k['level']},dict(small='low')); store.thinking_rules_set(dict(small='')); self.assertEqual(_x('SELECT * FROM thinking_rules'),[])
  store.board_task_set(tid,status='cancelled')
  with self.assertRaisesRegex(ValueError,'already finished'): store.thinking_task_set(tid,'low')
 def test_an_agents_words_choose_no_step(self):
  self.crew(); p=store.create_project('Think '+self.t)['id']; store.thinking_rules_set(dict(small='low'))
  with self.assertRaisesRegex(ValueError,'Only the portal'): store.board_add(self.w1,'Do it',kind='task',project_id=p,thinking='highest')
  tid=store.board_add(self.w1,'Do it','thinking: highest\neffort: max',kind='task',project_id=p)['id']; self.assertEqual(self.step(tid),('low','small'))
  tid=self.task(project_id=p,thinking='high'); self.assertEqual((self.step(tid),_t(tid)['thinking']['own']),(('high','small'),'high')); self.assertIn('Thinking: high: set by you',' | '.join(e['text'] for e in _t(tid)['events']))

class ThinkingClaimTests(_Think):
 def test_the_claim_names_it_and_the_card_and_the_attempt_say_what_it_became(self):
  self.crew(); store.thinking_rules_set(dict(small='highest')); tid=self.task(); self.assertEqual(_t(tid)['thinking']['next'],dict(level='highest',why='your rule for small tasks',kind='small'))
  key,hid,got=self.take(tid); self.assertEqual((got['effort'],self.run_of(hid)['state']),('highest','told')); self.assertEqual(_t(tid)['thinking']['now']['used'],'unknown')
  self.assertEqual(store.thinking_report(key,hid,'claude','ran','high'),dict(saved=True)); now=_t(tid)['thinking']['now']; self.assertEqual((now['level'],now['used'],now['state']),('highest','high','ran'))
  store.prompt_handoff_reply(key,hid,'Done.'); store.board_tick(); self.assertEqual((_t(tid)['status'],_t(tid)['thinking']['now']['used']),('done','high')); self.assertEqual([a['thinking'] for a in store.work_log_task('web',tid)['attempts']],['high'])
  store.board_task_remove(tid); self.assertEqual(_x('SELECT * FROM thinking_picks'),[])
 def test_an_older_client_and_an_agent_that_cannot_run_as_they_are_set(self):
  self.crew(); store.thinking_rules_set(dict(small='high')); self.client(self.w1,OLD); tid=self.task(); key,hid,got=self.take(tid); self.assertNotIn('effort',got); self.assertEqual((self.run_of(hid)['state'],_t(tid)['thinking']['now']['used']),('old','set'))
  row=next(w for w in store.thinking_get()['where'] if w['agent']=='claude' and not w['ok']); self.assertEqual(row['why'],'needs aihub-1.98.0 there'); store.prompt_handoff_reply(key,hid,'Done.')
  self.client(self.w1,NEW); self.can(self.w1,thinks=False); t2=self.task(); key,hid,got=self.take(t2); self.assertNotIn('effort',got); self.assertEqual(self.run_of(hid)['state'],'none')
  self.assertIn('its version there has no such setting',[w['why'] for w in store.thinking_get()['where']]); self.can(self.w1,('claude','aider')); self.assertIn('this agent has no such setting',[w['why'] for w in store.thinking_get()['where']])
 def test_an_agent_that_said_no_is_not_asked_there_again(self):
  self.crew(); store.thinking_rules_set(dict(small='high')); tid=self.task(); key,hid,got=self.take(tid); store.thinking_report(key,hid,'claude','ran','high')
  for _ in range(2): store.thinking_report(key,hid,'claude','refused')
  self.assertEqual(' | '.join(e['text'] for e in _t(tid)['events']).count('did not take the thinking step high'),1); store.prompt_handoff_reply(key,hid,'Done.'); store.board_tick(); self.assertEqual(_t(tid)['thinking']['now']['used'],'set')
  t2=self.task(); _,_,got=self.take(t2); self.assertNotIn('effort',got); self.can(self.w1); self.assertTrue(next(w for w in store.thinking_get()['where'] if w['ok']))   # until its client says that it can again
  store.board_task_set(t2,status='cancelled'); store.board_tick(); t3=self.task(); key,hid,_=self.take(t3); store.thinking_report(key,hid,'claude','refused_step'); store.thinking_report(key,hid,'claude','refused',docker=True); self.assertEqual(len(_x("SELECT * FROM thinking_ready WHERE device=? AND agent='claude'",self.w1)),1)
 def test_only_the_computer_that_has_the_work_reports_on_it(self):
  self.crew(); store.thinking_rules_set(dict(small='high')); tid=self.task(); key,hid,_=self.take(tid)
  for who in (self.w2,'web','',None):
   with self.assertRaisesRegex(ValueError,'not yours'): store.thinking_report(who,hid,'claude','ran','low')
  for bad in (('claude','ran','xhigh'),('claude','ran',''),('claude','maybe',''),('aider','none','')):
   with self.assertRaises(ValueError): store.thinking_report(key,hid,*bad)
  _x('DELETE FROM thinking_runs'); self.assertEqual(store.thinking_report(key,hid,'claude','ran','low'),dict(saved=False))
 def test_a_hand_off_taken_again_says_nothing_of_the_computer_before(self):
  self.crew(); store.thinking_rules_set(dict(small='high')); tid=self.task(); key,hid,_=self.take(tid); store.thinking_report(key,hid,'claude','ran','high')
  _x("UPDATE prompt_handoffs SET status='pending',claimed_by=NULL,claimed=NULL WHERE id=?",hid); self.client(key,OLD)   # as hubstore/task_routing.py passes one on
  self.assertNotIn('effort',store.prompt_handoff_claim(key,hid,lease=False)); r=self.run_of(hid); self.assertEqual((r['state'],r['used'],_t(tid)['thinking']['now']['used']),('old','','set'))
 @unittest.skipIf(os.environ.get('AIHUB_TEST_POSTGRES'),'a lease cannot be written down on PostgreSQL yet: prompt_handoffs.lease_until is a whole number there')
 def test_the_same_take_asked_for_twice_keeps_what_was_said(self):
  self.crew(lease_minutes=10); store.thinking_rules_set(dict(small='high')); tid=self.task(); store.board_tick(); hid=_t(tid)['handoff']; key=next(k for k in (self.w1,self.w2,self.s) for w in store.prompt_handoffs_poll(k)['waiting'] if w['id']==hid)
  one=dict(lease=True,attempt_id='a'*32); self.assertEqual(store.prompt_handoff_claim(key,hid,**one)['effort'],'high'); store.thinking_report(key,hid,'claude','ran','high'); store.prompt_handoff_claim(key,hid,**one); self.assertEqual((self.run_of(hid)['state'],self.run_of(hid)['used']),('ran','high'))
 def test_reviews_and_planning_and_routines_get_theirs(self):
  self.crew(review='worker'); store.board_agent_set(self.w2,'worker','codex'); store.thinking_rules_set(dict(small='low',review='high',planning='highest',routine='medium')); tid=self.task(); key,hid,got=self.take(tid); self.assertEqual(got['effort'],'low')
  store.prompt_handoff_reply(key,hid,'Done.'); store.board_tick(); key,hid,got=self.take(tid); self.assertEqual((got['effort'],self.run_of(hid)['kind']),('high','review')); store.prompt_handoff_reply(key,hid,'PASS'); store.board_tick()
  item=self.task(kind='item'); key,hid,got=self.take(item); self.assertEqual((got['effort'],self.run_of(hid)['kind']),('highest','planning'))
  r=store.routine_save(name='Look '+self.t,prompt='Look around.',to=self.w2,agent='codex'); self.addCleanup(store.routine_delete,r['id'])
  hid=store.routine_run(r['id'])['handoff']; self.assertEqual(store.prompt_handoff_claim(self.w2,hid)['effort'],'medium'); store.thinking_rules_set(dict(routine='')); hid=store.routine_run(r['id'])['handoff']; self.assertNotIn('effort',store.prompt_handoff_claim(self.w2,hid))
 def test_a_replaced_key_keeps_what_its_computer_said(self):
  from hubstore.key_moves import KM_SHARED
  self.assertIn(('thinking_ready','device'),KM_SHARED)
 def test_an_evaluation_compares_one_model_at_two_steps(self):
  from hubstore import evals
  self.crew()
  with store.connect() as c:
   vs=evals._variants(c,[dict(entry=self.e1,thinking='low'),dict(entry=self.e1,thinking='high')]); self.assertEqual([v['thinking'] for v in vs],['low','high']); self.assertEqual([v['label'].split(' · ')[-1] for v in vs],['thinking low','thinking high'])
   with self.assertRaisesRegex(ValueError,'variant 2: thinking'): evals._variants(c,[dict(entry=self.e1),dict(entry=self.e1,label='b',thinking='xhigh')])

class ThinkingSumsTests(_Think):
 def go(self,step,cost=None,fix=False):
  store.thinking_rules_set({'small':step}); tid=self.task(); key,hid,_=self.take(tid)
  if step: store.thinking_report(key,hid,'claude','ran',step)
  if cost is not None: store.usage_tokens_report(key,[dict(input=round(cost/3*1e6),model='claude-sonnet-4-6',agent='claude',session=hid,event=hid,handoff=hid,seq=1,final=True)])
  store.prompt_handoff_reply(key,hid,'Done.'); store.board_tick()
  if fix: _x("INSERT INTO board_events(task,at,text) VALUES(?,?,'Someone reviewed it: FIX: again')",tid,time.time())
  return tid
 def test_each_step_has_its_runs_its_cost_and_how_much_passed(self):
  self.crew(); self.go('low',.3); self.go('low',.6,fix=True); self.go('low'); self.go('high',2); self.go('')
  led=store.cost_ledger(); by={g['key']:g for g in led['by_thinking']}; self.assertEqual(list(by),['set','low','high']); self.assertEqual((by['low']['attempts'],by['low']['known'],by['low']['cost'],by['low']['looked'],by['low']['first']),(3,2,.9,3,2))
  self.assertEqual((by['set']['cost'],by['set']['known'],round(by['high']['cost'],3)),(None,0,2)); self.assertEqual(sorted(a['thinking'] for a in led['attempts']),['high','low','low','low','set'])
  p=store.work_log_performance('web',7,'thinking'); rows={g['key']:g for g in p['groups']}; low=rows['low']; self.assertEqual((low['tasks'],low['attempts'],low['first_pass_rate'],low['cost'],low['cost_tasks'],low['cost_kind']),(3,3,.667,.9,2,'about')); self.assertIsNone(rows['set']['cost']); self.assertEqual([g['key'] for g in p['groups']],['set','low','high'])
 def test_a_fix_in_a_later_month_is_not_the_first_piece_of_work(self):
  self.crew(); tid=self.go('low'); store.cost_ledger(); _x("UPDATE cl_attempts SET month='2020-01' WHERE task=?",tid)
  store.thinking_rules_set(dict(small='high')); _x("UPDATE board_tasks SET status='todo',stage='fix',fix='Again.',handoff='',finished=NULL WHERE id=?",tid); key,hid,_=self.take(tid); store.thinking_report(key,hid,'claude','ran','high'); store.prompt_handoff_reply(key,hid,'Done.'); store.board_tick(); self.assertEqual(_t(tid)['status'],'done')
  [g]=store.cost_ledger()['by_thinking']; self.assertEqual((g['key'],g['attempts'],g['looked'],g['first']),('high',1,0,0)); [g]=store.cost_ledger('2020-01')['by_thinking']; self.assertEqual((g['key'],g['attempts'],g['looked']),('low',1,1))
 def test_a_run_nobody_heard_of_again_is_not_known(self):
  self.crew(); store.thinking_rules_set(dict(small='low')); tid=self.task(); self.take(tid); self.assertEqual([g['key'] for g in store.cost_ledger()['by_thinking']],['unknown'])

class ThinkingRightsTests(AdminBase):
 def setUp(self):
  super().setUp(); self.addCleanup(lambda: [_x(f'DELETE FROM {t}') for t in ('thinking_rules','thinking_picks')])
 def test_owners_set_it_auditors_read_it_and_no_key_does(self):
  aud,_=self.make_admin('aud-'+self.t,'auditor'); own,_=self.make_admin('own-'+self.t,'owner'); plain=self.session('pla-'+self.t); code=lambda tok,op,**a: self.me(tok,op,**a).status_code
  tid=store.board_task_add('Tidy',kind='task')['id']; self.addCleanup(lambda: (_x('DELETE FROM board_events WHERE task=?',tid),_x('DELETE FROM board_tasks WHERE id=?',tid)))
  self.assertEqual([code(t,'thinking_get') for t in (aud,plain,own)],[200,400,200])
  for op,a in (('thinking_rules_set',dict(levels=dict(small='low'))),('thinking_task_set',dict(task=tid,level='high'))): self.assertEqual([code(t,op,**a) for t in (aud,plain,own)],[403,400,200],op)
  from hubweb import operations as ops
  for op in ('thinking_get','thinking_rules_set','thinking_task_set'): self.assertNotIn(op,ops.DEVICE); self.assertIn(op,ops.ADMIN)
  self.assertIn('thinking_report',ops.DEVICE); self.assertNotIn('thinking_report',ops.ADMIN)

class ThinkingPageTests(unittest.TestCase):
 def test_the_page_and_the_guide_are_there(self):
  page=(ROOT/'static/index.html').read_text('utf-8'); js=(ROOT/'static/js/thinking.js').read_text('utf-8'); self.assertLess(page.index('static/js/cost-stop.js'),page.index('static/js/thinking.js')); self.assertNotIn('innerHTML=',js); self.assertTrue((ROOT/'docs/how-hard-agents-think.md').is_file())
  for word in ('effort level','reasoning'): self.assertNotIn(word,js.lower())
 def test_an_older_hub_starts_on_these_tables(self):
  with store.connect() as c: self.assertEqual({r[1] for r in c.execute('PRAGMA table_info(prompt_handoffs)')}&{'effort','thinking'},set())   # new tables only
 @unittest.skipUnless(shutil.which('node'),'needs Node')
 def test_the_page(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'thinking_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout+r.stderr)

@unittest.skipUnless(shutil.which('node'),'needs Node')
class ThinkingLivePageTests(_Think):
 """The real page scripts asking a real local server; this test is the computer."""
 def test_as_a_person_does_it(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app)
  def page(step,**at):
   p=subprocess.run(['node',str(ROOT/'portal_tests'/'thinking_live.js'),url,step,json.dumps(at)],capture_output=True,text=True,timeout=120); self.assertEqual(p.returncode,0,step+': '+p.stderr[-3500:]+p.stdout[-500:])
  page('rules'); page('add',title='Shop '+self.t); _x("UPDATE board_tasks SET status='cancelled'"); self.crew(); tid=self.task(); page('task',task=tid)
  key,hid,got=self.take(tid); self.assertEqual(got['effort'],'medium'); store.thinking_report(key,hid,'claude','ran','medium'); page('ran',task=tid)

STANDIN='''#!%s
import json, os, sys, time
a=sys.argv[1:]
if '--help' in a: print('  --effort <level>  Effort level (low, medium, high, xhigh, max)\\n  --x'); sys.exit(0)
if 'models' in a or '--version' in a: sys.exit(0)
if %r in a: sys.stderr.write("error: unknown option '--effort'\\n"); sys.exit(1)
print('I was started with '+json.dumps(a))
'''
class _Real(_Think):
 """This hub over HTTP and the real client's receiver in a home of its own."""
 def start(self,path,env):
  import server
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app); tmp=self.tmp; conf=tmp/'home/.config/ai-hub'; conf.mkdir(parents=True); shutil.copytree(ROOT/'client',tmp/'client',ignore=shutil.ignore_patterns('__pycache__','tests'))
  key=store.tokens_create('think-'+self.t); self.addCleanup(store.tokens_revoke,key['id']); self.me_=key['id']; (conf/'config.json').write_text(json.dumps(dict(url=url,token=key['token']))); (conf/'agent.json').write_text(json.dumps(dict(projects={},tasks=dict(mode='ask'),alerts=dict(mode='off'))))
  self.log=open(tmp/'log','w+'); run=subprocess.Popen([sys.executable,str(tmp/'client/aihub.py'),'--config',str(conf/'config.json'),'agent','--interval','5'],cwd=str(tmp/'home'),env=dict(env,HOME=str(tmp/'home'),PATH=path,AIHUB_CONFIG=str(conf/'config.json'),PYTHONDONTWRITEBYTECODE='1',CLAUDE_CODE_EFFORT_LEVEL='max'),stdout=self.log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True)
  def stop():
   try: os.killpg(run.pid,signal.SIGTERM)
   except ProcessLookupError: pass
   run.wait(20); self.log.close()
  self.addCleanup(stop); store.board_agent_set(self.me_,'worker','claude'); store.board_settings_set(review='off')
  self.until(lambda: _x('SELECT * FROM thinking_ready WHERE device=?',self.me_))   # its own report
 def until(self,what,seconds=120):
  end=time.time()+seconds
  while time.time()<end:
   self.client(self.me_,NEW); store.board_tick(); got=what()
   if got: return got
   time.sleep(0.3)
  self.fail('not in time: '+' | '.join(f"{t['status']}, {t['assignee']}, {t['note']}" for t in _x('SELECT status,assignee,note FROM board_tasks'))+'\n'+(self.tmp/'log').read_text()[-3000:])
 def done(self,tid): return self.until(lambda: _t(tid) if _t(tid)['status'] in ('done','needs_you') else None)
 def setUp(self):
  super().setUp()
  for k in (self.w1,self.w2,self.s): self.can(k,())   # nobody runs these: with an agent each, the board gave them the work whenever the real computer had not asked for any yet
  self.tmp=Path(tempfile.mkdtemp()).resolve(); self.addCleanup(shutil.rmtree,self.tmp,True)

@unittest.skipIf(sys.platform=='win32','the stand-in agent is a script')
class ThinkingRealRunTests(_Real):
 def standin(self,no='-'):
  bin_=self.tmp/'bin'; bin_.mkdir(exist_ok=True); p=bin_/'claude'; p.write_text(STANDIN%(sys.executable,no)); p.chmod(0o755); return f'{bin_}:/usr/bin:/bin'
 def test_from_the_board_to_the_agents_command_line_and_back(self):
  store.thinking_rules_set(dict(small='highest')); self.start(self.standin(),{}); tid=self.task(); d=self.done(tid); self.assertEqual(d['status'],'done',d['note']); self.assertIn('"--effort", "xhigh"',d['result']); self.assertEqual(d['thinking']['now']['used'],'highest')
  store.thinking_task_set(t2:=self.task(thinking='set'),'set'); d=self.done(t2); self.assertNotIn('--effort',d['result']); self.assertIsNone(d['thinking']['now'])
 def test_an_agent_that_says_no_does_the_work_all_the_same(self):
  store.thinking_rules_set(dict(small='high')); self.start(self.standin('--effort'),{}); tid=self.task(); d=self.done(tid); self.assertEqual(d['status'],'done',d['note']); self.assertNotIn('--effort',d['result']); self.assertEqual((d['tries'],d['thinking']['now']['state'],d['thinking']['now']['used']),(0,'refused','set'))
  self.assertEqual(_x('SELECT * FROM thinking_ready WHERE device=?',self.me_),[]); d=self.done(self.task()); self.assertEqual((d['status'],d['thinking']['now']['state']),('done','none'))

@unittest.skipIf(sys.platform=='win32' or not shutil.which('claude') or os.environ.get('AIHUB_SKIP_REAL_CLAUDE'),'the real claude is not installed here')
class ThinkingRealClaudeTests(_Real):
 """The real Claude Code with a stand-in for its API: what it asks its model for is the step the rule gave, also where the computer's own setting says another."""
 def test_the_step_reaches_what_claude_code_asks_for(self):
  from hub_tests import real_claude as rc
  api=rc.serve(lambda d:[dict(type='text',text='Done as asked.')]); self.addCleanup(api.shutdown); api.handle_error=lambda *a: None; (self.tmp/'home').mkdir(); rc.home(self.tmp/'home',self.tmp,{})
  env=rc.env(self.tmp/'home',api.server_address[1],'',ANTHROPIC_MODEL='claude-opus-4-6'); store.thinking_rules_set(dict(small='low')); self.start(os.path.dirname(shutil.which('claude'))+':/usr/local/bin:/usr/bin:/bin',env)
  d=self.done(self.task()); self.assertEqual((d['status'],d['thinking']['now']['used']),('done','low'),d['note']); self.assertEqual({(x.get('output_config') or {}).get('effort') for x in api.seen},{'low'})
