"""Encryption at rest and in transit (hub 1.102.0: hubstore/atrest.py, hubweb/transport.py, docs/encryption.md): the data key and its two
wrappings, the kept secrets encrypted and opened, on and off, a replaced web token and the recovery key, encrypted backups, the deploy
backups' stream, plain HTTP and HSTS."""
from hub_tests.fixtures import *  # noqa: F401,F403
import io, shutil, subprocess
from hubstore import atrest, offsite_crypt
from hubweb import transport

WEB={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}

class AtRestTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app,raise_server_exceptions=False)
 def setUp(self):
  with store.connect() as c:
   self.kept={k:(c.execute('SELECT value FROM meta WHERE key=?',(k,)).fetchone() or [None])[0] for k in ('atrest','offsite_key_saved')}
   c.execute("INSERT INTO meta VALUES('offsite_key_saved','1') ON CONFLICT(key) DO UPDATE SET value=excluded.value")
  self.token=Path(os.environ['WEB_TOKEN_FILE']); self.token_text=self.token.read_text()
  store.atrest_set(on=True,backups=True,plain_http='warn',hsts=False)
  with store.connect() as c: atrest._ensure_key(c); self.slots=[tuple(r) for r in c.execute('SELECT * FROM atrest_keys')]
 def tearDown(self):
  if self.token.read_text()!=self.token_text: self.token.write_text(self.token_text)
  with store.connect() as c:   # a test that unlocked with a new token wrapped the data key again: put the suite's wrapping back
   c.execute('DELETE FROM atrest_keys')
   for r in self.slots: c.execute(f"INSERT INTO atrest_keys VALUES({','.join('?'*len(r))})",r)
  atrest._forget()
  with store.connect() as c:
   for k,v in self.kept.items():
    if v is None: c.execute('DELETE FROM meta WHERE key=?',(k,))
    else: c.execute('INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(k,v))
   c.execute('DELETE FROM transport_seen')
  atrest._SEEN.clear(); atrest._transport_forget()
 def rpc(self,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=WEB)

 def test_values_are_encrypted_bound_to_their_purpose_and_plain_ones_still_read(self):
  stored=store.atrest_put('s3cret-value','test-purpose')
  self.assertTrue(stored.startswith('enc:v1:')); self.assertNotIn('s3cret',stored)
  self.assertEqual(store.atrest_get(stored,'test-purpose'),'s3cret-value')
  self.assertEqual(store.atrest_put(stored,'test-purpose'),stored)   # already encrypted: kept as it is
  with self.assertRaises(store.AtRestLocked): store.atrest_get(stored,'another-purpose')
  self.assertEqual(store.atrest_get('plain from 1.98','x'),'plain from 1.98'); self.assertEqual(store.atrest_put('','x'),'')
  with store.connect() as c:
   rows={r['slot']:r for r in c.execute('SELECT * FROM atrest_keys')}
  self.assertEqual(set(rows),{'token','recovery'}); self.assertEqual(rows['token']['kid'],rows['recovery']['kid'])
  # Read by another process: closing the file here would drop the locks SQLite holds on it for this whole process, and the next test that starts
  # a second hub process on this database (event_rules_cases.py does) would damage it.
  if not store.PG: self.assertEqual(subprocess.run([sys.executable,'-c',"import sys; sys.exit(b'web-secret' in open(sys.argv[1],'rb').read())",str(Path(os.environ['AI_DATA'],'hub.sqlite3'))]).returncode,0)

 def test_turning_it_on_needs_the_recovery_key_written_down_and_off_decrypts_everything(self):
  store.atrest_set(on=False)
  def vapid():
   with store.connect() as c: return json.loads(c.execute("SELECT value FROM meta WHERE key='notify_vapid'").fetchone()[0])
  store.notify_settings(); plain=vapid()['secret']   # the push sender key, made on first use
  self.assertFalse(plain.startswith('enc:'))
  with store.connect() as c: c.execute("DELETE FROM meta WHERE key='offsite_key_saved'")
  with self.assertRaises(ValueError) as e: store.atrest_set(on=True)
  self.assertIn('recovery key',str(e.exception))
  with store.connect() as c: c.execute("INSERT INTO meta VALUES('offsite_key_saved','1')")
  out=store.atrest_set(on=True); self.assertTrue(out['on']); self.assertGreaterEqual(out['changed'],1)
  kept=vapid(); self.assertTrue(kept['secret'].startswith('enc:v1:')); self.assertEqual(store._nt_vapid_secret(kept),plain)
  with store.connect() as c: self.assertTrue(c.execute("SELECT value FROM meta WHERE key='offsite_key'").fetchone()[0].startswith('enc:v1:'))
  status=store.atrest_status(); self.assertGreaterEqual(status['secrets']['encrypted'],2); self.assertEqual(status['secrets']['plain'],0)
  self.assertNotIn(plain,json.dumps(status))
  store.atrest_set(on=False)
  self.assertEqual(vapid()['secret'],plain)
  with store.connect() as c: self.assertFalse(c.execute("SELECT value FROM meta WHERE key='offsite_key'").fetchone()[0].startswith('enc:'))

 def test_the_authenticator_secret_is_kept_encrypted_and_still_signs_in(self):
  from hubweb import login_creds
  with store.connect() as c: saved=c.execute("SELECT data FROM login_secrets WHERE kind='totp'").fetchone()
  try:
   begun=login_creds.totp_begin()
   with store.connect() as c: data=json.loads(c.execute("SELECT data FROM login_secrets WHERE kind='totp'").fetchone()[0])
   self.assertTrue(data['secret'].startswith('enc:v1:')); self.assertNotIn(begun['secret'],json.dumps(data))
   self.assertTrue(login_creds._totp_take(login_creds._totp_code(begun['secret'],int(time.time()//30)),activate=True,burn=False))
  finally:
   with store.connect() as c:
    c.execute("DELETE FROM login_secrets WHERE kind='totp'")
    if saved: c.execute("INSERT INTO login_secrets(kind,data,updated) VALUES('totp',?,?)",(saved[0],time.time()))

 def test_a_replaced_web_token_locks_the_values_until_the_recovery_key_unlocks_them(self):
  stored=store.atrest_put('kept-'+tag(),'test-purpose'); words=store.atrest_get(stored,'test-purpose')
  recovery=store.atrest_recovery_key()['recovery_key']
  self.token.write_text('a-new-and-longer-web-token-'+tag())
  with self.assertRaises(store.AtRestLocked): store.atrest_get(stored,'test-purpose')
  with store.connect() as c: slot=c.execute("SELECT * FROM atrest_keys WHERE slot='token'").fetchone()
  self.assertEqual(store.atrest_put('new value','test-purpose'),'new value')   # kept plain and the hub keeps working; no second data key is made
  with store.connect() as c: self.assertEqual(tuple(c.execute("SELECT * FROM atrest_keys WHERE slot='token'").fetchone()),tuple(slot))
  status=store.atrest_status(); self.assertFalse(status['data_key']['opens'])
  self.assertIn('atrest-locked',{a['id'] for a in store.alerts()})
  with self.assertRaises(SystemExit): atrest._cli_unlock(offsite_crypt.recovery_text(offsite_crypt.new_key()))
  atrest._cli_unlock(recovery.lower().replace('-',' '))
  self.assertEqual(store.atrest_get(stored,'test-purpose'),words)
  self.assertNotIn('atrest-locked',{a['id'] for a in store.alerts()})

 def test_backups_are_encrypted_with_the_recovery_key_and_restores_open_them(self):
  root=Path(tempfile.mkdtemp()); saved=store.BACKUP_DIR; store.BACKUP_DIR=root
  try:
   made=store.backup_now(); self.assertTrue(made['name'].endswith('.sqlite3.aihb'),made)
   data=(root/made['name']).read_bytes(); self.assertTrue(data.startswith(b'AIHB')); self.assertNotIn(b'SQLite format',data)
   self.assertFalse([f for f in root.iterdir() if not f.name.endswith('.aihb')])
   key=offsite_crypt.parse_recovery(store.atrest_recovery_key()['recovery_key'])
   offsite_crypt.decrypt_file(root/made['name'],root/'opened.sqlite3',key)
   self.assertTrue((root/'opened.sqlite3').read_bytes().startswith(b'SQLite format 3'))
   (root/'opened.sqlite3').unlink()
   source='backup:'+made['name']; self.assertIn(source,{s['source'] for s in store.restore_sources()['sources']})
   path,desc=store._rs_open(source); self.assertTrue(path.read_bytes().startswith(b'SQLite format 3')); self.assertEqual(desc['name'],made['name'])
   copy=store._encrypt(root/made['name'],key,time.time())   # an off-disk copy of an encrypted backup is that file, checked
   self.assertEqual(copy['name'],made['name']); self.assertEqual(copy['sha256'],sha(data)); copy['path'].unlink()
   store.atrest_set(backups=False); plain=store.backup_now(); self.assertTrue(plain['name'].endswith('.sqlite3'))
   self.assertEqual(store.atrest_status()['backups_kept'],dict(encrypted=1,plain=1))
  finally: store.BACKUP_DIR=saved; shutil.rmtree(root,ignore_errors=True)

 def test_the_deploy_backup_stream_seals_and_checks(self):
  env=dict(os.environ,PYTHONPATH=str(ROOT),PYTHONDONTWRITEBYTECODE='1')
  plain=os.urandom(3*offsite_crypt.CHUNK//2)
  r=subprocess.run([sys.executable,'-m','hubstore.atrest','seal-stream'],input=plain,capture_output=True,cwd=ROOT,env=env,timeout=120)
  self.assertEqual(r.returncode,0,r.stderr); self.assertEqual(r.stderr.decode().strip().splitlines()[-1],sha(plain))
  self.assertTrue(r.stdout.startswith(b'AIHB')); self.assertNotIn(plain[:64],r.stdout)
  key=offsite_crypt.parse_recovery(store.atrest_recovery_key()['recovery_key'])
  self.assertEqual(offsite_crypt.decrypt_stream(io.BytesIO(r.stdout),None,key),sha(plain))
  c=subprocess.run([sys.executable,'-m','hubstore.atrest','check-stream'],input=r.stdout,capture_output=True,cwd=ROOT,env=env,timeout=120)
  self.assertEqual((c.returncode,c.stderr.decode().strip().splitlines()[-1]),(0,sha(plain)),c.stderr)
  bad=bytearray(r.stdout); bad[len(bad)//2]^=1
  c=subprocess.run([sys.executable,'-m','hubstore.atrest','check-stream'],input=bytes(bad),capture_output=True,cwd=ROOT,env=env,timeout=120)
  self.assertNotEqual(c.returncode,0)
  store.atrest_set(on=False)
  r=subprocess.run([sys.executable,'-m','hubstore.atrest','seal-stream'],input=plain,capture_output=True,cwd=ROOT,env=env,timeout=120)
  self.assertEqual((r.returncode,r.stdout),(3,b''))   # off: deploy/home-deploy.py keeps its backup plain

 def test_plain_http_is_seen_warned_or_refused_for_keys_only_and_hsts_is_opt_in(self):
  def scope(ip,scheme='http'): return dict(type='http',scheme=scheme,client=(ip,5000) if ip else None)
  self.assertTrue(transport.is_plain(scope('203.0.113.5'),{}))
  self.assertFalse(transport.is_plain(scope('203.0.113.5'),{b'x-forwarded-proto':b'https'}))
  self.assertFalse(transport.is_plain(scope('172.18.0.4','https'),{}))
  self.assertFalse(transport.is_plain(scope('127.0.0.1'),{})); self.assertFalse(transport.is_plain(scope('::1'),{}))
  self.assertFalse(transport.is_plain(scope('testclient'),{})); self.assertFalse(transport.is_plain(scope(None),{}))
  self.assertTrue(transport.is_plain(scope('172.18.0.4'),{b'x-forwarded-proto':b'http'}))
  from starlette.testclient import TestClient
  far=TestClient(self.server.app,client=('203.0.113.9',40000),raise_server_exceptions=False)
  key=store.tokens_create('atrest plain '+tag())['token']; dev={'Authorization':'Bearer '+key}
  def call(client,headers): return client.post('/api/rpc',json={'op':'list_projects','args':{}},headers=headers)
  self.assertEqual(call(far,dev).status_code,200)
  self.assertIn('transport-plain',{a['id'] for a in store.alerts()})
  self.assertEqual(call(far,{**dev,'X-Forwarded-Proto':'https'}).status_code,200)
  self.assertEqual(self.rpc('atrest_set',plain_http='refuse').status_code,200)
  r=call(far,dev); self.assertEqual(r.status_code,403); self.assertIn('HTTPS',r.json()['error'])
  self.assertEqual(call(far,{**dev,'X-Forwarded-Proto':'https'}).status_code,200)
  self.assertNotEqual(far.post('/api/rpc',json={'op':'atrest_status','args':{}},headers=WEB).status_code,403)   # the portal is never refused here
  self.assertNotIn('strict-transport-security',call(far,{**dev,'X-Forwarded-Proto':'https'}).headers)
  store.atrest_set(hsts=True); atrest._transport_forget()
  self.assertEqual(call(far,{**dev,'X-Forwarded-Proto':'https'}).headers.get('strict-transport-security'),'max-age=31536000')
  self.assertNotIn('strict-transport-security',call(self.http,dev).headers)   # never on plain HTTP

 def test_the_portal_operations_need_the_owner_and_a_fresh_sign_in(self):
  from hubweb import operations, portal_login
  self.assertTrue({'atrest_status','atrest_set','atrest_recovery_key'}<=set(operations.ADMIN))
  self.assertTrue({'atrest_set','atrest_recovery_key'}<=portal_login.STEPUP); self.assertNotIn('atrest_status',portal_login.STEPUP)
  self.assertIn('atrest_status',operations.UNAUDITED); self.assertNotIn('atrest_set',operations.UNAUDITED)
  shown=self.rpc('atrest_status').json(); self.assertTrue(shown['on']); self.assertNotIn('recovery_key',json.dumps(shown).replace('"recovery_key": {','').replace('"recovery_key":{',''))
  self.assertIn(shown['disk']['state'],('encrypted','not encrypted','unknown'))
  with self.assertRaises(ValueError): store.atrest_set(plain_http='sometimes')
  with self.assertRaises(ValueError): store.atrest_set(on='yes')

 def test_syslog_over_tls_is_accepted_and_wrapped(self):
  s=store.audit_trail_settings_set(syslog={'host':'logs.example','port':6514,'protocol':'tls'})
  self.assertEqual(s['settings']['syslog']['protocol'],'tls')
  store.audit_trail_settings_set(syslog=False)
  from hubstore import audit_trail as at
  raw=unittest.mock.MagicMock(); wrapped=unittest.mock.MagicMock(); ctx=unittest.mock.MagicMock(); ctx.wrap_socket.return_value=wrapped
  with unittest.mock.patch.object(at.socket,'getaddrinfo',return_value=[(2,1,6,'',('192.0.2.7',6514))]), \
       unittest.mock.patch.object(at.socket,'socket',return_value=raw), unittest.mock.patch.object(at.ssl,'create_default_context',return_value=ctx):
   raw.__enter__.return_value=raw
   at._at_send_syslog({'host':'logs.example','port':6514,'protocol':'tls'},[b'<14>1 line'])
  ctx.wrap_socket.assert_called_once_with(raw,server_hostname='logs.example'); wrapped.sendall.assert_called_once_with(b'10 <14>1 line')
  raw.sendall.assert_not_called()

 def test_the_settings_panel_is_loaded_and_writes_no_html(self):
  index=(ROOT/'static'/'index.html').read_text(); self.assertLess(index.index('js/encryption.js'),index.index('js/settings-page.js'))
  page=(ROOT/'static'/'js'/'settings-page.js').read_text(); self.assertIn('encryptionBuild()',page); self.assertIn('encryptionLoad()',page)
  js=(ROOT/'static'/'js'/'encryption.js').read_text(); self.assertNotIn('innerHTML',js); self.assertNotIn('eval(',js)
  for op in ('atrest_status','atrest_set','atrest_recovery_key','offsite_set'): self.assertIn(f"'{op}'",js)
