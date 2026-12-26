"""When there is room (hub 1.274.0; hubstore/plan_room.py, docs/when-there-is-room.md): marked work goes out only when a ticked plan would otherwise lose its allowance, one at a time
until a newer reading is there, only to an agent on that plan; a stale reading, another window, hours, a day's most and what stays for the owner hold it; a last day ends the wait."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import datetime, json, shutil, subprocess, time, unittest, unittest.mock
from pathlib import Path
import store
from hubstore import board as _board, plan_room as pr
from hubweb import operations
from hub_tests.board_cases import _Base, _t
from hub_tests.look_limit_cases import _clean as _look_clean
__all__=['RoomPlanTests','RoomBoardTests','RoomRoutineTests','RoomPageTests']
ROOT=Path(__file__).resolve().parents[1]; H=3600; D=86400
def _x(q,*a):
 with store.connect() as c: return c.execute(q,a).fetchall()
def _clean():
 _look_clean()
 for t in ('room_marks','room_routines','room_runs','usage_levels','plans'): _x('DELETE FROM '+t)
 _x('DELETE FROM meta WHERE key=?',pr.ROOM_META)

class RoomPlanTests(unittest.TestCase):
 """How one plan stands, on a clock of the test's own."""
 NOW=datetime.datetime(2027,3,25,12,0,tzinfo=datetime.timezone.utc).timestamp()   # a Thursday
 def setUp(self): _clean(); self.addCleanup(_clean)
 def state(self,now=None,today=0,conf=None,**m):
  """m: week or short = (left, hours until the reset, age of the reading in hours)."""
  now=now or self.NOW; meters={dict(week='seven_day',short='five_hour')[k]:dict(left=v[0],resets=now+v[1]*H if v[1] else None,at=now-(v[2] if len(v)>2 else 0)*H) for k,v in m.items()}
  with store.connect() as c: s=pr._rm_state(c,dict(id='agent:claude',name='Claude Code',agent='claude',meters=meters),dict(pr.ROOM_DEFAULTS,plans=['agent:claude'],**(conf or {})),now,today)
  return s
 def ok(self,want,**k): s=self.state(**k); self.assertEqual(s['state'],want,s['words']); return s
 def test_the_week_and_the_short_window(self):
  self.ok('open',week=(62,20)); s=self.ok('early',week=(62,45)); self.assertEqual(s['starts'],self.NOW+21*H); self.assertEqual(s['words'],'Claude Code resets Sat 09:00 UTC, 62 percent left, starts Fri 09:00 UTC at the earliest')
  self.ok('low',week=(40,20)); self.ok('open',week=(40.5,20)); self.ok('keep',week=(9,20)); self.ok('none'); self.ok('stale',week=(62,None)); self.ok('stale',week=(62,-1))
  self.ok('open',week=(80,100),short=(60,.5)); self.ok('early',week=(80,100),short=(60,3)); self.ok('low',week=(30,100),short=(90,.5))   # what the short window spends comes out of the week
  self.ok('open',short=(60,.5)); self.ok('low',short=(60,.5),conf=dict(short_hours=0)); self.ok('keep',week=(70,20),short=(5,4))   # nothing left for now
  self.assertEqual(self.ok('open',week=(62,20),short=(90,4))['meter'],'seven_day')
 def test_the_owners_share_of_the_week_holds_also_when_only_the_short_window_was_said_lately(self):
  self.ok('keep',week=(5,100,7),short=(90,.5)); self.ok('low',week=(30,100,7),short=(90,.5)); self.ok('keep',week=(0,None,1),short=(90,.5))   # it can only be less by now
  self.ok('open',week=(5,-2,7),short=(90,.5))   # that week is over
 def test_what_one_window_lost_says_nothing_about_the_other(self):
  """Five percent of the week can be all of the short window: without a new reading the next one waits as long as a reading of the short window counts."""
  for ago,had in ((60,80),(50,75),(40,70)): self.run_(ago,had,ago-1,5)
  self.run_(3,66,2); self.ok('reading',week=(66,20,2.5),short=(26,2,2.5)); self.ok('open',week=(66,20,2.5),short=(26,-1,2.5))
 def test_only_a_fresh_reading_counts(self):
  self.ok('open',week=(62,20,5.9)); s=self.ok('stale',week=(62,20,6.1)); self.assertIn('last said what it has left Thu 05:54 UTC',s['words']); self.ok('open',week=(62,20,7),short=(90,.5,1))
  with store.connect() as c: self.assertEqual(pr._rm_states(c,dict(pr.ROOM_DEFAULTS,plans=[]),self.NOW),[])
 def test_hours_follow_the_clock_when_it_changes(self):
  """In Berlin the clocks go forward on 28 March 2027: 22:00 is 21:00 UTC the day before and 20:00 UTC after."""
  conf=dict(hours=dict(start='22:00',end='06:00'),tz='Europe/Berlin'); before=datetime.datetime(2027,3,27,12,0,tzinfo=datetime.timezone.utc).timestamp(); after=before+D
  s=self.ok('early',now=before,week=(62,20),conf=conf); self.assertEqual(s['starts'],before+9*H); self.assertIn('starts Sat 22:00 (Europe/Berlin)',s['words'])
  s=self.ok('early',now=after,week=(62,20),conf=conf); self.assertEqual(s['starts'],after+8*H); self.ok('open',now=before+10*H,week=(62,20),conf=conf); s=self.ok('hours',now=before,week=(62,5),conf=conf); self.assertIsNone(s['starts'])
  with store.connect() as c: self.assertEqual(pr._rm_midnight(dict(tz='Europe/Berlin'),after),datetime.datetime(2027,3,27,23,0,tzinfo=datetime.timezone.utc).timestamp())
 def test_the_most_a_day(self): self.ok('open',today=4,week=(62,20)); self.ok('day',today=5,week=(62,20))
 def run_(self,ago,had,end,used=None,resets=20): _x("INSERT INTO room_runs(plan,what,ref,at,meter,had,resets,ended,used) VALUES('agent:claude','task','x',?,'seven_day',?,?,?,?)",self.NOW-ago*H,had,self.NOW+resets*H,self.NOW-end*H,used)
 def test_one_at_a_time_until_a_newer_reading(self):
  self.run_(2,70,1); self.ok('reading',week=(70,20,1.5)); self.ok('open',week=(64,20,.5))
  with store.connect() as c: pr._rm_state(c,dict(id='agent:claude',name='C',agent='claude',meters=dict(seven_day=dict(left=64,resets=self.NOW+20*H,at=self.NOW-.5*H))),dict(pr.ROOM_DEFAULTS),self.NOW,0,True)
  self.assertEqual([r['used'] for r in _x('SELECT used FROM room_runs')],[6])
 def test_what_earlier_ones_took_lets_the_next_go_without_a_new_reading(self):
  for ago,had in ((60,80),(50,75),(40,70)): self.run_(ago,had,ago-1,5)
  self.run_(3,66,2); self.ok('open',week=(66,20,2.5))   # 66 less 5 is still more than 40
  self.run_(2,66,1); self.run_(1.5,66,1); self.run_(1,66,.9); self.run_(.8,66,.5); self.run_(.7,66,.5); self.ok('reading',week=(66,20,3.5))   # six times 5: 36 are left at best
 def test_a_reset_that_moved_or_a_number_that_went_up_teaches_nothing(self):
  self.run_(3,50,2); self.run_(3,50,2,resets=1); self.ok('open',week=(90,20,1))
  with store.connect() as c: pr._rm_state(c,dict(id='agent:claude',name='C',agent='claude',meters=dict(seven_day=dict(left=90,resets=self.NOW+20*H,at=self.NOW-H))),dict(pr.ROOM_DEFAULTS),self.NOW,0,True)
  self.assertEqual([r['used'] for r in _x('SELECT used FROM room_runs')],[-1,-1])

class _Room(_Base):
 def setUp(self):
  super().setUp(); _clean(); self.addCleanup(_clean); self.e1=store.board_agent_set(self.w1,'worker','codex',max_parallel=9)['id']; self.e2=store.board_agent_set(self.w2,'worker','claude',max_parallel=9)['id']; store.board_settings_set(review='off',parallel=20)
 def read(self,left=62,hours=20,key=None,agent='claude',meter='seven_day',ago=0):
  now=time.time(); _x('INSERT INTO usage_levels(target,agent,meter,remaining,resets,at,source) VALUES(?,?,?,?,?,?,?) ON CONFLICT(target,agent,meter) DO UPDATE SET remaining=excluded.remaining,resets=excluded.resets,at=excluded.at',key or self.w2,agent,meter,left,now+hours*H,now-ago,'agent')
 def on(self,*plans,**k): return store.plan_room_set(plans=list(plans or ('agent:claude',)),**k)
 def add(self,title='Tidy',room=True,**k): return store.board_task_add(title,'','',kind=k.pop('kind','task'),**(dict(room=dict(k.pop('by',{}) or {},tz='')) if room else {}),**k)['id']
 def tick(self): return store.board_tick()
 def st(self,*ids): return [_t(i)['status'] for i in ids]
 def over(self,t):
  h=_t(t)['handoff']; key=_x('SELECT to_device FROM prompt_handoffs WHERE id=?',h)[0][0]; store.prompt_handoff_claim(key,h); store.prompt_handoff_reply(key,h,'Done.'); _x('UPDATE prompt_handoffs SET finished=finished-5 WHERE id=?',h); _x("UPDATE usage_levels SET at=at-9"); self.tick(); self.assertEqual(self.st(t),['done'])

class RoomBoardTests(_Room):
 def test_nothing_goes_out_before_a_plan_is_ticked(self):
  self.read(); a=self.add(); b=self.add('Now',room=False); self.tick(); self.assertEqual(self.st(a,b),['todo','underway']); t=_t(a); self.assertIn('no plan is chosen for it yet',t['note']); self.assertEqual((t['held'],t['room']['waits'],t['room']['plans']),('room',True,[]))
  g=store.plan_room_get(); self.assertEqual([(p['id'],p['ticked'],p['state']) for p in g['plans']],[('agent:claude',False,'open'),('agent:codex',False,'none')]); self.assertEqual((g['marked'],g['ran']),(1,0))
  self.on(); self.tick(); t=_t(a); self.assertEqual((t['status'],t['assignee']),('underway',self.e2)); self.assertIn('There is room: 62 percent left before the reset',[e['text'] for e in t['events']])
 def test_one_after_the_other_and_only_on_that_plan(self):
  self.on(); self.read(); ids=[self.add(f'T{i}') for i in range(3)]; self.tick(); self.tick(); self.assertEqual(sorted(self.st(*ids)),['todo','todo','underway']); [a]=[i for i in ids if self.st(i)==['underway']]; [b,c]=[i for i in ids if i!=a]
  self.assertIn('One goes at a time',_t(b)['note']); self.over(a); self.tick(); self.assertEqual(self.st(b,c),['todo','todo']); self.assertIn('waits for a new reading',_t(b)['note'])
  self.read(58); self.tick(); self.assertEqual(sorted(self.st(b,c)),['todo','underway']); self.assertEqual([_t(i)['assignee'] for i in (a,b,c) if _t(i)['assignee']],[self.e2]*2); self.assertEqual(_x('SELECT used FROM room_runs ORDER BY id')[0]['used'],4)
 def test_an_agent_with_no_plan_or_another_model_gets_none(self):
  self.on(); self.read(); store.board_agent_set(self.w2,'worker','claude','openrouter/glm',id=self.e2); a=self.add(); store.board_settings_set(any_agent=False); self.tick(); self.assertEqual(self.st(a),['todo']); self.assertIn('no agent on it can take this now',_t(a)['note']); self.assertIn('its model is not on the plan',_t(a)['note'])
  store.board_agent_set(self.w2,'worker','claude','sonnet',id=self.e2); self.tick(); self.assertEqual(self.st(a),['underway'])
 def test_the_reading_never_comes_then_the_last_day_and_send_it_now(self):
  self.on(); a=self.add(by=dict(by=time.time()+2*D)); b=self.add('Other'); self.tick(); self.assertEqual(self.st(a,b),['todo','todo']); self.assertIn('Claude Code has not said yet what it has left',_t(a)['note'])
  _x('UPDATE room_marks SET by_at=? WHERE task=?',time.time()-1,a); self.tick(); self.assertEqual(self.st(a,b),['underway','todo']); self.assertFalse(_t(a)['room']['waits']); store.board_task_go(b); self.tick(); self.assertEqual(self.st(b),['underway']); self.assertEqual(_x('SELECT * FROM room_runs'),[])   # neither went out on room
 def test_the_reset_passes_while_a_task_runs(self):
  self.on(); self.read(62,.5); a=self.add(); b=self.add('Next'); self.tick(); self.assertEqual(sorted(self.st(a,b)),['todo','underway']); first,then=(a,b) if self.st(a)==['underway'] else (b,a); _x('UPDATE usage_levels SET resets=?',time.time()-1); self.over(first); self.tick()
  self.assertIn('it has reset since',_t(then)['note']); self.read(100,167); self.tick(); self.assertEqual(self.st(then),['todo']); self.assertIn('at the earliest',_t(then)['note'])
 def test_two_plans_written_down(self):
  one=store.plan_set(name='Mine',agent='claude',usd=100,day=1,keys=[self.w2])['id']; two=store.plan_set(name='Work',agent='claude',usd=20,day=1,keys=[self.w1])['id']; store.board_agent_set(self.w1,'worker','claude',id=self.e1,max_parallel=9)
  self.read(30,20,self.w2); self.read(80,20,self.w1); self.assertEqual({p['name']:p['state'] for p in store.plan_room_get()['plans']},{'Mine':'low','Work':'open'}); self.on(one,two); a=self.add(); self.tick(); self.assertEqual((self.st(a),_t(a)['assignee']),(['underway'],self.e1))
  self.assertEqual(_x('SELECT plan FROM room_runs')[0]['plan'],two); self.on(one); b=self.add('Later'); self.tick(); self.assertIn('Mine has 30 percent left',_t(b)['note'])
 def test_several_computers_share_one_number(self):
  store.board_agent_set(self.w1,'worker','claude',id=self.e1,max_parallel=9); self.on(); self.read(80,20,self.w1,ago=300); self.read(30,20,self.w2); a=self.add(); self.tick(); self.assertEqual(self.st(a),['todo']); self.assertIn('30 percent left',_t(a)['note'])   # the newest reading holds for both
 def test_an_item_waits_before_it_is_planned_and_its_tasks_each_for_themselves(self):
  self.on(); es=store.board_agent_set(self.s,'strong','claude','opus')['id']; i=self.add('Item',kind='item'); self.tick(); self.assertEqual(self.st(i),['todo']); self.read(); self.tick(); self.assertEqual(self.st(i),['underway'])
  h=_t(i)['handoff']; store.prompt_handoff_claim(self.s,h); store.prompt_handoff_reply(self.s,h,json.dumps(dict(tasks=[dict(title='A',detail='a'),dict(title='B',detail='b')]))); self.tick(); kids=[k['id'] for k in _t(i)['tasks']]; self.assertEqual(sorted(self.st(*kids)),['todo','underway']); self.assertEqual([_t(k)['room']['own'] for k in kids],[False,False]); self.assertTrue(es)
 def test_a_task_that_was_out_before_waits_when_it_is_marked_now(self):
  self.on(); a=self.add(room=False); _x('UPDATE board_tasks SET sent=?,tries=1 WHERE id=?',time.time()-900,a); store.board_room_set([a]); self.tick(); self.assertEqual(self.st(a),['todo'],'sent at once although it was marked'); self.assertTrue(_t(a)['room']['waits'])
  self.read(); self.tick(); self.assertEqual(self.st(a),['underway']); _x("UPDATE prompt_handoffs SET status='failed',reply='It broke',finished=? WHERE id=?",time.time(),_t(a)['handoff']); _x("UPDATE usage_levels SET remaining=5"); self.tick(); self.tick(); self.assertNotIn('Waits for room',_t(a)['note'])   # another try goes as always
 def test_nothing_marked_goes_out_when_the_room_cannot_be_worked_out(self):
  self.on(); self.read(); a=self.add(); b=self.add('Now',room=False)
  with unittest.mock.patch.object(pr,'_rm_states',side_effect=RuntimeError('odd zone')): self.tick(); got={r['id']:(r['status'],r['note']) for r in _x('SELECT id,status,note FROM board_tasks WHERE id IN (?,?)',a,b)}; self.assertEqual((got[a][0],got[b][0]),('todo','underway')); self.assertIn('could not be worked out',got[a][1])
  self.tick(); self.assertEqual(self.st(a),['underway'])
 def test_a_rules_item_that_waits_for_room_holds_no_place(self):
  store.look_limit_set(1); i=store.board_add('rule:er_1','By a rule','x')['id']; k=self.add('Kid',room=False); _x("UPDATE board_tasks SET status='underway' WHERE id=?",i); _x('UPDATE board_tasks SET product=? WHERE id=?',i,k); store.board_room_set([i]); b=self.add('Now',room=False); self.tick(); self.assertEqual(self.st(k,b),['todo','underway'])
 def test_a_run_that_nobody_took_does_not_keep_the_next_week_waiting(self):
  self.on(); self.read(62,20); a=self.add(); b=self.add('Next'); self.tick(); [out]=[i for i in (a,b) if self.st(i)==['underway']]; [then]=[i for i in (a,b) if i!=out]
  _x('UPDATE room_runs SET resets=?',time.time()-60); self.read(); self.tick(); self.assertEqual(self.st(then),['underway'],_t(then)['note'])
 def test_opencode_gets_no_marked_work(self): self.assertFalse(pr._rm_model('opencode','')); self.assertTrue(pr._rm_model('claude','')); self.assertTrue(pr._rm_model('gemini',''))
 def test_the_limit_on_what_waits_holds_too_and_waiting_for_room_takes_no_place(self):
  self.on(); self.read(); store.look_limit_set(1); a=self.add(); b=self.add('Now',room=False); self.tick(); self.assertEqual(sorted(self.st(a,b)),['todo','underway']); [w]=[i for i in (a,b) if self.st(i)==['todo']]; self.assertEqual(_t(w)['held'],'look')
 def test_several_at_once_and_what_is_refused(self):
  a,b=self.add(room=False),self.add('B',room=False); got=store.board_room_set([a,b],by=time.time()+D,tz='Europe/Berlin'); self.assertEqual(got,dict(changed=2,ticked=False)); self.assertTrue(all(_t(x)['room']['own'] for x in (a,b))); self.assertEqual(store.board_room_set([a],False)['changed'],1); self.assertIsNone(_t(a)['room'])
  for bad in (dict(ids=[]),dict(ids='x'),dict(ids=['nope']),dict(ids=[b],by=5),dict(ids=[b],by=time.time()+400*D),dict(ids=[b],on=1),dict(ids=[b],tz='No Zone!')):
   with self.assertRaises(ValueError,msg=str(bad)): store.board_room_set(**bad)
  for bad in (dict(from_left=4),dict(keep=60),dict(plans=['nope']),dict(hours=dict(start='9',end='10:00')),dict(most_day=0),dict(tz='Nowhere/Land')):
   with self.assertRaises(ValueError,msg=str(bad)): store.plan_room_set(**bad)
  store.board_task_set(b,status='cancelled')
  with self.assertRaisesRegex(ValueError,'still waits in To do'): store.board_room_set([b])
  with self.assertRaisesRegex(ValueError,'Only the portal'): store.board_add(self.w1,'x',kind='task',room={})
 def test_who_may_and_what_the_week_and_the_digest_say(self):
  for n in ('plan_room_get','plan_room_set','board_room_set','routine_room_set'): self.assertIn(n,operations.ADMIN); self.assertNotIn(n,operations.DEVICE)
  self.assertIn('plan_room_get',store.ROLE_OPS['auditor']); self.assertFalse({'plan_room_set','board_room_set'}&store.ROLE_OPS['security'])
  a=self.add('Tidy the notes'); self.tick(); w=store.week_runs(); self.assertEqual([(x['kind'],x['id'],x['name']) for x in w['when_room']],[('task',a,'Tidy the notes')]); self.assertTrue(w['when_room'][0]['words'].startswith('no plan is chosen')); self.assertFalse([i for d in w['days'] for i in d['items'] if i['id']==a])
  self.assertEqual(store.week_runs(_actor=dict(role='auditor'))['when_room'],[]); self.assertEqual([x['id'] for x in store.upcoming_runs()['when_room']],[a]); self.on(); self.read(); self.tick(); self.assertEqual(self.st(a),['underway'])
  d=store._wd_build(time.time()-7*D,time.time()+1); self.assertEqual(d['room'],1); self.assertIn('1 task ran on allowance that would have been lost.',d['body']); store.board_task_set(a,status='cancelled'); store.board_task_remove(a); self.assertEqual(_x('SELECT * FROM room_marks'),[])

class RoomRoutineTests(_Room):
 def routine(self,**k):
  r=store.routine_save(**{**dict(name='Weekly '+self.t,prompt='Look around',to=self.w2,agent='claude',schedule='every 6h'),**k})['id']
  def away():
   for q in ('DELETE FROM routine_runs WHERE routine=?','DELETE FROM recipes WHERE routine=?','DELETE FROM routines WHERE id=?'): _x(q,r)
  self.addCleanup(away); return r
 def due(self,r): _x('UPDATE routines SET next_run=? WHERE id=?',time.time()-5,r); return store.routines_tick()
 def one(self,r): return next(x for x in store.routines_list()['routines'] if x['id']==r)
 def test_a_marked_routine_waits_once_and_runs_when_there_is_room(self):
  self.on(); r=self.routine(); v=store.routine_room_set(r,True); self.assertIsNone(v['room']['due']); self.assertEqual([x['outcome'] for x in self.due(r)],['waits']); self.due(r); self.assertIn('has not said yet',self.one(r)['room']['words']); self.assertEqual(self.one(r)['runs'],0)
  self.assertEqual([x['id'] for x in store.week_runs()['when_room']],[r]); self.assertFalse([i for d in store.week_runs()['days'] for i in d['items'] if i['id']==r]); self.read(); got=store.routines_tick(); self.assertEqual([x['outcome'] for x in got],['sent']); self.assertIsNone(self.one(r)['room']['due'])
  self.assertEqual(store.routines_tick(),[]); self.assertEqual([(x['what'],x['ref']) for x in _x('SELECT * FROM room_runs')],[('routine',r)]); a=self.add(); self.tick(); self.assertEqual(self.st(a),['todo']); self.assertIn('One goes at a time',_t(a)['note'])
 def test_no_page_gives_it_a_time_and_a_rule_does_not_say_it_was_sent(self):
  from hubstore import event_rules as er, self_runs as sr
  self.on(); r=self.routine(); row=lambda: next(x for x in sr.self_runs_of(None)['rows'] if x['kind']=='routine' and x['id']==r)
  self.assertTrue(row()['next']); store.routine_room_set(r,True); self.assertEqual((row()['next'],row()['next_says']),(None,'From its time on, when there is room'))
  self.due(r); self.assertEqual((row()['next'],row()['next_says']),(None,'As soon as there is room')); got=store.routine_run_rule(r); self.assertEqual(got['outcome'],'waits')
  with unittest.mock.patch.object(er,'_maintainer',lambda *a: ''),unittest.mock.patch.object(er,'_held',lambda *a: ''): self.assertEqual(er._act(dict(id='er_x',project='',by_user='',action='routine',params=json.dumps(dict(routine=r))),{},time.time())[:2],('done','The routine waits for room in its plan'))
 def test_run_now_and_what_cannot_wait(self):
  r=self.routine(); store.routine_room_set(r,True); self.assertEqual(store.routine_run(r)['outcome'],'sent'); store.routine_room_set(r,False); self.assertNotIn('room',self.one(r))
  for k,why in ((dict(agent=''),'Name the agent first'),(dict(schedule=''),'with a schedule')):
   with self.assertRaisesRegex(ValueError,why): store.routine_room_set(self.routine(**k),True)
  p=store.create_project('Recipe '+self.t)['id']; save(p,{'a.md':'1'},'s')
  with self.assertRaisesRegex(ValueError,'uses no agent'): store.routine_room_set(self.routine(recipe=dict(project=p,kind='status')),True)
 def test_deleted_and_brought_back(self):
  r=self.routine(); store.routine_room_set(r,True); undo=store.routine_delete(r,undo=True)['undo']; self.assertEqual(_x('SELECT * FROM room_routines'),[]); store.undo_restore(undo); self.assertIn('room',self.one(r))

@unittest.skipUnless(shutil.which('node'),'needs Node')
class RoomPageTests(_Room):
 def test_as_a_person_does_it(self):
  """The real page scripts asking a real local server."""
  import server
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app)
  def page(step,**at):
   p=subprocess.run(['node',str(ROOT/'portal_tests'/'plan_room_live.js'),url,step,json.dumps(at)],capture_output=True,text=True,timeout=120); self.assertEqual(p.returncode,0,step+': '+p.stderr[-3500:]+p.stdout[-500:])
  page('empty'); self.read(); page('add',title='Tidy '+self.t); [item]=[t['id'] for t in store.board_list()['items'] if t['title']=='Tidy '+self.t]; self.assertTrue(_t(item)['room']['own']); store.board_task_set(item,status='cancelled')
  a=self.add('Tidy '+self.t); self.tick(); page('task',task=a); page('settings'); self.assertEqual(store.plan_room_get()['ticked'],['agent:claude']); page('week',name='Tidy '+self.t)
  page('go',task=a); self.tick(); self.assertEqual(self.st(a),['underway'])
