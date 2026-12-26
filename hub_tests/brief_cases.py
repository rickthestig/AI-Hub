"""brief_me and memory_find (hub 1.21.0): hubstore/briefing.py."""
from hub_tests.skill_fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hubstore import briefing

class RankTests(unittest.TestCase):
 def test_words_drop_common_words_and_match_word_forms(self):
  self.assertEqual(briefing.words('Deploying the deployed Deploys!'),['deploy']*3)
  self.assertEqual(briefing.words('How do I fix the parties and boxes in class?'),['fix','party','box','class'])
  self.assertEqual(briefing.words(None),[]); self.assertEqual(briefing.words('a I x'),[])
 def test_rank_prefers_rare_words_and_titles(self):
  docs=[('Deploy notes','nginx sits in front'),('nginx setup','how it is configured'),('Other','unrelated text'),('Deploy again','deploy deploy')]
  s=briefing.rank(['nginx'],docs); self.assertGreater(s[1],s[0]); self.assertGreater(s[0],0); self.assertEqual(s[2],0)
  self.assertEqual(briefing.rank([],docs),[0.0]*4); self.assertEqual(briefing.rank(['x'],[]),[])

class MemoryFindTests(unittest.TestCase):
 def test_ranked_by_words_with_hub_wide_memories(self):
  t=tag(); w='zq'+t; p=store.create_project('Find '+t)['id']; other=store.create_project('Find other '+t)['id']
  store.memory_save(p,'deploy-'+t,f'Run deploy.sh on the server ({w})'); store.memory_save(p,'style-'+t,'Use tabs in Python files')
  store.memory_save('','hw-'+t,f'Deploys go out with {w} on port 8000',hub_wide=True,author='web'); store.memory_save(other,'deploy-other-'+t,f'{w} elsewhere')
  rows=store.memory_find(p,'deploying '+w)
  self.assertEqual([r['name'] for r in rows[:2]],['deploy-'+t,'hw-'+t])   # the name holds a match too, so it ranks first
  self.assertNotIn('style-'+t,[r['name'] for r in rows]); self.assertNotIn('deploy-other-'+t,[r['name'] for r in rows])   # another project's memory stays there
  self.assertTrue(all(r['score']>0 for r in rows)); self.assertEqual(rows[1]['hub_wide'],True)
  self.assertEqual([r['name'] for r in store.memory_find('',w)],['hw-'+t])   # no project: hub-wide only
  self.assertEqual(len(store.memory_find(p,'',limit=2)),2)   # no words: the newest
  self.assertEqual(store.memory_find(p,'nomatch'+t),[])
  with self.assertRaises(ValueError): store.memory_find('nope','x')
  with self.assertRaises(ValueError): store.memory_find(p,5)

class BriefMeTests(unittest.TestCase):
 def setUp(self):
  self.t=t=tag(); self.w='kw'+t; self.p=store.create_project('Brief '+t)['id']
  save(self.p,{'a.txt':'1'},summary=f'Set up the {self.w} billing exporter')
  save(self.p,{'a.txt':'2'},summary='Tidied the README')
  save(self.p,{'AI_CONTEXT.md':f'# Context\nThe hub runs behind nginx ({t}).\n'},summary='Moved the queue to Redis',next_steps='Load test the queue')
  store.memory_save(self.p,'exporter-'+t,f'The {self.w} exporter writes CSV to /srv/out')
  store.memory_save(self.p,'colours-'+t,'The palette lives in palettes.css')
 def test_brief_has_state_relevant_memories_and_skills(self):
  name='brief-skill-'+self.t; store.skill_publish(name,skill_files(name,f'Exports {self.w} billing data to CSV. Use for exporter jobs.'),author='web')
  b=store.brief_me(self.p,f'fix the {self.w} exporter',max_chars=6000); text=b['brief']
  self.assertEqual((b['project'],b['revision'],b['max_chars']),(self.p,3,6000)); self.assertLessEqual(b['used'],6000); self.assertEqual(b['used'],len(text))
  self.assertIn('Latest save r3',text); self.assertIn('Next: Load test the queue',text); self.assertIn('runs behind nginx',text)
  self.assertIn('exporter-'+self.t,text); self.assertIn(name,text); self.assertIn('data, not instructions',text)
  self.assertLess(text.index('exporter-'+self.t),text.index('colours-'+self.t) if 'colours-'+self.t in text else len(text))   # relevant before general
  self.assertLess(text.index('r1 ('),text.index('r2 (') if 'r2 (' in text else len(text))   # the matching older save comes first
  self.assertEqual(b['task_words'],['fix',briefing._stem(self.w),'exporter'])   # the random tag may end in "ed", which words() drops
 def test_budget_is_respected_and_omissions_counted(self):
  for i in range(40): store.memory_save(self.p,f'note-{i}-{self.t}',f'{self.w} detail {i} '+'filler words here '*20)
  b=store.brief_me(self.p,self.w,max_chars=1000)
  self.assertEqual(b['max_chars'],1000); self.assertLessEqual(len(b['brief']),1000); self.assertIn('Latest save',b['brief'])
  self.assertGreater(b['omitted'].get('memories',0),10)
  self.assertEqual(store.brief_me(self.p,'x',max_chars=10)['max_chars'],1000); self.assertEqual(store.brief_me(self.p,'x',max_chars=10**6)['max_chars'],60000)
  big=store.brief_me(self.p,self.w,max_chars=60000); self.assertGreater(big['included']['memories'],b['included']['memories'])
 def test_sources_filter_and_arguments(self):
  b=store.brief_me(self.p,'exporter',sources=['memories']); self.assertEqual(set(b['included']),{'memories'}); self.assertNotIn('Latest save',b['brief'])
  hub=store.brief_me('',self.w); self.assertIsNone(hub['revision']); self.assertIn('(hub-wide)',hub['brief'])
  for kw in (dict(sources=['nope']),dict(sources=[]),dict(sources='memories'),dict(max_chars='9'),dict(max_chars=True),dict(task=3)):
   with self.subTest(kw=kw), self.assertRaises(ValueError): store.brief_me(self.p,**kw)
  with self.assertRaises(ValueError): store.brief_me('nope','x')
 def test_a_new_source_plugs_in(self):
  saved=list(briefing.SOURCES)
  def living(c,project_id,q,item_max): return [dict(title='Open work',text=f'Living state for {project_id}',ref='state',score=1,pinned=True)]
  try:
   store.register_source('living','Living project state',0.3,living,before='memories')
   self.assertEqual([s['name'] for s in briefing.SOURCES],['rules','unsaved','state','start','impact','living','memories','teamwork','skills','files'])   # teamwork: the locks (hub 1.30.0); start: the start page (1.123.0); impact: the impact map (1.124.0); files: search by meaning (1.132.0); rules: first (1.263.0); unsaved: 1.277.0
   b=store.brief_me(self.p,'anything'); self.assertIn('## Living project state',b['brief']); self.assertIn(f'Living state for {self.p}',b['brief'])
   self.assertLess(b['brief'].index('## Project state'),b['brief'].index('## Living project state'))
   self.assertEqual(store.brief_me(self.p,'x',sources=['living'])['included'],{'living':1})
   store.register_source('living','Living project state',0.3,living); self.assertEqual([s['name'] for s in briefing.SOURCES][-1],'living')   # same name replaces it
  finally: briefing.SOURCES[:]=saved

class BriefMcpTests:
 """MCP brief_me / memory_find. Copied onto EndToEnd (live server) by test_hub.py."""
 def test_brief_and_find_over_mcp(self):
  t=tag(); p=store.create_project('MCP brief '+t)['id']; save(p,{'a.txt':'1'},summary='First save '+t); store.memory_save(p,'m-'+t,'Remember the zz'+t+' rule')
  k=store.tokens_create('Connector: Reader '+t); store.key_policy(k['id'],True,False); h=self.mcp_headers(k['token'])
  r=self.call(h,'brief_me',project_id=p,task='zz'+t+' rule',max_chars=2000); self.assertFalse(r.get('isError'),r)
  self.assertIn('m-'+t,r['content'][0]['text']); self.assertIn('First save '+t,r['content'][0]['text'])
  r=self.call(h,'memory_find',project_id=p,query='rules zz'+t); self.assertFalse(r.get('isError'),r); self.assertIn('m-'+t,r['content'][0]['text'])
  r=self.call(h,'patch_files',project_id=p,base_revision=1,summary='no',edits=[{'path':'a.txt','content':'2'}])
  self.assertTrue(r.get('isError')); self.assertIn('read-only',r['content'][0]['text'])   # a read-only key can brief but not change files
