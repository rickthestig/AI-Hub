"""Automation control per project (hub 1.175.0; P0 CONTROL of the ranked proposals; hubstore/automation_control.py,
docs/automation-control.md). A dry run explains each allow and denial; pausing prevents new side effects, keeps finished steps and shows what
is still running; resuming checks permissions and budgets again."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import calendar, time
import store
from hubstore import automation_control as ac, route_rules as rr
from hubweb import operations
__all__=['AutomationControlTests']

def utc(y,m,d,hh,mm=0): return calendar.timegm((y,m,d,hh,mm,0))
SAT=utc(2026,12,19,12); TUE=utc(2026,12,22,10)


class AutomationControlTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Controlled '+self.t)['id']
  save(self.p,{'a.txt':'one'},'start')
  self.home=store.tokens_create('Home '+self.t)['id']
  with store.connect() as c:
   c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.p,self.home))
   c.execute('INSERT OR IGNORE INTO homes(project,device) VALUES(?,?)',(self.p,self.home))
  self.addCleanup(self.drop)
 def drop(self):
  with store.connect() as c:
   c.execute('DELETE FROM ac_policies WHERE project=?',(self.p,)); c.execute('DELETE FROM ac_holds WHERE project=?',(self.p,))
   c.execute("UPDATE tasks SET status='skipped' WHERE project=? AND status IN ('held','pending')",(self.p,))
  store.setup_route_rules_set(self.p,reset=True)
 def task(self,status='todo'):
  tid=store.board_add('web','Controlled task '+self.t,project_id=self.p,kind='task')['id']
  with store.connect() as c:
   c.execute('UPDATE board_tasks SET status=? WHERE id=?',(status,tid))
   return c.execute('SELECT * FROM board_tasks WHERE id=?',(tid,)).fetchone()
 def syncs(self):
  with store.connect() as c: return [dict(r) for r in c.execute("SELECT id,status FROM tasks WHERE project=? AND kind='sync' ORDER BY created",(self.p,))]

 def test_a_dry_run_explains_each_allow_and_denial(self):
  pol=dict(actions=dict(deploy=False),window=dict(days=[0,1,2,3,4],start='09:00',end='17:00',tz_minutes=0))
  self.task()
  d=store.control_dry_run(self.p,pol,at=SAT)
  why={a['action']:a for a in d['actions']}
  self.assertFalse(why['hand_out']['allowed']); self.assertIn('Outside',why['hand_out']['why']); self.assertIn('Mon 09:00',why['hand_out']['why'])
  self.assertIn('does not let it deploy',why['deploy']['why'])
  self.assertTrue(d['ready_tasks'] and d['ready_tasks'][0]['would'].startswith('wait: Outside'))
  d=store.control_dry_run(self.p,pol,at=TUE)
  why={a['action']:a for a in d['actions']}
  self.assertTrue(why['hand_out']['allowed']); self.assertEqual(why['hand_out']['why'],'Allowed by the policy')
  self.assertTrue(why['merge']['allowed']); self.assertFalse(why['deploy']['allowed'])
  self.assertEqual((d['window']['inside'],d['window']['next_change']),(True,'Tue 17:00 UTC'))
  self.assertEqual(store.control_get(self.p)['set'],False)   # a dry run saves nothing
  late=dict(window=dict(days=[4],start='22:00',end='02:00'))   # a window past midnight belongs to the day it starts
  self.assertTrue(store.control_dry_run(self.p,late,at=utc(2026,12,26,1))['window']['inside'])   # Saturday 01:00 is Friday's window
  self.assertFalse(store.control_dry_run(self.p,late,at=utc(2026,12,27,1))['window']['inside'])

 def test_the_policy_in_words(self):
  said=lambda days: store.control_dry_run(self.p,dict(window=dict(days=days,start='09:00',end='17:00',tz_minutes=0)),at=SAT)['summary']
  self.assertEqual(said([0,1,2,3,4]),'everything by itself; only Mon to Fri, 09:00 to 17:00'); self.assertTrue(said([0,2,6]).endswith('only Mon, Wed and Sun, 09:00 to 17:00'))
  self.assertIn('only Sat and Sun,',said([5,6])); self.assertIn('only every day,',said(list(range(7)))); self.assertIn('only Tue,',said([1]))
 def test_pausing_stops_new_side_effects_keeps_finished_steps_and_shows_what_runs(self):
  store.control_set(self.p,{})
  out=self.task('underway')
  with store.connect() as c: c.execute("UPDATE board_tasks SET handoff='h-running' WHERE id=?",(out['id'],))
  waiting=self.task()
  with store.connect() as c: self.assertEqual(rr.blocks(c,waiting,dict(id='x',agent='claude',model='',target='')),'')
  v=store.control_pause(self.p,'checking something')
  self.assertEqual(v['state'],'paused'); self.assertEqual([b['id'] for b in v['running']['board']],[out['id']])   # still running, not cancelled
  with store.connect() as c:
   self.assertIn('paused',rr.blocks(c,waiting,dict(id='x',agent='claude',model='',target='')))
   self.assertIn('paused',rr.cap_reached(c,waiting,time.time(),'work'))
   self.assertIn('paused',ac._merge_hook(c,waiting))
  save(self.p,{'a.txt':'two'},'while paused')
  self.assertEqual([s['status'] for s in self.syncs()][-1],'held')   # the deploy waits
  self.assertEqual(len(store.control_get(self.p)['running']['deploys_held_by_policy']),1)
  self.assertEqual(store.read_file(self.p,'a.txt',include_base64=False)['text'],'two')   # the save itself stands
  r=store.control_resume(self.p)
  self.assertTrue(r['resumed']); self.assertEqual([s['status'] for s in self.syncs()][-1],'pending')   # released once allowed
  self.assertEqual(r['report']['running']['deploys_held_by_policy'],[])

 def test_resume_rechecks_stop_conditions_and_budgets(self):
  store.control_set(self.p,dict(stop=dict(failed_deploy=True),spending=dict(spend_day=1)))
  with store.connect() as c: self.assertEqual(rr._read(c,'project:'+self.p)['caps'].get('spend_day'),1)   # spending is the project's routing cap
  with store.connect() as c:
   c.execute("INSERT INTO tasks(id,project,target,kind,name,revision,status,created,created_by,finished) VALUES(?,?,?,?,?,?,?,?,?,?)",('f'+tag(),self.p,self.home,'sync','',1,'failed',time.time(),'checkpoint',time.time()))
  ac.ac_sweep()
  v=store.control_get(self.p); self.assertEqual(v['state'],'paused'); self.assertIn('deploy',v['reason'])   # it stopped by itself
  r=store.control_resume(self.p,anyway=True)
  self.assertFalse(r['resumed']); self.assertIn('still met',r['why'][0])   # a stop condition is never skipped
  with store.connect() as c:
   c.execute("INSERT INTO tasks(id,project,target,kind,name,revision,status,created,created_by,finished) VALUES(?,?,?,?,?,?,?,?,?,?)",('g'+tag(),self.p,self.home,'sync','',2,'done',time.time(),'checkpoint',time.time()+1))
  store.usage_tokens_report(self.home,[dict(input=1,output=1,cost=5.0,project_id=self.p,event='e'+self.t)])
  r=store.control_resume(self.p)
  self.assertFalse(r['resumed']); self.assertIn('cap of $1',r['why'][0])   # over today's spending
  r=store.control_resume(self.p,anyway=True)
  self.assertTrue(r['resumed']); self.assertIn('cap of $1',r['checks'][0])

 def test_the_policy_is_checked_and_keeps_other_routing_rules(self):
  store.setup_route_rules_set(self.p,caps=dict(requests_day=7))
  store.control_set(self.p,dict(spending=dict(spend_month=30)))
  with store.connect() as c: caps=rr._read(c,'project:'+self.p)['caps']
  self.assertEqual((caps.get('requests_day'),caps.get('spend_month')),(7,30))
  for bad in (dict(actions=dict(fly=True)),dict(window=dict(start='9am')),dict(window=dict(start='09:00',end='09:00')),dict(stop=dict(failures_in_row=-1)),dict(spending=dict(spend_day='x'))):
   with self.assertRaises(ValueError): store.control_set(self.p,bad)
  with self.assertRaises(ValueError): store.control_resume(self.p)   # not paused
  self.assertIn('spend $30 a month',store.control_get(self.p)['history'][0]['what'])

 def test_ops(self):
  for op in ('control_get','control_set','control_dry_run','control_pause','control_resume'): self.assertIn(op,operations.ADMIN)
  self.assertIn('control_dry_run',operations.UNAUDITED); self.assertNotIn('control_pause',operations.UNAUDITED)
