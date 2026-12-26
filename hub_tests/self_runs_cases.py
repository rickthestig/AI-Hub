"""Hub 1.276.0: everything that runs by itself on one page (hubstore/self_runs.py, hubweb/self_ops.py, docs/runs-by-itself.md), a flow in one go, and a person as a step of a
flow or as what a rule does (hubstore/person_steps.py): over the hub's own HTTP server, from end to end."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, os, shutil, subprocess, sys, threading, time, unittest
from pathlib import Path
import store
from hubstore import access, admins, board, demo, event_rules as er, people_tasks as pt, person_steps as ps, plugins as pl, recipe_flows as rf, self_runs as sr
from hubweb import operations
from hub_tests.admins_cases import AdminBase
__all__=['PersonStepTests','PersonRuleTests','SelfRunsTests','SelfRunsPageTests']
ROOT=Path(__file__).resolve().parents[1]
DAY=86400
def _sql(q,*a):
 with store.connect() as c: return [dict(r) for r in c.execute(q,a).fetchall()] if q.lstrip().upper().startswith('SELECT') else c.execute(q,a) and None
class _Self(AdminBase):
 def setUp(self):
  super().setUp(); self.addCleanup(self.shut); self.shut(); self.maya=self.session('may-'+self.t,('hub-members','proj-a')); self.maya_u=self.person('may-'+self.t)
  store.project_member_set(self.p,self.maya_u,'member'); self.q_='zq'+self.t   # in every word a person writes or is asked
 def shut(self):
  with store.connect() as c:
   for t in ('recipes','recipe_runs','recipe_flows','recipe_flow_limits','recipe_flow_runs','flow_starts','flow_start_log','routine_runs','routines','people_from','people_waits','people_told','people_tasks','event_rules','event_rule_runs','rule_misses',
     'outside_doors','outside_calls','mt_schedules','mt_runs','dep_projects','dep_checks','readme_refresh','readme_runs','ac_policies','ac_events','git_work','git_links','plugin_runs','board_paused','board_events','board_tasks'): c.execute(f'DELETE FROM {t}')
   c.execute("DELETE FROM meta WHERE key IN ('event_rules','plugins')"); c.execute("DELETE FROM plugins WHERE id='rounds'"); c.execute("DELETE FROM plugin_log WHERE plugin='rounds'")
 def step(self,**kw): return dict(dict(id='ask',kind='person',title='Pick a name '+self.q_,detail='The short one '+self.q_,who=self.maya_u,days=3,tz='UTC',after=['build']),**kw)
 def flow(self,*steps,**kw): return self.admin('flow_new',project_id=self.p,name='Launch '+self.t,steps=list(steps) or [dict(id='build',title='Build it'),self.step(**kw),dict(id='ship',title='Name it',after=['ask'])])['routine']
 def run_(self,id): self.admin('recipe_flow_run',id=id); return self.look(id)
 def look(self,id): r=self.admin('recipe_flow_runs',id=id)[0]; return r,{s['id']:s for s in r['steps']}
 def done(self,task): _sql("UPDATE board_tasks SET status='done',finished=? WHERE id=?",time.time(),task)
 def asked(self,who=None): return [t for t in self.me(who or self.maya,'me_people_tasks').json()['tasks'] if self.q_ in t['words'] or self.t in t['words']]
 def waiting(self,**kw):
  """A run whose person has the task now: (flow, their task)."""
  id=self.flow(**kw); _,s=self.run_(id); self.assertEqual(self.asked(),[]); self.done(s['build']['task']); r,s=self.look(id); [t]=self.asked(); self.assertEqual((s['ask']['state'],s['ask']['ask']),('person',t['id'])); return id,t

class PersonStepTests(_Self):
 def test_a_flow_with_a_person_in_the_middle_from_end_to_end(self):
  id=self.flow(); got=self.admin('recipe_flow_get',id=id); self.assertEqual([(s['kind'],s.get('who'),s.get('days')) for s in got['steps']],[('task',None,None),('person',self.maya_u,3),('task',None,None)])
  kept=json.loads(_sql('SELECT steps FROM recipe_flows WHERE routine=?',id)[0]['steps'])[1]; self.assertEqual(kept['kind'],'approval')   # an older hub holds it for a yes, and hands it to no agent
  self.assertEqual({s['id']:s['state'] for s in self.admin('recipe_flow_preview',id=id)['steps']},dict(build='runs',ask='person',ship='runs'))
  r,s=self.run_(id); self.assertEqual((self.asked(),s['ask']['asked'],s['ask']['who_label']),([],False,store.sso_me(self.ps(self.maya_u))['name']))   # nobody is asked before the work before it is done
  self.done(s['build']['task']); r,s=self.look(id); [t]=self.asked(); self.assertEqual((t['more'],t['days'],t['project'],t['waits']),('The short one '+self.q_,3,self.p,1)); self.assertEqual(s['ask']['state'],'person')
  self.assertEqual([x['flow'] for x in self.admin('people_tasks_list')['tasks']],['Launch '+self.t]); held=_sql('SELECT * FROM board_tasks WHERE id=?',s['ask']['task'])[0]; self.assertEqual((held['title'],held['status']),('For a person: step ask','todo'))
  self.assertTrue(_sql('SELECT 1 AS x FROM board_paused WHERE task=?',held['id'])); self.assertNotIn(self.q_,json.dumps(_sql('SELECT * FROM board_tasks'))+json.dumps(_sql('SELECT * FROM board_events')))
  with self.assertRaisesRegex(ValueError,'Approval unavailable'): store.recipe_flow_approve(r['id'],'ask')
  for _ in range(3): self.look(id)
  self.assertEqual(len(_sql('SELECT * FROM people_tasks')),1)   # asked once, however often anybody looks
  self.assertEqual(self.me(self.maya,'me_people_done',id=t['id'],answer='Harbor '+self.q_).json()['state'],'done'); r,s=self.look(id); self.assertEqual((s['ask']['state'],r['state']),('done','running'))
  with store.connect() as c: t2=dict(c.execute('SELECT * FROM board_tasks WHERE id=?',(s['ship']['task'],)).fetchone()); text=board._work_prompt(c,t2,None); other=board._work_prompt(c,dict(c.execute('SELECT * FROM board_tasks WHERE id=?',(s['build']['task'],)).fetchone()),None)
  self.assertIn('Harbor '+self.q_,text); line=next(l for l in text.split('\n') if 'Harbor' in l); self.assertTrue(line.startswith('>'),line); self.assertNotIn('Harbor',other)   # a quote, and only to the step that waited
  self.done(s['ship']['task']); r,_=self.look(id); self.assertEqual(r['state'],'done'); self.assertEqual(_sql('SELECT status FROM board_tasks WHERE id=?',held['id'])[0]['status'],'done')
 def test_an_answer_goes_through_your_approval_to_the_agent_after_it(self):
  id=self.flow(self.step(after=[]),dict(id='ok',kind='approval',title='Fine?',after=['ask']),dict(id='go',title='Use it',after=['ok']),dict(id='far',title='Later',after=['go'])); r,s=self.run_(id); [t]=self.asked()   # first of all: asked at once
  self.assertNotEqual(s['ok']['state'],'approval'); self.me(self.maya,'me_people_done',id=t['id'],answer='Blue'); r,s=self.look(id); self.assertEqual(s['ok']['state'],'approval'); self.admin('recipe_flow_approve',run=r['id'],step='ok')
  with store.connect() as c: got={k:'Blue' in board._work_prompt(c,dict(c.execute('SELECT * FROM board_tasks WHERE id=?',(s[k]['task'],)).fetchone()),None) for k in ('go','far')}
  self.assertEqual(got,dict(go=True,far=False))
 def test_late_refused_and_gone_stop_the_flow_or_let_it_go_on(self):
  def late(t): _sql('UPDATE people_tasks SET due=due-? WHERE id=?',5*DAY,t['id'])
  def cant(t): self.assertEqual(self.me(self.maya,'me_people_cant',id=t['id'],why_text='No time '+self.q_).status_code,200)
  def cancel(t): self.admin('people_task_cancel',id=t['id'])
  for how,words in ((late,'The person is late'),(cant,"The person can't do it"),(cancel,'The task for the person was cancelled')):
   for otherwise in ('stop','go'):
    id,t=self.waiting(otherwise=otherwise); how(t); r,s=self.look(id); b=_sql('SELECT status,note FROM board_tasks WHERE id=?',s['ask']['task'])[0]; self.assertNotIn(self.q_,b['note'])
    if otherwise=='stop': self.assertEqual((r['state'],s['ask']['state'],s['ship']['state'],b['status']),('failed','failed','blocked','needs_you'),how); self.assertIn(words+', so its flow stopped here',b['note']); self.assertEqual(s['ask']['why'],words)
    else: self.assertEqual((r['state'],s['ask']['state'],s['ship']['state'],b['status']),('running','done','started','done'),how)
    self.assertEqual(self.admin('self_runs',project_id=self.p)['rows'][0]['last']['state'],'bad' if otherwise=='stop' else 'going'); self.shut()
 def test_a_step_you_mark_done_lets_the_stopped_flow_go_on(self):
  id=self.flow(self.step(after=[]),dict(id='two',kind='person',title='Second '+self.q_,who=self.maya_u,after=['ask']),dict(id='ship',title='Ship',after=['two'])); self.run_(id); [t]=self.asked(); self.me(self.maya,'me_people_cant',id=t['id'],why_text='No'); r,s=self.look(id); self.assertEqual((r['state'],s['two']['state']),('failed','blocked')); self.look(id)
  self.admin('board_task_set',id=s['ask']['task'],status='done'); r,s=self.look(id); self.assertEqual((r['state'],s['ask']['state'],s['two']['state']),('running','done','person')); [t]=self.asked(); self.assertIn('Second',t['words']); self.me(self.maya,'me_people_done',id=t['id']); r,s=self.look(id); self.assertEqual((s['two']['state'],s['ship']['state']),('done','started'))
 def test_a_person_who_leaves_stops_it_and_one_who_left_is_said_when_it_is_saved(self):
  id,t=self.waiting(); self.admin('person_set',id=self.maya_u,disabled=True); r,s=self.look(id); self.assertEqual((r['state'],s['ask']['why']),('failed','The person left the hub'))
  with self.assertRaisesRegex(ValueError,"Step ask: .*can't sign in now"): store.flow_new_of(self.p,'x',[self.step(after=[])])
  self.assertEqual(len(_sql('SELECT * FROM routines')),1)   # nothing half made
  _,s=self.run_(id); self.done(s['build']['task']); r,s=self.look(id); self.assertEqual(r['state'],'failed'); self.assertIn('The task could not be given: ',s['ask']['why'])   # gone before it was asked
 def test_the_flow_is_deleted_while_it_waits(self):
  id,t=self.waiting(); run=_sql('SELECT id FROM recipe_flow_runs')[0]['id']; self.admin('routine_delete',id=id); store.rf_tick(); self.assertEqual(self.asked(),[]); self.assertEqual(_sql('SELECT state FROM people_tasks')[0]['state'],'cancelled')
  self.assertEqual(_sql('SELECT state FROM recipe_flow_runs WHERE id=?',run)[0]['state'],'stopped'); self.assertEqual(_sql("SELECT status FROM board_tasks WHERE title LIKE 'For a person%'")[0]['status'],'cancelled')
  self.assertEqual(self.me(self.maya,'me_people_done',id=t['id']).json()['error'],pt.PT_GONE_TASK)
 def test_the_hub_restarts_while_it_waits(self):
  id=self.flow(); _,s=self.run_(id); before=_sql('SELECT steps FROM recipe_flow_runs')[0]['steps']; self.done(s['build']['task']); self.look(id); [t]=self.asked()
  _sql('UPDATE recipe_flow_runs SET steps=?',before)   # it stopped after the person was asked and before the run wrote that down
  if not os.environ.get('AIHUB_TEST_POSTGRES'):   # another process on the same data: nothing about a run is kept in memory
   done=subprocess.run([sys.executable,'-c','import store; store.rf_tick()'],cwd=ROOT,env=os.environ,capture_output=True,text=True,timeout=120); self.assertEqual(done.returncode,0,done.stderr[-800:])
  _,s=self.look(id); self.assertEqual(s['ask']['ask'],t['id']); self.assertEqual(len(_sql('SELECT * FROM people_tasks')),1); self.me(self.maya,'me_people_done',id=t['id'],answer='ok'); store.rf_tick(); _,s=self.look(id); self.assertEqual(s['ask']['state'],'done')
 def test_a_paused_project_asks_nobody_and_the_board_can_settle_the_step(self):
  id=self.flow(self.step(after=[]),dict(id='next',title='Next',after=['ask'])); self.admin('control_pause',project_id=self.p,reason='Holidays'); r,s=self.run_(id); self.assertEqual(self.asked(),[]); self.assertIn('paused for this project: Holidays',s['ask']['held']); self.assertEqual(s['ask']['state'],'person')
  self.admin('control_resume',project_id=self.p); self.look(id); [t]=self.asked(); self.admin('board_task_set',id=s['ask']['task'],status='done'); r,s=self.look(id); self.assertEqual((s['ask']['state'],r['state']),('done','running')); self.assertEqual(self.asked(),[])   # you did it yourself: they are not asked any more
 def test_resume_on_the_board_gives_the_step_to_no_agent(self):
  id=self.flow(self.step(after=[])); _,s=self.run_(id); task=s['ask']['task']; r=self.http.post('/api/rpc',json=dict(op='board_task_set',args=dict(id=task,paused=False)),headers=self.web); self.assertEqual(r.status_code,400); self.assertIn('waits for a person',r.json()['error'])
  self.assertTrue(_sql('SELECT 1 AS x FROM board_paused WHERE task=?',task)); self.admin('board_task_set',id=task,status='done'); r,_=self.look(id); self.assertEqual(r['state'],'done')
 def test_what_a_step_for_a_person_takes(self):
  for bad,said in ((dict(who='name'),'say who does it'),(dict(days=-1),'days to do it'),(dict(days=True),'days to do it'),(dict(otherwise='maybe'),'otherwise'),(dict(title='x'*201),'characters'),(dict(who='u_nobody'),'not on this hub'),(dict(tz='No/Where'),'zone')):
   with self.assertRaisesRegex(ValueError,said,msg=bad): store.flow_new_of(self.p,'x',[self.step(after=[],**bad)])
  id=self.flow(self.step(after=[],who='name',who_name='The printer',days=0)); r,s=self.run_(id); self.assertEqual((s['ask']['who_label'],s['ask']['day'],s['ask']['state']),('The printer','','person')); self.assertEqual(self.admin('people_tasks_list')['tasks'][0]['who_label'],'The printer')
  self.admin('recipe_flow_set',id=id,steps=[self.step(after=[],kind='person')],max_agents=0); self.admin('people_task_done',id=self.admin('people_tasks_list')['tasks'][0]['id']); r,_=self.look(id); self.assertEqual(r['state'],'done')

class PersonRuleTests(_Self):
 def rule(self,**kw): return self.admin('event_rule_save',**dict(dict(project_id=self.p,when='routine_failed',then='person',title='Look at it '+self.q_,text='Soon {error}',person=dict(who=self.maya_u,days=2,tz='UTC'),cooldown=1),**kw))
 def tick(self): _sql('UPDATE event_rules SET since=since-5,looked=looked-5'); _sql('UPDATE event_rule_runs SET at=at-3600'); return er.event_rules_tick()
 def test_a_failure_gives_a_person_a_task_with_what_happened(self):
  rid=store.routine_save(name='Nightly '+self.t,prompt='',recipe=dict(project=self.p,kind='status'))['id']; r=self.rule(); name=store.sso_me(self.ps(self.maya_u))['name']; self.assertEqual(r['sentence'],f"When one of this project's routines fails, give {name} a task, with 2 days to do it"); self.assertNotIn(self.q_,r['sentence'])
  _sql('INSERT INTO routine_runs(routine,at,how,outcome,detail) VALUES(?,?,?,?,?)',rid,time.time(),'schedule','failed','No room left'); got=self.tick(); self.assertEqual([g['state'] for g in got],['done'],got); [t]=self.asked()
  self.assertEqual((t['words'],t['days']),('Look at it '+self.q_,2)); self.assertIn('No room left',t['more']); self.assertIn('What happened: The routine',t['more']); self.tick(); self.assertEqual(len(self.asked()),1)
  self.assertEqual(self.admin('event_rule_try',project_id=self.p,id=r['id'])['shows'],'person')
 def test_done_and_late_start_a_rule_and_a_loop_through_a_person_stops(self):
  a=self.admin('people_task_add',text='By hand '+self.t,who_text=self.maya_u,project_id=self.p,tz='UTC'); one=self.rule(when='person_done',text=''); two=self.rule(when='person_late',text='',title='Late '+self.q_)
  self.me(self.maya,'me_people_done',id=a['id'],answer='Fine '+self.q_); got=self.tick(); self.assertEqual([(g['rule'],g['state']) for g in got],[(one['id'],'done')]); [t]=self.asked(); self.assertNotIn('Fine',t['more'])   # what they wrote goes nowhere
  for _ in range(3):   # the task a rule gave is done, and late: no rule runs on it
   for x in self.asked(): _sql('UPDATE people_tasks SET due=due-? WHERE id=?',5*DAY,x['id'])
   self.assertEqual(self.tick(),[]); [self.me(self.maya,'me_people_done',id=x['id']) for x in self.asked()]; self.assertEqual(self.tick(),[])
  self.assertEqual(len(_sql('SELECT * FROM people_tasks')),2); self.assertEqual({x['state'] for x in _sql('SELECT * FROM event_rule_runs') if x['detail'].startswith('A rule made')},{'ignored'})
  b=self.admin('people_task_add',text='Late one '+self.t,who_text=self.maya_u,project_id=self.p,due_text=time.strftime('%Y-%m-%d',time.gmtime(time.time()+DAY)),tz='UTC'); self.assertEqual(self.tick(),[]); now=time.time()+2*DAY+60; got=er.event_rules_tick(now); self.assertEqual([(g['rule'],g['state']) for g in got],[(two['id'],'done')],got); self.assertTrue(b)
 def test_a_loop_of_a_rule_a_flow_and_its_person_stops(self):
  id=self.flow(self.step(after=[])); r=self.rule(when='person_done',then='flow',flow=id); a=self.admin('people_task_add',text='First '+self.t,who_text=self.maya_u,project_id=self.p); self.me(self.maya,'me_people_done',id=a['id'])
  self.assertEqual([g['state'] for g in self.tick()],['done']); self.assertEqual(len(_sql('SELECT * FROM recipe_flow_runs')),1); [t]=self.asked(); self.assertEqual(_sql('SELECT mark FROM people_from WHERE task=?',t['id'])[0]['mark'],'rule:'+r['id'])
  for _ in range(3): self.me(self.maya,'me_people_done',id=t['id']); store.rf_tick(); self.assertEqual(self.tick(),[])
  self.assertEqual(len(_sql('SELECT * FROM recipe_flow_runs')),1)
  self.run_(id); [t]=self.asked(); self.me(self.maya,'me_people_done',id=t['id']); store.rf_tick(); self.assertEqual(self.tick(),[]); self.assertEqual(len(_sql('SELECT * FROM recipe_flow_runs')),2)   # nor what the flow made when you started it
 def test_a_maintainer_has_no_such_rule_and_reads_no_word_of_one(self):
  store.project_member_set(self.p,self.maya_u,'maintainer'); store.person_set(self.maya_u,role='maintainer'); r=self.rule()
  for a in (dict(when='saved',paths=['*'],then='person',title='x'),dict(when='person_done',then='board',text='x'),dict(when='person_late',then='alert',text='x')):
   got=self.me(self.maya,'me_event_rule_save',project_id=self.p,**a); self.assertEqual(got.status_code,403,got.text); self.assertIn("Only this hub's owners give people tasks",got.text)
  got=self.me(self.maya,'me_event_rules',project_id=self.p); self.assertEqual(got.status_code,200,got.text); self.assertNotIn(self.q_,got.text); self.assertNotIn('person_done',got.text); self.assertNotIn(self.q_,self.me(self.maya,'me_event_rule_try',project_id=self.p,id=r['id']).text)
  self.assertNotIn(self.q_,json.dumps(store.project_event_rules('web',self.p)))
  self.me(self.maya,'me_event_rule_switch',project_id=self.p,id=r['id'],on=False); self.assertEqual(self.me(self.maya,'me_event_rule_switch',project_id=self.p,id=r['id'],on=True).status_code,403)
 def test_a_person_who_is_gone_turns_the_rule_off_and_says_so(self):
  rid=store.routine_save(name='N '+self.t,prompt='',recipe=dict(project=self.p,kind='status'))['id']; r=self.rule(); self.admin('person_set',id=self.maya_u,disabled=True)
  for _ in range(er.FAILS_OFF): _sql('INSERT INTO routine_runs(routine,at,how,outcome,detail) VALUES(?,?,?,?,?)',rid,time.time(),'schedule','failed','x'); self.assertEqual([g['state'] for g in self.tick()],['failed'])
  got=[x for x in self.admin('self_runs',project_id=self.p)['rows'] if x['kind']=='rule'][0]; self.assertEqual((got['on'],got['id']),(False,r['id'])); self.assertIn("can't sign in now",got['off_why'])

JOBS=dict({k:v for k,v in json.loads((ROOT/'docs'/'plugin-example'/'plugin.json').read_text(encoding='utf-8')).items() if k not in ('widgets','agents')},id='rounds',name='Rounds',jobs=[dict(key='sweep',title='Sweep the floor',detail='Look',kind='task',project='each',schedule='daily 04:00')])
class SelfRunsTests(_Self):
 def everything(self):
  """One of each kind, as a person makes it where that needs nobody outside."""
  now=time.time(); d={}
  d['flow']=self.flow(self.step(after=[])); self.admin('flow_starts_set',id=d['flow'],on=True,schedule='every 6h',tz='UTC',max_day=2)
  d['routine']=self.admin('routine_save',name='Status '+self.t,recipe=dict(kind='status',project=self.p),schedule='daily 02:00',tz='UTC')['id']; d['bare']=self.admin('routine_save',name='Bare '+self.t,prompt='Do it',schedule='every 2h',tz='UTC')['id']; self.admin('routine_save',name='Saved prompt '+self.t,prompt='Only by hand')
  d['rule']=self.admin('event_rule_save',project_id=self.p,when='saved',then='board',text='Look',paths=['*.md'])['id']
  d['address']=self.admin('outside_make',project_id=self.p,name='Form '+self.t,work=dict(title='Look',text='x'))['id']
  d['test']='mt'+self.t; _sql("INSERT INTO mt_schedules(id,project,name,check_name,hosts,schedule,tz,timeout,created,updated) VALUES(?,?,'Night tests','tests','[]','every 6h','UTC',20,?,?)",d['test'],self.p,now,now)
  _sql("INSERT INTO mt_runs(id,schedule,project,occurrence,revision,state,detail,created,started,finished,seconds) VALUES(?,?,?,?,1,'failed','2 of 9 failed',?,?,?,5)",'r'+self.t,d['test'],self.p,now-60,now-60,now-60,now-55)
  _sql("INSERT INTO dep_projects(project,settings,next_check,last_check,updated) VALUES(?,?,?,?,?)",self.p,json.dumps(dict(on=True,check='schedule',schedule='daily 06:00',tz='UTC')),now+900,now-900,now); _sql("INSERT INTO dep_checks(id,project,at,why,summary) VALUES(?,?,?,'web','Nothing new')",'dc'+self.t,self.p,now-900)
  self.admin('readme_refresh_set',project_id=self.p,settings=dict(on=True)); _sql("INSERT INTO readme_runs(id,project,state,why,created,updated,finished) VALUES(?,?,'failed','The agent gave no text',?,?,?)",'rr'+self.t,self.p,now-50,now-50,now-40)
  _sql("INSERT INTO git_links(project,provider,api,repo,branch,token,created) VALUES(?,'github','https://api.github.com','a/b','main','x',?)",self.p,now); _sql('INSERT INTO git_work(project,settings,looked,next_look,created,updated) VALUES(?,?,?,?,?,?)',self.p,json.dumps(dict(issues=True)),now-30,now+270,now,now)
  self.admin('plugin_install',manifest=JOBS); self.admin('plugins_hub_set',on=True); self.admin('plugin_turn_on',id='rounds',approve=pl._pl_perms(pl._pl_manifest(JOBS))); self.admin('plugin_settings_set',id='rounds',projects=[self.p]); _sql("INSERT INTO plugin_runs(plugin,job,project,next,last,note) VALUES('rounds','sweep',?,?,?,'Not added: full')",self.p,now+500,now-500)
  return d
 def rows(self,who=None,**kw): got=self.me(who,'self_runs',**kw).json() if who else self.admin('self_runs',**kw); return got,{(r['kind'],r['id']):r for r in got['rows']}
 def test_every_kind_is_there_with_its_last_run_and_its_next(self):
  d=self.everything(); store.app_tester_get(self.p); _sql("INSERT INTO at_settings(project,state,data,at) VALUES(?,'on','{}',?)",self.p,time.time()); now=time.time(); got,by=self.rows(project_id=self.p); self.assertEqual((got['failed'],got['hidden'],got['holds']),([],[],[])); self.assertEqual({k for k,_ in by},set(sr.SR_KINDS)); self.assertEqual(got['new'],['flow','routine','rule','address'])
  self.assertNotIn(self.q_,json.dumps(got))   # what a person is asked is not on this page
  near=lambda a,b,s=5: self.assertTrue(a and abs(a-b)<=s,(a,b)); f=by['flow',d['flow']]; self.assertEqual((f['on'],f['starts'],f['last']['state'],f['drop']['op']),(True,'Every 6 hours','none','routine_delete')); near(f['next'],self.admin('flow_starts_get',id=d['flow'])['next_run'],1)
  r=by['routine',d['routine']]; self.assertEqual(r['next'],next(x for x in self.admin('routines_list')['routines'] if x['id']==d['routine'])['next_run']); self.assertNotIn(('routine',d['bare']),by); self.assertNotIn(('routine',d['flow']),by)
  self.assertEqual((by['rule',d['rule']]['next'],by['rule',d['rule']]['next_says']),(None,'When it happens')); a=by['address',d['address']]; self.assertEqual((a['on'],a['next_says']),(True,'It only listens: nothing starts yet'))
  t=by['test',d['test']]; self.assertEqual((t['last']['state'],t['last']['detail']),('bad','Test failed, revision 1: 2 of 9 failed')); near(t['next'],store.maint_tests_get(self.p)['schedules'][0]['next_at'])
  x=by['deps',self.p]; near(x['next'],now+900); near(x['last']['at'],now-900); self.assertEqual((x['last']['detail'],x['starts']),('Nothing new','Every day at 06:00 (UTC)'))
  x=by['readme',self.p]; self.assertEqual((x['on'],x['last']['state'],x['last']['detail']),(True,'bad','The agent gave no text'))
  for state,shown in (('waiting','next'),('pending','next'),('refreshing','going')):   # one that waits does not read as running (1.280.1)
   _sql('UPDATE readme_runs SET state=? WHERE id=?',state,'rr'+self.t); self.assertEqual(self.rows(project_id=self.p)[1]['readme',self.p]['last']['state'],shown)
  _sql("UPDATE readme_runs SET state='failed' WHERE id=?",'rr'+self.t); g=by['git',self.p+':issues']; near(g['next'],now+270); self.assertEqual((g['on'],by['git',self.p+':builds']['on']),(True,False))
  j=by['job','rounds:sweep:'+self.p]; near(j['next'],now+500); self.assertEqual((j['last']['state'],j['last']['detail'],j['name']),('held','Not added: full','Sweep the floor (Rounds)'))
  whole,all_=self.rows(); self.assertIn(('routine',d['bare']),all_); self.assertFalse([1 for (k,i) in all_ if i==self.q],'what is off in another project is not listed for the hub'); self.assertEqual(whole['rows'][0]['project_name'],store.get_project(self.p,history=False)['name'])
 def test_every_switch_and_run_now_is_that_parts_own_and_does_it(self):
  d=self.everything(); _,by=self.rows(project_id=self.p)
  for k,r in by.items():
   if k[0]=='git' or not r['switch']: continue   # GitHub is asked first there
   self.admin(r['switch']['op'],**r['switch']['args']); _,now=self.rows(project_id=self.p); self.assertEqual(now[k]['on'],not r['on'],k); self.assertEqual(now[k]['next'] if r['on'] else None,None,k)
   if k[0]!='address': self.admin(now[k]['switch']['op'],**now[k]['switch']['args']); _,now=self.rows(project_id=self.p); self.assertEqual(now[k]['on'],r['on'],k)
  self.assertTrue(by['flow',d['flow']]['on']); self.assertEqual(self.admin('flow_starts_get',id=d['flow'])['max_day'],2)   # as it was set
  self.admin('routine_save',id=d['routine'],name='New name',prompt='New words',recipe=dict(kind='status',project=self.p),schedule='daily 03:00',tz='UTC'); s=by['routine',d['routine']]['switch']; self.admin(s['op'],**s['args']); r=next(x for x in self.admin('routines_list')['routines'] if x['id']==d['routine']); self.assertEqual((r['name'],r['prompt'],r['enabled']),('New name','New words',False))   # an old page writes nothing back
  run=by['flow',d['flow']]['run']; self.admin(run['op'],**run['args']); _,now=self.rows(project_id=self.p); f=now['flow',d['flow']]; self.assertEqual(f['last']['state'],'going'); self.assertIn('Waits for ',f['last']['detail']); self.assertEqual(f['held'],'Its last run still waits for a person')
  drop=f['drop']; undo=self.admin(drop['op'],**drop['args'])['undo']; self.assertNotIn(('flow',d['flow']),self.rows(project_id=self.p)[1]); self.admin('undo_restore',id=undo); self.assertIn(('flow',d['flow']),self.rows(project_id=self.p)[1])
 def test_the_top_says_what_holds_everything_back(self):
  d=self.everything(); hold=lambda **kw:[(h['what'],h['project']) for h in self.rows(**kw)[0]['holds']]; self.assertEqual(hold(project_id=self.p),[])
  self.admin('control_pause',project_id=self.p,reason='Holidays'); got,by=self.rows(project_id=self.p); self.assertEqual([h['what'] for h in got['holds']],['paused']); self.assertIn('Holidays',got['holds'][0]['says']); self.assertIn('Holidays',by['flow',d['flow']]['held']); self.assertEqual(hold(),[('paused',self.p)]); self.admin('control_resume',project_id=self.p)
  self.admin('event_rules_hub_set',on=False); self.assertEqual(hold(project_id=self.p),[('rules','')]); self.assertEqual(self.rows(project_id=self.p)[1]['rule',d['rule']]['held'],'Rules are off for the whole hub'); self.admin('event_rules_hub_set',on=True)
  self.admin('agents_stop',mode='pause'); self.assertEqual(hold(project_id=self.p),[('stop','')]); self.admin('agents_resume')
  self.admin('project_archive',project_id=self.p,archived=True) if 'project_archive' in operations.ADMIN else _sql('INSERT INTO project_flags(project) VALUES(?)',self.p)
  got,by=self.rows(project_id=self.p); self.assertEqual([h['what'] for h in got['holds']],['archived']); self.assertEqual({r['next'] for r in got['rows']},{None}); self.assertEqual(got['new'],[]); _sql('DELETE FROM project_flags WHERE project=?',self.p)
 def test_what_works_no_more_can_still_be_switched_off(self):
  """Found in the review: a routine whose computer is gone said "No device with that id" and stayed on."""
  k=self.admin('tokens_create',label='Box '+self.t)['id']; r=self.admin('routine_save',name='Nightly '+self.t,prompt='Do it',to=k,schedule='daily 02:00',tz='UTC'); self.admin('tokens_revoke',id=k); _,by=self.rows(); s=by['routine',r['id']]['switch']
  self.assertEqual((s['op'],s['args']['on']),('self_routine_switch',False)); self.assertFalse(self.admin(s['op'],**s['args'])['on']); _,by=self.rows(); self.assertEqual((by['routine',r['id']]['on'],by['routine',r['id']]['next']),(False,None)); s=by['routine',r['id']]['switch']; got=self.http.post('/api/rpc',json=dict(op=s['op'],args=s['args']),headers=self.web); self.assertEqual(got.status_code,400); self.assertIn('No device',got.text)
 def test_the_limit_on_what_waits_and_room_in_a_plan_are_said(self):
  now=time.time(); self.addCleanup(_sql,'DELETE FROM look_limits'); self.addCleanup(_sql,'DELETE FROM room_routines'); id=self.flow(dict(id='build',title='Build it')); self.admin('look_limit_set',project_id=self.p,most=2); hold=lambda **kw:[(h['what'],h['project'],h['says']) for h in self.rows(**kw)[0]['holds']]; self.assertEqual(hold(project_id=self.p),[])
  for i in range(2): _sql("INSERT INTO board_tasks(id,title,status,project,created,updated,created_by) VALUES(?,'x','needs_you',?,?,?,'web')",f'bt_{i}{self.t}',self.p,now,now)
  for kw in ({},dict(project_id=self.p)): [(what,project,says)]=hold(**kw); self.assertEqual((what,project),('look',self.p)); self.assertIn('Waiting for you: at most 2',says); self.assertIn('2 wait',says)
  aud,aud_u=self.make_admin('aud-'+self.t,'auditor'); self.assertEqual(self.rows(aud)[0]['holds'],[]); store.project_member_set(self.p,aud_u,'member'); self.assertEqual([h['what'] for h in self.rows(aud)[0]['holds']],['look'])
  r=self.admin('routine_save',name='Night '+self.t,prompt='Do it',agent='codex',schedule='daily 02:00',tz='UTC')['id']; _sql('INSERT INTO room_routines(routine,due,at) VALUES(?,NULL,?)',r,now); y=self.rows()[1]['routine',r]; self.assertEqual((y['starts'],y['held']),('Every day at 02:00 (UTC), when its plan has room',''))
  _sql('UPDATE room_routines SET due=?',now-60); self.assertIn('waits for room in its plan',self.rows()[1]['routine',r]['held'])
 def test_a_narrower_admin_reads_no_word_of_a_persons_step(self):
  id=self.flow(self.step(after=[]),dict(id='ship',title='Ship it',after=['ask'])); self.run_(id); aud,_=self.make_admin('aud-'+self.t,'auditor'); own,_=self.make_admin('own-'+self.t,'owner'); name=store.sso_me(self.ps(self.maya_u))['name']
  for op,a in (('recipe_flow_get',{}),('recipe_flow_runs',{}),('recipe_flow_preview',{})):
   text=self.me(aud,op,id=id,**a).text; self.assertIn('Ship it',text,op); self.assertNotIn(self.q_,text,op); self.assertNotIn(self.maya_u,text,op); self.assertIn(self.q_,self.me(own,op,id=id,**a).text,op)
  self.assertNotIn(name,self.me(aud,'recipe_flow_runs',id=id).text)
 def test_who_sees_what(self):
  d=self.everything(); self.admin('outside_make',project_id=self.q,name='Elsewhere '+self.t,work=dict(title='Look')); aud,aud_u=self.make_admin('aud-'+self.t,'auditor'); store.project_member_set(self.p,aud_u,'member'); ppl,_=self.make_admin('ppl-'+self.t,'people'); own,_=self.make_admin('own-'+self.t,'owner')
  got,by=self.rows(own); self.assertEqual((got['hidden'],len(got['new'])),([],4)); self.assertIn('Elsewhere',json.dumps(got))
  got,by=self.rows(aud); self.assertEqual((got['hidden'],got['new']),(['flow','routine','tester'],[])); self.assertNotIn('Elsewhere',json.dumps(got)); self.assertEqual({r['switch'] is None and r['run'] is None and r['drop'] is None for r in got['rows']},{True}); self.assertIn(('test',d['test']),by)
  self.assertEqual(self.me(aud,'self_runs',project_id=self.q).status_code,400)
  for who in (ppl,self.maya): self.assertIn(self.me(who,'self_runs').status_code,(400,403))
  for op,a in (('flow_new',dict(project_id=self.p,name='x',steps=[dict(id='a',title='a')])),('self_routine_switch',dict(id=d['routine'],on=False)),('self_flow_switch',dict(id=d['flow'],on=False))):
   for who in (aud,ppl,self.maya): self.assertIn(self.me(who,op,**a).status_code,(400,403),op)
  names={'self_runs','flow_new','self_routine_switch','self_flow_switch'}; self.assertLessEqual(names,set(operations.ADMIN)); self.assertFalse(names&(set(operations.DEVICE)|set(operations.OPS))); self.assertEqual(names&set(operations.UNAUDITED),{'self_runs'})
 def test_one_part_that_cannot_be_read_does_not_take_the_page_away(self):
  self.everything(); _sql("INSERT INTO at_settings(project,state,data,at) VALUES(?,'on','{}',?)",self.p,time.time()); from hubstore import outside
  with unittest.mock.patch.object(outside,'_od_closed',side_effect=RuntimeError('x')),self.assertLogs('aihub.self_runs','ERROR'): got,by=self.rows(project_id=self.p)
  self.assertEqual(got['failed'],['address']); self.assertEqual({k for k,_ in by},set(sr.SR_KINDS)-{'address'})

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class SelfRunsPageTests(_Self):
 def node(self,**env):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'self_runs_test.js')],capture_output=True,text=True,timeout=240,env=dict(os.environ,**env)); self.assertEqual(r.returncode,0,r.stderr+r.stdout); return r.stdout
 def test_the_page(self): self.assertIn('self-runs.js: ok',self.node())
 def test_a_flow_and_a_rule_made_with_the_pages_own_scripts_over_a_real_server(self):
  import uvicorn, server
  uv=uvicorn.Server(uvicorn.Config(server.app,host='127.0.0.1',port=0,log_level='info',access_log=False,lifespan='off')); th=threading.Thread(target=uv.run,daemon=True); th.start(); self.addCleanup(th.join,10); self.addCleanup(setattr,uv,'should_exit',True)
  while not (uv.started and uv.servers and uv.servers[0].sockets): time.sleep(0.02)
  out=json.loads(self.node(AIHUB_SELF_HUB=f'http://127.0.0.1:{uv.servers[0].sockets[0].getsockname()[1]}',AIHUB_SELF_PROJECT=self.p,AIHUB_SELF_PERSON=self.maya_u,AIHUB_SELF_WORD=self.q_).strip().split('\n')[-1])
  self.assertEqual([(s['id'],s['kind'],s.get('who'),s.get('days')) for s in out['flow']['steps']],[('step-1','task',None,None),('step-2','person',self.maya_u,2)]); self.assertNotIn(self.q_,out['end'])
  id=_sql('SELECT routine FROM recipe_flows')[0]['routine']; r,s=self.look(id); self.done(s['step-1']['task']); self.look(id); [t]=self.asked(); self.assertEqual((t['words'],t['days']),('Read it '+self.q_,2))
  [rule]=_sql('SELECT * FROM event_rules'); self.assertEqual((rule['action'],json.loads(rule['params'])['person']['who']),('person',self.maya_u)); self.me(self.maya,'me_people_done',id=t['id']); r,_=self.look(id); self.assertEqual(r['state'],'done')
