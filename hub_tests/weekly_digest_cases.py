"""Hub 1.114.0: the weekly digest of agent work (hubstore/weekly_digest.py; the ops in hubweb/operations.py; the tick in hubweb/maintenance.py;
static/js/weekly-digest.js). Once a week it sums up saves, board work, agents' reports, hand-offs and approvals, what looks stuck and what
needs the owner, and sends a short summary. It changes nothing it reads. Alerts are read as in alerts_people_cases: nothing reaches a real
service. The week the tests build is in 2031, so other tests' rows stay out of its counts; stuck and needs-you are read now, so the tests
compare them before and after. Every test puts the settings, the log and its own rows back."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import datetime
import store
from hubstore import weekly_digest as wd, notify as _nt, notify_send as _ns, webhooks as wh, admins as _admins
from hub_tests.alerts_people_cases import AlertBase
from hub_tests.chat_webhooks_cases import HOOK, clear_webhooks
from hubweb import operations
__all__=['WeeklyDigestScheduleTests','WeeklyDigestBuildTests','WeeklyDigestRunTests','WeeklyDigestWiringTests']
ROOT=Path(__file__).resolve().parents[1]
DAY=86400
def utc(*a): return datetime.datetime(*a,tzinfo=datetime.timezone.utc).timestamp()
WEEK=utc(2031,1,6,9,0)   # a Monday in 2031; each build test takes a week of its own after it

def reset_digest():
 with store.connect() as c: c.execute("DELETE FROM meta WHERE key='weekly_digest'"); c.execute('DELETE FROM weekly_digest_log')

class WeeklyDigestScheduleTests(unittest.TestCase):
 def setUp(self): reset_digest(); self.addCleanup(reset_digest)
 def test_it_is_off_until_turned_on_and_checks_the_settings(self):
  s=store.weekly_digest_settings()
  self.assertEqual((s['on'],s['weekday'],s['hour'],s['minute'],s['send_empty'],s['next'],s['latest']),(False,0,9,0,False,None,None))
  self.assertIsNone(store.weekly_digest_tick())
  for bad in (dict(weekday=7),dict(hour=24),dict(minute=60),dict(on='yes'),dict(tz='Europe/Paris; rm'),dict(weekday=True),dict(utc_offset=900),dict(send_empty=1)):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.weekly_digest_settings_set(**bad)
  s=store.weekly_digest_settings_set(on=True,weekday=4,hour=17,minute=15,tz='UTC')
  self.assertEqual((s['on'],s['when']),(True,'Fridays at 17:15 (UTC)')); self.assertGreater(s['next'],time.time())
  self.assertEqual(datetime.datetime.fromtimestamp(s['next'],datetime.timezone.utc).weekday(),4)
 def test_due_and_next_follow_the_day_time_and_zone(self):
  conf=dict(wd.WD_DEFAULT,weekday=0,hour=9,minute=0,tz='UTC')
  mon=utc(2026,12,7,9,0)
  self.assertEqual(wd._wd_due(conf,mon),mon); self.assertEqual(wd._wd_due(conf,mon-1),mon-7*DAY); self.assertEqual(wd._wd_next(conf,mon),mon+7*DAY)
  self.assertEqual(wd._wd_next(dict(conf,tz='America/Chicago',utc_offset=-360),mon),utc(2026,12,7,15,0))
 def test_turning_it_on_never_sends_for_a_past_week(self):
  store.weekly_digest_settings_set(on=True,weekday=datetime.datetime.now(datetime.timezone.utc).weekday(),hour=0,minute=0,tz='UTC')
  self.assertIsNone(store.weekly_digest_tick())
  self.assertEqual(store.weekly_digest_log(),[])

class WeeklyDigestBuildTests(unittest.TestCase):
 """A week in 2031 with two saves, board work, an agent's report, a quick task and a decision; read back as the digest."""
 def setUp(self):
  reset_digest(); self.addCleanup(reset_digest); self.t=tag(); self.rows=[]; self.addCleanup(self.drop)
  self.W=WEEK+int.from_bytes(os.urandom(2),'big')%2000*7*DAY   # a week of this test's own, so other tests' rows stay out
  self.p=store.create_project('Digest '+self.t)['id']; self.k=store.tokens_create('Digest laptop '+self.t)['id']
  save(self.p,{'a.txt':'one'},auth=self.k); save(self.p,{'a.txt':'two'},auth=self.k)
  with store.connect() as c: c.execute('UPDATE checkpoints SET created=? WHERE project=? AND revision>0',(self.W+DAY,self.p))
 def drop(self):
  with store.connect() as c:
   for table,col,val in self.rows: c.execute(f'DELETE FROM {table} WHERE {col}=?',(val,))
 def task(self,title,status,**kw):
  id='bt_wd'+os.urandom(5).hex()
  row=dict(id=id,kind='task',project=self.p,title=title,status=status,created=self.W+DAY,updated=self.W+DAY); row.update(kw)
  with store.connect() as c: c.execute(f"INSERT INTO board_tasks({','.join(row)}) VALUES({','.join('?'*len(row))})",tuple(row.values()))
  self.rows.append(('board_tasks','id',id)); return id
 def build(self): return wd._wd_build(self.W,self.W+7*DAY,self.W+7*DAY,datetime.timezone.utc)
 def test_a_lesson_that_waits_says_its_own_name(self):
  """Hub 1.261.1: eight that waited were eight times the same line."""
  self.assertEqual(wd._wd_what(dict(kind='lesson',name='Lesson: say the unit',what='keep a lesson from board reviews as a memory of P')),'keep the lesson: say the unit')
  for x in (dict(kind='lesson',name='',what='keep a lesson'),dict(kind='memory',name='N',what='change N')): self.assertEqual(wd._wd_what(x),x['what'])
 def test_the_week_is_summed_up(self):
  before=self.build()
  self.task('Write the parser '+self.t,'done',finished=self.W+2*DAY)
  self.task('Ship the parser '+self.t,'done',kind='product',finished=self.W+3*DAY)
  self.task('Old idea '+self.t,'cancelled',finished=self.W+3*DAY)
  f=self.task('Flaky upload '+self.t,'todo')
  self.task('Stuck review '+self.t,'review',updated=self.W+DAY)
  self.task('Pick a database '+self.t,'needs_you',note='Pick PostgreSQL or SQLite for '+self.t,updated=self.W+6*DAY)
  with store.connect() as c:
   c.execute('INSERT INTO board_failures(task,at,who,text) VALUES(?,?,?,?)',(f,self.W+4*DAY,'codex','Timed out on the upload '+self.t))
   c.execute('INSERT INTO agent_results(device,agent,session,project,text,at) VALUES(?,?,?,?,?,?)',(self.k,'claude','s-'+self.t,self.p,'Done',self.W+5*DAY))
   c.execute("INSERT INTO prompt_handoffs(id,from_device,from_pc,to_device,prompt,agent,created,status) VALUES(?,?,?,?,?,?,?,?)",('ph-'+self.t,self.k,'','','Do it','claude',self.W+2*DAY,'answered'))
   c.execute("INSERT INTO approval_decisions(at,kind,project,item,what,asked_by,decided_by,decision) VALUES(?,?,?,?,?,?,?,?)",(self.W+2*DAY,'deploy',self.p,'deploy:wd-'+self.t,'deploy','x','You','approved'))
  self.rows+= [('agent_results','session','s-'+self.t),('prompt_handoffs','id','ph-'+self.t),('approval_decisions','item','deploy:wd-'+self.t)]
  d=self.build()
  self.assertEqual((d['saves']['total'],d['saves']['projects'],d['saves']['agents']),(2,1,1))
  [p]=d['saves']['by_project']; self.assertEqual((p['id'],p['saves'],p['first'],p['last']),(self.p,2,1,2))
  self.assertEqual(d['saves']['by_agent'],[dict(who='Digest laptop '+self.t,count=2)])
  b=d['board']; self.assertEqual((b['done'],b['cancelled'],b['failed'],b['added']),(1,1,1,5))
  self.assertEqual([t['title'] for t in b['items_done']],['Ship the parser '+self.t]); self.assertIn('Timed out',b['failures'][0]['why'])
  self.assertEqual(d['agents']['reports'],1); self.assertEqual(d['agents']['by_agent'][0]['count'],1)
  self.assertEqual(d['handoffs']['quick'],dict(sent=1,by_state={'answered':1})); self.assertEqual(d['approvals_decided'],{'approved':1})
  self.assertEqual(d['stuck']['board']-before['stuck']['board'],1)   # the review not moved for six days; the todo is not stuck
  self.assertEqual(d['needs_you']['board']-before['needs_you']['board'],1)
  self.assertIn('Pick PostgreSQL',[t['why'] for t in d['needs_you']['board_tasks'] if t['title']=='Pick a database '+self.t][0])
  self.assertFalse(d['empty']); self.assertLessEqual(len(d['title']),80); self.assertLessEqual(len(d['body']),300)
  a,b=(datetime.datetime.fromtimestamp(x,datetime.timezone.utc) for x in (self.W,self.W+7*DAY-1))
  self.assertIn(f"{a.strftime('%b')} {a.day} to {b.strftime('%b')} {b.day}",d['title']); self.assertIn('2 saves in 1 project by 1 agent',d['body']); self.assertIn('1 done, 1 failed',d['body'])
  self.assertNotIn('Pick a database',d['body'])   # the alert carries counts, never a title
 def test_a_paused_task_is_not_stuck(self):
  before=self.build()['stuck']['board']
  id=self.task('Paused work '+self.t,'underway',updated=self.W)
  with store.connect() as c: c.execute('INSERT INTO board_paused(task,at,by) VALUES(?,?,?)',(id,self.W,'web'))
  self.assertEqual(self.build()['stuck']['board'],before)
 def test_it_changes_nothing_it_reads(self):
  id=self.task('Stays as it is '+self.t,'underway',updated=self.W)
  with store.connect() as c: was=dict(c.execute('SELECT * FROM board_tasks WHERE id=?',(id,)).fetchone())
  self.build()
  with store.connect() as c: self.assertEqual(dict(c.execute('SELECT * FROM board_tasks WHERE id=?',(id,)).fetchone()),was)

class WeeklyDigestRunTests(AlertBase):
 def setUp(self):
  super().setUp(); reset_digest(); self.addCleanup(reset_digest); clear_webhooks(); self.addCleanup(clear_webhooks)
 def due_now(self,**kw):
  store.weekly_digest_settings_set(on=True,tz='UTC',**kw)
  with store.connect() as c:
   conf=wd._wd_conf(c); at=datetime.datetime.fromtimestamp(time.time()-60,datetime.timezone.utc)
   conf.update(weekday=at.weekday(),hour=at.hour,minute=at.minute,last=0.0); wd._wd_conf_set(c,conf)
 def built(self,empty):
  """The real digest, made to read as a quiet week or not whatever other tests left on the shared hub."""
  real=wd._wd_build
  def build(start,end,now=None,zone=None):
   d=real(start,end,now,zone); d['empty']=empty; d['title'],d['body']=wd._wd_text(d,datetime.timezone.utc); return d
  return unittest.mock.patch.object(wd,'_wd_build',build)
 def quiet(self): return self.built(True)
 def busy(self): return self.built(False)
 def test_the_tick_sends_once_and_keeps_it(self):
  self.on(['weekly']); self.due_now()
  with self.busy(): r=store.weekly_digest_tick()
  self.assertTrue(r['sent']); self.assertIsNone(store.weekly_digest_tick())   # once a week
  self.assertAlmostEqual(r['end']-r['start'],7*DAY)
  [text]=self.texts(); self.assertIn('week of',text)
  log=store.weekly_digest_log(); self.assertEqual(len(log),1); self.assertEqual((log[0]['sent'],log[0]['manual']),(True,False))
  self.assertEqual(store.weekly_digest_settings()['latest']['body'],r['body'])
  full=store.weekly_digest_get(log[0]['id']); self.assertEqual((full['body'],full['saves']['total']),(r['body'],r['saves']['total']))
  with self.assertRaises(ValueError): store.weekly_digest_get(log[0]['id']+1000)
 def test_a_quiet_week_is_sent_only_when_asked(self):
  self.on(['weekly'])
  with self.quiet():
   self.due_now(); r=store.weekly_digest_tick(); self.assertFalse(r['sent']); self.assertEqual(self.texts(),[])
   self.assertIn('A quiet week',r['body']); self.assertFalse(store.weekly_digest_log()[0]['sent'])
   self.due_now(send_empty=True); r=store.weekly_digest_tick(); self.assertTrue(r['sent']); self.assertEqual(len(self.texts()),1)
 def test_send_now_and_preview(self):
  p=store.weekly_digest_preview(); self.assertEqual(store.weekly_digest_log(),[])   # a preview is neither sent nor kept
  self.assertLessEqual(len(p['body']),300)
  r=store.weekly_digest_now(); self.assertFalse(r['sent'])   # alerts are off
  self.on(['weekly']); r=store.weekly_digest_now(); self.assertTrue(r['sent']); self.assertEqual(len(self.texts()),1)
  self.assertTrue(store.weekly_digest_log()[0]['manual'])
 def test_a_tapped_alert_opens_the_status_page(self):
  self.assertEqual(_ns.NT_ROUTES['weekly'],'#status/digest')
  self.assertEqual(_ns._nt_message('weekly','t','b',(),(),False,'','#status')['open'],'#status')
 def test_the_webhook_gets_counts_only(self):
  store.webhook_add(HOOK,events=['weekly'])
  with store.connect() as c:
   c.execute("INSERT INTO board_tasks(id,kind,title,status,note,created,updated) VALUES(?,?,?,?,?,?,?)",('bt_wdhook'+self.t,'task','Secret title '+self.t,'needs_you','Private reason',time.time(),time.time()))
  self.addCleanup(self.drop,'bt_wdhook'+self.t)
  store.weekly_digest_now()
  with store.connect() as c: rows=c.execute("SELECT project,data FROM webhook_events WHERE type='digest.weekly'").fetchall()
  self.assertEqual(len(rows),1); d=json.loads(rows[0]['data'])
  self.assertEqual(rows[0]['project'],''); self.assertGreaterEqual(d['needs_you'],1); self.assertTrue(d['manual'])
  self.assertNotIn('Secret title',rows[0]['data']); self.assertNotIn('Private reason',rows[0]['data'])
  self.assertEqual(wh.WH_TYPES['digest.weekly'],'weekly'); self.assertIn('weekly',wh.WH_EVENTS)
 def drop(self,id):
  with store.connect() as c: c.execute('DELETE FROM board_tasks WHERE id=?',(id,))
 def test_old_digests_are_dropped(self):
  store.weekly_digest_now()
  with store.connect() as c: c.execute('UPDATE weekly_digest_log SET at=?',(time.time()-(wd.WD_LOG_DAYS+1)*DAY,))
  store.weekly_digest_tick(); self.assertEqual(store.weekly_digest_log(),[])

class WeeklyDigestWiringTests(unittest.TestCase):
 def test_the_calls_are_where_they_belong(self):
  admin={'weekly_digest_settings','weekly_digest_settings_set','weekly_digest_preview','weekly_digest_now','weekly_digest_log','weekly_digest_get'}
  self.assertLessEqual(admin,set(operations.ADMIN)); self.assertFalse(admin&set(operations.OPS)); self.assertFalse(admin&set(operations.DEVICE))
  for op in ('weekly_digest_settings','weekly_digest_preview','weekly_digest_log','weekly_digest_get'): self.assertIn(op,operations.UNAUDITED)
  self.assertNotIn('weekly_digest_settings_set',operations.UNAUDITED); self.assertNotIn('weekly_digest_now',operations.UNAUDITED)
  self.assertFalse(admin&set().union(*_admins.ROLE_OPS.values()))   # owners only: it reads every project
  self.assertIn('weekly',_nt.NT_EVENTS); self.assertNotIn('weekly',_nt.NT_OPT_IN); self.assertNotIn('weekly',_nt.NT_PERSON_EVENTS)
  self.assertIn('hubstore.weekly_digest',[m.__name__ for m in store.MODULES])
  self.assertIn('store.weekly_digest_tick()',(ROOT/'hubweb'/'maintenance.py').read_text())
 def test_the_panel(self):
  js=(ROOT/'static'/'js'/'weekly-digest.js').read_text()
  for part in ("api('weekly_digest_settings'","api('weekly_digest_settings_set'","api('weekly_digest_preview'","api('weekly_digest_now'",
               "api('weekly_digest_log'","api('weekly_digest_get'","popupMake('weekly-digest',","box.id='weekly-digest'","past.id='weekly-digest-past'"):
   self.assertIn(part,js)
  index=(ROOT/'static'/'index.html').read_text(encoding='utf-8')
  self.assertLess(index.index('static/js/weekly-digest.js'),index.index('static/js/status.js'))
  self.assertIn('weeklyDigestRefresh()',(ROOT/'static'/'js'/'status.js').read_text())
  self.assertIn("popup('weekly-digest'",(ROOT/'portal_tests'/'layout_check.py').read_text())
  css=(ROOT/'static'/'style.css').read_text(encoding='utf-8')   # 1.114.1: long unbroken names must wrap, or the page scrolls sideways at 390px
  self.assertIn('#weekly-digest,#weekly-digest-log{overflow-wrap:anywhere}',css)
  self.assertIn('.weekly-digest-view{display:grid;grid-template-columns:minmax(0,1fr)',css)
