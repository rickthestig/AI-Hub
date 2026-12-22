"""First-run setup (hubweb/first_run.py): on a hub with no proxy login, creating the owner's sign-in comes first and needs the setup code."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import secrets
import store
from hubweb import first_run, login_creds as lc, portal_login as portal
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
__all__=['FirstRunSetup']
CODE='ABCDE-FGHJK-MNPQR-STUVW'
def b64u(b): return base64.urlsafe_b64encode(b).rstrip(b'=').decode()
class FirstRunSetup(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def setUp(self):
  with store.connect() as c:
   for t in ('login_secrets','login_passkeys','login_failures','login_ip_failures','portal_sessions','oauth_requests'): c.execute(f'DELETE FROM {t}')
  self.file=Path(tempfile.mkdtemp())/'setup-code'; self.file.write_text(CODE+'\n')
  patcher=unittest.mock.patch.dict(os.environ,{'AI_SETUP_CODE_FILE':str(self.file)}); patcher.start(); self.addCleanup(patcher.stop)
 def step(self,name,ip='10.0.0.1',origin=None,**body):
  return self.http.post('/oauth/setup/'+name,json=body,headers={'Origin':origin or lc.ORIGIN,'X-Real-IP':ip})
 def finish_with_password(self):
  t=self.step('password',code=CODE,password='correct horse battery'); self.assertEqual(t.status_code,200,t.text); self.assertTrue(t.json()['uri'].startswith('otpauth://totp/'))
  self.assertTrue(first_run.is_open())   # a password without a confirmed authenticator is not a sign-in yet
  r=self.step('totp',code=CODE,totp=lc._totp_code(t.json()['secret'],int(time.time()//30))); self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_without_a_setup_code_file_there_is_no_setup(self):
  self.file.unlink()
  self.assertFalse(first_run.enabled()); self.assertEqual(self.step('check',code=CODE).status_code,403)
  self.assertNotIn('setup/app.js',self.http.get('/oauth/setup').text)
  self.assertNotIn('oauth/setup',self.http.get('/').text)   # the SWAG install: the proxy decides, exactly as before
 def test_an_anonymous_browser_goes_to_setup_which_needs_the_code(self):
  r=self.http.get('/'); self.assertEqual(r.status_code,401); self.assertIn('/ai/oauth/setup',r.text)
  page=self.http.get('/oauth/setup'); self.assertEqual(page.status_code,200); self.assertIn('setup/app.js',page.text); self.assertIn("script-src 'self'",page.headers['content-security-policy'])
  self.assertEqual(self.http.get('/oauth/setup/app.js').headers['content-type'].split(';')[0],'text/javascript')
  self.assertIn('href="setup"',self.http.get('/oauth/portal').text)
  self.assertEqual(self.step('check',code='WRONG-CODE-0000-0000').status_code,403)
  self.assertEqual(self.step('check',code=' abcde fghjk mnpqr stuvw ').status_code,200)   # case, spaces and dashes do not matter
  self.assertEqual(self.step('passkey_options').status_code,403)   # every step needs the code, not only the first
  self.assertEqual(self.step('check',origin='https://evil.test',code=CODE).status_code,403)
  self.assertEqual(self.step('nonsense',code=CODE).status_code,400); self.assertEqual(self.step('password',code=CODE).status_code,400)
  self.assertTrue(any('First-run setup is open' in w for w in self.server.hub_status()['warnings']))
 def test_a_password_and_authenticator_finish_setup_and_close_it(self):
  out=self.finish_with_password(); self.assertTrue(out['done']); self.assertEqual(out['redirect'],lc.ORIGIN+'/ai/oauth/portal?next=/ai/')
  self.assertTrue(portal.required()); self.assertFalse(first_run.is_open())
  self.assertEqual(self.step('check',code=CODE).status_code,403); self.assertEqual(self.step('password',code=CODE,password='another long password').status_code,403)
  self.assertNotIn('setup/app.js',self.http.get('/oauth/setup').text)
  r=self.http.get('/'); self.assertEqual(r.status_code,401); self.assertIn('/ai/oauth/portal',r.text); self.assertNotIn('oauth/setup',r.text)
  self.assertNotIn('Portal sign-in is off',' '.join(self.server.hub_status().get('warnings',[])))
 def test_a_passkey_finishes_setup(self):
  o=self.step('passkey_options',code=CODE).json(); key=ec.generate_private_key(ec.SECP256R1())
  spki=key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
  cd=json.dumps(dict(type='webauthn.create',challenge=o['challenge'],origin=lc.ORIGIN)).encode()
  r=self.step('passkey_add',code=CODE,label='Laptop',credential_id=b64u(secrets.token_bytes(16)),client_data_json=b64u(cd),public_key=b64u(spki))
  self.assertEqual(r.status_code,200,r.text); self.assertTrue(r.json()['done']); self.assertTrue(lc.methods()['passkey']); self.assertTrue(portal.required())
 def passkey(self,label='Laptop',**extra):
  o=self.step('passkey_options',code=CODE,**extra).json(); key=ec.generate_private_key(ec.SECP256R1())
  spki=key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
  cd=json.dumps(dict(type='webauthn.create',challenge=o['challenge'],origin=lc.ORIGIN)).encode()
  return self.step('passkey_add',code=CODE,label=label,credential_id=b64u(secrets.token_bytes(16)),client_data_json=b64u(cd),public_key=b64u(spki),**extra)
 def test_the_account_is_set_up_whole_before_setup_closes(self):   # 1.115.0
  first=self.passkey(); self.assertEqual(first.status_code,200,first.text); out=first.json()
  more=out['more']; self.assertEqual(out['have'],dict(passkeys=1,password=False)); self.assertFalse(first_run.is_open())
  self.assertEqual(self.step('check',code=CODE).status_code,403)   # closed to everyone else, as before
  self.assertEqual(self.step('check',code=CODE,more='x'*43).status_code,403)   # a made-up token is nothing
  self.assertEqual(self.step('check',code='WRONG-CODE-0000-0000',more=more).status_code,403)   # the code is still needed
  self.assertEqual(self.step('backup_begin',code=CODE,more=more,size=10).status_code,403)   # only ways in, nothing else
  self.assertEqual(self.step('look',code=CODE,more=more,look='classic').status_code,403)
  ok=self.step('check',code=CODE,more=more); self.assertEqual(ok.status_code,200); self.assertTrue(ok.json()['more'])
  self.assertIn(lc.passkey_allowed()[0],self.step('passkey_options',code=CODE,more=more).json()['exclude'])
  second=self.passkey('Phone',more=more); self.assertEqual(second.status_code,200,second.text)
  self.assertEqual(second.json()['more'],more); self.assertEqual(second.json()['have']['passkeys'],2)
  t=self.step('password',code=CODE,more=more,password='correct horse battery'); self.assertEqual(t.status_code,200,t.text)
  r=self.step('totp',code=CODE,more=more,totp=lc._totp_code(t.json()['secret'],int(time.time()//30))); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(r.json()['have'],dict(passkeys=2,password=True)); self.assertEqual(lc.methods(),dict(password=True,passkey=True))
  self.assertEqual(self.step('password',code=CODE,more=more,password='another long password').status_code,400)   # never replaced from setup
  self.assertIsNone(lc._get('setup_more').get('token'))   # only its SHA-256 is kept
  done=self.step('finish',code=CODE,more=more); self.assertEqual(done.status_code,200,done.text); self.assertTrue(done.json()['finished'])
  self.assertNotIn('more',done.json()); self.assertIsNone(lc._get('setup_more'))
  self.assertEqual(self.step('passkey_options',code=CODE,more=more).status_code,403)   # finished: Settings from now on
 def test_the_time_to_add_more_runs_out(self):
  more=self.finish_with_password()['more']
  row=lc._get('setup_more'); row['until']=time.time()-1; lc._put('setup_more',row)
  self.assertEqual(self.step('passkey_options',code=CODE,more=more).status_code,403)
  self.assertEqual(self.step('finish',code=CODE).status_code,403)
 def test_the_account_page_says_which_way_in_is_missing(self):
  from hubstore import accounts
  self.assertEqual(accounts._acc_sign_in()['missing'],[])   # none at all: a proxy login guards it, nothing to say
  self.finish_with_password(); s=accounts._acc_sign_in()
  self.assertEqual((s['passkeys'],s['password'],s['missing']),(0,True,['passkey']))
 def test_wrong_codes_lock_out_that_address_only(self):
  for _ in range(5): self.assertEqual(self.step('check',ip='6.6.6.6',code='WRONG').status_code,403)
  self.assertEqual(self.step('check',ip='6.6.6.6',code=CODE).status_code,429)   # even the right code, while locked
  self.assertEqual(self.step('check',ip='10.0.0.1',code=CODE).status_code,200)
 def test_sign_in_stays_on_and_an_older_install_turns_it_on_at_start(self):
  self.file.unlink(); self.admin_password()   # enrolled while the hub still sat behind a proxy login
  self.file.write_text(CODE); self.assertFalse(portal.required())
  self.assertEqual(first_run.on_start(),['Portal sign-in turned on: this hub has no other login.']); self.assertTrue(portal.required())
  with self.assertRaises(ValueError): portal.set_required(False,_session_fresh=True)
  self.assertTrue(portal.status()['fixed']); self.assertEqual(first_run.on_start(),[])
 def test_resetting_the_factors_reopens_setup(self):
  self.finish_with_password(); from hubweb import recover
  self.assertEqual(recover.main(['--reset-factors']),0); self.assertTrue(first_run.is_open()); self.assertEqual(self.step('check',code=CODE).status_code,200)
  self.assertIn('First-run setup is open',first_run.on_start()[0])
 def admin_password(self):
  for op,args in (('login_password_set',dict(password='correct horse battery')),('login_totp_begin',{})):
   r=self.http.post('/api/rpc',json=dict(op=op,args=args),headers=self.web); self.assertEqual(r.status_code,200,r.text)
  self.http.post('/api/rpc',json=dict(op='login_totp_confirm',args=dict(code=lc._totp_code(r.json()['secret'],int(time.time()//30)))),headers=self.web)
  self.assertTrue(lc.methods()['password'])
