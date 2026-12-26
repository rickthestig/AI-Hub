"""The lessons loop (hub 1.119.0, hubstore/lessons.py, docs/lessons.md): a review's FIX, your own fix and (when ticked) a failed try become an
offer to keep a lesson as a memory or in a skill; alike fixes join one offer; nothing is saved until a person keeps it, unless the auto setting
says so; kept lessons are named in the project's board prompts; Approvals lists the offers (kind lesson)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, unittest
import store
from hubstore import lessons as _ls
from hubweb import operations
from hubweb import portal_login
from hubstore import admins as _admins
from hub_tests.board_cases import _Base, _answer, _task, _t
__all__=['LessonsLoopTests','LessonsWiringTests']
SECRET='ghp_aB3kL9mN2pQ7rS5tV8wX1yZ4cD6fG0hJ2kL4'  # aihub:allow-secret (made-up test value)

def _clear():
 with store.connect() as c:
  c.execute('DELETE FROM board_lessons'); c.execute('DELETE FROM meta WHERE key=?',(_ls.LS_META,))
def _at_once():   # these tests are about offers that a review makes at once, as the setting was before 1.263.0 (agent_rules_cases.py has the rest)
 with store.connect() as c: c.execute('INSERT INTO meta(key,value) VALUES(?,?)',(_ls.LS_META,json.dumps(dict(min_seen=1))))

class LessonsLoopTests(_Base):
 def setUp(self):
  super().setUp(); _clear(); _at_once(); self.addCleanup(_clear)
  self.roster(); store.board_settings_set(max_fixes=3)
  self.p=store.create_project('Lessons '+self.t,'')['id']
 def fix_once(self,title,fix,first='Did it.',keep=False):
  """A task in the project whose review asks for `fix`; returns the task id."""
  t=store.board_task_add(title,'Some detail.',project_id=self.p,kind='task')['id']
  store.board_tick(); _answer(self.w1,first)
  store.board_tick(); _answer(self.w2,'FIX: '+fix)
  store.board_tick()
  if not keep:   # out of the way, so the next task is the workers' only one
   store.board_task_set(t,status='cancelled'); store.board_tick()
  return t
 def offers(self,**kw): return store.board_lessons(**kw)['lessons']

 def test_a_review_fix_is_offered_and_nothing_is_saved_until_a_person_keeps_it(self):
  t=self.fix_once('Add the export page','the export page never checks for an empty list before it draws the table')
  got=self.offers(); self.assertEqual(len(got),1); o=got[0]
  self.assertEqual((o['project'],o['task'],o['source'],o['target'],o['seen'],o['state']),(self.p,t,'review','memory',1,'offered'))
  self.assertTrue(o['name'].startswith('Lesson: ')); self.assertIn('empty list',o['text']); self.assertIn('Add the export page',o['text'])
  self.assertEqual(store.memory_search(self.p,'empty list'),[])   # no memory yet
  inbox=[i for i in store.approvals_inbox()['waiting'] if i['kind']=='lesson']
  self.assertEqual([i['id'] for i in inbox],['lesson:'+o['id']])
  self.assertEqual(store.board_lessons()['counts']['offered'],1)
 def test_alike_fixes_join_one_offer_and_others_make_their_own(self):
  self.fix_once('Page one','the export page never checks for an empty list before it draws the table')
  self.fix_once('Page two','again the export page never checks for an empty list before drawing the table')
  self.fix_once('Login form','password field is missing its label for screen readers')
  got=sorted(self.offers(),key=lambda o:-o['seen'])
  self.assertEqual([o['seen'] for o in got],[2,1]); self.assertEqual(len(got[0]['examples']),2)
 def test_keeping_an_edited_lesson_saves_a_memory_and_later_prompts_name_it(self):
  t=self.fix_once('Add the export page','the export page never checks for an empty list',keep=True)
  o=self.offers()[0]
  kept=store.board_lesson_accept(o['id'],name='Empty lists',text='Check for an empty list before drawing any table.')
  self.assertEqual((kept['state'],kept['target'],kept['name']),('accepted','memory','Empty lists'))
  mem=[m for m in store.memory_search(self.p,'Empty lists') if not m['hub_wide']]
  self.assertEqual(mem[0]['body'],'Check for an empty list before drawing any table.')
  self.assertIn('Lesson kept by',' '.join(e['text'] for e in _t(t)['events']))
  store.board_task_set(t,status='cancelled'); store.board_tick()
  with self.assertRaises(ValueError): store.board_lesson_accept(o['id'])   # decided already
  store.board_task_add('Another page','',project_id=self.p,kind='task'); store.board_tick()
  _,prompt,_,_=_task(self.w1)
  self.assertIn('Lessons a person kept',prompt); self.assertIn('Check for an empty list before drawing any table.',prompt)
  store.memory_delete(self.p,'Empty lists')   # a deleted memory no longer counts
  with store.connect() as c: self.assertEqual(_ls.lesson_lines(c,self.p),[])
  store.board_lessons_set(in_prompts=False)
 def test_a_fix_like_a_kept_lesson_counts_as_seen_again(self):
  self.fix_once('One','the export page never checks for an empty list'); o=self.offers()[0]; store.board_lesson_accept(o['id'])
  self.fix_once('Two','export page never checks for an empty list again')
  self.assertEqual(self.offers(),[])
  kept=store.board_lessons(state='accepted')['lessons'][0]; self.assertEqual(kept['again'],1)
 def test_a_dropped_lesson_stays_dropped(self):
  self.fix_once('One','the export page never checks for an empty list'); o=self.offers()[0]
  self.assertEqual(store.board_lesson_decline(o['id'])['state'],'declined')
  self.fix_once('Two','export page never checks for an empty list')
  self.assertEqual(self.offers(),[]); self.assertEqual(store.board_lessons(state='declined')['lessons'][0]['seen'],2)
  self.assertEqual(store.memory_search(self.p,'empty list'),[])
 def test_keeping_one_in_a_skill_adds_a_lessons_section_as_a_new_version(self):
  name='lessons-skill-'+self.t
  store.skill_publish(name,{'SKILL.md':f'---\nname: {name}\ndescription: Export pages.\n---\n# Export\n\nDo it well.\n'},author='web')
  self.fix_once('One','the export page never checks for an empty list'); o=self.offers()[0]
  kept=store.board_lesson_accept(o['id'],target='skill',skill=name,text='Check for an empty list first.')
  self.assertIn(f'skill {name} version 2',kept['result'])
  md=store.skill_get(name)['skill_md']; self.assertIn(_ls.LS_SECTION,md); self.assertIn('- Check for an empty list first.',md); self.assertIn('Do it well.',md)
 def test_approvals_keeps_one_as_suggested_or_drops_it(self):
  self.fix_once('One','the export page never checks for an empty list')
  self.fix_once('Two','password field is missing its label for screen readers')
  a,b=sorted(self.offers(),key=lambda o:o['title'])
  done=store.approval_approve('lesson:'+a['id']); self.assertEqual((done['decision'],done['state']),('approved','accepted'))
  self.assertTrue(store.memory_search(self.p,a['name']))
  self.assertEqual(store.approval_decline('lesson:'+b['id'])['decision'],'declined')
  self.assertEqual([i for i in store.approvals_inbox()['waiting'] if i['kind']=='lesson'],[])
 def test_auto_keeps_project_memories_by_themselves_only_when_set(self):
  self.fix_once('One','the export page never checks for an empty list')
  store.board_tick(); self.assertEqual(len(self.offers()),1)   # off by default: it waits
  store.board_lessons_set(auto='project_memories')
  store.board_task_add('Keep the board busy','',project_id=self.p,kind='task'); store.board_tick()
  self.assertEqual(self.offers(),[]); kept=store.board_lessons(state='accepted')['lessons'][0]
  self.assertIn('lessons kept by themselves',kept['decided_by']); self.assertTrue(store.memory_search(self.p,kept['name']))
 def test_sources_min_seen_off_and_redaction(self):
  store.board_lessons_set(on=False); self.fix_once('One','the export page never checks for an empty list'); self.assertEqual(self.offers(),[])
  store.board_lessons_set(on=True,min_seen=2)
  self.fix_once('Two','the token '+SECRET+' was written into the log file')
  self.assertEqual(self.offers(),[]); self.assertEqual(store.board_lessons()['counts']['gathering'],1)
  with store.connect() as c: row=c.execute('SELECT notes,text FROM board_lessons').fetchone()
  self.assertNotIn(SECRET,row['notes']+row['text'])
  store.board_lessons_set(min_seen=1,review=False,owner=True)
  t=self.fix_once('Three','something entirely different about the colour scheme')
  self.assertEqual(len(self.offers()),1)   # only the earlier one, now shown
  with self.assertRaises(ValueError): store.board_lessons_set(auto='always')
  with self.assertRaises(ValueError): store.board_lessons_set(min_seen=9)
  s=store.board_lessons()['settings']; self.assertEqual((s['failure'],s['auto']),(False,'off'))
 def test_your_own_fix_is_offered_too(self):
  store.board_settings_set(max_fixes=0)
  t=store.board_task_add('Design the plugin system','',project_id=self.p,size='big',kind='task')['id']
  store.board_tick(); _answer(self.s,'A design.')
  store.board_tick(); _answer(self.w1,'FIX: no error handling in the loader')
  store.board_tick(); store.board_lessons_set(review=False)
  store.board_task_fix(t,'Always add error handling around plugin loading')
  self.assertEqual(sorted(o['source'] for o in self.offers()),['owner','review'])
  self.assertIn('error handling around plugin loading',[o for o in self.offers() if o['source']=='owner'][0]['text'])

class LessonsWiringTests(unittest.TestCase):
 def test_portal_only_reading_for_auditors_and_a_fresh_sign_in_for_settings(self):
  for op in ('board_lessons','board_lessons_set','board_lesson_accept','board_lesson_decline'):
   self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.DEVICE)
  self.assertIn('board_lessons',operations.UNAUDITED); self.assertNotIn('board_lesson_accept',operations.UNAUDITED)
  self.assertIn('board_lessons_set',portal_login.STEPUP)
  self.assertIn('board_lessons',_admins.ROLE_OPS['auditor']); self.assertNotIn('board_lesson_accept',_admins.ROLE_OPS['security'])
  from hubstore.approvals import KINDS
  self.assertIn('lesson',KINDS)
  from hubstore.notify import NT_EVENTS, NT_OPT_IN
  self.assertIn('lessons',NT_EVENTS); self.assertIn('lessons',NT_OPT_IN)
