"""Hub 1.329.0: what a whole team hub showed when it was tried with a stand-in sign-in provider, provisioning and a second hub (docs/pending)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import unittest, unittest.mock
import store
from hubstore import sso
from hub_tests.scim_cases import ScimBase
from hub_tests.admins_cases import AdminBase
from hub_tests.peer_hubs_cases import PeerHubsTests as _Hubs
from hub_tests.peer_jobs_cases import PeerJobsTests as _Jobs
__all__=['ProvisionedSignInTests','PeerKeyLimitTests','JobKeyLimitTests','LoopbackTests','TeamPagesTests','OwnClientTests']

class ProvisionedSignInTests(ScimBase):
 def setUp(self):
  super().setUp()
  with store.connect() as c: c.execute('DELETE FROM sso_providers')   # what other tests left behind: these count them
 def provider(self,name):
  p=store.sso_provider_set(name=name+' '+self.t,issuer=f'https://{name}-{self.t}.example.test',client_id='hub',client_secret='x',enabled=True,create_people=True,default_role='member')
  def gone():
   with store.connect() as c: c.execute('DELETE FROM sso_providers WHERE id=?',(p['id'],))
  self.addCleanup(gone); return p['id']
 def claims(self,sub,email,verified=True): return dict(sub=sub+self.t,email=email,email_verified=verified,name='Ada '+self.t)
 def test_a_person_the_identity_provider_made_signs_in_as_that_person(self):
  pid=self.provider('okta'); mail=f'ada-{self.t}@example.test'; made=self.new_user(mail)
  other=sso.sso_resolve(pid,self.claims('unverified',mail,False)); self.assertTrue(other['created'],'an address nobody vouched for matches no one')
  got=sso.sso_resolve(pid,self.claims('ada',mail)); self.assertFalse(got['created']); self.assertIn('linked to the person the identity provider made',str(got['changes']))
  self.assertEqual(made['id'],got['user'])
  self.assertEqual(sso.sso_resolve(pid,self.claims('ada',mail))['user'],got['user'])
  self.assertNotEqual(sso.sso_resolve(pid,self.claims('second',mail))['user'],got['user'],'a second account with the same address is not that person')
 def test_two_providers_or_none_chosen_match_nobody_by_themselves(self):
  a=self.provider('okta'); self.provider('entra'); mail=f'bo-{self.t}@example.test'; self.new_user(mail)
  self.assertTrue(sso.sso_resolve(a,self.claims('bo',mail))['created'])
  store.scim_settings_set(provider=''); self.assertEqual(store.scim_settings()['settings']['provider'],''); store.scim_settings_set(provider='auto')

def refused(t,key,op,**a):
 with t.assertRaisesRegex(store.Forbidden,'made for another hub',msg=op): store.authorize(key,op,a)
class PeerKeyLimitTests(unittest.TestCase):
 setUpClass=classmethod(_Hubs.setUpClass.__func__); setUp=_Hubs.setUp; tidy=_Hubs.tidy; share=_Hubs.share; transport=_Hubs.transport; link=_Hubs.link; tick=_Hubs.tick
 def test_the_key_of_a_share_only_shares(self):
  s=self.share(); key=s['key']; new=store.key_rotate_own(key)['id']
  for k in (key,new):
   store.authorize(k,'get_project',dict(project_id=self.host))
   for op in ('memory_search','board_add','tokens_list','computers_list','handoff_to_device'): refused(self,k,op,project_id=self.host)
class JobKeyLimitTests(unittest.TestCase):
 setUpClass=classmethod(_Jobs.setUpClass.__func__); setUp=_Jobs.setUp; transport=_Jobs.transport; offer=_Jobs.offer
 def test_the_key_of_a_job_only_does_the_job(self):
  job=self.offer()
  with store.connect() as c: key=c.execute('SELECT key FROM pj_jobs WHERE id=?',(job['id'],)).fetchone()[0]
  for op in ('get_project','read_file','checkpoint','memory_search'): refused(self,key,op)

class LoopbackTests(unittest.TestCase):
 def test_a_hub_on_this_computer_answers_on_both_loopback_addresses(self):
  """Windows asks ::1 first for "localhost" and waited two seconds at every call."""
  import importlib.util,socket,sys
  from pathlib import Path
  here=Path(__file__).resolve().parents[1]/'deploy'/'host'
  with unittest.mock.patch.object(sys,'path',[str(here),*sys.path]):
   spec=importlib.util.spec_from_file_location('host_serve_test',here/'serve.py'); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
  self.assertIsNone(m.both_loopbacks('0.0.0.0',0))
  got=m.both_loopbacks('127.0.0.1',0) or []; self.addCleanup(lambda: [s.close() for s in got])   # None on a computer without IPv6
  if got: self.assertEqual([s.getsockname()[0] for s in got],['127.0.0.1','::1']); self.assertEqual(len({s.getsockname()[1] for s in got}),1)
  with unittest.mock.patch.object(socket,'has_ipv6',False): self.assertIsNone(m.both_loopbacks('127.0.0.1',0))

class TeamPagesTests(unittest.TestCase):
 """Seen in a browser on a hub with ten people (hub 1.329.0)."""
 def test_a_person_with_several_keys_keeps_room_for_their_name(self):
  css=(ROOT/'static/style.css').read_text('utf-8'); self.assertIn('.people-row{flex-wrap:wrap}',css); self.assertIn('.people-row>.row-settings{flex:1 0 100%',css)
 def test_the_status_page_takes_the_short_answer_an_admin_gets(self):
  js=(ROOT/'static/js/status.js').read_text('utf-8'); at=js.index('const few=s.checkpoints===undefined'); self.assertLess(at,js.index('s.checkpoints.toLocaleString()')); self.assertIn("if(!few)$('status-grid').append(",js)

class OwnClientTests(AdminBase):
 def test_everybody_who_signs_in_gets_the_client_without_a_key(self):
  """Hub 1.335.0: from their own page. The ZIP and its guide only: single client files and every other download stay as they were."""
  import io,re,zipfile
  plain=self.session('cli-'+self.t); aud,_=self.make_admin('cla-'+self.t,'auditor'); own,_=self.make_admin('clo-'+self.t,'owner')
  for token in (plain,aud,own):
   r=self.page(token,'/client/aihub-client.zip'); self.assertEqual(r.status_code,200)
   z=zipfile.ZipFile(io.BytesIO(r.content)); self.assertNotIn('KEY.txt',z.namelist()); self.assertFalse([n for n in z.namelist() if re.search(rb'aih_[A-Za-z0-9_-]{30,}',z.read(n))])
   self.assertIn('on your own page: Your computers and apps',' '.join(z.read('README.txt').decode().split()))
   self.assertEqual(self.page(token,'/client/SETUP.md').status_code,200)
  for path in ('/client/aihub.py','/client/','/client/aihubclient/cli.py','/client/aihub-client.zip/../aihub.py','/client/SETUP.md/x'): self.assertNotEqual(self.page(plain,path).status_code,200,path)
  self.assertEqual(self.page('nobody','/client/aihub-client.zip').status_code,401)
  me=self.page(plain,'/me').text; self.assertIn('href="client/aihub-client.zip" download',me)
  store.guardrail_key_set(self.ps(self.person('cli-'+self.t)),{'paused':True}); self.assertEqual(self.page(plain,'/client/aihub-client.zip').status_code,403)   # the stop switch holds here too
