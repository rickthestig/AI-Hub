"""Teamwork subtask 4 (docs/design-teamwork.md): more than one person on a hub. The hub mode and the settings each mode shows; people, their
roles and their keys; project members and the role a person really gets; the access check (each role allows and refuses the right operations,
disabled people, key limits on top); switching back to one person; attribution; work sent only between one person's own keys; deploys held
for the owner; the multi-user settings (require a lock, who breaks locks, sessions, who reads the scratchpad); device sign-in, RPC and MCP."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import access
from hubstore.policy import Forbidden
from hubstore.save_hooks import Refused
from hubweb import operations
__all__=['UsersSingleTests','UsersTests','UsersRulesTests','UsersServerTests','UsersMcpTests']

MULTI_KEYS=('require_lock','lock_break_by','require_session','scratch_read','people_deploys','approvals_by')
def single():
 """Back to a one-person hub with the default settings, whatever a test left behind (every test shares one database)."""
 store.hub_mode_set('multi'); store.teamwork_settings_set({k:None for k in MULTI_KEYS})   # kept across a switch, so cleared in multi mode
 store.hub_mode_set('single',confirm=True)
 store.teamwork_settings_set({k:None for k in ('locks','merge_saves','scratchpad','lock_minutes','lock_max','release_on_stop')})
def rev(p): return store.get_project(p,history=False)['revision']
def audits():
 with store.connect() as c: return c.execute('SELECT COUNT(*) FROM audit').fetchone()[0]   # audit_list shows only the newest 100

class UsersSingleTests(unittest.TestCase):
 """A one-person hub: as before. No multi-user settings, people's keys do not work, members do nothing."""
 def tearDown(self): single()
 def test_a_one_person_hub_shows_the_short_list(self):
  t=store.teamwork_settings()
  self.assertEqual((t['mode'],t['modes']),('single',['single','multi']))
  self.assertFalse(set(MULTI_KEYS)&set(t['choices'])); self.assertFalse(set(MULTI_KEYS)&set(t['settings']))
  with self.assertRaisesRegex(ValueError,'multi-user setting: switch the hub to multi-user first'): store.teamwork_settings_set({'require_lock':'on'})
  with self.assertRaisesRegex(ValueError,'mode'): store.teamwork_settings_set({'mode':'multi'})   # the mode has its own switch
  self.assertEqual(store.people_list()['mode'],'single')
 def test_another_persons_key_does_not_work_on_a_one_person_hub(self):
  sam=store.person_add('Single Sam '+tag()); k=store.tokens_create('Sam single key '+tag(),sam['id'])
  self.assertEqual(store.token_auth(k['token'])[1:],(403,f"This key is {sam['name']}'s, and this hub is now a one-person hub: only the owner's keys work (Settings, Teamwork, Hub mode)"))
  own=store.tokens_create('Owner single key '+tag())
  self.assertEqual(store.token_auth(own['token'])[0],own['id'])
  p=store.create_project('Single '+tag())['id']
  store.project_member_set(p,sam['id'],'member')   # kept for when the hub has more than one person; does nothing now
  access.authorize(own['id'],'checkpoint',{'project_id':p})   # the owner's keys are limited only by their own settings
  self.assertEqual([x['id'] for x in access.scoped(own['id'],'list_projects',store.list_projects()) if x['id']==p],[p])
  self.assertEqual(store.project_members(p)['mode'],'single')
 def test_the_mode_switch(self):
  self.assertEqual(store.hub_mode_set('single'),{'mode':'single','changed':False,'turned_off':[]})
  with self.assertRaisesRegex(ValueError,'single or multi'): store.hub_mode_set('team')
  before=audits()
  self.assertEqual(store.hub_mode_set('multi'),{'mode':'multi','changed':True,'turned_off':[]})
  self.assertEqual(store.audit_list()[0]['operation'],'hub_mode_set'); self.assertEqual(store.audit_list()[0]['target'],'multi-user'); self.assertEqual(audits(),before+1)
  t=store.teamwork_settings()
  self.assertEqual(t['mode'],'multi'); self.assertEqual(t['settings']['locks'],'enforce')   # locks default to Enforce
  self.assertEqual({k:t['settings'][k] for k in MULTI_KEYS},dict(require_lock='off',lock_break_by='owner',require_session='on',scratch_read='members',people_deploys='approve',approvals_by='owner'))
  self.assertLessEqual(set(MULTI_KEYS),set(t['choices'])); self.assertEqual(t['multi_only'],list(MULTI_KEYS))
  store.teamwork_settings_set({'require_lock':'on'})
  with self.assertRaisesRegex(ValueError,'require_lock'): store.teamwork_settings_set({'require_lock':'sometimes'})
  self.assertTrue(store.hub_mode_set('single',confirm=True)['changed'])   # other tests' people may still hold keys: confirm
  self.assertNotIn('require_lock',store.teamwork_settings()['settings'])
  self.assertEqual(store.teamwork_settings()['settings']['locks'],'warn')

class UsersBase(unittest.TestCase):
 def setUp(self):
  t=tag(); self.t=t
  store.hub_mode_set('multi')
  self.p=store.create_project('Team '+t)['id']; self.q=store.create_project('Not theirs '+t)['id']
  save(self.p,{'a.txt':'one\ntwo\n','b.txt':'b\n'}); save(self.q,{'q.txt':'q\n'})
  self.sam=store.person_add('Sam '+t,'member'); self.vic=store.person_add('Vic '+t,'viewer'); self.mia=store.person_add('Mia '+t,'maintainer')
  self.keys={}
  for who in ('sam','vic','mia'):
   k=store.tokens_create(who+' laptop '+t,getattr(self,who)['id']); self.keys[who]=k; setattr(self,who[0],k['id'])
  self.own=store.tokens_create('Owner laptop '+t)
  self.o=self.own['id']
  for who,role in (('sam','member'),('vic','member'),('mia','maintainer')): store.project_member_set(self.p,getattr(self,who)['id'],role)
 def tearDown(self): single()
 def ok(self,key,op,**args): access.authorize(key,op,args)
 def no(self,key,op,why,**args):
  with self.assertRaisesRegex(Forbidden,why): access.authorize(key,op,args)

class UsersTests(UsersBase):
 def test_people_and_their_keys(self):
  got={u['id']:u for u in store.people_list()['people']}
  self.assertEqual(store.people_list()['roles'],['maintainer','member','viewer'])
  s=got[self.sam['id']]
  self.assertEqual((s['role'],s['disabled'],[k['id'] for k in s['keys']]),('member',False,[self.s]))
  self.assertEqual([(m['project'],m['role'],m['effective']) for m in got[self.vic['id']]['projects']],[(self.p,'member','viewer')])   # the lower of the two
  with self.assertRaisesRegex(ValueError,'already on this hub'): store.person_add(self.sam['name'].upper())
  with self.assertRaisesRegex(ValueError,'role'): store.person_add('Nobody '+self.t,'owner')
  with self.assertRaisesRegex(ValueError,'name'): store.person_add('   ')
  row={t['id']:t for t in store.tokens_list()}
  self.assertEqual((row[self.s]['user'],row[self.s]['person']),(self.sam['id'],self.sam['name'])); self.assertNotIn('person',row[self.o])
  with self.assertRaisesRegex(ValueError,'person'): store.tokens_create('Ghost key '+self.t,'u_none')
  store.person_set(self.sam['id'],disabled=True)
  with self.assertRaisesRegex(ValueError,'disabled'): store.tokens_create('Disabled key '+self.t,self.sam['id'])
  store.person_set(self.sam['id'],disabled=False,name='Samuel '+self.t,note='  works   on  docs ')
  s=[u for u in store.people_list()['people'] if u['id']==self.sam['id']][0]
  self.assertEqual((s['name'],s['note'],s['disabled']),('Samuel '+self.t,'works on docs',False))
  store.tokens_revoke(self.s)
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM token_users WHERE token=?',(self.s,)).fetchone())   # a revoked key is nobody's
 def test_each_role_allows_and_refuses(self):
  p,q=self.p,self.q
  for key in (self.s,self.v,self.m): self.ok(key,'read_file',project_id=p,path='a.txt'); self.ok(key,'get_project',project_id=p)
  self.ok(self.s,'checkpoint',project_id=p); self.ok(self.s,'lock_files',project_id=p); self.ok(self.s,'scratchpad_post',project_id=p)
  self.no(self.v,'checkpoint','is a viewer in that project',project_id=p); self.no(self.v,'lock_files','viewer',project_id=p)
  self.ok(self.v,'scratchpad_read',project_id=p); self.ok(self.v,'project_members',project_id=p)
  for key in (self.s,self.v,self.m): self.no(key,'read_file','is not a member of that project',project_id=q,path='q.txt')
  self.no(self.s,'project_member_set','member in that project',project_id=p); self.ok(self.m,'project_member_set',project_id=p)
  self.no(self.s,'lock_break','member',project_id=p)
  self.no(self.s,'create_project','is a member on this hub: only the owner and maintainers create projects',name='x')
  # hub 1.52.0: by default a member proposes skills and hub-wide memories for review (hub_tests/content_review_cases.py); a viewer never does
  self.ok(self.s,'skill_publish',name='x'); self.ok(self.s,'memory_save',project_id='',hub_wide=True)
  self.no(self.v,'skill_publish','only the owner and maintainers',name='x'); self.no(self.v,'memory_save','hub-wide memories',project_id='',hub_wide=True)
  store.approval_rule_set('skills','off'); store.approval_rule_set('memories','off')
  try:
   self.no(self.s,'skill_publish','only the owner and maintainers',name='x')
   self.no(self.s,'memory_save','hub-wide memories',project_id='',hub_wide=True)
  finally:
   with store.connect() as c: c.execute("DELETE FROM meta WHERE key='content_review'")
  self.ok(self.m,'create_project',name='x'); self.ok(self.m,'memory_save',project_id='',hub_wide=True)
  self.ok(self.s,'memory_save',project_id=p)
  self.ok(self.o,'checkpoint',project_id=q)   # the owner's keys are not people's keys: unchanged
  # what a person's key lists: their projects, their own computers and keys, no hub alerts
  self.assertEqual({x['id'] for x in access.scoped(self.s,'list_projects',store.list_projects())}&{p,q},{p})
  self.assertEqual({x['id'] for x in access.scoped(self.o,'list_projects',store.list_projects())}&{p,q},{p,q})
  self.assertEqual({d['id'] for d in access.scoped(self.s,'devices_list',store.devices_list())},{self.s})
  self.assertEqual(access.scoped(self.s,'alerts_pending',[{'id':1}]),[])
  # a maintainer who creates a project maintains it
  made=access.scoped(self.m,'create_project',store.create_project('Mia made '+self.t))
  self.assertEqual([(x['user'],x['role']) for x in store.project_members(made['id'])['members']],[(self.mia['id'],'maintainer')])
 def test_key_limits_still_apply_on_top(self):
  store.key_policy(self.s,True,False)   # read-only
  self.no(self.s,'checkpoint','read-only',project_id=self.p); self.ok(self.s,'read_file',project_id=self.p,path='a.txt')
  store.key_policy(self.s,False,False)
  store.device_restrict(self.s,True)   # restricted to granted projects, and granted none
  self.no(self.s,'read_file','no access to that project',project_id=self.p,path='a.txt')
 def test_disabled_people(self):
  store.person_set(self.sam['id'],disabled=True)
  self.assertEqual(store.token_auth(self.keys['sam']['token'])[1:],(403,f"{self.sam['name']} is disabled on this hub: the owner can enable them again (Settings, People)"))
  self.no(self.s,'read_file','disabled',project_id=self.p,path='a.txt')
  self.assertEqual({x['id'] for x in access.scoped(self.s,'list_projects',store.list_projects())}&{self.p},set())
  store.person_set(self.sam['id'],disabled=False)
  self.assertEqual(store.token_auth(self.keys['sam']['token'])[0],self.s)
 def test_switching_back_to_one_person_turns_their_keys_off(self):
  r=store.hub_mode_set('single')
  self.assertFalse(r['changed']); self.assertEqual(r['mode'],'multi'); self.assertIn('confirm=true',r['confirm'])
  self.assertLessEqual({self.s,self.v,self.m},{k['id'] for k in r['turned_off']})
  self.assertEqual(store.teamwork_settings()['mode'],'multi')   # nothing changed without confirm
  r=store.hub_mode_set('single',confirm=True)
  self.assertTrue(r['changed']); self.assertLessEqual({self.s,self.v,self.m},{k['id'] for k in r['turned_off']})
  self.assertIn('turned off',store.audit_list()[0]['target'])
  for who in ('sam','vic','mia'): self.assertEqual(store.token_auth(self.keys[who]['token'])[1],403)
  self.assertEqual(store.token_auth(self.own['token'])[0],self.o)
  store.hub_mode_set('multi')   # people, keys and memberships were kept
  self.assertEqual(store.token_auth(self.keys['sam']['token'])[0],self.s)
  self.assertEqual(len(store.project_members(self.p)['members']),3)
 def test_project_members(self):
  m=store.project_members(self.p)
  self.assertEqual(m['mode'],'multi'); self.assertEqual({x['user']:x['effective'] for x in m['members']},{self.sam['id']:'member',self.vic['id']:'viewer',self.mia['id']:'maintainer'})
  self.assertIn(self.sam['id'],{x['id'] for x in m['people']})
  self.assertEqual(store.project_members(self.q)['members'],[])   # a project nobody was added to is the owner's alone
  # a maintainer's key manages members (audit-logged under their name), but not their own membership
  before=audits()
  store.project_member_set(self.p,self.vic['id'],'',auth=self.m)
  self.assertNotIn(self.vic['id'],{x['user'] for x in store.project_members(self.p)['members']})
  self.assertEqual(audits(),before+1); a=store.audit_list()[0]
  self.assertEqual((a['operation'],a['actor']),('project_member_set',f"{self.mia['name']} (mia laptop {self.t})")); self.assertIn('removed',a['target'])
  with self.assertRaisesRegex(Forbidden,'your own membership'): store.project_member_set(self.p,self.mia['id'],'member',auth=self.m)
  with self.assertRaisesRegex(Forbidden,'not a maintainer'): store.project_member_set(self.p,self.vic['id'],'member',auth=self.s)
  with self.assertRaisesRegex(Forbidden,'managed in the portal'): store.project_member_set(self.p,self.vic['id'],'member',auth=self.o)
  with self.assertRaisesRegex(ValueError,'role'): store.project_member_set(self.p,self.vic['id'],'owner')
 def test_attribution(self):
  label=f"{self.sam['name']} (sam laptop {self.t})"
  self.assertEqual(store.checkpoint(self.p,rev(self.p),'by sam',files={'a.txt':enc('one\nTWO\n')},auth=self.s)['revision'],rev(self.p))
  h=store.get_project(self.p)['history'][0]
  self.assertEqual(h.get('auth') or h.get('metadata',{}).get('auth'),label)
  self.assertEqual(store.file_history(self.p,'a.txt')['versions'][0]['by'],label)
  lk=store.lock_files(self.p,[{'path':'b.txt'}],session='s1',auth=self.s)['locks'][0]
  self.assertEqual((lk['holder']['label'],lk['holder']['user']),(label,self.sam['id']))
  e=store.scratchpad_post(self.p,'note','hello',session='s1',auth=self.s)['entry']
  self.assertEqual(e['author']['label'],label)
  store.agent_status_report(self.s,'claude','working','s1',self.p,'',"Sam's task")
  row=[r for r in store.agent_status_list() if r.get('session')=='s1' and r.get('person')]
  self.assertEqual(row[0]['person'],self.sam['name'])
 def test_work_goes_only_to_a_persons_own_keys(self):
  sam2=store.tokens_create('sam desktop '+self.t,self.sam['id'])['id']
  store.handoff_create(self.s,self.p,sam2,'continue on my desktop')   # their own other key
  with self.assertRaisesRegex(Forbidden,"someone else's"): store.handoff_create(self.s,self.p,self.o,'to the owner')
  with self.assertRaisesRegex(Forbidden,"someone else's"): store.handoff_create(self.s,self.p,self.m,'to Mia')
  with self.assertRaisesRegex(Forbidden,"someone else's"): store.handoff_create(self.o,self.p,self.s,'owner to Sam')
 def test_another_persons_save_waits_before_the_owners_computer_deploys_it(self):
  store.home_set(self.p,self.o)
  store.checkpoint(self.p,rev(self.p),'sam saves',files={'a.txt':enc('x\n')},auth=self.s)
  held=[d for d in store.deploys_held() if d['project']==self.p]
  self.assertEqual(len(held),1); self.assertEqual(held[0]['target'],self.o); self.assertIn(self.sam['name'],held[0]['saved_by'])
  store.deploy_approve(held[0]['id'],held[0]['revision'])
  store.teamwork_settings_set({'people_deploys':'rule'})
  store.checkpoint(self.p,rev(self.p),'sam again',files={'a.txt':enc('y\n')},auth=self.s)
  self.assertEqual([d for d in store.deploys_held() if d['project']==self.p],[])   # the computer's own rule (at once by default)
  store.teamwork_settings_set({'people_deploys':None})
  store.home_set(self.p,self.s)   # Sam's own computer is not held for Sam's saves
  store.checkpoint(self.p,rev(self.p),'sam third',files={'a.txt':enc('z\n')},auth=self.s)
  self.assertEqual({d['target'] for d in store.deploys_held() if d['project']==self.p},{self.o})

class UsersRulesTests(UsersBase):
 def test_require_a_lock_to_save(self):
  store.teamwork_settings_set({'require_lock':'on'})
  with self.assertRaises(Refused) as r: store.checkpoint(self.p,rev(self.p),'no lock',files={'a.txt':enc('x\n')},session='s1',auth=self.s)
  self.assertIn('requires a lock to save',str(r.exception)); self.assertEqual(r.exception.details['missing'],['a.txt'])
  store.lock_files(self.p,[{'path':'a.txt'}],session='s1',auth=self.s)
  store.checkpoint(self.p,rev(self.p),'with a lock',files={'a.txt':enc('x\n')},session='s1',auth=self.s)
  with self.assertRaises(Refused): store.checkpoint(self.p,rev(self.p),'other session',files={'a.txt':enc('y\n')},session='s2',auth=self.s)
  store.checkpoint(self.p,rev(self.p),'portal',files={'b.txt':enc('portal\n')},auth='web')   # the portal is never refused
 def test_who_may_break_locks(self):
  lk=store.lock_files(self.p,[{'path':'a.txt'}],session='s1',auth=self.s)['locks'][0]
  with self.assertRaisesRegex(Forbidden,'only the owner breaks locks'): store.lock_break(self.p,lk['id'],auth=self.m)
  with self.assertRaisesRegex(Forbidden,'in the portal'): store.lock_break(self.p,lk['id'],auth=self.o)
  store.teamwork_settings_set({'lock_break_by':'maintainers'})
  with self.assertRaisesRegex(Forbidden,'not a maintainer'): store.lock_break(self.p,lk['id'],auth=self.v)
  before=audits()
  got=store.lock_break(self.p,lk['id'],reason='stuck',auth=self.m)
  self.assertEqual(got['state'],'broken'); self.assertEqual(got['ended_by'],f"{self.mia['name']} (mia laptop {self.t})")
  self.assertEqual(audits(),before+1)
  told=store.locks_list(self.p,session='s1',auth=self.s)
  self.assertIn(f"broken by {self.mia['name']}",told['notices'][0])
 def test_sessions_tell_a_persons_agents_apart(self):
  store.lock_files(self.p,[{'path':'a.txt'}],session='s1',auth=self.s)   # locks Enforce on a multi-user hub
  with self.assertRaises(Refused): store.checkpoint(self.p,rev(self.p),'no session',files={'a.txt':enc('x\n')},auth=self.s)
  store.teamwork_settings_set({'require_session':'off'})
  r=store.checkpoint(self.p,rev(self.p),'no session, allowed',files={'a.txt':enc('x\n')},auth=self.s)
  self.assertIn('treated as the same holder',' '.join(r.get('warnings',[])))
  # the owner's keys keep the old rule whatever the setting
  store.teamwork_settings_set({'require_session':None})
  store.lock_files(self.p,[{'path':'b.txt'}],session='o1',auth=self.o)
  store.checkpoint(self.p,rev(self.p),'owner no session',files={'b.txt':enc('o\n')},auth=self.o)
 def test_who_reads_the_scratchpad(self):
  store.scratchpad_post(self.p,'note','for members',auth=self.s)
  self.ok(self.v,'scratchpad_read',project_id=self.p)
  store.teamwork_settings_set({'scratch_read':'editors'})
  self.no(self.v,'scratchpad_read','only members who can change a project',project_id=self.p)
  self.no(self.v,'check_interference','only members who can change a project',project_id=self.p)
  self.ok(self.s,'scratchpad_read',project_id=self.p)

class UsersServerTests(UsersBase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  from hubweb import login_creds as lc
  import server
  cls.server=server; cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def h(self,who): return {'Authorization':'Bearer '+self.keys[who]['token']}
 def test_operations_and_rpc(self):
  self.assertGreaterEqual(tuple(map(int,self.server.VERSION.split('.'))),(1,32,0))
  for op in ('people_list','person_add','person_set','hub_mode_set','project_member_set'): self.assertIn(op,operations.ADMIN)
  for op in ('project_members','project_member_set','lock_break'): self.assertIn(op,operations.OPS)
  self.assertIn('people_list',operations.UNAUDITED); self.assertIn('hub_mode_set',operations.UNAUDITED); self.assertNotIn('person_add',operations.UNAUDITED)
  for who,op,args in (('sam','people_list',{}),('mia','hub_mode_set',{'mode':'single'}),('mia','person_add',{'name':'x'})):
   self.assertNotEqual(self.rpc(self.h(who),op,**args).status_code,200)   # people and the mode are the owner's, in the portal
  self.assertEqual(store.teamwork_settings()['mode'],'multi')
  got=self.rpc(self.web,'person_add',name='Rpc person '+self.t,role='viewer'); self.assertEqual(got.status_code,200,got.text)
  self.assertEqual(store.audit_list()[0]['operation'],'person_add')
  self.assertEqual(self.rpc(self.h('sam'),'list_projects').status_code,200)
  self.assertEqual({x['id'] for x in self.rpc(self.h('sam'),'list_projects').json()}&{self.p,self.q},{self.p})
  self.assertEqual(self.rpc(self.h('sam'),'read_file',project_id=self.q,path='q.txt').status_code,403)
  self.assertEqual(self.rpc(self.h('vic'),'project_members',project_id=self.p).status_code,200)
  ms=self.rpc(self.h('mia'),'project_member_set',project_id=self.p,user=self.vic['id'],role='',auth='web')   # the hub names the caller, whatever it sent
  self.assertEqual(ms.status_code,200,ms.text); self.assertEqual(store.audit_list()[0]['actor'],f"{self.mia['name']} (mia laptop {self.t})")
  self.assertEqual(self.rpc(self.h('sam'),'project_member_set',project_id=self.p,user=self.vic['id'],role='member').status_code,403)
  store.person_set(self.sam['id'],disabled=True)
  self.assertEqual(self.rpc(self.h('sam'),'list_projects').status_code,403)
 def test_device_sign_in_and_key_zip_ask_whose_key(self):
  start=self.http.post('/oauth/device/code',json={'info':{'hostname':'sam-'+self.t,'platform':'Linux','client':'aihub-1.18'},'fingerprint':'ef'*32},headers={'X-Real-IP':'10.9.'+self.t[:2]}).json()
  ok=self.rpc(self.web,'device_code_approve',user_code=start['user_code'],user=self.sam['id']); self.assertEqual(ok.status_code,200,ok.text)
  with store.connect() as c: c.execute('UPDATE device_requests SET last_poll=NULL')
  key=self.http.post('/oauth/device/token',json={'device_code':start['device_code'],'fingerprint':'ef'*32}).json()
  self.assertEqual([t['person'] for t in store.tokens_list() if t['id']==key['device_id']],[self.sam['name']])
  bad=self.http.post('/oauth/device/code',json={'info':{'hostname':'x-'+self.t,'platform':'Linux','client':'aihub-1.18'},'fingerprint':'fe'*32},headers={'X-Real-IP':'10.8.'+self.t[:2]}).json()
  self.assertEqual(self.rpc(self.web,'device_code_approve',user_code=bad['user_code'],user='u_none').status_code,400)
  z=self.rpc(self.web,'create_device_bundle',label='Sam zip '+self.t,user=self.sam['id']); self.assertEqual(z.status_code,200,z.text)
  self.assertEqual([t['person'] for t in store.tokens_list() if t['label']=='Sam zip '+self.t],[self.sam['name']])
 def test_portal_pieces(self):
  root=Path(__file__).resolve().parents[1]
  files=(root/'static/js/files.js').read_text(); people=(root/'static/js/people.js').read_text(); page=(root/'static/js/settings-page.js').read_text()
  self.assertIn("new URL('people.js',document.currentScript.src)",files); self.assertIn("typeof peopleMembersRender==='function'",files)
  self.assertIn("user:($('device-person')||{}).value||''",files)
  for part in ("api('people_list')","api('person_add'","api('person_set'","api('project_members'","api('project_member_set'","api('tokens_revoke'"): self.assertIn(part,people)
  for part in ("'settings-teamwork-hubmode'","api('hub_mode_set'","'settings-teamwork-multi'","TEAMWORK_MULTI","settingsTabs.show('people'"): self.assertIn(part,page)
  for key in MULTI_KEYS[:-2]: self.assertIn("['"+key+"'",page)
  approvals=(root/'static/js/approvals.js').read_text()
  self.assertIn("kind:'people_deploys'",approvals)   # 1.43.0: people_deploys is set in Settings, Approvals
  self.assertIn("kind:'approvals_by'",approvals)   # 1.44.0: and who decides what waits
  self.assertIn("peoplePicker('signin-person')",(root/'static/js/signin.js').read_text())
  self.assertIn('t.person',(root/'static/js/connections.js').read_text())
  for page_html in ('static/index.html',): self.assertIn('data-i="user"',(root/page_html).read_text())
  import re
  names=re.findall(r'^(?:async\s+)?(?:const|let|var|class|function\*?)\s+([A-Za-z_$][\w$]*)',people,re.M)
  self.assertTrue(names and all(n.startswith('people') for n in names),names)   # loaded beside every other script: its names are its own

class UsersMcpTests:
 """MCP: the member and lock-break tools for people's keys. Copied onto EndToEnd by test_hub.py."""
 def test_people_tools_over_mcp(self):
  t=tag(); store.hub_mode_set('multi')
  try:
   mia=store.person_add('Mcp Mia '+t,'maintainer'); vic=store.person_add('Mcp Vic '+t,'viewer')
   k=store.tokens_create('Connector: Mia '+t,mia['id']); h=self.mcp_headers(k['token'])
   tools={x['name']:x for x in self.mcp(h,'tools/list').json()['result']['tools']}
   self.assertLessEqual({'project_members','project_member_set','lock_break'},set(tools))
   for tool in ('project_members','project_member_set','lock_break'): self.assertNotIn('auth',tools[tool]['inputSchema']['properties'])
   p=store.create_project('MCP team '+t)['id']; save(p,{'a.txt':'a\n'})
   denied=self.call(h,'project_members',project_id=p); self.assertTrue(denied.get('isError'),denied)   # not a member yet
   store.project_member_set(p,mia['id'],'maintainer')
   got=json.loads(self.call(h,'project_member_set',project_id=p,user=vic['id'],role='viewer')['content'][0]['text'])
   self.assertEqual({m['user']:m['role'] for m in got['members']},{mia['id']:'maintainer',vic['id']:'viewer'})
   lk=store.lock_files(p,[{'path':'a.txt'}],session='x1',auth=store.tokens_create('Owner MCP '+t)['id'])['locks'][0]
   refused=self.call(h,'lock_break',project_id=p,lock_id=lk['id']); self.assertTrue(refused.get('isError')); self.assertIn('only the owner breaks locks',refused['content'][0]['text'])
   store.teamwork_settings_set({'lock_break_by':'maintainers'})
   broke=json.loads(self.call(h,'lock_break',project_id=p,lock_id=lk['id'],reason='done')['content'][0]['text'])
   self.assertEqual(broke['state'],'broken')
  finally: single()
