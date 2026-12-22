"""Private, expiring Docker previews of a board task's candidate (hub 1.163.0 with client aihub-1.81.0; December 20 review, larger proposal 1;
hubstore/previews.py, docs/acceptance.md#previews). No Docker engine: the computer's answers are reported by hand."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hub_tests.board_cases import _Base, _task
from hubstore import previews
__all__=['PreviewTests']

STACKS=dict(docker=True,allowed=True,stacks=[])


class PreviewTests(_Base):
 def setUp(self):
  super().setUp()
  store.board_agent_set(self.w1,'worker','opencode'); store.board_settings_set(review='off',any_agent=False,merge_reviewed=False)
  self.p=store.create_project('Previewed '+self.t)['id']; save(self.p,{'app.py':'print(1)\n','deploy/compose.yaml':'services: {}\n'},'start')
  self.box=store.tokens_create('Docker box '+self.t)['id']; store.deploy_found_report(self.box,STACKS)
  self.addCleanup(self.drop)
 def drop(self):
  with store.connect() as c: c.execute('DELETE FROM deploy_found WHERE device=?',(self.box,)); c.execute('DELETE FROM board_previews')
 def work(self,text):
  tid=store.board_task_add('Change the app '+text,project_id=self.p,kind='task')['id']; store.board_tick()
  h,_,_,_=_task(self.w1); store.prompt_handoff_claim(self.w1,h)
  rev=store.get_project(self.p,history=False)['revision']
  prop=store.propose_change(project_id=self.p,base_revision=rev,title='Work',edits=[{'path':'app.py','content':text}],auth=self.w1,worker_handoff=h)
  return tid,h,prop
 def tasks(self,pid): return [dict(r) for r in store.tasks_list(pid)]
 def test_a_preview_runs_the_staged_candidate_and_comes_down_with_its_volumes(self):
  tid,h,prop=self.work('print(2)\n')
  with self.assertRaisesRegex(ValueError,'no candidate'): store.board_preview_start(store.board_task_add('Nothing yet',project_id=self.p,kind='task')['id'])
  pv=store.board_preview_start(tid,hours=2)
  self.assertEqual((pv['state'],pv['device']),('starting',self.box)); self.assertGreater(pv['left_seconds'],7000)
  pid=pv['preview']; files=store.get_project(pid,history=False)['manifest']
  self.assertEqual(store.read_file(pid,'app.py',include_base64=False)['text'],'print(2)\n')   # the staged change, not the project's revision
  self.assertIn('deploy/compose.yaml',files)
  kinds={(t['kind'],t['name'],t['status']) for t in self.tasks(pid)}
  self.assertIn(('deploy_setup','preview','pending'),kinds); self.assertIn(('sync','','pending'),kinds)   # the owner's press is the yes
  self.assertEqual(store.read_file(self.p,'app.py',include_base64=False)['text'],'print(1)\n')   # the real project is untouched
  claimed=store.tasks_claim(self.box); self.assertEqual([t['kind'] for t in claimed][:1],['deploy_setup'])
  for t in claimed:
   store.tasks_report(self.box,t['id'],'done','Ready' if t['kind']=='deploy_setup' else 'Revision 1 is live\nPreview at http://127.0.0.1:49153 (web)')
  store.board_tick(); got=store.board_previews(tid)[0]
  self.assertEqual(got['state'],'running'); self.assertEqual(got['addresses'],['http://127.0.0.1:49153 (web)'])
  store.board_preview_stop(pv['id']); got=store.board_preview_get(pv['id'])
  self.assertEqual(got['state'],'stopping'); down=[t for t in store.tasks_claim(self.box) if t['kind']=='deploy_teardown']
  self.assertEqual(len(down),1); store.tasks_report(self.box,down[0]['id'],'done','The preview stack is gone, with its volumes')
  previews.pv_sweep(); self.assertEqual(store.board_preview_get(pv['id'])['state'],'ended')
  self.assertNotIn(pid,[p['id'] for p in store.list_projects()])   # the preview project is deleted
 def test_a_preview_goes_when_it_expires_or_the_candidate_moves_on(self):
  tid,h,prop=self.work('print(3)\n')
  pv=store.board_preview_start(tid,hours=1)
  previews.pv_sweep(now=time.time()+3601); got=store.board_preview_get(pv['id'])
  self.assertEqual((got['state'],got['why']),('stopping','It expired'))
  previews.pv_sweep(now=time.time()+3601+previews.PV_GRACE+1)   # the computer never answered: gone after a day anyway
  self.assertEqual(store.board_preview_get(pv['id'])['state'],'ended')
  pv2=store.board_preview_start(tid,hours=4)
  store.approval_decline(prop['id']); store.board_task_set(tid,status='cancelled')
  previews.pv_sweep(); self.assertEqual(store.board_preview_get(pv2['id'])['why'],'Its task ended')
 def test_bad_requests(self):
  tid,h,prop=self.work('print(4)\n')
  for bad in (0,73,True,'4'):
   with self.assertRaises(ValueError): store.board_preview_start(tid,hours=bad)
  with self.assertRaisesRegex(ValueError,'does not allow'): store.board_preview_start(tid,computer=self.w2)
  with self.assertRaisesRegex(ValueError,'No such board task'): store.board_preview_start('bt_nope')
  with store.connect() as c: c.execute('DELETE FROM deploy_found')   # every computer, not only this test's: other tests' reports may still be there
  with self.assertRaisesRegex(ValueError,'No computer allows'): store.board_preview_start(tid)
