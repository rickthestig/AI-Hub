"""Work Log P2, replay and capacity (hub 1.156.0; docs/work-log.md): capacity across computers (a big task waits for room while small ones
still go, GPU work goes only where a GPU was reported), and replay, retry from a checkpoint, comparison between agents in isolated, expiring
previews that never deploy or carry secrets, and regression tests from what went wrong."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json
import store
from hub_tests.board_cases import _Base, _t
from hubstore import board_capacity as cap, board_replay as rp, worker_status
__all__=['CapacityTests','ReplayTests']

def rev(p): return store.get_project(p,history=False)['revision']

class CapacityTests(_Base):
 def report(self,key,**kw):
  r=dict(ready=True,reason='ready',profiles=[],cpus=3,memory_mb=6144,load=10); r.update(kw)
  with store.connect() as c: worker_status.record(c,key,r,time.time())
 def one_computer(self):
  self.es=store.board_agent_set(self.s,'strong','claude','opus',max_parallel=5)['id']
  self.ew=store.board_agent_set(self.s,'worker','claude','sonnet',max_parallel=5)['id']
  store.board_settings_set(review='off',parallel=10)
 def add(self,title,size='small',detail=''):
  tid=store.board_task_add(title+' '+self.t,detail,size=size,kind='task')['id']; store.board_tick(); return tid
 def test_a_big_task_waits_for_room_and_small_ones_still_go(self):
  self.one_computer(); self.report(self.s,cpus=2,memory_mb=3072)
  b1=self.add('Big one','big'); self.assertEqual(_t(b1)['status'],'underway')
  b2=self.add('Big two','big'); t=_t(b2)
  self.assertEqual(t['status'],'todo'); self.assertIn('needs 2 GB of memory, 1 GB free on',t['note'])
  s1=self.add('Small one'); self.assertEqual(_t(s1)['status'],'underway')   # smaller work still moves
  view=store.board_capacity_view()
  host=next(h for h in view['hosts'] if h['held']['tasks']==2)
  self.assertEqual((host['cpus'],host['free']['cpus'],host['free']['memory_mb']),(2,0,512))
  self.assertIn(b2,[w['id'] for w in view['waiting']])
 def test_under_load_only_small_tasks_go(self):
  self.one_computer(); self.report(self.s,load=95)
  b=self.add('Big','big'); self.assertEqual(_t(b)['status'],'todo'); self.assertIn('under load (95%)',_t(b)['note'])
  s=self.add('Small'); self.assertEqual(_t(s)['status'],'underway')
 def test_needs_line_and_gpu(self):
  self.assertEqual(cap.cap_needs(dict(size='small',detail='Train it.\nNeeds: 4 CPUs, 16 GB memory, GPU, 20 GB disk')),
   dict(cpus=4,memory_mb=16384,gpu=1,disk_gb=20.0))
  self.assertEqual(cap.cap_needs(dict(size='big',detail='')),dict(cpus=1,memory_mb=2048,gpu=0,disk_gb=0))
  self.one_computer(); self.report(self.s,cpus=8,memory_mb=32768)
  g=self.add('Train','small','Needs: GPU'); t=_t(g)
  self.assertEqual(t['status'],'todo'); self.assertIn('needs a GPU',t['note'])
  with store.connect() as c:
   c.execute('INSERT INTO setup_found(device,observed,report) VALUES(?,?,?)',(self.s,time.time(),json.dumps(dict(gpus=[dict(vendor='nvidia',name='RTX',memory_mb=12000,shared=False)],disk_free_gb=50))))
  store.board_tick(); self.assertEqual(_t(g)['status'],'underway')
  g2=self.add('Train again','small','Needs: GPU'); self.assertIn('needs 1 GPU, 0 free',_t(g2)['note'])   # one GPU task per GPU
  d=self.add('Disk','small','Needs: 80 GB disk'); self.assertIn('GB of free disk',_t(d)['note'])
 def test_a_computer_that_reports_nothing_is_not_limited(self):
  self.one_computer()
  for i in range(3): self.assertEqual(_t(self.add(f'Big {i}','big'))['status'],'underway')

class ReplayTests(_Base):
 def setUp(self):
  super().setUp(); self.roster(review='off')
  self.p=store.create_project('Replay '+self.t)['id']
  save(self.p,{'src/app.py':'x=1\n'},'start')
  self.tid=store.board_task_add('Change the app '+self.t,'Change src/app.py.\napi_key=abc123def456',project_id=self.p,kind='task')['id']; store.board_tick()
  hid=_t(self.tid)['handoff']; self.key=self.key_for(hid); store.prompt_handoff_claim(self.key,hid)
  store.patch_files(self.p,rev(self.p),'worker edits',[dict(path='src/app.py',old='x=1',new='x=2')],event_id='task-'+hid)
  self.saved=rev(self.p)
  store.prompt_handoff_reply(self.key,hid,'Changed src/app.py.'); store.board_tick()
 def key_for(self,hid):
  return next(k for k in (self.w1,self.w2,self.s) if any(w['id']==hid for w in store.prompt_handoffs_poll(k)['waiting']))
 def test_the_record_keeps_what_it_ran_with_and_no_secrets(self):
  r=store.board_replay_plan(self.tid)
  self.assertEqual(r['base_revision'],1); self.assertEqual(r['saved_revisions'],[self.saved])
  self.assertIn('src/app.py',r['references']); self.assertNotIn('abc123def456',json.dumps(r))
  self.assertTrue(r['routing']); self.assertTrue(r['instructions']['prompt'])
  self.assertEqual(r['outcome'],'verified')
 def test_replay_runs_in_an_expiring_preview_with_no_home(self):
  got=store.board_replay_start(self.tid,'replay',hours=1)
  pv=got['replays'][0]['preview']; self.assertNotEqual(pv,self.p)
  with store.connect() as c:
   from hubstore.lookups import _manifest
   m=_manifest(c,pv,rev(pv)); self.assertEqual(set(m),{'src/app.py'})
   self.assertFalse(c.execute('SELECT 1 FROM homes WHERE project=?',(pv,)).fetchone())   # never deploys
  self.assertEqual(store.read_file(pv,'src/app.py')['text'],'x=1\n')   # the original revision
  bt=_t(got['replays'][0]['board_task']); self.assertIn('Replay note',bt['detail']); self.assertNotIn('abc123def456',bt['detail'])
  self.assertEqual(store.board_replays(self.tid)['replays'][0]['state'],'running')
  with store.connect() as c: c.execute('UPDATE board_replays SET expires=? WHERE task=?',(time.time()-1,self.tid))
  self.assertEqual(store.board_replays(self.tid)['replays'][0]['state'],'expired')
  with self.assertRaises(Exception): store.get_project(pv)
 def test_retry_from_a_checkpoint_and_compare_agents(self):
  got=store.board_replay_start(self.tid,'retry',entries=[self.e1,self.e2],hours=2)
  self.assertEqual(got['revision'],self.saved); self.assertEqual(len(got['replays']),2)
  for r in got['replays']:
   self.assertEqual(store.read_file(r['preview'],'src/app.py')['text'],'x=2\n')   # the revision the task saved
   t=_t(r['board_task'])
   if t['status']=='underway': self.assertEqual(t['assignee'],r['entry'])   # held to its agent
  side=store.board_replays(self.tid)['replays']; self.assertEqual({x['entry'] for x in side},{self.e1,self.e2})
  self.assertEqual({x['kind'] for x in side},{'compare'})
  with self.assertRaises(ValueError): store.board_replay_start(self.tid,'retry',revision=1)
  with self.assertRaises(ValueError): store.board_replay_start(self.tid,'replay',entries=['nope'])
  with self.assertRaises(ValueError): store.board_replay_start(self.tid,'replay',hours=0)
 def test_regression_test_from_what_went_wrong(self):
  with self.assertRaises(ValueError): store.board_replay_regression(self.tid)   # nothing went wrong
  bad=store.board_task_add('Remove note '+self.t,'',project_id=self.p,kind='task')['id']; store.board_tick()
  hid=_t(bad)['handoff']; key=self.key_for(hid); store.prompt_handoff_claim(key,hid)
  store.patch_files(self.p,rev(self.p),'worker edits',[dict(path='src/app.py',content='')],event_id='task-'+hid)
  store.prompt_handoff_reply(key,hid,'Removed src/app.py.'); store.board_tick()
  store.board_task_set(bad,status='done')
  got=store.board_replay_regression(bad)
  t=_t(got['task']); self.assertTrue(t['title'].startswith('Regression test: Remove note')); self.assertEqual(t['project'],self.p)
  self.assertIn('Claim that did not match',t['detail'])
