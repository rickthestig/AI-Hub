"""Automation recipes on routines (hub 1.150.0, hubstore/recipes.py, docs/recipes.md): section 4 part 1 of the generalization plan. A recipe
is checked when saved; a status recipe needs no AI; a save makes a save recipe due and a burst of saves runs it once, after the quiet time;
the hub's own revisions and a recipe's own output never start it again; a replayed tick never runs twice for the same source; the daily
limit holds; a deleted project pauses it; an AI answer becomes a proposal only when its diff touches the one file and the file did not change
since; failed runs retry a bounded number of times; preview sends nothing; undo withdraws a waiting proposal."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import time, unittest
import store
from hubstore import recipes as rc, route_rules as rr
from hub_tests.teamwork_users_cases import single
__all__=['RecipeSettingsTests','RecipeRunTests','RecipeAnswerTests']

def later(minutes): return time.time()+minutes*60
def _runs(rid): return store.recipe_runs(rid)
def _rec(rid):
 with store.connect() as c: return dict(c.execute('SELECT * FROM recipes WHERE routine=?',(rid,)).fetchone())
def _mine(rid): return [r for r in store.routines_tick(later(30)) if r.get('routine')==rid]

class _Base(unittest.TestCase):
 def setUp(self):
  single()
  self.t='rc'+tag(); self.key=store.tokens_create('Recipe-'+self.t)['id']; self.made=[]
  self.p=store.create_project('Recipe '+self.t,'A recipe project')['id']
  save(self.p,{'app.py':'x=1\n','README.md':'# Demo\n\nHow to run: python app.py\n'},'first save')
  self.addCleanup(self.tidy)
 def tidy(self):
  have={r['id'] for r in store.routines_list()['routines']}
  for i in self.made:
   if i in have: store.routine_delete(i)
 def add(self,recipe,**kw):
  r=store.routine_save(**{'name':'Recipe '+self.t,'prompt':'','to':self.key,'recipe':dict({'project':self.p},**recipe),**kw}); self.made.append(r['id']); return r
 def waiting(self): return [w for w in store.prompt_handoffs_poll(self.key)['waiting'] if w['to_device']==self.key]
 def answer(self,text,failed=False):
  w=self.waiting(); self.assertTrue(w,'a quick task waits for the key')
  return store.prompt_handoff_reply(self.key,w[-1]['id'],text,failed=failed)

class RecipeSettingsTests(_Base):
 def test_settings_are_checked_and_shown_on_the_routine(self):
  for bad,why in ((dict(kind='nope'),'kind is one of'),(dict(kind='failed_checks'),'check_failed'),(dict(kind='status',trigger='check_failed'),'Only the failed-check'),
                  (dict(kind='duplicates',trigger='save'),'Board recipes'),(dict(kind='readme',output='../x.md'),'output is a file path'),
                  (dict(kind='status',max_day=0),'max_day'),(dict(kind='status',quiet=500),'quiet'),(dict(kind='status',approval='auto'),'approval'),
                  (dict(kind='status',project='nope'),'')):
   with self.subTest(bad=bad), self.assertRaises(ValueError) as e: self.add(bad)
   self.assertIn(why,str(e.exception))
  r=self.add(dict(kind='readme',trigger='save',paths='src/*, *.py',exclude=['secret/']))
  x=r['recipe']
  self.assertEqual((x['kind'],x['trigger'],x['output'],x['paths'],x['exclude'],x['role'],x['approval'],x['ai']),
                   ('readme','save','README.md',['src/*','*.py'],['secret/'],'documentation','propose',True))
  self.assertEqual(r['prompt'],'')   # a recipe needs no prompt of its own
  r=store.routine_save(id=r['id'],name=r['name'],prompt='',to=self.key)   # leaving recipe out keeps it
  self.assertEqual(r['recipe']['kind'],'readme')
  with self.assertRaises(ValueError): store.routine_save(id=r['id'],name=r['name'],prompt='',to=self.key,recipe={})   # removed: it needs a prompt again
  r=store.routine_save(id=r['id'],name=r['name'],prompt='Say hi',to=self.key,recipe={})
  self.assertNotIn('recipe',r)
  self.assertEqual([k['id'] for k in store.recipe_choices()['kinds']],list(rc.KINDS))
 def test_a_project_kept_off_cloud_services_refuses_ai_recipes_but_not_status(self):
  store.setup_route_rules_set(project_id=self.p,data='no_cloud'); rr._cache.clear()
  self.addCleanup(lambda: (store.setup_route_rules_set(project_id=self.p,data=''),rr._cache.clear()))
  with self.assertRaises(ValueError) as e: self.add(dict(kind='summary'))
  self.assertIn('off cloud services',str(e.exception))
  self.assertEqual(self.add(dict(kind='status'))['recipe']['kind'],'status')

class RecipeRunTests(_Base):
 def test_maintenance_rechecks_without_a_save_and_does_not_send(self):
  r=self.add(dict(kind='maintenance'))
  now=time.time()
  def tick(): return rc._run(r,'schedule',now)
  self.assertIn('no results',tick()['text'])
  self.assertEqual(tick()['outcome'],'skipped')
  with store.connect() as c:
   c.execute('INSERT INTO dep_checks(id,project,at,why,rev,total,outdated) VALUES(?,?,?,?,?,?,?)',(self.t,self.p,now,'schedule',1,3,2))
  self.assertIn('2 outdated',tick()['text'])
  self.assertTrue(_runs(r['id'])[0]['repair_available'])
  self.assertEqual(tick()['outcome'],'skipped')
  with store.connect() as c: c.execute('DELETE FROM dep_checks WHERE project=?',(self.p,))
  self.assertEqual(tick()['outcome'],'done')
  self.assertEqual(len(_runs(r['id'])),3)
  self.assertEqual(self.waiting(),[])
 def test_maintenance_only_compares_matching_checks(self):
  r=self.add(dict(kind='maintenance'))
  save(self.p,{'app.py':'x=2'},'change')
  now=time.time()
  with store.connect() as c:
   for rev in (1,2):
    c.execute('INSERT INTO live_check_runs(project,revision,state,started,finished) VALUES(?,?,?,?,?)',(self.p,rev,'failed',now,now))
    for name,fp,states in [('Test','same',['passed','failed']),('Old','same',['failed','failed']),('Fixed','same',['failed','passed']),('Edited',str(rev),['passed','failed'])]:
     c.execute('INSERT INTO live_check_results(project,revision,check_id,fp,scope,name,kind,state,detail,started,finished) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
      (self.p,rev,name,fp,'project',name,'test',states[rev-1],'Private log',now,now))
  p=store.recipe_preview(id=r['id'])
  for text in ('Regression: Test','Still failing: Old','Recovered: Fixed','Failed: Edited'): self.assertIn(text,p['text'])
  self.assertNotIn('Private log',p['text'])
  self.assertNotIn('Regression: Edited',p['text'])
  self.assertEqual(self.waiting(),[])
  self.assertEqual(_runs(r['id']),[])
 def test_a_status_recipe_runs_without_ai_and_sends_nothing(self):
  r=self.add(dict(kind='status'))
  got=store.routine_run(r['id'])
  self.assertEqual(got['outcome'],'done'); self.assertIn('Status of Recipe',got['text']); self.assertIn('no AI',got['text'])
  self.assertEqual(self.waiting(),[])
  runs=_runs(r['id']); self.assertEqual((runs[0]['state'],runs[0]['source']),('done',1))
  self.assertEqual(store.routine_runs(r['id'])[0]['outcome'],'done')
  self.assertEqual(_rec(r['id'])['done_source'],1)
 def test_a_burst_of_saves_runs_once_after_the_quiet_time_and_a_replay_never_twice(self):
  r=self.add(dict(kind='summary',trigger='save',quiet=10))
  save(self.p,{'app.py':'x=2\n'},'second save'); save(self.p,{'app.py':'x=3\n'},'third save')
  self.assertEqual(_rec(r['id'])['pending'],3)
  self.assertEqual([x for x in store.routines_tick(later(1)) if x.get('routine')==r['id']],[])   # not quiet yet
  self.assertEqual(self.waiting(),[])
  got=_mine(r['id']); self.assertEqual([g['outcome'] for g in got],['sent'])
  w=self.waiting(); self.assertEqual(len(w),1)
  prompt=store.prompt_handoff_get(self.key,w[0]['id'])['prompt']
  for want in ('quoted for you','rev 2: second save','rev 3: third save','-x=1','+x=3','(rev N)','from revision 1 to 3'): self.assertIn(want,prompt)
  self.assertNotIn('rev 1: first save',prompt)   # only the saves since the recipe was made
  self.assertEqual(_mine(r['id']),[])   # nothing new: a later tick sends nothing
  again=rc._run(store.connect().execute('SELECT * FROM routines WHERE id=?',(r['id'],)).fetchone(),'trigger',time.time(),3)
  self.assertEqual(again['detail'],'already ran for this')
  self.assertEqual(len(self.waiting()),1)
  with store.connect() as c: n=c.execute('SELECT n FROM route_counts WHERE project=? AND role=?',(self.p,'documentation')).fetchone()[0]
  self.assertEqual(n,1)
 def test_the_hubs_own_revisions_and_its_own_output_never_start_it(self):
  r=self.add(dict(kind='readme',trigger='save'))
  save(self.p,{'README.md':'# Demo\n\nNew words\n'},'readme only')   # what a landed proposal looks like
  self.assertEqual(_rec(r['id'])['pending'],0)
  with store.connect() as c: c.execute('BEGIN IMMEDIATE'); rc._after_save(c,self.p,99,{},{'x':'1'},None)
  self.assertEqual(_rec(r['id'])['pending'],99)   # an ordinary revision would
  with store.connect() as c: c.execute('UPDATE recipes SET pending=0 WHERE routine=?',(r['id'],))
  save(self.p,{'app.py':'x=9\n'},'start page',event_id='start-page-7')   # the hub's own housekeeping
  self.assertEqual(_rec(r['id'])['pending'],0)
  r2=self.add(dict(kind='summary',trigger='save',paths=['docs/*'],exclude=['*.lock']),name='Paths '+self.t)
  save(self.p,{'app.py':'x=10\n','x.lock':'1'},'not docs'); self.assertEqual(_rec(r2['id'])['pending'],0)
  save(self.p,{'docs/a.md':'hi\n'},'docs'); self.assertGreater(_rec(r2['id'])['pending'],0)
 def test_the_daily_limit_holds_and_run_now_is_not_counted(self):
  r=self.add(dict(kind='status',trigger='save',max_day=1,quiet=1))
  save(self.p,{'app.py':'x=2\n'},'a'); self.assertEqual([g['outcome'] for g in _mine(r['id'])],['done'])
  save(self.p,{'app.py':'x=3\n'},'b'); got=_mine(r['id'])
  self.assertEqual(got[0]['outcome'],'skipped'); self.assertIn('limit a day',got[0]['detail'])
  self.assertEqual(store.routine_run(r['id'])['outcome'],'done')
 def test_a_deleted_project_pauses_the_recipe(self):
  r=self.add(dict(kind='status'),schedule='every 1h')
  store.project_delete(self.p,confirm=self.p)
  got=store.routine_run(r['id']); self.assertEqual(got['outcome'],'failed')
  v=[x for x in store.routines_list()['routines'] if x['id']==r['id']][0]
  self.assertFalse(v['enabled']); self.assertIn('deleted',v['recipe']['paused_why'])
 def test_secrets_and_excluded_files_are_left_out_and_preview_sends_nothing(self):
  key='AKIA'+'ABCDEFGHIJKLMNOP'   # written in two parts so this file itself holds no key
  save(self.p,{'conf.py':f'aws_key = "{key}"\n','app.py':'x=2\n','.aihubignore':'private/\n','private/notes.md':'mine\n','skip.md':'s\n'},'more')
  pre=store.recipe_preview(recipe=dict(kind='summary',project=self.p,exclude=['skip.md']),name='Preview',to=self.key)
  left={i['path']:i['why'] for i in pre['left_out']}
  self.assertIn('secret',left['conf.py']); self.assertIn('aihubignore',left['private/notes.md']); self.assertIn('exclusions',left['skip.md'])
  self.assertIn('app.py',pre['included']); self.assertNotIn(key,pre['prompt']); self.assertNotIn('mine',pre['prompt'].split('quoted project data')[1])
  self.assertEqual(self.waiting(),[])
  r=self.add(dict(kind='status'))
  self.assertIn('text',store.recipe_preview(id=r['id'])); self.assertEqual(_runs(r['id']),[])
 def test_duplicates_on_the_board_are_found_without_ai(self):
  now=time.time()
  with store.connect() as c:
   for title in ('Fix the login page timeout error','Fix login page timeout error again','Write the release notes'):
    c.execute("INSERT INTO board_tasks(id,kind,project,title,status,created,updated) VALUES(?,?,?,?,?,?,?)",('bt_'+tag(),'task',self.p,title,'todo',now,now))
  r=self.add(dict(kind='duplicates'))
  got=store.routine_run(r['id']); self.assertEqual(got['outcome'],'done')
  self.assertIn('Fix the login page timeout error',got['text']); self.assertNotIn('release notes',got['text'])
 def test_a_failed_check_starts_the_failed_check_summary_once(self):
  r=self.add(dict(kind='failed_checks',trigger='check_failed'))
  save(self.p,{'app.py':'x=2\n'},'broke it'); now=time.time()
  with store.connect() as c:
   c.execute("INSERT INTO live_check_runs(project,revision,state,started,finished) VALUES(?,?,?,?,?)",(self.p,2,'failed',now,now))
   c.execute("INSERT INTO live_check_results(project,revision,check_id,fp,scope,name,kind,state,detail,started,finished) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
             (self.p,2,'c1','f','project','No secrets','no_secrets','failed','app.py holds a key',now,now))
  got=_mine(r['id']); self.assertEqual([g['outcome'] for g in got],['done'])
  self.assertIn('No secrets: app.py holds a key',got[0]['text']); self.assertIn('app.py (changed)',got[0]['text'])
  self.assertEqual(_mine(r['id']),[])

class RecipeAnswerTests(_Base):
 DIFF='```diff\n--- a/README.md\n+++ b/README.md\n@@ -1,3 +1,4 @@\n # Demo\n \n How to run: python app.py\n+Now with a parser.\n```'
 def sent(self,**kw):
  r=self.add(dict(kind='readme',**kw)); save(self.p,{'app.py':'x=2\n'},'parser')
  self.assertEqual(store.routine_run(r['id'])['outcome'],'sent'); return r
 def test_an_answer_becomes_a_proposal_and_undo_withdraws_it(self):
  r=self.sent(); self.answer('Here it is:\n'+self.DIFF)
  store.routines_tick(time.time())
  run=_runs(r['id'])[0]; self.assertEqual(run['state'],'answered')
  got=store.recipe_propose(r['id'],run['id']); self.assertEqual(got['state'],'proposed')
  mine=[p for p in store.proposals_mine(self.p,auth=self.key)['proposals'] if p['id']==got['proposal']]
  self.assertEqual(len(mine),1)
  self.assertEqual(store.recipe_undo(r['id'],run['id'])['undone'],True)
  self.assertEqual(_runs(r['id'])[0]['state'],'undone')
  with self.assertRaises(ValueError): store.recipe_undo(r['id'],run['id'])
 def test_review_mode_sends_it_by_itself_and_no_change_proposes_nothing(self):
  r=self.sent(approval='review'); self.answer(self.DIFF); store.routines_tick(time.time())
  self.assertEqual(_runs(r['id'])[0]['state'],'proposed')
  save(self.p,{'app.py':'x=3\n'},'more'); store.routine_run(r['id']); self.answer('NO CHANGE'); store.routines_tick(time.time())
  self.assertEqual(_runs(r['id'])[0]['state'],'no_change')
 def test_a_stale_answer_or_one_that_touches_another_file_is_refused(self):
  r=self.sent(); self.answer(self.DIFF); store.routines_tick(time.time())
  run=_runs(r['id'])[0]
  save(self.p,{'README.md':'# Demo\n\nSomeone edited this\n'},'hand edit')
  with self.assertRaises(ValueError) as e: store.recipe_propose(r['id'],run['id'])
  self.assertIn('Stale',str(e.exception)); self.assertEqual(_runs(r['id'])[0]['state'],'stale')
  with self.assertRaises(ValueError) as e: rc._diff_of('```diff\n--- a/app.py\n+++ b/app.py\n@@ -1 +1 @@\n-x=1\n+x=2\n```','README.md')
  self.assertIn('may only propose changes to README.md',str(e.exception))
  with self.assertRaises(ValueError): rc._diff_of(self.DIFF[:-3]+'--- a/app.py\n+++ b/app.py\n@@ -1 +1 @@\n-x\n+y\n```','README.md')
  self.assertIn('-- not a header',rc._diff_of('@@ -1 +1 @@\n--- not a header\n+new\n','README.md'))
 def test_a_failed_answer_is_tried_again_a_bounded_number_of_times(self):
  r=self.sent(); self.answer('I could not do it',failed=True)
  store.routines_tick(time.time())
  x=_rec(r['id']); self.assertEqual((x['attempts'],x['pending']>0),(1,True)); self.assertGreater(x['retry_at'],time.time())
  self.assertEqual(_runs(r['id'])[0]['state'],'failed')
  got=[g for g in store.routines_tick(later(20)) if g.get('routine')==r['id']]
  self.assertEqual(got[0]['outcome'],'sent')   # the retry goes, though a failed run's key would otherwise dedupe it
  self.answer('Still no',failed=True); store.routines_tick(time.time())
  self.assertEqual(_rec(r['id'])['attempts'],2)
  [g for g in store.routines_tick(later(70)) if g.get('routine')==r['id']]
  self.answer('No again',failed=True); store.routines_tick(time.time())
  x=_rec(r['id']); self.assertEqual((x['attempts'],x['retry_at']),(0,None))   # bounded: no more retries
  self.assertEqual([g for g in store.routines_tick(later(200)) if g.get('routine')==r['id'] and g.get('outcome')=='sent'],[])
