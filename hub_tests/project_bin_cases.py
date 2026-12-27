"""The bin for deleted projects (hub 1.328.0; hubstore/project_bin.py, docs/project-bin.md): whatever a delete takes comes back, in every table that names a
project; its files stay stored and nothing of it runs meanwhile; later it comes back quiet; holds, people, backups and "for good" keep their rules."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, json, re, shutil, subprocess, time, unittest
from collections import Counter
from pathlib import Path
import store
from hubstore import data_rules, project_bin as pb, project_copy as pc
from hubstore.db import connect
from hub_tests.admins_cases import AdminBase
from hub_tests.cloud_agents_cases import _serve
from hub_tests.teamwork_users_cases import single
from hubweb import maintenance, operations, portal_login
__all__=['BinTablesTests','BinTests','BinQuietTests','BinHoldTests','BinPeopleTests','BinPageTests']
ROOT=Path(__file__).resolve().parents[1]
def sql(q,*a):
 with connect() as c: return [tuple(r) for r in c.execute(q,a).fetchall()]
def put(q,*a):
 with connect() as c: c.execute(q,a)
def enc(s): return base64.b64encode(s.encode()).decode()

class _Base(unittest.TestCase):
 def setUp(self):
  single(); self.t=tag(); put('DELETE FROM project_bin'); put('DELETE FROM project_bin_rows'); put('DELETE FROM project_bin_history'); self.p=self.make('Garden '+self.t)
 def make(self,name,**files):
  p=store.create_project(name,'Beds and paths')['id']; self.addCleanup(self.gone,p)
  store.checkpoint(p,0,'First plan',files={'plan.md':enc('roses '+self.t),'src/a.py':enc('x=1 #'+self.t)}); store.checkpoint(p,1,'More beds',files={'plan.md':enc('roses and beans '+self.t)}); return p
 def gone(self,p):
  put('DELETE FROM legal_holds WHERE target=?',p)
  for t in ('board_tasks','mt_schedules','people_tasks'): put(f'DELETE FROM {t} WHERE project=?',p)
  if sql('SELECT 1 FROM projects WHERE id=?',p): store.project_delete(p,p)
  with connect() as c: pb._pb_drop(c,p)
 def bin(self,p=None): return store.project_delete(p or self.p,confirm=p or self.p,bin=True)
 def age(self,s,p=None): put('UPDATE project_bin SET deleted=deleted-?,until=until-? WHERE project=?',s,s,p or self.p)
 def listed(self): return {x['id']:x for x in store.project_bin_list()['projects']}

class BinTablesTests(_Base):
 """One made-up row in every table that names a project: what a delete takes from it is back afterwards. A table of a later feature is in here by itself."""
 def fill(self):
  """Rows whose columns hold what their type asks for; a table with a rule of its own that refuses them is left out and named."""
  left=[]
  with connect() as c:
   tables=[r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
   for t in tables:
    info=[(r[1],(r[2] or '').upper(),r[5]) for r in c.execute(f'PRAGMA table_info({t})')]; names={n for n,_,_ in info}
    if 'project' not in names or t in pb.PB_STAYS or t.startswith('search_files') or c.execute(f'SELECT 1 FROM {t} WHERE project=?',(self.p,)).fetchone(): continue
    fk={r[3]:(r[2],r[4]) for r in c.execute(f'PRAGMA foreign_key_list({t})')}; row={}
    for n,kind,key in info:
     if n=='project': row[n]=self.p
     elif n in fk and fk[n][0]=='tokens': row[n]=self.box
     elif n in fk and fk[n][0]=='board_tasks': row[n]=self.task
     elif kind=='INTEGER' and key and len([1 for x in info if x[2]])==1: continue
     else: row[n]={'INTEGER':1,'REAL':time.time()-60,'BLOB':b'\x00\xff'}.get(kind,'device' in n and self.box or f'{n}-{self.t}')
    if t in ('homes','grants'): row['device']=self.box
    if t=='tasks': row['status']='done'
    if t=='board_tasks': row['status']='todo'
    if t in ('project_members','sso_members'): row['user']='u-'+self.t
    if t=='group_projects': row['grp']='g-'+self.t
    try: c.execute(f"INSERT INTO {t}({','.join(row)}) VALUES({','.join('?'*len(row))})",tuple(row.values()))
    except Exception: left.append(t)
  return left
 def look(self):
  with connect() as c: return {t:Counter(tuple(r.values()) for r in rows) for t,rows in pb._pb_read(c,pb._pb_look(c,self.p)).items()}
 def test_every_table_that_names_a_project_is_whole_again(self):
  put("INSERT INTO users(id,name,role,disabled,created,note) VALUES(?,?,'member',0,1,'')",'u-'+self.t,'Una '+self.t); self.addCleanup(put,'DELETE FROM users WHERE id=?','u-'+self.t)
  put("INSERT INTO hub_groups(id,name,created,updated) VALUES(?,?,1,1)",'g-'+self.t,'Group '+self.t); self.addCleanup(put,'DELETE FROM hub_groups WHERE id=?','g-'+self.t)
  self.box=store.tokens_create('Box '+self.t)['id']; self.addCleanup(store.tokens_revoke,self.box); self.task=store.board_task_add('Dig','',project_id=self.p,kind='task')['id']; store.board_settings_set(running=False)
  store.memory_save(self.p,'soil','clay'); store.memory_save(self.p,'soil','clay and sand')
  with connect() as c:
   for t in ('board_paused','board_events','board_ask'):
    cols=[r[1] for r in c.execute(f'PRAGMA table_info({t})')]; row={'task':self.task,'at':1.0,'by':'web','text':'x','ask':1}; use=[k for k in cols if k in row]
    c.execute(f"INSERT OR REPLACE INTO {t}({','.join(use)}) VALUES({','.join('?'*len(use))})",[row[k] for k in use])
  left=self.fill(); self.assertLessEqual(len(left),8,left); before=self.look(); self.assertGreater(len(before),100)
  self.bin(); after=self.look(); self.assertEqual(sql('SELECT 1 FROM projects WHERE id=?',self.p),[]); self.assertNotIn('board_tasks',after,'an open task of a deleted project could still go to an agent')
  store.project_bin_back(self.p); now=self.look()
  wrong={t:(sum((before[t]-now.get(t,Counter())).values())) for t in before if t not in pb.PB_ENDS and before[t]-now.get(t,Counter())}
  self.assertEqual(wrong,{},'rows that did not come back as they were'); self.assertEqual([t for t in pb.PB_ENDS if now.get(t)],[]); self.assertEqual(sql('SELECT count(*) FROM project_bin_rows')+sql('SELECT count(*) FROM project_bin_history'),[(0,),(0,)])
  for t in before:   # leave nothing made up behind for the next class
   if 'project' in {r[1] for r in self.cols(t)}: put(f'DELETE FROM {t} WHERE project=?',self.p)
 def cols(self,t):
  with connect() as c: return [tuple(r) for r in c.execute(f'PRAGMA table_info({t})').fetchall()]
 def test_what_a_sweep_clears_without_a_project_is_moved_at_once(self):
  """A sweep that deletes the rows of missing projects would empty them behind the bin's back: PB_SWEPT says so, or the delete takes them already."""
  from hubstore.revisions import PROJECT_TABLES, _PROJECT_MAYBE
  swept={t for f in (ROOT/'hubstore').glob('*.py') for t in re.findall(r"DELETE FROM (\w+) WHERE project (?:<>'' AND project )?NOT IN \(SELECT id FROM projects\)",f.read_text('utf-8'))}
  self.assertGreater(len(swept),8); self.assertEqual(sorted(t for t in swept if t not in pb.PB_SWEPT and not t.startswith(('git_','peer_','search_')) and t not in {*PROJECT_TABLES,*_PROJECT_MAYBE,'deploy_heads'}),[])

class BinTests(_Base):
 def test_away_at_once_and_back_as_it_was(self):
  store.memory_save(self.p,'soil','clay'); t=store.board_task_add('Dig','',project_id=self.p,kind='task')['id']; was=store.get_project(self.p,full_history=True); files={h for (m,) in sql('SELECT manifest FROM checkpoints WHERE project=?',self.p) for h in json.loads(m).values()}
  r=self.bin(); self.assertEqual((r['deleted'],r['bin'],r['days']),(True,True,30))
  with self.assertRaisesRegex(ValueError,'Project not found'): store.get_project(self.p)
  self.assertNotIn(self.p,[p['id'] for p in store.list_projects()]); self.assertEqual(store.search_files('beans '+self.t),[]); self.assertNotIn(t,[x['id'] for col in store.board_list()['columns'].values() for x in col])
  x=self.listed()[self.p]; self.assertEqual((x['name'],x['revisions'],x['memories'],x['tasks'],x['held']),('Garden '+self.t,2,1,1,'')); self.assertGreater(x['bytes'],0); self.assertAlmostEqual(x['until']-x['deleted'],30*86400)
  store.gc_blobs(dry_run=False,min_age_days=0); put('UPDATE blobs SET created=1'); store.gc_blobs(dry_run=False,min_age_days=0); self.assertEqual({h for h in files if not store.blob_size(h)},set(),'its files are in use')
  data_rules.data_rules_tick(force=True); store.board_tick(); [getattr(store,s)() for s,_ in maintenance.SWEEPS]
  got=store.project_bin_back(self.p); self.assertEqual((got['name'],got['renamed'],got['soon'],got['paused'],got['left_out']),('Garden '+self.t,False,True,[],0))
  now=store.get_project(self.p,full_history=True); self.assertEqual({k:now[k] for k in ('name','description','revision','updated','manifest','history')},{k:was[k] for k in ('name','description','revision','updated','manifest','history')})
  self.assertEqual([m['body'] for m in store.memory_search(self.p,'')if m['name']=='soil'],['clay']); self.assertEqual(store.board_task_get(id=t)['title'],'Dig'); self.assertEqual([r['project'] for r in store.search_files('beans '+self.t)],[self.p]); self.assertEqual(self.listed(),{})
  self.assertEqual(sql('SELECT max(revision) FROM file_versions WHERE project=? AND path=?',self.p,'plan.md'),[(2,)]); self.assertEqual(store.checkpoint(self.p,2,'On',files={'b':enc('1')})['revision'],3)
  with self.assertRaisesRegex(ValueError,'not in the bin'): store.project_bin_back(self.p)
 def test_the_plain_delete_is_still_final(self):
  store.project_delete(self.p,self.p); self.assertEqual(self.listed(),{})
  with self.assertRaisesRegex(ValueError,'not in the bin'): store.project_bin_back(self.p)
 def test_its_name_was_taken_meanwhile(self):
  self.bin(); q=self.make('Garden '+self.t); got=store.project_bin_back(self.p); self.assertEqual((got['name'],got['renamed']),(f'Garden {self.t} (restored)',True)); self.assertEqual(store.get_project(q)['name'],'Garden '+self.t)
 def test_for_good_frees_only_what_nothing_else_uses(self):
  q=self.make('Copy '+self.t); own=store.checkpoint(self.p,2,'Own',files={'only.txt':enc('only here '+self.t)})['revision']; h=store.get_project(self.p)['manifest']; self.bin()
  r=store.project_bin_remove([self.p,'nothing-here']); self.assertEqual((r['removed'],r['left'],r['bytes']),(['Garden '+self.t],[],len('only here '+self.t))); self.assertIsNone(store.blob_size(h['only.txt'])); self.assertTrue(store.blob_size(h['plan.md'])); self.assertEqual(own,3)
  for bad in ([],None,[1],'x'):
   with self.assertRaises(ValueError): store.project_bin_remove(bad)
 def test_pruning_another_project_leaves_its_files_alone(self):
  q=self.make('Twin '+self.t); h=json.loads(sql('SELECT manifest FROM checkpoints WHERE project=? AND revision=1',self.p)[0][0])['plan.md']; self.bin(); store.checkpoints_prune(q,keep_last=1,keep_days=0,dry_run=False); store.project_delete(q,q); self.assertTrue(store.blob_size(h)); store.project_bin_back(self.p)
  self.assertEqual(store.read_file(self.p,'plan.md',revision=1)['text'],'roses '+self.t)
 def test_thirty_days_and_then_gone(self):
  self.bin(); self.age(29*86400); self.assertEqual(pb.bin_tidy(),0); self.age(2*86400); data_rules.data_rules_tick(force=True); self.assertEqual(self.listed(),{})
  self.assertEqual([(r[0],r[1]) for r in sql("SELECT op,project FROM audit_trail WHERE op='project_bin_cleared' ORDER BY id DESC LIMIT 1")],[('project_bin_cleared',self.p)])
 def test_a_file_an_older_hub_cleared_is_said(self):
  self.bin(); put('DELETE FROM blobs WHERE hash=?',json.loads(sql('SELECT manifest FROM project_bin_history WHERE project=? AND revision=1',self.p)[0][0])['plan.md'])
  with self.assertRaisesRegex(ValueError,'no longer has 1 of its files.*backup'): store.project_bin_back(self.p)
  self.assertIn(self.p,self.listed()); self.assertEqual(sql('SELECT 1 FROM projects WHERE id=?',self.p),[])
 def test_delete_a_project_and_its_data_is_final_also_from_the_bin(self):
  self.bin(); v=store.project_data_delete(self.p); self.assertEqual((v['state'],v['counts']['revisions']),('preview',2)); self.assertIn(self.p,[p['id'] for p in store.data_settings()['projects'] if p.get('bin')])
  self.assertEqual(store.project_data_delete(self.p,confirm='Garden '+self.t)['state'],'deleted'); self.assertEqual(self.listed(),{})
  q=self.make('Straight '+self.t); store.project_data_delete(q,confirm=q); self.assertEqual(self.listed(),{})
 def test_a_backup_does_not_make_a_second_one(self):
  store.backup_now(); src=next(s['source'] for s in store.restore_sources()['sources'] if s['kind']=='backup'); self.bin()
  with self.assertRaisesRegex(ValueError,'in the bin'): store.project_restore(src,self.p)
  store.project_bin_remove([self.p]); self.assertEqual(store.project_restore(src,self.p)['state'],'preview')

class BinQuietTests(_Base):
 """After an hour it comes back quiet: nothing starts because somebody looked for an old file."""
 def test_what_starts_by_itself_is_off(self):
  k=store.tokens_create('Box '+self.t)['id']; self.addCleanup(store.tokens_revoke,k); store.home_set(self.p,k); store.board_task_add('Dig','',project_id=self.p,kind='task'); put("INSERT INTO tasks(id,project,target,kind,name,revision,status,created,created_by) VALUES(?,?,?,'sync','',2,'pending',1,'web')",'q'+self.t,self.p,k)
  put("INSERT INTO event_rules(id,project,trigger,action,params,enabled,cooldown,max_day,by_user,by_name,created,updated,since,looked,fails,off_why) VALUES(?,?,'x','y','{}',1,0,1,'','',1,1,1,1,0,'')",'er'+self.t,self.p)
  self.bin(); self.assertEqual(store.tasks_claim(k),[]); self.age(7200); got=store.project_bin_back(self.p); self.assertFalse(got['soon']); self.assertEqual(got['paused'],['board work, merges and deploys','its event rules'])
  self.assertEqual(store.control_get(self.p)['state'],'paused'); self.assertEqual(sql('SELECT enabled,off_why FROM event_rules WHERE project=?',self.p),[(0,pb.PB_WHY)]); self.assertEqual(sql('SELECT 1 FROM tasks WHERE project=?',self.p),[],'a deploy nobody waits for'); self.assertEqual(sql('SELECT device FROM homes WHERE project=?',self.p),[(k,)])
 def test_a_replaced_key_and_a_gone_one(self):
  a,b,new=(store.tokens_create(n+self.t)['id'] for n in ('A ','B ','C ')); self.addCleanup(store.tokens_revoke,new)
  for k in (a,b): put('INSERT INTO grants(project,device) VALUES(?,?)',self.p,k)
  self.bin(); put("INSERT INTO key_moved(old,new,what,at) VALUES(?,?,'moved',1)",a,new); self.addCleanup(put,'DELETE FROM key_moved WHERE old=?',a); store.tokens_revoke(a); store.tokens_revoke(b)
  got=store.project_bin_back(self.p); self.assertEqual(sql('SELECT device FROM grants WHERE project=?',self.p),[(new,)]); self.assertEqual(got['left_out'],1)
 def test_a_quiet_project_is_not_paused(self):
  self.bin(); self.age(7200); self.assertEqual(store.project_bin_back(self.p)['paused'],[]); self.assertEqual(sql('SELECT 1 FROM ac_policies WHERE project=?',self.p),[])
 def test_a_scheduled_test_goes_on_after_an_undo(self):
  put("INSERT INTO mt_schedules(id,project,name,check_name,hosts,schedule,timeout,created,updated,state) VALUES(?,?,'N','c','[]','daily 02:00',60,1,1,'on')",'mt'+self.t,self.p)
  self.bin(); store.mt_sweep(); put("UPDATE mt_schedules SET state='paused',reason='The project is gone' WHERE project=?",self.p); store.project_bin_back(self.p); self.assertEqual(sql('SELECT state,reason FROM mt_schedules WHERE project=?',self.p),[('on','')])

class BinHoldTests(_Base):
 def test_a_hold_stops_the_delete_and_the_end_of_the_bin(self):
  h=store.legal_hold_place('project',self.p,'case 7')['id']
  with self.assertRaisesRegex(ValueError,'legal hold'): self.bin()
  store.legal_hold_end(h,'over'); self.bin(); v=store.legal_hold_place('project',self.p,'case 8'); self.assertEqual((v['name'],v['gone']),('Garden '+self.t,False)); self.age(40*86400)
  self.assertEqual(pb.bin_tidy(),0); r=store.project_bin_remove([self.p]); self.assertEqual((r['removed'],r['left'][0]['name']),([],'Garden '+self.t)); self.assertIn('legal hold',self.listed()[self.p]['held']); self.assertTrue(store.project_data_delete(self.p)['held'])
  with self.assertRaisesRegex(ValueError,'legal hold'): store.project_data_delete(self.p,confirm=self.p)
  store.legal_hold_end(v['id'],'over'); self.assertEqual(pb.bin_tidy(),1)

class BinPeopleTests(AdminBase):
 def test_owners_only_and_who_did_it(self):
  who={r:self.make_admin(r[:3]+'-'+self.t,r) for r in ('auditor','security','people','owner')}; p=store.create_project('Shared '+self.t)['id']; self.addCleanup(lambda: pb.bin_tidy(time.time()+99*86400)); plain=self.session('pla-'+self.t); m=self.person('pla-'+self.t); store.project_member_set(p,m,'maintainer')
  for op in ('project_bin_list','project_bin_back','project_bin_remove'):
   a={} if op=='project_bin_list' else dict(project_id=p) if op=='project_bin_back' else dict(project_ids=[p])
   for r in ('auditor','security','people'): self.assertEqual(self.me(who[r][0],op,**a).status_code,403,(r,op))
   self.assertEqual(self.me(plain,op,**a).status_code,400); self.assertNotIn(op,operations.DEVICE)
  self.assertIn('project_bin_remove',portal_login.STEPUP); r=self.me(who['owner'][0],'project_delete',project_id=p,confirm=p,bin=True); self.assertEqual(r.status_code,200,r.text)
  self.assertIn('co-owner',[x for x in store.project_bin_list()['projects'] if x['id']==p][0]['by']); self.assertNotIn(p,[x['id'] for x in self.me(plain,'list_projects').json()])
  self.assertEqual(self.me(who['owner'][0],'project_bin_back',project_id=p).status_code,200); self.assertEqual(sql('SELECT user FROM project_members WHERE project=?',p),[(m,)]); self.assertIn(p,[x['id'] for x in self.me(plain,'list_projects').json()])
 def test_a_person_who_left_or_whose_data_is_deleted(self):
  p=store.create_project('Left '+self.t)['id']; self.addCleanup(lambda: pb.bin_tidy(time.time()+99*86400)); a,b=(store.person_add(n+self.t)['id'] for n in ('Ada ','Ben ')); [store.project_member_set(p,u,'member') for u in (a,b)]; store.project_delete(p,p,bin=True)
  put('UPDATE users SET disabled=1 WHERE id=?',a)
  with connect() as c: pb.bin_forget_person(c,b)
  self.assertEqual(sql('SELECT 1 FROM project_bin_rows WHERE project=? AND instr(data,?)>0',p,b),[]); store.project_bin_back(p); self.assertEqual(sql('SELECT user FROM project_members WHERE project=?',p),[])
 def test_a_hold_on_a_person_whose_work_is_in_it(self):
  p=store.create_project('Work '+self.t)['id']; u=store.person_add('Cy '+self.t)['id']; store.project_member_set(p,u,'member'); h=store.legal_hold_place('person',u,'case')['id']; store.project_delete(p,p,bin=True)
  self.assertEqual(pb.bin_tidy(time.time()+99*86400),0); self.assertIn('somebody whose work',next(x for x in store.project_bin_list()['projects'] if x['id']==p)['held']); store.legal_hold_end(h,'over'); self.assertEqual(pb.bin_tidy(time.time()+99*86400),1)

class BinPageTests(_Base):
 def test_the_script_is_on_the_page(self):
  self.assertIn('static/js/project-bin.js',(ROOT/'static/index.html').read_text('utf-8')); self.assertNotIn('innerHTML',(ROOT/'static/js/project-bin.js').read_text('utf-8')); self.assertTrue((ROOT/'docs/project-bin.md').is_file())
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_delete_undo_and_the_bin_as_a_person_uses_it(self):
  q=self.make('Pond '+self.t); url=_serve(self); r=subprocess.run(['node',str(ROOT/'portal_tests'/'project_bin_test.js'),url,json.dumps(dict(project=self.p,name='Garden '+self.t,other=q,other_name='Pond '+self.t))],capture_output=True,text=True,timeout=120)
  self.assertEqual(r.returncode,0,r.stderr[-3500:]+r.stdout[-500:])
