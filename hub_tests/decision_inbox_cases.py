"""The decision inbox (hub 1.174.0; P0 DECISION-INBOX of the ranked proposals; hubstore/decision_inbox.py, docs/decision-inbox.md). One review
page per incident, with evidence, risk, cost, owner and the next safe action; a deferred repair comes back to the same diff, and a newer
revision voids the old approval; repeated asks collapse into one entry."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time
import store
from hubstore import maint_tests as mt, maint_fix as mf, decision_inbox as di
from hubweb import operations
__all__=['DecisionInboxTests']

def line(outcome): return 'Maintenance test: '+json.dumps(dict(outcome=outcome,commands='fp1'))


class DecisionInboxTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Decided '+self.t)['id']
  save(self.p,{'app.py':'def add(a,b): return a-b\n'},'start')
  self.a=store.tokens_create('Docker box '+self.t)['id']; self.agent=store.tokens_create('Fixer '+self.t)['id']
  with store.connect() as c:
   for k in (self.a,self.agent): c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.p,k))
   c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(time.time(),self.a))
  self.sid=store.maint_tests_set(self.p,dict(check_name='tests',hosts=[self.a],schedule='every 6h',tz='UTC',image='python:3.12-slim'),approve=True)['saved']
  self.addCleanup(self.drop)
 def drop(self):
  with store.connect() as c:
   c.execute("UPDATE change_proposals SET state='declined' WHERE project=? AND state='open'",(self.p,))
   c.execute("UPDATE tasks SET status='skipped' WHERE project=? AND status='held'",(self.p,))
   c.execute("UPDATE mt_schedules SET state='off' WHERE id=?",(self.sid,))
 def answer(self,outcome):
  for t in [t for t in store.tasks_claim(self.a) if t['kind']=='maint_test']:
   store.tasks_report(self.a,t['id'],'done' if outcome=='passed' else 'failed',line(outcome))
  mt.mt_sweep(); mf.mf_sweep()
 def verified_repair(self):
  store.maint_fix_set(self.p,self.sid,True,attempts=2)
  with store.connect() as c: c.execute('UPDATE mt_schedules SET last_planned=? WHERE id=?',(time.time()-5-6*3600,self.sid))
  mt.mt_sweep(); self.answer('failed'); self.answer('failed')
  with store.connect() as c: r=c.execute('SELECT id FROM mf_repairs WHERE schedule=?',(self.sid,)).fetchone()
  ch=store.propose_change(self.p,store.get_project(self.p,history=False)['revision'],'Fix add',[{'path':'app.py','content':'def add(a,b): return a+b\n'}],body=f'Repair {r["id"]}',auth=self.agent)
  mf.mf_sweep(); self.answer('passed')
  return ch['id'],r['id']
 def incident(self,key):
  got=[e for e in store.decision_inbox()['incidents']+store.decision_inbox()['deferred'] if e['key']==key]
  return got[0] if got else None

 def test_a_deferred_repair_comes_back_to_the_same_diff_and_a_newer_revision_voids_the_old_yes(self):
  cid,rid=self.verified_repair()
  e=self.incident('repair:'+rid); self.assertEqual((e['state'],e['items'],e['invalidated']),('open',[cid],''))
  page=store.decision_page(cid)   # an Approvals item id opens its incident
  self.assertEqual(page['key'],'repair:'+rid)
  self.assertIn('a+b',page['evidence']['files'][0]['diff'])
  self.assertEqual((page['evidence']['repair']['failure']['state'],page['evidence']['repair']['test']['state']),('failed','passed'))
  self.assertIn('Nothing deploys',' '.join(page['risk'])); self.assertTrue(page['owner']['decides']); self.assertIn('Approve or decline',page['next'])
  self.assertEqual(page['cost']['attempts'],0)
  store.decision_defer('repair:'+rid,hours=24)
  self.assertIsNone([e for e in store.decision_inbox()['incidents'] if e['key']=='repair:'+rid] or None)   # it left the list
  self.assertEqual(self.incident('repair:'+rid)['state'],'deferred')
  save(self.p,{'README.md':'later\n'},'someone else saved')   # a newer revision arrives
  page=store.decision_reopen('repair:'+rid)
  self.assertEqual(page['items'][0]['id'],cid)   # the same change
  self.assertIn('a+b',page['evidence']['files'][0]['diff'])   # the same diff
  self.assertIn('no longer counts',page['invalidated']); self.assertIn('verified again',page['next'])
  with self.assertRaises(ValueError): store.approval_approve(cid)   # the old verification does not carry the yes
  self.assertTrue(any('Deferred' in h['what'] for h in page['history']))

 def test_rejecting_declines_through_approvals_and_the_page_still_opens(self):
  cid,rid=self.verified_repair()
  self.assertTrue(self.incident('repair:'+rid))   # it showed on Home
  store.approval_decline(cid)
  page=store.decision_page('repair:'+rid)
  self.assertEqual(page['state'],'declined'); self.assertEqual(page['items'],[]); self.assertIn(cid,page['earlier_items'])
  self.assertIn('declined',page['next'])
  self.assertIsNone(self.incident('repair:'+rid))

 def test_repeated_asks_collapse_into_one_entry(self):
  with store.connect() as c:
   for i in range(3):
    c.execute("INSERT INTO tasks(id,project,target,kind,name,revision,status,created,created_by) VALUES(?,?,?,?,?,?,?,?,?)",
              ('dt'+tag(),self.p,self.a,'sync','',1,'held',time.time()+i,'checkpoint'))
  e=self.incident('deploy:'+self.p)
  self.assertEqual((e['waiting'],e['repeats']),(3,2))
  self.assertEqual(sum(1 for x in store.decision_inbox()['incidents'] if x['key']=='deploy:'+self.p),1)
  with self.assertRaises(ValueError): store.decision_defer('deploy:'+self.p,hours=0)
  with self.assertRaises(ValueError): store.decision_page('nothing:here')

 def test_ops(self):
  for op in ('decision_inbox','decision_page','decision_defer','decision_reopen','decision_looked','decision_note'): self.assertIn(op,operations.ADMIN)
  self.assertIn('decision_page',operations.UNAUDITED); self.assertNotIn('decision_defer',operations.UNAUDITED)
