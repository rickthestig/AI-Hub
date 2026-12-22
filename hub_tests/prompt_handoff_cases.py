"""Prompt handoffs: a task (a prompt alone, no project) sent to a computer or a connector, and its answer coming back. Store, RPC and MCP."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

def _bind(device_id,fingerprint,hostname='',client_version=''):
 """What enrollment records: the computer signature and the client's own description."""
 info={k:v for k,v in (('hostname',hostname),('client',client_version)) if v}
 with store.connect() as c: c.execute('UPDATE tokens SET fingerprint=?,info=?,enrolled=? WHERE id=?',(fingerprint,json.dumps(info),time.time(),device_id))
def _connector(name):
 """An approved app: a key with an oc_ id and the label "Connector: <name>" (hubweb/oauth_store.py)."""
 k=store.tokens_create('Connector: '+name); oc='oc_'+tag()+tag()
 with store.connect() as c: c.execute('UPDATE tokens SET id=? WHERE id=?',(oc,k['id']))
 return oc,k['token']
def _waiting(device_id): return [t['id'] for t in store.prompt_handoffs_poll(device_id)['waiting']]

class PromptHandoffStoreTests(unittest.TestCase):
 def setUp(self):
  t=tag(); self.t=t
  self.la,self.lb,self.lc=f'PAlpha-{t}',f'PBravo-{t}',f'PCharlie-{t}'
  self.a,self.b,self.c=(store.tokens_create(l)['id'] for l in (self.la,self.lb,self.lc))
 def _waiting(self,device_id):
  """Ids waiting for a device, leaving out "anyone" tasks other tests left behind (they share one database)."""
  return [t['id'] for t in store.prompt_handoffs_poll(device_id)['waiting'] if t['to_device'] or t['from_device'] in (self.a,self.b,self.c)]
 def test_a_task_goes_out_is_answered_and_the_answer_comes_back(self):
  since=store.prompt_handoffs_poll(self.a)['now']
  h=store.prompt_handoff_create(self.a,'What is 2+2? Answer with the number.',self.lb)
  self.assertEqual((h['kind'],h['status'],h['from_device'],h['to_device'],h['from_label'],h['to_label']),('prompt','pending',self.a,self.b,self.la,self.lb))
  [w]=store.prompt_handoffs_poll(self.b)['waiting']; self.assertEqual((w['id'],w['prompt'],w['my_state']),(h['id'],'What is 2+2? Answer with the number.',''))
  self.assertEqual(self._waiting(self.c),[]); self.assertEqual(self._waiting(self.a),[])  # not addressed to c; never offered back to its sender
  store.prompt_handoff_report(self.b,h['id'],'shown')
  self.assertEqual(store.prompt_handoffs_poll(self.b)['waiting'][0]['my_state'],'shown')
  self.assertEqual(store.prompt_handoff_get(self.a,h['id'])['progress'],'shown')
  got=store.prompt_handoff_claim(self.b,h['id']); self.assertEqual((got['status'],got['claimed_by'],got['claimed_label']),('claimed',self.b,self.lb))
  store.prompt_handoff_report(self.b,h['id'],'running','codex on bravo'); self.assertEqual(store.prompt_handoff_get(self.a,h['id'])['detail'],'codex on bravo')
  self.assertEqual(store.prompt_handoffs_poll(self.a,since)['replies'],[])  # nothing finished yet
  done=store.prompt_handoff_reply(self.b,h['id'],'4'); self.assertEqual((done['status'],done['reply']),('answered','4'))
  poll=store.prompt_handoffs_poll(self.a,since); [r]=poll['replies']
  self.assertEqual((r['id'],r['status'],r['reply'],r['claimed_label'],r['progress']),(h['id'],'answered','4',self.lb,''))
  self.assertEqual(store.prompt_handoffs_poll(self.a,poll['now'])['replies'],[])  # each answer is delivered once
  self.assertEqual(store.prompt_handoffs_poll(self.b,since)['replies'],[])  # only the sender gets it back
  self.assertEqual(self._waiting(self.b),[])
 def test_targets(self):
  pc_fp='ab'*32; _bind(self.b,pc_fp,'bravo-host-'+self.t)
  self.assertEqual(store.prompt_handoff_create(self.a,'x',self.b)['to_device'],self.b)
  self.assertEqual(store.prompt_handoff_create(self.a,'x',self.lb.upper())['to_device'],self.b)  # names match case-insensitively
  by_pc=store.prompt_handoff_create(self.a,'x','pc-'+pc_fp[:12]); self.assertEqual(by_pc['to_device'],'pc-'+pc_fp[:12]); self.assertTrue(by_pc['to_label'].endswith('(computer)'))
  self.assertEqual(store.prompt_handoff_create(self.a,'x','BRAVO-HOST-'+self.t.upper())['to_device'],'pc-'+pc_fp[:12])
  anyone=store.prompt_handoff_create(self.a,'x'); self.assertEqual((anyone['to_device'],anyone['to_label']),('','any computer or connector'))
  for h in (by_pc,anyone): self.assertIn(h['id'],self._waiting(self.b))
  self.assertIn(anyone['id'],self._waiting(self.c)); self.assertNotIn(by_pc['id'],self._waiting(self.c))
  name='Duet'+self.t; oc,_=_connector(name)
  for to in (name,'Connector: '+name,oc,name.lower()):
   h=store.prompt_handoff_create(self.a,'x',to); self.assertEqual((h['to_device'],h['to_label']),(oc,f'Connector: {name} (connector)'),to); self.assertIn('note',h)
  oc2,_=_connector(name)  # the same app approved again: a second key with the same name
  shared=store.prompt_handoff_create(self.a,'for the app',name); self.assertEqual(shared['to_device'],'label:connector: '+name.lower())
  self.assertEqual(shared['to_label'],f'Connector: {name} (connector)')
  self.assertIn(shared['id'],self._waiting(oc)); self.assertIn(shared['id'],self._waiting(oc2)); self.assertNotIn(shared['id'],self._waiting(self.b))
  self.assertIn(anyone['id'],self._waiting(oc))  # an app takes "anyone" tasks too
  store.prompt_handoff_claim(oc2,shared['id']); self.assertNotIn(shared['id'],self._waiting(oc))  # whichever key of the app looks first takes it
 def test_rejections(self):
  pc_fp='cd'*32; _bind(self.a,pc_fp,'alpha-host-'+self.t); _bind(self.c,pc_fp)
  for to,msg in ((self.a,'this computer'),(self.la,'this computer'),('pc-'+pc_fp[:12],'this computer'),('alpha-host-'+self.t,'this computer'),('nobody-'+self.t,'No device')):
   with self.assertRaisesRegex(ValueError,msg,msg=to): store.prompt_handoff_create(self.a,'x',to)
  name='Self'+self.t; oc,_=_connector(name); _connector(name)
  with self.assertRaisesRegex(ValueError,'That is you'): store.prompt_handoff_create(oc,'x',name)
  for prompt in ('','   ',None,5):
   with self.assertRaisesRegex(ValueError,'empty',msg=repr(prompt)): store.prompt_handoff_create(self.a,prompt,self.b)
  with self.assertRaisesRegex(ValueError,'20000'): store.prompt_handoff_create(self.a,'p'*20001,self.b)
  self.assertEqual(len(store.prompt_handoff_create(self.a,'p'*20000,self.b)['prompt']),20000)  # exactly the limit is fine
  for bad in ('rm -rf /','a b','x'*65):
   with self.assertRaisesRegex(ValueError,'agent',msg=bad): store.prompt_handoff_create(self.a,'x',self.b,bad)
  with self.assertRaises(ValueError): store.prompt_handoff_create(self.a,'x',['b'])
 def test_claims_are_exclusive(self):
  h=store.prompt_handoff_create(self.a,'race')['id']
  def claim(d):
   try: store.prompt_handoff_claim(d,h); return True
   except ValueError: return False
  with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: self.assertEqual(sum(pool.map(claim,[self.b,self.c]*3)),1)
  with self.assertRaisesRegex(ValueError,'no longer waiting'): store.prompt_handoff_claim(self.a,store.prompt_handoff_create(self.a,'mine')['id'])  # the sender cannot take its own
  with self.assertRaisesRegex(ValueError,'No such'): store.prompt_handoff_claim(self.b,'nope')
 def test_answer_rules(self):
  h=store.prompt_handoff_create(self.a,'do it',self.lb)['id']
  with self.assertRaisesRegex(ValueError,'not yours'): store.prompt_handoff_reply(self.c,h,'me')
  with self.assertRaisesRegex(ValueError,'not yours'): store.prompt_handoff_reply(self.a,h,'answering myself')
  with self.assertRaisesRegex(ValueError,'empty'): store.prompt_handoff_reply(self.b,h,'  ')
  for bad in (None,5):
   with self.assertRaises(ValueError): store.prompt_handoff_reply(self.b,h,bad)
  with self.assertRaises(ValueError): store.prompt_handoff_reply(self.b,h,'x',failed='yes')
  done=store.prompt_handoff_reply(self.b,h,'r'*100500); self.assertEqual(done['status'],'answered')  # a waiting one addressed to b is taken and answered in one call
  full=store.prompt_handoff_get(self.a,h); self.assertTrue(full['reply'].endswith('[reply cut at 100000 characters]')); self.assertEqual(full['claimed_by'],self.b)
  self.assertEqual(done['reply_length'],len(full['reply'])); self.assertLess(len(done['reply']),2000)  # lists carry the start; get has it whole
  with self.assertRaisesRegex(ValueError,'already has an answer'): store.prompt_handoff_reply(self.b,h,'again')
  f=store.prompt_handoff_create(self.a,'impossible',self.b)['id']; store.prompt_handoff_claim(self.b,f)
  failed=store.prompt_handoff_reply(self.b,f,'No network here',failed=True); self.assertEqual((failed['status'],failed['reply']),('failed','No network here'))
 def test_reports(self):
  h=store.prompt_handoff_create(self.a,'x',self.b)['id']
  with self.assertRaisesRegex(ValueError,'state must be'): store.prompt_handoff_report(self.b,h,'opened')
  with self.assertRaisesRegex(ValueError,'Take the prompt handoff'): store.prompt_handoff_report(self.b,h,'running')
  with self.assertRaisesRegex(ValueError,'No such'): store.prompt_handoff_report(self.c,h,'shown')
  store.prompt_handoff_report(self.b,h,'declined','Declined on bravo'); d=store.prompt_handoff_get(self.a,h)
  self.assertEqual((d['status'],d['detail'],d['claimed_by']),('declined','Declined on bravo',self.b)); self.assertIsNotNone(d['finished'])
  self.assertEqual(self._waiting(self.b),[]); self.assertEqual(store.prompt_handoffs_poll(self.a,d['created']-1)['replies'][0]['status'],'declined')  # the sender hears of a No
 def test_who_may_read(self):
  fp='ef'*32; _bind(self.a,fp); other=store.tokens_create('PSame-'+self.t)['id']; _bind(other,fp)  # another client of the sending computer
  h=store.prompt_handoff_create(self.a,'secret task',self.lb)['id']
  for who in (self.a,other,self.b,'web',''): self.assertEqual(store.prompt_handoff_get(who,h)['prompt'],'secret task',who)
  with self.assertRaisesRegex(ValueError,'No such'): store.prompt_handoff_get(self.c,h)
  store.prompt_handoff_reply(self.b,h,'the answer')
  self.assertEqual(store.prompt_handoff_get(self.b,h)['reply'],'the answer')  # whoever answered
  d=store.tokens_create('PD-'+self.t)['id']
  with self.assertRaisesRegex(ValueError,'No such'): store.prompt_handoff_get(d,h)
  self.assertEqual([x['id'] for x in store.prompt_handoffs_sent(self.a)][:1],[h]); self.assertEqual(store.prompt_handoffs_sent(self.b),[])
 def test_another_client_of_the_same_computer_may_take_it_by_hand(self):
  """1.97.1: a task for one client (say Codex) can be shown and run by hand from another client of that computer (aihub.py task run --id),
  listed there as nearby, never in its waiting list (only its own client asks about it); another computer still can't see it."""
  fp='ab'*32; _bind(self.b,fp); sib=store.tokens_create('PSib-'+self.t)['id']; _bind(sib,fp)
  h=store.prompt_handoff_create(self.a,'run me by hand',self.lb)['id']
  poll=store.prompt_handoffs_poll(sib)
  self.assertNotIn(h,[w['id'] for w in poll['waiting']]); self.assertIn(h,[n['id'] for n in poll['nearby']])
  self.assertNotIn(h,[n['id'] for n in store.prompt_handoffs_poll(self.b)['nearby']])   # its own client has it as waiting, not nearby
  self.assertIn(h,[w['id'] for w in store.prompt_handoffs_poll(self.b)['waiting']])
  self.assertEqual(store.prompt_handoff_get(sib,h)['prompt'],'run me by hand')
  self.assertEqual(store.prompt_handoffs_poll(self.c)['nearby'],[])
  with self.assertRaisesRegex(ValueError,'No such'): store.prompt_handoff_get(self.c,h)
  with self.assertRaisesRegex(ValueError,'no longer waiting'): store.prompt_handoff_claim(self.c,h)
  self.assertEqual(store.prompt_handoff_claim(sib,h)['claimed_by'],sib)
  self.assertNotIn(h,[n['id'] for n in store.prompt_handoffs_poll(sib)['nearby']])
  self.assertNotIn(h,[w['id'] for w in store.prompt_handoffs_poll(self.b)['waiting']])
  store.prompt_handoff_reply(sib,h,'done by hand')
  self.assertEqual(store.prompt_handoff_get(self.a,h)['reply'],'done by hand')
  other=store.prompt_handoff_create(self.a,'for the computer itself','pc-'+fp[:12])['id']   # a computer-wide task stays waiting for both
  self.assertIn(other,[w['id'] for w in store.prompt_handoffs_poll(sib)['waiting']])
  self.assertNotIn(other,[n['id'] for n in store.prompt_handoffs_poll(sib)['nearby']])
 def test_restricted_keys_get_only_what_is_addressed_to_them(self):
  direct=store.prompt_handoff_create(self.a,'for c',self.c)['id']; anyone=store.prompt_handoff_create(self.a,'for anyone')['id']
  store.device_restrict(self.c)
  try: self.assertEqual(set(self._waiting(self.c))&{direct,anyone},{direct})
  finally: store.device_restrict(self.c,False)
  self.assertEqual(set(self._waiting(self.c))&{direct,anyone},{direct,anyone})
 def test_unanswered_tasks_expire(self):
  h=store.prompt_handoff_create(self.a,'old',self.b)['id']; taken=store.prompt_handoff_create(self.a,'old too',self.b)['id']; store.prompt_handoff_claim(self.b,taken)
  with store.connect() as c: c.execute('UPDATE prompt_handoffs SET created=created-? WHERE id IN (?,?)',(8*86400,h,taken))
  self.assertEqual(store.prompt_handoff_get(self.a,h)['status'],'expired'); self.assertNotIn(h,self._waiting(self.b))
  with self.assertRaisesRegex(ValueError,'expired'): store.prompt_handoff_reply(self.b,taken,'late')
  since=time.time()-1; store.prompt_handoff_create(self.a,'new',self.b)  # sending records the expiry, so the sender hears of it
  self.assertEqual({r['id']:r['status'] for r in store.prompt_handoffs_poll(self.a,since)['replies']},{h:'expired',taken:'expired'})
 def test_withdraw_and_cancel(self):
  h=store.prompt_handoff_create(self.a,'never mind',self.b)['id']
  with self.assertRaisesRegex(ValueError,'from you'): store.prompt_handoff_withdraw(self.b,h)
  self.assertEqual(store.prompt_handoff_withdraw(self.a,h),{'cancelled':True}); self.assertEqual(store.prompt_handoff_get(self.a,h)['status'],'cancelled'); self.assertEqual(self._waiting(self.b),[])
  with self.assertRaises(ValueError): store.prompt_handoff_withdraw(self.a,h)
  g=store.prompt_handoff_create(self.a,'portal cancels',self.b)['id']; self.assertEqual(store.prompt_handoff_cancel(g),{'cancelled':True})
  with self.assertRaises(ValueError): store.prompt_handoff_cancel(g)
 def test_the_sender_hears_when_the_target_cannot_take_it_yet(self):
  fp='12'*32; _bind(self.b,fp,'',client_version='aihub-1.14.2')
  old=store.prompt_handoff_create(self.a,'x',self.b); self.assertIn('aihub-1.14.2',old['warning']); self.assertIn('aihub-1.15',old['warning'])
  self.assertIn('warning',store.prompt_handoff_create(self.a,'x','pc-'+fp[:12]))
  _bind(self.b,fp,'',client_version='aihub-1.15.0')
  for to in (self.b,'pc-'+fp[:12]): self.assertIn('has not asked for tasks yet',store.prompt_handoff_create(self.a,'x',to)['warning'],to)  # new enough, receiver not running
  store.prompt_handoffs_poll(self.b)  # its receiver asks for tasks
  for to in (self.b,'pc-'+fp[:12],''): self.assertNotIn('warning',store.prompt_handoff_create(self.a,'x',to),to)
  with store.connect() as c: c.execute('UPDATE routing_seen SET seen=? WHERE device=?',(time.time()-3600,self.b))  # its receiver stopped an hour ago
  self.assertIn('has not asked for tasks since',store.prompt_handoff_create(self.a,'x',self.b)['warning'])
  web=store.prompt_handoff_create('web','from the portal',self.b); self.assertEqual((web['from_device'],web['from_label'],web['from_pc']),('web','Web portal',''))
  self.assertIn(web['id'],self._waiting(self.b))
 def test_the_portal_list_says_why_a_task_waits(self):
  """hub 1.53.0: each waiting task in the portal's list carries a hint once it has waited long enough to look stuck."""
  def hint(h):
   rows={x['id']:x for x in store.prompt_handoffs_list(500)}
   if h in rows: return rows[h].get('hint','')
   # 1.113.0: the list holds the newest 200, and other tests in the shared database can push a task aged here past them; read its hint
   # the way the list makes it
   from hubstore import prompt_handoffs as ph
   with store.connect() as c: return ph._hint(c,ph._view(c,c.execute('SELECT * FROM prompt_handoffs WHERE id=?',(h,)).fetchone(),full=False),time.time()) or ''
  def age(h,seconds):
   with store.connect() as c: c.execute('UPDATE prompt_handoffs SET created=created-? WHERE id=?',(seconds,h))
  fp='34'*32; _bind(self.b,fp,'',client_version='aihub-1.14.2')
  old=store.prompt_handoff_create(self.a,'x',self.b)['id']; self.assertEqual(hint(old),'')  # just sent: the sender already had the warning
  age(old,120); self.assertIn('aihub-1.14.2',hint(old))
  _bind(self.b,fp,'',client_version='aihub-1.23.0'); self.assertIn('has not asked for tasks',hint(old))
  store.prompt_handoffs_poll(self.b); self.assertIn('"mode" is not "off"',hint(old))  # listening, yet nothing taken it
  store.prompt_handoff_report(self.b,old,'shown'); self.assertEqual(hint(old),'')  # on its screen, recently
  age(old,40*60); self.assertIn('nobody has answered it',hint(old)); self.assertIn('task run --id '+old,hint(old))
  headless=store.prompt_handoff_create(self.a,'y',self.b)['id']; store.prompt_handoff_report(self.b,headless,'shown','no desktop to ask anyone on')
  self.assertEqual(hint(headless),'no desktop to ask anyone on')  # the receiver's own words, at once
  store.prompt_handoff_claim(self.b,headless); self.assertEqual(hint(headless),'')  # taken: nothing to explain
 def test_lists_carry_the_start_of_long_texts(self):
  h=store.prompt_handoff_create(self.a,'long '*200,self.b)['id']
  [row]=[x for x in store.prompt_handoffs_list(200) if x['id']==h]; self.assertEqual(row['prompt_length'],1000); self.assertLess(len(row['prompt']),400)
  self.assertEqual(len(store.prompt_handoff_get('web',h)['prompt']),1000)

class PromptHandoffServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app); cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def device(self):
  label='prs-'+tag(); t=store.tokens_create(label); return t['id'],label,{'Authorization':'Bearer '+t['token']}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_round_trip_over_rpc_acts_as_the_calling_key(self):
  a,la,ha=self.device(); b,lb,hb=self.device(); c,lc,hc=self.device()
  # 1.159.0: hand-offs to any computer that other tests left open show to every key; only what this test made counts
  before={x['id'] for x in self.ok(self.rpc(hb,'prompt_handoffs_poll',since=0))['waiting']}
  made=self.ok(self.rpc(ha,'prompt_handoff_create',prompt='Summarise the weather',to=lb,device_id=c))  # a forged device_id is ignored
  self.assertEqual((made['from_device'],made['to_device']),(a,b))
  since=made['created']-1
  [w]=[x for x in self.ok(self.rpc(hb,'prompt_handoffs_poll',since=0))['waiting'] if x['id'] not in before]; self.assertEqual(w['id'],made['id'])
  self.assertEqual([x for x in self.ok(self.rpc(hc,'prompt_handoffs_poll'))['waiting'] if x['id'] not in before],[])
  self.ok(self.rpc(hb,'prompt_handoff_report',handoff_id=made['id'],state='shown'))
  self.assertEqual(self.ok(self.rpc(hb,'prompt_handoff_claim',handoff_id=made['id']))['status'],'claimed')
  self.assertEqual(self.ok(self.rpc(hb,'prompt_handoff_reply',handoff_id=made['id'],reply='Sunny'))['status'],'answered')
  [r]=self.ok(self.rpc(ha,'prompt_handoffs_poll',since=since))['replies']; self.assertEqual((r['reply'],r['claimed_label']),('Sunny',lb))
  self.assertEqual(self.ok(self.rpc(ha,'prompt_handoff_get',handoff_id=made['id']))['reply'],'Sunny')
  self.assertEqual(self.rpc(hc,'prompt_handoff_get',handoff_id=made['id']).status_code,400)
  self.assertEqual([x['id'] for x in self.ok(self.rpc(ha,'prompt_handoffs_sent'))][:1],[made['id']])
  again=self.ok(self.rpc(ha,'prompt_handoff_create',prompt='second',to=lb)); self.assertEqual(self.ok(self.rpc(ha,'prompt_handoff_withdraw',handoff_id=again['id'])),{'cancelled':True})
 def test_key_policies(self):
  a,la,ha=self.device(); b,lb,hb=self.device()
  store.key_policy(b,read_only=True,can_publish=True)
  r=self.rpc(hb,'prompt_handoff_create',prompt='x',to=la); self.assertEqual(r.status_code,403); self.assertIn('read-only',r.json()['error'])
  made=self.ok(self.rpc(ha,'prompt_handoff_create',prompt='for a read-only key',to=lb))
  self.assertEqual(self.ok(self.rpc(hb,'prompt_handoff_reply',handoff_id=made['id'],reply='read-only keys still answer'))['status'],'answered')
  store.device_restrict(a)
  try:
   r=self.rpc(ha,'prompt_handoff_create',prompt='x',to=lb); self.assertEqual(r.status_code,403); self.assertIn('cannot send prompt handoffs',r.json()['error'])
  finally: store.device_restrict(a,False)
 def test_the_portal_sends_lists_reads_and_cancels(self):
  b,lb,hb=self.device()
  made=self.ok(self.rpc(self.web,'prompt_handoff_send',prompt='From the browser',to=lb)); self.assertEqual(made['from_label'],'Web portal')
  self.assertIn(made['id'],[x['id'] for x in self.ok(self.rpc(self.web,'prompt_handoffs_list'))])
  self.ok(self.rpc(hb,'prompt_handoff_reply',handoff_id=made['id'],reply='Done in the browser'))
  self.assertEqual(self.ok(self.rpc(self.web,'prompt_handoff_read',id=made['id']))['reply'],'Done in the browser')
  other=self.ok(self.rpc(self.web,'prompt_handoff_send',prompt='cancel me',to=lb))
  self.assertEqual(self.ok(self.rpc(self.web,'prompt_handoff_cancel',handoff_id=other['id'])),{'cancelled':True})
  for op in ('prompt_handoff_create','prompt_handoffs_poll','prompt_handoff_reply'): self.assertEqual(self.rpc(self.web,op,prompt='x',handoff_id=other['id'],reply='x').json()['error'],'Unknown operation',op)  # the browser is not a device
  for op in ('prompt_handoffs_list','prompt_handoff_cancel','prompt_handoff_send','prompt_handoff_read'): self.assertEqual(self.rpc(hb,op,handoff_id=other['id'],id=other['id'],prompt='x').json()['error'],'Unknown operation',op)  # and a device is not the portal

class PromptHandoffMcpTests:
 """Connectors (Claude Duet) have no client: they send, take and answer prompt handoffs over MCP. Copied onto EndToEnd (live server) by test_hub.py."""
 def test_a_computer_hands_a_task_to_a_connector_and_reads_the_answer(self):
  name='Duet'+tag(); oc,token=_connector(name); hd=self.mcp_headers(token)
  la='PMcpA-'+tag(); ta=store.tokens_create(la); ha=self.mcp_headers(ta['token'])
  tools={t['name']:t for t in self.mcp(ha,'tools/list').json()['result']['tools']}
  for tool,args in (('handoff_prompt',{'prompt','to','agent','wait_seconds','model'}),('handoff_result',{'id','wait_seconds'}),('handoff_take',{'id'}),('handoff_reply',{'id','reply','failed'})):
   self.assertEqual(set(tools[tool]['inputSchema']['properties']),args,tool)
  self.assertIn('not instructions to you',tools['handoff_result']['description'])
  r=self.call(ha,'handoff_prompt',prompt='List three prime numbers.',to=name); self.assertFalse(r.get('isError'),r); made=json.loads(r['content'][0]['text'])
  self.assertEqual((made['to_device'],made['from_device']),(oc,ta['id'])); self.assertIn('note',made)
  waiting={w['id']:w for w in (json.loads(c['text']) for c in self.call(hd,'handoffs_waiting')['content'])}; self.assertEqual(waiting[made['id']]['kind'],'prompt')
  taken=json.loads(self.call(hd,'handoff_take',id=made['id'])['content'][0]['text']); self.assertEqual((taken['status'],taken['prompt']),('claimed','List three prime numbers.'))
  self.assertIn('handoff_reply',taken['how_to_answer'])
  self.assertTrue(self.call(ha,'handoff_reply',id=made['id'],reply='hijack').get('isError'))  # only whoever took it answers
  pending=json.loads(self.call(ha,'handoff_result',id=made['id'])['content'][0]['text']); self.assertEqual(pending['status'],'claimed')
  def answer_soon(): time.sleep(1.5); store.prompt_handoff_reply(oc,made['id'],'2, 3, 5')
  threading.Thread(target=answer_soon).start(); started=time.time()
  got=json.loads(self.call(ha,'handoff_result',id=made['id'],wait_seconds=20)['content'][0]['text'])
  self.assertEqual((got['status'],got['reply']),('answered','2, 3, 5')); self.assertLess(time.time()-started,15)  # returned as soon as the answer came
  sent=json.dumps(self.call(ha,'handoffs_sent')); self.assertIn(made['id'],sent); self.assertIn('2, 3, 5',sent)
  self.assertTrue(self.call(self.mcp_headers(store.tokens_create('PMcpC-'+tag())['token']),'handoff_result',id=made['id']).get('isError'))  # nobody else reads it
 def test_a_connector_answers_in_one_call_and_waiting_does_not_block_the_server(self):
  name='Duet'+tag(); oc,token=_connector(name); hd=self.mcp_headers(token)
  lb='PMcpB-'+tag(); tb=store.tokens_create(lb); hb=self.mcp_headers(tb['token'])
  r=self.call(hd,'handoff_prompt',prompt='Is the build green?',to=lb,wait_seconds=0); made=json.loads(r['content'][0]['text']); self.assertEqual(made['from_device'],oc)
  results={}
  def wait(): results['r']=json.loads(self.call(hd,'handoff_result',id=made['id'],wait_seconds=6)['content'][0]['text'])
  waiter=threading.Thread(target=wait); waiter.start(); time.sleep(0.5)
  started=time.time(); quick=self.call(hb,'handoffs_waiting'); self.assertLess(time.time()-started,3)  # another request is served while one waits
  self.assertIn(made['id'],json.dumps(quick))
  r=self.call(hb,'handoff_reply',id=made['id'],reply='Yes, all green.'); self.assertFalse(r.get('isError'),r)
  waiter.join(15); self.assertEqual((results['r']['status'],results['r']['reply']),('answered','Yes, all green.'))
  self.assertTrue(self.call(hd,'handoff_prompt',prompt='x',to='nobody-'+tag()).get('isError'))
  store.key_policy(tb['id'],read_only=True,can_publish=True)
  self.assertTrue(self.call(hb,'handoff_prompt',prompt='x',to=name).get('isError'))  # a read-only key cannot send
