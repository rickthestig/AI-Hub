"""Skill subscriptions, sync and usage (hubstore/skill_subs.py, usage in hubstore/skills.py), paged skill search, and the client's skill sync
(client/aihubclient/skills.py)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
from hub_tests.fixtures import client
from hub_tests.skill_fixtures import skill_files
import store, types
__all__=['SkillSubscriptionTests','SkillSearchPagingTests','SkillSyncClientTests','SkillSyncMcpTests']
SECURITY='Security audit: scan code for vulnerabilities, leaked secrets and injection flaws.'
def publish(name,desc='Follows the hub for a sync test. Use when asked to sync.',body=''):
 files=skill_files(name,desc); files['SKILL.md']+=body
 return store.skill_publish(name,files,'',store.tokens_create('author '+tag())['id'])
class SkillSubscriptionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self): store.skill_subscriptions_setting(True)
 def key(self,fingerprint=None):
  k=store.tokens_create('sync '+tag())
  if fingerprint:
   with store.connect() as c: c.execute('UPDATE tokens SET fingerprint=? WHERE id=?',(fingerprint,k['id']))
  return k['id'],{'Authorization':'Bearer '+k['token'],**({'X-AIHub-Fingerprint':fingerprint} if fingerprint else {})}
 def rpc(self,op,h,**a): return self.http.post('/api/rpc',json={'op':op,'args':a},headers=h)
 def test_follow_by_tag_skill_and_pin_with_specific_pins_winning(self):
  sec=f'sec-{tag()}'; plain=f'plain-{tag()}'
  self.assertIn('security',publish(sec,SECURITY)['tags']); publish(sec,SECURITY+' Also checks dependencies.')
  publish(plain); publish(plain,'Follows the hub for a sync test, version two.')
  fp=os.urandom(32).hex(); me,h=self.key(fp); other,_=self.key(fp); stranger,_=self.key()
  pc='pc-'+fp[:12]
  store.skill_subscribe(me,'tag','Security')   # a label works as well as the id
  store.skill_subscribe(pc,'skill',plain,pin=1)
  r=self.rpc('skill_sync',h,have={}).json(); rows={x['name']:x for x in r['skills']}
  self.assertEqual((rows[sec]['version'],rows[sec]['pinned'],rows[sec]['via']),(2,False,'tag security'))
  self.assertEqual((rows[plain]['version'],rows[plain]['latest'],rows[plain]['pinned'],rows[plain]['via']),(1,2,True,'skill (this computer)'))
  self.assertIn('SKILL.md',rows[sec]['files']); self.assertTrue(rows[sec]['changed'])
  self.assertIn(plain,{x['name'] for x in store.skill_sync(other,{},False)['skills']})   # the computer's subscription reaches its other client
  self.assertFalse({sec,plain}&{x['name'] for x in store.skill_sync(stranger,{},False)['skills']})   # another computer follows neither
  store.skill_subscribe(me,'skill',plain)   # the key's own unpinned follow does not undo the computer's pin
  self.assertEqual({x['name']:x['version'] for x in store.skill_sync(me,{},False)['skills']}[plain],1)
  store.skill_subscribe(me,'skill',plain,pin=2)   # but its own pin wins
  self.assertEqual({x['name']:x['version'] for x in store.skill_sync(me,{},False)['skills']}[plain],2)
  # Held at the right versions: nothing changed, no files; a skill no longer covered is listed for removal.
  again=store.skill_sync(me,{sec:2,plain:2,'gone-skill':4})
  self.assertFalse([x for x in again['skills'] if x.get('changed') and x['name'] in (sec,plain)]); self.assertEqual(again['remove'],['gone-skill'])
  held={(x['caller'],x['name']):x['version'] for x in store.skill_usage(sec)['installed']}; self.assertEqual(held[(me,sec)],2)
  self.assertTrue(any(u['kind']=='install' and u['caller']==me for u in store.skill_usage(sec)['usage']))
  everyone=store.skill_subscriptions()['subscriptions']; mine=[s for s in everyone if s['subscriber'] in (me,pc)]
  self.assertEqual(len(mine),3); self.assertTrue(all(s['who'] for s in mine))
  store.skill_unsubscribe(me,'tag','security')
  self.assertNotIn(sec,{x['name'] for x in store.skill_sync(me,{},False)['skills']})
 def test_validation_and_owner_controls_self_service(self):
  name=f'val-{tag()}'; publish(name); me,h=self.key()
  for bad in (('nobody','skill',name,0),('*','tag','not-a-tag',0),('*','skill','missing-'+tag(),0),('*','skill',name,9),('*','tag','security',1),('*','other',name,0),('pc-000000000000','skill',name,0)):
   with self.assertRaises(ValueError): store.skill_subscribe(*bad)
  with self.assertRaises(ValueError): store.skill_sync(me,{'x':'1'})
  self.assertEqual(self.rpc('skill_follow',h,kind='skill',value=name).status_code,200)
  self.assertIn(name,{x['name'] for x in store.skill_sync(me,{},False)['skills']})
  self.assertEqual(self.rpc('skill_subscribe',h,subscriber=me,kind='skill',value=name).status_code,400)   # the portal's own operation is not for keys
  self.assertEqual(self.rpc('skill_subscriptions_setting',self.web,self_service=False).status_code,200)
  self.assertEqual(self.rpc('skill_unfollow',h,kind='skill',value=name).status_code,403)   # the owner manages subscriptions now
  self.assertFalse(store.skill_subscriptions()['self_service'])
  self.assertEqual(self.rpc('skill_unsubscribe',self.web,subscriber=me,kind='skill',value=name).status_code,200)
  self.assertEqual(self.rpc('skill_subscriptions',self.web).status_code,200)
  self.assertFalse(any(a['operation']=='skill_subscriptions' for a in store.audit_list()))   # the portal reads it: not audited
 def test_read_only_key_syncs_and_reports_use(self):
  name=f'ro-{tag()}'; publish(name); me,h=self.key(); store.key_policy(me,True,False)
  store.skill_subscribe('*','skill',name)
  try:
   self.assertEqual(self.rpc('skill_sync',h,have={}).status_code,200)
   self.assertEqual(self.rpc('skill_used',h,name=name,version=1).status_code,200)
   self.assertEqual(self.rpc('skill_used',h,name='missing-'+tag()).status_code,400)
  finally: store.skill_unsubscribe('*','skill',name)
  row=next(s for s in store.skill_catalog() if s['name']==name); self.assertEqual(row['uses'],1); self.assertEqual(row['installed'],1)
  store.skill_delete(name); self.assertEqual(store.skill_usage(name),{'usage':[],'installed':[]})   # usage goes with the skill
class SkillSearchPagingTests(unittest.TestCase):
 def test_pages_and_sorts(self):
  word='pg'+tag(); names=[f'{word}-{i}' for i in range(5)]
  for n in names: publish(n,f'Paging sample {word} number {n}.')
  me=store.tokens_create('reader '+tag())['id']
  for _ in range(3): store.skill_use_record(me,names[1],'get',1)
  store.skill_use_record(me,names[3],'file',1); store.skill_use_record(me,names[3],'install',1)   # a sync delivery is not a use
  first=store.skill_search(word,limit=2); second=store.skill_search(word,limit=2,offset=2); third=store.skill_search(word,limit=2,offset=4)
  self.assertEqual(len(first+second+third),5); self.assertEqual(len({r['name'] for r in first+second+third}),5)
  by_use=store.skill_search(word,limit=5,sort='uses'); self.assertEqual([r['name'] for r in by_use[:2]],[names[1],names[3]]); self.assertEqual((by_use[0]['uses'],by_use[1]['uses']),(3,1))
  self.assertEqual([r['name'] for r in store.skill_search(word,limit=5,sort='name')],sorted(names))
  self.assertEqual(store.skill_search(word,limit=1,sort='newest')[0]['name'],names[-1])
  self.assertEqual(store.skill_search(word,limit=5,offset=50),[])
  for bad in (dict(sort='random'),dict(offset=-1),dict(offset='2')):
   with self.assertRaises(ValueError): store.skill_search(word,**bad)
class SkillSyncClientTests(unittest.TestCase):
 """The client's skill sync writes only into its own folders, never over a folder or an edit it did not make, and removes what it wrote."""
 def setUp(self):
  import importlib
  sys.path.insert(0,str(ROOT/'client')); self.addCleanup(sys.path.remove,str(ROOT/'client'))
  self.skills=importlib.import_module('aihubclient.skills')
  self.tmp=Path(tempfile.mkdtemp()); self.dir=self.tmp/'skills'
  self.plan={'skills':[],'remove':[]}; self.calls=[]
  def api(op,**a):
   self.calls.append((op,a))
   if op=='skill_sync': return self.plan
   return {}
  conf=self.tmp/'config.json'
  self.hub=types.SimpleNamespace(api=api,CONFIG=conf,agent_config=lambda:{'skills':{'dirs':[str(self.dir)]}})
 def row(self,name,version,files,changed=True,**kw): return dict(name=name,version=version,latest=version,pinned=False,via='skill',changed=changed,files=files,**kw)
 def test_install_update_protect_and_remove(self):
  s=self.skills
  self.plan={'skills':[self.row('alpha',1,{'SKILL.md':'one','scripts/run.py':'print(1)'})],'remove':[]}
  self.assertEqual(s.sync(self.hub),['alpha: v1'])
  self.assertEqual((self.dir/'alpha'/'scripts'/'run.py').read_text(),'print(1)')
  self.plan={'skills':[self.row('alpha',2,{'SKILL.md':'two'})],'remove':[]}
  self.assertEqual(s.sync(self.hub),['alpha: v2 (was v1)'])
  self.assertFalse((self.dir/'alpha'/'scripts').exists())   # a file the old version had is gone, and its empty folder
  self.assertEqual(self.calls[-1][1]['have'],{'alpha':1})
  (self.dir/'alpha'/'SKILL.md').write_text('my edit')
  self.plan={'skills':[self.row('alpha',3,{'SKILL.md':'three'})],'remove':[]}
  self.assertIn('edited here',s.sync(self.hub)[0]); self.assertEqual((self.dir/'alpha'/'SKILL.md').read_text(),'my edit')
  (self.dir/'beta').mkdir(parents=True); (self.dir/'beta'/'SKILL.md').write_text('mine')
  self.plan={'skills':[self.row('beta',1,{'SKILL.md':'hub'})],'remove':[]}
  self.assertIn('not installed by the hub',s.sync(self.hub)[0]); self.assertEqual((self.dir/'beta'/'SKILL.md').read_text(),'mine')
  (self.dir/'alpha'/'SKILL.md').write_text('two')   # the edit undone: removal goes ahead
  self.plan={'skills':[],'remove':['alpha']}
  self.assertEqual(s.sync(self.hub),['alpha: removed (no longer followed)']); self.assertFalse((self.dir/'alpha').exists())
  self.assertEqual(s.load_state(self.hub)['skills'],{})
 def test_unsafe_names_off_switch_and_old_hub(self):
  s=self.skills
  self.plan={'skills':[self.row('evil',1,{'SKILL.md':'x','../escape.txt':'x'})],'remove':[]}
  self.assertIn('not installed',s.sync(self.hub)[0]); self.assertFalse((self.dir/'escape.txt').exists()); self.assertFalse((self.dir/'evil'/'SKILL.md').exists())
  self.hub.agent_config=lambda:{'skills':{'sync':False,'dirs':[str(self.dir)]}}; n=len(self.calls)
  self.assertEqual(s.sync(self.hub),[]); self.assertEqual(len(self.calls),n)   # off on this computer: the receiver does not even ask
  def old(op,**a): raise RuntimeError('Unknown operation')
  self.hub.api=old; self.hub.agent_config=lambda:{}
  self.assertEqual(s.sync(self.hub),[]); self.assertIn('1.22',s.sync(self.hub,by_hand=True)[0])
 def test_claude_skill_use_is_reported_only_for_synced_skills(self):
  s=self.skills
  self.plan={'skills':[self.row('gamma',4,{'SKILL.md':'g'})],'remove':[]}; s.sync(self.hub)
  s.used(self.hub,'gamma'); s.used(self.hub,'my-local-skill')
  self.assertEqual([a for op,a in self.calls if op=='skill_used'],[{'_retries':False,'_timeout':3,'name':'gamma','version':4}])
class SkillSyncMcpTests:
 """Copied onto EndToEnd (live server) by test_hub.py."""
 def test_mcp_skill_sync_follow_and_usage(self):
  name=f'mcp-sync-{tag()}'; publish(name)
  store.skill_subscriptions_setting(True)
  k=store.tokens_create('Connector: sync '+tag()); h=self.mcp_headers(k['token'])
  tools={t['name'] for t in self.mcp(h,'tools/list').json()['result']['tools']}
  self.assertTrue({'skill_sync','skill_follow','skill_used','project_state','project_notes_merge','project_state_configure'}<=tools)
  self.assertFalse(self.call(h,'skill_follow',kind='skill',value=name).get('isError'))
  got=json.loads(self.call(h,'skill_sync',have={})['content'][0]['text']); row=next(x for x in got['skills'] if x['name']==name)
  self.assertTrue(row['changed']); self.assertNotIn('files',row)   # files only on request
  self.call(h,'skill_get',name=name); self.call(h,'skill_read_file',name=name,path='SKILL.md'); self.call(h,'skill_used',name=name)
  kinds={u['kind'] for u in store.skill_usage(name)['usage'] if u['caller']==k['id']}; self.assertEqual(kinds,{'get','file','used'})
  self.assertFalse(self.call(h,'skill_follow',kind='skill',value=name,stop=True).get('isError'))
  self.assertNotIn(name,{x['name'] for x in json.loads(self.call(h,'skill_sync')['content'][0]['text'])['skills']})
