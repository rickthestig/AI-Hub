"""Your own sign-in provider on a one-person hub (hub 1.47.0; hubstore/sso.py sso_owner_*, hubweb/sso_web.py): a homelab's Keycloak, Authentik or
Authelia, or Google or Microsoft, signs the hub's own account in. Only the one account linked from a fresh portal session gets in, and only at the
issuer and client it was linked with; the passkey or password keep working; a multi-user hub ignores the link. The mock provider is the same one
the team sign-in tests use (hub_tests/sso_cases.py), so every ID token check runs for real."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import urllib.parse
import store
from hubweb import audit_web, login_creds as lc, oauth_store as o, oidc, operations, portal_login as portal, sso_web
from hubstore import admins
from hub_tests.teamwork_users_cases import single
from hub_tests.oauth_cases import CB, pkce
from hub_tests.sso_cases import ISS, MockIdP, _cookie
__all__=['SSOOwnerTests']
NEXT='/ai/static/login-setup.html#sso'

class SSOOwnerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def setUp(self):
  self.t=tag(); single(); lc._put('portal_login',{'on':True}); audit_web.forget()
  self.idp=MockIdP(); oidc.forget()
  p=unittest.mock.patch.object(oidc,'_http',self.idp.http); p.start(); self.addCleanup(p.stop)
  self.prov=self.admin('sso_provider_set',name='Lab '+self.t,issuer=ISS,client_id='ai-hub',client_secret='s3cret')
  self.users=len(store.people_list()['people'])
 def tearDown(self):
  with store.connect() as c:
   for t in ('sso_providers','sso_identities','sso_invites','sso_members','sso_sessions','sso_requests','sso_owner','oauth_requests','oauth_codes','oauth_person_codes','portal_sessions'): c.execute(f'DELETE FROM {t}')
   c.execute("DELETE FROM login_secrets WHERE kind IN ('portal_login','register_window')")
  oidc.forget(); single()
 def admin(self,op,**args):
  r=self.http.post('/api/rpc',json=dict(op=op,args=args),headers=self.web); self.assertEqual(r.status_code,200,r.text); return r.json()
 def owner(self,token,op,**args):
  return self.http.post('/api/rpc',json=dict(op=op,args=args),headers={'Cookie':f'{portal.COOKIE}={token}','X-AI-Request':'1','Origin':lc.ORIGIN})
 def stale(self,token):
  with store.connect() as c: c.execute('UPDATE portal_sessions SET fresh_until=0 WHERE hash=?',(portal.session_ref(token),))
 def go(self,cookie=None,**q):
  return self.http.get('/oauth/sso-start',params=dict(p=self.prov['id'],**q),headers={'Cookie':f'{portal.COOKIE}={cookie}'} if cookie else {})
 def start(self,cookie=None,**q):
  r=self.go(cookie,**q); self.assertEqual(r.status_code,302,r.text)
  binding,_=_cookie(r,sso_web.BINDING)
  return {k:v[0] for k,v in urllib.parse.parse_qs(urllib.parse.urlsplit(r.headers['location']).query).items()},binding
 def callback(self,start,binding,code):
  return self.http.get('/oauth/sso-callback',params=dict(code=code,state=start['state'],iss=ISS),headers={'Cookie':f'{sso_web.BINDING}={binding}'})
 def link(self,sub='me',email='me@lab.test'):
  token=portal.create_session(); start,binding=self.start(token,link='1')
  r=self.callback(start,binding,self.idp.issue(start,sub,email=email)); self.assertEqual(r.status_code,200,r.text); self.assertIn('Linked',r.text)
  return r
 def sign_in(self,sub='me',**q):
  start,binding=self.start(**q); return self.callback(start,binding,self.idp.issue(start,sub,email='me@lab.test'))

 def test_the_owner_links_their_account_and_signs_in_with_it(self):
  got=store.sso_providers()['providers'][0]
  self.assertEqual((got['rules'],got['default_role'],got['create_people'],got['email_domains']),([],'',False,[]))   # nobody else could ever get in through it
  self.assertEqual(store.sso_buttons(),[]); self.assertNotIn('Sign in with',self.http.get('/oauth/portal').text)
  self.assertEqual(self.go().status_code,404)   # not linked yet: no sign-in at all
  self.assertEqual(self.go(link='1').status_code,401)   # linking needs the owner's portal session
  stale=portal.create_session(); self.stale(stale)
  r=self.go(stale,link='1'); self.assertEqual(r.status_code,403); self.assertIn('Confirm it is you',r.text)   # and a fresh one
  self.assertTrue(self.admin('sso_owner_link_begin',id=self.prov['id'])['url'].endswith(f"/oauth/sso-start?p={self.prov['id']}&link=1"))
  r=self.link()
  self.assertIn('url=https://hub.test/ai/static/login-setup.html#sso',r.text); self.assertIsNone(_cookie(r,portal.COOKIE)[0])   # linking signs nobody in
  self.assertIn('Max-Age=0',_cookie(r,sso_web.BINDING)[1])
  [mine]=self.admin('sso_settings')['owner']
  self.assertEqual((mine['provider'],mine['email']),(self.prov['id'],'me@lab.test')); self.assertNotIn('sub',mine)
  self.assertEqual(store.audit_list()[0]['operation'],'sso_owner_link')
  self.assertEqual(store.sso_buttons(),[dict(id=self.prov['id'],name='Lab '+self.t,owner=True)])
  page=self.http.get('/oauth/portal',params=dict(next=NEXT)).text
  self.assertIn('Or use your own sign-in provider',page); self.assertIn(f"sso-start?p={self.prov['id']}&amp;next=/ai/static/login-setup.html%23sso",page)
  r=self.sign_in(next=NEXT); self.assertEqual(r.status_code,200,r.text)
  self.assertIn('url=https://hub.test'+NEXT,r.text)
  token,sc=_cookie(r,portal.COOKIE)
  for part in ('HttpOnly','Secure','SameSite=strict','Path=/ai',f'Max-Age={portal.ABSOLUTE}'): self.assertIn(part,sc)
  self.assertEqual(portal.session(token),(True,True))   # the owner's own portal session, fresh like a passkey sign-in
  self.assertEqual(self.owner(token,'portal_status').status_code,200)
  e=store.audit_trail_list(op='sign_in',limit=5)['entries'][0]
  self.assertEqual((e['outcome'],e['key'],e['detail']['method'],e['detail']['person'],e['detail']['provider']),('ok','web','sso','the hub\'s own account','Lab '+self.t))
  r=self.sign_in('someone-else')   # another account at the same provider
  self.assertEqual(r.status_code,403); self.assertIn('not the account linked',r.text); self.assertIsNone(_cookie(r,portal.COOKIE)[0])
  self.assertIn('another account',store.audit_trail_list(op='sign_in',outcome='refused',limit=5)['entries'][0]['detail']['why'])
  r=self.sign_in(next='https://evil.test/x'); self.assertIn('url=https://hub.test/ai/"',r.text)   # only a path under the hub
  self.assertEqual(len(store.people_list()['people']),self.users)   # no person, identity or team session was made
  with store.connect() as c: self.assertEqual([c.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ('sso_identities','sso_sessions')],[0,0])
  r=self.link('another',email='')   # linking again replaces the account
  self.assertEqual(self.sign_in('me').status_code,403); self.assertEqual(self.sign_in('another').status_code,200)
  self.assertEqual((store.audit_list()[0]['operation'],store.audit_list()[0]['target']),('sso_owner_link','Lab '+self.t+': no verified email (replaced another account)'))

 def test_step_up_and_app_approval_through_your_own_provider(self):
  self.link(); token=portal.create_session(); self.stale(token)
  page=self.http.get('/oauth/portal',params=dict(stepup='1',next=NEXT)).text
  self.assertIn(f"sso-start?p={self.prov['id']}&amp;stepup=1&amp;next=/ai/static/login-setup.html%23sso",page)
  r=self.owner(token,'tokens_create',label='x'); self.assertEqual(r.status_code,403); self.assertTrue(r.json().get('stepup'))
  self.assertEqual(self.go(stepup='1').status_code,401)   # step-up is for a session that is signed in
  start,binding=self.start(token,stepup='1',next=NEXT); self.assertEqual(start['prompt'],'login')   # the provider asks again, whatever it remembers
  r=self.callback(start,binding,self.idp.issue(start,'someone-else')); self.assertEqual(r.status_code,403)
  self.assertEqual(portal.session(token),(True,False))
  start,binding=self.start(token,stepup='1',next=NEXT); r=self.callback(start,binding,self.idp.issue(start,'me'))
  self.assertEqual(r.status_code,200,r.text); self.assertIn('Confirmed',r.text); self.assertIn('url=https://hub.test'+NEXT,r.text)
  self.assertEqual(portal.session(token),(True,True)); self.assertIsNone(_cookie(r,portal.COOKIE)[0])
  self.assertEqual(self.owner(token,'tokens_create',label='Step-up '+self.t).status_code,200)
  start,binding=self.start(token,stepup='1'); portal.end_session(token)   # signed out before the provider answered
  self.assertEqual(self.callback(start,binding,self.idp.issue(start,'me')).status_code,401)
  self.admin('connector_window_open')
  with store.connect() as c: before=[c.execute(q).fetchone()[0] for q in ("SELECT COUNT(*) FROM tokens WHERE id LIKE 'oc\\_%' ESCAPE '\\'","SELECT COUNT(*) FROM token_users WHERE token LIKE 'oc\\_%' ESCAPE '\\'")]
  client=self.http.post('/oauth/register',json=dict(client_name='Claude',redirect_uris=[CB])).json(); verifier,challenge=pkce()
  page=self.http.get('/oauth/authorize',params=dict(response_type='code',client_id=client['client_id'],redirect_uri=CB,code_challenge=challenge,code_challenge_method='S256',state='xyz'))
  rid=page.text.split('data-req="')[1].split('"')[0]
  self.assertIn(f"sso-start?p={self.prov['id']}&amp;req={rid}",page.text); self.assertIn('Or use your own sign-in provider',page.text)
  start,binding=self.start(req=rid); r=self.callback(start,binding,self.idp.issue(start,'someone-else')); self.assertEqual(r.status_code,403)
  page=self.http.get('/oauth/authorize',params=dict(response_type='code',client_id=client['client_id'],redirect_uri=CB,code_challenge=challenge,code_challenge_method='S256',state='xyz'))
  rid=page.text.split('data-req="')[1].split('"')[0]; start,binding=self.start(req=rid)
  r=self.callback(start,binding,self.idp.issue(start,'me')); self.assertEqual(r.status_code,302,r.text); self.assertTrue(r.headers['location'].startswith(CB))
  code=urllib.parse.parse_qs(urllib.parse.urlsplit(r.headers['location']).query)['code'][0]
  t=self.http.post('/oauth/token',data=dict(client_id=client['client_id'],grant_type='authorization_code',code=code,redirect_uri=CB,code_verifier=verifier))
  self.assertEqual(t.status_code,200,t.text)
  with store.connect() as c: after=[c.execute(q).fetchone()[0] for q in ("SELECT COUNT(*) FROM tokens WHERE id LIKE 'oc\\_%' ESCAPE '\\'","SELECT COUNT(*) FROM token_users WHERE token LIKE 'oc\\_%' ESCAPE '\\'")]
  self.assertEqual(after,[before[0]+1,before[1]])   # a new app key, the owner's: tied to nobody else

 def test_the_link_ends_with_a_new_issuer_or_client_removal_unlink_and_a_multi_user_hub_ignores_it(self):
  self.link()
  store.sso_provider_set(name='Lab '+self.t,issuer=ISS,client_id='another-client',id=self.prov['id'],client_secret='s3cret')
  self.assertEqual(store.sso_providers()['owner'],[]); self.assertEqual(store.audit_list()[0]['operation'],'sso_owner_unlink')
  self.assertEqual(self.go().status_code,404)
  store.sso_provider_set(name='Lab '+self.t,issuer=ISS,client_id='ai-hub',id=self.prov['id'],client_secret='s3cret'); self.link()
  with store.connect() as c: c.execute("UPDATE sso_owner SET issuer='https://old.test'")   # a link from another issuer never signs in
  r=self.sign_in(); self.assertEqual(r.status_code,403); self.assertIn('not linked',r.text)
  self.link(); self.assertEqual(self.admin('sso_owner_unlink',provider=self.prov['id'])['owner'],[])
  self.assertEqual(self.go().status_code,404)
  with self.assertRaisesRegex(ValueError,'not linked'): store.sso_owner_unlink(self.prov['id'])
  self.link(); store.hub_mode_set('multi')   # the hub becomes a team's: its own account signs in with its passkey or password
  self.assertEqual(store.sso_buttons(),[dict(id=self.prov['id'],name='Lab '+self.t)])
  def sessions():
   with store.connect() as c: return c.execute('SELECT COUNT(*) FROM portal_sessions').fetchone()[0]
  n=sessions(); r=self.sign_in(); self.assertEqual(r.status_code,403); self.assertIn('not been invited',r.text)   # a provider made on a one-person hub lets nobody in
  self.assertEqual(sessions(),n); self.assertIsNone(_cookie(r,portal.COOKIE)[0])
  self.assertEqual(self.go(portal.create_session(),link='1').status_code,403)
  with self.assertRaisesRegex(ValueError,'more than one person'): store.sso_owner_check(self.prov['id'])
  start,binding=self.start()   # started on a team hub, finished on a one-person hub: the owner's rules decide
  store.hub_mode_set('single',confirm=True)
  self.assertEqual(self.callback(start,binding,self.idp.issue(start,'me')).status_code,200)
  self.assertEqual(len(store.sso_providers()['owner']),1)   # kept across the switch
  self.admin('sso_provider_remove',id=self.prov['id']); self.assertEqual(store.sso_providers()['owner'],[])

 def test_who_may_link_and_what_it_needs(self):
  self.assertTrue({'sso_owner_link_begin','sso_owner_unlink'}<=set(operations.ADMIN))
  self.assertTrue({'sso_owner_link_begin','sso_owner_unlink'}<=portal.STEPUP)
  self.assertTrue({'sso_owner_link_begin','sso_owner_unlink'}<=admins.HUB_ACCOUNT_ONLY)   # never a co-owner's: it is the hub account's own sign-in
  with self.assertRaisesRegex(ValueError,'team sign-in on a multi-user hub'):
   store.sso_provider_set(name='X',issuer=ISS,client_id='x',client_secret='y',default_role='member')
  token=portal.create_session(); self.stale(token)
  r=self.owner(token,'sso_owner_link_begin',id=self.prov['id']); self.assertEqual(r.status_code,403); self.assertTrue(r.json().get('stepup'))
  store.sso_provider_set(name='Lab '+self.t,issuer=ISS,client_id='ai-hub',id=self.prov['id'],enabled=False)
  with self.assertRaisesRegex(ValueError,'turned off'): store.sso_owner_check(self.prov['id'])
  store.sso_provider_set(name='Lab '+self.t,issuer=ISS,client_id='ai-hub',id=self.prov['id'],enabled=True)
  lc._put('portal_login',{'on':False})
  r=self.http.post('/api/rpc',json=dict(op='sso_owner_link_begin',args=dict(id=self.prov['id'])),headers=self.web)
  self.assertEqual(r.status_code,400); self.assertIn('Turn on portal sign-in',r.text)
  r=self.go(); self.assertEqual(r.status_code,403); self.assertIn('your own provider',r.text)
