"""OpenCode for board workers (hub 1.131.0, client aihub-1.64.0; hubstore/opencode_setup.py, static/js/opencode-config.js,
client/aihubclient/worker_opencode_config.py, docs/opencode-config.md): the hub keeps the OpenCode config board workers use, in versions
(typed, from a file, or a draft from the AI setup on the free DeepSeek model), for all board work or one project; key files in versions,
sealed and never shown again, fetched only by the hub account's computer for board work it holds; the receiver mounts both read-only into
the OpenCode container and keeps the values out of what goes back."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, os, tempfile, unittest
from unittest import mock
from pathlib import Path
import store, server
from hubstore import opencode_setup as oc, admins, access, sealed
from hubstore.policy import Forbidden
from hubweb import operations, portal_login
from hub_tests.teamwork_users_cases import single
__all__=['OpenCodeConfigTests','OpenCodeKeyTests','OpenCodeWorkerTests','OpenCodeSetupTests','OpenCodeClientTests']
ROOT=Path(__file__).resolve().parents[1]
TOKEN='ghp_'+'a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8'
GOOD='''{
 // GitHub through its own MCP server
 "$schema": "https://opencode.ai/config.json",
 "model": "someone/else",
 "mcp": {"github": {"type": "remote", "url": "https://api.githubcopilot.com/mcp/",
   "headers": {"Authorization": "Bearer {file:/run/aihub-keys/GITHUB_TOKEN}"}},},
 "instructions": ["Use the project's own test command."],
}'''

def clear():
 with store.connect() as c:
  for t in ('opencode_configs','opencode_config_active','opencode_keys','opencode_key_pins','opencode_key_uses','opencode_setup_runs'): c.execute(f'DELETE FROM {t}')
class _Base(unittest.TestCase):
 def setUp(self):
  single(); clear(); self.addCleanup(clear)
  p=mock.patch.object(store,'mcp_try',lambda url,headers,timeout=0:(200,''))   # hub 1.136.0: no live MCP tries from the tests
  p.start(); self.addCleanup(p.stop)

class OpenCodeConfigTests(_Base):
 def test_a_config_is_checked_before_it_is_kept(self):
  k=store.opencode_config_check(GOOD)
  self.assertEqual(k['problems'],[]); self.assertEqual(k['dropped'],['model']); self.assertEqual(k['keys'],['GITHUB_TOKEN'])
  self.assertEqual(k['hosts'],['api.githubcopilot.com']); self.assertTrue(any('allow list' in w for w in k['warnings']))
  self.assertNotIn('model',json.loads(oc.config_check(GOOD)['config']))
  bad=lambda text: store.opencode_config_check(text)['problems']
  self.assertTrue(any('GitHub token' in p or 'key file' in p for p in bad('{"mcp":{"g":{"type":"remote","url":"https://x.example","headers":{"Authorization":"Bearer '+TOKEN+'"}}}}')))
  self.assertIn('empty',bad(' ')[0]); self.assertIn('Not valid JSON',bad('{"mcp": [')[0]); self.assertIn('one JSON object',bad('[1]')[0])
  self.assertIn('Hub\'s own',bad('{"mcp":{"ai-workspace":{"type":"local","command":["python3","aihub.py","mcp"]}}}')[0])
  self.assertIn('capital letters',bad('{"instructions":["{file:/run/aihub-keys/lower}"]}')[0])
  self.assertIn('KB',bad('{"x":"'+'a'*(oc.CONFIG_MAX)+'"}')[0])
  self.assertTrue(any('{env:API_KEY}' in w for w in store.opencode_config_check('{"mcp":{"x":{"type":"local","command":["x"],"environment":{"K":"{env:API_KEY}"}}}}')['warnings']))
  self.assertEqual(store.opencode_config_check('{"note":"a // not a comment, /* nor this */"}')['problems'],[])
 def test_versions_are_kept_and_any_can_be_put_back(self):
  one=store.opencode_config_save(GOOD,note='first')
  self.assertEqual((one['saved'],one['active']),(1,1)); self.assertEqual(one['text'],GOOD); self.assertEqual(one['owner'],'hub')
  two=store.opencode_config_save('{"instructions":["two"]}',use=False)
  self.assertEqual((two['saved'],two['active']),(2,1)); self.assertEqual([v['state'] for v in two['versions']],['draft','saved'])
  self.assertEqual(store.opencode_config_use(2)['active'],2); self.assertEqual(store.opencode_config_read(2)['text'],'{"instructions":["two"]}')
  self.assertEqual(store.opencode_config_use(1)['active'],1)   # roll back
  self.assertEqual(store.opencode_config_use(0)['active'],0)
  with self.assertRaisesRegex(ValueError,'No version'): store.opencode_config_use(9)
  with self.assertRaisesRegex(ValueError,'not a config|key file|token'): store.opencode_config_save('{"k":"'+TOKEN+'"}')
  with self.assertRaises(ValueError): store.opencode_config_save(GOOD,use='yes')
 def test_a_project_may_have_its_own_and_only_owners_set_it(self):
  pid=store.create_project('oc '+tag())['id']
  self.assertEqual(store.opencode_config_save('{"instructions":["p"]}',project_id=pid)['scope'],'project')
  self.assertEqual(store.opencode_config_get()['active'],0)
  with self.assertRaisesRegex(ValueError,'No such project'): store.opencode_config_get(project_id='nope')
  for op in ('opencode_config_get','opencode_config_save','opencode_key_put','opencode_setup_start'):
   self.assertTrue(admins.admin_may('owner',op)); self.assertFalse(admins.admin_may('security',op)); self.assertIn(op,admins.ADMIN_ACTOR_OPS)
  with self.assertRaises(Forbidden): store.opencode_config_get(_actor=dict(user='u',name='U',role='security'))
  self.assertEqual(store.opencode_config_get(project_id=pid,_actor=dict(user='u',name='U',role='owner'))['active'],1)

class OpenCodeKeyTests(_Base):
 def test_a_key_file_is_sealed_in_versions_and_never_shown(self):
  out=store.opencode_key_put('GITHUB_TOKEN',TOKEN,note='repo scope')
  self.assertEqual(out['version'],1)
  store.opencode_key_put('GITHUB_TOKEN',TOKEN+'2')
  with store.connect() as c: rows=c.execute('SELECT value FROM opencode_keys').fetchall()
  self.assertTrue(all(r[0].startswith(sealed.SEAL_PREFIX) and TOKEN not in r[0] for r in rows))
  view=store.opencode_config_get(); self.assertNotIn(TOKEN,json.dumps(view))
  [k]=view['keys']; self.assertEqual((k['name'],k['in_use'],k['pinned'],len(k['versions'])),('GITHUB_TOKEN',2,0,2))
  self.assertEqual(store.opencode_key_use('GITHUB_TOKEN',1)['keys'][0]['in_use'],1)
  with self.assertRaisesRegex(ValueError,'no version'): store.opencode_key_use('GITHUB_TOKEN',7)
  self.assertEqual(store.opencode_key_remove('GITHUB_TOKEN',1)['keys'][0]['pinned'],0)   # removing the pinned version unpins it
  self.assertEqual(store.opencode_key_remove('GITHUB_TOKEN')['removed'],1)
  with self.assertRaisesRegex(ValueError,'No such key'): store.opencode_key_remove('GITHUB_TOKEN')
  with self.assertRaisesRegex(ValueError,'capital letters'): store.opencode_key_put('lower',TOKEN)
  with self.assertRaisesRegex(ValueError,'KB'): store.opencode_key_put('BIG','x'*(oc.KEY_MAX+1))
 def test_adding_or_removing_a_key_needs_a_fresh_sign_in_and_the_portal_never_reads_one(self):
  self.assertTrue({'opencode_key_put','opencode_key_remove'}<=portal_login.STEPUP)
  self.assertFalse(any('fetch' in op for op in operations.ADMIN if op.startswith('opencode')))
  self.assertNotIn('opencode_key_put',operations.UNAUDITED)

def board_work(key,project='',background=True):
 h=store.prompt_handoff_create('web','# Board task\nDo the thing.',to=key,agent='opencode',background=background,project=project)
 store.prompt_handoff_claim(key,h['id']); return h['id']
class OpenCodeWorkerTests(_Base):
 def setUp(self):
  super().setUp(); self.k=store.tokens_create('oc worker '+tag())['id']; self.o=store.tokens_create('oc other '+tag())['id']
 def test_the_computer_holding_board_work_gets_the_config_and_its_keys(self):
  self.assertEqual(store.opencode_worker_config(self.k,board_work(self.k))['config'],'')   # none in use
  store.opencode_config_save(GOOD); store.opencode_key_put('GITHUB_TOKEN',TOKEN)
  hid=board_work(self.k)
  got=store.opencode_worker_config(self.k,hid)
  self.assertEqual((got['source'],got['version']),('account',1)); self.assertNotIn('model',json.loads(got['config']))
  self.assertEqual(got['keys'],[dict(name='GITHUB_TOKEN',on_hub=True)]); self.assertNotIn(TOKEN,json.dumps(got))
  keys=store.opencode_key_fetch(self.k,hid,['GITHUB_TOKEN','NOT_HERE'])
  self.assertEqual(keys['keys']['GITHUB_TOKEN'],dict(version=1,value=TOKEN)); self.assertEqual(keys['missing'],['NOT_HERE'])
  self.assertEqual(store.opencode_config_get()['keys'][0]['last_used']['device'],self.k)
  with self.assertRaises(Forbidden): store.opencode_key_fetch(self.o,hid,['GITHUB_TOKEN'])   # not its work
  with self.assertRaises(Forbidden): store.opencode_key_fetch('web',hid,['GITHUB_TOKEN'])
  store.prompt_handoff_reply(self.k,hid,'Done.')
  with self.assertRaises(Forbidden): store.opencode_key_fetch(self.k,hid,['GITHUB_TOKEN'])   # finished: the claim is over
 def test_a_project_config_comes_first_and_only_board_work_gets_keys(self):
  pid=store.create_project('oc '+tag())['id']
  store.opencode_config_save(GOOD); store.opencode_config_save('{"instructions":["project"]}',project_id=pid)
  self.assertEqual(json.loads(store.opencode_worker_config(self.k,board_work(self.k,project=pid))['config']),{'instructions':['project']})
  self.assertEqual(store.opencode_worker_config(self.k,board_work(self.k))['source'],'account')
  h=store.prompt_handoff_create('web','Hello',to=self.k,agent='opencode'); store.prompt_handoff_claim(self.k,h['id'])
  with self.assertRaisesRegex(Forbidden,'only to board work'): store.opencode_key_fetch(self.k,h['id'],['GITHUB_TOKEN'])
  hid=board_work(self.o); who=store.person_add('OpenCode person '+tag())['id']   # a real person: other tests read token_users
  with store.connect() as c: c.execute('INSERT INTO token_users(token,user,set_at) VALUES(?,?,?)',(self.o,who,0))
  try:
   with self.assertRaisesRegex(Forbidden,"person's computer"): store.opencode_key_fetch(self.o,hid,['GITHUB_TOKEN'])
  finally:
   with store.connect() as c: c.execute('DELETE FROM token_users WHERE token=?',(self.o,))
 def test_these_calls_are_for_a_computer_key_only(self):
  for op in ('opencode_worker_config','opencode_key_fetch'):
   self.assertIn(op,operations.DEVICE); self.assertIn(op,server.COMPUTER_ONLY); self.assertIn(op,access.READ_OPS); self.assertNotIn(op,operations.ADMIN)

class OpenCodeSetupTests(_Base):
 def setUp(self):
  super().setUp(); self.k=store.tokens_create('oc setup '+tag())['id']
  store.agent_models_report(self.k,{'opencode':{'name':'OpenCode','models':[oc.SETUP_MODEL],'unattended':True}})
 def answer(self,text):
  run=store.opencode_setup_start('GitHub for code and Sentry for errors')
  self.assertEqual(run['status'],'waiting'); self.assertTrue(run['free_model'])
  with store.connect() as c: hid=c.execute('SELECT handoff FROM opencode_setup_runs WHERE id=?',(run['id'],)).fetchone()[0]
  h=store.prompt_handoff_claim(self.k,hid)
  with store.connect() as c: row=c.execute('SELECT agent,model,prompt,background FROM prompt_handoffs WHERE id=?',(hid,)).fetchone()
  self.assertEqual((row['agent'],row['model'],row['background']),('opencode',oc.SETUP_MODEL,1))
  self.assertIn('GitHub for code and Sentry for errors',row['prompt']); self.assertIn('Never write a key',row['prompt'])
  self.assertEqual(store.opencode_setup_get(run['id'])['status'],'waiting')
  with self.assertRaisesRegex(Forbidden,'no key files'): store.opencode_key_fetch(self.k,hid,['GITHUB_TOKEN'])
  store.prompt_handoff_reply(self.k,hid,text)
  return store.opencode_setup_get(run['id'])
 def test_the_ai_setup_saves_a_draft_to_look_over(self):
  got=self.answer('Here it is.\n'+oc.SETUP_START+'\n```json\n{"model":"x","mcp":{"sentry":{"type":"remote","url":"https://mcp.sentry.dev/mcp","headers":{"Authorization":"Bearer {file:/run/aihub-keys/SENTRY_TOKEN}"}}}}\n```\n'+oc.SETUP_END+'\nAdd SENTRY_TOKEN.')
  self.assertEqual((got['status'],got['version']),('ready',1)); self.assertEqual(got['check']['keys'],['SENTRY_TOKEN']); self.assertEqual(got['check']['dropped'],['model'])
  view=store.opencode_config_get(); self.assertEqual((view['active'],view['versions'][0]['source'],view['versions'][0]['state']),(0,'ai','draft'))
  self.assertEqual(store.opencode_config_use(1)['active'],1)
 def test_an_answer_that_is_not_a_config_fails_the_run(self):
  got=self.answer('I could not do that.')
  self.assertEqual(got['status'],'failed'); self.assertIn('not a config',got['error']); self.assertEqual(store.opencode_config_get()['versions'],[])
 def test_the_setup_needs_services_without_keys_and_a_computer_with_opencode(self):
  with self.assertRaisesRegex(ValueError,'services'): store.opencode_setup_start('  ')
  with self.assertRaisesRegex(ValueError,'key or a password'): store.opencode_setup_start('GitHub with '+TOKEN)
  with self.assertRaisesRegex(ValueError,'not one of yours'): store.opencode_setup_start('GitHub',computer='nope')
  self.assertEqual(store.opencode_config_get()['computers'][0]['id'],self.k)

class OpenCodeClientTests(unittest.TestCase):
 def test_the_stack_files_take_the_config_and_keys_read_only(self):
  from client.aihubclient import worker_opencode_config as wc
  stack=ROOT/'deploy'/'opencode'
  self.assertTrue(wc.stack_ready(stack))
  compose=(stack/'compose.yaml').read_text(); start=(stack/'start.mjs').read_text()
  for line in ('${OPENCODE_USER_DIR:-./no-user-config}:/task/user-config:ro','${KEYS_DIR:-./no-keys}:/run/aihub-keys:ro','./start.mjs:/opt/worker/start.mjs:ro'): self.assertIn(line,compose)
  self.assertTrue((stack/'no-user-config').is_dir() and (stack/'no-keys').is_dir())
  for k in oc.HUB_OWNED: self.assertIn(f"'{k}'",start)
 def test_the_receiver_writes_private_files_and_keeps_values_out(self):
  from client.aihubclient import worker_opencode_config as wc
  calls=[]
  class Hub:
   def log(self,text): calls.append(('log',text))
   def api(self,op,**kw):
    calls.append((op,kw))
    if op=='opencode_worker_config': return dict(source='account',version=3,config='{"instructions":["x"]}',keys=[dict(name='GITHUB_TOKEN',on_hub=True),dict(name='LOCAL_ONE',on_hub=False)])
    return dict(keys={'GITHUB_TOKEN':dict(version=1,value=TOKEN)},missing=[])
  with tempfile.TemporaryDirectory() as d:
   cfg,keys,values=wc.prepare(Hub(),dict(id='h1',project='p'),ROOT/'deploy'/'opencode',d)
   self.assertEqual(json.loads((cfg/'opencode-user.json').read_text()),{'instructions':['x']})
   self.assertEqual((keys/'GITHUB_TOKEN').read_text(),TOKEN); self.assertFalse((keys/'LOCAL_ONE').exists())
   if os.name=='posix': self.assertEqual(oct((keys/'GITHUB_TOKEN').stat().st_mode&0o777),'0o600')
   self.assertEqual(values,[TOKEN]); self.assertEqual(calls[1],('opencode_key_fetch',dict(handoff_id='h1',names=['GITHUB_TOKEN'])))
   self.assertIn('missing: LOCAL_ONE',calls[-1][1])
  self.assertNotIn(TOKEN,wc.hide('token '+TOKEN,values)); self.assertTrue(wc.leaked('+ '+TOKEN,values)); self.assertFalse(wc.leaked('+ nothing',values))
  class Old:
   def api(self,op,**kw): raise RuntimeError('Unknown operation: '+op)
  self.assertEqual(wc.prepare(Old(),dict(id='h1'),ROOT,'/nonexistent'),(None,None,[]))
  with tempfile.TemporaryDirectory() as d:   # an older stack: the run goes on without the config
   self.assertEqual(wc.prepare(Hub(),dict(id='h1'),Path(d),d),(None,None,[]))
