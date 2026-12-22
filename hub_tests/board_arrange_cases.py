"""The Board by hand (hub 1.239.0): changing a task where you see it, your own order for To do, more bulk actions, a filter with named views, and
board tasks in the hub's search (hubstore/board.py, hubstore/board_places.py, hubstore/search_all.py; static/js/board-edit.js, board-arrange.js,
board-filter.js and board-views.js)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import random, secrets, shutil, subprocess
from hub_tests.admins_cases import AdminBase
from hub_tests.board_cases import _Base,_t
from hubstore import board as _board
from hubstore import board_places as bp
from hubstore import fair_queue as fq
from hubweb import operations
__all__=['BoardEditTests','BoardPlaceTests','BoardHandOutTests','BoardOwnersTests','BoardFindTests','BoardArrangePortalTests']


class _More(_Base):
 def setUp(self):
  super().setUp()
  with store.connect() as c: c.execute('DELETE FROM fq_settings')
 def add(self,title,**kw):
  age=kw.pop('age',0); tid=store.board_task_add(title,kind='task',**kw)['id']
  if age:
   with store.connect() as c: c.execute('UPDATE board_tasks SET created=created-? WHERE id=?',(age,tid))
  return tid
 def split(self,n=3):
  """An item broken into n tasks, each waiting for nothing: (item, tasks)."""
  item=store.board_task_add('Big item')['id']; tasks=[dict(title=f'Part {i}',detail='d',size='small',priority=2,depends=[]) for i in range(n)]
  with store.connect() as c: c.execute('BEGIN IMMEDIATE'); _board._broken_down(c,_board._row(c,item),json.dumps(dict(tasks=tasks)),time.time())
  with store.connect() as c: return item,[r[0] for r in c.execute('SELECT id FROM board_tasks WHERE product=? ORDER BY created,id',(item,))]


class BoardEditTests(_More):
 def test_each_edit_is_a_line_in_the_history(self):
  a=self.add('Fix login'); b=self.add('Before it')
  store.board_task_set(a,title='Fix the login',priority=1,depends=[b]); got=_t(a)
  self.assertEqual((got['title'],got['priority'],got['depends']),('Fix the login',1,[b]))
  self.assertEqual(got['events'][0]['text'],'Changed by you: title, what it waits for, priority (Normal to First)')
  n=len(got['events']); store.board_task_set(a,title='Fix the login',priority=1); self.assertEqual(len(_t(a)['events']),n)   # the same again: no line
 def test_a_save_from_an_older_copy_is_refused_and_changes_nothing(self):
  a=self.add('One',detail='first words'); was=dict(title='One',detail='first words',size='small',priority=2,depends=[])
  store.board_task_set(a,detail='someone else wrote this')
  with self.assertRaisesRegex(ValueError,r'changed since you opened it \(detail\), so nothing was saved'): store.board_task_set(a,title='Two',detail='mine',was=was)
  self.assertEqual((_t(a)['title'],_t(a)['detail']),('One','someone else wrote this'))
  store.board_task_set(a,title='Two',was=dict(title='One')); self.assertEqual(_t(a)['title'],'Two')   # only the fields it changes matter
  for bad in (dict(note='x'),[],'x'):
   with self.assertRaisesRegex(ValueError,'was holds'): store.board_task_set(a,title='x',was=bad)
 def test_a_removed_prerequisite_is_no_change_since_it_was_opened(self):
  b=self.add('Gone soon'); a=self.add('Waits',depends=[b]); store.board_task_set(b,status='cancelled')
  with store.connect() as c: c.execute('DELETE FROM board_tasks WHERE id=?',(b,))
  self.assertEqual(_t(a)['depends'],[]); store.board_task_set(a,title='Still fine',was=dict(depends=[])); self.assertEqual(_t(a)['title'],'Still fine')
 def test_an_item_s_priority_can_reach_its_waiting_tasks(self):
  item,(x,y,z)=self.split()
  with store.connect() as c: c.execute("UPDATE board_tasks SET status='underway',handoff='h' WHERE id=?",(y,))
  store.board_task_set(item,priority=1); self.assertEqual([_t(k)['priority'] for k in (x,y,z)],[2,2,2])   # as before
  got=store.board_task_set(item,priority=3,with_tasks=True); self.assertEqual(got['also'],2)
  self.assertEqual([_t(k)['priority'] for k in (x,y,z)],[3,2,3]); self.assertIn('priority (Normal to Later)',_t(x)['events'][0]['text'])
  with self.assertRaisesRegex(ValueError,"an item's priority"): store.board_task_set(x,priority=1,with_tasks=True)
 def test_an_edit_while_its_work_is_out_says_so_and_leaves_the_run_alone(self):
  self.roster(); a=self.add('Run me'); store.board_tick(); h=_t(a)['handoff']; self.assertTrue(h)
  store.board_task_set(a,detail='new words'); got=_t(a)
  self.assertEqual((got['status'],got['handoff'],got['detail']),('underway',h,'new words')); self.assertIn('keeps what it was given',got['events'][0]['text'])


class BoardPlaceTests(_More):
 def order(self): return store.board_list()['queue']['order']
 def group(self,groups):
  """An item broken into one task for each entry, in the task group it names ('' for none): the tasks."""
  item=store.board_task_add('Big item')['id']; tasks=[dict(title=f'T{i+1}',detail='d',size='small',priority=2,depends=[],**({'group':g} if g else {})) for i,g in enumerate(groups)]
  with store.connect() as c: c.execute('BEGIN IMMEDIATE'); _board._broken_down(c,_board._row(c,item),json.dumps(dict(tasks=tasks)),time.time())
  with store.connect() as c: return [r[0] for r in c.execute('SELECT id FROM board_tasks WHERE product=? ORDER BY created,id',(item,))]
 def test_no_change_of_one_task_moves_the_others_among_themselves(self):
  rnd=random.Random(3)
  for rep in range(25):
   ids=[self.add(f'{rep}-{i}',priority=rnd.randint(1,3),age=rnd.randint(1,5000)) for i in range(7)]
   for step in range(10):
    if rnd.random()<.4: self.add(f'{rep}-n{step}',priority=rnd.randint(1,3),age=rnd.randint(1,5000))
    was=self.order(); x=rnd.choice(was); y=rnd.choice([z for z in was if z!=x]); how=rnd.choice(('before','after','first','last','priority','done','out','reset'))
    if how=='priority': store.board_task_set(x,priority=rnd.randint(1,3))
    elif how=='done': store.board_task_set(x,status='done')
    elif how=='out':
     with store.connect() as c: _board._set(c,x,time.time(),status='underway',handoff='h')
    elif how=='reset': store.board_task_place([x],reset=True)
    else: got=store.board_task_place([x],**({how:y} if how in ('before','after') else {how:True}))
    self.assertEqual([z for z in was if z!=x],[z for z in self.order() if z!=x],how)
    if how in ('before','after','first','last') and rnd.random()<.4: self.assertEqual(store.board_task_place(undo=got['undo'])['order'],was)
   with store.connect() as c: c.execute("UPDATE board_tasks SET status='cancelled',handoff=''"); c.execute('DELETE FROM board_places')
 def test_cancelling_an_item_moves_none_of_the_others(self):
  a=self.add('A',age=90); item,kids=self.split(); b=self.add('B'); store.board_task_place([b],after=kids[-1]); new=self.add('Urgent',priority=1)
  self.assertEqual(self.order(),[new,a,*kids,b]); store.board_task_set(item,status='cancelled'); self.assertEqual(self.order(),[new,a,b])
 def test_last_of_all_stays_last(self):
  a,b,x=(self.add(t,age=100-i) for i,t in enumerate('ABX')); store.board_task_place([a],last=True); self.assertIn('last of all',_t(a)['events'][0]['text'])
  for k in (b,x): store.board_task_set(k,status='done')
  new,later=self.add('New',priority=1),self.add('Later',priority=3); q=store.board_list()['queue']; self.assertEqual(q['order'],[new,later,a]); self.assertTrue(q['placed'][a]['last'])
  store.board_task_place([later],last=True); self.assertEqual(self.order(),[new,a,later]); store.board_task_place([new],after=later); self.assertEqual(self.order(),[a,later,new])
 def test_a_group_stands_where_its_first_task_stands(self):
  a,b,c_,d,e=k=self.group(['g','','g','','']); q=store.board_list()['queue']; self.assertEqual((q['order'],q['goes_with']),([a,c_,b,d,e],{c_:a}))
  self.assertEqual(store.board_task_place([d],after=c_)['order'],[a,c_,d,b,e])   # after the group: before what came after it
  store.board_task_place(reset=True); store.board_task_place([d],before=c_); self.assertEqual(self.order(),[d,a,c_,b,e]); store.board_task_place(reset=True)
  store.board_task_set(c_,priority=1); self.assertEqual(self.order(),[a,c_,b,d,e])   # the priority of one that goes along moves nothing
  store.board_task_place([c_],after=b); self.assertEqual(self.order(),[b,a,c_,d,e])
  with self.assertRaisesRegex(ValueError,'where it is already'): store.board_task_place([a],after=c_)
  with store.connect() as c: c.execute("UPDATE board_tasks SET stage='fix' WHERE id=?",(c_,))   # sent back on its own: it goes on its own
  self.assertEqual(store.board_list()['queue']['goes_with'],{})
 def test_next_and_what_goes_out_agree_when_a_group_is_held(self):
  self.roster(); store.board_settings_set(parallel=1); a,b,c_=self.group(['g','g','']); store.board_task_set(b,paused=True)
  self.assertEqual(store.board_list()['queue']['next'],c_); store.board_tick(); self.assertEqual([_t(x)['status'] for x in (a,b,c_)],['todo','todo','underway'])
  store.board_task_set(b,paused=False); self.assertEqual(store.board_list()['queue']['next'],a)
  with unittest.mock.patch.object(_board,'folders_wait',lambda c,t: t['id']==b): self.assertEqual(store.board_list()['queue']['next'],'')
 def test_undo_leaves_a_place_another_gave_since(self):
  a,b,c_,d=(self.add(x,age=100-i) for i,x in enumerate('ABCD')); one=store.board_task_place([d],first=True); store.board_task_place([d],after=b)
  with self.assertRaisesRegex(ValueError,'"D" was changed again since'): store.board_task_place(undo=one['undo'])
  self.assertEqual(self.order(),[a,b,d,c_]); gone=store.board_task_place(reset=True); store.board_task_place([d],last=True)
  with self.assertRaisesRegex(ValueError,'changed again since'): store.board_task_place(undo=gone['undo'])
  two=store.board_task_place([a],last=True); store.board_task_place([b],after=a); self.assertEqual(self.order(),[c_,d,a,b]); self.assertEqual(store.board_task_place(undo=two['undo'])['order'],[a,c_,d,b])   # B keeps its place
 def test_with_nothing_placed_the_board_hands_out_exactly_as_before(self):
  """The order and the whole plan (who gets what, in which order, and why the rest waits) are those of the hooks without board_places."""
  self.roster(); rnd=random.Random(7); ps=[store.create_project(f'P{i} {self.t}')['id'] for i in range(3)]+['']; ids=[]
  before=[h for h in _board.ORDER_HOOKS if h is not bp.places_order]; self.assertEqual(len(before),len(_board.ORDER_HOOKS)-1)
  for i in range(40):
   t=self.add(f'T{i}',project_id=rnd.choice(ps),priority=rnd.randint(1,3),size=rnd.choice(('small','small','big')),age=rnd.choice((0,60,3600,30*3600)),depends=rnd.sample(ids,1) if ids and rnd.random()<.2 else None)
   ids.append(t)
   if rnd.random()<.2:
    with store.connect() as c: c.execute("UPDATE board_tasks SET created_by='readme-refresh' WHERE id=?",(t,))
   if rnd.random()<.15: store.board_task_set(t,paused=True)
  def plan(hooks,now):
   with unittest.mock.patch.object(_board,'ORDER_HOOKS',hooks),store.connect() as c:
    c.execute('BEGIN IMMEDIATE'); _board.BOARD_WAKE.clear(); fq._PASS.update(now=None,maint=0); out=_board._plan(c,_board._settings(c),now); order=[r['id'] for r in fq._waiting(c,now)]; c.execute('ROLLBACK'); return out,order
  for on in (True,False):
   store.queue_settings_set(on=on)
   for par in (1,3,10):
    store.board_settings_set(parallel=par); now=time.time(); old,new=plan(before,now),plan(list(_board.ORDER_HOOKS),now)
    self.assertTrue(old[0][0]); self.assertEqual(old,new)
  rows=[dict(id='x')]
  with store.connect() as c: self.assertIs(bp.places_order(c,rows,time.time()),rows)   # the very same list
  # and once every place is taken back, it is the same again
  now=time.time(); old=plan(before,now); free=[x for x in self.order()][:2]; store.board_task_place(free[::-1],last=True); self.assertNotEqual(plan(list(_board.ORDER_HOOKS),now)[1],old[1])
  store.board_task_place(reset=True); got=plan(list(_board.ORDER_HOOKS),now); self.assertEqual(got[1],old[1]); self.assertEqual(got[0][0],old[0][0])
 def test_a_place_holds_before_aging_and_priority_and_goes_out_first(self):
  self.roster(); store.board_settings_set(parallel=1)
  old=self.add('Old',priority=3,age=2*86400); now_=self.add('Urgent',priority=1); mine=self.add('Mine',priority=3)
  self.assertEqual(self.order(),[old,now_,mine])
  got=store.board_task_place([mine],first=True); self.assertEqual((got['order'],got['next']),([mine,old,now_],mine)); self.assertEqual(list(got['placed']),[mine])
  self.assertEqual(_t(mine)['events'][0]['text'],'Placed by you: first in line')
  store.board_tick(); self.assertEqual([_t(x)['status'] for x in (mine,old,now_)],['underway','todo','todo'])
  self.assertTrue([x for x in store.queue_view()['waiting']]); self.assertEqual(store.queue_explain(old)['position'],1)
 def test_a_place_is_behind_a_task_and_moves_up_as_those_go(self):
  a,b,c_,d=(self.add(x,age=100-i) for i,x in enumerate('ABCD'))
  got=store.board_task_place([d],after=a); self.assertEqual(got['order'],[a,d,b,c_]); self.assertEqual(_t(d)['events'][0]['text'],'Placed by you: behind "A"')
  new=self.add('New urgent',priority=1); self.assertEqual(self.order(),[new,a,d,b,c_])   # what comes later is ordered by the hub, and d stays behind A
  store.board_task_set(a,status='cancelled'); self.assertEqual(self.order(),[new,d,b,c_])   # the one it stood behind is gone: it stays where it is, behind the urgent one
  store.board_task_place([d],first=True); store.board_task_place([b],before=d); self.assertEqual(self.order(),[b,d,new,c_])
  store.board_task_place([d],last=True); self.assertEqual(self.order(),[b,new,c_,d])
  store.board_task_place([c_],after=b); store.board_task_place([d],after=c_); one=store.board_task_place([c_],last=True); self.assertEqual(one['order'],[b,d,new,c_])   # d stays
  self.assertEqual(store.board_task_place(undo=one['undo'])['order'],[b,c_,d,new])
  e=self.add('E',age=200); store.board_task_place([d],after=e); self.assertEqual(self.order(),[b,c_,new,e,d]); store.board_task_set(e,priority=3); self.assertEqual(self.order(),[b,c_,new,d,e])
 def test_undo_and_reset_put_it_back(self):
  a,b,c_=(self.add(x,age=100-i) for i,x in enumerate('ABC'))
  one=store.board_task_place([c_],first=True); two=store.board_task_place([b],first=True); self.assertEqual(two['order'],[b,c_,a])
  got=store.board_task_place(undo=two['undo']); self.assertEqual((got['order'],list(got['placed'])),([c_,a,b],[c_]))
  store.board_task_place(undo=one['undo']); self.assertEqual(self.order(),[a,b,c_]); self.assertEqual(store.board_list()['queue']['placed'],{})
  store.board_task_place([c_,b],first=True); self.assertEqual(self.order(),[c_,b,a]); store.board_task_place([c_],reset=True); self.assertEqual(self.order(),[b,a,c_])   # b does not follow c
  got=store.board_task_place(reset=True); self.assertEqual(got['order'],[a,b,c_]); self.assertIn("the hub's own order",_t(b)['events'][0]['text'])
  good=dict(seq=1,behind=[],at=1,by='')
  for bad in ({},[],{'was':{},'now':{}},{a:good},*({'was':{a:dict(good,**x)},'now':{a:''}} for x in (dict(seq='1'),dict(seq=2**63),dict(seq=-1),dict(seq=True),dict(behind='no'),dict(at=float('nan')),dict(by=None))),{'was':{a:good},'now':{}}):
   with self.assertRaisesRegex(ValueError,'undo is'): store.board_task_place(undo=bad)
 def test_what_cannot_be_placed_says_why(self):
  self.roster(); a,b=self.add('A'),self.add('B'); store.board_settings_set(parallel=1); store.board_tick(); out=a if _t(a)['status']=='underway' else b; other=b if out==a else a
  with self.assertRaisesRegex(ValueError,'does not wait in line'): store.board_task_place([out],first=True)
  with self.assertRaisesRegex(ValueError,'gone out meanwhile'): store.board_task_place([other],after=out)
  with self.assertRaisesRegex(ValueError,'Say where'): store.board_task_place([other])
  with self.assertRaisesRegex(ValueError,'Say where'): store.board_task_place([other],first=True,last=True)
  with self.assertRaisesRegex(ValueError,'ids'): store.board_task_place([],first=True)
  with self.assertRaisesRegex(ValueError,'ids is a list'): store.board_task_place('x',first=True)
  with self.assertRaisesRegex(ValueError,'No such board task'): store.board_task_place(['nope'],first=True)
  with store.connect() as c: c.execute('UPDATE board_tasks SET needs_yes=1 WHERE id=?',(other,))
  with self.assertRaisesRegex(ValueError,'waits for your yes'): store.board_task_place([other],first=True)
 def test_a_task_group_stays_together_and_an_item_moves_whole(self):
  lone=[self.add(f'Lone {i}',age=900-i) for i in range(2)]; item,(x,y,z)=self.split()
  for k in (x,z): store.board_task_set(k,group='together')
  store.board_task_place([z],first=True); self.assertEqual(self.order(),[x,z,*lone,y])
  store.board_task_place([y],after=x); self.assertEqual(self.order(),[x,z,y,*lone])   # not between two that go together
  store.board_task_place([x,y,z],last=True); got=self.order(); self.assertEqual(got[:2],lone); self.assertEqual(set(got[2:]),{x,y,z})
 def test_next_is_the_first_that_can_go(self):
  a=self.add('A',age=90); b=self.add('B',age=80,priority=1); blocked=self.add('Blocked',priority=1,age=99,depends=[a]); q=store.board_list()['queue']
  self.assertEqual((q['order'],q['next'],q['runs_ahead']),([blocked,b,a],b,0)); store.board_task_set(b,paused=True); self.assertEqual(store.board_list()['queue']['next'],a)
  run=self.add('Refresh'); 
  with store.connect() as c: c.execute("UPDATE board_tasks SET created_by='readme-refresh' WHERE id=?",(run,))
  store.board_task_place([run],first=True); q=store.board_list()['queue']; self.assertEqual((q['next'],q['runs_ahead']),(a,1))
 def test_finishing_gives_the_place_up_and_removing_leaves_nothing(self):
  a,b=self.add('A'),self.add('B'); store.board_task_place([b,a],first=True); s=store.board_stamp()['stamp']
  store.board_task_set(b,status='done'); store.board_task_set(b,status='todo'); self.assertEqual(list(store.board_list()['queue']['placed']),[a])
  store.board_task_place([a],reset=True); self.assertNotEqual(store.board_stamp()['stamp'],s)
  item,kids=self.split(); store.board_task_place(kids,first=True); store.board_task_set(item,status='cancelled')
  with store.connect() as c: self.assertEqual(c.execute('SELECT count(*) FROM board_places').fetchone()[0],0)
 def test_only_the_portal_places_and_only_its_board_carries_the_order(self):
  self.assertIn('board_task_place',operations.ADMIN); self.assertNotIn('board_task_place',operations.DEVICE); self.assertNotIn('board_task_place',operations.UNAUDITED)
  from hubstore import admins
  self.assertNotIn('board_task_place',admins.ROLE_OPS['auditor']); self.assertTrue(admins.admin_may('owner','board_task_place'))
  self.add('A'); self.assertNotIn('queue',store.board_list(self.w1)); self.assertIn('queue',store.board_list())


class BoardHandOutTests(_More):
 def setUp(self): super().setUp(); self.roster()
 def changed(self,when,change,**kw):
  """The prompts sent while `change` is made right after the plan, or while its first run is being sent."""
  a=self.add('Fix login',detail='OLD words',**kw); sent=[]; real,hand=_board.prompt_handoff_create,_board._hand_out; todo=[lambda: change(a)]
  def create(*x,**k): got=real(*x,**k); sent.append((x[1],got['id'])); when=='sending' and todo and todo.pop()(); return got
  def out(plan,now): when=='planned' and plan and todo and todo.pop()(); return hand(plan,now)
  with unittest.mock.patch.object(_board,'prompt_handoff_create',create),unittest.mock.patch.object(_board,'_hand_out',out):
   _board.BOARD_WAKE.clear(); store.board_tick(); first=_t(a); woke=_board.BOARD_WAKE.is_set(); store.board_tick()
  return a,first,woke,sent
 def test_an_edit_saved_while_the_board_hands_out_reaches_that_run(self):
  for when in ('planned','sending'):
   with self.subTest(when):
    a,first,woke,sent=self.changed(when,lambda a: store.board_task_set(a,title='Fix the login',detail='NEW words',was=dict(title='Fix login',detail='OLD words')))
    self.assertEqual((first['status'],first['handoff'],woke),('todo','',True)); got=_t(a); self.assertEqual((got['status'],got['handoff']),('underway',sent[-1][1])); self.assertIn('NEW words',sent[-1][0]); self.assertNotIn('OLD words',sent[-1][0])
    with store.connect() as c: self.assertEqual([c.execute('SELECT status FROM prompt_handoffs WHERE id=?',(h,)).fetchone()[0] for _,h in sent],['cancelled','pending'][when=='planned':])
    store.board_task_set(a,status='cancelled')
 def test_what_the_choice_rests_on_counts_too(self):
  b=self.add('Before it')
  for change in (dict(size='big'),dict(priority=1),dict(depends=[b]),dict(paused=True)):
   with self.subTest(change):
    a,first,_,sent=self.changed('planned',lambda a: store.board_task_set(a,**change)); self.assertEqual(first['status'],'todo'); store.board_task_set(a,status='cancelled')
 def test_a_cancel_while_it_is_being_sent_holds(self):
  a,first,_,sent=self.changed('sending',lambda a: store.board_task_set(a,status='cancelled')); self.assertEqual((first['status'],_t(a)['status']),('cancelled','cancelled'))
 def test_line_ends_are_one_kind(self):
  a=self.add('CR',detail='one\r\ntwo'); self.assertEqual(_t(a)['detail'],'one\ntwo')
  with store.connect() as c: c.execute('UPDATE board_tasks SET detail=? WHERE id=?',('one\r\ntwo',a))   # kept by an older hub
  store.board_task_set(a,title='New name',was=dict(title='CR',detail='one\ntwo')); self.assertEqual(_t(a)['events'][0]['text'],'Changed by you: title')
 def test_back_to_to_do_only_from_where_it_was(self):
  a=self.add('A'); store.board_task_set(a,status='done')
  with self.assertRaisesRegex(ValueError,r'changed since you opened it \(its column\)'): store.board_task_set(a,status='todo',was=dict(status='needs_you'))
  self.assertEqual(_t(a)['status'],'done'); store.board_task_set(a,status='todo',was=dict(status='done')); self.assertEqual(_t(a)['status'],'todo')


class BoardOwnersTests(AdminBase):
 """Over /api/rpc, as the portal asks: the hub's own account, and a co-owner."""
 def test_each_owner_gets_the_order_and_reads_who_placed_what(self):
  def tidy():
   with store.connect() as c: c.execute('DELETE FROM board_tasks'); c.execute('DELETE FROM board_places')
  self.addCleanup(tidy)
  own,_=self.make_admin('own-'+self.t,'owner'); ann,user=self.make_admin('ann-'+self.t,'owner'); aud,_=self.make_admin('aud-'+self.t,'auditor')
  with store.connect() as c: c.execute('DELETE FROM board_tasks'); c.execute("UPDATE users SET name='Ann' WHERE id=?",(user,))
  them=lambda who,op,**a: self.me(who,op,**a).json()
  a,b=(self.admin('board_task_add',title=x,kind='task')['id'] for x in 'AB')
  self.assertEqual([x['queue']['order'] for x in (self.admin('board_list'),them(own,'board_list'),them(aud,'board_list'))],[[a,b]]*3)
  self.admin('board_task_place',ids=[a],first=True); got=them(ann,'board_task_place',ids=[b],first=True); self.assertEqual({k:v['by'] for k,v in got['placed'].items()},{a:'the hub account',b:'you'})
  for who,want in ((self.admin('board_list'),{a:'you',b:'Ann'}),(them(own,'board_list'),{a:'the hub account',b:'Ann'})): self.assertEqual({k:v['by'] for k,v in who['queue']['placed'].items()},want)
  self.assertEqual(self.admin('board_task_get',id=b)['events'][0]['text'],'Placed by Ann: first in line'); self.assertTrue(them(ann,'board_task_get',id=a)['events'][0]['text'].startswith('Placed by the hub account')); self.assertTrue(self.admin('board_task_get',id=a)['events'][0]['text'].startswith('Placed by you'))
  them(ann,'board_task_set',id=b,status='done'); self.admin('board_task_set',id=a,status='done'); one,two=self.admin('board_task_get',id=b),them(ann,'board_task_get',id=a)
  self.assertTrue(one['events'][0]['text'].startswith('Marked done by Ann')); self.assertEqual(one['verified']['closed_by'],'Ann'); self.assertTrue(two['events'][0]['text'].startswith('Marked done by the hub account')); self.assertEqual(two['verified']['closed_by'],'the hub account')
 def test_a_computer_or_an_agent_never_counts_as_the_portal(self):
  import server
  from hubweb import mcp_board
  self.assertEqual(server._rpc_args('board_list',{'device_id':None},'k1')['device_id'],'k1')
  key=store.tokens_create('Lister '+secrets.token_hex(3))
  self.assertNotIn('queue',store.board_list(key['id']))
  with self.assertRaisesRegex(ValueError,'needs a key'): mcp_board._caller(None)


class BoardFindTests(_More):
 def test_the_hub_s_search_finds_board_tasks(self):
  w='zebra'+self.t; p=store.create_project('Zoo '+self.t)['id']
  a=self.add(f'Paint the {w}',project_id=p); b=self.add('Paint the fence',detail=f'like the {w}, in stripes'); c_=self.add(f'Old {w}'); store.board_task_set(c_,status='cancelled')
  got=store.search_everything(w); self.assertEqual(got['counts']['board'],3); hits=got['groups']['board']; self.assertEqual({h['id'] for h in hits},{a,b,c_}); self.assertEqual(hits[-1]['id'],b)   # in its title first
  one=next(h for h in hits if h['id']==a); self.assertEqual((one['title'],one['status'],one['name'],one['item']),(f'Paint the {w}','todo','Zoo '+self.t,False)); self.assertIn('stripes',hits[-1]['snippet'])
  self.assertEqual([r['hit']['id'] for r in got['ranked'] if r['kind']=='board'][0],a)
  self.assertEqual(list(store.search_everything(w,kinds=['board'])['groups']),['board']); self.assertEqual(store.search_everything(w+' nowhere')['counts']['board'],0)
 def test_it_asks_the_board_s_own_member_check(self):
  from hubstore import search_all
  w='heron'+self.t; mine=store.create_project('Mine '+self.t)['id']; other=store.create_project('Other '+self.t)['id']
  a=self.add('One '+w,project_id=mine); self.add('Two '+w,project_id=other); self.add('Three '+w)
  with store.connect() as c,unittest.mock.patch.object(_board,'_readable',return_value={mine}),unittest.mock.patch.object(_board,'_key_person',return_value='p1'):
   self.assertEqual([h['id'] for h,_ in search_all._find_board(c,[w],{},time.time(),'some-key')[1]],[a])   # as board_list shows them to that key
 def test_a_running_task_names_its_computer(self):
  self.roster(); a=self.add('Run me'); store.board_tick(); t=_t(a); key=next(k for k in (self.w1,self.w2) if any(x['id']==t['handoff'] for x in store.prompt_handoffs_poll(k)['waiting']))
  store.prompt_handoff_claim(key,t['handoff']); got=_t(a)['pickup']; self.assertEqual(got['taken_by'],key); self.assertRegex(got['computer'],r'^Worker (one|two) '+self.t+'$')


@unittest.skipUnless(shutil.which('node'),'needs node')
class BoardArrangePortalTests(unittest.TestCase):
 def test_the_portal_side(self):
  for name in ('board_edit_test.js','board_arrange_test.js','board_bulk_test.js','board_filter_test.js'):
   with self.subTest(name):
    p=subprocess.run(['node',str(ROOT/'portal_tests'/name)],capture_output=True,text=True,timeout=120); self.assertEqual(p.returncode,0,p.stderr[-3000:]+p.stdout[-1000:])
