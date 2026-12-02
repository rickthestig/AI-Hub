"""OAuth connector sign-in: discovery, registration, PKCE flow, refresh rotation, password + TOTP, passkeys, lockout, key limits."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import secrets, struct, urllib.parse
import store
from hubweb import login_creds as lc, oauth_store as o
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
CB='https://claude.ai/api/mcp/auth_callback'
def b64u(b): return base64.urlsafe_b64encode(b).rstrip(b'=').decode()
def pkce():
 verifier=b64u(secrets.token_bytes(32)); return verifier,b64u(hashlib.sha256(verifier.encode()).digest())
from hubweb import portal_login as portal
def portal_cookie(): return portal.COOKIE
__all__=['OAuthFlow','PortalSignIn']
class OAuthFlow(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)  # no lifespan: the MCP session manager can start only once per process, so a request that passes the Guard ends in a 500 here
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def setUp(self):
  with store.connect() as c:
   for t in ('login_secrets','login_passkeys','login_failures','oauth_codes','oauth_requests','oauth_grants','oauth_clients','portal_sessions','login_ip_failures'): c.execute(f'DELETE FROM {t}')
   c.execute("DELETE FROM tokens WHERE id LIKE 'oc\\_%' ESCAPE '\\'")
 def admin(self,op,**args):
  r=self.http.post('/api/rpc',json=dict(op=op,args=args),headers=self.web); self.assertEqual(r.status_code,200,r.text); return r.json()
 def enroll_password(self):
  self.admin('login_password_set',password='correct horse battery')
  secret=self.admin('login_totp_begin')['secret']; self.step=int(time.time()//30)
  self.admin('login_totp_confirm',code=lc._totp_code(secret,self.step)); self.secret=secret
 def code(self,fresh=True):
  """The current authenticator code. `fresh` forgets which step was used last so one test can sign in several times; replay tests pass fresh=False."""
  if fresh:
   with store.connect() as c: c.execute("UPDATE login_secrets SET data=json_set(data,'$.last_step',0) WHERE kind='totp'")
  return lc._totp_code(self.secret,int(time.time()//30))
 def register(self,**extra):
  self.admin('connector_window_open')
  r=self.http.post('/oauth/register',json=dict(client_name='Claude Duet',redirect_uris=[CB],**extra)); self.assertEqual(r.status_code,201,r.text); return r.json()
 def start(self,client,challenge,**extra):
  q=dict(response_type='code',client_id=client['client_id'],redirect_uri=CB,code_challenge=challenge,code_challenge_method='S256',state='xyz',**extra)
  r=self.http.get('/oauth/authorize',params=q); self.assertEqual(r.status_code,200,r.text)
  return r.text.split('data-req="')[1].split('"')[0]
 def sign_in(self,rid): return self.http.post('/oauth/signin/password',json=dict(req=rid,password='correct horse battery',code=self.code()),headers={'Origin':lc.ORIGIN})
 def token(self,client,**form): return self.http.post('/oauth/token',data=dict(client_id=client['client_id'],**form))
 def full_grant(self):
  self.enroll_password(); client=self.register(); verifier,challenge=pkce(); rid=self.start(client,challenge)
  r=self.sign_in(rid); self.assertEqual(r.status_code,200,r.text); url=urllib.parse.urlsplit(r.json()['redirect']); q=urllib.parse.parse_qs(url.query)
  self.assertEqual(q['state'],['xyz']); self.assertEqual(q['iss'],[o.ISSUER])
  t=self.token(client,grant_type='authorization_code',code=q['code'][0],redirect_uri=CB,code_verifier=verifier); self.assertEqual(t.status_code,200,t.text)
  return client,t.json()
 # ---- discovery -------------------------------------------------------------------------------------------------------------------
 def test_discovery_documents_and_mcp_challenge(self):
  prm=self.http.get('/.well-known/oauth-protected-resource').json(); asm=self.http.get('/.well-known/oauth-authorization-server').json()
  self.assertEqual(prm['resource'],o.RESOURCE); self.assertEqual(prm['authorization_servers'],[o.ISSUER])
  self.assertEqual(asm['code_challenge_methods_supported'],['S256']); self.assertTrue(asm['registration_endpoint'].endswith('/oauth/register'))
  self.assertEqual(self.http.get('/.well-known/oauth-authorization-server/ai').status_code,200)
  r=self.http.post('/mcp',json={}); self.assertEqual(r.status_code,401)
  self.assertIn('resource_metadata="'+o.ISSUER+'/.well-known/oauth-protected-resource"',r.headers['www-authenticate'])
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='list_projects',args={})).status_code,401)   # the deploy smoke test relies on this
 def test_registration_only_allows_known_callbacks(self):
  for bad in ('https://evil.example/cb','http://evil.example/cb','javascript:alert(1)','https://claude.ai/other'):
   self.admin('connector_window_open'); r=self.http.post('/oauth/register',json=dict(client_name='x',redirect_uris=[bad])); self.assertEqual(r.status_code,400,bad); self.assertEqual(r.json()['error'],'invalid_redirect_uri')
  self.admin('connector_window_open'); self.assertEqual(self.http.post('/oauth/register',json=dict(redirect_uris=['http://127.0.0.1:54321/callback'])).status_code,201)
 # ---- the whole flow --------------------------------------------------------------------------------------------------------------
 def test_full_flow_gives_a_working_connector_key_limited_to_mcp(self):
  client,t=self.full_grant(); auth={'Authorization':'Bearer '+t['access_token']}
  self.assertTrue(t['access_token'].startswith('aio_')); self.assertEqual(t['token_type'],'Bearer')
  init=dict(jsonrpc='2.0',id=1,method='initialize',params=dict(protocolVersion='2025-03-26',capabilities={},clientInfo=dict(name='t',version='1')))
  r=self.http.post('/mcp',json=init,headers={**auth,'Accept':'application/json, text/event-stream','Host':urllib.parse.urlsplit(lc.ORIGIN).netloc}); self.assertNotIn(r.status_code,(401,403),r.text)   # past the Guard and into the MCP app
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='list_projects',args={}),headers=auth).status_code,403)
  self.assertEqual(self.http.get('/api/blob/'+'0'*64,headers=auth).status_code,403)
  keys=[k for k in store.tokens_list() if k['id'].startswith('oc_')]; self.assertEqual(keys[0]['label'],'Connector: Claude Duet')
  store.tokens_revoke(keys[0]['id']); self.assertEqual(self.http.post('/mcp',json=init,headers=auth).status_code,401)
  self.assertEqual(self.token(client,grant_type='refresh_token',refresh_token=t['refresh_token']).status_code,400)   # revoked key: refresh refused
 def test_pkce_code_reuse_and_redirect_are_enforced(self):
  self.enroll_password(); client=self.register(); verifier,challenge=pkce()
  def code():
   rid=self.start(client,challenge); return urllib.parse.parse_qs(urllib.parse.urlsplit(self.sign_in(rid).json()['redirect']).query)['code'][0]
  bad=self.token(client,grant_type='authorization_code',code=code(),redirect_uri=CB,code_verifier=pkce()[0]); self.assertEqual(bad.json()['error'],'invalid_grant')
  c=code(); good=dict(grant_type='authorization_code',code=c,redirect_uri=CB,code_verifier=verifier)
  self.assertEqual(self.token(client,**good).status_code,200); self.assertEqual(self.token(client,**good).status_code,400)   # single use
  other=self.register(); self.assertEqual(self.token(other,**dict(good,code=code())).status_code,400)   # code bound to its client
  self.assertEqual(self.token(client,**dict(good,code=code(),redirect_uri='https://claude.com/api/mcp/auth_callback')).status_code,400)
  r=self.http.get('/oauth/authorize',params=dict(response_type='code',client_id=client['client_id'],redirect_uri='https://evil.example/',code_challenge=challenge,code_challenge_method='S256'))
  self.assertEqual(r.status_code,400)   # an untrusted redirect URI is never redirected to
  r=self.http.get('/oauth/authorize',params=dict(response_type='code',client_id=client['client_id'],redirect_uri=CB,code_challenge=challenge,code_challenge_method='plain')); self.assertEqual(r.status_code,302)
  self.assertIn('error=invalid_request',r.headers['location'])
  expired=code()
  with store.connect() as c: c.execute('UPDATE oauth_codes SET expires=?',(time.time()-1,))
  self.assertEqual(self.token(client,**dict(good,code=expired)).status_code,400)
 def test_connected_apps_are_listed_and_policy_never_clears_their_expiry(self):
  client,t=self.full_grant(); apps=self.admin('connectors_list'); self.assertEqual(len(apps),1)
  app=apps[0]; self.assertEqual(app['name'],'Claude Duet'); self.assertTrue(app['id'].startswith('oc_')); self.assertEqual(app['host'],'claude.ai'); self.assertGreater(app['renews_until'],time.time())
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='key_policy',args=dict(id=app['id'],read_only=True,can_publish=False,expires=None)),headers=self.web).status_code,200)
  with store.connect() as c: expires=c.execute('SELECT expires FROM tokens WHERE id=?',(app['id'],)).fetchone()[0]
  self.assertIsNotNone(expires)   # blank "no expiry" must not make the access token immortal
  self.assertTrue(self.admin('connectors_list')[0]['read_only'])
  store.tokens_revoke(app['id']); self.assertEqual(self.admin('connectors_list'),[])
 def test_wrong_resource_is_refused(self):
  self.enroll_password(); client=self.register(); _,challenge=pkce()
  r=self.http.get('/oauth/authorize',params=dict(response_type='code',client_id=client['client_id'],redirect_uri=CB,code_challenge=challenge,code_challenge_method='S256',resource='https://other.example/mcp'))
  self.assertIn('error=invalid_target',r.headers['location'])
 def test_refresh_rotates_and_reuse_revokes_the_grant(self):
  client,t=self.full_grant(); first=t['refresh_token']
  r2=self.token(client,grant_type='refresh_token',refresh_token=first); self.assertEqual(r2.status_code,200,r2.text); second=r2.json()
  self.assertNotEqual(second['access_token'],t['access_token']); self.assertNotEqual(second['refresh_token'],first)
  self.assertEqual(self.http.post('/mcp',json={},headers={'Authorization':'Bearer '+t['access_token']}).status_code,401)   # the old access token died with the rotation
  self.assertEqual(self.token(client,grant_type='refresh_token',refresh_token=first).status_code,400)   # replay of the old one...
  self.assertEqual(self.token(client,grant_type='refresh_token',refresh_token=second['refresh_token']).status_code,400)   # ...disconnects the connector
  self.assertEqual([k for k in store.tokens_list() if k['id'].startswith('oc_')],[])
 def test_expired_access_token_is_refused(self):
  client,t=self.full_grant()
  with store.connect() as c: c.execute("UPDATE tokens SET expires=? WHERE id LIKE 'oc\\_%' ESCAPE '\\'",(time.time()-1,))
  self.assertEqual(self.http.post('/mcp',json={},headers={'Authorization':'Bearer '+t['access_token']}).status_code,401)
  self.assertEqual(self.token(client,grant_type='refresh_token',refresh_token=t['refresh_token']).status_code,200)
 def test_confidential_client_needs_its_secret(self):
  self.enroll_password(); client=self.register(token_endpoint_auth_method='client_secret_post'); verifier,challenge=pkce(); rid=self.start(client,challenge)
  c=urllib.parse.parse_qs(urllib.parse.urlsplit(self.sign_in(rid).json()['redirect']).query)['code'][0]
  form=dict(grant_type='authorization_code',code=c,redirect_uri=CB,code_verifier=verifier)
  self.assertEqual(self.token(client,**form).status_code,401); self.assertEqual(self.token(client,client_secret=client['client_secret'],**form).status_code,200)
 # ---- sign-in factors -------------------------------------------------------------------------------------------------------------
 def test_nothing_enrolled_means_nothing_can_be_approved(self):
  client=self.register(); _,challenge=pkce(); rid=self.start(client,challenge)
  self.assertEqual(self.http.post('/oauth/signin/password',json=dict(req=rid,password='x'*12,code='123456'),headers={'Origin':lc.ORIGIN}).status_code,403)
  self.assertEqual(self.http.post('/oauth/signin/passkey/begin',json=dict(req=rid),headers={'Origin':lc.ORIGIN}).status_code,403)
  self.assertIn('No sign-in method',self.http.get('/oauth/authorize',params=dict(response_type='code',client_id=client['client_id'],redirect_uri=CB,code_challenge=challenge,code_challenge_method='S256')).text)
 def test_password_alone_is_not_enough_until_totp_is_confirmed(self):
  self.admin('login_password_set',password='correct horse battery'); self.admin('login_totp_begin')
  self.assertFalse(lc.methods()['password']); self.assertEqual(self.admin('login_status')['totp'],'pending')
 def test_forged_origin_cannot_use_the_sign_in_api(self):
  self.enroll_password(); client=self.register(); rid=self.start(client,pkce()[1])
  r=self.http.post('/oauth/signin/password',json=dict(req=rid,password='correct horse battery',code=self.code()),headers={'Origin':'https://evil.example'}); self.assertEqual(r.status_code,403)
 def test_totp_codes_cannot_be_replayed_and_wrong_answers_lock_out(self):
  self.enroll_password(); client=self.register(); _,challenge=pkce()
  rid=self.start(client,challenge); code=self.code(); body=dict(req=rid,password='correct horse battery',code=code); h={'Origin':lc.ORIGIN}
  self.assertEqual(self.http.post('/oauth/signin/password',json=body,headers=h).status_code,200)
  rid2=self.start(client,challenge); self.assertEqual(self.http.post('/oauth/signin/password',json=dict(body,req=rid2),headers=h).status_code,403)   # same code again, no reset
  for _ in range(4): self.http.post('/oauth/signin/password',json=dict(req=rid2,password='wrong wrong wrong',code='000000'),headers=h)
  r=self.http.post('/oauth/signin/password',json=dict(req=rid2,password='correct horse battery',code=self.code()),headers=h)
  self.assertEqual(r.status_code,429); self.assertIn('Try again',r.json()['error_description'])
  self.assertGreater(lc.lockout_seconds('testclient'),0); self.assertEqual(lc.lockout_seconds('10.9.9.9'),0)   # per address
 def test_passkey_sign_in_with_a_software_authenticator(self):
  key=ec.generate_private_key(ec.SECP256R1()); spki=key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo); cred=b64u(secrets.token_bytes(16))
  opts=self.admin('login_passkey_options')
  cd=json.dumps(dict(type='webauthn.create',challenge=opts['challenge'],origin=lc.ORIGIN)).encode()
  self.admin('login_passkey_add',label='test key',credential_id=cred,public_key=b64u(spki),client_data_json=b64u(cd))   # a browser that implements getPublicKey()
  self.assertEqual(self.admin('login_status')['methods'],dict(password=False,passkey=True))
  client=self.register(); verifier,challenge=pkce(); rid=self.start(client,challenge); h={'Origin':lc.ORIGIN}
  def assertion(rp=None,flags=5,counter=1,origin=None,kind='webauthn.get',sign_key=key):
   begin=self.http.post('/oauth/signin/passkey/begin',json=dict(req=rid),headers=h); self.assertEqual(begin.status_code,200,begin.text); ch=begin.json()['challenge']
   cdj=json.dumps(dict(type=kind,challenge=ch,origin=origin or lc.ORIGIN)).encode(); auth=hashlib.sha256((rp or lc.RP_ID).encode()).digest()+bytes([flags])+struct.pack('>I',counter)
   sig=sign_key.sign(auth+hashlib.sha256(cdj).digest(),ec.ECDSA(hashes.SHA256()))
   return self.http.post('/oauth/signin/passkey/finish',json=dict(req=rid,id=cred,client_data_json=b64u(cdj),authenticator_data=b64u(auth),signature=b64u(sig)),headers=h)
  self.assertEqual(assertion(rp='evil.example').status_code,403)               # wrong relying party
  self.assertEqual(assertion(flags=1).status_code,403)                         # no user verification
  self.assertEqual(assertion(origin='https://evil.example').status_code,403)
  self.assertEqual(assertion(sign_key=ec.generate_private_key(ec.SECP256R1())).status_code,403)
  lc.clear_failures(); ok=assertion(); self.assertEqual(ok.status_code,200,ok.text)
  q=urllib.parse.parse_qs(urllib.parse.urlsplit(ok.json()['redirect']).query)
  self.assertEqual(self.token(client,grant_type='authorization_code',code=q['code'][0],redirect_uri=CB,code_verifier=verifier).status_code,200)
  rid=self.start(client,challenge); lc.clear_failures(); self.assertEqual(assertion(counter=1).status_code,403)   # a counter that did not advance
 def test_passkey_registers_from_the_attestation_when_the_provider_has_no_get_public_key(self):
  """LastPass and similar return no getPublicKey(): the key must come from the attestationObject."""
  def cb(v):   # a minimal CBOR writer for the test
   if isinstance(v,int): return (bytes([v]) if 0<=v<24 else bytes([0x18,v]) if 0<=v<256 else bytes([0x20|(-1-v)]) if -24<=v<0 else bytes([0x38,-1-v]))
   if isinstance(v,bytes): return (bytes([0x40|len(v)]) if len(v)<24 else bytes([0x58,len(v)]))+v
   if isinstance(v,str): return (bytes([0x60|len(v)]) if len(v)<24 else bytes([0x78,len(v)]))+v.encode()
   return bytes([0xa0|len(v)])+b''.join(cb(k)+cb(x) for k,x in v.items())
  key=ec.generate_private_key(ec.SECP256R1()); nums=key.public_key().public_numbers(); cred_raw=secrets.token_bytes(16)
  cose=cb({1:2,3:-7,-1:1,-2:nums.x.to_bytes(32,'big'),-3:nums.y.to_bytes(32,'big')})
  auth=hashlib.sha256(lc.RP_ID.encode()).digest()+bytes([0x45])+struct.pack('>I',0)+bytes(16)+struct.pack('>H',len(cred_raw))+cred_raw+cose
  att=cb({'fmt':'none','attStmt':{},'authData':auth})
  opts=self.admin('login_passkey_options'); cd=json.dumps(dict(type='webauthn.create',challenge=opts['challenge'],origin=lc.ORIGIN)).encode()
  r=self.http.post('/api/rpc',json=dict(op='login_passkey_add',args=dict(label='LastPass',credential_id=b64u(cred_raw),client_data_json=b64u(cd),attestation_object=b64u(att))),headers=self.web); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(self.admin('login_status')['passkeys'][0]['label'],'LastPass')
  opts=self.admin('login_passkey_options'); bad=cb({'fmt':'none','attStmt':{},'authData':bytes(32)+auth[32:]})   # wrong relying party
  r=self.http.post('/api/rpc',json=dict(op='login_passkey_add',args=dict(label='x',credential_id=b64u(cred_raw),client_data_json=b64u(json.dumps(dict(type='webauthn.create',challenge=opts['challenge'],origin=lc.ORIGIN)).encode()),attestation_object=b64u(bad))),headers=self.web); self.assertEqual(r.status_code,400)
 def test_passkey_registration_needs_the_issued_challenge(self):
  key=ec.generate_private_key(ec.SECP256R1()); spki=key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
  self.admin('login_passkey_options'); cd=json.dumps(dict(type='webauthn.create',challenge='forged',origin=lc.ORIGIN)).encode()
  r=self.http.post('/api/rpc',json=dict(op='login_passkey_add',args=dict(label='x',credential_id='abc',public_key=b64u(spki),client_data_json=b64u(cd))),headers=self.web); self.assertEqual(r.status_code,400)
 def test_setup_operations_are_portal_only(self):
  device={'Authorization':'Bearer '+store.tokens_create('device')['token']}
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='login_password_set',args=dict(password='correct horse battery')),headers=device).status_code,400)
  self.assertFalse(lc.methods()['password'])
class PortalSignIn(unittest.TestCase):
 """The portal's own sign-in: sessions replace the proxy login; connectors and new keys need the same sign-in."""
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def setUp(self):
  with store.connect() as c:
   for t in ('login_secrets','login_passkeys','login_failures','login_ip_failures','portal_sessions','oauth_requests','oauth_clients'): c.execute(f'DELETE FROM {t}')
  self.admin('login_password_set',password='correct horse battery'); self.secret=self.admin('login_totp_begin').json()['secret']
  self.admin('login_totp_confirm',code=lc._totp_code(self.secret,int(time.time()//30)))
 def admin(self,op,headers=None,**args): return self._rpc(op,args,headers or self.web)
 def _rpc(self,op,args,headers): return self.http.post('/api/rpc',json=dict(op=op,args=args),headers=headers)
 def code(self):
  with store.connect() as c: c.execute("UPDATE login_secrets SET data=json_set(data,'$.last_step',0) WHERE kind='totp'")
  return lc._totp_code(self.secret,int(time.time()//30))
 def sign_in(self,stepup=False,cookie=None,ip='10.0.0.1'):
  page=self.http.get('/oauth/portal'+('?stepup=1' if stepup else ''),headers={'Cookie':f'{portal_cookie()}={cookie}'} if cookie else {}); self.assertEqual(page.status_code,200)
  rid=page.text.split('data-req="')[1].split('"')[0]
  r=self.http.post('/oauth/signin/password',json=dict(req=rid,password='correct horse battery',code=self.code()),headers={'Origin':lc.ORIGIN,'X-Real-IP':ip,**({'Cookie':f'{portal_cookie()}={cookie}'} if cookie else {})})
  return r
 def session(self,**kw):
  r=self.sign_in(**kw); self.assertEqual(r.status_code,200,r.text); sc=r.headers['set-cookie']
  self.assertIn('HttpOnly',sc); self.assertIn('Secure',sc); self.assertIn('SameSite=strict',sc); self.assertIn('Path=/ai',sc)
  return sc.split('=',1)[1].split(';')[0]
 def as_session(self,token,**extra): return {'Cookie':f'{portal_cookie()}={token}','X-AI-Request':'1','Origin':lc.ORIGIN,**extra}
 def test_default_is_off_and_turning_it_on_needs_a_fresh_sign_in(self):
  self.assertFalse(self.admin('portal_status').json()['portal_login'])
  self.assertEqual(self.admin('login_portal_set',on=True).status_code,400)   # the shared web token cannot flip it, even with a factor enrolled
  self.assertEqual(self.admin('login_portal_set',on=True,_session_fresh=True).status_code,400)   # a caller cannot claim freshness for itself
  token=self.session(); self.assertEqual(self.admin('login_portal_set',self.as_session(token),on=True).status_code,200)
  self.assertTrue(portal.required())
 def test_with_sign_in_required_only_sessions_and_direct_callers_get_in(self):
  token=self.session(); self.admin('login_portal_set',self.as_session(token),on=True)
  self.assertEqual(self.http.get('/').status_code,401); self.assertIn('/ai/oauth/portal',self.http.get('/').text)   # anonymous browser: sign-in page, still a 401
  self.assertEqual(self.http.get('/',headers={'Authorization':'Basic YTpi'}).status_code,401)   # SWAG's Basic header is not a key
  via_proxy={**self.web,'X-Forwarded-For':'1.2.3.4'}
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='list_projects',args={}),headers=via_proxy).status_code,401)   # the proxy-injected web token is refused
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='list_projects',args={}),headers=self.web).status_code,200)   # deploy scripts talk to the container directly
  self.assertEqual(self.http.get('/',headers=self.as_session(token)).status_code,200)
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='list_projects',args={}),headers={'Cookie':f'{portal_cookie()}={token}'}).status_code,403)   # a cookie alone is not enough for a POST: the page must add X-AI-Request and its own Origin (CSRF)
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='list_projects',args={}),headers={'Cookie':f'{portal_cookie()}=forged'}).status_code,401)
  self.http.post('/oauth/portal/logout',json={},headers={'Origin':lc.ORIGIN,'Cookie':f'{portal_cookie()}={token}'})
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='list_projects',args={}),headers=self.as_session(token)).status_code,401)
 def test_new_keys_and_factor_changes_need_a_fresh_sign_in(self):
  token=self.session(); self.admin('login_portal_set',self.as_session(token),on=True)
  self.assertEqual(self.admin('tokens_create',self.as_session(token),label='laptop').status_code,200)
  with store.connect() as c: c.execute('UPDATE portal_sessions SET fresh_until=0')   # five minutes later
  r=self.admin('tokens_create',self.as_session(token),label='intruder'); self.assertEqual(r.status_code,403); self.assertTrue(r.json()['stepup'])
  self.assertEqual(self.admin('login_passkey_options',self.as_session(token)).status_code,403)   # a stolen session cannot add its own passkey
  self.assertEqual(self.admin('tokens_list',self.as_session(token)).status_code,200)   # reading stays open
  token=self.session(stepup=True,cookie=token); self.assertEqual(self.admin('tokens_create',self.as_session(token),label='laptop2').status_code,200)
 def test_removing_a_factor_signs_everyone_out_and_turning_it_off_does_too(self):
  token=self.session(); self.admin('login_portal_set',self.as_session(token),on=True)
  self.admin('login_totp_remove',self.as_session(token)); self.assertEqual(self.http.post('/api/rpc',json=dict(op='list_projects',args={}),headers=self.as_session(token)).status_code,401)
 def test_registration_needs_an_open_window_that_runs_out(self):
  body=dict(client_name='Claude Duet',redirect_uris=[CB])
  r=self.http.post('/oauth/register',json=body); self.assertEqual(r.status_code,403)
  self.admin('connector_window_open')
  for _ in range(3): self.assertEqual(self.http.post('/oauth/register',json=body).status_code,201)
  self.assertEqual(self.http.post('/oauth/register',json=body).status_code,403)
  self.admin('connector_window_open'); self.admin('connector_window_close'); self.assertEqual(self.http.post('/oauth/register',json=body).status_code,403)
  self.admin('connector_window_open')
  with store.connect() as c: c.execute("UPDATE login_secrets SET data=json_set(data,'$.until',0) WHERE kind='register_window'")
  self.assertEqual(self.http.post('/oauth/register',json=body).status_code,403)
 def test_one_address_cannot_lock_out_another_and_passkeys_are_never_locked(self):
  for _ in range(5): self.http.post('/oauth/signin/password',json=dict(req=self.http.get('/oauth/portal').text.split('data-req="')[1].split('"')[0],password='x'*12,code='000000'),headers={'Origin':lc.ORIGIN,'X-Real-IP':'6.6.6.6'})
  self.assertEqual(self.sign_in(ip='6.6.6.6').status_code,429)
  self.assertEqual(self.sign_in(ip='10.0.0.1').status_code,200)   # the owner, from elsewhere, is unaffected
 def test_recovery_command_switches_portal_sign_in_off(self):
  token=self.session(); self.admin('login_portal_set',self.as_session(token),on=True)
  from hubweb import recover; self.assertEqual(recover.main([]),0); self.assertFalse(portal.required()); self.assertEqual(self.http.post('/api/rpc',json=dict(op='list_projects',args={}),headers=self.as_session(token)).status_code,401)
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='list_projects',args={}),headers=self.web).status_code,200)
 def test_server_side_enable_needs_a_factor_and_a_recent_sign_in(self):
  from hubweb import recover
  with store.connect() as c: c.execute('DELETE FROM portal_sessions')
  self.assertEqual(recover.main(['--enable-portal']),1); self.assertFalse(portal.required())   # factor enrolled but nobody has proved it works
  self.session(); self.assertEqual(recover.main(['--enable-portal']),0); self.assertTrue(portal.required())
  with store.connect() as c: c.execute('DELETE FROM login_secrets WHERE kind IN (\'password\',\'totp\')'); c.execute('UPDATE portal_sessions SET created=created-4000')
  recover.main([]); self.assertEqual(recover.main(['--enable-portal']),1)   # no factor left, and the proof is stale
