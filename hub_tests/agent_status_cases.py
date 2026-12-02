"""Live agent activity (hubstore/agent_status.py): clients report working / asking / stopped from their hooks, the portal lists it."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
from hub_tests.fixtures import client
import io
import store
from hubstore import agent_status
__all__=['AgentStatusTests','AgentStatusClientTests','HubStatusRaceTests','AgentStatusMcpTests']
class AgentStatusTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def key(self):
  k=store.tokens_create('status '+tag()); return k['id'],{'Authorization':'Bearer '+k['token']}
 def mine(self,device): return [r for r in store.agent_status_list() if r['client']==device]
 def test_report_keeps_task_through_stop_and_is_admin_only(self):
  device,auth=self.key(); p=store.create_project('Status '+tag())['id']
  rpc=lambda op,h=auth,**a: self.http.post('/api/rpc',json={'op':op,'args':a},headers=h)
  r=rpc('agent_status_report',agent='claude',state='working',session='s-1',project_id=p,folder='/home/x/proj',task='Fix   the\nlogin  page '+'x'*400)
  self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(rpc('agent_status_report',agent='claude',state='stopped',session='s-1').status_code,200)
  [row]=self.mine(device)
  self.assertEqual((row['state'],row['project'],row['folder'],row['stale']),('stopped',p,'proj',False))   # a folder name, never a path
  self.assertTrue(row['task'].startswith('Fix the login page x')); self.assertLessEqual(len(row['task']),201)   # kept through Stop, cut to 200
  self.assertEqual(row['project_name'][:7],'Status ')
  self.assertEqual(rpc('agent_status_list').status_code,400)   # prompts are private: a device key may not read the list
  self.assertEqual(rpc('agent_status_list',h=self.web).status_code,200)
  self.assertFalse(any(a['operation']=='agent_status_list' for a in store.audit_list()))   # the portal polls it: not audited
 def test_validation_stale_prune_and_read_only_keys(self):
  device,_=self.key()
  for bad in (dict(agent='claude',state='busy'),dict(agent='bad name',state='working'),dict(agent='claude',state='working',session='a b'),dict(agent='claude',state='working',project_id='../x')):
   with self.assertRaises(ValueError): store.agent_status_report(device,**bad)
  store.agent_status_report(device,'codex','asking','old')
  with store.connect() as c: c.execute("UPDATE agent_status SET updated=updated-3600 WHERE device=? AND session='old'",(device,))
  self.assertTrue(next(r for r in self.mine(device) if r['session']=='old')['stale'])
  for i in range(agent_status.KEEP+5): store.agent_status_report(device,'claude','working',f's{i}')
  self.assertEqual(len(self.mine(device)),agent_status.KEEP)
  store.key_policy(device,True,False); store.authorize(device,'agent_status_report',{})   # a read-only key still reports
  store.tokens_revoke(device); self.assertEqual(self.mine(device),[])   # rows go with their key
 def test_restricted_key_cannot_report_on_a_project_it_cannot_see(self):
  device,_=self.key(); p=store.create_project('Hidden '+tag())['id']; store.device_restrict(device,True)
  with self.assertRaises(store.Forbidden): store.authorize(device,'agent_status_report',{'project_id':p})
  store.authorize(device,'agent_status_report',{'project_id':''})
class AgentStatusClientTests(unittest.TestCase):
 """The client reports from its hooks, quietly, only in enrolled folders, and only on state changes for PostToolUse."""
 def setUp(self):
  self.root=Path(tempfile.mkdtemp()); (self.root/'.aihub').mkdir(); (self.root/'.aihub'/'state.json').write_text(json.dumps({'project':'proj-1','revision':0,'manifest':{}}))
  self.calls=[]
  def fake(op,**a):
   if op=='agent_status_report': self.calls.append((a['state'],a['session'],a['task']))
   return {}
  patcher=unittest.mock.patch.object(client,'api',side_effect=fake); patcher.start(); self.addCleanup(patcher.stop)
  for name in ('remember_folder','push'):
   p=unittest.mock.patch.object(client,name,lambda *a,**k: None); p.start(); self.addCleanup(p.stop)
 def test_claude_prompt_notify_tool_stop(self):
  base={'cwd':str(self.root),'session_id':'abc-1'}
  client.hook('claude-tool',base)   # no prompt reported yet in this session: nothing to correct
  client.hook('claude-prompt',{**base,'prompt':'Build the panel'})
  client.hook('claude-tool',base)   # already working: no call
  client.hook('claude-notify',{**base,'notification_type':'idle_prompt'})   # idle is not a question
  client.hook('claude-notify',{**base,'notification_type':'permission_prompt'})
  client.hook('claude-tool',base)   # approved: working again
  client.hook('claude',{**base,'last_assistant_message':'done'})
  client.hook('claude-prompt',{**base,'prompt':'<task-notification><task-id>b1</task-id></task-notification>'})   # a harness notice: keep the last task
  self.assertEqual(self.calls,[('working','abc-1','Build the panel'),('asking','abc-1',''),('working','abc-1',''),('stopped','abc-1',''),('working','abc-1','')])
 def test_quiet_when_the_hub_fails_or_folder_not_enrolled(self):
  with unittest.mock.patch.object(client,'api',side_effect=RuntimeError('offline')), unittest.mock.patch('sys.stdout',new=io.StringIO()) as out:
   client.hook('claude-prompt',{'cwd':str(self.root),'session_id':'x','prompt':'hi'})
  self.assertEqual(out.getvalue(),'')   # Claude would add hook stdout to the conversation
  client.hook('claude-prompt',{'cwd':tempfile.mkdtemp(),'session_id':'x','prompt':'hi'}); self.assertEqual(self.calls,[])
 def test_plugin_passes_session_and_agent(self):
  base={'cwd':str(self.root),'session_id':'codex-7','agent':'codex'}   # what the Agent Kit plugin sends for a Codex turn
  client.hook('claude-prompt',{**base,'prompt':'Plan it'}); client.hook('claude',{**base,'last_assistant_message':'ok'})
  client.hook('claude-prompt',{**base,'agent':'bad name!','prompt':'x'})   # an invalid name falls back to the hook's own
  self.assertEqual(self.calls,[('working','codex-7','Plan it'),('stopped','codex-7',''),('working','codex-7','x')])
  self.assertEqual(client.agent_of({'agent':'bad name!'},'claude'),'claude')
 def test_codex_and_opencode(self):
  client.hook('codex',{'cwd':str(self.root),'thread-id':'t-9','input-messages':['Do it'],'last-assistant-message':'ok'})
  client.hook('opencode-status',{'cwd':str(self.root),'session':'ses_1','state':'working','prompt':'Refactor'})
  client.hook('opencode-status',{'cwd':str(self.root),'session':'ses_1','state':'asking'})
  client.hook('opencode-status',{'cwd':str(self.root),'session':'ses_1','state':'asking'})   # unchanged: not resent
  self.assertEqual(self.calls,[('stopped','t-9','Do it'),('working','ses_1','Refactor'),('asking','ses_1','')])
class HubStatusRaceTests(unittest.TestCase):
 def test_hub_status_survives_the_wal_file_vanishing(self):
  """SQLite removes hub.sqlite3-wal when the last connection closes; hub_status must not fail if that happens between listing and stat."""
  real=Path.stat
  def gone(self,*a,**k):
   if self.name.endswith('-wal'): raise FileNotFoundError(self)
   return real(self,*a,**k)
  with unittest.mock.patch.object(Path,'stat',gone): self.assertGreater(store.hub_status()['db_bytes'],0)
  self.assertEqual(store.file_size(Path(tempfile.mkdtemp())/'missing'),0)
class AgentStatusMcpTests:
 """OAuth connectors (Claude Duet) have no client and may only use /mcp: they report through the agent_status tool, e.g. from mcp_tool hooks.
 Copied onto EndToEnd (live server) by test_hub.py."""
 def test_connector_reports_status_over_mcp(self):
  k=store.tokens_create('Connector: Claude Duet '+tag()); oc='oc_'+tag()+tag()
  with store.connect() as c: c.execute('UPDATE tokens SET id=? WHERE id=?',(oc,k['id']))   # what an approved connector key looks like
  h=self.mcp_headers(k['token'])
  listed=self.mcp(h,'tools/list').json()['result']['tools']
  tools={t['name']:t['inputSchema']['properties'] for t in listed}
  self.assertLessEqual({'state','task','session','folder','project_id','agent'},set(tools['agent_status']))
  doc=next(t['description'] for t in listed if t['name']=='agent_status')   # connector agents learn the check-in rules from the tool itself
  for rule in ('start work: state "working"','question or choice waiting on the user: state "asking"','only waits for the user to mark it done: state "stopped"',
   'exact same agent and session','coordinator that starts helper sessions','need not call it','`mcp_tool` hooks'): self.assertIn(rule,doc)
  r=self.call(h,'agent_status',state='working',task='Fix the docs  please',session='3f2a9c1e-0b1d-4e55-9a77-1c2d3e4f5a6b',folder='/home/user/repo')
  self.assertFalse(r.get('isError'),r)
  self.call(h,'agent_status',state='asking',session='3f2a9c1e-0b1d-4e55-9a77-1c2d3e4f5a6b')
  [row]=[x for x in store.agent_status_list() if x['client']==oc]
  self.assertEqual((row['state'],row['task'],row['folder'],row['computer'],row['agent']),('asking','Fix the docs please','repo','','claude'))
  self.assertTrue(self.call(h,'agent_status',state='busy').get('isError'))
