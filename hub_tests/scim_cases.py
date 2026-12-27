"""SCIM 2.0 provisioning (hub 1.46.0; hubstore/scim.py, hubweb/scim_web.py), driven the way Okta and Microsoft Entra ID drive it: a mock client
with a provisioning token creates, finds, changes, turns off, brings back and deletes people, and keeps groups and their members in step. Only on
a multi-user hub, only with a token an owner made; every change is an audit trail entry as "Provisioning: <token name>"."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import unittest, unittest.mock
import store
from hubstore import access, offboard as off, scim
from hubstore.policy import Forbidden
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['ScimSetupTests','ScimUserTests','ScimGroupTests']

class ScimClient:
 """What an identity provider sends: JSON with application/scim+json and its bearer token."""
 def __init__(self,http,token): self.http=http; self.token=token
 def __call__(self,method,path,body=None,**params):
  headers={'Authorization':f'Bearer {self.token}','Accept':'application/scim+json',**({'Content-Type':'application/scim+json'} if body is not None else {})}
  return self.http.request(method,'/scim/v2'+path,json=body,params=params or None,headers={**headers,'X-Real-IP':'10.77.0.9'})

class ScimBase(AdminBase):
 def setUp(self):
  super().setUp()
  self.people_alerts=[]
  for m in (scim,off):
   p=unittest.mock.patch.object(m,'alert_people',lambda title,body: self.people_alerts.append((title,body))); p.start(); self.addCleanup(p.stop)
  self.tok=self.admin('scim_token_create',label='Okta '+self.t)
  self.idp_client=ScimClient(self.http,self.tok['token'])
  self.addCleanup(self._clean_scim)
 def _clean_scim(self):
  with store.connect() as c:
   c.execute('DELETE FROM scim_tokens'); c.execute("DELETE FROM meta WHERE key='scim'")
 def scim(self,method,path,body=None,**params): return self.idp_client(method,path,body,**params)
 def new_user(self,user_name,**extra):
  body={'schemas':[scim.S_USER],'userName':user_name,'name':{'givenName':'Ada','familyName':'Lovelace '+self.t},
        'emails':[{'value':user_name,'type':'work','primary':True}],'active':True,**extra}
  r=self.scim('POST','/Users',body); self.assertEqual(r.status_code,201,r.text); return r.json()
 def entries(self,op): return [e for e in store.audit_trail_list(op=op,limit=50)['entries'] if e['key']==self.tok['id']]

class ScimSetupTests(ScimBase):
 def test_tokens_are_owners_and_shown_once(self):
  self.assertTrue(self.tok['token'].startswith('scim_')); self.assertTrue(self.tok['id'].startswith('st_'))
  s=self.admin('scim_settings')
  self.assertEqual([t['label'] for t in s['tokens']],['Okta '+self.t]); self.assertNotIn('token',s['tokens'][0]); self.assertNotIn(self.tok['token'],str(s))
  self.assertEqual(s['settings'],dict(default_role='member',provider='auto',deactivate='offboard'))
  ppl,_=self.make_admin('ppls-'+self.t,'people')
  for op in ('scim_settings','scim_token_create'): self.assertEqual(self.me(ppl,op).status_code,403,op)   # owners' alone
  with self.assertRaisesRegex(ValueError,'default_role'): store.scim_settings_set(default_role='owner')
  with self.assertRaisesRegex(ValueError,'No such team sign-in provider'): store.scim_settings_set(provider='nope')
 def test_no_token_or_a_revoked_one_is_turned_away(self):
  for headers in ({},{'Authorization':'Bearer scim_wrong'},{'Authorization':'Bearer web-secret'}):
   r=self.http.get('/scim/v2/Users',headers=headers); self.assertEqual(r.status_code,401,headers)
   self.assertEqual(r.headers['content-type'],'application/scim+json'); self.assertEqual(r.json()['status'],'401')
  self.assertTrue([e for e in store.audit_trail_list(op='scim_auth',outcome='refused',limit=10)['entries']])
  self.assertEqual(self.scim('GET','/ServiceProviderConfig').status_code,200)
  self.admin('scim_token_revoke',id=self.tok['id'])
  self.assertEqual(self.scim('GET','/Users').status_code,401)
 def test_a_one_person_hub_refuses_provisioning(self):
  single()
  r=self.scim('GET','/Users'); self.assertEqual(r.status_code,403); self.assertIn('one person',r.json()['detail'])
  with self.assertRaisesRegex(ValueError,'multi-user'): store.scim_token_create('Later')
 def test_discovery(self):
  spc=self.scim('GET','/ServiceProviderConfig').json()
  self.assertTrue(spc['patch']['supported']); self.assertFalse(spc['bulk']['supported']); self.assertTrue(spc['filter']['supported'])
  self.assertEqual({t['id'] for t in self.scim('GET','/ResourceTypes').json()['Resources']},{'User','Group'})
  self.assertEqual(self.scim('GET','/Schemas/'+scim.S_USER).json()['id'],scim.S_USER)
  self.assertEqual(self.scim('GET','/ResourceTypes/Nope').status_code,404)

class ScimUserTests(ScimBase):
 def test_okta_creates_finds_turns_off_and_back_on(self):
  email=f'ada.{self.t}@example.com'
  r=self.scim('GET','/Users',filter=f'userName eq "{email}"',startIndex=1,count=100)
  self.assertEqual((r.json()['totalResults'],r.json()['Resources']),(0,[]))
  u=self.new_user(email,externalId='00u'+self.t)
  self.assertEqual((u['userName'],u['active'],u['externalId'],u['displayName']),(email,True,'00u'+self.t,'Ada Lovelace '+self.t))
  self.assertTrue(u['id'].startswith('u_')); self.assertTrue(u['meta']['location'].endswith('/scim/v2/Users/'+u['id']))
  [person]=[p for p in store.people_list()['people'] if p['id']==u['id']]
  self.assertEqual((person['name'],person['role'],person['provisioned']),('Ada Lovelace '+self.t,'member',True))
  self.assertEqual(self.people_alerts[-1][0],'Person added')
  self.assertEqual(self.entries('scim_user_created')[0]['key_label'],'Provisioning: Okta '+self.t)
  found=self.scim('GET','/Users',filter=f'userName eq "{email.upper()}"').json(); self.assertEqual([x['id'] for x in found['Resources']],[u['id']])
  self.assertEqual(self.scim('GET','/Users/'+u['id']).json()['userName'],email)
  dup=self.scim('POST','/Users',{'schemas':[scim.S_USER],'userName':email}); self.assertEqual((dup.status_code,dup.json().get('scimType')),(409,'uniqueness'))
  # give them a key and a project, then Okta deactivates them (PATCH with no path): offboarded, work kept
  key=store.tokens_create('Ada laptop '+self.t,u['id']); store.project_member_set(self.p,u['id'],'member')
  r=self.scim('PATCH','/Users/'+u['id'],{'schemas':[scim.S_PATCH],'Operations':[{'op':'replace','value':{'active':False}}]})
  self.assertEqual(r.status_code,200,r.text); self.assertFalse(r.json()['active'])
  self.assertIsNone(store.token_auth(key['token'])[0])
  [person]=[p for p in store.people_list()['people'] if p['id']==u['id']]
  self.assertTrue(person['disabled']); self.assertTrue(person['offboarded']); self.assertIn(self.p,[x['project'] for x in person['projects']])
  self.assertTrue(self.entries('scim_user_offboarded')); self.assertEqual(self.people_alerts[-1][0],'Person offboarded')
  # active again: enabled (they need a new key or a new team sign-in)
  r=self.scim('PUT','/Users/'+u['id'],{'schemas':[scim.S_USER],'userName':email,'active':True,'name':{'givenName':'Ada','familyName':'King '+self.t},'emails':[{'value':email,'primary':True}]})
  self.assertEqual(r.status_code,200,r.text); self.assertTrue(r.json()['active'])
  [person]=[p for p in store.people_list()['people'] if p['id']==u['id']]
  self.assertFalse(person['disabled']); self.assertEqual(person['name'],'Ada King '+self.t)
  self.assertTrue(self.entries('scim_user_enabled')); self.assertTrue(self.entries('scim_user_renamed'))
  # DELETE: offboarded and no longer managed; they stay on the hub with their work
  self.assertEqual(self.scim('DELETE','/Users/'+u['id']).status_code,204)
  self.assertEqual(self.scim('GET','/Users/'+u['id']).status_code,404)
  [person]=[p for p in store.people_list()['people'] if p['id']==u['id']]
  self.assertTrue(person['disabled']); self.assertFalse(person['provisioned'])
 def test_entra_style_patches(self):
  email=f'grace.{self.t}@example.com'; u=self.new_user(email)
  ops={'schemas':[scim.S_PATCH],'Operations':[
   {'op':'Replace','path':'name.givenName','value':'Grace'},{'op':'Replace','path':'name.familyName','value':'Hopper '+self.t},
   {'op':'Add','path':'emails[type eq "work"].value','value':f'gh.{self.t}@example.com'},
   {'op':'Add','path':'urn:ietf:params:scim:schemas:extension:enterprise:2.0:User:department','value':'Navy'},
   {'op':'Replace','path':'displayName','value':'Grace Hopper '+self.t},{'op':'Replace','path':'externalId','value':'ext-'+self.t}]}
  r=self.scim('PATCH','/Users/'+u['id'],ops); self.assertEqual(r.status_code,200,r.text)
  res=r.json()
  self.assertEqual((res['displayName'],res['name']['givenName'],res['externalId']),('Grace Hopper '+self.t,'Grace','ext-'+self.t))
  self.assertEqual(res['emails'][0]['value'],f'gh.{self.t}@example.com')
  self.assertEqual([p['name'] for p in store.people_list()['people'] if p['id']==u['id']],['Grace Hopper '+self.t])
  r=self.scim('PATCH','/Users/'+u['id'],{'schemas':[scim.S_PATCH],'Operations':[{'op':'Replace','path':'active','value':'False'}]})
  self.assertEqual(r.status_code,200,r.text); self.assertFalse(r.json()['active'])
  found=self.scim('GET','/Users',filter=f'externalId eq "ext-{self.t}"').json(); self.assertEqual(found['totalResults'],1)
  bad=self.scim('GET','/Users',filter='userName co "x"'); self.assertEqual((bad.status_code,bad.json()['scimType']),(400,'invalidFilter'))
  bad=self.scim('PATCH','/Users/'+u['id'],{'Operations':[{'op':'remove','path':'userName'}]}); self.assertEqual(bad.status_code,400)
  self.assertTrue([e for e in store.audit_trail_list(op='scim_user_patch',limit=10)['entries'] if e['outcome']=='failed' and e['key']==self.tok['id']])
 def test_disable_setting_keeps_keys_and_a_hand_disabled_person_stays_off(self):
  store.scim_settings_set(deactivate='disable')
  u=self.new_user(f'lin.{self.t}@example.com'); key=store.tokens_create('Lin laptop '+self.t,u['id'])
  self.scim('PATCH','/Users/'+u['id'],{'Operations':[{'op':'replace','path':'active','value':False}]})
  self.assertIn(key['id'],{t['id'] for t in store.tokens_list()}); self.assertIsNone(store.token_auth(key['token'])[0])
  self.scim('PATCH','/Users/'+u['id'],{'Operations':[{'op':'replace','path':'active','value':True}]})
  self.assertEqual(store.token_auth(key['token'])[0],key['id'])
  store.person_set(u['id'],disabled=True)   # the owner turned them off by hand: the provider saying active again does not undo it
  self.scim('PATCH','/Users/'+u['id'],{'Operations':[{'op':'replace','path':'displayName','value':'Lin '+self.t}]})
  self.assertTrue([p['disabled'] for p in store.people_list()['people'] if p['id']==u['id']][0])
 def test_an_invite_and_linking_someone_who_signed_in_already(self):
  store.scim_settings_set(provider=self.prov['id'],default_role='viewer')
  u=self.new_user(f'nia.{self.t}@example.com')
  with store.connect() as c: inv=c.execute('SELECT email,user FROM sso_invites WHERE provider=? AND user=?',(self.prov['id'],u['id'])).fetchone()
  self.assertEqual(tuple(inv),(f'nia.{self.t}@example.com',u['id']))
  self.assertEqual([p['role'] for p in store.people_list()['people'] if p['id']==u['id']],['viewer'])
  self.session('kai-'+self.t,email=f'kai.{self.t}@example.com'); kai=self.person('kai-'+self.t)
  linked=self.new_user(f'KAI.{self.t}@example.com'); self.assertEqual(linked['id'],kai)
  self.assertTrue(self.entries('scim_user_linked'))
  r=self.login('nia-x-'+self.t,email=f'nia.{self.t}@example.com',verified=None,xms_edov=False); self.assertNotEqual(self.person('nia-x-'+self.t),u['id'])
  self.session('nia-'+self.t,email=f'nia.{self.t}@example.com',verified=None,xms_edov=True)   # Entra: no email_verified, its xms_edov claim instead
  self.assertEqual(self.person('nia-'+self.t),u['id'])
 def test_the_last_owner_is_never_turned_off(self):
  p=unittest.mock.patch.object(off,'_hub_account_can',lambda c: False); p.start(); self.addCleanup(p.stop)   # other tests may have set up its sign-in
  own,own_u=self.make_admin('owns-'+self.t,'owner',groups=('hub-members',))
  with store.connect() as c:
   c.execute("INSERT INTO scim_users(user,user_name,external_id,data,active,created,updated) VALUES(?,?,'','{}',1,0,0)",(own_u,f'own.{self.t}@example.com'))
  r=self.scim('PATCH','/Users/'+own_u,{'Operations':[{'op':'replace','value':{'active':False}}]})
  self.assertEqual(r.status_code,409,r.text); self.assertIn('last owner',r.json()['detail'])
  self.assertFalse([p['disabled'] for p in store.people_list()['people'] if p['id']==own_u][0])
  self.assertEqual(self.scim('DELETE','/Users/'+own_u).status_code,409)
  self.make_admin('owns2-'+self.t,'owner')
  self.assertEqual(self.scim('DELETE','/Users/'+own_u).status_code,204)
  self.assertTrue([e for e in self.trail('admin_change') if e['key']==self.tok['id']])   # the admin role went with the offboarding

class ScimGroupTests(ScimBase):
 def test_groups_follow_the_provider_and_reach_the_projects_the_hub_chose(self):
  a=self.new_user(f'ann.{self.t}@example.com'); b=self.new_user(f'bob.{self.t}@example.com')
  r=self.scim('POST','/Groups',{'schemas':[scim.S_GROUP],'displayName':'Engineering '+self.t,'externalId':'00g'+self.t,'members':[{'value':a['id']}]})
  self.assertEqual(r.status_code,201,r.text); g=r.json()
  self.assertEqual([m['value'] for m in g['members']],[a['id']])
  [view]=[x for x in self.admin('groups_list')['groups'] if x['id']==g['id']]
  self.assertEqual((view['source'],view['provisioned']),('scim',True))
  self.admin('group_project_set',id=g['id'],project_id=self.q,role='member')
  ka=store.tokens_create('Ann laptop '+self.t,a['id']); kb=store.tokens_create('Bob laptop '+self.t,b['id'])
  access.authorize(ka['id'],'checkpoint',{'project_id':self.q})
  with self.assertRaises(Forbidden): access.authorize(kb['id'],'checkpoint',{'project_id':self.q})
  # Okta: add Bob, remove Ann; Entra: remove with a value list
  r=self.scim('PATCH','/Groups/'+g['id'],{'schemas':[scim.S_PATCH],'Operations':[{'op':'add','path':'members','value':[{'value':b['id']}]},
   {'op':'remove','path':f'members[value eq "{a["id"]}"]'}]})
  self.assertEqual(r.status_code,200,r.text); self.assertEqual([m['value'] for m in r.json()['members']],[b['id']])
  access.authorize(kb['id'],'checkpoint',{'project_id':self.q})
  with self.assertRaises(Forbidden): access.authorize(ka['id'],'checkpoint',{'project_id':self.q})
  r=self.scim('PATCH','/Groups/'+g['id'],{'Operations':[{'op':'Remove','path':'members','value':[{'value':b['id']}]},{'op':'Replace','path':'displayName','value':'Eng '+self.t}]})
  self.assertEqual((r.status_code,r.json()['displayName'],r.json().get('members')),(200,'Eng '+self.t,[]))
  # Okta's PUT with the whole list; Entra reads without members
  r=self.scim('PUT','/Groups/'+g['id'],{'schemas':[scim.S_GROUP],'displayName':'Eng '+self.t,'members':[{'value':a['id']},{'value':b['id']}]})
  self.assertEqual(len(r.json()['members']),2)
  lean=self.scim('GET','/Groups',filter=f'displayName eq "Eng {self.t}"',excludedAttributes='members').json()
  self.assertEqual([x['id'] for x in lean['Resources']],[g['id']]); self.assertNotIn('members',lean['Resources'][0])
  self.assertEqual(self.scim('GET','/Groups',filter=f'members[value eq "{a["id"]}"]').json()['totalResults'],1)
  self.assertEqual([x['value'] for x in self.scim('GET','/Users/'+a['id']).json()['groups']],[g['id']])
  # the portal never changes a provisioned group's members or name
  r=self.http.post('/api/rpc',json=dict(op='group_member_set',args=dict(id=g['id'],user=a['id'],member=False)),headers=self.web)
  self.assertEqual(r.status_code,400); self.assertIn('identity provider',r.json()['error'])
  # someone the provider does not manage cannot be put in its group
  other=store.person_add('Hand made '+self.t)
  r=self.scim('PATCH','/Groups/'+g['id'],{'Operations':[{'op':'add','path':'members','value':[{'value':other['id']}]}]}); self.assertEqual(r.status_code,400)
  # DELETE: the group and what it gave go
  self.assertEqual(self.scim('DELETE','/Groups/'+g['id']).status_code,204)
  with self.assertRaises(Forbidden): access.authorize(ka['id'],'checkpoint',{'project_id':self.q})
  self.assertEqual(self.people_alerts[-1][0],'Group removed')
  self.assertEqual({e['op'] for e in store.audit_trail_list(limit=200)['entries'] if e['key']==self.tok['id'] and e['op'].startswith('scim_group') and e['outcome']=='ok'},
   {'scim_group_created','scim_group_patched','scim_group_replaced','scim_group_deleted'})
  dup=self.scim('POST','/Groups',{'displayName':'Design '+self.t}); self.assertEqual(dup.status_code,201)
  again=self.scim('POST','/Groups',{'displayName':'design '+self.t}); self.assertEqual((again.status_code,again.json()['scimType']),(409,'uniqueness'))
