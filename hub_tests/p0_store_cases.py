"""Regression tests for P0.5 (multi-user blob staging, per-device multipart isolation & oracle/lockout fixes,
big_blobs/big_parts migration) and P0.6 (maintainer self-approval bypass on multi-saver sync & held run tasks)."""
from hub_tests.fixtures import *  # noqa: F401,F403
import shutil, sqlite3, struct
from hubstore import approvals as _ap, parts as _parts, tasks as _tasks

__all__=['P0MultiUserBlobStagingTests','P0MultipartIsolationAndOracleTests','P0MaintainerSelfApprovalTests']


def _delta(*ops):
 out=bytearray(b'AIHD1')
 for op in ops:
  if isinstance(op,(bytes,bytearray)): out+=b'L'+struct.pack('>Q',len(op))+op
  else: out+=b'C'+struct.pack('>QQ',op[1],op[2])
 return bytes(out+b'E')


class _ServerMixin:
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server
  cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':store.ORIGIN}

 def rpc(self,headers,op,**args):
  return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)

 def ok(self,r):
  self.assertEqual(r.status_code,200,r.text)
  return r.json()


class P0MultiUserBlobStagingTests(_ServerMixin,unittest.TestCase):
 """P0.5a: unrestricted multi-user person keys (including oc_ connectors) must record staged_by on all upload paths."""

 def setUp(self):
  self.t=tag()
  self._old_mode=store.teamwork_settings()['mode']
  store.hub_mode_set('multi')
  self.addCleanup(self._cleanup)
  self.alice=store.person_add('Alice '+self.t,'member')
  self.bob=store.person_add('Bob '+self.t,'member')
  self.alice_tok=store.tokens_create('AlicePC '+self.t,user=self.alice['id'])
  self.bob_tok=store.tokens_create('BobPC '+self.t,user=self.bob['id'])
  # Simulate an oc_ connector key assigned to Alice (the exact pattern connectors use)
  self.oc_id='oc_'+self.t
  oc_secret='sec-oc-'+self.t
  with store.connect() as c:
   c.execute('INSERT INTO tokens(id,label,hash,created) VALUES(?,?,?,?)',(self.oc_id,'AliceConn '+self.t,sha(oc_secret.encode()),time.time()))
   c.execute('INSERT INTO token_users(token,user,set_at) VALUES(?,?,?)',(self.oc_id,self.alice['id'],time.time()))
  self.alice_h={'Authorization':'Bearer '+self.alice_tok['token']}
  self.bob_h={'Authorization':'Bearer '+self.bob_tok['token']}
  self.oc_h={'Authorization':'Bearer '+oc_secret}
  self.proj=store.create_project('MUStaged '+self.t)['id']
  self.exempt=store.create_project('MUExempt '+self.t)['id']
  store.project_limit(self.exempt,True)
  store.project_member_set(self.proj,self.alice['id'],'member')
  store.project_member_set(self.exempt,self.alice['id'],'member')
  store.project_member_set(self.proj,self.bob['id'],'member')

 def _cleanup(self):
  try: store.project_limit(self.exempt,False)
  except Exception: pass
  store.hub_mode_set(self._old_mode,confirm=True)

 def test_multiuser_person_and_connector_keys_commit_staged_uploads(self):
  # 1. PUT /api/blob/{h} -> checkpoint(hashes=...) + check_interference
  d1=b'staged over http by alice '+self.t.encode(); h1=sha(d1)
  r=self.http.put(f'/api/blob/{h1}',headers=self.alice_h,content=d1)
  self.assertEqual(r.status_code,200,r.text)
  self.ok(self.rpc(self.alice_h,'check_interference',project_id=self.proj,base_revision=0,edits=[{'path':'a.txt','hash':h1}]))
  cp=self.ok(self.rpc(self.alice_h,'checkpoint',project_id=self.proj,base_revision=0,summary='http staged',hashes={'a.txt':h1}))
  self.assertEqual(cp['revision'],1)

  # 2. upload_part -> patch_files (regular person key over /api/rpc AND oc_ connector key via store/MCP path)
  d2=b'uploaded via upload_part by alice '+self.t.encode(); h2=sha(d2)
  up=self.ok(self.rpc(self.alice_h,'upload_part',hash=h2,part=0,parts=1,content_base64=enc(d2)))
  self.assertTrue(up['complete'])
  pf=self.ok(self.rpc(self.alice_h,'patch_files',project_id=self.proj,base_revision=1,summary='alice patch',edits=[{'path':'b.txt','hash':h2}]))
  self.assertEqual(pf['revision'],2)

  # oc_ connector key assigned to Alice (MCP-only key): upload_part + authorize + patch_files
  d2c=b'uploaded via upload_part by connector '+self.t.encode(); h2c=sha(d2c)
  upc=store.upload_part(self.oc_id,h2c,0,1,enc(d2c))
  self.assertTrue(upc['complete'])
  store.authorize(self.oc_id,'patch_files',{'project_id':self.proj,'edits':[{'path':'bc.txt','hash':h2c}]})
  pfc=store.patch_files(self.proj,2,'connector patch',[{'path':'bc.txt','hash':h2c}],auth=self.oc_id)
  self.assertEqual(pfc['revision'],3)

  # 3. put_blob_file (exempt project streaming upload) -> checkpoint
  d3=b'exempt streaming upload '+self.t.encode(); h3=sha(d3)
  r3=self.http.put(f'/api/blob/{h3}?project={self.exempt}',headers=self.alice_h,content=d3)
  self.assertEqual(r3.status_code,200,r3.text)
  cp3=self.ok(self.rpc(self.alice_h,'checkpoint',project_id=self.exempt,base_revision=0,summary='exempt staged',hashes={'c.bin':h3}))
  self.assertEqual(cp3['revision'],1)

  # 4. multipart upload (blob_part_put + blob_finish) -> checkpoint
  p0,p1=b'part-zero-'+self.t.encode(),b'part-one-'+self.t.encode()
  d4=p0+p1; h4=sha(d4)
  self.assertEqual(self.http.put(f'/api/blob/{h4}?project={self.exempt}&part=0&parts=2',headers=self.alice_h,content=p0).status_code,200)
  self.assertEqual(self.http.put(f'/api/blob/{h4}?project={self.exempt}&part=1&parts=2',headers=self.alice_h,content=p1).status_code,200)
  fin=self.ok(self.rpc(self.alice_h,'blob_finish',hash=h4))
  self.assertTrue(fin['complete'])
  cp4=self.ok(self.rpc(self.alice_h,'checkpoint',project_id=self.exempt,base_revision=1,summary='parts staged',hashes={'d.bin':h4}))
  self.assertEqual(cp4['revision'],2)

  # 5. blob_delta_put (including when target hash is already stored elsewhere) -> staged_by recorded for multi-user key
  base=b'base-content-'*200+self.t.encode()
  new=base[:2000]+b'delta-tail-'+self.t.encode()
  h_base,h_new=sha(base),sha(new)
  store.put_blob(h_new,new)  # pre-stored by owner (not in Alice's projects yet)
  self.ok(self.rpc(self.alice_h,'checkpoint',project_id=self.proj,base_revision=3,summary='seed base',files={'base.bin':enc(base)}))
  res=store.blob_delta_put(h_new,h_base,len(new),_delta(('C',0,2000),new[2000:]),self.alice_tok['id'])
  self.assertTrue(res['stored'])
  self.assertEqual(store.allowed_hashes(self.alice_tok['id'],[h_new]),{h_new})
  cp5=self.ok(self.rpc(self.alice_h,'checkpoint',project_id=self.proj,base_revision=4,summary='delta staged',hashes={'new.bin':h_new}))
  self.assertEqual(cp5['revision'],5)

  # 6. Cross-user isolation still holds: Bob cannot commit an unshared owner blob he never uploaded
  secret=b'owner-only-secret-'+self.t.encode(); h_sec=sha(secret)
  store.put_blob(h_sec,secret)
  r_deny=self.rpc(self.bob_h,'checkpoint',project_id=self.proj,base_revision=5,summary='steal',hashes={'s.txt':h_sec})
  self.assertEqual(r_deny.status_code,403)
  self.assertIn('Upload the referenced files',r_deny.text)


class P0MultipartIsolationAndOracleTests(_ServerMixin,unittest.TestCase):
 """P0.5b/c: per-device big_blobs/big_parts isolation, allowed_hashes oracle/lockout fixes, and automatic schema migration."""

 def setUp(self):
  self.t=tag()
  self.addCleanup(self._cleanup)
  self.p_secret=store.create_project('P0Secret '+self.t)['id']
  self.p_exempt=store.create_project('P0Exempt '+self.t)['id']
  self.p_restr=store.create_project('P0Restr '+self.t)['id']
  store.project_limit(self.p_exempt,True)
  store.project_limit(self.p_restr,True)
  self.restr=store.tokens_create('Restr '+self.t)
  store.device_restrict(self.restr['id'],True)
  store.access_grant(self.p_restr,self.restr['id'],True)
  self.restr_h={'Authorization':'Bearer '+self.restr['token']}
  self.other=store.tokens_create('Other '+self.t)
  store.device_restrict(self.other['id'],True)
  store.access_grant(self.p_restr,self.other['id'],True)
  self.other_h={'Authorization':'Bearer '+self.other['token']}

 def _cleanup(self):
  for p in (self.p_exempt,self.p_restr):
   try: store.project_limit(p,False)
   except Exception: pass

 def test_cross_device_blob_finish_hijack_and_part_wipe_blocked(self):
  # Attack 1: Owner stages all parts of h_victim; restricted key tries blob_finish(h_victim) to hijack staged_by & download
  p0,p1=b'VICTIM_PART_ZERO_'+self.t.encode(),b'VICTIM_PART_ONE_SECRET_'+self.t.encode()
  full=p0+p1; h_victim=sha(full)
  self.assertEqual(self.http.put(f'/api/blob/{h_victim}?project={self.p_exempt}&part=0&parts=2',headers=self.web,content=p0).status_code,200)
  self.assertEqual(self.http.put(f'/api/blob/{h_victim}?project={self.p_exempt}&part=1&parts=2',headers=self.web,content=p1).status_code,200)
  # Restricted key cannot see owner's in-progress parts or finish them
  self.assertEqual(store.blob_parts(h_victim,self.restr['id']),{'complete':False,'parts':0,'have':[]})
  r_hijack=self.rpc(self.restr_h,'blob_finish',hash=h_victim)
  self.assertEqual(r_hijack.status_code,400,r_hijack.text)
  self.assertIn('Parts are missing',r_hijack.text)
  self.assertEqual(self.http.get(f'/api/blob/{h_victim}',headers=self.restr_h).status_code,404)
  # Owner can still finish cleanly
  self.assertEqual(store.blob_finish(None,h_victim),{'hash':h_victim,'size':len(full),'complete':True})
  self.assertEqual(b''.join(store.iter_blob(h_victim)),full)

  # Attack 2: DoS wiping another device's in-progress upload by sending a different `parts` count
  a0,a1=b'DOS_PART_A_'+self.t.encode(),b'DOS_PART_B_'+self.t.encode()
  h_dos=sha(a0+a1)
  self.assertEqual(self.http.put(f'/api/blob/{h_dos}?project={self.p_exempt}&part=0&parts=2',headers=self.web,content=a0).status_code,200)
  self.assertEqual(store.blob_parts(h_dos)['have'],[0])
  self.ok(self.rpc(self.restr_h,'upload_part',hash=h_dos,part=1,parts=3,content_base64=enc(b'attacker')))
  # Owner's upload is completely untouched
  self.assertEqual(store.blob_parts(h_dos),{'complete':False,'parts':2,'have':[0]})
  self.assertEqual(self.http.put(f'/api/blob/{h_dos}?project={self.p_exempt}&part=1&parts=2',headers=self.web,content=a1).status_code,200)
  self.assertEqual(store.blob_finish(None,h_dos)['size'],len(a0+a1))
  self.assertEqual(b''.join(store.iter_blob(h_dos)),a0+a1)

 def test_inaccessible_blob_oracle_hidden_and_possession_proof_unlocks_commit(self):
  secret=b'TOP_SECRET_OWNER_FILE_CONTENT_'+self.t.encode()
  h_sec=sha(secret)
  self.ok(self.rpc(self.web,'checkpoint',project_id=self.p_secret,base_revision=0,summary='secret',files={'secret.txt':enc(secret)}))
  # 1. blobs_missing hides it
  self.assertEqual(self.ok(self.rpc(self.restr_h,'blobs_missing',hashes=[h_sec]))['missing'],[h_sec])
  # 2. blob_parts hides it (for both store call, RPC, and attempted device_id spoofing over RPC)
  self.assertEqual(store.blob_parts(h_sec,self.restr['id']),{'complete':False,'parts':0,'have':[]})
  self.assertEqual(self.ok(self.rpc(self.restr_h,'blob_parts',hash=h_sec)),{'complete':False,'parts':0,'have':[]})
  self.assertEqual(self.ok(self.rpc(self.restr_h,'blob_parts',hash=h_sec,device_id='')),{'complete':False,'parts':0,'have':[]})
  # 3. upload_part with invalid base64 does NOT leak complete=True or size
  r_bad=self.rpc(self.restr_h,'upload_part',hash=h_sec,part=0,parts=1,content_base64='NOT_VALID_BASE64!!!')
  self.assertEqual(r_bad.status_code,400,r_bad.text)
  self.assertNotIn(str(len(secret)),r_bad.text)
  # 4. upload_part with wrong bytes fails hash check and does not grant access
  r_wrong=self.rpc(self.restr_h,'upload_part',hash=h_sec,part=0,parts=1,content_base64=enc(b'guess'))
  self.assertEqual(r_wrong.status_code,400,r_wrong.text)
  self.assertEqual(self.http.get(f'/api/blob/{h_sec}',headers=self.restr_h).status_code,404)
  # 5. Uploading the REAL bytes proves SHA-256 possession, records staged_by, and unlocks commit (no lockout!)
  r_ok=self.ok(self.rpc(self.restr_h,'upload_part',hash=h_sec,part=0,parts=1,content_base64=enc(secret)))
  self.assertEqual(r_ok,{'hash':h_sec,'complete':True,'size':len(secret)})
  cp=self.ok(self.rpc(self.restr_h,'checkpoint',project_id=self.p_restr,base_revision=0,summary='same content',hashes={'same.txt':h_sec}))
  self.assertEqual(cp['revision'],1)

  # 6. Same proof-of-possession flow via multipart blob_part_put + blob_finish for an already-completed big_blob
  big=os.urandom(3000); h_big=sha(big)
  store.blob_part_put(h_big,0,2,big[:1500]); store.blob_part_put(h_big,1,2,big[1500:])
  store.blob_finish(None,h_big)
  # Restricted `other` key cannot see h_big yet
  self.assertEqual(store.blob_parts(h_big,self.other['id']),{'complete':False,'parts':0,'have':[]})
  # Uploading wrong parts fails without damaging owner's completed big_blob
  store.blob_part_put(h_big,0,2,b'x'*1500,self.other['id']); store.blob_part_put(h_big,1,2,b'y'*1500,self.other['id'])
  with self.assertRaisesRegex(ValueError,'does not match'): store.blob_finish(self.other['id'],h_big)
  self.assertEqual(b''.join(store.iter_blob(h_big)),big)
  # Uploading real parts proves possession, records staged_by, cleans temporary parts, and lets `other` commit
  store.blob_part_put(h_big,0,2,big[:1500],self.other['id']); store.blob_part_put(h_big,1,2,big[1500:],self.other['id'])
  self.assertEqual(store.blob_finish(self.other['id'],h_big),{'hash':h_big,'size':len(big),'complete':True})
  self.assertEqual(store.allowed_hashes(self.other['id'],[h_big]),{h_big})
  self.assertEqual(b''.join(store.iter_blob(h_big)),big)

 def test_reupload_after_later_restriction_does_not_corrupt_completed_big_blob(self):
  dev=store.tokens_create('LaterRestr '+self.t)
  data=os.urandom(2400); h=sha(data)
  # Upload and finish while unrestricted
  store.blob_part_put(h,0,2,data[:1200],dev['id'])
  store.blob_part_put(h,1,2,data[1200:],dev['id'])
  self.assertEqual(store.blob_finish(dev['id'],h)['size'],len(data))
  # Admin later restricts dev without granting it any project containing h
  store.device_restrict(dev['id'],True)
  self.assertEqual(store.blob_parts(h,dev['id']),{'complete':False,'parts':0,'have':[]})
  # Re-uploading wrong bytes must NOT overwrite or delete the completed big_parts!
  store.blob_part_put(h,0,2,b'wrong0',dev['id']); store.blob_part_put(h,1,2,b'wrong1',dev['id'])
  with self.assertRaisesRegex(ValueError,'does not match'): store.blob_finish(dev['id'],h)
  self.assertEqual(b''.join(store.iter_blob(h)),data)
  # Re-uploading real bytes proves possession and leaves completed data intact
  store.blob_part_put(h,0,2,data[:1200],dev['id']); store.blob_part_put(h,1,2,data[1200:],dev['id'])
  self.assertEqual(store.blob_finish(dev['id'],h),{'hash':h,'size':len(data),'complete':True})
  self.assertEqual(store.allowed_hashes(dev['id'],[h]),{h})
  self.assertEqual(b''.join(store.iter_blob(h)),data)

 def test_old_schema_big_blobs_and_big_parts_migration(self):
  tmp=tempfile.mkdtemp(prefix='p0-migrate-parts-')
  self.addCleanup(shutil.rmtree,tmp,True)
  db_path=os.path.join(tmp,'old.db')
  c=sqlite3.connect(db_path)
  c.row_factory=sqlite3.Row
  try:
   # 1. Legacy pre-P0.5 schema (PK on hash alone, no device_id column): startup MUST be zero-copy and leave big_blobs/big_parts untouched
   c.executescript('''
   CREATE TABLE blobs(hash TEXT PRIMARY KEY,data BLOB NOT NULL,created REAL);
   CREATE TABLE big_blobs(hash TEXT PRIMARY KEY,size INTEGER NOT NULL,parts INTEGER NOT NULL,created REAL NOT NULL,complete REAL,device TEXT);
   CREATE TABLE big_parts(hash TEXT NOT NULL,seq INTEGER NOT NULL,data BLOB NOT NULL,PRIMARY KEY(hash,seq));
   ''')
   now=time.time()
   h_done=sha(b'done0done1'); h_legacy_inc=sha(b'inc0inc1')
   c.execute('INSERT INTO big_blobs VALUES(?,?,?,?,?,?)',(h_done,10,2,now,now,'old-dev'))
   c.executemany('INSERT INTO big_parts VALUES(?,?,?)',[(h_done,0,b'done0'),(h_done,1,b'done1')])
   c.execute('INSERT INTO big_blobs VALUES(?,?,?,?,?,?)',(h_legacy_inc,0,2,now,None,'dev-a'))
   c.execute('INSERT INTO big_parts VALUES(?,?,?)',(h_legacy_inc,0,b'inc0'))
   c.commit()
   before_sql={r[0]:r[1] for r in c.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND name IN ('big_blobs','big_parts')")}
   before_rowids=[(r[0],r[1],r[2]) for r in c.execute('SELECT rowid,hash,seq FROM big_parts ORDER BY hash,seq')]
   # Run schema ensure twice to verify idempotency and zero-copy (no DROP/recreate of big_blobs or big_parts)
   with c: _parts._ensure_parts_schema(c)
   with c: _parts._ensure_parts_schema(c)
   after_sql={r[0]:r[1] for r in c.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND name IN ('big_blobs','big_parts')")}
   after_rowids=[(r[0],r[1],r[2]) for r in c.execute('SELECT rowid,hash,seq FROM big_parts ORDER BY hash,seq')]
   self.assertEqual(after_sql,before_sql)
   self.assertEqual(after_rowids,before_rowids)
   self.assertNotIn('device_id',[r[1] for r in c.execute('PRAGMA table_info(big_blobs)')])
   self.assertNotIn('device_id',[r[1] for r in c.execute('PRAGMA table_info(big_parts)')])
   self.assertIn('device_id',[r[1] for r in c.execute('PRAGMA table_info(big_uploads)')])
   self.assertIn('device_id',[r[1] for r in c.execute('PRAGMA table_info(big_upload_parts)')])
   # Completed big_blobs row is readable via _blob_rows and _sizes without any migration copy
   self.assertEqual(store._sizes(c,[h_done,h_legacy_inc]),{h_done:10})
   rows=store._blob_rows(c,h_done)
   self.assertEqual(len(rows),2)
   got=b''.join(bytes(c.execute(f'SELECT data FROM {t} WHERE rowid=?',(rid,)).fetchone()[0]) for t,rid in rows)
   self.assertEqual(got,b'done0done1')
   # Per-device staging tables allow multiple devices to stage the same hash concurrently without touching big_blobs/big_parts
   c.execute('INSERT INTO big_uploads(device_id,hash,size,parts,created,device) VALUES(?,?,0,2,?,?)',('dev-a',h_legacy_inc,now,'dev-a'))
   c.execute('INSERT INTO big_uploads(device_id,hash,size,parts,created,device) VALUES(?,?,0,3,?,?)',('dev-b',h_legacy_inc,now,'dev-b'))
   c.execute('INSERT INTO big_upload_parts(device_id,hash,seq,data) VALUES(?,?,?,?)',('dev-a',h_legacy_inc,0,b'inc0'))
   c.execute('INSERT INTO big_upload_parts(device_id,hash,seq,data) VALUES(?,?,?,?)',('dev-b',h_legacy_inc,0,b'other'))
   c.commit()
   self.assertEqual(c.execute('SELECT count(*) FROM big_uploads WHERE hash=?',(h_legacy_inc,)).fetchone()[0],2)
  finally:
   c.close()

  # 2. Already-migrated rev-314/315 DB (device_id column present on big_blobs/big_parts): reads work gracefully without rewriting big_parts
  db_314=os.path.join(tmp,'rev314.db')
  c2=sqlite3.connect(db_314)
  c2.row_factory=sqlite3.Row
  try:
   c2.executescript('''
   CREATE TABLE blobs(hash TEXT PRIMARY KEY,data BLOB NOT NULL,created REAL);
   CREATE TABLE big_blobs(device_id TEXT NOT NULL DEFAULT '',hash TEXT NOT NULL,size INTEGER NOT NULL,parts INTEGER NOT NULL,created REAL NOT NULL,complete REAL,device TEXT,PRIMARY KEY(device_id,hash));
   CREATE TABLE big_parts(device_id TEXT NOT NULL DEFAULT '',hash TEXT NOT NULL,seq INTEGER NOT NULL,data BLOB NOT NULL,PRIMARY KEY(device_id,hash,seq));
   ''')
   now=time.time()
   h_314=sha(b'partApartB')
   c2.execute('INSERT INTO big_blobs VALUES(?,?,?,?,?,?,?)',('dev-orig',h_314,10,2,now,now,'dev-orig'))
   c2.executemany('INSERT INTO big_parts VALUES(?,?,?,?)',[('dev-orig',h_314,0,b'partA'),('dev-orig',h_314,1,b'partB')])
   c2.execute('INSERT INTO big_blobs VALUES(?,?,?,?,?,?,?)',('dev-other',h_314,0,2,now,None,'dev-other'))
   c2.execute('INSERT INTO big_parts VALUES(?,?,?,?)',('dev-other',h_314,0,b'junk'))
   c2.commit()
   with c2: _parts._ensure_parts_schema(c2)
   rows=store._blob_rows(c2,h_314)
   got=b''.join(bytes(c2.execute(f'SELECT data FROM {t} WHERE rowid=?',(rid,)).fetchone()[0]) for t,rid in rows)
   self.assertEqual(got,b'partApartB')
   self.assertEqual(store._drop_blobs(c2,[h_314],False),10)
  finally:
   c2.close()

 def test_gc_blobs_collects_only_stale_device_upload(self):
  data=os.urandom(2000); h=sha(data)
  store.blob_part_put(h,0,2,data[:1000],self.restr['id'])
  store.blob_part_put(h,0,2,data[:1000],self.other['id'])
  with store.connect() as c:
   c.execute('UPDATE big_uploads SET created=created-30*86400 WHERE device_id=? AND hash=?',(self.restr['id'],h))
  res=store.gc_blobs(dry_run=False)
  self.assertGreaterEqual(res['orphans'],1)
  self.assertEqual(store.blob_parts(h,self.restr['id']),{'complete':False,'parts':0,'have':[]})
  self.assertEqual(store.blob_parts(h,self.other['id']),{'complete':False,'parts':2,'have':[0]})
  # Clean up other's temporary upload
  with store.connect() as c:
   c.execute('DELETE FROM big_upload_parts WHERE device_id=? AND hash=?',(self.other['id'],h))
   c.execute('DELETE FROM big_uploads WHERE device_id=? AND hash=?',(self.other['id'],h))


class P0MaintainerSelfApprovalTests(_ServerMixin,unittest.TestCase):
 """P0.6: maintainers must never self-approve multi-saver held sync deploys or their own held run tasks."""

 def setUp(self):
  self.t=tag()
  self._old_mode=store.teamwork_settings()['mode']
  self._old_ab=store.teamwork_settings()['settings'].get('approvals_by','owner')
  store.hub_mode_set('multi')
  store.teamwork_settings_set({'approvals_by':'maintainers'})
  self.addCleanup(self._cleanup)
  self.alice=store.person_add('Alice '+self.t,'maintainer')
  self.bob=store.person_add('Bob '+self.t,'member')
  self.charlie=store.person_add('Charlie '+self.t,'maintainer')
  self.home=store.tokens_create('OwnerProd '+self.t)
  self.alice_k1=store.tokens_create('AliceLaptop '+self.t,user=self.alice['id'])
  self.alice_k2=store.tokens_create('AliceDesktop '+self.t,user=self.alice['id'])
  self.bob_k=store.tokens_create('BobLaptop '+self.t,user=self.bob['id'])
  self.charlie_k=store.tokens_create('CharlieLaptop '+self.t,user=self.charlie['id'])
  self.home_h={'Authorization':'Bearer '+self.home['token']}
  self.alice_h={'Authorization':'Bearer '+self.alice_k1['token']}
  self.bob_h={'Authorization':'Bearer '+self.bob_k['token']}
  self.proj=store.create_project('P0Approve '+self.t)['id']
  store.home_set(self.proj,self.home['id'])
  for u,role in ((self.alice['id'],'maintainer'),(self.bob['id'],'member'),(self.charlie['id'],'maintainer')):
   store.project_member_set(self.proj,u,role)

 def _cleanup(self):
  try: store.deploy_rule_set(self.proj,'')
  except Exception: pass
  with store.connect() as c:
   c.execute("UPDATE tasks SET status='skipped' WHERE project=? AND status='held'",(self.proj,))
  store.hub_mode_set('multi')
  store.teamwork_settings_set({'approvals_by':self._old_ab})
  store.hub_mode_set(self._old_mode,confirm=True)

 def _seed_pulled_rev1(self):
  self.ok(self.rpc(self.web,'checkpoint',project_id=self.proj,base_revision=0,summary='init',files={'init.txt':enc('v1')}))
  claimed=store.tasks_claim(self.home['id'])
  sync=[t for t in claimed if t['project']==self.proj and t['kind']=='sync'][0]
  store.tasks_report(self.home['id'],sync['id'],'done','Pulled revision 0 -> 1')

 def test_multi_saver_held_sync_blocks_maintainer_self_approval(self):
  self._seed_pulled_rev1()
  # Bob saves rev 2 (held: foreign work to owner's home), then Alice saves rev 3 (folded into same held task)
  self.ok(self.rpc(self.bob_h,'checkpoint',project_id=self.proj,base_revision=1,summary='bob change',files={'a.txt':enc('bob')}))
  self.ok(self.rpc(self.alice_h,'checkpoint',project_id=self.proj,base_revision=2,summary='alice change',files={'b.txt':enc('alice')}))
  [held]=[i for i in store.approvals_inbox()['waiting'] if i['kind']=='deploy' and i['project']==self.proj]
  self.assertEqual(held['revision'],3)
  # Neither Alice's first key nor her second key can see or approve it
  for k in (self.alice_k1['id'],self.alice_k2['id']):
   mine=store.approvals_mine(k)
   self.assertNotIn(held['id'],[i['id'] for i in mine['waiting']])
   with self.assertRaisesRegex(ValueError,'not yours to decide'):
    store.approval_decide_mine(k,held['id'],'approve',revision=3)
  # Even if Alice's original key is revoked, Alice's second key STILL cannot self-approve (person ID tracked in actors)
  store.tokens_revoke(self.alice_k1['id'])
  self.assertNotIn(held['id'],[i['id'] for i in store.approvals_mine(self.alice_k2['id'])['waiting']])
  with self.assertRaisesRegex(ValueError,'not yours to decide'):
   store.approval_decide_mine(self.alice_k2['id'],held['id'],'approve',revision=3)
  # Unrelated maintainer Charlie CAN see and approve it
  c_mine=store.approvals_mine(self.charlie_k['id'])
  self.assertIn(held['id'],[i['id'] for i in c_mine['waiting']])
  dec=store.approval_decide_mine(self.charlie_k['id'],held['id'],'approve',revision=3)
  self.assertEqual((dec['decision'],dec['revision']),('approved',3))

 def test_held_run_task_blocks_maintainer_self_approval(self):
  self._seed_pulled_rev1()
  store.deploy_rule_set(self.proj,'approve')
  t=self.ok(self.rpc(self.alice_h,'task_create',project_id=self.proj,target=self.alice_k1['id'],kind='run',name='deploy'))
  self.assertEqual(t['status'],'held')
  item_id='deploy:'+t['id']
  # Alice cannot see or approve via either of her keys
  for k in (self.alice_k1['id'],self.alice_k2['id']):
   self.assertNotIn(item_id,[i['id'] for i in store.approvals_mine(k)['waiting']])
   with self.assertRaisesRegex(ValueError,'not yours to decide'):
    store.approval_decide_mine(k,item_id,'approve',revision=1)
  # Unrelated maintainer Charlie CAN approve it
  self.assertIn(item_id,[i['id'] for i in store.approvals_mine(self.charlie_k['id'])['waiting']])
  dec=store.approval_decide_mine(self.charlie_k['id'],item_id,'approve',revision=1)
  self.assertEqual(dec['decision'],'approved')

 def test_declined_maintainer_save_still_blocked_when_another_person_saves_on_top(self):
  self._seed_pulled_rev1()
  # Alice saves rev 2 -> held -> owner declines it (deploy_heads.pulled remains 1)
  self.ok(self.rpc(self.alice_h,'checkpoint',project_id=self.proj,base_revision=1,summary='alice rev2',files={'x.txt':enc('alice2')}))
  [t1]=[i for i in store.approvals_inbox()['waiting'] if i['kind']=='deploy' and i['project']==self.proj]
  store.approval_decline(t1['id'])
  # Bob saves rev 3 -> brand new held deploy that would ship rev 1 -> 3 (including Alice's rev 2)
  self.ok(self.rpc(self.bob_h,'checkpoint',project_id=self.proj,base_revision=2,summary='bob rev3',files={'y.txt':enc('bob3')}))
  [t2]=[i for i in store.approvals_inbox()['waiting'] if i['kind']=='deploy' and i['project']==self.proj]
  self.assertNotEqual(t1['id'],t2['id'])
  self.assertNotIn(t2['id'],[i['id'] for i in store.approvals_mine(self.alice_k1['id'])['waiting']])
  with self.assertRaisesRegex(ValueError,'not yours to decide'):
   store.approval_decide_mine(self.alice_k1['id'],t2['id'],'approve',revision=3)
  # Charlie can approve it
  self.assertEqual(store.approval_decide_mine(self.charlie_k['id'],t2['id'],'approve',revision=3)['decision'],'approved')

 def test_tasks_migration_and_preexisting_null_actors_fallback(self):
  # 1. Verify _ensure_tasks_schema migrates an old tasks table lacking `actors` cleanly and idempotently
  tmp=tempfile.mkdtemp(prefix='p0-migrate-tasks-')
  self.addCleanup(shutil.rmtree,tmp,True)
  c=sqlite3.connect(os.path.join(tmp,'old_tasks.db'))
  try:
   c.execute('CREATE TABLE tasks(id TEXT PRIMARY KEY,project TEXT NOT NULL,target TEXT NOT NULL,kind TEXT NOT NULL,name TEXT NOT NULL,revision INTEGER,status TEXT NOT NULL,created REAL NOT NULL,created_by TEXT NOT NULL,claimed REAL,finished REAL,result TEXT)')
   c.execute("INSERT INTO tasks VALUES('t1','p','dev','run','deploy',1,'held',1.0,'k1',NULL,NULL,NULL)")
   c.commit()
   with c: _tasks._ensure_tasks_schema(c)
   with c: _tasks._ensure_tasks_schema(c)
   self.assertIn('actors',[r[1] for r in c.execute('PRAGMA table_info(tasks)')])
   self.assertIsNone(c.execute("SELECT actors FROM tasks WHERE id='t1'").fetchone()[0])
  finally:
   c.close()

  # 2. Simulate pre-migration rows (actors=NULL) in live DB for BOTH multi-saver sync and held run
  self._seed_pulled_rev1()
  self.ok(self.rpc(self.bob_h,'checkpoint',project_id=self.proj,base_revision=1,summary='bob',files={'a.txt':enc('1')}))
  self.ok(self.rpc(self.alice_h,'checkpoint',project_id=self.proj,base_revision=2,summary='alice',files={'b.txt':enc('2')}))
  store.deploy_rule_set(self.proj,'approve')
  t_run=self.ok(self.rpc(self.alice_h,'task_create',project_id=self.proj,target=self.alice_k1['id'],kind='run',name='deploy'))
  with store.connect() as c:
   c.execute('UPDATE tasks SET actors=NULL WHERE project=?',(self.proj,))
  # Both pre-migration rows must still block Alice (and allow Charlie)
  alice_ids=[i['id'] for i in store.approvals_mine(self.alice_k1['id'])['waiting']]
  self.assertNotIn('deploy:'+t_run['id'],alice_ids)
  sync_items=[i for i in store.approvals_inbox()['waiting'] if i['kind']=='deploy' and i['project']==self.proj and i['id']!='deploy:'+t_run['id']]
  self.assertEqual(len(sync_items),1)
  self.assertNotIn(sync_items[0]['id'],alice_ids)
  charlie_ids=[i['id'] for i in store.approvals_mine(self.charlie_k['id'])['waiting']]
  self.assertIn('deploy:'+t_run['id'],charlie_ids)
  self.assertIn(sync_items[0]['id'],charlie_ids)
