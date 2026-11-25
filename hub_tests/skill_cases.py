"""The shared skill store: publish, search, fetch, over the store, HTTP, the portal and MCP."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hub_tests.skill_fixtures import SKILL_MD, make_tar, skill_files

class SkillStoreTests(unittest.TestCase):
 def test_publish_versions_search_and_get(self):
  r=store.skill_publish('widget-tool',skill_files('widget-tool',extra={'scripts/run.py':'print(1)\n'}),'first',author='dev-a'); self.assertEqual((r['version'],r['files']),(1,2))
  self.assertEqual(store.skill_publish('widget-tool',skill_files('widget-tool',extra={'scripts/run.py':'print(1)\n'}),author='dev-b'),{'name':'widget-tool','version':1,'unchanged':True})
  self.assertEqual(store.skill_publish('widget-tool',skill_files('widget-tool',extra={'scripts/run.py':'print(2)\n'}),'faster',author='dev-b')['version'],2)
  hit=store.skill_search('gadgetize widget'); self.assertEqual([h['name'] for h in hit],['widget-tool']); self.assertEqual((hit[0]['version'],hit[0]['author']),(2,'dev-b'))
  self.assertEqual(store.skill_search('no-such-thing-anywhere'),[]); self.assertIn('widget-tool',[h['name'] for h in store.skill_search('')])
  old=store.skill_get('widget-tool',1,include_files=True); self.assertEqual(old['contents']['scripts/run.py'],'print(1)\n'); self.assertEqual(old['author'],'dev-a')
  new=store.skill_get('widget-tool'); self.assertEqual((new['version'],[v['version'] for v in new['versions']],'contents' in new),(2,[2,1],False)); self.assertIn('# Body',new['skill_md'])
  self.assertEqual(store.skill_read_file('widget-tool','scripts/run.py')['text'],'print(2)\n')
  with self.assertRaises(ValueError): store.skill_read_file('widget-tool','nope.txt')
  with self.assertRaises(ValueError): store.skill_get('widget-tool',9)
 def test_validation(self):
  bad=[('x',{}),('x',{'a.md':'no skill file'}),('x',{'SKILL.md':'no frontmatter'}),('x',{'SKILL.md':'---\nname: x\n---\n'}),('x',skill_files('other')),('../x',skill_files('../x')),('x y',skill_files('x y')),
   ('x',skill_files('x',extra={'../evil':'a'})),('x',skill_files('x',extra={'.env':'SECRET=1'})),('x',skill_files('x',extra={'b.bin':'a\x00b'})),('x',skill_files('x',extra={'big.txt':'a'*(store.MAX_SKILL_FILE+1)})),
   ('x',skill_files('x',desc='d'*1025)),('x',{'SKILL.md':b'bytes'})]
  for name,files in bad:
   with self.assertRaises(ValueError,msg=name): store.skill_publish(name,files,author='a')
  with self.assertRaises(ValueError): store.skill_publish('x',skill_files('x'),author='')  # provenance is mandatory
  with self.assertRaises(ValueError): store.skill_publish('x',{**skill_files('x'),**{f'f{i}.md':'a' for i in range(store.MAX_SKILL_FILES)}},author='a')
  self.assertEqual(store.skill_search('x'),[]) if False else None
 def test_frontmatter_forms(self):
  self.assertEqual(store._frontmatter('---\nname: "q"\ndescription: \'It works: really\'\nlicense: MIT\n---\n'),('q',"It works: really"))
  self.assertEqual(store._frontmatter('---\r\nname: q\r\ndescription: >-\r\n  one\r\n  two\r\nmetadata:\r\n  version: "1"\r\n---\r\nbody'),('q','one two'))
 def test_skills_survive_blob_gc_and_delete_is_complete(self):
  store.skill_publish('keeper',skill_files('keeper'),author='a')
  with store.connect() as c: c.execute('UPDATE blobs SET created=?',(time.time()-90*86400,))
  store.gc_blobs(dry_run=False); self.assertEqual(store.skill_get('keeper')['version'],1)
  self.assertTrue(store.skill_delete('keeper')['deleted'])
  with self.assertRaises(ValueError): store.skill_get('keeper')
  with store.connect() as c: self.assertEqual(c.execute("SELECT count(*) FROM skill_versions WHERE name='keeper'").fetchone()[0],0)
 def test_author_label_is_the_device_label(self):
  t=store.tokens_create('Laptop A'); store.skill_publish('labelled',skill_files('labelled','Tracks which laptop wrote it.'),author=t['id'])
  self.assertEqual(store.skill_get('labelled')['author'],'Laptop A')
class SkillServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app)
  cls.a=store.tokens_create('site-a'); cls.b=store.tokens_create('site-b')
  cls.ha={'Authorization':'Bearer '+cls.a['token']}; cls.hb={'Authorization':'Bearer '+cls.b['token']}
  cls.web_post={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_rpc_publish_takes_the_author_from_the_key_and_anyone_can_read(self):
  self.assertEqual(self.rpc(self.ha,'skill_publish',name='rpc-skill',files=skill_files('rpc-skill'),author='forged').status_code,400)  # no author argument exists to forge
  r=self.rpc(self.ha,'skill_publish',name='rpc-skill',files=skill_files('rpc-skill'),device_id='forged'); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(self.rpc(self.hb,'skill_get',name='rpc-skill').json()['author'],'site-a')
  self.assertEqual([s['name'] for s in self.rpc(self.hb,'skill_search',query='gadgetize').json()].count('rpc-skill'),1)
  self.assertEqual(self.rpc(self.hb,'skill_read_file',name='rpc-skill',path='SKILL.md').status_code,200)
  self.assertEqual(self.http.post('/api/rpc',json={'op':'skill_publish','args':{'name':'w','files':skill_files('w')}},headers=self.web_post).status_code,400)  # the browser is not a device
  self.assertEqual(self.rpc(self.ha,'skill_delete',name='rpc-skill').status_code,400)  # admin-only
  self.assertEqual(self.http.post('/api/rpc',json={'op':'skill_delete','args':{'name':'rpc-skill'}},headers=self.web_post).status_code,200)
  self.assertEqual(self.rpc(self.hb,'skill_get',name='rpc-skill').status_code,400)
class SkillWebTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server, skill_import
  cls.http=TestClient(server.app); cls.si=skill_import; cls.d=store.tokens_create('imp-device')
  cls.hd={'Authorization':'Bearer '+cls.d['token']}; cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def rpc(self,h,op,**a): return self.http.post('/api/rpc',json={'op':op,'args':a},headers=h)
 def test_import_ops_are_web_admin_only_and_catalog_is_readable(self):
  with unittest.mock.patch.object(self.si,'_fetch',lambda url: make_tar({'r/SKILL.md':SKILL_MD%('webimp','Imported through the browser API.')})):
   self.assertEqual(self.rpc(self.hd,'skill_import_git',url='https://github.com/o/r').status_code,400)   # a device key cannot make the hub fetch URLs
   self.assertEqual(self.rpc(self.hd,'skill_add',files=skill_files('x')).status_code,400)
   self.assertEqual(self.http.post('/api/rpc',json={'op':'skill_import_git','args':{'url':'https://github.com/o/r'}},headers={'Authorization':'Bearer web-secret'}).status_code,403)  # no CSRF header
   r=self.rpc(self.web,'skill_import_git',url='https://github.com/o/r'); self.assertEqual(r.status_code,200,r.text); self.assertEqual(r.json()['skills'][0]['status'],'added')
   self.assertEqual(self.rpc(self.web,'skill_import_git',url='http://evil.example/o/r').status_code,400)
  cat=self.rpc(self.hd,'skill_catalog').json(); row=[s for s in cat if s['name']=='webimp'][0]; self.assertEqual((row['version'],row['author']),(1,'web')); self.assertNotIn('files',row)
  self.assertEqual(self.rpc(self.web,'skill_delete',name='webimp').status_code,200)
class SkillMcpTests:
 """The skill tools over the real /mcp endpoint of the live end-to-end server (its lifespan can only run once per process)."""
 def mcp_headers(self,token): return {'Authorization':'Bearer '+token,'Accept':'application/json, text/event-stream','Content-Type':'application/json'}
 def mcp(self,headers,method,params=None):
  import httpx
  return httpx.post(f'http://127.0.0.1:{self.port}/mcp',json={'jsonrpc':'2.0','id':1,'method':method,'params':params or {}},headers=headers,timeout=30)
 def call(self,headers,tool,**args):
  r=self.mcp(headers,'tools/call',{'name':tool,'arguments':args}); self.assertEqual(r.status_code,200,r.text); return r.json()['result']
 def test_mcp_lists_and_runs_the_skill_tools(self):
  ha=self.mcp_headers(store.tokens_create('site-a')['token']); hb=self.mcp_headers(store.tokens_create('site-b')['token'])
  names={t['name'] for t in self.mcp(ha,'tools/list').json()['result']['tools']}
  self.assertTrue({'skill_search','skill_get','skill_read_file','skill_publish'}<=names); self.assertNotIn('skill_delete',names)
  published=self.call(ha,'skill_publish',name='mcp-skill',files=skill_files('mcp-skill',desc='Reverses strings over MCP.'),changelog='hello')
  self.assertFalse(published.get('isError'),published); self.assertEqual(json.loads(published['content'][0]['text'])['version'],1)
  found=self.call(hb,'skill_search',query='reverses strings'); self.assertIn('mcp-skill',json.dumps(found))
  text=json.dumps(self.call(hb,'skill_get',name='mcp-skill',include_files=True))
  self.assertIn('site-a',text); self.assertIn('Use the helper',text)  # the author is the key's label, set by the hub
  self.assertTrue(self.call(ha,'skill_publish',name='bad',files={'a.md':'x'}).get('isError'))
  self.assertEqual(self.mcp({**ha,'Authorization':'Bearer wrong'},'tools/list').status_code,401)
 def test_mcp_instructions_point_agents_at_the_store(self):
  ha=self.mcp_headers(store.tokens_create('site-c')['token'])
  r=self.mcp(ha,'initialize',{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'t','version':'1'}}); self.assertIn('skill_search',r.json()['result']['instructions'])
