"""Request changes (hub 1.207.0; UX-20 in docs/orchestration-roadmap.md; hubstore/decision_inbox.py decision_request_changes).
A reviewer's message goes to the author of a waiting change, apart from deciding it: the change keeps waiting, the author reads it in
proposals_mine, the decision's history says it was sent, and nothing else (approval, decline, deploy) happens."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubweb import operations
from hubstore import admins
from hub_tests.decision_inbox_cases import DecisionInboxTests
__all__=['RequestChangesTests']

class RequestChangesTests(unittest.TestCase):
 setUp=DecisionInboxTests.setUp; drop=DecisionInboxTests.drop; answer=DecisionInboxTests.answer; verified_repair=DecisionInboxTests.verified_repair
 def test_the_author_gets_the_message_and_the_change_keeps_waiting(self):
  cid,rid=self.verified_repair()
  got=store.decision_request_changes('repair:'+rid,cid,'Please add a test for negative numbers.',_actor=dict(name='Ana',role='owner'))
  self.assertEqual((got['sent'],got['item']),(True,cid))
  mine=[p for p in store.proposals_mine(auth=self.agent)['proposals'] if p['id']==cid][0]
  self.assertEqual(mine['state'],'open')   # not approved, not declined
  self.assertEqual([(f['by'],f['message']) for f in mine['feedback']],[('Ana','Please add a test for negative numbers.')])
  page=store.decision_page(cid)
  self.assertTrue(any('Changes requested' in h['what'] and h['by']=='Ana' for h in page['history']))
  self.assertEqual(page['state'],'open')
 def test_refusals(self):
  cid,rid=self.verified_repair()
  for bad in ('','   ','x'*4001):
   with self.assertRaises(ValueError): store.decision_request_changes('repair:'+rid,cid,bad)
  with self.assertRaisesRegex(ValueError,'proposed change'): store.decision_request_changes('repair:'+rid,'deploy:1','Hi')
  with store.connect() as c: c.execute("UPDATE change_proposals SET state='declined' WHERE id=?",(cid[7:],))
  with self.assertRaisesRegex(ValueError,'no longer waiting'): store.decision_request_changes('repair:'+rid,cid,'Hi')
 def test_wiring(self):
  self.assertIn('decision_request_changes',operations.ADMIN); self.assertNotIn('decision_request_changes',operations.OPS)
  self.assertIn('decision_request_changes',admins.ADMIN_ACTOR_OPS); self.assertIn('decision_request_changes',admins.ROLE_OPS['security'])
