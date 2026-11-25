"""Server features: status, health, client updates, compatibility with older clients."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

class NewServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app); cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def device(self,label=None):
  label=label or 'dev-'+tag(); t=store.tokens_create(label); return t['id'],label,{'Authorization':'Bearer '+t['token']}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_checkpoint_and_restore_record_the_authenticated_writer(self):
  did,label,h=self.device(); p=self.ok(self.rpc(h,'create_project',name='stamp '+tag()))['id']
  r=self.ok(self.rpc(h,'checkpoint',project_id=p,base_revision=0,summary='by device',files={'a.txt':enc('one')},auth='someone',device='forged')); self.assertEqual(r['revision'],1)
  cp=store.get_project(p)['checkpoint']; self.assertEqual(cp['auth'],label); self.assertEqual(cp['device'],'forged')  # the free-text device is kept, the writer is not forgeable
  self.ok(self.rpc(h,'checkpoint',project_id=p,base_revision=1,summary='two',files={'a.txt':enc('two')}))
  self.ok(self.rpc(h,'restore_revision',project_id=p,revision=1,base_revision=2,auth='someone',device='forged')); self.assertEqual(store.get_project(p)['checkpoint']['auth'],label)
  self.ok(self.rpc(self.web,'checkpoint',project_id=p,base_revision=3,summary='by web',files={'a.txt':enc('web')},auth='someone')); self.assertEqual(store.get_project(p)['checkpoint']['auth'],'web')
  self.ok(self.rpc(self.web,'restore_revision',project_id=p,revision=1,base_revision=4,auth=label)); self.assertEqual(store.get_project(p)['checkpoint']['auth'],'web')
  self.assertEqual([h_['metadata']['auth'] for h_ in self.ok(self.rpc(h,'get_project',project_id=p))['history']],['web','web',label,label,label])  # shown in the summary history too
  self.assertEqual(self.rpc(h,'restore_revision',project_id=p,revision=1,base_revision=1).status_code,409)  # stale base is a conflict
 def test_revoked_key_is_rejected(self):
  did,label,h=self.device(); p=store.create_project('revoked '+tag())['id']; store.tokens_revoke(did)
  self.assertEqual(self.rpc(h,'list_projects').status_code,401)
 def test_read_ops_over_rpc(self):
  did,label,h=self.device(); t=tag(); p=store.create_project('rpc read '+t)['id']; save(p,{'a.txt':'one'},'s '+t,prompt='p'); save(p,{'a.txt':'two'},'t '+t)
  self.assertEqual(self.ok(self.rpc(h,'diff_revisions',project_id=p,a=1,path='a.txt'))['changed'],['a.txt'])
  self.assertNotIn('content_base64',self.ok(self.rpc(h,'read_file',project_id=p,path='a.txt',include_base64=False)))
  self.assertEqual(len(self.ok(self.rpc(h,'get_project',project_id=p,history_limit=1))['history']),1); self.assertEqual(self.ok(self.rpc(h,'project_stats',project_id=p))['revisions'],2)
  self.assertEqual([x['revision'] for x in self.ok(self.rpc(h,'search_context',query='s '+t,project_id=p))],[1])
  self.assertTrue([r for r in self.ok(self.rpc(h,'list_projects')) if r['id']==p][0]['last']['summary'].startswith('t '))
 def test_device_keys_cannot_call_admin_ops_but_web_can(self):
  did,label,h=self.device(); other,_,ho=self.device(); p=store.create_project('admin '+tag())['id']; save(p,{'a':'1'}); save(p,{'a':'2'}); hid=store.handoff_create(other,p)['id']
  calls=(('checkpoints_prune',dict(project_id=p,keep_last=1)),('project_archive',dict(project_id=p)),('project_delete',dict(project_id=p,confirm=p)),('handoff_cancel',dict(handoff_id=hid)),('handoff_send',dict(project_id=p,note='x')))
  for op,args in calls:
   r=self.rpc(h,op,**args); self.assertEqual((r.status_code,r.json()['error']),(400,'Unknown operation'),op)
  self.assertEqual(store.get_project(p)['revision'],2); self.assertEqual(store.handoffs_list(p)[0]['status'],'pending'); self.assertFalse(store.get_project(p)['archived'])
  self.assertEqual(self.ok(self.rpc(self.web,'checkpoints_prune',project_id=p,keep_last=1))['revisions'],1)
  self.assertEqual(self.ok(self.rpc(self.web,'project_archive',project_id=p)),{'archived':True})
  sent=self.ok(self.rpc(self.web,'handoff_send',project_id=p,to=other,note='from the portal')); self.assertEqual((sent['from_device'],sent['from_label'],sent['to_device']),('web','Web portal',other))
  self.assertEqual(self.ok(self.rpc(self.web,'handoff_cancel',handoff_id=sent['id'])),{'cancelled':True})
  self.assertEqual(self.rpc(self.web,'project_delete',project_id=p).status_code,400)  # confirm is still required
  self.assertTrue(self.ok(self.rpc(self.web,'project_delete',project_id=p,confirm=p))['deleted'])
  self.assertEqual(self.rpc(self.web,'handoff_create',project_id=p).json()['error'],'Unknown operation')  # the browser is not a device
 def test_devices_cannot_spoof_the_device_id_of_handoff_operations(self):
  a,la,ha=self.device(); b,lb,hb=self.device(); c,lc,hc=self.device(); p=store.create_project('spoof '+tag())['id']; save(p,{'a':'1'})
  made=self.ok(self.rpc(ha,'handoff_create',project_id=p,to=lb,note='hi',device_id=b)); self.assertEqual((made['from_device'],made['to_device']),(a,b))  # device_id=b would have been "this computer"
  ids=lambda r:[x['id'] for x in r.json() if x['project']==p]
  self.assertEqual(ids(self.rpc(hb,'handoffs_pending',device_id=a)),[made['id']]); self.assertEqual(ids(self.rpc(ha,'handoffs_pending',device_id=b)),[]); self.assertEqual(ids(self.rpc(hc,'handoffs_pending',device_id=b)),[])
  self.assertEqual(self.rpc(hc,'handoff_claim',handoff_id=made['id'],device_id=b).status_code,400)  # c cannot claim b's handoff by naming b
  self.assertEqual(self.rpc(ha,'handoff_claim',handoff_id=made['id'],device_id=b).status_code,400)
  got=self.ok(self.rpc(hb,'handoff_claim',handoff_id=made['id'],device_id=a)); self.assertEqual(got['claimed_by'],b)
  self.assertEqual(self.rpc(hb,'handoff_claim',handoff_id=made['id']).status_code,400)  # already taken
  self.assertEqual(self.rpc(ha,'handoff_create',project_id=p,to=la).status_code,400)  # cannot hand off to itself
  self.assertEqual(self.rpc(ha,'handoff_create',project_id=p,note='x'*4001).status_code,400)
  self.assertEqual(self.rpc(ha,'handoff_create',project_id='nope',to=lb).status_code,400)
  self.assertEqual(self.rpc(ha,'handoffs_list',project_id=p).status_code,200)
 def test_hub_status_op_and_healthz(self):
  did,label,h=self.device(); t=tag(); p=store.create_project('Secret name '+t)['id']; st=self.ok(self.rpc(h,'hub_status'))
  self.assertEqual(st['version'],self.server.VERSION); self.assertEqual(st['projects'],store.hub_status()['projects']); self.assertIn('handoffs_pending',st)
  self.assertEqual(self.ok(self.rpc(self.web,'hub_status'))['version'],self.server.VERSION)
  self.assertEqual(self.http.post('/api/rpc',json={'op':'hub_status','args':{}}).status_code,401)
  r=self.http.get('/healthz'); self.assertEqual((r.status_code,r.json()),(200,{'ok':True})); self.assertEqual(r.text.replace(' ',''),'{"ok":true}')  # no credentials needed, nothing else in the body
  f=self.http.get('/healthz?full=1'); self.assertEqual(f.status_code,200); body=f.json(); self.assertTrue(body['ok']); self.assertEqual(body['version'],self.server.VERSION)
  self.assertIn('uptime',body); self.assertNotIn(t,f.text); self.assertNotIn(label,f.text); self.assertNotIn(p,f.text); self.assertFalse({'projects','devices','checkpoints','path'}&set(body))
  self.assertEqual(self.http.get('/healthz?full=0').json(),{'ok':True})
 def test_healthz_reports_503_when_the_database_fails(self):
  for kw in (dict(side_effect=sqlite3.OperationalError('disk I/O error')),dict(side_effect=RuntimeError('boom')),dict(return_value=False)):
   with unittest.mock.patch.object(store,'health',**kw):
    for url in ('/healthz','/healthz?full=1'):
     r=self.http.get(url); self.assertEqual(r.status_code,503,(kw,url)); self.assertIs(r.json()['ok'],False); self.assertNotIn('version',r.json()); self.assertNotIn('disk I/O',r.text); self.assertNotIn('boom',r.text)
  self.assertEqual(self.http.get('/healthz').status_code,200)
 def test_non_ascii_authorization_is_a_401_not_a_500(self):
  for value in ('Bearer café'.encode(),b'Bearer \xff\xfe\x80',b'\xc3\x28',b'Bearer web-secret\xff','Bearer wéb-secret'.encode(),b'Bearer \x80'*50):
   for method,url in (('post','/api/rpc'),('get','/api/blob/'+sha(b'q')),('put','/api/blob/'+sha(b'q'))):
    r=getattr(self.http,method)(url,headers={'Authorization':value}); self.assertEqual(r.status_code,401,(value,url)); self.assertEqual(r.json(),{'error':'Authentication required'})
  _,_,h=self.device(); r=self.http.post('/api/rpc',json={'op':'list_projects','args':{}},headers={**h,'X-AIHub-Fingerprint':'café'.encode()}); self.assertEqual(r.status_code,400)  # a bad fingerprint header is also a clean error
 def test_server_refuses_to_start_with_an_empty_web_token(self):
  import subprocess
  here=ROOT
  for content in ('','  \n\t\n'):
   d=tempfile.mkdtemp(); (Path(d)/'web-token').write_text(content); env={**os.environ,'AI_DATA':d,'WEB_TOKEN_FILE':str(Path(d)/'web-token'),'PYTHONDONTWRITEBYTECODE':'1'}
   r=subprocess.run([sys.executable,'-c','import server'],cwd=here,env=env,capture_output=True,text=True,timeout=60)
   self.assertNotEqual(r.returncode,0,r.stdout); self.assertIn('web token file is empty',r.stderr); self.assertIn('RuntimeError',r.stderr)
  d=tempfile.mkdtemp(); (Path(d)/'web-token').write_text('ok-token\n'); env={**os.environ,'AI_DATA':d,'WEB_TOKEN_FILE':str(Path(d)/'web-token')}
  r=subprocess.run([sys.executable,'-c','import server; print(server.WEB_TOKEN)'],cwd=here,env=env,capture_output=True,text=True,timeout=60); self.assertEqual((r.returncode,r.stdout.strip()),(0,'ok-token'),r.stderr)  # control: a real token starts fine
class NewBackendCompat:
 """Writer stamping over MCP and the sync client against the summary-form API, on the live end-to-end server."""
 def test_mcp_checkpoint_and_restore_record_the_key_label_and_hide_auth(self):
  label='mcp-'+tag(); h=self.mcp_headers(store.tokens_create(label)['token'])
  tools={t['name']:t for t in self.mcp(h,'tools/list').json()['result']['tools']}
  for name in ('checkpoint','restore_revision','handoff_to_device','handoffs_waiting','diff_revisions','computers_list'): self.assertIn(name,tools)
  self.assertIn('clients',json.dumps(self.call(h,'computers_list')))
  for name in ('checkpoint','restore_revision','handoff_to_device'):
   props=tools[name]['inputSchema']['properties']; self.assertNotIn('auth',props,name); self.assertNotIn('ctx',props,name); self.assertIn('project_id',props)
  self.assertIn('base_revision',tools['checkpoint']['inputSchema']['properties']); self.assertNotIn('device_id',tools['handoff_to_device']['inputSchema']['properties'])
  p=store.create_project('mcp '+tag())['id']
  r=self.call(h,'checkpoint',project_id=p,base_revision=0,summary='via mcp',device='forged',files={'a.txt':enc('one')},auth='someone'); self.assertFalse(r.get('isError'),r)
  cp=store.get_project(p)['checkpoint']; self.assertEqual((cp['auth'],cp['device']),(label,'forged'))
  r=self.call(h,'checkpoint',project_id=p,base_revision=1,summary='two',files={'a.txt':enc('two')}); self.assertFalse(r.get('isError'),r)
  r=self.call(h,'restore_revision',project_id=p,revision=1,base_revision=2); self.assertFalse(r.get('isError'),r); self.assertEqual(json.loads(r['content'][0]['text'])['revision'],3)
  cp=store.get_project(p)['checkpoint']; self.assertEqual((cp['auth'],cp['restored_from']),(label,1))
  d=self.call(h,'diff_revisions',project_id=p,a=1,b=2,path='a.txt'); self.assertFalse(d.get('isError'),d); self.assertIn('-one',d['content'][0]['text'])
 def test_mcp_handoff_uses_the_calling_key(self):
  la,lb=f'mcpA-{tag()}',f'mcpB-{tag()}'; ta,tb=store.tokens_create(la),store.tokens_create(lb); ha,hb=self.mcp_headers(ta['token']),self.mcp_headers(tb['token'])
  p=store.create_project('mcp handoff '+tag())['id']; save(p,{'a':'1'})
  r=self.call(ha,'handoff_to_device',project_id=p,to=lb,note='over mcp'); self.assertFalse(r.get('isError'),r); made=json.loads(r['content'][0]['text']); self.assertEqual((made['from_device'],made['to_device']),(ta['id'],tb['id']))
  self.assertTrue(self.call(ha,'handoff_to_device',project_id=p,to=la).get('isError'))  # self-handoff is refused
  self.assertIn('over mcp',json.dumps(self.call(hb,'handoffs_waiting'))); self.assertNotIn('over mcp',json.dumps(self.call(ha,'handoffs_waiting')))
 def test_client_matches_checkpoints_by_event_id_through_summary_history(self):
  ev='ev-'+tag(); (self.a/'n.txt').write_text('hello'); client.push(self.a,'first','P'*5000,'next steps','model-x',event_id=ev); first=client.scan(self.a)
  hist=client.api('get_project',project_id=self.project)['history']; self.assertEqual(len(hist),1)
  self.assertEqual(hist[0]['metadata']['event_id'],ev); self.assertNotIn('prompt',hist[0]['metadata']); self.assertNotIn('next_steps',hist[0]['metadata'])  # the server sends the summary form, not the prompt
  meta={'project_id':self.project,'base_revision':0,'event_id':ev}
  self.assertEqual(client.already_applied(meta,first),{'revision':1})  # the newest revision: found in the history, manifest taken from the same reply
  (self.a/'n.txt').write_text('changed'); client.push(self.a,'second'); self.assertEqual(store.get_project(self.project)['revision'],2)
  self.assertEqual(client.already_applied(meta,first),{'revision':1})  # no longer the newest: fetched by revision
  self.assertIsNone(client.already_applied(meta,client.scan(self.a)))  # same event but different content is not "already applied"
  self.assertIsNone(client.already_applied({**meta,'event_id':'other-'+ev},first)); self.assertIsNone(client.already_applied({**meta,'base_revision':1},first)); self.assertIsNone(client.already_applied({**meta,'event_id':''},first))
 def test_client_pull_and_push_still_work_with_the_new_server(self):
  (self.a/'x.txt').write_text('v1'); client.push(self.a,'one','prompt','next'); client.pull(self.b); self.assertEqual((self.b/'x.txt').read_text(),'v1')
  (self.b/'x.txt').write_text('v2'); client.push(self.b,'two'); client.pull(self.a); self.assertEqual((self.a/'x.txt').read_text(),'v2')
  got=store.get_project(self.project); self.assertEqual(got['revision'],2); self.assertEqual(got['checkpoint']['summary'],'two'); self.assertTrue(got['checkpoint']['auth'])  # the hub stamped the writer
  store.checkpoints_prune(self.project,keep_last=1,dry_run=False); (self.a/'x.txt').write_text('v3'); client.push(self.a,'three'); client.pull(self.b); self.assertEqual((self.b/'x.txt').read_text(),'v3')  # history pruned underneath: sync unaffected
