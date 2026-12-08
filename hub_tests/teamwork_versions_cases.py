"""Teamwork subtask 1 (docs/design-teamwork.md): per-file versions and partial file sync. The shared pieces (holders, save checks and hooks,
teamwork settings), the file_versions table with its save hook and backfill, read_file line ranges, file_history, file_versions, changes_since,
and merging on the hub a save made on an older revision (patch_files and checkpoint with merge=true)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import file_versions as fv, holders, save_hooks, teamwork, textpatch
from hubweb import operations
__all__=['MergeTextTests','FileVersionTests','PartialSyncTests','MergeSaveTests','TeamworkSettingsTests','TeamworkServerTests','TeamworkMcpTests']

def text(p,path,rev=None): return store.read_file(p,path,rev,include_base64=False)['text']
def rev(p): return store.get_project(p,history=False)['revision']
def rows(p,path=None):
 with store.connect() as c:
  q='SELECT path,revision,op,hash,key,session FROM file_versions WHERE project=?'+(' AND path=?' if path else '')+' ORDER BY revision,path'
  return [tuple(r) for r in c.execute(q,(p,path) if path else (p,))]
def mark(p):
 with store.connect() as c: return fv._marks(c).get(p)
BASE=''.join(f'line {i}\n' for i in range(1,21))

class MergeTextTests(unittest.TestCase):
 def test_changes_to_different_lines_merge_and_the_same_lines_conflict(self):
  ours=BASE.replace('line 2\n','LINE 2\n'); theirs=BASE.replace('line 18\n','LINE 18\n')
  self.assertEqual(textpatch.merge3(BASE,ours,theirs),(BASE.replace('line 2\n','LINE 2\n').replace('line 18\n','LINE 18\n'),[]))
  self.assertEqual(textpatch.merge3(BASE,BASE.replace('line 5\n','five\n'),BASE.replace('line 5\n','FIVE\n')),(None,[(5,5)]))
  self.assertEqual(textpatch.merge3(BASE,ours,ours),(ours,[]))   # the same change on both sides
  self.assertEqual(textpatch.merge3(BASE,BASE,theirs),(theirs,[]))
  ins=textpatch.merge3(BASE,BASE.replace('line 3\n','line 3\nours\n'),BASE.replace('line 10\n','line 10\ntheirs\n'))[0]
  self.assertIn('line 3\nours\nline 4',ins); self.assertIn('line 10\ntheirs\nline 11',ins)
  self.assertEqual(textpatch.merge3(BASE,BASE.replace('line 3\n','line 3\na\n'),BASE.replace('line 3\n','line 3\nb\n'))[1],[(4,3)])   # both insert after line 3
 def test_line_endings_and_the_last_line(self):
  crlf=BASE.replace('\n','\r\n')
  merged,clash=textpatch.merge3(crlf,crlf.replace('line 1\r\n','one\r\n'),BASE.replace('line 20\n','twenty\n'))
  self.assertEqual(clash,[]); self.assertEqual(merged,crlf.replace('line 1\r\n','one\r\n').replace('line 20\r\n','twenty\r\n'))   # keeps CRLF
  self.assertEqual(textpatch.merge3('a\nb','A\nb','a\nb\nc')[0],'A\nb\nc')   # a line that is no longer last gets its line break

class FileVersionTests(unittest.TestCase):
 def setUp(self): self.p=store.create_project('Versions '+tag())['id']
 def test_every_way_of_saving_records_the_files_it_changed_and_who(self):
  key=store.tokens_create('versions key '+tag())['id']
  save(self.p,{'a.txt':'one\n','b.txt':'two\n'},auth=key,session='sess-1')
  store.patch_files(self.p,1,'edit',[{'path':'a.txt','old':'one','new':'ONE'},{'path':'b.txt','delete':True}],auth='web',session='sess-2')
  store.restore_revision(self.p,1,2,session='sess-3')
  self.assertEqual(rows(self.p),[('a.txt',1,'add',store.read_file(self.p,'a.txt',1)['hash'],key,'sess-1'),('b.txt',1,'add',store.read_file(self.p,'b.txt',1)['hash'],key,'sess-1'),
   ('a.txt',2,'change',store.read_file(self.p,'a.txt',2)['hash'],'web','sess-2'),('b.txt',2,'delete','','web','sess-2'),
   ('a.txt',3,'change',store.read_file(self.p,'a.txt',1)['hash'],'','sess-3'),('b.txt',3,'add',store.read_file(self.p,'b.txt',1)['hash'],'','sess-3')])
  self.assertEqual(mark(self.p),3)
  self.assertEqual(store.get_project(self.p)['checkpoint'].get('session'),'sess-3')
  h=store.file_history(self.p,'a.txt')
  self.assertTrue(h['complete']); self.assertEqual([v['revision'] for v in h['versions']],[3,2,1])
  self.assertEqual((h['versions'][1]['by'],h['versions'][1]['session'],h['versions'][1]['summary']),('web','sess-2','edit'))
  self.assertTrue(h['versions'][2]['by'].startswith('versions key'))
  self.assertEqual(store.file_history(self.p,'a.txt',limit=1)['versions'][0]['revision'],3)
  save(self.p,{'c.txt':'x'})   # a save with no session still works, as before
  self.assertEqual(rows(self.p,'c.txt')[0][5],'')
  with self.assertRaisesRegex(ValueError,'session must be text'): save(self.p,{'d.txt':'x'},session='s'*201)
 def test_the_backfill_fills_old_history_gaps_and_pruned_revisions(self):
  for i in range(1,6): save(self.p,{'f.txt':f'v{i}\n',f'only{i}.txt':'x'})
  with store.connect() as c:
   c.execute('DELETE FROM file_versions WHERE project=?',(self.p,))
   marks=fv._marks(c); marks.pop(self.p,None); fv._marks_set(c,marks)
  save(self.p,{'f.txt':'v6\n'},session='live')   # saved while older history is missing: recorded, but the mark waits for the backfill
  self.assertEqual(rows(self.p,'f.txt'),[('f.txt',6,'change',store.read_file(self.p,'f.txt',6)['hash'],'','live')]); self.assertIsNone(mark(self.p))
  self.assertFalse(store.file_history(self.p,'f.txt')['complete'])
  store.checkpoints_prune(self.p,keep_last=2,dry_run=False)   # revisions 1 to 4 lose their manifests
  got=store.file_versions_backfill(max_revisions=3)
  self.assertEqual(got,{'revisions':3,'done':False}); self.assertEqual(mark(self.p),3)   # a limited run stops and says so
  while not store.file_versions_backfill()['done']: pass
  self.assertEqual(mark(self.p),6)
  self.assertEqual([r[1] for r in rows(self.p,'f.txt')],[5,6])   # pruned revisions have no manifest: their changes show under revision 5
  self.assertEqual(rows(self.p,'f.txt')[1][5],'live')   # the row the save wrote keeps who saved it
  self.assertEqual(sorted(r[0] for r in rows(self.p) if r[1]==5),['f.txt']+[f'only{i}.txt' for i in range(1,6)])
  h=store.file_history(self.p,'f.txt'); self.assertTrue(h['complete'])
  save(self.p,{'f.txt':'v7\n'}); self.assertEqual(mark(self.p),7)   # no gap below now: the save moves the mark again
 def test_a_deleted_project_loses_its_rows_and_its_mark(self):
  save(self.p,{'a.txt':'x'}); self.assertEqual(mark(self.p),1)
  store.project_delete(self.p,confirm=self.p)
  self.assertEqual(rows(self.p),[]); store.file_versions_backfill(); self.assertIsNone(mark(self.p))
 def test_save_checks_can_warn_or_refuse_and_hooks_run_in_the_save(self):
  seen=[]
  def warn(c,project_id,base,new,holder,settings):
   if project_id==self.p: seen.append((sorted(new),holder['session'],settings['merge_saves'])); return ['careful']
  def refuse(c,project_id,base,new,holder,settings):
   if project_id==self.p and 'stop.txt' in new: raise save_hooks.Refused('Refused: stop.txt is locked',{'path':'stop.txt'})
  save_hooks.register_check(warn); save_hooks.register_check(refuse)
  try:
   r=save(self.p,{'a.txt':'x'},session='s1')
   self.assertEqual(r['warnings'],['careful']); self.assertEqual(seen,[(['a.txt'],'s1','allow')])
   with self.assertRaises(save_hooks.Refused) as e: save(self.p,{'stop.txt':'x'})
   self.assertEqual(e.exception.details,{'path':'stop.txt'}); self.assertEqual(rev(self.p),1); self.assertEqual(rows(self.p,'stop.txt'),[])   # nothing saved
  finally: save_hooks.CHECKS.remove(warn); save_hooks.CHECKS.remove(refuse)
  self.assertNotIn('warnings',save(self.p,{'b.txt':'y'}))
 def test_holders(self):
  key=store.tokens_create('holder key '+tag())['id']
  h=holders.holder(key,' s1 ','claude')
  self.assertEqual({k:h[k] for k in ('key','session','agent','user')},{'key':key,'session':'s1','agent':'claude','user':None}); self.assertTrue(h['label'].startswith('holder key'))
  self.assertEqual((holders.holder('web')['label'],holders.holder('')['label']),('web','local'))
  self.assertEqual(holders.same_holder(h,dict(h)),(True,''))
  self.assertFalse(holders.same_holder(h,dict(h,session='s2'))[0]); self.assertFalse(holders.same_holder(h,dict(h,key='other'))[0])
  same,warning=holders.same_holder(h,dict(h,session='')); self.assertTrue(same); self.assertIn('no session',warning)

class PartialSyncTests(unittest.TestCase):
 def setUp(self):
  self.p=store.create_project('Partial '+tag())['id']
  save(self.p,{'big.txt':BASE,'gone.txt':'bye\n','img.bin':b'\x89PNG\x00\x01','src/a.py':'a=1\n','src/b.py':'b=1\n'})
 def test_read_file_line_ranges(self):
  r=store.read_file(self.p,'big.txt',start_line=3,line_count=2)
  self.assertEqual((r['text'],r['start_line'],r['line_count'],r['total_lines'],r['revision']),('line 3\nline 4\n',3,2,20,1))
  self.assertEqual(r['hash'],store.read_file(self.p,'big.txt')['hash']); self.assertNotIn('content_base64',r)
  self.assertEqual(store.read_file(self.p,'big.txt',start_line=19)['text'],'line 19\nline 20\n')
  self.assertEqual(store.read_file(self.p,'big.txt',line_count=1)['text'],'line 1\n')
  self.assertEqual(store.read_file(self.p,'big.txt',start_line=40)['line_count'],0)
  self.assertEqual(store.read_file(self.p,'big.txt')['revision'],1)
  for args,why in (({'start_line':0},'at least 1'),({'line_count':True},'whole number')):
   with self.subTest(why=why), self.assertRaisesRegex(ValueError,why): store.read_file(self.p,'big.txt',**args)
  with self.assertRaisesRegex(ValueError,'binary'): store.read_file(self.p,'img.bin',start_line=1)
 def test_file_versions_and_changes_since(self):
  first={path:store.read_file(self.p,path)['hash'] for path in ('big.txt','src/a.py')}
  store.patch_files(self.p,1,'two',[{'path':'big.txt','old':'line 7\n','new':'seven\n'},{'path':'gone.txt','delete':True},{'path':'new.md','content':'# New\n'},
   {'path':'img.bin','content':'now text'}])
  save(self.p,{'src/a.py':'a=2'})
  v=store.file_versions(self.p,['big.txt','src/','missing.txt'])
  self.assertEqual(v['revision'],3); self.assertTrue(v['complete'])
  self.assertEqual(v['files']['big.txt']['changed'],2); self.assertEqual(v['files']['src/a.py']['changed'],3); self.assertEqual(v['files']['src/b.py']['changed'],1)
  self.assertEqual(v['files']['missing.txt'],{'hash':None,'changed':None}); self.assertNotEqual(v['files']['big.txt']['hash'],first['big.txt'])
  self.assertEqual(store.file_versions(self.p,['gone.txt'])['files']['gone.txt'],{'hash':None,'changed':2})
  self.assertEqual(store.file_versions(self.p,revision=1)['files']['src/a.py'],{'hash':first['src/a.py'],'changed':1})
  self.assertEqual(len(store.file_versions(self.p)['files']),5)
  ch=store.changes_since(self.p,1)
  by={x['path']:x for x in ch['changes']}
  self.assertEqual(sorted(by),['big.txt','gone.txt','img.bin','new.md','src/a.py']); self.assertEqual(ch['truncated'],[])
  self.assertIn('-line 7\n+seven\n',by['big.txt']['diff']); self.assertEqual(by['big.txt']['revisions'],[2])
  self.assertEqual(by['new.md'],dict(path='new.md',op='add',old_hash=None,new_hash=store.read_file(self.p,'new.md')['hash'],revisions=[2],text='# New\n'))
  self.assertEqual((by['gone.txt']['op'],by['gone.txt']['new_hash']),('delete',None)); self.assertNotIn('diff',by['gone.txt'])
  self.assertTrue(by['img.bin']['binary'])
  self.assertIn('\\ No newline at end of file',by['src/a.py']['diff'])
  self.assertEqual(textpatch.apply_diff('a=1\n',by['src/a.py']['diff'])[0],'a=2')   # a diff from changes_since applies with patch_files' own engine
  self.assertEqual([x['path'] for x in store.changes_since(self.p,1,['src/'])['changes']],['src/a.py'])
  self.assertEqual(store.changes_since(self.p,3)['changes'],[])
  cut=store.changes_since(self.p,1,max_bytes=1000)   # the smallest budget: big.txt's diff fits, the rest still fit too
  self.assertEqual(cut['truncated'],[])
  save(self.p,{'huge.txt':'x\n'*2000})
  cut=store.changes_since(self.p,3,max_bytes=1000)
  self.assertEqual(cut['truncated'],['huge.txt']); self.assertTrue(cut['changes'][0]['left_out']); self.assertNotIn('text',cut['changes'][0])
  with self.assertRaisesRegex(ValueError,'after the latest'): store.changes_since(self.p,99)
  store.checkpoints_prune(self.p,keep_last=1,dry_run=False)
  with self.assertRaisesRegex(ValueError,'pruned.*start from a later revision'): store.changes_since(self.p,1)
  with self.assertRaisesRegex(ValueError,'paths is a list'): store.file_versions(self.p,'big.txt')

class MergeSaveTests(unittest.TestCase):
 def setUp(self):
  self.p=store.create_project('Merge '+tag())['id']
  save(self.p,{'app.py':BASE,'other.txt':'o\n','img.bin':b'\x00\x01','notes.md':'n\n'})
  save(self.p,{'app.py':BASE.replace('line 18\n','theirs 18\n'),'img.bin':b'\x00\x02','theirs.txt':'t\n'},session='them')   # someone else saved revision 2
 def test_patch_files_merges_edits_that_still_fit(self):
  with self.assertRaisesRegex(ValueError,'Conflict: server revision is 2; read the files again'): store.patch_files(self.p,1,'late',[{'path':'app.py','old':'line 2\n','new':'ours 2\n'}])
  r=store.patch_files(self.p,1,'merged',[{'path':'app.py','old':'line 2\n','new':'ours 2\n'},{'path':'app.py','diff':'@@ -9,3 +9,3 @@\n line 9\n-line 10\n+ours 10\n line 11\n'},
   {'path':'other.txt','content':'mine\n'},{'path':'notes.md','delete':True}],merge=True,session='us')
  self.assertEqual(r['revision'],3); self.assertEqual(r['merged_over'],[2]); self.assertEqual(r['others_changed'],['img.bin','theirs.txt']); self.assertEqual(r['merged'],['app.py'])
  self.assertEqual(text(self.p,'app.py'),BASE.replace('line 2\n','ours 2\n').replace('line 10\n','ours 10\n').replace('line 18\n','theirs 18\n'))
  self.assertEqual(text(self.p,'other.txt'),'mine\n'); self.assertEqual(text(self.p,'theirs.txt'),'t\n')
  self.assertEqual(store.get_project(self.p)['checkpoint']['merged_base'],1)
  self.assertEqual(rows(self.p,'app.py')[-1][4:],('','us'))
  c=store.patch_files(self.p,1,'whole',[{'path':'app.py','content':BASE.replace('line 5\n','five\n')}],merge=True)   # a whole new text is merged line by line
  self.assertEqual(text(self.p,'app.py'),BASE.replace('line 2\n','ours 2\n').replace('line 5\n','five\n').replace('line 10\n','ours 10\n').replace('line 18\n','theirs 18\n'))
  self.assertEqual(c['merged_over'],[2,3])
  plain=store.patch_files(self.p,4,'plain',[{'path':'other.txt','old':'mine','new':'MINE'}],merge=True)   # merge=true on the latest revision is a plain save
  self.assertNotIn('merged_over',plain)
 def test_conflicts_save_nothing_and_list_every_file(self):
  edits=[{'path':'other.txt','content':'fine\n'},{'path':'app.py','old':'line 18\n','new':'ours 18\n'},{'path':'img.bin','delete':True},
   {'path':'app.py','old':'line 1\n','new':'one\n'},{'path':'theirs.txt','content':'x'}]
  with self.assertRaises(save_hooks.Refused) as e: store.patch_files(self.p,1,'clash',edits,merge=True)
  msg=str(e.exception); d=e.exception.details
  self.assertTrue(msg.startswith('Conflict: nothing saved. 3 file(s)')); self.assertIn('Read those files again at revision 2',msg)
  self.assertEqual([(x['path'],x['edit']) for x in d['conflicts']],[('app.py',2),('img.bin',3),('theirs.txt',5)])   # theirs.txt: both added it, with different text
  self.assertEqual(d['conflicts'][1]['current_hash'],store.read_file(self.p,'img.bin')['hash']); self.assertEqual((d['current_revision'],d['base_revision']),(2,1))
  self.assertEqual(rev(self.p),2); self.assertEqual(text(self.p,'other.txt'),'o\n')   # all or nothing
  self.assertEqual(store.patch_files(self.p,1,'both added',[{'path':'theirs.txt','content':'t\n'}],merge=True)['revision'],3)   # the same new file on both sides
  for edit,why in (({'path':'img.bin','hash':sha(b'z')},'not merged'),({'path':'app.py','old':'line','new':'L','all':True},'"all": true'),
                   ({'path':'app.py','content':BASE.replace('line 18\n','ours 18\n')},'same lines \\(line 18 of your base\\)'),
                   ({'path':'app.py','diff':'@@ -17,3 +17,3 @@\n line 17\n-line 18\n+x\n line 19\n'},'no longer fits')):
   with self.subTest(why=why), self.assertRaisesRegex(save_hooks.Refused,why): store.patch_files(self.p,1,'bad',[edit],merge=True)
  with self.assertRaisesRegex(ValueError,'Edit 1 \\(other.txt\\): `old` was not found'): store.patch_files(self.p,1,'bad',[{'path':'other.txt','old':'nope','new':'x'}],merge=True)   # a file nobody else changed: an ordinary error
 def test_dry_runs_and_the_never_setting(self):
  d=store.patch_files(self.p,1,'try',[{'path':'app.py','old':'line 2\n','new':'ours 2\n'}],dry_run=True,merge=True)
  self.assertEqual((d['would_merge'],d['would_be_revision'],d['merged_over']),(True,3,[2])); self.assertIn('-line 2\n+ours 2\n',d['diff']); self.assertNotIn('revision',d)
  bad=store.patch_files(self.p,1,'try',[{'path':'img.bin','delete':True}],dry_run=True,merge=True)
  self.assertEqual((bad['would_merge'],bad['conflicts'][0]['path']),(False,'img.bin'))
  c=store.checkpoint(self.p,1,'try',files={'app.py':enc(BASE.replace('line 18\n','x\n'))},merge=True,dry_run=True)
  self.assertFalse(c['would_merge']); self.assertNotIn('revision',c); self.assertEqual(rev(self.p),2)
  try:
   store.teamwork_settings_set({'merge_saves':'never'})
   with self.assertRaisesRegex(ValueError,'does not merge saves made on an older revision'): store.patch_files(self.p,1,'x',[{'path':'other.txt','content':'y'}],merge=True)
  finally: store.teamwork_settings_set({'merge_saves':None})
  with self.assertRaisesRegex(ValueError,'not a revision of this project'): store.patch_files(self.p,7,'x',[{'path':'other.txt','content':'y'}],merge=True)
  with self.assertRaisesRegex(ValueError,'true or false'): store.patch_files(self.p,2,'x',[{'path':'other.txt','content':'y'}],merge='yes')
 def test_checkpoint_merges_whole_files(self):
  r=store.checkpoint(self.p,1,'ckpt',files={'app.py':enc(BASE.replace('line 3\n','ours 3\n')),'other.txt':enc('o2\n'),'img.bin':enc(b'\x00\x01')},deleted=['notes.md'],merge=True,session='us')
  self.assertEqual((r['revision'],r['merged'],r['others_changed']),(3,['app.py'],['theirs.txt']))
  self.assertEqual(text(self.p,'app.py'),BASE.replace('line 3\n','ours 3\n').replace('line 18\n','theirs 18\n'))
  self.assertEqual(base64.b64decode(store.read_file(self.p,'img.bin')['content_base64']),b'\x00\x02')   # sent unchanged from the base: their newer version stays
  self.assertNotIn('notes.md',store.get_project(self.p)['manifest'])
  save(self.p,{'theirs.txt':'t2\n'})
  for kw,why in ((dict(files={'img.bin':enc(b'\x00\x09')}),'binary'),(dict(deleted=['theirs.txt']),'deleting it would drop their change'),
                 (dict(files={'app.py':enc(BASE.replace('line 18\n','ours 18\n'))}),'same lines')):
   with self.subTest(why=why), self.assertRaisesRegex(save_hooks.Refused,why): store.checkpoint(self.p,1,'bad',merge=True,**kw)
  self.assertEqual(rev(self.p),4)
  with store.connect() as c: c.execute('DELETE FROM checkpoints WHERE project=? AND revision=1',(self.p,))
  with self.assertRaisesRegex(ValueError,'your base revision cannot be merged'): store.checkpoint(self.p,1,'gone',files={'x.txt':enc('x')},merge=True)

class TeamworkSettingsTests(unittest.TestCase):
 def tearDown(self): store.teamwork_settings_set({'merge_saves':None})
 def test_defaults_owner_choices_and_validation(self):
  t=store.teamwork_settings()   # subtask 2 (hub 1.30.0) added the lock settings: teamwork_locks_cases covers them
  self.assertEqual((t['mode'],t['settings']['merge_saves'],t['choices']['merge_saves'],t['own']),('single','allow',['allow','never'],[]))
  self.assertEqual(store.teamwork_settings_set({'merge_saves':'never'})['settings']['merge_saves'],'never')
  self.assertEqual(store.teamwork_settings_set({'merge_saves':'allow'})['own'],['merge_saves'])   # the owner's own choice is kept even when it equals the default
  store.teamwork_settings_set({'merge_saves':None})
  with store.connect() as c: self.assertIsNone(c.execute("SELECT 1 FROM meta WHERE key='teamwork'").fetchone())
  for settings,why in (({'merge_saves':'maybe'},'must be one of'),({'colour':'on'},'Unknown teamwork setting'),({},'at least one'),('never','at least one')):
   with self.subTest(why=why), self.assertRaisesRegex(ValueError,why): store.teamwork_settings_set(settings)
  self.assertIn('teamwork_settings',operations.OPS); self.assertIn('teamwork_settings_set',operations.ADMIN); self.assertNotIn('teamwork_settings_set',operations.OPS)
  self.assertNotIn('teamwork_settings_set',operations.UNAUDITED)
  self.assertEqual(teamwork.hub_mode.__module__,'hubstore.teamwork')

class TeamworkServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  from hubweb import login_creds as lc
  import server
  cls.server=server; cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_rpc_conflicts_reads_and_the_owner_setting(self):
  self.assertGreaterEqual(tuple(map(int,self.server.VERSION.split('.'))),(1,29,0))
  key=store.tokens_create('teamwork rpc '+tag()); h={'Authorization':'Bearer '+key['token']}
  p=store.create_project('RPC merge '+tag())['id']; save(p,{'a.txt':BASE}); save(p,{'a.txt':BASE.replace('line 9\n','nine\n')})
  clash=self.rpc(h,'patch_files',project_id=p,base_revision=1,summary='x',edits=[{'path':'a.txt','old':'line 9\n','new':'NINE\n'}],merge=True,session='s')
  self.assertEqual(clash.status_code,409,clash.text); self.assertEqual(clash.json()['details']['conflicts'][0]['path'],'a.txt')
  ok=self.rpc(h,'patch_files',project_id=p,base_revision=1,summary='y',edits=[{'path':'a.txt','old':'line 1\n','new':'one\n'}],merge=True,session='s')
  self.assertEqual(ok.status_code,200,ok.text); self.assertEqual(ok.json()['merged_over'],[2])
  self.assertEqual(self.rpc(h,'checkpoint',project_id=p,base_revision=1,summary='d',files={'b.txt':enc('b')},merge=True,dry_run=True).json()['would_merge'],True)
  hist=self.rpc(h,'file_history',project_id=p,path='a.txt').json()
  self.assertEqual(hist['versions'][0]['session'],'s'); self.assertTrue(hist['versions'][0]['by'].startswith('teamwork rpc'))
  self.assertEqual(self.rpc(h,'changes_since',project_id=p,since_revision=2).json()['changes'][0]['op'],'change')
  self.assertEqual(self.rpc(h,'file_versions',project_id=p,paths=['a.txt']).json()['files']['a.txt']['changed'],3)
  self.assertEqual(self.rpc(h,'read_file',project_id=p,path='a.txt',start_line=1,line_count=1).json()['text'],'one\n')
  self.assertEqual(self.rpc(h,'teamwork_settings').json()['settings']['merge_saves'],'allow')
  self.assertEqual(self.rpc(h,'teamwork_settings_set',settings={'merge_saves':'never'}).status_code,400)   # the owner's: the portal only
  try:
   self.assertEqual(self.rpc(self.web,'teamwork_settings_set',settings={'merge_saves':'never'}).status_code,200)
   self.assertEqual(store.audit_list()[0]['operation'],'teamwork_settings_set')   # audit-logged
   self.assertIn('does not merge',self.rpc(h,'patch_files',project_id=p,base_revision=1,summary='z',edits=[{'path':'c.txt','content':'c'}],merge=True).json()['error'])
  finally: store.teamwork_settings_set({'merge_saves':None})
 def test_read_only_and_restricted_keys(self):
  p=store.create_project('RPC access '+tag())['id']; save(p,{'a.txt':'x'})
  ro=store.tokens_create('teamwork read-only '+tag())
  store.key_policy(ro['id'],read_only=True,can_publish=True)
  h={'Authorization':'Bearer '+ro['token']}
  for op,args in (('file_history',{'path':'a.txt'}),('file_versions',{}),('changes_since',{'since_revision':0})):
   with self.subTest(op=op): self.assertEqual(self.rpc(h,op,project_id=p,**args).status_code,200)
  self.assertEqual(self.rpc(h,'patch_files',project_id=p,base_revision=1,summary='x',edits=[{'path':'a.txt','content':'y'}],merge=True).status_code,403)
  limited=store.tokens_create('teamwork restricted '+tag()); store.device_restrict(limited['id'],True)
  self.assertEqual(self.rpc({'Authorization':'Bearer '+limited['token']},'file_history',project_id=p,path='a.txt').status_code,403)

class TeamworkMcpTests:
 """MCP: the version tools are listed and work for a connector key, and merge and session reach patch_files. Copied onto EndToEnd by test_hub.py."""
 def test_version_tools_over_mcp(self):
  k=store.tokens_create('Connector: Teamwork '+tag()); h=self.mcp_headers(k['token'])
  tools={t['name']:t for t in self.mcp(h,'tools/list').json()['result']['tools']}
  self.assertLessEqual({'file_history','file_versions','changes_since','teamwork_settings'},set(tools))
  for name,arg in (('patch_files','merge'),('patch_files','session'),('checkpoint','merge'),('checkpoint','dry_run'),('restore_revision','session'),('restore_revision','paths'),('upload_part','session'),('read_file','start_line')):
   self.assertIn(arg,tools[name]['inputSchema']['properties'],name)
  p=store.create_project('MCP versions '+tag())['id']; save(p,{'a.txt':BASE}); save(p,{'a.txt':BASE.replace('line 20\n','twenty\n')})
  r=self.call(h,'patch_files',project_id=p,base_revision=1,summary='merged over mcp',edits=[{'path':'a.txt','old':'line 1\n','new':'one\n'}],merge=True,session='duet-1')
  self.assertFalse(r.get('isError'),r)
  hist=json.loads(self.call(h,'file_history',project_id=p,path='a.txt')['content'][0]['text'])
  self.assertEqual((hist['versions'][0]['revision'],hist['versions'][0]['session']),(3,'duet-1'))
  clash=self.call(h,'patch_files',project_id=p,base_revision=1,summary='late',edits=[{'path':'a.txt','old':'line 20\n','new':'x\n'}],merge=True)
  self.assertTrue(clash.get('isError')); self.assertIn('Conflict: nothing saved',clash['content'][0]['text'])
  ch=json.loads(self.call(h,'changes_since',project_id=p,since_revision=2)['content'][0]['text'])
  self.assertIn('+one',ch['changes'][0]['diff'])
  part=json.loads(self.call(h,'read_file',project_id=p,path='a.txt',start_line=20,line_count=1,include_base64=False)['content'][0]['text'])
  self.assertEqual(part['text'],'twenty\n')
