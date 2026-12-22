"""Hub 1.238.0, things that stopped or wore on without a word: a routine whose last run never ends (hubstore/routines.py, event_rules.py), copies
that piled up for an offline computer, a webhook held up by one event (hubstore/webhooks.py) and a cost ledger that rewrote old rows
(hubstore/cost_ledger.py)."""
from hub_tests.fixtures import *  # noqa: F401,F403
from hubstore import cost_ledger as _kg_cl, event_rules as _kg_er, routines as _kg_rt, webhooks as _kg_wh
from hub_tests.chat_webhooks_cases import WebhookBase
from hub_tests.event_rules_cases import _Base as _KgRules
__all__=['CutOffBoardTests','RoutineSkipTests','WebhookRefusedTests','LedgerQuietTests']

class CutOffBoardTests(unittest.TestCase):
 """A client answers a task whose run was cut off, but a board task is the board's to end, so the hub says which hand-offs are the board's."""
 def test_the_hub_says_that_a_handoff_is_the_boards(self):
  k=store.tokens_create('Cut '+tag())['id']; self.addCleanup(store.tokens_revoke,k); ids=[store.prompt_handoff_create('web','x',k)['id'] for _ in range(2)]
  with store.connect() as c: c.execute("INSERT INTO board_tasks(id,title,status,handoff,created,updated) VALUES(?,'t','underway',?,1,1)",('bt_'+ids[0],ids[0]))
  self.addCleanup(lambda: self.gone(ids))
  self.assertIs(store.prompt_handoff_get(k,ids[0]).get('board'),True); self.assertNotIn('board',store.prompt_handoff_get(k,ids[1]))
 def gone(self,ids):
  with store.connect() as c:
   for i in ids: c.execute('DELETE FROM board_tasks WHERE handoff=?',(i,)); c.execute('DELETE FROM prompt_handoffs WHERE id=?',(i,))

class RoutineSkipTests(_KgRules):
 def said(self): return [a for a in store.alerts() if self.t in a['text'] and a['id'].startswith('routine-skipped:')]
 def scheduled(self,schedule='every 15m'):
  id=self.routine('Watch',schedule=schedule)
  with store.connect() as c: return id,c.execute('SELECT next_run FROM routines WHERE id=?',(id,)).fetchone()[0]
 def ticks(self,id,start,n,step=900): return [x['outcome'] for k in range(n) for x in store.routines_tick(start+k*step+1) if x['routine']==id]
 def waiting(self): return [h for h in store.prompt_handoffs_poll(self.d)['waiting'] if h['to_device']==self.d]
 def test_an_offline_computer_gets_one_copy_and_one_row_counts_the_skips(self):
  id,at=self.scheduled()
  with unittest.mock.patch.object(_kg_rt,'RUNS_KEEP',5): out=self.ticks(id,at,40)
  self.assertEqual((out.count('sent'),out.count('skipped')),(1,39)); self.assertEqual(len(self.waiting()),1)
  runs=store.routine_runs(id); self.assertEqual([(r['outcome'],r.get('skips')) for r in runs],[('skipped',39),('sent',None)]); self.assertIn('39 times in a row',runs[0]['detail'])
  self.assertAlmostEqual(runs[0]['at'],at+39*900+1,delta=2)   # when it was last skipped
  [a]=self.said(); self.assertIn('skipped twice or more in a row',a['text']); self.assertIn('still waits for home-'+self.t,a['text']); self.assertIn(a['text'],store.hub_status()['warnings'])
  self.assertIn(a['text'],store.alerts_tick()); self.assertNotIn(a['text'],store.alerts_tick())   # sent out once
  self.assertEqual(len([e for e in store.audit_trail_list(op='routine_failed')['entries'] if self.t in e['target']]),1)
  [h]=self.waiting(); store.prompt_handoff_claim(self.d,h['id']); store.prompt_handoff_reply(self.d,h['id'],'done')
  self.assertEqual(self.said(),[]); self.assertNotIn('routine-skipped',' '.join(store.alerts_tick()))
  self.assertEqual(self.ticks(id,at+40*900,1),['sent'])   # it runs again
  self.assertEqual(self.ticks(id,at+41*900,1),['skipped']); self.assertEqual(self.said(),[]); self.ticks(id,at+42*900,1); self.assertEqual(len(self.said()),1)
 def test_the_newest_sent_run_is_never_trimmed(self):
  id,at=self.scheduled(); self.assertEqual(self.ticks(id,at,1),['sent'])
  with unittest.mock.patch.object(_kg_rt,'RUNS_KEEP',3):
   for k in range(6):   # rows of another kind, as sends that failed write them
    with store.connect() as c: c.execute("INSERT INTO routine_runs(routine,at,how,outcome,detail) VALUES(?,?,'now','failed','gone')",(id,at+k)); _kg_rt._trim(c,id)
  self.assertEqual([r['outcome'] for r in store.routine_runs(id)],['failed']*3+['sent']); self.assertEqual(self.ticks(id,at+900,2),['skipped','skipped'])
 def test_a_run_answered_as_cut_off_frees_the_routine(self):
  id,at=self.scheduled('daily 02:00'); self.ticks(id,at,1); [h]=self.waiting(); store.prompt_handoff_claim(self.d,h['id'])
  self.assertEqual(self.ticks(id,at+86400,2,86400),['skipped','skipped']); [a]=self.said(); self.assertIn('still marked as running on home-'+self.t,a['text'])
  store.prompt_handoff_reply(self.d,h['id'],'Cut off: the computer restarted',failed=True); self.assertEqual(self.ticks(id,at+3*86400,1),['sent'])
 def test_two_skips_count_for_a_rule_on_a_failed_routine_and_one_does_not(self):
  id,at=self.scheduled(); r=self.rule('routine_failed','alert',watch=id,text='{task} stands still'); self.ticks(id,time.time(),0)
  now=time.time()
  with store.connect() as c: c.execute('UPDATE routines SET next_run=? WHERE id=?',(now-1,id))
  self.assertEqual(self.ticks(id,now,2,900),['sent','skipped']); self.assertEqual(_kg_er.event_rules_tick(now+901),[])
  self.assertEqual(self.ticks(id,now+1800,1),['skipped']); self.assertEqual(len(_kg_er.event_rules_tick(now+1802)),1)
  self.assertIn('Watch '+self.t+' stands still',self.sent[-1][0][2]); self.assertIn('skipped again and again',self.runs(r['id'])[0]['what'])
  self.ticks(id,now+2700,2); self.assertEqual(_kg_er.event_rules_tick(now+90000),[])   # the same standstill: once
 def test_a_routine_a_rule_ran_starts_no_other_rule_by_standing_still(self):
  id,at=self.scheduled(); r=self.rule('routine_failed','alert',watch=id); now=time.time()
  store.routine_run_rule(id,now)
  with store.connect() as c: c.execute('UPDATE routines SET next_run=? WHERE id=?',(now-1,id))
  self.assertEqual(self.ticks(id,now,2),['skipped','skipped']); _kg_er.event_rules_tick(now+902); self.assertEqual([x['state'] for x in self.runs(r['id'])],['ignored'])

class WebhookRefusedTests(WebhookBase):
 def setUp(self):
  super().setUp(); self.addCleanup(self.forget); self.forget(); self.now=time.time(); self.bad=400; self.poison=lambda b: False
  def post(url,body,headers,local):
   d=json.loads(body)['data']
   if self.poison(d.get('revision')): return self.bad
   self.posts.append(d.get('revision')); return 204
  p=unittest.mock.patch.object(_kg_wh,'_wh_post',post); p.start(); self.addCleanup(p.stop)
 def forget(self):
  with store.connect() as c: c.execute('DELETE FROM webhook_refused')
 def hook(self): return store.webhooks_list()['webhooks'][0]
 def go(self,hours):
  for k in range(int(hours*12)): store.webhooks_tick(self.now+k*300)
 def test_one_event_it_cannot_take_is_skipped_and_counted(self):
  for bad in (400,413,422):
   w=store.webhook_add('https://receiver.example.com/x'); self.posts.clear(); self.bad=bad; self.poison=lambda r: r==2
   for n in range(1,6): self.record(revision=n)
   self.go(1); h=self.hook(); self.assertEqual(self.posts,[1,3,4,5]); self.assertEqual((h['enabled'],h['fails'],h['waiting'],h['missed'],h['sent']),(True,0,0,1,4))
   self.assertEqual((h['skipped']['count'],h['skipped']['type'],h['skipped']['status']),(1,'project.saved',bad)); store.webhook_remove(w['id'])
   with store.connect() as c: self.assertEqual(c.execute('SELECT count(*) FROM webhook_refused').fetchone()[0],0)
 def test_a_receiver_that_refuses_everything_is_paused_and_keeps_the_rest(self):
  store.webhook_add('https://receiver.example.com/x'); self.poison=lambda r: True
  for n in range(1,11): self.record(revision=n)
  self.go(40); h=self.hook(); self.assertEqual((h['enabled'],h['missed'],h['waiting']),(False,_kg_wh.WH_SKIP_ROW,10-_kg_wh.WH_SKIP_ROW)); self.assertIn('Paused after',h['paused'])
  self.poison=lambda r: False; store.webhook_set(h['id'],enabled=True); store.webhooks_tick(self.now+41*3600); self.assertEqual(self.posts,list(range(4,11)))
 def test_an_outage_skips_nothing(self):
  store.webhook_add('https://receiver.example.com/x'); self.bad=503; self.poison=lambda r: True; self.record(revision=1); self.go(6)
  h=self.hook(); self.assertEqual((h['missed'],h['waiting'],h['skipped']),(0,1,None)); self.assertGreater(h['fails'],3)

class LedgerQuietTests(unittest.TestCase):
 def setUp(self):
  self.t='kg'+tag(); self.at=time.time()-60*86400
  with store.connect() as c:
   top=max(c.execute('SELECT COALESCE(max(id),0) FROM cl_attempts').fetchone()[0],c.execute('SELECT COALESCE(max(id),0) FROM board_attempts').fetchone()[0])
   self.ids=list(range(top+1000,top+1050))
   for i in self.ids: c.execute("INSERT INTO cl_attempts(id,task,handoff,at,month,state,ended,updated) VALUES(?,?,?,?,?,'unknown',?,?)",(i,self.t,f'{self.t}-{i}',self.at,'2020-01',self.at,self.at))
  self.addCleanup(self.tidy)
 def tidy(self):
  with store.connect() as c: c.execute('DELETE FROM cl_attempts WHERE task=?',(self.t,)); c.execute('DELETE FROM cl_reports WHERE attempt BETWEEN ? AND ?',(self.ids[0],self.ids[-1]))
 def rows(self):
  with store.connect() as c: return [dict(r) for r in c.execute('SELECT * FROM cl_attempts WHERE task=? ORDER BY id',(self.t,)).fetchall()]
 def test_a_look_writes_only_what_changed(self):
  before=self.rows()
  with store.connect() as c: c.execute("INSERT INTO cl_attempts(id,task,handoff,at,month,state,ended,updated) VALUES(?,?,'',?,'2020-01','unknown',?,1)",(self.ids[-1]+1,self.t,self.at,time.time()-60)); self.ids.append(self.ids[-1]+1)
  _kg_cl.cl_sweep(); self.assertEqual(self.rows()[:-1],before); self.assertEqual(self.rows()[-1]['updated'],1)   # looked at still, and nothing to write
  settled=[]
  with unittest.mock.patch.object(_kg_cl,'_settle',lambda c,a,now: settled.append(a['id'])): _kg_cl.cl_sweep()
  self.assertEqual([i for i in settled if i in self.ids],[self.ids[-1]])   # the old ones are not even read one by one
 def test_a_late_report_still_settles_an_old_one(self):
  i=self.ids[0]; now=time.time()
  with store.connect() as c:
   c.execute("INSERT INTO cl_reports(attempt,key,event,seq,cost,at,updated) VALUES(?,'k','late',0,0.25,?,?)",(i,now,now)); _kg_cl._settle(c,dict(c.execute('SELECT * FROM cl_attempts WHERE id=?',(i,)).fetchone()),now)   # as _record does
  self.assertEqual((self.rows()[0]['state'],self.rows()[0]['reports']),('unknown',1))
  _kg_cl.cl_sweep(now+_kg_cl.SETTLE_QUIET+5); r=self.rows()[0]; self.assertEqual((r['state'],r['cost']),('settled',0.25))
