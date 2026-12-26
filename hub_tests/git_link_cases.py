"""The two-way Git link (hub 1.60.0, hubstore/git_link.py, docs/git-link.md), against a fake GitHub and GitLab (hub_tests/fake_forge.py):
linking checks the token and branch and seals the token; the first look brings both sides together; each save becomes one commit under the
saver's name, never with a co-author line; commits come back as one revision; changes to different lines merge, the same lines pause the link
until the owner keeps one side; private files never cross; who may commit, must propose or is blocked (key, computer, agent; person and group on
a hub for more than one person); pull requests through the approvals inbox, for the owner or a project's maintainers; the CI gate on deploys;
GitLab; a branch that moved during a push; alerts when the token stops working; unlinking."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import shutil, subprocess
import store
from hubstore import access, git_link, git_remote
from hubstore.policy import Forbidden
from hubstore.save_hooks import Refused
from hubweb import operations
from hub_tests.fake_forge import FakeForge
from hub_tests.teamwork_users_cases import single
__all__=['GitLinkTests','GitLinkRulesTests','GitLinkProposalTests','GitLinkCiTests','GitLinkOfferTests','GitLinkTeamTests','GitLinkGitLabTests','GitLinkPortalTests']

def rev(p): return store.get_project(p,history=False)['revision']
def text(p,path):
 try: return store.read_file(p,path,include_base64=False)['text']
 except ValueError: return None

class GitBase(unittest.TestCase):
 provider='github'
 def setUp(self):
  self.t=tag()
  self.forge=FakeForge(self.provider,files={'README.md':'# App\n','src/app.py':'one\ntwo\nthree\nfour\nfive\n'})
  for target,new in ((git_remote,'_git_http'),):
   patcher=unittest.mock.patch.object(target,new,self.forge.http); patcher.start(); self.addCleanup(patcher.stop)
  self.alerts=[]
  patcher=unittest.mock.patch.object(git_link,'notify_event',lambda event,title,body='',also=(),people=(),open='': self.alerts.append(dict(event=event,title=title,body=body,people=set(people))))
  patcher.start(); self.addCleanup(patcher.stop)
  patcher=unittest.mock.patch.object(git_link,'CI_EVERY',-1); patcher.start(); self.addCleanup(patcher.stop)   # every tick reads the checks again
  self.p=store.create_project('Git '+self.t)['id']
  self.own=store.tokens_create('Owner laptop '+self.t)['id']
 def link(self,settings=None,**kw):
  args=dict(provider=self.provider,repo='octo/app',branch='main',token=self.forge.token); args.update(kw)
  return store.git_link_set(self.p,settings=settings,**args)
 def tick(self,now=None): return git_link.git_links_tick(now=now,project_id=self.p)
 def linked(self,settings=None,files=None):
  """Linked and in step: the hub has Git's files (and `files`, sent to Git)."""
  if files: save(self.p,files,'start')
  self.link(settings); self.tick()
  self.assertEqual(store.git_link_get(self.p)['state'],'on',store.git_link_get(self.p)['last_error'])
 def head_commit(self,branch='main'): return self.forge.commits[self.forge.head(branch)]
 def own_save(self,files,summary='step',**kw):
  return store.checkpoint(self.p,rev(self.p),summary,files={k:enc(v) for k,v in files.items()},auth=kw.pop('auth',self.own),**kw)

class GitLinkTests(GitBase):
 def test_linking_checks_the_token_and_branch_and_seals_the_token(self):
  with self.assertRaisesRegex(ValueError,'provider'): self.link(provider='bitbucket')
  with self.assertRaisesRegex(ValueError,'token: paste'): self.link(token='short')
  with self.assertRaisesRegex(ValueError,'repo'): self.link(repo='not a repo')
  with self.assertRaisesRegex(ValueError,'hub/ is kept'): self.link(branch='hub/x')
  with self.assertRaisesRegex(ValueError,'Git link: .*(token|credentials)'): self.link(token='tok-wrong-token')
  with self.assertRaisesRegex(ValueError,'does not exist or has no commit'): self.link(branch='nope')
  self.forge.push_ok=False
  with self.assertRaisesRegex(ValueError,'may read the repository but not push'): self.link()
  self.forge.push_ok=True
  with self.assertRaisesRegex(ValueError,'needs the token'): store.git_link_set(self.p,'github','octo/app','main')
  with self.assertRaisesRegex(ValueError,'private folder'): self.link(folder='backups')
  got=self.link()
  self.assertTrue(got['linked']); self.assertTrue(got['token']); self.assertEqual((got['repo'],got['branch'],got['mode']),('octo/app','main','single'))
  self.assertEqual(got['web'],'https://github.com/octo/app')
  self.assertNotIn(self.forge.token,json.dumps(got)); self.assertNotIn(self.forge.token,json.dumps(store.git_links_list()))
  with store.connect() as c: self.assertNotIn(self.forge.token,c.execute('SELECT token FROM git_links WHERE project=?',(self.p,)).fetchone()[0])   # sealed
  self.assertIn('key:'+self.own,[k['subject'] for k in got['choices']['keys']])
  self.assertEqual(got['choices']['subjects'],['key','computer','agent'])   # person and group: a hub for more than one person
  self.assertEqual(store.git_link_set(self.p,settings={'poll':120})['settings']['poll'],120)   # the saved token is kept
  self.assertFalse(store.git_link_get(store.create_project('Plain '+self.t)['id'])['linked'])

 def test_the_first_look_brings_both_sides_together(self):
  save(self.p,{'notes.md':'hub notes\n'},'notes')
  self.link(settings={'author_name':'Erek Test','author_email':'erek@example.com'})
  self.assertEqual(self.tick(),1)
  self.assertEqual(text(self.p,'README.md'),'# App\n'); self.assertEqual(text(self.p,'src/app.py'),'one\ntwo\nthree\nfour\nfive\n')
  self.assertEqual(self.forge.files()['notes.md'],'hub notes\n')
  came=store.get_project(self.p)['history'][0]['metadata']
  self.assertTrue(came['summary'].startswith('From Git (octo/app@main): the files on the branch at commit '+self.forge.log()[1]['sha'][:12]),came['summary'])
  self.assertEqual(came['device'],'Git: octo/app@main')
  c=self.head_commit(); self.assertEqual((c['name'],c['email']),('Erek Test','erek@example.com'))
  self.assertIn('Hub-Project: '+self.p,c['message']); self.assertNotIn('co-authored',c['message'].lower())
  got=store.git_link_get(self.p); self.assertEqual((got['state'],got['behind'],got['conflicts'],got['last_error']),('on',0,0,None))
  n=len(self.forge.log()); r=rev(self.p)
  self.tick(); self.tick()
  self.assertEqual((len(self.forge.log()),rev(self.p)),(n,r))   # in step: nothing more either way

 def test_each_save_becomes_one_commit_under_the_savers_name(self):
  self.linked({'author_name':'Erek Test','author_email':'erek@example.com'})
  n=len(self.forge.log())
  self.own_save({'notes.md':'one\n'},'Add notes\n\nWhy: a test')
  r1=rev(self.p)
  self.own_save({'notes.md':'two\n'},'Change notes')
  self.tick()
  log=self.forge.log(); self.assertEqual(len(log),n+2)
  self.assertEqual(log[0]['message'].split('\n')[0],'Change notes'); self.assertIn(f'Hub-Revision: {rev(self.p)}',log[0]['message'])
  self.assertEqual(log[1]['message'].split('\n\n')[:2],['Add notes','Why: a test']); self.assertIn(f'Hub-Revision: {r1}',log[1]['message'])
  for x in log[:2]:
   self.assertEqual((x['name'],x['email']),('Erek Test','erek@example.com')); self.assertNotIn('co-authored',x['message'].lower())
  self.assertEqual(self.forge.files()['notes.md'],'two\n')
  store.checkpoint(self.p,rev(self.p),'Remove notes',deleted=['notes.md'],auth=self.own); self.tick()
  self.assertNotIn('notes.md',self.forge.files())
  store.git_link_set(self.p,settings={'who_trailers':True})
  store.agent_status_report(self.own,'claude-test','working',session='s-1',project_id=self.p)
  self.own_save({'more.md':'x\n'},'With trailers',session='s-1'); self.tick()
  msg=self.head_commit()['message']; self.assertIn('Hub-Agent: claude-test',msg); self.assertIn('Hub-Key: Owner laptop '+self.t,msg)

 def test_commits_come_back_and_different_lines_merge(self):
  self.linked()
  self.forge.push({'src/app.py':'one\ntwo\nthree\nfour\nFIVE\n','docs/new.md':'new\n'},'Fix five\n\nlonger text')
  self.tick()
  self.assertEqual(text(self.p,'src/app.py'),'one\ntwo\nthree\nfour\nFIVE\n'); self.assertEqual(text(self.p,'docs/new.md'),'new\n')
  self.assertEqual(store.get_project(self.p)['history'][0]['metadata']['summary'],'From Git (octo/app@main): Fix five')
  n=len(self.forge.log()); self.tick(); self.assertEqual(len(self.forge.log()),n)   # Git's own change is not sent back
  self.own_save({'src/app.py':'ONE\ntwo\nthree\nfour\nFIVE\n'})   # the hub changes line 1 ...
  self.forge.push({'src/app.py':'one\ntwo\nthree\nfour\nfive!\n'},'Five again')   # ... while Git changes line 5
  self.tick()
  both='ONE\ntwo\nthree\nfour\nfive!\n'
  self.assertEqual(text(self.p,'src/app.py'),both); self.assertEqual(self.forge.files()['src/app.py'],both)
  self.assertEqual(store.git_link_get(self.p)['state'],'on')
  self.forge.push({'docs/new.md':None},'Drop new'); self.tick()
  self.assertIsNone(text(self.p,'docs/new.md'))

 def test_the_same_lines_pause_the_link_until_one_side_is_kept(self):
  self.linked()
  self.own_save({'src/app.py':'HUB\ntwo\nthree\nfour\nfive\n'})
  self.forge.push({'src/app.py':'GIT\ntwo\nthree\nfour\nfive\n'},'Git one')
  self.tick()
  got=store.git_link_get(self.p)
  self.assertEqual((got['state'],got['why'],[f['path'] for f in got['conflict_files']]),('paused','conflict',['src/app.py']))
  self.assertIn('line 1',got['conflict_files'][0]['why'])
  self.assertEqual([a['title'] for a in self.alerts],['Git link paused: 1 file(s) changed on both sides'])
  self.assertEqual(self.tick(),0)   # paused: nothing crosses
  with self.assertRaisesRegex(ValueError,'Name files that are in conflict'): store.git_link_resolve(self.p,'git',['other.txt'])
  store.git_link_resolve(self.p,'git')
  self.assertEqual(text(self.p,'src/app.py'),'GIT\ntwo\nthree\nfour\nfive\n'); self.assertEqual(store.git_link_get(self.p)['state'],'on')
  self.own_save({'src/app.py':'HUB2\ntwo\nthree\nfour\nfive\n'})
  self.forge.push({'src/app.py':'GIT2\ntwo\nthree\nfour\nfive\n'},'Git two')
  self.tick(); self.assertEqual(store.git_link_get(self.p)['state'],'paused')
  store.git_link_resolve(self.p,'hub',['src/app.py'])
  self.assertEqual(self.forge.files()['src/app.py'],'HUB2\ntwo\nthree\nfour\nfive\n'); self.assertEqual(text(self.p,'src/app.py'),'HUB2\ntwo\nthree\nfour\nfive\n')
  got=store.git_link_get(self.p); self.assertEqual((got['state'],got['conflicts']),('on',0))
  store.git_link_set(self.p,settings={'on_conflict':'git'})   # or let one side always win
  self.own_save({'src/app.py':'HUB3\ntwo\nthree\nfour\nfive\n'}); self.forge.push({'src/app.py':'GIT3\ntwo\nthree\nfour\nfive\n'},'Git three')
  self.tick(); self.assertEqual(text(self.p,'src/app.py'),'GIT3\ntwo\nthree\nfour\nfive\n'); self.assertEqual(store.git_link_get(self.p)['state'],'on')

 def test_trouble_at_github_is_not_blamed_on_the_token(self):
  """1.307.0: a 502 says nothing about the token's Workflows permission; a refusal without a reason still does."""
  from hubstore import git_link as gl
  from hubstore.git_remote import GitError
  class R:
   provider='github'; verification=None
   def __init__(s,status): s.status=status
   def commit(s,*a,**k): raise GitError(f'GitHub answered {s.status}','other',s.status)
  for status,said in ((502,False),(500,False),(422,True)):
   with self.assertRaises(GitError) as e: gl._gl_commit(R(status),['.github/workflows/ci.yml'])
   self.assertEqual('Workflows' in str(e.exception),said,status)
 def test_a_kept_hub_side_holds_until_its_push_reaches_git(self):
  """1.85.1: on the first look there is no common base, so a file both sides hold differently pauses the link. Keeping the hub's version
  holds until the commit reaches Git: a push that GitHub turns away (here a token without Workflows, for a workflow file) does not bring the
  conflict back, and the link sends it once the token is fixed."""
  save(self.p,{'src/app.py':'HUB\n','.github/workflows/ci.yml':'on: push\n'},'hub side')
  self.link(); self.tick()
  got=store.git_link_get(self.p)
  self.assertEqual((got['state'],got['why'],[f['path'] for f in got['conflict_files']]),('paused','conflict',['src/app.py']))
  self.assertIn('added on both sides',got['conflict_files'][0]['why'])
  self.forge.fail=lambda method,path: (403,'Resource not accessible by personal access token') if method=='PATCH' and '/git/refs/heads/' in path else None
  got=store.git_link_resolve(self.p,'hub')
  self.assertEqual((got['state'],got['conflicts'],got['fails'],got['settled_files']),('on',0,1,[dict(path='src/app.py',keep='hub')]))
  self.assertIn('Workflows: read and write',got['last_error'])
  self.assertEqual(self.forge.files()['src/app.py'],'one\ntwo\nthree\nfour\nfive\n'); self.assertEqual(text(self.p,'README.md'),'# App\n')   # Git's side came in all the same
  self.tick()   # turned away again: the choice holds and nothing pauses
  got=store.git_link_get(self.p)
  self.assertEqual((got['state'],got['conflicts'],got['fails'],len(got['settled_files'])),('on',0,2,1))
  self.assertEqual([a['title'] for a in self.alerts].count('Git link paused: 1 file(s) changed on both sides'),1)
  self.forge.fail=None; self.tick()
  files=self.forge.files(); self.assertEqual((files['src/app.py'],files['.github/workflows/ci.yml']),('HUB\n','on: push\n'))
  self.assertEqual(text(self.p,'src/app.py'),'HUB\n')
  got=store.git_link_get(self.p); self.assertEqual((got['state'],got['conflicts'],got['fails'],got['settled_files'],got['behind']),('on',0,0,[],0))

 def test_a_save_made_while_gits_changes_come_in_is_kept(self):
  self.linked()
  self.forge.push({'src/app.py':'one\ntwo\nthree\nfour\nGIT\n'},'Git five')
  real=git_link._gl_tree; saved=[]
  def meanwhile(*a):
   got=real(*a)
   if not saved: saved.append(self.own_save({'src/app.py':'HUB\ntwo\nthree\nfour\nfive\n','other.txt':'o\n'},'Saved meanwhile'))
   return got
  with unittest.mock.patch.object(git_link,'_gl_tree',meanwhile): self.tick()
  both='HUB\ntwo\nthree\nfour\nGIT\n'
  self.assertEqual(text(self.p,'src/app.py'),both); self.assertEqual(text(self.p,'other.txt'),'o\n')
  self.tick()
  self.assertEqual(self.forge.files()['src/app.py'],both); self.assertEqual(self.forge.files()['other.txt'],'o\n')
  self.assertEqual(store.git_link_get(self.p)['behind'],0)

 def test_long_subjects_are_cut_at_a_clause_and_secrets_never_cross(self):
  self.linked(); n=len(self.forge.log())
  self.own_save({'k.txt':'1\n'},'Add the release notes step to the workflow, so every release says what it brings, and fix the old one\n\n'
   'token = "Zq8vN2mX4pL7rT1wY6bH3jK9sD5fG0aE"')  # aihub:allow-secret (made-up test value)
  self.tick(); m=self.forge.log()[0]['message']; subject=m.split('\n')[0]
  self.assertLessEqual(len(subject),72); self.assertTrue(subject.startswith('Add the release notes step to the workflow'),subject)
  self.assertIn('so every release says what it brings',m)   # the whole first line is kept in the body
  self.assertNotIn('Zq8vN2mX4pL7rT1wY6bH3jK9sD5fG0aE',m); self.assertIn('[redacted]',m); self.assertEqual(len(self.forge.log()),n+1)
 def test_far_behind_becomes_one_commit(self):
  self.linked()
  n=len(self.forge.log())
  with unittest.mock.patch.object(git_link,'SQUASH_OVER',2):
   for i in range(4): self.own_save({'n.txt':f'{i}\n'},f'save {i}')
   self.tick()
  log=self.forge.log(); self.assertEqual(len(log),n+1)
  self.assertEqual(log[0]['message'].split('\n')[0],'save 0 (+3 more)'); self.assertIn('\n\nHub revisions ',log[0]['message']); self.assertIn('save 3',log[0]['message'])
  self.assertEqual(self.forge.files()['n.txt'],'3\n'); self.assertEqual(store.git_link_get(self.p)['behind'],0)

 def test_private_and_excluded_files_never_cross(self):
  self.linked({'exclude':['build/','*.log']})
  self.own_save({'data.db':'rows','certs/server.p12':'p12','config.json':'{"token":1}','build/out.txt':'built','run.log':'log','ok.txt':'ok\n'})
  self.tick()
  files=self.forge.files()
  self.assertIn('ok.txt',files); self.assertFalse({'data.db','certs/server.p12','config.json','build/out.txt','run.log'}&set(files))
  self.forge.push({'backups/old.zip':'zip','dump.sqlite':'db','node_modules/x.js':'x','build/b.txt':'b','fine.txt':'fine\n'},'Mixed')
  self.tick()
  self.assertEqual(text(self.p,'fine.txt'),'fine\n')
  for path in ('backups/old.zip','dump.sqlite','build/b.txt'): self.assertIsNone(text(self.p,path))
  with unittest.mock.patch.object(git_link,'MAX_FILE',10):   # a file larger than the hub keeps stays in Git
   self.forge.push({'big.txt':'x'*50,'small.txt':'s\n'},'Big'); self.tick()
  self.assertIsNone(text(self.p,'big.txt')); self.assertEqual(text(self.p,'small.txt'),'s\n')
  self.assertEqual(store.git_link_get(self.p)['skipped'],['big.txt'])
  n=len(self.forge.log()); self.tick(); self.assertEqual(len(self.forge.log()),n)   # and the hub does not delete it in Git
  self.assertIn('big.txt',self.forge.files())

 def test_a_folder_of_the_repository(self):
  self.forge.push({'services/api/main.py':'api\n','services/web/x.js':'web\n'},'Monorepo')
  self.link(folder='services/api'); self.tick()
  self.assertEqual(text(self.p,'main.py'),'api\n'); self.assertIsNone(text(self.p,'README.md')); self.assertIsNone(text(self.p,'x.js'))
  self.own_save({'main.py':'api 2\n'}); self.tick()
  self.assertEqual(self.forge.files()['services/api/main.py'],'api 2\n'); self.assertEqual(self.forge.files()['README.md'],'# App\n')

 def test_the_branch_moved_while_the_hub_was_saving(self):
  self.linked()
  pushed=[]
  def race(method,path):
   if method=='PATCH' and not pushed: pushed.append(self.forge.push({'README.md':'# App by Git\n'},'Meanwhile'))
   return None
  self.forge.fail=race
  self.own_save({'hub.txt':'hub\n'}); self.tick()
  got=store.git_link_get(self.p); self.assertEqual(got['fails'],1); self.assertIn('moved on',got['last_error'])
  self.forge.fail=None; self.tick()
  self.assertEqual(self.forge.files()['hub.txt'],'hub\n'); self.assertEqual(text(self.p,'README.md'),'# App by Git\n')
  got=store.git_link_get(self.p); self.assertEqual((got['fails'],got['last_error']),(0,None)); self.assertEqual(self.alerts,[])

 def test_a_token_that_stops_working_alerts_once(self):
  self.linked()
  good=self.forge.token; self.forge.token='tok-revoked'
  self.own_save({'a.txt':'a\n'}); self.tick(); self.tick()
  got=store.git_link_get(self.p); self.assertEqual(got['fails'],2); self.assertIn('token',got['last_error'].lower())
  self.assertEqual([a['title'] for a in self.alerts],['Git link not working: octo/app@main'])
  self.forge.token=good; self.tick()
  self.assertEqual([a['title'] for a in self.alerts][-1],'Git link working again: octo/app@main')
  self.assertEqual(self.forge.files()['a.txt'],'a\n')
  store.git_link_pause(self.p); self.own_save({'b.txt':'b\n'}); self.tick()
  self.assertNotIn('b.txt',self.forge.files())
  store.git_link_pause(self.p,False); self.tick(); self.assertEqual(self.forge.files()['b.txt'],'b\n')

 def test_git_blob_ids_are_gits_own(self):
  self.assertEqual(git_remote.git_blob_id(b''),'e69de29bb2d1d6434b8b29ae775ad8c2e48c5391')
  self.assertEqual(git_remote.git_blob_id(b'hello\n'),'ce013625030ba8dba906f756967f9e9ca394464a')
  if shutil.which('git'):
   data=os.urandom(300)
   got=subprocess.run(['git','hash-object','--stdin'],input=data,capture_output=True).stdout.decode().strip()
   self.assertEqual(git_remote.git_blob_id(data),got)

 def test_unlinking_leaves_both_sides_as_they_are(self):
  self.linked({'ci_gate':True})
  store.home_set(self.p,self.own)
  self.own_save({'a.txt':'a\n'})
  self.assertEqual(len([d for d in store.deploys_held() if d['project']==self.p]),1)
  store.git_link_remove(self.p)
  self.assertEqual([d for d in store.deploys_held() if d['project']==self.p],[])   # it waited only for checks: it goes now
  self.assertFalse(store.git_link_get(self.p)['linked']); self.assertEqual(text(self.p,'a.txt'),'a\n'); self.assertIn('README.md',self.forge.files())
  self.own_save({'b.txt':'b\n'})   # saves are no longer checked or sent
  with self.assertRaisesRegex(ValueError,'not linked'): store.git_link_remove(self.p)

class GitLinkRulesTests(GitBase):
 def test_settings_are_checked(self):
  self.link()
  for bad,why in (({'nope':1},'unknown setting'),({'owner':'maybe'},'owner must be one of'),({'people':'propose'},'people is for a hub for more than one person'),
                  ({'ci_grace':5000},'ci_grace'),({'poll':5},'poll'),({'ci_gate':'yes'},'true or false'),({'author_email':'not an email'},'email'),
                  ({'rules':[{'subject':'key:nobody','action':'block'}]},'no such key'),({'rules':[{'subject':'person:x','action':'block'}]},'more than one person'),
                  ({'rules':[{'subject':'computer:laptop','action':'block'}]},'pc-'),({'rules':[{'subject':'key:'+self.own,'action':'maybe'}]},'each rule'),
                  ({'exclude':'build'},'exclude'),({'author_name':'two\nlines'},'one line')):
   with self.assertRaisesRegex(ValueError,why,msg=str(bad)): store.git_link_set(self.p,settings=bad)

 def test_who_may_commit_propose_or_is_blocked(self):
  self.linked()
  agent=store.tokens_create('Agent key '+self.t)['id']; pc=store.tokens_create('Desktop key '+self.t)['id']
  fp=hashlib.sha256(self.t.encode()).hexdigest()
  with store.connect() as c: c.execute('UPDATE tokens SET fingerprint=? WHERE id=?',(fp,pc))
  from hubstore.formats import _pc
  store.agent_status_report(agent,'codex','working',session='run-1',project_id=self.p)
  store.git_link_set(self.p,settings={'rules':[{'subject':'agent:codex','action':'propose'},{'subject':'computer:'+_pc(fp),'action':'block','note':'old desktop'}]})
  self.own_save({'mine.txt':'ok\n'})   # the owner's keys: commit
  with self.assertRaisesRegex(Refused,'sends changes from here through a pull request.*git_propose'): self.own_save({'x.txt':'x'},auth=agent,session='run-1')
  self.own_save({'x.txt':'x'},auth=agent,session='run-2')   # another agent on the same key
  with self.assertRaisesRegex(Refused,'rule for computer .* blocks changes'): self.own_save({'y.txt':'y'},auth=pc)
  save(self.p,{'portal.txt':'p\n'})   # the portal is never limited
  self.assertEqual(store.git_link_status(self.p,'run-1',auth=agent)['may'],'propose')
  self.assertEqual(store.git_link_status(self.p,'',auth=pc)['may'],'block')
  self.assertEqual(store.git_link_status(self.p,'',auth=self.own)['may'],'commit')
  store.git_link_set(self.p,settings={'owner':'propose','rules':[{'subject':'key:'+self.own,'action':'commit'}]})
  self.own_save({'mine2.txt':'ok\n'})   # a key rule beats the default
  with self.assertRaisesRegex(Refused,"link's default for your keys"): self.own_save({'z.txt':'z'},auth=agent,session='run-2')
  store.git_link_set(self.p,settings={'rules':[{'subject':'key:'+self.own,'action':'commit'},{'subject':'agent:codex','action':'block'}]})
  with self.assertRaisesRegex(Forbidden,'blocks changes from here, pull requests too'):
   store.git_propose(self.p,'t',[{'path':'README.md','content':'x\n'}],session='run-1',auth=agent)
  self.tick(); self.assertEqual(self.forge.files()['mine2.txt'],'ok\n'); self.assertNotIn('y.txt',self.forge.files())

 def test_a_replaced_key_keeps_its_rules(self):
  k=store.tokens_create('Rotating '+self.t)['id']
  self.linked({'rules':[{'subject':'key:'+k,'action':'block'}]})
  with store.connect() as c: c.execute('INSERT INTO key_rotations(old,new,at,made_by,grace_until,how) VALUES(?,?,?,?,?,?)',(k,self.own,time.time(),'test',time.time()+60,'test'))
  self.assertEqual(store.git_link_status(self.p,'',auth=self.own)['may'],'block')
  with store.connect() as c: c.execute('DELETE FROM key_rotations WHERE old=? AND new=?',(k,self.own))

 def test_the_operations_are_wired(self):
  for op in ('git_links_list','git_link_get','git_link_set','git_link_remove','git_link_pause','git_link_sync_now','git_link_resolve'): self.assertIn(op,operations.ADMIN)
  from hubweb import portal_login
  self.assertLessEqual({'git_link_set','git_link_resolve'},portal_login.STEPUP)
  self.assertIn('git_propose',operations.OPS); self.assertIn('git_link_status',operations.OPS)
  self.assertIn('git_propose',access.WRITES); self.assertIn('git_link_status',access.READ_OPS)
  import server
  self.assertEqual(server._rpc_args('git_propose',{'auth':'someone else'},'k1')['auth'],'k1')
  self.assertEqual(server._rpc_args('git_link_status',{},'k2')['auth'],'k2')

class GitLinkProposalTests(GitBase):
 def setUp(self):
  super().setUp()
  self.agent=store.tokens_create('Agent '+self.t)['id']
  self.linked({'rules':[{'subject':'key:'+self.agent,'action':'propose'}]})
 def propose(self,title='Fix the title',edits=None,**kw):
  return store.git_propose(self.p,title,edits or [{'path':'README.md','old':'# App','new':'# The App'}],body='Because.',session='s-9',auth=kw.pop('auth',self.agent),**kw)
 def test_a_proposal_opens_a_pull_request_that_approving_merges(self):
  got=self.propose()
  self.assertEqual((got['state'],got['number'],got['url']),('open',1,'https://github.com/octo/app/pull/1'))
  pr=self.forge.prs[1]; self.assertEqual((pr['head'],pr['base']),('hub/'+got['id'],'main')); self.assertIn('Proposed in AI Hub by Agent '+self.t,pr['body'])
  self.assertEqual(self.forge.files(pr['head'])['README.md'],'# The App\n'); self.assertEqual(self.forge.files()['README.md'],'# App\n')
  self.assertEqual(text(self.p,'README.md'),'# App\n')   # nothing saved in the hub yet
  self.assertNotIn('co-authored',self.forge.commits[self.forge.head(pr['head'])]['message'].lower())
  self.assertEqual([a['event'] for a in self.alerts],['approvals'])
  item=[i for i in store.approvals_inbox()['waiting'] if i['id']=='git:'+got['id']]
  self.assertEqual(len(item),1); self.assertEqual((item[0]['kind'],item[0]['asked_by'],item[0]['number']),('git','Agent '+self.t,1))
  self.assertIn('merge pull request #1',item[0]['what'])
  self.assertEqual([r['id'] for r in store.git_link_status(self.p,'',auth=self.agent)['my_requests']],[got['id']])
  done=store.approval_approve('git:'+got['id'])
  self.assertEqual((done['decision'],done['state']),('approved','merged'))
  self.assertEqual(self.forge.files()['README.md'],'# The App\n')
  self.tick(); self.assertEqual(text(self.p,'README.md'),'# The App\n')   # and comes back like any commit
  self.assertEqual(store.git_link_get(self.p)['requests'][0]['state'],'merged')
  with self.assertRaisesRegex(ValueError,'No such request'): store.approval_approve('git:'+got['id'])
 def test_declining_closes_it_and_deletes_its_branch(self):
  got=self.propose()
  store.approval_decline('git:'+got['id'])
  self.assertEqual(self.forge.prs[1]['state'],'closed'); self.assertNotIn('hub/'+got['id'],self.forge.branches)
  self.assertEqual(self.forge.files()['README.md'],'# App\n')
  self.assertEqual(store.approvals_inbox()['decided'][0]['decision'],'declined')
 def test_what_a_proposal_may_not_do(self):
  with self.assertRaisesRegex(ValueError,'not uploaded files'): self.propose(edits=[{'path':'x.bin','hash':'0'*64}])
  with self.assertRaisesRegex(ValueError,'never goes to Git'): self.propose(edits=[{'path':'secrets.pem','content':'x'}])
  with self.assertRaisesRegex(ValueError,'title'): self.propose(title='two\nlines')
  with self.assertRaisesRegex(ValueError,'change nothing'): self.propose(edits=[{'path':'README.md','content':'# App\n'}])
  with self.assertRaisesRegex(ValueError,'not linked'): store.git_propose(store.create_project('Plain '+self.t)['id'],'t',[{'path':'a','content':'b'}])
  self.forge.fail=lambda method,path: (422,'Validation Failed') if path.endswith('/pulls') else None
  with self.assertRaisesRegex(ValueError,'pull request was not opened'): self.propose()
  self.assertEqual([b for b in self.forge.branches if b.startswith('hub/')],[])   # its branch is deleted again
  self.assertEqual(store.git_link_get(self.p)['requests'][0]['state'],'failed')
 def test_checks_before_merging(self):
  store.git_link_set(self.p,settings={'ci_to_merge':True})
  got=self.propose(); head=self.forge.head('hub/'+got['id'])
  self.forge.set_check(head,'pending')
  with self.assertRaisesRegex(ValueError,'checks have not passed \\(pending'): store.approval_approve('git:'+got['id'])
  self.forge.set_check(head,'success')
  self.assertEqual(store.approval_approve('git:'+got['id'])['state'],'merged')
 def test_a_request_decided_at_the_forge(self):
  got=self.propose(); self.forge.prs[1]['state']='closed'
  git_link._gl_proposals_tick(self.p,time.time()+3600)
  self.assertEqual(store.git_link_get(self.p)['requests'][0]['state'],'closed')
  self.assertFalse([i for i in store.approvals_inbox()['waiting'] if i['id']=='git:'+got['id']])

class GitLinkCiTests(GitBase):
 def setUp(self):
  super().setUp()
  self.linked({'ci_gate':True})
  store.home_set(self.p,self.own)
 def held(self): return [d for d in store.deploys_held() if d['project']==self.p]
 def test_deploys_wait_for_passing_checks(self):
  self.own_save({'a.txt':'a\n'})
  held=self.held(); self.assertEqual(len(held),1)
  st=store.deploy_status(self.p); self.assertEqual(st['state'],'approval'); self.assertIn('Waiting for the Git checks',st['message'])
  self.assertEqual(st['homes'][0]['checks']['state'],'not_sent')
  self.tick()
  sha=self.forge.head(); self.assertEqual(self.held()[0]['id'],held[0]['id'])   # no checks yet
  item=[i for i in store.approvals_inbox()['waiting'] if i['id']=='deploy:'+held[0]['id']][0]
  self.assertEqual((item['checks']['state'],item['checks']['ci_only']),('none',True))
  self.forge.set_check(sha,'pending'); self.tick(); self.assertEqual(len(self.held()),1)
  self.forge.set_check(sha,'success'); self.tick()
  self.assertEqual(self.held(),[]); self.assertEqual(self.alerts,[])
 def test_failed_checks_keep_it_waiting_and_alert_once(self):
  self.own_save({'a.txt':'a\n'}); self.tick()
  self.forge.set_check(self.forge.head(),'failure','unit tests'); self.tick(); self.tick()
  held=self.held(); self.assertEqual(len(held),1)
  self.assertEqual([a['title'] for a in self.alerts],[f'Checks failed on revision {rev(self.p)} (octo/app@main)']); self.assertIn('unit tests',self.alerts[0]['body'])
  store.approval_approve('deploy:'+held[0]['id'],held[0]['revision'])   # the owner sends it anyway
  self.assertEqual(self.held(),[])
 def test_no_checks_after_the_grace_time(self):
  store.git_link_set(self.p,settings={'ci_grace':0})
  self.own_save({'a.txt':'a\n'}); self.tick(); self.tick()
  self.assertEqual(self.held(),[])   # no_ci allow: it goes
  store.git_link_set(self.p,settings={'no_ci':'hold'})
  self.own_save({'b.txt':'b\n'}); self.tick(); self.tick()
  self.assertEqual(len(self.held()),1); self.assertEqual([a['title'] for a in self.alerts],[f'No checks on revision {rev(self.p)} (octo/app@main)'])
  store.git_link_set(self.p,settings={'ci_gate':False}); self.tick()
  self.assertEqual(self.held(),[])   # the gate turned off: what waited only for checks goes
 def test_the_owners_own_hold_still_needs_the_owner(self):
  store.deploy_rule_set(self.p,'approve'); self.addCleanup(store.deploy_rule_set,self.p,'')
  self.own_save({'a.txt':'a\n'}); self.tick()
  self.forge.set_check(self.forge.head(),'success'); self.tick()
  held=self.held(); self.assertEqual(len(held),1)   # checks passed, but the deploy setting still asks the owner
  item=[i for i in store.approvals_inbox()['waiting'] if i['id']=='deploy:'+held[0]['id']][0]
  self.assertEqual((item['checks']['state'],item['checks']['ci_only']),('passed',False))

class GitLinkOfferTests(GitBase):
 """Push offers (hub 1.63.0): with push offer, the hub asks in Approvals before sending a revision that passed on the project's home
 computers, once nothing newer was saved for `quiet` minutes; Git's commits still come in on their own."""
 def setUp(self):
  super().setUp()
  self.linked({'push':'offer'})
  store.readme_refresh_set(self.p,dict(on=False))   # 1.84.0: these are about offers alone; readme_refresh_cases covers the README refresh's hold
  store.home_set(self.p,self.own)
  self.deployed()
  self.n=len(self.forge.log())
 def deployed(self,ok=True):
  """The home computer pulls what waits for it and its after-pull steps pass (or fail)."""
  for t in store.tasks_claim(self.own,20):
   store.tasks_report(self.own,t['id'],'done' if ok else 'failed',f"Pulled revision {max(t['revision']-1,0)} -> {t['revision']}")
 def offers(self): return [i for i in store.approvals_inbox()['waiting'] if i['project']==self.p and i.get('offer')]
 def later(self,minutes): return self.tick(now=time.time()+minutes*60)
 def state(self): return store.git_link_get(self.p)['offer']
 def rows(self):
  with store.connect() as c: return [(r['revision'],r['state']) for r in c.execute('SELECT revision,state FROM git_push_offers WHERE project=? ORDER BY revision',(self.p,))]
 def test_a_passing_revision_is_offered_after_the_quiet_minutes(self):
  self.own_save({'a.txt':'a\n'},'Add a'); r=rev(self.p)
  self.tick()
  self.assertEqual(len(self.forge.log()),self.n); self.assertNotIn('a.txt',self.forge.files())   # nothing goes on its own
  self.assertEqual((self.state()['status'],self.state()['revision']),('deploying',r)); self.assertEqual(store.git_link_get(self.p)['behind'],1)
  self.deployed(); self.tick()
  self.assertEqual(self.offers(),[]); self.assertEqual(self.state()['status'],'quiet')   # passed, but the quiet minutes have not gone by
  self.later(4); self.assertEqual(self.offers(),[])
  self.later(6)
  got=self.offers(); self.assertEqual(len(got),1)
  self.assertEqual((got[0]['revision'],got[0]['what'],got[0]['asked_by']),(r,f'send revision {r} to octo/app@main','the Git link'))
  self.assertTrue(got[0]['id'].startswith('git:push-')); self.assertNotIn('_keys',got[0])
  self.assertEqual([(a['event'],a['title']) for a in self.alerts],[('approvals',f"Send to Git? Revision {r} of Git {self.t}")])
  self.later(6); self.assertEqual(len(self.offers()),1); self.assertEqual(len(self.alerts),1)   # asked once
  self.assertEqual(self.state()['status'],'offered'); self.assertEqual(store.git_link_status(self.p,auth=self.own)['push'],'offer')
  with store.connect() as c: self.assertEqual([i['_keys'] for i in git_link._gl_all(c) if i['project']==self.p],[[self.own]])   # other tests' offers may wait too
  done=store.approval_approve(got[0]['id'])
  self.assertEqual((done['decision'],done['state']),('approved','approved'))
  self.tick()
  log=self.forge.log(); self.assertEqual(len(log),self.n+1); self.assertEqual(log[0]['message'].split('\n')[0],'Add a')
  self.assertEqual(self.forge.files()['a.txt'],'a\n'); self.assertEqual(self.rows(),[(r,'sent')])
  self.assertEqual((self.state()['status'],store.git_link_get(self.p)['behind']),('nothing',0))
  with self.assertRaisesRegex(ValueError,'No such request'): store.approval_approve(got[0]['id'])
  self.later(10); self.assertEqual(self.offers(),[])
 def test_a_newer_save_waits_for_its_own_turn(self):
  self.own_save({'a.txt':'1\n'},'one'); r1=rev(self.p); self.deployed()
  self.later(2)
  self.own_save({'a.txt':'2\n'},'two'); r2=rev(self.p)   # within the quiet minutes
  self.later(6); self.assertEqual(self.offers(),[]); self.assertEqual(self.state()['status'],'deploying')
  self.deployed(); self.later(6)
  got=self.offers(); self.assertEqual([i['what'] for i in got],[f'send revision {r2} to octo/app@main (revisions {r1} to {r2})'])
  self.own_save({'a.txt':'3\n'},'three'); r3=rev(self.p)   # after the offer: it is replaced
  self.tick(); self.assertEqual(self.offers(),[]); self.assertEqual(self.rows(),[(r2,'replaced')])
  self.deployed(); self.later(6)
  got=self.offers(); self.assertEqual([i['revision'] for i in got],[r3])
  store.approval_approve(got[0]['id']); self.tick()
  self.assertEqual([x['message'].split('\n')[0] for x in self.forge.log()[:3]],['three','two','one']); self.assertEqual(self.forge.files()['a.txt'],'3\n')
 def test_a_save_after_the_offer_or_a_decline_sends_nothing(self):
  self.own_save({'a.txt':'1\n'}); self.deployed(); self.later(6)
  first=self.offers()[0]
  self.own_save({'a.txt':'2\n'}); r2=rev(self.p)
  with self.assertRaisesRegex(ValueError,f'Revision {r2} was saved after this offer, so nothing was sent'): store.approval_approve(first['id'])
  self.tick(); self.assertEqual(len(self.forge.log()),self.n)
  self.deployed(); self.later(6)
  second=self.offers()[0]; self.assertEqual(second['revision'],r2)
  store.approval_decline(second['id']); self.later(6)
  self.assertEqual((len(self.forge.log()),self.offers(),self.state()['status']),(self.n,[],'declined'))   # not asked again for the same revision
  self.own_save({'b.txt':'b\n'}); self.deployed(); self.later(6)
  self.assertEqual([i['revision'] for i in self.offers()],[rev(self.p)])   # the next one that passes asks again
 def test_a_failed_deploy_is_not_offered(self):
  self.own_save({'a.txt':'1\n'}); self.deployed(ok=False); self.later(10)
  self.assertEqual((self.offers(),self.state()['status']),([],'deploying'))
 def test_gits_commits_still_come_in_while_the_hubs_wait(self):
  self.own_save({'src/app.py':'ONE\ntwo\nthree\nfour\nfive\n'},'Hub line one')
  self.forge.push({'src/app.py':'one\ntwo\nthree\nfour\nfive!\n','docs/g.md':'g\n'},'Git line five')
  self.tick(); self.tick()
  both='ONE\ntwo\nthree\nfour\nfive!\n'
  self.assertEqual((text(self.p,'src/app.py'),text(self.p,'docs/g.md')),(both,'g\n'))   # Git's commit came in and merged
  self.assertEqual(self.forge.files()['src/app.py'],'one\ntwo\nthree\nfour\nfive!\n'); self.assertEqual(len(self.forge.log()),self.n+1)   # the hub's change waits
  self.deployed(); self.later(6)
  got=self.offers(); self.assertEqual([i['revision'] for i in got],[rev(self.p)])
  store.approval_approve(got[0]['id']); self.tick()
  self.assertEqual(self.forge.files()['src/app.py'],both); self.assertEqual(self.forge.files()['docs/g.md'],'g\n')
  self.assertEqual(store.git_link_get(self.p)['state'],'on'); self.later(6); self.assertEqual(self.offers(),[])
  self.forge.push({'docs/g.md':'g2\n'},'Only Git'); self.tick(); self.deployed(); self.later(6)
  self.assertEqual((text(self.p,'docs/g.md'),self.offers(),self.state()['status']),('g2\n',[],'nothing'))   # nothing of the hub's to send: no offer
 def test_no_home_computer_and_the_settings(self):
  store.home_unset(self.p,self.own)
  store.git_link_set(self.p,settings={'quiet':0})
  self.own_save({'a.txt':'a\n'}); self.tick()
  self.assertEqual(len(self.offers()),1)   # nothing deploys it: it passed when it was saved
  with self.assertRaisesRegex(ValueError,'would wait on each other'): store.git_link_set(self.p,settings={'ci_gate':True})
  with self.assertRaisesRegex(ValueError,'quiet is 0 to 1440'): store.git_link_set(self.p,settings={'quiet':2000})
  with self.assertRaisesRegex(ValueError,'push must be one of'): store.git_link_set(self.p,settings={'push':'never'})
  store.git_link_set(self.p,settings={'push':'each_save'}); self.tick()   # each save goes on its own again
  self.assertEqual(self.forge.files()['a.txt'],'a\n'); self.assertEqual((self.offers(),self.rows()[-1][1]),([],'closed'))
  self.assertIsNone(store.git_link_get(self.p)['offer'])
 def offer_now(self):
  """The newest revision passes and the quiet minutes go by: the offers that wait then."""
  self.deployed(); self.later(6); return self.offers()
 def test_one_offer_for_each_version(self):
  """1.81.0: by version (the default), one offer covers a whole version once its last revision passed; revisions that keep the version Git
  already has wait for the next version."""
  self.assertEqual(store.git_link_get(self.p)['settings']['push_by'],'version')
  self.own_save({'server.py':"VERSION='1.0.0'  # shown by /healthz\n"},'Version 1.0.0'); r1=rev(self.p)
  self.tick(); self.assertEqual((self.state()['status'],self.state()['version']),('deploying','1.0.0'))
  got=self.offer_now(); self.assertEqual(len(got),1)
  self.assertEqual((got[0]['what'],got[0]['version'],got[0]['revision']),(f'send version 1.0.0 to octo/app@main (revision {r1})','1.0.0',r1))
  self.assertEqual(self.alerts[-1]['title'],f'Send to Git? Version 1.0.0 of Git {self.t}')
  self.assertIn(f'Its newest revision, {r1}, passed',self.alerts[-1]['body'])
  self.assertEqual((self.state()['status'],self.state()['version']),('offered','1.0.0'))
  store.approval_approve(got[0]['id']); self.tick()
  self.assertEqual(self.forge.files()['server.py'],"VERSION='1.0.0'  # shown by /healthz\n"); self.assertEqual(self.state()['status'],'nothing')
  self.own_save({'a.txt':'a\n'},'Add a'); r2=rev(self.p)
  self.assertEqual(self.offer_now(),[]); self.assertEqual(len(self.alerts),1)   # still 1.0.0, which Git has
  self.assertEqual((self.state()['status'],self.state()['version'],self.state()['revision']),('same_version','1.0.0',r2))
  self.own_save({'b.txt':'b\n'},'Add b')
  self.assertEqual(self.offer_now(),[]); self.assertNotIn('a.txt',self.forge.files())
  self.own_save({'server.py':"VERSION='1.1.0'  # shown by /healthz\n"},'Version 1.1.0'); r4=rev(self.p)
  self.tick(); self.assertEqual((self.state()['status'],self.state()['version']),('deploying','1.1.0'))
  got=self.offer_now(); self.assertEqual(len(got),1)
  self.assertEqual((got[0]['what'],got[0]['first_revision'],got[0]['version']),(f'send version 1.1.0 to octo/app@main (revisions {r2} to {r4})',r2,'1.1.0'))
  self.assertEqual(len(self.alerts),2)
  store.approval_approve(got[0]['id']); self.tick()
  files=self.forge.files(); self.assertEqual((files['a.txt'],files['b.txt'],files['server.py']),('a\n','b\n',"VERSION='1.1.0'  # shown by /healthz\n"))
  self.assertEqual((self.state()['status'],store.git_link_get(self.p)['behind']),('nothing',0))
 def test_a_kept_hub_side_waits_for_the_yes_without_pausing_again(self):
  """1.85.1: keeping the hub's version while the link asks before sending holds until the approved push sends it."""
  self.own_save({'src/app.py':'HUB\ntwo\nthree\nfour\nfive\n'},'Hub line one')
  self.forge.push({'src/app.py':'GIT\ntwo\nthree\nfour\nfive\n'},'Git line one')
  self.tick(); self.assertEqual(store.git_link_get(self.p)['why'],'conflict')
  got=store.git_link_resolve(self.p,'hub')
  self.assertEqual((got['state'],got['conflicts'],got['settled_files']),('on',0,[dict(path='src/app.py',keep='hub')]))
  self.tick(); self.assertEqual(self.forge.files()['src/app.py'],'GIT\ntwo\nthree\nfour\nfive\n')   # it waits for the yes
  got=self.offer_now(); self.assertEqual(len(got),1)
  store.approval_approve(got[0]['id']); self.tick()
  self.assertEqual(self.forge.files()['src/app.py'],'HUB\ntwo\nthree\nfour\nfive\n'); self.assertEqual(text(self.p,'src/app.py'),'HUB\ntwo\nthree\nfour\nfive\n')
  got=store.git_link_get(self.p); self.assertEqual((got['state'],got['conflicts'],got['settled_files']),('on',0,[]))
 def test_a_declined_version_asks_again_with_its_next_revision(self):
  self.own_save({'VERSION':'2.0.0\n'},'Version 2.0.0')
  got=self.offer_now(); self.assertEqual(got[0]['version'],'2.0.0')
  store.approval_decline(got[0]['id']); self.later(10)
  self.assertEqual(self.offers(),[]); self.assertEqual((self.state()['status'],self.state()['version']),('declined','2.0.0'))
  self.own_save({'a.txt':'a\n'},'Add a'); r=rev(self.p)   # Git still has no 2.0.0, so this revision asks again
  got=self.offer_now(); self.assertEqual(len(got),1)
  self.assertEqual((got[0]['revision'],got[0]['version']),(r,'2.0.0')); self.assertTrue(got[0]['what'].startswith('send version 2.0.0 to octo/app@main (revisions '))
 def test_by_revision_and_where_the_version_is_read(self):
  self.own_save({'a.txt':'a\n'},'Add a'); r=rev(self.p)   # no file names a version: offered by revision
  got=self.offer_now(); self.assertEqual((got[0]['what'],got[0]['version']),(f'send revision {r} to octo/app@main',None))
  self.assertEqual(self.alerts[-1]['title'],f'Send to Git? Revision {r} of Git {self.t}')
  store.approval_approve(got[0]['id']); self.tick()
  store.git_link_set(self.p,settings={'version_file':'web/package.json'})
  self.own_save({'web/package.json':'{\n  "name": "web",\n  "version": "3.2.1"\n}\n','VERSION':'9.9.9\n'},'Web 3.2.1')
  got=self.offer_now(); self.assertEqual(got[0]['version'],'3.2.1')   # version_file wins over VERSION
  store.approval_approve(got[0]['id']); self.tick()
  store.git_link_set(self.p,settings={'push_by':'revision'})
  self.own_save({'b.txt':'b\n'},'Add b'); r=rev(self.p)   # same version, but each revision is offered again
  got=self.offer_now(); self.assertEqual((got[0]['what'],got[0]['version']),(f'send revision {r} to octo/app@main',None))
  self.assertEqual(store.git_link_get(self.p)['settings']['push_by'],'revision')
  with self.assertRaisesRegex(ValueError,'push_by must be one of'): store.git_link_set(self.p,settings={'push_by':'sometimes'})
  with self.assertRaisesRegex(ValueError,'version_file is a path in the project'): store.git_link_set(self.p,settings={'version_file':'../VERSION'})
  for path,body,want in (('pyproject.toml','[project]\nname = "app"\nversion = "0.4.1"\n','0.4.1'),('setup.py',"setup(name='app', version='3.1')\n",'3.1'),
                         ('app.py','__version__ = "1.0.0rc1"\n','1.0.0rc1'),('notes.txt','version 5\n',None)):
   h=store.checkpoint(self.p,rev(self.p),'v',files={path:enc(body)},auth=self.own)
   with store.connect() as c: got=git_link._gl_version(c,self.p,rev(self.p),dict(git_link.GL_DEFAULTS,version_file=path))
   self.assertEqual(got,want,path)

class GitLinkTeamTests(GitBase):
 def setUp(self):
  super().setUp()
  store.hub_mode_set('multi'); self.addCleanup(single)
  self.sam=store.person_add('Sam '+self.t,'member'); self.mia=store.person_add('Mia '+self.t,'maintainer')
  self.s=store.tokens_create('sam laptop '+self.t,self.sam['id'])['id']; self.m=store.tokens_create('mia laptop '+self.t,self.mia['id'])['id']
  for who,role in ((self.sam,'member'),(self.mia,'maintainer')): store.project_member_set(self.p,who['id'],role)
  self.linked()
 def test_other_people_propose_by_default_and_maintainers_decide(self):
  got=store.git_link_get(self.p)
  self.assertEqual((got['mode'],got['settings']['people'],got['settings']['ci_to_merge']),('multi','propose',True))
  self.assertEqual(got['choices']['subjects'],['key','computer','agent','person','group'])
  with self.assertRaisesRegex(Refused,"link's default for people"): self.own_save({'s.txt':'s'},auth=self.s,session='sam-1')
  self.own_save({'o.txt':'owner\n'})   # the owner's keys commit
  req=store.git_propose(self.p,'Sam fixes the readme',[{'path':'README.md','old':'# App','new':'# App by Sam'}],session='sam-1',auth=self.s)
  head=self.forge.commits[self.forge.head('hub/'+req['id'])]
  self.assertEqual((head['name'],head['email']),(self.sam['name'],self.sam['id']+'@users.noreply.ai-hub.invalid'))
  self.assertFalse(store.approvals_mine(self.m)['allowed'])   # approvals_by owner: the owner decides alone
  store.teamwork_settings_set({'approvals_by':'maintainers'}); self.addCleanup(store.teamwork_settings_set,{'approvals_by':None})
  self.assertIn('git:'+req['id'],[i['id'] for i in store.approvals_mine(self.m)['waiting']])
  mine=store.git_propose(self.p,'Mia too',[{'path':'docs.md','content':'mia\n'}],session='mia-1',auth=self.m)
  self.assertNotIn('git:'+mine['id'],[i['id'] for i in store.approvals_mine(self.m)['waiting']])   # never their own
  self.forge.set_check(self.forge.head('hub/'+req['id']),'failure')
  with self.assertRaisesRegex(ValueError,'checks have not passed'): store.approval_decide_mine(self.m,'git:'+req['id'],'approve')
  self.forge.set_check(self.forge.head('hub/'+req['id']),'success')
  done=store.approval_decide_mine(self.m,'git:'+req['id'],'approve')
  self.assertEqual(done['state'],'merged'); self.assertIn('(maintainer)',store.approvals_inbox()['decided'][0]['decided_by'])
  self.tick(); self.assertEqual(text(self.p,'README.md'),'# App by Sam\n')
 def test_person_and_group_rules_and_commits_under_their_name(self):
  store.git_link_set(self.p,settings={'rules':[{'subject':'person:'+self.sam['id'],'action':'commit'},{'subject':'person:'+self.mia['id'],'action':'block'}]})
  self.own_save({'s.txt':'sam\n'},'Sam saves',auth=self.s,session='sam-1'); self.tick()
  c=self.head_commit(); self.assertEqual((c['name'],c['message'].split('\n')[0]),(self.sam['name'],'Sam saves'))
  with self.assertRaisesRegex(Refused,'rule for person .* blocks'): self.own_save({'m.txt':'m'},auth=self.m,session='mia-1')
  self.assertEqual(store.git_link_status(self.p,'mia-1',auth=self.m)['may'],'block')

class GitLinkGitLabTests(GitBase):
 provider='gitlab'
 def test_gitlab_both_ways_and_merge_requests(self):
  save(self.p,{'notes.md':'n\n'},'notes')
  got=self.link(); self.assertEqual(got['web'],'https://gitlab.com/octo/app')
  self.tick()
  self.assertEqual(self.forge.files()['notes.md'],'n\n'); self.assertEqual(text(self.p,'README.md'),'# App\n')
  self.own_save({'notes.md':'n2\n'},'GitLab save'); self.tick()
  self.assertEqual(self.forge.files()['notes.md'],'n2\n'); self.assertEqual(self.head_commit()['message'].split('\n')[0],'GitLab save')
  self.forge.push({'src/app.py':'gl\n'},'From GitLab'); self.tick()
  self.assertEqual(text(self.p,'src/app.py'),'gl\n')
  agent=store.tokens_create('GL agent '+self.t)['id']
  store.git_link_set(self.p,settings={'rules':[{'subject':'key:'+agent,'action':'propose'}]})
  req=store.git_propose(self.p,'MR',[{'path':'README.md','content':'# GL\n'}],auth=agent)
  self.assertEqual((req['number'],req['url']),(1,'https://gitlab.com/octo/app/-/merge_requests/1'))
  self.forge.set_check(self.forge.head('hub/'+req['id']),'success')
  store.approval_approve('git:'+req['id']); self.tick()
  self.assertEqual(text(self.p,'README.md'),'# GL\n')


class GitLinkPortalTests(unittest.TestCase):
 """The project Settings tab's Git link panel and the approvals inbox's pull requests (static/js/git-link.js, approvals.js)."""
 def test_the_settings_tab_has_the_panel(self):
  html=(ROOT/'static/index.html').read_text()
  self.assertIn('<div id="git-link"></div>',html)
  self.assertLess(html.index('static/js/git-link.js'),html.index('static/js/handoffs.js'))
  self.assertIn("renderGitLink()",(ROOT/'static/js/handoffs.js').read_text())
  js=(ROOT/'static/js/git-link.js').read_text()
  for call in ("api('git_link_get'","api('git_link_set'","api('git_link_remove'","api('git_link_pause'","api('git_link_sync_now'","api('git_link_resolve'"): self.assertIn(call,js)
  self.assertNotIn('innerHTML',js); self.assertIn("'password'",js)   # the token is typed into a password box and never shown again
  self.assertIn("git:['Pull request'",(ROOT/'static/js/approvals.js').read_text())
  self.assertIn("'Git push'",(ROOT/'static/js/approvals.js').read_text()); self.assertIn("gitSelect('git-push'",js)
 def test_portal_ops_exist_and_changes_need_a_fresh_sign_in(self):
  from hubweb import portal_login
  for op in ('git_links_list','git_link_get','git_link_set','git_link_remove','git_link_pause','git_link_sync_now','git_link_resolve'): self.assertIn(op,operations.ADMIN)
  for op in ('git_link_set','git_link_resolve'): self.assertIn(op,portal_login.STEPUP)
