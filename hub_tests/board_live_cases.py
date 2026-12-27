"""Watch and steer running board work (hub 1.122.0, hubstore/board_live.py): a worker's client sends what its agent prints while its claim
is its own, cleaned of secrets; the task pop-up reads it; the owner nudges, pauses, resumes or takes over the work, and a take-over moves the
task to Needs you with the command that opens it on that computer. Watching is for whoever may read the task, steering is the owner's."""
from hub_tests.fixtures import *  # noqa: F401,F403
from hub_tests.board_cases import _Base, _t
from hubstore import board_live, admins
from hubweb import operations
__all__=['BoardLiveTests']

class BoardLiveTests(_Base):
 def setUp(self):
  super().setUp()
  def gone():
   with store.connect() as c: c.execute('DELETE FROM board_live'); c.execute('DELETE FROM board_steers')
  gone(); self.addCleanup(gone)
 def claimed(self):
  self.roster(review='worker')
  tid=store.board_task_add('Tidy the parser '+self.t,'Make parse() shorter.',kind='task')['id']
  store.board_tick()
  out=[(k,w['id']) for k in (self.w1,self.w2,self.s) for w in store.prompt_handoffs_poll(k)['waiting'] if w['from_device']=='web' and w['prompt'].startswith('# ')]
  self.assertEqual(len(out),1,out); key,hid=out[0]; store.prompt_handoff_claim(key,hid)
  return tid,key,hid

 def test_the_ops_are_registered_and_scoped(self):
  self.assertIn('prompt_handoff_live',operations.DEVICE); self.assertIn('board_live_get',operations.ADMIN); self.assertIn('board_steer',operations.ADMIN)
  self.assertIn('board_steer',admins.ADMIN_ACTOR_OPS)
  self.assertIn('board_live_get',admins.ROLE_OPS['auditor']); self.assertNotIn('board_steer',admins.ROLE_OPS['auditor'])
  self.assertNotIn('board_steer',admins.ROLE_OPS['security']); self.assertTrue(admins.admin_may('owner','board_steer'))

 def test_the_worker_sends_its_output_and_the_pop_up_reads_it_clean(self):
  tid,key,hid=self.claimed()
  self.assertFalse(_t(tid)['live']['steerable'])   # no live view yet: an older client
  self.assertIn('just started',_t(tid)['live']['why'])   # 1.329.0: and not that its client is too old
  with store.connect() as c: c.execute('UPDATE prompt_handoffs SET claimed=claimed-60 WHERE id=?',(hid,))
  self.assertIn('aihub-1.60.0',_t(tid)['live']['why'])
  other=self.w2 if key!=self.w2 else self.w1
  with self.assertRaisesRegex(ValueError,'not yours'): store.prompt_handoff_live(other,hid,'hello')
  r=store.prompt_handoff_live(key,hid,'Reading parser.py\nexport API_TOKEN=abcd1234efgh\n',state='running')
  self.assertFalse(r['watching']); self.assertEqual(r['steers'],[]); self.assertEqual(r['every'],board_live.LIVE_SLOW)
  got=store.board_live_get('web',tid)
  self.assertIn('Reading parser.py',got['text']); self.assertNotIn('abcd1234efgh',got['text']); self.assertIn('[redacted]',got['text'])
  self.assertTrue(got['steerable']); self.assertEqual(got['state'],'running'); self.assertFalse(got['cut'])
  self.assertTrue(store.prompt_handoff_live(key,hid,'')['watching'])   # someone has the pop-up open now
  self.assertEqual(store.prompt_handoff_live(key,hid,'')['every'],board_live.LIVE_FAST)
  store.prompt_handoff_live(key,hid,'Step two\n')
  more=store.board_live_get('web',tid,after=got['total']); self.assertEqual(more['text'],'Step two\n')
  self.assertTrue(_t(tid)['live']['steerable'])

 def test_a_private_key_over_two_pieces_is_dropped_whole(self):
  tid,key,hid=self.claimed()
  store.prompt_handoff_live(key,hid,'before\n-----BEGIN OPENSSH PRIVATE KEY-----\nAAAAB3NzaC1yc2EAAAADAQABAAAB\n')   # aihub:allow-secret (a made-up key for the test)
  store.prompt_handoff_live(key,hid,'QQQQsecondhalfQQQQ\n-----END OPENSSH PRIVATE KEY-----\nafter\n')
  text=store.board_live_get('web',tid)['text']
  self.assertIn('before',text); self.assertIn('after',text); self.assertNotIn('AAAAB3',text); self.assertNotIn('secondhalf',text)

 def test_only_the_last_part_is_kept(self):
  tid,key,hid=self.claimed()
  for i in range(5): store.prompt_handoff_live(key,hid,(str(i)*60000)+'\n')
  got=store.board_live_get('web',tid,after=1)
  self.assertTrue(got['cut']); self.assertEqual(len(got['text']),board_live.LIVE_KEEP); self.assertTrue(got['text'].endswith('4\n'))

 def test_steers_go_to_the_worker_and_come_back_done(self):
  tid,key,hid=self.claimed()
  with store.connect() as c: c.execute('UPDATE prompt_handoffs SET claimed=claimed-60 WHERE id=?',(hid,))
  with self.assertRaisesRegex(ValueError,'aihub-1.60.0'): store.board_steer(tid,'pause')
  store.prompt_handoff_live(key,hid,'working\n',state='running')
  with self.assertRaisesRegex(ValueError,'kind is'): store.board_steer(tid,'explode')
  with self.assertRaisesRegex(ValueError,'needs a note'): store.board_steer(tid,'nudge','  ')
  with self.assertRaisesRegex(ValueError,'secret'): store.board_steer(tid,'nudge','use password=hunter22 to sign in')
  with self.assertRaisesRegex(ValueError,'not paused'): store.board_steer(tid,'resume')
  n=store.board_steer(tid,'nudge','Look at tokenize() first.')
  p=store.board_steer(tid,'pause')
  with self.assertRaisesRegex(ValueError,'already paused'): store.board_steer(tid,'pause')
  got=store.prompt_handoff_live(key,hid,'')
  self.assertEqual([(s['kind'],s['text']) for s in got['steers']],[('nudge','Look at tokenize() first.'),('pause','')])
  self.assertEqual(got['every'],board_live.LIVE_FAST)
  store.prompt_handoff_live(key,hid,'',state='paused',done=[{'id':n['id'],'result':'done'},{'id':p['id'],'result':'done'},{'id':'st_nope','result':'done'}])
  view=store.board_live_get('web',tid)
  self.assertEqual(view['state'],'paused'); self.assertEqual({s['kind']:s['state'] for s in view['steers']},{'nudge':'done','pause':'done'})
  self.assertEqual(store.prompt_handoff_live(key,hid,'')['steers'],[])
  events=' | '.join(e['text'] for e in _t(tid)['events'])
  self.assertIn('You nudged the agent: Look at tokenize() first.',events); self.assertIn('The agent is paused',events); self.assertIn('The note reached the agent',events)
  r=store.board_steer(tid,'resume')
  store.prompt_handoff_live(key,hid,'',state='running',done=[{'id':r['id'],'result':'failed','detail':'Pausing is not supported here'}])
  self.assertIn('The agent could not be resumed: Pausing is not supported here',' | '.join(e['text'] for e in _t(tid)['events']))

 def test_take_over_moves_the_task_to_needs_you(self):
  tid,key,hid=self.claimed()
  store.prompt_handoff_live(key,hid,'working\n')
  t=store.board_steer(tid,'takeover')
  with self.assertRaisesRegex(ValueError,'already being stopped'): store.board_steer(tid,'pause')
  [s]=store.prompt_handoff_live(key,hid,'')['steers']; self.assertEqual(s['kind'],'takeover')
  out=store.prompt_handoff_live(key,hid,'stopped\n',done=[{'id':t['id'],'result':'taken_over','detail':'Its folder stays on pc1. Continue it there: aihub.py task takeover --id '+hid}])
  self.assertEqual(out['steers'],[])
  task=_t(tid); self.assertEqual(task['status'],'needs_you'); self.assertEqual(task['handoff'],'')
  self.assertIn('Taken over by you',task['note']); self.assertIn('aihub.py task takeover --id '+hid,task['note'])
  self.assertEqual(store.prompt_handoff_get(key,hid)['status'],'cancelled')
  with self.assertRaisesRegex(ValueError,'not yours'): store.prompt_handoff_live(key,hid,'late')
  with self.assertRaisesRegex(ValueError,'No work'): store.board_steer(tid,'nudge','hello')
  store.board_tick(); self.assertEqual(_t(tid)['status'],'needs_you')   # the board leaves it for you

 def test_steering_names_the_admin_who_did_it(self):
  tid,key,hid=self.claimed()
  store.prompt_handoff_live(key,hid,'working\n')
  store.board_steer(tid,'pause',_actor={'user':'u1','name':'Ann','role':'owner','key':''})
  self.assertIn('Ann (co-owner) paused the agent',' | '.join(e['text'] for e in _t(tid)['events']))
  self.assertEqual(store.board_live_get('web',tid)['steers'][0]['by'],'Ann (co-owner)')

 def test_nothing_out_and_removal(self):
  tid=store.board_task_add('Later work '+self.t,'Nothing yet.',kind='task')['id']
  got=store.board_live_get('web',tid); self.assertEqual((got['handoff'],got['text'],got['steerable']),('','',False))
  with self.assertRaisesRegex(ValueError,'No such board task'): store.board_live_get('web','bt_missing')
  with self.assertRaisesRegex(ValueError,'No work'): store.board_steer(tid,'pause')
  self.assertIsNone(_t(tid)['live'])
