"""Project lifecycle: pruning, archive and delete, content search."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

class PruneTests(unittest.TestCase):
 def build(self,n=6):
  """A project with n revisions: f.txt differs in each, keep.txt never changes. Returns (project, tag, sizes of f.txt per revision)."""
  t=tag(); p=store.create_project('Prune '+t)['id']; self.contents={}
  for i in range(1,n+1):
   self.contents[i]=(f'{t}-v{i}-'*(10*i)).encode(); save(p,{'f.txt':self.contents[i],'keep.txt':t+'keep'},f'rev {i}',prompt='long prompt %d'%i,model='mod',device='dev',auth='web')
  return p,t
 def freed(self,revs,skip=()): return sum(len(self.contents[i]) for i in revs if i not in skip)
 def test_dry_run_changes_nothing_and_matches_the_real_run(self):
  p,t=self.build(); before=store.get_project(p); stats=store.project_stats(p)
  dry=store.checkpoints_prune(p,keep_last=2); self.assertEqual((dry['revisions'],dry['first'],dry['last'],dry['pruned']),(4,1,4,False)); self.assertEqual(dry['bytes'],self.freed([1,2,3,4]))
  self.assertEqual(store.checkpoints_prune(p,keep_last=2,dry_run=True),dry)
  after=store.get_project(p); self.assertEqual((after['history_total'],after['pruned_total']),(6,0)); self.assertEqual(after['history'],before['history']); self.assertEqual(store.project_stats(p),stats)
  self.assertEqual(store.read_file(p,'f.txt',revision=1)['text'].split('-v')[0],t)
  real=store.checkpoints_prune(p,keep_last=2,dry_run=False); self.assertTrue(real['pruned']); self.assertEqual({k:real[k] for k in ('revisions','first','last','bytes')},{k:dry[k] for k in ('revisions','first','last','bytes')})
  self.assertEqual(store.checkpoints_prune(p,keep_last=2,dry_run=False)['revisions'],0)  # pruning twice is harmless
  self.assertEqual(store.checkpoints_prune(p,keep_last=2),dict(project=p,revisions=0,first=None,last=None,pruned=False,bytes=0))
  self.assertEqual(store.get_project(p)['pruned_total'],4); self.assertEqual(store.get_project(p)['history_total'],2)
 def test_history_shows_pruned_revisions_as_summaries(self):
  p,t=self.build(); store.checkpoints_prune(p,keep_last=2,dry_run=False); got=store.get_project(p)
  self.assertEqual([(h['revision'],h.get('pruned',False)) for h in got['history']],[(6,False),(5,False),(4,True),(3,True),(2,True),(1,True)])
  pr=got['history'][-1]; self.assertEqual(pr['metadata'],dict(summary='rev 1',model='mod',device='web',event_id='')); self.assertIn('created',pr)  # who wrote it: the authenticated writer wins over the free-text device
  self.assertEqual([h['revision'] for h in store.get_project(p,history_limit=3)['history']],[6,5,4])  # the limit covers kept and pruned entries together
  self.assertEqual([h['revision'] for h in store.get_project(p,history_limit=2)['history']],[6,5]); self.assertEqual(store.get_project(p,history=False)['history'],[])
  st=store.project_stats(p); self.assertEqual((st['revisions'],st['pruned']),(2,4))
 def test_pruned_revisions_cannot_be_opened_compared_or_restored(self):
  p,t=self.build(); store.checkpoints_prune(p,keep_last=2,dry_run=False)
  with self.assertRaisesRegex(ValueError,'pruned'): store.get_project(p,revision=2)
  with self.assertRaisesRegex(ValueError,'pruned'): store.diff_revisions(p,2,6)
  with self.assertRaisesRegex(ValueError,'pruned'): store.diff_revisions(p,6,2)
  with self.assertRaisesRegex(ValueError,'pruned'): store.diff_revisions(p,3,path='f.txt')
  with self.assertRaisesRegex(ValueError,'pruned'): store.restore_revision(p,2,6)
  with self.assertRaises(ValueError): store.read_file(p,'f.txt',revision=2)
  self.assertEqual(store.get_project(p,revision=5)['manifest'],store.get_project(p,revision=5)['manifest']); self.assertEqual(store.diff_revisions(p,5,6)['changed'],['f.txt'])  # kept ones are fine
  self.assertEqual(store.restore_revision(p,5,6)['revision'],7)
 def test_current_revision_is_always_kept(self):
  for keep in (0,-4):
   p,t=self.build(3); dry=store.checkpoints_prune(p,keep_last=keep); self.assertEqual((dry['revisions'],dry['first'],dry['last']),(2,1,2),keep)
   store.checkpoints_prune(p,keep_last=keep,dry_run=False); got=store.get_project(p); self.assertEqual((got['revision'],got['history_total']),(3,1)); self.assertEqual(store.read_file(p,'f.txt')['text'].encode(),self.contents[3])
  p,t=self.build(3); self.assertEqual(store.checkpoints_prune(p,keep_last=50)['revisions'],0)
  empty=store.create_project('Prune empty')['id']; self.assertEqual(store.checkpoints_prune(empty,keep_last=0,dry_run=False)['revisions'],0)
 def test_keep_days_protects_recent_revisions(self):
  p,t=self.build(); age(p,[1,2,3],10)
  self.assertEqual(store.checkpoints_prune(p,keep_last=1,keep_days=20)['revisions'],0)  # everything is newer than 20 days
  d=store.checkpoints_prune(p,keep_last=1,keep_days=5); self.assertEqual((d['revisions'],d['first'],d['last']),(3,1,3))  # revisions 4 and 5 are recent although keep_last=1 would drop them
  store.checkpoints_prune(p,keep_last=1,keep_days=5,dry_run=False); self.assertEqual([h['revision'] for h in store.get_project(p)['history'] if not h.get('pruned')],[6,5,4])
  self.assertEqual(store.checkpoints_prune(p,keep_last=1,keep_days=5,dry_run=False)['revisions'],0)
  age(p,[4,5],10); self.assertEqual(store.checkpoints_prune(p,keep_last=2,keep_days=5)['revisions'],1)  # keep_last still applies: revision 4 is old and outside the newest two
 def test_files_used_by_kept_revisions_or_other_projects_survive(self):
  p,t=self.build(); other=store.create_project('Other '+t)['id']; save(other,{'shared.txt':self.contents[1],'mine.txt':'mine'})
  keep_hash=sha((t+'keep').encode()); h1,h2=sha(self.contents[1]),sha(self.contents[2])
  dry=store.checkpoints_prune(p,keep_last=2); self.assertEqual(dry['bytes'],self.freed([2,3,4]))  # revision 1's file is still wanted by the other project
  real=store.checkpoints_prune(p,keep_last=2,dry_run=False); self.assertEqual(real['bytes'],dry['bytes'])
  self.assertTrue(present(keep_hash)); self.assertTrue(present(h1)); self.assertFalse(present(h2))
  self.assertEqual(store.read_file(other,'shared.txt')['text'].encode(),self.contents[1]); self.assertEqual(store.read_file(p,'keep.txt')['text'],t+'keep')
  self.assertEqual(store.read_file(p,'f.txt',revision=5)['text'].encode(),self.contents[5]); self.assertEqual(store.read_file(p,'f.txt')['text'].encode(),self.contents[6])
 def test_new_checkpoints_work_after_pruning(self):
  p,t=self.build(); store.checkpoints_prune(p,keep_last=2,dry_run=False)
  self.assertEqual(save(p,{'f.txt':'after'})['revision'],7); self.assertEqual(store.read_file(p,'f.txt')['text'],'after'); self.assertEqual(store.read_file(p,'keep.txt')['text'],t+'keep')
  d=store.checkpoints_prune(p,keep_last=2,dry_run=False); self.assertEqual((d['revisions'],d['first']),(1,5)); got=store.get_project(p)
  self.assertEqual((got['history_total'],got['pruned_total']),(2,5)); self.assertEqual([h['revision'] for h in got['history']],[7,6,5,4,3,2,1])
 def test_unknown_project(self):
  with self.assertRaisesRegex(ValueError,'Project not found'): store.checkpoints_prune('nope')
class ProjectLifecycleTests(unittest.TestCase):
 def test_archive_hides_nothing_and_can_be_undone(self):
  p=store.create_project('Archive '+tag())['id']; self.assertFalse(store.get_project(p)['archived'])
  self.assertEqual(store.project_archive(p),{'archived':True}); self.assertTrue(store.get_project(p)['archived']); self.assertEqual(store.project_archive(p),{'archived':True})  # idempotent
  self.assertEqual(save(p,{'a.txt':'x'})['revision'],1)  # an archived project still syncs
  self.assertEqual(store.project_archive(p,False),{'archived':False}); self.assertFalse(store.get_project(p)['archived']); self.assertFalse([r for r in store.list_projects() if r['id']==p][0]['archived'])
  with self.assertRaisesRegex(ValueError,'Project not found'): store.project_archive('nope')
 def test_delete_removes_everything_of_the_project_and_only_unshared_files(self):
  t=tag(); p=store.create_project('Delete '+t)['id']; other=store.create_project('Survivor '+t)['id']; dev=store.tokens_create('del-'+tag())['id']
  own,shared=('own-'+t).encode(),('shared-'+t).encode(); save(p,{'own.txt':own,'shared.txt':shared}); save(p,{'own.txt':'second'}); save(other,{'copy.txt':shared})
  keep_old=('pruned-away-'+t).encode(); q=store.create_project('Pruned '+t)['id']; save(q,{'o.txt':keep_old}); save(q,{'o.txt':'n'}); store.checkpoints_prune(q,keep_last=1,dry_run=False)
  store.home_set(p,dev); store.task_create(p,dev,'run','x'); store.project_archive(p); store.checkpoints_prune(p,keep_last=1,dry_run=False)
  h=store.handoff_create(dev,p,note='n'); self.assertEqual(len(store.handoffs_list(p)),1)
  with self.assertRaisesRegex(ValueError,'confirm'): store.project_delete(p)
  with self.assertRaisesRegex(ValueError,'confirm'): store.project_delete(p,'wrong')
  self.assertEqual(store.get_project(p)['revision'],2)  # a refused delete changes nothing
  r=store.project_delete(p,p); self.assertTrue(r['deleted']); self.assertEqual(r['bytes'],len(b'second'))  # only what nothing else uses ('own' was already freed by the prune, 'shared' is still used elsewhere)
  with self.assertRaisesRegex(ValueError,'Project not found'): store.get_project(p)
  self.assertEqual((store.homes_list(p),store.tasks_list(p),store.handoffs_list(p)),([],[],[]))
  with store.connect() as c:
   for table,col in (('checkpoints','project'),('pruned','project'),('project_flags','project'),('homes','project'),('tasks','project'),('handoffs','project'),('projects','id')): self.assertEqual(c.execute(f'SELECT count(*) FROM {table} WHERE {col}=?',(p,)).fetchone()[0],0,table)
  self.assertFalse(present(sha(own))); self.assertTrue(present(sha(shared))); self.assertEqual(store.read_file(other,'copy.txt')['text'].encode(),shared)
  self.assertEqual(store.get_project(q)['pruned_total'],1)  # other projects' pruned digests are untouched
  with self.assertRaisesRegex(ValueError,'Project not found'): store.project_delete(p,p)
  self.assertNotIn(p,[x['id'] for x in store.list_projects()])
 def test_stats_for_a_project(self):
  t=tag(); p=store.create_project('Stats '+t)['id']; empty=dict(project=p,revision=0,revisions=0,pruned=0,files=0,bytes_current=0,bytes_history=0,oldest=None); self.assertEqual(store.project_stats(p),empty)
  a1,a2,b=('a1'+t).encode(),('a2-longer'+t).encode(),('b'+t).encode(); save(p,{'a.txt':a1,'b.txt':b}); save(p,{'a.txt':a2})
  age(p,[1],3); s=store.project_stats(p)
  self.assertEqual((s['revision'],s['revisions'],s['pruned'],s['files']),(2,2,0,2)); self.assertEqual(s['bytes_current'],len(a2)+len(b)); self.assertEqual(s['bytes_history'],len(a1)+len(a2)+len(b))
  with store.connect() as c: self.assertEqual(s['oldest'],c.execute('SELECT created FROM checkpoints WHERE project=? AND revision=1',(p,)).fetchone()[0])
  store.checkpoints_prune(p,keep_last=1,dry_run=False); s=store.project_stats(p); self.assertEqual((s['revisions'],s['pruned'],s['bytes_current'],s['bytes_history']),(1,1,len(a2)+len(b),len(a2)+len(b)))
  with self.assertRaisesRegex(ValueError,'Project not found'): store.project_stats('nope')
 def test_what_waits_comes_first_when_asked(self):
  """1.307.0: Status counts the waiting tasks, so its list has them, however many newer ones are over."""
  p=store.create_project('Waits '+tag())['id']; now=time.time()
  with store.connect() as c:
   for i in range(6): c.execute('INSERT INTO tasks(id,project,target,kind,name,status,created,created_by) VALUES(?,?,?,?,?,?,?,?)',(f'w{i}{p}',p,'t1','run','n','pending' if i==0 else 'running' if i==1 else 'done',now+i,'x'))
  got=lambda **k: [t['status'] for t in store.tasks_list(p,limit=3,**k)]
  self.assertEqual(got(),['done']*3); self.assertEqual(got(open_first=True),['running','pending','done'])
 def test_hub_status_counts(self):
  before=store.hub_status(); p=store.create_project('Status '+tag())['id']; dev=store.tokens_create('st-'+tag())['id']; save(p,{'a':'1'}); save(p,{'a':'2'}); store.project_archive(p); store.checkpoints_prune(p,keep_last=1,dry_run=False); store.handoff_create(dev,p)
  after=store.hub_status()
  for k,n in (('projects',1),('archived',1),('checkpoints',1),('pruned',1),('devices',1),('handoffs_pending',1)): self.assertEqual(after[k]-before[k],n,k)
  for k in ('db_bytes','free_bytes','uptime','blobs','devices_seen_24h','tasks_pending','tasks_failed_7d','skills','warnings'): self.assertIn(k,after)
  self.assertIsInstance(after['warnings'],list); self.assertGreater(after['db_bytes'],0)
  old=store.LOW_DISK; store.LOW_DISK=1<<62
  try: self.assertTrue(any('Low disk' in w for w in store.hub_status()['warnings']))
  finally: store.LOW_DISK=old
class SearchContextTests(unittest.TestCase):
 def test_all_words_must_match_case_insensitively_including_non_ascii(self):
  t=tag(); p=store.create_project('Search '+t)['id']; q=store.create_project('Search2 '+t)['id']
  save(p,{'a':'1'},f'Alpha {t} Beta'); save(p,{'a':'2'},f'Alpha only {t}'); save(p,{'a':'3'},'Visited the Café Münster',prompt=f'long prompt about {t} espresso'); save(q,{'a':'1'},f'ALPHA beta {t} elsewhere')
  hit=lambda *a,**k:[(h['project'],h['revision']) for h in store.search_context(*a,**k)]
  self.assertEqual(sorted(hit(f'alpha beta {t}')),sorted([(p,1),(q,1)])); self.assertEqual(sorted(hit(f'BETA   ALPHA {t.upper()}')),sorted([(p,1),(q,1)]))
  self.assertEqual(hit(f'alpha {t}',project_id=p),[(p,2),(p,1)]); self.assertEqual(hit(f'alpha gamma {t}'),[])
  self.assertEqual(hit('café münster'),[(p,3)]); self.assertEqual(hit('CAFÉ'),[(p,3)]); self.assertEqual(hit('cafe',project_id=p),[])  # accents are significant (in this project: hex in other tests' saves can hold 'cafe')
  self.assertEqual(hit(f'espresso {t}'),[(p,3)])  # the prompt is searched too
  self.assertEqual((hit(''),hit('   '),hit(None)),([],[],[]))
 def test_project_filter_and_limit(self):
  t=tag(); p=store.create_project('Limit '+t)['id']; q=store.create_project('Limit2 '+t)['id']
  for i in range(5): save(p,{'a':str(i)},f'common {t} {i}')
  save(q,{'a':'1'},f'common {t} other')
  self.assertEqual(len(store.search_context(f'common {t}')),6); self.assertEqual(len(store.search_context(f'common {t}',project_id=p)),5); self.assertEqual({h['project'] for h in store.search_context(f'common {t}',project_id=q)},{q})
  two=store.search_context(f'common {t}',project_id=p,limit=2); self.assertEqual([h['revision'] for h in two],[5,4])  # newest first
  self.assertEqual(len(store.search_context(f'common {t}',limit=0)),1); self.assertEqual(store.search_context(f'common {t}',project_id='nope'),[])
 def test_a_json_key_name_does_not_match_everything(self):
  t=tag(); p=store.create_project('Keys '+t)['id']; save(p,{'a':'1'},f'plain words {t}',prompt='some text',next_steps='more text',model='mm',device='dd',event_id='ee')
  for key in ('summary','prompt','next_steps','model','device','event_id','auth','restored_from'): self.assertEqual(store.search_context(key,project_id=p),[],key)
  self.assertEqual(len(store.search_context('some text',project_id=p)),1)
 def test_hits_carry_a_snippet_and_brief_metadata(self):
  t=tag(); p=store.create_project('Snippet '+t)['id']; marker=f'needle{t}'; save(p,{'a':'1'},'short summary',prompt='x '*300+marker+' tail '+'y '*300,next_steps='SECRET-NEXT',model='mod',device='dev',event_id='evt',auth='web')
  h=store.search_context(marker,project_id=p)[0]; self.assertEqual((h['project'],h['revision']),(p,1)); self.assertIn('created',h)
  self.assertIn(marker,h['snippet']); self.assertTrue(h['snippet'].startswith('…')); self.assertLessEqual(len(h['snippet']),242)
  self.assertEqual(h['metadata'],dict(summary='short summary',model='mod',device='dev',event_id='evt',auth='web')); self.assertNotIn('prompt',h['metadata']); self.assertNotIn('SECRET-NEXT',json.dumps(h['metadata']))
  self.assertEqual(store.search_context('short summary',project_id=p)[0]['snippet'][:13],'short summary')
