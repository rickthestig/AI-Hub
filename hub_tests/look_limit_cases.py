"""Waiting for you: at most N (hub 1.273.0; hubstore/look_limit.py, docs/waiting-for-you.md): while that many things of a project wait for a person, agents start nothing
new there; what is open is finished and repaired; one decision frees one place; whatever is counted can be cleared; a person sends one now all the same."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, shutil, subprocess, time, unittest, unittest.mock
from pathlib import Path
import store
from hubstore import board as _board, look_limit as ll
from hubweb import operations, sso_ops
from hub_tests.admins_cases import AdminBase
from hub_tests.board_cases import _Base, _answer, _t
__all__=['LookLimitTests','LookPeopleTests','LookPageTests']
ROOT=Path(__file__).resolve().parents[1]
def _x(q,*a):
 with store.connect() as c: return c.execute(q,a).fetchall()
def _clean():
 for t in ('look_limits','look_told','board_go'): _x('DELETE FROM '+t)

class _Look(_Base):
 def setUp(self):
  super().setUp(); _clean(); self.addCleanup(_clean); self.told=[]
  p=unittest.mock.patch('hubstore.look_limit.notify_event',lambda *a,**k: self.told.append((a,k))); p.start(); self.addCleanup(p.stop)
  self.p=store.create_project('Shop '+self.t)['id']; self.addCleanup(self.gone); self.roster(review='off'); store.board_settings_set(parallel=20)
  for w,tier,agent in ((self.w1,'worker','opencode'),(self.w2,'worker','codex'),(self.s,'strong','claude')): store.board_agent_set(w,tier,agent,max_parallel=10,id={self.w1:self.e1,self.w2:self.e2,self.s:self.es}[w])
 def gone(self):
  for t in ('change_proposals','clashes','tasks','ac_events'): _x(f'DELETE FROM {t} WHERE project=?',self.p)
 def add(self,title,project=None,**k): return store.board_task_add(title,'',self.p if project is None else project,kind=k.pop('kind','task'),**k)['id']
 def wait(self,n,project=None):
  """n tasks that need the person now."""
  ids=[self.add(f'Open {i}',project) for i in range(n)]
  for i in ids: _x("UPDATE board_tasks SET status='needs_you',sent=1,note='Look' WHERE id=?",i)
  return ids
 def st(self,*ids): return [_t(i)['status'] for i in ids]
 def tick(self): return store.board_tick()

class LookLimitTests(_Look):
 def test_nothing_changes_as_shipped(self):
  was=store.look_limit_get()['waiting']; self.wait(9); a=self.add('New'); self.tick(); self.assertEqual(self.st(a),['underway']); self.assertEqual(self.told,[])
  v=store.look_limit_get(); self.assertEqual((v['most'],v['waiting']),(0,was+9)); self.assertEqual(store.board_list()['look'],[])
 def test_new_work_waits_and_says_why_and_one_decision_frees_one_place(self):
  store.look_limit_set(3); mine=self.wait(3); new=[self.add(f'New {i}') for i in range(3)]; other=self.add('Elsewhere',store.create_project('Other '+self.t)['id']); self.tick()
  self.assertEqual(self.st(*new,other),['todo']*3+['underway']); t=_t(new[0]); self.assertEqual((t['note'],t['held']),('Waits: 3 things in this project wait for you','look'))
  self.assertEqual([k['open'] for a,k in self.told],['#board']); self.assertIn('3 things wait for you in Shop',self.told[0][0][1])
  for _ in range(3): self.tick()
  self.assertEqual(len(self.told),1); [s]=store.board_list()['look']; self.assertEqual((s['project'],s['waiting'],s['most'],s['held']),(self.p,3,3,3))
  got=store.look_waiting(self.p); self.assertEqual((got['total'],{x['open'] for x in got['items']}),(3,{'#board/task/'+i for i in mine}))
  store.board_task_set(mine[0],status='done')
  for _ in range(3): self.tick()
  self.assertEqual(sorted(self.st(*new)),['todo','todo','underway'])   # one place, one task, however often the board looks
  self.assertEqual(_t(next(i for i in new if self.st(i)==['todo']))['note'],'Waits: 2 things in this project wait for you and 1 more is being worked on (at most 3 at a time)')
  store.board_task_set(mine[1],status='done'); store.board_task_set(mine[2],status='cancelled'); self.tick(); self.assertEqual(self.st(*new),['underway']*3)
  self.assertEqual(store.board_list()['look'],[]); self.assertEqual(_x('SELECT * FROM look_told'),[])   # it was below: the next time is told again
 def test_one_at_a_time_and_an_item_of_five_tasks_finishes(self):
  store.look_limit_set(1,self.p); store.board_settings_set(review='off'); i=store.board_task_add('Shop page','x',self.p)['id']; self.tick()
  _answer(self.s,json.dumps(dict(tasks=[dict(title=f'Part {k}',detail='Do it',depends=[k-1] if k in (2,4) else []) for k in range(1,6)]))); self.tick()
  kids=[k['id'] for k in _t(i)['tasks']]; self.assertEqual(len(kids),5); lone=self.add('Another thing')
  for _ in range(12):
   self.tick()
   for key in (self.w1,self.w2,self.s):
    for w in store.prompt_handoffs_poll(key)['waiting']:
     if w['from_device']=='web': store.prompt_handoff_claim(key,w['id']); store.prompt_handoff_reply(key,w['id'],'Done.')
   if set(self.st(*kids))=={'done'}: break
   self.assertEqual(self.st(lone),['todo'])   # an item that has begun goes first to its end
  self.assertEqual(set(self.st(*kids)),{'done'}); self.tick(); self.assertIn(self.st(lone),(['underway'],['done']))
 def test_a_begun_item_goes_on_and_a_repair_that_needs_you_again_does_not_lock_itself_out(self):
  store.look_limit_set(1,self.p); [a]=self.wait(1); b=self.add('New'); self.tick(); self.assertEqual(self.st(b),['todo'])
  store.board_task_set(a,status='todo'); self.tick(); self.assertEqual(self.st(a,b),['underway','todo'])   # sent back: it goes although it is the one that counted
  _x("UPDATE board_tasks SET status='needs_you',handoff='',result='Half done' WHERE id=?",a); self.tick(); self.assertEqual(self.st(b),['todo'])
  store.board_task_fix(a,'Try it this way'); self.tick(); self.assertEqual(self.st(a),['underway'])
  item=store.board_task_add('Item','x',self.p)['id']; _x("UPDATE board_tasks SET status='underway',stage='',sent=1 WHERE id=?",item); k1=self.add('Kid one'); k2=self.add('Kid two')
  _x('UPDATE board_tasks SET product=? WHERE id IN (?,?)',item,k1,k2); _x("UPDATE board_tasks SET status='needs_you',sent=1 WHERE id=?",k1); self.tick(); self.assertEqual(self.st(k2,b),['underway','todo'])
 def test_urgent_work_repairs_and_send_it_now_go_out(self):
  store.look_limit_set(2); self.wait(2); first=self.add('Right now',priority=1); rep=self.add('Repair: tests fails on revision 3'); a=self.add('New'); b=self.add('New too'); self.tick()
  self.assertEqual(self.st(first,rep,a,b),['underway','underway','todo','todo']); got=store.board_task_go(a); self.assertEqual((got['held'],got['note']),('','')); self.tick(); self.assertEqual(self.st(a,b),['underway','todo'])
  self.assertIn('Send it now: set by you',[e['text'] for e in _t(a)['events']])
  with self.assertRaisesRegex(ValueError,'still waits'): store.board_task_go(a)
  key=store.board_add(self.w1,'An agent says it is urgent','',project_id=self.p,kind='task',priority=1)['id']; self.tick(); self.assertEqual(self.st(key),['todo'])   # only a person's First counts
 def test_an_item_you_add_is_planned_and_one_that_came_by_itself_waits(self):
  store.look_limit_set(1); self.wait(1); mine=store.board_task_add('Mine','x',self.p)['id']; rule=store.board_add('rule:er_1','By a rule','x',project_id=self.p)['id']; issue=store.board_add('git-work:gw_1','An issue','x',project_id=self.p)['id']; self.tick()
  self.assertEqual(self.st(mine,rule,issue),['underway','todo','todo']); self.assertEqual(_t(rule)['held'],'look')
  _answer(self.s,json.dumps(dict(tasks=[dict(title='A',detail='a'),dict(title='B',detail='b')]))); self.tick(); self.assertEqual([k['status'] for k in _t(mine)['tasks']],['todo','todo'])
 def test_items_that_came_by_themselves_are_planned_one_after_the_other(self):
  store.look_limit_set(1); ids=[store.board_add('git-work:gw_%d'%i,f'Issue {i}','x',project_id=self.p)['id'] for i in range(3)]; self.tick(); self.assertEqual(sorted(self.st(*ids)),['todo','todo','underway'])
  _answer(self.s,json.dumps(dict(tasks=[dict(title='A',detail='a'),dict(title='B',detail='b')])))
  for _ in range(3): self.tick()
  self.assertEqual(sorted(self.st(*ids)),['todo','todo','underway']); at=next(i for i in ids if self.st(i)==['underway']); self.assertEqual([k['status'] for k in _t(at)['tasks']],['underway','underway'])
 def test_what_only_waits_holds_no_place_so_nothing_waits_for_itself(self):
  """An item that has begun, a rule's item and a task sent back each wait for another task; with a limit of one that task goes, not neither of the two."""
  store.look_limit_set(1,self.p)
  def item(by,sent):
   i=(store.board_add(by,'Item','x',project_id=self.p) if by else store.board_task_add('Item','x',self.p))['id']; kids=[self.add('Kid one'),self.add('Kid two')]
   _x("UPDATE board_tasks SET status='underway',sent=? WHERE id=?",sent,i); _x('UPDATE board_tasks SET product=? WHERE id IN (?,?)',i,*kids); _x("UPDATE board_tasks SET status='done',sent=?,finished=? WHERE id=?",sent,time.time(),kids[0]); return kids[1]
  for by,sent in (('',1),('rule:er_1',None)):
   with self.subTest(by=by):
    lone=self.add('Goes first'); kid=item(by,sent); store.board_task_set(kid,depends=[lone]); self.tick(); self.assertEqual(self.st(lone,kid),['underway','todo'],_t(lone)['note'])
    store.board_task_set(lone,status='done'); self.tick(); self.assertEqual(self.st(kid),['underway']); store.board_task_set(kid,status='cancelled'); self.tick()
  again=self.add('Was out'); _x('UPDATE board_tasks SET sent=1 WHERE id=?',again); lone=self.add('Goes first'); store.board_task_set(again,depends=[lone]); self.tick(); self.assertEqual(self.st(lone,again),['underway','todo']); store.board_task_set(lone,status='done'); store.board_task_set(again,status='cancelled'); self.tick()
  kid=item('rule:er_1',None); store.board_task_set(kid,paused=True); new=self.add('New'); self.tick(); self.assertEqual(self.st(new,kid),['underway','todo'])   # you paused all that is left of it
 def test_a_group_with_a_task_that_was_out_goes_and_is_not_held_by_its_own_task(self):
  store.look_limit_set(1,self.p); a=self.add('New one'); b=self.add('Was out'); _x('UPDATE board_tasks SET sent=1 WHERE id=?',b)
  for i in (a,b): store.board_task_set(i,group='docs')
  self.tick(); self.assertEqual(self.st(a),['underway'],_t(a)['note'])
 def test_an_item_an_agent_added_waits_before_it_is_planned(self):
  store.look_limit_set(1); self.wait(1); i=store.board_add(self.w1,'An agent wants more','x',project_id=self.p)['id']; self.tick(); self.assertEqual((self.st(i),_t(i)['held']),(['todo'],'look')); store.board_task_go(i); self.tick(); self.assertEqual(self.st(i),['underway'])
 def test_what_counts_and_what_does_not(self):
  def n(): return store.look_limit_get(self.p)['waiting']
  now=time.time(); [a,b]=self.wait(2); self.assertEqual(n(),2)
  store.board_task_set(b,paused=True); self.assertEqual(n(),1); store.board_task_set(b,paused=False)   # put off by you
  _x("INSERT INTO change_proposals(id,project,title,base_rev,state,created,updated) VALUES('lk_c1',?,'By hand',0,'open',?,?)",self.p,now,now); self.assertEqual(n(),3)
  t=self.add('In review'); _x("UPDATE board_tasks SET status='review' WHERE id=?",t)
  _x("INSERT INTO change_proposals(id,project,title,base_rev,state,created,updated) VALUES('lk_c2',?,'Of a worker',0,'open',?,?)",self.p,now,now)
  _x("INSERT INTO prompt_handoffs(id,to_device,from_device,from_pc,agent,prompt,status,created,worker_proposal) VALUES('lk_h',?,'web','','','x','answered',?,'lk_c2')",self.w1,now); self.addCleanup(_x,"DELETE FROM prompt_handoffs WHERE id='lk_h'")
  with store.connect() as c: store.wl_attempt(c,t,'lk_h','work','e','E')
  self.assertEqual(n(),3)   # an agent reviews it first
  _x("UPDATE board_tasks SET status='done' WHERE id=?",t); self.assertEqual(n(),4)
  _x("UPDATE board_tasks SET status='needs_you' WHERE id=?",t); self.assertEqual(n(),4)   # the task and its change are one thing
  _x("INSERT INTO clashes(id,project,base_rev,against_rev,state,created,updated) VALUES('lk_x',?,0,1,'open',?,?)",self.p,now,now); self.assertEqual(n(),5)
  for k in range(2): _x("INSERT INTO tasks(id,project,kind,name,target,status,revision,created,created_by) VALUES(?,?,'run','x',?,'held',1,?,'web')",f'lk_t{k}',self.p,self.w1,now)
  self.assertEqual(n(),6); kinds=[x['kind'] for x in store.look_waiting(self.p)['items']]; self.assertEqual(sorted(kinds),['change','clash','deploy','task','task','task'])
  store.decision_inbox(); _x("UPDATE di_pages SET state='deferred',deferred_until=? WHERE key IN ('clash:lk_x','deploy:'||?)",now+3600,self.p); self.addCleanup(_x,"DELETE FROM di_pages WHERE project=?",self.p); self.assertEqual(n(),4)
 def flow(self):
  """A recipe of this project with a flow of three steps."""
  save(self.p,{'a.py':'1'},'start'); r=store.routine_save(name='Flow '+self.t,prompt='',to=self.w1,recipe=dict(project=self.p,kind='status'))['id']
  def away():
   for t in ('routine_runs','recipes','recipe_runs','recipe_flows','recipe_flow_runs'): _x(f'DELETE FROM {t} WHERE routine=?',r)
   _x('DELETE FROM routines WHERE id=?',r)
  self.addCleanup(away); store.recipe_flow_set(r,[dict(id='one',title='One'),dict(id='two',title='Two',after=['one']),dict(id='three',title='Three',after=['one'])]); return r
 def test_a_flow_counts_once_and_goes_on(self):
  store.look_limit_set(1); r=self.flow(); a,b,c=[s['task'] for s in store.recipe_flow_run(r)['steps']]; lone=self.add('Lone'); self.tick(); self.assertEqual(self.st(a,lone),['underway','todo'])
  _x("UPDATE board_tasks SET status='done',handoff='',finished=? WHERE id=?",time.time(),a); self.wait(1); self.tick(); self.assertEqual(self.st(b,c,lone),['underway','underway','todo'])
 def test_a_flow_goes_on_after_a_person_did_or_approved_its_first_step(self):
  """No agent had that step, so it was never sent; the flow has begun all the same (hub 1.276.0: a person as a step)."""
  from hubstore import people_tasks as pt, recipe_flows as rf
  store.look_limit_set(1); r=self.flow(); _x('DELETE FROM recipe_flows WHERE routine=?',r)
  store.recipe_flow_set(r,[dict(id='ask',kind='person',title='Pick the colours'),dict(id='two',title='Two',after=['ask'])]); self.wait(1); got=store.recipe_flow_run(r); a,b=[s['task'] for s in got['steps']]; rf.rf_tick(); self.tick(); self.assertEqual(self.st(b),['todo'])
  [p]=[x[0] for x in _x("SELECT id FROM people_tasks WHERE words='Pick the colours' AND state='open'")]; self.addCleanup(_x,'DELETE FROM people_tasks WHERE id=?',p); pt.people_task_done_of('',p); rf.rf_tick(); self.tick(); self.assertEqual(self.st(a,b),['done','underway'],_t(b)['note'])
 def test_a_task_that_cannot_go_takes_no_place_from_one_that_can(self):
  store.look_limit_set(1); a=self.add('Needs the other'); b=self.add('Goes first'); _x('UPDATE board_tasks SET depends=? WHERE id=?',json.dumps([b]),a); self.tick(); self.assertEqual(self.st(a,b),['todo','underway'])
  store.board_task_set(b,status='cancelled'); c=self.add('Held for nobody'); store.board_agent_set(self.s,'strong','claude','opus',id=self.es,projects=[store.create_project('Apart '+self.t)['id']]); store.board_settings_set(failover=False,any_agent=False); _x("UPDATE board_tasks SET size='big' WHERE id=?",c); d=self.add('Free'); self.tick(); self.assertEqual(self.st(c,d),['todo','underway'])
 def test_a_recipe_leaves_its_run_out_and_the_ready_page_says_it(self):
  save(self.p,{'a.py':'1'},'start'); save(self.p,{'a.py':'2'},'more')
  store.look_limit_set(1); self.wait(1)
  with store.connect() as c: self.assertEqual(ll.look_run_waits(c,self.p,time.time()),'Waits: 1 thing in this project waits for you'); self.assertIn('waits for you',_board.board_would(c,self.p)['why'])
  r=store.routine_save(name='Weekly '+self.t,prompt='x',to=self.w1,schedule='every 6h',recipe=dict(kind='release_notes',project=self.p))['id']
  def away():
   for t in ('routine_runs','recipes','recipe_runs'): _x(f'DELETE FROM {t} WHERE routine=?',r)
   _x('DELETE FROM routines WHERE id=?',r)
  self.addCleanup(away); got=store.routine_run_rule(r); self.assertEqual((got['outcome'],got['detail']),('skipped','Left out this time. Waits: 1 thing in this project waits for you'))
  self.assertEqual(store.routine_run(r)['outcome'],'sent')   # Run now is yours
 def test_numbers_and_who_wins(self):
  for bad in (-1,51,True,'3',2.0):
   with self.assertRaises(ValueError,msg=str(bad)): store.look_limit_set(bad)
  with self.assertRaisesRegex(ValueError,'Project not found'): store.look_limit_set(2,'nope')
  store.look_limit_set(4); self.assertEqual((lambda v:(v['most'],v['hub'],v['own']))(store.look_limit_get(self.p)),(4,4,None)); store.look_limit_set(0,self.p); self.assertEqual((lambda v:(v['most'],v['own']))(store.look_limit_get(self.p)),(0,0))
  self.wait(6); a=self.add('New'); self.tick(); self.assertEqual(self.st(a),['underway']); store.look_limit_set(None,self.p); self.assertEqual(store.look_limit_get(self.p)['own'],None)
  self.assertIn('Waiting for you: follows the hub',[h['what'] for h in store.control_get(self.p)['history']]); store.look_limit_set(0); self.assertEqual(_x('SELECT * FROM look_limits'),[])
 def test_work_without_a_project_follows_the_hub(self):
  store.look_limit_set(1); self.wait(1,''); a=self.add('New',''); self.tick(); self.assertEqual((_t(a)['note'],_t(a)['held']),('Waits: 1 thing without a project waits for you','look')); self.assertIn('No project',[x['name'] for x in store.board_list()['look']])

class LookPeopleTests(AdminBase):
 def setUp(self):
  super().setUp(); _clean(); self.addCleanup(_clean)
 def test_no_key_sets_it_and_only_a_maintainer_does_on_their_page(self):
  for n in ('look_limit_get','look_limit_set','look_waiting','board_task_go'): self.assertIn(n,operations.ADMIN); self.assertNotIn(n,operations.DEVICE)
  self.assertTrue({'look_limit_get','look_waiting'}<=store.ROLE_OPS['auditor']); self.assertFalse({'look_limit_set','board_task_go'}&(store.ROLE_OPS['auditor']|store.ROLE_OPS['security']))
  self.assertIn('me_look_limit',sso_ops.PERSON_READS); self.assertNotIn('me_look_limit_set',sso_ops.PERSON_READS)
  a,b=store.create_project('A '+tag())['id'],store.create_project('B '+tag())['id']; store.hub_mode_set('multi'); self.addCleanup(store.hub_mode_set,'single'); ann=store.person_add('Ann '+tag(),'maintainer')
  store.project_member_set(a,ann['id'],'maintainer'); store.project_member_set(b,ann['id'],'viewer'); key=store.tokens_create('Ann laptop',ann['id'])['id']
  got=store.me_look_limit_of(key); self.assertEqual(([p['id'] for p in got['projects']],got['project']),([a],a)); self.assertEqual(store.me_look_limit_set_of(key,a,3)['own'],3)
  with self.assertRaises(store.Forbidden): store.me_look_limit_set_of(key,b,3)
  with self.assertRaisesRegex(ValueError,'Project not found'): store.me_look_limit_of(key,store.create_project('C '+tag())['id'])
  with self.assertRaises(ValueError): store.me_look_limit_set_of(key,'',3)
  self.assertIsNone(store.look_limit_get(b)['own'])
 def test_a_deleted_project_leaves_nothing_and_a_copy_keeps_the_number(self):
  p=store.create_project('Gone '+tag())['id']; store.look_limit_set(2,p); store.project_delete(p,p)
  self.assertEqual(_x('SELECT * FROM look_limits WHERE project=?',p),[])

@unittest.skipUnless(shutil.which('node'),'needs Node')
class LookPageTests(_Look):
 def test_as_a_person_does_it(self):
  """The real page scripts asking a real local server."""
  import server
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app)
  def page(step,**at):
   p=subprocess.run(['node',str(ROOT/'portal_tests'/'look_limit_live.js'),url,step,json.dumps(at)],capture_output=True,text=True,timeout=120); self.assertEqual(p.returncode,0,step+': '+p.stderr[-3500:]+p.stdout[-500:])
  page('settings'); page('project',project=self.p); mine=self.wait(2); a=self.add('New'); self.tick(); page('board',name='Shop '+self.t,open=mine); page('task',task=a); self.tick(); self.assertEqual(self.st(a),['underway'])
 def test_the_scripts_and_the_words(self):
  js=(ROOT/'static/js/look-limit.js').read_text('utf-8'); self.assertNotIn('innerHTML=',js); page=(ROOT/'static/index.html').read_text('utf-8'); self.assertIn('static/js/look-limit.js',page)
  me=(ROOT/'static/me.html').read_text('utf-8'); self.assertLess(me.index('static/js/look-limit.js'),me.index('static/js/me-look-limit.js')); self.assertNotIn('wip',js.lower())
