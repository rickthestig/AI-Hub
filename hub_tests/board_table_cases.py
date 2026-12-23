"""The board as a table (hub 1.244.0; hubstore/board_table.py, static/js/board-table.js, docs/agent-board.md): what a task's runs were reported to
cost, who may ask, and the page's side under node."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, shutil, subprocess, time, unittest
from pathlib import Path
import store
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['BoardFiguresTests','BoardFiguresRightsTests','BoardTablePageTests']
ROOT=Path(__file__).resolve().parents[1]

class BoardFiguresTests(unittest.TestCase):
 def setUp(self):
  single(); self.made=[]; self.addCleanup(self.clean)
 def clean(self):
  with store.connect() as c:
   for i in self.made:
    c.execute('DELETE FROM cl_reports WHERE attempt IN (SELECT id FROM cl_attempts WHERE task=?)',(i,))
    for t,col in (('cl_attempts','task'),('board_attempts','task'),('board_events','task'),('board_tasks','id')): c.execute(f'DELETE FROM {t} WHERE {col}=?',(i,))
 def task(self,title,**more):
  i=store.board_task_add(title,kind=more.pop('kind','task'))['id']; self.made.append(i)
  if more:
   with store.connect() as c: c.execute('UPDATE board_tasks SET '+','.join(k+'=?' for k in more)+' WHERE id=?',(*more.values(),i))
  return i
 def run_of(self,task,cost=None,tokens=0,unpriced=0):
  with store.connect() as c:
   n=c.execute("INSERT INTO board_attempts(task,handoff,stage,label,at) VALUES(?,'','work','x',?)",(task,time.time())).lastrowid
   c.execute("INSERT INTO cl_attempts(id,task,at,month,state,cost,unpriced,updated) VALUES(?,?,?,'2026-12','settled',?,?,?)",(n,task,time.time(),cost,unpriced,time.time()))
   if tokens: c.execute("INSERT INTO cl_reports(attempt,key,event,input,output,at,updated) VALUES(?,'k','e',?,?,?,?)",(n,tokens-1,1,time.time(),time.time()))
 def test_runs_cost_and_tokens_of_open_work_and_an_item_adds_up_its_tasks(self):
  item=self.task('Shop',kind='item'); a=self.task('One',product=item); b=self.task('Two',product=item,status='done'); alone=self.task('Alone'); never=self.task('Never'); over=self.task('Over',status='done')
  self.run_of(a,.25,1000); self.run_of(a); self.run_of(b,.5,500,40); self.run_of(alone); self.run_of(over,9)
  got=store.board_figures()['figures']
  self.assertEqual(got[a],dict(runs=2,known=1,cost=.25,unpriced=0,tokens=1000))
  self.assertEqual(got[item],dict(runs=3,known=2,cost=.75,unpriced=40,tokens=1500))   # its finished task too
  self.assertEqual(got[alone],dict(runs=1,known=0,cost=None,unpriced=0,tokens=None))   # a cost nobody reported is not a zero
  for i in (never,b,over): self.assertNotIn(i,got)
  json.dumps(got)

class BoardFiguresRightsTests(AdminBase):
 def test_it_is_a_read_of_the_portal_for_the_roles_that_read_the_board(self):
  from hubweb import operations as ops
  self.assertIn('board_figures',ops.UNAUDITED); self.assertNotIn('board_figures',ops.OPS); self.assertNotIn('board_figures',ops.DEVICE)
  aud,_=self.make_admin('bt-aud-'+self.t,'auditor'); ppl,_=self.make_admin('bt-ppl-'+self.t,'people'); own,_=self.make_admin('bt-own-'+self.t,'owner'); plain=self.session('bt-pla-'+self.t)
  self.assertEqual([self.me(t,'board_figures').status_code for t in (aud,own,ppl,plain)],[200,200,403,400])

class BoardTablePageTests(unittest.TestCase):
 def test_the_script_is_on_the_portal_page_and_asks_only_for_what_exists(self):
  page=(ROOT/'static/index.html').read_text('utf-8'); at=[page.index('static/js/'+n) for n in ('board-views.js','board-filter.js','board-table.js','task-panel.js','route.js')]; self.assertEqual(at,sorted(at))
  self.assertNotIn('innerHTML=',(ROOT/'static/js/board-table.js').read_text('utf-8'))
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_portal_side(self):
  p=subprocess.run(['node',str(ROOT/'portal_tests'/'board_table_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(p.returncode,0,p.stderr[-3000:]+p.stdout[-1000:])
