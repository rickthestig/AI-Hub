"""Release safeguards (hub 1.165.0 with client aihub-1.82.0; December 20 review, larger proposal 3; hubstore/release_guard.py,
docs/release-safeguards.md). A stage on a disposable host before the homes, an observation window, rules per service, a bad health check
rolled back to a known compatible version, and a non-reversible migration that pauses for the owner instead. No Docker engine: the
computers' answers are reported by hand."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json
import store
from hub_tests.board_cases import _Base
from hubstore import release_guard as rg
__all__=['ReleaseGuardTests']

STACKS=dict(docker=True,allowed=True,stacks=[])
def rev(p): return store.get_project(p,history=False)['revision']


class ReleaseGuardTests(_Base):
 def setUp(self):
  super().setUp()
  self.home=store.tokens_create('Home box '+self.t)['id']; self.stage=store.tokens_create('Stage box '+self.t)['id']
  for k in (self.home,self.stage): store.deploy_found_report(k,STACKS)
  self.addCleanup(self.drop)
  self.p=store.create_project('Released '+self.t)['id']
  save(self.p,{'app.py':'print(1)\n','deploy/compose.yaml':'services: {web: {image: app}}\n','deploy/release.json':'{"schema": 1}'},'start')
  store.deploy_target_set(self.p,f'{self.home}:new')
  self.answer(self.home,'deploy_setup','done','Ready')
  save(self.p,{'app.py':'print(0)\n'},'first deploy')   # a sync for the home
 def drop(self):
  with store.connect() as c:
   for k in (self.home,self.stage): c.execute('DELETE FROM deploy_found WHERE device=?',(k,))
   for t in ('release_rules','release_runs','release_good','release_holds'): c.execute(f'DELETE FROM {t}')
 def answer(self,key,kind,status,text,project=None):
  """The computer behind key takes its waiting tasks and answers the one of this kind."""
  self.held=getattr(self,'held',[])+store.tasks_claim(key)   # a computer takes every waiting task at once
  got=[t for t in self.held if t['kind']==kind and t['target']==key and (project is None or t['project']==project)]
  self.assertTrue(got,f'no {kind} task for that computer')
  for t in got: store.tasks_report(key,t['id'],status,text); self.held.remove(t)
  return got[0]
 def status(self,kind,key=None):
  with store.connect() as c:
   return [dict(r) for r in c.execute('SELECT * FROM tasks WHERE project=? AND kind=? AND target=? ORDER BY created',(self.p,kind,key or self.home))]
 def rel(self,r):
  with store.connect() as c: return dict(c.execute('SELECT * FROM release_runs WHERE project=? AND revision=?',(self.p,r)).fetchone())
 def live(self,observed=True):
  """The home deploys the newest revision; with observed, its watch passes."""
  r=rev(self.p)
  self.answer(self.home,'sync','done',f'Revision {r} is live in the stack')
  if observed: self.answer(self.home,'deploy_observe','done','Observation: passed - 10 minute(s)')
  return r
 def staged(self):
  """The stage computer answers the stage of the newest revision."""
  rg.rg_sweep()
  r=self.rel(rev(self.p)); self.assertEqual(r['phase'],'staging'); self.assertEqual(r['stage_device'],self.stage)
  files=store.get_project(r['stage_project'],history=False)['manifest']; self.assertIn('deploy/compose.yaml',files)
  with store.connect() as c:
   setup=c.execute("SELECT name FROM tasks WHERE project=? AND kind='deploy_setup'",(r['stage_project'],)).fetchone()
  self.assertEqual(setup['name'],'preview')   # private: ports only on the computer's own address, sample-data flags
  self.answer(self.stage,'deploy_setup','done','Ready',r['stage_project'])
  return r

 def test_a_stage_comes_first_and_a_bad_health_check_rolls_back_to_a_known_compatible_version(self):
  store.release_rules_set(self.p,stage_device=self.stage,observe_minutes=10,services={'db':'pause'})
  save(self.p,{'app.py':'print(2)\n'},'two'); good=rev(self.p)
  self.assertEqual(self.status('sync')[-1]['status'],'held')   # the home waits for the stage
  self.assertIn('stage',store.deploy_status(self.p)['homes'][0].get('release',{}).get('note','')+json.dumps(store.release_status(self.p)['runs']))
  r=self.staged(); self.answer(self.stage,'sync','done',f'Revision 1 is live\nPreview at http://127.0.0.1:49153 (web)',r['stage_project'])
  self.assertEqual(self.rel(good)['phase'],'staged'); self.assertEqual(self.status('sync')[-1]['status'],'pending')
  rg.rg_sweep(); self.answer(self.stage,'deploy_teardown','done','The preview stack is gone',r['stage_project']); rg.rg_sweep()
  self.assertNotIn(r['stage_project'],[p['id'] for p in store.list_projects()])   # the stage is taken down and deleted
  self.assertEqual(self.live(),good); self.assertEqual(self.rel(good)['phase'],'kept')
  save(self.p,{'app.py':'print(3)\n'},'three'); bad=rev(self.p)
  r=self.staged(); self.answer(self.stage,'sync','done','Revision 1 is live',r['stage_project'])
  self.answer(self.home,'sync','done',f'Revision {bad} is live in the stack')
  self.assertEqual(self.rel(bad)['phase'],'observing')
  self.answer(self.home,'deploy_observe','failed','Unhealthy: web running unhealthy\nObservation: failed after 3 look(s)')
  back=self.status('deploy_rollback'); self.assertEqual(back[-1]['name'],f'r{good}')
  self.assertEqual(self.rel(bad)['phase'],'rolling_back'); self.assertEqual(self.rel(bad)['known_good'],good)
  self.answer(self.home,'deploy_rollback','done','Recovery: confirmed - the services run the images they ran before')
  self.assertEqual(self.rel(bad)['phase'],'rolled_back')
  self.assertTrue(any('rolled back' in a for a in store.project_health(self.p)['attention']))

 def test_a_non_reversible_migration_pauses_for_the_owner_instead_of_rolling_back(self):
  store.release_rules_set(self.p,observe_minutes=5)
  good=self.live()
  self.assertEqual(self.rel(good)['phase'],'kept')
  save(self.p,{'deploy/release.json':'{"schema": 2, "reversible": false}','app.py':'print(4)\n'},'migrate'); bad=rev(self.p)
  self.answer(self.home,'sync','done',f'Revision {bad} is live in the stack')
  self.answer(self.home,'deploy_observe','failed','Unhealthy: web exited\nObservation: failed after 2 look(s)')
  self.assertEqual(self.status('deploy_rollback'),[])   # never back to a version that might not read the data
  st=store.release_status(self.p); self.assertEqual(st['paused']['revision'],bad); self.assertIn('schema from 1 to 2',st['paused']['reason'])
  save(self.p,{'app.py':'print(5)\n'},'fix')
  self.assertEqual(self.status('sync')[-1]['status'],'held')   # new saves wait while paused
  with store.connect() as c:
   ok,why=rg.rg_compatible(c,self.p,good,bad); self.assertFalse(ok)
   save(self.p,{'deploy/compose.yaml':'services: {web: {image: app2}}\n','deploy/release.json':'{"schema": 1}'},'compose'); later=rev(self.p)
   ok,why=rg.rg_compatible(c,self.p,good,later); self.assertFalse(ok); self.assertIn('compose file changed',why)
  store.release_resume(self.p,'fixed by hand')
  self.assertIsNone(store.release_status(self.p)['paused']); self.assertEqual(self.status('sync')[-1]['status'],'pending')

 def test_rules_per_service_a_failed_stage_and_sending_anyway(self):
  store.release_rules_set(self.p,observe_minutes=5,default_rule='rollback',services={'db':'pause','worker':'ignore'})
  self.live()
  save(self.p,{'app.py':'print(6)\n'},'six'); r6=rev(self.p)
  self.answer(self.home,'sync','done','live'); self.answer(self.home,'deploy_observe','failed','Unhealthy: worker exited')
  self.assertEqual(self.rel(r6)['phase'],'kept_unhealthy')   # ignored
  save(self.p,{'app.py':'print(7)\n'},'seven'); r7=rev(self.p)
  self.answer(self.home,'sync','done','live'); self.answer(self.home,'deploy_observe','failed','Unhealthy: db exited\nUnhealthy: web exited')
  self.assertEqual(self.rel(r7)['phase'],'paused'); self.assertEqual(self.status('deploy_rollback'),[])   # db's rule is pause
  store.release_resume(self.p)
  store.release_rules_set(self.p,stage_device=self.stage,observe_minutes=0)
  save(self.p,{'app.py':'print(8)\n'},'eight'); r8=rev(self.p)
  r=self.staged(); self.answer(self.stage,'sync','failed','web did not start healthy',r['stage_project'])
  self.assertEqual(self.rel(r8)['phase'],'stage_failed'); self.assertEqual(self.status('sync')[-1]['status'],'held')   # the home keeps what it runs
  self.assertEqual(store.release_send_anyway(self.p)['sent'],1); self.assertEqual(self.status('sync')[-1]['status'],'pending')
  for bad in (dict(observe_minutes=121),dict(observe_minutes=True),dict(default_rule='nuke'),dict(services={'web':'maybe'}),dict(stage_device=self.w1)):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.release_rules_set(self.p,**bad)
  with self.assertRaisesRegex(ValueError,'not paused'): store.release_resume(self.p)
