"""Hub 1.115.0: each agent's own key under its computer's key (hubstore/agent_keys.py; tokens.token_auth_full; server.py COMPUTER_ONLY and
the audit trail's agent; key_hygiene._retire_in; client/aihub.py agent_keys_ensure and auth_headers)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
__all__=['AgentKeyStoreTests','AgentKeyServerTests']

def computer(name):
 """A computer's key, bound to its own signature, as an enrolled client has it: (key, secret, signature)."""
 k=store.tokens_create(name); fp=sha(name.encode())
 assert store.token_auth(k['token'],fp)[0]==k['id']
 store.device_enroll(k['id'],{'hostname':name})
 return k['id'],k['token'],fp

class AgentKeyStoreTests(unittest.TestCase):
 def test_an_agent_key_signs_in_as_its_computer_and_names_the_agent(self):
  kid,_,fp=computer('ak-pc-1')
  a=store.agent_key_issue(kid,'Claude')
  self.assertEqual(a['agent'],'claude'); self.assertTrue(a['token'].startswith('aih_')); self.assertTrue(a['id'].startswith('ak_'))
  self.assertEqual(store.token_auth_full(a['token'],fp),(kid,None,None,'claude'))
  self.assertEqual(store.token_auth(a['token'],fp),(kid,None,None))
  self.assertEqual(store.agent_key_of(a['token']),'claude')
  self.assertEqual(store.token_auth(a['token'],sha(b'another'))[1],403)   # the computer's signature, never another's
  self.assertEqual(store.token_auth(a['token'])[1],403)
  listed=store.agent_keys_list(kid); self.assertEqual([(r['agent'],r['state']) for r in listed],[('claude','active')]); self.assertIsNotNone(listed[0]['last_seen'])
  self.assertNotIn(a['token'],json.dumps(listed)); self.assertNotIn(a['token'],json.dumps(store.agent_keys_mine(kid)))
 def test_issuing_again_replaces_the_agents_key(self):
  kid,_,fp=computer('ak-pc-2')
  first=store.agent_key_issue(kid,'codex'); second=store.agent_key_issue(kid,'codex')
  self.assertEqual(store.token_auth(first['token'],fp)[1],401); self.assertEqual(store.token_auth(second['token'],fp)[0],kid)
  self.assertEqual(len(store.agent_keys_list(kid)),1)
 def test_revoke_blocks_until_allowed_again_and_leaves_the_computer_and_other_agents(self):
  kid,tok,fp=computer('ak-pc-3')
  claude=store.agent_key_issue(kid,'claude'); codex=store.agent_key_issue(kid,'codex')
  store.agent_key_revoke(claude['id'])
  self.assertEqual(store.token_auth(claude['token'],fp)[1],401)
  self.assertEqual(store.token_auth(codex['token'],fp)[0],kid); self.assertEqual(store.token_auth(tok,fp)[0],kid)
  with self.assertRaisesRegex(ValueError,'revoked'): store.agent_key_issue(kid,'claude')
  states={r['agent']:r['state'] for r in store.agent_keys_list(kid)}; self.assertEqual(states,{'claude':'revoked','codex':'active'})
  store.agent_key_allow(claude['id'])
  again=store.agent_key_issue(kid,'claude'); self.assertEqual(store.token_auth(again['token'],fp)[0],kid)
  with self.assertRaises(ValueError): store.agent_key_allow(again['id'])   # only a revoked key is allowed again
 def test_the_computers_key_going_takes_its_agents_keys(self):
  kid,_,fp=computer('ak-pc-4'); a=store.agent_key_issue(kid,'opencode')
  store.tokens_revoke(kid)
  self.assertEqual(store.token_auth(a['token'],fp)[1],401); self.assertEqual(store.agent_keys_list(kid),[])
 def test_replacing_the_computers_key_moves_its_agents_keys_when_the_old_one_retires(self):
  from hubstore import key_hygiene as kh
  kid,_,fp=computer('ak-pc-5'); a=store.agent_key_issue(kid,'claude')
  new=store.key_rotate_own(kid)['id']
  with store.connect() as c: c.execute('BEGIN IMMEDIATE'); kh._retire_in(c,kid,new)
  self.assertEqual(store.token_auth_full(a['token'],fp)[0],new)
  self.assertEqual([r['key'] for r in store.agent_keys_list(new)],[new])
 def test_refused_for_unbound_keys_apps_and_bad_names(self):
  loose=store.tokens_create('ak-loose')
  with self.assertRaisesRegex(ValueError,'not bound'): store.agent_key_issue(loose['id'],'claude')
  kid,_,_=computer('ak-pc-6')
  for bad in ('', 'Claude Code!', 'x'*41, 7):
   with self.assertRaises(ValueError): store.agent_key_issue(kid,bad)
  with self.assertRaises(ValueError): store.agent_key_issue('oc_app','claude')
  with self.assertRaises(ValueError): store.agent_key_revoke('nope')
 def test_an_agent_key_follows_its_computers_pause(self):
  kid,_,fp=computer('ak-pc-7'); a=store.agent_key_issue(kid,'claude')
  store.guardrail_key_set(kid,{'paused':True})
  try: self.assertEqual(store.token_auth(a['token'],fp)[1],403)
  finally: store.guardrail_key_set(kid,{'paused':None})
  self.assertEqual(store.token_auth(a['token'],fp)[0],kid)

class AgentKeyServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,raise_server_exceptions=False)
 def rpc(self,token,fp,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers={'Authorization':'Bearer '+token,'X-AIHub-Fingerprint':fp})
 def test_an_agent_key_works_but_may_not_make_keys_and_the_trail_names_it(self):
  kid,tok,fp=computer('ak-srv-1')
  r=self.rpc(tok,fp,'agent_key_issue',agent='claude'); self.assertEqual(r.status_code,200,r.text); a=r.json()
  self.assertEqual(self.rpc(a['token'],fp,'list_projects').status_code,200)
  for op,args in (('agent_key_issue',{'agent':'codex'}),('key_rotate_own',{}),('device_enroll',{'info':{}}),('agent_keys_mine',{})):
   self.assertEqual(self.rpc(a['token'],fp,op,**args).status_code,403,op)
  p=self.rpc(a['token'],fp,'create_project',name='agent key trail '+kid).json()
  entries=store.audit_trail_list(op='create_project',limit=20)['entries']
  mine=[e for e in entries if e['key']==kid]; self.assertTrue(mine); self.assertEqual(mine[0]['agent'],'claude')
  self.assertTrue(p.get('id'))
 def test_a_revoked_agent_key_is_turned_away(self):
  kid,tok,fp=computer('ak-srv-2')
  a=self.rpc(tok,fp,'agent_key_issue',agent='codex').json(); store.agent_key_revoke(a['id'])
  self.assertEqual(self.rpc(a['token'],fp,'list_projects').status_code,401)
  self.assertEqual(self.rpc(tok,fp,'list_projects').status_code,200)
