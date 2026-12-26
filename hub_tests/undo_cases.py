"""Undo instead of "Are you sure?" (hub 1.214.0; hubstore/undo.py, static/js/undo.js, portal_tests/undo_test.js): the portal's delete of a
memory, a routine, a widget or a lesson offer keeps what it removes for an hour and answers with a value that undo_restore takes. The item is
gone everywhere at once and comes back exactly as it was; a restore never overwrites; a legal hold still refuses the delete; only who may
delete may undo; agents' deletes are as before; the audit trail has the delete and the undo."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, shutil, subprocess, time, unittest
import store
from hubstore import undo as un, lessons as _ls, widgets as wg
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['UndoStoreTests','UndoPeopleTests','UndoPageTests']

def _bin(token=None):
 with store.connect() as c:
  return [dict(r) for r in (c.execute('SELECT * FROM undo_bin WHERE token=? ORDER BY n',(token,)) if token else c.execute('SELECT * FROM undo_bin ORDER BY n'))]
def _empty():
 with store.connect() as c: c.execute('DELETE FROM undo_bin')
def _age(token,seconds):
 with store.connect() as c: c.execute('UPDATE undo_bin SET at=at-? WHERE token=?',(seconds,token))
def _mem(scope):
 """Every memory of a scope as the portal lists it (the catalog row, whole)."""
 return sorted((r for r in store.memory_catalog() if (r['hub_wide'] if scope=='*' else r['project_id']==scope)),key=lambda r:r['name'])
def _lessons_clean():
 with store.connect() as c: c.execute('DELETE FROM board_lessons')
def _widgets_clean():
 with store.connect() as c:
  for t in ('widget_defs','widget_layouts','widget_settings'): c.execute(f'DELETE FROM {t}')

class UndoStoreTests(unittest.TestCase):
 def setUp(self): single(); _empty(); self.t=tag(); self.addCleanup(_empty)
 def test_a_project_memory_goes_everywhere_at_once_and_comes_back_as_it_was(self):
  p=store.create_project('Undo mem '+self.t)['id']; n='build-'+self.t
  store.memory_save(p,n,'Run make test before a save'); store.memory_save(p,'other','Stays')
  self.assertEqual(len(store.memory_search(p,'make test')),1)   # an agent found it: used once
  store.memory_review(p,n)
  with store.connect() as c: c.execute('UPDATE memories SET updated=? WHERE project=? AND name=?',(1700000000.5,p,n))
  before=_mem(p); self.assertEqual([r['uses'] for r in before if r['name']==n],[1])
  got=store.memory_delete(p,n,author='web',undo=True)
  self.assertTrue(got['deleted']); self.assertTrue(got['undo'].startswith('memory-'))
  # gone for the portal, for agents, for every search and count
  self.assertEqual([r['name'] for r in _mem(p)],['other'])
  self.assertEqual([r['name'] for r in store.memory_search(p) if not r['hub_wide']],['other'])
  self.assertEqual(store.memory_search(p,'make test'),[])
  self.assertNotIn(n,json.dumps(store.brief_me(p,'make test')))
  self.assertNotIn(n,json.dumps(store.search_everything('make test')))
  self.assertNotIn(n,[r['name'] for r in store.memory_stale(p)['stale']])
  with self.assertRaisesRegex(ValueError,'not found'): store.memory_delete(p,n)
  with self.assertRaisesRegex(ValueError,'not found'): store.memory_review(p,n)
  [row]=_bin(got['undo']); self.assertEqual((row['kind'],row['label'],row['project'],row['who']),('memory',n,p,'web'))
  back=store.undo_restore(got['undo'])
  self.assertEqual((back['kind'],back['names'],back['count'],back['left'],back['restored']),('memory',[n],1,[],f'memory "{n}"'))
  self.assertEqual(_mem(p),before)   # text, date, how often it was found and when it was confirmed: all as they were
  self.assertEqual(_bin(got['undo']),[])
  with self.assertRaisesRegex(ValueError,'too late'): store.undo_restore(got['undo'])   # once
 def test_a_hub_wide_memory_keeps_its_author(self):
  key=store.tokens_create('Undo author '+self.t)['id']; n='pref-'+self.t
  store.memory_save('',n,'Prefers tabs',hub_wide=True,author=key)
  before=[r for r in store.memory_catalog() if r['name']==n]; self.assertEqual(before[0]['author'],'Undo author '+self.t)
  got=store.memory_delete('',n,hub_wide=True,author='web',undo=True)
  self.assertEqual(store.memory_search('',n),[])
  store.undo_restore(got['undo'])
  self.assertEqual([r for r in store.memory_catalog() if r['name']==n],before)
  store.memory_delete('',n,hub_wide=True)
 def test_a_delete_without_undo_and_an_agents_delete_are_as_before(self):
  p=store.create_project('Undo plain '+self.t)['id']; key=store.tokens_create('Undo agent '+self.t)['id']
  store.memory_save(p,'a','one'); store.memory_save(p,'b','two'); store.memory_save('','hw-'+self.t,'three',hub_wide=True)
  self.assertEqual(store.memory_delete(p,'a'),{'deleted':True})
  self.assertEqual(store.memory_delete(p,'b',author=key,undo=True),{'deleted':True})   # only the portal's own deletes are kept
  self.assertEqual(store.memory_delete('','hw-'+self.t,hub_wide=True,author=key,undo=True),{'deleted':True})
  self.assertEqual(_bin(),[])
  with self.assertRaisesRegex(ValueError,'true or false'): store.memory_delete(p,'a',undo='yes')
  for bad in ('',None,7,'x'*81,'memory-nope'):
   with self.assertRaises(ValueError,msg=bad): store.undo_restore(bad)
 def test_a_restore_never_overwrites(self):
  p=store.create_project('Undo clash '+self.t)['id']
  store.memory_save(p,'rule','The old text'); got=store.memory_delete(p,'rule',author='web',undo=True)
  store.memory_save(p,'rule','Saved again by an agent')
  with self.assertRaisesRegex(ValueError,'saved in that project again since'): store.undo_restore(got['undo'])
  self.assertEqual(store.memory_search(p,'rule')[0]['body'],'Saved again by an agent')
  self.assertEqual(len(_bin(got['undo'])),1)   # still kept: once the name is free again it comes back
  store.memory_delete(p,'rule'); store.undo_restore(got['undo'])
  self.assertEqual(store.memory_search(p,'rule')[0]['body'],'The old text')
  # hub-wide the same
  n='hw-'+self.t; store.memory_save('',n,'old',hub_wide=True); got=store.memory_delete('',n,hub_wide=True,author='web',undo=True)
  store.memory_save('',n,'new',hub_wide=True)
  with self.assertRaisesRegex(ValueError,'saved again since'): store.undo_restore(got['undo'])
  self.assertEqual(store.memory_search('',n)[0]['body'],'new'); store.memory_delete('',n,hub_wide=True)
 def test_the_bin_is_cleared_after_an_hour_and_with_its_project(self):
  p=store.create_project('Undo late '+self.t)['id']; q=store.create_project('Undo gone '+self.t)['id']
  store.memory_save(p,'a','one'); store.memory_save(q,'b','two')
  a=store.memory_delete(p,'a',author='web',undo=True)['undo']; b=store.memory_delete(q,'b',author='web',undo=True)['undo']
  self.assertEqual(store.undo_tick(),[]); self.assertEqual(len(_bin()),2)   # nothing is old yet
  _age(a,un.UNDO_KEEP+5)
  with self.assertRaisesRegex(ValueError,'too late'): store.undo_restore(a)
  self.assertEqual([r['name'] for r in _mem(p)],[]); store.undo_tick(); self.assertEqual(_bin(a),[]); self.assertEqual(len(_bin(b)),1)
  store.project_delete(q,confirm=q); self.assertEqual(_bin(b),[])   # a deleted project keeps nothing in the bin
  with self.assertRaisesRegex(ValueError,'too late'): store.undo_restore(b)
  # the background look clears old rows by itself (routines' look runs it)
  store.memory_save(p,'c','three'); c3=store.memory_delete(p,'c',author='web',undo=True)['undo']; _age(c3,un.UNDO_KEEP+5)
  self.assertIn(un.undo_tick,store.TICKS); store.routines_tick(); self.assertEqual(_bin(c3),[])
 def test_a_legal_hold_still_refuses_and_a_later_hold_keeps_a_copy(self):
  p=store.create_project('Undo hold '+self.t)['id']; store.memory_save(p,'kept','Covered'); store.memory_save(p,'early','Deleted before the hold')
  early=store.memory_delete(p,'early',author='web',undo=True)['undo']
  hold=store.legal_hold_place('project',p,'Matter '+self.t); ended=[]
  self.addCleanup(lambda: ended or store.legal_hold_end(hold['id'],'Test over'))
  with self.assertRaises(store.Held): store.memory_delete(p,'kept',author='web',undo=True)   # refused as before, and nothing reached the bin
  self.assertEqual([r['label'] for r in _bin()],['early']); self.assertEqual(len(store.memory_search(p,'Covered')),1)
  # the hold came after the delete: when the bin is cleared, what it held of the project is copied for the hold first
  _age(early,un.UNDO_KEEP+5); store.undo_tick()
  self.assertEqual(_bin(early),[])
  with store.connect() as c: copies=[dict(r) for r in c.execute("SELECT * FROM hold_copies WHERE tbl='undo_bin' AND project=?",(p,))]
  self.assertEqual(len(copies),1); self.assertIn('Deleted before the hold',copies[0]['row'])
  # a memory deleted before the hold can still be brought back while it is in the bin: a restore adds, it removes nothing
  store.legal_hold_end(hold['id'],'Done'); ended.append(1)
  store.memory_delete(p,'kept',author='web',undo=True)
 def test_a_routine_comes_back_with_its_runs_and_its_recipe(self):
  key=store.tokens_create('Undo routine '+self.t)['id']; p=store.create_project('Undo recipe '+self.t,'A project')['id']; save(p,{'app.py':'x=1\n'},'first')
  plain=store.routine_save(name='Nightly '+self.t,prompt='Check the logs',to=key,schedule='daily 02:00',tz='UTC')
  rec=store.routine_save(name='Status '+self.t,prompt='',to=key,schedule='every 6h',recipe=dict(kind='status',project=p))
  store.routine_run(plain['id'])   # one run in its list
  with store.connect() as c: recipe=dict(c.execute('SELECT * FROM recipes WHERE routine=?',(rec['id'],)).fetchone())
  def mine(): return [r for r in store.routines_list()['routines'] if r['id'] in (plain['id'],rec['id'])]
  before=mine(); runs=store.routine_runs(plain['id']); self.assertEqual(len(runs),1)
  self.addCleanup(lambda: [store.routine_delete(r['id']) for r in mine()])
  a=store.routine_delete(plain['id'],undo=True); b=store.routine_delete(rec['id'],undo=True)
  self.assertEqual((a['deleted'],a['name']),(True,'Nightly '+self.t)); self.assertNotEqual(a['undo'],b['undo'])   # each delete its own Undo
  self.assertEqual(mine(),[])
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM recipes WHERE routine=?',(rec['id'],)).fetchone())
  with self.assertRaisesRegex(ValueError,'No such routine'): store.routine_run(plain['id'])
  self.assertEqual(store.undo_restore(b['undo'])['names'],['Status '+self.t]); self.assertEqual(store.undo_restore(a['undo'])['restored'],f'routine "Nightly {self.t}"')
  self.assertEqual(mine(),before); self.assertEqual(store.routine_runs(plain['id']),runs)   # same id, schedule, next run, last run
  with store.connect() as c: self.assertEqual(dict(c.execute('SELECT * FROM recipes WHERE routine=?',(rec['id'],)).fetchone()),recipe)
  self.assertEqual(store.routine_delete(plain['id']),{'deleted':True})   # without undo: as before
 def test_a_widget_comes_back_where_it_was(self):
  _widgets_clean(); self.addCleanup(_widgets_clean)
  note=store.widget_save(dict(kind='note',title='Reminders',text='Water the plants',size='wide'),page='projects')
  links=store.widget_save(dict(kind='links',title='Docs',links=[{'label':'Docs','url':'https://example.com/docs'}]),page='projects')
  store.widget_layout_set('projects',dict(v=2,order=['right-now',note['id'],'approvals',links['id'],'agents-now'],size={note['id']:'wide'}))
  store.widget_layout_set('status',dict(order=['checks',note['id']]))
  before=store.widgets_get()
  with store.connect() as c: stored=[dict(r) for r in c.execute('SELECT * FROM widget_layouts ORDER BY page')]
  got=store.widget_delete(note['id'],undo=True)
  self.assertTrue(got['undo'].startswith('widget-')); self.assertEqual([w['id'] for w in got['widgets']],[links['id']])
  self.assertEqual(got['layouts']['projects']['order'],['right-now','approvals',links['id'],'agents-now'])
  self.assertEqual(store.undo_restore(got['undo'])['names'],['Reminders'])
  self.assertEqual(store.widgets_get(),before)   # same id, text, size, dates and place on both pages
  with store.connect() as c: self.assertEqual([dict(r) for r in c.execute('SELECT * FROM widget_layouts ORDER BY page')],stored)
  # the page was arranged again meanwhile (which drops the deleted widget from the stored layout): it goes back at its place in the order
  got=store.widget_delete(note['id'],undo=True)
  store.widget_layout_set('projects',dict(v=2,order=['approvals','right-now',links['id'],'agents-now']))
  store.undo_restore(got['undo'])
  lay=store.widgets_get()['layouts']
  self.assertEqual(lay['projects']['order'],['approvals',note['id'],'right-now',links['id'],'agents-now']); self.assertEqual(lay['projects']['size'],{note['id']:'wide'})
  self.assertEqual(lay['status']['order'],['checks',note['id']])
  self.assertNotIn('undo',store.widget_delete(links['id']))   # without undo: as before
 def test_a_dropped_lesson_waits_again(self):
  _lessons_clean(); self.addCleanup(_lessons_clean)
  p=store.create_project('Undo lesson '+self.t)['id']; now=time.time()
  with store.connect() as c:
   for i,name in (('ls_a'+self.t,'Lesson: check empty lists'),('ls_b'+self.t,'Lesson: name the units')):
    c.execute("INSERT INTO board_lessons(id,project,source,title,notes,name,text,target,words,seen,examples,state,at,last) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
     (i,p,'review','A task','FIX: something',name,'Do it right.','memory','',2,'[]','offered',now,now))
  a,b='ls_a'+self.t,'ls_b'+self.t
  def offered(): return sorted(o['id'] for o in store.board_lessons()['lessons'])
  before=[o for o in store.board_lessons()['lessons'] if o['id']==a]
  got=store.board_lesson_decline(a,undo=True); self.assertEqual(got['state'],'declined'); self.assertTrue(got['undo'].startswith('lesson-'))
  self.assertEqual(offered(),[b]); self.assertEqual(store.board_lessons()['counts']['declined'],1)
  self.assertEqual(store.undo_restore(got['undo'])['restored'],'lesson "Lesson: check empty lists"')
  self.assertEqual(offered(),[a,b]); self.assertEqual([o for o in store.board_lessons()['lessons'] if o['id']==a],before)
  self.assertNotIn('undo',store.board_lesson_decline(b))   # without undo: as before, and it stays dropped
  # decided again meanwhile: the Undo of the first drop no longer applies
  got=store.board_lesson_decline(a,undo=True)
  with store.connect() as c: c.execute("UPDATE board_lessons SET state='offered',decided=NULL WHERE id=?",(a,))
  store.board_lesson_decline(a)
  with self.assertRaisesRegex(ValueError,'decided again since'): store.undo_restore(got['undo'])
  self.assertEqual(offered(),[])
 def test_the_operations_are_registered_and_recorded(self):
  from hubweb.operations import ADMIN, OPS, UNAUDITED
  from hubweb.sso_ops import PERSON, PERSON_READS
  from hubweb import audit_web
  from hubstore import admins as adm
  self.assertIs(ADMIN['undo_restore'],store.undo_restore); self.assertNotIn('undo_restore',OPS); self.assertNotIn('undo_restore',UNAUDITED)
  self.assertIn('me_undo_restore',PERSON); self.assertNotIn('me_undo_restore',PERSON_READS)
  self.assertEqual(audit_web.kind_of('undo_restore'),'change'); self.assertEqual(audit_web.kind_of('me_undo_restore'),'change')
  for role in ('auditor','people','security','owner'): self.assertTrue(adm.admin_may(role,'undo_restore'),role)   # the store decides whose it is
  self.assertIn('undo_restore',adm.ADMIN_ACTOR_OPS)
  self.assertIn('hubstore.undo',[m.__name__ for m in store.MODULES])
  self.assertLess([m.__name__ for m in store.MODULES].index('hubstore.undo'),[m.__name__ for m in store.MODULES].index('hubstore.memory'))
  self.assertEqual(set(un.UNDO_KINDS),{'memory','routine','widget','widget_page','lesson','event_rule','task_template','again','bring_in','suggestion','plan','ready_mark','project_copy','person_task','quick_note','my_words'})
  target,project,_,_,detail=audit_web.summary('undo_restore',{'id':'memory-ab'},dict(id='memory-ab',kind='memory',names=['x'],count=1,left=[],restored='memory "x"'))
  self.assertEqual((target,detail['restored']),('memory-ab','memory "x"'))   # the trail names what came back
  _,project,_,_,detail=audit_web.summary('memory_delete',{'project_id':'p1','name':'x','undo':True},{'deleted':True,'undo':'memory-ab'})
  self.assertEqual((project,detail['name'],detail['result_undo']),('p1','x','memory-ab'))   # and ties the delete to its undo

class UndoPeopleTests(AdminBase):
 """A hub for more than one person: only who may delete may undo, and the audit trail shows both."""
 def setUp(self): super().setUp(); _empty(); _widgets_clean(); self.addCleanup(_empty); self.addCleanup(_widgets_clean)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_memories_and_routines_are_the_owners_to_bring_back(self):
  own,own_u=self.make_admin('uo-'+self.t,'owner'); sec,sec_u=self.make_admin('us-'+self.t,'security'); aud,_=self.make_admin('ua-'+self.t,'auditor'); plain=self.session('up-'+self.t)
  n='team-rule-'+self.t; self.admin('memory_save',project_id=self.p,name=n,body='Use the staging server first')
  got=self.admin('memory_delete',project_id=self.p,name=n,undo=True); token=got['undo']
  for who in (sec,aud):   # a narrower admin may call it, and the store refuses what is not theirs
   r=self.me(who,'undo_restore',id=token); self.assertEqual(r.status_code,403,r.text); self.assertIn('Only an owner',r.json()['error'])
  self.assertEqual(self.me(plain,'undo_restore',id=token).status_code,400)   # not a person's operation at all
  self.assertEqual(self.me(plain,'me_undo_restore',id=token).status_code,403)   # and their own page brings back only their own widgets
  self.assertEqual(store.memory_search(self.p,n),[]); self.assertEqual(len(_bin(token)),1)
  back=self.ok(self.me(own,'undo_restore',id=token)); self.assertEqual(back['names'],[n])   # a co-owner undoes the hub account's delete
  self.assertEqual(store.memory_search(self.p,n)[0]['body'],'Use the staging server first')
  # a co-owner's own delete, and the hub account's undo of it
  got=self.ok(self.me(own,'memory_delete',project_id=self.p,name=n,undo=True))
  self.assertEqual(self.admin('undo_restore',id=got['undo'])['count'],1)
  # the audit trail has the delete and the undo, with what came back; the older log names the admin
  deletes=[e for e in self.trail('memory_delete','ok') if e.get('target')==self.p or e.get('project')==self.p]
  self.assertEqual(len(deletes),2); self.assertTrue(all(e['detail'].get('name')==n and e['detail'].get('result_undo','').startswith('memory-') for e in deletes),deletes)
  undos=self.trail('undo_restore','ok'); self.assertEqual(len([e for e in undos if e['detail'].get('restored')==f'memory "{n}"']),2,undos)
  self.assertEqual(len([e for e in self.trail('undo_restore','refused') if e['target']==token]),2)   # the two narrower admins
  log=[r for r in store.audit_list() if r['operation']=='undo_restore']; self.assertTrue(any('co-owner' in r['actor'] for r in log),log); self.assertTrue(any(r['actor']=='web' for r in log),log)
  # a routine: owners only, the same way
  r=self.admin('routine_save',name='Team routine '+self.t,prompt='Say hi',schedule='')
  got=self.admin('routine_delete',id=r['id'],undo=True)
  self.assertEqual(self.me(sec,'routine_delete',id=r['id']).status_code,403)
  self.assertEqual(self.me(sec,'undo_restore',id=got['undo']).status_code,403)
  self.ok(self.me(own,'undo_restore',id=got['undo'])); self.admin('routine_delete',id=r['id'])
 def test_a_widget_is_its_makers_alone(self):
  a=self.session('wa-'+self.t); b=self.session('wb-'+self.t); sec,sec_u=self.make_admin('ws-'+self.t,'security')
  mine=self.ok(self.me(a,'me_widget_save',spec=dict(kind='note',title='Mine',text='hello'),page='me'))
  before=self.ok(self.me(a,'me_widgets_get'))
  got=self.ok(self.me(a,'me_widget_delete',id=mine['id'],undo=True)); token=got['undo']
  self.assertEqual(got['widgets'],[])
  self.assertEqual(self.me(b,'me_undo_restore',id=token).status_code,403)        # another person
  self.assertEqual(self.me(sec,'undo_restore',id=token).status_code,403)         # an admin in the portal
  r=self.http.post('/api/rpc',json=dict(op='undo_restore',args=dict(id=token)),headers=self.web); self.assertEqual(r.status_code,403,r.text)   # even the hub's own account: it is theirs
  self.assertEqual(self.ok(self.me(a,'me_undo_restore',id=token))['names'],['Mine'])
  self.assertEqual(self.ok(self.me(a,'me_widgets_get')),before)
  self.assertEqual(self.me(a,'me_undo_restore',id=token).status_code,400)        # once
  # a hub admin's own widget in the portal: theirs to delete and to bring back
  w=self.ok(self.me(sec,'widget_save',spec=dict(kind='note',title='Sec note',text='x'),page='projects'))
  got=self.ok(self.me(sec,'widget_delete',id=w['id'],undo=True))
  r=self.http.post('/api/rpc',json=dict(op='undo_restore',args=dict(id=got['undo'])),headers=self.web); self.assertEqual(r.status_code,403)
  self.assertEqual(self.ok(self.me(sec,'undo_restore',id=got['undo']))['restored'],'widget "Sec note"')
  mine=lambda outcome:[e for e in self.trail('me_undo_restore',outcome) if e['target']==token]
  self.assertEqual((len(mine('ok')),len(mine('refused')),len(mine('failed'))),(1,1,1))   # theirs, the other person's try, the second try
 def test_a_shared_widget_goes_back_on_the_hub_wide_layout_and_lock(self):
  w=self.admin('widget_save',spec=dict(kind='note',title='Shared note',text='for all'),page='projects')
  self.admin('widget_share',id=w['id'],shared=True)
  self.admin('widgets_hub_set',page='projects',layout=dict(order=['right-now',w['id'],'approvals','agents-now'],size={w['id']:'wide'}),locked=[w['id']])
  before=self.admin('widgets_get')
  got=self.admin('widget_delete',id=w['id'],undo=True)
  s=got['settings']; self.assertEqual(s['locked'],[]); self.assertNotIn(w['id'],s['default_layouts']['projects']['order'])
  self.admin('undo_restore',id=got['undo'])
  self.assertEqual(self.admin('widgets_get'),before)   # shared, locked and at its place for everyone again

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class UndoPageTests(unittest.TestCase):
 def test_the_portal_logic(self):
  """portal_tests/undo_test.js: the message with Undo, one per delete, and the four screens; then no shared script calls a wrapped script's name."""
  for name in ('undo_test.js','private_names_test.js'):
   with self.subTest(test=name):
    r=subprocess.run(['node',str(ROOT/'portal_tests'/name)],capture_output=True,text=True,timeout=120)
    self.assertEqual(r.returncode,0,r.stdout+r.stderr)
 def test_the_scripts_and_notes_are_in_place(self):
  html=(ROOT/'static'/'index.html').read_text(encoding='utf-8')
  self.assertEqual(html.count('<script src="static/js/undo.js" defer></script>'),1)
  self.assertLess(html.index('static/js/base.js'),html.index('static/js/undo.js')); self.assertLess(html.index('static/js/undo.js'),html.index('static/js/memories.js'))
  for f in ('docs/releases/1.214.0.md','docs/pending/undo-1.214.0-2026-12-21.md'): self.assertTrue((ROOT/f).is_file(),f)
