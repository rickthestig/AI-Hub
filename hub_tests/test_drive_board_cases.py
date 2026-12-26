"""Hub 1.307.0: faults of the Board, reviews, approvals and messages in pop-ups, found by hand in a real browser (docs/pending/test-drive-board-2026-12-26.md). What a
project holds is said on its tasks and before adding; the hold itself fails closed for one round, and an optional check that breaks never stops the board; a change
says that you asked for changes; the style rules behind the faults. portal_tests/test_drive_board_test.js does the pages."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import os, re, shutil as _shutil, subprocess, time, unittest
from pathlib import Path
from unittest import mock
import store
from hubstore import automation_control as ac, route_rules as rr
from hub_tests.board_cases import _Base, _t, _task
from hub_tests.proposals_cases import ProposalTests as _Proposals
__all__=['HeldProjectTests','AskedChangesTests','TestDriveBoardStyleTests','TestDriveBoardPageTests']
ROOT=Path(__file__).resolve().parents[1]

class HeldProjectTests(_Base):
 def setUp(self):
  super().setUp(); self.roster(review='off'); self.p=store.create_project('Held '+self.t)['id']; save(self.p,{'a.txt':'one'},'start'); self.q=store.create_project('Free '+self.t)['id']; save(self.q,{'a.txt':'one'},'start'); self.addCleanup(self.drop)
 def drop(self):
  with store.connect() as c:
   for p in (self.p,self.q): c.execute('DELETE FROM ac_policies WHERE project=?',(p,))
 def add(self,p,**kw): return store.board_task_add('Fix the readme '+self.t,'',project_id=p,**{'kind':'task',**kw})
 def test_a_paused_project_says_so_at_once_everywhere(self):
  store.control_pause(self.p,'tests'); t=self.add(self.p); self.assertEqual(t['stopped'],'Automation is paused for this project: tests')   # the answer of Add, before any look of the board
  store.board_tick(); v=_t(t['id']); self.assertEqual((v['status'],v['stopped'],v['note']),('todo','Automation is paused for this project: tests','Waits: Automation is paused for this project: tests'))   # said once
  item=self.add(self.p,kind='item'); store.board_tick(); self.assertEqual(_t(item['id'])['note'],'Waits: Automation is paused for this project: tests')
  b=store.board_list(); row=next(x for x in b['columns']['todo'] if x['id']==t['id']); self.assertTrue(row['stopped']); self.assertNotEqual(b['queue']['next'],t['id'])   # not Next
  other=self.add(self.q); self.assertEqual(other['stopped'],''); self.assertEqual(store.board_list()['queue']['next'],other['id'])
  store.control_resume(self.p); self.assertEqual(_t(t['id'])['stopped'],'')
 def test_the_check_before_adding_asks_the_same(self):
  got=store.board_preflight(self.p,'small'); self.assertIsNone(got['held'])
  store.control_pause(self.p,'tests'); got=store.board_preflight(self.p,'small'); self.assertEqual((got['held']['where'],got['ok']),('project',False)); self.assertIn('paused',got['missing'][0])
 def test_a_pause_that_cannot_be_checked_holds_its_project_for_that_look_and_nothing_else(self):
  t,free=self.add(self.p),self.add(self.q); real=ac._row
  def broken(c,pid):
   if pid==self.p: raise RuntimeError('disk')
   return real(c,pid)
  with mock.patch.object(ac,'_row',broken):
   store.board_tick(); v=_t(t['id']); self.assertEqual(v['status'],'todo'); self.assertIn('could not check whether this project is paused',v['note']); self.assertIn('could not check',v['stopped'])
   with store.connect() as c: self.assertIn('could not check',ac._merge_hook(c,dict(project=self.p)))
   self.assertEqual(_t(free['id'])['status'],'underway')   # the rest of the board goes on
  store.board_tick(); self.assertEqual(_t(t['id'])['status'],'underway')   # the next look asks again
 def test_a_broken_optional_check_never_stops_the_board(self):
  def boom(c,t,now): raise RuntimeError('optional')
  rr.BLOCK_HOOKS.append(boom); self.addCleanup(rr.BLOCK_HOOKS.remove,boom); t=self.add(self.q); store.board_tick(); self.assertEqual(_t(t['id'])['status'],'underway')
 def test_a_policy_that_cannot_be_read_holds_its_own_project_until_one_is_saved(self):
  store.control_set(self.p,{}); store.control_set(self.q,{})
  for bad in ('{not json','[]','{}'):
   with store.connect() as c: c.execute('UPDATE ac_policies SET policy=? WHERE project=?',(bad,self.p))
   v=store.control_get(self.p); self.assertEqual((v['state'],v['reason']),('paused',ac.UNREADABLE))
  with self.assertRaisesRegex(ValueError,'Save it again'): store.control_resume(self.p)
  t,free=self.add(self.p),self.add(self.q); self.assertEqual(ac.ac_sweep(),0); store.board_tick(); self.assertEqual((_t(t['id'])['status'],_t(free['id'])['status']),('todo','underway'))
  store.control_set(self.p,{}); store.board_tick(); self.assertEqual(_t(t['id'])['status'],'underway')
 def test_capacity_names_a_computer_and_not_its_id(self):
  from hubstore import board_capacity as cap
  with store.connect() as c, mock.patch('hubstore.lookups._pc_clients',lambda c,pc:[dict(info='{"hostname":"desk"}',last_seen=1)]): self.assertEqual(cap._name(c,'pc-0123456789ab'),'desk')

class AskedChangesTests(_Proposals):
 """One case of its own on the helpers of the proposal tests, whose own cases are not run twice (below)."""
 def test_asking_for_changes_and_the_decision_stay_on_the_page(self):
  cid='change:'+self.propose()['id'].removeprefix('change:'); find=lambda: next(i for i in store.approvals_inbox()['waiting'] if i['id']==cid)
  self.assertNotIn('asked_changes',find()); page=store.decision_page(cid); self.assertRegex(page['what'],r'^[A-Z]'); self.assertFalse(any('asked_changes' in i for i in page['items']))
  store.decision_request_changes(page['key'],cid,'Please keep the name'); self.assertEqual(find()['asked_changes']['times'],1); self.assertEqual(store.decision_page(cid)['items'][0]['asked_changes']['times'],1)
  self.assertTrue(all(re.match('[^a-z]',i['what']) for i in store.decision_inbox()['incidents']))
  store.approval_decline(cid); page=store.decision_page(cid); self.assertEqual(page['state'],'declined'); self.assertRegex(page['history'][-1]['what'],r'^Declined by ')
for _n in [n for n in dir(_Proposals) if n.startswith('test_')]: setattr(AskedChangesTests,_n,None)

class TestDriveBoardStyleTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  read=lambda f: re.sub(r'/\*.*?\*/','',(ROOT/'static'/f).read_text('utf-8'),flags=re.S); cls.css,cls.ui,cls.clash=read('style.css'),read('ui/ui.css'),read('clashes.css')
 def test_messages_in_every_pop_up_stand_in_a_row_of_their_own_under_the_buttons(self):
  [rule]=re.findall(r'dialog:where\(:not\(\.cv-dialog\)\)>\.toasts\{([^}]*)\}',self.css); self.assertIn('position:sticky',rule); self.assertIn('width:auto',rule); self.assertIn('right:auto',rule)   # in the flow, and in view where the pop-up itself scrolls
  self.assertLess(self.css.index('dialog:where('),self.css.index('.ask-dialog>.toasts{position:static')); self.assertIn('.cv-dialog>.toasts{top:64px',self.css)   # a question and the canvas keep their own
  self.assertNotRegex(self.css,r'tp-open \.toasts'); self.assertIn('body.tp-open main>.toasts{',self.css)   # an open task moves the page's messages, not a pop-up's
  self.assertIn('id="notice" class="toasts"',(ROOT/'static'/'index.html').read_text('utf-8').split('<main',1)[1].split('<section',1)[0])   # straight in main, as that rule says
 def test_rules_of_one_part_do_not_reach_another(self):
  self.assertNotRegex(self.ui,r'(?m)^\.sc\{'); self.assertIn('div.sc{display:grid',self.ui)   # the storage chart, not a line of a comparison
  self.assertRegex(self.clash,r'\.cl-side>header\{margin:0;'); self.assertRegex(self.css,r'\.bt-sort-by\{[^}]*justify-content:flex-start'); self.assertNotRegex(self.css,r'\.board-card-paused\{[^}]*opacity')
 def test_one_button_sends_the_notes_back(self): self.assertIn('#diff-dialog:has(.nx-back) .gv-send-one{display:none}',self.css)

@unittest.skipUnless(_shutil.which('node'),'node is not installed')
class TestDriveBoardPageTests(unittest.TestCase):
 def test_the_pages(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'test_drive_board_test.js')],capture_output=True,text=True,timeout=120,env=dict(os.environ,TZ='UTC')); self.assertEqual(r.returncode,0,r.stdout+r.stderr); self.assertIn('test drive, board: ok',r.stdout)
