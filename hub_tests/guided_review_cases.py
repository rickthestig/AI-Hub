"""Reading a change (hub 1.243.0; hubstore/review_guide.py, review_notes.py, revision_names.py; docs/reviewing-changes.md): the order files come
in and why, marks that follow a person and notice a newer version, notes on a line that find their place again and go to the agent that made the
change, and named revisions that search finds and pruning keeps."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, json, shutil as _shutil, subprocess, time, unittest
from pathlib import Path
import store
from hubstore import review_guide as rg, review_notes as rn
from hubweb import operations, sso_ops
from hub_tests.board_cases import _t
from hub_tests.worklog_p1_cases import _Work
from hub_tests.admins_cases import AdminBase
__all__=['GuideOrderTests','GuideMarkTests','LineNoteTests','LineNoteBoardTests','GuidePeopleTests','RevisionNameTests','GuidePageTests']
ROOT=Path(__file__).resolve().parents[1]

def rows(g): return {f['path']:(s['id'],f) for s in g['sections'] for f in s['files']}
def order(g): return [f['path'] for s in g['sections'] for f in s['files']]

class _P(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Guided '+self.t)['id']
  self.addCleanup(lambda: store.project_delete(self.p,self.p))
 def put(self,files,gone=(),base=None):
  rev=store.get_project(self.p,history=False)['revision']
  return store.checkpoint(self.p,rev,'step',files={k:base64.b64encode(v if isinstance(v,bytes) else v.encode()).decode() for k,v in files.items()},deleted=list(gone))['revision']

class GuideOrderTests(_P):
 def test_core_first_then_what_uses_it_then_tests_documents_and_folded(self):
  body='\n'.join(f'line{i} = {i}' for i in range(12))+'\n'; part='\n'.join(f'part{i} = {i}' for i in range(20))+'\n'
  self.put({'src/core.py':'def add(a, b):\n    return a - b\n','src/app.py':'from src.core import add\nprint(add(1, 2))\n','src/web.py':'from src import app\nx = 1\n','tests/test_core.py':'from src.core import add\n',
   'README.md':'# Hi\n','package-lock.json':'{}\n','old/name.py':body,'old/part.py':part,'ws.js':'let a = 1;\nlet b = 2;\n','ind.py':'if x:\n    a()\n    b()\n'})
  self.put({'src/core.py':'def add(a, b):\n    return a + b\n','src/app.py':'from src.core import add\nprint(add(1, 3))\n','src/web.py':'from src import app\nx = 2\n','tests/test_core.py':'from src.core import add\nassert add(1, 1) == 2\n',
   'README.md':'# Hello\n','package-lock.json':'{"a": 1}\n','new/name.py':body,'new/part.py':part+'more = 1\n','ws.js':'let a  =  1;\n\nlet b = 2;   \n','ind.py':'if x:\n    a()\nb()\n','conf.yaml':'a: 1\n','logo.png':b'\x89PNG\x00\x01'},gone=['old/name.py','old/part.py'])
  g=store.review_guide(project_id=self.p,a=1,b=2); at=rows(g)
  self.assertEqual(order(g)[:3],['src/core.py','src/app.py','src/web.py'])
  self.assertEqual({k:v[0] for k,v in at.items()},{'src/core.py':'core','src/app.py':'uses','src/web.py':'uses','ind.py':'rest','new/part.py':'rest','conf.yaml':'setup','logo.png':'setup','tests/test_core.py':'tests','README.md':'docs',
   'ws.js':'folded','new/name.py':'folded','package-lock.json':'folded'})   # the moved files stand once, under their new place; a changed indentation in Python is not white space alone
  why={k:v[1]['why'] for k,v in at.items()}
  self.assertEqual(why['src/core.py'],'app.py uses it'); self.assertEqual(why['src/app.py'],'uses core.py'); self.assertEqual(why['tests/test_core.py'],'tests core.py')
  self.assertEqual(why['new/name.py'],'moved from old/name.py, nothing else changed'); self.assertIn('moved from old/part.py, with changes',why['new/part.py']); self.assertEqual(why['ws.js'],'only white space changed')
  self.assertEqual((at['new/part.py'][1]['add'],at['new/part.py'][1]['del']),(1,0)); self.assertTrue(at['logo.png'][1]['binary'])
  self.assertEqual(g['counts'],dict(files=9,read=0,changed=0,folded=3)); self.assertEqual(g['partial'],'')
  f=store.review_file('new/part.py',project_id=self.p,a=1); self.assertEqual((f['status'],f['was']),('moved','old/part.py')); self.assertIn('+more = 1',f['diff']); self.assertNotIn('+part3',f['diff'])
  self.assertEqual(store.review_file('package-lock.json',project_id=self.p,a=1)['add'],1)   # a folded file opens like any other
  with self.assertRaisesRegex(ValueError,'not part of this change'): store.review_file('nothing.py',project_id=self.p,a=1)
 def test_a_circle_of_imports_a_src_folder_and_relative_imports(self):
  man={'a/x.py','a/y.py','a/z.py','web/one.js','web/two.js','lib/pkg/deep.py'}; ends={}
  for p in man:
   if p.endswith('.py'): ends.setdefault(p.rsplit('/',1)[-1],[]).append(p)
  uses=lambda p,t: rg._rvg_uses(p,t,man,man,ends)
  self.assertEqual(uses('a/x.py','from . import y\nfrom .z import (q,\n r)\n'),{'a/y.py','a/z.py'})
  self.assertEqual(uses('a/x.py','import pkg.deep as d, os\n'),{'lib/pkg/deep.py'}); self.assertEqual(uses('web/one.js',"import {a} from './two';\nimport 'react';"),{'web/two.js'})
  self.assertEqual(rg._rvg_levels(['a','b','c'],{'a':{'b'},'b':{'a'},'c':{'a'}}),{'a':0,'b':1,'c':1})   # a circle ends, at its most used file
  # a file of the project that did not change is not mistaken for a changed one of the same name elsewhere
  self.assertEqual(rg._rvg_uses('m.py','import util\n',{'util.py','x/util.py','m.py'},{'m.py','x/util.py'},{'util.py':['x/util.py']}),set())
 def test_a_file_cannot_ask_to_be_folded_by_what_it_says(self):
  self.put({'a.py':'x = 1\n'}); self.put({'a.py':'# @generated DO NOT EDIT\nx = 2\n','dist/app.min.js':'var a=1\n'})
  at=rows(store.review_guide(project_id=self.p,a=1)); self.assertEqual((at['a.py'][0],at['dist/app.min.js'][0]),('core','folded'))
 def test_a_large_change_stays_fast_and_says_what_it_did_not_look_into(self):
  files={f'src/m{i}.py':f'from src.m{i-1} import a\nx = {i}\n'+'y = 1\n'*40 for i in range(1500)}
  self.put({'keep.txt':'a\n'}); self.put(files)
  t=time.time(); g=store.review_guide(project_id=self.p,a=1); took=time.time()-t
  self.assertEqual(sum(len(s['files']) for s in g['sections']),1500); self.assertLess(len(json.dumps([f.get('diff','') for s in g['sections'] for f in s['files']])),400_000); self.assertLess(took,20)
  with unittest.mock.patch.object(rg,'RVG_BYTES',2000):
   g=store.review_guide(project_id=self.p,a=1); self.assertIn('placed by name alone',g['partial']); self.assertEqual(g['counts']['files'],1500)
   late=next(f for s in g['sections'] for f in s['files'] if f.get('later')); self.assertIn('+x =',store.review_file(late['path'],project_id=self.p,a=1)['diff'])
 def test_a_file_written_to_be_slow_does_not_hold_the_guide_up(self):
  self.put({'a.txt':'1\n'}); self.put({'slow.py':'from x import (\n'*20000,'slow.js':'import x '*40000,'b.js':'export {'*30000})
  t=time.time(); store.review_guide(project_id=self.p,a=1); self.assertLess(time.time()-t,20)
 def test_what_can_be_named(self):
  self.put({'a.txt':'1\n'})
  for kw in ({},dict(item='change:x',project_id=self.p),dict(item='deploy:1'),dict(item='change:nothing'),dict(project_id=self.p),dict(project_id=self.p,a=0,b=9),dict(project_id=self.p,a=True),dict(task='nothing'),dict(item=5)):
   with self.assertRaises(ValueError): store.review_guide(**kw)

class GuideMarkTests(_P):
 def mark(self,g,path,read=True,actor=None,**kw): return store.review_mark([dict(path=path,sig=rows(g)[path][1]['sig'])],read,_actor=actor,**kw)
 def state(self,path,actor=None,**kw): return rows(store.review_guide(_actor=actor,**kw))[path][1]['read']
 def test_a_mark_is_yours_and_notices_a_newer_version(self):
  self.put({'a.py':'x = 1\n','b.py':'y = 1\n'}); self.put({'a.py':'x = 2\n','b.py':'y = 2\n'}); kw=dict(project_id=self.p,a=1)
  g=store.review_guide(**kw); self.mark(g,'a.py',**kw); self.mark(g,'b.py',**kw)
  self.assertEqual(store.review_guide(**kw)['counts'],dict(files=2,read=2,changed=0,folded=0))
  self.assertEqual(self.state('a.py',actor=dict(user='u_other',role='owner',name='Ann',key='k'),**kw),'')   # another person's marks are their own
  self.put({'a.py':'x = 3\n'})
  self.assertEqual((self.state('a.py',**kw),self.state('b.py',**kw)),('changed','read'))
  self.mark(g,'a.py',**kw); self.assertEqual(self.state('a.py',**kw),'changed')   # pressed on a page still showing the older version: not read
  self.mark(g,'b.py',False,**kw); self.assertEqual(self.state('b.py',**kw),'')
  self.assertEqual(self.state('a.py',project_id=self.p,a=2),'')   # another change
  for bad in ([],[dict(path='a.py')],[dict(path='a.py',sig='no')],'a.py',[dict(path='',sig='0'*32)]):
   with self.assertRaises(ValueError): store.review_mark(bad,True,**kw)
 def test_marks_and_notes_follow_a_change_through_the_authors_next_version(self):
  k=store.tokens_create('Author '+self.t)['id']; self.put({'a.py':'one = 1\ntwo = 2\nthree = 3\nfour = 4\n','b.py':'y = 1\n'})
  def propose(title,**f): return store.propose_change(self.p,1,title,[dict(path=p.replace('_','.'),content=v) for p,v in f.items()],auth=k)['id']
  one=propose('Fix it',a_py='one = 1\ntwo = 22\nthree = 3\nfour = 4\n',b_py='y = 2\n'); g=store.review_guide(item=one)
  self.assertEqual((g['kind'],g['answer']['how']),('change','change')); self.mark(g,'a.py',item=one); self.mark(g,'b.py',item=one)
  n=store.review_note_save('Use 20 here',path='a.py',line=2,item=one); m=store.review_note_save('And why three?',path='a.py',line=3,item=one)
  got=store.review_notes_send([n['id'],m['id']],item=one); self.assertEqual((got['sent'],got['how'],got['held']),(2,['change'],''))
  [mine]=[p for p in store.proposals_mine(auth=k)['proposals'] if p['id']==one]; self.assertEqual(mine['state'],'open'); text=mine['feedback'][0]['message']
  for want in ('1. a.py, line 2','>    2 | two = 22','     3 | three = 3','Note: Use 20 here','2. a.py, line 3','Note: And why three?'): self.assertIn(want,text)
  self.assertEqual([x['outcome'] for x in store.review_guide(item=one)['notes']],['',''])   # no newer version yet
  with self.assertRaisesRegex(ValueError,'sent already'): store.review_notes_send([n['id']],item=one)   # never twice
  store.proposal_withdraw(one,auth=k); two=propose('Fix it better',a_py='one = 1\ntwo = 20\nthree = 3\nfour = 4\n',b_py='y = 2\n')
  g=store.review_guide(item=two); self.assertEqual((rows(g)['a.py'][1]['read'],rows(g)['b.py'][1]['read']),('changed','read'))
  self.assertEqual([(x['outcome'],x['place']['now']) for x in g['notes']],[('changed',['two = 20']),('same',[])])
  store.proposal_withdraw(two,auth=k); other=propose('Something else',b_py='y = 5\n')   # nobody asked for changes on the one before: another change
  self.assertEqual(rows(store.review_guide(item=other))['b.py'][1]['read'],''); store.proposal_withdraw(other,auth=k)
  with self.assertRaisesRegex(ValueError,'no longer waits'): store.review_guide(item=other)
 def test_notes_you_did_not_send_show_on_the_authors_next_change(self):
  k,o=[store.tokens_create(n+self.t)['id'] for n in ('Author ','Other ')]; self.put({'a.py':'one = 1\ntwo = 2\n','b.py':'y = 1\n'})
  def propose(title,path,text,key=k): return store.propose_change(self.p,1,title,[dict(path=path,content=text)],auth=key)['id']
  one=propose('Fix it','a.py','one = 1\ntwo = 3\n'); n=store.review_note_save('My careful note',path='a.py',line=2,item=one); self.assertEqual(store.review_drafts([one,'deploy:1','change:none']),dict(drafts=1))
  beside=propose('Beside it','b.py','y = 2\n'); self.assertEqual(store.review_guide(item=beside)['notes'],[])   # the change it is on still waits: it stays there
  self.assertEqual(store.review_drafts([one],_actor=dict(user='u_x',role='owner',name='X',key='k')),dict(drafts=0))
  store.approval_decline(one); store.approval_decline(beside); time.sleep(.01); other=propose('Not theirs','a.py','one = 5\ntwo = 2\n',o); two=propose('Again','a.py','one = 1\ntwo = 4\n')
  self.assertEqual(store.review_guide(item=other)['notes'],[]); [x]=store.review_guide(item=two)['notes']
  self.assertEqual((x['note'],x['left'],x['place']['now'],store.review_drafts([two])),('My careful note',dict(title='Fix it',state='declined'),['two = 4'],dict(drafts=1)))
  with self.assertRaisesRegex(ValueError,'another change'): store.review_notes_send([n['id']],item=other)
  self.assertEqual(store.review_notes_send([n['id']],item=two)['sent'],1); [x]=store.review_guide(item=two)['notes']; self.assertEqual((x['state'],x['outcome'],'left' in x),('sent','',False))
  [mine]=[p for p in store.proposals_mine(auth=k)['proposals'] if p['id']==two]; self.assertIn('My careful note',mine['feedback'][0]['message'])
  for x,key in ((other,o),(two,k)): store.proposal_withdraw(x,auth=key)
  for bad in ('x',[1],['a']*201):
   with self.assertRaises(ValueError): store.review_drafts(bad)
 def test_they_go_with_the_project_the_person_and_time(self):
  self.put({'a.py':'x = 1\n'}); self.put({'a.py':'x = 2\n'}); kw=dict(project_id=self.p,a=1); g=store.review_guide(**kw); self.mark(g,'a.py',**kw); n=store.review_note_save('Hm',path='a.py',line=1,**kw)
  self.assertEqual([x['note'] for x in json.loads(store.project_export(self.p)['content'])['review_notes']],['Hm'])
  from hubstore.review_store import review_tidy
  with store.connect() as c: review_tidy(c,time.time()+100*86400)
  g=store.review_guide(**kw); self.assertEqual((rows(g)['a.py'][1]['read'],len(g['notes'])),('',1))   # a draft is kept longer than a mark
  hold=store.legal_hold_place('project',self.p,'test')
  try:
   store.review_note_delete(n['id'])
   with store.connect() as c: kept=[json.loads(r[0])['note'] for r in c.execute("SELECT row FROM hold_copies WHERE tbl='review_notes' AND project=?",(self.p,))]
   self.assertEqual(kept,['Hm'])
  finally: store.legal_hold_end(hold['id'],'test over')
  p=store.create_project('Gone '+self.t)['id']; save(p,{'a':'1\n'}); save(p,{'a':'2\n'}); g=store.review_guide(project_id=p,a=1); self.mark(g,'a',project_id=p,a=1); store.review_note_save('x',path='a',line=1,project_id=p,a=1); store.project_delete(p,p)
  with store.connect() as c: self.assertEqual([c.execute(f'SELECT count(*) FROM {t} WHERE project=?',(p,)).fetchone()[0] for t in ('review_reads','review_notes')],[0,0])

class LineNoteTests(_P):
 def place(self,quote,above,below,line,text): return rn.rvn_place(dict(quote=quote,above=above,below=below,line=line),text)
 def test_a_place_is_found_again_changed_or_gone(self):
  f=self.place; A=['def a():','    x = compute(1)']; B=['    return x','']
  self.assertEqual(f(['    y = 2'],A,B,3,'# new\n\ndef a():\n    x = compute(1)\n    y = 2\n    return x\n')['line'],5)   # moved down
  got=f(['    y = 2'],A,B,3,'def a():\n    x = compute(1)\n    y = 3\n    z = 4\n    return x\n'); self.assertEqual((got['state'],got['line'],got['now']),('changed',3,['    y = 3','    z = 4']))
  self.assertEqual(f(['    y = 2'],A,B,3,'def a():\n    x = compute(1)\n    return x\n')['state'],'gone')
  self.assertEqual(f(['    y = 2'],A,B,3,'nothing of it\n')['state'],'gone'); self.assertEqual(f(['x'],[],[],1,None)['state'],'gone'); self.assertEqual(f(['x'],[],[],1,'')['state'],'gone')
  self.assertEqual(f(['}'],['  a();','  b();'],['','run();'],3,'}\n}\n  a();\n  b();\n}\n\nrun();\n')['line'],5)   # a lone brace goes by its neighbours
  self.assertEqual(f(['return total_price(order, currency)'],[],[],1,'x\ny\nreturn total_price(order, "USD")\n')['state'],'changed')   # everything around it is new
 def test_lines_that_stand_everywhere_are_told_apart_by_their_neighbours(self):
  rows=['}','','end']*3000; rows[8000:8000]=['only here','x = 1','}','y = 2']; f='\n'.join(rows)+'\n'
  self.assertEqual(self.place(['}'],['only here','x = 1'],['y = 2'],20,f)['line'],8003); self.assertEqual(self.place(['}'],['only here','x = 1'],[],20,f)['line'],8003)
  self.assertEqual(self.place(['z = 3'],['only here','x = 1'],['y = 2'],20,f),dict(state='changed',line=8003,lines=1,now=['}'])); self.assertEqual(self.place(['','end','}'],['}'],['','end'],5002,f)['line'],5003)
 def test_many_notes_on_a_very_large_file_are_placed_in_one_pass(self):
  body='\n'.join('row' if i%2 else '}' for i in range(120000))+'\n'; self.put({'a.py':body}); self.put({'a.py':body+'q\n'}); kw=dict(project_id=self.p,a=1)
  one=store.review_note_save('N',path='a.py',line=1000,**kw)['id']
  with store.connect() as c:
   r=dict(c.execute('SELECT * FROM review_notes WHERE id=?',(one,)).fetchone())
   for i in range(299): c.execute(f"INSERT INTO review_notes({','.join(r)}) VALUES({','.join('?'*len(r))})",tuple(dict(r,id=f'{one}_{i}',line=1002+i*2).values()))
  for text in (body,body.replace('row','raw')):
   self.put({'a.py':text+'z\n'}); t=time.time(); got=store.review_guide(**kw)['notes']; self.assertEqual(len(got),300); self.assertLess(time.time()-t,12)
  self.assertEqual({n['place']['state'] for n in got},{'gone'})
 def test_what_a_note_may_be(self):
  self.put({'a.py':'x = 1\nz = 1\n'}); self.put({'a.py':'x = 2\nz = 1\n','p.png':b'\x00\x01'}); kw=dict(project_id=self.p,a=1)
  for bad in (dict(note=' ',path='a.py',line=1),dict(note='x'*2001,path='a.py',line=1),dict(note='x',path='a.py',line=9),dict(note='x',path='a.py',line=0),dict(note='x',path='a.py',line=1,lines=41),dict(note='x',path='no.py',line=1),dict(note='x',path='p.png',line=1),dict(note='x',path='a.py',line=1,side='left'),dict(note='x',id='rn_none')):
   with self.assertRaises(ValueError,msg=str(bad)): store.review_note_save(**dict(kw,**bad))
  n=store.review_note_save('half an emoji '+chr(0xd83d),path='a.py',line=1,side='old',**kw); json.dumps(n).encode(); self.assertEqual(n['quote'],['x = 1'])
  store.review_note_save('better words',id=n['id']); [d]=store.review_guide(**kw)['notes']; self.assertEqual((d['note'],d['state'],d['side']),('better words','draft','old'))
  self.put({'a.py':'# first\nx = 2\nz = 1\n'}); self.assertEqual(store.review_guide(**kw)['notes'][0]['place']['state'],'same')   # the old side stays what it was
  with self.assertRaisesRegex(ValueError,'not there any more'): store.review_note_delete(n['id'],_actor=dict(user='u_x',role='owner',name='X',key='k'))
  store.review_note_delete(n['id']); self.assertEqual(store.review_guide(**kw)['notes'],[])
 def test_your_own_save_has_no_agent_and_the_notes_can_start_a_task(self):
  self.put({'a.py':'x = 1\n'}); self.put({'a.py':'x = 2\n'}); kw=dict(project_id=self.p,a=1); n=store.review_note_save('Make it 3',path='a.py',line=1,**kw)
  self.assertEqual(n['answer']['how'],'none'); self.assertIn('saved in the portal',n['answer']['why'])
  with self.assertRaisesRegex(ValueError,'Start a task'): store.review_notes_send([n['id']],**kw)
  self.assertEqual(store.review_guide(**kw)['notes'][0]['state'],'draft')   # nothing was lost
  got=store.review_notes_send([n['id']],start_task=True,**kw); t=store.board_task_get('web',got['tasks'][0]); self.addCleanup(lambda: store.board_task_set(t['id'],status='cancelled'))
  self.assertEqual((t['project'],t['kind']),(self.p,'product')); self.assertIn('Make it 3',t['detail']); self.assertIn('a.py, line 1',t['detail']); self.assertEqual(store.review_guide(**kw)['notes'][0]['board_task'],t['id'])
 def test_a_message_too_long_says_how_many_fit(self):
  body='\n'.join('value_%d = %s'%(i,'z'*200) for i in range(60))+'\n'; self.put({'a.py':'x\n'}); self.put({'a.py':body}); kw=dict(project_id=self.p,a=1)
  ids=[store.review_note_save('note %d '%i+'w'*300,path='a.py',line=i*4+1,**kw)['id'] for i in range(12)]
  with store.connect() as c: got=[dict(r) for r in c.execute('SELECT * FROM review_notes WHERE project=? ORDER BY line',(self.p,))]
  with self.assertRaisesRegex(ValueError,r'The first \d+ fit'): rn.rvn_message(got)
  self.assertLessEqual(len(rn.rvn_message(got[:3])),4000); self.assertEqual(len(ids),12)

class LineNoteBoardTests(_Work):
 def test_notes_on_a_tasks_work_go_to_its_agent_and_show_what_became_of_them(self):
  self.roster(review='off'); tid=self.add('Change the app'); self.go(tid,'Changed src/app.py.',[dict(path='src/app.py',old='x=1',new='x=2')])
  save(self.p,{'README.md':'# Mine\n'},'my own save')   # someone else's save in between
  g=store.review_guide(task=tid); self.assertEqual(order(g),['src/app.py']); self.assertEqual((g['answer']['how'],g['answer']['task']),('task',tid))
  n=store.review_note_save('Make it 5, please',path='src/app.py',line=1,task=tid); got=store.review_notes_send([n['id']],task=tid); self.assertEqual((got['how'],got['held']),(['task'],''))
  t=_t(tid); self.assertEqual(t['status'],'todo'); self.assertIn('Make it 5, please',t['fix']); self.assertIn('src/app.py, line 1',t['fix'])
  store.board_tick(); self.assertEqual(store.review_guide(task=tid)['notes'][0]['outcome'],'')   # the agent has it, no new version yet
  time.sleep(.02); self.go(tid,'Changed src/app.py.',[dict(path='src/app.py',old='x=2',new='x=5')])
  [x]=store.review_guide(task=tid)['notes']; self.assertEqual((x['outcome'],x['place']['now']),('changed',['x=5']))
  self.assertEqual([x['outcome'] for x in store.review_guide(project_id=self.p,a=3)['notes']],['changed'])   # and where History compares the revision
 def test_a_comparison_finds_the_task_behind_a_revision(self):
  self.roster(review='off'); tid=self.add('Fix it'); self.go(tid,'Changed src/app.py.',[dict(path='src/app.py',old='x=1',new='x=2')]); save(self.p,{'README.md':'# Mine\n'},'my own save')
  kw=dict(project_id=self.p,a=1); one=store.review_note_save('a',path='src/app.py',line=1,**kw); two=store.review_note_save('b',path='README.md',line=1,**kw)
  self.assertEqual((one['answer']['how'],one['answer']['task'],two['answer']['how']),('task',tid,'none'))
  with self.assertRaisesRegex(ValueError,'no agent waits'): store.review_notes_send([one['id'],two['id']],**kw)
  store.review_notes_send([one['id']],**kw); self.assertIn('Note: a',_t(tid)['fix'])
  store.board_task_set(tid,status='cancelled'); self.assertIn('cancelled',store.review_note_save('c',path='src/app.py',line=1,**kw)['answer']['why'])
 def test_a_change_that_waits_for_a_yes_holds_its_agent_and_the_answer_says_so(self):
  self.roster(review='off'); store.board_settings_set(merge_reviewed=False); self.addCleanup(lambda: store.board_settings_set(merge_reviewed=True))
  tid=self.add('Fix the page'); hid=_t(tid)['handoff']; key=self.key_for(hid); store.prompt_handoff_claim(key,hid)
  ch=store.propose_change(self.p,1,'Fix',[dict(path='src/app.py',old='x=1',new='x=2')],auth=key,worker_handoff=hid)['id']; store.prompt_handoff_reply(key,hid,'Staged.'); store.board_tick()
  g=store.review_guide(item=ch); self.assertEqual((g['scope'],g['answer']['held']),('task:'+tid,ch)); self.assertEqual(store.review_guide(task=tid)['version'],g['version'])   # the task and the decision show the same version
  n=store.review_note_save('Make it 3',path='src/app.py',line=1,item=ch); got=store.review_notes_send([n['id']],item=ch); self.assertEqual(got['held'],ch)
  self.assertIn('Changes requested',' '.join(h['what'] for h in store.decision_page(ch)['history'])); self.assertEqual(store.decision_page(ch)['state'],'open')   # nothing was decided by it
  import sqlite3
  m=store.review_note_save('Why not 4?',path='src/app.py',line=1,item=ch)
  with unittest.mock.patch('hubstore.decision_inbox.decision_request_changes',side_effect=sqlite3.OperationalError('database is locked')): self.assertEqual(store.review_notes_send([m['id']],item=ch)['sent'],1)
  self.assertEqual({x['state'] for x in store.review_guide(item=ch)['notes']},{'sent'})   # the reply went out once, so nobody sends it again
  store.board_tick(); self.assertNotIn('Make it 3',_t(tid)['fix'])
  store.approval_decline(ch); store.board_tick(); store.board_tick(); self.assertIn('Make it 3',_t(tid)['fix']); self.assertIn(_t(tid)['status'],('todo','underway'))   # declined: the agent goes on with the notes

class GuidePeopleTests(AdminBase):
 def test_who_reads_marks_and_sends_over_http(self):
  web=lambda op,ok=200,**a: (lambda r: (self.assertEqual(r.status_code,ok,(op,r.text)),r.json())[1])(self.http.post('/api/rpc',json=dict(op=op,args=a),headers=self.web))
  save(self.p,{'a.txt':'b\n'}); save(self.q,{'q.txt':'r\n'}); kw=dict(project_id=self.p,a=1)
  g=web('review_guide',**kw); f=g['sections'][0]['files'][0]; web('review_mark',files=[dict(path=f['path'],sig=f['sig'])],**kw); self.assertEqual(web('review_guide',**kw)['counts']['read'],1)   # the hub's own account, which has no key: device None
  aud,aud_u=self.make_admin('gaud-'+self.t,'auditor',('hub-members','proj-a')); sec,_=self.make_admin('gsec-'+self.t,'security',('hub-members','proj-a')); ppl,_=self.make_admin('gppl-'+self.t,'people'); plain=self.session('gpl-'+self.t,('hub-members','proj-a'))
  self.assertEqual(self.me(aud,'review_guide',**kw).json()['counts']['read'],0)   # their own marks
  self.assertEqual(self.me(aud,'review_guide',project_id=self.q,a=1).status_code,403)   # a narrower admin reads only the projects they are in
  self.assertEqual((self.me(ppl,'review_guide',**kw).status_code,self.me(plain,'review_guide',**kw).status_code),(403,400))
  n=self.me(aud,'review_note_save',note='Why?',path='a.txt',line=1,**kw).json(); self.assertEqual(web('review_guide',**kw)['notes'],[])
  self.assertEqual(self.me(aud,'review_notes_send',ids=[n['id']],**kw).status_code,403); self.assertEqual(self.me(sec,'revision_name_set',project_id=self.p,revision=1,name='x').status_code,403)
  m=self.me(sec,'review_note_save',note='Why?',path='a.txt',line=1,**kw).json(); r=self.me(sec,'review_notes_send',ids=[m['id']],start_task=True,**kw); self.assertEqual(r.status_code,403); self.assertIn('an owner sends them',r.json()['error'])
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='review_guide',args=dict(_actor=dict(user=aud_u),**kw)),headers=self.web).json()['counts']['read'],1)   # nobody names another person
  export=json.loads(store.person_export(aud_u)['content']); self.assertEqual([x['note'] for x in export['review_notes']],['Why?'])
 def test_a_decided_change_is_read_by_who_may_read_its_project(self):
  k=store.tokens_create('Ag '+self.t)['id']; aud,_=self.make_admin('gdec-'+self.t,'auditor',('hub-members','proj-a')); ch=store.propose_change(self.q,1,'Secret',[dict(path='q.txt',content='private words\n')],auth=k)['id']
  self.assertEqual(self.me(aud,'review_guide',item=ch).status_code,200)   # while it waits it is in Approvals, which every admin role reads
  self.assertEqual(self.me(aud,'review_drafts',items=[ch]).json(),dict(drafts=0)); store.approval_approve(ch)
  for op,a in (('review_guide',{}),('review_file',dict(path='q.txt')),('review_mark',dict(files=[dict(path='q.txt',sig='0'*32)])),('review_note_save',dict(note='x',path='q.txt',line=1))):
   r=self.me(aud,op,item=ch,**a); self.assertEqual(r.status_code,403,op); self.assertNotIn('private words',r.text)
  self.assertEqual(store.review_guide(item=ch)['kind'],'change')
 def test_a_maintainer_reads_what_waits_for_their_yes_on_their_own_page(self):
  self.admin('approval_rule_set',kind='approvals_by',mode='maintainers'); self.addCleanup(lambda: (store.hub_mode_set('multi'),store.approval_rule_set('approvals_by',mode='owner'),store.hub_mode_set('single')))
  mia=self.session('gmia-'+self.t,('hub-maint','proj-a-maint')); eve=self.session('geve-'+self.t,('hub-members','proj-a')); k=store.tokens_create('Agent '+self.t)['id']
  ch=store.propose_change(self.p,1,'New a',[dict(path='a.txt',content='new\n')],auth=k)['id']; self.addCleanup(lambda: store.proposal_withdraw(ch,auth=k))
  r=self.me(mia,'me_review_guide',id=ch); self.assertEqual(r.status_code,200,r.text); g=r.json(); f=g['sections'][0]['files'][0]; self.assertNotIn('notes',g)
  self.assertEqual(self.me(mia,'me_review_mark',id=ch,files=[dict(path=f['path'],sig=f['sig'])]).status_code,200); self.assertEqual(self.me(mia,'me_review_guide',id=ch).json()['counts']['read'],1)
  self.assertIn('+new',self.me(mia,'me_review_file',id=ch,path='a.txt').json()['diff'])
  for op,a in (('me_review_guide',{}),('me_review_file',dict(path='a.txt')),('me_review_mark',dict(files=[dict(path='a.txt',sig=f['sig'])]))): self.assertGreaterEqual(self.me(eve,op,id=ch,**a).status_code,400,op)
  self.assertGreaterEqual(self.me(mia,'me_review_guide',id='change:other').status_code,400)
 def test_wiring(self):
  from hubstore import access, admins
  for op in ('review_guide','review_file','review_mark','review_note_save','review_note_delete','review_drafts','review_notes_send','revision_name_set'): self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertIn(op,admins.ADMIN_ACTOR_OPS)
  self.assertNotIn('review_notes_send',operations.UNAUDITED); self.assertTrue({'me_review_guide','me_review_file','me_review_mark'}<=set(sso_ops.PERSON)&access.READ_OPS)

class RevisionNameTests(_P):
 def test_a_name_shows_is_found_and_keeps_the_revision(self):
  for i in range(6): self.put({'a.txt':f'{i}\n'})
  word='professor'+self.t
  self.assertEqual(store.revision_name_set(self.p,2,f'  sent to my\n {word} ')['name'],f'sent to my {word}')
  self.assertEqual({h['revision']:h.get('name') for h in store.get_project(self.p)['history']}[2],f'sent to my {word}'); self.assertEqual([h.get('name') for h in store.project_history(self.p,3,1)['history']],[f'sent to my {word}'])
  [hit]=store.search_everything(word)['groups']['notes']; self.assertEqual((hit['revision'],hit['label']),(2,f'sent to my {word}'))
  with unittest.mock.patch('hubstore.search_all.SEARCH_SCAN',1): self.assertEqual(len(store.search_everything(word)['groups']['notes']),1)   # however old it is
  dry=store.checkpoints_prune(self.p,2); self.assertEqual((dry['revisions'],dry['named_kept']),(3,1)); done=store.checkpoints_prune(self.p,2,dry_run=False); self.assertEqual(done['revisions'],3)
  self.assertEqual(store.read_file(self.p,'a.txt',2)['text'],'1\n')
  with self.assertRaisesRegex(ValueError,'pruned'): store.revision_name_set(self.p,1,'x')
  with self.assertRaisesRegex(ValueError,'already has that name'): store.revision_name_set(self.p,6,f'SENT to my {word}')
  for bad in ((9,'x'),(0,'x'),(True,'x'),(2,'x'*81),(2,5)):
   with self.assertRaises(ValueError): store.revision_name_set(self.p,*bad)
  store.revision_name_set(self.p,2,f'sent to my {word}')   # the same again is fine
  self.assertEqual(json.loads(store.project_export(self.p)['content'])['revision_names'][0]['revision'],2)
  store.revision_name_set(self.p,2,''); self.assertEqual(store.search_everything(word)['counts']['notes'],0); self.assertEqual(store.checkpoints_prune(self.p,2,dry_run=False)['revisions'],1)
 def test_the_weekly_pass_keeps_it_too(self):
  for i in range(5): self.put({'a.txt':f'{i}\n'})
  with store.connect() as c: c.execute('UPDATE checkpoints SET created=? WHERE project=? AND revision<5',(time.time()-90*86400,self.p))
  store.retention_set(self.p,True) if 'retention_set' in dir(store) else None; store.revision_name_set(self.p,2,'v1 '+self.t)
  store.checkpoints_prune(self.p,1,dry_run=False,weekly=True); left={h['revision'] for h in store.get_project(self.p)['history'] if not h.get('pruned')}; self.assertIn(2,left); self.assertNotIn(1,left)

@unittest.skipUnless(_shutil.which('node'),'node is not installed')
class GuidePageTests(unittest.TestCase):
 """The page's part (static/js/guided-review.js, file-views.js) against a stand-in page."""
 def node(self,name):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/name)],capture_output=True,text=True,timeout=180); self.assertEqual(r.returncode,0,r.stdout+r.stderr); return r.stdout
 def test_the_guided_review(self): self.assertIn('guided review: ok',self.node('guided_review_test.js'))
 def test_tables_notebooks_and_pdfs(self): self.assertIn('file views: ok',self.node('file_views_test.js'))
