"""Faults found by looking at the live hub 1.268.0: what Setup and routing says of itself, and the style rules of its rows, of the menus and of Undo on a
computer, of a choice with its Save button and of a card's focus. portal_tests/look_five_test.js does the pages; the others are in the tests of their own scripts."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import os, re, shutil as _shutil, subprocess, unittest, unittest.mock
from pathlib import Path
import store
from hubstore import board
from hub_tests.board_cases import _agents, _Base, _t
from hub_tests.teamwork_users_cases import single
__all__=['LookFivePageTests','LookFiveWordsTests','LookFiveRosterTests']
ROOT=Path(__file__).resolve().parents[1]

@unittest.skipUnless(_shutil.which('node'),'node is not installed')
class LookFivePageTests(unittest.TestCase):
 def test_the_pages(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'look_five_test.js')],capture_output=True,text=True,timeout=120,env=dict(os.environ,TZ='UTC')); self.assertEqual(r.returncode,0,r.stdout+r.stderr); self.assertIn('look five: ok',r.stdout)

class LookFiveWordsTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls): cls.css=re.sub(r'/\*.*?\*/','',(ROOT/'static'/'style.css').read_text('utf-8'),flags=re.S)
 def rule(self,selector):
  got=re.findall(r'(?:^|[}\n])\s*'+re.escape(selector)+r'\{([^}]*)\}',self.css); self.assertEqual(len(got),1,selector); return dict(x.split(':',1) for x in got[0].split(';') if x)
 def test_setup_and_routing_does_not_say_that_it_changes_nothing(self):
  for fixture in ('','no_ai'):
   note=store.setup_discovery(fixture)['note']; self.assertNotRegex(note,r'(?i)read-only|changes nothing'); self.assertTrue(note.startswith('An API leader shows as not tested'),note)
 def test_a_menus_entries_start_at_one_edge(self): self.assertEqual(self.rule('.hc-menu-item')['justify-content'],'start')   # a button centres what is in it
 def test_rows_of_buttons_in_setup_and_routing_start_where_the_text_does(self):
  got=self.rule(':is(#setup-discovery-rules,#setup-discovery-rules>.rows,#thinking-rules)>.row-actions'); self.assertEqual((got['max-width'],got['justify-content']),('none','flex-start'))
  got=self.rule('#setup-discovery-rules>.row-actions select'); self.assertEqual((got['width'],got['margin-top']),('auto','0'))   # beside its words and its button
  self.assertEqual(self.rule('#setup-discovery-rules>.row-actions+.rows+.row-actions'),{'margin-top':'var(--s2)'})   # Dry run for, clear of Change the rules
 def test_the_leader_and_its_settings_are_said_to_be_where_they_are(self):
  self.assertIn("['board-settings','tasks']",(ROOT/'static'/'js'/'settings-page.js').read_text('utf-8'))   # the panel's tab: Tasks and board
  wrong=re.compile(r"Board\W{1,6}Leader\s+and\s+settings|Settings, Board\b|\bin Board settings|\(Board settings\b"); off={'history.md','work-items.md','plan-archive.md','known-limits.md','open-items.md'}
  files=[*(ROOT/'hubstore').glob('*.py'),*(ROOT/'hubweb').glob('*.py'),*(ROOT/'static').rglob('*.html'),*(p for p in (ROOT/'docs').glob('*.md') if p.name not in off)]
  said={str(p.relative_to(ROOT)):m[0] for p in files if (m:=wrong.search(p.read_text('utf-8')))}
  for p in (ROOT/'static').rglob('*.js'):
   if m:=wrong.search(re.sub(r'(?s)/\*.*?\*/','',p.read_text('utf-8'))): said[p.name]=m[0]
  self.assertEqual(said,{}); self.assertIn('press Test in Settings, Tasks and board.',store.setup_discovery('')['note'])
 def test_a_label_in_undo_on_a_computer_stands_by_its_own_box(self):
  label,box,form=self.rule('.undo-bring label'),self.rule('.undo-bring select'),self.rule('.undo-bring'); self.assertEqual((label['margin'],box['margin-top'],form['gap']),('var(--s2) 0 0','0','6px'))
 def test_a_choice_and_its_button_stand_in_one_row(self):
  row=self.rule('.board-group-edit'); self.assertEqual((row['align-items'],row['justify-content'],row['margin-bottom']),('flex-end','flex-start','var(--s3)')); self.assertEqual(self.rule('.board-group-edit label')['margin-bottom'],'0')
 def test_the_focus_ring_of_a_card_stays_inside_it(self): self.assertLess(int(self.rule('.board-card:focus-visible')['outline-offset'].removesuffix('px')),0)   # its list cuts what stands outside
 def test_a_panel_after_one_in_a_place_of_its_own_keeps_its_distance(self):
  self.assertIn('.settings-slot>.panel,.settings-slot:not(:empty)+.panel{margin-top:var(--s5)}',(ROOT/'static'/'settings-menu.css').read_text('utf-8'))
 def test_since_never_stands_before_a_time_that_says_ago(self):
  for f in ('circles.js','hub-health.js'): self.assertNotRegex((ROOT/'static'/'js'/f).read_text('utf-8'),r"'Since '")

class LookFiveRosterTests(_Base):
 """An agent for "any computer that has it": the roster names the computers that have it and says why each cannot take the work."""
 def why(self,agent='copilot',model=''):
  e=store.board_agent_set(board.ANY,'worker',agent,model)['id']; got=next(a for a in store.board_agents()['agents'] if a['id']==e); store.board_agent_remove(e); return got['why']
 def quiet(self,k):
  with store.connect() as c: c.execute('UPDATE tokens SET last_seen=1 WHERE id=?',(k,)); c.execute('DELETE FROM routing_seen WHERE device=?',(k,))
 def setUp(self):
  single(); super().setUp(); every=board._receivers; mine=(self.w1,self.w2,self.s)   # not the computers of other tests in this process
  def ours(c,now): got,o=every(c,now); return [x for x in got if x['id'] in mine],o
  p=unittest.mock.patch.object(board,'_receivers',ours); p.start(); self.addCleanup(p.stop)
  with store.connect() as c: self.name={k:c.execute('SELECT label FROM tokens WHERE id=?',(k,)).fetchone()[0] for k in (self.w1,self.w2,self.s)}
 def test_computers_that_have_it_and_cannot_run_it_are_named(self):
  no=dict(models=[],unattended=False); a,b=sorted((self.name[self.w1],self.name[self.w2]),key=str.casefold); _agents(self.w1,copilot=no); _agents(self.w2,copilot=no); _agents(self.s,claude=['opus'])
  self.assertEqual(self.why(),f'copilot cannot run a task unattended on {a} and {b}')   # not "no computer has copilot"
  self.quiet(self.s); self.assertNotIn('listening',self.why())   # a computer without it is no reason
  self.quiet(self.w2); self.assertEqual(self.why(),'; '.join(sorted((f'copilot cannot run a task unattended on {self.name[self.w1]}',f'{self.name[self.w2]} is not listening'))))
  _agents(self.w1,copilot=['gpt-sol']); self.assertIn(f'copilot on {self.name[self.w1]} has no model like opus',self.why(model='opus'))
 def test_no_computer_has_it_is_said_only_then(self):
  _agents(self.w1,claude=['opus']); _agents(self.w2,codex=['gpt-sol']); _agents(self.s,claude=['opus']); self.assertEqual(self.why(),'no computer of yours has copilot')
 def test_a_waiting_task_says_it_too(self):
  store.board_settings_set(any_agent=False,review='off'); _agents(self.w1,copilot=dict(models=[],unattended=False)); _agents(self.w2,codex=['gpt-sol'])
  store.board_agent_set(board.ANY,'worker','copilot'); t=store.board_task_add('A page','',kind='task'); store.board_tick(); note=_t(t['id'])['note']
  self.assertIn('copilot cannot run a task unattended',note); self.assertNotIn('no computer',note); self.assertNotIn(self.name[self.w1],note)   # fair_queue.py reads the note's words: no names there
 def test_two_keys_of_one_computer_speak_as_one(self):
  got={'pc-1':{'not listening':False,'copilot cannot run a task unattended there':True}}
  with store.connect() as c: self.assertEqual(board._place_why(c,'copilot',got,False),'copilot cannot run a task unattended')
  with store.connect() as c: self.assertEqual(board._place_why(c,'copilot',{'k':{'needs 2 CPUs, 1 free on k (work running there)':True}},False),'needs 2 CPUs, 1 free on k (work running there)')
