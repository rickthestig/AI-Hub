"""Task inbox and routing: quick tasks sent to "auto" go to a key the hub picks by the owner's rules, who listens, agents, usage left and load."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hubstore import task_routing

def _listen(*ids,at=None):
 """What a receiver's poll records: this key listens for tasks (at `at`, default now)."""
 with store.connect() as c: c.executemany('INSERT INTO routing_seen VALUES(?,?) ON CONFLICT(device) DO UPDATE SET seen=excluded.seen',[(i,at or time.time()) for i in ids])
def _agents(device_id,agents,fingerprint=None):
 with store.connect() as c: c.execute('UPDATE tokens SET info=?,fingerprint=COALESCE(?,fingerprint) WHERE id=?',(json.dumps({'agents':agents,'client':'aihub-1.15.0'}),fingerprint,device_id))
def _pass(now=None):
 with store.connect() as c: c.execute('BEGIN IMMEDIATE'); return store.route_tasks(c,None,now)
def _route(h): return store.prompt_handoff_get('web',h)['route']
def _waiting(device_id): return [t['id'] for t in store.prompt_handoffs_poll(device_id)['waiting'] if t['to_device']=='route']  # not the "anyone" tasks other tests left

def clear_usage():
 with store.connect() as c: c.execute('DELETE FROM usage_reports')

class TaskRoutingTests(unittest.TestCase):
 """Every test tags its own keys and sends to auto:<its tag>, so keys and tasks other tests leave in the shared database never interfere."""
 def setUp(self):
  self.t='t'+tag()
  self.la,self.lb,self.lc=(f'R{x}-{self.t}' for x in 'ABC')
  self.a,self.b,self.c=(store.tokens_create(l)['id'] for l in (self.la,self.lb,self.lc))
  for k,p in ((self.b,10),(self.c,0)): store.routing_receiver_set(k,tags=[self.t],priority=p)
  self.addCleanup(lambda: store.routing_set(options={k:d for k,(d,_) in task_routing.OPTIONS.items()},rules=[]))
  clear_usage(); self.addCleanup(clear_usage)   # 1.81.0: on a hub for one person a report counts on every computer, so none may be left over
 def send(self,prompt='a job',needs='',agent='',sender=None): return store.prompt_handoff_create(sender or self.a,prompt,f'auto:{self.t}'+(','+needs if needs else ''),agent)
 def test_performance_breaks_ties_only_when_enabled(self):
  _listen(self.b,self.c)
  for _ in range(3):
   job=self.send()
   store.prompt_handoff_reply(self.b,job['id'],'failed',failed=True)
  store.routing_set(options={'prefer_success':True})
  job=self.send()
  self.assertEqual(job['route']['routed_to'],self.b)  # explicit priority still wins
  store.prompt_handoff_reply(self.b,job['id'],'failed',failed=True)
  store.routing_receiver_set(self.c,tags=[self.t],priority=10)
  self.assertEqual(self.send()['route']['routed_to'],self.c)
 def test_a_routed_task_goes_to_a_listening_key_that_has_the_tag_and_comes_back(self):
  _listen(self.b,self.c); since=time.time()-1
  h=self.send('What is 2+2?')
  self.assertEqual((h['to_device'],h['route']['routed_to'],h['to_label']),('route',self.b,'Auto → '+self.lb)); self.assertIn('Routed to '+self.lb,h['note'])
  self.assertIn(h['id'],_waiting(self.b)); self.assertNotIn(h['id'],_waiting(self.c)); self.assertNotIn(h['id'],_waiting(self.a))
  self.assertEqual(store.prompt_handoff_reply(self.b,h['id'],'4')['status'],'answered')
  [r]=[x for x in store.prompt_handoffs_poll(self.a,since)['replies'] if x['id']==h['id']]; self.assertEqual((r['reply'],r['claimed_label']),('4',self.lb))
  with self.assertRaisesRegex(ValueError,'not yours'): store.prompt_handoff_reply(self.c,store.prompt_handoff_create(self.a,'second','auto:'+self.t)['id'],'me')
 def test_it_waits_in_the_inbox_until_someone_suitable_listens(self):
  h=self.send()
  self.assertEqual((h['route']['routed_to'],h['to_label']),('','Auto (task inbox)')); self.assertTrue(h['note'].startswith('Waiting in the task inbox'),h['note'])
  self.assertIn('not listening',h['note'])
  self.assertIn(h['id'],[x['id'] for x in store.task_inbox_list(200)])
  task_routing._PASS[0]=0; task_routing._SEEN.pop(self.c,None)
  self.assertEqual(_waiting(self.c),[h['id']])  # its first poll marks it listening, routes the task to it and offers it, in one call
  self.assertEqual(_route(h['id'])['routed_to'],self.c)
 def test_a_decline_or_running_out_of_usage_sends_it_on(self):
  _listen(self.b,self.c); h=self.send()['id']
  self.assertEqual(store.prompt_handoff_report(self.b,h,'declined','Declined on bravo'),{'reported':True,'rerouted':True})
  d=store.prompt_handoff_get('web',h); self.assertEqual((d['status'],d['route']['routed_to'],d['route']['tries']),('pending',self.c,1))
  self.assertIn(self.lb+' declined it',d['route']['note']); self.assertEqual(_waiting(self.b),[])
  store.prompt_handoff_claim(self.c,h)
  out=store.prompt_handoff_reply(self.c,h,'Could not do it on charlie: Every agent here is out of usage (claude)',failed=True)
  self.assertEqual((out['status'],out['route']['routed_to']),('pending',''))  # nobody left: back in the inbox, not failed
  self.assertIn('out of usage',out['route']['note'])
  self.assertEqual(store.task_inbox_route(h)['route']['routed_to'],self.b)  # the owner routes it again: keys that passed may take it again
  other=self.send()['id']; store.prompt_handoff_claim(self.b,other)
  self.assertEqual(store.prompt_handoff_reply(self.b,other,'No network here',failed=True)['status'],'failed')  # any other failure ends it as usual
 def test_it_keeps_the_inbox_rules_from_access_settings(self):
  _listen(self.b,self.c); self.addCleanup(lambda: (store.inbox_set(self.b),store.inbox_set(self.c)))
  store.inbox_set(self.b,'own')   # bravo takes work only from its own computer and the portal
  h=self.send(); self.assertEqual(h['route']['routed_to'],self.c)
  with self.assertRaisesRegex(ValueError,'inbox'): store.task_inbox_assign(h['id'],self.b)
  store.inbox_set(self.c,'own'); w=self.send()
  self.assertEqual(w['route']['routed_to'],''); self.assertTrue(w['note'].startswith('Waiting in the task inbox'),w['note'])
  store.inbox_set(self.b,'listed',[self.la]); self.assertEqual(store.task_inbox_route(w['id'])['route']['routed_to'],self.b)   # a listed sender
 def test_it_ends_after_too_many_tries(self):
  _listen(self.b,self.c); h=self.send()['id']
  with store.connect() as c: c.execute('UPDATE prompt_handoffs SET route=json_set(route,\'$.tried\',json(?)) WHERE id=?',(json.dumps([f'x{i}' for i in range(task_routing.MAX_TRIES-1)]),h))
  self.assertEqual(store.prompt_handoff_report(self.b,h,'declined','no'),{'reported':True})
  self.assertEqual(store.prompt_handoff_get('web',h)['status'],'declined')
 def test_agents_and_usage_left_steer_the_pick(self):
  _agents(self.b,'claude:desktop,codex:terminal'); _agents(self.c,'codex'); _listen(self.b,self.c)
  for k,p in ((self.b,10),(self.c,0)): store.routing_receiver_set(k,tags=[self.t],priority=p,max_open=0)  # 0: no limit on open tasks
  none=self.send(agent='opencode'); self.assertEqual(none['route']['routed_to'],''); self.assertIn('has no opencode',none['note'])
  store.usage_report(self.b,'claude',time.time()+3600)
  h=self.send(); row=store.prompt_handoff_get('web',h['id'])
  self.assertEqual((h['route']['routed_to'],row['agent'],row['route']['asked_agent']),(self.b,'codex',''))  # its first agent is out: ask for the one with usage left
  spent=self.send(agent='claude'); self.assertEqual(spent['route']['routed_to'],'')
  self.assertTrue(spent['note'].startswith(f'Waiting in the task inbox: {self.lb}: out of usage (claude)'),spent['note'])
  self.assertEqual(self.send(agent='codex')['route']['routed_to'],self.b)
  store.usage_report(self.c,'codex',time.time()+3600)   # 1.81.0: on a hub for one person it counts on every computer (one plan)
  self.assertEqual(self.send(agent='codex')['route']['routed_to'],'')
  store.routing_set(options={'usage_per_computer':True})   # a plan per computer: only c is out
  self.assertEqual(self.send(agent='codex')['route']['routed_to'],self.b)
  store.routing_set(options={'usage_per_computer':False,'usage_everywhere':True}); self.assertEqual(self.send(agent='codex')['route']['routed_to'],'')
  store.usage_report(self.b,'claude',time.time()-60); store.routing_set(options={'usage_everywhere':False})  # its reset has passed
  self.assertEqual(self.send(agent='claude')['route']['routed_to'],self.b)
 def test_load_priority_and_tags(self):
  _listen(self.b,self.c); store.routing_receiver_set(self.b,tags=[self.t,'gpu'],priority=10,max_open=1)
  first,second=self.send()['route']['routed_to'],self.send()['route']['routed_to']
  self.assertEqual((first,second),(self.b,self.c))  # b may hold one open task; the next goes to c
  note=self.send(needs='gpu')['route']['note']; self.assertTrue(note.startswith(f'Waiting in the task inbox: {self.lb}: busy; '),note); self.assertIn(self.lc,note)
  store.routing_receiver_set(self.b,mode='off',tags=[self.t,'gpu']); self.assertEqual(self.send(needs='gpu')['route']['routed_to'],'')
 def test_never_its_own_computer_a_restricted_key_or_an_app_unless_allowed(self):
  fp='9a'*32; _agents(self.a,'codex',fp); _agents(self.b,'codex',fp); _listen(self.b)
  self.assertEqual(self.send()['route']['routed_to'],'')  # b shares the sender's computer
  _agents(self.b,'codex','9b'*32); store.device_restrict(self.b)
  try: self.assertEqual(self.send()['route']['routed_to'],'')
  finally: store.device_restrict(self.b,False)
  oc=store.tokens_create('Connector: R'+self.t)['id']
  with store.connect() as c: c.execute('UPDATE tokens SET id=? WHERE id=?',('oc_'+self.t,oc))
  store.device_restrict(self.b); store.routing_receiver_set('oc_'+self.t,tags=[self.t]); _listen('oc_'+self.t)
  try:
   self.assertEqual(self.send()['route']['routed_to'],'')
   store.routing_set(options={'apps':True}); self.assertEqual(self.send()['route']['routed_to'],'oc_'+self.t)
   store.routing_set(options={'apps':False}); store.routing_receiver_set('oc_'+self.t,mode='on',tags=[self.t]); self.assertEqual(self.send()['route']['routed_to'],'oc_'+self.t)
  finally: store.device_restrict(self.b,False)
 def test_a_quiet_or_slow_key_loses_the_task(self):
  _listen(self.b,self.c); h=self.send()['id']; self.assertEqual(_route(h)['routed_to'],self.b)
  _pass(); self.assertEqual(_route(h)['routed_to'],self.b)  # not due yet
  later=time.time()+11*60; _listen(self.b,self.c,at=later); _pass(later)
  self.assertEqual(_route(h)['routed_to'],self.c)  # nobody took it within reroute_minutes: offered elsewhere
  _listen(self.c,at=time.time()-3600); _listen(self.b); _pass()
  self.assertEqual(_route(h)['routed_to'],self.b)  # c stopped listening
  store.routing_receiver_set(self.c,mode='off'); even_later=time.time()+22*60; _listen(self.b,at=even_later); _pass(even_later)
  self.assertEqual(_route(h)['routed_to'],self.b)  # nobody else: it stays
 def test_owner_rules(self):
  _listen(self.b,self.c); word='zz'+self.t
  store.routing_set(rules=[{'name':'Deploys','when':{'words':word},'prefer':[self.lc]},
   {'name':'Hold','when':{'words':'hold'+self.t},'hold':True},{'name':'Codex','when':{'words':'cx'+self.t},'agent':'codex','prefer':['tag:'+self.t],'only':True}])
  got=store.routing_get(); [deploys]=[u for u in got['rules'] if u['name']=='Deploys']
  self.assertEqual((deploys['prefer'],deploys['prefer_labels'],deploys['when']['words']),([self.c],[self.lc],[word]))
  self.assertEqual(self.send(f'please {word.upper()} it')['route']['routed_to'],self.c)
  self.assertIn('by the rule "Deploys"',self.send(word)['note']); self.assertEqual(self.send('other')['route']['routed_to'],self.b)
  held=self.send('hold'+self.t); self.assertEqual((held['route']['routed_to'],held['route']['mode']),('',"held"))
  _pass(); self.assertEqual(_route(held['id'])['routed_to'],'')  # a held task waits for the owner
  self.assertEqual(store.task_inbox_assign(held['id'],self.lc)['route']['routed_to'],self.c); self.assertIn(held['id'],_waiting(self.c))
  store.prompt_handoff_report(self.c,held['id'],'declined'); self.assertEqual((_route(held['id'])['routed_to'],_route(held['id'])['mode']),('','held'))
  self.assertEqual(store.task_inbox_route(held['id'])['route']['routed_to'],self.b)  # routed again on the owner's word: the hold no longer applies
  cx=self.send('cx'+self.t); self.assertEqual(store.prompt_handoff_get('web',cx['id'])['agent'],'codex')
  for bad,msg in (([{'name':''}],'name'),([{'name':'x','prefer':['nobody-'+self.t]}],'No device'),([{'name':'x','only':True}],'only'),
                  ([{'name':'x','when':{'agent':'a b'}}],'agent'),('rules','list'),([{'name':'x','prefer':['tag:']}],'empty tag')):
   with self.assertRaisesRegex(ValueError,msg,msg=repr(bad)): store.routing_set(rules=bad)
 def test_options_and_settings(self):
  got=store.routing_get(); self.assertEqual(got['options'],{k:d for k,(d,_) in task_routing.OPTIONS.items()})
  [b]=[x for x in got['receivers'] if x['id']==self.b]; self.assertEqual((b['tags'],b['priority'],b['ready']),([self.t],10,'not listening for tasks'))
  for bad,msg in (({'online_minutes':0},'online_minutes'),({'apps':1},'apps'),({'nope':True},'Unknown')):
   with self.assertRaisesRegex(ValueError,msg): store.routing_set(options=bad)
  for kw,msg in (({'mode':'maybe'},'mode'),({'tags':['bad tag']},'tags'),({'priority':500},'priority'),({'max_open':-1},'max_open')):
   with self.assertRaisesRegex(ValueError,msg): store.routing_receiver_set(self.b,**kw)
  with self.assertRaisesRegex(ValueError,'not found'): store.routing_receiver_set('nope-'+self.t,priority=1)
  self.assertEqual(store.routing_receiver_set(self.c)['tags'],[])  # all defaults: its row is removed
  with self.assertRaisesRegex(ValueError,'tags'): store.prompt_handoff_create(self.a,'x','auto:bad tag')
  store.routing_set(options={'enabled':False})
  with self.assertRaisesRegex(ValueError,'turned off'): self.send()
  store.routing_set(options={'enabled':True,'route_anyone':True}); _listen(self.b)
  anyone=store.prompt_handoff_create(self.a,'for anyone'); self.assertEqual(anyone['to_device'],'route')
  store.routing_set(options={'route_anyone':False}); self.assertEqual(store.prompt_handoff_create(self.a,'for anyone')['to_device'],'')  # the default, as before
  plain=store.prompt_handoff_create(self.a,'named',self.lb); self.assertNotIn('route',plain); self.assertEqual(plain['to_label'],self.lb)

class TaskInboxServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app); cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_devices_send_to_auto_and_the_portal_runs_the_inbox(self):
  t='t'+tag(); keys=[store.tokens_create(f'RS{i}-{t}') for i in range(2)]; (a,ha),(b,hb)=((k['id'],{'Authorization':'Bearer '+k['token']}) for k in keys)
  self.ok(self.rpc(self.web,'routing_receiver_set',device_id=b,tags=t))
  waiting=self.ok(self.rpc(self.web,'prompt_handoff_send',prompt='From the browser',to='auto:'+t)); self.assertEqual(waiting['route']['routed_to'],'')
  task_routing._PASS[0]=0
  self.assertEqual([w['id'] for w in self.ok(self.rpc(hb,'prompt_handoffs_poll'))['waiting'] if w['to_device']=='route'],[waiting['id']])  # polling marks it listening and routes the task to it
  made=self.ok(self.rpc(ha,'prompt_handoff_create',prompt='From a computer',to='auto:'+t)); self.assertEqual(made['route']['routed_to'],b)
  self.assertEqual({x['id'] for x in self.ok(self.rpc(self.web,'task_inbox_list',limit=200))}>={made['id'],waiting['id']},True)
  [rb]=[x for x in self.ok(self.rpc(self.web,'routing_get'))['receivers'] if x['id']==b]; self.assertEqual((rb['listening'],rb['open']),(True,2))
  self.assertEqual(self.ok(self.rpc(self.web,'routing_set',options={'reroute_minutes':15}))['options']['reroute_minutes'],15)
  self.ok(self.rpc(self.web,'routing_set',options={'reroute_minutes':10}))
  self.assertEqual(self.ok(self.rpc(self.web,'task_inbox_route',handoff_id=made['id']))['route']['routed_to'],b)
  self.assertEqual(self.rpc(self.web,'task_inbox_assign',handoff_id=made['id'],to=a).status_code,400)  # the sender
  self.ok(self.rpc(hb,'prompt_handoff_reply',handoff_id=made['id'],reply='done'))
  self.assertEqual(self.rpc(self.web,'task_inbox_assign',handoff_id=made['id'],to=b).status_code,400)  # answered: no longer waiting
  for op in ('routing_get','routing_set','routing_receiver_set','task_inbox_list','task_inbox_assign','task_inbox_route'): self.assertEqual(self.rpc(hb,op).json()['error'],'Unknown operation',op)

class TaskInboxMcpTests:
 """Copied onto EndToEnd (live server) by test_hub.py."""
 def test_a_connector_sends_a_task_to_auto(self):
  t='t'+tag(); oc,token=_connector_key('Duet'+t); b=store.tokens_create('RM-'+t)['id']; store.routing_receiver_set(b,tags=[t]); _listen(b)
  r=self.call(self.mcp_headers(token),'handoff_prompt',prompt='Route me',to='auto:'+t); self.assertFalse(r.get('isError'),r)
  made=json.loads(r['content'][0]['text']); self.assertEqual((made['from_device'],made['route']['routed_to'],made['to_label']),(oc,b,'Auto → RM-'+t))
def _connector_key(name):
 k=store.tokens_create('Connector: '+name); oc='oc_'+tag()+tag()
 with store.connect() as c: c.execute('UPDATE tokens SET id=? WHERE id=?',(oc,k['id']))
 return oc,k['token']
