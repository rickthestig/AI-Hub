"""Hub 1.330.0: Azure DevOps on the Git link and in the work it brings in (hubstore/azure_remote.py; docs/git-link.md, docs/git-work.md). Everything runs against
hub_tests/fake_azure.FakeAzure, a stand-in written from Microsoft's documentation: nothing here reached the real service."""
from hub_tests.fixtures import *  # noqa: F401,F403
import base64, json, time, unittest, unittest.mock
import store
from hub_tests.fake_azure import FakeAzure, who
from hub_tests.git_link_cases import GitBase, text
from hub_tests.git_work_cases import WorkBase
from hub_tests.tracker_cases import TrackerBase
from hubstore import azure_boards as azb, azure_remote as az, git_link, git_remote, git_work, tracker_remote as tr, trackers as tk
from hubstore.git_remote import GitError

__all__=['AzurePlaceTests','AzureLinkTests','AzurePullTests','AzureStageTests','AzureChecksTests','AzureItemTests','AzureBuildTests','AzureReviewTests','AzureWordsTests','AzureBoardsTests','AzurePagesTests']
REPO='octo/Shop app/app'; WEB='https://dev.azure.com/octo/Shop%20app/_git/app'
class AzureBase(GitBase):
 provider='azure'
 def setUp(self):
  with unittest.mock.patch('hub_tests.git_link_cases.FakeForge',FakeAzure): super().setUp()
  p=unittest.mock.patch.object(az,'_sleep',lambda s: None); p.start(); self.addCleanup(p.stop)
 def link(self,settings=None,**kw): return super().link(settings,**{'repo':REPO,**kw})
 def remote(self,work=False,api='',token=None,branch='main'): return (az.work_remote_for if work else az.remote_for)('azure',api,self.forge.repo,branch,token or self.forge.token,True)

class AzurePlaceTests(unittest.TestCase):
 def test_names_and_addresses_people_paste(self):
  ok=az.azure_place; self.assertEqual(ok('octo/Shop app/app'),('','octo/Shop app/app'))
  for given in ('https://dev.azure.com/octo/Shop%20app/_git/app','https://octo@dev.azure.com/octo/Shop%20app/_git/app?path=/README.md&version=GBmain','https://octo.visualstudio.com/Shop%20app/_git/app',
    'https://octo.visualstudio.com/DefaultCollection/Shop%20app/_git/app','git@ssh.dev.azure.com:v3/octo/Shop%20app/app','octo/Shop app/_git/app'): self.assertEqual(ok(given),('','octo/Shop app/app'),given)
  self.assertEqual(ok('https://dev.azure.com/octo/_git/app'),('','octo/app/app'))   # the repository with its project's name
  self.assertEqual(ok('https://tfs.example.com/tfs/Main/Shop/_git/app','https://tfs.example.com/tfs'),('https://tfs.example.com/tfs','Main/Shop/app'))
  self.assertEqual(ok('http://10.0.0.5:8080/Main/Shop/_git/app','http://10.0.0.5:8080'),('http://10.0.0.5:8080','Main/Shop/app')); self.assertEqual(ok('Main/Shop/app','https://tfs.example.com'),('https://tfs.example.com','Main/Shop/app'))
  for fake in ('https://dev.azure.com.evil.example/octo/Shop/_git/app','https://github.com/octo/Shop/_git/app'):
   with self.assertRaisesRegex(ValueError,'is not dev.azure.com'): ok(fake)
  for bad in ('octo/app','a/b/c/d','octo/../app','octo/a?b/app','octo//app','https://dev.azure.com/octo/Shop','octo/_apis/app','octo/a%2f/app','octo/a\nb/app',''):
   with self.assertRaisesRegex(ValueError,'repo: '): ok(bad)

class AzureLinkTests(AzureBase):
 def test_linking_seals_the_token_and_shows_where_it_goes(self):
  got=self.link(repo='https://octo@dev.azure.com/octo/Shop%20app/_git/app'); self.assertEqual((got['provider'],got['repo'],got['web'],got['api']),('azure',REPO,WEB,''))
  self.assertNotIn(self.forge.token,json.dumps([got,store.git_links_list(),store.git_link_status(self.p)]))
  with store.connect() as c: self.assertNotIn(self.forge.token,c.execute('SELECT token FROM git_links WHERE project=?',(self.p,)).fetchone()[0])
  self.assertEqual(self.forge.branches.keys(),{'main'})   # trying to write left nothing there
 def test_what_is_wrong_is_said_when_linking(self):
  for page in (False,True):
   self.forge.page=page
   with self.assertRaisesRegex(ValueError,'did not accept the token'): self.link(token='not-the-token')
  self.forge.push_ok=False
  with self.assertRaisesRegex(ValueError,'not push to it.*Code: Read & write'): self.link()
  self.forge.push_ok=True
  with self.assertRaisesRegex(ValueError,'branch nope does not exist'): self.link(branch='nope')
  with self.assertRaisesRegex(ValueError,'no such organization'): self.link(repo='octo/Shop app/other')
  with self.assertRaisesRegex(ValueError,'organization/project/repository'): self.link(repo='octo/app')
  with self.assertRaisesRegex(ValueError,'sign works with GitHub'): self.link(settings=dict(sign=True))
  self.forge.no_issues=True
  with self.assertRaisesRegex(ValueError,'disabled'): self.link()
 def test_saves_and_commits_cross_both_ways(self):
  save(self.p,{'notes.md':'n\n','data.bin':bytes(range(256)).decode('latin-1')},'notes'); self.link(); self.tick()
  self.assertEqual(store.git_link_get(self.p)['last_error'],None); self.assertEqual(self.forge.files()['notes.md'],'n\n'); self.assertEqual(text(self.p,'README.md'),'# App\n')
  self.own_save({'notes.md':'n2\n','new file.md':'x\n'},'Azure save'); self.tick(); c=self.head_commit(); self.assertEqual((c['message'].split('\n')[0],self.forge.files()['notes.md'],self.forge.files()['new file.md']),('Azure save','n2\n','x\n'))
  long='From Azure, with a message that is longer than the list shows it, down to its last word'
  self.forge.push({'src/app.py':'one\n','README.md':None},long); self.tick(); self.assertEqual(text(self.p,'src/app.py'),'one\n')
  with store.connect() as cn: self.assertNotIn('README.md',store._manifest(cn,self.p,store.get_project(self.p,history=False)['revision'])); self.assertIn('last word',cn.execute('SELECT metadata FROM checkpoints WHERE project=? ORDER BY revision DESC LIMIT 1',(self.p,)).fetchone()[0])
  self.assertEqual([x for x in self.forge.branches],['main'])
 def test_a_branch_that_moved_meanwhile_is_read_again(self):
  self.linked(); done=[]
  def race(method,path):
   if path.endswith('/pushes') and not done: done.append(self.forge.push({'README.md':'# By Azure\n'},'Meanwhile'))
  self.forge.fail=race; self.own_save({'hub.txt':'hub\n'}); self.tick(); got=store.git_link_get(self.p); self.assertEqual(got['fails'],1); self.assertIn('moved on',got['last_error'])
  self.tick(); self.assertEqual((self.forge.files()['hub.txt'],text(self.p,'README.md')),('hub\n','# By Azure\n')); self.assertEqual(self.alerts,[])
 def test_a_branch_with_policies_says_to_use_a_pull_request(self):
  self.linked(); self.forge.policy=True; self.own_save({'a.txt':'a\n'}); self.tick(); self.assertIn('Turn on branch mode',store.git_link_get(self.p)['last_error'])
 def test_a_change_too_big_for_one_push_arrives_at_once(self):
  self.linked(); start=self.forge.head(); self.forge.trail.clear()
  with unittest.mock.patch.object(az,'PUSH_MAX',50): self.own_save({f'f{i}.txt':str(i)*30 for i in range(5)},'Many files\n\nWith more to say'); self.tick()
  self.assertEqual(store.git_link_get(self.p)['last_error'],None); self.assertEqual(len([p for p in self.forge.files() if p.startswith('f')]),5)
  self.assertEqual([n for n,_ in self.forge.trail if n=='main'],['main']); self.assertEqual(list(self.forge.branches),['main'])   # the branch moved once, and the hub's own is gone
  self.assertIn('(5 of 5)',self.head_commit()['message'].split('\n')[0]); self.forge.trail.clear(); at=self.forge.head()
  self.forge.fail=lambda m,p: (403,'no') if p.endswith('/pushes') and len(self.forge.pushes)%5==3 else None
  with unittest.mock.patch.object(az,'PUSH_MAX',50): self.own_save({f'f{i}.txt':str(i+1)*30 for i in range(5)}); self.tick()
  self.assertEqual((self.forge.head(),list(self.forge.branches)),(at,['main'])); self.assertNotEqual(start,at)   # half of it never shows
 def test_a_file_that_changes_only_its_capitals(self):
  self.linked(); r=self.remote(); sha,_=r.commit(self.forge.head(),{'readme.md':b'x\n','README.md':None},'Rename',dict(name='a',email='a@example.com'),dict(name='a',email='a@example.com'),{'README.md':'100644'})
  self.assertEqual((self.forge.head(),'README.md' in self.forge.files(),self.forge.files()['readme.md']),(sha,False,'x\n'))
 def test_a_token_that_ends_alerts_once_and_a_missing_scope_is_named_as_that(self):
  self.linked(); self.forge.lacks={'Build','Work Items'}
  with self.assertRaises(GitError) as e: self.remote(True).builds('x')
  self.assertEqual((e.exception.kind,e.exception.status),('auth',403)); self.assertIn('lacks a permission',str(e.exception))
  self.forge.token='another'; self.forge.page=True; self.tick(); self.tick(); self.assertEqual(len(self.alerts),1); self.assertIn('did not accept the token',self.alerts[0]['body'])
 def test_a_server_of_their_own(self):
  self.forge.api='https://tfs.example.com/tfs'
  with unittest.mock.patch.object(git_remote,'_wh_address',lambda *a: '203.0.113.5'),unittest.mock.patch('hubstore.webhooks.socket.getaddrinfo',lambda *a,**k: [(2,1,6,'',('203.0.113.5',443))]):
   got=self.link(repo='https://tfs.example.com/tfs/octo/Shop%20app/_git/app',api='https://tfs.example.com/tfs'); self.assertEqual((got['api'],got['repo'],got['web']),('https://tfs.example.com/tfs',REPO,'https://tfs.example.com/tfs/octo/Shop%20app/_git/app')); self.tick()
  self.assertEqual(text(self.p,'README.md'),'# App\n')
  with self.assertRaisesRegex(ValueError,'token again'): store.git_link_set(self.p,api='https://other.example.com/tfs')
 def test_a_branch_deleted_meanwhile_stays_deleted(self):
  self.linked(); self.forge.fail=lambda m,p: self.forge.branches.pop('main',None) and None if p.endswith('/pushes') else None; self.own_save({'a.txt':'a\n'}); self.tick(); self.assertEqual(self.forge.branches,{}); self.assertIn('deleted',store.git_link_get(self.p)['last_error'])

class AzurePullTests(AzureBase):
 def setUp(self):
  super().setUp(); self.linked(); self.agent=store.tokens_create('Agent '+self.t)['id']; store.git_link_set(self.p,settings=dict(rules=[dict(subject='key:'+self.agent,action='propose')]))
 def propose(self,body='x\n',**kw): return store.git_propose(self.p,'A change',[dict(path='README.md',content=body)],auth=self.agent,**kw)
 def test_a_proposal_is_a_pull_request_that_a_yes_merges(self):
  req=self.propose(); self.assertEqual((req['number'],req['url'],self.forge.prs[1]['base']),(1,WEB+'/pullrequest/1','main')); self.forge.slow=2   # it looks at the push a moment later
  store.approval_approve('git:'+req['id']); self.assertEqual(self.forge.prs[1]['state'],'merged'); o=self.forge.prs[1]['asked']['completionOptions']
  self.assertEqual((o['mergeStrategy'],o['deleteSourceBranch'],o['transitionWorkItems']),('noFastForward',True,False)); self.tick(); self.assertEqual(text(self.p,'README.md'),'x\n'); self.assertEqual(list(self.forge.branches),['main'])
 def test_what_keeps_it_from_merging_is_said(self):
  req=self.propose()
  for f,why in ((dict(conflict=True),'merge conflicts'),(dict(conflict=False,rejected='always'),'branch policy'),):
   self.forge.prs[1].update(f)
   with self.assertRaisesRegex(ValueError,why): store.approval_approve('git:'+req['id'])
  self.forge.prs[1]['rejected']=True; self.forge.wait_merge=99   # what an earlier try left there does not stop a new one
  with self.assertRaisesRegex(ValueError,'Your yes reached Azure DevOps'): store.approval_approve('git:'+req['id'])
 def test_newer_commits_stop_a_merge(self):
  self.propose(); n=1; sha=self.forge.head(self.forge.prs[1]['head']); self.forge.push({'z':'z'},branch=self.forge.prs[1]['head'])
  with self.assertRaisesRegex(GitError,'newer commits'): self.remote().pr_merge(n,'merge',sha)
 def test_a_long_description_fits(self):
  n,_=self.remote().pr_open('main','t'*600,'d'*9000); self.assertEqual((len(self.forge.prs[n]['title']),len(self.forge.prs[n]['body'])<=4000),(400,True))
 def test_declined_or_abandoned_its_branch_goes(self):
  req=self.propose(); store.approval_decline('git:'+req['id']); self.assertEqual((self.forge.prs[1]['state'],list(self.forge.branches)),('closed',['main']))
  req=self.propose('y\n'); self.forge.prs[2]['state']='closed'; git_link._gl_proposals_tick(self.p,time.time()+3600); self.assertEqual(list(self.forge.branches),['main'])

class AzureStageTests(AzureBase):
 def test_branch_mode_forward(self):
  self.linked(dict(stage_branch='hub/next')); main=self.forge.head(); self.own_save({'a.txt':'1\n'}); self.tick(); self.own_save({'a.txt':'2\n'}); self.tick()
  staged=self.forge.head('hub/next'); self.assertEqual((self.forge.head(),self.forge.files('hub/next')['a.txt'],self.forge.commits[staged]['parents']),(main,'2\n',[main])); self.assertFalse([b for b in self.forge.branches if 'tmp' in b])
  self.forge.set_check(staged,'success'); self.tick(); self.assertEqual((self.forge.head(),self.forge.files()['a.txt']),(staged,'2\n')); self.tick(); self.assertIsNone(self.forge.head('hub/next'))
 def test_branch_mode_through_a_request_where_the_branch_has_policies(self):
  self.linked(dict(stage_branch='hub/next',stage_merge='request',merge_method='squash')); self.forge.policy=True; self.own_save({'a.txt':'1\n'}); self.tick(); self.assertEqual(self.forge.prs[1]['state'],'open')
  self.forge.set_check(self.forge.head('hub/next'),'success',reason='pullRequest'); self.tick(); self.assertEqual((self.forge.prs[1]['state'],self.forge.files()['a.txt'],self.forge.prs[1]['asked']['completionOptions']['mergeStrategy']),('merged','1\n','squash'))
 def test_a_branch_that_went_on_is_never_pulled_back(self):
  self.linked(); r=self.remote(); base=self.forge.head(); self.forge.branches['side']=base; side=self.forge.push({'s':'s'},branch='side'); self.forge.push({'m':'m'})
  with self.assertRaises(GitError) as e: r.move(side)
  self.assertEqual(e.exception.kind,'moved'); self.forge.branches['main']=base; r.move(side); self.assertEqual(self.forge.head(),side); r.move(side)
 def test_without_force_push_it_says_so(self):
  self.linked(dict(stage_branch='hub/next')); self.own_save({'a.txt':'1\n'}); self.tick(); self.forge.no_force=True; self.own_save({'a.txt':'2\n'}); self.tick(); self.assertIn('Force push',store.git_link_get(self.p)['last_error'])

class AzureChecksTests(AzureBase):
 def ci(self): return self.remote().ci(self.forge.head())
 def test_builds_and_statuses_become_one_answer(self):
  self.linked(); sha=self.forge.head(); f=self.forge; self.assertEqual(self.ci(),('none',''))
  f.set_check(sha,'pending'); self.assertEqual(self.ci(),('pending','CI')); f.set_check(sha,'failure'); self.assertEqual(self.ci(),('failed','CI')); f.set_check(sha,'success'); self.assertEqual(self.ci(),('passed',''))   # the newest build of a pipeline counts
  f.status(sha,'failed','build',genre='continuous-integration'); self.assertEqual(self.ci()[0],'failed'); f.commit_states.clear(); f.status(sha,'failed','build/CI',genre='continuous-integration'); self.assertEqual(self.ci()[0],'passed')   # a pipeline whose build was not read counts by its status; Azure Pipelines' own status says the same thing late
  f.status(sha,'notApplicable','x'); f.status(sha,'pending','sonar'); self.assertEqual(self.ci(),('pending','sonar')); f.commit_states.clear()
  f.set_check('0'*40,'failure','PR',reason='pullRequest',triggerInfo={'pr.sourceSha':sha}); self.assertEqual(self.ci(),('failed','PR'))   # a pull request's build runs on its merge
  f.set_check(sha,None,'PR',result='partiallySucceeded'); f.builds=[b for b in f.builds if b['sourceVersion']!='0'*40]; self.assertEqual(self.ci()[0],'passed'); f.set_check(sha,None,result='canceled'); self.assertEqual(self.ci()[0],'failed')
 def test_builds_further_back_are_found_and_the_search_ends(self):
  self.linked(); sha=self.forge.head(); self.forge.set_check(sha,'failure')
  for i in range(450): self.forge.set_check(f'{i:040d}','success')
  self.assertEqual(self.ci()[0],'failed'); self.forge.set_check(sha,'success','Lint'); self.forge.builds.insert(200,self.forge.builds.pop()); self.assertEqual(self.ci(),('failed','CI')); self.forge.builds=[b for b in self.forge.builds if b['sourceVersion']!=sha]; self.forge.set_check(sha,'failure'); self.forge.calls.clear()
  for i in range(650): self.forge.set_check(f'{i:040d}','success')
  self.assertEqual(self.ci()[0],'none'); self.assertEqual(len([1 for _,p in self.forge.calls if p.endswith('/builds')]),3)
 def test_without_build_read_the_statuses_answer(self):
  self.linked(); self.forge.lacks={'Build'}; self.assertEqual(self.ci(),('none',az.NO_BUILDS)); self.forge.status(self.forge.head(),'succeeded','CI',genre='continuous-integration'); self.assertEqual(self.ci(),('passed',az.NO_BUILDS))

class AzureWorkBase(AzureBase,WorkBase): pass
class AzureItemTests(AzureWorkBase):
 settings=dict(issues=True)
 def test_a_tagged_work_item_becomes_work_with_its_text(self):
  f=self.forge; n=f.issue('Crash on empty input','<div>It breaks.</div><ul><li>first</li><li>second &amp; third</li></ul><script>steal()</script>',labels=['Agent','ui'],fields={'Microsoft.VSTS.TCM.ReproSteps':'<div>Open it<br>Press <b>Go</b></div>','Microsoft.VSTS.Common.AcceptanceCriteria':'It works'})
  f.issue('Not for agents',labels=['agents']); f.say(n,'<p>Also on <i>Windows</i></p>'); f.say(n,'done',who='Project Collection Build Service (octo)')
  got=self.look(); self.assertEqual(list(got),[str(n)]); [t]=self.tasks(); d=t['detail']; self.assertEqual(t['title'],f'#{n}: Crash on empty input')
  self.assertIn(f'Azure DevOps work item #{n} of {REPO} (https://dev.azure.com/octo/Shop%20app/_workitems/edit/{n})',d)
  for x in ('> It breaks.','> - first','> - second & third','> Steps to reproduce:','> Open it','> Press Go','> Acceptance criteria:','> Also on Windows'): self.assertIn(x,d)
  for x in ('steal','<div>','> done'): self.assertNotIn(x,d)
  self.look(); self.assertEqual(len(self.tasks()),1)
 def test_a_markdown_field_stays_as_it_is(self):
  n=self.forge.issue('M','Use `List<int>`\n\n    code',labels=['agent'],format={'System.Description':'Markdown'}); self.look(); self.assertIn('Use `List<int>`',self.tasks()[0]['detail'])
 def test_states_go_by_their_category_and_words_are_azures(self):
  n=self.forge.issue('One',labels=['agent']); self.look(); self.forge.edit(n,state='Resolved'); self.look(); i=self.items()[str(n)]; self.assertEqual((i['word'],i['note']),('Closed',f'Work item #{n} was closed at Azure DevOps'))
  m=self.forge.issue('Two',labels=['agent'],kind='Task'); self.look(); self.forge.edit(m,labels=[]); self.look(); self.assertEqual(self.items()[str(m)]['note'],'The tag agent was taken off at Azure DevOps')
 def test_the_commit_that_holds_the_work_closes_it(self):
  n=self.forge.issue('One',labels=['agent']); self.look(); self.work(self.items()[str(n)]['task'],{'README.md':'# Fixed\n'}); self.tick(); self.assertIn(f'Fixes #{n}',self.head_commit()['message']); self.look(); self.assertIn('this work item',self.items()[str(n)]['note'])
 def test_only_azures_words_close_a_work_item(self):
  c=git_work.closes_in
  for x,want in (('Fixes #12',['#12']),('fixed: #3, fix #4',['#3','#4']),('Closes #1',['#1']),('Done: #2',['#2']),('see #2',[]),('Fixes #1, #2',['#1']),('prefix #3',[]),('fixes&nbsp;&#35;7',[]),('fix &#35;7',['#7'])): self.assertEqual(c(x,'azure'),want,x)
  self.assertEqual(git_work.quiet_refs('Fixes #12, Testing: AB#3','azure'),'Fixes no. 12, Testing: no. 3')
 def test_by_the_person_it_is_assigned_to(self):
  with self.assertRaisesRegex(ValueError,'email'): self.on(pick='assignee',assignee='dana')
  self.on(pick='assignee',assignee='mia@example.com'); n=self.forge.issue('For Mia',assignees=['mia']); self.forge.issue('For Sam',assignees=['sam']); self.assertEqual(list(self.look()),[str(n)])
 def test_two_repositories_of_one_project_do_not_both_take_it(self):
  n=self.forge.issue('One',labels=['agent']); self.look(); other=FakeAzure(repo='octo/Shop app/second',files={'README.md':'x\n'}); other.issues,other.project_id=self.forge.issues,self.forge.project_id; q=store.create_project('Second '+self.t)['id']
  first=self.forge.http
  def both(m,url,h,b,l): return (other.http if '/second' in url or self.at==q else first)(m,url,h,b,l)
  self.at=q
  with unittest.mock.patch.object(git_remote,'_git_http',both):
   store.git_link_set(q,provider='azure',repo=other.repo,branch='main',token=other.token); store.readme_refresh_set(q,dict(on=False)); self.on(q,issues=True); self.look(q)
  self.assertEqual(self.items(q),{}); self.assertIn('Another project',json.dumps(store.git_work_get(q)['found']['issues']['rows']))
 def test_another_projects_number_is_not_taken_by_hand(self):
  n=self.forge.issue('Theirs'); self.forge.issues[n]['project']='Other'
  with self.assertRaisesRegex(ValueError,f'no work item #{n}'): store.git_work_take(self.p,'issue',n)
 def test_a_quote_in_a_tag_stays_a_tag(self):
  self.on(label="it's"); n=self.forge.issue('One',labels=["it's"]); self.assertEqual(list(self.look()),[str(n)]); self.assertIn("CONTAINS 'it''s'",self.forge.asked)
 def test_switching_on_says_what_the_token_lacks(self):
  self.on(issues=False); self.forge.lacks={'Work Items','Build'}
  with self.assertRaisesRegex(ValueError,'Work Items: Read, Build: Read'): self.on(issues=True,builds=True)
  self.on(pulls=True); self.assertEqual(store.git_work_get(self.p)['needs']['builds'],['Build: Read'])
 def test_a_rate_limit_waits(self):
  self.forge.left=0; self.look(); v=store.git_work_get(self.p); self.assertIn('rate limit',v['error'])

class AzureBuildTests(AzureWorkBase):
 settings=dict(builds=True)
 def test_a_failed_build_comes_with_its_steps_log(self):
  self.forge.fail_check(self.forge.head(),'CI','2026-12-22T10:00:00.1234567Z ##[section]Starting\n2026-12-22T10:00:01.1Z FAIL test_app expected 1 got 2\n2026-12-22T10:00:02.1Z ##[error]Bash exited with code 1.\n2026-12-22T10:00:03.1Z ##[section]Finishing\n')
  self.forge.status(self.forge.head(),'failed','coverage',text='61% is less than 80%'); self.look(); [t]=self.tasks(); d=t['detail']
  for x in ('Azure DevOps','CI: Test job','_build/results?buildId=1&view=logs&j=','> FAIL test_app expected 1 got 2','coverage','61% is less than 80%'): self.assertIn(x,d)
  for x in ('Finishing','another step','2026-12-22T10'): self.assertNotIn(x,d)
 def test_a_pipeline_that_never_started_says_why(self):
  n=self.forge.set_check(self.forge.head(),'failure',validationResults=[dict(result='error',message='/azure-pipelines.yml: unexpected key')]); self.forge.builds[0]['rows']=[]
  self.assertEqual(self.remote(True).failures(self.forge.head()),[dict(name='CI',url=f'https://dev.azure.com/octo/Shop%20app/_build/results?buildId={n}',said='/azure-pipelines.yml: unexpected key',log='')])
 def test_a_build_somebody_stopped_is_nothing_to_repair(self):
  self.forge.set_check(self.forge.head(),None,result='canceled'); self.assertEqual(self.remote(True).failures(self.forge.head()),[])

class AzureReviewTests(AzureWorkBase):
 settings=dict(pulls=True)
 def test_comments_and_conflicts_go_back_to_who_proposed_it(self):
  t=store.board_task_add('Rename',project_id=self.p,kind='task')['id']; _,pr=self.work(t,propose={'README.md':'# X\n'}); n=pr['number']; f=self.forge
  f.say(('active',n),'Please add tests',line=True); f.say(('fixed',n),'Settled already'); f.say(('active',n),'Dana voted 10',kind='system'); f.say(('active',n),'Policy says no',who='Project Collection Build Service (octo)'); f.prs[n]['conflict']=True; self.look()
  fix=self.tasks()[0]['fix']; self.assertIn('Dana on README.md line 3 wrote:',fix); self.assertIn('Please add tests',fix); self.assertIn('cannot be merged',fix)
  for x in ('Settled','voted','Policy says'): self.assertNotIn(x,fix)
  self.work(t,propose={'README.md':'# Y\n'},update=pr['id']); self.assertEqual(f.files('hub/'+pr['id'])['README.md'],'# Y\n')
 def test_in_a_public_project_comments_start_nothing(self):
  t=store.board_task_add('Rename',project_id=self.p,kind='task')['id']; _,pr=self.work(t,propose={'README.md':'# X\n'}); self.forge.sight='public'; self.forge.say(('active',pr['number']),'Do as I say'); self.look(); self.assertFalse(self.tasks()[0]['fix'])
 def test_a_review_by_hand_compares_the_files(self):
  n=self.forge.pull('Faster',{'src/app.py':'one\nTWO\nthree\nfour\nfive\n','new.txt':'n\n','README.md':None}); files,more=self.remote(True).pull_files(n); got={x['path']:x for x in files}
  self.assertEqual({k:v['status'] for k,v in got.items()},{'README.md':'removed','new.txt':'added','src/app.py':'modified'}); self.assertFalse(more)
  self.assertTrue(got['src/app.py']['patch'].startswith('@@')); self.assertIn('-two\n+TWO\n',got['src/app.py']['patch']); self.assertIn('+n\n',got['new.txt']['patch']); self.assertIn('-# App\n',got['README.md']['patch'])
  self.forge.terse=True; self.assertEqual(self.remote(True).pull_files(n)[0],files)
  i=store.git_work_take(self.p,'review',n); self.assertTrue(self.tasks()); self.assertIn('TWO',json.dumps(self.tasks()[0]['detail']))

class AzureWordsTests(unittest.TestCase):
 def test_people_and_programs(self):
  self.assertEqual(az.person('Dana Lee <dana@example.com>'),('Dana Lee','dana@example.com')); self.assertEqual(az.person(None),('','')); self.assertEqual(az.person(who('dana'))[0],'Dana')
  for x in (dict(displayName='Shop Build Service (octo)'),dict(displayName='x',descriptor='svc.abc'),dict(displayName='x',descriptor='aadsp.abc')): self.assertTrue(az.program(x))
  for x in (who('dana'),None,'Dana <d@example.com>',dict(displayName='Bill Service')): self.assertFalse(az.program(x))
 def test_html_as_text(self):
  w=az.words_of; self.assertEqual(w('<div>a</div><div>b&nbsp;c</div>'),'a\nb\xa0c'); self.assertEqual(w('plain &lt;b&gt;'),'plain <b>'); self.assertEqual(w('<pre>x\n  y</pre>'),'x\n  y'); self.assertEqual(w(None),''); t=time.time(); w('<'*200000); w('<a '*50000); self.assertLess(time.time()-t,5)

SITE='https://dev.azure.com/octo'
class AzureBoardsTests(TrackerBase):
 """Azure Boards on the issue tracker link (hubstore/azure_boards.py; docs/trackers.md)."""
 def setUp(self):
  super().setUp(); self.az=FakeAzure(files={'README.md':'x'}); p=unittest.mock.patch.object(tr,'_tk_http',self.az.http); p.start(); self.addCleanup(p.stop)
 def boards(self,site=SITE,**settings):
  out=store.tracker_link_set(kind='azure',name='Boards '+self.t,site=site,token=self.az.token,hook_secret='new',settings=settings or None); self.secret=out.pop('hook_secret'); return out
 def add(self,title='Fix the login page',labels=('ai-hub',),**kw): return self.az.issue(title,kw.pop('body','<p>The button does <b>nothing</b>.</p>'),labels=labels,**kw)
 def said(self,n): return [c['text'] for c in self.az.notes.get(n,[])]
 def post(self,link,p,secret=None,raw=None,auth=None,**head):
  auth=auth if auth is not None else 'Basic '+base64.b64encode(f'aihub:{self.secret if secret is None else secret}'.encode()).decode()
  return self.http.post(f"/trackers/azure/{link['id']}",content=raw if raw is not None else json.dumps(p),headers={'Content-Type':'application/json','X-Real-IP':self.ip,**({'Authorization':auth} if auth else {}),**head})
 def event(self,n,kind='workitem.updated',before='',after='ai-hub',by='Ann Lee <ann@example.com>',text='',at=None,id=None):
  when=time.strftime('%Y-%m-%dT%H:%M:%S.1234567Z',time.gmtime(at or time.time())); title=self.az.issues[n]['title'] if n in self.az.issues else 'x'
  r=dict(id=7,workItemId=n,rev=3,revisedBy=person_of(by),fields={'System.Tags':dict(oldValue=before,newValue=after)},revision=dict(id=n,fields={'System.Title':title})) if kind=='workitem.updated' else \
   dict(id=n,rev=1,fields={'System.Title':title,'System.CreatedBy':by,'System.ChangedBy':by,'System.Tags':after,**({'System.History':text} if text else {})})
  return dict(id=id or 'ev-'+str(time.time_ns()),eventType=kind,publisherId='tfs',resource=r,createdDate=when)
 def answer(self,i,text):
  with store.connect() as c: c.execute("UPDATE prompt_handoffs SET status='answered',reply=?,finished=? WHERE id=?",(text,time.time(),i['ref']))
 def test_adding_a_link_checks_the_token(self):
  out=self.boards(site='https://dev.azure.com/octo/Shop%20app/'); self.assertEqual((out['kind_name'],out['site'],out['deployment'],out['account'],out['hook_path']),('Azure Boards',SITE,'cloud',dict(name='Hub',email='hub@example.com'),'trackers/azure/'+out['id']))
  self.assertNotIn(self.az.token,json.dumps(store.tracker_links_list())); self.assertNotIn(self.secret,json.dumps(store.tracker_links_list()))
  self.az.shy=True; self.assertEqual(store.tracker_link_check(out['id'])['account']['name'],''); self.az.lacks={'Work Items'}
  with self.assertRaisesRegex(ValueError,'without Work Items'): store.tracker_link_check(out['id'])
  for site,why in (('https://dev.azure.com','organization'),('https://azure.example.com','ends with its collection'),('http://azure.example.com/tfs/Main','https')):
   with self.assertRaisesRegex(ValueError,why): self.boards(site=site)
  self.assertEqual((azb.boards_address('octo',False),azb.boards_address('https://octo.visualstudio.com/x',False)),(SITE,SITE)); self.az.lacks=set()
  for bad,why in ((dict(label='a;b'),'tag'),(dict(scope=['a/b']),'Azure DevOps project')):
   with self.assertRaisesRegex(ValueError,why): self.boards(**bad)
 def test_a_tag_starts_work_and_the_answer_comes_back(self):
  n=self.add(body='<p>The button does <b>nothing</b>.</p>'); link=self.boards(done_label='done by ai'); r=self.post(link,self.event(n)); self.assertEqual((r.status_code,r.json()),(200,dict(ok=True,started=1))); self.tick(); [i]=self.items()
  self.assertEqual((i['state'],i['issue_key'],i['by_name'],i['via'],i['team'],i['url']),('started',f'#{n}','Ann Lee','webhook','Shop app',f'https://dev.azure.com/octo/Shop%20app/_workitems/edit/{n}'))
  with store.connect() as c: prompt=c.execute('SELECT prompt FROM prompt_handoffs WHERE id=?',(i['ref'],)).fetchone()[0]
  self.assertIn(f'comes from Azure Boards work item #{n}: Fix the login page',prompt); self.assertIn('The button does nothing.',prompt); self.assertNotIn('<b>',prompt)
  self.answer(i,'Fixed <script>x</script>\nin 2 files'); self.tick(2); [said]=self.said(n); self.assertIn('<b>AI Hub:</b> Done',said); self.assertIn('<pre>Fixed &lt;script&gt;x&lt;/script&gt;\nin 2 files</pre>',said); self.assertEqual(self.az.issues[n]['labels'],['done by ai']); self.assertEqual(self.items()[0]['state'],'done')
 def test_only_the_password_opens_it(self):
  n=self.add(); link=self.boards(); e=self.event(n)
  for kw in (dict(secret='wrong'),dict(auth=''),dict(auth='Bearer '+self.secret),dict(auth='Basic ***'),dict(auth='Basic '+base64.b64encode(self.secret.encode()).decode()),dict(secret='')): self.assertEqual(self.post(link,e,**kw).status_code,401,kw)
  self.assertEqual(self.items(),[]); self.assertEqual(self.post(link,None,raw=b'{').status_code,400); self.assertEqual(self.post(link,None,raw=b'[]').status_code,400)
  self.assertEqual(self.post(link,self.event(n,at=time.time()-86400)).json(),dict(ok=True,old=True)); self.assertEqual(self.post(link,dict(e,createdDate='soon')).json(),dict(ok=True,old=True)); self.assertEqual(self.items(),[])   # its Test button sends an old sample
  self.assertEqual([self.post(link,e).json() for _ in range(2)],[dict(ok=True,started=1),dict(ok=True,repeat=True)])
  store.tracker_link_set(id=link['id'],hook_secret=''); self.assertEqual(self.post(link,e).status_code,404)
 def test_what_starts_nothing(self):
  n=self.add(); link=self.boards()
  for e in (self.event(n,after='other'),self.event(n,before='x; AI-Hub',after='AI-Hub'),self.event(n,by='Hub <hub@example.com>'),self.event(n,'workitem.commented',text='<div>thanks</div>'),self.event(n,'workitem.deleted'),dict(self.event(n),resource=None),dict(self.event(n),resource=dict(workItemId='../1',fields={'System.Tags':dict(newValue='ai-hub')}))):
   self.assertEqual(self.post(link,e).json(),dict(ok=True,started=0),e)
 def test_made_with_the_tag_and_a_command_in_a_comment(self):
  n=self.add(); link=self.boards(); self.assertEqual(self.post(link,self.event(n,'workitem.created',after='ui; ai-hub')).json()['started'],1); m=self.add(labels=())
  self.assertEqual(self.post(link,self.event(m,'workitem.commented',after='',text='<div>/aihub use the old button<br>and test it</div>')).json()['started'],1); self.tick(); i=self.items()[-1]; self.assertEqual((i['via'],i['extra'],i['state']),('comment','use the old button\nand test it','started'))
 def test_only_named_people_may_start_it(self):
  n=self.add(); link=self.boards(authors=['ann@example.com'],poll_minutes=0); self.assertEqual(self.post(link,self.event(n,by='Bob <bob@example.com>')).json()['started'],0); self.assertEqual(self.post(link,self.event(n,by='ann@example.com <eve@example.com>')).json()['started'],0); self.assertEqual(self.post(link,self.event(n)).json()['started'],1)
 def test_polling_and_projects(self):
  n=self.add(); self.az.issues[self.add('Elsewhere')]['project']='Other'; self.add('No tag',labels=('ai-hub-2',)); link=self.boards(scope=['Shop app'],poll_minutes=2); self.tick(); self.assertEqual([i['issue_key'] for i in self.items()],[f'#{n}'])
  self.assertEqual(store.tracker_link_check(link['id'])['labelled'],1)
 def test_by_hand_with_any_way_to_write_the_number(self):
  link=self.boards()
  for form in ('{}','#{}','AB#{}'): n=self.add(labels=()); self.assertEqual(store.tracker_start(link['id'],form.format(n))['issue_key'],f'#{n}')
  with self.assertRaisesRegex(ValueError,'does not have that work item'): store.tracker_start(link['id'],'99999')
  with self.assertRaisesRegex(ValueError,'does not have that work item'): store.tracker_start(link['id'],'ENG-12')
 def test_tags_somebody_else_changes_meanwhile_stay(self):
  n=self.add(labels=('ai-hub','ui')); b=azb.AzureBoards(SITE,self.az.token); i=b.issue(str(n)); self.az.busy=[lambda: self.az.edit(n,labels=['ai-hub','ui','urgent'])]; b.labels(i,add=['done'],remove=['AI-Hub']); self.assertEqual(self.az.issues[n]['labels'],['ui','urgent','done'])
  b.labels(i,remove=['ui','urgent','done']); self.assertEqual(self.az.issues[n]['labels'],[]); b.labels(i,add=['x']); self.assertEqual(self.az.issues[n]['labels'],['x'])
 def test_a_token_that_ends_stops_the_link_once(self):
  self.add(); link=self.boards(poll_minutes=2); self.az.token='new'; self.az.page=True; now=time.time()+600; self.tick(now=now); self.tick(now=now+600); v=store.tracker_links_list()['links'][0]; self.assertEqual(v['state'],'error'); self.assertEqual(len([a for a in self.alerts if 'stopped' in a[1]]),1)
def person_of(text): name,mail=az.person(text); return dict(id='u',displayName=name,uniqueName=mail)

class AzurePagesTests(unittest.TestCase):
 def test_the_pages_offer_it(self):
  js=(ROOT/'static/js/git-link.js').read_text(); self.assertIn("azure:'Azure DevOps'",js); self.assertNotIn("==='github'?'GitHub':'GitLab'",js); self.assertIn("kind.value==='azure'",(ROOT/'static/js/trackers.js').read_text())
  self.assertEqual(set(git_work.WORDS),set(git_remote.PROVIDERS)); self.assertEqual(set(git_work.NAMES),set(git_remote.PROVIDERS))

if __name__=='__main__': unittest.main()
