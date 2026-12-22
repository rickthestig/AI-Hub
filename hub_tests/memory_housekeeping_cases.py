"""Memory housekeeping (hub 1.215.0; hubstore/memory_keep.py, static/js/memory-keep.js, portal_tests/memory_housekeeping_test.js): rename a
memory, move it between hub-wide and a project or between projects, one action on several (delete with one undo, mark still true, move), and
import with a preview that replaces nothing unseen. A rename or move keeps the text, the date and the freshness marks; a name in use is
refused; legal holds and the secret checks apply; the operations are the owners' in the portal and are written to the audit trail."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, shutil, subprocess, unittest
import store
from hubstore import memory_keep as mk, secret_checks as sc
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
from hub_tests.secret_check_cases import gh, _reset as _secrets_reset
__all__=['MemoryKeepStoreTests','MemoryKeepPeopleTests','MemoryKeepPageTests']

def _row(project_id,name,hub_wide=False):
 """One memory as the portal lists it (the catalog row, whole), or None."""
 got=[r for r in store.memory_catalog() if r['name']==name and (r['hub_wide'] if hub_wide else (not r['hub_wide'] and r['project_id']==project_id))]
 return got[0] if got else None
def _facts(r): return {k:r[k] for k in ('body','updated','used','uses','reviewed','touched','stale')}
def _ref(project_id,name,hub_wide=False): return dict(project_id='' if hub_wide else project_id,name=name,hub_wide=hub_wide)
def _empty():
 with store.connect() as c: c.execute('DELETE FROM undo_bin')

class MemoryKeepStoreTests(unittest.TestCase):
 def setUp(self):
  single(); _empty(); self.t=tag(); self.addCleanup(_empty)
  self.p=store.create_project('Keep one '+self.t)['id']; self.q=store.create_project('Keep two '+self.t)['id']
 def used(self,project_id,name,hub_wide=False):
  """Give a memory a history: found by a search once and confirmed once, and an older date."""
  store.memory_search(project_id,name); store.memory_review(project_id,name,hub_wide)
  with store.connect() as c:
   if hub_wide: c.execute('UPDATE hub_memories SET updated=? WHERE name=?',(1700000000.25,name))
   else: c.execute('UPDATE memories SET updated=? WHERE project=? AND name=?',(1700000000.25,project_id,name))
 def test_rename_keeps_the_text_the_date_and_the_history(self):
  n='build-'+self.t; store.memory_save(self.p,n,'Run make test'); self.used(self.p,n); before=_row(self.p,n)
  self.assertEqual((before['uses'],bool(before['reviewed'])),(1,True))
  got=store.memory_rename(self.p,n,'  how-to-build-'+self.t+' ')
  new='how-to-build-'+self.t
  self.assertEqual((got['renamed'],got['name'],got['was'],got['project_id'],got['hub_wide']),(True,new,n,self.p,False))
  self.assertIsNone(_row(self.p,n)); after=_row(self.p,new)
  self.assertEqual(_facts(after),_facts(before))   # no second memory, and nothing about it changed but the name
  self.assertEqual([r['name'] for r in store.memory_search(self.p) if not r['hub_wide']],[new])
  with store.connect() as c: self.assertEqual(c.execute('SELECT count(*) FROM memory_marks WHERE scope=?',(self.p,)).fetchone()[0],1)
  # a hub-wide one keeps its author too
  key=store.tokens_create('Keep author '+self.t)['id']; h='pref-'+self.t
  store.memory_save('',h,'Prefers tabs',hub_wide=True,author=key); self.used('',h,True); before=_row('',h,True)
  store.memory_rename('',h,h+'-2',hub_wide=True); after=_row('',h+'-2',True)
  self.assertEqual((after['author'],_facts(after)),('Keep author '+self.t,_facts(before))); self.assertIsNone(_row('',h,True))
  store.memory_delete('',h+'-2',hub_wide=True)
 def test_a_rename_is_refused_with_a_reason(self):
  store.memory_save(self.p,'a','one'); store.memory_save(self.p,'b','two'); store.memory_save(self.q,'b','elsewhere')
  with self.assertRaisesRegex(ValueError,f'A memory named "b" already exists in the project Keep one {self.t}. Pick another name'): store.memory_rename(self.p,'a','b')
  self.assertEqual((_row(self.p,'a')['body'],_row(self.p,'b')['body']),('one','two'))   # neither changed
  store.memory_rename(self.q,'b','a')   # the same name in another scope is no clash
  for args,why in (((self.p,'a','a'),'already its name'),((self.p,'missing','x'),'Memory not found'),((self.p,'a',''),'Supply a name'),((self.p,'a','x'*161),'Supply a name'),
                   (('nope-'+self.t,'a','x'),'Project not found'),(('','a','x'),'hub_wide=true')):
   with self.assertRaisesRegex(ValueError,why,msg=args): store.memory_rename(*args)
  h='hw-'+self.t; store.memory_save('',h,'x',hub_wide=True); store.memory_save('',h+'-b','y',hub_wide=True)
  with self.assertRaisesRegex(ValueError,'already exists in the hub-wide memories'): store.memory_rename('',h,h+'-b',hub_wide=True)
  for n in (h,h+'-b'): store.memory_delete('',n,hub_wide=True)
 def test_move_between_hub_wide_and_projects(self):
  n='rule-'+self.t; store.memory_save(self.p,n,'Deploy on Fridays only'); self.used(self.p,n); before=_row(self.p,n)
  got=store.memory_move(self.p,n,to_project_id='',to_hub_wide=True)
  self.assertEqual((got['moved'],got['project_id'],got['hub_wide'],got['was']),(True,'',True,dict(project_id=self.p,hub_wide=False)))
  self.assertIsNone(_row(self.p,n)); hub=_row('',n,True); self.assertEqual(_facts(hub),_facts(before)); self.assertEqual(hub['author'],'web')
  self.assertIn(n,[r['name'] for r in store.memory_search(self.q)])   # every project reads it now (no words asked for, so it does not count as found)
  store.memory_move('',n,hub_wide=True,to_project_id=self.q)
  self.assertIsNone(_row('',n,True)); self.assertEqual(_facts(_row(self.q,n)),_facts(before)); self.assertNotIn(n,[r['name'] for r in store.memory_search(self.p)])
  store.memory_move(self.q,n,to_project_id=self.p)
  self.assertEqual(_facts(_row(self.p,n)),_facts(before)); self.assertIsNone(_row(self.q,n))
  with store.connect() as c: self.assertEqual([tuple(r) for r in c.execute('SELECT scope,name FROM memory_marks WHERE name=?',(n,))],[(self.p,n)])
  # refused, and nothing moved
  store.memory_save(self.q,n,'Another with that name')
  with self.assertRaisesRegex(ValueError,f'already exists in the project Keep two {self.t}'): store.memory_move(self.p,n,to_project_id=self.q)
  for args,kw,why in (((self.p,n),dict(to_project_id=self.p),'already there'),((self.p,n),dict(to_project_id='nope-'+self.t),'Project not found'),
                      ((self.p,'missing'),dict(to_project_id=self.q),'Memory not found'),((self.p,n),dict(),'hub_wide=true'),((self.p,n),dict(to_project_id=self.q,to_hub_wide=True),'not both')):
   with self.assertRaisesRegex(ValueError,why,msg=kw): store.memory_move(*args,**kw)
  self.assertEqual((_row(self.p,n)['body'],_row(self.q,n)['body']),('Deploy on Fridays only','Another with that name'))
 def test_a_kept_lesson_follows_its_memory(self):
  with store.connect() as c: c.execute('DELETE FROM board_lessons')
  def clean():
   with store.connect() as c: c.execute('DELETE FROM board_lessons')
  self.addCleanup(clean); n='Lesson: check empty lists'
  store.memory_save(self.p,n,'Check for an empty list before drawing the table.')
  with store.connect() as c:
   c.execute("INSERT INTO board_lessons(id,project,source,title,notes,name,text,target,words,seen,examples,state,at,last,decided) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
    ('ls_'+self.t,self.p,'review','A task','FIX',n,'x','memory','',1,'[]','accepted',1.0,1.0,2.0))
   lines=lambda pid: store.lesson_lines(c,pid)
   self.assertIn('empty list',' '.join(lines(self.p)))
  store.memory_rename(self.p,n,'Empty lists')
  with store.connect() as c: self.assertIn('empty list',' '.join(store.lesson_lines(c,self.p)))   # still named in the board's prompts
  store.memory_move(self.p,'Empty lists',to_project_id=self.q)
  with store.connect() as c:
   self.assertEqual(store.lesson_lines(c,self.p),[]); self.assertIn('empty list',' '.join(store.lesson_lines(c,self.q)))
  store.memory_move(self.q,'Empty lists',to_project_id='',to_hub_wide=True)
  with store.connect() as c:
   self.assertIn('empty list',' '.join(store.lesson_lines(c,self.p)))   # hub-wide: every project's prompts
   self.assertEqual(tuple(c.execute('SELECT name,target FROM board_lessons WHERE id=?',('ls_'+self.t,)).fetchone()),('Empty lists','hub_memory'))
  store.memory_delete('','Empty lists',hub_wide=True)
 def test_legal_holds(self):
  store.memory_save(self.p,'held','Covered text'); store.memory_save(self.q,'free','Other'); store.memory_save(self.p,'second','More')
  hold=store.legal_hold_place('project',self.p,'Matter '+self.t); self.addCleanup(store.legal_hold_end,hold['id'],'Test over')
  # leaving a held project is a delete there: refused, alone and in a batch, and the memory stays
  with self.assertRaises(store.Held): store.memory_move(self.p,'held',to_project_id=self.q)
  with self.assertRaises(store.Held): store.memory_move(self.p,'held',to_project_id='',to_hub_wide=True)
  got=store.memory_batch('move',[_ref(self.p,'held'),_ref(self.q,'free')],to_project_id='',to_hub_wide=True)
  self.assertEqual([d['name'] for d in got['done']],['free']); self.assertIn('legal hold',got['failed'][0]['why']); self.assertEqual(got['failed'][0]['name'],'held')
  got=store.memory_batch('delete',[_ref(self.p,'held'),_ref(self.p,'second'),_ref('','free',True)],undo=True)
  self.assertEqual([d['name'] for d in got['done']],['free']); self.assertEqual(sorted(f['name'] for f in got['failed']),['held','second'])
  self.assertTrue(all('legal hold' in f['why'] for f in got['failed'])); self.assertEqual(_row(self.p,'held')['body'],'Covered text')
  with store.connect() as c: self.assertEqual([r['label'] for r in c.execute('SELECT label FROM undo_bin')],['free'])   # nothing of the held project reached the bin
  store.undo_restore(got['undo'])
  # a rename inside the held project is allowed, like saving over a memory, and the hold keeps the row as it was
  store.memory_rename(self.p,'held','held-renamed')
  with store.connect() as c: kept=[json.loads(r['row']) for r in c.execute("SELECT row FROM hold_copies WHERE tbl='memories' AND project=?",(self.p,))]
  self.assertIn(('held','Covered text'),[(k['name'],k['body']) for k in kept])
  # moving a memory into a held project only adds
  store.memory_move('','free',hub_wide=True,to_project_id=self.p); self.assertEqual(_row(self.p,'free')['body'],'Other')
 def test_one_action_on_several(self):
  for n in ('a','b','c'): store.memory_save(self.p,n,'text '+n)
  h='hub-'+self.t; store.memory_save('',h,'hub text',hub_wide=True); self.used(self.p,'a')
  before={n:_row(self.p,n) for n in ('a','b')}; before[h]=_row('',h,True)
  items=[_ref(self.p,'a'),_ref(self.p,'b'),_ref('',h,True),_ref(self.p,'a'),_ref(self.p,'missing')]   # one named twice, one not there
  got=store.memory_batch('delete',items,undo=True)
  self.assertEqual((got['action'],got['count'],[d['name'] for d in got['done']]),('delete',3,['a','b',h]))
  self.assertEqual([(f['name'],f['why']) for f in got['failed']],[('missing','Memory not found')]); self.assertTrue(got['changed'].startswith('deleted 3: a, b'))
  self.assertEqual([r['name'] for r in store.memory_catalog() if r['project_id']==self.p],['c']); self.assertIsNone(_row('',h,True))
  back=store.undo_restore(got['undo'])   # ONE undo for the batch
  self.assertEqual((back['count'],back['restored'],back['left']),(3,'3 memories',[]))
  self.assertEqual({n:_row(self.p,n) for n in ('a','b')}|{h:_row('',h,True)},before)
  with self.assertRaisesRegex(ValueError,'too late'): store.undo_restore(got['undo'])
  # a batch whose undo finds one name taken again brings back the rest and says which stayed deleted
  got=store.memory_batch('delete',[_ref(self.p,'a'),_ref(self.p,'b')],undo=True); store.memory_save(self.p,'b','saved again')
  back=store.undo_restore(got['undo']); self.assertEqual((back['names'],[x['name'] for x in back['left']]),(['a'],['b'])); self.assertEqual(_row(self.p,'b')['body'],'saved again')
  # without undo nothing is kept
  plain=store.memory_batch('delete',[_ref(self.p,'c')]); self.assertNotIn('undo',plain); self.assertIsNone(_row(self.p,'c'))
  # still true
  got=store.memory_batch('review',[_ref(self.p,'b'),_ref('',h,True),_ref(self.p,'gone')])
  self.assertEqual((got['count'],[f['name'] for f in got['failed']]),(2,['gone'])); self.assertTrue(_row(self.p,'b')['reviewed'] and _row('',h,True)['reviewed'])
  # move: the ones that can go do, the rest say why
  store.memory_save(self.q,'b','already in two')
  got=store.memory_batch('move',[_ref(self.p,'a'),_ref(self.p,'b'),_ref('',h,True),_ref(self.q,'b')],to_project_id=self.q)
  self.assertEqual(sorted(d['name'] for d in got['done']),['a',h]); why={f['name']+('/q' if f['project_id']==self.q else ''):f['why'] for f in got['failed']}
  self.assertIn('already exists in the project Keep two',why['b']); self.assertEqual(why['b/q'],'It is already there')
  self.assertEqual(_facts(_row(self.q,'a')),_facts(before['a'])); self.assertEqual(_row(self.q,h)['body'],'hub text'); self.assertEqual(_row(self.p,'b')['body'],'saved again')
  for bad,why in ((('erase',[_ref(self.p,'b')]),'action is one of'),(('delete',[]),'Name 1 to 500'),(('delete','x'),'Name 1 to 500'),(('delete',[_ref(self.p,'b')]*0+[7]),'named as'),
                  (('delete',[dict(name='b')]),'hub_wide=true'),(('delete',[_ref(self.p,'n%d'%i) for i in range(501)]),'Name 1 to 500'),(('move',[_ref(self.p,'b')]),'hub_wide=true')):
   with self.assertRaisesRegex(ValueError,why,msg=bad[0]): store.memory_batch(*bad)
  with self.assertRaisesRegex(ValueError,'true or false'): store.memory_batch('delete',[_ref(self.p,'b')],undo=1)
 def test_import_shows_first_and_replaces_only_what_was_ticked(self):
  store.memory_save(self.p,'there','The text on the hub'); store.memory_save(self.p,'equal','Same on both sides')
  h='imp-'+self.t
  items=[dict(name=h,body='A new hub-wide fact',hub_wide=True,project_id=''),dict(name='there',body='The text in the file',project_id=self.p),
         dict(name='equal',body='Same on both sides',project_id=self.p,hub_wide=False),dict(name='lost',body='x',project_id='nope-'+self.t),
         dict(name='',body='no name',hub_wide=True),dict(name='empty',body='  ',project_id=self.p),dict(name='long',body='x'*12001,project_id=self.p),
         dict(name=h,body='the same memory again',hub_wide=True),'not a memory',dict(name='both',body='x',project_id=self.p,hub_wide=True)]
  before=store.memory_catalog()
  plan=store.memory_import(items,dry_run=True)
  self.assertEqual([r['outcome'] for r in plan['items']],['add','replace','same']+['refused']*7)
  self.assertEqual(plan['counts'],dict(add=1,replace=1,same=1,refused=7)); self.assertTrue(plan['dry_run'])
  whys=[r.get('why','') for r in plan['items'][3:]]
  for i,word in enumerate(('no such project','Supply a name','1 to 12000','1 to 12000','twice','Each memory is','not both')): self.assertIn(word,whys[i],whys)
  self.assertEqual(store.memory_catalog(),before)   # a preview writes nothing
  # without a tick the memory that is there stays; the new one is added
  got=store.memory_import(items[:3])
  self.assertEqual([(r['name'],r['outcome']) for r in got['items']],[(h,'added'),('there','kept'),('equal','same')]); self.assertEqual(got['changed'],'added 1, replaced 0')
  self.assertEqual(_row(self.p,'there')['body'],'The text on the hub'); self.assertEqual(_row('',h,True)['body'],'A new hub-wide fact')
  # ticked: replaced, and only that one
  got=store.memory_import(items[:3],replace=[_ref(self.p,'there')])
  self.assertEqual([(r['name'],r['outcome']) for r in got['items']],[(h,'same'),('there','replaced'),('equal','same')])
  self.assertEqual(_row(self.p,'there')['body'],'The text in the file')
  # a tick for something the file does not hold does nothing
  got=store.memory_import([items[0]],replace=[_ref(self.p,'equal')]); self.assertEqual(got['counts'],dict(same=1)); self.assertEqual(_row(self.p,'equal')['body'],'Same on both sides')
  for bad,why in ((([],),'1 to 500'),((['x']*501,),'1 to 500'),((items[:1],'there'),'replace is a list'),((items[:1],[7]),'named as')):
   with self.assertRaisesRegex(ValueError,why): store.memory_import(*bad)
  with self.assertRaisesRegex(ValueError,'true or false'): store.memory_import(items[:1],dry_run='yes')
  store.memory_delete('',h,hub_wide=True)
 def test_the_secret_checks_read_what_is_imported_moved_or_renamed(self):
  self.addCleanup(_secrets_reset); _secrets_reset(); secret=gh(); n='creds-'+self.t
  plan=store.memory_import([dict(name=n,body='the token is '+secret,project_id=self.p)],dry_run=True)
  self.assertEqual(plan['items'][0]['outcome'],'add'); self.assertTrue(plan['items'][0]['warnings'])   # the preview already says so
  got=store.memory_import([dict(name=n,body='the token is '+secret,project_id=self.p)])
  self.assertEqual(got['items'][0]['outcome'],'added'); self.assertTrue(got['secrets']); self.assertNotIn(secret,json.dumps(got))   # warned like any save in the portal, never echoed
  moved=store.memory_move(self.p,n,to_project_id='',to_hub_wide=True); self.assertTrue(moved['secrets']); self.assertEqual(moved['secrets'][0]['field'],'body')
  batch=store.memory_batch('move',[_ref('',n,True)],to_project_id=self.q); self.assertTrue(batch['secrets']); self.assertEqual(batch['count'],1)
  renamed=store.memory_rename(self.q,n,'key '+secret); self.assertEqual(renamed['secrets'][0]['field'],'name')
  self.assertNotIn(secret,json.dumps([moved,batch,{k:v for k,v in renamed.items() if k not in ('name','changed')}]))
  # a save by a key is refused when the owner says so; the portal's own operations are warned at most, as memory_save is for the portal
  store.secret_check_settings_set({'memories':'refuse'}); key=store.tokens_create('Keep key '+self.t)['id']
  with self.assertRaises(sc.SecretRefused): store.memory_save(self.p,'agent-'+self.t,'token '+gh(),author=key)
  self.assertEqual(store.memory_import([dict(name='portal-'+self.t,body='token '+gh(),project_id=self.p)])['items'][0]['outcome'],'added')
 def test_the_operations_are_registered(self):
  from hubweb.operations import ADMIN, OPS, DEVICE, UNAUDITED
  from hubweb import audit_web
  from hubstore import admins as adm
  for op in ('memory_rename','memory_move','memory_batch','memory_import'):
   self.assertIs(ADMIN[op],getattr(store,op)); self.assertNotIn(op,OPS); self.assertNotIn(op,DEVICE); self.assertNotIn(op,UNAUDITED)
   self.assertEqual(audit_web.kind_of(op,{}),'change')
   self.assertTrue(adm.admin_may('owner',op))
   for role in ('security','people','auditor'): self.assertFalse(adm.admin_may(role,op),(role,op))   # deny by default: owners only
  self.assertEqual(audit_web.kind_of('memory_import',{'dry_run':True}),'read')   # a preview changes nothing
  names=[m.__name__ for m in store.MODULES]; self.assertEqual(names.index('hubstore.memory')+1,names.index('hubstore.memory_keep'))
  self.assertEqual(mk.MK_BATCH_MAX,500)
  from hubweb import mcp_tools
  import inspect
  self.assertEqual(list(inspect.signature(mcp_tools.memory_delete).parameters),['project_id','name','hub_wide','ctx'])   # agents' tools are as they were
  for op in ('memory_rename','memory_move','memory_batch','memory_import'): self.assertFalse(hasattr(mcp_tools,op),op)
  _,_,_,_,detail=audit_web.summary('memory_rename',dict(project_id='p',name='a',new_name='b',hub_wide=False),dict(renamed=True,name='b',was='a',changed='a to b'))
  self.assertEqual((detail['name'],detail['new_name'],detail['changed']),('a','b','a to b'))
  _,_,_,_,detail=audit_web.summary('memory_batch',dict(action='delete',items=[_ref('p','a')],undo=True),dict(action='delete',count=1,changed='deleted 1: a',undo='memory-1'))
  self.assertEqual((detail['action'],detail['changed'],detail['result_undo']),('delete','deleted 1: a','memory-1'))

class MemoryKeepPeopleTests(AdminBase):
 """A hub for more than one person: the housekeeping operations are the owners', over HTTP, and the audit trail has them."""
 def setUp(self): super().setUp(); _empty(); self.addCleanup(_empty)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_owners_only_and_recorded(self):
  own,_=self.make_admin('ko-'+self.t,'owner'); sec,_=self.make_admin('ks-'+self.t,'security'); aud,_=self.make_admin('ka-'+self.t,'auditor'); plain=self.session('kp-'+self.t)
  n='team-'+self.t; self.admin('memory_save',project_id=self.p,name=n,body='Use staging first')
  calls=(('memory_rename',dict(project_id=self.p,name=n,new_name=n+'-2')),('memory_move',dict(project_id=self.p,name=n,to_project_id=self.q)),
         ('memory_batch',dict(action='delete',items=[_ref(self.p,n)])),('memory_import',dict(items=[dict(name='x-'+self.t,body='y',project_id=self.p)])))
  for op,args in calls:
   for who in (sec,aud): self.assertEqual(self.me(who,op,**args).status_code,403,op)
   self.assertEqual(self.me(plain,op,**args).status_code,400,op)   # not a person's operation at all
  self.assertEqual(store.memory_search(self.p,n)[0]['body'],'Use staging first')   # nothing happened
  # a co-owner does all four; the hub's own account too
  self.assertEqual(self.ok(self.me(own,'memory_rename',project_id=self.p,name=n,new_name=n+'-2'))['name'],n+'-2')
  self.assertEqual(self.ok(self.me(own,'memory_move',project_id=self.p,name=n+'-2',to_project_id=self.q))['project_id'],self.q)
  got=self.ok(self.me(own,'memory_batch',action='delete',items=[_ref(self.q,n+'-2')],undo=True)); self.assertEqual(got['count'],1)
  self.assertEqual(self.me(sec,'undo_restore',id=got['undo']).status_code,403)   # 1.214.0: memories are the owners' to bring back
  self.assertEqual(self.admin('undo_restore',id=got['undo'])['restored'],f'memory "{n}-2"')
  plan=self.admin('memory_import',items=[dict(name=n+'-2',body='From a file',project_id=self.q),dict(name='new-'+self.t,body='Fresh',hub_wide=True,project_id='')],dry_run=True)
  self.assertEqual([r['outcome'] for r in plan['items']],['replace','add'])
  done=self.ok(self.me(own,'memory_import',items=[dict(name=n+'-2',body='From a file',project_id=self.q),dict(name='new-'+self.t,body='Fresh',hub_wide=True,project_id='')],replace=[_ref(self.q,n+'-2')]))
  self.assertEqual(done['counts'],dict(replaced=1,added=1)); self.assertEqual(store.memory_search(self.q,n+'-2')[0]['body'],'From a file')
  # an agent's key cannot reach them, and its own tools are as before
  key=store.tokens_create('Keep agent '+self.t)
  r=self.http.post('/api/rpc',json=dict(op='memory_rename',args=dict(project_id=self.q,name=n+'-2',new_name='z')),headers={'Authorization':'Bearer '+key['token'],'X-AI-Request':'1'})
  self.assertEqual(r.status_code,400,r.text); self.assertEqual(r.json()['error'],'Unknown operation')
  # the audit trail: each change with what it did, the refusals, and no line for the preview
  rename=[e for e in self.trail('memory_rename','ok') if e['detail'].get('name')==n]; self.assertEqual(len(rename),1); self.assertEqual(rename[0]['detail']['changed'],f'{n} to {n}-2')
  self.assertEqual(len([e for e in self.trail('memory_rename','refused') if e['detail'].get('name')==n]),2)
  self.assertEqual(len([e for e in self.trail('memory_move','ok') if e['detail'].get('name')==n+'-2']),1)
  batch=[e for e in self.trail('memory_batch','ok') if e['detail'].get('changed')==f'deleted 1: {n}-2']; self.assertEqual(len(batch),1); self.assertTrue(batch[0]['detail']['result_undo'].startswith('memory-'))
  imports=[e for e in self.trail('memory_import','ok') if e['detail'].get('changed')=='added 1, replaced 1']; self.assertEqual(len(imports),1)
  self.assertTrue(any('co-owner' in r['actor'] and r['operation']=='memory_rename' for r in store.audit_list()))
  store.memory_delete('','new-'+self.t,hub_wide=True)

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class MemoryKeepPageTests(unittest.TestCase):
 def test_the_portal_logic(self):
  """portal_tests/memory_housekeeping_test.js, then the tests of the scripts it builds on and the check that no shared script calls a wrapped one's name."""
  for name in ('memory_housekeeping_test.js','undo_test.js','private_names_test.js'):
   with self.subTest(test=name):
    r=subprocess.run(['node',str(ROOT/'portal_tests'/name)],capture_output=True,text=True,timeout=120)
    self.assertEqual(r.returncode,0,r.stdout+r.stderr)
 def test_the_script_the_styles_and_the_notes_are_in_place(self):
  html=(ROOT/'static'/'index.html').read_text(encoding='utf-8')
  self.assertEqual(html.count('<script src="static/js/memory-keep.js" defer></script>'),1)
  self.assertLess(html.index('static/js/memory-tidy.js'),html.index('static/js/memory-keep.js'))
  css=(ROOT/'static'/'style.css').read_text(encoding='utf-8'); block=css[css.index('/* ---- Memory housekeeping (hub 1.215.0) ---- */'):]
  self.assertIn('.memory-pick',block); self.assertNotRegex(block,r'#[0-9a-fA-F]{3,8}\b|rgb\(')   # the theme's own colours only
  self.assertNotIn('style="',(ROOT/'static'/'js'/'memory-keep.js').read_text(encoding='utf-8'))
  for f in ('docs/releases/1.215.0.md','docs/pending/memory-housekeeping-1.215.0-2026-12-21.md'): self.assertTrue((ROOT/f).is_file(),f)
