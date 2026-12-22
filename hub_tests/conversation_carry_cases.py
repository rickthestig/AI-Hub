"""Carry a conversation to another computer (hubstore/conversation_carry.py, client/aihubclient/conversation_carry.py; docs/conversation-carry.md):
off until the project allows it and the receiving computer publishes a key; the hub keeps only sealed content it cannot open, gives it once to
the client that claimed the handoff and was sealed for, and deletes it then, or when the handoff ends; between one person's keys only."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
from hub_tests.fixtures import client
import re, types, zlib
import store
from hubstore import admins as _admins, guardrails as _guardrails, redact as _hub_redact, conversation_carry as _cc
from hubweb import operations
__all__=['ConversationCarryStoreTests','ConversationCarryClientTests']

def _carry():
 spec=importlib.util.spec_from_file_location('aihubclient.conversation_carry',ROOT/'client'/'aihubclient'/'conversation_carry.py')
 mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod
CARRY=_carry()
def _fp(): return sha(os.urandom(8))
def _bind(device_id,fingerprint):
 with store.connect() as c: c.execute('UPDATE tokens SET fingerprint=?,enrolled=? WHERE id=?',(fingerprint,time.time(),device_id))
def _public(private): return CARRY._b64(CARRY.public_of(private))

class ConversationCarryStoreTests(unittest.TestCase):
 def setUp(self):
  t=tag(); self.p=store.create_project('Carry '+t)['id']; save(self.p,{'a.txt':'x'},'first')
  self.a,self.b,self.b2,self.c=(store.tokens_create(f'{n}-{t}')['id'] for n in ('Laptop','Desk','Desk agent','Other'))
  self.fpb=_fp(); _bind(self.b,self.fpb); _bind(self.b2,self.fpb); self.pcb='pc-'+self.fpb[:12]
  self.kb,self.kb2=os.urandom(32),os.urandom(32)
 def handoff(self,to=None): return store.handoff_create(self.a,self.p,self.pcb if to is None else to)['id']
 def sealed(self,body=b'hello',recipients=None):
  key=os.urandom(32); blob=CARRY.seal(key,body)
  wrapped={d:CARRY.wrap_key(key,pub) for d,pub in (recipients or {self.b:_public(self.kb)}).items()}
  return dict(wrapped=wrapped,content=base64.b64encode(blob).decode(),sha256=sha(blob),meta={'format':'aihub-carry-v1','kind':'file','lines':3,'redacted':{'API key (sk-)':1}}),key
 def test_the_operations_are_wired_for_the_right_callers(self):
  import server
  for op in ('conversation_key_set','handoff_conversation_keys','handoff_conversation_put','handoff_conversation_get'):
   self.assertIn(op,operations.DEVICE); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.ADMIN); self.assertIn(op,server.COMPUTER_ONLY)
  for op in ('conversation_carry_get','conversation_carry_set','conversation_carry_withdraw'):
   self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE)
  self.assertIn('conversation_carry_get',operations.UNAUDITED); self.assertNotIn('conversation_carry_set',operations.UNAUDITED)
  self.assertIn('conversation_carry_get',_admins.ROLE_OPS['auditor']); self.assertNotIn('conversation_carry_set',_admins.ROLE_OPS['security'])
  self.assertIn('handoff_conversation_put',_guardrails.HANDOFF_OPS)
 def test_off_by_default_and_each_switch_is_needed(self):
  h=self.handoff()
  r=store.handoff_conversation_keys(self.a,h); self.assertFalse(r['allowed']); self.assertIn('owner has not turned on',r['why'])
  with self.assertRaisesRegex(ValueError,'owner has not turned on'): store.handoff_conversation_put(self.a,h,'claude',**self.sealed()[0])
  store.conversation_carry_set(self.p,True)
  r=store.handoff_conversation_keys(self.a,h); self.assertFalse(r['allowed']); self.assertIn('carry accept on',r['why'])   # nobody there accepts
  store.conversation_key_set(self.b,_public(self.kb))
  r=store.handoff_conversation_keys(self.a,h); self.assertTrue(r['allowed']); self.assertEqual([x['device'] for x in r['recipients']],[self.b])
  store.conversation_key_set(self.b2,_public(self.kb2))
  self.assertEqual({x['device'] for x in store.handoff_conversation_keys(self.a,h)['recipients']},{self.b,self.b2})   # each client of that computer
  anyone=store.handoff_create(self.a,self.p,'')['id']
  self.assertIn('named computer',store.handoff_conversation_keys(self.a,anyone)['why'])
  self.assertIn('No such handoff',store.handoff_conversation_keys(self.c,anyone)['why'])   # only its sender asks
  store.conversation_key_set(self.b,''); store.conversation_key_set(self.b2,'')
  self.assertFalse(store.handoff_conversation_keys(self.a,self.handoff())['allowed'])
  for bad in ('x'*43+'!','short',5):
   with self.assertRaises(ValueError): store.conversation_key_set(self.b,bad)
  with self.assertRaisesRegex(ValueError,'computer key'): store.conversation_key_set('web',_public(self.kb))
 def test_sent_once_fetched_once_by_the_client_that_claimed_it(self):
  store.conversation_carry_set(self.p,True); store.conversation_key_set(self.b,_public(self.kb))
  h=self.handoff(); args,key=self.sealed(b'the whole conversation')
  for change,why in (({'sha256':'0'*64},'does not match'),({'content':'not base64!'},'base64'),({'wrapped':{self.c:'x'}},'may not have it'),
                     ({'meta':{'format':'other'}},'meta.format'),({'wrapped':{}},'wrapped')):
   with self.assertRaisesRegex(ValueError,why): store.handoff_conversation_put(self.a,h,'claude',**dict(args,**change))
  with self.assertRaisesRegex(ValueError,'agent'): store.handoff_conversation_put(self.a,h,'bad agent',**args)
  with self.assertRaisesRegex(ValueError,'No such handoff'): store.handoff_conversation_put(self.c,h,'claude',**args)   # not its sender
  with unittest.mock.patch.object(_cc,'CC_MAX',10):
   with self.assertRaisesRegex(ValueError,'too big'): store.handoff_conversation_put(self.a,h,'claude',**args)
  r=store.handoff_conversation_put(self.a,h,'claude',**args); self.assertEqual((r['saved'],r['recipients']),(True,[self.label(self.b)]))
  [row]=[x for x in store.handoffs_pending(self.b) if x['id']==h]
  self.assertEqual((row['conversation']['agent'],row['conversation']['state']),('claude','waiting')); self.assertNotIn('content',row['conversation'])
  self.assertNotIn('the whole conversation',json.dumps(store.conversation_carry_get(self.p)))
  with self.assertRaisesRegex(ValueError,'Claim the handoff first'): store.handoff_conversation_get(self.b,h)
  store.handoff_claim(self.b,h)
  with self.assertRaisesRegex(ValueError,'Claim the handoff first'): store.handoff_conversation_get(self.b2,h)
  got=store.handoff_conversation_get(self.b,h)
  blob=base64.b64decode(got['content']); self.assertEqual(sha(blob),got['sha256'])
  self.assertEqual(CARRY.unseal(CARRY.unwrap_key(got['wrapped'],self.kb),blob),b'the whole conversation')
  with self.assertRaisesRegex(ValueError,'no longer be fetched'): store.handoff_conversation_get(self.b,h)
  with store.connect() as c: row=c.execute('SELECT content,state,fetched_by FROM conv_carry WHERE handoff=?',(h,)).fetchone()
  self.assertEqual((row['content'],row['state'],row['fetched_by']),(None,'fetched',self.b))   # deleted once fetched; the record stays
 def label(self,key):
  with store.connect() as c: return c.execute('SELECT label FROM tokens WHERE id=?',(key,)).fetchone()[0]
 def test_a_sealed_copy_for_another_client_is_not_given_out(self):
  store.conversation_carry_set(self.p,True); store.conversation_key_set(self.b,_public(self.kb)); store.conversation_key_set(self.b2,_public(self.kb2))
  h=self.handoff(); args,_=self.sealed(recipients={self.b2:_public(self.kb2)})
  store.handoff_conversation_put(self.a,h,'claude',**args); store.handoff_claim(self.b,h)
  with self.assertRaisesRegex(ValueError,'another client'): store.handoff_conversation_get(self.b,h)
 def test_content_goes_when_the_handoff_ends_the_setting_goes_off_or_it_is_withdrawn(self):
  store.conversation_carry_set(self.p,True); store.conversation_key_set(self.b,_public(self.kb))
  first=self.handoff(); store.handoff_conversation_put(self.a,first,'claude',**self.sealed()[0])
  second=self.handoff()   # supersedes the first
  store.handoff_conversation_put(self.a,second,'codex',**self.sealed()[0])
  states={r['handoff']:r['state'] for r in store.conversation_carry_get(self.p)['recent']}
  self.assertEqual((states[first],states[second]),('superseded','waiting'))
  store.conversation_carry_withdraw(second)
  with self.assertRaisesRegex(ValueError,'No conversation is waiting'): store.conversation_carry_withdraw(second)
  third=self.handoff(); store.handoff_conversation_put(self.a,third,'claude',**self.sealed()[0])
  self.assertEqual(store.conversation_carry_set(self.p,False)['withdrawn'],1)
  with store.connect() as c: left=c.execute("SELECT COUNT(*) FROM conv_carry WHERE project=? AND content IS NOT NULL",(self.p,)).fetchone()[0]
  self.assertEqual(left,0)
  store.conversation_carry_set(self.p,True); old=self.handoff(); store.handoff_conversation_put(self.a,old,'claude',**self.sealed()[0])
  with store.connect() as c: c.execute('UPDATE conv_carry SET made=? WHERE handoff=?',(time.time()-_cc.CC_HOURS*3600-5,old))
  self.assertEqual({r['handoff']:r['state'] for r in store.conversation_carry_get(self.p)['recent']}[old],'expired')
 def test_only_between_one_persons_keys(self):
  store.conversation_carry_set(self.p,True); store.conversation_key_set(self.b,_public(self.kb))
  with store.connect() as c: c.execute('INSERT INTO token_users(token,user,set_at) VALUES(?,?,?)',(self.b,'u_someone_else_'+tag(),time.time()))
  try:
   h=self.handoff(); r=store.handoff_conversation_keys(self.a,h)
   self.assertFalse(r['allowed']); self.assertEqual(r['recipients'],[])
   with self.assertRaisesRegex(ValueError,'may not have it'): store.handoff_conversation_put(self.a,h,'claude',**self.sealed()[0])
  finally:
   with store.connect() as c: c.execute('DELETE FROM token_users WHERE token=?',(self.b,))
 def test_the_portal_list_and_the_setting(self):
  self.assertFalse(store.conversation_carry_get(self.p)['projects'][0]['allowed'])
  store.conversation_carry_set(self.p,True)
  self.assertIn(self.p,[x['project'] for x in store.conversation_carry_get()['projects']])
  for bad in (('nope',True),(self.p,'yes'),('',True)):
   with self.assertRaises(ValueError): store.conversation_carry_set(*bad)
  from starlette.testclient import TestClient
  import server
  web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
  r=TestClient(server.app).post('/api/rpc',json={'op':'conversation_carry_set','args':{'project_id':self.p,'allowed':False}},headers=web)
  self.assertEqual(r.status_code,200,r.text)
  self.assertTrue(any(a['operation']=='conversation_carry_set' and a['target']==self.p for a in store.audit_list()))
 def test_the_client_patterns_are_the_hubs(self):
  spec=importlib.util.spec_from_file_location('carry_redact_copy',ROOT/'client'/'aihubclient'/'carry_redact.py')
  mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
  self.assertEqual([(k,n,p.pattern,p.flags) for k,n,p in mod.KNOWN_FORMATS],[(k,n,p.pattern,p.flags) for k,n,p in _hub_redact.KNOWN_FORMATS])
  self.assertEqual([p.pattern for p,_r in mod._PATTERNS],[p.pattern for p,_r in _hub_redact._PATTERNS])
  sample='Authorization: Bearer abcdefgh12345 sk-'+'A'*30+' https://u:pw@host password=hunter22'
  self.assertEqual(mod.redact(sample),_hub_redact.redact(sample))

class ConversationCarryClientTests(unittest.TestCase):
 """Two computers end to end through the real hub store: a Claude Code conversation with a secret and the sending folder in it goes from
 one to the other; the hub keeps only what it cannot read; the other computer gets it cleaned, with its own folder in it, as the
 conversation its pickup carries on."""
 def setUp(self):
  t=tag(); self.p=store.create_project('Carry e2e '+t)['id']; save(self.p,{'a.txt':'x'},'first')
  self.a,self.b=(store.tokens_create(f'{n}-{t}')['id'] for n in ('Sender','Receiver'))
  base=Path(tempfile.mkdtemp()).resolve(); self.base=base
  self.root_a=base/'a'/'proj'; self.root_b=base/'b'/'work'/'proj'
  for r in (self.root_a,self.root_b): (r/'.aihub').mkdir(parents=True); client.save(r/'.aihub'/'state.json',{'project':self.p,'revision':1,'manifest':{}})
  self.env=unittest.mock.patch.dict(os.environ,{'CLAUDE_CONFIG_DIR':str(base/'claude-a')}); self.env.start(); self.addCleanup(self.env.stop)
 def ms(self,device,config):
  ns=types.SimpleNamespace(aihub=client,SESSION_ID=re.compile(r'[A-Za-z0-9][\w.:-]{0,127}'),LAST_SESSION='--last--',CONVERSATIONS='conversations.json')
  def hub(op,**a): return getattr(store,op)(device,**a)
  ns.hub=hub; ns.load_config=lambda: {}; ns.registry=lambda conf=None: {}
  ns.remembered=[]
  ns.remember_conversation=lambda root,agent,session='',cwd='',transcript='': ns.remembered.append((agent,session,str(cwd),transcript))
  ns.config=config
  return ns
 def test_a_claude_conversation_goes_from_one_computer_to_the_other(self):
  secret='sk-'+'Z'*40
  session='5b0c-carry-'+tag()
  tdir=self.base/'claude-a'/'projects'/CARRY.claude_folder_name(self.root_a); tdir.mkdir(parents=True)
  lines=[{'type':'user','cwd':str(self.root_a),'sessionId':session,'message':{'role':'user','content':f'use the key {secret} and edit {self.root_a}/a.txt'}},
         {'type':'assistant','cwd':str(self.root_a),'message':{'role':'assistant','content':[{'type':'thinking','thinking':f'the key is {secret}','signature':'sig'},
          {'type':'thinking','thinking':'plain thought','signature':'sig2'},{'type':'text','text':'done'}]}}]
  (tdir/f'{session}.jsonl').write_text('\n'.join(json.dumps(x) for x in lines)+'\n',encoding='utf-8')
  client.save(self.root_a/'.aihub'/'conversations.json',{'claude':{'session':session,'at':time.time(),'cwd':str(self.root_a),'transcript':str(tdir/f'{session}.jsonl')}})
  sender=self.ms(self.a,None); receiver=self.ms(self.b,None)
  conf_b=self.base/'b-config.json'; client.save(conf_b,{'url':'http://unused.invalid','token':'aih_unused'})
  with unittest.mock.patch.object(client,'CONFIG',conf_b):
   self.assertTrue(CARRY.accept(receiver,True))
   self.assertEqual(oct((conf_b.with_name(CARRY.KEY_FILE)).stat().st_mode&0o777),'0o600')
  h=store.handoff_create(self.a,self.p,self.b)['id']
  self.assertIn('owner has not turned on',CARRY.send(sender,self.root_a,self.p,h))
  store.conversation_carry_set(self.p,True)
  said=CARRY.send(sender,self.root_a,self.p,h); self.assertIn('goes with it',said); self.assertIn('thinking block',said)
  with store.connect() as c: stored=c.execute('SELECT content,meta FROM conv_carry WHERE handoff=?',(h,)).fetchone()
  raw=base64.b64decode(stored['content'])
  for plain in (secret.encode(),b'edit',str(self.root_a).encode()): self.assertNotIn(plain,raw)   # sealed: nothing readable
  self.assertGreaterEqual(json.loads(stored['meta'])['redacted'].get('API key (sk-)',0),1)
  [row]=[x for x in store.handoffs_pending(self.b) if x['id']==h]; claimed=store.handoff_claim(self.b,h)
  with unittest.mock.patch.object(client,'CONFIG',conf_b), unittest.mock.patch.dict(os.environ,{'CLAUDE_CONFIG_DIR':str(self.base/'claude-b')}):
   agent,msg=CARRY.receive(receiver,self.root_b,claimed)
  self.assertEqual(agent,'claude'); self.assertIn('Carried over',msg)
  dest=self.base/'claude-b'/'projects'/CARRY.claude_folder_name(self.root_b)/f'{session}.jsonl'
  got=[json.loads(x) for x in dest.read_text(encoding='utf-8').splitlines()]
  self.assertEqual(got[0]['cwd'],str(self.root_b)); self.assertIn(f'{self.root_b}/a.txt',got[0]['message']['content'])
  self.assertNotIn(secret,dest.read_text(encoding='utf-8')); self.assertIn('[redacted]',got[0]['message']['content'])
  self.assertEqual([b.get('thinking') for b in got[1]['message']['content'] if b['type']=='thinking'],['plain thought'])   # the changed one left out
  self.assertEqual(receiver.remembered,[('claude',session,str(self.root_b),str(dest))])
  with self.assertRaisesRegex(ValueError,'no longer be fetched'): store.handoff_conversation_get(self.b,h)
  with unittest.mock.patch.object(client,'CONFIG',conf_b):
   self.assertFalse(CARRY.accept(receiver,False)); self.assertFalse(conf_b.with_name(CARRY.KEY_FILE).exists())
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM conv_carry_keys WHERE device=?',(self.b,)).fetchone())
