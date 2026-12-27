"""Team sign-in with SSO (hub 1.44.0; hubstore/sso.py, hubweb/oidc.py, hubweb/sso_web.py, hubweb/sso_ops.py): on a multi-user hub people sign in
themselves through an OpenID Connect provider, see only their projects, make their own keys and connect their own apps. A mock provider
(oidc._http replaced) signs real ID tokens, so every check runs as it would against Keycloak, Entra ID, Google or Okta: discovery, PKCE, the
client's secret, the signature, issuer, audience, times and nonce. The owner's own sign-in is never touched by any of it."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import re, secrets, urllib.parse
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
import store
from hubweb import audit_web, login_creds as lc, oauth_store as o, oidc, operations, portal_login as portal, sso_ops, sso_web
from hubstore import access
from hub_tests.teamwork_users_cases import single
from hub_tests.oauth_cases import CB, pkce
__all__=['SSOTokenTests','SSOSettingsTests','SSOSignInTests','SSOPersonTests']

ISS='https://idp.test/realms/team'
KEY=rsa.generate_private_key(public_exponent=65537,key_size=2048)
OTHER=rsa.generate_private_key(public_exponent=65537,key_size=2048)
def _jwk(key,kid,alg='RS256'):
 pub=jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(),as_dict=True) if alg[:2] in ('RS','PS') else jwt.algorithms.ECAlgorithm.to_jwk(key.public_key(),as_dict=True)
 return dict(pub,kid=kid,use='sig',alg=alg)
def _b64(b): return base64.urlsafe_b64encode(b).rstrip(b'=').decode()

class MockIdP:
 """A provider at ISS: discovery, keys, a token endpoint that checks the code, PKCE verifier and client secret, and userinfo."""
 def __init__(self,issuer=ISS,client_id='ai-hub',secret='s3cret'):
  self.issuer=issuer; self.client_id=client_id; self.secret=secret
  self.keys=[_jwk(KEY,'k1')]; self.codes={}; self.calls=[]; self.extra_userinfo={}; self.doc_extra={}
 def doc(self):
  i=self.issuer
  return {**dict(issuer=i,authorization_endpoint=i+'/protocol/openid-connect/auth',token_endpoint=i+'/protocol/openid-connect/token',
              jwks_uri=i+'/protocol/openid-connect/certs',userinfo_endpoint=i+'/protocol/openid-connect/userinfo',
              scopes_supported=['openid','email','profile'],claims_supported=['sub','email','groups']),**self.doc_extra}
 def http(self,method,url,data=None,headers=None):
  self.calls.append((method,url)); d=self.doc()
  if url==self.issuer+'/.well-known/openid-configuration': return 200,json.dumps(d).encode()
  if url==d['jwks_uri']: return 200,json.dumps({'keys':self.keys}).encode()
  if url==d['token_endpoint'] and method=='POST':
   form={k:v[0] for k,v in urllib.parse.parse_qs(data.decode()).items()}
   basic='Basic '+base64.b64encode(f'{self.client_id}:{self.secret}'.encode()).decode()
   if (headers or {}).get('Authorization')!=basic: return 401,b'{"error":"invalid_client"}'
   got=self.codes.pop(form.get('code'),None)
   if not got or form.get('redirect_uri')!=got['redirect_uri'] or _b64(hashlib.sha256(form.get('code_verifier','').encode()).digest())!=got['challenge']: return 400,b'{"error":"invalid_grant"}'
   return 200,json.dumps(dict(id_token=got['id_token'],access_token='at-'+got['claims']['sub'],token_type='Bearer')).encode()
  if url==d['userinfo_endpoint']:
   sub=(headers or {}).get('Authorization','')[len('Bearer at-'):]
   return 200,json.dumps(dict(sub=sub,**self.extra_userinfo.get(sub,{}))).encode()
  return 404,b'{"error":"not found"}'
 def issue(self,start,sub,groups=None,email=None,verified=True,name=None,key=KEY,kid='k1',alg='RS256',**over):
  """The person signed in at the provider: a code for the hub, whose ID token answers the sign-in the hub started (start: its query)."""
  assert start['client_id']==self.client_id and start['code_challenge_method']=='S256' and 'openid' in start['scope'].split(), start
  now=int(time.time())
  claims=dict(iss=self.issuer,aud=self.client_id,sub=sub,iat=now,exp=now+300,auth_time=now,nonce=start['nonce'])
  if groups is not None: claims['groups']=list(groups)
  if email: claims.update(email=email,email_verified=verified)
  if name: claims['name']=name
  claims.update(over); claims={k:v for k,v in claims.items() if v is not None}
  code=secrets.token_urlsafe(16)
  self.codes[code]=dict(challenge=start['code_challenge'],redirect_uri=start['redirect_uri'],claims=claims,
                        id_token=jwt.encode(claims,key,algorithm=alg,headers={'kid':kid} if kid else None))
  return code

def _cookie(response,name):
 for sc in response.headers.get_list('set-cookie'):
  if sc.split('=',1)[0]==name: return sc.split('=',1)[1].split(';')[0],sc
 return None,''

class SSOTokenTests(unittest.TestCase):
 """hubweb/oidc.py on its own: what an ID token must be before anyone is let in."""
 def setUp(self):
  self.idp=MockIdP(); oidc.forget()
  p=unittest.mock.patch.object(oidc,'_http',self.idp.http); p.start(); self.addCleanup(p.stop); self.addCleanup(oidc.forget)
  self.cfg=dict(issuer=ISS,client_id='ai-hub',groups_claim='groups')
  self.doc=oidc.discover(ISS)
 def token(self,key=KEY,kid='k1',alg='RS256',**over):
  now=int(time.time()); claims=dict(iss=ISS,aud='ai-hub',sub='s1',iat=now,exp=now+300,nonce='n1'); claims.update(over)
  return jwt.encode({k:v for k,v in claims.items() if v is not None},key,algorithm=alg,headers={'kid':kid} if kid else None)
 def bad(self,token,why):
  with self.assertRaisesRegex(oidc.OIDCError,why): oidc.verify(self.cfg,self.doc,token,'n1')
 def test_a_good_token_and_each_way_one_is_turned_away(self):
  self.assertEqual(oidc.verify(self.cfg,self.doc,self.token(),'n1')['sub'],'s1')
  self.bad(self.token(nonce='other'),'nonce')
  self.bad(self.token(nonce=None),'nonce')
  self.bad(self.token(aud='another-app'),'did not check out')
  self.bad(self.token(iss='https://evil.test/realms/team'),'did not check out')
  self.bad(self.token(exp=int(time.time())-oidc.SKEW-10),'ExpiredSignature')
  self.bad(self.token(iat=int(time.time())+3600,nbf=None),'future|did not check out')
  self.bad(self.token(sub=None),'did not check out')
  self.bad(self.token(key=OTHER),'did not check out')   # the provider's key id, another key
  self.bad(self.token(aud=['ai-hub','another-app']),'azp')
  self.assertEqual(oidc.verify(self.cfg,self.doc,self.token(aud=['ai-hub','another-app'],azp='ai-hub'),'n1')['sub'],'s1')
  self.bad(self.token(azp='another-app'),'azp')
  self.bad(jwt.encode(dict(iss=ISS,aud='ai-hub',sub='s1',nonce='n1',iat=int(time.time()),exp=int(time.time())+60),None,algorithm='none'),'does not accept')
  import hmac   # an attacker who signs with the provider's public key as an HMAC secret (the old algorithm confusion)
  pem=KEY.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo)
  head=_b64(json.dumps({'alg':'HS256','kid':'k1','typ':'JWT'}).encode())+'.'+_b64(json.dumps(dict(iss=ISS,aud='ai-hub',sub='s1',nonce='n1',iat=int(time.time()),exp=int(time.time())+60)).encode())
  self.bad(head+'.'+_b64(hmac.new(pem,head.encode(),hashlib.sha256).digest()),'does not accept')
  self.bad('not.a.token','cannot read')
 def test_a_rotated_key_is_fetched_once_and_an_unknown_one_refused(self):
  token=self.token(key=OTHER,kid='k2')
  self.bad(token,'does not publish')
  self.idp.keys.append(_jwk(OTHER,'k2'))   # the provider rotated its keys: the hub has the old set cached and fetches it again once
  before=sum(1 for _,u in self.idp.calls if u.endswith('/certs'))
  self.assertEqual(oidc.verify(self.cfg,self.doc,token,'n1')['sub'],'s1')
  self.assertEqual(sum(1 for _,u in self.idp.calls if u.endswith('/certs')),before+1)
  oidc.verify(self.cfg,self.doc,self.token(),'n1'); self.assertEqual(sum(1 for _,u in self.idp.calls if u.endswith('/certs')),before+1)   # cached
 def test_ec_keys_and_a_token_without_a_key_id(self):
  eck=ec.generate_private_key(ec.SECP256R1()); self.idp.keys=[_jwk(eck,'e1','ES256')]; oidc.forget(); doc=oidc.discover(ISS)
  self.assertEqual(oidc.verify(self.cfg,doc,self.token(key=eck,kid='e1',alg='ES256'),'n1')['sub'],'s1')
  self.assertEqual(oidc.verify(self.cfg,doc,self.token(key=eck,kid=None,alg='ES256'),'n1')['sub'],'s1')   # one key that fits: no kid needed
  self.idp.keys.append(_jwk(ec.generate_private_key(ec.SECP256R1()),'e2','ES256')); oidc.forget(); doc=oidc.discover(ISS)
  with self.assertRaisesRegex(oidc.OIDCError,'does not publish'): oidc.verify(self.cfg,doc,self.token(key=eck,kid=None,alg='ES256'),'n1')   # two: which?
 def test_discovery_must_name_the_issuer_and_safe_endpoints(self):
  oidc.forget(); self.idp.doc_extra={'issuer':'https://idp.test/realms/other'}
  with self.assertRaisesRegex(oidc.OIDCError,'calls itself'): oidc.discover(ISS)
  self.idp.doc_extra={'token_endpoint':'http://idp.test/token'}
  with self.assertRaisesRegex(oidc.OIDCError,'token_endpoint'): oidc.discover(ISS)
  self.idp.doc_extra={'userinfo_endpoint':'http://idp.test/userinfo'}
  self.assertIsNone(oidc.discover(ISS)['userinfo_endpoint'])   # dropped, not used over plain http
  self.assertTrue(oidc._secure('http://localhost:8080/token','http://localhost:8080/realms/lab'))   # a test lab on the provider's own loopback
  self.assertFalse(oidc._secure('http://localhost:8080/token','https://idp.test'))
  self.assertFalse(oidc._secure('http://idp.test/token','http://idp.test'))
 def test_the_sign_in_address_asks_for_a_code_with_pkce(self):
  cfg=dict(self.cfg,scopes='openid email profile')
  url=oidc.auth_url(cfg,self.doc,'https://hub.test/ai/oauth/sso-callback','st','no','ver','login')
  q={k:v[0] for k,v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}
  self.assertEqual((q['response_type'],q['code_challenge_method'],q['code_challenge'],q['prompt'],q['state'],q['nonce']),('code','S256',oidc.pkce('ver'),'login','st','no'))
  self.assertEqual(oidc.pkce('dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk'),'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM')   # RFC 7636's own example

class SSOBase(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def setUp(self):
  self.t=tag(); self.ip='10.66.'+str(int(self.t[:2],16))+'.'+str(int(self.t[2:4],16))
  store.hub_mode_set('multi'); lc._put('portal_login',{'on':True}); audit_web.forget()
  self.idp=MockIdP(); oidc.forget()
  p=unittest.mock.patch.object(oidc,'_http',self.idp.http); p.start(); self.addCleanup(p.stop)
  self.p=store.create_project('SSO team '+self.t)['id']; self.q=store.create_project('SSO other '+self.t)['id']
  save(self.p,{'a.txt':'a\n'}); save(self.q,{'q.txt':'q\n'})
  self.prov=self.admin('sso_provider_set',name='Team '+self.t,issuer=ISS,client_id='ai-hub',client_secret='s3cret',
   rules=[dict(group='hub-members',role='member'),dict(group='hub-viewers',role='viewer'),dict(group='hub-maint',role='maintainer'),
          dict(group='proj-a',role='member',project=self.p),dict(group='proj-a-maint',role='maintainer',project=self.p)])
 def tearDown(self):
  with store.connect() as c:
   for t in ('sso_providers','sso_identities','sso_invites','sso_members','sso_sessions','sso_requests','sso_owner','oauth_requests','oauth_codes','oauth_person_codes'): c.execute(f'DELETE FROM {t}')
   c.execute("DELETE FROM login_secrets WHERE kind IN ('portal_login','register_window')")
  store.agents_resume(); oidc.forget(); single()
 def admin(self,op,**args):
  r=self.http.post('/api/rpc',json=dict(op=op,args=args),headers=self.web); self.assertEqual(r.status_code,200,r.text); return r.json()
 def start(self,cookie=None,**q):
  r=self.http.get('/oauth/sso-start',params=dict(p=self.prov['id'],**q),headers={'X-Real-IP':self.ip,**({'Cookie':f'{portal.COOKIE}={cookie}'} if cookie else {})})
  self.assertEqual(r.status_code,302,r.text)
  url=urllib.parse.urlsplit(r.headers['location']); self.assertEqual(url.scheme+'://'+url.netloc+url.path,ISS+'/protocol/openid-connect/auth')
  binding,sc=_cookie(r,sso_web.BINDING); self.assertIn('HttpOnly',sc); self.assertIn('Secure',sc); self.assertIn('SameSite=lax',sc); self.assertIn('Path=/ai/oauth/',sc)
  return {k:v[0] for k,v in urllib.parse.parse_qs(url.query).items()},binding
 def callback(self,start,binding,code,**q):
  return self.http.get('/oauth/sso-callback',params={**dict(code=code,state=start['state'],iss=ISS),**q},headers={'Cookie':f'{sso_web.BINDING}={binding}','X-Real-IP':self.ip})
 def login(self,sub,groups=('hub-members',),cookie=None,start_q=None,**claims):
  start,binding=self.start(cookie,**(start_q or {}))
  return self.callback(start,binding,self.idp.issue(start,sub,groups,**claims))
 def session(self,sub,groups=('hub-members',),**claims):
  r=self.login(sub,groups,**claims); self.assertEqual(r.status_code,200,r.text)
  token,sc=_cookie(r,portal.COOKIE); self.assertTrue(token,r.headers)
  return token
 def me(self,token,op,**args):
  return self.http.post('/api/rpc',json=dict(op=op,args=args),headers={'Cookie':f'{portal.COOKIE}={token}','X-AI-Request':'1','Origin':lc.ORIGIN})
 def person(self,sub):
  with store.connect() as c: r=c.execute('SELECT user FROM sso_identities WHERE provider=? AND sub=?',(self.prov['id'],sub)).fetchone()
  return r['user'] if r else None
 def trail(self,op,outcome=''): return store.audit_trail_list(op=op,outcome=outcome,limit=20)['entries']

class SSOSettingsTests(SSOBase):
 def test_only_a_multi_user_hub_offers_team_sign_in(self):
  self.assertEqual([b['name'] for b in store.sso_buttons()],['Team '+self.t])
  self.assertIn('Sign in with Team '+self.t,self.http.get('/oauth/portal').text)
  single()
  self.assertEqual(store.sso_buttons(),[])   # a one-person hub offers only a provider its owner linked (hub 1.47.0, sso_owner_cases)
  self.assertNotIn('Sign in with',self.http.get('/oauth/portal').text)
  self.assertEqual(self.http.get('/oauth/sso-start',params=dict(p=self.prov['id'])).status_code,404)
  with self.assertRaisesRegex(ValueError,'switch the hub to multi-user first'): store.sso_invite('u_nobody',self.prov['id'],'a@ex.test')
  with self.assertRaisesRegex(ValueError,'team sign-in on a multi-user hub'): store.sso_provider_set(name='X',issuer=ISS,client_id='x',client_secret='y',rules=[dict(group='g',role='member')])
  self.assertEqual(store.sso_providers()['mode'],'single'); self.assertEqual(len(store.sso_providers()['providers']),1)   # kept for switching back
  self.assertEqual(store.sso_provider_set(name='Kept '+self.t,issuer=ISS,client_id='ai-hub',id=self.prov['id'])['rules'],self.prov['rules'])   # the team settings wait unchanged
  store.hub_mode_set('multi'); self.assertEqual(len(store.sso_buttons()),1)
  lc._put('portal_login',{'on':False})   # with only the proxy's login in front, everyone past it is the owner: no team sign-in
  self.assertNotIn('Sign in with',self.http.get('/oauth/portal').text)
  r=self.http.get('/oauth/sso-start',params=dict(p=self.prov['id'])); self.assertEqual(r.status_code,403); self.assertIn('portal sign-in',r.text)
  self.assertFalse(self.admin('sso_settings')['portal_login'])
 def test_settings_are_checked_and_the_secret_is_never_read_back(self):
  r=self.http.post('/api/rpc',json=dict(op='sso_settings',args={}),headers=self.web); got=r.json()
  self.assertNotIn('s3cret',r.text); self.assertTrue(got['providers'][0]['has_secret']); self.assertNotIn('secret',got['providers'][0])
  self.assertEqual((got['callback'],got['portal_login'],got['mode']),('https://hub.test/ai/oauth/sso-callback',True,'multi'))
  self.assertIn('sso_settings',operations.UNAUDITED)
  self.assertTrue({'sso_settings','sso_provider_set','sso_provider_remove','sso_invite','sso_identity_remove','sso_provider_check'}<=set(operations.ADMIN))
  self.assertTrue({'sso_provider_set','sso_invite'}<=portal.STEPUP)
  pid=self.prov['id']
  for kw,why in ((dict(issuer='http://idp.test'),'https'),(dict(issuer='https://idp.test/a b'),'https'),(dict(scopes='email profile'),'openid'),
                 (dict(rules=[dict(group='g',role='owner')]),'maintainer, member or viewer'),(dict(rules=[dict(group='g',role='member',project='nope')]),'no project'),
                 (dict(rules=[dict(group='',role='member')]),'group name'),(dict(default_role='owner'),'default_role'),(dict(auth='private_key_jwt'),'auth must'),
                 (dict(groups_claim='bad claim'),'groups_claim'),(dict(email_domains=['not a domain']),'Not a domain'),(dict(sync='yes'),'true or false')):
   with self.assertRaisesRegex(ValueError,why): store.sso_provider_set(**dict(dict(name='Bad',issuer=ISS,client_id='x',id=pid),**kw))
  with self.assertRaisesRegex(ValueError,'client secret'): store.sso_provider_set(name='No secret '+self.t,issuer=ISS,client_id='x')
  kept=store.sso_provider_set(name='Renamed '+self.t,issuer=ISS,client_id='ai-hub',id=pid,email_domains='Example.org, @ex.test',default_role='viewer')
  self.assertEqual((kept['id'],kept['name'],kept['email_domains'],kept['has_secret']),(pid,'Renamed '+self.t,['ex.test','example.org'],True))   # the secret is kept when left out
  self.assertEqual(store.sso_provider_config(pid)['secret'],'s3cret')
  public=store.sso_provider_set(name='Public '+self.t,issuer=ISS,client_id='pub',auth='none')
  self.assertFalse(public['has_secret']); self.assertNotEqual(public['id'],pid)
  for n in range(3): store.sso_provider_set(name=f'Extra {n} '+self.t,issuer=ISS,client_id='x',client_secret='y')
  with self.assertRaisesRegex(ValueError,'up to 5'): store.sso_provider_set(name='Sixth '+self.t,issuer=ISS,client_id='x',client_secret='y')
  r=self.http.post('/api/rpc',json=dict(op='sso_provider_remove',args=dict(id=public['id'])),headers=self.web); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(store.audit_list()[0]['operation'],'sso_provider_remove')
  with self.assertRaisesRegex(ValueError,'No such provider'): store.sso_provider_remove(public['id'])
 def test_the_check_button_reads_the_provider_now(self):
  got=self.admin('sso_provider_check',id=self.prov['id'])
  self.assertEqual((got['ok'],got['issuer'],got['keys'],got['groups_listed'],got['userinfo']),(True,ISS,1,True,True))
  store.sso_provider_set(name='Off '+self.t,issuer=ISS,client_id='ai-hub',id=self.prov['id'],enabled=False)
  self.assertEqual(store.sso_buttons(),[]); self.assertTrue(self.admin('sso_provider_check',id=self.prov['id'])['ok'])   # works while turned off, to test before turning on
  self.idp.doc_extra={'issuer':ISS+'/'}
  got=self.admin('sso_provider_check',id=self.prov['id']); self.assertFalse(got['ok']); self.assertIn('set the issuer to exactly that',got['error'])
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='sso_provider_check',args=dict(id='nope')),headers=self.web).status_code,400)

class SSOSignInTests(SSOBase):
 def test_a_first_sign_in_makes_the_person_and_their_page_shows_only_their_projects(self):
  r=self.login('alice-'+self.t,['hub-members','proj-a'],email='Alice@Ex.test',name='Alice '+self.t)
  self.assertEqual(r.status_code,200,r.text); self.assertIn('url=https://hub.test/ai/me',r.text)
  token,sc=_cookie(r,portal.COOKIE)
  for part in ('HttpOnly','Secure','SameSite=strict','Path=/ai',f'Max-Age={store.SSO_ABSOLUTE}'): self.assertIn(part,sc)
  self.assertIn('Max-Age=0',_cookie(r,sso_web.BINDING)[1])   # the binding cookie is used up
  user=self.person('alice-'+self.t); people={u['id']:u for u in store.people_list()['people']}
  self.assertEqual((people[user]['name'],people[user]['role']),('Alice '+self.t,'member'))
  self.assertEqual([(m['project'],m['role']) for m in people[user]['projects']],[(self.p,'member')])
  [key]=[t for t in store.tokens_list() if t.get('user')==user]
  self.assertTrue(key['id'].startswith('ps_')); self.assertEqual((key['label'],key['person']),(store.SSO_PORTAL_LABEL,'Alice '+self.t))
  info=self.me(token,'me_info'); self.assertEqual(info.status_code,200,info.text); info=info.json()
  self.assertEqual((info['name'],info['role'],[p['project'] for p in info['projects']],info['app']['mcp']),('Alice '+self.t,'member',[self.p],o.RESOURCE))
  self.assertEqual([(i['name'],i['email']) for i in info['identities']],[('Team '+self.t,'alice@ex.test')])
  self.assertEqual({x['id'] for x in self.me(token,'list_projects').json()}&{self.p,self.q},{self.p})
  self.assertEqual(self.me(token,'read_file',project_id=self.p,path='a.txt').status_code,200)
  self.assertEqual(self.me(token,'read_file',project_id=self.q,path='q.txt').status_code,403)
  for op in ('people_list','sso_settings','tokens_create','device_register'):   # the owner's portal and a computer's calls are not theirs
   self.assertEqual(self.me(token,op).json().get('error'),'Unknown operation',op)
  cookie={'Cookie':f'{portal.COOKIE}={token}'}
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='me_info',args={}),headers=cookie).status_code,403)   # no X-AI-Request and Origin: CSRF
  g=self.http.get('/',headers=cookie); self.assertEqual((g.status_code,g.headers['location']),(302,'https://hub.test/ai/me'))
  self.assertEqual(self.http.get('/me',headers=cookie).status_code,200)
  for path in ('/classic','/mcp','/api/project/'+self.p+'/1/zip','/api/client-plugin'):
   self.assertEqual(self.http.get(path,headers=cookie).status_code,403,path)
  behind_proxy={**cookie,'Authorization':'Bearer web-secret','X-Forwarded-For':'1.2.3.4','X-AI-Request':'1','Origin':lc.ORIGIN}   # SWAG adds the web token it no longer honours
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='me_info',args={}),headers=behind_proxy).json()['name'],'Alice '+self.t)
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='people_list',args={}),headers=behind_proxy).status_code,400)   # never the owner
  e=self.trail('sign_in')[0]
  self.assertEqual((e['outcome'],e['key'],e['detail']['method'],e['detail']['person'],e['detail']['provider']),('ok',key['id'],'sso','Alice '+self.t,'Team '+self.t))
  self.assertIn('created as member',e['detail']['changes'])
  self.assertTrue(any(a['operation']=='sso_person_created' for a in store.audit_list()[:10]))
  again=self.session('alice-'+self.t,['hub-members','proj-a']); self.assertNotEqual(again,token)
  self.assertEqual(self.person('alice-'+self.t),user); self.assertEqual(len([t for t in store.tokens_list() if t.get('user')==user]),1)   # the same person and portal key
 def test_sign_ins_the_hub_turns_away(self):
  def refused(r,status,text):
   self.assertEqual(r.status_code,status,r.text); self.assertIn(text,r.text); self.assertIsNone(_cookie(r,portal.COOKIE)[0])
  people=len(store.people_list()['people'])
  refused(self.login('nobody-'+self.t,['other-group']),403,'not in a group this hub lets in')
  refused(self.login('n1-'+self.t,nonce='forged'),502,'nonce')
  refused(self.login('n2-'+self.t,aud='another-app'),502,'did not check out')
  refused(self.login('n3-'+self.t,exp=int(time.time())-600),502,'did not check out')
  refused(self.login('n4-'+self.t,key=OTHER),502,'did not check out')
  refused(self.login('n5-'+self.t,key=OTHER,kid='k9'),502,'does not publish')
  refused(self.login('n6-'+self.t,iss='https://evil.test'),502,'did not check out')
  start,binding=self.start(); code=self.idp.issue(start,'n7-'+self.t)
  refused(self.callback(start,binding,code,iss='https://evil.test'),400,'another sign-in provider')
  refused(self.callback(start,'another-browser',code),400,'another browser')   # the request is used up by this try too
  refused(self.callback(start,binding,code),400,'expired')
  start,binding=self.start()
  refused(self.http.get('/oauth/sso-callback',params=dict(error='access_denied',state=start['state']),headers={'Cookie':f'{sso_web.BINDING}={binding}'}),403,'did not sign you in')
  start,binding=self.start(); self.idp.secret='rotated'   # the hub's saved secret no longer matches
  refused(self.callback(start,binding,self.idp.issue(start,'n8-'+self.t)),502,'refused the sign-in code')
  self.idp.secret='s3cret'
  start,binding=self.start(); code=self.idp.issue(start,'n9-'+self.t); self.idp.codes[code]['challenge']='x'   # a code the provider gave another sign-in
  refused(self.callback(start,binding,code),502,'refused the sign-in code')
  store.sso_provider_set(name='Team '+self.t,issuer=ISS,client_id='ai-hub',id=self.prov['id'],email_domains=['example.org'],rules=[dict(group='hub-members',role='member')])
  refused(self.login('d1-'+self.t,email='d1@ex.test'),403,'email domain')
  refused(self.login('d2-'+self.t,email='d2@example.org',verified=False),403,'did not send a verified email')
  self.assertEqual(self.login('d3-'+self.t,email='d3@example.org').status_code,200)
  self.assertEqual(len(store.people_list()['people']),people+1)   # only d3 got in
  why=[e['detail'].get('why','') for e in self.trail('sign_in','refused')]
  for part in ('no matching group','nonce','another issuer','another browser','access_denied','domain ex.test','unverified'):
   self.assertTrue(any(part in w for w in why),(part,why))
 def test_groups_keep_the_role_and_memberships_in_step(self):
  sub='bo-'+self.t; self.session(sub,['hub-members','proj-a']); user=self.person(sub)
  store.project_member_set(self.q,user,'member')   # the owner adds them by hand: the rules never touch it
  self.session(sub,['hub-viewers'])
  people={u['id']:u for u in store.people_list()['people']}
  self.assertEqual((people[user]['role'],[m['project'] for m in people[user]['projects']]),('viewer',[self.q]))
  ops=[a['operation'] for a in store.audit_list()[:10]]; self.assertIn('sso_role_sync',ops); self.assertIn('sso_member_sync',ops)
  self.session(sub,['/team/hub-maint','/team/proj-a-maint'])   # Keycloak's full group paths
  people={u['id']:u for u in store.people_list()['people']}
  self.assertEqual((people[user]['role'],sorted((m['project'],m['role']) for m in people[user]['projects'])),('maintainer',sorted([(self.p,'maintainer'),(self.q,'member')])))
  r=self.login(sub,[]); self.assertEqual(r.status_code,403); self.assertIn('no longer in a group',r.text)
  self.assertEqual({u['id']:u for u in store.people_list()['people']}[user]['role'],'maintainer')   # turned away, not changed
  store.sso_provider_set(name='Team '+self.t,issuer=ISS,client_id='ai-hub',id=self.prov['id'],sync=False,default_role='viewer',rules=self.prov['rules'])
  self.session(sub,['hub-viewers']); self.assertEqual({u['id']:u for u in store.people_list()['people']}[user]['role'],'maintainer')   # sync off: set once
  store.sso_provider_set(name='Team '+self.t,issuer=ISS,client_id='ai-hub',id=self.prov['id'],rules=self.prov['rules'])
  self.idp.extra_userinfo['ui-'+self.t]={'groups':['hub-maint']}   # no groups in the ID token: the userinfo endpoint has them
  self.session('ui-'+self.t,None); self.assertEqual({u['id']:u for u in store.people_list()['people']}[self.person('ui-'+self.t)]['role'],'maintainer')
 def test_an_invite_links_a_person_the_owner_added(self):
  bob=store.person_add('Bob '+self.t,'member')
  store.sso_provider_set(name='Team '+self.t,issuer=ISS,client_id='ai-hub',id=self.prov['id'],create_people=False,rules=self.prov['rules'])
  r=self.login('stranger-'+self.t,email='stranger@ex.test'); self.assertEqual(r.status_code,403); self.assertIn('not been invited',r.text)
  self.assertEqual(self.admin('sso_invite',user=bob['id'],provider=self.prov['id'],email='Bob@Ex.test')['invites'][0]['email'],'bob@ex.test')
  r=self.login('bob-other-'+self.t,email='bob@ex.test',verified=False); self.assertEqual(r.status_code,403)   # an unverified email never claims an invite
  token=self.session('bob-'+self.t,email='bob@ex.test')
  self.assertEqual(self.person('bob-'+self.t),bob['id']); self.assertEqual(self.me(token,'me_info').json()['name'],'Bob '+self.t)
  self.assertEqual(store.sso_providers()['invites'],[])   # used up
  self.admin('sso_identity_remove',user=bob['id'],provider=self.prov['id'])
  self.assertEqual(self.me(token,'me_info').status_code,401)   # unlinked: signed out of that provider's sessions
  with self.assertRaisesRegex(ValueError,'has not signed in'): store.sso_identity_remove(bob['id'],self.prov['id'])
  with self.assertRaisesRegex(ValueError,'Not an email'): store.sso_invite(bob['id'],self.prov['id'],'bob')
 def test_the_owner_keeps_their_own_sign_in(self):
  token=self.session('carol-'+self.t,['hub-maint'])
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='people_list',args={}),headers=self.web).status_code,200)
  page=self.http.get('/oauth/portal').text; self.assertIn('data-req=',page)   # the owner's own sign-in is still offered, with the team links beside it
  self.assertNotIn('Sign in with',self.http.get('/oauth/portal?stepup=1').text)   # the owner's step-up is only ever the owner's
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM portal_sessions WHERE hash=?',(portal._h(token),)).fetchone())   # a person's session is never an owner's (other tests share the table)
  self.assertNotIn('owner',store.sso_providers()['roles'])

class SSOPersonTests(SSOBase):
 def test_sessions_end_with_the_person_the_hub_mode_or_portal_sign_in(self):
  sub='dee-'+self.t; token=self.session(sub); user=self.person(sub)
  ok=lambda: self.me(token,'me_info').status_code
  self.assertEqual(ok(),200)
  lc._put('portal_login',{'on':False}); self.assertEqual(ok(),401); lc._put('portal_login',{'on':True}); self.assertEqual(ok(),200)
  store.hub_mode_set('single',confirm=True); self.assertEqual(ok(),401); store.hub_mode_set('multi'); self.assertEqual(ok(),200)   # kept within its life
  with store.connect() as c: c.execute('UPDATE sso_sessions SET last_seen=last_seen-? WHERE user=?',(store.SSO_IDLE+5,user))
  self.assertEqual(ok(),401)
  token=self.session(sub); store.person_set(user,disabled=True); self.assertEqual(ok(),401)
  store.person_set(user,disabled=False); self.assertEqual(ok(),401)   # the session ended for good
  token=self.session(sub); [ps]=[t['id'] for t in store.tokens_list() if t.get('user')==user and t['id'].startswith('ps_')]
  store.tokens_revoke(ps); self.assertEqual(ok(),401)
  token=self.session(sub)
  out=self.http.post('/oauth/portal/logout',json={},headers={'Cookie':f'{portal.COOKIE}={token}','Origin':lc.ORIGIN}); self.assertEqual(out.status_code,200,out.text)
  self.assertEqual(ok(),401)
  token=self.session(sub); self.admin('sso_provider_remove',id=self.prov['id']); self.assertEqual(ok(),401)
  self.assertIn(user,{u['id'] for u in store.people_list()['people']})   # the person stays on the hub
 def test_new_keys_and_apps_need_a_fresh_sign_in_and_stay_theirs(self):
  sub='eve-'+self.t; token=self.session(sub); user=self.person(sub)
  made=self.me(token,'me_key_create',label='Eve laptop '+self.t); self.assertEqual(made.status_code,200,made.text); made=made.json()
  self.assertEqual([t['person'] for t in store.tokens_list() if t['id']==made['id']],[{u['id']:u for u in store.people_list()['people']}[user]['name']])
  self.assertEqual(store.token_auth(made['token'])[0],made['id'])
  self.assertEqual([k['id'] for k in self.me(token,'me_keys').json()['keys']],[made['id']])   # never the portal key
  with store.connect() as c: c.execute('UPDATE sso_sessions SET fresh_until=0 WHERE user=?',(user,))
  r=self.me(token,'me_key_create',label='Later '+self.t); self.assertEqual(r.status_code,403); self.assertTrue(r.json()['stepup'])
  self.assertEqual(r.json()['url'],f"https://hub.test/ai/oauth/sso-start?p={self.prov['id']}&stepup=1")
  for op in sso_ops.PERSON_STEPUP: self.assertEqual(self.me(token,op).status_code,403,op)
  self.assertEqual(self.me(token,'me_keys').status_code,200)   # reading stays open
  r=self.login('mallory-'+self.t,cookie=token,start_q=dict(stepup='1'))   # someone else signs in at the provider: not a step-up for this session
  self.assertEqual(r.status_code,403); self.assertEqual(self.me(token,'me_key_create',label='x').status_code,403)
  start,binding=self.start(token,stepup='1'); self.assertEqual(start['prompt'],'login')
  r=self.callback(start,binding,self.idp.issue(start,sub,['hub-members'])); self.assertEqual(r.status_code,200,r.text); self.assertIn('Confirmed',r.text)
  self.assertIsNone(_cookie(r,portal.COOKIE)[0])   # the same session, fresher
  self.assertEqual(self.me(token,'me_key_create',label='Later '+self.t).status_code,200)
  self.assertEqual(self.http.get('/oauth/sso-start',params=dict(p=self.prov['id'],stepup='1')).status_code,401)   # no session to confirm
  other=store.tokens_create('Owner box '+self.t)
  for kid in (other['id'],[t['id'] for t in store.tokens_list() if t.get('user')==user and t['id'].startswith('ps_')][0]):
   self.assertIn('No such key of yours',self.me(token,'me_key_revoke',id=kid).json()['error'])
  self.assertEqual(self.me(token,'me_key_revoke',id=made['id']).status_code,200); self.assertIsNone(store.token_auth(made['token'])[0])
  self.assertIn('read-only or write',self.me(token,'me_device_approve',user_code='ABCD-EFGH',mode='admin').json()['error'])
  self.assertEqual(self.me(token,'me_info',device_id=other['id']).json()['user'],user)   # the hub names the caller, whatever it sent
 def test_a_fresh_sign_in_comes_back_to_the_page_and_view_it_was_asked_on(self):
  """hub 1.53.0: the step-up popup says you come straight back to the page, so the page (and its #view) rides through the provider."""
  sub='fay-'+self.t; token=self.session(sub); user=self.person(sub)
  def back(nxt):
   with store.connect() as c: c.execute('UPDATE sso_sessions SET fresh_until=0 WHERE user=?',(user,))
   start,binding=self.start(token,stepup='1',**({'next':nxt} if nxt is not None else {}))
   r=self.callback(start,binding,self.idp.issue(start,sub,['hub-members'])); self.assertEqual(r.status_code,200,r.text); self.assertIn('Confirmed',r.text)
   return re.search(r'content="0;url=([^"]*)"',r.text).group(1)
  self.assertEqual(back('/ai/me#keys'),'https://hub.test/ai/me#keys'); self.assertEqual(self.me(token,'me_key_create',label='Now '+self.t).status_code,200)
  self.assertEqual(back('/ai/#project/abc/files'),'https://hub.test/ai/#project/abc/files')
  for bad in (None,'','//evil.test/x','https://evil.test/','/ai//evil.test','/ai/x"><script>','/ai/'+'x'*200):
   self.assertEqual(back(bad),'https://hub.test/ai/me',bad)   # anything else: the person's own page, as before
 def test_an_app_connected_through_team_sign_in_is_the_persons(self):
  sub='fay-'+self.t; self.session(sub); user=self.person(sub)
  self.admin('connector_window_open')
  client=self.http.post('/oauth/register',json=dict(client_name='Claude',redirect_uris=[CB])).json()
  verifier,challenge=pkce()
  page=self.http.get('/oauth/authorize',params=dict(response_type='code',client_id=client['client_id'],redirect_uri=CB,code_challenge=challenge,code_challenge_method='S256',state='xyz'))
  rid=page.text.split('data-req="')[1].split('"')[0]
  self.assertIn(f"sso-start?p={self.prov['id']}&amp;req={rid}",page.text)
  start,binding=self.start(req=rid)
  r=self.callback(start,binding,self.idp.issue(start,sub,['hub-members'])); self.assertEqual(r.status_code,302,r.text)
  q=urllib.parse.parse_qs(urllib.parse.urlsplit(r.headers['location']).query); self.assertEqual((q['state'],q['iss']),(['xyz'],[o.ISSUER]))
  self.assertTrue(r.headers['location'].startswith(CB))
  t=self.http.post('/oauth/token',data=dict(client_id=client['client_id'],grant_type='authorization_code',code=q['code'][0],redirect_uri=CB,code_verifier=verifier))
  self.assertEqual(t.status_code,200,t.text)
  with store.connect() as c: keys=[r[0] for r in c.execute("SELECT token FROM token_users WHERE user=? AND token LIKE 'oc\\_%' ESCAPE '\\'",(user,))]
  self.assertEqual(len(keys),1)
  token=self.session(sub); self.assertEqual([(k['id'],k['kind']) for k in self.me(token,'me_keys').json()['keys']],[(keys[0],'app')])
  self.assertIn(self.trail('sign_in')[0]['detail'].get('for',''),('','connecting an app'))
  self.assertEqual(self.me(token,'me_key_revoke',id=keys[0]).status_code,200)
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM tokens WHERE id=?',(keys[0],)).fetchone())
  page=self.http.get('/oauth/authorize',params=dict(response_type='code',client_id=client['client_id'],redirect_uri=CB,code_challenge=challenge,code_challenge_method='S256',state='xyz'))
  rid=page.text.split('data-req="')[1].split('"')[0]; start,binding=self.start(req=rid)
  r=self.callback(start,binding,self.idp.issue(start,sub,['hub-members'])); code=urllib.parse.parse_qs(urllib.parse.urlsplit(r.headers['location']).query)['code'][0]
  store.person_set(user,disabled=True)   # turned off between the approval and the app collecting its key
  t=self.http.post('/oauth/token',data=dict(client_id=client['client_id'],grant_type='authorization_code',code=code,redirect_uri=CB,code_verifier=verifier))
  self.assertEqual(t.status_code,400); self.assertIn('no longer on this hub',t.text)
 def test_the_stop_switch_and_a_paused_key_turn_people_away(self):
  sub='gus-'+self.t; token=self.session(sub); user=self.person(sub)
  [ps]=[t['id'] for t in store.tokens_list() if t.get('user')==user and t['id'].startswith('ps_')]
  store.agents_stop('pause','maintenance')
  r=self.me(token,'me_info'); self.assertEqual(r.status_code,403); self.assertIn('Guardrail',r.json()['error'])
  self.assertEqual(self.trail('request_refused')[0]['key'],ps)
  store.agents_resume(); self.assertEqual(self.me(token,'me_info').status_code,200)
  store.guardrail_key_set(ps,{'paused':True}); self.assertEqual(self.me(token,'me_info').status_code,403)
  store.guardrail_key_set(ps,{'paused':False}); self.assertEqual(self.me(token,'me_info').status_code,200)
  store.agents_stop('read_only'); self.assertEqual(self.me(token,'checkpoint',project_id=self.p,base_revision=1,summary='x',files={}).status_code,403)
  self.assertEqual(self.me(token,'me_info').status_code,200)   # reading still works
 def test_maintainers_decide_what_waits_only_when_the_owner_lets_them(self):
  sub='hal-'+self.t; token=self.session(sub,['hub-maint','proj-a-maint']); name=self.me(token,'me_info').json()['name']
  home=store.tokens_create('Home box '+self.t); writer=store.tokens_create('Writer '+self.t)
  store.home_set(self.p,home['id']); store.approval_rule_set('deploys','approve',project_id=self.p)
  try:
   save(self.p,{'a.txt':'b\n'},auth=writer['id'])
   mine=self.me(token,'me_approvals').json(); self.assertEqual((mine['allowed'],mine['waiting']),(False,[]))
   self.assertIn('Only the hub',self.me(token,'me_approval_decide',id='deploy:x',decision='approve').json()['error'])
   store.approval_rule_set('approvals_by','maintainers')
   mine=self.me(token,'me_approvals').json(); self.assertTrue(mine['allowed'],mine)
   [item]=[i for i in mine['waiting'] if i['project']==self.p]
   self.assertEqual(self.me(token,'me_info').json()['approvals']['count'],len(mine['waiting']))
   got=self.me(token,'me_approval_decide',id=item['id'],decision='approve',revision=item['revision']); self.assertEqual(got.status_code,200,got.text)
   [d]=[d for d in store.approvals_inbox()['decided'] if d['item']==item['id']]; self.assertEqual(d['decided_by'],name+' (maintainer)')
   self.assertIn('No such request',self.me(token,'me_approval_decide',id=item['id'],decision='approve',revision=item['revision']).json()['error'])
  finally:
   store.approval_rule_set('deploys','',project_id=self.p)
   with store.connect() as c: c.execute("UPDATE tasks SET status='done' WHERE project=? AND status='held'",(self.p,))
 def test_the_pieces_are_wired(self):
  self.assertGreaterEqual(tuple(map(int,self.server.VERSION.split('.'))),(1,44,0))
  self.assertTrue(sso_ops.PERSON_STEPUP<=set(sso_ops.PERSON)); self.assertTrue(sso_ops.PERSON_READS<=access.READ_OPS)
  self.assertFalse(set(sso_ops.PERSON)&set(operations.OPS)); self.assertFalse(set(sso_ops.PERSON)&set(operations.ADMIN))
  me=(ROOT/'static'/'me.html').read_text()
  for part in ('js/me.js','me.css'): self.assertIn(part,me)
  self.assertNotIn('<script>',me)   # the portal's Content-Security-Policy allows no inline script
  self.assertIn('sso.js',(ROOT/'static'/'js'/'people.js').read_text())
