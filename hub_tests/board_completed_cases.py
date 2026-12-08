"""Hub 1.89.0 (docs/agent-board.md, "Completed work and repeating jobs"): finished board work leaves the columns for the Completed page
(board_completed: everything, each task on its own, runs of repeating jobs, or a summary per project) a page at a time, and runs of repeating
jobs (README refreshes, dependency scans, anything added with repeating) wait in one Repeating jobs group instead of the columns."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hubweb import operations
from hub_tests.board_cases import _clear
__all__=['BoardCompletedTests']

def _finish(id,status='done'):
 store.board_task_set(id,status=status)

class BoardCompletedTests(unittest.TestCase):
 def setUp(self):
  _clear(); self.addCleanup(_clear); self.t=tag()
  self.p=store.create_project('Done board '+self.t)['id']
 def test_runs_of_repeating_jobs_leave_the_columns_for_their_group(self):
  plain=store.board_add('web','Ship the feature','',self.p,kind='task')
  readme=store.board_add('readme-refresh','Refresh the README','',self.p,kind='task')   # what hubstore/readme_refresh.py adds
  scan=store.board_add('web','Scan the dependencies','',self.p,kind='task',repeating='dependency-scan')
  other=store.board_add('web','Rotate the logs','',self.p,kind='task',repeating='log-rotate')
  b=store.board_list()
  seen={x['title'] for col in b['columns'].values() for x in col}
  self.assertEqual(seen,{'Ship the feature'})
  self.assertEqual({x['title'] for x in b['repeating']['open']},{'Refresh the README','Scan the dependencies','Rotate the logs'})
  jobs={j['job']:j for j in b['repeating']['jobs']}
  self.assertEqual(set(jobs),{'readme-refresh','dependency-scan','log-rotate'})
  self.assertEqual((jobs['dependency-scan']['label'],jobs['dependency-scan']['open']),('Dependency scans',1))
  self.assertEqual(jobs['log-rotate']['label'],'Log rotate')
  self.assertEqual(store.board_task_get('web',scan['id'])['job'],'dependency-scan')
  self.assertEqual(store.board_task_get('web',plain['id'])['job'],'')
  _finish(readme['id']); _finish(other['id'],'cancelled')
  b=store.board_list(); jobs={j['job']:j for j in b['repeating']['jobs']}
  self.assertEqual((jobs['readme-refresh']['open'],jobs['readme-refresh']['done'],jobs['readme-refresh']['last']['title']),(0,1,'Refresh the README'))
  self.assertEqual(jobs['log-rotate']['cancelled'],1)
  self.assertEqual(b['completed_total'],0)   # runs are not counted with the board's finished work
  with self.assertRaisesRegex(ValueError,'repeating'): store.board_add('web','Bad','',self.p,kind='task',repeating='Not A Job!')
  store.board_task_remove(scan['id'])
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM board_repeating WHERE task=?',(scan['id'],)).fetchone())
 def test_an_items_tasks_count_as_its_run(self):
  item=store.board_add('web','Weekly scan','',self.p,kind='product',repeating='dependency-scan')
  b=store.board_list()
  self.assertEqual([x['title'] for x in b['items']],[])
  self.assertEqual([j['open'] for j in b['repeating']['jobs'] if j['job']=='dependency-scan'],[1])
 def test_completed_pages_views_search_and_projects(self):
  q=store.create_project('Other done '+self.t)['id']
  ids=[]
  for i in range(5):
   t=store.board_add('web',f'Task {i} {self.t}','',self.p,kind='task'); ids.append(t['id']); _finish(t['id']); time.sleep(0.002)
  loose=store.board_add('web','No project 100% done_x','',kind='task'); _finish(loose['id'],'cancelled')
  there=store.board_add('web','Elsewhere done','',q,kind='task'); _finish(there['id'])
  run=store.board_add('readme-refresh','Refresh README','',self.p,kind='task'); _finish(run['id'])
  self.assertEqual(store.board_list()['completed_total'],7)
  page=store.board_completed(limit=3)
  self.assertEqual((page['total'],len(page['rows']),page['more']),(7,3,True))
  self.assertNotIn('Refresh README',[r['title'] for r in store.board_completed(limit=100)['rows']])
  rest=store.board_completed(offset=3,limit=3); self.assertEqual(len(rest['rows']),3); self.assertTrue(rest['more'])
  self.assertFalse(store.board_completed(offset=6,limit=3)['more'])
  self.assertEqual({r['id'] for r in store.board_completed(project_id=self.p,limit=100)['rows']},set(ids))
  self.assertEqual([r['title'] for r in store.board_completed(project_id=store.NO_PROJECT)['rows']],['No project 100% done_x'])
  self.assertEqual([r['title'] for r in store.board_completed(query='100%')['rows']],['No project 100% done_x'])   # % is a letter, not a wildcard
  self.assertEqual(store.board_completed(query='t%')['total'],0)
  self.assertEqual(store.board_completed(query='done_x')['total'],1); self.assertEqual(store.board_completed(query='e_x')['total'],1)
  self.assertEqual(store.board_completed(query='ex')['total'],0)   # _ is a letter too
  runs=store.board_completed(view='runs'); self.assertEqual([r['title'] for r in runs['rows']],['Refresh README'])
  self.assertEqual(store.board_completed(view='runs',job='dependency-scan')['total'],0)
  self.assertEqual(store.board_completed(view='runs',job='readme-refresh')['total'],1)
  row=store.board_completed(project_id=self.p,limit=1)['rows'][0]; self.assertTrue(row['project_name'].startswith('Done board'))
  groups={g['project_id']:g for g in store.board_completed(view='projects')['projects']}
  self.assertEqual((groups[self.p]['done'],groups[q]['done'],groups[store.NO_PROJECT]['cancelled']),(5,1,1))
  self.assertEqual(groups[store.NO_PROJECT]['name'],'No project')
  for bad in (dict(view='open'),dict(limit=0),dict(limit=101),dict(offset=-1),dict(job='Bad Job'),dict(limit=True)):
   with self.assertRaises(ValueError): store.board_completed(**bad)
 def test_tasks_view_lists_an_items_tasks_and_all_view_lists_the_item(self):
  item=store.board_task_add('Build the thing','',self.p,kind='product')
  with store.connect() as c:
   c.execute("UPDATE board_tasks SET status='done',finished=? WHERE id=?",(time.time(),item['id']))
   import secrets as _s; tid='t'+_s.token_hex(8)
   c.execute("INSERT INTO board_tasks(id,kind,product,title,detail,project,status,created,updated,finished,created_by) SELECT ?,'task',id,'Part one','',project,'done',created,updated,?,created_by FROM board_tasks WHERE id=?",(tid,time.time(),item['id']))
  self.assertEqual([r['title'] for r in store.board_completed()['rows']],['Build the thing'])
  tasks=store.board_completed(view='tasks')['rows']; self.assertEqual([r['title'] for r in tasks],['Part one'])
  self.assertEqual(tasks[0]['product_title'],'Build the thing')
 def test_the_rules_apply(self):
  self.assertIn('board_completed',operations.ADMIN); self.assertIn('board_completed',operations.DEVICE); self.assertIn('board_completed',operations.UNAUDITED)
  from hubstore import admins; self.assertTrue(admins.admin_may('auditor','board_completed'))
  self.assertEqual(store.action_of('board_completed'),'')
  t=store.board_add('web','Mine','',self.p,kind='task'); _finish(t['id'])
  other=store.create_project('Hidden '+self.t)['id']; h=store.board_add('web','Hidden work','',other,kind='task'); _finish(h['id'])
  lim=store.tokens_create('Limited done '+self.t)['id']; store.device_restrict(lim,True); store.access_grant(self.p,lim,True)
  seen=[r['title'] for r in store.board_completed(lim,limit=100)['rows']]
  self.assertIn('Mine',seen); self.assertNotIn('Hidden work',seen)
  self.assertNotIn(other,[g['project_id'] for g in store.board_completed(lim,view='projects')['projects']])
  self.assertEqual(store.board_list(lim)['completed_total'],1)
 def test_mcp_tool(self):
  from hubweb import mcp_board
  self.assertEqual(mcp_board.board_completed.__doc__,store.board_completed.__doc__)
  import inspect; self.assertIn('repeating',inspect.signature(mcp_board.board_add).parameters)
