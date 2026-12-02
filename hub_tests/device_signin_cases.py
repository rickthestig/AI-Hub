"""Device sign-in (hubweb/device_signin.py, hub 1.18): a new computer asks for its own key, the owner approves its short code in the portal."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubweb import device_signin as ds, portal_login
__all__=['DeviceSignIn']
FP='ab'*32
def info(name='laptop'): return {'hostname':name,'platform':'Linux-6.1','client':'aihub-1.13'}
class DeviceSignIn(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self):
  with store.connect() as c: c.execute('DELETE FROM device_requests')
 def ask(self,name='laptop',fp=FP,ip=None,**headers):
  return self.http.post('/oauth/device/code',json={'info':info(name),'fingerprint':fp},headers={'X-Real-IP':ip or '10.1.'+tag()[:2],**headers})
 def poll(self,code,fp=FP): return self.http.post('/oauth/device/token',json={'device_code':code,'fingerprint':fp})
 def admin(self,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=self.web)
 def ready(self):   # skip the poll interval instead of sleeping
  with store.connect() as c: c.execute('UPDATE device_requests SET last_poll=NULL')
 def test_a_computer_gets_its_own_key_bound_to_its_signature(self):
  r=self.ask('desk-'+tag()); self.assertEqual(r.status_code,200,r.text); start=r.json()
  self.assertRegex(start['user_code'],'^[BCDFGHJKLMNPQRSTVWXZ]{4}-[BCDFGHJKLMNPQRSTVWXZ]{4}$'); self.assertEqual(start['interval'],5); self.assertEqual(start['expires_in'],600)
  self.assertEqual(start['verification_uri'],'https://hub.test/ai/'); self.assertEqual(r.headers['cache-control'],'no-store')
  p=self.poll(start['device_code']); self.assertEqual((p.status_code,p.json()['error']),(400,'authorization_pending'))
  self.assertEqual(self.poll(start['device_code']).json()['error'],'slow_down')   # too soon: RFC 8628 asks the computer to slow down
  seen=self.admin('device_code_lookup',user_code=start['user_code'].lower().replace('-',' '))   # case, spaces and dashes do not matter
  self.assertEqual(seen.status_code,200,seen.text); seen=seen.json(); self.assertEqual(seen['computer'],'pc-'+FP[:12]); self.assertEqual(seen['platform'],'Linux-6.1')
  ok=self.admin('device_code_approve',user_code=start['user_code']); self.assertEqual(ok.status_code,200,ok.text); self.assertEqual(ok.json()['mode'],'write')
  self.assertEqual(ok.json()['id'],'pc-'+FP[:12])   # the result names the computer it approved
  self.ready(); key=self.poll(start['device_code']); self.assertEqual(key.status_code,200,key.text); key=key.json()
  self.assertTrue(key['access_token'].startswith('aih_')); self.assertEqual(key['label'],seen['name']); self.assertEqual(key['mode'],'write')
  row=[t for t in store.tokens_list() if t['id']==key['device_id']][0]
  self.assertEqual((row['bound'],row['read_only'],row['can_publish'],row['computer']),(True,False,False,'pc-'+FP[:12]))   # write: syncs, cannot publish skills
  mine={'Authorization':'Bearer '+key['access_token'],'X-AIHub-Fingerprint':FP}
  self.assertEqual(self.http.post('/api/rpc',json={'op':'list_projects','args':{}},headers=mine).status_code,200)
  self.assertEqual(self.http.post('/api/rpc',json={'op':'list_projects','args':{}},headers={**mine,'X-AIHub-Fingerprint':'cd'*32}).status_code,403)
  self.ready(); again=self.poll(start['device_code']); self.assertEqual((again.status_code,again.json()['error']),(400,'invalid_grant'))   # the key is handed out once
  self.assertEqual(self.admin('device_code_approve',user_code=start['user_code']).status_code,400)   # and the code is spent
 def test_name_and_permission_are_the_approvers_choice(self):
  start=self.ask().json()
  self.assertEqual(self.admin('device_code_approve',user_code=start['user_code'],mode='admin').status_code,400)
  self.assertEqual(self.admin('device_code_approve',user_code=start['user_code'],name='  Work   laptop ',mode='read-only').status_code,200)
  key=self.poll(start['device_code']).json(); row=[t for t in store.tokens_list() if t['id']==key['device_id']][0]
  self.assertEqual((row['label'],row['read_only']),('Work laptop',True))
  audit=[a for a in store.audit_list() if a['operation']=='device_code_approve'][0]; self.assertIn('Work',audit['target'])
 def test_denied_expired_and_borrowed_codes_get_nothing(self):
  denied=self.ask().json(); no=self.admin('device_code_deny',user_code=denied['user_code']); self.assertEqual(no.status_code,200,no.text)
  self.assertEqual(no.json()['id'],'pc-'+FP[:12])   # the result names the computer it refused, and so does the audit log
  self.assertEqual([a for a in store.audit_list() if a['operation']=='device_code_deny'][0]['target'],'pc-'+FP[:12])
  self.assertEqual(self.poll(denied['device_code']).json()['error'],'access_denied')
  borrowed=self.ask().json(); r=self.poll(borrowed['device_code'],fp='cd'*32); self.assertEqual(r.json()['error'],'access_denied')   # another computer polled
  self.assertEqual(self.admin('device_code_approve',user_code=borrowed['user_code']).status_code,400)   # that request is dead
  late=self.ask().json()
  with store.connect() as c: c.execute('UPDATE device_requests SET expires=? WHERE state=?',(time.time()-1,'pending'))
  self.assertEqual(self.poll(late['device_code']).json()['error'],'expired_token'); self.assertEqual(self.admin('device_code_lookup',user_code=late['user_code']).status_code,400)
  self.assertEqual(self.poll('made-up').json()['error'],'invalid_grant')
 def test_bad_requests_and_other_sites_are_refused(self):
  self.assertEqual(self.ask(fp='not-a-hash').status_code,400)
  self.assertEqual(self.http.post('/oauth/device/code',json={'info':{'platform':'x'},'fingerprint':FP}).status_code,400)   # no name
  self.assertEqual(self.http.post('/oauth/device/code',json={'info':{'hostname':'x'*300},'fingerprint':FP}).status_code,400)
  self.assertEqual(self.ask(Origin='https://evil.example').status_code,403)   # a web page elsewhere cannot start one in a visitor's browser
  start=self.ask().json()
  self.assertEqual(self.http.post('/api/rpc',json={'op':'device_code_approve','args':{'user_code':start['user_code']}}).status_code,401)   # approving is the portal's
  device=store.tokens_create('dev-'+tag())['token']
  r=self.http.post('/api/rpc',json={'op':'device_code_approve','args':{'user_code':start['user_code']}},headers={'Authorization':'Bearer '+device})
  self.assertEqual(r.status_code,400); self.assertIn('Unknown operation',r.text)   # and never a device key's
 def test_codes_are_stored_only_as_hashes_and_the_portal_never_lists_them(self):
  start=self.ask().json()
  with store.connect() as c: dump=json.dumps([list(r) for r in c.execute('SELECT * FROM device_requests')])
  code=start['user_code'].replace('-','')
  for secret in (start['device_code'],code,start['user_code']): self.assertNotIn(secret,dump)
  waiting=self.admin('device_codes_waiting'); self.assertEqual(waiting.status_code,200); self.assertEqual(len(waiting.json()),1)
  self.assertNotIn(code,waiting.text); self.assertNotIn(start['device_code'],waiting.text)
  self.admin('device_code_approve',user_code=start['user_code'])
  self.assertFalse(any(code in json.dumps(a) for a in store.audit_list()))
 def test_approving_needs_a_fresh_sign_in_and_reading_does_not(self):
  self.assertIn('device_code_approve',portal_login.STEPUP)   # server.py answers 403 stepup for a session older than five minutes
  self.assertNotIn('device_code_lookup',portal_login.STEPUP); self.assertNotIn('device_code_deny',portal_login.STEPUP)
 def test_requests_are_limited_per_address_and_overall(self):
  for _ in range(ds.PER_ADDRESS): self.assertEqual(self.ask(ip='10.9.9.9').status_code,200)
  r=self.ask(ip='10.9.9.9'); self.assertEqual(r.status_code,429); self.assertEqual(r.json()['error'],'temporarily_unavailable')
  self.assertEqual(self.ask(ip='10.9.9.8').status_code,200)
  for n in range(ds.MAX_LIVE): self.ask(ip=f'10.8.{n}.1')
  self.assertEqual(self.ask(ip='10.7.7.7').status_code,429)
  with store.connect() as c: c.execute('UPDATE device_requests SET expires=?',(time.time()-1,))
  self.assertEqual(self.ask(ip='10.9.9.9').status_code,200)   # expired requests stop counting
 def test_the_waiting_computer_lists_the_keys_it_already_has(self):
  old=self.ask().json(); self.admin('device_code_approve',user_code=old['user_code'],name='first key'); self.poll(old['device_code'])
  second=self.ask().json(); seen=self.admin('device_code_lookup',user_code=second['user_code']).json()
  self.assertIn('first key',[k['label'] for k in seen['keys']])
