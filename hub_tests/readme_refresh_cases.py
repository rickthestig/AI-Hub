"""README refresh on version rises (hub 1.79.0, hubstore/readme_refresh.py, docs/readme-refresh.md): the first look only notes the version;
a save that raises it past the trigger puts a refresh on the agent board for the project, and the Git link holds its push (no offer with
"Ask me after it passes", nothing sent with "each save") until the refresh is done, or a rebuild it asked for is done, or the owner lets it
go; commits made in Git still come in; a cancelled task lets the push go; versions are read from the usual files; the owner's controls."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import git_link, git_remote, readme_refresh as rr
from hubweb import operations
from hub_tests.fake_forge import FakeForge
from hub_tests.git_link_cases import GitBase, rev, text
__all__=['ReadmeVersionTests','ReadmeRefreshTests','ReadmeHoldTests','ReadmeEachSaveTests','ReadmePortalTests']

def tasks(p):
 with store.connect() as c: return [dict(r) for r in c.execute("SELECT * FROM board_tasks WHERE project=? AND created_by='readme-refresh' ORDER BY created",(p,))]
def finish(task_id,answer):
 """The board task ends with this answer, as if a worker answered and the review passed."""
 with store.connect() as c: c.execute('UPDATE board_tasks SET result=? WHERE id=?',(answer,task_id))
 store.board_task_set(task_id,status='done')
def clean():
 with store.connect() as c: c.execute("DELETE FROM board_tasks WHERE created_by='readme-refresh'")
def runs(p): return store.readme_refresh_get(p)['runs']
def pyver(v): return f"VERSION='{v}'  # shown by /healthz\n"

class ReadmeVersionTests(unittest.TestCase):
 def test_versions_are_read_from_the_usual_files(self):
  cases=[('package.json','{"name":"x","version":"2.4.1-beta.1"}','2.4.1'),('pyproject.toml','[project]\nname="x"\nversion = "0.9.3"\n','0.9.3'),
   ('Cargo.toml','[package]\nversion = "1.0.0"\n','1.0.0'),('setup.py','setup(name="x", version="3.2.1")','3.2.1'),('VERSION','v4.5.6\n','4.5.6'),
   ('server.py',"import os\nVERSION='1.78.0'  # bump\n",'1.78.0'),('pkg/__init__.py','__version__ = "0.1.2"\n','0.1.2'),
   ('server.py',"x='1.2.3'\n",None),('package.json','not json',None),('notes.txt','Release version: 7.8.9',  '7.8.9')]
  for path,body,want in cases: self.assertEqual(rr._version_in(path,body),want,path)
 def test_what_counts_as_a_rise(self):
  self.assertTrue(rr._rises('1.78.0','1.79.0','minor')); self.assertTrue(rr._rises('1.78.3','2.0.0','minor'))
  self.assertFalse(rr._rises('1.78.0','1.78.1','minor')); self.assertTrue(rr._rises('1.78.0','1.78.1','patch'))
  self.assertFalse(rr._rises('1.79.0','1.78.0','patch')); self.assertFalse(rr._rises('1.9.0','1.10.0','major')); self.assertTrue(rr._rises('1.9.0','2.0.0','major'))
  self.assertTrue(rr._rises('1.9.0','1.10.0','minor'))   # numbers, not text
  self.assertFalse(rr._rises('','1.0.0','patch')); self.assertFalse(rr._rises('1.0.0','bad','patch'))
 def test_the_verdict_line(self):
  self.assertEqual(rr._verdict('Updated the board section.\nREADME: refreshed'),('refreshed',''))
  self.assertEqual(rr._verdict('Done.\n**README: rewrite needed - the layout predates the board and Git link.**'),('rewrite','the layout predates the board and Git link'))
  self.assertEqual(rr._verdict('README: rewritten'),('refreshed',''))
  self.assertEqual(rr._verdict('No verdict line at all'),('refreshed',''))
  self.assertEqual(rr._verdict('README: full run needed - the board is a new main area'),('rewrite','the board is a new main area'))
  self.assertEqual(rr._verdict('README: full README run needed: new layout'),('rewrite','new layout'))
  self.assertEqual(rr._verdict('README: full run done'),('refreshed',''))
 def test_the_commit_message_block(self):
  ans=('Refreshed.\nBEGIN COMMIT MESSAGE\n```\nRelease 1.87.0: add release notes and full README runs to the refresh, so pushes describe themselves '
   'better than before\n\n- The refresh writes the commit message\nCo-authored-by: Someone <a@b.c>\nSigned-off-by: x\nHub-Revision: 4\n\n\n\n- Release notes\n```\n'
   'END COMMIT MESSAGE\nREADME: refreshed')
  m=rr._commit_message(ans); subject,_,body=m.partition('\n\n')
  self.assertLessEqual(len(subject),rr.SUBJECT_MAX); self.assertTrue(subject.startswith('Release 1.87.0: add release notes'))
  self.assertFalse(subject.endswith(' '))
  self.assertEqual(body,'- The refresh writes the commit message\n\n- Release notes')
  for bad in ('Co-authored','Signed-off','Hub-Revision','```'): self.assertNotIn(bad,m)
  self.assertEqual(rr._commit_message('no block here'),'')
  self.assertEqual(rr._commit_message('BEGIN COMMIT MESSAGE\nAdd a key\n\napi_key = "sk-live-9f8e7d6c5b4a39281706f5e4d3c2b1a0"\nEND COMMIT MESSAGE'),'')  # aihub:allow-secret (made-up test value)
  two='BEGIN COMMIT MESSAGE\nFirst try\nEND COMMIT MESSAGE\n**BEGIN COMMIT MESSAGE**\nAdd the board\n**END COMMIT MESSAGE**'
  self.assertEqual(rr._commit_message(two),'Add the board')

class ReadmeRefreshTests(unittest.TestCase):
 """A project the owner turned it on for, with no Git link."""
 def setUp(self):
  self.p=store.create_project('Readme '+tag())['id']
  save(self.p,{'server.py':pyver('1.4.0'),'README.md':'# App\n'},'start')
  self.addCleanup(clean)
 def on(self,**kw): return store.readme_refresh_set(self.p,dict(on=True,**kw))
 def test_off_until_turned_on_or_linked_and_the_first_look_only_notes_the_version(self):
  g=store.readme_refresh_get(self.p); self.assertFalse(g['on']); self.assertEqual(g['why'],'off until the project is linked to Git')
  save(self.p,{'server.py':pyver('1.5.0')}); rr.readme_refresh_tick(); self.assertEqual(tasks(self.p),[])
  g=self.on(); self.assertTrue(g['on']); self.assertEqual((g['version_file'],g['version'],g['runs']),('server.py','1.5.0',[]))
  rr.readme_refresh_tick(); self.assertEqual(tasks(self.p),[])
 def test_a_minor_rise_puts_a_refresh_on_the_board_and_a_patch_does_not(self):
  self.on(guidance='Say it is a cross agent, cross computer and cross user platform.'); r0=rev(self.p)
  save(self.p,{'server.py':pyver('1.4.1')}); rr.readme_refresh_tick(); self.assertEqual(tasks(self.p),[])
  save(self.p,{'a.py':'x\n'}); rr.readme_refresh_tick(); self.assertEqual(tasks(self.p),[])
  save(self.p,{'server.py':pyver('1.5.0')}); r=rev(self.p); rr.readme_refresh_tick()
  got=tasks(self.p); self.assertEqual(len(got),1); t=got[0]
  self.assertEqual((t['title'],t['kind'],t['size'],t['status']),('Refresh the README for 1.5.0','task','small','todo'))
  for part in ('it was last brought up to date for 1.4.0',f'since_revision={r0}',f'up to {r}','README files to keep current: README.md',
               'cross agent, cross computer','pause: wait for their saves','lock_files','"README: refreshed"','README: full run needed',
               'minor edits','docs/releases/1.5.0.md','BEGIN COMMIT MESSAGE','No co-author'):
   self.assertIn(part,t['detail'])
  self.assertEqual(store.board_task_get('web',t['id'])['created_by_label'],'README refresh')
  g=store.readme_refresh_get(self.p); self.assertEqual([(x['state'],x['to_version']) for x in g['runs']],[('refreshing','1.5.0')])
  self.assertTrue(g['holds_push'])
  finish(t['id'],'Added the new sections.\nBEGIN COMMIT MESSAGE\nRelease 1.5.0: add the new sections\n\nWhy: a test\nEND COMMIT MESSAGE\nREADME: refreshed')
  rr.readme_refresh_tick()
  g=store.readme_refresh_get(self.p); self.assertEqual(g['runs'][0]['state'],'done'); self.assertFalse(g['holds_push'])
  self.assertEqual(g['runs'][0]['commit_subject'],'Release 1.5.0: add the new sections'); self.assertFalse(g['runs'][0]['full'])
  with store.connect() as c:
   self.assertEqual(rr.commit_message_for(c,self.p,r,r),'Release 1.5.0: add the new sections\n\nWhy: a test')
   self.assertEqual(rr.commit_message_for(c,self.p,r+1,r+5),''); self.assertTrue(rr.message_waits(c,self.p,r-1)); self.assertFalse(rr.message_waits(c,self.p,r))
   self.assertEqual(rr.version_at(c,self.p,r),'1.5.0')
  self.assertEqual(g['refreshed_version'],'1.5.0')
  save(self.p,{'server.py':pyver('1.6.0')}); rr.readme_refresh_tick()
  t2=tasks(self.p)[-1]; self.assertIn(f"since_revision={g['refreshed_revision']}",t2['detail']); self.assertIn('last brought up to date for 1.5.0',t2['detail'])
 def test_patch_and_major_triggers(self):
  self.on(trigger='patch'); save(self.p,{'server.py':pyver('1.4.1')}); rr.readme_refresh_tick(); self.assertEqual(len(tasks(self.p)),1)
  clean(); store.readme_refresh_release(self.p)
  self.on(trigger='major'); save(self.p,{'server.py':pyver('1.9.0')}); rr.readme_refresh_tick(); self.assertEqual(tasks(self.p),[])
  save(self.p,{'server.py':pyver('2.0.0')}); rr.readme_refresh_tick(); self.assertEqual(len(tasks(self.p)),1)
 def test_a_rewrite_goes_to_the_supervisor_and_holds_until_it_is_done(self):
  self.on(); save(self.p,{'server.py':pyver('1.5.0')}); rr.readme_refresh_tick(); t=tasks(self.p)[0]
  finish(t['id'],'Refreshed.\nREADME: rewrite needed - the README predates the board, Git link and multi-user hub.'); rr.readme_refresh_tick()
  g=store.readme_refresh_get(self.p); run=g['runs'][0]
  self.assertEqual((run['state'],run['why']),('rewriting','the README predates the board, Git link and multi-user hub')); self.assertTrue(g['holds_push'])
  r2=tasks(self.p)[-1]; self.assertEqual((r2['title'],r2['size']),('Full README run for 1.5.0','big'))
  for part in ('the README predates the board','"README: full run done"','fullest, best-made version','animated','made-up sample data','upload_part',
               'docs/releases/1.5.0.md','BEGIN COMMIT MESSAGE'): self.assertIn(part,r2['detail'])
  finish(r2['id'],'Rebuilt it.\nREADME: full run done'); rr.readme_refresh_tick()
  g=store.readme_refresh_get(self.p); self.assertEqual(g['runs'][0]['state'],'done'); self.assertFalse(g['holds_push'])
 def test_rewrite_ask_waits_for_the_owner(self):
  self.on(rewrite='ask'); save(self.p,{'server.py':pyver('1.5.0')}); rr.readme_refresh_tick(); t=tasks(self.p)[0]
  alerts=[]
  with unittest.mock.patch.object(rr,'notify_event',lambda e,title,body='',**k: alerts.append(title)):
   finish(t['id'],'README: rewrite needed - out of date'); rr.readme_refresh_tick()
  self.assertEqual(alerts,[f"README of {store.get_project(self.p,history=False)['name']} needs a full run?"])
  run=runs(self.p)[0]; self.assertEqual(run['state'],'asking'); self.assertTrue(store.readme_refresh_get(self.p)['holds_push'])
  with self.assertRaisesRegex(ValueError,'not waiting'): store.readme_refresh_rewrite(self.p,'rr_nope')
  g=store.readme_refresh_rewrite(self.p,run['id'],rebuild=False); self.assertEqual(g['runs'][0]['state'],'done'); self.assertFalse(g['holds_push'])
  save(self.p,{'server.py':pyver('1.6.0')}); rr.readme_refresh_tick(); t=tasks(self.p)[-1]
  finish(t['id'],'README: rewrite needed - again'); rr.readme_refresh_tick(); run=runs(self.p)[0]
  g=store.readme_refresh_rewrite(self.p,run['id']); self.assertEqual(g['runs'][0]['state'],'rewriting'); self.assertEqual(tasks(self.p)[-1]['size'],'big')
 def test_a_cancelled_task_lets_the_push_go_and_a_rise_while_one_is_out_waits_its_turn(self):
  self.on(); save(self.p,{'server.py':pyver('1.5.0')}); rr.readme_refresh_tick(); t=tasks(self.p)[0]
  save(self.p,{'server.py':pyver('1.6.0')}); rr.readme_refresh_tick()
  self.assertEqual([x['state'] for x in runs(self.p)],['waiting','refreshing']); self.assertEqual(len(tasks(self.p)),1)
  save(self.p,{'server.py':pyver('1.7.0')}); rr.readme_refresh_tick(); self.assertEqual(runs(self.p)[0]['to_version'],'1.7.0')   # one waiting run, newest version
  store.board_task_set(t['id'],status='cancelled'); rr.readme_refresh_tick()
  self.assertEqual([x['state'] for x in runs(self.p)],['refreshing','cancelled']); self.assertEqual(tasks(self.p)[-1]['title'],'Refresh the README for 1.7.0')
  store.board_task_remove(tasks(self.p)[-1]['id']); rr.readme_refresh_tick()
  self.assertEqual(runs(self.p)[0]['state'],'cancelled'); self.assertFalse(store.readme_refresh_get(self.p)['holds_push'])
 def test_refresh_now_release_and_turning_it_off(self):
  with self.assertRaisesRegex(ValueError,'Turn the README refresh on'): store.readme_refresh_now(self.p)
  self.on(); g=store.readme_refresh_now(self.p)
  self.assertEqual(g['runs'][0]['state'],'refreshing'); self.assertEqual(tasks(self.p)[0]['title'],'Refresh the README for 1.4.0')
  self.assertTrue(g['holds_push'])
  g=store.readme_refresh_release(self.p); self.assertEqual(g['runs'][0]['state'],'skipped'); self.assertFalse(g['holds_push'])
  with self.assertRaisesRegex(ValueError,'Nothing holds the push'): store.readme_refresh_release(self.p)
  save(self.p,{'server.py':pyver('1.5.0')}); rr.readme_refresh_tick(); self.assertTrue(store.readme_refresh_get(self.p)['holds_push'])
  store.readme_refresh_set(self.p,dict(on=False)); rr.readme_refresh_tick()
  g=store.readme_refresh_get(self.p); self.assertEqual(g['runs'][0]['state'],'off'); self.assertFalse(g['holds_push'])
 def test_a_task_nobody_takes_alerts_once(self):
  self.on(); save(self.p,{'server.py':pyver('1.5.0')}); rr.readme_refresh_tick(); alerts=[]
  with unittest.mock.patch.object(rr,'notify_event',lambda e,title,body='',**k: alerts.append(title)):
   rr.readme_refresh_tick(now=time.time()+rr.WAIT_ALERT+5); rr.readme_refresh_tick(now=time.time()+rr.WAIT_ALERT*2)
  self.assertEqual(len(alerts),1); self.assertIn('waits for an agent',alerts[0])
 def test_settings_are_checked_and_a_named_version_file_is_used(self):
  for bad,msg in ((dict(trigger='weekly'),'trigger'),(dict(rewrite='sometimes'),'rewrite'),(dict(full_next='yes'),'full_next'),
                  (dict(commit_message=None),'commit_message'),(dict(release_notes='docs/{version}/{version}.md'),'release_notes'),
                  (dict(release_notes='notes/{name}.md'),'release_notes'),(dict(release_notes='../x/{version}.md'),'Invalid'),(dict(readmes=[]),'readmes'),(dict(readmes=['../x']),'Invalid'),
                  (dict(on='yes'),'on is'),(dict(hold_push=1),'hold_push'),(dict(guidance='x'*2000),'guidance'),(dict(colour='red'),'unknown')):
   with self.assertRaisesRegex(ValueError,msg): store.readme_refresh_set(self.p,bad)
  save(self.p,{'app/VERSION':'2.0.0\n'})
  g=self.on(version_file='app/VERSION',readmes=['README.md','docs/README.md']); self.assertEqual((g['version_file'],g['version']),('app/VERSION','2.0.0'))
  save(self.p,{'server.py':pyver('9.0.0')}); rr.readme_refresh_tick(); self.assertEqual(tasks(self.p),[])
  save(self.p,{'app/VERSION':'2.1.0\n'}); rr.readme_refresh_tick(); self.assertIn('README.md, docs/README.md',tasks(self.p)[0]['detail'])
 def test_never_full_run_the_box_and_full_run_now(self):
  self.on(rewrite='never',release_notes=''); save(self.p,{'server.py':pyver('1.5.0')}); rr.readme_refresh_tick(); t=tasks(self.p)[0]
  self.assertNotIn('full run needed',t['detail']); self.assertIn('do not ask for one',t['detail']); self.assertNotIn('Release notes:',t['detail'])
  finish(t['id'],'README: full run needed - big change'); rr.readme_refresh_tick()
  self.assertEqual(runs(self.p)[0]['state'],'done'); self.assertEqual(len(tasks(self.p)),1)   # never: no full run unless asked
  g=self.on(full_next=True); self.assertTrue(g['settings']['full_next'])
  save(self.p,{'server.py':pyver('1.6.0')}); rr.readme_refresh_tick(); t=tasks(self.p)[-1]
  self.assertEqual((t['title'],t['size']),('Full README run for 1.6.0','big')); self.assertIn('the owner asked for one',t['detail'])
  g=store.readme_refresh_get(self.p); self.assertFalse(g['settings']['full_next']); self.assertTrue(g['runs'][0]['full']); self.assertEqual(g['runs'][0]['state'],'rewriting')
  finish(t['id'],'BEGIN COMMIT MESSAGE\nRelease 1.6.0: rebuild the README\nEND COMMIT MESSAGE\nREADME: full run done'); rr.readme_refresh_tick()
  g=store.readme_refresh_get(self.p); self.assertEqual((g['runs'][0]['state'],g['runs'][0]['commit_subject']),('done','Release 1.6.0: rebuild the README'))
  g=store.readme_refresh_now(self.p,full=True); self.assertEqual(g['runs'][0]['state'],'rewriting'); self.assertEqual(tasks(self.p)[-1]['size'],'big')
  self.on(commit_message=False); finish(tasks(self.p)[-1]['id'],'BEGIN COMMIT MESSAGE\nAnother\nEND COMMIT MESSAGE\nREADME: full run done'); rr.readme_refresh_tick()
  g=store.readme_refresh_get(self.p); self.assertIsNone(g['runs'][0]['commit_subject'])
  with store.connect() as c: self.assertEqual(rr.commit_message_for(c,self.p,0,10**6),'')
 def test_the_operations_are_wired(self):
  for op in ('readme_refresh_get','readme_refresh_set','readme_refresh_now','readme_refresh_release','readme_refresh_rewrite'): self.assertIn(op,operations.ADMIN)
  self.assertIn('readme_refresh_get',operations.UNAUDITED)
  from hubstore import admins
  self.assertIn('readme_refresh_get',admins.ROLE_OPS['auditor'])
  maint=open(os.path.join(os.path.dirname(store.__file__),'hubweb','maintenance.py')).read(); self.assertIn('store.readme_refresh_tick()',maint)

class ReadmeBase(GitBase):
 def unlink(self):   # other suites count the links and offers left open
  try: store.git_link_remove(self.p)
  except ValueError: pass

class ReadmeHoldTests(ReadmeBase):
 """Linked with "Ask me after it passes": on by itself, and no offer while a refresh is open."""
 def setUp(self):
  super().setUp()
  self.addCleanup(clean); self.addCleanup(self.unlink)
  self.linked({'push':'offer','quiet':0},files={'server.py':pyver('1.78.0')})
  store.home_set(self.p,self.own); self.deployed(); self.n=len(self.forge.log())
 def deployed(self):
  for t in store.tasks_claim(self.own,20): store.tasks_report(self.own,t['id'],'done',f"Pulled revision {max(t['revision']-1,0)} -> {t['revision']}")
 def offers(self): return [i for i in store.approvals_inbox()['waiting'] if i['project']==self.p and i.get('offer')]
 def test_a_version_rise_holds_the_offer_until_the_readme_is_saved(self):
  g=store.readme_refresh_get(self.p); self.assertTrue(g['on']); self.assertEqual(g['why'],'on while the project is linked to Git')
  self.own_save({'server.py':pyver('1.79.0')},'Hub 1.79.0'); self.deployed(); self.tick()
  self.assertEqual(self.offers(),[])
  st=store.git_link_get(self.p); self.assertEqual(st['offer']['status'],'readme'); self.assertEqual(st['offer']['readme']['to_version'],'1.79.0')
  self.assertEqual(store.git_link_status(self.p,auth=self.own)['readme']['state'],'pending')
  rr.readme_refresh_tick(); t=tasks(self.p)[0]; self.tick(); self.assertEqual(self.offers(),[])
  self.forge.push({'docs/x.md':'from git\n'},'From Git'); self.tick(); self.assertEqual(text(self.p,'docs/x.md'),'from git\n')   # Git still comes in
  self.own_save({'README.md':'# App 1.79.0\n'},'README for 1.79.0'); self.deployed()
  finish(t['id'],'README: refreshed'); rr.readme_refresh_tick(); self.tick()
  got=self.offers(); self.assertEqual(len(got),1); self.assertEqual(got[0]['revision'],rev(self.p))
  self.assertIsNone(store.git_link_get(self.p)['readme'])
  store.approval_approve(got[0]['id']); self.tick()
  self.assertEqual(self.forge.files()['README.md'],'# App 1.79.0\n'); self.assertEqual(self.forge.files()['server.py'],pyver('1.79.0'))
 def test_hold_push_off_or_a_patch_rise_does_not_hold(self):
  self.own_save({'server.py':pyver('1.78.1')}); self.deployed(); self.tick(); self.assertEqual(len(self.offers()),1)
  store.approval_approve(self.offers()[0]['id']); self.tick()
  store.readme_refresh_set(self.p,dict(hold_push=False))
  self.own_save({'server.py':pyver('1.79.0')}); self.deployed(); self.tick(); self.assertEqual(len(self.offers()),1)
  rr.readme_refresh_tick(); self.assertEqual(len(tasks(self.p)),1)   # the refresh still runs, it only holds nothing

class ReadmeEachSaveTests(ReadmeBase):
 """Linked with each save going at once: nothing is sent while a refresh is open."""
 def setUp(self):
  super().setUp()
  self.addCleanup(clean); self.addCleanup(self.unlink)
  self.linked(files={'server.py':pyver('1.0.0')}); self.n=len(self.forge.log())
 def test_nothing_is_sent_until_the_refresh_ends(self):
  self.own_save({'server.py':pyver('1.1.0')}); self.tick(); self.assertEqual(len(self.forge.log()),self.n)
  self.assertEqual(store.git_link_get(self.p)['readme']['state'],'pending')
  rr.readme_refresh_tick(); t=tasks(self.p)[0]
  self.own_save({'README.md':'# App 1.1\n'}); self.tick(); self.assertEqual(len(self.forge.log()),self.n)
  finish(t['id'],'README: refreshed'); rr.readme_refresh_tick(); self.tick()
  self.assertEqual(self.forge.files()['server.py'],pyver('1.1.0')); self.assertEqual(self.forge.files()['README.md'],'# App 1.1\n')
 def test_the_refresh_writes_the_commit_message_and_the_held_revisions_go_as_one_commit(self):
  self.own_save({'server.py':pyver('1.1.0')},'Hub 1.1.0: add the board (part 1 of 2)'); self.tick()
  self.own_save({'board.py':'x\n'},'Hub 1.1.0: add the board (part 2 of 2)')
  rr.readme_refresh_tick(); t=tasks(self.p)[0]
  self.own_save({'README.md':'# App 1.1\n','docs/releases/1.1.0.md':'Adds the board.\n'},'README for 1.1.0'); self.tick(); self.assertEqual(len(self.forge.log()),self.n)
  finish(t['id'],'Done.\nBEGIN COMMIT MESSAGE\nRelease 1.1.0: add the agent board\n\n- A board where agents take tasks\nCo-authored-by: A Bot <bot@example.com>\n'
   'END COMMIT MESSAGE\nREADME: refreshed')
  rr.readme_refresh_tick(); self.tick()
  log=self.forge.log(); self.assertEqual(len(log),self.n+1); m=log[0]['message']
  self.assertTrue(m.startswith('Release 1.1.0: add the agent board\n\n- A board where agents take tasks\n\nHub revisions '),m)
  self.assertIn('README for 1.1.0',m); self.assertNotIn('co-authored',m.lower()); self.assertIn(f'Hub-Revision: {rev(self.p)}',m)
  self.assertEqual(self.forge.files()['docs/releases/1.1.0.md'],'Adds the board.\n')
  self.own_save({'b.txt':'y\n'},'Small fix'); self.tick(); self.assertEqual(self.forge.log()[0]['message'].split('\n')[0],'Small fix')   # used once
 def test_without_a_written_message_the_fallback_names_the_version_and_the_change(self):
  store.readme_refresh_set(self.p,dict(hold_push=False))
  with unittest.mock.patch.object(git_link,'SQUASH_OVER',1):
   self.own_save({'server.py':pyver('1.1.0')},'Hub 1.1.0: a much better search across every project and its files (part 1 of 2)')
   self.own_save({'s.py':'x\n'},'Hub 1.1.0: a much better search across every project and its files (part 2 of 2)')
   self.own_save({'t.py':'x\n'},'fix'); self.tick()
  m=self.forge.log()[0]['message']; subject=m.split('\n')[0]
  self.assertTrue(subject.startswith('Version 1.1.0: Hub 1.1.0: a much better search'),subject); self.assertTrue(subject.endswith('(+1 more)'),subject)
  self.assertLessEqual(len(subject),72); self.assertNotIn('part 1',subject)
 def test_send_without_waiting(self):
  self.own_save({'server.py':pyver('1.1.0')}); self.tick(); self.assertEqual(len(self.forge.log()),self.n)
  store.readme_refresh_release(self.p); self.tick(); self.assertEqual(self.forge.files()['server.py'],pyver('1.1.0'))

class ReadmePortalTests(unittest.TestCase):
 """The project Settings tab's README refresh panel (static/js/readme-refresh.js) and the Git link's note when it holds the push."""
 def test_the_panel_is_wired(self):
  root=os.path.dirname(store.__file__); html=open(os.path.join(root,'static','index.html')).read()
  self.assertIn('id="readme-refresh-panel"',html); self.assertIn('<div id="readme-refresh"></div>',html)
  self.assertLess(html.index('static/js/readme-refresh.js'),html.index('static/js/handoffs.js'))
  self.assertLess(html.index('static/js/git-link.js'),html.index('static/js/readme-refresh.js'))   # it uses the Git link panel's field helpers
  js=open(os.path.join(root,'static','js','readme-refresh.js')).read()
  for op in ('readme_refresh_get','readme_refresh_set','readme_refresh_now','readme_refresh_release','readme_refresh_rewrite'): self.assertIn(f"'{op}'",js)
  self.assertIn('renderReadmeRefresh()',open(os.path.join(root,'static','js','handoffs.js')).read())
  git=open(os.path.join(root,'static','js','git-link.js')).read(); self.assertIn("readme:'The push to Git waits for the README refresh'",git); self.assertIn('g.readme',git)
