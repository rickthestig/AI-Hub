"""Access rules: protected projects and restricted keys, over HTTP and MCP."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

class AccessServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app); cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def device(self,fp=None):
  label='acc-'+tag(); t=store.tokens_create(label); h={'Authorization':'Bearer '+t['token']}
  if fp: h['X-AIHub-Fingerprint']=fp
  return t['id'],label,h
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_protected_project_is_read_only_for_keys_without_a_grant(self):
  a,la,ha=self.device(); b,lb,hb=self.device(); p=store.create_project('protected '+tag())['id']; q=store.create_project('open '+tag())['id']; save(p,{'a.txt':'one'}); save(p,{'a.txt':'two'})
  for op,args in (('project_protect',dict(project_id=p)),('access_grant',dict(project_id=p,device_id=a)),('device_restrict',dict(id=b)),('access_list',{})):
   r=self.rpc(ha,op,**args); self.assertEqual((r.status_code,r.json()['error']),(400,'Unknown operation'),op)  # only the portal sets access
  self.assertEqual(self.ok(self.rpc(self.web,'project_protect',project_id=p)),{'protected':True})
  self.assertEqual({r['id']:r['protected'] for r in self.ok(self.rpc(ha,'list_projects')) if r['id'] in (p,q)},{p:True,q:False})
  writes=(('checkpoint',dict(project_id=p,base_revision=2,summary='no',files={'a.txt':enc('three')})),('restore_revision',dict(project_id=p,revision=1,base_revision=2)),('task_create',dict(project_id=p,target=b)))
  for op,args in writes:
   r=self.rpc(ha,op,**args); self.assertEqual(r.status_code,403,op); self.assertIn('protected',r.json()['error'])
  self.assertEqual((store.get_project(p)['revision'],store.tasks_list(p)),(2,[]))
  self.assertEqual(self.ok(self.rpc(ha,'get_project',project_id=p))['revision'],2); self.assertEqual(self.ok(self.rpc(ha,'read_file',project_id=p,path='a.txt',include_base64=False))['text'],'two')  # reading is not affected
  self.assertEqual(self.ok(self.rpc(ha,'checkpoint',project_id=q,base_revision=0,summary='elsewhere',files={'a':enc('1')}))['revision'],1)  # other projects stay writable
  self.assertEqual(self.ok(self.rpc(self.web,'access_grant',project_id=p,device_id=b)),{'granted':True})
  self.assertEqual(self.ok(self.rpc(hb,'checkpoint',project_id=p,base_revision=2,summary='granted',files={'a.txt':enc('three')}))['revision'],3)
  self.assertEqual(self.ok(self.rpc(hb,'restore_revision',project_id=p,revision=1,base_revision=3))['revision'],4); self.assertEqual(self.ok(self.rpc(hb,'task_create',project_id=p,target=a))['status'],'pending')
  self.assertEqual(self.rpc(ha,'checkpoint',project_id=p,base_revision=4,summary='no',files={'a.txt':enc('x')}).status_code,403)  # a grant is per key
  self.assertEqual(self.ok(self.rpc(self.web,'checkpoint',project_id=p,base_revision=4,summary='portal',files={'a.txt':enc('web')}))['revision'],5)  # the portal is never limited
  self.assertEqual(self.ok(self.rpc(self.web,'restore_revision',project_id=p,revision=1,base_revision=5))['revision'],6); self.assertEqual(self.ok(self.rpc(self.web,'task_create',project_id=p,target=a))['status'],'pending')
  acc=self.ok(self.rpc(self.web,'access_list',project_id=p)); self.assertIn(p,acc['protected']); self.assertEqual(acc['grants'],[{'project':p,'device':b,'label':lb}])
  self.assertEqual(self.rpc(self.web,'access_grant',project_id=p,device_id='nope').status_code,400); self.assertEqual(self.rpc(self.web,'project_protect',project_id='nope').status_code,400)
  self.assertEqual(self.ok(self.rpc(self.web,'access_grant',project_id=p,device_id=b,granted=False)),{'granted':False})
  self.assertEqual(self.rpc(hb,'checkpoint',project_id=p,base_revision=6,summary='no',files={'a.txt':enc('x')}).status_code,403)
  self.assertEqual(self.ok(self.rpc(self.web,'project_protect',project_id=p,protected=False)),{'protected':False})
  self.assertEqual(self.ok(self.rpc(ha,'checkpoint',project_id=p,base_revision=6,summary='open again',files={'a.txt':enc('x')}))['revision'],7)
  self.assertFalse([r for r in self.ok(self.rpc(ha,'list_projects')) if r['id']==p][0]['protected']); self.assertNotIn(p,self.ok(self.rpc(self.web,'access_list'))['protected'])
 def test_restricted_key_sees_and_uses_only_its_granted_projects(self):
  a,la,ha=self.device(); o,lo,ho=self.device(); t=tag(); p1,p2=(store.create_project(f'restricted {n} {t}')['id'] for n in (1,2)); both={p1,p2}
  for p in (p1,p2): save(p,{'a.txt':'x'},'word'+t); store.task_create(p,o); store.handoff_create(o,p)
  h2=[h['id'] for h in store.handoffs_list(p2)][0]
  def seen(h):
   pick=lambda op,key='project',**kw:{r[key] for r in self.ok(self.rpc(h,op,**kw))}&both
   return (pick('list_projects','id'),pick('search_context',query='word'+t),pick('handoffs_list'),pick('tasks_list'),pick('handoffs_pending') if h is ha else both)
  self.assertEqual(seen(ha),(both,)*5)
  self.assertEqual(self.ok(self.rpc(self.web,'device_restrict',id=a)),{'restricted':True}); self.ok(self.rpc(self.web,'access_grant',project_id=p1,device_id=a))
  self.assertEqual(seen(ha),({p1},)*5); self.assertEqual(seen(ho),(both,)*5); self.assertEqual(seen(self.web),(both,)*5)
  denied=(('get_project',dict(project_id=p2)),('read_file',dict(project_id=p2,path='a.txt')),('search_context',dict(query='word'+t,project_id=p2)),('handoffs_list',dict(project_id=p2)),('tasks_list',dict(project_id=p2)),('project_stats',dict(project_id=p2)),
   ('diff_revisions',dict(project_id=p2,a=1)),('checkpoint',dict(project_id=p2,base_revision=1,summary='no',files={'a.txt':enc('y')})),('handoff_create',dict(project_id=p2)),('handoff_claim',dict(handoff_id=h2)),('handoff_report',dict(handoff_id=h2,state='shown')),
   ('home_claim',dict(project_id=p2)),('create_project',dict(name='not allowed '+t)))
  for op,args in denied:
   r=self.rpc(ha,op,**args); self.assertEqual(r.status_code,403,(op,r.text))
  self.assertEqual((store.get_project(p2)['revision'],store.handoffs_list(p2)[0]['status']),(1,'pending')); self.assertFalse([r for r in store.list_projects() if r['name']=='not allowed '+t])
  self.assertEqual(self.ok(self.rpc(ha,'get_project',project_id=p1))['revision'],1); self.assertEqual(self.ok(self.rpc(ha,'checkpoint',project_id=p1,base_revision=1,summary='mine',files={'a.txt':enc('y')}))['revision'],2)
  self.assertEqual(self.ok(self.rpc(ha,'handoff_create',project_id=p1,to=lo))['to_device'],o)
  rows={r['id']:(r['restricted'],r['grants']) for r in self.ok(self.rpc(self.web,'tokens_list'))}; self.assertEqual((rows[a],rows[o]),((True,[p1]),(False,[])))
  acc=self.ok(self.rpc(self.web,'access_list')); self.assertIn(a,acc['restricted']); self.assertNotIn(o,acc['restricted']); self.assertIn({'project':p1,'device':a,'label':la},acc['grants'])
  self.assertEqual(self.rpc(self.web,'device_restrict',id='nope').status_code,400)
  self.assertEqual(self.ok(self.rpc(self.web,'device_restrict',id=a,restricted=False)),{'restricted':False})
  self.assertEqual(seen(ha)[:4],(both,)*4); self.assertEqual(self.ok(self.rpc(ha,'get_project',project_id=p2))['revision'],1); self.assertIn('id',self.ok(self.rpc(ha,'create_project',name='allowed again '+t)))
  self.assertFalse([r for r in self.ok(self.rpc(self.web,'tokens_list')) if r['id']==a][0]['restricted'])
 def test_revoking_a_key_and_deleting_a_project_remove_their_access_rows(self):
  a,la,ha=self.device(); b,lb,hb=self.device(); p,q=(store.create_project('access rows '+tag())['id'] for _ in range(2))
  for x in (p,q): store.project_protect(x); store.access_grant(x,a); store.access_grant(x,b)
  store.device_restrict(a); self.assertEqual({(g['project'],g['device']) for g in store.access_list(p)['grants']},{(p,a),(p,b)})  # the per-project form lists that project only
  self.ok(self.rpc(self.web,'tokens_revoke',id=a)); acc=store.access_list()
  self.assertEqual(([g['project'] for g in acc['grants'] if g['device']==a],sorted(g['project'] for g in acc['grants'] if g['device']==b)),([],sorted([p,q]))); self.assertNotIn(a,acc['restricted'])
  self.assertTrue(self.ok(self.rpc(self.web,'project_delete',project_id=p,confirm=p))['deleted']); acc=store.access_list()
  self.assertNotIn(p,acc['protected']); self.assertIn(q,acc['protected']); self.assertEqual([g['project'] for g in acc['grants'] if g['device']==b],[q])
  with store.connect() as c: self.assertEqual([c.execute(f'SELECT count(*) FROM {t} WHERE project=?',(p,)).fetchone()[0] for t in ('protected','grants')],[0,0])
  self.assertEqual([r for r in store.tokens_list() if r['id']==b][0]['grants'],[q])
 def test_handoff_reports_over_http_act_as_the_authenticated_key(self):
  a,la,ha=self.device(); b,lb,hb=self.device(); c,lc,hc=self.device(); p=store.create_project('report http '+tag())['id']; save(p,{'a':'1'})
  h=self.ok(self.rpc(ha,'handoff_create',project_id=p,to=b))['id']
  self.assertEqual(self.rpc(hc,'handoff_report',handoff_id=h,state='shown',device_id=b).status_code,400)  # c cannot report as b
  self.assertEqual(self.rpc(ha,'handoff_report',handoff_id=h,state='shown',device_id=b).status_code,400); self.assertEqual(self.rpc(hb,'handoff_report',handoff_id=h,state='seen').status_code,400)
  self.assertEqual(self.ok(self.rpc(hb,'handoff_report',handoff_id=h,state='shown',device_id=a)),{'reported':True})
  self.assertEqual([x['my_state'] for x in self.ok(self.rpc(hb,'handoffs_pending')) if x['id']==h],['shown'])
  mine=self.ok(self.rpc(ha,'handoffs_sent',device_id=b)); self.assertEqual([(x['id'],x['progress'],x['reports'][0]['label']) for x in mine],[(h,'shown',lb)])
  self.assertEqual(self.ok(self.rpc(hb,'handoffs_sent',device_id=a)),[])
  for op in ('handoffs_sent','handoff_report'): self.assertEqual(self.rpc(self.web,op,handoff_id=h,state='shown').json()['error'],'Unknown operation')  # the browser is not a device
 def test_client_files_carry_package_modules_when_the_client_is_split(self):
  import shutil, tempfile, unittest.mock as um
  from hubweb import clients
  did,label,h=self.device(sha(os.urandom(6)))
  with tempfile.TemporaryDirectory() as tmp:  # a copy of client/, so the test never writes into the source tree (the deploy gate mounts it read-only)
   folder=Path(tmp)/'aihubclient'; sub=folder/'sub'; sub.mkdir(parents=True)
   for name in clients.CLIENT_FILES: shutil.copyfile(ROOT/'client'/name,Path(tmp)/name)
   (folder/'zz_test.py').write_bytes(b'X = 1\n'); (sub/'zz_sub.py').write_bytes(b'Y = 2\n'); (sub/'notes.txt').write_bytes(b'not code')
   with um.patch.object(clients,'CLIENT_DIR',Path(tmp)):
    files=self.ok(self.rpc(h,'client_files'))['files']
    self.assertEqual(sorted(n for n in files if n.startswith('aihubclient/')),['aihubclient/sub/zz_sub.py','aihubclient/zz_test.py'])
    self.assertEqual(files['aihubclient/zz_test.py']['text'],'X = 1\n'); self.assertEqual(files['aihubclient/zz_test.py']['sha256'],sha(b'X = 1\n'))
    again=self.ok(self.rpc(h,'client_files',have={'aihubclient/zz_test.py':sha(b'X = 1\n')}))['files']; self.assertEqual(again['aihubclient/zz_test.py'],{'sha256':sha(b'X = 1\n')})
  self.assertFalse((ROOT/'client'/'aihubclient'/'zz_test.py').exists())  # the real package (aihubclient/tasks.py) is untouched; nothing was written into the source tree
 def test_client_files_and_the_update_hint(self):
  from hubweb import clients
  from device_bundle import pointed_here   # the files go out naming this hub (hub 1.85.0)
  here=ROOT/'client'; did,label,h=self.device(sha(os.urandom(6))); digest={n:sha(pointed_here((here/n).read_bytes())) for n in (*clients.CLIENT_FILES,*clients.package_files())}
  self.assertIn('aihubclient/tasks.py',digest)  # the package modules go out with the two programs
  got=self.ok(self.rpc(h,'client_files')); self.assertEqual((got['client'],self.server.client_version()),(client.CLIENT,client.CLIENT)); self.assertEqual(set(got['files']),set(digest))
  for n,f in got['files'].items(): self.assertEqual((f['sha256'],sha(f['text'].encode())),(digest[n],digest[n]),n)
  part=self.ok(self.rpc(h,'client_files',have={'aihub.py':digest['aihub.py'],'modelswitch.py':'0'*64}))['files']
  self.assertEqual(part['aihub.py'],{'sha256':digest['aihub.py']}); self.assertEqual(sha(part['modelswitch.py']['text'].encode()),digest['modelswitch.py'])
  self.assertEqual({n:set(f) for n,f in self.ok(self.rpc(h,'client_files',have=digest))['files'].items()},{n:{'sha256'} for n in digest})
  self.assertEqual(self.ok(self.rpc(self.web,'client_files',have=digest))['client'],client.CLIENT); self.assertEqual(self.http.post('/api/rpc',json={'op':'client_files','args':{}}).status_code,401)
  newer='aihub-%d.0'%(self.server._version(client.CLIENT)[0]+1)
  for op in ('device_register','device_enroll'):
   old=self.ok(self.rpc(h,op,info={'hostname':'upd','client':'aihub-1.2'})); self.assertEqual(old['latest_client'],client.CLIENT,op); self.assertIn('aihub.py update',old['update']); self.assertIn(client.CLIENT,old['update']); self.assertIn('aihub-1.2',old['update'])
   self.assertEqual(old.get('hub'),self.server.VERSION if op=='device_register' else None)   # 1.265.0: the client tells a hub that changed anew what it can do
   self.assertIn('update',self.ok(self.rpc(h,op,info={'hostname':'upd'})),op)  # a client too old to say its version
   for same in (client.CLIENT,newer):
    r=self.ok(self.rpc(h,op,info={'hostname':'upd','client':same})); self.assertEqual(r['latest_client'],client.CLIENT,op); self.assertNotIn('update',r,(op,same))
  self.assertIn('computer',self.ok(self.rpc(h,'device_enroll',info={'client':client.CLIENT})))  # the enrollment answer itself is unchanged
class AccessMcpTests:
 """The access rules through the MCP tools, on the live end-to-end server."""
 def test_mcp_tools_follow_protection_and_restriction(self):
  lr,lf=f'mcpR-{tag()}',f'mcpF-{tag()}'; tr,tf=store.tokens_create(lr),store.tokens_create(lf); hr,hf=self.mcp_headers(tr['token']),self.mcp_headers(tf['token'])
  tools={t['name']:t['inputSchema']['properties'] for t in self.mcp(hr,'tools/list').json()['result']['tools']}
  old={'list_projects','create_project','get_project','read_file','search_context','diff_revisions','skill_search','skill_get','skill_read_file','skill_publish','computers_list','checkpoint','restore_revision','handoff_to_device','handoffs_waiting'}
  self.assertTrue(old|{'handoffs_sent'}<=set(tools),old-set(tools))
  for name,props in tools.items(): self.assertNotIn('ctx',props,name); self.assertNotIn('auth',props,name); self.assertNotIn('device_id',props,name)
  for name,arg in (('get_project','project_id'),('get_project','revision'),('read_file','path'),('create_project','name'),('search_context','query'),('diff_revisions','a'),('handoffs_sent','limit')): self.assertIn(arg,tools[name],name)
  self.assertEqual(tools['list_projects'],{})
  t=tag(); p1,p2=(store.create_project(f'mcp access {n} {t}')['id'] for n in (1,2))
  for p in (p1,p2): save(p,{'a.txt':'one'},'mcpword'+t)
  text=lambda r:json.dumps(r)
  both=text(self.call(hr,'list_projects')); self.assertIn(p1,both); self.assertIn(p2,both)
  store.device_restrict(tr['id']); store.access_grant(p1,tr['id']); store.project_protect(p1)
  listed=self.call(hr,'list_projects'); self.assertFalse(listed.get('isError'),listed); self.assertIn(p1,text(listed)); self.assertNotIn(p2,text(listed))
  free=text(self.call(hf,'list_projects')); self.assertIn(p1,free); self.assertIn(p2,free)
  found=text(self.call(hr,'search_context',query='mcpword'+t)); self.assertIn(p1,found); self.assertNotIn(p2,found)
  for tool,args in (('get_project',dict(project_id=p2)),('read_file',dict(project_id=p2,path='a.txt')),('diff_revisions',dict(project_id=p2,a=1)),('search_context',dict(query='mcpword'+t,project_id=p2)),('create_project',dict(name='mcp no '+t)),
   ('checkpoint',dict(project_id=p2,base_revision=1,summary='no',files={'a.txt':enc('x')})),('restore_revision',dict(project_id=p2,revision=1,base_revision=1)),('handoff_to_device',dict(project_id=p2))):
   r=self.call(hr,tool,**args); self.assertTrue(r.get('isError'),(tool,r)); self.assertNotIn('mcpword'+t,text(r).replace('mcpword'+t,'',1) if tool=='search_context' else text(r))
  self.assertFalse([r for r in store.list_projects() if r['name']=='mcp no '+t]); self.assertEqual((store.handoffs_list(p2),store.get_project(p2)['revision']),([],1))
  got=self.call(hr,'get_project',project_id=p1); self.assertFalse(got.get('isError'),got); self.assertIn('mcpword'+t,text(got))
  # p1 is protected: the granted key saves, the other key can read but not change it
  r=self.call(hf,'checkpoint',project_id=p1,base_revision=1,summary='ungranted',files={'a.txt':enc('two')}); self.assertTrue(r.get('isError'),r); self.assertIn('protected',text(r))
  self.assertTrue(self.call(hf,'restore_revision',project_id=p1,revision=1,base_revision=1).get('isError')); self.assertEqual(store.get_project(p1)['revision'],1)
  self.assertFalse(self.call(hf,'get_project',project_id=p1).get('isError')); self.assertFalse(self.call(hf,'read_file',project_id=p1,path='a.txt').get('isError'))
  r=self.call(hr,'checkpoint',project_id=p1,base_revision=1,summary='granted',files={'a.txt':enc('two')}); self.assertFalse(r.get('isError'),r); self.assertEqual((store.get_project(p1)['revision'],store.get_project(p1)['checkpoint']['auth']),(2,lr))
  r=self.call(hf,'checkpoint',project_id=p2,base_revision=1,summary='open',files={'a.txt':enc('two')}); self.assertFalse(r.get('isError'),r)  # an unprotected project is still open to an unrestricted key
  store.project_protect(p1,False); store.device_restrict(tr['id'],False)
  self.assertFalse(self.call(hf,'checkpoint',project_id=p1,base_revision=2,summary='lifted',files={'a.txt':enc('3')}).get('isError')); self.assertIn(p2,text(self.call(hr,'list_projects')))
 def test_mcp_handoffs_sent_and_waiting_respect_the_calling_key(self):
  la,lb=f'mcpS-{tag()}',f'mcpT-{tag()}'; ta,tb=store.tokens_create(la),store.tokens_create(lb); ha,hb=self.mcp_headers(ta['token']),self.mcp_headers(tb['token'])
  t=tag(); p1,p2=(store.create_project(f'mcp sent {n} {t}')['id'] for n in (1,2))
  for p in (p1,p2): save(p,{'a':'1'})
  made=[json.loads(self.call(ha,'handoff_to_device',project_id=p,to=lb,note=f'note{n}-{t}')['content'][0]['text'])['id'] for n,p in ((1,p1),(2,p2))]
  store.handoff_report(tb['id'],made[0],'opened','codex desktop')
  sent=self.call(ha,'handoffs_sent'); self.assertFalse(sent.get('isError'),sent); sent=json.dumps(sent)
  for want in (made[0],made[1],'opened','codex desktop',lb): self.assertIn(want,sent)
  self.assertNotIn(made[0],json.dumps(self.call(hb,'handoffs_sent')))  # b sent nothing
  newest=json.dumps(self.call(ha,'handoffs_sent',limit=1)); self.assertIn(made[1],newest); self.assertNotIn(made[0],newest)
  store.device_restrict(tb['id']); store.access_grant(p1,tb['id'])
  waiting=json.dumps(self.call(hb,'handoffs_waiting')); self.assertIn(f'note1-{t}',waiting); self.assertNotIn(f'note2-{t}',waiting)  # a restricted key is not offered other projects
  store.device_restrict(tb['id'],False); self.assertIn(f'note2-{t}',json.dumps(self.call(hb,'handoffs_waiting')))
