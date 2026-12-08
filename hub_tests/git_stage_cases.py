"""Branch mode and SSH signing for the Git link (hub 1.86.0, hubstore/git_link.py, hubstore/git_sign.py, docs/git-link.md), against the fake
GitHub and GitLab (hub_tests/fake_forge.py): with stage_branch set, the hub's changes wait on that branch as one commit on top of the linked
branch, and the linked branch moves to it (or its pull request merges) only once its checks pass; failed checks and no checks alert once and
merge nothing; a branch that moved is staged on top again; a protected branch blocks with advice and request mode merges a pull request;
turning branch mode off cleans up. With sign on, every commit carries an SSH signature GitHub can verify; the owner hears once while GitHub
shows it Unverified; the key is sealed or read from a file, never shown or logged; a key with a passphrase is refused."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, os, shutil, tempfile
import store
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
from hubstore import git_sign
from hub_tests.git_link_cases import GitBase, rev, text
__all__=['GitStageTests','GitStageGitLabTests','GitSignTests']

def ed_key(passphrase=None):
 k=ed25519.Ed25519PrivateKey.generate()
 if passphrase: return k.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.BestAvailableEncryption(passphrase)).decode()
 return k.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.OpenSSH,serialization.NoEncryption()).decode()

class GitStageTests(GitBase):
 def stage(self): return store.git_link_get(self.p)['stage']
 def titled(self,words): return [a for a in self.alerts if words in a['title']]

 def test_the_settings_are_checked(self):
  with self.assertRaisesRegex(ValueError,'another branch than the linked one'): self.link(settings={'stage_branch':'main'})
  with self.assertRaisesRegex(ValueError,'12 hex'): self.link(settings={'stage_branch':'hub/0123456789ab'})
  with self.assertRaisesRegex(ValueError,'stage_merge must be one of'): self.link(settings={'stage_branch':'hub/next','stage_merge':'yolo'})
  got=self.link(settings={'stage_branch':'hub/next'})
  self.assertEqual((got['settings']['stage_branch'],got['settings']['stage_merge'],got['stage']),('hub/next','fast_forward',None))
  self.assertEqual(store.git_link_status(self.p)['stage_branch'],'hub/next')

 def test_a_save_waits_on_the_staging_branch_until_its_checks_pass_then_main_moves_to_it(self):
  self.linked({'stage_branch':'hub/next'})
  main=self.forge.head('main')
  self.own_save({'notes.md':'one\n'},'Add notes'); r=rev(self.p)
  self.tick()
  st=self.stage(); self.assertEqual((st['branch'],st['state'],st['revision']),('hub/next','waiting',r))
  self.assertEqual(self.forge.head('main'),main)   # nothing reaches main before its checks pass
  staged=self.forge.head('hub/next'); self.assertEqual(self.forge.commits[staged]['parents'],[main])
  self.assertEqual(self.forge.files('hub/next')['notes.md'],'one\n')
  self.assertNotIn('co-authored',self.forge.commits[staged]['message'].lower())
  self.tick(); self.assertEqual(self.forge.head('hub/next'),staged)   # the same changes are staged once
  self.forge.set_check(staged,'pending'); self.tick(); self.assertEqual(self.stage()['state'],'pending')
  self.forge.set_check(staged,'success'); self.tick()
  self.assertEqual(self.forge.head('main'),staged)   # fast-forward: main is the commit that passed
  self.assertIsNone(self.forge.head('hub/next'))   # the staging branch is deleted
  self.tick()
  got=store.git_link_get(self.p)
  self.assertIsNone(got['stage']); self.assertEqual((got['behind'],got['synced_revision'],got['state']),(0,r,'on'))
  self.assertEqual(got['commits'][0]['commit'],staged[:12])
  n=len(self.forge.log()); self.tick(); self.assertEqual(len(self.forge.log()),n)   # in step: nothing more
  self.assertEqual(self.titled('staged'),[])

 def test_failed_checks_alert_once_and_main_stays_until_a_fix_passes(self):
  self.linked({'stage_branch':'hub/next'})
  main=self.forge.head('main')
  self.own_save({'notes.md':'broken\n'}); self.tick(); staged=self.forge.head('hub/next')
  self.forge.set_check(staged,'failure'); self.tick(); self.tick()
  st=self.stage(); self.assertEqual(st['state'],'failed'); self.assertIn('ci/test',st['detail'])
  self.assertEqual(self.forge.head('main'),main)
  got=self.titled('Checks failed on the staged changes'); self.assertEqual(len(got),1); self.assertIn('main stays as it is',got[0]['body'])
  self.own_save({'notes.md':'fixed\n'}); self.tick()
  new=self.forge.head('hub/next'); self.assertNotEqual(new,staged); self.assertEqual(self.forge.commits[new]['parents'],[main])
  self.assertEqual(self.stage()['state'],'waiting')
  self.forge.set_check(new,'success'); self.tick()
  self.assertEqual(self.forge.head('main'),new); self.assertEqual(self.forge.files()['notes.md'],'fixed\n')

 def test_no_checks_within_the_grace_merge_nothing_and_alert_once(self):
  self.linked({'stage_branch':'hub/next','ci_grace':0,'no_ci':'allow'})   # no_ci allow does not let an unchecked commit merge
  main=self.forge.head('main')
  self.own_save({'notes.md':'one\n'}); self.tick(); self.tick()
  self.assertEqual(self.stage()['state'],'no_checks'); self.assertEqual(self.forge.head('main'),main)
  got=self.titled('No checks on the staged changes'); self.assertEqual(len(got),1); self.assertIn('pushes to hub/next',got[0]['body'])

 def test_when_git_moves_the_hubs_changes_are_staged_again_on_top(self):
  self.linked({'stage_branch':'hub/next'})
  self.own_save({'notes.md':'one\n'}); self.tick(); first=self.forge.head('hub/next')
  moved=self.forge.push({'README.md':'# App, edited in Git\n'})
  self.forge.set_check(first,'success')   # passed, but main moved on since
  self.tick()
  self.assertEqual(text(self.p,'README.md'),'# App, edited in Git\n')   # Git's change came in
  self.assertEqual(self.forge.head('main'),moved)
  again=self.forge.head('hub/next'); self.assertNotEqual(again,first); self.assertEqual(self.forge.commits[again]['parents'],[moved])
  self.forge.set_check(again,'success'); self.tick()
  self.assertEqual(self.forge.head('main'),again)
  self.assertEqual((self.forge.files()['notes.md'],self.forge.files()['README.md']),('one\n','# App, edited in Git\n'))
  self.tick(); self.assertEqual(store.git_link_get(self.p)['behind'],0)

 def test_a_protected_branch_blocks_with_advice_and_request_mode_merges_a_pull_request(self):
  self.linked({'stage_branch':'hub/next'})
  self.forge.fail=lambda m,p:(422,'Cannot update this protected ref.') if m=='PATCH' and p.endswith('/git/refs/heads/main') else None
  main=self.forge.head('main')
  self.own_save({'notes.md':'one\n'}); self.tick(); staged=self.forge.head('hub/next')
  self.forge.set_check(staged,'success'); self.tick(); self.tick()
  self.assertEqual(self.stage()['state'],'blocked'); self.assertEqual(self.forge.head('main'),main)
  got=self.titled('could not merge the staged changes'); self.assertEqual(len(got),1); self.assertIn('stage_merge to request',got[0]['body'])
  self.forge.fail=None
  store.git_link_set(self.p,settings={'stage_merge':'request','merge_method':'merge'}); self.tick()
  pr=self.forge.prs[1]; self.assertEqual((pr['state'],pr['head'],pr['base']),('merged','hub/next','main'))
  self.assertIn('Do not push to hub/next',pr['body'])
  self.assertEqual(self.forge.files()['notes.md'],'one\n'); self.assertIsNone(self.forge.head('hub/next'))
  self.tick(); got=store.git_link_get(self.p); self.assertIsNone(got['stage']); self.assertEqual(got['behind'],0)
  n=len(self.forge.log()); self.tick(); self.assertEqual(len(self.forge.log()),n)

 def test_request_mode_opens_the_pull_request_at_once_and_turning_branch_mode_off_cleans_up(self):
  self.linked({'stage_branch':'hub/next','stage_merge':'request'})
  self.own_save({'notes.md':'one\n'}); self.tick()
  self.assertEqual(self.forge.prs[1]['state'],'open'); self.assertEqual(self.stage()['request'],'https://github.com/octo/app/pull/1')
  self.own_save({'notes.md':'two\n'}); self.tick()   # staged again: the same request carries it
  self.assertEqual(len(self.forge.prs),1); self.assertEqual(self.forge.files('hub/next')['notes.md'],'two\n')
  store.git_link_set(self.p,settings={'stage_branch':''}); self.tick()
  self.assertEqual(self.forge.prs[1]['state'],'closed'); self.assertIsNone(self.forge.head('hub/next'))
  self.assertEqual(self.forge.files()['notes.md'],'two\n')   # sent straight to main again
  self.assertIsNone(store.git_link_get(self.p)['stage'])

 def test_a_request_already_open_for_the_branch_is_found_again(self):
  self.linked({'stage_branch':'hub/next','stage_merge':'request'})
  self.own_save({'notes.md':'one\n'}); self.tick(); self.assertEqual(self.forge.prs[1]['state'],'open')
  with store.connect() as c: c.execute('UPDATE git_stages SET number=NULL,url=? WHERE project=?',('',self.p))   # the hub lost track of it
  self.tick()
  self.assertEqual(len(self.forge.prs),1); self.assertEqual(self.stage()['request'],'https://github.com/octo/app/pull/1')

class GitStageGitLabTests(GitBase):
 provider='gitlab'
 def test_gitlab_merges_through_a_merge_request(self):
  with self.assertRaisesRegex(ValueError,'set stage_merge to request'): self.link(settings={'stage_branch':'hub/next'})
  with self.assertRaisesRegex(ValueError,'sign works with GitHub'): self.link(settings={'sign':True},signing_key=ed_key())
  self.linked({'stage_branch':'hub/next','stage_merge':'request'})
  main=self.forge.head('main')
  self.own_save({'notes.md':'one\n'}); self.tick()
  staged=self.forge.head('hub/next'); self.assertEqual(self.forge.prs[1]['state'],'open'); self.assertEqual(self.forge.head('main'),main)
  self.forge.set_check(staged,'success'); self.tick()
  self.assertEqual(self.forge.prs[1]['state'],'merged'); self.assertEqual(self.forge.files()['notes.md'],'one\n')
  self.tick(); got=store.git_link_get(self.p); self.assertIsNone(got['stage']); self.assertEqual(got['behind'],0)

class GitSignTests(GitBase):
 def test_commits_are_signed_and_verified_once_the_key_is_on_the_account(self):
  key=ed_key(); body=key.splitlines()[1]   # a line of the private key itself
  with self.assertRaisesRegex(ValueError,'sign needs a key'): self.link(settings={'sign':True})
  with self.assertRaisesRegex(ValueError,'signing_key: '): self.link(signing_key='not a key')
  save(self.p,{'notes.md':'hub\n'},'notes')
  got=self.link(settings={'sign':True,'author_email':'dev@example.com'},signing_key=key)
  sg=got['signing']; self.assertEqual((sg['on'],sg['source'],sg['saved_key'],sg['problem']),(True,'saved',True,None))
  self.assertTrue(sg['public'].startswith('ssh-ed25519 ')); self.assertTrue(sg['fingerprint'].startswith('SHA256:'))
  self.assertEqual(sg['public'],git_sign.load_key(key).public)
  for shown in (got,store.git_links_list(),store.git_link_status(self.p)): self.assertNotIn(body,json.dumps(shown))
  with store.connect() as c: self.assertNotIn(body,c.execute('SELECT key FROM git_link_signing WHERE project=?',(self.p,)).fetchone()[0])   # sealed
  self.tick()
  c=self.head_commit(); self.assertTrue(c['signature'].startswith('-----BEGIN SSH SIGNATURE-----')); self.assertEqual(self.forge.files()['notes.md'],'hub\n')
  last=store.git_link_get(self.p)['signing']['last']; self.assertEqual((last['verified'],last['reason']),(False,'unknown_key'))
  got=[a for a in self.alerts if 'Unverified' in a['title']]; self.assertEqual(len(got),1); self.assertIn('Signing Key',got[0]['body'])
  self.own_save({'a.txt':'a\n'}); self.tick()
  self.assertEqual(len([a for a in self.alerts if 'Unverified' in a['title']]),1)   # once per reason
  self.forge.signing_keys.append(sg['public'])
  self.own_save({'b.txt':'b\n'}); self.tick()
  last=store.git_link_get(self.p)['signing']['last']; self.assertTrue(last['verified']); self.assertEqual(last['commit'],self.forge.head('main')[:12])
  with self.assertRaisesRegex(ValueError,'sign needs a key'): store.git_link_set(self.p,signing_key='')
  got=store.git_link_set(self.p,settings={'sign':False},signing_key='')
  self.assertEqual((got['signing']['on'],got['signing']['saved_key'],got['signing']['source']),(False,False,None))
  self.own_save({'c.txt':'c\n'}); self.tick(); self.assertFalse(self.head_commit().get('signature'))

 def test_a_key_file_on_the_hubs_computer(self):
  d=tempfile.mkdtemp(); self.addCleanup(shutil.rmtree,d,True); path=os.path.join(d,'hub_signing')
  with open(path,'w') as f: f.write(ed_key())
  with self.assertRaisesRegex(ValueError,'cannot be read'): self.link(settings={'sign':True,'signing_key_file':os.path.join(d,'missing')})
  with self.assertRaisesRegex(ValueError,'full path'): self.link(settings={'sign':True,'signing_key_file':'hub_signing'})
  save(self.p,{'notes.md':'hub\n'},'notes')
  got=self.link(settings={'sign':True,'signing_key_file':path})
  self.assertEqual(got['signing']['source'],'file'); self.assertTrue(got['signing']['public'].startswith('ssh-ed25519 '))
  self.tick(); self.assertTrue(self.head_commit()['signature'])
  os.remove(path); self.own_save({'b.txt':'x\n'}); self.tick()
  got=store.git_link_get(self.p); self.assertIn('signing key file',got['last_error']); self.assertNotIn('b.txt',self.forge.files())
  self.assertTrue(got['signing']['problem'])

 def test_a_key_with_a_passphrase_is_refused_and_the_key_is_never_logged(self):
  with self.assertRaisesRegex(ValueError,'passphrase'): self.link(signing_key=ed_key(b'secret words'))
  from hubweb import audit_web
  key=ed_key()
  self.assertNotIn('PRIVATE KEY',json.dumps(audit_web.summary('git_link_set',{'project_id':self.p,'signing_key':key,'settings':{'sign':True}}),default=str))

 def test_signed_staged_commits_land_as_signed(self):
  key=ed_key(); self.link(settings={'sign':True,'stage_branch':'hub/next'},signing_key=key); self.tick()
  self.forge.signing_keys.append(git_sign.load_key(key).public)
  self.own_save({'notes.md':'one\n'}); self.tick(); staged=self.forge.head('hub/next')
  self.assertTrue(self.forge.commits[staged]['signature'])
  self.forge.set_check(staged,'success'); self.tick()
  self.assertEqual(self.forge.head('main'),staged); self.assertTrue(store.git_link_get(self.p)['signing']['last']['verified'])
