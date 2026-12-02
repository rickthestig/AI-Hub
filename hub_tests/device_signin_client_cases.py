"""Device sign-in, the computer's side (client/aihub.py setup, aihub-1.13), against the hub's real endpoints. See device_signin_cases.py."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import contextlib, io
import store
__all__=['DeviceSignInClient']
class DeviceSignInClient(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self):
  with store.connect() as c: c.execute('DELETE FROM device_requests')
  self.cfg=Path(tempfile.mkdtemp())/'config.json'
  for name,value in (('CONFIG',self.cfg),('_signin_post',self.post)):
   p=unittest.mock.patch.object(client,name,value); p.start(); self.addCleanup(p.stop)
  p=unittest.mock.patch.object(client,'machine_id',lambda: 'test-machine'); p.start(); self.addCleanup(p.stop)
  self.missing=False
 def post(self,url,path,body):
  if self.missing: return 404,{'detail':'Not Found'}
  r=self.http.post('/oauth/device/'+path,json=body,headers={'X-Real-IP':'10.5.'+tag()[:2]}); return r.status_code,r.json()
 def test_setup_shows_a_code_and_collects_the_key_once_approved(self):
  shown=[]
  def approve(seconds):   # the owner approves while the computer waits
   code=[l.strip() for l in out.getvalue().splitlines() if l.startswith('    ')][0]; shown.append(code)
   self.assertEqual(self.http.post('/api/rpc',json={'op':'device_code_approve','args':{'user_code':code}},headers=self.web).status_code,200)
   with store.connect() as c: c.execute('UPDATE device_requests SET last_poll=NULL')
  out=io.StringIO()
  with unittest.mock.patch.object(client.time,'sleep',approve), contextlib.redirect_stdout(out): got=client.device_signin('https://hub.test/ai')
  self.assertTrue(got['access_token'].startswith('aih_')); self.assertTrue(shown)
  self.assertIn('pc-'+client.fingerprint()[:12],out.getvalue()); self.assertIn('https://hub.test/ai/',out.getvalue())
  row=[t for t in store.tokens_list() if t['id']==got['device_id']][0]; self.assertEqual(row['fingerprint'],client.fingerprint()[:12])
 def test_a_denied_code_stops_setup(self):
  def deny(seconds):
   with store.connect() as c: c.execute("UPDATE device_requests SET state='denied'")
  with unittest.mock.patch.object(client.time,'sleep',deny), contextlib.redirect_stdout(io.StringIO()):
   with self.assertRaisesRegex(RuntimeError,'denied'): client.device_signin('https://hub.test/ai')
 def test_an_older_hub_falls_back_to_a_pasted_key(self):
  self.missing=True
  self.assertIsNone(client.device_signin('https://hub.test/ai'))
 def test_setup_with_a_key_file_keeps_this_computers_signature_seed(self):
  # Without an operating-system id, machine_id() keeps a random seed in the config file: setup with a key from the portal must keep it too,
  # or the computer's signature changes and its keys stop matching it.
  key=self.cfg.with_name('KEY.txt'); key.write_text('aih_'+'k'*40+'\n',encoding='utf-8')
  def setup():
   with unittest.mock.patch.object(sys,'argv',['aihub.py','setup','--url','https://hub.test/ai','--key-file',str(key)]), \
        unittest.mock.patch.object(client,'enroll',lambda agent='': None), contextlib.redirect_stdout(io.StringIO()): client.main()
   return client.load(self.cfg)
  client.save(self.cfg,{'url':'https://old.test/ai','token':'aih_old','device_seed':'seed-1'})
  self.assertEqual(setup(),{'url':'https://hub.test/ai','token':'aih_'+'k'*40,'device_seed':'seed-1'})
  self.cfg.unlink(); self.assertEqual(setup(),{'url':'https://hub.test/ai','token':'aih_'+'k'*40})   # a first setup has no seed to keep yet
