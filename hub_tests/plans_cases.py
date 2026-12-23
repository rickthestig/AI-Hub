"""Does my plan pay off? (hub 1.256.0; hubstore/plans.py, hubweb/price_ops.py, static/js/plans.js, docs/does-my-plan-pay-off.md): the periods from the renewal
day, what counts and what does not, when no verdict is given, a replaced and a removed key, who may see and write, Undo, and the page's side under node.
Every test writes its own reports at a fixed time and takes them away again."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import calendar, json, secrets, shutil, subprocess, unittest.mock
import store
from hubstore import key_moves, plans as pl
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
from hub_tests.usage_cost_cases import reset_usage
__all__=['PlanPeriodTests','PlanWorthTests','PlanRightsTests','PlanPageTests']
ROOT=Path(__file__).resolve().parents[1]
DAY=86400
def at(y,m,d,h=0): return calendar.timegm((y,m,d,h,0,0))
NOW=at(2030,12,23,12)   # years ahead, so nothing another class left behind is in it: the periods of a plan that renews on the 4th: since 4 December, 19 full days gone of 31

class PlanPeriodTests(unittest.TestCase):
 def test_a_period_runs_from_one_renewal_day_to_the_next_in_every_month(self):
  days=lambda day,now,tz=0: [(pl._plan_day(a,tz),pl._plan_day(b,tz),round((b-a)/DAY)) for a,b in pl._plan_periods(day,tz,now)]
  self.assertEqual(days(4,NOW),[('2030-12-04','2031-01-04',31),('2030-11-04','2030-12-04',30),('2030-10-04','2030-11-04',31),('2030-09-04','2030-10-04',30)])
  self.assertEqual(days(28,at(2031,3,1))[:3],[('2031-02-28','2031-03-28',28),('2031-01-28','2031-02-28',31),('2030-12-28','2031-01-28',31)])   # February is short, and the 28th is in every month
  self.assertEqual(days(28,at(2032,2,29))[0],('2032-02-28','2032-03-28',29))   # a leap year
  self.assertEqual(days(1,at(2031,1,1))[0][0],'2031-01-01'); self.assertEqual(days(1,at(2031,1,1)-1)[0][:2],('2030-12-01','2031-01-01'))   # the first second of a period, and the last
 def test_midnight_is_the_hubs_own(self):
  late=at(2030,12,4)+4*3600   # 4 December, 04:00 in UTC: still the 3rd six hours west, long the 4th in the east
  self.assertEqual(pl._plan_periods(4,-360,late)[0],(at(2030,11,4)+6*3600,at(2030,12,4)+6*3600)); self.assertEqual(pl._plan_periods(4,330,late)[0][0],at(2030,12,4)-330*60)
  for tz in (-360,0,330,840): self.assertEqual({(b-a)%DAY for a,b in pl._plan_periods(4,tz,at(2030,11,8))},{0})   # the week the clocks change: whole days all the same
 def test_silent_days(self):
  self.assertEqual([pl._plan_silent(s,g) for s,g in ((set(),5),({0,4},5),({2},5),({0,1,2,3,4},5),(set(),0))],[5,3,2,0,0])

class _Base(unittest.TestCase):
 def setUp(self):
  single(); reset_usage(); self.addCleanup(reset_usage); self.addCleanup(self.sql,'DELETE FROM plans'); self.sql('DELETE FROM plans')
  self.t=secrets.token_hex(3); self.k=self.key('laptop'); self.clock(NOW)
 def clock(self,now):
  p=unittest.mock.patch.object(pl,'time',_Clock(now)); p.start(); self.addCleanup(p.stop)
 def sql(self,q,*a):
  with store.connect() as c: return [tuple(r) for r in c.execute(q,a).fetchall()]
 def key(self,name):
  k=store.tokens_create(f'{name} {self.t}')['id']; self.addCleanup(lambda: store.tokens_revoke(k) if self.sql('SELECT 1 FROM tokens WHERE id=?',k) else None); self.addCleanup(self.sql,'DELETE FROM usage_levels WHERE target=?',k); return k
 def used(self,when,dollars=1.0,key='',agent='claude',model='claude-sonnet-4-6',user=None):
  """A report of so many dollars of input at 3 dollars a million."""
  self.sql('INSERT INTO usage_tokens(at,key,label,user,agent,model,input,event) VALUES(?,?,?,?,?,?,?,?)',when,key or self.k,'as it was called',user,agent,model,round(dollars/3*1e6),secrets.token_hex(8))
 def daily(self,start,days,dollars=1.0,**kw):
  for d in range(days): self.used(start+d*DAY+3600,dollars,**kw)
 def plan(self,usd=100,day=4,agent='claude',**kw): return store.plan_set('Claude Max',agent,usd,day,**kw)['id']
 def worth(self,id=''): return next(p for p in store.plan_worth()['plans'] if not id or p['id']==id)
class _Clock:
 """time as hubstore/plans.py uses it, standing still."""
 def __init__(self,now): self.time=lambda: now
 def __getattr__(self,k): return getattr(time,k)

class PlanWorthTests(_Base):
 def test_what_the_work_would_have_cost_from_the_renewal_day_on(self):
  self.plan(); self.daily(at(2030,12,4),20,20.6); self.used(at(2030,12,4)-1,500); self.used(at(2030,12,10),70,agent='codex'); other=self.key('desk'); self.used(at(2030,12,11),8,key=other)
  p=self.worth(); n=p['now']
  self.assertEqual((n['start'],n['end'],n['days'],n['gone'],n['running'],n['state']),('2030-12-04','2031-01-04',31,19,True,'worth')); self.assertAlmostEqual(n['cost'],420,1); self.assertAlmostEqual(n['times'],4.2,2)
  self.assertEqual((n['computers'],n['unpriced'],n['why']),(2,[],[])); self.assertEqual([b['state'] for b in p['before']],['unknown','none','none'])   # one report in all of November says too little
  self.assertEqual((p['agent_name'],p['usd'],p['keys'],p['left'],p['board']),('Claude Code',100,[],[],0))
 def test_not_there_yet_is_no_verdict_against_the_plan_and_a_full_period_is(self):
  self.plan(); self.daily(at(2030,12,4),19,1.6); self.daily(at(2030,11,4),30,2); p=self.worth()
  self.assertEqual((p['now']['state'],p['now']['gone'],p['now']['days']),('early',19,31)); self.assertAlmostEqual(p['now']['cost'],30.4,1); self.assertEqual((p['before'][0]['state'],p['before'][0]['times']),('less',.6))
 def test_too_many_tokens_without_a_price_mean_no_verdict(self):
  self.plan(); self.daily(at(2030,12,4),19,20); self.used(at(2030,12,9),60,model='sky-2'); n=self.worth()['now']; self.assertEqual((n['state'],n['unpriced'][0]['model']),('worth','sky-2'))   # a seventh: said, and the figure stays
  self.used(at(2030,12,9),60,model='sky-2'); n=self.worth()['now']; self.assertEqual((n['state'],n['why'],n['times']),('unknown',['unpriced'],None)); self.assertEqual(n['unpriced'],[dict(model='sky-2',tokens=40_000_000)])
  store.usage_price_set('sky-2',3,3); n=self.worth()['now']; self.assertEqual((n['state'],n['cost']),('worth',500))
 def test_long_silence_means_no_verdict_and_a_new_period_is_given_a_week(self):
  self.plan(); self.daily(at(2030,12,14),10,50); n=self.worth()['now']; self.assertEqual((n['state'],n['why'],n['silent'],n['gone']),('unknown',['silent'],10,19))
  self.used(at(2030,12,5),1); n=self.worth()['now']; self.assertEqual((n['state'],n['silent']),('worth',8))
  self.sql('DELETE FROM usage_tokens'); self.used(at(2030,12,4,3),1); self.clock(at(2030,12,8,12)); n=self.worth()['now']; self.assertEqual((n['state'],n['gone']),('early',4))
 def test_a_period_older_than_the_reports_the_hub_keeps_says_so(self):
  self.plan(); self.daily(at(2030,11,4),30,4)
  store.usage_cost_settings_set(keep_days=60); self.assertEqual([b['state'] for b in self.worth()['before']],['worth','gone','gone'])
 def test_a_plan_for_some_computers_follows_a_replaced_key_and_keeps_a_removed_one(self):
  desk=self.key('desk'); id=self.plan(keys=[desk,desk]); self.daily(at(2030,12,4),19,10); self.assertEqual(self.worth()['now']['state'],'none'); self.daily(at(2030,12,4),19,6,key=desk); self.assertEqual(self.worth()['now']['cost'],114)
  new=self.key('desk again')
  with store.connect() as c: key_moves._km_list(c,'plans','keys',desk,new,True)
  self.used(at(2030,12,22),6,key=new); p=self.worth(); self.assertEqual(([k['id'] for k in p['keys']],p['now']['cost']),([desk,new],120))   # both count while both work
  with store.connect() as c: key_moves._km_list(c,'plans','keys',desk,new,False); c.execute('UPDATE usage_tokens SET key=? WHERE key=?',(new,desk))
  self.assertEqual(([k['id'] for k in self.worth()['keys']],self.worth()['now']['cost']),([new],120)); store.tokens_revoke(new); p=self.worth()
  self.assertEqual((p['keys'],p['now']['cost']),([dict(id=new,label='as it was called')],120)); store.plan_set('Claude Max','claude',90,4,keys=[new],id=id)   # it may stay named when the plan is changed
  with self.assertRaisesRegex(ValueError,'No such computer'): store.plan_set('Other','claude',90,4,keys=[new])
 def test_board_work_nobody_reported_on_is_counted_as_runs(self):
  self.plan(); ids=[]
  def run(claimed,agent='claude',reported=False):
   h='h'+secrets.token_hex(6); ids.append(h)
   self.sql("INSERT INTO prompt_handoffs(id,from_device,from_pc,to_device,prompt,agent,created,status,claimed_by,claimed) VALUES(?,'web','',?,'x',?,?,'answered',?,?)",h,self.k,agent,claimed,self.k,claimed)
   self.sql("INSERT INTO board_attempts(task,handoff,stage,label,at) VALUES('t',?,'work','x',?)",h,claimed)
   if reported:
    n=self.sql('SELECT id FROM board_attempts WHERE handoff=?',h)[0][0]; self.sql("INSERT INTO cl_attempts(id,task,handoff,at,month,state,updated) VALUES(?,'t',?,?,'2030-12','settled',?)",n,h,claimed,claimed); self.sql("INSERT INTO cl_reports(attempt,key,event,at,updated) VALUES(?,'k','e',?,?)",n,claimed,claimed)
  def clean():
   for h in ids:
    self.sql('DELETE FROM cl_reports WHERE attempt IN (SELECT id FROM cl_attempts WHERE handoff=?)',h)
    for t,col in (('cl_attempts','handoff'),('board_attempts','handoff'),('prompt_handoffs','id')): self.sql(f'DELETE FROM {t} WHERE {col}=?',h)
  self.addCleanup(clean); run(at(2030,12,5)); run(at(2030,12,6)); run(at(2030,12,6),'codex'); run(at(2030,12,6),reported=True); run(at(2030,12,3)); self.assertEqual(self.worth()['board'],2)
 def test_two_plans_that_count_the_same_work_get_no_verdict_each(self):
  a=store.plan_set('Max Anna','claude',100,4)['id']; b=store.plan_set('Max Ben','claude',100,4)['id']; store.plan_set('Codex Pro','codex',20,4); self.daily(at(2030,12,4),20,15); self.daily(at(2030,11,4),30,5)
  for id,other in ((a,'Max Ben'),(b,'Max Anna')):
   n=self.worth(id)['now']; self.assertEqual((n['state'],n['cost'],n['times'],n['shared'],n['together']),('shared',300,None,[other],dict(usd=200,times=1.5))); self.assertEqual([x['state'] for x in self.worth(id)['before']],['shared','none','none'])
  desk=self.key('desk'); store.plan_set('Max Ben','claude',100,4,keys=[desk],id=b); self.assertEqual((self.worth(a)['now']['state'],self.worth(b)['now']['state']),('worth','none'))   # nothing ran there: nothing is counted twice
  self.used(at(2030,12,10),6,key=desk); n=self.worth(a)['now']; self.assertEqual((n['state'],n['shared'],n['together']),('shared',['Max Ben'],None))   # all computers, and one of them
  store.plan_set('Max Anna','claude',100,4,keys=[self.k],id=a); self.assertEqual([(self.worth(x)['now']['times'],self.worth(x)['now']['shared']) for x in (a,b)],[(3,[]),(None,[])]); self.used(at(2030,12,5),94,key=desk); self.used(at(2030,12,18),1,key=desk); self.assertEqual(self.worth(b)['now']['state'],'worth')
 def test_what_the_agent_says_is_left_only_as_it_is_now(self):
  self.plan(); level=lambda key,meter,left,resets,when: self.sql('INSERT INTO usage_levels VALUES(?,?,?,?,?,?,?)',key,'claude',meter,left,resets,when,'agent'); two=self.key('two')
  level(self.k,'seven_day',80,NOW+9*DAY,NOW-7200); level(two,'seven_day',62,NOW+2*DAY,NOW-60); level(self.k,'five_hour',5,NOW-1,NOW-60); level(two,'credits',9,None,NOW-DAY)
  self.assertEqual(self.worth()['left'],[dict(meter='seven_day',left=62,resets=NOW+2*DAY,at=NOW-60)])   # the newest word on it; one that has reset, and an old one, say nothing
 def test_a_plan_is_checked_changed_removed_and_brought_back(self):
  for bad,why in ((dict(name=''),'name'),(dict(name='x'*61),'name'),(dict(agent='Two words'),'agent'),(dict(usd=0),'usd'),(dict(usd=True),'usd'),(dict(usd=float('nan')),'usd'),(dict(day=29),'28'),(dict(day=1.5),'day'),(dict(keys='x'),'keys'),(dict(person='u1'),'more than one person'),(dict(id='pl_no'),'not found')):
   with self.subTest(bad=bad), self.assertRaisesRegex(ValueError,why): store.plan_set(**dict(dict(name='A',agent='claude',usd=20,day=1),**bad))
  id=self.plan(); self.daily(at(2030,12,4),19,20); store.plan_set('Claude Pro','Claude',20,4,id=id); p=self.worth(); self.assertEqual((p['id'],p['name'],p['usd'],p['agent'],p['now']['times']),(id,'Claude Pro',20,'claude',19))
  got=store.plan_delete(id,undo=True); self.assertEqual(store.plan_worth()['plans'],[]); store.undo_restore(got['undo']); self.assertEqual(self.worth()['name'],'Claude Pro')
  with self.assertRaisesRegex(ValueError,'too late'): store.undo_restore(got['undo'])
  self.assertNotIn('undo',store.plan_delete(id)); self.assertEqual({a['id'] for a in store.plan_worth()['agents']}>={'claude','codex'},True)
 def test_a_hub_with_no_plan_reads_nothing_of_the_work(self):
  got=store.plan_worth(); self.assertEqual((got['plans'],got['mode'],got['people']),([],'single',[])); self.assertIn(self.k,[k['id'] for k in got['keys']]); json.dumps(got)

class PlanRightsTests(AdminBase):
 def setUp(self):
  super().setUp(); self.addCleanup(self.none); self.none()
 def none(self):
  with store.connect() as c: c.execute('DELETE FROM plans')
 def test_owners_write_auditors_read_and_a_key_never_gets_near(self):
  from hubweb import operations as ops
  aud,_=self.make_admin('pl-aud-'+self.t,'auditor'); own,own_u=self.make_admin('pl-own-'+self.t,'owner'); ppl,_=self.make_admin('pl-ppl-'+self.t,'people'); plain=self.session('pl-pla-'+self.t); code=lambda t,op,**a: self.me(t,op,**a).status_code
  self.assertEqual([code(t,'plan_worth') for t in (aud,own,ppl,plain)],[200,200,403,400]); add=dict(name='Max',agent='claude',usd=100,day=4,person=own_u); self.assertEqual([code(t,'plan_set',**add) for t in (aud,ppl,plain,own)],[403,403,400,200])
  [p]=self.me(aud,'plan_worth').json()['plans']; self.assertEqual((p['person'],p['now']['state']),(own_u,'none')); self.assertEqual([code(t,'plan_delete',id=p['id']) for t in (aud,own)],[403,200])
  for op in ('plan_worth','plan_set','plan_delete'): self.assertNotIn(op,ops.DEVICE)
 def test_one_persons_plan_counts_their_computers_and_goes_with_them(self):
  _,u=self.make_admin('pl-one-'+self.t,''); store.plan_set('Theirs','claude',50,4,person=u); store.plan_set('Ours','claude',50,4); now=time.time(); start=pl._plan_periods(4,0,now)[0][0]
  self.addCleanup(self.gone,'pl-'+self.t); self.report(u,start+1,'a'); self.report('someone',start+1,'b')
  got={p['name']:p for p in store.plan_worth()['plans']}; self.assertEqual((got['Theirs']['now']['tokens'],got['Theirs']['person'],got['Ours']['now']['tokens']>=2_000_000),(1_000_000,u,True)); self.assertEqual(got['Ours']['left'],[]); self.assertEqual((got['Theirs']['now']['shared'],got['Ours']['now']['shared'],got['Ours']['now']['times']),(['Ours'],['Theirs'],None))   # that person's work is in both
  self.assertIn('Theirs',json.dumps(store.person_export(u),default=str)); store.person_offboard(u,confirm=True); store.person_data_delete(u,confirm=self.sure(u)); self.assertEqual([p['name'] for p in store.plan_worth()['plans']],['Ours'])
 def report(self,user,when,event):
  with store.connect() as c: c.execute("INSERT INTO usage_tokens(at,key,label,user,agent,model,input,event) VALUES(?,?,'x',?,'claude','claude-sonnet-4-6',1000000,?)",(when,'pl-'+self.t,user,event+self.t))
 def gone(self,key):
  with store.connect() as c: c.execute('DELETE FROM usage_tokens WHERE key=?',(key,))
 def sure(self,u):
  with store.connect() as c: return c.execute('SELECT name FROM users WHERE id=?',(u,)).fetchone()[0]

class PlanPageTests(unittest.TestCase):
 def test_the_script_is_on_the_portal_page_and_the_guide_is_there(self):
  page=(ROOT/'static/index.html').read_text('utf-8'); self.assertLess(page.index('static/js/usage-cost.js'),page.index('static/js/plans.js')); self.assertNotIn('innerHTML=',(ROOT/'static/js/plans.js').read_text('utf-8'))
  from hubweb.help_docs import help_group
  self.assertEqual(help_group('docs/does-my-plan-pay-off.md'),'guide'); self.assertTrue((ROOT/'docs/does-my-plan-pay-off.md').is_file())
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_portal_side(self):
  p=subprocess.run(['node',str(ROOT/'portal_tests'/'plans_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(p.returncode,0,p.stderr[-3000:]+p.stdout[-1000:])
