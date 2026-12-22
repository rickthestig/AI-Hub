"""Project decisions for agents (hub 1.179.0; P1 MEMORY of the ranked proposals; hubstore/decision_memory.py, docs/project-decisions.md).
Replacing a decision removes it from new packets while keeping its history; a revoked membership stops retrieval at once; packets show
their sources and the tokens they save."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import time
import store
from hubstore import board as _board, decision_memory as dm
from hubweb import operations
__all__=['DecisionMemoryTests']


class DecisionMemoryTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Decided project '+self.t)['id']
  save(self.p,{'api.py':'v1'},'start'); save(self.p,{'api.py':'v2'},'v2')
 def test_replacing_keeps_history_and_leaves_new_packets(self):
  a=store.decision_add(self.p,'Use the v1 orders API for checkout',[dict(kind='revision',ref='1')],revision=1,owner='Erek')
  store.decision_add(self.p,'Never edit files under deploy/ without asking',[dict(kind='note',ref='Ops asked on Dec 2')])
  for i in range(30): store.decision_add(self.p,f'Unrelated rule number {i} about styling buttons and colours in the settings page')
  b=store.decision_add(self.p,'Use the v2 orders API for checkout',[dict(kind='file',ref='api.py')],replaces=a['id'])
  p=store.decision_packet(self.p,'Fix the checkout total on the orders page',max_chars=600)
  self.assertIn('v2 orders API',p['text']); self.assertNotIn('v1 orders API',p['text'])
  self.assertIn(f"decision {b['id']}, revision 2",p['text']); self.assertEqual(p['sources'][0]['id'],b['id'])
  self.assertGreater(p['left_out'],0); self.assertGreater(p['tokens_saved'],0); self.assertLess(p['tokens'],p['tokens_without'])
  h=store.decisions_list(self.p,history=True)['decisions']
  old=[d for d in h if d['id']==a['id']][0]; self.assertEqual((old['state'],old['replaced_by']),('replaced',b['id']))
  self.assertNotIn(a['id'],[d['id'] for d in store.decisions_list(self.p)['decisions']])
  with self.assertRaises(ValueError): store.decision_add(self.p,'again',replaces=a['id'])   # already replaced

 def test_withdrawn_and_expired_leave_packets(self):
  w=store.decision_add(self.p,'Keep the old login page')
  e=store.decision_add(self.p,'Freeze the release branch',expires_days=1)
  store.decision_withdraw(self.p,w['id'],'Not true any more')
  with store.connect() as c: c.execute('UPDATE dm_decisions SET expires=? WHERE id=?',(time.time()-1,e['id']))
  self.assertEqual(store.decision_packet(self.p,'login release')['text'],'')
  states={d['id']:d['state'] for d in store.decisions_list(self.p,history=True)['decisions']}
  self.assertEqual((states[w['id']],states[e['id']]),('withdrawn','expired'))

 def test_a_revoked_membership_stops_retrieval_at_once(self):
  store.decision_add(self.p,'Use tabs, not spaces')
  k=store.tokens_create('Contractor '+self.t)['id']
  with store.connect() as c:
   c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)',(self.p,k)); c.execute('UPDATE tokens SET restricted=? WHERE id=?',(time.time(),k))
  self.assertIn('tabs',store.decision_packet(self.p,'format',auth=k)['text'])
  with store.connect() as c: c.execute('DELETE FROM grants WHERE project=? AND device=?',(self.p,k))
  with self.assertRaises(ValueError): store.decision_packet(self.p,'format',auth=k)
  with self.assertRaises(ValueError): store.decisions_list(self.p,auth=k)

 def test_board_work_prompts_carry_the_packet(self):
  store.decision_add(self.p,'Run the migrations before the tests')
  tid=store.board_add('web','Add a column '+self.t,'Add the column to the migrations',project_id=self.p,kind='task')['id']
  with store.connect() as c:
   t=c.execute('SELECT * FROM board_tasks WHERE id=?',(tid,)).fetchone()
   prompt=_board._work_prompt(c,t,None)
  self.assertIn('Run the migrations before the tests',prompt)
  with store.connect() as c: c.execute("DELETE FROM board_tasks WHERE id=?",(tid,))

 def test_checks_and_ops(self):
  for bad in (dict(text=''),dict(text='x'*1001),dict(text='ok',evidence=[dict(kind='url',ref='x')]),dict(text='ok',expires_days=-1),dict(text='ok',revision=99)):
   with self.assertRaises(ValueError): store.decision_add(self.p,**bad)
  with self.assertRaises(ValueError): store.decision_packet(self.p,'x',max_chars=10)
  for op in ('decision_add','decision_withdraw','decisions_list','decision_packet'): self.assertIn(op,operations.OPS)
