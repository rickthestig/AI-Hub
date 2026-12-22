"""Human and agent handoff (hub 1.185.0; TAKEOVER of the roadmap's longer-term features; hubstore/takeover.py, docs/takeover.md).
A disconnect during a takeover: exactly one writer holds the lease, unsaved work survives, the old worker cannot publish, and the next
worker sees the correction."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import board, takeover as tk
from hubweb import operations
__all__=['TakeoverTests']


class TakeoverTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Taken '+self.t)['id']
  save(self.p,{'app.py':'def get():\n    return 1\n'},'start')
  self.w=store.tokens_create('Worker '+self.t)['id']
  with store.connect() as c: c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.p,self.w))
  self.task=store.board_add('web','Rename get '+self.t,project_id=self.p,kind='task')['id']
  self.h='h'+self.t; now=time.time()
  with store.connect() as c:
   c.execute("INSERT INTO prompt_handoffs(id,from_device,from_pc,to_device,prompt,agent,created,status,claimed_by,claimed,lease_ttl,lease_until,project) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
             (self.h,'web','',self.w,'work','claude',now,'claimed',self.w,now,300,int(now)+300,self.p))
   c.execute("UPDATE board_tasks SET status='underway',handoff=?,stage='work' WHERE id=?",(self.h,self.task))
   c.execute('INSERT INTO worker_receipts(handoff,attempt,task,scope,revision,draft,saved) VALUES(?,?,?,?,?,?,?)',(self.h,'a'*32,self.task,'s',1,'Half done: renamed get in app.py, tests not run',now))
  self.addCleanup(self.drop)
 def drop(self):
  with store.connect() as c: c.execute("UPDATE board_tasks SET status='cancelled' WHERE id=?",(self.task,))

 def test_disconnect_one_writer_unsaved_work_survives_old_worker_refused_new_worker_sees_it(self):
  s=store.takeover_begin(self.task); tok=s['token']
  self.assertIn('Half done',s['worker_draft'])   # the worker's unsaved work came along
  with self.assertRaises(ValueError): store.checkpoint(self.p,1,'late save',files={'app.py':'eA=='},event_id='task-'+self.h,auth=self.w)   # it cannot publish
  with self.assertRaises(ValueError): store.prompt_handoff_report(self.w,self.h,'heartbeat')
  v=store.board_task_get('web',self.task); self.assertEqual(v['status'],'needs_you'); self.assertTrue(v['paused'])
  store.takeover_edit(s['id'],tok,'app.py','def fetch():\n    return 1\n',instructions='Keep the old name as an alias')
  with self.assertRaises(PermissionError): store.takeover_claim(s['id'])   # a second tab or person: the hold is alive
  with store.connect() as c: c.execute('UPDATE tk_sessions SET lease_until=? WHERE id=?',(time.time()-1,s['id']))   # the editor disconnected
  with self.assertRaises(PermissionError): store.takeover_edit(s['id'],tok,'app.py','lost\n')   # a lapsed hold edits nothing
  s2=store.takeover_claim(s['id']); tok2=s2['token']
  with self.assertRaises(PermissionError): store.takeover_edit(s['id'],tok,'app.py','old tab\n')   # the old token stays refused
  self.assertEqual(s2['files'],['app.py']); self.assertIn('+def fetch():',s2['diff'])   # unsaved work survived the disconnect
  store.takeover_return(s['id'],tok2)
  with self.assertRaises(ValueError): store.takeover_edit(s['id'],tok2,'app.py','after\n')
  v=store.board_task_get('web',self.task); self.assertEqual(v['status'],'todo'); self.assertFalse(v['paused'])
  with store.connect() as c:
   t=c.execute('SELECT * FROM board_tasks WHERE id=?',(self.task,)).fetchone()
   prompt=board._work_prompt(c,t,None)
  self.assertIn('+def fetch():',prompt); self.assertIn('Keep the old name as an alias',prompt)   # the next worker sees the correction
  self.assertEqual(store.get_project(self.p,history=False)['revision'],1)   # nothing was saved to the project

 def test_staged_change_comes_along_and_cancel(self):
  with store.connect() as c:
   c.execute("INSERT INTO change_proposals(id,project,title,base_rev,edits,key,state,created,updated) VALUES(?,?,?,?,?,?,?,?,?)",
             ('cp'+self.t,self.p,'staged',1,json.dumps([{'path':'app.py','content':'x\n'}]),self.w,'open',time.time(),time.time()))
   c.execute('UPDATE prompt_handoffs SET worker_proposal=? WHERE id=?',('cp'+self.t,self.h))
  s=store.takeover_begin(self.task)
  self.assertEqual(s['staged'][0]['path'],'app.py')
  with store.connect() as c: self.assertEqual(c.execute('SELECT state FROM change_proposals WHERE id=?',('cp'+self.t,)).fetchone()[0],'withdrawn')
  with self.assertRaises(ValueError): store.takeover_begin(self.task)   # once at a time
  with self.assertRaises(ValueError): store.takeover_return(s['id'],s['token'])   # nothing to hand back yet
  store.takeover_cancel(s['id'])
  self.assertEqual(store.board_task_get('web',self.task)['status'],'todo')
  with self.assertRaises(ValueError): store.takeover_claim(s['id'])

 def test_wiring(self):
  for n in ('takeover_begin','takeover_claim','takeover_heartbeat','takeover_edit','takeover_return','takeover_cancel','takeover_get'): self.assertIn(n,operations.ADMIN)
  from hubstore.admins import ADMIN_ACTOR_OPS
  for n in ('takeover_begin','takeover_claim','takeover_return','takeover_cancel'): self.assertIn(n,ADMIN_ACTOR_OPS)
  self.assertIn('takeover_get',operations.UNAUDITED)
