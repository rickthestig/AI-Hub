"""Acceptance criteria for board work (hub 1.163.0; December 20 review, larger proposal 1; hubstore/acceptance.py, docs/acceptance.md)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json
import store
from hub_tests.board_cases import _Base, _t, _task
__all__=['AcceptanceTests']


class AcceptanceTests(_Base):
 def setUp(self):
  super().setUp()
  store.board_agent_set(self.w1,'worker','opencode'); store.board_settings_set(review='off',any_agent=False,merge_reviewed=False)
  self.p=store.create_project('Acceptance '+self.t)['id']
  save(self.p,{'app.py':'print(1)\n'},'start')
 def work(self,tid,files):
  """The worker takes the task and stages a change: (handoff, proposal)."""
  store.board_tick(); h,prompt,_,_=_task(self.w1); store.prompt_handoff_claim(self.w1,h)
  rev=store.get_project(self.p,history=False)['revision']
  prop=store.propose_change(project_id=self.p,base_revision=rev,title='Work',edits=[{'path':k,'content':v} for k,v in files.items()],auth=self.w1,worker_handoff=h)
  return h,prompt,prop
 def test_criteria_read_against_the_candidate_and_marks_tied_to_it(self):
  tid=store.board_task_add('Add a README',project_id=self.p,kind='task')['id']
  got=store.board_acceptance_set(tid,['The README explains how to run it',dict(kind='file',path='README.md',text='There is a README'),
       dict(kind='text',path='README.md',contains='python app.py',text='It says how to start the app'),dict(kind='file',path='secret.txt',absent=True,text='No secrets file'),
       dict(kind='check',check='syntax',text='Python syntax passes'),dict(kind='claims',text='The hub verified its claims')])
  self.assertEqual((got['total'],got['waiting']),(6,6)); self.assertEqual(got['candidate'],'')
  h,prompt,prop=self.work(tid,{'README.md':'Run it with python app.py\n'})
  self.assertIn('Acceptance criteria',prompt); self.assertIn('README.md must exist',prompt); self.assertIn('It says how to start the app',prompt)
  got={x['id']:x for x in store.board_acceptance_get(tid)['criteria']}
  self.assertEqual([got[k]['state'] for k in ('c2','c3','c4')],['met','met','met'])
  self.assertEqual((got['c1']['state'],got['c5']['state']),('waiting','waiting'))   # a manual one waits for an owner; no check result yet
  self.assertIn('acceptance criteria met',next(i for i in store.approvals_inbox()['waiting'] if i['id']==prop['id'])['acceptance'])
  with self.assertRaisesRegex(ValueError,'Only a manual'): store.board_acceptance_mark(tid,'c2')
  store.board_acceptance_mark(tid,'c1',True,'Read it: two lines, clear')
  self.assertEqual({x['id']:x['state'] for x in store.board_acceptance_get(tid)['criteria']}['c1'],'met')
  # the candidate changes: another round stages a different change, and the mark no longer counts
  store.approval_decline(prop['id']); store.board_task_set(tid,status='cancelled'); store.board_task_set(tid,status='todo')   # another round
  h2,_,prop2=self.work(tid,{'README.md':'Run it somehow\n'})
  got={x['id']:x for x in store.board_acceptance_get(tid)['criteria']}
  self.assertEqual(got['c1']['state'],'waiting'); self.assertIn('earlier candidate',got['c1']['evidence'])
  self.assertEqual(got['c3']['state'],'unmet')   # the new text no longer says how to start it
  self.assertIn('acceptance',store.work_log_task('web',tid)); self.assertEqual(store.work_log_task('web',tid)['acceptance']['unmet'],1)
  self.assertEqual(_t(tid)['acceptance']['total'],6)
 def test_an_items_tasks_follow_its_criteria_and_bad_ones_are_refused(self):
  item=store.board_task_add('A notes app',project_id=self.p)['id']
  store.board_acceptance_set(item,['Notes can be tagged'])
  with store.connect() as c:
   c.execute("INSERT INTO board_tasks(id,kind,project,title,detail,size,priority,status,depends,needs_yes,created_by,created,updated,product) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
             ('bt_k'+self.t,'task',self.p,'Tags','', 'small',2,'todo','[]',0,'web',time.time(),time.time(),item))
   from hubstore.acceptance import ac_criteria
   self.assertEqual([x['text'] for x in ac_criteria(c,'bt_k'+self.t)],['Notes can be tagged'])
  for bad in ([dict(kind='magic',text='x')],[dict(kind='file',text='x')],[dict(kind='text',path='a',text='x')],[dict(kind='check',text='x')],[''],['x']*21,
              [dict(kind='file',path='../etc/passwd',text='x')],[dict(id='A B',text='x')]):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.board_acceptance_set(item,bad)
  self.assertEqual(store.board_acceptance_set(item,[])['total'],0)
  with self.assertRaisesRegex(ValueError,'No such board task'): store.board_acceptance_set('bt_nope',['x'])
  with self.assertRaisesRegex(ValueError,'no candidate'): store.board_acceptance_set(item,['Looks right']) and store.board_acceptance_mark(item,'c1')
