"""Backups, alerts and per-computer modes."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hubstore import computer_use

class BackupAlertModeTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app); cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self):
  self.dir=Path(tempfile.mkdtemp()); self.saved=store.BACKUP_DIR,store.BACKUP_KEEP,store.BACKUP_HOURS,store.SILENT_MINUTES,store.STARTED
  store.BACKUP_DIR=self.dir; self.clear()
 def tearDown(self):
  store.BACKUP_DIR,store.BACKUP_KEEP,store.BACKUP_HOURS,store.SILENT_MINUTES,store.STARTED=self.saved; self.clear()
 def clear(self):
  with store.connect() as c: c.execute("DELETE FROM meta WHERE key LIKE 'backup%' OR key LIKE 'alert:%'")
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def ids(self): return {a['id'] for a in store.alerts()}
 def test_backup_is_a_restorable_copy_and_old_ones_are_pruned(self):
  p=store.create_project('backup '+tag())['id']; save(p,{'a.txt':'kept'})
  made=store.backup_now(); copy=self.dir/made['name']; self.assertTrue(store.BACKUP_RE.fullmatch(made['name']))
  self.assertEqual([f.name for f in self.dir.iterdir()],[made['name']])  # no partial file and no -wal beside it
  c=sqlite3.connect(copy)
  try: self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok'); self.assertEqual(c.execute('SELECT revision FROM projects WHERE id=?',(p,)).fetchone()[0],1)
  finally: c.close()
  state=store.hub_status()['backup']; self.assertEqual((state['count'],state['last_error']),(1,'')); self.assertGreater(state['last_ok'],0); self.assertGreater(state['bytes'],0)
  store.BACKUP_KEEP=2
  for stamp in ('20200101-000000','20200102-000000','20200103-000000'): (self.dir/f'hub-{stamp}.sqlite3').write_bytes(copy.read_bytes())
  (self.dir/'notes.txt').write_text('mine')
  store.backup_now(); names=[b['name'] for b in store.backups_list()]
  self.assertEqual(len(names),2); self.assertNotIn('hub-20200101-000000.sqlite3',names); self.assertTrue((self.dir/'notes.txt').exists())  # only its own files are pruned
 def test_failed_backup_is_recorded_and_raises_an_alert_until_one_succeeds(self):
  with unittest.mock.patch.object(store,'_backup_check',side_effect=ValueError('the copy failed the integrity check')):
   with self.assertRaisesRegex(ValueError,'Backup failed: the copy failed'): store.backup_now()
  self.assertEqual(list(self.dir.iterdir()),[]); self.assertIn('backup-failed',self.ids())
  self.assertIn('integrity check',' '.join(store.hub_status()['warnings']))
  store.backup_now(); self.assertNotIn('backup-failed',self.ids())
 def test_schedule_and_overdue_alert(self):
  store.BACKUP_HOURS=24; self.assertTrue(store.backup_due()); store.backup_now(); self.assertFalse(store.backup_due())
  with store.connect() as c: store._meta_set(c,'backup_ok',time.time()-49*3600); store._meta_set(c,'backup_attempt',time.time()-49*3600)
  store.STARTED=time.time()-50*3600; self.assertTrue(store.backup_due()); self.assertIn('backup-stale',self.ids())
  store.BACKUP_HOURS=0; self.assertFalse(store.backup_due()); self.assertNotIn('backup-stale',self.ids())  # schedule off: no nagging
 def test_backups_are_admin_only_and_never_downloadable(self):
  t=store.tokens_create('bk-'+tag()); h={'Authorization':'Bearer '+t['token']}
  for op in ('backup_now','backups_list','device_mode_set'): self.assertEqual(self.rpc(h,op).json()['error'],'Unknown operation')
  made=self.rpc(self.web,'backup_now'); self.assertEqual(made.status_code,200,made.text)
  listed=self.rpc(self.web,'backups_list').json(); self.assertEqual(set(listed[0]),{'name','bytes','created'})
  self.assertEqual(self.http.get('/backups/'+listed[0]['name'],headers=self.web).status_code,404)
 def test_silent_home_device_alert_and_tick_reports_changes_once(self):
  p=store.create_project('home '+tag())['id']; save(p,{'a.txt':'1'}); t=store.tokens_create('home-'+tag()); store.home_set(p,t['id'])
  store.SILENT_MINUTES=15; store.STARTED=time.time()-3600; store.BACKUP_HOURS=0; computer_use._CU_CLOCK[:]=[None,0.0]
  key='home-silent:'+t['id']; self.assertIn(key,self.ids())  # never seen
  lines=store.alerts_tick(); self.assertTrue(any(t['label'] in l for l in lines)); self.assertEqual([l for l in store.alerts_tick() if t['label'] in l or key in l],[])  # told once
  since=next(a['since'] for a in store.alerts() if a['id']==key); time.sleep(0.01); self.assertEqual(next(a['since'] for a in store.alerts() if a['id']==key),since)
  with store.connect() as c: c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time(),t['id']))
  self.assertNotIn(key,self.ids()); self.assertIn(f"Resolved: {t['label']} is back",store.alerts_tick())   # 1.262.0: by its name
  store.STARTED=time.time();
  with store.connect() as c: c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time()-7200,t['id']))
  self.assertNotIn(key,self.ids())  # just restarted: give devices time to check in
  store.tokens_revoke(t['id'])
 def test_receivers_get_alerts_but_restricted_keys_do_not(self):
  t=store.tokens_create('al-'+tag()); h={'Authorization':'Bearer '+t['token']}
  with unittest.mock.patch.object(store,'LOW_DISK',1<<62):
   got=self.rpc(h,'alerts_pending').json(); self.assertIn('disk-low',[a['id'] for a in got]); self.assertEqual(set(got[0]),{'id','level','text','since'})
   store.device_restrict(t['id']); self.assertEqual(self.rpc(h,'alerts_pending').json(),[])
  self.assertEqual(self.rpc(self.web,'alerts_pending').json()['error'],'Unknown operation')
 def test_portal_sets_a_mode_and_the_client_receives_it_at_check_in(self):
  t=store.tokens_create('mode-'+tag()); h={'Authorization':'Bearer '+t['token']}; info={'hostname':'pc','client':'aihub-9.9'}
  self.assertNotIn('modes',self.rpc(h,'device_register',info=info).json())
  self.assertEqual(self.rpc(self.web,'device_mode_set',id=t['id'],handoffs='auto',launch='terminal').json(),{'handoffs':'auto','launch':'terminal'})
  self.assertEqual(self.rpc(h,'device_register',info=info).json()['modes'],{'handoffs':'auto','launch':'terminal'})
  self.assertEqual(next(x for x in store.tokens_list() if x['id']==t['id'])['modes'],{'handoffs':'auto','launch':'terminal'})
  self.assertEqual(self.rpc(self.web,'device_mode_set',id=t['id'],handoffs='',launch='desktop').json(),{'launch':'desktop'})  # empty: left to the computer
  self.assertEqual(self.rpc(self.web,'device_mode_set',id=t['id'],handoffs='loud').status_code,400)
  self.assertEqual(self.rpc(self.web,'device_mode_set',id='nope',launch='auto').status_code,400)
  store.tokens_revoke(t['id'])
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM client_modes WHERE device=?',(t['id'],)).fetchone())
 def test_headless_report_states_are_accepted(self):
  p=store.create_project('hl '+tag())['id']; save(p,{'a.txt':'1'}); a=store.tokens_create('hla-'+tag())['id']; b=store.tokens_create('hlb-'+tag())['id']
  h=store.handoff_create(a,p,to=b); store.handoff_claim(b,h['id'])
  for state in ('running','done'): store.handoff_report(b,h['id'],state,'codex')
  self.assertEqual(store.handoffs_sent(a)[0]['progress'],'done')
