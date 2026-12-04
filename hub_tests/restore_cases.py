"""Hub 1.56.0: restore one project or one person from a backup (hubstore/restores.py; the ops in hubweb/operations.py; static/js/restores.js,
Settings, Data). Backups go to a temporary folder, off-disk copies to a temporary "other disk", and opened copies to a temporary work folder,
all put back after each test. Alerts are read as in alerts_people_cases: nothing reaches a real service."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import re, shutil
import store
from hubstore import restores as _rs, admins as _admins
from hub_tests.alerts_people_cases import AlertBase
from hub_tests.teamwork_users_cases import single
from hub_tests.retention_cases import reset_data
from hubweb import operations, portal_login, login_creds as lc
__all__=['RestoreSourceTests','RestoreProjectTests','RestoreGoneProjectTests','RestoreOffsiteTests','RestorePersonTests','RestoreWiringTests']
ROOT=Path(__file__).resolve().parents[1]

def head(p):
 with store.connect() as c:
  r=c.execute('SELECT k.manifest,k.metadata,p.revision FROM projects p JOIN checkpoints k ON k.project=p.id AND k.revision=p.revision WHERE p.id=?',(p,)).fetchone()
  return json.loads(r[0]),json.loads(r[1]),r[2]
def manifest(p,rev):
 with store.connect() as c: return json.loads(c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',(p,rev)).fetchone()[0])
def memories(p):
 with store.connect() as c: return {r[0]:r[1] for r in c.execute('SELECT name,body FROM memories WHERE project=?',(p,))}
def text(p,path): return base64.b64decode(store.read_file(p,path)['content_base64']).decode()

class Base(AlertBase):
 def setUp(self):
  super().setUp(); reset_data(); self.addCleanup(reset_data); self.addCleanup(single)
  self.root=Path(tempfile.mkdtemp()); self.backups=self.root/'backups'; self.disk=self.root/'other-disk'; self.disk.mkdir()
  saved=store.BACKUP_DIR,store.COPY_DIRS,store.RS_WORK
  store.BACKUP_DIR=self.backups; store.COPY_DIRS=(self.disk,); store.RS_WORK=self.root/'restore-work'; self.clear()
  def back():
   store.BACKUP_DIR,store.COPY_DIRS,store.RS_WORK=saved; self.clear(); shutil.rmtree(self.root,ignore_errors=True)
  self.addCleanup(back)
 def clear(self):
  with store.connect() as c:
   c.execute("DELETE FROM meta WHERE key LIKE 'offsite%' OR key LIKE 'alert:offsite%'"); c.execute('DELETE FROM offsite_copies')
  for d in (store.OUTBOX,store.WORK): shutil.rmtree(d,ignore_errors=True)
 def backup(self,stamp):
  """A verified backup under a chosen name (backups are named by the second they were made); returns its source id."""
  self.backups.mkdir(exist_ok=True); made=store.backup_now(); name=f'hub-{stamp}.sqlite3'
  self.assertFalse(made.get('error'),made)
  if made['name']!=name: os.replace(self.backups/made['name'],self.backups/name)
  return 'backup:'+name
 def project(self,files,name='Restore '):
  p=store.create_project(name+self.t)['id']; save(p,files); return p

class RestoreSourceTests(Base):
 def test_backups_are_listed_newest_first_and_other_sources_are_refused(self):
  old=self.backup('20261201-010101'); new=self.backup('20261202-010101')
  s=store.restore_sources()
  self.assertEqual([x['source'] for x in s['sources']],[new,old]); self.assertEqual((s['mode'],s['key'],s['places']),('single',False,[]))
  x=s['sources'][0]; self.assertEqual((x['kind'],x['where'],x['name']),('backup','Backups on the hub','hub-20261202-010101.sqlite3'))
  self.assertEqual(time.strftime('%Y%m%d-%H%M%S',time.gmtime(x['made'])),'20261202-010101'); self.assertGreater(x['bytes'],0)
  for bad in ('','backup:../hub.sqlite3','backup:hub-2026.sqlite3','copy:','copy:x:hub-20261201-010101.sqlite3','file:/etc/passwd',5,None):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.restore_open(bad)
  with self.assertRaisesRegex(ValueError,'no longer kept'): store.restore_open('backup:hub-20200101-000000.sqlite3')
  with self.assertRaisesRegex(ValueError,'no longer set up'): store.restore_open('copy:nothere:hub-20261201-010101.sqlite3.aihb')
 def test_a_copy_shows_each_project_against_the_hub_now(self):
  same=self.project({'a.txt':'same'},'Same '); changed=self.project({'a.txt':'one'},'Changed ')
  src=self.backup('20261201-020202'); save(changed,{'a.txt':'two'})
  rows={p['id']:p for p in store.restore_open(src)['projects']}
  self.assertEqual((rows[same]['state'],rows[changed]['state']),('same','changed'))
  self.assertEqual((rows[changed]['revision'],rows[changed]['live_revision'],rows[changed]['held']),(1,2,False))
  store.memory_save(same,'note','later'); self.assertEqual({p['id']:p for p in store.restore_open(src)['projects']}[same]['state'],'changed')   # a memory counts too
  self.assertEqual(store.restore_open(src)['people'],[])   # people only on a hub for more than one person

class RestoreProjectTests(Base):
 def test_a_project_gets_its_files_back_as_a_new_revision_and_can_undo_it(self):
  p=self.project({'a.txt':'one','b.txt':'two'}); store.memory_save(p,'note','first')
  src=self.backup('20261201-030303')
  store.checkpoint(p,1,'later',files={'a.txt':enc('ONE'),'c.txt':enc('new')},deleted=['b.txt'])
  store.memory_save(p,'note','second'); store.memory_save(p,'later','stays')
  v=store.project_restore(src,p)
  self.assertEqual((v['state'],v['live'],v['revision'],v['copy']['revision']),('preview',True,2,1))
  f=v['files']; self.assertEqual((f['add']['names'],f['change']['names'],f['remove']['names']),(['b.txt'],['a.txt'],['c.txt']))
  self.assertEqual((v['memories']['add']['count'],v['memories']['replace']['names']),(0,['note']))
  self.assertEqual(head(p)[2],2)   # a preview changes nothing
  self.assertEqual(store.project_restore(src,p,keep_new=True)['files']['remove']['count'],0)
  self.assertEqual(store.project_restore(src,p,files=False)['files']['change']['count'],0)
  self.on(); r=store.project_restore(src,p,confirm=True)
  self.assertEqual((r['state'],r['revision'],r['files_restored'],r['memories_restored']),('restored',3,3,1))
  files,meta,rev=head(p)
  self.assertEqual(files,manifest(p,1)); self.assertEqual(rev,3); self.assertEqual(manifest(p,2)['c.txt'],sha(b'new'))   # the newer revision stays
  self.assertEqual((meta['restored_from_copy'],meta['copy_revision'],meta['restored_by']),('hub-20261201-030303.sqlite3',1,'the hub account'))
  self.assertIn('1 added, 1 changed back, 1 removed',meta['summary'])
  self.assertEqual(memories(p),{'note':'first','later':'stays'})
  self.assertEqual(text(p,'b.txt'),'two'); self.assertEqual(store.file_versions(p,['a.txt'])['files']['a.txt']['changed'],3)
  [t]=[t for t in self.texts() if 'restored' in t]; self.assertIn('the hub account restored 3 files and 1 memory of the project Restore '+self.t,t)
  self.assertEqual(store.project_restore(src,p,confirm=True)['state'],'unchanged')
  store.restore_revision(p,2,3); self.assertEqual(head(p)[0],manifest(p,2))   # and the restore itself can be undone
 def test_keep_new_and_memories_only(self):
  p=self.project({'a.txt':'one'}); store.memory_save(p,'note','first'); src=self.backup('20261201-040404')
  save(p,{'a.txt':'two','new.txt':'kept'}); store.memory_save(p,'note','second')
  r=store.project_restore(src,p,keep_new=True,memories=False,confirm=True)
  self.assertEqual((r['files_restored'],r['memories_restored']),(1,0)); self.assertEqual((text(p,'a.txt'),text(p,'new.txt')),('one','kept'))
  self.assertEqual(memories(p),{'note':'second'})
  r=store.project_restore(src,p,files=False,confirm=True)
  self.assertEqual((r['files_restored'],r['memories_restored'],r['revision'],head(p)[2]),(0,1,3,3)); self.assertEqual(memories(p),{'note':'first'})
  with self.assertRaises(ValueError): store.project_restore(src,p,files=False,memories=False)
  for bad in (dict(files='yes'),dict(confirm=1),dict(only_by=5),dict(project_id='')):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.project_restore(**{'source':src,'project_id':p,**bad})
  with self.assertRaisesRegex(ValueError,'no such project'): store.project_restore(src,'nothere')
 def test_only_by_brings_back_only_what_one_key_changed(self):
  p=self.project({'a.txt':'1','b.txt':'1','shared.txt':'1'}); src=self.backup('20261201-050505')
  k1=store.tokens_create('Laptop '+self.t)['id']; k2=store.tokens_create('Desk '+self.t)['id']
  save(p,{'a.txt':'2','shared.txt':'2'},auth=k1); save(p,{'b.txt':'2','shared.txt':'3'},auth=k2); save(p,{'c.txt':'x'},auth=k1)
  store.memory_save(p,'note','later')
  v=store.project_restore(src,p)
  by={c['by']:(c['kind'],c['label'],c['files']) for c in v['changed_by']}
  self.assertEqual(by,{k1:('key','Laptop '+self.t,3),k2:('key','Desk '+self.t,2)})
  v=store.project_restore(src,p,only_by=k1)
  f=v['files']; self.assertEqual((f['add']['count'],f['change']['names'],f['remove']['names']),(0,['a.txt'],['c.txt']))   # shared.txt: k2 changed it too
  self.assertEqual(v['memories']['add']['count'],0); self.assertTrue(any('Laptop' in w for w in v['warnings'])); self.assertEqual(v['only_name'],'Laptop '+self.t)
  r=store.project_restore(src,p,only_by=k1,confirm=True); self.assertEqual(r['files_restored'],2)
  self.assertEqual((text(p,'a.txt'),text(p,'b.txt'),text(p,'shared.txt')),('1','2','3')); self.assertNotIn('c.txt',head(p)[0])
  self.assertIn('only what Laptop '+self.t+' changed',head(p)[1]['summary'])
  with self.assertRaisesRegex(ValueError,'No such key'): store.project_restore(src,p,only_by='nobody')
 def test_a_save_after_the_preview_is_a_conflict(self):
  p=self.project({'a.txt':'1'}); src=self.backup('20261201-060606'); save(p,{'a.txt':'2'})
  real=_rs._rs_bring_all
  def saved_meanwhile(*a):
   save(p,{'b.txt':'meanwhile'}); return real(*a)
  with unittest.mock.patch.object(_rs,'_rs_bring_all',saved_meanwhile), self.assertRaisesRegex(ValueError,'Conflict'):
   store.project_restore(src,p,confirm=True)
  self.assertEqual(head(p)[2],3)
 def test_a_legal_hold_keeps_the_memories_a_restore_replaces(self):
  p=self.project({'a.txt':'1'}); store.memory_save(p,'note','first'); src=self.backup('20261201-070707')
  store.memory_save(p,'note','second'); save(p,{'a.txt':'2'}); store.legal_hold_place('project',p,'Matter '+self.t)
  self.assertTrue(store.restore_open(src)['projects'][[x['id'] for x in store.restore_open(src)['projects']].index(p)]['held'])
  v=store.project_restore(src,p); self.assertTrue(v['held']); self.assertTrue(any('legal hold' in w for w in v['warnings']))
  r=store.project_restore(src,p,confirm=True); self.assertEqual(r['state'],'restored'); self.assertEqual(memories(p),{'note':'first'})
  with store.connect() as c: kept=[json.loads(x[0]) for x in c.execute("SELECT row FROM hold_copies WHERE project=? AND tbl='memories'",(p,))]
  self.assertIn('second',[k.get('body') for k in kept])
  self.assertEqual(manifest(p,2)['a.txt'],sha(b'2'))   # history stays too

class RestoreGoneProjectTests(Base):
 def test_a_deleted_project_comes_back_whole_with_its_stored_files(self):
  body='only in this project '+self.t
  p=self.project({'a.txt':body}); save(p,{'b.txt':'second '+self.t}); store.memory_save(p,'note','kept')
  src=self.backup('20261201-080808')
  store.project_delete(p,confirm=p); self.assertFalse(present(sha(body.encode())))
  self.assertEqual({x['id']:x['state'] for x in store.restore_open(src)['projects']}[p],'gone')
  other=store.create_project('Restore '+self.t)['id']   # the old name is taken now
  v=store.project_restore(src,p)
  self.assertEqual((v['state'],v['live'],v['name'],v['copy_name']),('preview',False,f'Restore {self.t} (restored)','Restore '+self.t))
  self.assertEqual({k:v['counts'][k] for k in ('revisions','files','memories')},{'revisions':2,'files':2,'memories':1}); self.assertGreater(v['bring_bytes'],0)
  self.assertTrue(any('comes back as' in w for w in v['warnings']))
  for bad in (dict(keep_new=True),dict(only_by='web'),dict(files=False)):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.project_restore(src,p,**bad)
  self.on(); r=store.project_restore(src,p,confirm=True); self.assertEqual(r['state'],'restored')
  got=store.get_project(p,history=True)
  self.assertEqual((got['name'],got['revision']),(f'Restore {self.t} (restored)',2)); self.assertTrue(present(sha(body.encode())))
  self.assertEqual((text(p,'a.txt'),memories(p)),(body,{'note':'kept'}))
  self.assertEqual(len(store.file_versions(p)['files']),2)
  self.assertNotEqual(other,p)
  [t]=[t for t in self.texts() if 'brought back' in t]; self.assertIn('the deleted project Restore',t)
  self.assertEqual(store.project_restore(src,p)['live'],True)   # back on the hub: a later restore is an ordinary one
 def test_stored_files_in_parts_are_copied_and_checked(self):
  data=os.urandom(4096); h=sha(data)
  with store.connect() as c:
   c.execute('INSERT INTO big_blobs(hash,size,parts,created,complete,device) VALUES(?,?,?,?,?,NULL)',(h,len(data),2,time.time(),time.time()))
   c.executemany('INSERT INTO big_parts(hash,seq,data) VALUES(?,?,?)',[(h,0,data[:3000]),(h,1,data[3000:])])
  src=self.backup('20261201-090909')
  with store.connect() as c: c.execute('DELETE FROM big_parts WHERE hash=?',(h,)); c.execute('DELETE FROM big_blobs WHERE hash=?',(h,))
  copy=_rs._rs_db(self.backups/src[7:])
  try:
   with store.connect() as c: self.assertEqual(_rs._rs_missing(c,copy,[h]),{h:len(data)})
   self.assertEqual(_rs._rs_bring_all(copy,[h]),len(data))
   with store.connect() as c: self.assertEqual(b''.join(bytes(r[0]) for r in c.execute('SELECT data FROM big_parts WHERE hash=? ORDER BY seq',(h,))),data)
   self.assertEqual(_rs._rs_bring_all(copy,[h]),0)   # already held
   with store.connect() as c, self.assertRaisesRegex(ValueError,'missing 1 stored file'): _rs._rs_missing(c,copy,['0'*64])
  finally:
   copy.close()
   with store.connect() as c: c.execute('DELETE FROM big_parts WHERE hash=?',(h,)); c.execute('DELETE FROM big_blobs WHERE hash=?',(h,))

class RestoreOffsiteTests(Base):
 def test_an_off_disk_copy_is_opened_once_restored_from_and_tidied(self):
  p=self.project({'a.txt':'one'})
  target=store.offsite_set(enabled=True,keep=3,targets=[{'kind':'folder','path':str(self.disk)}])['targets'][0]['id']
  self.backup('20261201-101010'); self.assertEqual(store.offsite_run(),{'copied':True,'error':''})
  save(p,{'a.txt':'two'})
  s=store.restore_sources(); self.assertTrue(s['key'])
  [c]=[x for x in s['sources'] if x['kind']=='folder']
  self.assertEqual((c['source'],c['where'][:15]),(f'copy:{target}:hub-20261201-101010.sqlite3.aihb','Off-disk copy, '))
  self.assertEqual([(x['id'],x['copies'],x['error']) for x in s['places']],[(target,1,'')])
  rows={x['id']:x for x in store.restore_open(c['source'])['projects']}; self.assertEqual(rows[p]['state'],'changed')
  opened=list(store.RS_WORK.glob('*.sqlite3')); self.assertEqual(len(opened),1)
  r=store.project_restore(c['source'],p,confirm=True); self.assertEqual((r['state'],text(p,'a.txt')),('restored','one'))
  self.assertEqual(list(store.RS_WORK.glob('*.sqlite3')),opened)   # opened once, used again
  self.assertEqual(store.restore_tick(time.time()+_rs.RS_KEEP+5),1); self.assertEqual(list(store.RS_WORK.iterdir()),[])
  (self.disk/'hub-20261202-010101.sqlite3.aihb').write_bytes(b'AIHB not really a copy')
  with self.assertRaises(ValueError): store.restore_open(f'copy:{target}:hub-20261202-010101.sqlite3.aihb')
  self.assertEqual([f for f in store.RS_WORK.iterdir()],[])   # nothing half-opened is left
 def test_a_copy_that_is_not_the_one_sent_is_refused(self):
  p=self.project({'a.txt':'one'})
  target=store.offsite_set(enabled=True,keep=3,targets=[{'kind':'folder','path':str(self.disk)}])['targets'][0]['id']
  self.backup('20261201-111111'); store.offsite_run()
  copy=self.disk/'hub-20261201-111111.sqlite3.aihb'; data=bytearray(copy.read_bytes()); data[-1]^=1; copy.write_bytes(bytes(data))
  with self.assertRaisesRegex(ValueError,'not the one that was sent'): store.restore_open(f'copy:{target}:{copy.name}')
  self.assertTrue(p)

class RestorePersonTests(Base):
 def setUp(self):
  super().setUp(); store.hub_mode_set('multi')
 def test_a_deleted_person_comes_back_switched_off_with_their_access(self):
  u=store.person_add('Riley '+self.t,'member')['id']; p=self.project({'a.txt':'1'})
  store.project_member_set(p,u,'maintainer'); g=store.group_add('Team '+self.t)['id']; store.group_member_set(g,u)
  store.guardrail_person_set(u,{'actions':['save'],'per_minute':60})
  k=store.tokens_create('Riley laptop '+self.t,u)['id']
  src=self.backup('20261201-121212')
  store.person_offboard(u,confirm=True); store.person_data_delete(u,confirm='Riley '+self.t)
  rows={x['id']:x for x in store.restore_open(src)['people']}; self.assertEqual(rows[u]['state'],'gone')
  twin=store.person_add('Riley '+self.t,'viewer')['id']
  v=store.person_restore(src,u); self.assertTrue(v['blocked'])
  with self.assertRaisesRegex(ValueError,'Another person is called'): store.person_restore(src,u,confirm=True)
  store.person_set(twin,name='Riley two '+self.t)
  v=store.person_restore(src,u)
  self.assertEqual((v['state'],v['live'],v['blocked'],v['guardrail']),('preview',False,[],True))
  self.assertEqual([(m['project'],m['role']) for m in v['memberships']['add']],[(p,'maintainer')]); self.assertEqual([x['group'] for x in v['groups']],[g])
  self.assertIn('switched off',v['warnings'][0]); self.assertTrue(any('keys' in w for w in v['warnings']))
  self.on(); r=store.person_restore(src,u,confirm=True); self.assertEqual(r['state'],'restored')
  with store.connect() as c:
   row=c.execute('SELECT name,role,disabled FROM users WHERE id=?',(u,)).fetchone()
   self.assertEqual((row['name'],row['role']),('Riley '+self.t,'member')); self.assertIsNotNone(row['disabled'])
   self.assertEqual(c.execute('SELECT role FROM project_members WHERE project=? AND user=?',(p,u)).fetchone()[0],'maintainer')
   self.assertTrue(c.execute('SELECT 1 FROM group_members WHERE grp=? AND user=?',(g,u)).fetchone())
   self.assertTrue(c.execute('SELECT 1 FROM guardrail_rules WHERE subject=?',('person:'+u,)).fetchone())
   self.assertIsNone(c.execute('SELECT 1 FROM token_users WHERE user=?',(u,)).fetchone())   # never their keys
   self.assertIsNone(c.execute('SELECT 1 FROM tokens WHERE id=?',(k,)).fetchone())
  [t]=[t for t in self.texts() if 'Person restored' in t or 'access from' in t]; self.assertIn('came back switched off',t)
  store.person_offboard(u,confirm=True); store.person_data_delete(u,confirm='Riley '+self.t)
 def test_a_person_still_here_gets_back_what_they_lost_and_keeps_the_rest(self):
  u=store.person_add('Sam '+self.t,'maintainer')['id']; p=self.project({'a.txt':'1'}); q=self.project({'a.txt':'1'},'Other ')
  store.project_member_set(p,u,'member'); src=self.backup('20261201-131313')
  store.project_member_set(p,u,''); store.project_member_set(q,u,'viewer'); store.person_set(u,role='viewer')
  rows={x['id']:x for x in store.restore_open(src)['people']}; self.assertEqual(rows[u]['state'],'changed')
  r=store.person_restore(src,u,confirm=True); self.assertEqual(r['state'],'restored')
  with store.connect() as c:
   self.assertEqual(c.execute('SELECT role,disabled FROM users WHERE id=?',(u,)).fetchone()[:],('maintainer',None))
   self.assertEqual({x[0]:x[1] for x in c.execute('SELECT project,role FROM project_members WHERE user=?',(u,))},{p:'member',q:'viewer'})
  self.assertEqual(store.person_restore(src,u,confirm=True)['state'],'unchanged')
  store.person_offboard(u,confirm=True); store.person_data_delete(u,confirm='Sam '+self.t)
 def test_a_one_person_hub_has_no_person_restore(self):
  src=self.backup('20261201-141414'); single()
  with self.assertRaisesRegex(ValueError,'more than one person'): store.person_restore(src,'u_x')

class RestoreWiringTests(unittest.TestCase):
 OPS={'restore_sources','restore_open','project_restore','person_restore'}
 def test_only_owners_restore_after_a_fresh_sign_in(self):
  self.assertLessEqual(self.OPS,set(operations.ADMIN)); self.assertFalse(self.OPS&set(operations.OPS)); self.assertFalse(self.OPS&set(operations.DEVICE))
  self.assertEqual(self.OPS&set(operations.UNAUDITED),{'restore_sources'})
  self.assertLessEqual(self.OPS,_admins.OWNERS_ONLY); self.assertFalse(self.OPS&set().union(*_admins.ROLE_OPS.values()))
  self.assertLessEqual({'project_restore','person_restore'},_admins.ADMIN_ACTOR_OPS); self.assertLessEqual({'project_restore','person_restore'},portal_login.STEPUP)
 def test_the_tick_runs_and_the_data_tab_has_the_panel(self):
  self.assertIn('store.restore_tick()',(ROOT/'hubweb'/'maintenance.py').read_text())
  index=(ROOT/'static'/'index.html').read_text()
  self.assertLess(index.index('js/data-rules.js'),index.index('js/restores.js')); self.assertLess(index.index('js/restores.js'),index.index('js/settings-page.js'))
  js=(ROOT/'static'/'js'/'restores.js').read_text(encoding='utf-8')
  self.assertNotIn('innerHTML',js); self.assertNotIn('eval(',js)
  for kind,name in re.findall(r'^(?:async\s+)?(const|let|var|class|function)\s+([A-Za-z_$][\w$]*)',js,re.M): self.assertTrue(name.startswith(('restores','RESTORES')),name)
  self.assertEqual(set(re.findall(r"api\('([a-z_]+)'",js))|set(re.findall(r"'(project_restore|person_restore)'",js)),self.OPS)
  page=(ROOT/'static'/'js'/'settings-page.js').read_text(encoding='utf-8'); self.assertIn('restoresLoad()',page); self.assertIn('restoresBuild()',page)
  self.assertIn('restores',(ROOT/'store.py').read_text())
 def test_the_portal_reaches_the_calls_and_the_trail_records_them(self):
  from starlette.testclient import TestClient
  import server
  http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
  rpc=lambda op,**a: http.post('/api/rpc',json={'op':op,'args':a},headers=web)
  root=Path(tempfile.mkdtemp()); saved=store.BACKUP_DIR,store.RS_WORK; store.BACKUP_DIR=root/'backups'; store.RS_WORK=root/'work'
  def back(): store.BACKUP_DIR,store.RS_WORK=saved; shutil.rmtree(root,ignore_errors=True)
  self.addCleanup(back)
  t=tag(); p=store.create_project('Restore http '+t)['id']; save(p,{'a.txt':'1'}); store.BACKUP_DIR.mkdir(); name=store.backup_now()['name']; save(p,{'a.txt':'2'})
  r=rpc('restore_sources'); self.assertEqual(r.status_code,200,r.text); self.assertEqual([x['name'] for x in r.json()['sources']],[name])
  r=rpc('restore_open',source='backup:'+name); self.assertEqual(r.status_code,200,r.text)
  r=rpc('project_restore',source='backup:'+name,project_id=p); self.assertEqual((r.status_code,r.json()['state']),(200,'preview'))
  r=rpc('project_restore',source='backup:'+name,project_id=p,confirm=True); self.assertEqual((r.status_code,r.json()['state']),(200,'restored'),r.text)
  r=rpc('project_restore',source='backup:nope',project_id=p); self.assertEqual(r.status_code,400)
  with store.connect() as c: ops={x[0] for x in c.execute("SELECT op FROM audit_trail WHERE op IN ('restore_sources','restore_open','project_restore')")}
  self.assertEqual(ops,{'restore_open','project_restore'})
  key=store.tokens_create('Restore outsider '+t)
  self.assertNotEqual(http.post('/api/rpc',json={'op':'restore_sources','args':{}},headers={'Authorization':'Bearer '+key['token']}).status_code,200)
