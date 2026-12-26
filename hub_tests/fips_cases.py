"""FIPS mode (hub 1.281.0: hubstore/fips.py, docs/fips.md): what the hub says about its module, that it does not start in FIPS mode without one, values
and backups written in FIPS mode and opened out of it and the other way round, the password's move to PBKDF2, and what is refused in words.
The suite runs on the ordinary image, so most tests set only the mode; run it in the FIPS image too (docs/fips.md, Checking a change)."""
from hub_tests.fixtures import *  # noqa: F401,F403
import importlib.util, io, re, secrets, subprocess, types
from hubstore import compliance, fips, offsite_crypt, sealed, webpush
from hubweb import login_creds as lc

WEB={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
ACTIVE=dict(python='OpenSSL 3.5.10',package='OpenSSL 3.5.10',same=True,active=True,provider=fips.FIPS_PROVIDER,version='3.5.9',certificate='5586',until='2031-11-12',problems=[])
def mode(on): return unittest.mock.patch.object(fips,'enforced',return_value=on)
def run(code,**env):
 return subprocess.run([sys.executable,'-c',code],cwd=ROOT,capture_output=True,text=True,timeout=60,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1',**env})

class FipsModuleTests(unittest.TestCase):
 def test_the_state_says_what_the_process_uses_and_never_more(self):
  s=fips.module_state()
  self.assertTrue(s['python'].startswith('OpenSSL')); self.assertEqual(s['active'],not s['problems'])
  if s['active']: self.assertTrue(s['provider'] and s['version'] and s['same'])
  self.assertEqual(bool(s['certificate']),s['provider']==fips.FIPS_PROVIDER and s['version'] in fips.FIPS_CERTIFICATES)
  for word in ('compliant','certified'): self.assertNotIn(word,json.dumps(s))
 def test_another_vendors_build_of_the_same_version_is_not_called_validated(self):
  with unittest.mock.patch.object(fips,'_provider',return_value=('Some Linux - OpenSSL FIPS Provider','3.5.9',True)): self.assertEqual(fips.module_state()['certificate'],'')
  with unittest.mock.patch.object(fips,'_provider',return_value=(fips.FIPS_PROVIDER,'3.5.10',True)): self.assertEqual(fips.module_state()['certificate'],'')
  with unittest.mock.patch.object(fips,'_provider',return_value=(fips.FIPS_PROVIDER,'3.5.9',True)): self.assertEqual(fips.module_state()['certificate'],'5586')
  with unittest.mock.patch.object(fips,'_provider',return_value=(fips.FIPS_PROVIDER,'3.5.9',False)): self.assertFalse(fips.module_state()['active'])
 def test_a_hub_told_to_run_in_fips_mode_does_not_start_without_the_module(self):
  with tempfile.TemporaryDirectory() as d:
   data=str(Path(d)/'data'); r=run('import hubstore.settings; import secrets; print(len(secrets.token_hex(32)))',AI_HUB_FIPS='1',AI_DATA=data)
   if fips.module_state()['active']: self.assertEqual((r.returncode,r.stdout.strip()),(0,'64'),r.stderr)
   else:
    self.assertNotEqual(r.returncode,0); self.assertIn('does not run in FIPS mode',r.stderr); self.assertFalse(Path(data).exists())   # stopped before it touched its data
   self.assertEqual(run('import hubstore.settings',AI_HUB_FIPS='',AI_DATA=data).returncode,0)
 def test_the_modules_generator_serves_every_kind_of_secret(self):
  r=run('''import secrets, ssl
from hubstore import fips
calls=[]; real=ssl.RAND_bytes
ssl.RAND_bytes=lambda n: calls.append(n) or real(n)
fips._module_random()
got=[secrets.token_bytes(12),secrets.token_bytes(),secrets.token_hex(16),secrets.token_urlsafe(32),secrets.choice('ab'),secrets.randbelow(10),secrets.randbits(9)]
assert len(got[0])==12 and len(got[1])==32 and len(got[2])==32 and got[4] in 'ab' and 0<=got[5]<10 and 0<=got[6]<512, got
assert secrets.token_bytes(0)==b'' and len({secrets.token_hex(8) for _ in range(500)})==500
assert {secrets.randbelow(3) for _ in range(300)}=={0,1,2} and 0<=secrets.SystemRandom().random()<1
assert len(calls)>=800, len(calls)''')
  self.assertEqual(r.returncode,0,r.stderr)
 def test_the_module_derives_the_same_key(self):
  for args in ((b'k'*48,b'aihub-atrest-v1',b'data key',32),(b'\0\xff'*20,b'salt',b'info',64)):
   self.assertEqual(fips._module_hkdf(*args),HKDF_(*args))

def HKDF_(secret,salt,info,length):
 """RFC 5869 by hand, so the test does not compare a library with itself."""
 import hashlib, hmac
 prk=hmac.new(salt,secret,hashlib.sha256).digest(); out=t=b''
 for n in range(1,length//32+2): t=hmac.new(prk,t+info+bytes([n]),hashlib.sha256).digest(); out+=t
 return out[:length]

class FipsSealingTests(unittest.TestCase):
 def test_values_open_on_both_sides_and_only_as_they_were(self):
  key=secrets.token_bytes(32)
  with mode(False): old=fips.box_seal(key,b'value',b'purpose')
  with mode(True): new=fips.box_seal(key,b'value',b'purpose')
  self.assertFalse(old.startswith(fips.CCM_MARK)); self.assertTrue(new.startswith(fips.CCM_MARK))
  for on in (False,True):
   with mode(on):
    for text in (old,new):
     self.assertEqual(fips.box_open(key,text,b'purpose'),b'value')
     for bad in ((key,text,b'other'),(secrets.token_bytes(32),text,b'purpose'),(key,text[:-6]+('AAAAA=' if text.endswith('=') else 'AAAAAA'),b'purpose'),(key,text[:12],b'purpose')):
      with self.assertRaises(Exception): fips.box_open(*bad)
  with self.assertRaises(Exception): fips.box_open(key,new[len(fips.CCM_MARK):],b'purpose')   # one cipher's value never opens as the other's
 def test_sealed_and_encrypted_values_keep_their_prefix(self):
  with mode(True): s=sealed.seal('hook','webhook-secret:wh_f')
  self.assertTrue(s.startswith('sealed:v1:'+fips.CCM_MARK)); self.assertEqual(sealed.unseal(s,'webhook-secret:wh_f'),'hook'); self.assertFalse(sealed.sealed_ok(s,'webhook-secret:wh_g'))
  with mode(True): self.assertEqual(sealed.unseal(sealed.seal('again','p'),'p'),'again')
 def test_backups_open_on_both_sides(self):
  key=secrets.token_bytes(32)
  for size in (0,5,offsite_crypt.CHUNK,offsite_crypt.CHUNK*2+7):
   plain=os.urandom(size); made={}
   for on in (False,True):
    with unittest.mock.patch.object(offsite_crypt,'enforced',return_value=on):
     out=io.BytesIO(); offsite_crypt.encrypt_stream(io.BytesIO(plain),out,key); made[on]=out.getvalue()
   self.assertEqual((made[False][4],made[True][4]),(1,2)); self.assertEqual(len(made[False]),len(made[True]))
   for raw in made.values():
    back=io.BytesIO(); offsite_crypt.decrypt_stream(io.BytesIO(raw),back,key); self.assertEqual(back.getvalue(),plain)
   for broken in (made[True][:4]+b'\x01'+made[True][5:],made[True][:-1],made[True]+b'x'):
    with self.assertRaises(ValueError): offsite_crypt.decrypt_stream(io.BytesIO(broken),None,key)

class FipsPasswordTests(unittest.TestCase):
 PW='correct horse battery'
 def setUp(self):
  with store.connect() as c:
   self.rows=[tuple(r) for r in c.execute('SELECT * FROM login_secrets')]; c.execute('DELETE FROM login_secrets'); c.execute("DELETE FROM meta WHERE key='fips_prepare'")
  lc.clear_failures()
 def tearDown(self):
  with store.connect() as c:
   c.execute('DELETE FROM login_secrets'); c.execute("DELETE FROM meta WHERE key='fips_prepare'")
   for r in self.rows: c.execute('INSERT INTO login_secrets VALUES(?,?,?)',r)
  lc.clear_failures()
 def code(self,secret,ahead=0): return lc._totp_code(secret,int(time.time()//30)+ahead)
 def enroll(self):
  lc.password_set(self.PW); secret=lc.totp_begin()['secret']; lc.totp_confirm(self.code(secret,-1)); return secret
 @unittest.skipIf(fips.module_state()['active'],'the FIPS module has no scrypt to start from')
 def test_getting_ready_moves_the_password_at_the_next_right_sign_in_only(self):
  secret=self.enroll(); self.assertNotIn('kdf',lc._get('password')); self.assertEqual(fips.fips_status()['password'],'scrypt')
  self.assertTrue(lc.password_login(self.PW,self.code(secret))); self.assertNotIn('kdf',lc._get('password'))   # nobody asked: nothing changes
  s=fips.fips_prepare(on=True); self.assertTrue(s['preparing']); self.assertTrue(any('Get ready' in x for x in s['before']))
  self.assertFalse(lc.password_login('wrong horse battery',self.code(secret,1))); self.assertNotIn('kdf',lc._get('password'))
  self.assertTrue(lc.password_login(self.PW,self.code(secret,1)))
  row=lc._get('password'); self.assertEqual((row['kdf'],row['rounds']),('pbkdf2-sha256',600000)); self.assertNotIn(self.PW,json.dumps(row))
  s=fips.fips_status(); self.assertEqual((s['password'],[x for x in s['before'] if 'web token' not in x]),('pbkdf2',[]))   # the suite's web token is a short one
  self.assertTrue(lc._password_ok(self.PW)); self.assertFalse(lc._password_ok(self.PW+'x')); self.assertFalse(lc._password_ok(None))
  with mode(True): self.assertTrue(lc._password_ok(self.PW))
  fips.fips_prepare(on=False); self.assertTrue(lc._password_ok(self.PW))   # and it still signs in on an ordinary hub
 @unittest.skipIf(fips.module_state()['active'],'the FIPS module has no scrypt to start from')
 def test_a_password_changed_or_removed_meanwhile_stays_so(self):
  self.enroll(); was=lc._password_text(); fips.fips_prepare(on=True)
  lc.password_set('another long password'); lc._password_move(self.PW,was)
  self.assertTrue(lc._password_ok('another long password')); self.assertFalse(lc._password_ok(self.PW))
  lc.totp_remove(); lc._password_move(self.PW,was); self.assertIsNone(lc._get('password'))
 @unittest.skipIf(fips.module_state()['active'],'the FIPS module has no scrypt to start from')
 def test_a_password_kept_with_scrypt_does_not_open_in_fips_mode_and_never_errors(self):
  self.enroll()
  with mode(True), unittest.mock.patch.object(lc.hashlib,'scrypt',side_effect=ValueError('unsupported')): self.assertFalse(lc._password_ok(self.PW))
 def test_a_new_password_in_fips_mode(self):
  with mode(True), unittest.mock.patch.object(lc.hashlib,'scrypt',side_effect=ValueError('unsupported')):
   self.assertFalse(lc._password_ok(self.PW)); secret=self.enroll(); self.assertTrue(lc.password_login(self.PW,self.code(secret)))
  self.assertEqual(lc._get('password')['kdf'],'pbkdf2-sha256')

class FipsRefusalTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,raise_server_exceptions=False)
 def rpc(self,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=WEB)
 def test_what_has_no_approved_form_is_refused_in_words(self):
  with mode(True):
   with self.assertRaisesRegex(ValueError,'Web Push.*FIPS mode'): webpush.wp_encrypt(b'x','','')
   r=self.rpc('notify_push_add',subscription={}); self.assertEqual(r.status_code,400); self.assertIn('FIPS mode',r.json()['error'])
   device=store.tokens_create('fips-carry')['id']
   with self.assertRaisesRegex(ValueError,'X25519'): store.conversation_key_set(device,'A'*43)
   self.assertEqual(store.conversation_key_set(device,''),{'accepting':False})   # turning it off always works
  store.tokens_revoke(device)
 def test_a_phone_is_left_out_without_being_paused(self):
  from hubstore import notify_send as ns
  with store.connect() as c: c.execute("INSERT INTO notify_targets(id,kind,name,endpoint,keys,events,enabled,created) VALUES('nt_fips','push','Phone','https://push.example/f','{}','[\"alerts\"]',1,1)")
  try:
   with unittest.mock.patch.object(ns,'enforced',return_value=True), unittest.mock.patch.object(ns,'_nt_post',side_effect=AssertionError('sent')):
    out=ns.notify_deliver(ns._nt_message('test','t','b'),only='nt_fips',force=True)
   self.assertEqual((out[0]['ok'],'FIPS mode' in out[0]['error']),(False,True))
   with store.connect() as c: self.assertEqual(tuple(c.execute("SELECT enabled,failures,last_error FROM notify_targets WHERE id='nt_fips'").fetchone()),(1,0,''))
   self.assertTrue(any('Web Push' in x for x in fips.fips_status()['stops']))
  finally:
   with store.connect() as c: c.execute("DELETE FROM notify_targets WHERE id='nt_fips'")
 def test_the_operations_are_the_portals_and_an_auditor_only_reads(self):
  from hubstore import admins
  from hubweb import operations, portal_login
  self.assertTrue({'fips_status','fips_prepare'}<=set(operations.ADMIN)); self.assertIn('fips_prepare',portal_login.STEPUP); self.assertNotIn('fips_status',portal_login.STEPUP)
  self.assertIn('fips_status',operations.UNAUDITED); self.assertNotIn('fips_prepare',operations.UNAUDITED)
  self.assertTrue(admins.admin_may('auditor','fips_status')); self.assertFalse(admins.admin_may('auditor','fips_prepare')); self.assertFalse(admins.admin_may('security','fips_prepare'))
  s=self.rpc('fips_status').json(); self.assertEqual(s['mode'],'on' if fips.enforced() else 'off'); self.assertNotIn('hash',json.dumps(s)); self.assertEqual(self.rpc('fips_prepare',on='yes').status_code,400)
 def test_the_compliance_report_claims_only_what_is_so(self):
  x=types.SimpleNamespace(c=None,now=time.time())
  with unittest.mock.patch.object(fips,'module_state',return_value=dict(ACTIVE,active=False,problems=['x'])): self.assertEqual(compliance._ck_fips(x)['status'],'gap')
  with unittest.mock.patch.object(fips,'module_state',return_value=ACTIVE), mode(False): self.assertEqual(compliance._ck_fips(x)['status'],'gap')   # a module alone is not FIPS mode
  with unittest.mock.patch.object(fips,'module_state',return_value=ACTIVE), mode(True):
   r=compliance._ck_fips(x); text=' '.join(r['evidence']); self.assertEqual(r['status'],'partial'); self.assertIn('#5586',text); self.assertIn('Not seen by the hub',text)
  with unittest.mock.patch.object(fips,'module_state',return_value=dict(ACTIVE,certificate='',version='3.5.10')), mode(True): self.assertIn('not one of the validated modules',' '.join(compliance._ck_fips(x)['evidence']))
 def test_the_panel_and_the_image_name_what_the_code_uses(self):
  js=(ROOT/'static'/'js'/'encryption.js').read_text()
  for op in ('fips_status','fips_prepare'): self.assertIn(f"'{op}'",js)
  self.assertNotIn('compliant',js.split('function encryptionFips')[1].split('\nfunction ')[0]); self.assertNotIn('innerHTML',js)
  image=(ROOT/'deploy'/'fips'/'Dockerfile').read_text(); version=re.search(r'OPENSSL_FIPS_VERSION=([\d.]+)',image).group(1)
  self.assertIn(version,fips.FIPS_CERTIFICATES); self.assertIn('AI_HUB_FIPS=1',image); self.assertIn('--no-binary cryptography',image); self.assertRegex(image,r'sha256:[0-9a-f]{64}')
  conf=(ROOT/'deploy'/'fips'/'openssl-fips.cnf').read_text(); self.assertIn('default_properties = fips=yes',conf); self.assertNotIn('default = default_sect',conf)
  for part in ('Dockerfile','openssl-fips.cnf','compose.yaml'): self.assertIn(part,(ROOT/'docs'/'fips.md').read_text())
 def test_the_packaged_gateway_does_https_only_when_told(self):
  folder=ROOT/'release'/'template'/'deploy'
  if not folder.is_dir(): folder=ROOT/'deploy'   # in a built package the template lies over the source
  spec=importlib.util.spec_from_file_location('gateway_init',folder/'init.py'); init=importlib.util.module_from_spec(spec); spec.loader.exec_module(init)
  text=(folder/'nginx.conf.template').read_text(); plain=init.gateway_conf(text,'/ai',''); tls=init.gateway_conf(text,'/ai','172.18.0.0/16',tls=True)
  self.assertIn('listen 8080;',plain); self.assertNotIn('ssl',plain); self.assertNotIn('X-Forwarded-Proto',plain)
  self.assertNotIn('8080;',tls); self.assertIn('listen 8443 ssl;',tls); self.assertIn('set_real_ip_from 172.18.0.0/16;',tls)
  self.assertEqual(tls.count('X-Forwarded-Proto https;'),tls.count('X-Real-IP $remote_addr;')); self.assertNotRegex(tls,'CHACHA|X25519|TLSv1.1|TLSv1;')
