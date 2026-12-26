"""Hub 1.258.1: faults found by looking at the live hub (Board, a project, Connect devices, Settings). An agent on "any computer that has it" as the board
stores it, in Setup and routing; the newest client and the last contact of a computer; the model a computer reported in the Work Log; a rule tried
over the past without its text; names of lessons; the style rules. portal_tests/look_two_test.js does the pages."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, os, re, shutil as _shutil, subprocess, time, unittest, unittest.mock
from pathlib import Path
import store
from hubstore import board, lessons, setup_discovery as sd
from hub_tests.board_cases import _agents, _Base, _answer, _t
from hub_tests.teamwork_users_cases import single
from hub_tests.worklog_p1_cases import _Work
__all__=['LookTwoSetupTests','LookTwoWorkLogTests','LookTwoRuleTests','LookTwoLessonTests','LookTwoPageTests','LookTwoStyleTests']
ROOT=Path(__file__).resolve().parents[1]; DAY=86400
def _sql(q,*a):
 with store.connect() as c: c.execute(q,a)

class LookTwoSetupTests(_Base):
 def setUp(self):
  single(); super().setUp()
  # The page lists the 200 computers that were here last and counts the rest (machines_hidden; setup_discovery_cases.py tests that). In one process with
  # other classes, theirs were here later than ours, whose last contact these tests set to days ago.
  p=unittest.mock.patch.object(sd,'MAX_MACHINES',10**6); p.start(); self.addCleanup(p.stop)
 def machine(self,v,key): return next(m for m in v['machines'] if key in m['keys'])
 def test_an_agent_on_any_computer_is_ready_as_the_board_says(self):
  _agents(self.w1,opencode=[]); _agents(self.w2,codex=[]); _agents(self.s,claude=[]); e=store.board_agent_set(board.ANY,'worker','codex')['id']
  s=store.board_agent_set(board.ANY,'strong','claude')['id']; v=store.setup_discovery(); r={x['id']:x for x in v['roles']}
  self.assertEqual((r['simple']['winner']['id'],r['complex']['winner']['id']),(e,s)); self.assertIn(' on ',r['simple']['winner']['label'])
  self.assertEqual([x for x in r['simple']['skipped'] if 'key is gone' in x['skipped']],[]); self.assertEqual((v['agrees']['simple'],v['agrees']['complex']),(True,True))
  self.assertEqual(r['simple']['winner']['machine'],next(m['id'] for m in v['machines'] if self.w2 in m['keys']))
  store.board_agent_remove(e); store.board_agent_set(board.ANY,'worker','cursor'); why=store.setup_discovery()['roles'][1]
  self.assertNotIn('key is gone',json.dumps(why['skipped']))
 def test_a_computer_shows_the_client_that_was_here_last(self):
  now=time.time(); a,b=sorted((self.w1,self.w2))
  for k,client,ago in ((a,'aihub-1.40.1',6*DAY),(b,'aihub-1.92.0',DAY)): _sql('UPDATE tokens SET fingerprint=?,info=?,last_seen=? WHERE id=?','f0'+self.t*4,json.dumps(dict(client=client)),now-ago,k); _sql('DELETE FROM routing_seen WHERE device=?',k)
  m=self.machine(store.setup_discovery(),a); self.assertEqual(sorted(m['keys']),[a,b]); self.assertEqual(m['client'],'aihub-1.92.0')
  _sql('UPDATE tokens SET last_seen=? WHERE id=?',now-60,a); self.assertEqual(self.machine(store.setup_discovery(),a)['client'],'aihub-1.40.1')
 def test_a_computer_that_stopped_listening_was_seen_when_it_was_last_here(self):
  now=time.time(); _sql('UPDATE tokens SET last_seen=? WHERE id=?',now-DAY,self.w1); _sql('UPDATE routing_seen SET seen=? WHERE device=?',now-6*DAY,self.w1)
  m=self.machine(store.setup_discovery(),self.w1); self.assertFalse(m['listening']); self.assertAlmostEqual(m['seen_ago'],DAY,delta=60)

class LookTwoWorkLogTests(_Work):
 def work(self,title,asked,reported):
  tid=self.add(title); hid=_t(tid)['handoff']; key=self.key_for(hid); store.prompt_handoff_claim(key,hid); _sql('UPDATE prompt_handoffs SET model=? WHERE id=?',asked,hid)
  for i,(model,out) in enumerate(reported): store.usage_tokens_report(key,[dict(input=10,output=out,model=model,event=f'{hid}:{i}',handoff=hid,final=True)])
  store.prompt_handoff_reply(key,hid,'Done.'); store.board_tick(); return tid
 def test_the_model_a_computer_reported_counts_where_none_was_asked_for(self):
  self.roster(review='off'); a=self.work('One','',[('claude-haiku-9',5),('claude-opus-9',900)]); self.work('Two','Claude-Opus-9',[]); self.work('Three','claude-opus-9',[]); self.work('Four','',[])
  by=lambda what:{g['key']:g['tasks'] for g in store.work_log_performance('web',7,what)['groups']}
  self.assertEqual(by('model'),{'claude-opus-9':3,'(not recorded)':1}); self.assertEqual(by('provider'),{'claude':3,'(not recorded)':1})
  self.assertEqual({x['id']:x['models'] for x in store.work_log_search('web',dict(project_id=self.p,model='opus'))['items']}[a],['claude-opus-9']); self.assertEqual(store.work_log_task('web',a)['attempts'][0]['model'],'claude-opus-9')
  self.assertNotIn('low_sample',store.work_log_performance('web',7,'model')['note'])
 def test_one_model_in_two_spellings_is_named_once(self):
  from hubstore.work_log import _one_spelling
  self.assertEqual(sorted(_one_spelling({'Claude-Opus-5-5','claude-opus-5-5','Codex'}).values()),['Codex','claude-opus-5-5'])

class LookTwoRuleTests(unittest.TestCase):
 def test_when_it_would_have_run_does_not_hang_on_its_text(self):
  p=store.create_project('Try a rule '+tag())['id']; save(p,{'src/a.py':'1'},'one')
  for then in ('board','alert'): g=store.event_rule_history(p,when='saved',then=then,paths=['src/*'],text='',back=2); self.assertEqual(g['runs'],1); self.assertIn('revision 1',g['rows'][0]['what'].lower())
  with self.assertRaisesRegex(ValueError,'Write the text'): store.event_rule_save(p,when='saved',then='board',paths=['src/*'],text=' ')
  with self.assertRaisesRegex(ValueError,'Name the files'): store.event_rule_history(p,when='saved',then='board',paths=[],text='')

class LookTwoLessonTests(_Base):
 def test_a_name_has_no_marks_of_markdown(self):
  self.assertEqual(lessons._plain('**Bold** and `code` in src/**/*.py, `docs/x.md line 3'),'Bold and code in src/**/*.py, docs/x.md line 3')
  _sql('DELETE FROM meta WHERE key=?',lessons.LS_META); _sql('INSERT INTO meta(key,value) VALUES(?,?)',lessons.LS_META,json.dumps(dict(min_seen=1))); self.addCleanup(_sql,'DELETE FROM meta WHERE key=?',lessons.LS_META)   # offered at once, as before 1.263.0
  self.roster(); p=store.create_project('Lesson names '+self.t,'')['id']; store.board_task_add('Write the page','x',project_id=p,kind='task')
  store.board_tick(); _answer(self.w1,'Did it.'); store.board_tick(); _answer(self.w2,'FIX: **Say** what `docs/releases/1.0.0.md` is for'); store.board_tick()
  def mine(): return [o for o in store.board_lessons()['lessons'] if o['project']==p]
  [o]=mine(); self.addCleanup(_sql,'DELETE FROM board_lessons WHERE project=?',p); self.assertEqual(o['name'],'Lesson: Say what docs/releases/1.0.0.md is for'); self.assertIn('`docs/releases/1.0.0.md`',o['text'])
  _sql('UPDATE board_lessons SET name=? WHERE id=?','Lesson: Say `docs/rel…',o['id']); self.assertEqual(mine()[0]['name'],'Lesson: Say docs/rel…')   # one that was offered before
  if store.board_lessons()['settings']['min_seen']>1: _sql('UPDATE board_lessons SET seen=9 WHERE id=?',o['id'])
  self.assertEqual([i['name'] for i in store.approvals_inbox()['waiting'] if i['id']=='lesson:'+o['id']],['Lesson: Say docs/rel…'])

@unittest.skipUnless(_shutil.which('node'),'node is not installed')
class LookTwoPageTests(unittest.TestCase):
 def test_the_pages(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'look_two_test.js')],capture_output=True,text=True,timeout=120,env=dict(os.environ,TZ='UTC')); self.assertEqual(r.returncode,0,r.stdout+r.stderr); self.assertIn('look two: ok',r.stdout)

class LookTwoStyleTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls): cls.css=re.sub(r'/\*.*?\*/','',(ROOT/'static'/'style.css').read_text('utf-8'),flags=re.S); cls.index=(ROOT/'static'/'index.html').read_text('utf-8')
 def test_a_computers_buttons_stand_below_its_text_on_a_phone(self):
  self.assertRegex(self.css,r'@media \(max-width:760px\)\{\s*#tokens>\.token-row>\.row-settings\{padding-left:0\}\s*#tokens>\.token-row>\.row-actions\{max-width:100%;justify-content:flex-start\}')
 def test_a_lessons_facts_stand_below_its_name(self): self.assertIn('.lesson-row>strong,.lesson-row>small{display:block}',self.css)
 def test_buttons_do_not_touch(self): self.assertIn('.live-checks-form+.actions{margin-top:var(--s3)}',self.css); self.assertIn('.event-rule-new>.event-rule-form{padding-bottom:var(--s4)}',self.css)
 def test_a_review_keeps_its_line_breaks(self): self.assertRegex(self.css,r'\.board-review\{[^}]*white-space:pre-line')
 def test_the_page_says_what_waking_needs_and_what_a_rule_can_do(self):
  from hubstore.wake_up import WU_CLIENT
  self.assertIn('Both need the AI Hub client aihub-'+'.'.join(map(str,WU_CLIENT))+'.0 or newer',self.index); self.assertIn('run a routine, start a flow or send an alert',self.index)
