"""Hub 1.305.0: My words, drafts and Use again (hubstore/my_words.py, hubweb/words_ops.py, static/js/my-words.js, drafts.js, use-again.js, docs/my-words.md): a person's texts are
theirs alone and nowhere else, and what was typed or sent once need not be typed twice."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, inspect, json, shutil, subprocess, unittest, unittest.mock
from pathlib import Path
import store
from hubstore import ask_files as af, my_words as mw
from hubweb import audit_web, operations, sso_ops, words_ops as wo
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['MyWordsTests','MyWordsPrivateTests','TypeOncePageTests','TypeOnceLiveTests']
ROOT=Path(__file__).resolve().parents[1]

def _sql(q,*a):
 with store.connect() as c: r=c.execute(q,a); return [dict(x) for x in r.fetchall()] if r.description else []
def _clear():
 _sql('DELETE FROM my_words'); _sql("DELETE FROM ask_files WHERE place=''"); _sql("DELETE FROM undo_bin WHERE kind='my_words'"); _sql("DELETE FROM blank_answers WHERE substr(what,1,6)='words:'")
def names(r): return [w['name'] for w in r['words']]

class MyWordsTests(unittest.TestCase):
 def setUp(self): single(); _clear(); self.addCleanup(_clear); self.addCleanup(single); self.t=tag()
 def test_kept_changed_and_in_the_order_of_use(self):
  a=wo.my_words_save('  Read   first ','Read this\r\nfirst'); self.assertRegex(a['id'],r'^mw_[0-9a-f]{16}$'); self.assertEqual((a['name'],a['text']),('Read first','Read this\nfirst'))
  self.assertEqual(wo.my_words_save('READ FIRST','Read this\nfirst')['id'],a['id'])   # a lost answer and a second press
  with self.assertRaisesRegex(ValueError,'already'): wo.my_words_save('read first','Something else')
  b=wo.my_words_save('Tests','Run {{what}}'); _sql('UPDATE my_words SET made=1000 WHERE id=?',a['id']); _sql('UPDATE my_words SET made=1001 WHERE id=?',b['id']); self.assertEqual(names(wo.my_words_list()),['Tests','Read first'])
  wo.my_words_used(a['id']); self.assertEqual(names(wo.my_words_list()),['Read first','Tests'])
  with self.assertRaisesRegex(ValueError,'already'): wo.my_words_save('tests','x',a['id'])
  self.assertEqual(wo.my_words_save('Read first','Changed',a['id'])['text'],'Changed'); self.assertEqual(wo.my_words_save('READ first','Changed',a['id'])['name'],'READ first')
 def test_refused(self):
  for args in (('','x'),('x',''),('x'*61,'y'),('x','y'*8001),(3,'y'),('x',None),('x','y','mw_none')):
   with self.assertRaises(ValueError,msg=str(args)[:60]): wo.my_words_save(*args)
  self.assertEqual(_sql('SELECT * FROM my_words'),[]); a=wo.my_words_save('half','half '+chr(0xD83D)+chr(0)+' '+chr(0x1F680)); self.assertEqual(a['text'],'half '+chr(0xFFFD)*2+' '+chr(0x1F680))
  for v in ('x',{'a':3},{'a':'x'*4001},{str(i):'x' for i in range(13)}):
   with self.assertRaises(ValueError): wo.my_words_used(a['id'],v)
  with unittest.mock.patch.object(mw,'MW_MOST',1), self.assertRaisesRegex(ValueError,'the most'): wo.my_words_save('another','x')
 def test_blanks_remember_but_for_secrets(self):
  a=wo.my_words_save('Fix','Fix {{what}} with {{key}}'); wo.my_words_used(a['id'],{'what':'the door','key':'ghp_'+'aB3dE5gH7jK9'*3}); [w]=wo.my_words_list()['words']; self.assertEqual(w['last'],{'what':'the door'})
  r=wo.my_words_remove(a['id']); self.assertEqual((_sql("SELECT 1 FROM blank_answers WHERE what=?",'words:'+a['id']),wo.my_words_list()['words']),([],[]))
  self.assertEqual(store.undo_restore(r['undo'])['names'],['words of yours']); self.assertEqual(names(wo.my_words_list()),['Fix'])
  r=wo.my_words_remove(a['id']); wo.my_words_save('fix','other');
  with self.assertRaisesRegex(ValueError,'other words under that name'): store.undo_restore(r['undo'])
  self.assertEqual(names(wo.my_words_list()),['fix'])
 def test_files_of_an_earlier_request(self):
  put=lambda n: af.ask_file_put('',n,base64.b64encode(b'hello '+n.encode()).decode())['id']; f,g=put('a.txt'),put('b.txt'); _sql("UPDATE ask_files SET place='b:t1',owner='somebody' WHERE id=?",f); _sql("UPDATE ask_files SET place='h:h1',owner='somebody' WHERE id=?",g)
  with unittest.mock.patch.object(af,'files_tidy'): got=wo.request_files_again([f,g,'af_none'])   # no such task: the tidying would take it
  self.assertEqual(([x['name'] for x in got['files']],got['gone']),(['a.txt'],2)); self.assertNotEqual(got['files'][0]['id'],f)   # another person's quick task gives nothing
  self.assertEqual(base64.b64decode(af.ask_file_read('',got['files'][0]['id'])['data']),b'hello a.txt'); self.assertEqual(_sql('SELECT place,owner FROM ask_files WHERE id=?',f),[dict(place='b:t1',owner='somebody')]); self.assertEqual(_sql('SELECT place,owner FROM ask_files WHERE id=?',got['files'][0]['id']),[dict(place='',owner='')])
  self.addCleanup(_sql,"DELETE FROM ask_files WHERE id IN (?,?)",f,g)

class MyWordsPrivateTests(AdminBase):
 """Over the hub's own HTTP server: each account its own, and nothing of a text anywhere else."""
 def setUp(self): super().setUp(); _clear(); self.addCleanup(_clear)
 def test_each_their_own(self):
  own,own_u=self.make_admin('own-'+self.t,'owner'); aud,aud_u=self.make_admin('aud-'+self.t,'auditor'); maya=self.session('may-'+self.t); maya_u=self.person('may-'+self.t); hub=self.admin('my_words_save',name_text='Hub',words_text='Hub text '+self.t)
  for tok,pre,who in ((own,'','Owner'),(aud,'','Auditor'),(maya,'me_','Maya')):
   r=self.me(tok,pre+'my_words_save',name_text=who,words_text='Text of '+who); self.assertEqual(r.status_code,200,r.text); self.assertEqual(names(self.me(tok,pre+'my_words_list').json()),[who])
   for op,args in (('my_words_save',dict(id=hub['id'],name_text='x',words_text='x')),('my_words_remove',dict(id=hub['id'])),('my_words_used',dict(id=hub['id']))): self.assertEqual(self.me(tok,pre+op,**args).status_code,400,op)
  self.assertEqual({r['owner'] for r in _sql('SELECT owner FROM my_words')},{'',own_u,aud_u,maya_u}); self.assertEqual(names(self.admin('my_words_list')),['Hub'])
  self.assertIn(self.me(maya,'my_words_list').status_code,(400,403)); self.assertIn(self.me(aud,'request_files_again',files=[]).status_code,(400,403)); self.assertEqual(self.me(own,'request_files_again',files=[]).status_code,200)
  mine=self.me(maya,'me_my_words_list').json()['words'][0]['id']; u=self.me(maya,'me_my_words_remove',id=mine).json()['undo']; self.assertIn(self.me(own,'undo_restore',id=u).status_code,(400,403)); self.assertEqual(self.me(maya,'me_undo_restore',id=u).status_code,200)
 def test_no_word_of_it_anywhere_else(self):
  w='okapi'+self.t; a=self.admin('my_words_save',name_text='Name '+w,words_text='The '+w+' text {{x}}'); self.admin('my_words_used',id=a['id'],values_text={'x':w}); u=self.admin('my_words_remove',id=a['id'])['undo']; self.admin('undo_restore',id=u)
  self.assertNotIn(w,json.dumps(self.admin('audit_trail_list',limit=200))); self.assertNotIn(w,json.dumps(self.admin('audit_list'))); self.assertEqual(sum(self.admin('search_everything',query=w)['counts'].values()),0)
  k=store.tokens_create('wk-'+self.t); self.addCleanup(store.tokens_revoke,k['id'])
  for op in (*wo.ADMIN,*wo.PERSON): self.assertNotEqual(self.http.post('/api/rpc',json=dict(op=op,args={}),headers={'Authorization':'Bearer '+k['token'],'X-AI-Request':'1'}).status_code,200,op)
  for f in (ROOT/'hubweb').glob('mcp_*.py'): self.assertNotIn('my_words',f.read_text(encoding='utf-8'),f.name)
 def test_a_persons_data(self):
  maya=self.session('may-'+self.t); u=self.person('may-'+self.t); aud,_=self.make_admin('sec-'+self.t,'security'); self.me(maya,'me_my_words_save',name_text='Mine',words_text='Text '+self.t); self.assertIn('Text '+self.t,self.admin('person_export',user=u)['content']); self.assertNotIn('Text '+self.t,self.me(aud,'person_export',user=u).text)
  h=store.legal_hold_place('person',u,'matter')['id']; self.addCleanup(store.legal_hold_copies_clear); [w]=self.me(maya,'me_my_words_list').json()['words']; self.me(maya,'me_my_words_remove',id=w['id']); self.assertEqual([r['tbl'] for r in _sql('SELECT tbl FROM hold_copies WHERE row LIKE ?','%Text '+self.t+'%')],['my_words']); store.legal_hold_end(h,'over')
  self.me(maya,'me_my_words_save',name_text='Later',words_text='x'); name=[p['name'] for p in store.people_list()['people'] if p['id']==u][0]; self.admin('person_offboard',id=u,confirm=True); store.person_data_delete(u,confirm=name); self.assertEqual(_sql('SELECT * FROM my_words WHERE owner=?',u),[])
 def test_the_lists_agree(self):
  self.assertLessEqual(set(wo.ADMIN),set(operations.ADMIN)); self.assertLessEqual(set(wo.PERSON),set(sso_ops.PERSON)); self.assertLessEqual(wo.PERSON_READS,store.READ_OPS); self.assertLessEqual(set(wo.ADMIN),store.ADMIN_ACTOR_OPS)
  for role,ops in store.ROLE_OPS.items(): self.assertLessEqual(set(wo.WORDS),set(ops),role); self.assertTrue(role=='owner' or 'request_files_again' not in ops,role)
  for f in (*wo.ADMIN.values(),*wo.PERSON.values()):
   for n in inspect.signature(f).parameters:
    if n not in ('_actor','device_id','id','files'): self.assertTrue(any(w in n for w in audit_web.SECRET_WORDS),n)
  js=(ROOT/'static'/'js'/'my-words.js').read_text(encoding='utf-8'); self.assertIn(f'WD_TEXT={mw.MW_TEXT},WD_NAME={mw.MW_NAME},WD_BLANKS={mw.MW_BLANKS}',js)

class TypeOncePageTests(unittest.TestCase):
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_page(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'type_once_test.js')],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stderr+r.stdout)
 def test_loaded_in_order(self):
  index=(ROOT/'static'/'index.html').read_text(encoding='utf-8'); at=[index.index(f'static/js/{f}.js') for f in ('drafts','my-words','use-again','memory-keep','routines' if 'static/js/routines.js' in index else 'prompt-handoffs','board','task-panel','settings-page','polish')]; self.assertEqual(at,sorted(at))
  for f in ('drafts','my-words','use-again'): self.assertNotIn('innerHTML',(ROOT/'static'/'js'/f'{f}.js').read_text(encoding='utf-8'))

@unittest.skipUnless(shutil.which('node'),'needs node')
class TypeOnceLiveTests(AdminBase):
 """The real page scripts asking a real local server, with the page gone and loaded again between typing and sending."""
 def setUp(self): super().setUp(); _clear(); self.addCleanup(_clear)
 def test_typed_once(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app); words='Shelf '+self.t; name=[p['name'] for p in store.list_projects() if p['id']==self.p][0]
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'type_once_live.js'),url,json.dumps(dict(words=words,t=self.t,project=self.p,project_name=name))],capture_output=True,text=True,timeout=170); self.assertEqual(r.returncode,0,r.stderr[-3500:]+r.stdout[-500:])
