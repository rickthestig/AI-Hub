"""Move to review and skip review (hub 1.134.0, hubstore/board_fast.py; client aihub-1.65.0). Move to review sends an Underway task's work to
review now: a client that can wrap up gets a wrap steer, stops the agent and hands back what it has so far, and the task is reviewed on its own,
marked as stopped early. Skip review sends a task's finished work straight to Done; a project that requires review keeps it."""
from hub_tests.fixtures import *  # noqa: F401,F403
from hub_tests.board_cases import _Base, _t
from hubstore import admins, board_fast
from hubweb import operations
__all__=['BoardFastTests']

class BoardFastTests(_Base):
 def setUp(self):
  super().setUp()
  def gone():
   with store.connect() as c:
    for t in ('board_live','board_steers','board_live_can','board_early','board_skip'): c.execute(f'DELETE FROM {t}')
  gone(); self.addCleanup(gone)
 def out(self,review='off',**add):
  """A task whose work one computer has claimed: (task id, key, hand-off id)."""
  self.roster(review=review)
  tid=store.board_task_add('Tidy the parser '+self.t,'Make parse() shorter.',kind='task',**add)['id']
  store.board_tick()
  got=[(k,w['id']) for k in (self.w1,self.w2,self.s) for w in store.prompt_handoffs_poll(k)['waiting'] if w['from_device']=='web' and w['prompt'].startswith('# ')]
  self.assertEqual(len(got),1,got); key,hid=got[0]; store.prompt_handoff_claim(key,hid)
  return tid,key,hid
 def events(self,tid): return ' | '.join(e['text'] for e in _t(tid)['events'])
 def review_offer(self,tid):
  """The review hand-off out for tid now: (key, hand-off id, prompt)."""
  h=_t(tid)['handoff']; self.assertTrue(h)
  for k in (self.w1,self.w2,self.s):
   for w in store.prompt_handoffs_poll(k)['waiting']:
    if w['id']==h: return k,h,w['prompt']
  self.fail('no review offer')

 def test_the_ops_are_registered(self):
  self.assertIn('board_skip_project_set',operations.ADMIN); self.assertIn('board_skip_projects',operations.ADMIN)
  self.assertIn('board_skip_projects',operations.UNAUDITED); self.assertNotIn('board_skip_project_set',operations.UNAUDITED)
  self.assertIn('board_skip_projects',admins.ROLE_OPS['auditor']); self.assertNotIn('board_skip_project_set',admins.ROLE_OPS['auditor'])

 def test_move_to_review_wraps_up_the_run_and_it_is_reviewed_on_its_own(self):
  tid,key,hid=self.out(review='off')
  store.prompt_handoff_live(key,hid,'working\n',state='running',can=['wrap','nonsense'])
  self.assertTrue(_t(tid)['live']['wrap'])
  store.board_task_set(tid,to_review=True)
  t=_t(tid); self.assertEqual(t['status'],'underway'); self.assertEqual(t['note'],board_fast.WRAPPING); self.assertEqual(t['early']['state'],'out')
  with self.assertRaisesRegex(ValueError,'already being moved'): store.board_task_set(tid,to_review=True)
  with self.assertRaisesRegex(ValueError,'being moved to review'): store.board_steer(tid,'pause')
  [s]=store.prompt_handoff_live(key,hid,'')['steers']; self.assertEqual(s['kind'],'wrap')
  store.prompt_handoff_live(key,hid,'stopped\n',state='ended',done=[{'id':s['id'],'result':'done'}])
  store.prompt_handoff_reply(key,hid,'Shortened parse() halfway; tokenize() is left.')
  store.board_tick()
  t=_t(tid); self.assertEqual((t['status'],t['stage']),('review','review')); self.assertEqual(t['early']['state'],'review')
  ev=self.events(tid)
  self.assertIn('You moved it to review: the agent stops and hands back what it has so far',ev); self.assertIn('handed back what it had so far',ev)
  self.assertNotIn('Done (review is off)',ev)   # review is off, but work stopped early is still looked at
  k,h,prompt=self.review_offer(tid)
  self.assertIn('stopped this work early',prompt); self.assertIn('Shortened parse() halfway',prompt)
  store.prompt_handoff_claim(k,h); store.prompt_handoff_reply(k,h,'FIX: tokenize() still needs the same change')
  store.board_tick()
  t=_t(tid); self.assertEqual(t['stage'],'fix'); self.assertIsNone(t['early'])   # sent back with the steps that are left (and out again)

 def test_a_failed_wrap_lets_the_work_go_on(self):
  tid,key,hid=self.out(review='off')
  store.prompt_handoff_live(key,hid,'working\n',can=['wrap'])
  store.board_task_set(tid,to_review=True)
  [s]=store.prompt_handoff_live(key,hid,'')['steers']
  store.prompt_handoff_live(key,hid,'',done=[{'id':s['id'],'result':'failed','detail':'The agent had already finished'}])
  t=_t(tid); self.assertEqual(t['note'],''); self.assertIsNone(t['early'])
  self.assertIn('could not be stopped to move it to review',self.events(tid))
  store.prompt_handoff_reply(key,hid,'All done.'); store.board_tick()
  self.assertEqual(_t(tid)['status'],'done')   # review is off and it was not moved early after all

 def test_without_a_client_that_can_wrap_up(self):
  tid,key,hid=self.out(review='off')
  store.prompt_handoff_live(key,hid,'working\n')   # an older client: a live view, no wrap
  self.assertFalse(_t(tid)['live']['wrap'])
  with self.assertRaisesRegex(ValueError,'aihub-1.65.0'): store.board_task_set(tid,to_review=True)
  with store.connect() as c: c.execute("UPDATE board_tasks SET result='The first round: parse() is shorter.' WHERE id=?",(tid,))   # a task sent back with a fix
  store.board_task_set(tid,to_review=True)
  t=_t(tid); self.assertEqual((t['status'],t['handoff']),('review','')); self.assertEqual(store.prompt_handoff_get(key,hid)['status'],'cancelled')
  self.assertIn('the answer from its last round goes to review',self.events(tid))
  store.board_tick(); k,h,prompt=self.review_offer(tid); self.assertIn('stopped this work early',prompt)

 def test_what_cannot_move_to_review(self):
  self.roster(review='off')
  item=store.board_task_add('An item '+self.t,'Two things.')['id']
  with self.assertRaisesRegex(ValueError,'Open one of its tasks'): store.board_task_set(item,to_review=True)
  tid=store.board_task_add('Later '+self.t,'',kind='task')['id']
  store.board_task_set(tid,paused=True)
  with self.assertRaisesRegex(ValueError,'Only a task that is Underway'): store.board_task_set(tid,to_review=True)
  store.board_task_set(tid,paused=False); store.board_tick()
  self.assertEqual(_t(tid)['status'],'underway')
  with self.assertRaisesRegex(ValueError,'No computer has started it yet'): store.board_task_set(tid,to_review=True)
  with self.assertRaisesRegex(ValueError,'on its own'): store.board_task_set(tid,to_review=True,status='cancelled')
  with self.assertRaisesRegex(ValueError,'true or false'): store.board_task_set(tid,to_review='yes')

 def test_skip_review_goes_straight_to_done(self):
  tid,key,hid=self.out(review='worker',skip_review=True)
  self.assertEqual(_t(tid)['skip_review']['choice'],'skip'); self.assertTrue(_t(tid)['skip_review']['on'])
  store.prompt_handoff_reply(key,hid,'Done: parse() is shorter.'); store.board_tick()
  t=_t(tid); self.assertEqual(t['status'],'done'); self.assertIn('Done without review (skip review is on for this task)',self.events(tid))
  with self.assertRaisesRegex(ValueError,'Only the portal'): store.board_add(self.w1,'Mine '+self.t,kind='task',skip_review=True)
  with self.assertRaisesRegex(ValueError,'true or false'): store.board_task_add('x',kind='task',skip_review='yes')
  with self.assertRaisesRegex(ValueError,"'skip', 'review' or ''"): store.board_task_set(tid,skip_review='maybe')

 def test_an_items_choice_and_a_tasks_own(self):
  self.roster(review='worker')
  item=store.board_task_add('An item '+self.t,'Two things.')['id']
  kid=dict(id='bt_kid'+self.t,product=item,project='')
  store.board_task_set(item,skip_review='skip')
  with store.connect() as c:
   self.assertEqual(board_fast.skip_for(c,kid),(True,'skip review is on for its item'))
   board_fast.skip_set(c,'task',kid['id'],'review')
   self.assertEqual(board_fast.skip_for(c,kid),(False,''))   # its own choice wins
   board_fast.forget(c,kid['id'])
  self.assertEqual(_t(item)['skip_review']['choice'],'skip')

 def test_a_project_that_requires_review_wins(self):
  self.roster(review='worker')
  p=store.create_project('Fast review '+self.t)['id']
  got=store.board_skip_project_set(p,True); self.assertEqual((got['skip'],got['required']),(True,False))
  self.assertIn(p,[x['project'] for x in store.board_skip_projects()['projects']])
  with self.assertRaisesRegex(ValueError,'No such project'): store.board_skip_project_set('nope'+self.t,True)
  tid=store.board_task_add('Project work '+self.t,'',project_id=p,kind='task')['id']
  with store.connect() as c: self.assertEqual(board_fast.skip_for(c,c.execute('SELECT * FROM board_tasks WHERE id=?',(tid,)).fetchone()),(True,'skip review is on for its project'))
  def undo():
   with store.connect() as c: c.execute('DELETE FROM dev_checks WHERE project=?',(p,))
  self.addCleanup(undo)
  with store.connect() as c: c.execute('DELETE FROM dev_checks WHERE project=?',(p,)); c.execute('INSERT INTO dev_checks(project,preset,repair) VALUES(?,?,0)',(p,'review-python'))
  with store.connect() as c:
   r=c.execute('SELECT * FROM board_tasks WHERE id=?',(tid,)).fetchone()
   self.assertEqual(board_fast.skip_for(c,r),(False,'Its project requires review, which wins over skip review'))
  self.assertIn('requires review',store.board_skip_project_set(p,True)['note'])
  self.assertTrue(_t(tid)['skip_review']['required'])
  self.assertTrue([x for x in store.board_skip_projects()['projects'] if x['project']==p][0]['required'])
  store.board_skip_project_set(p,False); self.assertNotIn(p,[x['project'] for x in store.board_skip_projects()['projects']])
  store.board_task_remove(tid)
  with store.connect() as c: self.assertIsNone(c.execute("SELECT 1 FROM board_skip WHERE scope='task' AND id=?",(tid,)).fetchone())
