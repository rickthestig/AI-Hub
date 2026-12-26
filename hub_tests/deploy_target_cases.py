"""Deploy targets (hub 1.153.0, client aihub-1.78.0; hubstore/deploy_targets.py, client/aihubclient/docker_deploy.py, docs/deploy-targets.md):
computers that allow Docker deploys report their stacks, an owner picks a new stack or one to join for a project in Settings or the board's
Add box, and the computer checks the project's compose file before it starts anything."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import importlib, json, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock
import store
from hubstore import admins, deploy_targets as dt
from hubstore.policy import Forbidden
from hubweb import operations
from hub_tests.board_cases import _clear
from hub_tests.teamwork_users_cases import single
__all__=['DeployTargetTests','DeployTargetBoardTests','DockerDeployClientTests']

STACKS=dict(docker=True,allowed=True,stacks=[dict(name='media',status='running(3)',services=[dict(name='jellyfin'),dict(name='swag')]),
 dict(name='tools',status='exited(1)',services=[dict(name='api',project='other-proj')])])

def _tasks(p,dev):
 with store.connect() as c: return [dict(r) for r in c.execute('SELECT kind,name,status,revision FROM tasks WHERE project=? AND target=? ORDER BY created',(p,dev))]

class DeployTargetTests(unittest.TestCase):
 def setUp(self):
  single(); self.t=tag()
  self.k=store.tokens_create(f'Server {self.t}')['id']
  self.p=store.create_project('Deploy target '+self.t)['id']
  store.patch_files(self.p,0,'First',[{'path':'compose.yaml','content':'services: {}'}])
 def test_ask_then_report(self):
  self.assertTrue(store.deploy_found_report(self.k)['look_now'])
  self.assertTrue(store.deploy_found_report(self.k,STACKS)['kept'])
  self.assertFalse(store.deploy_found_report(self.k)['look_now'])
  time.sleep(0.01); store.deploy_rescan(); self.assertTrue(store.deploy_found_report(self.k)['look_now'])
  with self.assertRaises(Forbidden): store.deploy_found_report('web')
 def test_not_allowed_lists_no_stacks(self):
  store.deploy_found_report(self.k,dict(STACKS,allowed=False))
  m=next(x for x in store.deploy_targets_list()['computers'] if x['key']==self.k)
  self.assertEqual((m['docker'],m['allowed'],m['stacks'],m['candidates']),(True,False,[],[]))
  with self.assertRaises(ValueError): store.deploy_target_set(self.p,f'{self.k}:new')
 def test_bad_reports_refused_and_bounded(self):
  for bad in ('x',dict(docker='yes',allowed=True),dict(docker=True,allowed=True,stacks=[dict(name='Bad Name')]),
              dict(docker=True,allowed=True,stacks=[dict(name='ok',services=[dict(name='../x')])]),dict(docker=True,allowed=True,stacks=[dict(name='a')]*41)):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.deploy_found_report(self.k,bad)
  store.deploy_found_report(self.k,dict(STACKS,secret='sk-x',stacks=[dict(name='a',status='x'*500,env={'K':'v'},services=[dict(name='s',project='not ok!',path='/home/x')])]))
  with store.connect() as c: rep=c.execute('SELECT report FROM deploy_found WHERE device=?',(self.k,)).fetchone()[0]
  for word in ('sk-x','env','/home/x','not ok!','x'*41): self.assertNotIn(word,rep)
 def test_candidates_and_choosing_a_new_stack(self):
  store.deploy_found_report(self.k,STACKS)
  v=store.deploy_targets_list(self.p); m=next(x for x in v['computers'] if x['key']==self.k)
  ids=[x['id'] for x in m['candidates']]
  self.assertEqual(ids,[f'{self.k}:new',f'{self.k}:join:media',f'{self.k}:join:tools'])
  self.assertEqual(m['candidates'][0]['stack'],dt.stack_for(self.p))
  got=store.deploy_target_set(self.p,f'{self.k}:new')
  self.assertEqual((got['mode'],got['stack']),('new',dt.stack_for(self.p)))
  self.assertIn({'project':self.p,'device':self.k},store.homes_list(self.p))
  self.assertEqual([(t['kind'],t['name'],t['status']) for t in _tasks(self.p,self.k)],[('deploy_setup','new','pending')])   # nothing deploys yet
  t=store.deploy_targets_list(self.p)['targets'][0]
  self.assertEqual((t['stack'],t['device'],t['last']['kind']),(dt.stack_for(self.p),self.k,'deploy_setup'))
 def test_join_must_be_reported_and_move_replaces_home(self):
  store.deploy_found_report(self.k,STACKS)
  with self.assertRaises(ValueError): store.deploy_target_set(self.p,f'{self.k}:join:nope')
  for bad in ('', 'x', f'{self.k}:join:Bad Name', f'{self.k}:wat'):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.deploy_target_set(self.p,bad)
  store.deploy_target_set(self.p,f'{self.k}:join:media')
  self.assertEqual(_tasks(self.p,self.k)[-1]['name'],'join.media')
  k2=store.tokens_create(f'Other {self.t}')['id']; store.deploy_found_report(k2,STACKS)
  store.deploy_target_set(self.p,f'{k2}:new')
  homes=[h['device'] for h in store.homes_list(self.p)]
  self.assertEqual(homes,[k2]); self.assertFalse([t for t in _tasks(self.p,self.k) if t['status']=='pending'])
  store.deploy_target_unset(self.p)
  self.assertEqual(store.homes_list(self.p),[]); self.assertEqual(store.deploy_targets_list(self.p)['targets'],[])
  with self.assertRaises(ValueError): store.deploy_target_unset(self.p)
 def test_stale_report_cannot_be_picked(self):
  store.deploy_found_report(self.k,STACKS)
  with store.connect() as c: c.execute('UPDATE deploy_found SET observed=? WHERE device=?',(time.time()-2*86400,self.k))
  with self.assertRaises(ValueError): store.deploy_target_set(self.p,f'{self.k}:new')
 def test_new_stack_name_taken_by_something_else(self):
  store.deploy_found_report(self.k,dict(STACKS,stacks=[dict(name=dt.stack_for(self.p),services=[dict(name='db',project='someone-else')])]))
  with self.assertRaises(ValueError): store.deploy_target_set(self.p,f'{self.k}:new')
 def test_hide_and_forget(self):
  store.deploy_found_report(self.k,STACKS)
  store.deploy_found_forget(self.k,hide=True)
  self.assertTrue(next(x for x in store.deploy_targets_list()['computers'] if x['key']==self.k)['hidden'])
  store.deploy_found_report(self.k,STACKS); self.assertTrue(next(x for x in store.deploy_targets_list()['computers'] if x['key']==self.k)['hidden'])
  store.deploy_found_report(self.k,dict(STACKS,stacks=STACKS['stacks'][:1]))
  self.assertFalse(next(x for x in store.deploy_targets_list()['computers'] if x['key']==self.k)['hidden'])   # something new shows again
  self.assertEqual(store.deploy_found_forget(self.k)['changed'],1)
  self.assertFalse([x for x in store.deploy_targets_list()['computers'] if x['key']==self.k])
 def test_ops_and_roles(self):
  self.assertIs(operations.DEVICE['deploy_found_report'],store.deploy_found_report)
  for op in ('deploy_target_set','deploy_target_unset','deploy_rescan','deploy_found_forget','deploy_targets_list'):
   self.assertIn(op,operations.ADMIN); self.assertNotIn(op,admins.ROLE_OPS.get('auditor',()))
  for op in ('deploy_target_set','deploy_target_unset','deploy_rescan','deploy_found_forget'): self.assertNotIn(op,operations.UNAUDITED)

class DeployTargetBoardTests(unittest.TestCase):
 def setUp(self):
  single(); _clear(); self.addCleanup(_clear); self.t=tag()
  self.k=store.tokens_create(f'Server {self.t}')['id']
  self.p=store.create_project('Board deploy '+self.t)['id']
  store.patch_files(self.p,0,'First',[{'path':'compose.yaml','content':'services: {}'}])
  store.deploy_found_report(self.k,STACKS)
 def test_without_home_or_target_says_what_to_do(self):
  with self.assertRaises(ValueError) as e: store.board_task_add('Build',project_id=self.p,deploy_after=True)
  self.assertIn('Deploy to',str(e.exception))
  with self.assertRaises(ValueError): store.board_task_add('Build',project_id=self.p,deploy_target=f'{self.k}:new')   # only with deploy_after
 def test_pick_in_add_box_waits_for_the_work_and_the_yes(self):
  t=store.board_task_add('Build',project_id=self.p,deploy_after=True,deploy_target=f'{self.k}:join:media')
  self.assertIn({'project':self.p,'device':self.k},store.homes_list(self.p))
  kinds=[(x['kind'],x['status']) for x in _tasks(self.p,self.k)]
  self.assertEqual(kinds,[('deploy_setup','pending'),('sync','held')])
  self.assertEqual([x['kind'] for x in store.tasks_claim(self.k)],['deploy_setup'])   # only the setup goes out: it starts nothing
  store.patch_files(self.p,1,'Work',[{'path':'app.py','content':'pass'}])
  store.board_task_set(t['id'],status='done')
  key=next(r['id'] for r in store.deploys_held() if r['project']==self.p)
  store.deploy_approve(key,2)
  self.assertEqual([(x['kind'],x['revision']) for x in store.tasks_claim(self.k)],[('sync',2)])
 def test_bad_target_adds_nothing(self):
  with self.assertRaises(ValueError): store.board_task_add('Build',project_id=self.p,deploy_after=True,deploy_target=f'{self.k}:join:nope')
  with store.connect() as c: self.assertFalse(c.execute("SELECT 1 FROM board_tasks WHERE project=?",(self.p,)).fetchone())
  self.assertEqual(store.homes_list(self.p),[])


def _client_module():
 client=str(Path(__file__).resolve().parents[1]/'client')
 if client not in sys.path: sys.path.insert(0,client)
 return importlib.import_module('aihubclient.docker_deploy')   # as part of its package: it uses compose_source.py since aihub-1.105.0

class DockerDeployClientTests(unittest.TestCase):
 def setUp(self):
  self.m=_client_module(); self.root=Path(tempfile.mkdtemp()).resolve(); self.addCleanup(lambda: __import__('shutil').rmtree(self.root,ignore_errors=True))
 def cfg(self,**svc):
  return {'services':{'web':dict({'image':'x'},**svc)},'volumes':{}}
 def test_safe_config_passes(self):
  ok=self.cfg(build={'context':str(self.root/'app'),'dockerfile':'Dockerfile'},volumes=[{'type':'volume','source':'data','target':'/data'},
   {'type':'bind','source':str(self.root/'conf'),'target':'/c'}],ports=[{'host_ip':'127.0.0.1','target':8000,'published':'8790'}],cap_drop=['ALL'])
  self.assertEqual(self.m.problems(ok,self.root),[])
 def test_escapes_refused(self):
  bad={'privileged':dict(privileged=True),'host net':dict(network_mode='host'),'other ns':dict(network_mode='container:abc'),'pid':dict(pid='host'),
   'ipc':dict(ipc='host'),'userns':dict(userns_mode='host'),'caps':dict(cap_add=['SYS_ADMIN']),'devices':dict(devices=[{'source':'/dev/sda'}]),
   'unconfined':dict(security_opt=['seccomp:unconfined']),'bind out':dict(volumes=[{'type':'bind','source':'/etc','target':'/e'}]),
   'sock':dict(volumes=[{'type':'bind','source':str(self.root/'docker.sock'),'target':'/var/run/docker.sock'}]),
   'build out':dict(build={'context':'/','dockerfile':'Dockerfile'}),'dotdot':dict(volumes=[{'type':'bind','source':str(self.root/'..'/'x'),'target':'/x'}])}
  for name,svc in bad.items():
   with self.subTest(name=name): self.assertTrue(self.m.problems(self.cfg(**svc),self.root))
  vol={'services':{'web':{'image':'x'}},'volumes':{'b':{'driver_opts':{'type':'none','o':'bind','device':'/home'}}}}
  self.assertTrue(self.m.problems(vol,self.root))
  sec={'services':{'web':{'image':'x'}},'secrets':{'s':{'file':'/etc/hostname'}}}
  self.assertTrue(self.m.problems(sec,self.root))
 def test_env_files_outside_refused(self):
  raw={'services':{'web':{'env_file':[{'path':'/home/u/.env'}]}}}
  self.assertTrue(self.m.problems_raw(raw,self.root))
  self.assertFalse(self.m.problems_raw({'services':{'web':{'env_file':[{'path':str(self.root/'deploy'/'app.env')}]}}},self.root))
 def test_join_clash(self):
  running=[('web','other-project'),('db','')]
  self.assertEqual(self.m.clashes(['web','cache'],running,'mine'),['web'])
  self.assertEqual(self.m.clashes(['web'],[('web','mine')],'mine'),[])
 def test_compose_file_and_stack_name(self):
  self.assertIsNone(self.m.compose_file(self.root))
  (self.root/'deploy').mkdir(); (self.root/'deploy'/'compose.yaml').write_text('services: {}'); (self.root/'compose.yaml').write_text('services: {}')
  self.assertEqual(self.m.compose_file(self.root),self.root/'deploy'/'compose.yaml')
  self.assertEqual(self.m.stack_name('Jobsite-3C2B21'),'jobsite-3c2b21')
 def test_off_unless_allowed(self):
  hub=mock.Mock(); hub.agent_config.return_value={'projects':{}}
  st,out=self.m.setup_task(hub,dict(project='p',name='new'),{'projects':{}})
  self.assertEqual(st,'skipped'); self.assertIn('deploys docker on',out)
  with mock.patch.object(self.m.shutil,'which',return_value=None):
   self.assertEqual(self.m.look({'deploys':{'docker':True}}),dict(docker=False,allowed=True,stacks=[]))
 def test_look_lists_only_when_allowed(self):
  def run(args,**k):
   if args[:2]==['compose','ls']: return mock.Mock(returncode=0,stdout=json.dumps([{'Name':'media','Status':'running(2)'},{'Name':'Bad Name'}]))
   return mock.Mock(returncode=0,stdout='jellyfin\t\nswag\t\nswag\t\n')
  with mock.patch.object(self.m.shutil,'which',return_value='/usr/bin/docker'), mock.patch.object(self.m,'_docker',side_effect=run):
   self.assertEqual(self.m.look({}),dict(docker=True,allowed=False,stacks=[]))
   got=self.m.look({'deploys':{'docker':True}})
  self.assertEqual(got['stacks'],[dict(name='media',status='running(2)',services=[dict(name='jellyfin',project=''),dict(name='swag',project='')])])
