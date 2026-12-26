"""Find anything, replace everywhere (hub 1.300.0; hubstore/find_files.py, hubweb/find_file_ops.py, docs/find-and-replace.md): files by name, exact text, the edits that replace it and
take it back, the search with filters, what was opened last, and who may read what. The page: portal_tests/find_test.js, alone and against a real local hub."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, random, shutil, subprocess, time, unittest, unittest.mock
from pathlib import Path
import store
from hubstore import find_files as ff
from hub_tests.admins_cases import AdminBase
from hubweb import find_file_ops, operations
__all__=['FindNameTests','FindTextTests','FindReplaceTests','FindNarrowTests','FindPeopleTests','FindPageTests']
ROOT=Path(__file__).resolve().parents[1]
def _sql(q,*a):
 with store.connect() as c: c.execute(q,a)
class _Find(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p,self.q=(store.create_project(f'{n} {self.t}')['id'] for n in ('Shop','Garden')); self.addCleanup(self._clean)
 def _clean(self):
  for p in (self.p,self.q):
   try: store.project_delete(p,p)
   except Exception: pass
 def rev(self,p=None): return store.get_project(p or self.p,history=False)['revision']
 def texts(self,p=None):
  p=p or self.p; return {k:store.read_file(p,k,include_base64=False)['text'] for k in store.get_project(p,history=False)['manifest']}

class FindNameTests(_Find):
 def names(self,q,open_='',**k): return [(f['path'],f['project']==self.p) for f in store.file_names(q+(' '+self.t if k.pop('mine',False) else ''),open_,**k)['files']]
 def test_part_of_a_name_words_and_letters_in_order(self):
  t=self.t; save(self.p,{f'tests/layout_check_{t}.py':'x',f'docs/layout-{t}.md':'x',f'layout_{t}/readme.md':'x',f'img/{t}.png':b'\0\x89PNG'}); save(self.q,{f'other/layout_check_{t}.txt':'x'})
  self.assertEqual(self.names(f'layout_check_{t}',self.q),[(f'other/layout_check_{t}.txt',False),(f'tests/layout_check_{t}.py',True)])   # the open project first
  self.assertEqual(self.names(f'layout_check_{t}',self.p)[0],(f'tests/layout_check_{t}.py',True))
  self.assertEqual({p for p,_ in self.names('layo che '+t)},{f'other/layout_check_{t}.txt',f'tests/layout_check_{t}.py'})   # words in any order
  self.assertEqual(self.names(f'{t}.PNG')[0][0],f'img/{t}.png')   # a picture, and upper case
  self.assertEqual(self.names(f'layout_{t}/readme')[0][0],f'layout_{t}/readme.md'); self.assertEqual(self.names(f'LAYOUT_{t}\\readme')[0][0],f'layout_{t}/readme.md')
  got=store.file_names(f'lyck{t}'); self.assertEqual({f['path'] for f in got['files']},{f'other/layout_check_{t}.txt',f'tests/layout_check_{t}.py'}); self.assertTrue(all(f['loose'] for f in got['files']))
  self.assertEqual(self.names('x'),[]); self.assertEqual(self.names('  '),[]); self.assertEqual(self.names('zq'+t+'zq'),[])
 def test_a_new_revision_is_seen_and_a_deleted_file_is_not(self):
  t=self.t; save(self.p,{f'one-{t}.md':'x'}); self.assertEqual(len(self.names('one-'+t)),1); store.patch_files(self.p,1,'Away',[dict(path=f'one-{t}.md',delete=True),dict(path=f'two-{t}.md',content='x')])
  self.assertEqual([self.names('one-'+t),len(self.names('two-'+t))],[[],1]); store.project_delete(self.p,self.p); self.assertEqual(self.names('two-'+t),[]); self.assertNotIn(self.p,ff._FF)
 def test_no_letter_makes_it_slow_and_what_it_refuses(self):
  path='a'*200+'/'+'a'*200+'.md'; save(self.p,{path:'x'}); s=time.monotonic(); store.file_names('a'*199+'b'); self.assertLess(time.monotonic()-s,5)
  for bad in (dict(query=3),dict(query='x'*201),dict(query='ab',limit=0),dict(query='ab',limit=True),dict(query='ab',project_id=4)):
   with self.assertRaises(ValueError,msg=str(bad)): store.file_names(**bad)
  self.assertEqual(store.file_names('[(.*')['files'],[])
 def test_the_kept_lists_stay_small(self):
  save(self.p,{'a.md':'x','b.md':'x'}); save(self.q,{'c.md':'x'})
  with unittest.mock.patch.object(ff,'FF_KEEP',1): store.file_names('md '+self.t); self.assertLessEqual(sum(len(x[2]) for x in ff._FF.values()),1); self.assertGreaterEqual(store.file_names('.md')['looked'],3)

class FindTextTests(_Find):
 def look(self,text,**k): return store.text_find(self.p,text,**k)
 def lines(self,text,**k): return [(f['path'],l['line'],l['parts']) for f in self.look(text,**k)['files'] for l in f['lines']]
 def test_exact_text_case_and_whole_words(self):
  save(self.p,{'a.py':'def f(x):\n return x.port+port\r\nPORT = 80\n','docs/b.md':'port-forward port_8 Port','c.png':b'\0port','keys/my.key.db':b'port'})
  self.assertEqual(self.lines('port',case=True,whole=True),[('a.py',2,[' return x.','port','+','port','']),('docs/b.md',1,['','port','-forward port_8 Port'])])
  self.assertEqual([x[:2] for x in self.lines('port')],[('a.py',2),('a.py',3),('docs/b.md',1)]); self.assertEqual(self.lines('f(x):'),[('a.py',1,['def ','f(x):',''])]); self.assertEqual(self.lines('.*'),[])
  self.assertEqual([x[0] for x in self.lines('port',folder='docs')],['docs/b.md']); r=self.look('port'); self.assertEqual((r['places'],r['looked'],r['of'],r['full'],r['skipped']),(6,3,3,'',dict(binary=1,private=1,large=0)))
  self.assertEqual([l['n'] for l in r['files'][0]['lines']],[0,2]); self.assertEqual(r['skipped_names']['private'],['keys/my.key.db'])
 def test_other_letters_and_an_older_revision(self):
  up=chr(0xc9)+'T'+chr(0xc9); low=chr(0xe9)+'t'+chr(0xe9); save(self.p,{'a.md':f'un {low} et {up}\n'}); save(self.p,{'a.md':'winter\n'})
  self.assertEqual(self.lines(low),[]); r=self.look(low,revision=1); self.assertEqual((r['places'],r['revision'],r['latest']),(2,1,2)); self.assertEqual(self.look(low,revision=1,case=True)['places'],1)
  with self.assertRaises(ValueError): self.look('x',revision=9)
 def test_it_stops_and_says_so(self):
  save(self.p,{'a.md':'word\n'*5,'b.md':'word\n'*5,'c.bin':b'\xff\xfe\x01'})
  with unittest.mock.patch.object(ff,'FF_LINES',7): r=self.look('word'); self.assertEqual((r['full'],len(r['files']),r['places']),('many',1,5))
  with unittest.mock.patch.object(ff,'FF_LINES',3): r=self.look('word'); self.assertEqual((r['full'],len(r['files'][0]['lines'])),('many',3))
  with unittest.mock.patch.object(ff,'FF_SECONDS',-1): r=self.look('word'); self.assertEqual((r['full'],r['looked'],r['of']),('time',0,3))
  with unittest.mock.patch.object(ff,'FF_FILE',20): r=self.look('word'); self.assertEqual(r['skipped']['large'],2)
  save(self.p,{'long.js':'y'*500+'word'+'z'*500}); [(_,_,parts)]=self.lines('word',folder='') [-1:]; self.assertEqual((parts[1],len(parts[0]),len(parts[2])),('word',81,161))
  for bad in ('','  ','a\nb',chr(0xD800),7):
   with self.assertRaises(ValueError,msg=repr(bad)): self.look(bad)
 def test_an_empty_project(self): self.assertEqual((self.look('word')['files'],self.look('word')['revision']),([],0))

class FindReplaceTests(_Find):
 def plan(self,text,new,picks,**k): return store.text_replace_plan(self.p,k.pop('revision',self.rev()),text,new,picks=picks,**k)
 def go(self,g,**k): return store.patch_files(self.p,g['base_revision'],'Replace',g['edits'],**k)
 def test_only_what_is_picked_changes_and_it_goes_back(self):
  old={'a.txt':'one two one\r\ntwo\r\none','b/c.md':'one\n'+'line\n'*20+'One end\n','d.md':'one\n'}; save(self.p,old); g=self.plan('one','three',{'a.txt':[1,2],'b/c.md':None})
  self.assertEqual((g['places'],g['files'],g['left']),(4,2,[])); self.assertTrue(self.go(g,dry_run=True)['dry_run']); r=self.go(g); now=self.texts()
  self.assertEqual(now,{'a.txt':'one two three\r\ntwo\r\nthree','b/c.md':'three\n'+'line\n'*20+'three end\n','d.md':'one\n'})
  store.patch_files(self.p,r['revision'],'Somebody else',[dict(path='b/c.md',old='line\n'*20,new='line\n'*8+'theirs\n'+'line\n'*12),dict(path='e.md',content='new')])
  store.patch_files(self.p,r['revision'],'Undo',g['back'],merge=True); now=self.texts(); self.assertEqual((now['a.txt'],now['e.md']),(old['a.txt'],'new')); self.assertIn('theirs',now['b/c.md']); self.assertNotIn('three',now['b/c.md'])
 def test_any_text_comes_out_exactly(self):
  rnd=random.Random(7); bits=['cat','dog',' ','\n','\r\n','\r',chr(0x2028),chr(0x0c),'@@ -1 +1 @@','+++ b','--- a','-','+','\\','$1','',chr(0x1F600)]
  for i in range(150):
   text=''.join(rnd.choice(bits) for _ in range(rnd.randint(1,60)))+'cat'+rnd.choice(['','\n','\r\n']); new=rnd.choice(['','x','\\1 $1','dogcat',chr(0x1F600),' ']); made=text.replace('cat',new)
   e,b=ff._ff_edit('a',text,made),ff._ff_edit('a',made,text)
   for start,edit,want in ((text,e,made),(made,b,text)): self.assertEqual(ff.apply_diff(start,edit['diff'])[0] if 'diff' in edit else edit['content'],want,repr(text))
 def test_the_edits_are_small(self):
  body=''.join(f'line {i}\n' for i in range(20000)); save(self.p,{'big.txt':body+'port 80\n'}); g=self.plan('port 80','port 90',{'big.txt':None}); self.assertIn('diff',g['edits'][0]); self.assertLess(len(json.dumps(g)),1000); self.go(g); self.assertTrue(self.texts()['big.txt'].endswith('port 90\n'))
 def test_a_project_that_moved_on_is_refused(self):
  save(self.p,{'a.md':'one\n'}); g=self.plan('one','two',{'a.md':None}); save(self.p,{'b.md':'x'})
  with self.assertRaisesRegex(ValueError,'revision 2 now'): self.plan('one','two',{'a.md':None},revision=1)
  with self.assertRaisesRegex(ValueError,'read the files again'): self.go(g)
  self.assertEqual(self.texts()['a.md'],'one\n')
 def test_locked_files_and_the_hubs_part_stay(self):
  hub='<!-- aihub:start -->\none\n<!-- /aihub:start -->'; save(self.p,{'AI_CONTEXT.md':f'one\n{hub}\none\n','only.md':hub,'held.md':'one\n','src/x.md':'one\n'}); k=store.tokens_create('holder '+self.t); self.addCleanup(store.tokens_revoke,k['id'])
  store.lock_files(self.p,[dict(path='held.md'),dict(path='src/')],auth=k['id'],session='s1'); r=store.text_find(self.p,'one'); f={x['path']:x for x in r['files']}
  self.assertTrue(f['held.md']['locked'].startswith('holder')); self.assertTrue(f['src/x.md']['locked']); self.assertEqual([l['hub'] for l in f['AI_CONTEXT.md']['lines']],[False,True,False])
  g=self.plan('one','two',{x:None for x in f}); self.assertEqual({x['path']:x['why'] for x in g['left']},{'held.md':'locked','src/x.md':'locked','only.md':'hub part'}); self.go(g); self.assertEqual(self.texts()['AI_CONTEXT.md'],f'two\n{hub}\ntwo\n')
 def test_what_it_refuses(self):
  save(self.p,{'a.md':'one one\n','b.bin':b'\0one'})
  for k in (dict(picks={}),dict(picks=None),dict(picks={'a.md':[2]}),dict(picks={'a.md':[]}),dict(picks={'a.md':[True]}),dict(picks={'no.md':None}),dict(picks={'a.md':None},new='a\nb'),dict(picks={'a.md':None},new='x'*2001),dict(picks={'a.md':None},text='zzz')):
   with self.assertRaises(ValueError,msg=str(k)): self.plan(k.get('text','one'),k.get('new','two'),k['picks'])
  self.assertEqual(self.plan('one','two',{'b.bin':None})['left'][0]['why'],'not text'); self.assertEqual(self.plan('one','one',{'a.md':None})['edits'],[]); self.assertEqual(self.rev(),1)

class FindNarrowTests(_Find):
 def look(self,q,**k): r=store.search_narrow(q,**k); return r,{(x['kind'],x['hit'].get('path') or x['hit'].get('name')) for x in r['ranked']}
 def test_each_filter(self):
  t=self.t; save(self.p,{'a.py':f'retry(times={t})\n','b.md':f'retry times {t}\n','c.db':f'retry(times={t})'},summary='retry '+t); save(self.q,{'z.py':f'x\n  retry(times={t}) # here\n'},summary='nothing'); store.memory_save(self.p,'m'+t,'retry '+t)
  r,got=self.look(f'retry(times={t})',exact=True); self.assertEqual(got,{('files','a.py'),('files','z.py')}); hit=next(x['hit'] for x in r['ranked'] if x['hit']['path']=='z.py'); self.assertEqual((hit['line'],hit['snippet'],hit['project']),(2,f'retry(times={t}) # here',self.q)); self.assertEqual(r['files']['full'],'')
  _,got=self.look('retry '+t,project_id=self.p); self.assertEqual({k for k,_ in got},{'files','notes','memories'}); self.assertEqual({p for k,p in got if k=='files'},{'a.py','b.md','c.db'})   # the word index has any text file, as before
  r,got=self.look('retry '+t,exts=['md']); self.assertEqual(got,{('files','b.md')}); self.assertEqual(list(r['counts']),['files'])
  self.assertEqual(self.look('retry '+t,kinds=['notes'])[1],{('notes',f'Shop {t}')})
 def test_changed_since(self):
  t=self.t; save(self.p,{'old.md':'word '+t,'new.md':'x'}); _sql('UPDATE file_versions SET created=? WHERE project=?',time.time()-20*86400,self.p); save(self.p,{'new.md':'word '+t})
  self.assertEqual(self.look('word '+t,days=7)[1],{('files','new.md')}); self.assertEqual(self.look('word '+t,days=30)[1],{('files','new.md'),('files','old.md')})
 def test_older_revisions_and_what_it_refuses(self):
  t=self.t; save(self.p,{'a.py':'gone '+t}); save(self.p,{'a.py':'here'}); self.assertEqual(self.look('gone '+t,project_id=self.p,history=True)[1],{('old_files','a.py')}); self.assertEqual(self.look('gone '+t,project_id=self.q,history=True)[1],set())
  for bad in (dict(query='x'),dict(query='ab',days=-1),dict(query='ab',exts=['a/b']),dict(query='ab',exact='yes'),dict(query='ab',project_id='nope'),dict(query='ab',kinds=['x']),dict(query='ab',top=0)):
   with self.assertRaises(ValueError,msg=str(bad)): store.search_narrow(**bad)
 def test_time_is_up(self):
  save(self.p,{'a.md':'word '+self.t})
  with unittest.mock.patch.object(ff,'FF_SECONDS',-1): self.assertEqual(self.look('word '+self.t,exact=True)[0]['files']['full'],'time')

class FindPeopleTests(AdminBase):
 def test_each_role_and_only_its_projects(self):
  t=self.t; names=set(find_file_ops.ADMIN); self.assertFalse(names&(set(operations.OPS)|set(operations.DEVICE)|set(getattr(operations,'PERSON',{})))); self.assertLessEqual(names,set(operations.UNAUDITED))
  mine,not_mine=(store.create_project(f'{n} {t}')['id'] for n in ('Mine','Closed')); save(mine,{f'in-{t}.md':'word'}); save(not_mine,{f'in-{t}.md':'word'})
  own,_=self.make_admin('own-'+t,'owner'); aud,aud_u=self.make_admin('aud-'+t,'auditor'); ppl,_=self.make_admin('ppl-'+t,'people'); plain=self.session('pla-'+t); self.admin('project_member_set',project_id=mine,user=aud_u,role='viewer')
  look=lambda tok,op,**a: self.me(tok,op,**a); seen=lambda tok: {f['project'] for f in look(tok,'file_names',query='in-'+t).json()['files']}
  self.assertEqual((seen(own),seen(aud),seen(ppl)),({mine,not_mine},{mine},set())); self.assertEqual(look(plain,'file_names',query='in-'+t).status_code,400)
  self.assertEqual(look(aud,'text_find',project_id=mine,text='word').json()['places'],1); r=look(aud,'text_find',project_id=not_mine,text='word'); self.assertEqual((r.status_code,'not found' in r.json()['error']),(400,True))
  self.assertEqual(look(aud,'text_replace_plan',project_id=not_mine,revision=1,text='word',new_text='x',picks={f'in-{t}.md':None}).status_code,400); self.assertEqual(look(aud,'patch_files',project_id=mine,base_revision=1,summary='x',edits=[dict(path='a.md',content='x')]).status_code,403)
  self.assertEqual([look(x,'search_narrow',query='word').status_code for x in (own,aud)],[200,403]); key=store.tokens_create('key '+t); self.addCleanup(store.tokens_revoke,key['id'])
  for op in names: self.assertEqual(self.http.post('/api/rpc',json=dict(op=op,args={}),headers={'Authorization':'Bearer '+key['token']}).status_code,400,op)
  items=[dict(kind='project',id=mine),dict(kind='project',id=not_mine),dict(kind='file',id=mine,path=f'in-{t}.md'),dict(kind='file',id=mine,path='gone.md'),dict(kind='file',id=not_mine,path=f'in-{t}.md'),dict(kind='talk',id='tk_none'),dict(kind='page',id='x'),dict(kind='odd',id='x'),'x',{}]
  self.assertEqual([x['i'] for x in look(own,'recent_check',items=items).json()['items']],[0,1,2,4]); r=look(aud,'recent_check',items=items).json()['items']; self.assertEqual([(x['i'],x['label'],x['project_name']) for x in r],[(0,f'Mine {t}',f'Mine {t}'),(2,f'in-{t}.md',f'Mine {t}')])
  self.assertEqual(look(own,'recent_check',items=[{}]*41).status_code,400)
 def test_tasks_conversations_and_pages(self):
  t=self.t; own,own_u=self.make_admin('own-'+t,'owner'); aud,_=self.make_admin('aud-'+t,'auditor'); b=store.board_task_add('Task '+t,'','',kind='task')['id']; self.addCleanup(_sql,'DELETE FROM board_tasks WHERE id=?',b)
  _sql('INSERT INTO talks(id,owner,title,created,updated) VALUES(?,?,?,1,1)','tk_'+t,own_u,'My talk'); self.addCleanup(_sql,'DELETE FROM talks WHERE id=?','tk_'+t); w=self.me(own,'widget_page_save',name='Page '+t).json()['id']; self.addCleanup(_sql,'DELETE FROM widget_pages WHERE id=?',w)
  items=[dict(kind='task',id=b),dict(kind='talk',id='tk_'+t),dict(kind='page',id=w)]; self.assertEqual([x['label'] for x in self.me(own,'recent_check',items=items).json()['items']],['Task '+t,'My talk','Page '+t]); self.assertEqual(self.me(aud,'recent_check',items=items).json()['items'],[]); self.assertEqual([x['i'] for x in self.admin('recent_check',items=items)['items']],[0])

class FindPageTests(AdminBase):
 def test_the_page_loads_it_and_only_text_is_drawn(self):
  import re, server
  index=(ROOT/'static/index.html').read_text('utf-8')
  for f in ('find-names','search-narrow','find-replace'):
   src=(ROOT/f'static/js/{f}.js').read_text('utf-8'); self.assertIn(f'js/{f}.js',server._core_js_files(index))
   for bad in ('innerHTML','insertAdjacentHTML','eval(','\\u',"setAttribute('style"): self.assertNotIn(bad,src)
   for name in re.findall(r'^(?:async )?(?:function|const|let|var) ([\w$]+)',src,re.M): self.assertRegex(name,'^(fd|FD_)')
  self.assertTrue((ROOT/'docs/find-and-replace.md').is_file())
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_as_a_person_uses_it(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'find_test.js')],capture_output=True,text=True,timeout=300); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn('find: ok',r.stdout)
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_against_a_real_hub(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  t=self.t; p=store.create_project('Shop '+t)['id']; save(p,{'src/app.py':f'port = 8080  # {t}\nprint(port)\n','docs/setup.md':f'# Setup {t}\n\nOpen port 8080, then port 8080 again.\n','logo.png':b'\0\x89PNG','held.md':'port 8080\n'}); k=store.tokens_create('holder '+t); self.addCleanup(store.tokens_revoke,k['id'])
  store.lock_files(p,[dict(path='held.md')],auth=k['id'],session='s'); url=hub_here(self,server.app)
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'find_test.js'),url,json.dumps(dict(project=p,tag=t))],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn('live: ok',r.stdout)
  self.assertEqual(store.read_file(p,'src/app.py',include_base64=False)['text'],f'port = 9090  # {t}\nprint(port)\n'); self.assertEqual(store.read_file(p,'held.md',include_base64=False)['text'],'port 8080\n')
