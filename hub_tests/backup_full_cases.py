"""Full backups (hub 1.104.0, hubstore/backup_full.py): every backup carries its label, the full restore test opens a backup and checks it file
by file, encrypted backups may carry the sealed-secrets key, the computer that holds off-disk copies reports what it keeps, and on a hub for
more than one person only the owner's own computers may hold copies of the whole hub."""
from hub_tests.fixtures import *  # noqa: F401,F403
import shutil
from hubstore import backup_check, backup_full, offsite_crypt, sealed
from hub_tests.teamwork_users_cases import single

class FullBackupTests(unittest.TestCase):
 def setUp(self):
  self.root=Path(tempfile.mkdtemp()); self.saved=store.BACKUP_DIR; store.BACKUP_DIR=self.root/'backups'; self.t=tag()
  with store.connect() as c:
   self.kept={k:(c.execute('SELECT value FROM meta WHERE key=?',(k,)).fetchone() or [None])[0] for k in ('backup_full','backup_test','offsite','offsite_key_saved','atrest')}
 def tearDown(self):
  store.BACKUP_DIR=self.saved; shutil.rmtree(self.root,ignore_errors=True)
  with store.connect() as c:
   for k,v in self.kept.items():
    if v is None: c.execute('DELETE FROM meta WHERE key=?',(k,))
    else: c.execute('INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(k,v))
   c.execute("DELETE FROM meta WHERE key LIKE 'offsite_held:%'"); c.execute('DELETE FROM backup_info')
 def project(self,files):
  p=store.create_project('Full backup '+self.t+tag())['id']; save(p,files); return p
 def plain_copy(self,name=None):
  name=name or store.backups_list()[0]['name']; src=store.BACKUP_DIR/name; out=self.root/('open-'+tag()+'.sqlite3')
  if name.endswith('.aihb'):
   key=offsite_crypt.parse_recovery(store.offsite_key()['recovery_key']); offsite_crypt.decrypt_file(src,out,key)
  else: shutil.copyfile(src,out)
  return out
 def encrypted(self):
  with store.connect() as c: c.execute("INSERT INTO meta VALUES('offsite_key_saved','1') ON CONFLICT(key) DO UPDATE SET value=excluded.value")
  store.atrest_set(on=True,backups=True)

 def test_each_backup_carries_its_label_and_the_hub_keeps_it(self):
  p=self.project({'a.txt':'one','b/c.txt':'two'})
  made=store.backup_now()
  copy=sqlite3.connect(self.plain_copy())
  label=json.loads(copy.execute("SELECT value FROM meta WHERE key='backup_label'").fetchone()[0]); copy.close()
  self.assertEqual((label['format'],label['kind']),(1,'full'))
  self.assertEqual(label['hub'],backup_full._bf_version()); self.assertTrue(label['hub'])
  with store.connect() as c: projects=c.execute('SELECT count(*) FROM projects').fetchone()[0]
  self.assertEqual(label['counts']['projects'],projects); self.assertGreaterEqual(label['counts']['files'],2)
  self.assertIn(label['secrets'],('carried','enter again'))
  got=store.backup_full_get()
  self.assertEqual(got['backups'][0]['name'],made['name']); self.assertEqual(got['backups'][0]['label']['counts'],label['counts'])
  self.assertNotIn(str(store.BACKUP_DIR),json.dumps(got))   # no path
  self.assertTrue(p)

 def test_the_full_restore_test_passes_and_finds_a_missing_or_changed_file(self):
  p=self.project({'keep.txt':'kept text '+self.t,'gone.txt':'will go '+self.t})
  store.backup_now(); good=self.plain_copy()
  out=backup_full.deep_check(good,label_required=True)
  self.assertTrue(out['labelled']); self.assertGreaterEqual(out['files_checked'],2); self.assertGreaterEqual(out['rehashed'],1)
  # A file of a newest revision that is missing from the copy (the label is dropped so only the file check speaks)
  bad=self.root/'missing.sqlite3'; shutil.copyfile(good,bad)
  with sqlite3.connect(bad) as c:
   c.execute('DELETE FROM blobs WHERE hash=?',(sha(('will go '+self.t).encode()),)); c.execute("DELETE FROM meta WHERE key='backup_label'")
  with self.assertRaisesRegex(ValueError,'missing from the copy'): backup_full.deep_check(bad)
  with self.assertRaisesRegex(ValueError,'no label'): backup_full.deep_check(bad,label_required=True)
  # A stored file whose bytes changed no longer matches its SHA-256 (every file is read back when there are few)
  changed=self.root/'changed.sqlite3'; shutil.copyfile(good,changed)
  with sqlite3.connect(changed) as c: c.execute('UPDATE blobs SET data=? WHERE hash=?',(b'not it',sha(('kept text '+self.t).encode())))
  with unittest.mock.patch.object(backup_check,'TEST_SAMPLE',100000):
   with self.assertRaisesRegex(ValueError,'does not match its SHA-256'): backup_full.deep_check(changed)
  # A copy that holds fewer revisions than its label says
  short=self.root/'short.sqlite3'; shutil.copyfile(good,short)
  with sqlite3.connect(short) as c: c.execute('DELETE FROM checkpoints WHERE project=?',(p,))
  with self.assertRaisesRegex(ValueError,'label says'): backup_full.deep_check(short)

 def test_the_offline_verify_tool_runs_the_full_test(self):
  import contextlib, io
  from deploy import verify_backup
  self.project({'one.txt':'offline '+self.t})
  store.backup_now(); good=self.plain_copy()
  out=io.StringIO()
  with contextlib.redirect_stdout(out): self.assertEqual(verify_backup.main([str(good),'--full']),0)
  self.assertIn('Full restore test passed',out.getvalue()); self.assertIn('Made by hub '+backup_full._bf_version(),out.getvalue())
  bad=self.root/'bad.sqlite3'; shutil.copyfile(good,bad)
  with sqlite3.connect(bad) as c: c.execute('DELETE FROM blobs WHERE hash=?',(sha(('offline '+self.t).encode()),)); c.execute("DELETE FROM meta WHERE key='backup_label'")
  err=io.StringIO()
  with contextlib.redirect_stderr(err): self.assertEqual(verify_backup.main([str(bad),'--full']),1)
  self.assertIn('missing from the copy',err.getvalue()); self.assertNotIn('one.txt',err.getvalue())   # the reason, not the file name
  with contextlib.redirect_stdout(io.StringIO()): self.assertEqual(verify_backup.main([str(bad)]),0)   # the plain check still passes

 def test_an_encrypted_backup_is_tested_and_carries_secrets_only_when_asked(self):
  self.encrypted()
  try:
   self.project({'x.txt':'x'})
   made=store.backup_now(); self.assertTrue(made['name'].endswith('.aihb'))
   r=store.backup_test(wait=True); self.assertTrue(r['ok'],r); self.assertEqual(r['name'],made['name'])
   self.assertEqual(store.backup_full_get()['last_test']['name'],made['name'])
   self.assertFalse(list(backup_full.TEST_WORK.glob('*.sqlite3')))   # the opened copy is gone
   self.assertIsNone(backup_full.open_carry(self.plain_copy(),offsite_crypt.new_key()))   # off by default: nothing carried
   store.backup_full_set(carry_secrets=True); store.backup_now()
   key=offsite_crypt.parse_recovery(store.offsite_key()['recovery_key']); opened=self.plain_copy()
   self.assertEqual(backup_full.open_carry(opened,key),sealed._seal_key())
   with self.assertRaisesRegex(ValueError,'does not open'): backup_full.open_carry(opened,offsite_crypt.new_key())
   self.assertNotIn(b'web-secret',opened.read_bytes())   # the derived key, never the web token
   self.assertEqual(store.backup_full_get()['backups'][0]['label']['secrets'],'carried')
   store.atrest_set(backups=False); plain=store.backup_now()   # a plain backup never carries the key
   self.assertIsNone(backup_full.open_carry(self.plain_copy(plain['name']),key))
  finally: store.atrest_set(on=False)

 def test_a_failed_test_is_an_alert_and_the_schedule_runs_it(self):
  self.project({'s.txt':'s'}); name=store.backup_now()['name']
  with sqlite3.connect(store.BACKUP_DIR/name) as c: c.execute("UPDATE meta SET value=replace(value,'\"projects\": ','\"projects\": 9') WHERE key='backup_label'")
  r=store.backup_test(wait=True); self.assertFalse(r['ok']); self.assertIn('label says',r['error'])
  self.assertIn('backup-test',{a['id'] for a in store.alerts()})
  store.backup_full_set(test_days=0); self.assertFalse(store.backup_test_tick())
  store.backup_full_set(test_days=1)
  with unittest.mock.patch.object(backup_full,'backup_test') as run:
   self.assertTrue(store.backup_test_tick(time.time()+2*86400)); run.assert_called_once_with()
   self.assertFalse(store.backup_test_tick(time.time()))   # the last test is less than a day old
  with self.assertRaises(ValueError): store.backup_test(name='hub-19990101-000000.sqlite3')
  for bad in (dict(test_days=91),dict(test_days=True),dict(carry_secrets='yes')):
   with self.assertRaises(ValueError): store.backup_full_set(**bad)

 def test_the_drill_runs_the_full_test_and_the_computer_reports_what_it_keeps(self):
  self.project({'d.txt':'d'})
  pc=store.tokens_create('Backup holder '+self.t); other=store.tokens_create('Not the holder '+self.t)
  tid=store.offsite_set(enabled=True,targets=[{'kind':'computer','device':pc['id']}])['targets'][0]['id']
  store.offsite_run(force=True)
  with self.assertRaisesRegex(ValueError,'does not hold'): store.offsite_held(other['id'],count=1)
  name=store.offsite_pending(pc['id'])['copies'][0]['name']
  store.offsite_received(pc['id'],name,store.offsite_pending(pc['id'])['copies'][0]['sha256'])
  drill=store.offsite_drill(tid,wait=True)[tid]; self.assertTrue(drill['ok'],drill); self.assertGreaterEqual(drill['check']['files_checked'],1)
  self.assertEqual(store.offsite_held(pc['id'],count=2,newest=name,checked=2,dest_free=10**9),dict(ok=True))
  view=store.offsite_get()['targets'][0]['held']; self.assertEqual((view['count'],view['newest'],view['checked'],view['damaged']),(2,name,2,[]))
  self.assertNotIn('offsite-held:'+tid,{a['id'] for a in store.alerts()})
  store.offsite_held(pc['id'],count=2,newest=name,checked=2,damaged=[name])
  self.assertIn('offsite-held:'+tid,{a['id'] for a in store.alerts()})
  for bad in (dict(count=-1),dict(count=1,checked=2),dict(count=1,newest='../etc/passwd'),dict(count=1,damaged=['x']),dict(count=1,dest_free=-5),dict(count=True)):
   with self.assertRaises(ValueError): store.offsite_held(pc['id'],**bad)
  store.offsite_set(enabled=False,targets=[])   # a removed place: its report is forgotten
  with store.connect() as c: self.assertFalse(c.execute("SELECT 1 FROM meta WHERE key=?",('offsite_held:'+tid,)).fetchone())

 def test_on_a_hub_for_more_people_only_the_owners_computers_hold_copies(self):
  mine=store.tokens_create('Owner backup pc '+self.t)
  tid=store.offsite_set(targets=[{'kind':'computer','device':mine['id']}])['targets'][0]['id']
  store.hub_mode_set('multi'); self.addCleanup(single)
  sam=store.person_add('Backup Sam '+self.t); theirs=store.tokens_create('Sam pc '+self.t,sam['id'])
  with self.assertRaisesRegex(ValueError,"owner's own computers"): store.offsite_set(targets=[{'kind':'computer','device':theirs['id']}])
  self.assertEqual(store.offsite_held(mine['id'],count=0),dict(ok=True))   # the owner's own key still may
  with store.connect() as c: c.execute('INSERT OR REPLACE INTO token_users(token,user,set_at) VALUES(?,?,?)',(mine['id'],sam['id'],time.time()))
  try:
   self.assertEqual(store.offsite_pending(mine['id']),dict(copies=[]))   # the key is now a person's: it gets nothing
   with self.assertRaisesRegex(ValueError,'does not hold'): store.offsite_held(mine['id'],count=0)
  finally:
   with store.connect() as c: c.execute('DELETE FROM token_users WHERE token=?',(mine['id'],))
  self.assertTrue(tid)

 def test_the_portal_operations(self):
  from hubweb import audit_web, operations, portal_login
  from hubstore import access
  self.assertTrue({'backup_full_get','backup_full_set','backup_test'}<=set(operations.ADMIN))
  self.assertIn('offsite_held',operations.DEVICE); self.assertIn('offsite_held',access.READ_OPS); self.assertIn('offsite_held',audit_web._ACTS)
  self.assertIn('backup_full_set',portal_login.STEPUP); self.assertNotIn('backup_test',portal_login.STEPUP)
  self.assertIn('backup_full_get',operations.UNAUDITED)
