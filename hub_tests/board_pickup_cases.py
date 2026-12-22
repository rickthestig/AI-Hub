"""Who has the work and finished work moved on at once (hub 1.141.0, hubstore/board_pickup.py; orchestration roadmap P0). Each open card
says which phase its work is in (blocked by named tasks, dispatched, claimed, running, finalizing, batch review, reviewing), its heartbeat,
progress and model; work not taken or gone quiet past the board's thresholds is alerted once; a board task's answer wakes the board; each
step's time is kept. The regression drill: a dropped claim acknowledgement, a duplicate reply and a stale worker give one review and one
dependency release, and work held on a live lease is never handed out twice."""
from hub_tests.fixtures import *  # noqa: F401,F403
from hub_tests.board_cases import _Base, _t
from hubstore import admins, board_pickup
from hubstore import board as _board
from hubweb import operations
__all__=['BoardPickupTests']

class BoardPickupTests(_Base):
 def setUp(self):
  super().setUp()
  def gone():
   with store.connect() as c:
    for t in ('board_live','board_steers','board_live_can','board_pickup_alerts','board_timings','board_progress'): c.execute(f'DELETE FROM {t}')
  gone(); self.addCleanup(gone)
 def offer(self,tid):
  """(key, hand-off id) of the work out for tid now."""
  h=_t(tid)['handoff']; self.assertTrue(h)
  for k in (self.w1,self.w2,self.s):
   if any(w['id']==h for w in store.prompt_handoffs_poll(k)['waiting']): return k,h
  self.fail('no offer for '+tid)
 def events(self,tid): return ' | '.join(e['text'] for e in _t(tid)['events'])

 def test_the_ops_are_registered(self):
  for op in ('board_stamp','board_pickup_timings'):
   self.assertIn(op,operations.ADMIN); self.assertIn(op,operations.UNAUDITED); self.assertIn(op,admins.ROLE_OPS['auditor'])
  s=store.board_settings(); self.assertEqual((s['unclaimed_alert_minutes'],s['stalled_alert_minutes']),(10,10))
  for bad in (-1,1441,True,'5'):
   with self.assertRaises(ValueError): store.board_settings_set(stalled_alert_minutes=bad)
  store.board_settings_set(unclaimed_alert_minutes=0,stalled_alert_minutes=30)
  s=store.board_settings(); self.assertEqual((s['unclaimed_alert_minutes'],s['stalled_alert_minutes']),(0,30))

 def test_each_phase_of_the_work_is_shown(self):
  self.roster(review='worker')
  a=store.board_task_add('Write the parser '+self.t,'',kind='task')['id']
  b=store.board_task_add('Use the parser '+self.t,'',kind='task',depends=[a])['id']
  p=_t(b)['pickup']; self.assertEqual(p['phase'],'blocked')
  self.assertEqual([(x['id'],x['title']) for x in p['blocking']],[(a,'Write the parser '+self.t)])
  store.board_tick()
  p=_t(a)['pickup']; self.assertEqual(p['phase'],'dispatched'); self.assertTrue(p['sent']); self.assertEqual(p['label'],'Sent: not taken yet')
  key,hid=self.offer(a)
  store.prompt_handoff_claim(key,hid)
  p=_t(a)['pickup']; self.assertEqual((p['phase'],p['taken_by']),('claimed',key)); self.assertTrue(p['taken'])
  store.prompt_handoff_live(key,hid,'reading parse.py\n',state='running')
  p=_t(a)['pickup']; self.assertEqual(p['phase'],'running'); self.assertTrue(p['heartbeat']); self.assertTrue(p['progress'])
  store.prompt_handoff_reply(key,hid,'Wrote parse().')
  self.assertEqual(_t(a)['pickup']['phase'],'finalizing')   # answered, before the board's look
  store.board_tick()
  p=_t(a)['pickup']; self.assertIn(p['phase'],('dispatched','review_queue'))   # out to a reviewer at once, in the same look
  self.assertEqual(_t(a)['status'],'review')
  rk,rh=self.offer(a); store.prompt_handoff_claim(rk,rh); store.prompt_handoff_report(rk,rh,'running')
  self.assertEqual(_t(a)['pickup']['phase'],'reviewing')
  store.prompt_handoff_reply(rk,rh,'PASS looks right.'); store.board_tick()
  self.assertEqual(_t(a)['status'],'done'); self.assertIsNone(_t(a)['pickup'])
  self.assertNotEqual(_t(b)['pickup']['phase'],'blocked')   # its only blocker is done: it goes out in the same look
  self.assertEqual(_t(b)['status'],'underway')

 def test_finished_work_waiting_for_its_item_names_what_is_still_open(self):
  a=store.board_task_add('Batch one '+self.t,'',kind='task')['id']; b=store.board_task_add('Batch two '+self.t,'',kind='task')['id']
  item='bt_item_'+self.t
  with store.connect() as c:
   c.execute("UPDATE board_tasks SET product=?,status='review',stage='batch',handoff='' WHERE id=?",(item,a))
   c.execute("UPDATE board_tasks SET product=?,status='todo',needs_yes=1 WHERE id=?",(item,b))
  p=_t(a)['pickup']; self.assertEqual(p['phase'],'waiting_batch')
  self.assertEqual([x['title'] for x in p['blocking']],['Batch two '+self.t])
  with store.connect() as c: c.execute("UPDATE board_tasks SET status='review',stage='batch',handoff='',needs_yes=0 WHERE id=?",(b,))
  self.assertEqual(_t(a)['pickup']['blocking'],[])

 def test_the_model_and_its_provider(self):
  self.roster(review='off')
  tid=store.board_task_add('Count the lines '+self.t,'',kind='task')['id']; store.board_tick()
  with store.connect() as c: c.execute("UPDATE prompt_handoffs SET model='deeprelay/deepseek-v4.1-flash' WHERE id=?",(_t(tid)['handoff'],))
  p=_t(tid)['pickup']; self.assertEqual((p['model'],p['provider']),('deeprelay/deepseek-v4.1-flash','deeprelay'))
  self.assertEqual(board_pickup._provider('Claude Sonnet'),'claude'); self.assertEqual(board_pickup._provider(''),'')

 def test_a_board_answer_wakes_the_board(self):
  self.roster(review='off')
  tid=store.board_task_add('Wake me '+self.t,'',kind='task')['id']; store.board_tick()
  key,hid=self.offer(tid); store.prompt_handoff_claim(key,hid)
  _board.BOARD_WAKE.clear(); store.prompt_handoff_reply(key,hid,'Done it.')
  self.assertTrue(_board.BOARD_WAKE.is_set())
  other=store.prompt_handoff_create(self.w2,'A plain question',to=self.w1)['id']   # not a board task's: no wake
  _board.BOARD_WAKE.clear(); store.prompt_handoff_reply(self.w1,other,'An answer.')
  self.assertFalse(_board.BOARD_WAKE.is_set())

 def test_the_board_thread_moves_an_answer_on_within_seconds(self):
  import threading
  from hubweb import maintenance
  self.roster(review='worker')
  tid=store.board_task_add('Quick move '+self.t,'',kind='task')['id']; store.board_tick()
  key,hid=self.offer(tid); store.prompt_handoff_claim(key,hid)
  stop=threading.Event(); th=threading.Thread(target=maintenance._board,args=(stop,),daemon=True)
  _board.BOARD_WAKE.clear(); th.start()
  self.addCleanup(lambda:(stop.set(),_board.BOARD_WAKE.set(),th.join(5)))
  start=time.time(); store.prompt_handoff_reply(key,hid,'Done quickly.')
  while _t(tid)['status']!='review' and time.time()-start<5: time.sleep(0.05)
  self.assertEqual(_t(tid)['status'],'review'); self.assertLess(time.time()-start,5)   # the roadmap's target, well inside the board's 15-second look

 def test_unclaimed_and_stalled_alerts_go_once(self):
  self.roster(review='off'); store.board_settings_set(unclaimed_alert_minutes=5,stalled_alert_minutes=10)
  tid=store.board_task_add('Slow pickup '+self.t,'',kind='task')['id']; store.board_tick()
  sent=_t(tid)['pickup']['sent']; hid=_t(tid)['handoff']
  store.board_tick(now=sent+4*60); self.assertEqual(_t(tid)['pickup']['alert'],'')
  store.board_tick(now=sent+6*60); store.board_tick(now=sent+7*60)
  self.assertEqual(self.events(tid).count('nobody has taken it yet'),1)
  self.assertEqual(_t(tid)['handoff'],hid)   # an alert only tells: the check-in decides when it goes elsewhere
  key,_=self.offer(tid); store.prompt_handoff_claim(key,hid)
  store.board_tick(now=time.time()+60*60); self.assertNotIn('has not checked in',self.events(tid))   # no heartbeat source: not judged
  store.prompt_handoff_live(key,hid,'started\n'); beat=_t(tid)['pickup']['heartbeat']
  store.board_tick(now=beat+11*60); store.board_tick(now=beat+12*60)
  self.assertEqual(self.events(tid).count('has not checked in for 11 minutes'),1)
  store.board_settings_set(unclaimed_alert_minutes=0,stalled_alert_minutes=0)
  self.assertEqual(_t(tid)['pickup']['alert'],'')

 def test_timings_and_the_portal_stamp(self):
  self.roster(review='off')
  s0=store.board_stamp('web')['stamp']
  tid=store.board_task_add('Time it '+self.t,'',kind='task')['id']; store.board_tick()
  s1=store.board_stamp('web')['stamp']; self.assertNotEqual(s0,s1)
  key,hid=self.offer(tid); store.prompt_handoff_claim(key,hid)
  s2=store.board_stamp('web')['stamp']; self.assertNotEqual(s1,s2)
  store.prompt_handoff_reply(key,hid,'Timed.'); store.board_tick()
  store.board_list('web',done=0)   # the home page: not the Board view
  got=store.board_pickup_timings(1)['steps']
  self.assertEqual([got[k]['count'] for k in ('pickup','work','collect','shown')],[1,1,1,0])
  self.assertLess(got['collect']['p95'],5)
  store.board_list('web',done=30)   # 1.155.0: asking for the board is not showing it; the browser says which cards it drew
  self.assertEqual(store.board_pickup_timings(1)['steps']['shown']['count'],0)
  self.assertEqual(store.board_shown('web',[dict(id='bt_other',updated=time.time())])['marked'],0)   # another card
  upd=_t(tid)['updated']
  self.assertEqual(store.board_shown('web',[dict(id=tid,updated=upd)])['marked'],1)
  got=store.board_pickup_timings(1)['steps']; self.assertEqual(got['shown']['count'],1); self.assertLess(got['shown']['p95'],5)
  store.board_shown('web',[dict(id=tid,updated=upd)]); self.assertEqual(store.board_pickup_timings(1)['steps']['shown']['count'],1)   # once
  with self.assertRaises(ValueError): store.board_shown('web','x')
  with self.assertRaises(ValueError): store.board_pickup_timings(0)

 # ---- the regression drill (roadmap P0) ----
 def test_drill_a_live_lease_is_never_handed_out_twice(self):
  store.board_settings_set(lease_minutes=10,checkin_minutes=5); self.roster(review='off')
  tid=store.board_task_add('Leased '+self.t,'',kind='task')['id']; store.board_tick()
  key,hid=self.offer(tid); claim=store.prompt_handoff_claim(key,hid,lease=True,attempt_id='e'*32)
  again=store.prompt_handoff_claim(key,hid,lease=True,attempt_id='e'*32)   # the claim's answer was lost: the client asks again
  self.assertEqual(again['claimed'],claim['claimed'])
  for later in (6*60,9*60):   # past the check-in, inside the lease
   store.board_tick(now=claim['claimed']+later); self.assertEqual(_t(tid)['handoff'],hid)
  with store.connect() as c: n=c.execute("SELECT count(*) FROM prompt_handoffs WHERE id IN (SELECT handoff FROM board_tasks WHERE id=?) OR prompt LIKE ?",(tid,'%Leased '+self.t+'%')).fetchone()[0]
  self.assertEqual(n,1)

 def test_drill_a_duplicate_reply_gives_one_review_and_one_release(self):
  self.roster(review='worker')
  a=store.board_task_add('First part '+self.t,'',kind='task')['id']
  b=store.board_task_add('Second part '+self.t,'',kind='task',depends=[a])['id']
  store.board_tick(); key,hid=self.offer(a); store.prompt_handoff_claim(key,hid)
  store.prompt_handoff_reply(key,hid,'Did the first part.')
  with self.assertRaisesRegex(ValueError,'already has an answer'): store.prompt_handoff_reply(key,hid,'Did the first part.')
  store.board_tick(); store.board_tick()
  self.assertEqual(self.events(a).count('finished it'),1)
  rk,rh=self.offer(a); store.prompt_handoff_claim(rk,rh); store.prompt_handoff_reply(rk,rh,'PASS fine.')
  with self.assertRaises(ValueError): store.prompt_handoff_reply(rk,rh,'PASS fine.')
  store.board_tick(); store.board_tick()
  self.assertEqual(_t(a)['status'],'done')
  with store.connect() as c:
   offers=c.execute("SELECT count(*) FROM prompt_handoffs WHERE prompt LIKE ?",('%Second part '+self.t+'%',)).fetchone()[0]
   reviews=c.execute("SELECT count(*) FROM board_events WHERE task=? AND text LIKE 'Sent for review to %'",(a,)).fetchone()[0]
  self.assertEqual((offers,reviews),(1,1))
  self.assertEqual(_t(b)['status'],'underway')

 def test_drill_a_stale_worker_cannot_answer_after_its_lease(self):
  store.board_settings_set(lease_minutes=3); self.roster(review='off')
  tid=store.board_task_add('Stale '+self.t,'',kind='task')['id']; store.board_tick()
  key,hid=self.offer(tid); claim=store.prompt_handoff_claim(key,hid,lease=True,attempt_id='f'*32)
  store.board_tick(now=claim['claimed']+181)
  self.assertIn('Worker lease expired',self.events(tid))
  with self.assertRaisesRegex(ValueError,'expired or revoked|already has an answer|not yours'): store.prompt_handoff_reply(key,hid,'Late answer.')
  with self.assertRaisesRegex(ValueError,'expired or revoked'): store.prompt_handoff_report(key,hid,'heartbeat')
  self.assertNotEqual(_t(tid)['result'],'Late answer.')
