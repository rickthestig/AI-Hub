"""Disk reservations and strict resource requests (hub 1.160.0; December 20 review, reliability items 2 and 3; docs/capacity.md)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json
import store
from hub_tests.board_cases import _Base, _t
from hubstore import board_capacity as cap, worker_status
__all__=['DiskHoldTests','NeedsParsingTests']


class DiskHoldTests(_Base):
 def setUp(self):
  super().setUp()
  store.board_agent_set(self.s,'strong','claude','opus',max_parallel=5); store.board_agent_set(self.s,'worker','claude','sonnet',max_parallel=5)
  store.board_settings_set(review='off',parallel=10)
  with store.connect() as c: worker_status.record(c,self.s,dict(ready=True,reason='ready',profiles=[],cpus=16,memory_mb=65536,load=5),time.time())
 def disk(self,free,at=None,key=None):
  with store.connect() as c:
   c.execute('''INSERT INTO setup_found(device,observed,report) VALUES(?,?,?) ON CONFLICT(device) DO UPDATE SET observed=excluded.observed,
    report=excluded.report''',(key or self.s,at or time.time(),json.dumps(dict(disk_free_gb=free,gpus=[]))))
 def add(self,title,detail):
  tid=store.board_task_add(title+' '+self.t,detail,kind='task')['id']; return tid
 def test_two_15_gb_tasks_on_20_gb_free_do_not_both_go_in_one_plan(self):
  self.disk(20)
  a=self.add('One','Needs: 15 GB disk'); b=self.add('Two','Needs: 15 GB disk'); store.board_tick()
  got=sorted([_t(a)['status'],_t(b)['status']]); self.assertEqual(got,['todo','underway'])
  waiting=_t(a) if _t(a)['status']=='todo' else _t(b)
  self.assertIn('needs 15 GB of free disk, 5 GB free on',waiting['note']); self.assertIn('15 GB held by work running there',waiting['note'])
  big=self.add('Big','Needs: 21 GB disk'); store.board_tick(); self.assertEqual(_t(big)['status'],'todo')   # one request over the free disk still waits
  view=store.board_capacity_view(); host=next(h for h in view['hosts'] if h['held']['tasks'])
  self.assertEqual((host['held']['disk_gb'],host['free']['disk_gb']),(15,5))
 def test_a_newer_reading_counts_only_what_running_work_has_not_used(self):
  self.disk(20)
  a=self.add('One','Needs: 15 GB disk'); store.board_tick(); self.assertEqual(_t(a)['status'],'underway')
  time.sleep(0.01); self.disk(10)   # the running task has written 10 GB since it started: 5 GB of its 15 is still to come
  b=self.add('Two','Needs: 4 GB disk'); store.board_tick(); self.assertEqual(_t(b)['status'],'underway')   # 10 free - 5 still held = 5 >= 4
  c=self.add('Three','Needs: 3 GB disk'); store.board_tick()
  self.assertEqual(_t(c)['status'],'todo'); self.assertIn('needs 3 GB of free disk, 1 GB free on',_t(c)['note'])   # 10 - (5 + 4)
 def test_holds_end_with_the_work_and_survive_nothing_else(self):
  self.disk(20)
  a=self.add('One','Needs: 15 GB disk'); store.board_tick(); self.assertEqual(_t(a)['status'],'underway')
  with store.connect() as c: self.assertEqual(tuple(c.execute('SELECT disk_gb,free_at_start FROM board_disk_holds WHERE task=?',(a,)).fetchone()),(15.0,20))
  with store.connect() as c: c.execute("UPDATE board_tasks SET status='cancelled' WHERE id=?",(a,))
  b=self.add('Two','Needs: 15 GB disk'); store.board_tick(); self.assertEqual(_t(b)['status'],'underway')   # the cancelled task holds nothing
  with store.connect() as c:
   self.assertIsNone(c.execute('SELECT 1 FROM board_disk_holds WHERE task=?',(a,)).fetchone())   # dropped at the next plan
   self.assertIsNotNone(c.execute('SELECT 1 FROM board_disk_holds WHERE task=?',(b,)).fetchone())
 def test_an_old_free_disk_reading_does_not_count(self):
  self.disk(1,at=time.time()-3*3600)   # three hours old: says nothing about free disk now
  a=self.add('One','Needs: 15 GB disk'); store.board_tick(); self.assertEqual(_t(a)['status'],'underway')


class NeedsParsingTests(_Base):
 def test_fractions_zero_gpus_negative_and_oversized(self):
  n=cap.needs_check('Needs: 1.5 CPUs, 0 GPUs')
  self.assertEqual((n['needs']['cpus'],n['needs']['gpu']),(2,0)); self.assertEqual(n['notes'],['1.5 CPUs rounds up to 2'])
  self.assertEqual(cap.needs_check('Needs: 4 CPUs, 16 GB memory, GPU, 20 GB disk')['needs'],dict(cpus=4,memory_mb=16384,gpu=1,disk_gb=20.0))
  self.assertEqual(cap.needs_check('Needs: no GPU')['needs']['gpu'],0)
  self.assertEqual(cap.needs_check('Needs: 2 GPUs')['needs']['gpu'],2)
  for line,field,why in (('Needs: -2 CPUs','cpus','below zero'),('Needs: 300 CPUs','cpus','more than the 256'),('Needs: 9999 GB memory','memory_mb','more than the 4096'),
                         ('Needs: -1 GPU','gpu','below zero'),('Needs: 99 GPUs','gpu','more than the 16'),('Needs: 2000000 GB disk','disk_gb','more than the 1048576'),
                         ('Needs: 0 CPUs','cpus','not a request')):
   with self.subTest(line=line):
    got=cap.needs_check(line,'small'); self.assertEqual(got['needs'][field],dict(cpus=1,memory_mb=512,gpu=0,disk_gb=0)[field]); self.assertIn(why,' '.join(got['problems']))
 def test_preview_and_the_task_both_read_it_the_same_way(self):
  p=store.board_needs_preview('Train it.\nNeeds: 1.5 CPUs, 0.5 GB memory, 0 GPUs, 3 GB disk','big')
  self.assertEqual(p['summary'],'2 CPUs, 0.5 GB memory, 3 GB disk'); self.assertEqual(p['problems'],[])
  self.assertEqual(cap.cap_needs(dict(size='big',detail='Needs: 1.5 CPUs, 0.5 GB memory, 0 GPUs, 3 GB disk')),p['needs'])
  with self.assertRaises(ValueError): store.board_needs_preview('x','huge')
 def test_gpus_count_once_per_computer_and_old_reports_go(self):
  k2=store.tokens_create('second agent '+self.t)['id']
  with store.connect() as c:
   fp=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(self.s,)).fetchone()[0] or 'fp-'+self.t
   c.execute('UPDATE tokens SET fingerprint=? WHERE id IN (?,?)',(fp,self.s,k2))
   rtx=dict(vendor='nvidia',name='RTX 4090',memory_mb=24000,shared=False)
   for k in (self.s,k2): c.execute('INSERT INTO setup_found(device,observed,report) VALUES(?,?,?)',(k,time.time(),json.dumps(dict(gpus=[rtx]))))
   from hubstore.formats import _pc
   host=cap.cap_host(c,_pc(fp))
   self.assertEqual(len(host['gpus']),1)   # two agents on one computer, one GPU
   c.execute('UPDATE setup_found SET observed=? WHERE device IN (?,?)',(time.time()-3*86400,self.s,k2))
   self.assertIsNone(cap.cap_host(c,_pc(fp)))   # reports three days old: nothing to go on
