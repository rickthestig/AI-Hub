"""Groups and one-click offboarding (hub 1.46.0; hubstore/groups.py, hubstore/offboard.py): on a multi-user hub a group added to a project gives
its members that role there (the better of it and their own membership, never above their hub-wide role); team sign-in rules can fill a
hand-made group; offboarding disables a person and revokes everything they hold in one step while keeping their work. Owners and people admins
do both; the last owner who can sign in is never offboarded."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import unittest, unittest.mock
import store
from hubstore import access, groups as grp, offboard as off
from hubstore.policy import Forbidden
from hub_tests.teamwork_users_cases import UsersBase, single
from hub_tests.admins_cases import AdminBase
from hub_tests.sso_cases import ISS
__all__=['GroupTests','GroupSignInTests','OffboardTests','OffboardAdminTests']

def _alerts(case,*modules):
 got=[]
 for m in modules:
  p=unittest.mock.patch.object(m,'alert_people',lambda title,body: got.append((title,body))); p.start(); case.addCleanup(p.stop)
 return got

class GroupTests(UsersBase):
 def setUp(self):
  super().setUp(); self.alerts=_alerts(self,grp)
 def test_a_one_person_hub_has_no_groups(self):
  single()
  with self.assertRaisesRegex(ValueError,'multi-user first'): store.group_add('Design '+self.t)
  self.assertEqual(store.groups_list()['mode'],'single')
 def test_a_group_in_a_project_gives_its_members_that_role(self):
  g=store.group_add('Design '+self.t,'The design team')
  self.assertEqual((g['source'],g['members'],g['projects']),('hand',[],[]))
  with self.assertRaisesRegex(ValueError,'already a group'): store.group_add(' design  '+self.t)
  self.no(self.s,'checkpoint','not a member',project_id=self.q)
  store.group_member_set(g['id'],self.sam['id']); store.group_member_set(g['id'],self.vic['id'])
  view=store.group_project_set(g['id'],self.q,'member')
  self.assertEqual([p['project'] for p in view['projects']],[self.q]); self.assertEqual(len(view['members']),2)
  self.assertEqual(self.alerts[-1][0],'Group access changed')
  self.ok(self.s,'checkpoint',project_id=self.q)                         # through the group
  self.no(self.v,'checkpoint','viewer',project_id=self.q)                # never above the hub-wide role (Vic is a viewer)
  m=store.project_members(self.q)
  [sam]=[x for x in m['members'] if x['user']==self.sam['id']]
  self.assertEqual((sam['role'],sam['direct'],sam['via']),('member','',['Design '+self.t]))
  self.assertEqual([(x['name'],x['role'],x['members']) for x in m['groups']],[('Design '+self.t,'member',2)])
  [person]=[x for x in store.people_list()['people'] if x['id']==self.sam['id']]
  self.assertEqual([x['via'] for x in person['projects'] if x['project']==self.q],[['Design '+self.t]])
  self.assertEqual([x['name'] for x in person['groups']],['Design '+self.t])
  # the group as a viewer, the person's own membership as a member: the better of the two
  store.group_project_set(g['id'],self.p,'viewer'); self.ok(self.s,'checkpoint',project_id=self.p)
  # taking the group off takes the access away
  store.group_project_set(g['id'],self.q,''); self.no(self.s,'checkpoint','not a member',project_id=self.q)
  with self.assertRaisesRegex(ValueError,'role must be'): store.group_project_set(g['id'],self.q,'owner')
 def test_the_best_role_counts_and_leaving_ends_work(self):
  g=store.group_add('Leads '+self.t); store.group_member_set(g['id'],self.mia['id'])
  store.project_member_set(self.q,self.mia['id'],'viewer'); self.no(self.m,'checkpoint','viewer',project_id=self.q)
  store.group_project_set(g['id'],self.q,'maintainer'); self.ok(self.m,'project_member_set',project_id=self.q)
  store.scratchpad_post(self.q,'intent','changing q',paths=['q.txt'],auth=self.m)
  self.assertTrue(store.scratchpad_read(self.q,open_only=True)['entries'])
  store.group_member_set(g['id'],self.mia['id'],False)
  self.no(self.m,'checkpoint','viewer',project_id=self.q)
  self.assertFalse(store.scratchpad_read(self.q,open_only=True)['entries'])   # their open intent ended with their access
 def test_removing_a_group_and_renaming(self):
  g=store.group_add('Temp '+self.t); store.group_member_set(g['id'],self.sam['id']); store.group_project_set(g['id'],self.q,'member')
  store.group_set(g['id'],name='Temporary '+self.t,note='until spring')
  self.assertEqual([x['name'] for x in store.groups_list()['groups'] if x['id']==g['id']],['Temporary '+self.t])
  r=store.group_remove(g['id']); self.assertEqual((r['removed'],r['lost']),(True,1))
  self.no(self.s,'checkpoint','not a member',project_id=self.q)
  self.assertEqual(self.alerts[-1][0],'Group removed')
  with self.assertRaisesRegex(ValueError,'No such group'): store.group_member_set(g['id'],self.sam['id'])
  # the project's own delete takes its group rows with it
  g2=store.group_add('Gone '+self.t); store.group_project_set(g2['id'],self.q,'member')
  store.project_delete(self.q,confirm=self.q)
  self.assertEqual([x['projects'] for x in store.groups_list()['groups'] if x['id']==g2['id']],[[]])
 def test_a_provisioned_group_keeps_its_name_and_members(self):
  with store.connect() as c: gid=grp._scim_group_new(c,'IdP team '+self.t)
  for call in (lambda:store.group_set(gid,name='Other '+self.t),lambda:store.group_member_set(gid,self.sam['id']),lambda:store.group_remove(gid)):
   with self.assertRaisesRegex(ValueError,'identity provider'): call()
  store.group_set(gid,note='a note is ours'); store.group_project_set(gid,self.q,'member')   # which projects it reaches is the hub's
  self.assertEqual([x['source'] for x in store.groups_list()['groups'] if x['id']==gid],['scim'])

class GroupSignInTests(AdminBase):
 def test_a_sign_in_rule_fills_a_hand_made_group(self):
  g=self.admin('group_add',name='Designers '+self.t)
  self.admin('sso_provider_set',id=self.prov['id'],name='Team '+self.t,issuer=ISS,client_id='ai-hub',sync=True,
   rules=[dict(group='hub-members',role='member'),dict(group='design',hub_group=g['id'])])
  self.admin('group_project_set',id=g['id'],project_id=self.q,role='member')
  tok=self.session('des-'+self.t,('hub-members','design')); user=self.person('des-'+self.t)
  [view]=[x for x in self.admin('groups_list')['groups'] if x['id']==g['id']]
  self.assertEqual([(m['user'],m['source']) for m in view['members']],[(user,'rules')])
  self.assertIn(self.q,{p['id'] for p in self.me(tok,'list_projects').json()})
  # with sync, signing in without the provider group takes them out again; a member added by hand stays
  self.session('des-'+self.t,('hub-members',))
  self.assertEqual([x['members'] for x in self.admin('groups_list')['groups'] if x['id']==g['id']],[[]])
  self.admin('group_member_set',id=g['id'],user=user); self.session('des-'+self.t,('hub-members',))
  self.assertEqual([[m['source'] for m in x['members']] for x in self.admin('groups_list')['groups'] if x['id']==g['id']],[['hand']])
  # a rule must name a hand-made group that exists
  r=self.http.post('/api/rpc',json=dict(op='sso_provider_set',args=dict(id=self.prov['id'],name='Team '+self.t,issuer=ISS,client_id='ai-hub',rules=[dict(group='x',hub_group='g_000000000000')])),headers=self.web)
  self.assertEqual(r.status_code,400,r.text)

class OffboardTests(UsersBase):
 def setUp(self):
  super().setUp(); self.alerts=_alerts(self,off)
 def test_preview_then_offboard_revokes_everything_and_keeps_the_work(self):
  app=store.tokens_create('Sam app '+self.t,self.sam['id'])
  sent=store.prompt_handoff_create(self.s,'Tidy the notes '+self.t)
  pv=store.person_offboard(self.sam['id'])
  self.assertEqual(pv['state'],'preview'); self.assertFalse(pv['blocked'])
  self.assertEqual(sorted(pv['plan']['computers']),sorted(['sam laptop '+self.t,'Sam app '+self.t]))
  self.assertEqual(pv['plan']['quick_tasks'],1)
  self.assertEqual(store.token_auth(self.keys['sam']['token'])[0],self.s)   # a preview changes nothing
  r=store.person_offboard(self.sam['id'],confirm=True)
  self.assertEqual((r['state'],r['revoked'],r['cancelled']),('offboarded',2,1))
  for k in (self.keys['sam']['token'],app['token']): self.assertIsNone(store.token_auth(k)[0])
  self.assertNotIn(self.s,{t['id'] for t in store.tokens_list()})
  [sam]=[x for x in store.people_list()['people'] if x['id']==self.sam['id']]
  self.assertTrue(sam['disabled']); self.assertTrue(sam['offboarded']); self.assertIn(self.p,[x['project'] for x in sam['projects']])   # memberships kept
  self.assertIn('a.txt',store.get_project(self.p,history=False)['manifest'])                                                              # work kept
  self.assertEqual([h['status'] for h in store.prompt_handoffs_list(limit=200) if h['id']==sent['id']],['cancelled'])
  self.assertEqual(store.audit_list()[0]['operation'],'person_offboard')
  self.assertEqual(self.alerts[-1][0],'Person offboarded'); self.assertIn('Sam '+self.t,self.alerts[-1][1])
  # enabling them again gives them the same projects once they have keys again
  store.person_set(self.sam['id'],disabled=False); k=store.tokens_create('Sam new '+self.t,self.sam['id'])
  self.ok(k['id'],'checkpoint',project_id=self.p)
 def test_only_on_a_multi_user_hub(self):
  single()
  with self.assertRaisesRegex(ValueError,'more than one person'): store.person_offboard(self.sam['id'],confirm=True)
 def test_projects_left_without_a_maintainer_are_named(self):
  pv=store.person_offboard(self.mia['id'])
  self.assertIn('Team '+self.t,pv['plan']['left_without_maintainer']); self.assertTrue(pv['warnings'])

class OffboardAdminTests(AdminBase):
 def test_people_admins_offboard_people_never_admins_or_themselves(self):
  ppl,ppl_u=self.make_admin('pplo-'+self.t,'people'); sec,sec_u=self.make_admin('seco-'+self.t,'security')
  plain=self.session('plo-'+self.t); plain_u=self.person('plo-'+self.t)
  self.assertEqual(self.me(ppl,'person_offboard',id=sec_u).status_code,403)
  self.assertEqual(self.me(sec,'person_offboard',id=plain_u).status_code,403)   # not a security admin's
  self.assertEqual(self.me(ppl,'person_offboard',id=ppl_u).status_code,403)   # an admin, and themselves
  own,own_u=self.make_admin('ownself-'+self.t,'owner')
  r=self.me(own,'person_offboard',id=own_u,confirm=True); self.assertEqual(r.status_code,403); self.assertIn('yourself',r.json()['error'])
  pv=self.me(ppl,'person_offboard',id=plain_u); self.assertEqual(pv.json()['state'],'preview'); self.assertTrue(pv.json()['plan']['portal_key'])
  r=self.me(ppl,'person_offboard',id=plain_u,confirm=True); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(self.me(plain,'list_projects').status_code,401)   # their browser is signed out: the portal key is gone
  [e]=[e for e in self.trail('person_offboard') if e['key']==self.ps(ppl_u)][:1]
  self.assertEqual(e['outcome'],'ok')
 def test_the_last_owner_who_can_sign_in_is_never_offboarded(self):
  p=unittest.mock.patch.object(off,'_hub_account_can',lambda c: False); p.start(); self.addCleanup(p.stop)   # other tests may have set up its sign-in
  own,own_u=self.make_admin('owno-'+self.t,'owner')
  pv=self.admin('person_offboard',id=own_u); self.assertTrue(pv['blocked']); self.assertTrue(pv['warnings'])
  r=self.http.post('/api/rpc',json=dict(op='person_offboard',args=dict(id=own_u,confirm=True)),headers=self.web)
  self.assertEqual(r.status_code,400); self.assertIn('last owner',r.json()['error'])
  own2,own2_u=self.make_admin('own2o-'+self.t,'owner')
  done=self.admin('person_offboard',id=own_u,confirm=True); self.assertEqual(done['summary']['admin_role_removed'],'owner')
  self.assertTrue([e for e in self.trail('admin_change') if own_u in str(e['detail']) or e['target']])
  self.assertTrue(any('Co-owner' in body or 'owner' in body.lower() for _,body in self.alerts))
