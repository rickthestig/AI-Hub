"""Project and hub-wide memories: store, HTTP and MCP."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

class MemoryStoreTests(unittest.TestCase):
 def test_project_and_hub_wide_scopes(self):
  p=store.create_project('Mem scope '+tag())['id']; other=store.create_project('Mem other '+tag())['id']; n='pref-'+tag()
  store.memory_save(p,'build','Run make test')
  store.memory_save('',n,'User prefers tabs',hub_wide=True,author='web')
  rows=store.memory_search(p)
  self.assertIn(('build',False,p),[(r['name'],r['hub_wide'],r['project_id']) for r in rows])
  self.assertIn((n,True,''),[(r['name'],r['hub_wide'],r['project_id']) for r in rows])
  self.assertNotIn('project',rows[0])  # scoped() keys on `project`: hub-wide rows must survive it for a restricted key
  self.assertIn(n,[r['name'] for r in store.memory_search(other)])  # every project sees the hub-wide memory
  self.assertNotIn('build',[r['name'] for r in store.memory_search(other)])  # but not another project's
  self.assertEqual([r['name'] for r in store.memory_search('',n)],[n])  # no project: hub-wide only
  self.assertEqual(store.memory_search(p,'TABS')[0]['name'],n)  # case-insensitive substring
  store.memory_save('',n,'User prefers spaces',hub_wide=True); self.assertEqual(store.memory_search('',n)[0]['body'],'User prefers spaces')  # same name replaces
 def test_scope_must_be_explicit(self):
  with self.assertRaisesRegex(ValueError,'hub_wide=true'): store.memory_save('','x','y')  # an empty project id never silently means hub-wide
  p=store.create_project('Mem both '+tag())['id']
  with self.assertRaisesRegex(ValueError,'not both'): store.memory_save(p,'x','y',hub_wide=True)
  with self.assertRaises(ValueError): store.memory_save('','x','y',hub_wide='yes')
  with self.assertRaises(ValueError): store.memory_save('','','y',hub_wide=True)
  with self.assertRaises(ValueError): store.memory_save('','x','z'*12001,hub_wide=True)
  with self.assertRaisesRegex(ValueError,'not found'): store.memory_delete('','missing-'+tag(),hub_wide=True)
 def test_delete_catalog_and_project_deletion(self):
  p=store.create_project('Mem del '+tag())['id']; n='keep-'+tag()
  store.memory_save(p,'gone','soon'); store.memory_save('',n,'stays',hub_wide=True)
  cat=store.memory_catalog()
  self.assertIn((n,True,''),[(r['name'],r['hub_wide'],r['project_id']) for r in cat])
  self.assertTrue(any(r['project_id']==p and r['project_name'].startswith('Mem del') for r in cat))
  store.project_delete(p,confirm=p)
  self.assertFalse(any(r['project_id']==p for r in store.memory_catalog()))  # project memories go with the project
  self.assertIn(n,[r['name'] for r in store.memory_search('',n)])  # hub-wide ones stay
  store.memory_delete('',n,hub_wide=True); self.assertEqual(store.memory_search('',n),[])
 def test_permissions(self):
  p=store.create_project('Mem perm '+tag())['id']
  hub={'project_id':'','name':'n','body':'b','hub_wide':True}; proj={'project_id':p,'name':'n','body':'b'}
  plain=store.tokens_create('mem plain '+tag())['id']
  for op in store.MEMORY_OPS: store.authorize(plain,op,hub)  # default keys may publish
  reader=store.tokens_create('mem reader '+tag())['id']; store.key_policy(reader,True,True)
  nopub=store.tokens_create('mem nopub '+tag())['id']; store.key_policy(nopub,False,False)
  limited=store.tokens_create('mem limited '+tag())['id']; store.device_restrict(limited,True); store.access_grant(p,limited,True)
  for key in (reader,nopub,limited):
   for op in store.MEMORY_OPS:
    with self.subTest(key=key,op=op), self.assertRaises(store.Forbidden): store.authorize(key,op,hub)
  store.authorize(nopub,'memory_save',proj)  # without publishing, project memories still work
  store.authorize(limited,'memory_save',proj); store.authorize(limited,'memory_search',{'project_id':p})
  store.memory_save('','shared-'+tag(),'visible',hub_wide=True)
  rows=store.scoped(limited,'memory_search',store.memory_search(p)); self.assertTrue(any(r['hub_wide'] for r in rows))  # a restricted key still reads hub-wide
  with self.assertRaises(store.Forbidden): store.authorize(reader,'memory_save',proj)
  store.authorize(reader,'memory_search',{'project_id':p})
  store.project_protect(p,True)
  try:
   with self.assertRaises(store.Forbidden): store.authorize(plain,'memory_delete',{'project_id':p,'name':'n'})  # protected project: delete is a write
   store.authorize(plain,'memory_save',hub)  # protection of one project does not touch hub-wide memories
  finally: store.project_protect(p,False)
class MemoryServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app); cls.key=store.tokens_create('mem-site '+tag()); cls.h={'Authorization':'Bearer '+cls.key['token']}
  cls.web_post={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_rpc_author_catalog_and_admin_only(self):
  n='rpc-mem-'+tag()
  r=self.rpc(self.h,'memory_save',project_id='',name=n,body='hello',hub_wide=True,author='forged'); self.assertEqual(r.status_code,200,r.text)
  row=self.rpc(self.h,'memory_search',query=n).json()[0]; self.assertEqual((row['author'],row['hub_wide']),(self.key['label'],True))  # the key, not the caller
  self.assertEqual(self.rpc(self.h,'memory_catalog').status_code,400)  # admin-only
  cat=self.http.post('/api/rpc',json={'op':'memory_catalog','args':{}},headers=self.web_post); self.assertEqual(cat.status_code,200)
  self.assertIn(n,[m['name'] for m in cat.json()])
  self.assertFalse(any(a['operation']=='memory_catalog' for a in store.audit_list()))  # viewing the tab is not an audited change
  r=self.http.post('/api/rpc',json={'op':'memory_save','args':{'project_id':'','name':n,'body':'edited','hub_wide':True}},headers=self.web_post); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(self.rpc(self.h,'memory_search',query=n).json()[0]['author'],'web')
  self.assertEqual(self.rpc(self.h,'memory_save',project_id='',name='x',body='y').status_code,400)  # scope must be explicit
  self.assertEqual(self.rpc(self.h,'memory_delete',project_id='',name=n,hub_wide=True).status_code,200)
  self.assertEqual(self.rpc(self.h,'memory_search',query=n).json(),[])
 def test_no_publish_key_refused_over_http(self):
  k=store.tokens_create('mem-nopub '+tag()); store.key_policy(k['id'],False,False); h={'Authorization':'Bearer '+k['token']}
  self.assertEqual(self.rpc(h,'memory_save',project_id='',name='x',body='y',hub_wide=True).status_code,403)
class MemoryMcpTests:
 """Memory tools over the real /mcp endpoint (mixed into EndToEnd like SkillMcpTests)."""
 def test_mcp_memory_tools(self):
  key=store.tokens_create('mem-mcp '+tag()); h=self.mcp_headers(key['token'])
  tools=self.mcp(h,'tools/list').json()['result']['tools']; names={t['name'] for t in tools}
  self.assertTrue({'memory_save','memory_search','memory_delete'}<=names); self.assertNotIn('memory_catalog',names)
  schema=[t for t in tools if t['name']=='memory_save'][0]['inputSchema']['properties']
  self.assertIn('hub_wide',schema); self.assertNotIn('author',schema)  # the author cannot be set by the caller
  n='mcp-mem-'+tag()
  self.assertFalse(self.call(h,'memory_save',project_id='',name=n,body='over mcp',hub_wide=True).get('isError'))
  found=json.dumps(self.call(h,'memory_search',project_id='',query=n)); self.assertIn('over mcp',found); self.assertIn(key['label'],found)
  self.assertTrue(self.call(h,'memory_save',project_id='',name=n,body='x').get('isError'))  # no silent hub-wide write
  self.assertFalse(self.call(h,'memory_delete',project_id='',name=n,hub_wide=True).get('isError'))
  r=self.mcp(h,'initialize',{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'t','version':'1'}}); self.assertIn('hub_wide',r.json()['result']['instructions'])
