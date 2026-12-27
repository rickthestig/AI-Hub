"""Agent guardrails and the stop switch (hub 1.42.0, hubstore/guardrails.py): what each key may do and how fast, the hub and people defaults, a
person's rule on a multi-user hub, a key's own pause, the stop switch (pause and read-only), the audit trail entries, the MCP tool and the portal."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
import json
from unittest import mock
from hubstore import guardrails as gr
from hubweb import audit_web, operations
__all__=['GuardrailStoreTests','GuardrailServerTests']

def _rev(p): return store.get_project(p,history=False)['revision']
def _reset():
 store.agents_resume()
 for scope in ('keys','people'):
  with store.connect() as c: c.execute("DELETE FROM meta WHERE key='guardrails'")
 with store.connect() as c: c.execute('DELETE FROM guardrail_rules')
 gr.forget_counts()

class GuardrailStoreTests(unittest.TestCase):
 def setUp(self):
  _reset(); self.addCleanup(_reset)
  k=store.tokens_create('Guard key '+tag()); self.key=k['id']; self.token=k['token']
  self.p=store.create_project('Guard '+tag())['id']; save(self.p,{'a.txt':'a\n'})
 def put(self,text='b\n',auth=None):
  return store.checkpoint(self.p,_rev(self.p),'step',files={'a.txt':enc(text)},auth=self.key if auth is None else auth)
 def test_each_operation_needs_one_action_and_reads_need_none(self):
  for op,need in (('get_project',''),('read_file',''),('brief_me',''),('guardrails_mine',''),('tasks_claim',''),('checkpoint','save'),
                  ('patch_files','save'),('upload_part','save'),('blob_put','save'),('lock_files','save'),('scratchpad_post','save'),
                  ('task_create','deploy'),('home_claim','deploy'),('handoff_create','handoff'),('prompt_handoff_create','handoff'),
                  ('skill_publish','publish'),('some_new_write','save')):
   self.assertEqual(gr.action_of(op,{}),need,op)
  self.assertEqual(gr.action_of('memory_save',{'hub_wide':True}),'publish'); self.assertEqual(gr.action_of('memory_save',{'project_id':self.p}),'save')
 def test_every_operation_and_tool_is_classified(self):
  import server
  tools={t.name for t in __import__('asyncio').run(server.mcp.list_tools())}
  self.assertIn('guardrails_mine',tools)
  writes={'checkpoint','restore_revision','create_project','memory_save','memory_delete','patch_files','upload_part','lock_files','unlock_files',
          'lock_break','scratchpad_post','project_member_set','project_notes_merge','project_state_configure','skill_publish','handoff_to_device',
          'handoff_prompt','git_propose','board_add','propose_change','proposal_withdraw','suggest_keep','clash_withdraw','start_page_write','impact_use_set','impact_use_remove','impact_flag_set','impact_flag_board','plugin_data_save','plugin_data_remove'}   # 1.93.0: proposed changes; 1.96.0: kept clashes; 1.123.0: start pages; 1.124.0: impact map
  for name in tools-writes-gr.UNCOUNTED:   # what an MCP tool runs under another name is checked by store.authorize with the operation's name
   self.assertIn(name,store.READ_OPS|{'handoffs_waiting','handoff_result','handoff_take','handoff_reply','skill_follow','skill_used'},name)
  for op in set(operations.OPS)|set(operations.DEVICE):
   self.assertIn(gr.action_of(op,{}),('',)+gr.ACTIONS,op)
 def test_a_key_limited_to_some_actions_is_refused_the_rest(self):
  store.guardrail_key_set(self.key,{'actions':['save']})
  self.assertEqual(self.put()['revision'],2)
  with self.assertRaises(gr.GuardrailRefused) as e: store.authorize(self.key,'task_create',{'project_id':self.p})
  self.assertEqual(e.exception.guardrail,'action'); self.assertTrue(str(e.exception).startswith('Guardrail: this key may not run deploys'))
  self.assertIn('it may read, save',str(e.exception)); self.assertIsInstance(e.exception,store.Forbidden)
  with self.assertRaises(gr.GuardrailRefused): store.authorize(self.key,'skill_publish',{})
  with self.assertRaises(gr.GuardrailRefused): store.authorize(self.key,'memory_save',{'project_id':'','hub_wide':True})
  store.authorize(self.key,'memory_save',{'project_id':self.p})   # a project memory is a save
  store.guardrail_key_set(self.key,{'actions':[]})   # read only
  with self.assertRaises(gr.GuardrailRefused): store.authorize(self.key,'checkpoint',{'project_id':self.p})
  store.authorize(self.key,'get_project',{'project_id':self.p}); store.authorize(self.key,'prompt_handoff_claim',{})
  store.guardrail_key_set(self.key,{'actions':None}); store.authorize(self.key,'task_create',{'project_id':self.p})
  self.assertIsNone(store.authorize('web','task_create',{'project_id':self.p}))   # the portal is never limited
 def test_a_key_without_deploy_still_saves_but_its_deploys_wait(self):
  pc=store.tokens_create('Guard home '+tag())['id']; store.home_set(self.p,pc)
  store.guardrail_key_set(self.key,{'actions':['save','handoff','publish']})
  self.put('c\n')
  held=[t for t in store.tasks_list() if t['project']==self.p and t['status']=='held']
  self.assertTrue(held,'the deploy waits for approval')
  store.guardrail_key_set(self.key,{'actions':None})   # with deploy again, a save to another project goes at once (a held one keeps waiting)
  p2=store.create_project('Guard two '+tag())['id']; save(p2,{'a.txt':'a\n'}); store.home_set(p2,pc)
  store.checkpoint(p2,_rev(p2),'step',files={'a.txt':enc('e\n')},auth=self.key)
  self.assertEqual([t['status'] for t in store.tasks_list(p2)],['pending'])
 def test_defaults_and_a_keys_own_rule(self):
  s=store.guardrails_default_set('keys',{'actions':['save','handoff'],'per_minute':50})
  self.assertEqual(s['defaults']['keys'],{'actions':['save','handoff'],'per_minute':50,'per_hour':0}); self.assertEqual(s['own_defaults']['keys'],['actions','per_minute'])
  self.assertNotIn('people',s['defaults'])
  with self.assertRaises(gr.GuardrailRefused): store.authorize(self.key,'task_create',{'project_id':self.p})
  v=store.guardrail_key_set(self.key,{'actions':['save','deploy'],'per_hour':10})
  self.assertEqual(v['limits'],{'actions':['save','deploy'],'per_minute':50,'per_hour':10}); self.assertEqual(v['own'],{'actions':['save','deploy'],'per_hour':10})
  store.authorize(self.key,'task_create',{'project_id':self.p})
  with self.assertRaises(gr.GuardrailRefused): store.authorize(self.key,'handoff_create',{'project_id':self.p})
  for bad in ({'actions':['fly']},{'actions':'save'},{'per_minute':-1},{'per_minute':True},{'per_hour':1.5},{'nope':1},{}):
   with self.assertRaises(ValueError,msg=bad): store.guardrail_key_set(self.key,bad)
  with self.assertRaises(ValueError): store.guardrail_key_set('no-such-key',{'paused':True})
  with self.assertRaises(ValueError): store.guardrails_default_set('people',{'per_minute':5})   # multi-user only
  with self.assertRaises(ValueError): store.guardrail_person_set('nobody',{'per_minute':5})
  store.guardrail_key_set(self.key,{'actions':None,'per_hour':None})
  self.assertEqual(store.guardrails_default_set('keys',{'actions':None,'per_minute':None})['own_defaults']['keys'],[])
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM guardrail_rules WHERE subject=?',(self.key,)).fetchone())   # nothing left: no row
 def test_rates_count_calls_and_refuse_the_one_over(self):
  store.guardrail_key_set(self.key,{'per_minute':3})
  for _ in range(3): store.count_call(self.key,'get_project')
  for name in ('agent_status_report','hub_status','blobs_missing','agent_status'): store.count_call(self.key,name)   # check-ins and transfers are free
  with self.assertRaises(gr.RateLimited) as e: store.count_call(self.key,'read_file')
  self.assertEqual(e.exception.guardrail,'rate'); self.assertTrue(1<=e.exception.retry_after<=60); self.assertIn('3 calls in the last minute',str(e.exception))
  self.assertEqual(gr.usage(self.key),{'minute':3,'hour':3})
  store.count_call('web','read_file'); store.count_call('','read_file')   # the portal is never counted
  t=time.time()+61
  with mock.patch.object(gr.time,'time',return_value=t): store.count_call(self.key,'read_file')   # a minute later it fits again
  store.guardrail_key_set(self.key,{'per_minute':0,'per_hour':2})   # changing a key's rates starts its count again
  store.count_call(self.key,'a'); store.count_call(self.key,'b')
  with self.assertRaises(gr.RateLimited) as e: store.count_call(self.key,'c')
  self.assertIn('in the last hour',str(e.exception)); self.assertGreater(e.exception.retry_after,60)
 def test_a_paused_key_is_turned_away_at_sign_in(self):
  self.assertEqual(store.token_auth(self.token)[0],self.key)
  self.assertTrue(store.guardrail_key_set(self.key,{'paused':True})['paused'])
  key,status,msg=store.token_auth(self.token)
  self.assertEqual((key,status),(None,403)); self.assertTrue(msg.startswith('Guardrail: this key is paused'))
  store.guardrail_key_set(self.key,{'paused':False}); self.assertEqual(store.token_auth(self.token)[0],self.key)
 def test_the_stop_switch_pauses_every_key_and_resume_lets_them_work(self):
  other=store.tokens_create('Guard other '+tag())
  s=store.agents_stop('pause','  Checking a  leak  '); self.assertEqual((s['stop']['mode'],s['stop']['reason']),('pause','Checking a leak'))
  for tok in (self.token,other['token']):
   key,status,msg=store.token_auth(tok)
   self.assertEqual((key,status),(None,403)); self.assertIn("every agent is stopped: the hub's owner paused all keys",msg); self.assertIn('Checking a leak',msg)
  with self.assertRaises(gr.GuardrailRefused): store.authorize(self.key,'get_project',{'project_id':self.p})
  self.assertEqual(self.put('x\n',auth='web')['revision'],2)   # the portal still works
  since=s['stop']['since']; again=store.agents_stop('read_only'); self.assertEqual((again['stop']['since'],again['stop'].get('reason')),(since,None))
  self.assertIn('agents-stopped',[a['id'] for a in store.alerts()])
  r=store.agents_resume(); self.assertFalse(r['stopped']); self.assertEqual(r['was']['mode'],'read_only')
  self.assertEqual(store.token_auth(self.token)[0],self.key); self.assertNotIn('agents-stopped',[a['id'] for a in store.alerts()])
  with self.assertRaises(ValueError): store.agents_stop('halt')
  with self.assertRaises(ValueError): store.agents_stop('pause',5)
 def test_read_only_stop_lets_keys_read_but_not_change_or_take_work(self):
  pc=store.tokens_create('Guard home '+tag())['id']; store.task_create(self.p,pc,'sync','')
  store.agents_stop('read_only','looking at something')
  self.assertEqual(store.token_auth(self.token)[0],self.key)
  store.authorize(self.key,'get_project',{'project_id':self.p}); store.authorize(self.key,'agent_status_report',{})
  for op,args in (('checkpoint',{'project_id':self.p}),('prompt_handoff_claim',{}),('handoff_claim',{}),('task_create',{'project_id':self.p})):
   with self.assertRaises(gr.GuardrailRefused,msg=op) as e: store.authorize(self.key,op,args)
   self.assertEqual(e.exception.guardrail,'stop'); self.assertIn('the hub is read-only for agents',str(e.exception))
  self.assertEqual(store.tasks_claim(pc),[])   # no computer takes new work; the task waits
  store.agents_resume(); self.assertEqual(len(store.tasks_claim(pc)),1)
  m=store.guardrails_mine(self.key); self.assertIsNone(m['stop']); self.assertEqual(m['may'],['read','save','deploy','handoff','publish'])
 def test_people_default_and_a_persons_rule_on_a_multi_user_hub(self):
  store.hub_mode_set('multi'); self.addCleanup(lambda:store.hub_mode_set('single',confirm=True))
  sam=store.person_add('Guard Sam '+tag(),'maintainer'); sk=store.tokens_create('Sam guard key '+tag(),sam['id'])['id']
  store.project_member_set(self.p,sam['id'],'member')
  s=store.guardrails_settings(); self.assertEqual(s['mode'],'multi'); self.assertEqual(s['defaults']['people'],{'actions':list(gr.ACTIONS),'per_minute':300,'per_hour':6000})
  row=[k for k in s['keys'] if k['id']==sk][0]; self.assertEqual((row['user'],row['limits']['per_minute']),(sam['id'],300))
  self.assertEqual([k for k in s['keys'] if k['id']==self.key][0]['limits']['per_minute'],0)   # the owner's keys keep the hub default
  self.assertIn(sam['id'],[p['id'] for p in s['people']])
  v=store.guardrail_person_set(sam['id'],{'actions':['save'],'per_minute':20}); self.assertEqual(v['limits'],{'actions':['save'],'per_minute':20,'per_hour':6000})
  store.guardrail_key_set(sk,{'actions':['save','deploy'],'per_minute':100})
  self.assertEqual(store.guardrails_mine(sk)['per_minute'],20)   # the stricter of the key's own rule and the person's
  with self.assertRaises(gr.GuardrailRefused) as e: store.authorize(sk,'task_create',{'project_id':self.p})
  self.assertIn("(the rule for this person's keys)",str(e.exception))
  store.authorize(sk,'checkpoint',{'project_id':self.p})
  store.guardrails_default_set('people',{'per_hour':0}); self.assertEqual(store.guardrails_mine(sk)['per_hour'],0)
  store.hub_mode_set('single',confirm=True); self.assertNotIn('people',store.guardrails_settings())

class GuardrailServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  from hubweb import login_creds as lc
  import server
  cls.server=server; cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def setUp(self):
  _reset(); self.addCleanup(_reset); audit_web.forget()
  k=store.tokens_create('Guard http '+tag()); self.key=k['id']; self.h={'Authorization':'Bearer '+k['token'],'X-Real-IP':'203.0.113.52'}
  self.p=store.create_project('Guard http '+tag())['id']; save(self.p,{'a.txt':'a\n'})
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_only_the_portal_changes_guardrails_and_any_key_reads_its_own(self):
  self.assertGreaterEqual(tuple(map(int,self.server.VERSION.split('.'))),(1,42,0))
  for op in ('guardrails_settings','guardrails_default_set','guardrail_key_set','guardrail_person_set','agents_stop','agents_resume'):
   self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE)
  self.assertIn('guardrails_settings',operations.UNAUDITED); self.assertNotIn('agents_stop',operations.UNAUDITED)
  self.assertEqual(self.rpc(self.h,'agents_stop',mode='pause').status_code,400)
  self.assertEqual(self.rpc(self.h,'guardrail_key_set',id=self.key,settings={'per_minute':0}).status_code,400)
  r=self.rpc(self.h,'guardrails_mine'); self.assertEqual(r.status_code,200,r.text); self.assertEqual(r.json()['may'][0],'read')
  r=self.rpc(self.web,'guardrail_key_set',id=self.key,settings={'actions':[]}); self.assertEqual(r.status_code,200,r.text)
  r=self.rpc(self.h,'guardrails_mine'); self.assertEqual(r.json()['may'],['read'])   # a read-only key still reads its limits
 def test_refused_calls_are_403_or_429_and_in_the_audit_trail(self):
  self.rpc(self.web,'guardrail_key_set',id=self.key,settings={'actions':['save'],'per_minute':2})
  r=self.rpc(self.h,'task_create',project_id=self.p,target=self.key); self.assertEqual(r.status_code,403); self.assertTrue(r.json()['error'].startswith('Guardrail:'))
  e=store.audit_trail_list(who=self.key,limit=1)['entries'][0]
  self.assertEqual((e['op'],e['outcome'],e['detail']['guardrail']),('task_create','refused','action'))
  self.assertEqual(self.rpc(self.h,'get_project',project_id=self.p).status_code,200)
  r=self.rpc(self.h,'get_project',project_id=self.p); self.assertEqual(r.status_code,429,r.text); self.assertTrue(1<=int(r.headers['Retry-After'])<=60)
  e=store.audit_trail_list(who=self.key,limit=1)['entries'][0]; self.assertEqual((e['op'],e['outcome'],e['detail']['guardrail']),('get_project','refused','rate'))
  self.assertEqual(self.rpc(self.h,'agent_status_report',agent='claude',state='working',session='s1').status_code,200)   # check-ins are not counted
 def test_the_stop_switch_from_the_portal_is_recorded_and_turns_keys_away(self):
  r=self.rpc(self.web,'agents_stop',mode='pause',reason='Rotating keys'); self.assertEqual(r.status_code,200,r.text)
  e=store.audit_trail_list(op='agents_stop',limit=1)['entries'][0]; self.assertEqual((e['key'],e['outcome'],e['kind']),('web','ok','change'))
  self.assertIn('agents_stop',[a['operation'] for a in store.audit_list()[:5]])
  r=self.rpc(self.h,'get_project',project_id=self.p); self.assertEqual(r.status_code,403); self.assertIn('Rotating keys',r.json()['error'])
  e=store.audit_trail_list(op='key_check',limit=1)['entries'][0]
  self.assertEqual((e['key'],e['outcome'],e['detail']['guardrail']),(self.key,'refused','stop'))
  self.assertEqual(self.rpc(self.web,'get_project',project_id=self.p).status_code,200)   # the portal is never stopped
  self.assertIn('Every agent is stopped',' '.join(self.rpc(self.web,'hub_status').json()['warnings']))
  r=self.rpc(self.web,'agents_resume'); self.assertEqual(r.status_code,200)
  self.assertEqual(store.audit_trail_list(op='agents_resume',limit=1)['entries'][0]['outcome'],'ok')
  self.assertEqual(self.rpc(self.h,'get_project',project_id=self.p).status_code,200)
 def test_mcp_tools_meet_the_rates_and_the_stop(self):
  from hubweb import mcp_guardrails
  class Req: scope={'device_id':self.key,'aihub_call':audit_web.Call({'type':'http','headers':[],'client':('203.0.113.53',1),'path':'/mcp','method':'POST'})}
  class Ctx: request_context=type('R',(),{'request':Req})()
  Req.scope['aihub_call'].key=self.key
  store.guardrail_key_set(self.key,{'per_minute':1})
  tool=audit_web.audited(lambda project_id,ctx=None:store.get_project(project_id,history=False)['id'],'get_project')
  self.assertEqual(tool(self.p,ctx=Ctx()),self.p)
  with self.assertRaises(gr.RateLimited): tool(self.p,ctx=Ctx())
  self.assertEqual(store.audit_trail_list(who=self.key,limit=1)['entries'][0]['detail']['guardrail'],'rate')
  self.assertEqual(mcp_guardrails.guardrails_mine(ctx=Ctx())['per_minute'],1)   # reading its own limits is free
 def test_the_portal_has_the_panel(self):
  html=(ROOT/'static/index.html').read_text()
  self.assertLess(html.index('static/js/guardrails.js'),html.index('static/js/settings-page.js'))
  js=(ROOT/'static/js/guardrails.js').read_text()
  for call in ("api('guardrails_settings')","api('agents_stop'","api('agents_resume')","api('guardrails_default_set'","api('guardrail_key_set'","api('guardrail_person_set'"):
   self.assertIn(call,js)
  page=(ROOT/'static/js/settings-page.js').read_text(); self.assertIn('guardrailsBuild()',page); self.assertIn('guardrailsLoad()',page)
  audit=(ROOT/'static/js/audit.js').read_text()
  for label in ("agents_stop:'Stopped every agent'","agents_resume:'Let agents run again'"): self.assertIn(label,audit)
