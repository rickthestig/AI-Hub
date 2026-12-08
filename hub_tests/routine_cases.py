"""Routines and saved prompts: quick tasks the owner keeps and sends with a press or on a schedule (hubstore/routines.py)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
import datetime as _dt, subprocess
from hubstore import routines as _routines

UTC=_dt.timezone.utc
def _ts(*a,tz=UTC): return _dt.datetime(*a,tzinfo=tz).timestamp()

class RoutineScheduleTests(unittest.TestCase):
 """Schedules alone: the text the owner writes, what is stored, and when the next run falls."""
 def test_schedules_are_stored_one_way_whichever_way_they_are_written(self):
  for text,canon in (('',''),('Every 30 minutes','every 30m'),('every 90m','every 90m'),('every 6 hours','every 6h'),('hourly','every 1h'),('every 2 days','every 2d'),
                     ('02:00','daily 02:00'),('every day at 2:00','daily 02:00'),('Weekdays 07:30','weekdays 07:30'),('weekends 9:05','weekends 09:05'),
                     ('mon, wed,fri 18:00','mon,wed,fri 18:00'),('sun,mon 06:00','mon,sun 06:00'),('mon,tue,wed,thu,fri 07:30','weekdays 07:30')):
   with self.subTest(text=text): self.assertEqual(_routines._canon(_routines._parse(text)),canon)
  for bad in ('every 10m','every 8d','24:00','12:60','someday 01:00','now and then',None):
   with self.subTest(bad=bad), self.assertRaises(ValueError): _routines._parse(bad)
 def test_the_next_run_falls_on_the_right_day_and_time(self):
  wed=_ts(2026,12,2,10,0)   # a Wednesday, 10:00 UTC
  nxt=lambda text,after=wed,zone=UTC,prev=None: _routines._next(_routines._parse(text),zone,after,prev)
  self.assertEqual(nxt('daily 02:00'),_ts(2026,12,3,2,0)); self.assertEqual(nxt('daily 11:00'),_ts(2026,12,2,11,0))
  self.assertEqual(nxt('weekdays 10:00'),_ts(2026,12,3,10,0))   # not this very minute: always after
  self.assertEqual(nxt('weekends 08:00'),_ts(2026,12,5,8,0)); self.assertEqual(nxt('mon 08:00'),_ts(2026,12,7,8,0))
  self.assertEqual(nxt('every 6h'),wed+6*3600)
  self.assertEqual(nxt('every 6h',prev=wed-3600),wed+5*3600)   # an interval keeps its rhythm
  self.assertEqual(nxt('every 6h',after=wed+13*3600,prev=wed),wed+18*3600)   # a missed run is made once, then the rhythm goes on
  self.assertIsNone(nxt(''))
  chicago_winter=_dt.timezone(_dt.timedelta(hours=-6))
  self.assertEqual(nxt('daily 02:00',zone=chicago_winter),_ts(2026,12,3,8,0))
 @unittest.skipUnless(_routines._tzdata(),'this computer has no time zone data')
 def test_a_named_time_zone_follows_summer_time(self):
  zone,name,note=_routines._zone('America/Chicago',-360); self.assertEqual((name,note),('America/Chicago',''))
  self.assertEqual(_routines._next(_routines._parse('daily 02:00'),zone,_ts(2026,7,1,12,0)),_ts(2026,7,2,7,0))   # CDT is UTC-5
  self.assertEqual(_routines._next(_routines._parse('daily 02:00'),zone,_ts(2026,12,1,12,0)),_ts(2026,12,2,8,0))   # CST is UTC-6
 def test_without_time_zone_data_the_browser_offset_is_kept_and_said(self):
  zone,name,note=_routines._zone('Nowhere/Made_Up',-360)
  self.assertEqual(name,'UTC-06:00'); self.assertIn('UTC-06:00 all year',note)
  self.assertEqual(_routines._zone('',None)[1:],('UTC','')); self.assertEqual(_routines._zone('UTC',120)[1:],('UTC',''))

class RoutineStoreTests(unittest.TestCase):
 """Each test makes its own keys and routines, so what other tests leave in the shared database never interferes."""
 def setUp(self):
  self.t='rt'+tag(); self.key=store.tokens_create('Routine-'+self.t)['id']; self.made=[]
  self.addCleanup(lambda: [store.routine_delete(i) for i in self.made if i in {r['id'] for r in store.routines_list()['routines']}])
 def add(self,**kw):
  r=store.routine_save(**{'name':'Routine '+self.t,'prompt':'Run the tests and answer with the summary','to':self.key,**kw}); self.made.append(r['id']); return r
 def waiting(self): return [w['id'] for w in store.prompt_handoffs_poll(self.key)['waiting'] if w['to_device']==self.key]  # not the "anyone" tasks other tests left
 def test_a_new_hub_has_no_routines_and_sends_nothing(self):
  code=('import store,json; print(json.dumps([store.routines_list()["routines"],store.routines_tick(),'
        'store.connect().execute("SELECT count(*) FROM routines").fetchone()[0]]))')
  with tempfile.TemporaryDirectory() as d:
   env=dict(os.environ,AI_DATA=d,WEB_TOKEN_FILE=str(Path(d)/'web-token'),AI_BACKGROUND='0')
   if store.PG: env['AI_DB_URL']=new_hub_database()   # a new hub on PostgreSQL is a new database, not a new folder
   out=subprocess.run([sys.executable,'-c',code],cwd=ROOT,env=env,capture_output=True,text=True,timeout=120)
  self.assertEqual(out.returncode,0,out.stderr); self.assertEqual(json.loads(out.stdout.strip().splitlines()[-1]),[[],[],0])
 def test_a_saved_prompt_goes_only_when_sent_and_its_answer_comes_back(self):
  r=self.add(name='Deploy '+self.t)
  self.assertEqual((r['schedule'],r['when'],r['next_run'],r['to'],r['runs'],r['last_run']),('','Only when you send it',None,self.key,0,None))
  self.assertNotIn(r['id'],[x['routine'] for x in store.routines_tick(time.time()+30*86400)])
  self.assertEqual(self.waiting(),[])
  run=store.routine_run(r['id']); self.assertEqual((run['outcome'],run['how'],run['status']),('sent','now','pending'))
  self.assertEqual(self.waiting(),[run['handoff']])
  h=store.prompt_handoff_get('web',run['handoff']); self.assertEqual((h['from_device'],h['prompt']),('web','Run the tests and answer with the summary'))
  store.prompt_handoff_claim(self.key,run['handoff']); store.prompt_handoff_reply(self.key,run['handoff'],'All 342 tests passed')
  [v]=[x for x in store.routines_list()['routines'] if x['id']==r['id']]
  self.assertEqual((v['runs'],v['last_run']['status'],v['last_run']['reply'],v['last_run']['claimed_label']),(1,'answered','All 342 tests passed','Routine-'+self.t))
  from hubweb import operations
  [q]=[x for x in operations.ADMIN['prompt_handoffs_list'](200) if x['id']==run['handoff']]; self.assertEqual(q['routine'],'Deploy '+self.t)  # the quick tasks list names it
 def test_a_schedule_runs_once_when_due_and_skips_while_the_last_run_is_open(self):
  r=self.add(schedule='every 30m'); due=r['next_run']; self.assertAlmostEqual(due,time.time()+1800,delta=60)
  mine=lambda now:[x for x in store.routines_tick(now) if x['routine']==r['id']]
  self.assertEqual(mine(due-5),[])
  [first]=mine(due+1); self.assertEqual((first['outcome'],first['how'],self.waiting()),('sent','schedule',[first['handoff']]))
  self.assertEqual(mine(due+2),[])   # its next time moved on: never sent twice
  [v]=[x for x in store.routines_list()['routines'] if x['id']==r['id']]; self.assertEqual(v['next_run'],due+1800)
  self.assertEqual(mine(due+1801),[dict(routine=r['id'],outcome='skipped')])
  self.assertEqual(store.routine_runs(r['id'])[0]['detail'],_routines.SKIPPED); self.assertEqual(self.waiting(),[first['handoff']])   # nothing piles up
  store.prompt_handoff_claim(self.key,first['handoff']); store.prompt_handoff_reply(self.key,first['handoff'],'done')
  [again]=mine(due+3601); self.assertEqual((again['outcome'],self.waiting()),('sent',[again['handoff']]))   # answered: the next one goes
  self.assertEqual([x['outcome'] for x in store.routine_runs(r['id'])],['sent','skipped','sent'])
 def test_turned_off_it_waits_and_send_now_still_works(self):
  r=self.add(schedule='daily 02:00',enabled=False)
  self.assertIsNone(r['next_run']); self.assertEqual(r['when'],'Every day at 02:00 (UTC)')
  self.assertEqual([x for x in store.routines_tick(time.time()+3*86400) if x['routine']==r['id']],[]); self.assertEqual(self.waiting(),[])
  self.assertEqual(store.routine_run(r['id'])['outcome'],'sent')
  on=store.routine_save(id=r['id'],name=r['name'],prompt=r['prompt'],to=r['to'],schedule='daily 02:00',enabled=True)
  self.assertTrue(time.time()<on['next_run']<=time.time()+86400)
  again=store.routine_save(id=r['id'],name='Renamed '+self.t,prompt=r['prompt'],to=r['to'],schedule='02:00',enabled=True)
  self.assertEqual((again['next_run'],again['name']),(on['next_run'],'Renamed '+self.t))   # the same schedule keeps its next time
 def test_targets_are_stored_resolved_and_auto_goes_through_routing(self):
  r=self.add(to='Routine-'+self.t); self.assertEqual((r['to'],r['to_label']),(self.key,'Routine-'+self.t))
  a=self.add(to='Auto: GPU, Tests'); self.assertEqual((a['to'],a['to_label']),('auto:gpu,tests','Auto: needs gpu,tests'))
  run=store.routine_run(a['id']); self.assertEqual(store.prompt_handoff_get('web',run['handoff'])['to_device'],'route')
  anyone=self.add(to=''); self.assertEqual(anyone['to'],'')
  with self.assertRaises(ValueError): self.add(to='no-such-computer-'+self.t)
 def test_a_run_the_target_refuses_is_recorded_not_raised(self):
  r=self.add(schedule='every 1h'); self.addCleanup(lambda: store.inbox_set(self.key))
  store.inbox_set(self.key,'own')   # this key takes work only from its own computer and the portal: the portal still reaches it
  self.assertEqual(store.routine_run(r['id'])['outcome'],'sent')
  with unittest.mock.patch.object(_routines,'prompt_handoff_create',side_effect=store.Forbidden("That key's inbox does not take work from the web portal")):
   x=store.routine_run(r['id'])
  self.assertEqual((x['outcome'],x['handoff'],x['status']),('failed','','failed')); self.assertIn('inbox',x['detail'])
  store.tokens_revoke(self.key)   # the computer was removed: its scheduled run is recorded as not sent, and the schedule goes on
  [x]=[x for x in store.routines_tick(r['next_run']+1) if x['routine']==r['id']]
  self.assertEqual(x['outcome'],'failed'); self.assertTrue(x['detail'])
  [v]=[x for x in store.routines_list()['routines'] if x['id']==r['id']]; self.assertEqual((v['last_run']['status'],v['next_run']),('failed',r['next_run']+3600))
 def test_owner_input_is_checked(self):
  for kw,why in (({'name':''},'name'),({'name':'x'*81},'name'),({'prompt':' '},'empty'),({'prompt':'x'*20001},'limited'),({'agent':'not ok!'},'agent'),
                 ({'schedule':'every 5m'},'15 minutes'),({'enabled':'yes'},'true or false'),({'tz':'../etc/passwd'},'time zone'),({'utc_offset':5000},'utc_offset'),
                 ({'id':'missing'},'No such routine')):
   with self.subTest(kw=kw), self.assertRaisesRegex(ValueError,why): self.add(**kw)
  for op in (store.routine_run,store.routine_delete,store.routine_runs):
   with self.assertRaisesRegex(ValueError,'No such routine'): op('missing')
 def test_an_unknown_zone_is_refused_unless_the_hub_has_no_time_zone_data(self):
  if _routines._tzdata():
   with self.assertRaisesRegex(ValueError,'Unknown time zone'): self.add(schedule='daily 02:00',tz='Nowhere/Made_Up',utc_offset=-360)
  with unittest.mock.patch.object(_routines,'_tzdata',return_value=False):
   r=self.add(schedule='daily 02:00',tz='Nowhere/Made_Up',utc_offset=-360)
  self.assertEqual(r['when'],'Every day at 02:00 (UTC-06:00)'); self.assertIn('no time zone data',r['note'])
  self.assertEqual(_dt.datetime.fromtimestamp(r['next_run'],UTC).hour,8)
  with self.assertRaisesRegex(ValueError,'Unknown time zone'): self.add(tz='Nowhere/Made_Up')   # and no offset to fall back on
 def test_runs_are_capped_and_delete_keeps_the_sent_tasks(self):
  r=self.add()
  with unittest.mock.patch.object(_routines,'RUNS_KEEP',3): sent=[store.routine_run(r['id'])['handoff'] for _ in range(5)]
  self.assertEqual([x['handoff'] for x in store.routine_runs(r['id'])],sent[:-4:-1])
  self.assertEqual(store.routine_delete(r['id']),{'deleted':True}); self.made.remove(r['id'])
  self.assertEqual(store.prompt_handoff_get('web',sent[0])['status'],'pending')
  with store.connect() as c: self.assertEqual(c.execute('SELECT count(*) FROM routine_runs WHERE routine=?',(r['id'],)).fetchone()[0],0)
 def test_the_background_loop_looks_until_the_hub_stops(self):
  from hubweb import maintenance
  stop=threading.Event(); calls=[]
  def tick(): calls.append(1); stop.set() if len(calls)>=3 else None; raise sqlite3.OperationalError('database is locked') if len(calls)==1 else None
  with unittest.mock.patch.object(maintenance,'ROUTINE_TICK',0.01), unittest.mock.patch.object(maintenance.store,'routines_tick',tick): maintenance._routines(stop)
  self.assertEqual(len(calls),3)   # a busy database does not end it

class RoutineServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app); cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_only_the_portal_keeps_routines(self):
  t=tag(); made=store.tokens_create('RoutineServer-'+t); key=made['id']; dev={'Authorization':'Bearer '+made['token'],'X-AI-Request':'1'}
  r=self.ok(self.rpc(self.web,'routine_save',name='Nightly '+t,prompt='run the tests',to=key,schedule='daily 02:00',tz='UTC'))
  self.assertIn(r['id'],[x['id'] for x in self.ok(self.rpc(self.web,'routines_list'))['routines']])
  run=self.ok(self.rpc(self.web,'routine_run',id=r['id'])); self.assertEqual(run['outcome'],'sent')
  self.assertEqual([x['handoff'] for x in self.ok(self.rpc(self.web,'routine_runs',id=r['id']))],[run['handoff']])
  self.assertEqual(self.rpc(self.web,'routine_save',name='',prompt='x').status_code,400)
  audit=[(a['operation'],a['target']) for a in self.ok(self.rpc(self.web,'audit_list'))]
  self.assertIn(('routine_save','Nightly '+t),audit); self.assertIn(('routine_run',r['id']),audit); self.assertNotIn('routines_list',[a[0] for a in audit])
  for op in ('routines_list','routine_save','routine_run','routine_runs','routine_delete'): self.assertEqual(self.rpc(dev,op).json()['error'],'Unknown operation',op)
  self.assertEqual(self.ok(self.rpc(self.web,'routine_delete',id=r['id'])),{'deleted':True})
