"""The tools board work needs (hub 1.87.0, changed in 1.98.0, hubstore/board_tools.py): the leader lists them with the tasks and they are added
to the project's list at once, so nothing waits for an OK on tools; Use tools (the board setting use_tools, on by default, and each item or
task's own choice) off gives the work no tools; lists that waited under 1.87.0 are granted; edit, the work prompt, project_tools_get (portal,
keys and the MCP tool) and removing a tool."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hubstore import board as _board
from hubstore import board_tools as _bt
from hubweb import operations
from hub_tests.board_cases import _Base, _clear as _board_clear, _t, _task
__all__=['BoardToolsTests']

def _clear():
 _board_clear()
 with store.connect() as c:
  for t in ('board_tools','project_tools','board_tools_use'): c.execute(f'DELETE FROM {t}')
  c.execute("DELETE FROM approval_decisions WHERE kind='tools'")

class _ToolsBase(_Base):
 def setUp(self):
  super().setUp(); _clear(); self.addCleanup(_clear)
  self.p=store.create_project('Tools '+self.t)['id']
 def leader(self,plan):
  store.board_settings_set(controller=dict(backend='api',base_url='https://api.example.com/v1',model='deepseek-chat',key='sk-test-'+'t'*30))
  calls=[]
  def post(url,body,headers,allow_local):
   calls.append(json.loads(body)); return 200,json.dumps({'choices':[{'message':{'content':json.dumps(plan)}}]})
  p=unittest.mock.patch.object(_board,'_board_post',side_effect=post); p.start(); self.addCleanup(p.stop)
  return calls
 def waiting(self): return [w for w in store.approvals_inbox()['waiting'] if w['kind']=='tools']
 def names(self,p=None): return sorted(x['name'] for x in store.project_tools_get('web',p or self.p)['tools'])

PLAN={'tasks':[{'title':'Write the parser'},{'title':'Test it','depends':[1]}],
 'tools':[{'kind':'command','name':'pytest','reason':'runs the tests'},{'kind':'command','name':'python3','reason':'runs the parser'},
  {'kind':'mcp','name':'ai-workspace','reason':'the hub'},{'kind':'network','name':'https://PyPI.org/','reason':'installs pytest'},
  {'kind':'credential','name':'github_token','reason':'opens the pull request'},{'kind':'command','name':'bash','reason':'scripts'},
  {'kind':'command','name':'*','reason':'everything'}]}

class BoardToolsTests(_ToolsBase):
 def test_the_tools_the_leader_names_are_added_at_once_and_nothing_waits(self):
  self.roster(review='off'); calls=self.leader(PLAN)
  self.assertTrue(store.board_settings()['use_tools'])
  item=store.board_task_add('A parser','Parse the logs.',project_id=self.p)
  store.board_tick()
  prompt=calls[0]['messages'][1]['content']
  self.assertIn('"tools"',prompt); self.assertIn('never a shell or a wildcard',prompt); self.assertIn('added to the project for its agents',prompt)
  self.assertNotIn('approves new tools',prompt)
  got=_t(item['id']); self.assertEqual(got['tools']['state'],'approved'); self.assertEqual(got['tools']['decided_by'],_bt.GRANTED_BY)
  names=[(x['kind'],x['name']) for x in got['tools']['tools']]
  self.assertEqual(names,[('command','pytest'),('command','python3'),('network','pypi.org'),('credential','GITHUB_TOKEN')])   # ai-workspace built in; bash and * refused
  events=' '.join(e['text'] for e in got['events']); self.assertIn('Left out of its tool list',events); self.assertIn('Tools added to the project for its agents',events)
  self.assertNotIn('Needs your OK on tools',events)
  self.assertEqual(self.waiting(),[])
  have=store.project_tools_get('web',self.p); self.assertEqual(self.names(),['GITHUB_TOKEN','pypi.org','pytest','python3'])
  self.assertEqual(have['tools'][0]['approved_by'],_bt.GRANTED_BY); self.assertEqual(have['builtin'],['ai-workspace'])
  kids=[x for x in store.board_list()['columns']['todo'] if x['product']==item['id']]; self.assertEqual(len(kids),2)
  store.board_tick(); first=min(kids,key=lambda k:k['created'])
  self.assertEqual(_t(first['id'])['status'],'underway')   # nothing waited for an OK
  _,prompt,_,_=_task(self.w1); self.assertIn('Tools for this work: ',prompt); self.assertIn('pytest (command)',prompt)
  self.assertTrue(_t(first['id'])['use_tools'])
 def test_a_later_item_that_needs_nothing_new_and_another_project(self):
  self.roster(review='off'); self.leader({'tasks':[{'title':'One'}],'tools':[{'kind':'command','name':'uv','reason':'deps'}]})
  a=store.board_task_add('First',project_id=self.p); store.board_tick()
  self.assertEqual(_t(a['id'])['tools']['state'],'approved')
  b=store.board_task_add('Second',project_id=self.p); store.board_tick()
  self.assertEqual(_t(b['id'])['tools']['state'],'nothing_new')
  other=store.create_project('Other '+self.t)['id']   # the list is per project
  d=store.board_task_add('Elsewhere',project_id=other); store.board_tick()
  self.assertEqual(_t(d['id'])['tools']['state'],'approved'); self.assertEqual(self.names(other),['uv'])
 def test_use_tools_off_for_the_board_gives_no_tools(self):
  self.roster(review='off'); store.board_settings_set(use_tools=False); self.assertFalse(store.board_settings()['use_tools'])
  self.addCleanup(store.board_settings_set,use_tools=True)
  self.leader({'tasks':[{'title':'Only one'}],'tools':[{'kind':'command','name':'deno','reason':'run'}]})
  item=store.board_task_add('Script',project_id=self.p); store.board_tick(); store.board_tick()
  got=_t(item['id']); self.assertEqual((got['tools']['state'],got['status']),('not_used','underway')); self.assertFalse(got['use_tools'])
  self.assertEqual(self.names(),[]); self.assertEqual(self.waiting(),[])
  _,prompt,_,_=_task(self.w1); self.assertIn('Use tools is off for this work',prompt); self.assertNotIn('Tools for this work',prompt)
  with self.assertRaisesRegex(ValueError,'use_tools'): store.board_settings_set(use_tools='yes')
  with self.assertRaisesRegex(ValueError,'ask_tools'): store.board_settings_set(ask_tools='yes')   # still accepted as before, and does nothing
 def test_use_tools_for_one_item_or_task(self):
  self.roster(review='off'); self.leader({'tasks':[{'title':'Only one'}],'tools':[{'kind':'command','name':'deno','reason':'run'}]})
  item=store.board_task_add('Script',project_id=self.p,use_tools=False); store.board_tick()
  self.assertEqual(_t(item['id'])['tools']['state'],'not_used'); self.assertEqual(self.names(),[])
  t=store.board_add(self.w1,'Lint it','',project_id=self.p,kind='task',tools=[{'kind':'command','name':'ruff','reason':'lint'}],use_tools=False)
  self.assertEqual(t['tools']['state'],'not_used'); self.assertFalse(_t(t['id'])['use_tools'])
  store.board_task_set(t['id'],use_tools=True); self.assertTrue(_t(t['id'])['use_tools'])
  self.assertIn('Uses tools',' '.join(e['text'] for e in _t(t['id'])['events']))
  got=store.board_tools_edit(t['id'],[{'kind':'command','name':'ruff','reason':'lint'}]); self.assertEqual(got['state'],'approved')
  self.assertEqual(self.names(),['ruff'])
  with self.assertRaisesRegex(ValueError,'use_tools'): store.board_task_set(t['id'],use_tools='no')
 def test_edit_adds_and_refuses_bad_tools(self):
  t=store.board_task_add('Build it',project_id=self.p,kind='task',tools=[{'kind':'command','name':'make','reason':'build'}])
  self.assertEqual(_t(t['id'])['tools']['state'],'approved')
  got=store.board_tools_edit(t['id'],[{'kind':'command','name':'make'},{'kind':'network','name':'pypi.org'}])
  self.assertEqual(([x['name'] for x in got['tools']],got['state']),(['make','pypi.org'],'approved'))
  self.assertEqual(self.names(),['make','pypi.org'])
  for bad,msg in (([{'kind':'command','name':'sh'}],'run anything'),([{'kind':'command','name':'py*'}],'program name'),([{'kind':'robot','name':'x'}],'kind'),
   ([{'kind':'credential','name':'A=B'}],'environment variable'),([{'kind':'network','name':'a.com/x'}],'host'),('pytest','list')):
   with self.assertRaisesRegex(ValueError,msg,msg=bad): store.board_tools_edit(t['id'],bad)
  with self.assertRaisesRegex(ValueError,'for kind task'): store.board_task_add('An item',tools=[{'kind':'command','name':'ruff'}])
 def test_lists_that_waited_under_1_87_are_granted(self):
  t=store.board_task_add('Old one',project_id=self.p,kind='task')
  with store.connect() as c:
   c.execute("INSERT OR REPLACE INTO board_tools(task,project,tools,state,asked_by,at) VALUES(?,?,?,?,?,?)",
    (t['id'],self.p,json.dumps([{'kind':'command','name':'cargo','reason':'build','new':True}]),'needs_ok','The leader',time.time()))
  self.assertEqual(_bt.tools_grant_waiting(),1)
  self.assertEqual(_t(t['id'])['tools']['state'],'approved'); self.assertEqual(self.names(),['cargo']); self.assertEqual(self.waiting(),[])
  self.assertEqual(_bt.tools_grant_waiting(),0)
 def test_no_tools_named_changes_nothing(self):
  self.roster(review='off'); self.leader({'tasks':[{'title':'Plain'}]})
  item=store.board_task_add('Plain work',project_id=self.p); store.board_tick(); store.board_tick()
  got=_t(item['id']); self.assertIsNone(got['tools']); self.assertEqual(got['status'],'underway')
  _,prompt,_,_=_task(self.w1); self.assertNotIn('Tools for this work',prompt)
 def test_removal_clears_its_list_and_its_choice(self):
  t=store.board_task_add('Seed',project_id=self.p,kind='task',tools=[{'kind':'command','name':'make'}],use_tools=False)
  store.board_task_set(t['id'],status='cancelled'); store.board_task_remove(t['id'])
  with store.connect() as c:
   self.assertIsNone(c.execute('SELECT 1 FROM board_tools WHERE task=?',(t['id'],)).fetchone())
   self.assertIsNone(c.execute('SELECT 1 FROM board_tools_use WHERE task=?',(t['id'],)).fetchone())
 def test_project_tools_get_for_keys_and_removing_a_tool(self):
  store.board_task_add('Seed',project_id=self.p,kind='task',tools=[{'kind':'mcp','name':'github','reason':'pull requests'}])
  got=store.project_tools_get(self.w1,self.p); self.assertEqual([(x['kind'],x['name']) for x in got['tools']],[('mcp','github')])
  self.assertEqual({h['agent'] for h in got['harness']},{'claude','codex','opencode','other','network'})
  with self.assertRaisesRegex(ValueError,'Project not found'): store.project_tools_get(self.w1,'nope')
  rk=store.tokens_create('restricted '+self.t)['id']; store.access_grant(store.create_project('Elsewhere '+self.t)['id'],rk); store.device_restrict(rk)
  with self.assertRaisesRegex(ValueError,'Project not found'): store.project_tools_get(rk,self.p)
  self.assertEqual(store.project_tools_remove(self.p,'mcp','github')['tools'],[])
  with self.assertRaisesRegex(ValueError,'not on the project'): store.project_tools_remove(self.p,'mcp','github')
 def test_the_operations_and_the_mcp_tool(self):
  self.assertIn('board_tools_edit',operations.ADMIN); self.assertIn('project_tools_remove',operations.ADMIN)
  self.assertIn('project_tools_get',operations.DEVICE); self.assertNotIn('board_tools_edit',operations.UNAUDITED)
  self.assertIn('project_tools_get',store.READ_OPS); from hubstore import approvals; self.assertIn('tools',approvals.KINDS)
  import inspect
  from hubweb import mcp_board
  self.assertEqual(mcp_board.project_tools_get.__doc__,store.project_tools_get.__doc__)
  self.assertIn('use_tools',inspect.signature(mcp_board.board_add).parameters)
  self.assertIn('use_tools',inspect.signature(store.board_add).parameters)
