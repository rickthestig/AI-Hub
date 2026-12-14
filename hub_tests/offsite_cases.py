"""Off-disk backup copies (hubstore/offsite.py and its helpers): off by default, encrypted, delivered to a folder, a bucket or a computer,
pruned, checked by the restore drill, and opened with the recovery key by deploy/restore_backup.py."""
from hub_tests.fixtures import *  # noqa: F401,F403
import datetime, io, re, shutil
from hubstore import offsite_bucket, offsite_crypt

WEB={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}

class OffsiteCryptTests(unittest.TestCase):
 def setUp(self): self.dir=Path(tempfile.mkdtemp()); self.key=offsite_crypt.new_key()
 def tearDown(self): shutil.rmtree(self.dir,ignore_errors=True)
 def roundtrip(self,size):
  src=self.dir/'plain'; src.write_bytes(os.urandom(size))
  plain,sealed=offsite_crypt.encrypt_file(src,self.dir/'copy',self.key)
  self.assertEqual(plain,sha(src.read_bytes())); self.assertEqual(sealed,sha((self.dir/'copy').read_bytes()))
  self.assertEqual(offsite_crypt.decrypt_file(self.dir/'copy',self.dir/'back',self.key),plain)
  self.assertEqual((self.dir/'back').read_bytes(),src.read_bytes())
  return (self.dir/'copy').read_bytes()
 def refused(self,data,words,key=None):
  (self.dir/'bad').write_bytes(data)
  with self.assertRaises(ValueError) as e: offsite_crypt.decrypt_file(self.dir/'bad',self.dir/'out',key or self.key)
  self.assertIn(words,str(e.exception))
 def test_any_size_round_trips_and_the_plain_text_never_shows(self):
  for size in (0,1,offsite_crypt.CHUNK,offsite_crypt.CHUNK+1,2*offsite_crypt.CHUNK+5): self.roundtrip(size)
  src=self.dir/'plain'; src.write_bytes(b'SQLite format 3\x00'+b'secret project text'*1000)
  offsite_crypt.encrypt_file(src,self.dir/'copy',self.key); data=(self.dir/'copy').read_bytes()
  self.assertTrue(data.startswith(b'AIHB')); self.assertNotIn(b'secret project text',data); self.assertNotIn(b'SQLite format',data)
 def test_changed_cut_moved_or_extended_copies_and_wrong_keys_are_refused(self):
  data=self.roundtrip(2*offsite_crypt.CHUNK+100)
  flipped=bytearray(data); flipped[len(data)//2]^=1
  self.refused(bytes(flipped),'damaged or was changed')
  self.refused(data[:-1],'cut short'); self.refused(data[:offsite_crypt.HEADER.size+offsite_crypt.FRAME.size+offsite_crypt.CHUNK+16],'cut short')
  self.refused(data+b'x','extra data'); self.refused(b'PK\x03\x04'+data[4:],'not an AI Hub backup copy')
  head=offsite_crypt.HEADER.size; one=offsite_crypt.FRAME.size+offsite_crypt.CHUNK+16
  self.refused(data[:head]+data[head+one:head+2*one]+data[head:head+one]+data[head+2*one:],'damaged or was changed')   # chunks swapped
  self.refused(data,'does not match the copy',key=offsite_crypt.new_key())
 def test_recovery_key_text_round_trips_however_it_is_typed(self):
  text=offsite_crypt.recovery_text(self.key)
  self.assertEqual(len(text.split('-')),13); self.assertTrue(all(len(g)==4 for g in text.split('-')))
  self.assertEqual(offsite_crypt.parse_recovery(text),self.key)
  self.assertEqual(offsite_crypt.parse_recovery(' '+text.lower().replace('-',' ')+'\n'),self.key)
  for bad in ('','short','!'*60,text[:-4]):
   with self.assertRaises(ValueError): offsite_crypt.parse_recovery(bad)

class OffsiteBucketSigningTests(unittest.TestCase):
 def test_signature_matches_the_aws_documented_example(self):
  # AWS's Signature Version 4 example for S3 (GET /test.txt with a Range header, examplebucket, us-east-1, 2013-05-24).
  when=datetime.datetime(2013,5,24,tzinfo=datetime.timezone.utc)
  headers={'Host':'examplebucket.s3.amazonaws.com','Range':'bytes=0-9','x-amz-content-sha256':offsite_bucket.EMPTY,'x-amz-date':'20130524T000000Z'}
  auth=offsite_bucket.sign('GET','examplebucket.s3.amazonaws.com','/test.txt',[],headers,offsite_bucket.EMPTY,'AKIAIOSFODNN7EXAMPLE','wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY','us-east-1',when)
  self.assertTrue(auth.endswith('Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41'),auth)
  self.assertIn('SignedHeaders=host;range;x-amz-content-sha256;x-amz-date',auth)
 def test_endpoints_must_be_https_except_this_machine(self):
  self.assertEqual(offsite_bucket.check_endpoint('https://S3.Example.com/'),'https://s3.example.com')
  self.assertEqual(offsite_bucket.check_endpoint('http://127.0.0.1:9000'),'http://127.0.0.1:9000')
  for bad in ('http://s3.example.com','https://user:pw@s3.example.com','https://s3.example.com/path','ftp://x','https://s3.example.com?x=1',''):
   with self.assertRaises(ValueError): offsite_bucket.check_endpoint(bad)
  self.assertEqual(offsite_bucket.check_prefix('/hub/copies/'),'hub/copies/'); self.assertEqual(offsite_bucket.check_prefix(''),'')
  for bad in ('a/../b','a//b','sp ace'):
   with self.assertRaises(ValueError): offsite_bucket.check_prefix(bad)

class FakeBucket:
 """Stands in for an S3 endpoint: checks each request is signed and carries the body's real SHA-256, and keeps objects in memory."""
 def __init__(self): self.objects={}; self.calls=[]; self.answer=None
 def __call__(self,scheme,host,method,path,headers,body=None,out=None):
  self.calls.append((method,host,path))
  if self.answer: return self.answer
  assert headers['Authorization'].startswith('AWS4-HMAC-SHA256 Credential=AKTEST/'),headers['Authorization']
  assert 'secret-value' not in json.dumps(headers)
  if method=='PUT':
   data=body.read(); assert sha(data)==headers['x-amz-content-sha256'] and int(headers['content-length'])==len(data)
   self.objects[(host,path)]=data; return 200,''
  if method=='GET':
   if (host,path) not in self.objects: return 404,'<Error><Code>NoSuchKey</Code><Message>gone</Message></Error>'
   out.write(self.objects[(host,path)]); return 200,''
  self.objects.pop((host,path),None); return 204,''

class OffsiteCopyTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app)
 def setUp(self):
  self.root=Path(tempfile.mkdtemp()); self.backups=self.root/'backups'; self.disk=self.root/'other-disk'; self.disk.mkdir()
  self.saved=store.BACKUP_DIR,store.COPY_DIRS,offsite_bucket.SEND
  store.BACKUP_DIR=self.backups; store.COPY_DIRS=(self.disk,); self.fake=offsite_bucket.SEND=FakeBucket(); self.clear()
 def tearDown(self):
  store.BACKUP_DIR,store.COPY_DIRS,offsite_bucket.SEND=self.saved; self.clear(); shutil.rmtree(self.root,ignore_errors=True)
 def clear(self):
  with store.connect() as c:
   c.execute("DELETE FROM meta WHERE key LIKE 'offsite%' OR key LIKE 'alert:offsite%'"); c.execute('DELETE FROM offsite_copies')
  for d in (store.OUTBOX,store.WORK): shutil.rmtree(d,ignore_errors=True)
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def key(self): return offsite_crypt.parse_recovery(store.offsite_key()['recovery_key'])
 def backup(self,stamp):
  """A verified backup under a chosen name (backups are named by the second they were made)."""
  self.backups.mkdir(exist_ok=True); made=store.backup_now(); name=f'hub-{stamp}.sqlite3'
  if made['name']!=name: os.replace(self.backups/made['name'],self.backups/name)
  return name
 def folder_on(self,keep=7):
  out=store.offsite_set(enabled=True,keep=keep,targets=[{'kind':'folder','path':str(self.disk)}])
  return out['targets'][0]['id']
 def opened(self,path,key=None):
  out=self.root/('open-'+tag()); offsite_crypt.decrypt_file(path,out,key or self.key()); return out
 def offsite_ids(self): return {a['id'] for a in store.alerts() if a['id'].startswith('offsite')}

 def test_a_new_hub_copies_nothing_until_the_owner_turns_it_on(self):
  got=store.offsite_get()
  self.assertFalse(got['enabled']); self.assertEqual(got['targets'],[]); self.assertFalse(got['key_made'])
  self.assertEqual(store.offsite_run(),{'skipped':'Off-disk copies are off'}); self.assertFalse(store.offsite_due())
  self.assertEqual(self.offsite_ids(),set()); self.assertFalse(store.hub_status()['offsite']['enabled'])
  self.assertEqual(list(self.disk.iterdir()),[]); self.assertFalse(store.OUTBOX.exists())
  with self.assertRaises(ValueError): store.offsite_set(enabled=True)   # needs a place first
  with self.assertRaises(ValueError): store.offsite_copy_now(wait=True)
  # Settings alone (no places) still copy nothing.
  store.offsite_set(hours=6,keep=3); self.assertFalse(store.offsite_due()); self.assertEqual(self.offsite_ids(),set())

 def test_folder_copies_are_encrypted_restorable_and_pruned_to_keep(self):
  (self.disk/'notes.txt').write_text('mine'); (self.disk/'hub-20200101-000000.sqlite3').write_text('not ours')
  target=self.folder_on(keep=2); self.assertTrue(store.offsite_due())
  for stamp in ('20261201-010101','20261202-010101','20261203-010101'):
   self.backup(stamp); self.assertEqual(store.offsite_run(),{'copied':True,'error':''})
  names=sorted(f.name for f in self.disk.iterdir())
  self.assertEqual(names,['hub-20200101-000000.sqlite3','hub-20261202-010101.sqlite3.aihb','hub-20261203-010101.sqlite3.aihb','notes.txt'])
  copy=self.disk/'hub-20261203-010101.sqlite3.aihb'
  self.assertFalse(copy.read_bytes().startswith(b'SQLite format 3')); self.assertTrue(copy.read_bytes().startswith(b'AIHB'))
  self.assertEqual(self.opened(copy).read_bytes(),(self.backups/'hub-20261203-010101.sqlite3').read_bytes())
  got=store.offsite_get(); view=got['targets'][0]
  self.assertEqual((view['newest']['name'],view['copies'],view['error']),('hub-20261203-010101.sqlite3.aihb',2,''))
  self.assertTrue(view['drill']['ok']); self.assertTrue(got['last_ok']); self.assertTrue(view['same_disk'])   # the test's "other disk" is a temp folder
  self.assertFalse(store.offsite_due())
  # The same backup is not sent again; an empty work folder is left behind.
  self.assertEqual(store.offsite_run()['copied'],True); self.assertEqual(len([f for f in self.disk.iterdir() if f.suffix=='.aihb']),2)
  self.assertEqual(list(store.WORK.iterdir()),[])
  self.assertIn('offsite-same-disk:'+target,self.offsite_ids())

 def test_copy_now_makes_a_fresh_backup_and_works_before_copies_are_on(self):
  store.offsite_set(targets=[{'kind':'folder','path':str(self.disk)}])   # a place, not turned on yet
  self.assertFalse(store.offsite_due()); self.assertEqual(store.offsite_run(),{'skipped':'Off-disk copies are off'})
  self.assertEqual(store.offsite_copy_now(wait=True),{'copied':True,'error':''})   # no backup yet: one is made first
  self.assertEqual(len(store.backups_list()),1)
  self.assertEqual([f.name for f in self.disk.iterdir()],[store.backups_list()[0]['name']+'.aihb'])
  self.assertTrue(store.offsite_get()['targets'][0]['drill']['ok'])

 def test_places_are_checked_when_saved_and_when_used(self):
  for bad,words in (({'kind':'folder','path':'/etc'},'not offered'),({'kind':'folder','path':'relative'},'Pick one'),({'kind':'folder','path':str(store.DATA)},'not offered'),
                    ({'kind':'tape'},'kind'),({'kind':'computer','device':'nobody'},'computers'),
                    ({'kind':'bucket','endpoint':'http://s3.example.com','bucket':'b','access_key':'AKTEST','secret':'s'},'https')):
   with self.assertRaises(ValueError) as e: store.offsite_set(targets=[bad])
   self.assertIn(words,str(e.exception))
  store.COPY_DIRS=(self.disk,store.DATA)
  with self.assertRaises(ValueError) as e: store.offsite_set(targets=[{'kind':'folder','path':str(store.DATA/'x')}])
  self.assertIn("hub's own data folder",str(e.exception))
  store.COPY_DIRS=(self.disk,)
  with self.assertRaises(ValueError): store.offsite_set(targets=[{'kind':'folder','path':str(self.disk)}]*2)
  with self.assertRaises(ValueError): store.offsite_set(targets=[{'kind':'folder','path':str(self.disk/f'd{i}')} for i in range(5)])
  for bad in (dict(hours=0),dict(hours='24'),dict(keep=0),dict(keep=2.5),dict(drill_days=-1),dict(enabled='yes')):
   with self.assertRaises(ValueError): store.offsite_set(**bad)
  self.folder_on(); self.backup('20261201-010101')
  store.COPY_DIRS=()   # the server no longer offers the folder: the run fails, says why, and alerts
  result=store.offsite_run(); self.assertFalse(result['copied']); self.assertIn('no longer offered',result['error'])
  self.assertIn('offsite-failed',self.offsite_ids())
  self.assertFalse(store.offsite_due()); self.assertTrue(store.offsite_due(time.time()+3601))   # a failed run is retried after an hour

 def test_bucket_copies_carry_their_checksum_and_the_secret_stays_on_the_hub(self):
  target=dict(kind='bucket',endpoint='https://acct.r2.example.com',bucket='hub-copies',region='auto',prefix='aihub',access_key='AKTEST',secret='secret-value')
  got=store.offsite_set(enabled=True,keep=2,targets=[target]); tid=got['targets'][0]['id']
  self.assertNotIn('secret-value',json.dumps(got)); self.assertTrue(got['targets'][0]['secret_set'])
  for stamp in ('20261201-010101','20261202-010101','20261203-010101'):
   self.backup(stamp); self.assertTrue(store.offsite_run()['copied'])
  self.assertEqual(sorted(p for _,p in self.fake.objects),['/hub-copies/aihub/hub-20261202-010101.sqlite3.aihb','/hub-copies/aihub/hub-20261203-010101.sqlite3.aihb'])
  self.assertIn(('DELETE','acct.r2.example.com','/hub-copies/aihub/hub-20261201-010101.sqlite3.aihb'),self.fake.calls)
  self.assertTrue(any(m=='GET' for m,_,_ in self.fake.calls)); self.assertTrue(store.offsite_get()['targets'][0]['drill']['ok'])
  # Saved again without the secret (as the portal does): the secret is kept. A new access key needs its own secret.
  store.offsite_set(targets=[dict(target,id=tid,secret='')]); self.backup('20261204-010101'); self.assertTrue(store.offsite_run()['copied'])
  with self.assertRaises(ValueError) as e: store.offsite_set(targets=[dict(target,id=tid,secret='',access_key='AKOTHER')])
  self.assertIn('secret',str(e.exception))
  with store.connect() as c: self.assertNotIn('secret-value',json.dumps(store.hub_status())+json.dumps(store.alerts()))
  # The bucket refuses: its own error code is passed on, never a header.
  self.fake.answer=(403,'<Error><Code>AccessDenied</Code><Message>Access Denied</Message></Error>'); self.backup('20261205-010101')
  result=store.offsite_run(); self.assertFalse(result['copied']); self.assertIn('AccessDenied',result['error']); self.assertNotIn('secret-value',result['error'])
  self.assertIn('offsite-failed',self.offsite_ids())

 def test_aws_endpoints_use_the_bucket_host_name(self):
  store.offsite_set(enabled=True,targets=[dict(kind='bucket',endpoint='https://s3.us-east-2.amazonaws.com',bucket='mine',region='us-east-2',prefix='',access_key='AKTEST',secret='secret-value')])
  self.backup('20261201-010101'); self.assertTrue(store.offsite_run()['copied'])
  self.assertIn(('mine.s3.us-east-2.amazonaws.com','/hub-20261201-010101.sqlite3.aihb'),self.fake.objects)

 def test_the_drill_catches_a_copy_that_changed_where_it_is_kept(self):
  tid=self.folder_on(); self.backup('20261201-010101'); store.offsite_run()
  copy=next(self.disk.iterdir()); data=bytearray(copy.read_bytes()); data[200]^=1; copy.write_bytes(bytes(data))
  result=store.offsite_drill(tid,wait=True)[tid]
  self.assertFalse(result['ok']); self.assertIn('not the one that was sent',result['error'])
  self.assertIn('offsite-drill:'+tid,self.offsite_ids())
  self.assertTrue(store.offsite_copy_now(wait=True)['copied'])   # the same backup is already there, so the drill runs again: still failing
  self.assertFalse(store.offsite_get()['targets'][0]['drill']['ok'])
  with self.assertRaises(ValueError): store.offsite_drill('t000000',wait=True)

 def test_a_computer_fetches_its_copy_and_no_other_key_can(self):
  mine=store.tokens_create('backup pc '+tag()); other=store.tokens_create('other '+tag())
  tid=store.offsite_set(enabled=True,targets=[{'kind':'computer','device':mine['id']}])['targets'][0]['id']
  self.backup('20261201-010101'); self.assertTrue(store.offsite_run()['copied'])
  drill=store.offsite_get()['targets'][0]['drill']; self.assertTrue(drill['waiting']); self.assertNotIn('offsite-drill:'+tid,self.offsite_ids())
  key=lambda t: {'Authorization':'Bearer '+t['token']}
  pending=self.rpc(key(mine),'offsite_pending').json()['copies']; self.assertEqual(len(pending),1); name=pending[0]['name']
  self.assertEqual(self.rpc(key(other),'offsite_pending').json(),{'copies':[]})
  for headers in (key(other),WEB,{}): self.assertIn(self.http.get('/api/offsite/'+name,headers=headers).status_code,(401,403,404))
  self.assertEqual(self.http.get('/api/offsite/..%2Fhub.sqlite3',headers=key(mine)).status_code,404)
  body=self.http.get('/api/offsite/'+name,headers=key(mine)); self.assertEqual(body.status_code,200)
  self.assertEqual(sha(body.content),pending[0]['sha256']); self.assertEqual(body.headers['cache-control'],'no-store')
  self.assertIn('differs',self.rpc(key(mine),'offsite_received',name=name,sha256='0'*64).json()['error'])
  self.assertIn('No such copy',self.rpc(key(other),'offsite_received',name=name,sha256=pending[0]['sha256']).json()['error'])
  self.assertEqual(self.rpc(key(mine),'offsite_received',name=name,sha256=pending[0]['sha256']).json(),{'ok':True})
  self.assertEqual(self.rpc(key(mine),'offsite_pending').json(),{'copies':[]})
  self.assertTrue(store.offsite_drill(tid,wait=True)[tid]['ok'])
  (self.root/'got').write_bytes(body.content)
  self.assertEqual(self.opened(self.root/'got').read_bytes(),(self.backups/'hub-20261201-010101.sqlite3').read_bytes())
  # Newer copies replace older ones in the outbox: the newest and the newest fetched stay.
  for stamp in ('20261202-010101','20261203-010101'): self.backup(stamp); store.offsite_run()
  self.assertEqual(sorted(f.name for f in store.OUTBOX.iterdir()),['hub-20261201-010101.sqlite3.aihb','hub-20261203-010101.sqlite3.aihb'])
  # A key limited to some projects may not hold copies of the whole hub, and loses them if limited later.
  store.device_restrict(mine['id'])
  self.assertEqual(self.rpc(key(mine),'offsite_pending').json(),{'copies':[]}); self.assertEqual(self.http.get('/api/offsite/hub-20261203-010101.sqlite3.aihb',headers=key(mine)).status_code,404)
  with self.assertRaises(ValueError): store.offsite_set(targets=[{'kind':'computer','device':mine['id']}])
  store.offsite_set(targets=[{'kind':'folder','path':str(self.disk)}]); self.assertEqual(list(store.OUTBOX.iterdir()),[])   # computer removed: its outbox empties

 def test_owner_only_operations_and_the_recovery_key(self):
  device=store.tokens_create('dev '+tag())
  for op in ('offsite_get','offsite_set','offsite_key','offsite_copy_now','offsite_drill'):
   self.assertIn('Unknown operation',self.rpc({'Authorization':'Bearer '+device['token']},op).json()['error'])
  from hubweb import portal_login
  self.assertTrue({'offsite_set','offsite_key'}<=portal_login.STEPUP); self.assertNotIn('offsite_get',portal_login.STEPUP)
  self.assertIn('offsite_get',self.server.UNAUDITED); self.assertNotIn('offsite_key',self.server.UNAUDITED)
  r=self.rpc(WEB,'offsite_set',enabled=True,targets=[{'kind':'folder','path':str(self.disk)}]); self.assertEqual(r.status_code,200,r.text)
  self.assertTrue(r.json()['key_made']); self.assertIn('offsite-key',self.offsite_ids())
  shown=self.rpc(WEB,'offsite_key').json(); self.assertFalse(shown['saved']); self.assertEqual(len(shown['recovery_key']),64)
  self.assertNotIn(shown['recovery_key'],json.dumps(self.rpc(WEB,'offsite_get').json())+json.dumps(self.rpc(WEB,'hub_status').json()))
  self.assertEqual(self.rpc(WEB,'offsite_key').json()['recovery_key'],shown['recovery_key'])   # the same key every time
  self.rpc(WEB,'offsite_set',key_saved=True); self.assertNotIn('offsite-key',self.offsite_ids())
  self.backup('20261201-010101'); self.assertTrue(self.rpc(WEB,'offsite_copy_now',wait=True).json()['copied'])
  copy=next(self.disk.iterdir()); self.assertTrue(self.opened(copy,offsite_crypt.parse_recovery(shown['recovery_key'])).exists())
  with store.connect() as c: done={r[0] for r in c.execute("SELECT operation FROM audit WHERE operation LIKE 'offsite%'")}
  self.assertTrue({'offsite_set','offsite_key','offsite_copy_now'}<=done); self.assertNotIn('offsite_get',done)

 def test_places_the_status_panel_sends_back_are_kept_with_the_bucket_secret(self):
  # static/js/offsite.js sends every saved place back (offsiteKeep) with these fields and no secret whenever the owner adds, edits or removes one.
  js=(ROOT/'static'/'js'/'offsite.js').read_text(encoding='utf-8')
  fields={'folder':('path',),'bucket':('endpoint','bucket','region','prefix','access_key'),'computer':('device',)}
  for kind,names in fields.items(): self.assertIn("{id:t.id,kind:'%s',%s}"%(kind,','.join(f'{n}:t.{n}' for n in names)),js)
  mine=store.tokens_create('pc '+tag())
  bucket=dict(kind='bucket',endpoint='https://acct.r2.example.com',bucket='hub-copies',region='auto',prefix='aihub',access_key='AKTEST',secret='secret-value')
  before=store.offsite_set(enabled=True,targets=[{'kind':'folder','path':str(self.disk)},bucket,{'kind':'computer','device':mine['id']}])['targets']
  after=store.offsite_set(targets=[dict(id=t['id'],kind=t['kind'],**{n:t[n] for n in fields[t['kind']]}) for t in before])['targets']
  self.assertEqual([(t['id'],t['label']) for t in after],[(t['id'],t['label']) for t in before]); self.assertTrue(after[1]['secret_set'])
  self.backup('20261201-010101'); self.assertTrue(store.offsite_run()['copied'])
  self.assertEqual([p for _,p in self.fake.objects],['/hub-copies/aihub/hub-20261201-010101.sqlite3.aihb'])

 def test_overdue_copies_and_fetches_raise_alerts(self):
  mine=store.tokens_create('pc '+tag())
  store.offsite_set(enabled=True,hours=1,key_saved=True,targets=[{'kind':'computer','device':mine['id']}])
  self.backup('20261201-010101'); store.offsite_run(); tid=store.offsite_get()['targets'][0]['id']
  later=time.time()+4*3600
  with store.connect() as c: ids={a[0] for a in store.offsite_alerts(c,later)}
  self.assertIn('offsite-fetch:'+tid,ids); self.assertIn('offsite-stale',ids); self.assertNotIn('offsite-failed',ids)
  with store.connect() as c: self.assertEqual(store.offsite_alerts(c,time.time()),[])
  store.offsite_set(enabled=False)
  with store.connect() as c: self.assertEqual(store.offsite_alerts(c,later),[])

 def test_restore_tool_opens_a_copy_with_the_recovery_key(self):
  self.folder_on(); self.backup('20261201-010101'); store.offsite_run()
  copy=next(self.disk.iterdir()); keyfile=self.root/'key.txt'; keyfile.write_text(store.offsite_key()['recovery_key']+'\n')
  spec=importlib.util.spec_from_file_location('restore_backup',ROOT/'deploy'/'restore_backup.py'); tool=importlib.util.module_from_spec(spec); spec.loader.exec_module(tool)
  out=self.root/'restored.sqlite3'
  with unittest.mock.patch('sys.stdout',io.StringIO()) as said: self.assertEqual(tool.main([str(copy),'--out',str(out),'--key-file',str(keyfile)]),0)
  self.assertIn('integrity check ok',said.getvalue())
  self.assertEqual(out.read_bytes(),(self.backups/'hub-20261201-010101.sqlite3').read_bytes())
  with unittest.mock.patch('sys.stderr',io.StringIO()): self.assertEqual(tool.main([str(copy),'--out',str(out),'--key-file',str(keyfile)]),2)   # never overwrites
  keyfile.write_text(offsite_crypt.recovery_text(offsite_crypt.new_key()))
  with unittest.mock.patch('sys.stderr',io.StringIO()) as said: self.assertEqual(tool.main([str(copy),'--out',str(self.root/'x.sqlite3'),'--key-file',str(keyfile)]),1)
  self.assertIn('does not match',said.getvalue()); self.assertFalse((self.root/'x.sqlite3').exists()); self.assertFalse((self.root/'x.sqlite3.partial').exists())
  build=ROOT/'release'/'build_package.py'
  if build.is_file(): self.assertIn('deploy/restore_backup.py',build.read_text())   # a downloaded copy does not ship its build script

class OffsitePullTests:
 """Copied onto EndToEnd (live server) by test_hub.py: the real client's `aihub.py backups pull` against the real hub."""
 def test_offsite_backups_pull_fetches_checks_reports_and_prunes(self):
  root=Path(tempfile.mkdtemp()); saved=store.BACKUP_DIR; dest=root/'copies'; pull=client.client_part('backups').pull
  mine=store.tokens_create('backup pc '+tag())
  Path(os.environ['AIHUB_CONFIG']).write_text(json.dumps({'url':f'http://127.0.0.1:{self.port}','token':mine['token']}))
  def wipe():
   with store.connect() as c:
    c.execute("DELETE FROM meta WHERE key LIKE 'offsite%' OR key LIKE 'alert:offsite%'"); c.execute('DELETE FROM offsite_copies')
   for d in (store.OUTBOX,store.WORK): shutil.rmtree(d,ignore_errors=True)
  def made(stamp):
   (root/'backups').mkdir(exist_ok=True); m=store.backup_now(); name=f'hub-{stamp}.sqlite3'
   if m['name']!=name: os.replace(root/'backups'/m['name'],root/'backups'/name)
   self.assertTrue(store.offsite_run()['copied']); return name+'.aihb'
  store.BACKUP_DIR=root/'backups'; wipe()
  try:
   self.assertIn('No copy is waiting',pull(client.HERE,dest)[-1])   # not a place yet: nothing for this computer
   tid=store.offsite_set(enabled=True,targets=[{'kind':'computer','device':mine['id']}])['targets'][0]['id']
   first=made('20261201-010101'); self.log.clear()
   self.assertEqual(pull(client.HERE,dest,2)[0],f'Fetched {first} ({(store.OUTBOX/first).stat().st_size} bytes)')
   self.assertEqual(self.calls('GET','/api/offsite/'),['/api/offsite/'+first])   # through the /remote/ path, as behind the proxy
   self.assertEqual((dest/first).read_bytes(),(store.OUTBOX/first).read_bytes())
   self.assertTrue(store.offsite_get()['targets'][0]['fetched']); self.assertTrue(store.offsite_drill(tid,wait=True)[tid]['ok'])
   key=offsite_crypt.parse_recovery(store.offsite_key()['recovery_key']); offsite_crypt.decrypt_file(dest/first,root/'opened',key)
   self.assertEqual((root/'opened').read_bytes(),(root/'backups'/'hub-20261201-010101.sqlite3').read_bytes())
   self.assertTrue(pull(client.HERE,dest,2)[-1].startswith('No new copy. 1 in '))
   for stamp in ('20261202-010101','20261203-010101'): made(stamp); pull(client.HERE,dest,2)
   self.assertEqual(sorted(f.name for f in dest.iterdir() if f.name!='.aihub-copies.json'),['hub-20261202-010101.sqlite3.aihb','hub-20261203-010101.sqlite3.aihb'])
   # A copy that changed on its way is not kept, leaves no partial file, and is not reported as fetched.
   bad=made('20261204-010101'); data=bytearray((store.OUTBOX/bad).read_bytes()); data[100]^=1; (store.OUTBOX/bad).write_bytes(bytes(data))
   with self.assertRaisesRegex(RuntimeError,'arrived damaged'): pull(client.HERE,dest,2)
   self.assertEqual(sorted(f.name for f in dest.iterdir() if f.name!='.aihub-copies.json'),['hub-20261202-010101.sqlite3.aihb','hub-20261203-010101.sqlite3.aihb'])
   self.assertEqual([c['name'] for c in store.offsite_pending(mine['id'])['copies']],[bad])
  finally:
   store.BACKUP_DIR=saved; wipe(); shutil.rmtree(root,ignore_errors=True)

class OffsitePortalTests(unittest.TestCase):
 def test_status_loads_the_panel_and_it_calls_only_portal_operations(self):
  from hubweb import operations
  self.assertIn("'offsite.js'",(ROOT/'static'/'js'/'status.js').read_text(encoding='utf-8'))   # both looks load status.js, which loads the panel
  js=(ROOT/'static'/'js'/'offsite.js').read_text(encoding='utf-8'); called=set(re.findall(r"api\('([a-z_]+)'",js))
  self.assertTrue({'offsite_get','offsite_set','offsite_key','offsite_copy_now','offsite_drill','devices_list'}<=called,called)
  for op in called: self.assertTrue(op in operations.ADMIN or op in operations.OPS,op)
  self.assertNotIn('secret',' '.join(re.findall(r"function offsiteKeep\(t\)\{(.*?)\n\}",js,re.S)))   # a saved bucket secret is never sent back
  if shutil.which('node'):
   import subprocess
   for name in ('offsite.js','status.js'):
    r=subprocess.run(['node','--check',str(ROOT/'static'/'js'/name)],capture_output=True,text=True,timeout=60)
    self.assertEqual(r.returncode,0,r.stderr)
