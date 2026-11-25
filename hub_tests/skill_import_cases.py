"""Importing skills from a git repository or uploaded files."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hub_tests.skill_fixtures import COMMIT, REPO, SKILL_MD, make_tar, skill_files
import urllib.error, urllib.request

class SkillImportTests(unittest.TestCase):
 def setUp(self):
  import skill_import; self.si=skill_import; self.urls=[]
  def fake(url): self.urls.append(url); return make_tar(REPO,COMMIT)
  self.p=unittest.mock.patch.object(skill_import,'_fetch',fake); self.p.start(); self.addCleanup(self.p.stop)
  with store.connect() as c: c.execute("DELETE FROM skills WHERE name IN ('alpha','inner','beta','other','escape','gitdir')"); c.execute("DELETE FROM skill_versions WHERE name IN ('alpha','inner','beta','other','escape','gitdir')")
 def test_url_parsing_accepts_only_allowed_hosts(self):
  p=self.si.parse_repo
  self.assertEqual(p('https://github.com/o/r'),('github.com','o/r','',''))
  self.assertEqual(p('https://github.com/o/r.git'),('github.com','o/r','',''))
  self.assertEqual(p('https://github.com/o/r/tree/dev/skills/x'),('github.com','o/r','dev','skills/x'))
  self.assertEqual(p('https://github.com/o/r/tree/dev/skills','v1','z'),('github.com','o/r','v1','z'))
  self.assertEqual(p('https://gitlab.com/g/sub/r/-/tree/main/s'),('gitlab.com','g/sub/r','main','s'))
  for bad in ('http://github.com/o/r','https://evil.example/o/r','https://github.com.evil.example/o/r','https://u:p@github.com/o/r','https://github.com:444/o/r','https://github.com/o','https://github.com/o/r?x=1','file:///etc/passwd','https://github.com/o/r/issues/1','https://github.com/../r','',None):
   with self.assertRaises(ValueError,msg=bad): p(bad)
  with self.assertRaises(ValueError): p('https://github.com/o/r','../x')
  with self.assertRaises(ValueError): p('https://github.com/o/r','main','a/../b')
 def test_archive_urls_stay_on_known_hosts(self):
  self.assertEqual(self.si.archive_url('github.com','o/r',''),'https://codeload.github.com/o/r/tar.gz/HEAD')
  self.assertEqual(self.si.archive_url('gitlab.com','g/r','v1'),'https://gitlab.com/g/r/-/archive/v1/r.tar.gz')
 def test_scan_lists_skills_without_publishing(self):
  r=self.si.skill_import_git('https://github.com/o/r',dry_run=True)
  by={s['folder']:s for s in r['skills']}
  self.assertEqual(sorted(by),['other','skills/alpha','skills/alpha/nested','skills/bad','skills/beta'])
  self.assertEqual({k:v['status'] for k,v in by.items() if k!='skills/bad'},{'other':'ready','skills/alpha':'ready','skills/alpha/nested':'ready','skills/beta':'ready'})
  self.assertEqual(by['skills/bad']['status'],'error'); self.assertEqual(by['skills/alpha']['files'],2)  # SKILL.md + run.py; link, binary and the nested skill are not part of it
  self.assertTrue(any('blob.bin' in s for s in r['skipped'])); self.assertTrue(r['source'].endswith(COMMIT[:10]),r['source'])
  with self.assertRaises(ValueError): store.skill_get('alpha')
  self.assertNotIn('escape',json.dumps(r)); self.assertNotIn('gitdir',json.dumps(r))
  self.assertEqual(self.urls,['https://codeload.github.com/o/r/tar.gz/HEAD'])
 def test_import_selected_and_subpath_and_idempotence(self):
  r=self.si.skill_import_git('https://github.com/o/r/tree/main/skills',names=['alpha','inner'])
  st={s.get('name',s['folder']):s['status'] for s in r['skills']}
  self.assertEqual(st,{'alpha':'added','inner':'added','beta':'not selected','skills/bad':'error'})
  self.assertEqual(self.urls[-1],'https://codeload.github.com/o/r/tar.gz/main')
  got=store.skill_get('alpha',include_files=True); self.assertEqual(sorted(got['contents']),['SKILL.md','run.py']); self.assertEqual(got['author'],'web'); self.assertIn('github.com/o/r@main',got['changelog'])
  with self.assertRaises(ValueError): store.skill_get('other')   # outside the chosen folder
  again=self.si.skill_import_git('https://github.com/o/r/tree/main/skills',names=['alpha'])
  self.assertEqual([s['status'] for s in again['skills'] if s.get('name')=='alpha'],['unchanged'])
 def test_hostile_archives_are_rejected_or_ignored(self):
  def serve(entries): self.si._fetch=lambda url: make_tar(entries)
  serve({'repo/readme':'x'})
  with self.assertRaises(ValueError): self.si.skill_import_git('https://github.com/o/r')   # no SKILL.md
  serve({'repo/SKILL.md':SKILL_MD%('rootskill','Lives at the repository root.'),'/abs/SKILL.md':'x'})
  r=self.si.skill_import_git('https://github.com/o/r'); self.assertEqual([s['name'] for s in r['skills']],['rootskill'])
  store.skill_delete('rootskill')
  self.si._fetch=lambda url: b'not a gzip'
  with self.assertRaises(ValueError): self.si.skill_import_git('https://github.com/o/r')
  old=self.si.MAX_UNPACKED; self.si.MAX_UNPACKED=1000
  try:
   self.si._fetch=lambda url: make_tar({'repo/SKILL.md':SKILL_MD%('big','x'),'repo/pad.txt':'a'*5000})
   with self.assertRaises(ValueError) as cm: self.si.skill_import_git('https://github.com/o/r')
   self.assertIn('expands',str(cm.exception))
  finally: self.si.MAX_UNPACKED=old
 def test_redirects_may_not_leave_allowed_hosts(self):
  h=self.si._Redirect(); req=urllib.request.Request('https://github.com/o/r')
  for target in ('http://codeload.github.com/x','https://evil.example/x','https://169.254.169.254/latest','https://codeload.github.com:8443/x','file:///etc/passwd'):
   with self.assertRaises(urllib.error.URLError,msg=target): h.redirect_request(req,None,302,'Found',{},target)
  self.assertIsNotNone(h.redirect_request(req,None,302,'Found',{},'https://codeload.github.com/o/r/tar.gz/HEAD'))
 def test_skill_add_names_from_frontmatter(self):
  r=self.si.skill_add(skill_files('uploaded'),'from test'); self.assertEqual((r['name'],r['version']),('uploaded',1)); self.assertEqual(store.skill_get('uploaded')['author'],'web')
  with self.assertRaises(ValueError): self.si.skill_add({'a.md':'x'})
  store.skill_delete('uploaded')
