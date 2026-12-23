"""Search across everything (hubstore/search_all.py, hub 1.33.0): one query over projects, current files, checkpoint notes, memories, skills and
handoffs; every word must match; capped groups with counts; refused queries; the portal op; and the portal pieces (the Everything choice of
the Projects search and the "Found in" results of Jump to)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
from hub_tests.skill_fixtures import skill_files
import store
from hubstore import search_all
from hubweb import operations
__all__=['SearchEverythingTests','SearchRankedTests','SearchEverythingServerTests']

def word(): return 'zq'+tag()   # a word nothing else in the shared test database holds

class SearchEverythingTests(unittest.TestCase):
 def test_one_query_finds_every_kind(self):
  w=word(); p=store.create_project('Atlas '+w,'Holds the '+w+' work')['id']
  save(p,{'notes/plan.md':'# Plan\n\nThe '+w+' goes here.\n'},summary='Started the '+w+' plan',next_steps='finish '+w)
  store.memory_save(p,'plan-'+w,'The '+w+' plan lives in notes/plan.md.')
  store.memory_save('','rule-'+w,'Always check the '+w+' first.',hub_wide=True)
  store.skill_publish('skill-'+w,skill_files('skill-'+w,'Handles the '+w+' chores. Use for '+w+'.'),author='web')
  key=store.tokens_create('Search target '+w)['id']
  task=store.prompt_handoff_create('web','Please look at the '+w+' list',key,'')['id']
  store.handoff_create('web',p,'','carry on with the '+w)
  got=store.search_everything(w)
  self.assertEqual(list(got['groups']),list(search_all.SEARCH_KINDS)); self.assertEqual(got['query'],w)
  g=got['groups']
  self.assertEqual([(h['project'],h['name'],h['archived']) for h in g['projects']],[(p,'Atlas '+w,False)])
  self.assertEqual([(h['project'],h['path'],h['name']) for h in g['files']],[(p,'notes/plan.md','Atlas '+w)])
  self.assertEqual([(h['project'],h['revision']) for h in g['notes']],[(p,1)]); self.assertIn(w,g['notes'][0]['snippet'])
  self.assertEqual(sorted((h['name'],h['hub_wide'],h['project_id']) for h in g['memories']),[('plan-'+w,False,p),('rule-'+w,True,'')])
  self.assertEqual([(h['name'],h['version']) for h in g['skills']],[('skill-'+w,1)])
  kinds={h['kind']:h for h in g['handoffs']}
  self.assertEqual(kinds['prompt']['id'],task); self.assertEqual(kinds['prompt']['from_label'],'Web portal'); self.assertFalse(kinds['prompt']['answered'])
  self.assertEqual((kinds['project']['project'],kinds['project']['name']),(p,'Atlas '+w))
  self.assertEqual(got['counts'],{'projects':1,'files':1,'notes':1,'memories':2,'skills':1,'handoffs':2,'board':0,'people':0})
 def test_every_word_must_appear_in_a_hit_and_case_does_not_matter(self):
  w=word(); p=store.create_project('Words '+w)['id']
  store.memory_save(p,'m-'+w,'Alpha BRAVO '+w)
  self.assertEqual(len(store.search_everything(w.upper()+' bravo',kinds=['memories'])['groups']['memories']),1)
  self.assertEqual(store.search_everything(w+' charlie')['counts'],{k:0 for k in search_all.SEARCH_KINDS})
 def test_groups_are_capped_and_say_how_many_they_found(self):
  w=word(); p=store.create_project('Capped '+w)['id']
  for i in range(8): store.memory_save(p,f'm{i}-{w}','about '+w)
  got=store.search_everything(w,limit=3,kinds=['memories'])
  self.assertEqual((len(got['groups']['memories']),got['counts']['memories']),(3,8))
  self.assertEqual(list(got['groups']),['memories'])   # kinds limits the search to those groups
  self.assertEqual(len(store.search_everything(w,limit=999,kinds=['memories'])['groups']['memories']),8)   # at most 25 a group
 def test_a_snippet_is_short_and_shows_the_match(self):
  w=word(); p=store.create_project('Snippet '+w)['id']
  store.memory_save(p,'long-'+w,'filler words here. '*80+w+' is in the middle. '+'more filler. '*80)
  s=store.search_everything(w,kinds=['memories'])['groups']['memories'][0]['snippet']
  self.assertIn(w,s); self.assertLessEqual(len(s),search_all.SEARCH_SNIPPET+2); self.assertTrue(s.startswith('…'))
 def test_an_archived_project_comes_after_a_live_one(self):
  w=word(); old=store.create_project('Old '+w)['id']; new=store.create_project('New '+w)['id']
  store.project_archive(old,True)
  hits=store.search_everything(w,kinds=['projects'])['groups']['projects']
  self.assertEqual([(h['project'],h['archived']) for h in hits],[(new,False),(old,True)])
 def test_tags_alone_list_no_skills(self):
  w=word(); store.skill_publish('tagged-'+w,skill_files('tagged-'+w,'Checks the firewall for '+w+'. Use for security reviews.'),author='web')
  self.assertEqual(store.search_everything('tag:security',kinds=['skills'])['groups']['skills'],[])
  self.assertEqual(store.search_everything('tag:no-such-tag '+w,kinds=['skills'])['groups']['skills'],[])   # a tag word narrows the skills
 def test_bad_queries_are_refused(self):
  for q in ('','   ','a',None,5):
   with self.assertRaises(ValueError,msg=repr(q)): store.search_everything(q)
  for kinds in ([],['bogus'],'files',['files','nope']):
   with self.assertRaises(ValueError,msg=repr(kinds)): store.search_everything('word',kinds=kinds)

class SearchRankedTests(unittest.TestCase):
 """1.91.0: one ranked list across every group, and older versions of files on request."""
 def test_one_ranked_list_best_first_across_kinds(self):
  w=word(); p=store.create_project('Ledger '+w,'Keeps the books')['id']
  save(p,{'notes/a.md':'Mentions '+w+' once.\n'},summary='Filed the papers')
  store.memory_save(p,w,'A memory whose name is the query.')
  store.memory_save(p,'other-'+tag(),'Only the body says '+w+'.')
  got=store.search_everything(w)
  ranked=got['ranked']
  self.assertEqual({r['kind'] for r in ranked},{'projects','files','memories'})
  self.assertEqual(len(ranked),sum(got['counts'].values()))
  scores=[r['score'] for r in ranked]; self.assertEqual(scores,sorted(scores,reverse=True))
  self.assertEqual((ranked[0]['kind'],ranked[0]['hit']['name']),('memories',w))   # its title is the query
  names=[r['hit'].get('name') for r in ranked if r['kind']=='memories']
  self.assertLess(names.index(w),[i for i,n in enumerate(names) if n!=w][0])   # a title match beats a body match
  self.assertEqual(len(store.search_everything(w,top=2)['ranked']),2)
  self.assertEqual(store.search_everything(w+' nothinglikethis')['ranked'],[])
 def test_the_ranked_list_reaches_past_the_group_cap(self):
  w=word(); p=store.create_project('Many '+w)['id']
  for i in range(9): store.memory_save(p,f'n{i}-{w}','about '+w)
  got=store.search_everything(w,limit=2,top=50,kinds=['memories'])
  self.assertEqual((len(got['groups']['memories']),len(got['ranked'])),(2,9))
 def test_recent_beats_old_when_all_else_is_equal(self):
  w=word(); p=store.create_project('Ages '+w)['id']
  store.memory_save(p,'old-'+w,'note '+w); store.memory_save(p,'new-'+w,'note '+w)
  with store.connect() as c: c.execute('UPDATE memories SET updated=updated-? WHERE project=? AND name=?',(400*86400,p,'old-'+w))
  ranked=store.search_everything(w,kinds=['memories'])['ranked']
  self.assertEqual([r['hit']['name'] for r in ranked],['new-'+w,'old-'+w])
 def test_older_versions_of_files_only_when_asked(self):
  w=word(); p=store.create_project('History '+w)['id']
  save(p,{'plan.md':'first draft with '+w+'\n','keep.md':'still says '+w+'\n'},summary='draft')
  save(p,{'plan.md':'rewritten without it\n'},summary='rewrite')
  save(p,{'other.md':'unrelated\n'},summary='more')
  plain=store.search_everything(w)
  self.assertNotIn(search_all.HISTORY_KIND,plain['groups']); self.assertNotIn('history',plain)
  self.assertEqual([h['path'] for h in plain['groups']['files']],['keep.md'])
  got=store.search_everything(w,history=True)
  old=got['groups'][search_all.HISTORY_KIND]
  self.assertEqual([(h['project'],h['path'],h['revision'],h['name']) for h in old],[(p,'plan.md',1,'History '+w)])   # keep.md is current: not repeated
  self.assertIn(w,old[0]['snippet']); self.assertEqual(got['counts'][search_all.HISTORY_KIND],1)
  self.assertFalse(got['history']['partial']); self.assertGreaterEqual(got['history']['versions'],1)
  self.assertIn((search_all.HISTORY_KIND,'plan.md'),[(r['kind'],r['hit'].get('path')) for r in got['ranked']])
  self.assertEqual(list(got['groups'])[-1],search_all.HISTORY_KIND)
  only=store.search_everything(w,kinds=[search_all.HISTORY_KIND])
  self.assertEqual(list(only['groups']),[search_all.HISTORY_KIND]); self.assertEqual(len(only['ranked']),1)
  # the revision it names still holds that version, so the portal can open it there
  self.assertIn(w,store.read_file(p,'plan.md',revision=old[0]['revision'])['text'])
 def test_reading_older_versions_stops_at_its_budget(self):
  w=word(); p=store.create_project('Budget '+w)['id']
  for i in range(3): save(p,{'f.md':f'{w} version {i}\n'},summary=f's{i}')
  keep=search_all.HISTORY_VERSIONS
  try:
   search_all.HISTORY_VERSIONS=1
   got=store.search_everything(w,history=True,kinds=[search_all.HISTORY_KIND])
  finally: search_all.HISTORY_VERSIONS=keep
  self.assertTrue(got['history']['partial']); self.assertLessEqual(got['counts'][search_all.HISTORY_KIND],1)
 def test_bad_options_are_refused(self):
  for args in ({'top':'5'},{'top':True},{'history':'yes'},{'history':1},{'kinds':['old_files','bogus']}):
   with self.assertRaises(ValueError,msg=repr(args)): store.search_everything('word',**args)

class SearchEverythingServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  from hubweb import login_creds as lc
  import server
  cls.server=server; cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_the_portal_alone_searches_everything_and_it_is_not_audited(self):
  self.assertGreaterEqual(tuple(map(int,self.server.VERSION.split('.'))),(1,33,0))
  self.assertIn('search_everything',operations.ADMIN); self.assertNotIn('search_everything',operations.OPS)
  self.assertIn('search_everything',operations.UNAUDITED)
  w=word(); p=store.create_project('Portal search '+w)['id']; store.memory_save(p,'m-'+w,'body '+w)
  got=self.rpc(self.web,'search_everything',query=w)
  self.assertEqual(got.status_code,200,got.text); self.assertEqual(got.json()['counts']['memories'],1)
  got=self.rpc(self.web,'search_everything',query=w,history=True,top=5)
  self.assertEqual(got.status_code,200,got.text); self.assertIn('old_files',got.json()['counts']); self.assertEqual({r['kind'] for r in got.json()['ranked']},{'projects','memories'})
  self.assertEqual(self.rpc(self.web,'search_everything',query='x').status_code,400)
  key=store.tokens_create('Search key '+tag())
  got=self.rpc({'Authorization':'Bearer '+key['token']},'search_everything',query=w)   # a client or connector key does not have the op
  self.assertEqual((got.status_code,got.json()),(400,{'error':'Unknown operation'}))
 def test_the_portal_pages_offer_it(self):
  for page in ('static/index.html',):   # /classic is made from it (hubweb/portal_look.classic_page)
   html=(ROOT/page).read_text()
   self.assertIn('<select id="search-kind" aria-label="Search in"><option value="search_everything">Everything</option>',html,page)
   self.assertLess(html.index('static/js/search-all.js'),html.index('static/js/projects.js'),page)
  js=(ROOT/'static/js/search-all.js').read_text()
   # every kind the store returns has a heading, an icon and a way to open it
  for kind in search_all.ALL_KINDS: self.assertIn(kind+':[',js)
  self.assertIn('res.ranked',js)   # 1.91.0: one ranked list
  html=(ROOT/'static/index.html').read_text()
  self.assertIn('<input id="search-history" type="checkbox">',html)
  self.assertIn("$('search-history')",(ROOT/'static/js/projects.js').read_text())
  for opener in ('openFoundFile','openProject','showMemory','showSkill','showFoundTask'): self.assertIn(opener+'(',js)
  self.assertIn("kind==='search_everything'",(ROOT/'static/js/projects.js').read_text())
  palette=(ROOT/'static/ui/command-palette.js').read_text()
  self.assertIn('window.searchEverythingItems',palette); self.assertIn('q.length < 3',palette)
