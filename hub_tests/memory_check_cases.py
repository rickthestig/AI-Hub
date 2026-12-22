"""Hub 1.80.0: the weekly memory check (hubstore/memory_check.py; the ops in hubweb/operations.py and hubweb/sso_ops.py; the tick in
hubweb/maintenance.py; static/js/memory-tidy.js and static/js/me-memories.js). It runs the memory tidy-up queue once a week and sends a short
summary; it never keeps, changes or deletes a memory. Alerts are read as in alerts_people_cases: nothing reaches a real service. Every test puts
the check's settings, its log, people's switches and the hub mode back as it found them."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import datetime
import store
from hubstore import memory_check as mc, notify as _nt, webhooks as wh, access as _access, admins as _admins
from hubstore.policy import Forbidden
from hub_tests.alerts_people_cases import AlertBase
from hub_tests.chat_webhooks_cases import HOOK, clear_webhooks
from hub_tests.notify_cases import DISCORD
from hub_tests.teamwork_users_cases import single
from hubweb import operations, sso_ops
__all__=['MemoryCheckScheduleTests','MemoryCheckRunTests','MemoryCheckPeopleTests','MemoryCheckWiringTests']
ROOT=Path(__file__).resolve().parents[1]
DAY=86400

def reset_check():
 with store.connect() as c:
  c.execute("DELETE FROM meta WHERE key='memory_check'"); c.execute('DELETE FROM memory_check_log'); c.execute('DELETE FROM memory_check_people')
def age(project_id,name,days,hub_wide=False):
 with store.connect() as c:
  if hub_wide: c.execute('UPDATE hub_memories SET updated=? WHERE name=?',(time.time()-days*DAY,name))
  else: c.execute('UPDATE memories SET updated=? WHERE project=? AND name=?',(time.time()-days*DAY,project_id,name))
def utc(*a): return datetime.datetime(*a,tzinfo=datetime.timezone.utc).timestamp()

class MemoryCheckScheduleTests(unittest.TestCase):
 def setUp(self): reset_check(); self.addCleanup(reset_check)
 def test_it_is_off_until_turned_on_and_checks_the_settings(self):
  s=store.memory_check_settings()
  self.assertEqual((s['on'],s['weekday'],s['hour'],s['minute'],s['send_empty'],s['people'],s['next'],s['latest']),(False,0,9,0,False,'off',None,None))
  self.assertIsNone(store.memory_check_tick())
  for bad in (dict(weekday=7),dict(hour=24),dict(minute=-1),dict(on='yes'),dict(tz='Europe/Paris; rm'),dict(people='all'),dict(weekday=True),dict(utc_offset=900)):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.memory_check_settings_set(**bad)
  s=store.memory_check_settings_set(on=True,weekday=2,hour=7,minute=30,tz='UTC')
  self.assertEqual((s['on'],s['when']),(True,'Wednesdays at 07:30 (UTC)')); self.assertGreater(s['next'],time.time())
  self.assertEqual(datetime.datetime.fromtimestamp(s['next'],datetime.timezone.utc).weekday(),2)
 def test_due_and_next_follow_the_day_time_and_zone(self):
  conf=dict(mc.MC_DEFAULT,weekday=0,hour=9,minute=0,tz='UTC')
  mon=utc(2026,12,7,9,0)   # a Monday
  self.assertEqual(mc._mc_due(conf,mon),mon); self.assertEqual(mc._mc_due(conf,mon-1),mon-7*DAY); self.assertEqual(mc._mc_due(conf,mon+3*DAY),mon)
  self.assertEqual(mc._mc_next(conf,mon),mon+7*DAY); self.assertEqual(mc._mc_next(conf,mon-60),mon)
  chi=dict(conf,tz='America/Chicago',utc_offset=-360)   # 09:00 in Chicago is 15:00 UTC in December
  self.assertEqual(mc._mc_next(chi,mon),utc(2026,12,7,15,0))
 def test_changing_the_time_never_sends_for_a_past_week(self):
  store.memory_check_settings_set(on=True,weekday=datetime.datetime.now(datetime.timezone.utc).weekday(),hour=0,minute=0,tz='UTC')
  self.assertIsNone(store.memory_check_tick())   # today's time has passed, but the check was turned on after it
  with store.connect() as c: self.assertEqual(c.execute('SELECT count(*) FROM memory_check_log').fetchone()[0],0)

class MemoryCheckRunTests(AlertBase):
 def setUp(self):
  super().setUp(); reset_check(); self.addCleanup(reset_check); clear_webhooks(); self.addCleanup(clear_webhooks)
  store.memory_settings(90); self.p=store.create_project('Memory check '+self.t)['id']
 def due_now(self,**kw):
  """Turn the check on for a time that came a minute ago and has not run."""
  store.memory_check_settings_set(on=True,tz='UTC',**kw)
  with store.connect() as c:
   conf=mc._mc_conf(c); now=time.time(); at=datetime.datetime.fromtimestamp(now-60,datetime.timezone.utc)
   conf.update(weekday=at.weekday(),hour=at.hour,minute=at.minute,last=0.0); mc._mc_conf_set(c,conf)
 def test_the_tick_sends_the_summary_once_and_keeps_it(self):
  self.on(['memories'])
  n='mc-old-'+self.t; store.memory_save(self.p,n,'Use the blue staging bucket for uploads '+self.t); age(self.p,n,200)
  self.due_now()
  r=store.memory_check_tick(); self.assertIsNotNone(r)
  self.assertTrue(r['sent']); self.assertGreaterEqual(r['total'],1); self.assertGreaterEqual(r['counts']['stale'],1)
  self.assertIsNone(store.memory_check_tick())   # once a week
  [text]=self.texts(); self.assertIn('weekly memory check',text); self.assertIn('nothing is removed until you do',text)
  self.assertLessEqual(len(r['body']),300)
  log=store.memory_check_log(); self.assertEqual(len(log),1); self.assertEqual((log[0]['sent'],log[0]['manual'],log[0]['total']),(True,False,r['total']))
  self.assertEqual(store.memory_check_settings()['latest']['body'],r['body'])
  with store.connect() as c: self.assertTrue(c.execute('SELECT 1 FROM memories WHERE project=? AND name=?',(self.p,n)).fetchone())   # it only proposes
 def test_an_empty_check_is_sent_only_when_asked(self):
  self.on(['memories'])
  with unittest.mock.patch.object(mc,'_mc_queue',lambda c,person=None,limit=mc.TIDY_LIMIT:dict(stale_days=90,never_days=30,items=[],total=0,counts={})):
   self.due_now(); r=store.memory_check_tick(); self.assertFalse(r['sent']); self.assertEqual(self.texts(),[])
   self.assertIn('Nothing to check',r['body']); self.assertEqual(store.memory_check_log()[0]['sent'],False)
   self.due_now(send_empty=True); r=store.memory_check_tick(); self.assertTrue(r['sent']); self.assertEqual(len(self.texts()),1)
 def test_run_now_sends_to_the_owner_and_says_when_nobody_gets_it(self):
  r=store.memory_check_now(); self.assertFalse(r['sent'])   # alerts are off
  self.on(['memories']); r=store.memory_check_now(); self.assertTrue(r['sent']); self.assertEqual(len(self.texts()),1)
  self.assertTrue(store.memory_check_log()[0]['manual'])
 def test_the_webhook_gets_counts_only(self):
  n='mc-hook-'+self.t; store.memory_save(self.p,n,'Secret-ish words about the staging bucket '+self.t); age(self.p,n,200)
  store.webhook_add(HOOK,events=['memories'])
  store.memory_check_now()
  with store.connect() as c: rows=c.execute("SELECT project,data FROM webhook_events WHERE type='memory.check'").fetchall()
  self.assertEqual(len(rows),1); d=json.loads(rows[0]['data'])
  self.assertEqual(rows[0]['project'],''); self.assertGreaterEqual(d['total'],1); self.assertTrue(d['manual'])
  self.assertNotIn(n,rows[0]['data']); self.assertNotIn('staging bucket',rows[0]['data'])
  self.assertEqual(wh.WH_TYPES['memory.check'],'memories'); self.assertIn('memories',wh.WH_EVENTS)
 def test_old_checks_are_dropped(self):
  store.memory_check_now()
  with store.connect() as c: c.execute('UPDATE memory_check_log SET at=?',(time.time()-(mc.MC_LOG_DAYS+1)*DAY,))
  store.memory_check_tick(); self.assertEqual(store.memory_check_log(),[])

class MemoryCheckPeopleTests(AlertBase):
 """A hub for more than one person: Sam is a member of one project and a viewer of another; the owner's Slack and Sam's own Discord."""
 def setUp(self):
  super().setUp(); reset_check(); self.addCleanup(reset_check); self.addCleanup(single)
  store.memory_settings(90); store.hub_mode_set('multi')
  self.p=store.create_project('Check mine '+self.t)['id']; self.v=store.create_project('Check viewed '+self.t)['id']
  self.o=store.create_project('Check other '+self.t)['id']
  self.sam=store.person_add('Check Sam '+self.t)['id']; self.sk=store.tokens_create('Sam laptop '+self.t,self.sam)['id']
  store.project_member_set(self.p,self.sam,'member'); store.project_member_set(self.v,self.sam,'viewer')
  body='Run the full test suite with the layout check before every save to the hub project '+self.t
  for p,n in ((self.p,'mine'),(self.v,'viewed'),(self.o,'other')):
   store.memory_save(p,n+'-'+self.t,body); age(p,n+'-'+self.t,200)
  store.memory_save(self.p,'twin-'+self.t,body+' please')   # looks like 'mine' (same project) and like 'other' (a project Sam is not in)
  store.memory_save('','hub-'+self.t,'The owner works in America/Chicago '+self.t,hub_wide=True); age('','hub-'+self.t,200,hub_wide=True)
 def names(self,q): return {i['name'] for i in q['items']}
 def test_a_person_sees_only_the_memories_they_may_change(self):
  store.memory_check_settings_set(on=True,people='on')
  m=store.me_memory_check_of(self.sk); self.assertTrue(m['shown']); self.assertTrue(m['on'])
  got=self.names(m['queue'])
  self.assertIn('mine-'+self.t,got); self.assertIn('twin-'+self.t,got)
  for n in ('viewed','other','hub'): self.assertNotIn(n+'-'+self.t,got)   # a viewer's project, someone else's, hub-wide for a member
  for i in m['queue']['items']:
   for r in i['related']: self.assertEqual(r['project_id'],self.p,r)   # a pair is only made of memories Sam may see
  self.assertIn('member or maintainer',m['note'])
 def test_the_person_check_is_kept_apart_from_one_person_hubs_and_the_setting(self):
  self.assertFalse(store.me_memory_check_of(self.sk)['shown'])   # off
  store.memory_check_settings_set(on=True); m=store.me_memory_check_of(self.sk); self.assertFalse(m['shown']); self.assertIn('owner checks',m['why'])
  self.assertTrue(store.memory_check_settings()['multi'])
  single(); self.assertFalse(store.memory_check_settings()['multi'])
  with self.assertRaises(Forbidden): store.me_memory_check_set_of(self.sk,False)
  with self.assertRaises(Forbidden): store.me_memory_check_of('web')
 def test_people_get_their_own_summary_and_may_turn_it_off(self):
  store.notify_configure(people='all'); self.on(['memories'])
  store.notify_mine_webhook_add(self.sk,'discord',DISCORD,events=['memories'])
  store.memory_check_settings_set(on=True,people='on')
  self.assertGreaterEqual(store.memory_check_settings()['people_getting'],1)
  r=mc._mc_run(time.time()); self.assertGreaterEqual(r['people_sent'],1)
  self.flush(); theirs=[json.loads(d)['content'] for u,d,_ in self.sent if u==DISCORD]
  self.assertEqual(len(theirs),1); self.assertIn('your page, Memories to check',theirs[0])
  for n in ('viewed','other'): self.assertNotIn(n+'-'+self.t,theirs[0])
  recent=store.me_memory_check_of(self.sk)['recent']; self.assertEqual(len(recent),1); self.assertNotIn('people_sent',recent[0])
  self.assertEqual(store.me_memory_check_set_of(self.sk,False),{'on':False}); self.assertFalse(store.me_memory_check_of(self.sk)['on'])
  self.sent.clear(); r=mc._mc_run(time.time()); self.flush()
  self.assertEqual([d for u,d,_ in self.sent if u==DISCORD],[])
  d=json.loads(store.person_export(self.sam)['content']); self.assertEqual(len(d['memory_checks']),1)   # their own checks go with their data
 def test_keep_follows_the_persons_role(self):
  store.memory_check_settings_set(on=True,people='on')
  self.assertEqual(store.me_memory_keep_of(self.sk,self.p,'mine-'+self.t),{'reviewed':True})
  self.assertNotIn('mine-'+self.t,self.names(store.me_memory_check_of(self.sk)['queue']))
  for p,n in ((self.v,'viewed'),(self.o,'other')):
   with self.subTest(n=n), self.assertRaises(Forbidden): store.me_memory_keep_of(self.sk,p,n+'-'+self.t)
  with self.assertRaises(Forbidden): store.me_memory_keep_of(self.sk,'','hub-'+self.t,hub_wide=True)
  with self.assertRaisesRegex(ValueError,'not found'): store.me_memory_keep_of(self.sk,self.p,'gone-'+self.t)

class MemoryCheckWiringTests(unittest.TestCase):
 def test_the_calls_are_where_they_belong(self):
  admin={'memory_check_settings','memory_check_settings_set','memory_check_now','memory_check_log'}
  self.assertLessEqual(admin,set(operations.ADMIN)); self.assertFalse(admin&set(operations.OPS)); self.assertFalse(admin&set(operations.DEVICE))
  self.assertIn('memory_check_settings',operations.UNAUDITED); self.assertIn('memory_check_log',operations.UNAUDITED)
  self.assertNotIn('memory_check_settings_set',operations.UNAUDITED); self.assertNotIn('memory_check_now',operations.UNAUDITED)
  self.assertFalse(admin&set().union(*_admins.ROLE_OPS.values()))   # owners only
  me={'me_memory_check','me_memory_check_set','me_memory_keep'}
  self.assertLessEqual(me,set(sso_ops.PERSON)); self.assertIn('me_memory_check',sso_ops.PERSON_READS); self.assertLessEqual(sso_ops.PERSON_READS,_access.READ_OPS)
  self.assertFalse(me&sso_ops.PERSON_STEPUP)
  self.assertIn('memories',_nt.NT_EVENTS); self.assertIn('memories',_nt.NT_PERSON_EVENTS); self.assertNotIn('memories',_nt.NT_OPT_IN)
  self.assertIn('hubstore.memory_check',[m.__name__ for m in store.MODULES])
  self.assertIn('store.memory_check_tick()',(ROOT/'hubweb'/'maintenance.py').read_text())
 def test_the_panels(self):
  js=(ROOT/'static'/'js'/'memory-tidy.js').read_text()
  for part in ("settingsSlot('memory-stale-panel')","api('memory_check_settings'","api('memory_check_settings_set'","api('memory_check_now'",
               "api('memory_check_log'","popupMake('memory-check',","p.id='memory-check-panel'","past.id='memory-check-past'",'memoryCheckLine()'):
   self.assertIn(part,js)
  self.assertIn('memoryCheckPanel()',(ROOT/'static'/'js'/'memories.js').read_text())
  me=(ROOT/'static'/'me.html').read_text(encoding='utf-8'); mine=(ROOT/'static'/'js'/'me-memories.js').read_text()
  self.assertIn('id="me-mc-panel"',me); self.assertLess(me.index('static/js/me.js'),me.index('static/js/me-memories.js'))
  for op in ("api('me_memory_check'","api('me_memory_check_set'","api('me_memory_keep'"): self.assertIn(op,mine)
  self.assertNotRegex(mine,r'memory_delete\b')   # a person keeps here; nothing is deleted from this page
  self.assertIn("'js/me-memories.js')",(ROOT/'server.py').read_text())   # _EXTRA_HASH_FILES: its version in the page's address
  self.assertIn("popup('memory-check'",(ROOT/'portal_tests'/'layout_check.py').read_text())
