"""Hub 1.238.0: an alert that could not be sent is kept and sent again, a destination is paused only after days or a lasting refusal, and the
hub says so (hubstore/notify_retry.py). Nothing here reaches a real service: the function that posts is replaced, and time is given."""
from hub_tests.fixtures import *  # noqa: F401,F403
import subprocess, urllib.error
from hubstore import notify as _nt, notify_retry as _nr, notify_send as _ns
__all__=['NotifyRetryTests']
HOOK='https://discord.com/api/webhooks/123456789/SeCrEtWeBhOoKtOkEn-'
DAY=86400; ROOT=Path(__file__).resolve().parents[1]
def _clean():
 _ns.notify_flush(5); store.notify_configure(enabled=False)
 with store.connect() as c:
  for t in ('notify_targets','notify_person_targets','notify_waiting','notify_failing'): c.execute(f'DELETE FROM {t}')
  c.execute("DELETE FROM meta WHERE key LIKE 'alert:notify-%'")
 _ns._NT_SENT.clear(); _nt._nt_forget()
class NotifyRetryTests(unittest.TestCase):
 def setUp(self):
  _clean(); self.addCleanup(_clean); self.got=[]; self.tried=0; self.answer=lambda url: 204
  def post(url,data,headers):
   self.tried+=1; a=self.answer(url)
   if isinstance(a,Exception): raise a
   if a<300: self.got.append(json.loads(data)['content'])
   return a
  p=unittest.mock.patch.object(_ns,'_nt_post',post); p.start(); self.addCleanup(p.stop)
  store.notify_configure(enabled=True); self.tid=store.notify_webhook_add('discord',HOOK+'aaaa',name='Team')['id']; self.now=time.time()
 def down(self,url=''): return urllib.error.URLError('Network is unreachable')
 def alert(self,title,event='handoffs',**kw): self.assertTrue(store.notify_event(event,title,'Body of '+title,**kw)); self.assertTrue(_ns.notify_flush(5))
 def target(self,id=None): return next(t for t in store.notify_settings()['targets'] if t['id']==(id or self.tid))
 def look(self,after): store.notify_retry_tick(self.now+after); self.assertTrue(_ns.notify_flush(5)); return store.notify_retry(self.now+after)
 def mine(self): return [a for a in store.alerts() if a['id'].endswith(self.tid)]

 def test_a_short_outage_loses_no_alert_and_switches_nothing_off(self):
  self.answer=self.down
  for n in range(5): self.alert(f'Alert {n}')
  t=self.target(); self.assertEqual((t['enabled'],t['waiting'],self.tried),(True,5,1))   # one try for the dead line, not one for each alert
  self.assertIn('Network is unreachable',t['last_error']); self.assertGreater(t['next_try'],self.now)
  self.assertEqual(self.look(5),0); self.assertEqual(self.tried,1)   # not yet
  self.answer=lambda url: 204; self.assertEqual(self.look(60),1)
  [one]=self.got   # the five as one message
  self.assertIn('5 alerts could not reach you until now',one)
  for n in range(5): self.assertIn(f'Alert {n}',one)
  t=self.target(); self.assertEqual((t['enabled'],t['waiting'],t['failures'],t['last_error'],t['failing_since']),(True,0,0,'',None))
  self.alert('After'); self.assertIn('After',self.got[-1]); self.assertEqual(self.mine(),[])
 def test_429_and_5xx_wait_longer_each_time_and_a_few_go_one_by_one(self):
  self.answer=lambda url: 429; self.alert('One'); self.answer=lambda url: 503
  at,waits=0,[]
  for _ in range(6):
   nxt=self.target()['next_try']-self.now; waits.append(round(nxt-at)); at=nxt+1; self.look(at)
  self.assertEqual(sorted(waits),waits); self.assertGreater(waits[-1],20*waits[0]); self.assertEqual(self.tried,7)
  self.alert('Two'); self.answer=lambda url: 204; self.assertEqual(self.look(at+3600),2)
  self.assertIn('One',self.got[0]); self.assertIn('sent late',self.got[0]); self.assertIn('Two',self.got[1]); self.assertEqual(self.target()['waiting'],0)
 def test_what_waits_is_bounded_in_number_and_age_and_the_summary_counts_it(self):
  self.answer=self.down
  for n in range(_nr.NR_MOST+7): self.alert(f'N{n}') if n==0 else _ns.notify_deliver(_ns._nt_message('asking' if n==20 else 'handoffs',f'N{n}'))
  _ns._NT_SENT.clear()
  with store.connect() as c: kept=c.execute('SELECT count(*) FROM notify_waiting').fetchone()[0]
  self.assertLessEqual(kept,_nr.NR_MOST)
  with store.connect() as c:
   for n in range(60): _nr.nr_keep(c,self.tid,_ns._nt_message('handoffs',f'M{n}'),self.now)
   self.assertEqual(c.execute('SELECT count(*) FROM notify_waiting').fetchone()[0],_nr.NR_MOST)
  self.answer=lambda url: 204; self.look(60); self.assertEqual(len(self.got),1); self.assertIn('M59',self.got[0]); self.assertGreater(int(self.got[0].split()[0]),_nr.NR_MOST)
  self.answer=self.down; self.alert('Old'); store.notify_retry_tick(self.now+4*DAY); self.assertEqual(self.target()['waiting'],0)
 def test_it_goes_on_after_a_restart(self):
  self.answer=self.down; self.alert('Kept')
  code=("import json,sys,time,store; from hubstore import notify_send as ns; got=[]; ns._nt_post=lambda u,d,h: got.append(json.loads(d)['content']) or 204;"
        "store.notify_retry_tick(time.time()+60); ns.notify_flush(20); store.notify_retry(time.time()+60); print(json.dumps(got))")
  out=subprocess.run([sys.executable,'-c',code],cwd=ROOT,env=dict(os.environ,AI_BACKGROUND='0'),capture_output=True,text=True,timeout=120)
  self.assertEqual(out.returncode,0,out.stderr); self.assertIn('Kept',json.loads(out.stdout.strip().splitlines()[-1])[0]); self.assertEqual(self.target()['waiting'],0)
 def test_only_days_of_failing_pause_it_and_the_hub_says_so(self):
  other=store.notify_webhook_add('discord',HOOK+'bbbb',name='Other')['id']
  self.answer=lambda url: self.down() if url.endswith('aaaa') else 204
  self.alert('First'); self.assertEqual(self.mine(),[])
  with store.connect() as c: c.execute('UPDATE notify_failing SET since=since-3600')   # an hour of it
  [a]=self.mine(); self.assertTrue(a['id'].startswith('notify-failing:')); self.assertIn('do not reach Team',a['text']); self.assertIn('1 alert waits',a['text'])
  self.assertIn(a['text'],store.hub_status()['warnings']); self.assertNotIn(a['text'],store.alerts_tick())   # shown, not sent round
  self.look(2*DAY); self.assertTrue(self.target()['enabled'])   # long, but hardly tried: the hub itself was off
  self.look(2.5*DAY); self.alert('Second')
  with store.connect() as c: c.execute('UPDATE notify_failing SET tries=30,since=?',(self.now-DAY/2,))
  self.look(2.6*DAY); t=self.target(); self.assertFalse(t['enabled']); self.assertIn('could not be reached for 3 days',t['paused_why'])
  [a]=self.mine(); self.assertIn('Team gets no alerts: the hub paused it',a['text']); self.assertIn(a['text'],store.alerts_tick()); self.assertEqual(self.target(other)['enabled'],True)
  self.answer=lambda url: 204; self.got.clear(); store.notify_target_set(self.tid,enabled=True)   # Try again: what waits goes
  self.look(2.7*DAY); self.assertIn('Second',' '.join(self.got)); self.assertEqual(self.mine(),[]); self.assertIn('Resolved: alerts go to Team again',store.alerts_tick())
 def test_a_lasting_refusal_pauses_sooner_and_one_bad_answer_does_not(self):
  self.answer=lambda url: 401; self.alert('X'); self.look(60); self.assertTrue(self.target()['enabled'])
  for h in (1,2,3): self.look(h*3600)
  t=self.target(); self.assertFalse(t['enabled']); self.assertIn('its address was refused 5 times in a row (HTTP 401)',t['paused_why']); self.assertEqual(t['waiting'],1)
  store.notify_target_set(self.tid,enabled=False); self.assertEqual((self.target()['waiting'],self.mine()),(0,[]))   # their own pause: nothing to say
  store.notify_target_set(self.tid,enabled=True); self.answer=lambda url: 400; self.alert('Bad one')
  self.assertEqual((self.target()['enabled'],self.target()['waiting']),(True,0)); self.answer=lambda url: 204; self.alert('Good'); self.assertIn('Good',self.got[-1])
  self.answer=lambda url: 400
  for n in range(_ns.NT_FAIL_LIMIT): self.alert(f'B{n}')
  self.assertIn('did not take 5 alerts in a row',self.target()['paused_why'])
 def test_a_place_that_does_not_take_the_summary_gets_them_one_by_one(self):
  self.answer=self.down
  for n in range(12): self.alert(f'Alert {n:02}')
  self.assertEqual(self.target()['waiting'],12); real=_ns._nt_post
  def post(url,data,headers):   # no long messages, and one alert it never takes
   text=json.loads(data)['content']; self.answer=lambda url: 400 if 'could not reach you' in text or 'Alert 03' in text else 204
   return real(url,data,headers)
  with unittest.mock.patch.object(_ns,'_nt_post',post):
   self.tried=0; self.look(20); t=self.target(); self.assertEqual((self.tried,len(self.got),t['waiting'],t['dropped'],t['enabled']),(6,4,7,1,True))   # the summary and five of them: a few at a time
   self.look(25); self.assertEqual(self.tried,6)   # and a pause between
   for s in (40,60,80): self.look(s)
  self.assertEqual([g.split()[1] for g in self.got],[f'{n:02}' for n in range(12) if n!=3]); self.assertEqual(self.tried,13)
  t=self.target(); self.assertEqual((t['enabled'],t['waiting'],t['dropped'],t['failing_since']),(True,0,1,None))   # the page says that one was lost, and nothing else is
  self.alert('Later'); self.assertIn('Later',self.got[-1]); self.assertEqual((self.target()['dropped'],self.mine()),(1,[]))
  self.answer=self.down; self.alert("Out again"); self.answer=lambda url: 200; self.look(600); self.assertNotIn('2 alerts',self.got[-1]); self.assertIn('Out again',self.got[-1])   # the lost one is not counted a second time
  store.notify_target_set(self.tid,enabled=True); self.assertEqual(self.target()['dropped'],0)
 def test_a_place_that_takes_nothing_is_paused_with_the_rest_kept(self):
  self.answer=self.down
  for n in range(12): self.alert(f'Alert {n:02}')
  self.answer=lambda url: 400; self.look(20); t=self.target(); self.assertEqual((t['enabled'],t['waiting'],t['dropped']),(False,7,5)); self.assertIn('did not take 5 alerts in a row',t['paused_why'])
  self.answer=lambda url: 204; store.notify_target_set(self.tid,enabled=True)
  for s in (40,60,80): self.look(s)
  self.assertEqual((len(self.got),self.target()['waiting']),(7,0))
 def test_a_test_that_works_leaves_a_paused_place_paused_and_said(self):
  for older in (True,False):
   with self.subTest(older=older):
    if older:
     with store.connect() as c: c.execute("UPDATE notify_targets SET enabled=0,failures=5,last_error='HTTP 500' WHERE id=?",(self.tid,))
    else:
     store.notify_target_set(self.tid,enabled=True); self.answer=lambda url: 400
     for n in range(_ns.NT_FAIL_LIMIT): self.alert(f'B{n}')
     self.answer=lambda url: 204
    why=self.target()['paused_why']; self.assertTrue(why); self.assertTrue(store.notify_test(self.tid)['results'][0]['ok'])
    t=self.target(); self.assertEqual((t['enabled'],t['paused_why'],t['last_error'],len(self.mine())),(False,why,'',1))
  store.notify_target_set(self.tid,enabled=True); self.assertEqual((self.target()['enabled'],self.target()['paused_why'],self.mine()),(True,'',[]))
  store.notify_target_set(self.tid,enabled=False); store.notify_test(self.tid); self.assertEqual((self.target()['paused_why'],self.mine()),('',[]))   # the owner's own pause
 def test_a_place_an_older_hub_switched_off_is_said_and_tests_never_count(self):
  self.answer=self.down
  for _ in range(6): self.assertFalse(store.notify_test(self.tid)['results'][0]['ok'])
  t=self.target(); self.assertEqual((t['enabled'],t['waiting'],t['failures']),(True,0,0)); self.assertIn('unreachable',t['last_error'])
  with store.connect() as c: c.execute('UPDATE notify_targets SET enabled=0,failures=5 WHERE id=?',(self.tid,))
  [a]=self.mine(); self.assertIn('failed 5 times in a row',a['text']); self.assertIn('failed 5 times',self.target()['paused_why'])
  store.notify_configure(enabled=False); self.assertEqual(self.mine(),[])
 def test_removed_turned_off_and_a_link_leave_nothing_behind(self):
  self.answer=self.down; self.alert('Secret',event='approvals',allow='a'*32)
  with store.connect() as c: self.assertNotIn('a'*32,c.execute('SELECT msg FROM notify_waiting').fetchone()[0])   # the one-time link is not kept
  store.notify_configure(enabled=False); self.assertEqual(self.target()['waiting'],0); store.notify_configure(enabled=True)
  self.alert('Again'); store.notify_target_remove(self.tid)
  with store.connect() as c: self.assertEqual([c.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ('notify_waiting','notify_failing')],[0,0])
