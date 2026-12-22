"""Hub 1.230.0 with client aihub-1.90.0: a save that failed at the end of a turn shows on Agents now until a later one works, and a computer
that works on a job beside its check-ins keeps that job past the hub's 30 minutes."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, shutil, subprocess
import store
from hubstore import agent_status
from hubstore.settings import CLAIM_TTL
__all__=['FailedSaveTests','LongJobClaimTests','AgentsNowPageTests']
class FailedSaveTests(unittest.TestCase):
 def setUp(self):
  self.k=store.tokens_create('saves '+tag())['id']; self.p=store.create_project('Saves '+tag())['id']
  self.addCleanup(store.tokens_revoke,self.k)
 def report(self,state='stopped',session='s1',**kw): return store.agent_status_report(self.k,'claude',state,session,self.p,'folder','',**kw)
 def row(self,session='s1'): return next(r for r in store.agent_status_list() if r['client']==self.k and r['session']==session)
 def rows(self):
  with store.connect() as c: return [dict(r) for r in c.execute('SELECT * FROM agent_save_problems WHERE device=?',(self.k,))]
 def test_shown_until_a_later_save_works(self):
  self.report(); self.assertNotIn('save_problem',self.row())
  self.report(save_problem='Save failed:  another\nsync is running '+'x'*400)
  got=self.row(); self.assertTrue(got['save_problem'].startswith('Save failed: another sync is running x')); self.assertLessEqual(len(got['save_problem']),301)
  self.report('working'); self.report(); self.assertIn('save_problem',self.row())   # other reports, and older clients' ones, say nothing about it
  self.report(save_problem=''); self.assertNotIn('save_problem',self.row()); self.assertEqual(self.rows(),[])
  with self.assertRaises(ValueError): self.report(save_problem=5)
 def test_secrets_are_redacted(self):
  secret='ghp_'+'a1B2'*9; self.report(save_problem='Save failed: '+secret); self.assertNotIn(secret,self.row()['save_problem'])
 def test_goes_with_its_row_its_project_and_its_key(self):
  self.report(save_problem='Save failed: x')
  for i in range(agent_status.KEEP+2): self.report(session=f'n{i}')
  self.assertEqual(self.rows(),[])
  self.report(session='old',save_problem='Save failed: x')
  with store.connect() as c: c.execute("UPDATE agent_status SET updated=updated-90*86400 WHERE device=? AND session='old'",(self.k,))
  store.data_rules_tick(force=True); self.assertEqual(self.rows(),[])
  self.report(session='p',save_problem='Save failed: x'); store.project_delete(self.p,self.p); self.assertEqual(self.rows(),[])
 def test_in_the_projects_data_and_kept_under_a_legal_hold(self):
  self.report(save_problem='Save failed: disk full'); got=json.loads(store.project_export(self.p)['content']); self.assertEqual([r['text'] for r in got['failed_saves']],['Save failed: disk full'])
  h=store.legal_hold_place('project',self.p,'Matter '+self.p)
  try:
   self.report(save_problem='')
   with store.connect() as c: kept=[json.loads(r[0]) for r in c.execute("SELECT row FROM hold_copies WHERE tbl='agent_save_problems' AND project=?",(self.p,))]
   self.assertEqual([k['text'] for k in kept],['Save failed: disk full'])
  finally:
   store.legal_hold_end(h['id'],'Closed'); store.legal_hold_copies_clear()
class LongJobClaimTests(unittest.TestCase):
 def setUp(self):
  self.k=store.tokens_create('jobs '+tag())['id']; self.p=store.create_project('Jobs '+tag())['id']; self.addCleanup(store.tokens_revoke,self.k)
 def old(self,*ids):
  with store.connect() as c: c.executemany('UPDATE tasks SET claimed=claimed-? WHERE id=?',[(CLAIM_TTL+60,i) for i in ids])
 def test_a_job_named_as_running_is_not_handed_out_again_and_can_still_be_reported(self):
  a,b=(store.task_create(self.p,self.k,'run',n)['id'] for n in ('one','two'))
  self.assertEqual(len(store.tasks_claim(self.k)),2); self.old(a,b)
  self.assertEqual([t['id'] for t in store.tasks_claim(self.k,running=[a])],[b])
  store.tasks_report(self.k,a,'done','ok')
  for bad in ('x',[1],{'a':1}):
   with self.assertRaises(ValueError): store.tasks_claim(self.k,running=bad)
 def test_nor_is_a_board_deploy_given_up_on(self):
  a=store.task_create(self.p,self.k,'run','one')['id']
  with store.connect() as c: c.execute('INSERT INTO board_deploy_once(task) VALUES(?)',(a,))
  store.tasks_claim(self.k); self.old(a); state=lambda: next(t['status'] for t in store.tasks_list(self.p) if t['id']==a)
  store.tasks_claim(self.k,running=[a]); self.assertEqual(state(),'running')
  store.tasks_claim(self.k); self.assertEqual(state(),'failed')   # nobody works on it any more: as before
 def test_another_computers_ids_change_nothing(self):
  other=store.tokens_create('jobs '+tag())['id']; self.addCleanup(store.tokens_revoke,other); a=store.task_create(self.p,other,'run','one')['id']
  store.tasks_claim(other); self.old(a); store.tasks_claim(self.k,running=[a]); self.assertEqual([t['id'] for t in store.tasks_claim(other)],[a])
@unittest.skipUnless(shutil.which('node'),'needs node')
class AgentsNowPageTests(unittest.TestCase):
 def test_agents_now_shows_a_failed_save(self):
  root=Path(__file__).resolve().parents[1]
  r=subprocess.run(['node',str(root/'portal_tests'/'agents_now_test.js')],capture_output=True,text=True,timeout=60,cwd=root)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
