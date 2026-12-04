"""Memory tidy-up queue (hub 1.37.0, hubstore/memory_tidy.py): stale, never found, and possible duplicates or contradictions; Keep holds a memory
off the queue until it is saved again; the portal op and the Memories panel."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

import time
from hubstore import memory_tidy as mt
from hubweb import operations
__all__=['MemoryTidyTests','MemoryTidyServerTests']

DAY=86400
def _age(project_id,name,days,hub_wide=False):
 """Make a memory look as if it was last saved `days` ago."""
 with store.connect() as c:
  if hub_wide: c.execute('UPDATE hub_memories SET updated=? WHERE name=?',(time.time()-days*DAY,name))
  else: c.execute('UPDATE memories SET updated=? WHERE project=? AND name=?',(time.time()-days*DAY,project_id,name))
def _queue(): return store.memory_tidy(limit=200)
def _item(q,name,project_id=''):
 return next((i for i in q['items'] if i['name']==name and i['project_id']==project_id),None)

class MemoryTidyTests(unittest.TestCase):
 def setUp(self):
  store.memory_settings(90); self.p=store.create_project('Tidy '+tag())['id']; self.t=tag()
 def test_a_new_memory_is_not_on_the_queue(self):
  store.memory_save(self.p,'fresh-'+self.t,'The deploy runs from the home server on Fridays '+self.t)
  self.assertIsNone(_item(_queue(),'fresh-'+self.t,self.p))
 def test_old_and_never_found_memories_are_listed_with_why(self):
  store.memory_save(self.p,'old-'+self.t,'Use the blue staging bucket for uploads '+self.t); _age(self.p,'old-'+self.t,200)
  store.memory_save(self.p,'quiet-'+self.t,'The nightly report goes to the ops folder '+self.t); _age(self.p,'quiet-'+self.t,40)
  q=_queue()
  self.assertEqual(_item(q,'old-'+self.t,self.p)['reasons'],['stale','never_found'])
  quiet=_item(q,'quiet-'+self.t,self.p); self.assertEqual(quiet['reasons'],['never_found'])
  self.assertEqual((quiet['project_name'],quiet['hub_wide'],quiet['uses']),(store.get_project(self.p,history=False)['name'],False,0))
  self.assertIn(self.t,quiet['snippet']); self.assertEqual((q['stale_days'],q['never_days']),(90,mt.NEVER_DAYS))
  store.memory_search(self.p,'nightly report goes')   # an agent found it: no longer "never found"
  self.assertIsNone(_item(_queue(),'quiet-'+self.t,self.p))
 def test_the_stale_flag_off_leaves_only_the_never_found_reason(self):
  store.memory_save(self.p,'old-'+self.t,'Prefer tabs in the Makefile '+self.t); _age(self.p,'old-'+self.t,200)
  try:
   store.memory_settings(0); self.assertEqual(_item(_queue(),'old-'+self.t,self.p)['reasons'],['never_found'])
  finally: store.memory_settings(90)
 def test_same_name_with_other_text_is_a_possible_contradiction(self):
  n='timezone-'+self.t
  store.memory_save('',n,'The owner works in America/Chicago.',hub_wide=True); store.memory_save(self.p,n,'The owner works in Europe/Berlin.')
  q=_queue(); hub=_item(q,n,''); mine=_item(q,n,self.p)
  self.assertIn('same_name',hub['reasons']); self.assertIn('same_name',mine['reasons'])
  self.assertEqual([(r['project_id'],r['kind'],r['why']) for r in hub['related']],[(self.p,'same_name','Same name, different text')])
  self.assertEqual([(r['hub_wide'],r['project_name']) for r in mine['related']],[(True,'Hub-wide')])
  store.memory_save(self.p,n,'The owner works in America/Chicago.')   # now they agree: the project's copy only repeats the hub-wide one
  mine=_item(_queue(),n,self.p); self.assertEqual(mine['reasons'],['similar']); self.assertEqual(mine['related'][0]['why'],'Same name and text')
  store.memory_delete(self.p,n); self.assertIsNone(_item(_queue(),n,''))
  store.memory_delete('',n,hub_wide=True)
 def test_mostly_the_same_words_is_a_possible_duplicate_within_what_one_agent_reads(self):
  body='Run the full test suite with the layout check before every save to the hub project '+self.t
  store.memory_save(self.p,'tests-a-'+self.t,body); store.memory_save(self.p,'tests-b-'+self.t,body+' please')
  other=store.create_project('Tidy other '+tag())['id']; store.memory_save(other,'tests-c-'+self.t,body)   # another project: never read together
  q=_queue(); a=_item(q,'tests-a-'+self.t,self.p)
  self.assertEqual(a['reasons'],['similar']); self.assertEqual([r['name'] for r in a['related']],['tests-b-'+self.t])
  self.assertIsNone(_item(q,'tests-c-'+self.t,other))
  store.memory_save(self.p,'short-a-'+self.t,'use ruff'); store.memory_save(self.p,'short-b-'+self.t,'use ruff')   # too short to compare
  self.assertIsNone(_item(_queue(),'short-a-'+self.t,self.p))
 def test_keep_holds_a_memory_off_until_it_is_saved_again(self):
  n='keep-'+self.t; store.memory_save(self.p,n,'Backups go to the NAS at night '+self.t); _age(self.p,n,200)
  self.assertIsNotNone(_item(_queue(),n,self.p))
  store.memory_review(self.p,n); self.assertIsNone(_item(_queue(),n,self.p))
  with store.connect() as c: c.execute('UPDATE memory_marks SET reviewed=? WHERE scope=? AND name=?',(time.time()-100*DAY,self.p,n))
  self.assertIsNotNone(_item(_queue(),n,self.p))   # kept longer ago than the stale period: back on the queue
 def test_pairs_come_before_the_rest_and_the_queue_is_capped(self):
  store.memory_save(self.p,'old-'+self.t,'An old note about the printer '+self.t); _age(self.p,'old-'+self.t,200)
  store.memory_save('','dup-'+self.t,'Coffee is in the second drawer.',hub_wide=True); store.memory_save(self.p,'dup-'+self.t,'Coffee is in the top drawer.')
  q=_queue(); names=[(i['name'],i['project_id']) for i in q['items']]
  self.assertLess(names.index(('dup-'+self.t,self.p)),names.index(('old-'+self.t,self.p)))
  self.assertGreaterEqual(q['total'],3); self.assertGreaterEqual(q['counts']['same_name'],2)
  self.assertEqual(len(store.memory_tidy(limit=1)['items']),1)
  store.memory_delete('','dup-'+self.t,hub_wide=True)

class MemoryTidyServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  from hubweb import login_creds as lc
  import server
  cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_the_portal_alone_reads_the_queue(self):
  self.assertIn('memory_tidy',operations.ADMIN); self.assertNotIn('memory_tidy',operations.OPS); self.assertIn('memory_tidy',operations.UNAUDITED)
  got=self.rpc(self.web,'memory_tidy',limit=5); self.assertEqual(got.status_code,200,got.text)
  self.assertEqual(set(got.json()),{'stale_days','never_days','items','total','counts'})
  key=store.tokens_create('Tidy key '+tag())
  got=self.rpc({'Authorization':'Bearer '+key['token']},'memory_tidy')
  self.assertEqual((got.status_code,got.json()),(400,{'error':'Unknown operation'}))
 def test_the_memories_view_has_the_panel(self):
  html=(ROOT/'static/index.html').read_text()   # /classic is made from it (hubweb/portal_look.classic_page)
  self.assertIn('<div id="memory-tidy"></div>',html)
  self.assertLess(html.index('static/js/memories.js'),html.index('static/js/memory-tidy.js'))
  self.assertLess(html.index('id="memory-tidy-panel"'),html.index('id="memory-list"'))
  self.assertIn('memoryTidyRefresh()',(ROOT/'static/js/memories.js').read_text())
  js=(ROOT/'static/js/memory-tidy.js').read_text()
  for op in ("api('memory_tidy'","api('memory_review'","api('memory_delete'",'showMemory('): self.assertIn(op,js)
  for reason in mt.TIDY_REASONS: self.assertIn(reason+':',js)
