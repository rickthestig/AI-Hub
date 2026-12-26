"""Hub 1.292.0: quick notes (hubstore/quick_notes.py, hubweb/note_ops.py, static/js/quick-notes.js, static/sw.js, docs/quick-notes.md): kept, sorted and theirs alone, with
nothing of them where a key, a model, another person or the trail can read."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, inspect, json, os, shutil, subprocess, time, unittest, unittest.mock
from pathlib import Path
import store
from hubstore import ask_files as af, quick_notes as qn, undo
from hubweb import audit_web, note_ops as no, operations, portal_login as portal, sso_ops
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['QuickNoteTests','QuickNotePrivateTests','QuickNoteShareTests','QuickNotePageTests','QuickNoteLiveTests']
ROOT=Path(__file__).resolve().parents[1]
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==')

def _sql(q,*a):
 with store.connect() as c: r=c.execute(q,a); return [dict(x) for x in r.fetchall()] if r.description else []
def _clear():
 for t in ('quick_notes','ask_files'): _sql(f'DELETE FROM {t}')
 _sql("DELETE FROM undo_bin WHERE kind='quick_note'")
def put(name='a.png',data=PNG,**k): return no.quick_note_file_put(name,base64.b64encode(data).decode(),**k)['id']
def words(r): return [n['text'] for n in r['notes']]

class QuickNoteTests(unittest.TestCase):
 def setUp(self): single(); _clear(); self.addCleanup(_clear); self.addCleanup(single); self.t=tag(); self.p=store.create_project('Notes '+self.t)['id']
 def test_kept_listed_and_found(self):
  a=no.quick_note_add('First\r\nline '+self.t); b=no.quick_note_add('Second',self.p); c=no.quick_note_add('Third'); self.assertRegex(a['id'],r'^qn_[0-9a-f]{16}$'); self.assertEqual(a['text'],'First\nline '+self.t); self.assertEqual(b['project_name'],'Notes '+self.t)
  for i,x in enumerate((a,b,c)): _sql('UPDATE quick_notes SET made=? WHERE id=?',1000+i,x['id'])
  no.quick_note_set(a['id'],pinned=True); self.assertEqual(words(no.quick_notes_list()),['First\nline '+self.t,'Third','Second']); got=no.quick_notes_list(limit=1); self.assertEqual((len(got['notes']),got['found'],got['total']),(1,3,3))
  self.assertEqual(words(no.quick_notes_list('line FIRST')),['First\nline '+self.t]); self.assertEqual(no.quick_notes_list('nowhere')['found'],0)
  n=no.quick_note_set(b['id'],text='Second, changed',project_id=''); self.assertEqual((n['text'],n['project'],n['pinned']),('Second, changed','',False))
 def test_what_is_refused(self):
  for bad,why in ((dict(text=''),'Write something'),(dict(text='x'*8001),'at most 8000'),(dict(text='x',project_id='nope'),'Project not found'),(dict(text=7),'is text'),(dict(text='x',files=['af_no']),'no longer here'),(dict(text='x',files='af'),'files')):
   with self.assertRaisesRegex(ValueError,why): no.quick_note_add(**bad)
  self.assertEqual(_sql('SELECT * FROM quick_notes'),[]); a=no.quick_note_add('half '+chr(0xD83D)+chr(0)+' '+chr(0x1F680)); self.assertEqual(a['text'],'half '+chr(0xFFFD)*2+' '+chr(0x1F680))
  with self.assertRaisesRegex(ValueError,'Write something'): no.quick_note_set(a['id'],text=' ')
  with self.assertRaisesRegex(ValueError,'kind is one of'): no.quick_note_sorted(a['id'],'sold')
  for f in (lambda: no.quick_note_set('qn_x',text='y'),lambda: no.quick_note_remove('qn_x'),lambda: no.quick_note_sorted('qn_x','task'),lambda: no.quick_note_back(None)):
   with self.assertRaisesRegex(ValueError,qn.QN_GONE): f()
  with unittest.mock.patch.object(qn,'QN_MOST',1),self.assertRaisesRegex(ValueError,'which is the most'): no.quick_note_add('one more')
 def test_a_lost_answer_keeps_one_note_and_another_thought_is_its_own(self):
  f=put(); a=no.quick_note_add('Buy milk',files=[f],once='m1'); b=no.quick_note_add('Buy milk',files=[f],once='m1'); self.assertEqual((b['id'],b['already'],len(b['files'])),(a['id'],True,1))
  g=put('b.txt',b'x'); c=no.quick_note_add('Buy milk and bread',files=[f,g],once='m1'); self.assertEqual((c['id'],len(c['files'])),(a['id'],2))
  d=no.quick_note_add('Something else',once='m1'); self.assertNotEqual(d['id'],a['id']); self.assertEqual(sorted(words(no.quick_notes_list())),['Buy milk and bread','Something else'])
 def test_files_go_with_their_note(self):
  f,g=put(),put('list.txt',b'eggs'); a=no.quick_note_add('',files=[f,g]); self.assertEqual([(x['name'],x['mime']) for x in a['files']],[('a.png','image/png'),('list.txt','')]); self.assertEqual(base64.b64decode(no.quick_note_file(f)['data']),PNG)
  self.assertEqual(words(no.quick_notes_list('list')),['']); a=no.quick_note_set(a['id'],files=[g],text='x'); self.assertEqual([x['id'] for x in a['files']],[g]); self.assertEqual(len(_sql('SELECT 1 FROM ask_files')),1)
  with store.connect() as c: af.files_tidy(c,time.time()+99*86400)   # what an older hub does too: a note's files stay
  out=no.quick_note_files_out(a['id'])['files']; self.assertNotEqual(out[0]['id'],g); t=store.board_task_add('With it','',self.p,kind='item',files=[out[0]['id']]) if 'files' in inspect.signature(store.board_task_add).parameters else None
  if t: self.addCleanup(store.board_task_set,t['id'],status='cancelled')
  self.assertEqual(len(no.quick_notes_list()['notes'][0]['files']),1); r=no.quick_note_remove(a['id']); self.assertEqual(no.quick_notes_list()['notes'],[]); self.assertEqual(len(_sql("SELECT 1 FROM ask_files WHERE substr(place,1,3)='nu:'")),1)
  got=store.undo_restore(r['undo']); self.assertEqual(got['names'],['a quick note']); self.assertEqual([x['id'] for x in no.quick_notes_list()['notes'][0]['files']],[g])
  no.quick_note_remove(a['id']); _sql("UPDATE undo_bin SET at=at-7200 WHERE kind='quick_note'")
  with store.connect() as c: undo.undo_purge(c); qn.qn_tidy(c)
  self.assertEqual(_sql("SELECT 1 FROM ask_files WHERE substr(place,1,1)='n'"),[])
  with unittest.mock.patch.object(af,'FILES_TOTAL',100),self.assertRaisesRegex(ValueError,'too large together'): no.quick_note_add('x',files=[put(data=PNG),put(data=PNG)])
  with unittest.mock.patch.object(qn,'QN_BYTES',10),self.assertRaisesRegex(ValueError,'which is the most'): no.quick_note_add('x',files=[put()])
 def test_sorted_put_back_and_gone_after_a_month(self):
  a=no.quick_note_add('Paint'); b=no.quick_note_sorted(a['id'],'task','bt_1','Paint',self.p); self.assertEqual((b['state'],b['became']),('sorted',dict(kind='task',ref='bt_1',name='Paint',project=self.p,project_name='Notes '+self.t)))
  got=no.quick_notes_list(done=5); self.assertEqual((got['notes'],len(got['sorted']),got['sorted_total']),([],1,1)); self.assertEqual(no.quick_notes_list('paint')['notes'][0]['state'],'sorted'); self.assertEqual(no.quick_note_back(a['id'])['state'],'open')
  self.assertEqual(no.quick_note_sorted(a['id'],'memory','m','m',keep=True)['state'],'open'); no.quick_note_sorted(a['id'],'memory','m','m'); c=no.quick_note_add('Stays'); _sql('UPDATE quick_notes SET sorted_at=sorted_at-?,made=made-?',29*86400,900*86400); store.data_rules_tick(force=True)
  self.assertEqual(len(_sql('SELECT 1 FROM quick_notes')),2); _sql('UPDATE quick_notes SET sorted_at=sorted_at-?',2*86400); store.data_rules_tick(force=True); self.assertEqual([r['id'] for r in _sql('SELECT id FROM quick_notes')],[c['id']])
 def test_a_deleted_project_leaves_the_note(self):
  a=no.quick_note_add('About it',self.p); no.quick_note_sorted(a['id'],'file','notes/x.md','notes/x.md',self.p); b=no.quick_note_add('Deleted meanwhile',self.p); u=no.quick_note_remove(b['id'])['undo']; self.assertNotIn('About it',store.project_export(self.p)['content']); store.project_delete(self.p,self.p)
  n=no.quick_note_back(a['id']); self.assertEqual((n['text'],n['project'],n['became']['project']),('About it','','')); store.undo_restore(u); self.assertEqual(no.quick_notes_list('meanwhile')['notes'][0]['project'],'')

class QuickNotePrivateTests(AdminBase):
 """Over the hub's own HTTP server: each account its own, and nothing of a note anywhere else."""
 def setUp(self): super().setUp(); _clear(); self.addCleanup(_clear)
 def test_each_their_own(self):
  own,own_u=self.make_admin('own-'+self.t,'owner'); aud,aud_u=self.make_admin('aud-'+self.t,'auditor'); maya=self.session('may-'+self.t); maya_u=self.person('may-'+self.t)
  hub=self.admin('quick_note_add',text='Hub note '+self.t); mine={tok:self.me(tok,op,text=who+' note '+self.t).json() for tok,op,who in ((own,'quick_note_add','Owner'),(aud,'quick_note_add','Auditor'),(maya,'me_quick_note_add','Maya'))}
  self.assertEqual(words(self.admin('quick_notes_list')),['Hub note '+self.t]); self.assertEqual({r['owner'] for r in _sql('SELECT owner FROM quick_notes')},{'',own_u,aud_u,maya_u})
  f=self.admin('quick_note_file_put',name_text='a.png',base64_data=base64.b64encode(PNG).decode())['id']; self.admin('quick_note_set',id=hub['id'],files=[f])
  for tok,pre,who in ((own,'','Owner'),(aud,'','Auditor'),(maya,'me_','Maya')):
   self.assertEqual(words(self.me(tok,pre+'quick_notes_list').json()),[who+' note '+self.t]); self.assertEqual(self.me(tok,pre+'quick_notes_list',q='hub').json()['found'],0)
   for op,args in ((pre+'quick_note_set',dict(id=hub['id'],text='x')),(pre+'quick_note_remove',dict(id=hub['id'])),(pre+'quick_note_file',dict(id=f)),(pre+'quick_note_add',dict(text='x',files=[f]))): self.assertEqual(self.me(tok,op,**args).status_code,400,op)
  self.assertIn(self.me(maya,'quick_notes_list').status_code,(400,403)); self.assertEqual(self.admin('quick_note_add',text='x',_actor=dict(user=own_u,name='O',role='owner',key=''))['text'],'x'); self.assertEqual(len(_sql('SELECT 1 FROM quick_notes WHERE owner=?',own_u)),1)   # never the caller's to say
  # a project of somebody else is not named, and one a person left is not either
  self.assertIn(self.me(maya,'me_quick_note_add',text='x',project_id=self.q).status_code,(400,403)); self.assertEqual(self.me(aud,'quick_note_add',text='x',project_id=self.q).status_code,400); store.project_member_set(self.p,maya_u,'member'); n=self.me(maya,'me_quick_note_add',text='In it',project_id=self.p).json(); self.assertEqual(n['project'],self.p)
  store.project_member_set(self.p,maya_u,''); [n]=[x for x in self.me(maya,'me_quick_notes_list').json()['notes'] if x['text']=='In it']; self.assertEqual((n['project'],n['project_name']),('',''))
  u=self.me(maya,'me_quick_note_remove',id=mine[maya]['id']).json()['undo']; self.assertIn(self.me(own,'undo_restore',id=u).status_code,(400,403)); self.assertEqual(self.me(maya,'me_undo_restore',id=u).status_code,200)
 def test_no_word_of_it_anywhere_else(self):
  w='zebrafish'+self.t; a=self.admin('quick_note_add',text='The '+w+' plan',project_id=self.p); self.admin('quick_note_file_put',name_text=w+'.txt',base64_data='aGk='); self.admin('quick_note_set',id=a['id'],text='The '+w+' plan, again'); self.admin('quick_note_sorted',id=a['id'],kind='memory',ref_text=w,name_text=w)
  u=self.admin('quick_note_remove',id=a['id'])['undo']; self.admin('undo_restore',id=u); self.assertNotIn(w,json.dumps(self.admin('audit_trail_list',limit=200))); self.assertNotIn(w,json.dumps(self.admin('audit_list')))
  self.assertEqual(sum(self.admin('search_everything',query=w)['counts'].values()),0); self.assertNotIn(w,self.admin('project_export',project_id=self.p)['content'])
  k=store.tokens_create('nk-'+self.t); self.addCleanup(store.tokens_revoke,k['id'])
  for op in (*no.ADMIN,*no.PERSON): self.assertNotEqual(self.http.post('/api/rpc',json=dict(op=op,args={}),headers={'Authorization':'Bearer '+k['token'],'X-AI-Request':'1'}).status_code,200,op)
  for f in ('mcp_tools.py','mcp_board.py','mcp_work.py','mcp_people.py'): self.assertNotIn('quick_note',(ROOT/'hubweb'/f).read_text(encoding='utf-8'))
  for f in ('hub_answers.py','search_all.py','weekly_digest.py','notify_events.py','chat_actions.py','start_page.py','support_bundle.py','admin_api.py'): self.assertNotIn('quick_note',(ROOT/'hubstore'/f).read_text(encoding='utf-8'),f)
 def test_a_persons_data(self):
  maya=self.session('may-'+self.t); u=self.person('may-'+self.t); aud,_=self.make_admin('sec-'+self.t,'security'); self.me(maya,'me_quick_note_add',text='Mine '+self.t); self.assertIn('Mine '+self.t,self.admin('person_export',user=u)['content']); self.assertNotIn('Mine '+self.t,self.me(aud,'person_export',user=u).text)
  h=store.legal_hold_place('person',u,'matter')['id']; self.addCleanup(store.legal_hold_copies_clear); [n]=self.me(maya,'me_quick_notes_list').json()['notes']; self.me(maya,'me_quick_note_remove',id=n['id']); self.assertEqual([r['tbl'] for r in _sql("SELECT tbl FROM hold_copies WHERE row LIKE ?",'%Mine '+self.t+'%')],['quick_notes']); store.legal_hold_end(h,'over')
  self.me(maya,'me_quick_note_add',text='Later '+self.t); name=[p['name'] for p in store.people_list()['people'] if p['id']==u][0]; self.admin('person_offboard',id=u,confirm=True); store.person_data_delete(u,confirm=name); self.assertEqual(_sql('SELECT * FROM quick_notes WHERE owner=?',u),[])
 def test_the_lists_agree(self):
  self.assertLessEqual(set(no.ADMIN),set(operations.ADMIN)); self.assertLessEqual(set(no.PERSON),set(sso_ops.PERSON)); self.assertLessEqual(no.PERSON_READS,store.READ_OPS); self.assertLessEqual(set(no.ADMIN),store.ADMIN_ACTOR_OPS)
  for role,ops in store.ROLE_OPS.items(): self.assertLessEqual(set(no.ADMIN),set(ops),role)
  for f in (*no.ADMIN.values(),*no.PERSON.values()):
   for n in inspect.signature(f).parameters:
    if n not in ('_actor','device_id','id','project_id','files','once','pinned','kind','keep','q','limit','done'): self.assertTrue(any(w in n for w in audit_web.SECRET_WORDS),n)
  self.assertTrue({'quick_notes_list','quick_note_file'}<=set(audit_web.READS))   # q, the words looked for, is in a read, which the trail leaves out

class QuickNoteShareTests(AdminBase):
 def test_the_share_sheet(self):
  s=self.http.get('/manifest.webmanifest',headers=self.web).json()['share_target']; self.assertEqual((s['action'],s['method'],s['enctype'],s['params']['title'],s['params']['text'],s['params']['url']),('./share-note','POST','multipart/form-data','title','text','url')); self.assertEqual(s['params']['files'][0]['name'],'files')
  for headers in ({},self.web):   # without the service worker, signed in or not: nothing is kept, and the page says so
   r=self.http.post('/share-note',files=dict(files=('a.txt',b'x'*100)),data=dict(text='secret words'),headers=headers,follow_redirects=False); self.assertEqual((r.status_code,r.headers['location']),(303,'./#notes/missed'))
  self.assertEqual(self.http.put('/share-note',headers={}).status_code,401); self.assertEqual(_sql('SELECT * FROM quick_notes'),[])
  sw=(ROOT/'static'/'sw.js').read_text(encoding='utf-8'); js=(ROOT/'static'/'js'/'quick-notes.js').read_text(encoding='utf-8')
  self.assertIn(f"SHARE_ONE={af.FILE_MAX//1048576}*1024*1024,SHARE_COUNT={af.FILES_MAX},SHARE_ALL={af.FILES_TOTAL//1048576}*1024*1024",sw); self.assertIn("SHARE_BOX='aihub-shared-notes'",sw); self.assertIn("QN_SHARE_BOX='aihub-shared-notes'",js); self.assertIn(f'QN_TEXT={qn.QN_TEXT}',js)

class QuickNotePageTests(unittest.TestCase):
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_page(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'quick_notes_test.js')],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stderr+r.stdout)

@unittest.skipUnless(shutil.which('node'),'needs node')
class QuickNoteLiveTests(AdminBase):
 """The real page scripts asking a real local server: a note with a picture becomes a board item, a task for a person and lines of a file."""
 def setUp(self): super().setUp(); _clear(); self.addCleanup(_clear)
 def test_kept_and_sorted(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app); words='Fence '+self.t
  def page(step,**at):
   r=subprocess.run(['node',str(ROOT/'portal_tests'/'quick_notes_live.js'),url,step,json.dumps(dict(at,words=words,project=self.p,png=base64.b64encode(PNG).decode()))],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,step+': '+r.stderr[-3500:]+r.stdout[-500:])
  page('portal'); [t]=_sql('SELECT * FROM board_tasks WHERE title=?',words); self.addCleanup(store.board_task_set,t['id'],status='cancelled'); self.assertEqual((t['project'],t['detail']),(self.p,words+'\nMore about it')); self.assertEqual([r['name'] for r in _sql('SELECT name FROM ask_files WHERE place=?','b:'+t['id'])],['mock.png'])
  self.assertEqual([r['who'] for r in _sql('SELECT who FROM people_tasks WHERE words=?','Call '+words)],['']); text=store.read_file(self.p,'notes/quick-notes.md')['text']; self.assertRegex(text,rf'^# Quick notes\n\n- \d{{4}}-\d\d-\d\d: File one {words}\n- \d{{4}}-\d\d-\d\d: File two {words}\n$')
  got={r['to_kind']:r for r in _sql('SELECT * FROM quick_notes')}; self.assertEqual({k:(r['state'],r['to_ref']) for k,r in got.items() if k!='person'},{'task':('sorted',t['id']),'file':('sorted','notes/quick-notes.md')}); self.assertEqual(got['person']['state'],'sorted')
  maya=self.session('may-'+self.t); page('own',cookie=f'{portal.COOKIE}={maya}')
