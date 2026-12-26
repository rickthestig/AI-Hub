"""Copy a project (hub 1.255.0; hubstore/project_copy.py, docs/copy-a-project.md): every table that names a project is copied or left with a reason, no limit
gets lost on the way, what was given stays behind, two presses make one, nothing is stored twice, and Undo takes only an untouched copy away."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, json, os, shutil, subprocess, tempfile, threading, time, unittest
from collections import Counter
from pathlib import Path
from unittest import mock
import store
from hubstore import demo, environments, live_checks, project_copy as pc, projects, route_rules
from hub_tests.admins_cases import AdminBase
from hub_tests.cloud_agents_cases import _serve
from hubweb import operations
__all__=['CopyTablesTests','CopyProjectTests','CopyLimitsTests','CopyRuleTests','CopyUndoTests','CopyRightsTests','CopyPageTests']
ROOT=Path(__file__).resolve().parents[1]
def sql(q,*a):
 with store.connect() as c: return [tuple(r) for r in c.execute(q,a).fetchall()]
def put(q,*a):
 with store.connect() as c: c.execute(q,a)
def rows(t,col,v):
 with store.connect() as c: return [dict(r) for r in c.execute(f'SELECT * FROM {t} WHERE {col}=?',(v,)).fetchall()]

class CopyTablesTests(unittest.TestCase):
 """A table made by a later feature fails here until project_copy.py says what a copy does with it: PC_COPIED, or PC_LEFT with the reason."""
 LAZY=('related_projects',)   # made at its first use
 def test_every_table_that_names_a_project_is_copied_or_left_with_a_reason(self):
  p=store.create_project('Walk '+tag())['id']; self.addCleanup(store.project_delete,p,p); store.related_projects(p); have={}
  with store.connect() as c:
   for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(): have[t]=[r[1] for r in c.execute(f'PRAGMA table_info({t})')]
  left=[t for ts in pc.PC_LEFT.values() for t in ts]; said=[*pc.PC_COPIED,*pc.PC_MEMORIES,*pc.PC_MADE,*left]
  self.assertEqual([t for t,n in Counter(said).items() if n>1],[],'said twice')
  names=lambda cols: any('project' in x or x=='scope' for x in cols)   # a table that names a project in another column, such as a target, is listed in project_copy.py by hand
  self.assertEqual(sorted(t for t,cols in have.items() if names(cols) and t not in said),[],'New tables with a column for a project: say in hubstore/project_copy.py whether a copy gets them (PC_COPIED) or why not (PC_LEFT)')
  from hubstore.revisions import PROJECT_TABLES, _PROJECT_MAYBE
  self.assertEqual(sorted({*PROJECT_TABLES,*_PROJECT_MAYBE}-set(said)),[],'what goes with a deleted project has to be here too')
  self.assertEqual(sorted(t for t in said if t not in have),[],'said, and not there: a name that changed?'); self.assertTrue(all(len(why)>10 for why in pc.PC_LEFT))
  for t,(col,_) in {**pc.PC_COPIED,**pc.PC_MEMORIES}.items(): self.assertIn(col,have[t],t)

class _Base(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=self.make('Thesis '+self.t,'About birds'); self.save({'a.md':'one','src/b.py':'x=1'},next_steps='Write chapter two')
 def make(self,name,text=''):
  p=store.create_project(name,text)['id']; self.addCleanup(self.gone,p); return p
 def gone(self,p):
  with store.connect() as c:
   for t,(col,_) in pc.PC_COPIED.items(): c.execute(f'DELETE FROM {t} WHERE {col}=?',(pc._pc_key(t,p),))
   c.execute("DELETE FROM legal_holds WHERE target=?",(p,)); c.execute('DELETE FROM board_tasks WHERE project=?',(p,))
  route_rules._cache.clear()
  if sql('SELECT 1 FROM projects WHERE id=?',p): store.project_delete(p,confirm=p)
 def save(self,files,p=None,**k):
  p=p or self.p; return store.checkpoint(p,store.get_project(p,history=False)['revision'],k.pop('summary','save'),files={n:base64.b64encode(v if isinstance(v,bytes) else v.encode()).decode() for n,v in files.items()},**k)['revision']
 def copy(self,p=None,**k): got=store.project_copy(p or self.p,**k); self.addCleanup(self.gone,got['id']); return got

class CopyProjectTests(_Base):
 def test_a_copy_and_what_it_starts_with(self):
  store.memory_save(self.p,'birds','They fly'); self.save({'a.md':'two'}); put("INSERT INTO board_tasks(id,project,title,status,created,updated) VALUES(?,?,'T','todo',1,1)",'bt_'+self.t,self.p)
  plan=store.project_copy_plan(self.p); self.assertEqual((plan['name'],plan['revision'],plan['latest'],plan['memories']),(f'Thesis {self.t} (copy)',2,2,1)); self.assertIn('2 files of revision 2',plan['along']); self.assertIn('its description',plan['along']); self.assertIn('board',plan['starts']); self.assertEqual([r['revision'] for r in plan['revisions']],[2,1])
  got=self.copy(name=plan['name']); new=store.get_project(got['id']); old=store.get_project(self.p); self.assertEqual((new['name'],new['description'],new['revision'],new['manifest'],new['history_total']),(plan['name'],'About birds',1,old['manifest'],1)); self.assertEqual(new['environment'],old['environment'])
  self.assertEqual(new['checkpoint']['summary'],f'Copied from Thesis {self.t}, revision 2'); self.assertEqual([m['body'] for m in store.memory_search(got['id'],'fly') if not m['hub_wide']],['They fly'])
  self.assertEqual(sql('SELECT count(*) FROM board_tasks WHERE project=?',got['id']),[(0,)]); self.assertEqual(store.project_copy_of(got['id'])|{},dict(source=self.p,source_name='Thesis '+self.t,source_revision=2,copied=got['copied'],copied_by='You (portal)',copy=True)); self.assertFalse(store.project_copy_of(self.p)['copy'])
  self.save({'a.md':'mine'},got['id']); self.assertEqual(store.read_file(self.p,'a.md',include_base64=False)['text'],'two'); self.assertEqual(store.project_copy_plan(self.p)['name'],f'Thesis {self.t} (copy 2)'); self.assertTrue(store.search_files('mine',got['id']))
 def test_an_earlier_revision_without_memories_and_what_comes_next_there(self):
  store.memory_save(self.p,'birds','They fly'); self.save({'a.md':'two'},next_steps='Later'); got=self.copy(revision=1,memories=False,name='  Old  '); new=store.get_project(got['id']); self.assertEqual((new['name'],new['checkpoint']['next_steps'],got['source_revision']),('Old','Write chapter two',1))
  self.assertEqual(store.read_file(got['id'],'a.md',include_base64=False)['text'],'one'); self.assertEqual(sql('SELECT count(*) FROM memories WHERE project=?',got['id']),[(0,)])
 def test_no_file_is_stored_a_second_time(self):
  import hashlib
  big=os.urandom(3000); h=hashlib.sha256(big).hexdigest(); put('INSERT INTO big_blobs(hash,size,parts,created,complete) VALUES(?,?,1,1,1)',h,len(big)); put('INSERT INTO big_parts(hash,seq,data) VALUES(?,0,?)',h,big); self.addCleanup(put,'DELETE FROM big_parts WHERE hash=?',h); self.addCleanup(put,'DELETE FROM big_blobs WHERE hash=?',h)
  m=store.get_project(self.p)['manifest']; put('UPDATE checkpoints SET manifest=? WHERE project=? AND revision=1',json.dumps(dict(m,**{'big.bin':h})),self.p); count=lambda: sql('SELECT (SELECT count(*) FROM blobs),(SELECT count(*) FROM big_blobs),(SELECT count(*) FROM big_parts)')
  before=count(); got=self.copy(); self.assertEqual(count(),before); self.assertEqual(store.file_sizes(got['id'])['sizes']['big.bin'],3000); store.project_delete(got['id'],confirm=got['id']); self.assertEqual(count(),before,'and the first project keeps its files')
 def test_two_presses_make_one(self):
  rid='copy-'+self.t+'0123456789'; gate=threading.Barrier(4); out=[]
  def press(): gate.wait(); out.append(store.project_copy(self.p,'Twice '+self.t,request_id=rid))
  ts=[threading.Thread(target=press) for _ in range(4)]; [t.start() for t in ts]; [t.join(60) for t in ts]; self.assertEqual((len(out),len({x['id'] for x in out}),sorted(x['replayed'] for x in out)),(4,1,[False,True,True,True])); self.addCleanup(self.gone,out[0]['id'])
  self.assertRaisesRegex(ValueError,'already used',store.project_copy,self.p,'Other',request_id=rid); self.assertRaises(ValueError,store.project_copy,self.p,request_id='short'); self.assertEqual(sql('SELECT count(*) FROM project_copies WHERE source=?',self.p),[(1,)])
 def test_what_is_refused_and_leaves_nothing(self):
  n=lambda: sql('SELECT (SELECT count(*) FROM projects),(SELECT count(*) FROM checkpoints),(SELECT count(*) FROM create_receipts)'); empty=self.make('Empty '+self.t); [self.save({'a.md':str(i)}) for i in range(3)]; store.checkpoints_prune(self.p,keep_last=2,dry_run=False); before=n()
  for a,why in (((empty,),'nothing to copy'),((self.p,'x',1),'was pruned'),((self.p,'x',99),'not found'),((self.p,'x',0),'by its number'),((self.p,'x',True),'by its number'),((self.p,'x'*121),'120'),((self.p,5),'120'),((self.p,'x',None,1),'true or false'),(('no-such',),'not found')):
   with self.subTest(a): self.assertRaisesRegex(ValueError,why,store.project_copy,*a)
  self.assertRaisesRegex(ValueError,'pruned',store.project_copy_plan,self.p,1)
  with mock.patch.object(pc,'undo_put',side_effect=ValueError('no room')): self.assertRaisesRegex(ValueError,'no room',store.project_copy,self.p,'x',request_id='copy-'+self.t+'abcdefghij')
  self.assertEqual(n(),before)
 def test_a_reserved_name_and_a_team_s_plan(self):
  kit=self.make(projects.RESERVED[0]) if not sql('SELECT 1 FROM projects WHERE lower(name)=?',projects.RESERVED[0].lower()) else None
  self.assertRaisesRegex(ValueError,'already exists',store.project_copy,self.p,projects.RESERVED[0].upper())
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'limits.json'; f.write_text(json.dumps(dict(limits=dict(max_projects=1))))
   with mock.patch.dict(os.environ,AI_HOSTED_LIMITS=str(f)): self.assertRaisesRegex(ValueError,'plan allows 1 project',store.project_copy,self.p)
  odd=self.copy(name='Bird '+chr(0xd83d)); self.assertEqual(odd['name'],'Bird '+chr(0xfffd),'half an emoji from a cut name')
 def test_an_archived_or_held_project_and_the_audit_line(self):
  store.project_archive(self.p); put("INSERT INTO legal_holds(id,scope,target,name,placed,placed_by) VALUES(?,'project',?,'Case',1,'x')",'lh_'+self.t,self.p); self.assertIn('A legal hold covers this project. It does not cover the copy.',store.project_copy_plan(self.p)['notes'])
  got=self.copy(); self.assertFalse(store.get_project(got['id'])['archived']); self.assertEqual(rows('legal_holds','target',got['id']),[]); [a]=[a for a in store.audit_list() if a['operation']=='project_copy' and self.p in a['target']]; self.assertIn(got['id'],a['target']); self.assertIn('legal hold',a['target'])
 def test_the_hub_keeps_the_start_page_of_a_copy(self):
  store.start_page_write(self.p); got=self.copy(); self.assertEqual(store.start_page(got['id'])['state'],'kept'); self.assertEqual(store.get_project(got['id'])['checkpoint']['next_steps'],'Write chapter two',"not the hub's own save"); r=store.start_page_write(got['id']); self.assertEqual(r['revision'],2)
  self.assertIn('Copied from Thesis',store.read_file(got['id'],'AI_CONTEXT.md',include_base64=False)['text']); store.undo_restore(got['undo']); self.assertEqual(sql('SELECT 1 FROM projects WHERE id=?',got['id']),[],"the hub's own save is no work on it")
 def test_undo_takes_an_untouched_copy_away_and_no_other(self):
  got=self.copy(); store.undo_restore(got['undo']); self.assertEqual(sql('SELECT 1 FROM projects WHERE id=?',got['id']),[]); self.assertEqual([t for t,(col,_) in pc.PC_COPIED.items() if rows(t,col,pc._pc_key(t,got['id']))],[]); self.assertEqual(len(store.get_project(self.p)['manifest']),2); self.assertRaises(ValueError,store.undo_restore,got['undo'])
  two=self.copy(); self.save({'a.md':'work'},two['id']); self.assertRaisesRegex(ValueError,'worked on it',store.undo_restore,two['undo']); three=self.copy(); put("INSERT INTO board_tasks(id,project,title,status,created,updated) VALUES(?,?,'T','todo',1,1)",'bt_u'+self.t,three['id']); self.assertRaisesRegex(ValueError,'worked on it',store.undo_restore,three['undo'])
 def test_the_first_project_can_go_and_the_copy_stays(self):
  got=self.copy(); self.assertEqual([r['source'] for r in json.loads(store.project_export(got['id'])['content'])['copied_from']],[self.p]); store.project_delete(self.p,confirm=self.p); self.assertEqual(store.read_file(got['id'],'a.md',include_base64=False)['text'],'one')
  of=store.project_copy_of(got['id']); self.assertEqual((of['copy'],of['source'],of['source_name'],of['source_revision']),(True,'','',1)); store.project_delete(got['id'],confirm=got['id']); self.assertEqual(rows('project_copies','project',got['id']),[])

class CopyLimitsTests(_Base):
 """What makes a project stricter goes along, what was given to it does not."""
 def test_every_limit_goes_along(self):
  k='k_'+self.t; store.setup_route_rules_set(self.p,data='no_cloud',caps=dict(spend_month=20)); store.control_set(self.p,dict(actions=dict(deploy=False))); store.control_pause(self.p,'Exam week'); store.removal_guard_set(self.p,True); store.removal_allow(self.p,30)
  put('INSERT INTO change_review(project,settings,since,by) VALUES(?,?,1,?)',self.p,json.dumps(dict(owner='all')),'x'); put('INSERT INTO live_checks(project,settings,since) VALUES(?,?,1)',self.p,json.dumps(dict(checks=[dict(id='p-1',name='Size',kind='size_limit',max_files=9,on=True,on_fail='refuse')])))
  store.project_protect(self.p,True); put('INSERT INTO grants(project,device) VALUES(?,?)',self.p,k); store.secret_check_project_set(self.p,'refuse'); store.deploy_rule_set(self.p,'approve'); environments.project_egress_set(self.p,True,['npm'],['example.org']); store.project_state_configure(self.p,state_limit=4000)
  store.usage_budget_set('project',self.p,5); store.look_limit_set(4,self.p); store.project_look_set(self.p,group='Study',colour='blue',mark='TH'); store.storage_quota_set('project',self.p,10<<20,'block'); store.decision_add(self.p,'Use metric units',[dict(kind='revision',ref='1'),dict(kind='note',ref='seen')])
  plan=store.project_copy_plan(self.p); got=self.copy(); q=got['id']
  for w in ('no cloud services','its caps','what may happen by itself','changes wait for review','removals need your yes','which computers may change it','its secret checks','its deploy rule','1 check before going live','1 decision for agents','the list of sites it may reach'): self.assertIn(w,plan['along'])
  self.assertTrue(any('paused' in n for n in plan['notes'])); self.assertTrue(any('the same amounts' in n for n in plan['notes'])); same=lambda t,col='project',drop=(): ([{x:v for x,v in r.items() if x not in (col,*drop)} for r in rows(t,col,pc._pc_key(t,self.p))],[{x:v for x,v in r.items() if x not in (col,*drop)} for r in rows(t,col,pc._pc_key(t,q))])
  for t,(col,_) in pc.PC_COPIED.items():
   old,new=same(t,col,('id','created','updated','revision','since','allow_until','evidence')); self.assertEqual(new,old,t)
   if t not in ('dev_checks','start_page_marks'): self.assertTrue(old,'nothing to copy in '+t+': the test says nothing about it')
  route_rules._cache.clear()
  with store.connect() as c: hub,own=route_rules._rules(c,q)
  self.assertEqual(route_rules.effective(hub,own)[0]['data'],'no_cloud'); self.assertEqual((store.control_get(q)['state'],store.control_get(q)['reason']),('paused','Exam week')); self.assertIsNone(rows('removal_guard','project',q)[0]['allow_until'],'a time that removals were allowed for stays behind'); self.assertIn(q,store.access_list()['protected'])
  [d]=rows('dm_decisions','project',q); self.assertEqual(json.loads(d['evidence']),[dict(kind='note',ref='seen')]); self.assertNotEqual(d['id'],rows('dm_decisions','project',self.p)[0]['id'])
  with store.connect() as c: self.assertIn(('project','Size'),[(where,x['name']) for where,x in live_checks._effective(c,q)])
 def test_what_was_given_stays_behind(self):
  for t,v in (('project_limits','INSERT INTO project_limits(project,no_file_limit) VALUES(?,1)'),('conv_carry_rules','INSERT INTO conv_carry_rules(project,allowed,at) VALUES(?,1,1)'),('cloud_projects','INSERT INTO cloud_projects(project,allowed,updated) VALUES(?,1,1)'),('preview_open_projects','INSERT INTO preview_open_projects(project,at) VALUES(?,1)'),
    ('project_tools',"INSERT INTO project_tools(project,kind,name,approved) VALUES(?,'command','make',1)"),('approval_grants',"INSERT INTO approval_grants(kind,project,key,until,since) VALUES('deploys',?,'k',9e9,1)"),('grants',"INSERT INTO grants(project,device) VALUES(?,'k')"),('secret_names',"INSERT INTO secret_names(scope,name,updated) VALUES(?,'KEY',1)"),
    ('event_rules',"INSERT INTO event_rules(id,project,trigger,action,cooldown,max_day,created,updated,since,looked) VALUES('er_x',?,'save','task',1,1,1,1,1,1)")):
   col='scope' if t=='secret_names' else 'project'; put(v,self.p); self.addCleanup(put,f'DELETE FROM {t} WHERE {col}=?',self.p); self.assertEqual(len(rows(t,col,self.p)),1)
  put("INSERT INTO board_skip(scope,id,choice) VALUES('project',?,'skip')",self.p); self.addCleanup(put,'DELETE FROM board_skip WHERE id=?',self.p); store.secret_check_project_set(self.p,'off'); store.deploy_rule_set(self.p,'auto')
  got=self.copy(); q=got['id']; self.assertEqual([t for t in ('project_limits','conv_carry_rules','cloud_projects','preview_open_projects','project_tools','approval_grants','grants','event_rules','secret_check_projects','deploy_rules') if rows(t,'project',q)],[]); self.assertEqual(rows('board_skip','id',q)+rows('secret_names','scope',q),[]); self.assertTrue(any('file size limit' in n for n in store.project_copy_plan(self.p)['notes']))
 def test_a_limit_that_cannot_go_along_makes_no_copy(self):
  put("INSERT INTO usage_budgets(id,scope,target,metric,amount,warn_at,created,updated) VALUES(?,'project',?,'cost',5,80,1,1)",'ub_'+self.t,self.p); n=sql('SELECT count(*) FROM projects')
  with mock.patch.object(pc,'UB_MAX',1): self.assertRaisesRegex(ValueError,'budget of its own',store.project_copy,self.p)
  self.assertEqual(sql('SELECT count(*) FROM projects'),n)

class CopyRuleTests(_Base):
 """What the hub decides for new projects, and rules as strict as the hub's own."""
 def policy(self,**k): self.addCleanup(store.access_settings_set,{x:store.access_settings()[x] for x in k}); store.access_settings_set(k)
 def test_a_hub_that_protects_new_projects_protects_a_copy(self):
  key=store.tokens_create('Box '+self.t)['id']; self.addCleanup(store.tokens_revoke,key); put('INSERT INTO grants(project,device) VALUES(?,?)',self.p,key); self.assertNotIn('which computers may change it',store.project_copy_plan(self.p)['along']); open_=self.copy(); self.assertNotIn(open_['id'],store.access_list()['protected'])
  self.policy(protect_new_projects=True); plan=store.project_copy_plan(self.p); self.assertIn('which computers may change it',plan['along']); self.assertTrue(any('protects new projects' in n for n in plan['notes']))
  q=self.copy()['id']; self.assertIn(q,store.access_list()['protected']); self.assertNotIn(self.p,store.access_list()['protected']); self.assertEqual(rows('grants','project',q),[],'a grant of a project that is open to all is not one of these')
  with self.assertRaises(store.Forbidden): store.authorize(key,'checkpoint',dict(project_id=q))
  got=self.copy(q); self.assertIn(got['id'],store.access_list()['protected']); self.assertFalse(any('protects new projects' in n for n in store.project_copy_plan(q)['notes'])); store.undo_restore(got['undo']); self.assertEqual(rows('protected','project',got['id']),[])
 def test_a_rule_as_strict_as_the_hub_s_holds_when_the_hub_s_is_loosened(self):
  self.policy(deploys='approve'); store.deploy_rule_set(self.p,'approve'); was=store.secret_check_settings()['settings']['saves']; self.addCleanup(store.secret_check_settings_set,dict(saves=was)); store.secret_check_settings_set(dict(saves='refuse')); store.secret_check_project_set(self.p,'refuse')
  self.assertLessEqual({'its deploy rule','its secret checks'},set(store.project_copy_plan(self.p)['along'])); q=self.copy()['id']; store.access_settings_set(dict(deploys='auto')); store.secret_check_settings_set(dict(saves='warn'))
  self.assertEqual([[r['mode'] for r in rows(t,'project',q)] for t in ('deploy_rules','secret_check_projects')],[['approve'],['refuse']])
 def test_a_looser_rule_and_the_loosest_are_no_limit(self):
  self.policy(deploys='approve'); store.deploy_rule_set(self.p,'granted'); self.assertEqual(rows('deploy_rules','project',self.copy()['id']),[]); store.access_settings_set(dict(deploys='auto')); store.deploy_rule_set(self.p,'auto'); self.assertEqual(rows('deploy_rules','project',self.copy()['id']),[]); self.assertNotIn('its deploy rule',store.project_copy_plan(self.p)['along'])

class CopyUndoTests(_Base):
 """Undo takes only a copy that is as it was made."""
 def kept(self,why,work):
  with self.subTest(why):
   got=self.copy(); work(got['id'])
   with self.assertRaisesRegex(ValueError,'worked on it'): store.undo_restore(got['undo'])
   self.assertTrue(sql('SELECT 1 FROM projects WHERE id=?',got['id']))
 def test_nothing_that_somebody_did_there_is_thrown_away(self):
  store.memory_save(self.p,'birds','They fly'); store.decision_add(self.p,'Use metric units',[dict(kind='note',ref='seen')]); schedule="INSERT INTO mt_schedules(id,project,name,check_name,hosts,schedule,timeout,created,updated) VALUES(?,?,'N','c','[]','daily 02:00',60,1,1)"; self.addCleanup(put,'DELETE FROM mt_schedules WHERE id=?','mt'+self.t)
  self.kept('a new memory',lambda q: store.memory_save(q,'learned','A day of findings')); self.kept('a changed one',lambda q: store.memory_save(q,'birds','Most of them fly')); self.kept('one taken out',lambda q: store.memory_delete(q,'birds'))
  self.kept('a decision',lambda q: store.decision_add(q,'Use X',[dict(kind='note',ref='a')])); self.kept('a scheduled test',lambda q: put(schedule,'mt'+self.t,q)); self.kept('another name',lambda q: store.project_rename(q,name='Real '+self.t,description='About birds')); self.kept('another description',lambda q: store.project_rename(q,name=store.get_project(q)['name'],description='mine'))
  self.kept('a limit',lambda q: store.usage_budget_set('project',q,5)); self.kept('a lock',lambda q: store.lock_files(q,[dict(path='a.md')],session='s1')); self.kept('a named revision',lambda q: put("INSERT INTO revision_names(project,revision,name,by_whom,at) VALUES(?,1,'n','x',1)",q)); self.kept('a secret it needs',lambda q: put("INSERT INTO secret_names(scope,name,updated) VALUES(?,'KEY',1)",q))
  self.kept('a change to look at',lambda q: put("INSERT INTO change_proposals(id,project,title,body,base_rev,edits,key,session,who,state,files,removes,created,updated) VALUES(?,?,'t','',1,'[]','','','','open',0,0,1,1)",'cp_'+self.t,q)); self.addCleanup(put,'DELETE FROM change_proposals WHERE id=?','cp_'+self.t); put('DELETE FROM secret_names WHERE name=?','KEY')
 def test_what_the_hub_does_by_itself_is_no_work(self):
  store.memory_save(self.p,'birds','They fly'); got=self.copy(); q=got['id']; put("INSERT INTO dep_projects(project,settings,updated) VALUES(?,'{}',1)",q); put("INSERT INTO meaning_vectors(kind,scope,key,part,digest,model,at,vec) VALUES('memory',?,'birds',0,'d','m',1,?)",q,b'x'); self.addCleanup(put,'DELETE FROM meaning_vectors WHERE scope=?',q); self.addCleanup(put,'DELETE FROM dep_projects WHERE project=?',q)
  store.memory_search(q,'fly'); store.brief_me(q,'birds'); store.start_page_write(q); store.project_ready(q); store.undo_restore(got['undo']); self.assertEqual(sql('SELECT 1 FROM projects WHERE id=?',q),[])
 def test_every_table_where_work_shows_has_the_column_that_is_asked(self):
  with store.connect() as c: have={t:[r[1] for r in c.execute(f'PRAGMA table_info({t})')] for t in pc._PC_WORK}
  self.assertEqual([t for t,cols in have.items() if cols and pc._PC_NAMED.get(t,'project') not in cols and t not in ('od_devices','routines','later_sends','webhooks','talks','in_incidents','related_projects')],[],'say in _PC_NAMED how it names the project'); self.assertEqual(sorted({*pc._PC_LOOKED}-{t for ts in pc.PC_LEFT.values() for t in ts}),[])

class CopyRightsTests(AdminBase):
 def test_a_project_that_an_auditor_may_not_see_is_not_named_to_them(self):
  store.checkpoint(self.q,store.get_project(self.q)['revision'],'s',files={'a.py':base64.b64encode(b'x').decode()}); secret=store.get_project(self.q)['name']; got=self.admin('project_copy',project_id=self.q,name='Quiet copy '+self.t); self.addCleanup(store.project_delete,got['id'],confirm=got['id'])
  for r in ('auditor','security'):
   tok,u=self.make_admin(r[:3]+'-'+self.t,r); x=self.me(tok,'project_copy_of',project_id=got['id']); self.assertEqual((x.status_code,x.json()['error']),(400,'Project not found')); store.project_member_set(got['id'],u,'viewer')
   x=self.me(tok,'project_copy_of',project_id=got['id']); v=x.json(); self.assertEqual((x.status_code,v['copy'],v['source'],v['source_name'],v['hidden']),(200,True,'','',True)); self.assertNotIn(self.q,x.text); self.assertNotIn(secret,x.text)
   store.project_member_set(self.q,u,'viewer'); v=self.me(tok,'project_copy_of',project_id=got['id']).json(); self.assertEqual((v['source'],v['source_name']),(self.q,secret))
  self.assertEqual(self.admin('project_copy_of',project_id=got['id'])['source'],self.q)
 def test_owners_only_and_a_copy_without_members(self):
  store.checkpoint(self.p,store.get_project(self.p)['revision'],'s',files={'a.py':base64.b64encode(b'x').decode()}); store.memory_save(self.p,'m','words'); who={r:self.make_admin(r[:3]+'-'+self.t,r) for r in ('auditor','security','people','owner')}; toks={r:x[0] for r,x in who.items()}; [store.project_member_set(self.p,x[1],'viewer') for x in who.values()]; plain=self.session('pla-'+self.t); m=self.person('pla-'+self.t); store.project_member_set(self.p,m,'maintainer'); code=lambda tok,op,**a: self.me(tok,op,**a).status_code
  for op in ('project_copy','project_copy_plan'):
   for r in ('auditor','security','people'): self.assertEqual(code(toks[r],op,project_id=self.p),403,(r,op))
   self.assertEqual(code(plain,op,project_id=self.p),400,'a maintainer has no such call in this version'); self.assertNotIn(op,operations.DEVICE); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,demo.VISITOR_OPS)
  self.assertEqual([code(toks[r],'project_copy_of',project_id=self.p) for r in ('auditor','security','owner','people')],[200,200,200,403]); self.assertIn('project_copy_of',demo.VISITOR_READS)
  plan=self.me(toks['owner'],'project_copy_plan',project_id=self.p).json(); self.assertIn('The copy has no members until you add some. Whoever you add can read its memories.',plan['notes']); r=self.me(toks['owner'],'project_copy',project_id=self.p,name='Team copy '+self.t); self.assertEqual(r.status_code,200,r.text); got=r.json(); self.addCleanup(lambda: sql('SELECT 1 FROM projects WHERE id=?',got['id']) and store.project_delete(got['id'],confirm=got['id']))
  self.assertIn('co-owner',got['copied_by']); self.assertEqual(rows('project_members','project',got['id']),[]); self.assertNotIn(got['id'],[p['id'] for p in self.me(plain,'list_projects').json()]); self.assertEqual(self.me(toks['owner'],'undo_restore',id=got['undo']).status_code,200); self.assertEqual(sql('SELECT 1 FROM projects WHERE id=?',got['id']),[])

class CopyPageTests(_Base):
 def test_the_script_is_on_the_page(self):
  self.assertIn('static/js/project-copy.js',(ROOT/'static/index.html').read_text('utf-8')); self.assertNotIn('innerHTML',(ROOT/'static/js/project-copy.js').read_text('utf-8')); self.assertTrue((ROOT/'docs/copy-a-project.md').is_file())
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_from_the_button_to_the_copy_and_back(self):
  store.memory_save(self.p,'birds','They fly'); self.save({'a.md':'two'},summary='<b>second</b>'); url=_serve(self); r=subprocess.run(['node',str(ROOT/'portal_tests'/'project_copy_test.js'),url,json.dumps(dict(project=self.p,name='Thesis '+self.t))],capture_output=True,text=True,timeout=180)
  for (x,) in sql('SELECT project FROM project_copies WHERE source=?',self.p): self.addCleanup(self.gone,x)
  self.assertEqual(r.returncode,0,r.stderr[-3500:]+r.stdout[-500:]); self.assertEqual([n for (n,) in sql('SELECT p.name FROM project_copies k JOIN projects p ON p.id=k.project WHERE k.source=?',self.p)],['Kept copy'])
