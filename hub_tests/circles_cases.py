"""Stop a run that goes in circles (hub 1.267.0; hubstore/circles.py, hubweb/circle_ops.py, docs/going-in-circles.md): first only told, then paused and asked once,
the four ways on, no answer, a run that cannot be paused, a computer that went away, a hub that started again, older clients, a price stop or a person's own pause at the same
moment. Clients are stood in for by the calls they make; client/tests/test_circles.py has the other side."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, os, secrets, shutil, signal, subprocess, sys, tempfile, time
import store
from hubstore import board as _board, circles as ci
from hub_tests.admins_cases import AdminBase
from hub_tests.board_cases import _t
from hub_tests.cost_stops_cases import _Cost, _x
__all__=['CircleToldTests','CircleAskTests','CircleEndTests','CircleChoiceTests','CircleRightsTests','CirclePageTests','CircleLivePageTests','CircleRealRunTests']
ROOT=Path(__file__).resolve().parents[1]
CAN=['wrap','price','count','circles']
SEEN=dict(kind='same',what='ran `npm test`',times=6,steps=1,end='error',ask=False,note=True)
STOPPED='\n\n(AI Hub stopped this run because it went in circles, so the work may be unfinished. The text above is the last thing the agent said. Nothing it had not handed back was saved.)'   # client run_cost.py CIRCLE_NOTE
class _Circles(_Cost):
 """The board, and a computer that says what its run repeats."""
 def setUp(self):
  super().setUp(); self.wipe(); self.addCleanup(self.wipe); self.alerts=[]; p=unittest.mock.patch.object(_board,'notify_event',side_effect=lambda *a,**k: self.alerts.append(a)); p.start(); self.addCleanup(p.stop)
  for k in (self.w1,self.w2,self.s): self.client(k,'aihub-1.98.0')
 def wipe(self): _x('DELETE FROM circle_runs')
 def out(self,**crew):
  """A task out on a computer: (task, key, hand-off, the claim's answer)."""
  if not getattr(self,'had',None): self.crew(**dict(dict(review='off'),**crew))
  elif _x('SELECT 1 FROM board_tasks WHERE id=?',self.had) and self.db(self.had) not in ('done','cancelled'): store.board_task_set(self.had,status='cancelled')   # its agent is free again
  store.board_tick(); tid=self.had=self.task(None); return (tid,*self.take(tid))
 def live(self,key,hid,**more): return store.prompt_handoff_live(key,hid,'',state=more.pop('state','running'),can=CAN,**more)
 def seen(self,key,hid,**more): return self.live(key,hid,circle=dict(SEEN,since=time.time()-600,**more))
 def acted(self,key,hid,result='done',detail='',kind=None,state='running'):
  ids=[r['id'] for r in _x("SELECT id,kind FROM board_steers WHERE handoff=? AND state='sent' ORDER BY created",hid) if kind in (None,r['kind'])]; return self.live(key,hid,state=state,done=[dict(id=i,result=result,detail=detail) for i in ids])
 def paused(self,**crew):
  """The same, paused, with the question open."""
  tid,key,hid,_=self.out(**crew); self.seen(key,hid); got=self.seen(key,hid,times=9,ask=True); self.assertEqual([(s['kind'],s['text']) for s in got['steers']],[('pause','circle')]); self.acted(key,hid,state='paused'); return tid,key,hid
 def back(self,key,hid,text='I tried the test again.'+STOPPED,failed=False): store.prompt_handoff_reply(key,hid,text,failed); store.board_tick()
 def state(self,hid): return _x('SELECT state FROM circle_runs WHERE handoff=?',hid)[0]['state']
 def db(self,tid): return _x('SELECT status FROM board_tasks WHERE id=?',tid)[0]['status']
 def staged(self,hid):
  ref='c'+secrets.token_hex(4); row={r['name']:'' if 'TEXT' in r['type'].upper() else 0 for r in _x('PRAGMA table_info(change_proposals)')}; row.update(id=ref,project='p',state='open',base_rev=1,files=2,removes=0,created=1,updated=1,edits='[]')
  _x(f"INSERT INTO change_proposals({','.join(row)}) VALUES({','.join('?'*len(row))})",*row.values()); _x('UPDATE prompt_handoffs SET worker_proposal=? WHERE id=?',ref,hid); return ref

class CircleToldTests(_Circles):
 def test_a_first_sign_is_told_and_nothing_stops(self):
  tid,key,hid,got=self.out(); self.assertEqual(got['circles'],'ask'); self.assertIsNone(_t(tid)['circle']); self.assertEqual(self.seen(key,hid)['steers'],[]); self.seen(key,hid,times=7); t=_t(tid)
  self.assertEqual((t['status'],t['circle']['state'],t['circle']['says'],t['circle']['waits']),('underway','told','ran `npm test` 7 times with the same error',False)); self.assertEqual(self.alerts,[]); self.assertEqual(self.said(tid).count('May be going in circles: ran `npm test` 6 times with the same error'),1)
  self.live(key,hid,circle=dict(over=True)); self.assertIsNone(_t(tid)['circle']); self.back(key,hid,'Done.'); self.assertEqual(_t(tid)['status'],'done')
 def test_what_the_line_says_for_each_sign(self):
  r=lambda **k: ci.circle_says(dict(dict(what='',times=6,steps=1,failing=0,kind='same'),**k))
  self.assertEqual([r(),r(what='read `a.js`'),r(kind='error',what='No such file',failing=1),r(kind='error'),r(kind='cycle',steps=3,times=5,what='ran `a`, ran `b`')],['did the same step 6 times with the same answer','read `a.js` 6 times with the same answer','got the same error 6 times: No such file','got the same error 6 times','went through the same 3 steps 5 times: ran `a`, ran `b`'])
 def test_the_line_is_cleaned_here_too_and_odd_words_change_nothing(self):
  tid,key,hid,_=self.out(); self.seen(key,hid,what='ran `x --token ghp_'+'a'*36+'`\n<b>bold</b>'+chr(0x202e)+chr(0xd83d)+'z '*200,times=10**9); r=_x('SELECT * FROM circle_runs')[0]
  self.assertNotIn('ghp_a',r['what']); self.assertNotIn('\n',r['what']); self.assertNotIn(chr(0x202e),r['what']); self.assertLessEqual(len(r['what']),200); self.assertEqual(r['times'],ci.CIRCLE_TIMES)
  for bad in (dict(kind='other'),dict(times='x',since=float('nan'),what=7),dict(kind='same',steps=99,since=-5)): self.live(key,hid,circle=dict(SEEN,**bad))
  self.assertEqual((_x('SELECT kind,since>0 AS ok FROM circle_runs')[0]),dict(kind='same',ok=1))
  with self.assertRaisesRegex(ValueError,'circle is an object'): self.live(key,hid,circle='x')
 def test_only_work_on_a_task_is_looked_after(self):
  self.crew(review='worker'); tid=self.task(None); key,hid,got=self.take(tid); self.assertIn('circles',got); self.back(key,hid,'Done.'); self.assertEqual(_t(tid)['status'],'review'); k,h,got=self.take(tid); self.assertNotIn('circles',got); self.seen(k,h,ask=True); self.assertEqual(_x('SELECT * FROM circle_runs'),[])
  quick=store.prompt_handoff_create('web','Say hi',to=self.w1)['id']; self.assertNotIn('circles',store.prompt_handoff_claim(self.w1,quick))
 def test_an_older_client_says_nothing_and_goes_on_as_before(self):
  self.crew(review='off'); tid=self.task(None)
  for k in (self.w1,self.w2,self.s): self.client(k,'aihub-1.97.0')
  key,hid,_=self.take(tid); store.prompt_handoff_live(key,hid,'npm test\n'*50,state='running',can=['wrap','price','count']); self.back(key,hid,'Done.'); self.assertEqual((_t(tid)['status'],_x('SELECT * FROM circle_runs')),('done',[]))

class CircleAskTests(_Circles):
 def test_it_is_paused_and_you_are_asked_once(self):
  tid,key,hid=self.paused(); t=_t(tid); note='Paused, because it goes in circles: ran `npm test` 9 times with the same error'
  self.assertEqual((t['status'],t['note'],t['circle']['waits'],t['circle']['can_note'],t['handoff']),('needs_you',note,True,True,hid)); self.assertEqual(self.db(tid),'underway','the run is still out')
  self.assertEqual([a[1] for a in self.alerts],['A board task needs you']); self.assertIn(note,self.alerts[0][2]); self.assertIn('Needs you: '+note,self.said(tid)); b=store.board_list(); self.assertEqual(([x['id'] for x in b['columns']['needs_you']],b['counts']['needs_you'],b['counts']['underway']),([tid],1,0))
  self.assertAlmostEqual(t['circle']['until']-t['circle']['asked'],2*3600,delta=1); self.assertIsNone(t['circle']['spent']); self.live(key,hid,state='paused'); self.seen(key,hid,ask=True,times=12); store.board_tick(); self.assertEqual((len(self.alerts),len(_x('SELECT * FROM board_steers')),_t(tid)['circle']['says'][-32:]),(1,1,'npm test` 9 times with the same error'[-32:]))
 def test_go_on(self):
  tid,key,hid=self.paused(); store.circle_answer(tid,'on'); t=_t(tid); self.assertEqual((t['status'],t['circle']['state'],t['note']),('underway','going','')); self.assertEqual(self.steers(key,hid),[('resume','')]); self.acted(key,hid); self.assertEqual((self.state(hid),_t(tid)['circle']),('on',None))
  for how in ('on','stop'):
   with self.assertRaisesRegex(ValueError,'no longer waits'): store.circle_answer(tid,how)
  self.back(key,hid,'Done.'); self.assertEqual((_t(tid)['status'],_t(tid)['result'],len(self.alerts)),('done','Done.',1)); self.assertIn('You let the agent go on',self.said(tid))
  tid,key,hid=self.paused(); store.circle_answer(tid,'on'); self.steers(key,hid); self.acted(key,hid); self.seen(key,hid,what='ran `make`',times=9,ask=True); self.assertEqual(self.state(hid),'pausing','another step may be asked about')
 def test_a_note(self):
  tid,key,hid=self.paused()
  for bad in ('',' ','x'*5000,'use password=hunter22 now'):
   with self.assertRaises(ValueError): store.circle_answer(tid,'note',bad)
  self.assertEqual(self.state(hid),'asked'); store.circle_answer(tid,'note','Read cart.js first.'); self.assertEqual(self.steers(key,hid),[('nudge','Read cart.js first.')])
  with self.assertRaisesRegex(ValueError,'answered already'): store.circle_answer(tid,'on')
  self.acted(key,hid); self.assertEqual(self.state(hid),'on'); self.back(key,hid,'Done.'); self.assertEqual(_t(tid)['status'],'done')
 def test_a_note_that_cannot_reach_it(self):
  tid,key,hid,_=self.out(); self.seen(key,hid,ask=True,note=False); self.acted(key,hid,state='paused'); self.assertFalse(_t(tid)['circle']['can_note'])
  with self.assertRaisesRegex(ValueError,'cannot reach'): store.circle_answer(tid,'note','Hello.')
  tid,key,hid=self.paused(); store.circle_answer(tid,'note','Hello.'); self.steers(key,hid); self.acted(key,hid,'failed','A note cannot reach this kind of worker'); self.assertEqual((self.state(hid),_t(tid)['status'],len(self.alerts)),('asked','needs_you',2),'the question is open again')
 def test_move_to_review(self):
  tid,key,hid=self.paused(review='worker'); store.circle_answer(tid,'review'); self.assertEqual(self.steers(key,hid),[('wrap','')]); self.acted(key,hid); self.back(key,hid,'As far as I got.'); t=_t(tid); self.assertEqual((t['status'],t['early']['state'],t['result']),('review','review','As far as I got.'))
 def test_stop(self):
  tid,key,hid=self.paused(review='worker'); store.circle_answer(tid,'stop'); self.assertEqual(self.steers(key,hid),[('wrap','circle')]); self.acted(key,hid); ref=self.staged(hid); n=len(self.offers())
  with unittest.mock.patch.object(_board,'_merge',side_effect=AssertionError('it must not land')): self.back(key,hid)
  t=_t(tid); self.assertEqual((t['status'],t['note'],t['result'],t['tries'],t['handoff']),('needs_you','Stopped, because it went in circles: ran `npm test` 9 times with the same error','I tried the test again.'+STOPPED,0,'')); self.assertEqual((len(self.offers()),len(self.alerts),self.db(tid)),(n,1,'needs_you'))
  self.assertEqual((_x('SELECT state FROM change_proposals WHERE id=?',ref)[0]['state'],t['circle']),('open',None)); self.assertIsNone(t['last_failure'])
  store.board_task_fix(tid,'Look at the build file.'); key,hid,got=self.take(tid); self.assertEqual(got['circles'],'ask'); self.assertEqual(_x('SELECT state FROM change_proposals WHERE id=?',ref)[0]['state'],'withdrawn'); self.assertEqual(_t(tid)['circle']['kept'],['change:'+ref]); self.assertIn('no longer waits for approval, so the next run',self.said(tid)); self.back(key,hid,'Done.'); self.assertEqual(self.db(tid),'review')
 def test_what_is_pressed_elsewhere_is_an_answer_too(self):
  tid,key,hid=self.paused(); store.board_steer(tid,'resume'); self.assertEqual(self.state(hid),'going'); self.steers(key,hid); self.acted(key,hid); self.assertEqual(self.state(hid),'on')
  tid,key,hid=self.paused(); store.board_steer(tid,'takeover'); self.steers(key,hid); self.acted(key,hid,'taken_over','Its folder stays'); t=_t(tid); self.assertEqual((t['status'],t['circle']),('needs_you',None)); self.assertIn('Taken over',t['note'])
  tid,key,hid=self.paused(); store.board_task_set(tid,status='cancelled'); store.board_tick(); self.assertEqual((_t(tid)['status'],_t(tid)['circle']),('cancelled',None)); store.board_task_remove(tid); self.assertEqual(_x('SELECT * FROM circle_runs WHERE task=?',tid),[])
  tid,key,hid=self.paused(); store.board_task_set(tid,restart=True); self.assertEqual((_t(tid)['status'],_t(tid)['circle']),('todo',None))
  tid,key,hid=self.paused()
  with self.assertRaisesRegex(ValueError,'being worked on'): store.board_task_set(tid,status='todo')
 def test_a_paused_run_is_no_reason_for_another_alert(self):
  tid,key,hid=self.paused(); ago=time.time()-3*3600; _x('UPDATE board_live SET updated=? WHERE handoff=?',time.time(),hid); _x('UPDATE prompt_handoffs SET claimed=?,created=? WHERE id=?',ago,ago,hid); _x('UPDATE board_progress SET at=? WHERE handoff=?',ago,hid)
  with unittest.mock.patch('hubstore.notify_send.notify_event',side_effect=lambda *a,**k: self.alerts.append(a)): store.board_tick()
  self.assertEqual(len(self.alerts),1); self.assertEqual(_t(tid)['pickup']['alert'],'')

class CircleEndTests(_Circles):
 def test_nobody_answered(self):
  tid,key,hid=self.paused(review='worker'); self.back(key,hid); t=_t(tid); self.assertEqual((t['status'],t['note'][:72],t['tries'],len(self.alerts)),('needs_you','Stopped, because it went in circles and nobody answered in time: ran `np',0,1))
  with self.assertRaisesRegex(ValueError,'no longer waits'): store.circle_answer(tid,'on')
 def test_an_answer_that_came_too_late_does_not_make_half_work_whole(self):
  tid,key,hid=self.paused(); store.circle_answer(tid,'on'); self.back(key,hid); self.assertEqual(self.db(tid),'needs_you'); self.assertEqual(_t(tid)['result'],'I tried the test again.'+STOPPED)
 def test_finished_work_whose_last_word_was_lost_is_finished(self):
  def end(tid,key,hid):
   self.back(key,hid,'All done, tests pass.'); t=_t(tid); self.assertEqual((t['status'],t['result'],self.state(hid)),('review','All done, tests pass.','over'),t['note'])
  tid,key,hid,_=self.out(review='worker'); self.seen(key,hid,times=9,ask=True); self.assertEqual(self.state(hid),'pausing'); end(tid,key,hid); self.assertIn('ended by itself before it could be paused',self.said(tid)); self.assertEqual(self.alerts,[])
  tid,key,hid=self.paused(); store.circle_answer(tid,'on'); self.steers(key,hid); end(tid,key,hid)
  tid,key,hid=self.paused(); store.circle_answer(tid,'note','Read cart.js first.'); self.steers(key,hid); end(tid,key,hid)
  tid,key,hid,_=self.out(); self.seen(key,hid,times=9,ask=True); ref=self.staged(hid); merged=[]
  with unittest.mock.patch.object(_board,'_merge',side_effect=lambda *a,**k: merged.append(a) or 0): self.back(key,hid,'All done, tests pass.')
  self.assertEqual((self.db(tid),self.state(hid),len(merged)),('underway','over',1)); self.assertEqual(_x('SELECT state FROM change_proposals WHERE id=?',ref)[0]['state'],'open')   # its change goes the way of any finished work
 def test_half_work_of_such_a_run_is_not_finished(self):
  for text in ('As far as I got.'+STOPPED,'Staged prop_1 for approval.\nOpenCode worker_x from revision 3\nStopped because it went in circles, so this change may be unfinished. Nothing checked or reviewed it.\n\nAs far as I got.','x'*100+'\n\n[reply cut at 100000 characters]'):
   for answered in (False,True):
    if answered: tid,key,hid=self.paused(); store.circle_answer(tid,'on')
    else: tid,key,hid,_=self.out(); self.seen(key,hid,times=9,ask=True)
    self.back(key,hid,text); self.assertEqual((self.db(tid),self.state(hid)),('needs_you','stopped'))
 def test_the_words_a_client_sends_are_the_ones_looked_for(self):
  words=(ROOT/'client'/'aihubclient'/'run_cost.py').read_text(encoding='utf-8')+(ROOT/'client'/'aihubclient'/'project_worker.py').read_text(encoding='utf-8'); 
  for said in ('AI Hub stopped this run because it went in circles','\\nStopped because it went in circles',"'Stopped because it went in circles' if live.circled"): self.assertIn(said,words); self.assertRegex(said,ci.CIRCLE_SAID)
 def test_a_run_that_cannot_be_paused_is_stopped(self):
  tid,key,hid,_=self.out(review='worker'); self.seen(key,hid,ask=True); got=self.acted(key,hid,'failed','docker compose pause failed'); self.assertEqual([(s['kind'],s['text']) for s in got['steers']],[('wrap','circle')]); self.assertEqual(self.alerts,[]); self.acted(key,hid); self.back(key,hid)
  t=_t(tid); self.assertEqual((t['status'],len(self.alerts)),('needs_you',1)); self.assertIn('cannot be paused there, so it is stopped: docker compose pause failed',self.said(tid)); self.assertNotIn('nobody answered',t['note'])
 def test_a_run_that_was_over_before_it_heard_is_finished_work(self):
  tid,key,hid,_=self.out(); self.assertEqual(self.live(key,hid,state='ended',circle=dict(SEEN,ask=True))['steers'],[]); self.back(key,hid,'Done.'); self.assertEqual(_t(tid)['status'],'done')
  tid,key,hid,_=self.out(); self.seen(key,hid,ask=True); self.acted(key,hid,'failed','The agent had already finished its run',state='ended'); self.back(key,hid,'Done.'); self.assertEqual((_t(tid)['status'],self.alerts,len(_x('SELECT * FROM board_steers'))),('done',[],1))
  tid,key,hid=self.paused(); store.circle_answer(tid,'stop'); self.steers(key,hid); self.acted(key,hid,'failed','The agent had already finished its run'); self.back(key,hid,'Done.'); self.assertEqual(_t(tid)['status'],'done')
 def test_a_computer_that_went_away_while_it_was_paused(self):
  store.board_settings_set(lease_minutes=3); self.addCleanup(store.board_settings_set,lease_minutes=0); self.crew(review='off'); tid=self.task(None); store.board_tick(); hid=_t(tid)['handoff']; key=next(k for k,w in self.offers() if w['id']==hid); store.prompt_handoff_claim(key,hid,lease=False); _x('UPDATE prompt_handoffs SET lease_until=? WHERE id=?',int(time.time())+180,hid)
  self.seen(key,hid,ask=True); self.acted(key,hid,state='paused'); _x('UPDATE board_live SET updated=? WHERE handoff=?',time.time()-900,hid); self.assertTrue(_t(tid)['circle']['away']); store.circle_answer(tid,'on'); _x('UPDATE prompt_handoffs SET lease_until=? WHERE id=?',int(time.time())-5,hid); store.board_tick(); t=_t(tid)
  self.assertEqual((t['status'],t['tries'],self.offers()),('needs_you',0,[])); self.assertIn('its computer was not heard of any more while it waited for you',t['note'])
 def test_a_run_that_failed_while_it_waited(self):
  tid,key,hid=self.paused(); self.back(key,hid,'Killed by the system',True); self.assertIn('its run failed while it waited for you: Killed',_t(tid)['note']); self.assertEqual((self.db(tid),self.offers()),('needs_you',[]))
 def test_a_hub_that_started_again_while_it_was_paused(self):
  tid,key,hid=self.paused(); code="import json,sys,store; t=store.board_task_get('web',sys.argv[1]); store.circle_answer(sys.argv[1],'on'); print(json.dumps([t['status'],t['circle']['says']]))"
  p=subprocess.run([sys.executable,'-c',code,tid],cwd=ROOT,env=dict(os.environ,PYTHONPATH=os.pathsep.join([str(ROOT),os.environ.get('PYTHONPATH','')])),capture_output=True,text=True,timeout=120); self.assertEqual(p.returncode,0,p.stderr[-2000:]); self.assertEqual(json.loads(p.stdout.splitlines()[-1]),['needs_you','ran `npm test` 9 times with the same error'])
  self.assertEqual(self.steers(key,hid),[('resume','')]); self.acted(key,hid); self.assertEqual(self.state(hid),'on')
 def test_a_price_stop_at_the_same_time_wins(self):
  self.crew(review='off'); tid=self.task(2); key,hid,_=self.take(tid); self.seen(key,hid,ask=True); self.acted(key,hid,state='paused'); self.report(key,hid,2.3); self.assertEqual(self.steers(key,hid),[('wrap','price')])
  t=_t(tid); self.assertEqual(t['circle'],None)
  with self.assertRaisesRegex(ValueError,'no longer waits'): store.circle_answer(tid,'on')
  self.done(key,hid); self.assertIn('Stopped at about $2.30',_t(tid)['note'])
  tid=self.task(2); key,hid,_=self.take(tid); self.live(key,hid); self.report(key,hid,2.3,event='e2'); self.assertEqual([(s['kind'],s['text']) for s in self.seen(key,hid,ask=True)['steers']],[('wrap','price')])   # the other way round
  tid=self.task(5); key,hid,_=self.take(tid); self.report(key,hid,1.2,event='e3'); self.seen(key,hid,ask=True); self.acted(key,hid,state='paused'); self.assertEqual(_t(tid)['circle']['spent'],1.2)
 def test_a_person_s_own_pause_at_the_same_moment(self):
  tid,key,hid,_=self.out(); store.board_steer(tid,'pause'); got=self.seen(key,hid,ask=True); self.assertEqual([s['text'] for s in got['steers']],['','circle']); self.acted(key,hid,state='paused'); self.assertEqual((_t(tid)['status'],len(self.alerts)),('needs_you',1)); store.circle_answer(tid,'on'); self.assertEqual(self.steers(key,hid),[('resume','')])
 def test_answered_before_the_computer_paused(self):
  tid,key,hid,_=self.out(); self.seen(key,hid,ask=True); store.board_steer(tid,'resume'); self.assertEqual(self.state(hid),'going'); self.steers(key,hid); self.acted(key,hid); self.assertEqual((self.state(hid),self.alerts),('on',[]))

class CircleChoiceTests(_Circles):
 def setUp(self): super().setUp(); self.addCleanup(store.board_settings_set,circles='ask')
 def test_tell_and_off(self):
  self.assertEqual((store.board_settings()['circles'],store.board_settings()['choices']['circles']),('ask',('ask','tell','off'))); store.board_settings_set(circles='tell'); tid,key,hid,got=self.out(); self.assertEqual(got['circles'],'tell'); self.assertEqual(self.seen(key,hid,ask=True)['steers'],[]); self.assertEqual((_t(tid)['circle']['state'],self.alerts),('told',[]))
  self.back(key,hid,'Done.'); store.board_settings_set(circles='off'); tid,key,hid,got=self.out(); self.assertNotIn('circles',got); self.seen(key,hid,ask=True); self.assertIsNone(_t(tid)['circle'])
  with self.assertRaisesRegex(ValueError,'circles is one of'): store.board_settings_set(circles='yes')
 def test_changed_while_it_runs(self):
  tid,key,hid,_=self.out(); store.board_settings_set(circles='off'); self.assertEqual(self.seen(key,hid,ask=True)['steers'],[]); store.board_settings_set(circles='ask'); tid,key,hid=self.paused(); store.board_settings_set(circles='off'); store.circle_answer(tid,'on'); self.assertEqual(self.steers(key,hid),[('resume','')])

class CircleRightsTests(AdminBase):
 def test_an_owner_answers_and_nobody_else(self):
  from hubweb import operations as ops
  aud,_=self.make_admin('ci-aud-'+self.t,'auditor'); sec,_=self.make_admin('ci-sec-'+self.t,'security'); own,_=self.make_admin('ci-own-'+self.t,'owner'); plain=self.session('ci-pla-'+self.t); tid=store.board_task_add('Round '+self.t,'',kind='task')['id']
  self.addCleanup(lambda: [_x(q,tid) for q in ('DELETE FROM board_events WHERE task=?','DELETE FROM board_tasks WHERE id=?')]); r={n:self.me(t,'circle_answer',task=tid,how='on') for n,t in (('aud',aud),('sec',sec),('own',own),('plain',plain))}
  self.assertEqual({n:x.status_code for n,x in r.items()},dict(aud=403,sec=403,own=400,plain=400)); self.assertIn('no longer waits',r['own'].text); self.assertIn('circle_answer',ops.ADMIN); self.assertNotIn('circle_answer',ops.DEVICE); self.assertNotIn('circle_answer',ops.UNAUDITED)
  from hubstore import admins; self.assertIn('circle_answer',admins.ADMIN_ACTOR_OPS)

class CirclePageTests(unittest.TestCase):
 def test_the_script_and_the_guide_are_there(self):
  page=(ROOT/'static/index.html').read_text('utf-8'); self.assertLess(page.index('static/js/cost-stop.js'),page.index('static/js/circles.js')); self.assertNotIn('innerHTML',(ROOT/'static/js/circles.js').read_text('utf-8')); self.assertTrue((ROOT/'docs/going-in-circles.md').is_file())
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_portal_side(self):
  p=subprocess.run(['node',str(ROOT/'portal_tests'/'circles_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(p.returncode,0,p.stderr[-3000:]+p.stdout[-1000:])

@unittest.skipUnless(shutil.which('node'),'needs node')
class CircleLivePageTests(_Circles):
 """The real page scripts asking a real local server; this test is the computer."""
 def test_as_a_person_does_it(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app); self.addCleanup(store.board_settings_set,circles='ask')
  def page(step,**at):
   p=subprocess.run(['node',str(ROOT/'portal_tests'/'circles_live.js'),url,step,json.dumps(at)],capture_output=True,text=True,timeout=120); self.assertEqual(p.returncode,0,step+': '+p.stderr[-3500:]+p.stdout[-500:])
  tid,key,hid,_=self.out(); self.seen(key,hid); page('told',task=tid); self.seen(key,hid,times=9,ask=True); self.acted(key,hid,state='paused'); page('on',task=tid); self.assertEqual(self.steers(key,hid),[('resume','')]); self.acted(key,hid); self.assertEqual(self.state(hid),'on')
  tid,key,hid=self.paused(); page('note',task=tid); self.assertEqual(self.steers(key,hid),[('nudge','Look at the build file.')]); tid,key,hid=self.paused(); page('stop',task=tid); self.assertEqual(self.steers(key,hid),[('wrap','circle')]); tid,key,hid=self.paused(); page('review',task=tid); self.assertEqual(self.steers(key,hid),[('wrap','')])
  page('setting'); self.assertEqual(store.board_settings()['circles'],'tell')

@unittest.skipIf(sys.platform=='win32' or not shutil.which('claude') or os.environ.get('AIHUB_SKIP_REAL_CLAUDE'),'the real claude is not installed here')
class CircleRealRunTests(_Circles):
 """This hub over HTTP, the real client's receiver, and the real Claude Code with a stand-in for its API that reads the same missing file for ever: seen in its own transcript, paused,
 and after a Go on not asked again; the next one gets a stop."""
 def test_paused_then_on_then_stopped(self):
  import server
  from hub_tests import real_claude as rc
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app); tmp=Path(tempfile.mkdtemp()).resolve(); self.addCleanup(shutil.rmtree,tmp,True); home=tmp/'home'; conf=home/'.config'/'ai-hub'; conf.mkdir(parents=True)
  shutil.copytree(ROOT/'client',tmp/'client',ignore=shutil.ignore_patterns('__pycache__','tests'))
  for name,a,b in (('circles.py','EVERY = 5\n','EVERY = 1\n'),('task_live.py','FAST, SLOW, PIECE, HOLD = 2, 20,','FAST, SLOW, PIECE, HOLD = 1, 1,')): part=tmp/'client'/'aihubclient'/name; text=part.read_text('utf-8'); self.assertIn(a,text); part.write_text(text.replace(a,b),'utf-8')
  key=store.tokens_create('circle-'+self.t); self.addCleanup(store.tokens_revoke,key['id']); me=key['id']; went=[]; other=[]
  (conf/'config.json').write_text(json.dumps(dict(url=url,token=key['token']))); (conf/'agent.json').write_text(json.dumps(dict(projects={},tasks=dict(mode='ask'),alerts=dict(mode='off')))); rc.home(home,tmp,{})
  def script(d):
   went.append(len(d['messages'])); time.sleep(0.3)
   if other and other[0]<=0: return [dict(type='text',text='The whole work is done.')]
   if other: other[0]-=1
   return [dict(type='text',text='Let me look once more.'),dict(type='tool_use',id='toolu_%d'%time.time_ns(),name='Read',input=dict(file_path='/nowhere/missing.txt'))]
  api=rc.serve(script); self.addCleanup(api.shutdown); api.handle_error=lambda *a: None
  env=rc.env(home,api.server_address[1],os.path.dirname(shutil.which('claude'))+':/usr/local/bin:/usr/bin:/bin',PYTHONDONTWRITEBYTECODE='1',AIHUB_CONFIG=str(conf/'config.json'),ANTHROPIC_MODEL='claude-opus-4-6')
  self.client(me,'aihub-1.98.0'); store.board_agent_set(me,'worker','claude'); store.board_settings_set(review='off'); tid=self.task(None)
  log=open(tmp/'log','w+'); run=subprocess.Popen([sys.executable,str(tmp/'client'/'aihub.py'),'--config',str(conf/'config.json'),'agent','--interval','5'],cwd=str(home),env=env,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True)
  def stop():
   try: os.killpg(run.pid,signal.SIGTERM)
   except ProcessLookupError: pass
   run.wait(20); log.close()
  self.addCleanup(stop)
  def until(what,seconds=120):
   end=time.time()+seconds
   while time.time()<end:
    store.board_tick(); got=what()
    if got: return got
    time.sleep(0.3)
   self.fail('not in time: '+(tmp/'log').read_text()[-3000:]+json.dumps(_t(tid),default=str)[:3000])
  waits=lambda: _t(tid) if (_t(tid)['circle'] or {}).get('waits') else None
  d=until(waits); self.assertEqual(d['status'],'needs_you'); self.assertRegex(d['circle']['says'],r'^read `/nowhere/missing\.txt` \d+ times with the same error$'); time.sleep(1); n=len(went); time.sleep(3); self.assertLessEqual(len(went),n+1,'it stands still')
  other.append(6); store.circle_answer(tid,'on'); d=until(lambda: _t(tid) if _t(tid)['status']=='done' else None); self.assertIn('The whole work is done.',d['result']); self.assertEqual(len(self.alerts),1)
  other.clear(); tid=self.task(None); until(waits); store.circle_answer(tid,'stop'); d=until(lambda: _t(tid) if self.db(tid)=='needs_you' else None); self.assertIn('Let me look once more.',d['result']); self.assertIn('went in circles',d['result']); self.assertIn('Stopped, because it went in circles: read',d['note'])
