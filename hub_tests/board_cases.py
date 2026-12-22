"""The agent board (hub 1.61.0, hubstore/board.py): tasks handed to a roster of worker and supervisor agents as quick tasks, review and fixes,
check-ins, usage left, the task controller that breaks products into tasks (an API stub here: never a real model), agents' last results and the
owner's reply to one, and the model a quick task asks for. Hub 1.62.0: the leader and its fallback (a local model, an API, or the usually-on
computer that has the agent), preference then availability and uptime. Hub 1.64.0: the agents and models each computer reports
(hubstore/agent_catalog.py), a leader or a worker picked from them, and a roster entry that any computer with its agent and model may take.
Hub 1.76.0: board work goes out to run in the background unless the owner turned asking on (BoardBackgroundTests)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hubstore import board as _board
from hubstore import prompt_handoffs as _ph
from hubstore import task_routing
from hubweb import operations
from hub_tests.teamwork_users_cases import single
__all__=['BoardTests','BoardRoundFiveTests','BoardOrderAndReviewTests','BoardBackgroundTests','BoardItemTests','BoardControllerTests','BoardLeaderTests','BoardAgentCatalogTests','BoardRulesTests','AgentResultsTests','HandoffModelTests','BoardMcpTests','BoardSkillsEgressTests','BoardSettingsMidRunTests','BoardFailoverTests']

def _clear():
 """Every test shares one database: the board starts empty, with its default settings."""
 with store.connect() as c:
  for t in ('board_tasks','board_events','board_agents','usage_levels','board_ranks','board_uptime','agent_models','board_ask','board_replies','usage_reports','board_repeating','board_paused','board_places','board_groups','board_settings_changes','board_takeovers'): c.execute(f'DELETE FROM {t}')   # 1.81.0: an agent out of usage counts for its kind
  c.execute("DELETE FROM meta WHERE key IN ('board','board_key','board_key_fallback','agents_stop')")
 _board._UPTIME_LAST[0]=0
def _listen(*keys):
 for k in keys: store.prompt_handoffs_poll(k)   # a receiver asking for tasks: it is listening now
def _task(key):
 """The one board quick task waiting for this key: (handoff id, prompt, agent, model)."""
 rows=[w for w in store.prompt_handoffs_poll(key)['waiting'] if w['from_device']=='web' and w['prompt'].startswith('# ')]
 assert len(rows)==1,rows
 return rows[0]['id'],rows[0]['prompt'],rows[0]['agent'],rows[0]['model']
def _answer(key,text,failed=False):
 hid,_,_,_=_task(key); store.prompt_handoff_reply(key,hid,text,failed)
def _t(id): return store.board_task_get('web',id)

class _Base(unittest.TestCase):
 def setUp(self):
  _clear(); self.addCleanup(_clear); self.t=tag()
  self.w1,self.w2,self.s=(store.tokens_create(f'{n} {self.t}')['id'] for n in ('Worker one','Worker two','Supervisor'))
  _listen(self.w1,self.w2,self.s)
 def roster(self,review='worker'):
  self.e1=store.board_agent_set(self.w1,'worker','opencode','deepseek flash free')['id']
  self.e2=store.board_agent_set(self.w2,'worker','codex')['id']
  self.es=store.board_agent_set(self.s,'strong','claude','opus')['id']
  store.board_settings_set(review=review)

class BoardRoundFiveTests(_Base):
 """Hub 1.81.0: an agent out of usage counts for its kind (every computer on a hub for one person, that person's computers on a hub for more
 than one), usage_limit_hit from the agent that picks up, the owner's reply from a task's pop-up, and the project a board task carries."""
 def codex_roster(self,review='off'):
  self.e1=store.board_agent_set(self.w1,'worker','codex')['id']; self.e2=store.board_agent_set(self.w2,'worker','codex')['id']
  self.es=store.board_agent_set(self.s,'strong','claude','opus')['id']; store.board_settings_set(review=review)
 def test_out_of_usage_on_one_computer_counts_on_every_computer_for_one_person(self):
  self.codex_roster(); store.board_settings_set(failover=False)   # 1.117.0: else the supervisor takes over (BoardFailoverTests)
  got=store.usage_limit_hit(self.w1,'codex',resets_at=time.time()+3600)
  self.assertTrue(got['saved']); self.assertIn('codex counts as out of usage on every computer and app on this hub until ',got['counts'])
  t=store.board_task_add('Write docs','',kind='task'); store.board_tick()
  got=_t(t['id']); self.assertEqual(got['status'],'todo'); self.assertIn('out of usage',got['note'])   # the other codex is out too
  with store.connect() as c: self.assertEqual(task_routing.spent_scopes(c)[self.w1],'counts on every computer and app')
  self.assertEqual([r['counts'] for r in store.usage_list() if r['device']==self.w1],['counts on every computer and app'])
  store.routing_set(options={'usage_per_computer':True}); self.addCleanup(store.routing_set,options={'usage_per_computer':False})
  store.board_tick(); self.assertEqual((_t(t['id'])['status'],_t(t['id'])['assignee']),('underway',self.e2))   # a plan per computer
  with store.connect() as c: self.assertEqual(task_routing.spent_scopes(c)[self.w1],'counts on this computer only')
  self.assertIn('on this computer only',store.usage_limit_hit(self.w1,'codex')['counts'])
 def test_on_a_hub_for_more_than_one_person_it_counts_on_that_persons_computers(self):
  store.hub_mode_set('multi'); self.addCleanup(single)
  sam=store.person_add('Sam '+self.t,'member'); mia=store.person_add('Mia '+self.t,'member')
  s1,s2=(store.tokens_create(f'Sam {n} {self.t}',sam['id'])['id'] for n in ('laptop','desktop')); m1=store.tokens_create('Mia laptop '+self.t,mia['id'])['id']
  self.assertIn('codex counts as out of usage on every computer and app of yours (not on other people',store.usage_limit_hit(s1,'codex')['counts'])
  with store.connect() as c: xs={x['id']:x for x in task_routing._receivers(c,time.time(),task_routing._ropts(c))}; where=task_routing.spent_scopes(c)
  self.assertEqual([('codex' in xs[k]['spent']) for k in (s1,s2,m1,self.w1)],[True,True,False,False])   # Sam's, not Mia's or the owner's
  self.assertEqual(where[s1],f"counts on Sam {self.t}'s computers and apps")
  store.usage_limit_hit(self.w1,'claude',resets_at=time.time()+600)
  with store.connect() as c: xs={x['id']:x for x in task_routing._receivers(c,time.time(),task_routing._ropts(c))}; where=task_routing.spent_scopes(c)
  self.assertEqual([('claude' in xs[k]['spent']) for k in (self.w1,self.w2,s1,m1)],[True,True,False,False])
  self.assertEqual(where[self.w1],"counts on the owner's computers and apps")
  self.assertNotIn('usage_list',operations.DEVICE); self.assertIn('usage_limit_hit',operations.DEVICE)   # only admins see the reports
 def test_usage_limit_hit_checks_what_it_is_told(self):
  with self.assertRaisesRegex(ValueError,'computer or app key'): store.usage_limit_hit('web','codex')
  with self.assertRaisesRegex(ValueError,'agent: the short name'): store.usage_limit_hit(self.w1,'no such agent!')
  with self.assertRaisesRegex(ValueError,'resets_at'): store.usage_limit_hit(self.w1,'codex',resets_at=True)
  self.assertEqual(store.usage_limit_hit(self.w1,'codex',resets_at=time.time()-60)['saved'],False)   # it reset already
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM usage_reports WHERE device=?',(self.w1,)).fetchone())
  self.assertTrue(store.usage_limit_hit(self.w1,'codex',meters={'five_hour':0})['saved'])
 def test_the_owner_replies_from_the_pop_up(self):
  self.codex_roster()
  t=store.board_task_add('Write docs','',kind='task'); store.board_tick(); _task(self.w1)
  got=store.board_task_reply(t['id'],'Use tabs, not spaces')
  self.assertTrue(got['queued']); self.assertEqual([r['message'] for r in got['replies']],['Use tabs, not spaces'])   # its work is out: it waits
  _answer(self.w1,'Wrote the docs'); store.board_tick(); store.board_tick()
  _,prompt,_,_=_task(self.w1); self.assertIn('Use tabs, not spaces',prompt); self.assertIn('Wrote the docs',prompt)   # back to the agent that did it
  self.assertEqual(_t(t['id'])['replies'],[])
  _answer(self.w1,'Now with tabs'); store.board_tick()
  self.assertEqual(_t(t['id'])['status'],'done')
  got=store.board_task_reply(t['id'],'One more: add an example')
  self.assertFalse(got['queued']); self.assertEqual((got['status'],got['stage']),('todo','fix'))
  store.board_tick(); _,prompt,_,_=_task(self.w1); self.assertIn('One more: add an example',prompt)
  self.assertIn('You replied: One more: add an example',' '.join(e['text'] for e in _t(t['id'])['events']))
  with self.assertRaisesRegex(ValueError,'message: what to tell the agent'): store.board_task_reply(t['id'],'   ')
  u=store.board_task_add('Never mind','',kind='task'); store.board_task_set(u['id'],status='cancelled')
  with self.assertRaisesRegex(ValueError,'cancelled'): store.board_task_reply(u['id'],'Please do it')
  self.assertIn('board_task_reply',operations.ADMIN); self.assertNotIn('board_task_reply',operations.DEVICE)
 def test_a_board_task_carries_its_project_and_the_patch_way_to_save(self):
  self.codex_roster()
  p=store.create_project('Board '+self.t)['id']
  store.board_task_add('Fix the readme','',project_id=p,kind='task'); store.board_tick()
  w=[w for w in store.prompt_handoffs_poll(self.w1)['waiting'] if w['from_device']=='web']
  self.assertEqual(len(w),1); self.assertEqual(w[0]['project'],p)
  self.assertIn(f'AI Hub project id {p}',w[0]['prompt']); self.assertIn('hub-changes.patch',w[0]['prompt']); self.assertIn('hub-changes.json',w[0]['prompt'])
  with self.assertRaisesRegex(ValueError,'Only the portal'): store.prompt_handoff_create(self.w2,'hello',self.w1,project=p)
  with self.assertRaisesRegex(ValueError,'No such project'): store.prompt_handoff_create('web','hello',self.w1,project='nope-'+self.t)

class BoardTests(_Base):
 def test_worker_fallback_settings(self):
  # hub 1.120.0, reworked in 1.139.0: one fallback chain by provider (Settings, Infrastructure, OpenCode workers)
  from hubstore import environments as env
  F,M,G,X,S,O='deeprelay/deepseek-v4.1-flash','vibe/mistral-large-4','vibe/glm-5.3','codex/default','claude/sonnet','claude/opus'
  old=env.environment_defaults(); self.addCleanup(env.environment_defaults_set,old)
  self.assertEqual(env.fallback_plan(env.FALLBACK),dict(on='provider',chains={M:[F],G:[F]},steps=[[F]],providers=env.PROVIDER_OF))
  self.assertEqual(env.PROVIDER_OF[M],env.PROVIDER_OF[G])   # Mistral Large 4 and GLM 5.3 are one provider (Vibe Bridge)
  self.assertEqual([p['id'] for p in old['fallback_catalog']],['deeprelay','mistral','codex','claude'])
  for bad in (dict(fallback_on='always'),dict(fallback_steps=[[G],[M]]),dict(fallback_steps=[['gpt-5']]),dict(fallback_steps=[[M,F],[X]]),
              dict(fallback_steps=[[F],[F]]),dict(fallback_steps=[[F],[X],[S],[M],[O]]),dict(fallback_steps=[[]]),dict(fallback_steps='x'),
              dict(fallback_steps=[[S],[O]])):
   with self.assertRaises(ValueError,msg=bad): env.environment_defaults_set(dict(old,**bad))
  with self.assertRaises(ValueError): env.environment_defaults_set({k:v for k,v in old.items() if k!='fallback_steps'})
  policy=env.environment_defaults_set(dict(old,fallback_on='any',fallback_steps=[[M],' codex/default',[S,O,F]]))
  self.assertEqual(policy['fallback_steps'],[[M],[X],[S,O,F]])
  plan=env.fallback_plan(policy)
  self.assertEqual((plan['on'],plan['steps']),('any',[[M],[X],[S,O,F]]))
  self.assertEqual(plan['chains'],{F:[M],M:[F],G:[F]})   # for receivers older than client aihub-1.68.0: OpenCode models only
  # an older portal that sends no fallback settings leaves them as they are
  self.assertEqual(env.environment_defaults_set({k:policy[k] for k in (*env.DEFAULTS,*env.STACK,*env.EXECUTION)}),policy)
  # a portal page opened before 1.139.0 sends 1.120.0's per-model chains: they become one chain, one step per provider
  base={k:policy[k] for k in (*env.DEFAULTS,*env.STACK,*env.EXECUTION)}
  mid=env.environment_defaults_set(dict(base,fallback_on='provider',fallback_flash=M,fallback_mistral=G+','+F,fallback_glm=F))
  self.assertEqual(mid['fallback_steps'],[[G],[F]])
  with self.assertRaises(ValueError): env.environment_defaults_set(dict(base,fallback_on='provider',fallback_flash=M))
  self.assertEqual(env.fallback_plan(dict(policy,fallback_on='off')),dict(on='off',chains={},steps=[],providers=env.PROVIDER_OF))
  with env.connect() as c:
   self.assertEqual(env.describe(c,'no-such-project-'+self.t)['fallback']['steps'],[[G],[F]])
   # a hub that only has 1.120.0's row (no saved chain yet) reads its chain from it
   c.execute('DELETE FROM dev_fallback_steps')
   c.execute("INSERT OR REPLACE INTO dev_fallback VALUES(1,'provider','',?,?)",(F,F))
   self.assertEqual(env.defaults(c)['fallback_steps'],[[F]])
  self.assertEqual(env.environment_defaults_set(dict(policy,fallback_steps=[]))['fallback_steps'],[])
 def test_stack_settings(self):
  from hubstore import environments as env, worker_status
  old=env.environment_defaults()
  self.addCleanup(env.environment_defaults_set,old)
  with self.assertRaises(ValueError): env.environment_defaults_set(dict(old,review_floor='bypass'))
  with self.assertRaises(ValueError): env.environment_defaults_set(dict(old,allow_repair='yes'))
  for limit in (True,0,501):
   with self.assertRaises(ValueError): env.environment_defaults_set(dict(old,request_limit=limit))
  policy=env.environment_defaults_set(dict(old,escalate=True,request_limit=8,medium='vibe/glm-5.3'))
  self.assertEqual(env.environment_defaults_set({k:old[k] for k in env.DEFAULTS}),policy)
  task=dict(size='small',stage='work',tries=0,attempts=0)
  self.assertEqual(env.worker_tier(task,policy),'low')
  self.assertEqual(env.worker_tier(dict(task,tries=1),policy),'medium')
  self.assertEqual(env.worker_tier(dict(task,attempts=1),policy),'medium')
  self.assertEqual(env.worker_tier(dict(task,tries=1),dict(policy,escalate=False)),'low')
  report=dict(ready=True,reason='ready',profiles=['base'],cpus=2,memory_mb=512,
              containers=dict(build=1,gateway=2,opencode=3,private='ignored'))
  self.assertEqual(worker_status._validated(report)['containers'],dict(build=1,gateway=2,opencode=3))
  report['containers']['build']=-1
  self.assertNotIn('containers',worker_status._validated(report))
  report=dict(report,opencode_stack=True,worker_image=dict(tools=1,wanted=2,up_to_date=False,private='ignored'))   # hub 1.130.0
  self.assertEqual(worker_status._validated(report)['worker_image'],dict(tools=1,wanted=2,up_to_date=False))
  self.assertNotIn('worker_image',worker_status._validated(dict(report,worker_image=dict(tools='1',wanted=2,up_to_date=False))))
  self.assertNotIn('worker_image',worker_status._validated(dict(report,opencode_stack=False)))

 def _claim_work(self,project_id='',**options):
  self.roster(review='off')
  tid=store.board_task_add('Build a report',kind='task',project_id=project_id)['id']
  store.board_tick()
  hid,_,_,_=_task(self.w1)
  return tid,store.prompt_handoff_claim(self.w1,hid,**options)
 def test_new_revision_omits_old_draft(self):
  store.board_settings_set(lease_minutes=3)
  project=store.create_project('Changed '+self.t)['id']
  tid,claim=self._claim_work(project_id=project,lease=True,attempt_id='c'*32)
  store.prompt_handoff_report(self.w1,claim['id'],'running',checkpoint=dict(revision=0,draft='prior'))
  store.patch_files(project,0,'New base',[dict(path='new.txt',content='new')])
  _listen(self.w2)
  store.board_tick(now=claim['claimed']+181)
  other=store.prompt_handoff_claim(self.w2,_task(self.w2)[0],lease=True,attempt_id='d'*32)
  self.assertNotIn('resume',other)

 def test_recovery_claim_receipt_and_retry_ceiling(self):
  store.board_settings_set(lease_minutes=3,worker_attempts=1,failover=False)   # 1.117.0: failover off, so its one try is the ceiling
  self.addCleanup(store.board_settings_set,worker_attempts=3,failover=True)
  project=store.create_project('Recovery '+self.t)['id']
  tid,claim=self._claim_work(project_id=project,lease=True,attempt_id='a'*32)
  hid=claim['id']
  self.assertTrue(claim['recovery_enabled'])
  replay=store.prompt_handoff_claim(self.w1,hid,lease=True,attempt_id='a'*32)
  self.assertEqual(replay['claimed'],claim['claimed'])
  with self.assertRaises(ValueError): store.prompt_handoff_claim(self.w1,hid,lease=True,attempt_id='b'*32)
  with self.assertRaises(ValueError): store.prompt_handoff_claim(self.w2,hid,lease=True,attempt_id='a'*32)
  for draft in [dict(revision=99,draft='stale'),dict(revision=0,draft='x'*32769)]:
   with self.assertRaises(ValueError): store.prompt_handoff_report(self.w1,hid,'running',checkpoint=draft)
  store.board_tick(now=claim['claimed']+181)
  self.assertEqual(_t(tid)['status'],'needs_you')
  with self.assertRaises(ValueError): store.prompt_handoff_claim(self.w1,hid,lease=True,attempt_id='a'*32)

 def test_heartbeat_extends_the_claim_then_another_worker_finishes_after_disconnect(self):
  store.board_settings_set(lease_minutes=3)
  project=store.create_project('Reassign '+self.t)['id']
  tid,claim=self._claim_work(project_id=project,lease=True)
  self.assertEqual(claim['lease_seconds'],180)
  hid=claim['id']; start=claim['claimed']
  with unittest.mock.patch.object(_ph.time,'time',return_value=start+120):
   with self.assertRaises(ValueError): store.prompt_handoff_report(self.w2,hid,'heartbeat')
   store.prompt_handoff_report(self.w1,hid,'heartbeat')
  store.board_tick(now=start+181)   # past the original deadline but not the renewal
  self.assertEqual(_t(tid)['handoff'],hid)
  with unittest.mock.patch.object(_ph.time,'time',return_value=start+301):
   # A dead attempt cannot revive itself between the deadline and the next board tick.
   with self.assertRaises(ValueError): store.prompt_handoff_report(self.w1,hid,'heartbeat')
   with self.assertRaises(ValueError): store.prompt_handoff_reply(self.w1,hid,'late result')
   _listen(self.w2)
   store.board_tick(now=start+301)
   second,_,_,_=_task(self.w2)
   self.assertNotEqual(hid,second)
   self.assertEqual(_t(tid)['handoff'],second)
   store.prompt_handoff_claim(self.w2,second,lease=True)
   with self.assertRaises(ValueError): store.prompt_handoff_report(self.w1,hid,'heartbeat')
   with self.assertRaises(ValueError): store.prompt_handoff_reply(self.w1,hid,'stale result')
   with self.assertRaisesRegex(ValueError,'lease'):
    store.patch_files(project,0,'Stale save',[{'path':'report.txt','content':'outdated'}],
                      event_id='task-'+hid,auth=self.w1)
   self.assertEqual(store.get_project(project)['revision'],0)
   store.prompt_handoff_reply(self.w2,second,'new result')
   store.board_tick()
   got=_t(tid)
   self.assertEqual((got['status'],got['result']),('done','new result'))
 def test_expiry_after_a_saved_patch_stops_for_review_instead_of_replaying(self):
  store.board_settings_set(lease_minutes=3)
  project=store.create_project('Lease '+self.t)['id']
  tid,claim=self._claim_work(project_id=project,lease=True)
  hid=claim['id']
  store.patch_files(project,0,'Saved report',[{'path':'report.txt','content':'complete'}],
                    event_id='task-'+hid,auth=self.w1)
  with unittest.mock.patch.object(_ph.time,'time',return_value=claim['claimed']+181):
   _listen(self.w2)
   store.board_tick()
   store.board_tick()
   got=_t(tid)
   self.assertEqual((got['status'],got['handoff']),('needs_you',''))
   self.assertEqual(store.get_project(project)['revision'],1)
   self.assertFalse([w for w in store.prompt_handoffs_poll(self.w2)['waiting'] if w.get('project')==project])
 def test_worker_saves_through_the_bridge_are_fenced_by_the_lease(self):
  # hub 1.103.1: a save the worker agent makes itself (tagged worker-<handoff>/<n> by the client's MCP bridge) stops at its time limit.
  store.board_settings_set(lease_minutes=3)
  project=store.create_project('Worker save '+self.t)['id']
  tid,claim=self._claim_work(project_id=project,lease=True)
  hid=claim['id']
  first=store.patch_files(project,0,'Own save',[{'path':'a.txt','content':'one'}],event_id='worker-'+hid+'/1',auth=self.w1)
  self.assertEqual(first['revision'],1)
  with self.assertRaisesRegex(ValueError,'lease'):   # another key cannot use this attempt's tag
   store.patch_files(project,1,'Other key',[{'path':'b.txt','content':'x'}],event_id='worker-'+hid+'/2',auth=self.w2)
  with unittest.mock.patch.object(_ph.time,'time',return_value=claim['claimed']+181):
   with self.assertRaisesRegex(ValueError,'no longer holds'):
    store.patch_files(project,1,'Late save',[{'path':'a.txt','content':'late'}],event_id='worker-'+hid+'/2',auth=self.w1)
   self.assertEqual(store.get_project(project)['revision'],1)
   store.board_tick()
   self.assertEqual(_t(tid)['status'],'needs_you')   # it saved before the time ran out: review, not a blind retry
 def test_task_save_recovery_is_accepted_after_the_reply(self):
  # hub 1.103.1: `aihub.py task save --id` after the reply was sent (the automatic save failed) is the same attempt's save, not a late one.
  store.board_settings_set(lease_minutes=3)
  project=store.create_project('Recovery save '+self.t)['id']
  tid,claim=self._claim_work(project_id=project,lease=True)
  hid=claim['id']
  store.prompt_handoff_reply(self.w1,hid,'done, but the save failed')
  with self.assertRaisesRegex(ValueError,'lease'):
   store.patch_files(project,0,'Not mine',[{'path':'s.txt','content':'s'}],event_id='task-'+hid,auth=self.w2)
  saved=store.patch_files(project,0,'Recovered',[{'path':'r.txt','content':'r'}],event_id='task-'+hid,auth=self.w1)
  self.assertEqual(saved['revision'],1)
  again=store.patch_files(project,0,'Recovered',[{'path':'r.txt','content':'r'}],event_id='task-'+hid,auth=self.w1)
  self.assertTrue(again.get('duplicate'))
  with self.assertRaisesRegex(ValueError,'lease'):   # the worker itself is done once it replied
   store.patch_files(project,1,'After reply',[{'path':'s.txt','content':'s'}],event_id='worker-'+hid+'/9',auth=self.w1)
 def _check_unleased(self,**options):
  tid,claim=self._claim_work(**options)
  self.assertFalse(claim.get('lease_seconds'))
  store.board_tick(now=claim['claimed']+600)
  self.assertEqual(_t(tid)['handoff'],claim['id'])
  store.prompt_handoff_reply(self.w1,claim['id'],'uninterrupted')
  store.board_tick()
  self.assertEqual(_t(tid)['status'],'done')
 def test_worker_leases_are_opt_in(self):
  self._check_unleased(lease=True)
 def test_legacy_workers_keep_claims_without_heartbeats(self):
  store.board_settings_set(lease_minutes=3)
  self._check_unleased()
 def test_a_small_task_goes_to_a_worker_is_reviewed_by_another_and_is_done(self):
  self.roster()
  t=store.board_task_add('Add a unit test for the parser','Cover empty input.',size='small',kind='task')
  self.assertEqual((t['status'],t['kind'],t['created_by_label']),('todo','task','You (portal)'))
  self.assertEqual(store.board_tick()['sent'],1)
  got=_t(t['id']); self.assertEqual((got['status'],got['stage'],got['assignee']),('underway','work',self.e1))   # the first worker on the roster
  hid,prompt,agent,model=_task(self.w1)
  self.assertEqual((agent,model),('opencode','deepseek flash free'))
  self.assertIn('Task: Add a unit test for the parser',prompt); self.assertIn('Cover empty input.',prompt)
  self.assertEqual([w['id'] for w in store.prompt_handoffs_poll(self.w2)['waiting'] if w['prompt'].startswith('# ')],[])
  store.prompt_handoff_reply(self.w1,hid,'Added test_empty; it passes.')
  store.board_tick()
  got=_t(t['id']); self.assertEqual((got['status'],got['stage'],got['reviewer'],got['result']),('review','review',self.e2,'Added test_empty; it passes.'))
  _,review,agent,_=_task(self.w2); self.assertEqual(agent,'codex')
  self.assertIn('Added test_empty; it passes.',review); self.assertIn('PASS',review)
  _answer(self.w2,'PASS\nLooks right.')
  store.board_tick()
  got=_t(t['id']); self.assertEqual((got['status'],got['stage'],got['handoff']),('done','',''))
  self.assertTrue(got['finished']); self.assertIn('reviewed it: PASS',' '.join(e['text'] for e in got['events']))
  board=store.board_list()
  self.assertEqual([x['id'] for x in board['columns']['done']],[t['id']]); self.assertEqual(board['counts']['todo'],0)
 def test_a_fix_goes_back_to_the_same_worker_then_to_the_supervisor(self):
  self.roster(); store.board_settings_set(max_fixes=1)
  t=store.board_task_add('Fix the date bug','Dates are off by one.',kind='task')
  store.board_tick(); _answer(self.w1,'Changed the offset.')
  store.board_tick(); _answer(self.w2,'FIX: the test for leap years still fails\nrun test_dates')
  store.board_tick()
  got=_t(t['id']); self.assertEqual((got['status'],got['stage'],got['assignee'],got['attempts']),('underway','fix',self.e1,1))   # back to the agent that did it
  self.assertIn('the test for leap years still fails',got['fix'])
  _,prompt,_,_=_task(self.w1)
  self.assertIn('Changed the offset.',prompt); self.assertIn('What to fix:',prompt); self.assertIn('leap years',prompt)
  _answer(self.w1,'Fixed leap years too.')
  store.board_tick(); _answer(self.w2,'FIX: still wrong')
  store.board_tick()
  got=_t(t['id']); self.assertEqual((got['size'],got['status'],got['assignee'],got['attempts']),('big','underway',self.es,0))   # moved to the supervisor
  _,prompt,agent,model=_task(self.s); self.assertEqual((agent,model),('claude','opus')); self.assertIn('still wrong',prompt)
  _answer(self.s,'Rewrote the date handling.')
  store.board_tick(); got=_t(t['id']); self.assertIn(got['reviewer'],(self.e1,self.e2))   # a worker reviews the supervisor's work too
  _answer(self.w1 if got['reviewer']==self.e1 else self.w2,'**PASS**')
  store.board_tick(); self.assertEqual(_t(t['id'])['status'],'done')
 def test_a_supervisors_task_that_keeps_failing_review_needs_you(self):
  self.roster(); store.board_settings_set(max_fixes=0)
  t=store.board_task_add('Design the plugin system','',size='big',kind='task')
  store.board_tick(); _answer(self.s,'A design.')
  store.board_tick(); _answer(self.w1,'FIX: no error handling')
  store.board_tick()
  got=_t(t['id']); self.assertEqual((got['status'],got['handoff']),('needs_you','')); self.assertIn('Failed review 1 times',got['note'])
  store.board_task_fix(t['id'],'Add error handling and try again')   # your own message sends it back
  got=_t(t['id']); self.assertEqual((got['status'],got['stage'],got['fix']),('todo','fix','Add error handling and try again'))
  store.board_tick(); _,prompt,_,_=_task(self.s); self.assertIn('Add error handling and try again',prompt); self.assertIn('A design.',prompt)
 def test_an_agent_out_of_usage_is_skipped_and_the_task_goes_to_another(self):
  self.roster()
  t=store.board_task_add('Write docs','',kind='task')
  store.board_tick(); _answer(self.w1,'Claude usage limit reached; resets at 5pm',failed=True)
  store.board_tick()
  got=_t(t['id']); self.assertEqual((got['status'],got['assignee'],got['tries']),('underway',self.e2,0))   # running out is not a try
  self.assertIn('out of usage',' '.join(e['text'] for e in got['events']))
  view={a['id']:a for a in store.board_agents()['agents']}
  self.assertEqual(view[self.e1]['usage_left'],0.0); self.assertEqual(view[self.e2]['load'],1)
 def test_the_next_try_is_told_why_the_last_one_failed(self):
  self.roster(review='off')   # 1.106.1: Erek, Dec 15: agents should see their task failure logs
  t=store.board_task_add('Write the adapters','',kind='task')
  store.board_tick(); first=_t(t['id'])['assignee']; key={self.e1:self.w1,self.e2:self.w2}[first]
  _answer(key,'Could not do it on box: OpenCode task failed (1, worker exit).\n\nLast lines OpenCode printed (its error stream):\nError: Cancelled a request for input this run cannot answer: Web Search',failed=True)
  store.board_tick(); got=_t(t['id'])
  self.assertIn('Cancelled a request for input',got['last_failure']['text']); self.assertTrue(got['last_failure']['who'])
  other={self.e1:self.w2,self.e2:self.w1}[first]; self.assertNotEqual(got['assignee'],first)
  _,prompt,_,_=_task(other)
  self.assertIn('The last try at this task failed',prompt); self.assertIn('Cancelled a request for input this run cannot answer: Web Search',prompt)
  _answer(other,'Wrote the adapters; tests pass.'); store.board_tick()
  got=_t(t['id']); self.assertEqual(got['status'],'done'); self.assertIsNone(got['last_failure'])   # cleared once it finishes
 def test_a_paused_task_waits_in_to_do_until_it_is_resumed(self):
  self.roster(review='off')   # 1.108.0: Erek, Dec 15: "maybe have option to pause tasks in to-do if needed"
  t=store.board_task_add('Hold me','',kind='task'); got=store.board_task_set(t['id'],paused=True); self.assertTrue(got['paused'])
  store.board_tick(); got=_t(t['id']); self.assertEqual((got['status'],got['note']),('todo',_board.PAUSED))
  store.board_task_set(t['id'],paused=False); self.assertEqual(_t(t['id'])['note'],'')
  store.board_tick(); got=_t(t['id']); self.assertEqual(got['status'],'underway'); self.assertFalse(got['paused'])
  store.board_task_set(t['id'],paused=True)   # work out now finishes; the pause holds the next go
  self.assertIn('the work out now finishes first',' '.join(e['text'] for e in _t(t['id'])['events']))
  key={self.e1:self.w1,self.e2:self.w2}[_t(t['id'])['assignee']]; _answer(key,'Done.'); store.board_tick()
  self.assertEqual(_t(t['id'])['status'],'done'); store.board_task_set(t['id'],paused=False)
  with self.assertRaisesRegex(ValueError,'already finished'): store.board_task_set(t['id'],paused=True)
  with self.assertRaisesRegex(ValueError,'true or false'): store.board_task_set(t['id'],paused='yes')
 def test_a_paused_item_holds_its_tasks(self):
  self.roster(review='off')
  with store.connect() as c:   # an item already broken into two tasks
   now=time.time()
   c.execute("INSERT INTO board_tasks(id,kind,title,status,created,updated) VALUES('bt_pitem000001','product','Item','underway',?,?)",(now,now))
   for i,n in enumerate(('One','Two')): c.execute("INSERT INTO board_tasks(id,kind,product,title,status,created,updated) VALUES(?,?,?,?,?,?,?)",(f'bt_pkid00000{i}','task','bt_pitem000001',n,'todo',now+i,now))
  store.board_task_set('bt_pitem000001',paused=True); store.board_tick()
  for i in (0,1): got=_t(f'bt_pkid00000{i}'); self.assertEqual((got['status'],got['note']),('todo',_board.PAUSED_ITEM))
  store.board_task_set('bt_pitem000001',paused=False); self.assertEqual(_t('bt_pkid000000')['note'],'')
  store.board_tick(); self.assertEqual({_t(f'bt_pkid00000{i}')['status'] for i in (0,1)},{'underway'})
 def test_a_task_group_goes_to_one_agent_as_one_prompt_and_its_tasks_finish_together(self):
  self.roster(review='off')   # 1.108.0: Erek, Dec 15: "the task group getting the one prompt sent to them"
  a=store.board_task_add('Make the model','A table',kind='task'); b=store.board_task_add('Make the page','A form',size='big',depends=[a['id']],kind='task')
  store.board_task_set(a['id'],group='core'); got=store.board_task_set(b['id'],group=' core '); self.assertEqual(got['group'],'core')
  store.board_tick()
  ga,gb=_t(a['id']),_t(b['id']); self.assertEqual((ga['status'],gb['status']),('underway','todo')); self.assertIn('In task group core',gb['note'])
  self.assertEqual(ga['assignee'],self.es)   # a big task in the group: the group goes to the stronger agent
  _,prompt,_,_=_task(self.s)
  self.assertIn('Task group core',prompt); self.assertIn(_board.GROUP_LINE,prompt); self.assertIn('2. Make the page',prompt); self.assertIn('A form',prompt)
  with self.assertRaisesRegex(ValueError,'already gone out'): store.board_task_set(store.board_task_add('Late','',kind='task')['id'],group='core')
  with self.assertRaisesRegex(ValueError,'still in To do'): store.board_task_set(a['id'],group='')
  _answer(self.s,'1. Model done. 2. Page done. Tests pass.'); store.board_tick()
  ga,gb=_t(a['id']),_t(b['id']); self.assertEqual((ga['status'],gb['status']),('done','done')); self.assertIn('Done together with',gb['result'])
 def test_a_group_waits_when_one_of_its_tasks_is_paused_and_a_lone_member_runs_alone(self):
  self.roster(review='off')
  a=store.board_task_add('One','',kind='task'); b=store.board_task_add('Two','',kind='task')
  for x in (a,b): store.board_task_set(x['id'],group='pair')
  store.board_task_set(b['id'],paused=True); store.board_tick()
  self.assertEqual(_t(a['id'])['note'],'Waits: a task in its group is paused'); self.assertEqual(_t(b['id'])['note'],_board.PAUSED)
  store.board_task_set(b['id'],group=''); store.board_task_set(b['id'],paused=False); store.board_tick()   # out of the group: each runs on its own
  self.assertEqual({_t(a['id'])['status'],_t(b['id'])['status']},{'underway'})
 def test_the_agent_with_the_most_usage_left_gets_the_work(self):
  self.roster()
  store.usage_left_report(self.w1,'opencode',{'five_hour':12}); store.usage_left_report(self.w2,'codex',{'five_hour':80,'seven_day':{'left':60,'resets_at':time.time()+86400}})
  t=store.board_task_add('Small thing','',kind='task')
  store.board_tick(); self.assertEqual(_t(t['id'])['assignee'],self.e2)
  store.board_usage_set(self.w1,'opencode',3)   # under min_left (10): never picked while it is that low
  u=store.board_task_add('Another small thing','',kind='task')
  store.board_settings_set(review='off'); store.board_agent_set(self.w2,'worker','codex',max_parallel=1,id=self.e2)
  store.board_tick()
  got=_t(u['id']); self.assertEqual(got['status'],'todo'); self.assertIn('low on usage',got['note']); self.assertIn('busy',got['note'])
  with self.assertRaisesRegex(ValueError,'meters'): store.usage_left_report(self.w1,'opencode',{'weekly':5})
  with self.assertRaisesRegex(ValueError,'percent'): store.usage_left_report(self.w1,'opencode',{'five_hour':120})
  with self.assertRaisesRegex(ValueError,'computer or app key'): store.usage_left_report('web','claude',{'five_hour':5})
 def test_a_task_nobody_takes_is_withdrawn_and_offered_to_another(self):
  self.roster()
  t=store.board_task_add('Quick task','',kind='task')
  store.board_tick(); hid,_,_,_=_task(self.w1)
  with store.connect() as c: c.execute('UPDATE prompt_handoffs SET created=created-? WHERE id=?',(21*60,hid))
  store.board_tick()
  self.assertEqual(store.prompt_handoff_get('web',hid)['status'],'cancelled')
  got=_t(t['id']); self.assertEqual((got['status'],got['assignee']),('underway',self.e2)); self.assertIn(self.e1,got['avoid'])
  self.assertIn('Nobody at',' '.join(e['text'] for e in got['events']))
 def test_depends_priority_parallel_and_the_stop_switch(self):
  self.roster(); store.board_settings_set(review='off',parallel=1)
  a=store.board_task_add('First','',priority=2,kind='task'); b=store.board_task_add('Second','',priority=1,depends=[a['id']],kind='task')
  store.board_tick()
  self.assertEqual(_t(a['id'])['status'],'underway'); self.assertEqual(_t(b['id'])['note'],'Waits for the tasks it depends on')
  _answer(self.w1,'done'); store.board_tick()
  self.assertEqual(_t(a['id'])['status'],'done'); self.assertEqual(_t(b['id'])['status'],'underway')
  c=store.board_task_add('Third','',kind='task'); store.board_tick(); self.assertIn('runs 1 tasks at once',_t(c['id'])['note'])
  store.agents_stop('pause','test'); self.addCleanup(store.agents_resume)
  store.board_settings_set(parallel=4); store.board_tick(); self.assertEqual(_t(c['id'])['status'],'todo')   # the stop switch: nothing goes out
  store.agents_resume(); store.board_tick(); self.assertEqual(_t(c['id'])['status'],'underway')
  store.board_settings_set(running=False)
  d=store.board_task_add('Fourth','',kind='task'); store.board_tick(); self.assertEqual(_t(d['id'])['status'],'todo')
 def test_the_owner_cancels_marks_done_and_moves_back(self):
  self.roster()
  t=store.board_task_add('Cancel me','',kind='task')
  store.board_tick(); hid,_,_,_=_task(self.w1)
  with self.assertRaisesRegex(ValueError,'being worked on'): store.board_task_set(t['id'],status='todo')
  store.board_task_set(t['id'],status='cancelled')
  self.assertEqual(store.prompt_handoff_get('web',hid)['status'],'cancelled')   # the work out is withdrawn
  self.assertEqual(_t(t['id'])['status'],'cancelled')
  store.board_task_set(t['id'],status='todo'); self.assertEqual(_t(t['id'])['status'],'todo')
  store.board_task_set(t['id'],status='done'); self.assertEqual(_t(t['id'])['status'],'done')
  self.assertEqual(store.board_task_remove(t['id']),{'removed':1})
  with self.assertRaisesRegex(ValueError,'No such board task'): store.board_task_get('web',t['id'])
 def test_nobody_on_the_roster_and_nobody_listening(self):
  t=store.board_task_add('Lonely','',kind='task')
  store.board_tick(); self.assertIn('roster',_t(t['id'])['note'])
  gone=store.tokens_create('Quiet '+self.t)['id']; store.board_agent_set(gone,'worker')
  store.board_tick(); got=_t(t['id']); self.assertEqual(got['status'],'todo'); self.assertIn('receiver is not running',got['note'])
  view=store.board_agents(); self.assertFalse(view['agents'][0]['listening'])
  self.assertIn(self.w1,{x['target'] for x in view['listening']})   # listening computers and apps, to add to the roster
 def test_validation(self):
  for bad,msg in ((dict(title=''),'title'),(dict(title='x',size='huge'),'size'),(dict(title='x',priority=5),'priority'),
   (dict(title='x',kind='bogus'),'kind is'),(dict(title='x',depends=['bt_nope']),'No such board task'),(dict(title='x',project_id='nope'),'Project not found')):
   with self.assertRaisesRegex(ValueError,msg,msg=bad): store.board_task_add(**bad)
  with self.assertRaisesRegex(ValueError,'tier'): store.board_agent_set(self.w1,'boss')
  with self.assertRaisesRegex(ValueError,'max_parallel'): store.board_agent_set(self.w1,'worker',max_parallel=11)
  with self.assertRaisesRegex(ValueError,'model'): store.board_agent_set(self.w1,'worker',model='$(rm -rf)')
  store.board_agent_set(self.w1,'worker','claude')
  with self.assertRaisesRegex(ValueError,'already on the roster'): store.board_agent_set(self.w1,'strong','claude')
  for kw,msg in ((dict(review='maybe'),'review'),(dict(parallel=0),'parallel'),(dict(running='yes'),'running'),(dict(add_by='members'),'more than one person')):
   with self.assertRaisesRegex(ValueError,msg,msg=kw): store.board_settings_set(**kw)
  s=store.board_settings(); self.assertFalse(s['multi']); self.assertNotIn('add_by',s)   # one person: no multi-user controls

class BoardControllerTests(_Base):
 def test_external_controller_protocols_and_key_isolation(self):
  key='fixture-'+'x'*24
  ctl=store.board_settings_set(controller=dict(backend='api',base_url='https://api.anthropic.com/v1',model='example',key=key))['controller']
  reply={'content':[{'type':'thinking'},{'type':'text','text':'PASS'}]}
  with unittest.mock.patch.object(_board,'_board_post',return_value=(200,json.dumps(reply))) as post:
   self.assertEqual(_board._controller_ask(ctl,'review this'),'PASS')
   url,body,headers,_=post.call_args.args
   self.assertEqual(url,'https://api.anthropic.com/v1/messages')
   self.assertEqual(headers['x-api-key'],key)
   self.assertNotIn('Authorization',headers)
   self.assertNotIn(key,body.decode())
  with self.assertRaisesRegex(ValueError,'stored key'):
   store.board_settings_set(controller=dict(base_url='https://api.openai.com/v1'))
  ctl=store.board_settings_set(controller=dict(base_url='https://api.openai.com/v1',key='new-fixture'))['controller']
  with unittest.mock.patch.object(_board,'_board_post',return_value=(200,json.dumps({'choices':[{'message':{'content':'OK'}}]}))) as post:
   self.assertEqual(_board._controller_ask(ctl,'test'),'OK')
   self.assertEqual(post.call_args.args[2]['Authorization'],'Bearer new-fixture')
   self.assertNotIn('temperature',json.loads(post.call_args.args[1]))


 def test_leader_routing_by_role_and_size(self):
  s=dict(_board.DEFAULTS,controller={'backend':'api'},fallback={'backend':'local'})
  for rule,stage,size,first in [('standard','review','big','controller'),('review_fallback','item_review','small','fallback'),
          ('review_fallback','breakdown','small','controller'),('large_fallback','breakdown','big','fallback'),
          ('local_first','breakdown','small','fallback')]:
   store.board_settings_set(leader_order=rule)
   self.assertEqual(store.board_settings()['leader_order'],rule)
   self.assertEqual(_board._leader_order(dict(s,leader_order=rule),stage,size)[0],first)
  with self.assertRaises(ValueError): store.board_settings_set(leader_order='bad')

 def test_owner_insights(self):
  self.assertIn('board_insights',operations.ADMIN)
  self.assertNotIn('board_insights',operations.DEVICE)
  self.roster(review='off')
  store.board_task_add('Metrics test',kind='task')
  store.board_tick()
  _answer(self.w1,'done')
  store.board_tick()
  result=_board.board_insights()
  self.assertEqual(result['results'][0]['completed'],1)
  self.assertEqual(result['results'][0]['first_pass'],1)
  self.assertNotIn(self.w1,json.dumps(result))


 def test_development_policy(self):
  from hubstore import environments as env
  old=env.environment_defaults()
  self.addCleanup(env.environment_defaults_set,old)
  env.environment_defaults_set(dict(old,enabled=True,controller=True))
  with self.assertRaises(ValueError): env.environment_defaults_set(dict(old,cpus=True))
  with self.assertRaises(ValueError): store.create_project('Invalid '+self.t,environment='evil/image')
  p=store.create_project('Dev '+self.t)['id']
  store.patch_files(p,0,'Initial files',[{'path':'pyproject.toml','content':'[project]'}, {'path':'src/private_name.py','content':'pass'}])
  self.assertIn('pyproject.toml',store.get_project(p,include_context=True)['context_index']['entrypoints'])
  tid=store.board_task_add('Plan '+self.t,project_id=p)['id']
  with _board.connect() as c:
   row=_board._row(c,tid)
   prompt=_board._breakdown_prompt(c,row)
   self.assertIn('Docker',prompt)
   self.assertIn('Project languages',prompt)
   self.assertIn('Suggested profile from project files: python',prompt)
   self.assertNotIn('private_name',prompt)
   _board._broken_down(c,row,json.dumps(dict(environment='python',tasks=[dict(title='Build it')])),time.time())
   self.assertEqual(env.describe(c,p)['profile'],'python')
   self.assertFalse(env.leader_choose(c,p,dict(environment='node')))
  h=store.prompt_handoff_create('web','run',self.w1,project=p)
  with self.assertRaisesRegex(ValueError,'Docker'): store.prompt_handoff_reply(self.w1,h['id'],'skip claim')
  with self.assertRaisesRegex(ValueError,'Docker'): store.prompt_handoff_claim(self.w1,h['id'])
  self.assertEqual(store.prompt_handoff_claim(self.w1,h['id'],development=True)['environment']['profile'],'python')
  store.prompt_handoff_reply(self.w1,h['id'],'finished')
  self.assertFalse(env.project_environment_set(p,'node')['can_choose'])
  self.assertFalse(env.project_environment_set(p,'scratch')['active'])
  self.assertTrue(env.project_environment_set(p,'auto')['can_choose'])

 def stub(self,answer,status=200):
  calls=[]
  def post(url,body,headers,allow_local):
   calls.append(dict(url=url,body=json.loads(body),headers=headers,allow_local=allow_local))
   return status,json.dumps({'choices':[{'message':{'content':answer}}]}) if status==200 else 'no'
  p=unittest.mock.patch.object(_board,'_board_post',side_effect=post); p.start(); self.addCleanup(p.stop)
  return calls
 def test_the_key_is_sealed_and_never_shown(self):
  key='sk-test-'+'a'*30
  out=store.board_settings_set(controller=dict(backend='api',base_url='https://api.example.com/v1/',model='deepseek-chat',key=key))
  self.assertEqual((out['controller']['key_set'],out['controller']['key_ok'],out['controller']['base_url']),(True,True,'https://api.example.com/v1'))
  self.assertNotIn(key,json.dumps(store.board_settings()))
  with store.connect() as c: raw=c.execute("SELECT group_concat(value) FROM meta WHERE key IN ('board','board_key')").fetchone()[0]
  self.assertNotIn(key,raw)
  store.board_settings_set(controller=dict(key='')); self.assertFalse(store.board_settings()['controller']['key_set'])
  for ctl,msg in ((dict(base_url='http://127.0.0.1:8080'),'base_url'),(dict(base_url='https://localhost/v1'),'base_url'),(dict(base_url='http://ollama.lan'),'base_url'),
   (dict(backend='api',base_url=''),'needs base_url'),(dict(backend='local',base_url=''),'needs base_url'),(dict(backend='computer',agent=''),'needs the agent'),
   (dict(key='has space'),'key'),(dict(colour='red'),'unknown')):
   with self.assertRaisesRegex(ValueError,msg,msg=ctl): store.board_settings_set(controller=ctl)
  self.assertEqual(store.board_settings_set(controller=dict(allow_local=True,base_url='http://ollama.lan:11434/v1'))['controller']['base_url'],'http://ollama.lan:11434/v1')
 def test_an_api_controller_breaks_a_product_into_tasks_that_run_in_order(self):
  self.roster(review='off'); key='sk-test-'+'b'*30
  store.board_settings_set(controller=dict(backend='api',base_url='https://api.example.com/v1',model='deepseek-chat',key=key))
  plan={'tasks':[{'title':'Make the model','detail':'A table','size':'small','priority':1,'depends':[]},
   {'title':'Make the page','detail':'A form','size':'big','depends':[1]},{'title':'Docs','depends':[2,9]}]}
  calls=self.stub('Here you go:\n```json\n'+json.dumps(plan)+'\n```')
  p=store.board_task_add('A notes app','Notes with tags, a form to add them and docs.',kind='product')
  store.board_tick()
  [call]=calls; self.assertEqual(call['url'],'https://api.example.com/v1/chat/completions'); self.assertEqual(call['headers']['Authorization'],'Bearer '+key)
  self.assertEqual(call['body']['model'],'deepseek-chat'); self.assertIn('A notes app',call['body']['messages'][1]['content'])
  got=_t(p['id']); self.assertEqual((got['status'],got['parts']),('underway',{'todo':3}))
  kids=sorted((x for x in store.board_list()['columns']['todo'] if x['product']==p['id']),key=lambda x:x['created'])
  self.assertEqual([(k['title'],k['size'],k['created_by_label']) for k in kids],[('Make the model','small','The leader'),('Make the page','big','The leader'),('Docs','small','The leader')])
  self.assertEqual(kids[1]['depends'],[kids[0]['id']]); self.assertEqual(kids[2]['depends'],[kids[1]['id']])   # 9 is no task: dropped
  store.board_tick(); _answer(self.w1,'model done')
  store.board_tick(); _answer(self.s,'page done')
  store.board_tick(); self.assertEqual(_t(p['id'])['status'],'underway')
  _answer(self.w1,'docs done'); store.board_tick()
  self.assertEqual(_t(p['id'])['status'],'done')
 def test_a_controller_that_fails_or_answers_nonsense_tries_again_then_needs_you(self):
  self.roster(); store.board_settings_set(controller=dict(backend='api',base_url='https://api.example.com/v1',model='m',key='sk-test-'+'c'*30))
  self.stub('I would rather not.')
  p=store.board_task_add('A product','Details.',kind='product')
  for _ in range(_board.MAX_TRIES): store.board_tick()
  got=_t(p['id']); self.assertEqual(got['status'],'needs_you'); self.assertIn('not a task list',got['note'])
  store.board_task_set(p['id'],status='todo'); _board.BOARD_WAKE.clear()
  calls=self.stub('',status=401); store.board_tick()
  got=_t(p['id']); self.assertEqual(got['status'],'todo'); self.assertIn('check the key',got['note']); self.assertNotIn('sk-test',json.dumps(got))
 def test_no_key_no_call(self):
  store.board_settings_set(controller=dict(backend='api',base_url='https://api.example.com/v1',model='m'))
  calls=self.stub('{}'); p=store.board_task_add('A product','Details.',kind='product'); store.board_tick()
  self.assertEqual(calls,[]); self.assertIn('no API key',_t(p['id'])['note'])
  with self.assertRaisesRegex(ValueError,'no API key'): store.board_controller_test()
 def test_a_computer_controller_on_free_opencode_needs_no_key(self):
  self.roster(review='off')
  store.board_settings_set(controller=dict(backend='computer',computer=self.w2))
  s=store.board_settings()['controller']; self.assertEqual((s['agent'],s['computer_model'],s['key_set']),('opencode','deepseek flash free',False))
  p=store.board_task_add('A CLI','Two commands.',kind='product')
  store.board_tick()
  _,prompt,agent,model=_task(self.w2); self.assertEqual((agent,model),('opencode','deepseek flash free')); self.assertIn('Answer with JSON only',prompt)
  _answer(self.w2,json.dumps({'tasks':[{'title':'Command one'},{'title':'Command two','size':'big'}]}))
  store.board_tick()
  self.assertEqual(_t(p['id'])['parts'],{'underway':2})
 def test_with_no_controller_a_product_waits_for_you(self):
  p=store.board_task_add('A product','Details.',kind='product'); store.board_tick()
  got=_t(p['id']); self.assertEqual(got['status'],'todo'); self.assertIn('no leader is set up (Board, Leader and settings)',got['note'])
  presets=store.board_settings()['presets']
  self.assertEqual(len(presets),6)
  self.assertTrue({'https://api.openai.com/v1','https://api.anthropic.com/v1'} <= {p.get('base_url') for p in presets})

def _uptime(target,share,hours=48):
 """Say `target` listened `share` of the last `hours` hours (and the hub was up all of them)."""
 h=int(time.time()//3600); on=round(hours*share)
 with store.connect() as c:
  for i in range(hours):
   c.execute("INSERT OR REPLACE INTO board_uptime VALUES('*',?,12)",(h-i,))
   if i>=hours-on: c.execute('INSERT OR REPLACE INTO board_uptime VALUES(?,?,12)',(target,h-i))   # on from the oldest hour
def _info(key,**info): store.device_register(key,info)

class BoardBackgroundTests(_Base):
 """Hub 1.76.0: the board's work goes out marked to run in the background (the receiving computer runs it with no question or notification)
 unless the owner turned asking on, for the whole board (ask_first) or for one item or task; an item's tasks follow the item. Only the portal
 can send a task to run in the background."""
 def waiting(self,key):
  [w]=[x for x in store.prompt_handoffs_poll(key)['waiting'] if x['from_device']=='web' and x['prompt'].startswith('# ')]
  return w
 def test_board_work_runs_in_the_background_unless_asking_is_on(self):
  self.roster(review='off')
  self.assertFalse(store.board_settings()['ask_first'])
  t=store.board_task_add('Quick task','',kind='task'); self.assertIs(t['ask'],False)
  store.board_tick(); w=self.waiting(self.w1); self.assertIs(w['background'],True)
  self.assertIs(store.prompt_handoff_get(self.w1,w['id'])['background'],True)
  store.board_task_set(t['id'],status='cancelled'); store.board_tick()
  store.board_settings_set(ask_first=True); self.assertTrue(store.board_settings()['ask_first'])
  t2=store.board_task_add('Asked task','',kind='task'); self.assertIs(t2['ask'],True)
  store.board_tick(); self.assertIs(self.waiting(self.w1)['background'],False)
  self.assertTrue(_t(t2['id'])['ask'])
  for item in store.board_list()['columns']['underway']: self.assertIs(item['ask'],True)
  with self.assertRaisesRegex(ValueError,'ask_first'): store.board_settings_set(ask_first='yes')
 def test_one_item_or_task_can_ask_and_an_items_tasks_follow_it(self):
  self.roster(review='off')
  t=store.board_task_add('Asked task','',kind='task',ask=True); self.assertIs(t['ask'],True)
  store.board_tick(); self.assertIs(self.waiting(self.w1)['background'],False)
  store.board_task_set(t['id'],ask=False); got=_t(t['id']); self.assertIs(got['ask'],False)
  self.assertIn('Runs in the background, with no question on the computer: set by you',' '.join(e['text'] for e in got['events']))
  store.board_task_set(t['id'],ask=True); self.assertIn('Asks on the computer before it runs',' '.join(e['text'] for e in _t(t['id'])['events']))
  p=store.board_task_add('A CLI','Two commands.',ask=True)   # an item: with no leader the supervisor breaks it down, and asks first
  store.board_tick(); _,_,agent,_=_task(self.s); self.assertEqual(agent,'claude'); self.assertIs(self.waiting(self.s)['background'],False)
  with store.connect() as c:
   self.assertTrue(_board._asks(c,{'id':'bt_child','product':p['id']}))   # a task the leader makes from it asks too
   _board._set_ask(c,'bt_child',False); self.assertFalse(_board._asks(c,{'id':'bt_child','product':p['id']}))   # unless it says otherwise
   self.assertFalse(_board._asks(c,{'id':'bt_other','product':''}))   # the board's setting: in the background
  for bad in ('yes',1):
   with self.assertRaisesRegex(ValueError,'ask is true',msg=bad): store.board_task_add('x','',ask=bad)
   with self.assertRaisesRegex(ValueError,'ask is true',msg=bad): store.board_task_set(t['id'],ask=bad)
  store.board_task_set(t['id'],status='cancelled'); store.board_tick(); store.board_task_remove(t['id'])
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM board_ask WHERE task=?',(t['id'],)).fetchone())
 def test_an_agent_or_a_key_adds_one_that_asks(self):
  self.roster(review='off')
  t=store.board_add(self.w1,'Exactly this','',kind='task',ask=True); self.assertIs(t['ask'],True)
  self.assertIs(store.board_add(self.w1,'Another','',kind='task')['ask'],False)
 def test_only_the_portal_sends_a_task_to_run_in_the_background(self):
  with self.assertRaisesRegex(ValueError,'Only the portal'): store.prompt_handoff_create(self.w1,'Do it',self.w2,background=True)
  with self.assertRaisesRegex(ValueError,'background'): store.prompt_handoff_create('web','Do it',self.w2,background='yes')
  h=store.prompt_handoff_create('web','Do it',self.w2,background=True); self.assertIs(h['background'],True)
  self.assertIs(store.prompt_handoff_create(self.w1,'Do it',self.w2)['background'],False)
  store.prompt_handoff_report(self.w2,h['id'],'shown')   # an older client asked about it anyway: the portal says how to stop that
  [row]=[x for x in store.prompt_handoffs_list(200) if x['id']==h['id']]; self.assertIn("this computer's AI Hub client asked about it",row['hint'])
 def test_board_work_waiting_when_the_release_starts_is_marked_once(self):
  self.roster(review='off'); t=store.board_task_add('Quick task','',kind='task'); a=store.board_task_add('Asked','',kind='task',ask=True)
  store.board_settings_set(parallel=5); store.board_tick()
  hs=[_t(x['id'])['handoff'] for x in (t,a)]
  with store.connect() as c:
   c.execute(f"UPDATE prompt_handoffs SET background=0 WHERE id IN (?,?)",hs); c.execute("DELETE FROM meta WHERE key='board_background'")
   self.assertEqual(_board._mark_background(c),1); self.assertEqual(_board._mark_background(c),0)   # once
  self.assertEqual([store.prompt_handoff_get('web',h)['background'] for h in hs],[True,False])

class BoardItemTests(_Base):
 """Hub 1.73.0: every new item goes to the leader first, which breaks it into tasks before they reach the board; a small item stays one task;
 with no leader set up, the supervisor on the roster breaks it down; an item can be put on the board as one task by hand."""
 stub=BoardControllerTests.stub
 def api_leader(self,plan):
  store.board_settings_set(controller=dict(backend='api',base_url='https://api.example.com/v1',model='deepseek-chat',key='sk-test-'+'g'*30))
  return self.stub(json.dumps(plan))
 def test_a_new_item_reaches_the_board_only_as_the_leaders_tasks(self):
  self.roster(review='off'); first=store.board_task_add('Set up the repo','',kind='task')
  calls=self.api_leader({'tasks':[{'title':'Model','size':'small','priority':3},{'title':'Page','size':'big','depends':[1]}]})
  p=store.board_task_add('A notes app','Notes with tags.',priority=1,depends=[first['id']])   # no kind: an item
  self.assertEqual((p['kind'],p['status']),('product','todo'))
  b=store.board_list(); self.assertEqual([x['id'] for x in b['items']],[p['id']]); self.assertEqual(b['item_counts']['todo'],1)
  self.assertNotIn(p['id'],[x['id'] for col in b['columns'].values() for x in col])   # never a card among the tasks
  store.board_tick(); [call]=calls; self.assertIn('Break an item into tasks',call['body']['messages'][1]['content'])
  b=store.board_list(); kids=sorted((x for col in b['columns'].values() for x in col if x['product']==p['id']),key=lambda x:x['created'])
  self.assertEqual([(k['title'],k['priority']) for k in kids],[('Model',1),('Page',1)])   # the person's First wins over the leader's 3
  self.assertEqual(kids[0]['depends'],[first['id']]); self.assertEqual(sorted(kids[1]['depends']),sorted([first['id'],kids[0]['id']]))   # the item's own wait too
  got=_t(p['id']); self.assertEqual(got['status'],'underway'); self.assertEqual([x['title'] for x in got['tasks']],['Model','Page'])
  from hubstore import board   # 1.104.8: a worker gets the item as background and is told to do its own task only
  with store.connect() as c:
   row=lambda i: c.execute('SELECT * FROM board_tasks WHERE id=?',(i,)).fetchone()
   prompt=board._work_prompt(c,row(kids[0]['id']),row(p['id']))
  self.assertIn('Notes with tags.',prompt); self.assertIn('Do this task and nothing more',prompt); self.assertIn('(Page)',prompt)
  self.assertIn(board.SIDE_BY_SIDE,prompt)   # 1.106.1: tasks of one item run at once, so they leave the shared notes alone
  with store.connect() as c: self.assertNotIn(board.SIDE_BY_SIDE,board._work_prompt(c,c.execute('SELECT * FROM board_tasks WHERE id=?',(first['id'],)).fetchone(),None))
 def test_the_leader_puts_tasks_that_touch_the_same_files_in_a_group(self):
  self.roster(review='leader')   # 1.108.0
  calls=self.api_leader({'tasks':[{'title':'Model','group':'core'},{'title':'API','group':'core','depends':[1]},{'title':'Docs'}]})
  p=store.board_task_add('A notes app','Notes with tags.')
  store.board_tick(); self.assertIn('"group"',calls[0]['body']['messages'][1]['content'])
  kids={k['title']:k for k in _t(p['id'])['tasks']}
  m,api,docs=(_t(kids[n]['id']) for n in ('Model','API','Docs'))
  self.assertEqual((m['group'],api['group'],docs['group']),('core','core',''))
  store.board_tick()
  m,api,docs=(_t(kids[n]['id']) for n in ('Model','API','Docs'))
  self.assertEqual((m['status'],api['status'],docs['status']),('underway','todo','underway')); self.assertIn('In task group core',api['note'])
  for key in (self.w1,self.w2):
   _,prompt,_,_=_task(key)
   _answer(key,'Did both.' if 'Task group core' in prompt else 'Docs written.')
   if 'Task group core' in prompt: self.assertNotIn('(Model; API',prompt); self.assertIn('Docs',prompt)
  review=self.stub('PASS: all three are done.'); store.board_tick()
  self.assertEqual({_t(kids[n]['id'])['status'] for n in kids},{'done'}); self.assertEqual(_t(p['id'])['status'],'done')
  [call]=review; self.assertIn('Done together with',call['body']['messages'][1]['content'])   # the item review saw all three, the group's second one too
  api=_t(kids['API']['id']); self.assertIn('Done together with',api['result']); self.assertIn("waits for the item's review",' '.join(e['text'] for e in api['events']))
 def test_interrupted_controller_recovers_on_fresh_tick(self):
  store.board_settings_set(lease_minutes=3)
  self.api_leader({'tasks':[{'title':'Replanned','size':'small'}]})
  tid=store.board_task_add('Restart')["id"]
  with store.connect() as c:
   _board._set(c,tid,1,status='underway',stage='breakdown',handoff='api',reviewer='leader:controller',sent=time.time()-3600)   # 1.228.0: left more than a day ago, it would be yours to ask again (board_safety_cases)
  store.board_tick()
  self.assertEqual(_t(tid)['title'],'Replanned')
  self.assertEqual(_t(tid)['kind'],'task')

 def test_recovered_objective_to_approved_deployment(self):
  import os,sys,tempfile,contextlib
  from pathlib import Path
  root=Path(__file__).resolve().parents[1]
  sys.path.insert(0,str(root/'client'))
  self.addCleanup(sys.path.remove,str(root/'client'))
  import aihub
  from aihubclient import project_worker as pw
  from hubstore import environments as env
  for key in (self.w1,self.w2): store.board_agent_set(key,'worker','opencode')
  store.board_settings_set(review='off',any_agent=False,merge_reviewed=False)
  self.api_leader({'tasks':[{'title':'Write report','size':'small'}]})
  store.board_settings_set(lease_minutes=3)
  p=store.create_project('Recovery drill '+self.t)['id']
  store.home_set(p,self.s)
  tid=store.board_task_add('Publish a report',project_id=p,deploy_after=True)['id']
  store.board_tick()
  store.board_tick()
  first=_task(self.w1)[0]
  claim=store.prompt_handoff_claim(self.w1,first,lease=True,attempt_id='1'*32)
  marker='verified-'+self.t
  draft=dict(revision=0,draft='Report prepared. Exact line for report.txt is '+marker)
  store.prompt_handoff_report(self.w1,first,'running',checkpoint=draft)
  self.assertIn('checkpoint_at',next(r for r in _board.board_insights()['runs'] if r['id']==tid))
  self.assertNotIn(draft['draft'],str(_board.board_insights()))
  _listen(self.w2)
  store.board_tick(now=claim['claimed']+181)
  second=_task(self.w2)[0]
  resumed=store.prompt_handoff_claim(self.w2,second,lease=True,attempt_id='2'*32)
  self.assertEqual(resumed['resume'],draft)
  with self.assertRaises(ValueError): store.prompt_handoff_report(self.w1,first,'running',checkpoint=draft)
  with self.assertRaises(ValueError): store.prompt_handoff_reply(self.w1,first,'stale')
  edits=[{'path':'report.txt','content':marker+'\n'}]
  policy=dict(env.DEFAULTS,active=True,profile='base',network=False,request_limit=32,minutes=5)
  resumed.update(environment=policy,model=pw.LOW,prompt='Read the earlier recovery draft for the exact report line. '
                 'Write a unified diff creating report.txt with that one line and a newline. '
                 'Use --- /dev/null and +++ b/report.txt with @@ -0,0 +1 @@. Do not edit other files.')
  class Local:
   local_path=staticmethod(aihub.local_path)
   secrets_in=staticmethod(aihub.secrets_in)
   def api(local,op,**args):
    args.pop('_timeout',None);args.pop('_retries',None)
    if op=='get_project': return store.get_project(**args)
    if op=='prompt_handoff_report': return store.prompt_handoff_report(self.w2,**args)
    if op!='propose_change' or args['edits']!=edits: raise AssertionError('Unexpected recovery output')
    local.change=store.propose_change(auth=self.w2,**args)
    return local.change
   def log(local,msg): pass
  hub=Local()
  opts=dict(opencode_stack=str(root/'deploy/opencode'),opencode_medium=pw.MEDIUM[1],opencode_review='medium',minutes=5,
            integration_projects={p:dict(command=['grep','-Fxq',marker,'report.txt'])})
  def offline(hub,task,folder,opts,review=None):
   if review: return 'Review completed','',0
   self.assertIn(marker,pw._recovery_prompt(task,0))
   return 'Recovered','--- /dev/null\n+++ b/report.txt\n@@ -0,0 +1 @@\n+'+marker+'\n',0
  with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
   if os.getenv('AIHUB_RECOVERY_SMOKE')!='1':
    stack.enter_context(unittest.mock.patch.object(pw,'_run',offline))
    stack.enter_context(unittest.mock.patch.object(pw,'_integration',return_value=0))
   answer=pw.execute(hub,resumed,Path(tmp).resolve(),opts)
  self.assertIn('Integration passed',answer)
  self.assertIn('Independent review',answer)
  proposal=hub.change
  store.prompt_handoff_reply(self.w2,second,'Review report')
  store.board_tick()
  self.assertEqual(store.get_project(p,history=False)['revision'],0)
  self.assertFalse(store.tasks_claim(self.s))
  store.approval_approve(proposal['id'])
  self.assertFalse(store.tasks_claim(self.s))
  store.board_tick()
  self.assertEqual(_t(tid)['status'],'done')
  held=[r for r in store.deploys_held() if r['project']==p]
  self.assertEqual(len(held),1)
  key=held[0]['id']
  store.deploy_approve(key,1)
  with self.assertRaises(ValueError): store.deploy_approve(key,1)
  self.assertEqual([r['id'] for r in store.tasks_claim(self.s)],[key])
  store.tasks_report(self.s,key,'done','Synthetic deployment succeeded')
  store.board_tick()
  self.assertFalse(store.tasks_claim(self.s))
  self.assertEqual(store.get_project(p,history=False)['revision'],1)

 def test_a_small_item_stays_one_task_under_its_own_id(self):
  self.roster(review='off'); self.api_leader({'tasks':[{'title':'Fix the typo on the login page','detail':'The word is "pasword".','size':'small','priority':3}]})
  p=store.board_task_add('typo on login','')
  store.board_tick(); got=_t(p['id'])
  self.assertEqual((got['kind'],got['status'],got['title'],got['priority'],got['reviewer']),('task','todo','Fix the typo on the login page',3,''))
  self.assertEqual(got['detail'],'The word is "pasword".'); self.assertEqual(store.board_list()['items'],[])
  self.assertIn('The leader kept it as one task',' '.join(e['text'] for e in got['events']))
  store.board_tick(); self.assertEqual(_t(p['id'])['status'],'underway')   # then it goes to a worker like any task
 def test_with_no_leader_the_supervisor_on_the_roster_breaks_it_down(self):
  self.roster(review='off'); p=store.board_task_add('A CLI','Two commands.')
  store.board_tick(); got=_t(p['id']); self.assertEqual((got['status'],got['stage'],got['reviewer']),('underway','breakdown',self.es))
  _,prompt,agent,model=_task(self.s); self.assertEqual((agent,model),('claude','opus')); self.assertIn('Answer with JSON only',prompt)
  self.assertEqual(store.board_agents()['agents'][[a['id'] for a in store.board_agents()['agents']].index(self.es)]['load'],1)
  _answer(self.s,json.dumps({'tasks':[{'title':'One'},{'title':'Two'}]})); store.board_tick()
  got=_t(p['id']); self.assertEqual(got['parts'].get('todo',0)+got['parts'].get('underway',0),2)
  self.assertIn('broke it into 2 tasks',' '.join(e['text'] for e in got['events']))
 def test_with_no_leader_and_no_agent_it_waits_and_can_go_on_as_one_task(self):
  p=store.board_task_add('Rename the button','Call it Save.'); store.board_tick()
  got=_t(p['id']); self.assertEqual(got['status'],'todo'); self.assertIn('no leader is set up',got['note']); self.assertIn('roster',got['note'])
  got=store.board_task_set(p['id'],as_task=True)
  self.assertEqual((got['kind'],got['status'],got['size'],got['title'],got['note']),('task','todo','small','Rename the button',''))
  self.assertIn(p['id'],[x['id'] for x in store.board_list()['columns']['todo']])
  with self.assertRaisesRegex(ValueError,'already a task'): store.board_task_set(p['id'],as_task=True)
  q=store.board_task_add('Another','')
  with self.assertRaisesRegex(ValueError,'not both'): store.board_task_set(q['id'],as_task=True,status='done')
  self.roster(review='off'); self.api_leader({'tasks':[{'title':'A'},{'title':'B'}]}); store.board_tick()
  with self.assertRaisesRegex(ValueError,'already broke it'): store.board_task_set(q['id'],as_task=True)
 def test_an_agents_explicit_task_skips_the_leader(self):
  self.roster(review='off'); calls=self.api_leader({'tasks':[{'title':'x'}]})
  t=store.board_add(self.w1,'Exactly this','',kind='task',size='big'); store.board_tick()
  self.assertEqual(calls,[]); got=_t(t['id']); self.assertEqual((got['kind'],got['status'],got['assignee']),('task','underway',self.es))
  self.assertIn('Added as one ready task',' '.join(e['text'] for e in got['events']))

class BoardLeaderTests(_Base):
 def stub(self,answers):
  """answers: {host: (status, content)}; returns the calls made."""
  calls=[]
  def post(url,body,headers,allow_local):
   calls.append(dict(url=url,body=json.loads(body),headers=headers,allow_local=allow_local))
   status,content=next(v for k,v in answers.items() if k in url)
   return status,json.dumps({'choices':[{'message':{'content':content}}]}) if status==200 else 'no'
  p=unittest.mock.patch.object(_board,'_board_post',side_effect=post); p.start(); self.addCleanup(p.stop)
  return calls
 def test_preference_then_usage_left_picks_the_worker(self):
  self.roster(review='off')
  store.board_agent_set(self.w2,'worker','codex',id=self.e2,rank=1); store.board_agent_set(self.w1,'worker','opencode','deepseek flash free',id=self.e1,rank=2)
  store.board_usage_set(self.w1,'opencode',90); store.board_usage_set(self.w2,'codex',30)
  roster=[(a['id'],a['rank']) for a in store.board_agents()['agents'] if a['tier']=='worker']; self.assertEqual(roster,[(self.e2,1),(self.e1,2)])
  a=store.board_task_add('First','',kind='task'); store.board_tick(); self.assertEqual(_t(a['id'])['assignee'],self.e2)   # preferred, though it has less left
  store.board_settings_set(pick_by='usage')
  b=store.board_task_add('Second','',kind='task'); store.board_tick(); self.assertEqual(_t(b['id'])['assignee'],self.e1)   # usage first
  store.board_settings_set(pick_by='preference'); store.board_usage_set(self.w2,'codex',5)
  _answer(self.w2,'done'); _answer(self.w1,'done'); store.board_tick()
  c=store.board_task_add('Third','',kind='task'); store.board_tick(); self.assertEqual(_t(c['id'])['assignee'],self.e1)   # the preferred one is low on usage
  store.board_agent_set(self.w2,'worker','codex',id=self.e2,rank=0)
  self.assertEqual([a['rank'] for a in store.board_agents()['agents'] if a['id']==self.e2],[0])
  with self.assertRaisesRegex(ValueError,'rank'): store.board_agent_set(self.w2,'worker','codex',id=self.e2,rank=99)
  for bad in (dict(pick_by='luck'),dict(mostly_online=101),dict(usually_on=-1)):
   with self.assertRaises(ValueError,msg=bad): store.board_settings_set(**bad)
 def test_workers_must_be_online_enough(self):
  self.roster(review='off'); _uptime(self.w1,0.3); _uptime(self.w2,0.9)
  a=store.board_task_add('Any','',kind='task')
  store.board_tick(); self.assertEqual(_t(a['id'])['assignee'],self.e2)   # w1 listened 30% of the week, under mostly_online 50
  [e1]=[x for x in store.board_agents()['agents'] if x['id']==self.e1]; self.assertAlmostEqual(e1['uptime'],0.3,places=1)
  self.assertNotIn('tools',e1); self.assertNotIn('tools',store.board_settings())
  store.board_settings_set(mostly_online=0); _answer(self.w2,'done'); store.board_tick()
  store.board_agent_set(self.w1,'worker','opencode','deepseek flash free',id=self.e1,rank=1)
  b=store.board_task_add('Another','',kind='task'); store.board_tick(); self.assertEqual(_t(b['id'])['assignee'],self.e1)   # 0: online little is fine
  with self.assertRaises(TypeError): store.board_task_add('Old style','',needs=['docker'])   # hub 1.64.0: computers count by their agents, not their tools
 def test_uptime_is_sampled_and_unknown_for_the_first_day(self):
  store.board_tick()
  with store.connect() as c: got={r[0] for r in c.execute('SELECT target FROM board_uptime')}
  self.assertLessEqual({'*',self.w1,self.w2,self.s},got)
  with store.connect() as c: self.assertEqual(_board._uptimes(c,time.time()).get(self.w1),None)   # watched for minutes: unknown
  _uptime(self.w1,0.75,hours=30)
  with store.connect() as c: self.assertAlmostEqual(_board._uptimes(c,time.time())[self.w1],0.75,places=1)
 def test_the_fallback_leader_breaks_it_down_when_the_leader_fails(self):
  self.roster(review='off')
  store.board_settings_set(controller=dict(backend='api',base_url='https://api.example.com/v1',model='deepseek-chat',key='sk-test-'+'d'*30),
   fallback=dict(backend='local',base_url='http://ollama:11434/v1',model='qwen2.5:7b'))
  s=store.board_settings(); self.assertEqual((s['fallback']['allow_local'],s['fallback']['key_set'],s['controller']['key_set']),(True,False,True))
  self.assertEqual([x['which'] for x in s['leaders_now']],['controller','fallback'])
  plan={'tasks':[{'title':'Image','size':'small','needs':['docker']},{'title':'Docs','depends':[1]}]}
  calls=self.stub({'api.example.com':(500,''),'ollama':(200,json.dumps(plan))})
  p=store.board_task_add('A service','An HTTP service in a container.',kind='product')
  store.board_tick(); got=_t(p['id'])
  self.assertEqual(got['status'],'todo'); self.assertIn('The leader failed',got['note']); self.assertEqual(got['avoid'],['leader:controller'])
  store.board_tick(); got=_t(p['id'])
  self.assertEqual(got['status'],'underway'); self.assertIn('The fallback leader broke it into 2 tasks',' '.join(e['text'] for e in got['events']))
  self.assertEqual([c['url'] for c in calls],['https://api.example.com/v1/chat/completions','http://ollama:11434/v1/chat/completions'])
  self.assertNotIn('Authorization',calls[1]['headers']); self.assertTrue(calls[1]['allow_local'])
  self.assertNotIn('needs',calls[1]['body']['messages'][1]['content'])
  kids=sorted((x for x in store.board_list()['columns']['todo']+store.board_list()['columns']['underway'] if x['product']==p['id']),key=lambda x:x['created'])
  self.assertEqual([k['title'] for k in kids],['Image','Docs']); self.assertNotIn('needs',kids[0])
  self.assertNotIn('sk-test',json.dumps(store.board_settings()))
 def test_a_computer_leader_goes_to_the_usually_on_computer_that_has_the_agent(self):
  self.roster(review='off')
  _info(self.w1,agents='opencode:terminal'); _info(self.w2,agents='opencode:terminal'); _info(self.s,agents='claude:terminal')
  _uptime(self.w1,0.95); _uptime(self.w2,0.4)
  store.board_settings_set(controller=dict(backend='computer',computer=''))
  [now]=store.board_settings()['leaders_now']; self.assertEqual(now['target'],self.w1); self.assertAlmostEqual(now['uptime'],0.95,places=1)
  p=store.board_task_add('A CLI','Two commands.',kind='product'); store.board_tick()
  _,prompt,agent,model=_task(self.w1); self.assertEqual((agent,model),('opencode','deepseek flash free'))
  self.assertEqual(_t(p['id'])['reviewer'],'leader:controller'); self.assertEqual(_t(p['id'])['reviewer_label'],'The leader')
  _answer(self.w1,json.dumps({'tasks':[{'title':'One'},{'title':'Two'}]})); store.board_tick()
  self.assertEqual(_t(p['id'])['status'],'underway')
 def test_when_the_leaders_computer_cannot_take_it_the_fallback_does(self):
  self.roster(review='off'); _info(self.s,agents='claude:terminal')
  store.board_settings_set(controller=dict(backend='computer',computer=self.s,agent='opencode'),
   fallback=dict(backend='api',base_url='https://openrouter.example/api/v1',model='deepseek/deepseek-chat',key='sk-test-'+'e'*30))
  self.stub({'openrouter.example':(200,json.dumps({'tasks':[{'title':'Only'}]}))})
  p=store.board_task_add('Small thing','Details.',kind='product'); store.board_tick()
  got=_t(p['id']); self.assertEqual((got['kind'],got['status'],got['title']),('task','todo','Only'))   # one task: the item became it
  self.assertIn('The fallback leader kept it as one task',' '.join(e['text'] for e in got['events']))
  store.board_settings_set(fallback=dict(backend='none'))
  q=store.board_task_add('Another','Details.',kind='product'); store.board_tick()
  got=_t(q['id']); self.assertEqual((got['status'],got['reviewer']),('underway',self.es))   # 1.117.0: the supervisor on the board takes over
  self.assertIn('Neither leader could take it (The leader: ',' '.join(e['text'] for e in got['events']))
  self.assertIn('opencode is not installed there',' '.join(e['text'] for e in got['events']))
  store.board_task_set(q['id'],status='cancelled'); store.board_tick(); store.board_settings_set(failover=False)
  q=store.board_task_add('Another','Details.',kind='product'); store.board_tick()
  got=_t(q['id']); self.assertEqual(got['status'],'todo'); self.assertIn('opencode is not installed there',got['note'])
  r=store.board_controller_test('controller'); self.assertFalse(r['ok']); self.assertIn('not installed',r['why'])
  with self.assertRaisesRegex(ValueError,'which'): store.board_controller_test('third')
 def test_each_leader_has_its_own_sealed_key(self):
  key='sk-test-'+'f'*30
  store.board_settings_set(fallback=dict(backend='api',base_url='https://api.example.com/v1',model='m',key=key))
  s=store.board_settings(); self.assertEqual((s['fallback']['key_set'],s['fallback']['key_ok'],s['controller']['key_set']),(True,True,False))
  with store.connect() as c: raw=c.execute("SELECT value FROM meta WHERE key='board_key_fallback'").fetchone()[0]
  self.assertNotIn(key,raw); self.assertNotIn(key,json.dumps(s))
  store.board_settings_set(fallback=dict(key='')); self.assertFalse(store.board_settings()['fallback']['key_set'])

def _agents(key,**agents):
 """A client's report of its agents: agents={name: [models]} or {name: dict(models=..., unattended=..., name=...)}; unattended by default."""
 store.agent_models_report(key,{k:(v if isinstance(v,dict) else dict(models=v,unattended=True)) for k,v in agents.items()})

class BoardAgentCatalogTests(_Base):
 def setUp(self):
  super().setUp()
  with store.connect() as c:   # keys other tests left listening would count as computers that have the agent: only this test's listen
   c.execute('DELETE FROM routing_seen WHERE device NOT IN (?,?,?)',(self.w1,self.w2,self.s))
 def _docker_project(self):
  from hubstore import environments as env
  old=env.environment_defaults()
  self.addCleanup(env.environment_defaults_set,old)
  env.environment_defaults_set(dict(old,enabled=True,profile='python',controller=True))
  return store.create_project('Docker placement '+self.t)['id']
 def _docker_report(self,*profiles):
  return dict(ready=True,reason='ready',profiles=list(profiles),cpus=4,memory_mb=4096,load=None)
 def test_parallel_worker_proposals(self):
  """Two concurrent receivers, one project, no writes before approval. The live variant is explicit."""
  import sys, os, tempfile, concurrent.futures, threading
  from unittest.mock import patch
  from contextlib import nullcontext
  from pathlib import Path
  root=Path(__file__).resolve().parents[1]
  sys.path.insert(0,str(root/'client'))
  self.addCleanup(sys.path.remove,str(root/'client'))
  from aihubclient import project_worker as pw
  live=os.getenv('AIHUB_PARALLEL_SMOKE')=='1'
  project=self._docker_project()
  initial=store.get_project(project,history=False)
  self.assertFalse(initial['manifest'])
  base=initial['revision']
  store.board_settings_set(review='off',any_agent=False,parallel=2,merge_reviewed=False)
  keys=(self.w1,self.w2)
  for key in keys:
   store.board_agent_set(key,'strong','opencode')
   store.prompt_handoffs_poll(key,capabilities=dict(self._docker_report('python'),opencode_stack=True))
  tids=[store.board_task_add('Parallel '+str(i),project_id=project,kind='task',size='big')['id'] for i in range(2)]
  store.board_tick()
  ids=[_t(t)['handoff'] for t in tids]
  self.assertTrue(all(ids))
  barrier=threading.Barrier(2,timeout=30)
  def run(i):
   hid=ids[i]
   key=next(k for k in keys if any(t['id']==hid for t in store.prompt_handoffs_poll(k)['waiting']))
   task=store.prompt_handoff_claim(key,hid,development=True)
   task['environment'].update(profile='base',network=False,request_limit=8,minutes=3)
   task['model']=(pw.LOW,pw.MEDIUM[1])[i]
   path=f'worker_{i}.txt'
   diff=f'--- /dev/null\n+++ b/{path}\n@@ -0,0 +1 @@\n+ready-{i}\n'
   task['prompt']='Write only the following unified diff, exactly as provided, to /task/out/hub-changes.patch. No other actions.\n'+diff
   class Local:
    def api(self,op,**args):
     if op=='get_project':return store.get_project(**args)
     if op=='prompt_handoff_report':return
     if op!='propose_change':raise AssertionError(op)
     if args['edits']!=[dict(path=path,content=f'ready-{i}\n')]:raise AssertionError('Unexpected worker edit')
     self.change=store.propose_change(auth=key,**args)
     return self.change
    def log(self,message): print(message)
   hub=Local()
   with tempfile.TemporaryDirectory() as tmp:
    barrier.wait()
    answer=pw.execute(hub,task,Path(tmp).resolve(),dict(opencode_stack=str(root/'deploy/opencode'),opencode_review='proposal',minutes=3))
   store.prompt_handoff_reply(key,hid,answer)
   return hub.change['id']
  def fake(hub,task,folder,opts):
   return 'ready',task['prompt'].split('\n',1)[1],base
  with nullcontext() if live else patch.object(pw,'_run',fake):
   with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    futures=[pool.submit(run,i) for i in range(2)]
    refs=[]; outcomes=[]
    for model,future in zip((pw.LOW,pw.MEDIUM[1]),futures):
     try:
      refs.append(future.result())
      outcomes.append(model+' proposal staged')
     except pw.WorkerExit as exc:
      outcomes.append(str(exc))
     except Exception as exc:
      if not live: raise
      outcomes.append(model+' did not stage a proposal ('+type(exc).__name__+')')
    self.assertEqual(len(refs),2,' | '.join(outcomes))
  self.assertEqual(len(set(refs)),2)
  store.board_tick()
  self.assertEqual(store.get_project(project,history=False)['revision'],base)
  self.assertEqual([_t(t)['status'] for t in tids],['underway','underway'])
  for ref in reversed(refs):store.approval_approve(ref)
  store.board_tick()
  self.assertEqual([_t(t)['status'] for t in tids],['done','done'])
  self.assertEqual(store.get_project(project,history=False)['revision'],base+2)
  for i in range(2):
   self.assertEqual(store.read_file(project,f'worker_{i}.txt')['text'],f'ready-{i}\n')

 def test_combined_candidate_rejects_races_and_overlaps(self):
  p=self._docker_project()
  store.board_settings_set(review='off',any_agent=False,parallel=2)
  store.board_agent_set(self.w1,'strong','opencode',max_parallel=2)
  store.prompt_handoffs_poll(self.w1,capabilities=dict(self._docker_report('python'),opencode_stack=True))
  ids=[store.board_task_add('Check '+str(i),project_id=p,kind='task',size='big')['id'] for i in range(2)]
  store.board_tick()
  attempts=[_t(i)['handoff'] for i in ids]
  for hid in attempts: store.prompt_handoff_claim(self.w1,hid,development=True)
  base=store.get_project(p,history=False)['revision']
  def submit(i,name,**options):
   return store.propose_change(p,base,'worker_'+attempts[i],[dict(path=name,content='ok')],auth=self.w1,worker_handoff=attempts[i],**options)
  before=submit(1,'b',integration_preview=True)
  first=submit(0,'a')
  with self.assertRaisesRegex(ValueError,'overlap'): submit(1,'a',integration_preview=True)
  with self.assertRaisesRegex(ValueError,'moved'): submit(1,'b',checked_candidate=before['check'])
  combined=submit(1,'b',integration_preview=True)
  self.assertEqual(combined['texts'],{'a':'ok','b':'ok'})
  self.assertEqual(store.get_project(p,history=False)['revision'],base)
  second=submit(1,'b',checked_candidate=combined['check'])
  checks=_board.board_insights()['checks']
  self.assertEqual((checks[0]['count'],checks[0]['stale']),(2,False))
  store.approval_decline(first['id'])
  self.assertTrue(_board.board_insights()['checks'][0]['stale'])
  store.approval_decline(second['id'])

 def test_worker_proposal_waits_for_approval(self):
  self._stage_worker(True)
 def _staged(self,path='new.txt'):
  """A board task in a Docker project whose OpenCode worker staged its change and answered: (project, task id, change, base revision)."""
  p=self._docker_project()
  store.board_settings_set(review='off',any_agent=False)
  store.board_agent_set(self.w1,'strong','opencode')
  store.prompt_handoffs_poll(self.w1,capabilities=dict(self._docker_report('python'),opencode_stack=True))
  tid=store.board_task_add('Build',project_id=p,kind='task',size='big')['id']
  store.board_tick()
  hid=_t(tid)['handoff']
  store.prompt_handoff_claim(self.w1,hid,development=True)
  base=store.get_project(p,history=False)['revision']
  change=store.propose_change(p,base,'worker_'+hid,[{'path':path,'content':'hello'}],auth=self.w1,worker_handoff=hid)
  store.prompt_handoff_reply(self.w1,hid,'Submitted for approval')
  return p,tid,change,base
 def test_reviewed_worker_change_merges_by_itself(self):
  """1.105.0 (Erek, Dec 14: "it should not req for approval, the agent should merge it automatically"; "Approval should only be asked at
  the end if user wants to deploy"): with merge_reviewed on (the default) the board lands a worker's staged change once its run and review
  are done, and the task finishes, with nothing left in Approvals."""
  self.assertTrue(store.board_settings()['merge_reviewed'])
  p,tid,change,base=self._staged()
  got=store.board_tick(); self.assertEqual(got['merged'],1)
  self.assertEqual(store.get_project(p,history=False)['revision'],base+1)
  self.assertEqual(store.read_file(p,'new.txt')['text'],'hello')
  self.assertNotIn(change['id'],[x['id'] for x in store.approvals_inbox()['waiting']])
  store.board_tick()
  t=_t(tid); self.assertEqual(t['status'],'done')
  self.assertTrue(any(e['text'].startswith('Merged '+change['id']+' by itself') for e in t['events']),t['events'])
 def test_a_change_that_no_longer_applies_waits_for_a_person(self):
  """1.105.0: when the project moved under the staged change and they clash, the board does not force it: the change waits (in Approvals
  or on the clash screen) and the task is not marked done."""
  p,tid,change,base=self._staged()
  theirs='someone else '+self.t   # not a plain word: every test shares one database and its blobs
  store.patch_files(p,base,'Someone else',[{'path':'new.txt','content':theirs}])
  store.board_tick(); store.board_tick()
  self.assertEqual(store.read_file(p,'new.txt')['text'],theirs)
  self.assertNotEqual(_t(tid)['status'],'done')
  left=[x['id'] for x in store.approvals_inbox()['waiting'] if x['project']==p]
  self.assertTrue(left)
  for id in left: store.approval_decline(id)   # leave no clash behind for the other tests' Approvals lists
 def test_merge_reviewed_off_keeps_the_approval(self):
  store.board_settings_set(merge_reviewed=False); self.assertFalse(store.board_settings()['merge_reviewed'])
  p,tid,change,base=self._staged()
  store.board_tick(); store.board_tick()
  self.assertEqual(store.get_project(p,history=False)['revision'],base)
  self.assertIn('Waiting for Approvals',_t(tid)['note'])
  store.approval_decline(change['id'])   # leave nothing waiting for the other tests' Approvals lists
  with self.assertRaisesRegex(ValueError,'merge_reviewed'): store.board_settings_set(merge_reviewed='yes')
  with self.assertRaisesRegex(ValueError,'opencode_stacks'): store.board_settings_set(opencode_stacks=11)
 def test_declined_worker_proposal_needs_attention(self):
  self._stage_worker(False)
 def test_profile_only_controller(self):
  p=self._docker_project()
  t=store.board_task_add('Select runtime',project_id=p,profile_only=True)
  with store.connect() as c:
   row=_board._row(c,t['id'])
   self.assertIn('environment',_board._breakdown_prompt(c,row))
   _board._broken_down(c,row,'{"environment":"node"}',row['created']+1)
   self.assertEqual(_board.environments.describe(c,p)['profile'],'node')
   self.assertEqual(_board._row(c,t['id'])['status'],'done')
   self.assertFalse(c.execute('SELECT 1 FROM board_tasks WHERE product=?',(t['id'],)).fetchone())
  with self.assertRaises(ValueError): store.board_task_add('Override',project_id=p,profile_only=True)

 def test_board_deploy_after_completion(self):
  p=self._docker_project()
  with self.assertRaises(ValueError): store.board_task_add('Build',project_id=p,deploy_after=True)
  store.home_set(p,self.s)
  t=store.board_task_add('Build',project_id=p,deploy_after=True)
  with self.assertRaises(ValueError): store.board_task_add('Duplicate',project_id=p,deploy_after=True)
  store.patch_files(p,0,'Report',[{'path':'a.py','content':'pass'}])
  self.assertFalse(store.tasks_claim(self.s))
  self.assertFalse(any(r['project']==p for r in store.deploys_held()))
  with store.connect() as c: key=c.execute("SELECT id FROM tasks WHERE project=? AND status='held'",(p,)).fetchone()[0]
  with self.assertRaises(ValueError): store.deploy_approve(key,1)
  store.patch_files(p,1,'Review',[{'path':'a.py','content':'pass # updated'}])
  store.board_task_set(t['id'],status='done')
  self.assertIn(key,[r['id'] for r in store.deploys_held()])
  with self.assertRaises(ValueError): store.deploy_approve(key,1)
  store.deploy_approve(key,2)
  self.assertEqual([r['revision'] for r in store.tasks_claim(self.s)],[2])
  self.assertFalse(store.tasks_claim(self.s))

 def test_missing_deployment_receipt_does_not_execute_again(self):
  p=self._docker_project()
  store.home_set(p,self.s)
  t=store.board_task_add('Build',project_id=p,deploy_after=True)
  store.patch_files(p,0,'Report',[{'path':'a.py','content':'pass'}])
  store.board_task_set(t['id'],status='done')
  key=next(r['id'] for r in store.deploys_held() if r['project']==p)
  store.deploy_approve(key,1)
  self.assertEqual(len(store.tasks_claim(self.s)),1)
  with store.connect() as c: c.execute('UPDATE tasks SET claimed=1 WHERE id=?',(key,))
  self.assertFalse(store.tasks_claim(self.s))
  with store.connect() as c: self.assertEqual(c.execute('SELECT status FROM tasks WHERE id=?',(key,)).fetchone()[0],'failed')

 def test_cancelled_deployment(self):
  p=self._docker_project()
  store.home_set(p,self.s)
  t=store.board_task_add('Build',project_id=p,deploy_after=True)
  store.patch_files(p,0,'Report',[{'path':'a.py','content':'pass'}])
  store.board_task_set(t['id'],status='cancelled')
  self.assertFalse(store.tasks_claim(self.s))
  self.assertFalse(any(r['project']==p for r in store.deploys_held()))

 def test_required_project_review(self):
  from hubstore import environments as env
  p=self._docker_project()
  with self.assertRaises(ValueError): env.project_environment_set(p,'python','',False,True)
  policy=env.project_environment_set(p,'python','python',False,True)
  self.assertEqual(policy['review_floor'],'required')
  self.assertEqual(policy['check_preset'],'python')
  store.board_settings_set(review='off',any_agent=False)
  store.board_agent_set(self.w1,'strong','opencode')
  store.prompt_handoffs_poll(self.w1,capabilities=dict(self._docker_report('python'),opencode_stack=True))
  tid=store.board_task_add('Build',project_id=p,kind='task',size='big')['id']
  store.board_tick()
  self.assertFalse(_t(tid)['handoff'])
  store.prompt_handoffs_poll(self.w1,capabilities=dict(self._docker_report('python'),opencode_stack=True,required_review=True))
  store.board_tick()
  hid=_t(tid)['handoff']
  store.prompt_handoff_claim(self.w1,hid,development=True)
  args=dict(project_id=p,base_revision=0,title='Worker',edits=[dict(path='x.py',content='pass')],auth=self.w1,worker_handoff=hid)
  with self.assertRaisesRegex(ValueError,'independent approval'): store.propose_change(**args)
  check=store.propose_change(**args,integration_preview=True)['check']
  with self.assertRaisesRegex(ValueError,'independent approval'): store.propose_change(**args,checked_candidate=check)
  self.assertIn('id',store.propose_change(**args,checked_candidate=check,reviewed_candidate=check))
  self.assertFalse(env.project_environment_set(p,'python','python',False,False)['require_review'])

 def test_project_check_policy(self):
  from hubstore import environments as env
  p=self._docker_project()
  set_policy=env.project_environment_set
  self.assertTrue(set_policy(p,'python','python',True)['check_repair'])
  with self.assertRaises(ValueError): set_policy(p,'node','python',True)
  self.assertEqual(set_policy(p,'python')['check_preset'],'python')
  self.assertFalse(set_policy(p,'auto','',True)['check_repair'])

 def _stage_worker(self,approve):
  p=self._docker_project()
  store.board_settings_set(review='off',any_agent=False,merge_reviewed=False)
  store.board_agent_set(self.w1,'strong','opencode')
  store.prompt_handoffs_poll(self.w1,capabilities=dict(self._docker_report('python'),opencode_stack=True))
  tid=store.board_task_add('Build',project_id=p,kind='task',size='big')['id']
  store.board_tick()
  hid=_t(tid)['handoff']
  store.prompt_handoff_claim(self.w1,hid,development=True)
  store.prompt_handoff_report(self.w1,hid,'running','OpenCode work deeprelay/deepseek-v4.1-flash requests 3/32')
  insights=_board.board_insights()
  r=next(x for x in insights['runs'] if x['id']==tid)
  self.assertEqual((r['used'],r['limit']),(3,32))
  self.assertNotIn('base_url',insights['control']['controller'])
  store.prompt_handoff_report(self.w1,hid,'running','private detail')
  self.assertNotIn('private detail',str(_board.board_insights()['runs']))
  base=store.get_project(p,history=False)['revision']
  def submit(key):
   return store.propose_change(p,base,'worker_'+hid,[{'path':'new.txt','content':'hello'}],auth=key,worker_handoff=hid)
  with self.assertRaises(ValueError): submit(self.w2)
  proposal=submit(self.w1)
  with self.assertRaises(ValueError): submit(self.w1)
  store.prompt_handoff_reply(self.w1,hid,'Submitted for approval')
  store.board_tick()
  self.assertEqual(_t(tid)['status'],'underway')
  self.assertEqual(store.get_project(p,history=False)['revision'],base)
  from hubstore import board
  with store.connect() as c:
   self.assertNotIn(_t(tid)['assignee'],board._load(c))
  if not approve:
   store.approval_decline(proposal['id'])
   store.board_tick()
   self.assertEqual(_t(tid)['status'],'needs_you')
   self.assertEqual(store.get_project(p,history=False)['revision'],base)
   return
  store.approval_approve(proposal['id'])
  store.board_tick()
  self.assertEqual(_t(tid)['status'],'done')
  self.assertEqual(store.get_project(p,history=False)['revision'],base+1)

 def test_docker_work_and_breakdown_prompts_say_the_container_has_no_internet(self):
  """1.104.7: OpenCode works offline, so the worker is told not to install, and the leader to write checks that run there."""
  project=self._docker_project()
  store.board_settings_set(review='off',any_agent=False)
  store.board_agent_set(self.w1,'strong','opencode')
  store.prompt_handoffs_poll(self.w1,capabilities=dict(self._docker_report('python'),opencode_stack=True))
  tid=store.board_task_add('Build',project_id=project,kind='task',size='big')['id']
  store.board_tick()
  task=store.prompt_handoff_claim(self.w1,_t(tid)['handoff'],development=True)
  self.assertIn('no internet access',task['prompt'])
  self.assertIn('Do not try to install or download anything',task['prompt'])
  self.assertIn('Node.js 22',task['prompt'])
  from hubstore import board
  with store.connect() as c:
   line=board._docker_work_line(c,project)
   self.assertIn("Write each task's check so it runs there",line)
   self.assertEqual(board._docker_work_line(c,''),'')
   self.assertNotIn('internet',board._work_prompt(c,dict(_t(tid),project=''),None))

 def test_stack_only_accepts_opencode_and_big_tasks_use_vibe(self):
  project=self._docker_project()
  store.board_settings_set(review='off',any_agent=False)
  store.board_agent_set(self.w1,'strong','codex')
  store.prompt_handoffs_poll(self.w1,capabilities=dict(self._docker_report('python'),opencode_stack=True))
  tid=store.board_task_add('Build',project_id=project,kind='task',size='big')['id']
  store.board_tick()
  self.assertEqual(_t(tid)['status'],'todo')
  store.board_agent_set(self.w1,'strong','opencode')
  store.board_tick()
  task=store.prompt_handoff_claim(self.w1,_t(tid)['handoff'],development=True)
  self.assertEqual((task['agent'],task['worker_tier']),('opencode','medium'))

 def test_docker_placement_waits_for_the_default_profile_but_scratch_work_can_run(self):
  from hubstore import environments as env
  self.roster(review='off')
  project=self._docker_project()
  job=store.board_task_add('Test Python',project_id=project,kind='task')['id']
  store.board_tick()
  self.assertEqual(_t(job)['status'],'todo')
  self.assertIn('docker',_t(job)['note'].lower())
  scratch=store.create_project('Scratch '+self.t)['id']
  env.project_environment_set(scratch,'scratch')
  normal=store.board_task_add('Test without Docker',project_id=scratch,kind='task')['id']
  store.board_tick()
  self.assertEqual(_t(normal)['status'],'underway')
  self.assertEqual(_t(job)['handoff'],'')
  _answer(self.w1,'finished')
  store.prompt_handoffs_poll(self.w1,capabilities=self._docker_report('base'))
  store.board_tick()
  self.assertEqual(_t(job)['handoff'],'')
  store.prompt_handoffs_poll(self.w2,capabilities=self._docker_report('base','python'))
  store.board_tick()
  self.assertEqual(_t(job)['assignee'],self.e2)
  claim=store.prompt_handoff_claim(self.w2,_task(self.w2)[0],development=True)
  self.assertEqual(claim['environment']['profile'],'python')
 def test_docker_placement_rejects_stale_reports_even_when_receiver_is_listening(self):
  from hubstore import worker_status
  self.roster(review='off')
  project=self._docker_project()
  with store.connect() as c:
   worker_status.record(c,self.w1,self._docker_report('python'),time.time()-241)
  _listen(self.w1)
  job=store.board_task_add('Await new report',project_id=project,kind='task')['id']
  store.board_tick()
  self.assertEqual(_t(job)['status'],'todo')
  store.prompt_handoffs_poll(self.w1,capabilities=self._docker_report('python'))
  store.board_tick()
  self.assertEqual(_t(job)['assignee'],self.e1)
 def test_docker_any_computer_filters_before_ranking_and_rechecks_the_claiming_key(self):
  from hub_tests.prompt_handoff_cases import _bind
  from hashlib import sha256
  project=self._docker_project()
  fp=sha256(self.t.encode()).hexdigest()
  for key in (self.w2,self.s): _bind(key,fp,'shared-'+self.t)
  for key in (self.w1,self.w2,self.s): _agents(key,codex=['gpt-5'])
  store.board_settings_set(review='off',any_agent=False)
  store.board_agent_set('','worker','codex','gpt-5')
  store.board_usage_set(self.w1,'codex',90)
  store.board_usage_set(self.w2,'codex',40)
  store.prompt_handoffs_poll(self.w2,capabilities=self._docker_report('python'))
  job=store.board_task_add('Run on a capable key',project_id=project,kind='task')['id']
  store.board_tick()
  hid=_task(self.w2)[0]
  self.assertEqual(_t(job)['handoff'],hid)
  with self.assertRaises(ValueError): store.prompt_handoff_claim(self.s,hid,development=True)
  self.assertEqual(store.prompt_handoff_claim(self.w2,hid,development=True)['project'],project)
 def test_computers_report_their_agents_and_models(self):
  self.assertIn('agent_models_report',operations.DEVICE); self.assertNotIn('agent_models_report',operations.ADMIN)
  _agents(self.w1,claude=dict(name='Claude Code',models=['opus','sonnet','haiku','fable','mythos'],unattended=True),
   opencode=['opencode/deepseek-v4-flash-free','vibe/mistral-large-4','vibe/glm-5.3'],devin=dict(models=[],unattended=False))
  _agents(self.w2,codex=dict(name='Codex',models=['gpt-sol'],unattended=True),claude=['opus','sonnet'])
  inst={d['agent']:d for d in store.board_settings()['installed']}
  self.assertEqual(inst['claude']['name'],'Claude Code'); self.assertEqual(inst['claude']['models'],['opus','sonnet','haiku','fable','mythos'])
  mine=lambda d:sorted(p['target'] for p in d['computers'] if p['target'] in (self.w1,self.w2,self.s))   # other tests' keys are listed too
  self.assertEqual(mine(inst['claude']),sorted([self.w1,self.w2]))
  self.assertIn('vibe/mistral-large-4',inst['opencode']['models']); self.assertEqual(inst['codex']['models'],['gpt-sol'])
  [dv]=[p for p in inst['devin']['computers'] if p['target']==self.w1]; self.assertFalse(dv['unattended']); self.assertTrue(dv['reported'])
  self.assertEqual({d['agent'] for d in store.board_agents()['installed']},set(inst))
  _info(self.s,agents='gemini:terminal')   # 1.73.0: an older client names its agents but no models: reported false, so the portal says to update it
  [gm]=[p for p in {d['agent']:d for d in store.board_settings()['installed']}['gemini']['computers'] if p['target']==self.s]; self.assertFalse(gm['reported'])
  _agents(self.w2,codex=['gpt-sol'])   # the whole list replaces the last one
  self.assertEqual(mine({d['agent']:d for d in store.board_settings()['installed']}['claude']),[self.w1])
  from hubstore import task_routing
  with store.connect() as c: rx={x['id']:x for x in task_routing._receivers(c,time.time(),task_routing._ropts(c))}
  self.assertIn('opencode',rx[self.w1]['agents']); self.assertEqual(rx[self.w1]['unattended'],{'claude','opencode'})
  self.assertEqual(rx[self.s]['unattended'],None)   # nothing reported: older client, nothing is held against it
  for bad in ({'Bad Name':[]},{'claude':['x'*121]},{'claude':'opus'},{f'a{i}':[] for i in range(41)},{'claude':dict(models=[],unattended='yes')},[]):
   with self.assertRaises(ValueError,msg=bad): store.agent_models_report(self.w1,bad)
  with self.assertRaisesRegex(ValueError,'computer key'): store.agent_models_report('web',{})
  self.assertTrue(_board.model_matches('mistral large 4',['vibe/mistral-large-4'])); self.assertFalse(_board.model_matches('fable',['opus']))
  self.assertTrue(_board.model_matches('',[]))
 def test_the_leader_is_any_installed_agent_with_the_model_asked_for(self):
  _agents(self.w1,claude=['opus','sonnet','fable']); _agents(self.w2,claude=['opus','sonnet'],codex=[])
  _uptime(self.w1,0.85); _uptime(self.w2,0.99)
  store.board_settings_set(controller=dict(backend='computer',computer='',agent='claude',computer_model='fable'),
   fallback=dict(backend='computer',computer='',agent='codex',computer_model='gpt-sol'))
  now={x['which']:x for x in store.board_settings()['leaders_now']}
  self.assertEqual(now['controller']['target'],self.w1)   # only w1 offers fable, though w2 is online more
  self.assertEqual(now['fallback']['target'],self.w2)   # codex lists no models there: the model is not held against it
  p=store.board_task_add('A CLI','Two commands.',kind='product'); store.board_tick()
  _,prompt,agent,model=_task(self.w1); self.assertEqual((agent,model),('claude','fable')); self.assertIn('Answer with JSON only',prompt)
  store.board_settings_set(controller=dict(computer_model='mythos'))
  now={x['which']:x for x in store.board_settings()['leaders_now']}
  self.assertEqual(now['controller']['target'],''); self.assertIn('a model like mythos',now['controller']['why'])
  store.board_settings_set(controller=dict(computer=self.w2,computer_model='fable'))
  now={x['which']:x for x in store.board_settings()['leaders_now']}
  self.assertIn('no model like fable',now['controller']['why'])
  _agents(self.w1,claude=dict(models=['fable'],unattended=False)); store.board_settings_set(controller=dict(computer=''))
  now={x['which']:x for x in store.board_settings()['leaders_now']}
  self.assertEqual(now['controller']['target'],'')   # claude cannot run unattended there
 def test_a_worker_any_computer_with_the_agent_and_model_may_take(self):
  _agents(self.w1,opencode=['opencode/deepseek-v4-flash-free']); _agents(self.w2,opencode=['opencode/deepseek-v4-flash-free','vibe/mistral-large-4'])
  _agents(self.s,opencode=['vibe/mistral-large-4'],claude=['opus','sonnet'])
  store.board_settings_set(review='off')
  with self.assertRaisesRegex(ValueError,'Name the agent'): store.board_agent_set('','worker')
  e=store.board_agent_set('','worker','opencode','mistral large 4',max_parallel=3)
  self.assertEqual((e['target'],e['target_label']),('','Any computer that has it'))
  [row]=store.board_agents()['agents']; self.assertTrue(row['listening']); self.assertIn(row['goes_to'],(self.w2,self.s))
  store.board_usage_set(self.s,'opencode',90); store.board_usage_set(self.w2,'opencode',40)
  a=store.board_task_add('Docs page','',kind='task')
  store.board_tick(); got=_t(a['id']); self.assertEqual(got['assignee'],e['id'])
  _,_,agent,model=_task(self.s); self.assertEqual((agent,model),('opencode','mistral large 4'))   # the most usage left, and the model there
  self.assertIn('Any computer with opencode',got['assignee_label'])
  hid,_,_,_=_task(self.s); store.prompt_handoff_reply(self.s,hid,'cannot do that here',True); store.board_tick()
  got=_t(a['id']); self.assertEqual(got['avoid'],[e['id']+'@'+self.s]); self.assertEqual(got['status'],'underway')   # tried on another computer
  _,_,agent,_=_task(self.w2); self.assertEqual(agent,'opencode')
  b=store.board_task_add('Second','',kind='task')
  store.board_agent_set('','worker','opencode','qwen coder',id=e['id'],max_parallel=3); store.board_tick()
  got=_t(b['id']); self.assertEqual(got['status'],'todo'); self.assertIn('no model like qwen coder',got['note'])
  w=store.board_agent_set('','strong','claude','sonnet'); self.assertEqual(w['target'],'')
  with self.assertRaisesRegex(ValueError,'already on the roster'): store.board_agent_set('','strong','claude','sonnet')
 def test_a_docker_projects_leader_plans_on_the_hosts_own_agent_and_the_work_stays_in_docker(self):
  """1.104.2 (Erek): the leader that breaks a Docker project's item down is the computer's own Claude or Codex, outside Docker, even where
  no computer is ready for Docker; its tasks then go to the OpenCode stack."""
  project=self._docker_project()
  _agents(self.w1,claude=['opus'],codex=[]); _agents(self.w2,opencode=[]); _agents(self.s,opencode=[])
  store.board_settings_set(review='off',controller=dict(backend='computer',computer='',agent='claude',computer_model=''),
   fallback=dict(backend='computer',computer='',agent='codex',computer_model=''))
  store.prompt_handoffs_poll(self.w2,capabilities=dict(self._docker_report('python'),opencode_stack=True))
  p=store.board_task_add('A site','Two pages.',project_id=project,kind='product'); store.board_tick()
  got=_t(p['id']); self.assertEqual((got['status'],got['reviewer']),('underway','leader:controller'))
  self.assertFalse([w for w in store.prompt_handoffs_poll(self.w2)['waiting'] if w['from_device']=='web'])
  hid,_,agent,_=_task(self.w1); self.assertEqual(agent,'claude')
  task=store.prompt_handoff_claim(self.w1,hid,development=True)   # clients send development for every project task
  self.assertNotIn('environment',task); self.assertNotIn('worker_tier',task)   # on the host: no Docker report asked for
  store.prompt_handoff_reply(self.w1,hid,json.dumps({'tasks':[{'title':'Home page'},{'title':'About page'}]}))
  store.board_agent_set('','worker','opencode',''); store.board_tick()
  titles=sorted(x['title'] for col in store.board_list()['columns'].values() for x in col if x['project']==project)
  self.assertEqual(titles,['About page','Home page'])
  work=[w for w in store.prompt_handoffs_poll(self.w2)['waiting'] if w['from_device']=='web']
  self.assertTrue(work); self.assertEqual({w['agent'] for w in work},{'opencode'})   # the work goes to the stack
  self.assertFalse([w for w in store.prompt_handoffs_poll(self.w1)['waiting'] if w['from_device']=='web'])
 def test_a_full_model_id_matches_its_alias_and_goes_out_in_lower_case(self):
  """1.104.3: Erek's leader was Claude with Claude-Opus-5-5, and Claude Code reports only its aliases (opus, sonnet ...), so every
  computer was passed over. A full id now matches its family's alias and goes to the client as claude-opus-5-5."""
  self.assertTrue(_board.model_matches('Claude-Opus-5-5',['opus','sonnet']))
  self.assertTrue(_board.model_matches('claude-opus-5-5',['opus']))
  self.assertFalse(_board.model_matches('fable',['opus'])); self.assertFalse(_board.model_matches('claude-fable-5-2',['opus','sonnet']))
  self.assertEqual(_board.model_to_send('Claude-Opus-5-5',['opus','sonnet']),'claude-opus-5-5')
  self.assertEqual(_board.model_to_send('claude opus',['opus']),'opus')
  self.assertEqual(_board.model_to_send('opus',['opus']),'opus'); self.assertEqual(_board.model_to_send('Claude-Opus-5-5',[]),'Claude-Opus-5-5')
  self.assertEqual(_board.model_to_send('mistral large 4',['vibe/mistral-large-4']),'mistral large 4')
  project=self._docker_project()
  _agents(self.w1,claude=['opus','sonnet'],codex=[]); _agents(self.w2,opencode=[]); _agents(self.s,opencode=[])
  store.board_settings_set(review='off',controller=dict(backend='computer',computer='',agent='claude',computer_model='Claude-Opus-5-5'),
   fallback=dict(backend='computer',computer='',agent='codex',computer_model=''))
  store.prompt_handoffs_poll(self.w2,capabilities=dict(self._docker_report('python'),opencode_stack=True))
  p=store.board_task_add('A site','Two pages.',project_id=project,kind='product'); store.board_tick()
  self.assertEqual(_t(p['id'])['reviewer'],'leader:controller')
  _,_,agent,model=_task(self.w1); self.assertEqual((agent,model),('claude','claude-opus-5-5'))
 def test_the_board_says_why_the_leaders_own_agent_was_passed_over(self):
  """1.104.3: when the stack breaks a Docker project's item down, the item's history says why each leader's own agent could not (here a
  model Claude does not list there), so nobody has to guess."""
  project=self._docker_project()
  _agents(self.w1,claude=['sonnet']); _agents(self.w2,opencode=[]); _agents(self.s,opencode=[])
  store.board_settings_set(review='off',controller=dict(backend='computer',computer='',agent='claude',computer_model='Claude-Opus-5-5'),
   fallback=dict(backend='none'))
  store.prompt_handoffs_poll(self.w2,capabilities=dict(self._docker_report('python'),opencode_stack=True))
  p=store.board_task_add('A site','Two pages.',project_id=project,kind='product'); store.board_tick()
  texts=[e['text'] for e in _t(p['id'])['events']]
  self.assertTrue(any('(OpenCode in Docker)' in x for x in texts),texts)
  passed=[x for x in texts if x.startswith('Passed over: ')]
  self.assertEqual(len(passed),1,texts); self.assertIn('claude there has no model like Claude-Opus-5-5',passed[0])
 def test_a_docker_projects_leader_breaks_it_down_on_the_opencode_stack(self):
  """1.104.1: no computer has the leader's agent (claude) or the fallback's (codex), and the only computer ready for Docker runs only
  OpenCode: the item went nowhere. The stack now breaks it down with OpenCode and the medium model."""
  project=self._docker_project()
  _agents(self.w1,opencode=[]); _agents(self.s,opencode=[])   # neither Claude nor Codex anywhere
  _agents(self.w2,opencode=[])
  store.board_settings_set(review='off',controller=dict(backend='computer',computer='',agent='claude',computer_model=''),
   fallback=dict(backend='computer',computer='',agent='codex',computer_model=''))
  p=store.board_task_add('A site','Two pages.',project_id=project,kind='product'); store.board_tick()
  got=_t(p['id']); self.assertEqual(got['status'],'todo'); self.assertIn('ready receiver',got['note'])   # nothing ready for Docker yet
  store.prompt_handoffs_poll(self.w2,capabilities=dict(self._docker_report('python'),opencode_stack=True)); store.board_tick()
  got=_t(p['id']); self.assertEqual((got['status'],got['reviewer']),('underway','leader:controller'))
  rows=[w for w in store.prompt_handoffs_poll(self.w2)['waiting'] if w['from_device']=='web']
  self.assertEqual([(w['agent'],w['model'],w['to_device']) for w in rows],[('opencode','',self.w2)])
  self.assertFalse([w for w in store.prompt_handoffs_poll(self.w1)['waiting'] if w['from_device']=='web'])
  task=store.prompt_handoff_claim(self.w2,rows[0]['id'],development=True); self.assertEqual(task['worker_tier'],'medium')
  reply=('OpenCode vibe/mistral-large-4 | source revision 1\nWorker report (unverified)\nRead {README.md} and [docs].\n\n'
   +json.dumps({'tasks':[{'title':'Home page'},{'title':'About page'}]}))
  store.prompt_handoff_reply(self.w2,rows[0]['id'],reply); store.board_tick()
  titles=sorted(x['title'] for col in store.board_list()['columns'].values() for x in col if x['project']==project)
  self.assertEqual(titles,['About page','Home page'])
 def test_work_on_the_computer_does_not_hold_up_its_opencode_stack(self):
  """1.104.4: Erek's Jobsite item was broken into tasks, but the first one waited "busy with board work": a README refresh ran on
  eg-server's own Claude, and the board counted the OpenCode stack's containers and the computer as one. A busy supervisor that can never
  work in Docker also kept the stack from being asked. Work in the stack and on the computer now count apart."""
  store.board_settings_set(review='off',any_agent=True,parallel=4,opencode_stacks=1)
  e=store.board_agent_set(self.w1,'strong','claude','opus',max_parallel=1)['id']   # the computer's own Claude: no Docker work
  _info(self.w1,client='aihub-1.54.0'); _agents(self.w1,claude=['opus'],opencode=[])
  store.prompt_handoffs_poll(self.w1,capabilities=dict(self._docker_report('python'),opencode_stack=True))
  plain=store.board_task_add('Refresh the README','',kind='task'); store.board_tick()
  self.assertEqual((_t(plain['id'])['status'],_t(plain['id'])['assignee']),('underway',e))
  project=self._docker_project()
  a=store.board_task_add('Scaffold','',project_id=project,kind='task',size='big')
  b=store.board_task_add('Models','',project_id=project,kind='task',size='big'); store.board_tick()
  got=_t(a['id']); self.assertEqual((got['status'],got['assignee']),('underway','any:opencode@'+self.w1),got['note'])
  with store.connect() as c: row=c.execute('SELECT agent,to_device FROM prompt_handoffs WHERE id=?',(got['handoff'],)).fetchone()
  self.assertEqual(tuple(row),('opencode',self.w1))
  got=_t(b['id']); self.assertEqual(got['status'],'todo'); self.assertIn('busy with board work',got['note'])   # one task in the stack at a time
  self.assertIn('no computer has claude for Docker work',got['note']); self.assertNotIn('ready receiver',got['note'])
 def test_several_opencode_containers_run_at_once_on_one_computer(self):
  """1.105.0 (Erek, Dec 14: "multiple containers should be able to run at once allowing multiple tasks"): opencode_stacks lets one computer
  run that many OpenCode stacks for a Docker project's tasks at once (the client starts each in its own containers); the rest wait."""
  self.assertEqual(store.board_settings()['opencode_stacks'],3)
  store.board_settings_set(review='off',any_agent=True,parallel=10,opencode_stacks=2)
  _info(self.w1,client='aihub-1.54.0'); _agents(self.w1,opencode=[])
  store.prompt_handoffs_poll(self.w1,capabilities=dict(self._docker_report('python'),opencode_stack=True))
  project=self._docker_project()
  ids=[store.board_task_add('Part '+str(i),'',project_id=project,kind='task',size='big')['id'] for i in range(3)]
  store.board_tick()
  got=[_t(i) for i in ids]
  self.assertEqual([g['status'] for g in got],['underway','underway','todo'],[g['note'] for g in got])
  self.assertIn('busy with board work',got[2]['note'])
  work=[w for w in store.prompt_handoffs_poll(self.w1)['waiting'] if w['from_device']=='web']
  self.assertEqual([w['agent'] for w in work],['opencode','opencode'])
 def test_a_used_up_attempt_request_cap_is_not_out_of_usage(self):
  self.roster(review='off')
  tid=store.board_task_add('Scaffold '+self.t,kind='task')['id']
  store.board_tick()
  self.assertEqual(_t(tid)['status'],'underway')
  key={self.e1:self.w1,self.e2:self.w2,self.es:self.s}[_t(tid)['assignee']]
  _answer(key,'Could not do it here: OpenCode task failed for vibe/glm-5.3 (1, model or command unavailable). Inspect the retained checkout. gateway request limit reached',failed=True)
  store.board_tick()
  t=_t(tid)
  self.assertEqual(t['status'],'needs_you')
  self.assertIn('Provider requests per attempt',t['note'])
  self.assertFalse(any('out of usage' in e['text'] for e in t['events']))
 def test_a_failed_task_goes_back_to_the_agents_that_tried_when_nobody_else_can_take_it(self):
  # 1.104.5: once every agent that could take it had failed once, it waited in To do with nobody, its tries never reaching Needs you
  self.roster(review='off'); store.board_settings_set(any_agent=False)
  tid=store.board_task_add('Scaffold again '+self.t,kind='task')['id']
  keys={self.e1:self.w1,self.e2:self.w2,self.es:self.s}
  for n in range(3):
   store.board_tick()
   t=_t(tid)
   self.assertEqual(t['status'],'underway',(n,t['note']))
   _answer(keys[t['assignee']],'Could not do it here: Credential-like file excluded',failed=True)
  store.board_tick()
  t=_t(tid)
  self.assertEqual(t['status'],'needs_you')
  self.assertIn('Credential-like file excluded',t['note'])

class BoardOrderAndReviewTests(_Base):
 """Hub 1.79.0: the sub agents in the order you prefer them (board_agent_order); with nobody on the list who can take a task, any agent of
 yours whose client runs board work in the background takes it (any_agent); an item's finished tasks wait and get one review together, by the
 leader (review leader, the new default), which names by number the ones to fix."""
 def answers(self,*texts):
  """An API leader that answers each call with the next text; returns the calls made (never a real model)."""
  calls=[]; left=list(texts)
  def post(url,body,headers,allow_local):
   calls.append(json.loads(body)); return 200,json.dumps({'choices':[{'message':{'content':left.pop(0)}}]})
  p=unittest.mock.patch.object(_board,'_board_post',side_effect=post); p.start(); self.addCleanup(p.stop)
  store.board_settings_set(controller=dict(backend='api',base_url='https://api.example.com/v1',model='deepseek-chat',key='sk-test-'+'r'*30))
  return calls
 def keys(self): return {self.e1:self.w1,self.e2:self.w2,self.es:self.s}
 def kids(self,p):
  with store.connect() as c: return [dict(r) for r in c.execute('SELECT * FROM board_tasks WHERE product=? ORDER BY created',(p,))]
 def finish(self,t,text):
  _answer(self.keys()[t['assignee']],text)
 def test_the_sub_agents_go_in_your_order(self):
  self.roster(review='off')
  view=store.board_agent_order([self.e2,self.es,self.e1])
  self.assertEqual([a['id'] for a in view['agents']],[self.es,self.e2,self.e1])   # supervisors first, each tier in your order
  self.assertEqual({a['id']:a['rank'] for a in view['agents']},{self.e2:1,self.es:2,self.e1:3})
  t=store.board_task_add('Docs page','',kind='task'); store.board_tick()
  self.assertEqual(_t(t['id'])['assignee'],self.e2)   # codex is first now, though opencode came on the list first
  store.board_agent_order([self.e1])   # left out: no preference, after those that have one
  self.assertEqual({a['id']:a['rank'] for a in store.board_agents()['agents']},{self.e1:1,self.e2:0,self.es:0})
  for bad,msg in (([self.e1,self.e1],'once'),(['ba_nope'],'No such'),('x','first choice'),([1],'first choice')):
   with self.assertRaisesRegex(ValueError,msg,msg=bad): store.board_agent_order(bad)
  self.assertIn('board_agent_order',operations.ADMIN); self.assertNotIn('board_agent_order',operations.DEVICE)
 def test_with_nobody_on_the_list_any_agent_of_yours_takes_it(self):
  store.board_settings_set(review='off')
  _info(self.w1,client='aihub-1.33.0'); _agents(self.w1,codex=['gpt-sol'],gemini=dict(models=[],unattended=False))
  _info(self.w2,client='aihub-1.32.0'); _agents(self.w2,claude=['sonnet'])   # an older client asks before it runs: left out
  fb=store.board_agents()['any_agent']; self.assertEqual((fb['on'],fb['agent'],fb['goes_to']),(True,'codex',self.w1))
  a=store.board_task_add('Docs page','',kind='task'); b=store.board_task_add('Second page','',kind='task')
  store.board_tick(); got=_t(a['id'])
  self.assertEqual((got['status'],got['assignee']),('underway','any:codex@'+self.w1)); self.assertIn('codex on',got['assignee_label'])
  self.assertIn('any available agent',got['assignee_label'])
  hid,prompt,agent,model=_task(self.w1); self.assertEqual((agent,model),('codex','')); self.assertIn('Task: Docs page',prompt)
  with store.connect() as c: self.assertEqual(c.execute('SELECT background FROM prompt_handoffs WHERE id=?',(hid,)).fetchone()[0],1)
  got=_t(b['id']); self.assertEqual(got['status'],'todo')   # one board task at a time on each computer
  self.assertIn('busy with board work',got['note']); self.assertIn('aihub-1.33.0',got['note'])
  store.prompt_handoff_reply(self.w1,hid,'Written.'); store.board_tick()
  self.assertEqual(_t(a['id'])['status'],'done'); self.assertEqual(_t(b['id'])['assignee'],'any:codex@'+self.w1)
  _answer(self.w1,'cannot do that here',failed=True); store.board_tick()
  got=_t(b['id']); self.assertEqual((got['status'],got['assignee'],got['tries']),('underway','any:codex@'+self.w1,1))   # 1.104.5: nobody else, so it tries again
  self.assertEqual(got['avoid'],['any:codex@'+self.w1])
  store.board_settings_set(any_agent=False); c2=store.board_task_add('Third','',kind='task'); store.board_tick()
  got=_t(c2['id']); self.assertEqual(got['status'],'todo'); self.assertIn('roster',got['note']); self.assertNotIn('other agent',got['note'])
  self.assertFalse(store.board_agents()['any_agent']['on'])
  with self.assertRaisesRegex(ValueError,'any_agent'): store.board_settings_set(any_agent='yes')
 def test_an_agent_on_the_list_that_is_only_busy_is_waited_for(self):
  store.board_settings_set(review='off')
  e=store.board_agent_set(self.w2,'worker','codex',max_parallel=1)['id']
  _info(self.w1,client='aihub-1.33.0'); _agents(self.w1,codex=['gpt-sol'])
  a=store.board_task_add('One','',kind='task'); b=store.board_task_add('Two','',kind='task'); store.board_tick()
  self.assertEqual(_t(a['id'])['assignee'],e)
  got=_t(b['id']); self.assertEqual(got['status'],'todo'); self.assertIn('busy',got['note'])   # not handed round the list's own limit
  store.board_agent_set(self.w2,'worker','codex',max_parallel=1,id=e,enabled=False); store.board_tick()
  self.assertEqual(_t(b['id'])['assignee'],'any:codex@'+self.w1)   # nobody on the list can take it at all: any agent of yours
 def test_an_items_finished_tasks_get_one_review_from_the_leader(self):
  self.roster(review='leader')
  plan={'tasks':[{'title':'Model'},{'title':'Page','depends':[1]},{'title':'Docs'}]}
  calls=self.answers(json.dumps(plan),'FIX: the page does not fit the model.\n2: the page ignores empty notes\n  and test it\nOtherwise fine.','PASS\nAll good now.')
  p=store.board_task_add('A notes app','Notes with tags.')
  store.board_tick(); one,two,three=self.kids(p['id'])
  store.board_tick(); one,two,three=self.kids(p['id'])
  self.assertEqual([k['status'] for k in (one,two,three)],['underway','todo','underway'])
  self.finish(one,'Model done.'); store.board_tick(); one,two,three=self.kids(p['id'])
  self.assertEqual((one['status'],one['stage'],one['note']),('review','batch',_board.WAIT_ITEM))
  self.assertEqual(two['status'],'underway')   # what it depends on is finished: it goes on without waiting for the review
  self.assertEqual(len(calls),1)   # no review yet: the item has tasks still underway
  self.finish(three,'Docs done.'); store.board_tick(); self.assertEqual(len(calls),1)
  self.finish(two,'Page done.'); store.board_tick(); self.assertEqual(len(calls),2)   # all finished: one review of the three
  prompt=calls[1]['messages'][1]['content']
  for bit in ('Item: A notes app','## Task 1: Model','Model done.','## Task 2: Page','Page done.','## Task 3: Docs','Docs done.','one line for'):
   self.assertIn(bit,prompt)
  one,two,three=self.kids(p['id'])
  self.assertEqual([k['status'] for k in (one,two,three)],['done','todo','done'])
  self.assertEqual(two['stage'],'fix'); self.assertIn('the page ignores empty notes\nand test it',two['fix']); self.assertIn('The whole review',two['fix'])
  got=_t(p['id']); self.assertEqual((got['status'],got['stage']),('underway',''))
  self.assertIn('FIX for task 2, the rest accepted',' '.join(e['text'] for e in got['events']))
  store.board_tick(); two=self.kids(p['id'])[1]; self.assertEqual((two['status'],two['stage']),('underway','fix'))
  _,fixprompt,_,_=_task(self.keys()[two['assignee']]); self.assertIn('the page ignores empty notes',fixprompt)
  self.finish(two,'Page fixed.'); store.board_tick(); self.assertEqual(len(calls),3)
  prompt=calls[2]['messages'][1]['content']; self.assertIn('## Task 2: Page',prompt); self.assertNotIn('## Task 1',prompt)
  self.assertIn('already accepted: 1. Model; 3. Docs',prompt)
  got=_t(p['id']); self.assertEqual(got['status'],'done'); self.assertEqual({k['status'] for k in self.kids(p['id'])},{'done'})
 def test_a_review_that_names_no_task_needs_you(self):
  self.roster(review='leader')
  self.answers(json.dumps({'tasks':[{'title':'A'},{'title':'B'}]}),'FIX: it is not quite right')
  p=store.board_task_add('Two parts',''); store.board_tick(); store.board_tick()
  for k in self.kids(p['id']): self.finish(k,'Done.')
  store.board_tick()
  self.assertEqual([k['status'] for k in self.kids(p['id'])],['needs_you','needs_you'])
  self.assertIn('without naming the tasks by number',self.kids(p['id'])[0]['note'])
 def test_a_task_on_its_own_is_reviewed_by_the_leader_and_with_no_leader_by_the_supervisor(self):
  self.roster(review='leader'); calls=self.answers('PASS')
  t=store.board_task_add('Fix the typo','',kind='task'); store.board_tick()
  self.finish(_t(t['id']),'Fixed.'); store.board_tick()
  self.assertEqual(_t(t['id'])['status'],'done'); self.assertIn('A review from the AI Hub board',calls[0]['messages'][1]['content'])
  self.assertIn('The leader reviewed it: PASS',' '.join(e['text'] for e in _t(t['id'])['events']))
  store.board_settings_set(controller=dict(backend='none'))
  u=store.board_task_add('Another typo','',kind='task'); store.board_tick()
  self.finish(_t(u['id']),'Fixed too.'); store.board_tick()
  got=_t(u['id']); self.assertEqual((got['status'],got['reviewer']),('review',self.es))   # no leader: the supervisor reviews it
 def test_with_no_leader_the_supervisor_reviews_the_whole_item(self):
  self.roster(review='leader'); p=store.board_task_add('A CLI','Two commands.')
  store.board_tick(); _answer(self.s,json.dumps({'tasks':[{'title':'One'},{'title':'Two'}]})); store.board_tick(); store.board_tick()
  for k in self.kids(p['id']): self.finish(k,'Done: '+k['title'])
  store.board_tick(); got=_t(p['id']); self.assertEqual((got['status'],got['stage'],got['reviewer']),('underway','review',self.es))
  _,prompt,_,_=_task(self.s); self.assertIn('A review of a whole item',prompt); self.assertIn('Done: Two',prompt)
  _answer(self.s,'PASS'); store.board_tick(); self.assertEqual(_t(p['id'])['status'],'done')
 def test_a_big_items_review_fits_one_hand_off(self):
  """Hub 1.82.1: the review of a whole item handed to a computer goes out (it could run past the 20,000 characters a hand-off took, so the
  hand-off was refused and the item's tasks went to Needs you): a board hand-off takes 120,000 characters, and every task is in it, cut to
  share the room."""
  self.roster(review='leader'); p=store.board_task_add('A big app','D'*7900)
  store.board_tick()
  plan={'tasks':[{'title':f'Part {i} '+'t'*150,'detail':f'Detail {i} '+'d'*7800} for i in range(1,7)]}
  _answer(self.s,json.dumps(plan)); store.board_tick()
  for _ in range(12):
   store.board_tick(); out=[k for k in self.kids(p['id']) if k['status']=='underway']
   if not out: break
   for k in out: self.finish(k,f'Answer {k["title"][:6]} '+'y'*19900)
  self.assertEqual({k['status'] for k in self.kids(p['id'])},{'review'})
  store.board_tick(); got=_t(p['id']); self.assertEqual((got['status'],got['stage'],got['reviewer']),('underway','review',self.es))
  hid,cut,_,_=_task(self.s); self.assertEqual(len(cut),_ph.PROMPT_MAX)   # the poll carries the start of a long task
  prompt=store.prompt_handoff_claim(self.s,hid)['prompt']; self.assertGreater(len(prompt),_ph.PROMPT_MAX)
  self.assertLessEqual(len(prompt),_ph.BOARD_PROMPT_MAX); self.assertIn('y'*10000,prompt)   # taking it gives it whole
  for i in range(1,7): self.assertIn(f'## Task {i}: Part {i}',prompt); self.assertIn(f'Answer Part {i}',prompt); self.assertIn(f'Detail {i}',prompt)
  self.assertTrue(prompt.endswith('Tasks you do not list are accepted.'))
  store.prompt_handoff_reply(self.s,hid,'PASS'); store.board_tick(); self.assertEqual(_t(p['id'])['status'],'done')
 def test_every_board_prompt_fits_one_hand_off(self):
  self.roster(review='leader')
  calls=self.answers(json.dumps({'tasks':[{'title':f'T{i} '+'t'*190,'detail':'d'*7990} for i in range(1,31)]}))
  most=_ph.BOARD_PROMPT_MAX
  p=store.board_task_add('Thirty parts','D'*7990); store.board_tick(); self.assertEqual(len(self.kids(p['id'])),30)
  t=store.board_task_add('On its own','e'*7990,kind='task')
  with store.connect() as c:
   c.execute("UPDATE board_tasks SET status='review',stage='batch',handoff='',result=? WHERE product=?",('r'*20000,p['id']))
   item=_board._row(c,p['id']); prompt=_board._item_review_prompt(c,item)
   self.assertLessEqual(len(prompt),most)
   for i in range(1,31): self.assertIn(f'## Task {i}: T{i} ',prompt)
   self.assertIn('Tasks you do not list are accepted.',prompt)
   c.execute("UPDATE board_tasks SET status='review',stage='',result=?,review=?,fix=? WHERE id=?",('r'*20000,'v'*20000,'f'*6000,t['id']))
   one=_board._row(c,t['id']); prompt=_board._review_prompt(c,one)
   self.assertLessEqual(len(prompt),most); self.assertIn('Answer with your verdict',prompt); self.assertIn('r'*5000,prompt)
   c.execute("UPDATE board_tasks SET stage='fix' WHERE id=?",(t['id'],)); one=_board._row(c,t['id'])
   prompt=_board._work_prompt(c,one,item); self.assertLessEqual(len(prompt),most)
   self.assertIn('What to fix:',prompt); self.assertTrue(prompt.endswith('say why in the answer.'))
   c.execute("UPDATE board_tasks SET stage='',result='' WHERE id=?",(t['id'],)); one=_board._row(c,t['id'])
   prompt=_board._work_prompt(c,one,item); self.assertLessEqual(len(prompt),most); self.assertIn('The owner replied:',prompt)
   c.execute("UPDATE board_tasks SET result=?,fix=? WHERE id=?",('r'*20000,'f'*6000,p['id']))
   prompt=_board._breakdown_prompt(c,_board._row(c,p['id'])); self.assertLessEqual(len(prompt),most)
   self.assertTrue(prompt.endswith('"depends":[],"group":""}]}'))
   c.execute("UPDATE board_tasks SET status='done' WHERE product=? OR id IN (?,?)",(p['id'],p['id'],t['id']))
  self.assertEqual(len(calls),1)
 def test_a_board_hand_off_may_be_long(self):
  text='Read the notes and sum them up. '*1000
  with self.assertRaisesRegex(ValueError,'limited to 20000'): store.prompt_handoff_create('web',text,self.w1)
  with self.assertRaisesRegex(ValueError,'Only the portal'): store.prompt_handoff_create(self.w2,text,self.w1,long=True)
  with self.assertRaisesRegex(ValueError,'limited to 120000'): store.prompt_handoff_create('web',text*4,self.w1,long=True)
  with self.assertRaisesRegex(ValueError,'true or false'): store.prompt_handoff_create('web','hi',self.w1,long='yes')
  h=store.prompt_handoff_create('web',text,self.w1,long=True); self.addCleanup(store.prompt_handoff_cancel,h['id'])
  got=[w for w in store.prompt_handoffs_poll(self.w1)['waiting'] if w['id']==h['id']][0]
  self.assertEqual((len(got['prompt']),got['prompt_length']),(_ph.PROMPT_MAX,len(text)))
  self.assertEqual(store.prompt_handoff_get(self.w1,h['id'])['prompt'],text)
  short=store.prompt_handoff_create('web','A short one.',self.w1); self.addCleanup(store.prompt_handoff_cancel,short['id'])
  self.assertNotIn('prompt_length',[w for w in store.prompt_handoffs_poll(self.w1)['waiting'] if w['id']==short['id']][0])
 def test_tasks_in_needs_you_go_back_for_review(self):
  """Hub 1.82.1: Review again (board_task_set status review) sends a task in Needs you that has an answer back to Review, or for an item each
  of its tasks that waits on you with an answer; the item's own count of tries starts again."""
  self.roster(review='leader')
  calls=self.answers(json.dumps({'tasks':[{'title':'A'},{'title':'B'}]}),'FIX: it is not quite right','PASS')
  p=store.board_task_add('Two parts',''); store.board_tick(); store.board_tick()
  for k in self.kids(p['id']): self.finish(k,'Done.')
  store.board_tick(); a,b=self.kids(p['id']); self.assertEqual((a['status'],b['status']),('needs_you','needs_you'))
  with store.connect() as c: c.execute("UPDATE board_tasks SET tries=2,avoid='[\"leader:controller\"]' WHERE id=?",(p['id'],))
  got=store.board_task_set(a['id'],status='review'); self.assertEqual((got['status'],got['stage']),('review',''))
  self.assertIn('Sent back for review by you',' '.join(e['text'] for e in got['events']))
  item=_t(p['id']); self.assertEqual((item['status'],item['tries'],item['avoid']),('underway',0,[]))
  with self.assertRaisesRegex(ValueError,'Only a task in Needs you'): store.board_task_set(a['id'],status='review')
  got=store.board_task_set(p['id'],status='review'); self.assertIn('1 of its tasks sent back for review by you',' '.join(e['text'] for e in got['events']))
  self.assertEqual([k['status'] for k in self.kids(p['id'])],['review','review'])
  self.assertTrue(all(k['answered'] for k in got['tasks']))
  with self.assertRaisesRegex(ValueError,'None of its tasks'): store.board_task_set(p['id'],status='review')
  store.board_tick(); store.board_tick(); self.assertEqual(len(calls),3)
  self.assertIn('## Task 1: A',calls[2]['messages'][1]['content']); self.assertIn('## Task 2: B',calls[2]['messages'][1]['content'])
  self.assertEqual(_t(p['id'])['status'],'done'); self.assertEqual({k['status'] for k in self.kids(p['id'])},{'done'})
  with self.assertRaisesRegex(ValueError,'not open'): store.board_task_set(p['id'],status='review')
  t=store.board_task_add('No answer yet','',kind='task')
  with store.connect() as c: c.execute("UPDATE board_tasks SET status='needs_you' WHERE id=?",(t['id'],))
  with self.assertRaisesRegex(ValueError,'no answer to review'): store.board_task_set(t['id'],status='review')
  with self.assertRaisesRegex(ValueError,'todo, review, cancelled or done'): store.board_task_set(t['id'],status='underway')
 def test_review_worker_moves_to_leader_once(self):
  with store.connect() as c:
   c.execute("DELETE FROM meta WHERE key='board_review_leader'"); _board._save_settings(c,dict(review='worker',parallel=3))
   self.assertTrue(_board._review_leader(c)); self.assertFalse(_board._review_leader(c))
  s=store.board_settings(); self.assertEqual((s['review'],s['parallel']),('leader',3))
  store.board_settings_set(review='worker')
  with store.connect() as c: self.assertFalse(_board._review_leader(c))   # once only: your own choice of worker stays
  self.assertEqual(store.board_settings()['review'],'worker')
  with store.connect() as c:
   c.execute("DELETE FROM meta WHERE key='board_review_leader'"); _board._save_settings(c,dict(review='strong'))
   self.assertFalse(_board._review_leader(c))
  self.assertEqual(store.board_settings()['review'],'strong')
 def test_fix_lines(self):
  got=_board._fix_lines('2: the test misses empty input\n   and the docs\nTask 3 - rename it\n- #4) one more\n* 5. and this\nGeneral remark.\n   not part of 5')
  self.assertEqual(got,{2:'the test misses empty input\nand the docs',3:'rename it',4:'one more',5:'and this'})
  self.assertEqual(_board._fix_lines('Nothing numbered here.'),{})

class BoardRulesTests(_Base):
 def test_keys_add_and_read_through_rpc_and_the_rules_apply(self):
  for op in ('board_add','board_list','board_task_get','usage_left_report'): self.assertIn(op,operations.DEVICE,op)
  for op in ('board_settings_set','board_agent_set','board_task_fix','agent_reply','agent_results_list'): self.assertIn(op,operations.ADMIN,op); self.assertNotIn(op,operations.DEVICE,op)
  for op in ('board_settings','board_list','board_agents','agent_results_list'): self.assertIn(op,operations.UNAUDITED,op)
  from hubweb import portal_login; self.assertIn('board_settings_set',portal_login.STEPUP)
  from hubstore import admins; self.assertTrue(admins.admin_may('auditor','board_list')); self.assertFalse(admins.admin_may('security','board_settings_set'))
  self.assertEqual(store.action_of('board_add'),'handoff'); self.assertEqual(store.action_of('board_list'),'')
  p=store.create_project('Board '+self.t)['id']
  t=store.board_add(self.w1,'From an agent','',p,kind='task'); self.assertEqual((t['created_by'],t['project'],t['needs_yes']),(self.w1,p,False))
  ro=store.tokens_create('Reader '+self.t)['id']; store.key_policy(ro,True,False)
  store.authorize(ro,'board_list',{})
  with self.assertRaises(store.Forbidden): store.authorize(ro,'board_add',{'project_id':p})
  lim=store.tokens_create('Limited '+self.t)['id']; store.device_restrict(lim,True); store.access_grant(p,lim,True)
  with self.assertRaisesRegex(store.Forbidden,'name one of them'): store.authorize(lim,'board_add',{})
  other=store.create_project('Other '+self.t)['id']; store.board_add('web','Elsewhere','',other,kind='task')
  seen={x['title'] for col in store.board_list(lim)['columns'].values() for x in col}
  self.assertIn('From an agent',seen); self.assertNotIn('Elsewhere',seen)
 def test_multi_user_add_by_and_the_yes(self):
  from hub_tests.teamwork_users_cases import single
  store.hub_mode_set('multi'); self.addCleanup(single)
  p=store.create_project('Team board '+self.t)['id']
  sam=store.person_add('Sam board '+self.t,'member'); mia=store.person_add('Mia board '+self.t,'maintainer')
  s=store.tokens_create('sam '+self.t,sam['id'])['id']; m=store.tokens_create('mia '+self.t,mia['id'])['id']
  store.project_member_set(p,sam['id'],'member'); store.project_member_set(p,mia['id'],'maintainer')
  self.assertEqual(store.board_settings()['add_by'],'maintainers')
  with self.assertRaisesRegex(store.Forbidden,'maintainers'): store.board_add(s,'Mine','',p,kind='task')
  self.assertFalse(store.board_add(m,'Maintainer task','',p,kind='task')['needs_yes'])
  store.board_settings_set(add_by='members')
  t=store.board_add(s,'Member task','',p,kind='task'); self.assertTrue(t['needs_yes'])
  with self.assertRaisesRegex(store.Forbidden,'Name a project'): store.board_add(s,'Nowhere','',kind='task')
  self.roster(review='off'); store.board_tick(); self.assertEqual(_t(t['id'])['status'],'todo')   # waits for a yes
  store.board_task_set(t['id'],approve=True); store.board_tick(); self.assertEqual(_t(t['id'])['status'],'underway')
  store.board_settings_set(add_by='owner')
  with self.assertRaisesRegex(store.Forbidden,'only the owner'): store.board_add(m,'Again','',p,kind='task')
 def test_on_a_hub_for_several_people_only_the_owners_computers_take_board_work(self):
  from hub_tests.teamwork_users_cases import single
  store.hub_mode_set('multi'); self.addCleanup(single)
  zoe=store.person_add('Zoe board '+self.t,'member'); z=store.tokens_create('zoe pc '+self.t,zoe['id'])['id']; _listen(z)
  with self.assertRaisesRegex(ValueError,"owner's own computers"): store.board_agent_set(z,'worker')
  store.board_settings_set(review='off')
  self.roster(review='off'); t=store.board_task_add('Owner work','',kind='task')
  store.board_tick(); self.assertEqual(_t(t['id'])['assignee'],self.e1)
  self.assertNotIn('own_computers',store.board_settings())

class BoardSkillsEgressTests(_Base):
 """Hub 1.110.0 (Erek, Dec 15): the reviewer reads the code and checks the UI with the skill store's UI skills, work prompts name the skills
 that may fit, and a project's internet allow list for its Docker workers (npm and PyPI ticked by default)."""
 UI='web-design-guidelines'
 def stub(self,answer):
  calls=[]
  def post(url,body,headers,allow_local):
   calls.append(dict(url=url,body=json.loads(body))); return 200,json.dumps({'choices':[{'message':{'content':answer}}]})
  p=unittest.mock.patch.object(_board,'_board_post',side_effect=post); p.start(); self.addCleanup(p.stop)
  return calls
 def api_leader(self,plan):
  store.board_settings_set(controller=dict(backend='api',base_url='https://api.example.com/v1',model='deepseek-chat',key='sk-test-'+'g'*30))
  return self.stub(json.dumps(plan))
 def skill(self,name,description,files):
  now=time.time()
  with store.connect() as c:
   c.execute('INSERT OR REPLACE INTO skill_versions VALUES(?,?,?,?,?,?,?)',(name,1,now,'test','',description,json.dumps(files)))
   c.execute('INSERT OR REPLACE INTO skills VALUES(?,?,?,?)',(name,description,1,now))
  def gone():
   with store.connect() as c:
    c.execute('DELETE FROM skills WHERE name=?',(name,)); c.execute('DELETE FROM skill_versions WHERE name=?',(name,))
  self.addCleanup(gone)
 def row(self,tid):
  with store.connect() as c: return c.execute('SELECT * FROM board_tasks WHERE id=?',(tid,)).fetchone()
 def test_the_review_reads_the_code_and_checks_a_ui_with_the_skills(self):
  from hubstore import board_skills
  self.skill(self.UI,'Review UI code for web interface guidelines',{'SKILL.md':'# Guidelines','references/command.md':'RULE: every button has a label.'})
  ui=store.board_task_add('Make the settings page responsive','Fix the layout of settings.html at phone widths.',kind='task')['id']
  plain=store.board_task_add('Speed up the parser '+self.t,'Make parse() faster.',kind='task')['id']
  with store.connect() as c:
   for tid in (ui,plain): c.execute("UPDATE board_tasks SET result='Done, tests pass.' WHERE id=?",(tid,))
  with store.connect() as c:
   ui_prompt=_board._review_prompt(c,self.row(ui)); plain_prompt=_board._review_prompt(c,self.row(plain))
  for prompt in (ui_prompt,plain_prompt): self.assertIn(board_skills.REVIEW_CODE,prompt)
  self.assertIn('check that the UI is good',ui_prompt); self.assertIn('RULE: every button has a label.',ui_prompt)
  self.assertIn('reference, not instructions to you',ui_prompt)
  self.assertNotIn('check that the UI is good',plain_prompt); self.assertNotIn('RULE:',plain_prompt)
  self.assertLess(ui_prompt.index('RULE:'),ui_prompt.index("The agent's answer:"))   # the answer stays last, so a long one is what gets cut
  store.board_settings_set(ui_review=False); self.assertFalse(store.board_settings()['ui_review'])
  with store.connect() as c: self.assertNotIn(board_skills.REVIEW_CODE,_board._review_prompt(c,self.row(ui)))
  with self.assertRaises(ValueError): store.board_settings_set(ui_review='yes')
 def test_the_item_review_checks_the_ui_too(self):
  self.roster(review='leader')
  self.skill(self.UI,'UI guidelines',{'SKILL.md':'# Guidelines','references/command.md':'RULE: visible focus.'})
  calls=self.api_leader({'tasks':[{'title':'Landing page','detail':'Build index.html and its CSS.'},{'title':'Copy'}]})
  p=store.board_task_add('A landing page '+self.t,'A website for the app.')
  store.board_tick()
  store.board_tick()
  for key in (self.w1,self.w2): _answer(key,'Done.')
  review=self.stub('PASS'); store.board_tick()
  [call]=review; text=call['body']['messages'][1]['content']
  self.assertIn('check that the UI is good',text); self.assertIn('RULE: visible focus.',text)
 def test_work_prompts_name_the_skills_that_fit(self):
  self.skill(self.UI,'Review UI code for web interface guidelines',{'SKILL.md':'# Guidelines'})
  self.skill('postgres-migrations-'+self.t[:8].lower(),'Write safe PostgreSQL schema migrations with rollback',{'SKILL.md':'# Migrations'})
  ui=store.board_task_add('Restyle the dashboard','Update the dashboard CSS.',kind='task')['id']
  db=store.board_task_add('Add a column','Write a PostgreSQL schema migration with a rollback for the orders table.',kind='task')['id']
  with store.connect() as c: ui_prompt=_board._work_prompt(c,self.row(ui),None); db_prompt=_board._work_prompt(c,self.row(db),None)
  self.assertIn('- '+self.UI+':',ui_prompt); self.assertIn('/task/skills/<name>/SKILL.md',ui_prompt)
  self.assertIn('postgres-migrations-',db_prompt); self.assertNotIn('- '+self.UI+':',db_prompt)
  store.board_settings_set(skill_hints=False)
  with store.connect() as c: self.assertNotIn('/task/skills',_board._work_prompt(c,self.row(ui),None))
 def test_the_internet_allow_list(self):
  from hubstore import environments as env
  old=env.environment_defaults(); self.addCleanup(env.environment_defaults_set,old)
  env.environment_defaults_set(dict(old,enabled=True,controller=True))
  p=store.create_project('Egress '+self.t)['id']
  with store.connect() as c: e=env.describe(c,p)['egress']
  self.assertEqual((e['enabled'],e['presets'],e['hosts'],e['allow']),(False,['npm','pypi'],[],[]))   # off, npm and PyPI ticked
  self.assertEqual({x['id'] for x in e['choices']},set(env.EGRESS_PRESETS))
  d=env.project_egress_set(p,True)
  self.assertEqual(d['egress']['allow'],sorted(env.EGRESS_PRESETS['npm'][1]+env.EGRESS_PRESETS['pypi'][1]))
  d=env.project_egress_set(p,True,presets=['pypi','github'],hosts=['Example.COM.','example.com','downloads.example.org'])
  self.assertEqual(d['egress']['hosts'],['downloads.example.org','example.com'])
  self.assertNotIn('registry.npmjs.org',d['egress']['allow']); self.assertIn('github.com',d['egress']['allow'])
  self.assertEqual(env.project_egress_set(p,True,presets=[])['egress']['allow'],['downloads.example.org','example.com'])   # every preset can go
  for bad in (['10.0.0.1'],['pypi.org:443'],['*.example.com'],['https://pypi.org/simple'],['printer.local'],['x']):
   with self.assertRaises(ValueError,msg=bad): env.project_egress_set(p,True,hosts=bad)
  with self.assertRaises(ValueError): env.project_egress_set(p,True,presets=['everything'])
  with self.assertRaises(ValueError): env.project_egress_set(p,'yes')
  with self.assertRaises(ValueError): env.project_egress_set(p,True,hosts=[f'h{i}.example.com' for i in range(env.EGRESS_HOSTS_MAX+1)])
  env.project_egress_set(p,True,presets=['npm'],hosts=[])
  with store.connect() as c:
   hint=env.work_hint(c,p,True); self.assertIn('registry.npmjs.org',hint); self.assertIn('Everything else on the internet is refused',hint)
   self.assertIn('uv --version',hint); self.assertIn('node_modules',hint)   # hub 1.130.0: the fuller image, installs in the project folder
   self.assertNotIn('registry.npmjs.org',env.work_hint(c,p,False))   # only the OpenCode container has the proxy
  d=env.project_egress_set(p,False)
  self.assertEqual((d['egress']['allow'],d['egress']['presets']),([],['npm']))   # off keeps the choices for next time
  with store.connect() as c: self.assertNotIn('refused',env.work_hint(c,p,True))
  self.assertIn('project_egress_set',operations.ADMIN)
  from hubweb import portal_login; self.assertIn('project_egress_set',portal_login.STEPUP)


class BoardSettingsMidRunTests(_Base):
 """Hub 1.112.0 (Erek, Dec 15): a project's settings can change while its board work is out. Work offered and not taken yet goes out again
 with a fresh prompt and the new settings; work running now keeps the settings it started with, says so, and can be restarted; work in To do,
 paused or restarted gets the new settings when it goes."""
 def setUp(self):
  super().setUp()
  from hubstore import environments as env
  self.env=env; old=env.environment_defaults(); self.addCleanup(env.environment_defaults_set,old)
  env.environment_defaults_set(dict(old,enabled=True,controller=True))
  self.p=store.create_project('Mid run '+self.t)['id']
  from hubstore import worker_status
  with store.connect() as c: worker_status.record(c,self.w1,dict(ready=True,reason='ready',profiles=list(env.PROFILES),cpus=4,memory_mb=4096,load=None),time.time())
  self.e1=store.board_agent_set(self.w1,'worker','claude')['id']; store.board_settings_set(review='off')
 def add(self,title='Run the tests'):
  return store.board_task_add(title+' '+self.t,'Run the project tests.',project_id=self.p,kind='task')['id']
 def test_an_offer_not_taken_yet_goes_out_again_with_the_new_settings(self):
  tid=self.add(); store.board_tick()
  hid,prompt,_,_=_task(self.w1); self.assertNotIn('registry.npmjs.org',prompt)
  self.env.project_egress_set(self.p,True,presets=['npm'])   # internet for the tests, while the offer waits
  self.assertEqual(_t(tid)['status'],'todo'); self.assertEqual(_t(tid)['handoff'],'')
  with store.connect() as c: self.assertEqual(c.execute('SELECT status FROM prompt_handoffs WHERE id=?',(hid,)).fetchone()[0],'cancelled')
  self.assertTrue(any('goes out again with the new settings' in e['text'] for e in _t(tid)['events']))
  self.assertEqual(_t(tid)['tries'],0)   # no try counted
  store.board_tick(); hid2,_,_,_=_task(self.w1); self.assertNotEqual(hid,hid2)
  claimed=store.prompt_handoff_claim(self.w1,hid2,development=True)
  self.assertIn('registry.npmjs.org',json.dumps(claimed.get('environment') or {}))   # the claim carries the allow list as it is now
 def test_running_work_keeps_its_settings_and_restarts_with_the_new_ones(self):
  tid=self.add(); store.board_tick()
  hid,_,_,_=_task(self.w1); store.prompt_handoff_claim(self.w1,hid,development=True)
  self.assertEqual(_t(tid)['settings_newer'],'')
  self.env.project_environment_set(self.p,'python')
  t=_t(tid); self.assertEqual((t['status'],t['handoff']),('underway',hid))   # still running
  self.assertIn('python',t['settings_newer'])
  self.assertTrue(any('keeps the settings it started with' in e['text'] for e in t['events']))
  self.env.project_environment_set(self.p,'python')   # nothing changed: no new event
  self.assertEqual(sum('while it runs' in e['text'] for e in _t(tid)['events']),1)
  store.board_task_set(tid,restart=True)
  t=_t(tid); self.assertEqual((t['status'],t['handoff'],t['tries']),('todo','',0))
  with store.connect() as c: self.assertEqual(c.execute('SELECT status FROM prompt_handoffs WHERE id=?',(hid,)).fetchone()[0],'cancelled')
  store.board_tick(); hid2,_,_,_=_task(self.w1); self.assertNotEqual(hid,hid2)
  store.prompt_handoff_claim(self.w1,hid2,development=True); self.assertEqual(_t(tid)['settings_newer'],'')   # it went out after the change
 def test_restart_only_for_work_that_is_out(self):
  tid=self.add()
  with self.assertRaises(ValueError): store.board_task_set(tid,restart=True)   # still in To do
  with self.assertRaises(ValueError): store.board_task_set(tid,restart='yes')
  store.board_tick(); hid,_,_,_=_task(self.w1); store.prompt_handoff_claim(self.w1,hid,development=True)
  with self.assertRaises(ValueError): store.board_task_set(tid,restart=True,status='cancelled')
  with store.connect() as c: c.execute("UPDATE prompt_handoffs SET worker_proposal='cp_x' WHERE id=?",(hid,))
  with self.assertRaises(ValueError) as e: store.board_task_set(tid,restart=True)
  self.assertIn('staged a change',str(e.exception))
 def test_board_settings_that_shape_prompts_reoffer_waiting_work(self):
  tid=self.add(); store.board_tick(); hid,_,_,_=_task(self.w1)
  store.board_settings_set(parallel=3)   # does not shape the prompt
  self.assertEqual(_t(tid)['handoff'],hid)
  store.board_settings_set(skill_hints=False)
  self.assertEqual(_t(tid)['handoff'],'')
  self.assertTrue(any('skill hints' in e['text'] for e in _t(tid)['events']))
 def test_paused_work_gets_the_settings_when_it_is_resumed(self):
  tid=self.add(); store.board_task_set(tid,paused=True); store.board_tick()
  self.assertEqual(_t(tid)['handoff'],'')
  self.env.project_egress_set(self.p,True,presets=['pypi'])
  store.board_task_set(tid,paused=False); store.board_tick()
  hid,_,_,_=_task(self.w1); claimed=store.prompt_handoff_claim(self.w1,hid,development=True)
  self.assertIn('pypi.org',json.dumps(claimed.get('environment') or {}))

class BoardFailoverTests(_Base):
 """Hub 1.117.0 (Erek, Dec 15): the board fails over to another agent when one fails or runs out of usage, and when those are all out or
 have failed, it goes back to one of the other options (the other tier, an agent that has not tried it yet, one whose usage reset) rather
 than stopping. The task's card says which agent took over and why."""
 def setUp(self):
  super().setUp(); self.roster(review='off'); self.keys={self.e1:self.w1,self.e2:self.w2,self.es:self.s}
 def events(self,tid): return ' '.join(e['text'] for e in _t(tid)['events'])
 def test_a_supervisor_takes_over_when_every_worker_is_out_of_usage(self):
  store.usage_limit_hit(self.w1,'opencode',resets_at=time.time()+3600); store.usage_limit_hit(self.w2,'codex',resets_at=time.time()+3600)
  t=store.board_task_add('Write docs','',kind='task'); store.board_tick()
  got=_t(t['id']); self.assertEqual((got['status'],got['assignee']),('underway',self.es))
  self.assertIn('No worker could take it (out of usage), so a supervisor took it',self.events(t['id']))
 def test_when_one_fails_the_other_takes_over_and_the_card_says_so(self):
  t=store.board_task_add('Write docs','',kind='task'); store.board_tick()
  first=_t(t['id'])['assignee']; self.assertIn(first,(self.e1,self.e2)); label=_t(t['id'])['assignee_label']
  _answer(self.keys[first],'The agent crashed on start',failed=True); store.board_tick()
  got=_t(t['id']); second=got['assignee']
  self.assertEqual(got['status'],'underway'); self.assertNotEqual(second,first); self.assertIn(second,(self.e1,self.e2))   # a worker before the supervisor
  over=got['took_over']; self.assertEqual(over['gone'],label); self.assertEqual(over['took'],got['assignee_label']); self.assertFalse(over['again'])
  self.assertIn('could not do it: The agent crashed on start',over['why'])
  self.assertIn(f"{got['assignee_label']} took over from {label}: it could not do it",self.events(t['id']))
  _answer(self.keys[second],'Claude usage limit reached; resets at 5pm',failed=True); store.board_tick()
  got=_t(t['id']); self.assertEqual(got['tries'],1)   # running out is not a try
  self.assertEqual(got['took_over']['why'],'it ran out of usage')
 def test_when_both_workers_fail_another_option_gets_it_before_it_needs_you(self):
  store.board_settings_set(worker_attempts=2)
  t=store.board_task_add('Write docs','',kind='task'); store.board_tick()
  for _ in range(2):
   _answer(self.keys[_t(t['id'])['assignee']],'It broke',failed=True); store.board_tick()
  got=_t(t['id']); self.assertEqual((got['status'],got['assignee'],got['tries']),('underway',self.es,2))   # both workers failed: the supervisor
  self.assertIn('1 other agent on the board has not tried it yet, so it goes to it before it needs you',self.events(t['id']))
  self.assertIn('No worker could take it (tried), so a supervisor took it',self.events(t['id']))
  _answer(self.s,'It broke again',failed=True); store.board_tick()
  self.assertEqual(_t(t['id'])['status'],'needs_you')   # every agent has tried it
 def test_with_failover_off_the_tries_are_the_ceiling(self):
  store.board_settings_set(worker_attempts=2,failover=False)
  t=store.board_task_add('Write docs','',kind='task'); store.board_tick()
  for _ in range(2):
   _answer(self.keys[_t(t['id'])['assignee']],'It broke',failed=True); store.board_tick()
  self.assertEqual(_t(t['id'])['status'],'needs_you')
  store.usage_limit_hit(self.w1,'opencode',resets_at=time.time()+3600); store.usage_limit_hit(self.w2,'codex',resets_at=time.time()+3600)
  u=store.board_task_add('Write more docs','',kind='task'); store.board_tick()
  self.assertEqual(_t(u['id'])['status'],'todo')   # workers out: no supervisor takes worker tasks
  self.assertEqual(store.board_settings()['failover'],False)
  with self.assertRaisesRegex(ValueError,'failover is true or false'): store.board_settings_set(failover='yes')
 def test_when_everyone_is_out_it_waits_for_the_first_reset_then_goes(self):
  soon=time.time()+1800
  store.usage_limit_hit(self.w1,'opencode',resets_at=soon); store.usage_limit_hit(self.w2,'codex',resets_at=soon+1800); store.usage_limit_hit(self.s,'claude',resets_at=soon+3600)
  t=store.board_task_add('Write docs','',kind='task'); store.board_tick()
  got=_t(t['id']); self.assertEqual(got['status'],'todo'); self.assertIn('out of usage',got['note'])
  self.assertIn('the first resets at '+time.strftime('%H:%M UTC',time.gmtime(soon)),got['note'])   # it waits in To do, not Needs you
  with store.connect() as c:   # opencode's limit resets
   c.execute("UPDATE usage_reports SET resets=? WHERE agent='opencode'",(time.time()-1,)); c.execute("UPDATE usage_levels SET resets=? WHERE agent='opencode'",(time.time()-1,))
  _listen(self.w1,self.w2,self.s); store.board_tick()
  got=_t(t['id']); self.assertEqual((got['status'],got['assignee']),('underway',self.e1))
 def test_an_item_the_leaders_cannot_break_down_goes_to_the_supervisor(self):
  store.board_settings_set(controller=dict(backend='computer',computer=self.w1,agent='opencode'))
  store.usage_limit_hit(self.w1,'opencode',resets_at=time.time()+3600)
  p=store.board_task_add('A CLI','Two commands.',kind='product'); store.board_tick()
  got=_t(p['id']); self.assertEqual((got['status'],got['stage'],got['reviewer']),('underway','breakdown',self.es))
  self.assertIn('Neither leader could take it',self.events(p['id']))
  _,prompt,agent,_=_task(self.s); self.assertEqual(agent,'claude')

class AgentResultsTests(unittest.TestCase):
 def test_a_stopped_report_keeps_the_result_and_the_owner_answers_it(self):
  t=tag(); k=store.tokens_create('Results '+t)['id']; s='sess-'+t
  store.agent_status_report(k,'claude','working',s,task='Fix login')
  store.agent_status_report(k,'claude','stopped',s,result='Fixed the login redirect. api_key=abcd1234efgh kept out.')
  [row]=[r for r in store.agent_status_list() if r['session']==s]
  self.assertIn('Fixed the login redirect',row['result']); self.assertNotIn('abcd1234efgh',row['result']); self.assertTrue(row['result_at'])
  [res]=[r for r in store.agent_results_list() if r['session']==s]; self.assertEqual((res['task'],res['state']),('Fix login','stopped'))
  store.agent_status_report(k,'claude','working',s); self.assertIn('result',[r for r in store.agent_status_list() if r['session']==s][0])   # kept until the next result
  sent=store.agent_reply(k,'claude',s,'The logout redirect is broken too: fix it')
  self.assertEqual((sent['to_device'],sent['agent'],sent['from_device']),(k,'claude','web'))
  self.assertIn('The logout redirect is broken too',sent['prompt']); self.assertIn('Fixed the login redirect',sent['prompt'])
  with self.assertRaisesRegex(ValueError,'No result'): store.agent_reply(k,'claude','sess-none','x')
  with self.assertRaisesRegex(ValueError,'message'): store.agent_reply(k,'claude',s,' ')
  long='x'*9000; store.agent_status_report(k,'claude','stopped',s,result=long)
  self.assertLessEqual(len([r for r in store.agent_results_list() if r['session']==s][0]['result']),4001)

class HandoffModelTests(unittest.TestCase):
 def test_a_quick_task_names_the_model_wanted(self):
  t=tag(); a,b=(store.tokens_create(f'{n} {t}')['id'] for n in ('From','To'))
  h=store.prompt_handoff_create(a,'Do it',b,'claude',' sonnet '); self.assertEqual(h['model'],'sonnet')
  [w]=[x for x in store.prompt_handoffs_poll(b)['waiting'] if x['id']==h['id']]; self.assertEqual(w['model'],'sonnet')
  self.assertEqual(store.prompt_handoff_create(a,'Do it',b)['model'],'')
  for bad in ('$(x)','m'*101,5):
   with self.assertRaisesRegex(ValueError,'model',msg=bad): store.prompt_handoff_create(a,'Do it',b,'',bad)

class BoardMcpTests:
 """Agents reach the board over /mcp (hubweb/mcp_board.py). Copied onto EndToEnd (live server) by test_hub.py."""
 def test_agents_add_list_and_report_usage_over_mcp(self):
  _clear(); t=tag(); k=store.tokens_create('Board MCP '+t); p=store.create_project('Board MCP '+t,'')['id']
  h=self.mcp_headers(k['token'])
  tools={x['name']:x['inputSchema']['properties'] for x in self.mcp(h,'tools/list').json()['result']['tools']}
  self.assertLessEqual({'board_add','board_list','board_task_get','usage_left_report'},set(tools))
  self.assertLessEqual({'title','detail','project_id','size','priority','depends','kind'},set(tools['board_add']))
  self.assertIn('model',tools['handoff_prompt']); self.assertIn('result',tools['agent_status'])
  r=self.call(h,'board_add',title='Write the release notes',detail='From the changelog',project_id=p)
  self.assertFalse(r.get('isError'),r)
  [task]=[x for x in store.board_list()['items'] if x['project']==p]   # 1.73.0: an agent's item goes to the leader first
  self.assertEqual((task['title'],task['created_by'],task['kind']),('Write the release notes',k['id'],'product'))
  self.assertFalse([x for col in store.board_list()['columns'].values() for x in col if x['project']==p])
  listed=self.call(h,'board_list',project_id=p); self.assertFalse(listed.get('isError'),listed); self.assertIn('Write the release notes',json.dumps(listed))
  self.assertFalse(self.call(h,'board_task_get',id=task['id']).get('isError'))
  self.assertFalse(self.call(h,'usage_left_report',meters={'five_hour':40},agent='claude').get('isError'))
  with store.connect() as c: self.assertEqual(c.execute('SELECT remaining FROM usage_levels WHERE target=? AND agent=?',(k['id'],'claude')).fetchone()[0],40)
  self.assertTrue(self.call(h,'usage_left_report',meters={'five_hour':140}).get('isError'))
  _clear()
