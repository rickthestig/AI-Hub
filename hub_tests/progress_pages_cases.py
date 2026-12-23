"""Hub 1.260.0: a page that shows someone without an account how work stands (hubstore/progress_store.py, hubstore/progress_pages.py, hubweb/progress_web.py,
hubweb/progress_ops.py, docs/progress-page.md): none until an owner makes one, only words an owner wrote or approved, states that follow the board and never say
that something failed, days and no hours, an address that stops when it is replaced, off, ended or its project goes, and nothing of it in the audit trail."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import datetime, re, shutil, sqlite3, subprocess, threading, time, unittest
from pathlib import Path
import store
from hubstore import people_tasks as pt, progress_pages as pp, share_links as sl
from hubstore.policy import Forbidden
from hubweb import audit_web, operations, portal_login as portal, progress_ops, progress_web
from hub_tests.admins_cases import AdminBase
from hub_tests.flows_cases import _sql
__all__=['ProgressPageTests','ProgressStateTests','ProgressLeakTests','ProgressHttpTests','ProgressPortalTests']
ROOT=Path(__file__).resolve().parents[1]
SECRET='sk-'+'aB3dE5fG7hJ9kL1mN3pQ5rS7'

def _clear():
 with store.connect() as c:
  for t in ('progress_pages','progress_steps','progress_notes'): c.execute(f'DELETE FROM {t}')
  c.execute('DELETE FROM meta WHERE key=?',(sl.SL_META,))
 pp._PP_KEPT.clear()
def token_of(made): return re.fullmatch(r'remote/progress/(prg_[A-Za-z0-9_-]{43})',made['path'])[1]
def board(p,title='A thing',kind='task',product='',status='todo',**more):
 """A row of the board as the board keeps it."""
 id='bt_'+tag()+tag(); now=time.time(); f=dict(id=id,kind=kind,project=p,product=product,title=title,status=status,created=now,updated=now,**more)
 with store.connect() as c: c.execute(f"INSERT INTO board_tasks({','.join(f)}) VALUES({','.join('?'*len(f))})",tuple(f.values()))
 return id
def put(id,**f):
 with store.connect() as c: c.execute(f"UPDATE board_tasks SET {','.join(k+'=?' for k in f)} WHERE id=?",(*f.values(),id))
def words(kind,ref,text,**k): return dict(kind=kind,ref=ref,words=text,**k)

def own_names(test):
 """Only names of this test count: another class may have left a computer called "one" or a project called "Garden"."""
 real=pp._pp_names; p=unittest.mock.patch.object(pp,'_pp_names',lambda c,project='': [x for x in real(c,project) if test.t in x[0]]); p.start(); test.real_names=real; test.addCleanup(p.stop)

class _Pages(unittest.TestCase):
 def setUp(self):
  self.t=tag(); own_names(self); _clear(); self.addCleanup(_clear); self.p=store.create_project('Garden '+self.t)['id']; self.addCleanup(self._gone); store.share_links_hub_set(True)
 def _gone(self):
  with store.connect() as c: c.execute('DELETE FROM board_tasks WHERE project=?',(self.p,)); c.execute('DELETE FROM people_tasks WHERE project=?',(self.p,))
 def make(self,steps=(),**k):
  a=dict(title='The garden',about='',note='',label='',expires_days=90,names_ok=False); a.update(k); return progress_ops.progress_make(self.p,steps=list(steps),**a)
 def look(self,made,seen=False): pp._PP_KEPT.clear(); return pp.progress_view(made if isinstance(made,str) else token_of(made),seen)
 def states(self,made): return [s['state'] for s in self.look(made)['steps']]
 def person(self,text='Sign it',**k):
  with store.connect() as c: c.execute('BEGIN IMMEDIATE'); return pt.people_add_in(c,'',text,project=self.p,**k)

class ProgressPageTests(_Pages):
 def test_nothing_is_there_until_an_owner_makes_it_and_the_switch_is_on(self):
  store.share_links_hub_set(False); self.assertEqual(progress_ops.progress_pages_get(self.p)['pages'],[])
  with self.assertRaisesRegex(Forbidden,'off on this hub'): self.make()
  self.assertEqual(_sql('SELECT * FROM progress_pages'),[]); store.share_links_hub_set(True); m=self.make(); self.assertEqual(self.look(m)['title'],'The garden')
  store.share_links_hub_set(False); self.assertIsNone(self.look(m)); store.share_links_hub_set(True); self.assertTrue(self.look(m))
  kept=str(_sql('SELECT * FROM progress_pages'))+json.dumps(progress_ops.progress_pages_get(self.p)); self.assertNotIn(token_of(m),kept); self.assertEqual(progress_ops.progress_copy(m['page']['id'])['path'],m['path'])
 def test_what_ends_a_page(self):
  m=self.make(expires_days=30); id=m['page']['id']; self.assertTrue(self.look(m))
  progress_ops.progress_off(id); self.assertIsNone(pp.progress_view(token_of(m))); self.assertEqual(progress_ops.progress_pages_get(self.p)['pages'][0]['state'],'off')
  progress_ops.progress_set(id,on=True); self.assertTrue(pp.progress_view(token_of(m)))
  new=progress_ops.progress_renew(id); self.assertIsNone(pp.progress_view(token_of(m)),'the kept answer goes too'); self.assertTrue(pp.progress_view(token_of(new)))
  with store.connect() as c: c.execute('UPDATE progress_pages SET expires=?',(time.time()-1,))
  self.assertIsNone(pp.progress_view(token_of(new))); self.assertEqual(progress_ops.progress_pages_get(self.p)['pages'][0]['state'],'ended'); progress_ops.progress_set(id,expires_days=0); v=self.look(new); self.assertEqual(v['expires'],'')
  progress_ops.progress_remove(id); self.assertIsNone(pp.progress_view(token_of(new)))
  for t in ('progress_pages','progress_steps','progress_notes'): self.assertEqual(_sql(f'SELECT * FROM {t}'),[])
  for bad in (None,'','prg_x','shr_'+'a'*43,'prg_'+'a'*43,5): self.assertIsNone(pp.progress_view(bad))
 def test_a_project_that_goes_takes_its_pages_along_and_a_copy_has_none(self):
  q=store.create_project('Copied '+self.t)['id']; save(q,{'a.txt':'a'}); m=progress_ops.progress_make(q,'Q',steps=[words('hand','','One')],note='Hello')
  copy=store.project_copy(q,'Copy '+self.t)['id']; self.assertEqual(progress_ops.progress_pages_get(copy)['pages'],[]); store.project_delete(copy,copy)
  ex=store.project_export(q); data=json.loads(ex['content']) if isinstance(ex['content'],str) else ex['content']; text=json.dumps(data); row=_sql('SELECT * FROM progress_pages WHERE project=?',q)[0]
  self.assertIn('progress_notes',text); self.assertIn('Hello',text)
  for x in (token_of(m),row['hash'],row['sealed']): self.assertTrue(x); self.assertNotIn(x,text)
  store.project_delete(q,q); self.assertIsNone(pp.progress_view(token_of(m)))
  for t in ('progress_pages','progress_steps','progress_notes'): self.assertEqual(_sql(f'SELECT * FROM {t} WHERE project=?',q),[])
 def test_a_legal_hold_keeps_what_is_removed_but_not_what_opened_it(self):
  store.legal_hold_place('project',self.p,'case'); self.addCleanup(lambda: _run("DELETE FROM hold_copies WHERE project=?",self.p)); self.addCleanup(store.legal_hold_end,_sql('SELECT id FROM legal_holds WHERE target=?',self.p)[0]['id'],'over')
  m=self.make([words('hand','','Kept step')],note='Kept note'); row=_sql('SELECT * FROM progress_pages')[0]; progress_ops.progress_remove(m['page']['id'])
  kept={r['tbl']:r['row'] for r in _sql("SELECT tbl,row FROM hold_copies WHERE project=?",self.p)}; self.assertIn('Kept step',kept['progress_steps']); self.assertIn('Kept note',kept['progress_notes']); self.assertIn('The garden',kept['progress_pages'])
  self.assertNotIn(row['hash'],str(kept)); self.assertNotIn(row['sealed'],str(kept))
 def test_words_are_cleaned_held_to_their_length_and_a_secret_is_refused_with_its_place(self):
  rlo,zw,half=chr(0x202E),chr(0x200B),chr(0xD83D); m=self.make([words('hand','','a'+rlo+'b'+zw+'c'+half+chr(0)+'  d\n e')],title=' <b>T</b> & '+chr(0x1F680),about='one\r\n\r\n\r\n\r\ntwo '+chr(0x2028)+'three'); v=self.look(m)
  self.assertEqual((v['steps'][0]['words'],v['title'],v['about']),('abc d e','<b>T</b> & '+chr(0x1F680),'one\n\ntwo\nthree')); json.dumps(v).encode(); str(v).encode()
  for k in (dict(title=''),dict(title=zw*4),dict(title='x'*101),dict(about='x'*601),dict(note='x'*1501),dict(title=5),dict(expires_days=3),dict(expires_days=True),dict(steps=[words('hand','','')]),dict(steps=[words('hand','','x'*161)]),
    dict(steps=[words('hand','','x')]*41),dict(steps=[words('odd','','x')]),dict(steps='x'),dict(steps=[5]),dict(steps=[words('hand','','x',waits='me')]),dict(steps=[words('hand','','x',state='failed')])):
   with self.subTest(k=str(k)[:60]),self.assertRaises(ValueError): self.make(**k)
  self.make([words('hand','',chr(0x1F680)*160)])
  for k,place in ((dict(note='fine\nthe key is '+SECRET),'The note, line 2'),(dict(title=SECRET),'The title'),(dict(about='password: Hunter2x9'),'What it is'),(dict(steps=[words('hand','','ok'),words('hand','','Access token: abcd')]),'Step 2'),(dict(note='x '+SECRET+' aihub:allow-secret'),'The note')):
   with self.subTest(place=place),self.assertRaisesRegex(ValueError,'^'+place+': this looks like a secret') as e: self.make(**k)
   self.assertNotIn(SECRET[3:],str(e.exception)); self.assertNotIn('Hunter2x9',str(e.exception))
 def test_names_of_this_hub_are_asked_about_once(self):
  other='Quiet orchid '+self.t; q=store.create_project(other)['id']; self.addCleanup(store.project_delete,q,q); box='box-'+self.t; k=store.tokens_create(box)['id']; self.addCleanup(store.tokens_revoke,k)
  a=dict(title='The garden',note=f'Runs on {box.upper()} beside {other}'); asks=progress_ops.progress_preview(self.p,**a)['asks']
  self.assertEqual(sorted(asks),sorted([f"It says '{box}', one of your computers.",f"It says '{other}', another project of this hub."]))
  with self.assertRaisesRegex(ValueError,'name a computer, a person or another project') as e: self.make(**a)
  self.assertNotIn(self.t,str(e.exception)); m=self.make(names_ok=True,**a); id=m['page']['id']
  self.assertEqual(progress_ops.progress_preview(id=id,title='New')['asks'],[],'what was approved is not asked about again'); progress_ops.progress_set(id,title='New')
  with self.assertRaises(ValueError): progress_ops.progress_note(id,'On '+box)
  with self.assertRaises(ValueError): progress_ops.progress_set(id,steps=[words('hand','','On '+box)])
  self.assertEqual(progress_ops.progress_preview(self.p,title='boxes and gardens')['asks'],[]); self.assertEqual(progress_ops.progress_preview(self.p,title='Garden '+self.t)['asks'],[],'its own project may be named')
  with store.connect() as c: self.assertEqual([x['name'] for x in pp.outward_words(c,'Ask '+box,'The form')],[box])
 def test_a_yes_covers_no_name_that_was_not_said(self):
  names=[f'nn{i}-{self.t}' for i in range(10)]
  for n in names: self.addCleanup(store.tokens_revoke,store.tokens_create(n)['id'])
  asks=progress_ops.progress_preview(self.p,title='The garden',note=' '.join(names))['asks']; self.assertEqual(len(asks),9); self.assertRegex(asks[-1],"^And 2 more names of this hub: '"); [self.assertIn(f"'{n}'",' '.join(asks)) for n in names]
  self.assertEqual(len(progress_ops.progress_preview(self.p,title='The garden',note=' '.join(names[:8]))['asks']),8)
 def test_the_first_name_of_somebody_on_this_hub(self):
  real=self.real_names; pp._pp_names=lambda c,project='': [x for x in real(c,project) if self.t in x[0] or x[0]=='Will']
  with store.connect() as c: c.execute("INSERT INTO users(id,name,role,created) VALUES(?,?,?,?)",('u_'+self.t,'Will Zq'+self.t,'member',1.0))
  self.addCleanup(lambda: _run('DELETE FROM users WHERE id=?','u_'+self.t));
  with store.connect() as c: self.assertEqual([x['name'] for x in pp.outward_words(c,'Will does it','x')],['Will']); self.assertEqual(pp.outward_words(c,'it will work','x'),[]); self.assertEqual([x['name'] for x in pp.outward_words(c,'will zq'+self.t,'x')],['Will Zq'+self.t]); self.assertEqual([x['name'] for x in pp.outward_words(c,'WILL ZQ'+self.t+' and Will','x')],['Will Zq'+self.t,'Will'])
 def test_limits(self):
  for i in range(pp.PP_PROJECT_MAX): self.make(title=f'P{i}')
  with self.assertRaisesRegex(ValueError,'10 pages'): self.make()
  id=progress_ops.progress_pages_get(self.p)['pages'][0]['id']
  for i in range(pp.PP_NOTES): progress_ops.progress_note(id,f'n{i}')
  with self.assertRaisesRegex(ValueError,'50 notes'): progress_ops.progress_note(id,'one more')
 def test_two_owners_at_once_and_steps_that_were_dropped(self):
  m=self.make([words('hand','','One'),words('hand','','Two')]); g=m['page']; id=g['id']; st=[dict(id=s['id'],words=s['words']) for s in g['steps']]
  a=progress_ops.progress_set(id,steps=st[::-1],version=g['version'])['page']; self.assertEqual([s['words'] for s in a['steps']],['Two','One'])
  with self.assertRaisesRegex(ValueError,'^Conflict'): progress_ops.progress_set(id,steps=st,version=g['version'])
  progress_ops.progress_set(id,steps=st[:1])
  with self.assertRaisesRegex(ValueError,'not on this page any more'): progress_ops.progress_set(id,steps=st)
  with self.assertRaisesRegex(ValueError,'twice'): progress_ops.progress_set(id,steps=[st[0],st[0]])
  other=self.make([words('hand','','Else')])['page']['steps'][0]['id']
  with self.assertRaises(ValueError): progress_ops.progress_set(id,steps=[dict(id=other,words='x')])
 def test_only_this_projects_own_work_can_be_a_step(self):
  q=store.create_project('Else '+self.t)['id']; self.addCleanup(store.project_delete,q,q); b=board(q); mine=board(self.p); self.addCleanup(lambda: _run('DELETE FROM board_tasks WHERE id=?',b))
  for ref in (b,'nope','',None,5):
   with self.assertRaises(ValueError): self.make([words('board',ref,'x')])
  with self.assertRaisesRegex(ValueError,'twice'): self.make([words('board',mine,'x'),words('board',mine,'y')])
  m=self.make([words('board',mine,'x')]); put(mine,project=q); self.assertEqual(self.look(m)['steps'],[],'moved to another project: off the page'); put(mine,project=self.p)
 def test_notes_newest_first_changed_and_taken_away(self):
  m=self.make(note='First'); id=m['page']['id']; progress_ops.progress_note(id,'Second\nline'); v=self.look(m); self.assertEqual((v['note']['words'],[n['words'] for n in v['notes']]),('Second\nline',['First']))
  first=[n for n in progress_ops.progress_pages_get(self.p)['pages'][0]['notes'] if n['words']=='First'][0]; progress_ops.progress_note(id,'First, put right',note=first['id']); self.assertEqual([n['words'] for n in self.look(m)['notes']],['First, put right'])
  progress_ops.progress_note(id,'',note=first['id']); self.assertEqual(self.look(m)['notes'],[])
  for a in (dict(words=''),dict(words='x',note='pn_nope')):
   with self.assertRaises(ValueError): progress_ops.progress_note(id,**a)
 def test_preview_is_what_the_visitor_gets(self):
  b=board(self.p,status='underway'); steps=[words('board',b,'Dig'),words('hand','','Plant',waits='you'),words('hand','','Buy',state='done')]
  a=dict(title='The garden',about='About it',note='Going well',steps=steps); shown=progress_ops.progress_preview(self.p,**a)['html']; self.assertEqual(_sql('SELECT * FROM progress_pages'),[])
  m=self.make(**a); self.assertEqual(shown,progress_web.render(self.look(m)).body.decode()); self.assertEqual(progress_ops.progress_preview(id=m['page']['id'])['html'],shown)
  for no in (dict(title=''),dict(title=SECRET)):
   with self.assertRaises(ValueError): progress_ops.progress_preview(self.p,**no)
 def test_what_the_owner_is_told_and_not_the_visitor(self):
  a,b=board(self.p),board(self.p); m=self.make([words('board',a,'A')]); get=lambda: progress_ops.progress_pages_get(self.p)['pages'][0]
  self.assertEqual((get()['new'],get()['left_out'],get()['stale']),(0,0,False)); put(b,created=time.time()+5); self.assertEqual(get()['new'],1); put(a,status='cancelled'); g=get(); self.assertEqual((g['left_out'],g['steps'][0]['gone'],g['total']),(1,True,0))
  with store.connect() as c: c.execute('UPDATE progress_pages SET updated=updated-?',(31*86400,))
  self.assertTrue(get()['stale']); store.project_archive(self.p,True); self.assertTrue(get()['archived']); self.assertTrue(self.look(m)); store.project_archive(self.p,False)
  pick=progress_ops.progress_pages_get(self.p)['pick']; self.assertEqual([x['id'] for x in pick['board']],[b]); self.assertNotIn('pick',progress_ops.progress_pages_get())
 def test_visits_are_counted_and_nothing_else_is(self):
  m=self.make(); [pp.progress_view(token_of(m)) for _ in range(3)]; pp.progress_view(token_of(m),False); g=progress_ops.progress_pages_get(self.p)['pages'][0]; self.assertEqual(g['views'],3); self.assertAlmostEqual(g['last_view'],time.time(),delta=60)
 def test_a_page_opens_while_a_save_holds_the_database(self):
  b=board(self.p); m=self.make([words('board',b,'Dig')]); tok=token_of(m); put(b,status='underway'); held=store.connect() if store.PG else sqlite3.connect(str(store.DB),timeout=1,isolation_level=None); self.addCleanup(held.close); held.execute('BEGIN IMMEDIATE'); t0=time.monotonic()
  try: self.assertEqual(pp.progress_view(tok)['steps'][0]['state'],'doing'); self.assertTrue(pp.progress_view(tok),'the kept answer too')
  finally: held.execute('ROLLBACK')
  self.assertLess(time.monotonic()-t0,10,'it used to wait 30 seconds and say Busy')
  self.assertEqual(progress_ops.progress_pages_get(self.p)['pages'][0]['views'],0); pp.progress_view(tok); self.assertEqual(progress_ops.progress_pages_get(self.p)['pages'][0]['views'],3,'counted with the next one')
  with store.connect() as c: self.assertEqual(c.execute('PRAGMA busy_timeout').fetchone()[0],30000)
 def test_an_answer_is_kept_for_a_minute_and_an_owners_change_shows_at_once(self):
  b=board(self.p); m=self.make([words('board',b,'Dig')]); tok=token_of(m); self.assertEqual(pp.progress_view(tok)['steps'][0]['state'],'todo'); put(b,status='underway'); self.assertEqual(pp.progress_view(tok)['steps'][0]['state'],'todo')
  progress_ops.progress_note(m['page']['id'],'News'); self.assertEqual(pp.progress_view(tok)['steps'][0]['state'],'doing')
 def test_an_older_hub_opens_nothing_with_it(self):
  tok=token_of(self.make()); self.assertIsNone(store.share_view(tok)); self.assertEqual(_sql('SELECT * FROM share_links WHERE project=?',self.p),[])

def _run(sql,*a):
 with store.connect() as c: c.execute(sql,a)

class ProgressStateTests(_Pages):
 def test_a_task_of_its_own_through_its_states(self):
  b=board(self.p); m=self.make([words('board',b,'Dig')])
  for status,state in (('todo','todo'),('underway','doing'),('review','doing'),('needs_you','doing'),('todo','doing'),('done','done'),('todo','doing'),('cancelled',None),('underway','doing')):
   put(b,status=status,finished=time.time() if status=='done' else None); self.assertEqual(self.states(m),[state] if state else [],status)
  _run('DELETE FROM board_tasks WHERE id=?',b); v=self.look(m); self.assertEqual((v['total'],v['steps']),(0,[]))
 def test_an_item_is_under_way_once_one_of_its_tasks_was_handed_out(self):
  i=board(self.p,kind='product'); m=self.make([words('board',i,'Shed')]); self.assertEqual(self.states(m),['todo']); put(i,status='underway',stage='breakdown'); self.assertEqual(self.states(m),['todo'],'being broken into tasks')
  kids=[board(self.p,product=i) for _ in range(3)]; put(i,stage=''); self.assertEqual(self.states(m),['todo']); put(kids[0],status='underway'); self.assertEqual(self.states(m),['doing'])
  put(kids[0],status='done'); put(i,status='needs_you'); self.assertEqual(self.states(m),['doing']); put(i,status='review'); self.assertEqual(self.states(m),['doing']); put(i,status='done',finished=time.time()); self.assertEqual(self.states(m),['done'])
 def test_a_task_for_a_person(self):
  t=self.person(due='2027-01-08' if time.time()<1799000000 else None,tz='Pacific/Auckland'); m=self.make([words('person',t,'Your signature',waits='you')]); s=self.look(m)['steps'][0]
  self.assertEqual((s['state'],s['words']),('you','Your signature'))
  if s['by']: self.assertEqual(s['by'],'2027-01-08','the day where it was set, not the one before in UTC')
  g=m['page']; progress_ops.progress_set(g['id'],steps=[dict(id=g['steps'][0]['id'],words='Your signature',waits='')]); self.assertEqual(self.states(m),['other'])
  _run("UPDATE people_tasks SET state='done',finished=? WHERE id=?",time.time(),t); self.assertEqual(self.states(m),['done']); _run("UPDATE people_tasks SET state='cancelled' WHERE id=?",t); self.assertEqual(self.states(m),[])
  with self.assertRaises(ValueError): self.make([words('person',t,'x')])
 def test_a_task_for_a_person_that_moved_to_another_project(self):
  q=store.create_project('Else '+self.t)['id']; self.addCleanup(store.project_delete,q,q); t=self.person(); m=self.make([words('person',t,'Your signature')]); self.assertEqual(self.states(m),['other'])
  _run("UPDATE people_tasks SET project=?,due=?,tz='UTC' WHERE id=?",q,time.time()+86400,t); self.assertEqual(self.look(m)['steps'],[]); self.assertEqual(progress_ops.progress_pages_get(self.p)['pages'][0]['left_out'],1); _run('UPDATE people_tasks SET project=? WHERE id=?',self.p,t); self.assertEqual(self.states(m),['other'])
 def test_a_step_that_started_has_the_day_its_work_went_out(self):
  now=time.time(); old,went=now-40*86400,now-21*86400
  for kind in ('task','product'):
   b=board(self.p,kind=kind); m=self.make([words('board',b,'Dig')]); _run('UPDATE progress_pages SET updated=? WHERE id=?',old,m['page']['id'])
   if kind=='product': put(b,status='underway',sent=now-30*86400); board(self.p,product=b,status='underway',sent=went); board(self.p,product=b,status='underway',sent=now)   # its own: when it was broken into tasks
   else: put(b,status='underway',sent=went)
   self.assertEqual(self.look(m)['updated'],pp._pp_day(went),kind); self.assertEqual(self.look(m)['updated'],pp._pp_day(went))
  put(b,status='done',finished=now-9*86400); self.assertEqual(self.look(m)['updated'],pp._pp_day(now-9*86400)); put(b,status='underway',finished=None); self.assertEqual(self.look(m)['updated'],pp._pp_day(time.time()),'put back: known only now')
 def test_a_step_of_your_own(self):
  m=self.make([words('hand','','A'),words('hand','','B',state='doing',waits='other'),words('hand','','C',state='done',waits='you')]); self.assertEqual(self.states(m),['todo','other','done']); g=m['page']
  st=[dict(id=s['id'],words=s['words'],state='done') for s in g['steps']]; progress_ops.progress_set(g['id'],steps=st); v=self.look(m); self.assertEqual((v['done'],v['total']),(3,3)); self.assertTrue(all(s['day'] for s in v['steps']))
 def test_updated_is_the_newest_news_and_only_a_day(self):
  b=board(self.p); m=self.make([words('board',b,'Dig')]); old=time.time()-40*86400; _run('UPDATE progress_pages SET updated=?,made=?',old,old); self.assertEqual(self.look(m)['updated'],pp._pp_day(old))
  id=m['page']['id']; progress_ops.progress_set(id,label='For Ada',expires_days=30); self.assertEqual(self.look(m)['updated'],pp._pp_day(old),'nothing a visitor reads changed')
  fin=time.time()-3*86400; put(b,status='done',finished=fin); v=self.look(m); self.assertEqual((v['updated'],v['steps'][0]['day']),(pp._pp_day(fin),)*2); put(b,status='todo',finished=None); self.assertGreaterEqual(self.look(m)['updated'],pp._pp_day(fin))
  self.assertNotIn(':',re.sub(r'https?:','',json.dumps([v[k] for k in ('updated','expires')]))); progress_ops.progress_note(id,'n'); self.assertEqual(self.look(m)['updated'],pp._pp_day(time.time()))
 def test_the_day_in_words(self):
  self.assertIn('>8 January<',progress_web._day('2027-01-08','2026-12-23')); self.assertIn('>8 January 2028<',progress_web._day('2028-01-08','2026-12-23')); self.assertIn('>23 December 2026<',progress_web._day('2026-12-23'))

class ProgressLeakTests(_Pages):
 def test_no_word_from_inside_the_hub_is_on_the_page_in_any_state(self):
  """Every text column of what belongs to the project, its board, its people and its computers holds a word of its own; none may be on the page."""
  mark='Zleak'+self.t; now=time.time(); b=board(self.p,mark+'title'); i=board(self.p,mark+'item',kind='product'); kid=board(self.p,mark+'kid',product=i); t=self.person(mark+'words',more=mark+'more',who='name',who_name=mark+'who')
  m=self.make([words('board',b,'Dig'),words('board',i,'Shed'),words('person',t,'Signature')],label=mark+'label',note='All well'); tok=token_of(m); keep={'id','kind','status','project','product','page','ref','words','title','about','hash','sealed','depends','avoid','tz','waits','state'}
  with store.connect() as c:
   for table in ('board_tasks','people_tasks'):
    cols=[r[1] for r in c.execute(f'PRAGMA table_info({table})') if str(r[2]).upper()=='TEXT' and r[1] not in keep]; c.execute(f"UPDATE {table} SET {','.join(f'{x}=?' for x in cols)} WHERE project=?",(*(mark+x for x in cols),self.p))
   c.execute('UPDATE projects SET name=?,description=? WHERE id=?',(mark+'project',mark+'described',self.p))
   for x in (b,i,kid): c.execute('INSERT INTO board_events(task,at,text) VALUES(?,?,?)',(x,now,mark+'event')); c.execute('INSERT INTO board_failures(task,at,who,text) VALUES(?,?,?,?)',(x,now,mark+'agent',mark+'error')); c.execute('INSERT INTO board_replies(task,message,at) VALUES(?,?,?)',(x,mark+'reply',now))
  self.addCleanup(lambda: [_run(f'DELETE FROM {x} WHERE task IN (?,?,?)',b,i,kid) for x in ('board_events','board_failures','board_replies')]); save(self.p,{mark+'.txt':mark},mark+'save'); store.memory_save(name=mark+'memory',body=mark+'body',project_id=self.p); store.scratchpad_post(self.p,'note',mark+'post')
  for status in ('todo','underway','review','needs_you','done','cancelled'):
   for x in (b,i,kid): put(x,status=status,title=mark+status,finished=now if status in ('done','cancelled') else None)
   _run('UPDATE people_tasks SET state=?,why=?,answer=? WHERE id=?',{'done':'done','cancelled':'cancelled','needs_you':'back'}.get(status,'open'),mark+'why',mark+'answer',t)
   v=self.look(tok); html=progress_web.render(v).body.decode()
   for bad in (mark,self.p,b,i,kid,t,m['page']['id'],'needs_you','failed','underway','review','revision'): self.assertNotIn(bad.lower(),(json.dumps(v)+html).lower(),(status,bad))
   self.assertEqual(tuple(v),pp.PP_VIEW); [self.assertEqual(tuple(s),pp.PP_STEP) for s in v['steps']]; self.assertEqual(set(v['note']),{'words','day'})
  self.assertEqual(pp.PP_VIEW,('title','about','updated','note','notes','done','total','steps','expires')); self.assertEqual(pp.PP_STEP,('words','state','day','by'))   # a new key is a new thing people outside see: think, then change this line
 def test_the_page_holds_no_markup_of_an_owner_and_loads_nothing(self):
  x='<script>alert(1)</script><img src=x onerror=y>"\'& https://example.org/a'; m=self.make([words('hand','',x)],title=x[:90],about=x,note=x,names_ok=True); progress_ops.progress_note(m['page']['id'],'later',names_ok=True); html=progress_web.render(self.look(m)).body.decode()
  body=re.sub(r'<style>.*?</style>','',html,flags=re.S); tags=set(re.findall(r'<([a-z!][a-z0-9]*)',body)); self.assertLessEqual(tags,{'!doctype','html','head','meta','title','body','main','header','h1','h2','p','div','section','details','summary','time','progress','ol','li','span','footer'})
  self.assertNotRegex(body,r'\s(on\w+|style|src|href)=(?![^<]*&)'); self.assertIn('1 step',html); self.assertIn('Earlier notes',html); self.assertIn('This link works until',html); self.assertIn('0 of 1 step done',html)
 def test_an_empty_page_says_so(self): self.assertIn('Nothing to show yet',progress_web.render(self.look(self.make())).body.decode())

class ProgressHttpTests(AdminBase):
 def setUp(self): super().setUp(); own_names(self); _clear(); self.addCleanup(_clear); self.admin('share_links_hub_set',on=True)
 def get(self,path,**h): return self.http.get('/'+path,headers=dict({'X-Real-IP':self.ip},**h))
 def test_who_may(self):
  own,_=self.make_admin('own-'+self.t,'owner'); sec,_=self.make_admin('sec-'+self.t,'security'); aud,_=self.make_admin('aud-'+self.t,'auditor'); ppl,_=self.make_admin('ppl-'+self.t,'people'); plain=self.session('pla-'+self.t)
  r=self.me(own,'progress_make',project_id=self.p,title='Tulip words',about='Rose words',note='Lily words',steps=[words('hand','','Iris words')],label='For Ada'); self.assertEqual(r.status_code,200,r.text); m=r.json(); id=m['page']['id']; self.assertTrue(m['page']['by'])
  for who in (sec,aud,ppl,plain):
   for op,a in (('progress_make',dict(project_id=self.p,title='x')),('progress_set',dict(id=id,title='x')),('progress_note',dict(id=id,words='x')),('progress_renew',dict(id=id)),('progress_copy',dict(id=id)),('progress_preview',dict(id=id))): self.assertIn(self.me(who,op,**a).status_code,(400,403),op)
  for who in (sec,aud):
   for a in ({},dict(project_id=self.p)): g=self.me(who,'progress_pages_get',**a); self.assertEqual(g.status_code,200); self.assertEqual(g.json()['pages'][0]['id'],id); [self.assertNotIn(w,g.text) for w in ('Rose','Lily','Iris','For Ada',m['path'].split('/')[-1],'pick')]
  for who in (ppl,plain): self.assertIn(self.me(who,'progress_pages_get').status_code,(400,403))
  for who in (aud,ppl,plain):
   for op in ('progress_off','progress_remove'): self.assertIn(self.me(who,op,id=id).status_code,(400,403))
  key=store.tokens_create('Key '+self.t)['token']
  for op in progress_ops.ADMIN: self.assertEqual(self.http.post('/api/rpc',json=dict(op=op,args=dict(id=id)),headers={'Authorization':'Bearer '+key,'X-AI-Request':'1'}).status_code,400,op)
  self.assertEqual(self.me(sec,'progress_off',id=id).status_code,200); self.assertEqual(self.get(m['path']).status_code,404); self.assertEqual(self.me(sec,'progress_set',id=id,on=True).status_code,403); self.assertEqual(self.me(sec,'progress_remove',id=id).status_code,200)
 def test_the_switch_opens_nothing_without_a_fresh_sign_in_and_says_how_many(self):
  own,own_u=self.make_admin('own-'+self.t,'owner'); sec,_=self.make_admin('sec-'+self.t,'security'); [_run(f'DELETE FROM {x}') for x in ('share_links',)]; m=self.admin('progress_make',project_id=self.p,title='T'); off=self.admin('progress_make',project_id=self.p,title='Off'); self.admin('progress_off',id=off['page']['id'])
  l=self.admin('share_link_create',project_id=self.p); self.addCleanup(store.share_link_remove,l['link']['id']); self.assertEqual(self.me(sec,'share_links_hub_set',on=False).status_code,200); self.assertEqual(self.get(m['path']).status_code,404)
  self.assertEqual(self.me(own,'share_links_get').json()['reopens'],dict(links=1,pages=1)); _run('UPDATE sso_sessions SET fresh_until=0 WHERE user=?',own_u); r=self.me(own,'share_links_hub_set',on=True); self.assertEqual((r.status_code,r.json().get('stepup')),(403,True)); self.assertEqual(self.get(m['path']).status_code,404)
  _run('UPDATE sso_sessions SET fresh_until=? WHERE user=?',time.time()+300,own_u); self.assertEqual(self.me(own,'share_links_hub_set',on=True).status_code,200); self.assertEqual(self.get(m['path']).status_code,200); _run('UPDATE sso_sessions SET fresh_until=0 WHERE user=?',own_u); self.assertEqual(self.me(own,'share_links_hub_set',on=False).status_code,200,'closing never asks')
 def test_a_security_admins_export_holds_no_word_of_a_page(self):
  sec,_=self.make_admin('sec-'+self.t,'security'); own,_=self.make_admin('own-'+self.t,'owner'); q='zq'+self.t; h=store.legal_hold_place('project',self.p,'m')['id']; self.addCleanup(lambda: (store.legal_hold_end(h,'over'),store.legal_hold_copies_clear()))
  for i in range(2): m=self.admin('progress_make',project_id=self.p,title=q+'title',about=q+'about',note=q+'note',label=q+'label',steps=[words('hand','',q+'step')])
  self.admin('progress_remove',id=m['page']['id']); r=self.me(sec,'project_export',project_id=self.p); self.assertEqual(r.status_code,200); self.assertNotIn(q,r.text); d=json.loads(r.json()['content']); self.assertEqual({k:d['left_out'][k] for k in ('progress_pages','progress_steps','progress_notes','kept_copies')},dict(progress_pages=1,progress_steps=1,progress_notes=1,kept_copies=3)); self.assertIn('progress notes',d['left_out_note'])
  whole=self.me(own,'project_export',project_id=self.p).text; [self.assertIn(q+w,whole) for w in ('title','about','note','label','step')]
 def test_what_opens_something_asks_for_a_fresh_sign_in(self):
  self.assertLessEqual({'progress_make','progress_renew'},portal.STEPUP); self.assertFalse({'progress_set','progress_note','progress_off','progress_remove'}&portal.STEPUP)
  id='pp_x'; old=dict(id='st_1',words='x')
  for a,want in ((dict(title='x'),0),(dict(steps=[old]),0),(dict(steps=[]),0),(dict(steps=[old,dict(words='y')]),1),(dict(steps=[dict(id='',words='y')]),1),(dict(steps=[dict(id=None)]),1),(dict(steps=[5]),1),(dict(on=True),1),(dict(expires_days=0),1)):
   self.assertEqual(bool(progress_ops.opens('progress_set',dict(a,id=id))),bool(want),a)
  self.assertEqual(progress_ops.opens('progress_note',dict(on=True)),''); self.assertEqual([bool(progress_ops.opens('share_links_hub_set',a)) for a in (dict(on=True),dict(on=False),{},None)],[True,False,False,False])
  own,own_u=self.make_admin('own-'+self.t,'owner'); made=self.admin('progress_make',project_id=self.p,title='T',steps=[words('hand','','One')])['page']; st=[dict(id=s['id'],words='Uno') for s in made['steps']]; _run('UPDATE sso_sessions SET fresh_until=0 WHERE user=?',own_u)
  stale=self.me(own,'progress_set',id=made['id'],steps=st+[dict(kind='hand',words='Two')])
  self.assertEqual((stale.status_code,stale.json().get('stepup')),(403,True)); self.assertEqual(self.me(own,'progress_make',project_id=self.p,title='x').status_code,403); self.assertEqual(self.me(own,'progress_set',id=made['id'],steps=st).status_code,200); self.assertEqual(self.me(own,'progress_note',id=made['id'],words='Fine').status_code,200); self.assertEqual(self.me(own,'progress_off',id=made['id']).status_code,200)
 def test_the_answer_and_what_is_written_down(self):
  m=self.admin('progress_make',project_id=self.p,title='Tulip'+self.t,about='Rose'+self.t,note='Lily'+self.t,label='Ada'+self.t,steps=[words('hand','','Iris'+self.t)]); path=m['path']; tok=path.split('/')[-1]; id=m['page']['id']; audit_web.forget()
  for p in (path,path.replace('remote/','api/')):
   r=self.get(p,Cookie=f'{portal.COOKIE}=whatever'); self.assertEqual(r.status_code,200); self.assertNotIn('set-cookie',r.headers); self.assertEqual((r.headers['cache-control'],r.headers['x-content-type-options'],r.headers['referrer-policy'],r.headers['x-frame-options']),('no-store','nosniff','no-referrer','DENY')); self.assertIn('noindex',r.headers['x-robots-tag'])
   csp=r.headers['content-security-policy']; self.assertIn("default-src 'none'",csp); self.assertNotIn('img-src',csp); css=re.search('<style>(.*?)</style>',r.text,re.S)[1]; self.assertIn(base64.b64encode(hashlib.sha256(css.encode()).digest()).decode(),csp); self.assertNotIn('<script',r.text); self.assertIn('Tulip'+self.t,r.text); self.assertNotIn('Ada'+self.t,r.text)
  n=_sql('SELECT views FROM progress_pages')[0]['views']; h=self.http.head('/'+path,headers={'X-Real-IP':self.ip}); self.assertEqual(h.status_code,200); self.assertEqual(_sql('SELECT views FROM progress_pages')[0]['views'],n)
  for verb in ('POST','PUT','DELETE','PATCH'): r=self.http.request(verb,'/'+path,headers=self.web); self.assertEqual((r.status_code,r.headers['allow']),(405,'GET, HEAD'))
  before=len(self.trail('progress_page_open')); wrong=('remote/progress/','remote/progress/x','remote/progress/prg_'+'b'*43,path+'/more',path[:-1]); texts=set()
  for p in wrong: r=self.get(p,**self.web); self.assertEqual(r.status_code,404,p); self.assertIn('not active',r.text); texts.add(r.text)
  self.assertEqual(len(texts),1); got=self.trail('progress_page_open'); self.assertEqual(len(got)-before,len(wrong)); self.assertEqual((got[0]['outcome'],got[0]['address']),('refused',self.ip))
  for _ in range(40): self.get('remote/progress/prg_'+'c'*43)
  self.assertLessEqual(len(store.audit_trail_list(op='progress_page_open',limit=100)['entries'])-before,audit_web.REFUSED_PER_MINUTE)
  for p in ('','mcp','api/blob/'+'a'*64,'remote/share/'+tok,'remote/calendar/'+tok+'.ics'): self.assertNotEqual(self.get(p,Authorization='Bearer '+tok).status_code,200,p)
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='list_projects',args={}),headers={'Authorization':'Bearer '+tok,'X-AI-Request':'1'}).status_code,401)
  self.admin('progress_note',id=id,words='Lotus'+self.t); self.admin('progress_set',id=id,title='Aster'+self.t); self.admin('progress_copy',id=id); self.admin('progress_renew',id=id); self.http.post('/api/rpc',json=dict(op='progress_note',args=dict(id=id,words='Fern'+self.t+' '+SECRET)),headers=self.web); self.admin('progress_off',id=id)
  entries=store.audit_trail_list(limit=500)['entries']; said=json.dumps(entries)+json.dumps(store.audit_list())
  for w in (tok,'Tulip'+self.t,'Rose'+self.t,'Lily'+self.t,'Iris'+self.t,'Ada'+self.t,'Lotus'+self.t,'Aster'+self.t,'Fern'+self.t,SECRET[3:]): self.assertNotIn(w,said)
  ops={e['op']:e for e in entries if e['op'].startswith('progress_')}; self.assertLessEqual({'progress_make','progress_note','progress_set','progress_copy','progress_renew','progress_off'},set(ops)); self.assertIn(len('Lotus'+self.t),[e['detail'].get('length') for e in entries if e['op']=='progress_note'])
 def test_the_demo_hub_has_none(self):
  from hubstore import demo; tok=token_of(self.admin('progress_make',project_id=self.p,title='T'))
  with unittest.mock.patch.dict(os.environ,{'AI_DEMO':'1'}): self.assertIsNone(pp.progress_view(tok)); self.assertFalse(any(x.startswith('progress_') for x in demo.VISITOR_OPS)); self.assertFalse(self.server.demo_path('/remote/progress/'+tok))
 def test_wiring(self):
  new=set(progress_ops.ADMIN); self.assertLessEqual(new,set(operations.ADMIN)); self.assertFalse(new&set(operations.OPS)); self.assertFalse(new&set(operations.DEVICE)); self.assertFalse(new&set(operations.PERSON) if hasattr(operations,'PERSON') else set())
  tools=(ROOT/'hubweb'/'mcp_tools.py').read_text(encoding='utf-8')+(ROOT/'hubstore'/'admin_api.py').read_text(encoding='utf-8'); self.assertNotIn('progress_make',tools); self.assertNotIn('progress_pages',tools)

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class ProgressPortalTests(_Pages):
 def node(self,**env):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'progress_page_test.js')],capture_output=True,text=True,timeout=240,env=dict(os.environ,**env)); self.assertEqual(r.returncode,0,r.stderr+r.stdout); return r.stdout
 def test_the_page(self): self.assertIn('progress-page.js: ok',self.node())
 def test_from_the_form_to_a_visitor_over_a_real_server(self):
  import uvicorn, server
  uv=uvicorn.Server(uvicorn.Config(server.app,host='127.0.0.1',port=0,log_level='info',access_log=False,lifespan='off')); th=threading.Thread(target=uv.run,daemon=True); th.start(); self.addCleanup(th.join,10); self.addCleanup(setattr,uv,'should_exit',True)
  while not (uv.started and uv.servers and uv.servers[0].sockets): time.sleep(0.02)
  port=uv.servers[0].sockets[0].getsockname()[1]; board(self.p,'Inner title '+self.t); out=json.loads(self.node(AIHUB_PROGRESS_HUB=f'http://127.0.0.1:{port}',AIHUB_PROGRESS_PROJECT=self.p).strip().split('\n')[-1])
  self.assertEqual((out['first'],out['old'],out['new'],out['off']),(200,404,200,404)); self.assertIn('Outer words',out['page']); self.assertNotIn('Inner title',out['page']); self.assertIn('A real note',out['noted']); self.assertIn('Opened',out['said'])
