"""Hub 1.258.1: runs that keep their time in the week and the calendar feed while one is due (hubstore/week.py), the cost ledger's tasks by name, and faults
found by looking at the live hub. portal_tests/look_three_test.js does the pages."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import os, re, shutil as _shutil, subprocess, time, unittest
from pathlib import Path
import store
from hubstore import cost_ledger as cl, routines, week
from hub_tests.board_cases import _t
from hub_tests.flows_cases import _Flows, _sql
from hub_tests.worklog_p1_cases import _Work
__all__=['LookThreeWeekTests','LookThreeLedgerTests','LookThreePageTests','LookThreeStyleTests']
ROOT=Path(__file__).resolve().parents[1]

class LookThreeWeekTests(_Flows):
 def later(self,id,after=0):
  """The planned times of one thing over the next days, as whole seconds, seen after more seconds have passed."""
  real=time.time
  with unittest.mock.patch.object(week.time,'time',lambda:real()+after): return [int(t) for d in store.week_runs(tz='UTC',days=5)['days'] for i in d['items'] if i['id']==id for t in i['times']]
 def test_a_run_that_is_due_moves_no_later_one(self):
  """An interval was counted from the moment of the look while a run was due, so every later run stood somewhere else at each look."""
  r=store.routine_save(name='Often '+self.t,prompt='x',to=self.w1,schedule='every 6h',tz='UTC')['id']; self.ids.append(r); self.on(schedule='every 6h',tz='UTC'); due=time.time()-600
  with store.connect() as c:
   c.execute('UPDATE routines SET next_run=? WHERE id=?',(due,r)); c.execute('UPDATE flow_starts SET next_run=? WHERE routine=?',(due,self.rid))
   c.execute("INSERT INTO mt_schedules(id,project,name,check_name,hosts,schedule,tz,timeout,created,updated,by) VALUES(?,?,'T','tests',?,'every 6h','UTC',20,?,?,'')",('mt'+self.t,self.p,json.dumps([self.w1]),due,due))
  self.addCleanup(_sql,'DELETE FROM mt_schedules WHERE project=?',self.p); planned=[int(due+k*6*3600) for k in range(1,9)]
  for id,first in ((r,1),(self.rid,1),('mt'+self.t,0)):
   with self.subTest(id): self.assertEqual([self.later(id,s)[first:9][:8] for s in (0,2,61)],[planned]*3)
  self.assertEqual(self.later(r)[1],int(routines._next(('every',360),None,time.time(),due)))   # where the hub plans it once the due one went out
  self.assertAlmostEqual(next(i for i in store.upcoming_runs(48)['items'] if i['id']==self.rid)['at'],time.time(),delta=30)

class LookThreeLedgerTests(_Work):
 def test_an_attempt_names_its_task(self):
  self.roster(review='off'); tid=self.add('Paint the door '+self.t); [a]=store.cost_ledger(project=self.p)['attempts']
  self.assertEqual((a['task'],a['title'],a['label']),(tid,_t(tid)['title'],_sql('SELECT label FROM board_attempts WHERE task=?',tid)[0]['label'])); self.assertNotEqual(a['title'],a['label'])
  with store.connect() as c: c.execute("UPDATE cl_attempts SET month='2020-01',state='unknown',ended=1 WHERE task=?",(tid,))
  self.assertEqual([x['title'] for x in store.cost_ledger(project=self.p)['carried']['items']],[a['title']])
  with store.connect() as c: c.execute('DELETE FROM cl_attempts WHERE task=?',(tid,))

@unittest.skipUnless(_shutil.which('node'),'node is not installed')
class LookThreePageTests(unittest.TestCase):
 def test_the_pages(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'look_three_test.js')],capture_output=True,text=True,timeout=120,env=dict(os.environ,TZ='UTC')); self.assertEqual(r.returncode,0,r.stdout+r.stderr); self.assertIn('look three: ok',r.stdout)

class LookThreeStyleTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls): cls.css=re.sub(r'/\*.*?\*/','',(ROOT/'static'/'style.css').read_text('utf-8'),flags=re.S); cls.js={f:(ROOT/'static'/'js'/f).read_text('utf-8') for f in ('board.js','settings-page.js','deploy-targets.js')}
 def test_a_files_preview_stands_below_the_tabs(self): self.assertIn('#file-pane{top:64px}',self.css)
 def test_a_line_number_stays_whole(self):
  self.assertRegex(self.css,r'\.dl::before,\.dl::after\{[^}]*white-space:nowrap'); self.assertIn('.gv-diff .dl{grid-template-columns:4.6ch 4.6ch minmax(0,1fr)}.gv-diff .dl::before,.gv-diff .dl::after{padding-right:4px}',self.css)
 def test_buttons_of_a_panel_start_where_its_text_does(self):
  self.assertIn('.panel>.row-actions,.panel>div:not([class])>.row-actions{max-width:none;justify-content:flex-start}',self.css); self.assertRegex(self.js['deploy-targets.js'],r"bar=el\('div',undefined,'row-actions'\)[\s\S]{0,700}p\.append\(bar,body\)")
  self.assertRegex(self.js['board.js'],r"'actions start board-group-edit'\);\s*row\.append\(bField\('Add a project'"); self.assertRegex(self.js['board.js'],r"form=el\('div',undefined,'field-pair board-settings-grid'\),go=el\('div',undefined,'actions start'\);\s*form\.append\(bField\('Check'")
 def test_the_work_log_on_a_phone(self):
  self.assertRegex(self.css,r'\.wl-found\{padding:8px 0;border-top'); self.assertIn('.wl-found time,.wl-found .pill{white-space:nowrap}',self.css); self.assertIn("'row wl-found'",self.js['board.js'])
  self.assertEqual(re.findall(r'\.wl-(?:tools|bar) summary[^{}]*\{[^}]*min-height',self.css),[])   # a height of its own leaves the words at its top
 def test_words(self):
  self.assertIn('stays on the Board, under Sub agents.',self.js['settings-page.js']); self.assertNotRegex(store.maint_tests_inventory(store.create_project('Words '+tag())['id'])['how'],r'[()]')
