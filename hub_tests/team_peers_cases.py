"""Hub 1.329.0: what testing two and three real hubs side by side showed (hubstore/peer_hubs.py, peer_jobs.py, profiles.py, setup_package.py, backup_check.py).
Both hubs are this test hub, as in peer_hubs_cases.py and peer_jobs_cases.py. portal_tests/team_peers_test.js does the Profiles page."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, shutil, sqlite3, subprocess, unittest, unittest.mock
from pathlib import Path
import store
from hubstore import approvals, backup_check, peer_hubs as ph, peer_jobs as pj
from hub_tests.peer_hubs_cases import PeerHubsTests as _Hubs, files, last_meta
from hub_tests.peer_jobs_cases import PeerJobsTests as _Jobs
__all__=['TeamPeersHubs','TeamPeersJobs','TeamPeersSetup']
ROOT=Path(__file__).resolve().parents[1]
def keys(): return {k['id'] for k in store.tokens_list()}

class TeamPeersHubs(unittest.TestCase):
 setUpClass=classmethod(_Hubs.setUpClass.__func__); setUp=_Hubs.setUp; tidy=_Hubs.tidy; transport=_Hubs.transport; share=_Hubs.share; link=_Hubs.link; tick=_Hubs.tick
 def test_what_ends_or_limits_a_share_reaches_a_key_made_to_replace_its_own(self):
  s=self.share(); new=store.key_rotate_own(s['key'])['id']; newer=store.key_rotate_own(new)['id']   # whoever holds the code can do this
  store.peer_share_set(s['id'],False)
  self.assertEqual({k['id']:k['read_only'] for k in store.tokens_list() if k['id'] in (s['key'],new,newer)},{s['key']:True,new:True,newer:True})
  store.peer_share_remove(s['id'])
  self.assertFalse(keys()&{s['key'],new,newer},'stop sharing leaves no key that still opens the project')
 def _waiting(self): return next((i for i in approvals.approvals_inbox()['waiting'] if i.get('kind')=='peer' and i['project']==self.guest),None)
 def test_a_review_keeps_what_the_other_hubs_saves_say_until_they_are_in(self):
  self.link(); store.peer_link_set(self.guest,settings=dict(incoming='review'))
  self.tick(); self.tick()   # a second look found nothing new, and used to empty the list
  w=self._waiting(); self.assertEqual([x[1] for x in w['summaries']],['first on the host'])
  approvals.approval_approve(w['id']); self.tick(); self.assertIn('first on the host',last_meta(self.guest)['summary'])
  save(self.host,{'README.md':'two\n'},summary='second there'); self.tick(); approvals.approval_decline(self._waiting()['id']); self.tick(); self.assertIsNone(self._waiting())
  save(self.guest,{'own.txt':'mine\n'},summary='own'); self.tick(); self.assertIn('own.txt',files(self.host))
  save(self.host,{'app.py':'x\n'},summary='third there'); self.tick(); self.tick()
  w=self._waiting(); self.assertEqual([x[1] for x in w['summaries']],['second there','third there'])   # the declined one comes with it
  approvals.approval_approve(w['id']); self.tick(); m=last_meta(self.guest)['summary']; self.assertIn('second there',m); self.assertIn('third there',m); self.assertNotIn('own',m)
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM peer_taken WHERE project=?',(self.guest,)).fetchone())
  save(self.host,{'app.py':'y\n'},summary='fourth there'); self.tick(); self.assertEqual([x[1] for x in self._waiting()['summaries']],['fourth there'])
 def test_a_binary_file_that_reads_as_text_is_never_merged_by_lines(self):
  blob=lambda a,b: '\0H\n'+a+'\nx\ny\nz\n'+b+'\0\n'
  save(self.host,{'image.dat':blob('1','1')}); self.link(); self.tick()
  save(self.host,{'image.dat':blob('2','1')}); save(self.guest,{'image.dat':blob('1','2')})
  v=self.tick(); self.assertEqual([(x['path'],x['why']) for x in v['conflicts']],[('image.dat','a binary file changed on both hubs')])

class TeamPeersJobs(unittest.TestCase):
 setUpClass=classmethod(_Jobs.setUpClass.__func__); setUp=_Jobs.setUp; transport=_Jobs.transport; offer=_Jobs.offer
 def test_a_job_that_ends_takes_a_replaced_key_with_it(self):
  for end in ('revoke','review'):
   job=self.offer()
   with store.connect() as c: key=c.execute('SELECT key FROM pj_jobs WHERE id=?',(job['id'],)).fetchone()[0]
   got=store.peer_job_accept(job['code']); new=store.key_rotate_own(key)['id']
   if end=='revoke': store.peer_job_revoke(job['id'])
   else: store.peer_job_submit(got['id'],dict(passed=True,failures=0,summary='ok')); store.peer_job_review(job['id'],True)
   self.assertFalse(keys()&{key,new},end)
 def test_the_same_result_sent_again_after_a_lost_answer_counts_as_sent(self):
  job=self.offer(); got=store.peer_job_accept(job['code']); result=dict(passed=True,failures=0,summary='ok'); real=pj._peer
  class Lost:
   def __init__(self,p): self.p=p
   def rpc(self,op,args): self.p.rpc(op,args); raise ph.PeerError('Could not reach hub.test: timeout','net')
  with unittest.mock.patch.object(pj,'_peer',side_effect=lambda r: Lost(real(r))):
   with self.assertRaisesRegex(ValueError,'Could not reach'): store.peer_job_submit(got['id'],result)
  with self.assertRaisesRegex(ValueError,'already received'): store.peer_job_submit(got['id'],dict(result,summary='another'))
  self.assertEqual(store.peer_job_submit(got['id'],result)['state'],'sent')
  self.assertEqual(next(x for x in store.peer_jobs_inbound() if x['id']==got['id'])['state'],'sent')

class TeamPeersSetup(unittest.TestCase):
 def test_a_check_asks_for_the_computer_an_allowed_list_needs_and_loading_still_refuses(self):
  text=json.dumps(dict(format='aihub-profile',schema=1,settings=dict(routing=dict(hub=dict(data='',computers=['host:not-here-'+tag()])))))
  got=store.profile_check(text=text); self.assertEqual(len(got['missing_hosts']),1); self.assertIn('none of the allowed computers',got['refused'][0]); self.assertFalse(got['unchanged']); self.assertEqual(got['changes'],[])
  with self.assertRaisesRegex(ValueError,'none of the allowed computers'): store.profile_apply(text=text,expect_sha256=got['sha256'])
 @unittest.skipUnless(shutil.which('node'),'node is not here')
 def test_the_profiles_page(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'team_peers_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stderr+r.stdout)
 def test_an_import_says_how_many_files_came(self):
  p=store.create_project('Pack '+tag())['id']; save(p,{'a.txt':'a\n','b.txt':'b\n'},'first'); text=store.setup_package_export(p)['text']
  got=store.setup_package_import(text,json.loads(text)['sha256']); self.assertEqual(got['files'],2); store.setup_package_undo(got['id'])
 def test_a_backups_label_counts_the_memories_of_the_whole_hub_too(self):
  c=sqlite3.connect(':memory:'); c.execute('CREATE TABLE memories(x)'); c.execute('CREATE TABLE hub_memories(x)'); c.execute('INSERT INTO memories VALUES(1)'); c.executemany('INSERT INTO hub_memories VALUES(?)',[(1,),(2,)])
  self.assertEqual(backup_check._backup_counts(c)['memories'],3)
