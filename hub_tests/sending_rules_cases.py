"""Access settings that limit who may send work and publish (hubstore/policy.py, hubstore/inbox.py): skill publishing, apps sending
work, deploys that wait for approval and inbox rules. Every default keeps today's behaviour. Store and RPC."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hub_tests.policy_cases import _PolicyCase, _app, _bind, _fp

class SendingRulesTests(_PolicyCase):
 def test_skill_publishing_rules(self):
  _,ha=self.key(); _,hb=self.key(); name='pol-skill-'+tag()
  files=lambda v: {'SKILL.md':f'---\nname: {name}\ndescription: Test skill {v}\n---\nBody {v}'}
  self.setting(skill_publish='portal')
  r=self.rpc(ha,'skill_publish',name=name,files=files(1)); self.assertEqual(r.status_code,403); self.assertIn('portal',r.json()['error'])
  self.setting(skill_publish='first')
  self.assertEqual(self.ok(self.rpc(ha,'skill_publish',name=name,files=files(1)))['version'],1)
  self.assertEqual(self.rpc(hb,'skill_publish',name=name,files=files(2)).status_code,403)
  self.assertEqual(self.ok(self.rpc(ha,'skill_publish',name=name,files=files(2)))['version'],2)
  self.assertEqual(store.skill_publish(name,files(3),'portal','web')['version'],3)

 def test_apps_may_be_stopped_from_sending_work(self):
  app=_app('Send'+tag()); a,_=self.key()
  store.authorize(app,'prompt_handoff_create',{})   # allowed by default
  self.setting(connector_sending='block')
  for op in ('prompt_handoff_create','handoff_create'):
   with self.assertRaises(store.Forbidden): store.authorize(app,op,{})
  store.authorize(a,'prompt_handoff_create',{})   # computers are not affected

 def test_deploys_wait_for_approval(self):
  _,ha=self.key(); b,_=self.key(); granted,hg=self.key(); p=store.create_project('deploy '+tag())['id']
  store.home_set(p,b); store.access_grant(p,granted); save(p,{'a':'0'})
  self.setting(deploys='granted')
  self.ok(self.rpc(ha,'checkpoint',project_id=p,base_revision=1,summary='unreviewed',files={'a':enc('1')}))
  self.assertEqual([(t['status'],t['revision']) for t in store.tasks_list(p)],[('held',2)])   # the pending sync folded into the held one
  self.assertEqual(store.tasks_claim(b),[]); self.assertIn('deploys-held',[x['id'] for x in store.alerts()])
  self.ok(self.rpc(hg,'checkpoint',project_id=p,base_revision=2,summary='on top',files={'a':enc('2')}))
  [h]=[d for d in self.ok(self.rpc(self.web,'deploys_held')) if d['project']==p]; self.assertEqual((h['revision'],h['summary']),(3,'on top'))   # still held: it builds on the held save
  self.assertIn('Conflict',self.rpc(self.web,'deploy_approve',id=h['id'],revision=2).json()['error'])
  self.assertEqual(self.ok(self.rpc(self.web,'deploy_approve',id=h['id'],revision=3)),{'approved':True,'id':h['id'],'revision':3})   # names the deploy it let go
  self.assertEqual([t['revision'] for t in store.tasks_claim(b)],[3])
  self.ok(self.rpc(hg,'checkpoint',project_id=p,base_revision=3,summary='granted',files={'a':enc('3')}))
  self.assertEqual(store.tasks_list(p)[0]['status'],'pending')   # keys granted to the project deploy at once
  self.ok(self.rpc(self.web,'deploy_rule_set',project_id=p,mode='approve'))
  self.ok(self.rpc(hg,'checkpoint',project_id=p,base_revision=4,summary='now approve',files={'a':enc('4')}))
  [h]=[d for d in store.deploys_held() if d['project']==p]; self.assertEqual(self.ok(self.rpc(self.web,'deploy_reject',id=h['id'])),{'declined':True,'id':h['id']})
  self.assertEqual(store.tasks_list(p)[0]['result'],'Declined in the portal')
  self.assertEqual(self.ok(self.rpc(self.web,'task_create',project_id=p,target=b))['status'],'pending')   # the portal is never held
  self.assertEqual(self.ok(self.rpc(ha,'task_create',project_id=p,target=b,kind='run',name='build'))['status'],'held')
  self.assertEqual(self.ok(self.rpc(self.web,'deploy_rule_set',project_id=p,mode=''))['mode'],'granted')

 def test_inbox_rules_limit_who_sends_work(self):
  pc=_fp(); a,ha=self.key(); b,_=self.key(); sibling,_=self.key(); other,_=self.key(); p=store.create_project('inbox '+tag())['id']; save(p,{'a':'1'})
  _bind(b,pc); _bind(sibling,pc); label=self.row(other)['label']
  store.handoff_create(a,p,b)   # no rule: anyone may send
  self.ok(self.rpc(self.web,'inbox_set',id='pc-'+pc[:12],mode='own'))
  r=self.rpc(ha,'handoff_create',project_id=p,to=b); self.assertEqual(r.status_code,403); self.assertIn('does not take work',r.json()['error'])
  with self.assertRaises(store.Forbidden): store.prompt_handoff_create(a,'hello','pc-'+pc[:12])
  with self.assertRaises(store.Forbidden): store.task_create(p,b,created_by=a)
  store.handoff_create(sibling,p,b); store.handoff_create('web',p,b)   # its own computer and the portal may send
  h=store.prompt_handoff_create(a,'anyone there?')['id']   # sent to anyone: the computer that limits its inbox does not see it
  self.assertNotIn(h,[w['id'] for w in store.prompt_handoffs_poll(b)['waiting']]); self.assertIn(h,[w['id'] for w in store.prompt_handoffs_poll(other)['waiting']])
  with self.assertRaises(ValueError): store.prompt_handoff_claim(b,h)
  store.prompt_handoff_withdraw(a,h)   # other tests share the database and count what waits for anyone
  self.ok(self.rpc(self.web,'inbox_set',id='pc-'+pc[:12],mode='listed',allowed=[label]))
  store.prompt_handoff_create(other,'from a listed key',b)
  with self.assertRaises(store.Forbidden): store.prompt_handoff_create(a,'still not listed',b)
  self.assertEqual(self.ok(self.rpc(self.web,'inbox_list')),[{'id':'pc-'+pc[:12],'mode':'listed','allowed':[label]}])
  self.ok(self.rpc(self.web,'inbox_set',id='pc-'+pc[:12],mode='anyone')); self.assertEqual(store.inbox_list(),[])
  store.prompt_handoff_create(a,'open again',b)
