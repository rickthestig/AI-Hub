"""Hub 1.55.0: retention, legal holds and data export (hubstore/holds.py and hubstore/data_rules.py; the tidies in prompt_handoffs.py,
handoffs.py, tasks.py, agent_status.py, scratch.py, locks.py, usage_cost.py and audit_trail.py; the ops in hubweb/operations.py;
static/js/data-rules.js, Settings, Data). Alerts are read as in alerts_people_cases: nothing reaches a real service. Every test removes the
holds it placed and puts the retention times back, because an open hold would stop other tests' deletes (they share one database)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import re
import store
from hubstore import data_rules as dr, holds as _holds, admins as _admins, audit_trail as _at
from hub_tests.alerts_people_cases import AlertBase
from hub_tests.teamwork_users_cases import single
from hubweb import operations, portal_login, login_creds as lc
__all__=['RetentionSettingsTests','RetentionTidyTests','LegalHoldTests','LegalHoldPersonTests','DataExportTests','DataDeleteTests','DataWiringTests']
ROOT=Path(__file__).resolve().parents[1]
DAY=86400

def reset_data():
 with store.connect() as c:
  for t in ('legal_holds','hold_keys','hold_copies'): c.execute(f'DELETE FROM {t}')
  c.execute("DELETE FROM meta WHERE key='retention'")
 store.audit_trail_settings_set(keep_days=_at.AT_DEFAULTS['keep_days'])
 dr._DR_LAST[0]=0.0
def ago(table,col,days,where,args):
 with store.connect() as c: c.execute(f'UPDATE {table} SET {col}=? WHERE {where}',(time.time()-days*DAY,*args))
def row(table,where,args):
 with store.connect() as c: return c.execute(f'SELECT * FROM {table} WHERE {where}',args).fetchone()
def copies(**kw):
 with store.connect() as c:
  where=' AND '.join(f'{k}=?' for k in kw) or '1'
  return [dict(r,row=json.loads(r['row'])) for r in c.execute(f'SELECT * FROM hold_copies WHERE {where} ORDER BY id',tuple(kw.values()))]

class Base(AlertBase):
 def setUp(self):
  super().setUp(); reset_data(); self.addCleanup(reset_data); self.addCleanup(single)
  self.p=store.create_project('Data '+self.t)['id']; self.k=store.tokens_create('Data laptop '+self.t)['id']
 def hold(self,target=None,scope='project',why='Matter 7 '): return store.legal_hold_place(scope,target or self.p,why+self.t)
 def answered(self,prompt='Sum the numbers'):
  other=store.tokens_create('Data desk '+tag())['id']
  h=store.prompt_handoff_create(self.k,prompt+' '+self.t,other)['id']
  store.prompt_handoff_claim(other,h); store.prompt_handoff_reply(other,h,'The answer '+self.t)
  return h

class RetentionSettingsTests(Base):
 def test_the_built_in_times_apply_until_an_owner_sets_one(self):
  s=store.data_settings()
  self.assertEqual({k['kind']:(k['days'],k['builtin'],k['keeps']) for k in s['retention']},
                   {'prompts':(None,30,30),'replies':(None,30,30),'activity':(None,7,7),'audit':(365,365,365)})
  self.assertEqual(s['retention'][1]['tasks'],14)   # deploy task output keeps its own 14 days until replies is set
  self.assertEqual((s['mode'],s['scopes'],s['people'],s['limits']),('single',['project'],[],[1,3650]))
  self.assertIn(self.p,[p['id'] for p in s['projects']]); self.assertEqual([a['what'] for a in s['also']],['Token reports','Scratchpad entries','Project history','Earlier versions of memories','Deleted projects, in the bin (Projects, More, Bin)','Requests to bring files back on a computer','Requests to save a project folder on a computer','Errors in the log of an app deployed by a computer, after they were last seen','Runs of the break-in test, and holes that are closed or ignored','Runs of the app tester, and the faults it found after they were last seen',
   'How the list of tools stands on each computer'])
 def test_times_are_checked_saved_and_put_back(self):
  s=store.data_retention_set(prompts=10,replies=90,activity=2,audit=120)
  self.assertEqual({k['kind']:k['keeps'] for k in s['retention']},{'prompts':10,'replies':90,'activity':2,'audit':120})
  self.assertEqual(s['retention'][1]['tasks'],90); self.assertEqual(store.audit_trail_settings()['settings']['keep_days'],120)   # the trail's own setting
  for bad in (dict(prompts=-1),dict(prompts=3651),dict(replies=1.5),dict(activity=True),dict(audit='5'),dict(audit=4000),{}):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.data_retention_set(**bad)
  s=store.data_retention_set(prompts=0,audit=0)   # back to the built-in times
  self.assertEqual({k['kind']:(k['days'],k['keeps']) for k in s['retention']},{'prompts':(None,30),'replies':(90,90),'activity':(2,2),'audit':(365,365)})
 def test_a_change_is_an_alert_that_names_who(self):
  self.on(); store.data_retention_set(prompts=5)
  [t]=[t for t in self.texts() if 'Retention' in t]; self.assertIn('the hub account changed',t); self.assertIn('5 days',t)

class RetentionTidyTests(Base):
 def test_a_shorter_prompt_time_blanks_the_prompt_and_keeps_the_answer(self):
  h=self.answered(); ago('prompt_handoffs','created',12,'id=?',(h,)); ago('prompt_handoffs','finished',12,'id=?',(h,))
  store.data_rules_tick(force=True); self.assertIn(self.t,row('prompt_handoffs','id=?',(h,))['prompt'])   # 30 days by default: kept
  store.data_retention_set(prompts=10)
  store.data_rules_tick(force=True); r=row('prompt_handoffs','id=?',(h,))
  self.assertEqual(r['prompt'],_holds.RT_GONE); self.assertIn(self.t,r['reply'])
  store.data_retention_set(replies=11); store.data_rules_tick(force=True)
  self.assertIsNone(row('prompt_handoffs','id=?',(h,)))   # older than both times: gone
 def test_a_shorter_reply_time_blanks_the_reply_and_its_progress(self):
  h=self.answered(); ago('prompt_handoffs','created',6,'id=?',(h,)); ago('prompt_handoffs','finished',6,'id=?',(h,))
  store.data_retention_set(replies=5); store.data_rules_tick(force=True)
  r=row('prompt_handoffs','id=?',(h,)); self.assertEqual((r['reply'],r['detail'],r['progress']),(_holds.RT_GONE,'',''))
  self.assertIn(self.t,r['prompt'])
  waiting=store.prompt_handoff_create(self.k,'Still waiting '+self.t,store.tokens_create('Data idle '+self.t)['id'])['id']
  ago('prompt_handoffs','created',6,'id=?',(waiting,)); store.data_rules_tick(force=True)
  self.assertEqual(row('prompt_handoffs','id=?',(waiting,))['status'],'pending')   # waiting work is never cut short
 def test_activity_goes_after_its_time_unless_held(self):
  store.agent_status_report(self.k,'claude','stopped','s1'+self.t,self.p,'f','Old work')
  other=store.create_project('Data free '+self.t)['id']
  store.agent_status_report(self.k,'codex','stopped','s2'+self.t,other,'f','Old work')
  ago('agent_status','updated',3,'device=?',(self.k,))
  store.data_retention_set(activity=2); self.hold()
  store.data_rules_tick(force=True)
  with store.connect() as c: left={r[0] for r in c.execute('SELECT project FROM agent_status WHERE device=?',(self.k,))}
  self.assertEqual(left,{self.p})   # the held project's row stays; the other went
 def test_tasks_handoffs_scratchpad_locks_and_token_reports_skip_a_held_project(self):
  save(self.p,{'a.txt':'1'}); store.home_set(self.p,self.k)
  t=store.task_create(self.p,self.k,'run','deploy')['id']; store.tasks_claim(self.k); store.tasks_report(self.k,t,'done','deployed '+self.t)
  ago('tasks','finished',20,'id=?',(t,))
  h=store.handoff_create(self.k,self.p,'',note='Carry on '+self.t)['id']
  with store.connect() as c: c.execute("UPDATE handoffs SET status='done',created=? WHERE id=?",(time.time()-40*DAY,h))
  s=store.scratchpad_post(self.p,'note','Old note '+self.t,auth=self.k)['entry']['id']; ago('scratch','created',30,'id=?',(s,))
  [lk]=store.lock_files(self.p,[{'path':'a.txt'}],session='s'+self.t,auth=self.k)['locks']
  store.unlock_files(self.p,[lk['id']],auth=self.k); ago('locks','ended',10,'id=?',(lk['id'],))
  store.usage_tokens_report(self.k,[dict(input=10,output=1,model='claude-sonnet-4-6',project_id=self.p)])
  ago('usage_tokens','at',400,'project=?',(self.p,))
  self.hold()
  store.data_rules_tick(force=True); store.tasks_claim(self.k); store.scratch_tick(); store.locks_tick(); store.usage_cost_tick()
  for table,where,arg in (('tasks','id=?',t),('handoffs','id=?',h),('scratch','id=?',s),('locks','id=?',lk['id']),('usage_tokens','project=?',self.p)):
   with self.subTest(table=table): self.assertIsNotNone(row(table,where,(arg,)))
  store.legal_hold_end(store.data_settings()['holds'][0]['id'],'Matter closed')
  store.data_rules_tick(force=True); store.scratch_tick(); store.locks_tick(); store.usage_cost_tick()
  for table,where,arg in (('tasks','id=?',t),('handoffs','id=?',h),('scratch','id=?',s),('locks','id=?',lk['id']),('usage_tokens','project=?',self.p)):
   with self.subTest(table=table,ended=True): self.assertIsNone(row(table,where,(arg,)))
 def test_the_audit_trail_keeps_a_held_projects_entries_and_its_chain(self):
  store.audit_trail_record('data_test',target='before')
  kept=store.audit_trail_record('data_test',target='held',project=self.p)
  store.audit_trail_record('data_test',target='after')
  self.hold()
  store.audit_trail_prune(now=time.time()+400*DAY)
  with store.connect() as c: self.assertEqual(c.execute('SELECT MIN(id) FROM audit_trail').fetchone()[0],kept)
  self.assertTrue(store.audit_trail_verify()['ok'])
  reset_data(); store.audit_trail_prune(now=time.time()+400*DAY)
  self.assertIsNone(row('audit_trail','id=?',(kept,))); self.assertTrue(store.audit_trail_verify()['ok'])

class LegalHoldTests(Base):
 def test_a_hold_is_placed_listed_and_ended_with_reasons(self):
  v=self.hold(); self.assertEqual((v['scope'],v['target'],v['open'],v['placed_by']),('project',self.p,True,'the hub account'))
  self.assertEqual(self.hold()['already'],True)   # one open hold per project
  s=store.data_settings(); self.assertEqual([h['id'] for h in s['holds']],[v['id']])
  self.assertTrue(next(p for p in s['projects'] if p['id']==self.p)['held'])
  for bad in (dict(scope='project',target=self.p,reason=''),dict(scope='project',target=self.p,reason=' \n'),dict(scope='project',target=self.p,reason='x'*301),
              dict(scope='team',target=self.p,reason='x'),dict(scope='project',target='',reason='x'),dict(scope='person',target='u',reason='x')):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.legal_hold_place(**bad)
  with self.assertRaisesRegex(ValueError,'Say why'): store.legal_hold_end(v['id'],'')
  e=store.legal_hold_end(v['id'],'Matter closed'); self.assertEqual((e['open'],e['end_reason']),(False,'Matter closed'))
  with self.assertRaisesRegex(ValueError,'already ended'): store.legal_hold_end(v['id'],'Again')
  with self.assertRaisesRegex(ValueError,'No such'): store.legal_hold_end('nope','x')
  s=store.data_settings(); self.assertEqual(s['holds'],[]); self.assertEqual(s['ended'][0]['id'],v['id'])
 def test_a_held_project_cannot_be_pruned_or_deleted_and_its_memories_cannot_be_removed(self):
  for i in range(3): save(self.p,{'a.txt':str(i)},f'step {i}')
  store.memory_save(self.p,'plan','First plan '+self.t)
  self.hold()
  with self.assertRaisesRegex(ValueError,'legal hold'): store.checkpoints_prune(self.p,keep_last=1,dry_run=False)
  self.assertTrue(store.checkpoints_prune(self.p,weekly=True)['held'])   # the weekly thinning skips it quietly
  with self.assertRaisesRegex(ValueError,'legal hold'): store.project_delete(self.p,confirm=self.p)
  with self.assertRaisesRegex(ValueError,'legal hold'): store.memory_delete(self.p,'plan')
  with store.connect() as c, self.assertRaisesRegex(sqlite3.IntegrityError,'legal hold'): c.execute('DELETE FROM checkpoints WHERE project=?',(self.p,))
  with store.connect() as c, self.assertRaisesRegex(sqlite3.IntegrityError,'legal hold'): c.execute('DELETE FROM projects WHERE id=?',(self.p,))
  self.assertEqual(store.get_project(self.p,history=False)['revision'],3)
  store.memory_save(self.p,'plan','Second plan '+self.t)   # a save over it is allowed, and the old text is kept
  [cp]=copies(project=self.p,tbl='memories'); self.assertEqual(cp['row']['body'],'First plan '+self.t)
  store.legal_hold_end(store.data_settings()['holds'][0]['id'],'Matter closed')
  self.assertEqual(store.checkpoints_prune(self.p,keep_last=1,dry_run=False)['revisions'],2)   # an ended hold lets it go
  store.memory_delete(self.p,'plan')
 def test_kept_copies_stay_while_their_hold_is_open_and_an_owner_clears_the_rest(self):
  other=store.create_project('Data other '+self.t)['id']
  for p in (self.p,other): store.memory_save(p,'note','one '+self.t)
  self.hold(); second=self.hold(other)
  for p in (self.p,other): store.memory_save(p,'note','two '+self.t)
  self.assertEqual(store.data_settings()['copies'],dict(total=2,clearable=0))
  store.legal_hold_end(second['id'],'Done')
  self.assertEqual(store.data_settings()['copies'],dict(total=2,clearable=1))
  r=store.legal_hold_copies_clear(); self.assertEqual((r['cleared'],r['left']),(1,1))
  self.assertEqual([c['project'] for c in copies()],[self.p])
 def test_placing_and_ending_a_hold_are_alerts_without_the_reason(self):
  self.on(); v=self.hold(why='SECRET MATTER '); store.legal_hold_end(v['id'],'SECRET CLOSE')
  texts=[t for t in self.texts() if 'Legal hold' in t]
  self.assertEqual(len(texts),2); self.assertTrue(all('SECRET' not in t for t in texts)); self.assertIn('Data '+self.t,texts[0])

class LegalHoldPersonTests(Base):
 def setUp(self):
  super().setUp(); store.hub_mode_set('multi')
  self.u=store.person_add('Dana '+self.t,'member')['id']; self.uk=store.tokens_create('Dana laptop '+self.t,self.u)['id']
 def test_a_person_hold_keeps_what_their_keys_did_after_the_keys_go(self):
  store.agent_status_report(self.uk,'claude','stopped','d1'+self.t,self.p,'f','Their work')
  desk=store.tokens_create('Dana desk '+self.t,self.u)['id']
  h=store.prompt_handoff_create(self.uk,'Their task '+self.t,desk)['id']
  store.prompt_handoff_claim(desk,h); store.prompt_handoff_reply(desk,h,'Done '+self.t)
  ago('prompt_handoffs','created',40,'id=?',(h,)); ago('agent_status','updated',30,'device=?',(self.uk,))
  self.assertEqual(store.data_settings()['scopes'],['project','person'])
  self.hold(self.u,'person'); later=store.tokens_create('Dana phone '+self.t,self.u)['id']
  with store.connect() as c: self.assertEqual({r[0] for r in c.execute('SELECT key FROM hold_keys WHERE user=?',(self.u,))},{self.uk,desk,later})
  store.data_rules_tick(force=True)
  self.assertIsNotNone(row('prompt_handoffs','id=?',(h,))); self.assertIsNotNone(row('agent_status','device=?',(self.uk,)))
  for key in (self.uk,desk): store.tokens_revoke(key)   # its Agents now row goes with it: copied first
  [cp]=copies(user=self.u,tbl='agent_status'); self.assertEqual(cp['row']['task'],'Their work')
  store.data_rules_tick(force=True); self.assertIsNotNone(row('prompt_handoffs','id=?',(h,)))   # the revoked keys' quick task is still held
  with self.assertRaisesRegex(store.Held,'legal hold'): store.person_data_delete(self.u,confirm='Dana '+self.t)
  with store.connect() as c, self.assertRaisesRegex(sqlite3.IntegrityError,'legal hold'): c.execute('DELETE FROM users WHERE id=?',(self.u,))
 def test_a_person_hold_is_for_a_hub_with_several_people(self):
  single()
  with self.assertRaisesRegex(ValueError,'more than one person'): self.hold(self.u,'person')
  self.assertEqual(store.data_settings()['scopes'],['project'])

class DataExportTests(Base):
 def test_a_project_export_has_its_records_and_says_what_was_cut(self):
  save(self.p,{'a.txt':'1','b/c.txt':'2'},'First'); store.memory_save(self.p,'plan','The plan '+self.t)
  store.scratchpad_post(self.p,'note','A note '+self.t,auth=self.k)
  store.usage_tokens_report(self.k,[dict(input=10,output=1,model='claude-sonnet-4-6',project_id=self.p)])
  store.audit_trail_record('data_test',target='x',project=self.p); self.hold()
  out=store.project_export(self.p); d=json.loads(out['content'])
  self.assertEqual((out['mime'],out['id'],out['truncated']),('application/json',self.p,[])); self.assertTrue(out['filename'].startswith(self.p+'-data-'))
  self.assertEqual((d['project']['id'],d['project']['held'],d['files']['revision']),(self.p,True,1)); self.assertEqual(set(d['files']['manifest']),{'a.txt','b/c.txt'})
  self.assertEqual(d['history'][0]['files'],2); self.assertEqual(d['memories'][0]['body'],'The plan '+self.t)
  self.assertEqual(len(d['scratchpad']),1); self.assertEqual(len(d['token_reports']),1); self.assertEqual(len(d['legal_holds']),1)
  self.assertEqual(d['audit_trail'][0]['op'],'data_test'); self.assertEqual(out['count'],sum(len(v) for k,v in d.items() if isinstance(v,list) and k!='cut'))
  for i in range(3): store.memory_save(self.p,f'm{i}','x')
  with unittest.mock.patch.object(dr,'DR_EXPORT_ROWS',2):
   out=store.project_export(self.p)
  self.assertIn('memories',out['truncated']); self.assertEqual(len(json.loads(out['content'])['memories']),2)
 def test_a_person_export_is_for_a_hub_with_several_people_and_holds_no_secret(self):
  with self.assertRaisesRegex(ValueError,'more than one person'): store.person_export('nobody')
  store.hub_mode_set('multi')
  u=store.person_add('Eli '+self.t,'member')['id']; key=store.tokens_create('Eli laptop '+self.t,u)
  store.project_member_set(self.p,u,'member')
  out=store.person_export(u); d=json.loads(out['content'])
  self.assertEqual((d['person']['name'],[k['id'] for k in d['keys']],d['keys_tied']),('Eli '+self.t,[key['id']],[key['id']]))
  self.assertEqual(d['memberships'][0]['project'],self.p); self.assertNotIn(key['token'],out['content'])
  self.on(); store.person_export(u); self.assertTrue(any('exported the data of Eli' in t for t in self.texts()))

class DataDeleteTests(Base):
 def test_a_project_delete_previews_then_needs_the_name_and_takes_the_leftovers(self):
  save(self.p,{'a.txt':'1'}); store.memory_save(self.p,'plan','x')
  store.usage_tokens_report(self.k,[dict(input=10,output=1,model='claude-sonnet-4-6',project_id=self.p)])
  store.agent_status_report(self.k,'claude','working','x'+self.t,self.p,'f','Busy')
  store.usage_budget_set('project',self.p,amount=5)
  store.audit_trail_record('data_test',target='x',project=self.p)
  pre=store.project_data_delete(self.p)
  self.assertEqual((pre['state'],pre['held'],pre['counts']['revisions'],pre['counts']['token_reports'],pre['audit_kept']),('preview',False,1,1,1))
  self.assertIsNotNone(store.get_project(self.p,history=False))
  with self.assertRaisesRegex(ValueError,'name exactly'): store.project_data_delete(self.p,confirm='Data')
  v=self.hold(); self.assertTrue(store.project_data_delete(self.p)['held'])
  with self.assertRaisesRegex(ValueError,'legal hold'): store.project_data_delete(self.p,confirm='Data '+self.t)
  store.legal_hold_end(v['id'],'Closed')
  self.on(); done=store.project_data_delete(self.p,confirm='Data '+self.t); self.assertEqual(done['state'],'deleted')
  for table,col in (('projects','id'),('usage_tokens','project'),('agent_status','project'),('memories','project'),('checkpoints','project')):
   with self.subTest(table=table): self.assertIsNone(row(table,f'{col}=?',(self.p,)))
  self.assertIsNone(row('usage_budgets',"scope='project' AND target=?",(self.p,)))
  self.assertIsNotNone(row('audit_trail','project=? AND op=?',(self.p,'data_test')))   # the trail keeps its entries for its kept days
  self.assertTrue(any('deleted the project Data' in t for t in self.texts()))
 def test_a_person_delete_waits_for_offboarding_and_keeps_what_they_made(self):
  store.hub_mode_set('multi')
  u=store.person_add('Fay '+self.t,'member')['id']; key=store.tokens_create('Fay laptop '+self.t,u)['id']
  store.project_member_set(self.p,u,'member'); save(self.p,{'a.txt':'1'},auth=key)
  store.usage_tokens_report(key,[dict(input=10,output=1,model='claude-sonnet-4-6',project_id=self.p)])
  pre=store.person_data_delete(u); self.assertEqual(pre['state'],'preview'); self.assertIn('Offboard',pre['blocked'][0])
  with self.assertRaisesRegex(ValueError,'Offboard'): store.person_data_delete(u,confirm='Fay '+self.t)
  store.person_offboard(u,confirm=True)
  pre=store.person_data_delete(u); self.assertEqual(pre['blocked'],[]); self.assertEqual(pre['counts']['token_reports'],1)
  with self.assertRaisesRegex(ValueError,"name exactly"): store.person_data_delete(u,confirm='Fay')
  self.assertEqual(store.person_data_delete(u,confirm='Fay '+self.t)['state'],'deleted')
  for table in ('users','project_members','usage_tokens','token_users'):
   with self.subTest(table=table): self.assertIsNone(row(table,'id=?' if table=='users' else 'user=?',(u,)))
  self.assertEqual(store.get_project(self.p,history=False)['revision'],1)   # what they made stays
  single()
  with self.assertRaisesRegex(ValueError,'more than one person'): store.person_data_delete(u)

class DataWiringTests(unittest.TestCase):
 OPS={'data_settings','data_retention_set','legal_hold_place','legal_hold_end','legal_hold_copies_clear','project_export','person_export','project_data_delete','person_data_delete'}
 def test_the_calls_are_the_portals_and_the_roles_split_them(self):
  self.assertLessEqual(self.OPS,set(operations.ADMIN)); self.assertFalse(self.OPS&set(operations.OPS)); self.assertFalse(self.OPS&set(operations.DEVICE))
  self.assertIn('data_settings',operations.UNAUDITED); self.assertFalse((self.OPS-{'data_settings'})&set(operations.UNAUDITED))
  self.assertIn('data_settings',_admins.ROLE_OPS['auditor'])
  self.assertLessEqual({'data_settings','legal_hold_place','project_export','person_export'},_admins.ROLE_OPS['security'])
  owners={'data_retention_set','legal_hold_end','legal_hold_copies_clear','project_data_delete','person_data_delete'}
  self.assertLessEqual(owners,_admins.OWNERS_ONLY); self.assertFalse(owners&set().union(*_admins.ROLE_OPS.values()))
  self.assertLessEqual(self.OPS-{'data_settings'},_admins.ADMIN_ACTOR_OPS)
  self.assertLessEqual(self.OPS-{'data_settings','legal_hold_place'},portal_login.STEPUP)
  self.assertEqual(_admins._PERSON_ARGS.get('person_export'),'user')
  from hubstore import notify as _nt
  self.assertIn('data',_nt.NT_EVENTS)
 def test_the_tick_runs_and_the_portal_has_the_tab(self):
  self.assertIn('store.data_rules_tick()',(ROOT/'hubweb'/'maintenance.py').read_text())
  index=(ROOT/'static'/'index.html').read_text(); self.assertLess(index.index('js/data-rules.js'),index.index('js/settings-page.js'))
  js=(ROOT/'static'/'js'/'data-rules.js').read_text(encoding='utf-8')
  self.assertNotIn('innerHTML',js); self.assertNotIn('eval(',js)
  for kind,name in re.findall(r'^(?:async\s+)?(const|let|var|class|function)\s+([A-Za-z_$][\w$]*)',js,re.M): self.assertTrue(name.startswith(('dataRules','DATA_RULES')),name)
  called=set(re.findall(r"api\('([a-z_]+)'",js)); self.assertEqual(called,DataWiringTests.OPS)
  page=(ROOT/'static'/'js'/'settings-page.js').read_text(encoding='utf-8')
  self.assertIn("['data','Data']",page); self.assertIn('dataRulesLoad()',page); self.assertIn('dataRulesBuild()',page)
  self.assertRegex((ROOT/'static'/'js'/'admins.js').read_text(encoding='utf-8'),r"'data'[,\]]")   # in the tab lists of the narrower admins
  self.assertIn('legal_hold_place',(ROOT/'portal_tests'/'layout_check.py').read_text())
  self.assertIn('sqlite3.IntegrityError',(ROOT/'server.py').read_text())
 def test_the_portal_reaches_the_calls(self):
  from starlette.testclient import TestClient
  import server
  http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
  t=tag(); p=store.create_project('Data http '+t)['id']; self.addCleanup(reset_data)
  rpc=lambda op,**a: http.post('/api/rpc',json={'op':op,'args':a},headers=web)
  r=rpc('data_settings'); self.assertEqual(r.status_code,200,r.text); self.assertIn('retention',r.json())
  r=rpc('project_export',project_id=p); self.assertEqual(r.status_code,200,r.text); self.assertEqual(json.loads(r.json()['content'])['project']['id'],p)
  r=rpc('legal_hold_place',scope='project',target=p,reason='Matter '+t); self.assertEqual(r.status_code,200,r.text)
  r=rpc('project_data_delete',project_id=p,confirm='Data http '+t); self.assertEqual(r.status_code,400); self.assertIn('legal hold',r.json()['error'])
  key=store.tokens_create('Data outsider '+t)
  self.assertNotEqual(http.post('/api/rpc',json={'op':'data_settings','args':{}},headers={'Authorization':'Bearer '+key['token']}).status_code,200)
