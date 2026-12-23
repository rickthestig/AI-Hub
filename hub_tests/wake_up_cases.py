"""Hub 1.258.0 and client aihub-1.97.0: a sleeping computer woken when work waits for it (hubstore/wake_up.py, hubweb/wake_ops.py, client/aihubclient/wake.py,
docs/other-computers.md): only between computers where a person switched it on, of one person, on one network; by itself only for work that counts, outside
the quiet hours and not for ever; and from the button to the signal and back with the real client. Every signal goes to a socket of the test."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import datetime, shutil, socket, subprocess, threading, time, unittest
from pathlib import Path
import store
from hubstore import access, hub_health as hh, wake_up as wu
from hubstore.policy import Forbidden
from hubweb import operations, sso_ops
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['WakeReportTests','WakeByHandTests','WakeByItselfTests','WakePeopleTests','WakeEndToEndTests','WakePageTests']
ROOT=Path(__file__).resolve().parents[1]
NET='192.168.7.0/24'; ASLEEP=3600
def sql(q,*a):
 with store.connect() as c: return [dict(r) for r in c.execute(q,a).fetchall()]
def run(q,*a):
 with store.connect() as c: c.execute(q,a)
def _clear():
 with store.connect() as c:
  for t in ('wake_cards','wake_rules','wake_tries'): c.execute(f'DELETE FROM {t}')
  c.execute("DELETE FROM tasks WHERE kind='wake'")
 wu._WU_LOOKED[0]=0.0; hh.hh_forget()

class _Wake(unittest.TestCase):
 who=('',)
 def setUp(self):
  single(); _clear(); self.addCleanup(_clear); self.t=tag(); self.n=0; self.p=store.create_project('Wake '+self.t,'x')['id']; self.addCleanup(lambda: store.project_delete(self.p,confirm=self.p))
 def pc(self,name,seen=0,net=NET,be_woken=True,send=True,user=None,report=True,**more):
  self.n+=1; k=store.tokens_create(f'{name} {self.t}',*([user] if user else []))['id']; self.addCleanup(self.drop,k)
  run('UPDATE tokens SET fingerprint=?,enrolled=?,last_seen=?,info=? WHERE id=?',(k+self.t+'0'*64)[:64],time.time(),time.time()-seen,json.dumps(dict(hostname=name)),k)
  if report: store.wake_report(k,dict(dict(be_woken=be_woken,send=send,net=net,card='eth0',link='cable',armed='yes',takes=['web'],**({'mac':f'02:00:00:00:{self.n:02x}:0f'} if be_woken else {})),**more))
  return k,'pc-'+k[:12]
 def second(self,k,name):
  """Another key on the same computer: a second client there, or the one after it was set up again."""
  n=store.tokens_create(f'{name} {self.t}')['id']; self.addCleanup(self.drop,n); r=sql('SELECT fingerprint,info FROM tokens WHERE id=?',k)[0]; run('UPDATE tokens SET fingerprint=?,info=?,enrolled=1,last_seen=? WHERE id=?',r['fingerprint'],r['info'],time.time(),n); return n
 def drop(self,k):
  run('DELETE FROM prompt_handoffs WHERE to_device IN (?,?)',k,'pc-'+k[:12]); run('DELETE FROM tasks WHERE target=?',k); store.tokens_revoke(k)
 def seen(self,k,ago): run('UPDATE tokens SET last_seen=? WHERE id=?',time.time()-ago,k)
 def view(self,pc,who=None): return next((x for x in wu.computer_wakes_of(who or self.who)['computers'] if x['pc']==pc),None)
 def ask(self,k):
  """What this computer's client gets when it asks for work: its wake tasks."""
  self.seen(k,0); return [t for t in store.tasks_claim(k) if t['kind']=='wake']
 def sent(self,k):
  [t]=self.ask(k); got=store.wake_target(k,t['name']); store.tasks_report(k,t['id'],'done','Signal sent'); return got
 def work(self,k,ago=600,**v): run('INSERT INTO tasks(id,project,target,kind,name,revision,status,created,created_by) VALUES(?,?,?,?,?,?,?,?,?)',v.get('id') or 'w'+tag(),v.get('project',self.p),k,v.get('kind','run'),v.get('name','x'),None,v.get('status','pending'),time.time()-ago,'web')
 def later(self,seconds):
  """Everything here happened this much earlier."""
  run('UPDATE wake_tries SET at=at-?,sent_at=sent_at-?,woke_at=woke_at-?',seconds,seconds,seconds)

class WakeReportTests(_Wake):
 def test_only_what_a_computer_says_and_nothing_when_it_says_no_more(self):
  a,pa=self.pc('laptop',report=False); self.assertEqual(wu.computer_wakes_of(('',))['computers'],[])
  store.wake_report(a,dict(be_woken=True,send=False,net=NET,card='eth0 <b>'+'x'*60,link='odd',mac='02:00:00:00:00:0f',armed='maybe',extra='secret',takes=['Web','',5,'y'*500]))
  [r]=sql('SELECT * FROM wake_cards'); self.assertNotIn('secret',r['data']); d=json.loads(r['data']); self.assertEqual((d['link'],d['armed'],d['mac'],len(d['card'])),('','','02:00:00:00:00:0f',41)); self.assertEqual((d['takes'][0],len(d['takes'])),('web',2)); self.assertLess(len(d['takes'][1]),130)
  v=self.view(pa); self.assertEqual((v['card']['ends'],v['can_be_woken'],v['sends'],v['awake']),('00:0f',True,False,True)); self.assertNotIn('02:00:00',json.dumps(wu.computer_wakes_of(('',))))
  wu.computer_wake_set_of(('',),pa,True,'','','UTC',''); store.wake_report(a,{}); self.assertEqual((sql('SELECT * FROM wake_cards'),sql('SELECT * FROM wake_rules'),wu.computer_wakes_of(('',))['computers']),([],[],[]))
 def test_what_is_no_report(self):
  a,_=self.pc('laptop',report=False); ok=dict(be_woken=True,send=True,net=NET,mac='02:00:00:00:00:0f')
  for bad in (None,[],dict(ok,mac='ff:ff:ff:ff:ff:ff'),dict(ok,mac='01:00:5e:00:00:01'),dict(ok,mac='00:00:00:00:00:00'),dict(ok,mac='02:00'),dict(ok,mac=5),dict(ok,mac=None),dict(ok,net='192.168.7.5/24'),dict(ok,net='0.0.0.0/0'),dict(ok,net='192.168.7.5/32'),dict(ok,net='127.0.0.0/8'),dict(ok,net=None),dict(ok,net='fe80::/64')):
   with self.assertRaises(ValueError): store.wake_report(a,bad)
  self.assertEqual(store.wake_report(a,dict(ok,be_woken='true',send=1)),dict(kept=False)); self.assertEqual(sql('SELECT * FROM wake_cards'),[])
  with self.assertRaises(Forbidden): store.wake_report('web',ok)
 def test_off_ends_it_for_the_whole_computer(self):
  a,pa=self.pc('laptop',seen=ASLEEP); s,_=self.pc('server'); new=self.second(a,'laptop new'); wu.computer_wake_set_of(('',),pa,True,'','','UTC',''); self.work(a); self.work(new); tell=lambda k,**v: store.wake_report(k,dict(dict(be_woken=True,send=True,net=NET,card='eth0',link='cable',mac='02:00:00:00:00:0f'),**v))
  self.assertEqual(store.wake_report(new,{}),dict(kept=False)); self.assertEqual((self.view(pa),sql('SELECT * FROM wake_rules')),(None,[])); self.assertNotIn('02:00:00:00:01',json.dumps(sql('SELECT * FROM wake_cards'))); self.seen(new,ASLEEP); self.seen(s,0); self.assertEqual(wu.wake_up_sweep(),[])   # the key it had before is still there, and keeps nothing on
  self.assertEqual(tell(a),dict(kept=False,off=True)); self.assertIsNone(self.view(pa))   # nor does a second client that says every day what it said
  self.assertEqual(tell(a,asked=True),dict(kept=True)); self.assertTrue(self.view(pa)['can_be_woken']); self.assertEqual(tell(new),dict(kept=True))   # a person's word there does, and a client nobody switched off says it again after a new key
  tell(new,asked=True,be_woken=False); v=self.view(pa); self.assertEqual((v['can_be_woken'],v['sends']),(False,True)); self.assertEqual(tell(a),dict(kept=False,off=True)); self.assertNotIn('asked',json.dumps(sql('SELECT data FROM wake_cards')))
 def test_only_send_takes_the_choice_along(self):
  a,pa=self.pc('laptop'); wu.computer_wake_set_of(('',),pa,True,'','','UTC',''); store.wake_report(a,dict(send=True,be_woken=True,net=NET,mac='02:00:00:00:00:0f')); self.assertEqual(len(sql('SELECT * FROM wake_rules')),1)
  store.wake_report(a,dict(send=True,be_woken=False,net=NET)); self.assertEqual(sql('SELECT * FROM wake_rules'),[]); self.assertEqual(self.view(pa)['can_be_woken'],False)
 def test_a_card_nobody_repeats_any_more(self):
  a,pa=self.pc('laptop',seen=0); wu.computer_wake_set_of(('',),pa,True,'','','UTC',''); run('UPDATE wake_cards SET at=at-?',30*86400); self.seen(a,29*86400); now=time.time(); self.assertIsNotNone(self.view(pa)); wu.wake_up_sweep(now); self.assertEqual([r['stale'] for r in sql('SELECT stale FROM wake_cards')],[None])   # it slept for a month: nothing was missed
  self.seen(a,0); self.assertIsNone(self.view(pa)); wu.wake_up_sweep(now); self.assertEqual(len(sql('SELECT * FROM wake_rules')),1); self.assertIsNotNone(sql('SELECT stale FROM wake_cards')[0]['stale'])   # just awake: it does not count, and is not thrown away before that computer had time to say it
  run('UPDATE tokens SET last_seen=? WHERE id=?',now+wu.WU_GONE-60,a); wu.wake_up_sweep(now+wu.WU_GONE-60); self.assertEqual(len(sql('SELECT * FROM wake_cards')),1)
  run('UPDATE tokens SET last_seen=? WHERE id=?',now+wu.WU_GONE+60,a); wu.wake_up_sweep(now+wu.WU_GONE+60); self.assertEqual((sql('SELECT * FROM wake_cards'),sql('SELECT * FROM wake_rules')),([],[]))
 def test_unbinding_a_key_takes_the_address(self):
  a,pa=self.pc('laptop'); wu.computer_wake_set_of(('',),pa,True,'','','UTC',''); store.device_unbind(a); self.assertEqual((sql('SELECT * FROM wake_cards'),sql('SELECT * FROM wake_rules')),([],[]))
 def test_a_revoked_key_and_a_key_on_another_computer_leave_nothing(self):
  a,pa=self.pc('laptop',seen=ASLEEP); b,_=self.pc('server'); run('UPDATE tokens SET fingerprint=? WHERE id=?','9'*64,a); self.assertIsNone(self.view(pa)); self.assertIsNone(self.view('pc-'+'9'*12))   # unbound and paired with a new computer: the old one's address wakes nothing
  store.tokens_revoke(b); self.assertEqual([r['device'] for r in sql('SELECT device FROM wake_cards')],[a]); store.tokens_revoke(a); self.assertEqual(sql('SELECT * FROM wake_cards'),[])

class WakeByHandTests(_Wake):
 def test_from_the_press_to_awake(self):
  a,pa=self.pc('laptop',seen=ASLEEP); b,_=self.pc('server',be_woken=False)
  t=wu.computer_wake_of(('',),pa,'Ann'); self.assertEqual((t['state'],t['via'],t['name'],t['by']),('asked','server','laptop','Ann')); self.assertEqual(wu.computer_wake_of(('',),pa,'')['id'],t['id'])   # pressed twice is once
  [task]=sql("SELECT * FROM tasks WHERE kind='wake'"); self.assertEqual((task['target'],task['name'],task['project']),(b,t['id'],'')); self.assertNotIn('02:00',json.dumps(task))   # the task holds no address
  with self.assertRaises(ValueError): store.wake_target(b,t['id'])   # not before it holds the task
  got=self.sent(b); self.assertEqual(got,dict(mac='02:00:00:00:01:0f',net=NET)); self.assertEqual(self.view(pa)['last']['state'],'sent')
  with self.assertRaises(ValueError): store.wake_target(b,t['id'])   # once
  self.later(50); self.seen(a,2); v=self.view(pa); self.assertEqual((v['last']['state'],v['awake']),('awake',True)); self.assertAlmostEqual(v['last']['took'],48,delta=3)
  with self.assertRaisesRegex(ValueError,'is awake'): wu.computer_wake_of(('',),pa,'')
 def test_no_answer_and_a_sender_that_does_not_take_it(self):
  a,pa=self.pc('laptop',seen=ASLEEP); b,_=self.pc('server'); wu.computer_wake_of(('',),pa,''); self.sent(b); self.later(wu.WU_ANSWER+5); self.assertEqual(self.view(pa)['last']['state'],'no_answer')
  wu.computer_wake_of(('',),pa,''); self.later(wu.WU_TAKE+5); last=self.view(pa)['last']; self.assertEqual((last['state'],last['note']),('failed','server did not take the request')); self.assertEqual(self.ask(b),[])   # withdrawn: no signal goes out late
  wu.computer_wake_of(('',),pa,''); [t]=self.ask(b); store.tasks_report(b,t['id'],'skipped','This computer sends no wake signals'); self.assertEqual(self.view(pa)['last']['note'],'This computer sends no wake signals')
  wu.computer_wake_of(('',),pa,''); [t]=self.ask(b); store.tasks_report(b,t['id'],'failed','No card'); self.assertEqual(self.view(pa)['last']['state'],'failed')
 def test_who_sends(self):
  a,pa=self.pc('laptop',seen=ASLEEP)
  def none(words):
   with self.assertRaisesRegex(ValueError,words): wu.computer_wake_of(('',),pa,'')
   self.assertRegex(self.view(pa)['why'],words)
  none('No other computer of yours on its network'); self.pc('elsewhere',net='10.0.0.0/8'); self.pc('quiet',send=False); self.pc('old',report=False); none('No other computer of yours')   # another network, one that may only be woken, an older client that says nothing
  b,_=self.pc('server',seen=ASLEEP); none('is on now: server')
  self.seen(b,30); c,_=self.pc('desk'); self.assertEqual(self.view(pa)['via'],['desk','server']); wu.computer_wake_of(('',),pa,''); self.sent(c); self.later(wu.WU_ANSWER+5); self.assertEqual(self.view(pa)['via'],['server','desk'])   # one that just failed goes last
  wu.computer_wake_of(('',),pa,''); self.sent(b); self.later(10); self.seen(a,1); self.view(pa); self.seen(a,ASLEEP); self.later(ASLEEP+600); self.seen(c,0); self.seen(b,60); self.assertEqual(self.view(pa)['via'],['server','desk'])   # the one that did it last goes first
  with self.assertRaisesRegex(ValueError,'aihub.py wake on'): wu.computer_wake_of(('',),'pc-nothing','')
 def test_a_sender_whose_receiver_is_an_older_client(self):
  a,pa=self.pc('laptop',seen=ASLEEP); b,_=self.pc('server'); wu.computer_wake_of(('',),pa,''); [t]=self.ask(b); store.tasks_report(b,t['id'],'skipped','This device has no local folder for the project (agent.json)'); self.assertRegex(self.view(pa)['last']['note'],'^server still runs an older AI Hub client')
  run('UPDATE tokens SET info=? WHERE id=?',json.dumps(dict(hostname='server',client='aihub-1.96.0')),b)   # Windows after an update: the command is new, and what runs is not
  with self.assertRaisesRegex(ValueError,'server still runs an older AI Hub client: start its receiver again'): wu.computer_wake_of(('',),pa,'')
  self.assertEqual(self.view(pa)['via'],[]); run('UPDATE tokens SET info=? WHERE id=?',json.dumps(dict(hostname='server',client='aihub-1.97.0')),b); self.assertEqual(self.view(pa)['via'],['server'])
 def test_ask_me_needs_no_hours(self):
  a,pa=self.pc('laptop'); wu.computer_wake_set_of(('',),pa,True,'21:00','06:00','Europe/Berlin','')
  for hours in (('','06:00'),('21:00',''),('','')):
   r=wu.computer_wake_set_of(('',),pa,False,*hours,'UTC',''); self.assertEqual((r['by_itself'],r['quiet_from'],r['quiet_to'],r['tz']),(False,'21:00','06:00','Europe/Berlin'))
  with self.assertRaises(ValueError): wu.computer_wake_set_of(('',),pa,True,'','06:00','UTC','')
 def test_the_stop_switch_and_a_restricted_receiver(self):
  a,pa=self.pc('laptop',seen=ASLEEP); b,_=self.pc('server'); store.agents_stop(); self.addCleanup(store.agents_resume)
  with self.assertRaisesRegex(ValueError,'stop switch'): wu.computer_wake_of(('',),pa,'')
  store.agents_resume(); store.device_restrict(b,True); wu.computer_wake_of(('',),pa,''); self.sent(b)
 def test_what_is_wrong_has_the_button(self):
  a,pa=self.pc('laptop',seen=3*86400); self.work(a,ago=2*86400); p=lambda: next((x for x in store.health_view(True)['problems'] if x['id']=='work-waits:'+pa),None)
  self.assertEqual(p()['fix']['label'],'Wake it'); self.assertEqual(store.health_fix_op('work-waits:'+pa),'computer_wake'); self.assertEqual(store.health_fix('work-waits:'+pa)['state'],'wrong')   # nobody can send: it says why
  b,_=self.pc('server'); r=store.health_fix('work-waits:'+pa); self.assertEqual((r['state'],r['text']),('asked','server is asked to wake laptop. This can take a few minutes.')); self.sent(b); self.seen(a,0); self.assertIsNone(p())
  self.addCleanup(run,'DELETE FROM hh_asked'); x,px=self.pc('plain',seen=3*86400,report=False); self.work(x,ago=2*86400); q=next(z for z in store.health_view(True)['problems'] if z['id']=='work-waits:'+px); self.assertIsNone(q['fix'])

class WakeByItselfTests(_Wake):
 def setUp(self): super().setUp(); self.a,self.pa=self.pc('laptop',seen=ASLEEP); self.b,_=self.pc('server')
 def on(self,a='',b='',tz='UTC'): return wu.computer_wake_set_of(('',),self.pa,True,a,b,tz,'')
 def sweep(self): wu._WU_LOOKED[0]=0.0; self.seen(self.b,0); return wu.wake_up_sweep()
 def test_off_until_chosen_and_only_for_work_that_waits(self):
  self.work(self.a); self.assertEqual(self.sweep(),[]); self.assertFalse(self.view(self.pa)['rule']['by_itself']); self.on(); self.assertEqual(len(self.sweep()),1); self.assertEqual(self.sweep(),[]); self.assertTrue(self.view(self.pa)['last']['by_itself'])
 def test_what_counts_as_work(self):
  self.on()
  for kw in (dict(kind='sync',name=''),dict(kind='update',project='',name=''),dict(kind='usage_backfill',project=''),dict(ago=60),dict(status='held'),dict(status='running')):
   self.work(self.a,**kw); self.assertEqual(self.sweep(),[],kw); run('DELETE FROM tasks WHERE target=?',self.a)
  q=store.prompt_new('web','Do it',self.pa)['id']; self.assertEqual(self.sweep(),[]); run('UPDATE prompt_handoffs SET created=created-300,background=1 WHERE id=?',q); self.assertEqual(self.sweep(),[])   # board work goes to computers that are awake
  run('UPDATE prompt_handoffs SET background=0 WHERE id=?',q); self.assertEqual(len(self.sweep()),1)
 def test_a_quick_task_only_where_it_runs_without_a_question(self):
  self.on(); q=store.prompt_new('web','Do it',self.pa)['id']; run('UPDATE prompt_handoffs SET created=created-300 WHERE id=?',q)
  def takes(*names): d=json.loads(sql('SELECT data FROM wake_cards WHERE device=?',self.a)[0]['data']); d['takes']=list(names); run('UPDATE wake_cards SET data=? WHERE device=?',json.dumps(d),self.a)
  for names in ((),('desk',)): takes(*names); self.assertEqual(self.sweep(),[],names)   # it asks, and nobody is there; or it runs only what another computer sends
  takes(); self.assertTrue(self.view(self.pa)['asks']); self.assertEqual(wu.computer_wake_of(('',),self.pa,'')['state'],'asked'); run('DELETE FROM wake_tries')   # the button does not mind
  store.inbox_set(self.a,'own'); self.addCleanup(store.inbox_set,self.a,'anyone'); c,_=self.pc('desk',seen=0); run('UPDATE prompt_handoffs SET from_device=? WHERE id=?',c,q); takes('*'); self.assertEqual(self.sweep(),[]); store.inbox_set(self.a,'anyone')   # its inbox takes nothing from that sender
  for names in (('web portal',),('web',)): takes(*names); self.assertEqual(self.sweep(),[],names)
  takes(f'desk {self.t}'.casefold()); self.assertFalse(self.view(self.pa)['asks']); self.assertEqual(len(self.sweep()),1)
 def test_what_it_had_a_chance_to_take_wakes_it_no_more(self):
  self.on(); q=store.prompt_new('web','Do it',self.pa)['id']; run('UPDATE prompt_handoffs SET created=created-1000 WHERE id=?',q); self.work(self.a,ago=1000); self.assertEqual(len(self.sweep()),1); self.sent(self.b); self.seen(self.a,0); self.assertEqual(self.view(self.pa)['last']['state'],'awake')
  self.later(4000); self.seen(self.a,400); self.assertEqual(self.sweep(),[]); self.later(86400); self.assertEqual(self.sweep(),[])   # it was awake and left both: not for them again, today or tomorrow
  self.work(self.a,ago=200); self.assertEqual(len(self.sweep()),1)   # something new
 def test_what_its_key_may_not_take(self):
  self.on(); self.work(self.a); store.device_restrict(self.a,True); run('DELETE FROM grants WHERE device=?',self.a); self.assertEqual(self.sweep(),[]); store.device_restrict(self.a,False)
  run("INSERT INTO guardrail_rules(subject,paused,updated) VALUES(?,1,0)",self.a); self.addCleanup(run,'DELETE FROM guardrail_rules WHERE subject=?',self.a); self.assertEqual(self.sweep(),[]); run('DELETE FROM guardrail_rules WHERE subject=?',self.a)
  old=self.second(self.a,'old'); run('UPDATE tokens SET expires=? WHERE id=?',time.time()-1,old); self.seen(old,ASLEEP); run('UPDATE tasks SET target=? WHERE target=?',old,self.a); self.assertEqual(self.sweep(),[]); run('UPDATE tasks SET target=? WHERE target=?',self.a,old); self.assertEqual(len(self.sweep()),1)
 def test_requests_that_sent_nothing_are_not_the_three_signals(self):
  self.seen(self.a,5*86400); self.on(); self.work(self.a,ago=5000)
  for n in range(6):
   self.assertEqual(len(self.sweep()),1,n); [t]=self.ask(self.b); store.tasks_report(self.b,t['id'],'failed','No card'); self.later(310)
  self.assertEqual(self.sweep(),[]); p=next(x for x in store.health_view(True)['problems'] if x['id']=='wake-failed:'+self.pa); self.assertIn('0 signals sent',p['detail']); self.assertIn('No card',p['detail'])   # six a day, and it says so
 def test_a_scheduled_test_gets_its_computer_up(self):
  from hubstore import maint_tests as mt
  run('INSERT INTO grants(device,project) VALUES(?,?)',self.a,self.p); self.addCleanup(run,'DELETE FROM grants WHERE device=?',self.a)
  def pick():
   with store.connect() as c: return mt._pick_host(c,dict(hosts=[self.a],project=self.p),time.time())
  self.assertIsNone(pick()[0]); self.on(); self.seen(self.b,0); host,why=pick(); self.assertEqual(host,self.a); self.assertIn('the hub wakes it for this',why); self.work(self.a,kind='maint_test',ago=130); self.assertEqual(len(self.sweep()),1)
  run('DELETE FROM wake_tries'); hour=datetime.datetime.now(datetime.timezone.utc); self.on(*((hour+datetime.timedelta(hours=h)).strftime('%H:%M') for h in (-2,2))); self.assertIsNone(pick()[0]); self.on(); store.agents_stop(); self.addCleanup(store.agents_resume); self.assertIsNone(pick()[0]); store.agents_resume()
  self.seen(self.b,ASLEEP); self.assertIsNone(pick()[0])   # nobody there to send: missed, as before
 def test_a_paused_project_and_the_stop_switch_wait(self):
  self.on(); self.work(self.a); store.control_pause(self.p); self.addCleanup(run,'DELETE FROM ac_policies WHERE project=?',self.p); self.assertEqual(self.sweep(),[]); store.control_resume(self.p); store.agents_stop(); self.addCleanup(store.agents_resume); self.assertEqual(self.sweep(),[]); store.agents_resume(); self.assertEqual(len(self.sweep()),1)
 def test_three_tries_then_not_before_it_was_awake_or_somebody_pressed(self):
  self.seen(self.a,5*86400); self.on(); self.work(self.a,ago=5000)
  for n in range(3):
   self.assertEqual(len(self.sweep()),1,n); self.sent(self.b); self.later(200); self.assertEqual(self.sweep(),[]); self.later(110)
  self.assertEqual(self.sweep(),[]); self.later(2*86400); self.assertEqual(self.sweep(),[])   # nor the next day, nor after the hub started again
 def test_after_three_it_is_said_once_and_a_press_starts_again(self):
  self.seen(self.a,ASLEEP+2000); self.on(); self.work(self.a,ago=5000)
  for _ in range(3): self.sweep(); self.sent(self.b); self.later(310); self.seen(self.a,ASLEEP+2000)
  self.assertEqual(self.sweep(),[]); find=lambda: next((x for x in store.health_view(True)['problems'] if x['id']=='wake-failed:'+self.pa),None); p=find(); self.assertEqual(p['title'],'laptop did not wake up'); self.assertIn('3 signals sent',p['detail']); self.assertIn('Wake on LAN',p['steps']); self.assertEqual(p['fix']['label'],'Wake it')
  run("UPDATE tasks SET status='done' WHERE target=?",self.a); hh.hh_forget(); self.assertIsNone(find()); run("UPDATE tasks SET status='pending' WHERE target=? AND kind='run'",self.a); hh.hh_forget(); self.assertIsNotNone(find())   # nothing waits, nothing is said
  wu.computer_wake_of(('',),self.pa,''); self.sent(self.b); self.later(310); self.assertEqual(len(self.sweep()),1)
  self.seen(self.a,0); self.assertIsNone(find()); self.assertEqual(self.sweep(),[])
 def test_six_a_day(self):
  self.on(); self.work(self.a)
  for n in range(6): run('INSERT INTO wake_tries(id,pc,via,task,by_itself,at,sent_at,woke_at,state) VALUES(?,?,?,?,1,?,?,?,?)',f'x{n}',self.pa,self.b,'t',time.time()-20000-n*600,time.time()-20000,time.time()-20000,'awake')
  self.assertEqual(self.sweep(),[]); self.later(86400); self.assertEqual(len(self.sweep()),1)
 def test_quiet_hours_over_midnight_and_a_clock_change(self):
  at=lambda *a: datetime.datetime(*a,tzinfo=datetime.timezone.utc).timestamp(); r=self.on('22:00','07:00','Europe/Berlin'); self.assertEqual((r['quiet_from'],r['quiet_to'],r['tz']),('22:00','07:00','Europe/Berlin'))
  for t,q in ((at(2027,1,10,20,59),False),(at(2027,1,10,21,0),True),(at(2027,1,11,5,59),True),(at(2027,1,11,6,0),False),(at(2027,3,28,4,59),True),(at(2027,3,28,5,0),False),(at(2027,7,1,20,0),True)): self.assertEqual(wu.wu_quiet(r,t),q,t)   # winter UTC+1, from Mar 28 UTC+2
  day=dict(quiet_from='09:00',quiet_to='17:00',tz='UTC'); self.assertTrue(wu.wu_quiet(day,at(2027,1,1,12))); self.assertFalse(wu.wu_quiet(day,at(2027,1,1,18))); self.assertFalse(wu.wu_quiet(dict(quiet_from='07:00',quiet_to='07:00',tz=''),at(2027,1,1,7)))
  now=datetime.datetime.now(datetime.timezone.utc); self.on((now-datetime.timedelta(hours=2)).strftime('%H:%M'),(now+datetime.timedelta(hours=2)).strftime('%H:%M')); self.work(self.a); self.assertEqual(self.sweep(),[]); self.on((now+datetime.timedelta(hours=2)).strftime('%H:%M'),(now+datetime.timedelta(hours=4)).strftime('%H:%M')); self.assertEqual(len(self.sweep()),1)
  for bad in (('25:00','07:00','UTC'),('22:00','','UTC'),('22:00','07:00','Nowhere/Land'),('22:00','07:00','bad!'),(5,'07:00','UTC')):
   with self.assertRaises(ValueError): self.on(*bad)
 def test_nobody_to_send_writes_nothing_down(self):
  self.on(); self.work(self.a); store.wake_report(self.b,{}); self.assertEqual(self.sweep(),[]); self.assertEqual(sql('SELECT * FROM wake_tries'),[])

class WakePeopleTests(AdminBase):
 pc=_Wake.pc; drop=_Wake.drop; seen=_Wake.seen; sent=_Wake.sent; ask=_Wake.ask
 def setUp(self): super().setUp(); _clear(); self.addCleanup(_clear); self.n=0
 def test_each_their_own_computers(self):
  ann,bob=(self.session(x+'-'+self.t) for x in ('ann','bob')); ua,ub=(self.person(x+'-'+self.t) for x in ('ann','bob')); own,own_u=self.make_admin('own-'+self.t,'owner'); aud,_=self.make_admin('aud-'+self.t,'auditor')
  a,pa=self.pc('annlap',seen=ASLEEP,user=ua); _,pb=self.pc('bobbox',user=ub); _,ph=self.pc('hubbox',seen=ASLEEP); _,po=self.pc('ownlap',seen=ASLEEP,user=own_u)
  names=lambda r: {x['name'] for x in r['computers']}; self.assertEqual(names(self.me(ann,'me_computer_wakes').json()),{'annlap'}); self.assertEqual(names(self.admin('computer_wakes')),{'hubbox'}); self.assertEqual(names(self.me(own,'computer_wakes').json()),{'hubbox','ownlap'})
  r=self.me(ann,'me_computer_wake',id=pa); self.assertEqual(r.status_code,400); self.assertIn('No other computer of yours',r.json()['error'])   # Bob's is on the same network, and is Bob's
  for who,op,id in ((bob,'me_computer_wake',pa),(ann,'me_computer_wake',ph),(own,'computer_wake',pa)): self.assertEqual(self.me(who,op,id=id).status_code,400,op)
  self.assertEqual(self.me(bob,'me_computer_wake_set',id=pa,by_itself=True).status_code,400)
  for who in (aud,ann): self.assertIn(self.me(who,'computer_wake',id=ph).status_code,(400,403)); self.assertIn(self.me(who,'computer_wakes').status_code,(400,403))
  c,_=self.pc('annbox',user=ua,be_woken=False); r=self.me(ann,'me_computer_wake',id=pa); self.assertEqual(r.status_code,200,r.text); self.assertEqual(r.json()['via'],'annbox'); self.assertEqual(self.sent(c)['net'],NET); self.assertEqual(self.me(ann,'me_computer_wake_set',id=pa,by_itself=True,quiet_from='22:00',quiet_to='07:00',tz='Europe/Berlin').json()['by_itself'],True)
  ex=self.admin('person_export',user=ua)['content']; self.assertIn('computers_to_wake',ex); self.assertIn(pa,ex); self.assertNotIn(pb,ex); self.admin('person_offboard',id=ua,confirm=True); self.assertEqual([r for r in sql('SELECT * FROM wake_cards') if r['pc']==pa]+[r for r in sql('SELECT * FROM wake_rules') if r['pc']==pa],[])
 def test_wiring(self):
  self.assertLessEqual({'computer_wakes','computer_wake','computer_wake_set'},set(operations.ADMIN)); self.assertLessEqual({'wake_report','wake_target'},set(operations.DEVICE)); self.assertLessEqual({'wake_report','wake_target'},self.server.COMPUTER_ONLY); self.assertLessEqual({'me_computer_wakes'},access.READ_OPS&sso_ops.PERSON_READS)
  self.assertIn("('wake_up_sweep',",(ROOT/'hubweb'/'maintenance.py').read_text(encoding='utf-8'))

LAUNCH='''import json, sys
box=json.loads(sys.argv[1]); sys.path.insert(0,box['client']); sys.argv=['aihub.py','--config',box['config'],*sys.argv[2:]]
import aihub
from aihubclient import wake
from aihubclient import answers; answers._terminal=lambda: True; aihub.CLIENT='aihub-1.97.0'
aihub.fingerprint=lambda: box['fingerprint']; wake.card=lambda hub: dict(name='eth0',mac=box['mac'],address='127.0.0.1',net='127.0.0.0/8',broadcast=box['ear'],link='cable',armed='yes'); wake.PORT=box['port']; wake.can_hold=lambda: ''
aihub.main()
'''
@unittest.skipUnless(sys.platform.startswith('linux'),'a broadcast on the loopback network is heard on Linux')
class WakeEndToEndTests(_Wake):
 """The real client on two computers, a real server over HTTP, and an ear in place of the sleeping computer's network card."""
 def test_from_the_button_to_the_signal_and_back(self):
  import uvicorn, server
  async def remote(scope,receive,send):   # nginx's /remote/ -> /api/
   if scope['type']=='http' and scope['path'].startswith('/remote/'): p='/api/'+scope['path'][8:]; scope=dict(scope,path=p,raw_path=p.encode())
   await server.app(scope,receive,send)
  uv=uvicorn.Server(uvicorn.Config(remote,host='127.0.0.1',port=0,log_level='error',lifespan='off')); th=threading.Thread(target=uv.run,daemon=True); th.start(); self.addCleanup(th.join,10); self.addCleanup(setattr,uv,'should_exit',True)
  while not (uv.started and uv.servers and uv.servers[0].sockets): time.sleep(0.02)
  url=f"http://127.0.0.1:{uv.servers[0].sockets[0].getsockname()[1]}"; ear=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); self.addCleanup(ear.close); ear.bind(('127.255.255.255',0)); ear.settimeout(90)
  # a hub on loopback stands in for a home network here: that one network is let through, and nothing else changes
  p=unittest.mock.patch.object(wu.ipaddress.IPv4Network,'is_loopback',False); p.start(); self.addCleanup(p.stop)
  tmp=Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree,tmp,True); (tmp/'launch.py').write_text(LAUNCH); boxes={}
  for n,name in enumerate(('laptop','server'),1):
   key=store.tokens_create(f'{name} {self.t}'); self.addCleanup(self.drop,key['id']); home=tmp/name; conf=home/'.config'/'ai-hub'; conf.mkdir(parents=True); fp=(key['id']*4)[:64]
   (conf/'config.json').write_text(json.dumps(dict(url=url,token=key['token'],enrolled=1))); (conf/'agent.json').write_text(json.dumps(dict(projects={},tasks=dict(mode='auto',**{'from':['web']}),handoffs=dict(mode='off'),alerts=dict(mode='off'))))
   env={k:v for k,v in os.environ.items() if not k.startswith(('AIHUB','CLAUDE','CODEX','DISPLAY','DBUS','XDG','http','HTTP'))}; env.update(HOME=str(home),PATH='/usr/bin:/bin',PYTHONDONTWRITEBYTECODE='1',NO_PROXY='127.0.0.1')
   boxes[name]=dict(id=key['id'],pc='pc-'+fp[:12],env=env,home=home,box=json.dumps(dict(client=str(ROOT/'client'),config=str(conf/'config.json'),fingerprint=fp,mac=f'02:00:00:00:00:0{n}',ear='127.255.255.255',port=ear.getsockname()[1])))
  def client(name,*argv,**kw): b=boxes[name]; return dict(args=[sys.executable,str(tmp/'launch.py'),b['box'],*argv],cwd=str(b['home']),env=b['env'],**kw)
  def do(name,*argv):
   r=subprocess.run(**client(name,*argv,capture_output=True,text=True,timeout=120)); self.assertEqual(r.returncode,0,r.stdout+r.stderr); return r.stdout+r.stderr
  lap,srv=boxes['laptop'],boxes['server']; self.assertIn('Waking is off here',do('laptop','wake','status')); do('laptop','agent','--once'); self.assertEqual(sql('SELECT * FROM wake_cards'),[])   # nothing is said before somebody switches it on
  self.assertIn('The hub knows it now',do('laptop','wake','on')); self.assertIn('The hub knows it now',do('server','wake','on','--only','send')); self.assertNotIn('02:00',next(r['data'] for r in sql('SELECT * FROM wake_cards') if r['device']==srv['id']))
  log=open(tmp/'log','w+'); going=subprocess.Popen(**client('server','agent','--interval','5',stdout=log,stderr=subprocess.STDOUT,start_new_session=True))
  def stop():
   if going.poll() is None: going.terminate()
   going.wait(20); log.close()
  self.addCleanup(stop); self.seen(lap['id'],ASLEEP); self.view(lap['pc'])
  def rpc(op,**a):
   import http.client; h=http.client.HTTPConnection('127.0.0.1',uv.servers[0].sockets[0].getsockname()[1],timeout=30); h.request('POST','/api/rpc',json.dumps(dict(op=op,args=a)),{'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test','Content-Type':'application/json'}); r=h.getresponse(); out=json.loads(r.read()); h.close(); self.assertEqual(r.status,200,out); return out
  def heard():
   try: got=ear.recvfrom(500)[0]
   except OSError: log.flush(); self.fail('no signal: '+(tmp/'log').read_text()[-3000:])
   self.assertEqual(got,b'\xff'*6+bytes.fromhex('020000000001')*16)
   for _ in range(2): self.assertEqual(ear.recvfrom(500)[0],got)
  def until(state):
   for _ in range(600):
    x=next(x for x in rpc('computer_wakes')['computers'] if x['pc']==lap['pc'])
    if x['last']['state']==state: return x
    time.sleep(0.1)
   log.flush(); self.fail(f"waited for {state}: {x} "+(tmp/'log').read_text()[-3000:])
  for _ in range(300):   # the sender's first look
    if any(r['last_seen'] and time.time()-r['last_seen']<60 for r in sql('SELECT last_seen FROM tokens WHERE id=?',srv['id'])): break
    time.sleep(0.1)
  self.assertEqual(rpc('computer_wake',id=lap['pc'])['state'],'asked'); heard(); until('sent'); self.seen(lap['id'],ASLEEP); time.sleep(0.01); do('laptop','agent','--once'); self.assertGreaterEqual(until('awake')['last']['took'],0)
  # and by itself, for work that waits
  self.assertTrue(rpc('computer_wake_set',id=lap['pc'],by_itself=True)['by_itself']); self.seen(lap['id'],ASLEEP); self.later(ASLEEP+60); self.work(lap['id'],ago=300,name='later'); wu._WU_LOOKED[0]=0.0
  for _ in range(100):   # until the sender was seen lately enough
   if wu.wake_up_sweep(): break
   wu._WU_LOOKED[0]=0.0; time.sleep(0.2)
  heard(); until('sent'); do('laptop','agent','--once'); self.assertTrue(until('awake')['last']['by_itself'])
  self.assertIn('wakes it no more',do('laptop','wake','off')); self.assertEqual([r['device'] for r in sql('SELECT device FROM wake_cards')],[srv['id']]); self.assertNotIn(b'02:00',(tmp/'log').read_bytes())

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class WakePageTests(unittest.TestCase):
 def test_the_page(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'wake_up_test.js')],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stderr+r.stdout); self.assertIn('wake-up.js: ok',r.stdout)
