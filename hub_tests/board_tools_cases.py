"""The tools board work needs, approved per project (hub 1.87.0, hubstore/board_tools.py): the leader lists them with the tasks, new ones make the
item wait for a person's OK in the approvals inbox (kind tools) before any task goes out, an approved list is kept per project so later items
that need nothing new never ask, edit and decline, the ask_tools setting, the work prompt, project_tools_get (portal, keys and the MCP tool)
and, on a hub for more than one person, a project's maintainers deciding from their own page."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hubstore import board as _board
from hubstore import board_tools as _bt
from hubweb import operations
from hub_tests.board_cases import _Base, _answer, _clear as _board_clear, _t, _task
__all__=['BoardToolsTests','BoardToolsTeamTests']

def _clear():
 _board_clear()
 with store.connect() as c:
  for t in ('board_tools','project_tools'): c.execute(f'DELETE FROM {t}')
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

PLAN={'tasks':[{'title':'Write the parser'},{'title':'Test it','depends':[1]}],
 'tools':[{'kind':'command','name':'pytest','reason':'runs the tests'},{'kind':'command','name':'python3','reason':'runs the parser'},
  {'kind':'mcp','name':'ai-workspace','reason':'the hub'},{'kind':'network','name':'https://PyPI.org/','reason':'installs pytest'},
  {'kind':'credential','name':'github_token','reason':'opens the pull request'},{'kind':'command','name':'bash','reason':'scripts'},
  {'kind':'command','name':'*','reason':'everything'}]}

class BoardToolsTests(_ToolsBase):
 def test_the_leader_is_asked_for_tools_and_new_ones_wait_for_your_ok(self):
  self.roster(review='off'); calls=self.leader(PLAN)
  item=store.board_task_add('A parser','Parse the logs.',project_id=self.p)
  store.board_tick()
  self.assertIn('"tools"',calls[0]['messages'][1]['content']); self.assertIn('never a shell or a wildcard',calls[0]['messages'][1]['content'])
  got=_t(item['id']); self.assertEqual(got['tools']['state'],'needs_ok')
  names=[(x['kind'],x['name']) for x in got['tools']['tools']]
  self.assertEqual(names,[('command','pytest'),('command','python3'),('network','pypi.org'),('credential','GITHUB_TOKEN')])   # ai-workspace built in; bash and * refused
  self.assertTrue(next(x for x in got['tools']['tools'] if x['name']=='python3')['broad'])
  events=' '.join(e['text'] for e in got['events']); self.assertIn('Left out of its tool list',events); self.assertIn('Needs your OK on tools',events)
  kids=[x for x in store.board_list()['columns']['todo'] if x['product']==item['id']]; self.assertEqual(len(kids),2)
  store.board_tick()
  for k in kids: self.assertEqual((_t(k['id'])['status'],_t(k['id'])['note']),('todo',_bt.WAIT))   # nothing goes out before the OK
  [w]=self.waiting(); self.assertEqual(w['id'],'tools:'+item['id']); self.assertIn('4 new tools: pytest, python3, pypi.org, GITHUB_TOKEN',w['what'])
  self.assertEqual(w['project'],self.p); self.assertIn('A parser',w['asked_by']); self.assertTrue(any(h['agent']=='claude' for h in w['harness']))
  done=store.approval_approve(w['id']); self.assertEqual((done['decision'],done['state']),('approved','approved'))
  self.assertEqual(self.waiting(),[])
  have=store.project_tools_get('web',self.p); self.assertEqual(sorted(x['name'] for x in have['tools']),['GITHUB_TOKEN','pypi.org','pytest','python3'])
  self.assertEqual(have['tools'][0]['approved_by'],'You (portal)'); self.assertEqual(have['builtin'],['ai-workspace'])
  store.board_tick(); first=min(kids,key=lambda k:k['created'])
  self.assertEqual(_t(first['id'])['status'],'underway')
  _,prompt,_,_=_task(self.w1); self.assertIn('Tools approved for this work: ',prompt); self.assertIn('pytest (command)',prompt)
  decided=[d for d in store.approvals_inbox()['decided'] if d['kind']=='tools']; self.assertEqual(decided[0]['decision'],'approved')
 def test_a_later_item_that_needs_nothing_new_does_not_ask_and_a_new_tool_does(self):
  self.roster(review='off'); self.leader({'tasks':[{'title':'One'}],'tools':[{'kind':'command','name':'uv','reason':'deps'}]})
  a=store.board_task_add('First',project_id=self.p); store.board_tick(); store.approval_approve('tools:'+a['id'])
  b=store.board_task_add('Second',project_id=self.p); store.board_tick()
  self.assertEqual(_t(b['id'])['tools']['state'],'nothing_new'); self.assertEqual(self.waiting(),[])
  self.leader({'tasks':[{'title':'Three'}],'tools':[{'kind':'command','name':'uv'},{'kind':'command','name':'npm','reason':'the page'}]})
  c=store.board_task_add('Third',project_id=self.p); store.board_tick()
  [w]=self.waiting(); self.assertEqual([x['name'] for x in w['tools']],['npm']); self.assertEqual([x['name'] for x in w['already']],['uv'])
  other=store.create_project('Other '+self.t)['id']   # another project asks again: the list is per project
  d=store.board_task_add('Elsewhere',project_id=other); store.board_tick()
  self.assertEqual(sorted(w['id'] for w in self.waiting()),sorted(['tools:'+c['id'],'tools:'+d['id']]))
 def test_approving_one_item_lets_others_in_the_project_that_need_the_same_go_ahead(self):
  self.leader({'tasks':[{'title':'One'}],'tools':[{'kind':'command','name':'cargo','reason':'build'}]})
  a=store.board_task_add('A',project_id=self.p); b=store.board_task_add('B',project_id=self.p); store.board_tick()
  self.assertEqual(len(self.waiting()),2)
  store.approval_approve('tools:'+a['id']); self.assertEqual(self.waiting(),[])
  self.assertEqual(_t(b['id'])['tools']['state'],'approved'); self.assertIn('approved with another item',' '.join(e['text'] for e in _t(b['id'])['events']))
 def test_edit_then_decline(self):
  self.roster(review='off'); self.leader(PLAN)
  item=store.board_task_add('A parser',project_id=self.p); store.board_tick()
  got=store.board_tools_edit(item['id'],[{'kind':'command','name':'pytest','reason':'tests'},{'kind':'network','name':'pypi.org'}])
  self.assertEqual(([x['name'] for x in got['tools']],got['state']),(['pytest','pypi.org'],'needs_ok'))
  for bad,msg in (([{'kind':'command','name':'sh'}],'run anything'),([{'kind':'command','name':'py*'}],'program name'),([{'kind':'robot','name':'x'}],'kind'),
   ([{'kind':'credential','name':'A=B'}],'environment variable'),([{'kind':'network','name':'a.com/x'}],'host'),('pytest','list')):
   with self.assertRaisesRegex(ValueError,msg,msg=bad): store.board_tools_edit(item['id'],bad)
  done=store.approval_decline('tools:'+item['id']); self.assertEqual(done['decision'],'declined')
  self.assertEqual(store.project_tools_get('web',self.p)['tools'],[])
  with self.assertRaisesRegex(ValueError,'decided already'): store.board_tools_edit(item['id'],[])
  with self.assertRaisesRegex(ValueError,'decided already'): store.approval_approve('tools:'+item['id'])
  store.board_tick(); _,prompt,_,_=_task(self.w1)   # declined: its tasks go ahead without them, and the agent is told
  self.assertIn('These tools were not approved: pytest, pypi.org',prompt)
  self.assertIn('declined the new tools',' '.join(e['text'] for e in _t(item['id'])['events']))
 def test_an_edit_that_leaves_nothing_new_lets_it_go_ahead(self):
  store.board_task_add('Seed',project_id=self.p,kind='task',tools=[{'kind':'command','name':'make','reason':'build'}])
  store.approval_approve(self.waiting()[0]['id'])
  t=store.board_task_add('Build it',project_id=self.p,kind='task',tools=[{'kind':'command','name':'make'},{'kind':'command','name':'gcc'}])
  self.assertEqual(_t(t['id'])['tools']['state'],'needs_ok')
  got=store.board_tools_edit(t['id'],[{'kind':'command','name':'make'}]); self.assertEqual(got['state'],'nothing_new')
 def test_a_ready_task_can_name_its_tools_and_an_item_cannot(self):
  self.roster(review='off')
  t=store.board_add(self.w1,'Run the linter','',project_id=self.p,kind='task',tools=[{'kind':'command','name':'ruff','reason':'lint'}])
  self.assertEqual(t['tools']['state'],'needs_ok'); store.board_tick(); self.assertEqual(_t(t['id'])['status'],'todo')
  with self.assertRaisesRegex(ValueError,'for kind task'): store.board_task_add('An item',tools=[{'kind':'command','name':'ruff'}])
  store.approval_approve('tools:'+t['id']); store.board_tick(); self.assertEqual(_t(t['id'])['status'],'underway')
 def test_with_asking_off_nothing_waits_and_nothing_is_given(self):
  self.roster(review='off'); store.board_settings_set(ask_tools=False); self.assertFalse(store.board_settings()['ask_tools'])
  self.leader({'tasks':[{'title':'Only one'}],'tools':[{'kind':'command','name':'deno','reason':'run'}]})
  item=store.board_task_add('Script',project_id=self.p); store.board_tick(); store.board_tick()
  got=_t(item['id']); self.assertEqual((got['tools']['state'],got['status']),('not_asked','underway')); self.assertEqual(self.waiting(),[])
  self.assertEqual(store.project_tools_get('web',self.p)['tools'],[])
  _,prompt,_,_=_task(self.w1); self.assertIn('These tools were not approved: deno',prompt)
  with self.assertRaisesRegex(ValueError,'ask_tools'): store.board_settings_set(ask_tools='yes')
 def test_no_tools_named_changes_nothing(self):
  self.roster(review='off'); self.leader({'tasks':[{'title':'Plain'}]})
  item=store.board_task_add('Plain work',project_id=self.p); store.board_tick(); store.board_tick()
  got=_t(item['id']); self.assertIsNone(got['tools']); self.assertEqual(got['status'],'underway')
  _,prompt,_,_=_task(self.w1); self.assertNotIn('Tools approved',prompt)
 def test_a_cancelled_item_leaves_the_inbox_and_removal_clears_its_list(self):
  self.leader(PLAN); item=store.board_task_add('A parser',project_id=self.p); store.board_tick()
  self.assertEqual(len(self.waiting()),1)
  store.board_task_set(item['id'],status='cancelled'); self.assertEqual(self.waiting(),[])
  store.board_task_remove(item['id'])
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM board_tools WHERE task=?',(item['id'],)).fetchone())
 def test_project_tools_get_for_keys_and_removing_a_tool(self):
  store.board_task_add('Seed',project_id=self.p,kind='task',tools=[{'kind':'mcp','name':'github','reason':'pull requests'}])
  store.approval_approve(self.waiting()[0]['id'])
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
  import inspect; self.assertIn('approves new tools',inspect.getsource(_board._breakdown_prompt))
  from hubweb import mcp_board
  self.assertEqual(mcp_board.project_tools_get.__doc__,store.project_tools_get.__doc__)

class BoardToolsTeamTests(_ToolsBase):
 def setUp(self):
  super().setUp(); store.hub_mode_set('multi'); self.addCleanup(store.hub_mode_set,'single',confirm=True)
  self.mia=store.person_add('Mia '+self.t,'maintainer'); store.project_member_set(self.p,self.mia['id'],'maintainer')
  self.mk=store.tokens_create('mia laptop '+self.t,self.mia['id'])['id']
  store.teamwork_settings_set({'approvals_by':'maintainers'}); self.addCleanup(store.teamwork_settings_set,{'approvals_by':None})
 def test_a_maintainer_decides_the_tools_of_their_project_but_not_for_their_own_item(self):
  a=store.board_task_add('Owner task',project_id=self.p,kind='task',tools=[{'kind':'command','name':'cargo','reason':'build'}])
  mine=store.board_add(self.mk,'Mia task','',project_id=self.p,kind='task',tools=[{'kind':'command','name':'go','reason':'build'}])
  ids=[w['id'] for w in store.approvals_mine(self.mk)['waiting']]
  self.assertIn('tools:'+a['id'],ids); self.assertNotIn('tools:'+mine['id'],ids)
  store.approval_decide_mine(self.mk,'tools:'+a['id'],'approve')
  [x]=store.project_tools_get('web',self.p)['tools']; self.assertEqual((x['name'],x['approved_by']),('cargo',f'Mia {self.t} (maintainer)'))
  with self.assertRaisesRegex(ValueError,'not yours to decide'): store.approval_decide_mine(self.mk,'tools:'+mine['id'],'approve')
