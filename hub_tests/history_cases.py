"""Project history: views, diffs and restore."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

class ProjectViewTests(unittest.TestCase):
 def test_list_projects_is_a_summary_and_still_lists_archived(self):
  t=tag(); p=store.create_project('Listing '+t,'D'*5000)['id']; empty=store.create_project('Empty '+t,'short')['id']
  save(p,{'a.txt':'x'},'S'*500,prompt='secret-prompt'*100,next_steps='secret-next',model='m1',device='d1')
  rows={r['id']:r for r in store.list_projects()}; row=rows[p]
  self.assertFalse(row['archived']); self.assertEqual(row['revision'],1)
  self.assertEqual(row['description'],'D'*400+'…')  # long descriptions are cut
  self.assertEqual(row['last'],dict(summary='S'*200+'…',model='m1',device='d1'))
  self.assertNotIn('secret-prompt',json.dumps(row)); self.assertNotIn('secret-next',json.dumps(row))
  self.assertEqual(rows[empty]['description'],'short'); self.assertEqual(rows[empty]['last']['summary'],'')  # no checkpoint yet
  store.project_archive(p); rows={r['id']:r for r in store.list_projects()}
  self.assertTrue(rows[p]['archived']); self.assertFalse(rows[empty]['archived'])  # archived projects are still listed
 def test_get_project_history_is_a_summary_with_options(self):
  p=store.create_project('History '+tag())['id']
  for i in range(1,6): save(p,{'f.txt':'v%d'%i},'summary %d'%i if i!=3 else 'L'*1000,prompt='P'*3000+str(i),next_steps='N%d'%i,model='m',device='d',event_id='ev%d'%i)
  got=store.get_project(p); self.assertEqual([h['revision'] for h in got['history']],[5,4,3,2,1])  # newest first
  for h in got['history']: self.assertEqual(set(h['metadata']),{'summary','model','device','event_id'}); self.assertIn('created',h)
  self.assertEqual(got['history'][0]['metadata']['event_id'],'ev5'); self.assertEqual(got['history'][2]['metadata']['summary'],'L'*300+'…')
  self.assertNotIn('P'*100,json.dumps(got['history'])); self.assertEqual((got['history_total'],got['pruned_total']),(5,0))
  self.assertEqual(got['checkpoint']['prompt'],'P'*3000+'5'); self.assertEqual(got['checkpoint']['next_steps'],'N5')  # the selected revision is complete
  old=store.get_project(p,revision=2); self.assertEqual(old['checkpoint']['prompt'],'P'*3000+'2'); self.assertEqual(old['manifest'],store.get_project(p,revision=2)['manifest'])
  self.assertEqual(len(old['history']),5)  # history is always the whole project, not just up to the selected revision
  few=store.get_project(p,history_limit=2); self.assertEqual([h['revision'] for h in few['history']],[5,4]); self.assertEqual(few['history_total'],5)
  self.assertEqual(len(store.get_project(p,history_limit=0)['history']),1); self.assertEqual(len(store.get_project(p,history_limit=-3)['history']),1)  # at least one entry
  full=store.get_project(p,full_history=True)['history']; self.assertEqual(full[0]['metadata']['prompt'],'P'*3000+'5'); self.assertEqual(full[0]['metadata']['next_steps'],'N5'); self.assertEqual(full[2]['metadata']['summary'],'L'*1000)
  none=store.get_project(p,history=False); self.assertEqual(none['history'],[]); self.assertEqual(none['checkpoint']['prompt'],'P'*3000+'5'); self.assertEqual(none['history_total'],5)
 def test_read_file_base64_is_optional_for_text_only(self):
  p=store.create_project('Read '+tag())['id']; binary=b'\xff\xfe\x00\x01'; save(p,{'t.txt':'héllo','b.bin':binary})
  default=store.read_file(p,'t.txt'); self.assertEqual(default['text'],'héllo'); self.assertEqual(base64.b64decode(default['content_base64']),'héllo'.encode())  # unchanged default
  lean=store.read_file(p,'t.txt',include_base64=False); self.assertEqual(lean['text'],'héllo'); self.assertNotIn('content_base64',lean); self.assertEqual(lean['size'],len('héllo'.encode()))
  for kw in ({},{'include_base64':False}):
   b=store.read_file(p,'b.bin',**kw); self.assertIsNone(b['text']); self.assertEqual(base64.b64decode(b['content_base64']),binary)  # binary always carries its bytes
  self.assertEqual(base64.b64decode(store.read_file(p,'t.txt',include_text=False)['content_base64']),'héllo'.encode())
class DiffTests(unittest.TestCase):
 def setUp(self):
  self.p=store.create_project('Diff '+tag())['id']
  save(self.p,{'a.txt':'one\ntwo\nthree\n','b.txt':'bee','u.txt':'same'})
  save(self.p,{'a.txt':'one\n2\nthree\n','c.txt':'new'},deleted=['b.txt'])
 def test_added_removed_changed_unchanged(self):
  d=store.diff_revisions(self.p,1,2); self.assertEqual((d['added'],d['removed'],d['changed'],d['unchanged']),(['c.txt'],['b.txt'],['a.txt'],1))
  self.assertEqual((d['a'],d['b'],d['project']),(1,2,self.p)); self.assertNotIn('file',d)
  r=store.diff_revisions(self.p,2,1); self.assertEqual((r['added'],r['removed']),(['b.txt'],['c.txt']))  # reversing swaps the sides
  self.assertEqual(store.diff_revisions(self.p,1,1)['changed'],[]); self.assertEqual(store.diff_revisions(self.p,1,1)['unchanged'],3)
 def test_revision_zero_and_default_latest(self):
  d=store.diff_revisions(self.p,0); self.assertEqual((d['b'],d['added'],d['removed'],d['changed'],d['unchanged']),(2,['a.txt','c.txt','u.txt'],[],[],0))
  self.assertEqual(store.diff_revisions(self.p,1),store.diff_revisions(self.p,1,2))
  self.assertEqual(store.diff_revisions(self.p,2,0)['removed'],['a.txt','c.txt','u.txt'])
  with self.assertRaisesRegex(ValueError,'not found'): store.diff_revisions(self.p,1,9)
  with self.assertRaises(ValueError): store.diff_revisions(self.p,-1)
  with self.assertRaises(ValueError): store.diff_revisions('nope',1)
 def test_unified_diff_of_a_text_file(self):
  f=store.diff_revisions(self.p,1,2,path='a.txt')['file']
  self.assertEqual((f['path'],f['truncated']),('a.txt',False)); self.assertNotIn('binary',f); self.assertNotEqual(f['old_hash'],f['new_hash'])
  self.assertIn('--- a.txt (revision 1)',f['diff']); self.assertIn('+++ a.txt (revision 2)',f['diff']); self.assertIn('-two',f['diff']); self.assertIn('+2',f['diff'])
  added=store.diff_revisions(self.p,1,2,path='c.txt')['file']; self.assertIsNone(added['old_hash']); self.assertIn('+new',added['diff'])
  gone=store.diff_revisions(self.p,1,2,path='b.txt')['file']; self.assertIsNone(gone['new_hash']); self.assertIn('-bee',gone['diff'])
  same=store.diff_revisions(self.p,1,2,path='u.txt')['file']; self.assertEqual(same['diff'],'')
 def test_binary_and_oversized_files_are_flagged_not_diffed(self):
  p=store.create_project('Diff bin '+tag())['id']; save(p,{'x.bin':b'\xff\xfe\x00','y.txt':'x'*20,'z.txt':'text'}); save(p,{'x.bin':b'\xfe\xff','y.txt':'y'*20,'z.txt':b'\xff'})
  for name in ('x.bin','z.txt'):  # binary on both sides, or on one side only
   f=store.diff_revisions(p,1,2,path=name)['file']; self.assertTrue(f['binary'],name); self.assertNotIn('diff',f)
  old=store.MAX_DIFF_FILE; store.MAX_DIFF_FILE=10
  try: f=store.diff_revisions(p,1,2,path='y.txt')['file']
  finally: store.MAX_DIFF_FILE=old
  self.assertTrue(f['binary']); self.assertNotIn('diff',f)
  self.assertIn('diff',store.diff_revisions(p,1,2,path='y.txt')['file'])  # back under the limit it is a normal text diff
 def test_text_diff_is_truncated_at_the_cap(self):
  p=store.create_project('Diff cap '+tag())['id']; save(p,{'t.txt':'a\n'*50}); save(p,{'t.txt':'b\n'*50}); old=store.MAX_DIFF_TEXT; store.MAX_DIFF_TEXT=100
  try: f=store.diff_revisions(p,1,2,path='t.txt')['file']
  finally: store.MAX_DIFF_TEXT=old
  self.assertTrue(f['truncated']); self.assertEqual(len(f['diff']),100)
 def test_bad_paths(self):
  with self.assertRaisesRegex(ValueError,'neither'): store.diff_revisions(self.p,1,2,path='nothing.txt')
  for bad in ('../x','/abs','a\\b','.env'):
   with self.assertRaises(ValueError,msg=bad): store.diff_revisions(self.p,1,2,path=bad)
class RestoreTests(unittest.TestCase):
 def setUp(self):
  self.p=store.create_project('Restore '+tag())['id']
  save(self.p,{'a.txt':'one','b.txt':'bee'},'first',prompt='old prompt',next_steps='old next')
  save(self.p,{'a.txt':'two','c.txt':'sea'},'second',deleted=['b.txt'])
  save(self.p,{'a.txt':'three'},'third')
 def test_restore_makes_a_new_revision_and_keeps_history(self):
  r=store.restore_revision(self.p,1,3,model='m',device='dev'); self.assertEqual((r['revision'],r['restored_from'],r['files']),(4,1,2))
  got=store.get_project(self.p); self.assertEqual(got['revision'],4); self.assertEqual(got['manifest'],store.get_project(self.p,revision=1)['manifest'])
  self.assertEqual([h['revision'] for h in got['history']],[4,3,2,1])  # nothing between was lost
  cp=got['checkpoint']; self.assertEqual(cp['restored_from'],1); self.assertEqual(cp['summary'],'Restored the files of revision 1'); self.assertEqual((cp['prompt'],cp['next_steps']),('old prompt','old next'))
  self.assertEqual((cp['model'],cp['device']),('m','dev')); self.assertEqual(got['history'][0]['metadata']['restored_from'],1)
  self.assertEqual(store.read_file(self.p,'a.txt')['text'],'one'); self.assertEqual(store.read_file(self.p,'b.txt')['text'],'bee')  # files come back readable
  with self.assertRaisesRegex(ValueError,'File not found'): store.read_file(self.p,'c.txt')
  self.assertEqual(store.read_file(self.p,'a.txt',revision=3)['text'],'three')  # the revisions in between are intact
  self.assertEqual(store.restore_revision(self.p,3,4,summary='undo the restore')['revision'],5); self.assertEqual(store.read_file(self.p,'a.txt')['text'],'three')  # a restore can itself be undone
 def test_stale_base_revision_is_a_conflict(self):
  with self.assertRaisesRegex(ValueError,'^Conflict:'): store.restore_revision(self.p,1,2)
  with self.assertRaisesRegex(ValueError,'^Conflict:'): store.restore_revision(self.p,1,9)
  self.assertEqual(store.get_project(self.p)['revision'],3)
  for bad in ('3',None,True):
   with self.assertRaises(ValueError): store.restore_revision(self.p,1,bad)
  with self.assertRaisesRegex(ValueError,'not found'): store.restore_revision(self.p,7,3)
 def test_restoring_the_current_content_changes_nothing(self):
  self.assertEqual(store.restore_revision(self.p,3,3),{'revision':3,'unchanged':True,'files':2})
  store.restore_revision(self.p,1,3); again=store.restore_revision(self.p,1,4)  # revision 4 already has revision 1's files
  self.assertEqual((again['revision'],again['unchanged']),(4,True)); self.assertEqual(store.get_project(self.p)['revision'],4)
 def test_restore_queues_a_sync_for_home_devices(self):
  home=store.tokens_create('home-'+tag())['id']; store.home_set(self.p,home); store.tasks_claim(home); [store.tasks_report(home,t['id'],'done') for t in store.tasks_list(self.p,home) if t['status']=='running']
  store.restore_revision(self.p,1,3); pending=[t for t in store.tasks_list(self.p,home) if t['status']=='pending']
  self.assertEqual([(t['kind'],t['revision']) for t in pending],[('sync',4)])
 def test_restore_records_the_writer(self):
  store.restore_revision(self.p,1,3,auth='web'); self.assertEqual(store.get_project(self.p)['checkpoint']['auth'],'web')
  label='lbl-'+tag(); dev=store.tokens_create(label)['id']; store.restore_revision(self.p,3,4,auth=dev); self.assertEqual(store.get_project(self.p)['checkpoint']['auth'],label)
  store.restore_revision(self.p,1,5,auth='deadbeef'); self.assertEqual(store.get_project(self.p)['checkpoint']['auth'],'unknown key')  # e.g. a key revoked since
