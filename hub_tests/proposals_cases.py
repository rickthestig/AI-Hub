"""Changes that wait for review (hub 1.93.0, hubstore/proposals.py, docs/proposed-changes.md)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

import store
from hubstore import access, admins, approvals, proposals
from hubstore.policy import Forbidden
from hubstore.save_hooks import Refused
from hubweb import operations
from hub_tests.teamwork_users_cases import single

def rev(p): return store.get_project(p,history=False)['revision']
def text(p,path): return store.read_file(p,path,include_base64=False)['text']
class ProposalTests(unittest.TestCase):
 def setUp(self):
  single()   # these cases are for a one-person hub: another class may have left the hub multi-user in this process
  self.t=tag(); self.k=store.tokens_create('Review key '+self.t)['id']; self.other=store.tokens_create('Other key '+self.t)['id']
  self.p=store.create_project('Review '+self.t)['id']
  save(self.p,{'a.txt':'one\ntwo\nthree\n','b.txt':'bee\n','c.txt':'sea\n'})
  self.addCleanup(self.drop)
 def drop(self):
  with store.connect() as c: c.execute("UPDATE change_proposals SET state='declined' WHERE project=?",(self.p,))
 def propose(self,edits=None,title='Fix a',auth=None,base=None,**kw):
  return store.propose_change(self.p,rev(self.p) if base is None else base,title,edits or [{'path':'a.txt','old':'two','new':'TWO'}],auth=auth or self.k,**kw)
 def test_off_by_default_and_any_key_may_propose(self):
  self.assertFalse(store.change_review_get(self.p)['on'])
  self.assertEqual(store.proposals_mine(self.p,auth=self.k)['review']['action'],'save')
  store.patch_files(self.p,rev(self.p),'direct',[{'path':'b.txt','old':'bee','new':'b'}],auth=self.k)   # saves land as before
  before=rev(self.p)
  got=self.propose(body='Because it shouts.',session='run-1')
  self.assertEqual((got['state'],got['files'],got['removes'],got['changed']),('open',1,0,{'a.txt':'1 replacement(s)'}))
  self.assertEqual(rev(self.p),before)   # nothing lands yet
  item=next(i for i in store.approvals_inbox()['waiting'] if i['id']==got['id'])
  self.assertEqual((item['kind'],item['asked_by'],item['stale']),('change','Review key '+self.t,False))
  self.assertIn('save the change “Fix a” (1 file)',item['what'])
  d=store.review_diff(got['id'])
  self.assertEqual((d['changed'],d['added'],d['removed'],d['conflicts']),(['a.txt'],[],[],[]))
  self.assertIn('-two',d['files'][0]['diff']); self.assertIn('+TWO',d['files'][0]['diff'])
  done=store.approval_approve(got['id'])
  self.assertEqual((done['decision'],done['revision']),('approved',before+1))
  self.assertEqual(text(self.p,'a.txt'),'one\nTWO\nthree\n')
  h=store.file_history(self.p,'a.txt')
  self.assertIn('Review key '+self.t,json.dumps(h))   # it lands under the key that proposed it
  mine=store.proposals_mine(auth=self.k)['proposals'][0]
  self.assertEqual((mine['state'],mine['revision'],mine['decided_by']),('approved',before+1,'You (portal)'))
  self.assertNotIn(got['id'],[i['id'] for i in store.approvals_inbox()['waiting']])
  self.assertEqual(store.approvals_inbox()['decided'][0]['item'],got['id'])
 def test_on_saves_from_keys_are_refused_and_point_to_propose_change(self):
  save(self.p,{'b.txt':'bee two\n'}); g=store.change_review_set(self.p,True)
  self.assertEqual((g['on'],g['settings']['owner'],g['settings']['rules']),(True,'propose',[]))
  r=rev(self.p)
  with self.assertRaisesRegex(Refused,'wait for review.*propose_change'): store.patch_files(self.p,r,'x',[{'path':'a.txt','old':'one','new':'1'}],auth=self.k)
  with self.assertRaises(Refused): store.checkpoint(self.p,r,'x',files={'d.txt':enc('d')},auth=self.k)
  with self.assertRaises(Refused): store.restore_revision(self.p,1,r,auth=self.k)
  self.assertEqual(rev(self.p),r)
  self.assertEqual(store.proposals_mine(self.p,auth=self.k)['review'],{'on':True,'action':'propose','why':"the project's default for your keys"})
  store.checkpoint(self.p,r,'portal',files={'d.txt':enc('d')},auth='web'); store.patch_files(self.p,r+1,'hub itself',[{'path':'d.txt','content':'dd'}])   # never limited
  store.change_review_set(self.p,settings={'rules':[{'subject':'key:'+self.k,'action':'save'}]})
  store.patch_files(self.p,rev(self.p),'trusted key',[{'path':'b.txt','content':'B\n'}],auth=self.k)   # a rule for one key lets it save
  with self.assertRaises(Refused): store.patch_files(self.p,rev(self.p),'x',[{'path':'b.txt','content':'b2\n'}],auth=self.other)
  store.change_review_set(self.p,settings={'owner':'save','rules':[{'subject':'agent:night-bot','action':'propose'}]})
  store.agent_status_report(self.other,'night-bot','working',session='nb-1',task='t')
  store.patch_files(self.p,rev(self.p),'other key',[{'path':'b.txt','content':'b3\n'}],auth=self.other,session='day-1')
  with self.assertRaisesRegex(Refused,'rule for agent night-bot'): store.patch_files(self.p,rev(self.p),'bot',[{'path':'b.txt','content':'b4\n'}],auth=self.other,session='nb-1')
  got=self.propose([{'path':'b.txt','content':'b4\n'}],auth=self.other,session='nb-1')
  store.approval_approve(got['id']); self.assertEqual(text(self.p,'b.txt'),'b4\n')   # the approved change lands although the rule says propose
  with self.assertRaisesRegex(ValueError,'forgets its rules'): store.change_review_set(self.p,False,{'owner':'save'})
  self.assertFalse(store.change_review_set(self.p,False)['on'])
  store.patch_files(self.p,rev(self.p),'off again',[{'path':'b.txt','content':'b5\n'}],auth=self.other,session='nb-1')
 def test_settings_are_checked(self):
  for bad,msg in (({'owner':'block'},'save or propose'),({'people':'save'},'more than one person'),({'rules':[{'subject':'key:nope','action':'save'}]},'no such key'),
                  ({'rules':[{'subject':'person:x','action':'save'}]},'more than one person'),({'colour':'red'},'unknown setting'),({'rules':[{'subject':'agent:a','action':'commit'}]},'save" or "propose')):
   with self.assertRaisesRegex(ValueError,msg): store.change_review_set(self.p,True,bad)
  self.assertFalse(store.change_review_get(self.p)['on'])
  with self.assertRaisesRegex(ValueError,'send on true'): store.change_review_set(self.p,settings={'owner':'save'})
 def test_merged_over_later_saves_stale_and_conflicts(self):
  base=rev(self.p); got=self.propose(base=base)
  save(self.p,{'c.txt':'see\n'})   # someone else changes another file
  item=next(i for i in store.approvals_inbox()['waiting'] if i['id']==got['id']); self.assertTrue(item['stale'])
  self.assertEqual(store.review_diff(got['id'])['changed'],['a.txt'])
  done=store.approval_approve(got['id']); self.assertEqual(text(self.p,'a.txt'),'one\nTWO\nthree\n'); self.assertEqual(text(self.p,'c.txt'),'see\n')
  self.assertEqual(done['merged_over'],[base+1])
  clash=self.propose([{'path':'a.txt','old':'three','new':'3'}])
  save(self.p,{'a.txt':'one\nTWO\n'})   # the line it changes is gone
  self.assertTrue(store.review_diff(clash['id'])['conflicts'])
  r=rev(self.p)
  with self.assertRaisesRegex(ValueError,'waits on the clash screen now') as got_clash: store.approval_approve(clash['id'])   # 1.96.0: kept as a clash
  self.assertEqual(rev(self.p),r)
  mine=next(x for x in store.proposals_mine(auth=self.k)['proposals'] if x['id']==clash['id'])
  self.assertEqual(mine['state'],'clash'); self.assertTrue(mine['error'])
  store.approval_decline(got_clash.exception.details['clash'])   # dropping the clash declines the change
  self.assertEqual(next(x for x in store.proposals_mine(auth=self.k)['proposals'] if x['id']==clash['id'])['state'],'declined')
  with self.assertRaisesRegex(ValueError,'decided already'): store.approval_approve(clash['id'])
 def test_proposing_checks_the_edits_now(self):
  with self.assertRaisesRegex(ValueError,'not uploaded files'): self.propose([{'path':'x.bin','hash':'0'*64}])
  with self.assertRaisesRegex(ValueError,'change nothing'): self.propose([{'path':'a.txt','old':'two','new':'two'}])
  with self.assertRaisesRegex(ValueError,'title'): self.propose(title='')
  with self.assertRaisesRegex(ValueError,'propose_change is for keys'): self.propose(auth='web')
  with self.assertRaisesRegex(ValueError,'must occur|not found|occur'): self.propose([{'path':'a.txt','old':'nowhere','new':'x'}])
  save(self.p,{'a.txt':'one\nchanged\nthree\n'})
  with self.assertRaisesRegex(Refused,'could not be merged'): self.propose([{'path':'a.txt','old':'two','new':'2'}],base=1)
 def test_removals_are_shown_and_land_without_asking_again(self):
  store.removal_guard_set(self.p,True); self.addCleanup(store.removal_guard_set,self.p,False)
  with self.assertRaises(Forbidden): store.patch_files(self.p,rev(self.p),'drop',[{'path':'c.txt','delete':True}],auth=self.k)
  got=self.propose([{'path':'c.txt','delete':True},{'path':'n.txt','content':'new\n'}],title='Swap c for n')
  self.assertEqual((got['files'],got['removes']),(2,1))
  item=next(i for i in store.approvals_inbox()['waiting'] if i['id']==got['id']); self.assertIn('removes 1',item['what'])
  d=store.review_diff(got['id']); self.assertEqual((d['removed'],d['added']),(['c.txt'],['n.txt']))
  store.approval_approve(got['id'])
  self.assertNotIn('c.txt',store.get_project(self.p,history=False)['manifest'])
  with self.assertRaises(Forbidden): store.patch_files(self.p,rev(self.p),'drop',[{'path':'b.txt','delete':True}],auth=self.k)   # the guard still stands
 def test_withdraw_limits_and_revoked_keys(self):
  got=self.propose()
  with self.assertRaisesRegex(ValueError,'No such change of yours'): store.proposal_withdraw(got['id'],auth=self.other)
  self.assertEqual(store.proposal_withdraw(got['id'],auth=self.k)['state'],'withdrawn')
  self.assertNotIn(got['id'],[i['id'] for i in store.approvals_inbox()['waiting']])
  old=proposals.PROPOSALS_PER_KEY; proposals.PROPOSALS_PER_KEY=1; self.addCleanup(setattr,proposals,'PROPOSALS_PER_KEY',old)
  gone=store.tokens_create('Leaving '+self.t)['id']
  first=self.propose(auth=gone)
  with self.assertRaisesRegex(ValueError,'1 proposed changes waiting'): self.propose(auth=gone)
  store.tokens_revoke(gone)
  with self.assertRaisesRegex(ValueError,'was revoked'): store.approval_approve(first['id'])
  store.approval_decline(first['id'])
 def test_a_git_linked_project_that_sends_through_pull_requests_points_to_git_propose(self):
  with unittest.mock.patch.object(proposals,'_gl_row',return_value={'project':self.p}),unittest.mock.patch.object(proposals,'_gl_settings',return_value={}), \
       unittest.mock.patch.object(proposals,'_gl_may',return_value=('propose','the rule for key x')):
   with self.assertRaisesRegex(ValueError,'git_propose'): self.propose()
 def test_the_pieces_are_wired(self):
  import server
  self.assertIn('change',approvals.KINDS); self.assertIn('change',approvals.DECIDERS); self.assertIn('change',approvals.MINE_SOURCES)
  for op in ('propose_change','proposals_mine','proposal_withdraw'):
   self.assertIn(op,operations.OPS); self.assertEqual(server._rpc_args(op,{'auth':'someone else'},'k1')['auth'],'k1')
  self.assertIn('propose_change',access.WRITES); self.assertIn('proposal_withdraw',access.WRITES); self.assertIn('proposals_mine',access.READ_OPS)
  for op in ('change_review_get','change_review_set'): self.assertIn(op,operations.ADMIN)
  self.assertIn('change_review_get',admins.ROLE_OPS['auditor']); self.assertIn('change_review_set',admins.ROLE_OPS['security'])
  self.assertGreaterEqual(tuple(int(x) for x in server.VERSION.split('.')),(1,93,0))   # by number: 1.100.0 is newer than 1.93.0
  js=(ROOT/'static/js/approvals.js').read_text(); self.assertIn("change:['Change'",js)
  self.assertIn("change:",(ROOT/'static/js/approvals-widget.js').read_text()); self.assertIn("'change'",(ROOT/'static/js/me.js').read_text())
  html=(ROOT/'static/index.html').read_text(); self.assertIn('id="change-review-panel"',html); self.assertIn('static/js/change-review.js',html)
  self.assertLess(html.index('static/js/change-review.js'),html.index('static/js/handoffs.js'))
  self.assertIn('renderChangeReview',(ROOT/'static/js/handoffs.js').read_text())

class ProposalTeamTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); store.hub_mode_set('multi'); self.addCleanup(single)
  self.sam=store.person_add('Sam '+self.t,'member'); self.mia=store.person_add('Mia '+self.t,'maintainer')
  self.s=store.tokens_create('sam laptop '+self.t,self.sam['id'])['id']; self.m=store.tokens_create('mia laptop '+self.t,self.mia['id'])['id']
  self.p=store.create_project('Team review '+self.t)['id']; save(self.p,{'a.txt':'a\n'})
  for who,role in ((self.sam,'member'),(self.mia,'maintainer')): store.project_member_set(self.p,who['id'],role)
 def test_people_propose_and_maintainers_decide_but_never_their_own(self):
  store.change_review_set(self.p,True,{'owner':'save','people':'propose'})
  store.patch_files(self.p,rev(self.p),'owner key',[{'path':'a.txt','content':'owner\n'}],auth=store.tokens_create('own '+self.t)['id'])
  with self.assertRaisesRegex(Refused,"default for other people's keys"): store.patch_files(self.p,rev(self.p),'sam',[{'path':'a.txt','content':'sam\n'}],auth=self.s)
  sam=store.propose_change(self.p,rev(self.p),'Sam edits a',[{'path':'a.txt','content':'sam\n'}],auth=self.s)
  mia=store.propose_change(self.p,rev(self.p),'Mia adds m',[{'path':'m.txt','content':'mia\n'}],auth=self.m)
  self.assertFalse(store.approvals_mine(self.m)['allowed'])   # approvals_by owner
  store.teamwork_settings_set({'approvals_by':'maintainers'}); self.addCleanup(store.teamwork_settings_set,{'approvals_by':None})
  ids=[i['id'] for i in store.approvals_mine(self.m)['waiting']]
  self.assertIn(sam['id'],ids); self.assertNotIn(mia['id'],ids)
  self.assertEqual(store.review_diff_mine(self.m,sam['id'])['changed'],['a.txt'])
  with self.assertRaisesRegex(ValueError,'not yours to decide'): store.review_diff_mine(self.m,mia['id'])
  done=store.approval_decide_mine(self.m,sam['id'],'approve')
  self.assertEqual(done['decision'],'approved'); self.assertEqual(text(self.p,'a.txt'),'sam\n')
  self.assertIn('(maintainer)',store.proposals_mine(auth=self.s)['proposals'][0]['decided_by'])
  store.change_review_set(self.p,settings={'rules':[{'subject':'person:'+self.sam['id'],'action':'save'}]})
  store.patch_files(self.p,rev(self.p),'sam direct',[{'path':'a.txt','content':'sam2\n'}],auth=self.s)
  store.approval_decline(mia['id'])
