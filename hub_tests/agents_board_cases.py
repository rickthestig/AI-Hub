"""Hub 1.323.0: what real agents running from the board ran into, the hub's side (docs/pending/agents-2026-12-26.md): the ordinary programs a task
nobody named tools for needs, claims read from ordinary words, a review's verdict, colour codes, a failed sign-in, a folder that waits for you, the
model a container worker says it ran with, a FIX that waits for the agent that did the work, and the hub's own runs in Agents now."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hubstore import agent_runs, board as _board, board_pickup, board_recovery as rc, board_tools as bt, board_tools_found as tf, board_verify as bv, task_routing, work_log
from hubstore.formats import no_colours
from hub_tests.board_cases import _Base, _answer, _listen, _t, _task
from hub_tests.board_tools_cases import _ToolsBase
__all__=['ToolsFoundTests','OrdinaryWordsTests','ReviewWordsTests','PlainReasonTests','FolderWaitsTests','SameAgentTests','HubRunsTests','AsksItsPersonTests','ClientAtWorkTests']
ESC=chr(27)

class ToolsFoundTests(_ToolsBase):
 def setUp(self):
  super().setUp(); self.clean(); self.addCleanup(self.clean); self.roster(review='off')
 def clean(self):
  with store.connect() as c: c.execute('DELETE FROM project_tools_off')
 def go(self,title='Count words',detail='',**kw):
  t=store.board_task_add(title,detail,project_id=self.p,kind='task',**kw); store.board_tick(); return _t(t['id'])
 def test_a_ready_task_gets_what_its_words_and_the_files_show(self):
  save(self.p,{'words.py':'x=1\n','tests/test_words.py':'import unittest\n','page/app.js':'1\n'},'start')
  t=self.go(detail='Run `ruff check .` too, and make it go. Never `docker run`, `bash x.sh` or `git push`.')
  self.assertEqual(self.names(),['node','python3','ruff']); self.assertEqual((t['status'],t['tools']['state']),('underway','approved'))
  self.assertEqual({x['approved_by'] for x in store.project_tools_get('web',self.p)['tools']},{tf.TF_BY})
  self.assertIn('the hub took them from its files and the task',' '.join(e['text'] for e in t['events']))
  _,prompt,_,_=_task(self.w1); self.assertIn('Tools for this work: ',prompt); self.assertIn('python3 (command)',prompt)
  store.board_task_set(t['id'],status='cancelled'); u=self.go('Again'); self.assertIsNone(u['tools'])   # the project has them: nothing to say
 def test_an_empty_project_gets_what_the_task_names(self):
  self.go(detail='Check it with python3 -m unittest discover -s tests.'); self.assertEqual(self.names(),['python3'])
 def test_not_what_a_person_took_off_until_they_want_it_again(self):
  save(self.p,{'a.py':'1','tests/test_a.py':'1'},'start'); t=self.go(); store.project_tools_remove(self.p,'command','python3')
  store.board_task_set(t['id'],status='cancelled'); u=self.go('Two'); self.assertEqual(self.names(),[])
  store.board_tools_edit(u['id'],[{'kind':'command','name':'python3'}]); self.assertEqual(self.names(),['python3'])
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM project_tools_off WHERE project=?',(self.p,)).fetchone())
 def test_use_tools_off_a_named_list_and_a_yes_that_is_missing(self):
  save(self.p,{'a.py':'1','tests/test_a.py':'1'},'start')
  t=self.go(use_tools=False); self.assertEqual((self.names(),t['tools']),([],None)); store.board_task_set(t['id'],status='cancelled')
  t=self.go('Lint',tools=[{'kind':'command','name':'ruff'}]); self.assertEqual(self.names(),['ruff']); store.board_task_set(t['id'],status='cancelled')   # somebody said what it needs
  t=store.board_task_add('Waits',project_id=self.p,kind='task')
  with store.connect() as c: c.execute('UPDATE board_tasks SET needs_yes=1 WHERE id=?',(t['id'],))
  store.board_tick(); self.assertEqual(self.names(),['ruff']); store.board_task_set(t['id'],approve=True); store.board_tick(); self.assertEqual(self.names(),['python3','ruff'])
 def test_words_from_outside_name_nothing(self):
  save(self.p,{'a.txt':'1'},'start')
  t=store.board_add('outside:od_x','Build','Run `npm test`',project_id=self.p,kind='task'); store.board_tick(); self.assertEqual((_t(t['id'])['status'],self.names()),('underway',[]))
  save(self.p,{'a.txt':'1','package.json':'{}'},'more'); store.board_task_set(t['id'],status='cancelled')
  store.board_add('outside:od_x','Build','Run `cargo test`',project_id=self.p,kind='task'); store.board_tick(); self.assertEqual(self.names(),['node','npm'])
 def test_a_plan_whose_leader_named_none_and_one_that_did(self):
  save(self.p,{'go.mod':'module x','m.go':'package x'},'start'); self.leader({'tasks':[{'title':'One'},{'title':'Two','depends':[1]}]})
  store.board_task_add('An item',project_id=self.p); store.board_tick(); self.assertEqual(self.names(),[]); store.board_tick(); self.assertEqual(self.names(),['go'])
 def test_a_leader_that_named_some_is_left_alone(self):
  save(self.p,{'go.mod':'module x'},'start'); self.leader({'tasks':[{'title':'One'},{'title':'Two'}],'tools':[{'kind':'command','name':'make','reason':'builds'}]})
  store.board_task_add('An item',project_id=self.p); store.board_tick(); store.board_tick(); self.assertEqual(self.names(),['make'])
 def test_a_review_gets_the_programs_of_files_that_came_with_the_work(self):
  store.board_settings_set(review='worker'); t=self.go('Write it'); self.assertEqual(self.names(),[])
  save(self.p,{'a.py':'1','tests/test_a.py':'1'},'work'); _answer(self.w1,'Done.'); store.board_tick()
  self.assertEqual((_t(t['id'])['stage'],self.names()),('review',['python3']))
  _,prompt,_,_=_task(self.w2); self.assertIn('That alone is no reason for FIX when the agent that did the work could not run it either',prompt)
 def test_which_words_are_commands(self):
  w=lambda x: sorted(tf.tf_words(x))
  for text,names in (('make it go and/or make tests pass',[]),('go test ./... then `make lint`',['go','make']),('Do not use `npm`; run node app.js',['node']),('$ x',[]),
    ('`cd a && CI=1 pytest -q | tail`',['pytest']),('```\n$ make test\nsudo ls\n```',['make']),('in python and node',[]),('`npx foo`, `pip install x`, `ssh host`, `kubectl get`',[])): self.assertEqual(w(text),names,text)
  for x in (*bt.SHELLS,'docker','podman','git','ssh','kubectl','npx','pip','uvx'): self.assertNotIn(x,tf.TF_PROGRAMS)
  self.assertEqual(sorted(tf.tf_files(['node_modules/a/package.json','x.py'])),[])

class OrdinaryWordsTests(_Base):
 def said(self,text,known=None): return [(g['kind'],g.get('op'),g.get('path') or g.get('n')) for g in bv.bv_claims(text,known)]
 def test_words_with_a_slash_and_verbs_far_off_claim_nothing(self):
  for text in ('It added only stdlib sys/pathlib imports.','The helper redirects stdout/stderr, which I added.','Removed the save/load round trip for corrupt/missing storage.','Added Node.js support.',
    'A `node -e` script requiring `./app.js` passes. 2 x 0.40 + 3 x 0.35 + 0.20 gives 2.05, and toggle, remove and total work.','You can delete notes.txt later.',
    'Changed paths (against /task/source at revision 1):','OpenCode claude/sonnet | source revision 1','I read the project at revision 4, which is now the latest.','My patch was made against revision 3.'):
   self.assertEqual(self.said(text),[],text)
 def test_what_is_said_of_a_file_is_still_a_claim(self):
  F='file'
  for text,want in (('app.js was changed.',[(F,'changed','app.js')]),('index.html, app.js updated',[(F,'changed','index.html'),(F,'changed','app.js')]),('Updated `./app.js`',[(F,'changed','app.js')]),
    ('`app.js`: removed the old toggle',[(F,'changed','app.js')]),('`old.js` (removed)',[(F,'removed','old.js')]),('Removed the toggle from app.js',[(F,'changed','app.js')]),
    ('Removed `add-in.js` and `b.js`',[(F,'removed','add-in.js'),(F,'removed','b.js')]),('Removed deploy/Dockerfile',[(F,'removed','deploy/Dockerfile')]),
    ('Saved as revision 5.',[('revision',None,5)]),('The work was committed as r12',[('revision',None,12)]),('Saved to the hub as revision 41',[('revision',None,41)])): self.assertEqual(self.said(text),want,text)
  self.assertEqual(self.said('Removed bin/run',lambda p:p=='bin/run'),[(F,'removed','bin/run')])
 def test_only_the_workers_own_part_is_checked(self):
  head='OpenCode {} | source revision 1\n'; text=('Staged change:a1 for approval.\nOpenCode worker_6 from revision 1\nIndependent review (advisory)\n'+head.format('claude/sonnet')+'The patch removed app.js.\n'
   +head.format('deeprelay/deepseek-v4.1-flash')+'Worker report (unverified)\nAdded words.py')
  self.assertEqual(self.said(bv.bv_own_part(text)),[('file','added','words.py')]); self.assertEqual(bv.bv_worker_model(text),'deeprelay/deepseek-v4.1-flash')
  for odd in ('Staged by hand. Removed app.js','Independent review (advisory)\nx','Staged change:a1 for approval.\nIndependent review (advisory)\nremoved a.js\n'+head.format('a/b')+'x',''): self.assertEqual(bv.bv_own_part(odd),odd)
 def test_a_file_the_project_has_counts_without_an_ending(self):
  self.roster(review='off'); p=store.create_project('Words '+self.t)['id']; save(p,{'bin/run':'1\n','a.txt':'1\n'},'start')
  t=store.board_task_add('Tidy','',project_id=p,kind='task'); store.board_tick(); hid=_t(t['id'])['handoff']; store.prompt_handoff_claim(self.w1,hid)
  store.patch_files(p,1,'edit',[dict(path='a.txt',content='2\n')],event_id='task-'+hid); store.prompt_handoff_reply(self.w1,hid,'Removed bin/run and the save/load round trip. Changed a.txt'); store.board_tick()
  v=_t(t['id'])['verified']; self.assertEqual([f['claim'] for f in v['findings'] if f['state']=='mismatch'],['removed bin/run']); self.assertEqual(len(v['findings']),2)

class ReviewWordsTests(_Base):
 def test_the_first_words_of_a_fix_are_whole(self):
  for text,want in (('FIX: `report.txt` should not exist',('fix','`report.txt` should not exist')),('**FIX:** the thing',('fix','the thing')),('`FIX`: x',('fix','x')),('**FIX:**`a.txt` x',('fix','`a.txt` x')),
    ('FIX: .env is there',('fix','.env is there')),('**PASS**',('pass','')),('PASS.',('pass','')),('FIX:\n1: a',('fix','1: a'))): self.assertEqual(_board._verdict(text),want,text)
 def reviewed(self,reply):
  self.roster(review='leader'); now=time.time()
  with store.connect() as c:
   for i,(id,kind,product) in enumerate((('it','product',''),('k1','task','it'),('k2','task','it'))):
    c.execute("INSERT INTO board_tasks(id,kind,product,title,status,stage,result,created,updated) VALUES(?,?,?,?,?,?,'x',?,?)",(id+self.t,kind,product and product+self.t,id,'underway' if kind=='product' else 'review','review' if kind=='product' else 'batch',now+i,now))
   _board._item_reviewed(c,_board._row(c,'it'+self.t),reply,'Rev',now,_board._settings(c),True)
  return ' '.join(e['text'] for e in _t('it'+self.t)['events'])
 def test_the_rest_accepted_only_where_there_is_a_rest(self):
  self.assertTrue(self.reviewed('FIX:\n1: a\n2: b').endswith('FIX for task 1, 2'))
 def test_and_said_where_there_is(self): self.assertIn('FIX for task 2, the rest accepted',self.reviewed('FIX:\n2: b'))

class PlainReasonTests(_Base):
 def test_colour_codes_go_and_a_refused_sign_in_is_named(self):
  self.roster(review='off'); t=store.board_task_add('Colours','',kind='task'); store.board_tick(); hid=_t(t['id'])['handoff']; store.prompt_handoff_claim(self.w1,hid)
  store.prompt_handoff_report(self.w1,hid,'running',f'{ESC}[1mbusy{ESC}[0m'); self.assertEqual(store.prompt_handoff_get('web',hid)['detail'],'busy')
  store.prompt_handoff_reply(self.w1,hid,f'OpenCode ended with status 1: {ESC}[0m{ESC}[91m{ESC}[1mError: {ESC}[0mMissing or malformed Authorization header',failed=True); store.board_tick()
  g=_t(t['id']); said=json.dumps(g); self.assertNotIn('[0m',said); self.assertNotIn('[91m',said); self.assertIn('Error: Missing or malformed',g['last_failure']['text'])
  self.assertIn('Failure cause: provider (its sign-in or key was refused)',' '.join(e['text'] for e in g['events'])); self.assertEqual(_board._sound(f'{ESC}]0;t{chr(7)}a{ESC}[2Kb'),'ab'); self.assertEqual(no_colours('[0m'),'[0m')
 def test_causes(self):
  for text,cause in (('Your access token could not be refreshed because your refresh token was revoked. Please log out and sign in again.','provider'),('HTTP 401','provider'),('Not logged in. Please run /login','provider'),
    ('2 failed: test_login says authentication failed','check'),('it went wrong','unknown')): self.assertEqual(rc.rc_classify(text),cause,text)
 def test_the_model_a_container_worker_ran_with_is_kept(self):
  self.roster(review='off'); p=store.create_project('Model '+self.t)['id']; e=store.board_agent_set(self.w2,'worker','opencode')['id']; store.board_agent_set(self.w1,'worker','opencode','deepseek flash free',id=self.e1,enabled=False)
  store.board_agent_set(self.w2,'worker','codex',id=self.e2,enabled=False)
  t=store.board_task_add('Run','',project_id=p,kind='task'); store.board_tick(); hid=_t(t['id'])['handoff']; self.assertEqual(_t(t['id'])['assignee'],e); store.prompt_handoff_claim(self.w2,hid)
  store.prompt_handoff_reply(self.w2,hid,'OpenCode deeprelay/deepseek-v4.1-flash | source revision 1\nDone.'); store.board_tick()
  [a]=work_log.work_log_task('web',t['id'])['attempts']; self.assertEqual((a['model'],a['provider']),('deeprelay/deepseek-v4.1-flash','deeprelay'))

class FolderWaitsTests(_Base):
 def test_it_says_that_it_waits_for_you_and_what_to_press(self):
  self.roster(review='off'); p=store.create_project('Folder '+self.t)['id']; t=store.board_task_add('Publish','',project_id=p,kind='task',repeating='publish-'+self.t); store.board_tick()
  _answer(self.w1,'NEED FOLDER: /srv/www/site | write | the web root'); store.board_tick(); store.board_tick()
  g=_t(t['id']); k=g['pickup']; self.assertEqual((g['status'],g['folder_ask'],k['phase'],k['label'],k['needs_you']),('todo',True,'needs_folder','Waits for your OK on a folder',True)); self.assertIn('press Allow or Decline',k['next'])
  [j]=[j for j in store.board_list()['repeating']['jobs'] if j['job']=='publish-'+self.t]; self.assertEqual((j['open'],j['needs_you']),(1,1))
  store.approval_decline('folder:'+g['folders'][0]['id']); g=_t(t['id']); self.assertEqual((g['folder_ask'],g['pickup']['phase'],g['pickup']['needs_you']),(False,'waiting',False))

class SameAgentTests(_Base):
 def fix(self):
  """A task worker one did, sent back while worker one has another task."""
  self.roster(review='off'); t=store.board_task_add('First','',kind='task')['id']; store.board_tick(); self.assertEqual(_t(t)['assignee'],self.e1); _answer(self.w1,'Did it.'); store.board_tick()
  self.other=store.board_task_add('Second','',kind='task')['id']; store.board_tick(); self.assertEqual(_t(self.other)['assignee'],self.e1); store.board_task_fix(t,'Again, with care'); store.board_tick(); return t
 def test_a_fix_waits_for_the_agent_that_did_it(self):
  t=self.fix(); g=_t(t); self.assertEqual(g['status'],'todo'); self.assertIn('which did this work and is busy',g['note'])
  _answer(self.w1,'Second done.'); store.board_tick(); store.board_tick(); g=_t(t); self.assertEqual((g['status'],g['assignee']),('underway',self.e1))
 def test_but_not_for_ever(self):
  t=self.fix()
  with store.connect() as c: c.execute('UPDATE board_tasks SET updated=? WHERE id=?',(time.time()-21*60,t))
  store.board_tick(); g=_t(t); self.assertEqual((g['status'],g['assignee']),('underway',self.e2))
 def test_nor_for_one_that_is_off_or_out_of_usage(self):
  t=self.fix(); store.usage_limit_hit(self.w1,'opencode',resets_at=time.time()+3600); store.board_tick(); self.assertEqual(_t(t)['assignee'],self.e2)
 def test_nor_one_switched_off(self):
  t=self.fix(); store.board_agent_set(self.w1,'worker','opencode','deepseek flash free',id=self.e1,enabled=False); store.board_tick(); self.assertEqual(_t(t)['assignee'],self.e2)
 def test_an_entry_for_any_computer_goes_back_to_the_same_one(self):
  self.roster(review='off'); t=store.board_task_add('Any','',kind='task')['id']; e=dict(id='ba_any',target='',agent='codex',model='',tier='worker',label='',enabled=1,max_parallel=1,projects='[]',created=0); now=time.time()
  with store.connect() as c:
   for h,dev in (('h1',self.w1),('h2',self.w2)): c.execute("INSERT INTO prompt_handoffs(id,from_device,from_pc,to_device,prompt,agent,created,status) VALUES(?,'web','',?,'x','codex',?,'answered')",(h+self.t,dev,now)); work_log.wl_attempt(c,t,h+self.t,'work','ba_any','x',now)
   c.execute("UPDATE board_tasks SET stage='fix',assignee='ba_any' WHERE id=?",(t,)); s=_board._settings(c); rx,o=_board._receivers(c,now)
   got,why=_board._same_agent(c,_board._row(c,t),'worker',[e],rx,o,{},{},s,now,[],dict(ranks={},uptimes={},tload={})); self.assertEqual((got['target'],got['id'],why),(self.w2,'ba_any',''))
   got,why=_board._same_agent(c,_board._row(c,t),'worker',[e],rx,o,{},{},s,now,['ba_any@'+self.w2],dict(ranks={},uptimes={},tload={})); self.assertEqual((got,why),(None,''))

class HubRunsTests(_Base):
 def rows(self): return {r['session']:r for r in store.agent_status_list() if r['client'] in (self.w1,self.w2,self.s)}
 def test_board_work_and_its_review_are_listed_while_they_run(self):
  self.roster(review='worker'); p=store.create_project('Runs '+self.t)['id']; t=store.board_task_add('Count the words','',project_id=p,kind='task')['id']; store.board_tick(); self.assertEqual(self.rows(),{})   # sent, not taken
  hid=_t(t)['handoff']; store.prompt_handoff_claim(self.w1,hid); [r]=self.rows().values()
  self.assertEqual((r['session'],r['client'],r['agent'],r['state'],r['task'],r['project'],r['board'],r['run'],r['stale'],r['locks']),('run:'+hid,self.w1,'opencode','working','Count the words',p,t,True,False,0))
  self.assertEqual({'computer','computer_name','client','client_label','agent','session','project','project_name','folder','state','task','updated','stale'}-set(r),set())
  store.prompt_handoff_live(self.w1,hid,'x',state='paused'); self.assertEqual(self.rows()['run:'+hid]['state'],'asking')
  store.prompt_handoff_reply(self.w1,hid,'Done.'); self.assertEqual(self.rows(),{}); store.board_tick(); hid=_t(t)['handoff']; store.prompt_handoff_claim(self.w2,hid); [r]=self.rows().values(); self.assertEqual(r['task'],'Reviews: Count the words')
 def test_one_that_reports_itself_is_listed_once(self):
  self.roster(review='off'); p=store.create_project('Once '+self.t)['id']; t=store.board_task_add('One','',project_id=p,kind='task')['id']; store.board_tick(); hid=_t(t)['handoff']; store.prompt_handoff_claim(self.w1,hid)
  store.agent_status_report(self.w1,'opencode','working','mine',project_id=p,task='One'); self.assertEqual(set(self.rows()),{'mine'})
  store.agent_status_report(self.w1,'opencode','stopped','mine'); self.assertEqual(set(self.rows()),{'mine','run:'+hid})   # that one ended, the run did not
  store.agent_status_report(self.w1,'claude','working','other',project_id=p,task='x'); self.assertIn('run:'+hid,self.rows())   # another agent's session is not it
 def test_a_quick_task_tells_its_kind_and_not_its_words(self):
  h=store.prompt_handoff_create(self.s,'My private question',self.w1,'codex')['id']; store.prompt_handoff_claim(self.w1,h); [r]=self.rows().values(); self.assertEqual((r['task'],r['agent'],r.get('board')),('A quick task','codex',None))
  with store.connect() as c: c.execute('UPDATE prompt_handoffs SET claimed=? WHERE id=?',(time.time()-3600,h))
  [r]=self.rows().values(); self.assertTrue(r['stale'])

class AsksItsPersonTests(unittest.TestCase):
 def test_a_computer_with_an_unanswered_question_comes_after_a_free_one(self):
  t='q'+tag(); a,b,x=(store.tokens_create(n+t)['id'] for n in 'ABX'); now=time.time(); send=lambda: store.prompt_handoff_create(x,'job','auto:'+t)
  for k in (a,b): store.routing_receiver_set(k,tags=[t],max_open=5)
  with store.connect() as c: c.executemany('INSERT INTO routing_seen VALUES(?,?) ON CONFLICT(device) DO UPDATE SET seen=excluded.seen',[(a,now+5),(b,now)])
  first=send(); self.assertEqual(first['route']['routed_to'],a); store.prompt_handoff_report(a,first['id'],'shown')
  with store.connect() as c: c.execute("INSERT INTO prompt_handoffs(id,from_device,from_pc,to_device,routed_to,prompt,agent,created,status) VALUES(?,?,'','route',?,'x','',?,'pending')",('o'+t,x,b,now)); c.execute("INSERT INTO prompt_handoffs(id,from_device,from_pc,to_device,routed_to,prompt,agent,created,status) VALUES(?,?,'','route',?,'x','',?,'pending')",('p'+t,x,b,now))
  self.assertEqual(send()['route']['routed_to'],b)   # though b has more open tasks

class ClientAtWorkTests(unittest.TestCase):
 def setUp(self):
  self.t='w'+tag(); now=time.time(); self.addCleanup(lambda: self.x('DELETE FROM tasks WHERE id=?','j'+self.t))
  self.a,self.b,self.sender=(store.tokens_create(n+self.t)['id'] for n in 'ABX')
  for k,ahead in ((self.a,5),(self.b,0)):
   store.agent_models_report(k,{'claude':dict(name='Claude Code',models=[],unattended=True,text=True)})
   self.x("UPDATE tokens SET info=?,fingerprint=? WHERE id=?",json.dumps(dict(client='aihub-1.100.0',hostname='one-'+self.t)),self.t*8,k)
   self.x('INSERT INTO routing_seen VALUES(?,?) ON CONFLICT(device) DO UPDATE SET seen=excluded.seen',k,now+ahead)
  self.x("INSERT INTO tasks(id,project,target,kind,name,status,created,created_by,claimed) VALUES(?,'',?,'sync','','running',?,'web',?)",'j'+self.t,self.a,now,now)
 def x(self,q,*a):
  with store.connect() as c: c.execute(q,a)
 def test_a_routed_task_goes_past_a_client_that_is_deploying(self):
  for k in (self.a,self.b): store.routing_receiver_set(k,tags=[self.t],max_open=5)
  send=lambda: store.prompt_handoff_create(self.sender,'job','auto:'+self.t)['route']['routed_to']
  self.assertEqual(send(),self.b); self.x('DELETE FROM tasks WHERE id=?','j'+self.t); self.assertEqual(send(),self.a)
 def test_a_text_run_goes_to_the_other_client_of_that_computer(self):
  from hubstore import text_runs
  pick=lambda: [w['device'] for w in self.writers(text_runs) if w['device'] in (self.a,self.b)]
  self.assertEqual(pick(),[self.b]); self.x('DELETE FROM tasks WHERE id=?','j'+self.t); self.assertEqual(pick(),[self.a])
 def test_a_client_that_never_takes_a_task_goes_last(self):   # its tasks are switched off, and an older client does not say so
  from hubstore import text_runs
  self.x('DELETE FROM tasks WHERE id=?','j'+self.t); pick=lambda: [w['device'] for w in self.writers(text_runs) if w['device'] in (self.a,self.b)]; self.assertEqual(pick(),[self.a])
  id=store.prompt_handoff_create(self.sender,'job',self.b)['id']; store.prompt_handoff_claim(self.b,id,lease=False); self.assertEqual(pick(),[self.b])
  for k in (self.a,self.b): store.routing_receiver_set(k,tags=[self.t],max_open=5)
  self.assertEqual(store.prompt_handoff_create(self.sender,'job','auto:'+self.t)['route']['routed_to'],self.b)
 def test_a_text_nobody_takes_moves_to_the_other_client(self):
  from hubstore import text_runs as tr
  self.x('DELETE FROM tasks WHERE id=?','j'+self.t); w=next(w for w in self.writers(tr) if w['device']==self.a)
  id=tr.text_run_start('','web','answer','Why?',w,[''])['id']; to=lambda: self.one('SELECT to_device FROM prompt_handoffs WHERE id=?',id); self.assertEqual(to(),self.a); self.addCleanup(tr.text_run_stop,id)
  store.prompt_handoffs_poll(self.a,taking=False); tr.text_run_result(id); self.assertEqual(to(),self.a,'not at once')
  self.x('UPDATE prompt_handoffs SET created=created-61 WHERE id=?',id); self.assertEqual(tr.text_run_result(id)['state'],'waiting'); self.assertEqual(to(),self.b); self.assertEqual([t['id'] for t in store.prompt_handoffs_poll(self.b)['waiting']],[id])
 def test_a_client_that_takes_nothing_is_sent_nothing(self):
  store.prompt_handoffs_poll(self.a,taking=False); self.assertIsNone(self.one('SELECT seen FROM routing_seen WHERE device=?',self.a))
  id=store.prompt_handoff_create(self.sender,'job',self.a)['id']; self.assertEqual(store.prompt_handoffs_poll(self.a,taking=False)['waiting'],[]); self.assertEqual([t['id'] for t in store.prompt_handoffs_poll(self.a)['waiting']],[id])
 def one(self,q,*a):
  with store.connect() as c: r=c.execute(q,a).fetchone()
  return r[0] if r else None
 def writers(self,tr):
  with store.connect() as c: return tr._writers(c,'','web',time.time())
