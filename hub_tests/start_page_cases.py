"""The self-updating start page (hubstore/start_page.py, docs/start-pages.md, 1.123.0): the live part, writing it into the state page (adding it,
creating the page, keeping people's text), once per new save when quiet or right after a save, stopping after a hand edit or removal until
taken back, waiting for locks and multi-part saves, saves made on the revision before it merging by themselves, brief_me, settings, and the
operations' access and tools."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import start_page as sp
__all__=['StartPageTests','StartPageServerTests']
PAGE='# Demo\n\nHow to build: make.\n\n## Rules\n- keep tests green\n'
def text(p,path,rev=None): return base64.b64decode(store.read_file(p,path,rev)['content_base64']).decode()
def rev(p): return store.get_project(p,history=False)['revision']
def _meta(p,r):
 with store.connect() as c: return json.loads(c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision=?',(p,r)).fetchone()[0])
def later(minutes): return time.time()+minutes*60
class StartPageTests(unittest.TestCase):
 def project(self,files=None,**cfg):
  p=store.create_project('Start '+tag(),'A demo project')['id']
  if cfg: store.project_state_configure(p,**cfg)
  save(p,files if files is not None else {'AI_CONTEXT.md':PAGE,'app.py':'x=1\n'},'first save',next_steps='Write the parser'); return p
 def board(self,p,title,status='underway'):
  now=time.time()
  with store.connect() as c: c.execute("INSERT INTO board_tasks(id,kind,project,title,status,created,updated) VALUES(?,?,?,?,?,?,?)",('bt_'+tag(),'task',p,title,status,now,now))
 def test_the_live_part_has_saves_next_steps_board_notes_and_what_is_held_now(self):
  p=self.project({'app.py':'x=1\n'}); save(p,{'docs/pending/n.md':'# A note\n'},'second save',next_steps='Ship it')
  self.board(p,'Fix the login'); self.board(p,'Old one','done')
  key=store.tokens_create('Start key '+tag())['id']
  store.lock_files(p,[{'path':'app.py'}],session='s1',agent='claude',auth=key)
  store.scratchpad_post(p,'intent','rewriting the parser',paths=['app.py'],auth=key)
  s=store.start_page(p)
  self.assertEqual((s['state'],s['mode'],s['in_file'],s['file']),('none','when_quiet',False,'AI_CONTEXT.md'))
  b=s['block']
  for want in (sp.OPEN,sp.CLOSE,'## Where the work stands','second save','**Next steps:** Ship it','Revision 1','first save','Fix the login: under way','1 in docs/pending',
               'Lock: app.py','Intent: rewriting the parser'): self.assertIn(want,b)
  self.assertNotIn('Old one',b)
  self.assertTrue(s['page'].startswith('# Start ')); self.assertIn('## How to work on this project',s['page']); self.assertIn('A demo project',s['page'])
  brief=store.brief_me(p,'parser')['brief']; self.assertIn('Where the work stands (live',brief); self.assertIn('Fix the login',brief)
  self.assertEqual(store.project_state(p)['start_page']['state'],'none')
 def test_the_hubs_own_saves_hide_neither_the_newest_work_nor_the_next_steps(self):
  """Hub 1.307.0 (hubstore/real_work.py): Continue this project, the card, brief_me and project_state pass over upkeep, told by its fields."""
  p=self.project(); save(p,{'app.py':'x=2\n'},'Add the parser',prompt='Write a parser',next_steps='Test the parser')
  store.start_page_write(p,by='web'); g=store.get_project(p,history=False); self.assertEqual(g['revision'],3); w=g['work']
  self.assertEqual([(w[k]['revision'],w[k]['text']) for k in ('done','prompt','next')],[(2,'Add the parser'),(2,'Write a parser'),(2,'Test the parser')])
  card=next(x for x in store.list_projects() if x['id']==p); self.assertEqual((card['revision'],card['last']['summary'],card['last']['revision']),(3,'Add the parser',2))
  st=store.project_state(p)['latest']; self.assertEqual((st['revision'],st['summary'],st['next_steps'],st['next_revision']),(2,'Add the parser','Test the parser',2))
  brief=store.brief_me(p,'')['brief']; self.assertIn('Latest save r2',brief); self.assertIn('Next: Test the parser',brief)
  # A save that names no next step does not take the last one away, and says whose it is.
  save(p,{'app.py':'x=3\n'},'Tidy up'); g=store.get_project(p,history=False)
  self.assertEqual((g['work']['done']['revision'],g['work']['next']['revision']),(4,2)); self.assertIn('**Next steps (from revision 2):** Test the parser',store.start_page(p)['block'])
  self.assertIn('Next (from r2): Test the parser',store.brief_me(p,'')['brief'])
  # The words decide nothing: a person's save called like the hub's own is work. An older revision answers for itself.
  save(p,{'app.py':'x=4\n'},'Start page: rewritten by hand',prompt='p',next_steps='n'); g=store.get_project(p,history=False); self.assertNotIn('work',g)
  self.assertEqual(next(x for x in store.list_projects() if x['id']==p)['last']['summary'],'Start page: rewritten by hand'); self.assertNotIn('work',store.get_project(p,revision=1,history=False))
 def test_a_readme_refresh_is_known_by_its_board_task(self):
  p=self.project(); now=time.time(); hid=tag()+'aa'; other=tag()+'bb'
  with store.connect() as c:
   for h,by in ((hid,'readme-refresh'),(other,'web')):
    c.execute("INSERT INTO board_tasks(id,kind,project,title,status,handoff,created_by,created,updated) VALUES(?,?,?,?,?,?,?,?,?)",('bt_'+h,'task',p,'Bring the README up to date','review',h,by,now,now))
  from hubstore.revisions import _commit
  with store.connect() as c:
   m=json.loads(c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=1',(p,)).fetchone()[0])
   _commit(c,p,2,dict(summary='README refreshed',device='pc',event_id='worker-'+hid+'/1',next_steps='nothing'),m)
  self.assertEqual(next(x for x in store.list_projects() if x['id']==p)['last']['summary'],'first save'); self.assertEqual(store.get_project(p)['work']['next']['text'],'Write the parser')
  with store.connect() as c: _commit(c,p,3,dict(summary='README by hand',device='pc',event_id='task-'+other),m)
  self.assertEqual(next(x for x in store.list_projects() if x['id']==p)['last']['summary'],'README by hand')
 def test_writing_creates_the_page_and_tick_adds_the_part_once_per_new_save_when_quiet(self):
  p=self.project({'app.py':'x=1\n'})
  self.assertNotIn(p,sp.start_page_tick(later(60)))   # no state page: the hub never creates it by itself
  r=store.start_page_write(p,by='web'); self.assertEqual((r['revision'],r['created']),(2,True))
  page=text(p,'AI_CONTEXT.md'); self.assertIn('## How to work on this project',page); self.assertIn(sp.OPEN,page); self.assertIn('first save',page)
  m=_meta(p,2); self.assertEqual((m['device'],m['event_id']),('AI Hub','start-page-1'))
  q=self.project(); save(q,{'app.py':'x=2\n'},'second save')
  self.assertNotIn(q,sp.start_page_tick(later(5)))   # not quiet yet
  self.assertIn(q,sp.start_page_tick(later(20)))
  page=text(q,'AI_CONTEXT.md'); self.assertTrue(page.startswith(PAGE.rstrip())); self.assertIn('second save',page); self.assertEqual(rev(q),3)
  self.assertNotIn(q,sp.start_page_tick(later(40))); self.assertEqual(rev(q),3)   # once per new save
  save(q,{'app.py':'x=3\n'},'third save'); self.assertIn(q,sp.start_page_tick(later(20)))
  page=text(q,'AI_CONTEXT.md'); self.assertEqual(page.count(sp.OPEN),1); self.assertIn('third save',page); self.assertTrue(page.startswith(PAGE.rstrip()))
 def test_a_save_made_on_the_revision_before_merges_by_itself_and_keeps_the_part(self):
  p=self.project(); sp.start_page_tick(later(20)); self.assertEqual(rev(p),2)
  r=store.patch_files(p,1,'edit the rules',[{'path':'AI_CONTEXT.md','old':'- keep tests green','new':'- keep tests green\n- no new columns'}])
  self.assertEqual(r['revision'],3); page=text(p,'AI_CONTEXT.md'); self.assertIn('- no new columns',page); self.assertIn(sp.OPEN,page)
  store.checkpoint(p,3,'code',files={'app.py':enc('x=9\n')}); sp.start_page_tick(later(20)); self.assertEqual(rev(p),5)
  out=store.checkpoint(p,4,'more code',files={'app.py':enc('x=10\n')}); self.assertEqual(out['revision'],6)
  with self.assertRaisesRegex(ValueError,'Conflict'): store.checkpoint(p,4,'stale',files={'app.py':enc('x=11\n')})   # a real save in between still counts
 def test_a_hand_edit_or_removal_stops_it_until_taken_back(self):
  p=self.project(); sp.start_page_tick(later(20)); page=text(p,'AI_CONTEXT.md')
  save(p,{'AI_CONTEXT.md':page.replace('## Where the work stands','## Where the work stands\nMy own line')},'hand edit')
  self.assertNotIn(p,sp.start_page_tick(later(20))); self.assertEqual(store.start_page(p)['state'],'edited')
  with self.assertRaisesRegex(ValueError,'take_back'): store.start_page_write(p)
  r=store.start_page_write(p,take_back=True); self.assertTrue(r['revision']); self.assertNotIn('My own line',text(p,'AI_CONTEXT.md'))
  self.assertEqual(store.start_page(p)['state'],'kept')
  head,block,tail=sp._split(text(p,'AI_CONTEXT.md')); save(p,{'AI_CONTEXT.md':head+tail},'took it out')
  save(p,{'app.py':'x=5\n'},'work'); self.assertNotIn(p,sp.start_page_tick(later(20))); self.assertEqual(store.start_page(p)['state'],'removed')
  self.assertNotIn(sp.OPEN,text(p,'AI_CONTEXT.md'))
 def test_an_older_copy_of_the_hubs_own_part_is_not_an_edit(self):
  p=self.project(); sp.start_page_tick(later(20)); old=text(p,'AI_CONTEXT.md')
  save(p,{'app.py':'x=2\n'},'work'); sp.start_page_tick(later(20))
  save(p,{'AI_CONTEXT.md':old.replace('keep tests green','keep tests green always')},'agent rewrote the page from its older copy')
  self.assertIn(p,sp.start_page_tick(later(20))); page=text(p,'AI_CONTEXT.md'); self.assertIn('always',page); self.assertIn('agent rewrote',page)
 def test_empty_markers_say_where_it_goes_and_crlf_pages_stay_crlf(self):
  p=self.project({'AI_CONTEXT.md':'# Top\r\n\r\n<!-- aihub:start -->\r\n<!-- /aihub:start -->\r\n\r\n## Mine\r\n- keep\r\n'})
  self.assertEqual(store.start_page(p)['state'],'new'); self.assertIn(p,sp.start_page_tick(later(20)))
  page=text(p,'AI_CONTEXT.md'); self.assertNotIn('\n',page.replace('\r\n',''))   # every line ends in CRLF
  self.assertLess(page.index('first save'),page.index('## Mine')); self.assertTrue(page.endswith('## Mine\r\n- keep\r\n'))
  q=self.project({'AI_CONTEXT.md':'# Top\n\n<!-- aihub:start -->\nmy notes\n<!-- /aihub:start -->\n'})
  self.assertEqual(store.start_page(q)['state'],'edited'); self.assertNotIn(q,sp.start_page_tick(later(20)))
 def test_on_save_live_and_off(self):
  p=self.project(start_page='on_save',merge='on_save'); store.state_after_save(p,1)   # the server and the tools call it after every save
  self.assertIn(sp.OPEN,text(p,'AI_CONTEXT.md')); self.assertEqual(rev(p),2)   # written right after the first save
  r=save(p,{'docs/pending/n.md':'# Note one\n\n- did it\n'},'with a note')['revision']; store.state_after_save(p,r)
  self.assertEqual(rev(p),r+2)   # the save, the notes merge, the start page
  page=text(p,'AI_CONTEXT.md'); self.assertIn('with a note',page); self.assertNotIn('docs/pending/n.md',store.get_project(p,history=False)['manifest'])
  self.assertEqual(_meta(p,rev(p))['event_id'],f'start-page-{rev(p)-1}')
  q=self.project(start_page='live'); save(q,{'app.py':'x=2\n'},'two'); self.assertNotIn(q,sp.start_page_tick(later(60))); self.assertNotIn(sp.OPEN,text(q,'AI_CONTEXT.md'))
  self.assertIn('two',store.start_page(q)['block'])
  o=self.project({'app.py':'x=1\n'},start_page='off'); s=store.start_page(o); self.assertEqual((s['block'],s['mode']),('','off'))
  self.assertNotIn('Where the work stands',store.brief_me(o,'x')['brief'])
  with self.assertRaisesRegex(ValueError,'off'): store.start_page_write(o)
 def test_it_waits_for_locks_and_multi_part_saves_and_old_work(self):
  p=self.project(); key=store.tokens_create('Lock key '+tag())['id']
  store.lock_files(p,[{'path':'AI_CONTEXT.md'}],session='s1',auth=key)
  self.assertNotIn(p,sp.start_page_tick(later(20)))
  with self.assertRaisesRegex(ValueError,'lock'): store.start_page_write(p)
  store.unlock_files(p,paths=['AI_CONTEXT.md'],session='s1',auth=key)
  save(p,{'app.py':'x=2\n'},'big change, part 1 of 2'); self.assertNotIn(p,sp.start_page_tick(later(20)))
  save(p,{'app.py':'x=3\n'},'big change, part 2 of 2'); self.assertIn(p,sp.start_page_tick(later(20)))
  q=self.project()
  with store.connect() as c: c.execute("UPDATE meta SET value=? WHERE key='start_page_since'",(str(time.time()+600),))
  try: self.assertNotIn(q,sp.start_page_tick(later(20)))   # work saved before the hub had start pages waits for new work
  finally:
   with store.connect() as c: c.execute("UPDATE meta SET value='0' WHERE key='start_page_since'")
 def test_settings(self):
  p=self.project()
  for bad in (dict(start_page='sometimes'),dict(start_quiet=0),dict(start_quiet=2000),dict(start_quiet=True)):
   with self.subTest(bad=bad), self.assertRaises(ValueError): store.project_state_configure(p,**bad)
  s=store.project_state_configure(p,start_page='on_save',start_quiet=5)['settings']; self.assertEqual((s['start_page'],s['start_quiet']),('on_save',5))
  self.assertEqual(store.project_state_defaults_get()['settings']['start_page'],'when_quiet')
class StartPageServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app)
 def test_rpc_access_and_tools(self):
  from hubweb import operations
  self.assertIn('start_page',operations.OPS); self.assertIn('start_page_write',operations.OPS)
  self.assertIn('start_page',store.READ_OPS); self.assertIn('start_page_write',store.WRITES)
  tools={t.name for t in __import__('asyncio').run(self.server.mcp.list_tools())}
  self.assertTrue({'start_page','start_page_write'}<=tools)
  self.assertIn('js/start-page.js',self.server.CORE_WAVE2_3_FILES)
