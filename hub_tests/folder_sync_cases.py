"""Project folders against a real hub, for the faults of the December 2026 sync audit: this computer's own ignored files, a hub put back from a
backup, conflicts that wait file by file, renames, paths computers never hold, files ignored later, permissions."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
import contextlib, io, shutil, stat, subprocess
from hub_tests.end_to_end_cases import EndToEnd
from hubstore import sync_names

class FolderSyncTests(unittest.TestCase):
 """Two computers' folders (a, b) of one project, with the real client over HTTP."""
 lifespan='off'; setUpClass=classmethod(EndToEnd.setUpClass.__func__); tearDownClass=classmethod(EndToEnd.tearDownClass.__func__)
 def setUp(self):
  quick=unittest.mock.patch.object(client.client_part('sync_rules'),'ASK_AGAIN',0); quick.start(); self.addCleanup(quick.stop)   # no pause before the second look at a restored hub
  self.key=store.tokens_create('folders '+tag()); Path(os.environ['AIHUB_CONFIG']).write_text(json.dumps({'url':f'http://127.0.0.1:{self.port}','token':self.key['token']}))
  self.project=store.create_project('Folders '+tag())['id']; self.a,self.b=self.folder(),self.folder()
 def tearDown(self):
  with store.connect() as c: c.execute("UPDATE clashes SET state='dropped' WHERE project=? AND state='open'",(self.project,))
 def folder(self):
  r=Path(tempfile.mkdtemp()).resolve(); client.save(r/'.aihub'/'state.json',{'project':self.project,'revision':0,'manifest':{}}); return r
 def write(self,root,name,data):
  p=root/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(data if isinstance(data,bytes) else data.encode())
 def files(self,root): return {p.relative_to(root).as_posix():p.read_bytes().decode('latin-1') for p in root.rglob('*') if p.is_file() and not {'.aihub','.git'}&set(p.relative_to(root).parts)}
 def quiet(self,fn,*a,**kw):
  """(what it printed and logged, the error or None)."""
  out=io.StringIO(); err=None
  with contextlib.redirect_stdout(out),contextlib.redirect_stderr(out):
   try: fn(*a,**kw)
   except RuntimeError as e: err=e
  return out.getvalue(),err
 def ok(self,fn,*a,**kw):
  out,err=self.quiet(fn,*a,**kw); self.assertIsNone(err,err); return out
 def share(self,files):
  for n,d in files.items(): self.write(self.a,n,d)
  self.ok(client.push,self.a,'base'); self.ok(client.pull,self.b)
 def hub(self): return store.get_project(self.project,history=False)
 def state(self,root): return client.load(root/'.aihub'/'state.json')
 def turn_ends(self,root): return self.quiet(client.hook,'claude',{'cwd':str(root),'session_id':'s1','last_assistant_message':'done'})
 def cli(self,root,*argv):
  here=os.getcwd()
  try: os.chdir(root); return self.quiet(client.client_part('cli').main,client.HERE,list(argv))
  finally: os.chdir(here)

 # a home computer's tasks: claimed in one go, done one after the other
 def home(self):
  """This key is the project's home, with folder a; its tasks run as the receiver runs them."""
  store.home_set(self.project,self.key['id']); self.addCleanup(store.home_unset,self.project,self.key['id'])
  self.conf={'projects':{self.project:{'dir':str(self.a),'after_pull':[[sys.executable,'-c','open("ran","a").write(open("app.py").read())'],[sys.executable,'-c','import os;os.replace("ran",".aihub/ran")']]}}}
 def claimed(self): return [t for t in client.api('tasks_claim') if t['project']==self.project]
 def do(self,t): status,out=client.handle_task(t,self.conf); client.api('tasks_report',task_id=t['id'],status=status,result=out); self.assertEqual(status,'done',out); return out.splitlines()[0]
 def test_a_deploy_that_waited_its_turn_stops_at_its_own_revision(self):
  self.home(); at=lambda n: store.deploy_status(self.project,n)['state']; more=lambda s,**k: store.checkpoint(self.project,self.hub()['revision'],s,**k)
  more('one',files={'app.py':enc('1')}); [one]=self.claimed()   # taken, but another project's deploy goes first
  more('New screens, part 1 of 3',files={'app.py':enc('2, half')}); more('New screens, part 2 of 3',files={'lib.py':enc('x')})   # as revisions 1092 and 1093 of 2026-12-22
  self.assertEqual(self.do(one),'Pulled revision 0 -> 1'); self.assertEqual(self.files(self.a),{'app.py':'1'}); self.assertEqual((self.a/'.aihub'/'ran').read_text(),'1')
  self.assertEqual((at(1),at(3),self.claimed()),('live','approval',[])); head=store.deploy_status(self.project)['homes'][0]; self.assertEqual((head['live_revision'],head['pulled_revision']),(1,1))
  more('New screens, part 3 of 3',files={'app.py':enc('2')},next_steps='Expected files: app.py, lib.py'); [whole]=self.claimed(); more('five',files={'app.py':enc('5')})   # whole: it goes; and a save made while it runs has a task of its own
  self.assertEqual((self.do(whole),self.files(self.a)),('Pulled revision 1 -> 4',{'app.py':'2','lib.py':'x'})); self.assertEqual((at(4),at(5)),('live','waiting'))
  [last]=self.claimed(); self.assertEqual(self.do(last),'Pulled revision 4 -> 5'); self.assertEqual((at(5),(self.a/'.aihub'/'ran').read_text()),('live','5'))
 def test_a_save_that_waits_for_a_yes_does_not_go_with_the_task_before_it(self):
  self.home(); agent=store.tokens_create('agent '+tag())['id']; store.approval_rule_set('deploys','approve',project_id=self.project)
  store.checkpoint(self.project,0,'one',files={'app.py':enc('1')}); [one]=self.claimed(); store.checkpoint(self.project,1,'two',files={'app.py':enc('2')},auth=agent)
  self.do(one); self.assertEqual(self.files(self.a),{'app.py':'1'}); held=next(d for d in store.deploys_held() if d['project']==self.project); self.assertEqual(held['revision'],2)
  store.deploy_approve(held['id'],2); [two]=self.claimed(); self.do(two); self.assertEqual(self.files(self.a),{'app.py':'2'})

 # 1. this computer's own ignored files
 def test_an_ignored_file_is_never_overwritten(self):
  for how in ('.gitignore','.aihubignore'):
   with self.subTest(how):
    self.setUp()
    if how=='.gitignore': subprocess.run(['git','init','-q'],cwd=self.a,check=True); self.write(self.a,how,'local.db\n')
    self.share({'app.py':'1\n'})
    if how=='.aihubignore': self.write(self.a,how,'local.db\n')
    self.write(self.a,'local.db','UNSAVED ROWS'); self.write(self.b,'local.db','rows of b')
    if how=='.gitignore': self.write(self.b,'.aihubignore','!local.db\n')   # b has no git and follows .gitignore too (aihub-1.91.0): it shares this one on purpose
    self.ok(client.push,self.b,'b')
    self.write(self.a,'app.py','1\n2\n'); out,err=self.turn_ends(self.a)
    self.assertIsNone(err); self.assertEqual((self.a/'local.db').read_text(),'UNSAVED ROWS'); self.assertIn('local.db',out); self.assertIn('sync --theirs',out)
    self.assertEqual(self.files(self.b)['local.db'],'rows of b'); self.assertIn('local.db',self.hub()['manifest'])   # and the hub keeps the other computer's
    self.ok(client.pull,self.a); self.assertEqual((self.a/'local.db').read_text(),'UNSAVED ROWS')
    self.ok(client.sync,self.a,'theirs',['local.db']); self.assertEqual((self.a/'local.db').read_text(),'rows of b')
    [kept]=(self.a/'.aihub'/'kept').glob('*/local.db'); self.assertEqual(kept.read_text(),'UNSAVED ROWS')
    # from now on it is the hub's file, so newer versions of it arrive as long as nothing changes it here
    store.checkpoint(self.project,self.hub()['revision'],'b2',files={'local.db':enc('newer rows')}); self.ok(client.sync,self.a); self.assertEqual((self.a/'local.db').read_text(),'newer rows')

 # 2. a hub put back from a backup
 def restore(self,revision):
  with store.connect() as c:
   for t in ('checkpoints','file_versions','provenance_records'): c.execute(f'DELETE FROM {t} WHERE project=? AND revision>?',(self.project,revision))
   c.execute('UPDATE projects SET revision=? WHERE id=?',(revision,self.project))
 def restored(self,others=False):
  self.share({'plan.md':'monday\n'}); self.write(self.a,'plan.md','monday\ntuesday\n'); self.write(self.a,'tuesday.py','a day of work\n'); self.ok(client.push,self.a,'tuesday'); self.restore(1)
  if others: self.write(self.b,'other.txt','from b'); self.ok(client.push,self.b,'b saves')   # the hub uses revision 2 again
 def test_a_restored_hub_stops_every_command_before_it_changes_anything(self):
  for others in (False,True):
   with self.subTest(others=others):
    self.setUp(); self.restored(others); mine=self.files(self.a); hub=self.hub()['manifest']; state=self.state(self.a)
    for what in (lambda:self.quiet(client.pull,self.a),lambda:self.quiet(client.sync,self.a),lambda:self.quiet(client.push,self.a,'x'),lambda:self.turn_ends(self.a)):
     _,err=what(); self.assertIn('put back from a backup',str(err)); self.assertIn('push --after-restore',str(err)); self.assertIn('pull --after-restore',str(err))
     self.assertEqual((self.files(self.a),self.hub()['manifest'],self.state(self.a)),(mine,hub,state))
    if others:   # also once the hub went past this folder's revision
     self.write(self.b,'more.txt','b'); self.ok(client.push,self.b,'b again')
     for fn in (client.pull,client.sync): self.assertIn('put back from a backup',str(self.quiet(fn,self.a)[1])); self.assertEqual(self.files(self.a),mine)
    out,_=self.cli(self.a,'status'); self.assertIn('Warning: ',out)
 def test_the_folders_version_goes_back_to_a_restored_hub(self):
  self.restored(others=True); self.write(self.a,'plan.md','monday\ntuesday\nwednesday\n')
  out,err=self.cli(self.a,'push','--after-restore','--summary','back again'); self.assertIsNone(err,err); self.assertIn('other.txt',out)
  got=self.hub(); self.assertEqual((got['revision'],set(got['manifest'])),(3,{'plan.md','tuesday.py','other.txt'}))
  self.assertEqual(self.files(self.a),{'plan.md':'monday\ntuesday\nwednesday\n','tuesday.py':'a day of work\n','other.txt':'from b'})
  self.ok(client.pull,self.b); self.assertEqual(self.files(self.b),self.files(self.a)); self.assertIn('Already at revision 3',self.ok(client.sync,self.a))
  out,err=self.cli(self.a,'push','--after-restore','--summary','again'); self.assertIsNone(err); self.assertIn('not put back from a backup',out)
 def test_the_hubs_version_can_be_taken_after_a_restore_and_nothing_is_lost(self):
  self.restored(others=True); self.write(self.a,'new.txt','never saved'); out,err=self.cli(self.a,'pull','--after-restore'); self.assertIsNone(err,err)
  self.assertEqual(self.files(self.a),{'plan.md':'monday\n','other.txt':'from b','new.txt':'never saved'})
  [day]=(self.a/'.aihub'/'kept').iterdir(); self.assertEqual({p.name:p.read_text() for p in day.iterdir()},{'plan.md':'monday\ntuesday\n','tuesday.py':'a day of work\n'}); self.assertIn(day.name,out)
  self.assertIn('not put back',str(self.cli(self.a,'pull','--after-restore')[1]))
 def test_no_false_alarm_for_a_folder_an_older_client_left(self):
  self.share({'x.txt':'1'}); s=self.state(self.a); self.assertEqual(s.pop('hub')['revision'],1); [s.pop(k,None) for k in ('ignored','conflicts')]; client.save(self.a/'.aihub'/'state.json',s)
  self.write(self.b,'x.txt','2'); self.ok(client.push,self.b,'two'); self.ok(client.pull,self.a); self.assertEqual(self.files(self.a),{'x.txt':'2'})
  # A save the hub merged onto its own start page revision: the older client's file list lacks that revision's change.
  store.checkpoint(self.project,2,'start page',files={'AI_CONTEXT.md':enc('hub')},device='AI Hub',event_id='start-page-1')
  self.write(self.a,'x.txt','3'); self.ok(client.push,self.a,'three'); self.assertEqual(self.hub()['revision'],4)
  for how in ('new','old'):
   if how=='old': s=self.state(self.a); s.pop('hub'); client.save(self.a/'.aihub'/'state.json',s)
   self.write(self.a,how,'x'); self.ok(client.push,self.a,how)
  self.ok(client.sync,self.a); self.assertEqual(self.files(self.a),{'x.txt':'3','AI_CONTEXT.md':'hub','new':'x','old':'x'})   # and the hub's own page arrives
 def older(self,root):
  s=self.state(root); s.pop('hub',None); client.save(root/'.aihub'/'state.json',s); return s
 def test_a_text_the_hub_merged_onto_its_start_page_is_no_restore(self):
  page='# Project\n\nIntro line%s\n\n## Work\n\nrow 1\n'
  for how in ('deploy','sync','push','new client'):
   with self.subTest(how):
    self.setUp(); self.share({'AI_CONTEXT.md':page%'','x.txt':'1'}); store.start_page_write(self.project); self.assertEqual(self.hub()['revision'],2)
    self.write(self.a,'AI_CONTEXT.md',page%' of mine'); self.write(self.a,'x.txt','2'); self.ok(client.push,self.a,'merged by the hub'); s=self.state(self.a); hub=self.hub()['manifest']
    self.assertEqual(s['revision'],3); self.assertNotEqual(s['manifest']['AI_CONTEXT.md'],hub['AI_CONTEXT.md'])   # its own text, which the hub never had
    self.assertEqual(s['hub'],{'revision':3,'sha':client.client_part('sync_rules').tree_sha(hub)})   # and the fingerprint of what the hub really has
    if how!='new client': self.older(self.a)
    self.ok(client.pull,self.b); self.write(self.b,'x.txt','3'); self.ok(client.push,self.b,'laptop')
    if how=='deploy':
     ran=self.a/'ran'; conf={'projects':{self.project:{'dir':str(self.a),'after_pull':[[sys.executable,'-c','open("ran","w")']]}}}
     status,out=client.handle_task({'kind':'sync','project':self.project,'revision':4,'name':'','id':'t'},conf); self.assertEqual(status,'done',out); self.assertTrue(ran.exists()); ran.unlink()
    elif how=='push': self.write(self.a,'mine.txt','m'); self.ok(client.push_merging,self.a,'mine'); self.ok(client.pull,self.b)
    else: self.ok(client.sync,self.a)
    self.assertEqual(self.files(self.a),self.files(self.b)); self.assertIn(' of mine',self.files(self.a)['AI_CONTEXT.md']); self.ok(client.sync,self.a)
 def test_an_older_clients_folder_still_notices_a_file_the_hub_lost(self):
  self.restored(others=True); self.older(self.a); mine=self.files(self.a)
  for fn in (client.sync,lambda r:client.push(r,'x')): self.assertIn('tuesday.py',str(self.quiet(fn,self.a)[1])); self.assertEqual(self.files(self.a),mine)
  self.ok(client.pull,self.a); self.assertEqual(self.files(self.a),{'plan.md':'monday\n','other.txt':'from b'})   # a computer that deploys by itself goes on, and keeps a copy
  [day]=(self.a/'.aihub'/'kept').iterdir(); self.assertEqual({p.name for p in day.iterdir()},{'plan.md','tuesday.py'})
 def test_a_turn_saved_again_under_its_own_id_loses_nothing(self):
  self.share({'x.txt':'1'}); self.write(self.a,'x.txt','2'); self.ok(client.push,self.a,'turn',event_id='turn-7')
  self.write(self.a,'x.txt','3'); self.write(self.a,'new.txt','n'); self.ok(client.push,self.a,'turn',event_id='turn-7'); self.assertEqual(self.hub()['revision'],3); self.ok(client.pull,self.b); self.assertEqual(self.files(self.b),self.files(self.a))
  self.write(self.a,'x.txt','4'); self.ok(client.push,self.a,'queued',event_id='q',offline=True); pending=self.a/'.aihub'/'pending.json'; sent=client.load(pending)
  store.checkpoint(self.project,3,'queued',files={'x.txt':enc('4')},event_id='q'); self.assertIsNone(self.cli(self.a,'retry')[1]); self.assertEqual((sent['meta']['event_id'],self.hub()['revision'],self.state(self.a)['revision'],pending.exists()),('q',4,4,False))   # taken, but the answer never came
 def test_a_queued_save_is_not_sent_to_a_restored_hub(self):
  self.restored(others=True); self.write(self.a,'late.txt','x'); self.ok(client.push,self.a,'offline',offline=True)
  self.assertIn('put back from a backup',str(self.cli(self.a,'retry')[1])); self.assertEqual(self.hub()['revision'],2); self.assertTrue((self.a/'.aihub'/'pending.json').exists())

 # 3. conflicts wait file by file
 def clash(self):
  self.share({'code.py':'a=1\nb=2\nc=3\n','other.txt':'o\n'})
  self.write(self.b,'code.py','a=1\nb=B\nc=3\n'); self.write(self.b,'theirs.txt','t'); self.ok(client.push,self.b,'from b')
  self.write(self.a,'code.py','a=1\nb=A\nc=3\n'); self.write(self.a,'other.txt','o\nmine\n')
 def test_the_stop_hook_saves_the_rest_and_a_hand_merge_goes_through(self):
  self.clash(); _,err=self.turn_ends(self.a)
  self.assertEqual((type(err).__name__,err.files,err.saved),('SyncConflict',['code.py'],3)); self.assertIn('aihub.py sync --resolved "code.py"',str(err)); self.assertIn('--theirs "code.py"',str(err))
  self.assertEqual(self.text('other.txt'),'o\nmine\n'); self.assertEqual(self.text('code.py'),'a=1\nb=B\nc=3\n')
  self.assertEqual(self.files(self.a),{'code.py':'a=1\nb=A\nc=3\n','other.txt':'o\nmine\n','theirs.txt':'t'})
  side=self.a/'.aihub'/'conflicts'; self.assertEqual(((side/'hub'/'code.py').read_text(),(side/'base'/'code.py').read_text()),('a=1\nb=B\nc=3\n','a=1\nb=2\nc=3\n'))
  self.write(self.a,'next.txt','more'); _,err=self.turn_ends(self.a); self.assertEqual(err.saved,4); self.assertIn('next.txt',self.hub()['manifest'])   # later turns keep saving
  self.assertIn('has not changed',str(self.cli(self.a,'sync','--resolved','code.py')[1]))
  self.write(self.a,'code.py','<<<<<<< mine\nb=A\n=======\nb=B\n>>>>>>> hub\n'); self.assertIn('markers',str(self.cli(self.a,'sync','--resolved','code.py')[1]))
  self.write(self.a,'code.py','a=1\nb=AB\nc=3\n'); out,err=self.cli(self.a,'sync','--resolved','code.py'); self.assertIsNone(err,err); self.assertFalse(side.exists())
  _,err=self.turn_ends(self.a); self.assertIsNone(err,err); self.assertEqual(self.text('code.py'),'a=1\nb=AB\nc=3\n'); self.ok(client.pull,self.b); self.assertEqual(self.files(self.b),self.files(self.a))
 def text(self,name): return store.read_file(self.project,name,include_base64=False)['text']
 def test_mine_and_theirs(self):
  for how,code in (('--mine','a=1\nb=A\nc=3\n'),('--theirs','a=1\nb=B\nc=3\n')):
   with self.subTest(how):
    self.setUp(); self.clash(); self.assertIsNotNone(self.quiet(client.sync,self.a)[1])
    self.assertIn('Name the files',str(self.cli(self.a,'sync',how)[1])); self.assertIn('Waiting: code.py',str(self.cli(self.a,'sync',how,'nothere.txt')[1]))
    _,err=self.cli(self.a,'sync',how,'./code.py' if how=='--mine' else '--all'); self.assertIsNone(err,err); self.ok(client.push_merging,self.a,'settled')
    self.assertEqual((self.text('code.py'),(self.a/'code.py').read_text()),(code,code)); self.assertEqual([p.read_text() for p in (self.a/'.aihub').glob('kept/*/code.py')],[] if how=='--mine' else ['a=1\nb=A\nc=3\n'])
 def test_deleted_here_and_changed_there(self):
  for how,left in (('mine',None),('theirs','changed')):
   with self.subTest(how):
    self.setUp(); self.share({'x.txt':'1','y.txt':'1'}); self.write(self.b,'x.txt','changed'); self.ok(client.push,self.b,'b'); (self.a/'x.txt').unlink(); self.write(self.a,'y.txt','2')
    _,err=self.quiet(client.push_merging,self.a,'a'); self.assertEqual(err.files,['x.txt']); self.assertEqual(self.text('y.txt'),'2'); self.assertIn('x.txt',self.hub()['manifest'])
    self.ok(client.sync,self.a,how,['x.txt']); self.ok(client.push_merging,self.a,'settled'); self.assertEqual((self.files(self.a).get('x.txt'),'x.txt' in self.hub()['manifest']),(left,how=='theirs'))
 def test_the_hub_shows_the_conflict_and_takes_what_a_person_picks(self):
  self.clash(); self.turn_ends(self.a); mine=lambda:[c for c in store.clashes_list(self.project)['clashes']]
  [one]=mine(); self.assertEqual((one['files'],one['asked_by'].split()[0]),(1,'folders')); view=store.clash_get(one['id'])['files'][0]; self.assertEqual((view['path'],view['regions'][0]['project'],view['regions'][0]['incoming']),('code.py','b=B\n','b=A\n'))
  self.turn_ends(self.a); self.assertEqual([c['id'] for c in mine()],[one['id']])   # not again for the same version
  self.write(self.a,'code.py','a=1\nb=A2\nc=3\n'); self.turn_ends(self.a); [two]=mine(); self.assertNotEqual(two['id'],one['id'])   # a newer version replaces it
  store.clash_pick(two['id'],'code.py','both'); clashes=__import__('hubstore.clashes',fromlist=['x']); clashes._decide(two['id'][6:],'approved','Owner','')
  out=self.ok(client.sync,self.a); self.assertIn('clash screen',out); self.assertEqual((self.a/'code.py').read_text(),'a=1\nb=B\nb=A2\nc=3\n'); self.assertEqual([p.read_text() for p in (self.a/'.aihub').glob('kept/*/code.py')],['a=1\nb=A2\nc=3\n'])
  self.ok(client.push_merging,self.a,'nothing left'); self.assertEqual(self.state(self.a)['conflicts'],{})
 def test_settling_here_takes_the_clash_off_the_hub(self):
  self.clash(); self.turn_ends(self.a); [one]=store.clashes_list(self.project)['clashes']; self.ok(client.sync,self.a,'mine',['code.py']); self.assertEqual(store.clashes_list(self.project)['clashes'],[])
 def test_a_waiting_file_that_becomes_the_same_needs_no_choice(self):
  self.clash(); self.quiet(client.push_merging,self.a,'a'); self.write(self.a,'code.py','a=1\nb=B\nc=3\n'); self.ok(client.push_merging,self.a,'same now'); self.assertFalse((self.a/'.aihub'/'conflicts').exists())
 def test_only_refuses_a_waiting_file(self):
  self.clash(); self.quiet(client.push_merging,self.a,'a'); self.assertIn('settle first: code.py',str(self.quiet(client.push,self.a,'x',only=['code.py'])[1]))

 # 4. renames
 def test_case_renames_and_a_file_that_becomes_a_folder_and_back(self):
  for fn in ('pull','sync'):
   with self.subTest(fn):
    self.setUp(); get=lambda:self.ok(getattr(client,fn),self.b); self.share({'Readme.md':'x','conf':'one','z.txt':'1'})
    (self.a/'Readme.md').rename(self.a/'README.md'); (self.a/'conf').unlink(); self.write(self.a,'conf/main.ini','y'); self.write(self.a,'a.txt','new'); self.ok(client.push,self.a,'2'); get()
    self.assertEqual(self.files(self.b),{'README.md':'x','conf/main.ini':'y','a.txt':'new','z.txt':'1'})
    shutil.rmtree(self.a/'conf'); self.write(self.a,'conf','file'); self.ok(client.push,self.a,'3'); get(); self.assertEqual(self.files(self.b),self.files(self.a))
    self.write(self.b,'z.txt','2'); self.ok(client.push,self.b,'4'); self.assertEqual(set(self.hub()['manifest']),{'README.md','conf','a.txt','z.txt'})
 def test_two_spellings_wait_instead_of_stopping_every_save(self):
  self.share({'a.txt':'1'}); self.write(self.b,'Notes.md','theirs'); self.ok(client.push,self.b,'b'); self.write(self.a,'notes.md','mine'); self.write(self.a,'a.txt','2')
  _,err=self.quiet(client.push_merging,self.a,'a'); self.assertEqual(err.files,['Notes.md','notes.md']); self.assertEqual(self.text('a.txt'),'2'); self.assertEqual((self.a/'notes.md').read_text(),'mine')
  (self.a/'notes.md').rename(self.a/'my-notes.md'); self.quiet(client.sync,self.a); self.ok(client.push_merging,self.a,'renamed'); self.assertEqual(self.files(self.a),{'a.txt':'2','Notes.md':'theirs','my-notes.md':'mine'})

 # 5. one rule for paths
 def test_hub_and_client_agree_on_paths(self):
  names=['ok.txt','dist/index.html','docs/build/guide.md','src/venv/x','.env.example','a/.env','x.key','c.pem','id_rsa','credentials.json','aux.c','com1.txt','What?.md','a:b','a\\b','trailing ','trailing.','.git/config','.aihub/x','node_modules/a','GIT~1/config','env~1',
         'x'*501,'a//b','../x','/abs','','a/./b','caf\udce9.txt','ünï/ok.md','.github/x.yml','.gitignore','builder/x','Dist/x','__pycache__/a.pyc','.Next/x','nul','server.key.md']
  for n in names:
   with self.subTest(n):
    self.assertEqual(sync_names.computer_skips(n),client.client_part('sync_rules').path_problem(client.HERE,n)); self.assertEqual(client.safe_name(n),sync_names.computer_skips(n) is None)
    try: store.clean_path(n); hub=True
    except (ValueError,UnicodeError): hub=False
    if not hub: self.assertFalse(client.safe_name(n),'the client would send what the hub refuses')
  self.assertEqual(set(sync_names.SKIP),client.SKIP)
 def test_paths_computers_never_hold_are_skipped_named_and_kept_on_the_hub(self):
  r=store.checkpoint(self.project,0,'agent',files={'dist/index.html':enc('d'),'docs/build/guide.md':enc('g'),'aux.c':enc('c'),'ok.txt':enc('1')}); self.assertIn('dist/',r['warnings'][0]); self.assertIn('aux.c',r['warnings'][0])
  out=self.ok(client.pull,self.a); self.assertIn('dist/',out); self.assertIn('aux.c',out); self.assertEqual(self.files(self.a),{'ok.txt':'1'})
  self.write(self.a,'ok.txt','2'); self.write(self.a,'docs/build/own.md','not sent'); self.write(self.a,'.env.example','X='); out=self.ok(client.push,self.a,'two'); self.assertIn('docs/build/',out); self.assertIn('.env.example',out)
  self.assertEqual(set(self.hub()['manifest']),{'dist/index.html','docs/build/guide.md','aux.c','ok.txt'}); self.ok(client.sync,self.b); self.assertEqual(self.files(self.b),{'ok.txt':'2'})
  out,_=self.cli(self.a,'status'); got=json.loads(out[out.index('{'):out.index('\n}')+2]); self.assertEqual(set(got['left_out']),{'docs/build/','.env.example'}); self.assertEqual((got['changed_files'],got['deleted_files']),([],[]))
  self.assertNotIn('warnings',store.checkpoint(self.project,2,'edit',files={'dist/index.html':enc('d2')}))   # only for what is new

 # 6. ignored later
 def test_ignoring_a_shared_file_stops_tracking_it_and_removing_it_is_a_choice(self):
  self.share({'data/model.bin':'weights','secret.txt':'s','deep/data/x':'x','app.py':'1'}); self.write(self.a,'.aihubignore','data/\n/secret.txt\n'); out=self.ok(client.push,self.a,'stop sharing')
  self.assertIn('--remove-ignored',out); self.assertEqual(set(self.hub()['manifest']),{'data/model.bin','secret.txt','deep/data/x','app.py','.aihubignore'}); self.ok(client.sync,self.b); self.assertEqual(self.files(self.b),self.files(self.a))
  self.write(self.a,'app.py','2'); self.assertNotIn('Now ignored',self.ok(client.push,self.a,'later')); self.ok(client.pull,self.b); self.assertEqual(self.state(self.b)['ignored'].keys(),{'data/model.bin','secret.txt','deep/data/x'})
  self.assertIn('Not an ignored file',str(self.cli(self.a,'push','--summary','x','--remove-ignored','app.py')[1]))
  _,err=self.cli(self.a,'push','--summary','x','--remove-ignored','data/'); self.assertIsNone(err,err); self.assertEqual(set(self.hub()['manifest']),{'secret.txt','deep/data/x','app.py','.aihubignore'})
  _,err=self.cli(self.a,'push','--summary','x','--remove-ignored'); self.assertIsNone(err,err); self.assertEqual(set(self.hub()['manifest']),{'app.py','.aihubignore'})
  self.ok(client.sync,self.b); self.assertEqual(self.files(self.b),self.files(self.a)); self.assertIn('data/model.bin',self.files(self.b))   # every computer keeps its copy
  c=self.folder(); self.write(c,'x','1'); self.ok(client.pull,c); self.assertEqual(self.files(c),{'app.py':'2','.aihubignore':'data/\n/secret.txt\n','x':'1'})
 def test_a_file_no_longer_ignored_is_merged_not_overwritten(self):
  self.share({'n.txt':'1\n2\n3\n4\n5\n'}); self.write(self.a,'.aihubignore','n.txt\n'); self.ok(client.push,self.a,'ignore'); store.checkpoint(self.project,2,'b',files={'n.txt':enc('1\n2\n3\n4\nB\n')}); self.write(self.a,'n.txt','A\n2\n3\n4\n5\n')
  self.ok(client.sync,self.a); self.assertEqual((self.a/'n.txt').read_text(),'A\n2\n3\n4\n5\n'); (self.a/'.aihubignore').unlink(); self.ok(client.push_merging,self.a,'track again')
  self.assertEqual(((self.a/'n.txt').read_text(),self.text('n.txt')),('A\n2\n3\n4\nB\n',)*2)

 # 7. permissions
 @unittest.skipIf(os.name=='nt','Windows keeps no executable bit')
 def test_a_replaced_or_renamed_script_stays_executable(self):
  self.share({'deploy.sh':'v1\n','Run.sh':'r\n'}); mode=lambda n:stat.S_IMODE((self.b/n).stat().st_mode)
  for n in ('deploy.sh','Run.sh'): (self.b/n).chmod(0o755)
  self.write(self.a,'deploy.sh','v2\n'); (self.a/'Run.sh').rename(self.a/'run.sh'); self.ok(client.push,self.a,'2'); self.ok(client.sync,self.b); self.assertEqual((mode('deploy.sh'),mode('run.sh')),(0o755,0o755))
  self.write(self.a,'deploy.sh','v3\n'); self.ok(client.push,self.a,'3'); self.ok(client.pull,self.b); self.assertEqual((mode('deploy.sh'),(self.b/'deploy.sh').read_text()),(0o755,'v3\n'))

 # 8. a damaged record
 def test_a_damaged_record_is_repaired_without_touching_a_file(self):
  self.share({'same.txt':'1','old.txt':'1','edited.txt':'1','gone.txt':'1'}); self.write(self.b,'old.txt','2'); self.write(self.b,'edited.txt','hub'); (self.b/'gone.txt').unlink(); self.ok(client.push,self.b,'b')
  good=(self.a/'.aihub'/'state.json').read_bytes(); self.write(self.a,'edited.txt','mine'); self.write(self.a,'new.txt','mine'); mine=self.files(self.a)
  for bad in (b'',good[:40],b'\0'*200,b'[]'):
   with self.subTest(bad=bad[:10]):
    (self.a/'.aihub'/'state.json').write_bytes(bad)
    for fn in (lambda:self.turn_ends(self.a),lambda:self.quiet(client.pull,self.a),lambda:self.cli(self.a,'status'),lambda:self.cli(self.a,'init',self.project)): self.assertIn('aihub.py repair',str(fn()[1]))
    _,err=self.cli(self.a,'repair',*([] if bad==good[:40] else [self.project])); self.assertIsNone(err,err); self.assertEqual(self.files(self.a),mine); self.assertEqual(self.hub()['revision'],2)
  self.assertIn('Nothing to repair',self.cli(self.a,'repair')[0]); self.assertEqual(len(list((self.a/'.aihub').glob('state.json.damaged-*')))>0,True)
  _,err=self.quiet(client.sync,self.a); self.assertEqual(err.files,['edited.txt']); self.assertEqual(self.files(self.a),{'same.txt':'1','old.txt':'2','edited.txt':'mine','new.txt':'mine','gone.txt':'1'})
 def test_a_damaged_pending_record_does_not_block_the_next_save(self):
  self.share({'x.txt':'1'}); self.write(self.a,'x.txt','2'); (self.a/'.aihub'/'pending.json').write_bytes(b'{"ver'); self.assertIn('damaged',str(self.cli(self.a,'retry')[1])); self.ok(client.push,self.a,'2'); self.assertEqual(self.text('x.txt'),'2')
