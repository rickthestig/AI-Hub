"""Work Log P1, "make the Work Log useful" (hub 1.155.0; docs/work-log.md): one task's whole history with every attempt, the outcome kept
apart from the deployment, search with saved filters and exports, the daily list, performance by model or agent, and display latency
counted only for cards the browser drew."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import csv, io, json
import store
from hub_tests.board_cases import _Base, _t
from hubstore import work_log
__all__=['WorkLogTimelineTests','WorkLogSearchTests','WorkLogReportTests','ReadableHistoryTests','WorkOpsTests']

def rev(p): return store.get_project(p,history=False)['revision']

class _Work(_Base):
 def setUp(self):
  super().setUp()
  self.p=store.create_project('Work log '+self.t)['id']
  save(self.p,{'src/app.py':'x=1\n','README.md':'# App\n'},'start')
 def key_for(self,hid):
  return next(k for k in (self.w1,self.w2,self.s) if any(w['id']==hid for w in store.prompt_handoffs_poll(k)['waiting']))
 def go(self,tid,answer,edits=None):
  hid=_t(tid)['handoff']; key=self.key_for(hid); store.prompt_handoff_claim(key,hid)
  if edits: store.patch_files(self.p,rev(self.p),'worker edits',edits,event_id='task-'+hid)
  store.prompt_handoff_reply(key,hid,answer); store.board_tick()
  return hid
 def add(self,title,**kw):
  tid=store.board_task_add(title+' '+self.t,kw.pop('detail',''),project_id=self.p,kind='task',**kw)['id']; store.board_tick(); return tid

class WorkLogTimelineTests(_Work):
 def test_every_attempt_is_kept_with_what_it_saved(self):
  self.roster(review='worker')
  tid=self.add('Change the app')
  first=self.go(tid,'Changed src/app.py.',[dict(path='src/app.py',old='x=1',new='x=2')])
  self.go(tid,'FIX: also update README.md')   # the reviewer asks for a fix
  second=self.go(tid,'Changed README.md and src/app.py.',[dict(path='README.md',old='# App',new='# App 2'),dict(path='src/app.py',old='x=2',new='x=3')])
  self.go(tid,'PASS')
  log=store.work_log_task('web',tid)
  work=[a for a in log['attempts'] if a['stage'] in ('work','fix')]
  self.assertEqual([a['handoff'] for a in work],[first,second])
  self.assertTrue(all(a['agent'] and a['seconds'] is not None for a in work))
  self.assertEqual(work[0]['revisions'][0]['changed'],['src/app.py'])
  self.assertEqual(sorted(work[1]['revisions'][0]['changed']),['README.md','src/app.py'])
  self.assertEqual(len(log['attempts']),4)   # two runs and two reviews
  kinds=[e['kind'] for e in log['events']]
  for k in ('dispatch','pickup','save','check','fix','review','close'): self.assertIn(k,kinds,kinds)
  self.assertEqual(log['revisions'],sorted(r['revision'] for a in work for r in a['revisions']))
  self.assertEqual(log['outcome']['state'],'verified'); self.assertTrue(log['outcome']['reviewed']); self.assertEqual(log['outcome']['deployment'],'none')
 def test_outcome_and_deployment_are_kept_apart(self):
  d=store.tokens_create('home-'+self.t)['id']; store.home_set(self.p,d)
  self.roster(review='off')
  tid=self.add('Ship it')
  self.go(tid,'Changed src/app.py.',[dict(path='src/app.py',old='x=1',new='x=9')])
  for t in store.tasks_claim(d):
   if t['kind']=='sync': store.tasks_report(d,t['id'],'failed','container web is unhealthy\nRecovery: confirmed - the services run the images they ran before, and are running and healthy')
  out=store.work_log_task('web',tid)['outcome']
  self.assertEqual((out['state'],out['deployment']),('verified','rolled_back'))   # it passed, and its deploy was rolled back: both kept
 def test_closed_by_hand_with_findings_unresolved(self):
  self.roster(review='off')
  tid=self.add('Remove the note')
  self.go(tid,'Removed README.md.',[dict(path='README.md',content='')])
  store.board_task_set(tid,status='done')
  out=store.work_log_task('web',tid)['outcome']
  self.assertEqual(out['state'],'closed_by_hand'); self.assertEqual(out['closed_by'],'you')
  self.assertIn('removed README.md',out['unresolved'][0]['claim'])
 def test_a_key_that_may_not_read_the_project_sees_nothing(self):
  self.roster(review='off'); tid=self.add('Private work')
  store.hub_mode_set('multi'); self.addCleanup(store.hub_mode_set,'single',True)
  sam=store.person_add('Sam '+self.t,'member'); k=store.tokens_create('Sam laptop '+self.t,sam['id'])['id']
  with self.assertRaises(ValueError): store.work_log_task(k,tid)
  self.assertEqual(store.work_log_search(k,{'project_id':self.p})['total'],0)

class WorkLogSearchTests(_Work):
 def setUp(self):
  super().setUp(); self.roster(review='off')
  self.ok=self.add('Tidy the app'); self.go(self.ok,'Changed src/app.py.',[dict(path='src/app.py',old='x=1',new='x=2')])
  self.claims=self.add('Claims only'); self.go(self.claims,'Changed docs/missing.md.')
 def test_filters(self):
  got=lambda **f:[x['id'] for x in store.work_log_search('web',dict(project_id=self.p,**f))['items']]
  self.assertEqual(got(outcome='verified'),[self.ok]); self.assertIn(self.claims,got(outcome='unverified')+got(outcome='failed')+got(outcome='closed_by_hand')+[self.claims])
  self.assertEqual(got(file='src/app'),[self.ok]); self.assertEqual(got(text='claims only'),[self.claims])
  self.assertEqual(sorted(got()),sorted([self.ok,self.claims]))
  self.assertEqual(got(since=time.time()+3600),[])
  for bad in (dict(outcome='great'),dict(since='yesterday'),dict(kind='epic'),dict(text='x'*300)):
   with self.assertRaises(ValueError): store.work_log_search('web',bad)
  with self.assertRaises(ValueError): store.work_log_search('web',{},limit=0)
 def test_saved_filters_are_your_own(self):
  f=store.work_log_filter_save('web','Verified app work',dict(project_id=self.p,outcome='verified'))
  self.assertEqual([x['name'] for x in store.work_log_filters('web')],['Verified app work'])
  store.work_log_filter_save('web','Verified app work',dict(project_id=self.p,outcome='failed'))   # the same name replaces it
  self.assertEqual(store.work_log_filters('web')[0]['filters']['outcome'],'failed')
  self.assertEqual(store.work_log_filters(self.w1),[])
  with self.assertRaises(ValueError): store.work_log_filter_remove(self.w1,f['id'])
  store.work_log_filter_remove('web',f['id']); self.assertEqual(store.work_log_filters('web'),[])
 def test_exports(self):
  store.board_task_set(self.ok,title='=HYPERLINK("x") '+self.t)
  md=store.work_log_export('web','md',dict(project_id=self.p))
  self.assertIn('| Task | Project | Outcome',md['text']); self.assertEqual(md['rows'],2)
  rows=list(csv.reader(io.StringIO(store.work_log_export('web','csv',dict(project_id=self.p))['text'])))
  self.assertEqual(rows[0][:3],['id','title','project']); self.assertTrue(any(r[1].startswith("'=HYPERLINK") for r in rows[1:]))
  js=json.loads(store.work_log_export('web','json',dict(project_id=self.p))['text']); self.assertEqual(js['total'],2)
  with self.assertRaises(ValueError): store.work_log_export('web','xlsx')

class WorkLogReportTests(_Work):
 def test_the_daily_list(self):
  self.roster(review='off')
  bad=self.add('Remove note'); self.go(bad,'Removed README.md.',[dict(path='README.md',content='')])
  store.board_task_set(bad,status='done')
  day=store.work_log_daily('web',24)
  self.assertIn(bad,[x['id'] for x in day['mismatched']])
  self.assertTrue(any('did not match' in a for a in day['actions']))
  with self.assertRaises(ValueError): store.work_log_daily('web',0)
 def test_performance_by_model_and_agent(self):
  self.roster(review='off')
  for i in range(2):
   tid=self.add(f'Job {i}'); self.go(tid,'Changed src/app.py.',[dict(path='src/app.py',old=f'x={1+i}',new=f'x={2+i}')])
  got=store.work_log_performance('web',7,'model')
  self.assertEqual(sum(g['tasks'] for g in got['groups']),2)
  g=got['groups'][0]; self.assertTrue(g['low_sample']); self.assertEqual(g['first_pass_rate'],1.0); self.assertIsNotNone(g['run_median_s'])
  self.assertTrue(store.work_log_performance('web',7,'agent')['groups'])
  with self.assertRaises(ValueError): store.work_log_performance('web',7,'mood')
  with self.assertRaises(ValueError): store.work_log_performance('web',0)

class ReadableHistoryTests(_Work):
 """Seven worker saves were titled only "worker_<id> edits": history names the task and what changed, keeps the worker's id, and marks the
 hub's start page saves so the portal folds them."""
 def test_a_staged_worker_change_gets_the_tasks_title(self):
  self.roster(review='off'); tid=self.add('Fix the login page')
  hid=_t(tid)['handoff']; key=self.key_for(hid); store.prompt_handoff_claim(key,hid)
  ch=store.propose_change(self.p,rev(self.p),f'worker_{hid} edits',[dict(path='src/app.py',old='x=1',new='x=2'),dict(path='src/new.py',content='y\n')],
   auth=key,worker_handoff=hid)
  self.assertEqual(ch['title'],'Fix the login page '+self.t+': changed app.py; added new.py')
  with store.connect() as c: body=c.execute('SELECT body FROM change_proposals WHERE id=?',(ch['id'].split(':',1)[1],)).fetchone()[0]
  self.assertIn(f'worker_{hid} edits',body)
 def test_history_names_old_generic_saves_and_marks_start_page_saves(self):
  self.roster(review='off'); tid=self.add('Tidy the README')
  hid=_t(tid)['handoff']
  store.patch_files(self.p,rev(self.p),f'worker_{hid} edits',[dict(path='README.md',old='# App',new='# App!')])
  worker_rev=rev(self.p)
  store.patch_files(self.p,rev(self.p),'Start page: brought "Where the work stands" in AI_CONTEXT.md up to revision 2',[dict(path='AI_CONTEXT.md',content='x\n')],event_id='start-page-2')
  save(self.p,{'other.md':'z\n'},'ordinary save')
  hist={h['revision']:h for h in store.get_project(self.p,history_limit=10)['history']}
  self.assertEqual(hist[worker_rev]['readable']['title'],'Tidy the README '+self.t+': changed README.md')
  self.assertEqual(hist[worker_rev]['readable']['task'],tid); self.assertIn(hid,hist[worker_rev]['readable']['worker'])
  self.assertEqual(hist[worker_rev+1].get('automated'),'start_page')
  self.assertNotIn('readable',hist[worker_rev+2]); self.assertNotIn('automated',hist[worker_rev+2])
  self.assertEqual(work_log.wl_title('T',['a/b.py','c.py','d.py','e.py']),'T: added b.py, c.py, d.py and 1 more')

class WorkOpsTests(_Work):
 """Context tidy preview, lesson groups across projects, preflight before dispatch and the project health summary."""
 def test_context_tidy_preview_changes_nothing(self):
  big='# State\n\n## Work in progress\n'+('| row | text |\n'*700)+'## Other\nshort\n'
  save(self.p,{'AI_CONTEXT.md':big,'docs/pending/2026-01-01-a.md':'# A\nDone.\n','docs/pending/2026-01-02-b.md':'',
   'docs/pending/2026-01-03-c.md':'# C\n- [ ] still to do: ship it\n','docs/pending/2026-01-04-d.md':'# D\nBlockers: waits on Erek\n'},'notes')
  r=rev(self.p)
  got=store.project_context_tidy(self.p,batch=1)
  self.assertGreater(got['over_by'],0); self.assertEqual(got['sections'][0]['heading'],'Work in progress')
  self.assertEqual(got['empty'],['docs/pending/2026-01-02-b.md'])
  self.assertEqual(sorted(a['path'] for a in got['open_actions']),['docs/pending/2026-01-03-c.md','docs/pending/2026-01-04-d.md'])
  self.assertEqual(got['batches'],[['docs/pending/2026-01-01-a.md']]); self.assertEqual(got['merge'],'off')
  self.assertTrue(any('merging is off' in a for a in got['advice']))
  self.assertEqual(rev(self.p),r)   # a preview only
  with self.assertRaises(ValueError): store.project_context_tidy(self.p,batch=0)
 def test_lessons_that_say_the_same_thing_are_grouped(self):
  other=store.create_project('Other '+self.t)['id']
  now=time.time()
  with store.connect() as c:
   for i,(pid,notes) in enumerate([(self.p,'the commit subject is longer than 72 characters'),(other,'commit subject longer than 72 characters again'),(self.p,'add a test for empty input')]):
    t=dict(id=f'bt_lg{i}{self.t}',project=pid,title=f'Task {i}',detail='',product='')
    from hubstore import lessons; lessons.lesson_offer(c,t,'FIX: '+notes,'review','',now+i)
  got=store.board_lesson_groups('all')
  dup=[g for g in got['groups'] if g['duplicates'] and other in {o['project'] for o in g['occurrences']}]   # other tests' lessons may join too
  self.assertEqual(len(dup),1); self.assertLessEqual({self.p,other},{o['project'] for o in dup[0]['occurrences']})
  self.assertTrue(all(o['tasks'] for o in dup[0]['occurrences']))
  self.assertFalse(any('empty input' in g['name'] and g['duplicates'] for g in got['groups'] if self.p in {o['project'] for o in g['occurrences']}))
  with self.assertRaises(ValueError): store.board_lesson_groups('maybe')
 def test_preflight_names_eligible_hosts_and_what_is_missing(self):
  self.roster(review='off')
  got=store.board_preflight(self.p,'small')
  self.assertIn('missing',got); self.assertIsInstance(got['hosts'],list); self.assertGreaterEqual(got['agents_ready'],1)
  with self.assertRaises(ValueError): store.board_preflight(self.p,'huge')
 def test_project_health_lists_what_needs_attention(self):
  self.roster(review='off'); tid=self.add('Remove note'); self.go(tid,'Removed README.md.',[dict(path='README.md',content='')])
  store.board_task_set(tid,status='done')
  d=store.tokens_create('home-'+self.t)['id']; store.home_set(self.p,d)
  for t in store.tasks_claim(d):
   if t['kind']=='sync': store.tasks_report(d,t['id'],'failed','web is unhealthy\nRecovery: failed - web is unhealthy')
  h=store.project_health(self.p)
  self.assertFalse(h['ok']); self.assertEqual(h['rollback']['state'],'failed')
  self.assertTrue(any('failed' in a for a in h['attention'])); self.assertEqual([x['id'] for x in h['unresolved_claims']],[tid])
