"""Hub 1.228.0: one bad thing no longer stops the rest. The agent board goes on past a task it cannot handle, and past an answer no database can
store; a leader's work that died with the hub is asked again; tasks that wait for a cancelled or deleted task, or for each other; background
jobs that fail are shown and alert (hubstore/faults.py); a kept clash keeps the files its agent did not save again; half-written backups are
removed (hubstore/partials.py); a full disk is not answered as busy."""
from hub_tests.fixtures import *  # noqa: F401,F403
import contextlib, io, subprocess
from hubstore import alerts as _alerts, board as _board, db as _dbm, faults, offsite, offsite_targets, partials, recipe_flows
from hub_tests.board_cases import _Base, _answer, _clear, _listen, _t, _task
patch=unittest.mock.patch
__all__=['BoardOneBadTaskTests','BoardDependencyTests','BoardLeaderStoppedTests','BackgroundJobTests','PartialBackupTests','DatabaseFaultTests','PartClashTests','RecipeTickTests',
 'BoardItemResumeTests','BoardHeldItemTests','BoardUnrecordedSendTests','NetworkShareTests']

LOCAL=dict(backend='local',base_url='http://10.0.0.9:9/v1',model='m',allow_local=True)
def text(p,path): return store.read_file(p,path)['text']
def quiet(fn,*a,**k):
 """(result, what it printed): the hub's log."""
 out=io.StringIO()
 with contextlib.redirect_stdout(out): got=fn(*a,**k)
 return got,out.getvalue()

class BoardOneBadTaskTests(_Base):
 def test_a_leaders_odd_answers_are_read(self):
  self.roster(review='off')
  for reply,want in (('{"tasks":[{"title":"a"},{"title":"b","depends":1}]}',[[],[0]]),
                     ('{"tasks":[{"title":"a"},{"title":"b"},{"title":"c","depends":"1, 2."}]}',[[],[],[0,1]]),
                     ('{"tasks":[{"title":"a"},{"title":"b","depends":["1",1.0,2,9,true,null,{"x":1},1.5]}]}',[[],[0]]),
                     ('{"tasks":[{"title":"a \\ud83d\\u0000","detail":"\\udc00","group":"g\\ud800"},{"title":"b","priority":true}]}',[[],[]])):
   p=store.board_task_add('Item '+tag(),'',kind='item'); store.board_tick(); _answer(self.s,reply)
   other=store.board_task_add('Other','',kind='task'); store.board_tick()
   kids=[_t(k['id']) for k in _t(p['id'])['tasks']]
   self.assertEqual([sorted([x['id'] for x in kids].index(d) for d in k['depends']) for k in kids],want,reply)
   self.assertEqual(_t(other['id'])['status'],'underway')
   if 'ud83d' in reply: self.assertEqual((kids[0]['title'],kids[0]['detail'],kids[0]['group']),('a \ufffd','\ufffd','g\ufffd'))
   _clear(); self.roster(review='off')
  with self.assertRaisesRegex(ValueError,'nested too deeply'): _board._tasks_from('['*200000)
 def test_one_answer_that_cannot_be_used_needs_you_and_the_rest_go_on(self):
  self.roster(review='off')
  bad=store.board_task_add('Bad '+self.t,'',kind='task',priority=1); store.board_tick(); _answer(self.w1,'My answer')
  good=store.board_task_add('Good','',kind='task')
  real=_board._verify
  def verify(c,t,reply,now):
   c.execute("UPDATE board_tasks SET title='half done' WHERE id=?",(t['id'],)); raise TypeError("'int' object is not iterable")
  with patch.object(_board,'_verify',verify): _,log=quiet(store.board_tick)
  got=_t(bad['id']); self.assertEqual((got['status'],got['title'],got['result']),('needs_you','Bad '+self.t,'My answer'))   # what the step did is undone
  self.assertIn('Back to To do',got['note']); self.assertNotIn('TypeError',got['note']); self.assertNotIn('Traceback',got['note'])
  self.assertIn('TypeError',log); self.assertIn(bad['id'],log)
  self.assertEqual(_t(good['id'])['status'],'underway')
  self.assertIs(_board._verify,real); _,log=quiet(store.board_tick); self.assertEqual(log,'')
  store.board_task_set(bad['id'],status='todo'); store.board_tick(); self.assertEqual(_t(bad['id'])['status'],'underway')
 def test_one_task_that_cannot_be_planned_or_sent_needs_you(self):
  self.roster(review='off'); prompt,create=_board._work_prompt,_board.prompt_handoff_create
  a=store.board_task_add('Unplannable','',kind='task',priority=1); b=store.board_task_add('Fine','',kind='task')
  def work(c,t,*x): return prompt(c,t,*x) if t['title']!='Unplannable' else {}['no such key']
  with patch.object(_board,'_work_prompt',work): quiet(store.board_tick)
  self.assertEqual((_t(a['id'])['status'],_t(b['id'])['status']),('needs_you','underway'))
  a=store.board_task_add('Unsendable','',kind='task',priority=1); b=store.board_task_add('Fine too','',kind='task')
  def send(who,text,*x,**k):
   if 'Unsendable' in text: raise TypeError('odd')
   return create(who,text,*x,**k)
  with patch.object(_board,'prompt_handoff_create',send): quiet(store.board_tick)
  store.board_tick()
  self.assertEqual((_t(a['id'])['status'],_t(b['id'])['status']),('needs_you','underway'))
 def test_a_leader_answer_that_breaks_the_hub_needs_you(self):
  self.roster(review='off'); store.board_settings_set(controller=LOCAL)
  p=store.board_task_add('Item','',kind='item')
  with patch.object(_board,'_controller_ask',lambda *a,**k:'{"tasks":[{"title":"a"},{"title":"b"}]}'), patch.object(_board,'_broken_down',side_effect=TypeError('odd')): quiet(store.board_tick)
  self.assertEqual((_t(p['id'])['status'],_t(p['id'])['handoff']),('needs_you',''))
 def test_a_busy_database_is_not_the_tasks_fault(self):
  self.roster(review='off'); t=store.board_task_add('Work','',kind='task'); store.board_tick(); _answer(self.w1,'done')
  with patch.object(_board,'_verify',side_effect=sqlite3.OperationalError('database is locked')), self.assertRaises(sqlite3.OperationalError): store.board_tick()
  self.assertEqual(_t(t['id'])['status'],'underway')
  store.board_tick(); self.assertEqual(_t(t['id'])['status'],'done')
 def test_a_part_that_fails_does_not_stop_the_look(self):
  self.roster(review='off'); t=store.board_task_add('Work','',kind='task')
  self.addCleanup(faults.loop_ok,'Agent board: replies')
  with patch.object(_board,'_take_replies',side_effect=TypeError('odd')): quiet(store.board_tick)
  self.assertEqual(_t(t['id'])['status'],'underway')
  self.assertIn('Agent board: replies',[p['name'] for p in store.loop_problems()])

class BoardDependencyTests(_Base):
 def test_a_cancelled_task_hands_its_dependents_to_you(self):
  self.roster(review='off')
  a=store.board_task_add('First step','',kind='task'); b=store.board_task_add('Second','',kind='task',depends=[a['id']]); d=store.board_task_add('Third','',kind='task',depends=[b['id']])
  store.board_task_set(a['id'],status='cancelled'); store.board_tick()
  got=_t(b['id']); self.assertEqual(got['status'],'needs_you'); self.assertIn('"First step", which was cancelled',got['note']); self.assertIn('Back to To do',got['note'])
  self.assertEqual(_t(d['id'])['status'],'todo')   # it waits for one that is yours to decide
  store.board_task_set(b['id'],status='todo'); store.board_tick(); got=_t(b['id'])
  self.assertEqual((got['status'],got['depends']),('underway',[])); self.assertIn('without waiting for "First step" (cancelled)',' '.join(e['text'] for e in got['events']))
 def test_or_the_cancelled_one_starts_again(self):
  self.roster(review='off')
  a=store.board_task_add('First step','',kind='task'); b=store.board_task_add('Second','',kind='task',depends=[a['id']])
  store.board_task_set(a['id'],status='cancelled'); store.board_tick()
  store.board_task_set(a['id'],status='todo'); store.board_task_set(b['id'],status='todo'); store.board_tick()
  self.assertEqual((_t(a['id'])['status'],_t(b['id'])['status'],_t(b['id'])['depends']),('underway','todo',[a['id']]))
 def test_a_deleted_task_is_not_waited_for(self):
  self.roster(review='off')
  a=store.board_task_add('First step','',kind='task'); b=store.board_task_add('Second','',kind='task',depends=[a['id']])
  store.board_task_remove(a['id']); self.assertEqual(_t(b['id'])['depends'],[]); self.assertEqual(_t(b['id'])['pickup']['phase'],'waiting')
  store.board_tick(); self.assertEqual(_t(b['id'])['status'],'underway')
 def test_circles_are_broken_at_breakdown(self):
  deps=lambda *ts: [(t['depends'],t['loops']) for t in _board._tasks_from(json.dumps(dict(tasks=[dict(title='t',**t) for t in ts])))]
  self.assertEqual(deps(dict(depends=[2]),dict(depends=[1])),[([],[2]),([1],[])])   # what builds on an earlier task stays
  self.assertEqual(deps(dict(depends=[3]),dict(depends=[1]),dict(depends=[2])),[([],[3]),([1],[]),([2],[])])
  self.assertEqual(deps(dict(depends=[2]),{},dict(depends=[1,2])),[([2],[]),([],[]),([1,2],[])])   # no circle: nothing changes
  self.assertEqual(deps(dict(group='g'),dict(group='g',depends=[1,3]),dict(depends=[1])),[([],[]),([1],[3]),([1],[])])   # a group goes in one run
  self.roster(review='off'); p=store.board_task_add('Item','',kind='item'); store.board_tick()
  _answer(self.s,'{"tasks":[{"title":"One","depends":[2]},{"title":"Two","depends":[1]}]}'); store.board_tick()
  one,two=[_t(k['id']) for k in _t(p['id'])['tasks']]
  self.assertEqual((one['status'],two['status'],two['depends']),('underway','todo',[one['id']])); self.assertIn('Does not wait for "Two"',' '.join(e['text'] for e in one['events']))
 def test_an_older_circle_is_yours_to_open_and_no_new_one_is_made(self):
  self.roster(review='off')
  a=store.board_task_add('A','',kind='task',priority=1); b=store.board_task_add('B','',kind='task',depends=[a['id']])
  with self.assertRaisesRegex(ValueError,'round in a circle'): store.board_task_set(a['id'],depends=[b['id']])
  p=store.board_task_add('Item','',kind='item')
  with store.connect() as c: c.execute("UPDATE board_tasks SET product=?,status='needs_you' WHERE id=?",(p['id'],b['id']))
  with self.assertRaisesRegex(ValueError,'round in a circle'): store.board_task_set(a['id'],depends=[p['id']])   # its own task waits for a
  store.board_task_set(p['id'],status='cancelled'); store.board_task_set(b['id'],status='todo')
  with store.connect() as c: c.execute('UPDATE board_tasks SET depends=? WHERE id=?',(json.dumps([b['id']]),a['id']))   # as an older hub's breakdown made it
  store.board_tick(); self.assertEqual((_t(a['id'])['status'],_t(b['id'])['status']),('needs_you','todo'))
  self.assertIn('wait for each other',_t(a['id'])['note'])
  store.board_task_set(a['id'],status='todo'); store.board_tick()
  self.assertEqual((_t(a['id'])['status'],_t(a['id'])['depends'],_t(b['id'])['depends']),('underway',[],[a['id']]))
  _answer(self.w1,'done'); store.board_tick(); store.board_tick(); self.assertEqual(_t(b['id'])['status'],'underway')
 def test_a_group_member_that_waits_for_a_cancelled_task_does_not_hold_the_group(self):
  self.roster(review='off')
  x=store.board_task_add('Gone','',kind='task'); a,b=(store.board_task_add(n,'',kind='task') for n in ('Lead','Mate'))
  for t in (a,b): store.board_task_set(t['id'],group='g')
  store.board_task_set(b['id'],depends=[x['id']]); store.board_task_set(x['id'],status='cancelled'); store.board_tick(); store.board_tick()
  self.assertEqual((_t(a['id'])['status'],_t(b['id'])['status']),('underway','needs_you')); self.assertIn('"Gone"',_t(b['id'])['note'])

class _Killed(BaseException): pass
class BoardLeaderStoppedTests(_Base):
 """The hub stops while an api or local leader is thinking (leases off, the default)."""
 def killed(self):
  self.roster(review='off'); store.board_settings_set(controller=LOCAL); self.assertEqual(store.board_settings()['lease_minutes'],0)
  p=store.board_task_add('Item','',kind='item')
  with patch.object(_board,'_controller_ask',side_effect=_Killed()), self.assertRaises(_Killed): store.board_tick()
  self.assertEqual((_t(p['id'])['status'],_t(p['id'])['handoff']),('underway','api')); return p['id']
 def tick(self,now=None):
  with patch.object(_board,'_controller_ask',lambda *a,**k:'{"tasks":[{"title":"a"},{"title":"b"}]}'): return store.board_tick(now)
 def test_a_restarted_hub_asks_again_at_once(self):
  id=self.killed()
  with patch.object(_board,'STARTED',time.time()+1): self.tick()
  got=_t(id); self.assertEqual((got['status'],len(got['tasks'])),('underway',2)); self.assertIn('restarted',' '.join(e['text'] for e in got['events']))
 def test_else_after_twice_the_time_a_request_may_take(self):
  id=self.killed(); self.tick(); self.assertEqual(_t(id)['tasks'],[])
  now=time.time()+2*_board.API_TIMEOUT+5; _listen(self.w1); self.tick(now); self.assertEqual(len(_t(id)['tasks']),2)
 def test_work_left_long_ago_is_yours_to_ask_again(self):
  """An update finds what an older hub left weeks ago: asking a model for it again is paid work nobody may want any more."""
  id=self.killed()
  with store.connect() as c: c.execute('UPDATE board_tasks SET sent=sent-10*86400,updated=updated-10*86400 WHERE id=?',(id,))
  asked=[]
  with patch.object(_board,'STARTED',time.time()+1), patch.object(_board,'_controller_ask',lambda *a,**k: asked.append(1) or '{"tasks":[{"title":"a"},{"title":"b"}]}'):
   store.board_tick(); got=_t(id); self.assertEqual((got['status'],got['handoff'],asked),('needs_you','',[]))
   self.assertIn('was left when the hub restarted',got['note']); self.assertIn('Back to To do',got['note'])
   store.board_task_set(id,status='todo'); store.board_tick(); self.assertEqual((len(asked),len(_t(id)['tasks'])),(1,2))
 def test_a_review_left_long_ago_too(self):
  self.roster(review='leader'); t=store.board_task_add('Work','',kind='task'); store.board_tick(); _answer(self.w1,'done'); store.board_settings_set(controller=LOCAL)
  with patch.object(_board,'_controller_ask',side_effect=_Killed()), self.assertRaises(_Killed): store.board_tick()
  with store.connect() as c: c.execute('UPDATE board_tasks SET sent=sent-10*86400,updated=updated-10*86400 WHERE id=?',(t['id'],))
  with patch.object(_board,'STARTED',time.time()+1): store.board_tick()
  got=_t(t['id']); self.assertEqual((got['status'],got['result']),('needs_you','done')); self.assertIn('Review again',got['note'])
 def test_a_late_answer_of_the_stopped_run_is_dropped(self):
  self.roster(review='off'); store.board_settings_set(controller=LOCAL); p=store.board_task_add('Item','',kind='item')
  def ask(*a,**k):
   with store.connect() as c: c.execute("UPDATE board_tasks SET handoff='',status='todo',stage='' WHERE id=?",(p['id'],))   # another process recovered it
   return '{"tasks":[{"title":"a"},{"title":"b"}]}'
  with patch.object(_board,'_controller_ask',ask): store.board_tick()
  self.assertEqual((_t(p['id'])['status'],_t(p['id'])['tasks']),('todo',[]))

class BoardItemResumeTests(_Base):
 """An item that already has tasks is never broken down again because the board stumbled, or because you pressed Back to To do."""
 def item(self,review='leader',finish=2):
  """An item of two tasks, `finish` of them finished (and waiting for the item's review)."""
  self.roster(review=review); p=store.board_task_add('Item '+self.t,'',kind='item'); store.board_tick()
  _answer(self.s,'{"tasks":[{"title":"One"},{"title":"Two"}]}'); store.board_tick()
  for w in (self.w1,self.w2)[:finish]: _answer(w,'done by '+w)
  return p['id']
 def kids(self,id): return [_t(k['id']) for k in _t(id)['tasks']]
 def test_a_review_that_cannot_be_planned_keeps_the_finished_work(self):
  p=self.item()
  with patch.object(_board,'_item_review_prompt',side_effect=TypeError('odd')): quiet(store.board_tick)
  got=_t(p); self.assertEqual((got['status'],got['stage'],got['handoff']),('underway','',''))
  self.assertEqual([k['status'] for k in self.kids(p)],['needs_you']*2); self.assertIn('Review again',self.kids(p)[0]['note'])
  store.board_task_set(p,status='review'); store.board_tick(); store.board_tick(); _answer(self.s,'PASS'); store.board_tick()
  self.assertEqual((_t(p)['status'],[k['status'] for k in self.kids(p)]),('done',['done']*2))
 def test_even_when_putting_them_in_needs_you_fails_too(self):
  p=self.item()
  with patch.object(_board,'_item_review_prompt',side_effect=TypeError('odd')), patch.object(_board,'_batch_needs_you',side_effect=TypeError('odd too')): quiet(store.board_tick)
  self.assertEqual((_t(p)['status'],[k['status'] for k in self.kids(p)]),('underway',['needs_you']*2))
 def test_back_to_to_do_goes_on_with_an_item_in_needs_you(self):
  p=self.item()
  with store.connect() as c: c.execute("UPDATE board_tasks SET status='needs_you',note='x' WHERE id=?",(p,))
  store.board_task_set(p,status='todo'); got=_t(p); self.assertEqual((got['status'],got['note'],len(got['tasks'])),('underway','',2))
  store.board_tick(); self.assertIn('review',_task(self.s)[1].lower()); _answer(self.s,'PASS'); store.board_tick()
  self.assertEqual((_t(p)['status'],len(_t(p)['tasks'])),('done',2))
 def test_an_item_in_needs_you_whose_tasks_are_all_done_is_done(self):
  p=self.item(); kids=self.kids(p)
  with store.connect() as c: c.execute("UPDATE board_tasks SET status='needs_you' WHERE id=?",(p,))
  for k in kids: store.board_task_set(k['id'],status='done')
  store.board_task_set(p,status='todo'); self.assertEqual(_t(p)['status'],'done')
 def test_a_cancelled_item_goes_on_where_it_was(self):
  p=self.item(finish=1); store.board_tick(); one,two=self.kids(p); self.assertEqual((one['status'],two['status']),('review','underway')); hid=two['handoff']
  extra=store.board_task_add('Dropped before','',kind='task')
  with store.connect() as c: c.execute('UPDATE board_tasks SET product=? WHERE id=?',(p,extra['id']))
  store.board_task_set(extra['id'],status='cancelled'); store.board_task_set(p,status='cancelled'); store.board_task_set(p,status='todo')
  self.assertEqual(store.prompt_handoff_get('web',hid)['status'],'cancelled')   # the run that was out is withdrawn, so its work never runs twice
  got={k['title']:k['status'] for k in self.kids(p)}; self.assertEqual((_t(p)['status'],got),('underway',{'One':'review','Two':'todo','Dropped before':'cancelled'}))
  store.board_tick(); (key,)=[k for k in (self.w1,self.w2) if store.prompt_handoffs_poll(k)['waiting']]; _answer(key,'two'); store.board_tick(); store.board_tick(); _answer(self.s,'PASS'); store.board_tick(); self.assertEqual(_t(p)['status'],'done')
 def test_a_finished_item_with_nothing_left_is_broken_down_again_as_before(self):
  p=self.item(); store.board_tick(); _answer(self.s,'PASS'); store.board_tick(); self.assertEqual(_t(p)['status'],'done')
  store.board_task_set(p,status='todo'); self.assertEqual(_t(p)['status'],'todo'); store.board_tick(); self.assertIn('Answer with JSON only',_task(self.s)[1])
 def test_a_review_answer_that_cannot_be_used_does_not_replace_the_work(self):
  self.roster(review='strong'); t=store.board_task_add('Work','',kind='task'); store.board_tick(); _answer(self.w1,'My work'); store.board_tick(); _answer(self.s,'PASS, odd')
  with patch.object(_board,'_reviewed',side_effect=TypeError('odd')): quiet(store.board_tick)
  got=_t(t['id']); self.assertEqual((got['status'],got['result'],got['review']),('needs_you','My work','PASS, odd')); self.assertIn('Review again',got['note'])

class BoardHeldItemTests(_Base):
 def told(self):
  got=[]; p=patch.object(_board,'notify_event',lambda *a,**k: got.append(a)); p.start(); self.addCleanup(p.stop); return got
 def test_an_item_is_held_once_before_it_is_broken_down(self):
  self.roster(review='off'); told=self.told()
  a=store.board_task_add('First step','',kind='task'); p=store.board_task_add('Item','',kind='item',depends=[a['id']]); store.board_task_set(a['id'],status='cancelled'); store.board_tick()
  got=_t(p['id']); self.assertEqual((got['status'],got['tasks'],len(told)),('needs_you',[],1)); self.assertIn('"First step", which was cancelled',got['note'])
  store.board_task_set(p['id'],status='todo'); store.board_tick(); _answer(self.s,'{"tasks":[{"title":"One"},{"title":"Two"},{"title":"Three"}]}'); store.board_tick()
  self.assertEqual(([_t(k['id'])['depends'] for k in _t(p['id'])['tasks']],len(told)),([[]]*3,1))
 def test_tasks_of_one_item_that_wait_for_a_cancelled_one_give_one_alert(self):
  self.roster(review='off'); told=self.told()
  a=store.board_task_add('First step','',kind='task',priority=3); store.board_task_set(a['id'],paused=True); p=store.board_task_add('Item','',kind='item',depends=[a['id']]); store.board_tick()
  _answer(self.s,'{"tasks":[{"title":"One"},{"title":"Two"},{"title":"Three","depends":[1]}]}'); store.board_tick()
  store.board_task_set(a['id'],status='cancelled'); store.board_tick(); store.board_tick()
  kids=[_t(k['id']) for k in _t(p['id'])['tasks']]; self.assertEqual([k['status'] for k in kids],['needs_you']*3)
  self.assertTrue(all('"First step", which was cancelled' in k['note'] for k in kids)); self.assertEqual(len(told),1); self.assertIn('Item',told[0][2])
  for k in kids: store.board_task_set(k['id'],status='todo')
  store.board_tick(); self.assertEqual([_t(k['id'])['status'] for k in kids],['underway','underway','todo'])
 def test_tasks_of_a_group_may_depend_on_each_other(self):
  self.roster(review='off'); a,b,x=(store.board_task_add(n,'',kind='task') for n in 'ABX')
  for t in (a,b): store.board_task_set(t['id'],group='g')
  self.assertEqual(store.board_task_set(b['id'],depends=[a['id']])['depends'],[a['id']])   # as a leader's breakdown may
  with self.assertRaisesRegex(ValueError,'round in a circle'): store.board_task_set(a['id'],depends=[b['id']])
  store.board_task_set(x['id'],depends=[a['id']])
  with self.assertRaisesRegex(ValueError,'round in a circle'): store.board_task_set(b['id'],depends=[a['id'],x['id']])   # the group goes in one run, and x waits for it

class BoardUnrecordedSendTests(_Base):
 def test_a_send_that_cannot_be_written_down_is_taken_back(self):
  self.roster(review='off'); t=store.board_task_add('Work','',kind='task')
  for fault,want in ((TypeError('odd'),'needs_you'),(sqlite3.OperationalError('database is locked'),'todo')):
   with patch.object(_board.work_log,'wl_attempt',side_effect=fault):
    if want=='needs_you': quiet(store.board_tick)
    else:
     with self.assertRaises(sqlite3.OperationalError): store.board_tick()
   self.assertEqual(_t(t['id'])['status'],want)
   self.assertEqual([w for w in store.prompt_handoffs_poll(self.w1)['waiting']+store.prompt_handoffs_poll(self.w2)['waiting'] if w['from_device']=='web'],[])
   if want=='needs_you': store.board_task_set(t['id'],status='todo')
  with store.connect() as c: c.execute('DELETE FROM route_sending')   # its slot frees itself five minutes after a send that broke off
  store.board_tick(); self.assertEqual(_t(t['id'])['status'],'underway')
  self.assertEqual(sum(len(store.prompt_handoffs_poll(k)['waiting']) for k in (self.w1,self.w2)),1)

class BackgroundJobTests(unittest.TestCase):
 def setUp(self):
  self.n='Test job '+tag(); self.addCleanup(faults._LOOPS.pop,self.n,None)
  with store.connect() as c: c.execute("DELETE FROM meta WHERE key LIKE 'alert:job-failing:Test%'")
 def fail(self,now,why='secret odd'):
  try: raise TypeError(why)
  except TypeError as e: return quiet(faults.loop_failed,self.n,e,now)[1]
 def lines(self): return [x for x in store.alerts_tick() if self.n in x]
 def test_it_is_logged_once_shown_and_alerts_after_a_while_then_clears(self):
  now=time.time()-1000; logs=[self.fail(now+i*10) for i in range(5)]
  self.assertIn(f'{self.n}: TypeError: secret odd',logs[0]); self.assertEqual(logs[1:],['']*4)   # once per distinct error
  got=next(p for p in store.hub_status()['background'] if p['name']==self.n)
  self.assertEqual((got['times'],got['since'],got['alert']),(5,now,False)); self.assertTrue(any(self.n in w for w in store.hub_status()['warnings']))
  self.assertEqual(self.lines(),[])   # five in a row, but not for five minutes yet
  self.fail(now+400); got=self.lines(); self.assertEqual(len(got),1); self.assertIn('keeps failing (6 times in a row): TypeError',got[0])
  self.assertEqual(sum(self.n in w for w in store.hub_status()['warnings']),1)
  self.fail(now+410); self.assertEqual(self.lines(),[])   # told once
  faults.loop_ok(self.n); self.assertEqual(self.lines(),[f'Resolved: the hub\'s background job "{self.n}" is working again'])
  self.assertFalse(any(self.n in w for w in store.hub_status()['warnings']))
 def test_a_restart_is_not_a_repair(self):
  for i in range(6): self.fail(time.time()-1000+i*100)
  self.assertEqual(len(self.lines()),1)
  faults._LOOPS.pop(self.n); self.assertEqual(self.lines(),[])   # the hub started again and the job has not run yet
  with faults.loop_step(self.n): pass
  self.assertIn('working again',self.lines()[0])
 def test_one_failing_step_does_not_skip_the_others(self):
  from hubweb import maintenance
  ran=[]; stop=threading.Event(); names=('Backups','Off-disk copies','Backup restore test','Alerts'); self.addCleanup(lambda:[faults.loop_ok(n) for n in names])
  def bad(*a): raise RuntimeError('odd')
  class Stop:
   def __init__(s): s.n=0
   def wait(s,_): s.n+=1; return s.n>1
  with patch.object(maintenance.store,'backup_due',bad), patch.object(maintenance.store,'offsite_due',bad), patch.object(maintenance.store,'backup_test_tick',bad), \
       patch.object(maintenance.store,'retention_tick',lambda: ran.append('retention')), patch.object(maintenance.store,'alerts_tick',lambda: ran.append('alerts') or []):
   quiet(maintenance._maintenance,Stop())
  self.assertEqual(ran,['retention','alerts'])
  self.assertLessEqual({'Backups','Off-disk copies','Backup restore test'},{p['name'] for p in store.loop_problems()})
 def test_alerts_that_cannot_be_kept_are_told_straight_out_once(self):
  from hubweb import maintenance
  told=[]; self.addCleanup(faults._LOOPS.pop,'Alerts',None); faults._LOOPS.pop('Alerts',None)
  def look(broken):
   with patch.object(maintenance.store,'alerts_tick',side_effect=sqlite3.OperationalError('disk I/O error')) if broken else patch.object(maintenance.store,'alerts_tick',lambda: []), \
        patch.object(maintenance,'_alert_send',told.append), patch.object(maintenance.store,'alert_hub',lambda x: None), faults.loop_step('Alerts'): maintenance._alerts()
  for i in range(8):
   quiet(look,True)
   faults._LOOPS['Alerts']['since']-=100
  self.assertEqual(len(told),1); self.assertIn('"Alerts" keeps failing',told[0])
  look(False); self.assertEqual(len(told),2); self.assertIn('working again',told[1])
 def test_every_sweep_of_the_board_thread_exists(self):
  from hubweb import maintenance
  self.assertEqual([n for n,_ in maintenance.SWEEPS if not callable(getattr(store,n,None))],[]); self.assertEqual(len({x for _,x in maintenance.SWEEPS}),18)

class PartialBackupTests(unittest.TestCase):
 def setUp(self):
  self.dir=Path(tempfile.mkdtemp()); old=store.BACKUP_DIR; store.BACKUP_DIR=self.dir; self.addCleanup(setattr,store,'BACKUP_DIR',old)
  import shutil; self.addCleanup(shutil.rmtree,self.dir,True)
 def names(self): return sorted(f.name for f in self.dir.iterdir())
 @unittest.skipUnless(partials.fcntl,'needs flock')
 def test_a_killed_backup_is_removed_and_one_being_written_is_not(self):
  code='import sys,time\nfrom pathlib import Path\nfrom hubstore.partials import partial_file\nwith partial_file(Path(sys.argv[1])) as f:\n f.write_bytes(b"x"*1000); f.with_name(f.name+"-journal").write_bytes(b"j"); print("on",flush=True); time.sleep(60)'
  p=subprocess.Popen([sys.executable,'-c',code,str(self.dir)],stdout=subprocess.PIPE,cwd=ROOT); self.addCleanup(p.stdout.close); self.addCleanup(p.wait); self.addCleanup(p.kill)
  self.assertEqual(p.stdout.readline().strip(),b'on'); there=self.names(); self.assertEqual(len(there),2)
  self.assertEqual(partials.partials_sweep(self.dir,time.time()+9*partials.PARTIAL_IDLE),0); self.assertEqual(self.names(),there)   # another process writes it, however long it takes
  p.kill(); p.wait(); made=store.backup_now()['name']; self.assertEqual(self.names(),[made])   # and no journal, nothing half-written
 def test_what_an_older_hub_left_goes_by_its_age(self):
  old,new,other=(self.dir/n for n in ('.partial-0a1b2c3d','.partial-0a1b2c3e.aihb','.partial-mine.sqlite3'))
  for f in (old,new,other): f.write_bytes(b'x')
  os.utime(old,(1,1)); os.utime(other,(1,1)); quiet(partials.partials_tidy)
  self.assertEqual(self.names(),sorted([new.name,other.name]))   # one still written to an hour ago, and a file that is not the hub's, stay
 def test_a_disk_without_locks_still_gets_its_backup(self):
  fake=unittest.mock.Mock(LOCK_EX=2,LOCK_NB=4); fake.flock.side_effect=OSError(95,'not supported')
  with patch.object(partials,'fcntl',fake):
   with partials.partial_file(self.dir) as f:
    f.write_bytes(b'x'); self.assertRegex(f.name,r'^\.partial-t[0-9a-f]{16}$'); self.assertEqual(partials.partials_sweep(self.dir,time.time()+9e9),0)
  self.assertEqual(self.names(),[])
 def test_the_outbox_and_the_work_folders_are_tidied_too(self):
  offsite_targets.OUTBOX.mkdir(parents=True,exist_ok=True); left=offsite_targets.OUTBOX/'.partial-0a1b2c3d'; offsite.WORK.mkdir(exist_ok=True); work=offsite.WORK/'hub-20260101-010101.sqlite3.aihb'
  for f in (left,work): f.write_bytes(b'x'); os.utime(f,(1,1))
  got,log=quiet(partials.partials_tidy)
  self.assertFalse(left.exists() or work.exists()); self.assertEqual(got,2); self.assertIn('2 half-written backup files',log)

class NetworkShareTests(unittest.TestCase):
 """On an SMB share a lock on a file is one on every byte of it: nothing else, not even the same process, writes the file while it is held."""
 def setUp(self):
  import shutil
  self.dir=Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree,self.dir,True); old=store.BACKUP_DIR; store.BACKUP_DIR=self.dir/'b'; self.addCleanup(setattr,store,'BACKUP_DIR',old)
 @unittest.skipUnless(partials.fcntl,'needs flock')
 def test_a_copy_to_a_folder_is_written_without_a_lock(self):
  disk=self.dir/'disk'; disk.mkdir(); src=self.dir/'src'; src.write_bytes(b'copy'*1000); real=offsite_targets.shutil.copyfile; seen=[]
  def copyfile(a,b):
   with open(b,'ab') as f:   # as the share would refuse it
    try: partials.fcntl.flock(f,partials.fcntl.LOCK_EX|partials.fcntl.LOCK_NB)
    except OSError: raise PermissionError(13,'Permission denied')
   seen.append(Path(b).name); self.assertEqual(partials.partials_sweep(disk,time.time()+9*partials.PARTIAL_IDLE),0); return real(a,b)
  t=dict(id='t'+tag(),kind='folder',path=str(disk)); p=patch.object(offsite_targets,'COPY_DIRS',(disk,)); p.start(); self.addCleanup(p.stop); self.addCleanup(self.forget,t['id'])
  with patch.object(offsite_targets.shutil,'copyfile',copyfile): offsite_targets.deliver(t,dict(path=src,name='hub-20260101-010101.sqlite3.aihb',bytes=4000,sha256='s',plain='p',made=time.time()),3)
  self.assertEqual([f.name for f in disk.iterdir()],['hub-20260101-010101.sqlite3.aihb']); self.assertRegex(seen[0],r'^\.partial-t[0-9a-f]{16}$')
 def forget(self,id):
  with store.connect() as c: c.execute('DELETE FROM offsite_copies WHERE target=?',(id,))
 def test_a_share_with_its_own_clock_does_not_make_a_new_file_old(self):
  now=time.time(); mk=lambda at: self.dir/f'.partial-t{int(at):08x}{"0a1b2c3d"}'
  new,old,busy=mk(now-60),mk(now-9*partials.PARTIAL_IDLE),mk(now-8*partials.PARTIAL_IDLE)
  for f in (new,old,busy): f.write_bytes(b'x')
  for f in (new,old): os.utime(f,(1,1))
  self.assertEqual(partials.partials_sweep(self.dir,now),1); self.assertEqual((new.exists(),old.exists(),busy.exists()),(True,False,True))   # just begun; left over; begun long ago, still written to
 @unittest.skipUnless(partials.fcntl,'needs flock')
 def test_a_backup_folder_whose_locks_stop_the_writer_does_without_them(self):
  real=partials.fcntl; names=[]; keep=partials.os.fsync
  for how in ('lock','write'):
   fake=unittest.mock.Mock(wraps=real,LOCK_EX=real.LOCK_EX,LOCK_NB=real.LOCK_NB,LOCK_UN=real.LOCK_UN)
   if how=='lock': fake.lockf.side_effect=OSError(11,'Resource temporarily unavailable')
   with patch.object(partials,'fcntl',fake), patch.object(partials.os,'fsync',side_effect=PermissionError(13,'Permission denied')) if how=='write' else contextlib.nullcontext():
    with partials.partial_file(self.dir) as f: names.append(f.name); self.assertEqual(self.left(),[])
    self.assertEqual(self.left(),[])
  for n in names: self.assertRegex(n,r'^\.partial-t[0-9a-f]{16}$')
  with partials.partial_file(self.dir) as f: self.assertRegex(f.name,r'^\.partial-w'); self.assertEqual(f.stat().st_size,0)   # an ordinary disk keeps its lock
 def left(self): return [f.name for f in self.dir.iterdir()]
 def test_the_start_never_waits_for_a_share(self):
  real=offsite._offsite_settings; looked=[]; sweep=partials.partials_sweep
  with patch.object(offsite,'_offsite_settings',lambda c: dict(real(c),targets=[dict(id='t000001',kind='folder',path='/mnt/hung')])), \
       patch.object(partials,'partials_sweep',lambda f,*a: looked.append(str(f)) or sweep(f,*a)): quiet(partials.partials_tidy)
  self.assertNotIn('/mnt/hung',looked)

class DatabaseFaultTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  import server
  from starlette.testclient import TestClient
  cls.server=server; cls.http=TestClient(server.app,base_url='http://localhost:8790'); cls.key=store.tokens_create('fault '+tag())['token']
 def tearDown(self): faults._FULL_AT[0]=0.0
 def rpc(self,op,**a): return self.http.post('/api/rpc',json=dict(op=op,args=a),headers={'Authorization':'Bearer '+self.key})
 def raised(self,text,op='list_projects'):
  def boom(**k): raise sqlite3.OperationalError(text)
  table=self.server.OPS if op in self.server.OPS else self.server.DEVICE
  with patch.dict(table,{op:boom}): return quiet(self.rpc,op)
 def test_busy_full_and_broken_are_told_apart(self):
  kind=lambda t: faults.db_fault(sqlite3.OperationalError(t))
  self.assertEqual([kind(t) for t in ('database is locked','The database cannot be reached: refused','sorry, too many clients already','database or disk is full',
   'could not extend file "base/1": No space left on device','disk I/O error','no such column: x')],['busy','busy','busy','full','full','disk',''])
  self.assertEqual(faults.db_fault(TypeError('database is locked')),'')
  r,log=self.raised('database is locked'); self.assertEqual((r.status_code,r.headers['retry-after'],r.json()['error'],log),(503,'2','Database busy; retry shortly',''))
  r,log=self.raised('no such column: x'); self.assertEqual(r.status_code,500); self.assertNotIn('no such column',r.text); self.assertIn('no such column: x',log); self.assertIn('list_projects',log)
  self.assertFalse(any(a['id']=='disk-full' for a in store.alerts()))
  r,log=self.raised('database or disk is full'); self.assertEqual(r.status_code,507); self.assertIn('disk is full',r.json()['error'])
  self.assertTrue(any(a['id']=='disk-full' for a in store.alerts()))
 def test_the_portal_does_not_take_these_words_for_a_lost_answer(self):   # projects.js projectLost
  import re
  for words in (faults.FULL_WORDS,faults.FAULT_WORDS): self.assertIsNone(re.search('fetch|network|timed? ?out|connection|abort|failed to load|502|503|504|gateway',words,re.I))
 def test_a_running_agent_is_not_stopped_by_a_full_disk(self):
  """A client before this hub gives up a claim whose renewal is refused with a code it does not try again, and drops the agent's work."""
  from pathlib import Path as P
  self.assertIn('TRANSIENT_CODES=(408,429,502,503,504',(ROOT/'client'/'aihub.py').read_text(encoding='utf-8'))
  for op in ('prompt_handoff_report','prompt_handoff_reply','tasks_report','propose_change','patch_files','plan_signin_return'): self.assertEqual(self.raised('database or disk is full',op)[0].status_code,503)
 @unittest.skipIf(_dbm.PG,'SQLite only')
 def test_a_disk_that_is_really_full(self):
  p=store.create_project('Full '+tag())['id']; real=sqlite3.connect; _dbm.close_cached(); c=real(_dbm.DB,timeout=30); c.execute('VACUUM'); c.close()   # room that earlier tests freed would take the file
  class Full(_dbm.Connection):
   def __init__(s,*a,**k): super().__init__(*a,**k); s.execute(f"PRAGMA max_page_count={s.execute('PRAGMA page_count').fetchone()[0]}")
  own=_dbm.Connection
  def conn(*a,**k): return real(*a,**dict(k,factory=Full if k.get('factory') is own else k.get('factory',sqlite3.Connection)))
  _dbm.close_cached()
  try:
   with patch.object(_dbm.sqlite3,'connect',conn): (r,_)=quiet(self.rpc,'checkpoint',project_id=p,base_revision=0,summary='s',files={'a.bin':enc(os.urandom(3_000_000))})
  finally: _dbm.close_cached()
  self.assertEqual(r.status_code,507,r.text); self.assertEqual(store.get_project(p)['revision'],0)
  self.assertEqual(self.rpc('checkpoint',project_id=p,base_revision=0,summary='s',files={'a.txt':enc('a')}).status_code,200)
 def test_savepoints_on_postgresql_run_on_their_own(self):
  """pgdb runs a statement inside its own savepoint; the board's must not be made inside it, or it ends with it (no server needed here)."""
  from hubstore import pgdb, pgsql
  ran=[]
  class Fake(pgdb.Connection):
   def __init__(s): s._tx=True; s._gated=True; s._ddl=False
   def _simple(s,sql): ran.append(sql)
   def _steps(s,*a,**k): raise AssertionError('wrapped')
   def __del__(s): pass
  c=Fake(); cur=type('Cur',(),{})()
  for sql in ('SAVEPOINT board_one','ROLLBACK TO board_one','RELEASE board_one'): c._execute(cur,sql,(),type('P',(),dict(plan=pgsql.translate(sql),names=False,count=0))())
  self.assertEqual(ran,['SAVEPOINT "board_one"','ROLLBACK TO SAVEPOINT "board_one"','RELEASE SAVEPOINT "board_one"'])

class PartClashTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Part clash '+self.t)['id']; self.a,self.b=(store.tokens_create(n+self.t)['id'] for n in 'ab')
  save(self.p,{'x.py':'1\n2\n3\n','y.py':'1\n2\n3\n','notes.md':'n\n'})
  store.checkpoint(self.p,1,'b',files={'x.py':enc('1\nB\n3\n'),'y.py':enc('1\nB\n3\n')},auth=self.b)
  self.addCleanup(self.drop); self.cid=self.clash()
 def drop(self):
  with store.connect() as c: c.execute("UPDATE clashes SET state='dropped' WHERE project=?",(self.p,))
 def clash(self):
  with self.assertRaises(ValueError) as e: store.checkpoint(self.p,1,'a day of work',files={'x.py':enc('1\nA\n3\n'),'y.py':enc('1\nA2\n3\n'),'new.py':enc('new\n'),'notes.md':enc('n\nA\n')},auth=self.a,merge=True)
  return e.exception.details['clash']
 def again(self,**files): return store.checkpoint(self.p,store.get_project(self.p,history=False)['revision'],'again',files={k.replace('_','.'):enc(v) for k,v in files.items()},auth=self.a)
 def mine(self): return next(c for c in store.clashes_mine(self.p,auth=self.a)['clashes'] if c['id']==self.cid)
 def test_a_note_saved_does_not_lose_the_days_work(self):
  store.clash_pick(self.cid,'y.py','project'); store.clash_pick(self.cid,'x.py','incoming')
  self.again(notes_md='n\nstatus: waiting\n')
  self.assertEqual((self.mine()['state'],self.mine()['files']),('open',3))
  v=store.clash_get(self.cid); self.assertEqual([(f['path'],f['status']) for f in v['files']],[('new.py','clean'),('x.py','clash'),('y.py','clash')]); self.assertTrue(v['ready'])   # the picks stay
  self.assertEqual(next(i for i in store.approvals_inbox()['waiting'] if i['id']==self.cid)['files'],3)
  self.again(y_py='1\nredone\n3\n'); self.assertEqual(self.mine()['files'],2); store.approval_approve(self.cid)
  self.assertEqual([text(self.p,n) for n in ('new.py','x.py','y.py','notes.md')],['new\n','1\nA\n3\n','1\nredone\n3\n','n\nstatus: waiting\n'])
 def test_none_left_is_replaced_and_a_part_one_can_be_withdrawn(self):
  self.again(x_py='1\nz\n3\n',y_py='1\nz\n3\n'); self.assertEqual(self.mine()['state'],'open')
  self.assertEqual(store.clash_withdraw(self.cid,auth=self.a)['state'],'withdrawn')
  self.cid=self.clash(); self.again(x_py='q\n',y_py='q\n',new_py='q\n',notes_md='q\n'); self.assertEqual((self.mine()['state'],self.mine()['error'][:8]),('replaced','Its key '))
  with store.connect() as c: self.assertEqual(c.execute('SELECT count(*) FROM clash_files WHERE clash=?',(self.cid[6:],)).fetchone()[0],0)
 def test_the_whole_save_sent_again_is_kept_whole(self):
  self.again(notes_md='n\nstatus\n'); second=self.clash(); self.assertNotEqual(second,self.cid); self.assertEqual(len(store.clash_get(second)['files']),4)
  self.assertEqual(self.clash(),second)

class RecipeTickTests(unittest.TestCase):
 def test_only_one_tick_runs_at_a_time(self):
  inside=[0,0]; lock=threading.Lock()
  def tick():
   with lock: inside[0]+=1; inside[1]=max(inside)
   time.sleep(0.02)
   with lock: inside[0]-=1
  with patch.object(recipe_flows,'_rf_tick',tick):
   ts=[threading.Thread(target=store.rf_tick) for _ in range(4)]; [t.start() for t in ts]; [t.join() for t in ts]
  self.assertEqual(inside,[0,1])
