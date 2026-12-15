"""Starting a new hub from a saved backup (hub 1.106.0, hubstore/start_from.py): the backup arrives in parts, opens with the recovery key, passes
the full restore test, is made ready for this hub's web token, and takes the place of the new hub's database at the next start. A hub with
projects or keys of its own is never replaced. The tests point the module at a throwaway "new hub" folder; the suite's own hub is the old one."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import secrets, shutil
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from hubstore import backup_full, offsite_crypt, sealed, start_from as sf
from hubweb import first_run, login_creds as lc
__all__=['StartFromBackup']
CODE='ABCDE-FGHJK-MNPQR-STUVW'

class StartFromBackup(unittest.TestCase):
 def setUp(self):
  self.root=Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree,self.root,True)
  self.saved_dir=store.BACKUP_DIR; store.BACKUP_DIR=self.root/'backups'
  with store.connect() as c:
   self.kept={k:(c.execute('SELECT value FROM meta WHERE key=?',(k,)).fetchone() or [None])[0] for k in ('backup_full','offsite_key_saved','atrest',sealed.CARRIED_ROW)}
  for name,value in (('STAGE',self.root/'new'/'start-from'),('DB',self.root/'new'/'hub.sqlite3'),('DB_URL','')):   # the throwaway new hub
   p=unittest.mock.patch.object(sf,name,value); p.start(); self.addCleanup(p.stop)
  self.restarts=[]; p=unittest.mock.patch.object(sf,'restart_soon',lambda delay=1.5: self.restarts.append(delay)); p.start(); self.addCleanup(p.stop)
  self.p=store.create_project('Start from '+tag())['id']; save(self.p,{'a.txt':'one '+tag(),'b/c.txt':'two'})
  from hubstore import atrest
  with store.connect() as c:   # earlier cases may leave no data key, or the recovery slot under an older recovery key; on a real hub they always match
   try:
    key=atrest._ensure_key(c); rk=atrest._recovery_raw(c)
    if key and rk is not None: atrest._put_slot(c,'recovery',rk,key); atrest._forget()
   except Exception: pass
 def tearDown(self):
  store.BACKUP_DIR=self.saved_dir
  with store.connect() as c:
   for k,v in self.kept.items():
    if v is None: c.execute('DELETE FROM meta WHERE key=?',(k,))
    else: c.execute('INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(k,v))
  sealed._CARRIED[0]=None
 def backup(self,encrypted=True,carry=False):
  with store.connect() as c: c.execute("INSERT INTO meta VALUES('offsite_key_saved','1') ON CONFLICT(key) DO UPDATE SET value=excluded.value")
  store.atrest_set(on=True,backups=encrypted); store.backup_full_set(carry_secrets=carry)
  name=store.backup_now()['name']
  return store.BACKUP_DIR/name,store.offsite_key()['recovery_key']
 def send(self,path):
  data=path.read_bytes(); sf.begin(path.name,len(data)); n=max(1,min(sf.PART,len(data)//3))   # a big test hub needs more than three parts
  for at in range(0,len(data),n): sf.put_part(at,data[at:at+n])
  return data
 def new_db(self):
  c=sqlite3.connect(sf.DB); c.execute('CREATE TABLE projects(id TEXT)'); c.execute('CREATE TABLE tokens(id TEXT)')
  c.execute("INSERT INTO projects VALUES('builtin-guide')"); c.commit(); c.close()   # a new hub: only a built-in project
 def opened(self):
  return sqlite3.connect(sf.DB)

 def test_an_encrypted_backup_moves_to_a_new_hub_and_its_secrets_open_there(self):
  with store.connect() as c: value=store.atrest_put('kept secret '+tag(),'test:start-from',c)
  with store.connect() as c: c.execute("INSERT INTO meta VALUES('test_start_from',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(value,))
  sealed_value=sealed.seal('webhook secret','test:start-from')
  path,rk=self.backup(encrypted=True,carry=True)
  sf.DB.parent.mkdir(parents=True); self.new_db(); self.assertTrue(sf.available())
  self.send(path)
  with self.assertRaisesRegex(ValueError,'encrypted: enter its recovery key'): sf.open_backup('')
  wrong=offsite_crypt.recovery_text(offsite_crypt.new_key())
  with self.assertRaisesRegex(ValueError,'did not open'): sf.open_backup(wrong)
  s=sf.open_backup(rk)   # the file that arrived is kept after a wrong key: no second upload
  with store.connect() as c: projects=c.execute('SELECT count(*) FROM projects').fetchone()[0]
  self.assertEqual((s['projects'],s['encrypted'],s['stored_secrets'],s['carried'],s['labelled']),(projects,True,'opened','kept',True))
  self.assertEqual(sf.status()['opened'],s)
  self.assertEqual(sf.use(),dict(ready=True,restart=True))
  self.assertEqual(sf.apply_at_start(log=lambda line: None)['ok'],True)
  self.assertTrue(list(sf.STAGE.glob('replaced-*/hub.sqlite3')))   # the new hub's own database is kept aside
  c=self.opened()
  try:
   self.assertEqual(c.execute('SELECT count(*) FROM projects').fetchone()[0],projects)
   self.assertIsNone(c.execute("SELECT 1 FROM meta WHERE key='backup_carry'").fetchone())   # the carried key is not left in the database
   carried=json.loads(c.execute('SELECT value FROM meta WHERE key=?',(sealed.CARRIED_ROW,)).fetchone()[0])
   kid,wrapped=c.execute("SELECT kid,wrapped FROM atrest_keys WHERE slot='token'").fetchone()
  finally: c.close()
  key=AESGCM(sf._token_kek()).decrypt(*(lambda raw:(raw[:12],raw[12:]))(base64.urlsafe_b64decode(wrapped)),b'aihub-atrest-slot:token')
  self.assertEqual(offsite_crypt.key_id(key).hex(),kid)   # the data key opens with this hub's web token
  self.assertEqual(sealed.carried_open(carried[0]),sealed._seal_key())   # here both hubs share the suite's token; on a real move they differ
  applied=sf.status()['applied']; self.assertTrue(applied['ok']); self.assertFalse(sf.status()['ready'])

 def test_a_plain_backup_still_needs_the_key_when_its_hub_encrypted_stored_secrets(self):
  with store.connect() as c: store.atrest_put('x '+tag(),'test:start-from',c)   # makes the data key
  path,rk=self.backup(encrypted=False)
  self.send(path)
  with self.assertRaisesRegex(ValueError,'encrypts stored secrets: enter its recovery key'): sf.open_soon('')   # the setup page's way
  self.assertIn('enter its recovery key',sf.status()['open_error']); self.assertFalse(sf.status()['opening'])
  with self.assertRaisesRegex(ValueError,'not a recovery key'): sf.open_soon('AAAA-BBBB')
  s=sf.open_soon(rk); self.assertEqual((s['encrypted'],s['stored_secrets'],s['carried']),(False,'opened','none'))
  self.assertEqual(sf.status()['open_error'],'')

 def test_a_hub_with_work_of_its_own_is_never_replaced(self):
  path,rk=self.backup()
  sf.DB.parent.mkdir(parents=True); self.new_db()
  c=sqlite3.connect(sf.DB); c.execute("INSERT INTO projects VALUES('mine')"); c.commit(); c.close()
  self.assertEqual(sf.in_use(),dict(projects=1)); self.assertFalse(sf.available())
  with self.assertRaises(sf.NotNew): sf.begin(path.name,path.stat().st_size)
  c=sqlite3.connect(sf.DB); c.execute("DELETE FROM projects WHERE id='mine'"); c.commit(); c.close()
  self.send(path); sf.open_backup(rk); sf.use()
  c=sqlite3.connect(sf.DB); c.execute("INSERT INTO tokens VALUES('a computer key')"); c.commit(); c.close()   # made meanwhile
  out=sf.apply_at_start(log=lambda line: None)
  self.assertFalse(out['ok']); self.assertIn('left as it is',out['error'])
  c=sqlite3.connect(sf.DB); self.assertEqual(c.execute('SELECT count(*) FROM tokens').fetchone()[0],1); c.close()
  self.assertTrue(sf._f('PLAIN').exists())   # the staged copy stays for the owner
  self.assertIsNone(sf.apply_at_start(log=lambda line: None))   # tried once: not again at every start
  with unittest.mock.patch.object(sf,'DB_URL','postgresql://x'):
   self.assertFalse(sf.available())
   with self.assertRaisesRegex(ValueError,'pg_move'): sf.begin('x',10)

 def test_parts_arrive_in_order_and_a_part_sent_again_is_fine(self):
  sf.begin('hub-x.sqlite3',10)
  self.assertEqual(sf.put_part(0,b'abcd')['received'],4)
  self.assertEqual(sf.put_part(2,b'CDEF')['received'],6)   # sent again from byte 2 after a dropped connection
  with self.assertRaisesRegex(ValueError,'starts at byte 6'): sf.put_part(8,b'xx')
  with self.assertRaisesRegex(ValueError,'does not fit'): sf.put_part(6,b'12345')
  with self.assertRaisesRegex(ValueError,'not fully arrived'): sf.open_backup('')
  sf.put_part(6,b'ghij'); self.assertEqual(sf._f('UPLOAD').read_bytes(),b'abCDEFghij')
  with self.assertRaisesRegex(ValueError,'full restore test'): sf.open_backup('')   # not a backup: the staging folder is emptied
  self.assertIsNone(sf.status()['sending'])
  for bad in (0,-1,True,'10',sf.MAX_SIZE+1):
   with self.assertRaises(ValueError): sf.begin('x',bad)
  self.assertEqual(sf.cancel(),dict(cancelled=True))

 def test_the_old_sign_in_can_be_left_behind(self):
  with store.connect() as c:
   c.execute('DELETE FROM login_passkeys')
   t=tag(); c.execute("INSERT INTO login_passkeys(id,label,cred_id,public_key,counter,created) VALUES(?,'Old passkey',?,'pk',0,0)",('pk-'+t,'cred-'+t))
  try:
   path,rk=self.backup()
   self.send(path); s=sf.open_backup(rk)
   self.assertEqual(s['sign_in']['passkeys'],1)   # a password may be there too, from earlier cases
   with self.assertRaises(ValueError): sf.use('yes')
   sf.use(reset_sign_in=True); self.assertTrue(sf.apply_at_start(log=lambda line: None)['ok'])
   c=self.opened(); self.assertEqual(c.execute('SELECT count(*) FROM login_passkeys').fetchone()[0],0); c.close()
  finally:
   with store.connect() as c: c.execute('DELETE FROM login_passkeys')

 def test_a_secret_sealed_by_the_old_hub_opens_with_the_carried_key(self):
  old=secrets.token_bytes(32); nonce=secrets.token_bytes(12)
  value=sealed.SEAL_PREFIX+base64.urlsafe_b64encode(nonce+AESGCM(old).encrypt(nonce,b'from the old hub',b'webhook-secret:wh_1')).decode()
  self.assertFalse(sealed.sealed_ok(value,'webhook-secret:wh_1'))
  with store.connect() as c: c.execute('INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(sealed.CARRIED_ROW,json.dumps([sealed.carried_wrap(old)])))
  self.assertEqual(sealed.unseal(value,'webhook-secret:wh_1'),'from the old hub')
  self.assertFalse(sealed.sealed_ok(value,'webhook-secret:wh_2'))   # still bound to what it is for
  self.assertFalse(sealed.sealed_ok('sealed:v1:@@','webhook-secret:wh_1'))

 def test_the_setup_page_offers_it_and_every_part_needs_the_code(self):
  from starlette.testclient import TestClient
  import server
  http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  f=self.root/'setup-code'; f.write_text(CODE)
  with store.connect() as c:
   for t in ('login_secrets','login_passkeys','login_failures','login_ip_failures'): c.execute(f'DELETE FROM {t}')
  with unittest.mock.patch.dict(os.environ,{'AI_SETUP_CODE_FILE':str(f)}):
   page=http.get('/oauth/setup').text; self.assertIn('Start from a saved backup',page); self.assertIn('id="bk-file"',page)
   post=lambda step,**b: http.post('/oauth/setup/'+step,json=dict(b,code=CODE),headers={'Origin':lc.ORIGIN,'X-Real-IP':'10.9.0.1'})
   self.assertTrue(post('check').json()['start_from']['available'])
   path,rk=self.backup(); data=path.read_bytes()
   self.assertEqual(post('backup_begin',name=path.name,size=len(data)).json()['part'],sf.PART)
   part=lambda at,body,code=CODE,origin=lc.ORIGIN: http.post(f'/oauth/setup/part/{at}',content=body,headers={'X-Setup-Code':code,'Origin':origin,'X-Real-IP':'10.9.0.1'})
   self.assertEqual(part(0,data[:sf.PART],code='WRONG-0000-0000-0000').status_code,403)
   self.assertEqual(part(0,data[:sf.PART],origin='https://evil.test').status_code,403)
   at=0
   while at<len(data): r=part(at,data[at:at+sf.PART]); self.assertEqual(r.status_code,200,r.text); at=r.json()['received']
   self.assertEqual(at,len(data))
   r=post('backup_open',recovery_key=rk); self.assertEqual(r.status_code,200,r.text)
   self.assertEqual(post('backup_use',reset_sign_in='no').status_code,400)
   self.assertEqual(post('backup_use',reset_sign_in=False).json(),dict(ready=True,restart=True)); self.assertEqual(self.restarts,[1.5])
   self.assertEqual(post('backup_cancel').json(),dict(cancelled=True))
