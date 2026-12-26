"""Stop at a price (hub 1.257.0; hubstore/cost_stops.py, hubweb/price_ops.py, docs/stop-at-a-price.md): one steer once the reports of a run pass the limit, what
comes back needs a person and nothing unfinished goes in by itself, going on, an item's limit over its tasks, who can keep a limit, older clients, and nothing
at all changes without one. Clients are stood in for by the calls they make; client/tests/test_run_cost.py has the other side."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import http.client, http.server, importlib.util, io, json, os, secrets, shutil, signal, subprocess, sys, tempfile, threading, time
import store
from hubstore import board as _board, board_live, cost_stops as cs, route_rules as _rr, usage_cost as uc
from hub_tests.admins_cases import AdminBase
from hub_tests.board_cases import _Base, _listen, _t
from hub_tests.teamwork_users_cases import single
from hub_tests.usage_cost_cases import reset_usage
__all__=['CostStopTests','CostItemTests','CostWhoTests','CostNothingChangesTests','CostRightsTests','CostPageTests','CostLivePageTests','CostGatewayTests','CostRealRunTests']
ROOT=Path(__file__).resolve().parents[1]
NEW,OLD='aihub-1.97.0','aihub-1.96.0'
TABLES=('cost_limits','cost_stops','board_live','board_steers','board_live_can','board_early','board_skip','cl_reports','cl_attempts','board_attempts','change_proposals','cost_gone','cost_apart')
def _x(q,*a):
 with store.connect() as c: return [dict(r) for r in c.execute(q,a).fetchall()]
class _Cost(_Base):
 def setUp(self):
  super().setUp(); single(); reset_usage(); self.addCleanup(reset_usage); self.gone(); self.addCleanup(self.gone); self.seq=0
  for k in (self.w1,self.w2,self.s): self.client(k,NEW)
 def gone(self):
  for t in TABLES: _x(f'DELETE FROM {t}')
  _x("DELETE FROM meta WHERE key='cost_count'"); _x("DELETE FROM cl_state WHERE name='last_attempt'")
 def client(self,key,version): _x('UPDATE tokens SET info=? WHERE id=?',json.dumps(dict(client=version)),key)
 def crew(self,review='worker',**more):
  """Claude Code on two computers and a supervisor: agents whose cost can be counted."""
  self.e1=store.board_agent_set(self.w1,'worker','claude')['id']; self.e2=store.board_agent_set(self.w2,'worker','claude')['id']; self.es=store.board_agent_set(self.s,'strong','claude')['id']; store.board_settings_set(review=review,**more)
 def offers(self): return [(k,w) for k in (self.w1,self.w2,self.s) for w in store.prompt_handoffs_poll(k)['waiting'] if w['from_device']=='web']
 def take(self,tid=None):
  """The board looks, and a computer takes what it sent out for this task: (key, hand-off id, the claim's answer)."""
  store.board_tick(); hid=_t(tid)['handoff'] if tid else None
  key,w=next((k,w) for k,w in self.offers() if not hid or w['id']==hid); got=store.prompt_handoff_claim(key,w['id'],lease=False)
  store.prompt_handoff_live(key,w['id'],'',state='running',can=['wrap','price','count'] if self.version(key)==NEW else ['wrap']); return key,w['id'],got
 def version(self,key): return json.loads(_x('SELECT info FROM tokens WHERE id=?',key)[0]['info'])['client']
 def task(self,usd=2,**kw): return store.board_task_add('Tidy '+secrets.token_hex(3),'Make it short.',kind='task',**({'stop_at':usd} if usd else {}),**kw)['id']
 def report(self,key,hid,dollars,event='e',seq=None,final=False,model='claude-sonnet-4-6',**kw):
  """The run so far used so many dollars, at 3 dollars a million input tokens."""
  self.seq+=1; return store.usage_tokens_report(key,[dict(input=round(dollars/3*1e6),model=model,agent='claude',session=hid,event=event,handoff=hid,seq=self.seq if seq is None else seq,final=final,**kw)])
 def steers(self,key,hid): return [(s['kind'],s['text']) for s in store.prompt_handoff_live(key,hid,'')['steers']]
 def done(self,key,hid,result='done',detail='',text='I got as far as the parser.'):
  """The client stopped the run (or could not) and sends back what there is."""
  ids=[r['id'] for r in _x("SELECT id FROM board_steers WHERE handoff=? AND text='price'",hid)]
  store.prompt_handoff_live(key,hid,'',state='ended',done=[dict(id=i,result=result,detail=detail) for i in ids]); store.prompt_handoff_reply(key,hid,text); store.board_tick()
 def said(self,tid): return ' | '.join(e['text'] for e in _t(tid)['events'])

class CostStopTests(_Cost):
 def test_two_reports_past_the_limit_make_one_steer_and_the_task_needs_you(self):
  self.crew(); tid=self.task(); key,hid,got=self.take(tid); self.assertEqual((got.get('count'),got.get('count_must'),got.get('carry_on')),(True,True,None))
  self.report(key,hid,1.32); self.assertEqual(self.steers(key,hid),[]); c=_t(tid)['cost']; self.assertEqual((c['own'],c['limits'][0]['spent'],c['counting'],c['missed'],c['stopped']),(2,1.32,1,0,None))
  self.report(key,hid,2.14); self.report(key,hid,2.2); self.assertEqual(self.steers(key,hid),[('wrap','price')]); self.assertEqual(len(_x('SELECT * FROM board_steers')),1)
  with self.assertRaisesRegex(ValueError,'being stopped'): store.board_steer(tid,'pause')
  n=len(self.offers()); self.done(key,hid); t=_t(tid); self.assertEqual((t['status'],t['note'],t['result'],t['tries'],t['avoid']),('needs_you','Stopped at about $2.20, your limit was $2.00','I got as far as the parser.',0,[]))
  self.assertEqual((t['cost']['stopped']['spent'],t['cost']['stopped']['usd']),(2.2,2)); self.assertEqual(len(self.offers()),n,'no review by itself'); self.assertIsNone(t['last_failure']); self.assertIn('The agent stopped at its price',self.said(tid))
  self.assertEqual([r['cause'] for r in _x('SELECT * FROM board_failure_causes WHERE task=?',tid)],[])
 def test_a_late_a_repeated_and_a_lower_report_change_nothing_and_one_after_the_answer_starts_nothing(self):
  self.crew(review='off'); tid=self.task(); key,hid,_=self.take(tid); self.report(key,hid,1.5,seq=5); self.report(key,hid,9,seq=4); self.report(key,hid,9,seq=5); self.assertEqual(self.steers(key,hid),[]); self.assertEqual(_t(tid)['cost']['limits'][0]['spent'],1.5)
  store.prompt_handoff_reply(key,hid,'Done.'); store.board_tick(); self.assertEqual(_t(tid)['status'],'done'); self.report(key,hid,5,seq=9); self.assertEqual((_x('SELECT * FROM board_steers'),_t(tid)['status']),([],'done'))
 def test_a_model_without_a_price_stops_it_and_a_price_lets_it_go_on(self):
  self.crew(); tid=self.task(); key,hid,_=self.take(tid); self.report(key,hid,.3,model='sky-2'); self.assertEqual(self.steers(key,hid),[('wrap','price')]); self.done(key,hid); t=_t(tid)
  self.assertIn('sky-2 has no price, so its limit of $2.00 can',t['note']); self.assertEqual((t['cost']['bare'],t['cost']['stopped']['bare']),('sky-2','sky-2'))
  with self.assertRaisesRegex(ValueError,'Set a price for sky-2 first'): store.cost_go_on(tid,2)
  store.usage_price_set('sky-2',3,3); store.cost_go_on(tid,2); self.assertEqual(_t(tid)['cost']['own'],2); self.take(tid)   # not reached, so the limit stays what it was
 def test_a_staged_half_change_stays_staged_although_reviewed_work_merges_by_itself(self):
  self.crew(review='off',merge_reviewed=True); tid=self.task(); key,hid,_=self.take(tid); self.report(key,hid,2.1); self.steers(key,hid); ref='c'+secrets.token_hex(4)
  row={r['name']:'' if 'TEXT' in r['type'].upper() else 0 for r in _x('PRAGMA table_info(change_proposals)')}; row.update(id=ref,project='p',state='open',base_rev=1,files=1,removes=0,created=1,updated=1,edits='[]')
  _x(f"INSERT INTO change_proposals({','.join(row)}) VALUES({','.join('?'*len(row))})",*row.values()); _x('UPDATE prompt_handoffs SET worker_proposal=? WHERE id=?',ref,hid)
  with unittest.mock.patch.object(_board,'_merge',side_effect=AssertionError('it must not land')): self.done(key,hid)
  self.assertEqual((_t(tid)['status'],_x('SELECT state FROM change_proposals WHERE id=?',ref)[0]['state']),('needs_you','open'))
 def test_a_limit_set_while_it_runs_holds_for_that_run(self):
  self.crew(); tid=self.task(None); key,hid,got=self.take(tid); self.assertNotIn('count',got); live=lambda: store.prompt_handoff_live(key,hid,'',can=['wrap','price','count']); self.assertNotIn('count',live())
  got=store.cost_limit_set(tid,1); self.assertEqual((got['loose'],got['counting']),([],1)); r=live(); self.assertEqual((r['count'],r['count_must']),(True,True)); live(); self.assertEqual(self.said(tid).count('counted from here on, with what it used already'),1)
  self.report(key,hid,1.4); self.assertEqual(self.steers(key,hid),[('wrap','price')]); self.done(key,hid); self.assertEqual(_t(tid)['note'],'Stopped at about $1.40, your limit was $1.00'); self.assertEqual(self.offers(),[])
  t2=self.task(None); key,hid,_=self.take(t2); store.cost_limit_set(t2,1); live(); store.cost_limit_set(t2,0); self.assertEqual({k:v for k,v in live().items() if k.startswith('count')},dict(count_must=False)); self.assertEqual(self.steers(key,hid),[])
  p,(a,)=CostItemTests.item(self,None,1); key,hid,_=self.take(a); store.cost_limit_set(p,1); self.assertTrue(live()['count_must'])   # an item's limit too
 def test_a_run_that_cannot_be_counted_any_more_is_said_plainly(self):
  self.crew(review='off'); tid=self.task(None); key,hid,_=self.take(tid); store.prompt_handoff_live(key,hid,'',can=['wrap','price']); got=store.cost_limit_set(tid,1); self.assertEqual((got['loose'],got['counting']),(["what its agent uses can't be read in the middle of a run"],0)); self.assertNotIn('count',store.prompt_handoff_live(key,hid,'',can=['wrap','price']))
  self.assertIn("Not the run that is out now (what its agent uses can't be read in the middle of a run): from the next one on",self.said(tid)); self.client(key,OLD); self.assertRegex(_t(tid)['cost']['loose'][0],r'needs aihub-1\.97\.0$'); self.client(key,NEW)
  store.board_task_set(tid,restart=True); k,h,got=self.take(tid); self.assertTrue(got['count_must']); self.assertEqual(_t(tid)['cost']['loose'],[])
 def test_a_limit_raised_before_the_computer_was_told_counts(self):
  self.crew(); tid=self.task(1); key,hid,_=self.take(tid); self.report(key,hid,1.2); store.cost_limit_set(tid,1.1); store.cost_limit_set(tid,50); self.assertEqual(self.steers(key,hid),[]); self.assertIn('It goes on after all',self.said(tid)); self.report(key,hid,51); self.assertEqual(self.steers(key,hid),[('wrap','price')])
  store.cost_limit_set(tid,99); self.assertEqual(self.steers(key,hid),[('wrap','price')])   # it was told: it is stopping
  self.done(key,hid); p,(a,b)=CostItemTests.item(self,1,2); k,h,_=self.take(a); k2,h2,_=self.take(b); self.report(k,h,1.2,event='i'); self.steers(k,h); self.done(k,h); store.cost_go_on(p,5); self.assertEqual(self.steers(k2,h2),[])   # Go on on the item, while its other run is not told yet
 def test_go_on_after_the_limit_was_taken_off(self):
  self.crew(review='off'); tid=self.task(1); key,hid,_=self.take(tid); self.report(key,hid,1.2); self.steers(key,hid); store.cost_limit_set(tid,0); self.done(key,hid); c=_t(tid)['cost']; self.assertEqual((c['limits'],c['stopped']['spent']),([],1.2)); got=store.cost_go_on(tid,1); self.assertEqual((got['went'],got['more'],_t(tid)['cost'],_t(tid)['status']),([tid],0,None,'todo'))
 def test_a_computer_whose_clock_is_ahead_is_counted(self):
  self.crew(); tid=self.task(1); key,hid,_=self.take(tid); self.report(key,hid,5,at=time.time()+5400); self.assertEqual(self.steers(key,hid),[('wrap','price')]); self.assertLessEqual(_x('SELECT at FROM usage_tokens')[0]['at'],time.time())
 def test_going_on_takes_back_the_half_change_the_stopped_run_had_staged_and_only_that(self):
  import base64
  self.crew(review='off'); store.board_settings_set(merge_reviewed=False); p=store.create_project('Shop '+self.t)['id']; store.checkpoint(p,0,'first',files={x:base64.b64encode(b'one\n').decode() for x in ('a.txt','b.txt')}); rev=_x('SELECT revision FROM projects WHERE id=?',p)[0]['revision']
  stage=lambda k,h,path,new,**kw: store.propose_change(p,rev,'worker_x edits',[dict(path=path,old='one',new=new)],auth=k,worker_handoff=h,**kw)
  store.board_agent_remove(self.e2); store.board_agent_remove(self.es); own=stage.__call__; other=store.propose_change(p,rev,'By hand',[dict(path='b.txt',old='one',new='mine')],auth=self.w1)['id']
  for way in ('go on','by hand'):
   with self.subTest(way):
    tid=self.task(1,project_id=p); k,h,_=self.take(tid); half=own(k,h,'a.txt','half')['id']; self.report(k,h,1.2,event=way); self.steers(k,h); self.done(k,h,text='Staged '+half); self.assertEqual(_t(tid)['status'],'needs_you')
    if way=='go on': store.cost_go_on(tid,1)
    else: store.board_task_set(tid,status='todo'); store.cost_limit_set(tid,5)
    k2,h2,_=self.take(tid); self.assertEqual(k2,k); state=lambda x: _x('SELECT state FROM change_proposals WHERE id=?',x.split(':')[1])[0]['state']; self.assertEqual((state(half),state(other)),('withdrawn','open')); self.assertIn(f'({half}, 1 file) no longer waits for approval',self.said(tid)); self.assertEqual(_t(tid)['cost']['kept'],[half])
    self.assertIn('+half',store.review_diff(half)['files'][0]['diff']); self.assertTrue(own(k2,h2,'a.txt','whole',integration_preview=True)['check']); whole=own(k2,h2,'a.txt','whole')['id']; store.board_task_set(tid,status='cancelled'); store.proposal_withdraw(whole,k2)
 def test_a_stopped_half_change_stays_out_of_the_check_of_other_tasks(self):
  """While the stopped task waits for a person, another task of that computer in the project is checked without its half change, and may touch the same file."""
  import base64
  self.crew(review='off'); p=store.create_project('Half '+self.t)['id']; store.checkpoint(p,0,'first',files={n:base64.b64encode(b'one').decode() for n in ('a.txt','b.txt')}); a=self.task(1,project_id=p); k,h,_=self.take(a)
  store.propose_change(p,1,'half',[dict(path='a.txt',old='one',new='HALF')],auth=k,worker_handoff=h); self.report(k,h,1.2); self.steers(k,h); self.done(k,h); self.assertEqual(_t(a)['status'],'needs_you')
  b=self.task(None,project_id=p); k2,h2,_=self.take(b); self.assertEqual(k2,k); look=lambda path: store.propose_change(p,1,'x',[dict(path=path,old='one',new='2')],auth=k2,worker_handoff=h2,integration_preview=True)
  self.assertEqual(set(look('b.txt')['texts']),{'b.txt'}); self.assertEqual(look('a.txt')['texts']['a.txt'],'2')
 def test_a_stop_nobody_confirmed_counts_as_stopped(self):
  self.crew(); tid=self.task(); key,hid,_=self.take(tid); self.report(key,hid,3); store.prompt_handoff_reply(key,hid,'Half of it.'); store.board_tick(); self.assertEqual((_t(tid)['status'],_t(tid)['result']),('needs_you','Half of it.'))
 def test_a_run_that_had_ended_by_itself_is_finished_work_but_no_review_starts(self):
  self.crew(); tid=self.task(); key,hid,_=self.take(tid); self.report(key,hid,2.14,final=True); self.steers(key,hid); self.done(key,hid,'failed','The agent had already finished its run','All of it.'); store.board_tick(); t=_t(tid)
  self.assertEqual((t['status'],t['result']),('needs_you','All of it.')); self.assertIn('about $2.14 of its limit of $2.00 is used',t['note']); self.assertEqual(self.offers(),[]); self.assertIn('ended by itself before it could be stopped',self.said(tid))
  store.cost_go_on(tid,1); t=_t(tid); self.assertEqual((t['status'],t['cost']['own']),('review',3.14)); store.board_tick(); self.assertEqual(_t(tid)['stage'],'review'); self.assertTrue(self.offers())
 def test_going_on_raises_the_limit_and_the_same_computer_carries_on_in_the_same_folder(self):
  self.crew(); tid=self.task(); key,hid,_=self.take(tid); self.report(key,hid,2.14); self.steers(key,hid); self.done(key,hid); got=store.cost_go_on(tid,2); self.assertEqual((got['own'],got['went'],_t(tid)['status']),(4.14,[tid],'todo'))
  with self.assertRaisesRegex(ValueError,'not stopped at a price'): store.cost_go_on(tid,2)   # pressed twice
  k2,h2,claim=self.take(tid); self.assertEqual((k2,claim['carry_on']),(key,dict(folder=hid,agent='claude'))); self.assertIn('go on from where you were',claim['prompt']); self.assertIn('I got as far as the parser.',claim['prompt'])
  self.report(k2,h2,2.14+1.5,before=[round(2.14/3*1e6),0,0,0]); self.assertEqual(self.steers(k2,h2),[]); self.assertAlmostEqual(_t(tid)['cost']['limits'][0]['spent'],3.64,2)   # the conversation's running total, and what of it was there before
  self.assertAlmostEqual(sum(r['cost'] for r in store.usage_cost(by='agent')['rows']),3.64,2,'Usage and cost count it once')
  self.report(k2,h2,2.14+2.1,before=[round(2.14/3*1e6),0,0,0]); self.steers(k2,h2); self.done(k2,h2,text='Further.'); self.assertEqual(_t(tid)['result'],'Further.'); store.cost_go_on(tid,1); self.assertEqual(self.take(tid)[2]['carry_on']['folder'],hid)   # still the first run's folder
 def test_another_computer_starts_from_the_last_answer(self):
  self.crew(); tid=self.task(); key,hid,_=self.take(tid); self.report(key,hid,2.5); self.steers(key,hid); self.done(key,hid); store.cost_go_on(tid,2); store.board_agent_remove(self.e1 if key==self.w1 else self.e2); k2,_,claim=self.take(tid); self.assertNotEqual(k2,key); self.assertNotIn('carry_on',claim); self.assertTrue(claim['count_must'])
 def test_a_lost_run_and_a_failed_one_that_were_told_to_stop_need_you_and_are_not_tried_again(self):
  self.crew()
  for how in ('expired','failed'):
   tid=self.task(); key,hid,_=self.take(tid); self.report(key,hid,2.5,event=how); self.steers(key,hid)
   if how=='failed': store.prompt_handoff_reply(key,hid,'It broke.',True)
   else: _x('UPDATE prompt_handoffs SET lease_until=1 WHERE id=?',hid)
   store.board_tick(); self.assertEqual((_t(tid)['status'],_t(tid)['tries']),('needs_you',0),how)
 def test_the_limit_set_or_lowered_under_what_is_spent_and_taken_off(self):
  self.crew(); tid=self.task(5); key,hid,_=self.take(tid); self.report(key,hid,3); got=store.cost_limit_set(tid,2.5); self.assertEqual(got['own'],2.5); self.assertEqual(self.steers(key,hid),[('wrap','price')])
  t2=self.task(None); self.assertIsNone(_t(t2)['cost']); store.board_task_set(t2,stop_at=.5); self.assertEqual(_t(t2)['cost']['own'],.5); store.board_task_set(t2,stop_at=0); self.assertIsNone(_t(t2)['cost'])
  self.assertIn('Stops at about $0.50: set by you',self.said(t2)); self.assertIn('No price limit any more',self.said(t2))
  for bad in (.05,1001,True,'2',float('nan'),-1):
   with self.assertRaisesRegex(ValueError,'Give an amount from'): store.cost_limit_set(t2,bad)
 def test_a_stopped_review_and_a_stopped_breakdown_go_on_as_what_they_were(self):
  self.crew(); tid=self.task(); key,hid,_=self.take(tid); self.report(key,hid,1); store.prompt_handoff_reply(key,hid,'All of it.'); store.board_tick(); k2,h2,claim=self.take(tid); self.assertTrue(claim['count_must']); self.report(k2,h2,1.5,event='r'); self.steers(k2,h2); self.done(k2,h2,text='Hm')
  t=_t(tid); self.assertEqual((t['status'],t['result'],t['review']),('needs_you','All of it.','')); self.assertIn('Its review was not finished',t['note']); store.cost_go_on(tid,1); self.assertEqual(_t(tid)['status'],'review'); store.board_tick(); self.assertIn('All of it.',self.offers()[0][1]['prompt'])
  item=store.board_task_add('Shop '+self.t,'Two things.',stop_at=1)['id']; _x("UPDATE board_tasks SET status='done',handoff='' WHERE id=?",tid); k3,h3,_=self.take(item); self.report(k3,h3,1.2,event='b'); self.steers(k3,h3); self.done(k3,h3,text='{"tasks": [')
  self.assertEqual((_t(item)['status'],_t(item)['parts']),('needs_you',{})); store.cost_go_on(item,1); self.assertEqual(_t(item)['status'],'todo'); self.assertIn('Shop',self.take(item)[2]['prompt'])

class CostItemTests(_Cost):
 def item(self,usd,n=2):
  p=store.board_task_add('Shop '+self.t,'x',stop_at=usd)['id']; _x("UPDATE board_tasks SET status='underway' WHERE id=?",p); ids=[self.task(None) for _ in range(n)]; _x(f"UPDATE board_tasks SET product=? WHERE id IN ({','.join('?'*n)})",p,*ids); return p,ids
 def test_an_items_limit_is_for_all_its_tasks_and_stops_every_run_of_it(self):
  self.crew(); p,(a,b,d)=self.item(2,3); k1,h1,g1=self.take(a); k2,h2,g2=self.take(b); self.assertEqual((g1['count_must'],g2['count_must']),(True,True)); self.assertNotEqual(k1,k2)
  self.report(k1,h1,1.2,event='a'); self.assertEqual(self.steers(k2,h2),[]); self.report(k2,h2,.9,event='b'); self.assertEqual((self.steers(k1,h1),self.steers(k2,h2)),([('wrap','price')],)*2)
  self.done(k1,h1); self.done(k2,h2); self.assertEqual([_t(x)['status'] for x in (a,b,d)],['needs_you','needs_you','todo']); self.assertEqual(_t(a)['note'],"Stopped at about $2.10, the item's limit was $2.00"); self.assertIn("its item's limit of $2.00 is used",_t(d)['note'])
  c=_t(p)['cost']; self.assertEqual((c['own'],c['limits'][0]['spent'],c['stopped']['usd']),(2,2.1,2)); self.assertEqual(_t(a)['cost']['limits'][0]['whose'],'item')
  got=store.cost_go_on(b,3); self.assertEqual((sorted(got['went']),got['own'],_t(p)['cost']['own']),(sorted((a,b)),None,5.1)); store.board_tick(); self.assertEqual([_t(x)['status'] for x in (a,b)],['underway']*2); self.assertNotIn('limit',_t(d)['note'])
 def test_the_tasks_own_and_the_items_limit_both_hold(self):
  self.crew(); p,(a,b)=self.item(10); store.cost_limit_set(a,1); k,h,_=self.take(a); self.report(k,h,1.1); self.steers(k,h); self.done(k,h); self.assertEqual(_t(a)['note'],'Stopped at about $1.10, your limit was $1.00'); store.board_tick(); self.assertEqual(_t(b)['status'],'underway'); store.cost_go_on(a,1); self.assertEqual((_t(a)['cost']['own'],_t(p)['cost']['own']),(2.1,10))
 def test_work_offered_and_not_taken_yet_is_taken_back(self):
  self.crew(); p,(a,b)=self.item(1); k,h,_=self.take(a); self.assertEqual(_t(b)['status'],'underway'); self.report(k,h,1.5); self.assertEqual((_t(b)['status'],_t(b)['handoff']),('todo','')); self.assertEqual(self.offers(),[]); self.assertIn('Taken back before a computer started it',self.said(b))
 def test_one_task_groups_run_is_held_by_the_limit_of_any_of_them(self):
  self.crew(); a,b=self.task(None),self.task(1); [store.board_task_set(x,group='pair') for x in (a,b)]; k,h,got=self.take(a); self.assertTrue(got['count_must']); self.report(k,h,1.2); self.assertEqual(self.steers(k,h),[('wrap','price')])
 def test_an_items_review_waits_for_you_when_its_limit_is_used(self):
  self.crew(); store.board_settings_set(review='leader'); p,(a,)=self.item(1,1); k,h,_=self.take(a); self.report(k,h,1.2); self.steers(k,h); self.done(k,h,'failed'); store.board_tick(); t=_t(a); self.assertEqual(t['status'],'needs_you'); self.assertIn("about $1.20 of the item's limit of $1.00 is used",t['note']); c=t['cost']; self.assertEqual((c['own'],c['limits'][0]['whose'],c['stopped']['usd'],c['stopped']['done']),(None,'item',1,True)); self.assertEqual(_t(p)['cost']['stopped'],c['stopped'])
  got=store.cost_go_on(p,1); self.assertEqual((got['went'],got['own'],got['more'],_t(a)['status']),([a],2.2,1,'review')); store.board_tick(); store.board_tick(); self.assertTrue(_t(p)['handoff'],'its review is out')
  with self.assertRaisesRegex(ValueError,'not stopped at a price'): store.cost_go_on(p,1)
  k,h=next((k,w['id']) for k,w in self.offers()); store.prompt_handoff_claim(k,h,lease=False); store.prompt_handoff_live(k,h,'',can=['wrap','price','count']); self.report(k,h,1.1,event='r'); self.steers(k,h); self.done(k,h,text='PA'); t=_t(a); self.assertEqual((t['status'],t['cost']['stopped']['done']),('needs_you',True)); self.assertIn('Their review was not finished',t['note'])
  self.assertEqual(store.cost_go_on(a,1)['went'],[a]); self.assertEqual((_t(a)['status'],_t(p)['cost']['own']),('review',3.3))   # from the task's own pop-up as well
 def test_go_on_for_an_item_sends_on_what_was_stopped_and_what_had_finished(self):
  self.crew(); p,(a,b,d)=self.item(1,3); k,h,_=self.take(a); k2,h2,_=self.take(b); self.report(k,h,1.2); self.steers(k,h); self.steers(k2,h2); self.done(k,h,'failed','The agent had already finished its run','All of a.'); self.done(k2,h2); store.board_tick()
  self.assertEqual([(_t(x)['status'],_t(x)['cost']['stopped']['done'],_t(x)['cost']['stopped']['waits']) for x in (a,b,d)],[('needs_you',True,False),('needs_you',False,False),('todo',False,True)]); got=store.cost_go_on(p,5); self.assertEqual((sorted(got['went']),got['own']),(sorted((a,b)),6.2)); self.assertEqual([_t(x)['status'] for x in (a,b)],['review','todo'])
  store.board_tick(); g=_t(b); self.assertTrue(g['status']=='underway' or 'which did this work and is busy' in g['note'],g['note']); self.assertEqual([_t(x)['cost']['stopped'] for x in (p,a,b,d)],[None]*4)   # 1.323.0: it goes back to the computer it was on, which may review a first
 def test_a_task_put_back_by_hand_and_one_not_begun_can_be_let_go_on_too(self):
  self.crew(review='off'); tid=self.task(1); k,h,_=self.take(tid); self.report(k,h,1.2); self.steers(k,h); self.done(k,h); store.board_task_set(tid,status='todo'); store.board_tick(); c=_t(tid)['cost']; self.assertEqual((c['stopped']['waits'],c['stopped']['spent']),(True,1.2)); self.assertEqual(store.cost_go_on(tid,1)['went'],[tid]); self.assertTrue(self.take(tid)[2]['carry_on'])
  p,(a,b)=self.item(1); k,h,_=self.take(a); self.report(k,h,1.2); self.steers(k,h); self.done(k,h,'failed'); self.assertEqual((_t(b)['status'],_t(b)['cost']['stopped']['waits'],_t(p)['cost']['stopped']['waits']),('todo',True,True)); store.cost_go_on(b,1); store.board_tick(); self.assertEqual(_t(b)['status'],'underway')
 def test_a_run_nobody_counts_is_named_again_after_the_limit_was_reached_and_raised(self):
  self.crew()
  for w in (self.w1,self.w2,self.s): self.client(w,OLD)
  p,(a,b)=self.item(None,2); k,h,_=self.take(a); self.take(b); self.client(k,NEW); live=lambda: store.prompt_handoff_live(k,h,'',can=['wrap','price','count']); live(); loose=store.cost_limit_set(p,1)['loose']; self.assertEqual(len(loose),1)
  live(); self.report(k,h,1.2); self.assertEqual(store.cost_view(p)['cost']['loose'],loose); self.assertEqual(store.cost_limit_set(p,9)['loose'],loose)
 def test_a_removed_task_does_not_give_its_item_the_money_back(self):
  self.crew(review='off'); p,(a,b)=self.item(2); k,h,_=self.take(a); self.report(k,h,1.5,final=True); store.prompt_handoff_reply(k,h,'ok'); store.board_tick(); store.board_task_remove(a); self.assertEqual(_t(p)['cost']['limits'][0]['spent'],1.5); self.assertEqual([r['task'] for r in _x('SELECT * FROM cost_gone')],[a])
  k,h,_=self.take(b); self.report(k,h,.6,event='b'); self.assertEqual(self.steers(k,h),[('wrap','price')]); self.done(k,h); store.board_task_set(p,status='cancelled'); store.board_task_remove(p); self.assertEqual(_x('SELECT * FROM cost_gone'),[])
 def test_a_removed_task_takes_its_rows_along(self):
  tid=self.task(); store.board_task_set(tid,status='cancelled'); store.board_task_remove(tid); self.assertEqual((_x('SELECT * FROM cost_limits'),_x('SELECT * FROM cost_stops')),([],[]))

class CostWhoTests(_Cost):
 def why(self,**kw): store.board_tick(); return _t(self.tid)['note']
 def test_nobody_can_keep_it_so_it_waits_and_says_why(self):
  store.board_settings_set(review='off',any_agent=False); e=store.board_agent_set(self.w1,'worker','opencode')['id']; self.tid=self.task(); self.assertIn("the cost of opencode can't be counted while it works",self.why())
  store.board_agent_remove(e); e=store.board_agent_set(self.w1,'worker','codex','gpt-5.5')['id']; self.assertIn('gpt-5.5 has no price',self.why()); store.usage_price_set('gpt-5.5',1,10); self.client(self.w1,OLD); self.assertIn(f'Worker one {self.t} needs aihub-1.97.0',self.why()); self.assertEqual(self.offers(),[])
  self.client(self.w1,NEW); store.board_tick(); self.assertEqual(_t(self.tid)['status'],'underway')
 def test_an_older_client_neither_sees_nor_takes_it(self):
  self.crew(review='off'); tid=self.task(); store.board_tick(); hid=_t(tid)['handoff']; key=next(k for k,w in self.offers() if w['id']==hid); self.client(key,OLD); self.assertEqual(self.offers(),[])
  with self.assertRaisesRegex(ValueError,'aihub-1.97.0'): store.prompt_handoff_claim(key,hid)
 def test_any_computer_means_one_that_can_keep_it(self):
  store.board_settings_set(review='off'); store.board_agent_set('','worker','claude'); now=time.time()
  for k in (self.w1,self.w2,self.s): _x("INSERT INTO agent_models VALUES(?,'claude','Claude Code','[]',1,?)",k,now)
  self.client(self.w1,OLD); self.client(self.s,OLD); self.assertEqual(self.take(self.task())[0],self.w2)
 def test_family_names_are_known_and_cloud_agents_are_not_offered_it(self):
  with store.connect() as c: known=lambda a,m: cs._known(uc._prices(c),a,m); self.assertEqual([known('claude','opus'),known('claude','claude-sonnet-4-6-20260101'),known('claude','sky'),known('codex','opus'),known('codex',''),known('opencode','claude/sonnet'),known('opencode','deeprelay/deepseek-v4.1-flash')],[True,True,False,False,True,True,False])
  tid=self.task()
  with store.connect() as c:
   t=c.execute('SELECT * FROM board_tasks WHERE id=?',(tid,)).fetchone(); block=lambda **e: cs.cost_entry_block(c,t,dict(dict(id='x',agent='claude',model='',target=''),**e),0); self.assertEqual(block(),''); self.assertIn('cloud',block(agent='claude-cloud')); self.assertIn('connected app',block(target='label:claude')); self.assertIn('not said which agent',block(agent=''))
 def test_a_leader_on_a_computer_that_cannot_be_counted_does_not_plan_it(self):
  store.board_settings_set(controller=dict(backend='computer',agent='opencode',computer_model='',computer=self.w1)); self.crew(); item=store.board_task_add('Shop '+self.t,'x',stop_at=1)['id']; store.board_tick(); self.assertNotEqual(_t(item)['reviewer'],'leader:controller')
 def test_only_a_client_that_knows_it_gets_the_steer(self):
  self.crew(); tid=self.task(None); key,hid,got=self.take(tid); self.assertNotIn('count',got); _x('UPDATE board_live_can SET kinds=? WHERE handoff=?','wrap',hid); store.cost_limit_set(tid,1); self.report(key,hid,1.5); self.assertEqual(self.steers(key,hid),[]); self.assertIn('cannot stop a run',self.said(tid))
  store.prompt_handoff_reply(key,hid,'All of it.'); store.board_tick(); store.board_tick(); self.assertEqual((_t(tid)['status'],_t(tid)['result']),('needs_you','All of it.'))   # finished, and its review would cost more

class CostNothingChangesTests(_Cost):
 def test_without_a_limit_a_claim_says_nothing_new_and_no_report_is_asked_for(self):
  self.crew(review='off'); tid=self.task(None); key,hid,got=self.take(tid); self.assertFalse({'count','count_must','carry_on'}&set(got)); store.prompt_handoff_reply(key,hid,'Done.'); store.board_tick(); self.assertEqual((_t(tid)['status'],_t(tid)['cost']),('done',None)); self.assertEqual([_x('SELECT * FROM '+x) for x in ('cost_stops','cost_apart','cost_gone','usage_tokens')],[[]]*4)
 def test_without_a_limit_a_live_call_and_the_caps_answer_as_before(self):
  self.crew(review='off'); key,hid,_=self.take(self.task(None)); self.assertEqual(set(store.prompt_handoff_live(key,hid,'',can=['wrap','price','count'])),{'steers','watching','every','pause_hours'})
  store.usage_tokens_report(key,[dict(input=5000,model='sky-2',agent='codex',session='s',event='u')])
  with store.connect() as c: u=_rr.usage_today(c,'',time.time(),True)
  self.assertEqual((u['unpriced_tokens'],u['month_unpriced'],[k for k in u if 'apart' in k]),(5000,5000,[]))
  with self.assertRaisesRegex(ValueError,'last 40 days'): store.usage_tokens_report(key,[dict(input=5,model='m',event='v',at=time.time()+90)])
 def test_one_limited_task_does_not_make_a_spending_cap_stop_the_others(self):
  self.crew(review='off'); store.board_agent_set(self.w1,'worker','codex'); store.setup_route_rules_set('',caps=dict(spend_month=100,spend_day=50)); self.addCleanup(store.setup_route_rules_set,'',caps={})
  tid=self.task(); key,hid,_=self.take(tid); self.report(key,hid,.01,model='gpt-5.5'); self.assertEqual(self.steers(key,hid),[('wrap','price')]); self.done(key,hid); store.usage_tokens_report(key,[dict(input=3333,model='gpt-5.5',agent='codex',session='s',event='e')],backfill=True); other=self.task(None); store.board_tick(); self.assertEqual(_t(other)['status'],'underway',_t(other)['note'])
  with store.connect() as c: u=_rr.usage_today(c,'',time.time(),True); self.assertEqual((u['unpriced_tokens'],u['month_unpriced'],u['month_unpriced_apart']),(0,0,3333))   # shown there
  store.cost_count_set(True); key,hid,_=self.take(self.task()); self.report(key,hid,.01,model='gpt-5.5',event='f'); self.done(key,hid); held=self.task(None); store.board_tick(); self.assertIn('have no price',_t(held)['note'])   # whoever counts all board work asked for it
 def test_counting_all_board_work_is_a_switch_and_older_clients_go_on_without(self):
  self.crew(review='off'); self.assertFalse(store.plan_worth()['counting']); store.cost_count_set(True); self.assertTrue(store.plan_worth()['counting']); a=self.take(self.task(None))[2]; self.assertEqual((a.get('count'),a.get('count_must')),(True,None)); self.client(self.w1,OLD); self.client(self.w2,OLD); self.assertNotIn('count',self.take(self.task(None))[2])
  with self.assertRaisesRegex(ValueError,'true or false'): store.cost_count_set('yes')
 def test_a_later_backfill_replaces_the_same_reports_and_keeps_whose_they_were(self):
  self.crew(); p=store.create_project('Shop '+self.t)['id']; tid=self.task(); key,hid,_=self.take(tid); self.report(key,hid,1.1,event='claude:x',project_id=p); store.usage_tokens_report(key,[dict(input=round(1.2/3*1e6),model='claude-sonnet-4-6',agent='claude',session='s',event='claude:x')],backfill=True)
  self.assertEqual([(r['project'],r['session'],r['input']) for r in _x('SELECT * FROM usage_tokens')],[(p,hid,400000)]); self.assertEqual(_t(tid)['cost']['limits'][0]['spent'],1.1)

class CostRightsTests(AdminBase):
 def test_owners_set_auditors_read_and_a_key_does_neither(self):
  from hubweb import operations as ops
  aud,_=self.make_admin('cs-aud-'+self.t,'auditor'); own,_=self.make_admin('cs-own-'+self.t,'owner'); plain=self.session('cs-pla-'+self.t); code=lambda t,op,**a: self.me(t,op,**a).status_code; tid=store.board_task_add('Priced '+self.t,'',kind='task',stop_at=2)['id']
  def clean():
   for q in ('DELETE FROM board_events WHERE task=?','DELETE FROM board_tasks WHERE id=?','DELETE FROM cost_limits WHERE task=?'): _x(q,tid)
   _x("DELETE FROM meta WHERE key='cost_count'")
  self.addCleanup(clean); self.assertEqual([code(t,'cost_view',task=tid) for t in (aud,own,plain)],[200,200,400])
  for op,a in (('cost_limit_set',dict(task=tid,usd=3)),('cost_count_set',dict(on=True))): self.assertEqual([code(t,op,**a) for t in (aud,plain,own)],[403,400,200],op)
  self.assertEqual([code(t,'cost_go_on',task=tid,usd=1) for t in (aud,plain,own)],[403,400,400]); self.assertEqual(self.me(own,'cost_view',task=tid).json()['cost']['own'],3)
  for op in ('cost_view','cost_limit_set','cost_go_on','cost_count_set'): self.assertNotIn(op,ops.DEVICE)
  k=store.tokens_create('Key '+self.t)['id']; self.addCleanup(store.tokens_revoke,k)
  with self.assertRaisesRegex(ValueError,'Only the portal'): store.board_add(k,'Mine '+self.t,kind='task',stop_at=5)

class CostPageTests(unittest.TestCase):
 def test_the_script_and_the_guide_are_there(self):
  page=(ROOT/'static/index.html').read_text('utf-8'); self.assertLess(page.index('static/js/plans.js'),page.index('static/js/cost-stop.js')); self.assertNotIn('innerHTML=',(ROOT/'static/js/cost-stop.js').read_text('utf-8')); self.assertTrue((ROOT/'docs/stop-at-a-price.md').is_file())
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_portal_side(self):
  p=subprocess.run(['node',str(ROOT/'portal_tests'/'cost_stop_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(p.returncode,0,p.stderr[-3000:]+p.stdout[-1000:])

@unittest.skipUnless(shutil.which('node'),'needs node')
class CostLivePageTests(_Cost):
 """The real page scripts asking a real local server; this test is the computer."""
 def test_as_a_person_does_it(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app)
  def page(step,**at):
   p=subprocess.run(['node',str(ROOT/'portal_tests'/'cost_stop_live.js'),url,step,json.dumps(at)],capture_output=True,text=True,timeout=120); self.assertEqual(p.returncode,0,step+': '+p.stderr[-3500:]+p.stdout[-500:])
  page('add',title='Shop '+self.t); self.crew(); tid=self.task(2); k,h,_=self.take(tid); self.report(k,h,1.2); self.assertEqual(self.steers(k,h),[]); page('lower',task=tid); self.assertEqual(self.steers(k,h),[('wrap','price')]); self.done(k,h); self.assertEqual(_t(tid)['status'],'needs_you'); page('on',task=tid)
  tid=self.task(None); k,h,got=self.take(tid); self.assertNotIn('count',got); page('set',task=tid); self.assertTrue(store.prompt_handoff_live(k,h,'',can=['wrap','price','count'])['count_must']); self.report(k,h,1.2); self.assertEqual(self.steers(k,h),[('wrap','price')]); self.done(k,h)
  tid=self.task(None); k,h,_=self.take(tid); self.client(k,OLD); page('set',task=tid,loose=True)

class CostGatewayTests(unittest.TestCase):
 """deploy/opencode/gateway.py as OpenCode's containers run it, in front of a stand-in provider: the answer passes on byte for byte, and the log says what it took."""
 def through(self,mime,pieces):
  import contextlib
  spec=importlib.util.spec_from_file_location('cost_gateway',ROOT/'deploy'/'opencode'/'gateway.py'); gw=importlib.util.module_from_spec(spec); spec.loader.exec_module(gw)
  asked=[]
  class Provider(http.server.BaseHTTPRequestHandler):
   def log_message(self,*a): pass
   def do_POST(self):
    asked.append(json.loads(self.rfile.read(int(self.headers['Content-Length'])))); self.send_response(200); self.send_header('Content-Type',mime); self.end_headers()
    for x in pieces: self.wfile.write(x); self.wfile.flush(); time.sleep(0.02)
  def serve(kind):
   s=http.server.ThreadingHTTPServer(('127.0.0.1',0),kind); s.daemon_threads=True; threading.Thread(target=s.serve_forever,daemon=True).start(); self.addCleanup(s.server_close); self.addCleanup(s.shutdown); return s
  up=serve(Provider); own=serve(gw.Gateway); gw.configure_listed(own,'mine/small','small-1',f'http://127.0.0.1:{up.server_address[1]}/v1','p'*40,'k1',allow_local=True); body=dict(model='small-1',stream=True,messages=[])
  out=io.StringIO()
  with contextlib.redirect_stdout(out):
   c=http.client.HTTPConnection('127.0.0.1',own.server_address[1],timeout=20); c.request('POST','/mine/v1/chat/completions',json.dumps(body),{'Authorization':'Bearer '+'p'*40}); got=c.getresponse().read(); c.close(); end=time.time()+5
   while time.time()<end and gw.SLOTS._value<4: time.sleep(0.02)
  self.assertEqual(asked,[body]); self.assertEqual(got,b''.join(pieces)); return [l for l in out.getvalue().splitlines() if l.startswith('HUB_GATEWAY used')]
 def test_a_streamed_answer_says_what_it_took_however_it_is_cut(self):
  first=b'data: {"choices":[{"delta":{"content":"say \\"usage\\" twice"}}],"usage":null}\n\n'; last=b'data: {"choices":[],"usage":{"prompt_tokens":120,"completion_tokens":7,"prompt_tokens_details":{"cached_tokens":100}}}\n\ndata: [DONE]\n\n'; whole=first+last
  self.assertEqual(self.through('text/event-stream',[whole]),['HUB_GATEWAY used 120 100 7'])
  self.assertEqual(self.through('text/event-stream',[whole[i:i+17] for i in range(0,len(whole),17)]),['HUB_GATEWAY used 120 100 7'])
 def test_an_answer_that_says_nothing_of_it_is_not_guessed(self):
  self.assertEqual(self.through('text/event-stream',[b'data: {"choices":[{"delta":{"content":"hi"}}]}\n\n',b'data: [DONE]\n\n']),[]); self.assertEqual(self.through('text/event-stream',[b'data: {"usage": broken\n\n']),[])
 def test_a_whole_json_answer(self):
  raw=json.dumps(dict(choices=[dict(message=dict(content='hi'))],usage=dict(prompt_tokens=9,completion_tokens=2,prompt_cache_hit_tokens=4))).encode(); self.assertEqual(self.through('application/json',[raw[:30],raw[30:]]),['HUB_GATEWAY used 9 4 2'])

@unittest.skipIf(sys.platform=='win32' or not shutil.which('claude') or os.environ.get('AIHUB_SKIP_REAL_CLAUDE'),'the real claude is not installed here')
class CostRealRunTests(_Cost):
 """This hub over HTTP, the real client's receiver, and the real Claude Code with a stand-in for its API: stopped in the middle, then on in the same conversation."""
 def test_a_limit_set_while_it_runs_counts_what_it_used_before(self): self.through(late=True)
 def test_stopped_in_the_middle_then_on(self): self.through()
 def through(self,late=False):
  import server
  from hub_tests import real_claude as rc
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app); tmp=Path(tempfile.mkdtemp()).resolve(); self.addCleanup(shutil.rmtree,tmp,True); home=tmp/'home'; conf=home/'.config'/'ai-hub'; conf.mkdir(parents=True)
  shutil.copytree(ROOT/'client',tmp/'client',ignore=shutil.ignore_patterns('__pycache__','tests')); part=tmp/'client'/'aihubclient'/'run_cost.py'; part.write_text(part.read_text('utf-8').replace('EVERY = 15 ','EVERY = 1 '),'utf-8'); live=tmp/'client'/'aihubclient'/'task_live.py'; live.write_text(live.read_text('utf-8').replace('FAST, SLOW, PIECE, HOLD = 2, 20,','FAST, SLOW, PIECE, HOLD = 1, 1,'),'utf-8')
  key=store.tokens_create('cost-'+self.t); self.addCleanup(store.tokens_revoke,key['id']); me=key['id']
  (conf/'config.json').write_text(json.dumps(dict(url=url,token=key['token']))); (conf/'agent.json').write_text(json.dumps(dict(projects={},tasks=dict(mode='ask'),alerts=dict(mode='off')))); rc.home(home,tmp,{})
  went=[]
  def script(d):
   last=[rc.said(m) for m in d['messages'] if m['role']=='user' and rc.said(m)]; went.append(len(d['messages']))
   if any('You were stopped in the middle' in x for x in last): return [dict(type='text',text='The whole work is done.')]
   time.sleep(0.4); return [dict(type='text',text=f'Step {len(went)} is done.'),dict(type='tool_use',id='toolu_%d'%time.time_ns(),name='Read',input=dict(file_path=str(next((conf/'tasks').glob('*/TASK.md')))))]
  api=rc.serve(script); self.addCleanup(api.shutdown); api.use=dict(input_tokens=20000,output_tokens=1000); api.handle_error=lambda *a: None   # a stopped agent hangs up
  env=rc.env(home,api.server_address[1],os.path.dirname(shutil.which('claude'))+':/usr/local/bin:/usr/bin:/bin',PYTHONDONTWRITEBYTECODE='1',AIHUB_CONFIG=str(conf/'config.json'),ANTHROPIC_MODEL='claude-opus-4-6')
  self.client(me,NEW); store.board_agent_set(me,'worker','claude'); store.board_settings_set(review='off'); tid=self.task(None if late else 1)
  log=open(tmp/'log','w+'); run=subprocess.Popen([sys.executable,str(tmp/'client'/'aihub.py'),'--config',str(conf/'config.json'),'agent','--interval','5'],cwd=str(home),env=env,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True)
  def stop():
   try: os.killpg(run.pid,signal.SIGTERM)
   except ProcessLookupError: pass
   run.wait(20); log.close()
  self.addCleanup(stop)
  def until(what,seconds=120):
   end=time.time()+seconds
   while time.time()<end:
    self.client(me,NEW); store.board_tick(); got=what()
    if got: return got
    time.sleep(0.3)
   self.fail('not in time: '+(tmp/'log').read_text()[-3000:]+json.dumps(_t(tid),default=str)[:3000]+'\n'.join(p.read_text()[-1500:] for p in (conf/'tasks').rglob('run.log')))
  if late:
   until(lambda: len(went)>=3); self.assertEqual(_x('SELECT * FROM usage_tokens'),[]); store.cost_limit_set(tid,1); d=until(lambda: _t(tid) if _t(tid)['status']=='needs_you' else None); self.assertIn('counted from here on',self.said(tid)); self.assertIn('AI Hub stopped this run',d['result'])
   spent=d['cost']['limits'][0]['spent']; one=(20000*5+1000*25)/1e6; self.assertGreaterEqual(spent,1); self.assertGreaterEqual(spent+2.01*one,len(went)*one,'the answers from before the limit are in it'); return
  d=until(lambda: _t(tid) if _t(tid)['status']=='needs_you' else None)
  self.assertIn('Stopped at about',d['note'],d); self.assertRegex(d['result'],r'^Step \d+ is done\.'); self.assertIn('AI Hub stopped this run',d['result']); spent=d['cost']['limits'][0]['spent']; self.assertGreaterEqual(spent,1); self.assertLess(spent,2.5); self.assertEqual(d['tries'],0)
  h=_x('SELECT folder FROM cost_stops WHERE task=?',tid)[0]['folder']; before=len(went); store.cost_go_on(tid,1)
  d=until(lambda: _t(tid) if _t(tid)['status']=='done' else None); self.assertIn('The whole work is done.',d['result']); self.assertGreater(went[-1],3,'it has the whole conversation'); self.assertEqual([p.name for p in (conf/'tasks').iterdir() if (p/'TASK.md').exists()],[h])
  after=d['cost']['limits'][0]['spent']; one=spent/before; self.assertGreater(after,spent); self.assertLess(after,spent+one*4,'what it used before the stop is not counted again')
