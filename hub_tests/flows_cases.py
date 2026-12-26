"""Hub 1.242.0: flows that start by themselves (hubstore/flow_starts.py, docs/recipes.md), a rule tried over the past and why it did or did not run
(hubstore/rule_tries.py, docs/event-rules.md), quick tasks and board work sent later (hubstore/send_later.py, docs/send-later.md) and the week
(hubstore/week.py, docs/week.md)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import datetime, json, shutil, subprocess, time, unittest
import store
from hubstore import access, board, event_rules as er, flow_starts as fs, send_later as sl
from hubweb import operations, sso_ops
from hub_tests.admins_cases import AdminBase
from hub_tests.board_cases import _Base as _BoardBase, _t
from hub_tests.teamwork_users_cases import single
__all__=['FlowStartTests','RuleTryTests','SendLaterTests','NotBeforeTests','WeekTests','FlowsOverHttpTests','FlowsPageTests']

TABLES=('flow_starts','flow_start_log','rule_misses','event_rules','event_rule_runs','later_sends','board_not_before')
def _clear_new():
 with store.connect() as c:
  for t in TABLES: c.execute(f'DELETE FROM {t}')
def _sql(q,*a):
 with store.connect() as c: return [dict(r) for r in c.execute(q,a).fetchall()]
def rev(p): return store.get_project(p,history=False)['revision']
FLOW=[dict(id='build',title='Build it'),dict(id='ok',kind='approval',title='OK to ship',after=['build']),dict(id='ship',title='Ship it',after=['ok'])]
ONE=[dict(id='build',title='Build it')]

class _Flows(_BoardBase):
 def setUp(self):
  super().setUp(); single(); _clear_new(); self.addCleanup(_clear_new); self.roster(review='off'); self.sent=[]
  for m in (fs,er):
   p=unittest.mock.patch.object(m,'notify_event',side_effect=lambda *a,**k:(self.sent.append(a),True)[1]); p.start(); self.addCleanup(p.stop)
  self.p=store.create_project('Flows '+self.t)['id']; save(self.p,{'src/a.py':'1\n','README.md':'hi\n'},'start')
  self.ids=[]; self.rid=self.recipe('Nightly '+self.t); self.addCleanup(self.tidy); store.recipe_flow_set(self.rid,ONE)
 def tidy(self):
  with store.connect() as c:
   for t in ('ac_policies','recipe_flow_runs'): c.execute(f'DELETE FROM {t} WHERE project=?',(self.p,))
   for i in self.ids:
    for t in ('routine_runs','recipes','recipe_runs','recipe_flows','recipe_flow_limits'): c.execute(f'DELETE FROM {t} WHERE routine=?',(i,))
    c.execute('DELETE FROM routines WHERE id=?',(i,))
 def recipe(self,name): r=store.routine_save(name=name,prompt='',to=self.w1,recipe=dict(project=self.p,kind='status'))['id']; self.ids.append(r); return r
 def on(self,**kw): return store.flow_starts_set(self.rid,True,**kw)
 def log(self,id=''): return store.flow_starts_log(id or self.rid)
 def runs(self,id=''): return store.recipe_flow_runs(id or self.rid)
 def finish(self,run=None):
  for s in (run or self.runs()[0])['steps']:
   if s['task']: store.board_task_set(s['task'],status='done')
  store.recipe_flow_runs(self.rid)
 def quiet(self,minutes=30):
  """As if the last save was that long ago."""
  with store.connect() as c: c.execute('UPDATE flow_starts SET pending_last=pending_last-?,pending_first=pending_first-?',(minutes*60,minutes*60))
 def due(self,ago=0):
  self.n=getattr(self,'n',100)-1; ago=ago or self.n   # each its own planned time
  with store.connect() as c: c.execute('UPDATE flow_starts SET next_run=? WHERE routine=?',(time.time()-ago,self.rid))
 def age(self,seconds):
  with store.connect() as c: c.execute('UPDATE flow_start_log SET at=at-?',(seconds,)); c.execute('UPDATE event_rule_runs SET at=at-?',(seconds,))
 def works(self,task,files):
  """An agent takes this board task and saves, naming no hand-off (the plain case)."""
  h=store.prompt_handoff_create('web','work',self.w1)['id']; store.prompt_handoff_claim(self.w1,h)
  with store.connect() as c: c.execute('INSERT INTO board_attempts(task,handoff,at) VALUES(?,?,?)',(task,h,time.time())); c.execute("UPDATE board_tasks SET handoff=?,status='underway' WHERE id=?",(h,task))
  save(self.p,files,'agent work',event_id=f'task-{h}/1')
  store.prompt_handoff_reply(self.w1,h,'done')

class FlowStartTests(_Flows):
 def test_nothing_starts_until_a_person_turns_it_on(self):
  save(self.p,{'src/a.py':'2\n'}); self.assertEqual(fs.flow_starts_tick(),[]); self.assertEqual(self.runs(),[])
  g=store.flow_starts_get(self.rid); self.assertEqual((g['on'],g['flow'],g['max_day'],g['quiet'],g['log'],g['rules']),(False,True,4,10,[],[]))
  with self.assertRaisesRegex(ValueError,'Choose a time'): self.on()
  other=self.recipe('Bare '+self.t)
  with self.assertRaisesRegex(ValueError,'at least one step'): store.flow_starts_set(other,True,schedule='daily 02:00')
  for bad in (dict(max_day=0),dict(max_day=25),dict(max_day=True),dict(quiet=0),dict(schedule='now and then'),dict(tz='No/Where',schedule='daily 02:00'),dict(on_save='yes')):
   with self.assertRaises(ValueError,msg=bad): self.on(**{'schedule':'daily 02:00',**bad})
 def test_a_planned_time_starts_one_run_and_a_missed_one_is_caught_up_once(self):
  g=self.on(schedule='every 6h',tz='UTC'); self.assertTrue(g['next_run']>time.time()); self.assertEqual(g['when'],'Every 6 hours')
  self.assertEqual(fs.flow_starts_tick(),[])
  self.due(3*86400)   # the hub was off for three days: twelve planned times, one run
  got=fs.flow_starts_tick(); self.assertEqual([x['state'] for x in got],['started']); self.assertIn('while the hub was off or busy',got[0]['detail'])
  self.assertEqual(fs.flow_starts_tick(),[]); self.assertEqual(len(self.runs()),1)
  g=store.flow_starts_get(self.rid); self.assertTrue(time.time()<g['next_run']<=time.time()+6*3600); self.assertEqual((g['log'][0]['how'],g['log'][0]['run_state'],g['started_today']),('schedule','running',1))
  t=_sql('SELECT * FROM board_tasks WHERE project=?',self.p); self.assertEqual([x['created_by'] for x in t],['flow:'+self.rid]); self.assertEqual(_t(t[0]['id'])['created_by_label'],'a flow that started by itself')
  self.assertEqual(self.sent,[])   # a run that needs nothing from anyone says nothing
 def test_one_run_at_a_time_and_the_limit_in_24_hours(self):
  self.on(schedule='every 6h',max_day=2); self.due(); fs.flow_starts_tick()
  for _ in range(3): self.due(); fs.flow_starts_tick()
  self.assertEqual(len(self.runs()),1); l=self.log(); self.assertEqual((len(l),l[0]['state'],l[0]['times'],l[0]['detail']),(2,'skipped',3,'Its last run is still going'))   # the same answer is one row
  self.finish(); self.due(); self.assertEqual(fs.flow_starts_tick()[0]['state'],'started'); self.finish()
  self.due(); got=fs.flow_starts_tick()[0]; self.assertEqual((got['state'],got['detail']),('skipped','It already started 2 times in 24 hours (its limit)'))
  self.age(90000); self.due(); self.assertEqual(fs.flow_starts_tick()[0]['state'],'started')
 def test_a_save_starts_it_once_the_project_is_quiet_and_covers_all_of_them(self):
  store.recipe_flow_set(self.rid,[dict(id='py',title='Py',paths=['src/*']),dict(id='doc',title='Doc',paths=['docs/*'])])
  g=self.on(on_save=True,quiet=5); self.assertIsNone(g['waiting'])
  save(self.p,{'src/a.py':'2\n'}); save(self.p,{'README.md':'yo\n'}); self.assertEqual(fs.flow_starts_tick(),[])
  g=store.flow_starts_get(self.rid); self.assertEqual(g['waiting']['revision'],3); self.assertAlmostEqual(g['waiting']['at'],time.time()+300,delta=60)
  self.quiet(); got=fs.flow_starts_tick(); self.assertEqual((got[0]['state'],got[0]['detail']),('started','For revisions 2 to 3'))
  st={s['id']:s['state'] for s in self.runs()[0]['steps']}; self.assertEqual(st,{'py':'started','doc':'skipped'})   # src changed in the first of the two saves
  self.quiet(); self.assertEqual(fs.flow_starts_tick(),[])
 def test_only_the_files_named_and_why_a_save_did_not_count(self):
  self.on(on_save=True,paths=['src/*'],quiet=1); save(self.p,{'README.md':'2\n'}); fs.flow_starts_tick()
  l=self.log(); self.assertEqual(l[0]['state'],'nomatch'); self.assertEqual(l[0]['detail'],'Revision 2: It changed README.md; none of these match src/*'); self.assertIsNone(store.flow_starts_get(self.rid)['waiting'])
  save(self.p,{'src/b.py':'2\n'}); fs.flow_starts_tick(); self.quiet(); self.assertEqual(fs.flow_starts_tick()[0]['state'],'started')
 def test_its_own_save_never_starts_it_again(self):
  self.on(on_save=True,quiet=1); save(self.p,{'src/a.py':'2\n'}); fs.flow_starts_tick(); self.quiet(); fs.flow_starts_tick()
  run=self.runs()[0]; self.works(run['steps'][0]['task'],{'src/a.py':'3\n'}); self.finish(run)
  fs.flow_starts_tick(); self.quiet(); self.assertEqual(fs.flow_starts_tick(),[]); self.assertEqual(len(self.runs()),1)
  self.assertEqual((self.log()[0]['state'],self.log()[0]['detail']),('ignored','A flow or an event rule made that save'))
  save(self.p,{'src/a.py':'4\n'},'mine'); fs.flow_starts_tick(); self.quiet(); self.assertEqual(fs.flow_starts_tick()[0]['state'],'started')   # a person's save does
 def test_two_flows_and_a_run_by_hand_do_not_start_each_other(self):
  two=self.recipe('Other '+self.t); store.recipe_flow_set(two,ONE); store.flow_starts_set(two,True,on_save=True,quiet=1); self.on(on_save=True,quiet=1)
  run=store.recipe_flow_run(self.rid); self.assertEqual(_sql('SELECT created_by FROM board_tasks WHERE id=?',run['steps'][0]['task'])[0]['created_by'],'web')
  self.works(run['steps'][0]['task'],{'src/a.py':'9\n'}); fs.flow_starts_tick(); self.quiet(); self.assertEqual(fs.flow_starts_tick(),[]); self.assertEqual(self.runs(two),[])
 def test_the_stop_switch_a_pause_the_archive_and_the_routine_hold_it(self):
  self.on(schedule='every 6h',on_save=True,quiet=1); save(self.p,{'src/a.py':'2\n'}); fs.flow_starts_tick(); self.quiet()
  store.control_pause(self.p,'holiday'); self.due(); got=fs.flow_starts_tick(); self.assertEqual([x['state'] for x in got],['skipped']); self.assertIn('Automation is paused for this project: holiday',got[0]['detail'])
  g=store.flow_starts_get(self.rid); self.assertIn('paused',g['held']); self.assertEqual(g['waiting']['revision'],2)   # the save waits; the planned time was left out
  store.control_resume(self.p); store.agents_stop('pause')
  try: self.assertEqual(fs.flow_starts_tick(),[])
  finally: store.agents_resume()
  r=store.routines_list(); me=next(x for x in r['routines'] if x['id']==self.rid)
  store.routine_save(id=self.rid,name=me['name'],prompt='',to=self.w1,enabled=False); self.assertEqual(fs.flow_starts_tick(),[])
  store.routine_save(id=self.rid,name=me['name'],prompt='',to=self.w1,enabled=True); self.assertEqual([x['state'] for x in fs.flow_starts_tick()],['started'])
 def test_approvals_and_the_step_limit_hold_as_by_hand(self):
  store.recipe_flow_set(self.rid,FLOW); self.on(schedule='every 6h'); self.due(); fs.flow_starts_tick(); run=self.runs()[0]
  st={s['id']:s for s in run['steps']}; self.assertTrue(_t(st['ok']['task'])['paused']); self.assertEqual(self.sent,[])
  store.board_task_set(st['build']['task'],status='done'); store.recipe_flow_runs(self.rid); fs.flow_starts_tick(); fs.flow_starts_tick()
  self.assertEqual(len(self.sent),1); self.assertEqual(self.sent[0][0],'board'); self.assertIn('OK to ship',self.sent[0][2])   # told once
  self.due(); self.assertIn('still waits for your approval of ok',fs.flow_starts_tick()[0]['detail'])
  store.recipe_flow_approve(run['id'],'ok'); self.finish()
  store.recipe_flow_set(self.rid,FLOW,max_agents=1)
  for n in range(3): self.due(); got=fs.flow_starts_tick()[0]; self.assertEqual(got['state'],'failed'); self.assertIn('Saved limit is 1',got['detail'])
  g=store.flow_starts_get(self.rid); self.assertFalse(g['on']); self.assertIn('could not start 3 times in a row',g['off_why']); self.assertIn('no longer starts by itself',self.sent[-1][1])
 def test_resume_on_the_board_does_not_pass_an_approval(self):   # 1.280.2
  store.recipe_flow_set(self.rid,FLOW); store.recipe_flow_run(self.rid); run=self.runs()[0]; st={s['id']:s['task'] for s in run['steps']}; ok=st['ok']; held=lambda: _sql('SELECT by FROM board_paused WHERE task=?',ok)
  def refused(id=ok):
   with self.assertRaisesRegex(ValueError,'waits for your approval, so no agent gets it. Press Approve'): store.board_task_set(id,paused=False)
  self.assertEqual((_t(ok)['flow_waits'],_t(st['build'])['flow_waits']),('approval','')); refused()
  store.board_task_set(st['build'],status='done'); store.recipe_flow_runs(self.rid); refused(); store.board_task_set(ok,paused=True); refused()   # a pause of your own on top opens nothing
  with self.assertRaises(ValueError): store.board_task_set(ok,paused=False,status='todo')
  store.board_tick(); self.assertEqual(held(),[dict(by='recipe flow')]); self.assertEqual((_t(ok)['status'],_t(ok)['note'],_t(st['ship'])['status']),('todo',board.WAITS_FLOW,'todo'))
  store.board_task_set(st['ship'],paused=True); store.board_task_set(st['ship'],paused=False)   # a step an agent does is paused and resumed as before
  kept=_sql('SELECT steps FROM recipe_flow_runs WHERE id=?',run['id'])[0]['steps']; old={k:{a:b for a,b in x.items() if a!='plan'} for k,x in json.loads(kept).items()}
  with store.connect() as c: c.execute('UPDATE recipe_flow_runs SET steps=? WHERE id=?',(json.dumps(old),run['id']))
  refused()   # a run of an older hub
  with store.connect() as c: c.execute('UPDATE recipe_flow_runs SET steps=? WHERE id=?',('{}',run['id']))
  refused()   # its run is no longer kept
  with store.connect() as c: c.execute('UPDATE recipe_flow_runs SET steps=? WHERE id=?',(kept,run['id']))
  store.recipe_flow_approve(run['id'],'ok'); self.assertEqual((_t(ok)['status'],_t(ok)['flow_waits'],_t(ok)['note'],held()),('done','','',[])); store.board_tick(); self.assertNotEqual(_t(st['ship'])['status'],'cancelled'); self.finish()
 def test_only_when_something_new_was_saved(self):
  self.on(schedule='every 6h',only_new=True); self.due(); self.assertEqual(fs.flow_starts_tick()[0]['state'],'started')
  run=self.runs()[0]; self.works(run['steps'][0]['task'],{'src/a.py':'7\n'}); self.finish(run)
  self.due(); got=fs.flow_starts_tick()[0]; self.assertEqual((got['state'],got['detail']),('skipped','Nothing new was saved since its last run'))   # its own save is nothing new
  save(self.p,{'src/a.py':'8\n'}); self.due(); self.assertEqual(fs.flow_starts_tick()[0]['state'],'started')
 def test_an_event_rule_starts_a_flow_and_never_on_what_a_flow_made(self):
  with self.assertRaisesRegex(ValueError,'Pick one of the flows'): store.event_rule_save(self.p,'done','flow',flow='nope')
  r=store.event_rule_save(self.p,'done','flow',flow=self.rid,cooldown=1); self.assertEqual(r['sentence'],f'When an item, or a task on its own, finishes on the board, start the flow of "Nightly {self.t}"')
  self.assertEqual(store.flow_starts_get(self.rid)['rules'],[dict(id=r['id'],sentence=r['sentence'],on=True)])
  t=store.board_task_add('Mine','',self.p,kind='task')['id']; store.board_task_set(t,status='done')
  self.assertEqual(store.event_rule_try(self.p,r['id'])['shows'],'flow')
  got=er.event_rules_tick(); self.assertEqual([x['state'] for x in got],['done']); run=self.runs()[0]; self.assertEqual(_sql('SELECT created_by FROM board_tasks WHERE id=?',run['steps'][0]['task'])[0]['created_by'],'rule:'+r['id'])
  self.finish(run); self.age(3600); er.event_rules_tick(); self.assertEqual(len(self.runs()),1)   # the flow's own finished task
  self.assertEqual(self.log()[0]['how'],'rule')
  hand=store.recipe_flow_run(self.rid); self.finish(hand); er.event_rules_tick(); self.assertEqual(len(self.runs()),2)   # also when a person started that run
  t=store.board_task_add('Mine too','',self.p,kind='task')['id']; store.board_task_set(t,status='done'); store.control_pause(self.p)
  self.assertEqual(er.event_rules_tick()[0]['state'],'skipped'); store.control_resume(self.p)
 def test_two_looks_at_the_same_moment_start_one(self):
  self.on(schedule='every 6h'); self.due(); r=_sql('SELECT * FROM flow_starts WHERE routine=?',self.rid)[0]; now=time.time()
  with store.connect() as c: f=fs._fs_flow(c,self.rid)
  a=fs._fs_start(f,'schedule',f"at:{int(r['next_run'])}",now); b=fs._fs_start(f,'schedule',f"at:{int(r['next_run'])}",now)
  self.assertEqual((a['state'],b['state'],len(self.runs())),('started','seen',1))
 def test_the_past_of_a_flow_starts_nothing(self):
  save(self.p,{'src/a.py':'2\n'}); save(self.p,{'README.md':'2\n'})
  with store.connect() as c:
   for n,ago in ((1,3),(2,2),(3,1)): c.execute('UPDATE checkpoints SET created=? WHERE project=? AND revision=?',(time.time()-ago*86400,self.p,n))
  g=store.flow_starts_try(self.rid,schedule='daily 02:00',tz='UTC',on_save=True,paths=['src/*'],days=5)
  saves=[x for x in g['rows'] if x['how']=='save']; self.assertEqual([(x['revision'],x['state']) for x in saves],[(3,'nomatch'),(2,'start'),(1,'start')]); self.assertEqual(g['starts'],7); self.assertEqual(len(g['next']),5)
  self.assertIn('Each start would add 1 task to the board: Build it',g['does']); self.assertAlmostEqual(g['held_from'],time.time()-3*86400,delta=60)
  one=store.flow_starts_try(self.rid,schedule='every 6h',max_day=1,days=2); self.assertTrue(any('its limit' in x['why'] for x in one['rows'])); self.assertEqual((self.runs(),self.log()),([],[]))
 def test_deleting_the_routine_or_the_project_takes_it_and_undo_brings_it_back(self):
  self.on(schedule='every 6h',on_save=True); self.due(); fs.flow_starts_tick()
  got=store.routine_delete(self.rid,undo=True); self.assertEqual(_sql('SELECT * FROM flow_starts'),[])
  store.undo_restore(got['undo']); g=store.flow_starts_get(self.rid); self.assertTrue(g['on']); self.assertEqual(len(g['log']),1)
  self.assertIn('flow_start_log',store.project_export(self.p)['content'])
  store.board_settings_set(running=True); store.project_delete(self.p,self.p); fs.flow_starts_tick(); self.assertEqual(_sql('SELECT * FROM flow_start_log'),[])
  self.assertIn('Its project was deleted',_sql('SELECT off_why FROM flow_starts')[0]['off_why'])
 def test_old_decisions_go_and_a_legal_hold_keeps_them(self):
  self.on(on_save=True,paths=['x/*']); save(self.p,{'README.md':'3\n'}); fs.flow_starts_tick(); self.age(40*86400); fs.flow_starts_tick(); self.assertEqual(self.log(),[])

 def test_a_save_that_meets_the_daily_limit_waits_and_the_page_says_so(self):
  self.on(on_save=True,quiet=1,max_day=1); save(self.p,{'a':'1'}); fs.flow_starts_tick(); self.quiet(); self.assertEqual(fs.flow_starts_tick()[0]['state'],'started'); self.finish()
  save(self.p,{'b':'1'}); fs.flow_starts_tick(); self.quiet(); self.assertEqual(fs.flow_starts_tick(),[]); save(self.p,{'c':'1'}); fs.flow_starts_tick()
  g=store.flow_starts_get(self.rid); self.assertEqual((g['waiting']['revision'],g['held']),(4,'It already started once in 24 hours (its limit)')); self.assertAlmostEqual(g['waiting']['at'],time.time()+86400,delta=120)
  wk=next(i for d in store.week_runs(tz='UTC')['days'] for i in d['items'] if i['id']==self.rid); self.assertAlmostEqual(wk['at'],g['waiting']['at'],delta=5)
  self.age(86401); self.quiet(); got=fs.flow_starts_tick(); self.assertEqual([(x['state'],x['detail']) for x in got],[('started','For revisions 3 to 4')]); self.assertIsNone(store.flow_starts_get(self.rid)['waiting'])
  with store.connect() as c: c.execute('UPDATE checkpoints SET created=created-?+revision*3600 WHERE project=?',(2*86400,self.p))   # tried over the past it is the same: the first at once, the next ones together a day later
  t=store.flow_starts_try(self.rid,on_save=True,quiet=1,max_day=1); self.assertEqual([(x['state'],x['what'],x['why'][:18]) for x in t['rows']],[('start','For revisions 2 to 4','It waited: it had '),('start','For revision 1','')])
 def test_a_flow_whose_steps_cannot_all_be_added_leaves_none(self):
  store.recipe_flow_set(self.rid,[dict(id='a',title='A'),dict(id='b',title='B',after=['a']),dict(id='c',title='C',after=['b'])]); self.on(schedule='every 6h'); real=board.board_add; n=[0]; held=[]
  def bad(*a,**k):
   n[0]+=1
   if n[0]%3==0: store.board_tick(); held.append([x['status'] for x in _sql('SELECT status FROM board_tasks WHERE project=?',self.p)]); raise RuntimeError('database is locked')
   return real(*a,**k)
  with unittest.mock.patch.object(board,'board_add',bad):
   for _ in range(2): self.due(); self.assertEqual(fs.flow_starts_tick()[0]['state'],'failed')
   with self.assertRaisesRegex(RuntimeError,'locked'): store.recipe_flow_run(self.rid)
  self.assertEqual((_sql('SELECT title FROM board_tasks WHERE project=?',self.p),self.runs()),([],[])); self.assertEqual(held,[['todo','todo']]*3)   # and none went out meanwhile
  run=store.recipe_flow_run(self.rid); self.assertEqual([s['state'] for s in run['steps']],['started']*3); self.assertEqual(_sql('SELECT * FROM board_paused WHERE task IN (SELECT id FROM board_tasks WHERE project=?)',self.p),[]); store.board_tick(); self.assertEqual(_t(run['steps'][0]['task'])['status'],'underway')
 def test_a_later_step_that_cannot_be_added_does_not_repeat_the_others(self):
  store.recipe_flow_set(self.rid,[dict(id='a',title='A'),dict(id='x',title='X',after=['a'],when='always'),dict(id='y',title='Y',after=['a'],when='always')]); run=store.recipe_flow_run(self.rid)
  store.board_task_set(run['steps'][0]['task'],status='done'); real=board.board_add
  with unittest.mock.patch.object(board,'board_add',lambda *a,**k: (_ for _ in ()).throw(RuntimeError('database is locked')) if a[1]=='Y' else real(*a,**k)):
   for _ in range(3):
    with self.assertRaisesRegex(RuntimeError,'locked'): store.recipe_flow_runs(self.rid)
  store.recipe_flow_runs(self.rid); self.assertEqual(sorted(x['title'] for x in _sql('SELECT title FROM board_tasks WHERE project=?',self.p)),['A','X','Y'])
 def test_a_save_of_its_own_run_with_another_key_does_not_start_it_again(self):
  self.on(on_save=True,quiet=1); run=store.recipe_flow_run(self.rid); task=run['steps'][0]['task']; app=store.tokens_create('App '+self.t)['id']
  save(self.p,{'z':'0'},'before anyone took it',auth=app); fs.flow_starts_tick(); self.assertEqual(store.flow_starts_get(self.rid)['waiting']['revision'],2)   # nobody works on it yet: a person's
  h=store.prompt_handoff_create('web','work',self.w1)['id']; store.prompt_handoff_claim(self.w1,h)
  with store.connect() as c: c.execute('UPDATE flow_starts SET pending=0'); c.execute('INSERT INTO board_attempts(task,handoff,at) VALUES(?,?,?)',(task,h,time.time())); c.execute("UPDATE board_tasks SET handoff=?,status='underway' WHERE id=?",(h,task))
  save(self.p,{'z':'1'},'through an app',auth=app); fs.flow_starts_tick(); self.assertIsNone(store.flow_starts_get(self.rid)['waiting']); self.assertIn('while an agent worked for this flow',self.log()[0]['detail'])
  r=store.event_rule_save(self.p,'saved','flow',flow=self.rid,paths=['z'],cooldown=1)
  save(self.p,{'z':'2'},'by hand',auth='web'); fs.flow_starts_tick(); self.assertEqual(store.flow_starts_get(self.rid)['waiting']['revision'],4)   # made in the portal: a person's
  with store.connect() as c: c.execute('UPDATE flow_starts SET pending=0'); c.execute('UPDATE event_rules SET since=0,looked=0 WHERE id=?',(r['id'],)); c.execute('DELETE FROM checkpoints WHERE project=? AND revision=4',(self.p,)); c.execute('UPDATE projects SET revision=3 WHERE id=?',(self.p,))
  store.prompt_handoff_reply(self.w1,h,'done'); self.finish(); got=er.event_rules_tick(); self.assertEqual((len(self.runs()),got[-1]['state']),(1,'skipped')); self.assertIn('while an agent worked for this flow',got[-1]['detail'])

class RuleTryTests(_Flows):
 def test_over_the_past_with_the_pause_the_cap_and_the_exact_item(self):
  for n in range(4): store.board_task_add(f'Job {n}','',self.p,kind='task')
  ids=[x['id'] for x in _sql('SELECT id FROM board_tasks WHERE project=? ORDER BY title',self.p)]
  for i in ids: store.board_task_set(i,status='done')
  with store.connect() as c:
   for i,ago in zip(ids,(3*86400,2*86400,2*86400-600,3600)): c.execute('UPDATE board_tasks SET finished=?,created=? WHERE id=?',(time.time()-ago,time.time()-4*86400,i))
  before=len(_sql('SELECT id FROM board_tasks'))
  g=store.event_rule_history(self.p,when='done',then='board',title='Follow up',text='About {task}',back=7)
  self.assertEqual((g['runs'],g['left'],[x['state'] for x in g['rows']]),(3,1,['would','skipped','would','would'])); self.assertIn('its cool-down',g['rows'][1]['why'])
  self.assertEqual(g['rows'][0]['title'],'Follow up'); self.assertIn('> Task: Job 3',g['rows'][0]['text']); self.assertAlmostEqual(g['held_from'],time.time()-4*86400,delta=60)
  self.assertEqual(store.event_rule_history(self.p,when='done',then='alert',text='{task} is done',back=1)['rows'][0]['text'],'Job 3 is done')
  self.assertEqual((len(_sql('SELECT id FROM board_tasks')),_sql('SELECT * FROM event_rules')),(before,[]))
  with self.assertRaises(ValueError): store.event_rule_history(self.p)
  with self.assertRaises(ValueError): store.event_rule_history(self.p,when='done',then='alert',text='x',back=61)
 def test_saves_needs_you_and_quiet_times_of_the_past(self):
  for n in range(2,6): save(self.p,{('src/a.py' if n%2 else 'README.md'):str(n)})
  g=store.event_rule_history(self.p,when='saved',then='alert',text='New {revision}',paths=['src/*'],cooldown=1,back=2); self.assertEqual([x['text'] for x in g['rows'] if x['text']],['New 1']); self.assertEqual((g['runs'],g['left']),(1,2))   # 1, 3 and 5 within a minute: its pause holds two back
  t=store.board_task_add('Stuck','',self.p,kind='task')['id']
  with store.connect() as c: c.execute('BEGIN IMMEDIATE'); board._needs_you(c,board._row(c,t),'No idea',time.time()-3600)
  store.board_task_set(t,status='cancelled')   # it moved on since: the board's history still has it
  g=store.event_rule_history(self.p,when='needs_you',then='alert',text='{task}'); self.assertEqual([x['text'] for x in g['rows']],['Stuck'])
  with store.connect() as c:
   for n,ago in ((1,30),(2,29),(3,10),(4,9),(5,1)): c.execute('UPDATE checkpoints SET created=? WHERE project=? AND revision=?',(time.time()-ago*86400,self.p,n))
  g=store.event_rule_history(self.p,when='quiet',then='alert',text='quiet',days=5,back=60); self.assertEqual([round((time.time()-x['at'])/86400) for x in g['rows']],[4,24])
 def test_why_it_did_not_run(self):
  r=store.event_rule_save(self.p,'saved','alert',text='x',paths=['src/*'])
  save(self.p,{'README.md':'2\n'}); save(self.p,{'src/a.py':'2\n'}); save(self.p,{'src/a.py':'3\n'}); er.event_rules_tick(); er.event_rules_tick()
  g=store.event_rule_decisions(self.p,r['id']); self.assertEqual(sorted((x['state'],x['what'][:10]) for x in g['rows']),[('done','Revision 3'),('nomatch','Revision 2'),('skipped','Revision 4')])
  miss=next(x for x in g['rows'] if x['state']=='nomatch'); self.assertEqual(miss['detail'],'It changed README.md; none of these match src/*'); self.assertIn('cool-down',g['now']); self.assertTrue(g['looked'])
  self.assertEqual(store.event_rules_get(self.p)['rules'][0]['held_today'],{'skipped':1})   # the list of runs is as it was
  c1=store.event_rule_save(self.p,'done','alert',text='x'); t=store.board_task_add('Part','',self.p,kind='task')['id']
  with store.connect() as c: c.execute("UPDATE board_tasks SET product='bt_x' WHERE id=?",(t,))
  store.board_task_set(t,status='done'); er.event_rules_tick(); self.assertIn('one task inside an item',store.event_rule_decisions(self.p,c1['id'])['rows'][0]['detail'])
  store.event_rule_delete(self.p,r['id']); self.assertEqual(_sql('SELECT * FROM rule_misses WHERE rule=?',r['id']),[])
  with self.assertRaisesRegex(ValueError,'No such rule'): store.event_rule_decisions(self.p,r['id'])

class SendLaterTests(_Flows):
 def setUp(self):
  super().setUp(); self.told=[]
  p=unittest.mock.patch.object(sl,'_ls_tell',side_effect=lambda v:self.told.append(v['detail'])); p.start(); self.addCleanup(p.stop)
 def tasks(self): return _sql("SELECT * FROM prompt_handoffs WHERE prompt LIKE ?",'%'+self.t+'%')
 def back(self,id,seconds):
  with store.connect() as c: c.execute('UPDATE later_sends SET at=at-? WHERE id=?',(seconds,id))
 def test_a_quick_task_goes_once_at_its_time(self):
  x=store.send_later('Do it '+self.t,self.w1,'codex',at=time.time()+3600,tz='Europe/Berlin'); self.assertEqual((x['state'],x['to_label'].startswith('Worker one'),x['tz']),('waiting',True,'Europe/Berlin'))
  self.assertEqual(sl.later_tick(),[]); self.assertEqual(self.tasks(),[])
  self.back(x['id'],3601); got=sl.later_tick(); self.assertEqual((got[0]['state'],got[0]['detail'].split(' · ')[0]),('sent','Sent at the time you picked')); sl.later_tick()
  [h]=self.tasks(); self.assertEqual((h['from_device'],h['to_device'],h['agent']),('web',self.w1,'codex')); l=store.later_list(); self.assertEqual((l['waiting'],l['past'][0]['handoff'],l['past'][0]['status']),([],h['id'],'pending'))
  for op in (store.later_cancel,store.later_now,store.later_change):
   with self.assertRaisesRegex(ValueError,'gone out'): op(x['id'])
 def test_change_send_now_and_cancel(self):
  a=store.send_later('One '+self.t,self.w1,at=time.time()+3600); b=store.send_later('Two '+self.t,'auto',at=time.time()+3600)
  at=time.time()+7200; x=store.later_change(a['id'],at=at,prompt='One changed '+self.t,to=self.w2); self.assertEqual((x['at'],x['prompt'],x['to']),(at,'One changed '+self.t,self.w2))
  self.assertEqual(store.later_now(a['id'])['detail'].split(' · ')[0],'Sent now by you'); self.assertEqual([h['prompt'] for h in self.tasks()],['One changed '+self.t])
  self.assertEqual(store.later_cancel(b['id'])['state'],'cancelled'); self.back(b['id'],9999); self.assertEqual(sl.later_tick(),[])
  self.assertEqual(store.later_change(b['id'],at=time.time()+60)['state'],'waiting')   # a cancelled one comes back with a new time
  long=store.send_later('Long '+self.t+chr(0xd83d)+'x'*900,self.w1,at=time.time()+60); self.assertIn(chr(0xfffd),long['prompt'])   # half an emoji, which a page's cut can send
  short=next(i for i in store.later_list()['waiting'] if i['id']==long['id']); self.assertLess(len(short['prompt']),500); self.assertEqual((short['prompt_length'],store.later_read(long['id'])['prompt']),(len(long['prompt']),long['prompt'])); store.later_cancel(long['id'])
  for bad in (dict(at=time.time()-3600),dict(at=None),dict(at=time.time()+99*86400),dict(at=float('nan')),dict(at=time.time()+60,prompt=' '),dict(at=time.time()+60,to='nobody-'+self.t),dict(kind='soon')):
   with self.assertRaises(ValueError,msg=bad): store.send_later(**{'prompt':'x','to':self.w1,**bad})
 def test_the_hub_was_off_or_every_agent_stopped(self):
  a=store.send_later('A '+self.t,self.w1,at=time.time()+60); self.back(a['id'],3*3600+60); got=sl.later_tick()[0]; self.assertEqual((got['state'],got['detail'].split(' · ')[0]),('sent','The hub was off at that time, so it went out 3 hours later'))
  b=store.send_later('B '+self.t,self.w1,at=time.time()+60); self.back(b['id'],13*3600); got=sl.later_tick()[0]; self.assertEqual(got['state'],'missed'); self.assertIn('so it was not sent',got['detail']); self.assertEqual(len(self.told),1); self.assertEqual(len(self.tasks()),1)
  self.assertEqual(store.later_now(b['id'])['state'],'sent')
  c=store.send_later('C '+self.t,self.w1,at=time.time()+60); self.back(c['id'],3700); store.agents_stop('pause')
  try: self.assertEqual(sl.later_tick(),[]); self.assertEqual(store.later_list()['waiting'][0]['detail'],'Every agent was stopped')
  finally: store.agents_resume()
  self.assertEqual(sl.later_tick()[0]['detail'].split(',')[0],'Every agent was stopped')
 def test_a_computer_that_is_gone_is_said_once(self):
  k=store.tokens_create('Short lived '+self.t)['id']; a=store.send_later('A '+self.t,k,at=time.time()+60); store.tokens_revoke(k); self.back(a['id'],61); got=sl.later_tick()[0]
  self.assertEqual(got['state'],'failed'); self.assertTrue(got['detail'].startswith('Not sent: ')); self.assertEqual(len(self.told),1); self.assertEqual(sl.later_tick(),[])
 def test_a_saved_prompt_goes_with_its_words_of_then(self):
  r=store.routine_save(name='Tidy '+self.t,prompt='Old words '+self.t,to=self.w1)['id']; self.ids.append(r); x=store.send_later(routine=r,at=time.time()+60); self.assertEqual((x['name'],x['prompt']),('Tidy '+self.t,''))
  with self.assertRaisesRegex(ValueError,'Change the saved prompt itself'): store.later_change(x['id'],prompt='no')
  store.routine_save(id=r,name='Tidy '+self.t,prompt='New words '+self.t,to=self.w1); self.back(x['id'],61); self.assertEqual(sl.later_tick()[0]['state'],'sent'); self.assertEqual([h['prompt'] for h in self.tasks()],['New words '+self.t]); self.assertEqual(store.routine_runs(r)[0]['handoff'],self.tasks()[0]['id'])
  y=store.send_later(routine=r,at=time.time()+60); store.routine_delete(r); self.back(y['id'],61); self.assertEqual(sl.later_tick()[0]['state'],'failed')
 def test_when_the_usage_limit_resets(self):
  with self.assertRaisesRegex(ValueError,'does not know when that limit resets'): store.send_later('R '+self.t,self.w1,'codex',kind='reset')
  at=time.time()+1800; store.usage_limit_hit(self.w1,'codex',resets_at=at)
  o=store.later_options(self.w1,'codex')['resets']; self.assertEqual((o[0]['agent'],o[0]['out'],int(o[0]['at'])),('codex',True,int(at)))
  self.assertEqual(store.later_options(self.w2,'codex')['resets'][0]['agent'],'codex')   # one person, one plan
  x=store.send_later('R '+self.t,self.w1,'codex',kind='reset'); self.assertEqual((x['kind'],x['limit_agent'],int(x['at'])),('reset','codex',int(at+60)))
  self.back(x['id'],1861); got=sl.later_tick(); self.assertEqual(got,[]); w=store.later_list()['waiting'][0]; self.assertEqual(int(w['at']),int(at+60)); self.assertIn('still out of usage',w['detail'])   # the hub still knows it as out: on to the reset
  with store.connect() as c: c.execute('DELETE FROM usage_reports'); c.execute('DELETE FROM usage_levels')
  self.back(x['id'],1861); self.assertEqual(sl.later_tick()[0]['detail'].split(' · ')[0],'Sent when the limit reset')
 def test_the_words_go_with_the_retention_time_for_prompts(self):
  self.addCleanup(store.data_retention_set,prompts=30); store.data_retention_set(prompts=2); a=store.send_later('Sent '+self.t,self.w1,at=time.time()+60); self.back(a['id'],61); sl.later_tick()
  b=store.send_later('Cancelled '+self.t,self.w1,at=time.time()+60); store.later_cancel(b['id']); c_=store.send_later('Waits '+self.t,self.w1,at=time.time()+9*86400)
  r=store.routine_save(name='Tidy '+self.t,prompt='x',to=self.w1)['id']; self.ids.append(r); d=store.send_later(routine=r,at=time.time()+60); store.later_cancel(d['id'])
  sl.later_tick(); self.assertEqual(len(_sql('SELECT * FROM later_sends')),4)
  with store.connect() as c: c.execute('UPDATE later_sends SET updated=updated-?,created=created-?',(3*86400,3*86400))
  sl.later_tick(); self.assertEqual({x['id'] for x in _sql('SELECT id FROM later_sends')},{c_['id'],d['id']})   # one that waits stays, and a saved prompt's line holds no words
 def test_it_follows_a_replaced_key_and_old_ones_go(self):
  from hubstore import key_hygiene as kh
  self.assertIn('later_sends',[t for t,*_ in kh.MOVED])
  x=store.send_later('A '+self.t,self.w1,at=time.time()+60); store.later_cancel(x['id'])
  with store.connect() as c: c.execute('UPDATE later_sends SET updated=updated-?',(31*86400,))
  sl.later_tick(); self.assertEqual(_sql('SELECT * FROM later_sends'),[])

class NotBeforeTests(_Flows):
 def test_the_hand_out_waits_until_the_time(self):
  at=time.time()+3600; t=store.board_task_add('Paint','',self.p,kind='task',not_before=at,not_before_tz='UTC'); self.assertEqual(t['not_before'],at); store.board_tick()
  got=_t(t['id']); self.assertEqual(got['status'],'todo'); self.assertRegex(got['note'],r'^Not before \w{3} \d{4}-\d\d-\d\d \d\d:\d\d \(UTC\)$'); self.assertTrue(any('Not before' in e['text'] for e in got['events']))
  with store.connect() as c: c.execute('UPDATE board_not_before SET at=?',(time.time()-1,))
  store.board_tick(); got=_t(t['id']); self.assertEqual((got['status'],got['not_before']),('underway',None))
  with self.assertRaisesRegex(ValueError,'still waits in To do'): store.board_not_before_set(t['id'],at)
 def test_an_items_time_holds_its_tasks_and_a_group_waits_together(self):
  p=store.board_task_add('Item','',self.p,not_before=time.time()+3600); store.board_tick(); self.assertEqual(_t(p['id'])['status'],'todo')   # not even broken down
  a,b=(store.board_task_add(n,'',self.p,kind='task')['id'] for n in 'AB')
  for x in (a,b): store.board_task_set(x,group='pair')
  store.board_not_before_set(b,time.time()+3600); store.board_tick(); self.assertEqual([_t(x)['status'] for x in (a,b)],['todo','todo'])
  self.assertIsNone(store.board_not_before_set(b,0)['not_before']); store.board_tick(); self.assertEqual(_t(a)['status'],'underway')
  with store.connect() as c: c.execute('UPDATE board_tasks SET product=? WHERE id=?',(p['id'],b))
  self.assertTrue(_t(b)['not_before'])
 def test_refusals_and_removal(self):
  for bad in (time.time()-5,True,time.time()+400*86400,'soon'):
   with self.assertRaises(ValueError,msg=bad): store.board_task_add('X','',self.p,kind='task',not_before=bad)
  with self.assertRaisesRegex(ValueError,'Only the portal'): store.board_add(self.w1,'X','',self.p,kind='task',not_before=time.time()+60)
  self.assertEqual(_sql("SELECT * FROM board_tasks WHERE title='X' AND project=?",self.p),[])
  t=store.board_task_add('Y','',self.p,kind='task',not_before=time.time()+60)['id']; store.board_task_set(t,status='cancelled'); store.board_task_remove(t); self.assertEqual(_sql('SELECT * FROM board_not_before'),[])

 def test_it_is_not_called_the_next_one_nor_waiting_for_an_agent(self):
  a=store.board_task_add('Later','',self.p,kind='task',priority=1,not_before=time.time()+7200,not_before_tz='UTC')['id']; b=store.board_task_add('Now','',self.p,kind='task',priority=2)['id']
  self.assertEqual(store.board_task_place([b],last=True)['next'],b); store.board_task_place(reset=True)
  e=store.queue_explain(a); self.assertRegex(e['limiting'],r'^the time set for it \(not before \w{3} \d{4}-\d\d-\d\d \d\d:\d\d \(UTC\)\)$'); self.assertGreaterEqual(e['estimated_minutes'],119); self.assertIn('does not change this wait',e['what_if'])
  self.assertEqual([x['limiting'][:12] for x in store.queue_view()['waiting'] if x['id'] in (a,b)],['the time set','a free agent']); store.board_not_before_set(a,0); self.assertEqual(store.board_task_place([b],last=True)['next'],a)

class WeekTests(_Flows):
 def mine(self,w): return {d['date']:[i for i in d['items'] if self.t in i['name'] or i.get('project')==self.p] for d in w['days']}
 def test_every_kind_on_its_day_and_repeats_folded(self):
  r=store.routine_save(name='Often '+self.t,prompt='x',to=self.w1,schedule='every 2h',tz='UTC')['id']; self.ids.append(r); self.on(schedule='daily 02:00',tz='UTC')
  store.send_later('Later '+self.t,self.w1,at=time.time()+3*86400); t=store.board_task_add('Task '+self.t,'',self.p,kind='task',not_before=time.time()+2*86400)['id']
  store.control_set(self.p,dict(window=dict(days=list(range(7)),start='01:00',end='03:00',tz='UTC')))
  self.assertEqual(store.maint_tests_get(self.p)['schedules'],[])
  w=store.week_runs(tz='UTC'); self.assertEqual((len(w['days']),w['days'][0]['date'],w['zone']),(7,datetime.datetime.now(datetime.timezone.utc).date().isoformat(),'UTC')); m=self.mine(w)
  full=list(m.values())[3]; often=[i for i in full if i['kind']=='routine']; self.assertEqual((len(often),often[0]['count'],len(often[0]['times'])),(1,12,8))
  kinds=[i['kind'] for d in m.values() for i in d]; self.assertEqual((kinds.count('later'),kinds.count('task')),(1,1)); self.assertTrue(6<=kinds.count('flow')<=7); self.assertTrue(6<=kinds.count('window')<=8)
  task=next(i for d in m.values() for i in d if i['kind']=='task'); self.assertEqual(task['id'],t)
  for d in w['days']: self.assertEqual([i['at'] for i in d['items']],sorted(i['at'] for i in d['items']))
  up=store.upcoming_runs(48); got=[i['kind'] for i in up['items'] if self.t in i['name'] or i.get('project')==self.p]; self.assertIn('flow',got); self.assertNotIn('later',got)
  store.control_pause(self.p); self.assertIn('paused',next(i for i in store.week_runs(tz='UTC')['days'][2]['items'] if i['kind']=='flow' and i['id']==self.rid)['reason'])
 def test_days_are_the_persons_own(self):
  now=datetime.datetime.now(datetime.timezone.utc); at=(now+datetime.timedelta(days=2)).replace(hour=23,minute=30,second=0,microsecond=0)
  store.send_later('Edge '+self.t,self.w1,at=at.timestamp())
  day=lambda **k:next(d for d,x in self.mine(store.week_runs(**k)).items() if x)
  self.assertEqual(day(tz='UTC'),at.date().isoformat()); self.assertEqual(day(tz='Africa/Johannesburg'),(at.date()+datetime.timedelta(days=1)).isoformat())
  for bad in (dict(days=0),dict(days=15),dict(tz='bad zone!'),dict(utc_offset=9999)):
   with self.assertRaises(ValueError): store.week_runs(**bad)

class FlowsOverHttpTests(AdminBase):
 def tearDown(self): _clear_new(); super().tearDown()
 def test_who_may_and_the_calls_as_the_portal_makes_them(self):
  own,_=self.make_admin('own-'+self.t,'owner'); aud,_=self.make_admin('aud-'+self.t,'auditor'); sec,_=self.make_admin('sec-'+self.t,'security'); plain=self.session('pla-'+self.t); mt=self.session('mt-'+self.t); store.person_set(self.person('mt-'+self.t),role='maintainer'); store.project_member_set(self.p,self.person('mt-'+self.t),'maintainer')
  k=store.tokens_create('Http '+self.t)['id']; code=lambda who,op,**a:self.me(who,op,**a).status_code
  x=self.admin('send_later',prompt='From http '+self.t,to=k,at=time.time()+600,tz='UTC'); self.assertEqual(x['by'],'You (portal)'); co=self.me(own,'send_later',prompt='Co '+self.t,to=k,at=time.time()+600).json()['by']; self.assertTrue(co and co!='You (portal)')
  for who in (aud,sec,plain):
   for op,a in (('send_later',dict(prompt='x',to=k,at=time.time()+600)),('later_list',{}),('later_now',dict(id=x['id'])),('later_cancel',dict(id=x['id'])),('board_not_before_set',dict(id='bt_1')),('flow_starts_get',dict(id='x')),('flow_starts_set',dict(id='x',on=False))):
    self.assertIn(code(who,op,**a),(400,403),(op,))
  self.assertEqual(code(aud,'week_runs'),200); self.assertEqual(code(plain,'week_runs'),400)
  self.assertEqual(self.admin('later_now',id=x['id'])['state'],'sent')
  t=self.admin('board_task_add',title='Http '+self.t,project_id=self.p,kind='task',not_before=time.time()+600,not_before_tz='UTC'); self.assertTrue(t['not_before']); self.assertIsNone(self.admin('board_not_before_set',id=t['id'],at=None)['not_before'])
  # a maintainer tries and explains their own project's rules on their page, and nobody else's
  a=dict(project_id=self.p,when='saved',then='alert',text='x',paths=['*.txt']); got=self.me(mt,'me_event_rule_history',**a); self.assertEqual(got.status_code,200,got.text); self.assertGreaterEqual(got.json()['runs'],1)
  r=self.me(mt,'me_event_rule_save',**a).json(); self.assertEqual(code(mt,'me_event_rule_decisions',project_id=self.p,id=r['id']),200)
  self.assertEqual(code(mt,'me_event_rule_history',**dict(a,project_id=self.q)),403); self.assertEqual(code(plain,'me_event_rule_decisions',project_id=self.p,id=r['id']),403); self.assertEqual(code(aud,'event_rule_history',**a),200); self.assertEqual(code(mt,'event_rule_history',**a),400)
  with store.connect() as c: c.execute('DELETE FROM board_tasks WHERE id=?',(t['id'],))
 def test_a_quick_tasks_words_are_the_owners(self):
  own,_=self.make_admin('own-'+self.t,'owner'); aud,_=self.make_admin('aud-'+self.t,'auditor'); sec,_=self.make_admin('sec-'+self.t,'security'); k=store.tokens_create('Http '+self.t)['id']; words='Letter for Pat '+self.t
  self.admin('send_later',prompt=words,to=k,at=time.time()+3600)
  for op in ('week_runs','upcoming_runs'):
   self.assertIn(words,json.dumps(self.admin(op))); self.assertIn(words,self.me(own,op).text)
   for who in (aud,sec): r=self.me(who,op); self.assertEqual(r.status_code,200,r.text); self.assertNotIn('Pat',r.text); self.assertIn('A quick task',r.text)
 def test_a_maintainers_rule_starts_no_flow_where_only_the_owner_adds_tasks(self):
  mt=self.session('mt-'+self.t); u=self.person('mt-'+self.t); store.person_set(u,role='maintainer'); store.project_member_set(self.p,u,role='maintainer'); k=store.tokens_create('W '+self.t)['id']
  rid=store.routine_save(name='R'+self.t,prompt='',to=k,recipe=dict(project=self.p,kind='status'))['id']; store.recipe_flow_set(rid,ONE); a=dict(project_id=self.p,when='saved',then='flow',paths=['*'],flow=rid)
  r=self.me(mt,'me_event_rule_save',**a); self.assertEqual(r.status_code,200,r.text); had=store.board_settings()['add_by']; store.board_settings_set(add_by='owner')
  try: no=self.me(mt,'me_event_rule_save',**a); save(self.p,{'a':'1'}); er.event_rules_tick()
  finally: store.board_settings_set(add_by=had)
  self.assertIn('only the owner adds tasks',no.text); self.assertEqual(_sql('SELECT id FROM board_tasks WHERE project=?',self.p),[]); self.assertEqual(store.recipe_flow_runs(rid),[])
  with store.connect() as c:
   for t in ('recipes','recipe_flows','routine_runs','recipe_flow_runs'): c.execute(f'DELETE FROM {t} WHERE routine=?',(rid,))
   c.execute('DELETE FROM routines WHERE id=?',(rid,))
 def test_wiring(self):
  new={'flow_starts_get','flow_starts_set','flow_starts_log','flow_starts_try','event_rule_history','event_rule_decisions','send_later','later_list','later_read','later_options','later_change','later_cancel','later_now','board_not_before_set','week_runs'}
  self.assertLessEqual(new,set(operations.ADMIN)); self.assertFalse(new&set(operations.OPS)); self.assertFalse(new&set(operations.DEVICE)); reads={'flow_starts_get','flow_starts_log','flow_starts_try','event_rule_history','event_rule_decisions','later_list','later_read','later_options','week_runs'}
  self.assertLessEqual(reads,set(operations.UNAUDITED)); self.assertFalse((new-reads)&set(operations.UNAUDITED)); self.assertLessEqual({'me_event_rule_history','me_event_rule_decisions'},access.READ_OPS&sso_ops.PERSON_READS)
  src=(ROOT/'hubweb'/'maintenance.py').read_text(encoding='utf-8'); self.assertIn('store.flow_starts_tick()',src); self.assertIn('store.later_tick()',src)

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class FlowsPageTests(unittest.TestCase):
 def test_the_portal_scripts(self):
  for f in ('flow_starts_test.js','send_later_test.js','week_test.js'):
   r=subprocess.run(['node',str(ROOT/'portal_tests'/f)],capture_output=True,text=True,timeout=60); self.assertEqual(r.returncode,0,f+'\n'+r.stdout+r.stderr)
