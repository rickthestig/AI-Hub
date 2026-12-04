"""Usage by day (hubstore/usage_days.py, hub 1.34.0): saves, handoffs, quick tasks and skill uses per computer, app and person and per day;
days at the viewer's midnight; the models, projects and agents behind the saves; the quiet and busy flags and their settings; the skill use
log; the portal ops and the Status page panel."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import usage_days as ud
from hubweb import operations
__all__=['UsageDaysTests','UsageDaysServerTests']

def reset(): store.usage_settings(quiet_days=3,busy_saves=100)
def mine(label,**kw): return next(r for r in store.usage_days(**kw)['rows'] if r['who']==label)
def commit(p,key,model='',session=''):
 rev=store.get_project(p,history=False)['revision']
 return store.checkpoint(p,rev,'step',model=model,files={'f.txt':enc(tag())},auth=key,**({'session':session} if session else {}))
def shift_saves(p,seconds):
 with store.connect() as c: c.execute('UPDATE checkpoints SET created=created-? WHERE project=?',(seconds,p))

class UsageDaysTests(unittest.TestCase):
 def setUp(self):
  store.USAGE_MAX_ROWS=100000   # every test shares one database, so the whole suite's keys show up here
 def tearDown(self): reset(); store.USAGE_MAX_ROWS=ud.USAGE_MAX_DEFAULT
 def key(self,name):
  label=name+' '+tag(); return label,store.tokens_create(label)['id']
 def test_saves_count_per_key_with_their_projects_models_and_agents(self):
  label,k=self.key('Usage laptop')
  p1=store.create_project('Usage one '+tag())['id']; p2=store.create_project('Usage two '+tag())['id']
  store.agent_status_report(k,'claude-code','working',session='sess-'+label.split()[-1])
  commit(p1,k,'opus','sess-'+label.split()[-1]); commit(p1,k,'opus'); commit(p2,k,'codex')
  r=mine(label,days=7)
  self.assertEqual((r['totals']['saves'],r['projects'],r['models'],r['agents'],r['active_days']),(3,2,['codex','opus'],['claude-code'],1))
  self.assertEqual(r['per_day'][-1]['saves'],3); self.assertEqual(len(r['per_day']),7); self.assertEqual(r['flags'],[])
  got=store.usage_days(days=7)
  self.assertEqual(len(got['days']),7); self.assertEqual(got['days'][-1],time.strftime('%Y-%m-%d',time.gmtime()))
  self.assertGreaterEqual(got['totals']['saves'],3)
 def test_handoffs_and_quick_tasks_count_for_the_sender_and_the_taker(self):
  la,a=self.key('Usage sender'); lb,b=self.key('Usage taker')
  p=store.create_project('Usage handoff '+tag())['id']; save(p,{'x.txt':'x'})
  h=store.handoff_create(a,p,b,'carry on')['id']; store.handoff_claim(b,h)
  t=store.prompt_handoff_create(a,'do a thing',b,'')['id']; store.prompt_handoff_claim(b,t)
  store.prompt_handoff_create('web','from the portal',b,'')
  sa,sb=mine(la,days=3)['totals'],mine(lb,days=3)['totals']
  self.assertEqual((sa['handoffs_sent'],sa['tasks_sent'],sa['handoffs_taken'],sa['tasks_taken']),(1,1,0,0))
  self.assertEqual((sb['handoffs_sent'],sb['tasks_sent'],sb['handoffs_taken'],sb['tasks_taken']),(0,0,1,1))
  self.assertGreaterEqual(mine('Web portal',days=3)['totals']['tasks_sent'],1)
 def test_skill_uses_are_logged_one_row_each_but_sync_deliveries_are_not(self):
  label,k=self.key('Usage skills')
  for kind in ('get','file','used','install'): store.skill_use_record(k,'some-skill',kind)
  self.assertEqual(mine(label,days=1)['totals']['skills_used'],3)
  with store.connect() as c:
   c.execute('INSERT INTO skill_use_log VALUES(?,?,?)',(time.time()-(store.USE_LOG_DAYS+1)*86400,k,'old'))
  store.skill_use_record(k,'some-skill','get')   # each use also drops rows older than the log keeps
  with store.connect() as c: self.assertEqual(c.execute("SELECT count(*) FROM skill_use_log WHERE caller=? AND name='old'",(k,)).fetchone()[0],0)
 def test_days_start_at_the_viewers_midnight(self):
  label,k=self.key('Usage clock'); p=store.create_project('Usage clock '+tag())['id']; commit(p,k)
  now=time.time(); local=now+5*3600   # a viewer five hours ahead of UTC
  since_midnight=local%86400
  shift_saves(p,since_midnight+60)   # one minute before the viewer's midnight: yesterday for them
  r=mine(label,days=2,tz_minutes=300)
  self.assertEqual([d['saves'] for d in r['per_day']],[1,0])
  self.assertEqual(store.usage_days(days=2,tz_minutes=300)['days'][-1],time.strftime('%Y-%m-%d',time.gmtime(local)))
  shift_saves(p,2*86400)
  self.assertFalse(any(x['who']==label for x in store.usage_days(days=2,tz_minutes=300)['rows']))   # older than the period
 def test_quiet_flag_after_two_active_days_then_silence(self):
  label,k=self.key('Usage quiet'); p=store.create_project('Usage quiet '+tag())['id']
  commit(p,k); shift_saves(p,86400); commit(p,k); shift_saves(p,4*86400)   # saves 5 and 4 days ago
  flags=mine(label,days=7)['flags']
  self.assertEqual([f['kind'] for f in flags],['quiet']); self.assertLess(flags[0]['last'],time.time()-4*86400+5)
  store.usage_settings(quiet_days=5); self.assertEqual(mine(label,days=7)['flags'],[])
  store.usage_settings(quiet_days=0); self.assertEqual(mine(label,days=7)['flags'],[])
  lone,k2=self.key('Usage once'); p2=store.create_project('Usage once '+tag())['id']; commit(p2,k2); shift_saves(p2,5*86400)
  store.usage_settings(quiet_days=3); self.assertEqual(mine(lone,days=7)['flags'],[])   # one active day is not a pattern
 def test_busy_flag_on_the_busiest_day(self):
  label,k=self.key('Usage busy'); p=store.create_project('Usage busy '+tag())['id']
  for _ in range(3): commit(p,k)
  self.assertEqual(mine(label,days=3)['flags'],[])
  store.usage_settings(busy_saves=3)
  got=store.usage_days(days=3)
  self.assertEqual(mine(label,days=3)['flags'],[{'kind':'busy','day':got['days'][-1],'saves':3}])
  self.assertTrue(got['rows'][0]['flags'])   # flagged rows come first
 def test_settings_and_arguments_are_checked(self):
  self.assertEqual(store.usage_settings(),{'quiet_days':3,'busy_saves':100})
  self.assertEqual(store.usage_settings(quiet_days=7,busy_saves=0),{'quiet_days':7,'busy_saves':0})
  for kw in ({'quiet_days':-1},{'quiet_days':91},{'busy_saves':True},{'busy_saves':'5'},{'busy_saves':100001}):
   with self.assertRaises(ValueError,msg=kw): store.usage_settings(**kw)
  for kw in ({'days':0},{'days':91},{'days':'7'},{'tz_minutes':900},{'tz_minutes':1.5}):
   with self.assertRaises(ValueError,msg=kw): store.usage_days(**kw)

class UsageDaysServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  from hubweb import login_creds as lc
  import server
  cls.server=server; cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def tearDown(self): reset()
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_the_portal_alone_reads_usage_and_changing_the_flags_is_audited(self):
  self.assertGreaterEqual(tuple(map(int,self.server.VERSION.split('.'))),(1,34,0))
  for op in ('usage_days','usage_settings'): self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS)
  self.assertIn('usage_days',operations.UNAUDITED); self.assertNotIn('usage_settings',operations.UNAUDITED)
  got=self.rpc(self.web,'usage_days',days=14,tz_minutes=-360)
  self.assertEqual(got.status_code,200,got.text); self.assertEqual(len(got.json()['days']),14)
  self.assertEqual(self.rpc(self.web,'usage_settings',quiet_days=4).json(),{'quiet_days':4,'busy_saves':100})
  self.assertEqual(self.rpc(self.web,'usage_days',days=365).status_code,400)
  key=store.tokens_create('Usage key '+tag())
  got=self.rpc({'Authorization':'Bearer '+key['token']},'usage_days')
  self.assertEqual((got.status_code,got.json()),(400,{'error':'Unknown operation'}))
 def test_the_status_page_shows_the_panel(self):
  for page in ('static/index.html',):   # /classic is made from it (hubweb/portal_look.classic_page)
   html=(ROOT/page).read_text()
   self.assertLess(html.index('static/js/usage-days.js'),html.index('static/js/status.js'),page)
  self.assertIn("usageDaysRefresh()",(ROOT/'static/js/status.js').read_text())
  js=(ROOT/'static/js/usage-days.js').read_text()
  self.assertIn("api('usage_days',{days:n,tz_minutes:-new Date().getTimezoneOffset()})",js); self.assertIn("api('usage_settings'",js)
  for field in ud.USAGE_FIELDS: self.assertIn(field+':[',js)   # every field has words in the panel
  self.assertIn('.usage-bars{',(ROOT/'static/style.css').read_text())
