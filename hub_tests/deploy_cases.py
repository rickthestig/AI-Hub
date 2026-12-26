"""Deploy status and full task logs (hub 1.21.0): hubstore/deploys.py, fed by tasks_report."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hubstore import deploys, tasks
import base64

def run(device,status,output):
 """The home device takes its next task and reports it: what the AI Hub agent does."""
 t=store.tasks_claim(device)[0]; store.tasks_report(device,t['id'],status,output); return t['id']
def homed(files=None):
 p=store.create_project('Deploy '+tag())['id']; save(p,files or {'a.txt':'1'})
 d=store.tokens_create('home-'+tag())['id']; store.home_set(p,d); return p,d

class DeployLogTests(unittest.TestCase):
 def test_full_log_is_kept_with_secrets_stripped(self):
  p,d=homed()
  body='\n'.join(f'step {i}: building' for i in range(3000))
  out='Pulled revision 0 -> 1\n$ ./deploy.sh\n'+body+'\nexport API_TOKEN=abcd1234efgh5678\nAuthorization: Bearer abcdefghijklmnop\nghp_'+'A'*30+'\ndone\n'
  tid=run(d,'done',out)
  row=[t for t in store.tasks_list(p,d) if t['id']==tid][0]
  self.assertLessEqual(len(row['result']),8000); self.assertNotIn('abcd1234efgh5678',row['result'])   # the task row keeps the end only
  log=store.deploy_log(tid,limit=200000)
  self.assertGreater(log['size'],8000); self.assertEqual(log['offset'],0); self.assertIsNone(log['next_offset'])
  self.assertTrue(log['text'].startswith('Pulled revision 0 -> 1')); self.assertIn('step 0: building',log['text'])
  for secret in ('abcd1234efgh5678','abcdefghijklmnop','ghp_'+'A'*30): self.assertNotIn(secret,log['text'])
  self.assertIn('API_TOKEN=[redacted]',log['text']); self.assertEqual((log['project'],log['device'],log['kind'],log['status']),(p,d,'sync','done'))
 def test_paging_and_find(self):
  p,d=homed(); out='Pulled revision 0 -> 1\n'+''.join(f'line {i:05d}\n' for i in range(1000))
  tid=run(d,'done',out)
  tail=store.deploy_log(tid,limit=5)   # clamped to 1000
  self.assertEqual(len(tail['text']),1000); self.assertTrue(out.endswith(tail['text'])); self.assertIsNone(tail['next_offset'])
  first=store.deploy_log(tid,offset=0,limit=1000); self.assertEqual(first['text'],out[:1000]); self.assertEqual(first['next_offset'],1000)
  second=store.deploy_log(tid,offset=first['next_offset'],limit=1000); self.assertEqual(second['text'],out[1000:2000])
  hits=store.deploy_log(tid,find='LINE 00042')['matches']; self.assertEqual(hits,[{'line':44,'text':'line 00042'}])
  self.assertEqual(len(store.deploy_log(tid,find='line')['matches']),200)   # capped
  for args,why in (((tid,),{'offset':'x'}),((tid,),{'limit':True})):
   with self.subTest(why=why), self.assertRaises(ValueError): store.deploy_log(*args,**why)
  with self.assertRaisesRegex(ValueError,'not found'): store.deploy_log('nope')
  waiting=store.task_create(p,d,'run','deploy')['id']
  with self.assertRaisesRegex(ValueError,'pending'): store.deploy_log(waiting)
 def test_the_next_revision_waits_for_the_one_before_it(self):
  "Hub 1.306.0: saves made while a revision is being put live become one next task with the newest of them, not a line of them."
  p,d=homed(); other,_=homed(); store.home_set(other,d)
  first=[t for t in store.tasks_claim(d) if t['project']==p]; self.assertEqual(len(first),1)
  for i in (2,3,4): save(p,{'a.txt':str(i)}); self.assertEqual([t for t in store.tasks_claim(d,running=[first[0]['id']]) if t['project']==p],[])
  waits=[t for t in store.tasks_list(p,d) if t['status']=='pending']; self.assertEqual([t['revision'] for t in waits],[4])
  run_one=store.task_create(p,d,'run','backup')['id']
  with store.connect() as c: ask=tasks._queue(c,p,d,'check','lint',4,'')
  self.assertEqual([t['id'] for t in store.tasks_claim(d)],[ask])   # a check works in a folder of its own; an action asked for after a save waits for that save
  store.tasks_report(d,first[0]['id'],'failed','no'); got=store.tasks_claim(d); self.assertEqual([(t['id'],t['revision']) for t in got],[(waits[0]['id'],4),(run_one,4)])
  store.tasks_report(d,run_one,'done','ok'); early=store.task_create(p,d,'run','backup')['id']; self.assertEqual([t['id'] for t in store.tasks_claim(d)],[early])   # nothing waits before it
  with store.connect() as c: c.execute("UPDATE tasks SET claimed=0 WHERE id=?",(got[0]['id'],))   # a computer that went away while it worked
  save(p,{'a.txt':'5'}); back=store.tasks_claim(d); self.assertEqual(len([t for t in back if t['project']==p and t['kind']=='sync']),1)
 def test_long_logs_keep_start_and_end(self):
  with unittest.mock.patch.object(deploys,'LOG_MAX',100), unittest.mock.patch.object(deploys,'LOG_HEAD',30):
   kept=deploys._keep('S'*30+'m'*500+'E'*70)
  self.assertTrue(kept.startswith('S'*30)); self.assertTrue(kept.endswith('E'*70)); self.assertIn('500 characters cut',kept)
  self.assertEqual(deploys._keep('short'),'short')
 def test_logs_go_with_their_task_and_heads_with_their_project(self):
  p,d=homed(); tid=run(d,'done','Pulled revision 0 -> 1\nok')
  with store.connect() as c: c.execute('UPDATE tasks SET finished=? WHERE id=?',(time.time()-15*86400,tid))
  store.tasks_claim(d)   # the 14-day sweep runs here
  with self.assertRaisesRegex(ValueError,'not found'): store.deploy_log(tid)
  with store.connect() as c: self.assertIsNotNone(c.execute('SELECT 1 FROM deploy_heads WHERE project=?',(p,)).fetchone())
  store.project_delete(p,confirm=p)
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM deploy_heads WHERE project=?',(p,)).fetchone())
 def test_restricted_keys_read_only_their_projects_logs(self):
  p,d=homed(); tid=run(d,'done','Pulled revision 0 -> 1\nok')
  k=store.tokens_create('limited-'+tag())['id']; store.device_restrict(k)
  with self.assertRaises(store.Forbidden): store.authorize(k,'deploy_log',{'task_id':tid})
  with self.assertRaises(store.Forbidden): store.authorize(k,'deploy_status',{'project_id':p})
  store.access_grant(p,k)
  store.authorize(k,'deploy_log',{'task_id':tid}); store.authorize(k,'deploy_status',{'project_id':p})
  reader=store.tokens_create('reader-'+tag())['id']; store.key_policy(reader,True,False)
  store.authorize(reader,'deploy_log',{'task_id':tid}); store.authorize(reader,'deploy_status',{'project_id':p})   # reading is allowed to a read-only key

class DeployStatusTests(unittest.TestCase):
 def test_no_home(self):
  p=store.create_project('No home '+tag())['id']; save(p,{'a':'1'})
  s=store.deploy_status(p); self.assertEqual((s['state'],s['homes'],s['revision'],s['latest']),('no_home',[],1,1)); self.assertIn('--after-pull',s['message'])
  for bad in (0,2,True,'1'):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.deploy_status(p,bad)
 def test_a_busy_home_is_not_called_off(self):   # 1.323.0
  p,d=homed(); store.tasks_claim(d); save(p,{'a.txt':'2'}); s=store.deploy_status(p); self.assertEqual((s['state'],s['homes'][0]['busy_with']),('waiting','revision 1')); self.assertIn('busy with revision 1',s['message']); self.assertNotIn('off',s['message'])
 def test_waiting_deploying_live_failed_and_retry(self):
  p,d=homed()
  s=store.deploy_status(p); self.assertEqual(s['state'],'waiting'); self.assertEqual(s['homes'][0]['task']['status'],'pending')
  t=store.tasks_claim(d)[0]; self.assertEqual(store.deploy_status(p)['state'],'deploying')
  store.tasks_report(d,t['id'],'done','Pulled revision 0 -> 1\n$ make deploy\nok')
  s=store.deploy_status(p); h=s['homes'][0]
  self.assertEqual((s['state'],h['state'],h['live_revision'],h['task']['id']),('live',)*2+(1,t['id']))
  save(p,{'a.txt':'2'}); self.assertEqual(store.deploy_status(p)['state'],'waiting')
  self.assertEqual(store.deploy_status(p,1)['state'],'live')   # the older revision is still live
  bad=run(d,'failed','Pulled revision 1 -> 2\n$ make deploy\nError: port 8000 already in use\nexit status 1')
  s=store.deploy_status(p); h=s['homes'][0]
  self.assertEqual((s['state'],h['task']['id'],h['pulled_revision'],h['live_revision']),('failed',bad,2,1))
  self.assertIn('Error: port 8000 already in use',h['errors']); self.assertIn('deploy_log',s['message'])
  store.task_create(p,d,'run','deploy')   # retry the deploy of what was pulled
  h=store.deploy_status(p)['homes'][0]
  self.assertEqual((h['state'],h['last_attempt']['id']),('waiting',bad)); self.assertIn('failed',h['note'])
  run(d,'done','$ make deploy\nok')
  self.assertEqual((store.deploy_status(p)['state'],store.deploy_status(p)['homes'][0]['live_revision']),('live',2))
 def test_held_for_approval_then_declined_or_approved(self):
  p,d=homed(); run(d,'done','Pulled revision 0 -> 1\nok')
  writer=store.tokens_create('writer-'+tag())['id']; b64=lambda s: base64.b64encode(s.encode()).decode()
  store.deploy_rule_set(p,'approve')   # the owner's deploy setting (Access settings) holds saves by keys
  try:
   store.checkpoint(p,1,'two',files={'a.txt':b64('2')},auth=writer)
   s=store.deploy_status(p); self.assertEqual((s['state'],s['homes'][0]['task']['status']),('approval','held')); self.assertIn('approval',s['message'])
   self.assertEqual(store.tasks_claim(d),[])   # nothing pulls the held save
   tid=s['homes'][0]['task']['id']
   with self.assertRaisesRegex(ValueError,'held'): store.deploy_log(tid)
   store.deploy_reject(tid); self.assertEqual(store.deploy_status(p)['state'],'declined')
   store.checkpoint(p,2,'three',files={'a.txt':b64('3')},auth=writer)
   s=store.deploy_status(p); self.assertEqual(s['state'],'approval')
   store.deploy_approve(s['homes'][0]['task']['id'],3); self.assertEqual(store.deploy_status(p)['state'],'waiting')
   run(d,'done','Pulled revision 1 -> 3\nok'); self.assertEqual(store.deploy_status(p)['state'],'live')
  finally: store.deploy_rule_set(p,'')
 def test_already_at_revision_deploys_nothing(self):
  p,d=homed(); run(d,'done','Already at revision 1')
  self.assertEqual(store.deploy_status(p)['state'],'unknown')
  run_other=store.task_create(p,d,'run','backup')['id']; t=store.tasks_claim(d)[0]; store.tasks_report(d,t['id'],'done','ok')
  self.assertEqual(t['id'],run_other); self.assertEqual(store.deploy_status(p)['state'],'unknown')   # other run actions are not deploys
  self.assertEqual(store.deploy_log(run_other)['text'],'ok')   # but their logs are kept
 def test_a_failed_sync_without_a_pull_counts_against_its_revision(self):
  p,d=homed(); run(d,'failed','could not reach the hub: timed out')
  h=store.deploy_status(p)['homes'][0]; self.assertEqual(h['state'],'failed'); self.assertIn('could not reach the hub: timed out',h['errors'])
 def test_every_home_must_be_live(self):
  p,d=homed(); e=store.tokens_create('home2-'+tag())['id']; store.home_set(p,e)
  run(d,'done','Pulled revision 0 -> 1\nok')
  s=store.deploy_status(p); self.assertEqual(s['state'],'waiting'); self.assertEqual(sorted(h['state'] for h in s['homes']),['live','waiting'])
  run(e,'done','Pulled revision 0 -> 1\nok'); self.assertEqual(store.deploy_status(p)['state'],'live')

class DeployMcpTests:
 """MCP deploy_status / deploy_log. Copied onto EndToEnd (live server) by test_hub.py."""
 def test_deploy_status_over_mcp(self):
  h=self.mcp_headers(store.tokens_create('Connector: Deploy '+tag())['token'])
  p,d=homed(); tid=run(d,'done','Pulled revision 0 -> 1\nall good')
  r=self.call(h,'deploy_status',project_id=p,wait_seconds=1); self.assertFalse(r.get('isError'),r)
  self.assertIn('"state":"live"',r['content'][0]['text'].replace(' ',''))
  r=self.call(h,'deploy_log',task_id=tid); self.assertFalse(r.get('isError'),r); self.assertIn('all good',r['content'][0]['text'])
  save(p,{'a.txt':'2'}); start=time.time()
  r=self.call(h,'deploy_status',project_id=p,wait_seconds=1); self.assertIn('"state":"waiting"',r['content'][0]['text'].replace(' ',''))
  self.assertLess(time.time()-start,10)
