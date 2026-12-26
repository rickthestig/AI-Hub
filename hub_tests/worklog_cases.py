"""Work Log P0, "verify what happened" (hub 1.154.0; docs/orchestration-roadmap.md, Work Log and verified outcomes; docs/verified-outcomes.md):
README refreshes cover each range of revisions once and never go out reversed; a removed file is removed, not left empty; quiet work is told
apart from a lost worker; a deploy waits for the last part of a save made in parts; a worker's claims are checked against what was saved."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import readme_refresh as rr
from hub_tests.readme_refresh_cases import tasks, finish, clean, runs, pyver
from hub_tests.board_cases import _Base, _t
from hubstore import board_pickup, board_verify as bv, release_parts
from hub_tests.live_checks_cases import held, deploy_once
__all__=['ReadmeOrderTests','ReadmeRequirementTests','DeletionTests','QuietWorkTests','VerifiedOutcomeTests','ReleasePartsTests','RecoveryStatusTests']

def rev(p): return store.get_project(p,history=False)['revision']

class ReadmeOrderTests(unittest.TestCase):
 """The 1.140.0 run covered r738 and closed after r784; its successor asked for changes after r784 through r777."""
 def setUp(self):
  self.p=store.create_project('Readme order '+tag())['id']
  save(self.p,{'server.py':pyver('1.4.0'),'README.md':'# App\n'},'start')
  store.readme_refresh_set(self.p,dict(on=True)); self.addCleanup(clean)
 def test_a_run_queued_behind_another_covers_what_came_after_it_exactly_once(self):
  start=rev(self.p)
  save(self.p,{'server.py':pyver('1.5.0')}); a_to=rev(self.p); rr.readme_refresh_tick()
  a=tasks(self.p)[0]
  for i in range(3): save(self.p,{f'f{i}.py':'x\n'})
  save(self.p,{'server.py':pyver('1.6.0')}); b_to=rev(self.p); rr.readme_refresh_tick()
  self.assertEqual([x['state'] for x in runs(self.p)],['waiting','refreshing'])
  for i in range(3): save(self.p,{f'g{i}.py':'x\n'})   # the first refresh finishes long after the second rise, as in r784
  save(self.p,{'README.md':'# App 1.5.0\n'},'README for 1.5.0')
  finish(a['id'],'README: refreshed'); rr.readme_refresh_tick()
  g=store.readme_refresh_get(self.p)
  self.assertEqual(g['refreshed_revision'],a_to)   # the range the run was given, not where the project stood when it ended
  done=[x for x in g['runs'] if x['state']=='done'][0]; nxt=[x for x in g['runs'] if x['state']=='refreshing'][0]
  self.assertEqual((done['from_revision'],done['to_revision']),(start,a_to)); self.assertGreater(done['saved_revision'],b_to)
  self.assertEqual((nxt['from_revision'],nxt['to_revision']),(a_to,b_to))
  b=tasks(self.p)[-1]; self.assertIn(f'since_revision={a_to}',b['detail']); self.assertIn(f'up to {b_to}',b['detail'])
  finish(b['id'],'README: refreshed'); rr.readme_refresh_tick()
  self.assertEqual(store.readme_refresh_get(self.p)['refreshed_revision'],b_to)
 def test_a_reversed_range_is_never_sent(self):
  save(self.p,{'server.py':pyver('1.5.0')}); rr.readme_refresh_tick(); a=tasks(self.p)[0]
  save(self.p,{'server.py':pyver('1.6.0')}); rr.readme_refresh_tick()
  with store.connect() as c:   # an older hub's bookkeeping: the mark moved past the waiting run's end
   c.execute('UPDATE readme_refresh SET refreshed_rev=? WHERE project=?',(rev(self.p)+5,self.p))
   c.execute("UPDATE readme_runs SET state='pending',from_rev=?,to_rev=? WHERE project=? AND state='waiting'",(rev(self.p)+5,rev(self.p),self.p))
  store.board_task_set(a['id'],status='cancelled'); rr.readme_refresh_tick()
  states=[(x['state'],x['why'] or '') for x in runs(self.p)]
  self.assertTrue(any(s=='skipped' and 'already covered' in w for s,w in states),states)
  self.assertEqual(len(tasks(self.p)),1)

EMPTY_SHA=hashlib.sha256(b'').hexdigest()
def man(p): return store.get_project(p,history=False)['manifest']

class ReadmeRequirementTests(unittest.TestCase):
 """Before a README review: the files it may change, the commit subject's length and the release notes are checked."""
 def setUp(self):
  self.p=store.create_project('Readme req '+tag())['id']
  save(self.p,{'server.py':pyver('1.4.0'),'README.md':'# App\n'},'start')
  store.readme_refresh_set(self.p,dict(on=True)); self.addCleanup(clean)
  save(self.p,{'server.py':pyver('1.5.0')}); rr.readme_refresh_tick(); self.task=tasks(self.p)[0]
 def test_stray_files_a_long_subject_and_missing_notes_are_mismatches(self):
  long='Release 1.5.0: '+'x'*80
  t=dict(self.task,result=f'Refreshed.\nBEGIN COMMIT MESSAGE\n{long}\nEND COMMIT MESSAGE\nREADME: refreshed')
  ev=dict(touched=['README.md','server.py'],after={'README.md':'h'},full_after={'README.md':'h','server.py':'h2'})
  with store.connect() as c: got=rr._rr_requirements(c,t,ev)
  kinds={f['kind']:f for f in got}
  self.assertIn('server.py',kinds['paths']['evidence']); self.assertIn('characters',kinds['commit']['evidence'])
  self.assertIn('docs/releases/1.5.0.md',kinds['notes']['evidence'])
  ok=dict(touched=['README.md','docs/releases/1.5.0.md'],after={},full_after={'README.md':'h','docs/releases/1.5.0.md':'h3'})
  with store.connect() as c: self.assertEqual(rr._rr_requirements(c,dict(self.task,result='README: refreshed'),ok),[])

class DeletionTests(unittest.TestCase):
 """At r784 the supposedly deleted pending README note was empty and still present at r791: only a real deletion counts as removed."""
 def setUp(self):
  self.p=store.create_project('Deletions '+tag())['id']
  save(self.p,{'full.md':'one\ntwo\n','empty.md':'','keep.md':'a\nb\n'},'start')
 def test_a_diff_to_dev_null_removes_the_file_and_a_truncation_keeps_it(self):
  r=rev(self.p)
  store.patch_files(self.p,r,'drop full.md',[dict(path='full.md',diff='--- a/full.md\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-one\n-two\n')])
  self.assertNotIn('full.md',man(self.p))
  store.patch_files(self.p,rev(self.p),'truncate keep.md',[dict(path='keep.md',diff='--- a/keep.md\n+++ b/keep.md\n@@ -1,2 +0,0 @@\n-a\n-b\n')])
  self.assertEqual(man(self.p)['keep.md'],EMPTY_SHA)   # truncated: still there, empty
  store.patch_files(self.p,rev(self.p),'drop empty.md',[dict(path='empty.md',delete=True)])
  self.assertNotIn('empty.md',man(self.p))
  d=store.diff_revisions(self.p,r)
  self.assertEqual(sorted(d['removed']),['empty.md','full.md']); self.assertEqual(d['changed'],['keep.md'])
 def test_a_diff_to_dev_null_that_leaves_lines_is_refused(self):
  with self.assertRaisesRegex(ValueError,'removes the file'):
   store.patch_files(self.p,rev(self.p),'bad',[dict(path='full.md',diff='--- a/full.md\n+++ /dev/null\n@@ -1,2 +1,1 @@\n one\n-two\n')])
 def test_the_worker_patch_carries_the_removal_of_an_empty_file(self):
  from client.aihubclient import hub_patch, worker_wrap
  piece=worker_wrap._diff('',None,'empty.md')
  self.assertEqual(hub_patch.split(piece),[dict(path='empty.md',delete=True)])
  self.assertEqual(hub_patch.split(worker_wrap._diff(None,'','new.md')),[dict(path='new.md',content='')])
  self.assertEqual(worker_wrap._diff('x\n','x\n','same.md'),'')
  edits=hub_patch.split(worker_wrap._diff('one\ntwo\n',None,'full.md'))
  store.patch_files(self.p,rev(self.p),'worker removal',edits+[dict(path='empty.md',delete=True)])
  self.assertFalse({'full.md','empty.md'}&set(man(self.p)))

class QuietWorkTests(_Base):
 """A running task went about 52 minutes without output while heartbeats continued."""
 def setUp(self):
  super().setUp()
  def gone():
   with store.connect() as c:
    for t in ('board_live','board_pickup_alerts','board_progress'): c.execute(f'DELETE FROM {t}')
  gone(); self.addCleanup(gone)
 def events(self,tid): return ' | '.join(e['text'] for e in _t(tid)['events'])
 def claim(self,title):
  if not getattr(self,'e1',None): self.roster(review='off')
  store.board_settings_set(unclaimed_alert_minutes=0,stalled_alert_minutes=10,quiet_alert_minutes=30)
  tid=store.board_task_add(title+' '+self.t,'',kind='task')['id']; store.board_tick(); hid=_t(tid)['handoff']
  for k in (self.w1,self.w2,self.s):
   if any(w['id']==hid for w in store.prompt_handoffs_poll(k)['waiting']): store.prompt_handoff_claim(k,hid); return tid,k,hid
  self.fail('no offer')
 def beat(self,key,hid,at,text=''):
  with unittest.mock.patch('time.time',return_value=at): store.prompt_handoff_live(key,hid,text)
 def test_quiet_on_a_healthy_lease_warns_once_and_never_hands_it_out_again(self):
  tid,key,hid=self.claim('Quiet work')
  t0=time.time(); self.beat(key,hid,t0,'reading the code\n')
  for m in range(5,55,5): self.beat(key,hid,t0+m*60)   # heartbeats go on, nothing printed
  p=_t(tid)['pickup']; self.assertEqual(p['lease'],'healthy'); self.assertIsNotNone(p['quiet_for'])
  store.board_tick(now=t0+50*60); store.board_tick(now=t0+52*60)
  self.assertEqual(self.events(tid).count('has printed nothing for'),1)
  self.assertNotIn('has not checked in',self.events(tid))
  self.assertEqual(_t(tid)['handoff'],hid)   # still the same claim
 def test_a_build_or_an_announced_quiet_step_waits_longer(self):
  tid,key,hid=self.claim('Build work')
  t0=time.time(); self.beat(key,hid,t0,'npm ci\n')
  for m in range(5,70,5): self.beat(key,hid,t0+m*60)
  store.board_tick(now=t0+45*60); self.assertNotIn('printed nothing',self.events(tid))   # a build: twice the 30 minutes
  store.board_tick(now=t0+61*60); self.assertIn('printed nothing for',self.events(tid))
  tid2,key2,hid2=self.claim('Announced')
  t1=time.time(); self.beat(key2,hid2,t1,'AIHUB-QUIET 90\n')
  for m in range(5,85,5): self.beat(key2,hid2,t1+m*60)
  store.board_tick(now=t1+80*60); self.assertNotIn('printed nothing',self.events(tid2))
 def test_a_lost_lease_is_not_called_quiet(self):
  self.assertEqual(board_pickup._alert(dict(phase='running',heartbeat=None,lease='lost',quiet_for=9999,quiet_allowed=60,since=0),
   dict(stalled_alert_minutes=10),time.time()),'')
  self.assertEqual(board_pickup._alert(dict(phase='running',heartbeat=None,lease='healthy',quiet_for=9999,quiet_allowed=60,since=0),
   dict(stalled_alert_minutes=10),time.time()),'quiet')
 def test_the_setting_is_checked(self):
  for bad in (-1,1441,True):
   with self.assertRaises(ValueError): store.board_settings_set(quiet_alert_minutes=bad)
  self.assertEqual(store.board_settings()['quiet_alert_minutes'],30)

class VerifiedOutcomeTests(_Base):
 """A worker's claims are checked against what its run saved: a mismatch goes to review with the exact discrepancy, missing evidence stays
 unverified, a later edit makes the check stale, and a by-hand close records who closed it and what was unresolved."""
 def setUp(self):
  super().setUp()
  self.p=store.create_project('Verified '+self.t)['id']
  save(self.p,{'src/app.py':'x=1\n','docs/old-note.md':'old\n','README.md':'# App\n'},'start')
 def work(self,title,answer,edits,review='off'):
  self.roster(review=review)
  tid=store.board_task_add(title+' '+self.t,'',project_id=self.p,kind='task')['id']; store.board_tick(); hid=_t(tid)['handoff']
  key=next(k for k in (self.w1,self.w2,self.s) if any(w['id']==hid for w in store.prompt_handoffs_poll(k)['waiting']))
  store.prompt_handoff_claim(key,hid)
  if edits: store.patch_files(self.p,rev(self.p),'worker edits',edits,event_id='task-'+hid)
  store.prompt_handoff_reply(key,hid,answer); store.board_tick()
  return tid
 def test_claims_are_read_from_an_answer(self):
  got=bv.bv_claims('Removed docs/old-note.md; updated `src/app.py`. Did not touch README.md.\nAll 12 tests pass. Saved as revision 41 and deployed it.')
  self.assertEqual([(g['kind'],g.get('path'),g.get('op')) for g in got],[('file','docs/old-note.md','removed'),('file','src/app.py','changed'),
   ('tests',None,None),('revision',None,None),('deploy',None,None)])
  self.assertEqual(got[2]['count'],12); self.assertEqual(got[3]['n'],41)
 def test_an_emptied_file_claimed_as_removed_goes_to_review_with_the_discrepancy(self):
  tid=self.work('Tidy notes','Removed docs/old-note.md and updated src/app.py.',
   [dict(path='src/app.py',old='x=1',new='x=2'),dict(path='docs/old-note.md',content='')])
  t=_t(tid); self.assertEqual(t['status'],'review')   # review is off, but a mismatch is reviewed
  self.assertEqual(t['verified']['verdict'],'mismatch')
  bad=[f for f in t['verified']['findings'] if f['state']=='mismatch']
  self.assertEqual(len(bad),1); self.assertIn('docs/old-note.md is still there in revision',bad[0]['evidence']); self.assertIn('as an empty file',bad[0]['evidence'])
  ok=[f for f in t['verified']['findings'] if f['state']=='verified']; self.assertEqual(ok[0]['path'],'src/app.py')
  ev=' | '.join(e['text'] for e in t['events']); self.assertIn('1 do not match',ev); self.assertIn('Claimed removed docs/old-note.md',ev)
  with store.connect() as c: prompt=store._review_prompt(c,c.execute('SELECT * FROM board_tasks WHERE id=?',(tid,)).fetchone())
  self.assertIn('these claims do not match',prompt); self.assertIn('as an empty file',prompt)
  save(self.p,{'src/app.py':'x=3\n'},'someone else')   # a later edit to a checked file
  self.assertEqual(_t(tid)['verified']['verdict'],'stale'); self.assertIn('src/app.py changed in revision',_t(tid)['verified']['stale_why'])
  store.board_task_set(tid,status='done')
  t=_t(tid); self.assertEqual(t['verified']['closed_by'],'you')
  self.assertIn('Marked done by you; unresolved: removed docs/old-note.md',' | '.join(e['text'] for e in t['events']))
 def test_a_real_removal_is_verified_and_done_without_review(self):
  tid=self.work('Tidy notes again','Removed docs/old-note.md and changed src/app.py.',
   [dict(path='src/app.py',old='x=1',new='x=2'),dict(path='docs/old-note.md',delete=True)])
  t=_t(tid); self.assertEqual(t['status'],'done'); self.assertEqual(t['verified']['verdict'],'verified')
  self.assertEqual(t['verified']['counts']['verified'],2)
 def test_missing_evidence_stays_unverified(self):
  tid=self.work('Claims only','Updated src/app.py and all tests pass.',[])
  t=_t(tid); self.assertEqual(t['verified']['verdict'],'unverified'); self.assertEqual(t['status'],'done')
  self.assertTrue(all(f['state']=='unverified' for f in t['verified']['findings']))
 def test_a_claimed_revision_that_does_not_exist_is_a_mismatch(self):
  tid=self.work('Saved somewhere','Changed src/app.py, saved as revision 99999.',[dict(path='src/app.py',old='x=1',new='x=5')])
  t=_t(tid); self.assertEqual(t['verified']['verdict'],'mismatch')
  self.assertTrue(any('no revision 99999' in f['evidence'] for f in t['verified']['findings']))
 def test_the_same_fix_twice_stops_instead_of_another_round(self):
  self.roster(review='worker')
  tid=store.board_task_add('Loop '+self.t,'',project_id=self.p,kind='task')['id']
  for i in range(2):
   store.board_tick(); hid=_t(tid)['handoff']
   key=next(k for k in (self.w1,self.w2,self.s) if any(w['id']==hid for w in store.prompt_handoffs_poll(k)['waiting']))
   store.prompt_handoff_claim(key,hid); store.prompt_handoff_reply(key,hid,'Did it.'); store.board_tick()
   hid=_t(tid)['handoff']; rk=next(k for k in (self.w1,self.w2,self.s) if any(w['id']==hid for w in store.prompt_handoffs_poll(k)['waiting']))
   store.prompt_handoff_claim(rk,hid); store.prompt_handoff_reply(rk,hid,'FIX: the commit subject is longer than 72 characters.'); store.board_tick()
  t=_t(tid); self.assertEqual(t['status'],'needs_you'); self.assertIn('same fix again',t['note'])

class ReleasePartsTests(unittest.TestCase):
 """Files omitted at r640, r646 and during the provenance release needed later saves: a deploy waits for the final part."""
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Parts '+self.t)['id']
  self.d=store.tokens_create('home-'+self.t)['id']; store.home_set(self.p,self.d)
  save(self.p,{'app.py':'v1\n'},'start'); deploy_once(self.d)
  self.sent=[]
  m=unittest.mock.patch.object(release_parts,'notify_event',side_effect=lambda *a,**k:self.sent.append(a)); m.start(); self.addCleanup(m.stop)
 def test_a_deploy_waits_for_the_final_part_and_its_expected_files(self):
  save(self.p,{'app.py':'v2\n'},'Feature X (part 1 of 3)'); first=rev(self.p)
  self.assertEqual(held(self.p,self.d)['status'],'held')
  s=store.deploy_status(self.p); self.assertEqual(s['state'],'approval'); self.assertIn('save in parts',s['message'])
  self.assertEqual(s['homes'][0]['parts']['saved'],[1])
  save(self.p,{'lib.py':'x\n'},'Feature X, part 2 of 3')
  self.assertEqual(held(self.p,self.d)['status'],'held')
  self.assertEqual(store.get_project(self.p,revision=first,history=False)['manifest'].keys(),{'app.py'})   # an intermediate checkpoint stays readable
  save(self.p,{'docs.md':'d\n'},'Feature X part 3 of 3',next_steps='Expected files: app.py, lib.py, docs.md')
  self.assertEqual(held(self.p,self.d)['status'],'pending')
  got=store.release_parts_list(self.p)[0]; self.assertEqual((got['state'],sorted(got['revisions'])),('complete',['1','2','3']))
  deploy_once(self.d); self.assertEqual(store.deploy_status(self.p)['state'],'live')
 def test_a_missing_expected_file_keeps_it_waiting_and_tells_the_owner_once(self):
  save(self.p,{'app.py':'v2\n'},'part 1 of 2')
  save(self.p,{'b.py':'x\n'},'part 2 of 2',next_steps='Expected files: b.py, c.py')
  self.assertEqual(held(self.p,self.d)['status'],'held')
  got=store.release_parts_list(self.p)[0]; self.assertEqual(got['state'],'incomplete'); self.assertIn('c.py',got['why'])
  self.assertEqual(len(self.sent),1)
 def test_saves_without_parts_go_as_before_and_an_old_series_expires(self):
  save(self.p,{'app.py':'v3\n'},'ordinary save'); self.assertEqual(held(self.p,self.d)['status'],'pending')
  deploy_once(self.d)
  save(self.p,{'app.py':'v4\n'},'part 1 of 2'); self.assertEqual(held(self.p,self.d)['status'],'held')
  with store.connect() as c: c.execute('UPDATE release_parts SET updated=updated-? WHERE project=?',(13*3600,self.p))
  save(self.p,{'app.py':'v5\n'},'later fix')
  self.assertEqual(store.release_parts_list(self.p)[0]['state'],'expired'); self.assertEqual(len(self.sent),1)
  self.assertEqual(held(self.p,self.d)['status'],'held')   # what waited stays for the owner in Approvals
 def inbox(self):
  got=store.approvals_inbox(); return [[i for i in got[k] if i['project']==self.p] for k in ('waiting','by_itself')]
 def test_a_save_still_coming_in_asks_nobody(self):
  from hubstore import approvals as ap
  from hubstore import hub_health as hh
  told=lambda: [a['text'] for a in store.alerts() if a['id']=='deploys-held']
  with store.connect() as c: before=ap.waiting_count(c); held0=hh.HH_COUNTS['deploys-held'](c)
  said=told()
  save(self.p,{'app.py':'v2\n'},'Feature, part 1 of 4'); save(self.p,{'b.py':'v2\n'},'Feature, part 2 of 4')
  waiting,going=self.inbox(); self.assertEqual((waiting,len(going)),([],1)); self.assertIn('parts 3 to 4 of 4',going[0]['parts']['words']); self.assertIn('goes by itself',going[0]['parts']['words'])
  with store.connect() as c: self.assertEqual(ap.waiting_count(c),before); self.assertEqual(ap.deploys_held_count(c,' AND project=?',(self.p,)),0)
  self.assertEqual(told(),said)   # 1.312.6: neither the alert (portal, phones, chat) nor Status counts it
  with store.connect() as c: self.assertEqual(hh.HH_COUNTS['deploys-held'](c),held0)
  self.assertFalse([e for e in store.decision_inbox()['incidents'] if e['project']==self.p])
  row=next(t for t in store.tasks_list(self.p) if t['status']=='held'); self.assertIn('parts 3 to 4 of 4',row['waits'])
  home=next(p for p in store.deploy_pipelines(50)['projects'] if p['project']==self.p)['homes'][0]; self.assertIn('parts 3 to 4',home['parts']['words'])
  store.approval_approve(going[0]['id'],rev(self.p)); self.assertEqual(held(self.p,self.d)['status'],'pending')   # the owner may still send it early
 def test_a_deploy_that_waits_for_board_work_is_counted_nowhere(self):
  from hubstore import approvals as ap
  count=lambda: ap.deploys_held_count(c,' AND project=?',(self.p,))
  with store.connect() as c: c.execute("INSERT INTO tasks(id,project,target,kind,name,revision,status,created,created_by) VALUES(?,?,?,'sync','',2,'held',1,'web')",('bw'+self.t,self.p,self.d)); self.assertEqual(count(),1)
  with unittest.mock.patch.object(ap,'_board_wait',lambda c,p: p==self.p):
   with store.connect() as c: self.assertEqual(count(),0)
   self.assertEqual(self.inbox()[0],[])   # the inbox leaves it out, so the count does
 def test_a_save_that_stopped_halfway_comes_to_the_owner(self):
  save(self.p,{'app.py':'v2\n'},'Feature, part 1 of 3')
  with store.connect() as c: c.execute('UPDATE release_parts SET updated=updated-? WHERE project=?',(2*3600+5,self.p))
  waiting,going=self.inbox(); self.assertEqual((len(waiting),going),(1,[])); self.assertIn('nothing came for 2 hours, and parts 2 to 3 of 3 are missing',waiting[0]['parts']['words'])
  save(self.p,{'b.py':'x\n'},'Feature, part 2 of 3'); self.assertEqual(self.inbox()[0],[])   # it goes on
 def test_an_incomplete_save_comes_to_the_owner(self):
  save(self.p,{'app.py':'v2\n'},'part 1 of 2'); save(self.p,{'b.py':'x\n'},'part 2 of 2',next_steps='Expected files: c.py')
  waiting,going=self.inbox(); self.assertEqual((len(waiting),going),(1,[])); self.assertIn('is not whole',waiting[0]['parts']['words'])
 def test_a_deploy_that_needs_a_yes_asks_once_when_the_save_is_whole(self):
  store.approval_rule_set('deploys','approve',project_id=self.p); asked=[]; key=store.tokens_create('agent-'+self.t)['id']; save_=lambda f,s: save(self.p,f,s,auth=key)
  with unittest.mock.patch('hubstore.notify_events.alert_deploy_held',side_effect=lambda c,p,t,k,n,r,w,task='': asked.append((p,r))):
   save_({'app.py':'v2\n'},'part 1 of 2'); self.assertEqual(asked,[]); waiting,going=self.inbox(); self.assertEqual((waiting,len(going)),([],1)); self.assertIn('asks for a yes',going[0]['parts']['words'])
   save_({'b.py':'x\n'},'part 2 of 2'); self.assertEqual(asked,[(self.p,rev(self.p))]); waiting,going=self.inbox(); self.assertEqual((len(waiting),going),(1,[])); self.assertEqual(held(self.p,self.d)['status'],'held')
   save_({'c.py':'x\n'},'one more'); self.assertEqual(len(asked),1)
 def test_the_summary_words(self):
  self.assertEqual(release_parts.rp_parse('Hub 1.154.0 (part 2 of 4): checks'),(2,4))
  for no in ('part of it','part 5 of 4','part 1 of 1','apart 1 of 2x'): self.assertIsNone(release_parts.rp_parse(no),no)
  self.assertEqual(release_parts.rp_expected('Expected files: a.py, `b/c.md` and d.txt'),['a.py','b/c.md','d.txt'])

class RecoveryStatusTests(unittest.TestCase):
 """deploy_status shows what putting the earlier version back came to, and never calls it recovered until the client confirmed it."""
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Recovery '+self.t)['id']
  self.d=store.tokens_create('home-'+self.t)['id']; store.home_set(self.p,self.d)
  save(self.p,{'app.py':'v1\n'},'start')
 def fail_with(self,text):
  for t in store.tasks_claim(self.d):
   if t['kind']=='sync': store.tasks_report(self.d,t['id'],'failed',text)
 def test_a_failed_recovery_is_shown_with_the_next_step(self):
  self.fail_with('$ docker compose up\ncontainer web is unhealthy\nPutting back the images that ran before\nRecovery: failed - web is unhealthy. Check the logs')
  s=store.deploy_status(self.p); h=s['homes'][0]
  self.assertEqual(s['state'],'failed'); self.assertEqual(h['recovery']['state'],'failed'); self.assertIn('web is unhealthy',h['recovery']['detail'])
  self.assertIn('Recovery failed',s['message'])
 def test_a_confirmed_recovery_is_not_alarming(self):
  self.fail_with('container web is unhealthy\nRecovery: confirmed - the services run the images they ran before, and are running and healthy')
  s=store.deploy_status(self.p)
  self.assertEqual(s['homes'][0]['recovery']['state'],'confirmed'); self.assertNotIn('Recovery failed',s['message'])
