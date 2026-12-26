"""Hub 1.312.6: what the second test drive found in projects, files and the Board (docs/pending/test-drive-two-r2board-2026-12-26.md). An Undo and what it undid are no work;
the exact words come first in the search; "Put back" counts only what is with an agent; a deploy says when it was; an older revision its own time; a fact its reader's day; the
style rules. portal_tests/test_drive_two_board_test.js does the pages, hub_tests/perf_cases.py the version in the addresses of what a page loads."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import datetime, os, re, shutil as _shutil, subprocess, time, unittest
from pathlib import Path
from unittest import mock
import store
from hubstore import real_work as rw, search_all as sa, work_log as wl, write_ups as wu
from hub_tests.people_tasks_cases import _Work, po
__all__=['UndoIsNoWorkTests','ExactWordsTests','PutBackWordsTests','WhenItWasTests','TestDriveTwoStyleTests','TestDriveTwoPageTests']
ROOT=Path(__file__).resolve().parents[1]
def _last(p): return next(x for x in store.list_projects() if x['id']==p)['last']
def _portal(p,summary,text,event='portal-files-',**kw):
 return store.patch_files(p,store.get_project(p,history=False)['revision'],summary,[dict(path='a.txt',content=text)],device='Portal',event_id=event+tag(),**kw)['revision']

class UndoIsNoWorkTests(unittest.TestCase):
 def setUp(self): self.p=store.create_project('Undo '+tag())['id']; save(self.p,{'a.txt':'1\n'},'Real work',next_steps='Test it')
 def work(self): return store.get_project(self.p,history=False).get('work')
 def test_an_undo_and_what_it_undid_are_passed_over(self):
  long='Moved '+'x'*330
  for title,undo in (('Removed run.log','Undo: Removed run.log'),(long,('Undo: '+long)[:300])):
   _portal(self.p,title,'2\n'); self.assertEqual(_last(self.p)['summary'][:20],title[:20])   # until it is undone it counts
   n=_portal(self.p,undo,'1\n'); w=self.work(); self.assertEqual((w['done']['text'],w['done']['revision'],w['next']['text']),('Real work',1,'Test it')); self.assertEqual((_last(self.p)['summary'],_last(self.p)['revision']),('Real work',1))
   self.assertIn('Latest save r1',store.brief_me(self.p,'')['brief']); self.assertEqual(store.project_state(self.p)['latest']['summary'],'Real work')
  self.assertEqual(store.get_project(self.p,revision=2,history=False)['checkpoint']['summary'],'Removed run.log'); self.assertEqual(real(self.p,2)['done']['text'],'Removed run.log')   # as of then it stood
  _portal(self.p,'Removed run.log','3\n'); self.assertEqual(_last(self.p)['summary'],'Removed run.log')   # done again: only as many as were undone are passed over
 def test_the_words_alone_undo_nothing(self):
  save(self.p,{'a.txt':'2\n'},'Tidy up'); save(self.p,{'a.txt':'3\n'},'Undo: Tidy up'); self.assertEqual(_last(self.p)['summary'],'Undo: Tidy up')   # an agent's own save, whatever it calls it
  _portal(self.p,'Undo: Tidy up','4\n'); self.assertEqual(_last(self.p)['summary'],'Undo: Tidy up'); self.assertEqual(self.work()['done']['revision'],3)
def real(p,rev):
 with store.connect() as c: return rw.real_work(c,p,rev)

class ExactWordsTests(unittest.TestCase):
 def test_the_words_as_typed_come_before_long_texts_that_hold_their_letters(self):
  w='zq'+tag(); p=store.create_project('Words '+tag())['id']; now=time.time(); save(self_p:=p,{'a.txt':'1'},'Checked the layout',prompt=f'I looked at the {w} page on a phone and it was fine.')
  long=f'Take over the board\n\nThe version of this page has a sample. '+f'Phone numbers and {w} pages, versions and conditions. '*40
  with store.connect() as c:
   ids=[tag()+str(i) for i in range(8)]
   for i in ids: c.execute("INSERT INTO prompt_handoffs(id,from_device,from_pc,to_device,agent,prompt,status,created) VALUES(?,?,?,?,?,?,?,?)",(i,'web','','','',long,'done',now))
  self.addCleanup(self.drop,ids)
  got=store.search_everything(f'{w} page on a phone')['ranked']; self.assertEqual((got[0]['kind'],got[0]['hit']['project']),('notes',self_p)); self.assertGreaterEqual(len(got),9)   # they are still found
  self.assertIn(f'{w} page on a phone',got[0]['hit']['snippet'])
 def drop(self,ids):
  with store.connect() as c:
   for i in ids: c.execute('DELETE FROM prompt_handoffs WHERE id=?',(i,))
 def test_what_counts(self):
  self.assertEqual([sa._find_count('version on a page, on top',w) for w in ('on','a','page','vers')],[2,1,1,1]); self.assertEqual(sa._find_count('c++ and c',"c++"),1)
  self.assertEqual(sa._find_first('\n  First line \nsecond'),'First line'); self.assertEqual(sa._find_first(None),'')
  self.assertGreater(sa._rank('notes',['on','a','phone'],'x','it is on a phone'),sa._rank('notes',['on','a','phone'],'x','a phone and a version on it'))

class PutBackWordsTests(_Work):
 def test_work_that_went_nowhere_is_not_said_to_go_on(self):
  a_,b_,c_,d_,e_=[self.task(n) for n in 'ABCDE']; a=po.people_task_add('One',waits=[a_,b_,c_,d_,e_])['id']; po.people_task_done(a); store.board_task_set(b_,status='cancelled')
  with store.connect() as c:
   c.execute("UPDATE board_tasks SET status='underway' WHERE id=?",(c_,)); c.execute("UPDATE board_tasks SET status='done' WHERE id=?",(d_,)); c.execute("INSERT INTO board_paused(task,at,by) VALUES(?,?,'recipe flow')",(e_,time.time()))
  r=po.people_task_back(a); self.assertEqual((r['held'],r['gone_on']),(1,1))   # A waits again, C is with an agent; B is cancelled, D finished, and E waits in a flow

class WhenItWasTests(unittest.TestCase):
 def test_a_deploy_in_the_work_log_has_its_own_time(self):
  t=tag(); p=store.create_project('When '+t)['id']; d=store.tokens_create('home-'+t)['id']; store.home_set(p,d); save(p,{'a':'1'},'one')
  look=lambda rev: (lambda c: wl._deploy_of(c,p,[rev]))
  def of(rev):
   with store.connect() as c: return look(rev)(c)[0]
  self.assertEqual(of(1)['state'],'waiting'); self.assertAlmostEqual(of(1)['at'],time.time(),delta=60)
  for x in store.tasks_claim(d):
   if x['kind']=='sync': store.tasks_report(d,x['id'],'done','Pulled revision 0 -> 1\n')
  then=time.time()-6*3600
  with store.connect() as c: c.execute('UPDATE task_logs SET finished=? WHERE project=?',(then,p))
  save(p,{'a':'2'},'two')
  for x in store.tasks_claim(d):
   if x['kind']=='sync': store.tasks_report(d,x['id'],'done','Pulled revision 1 -> 2\n')
  self.assertEqual(of(1)['state'],'live'); self.assertAlmostEqual(of(1)['at'],then,delta=1); self.assertAlmostEqual(of(2)['at'],time.time(),delta=60)   # the first that brought it there, not the last
 def test_an_older_revision_says_when_it_was_saved(self):
  p=store.create_project('Older '+tag())['id']; save(p,{'a':'1'},'one'); save(p,{'a':'2'},'two')
  with store.connect() as c: c.execute('UPDATE checkpoints SET created=1000 WHERE project=? AND revision=1',(p,))
  self.assertEqual(store.get_project(p,revision=1,history=False)['selected_created'],1000); self.assertNotIn('selected_created',store.get_project(p,revision=2,history=False)); self.assertNotIn('selected_created',store.get_project(p,history=False))
 def test_a_day_in_the_facts_is_the_readers_day(self):
  from hubweb import write_ops as wo
  p=store.create_project('Day '+tag())['id']; save(p,{'a':'1'},'one'); at=datetime.datetime(2026,12,26,2,30,tzinfo=datetime.timezone.utc).timestamp()
  with store.connect() as c: c.execute('UPDATE checkpoints SET created=? WHERE project=?',(at,p))
  said=lambda **kw: next(f['text'] for f in wo.write_up_look(p,**kw)['facts'] if f['id']=='time'); self.assertIn('First saved on 2026-12-25',said(tz='America/Chicago')); self.assertIn('First saved on 2026-12-25',said(utc_offset=-360))
  self.assertIn('First saved on 2026-12-26',said())   # a page that does not say: as before, and nothing left over from the last one
  self.assertIn('2026-12-25',wo.write_up_text(p,'cv',['time'],form='sheet',tz='America/Chicago')['text'])
  with self.assertRaises(ValueError): wo.write_up_look(p,tz='../x')

class TestDriveTwoStyleTests(unittest.TestCase):
 def test_the_rules(self):
  css=(ROOT/'static'/'style.css').read_text('utf-8'); rules=re.findall(r'dialog\.wide>\.actions,dialog\.wide>form>\.actions\{([^}]*)\}',css); self.assertEqual(len(rules),2); self.assertIn('padding:var(--s3) var(--s6)',rules[0])   # also a narrow window's
  self.assertRegex(css,r'#pane-settings \.actions\+:is\(details,textarea,\.rows\)[^{]*\{margin-top:var\(--s3\)\}')
  self.assertRegex((ROOT/'static'/'index.html').read_text('utf-8'),r'<dialog id="memory-dialog" class="wide"[^>]*><form')

@unittest.skipUnless(_shutil.which('node'),'node is not installed')
class TestDriveTwoPageTests(unittest.TestCase):
 def test_the_pages(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'test_drive_two_board_test.js')],capture_output=True,text=True,timeout=120,env=dict(os.environ,TZ='UTC')); self.assertEqual(r.returncode,0,r.stdout+r.stderr); self.assertIn('test drive two, projects and board: ok',r.stdout)
