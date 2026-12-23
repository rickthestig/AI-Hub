"""Memory history (hub 1.229.0; hubstore/memory_versions.py, hubstore/memory_history.py, static/js/memory-history.js, docs/memories.md): a memory saved
over with other text or deleted, by anyone, keeps what it said; versions are read, brought back and removed; a save made on an older text is
refused when it says so (base); and the versions follow renames, holds, exports, a project's deletion, a restore from a backup and Undo."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, shutil, subprocess, time, unittest
import store
from hubstore import memory_versions as mv
from hub_tests.admins_cases import AdminBase
from hub_tests.restore_cases import Base as RestoreBase
from hub_tests.teamwork_users_cases import single
__all__=['MemoryHistoryStoreTests','MemoryBaseTests','MemoryHistoryDataTests','MemoryHistoryRestoreTests','MemoryHistoryPeopleTests','MemoryHistoryPageTests']
DAY=86400

def _kept(scope,name=None):
 with store.connect() as c:
  return [dict(r) for r in (c.execute('SELECT * FROM memory_versions WHERE scope=? AND name=? ORDER BY n',(scope,name)) if name else c.execute('SELECT * FROM memory_versions WHERE scope=? ORDER BY n',(scope,)))]
def _texts(scope,name): return [(r['body'],r['how']) for r in _kept(scope,name)]
def _body(project_id,name,hub_wide=False):
 got=[r for r in store.memory_catalog() if r['name']==name and r['hub_wide']==hub_wide and r['project_id']==('' if hub_wide else project_id)]
 return got[0]['body'] if got else None
def _hist(*a,**k): return store.memory_history(*a,**k)['versions']
def _gone(project,name): return [r for r in store.memory_deleted()['deleted'] if (r['project_id'],r['name'])==(project,name)]   # of one project: an earlier class may have deleted the same name in another
def _rules_reset():
 with store.connect() as c: c.execute("DELETE FROM meta WHERE key='content_review'")
class _Base(unittest.TestCase):
 def setUp(self):
  single(); self.t=tag(); self.p=store.create_project('History '+self.t)['id']; self.q=store.create_project('History two '+self.t)['id']
  self.k1=store.tokens_create('One '+self.t)['id']; self.k2=store.tokens_create('Two '+self.t)['id']; self.addCleanup(self._clean)
 def _clean(self):
  with store.connect() as c:
   c.execute("DELETE FROM memory_versions WHERE scope='*' AND name LIKE ?",('%'+self.t,)); c.execute('DELETE FROM hub_memories WHERE name LIKE ?',('%'+self.t,)); c.execute('DELETE FROM undo_bin')

class MemoryHistoryStoreTests(_Base):
 def test_a_save_over_other_text_keeps_it_and_says_so(self):
  first='1. never X\n2. always Y\n3. long list'
  self.assertEqual(store.memory_save(self.p,'rules',first,author=self.k1),{'saved':True,'hub_wide':False})
  got=store.memory_save(self.p,'rules','deploy went fine today',author=self.k2)
  self.assertEqual((got['saved'],got['replaced']),(True,True))
  [v]=_hist(self.p,'rules'); self.assertEqual((v['id'],v['how'],v['author'],v['by'],v['chars']),(got['previous'],'replaced','One '+self.t,'Two '+self.t,len(first)))
  self.assertLess(v['saved'],v['replaced']); self.assertNotIn('body',v); self.assertTrue(v['start'].startswith('1. never X 2. always Y'))
  one=store.memory_history(self.p,'rules',version=v['id'])['version']
  self.assertEqual(one['body'],first); self.assertEqual(one['changed'],one['against_now'])
  self.assertEqual(one['changed'].split('\n'),['@@ -1,3 +1 @@','-1. never X','-2. always Y','-3. long list','+deploy went fine today'])
  # the same text again keeps nothing and does not say replaced
  self.assertEqual(store.memory_save(self.p,'rules','deploy went fine today',author=self.k1),{'saved':True,'hub_wide':False}); self.assertEqual(len(_kept(self.p)),1)
  # hub-wide too
  n='prefs-'+self.t; store.memory_save('',n,'prefers A, B, C',hub_wide=True,author=self.k1); got=store.memory_save('',n,'x',hub_wide=True,author=self.k2)
  self.assertTrue(got['replaced']); [v]=_hist('',n,hub_wide=True); self.assertEqual((v['id'],v['author']),(got['previous'],'One '+self.t))
  for a,k,why in (((self.p,'nothing'),{},'Memory not found'),((self.p,'rules'),dict(version='mv_no'),'no longer kept'),((self.p,'rules'),dict(version=5),'version is'),
                  (('','rules'),{},'hub_wide=true'),(('nope','rules'),{},'Project not found')):
   with self.subTest(why=why), self.assertRaisesRegex(ValueError,why): store.memory_history(*a,**k)
 def test_the_newest_twenty_are_kept(self):
  for i in range(mv.MV_KEEP+6): store.memory_save(self.p,'log',f'text {i}')
  self.assertEqual([r['body'] for r in _kept(self.p,'log')],[f'text {i}' for i in range(5,mv.MV_KEEP+5)])
  a,b=_hist(self.p,'log')[:2]; self.assertEqual((a['start'],b['start']),(f'text {mv.MV_KEEP+4}',f'text {mv.MV_KEEP+3}'))   # newest first
  one=store.memory_history(self.p,'log',version=b['id'])['version']   # what the next save changed, and what differs now
  self.assertIn(f'+text {mv.MV_KEEP+4}',one['changed']); self.assertIn(f'+text {mv.MV_KEEP+5}',one['against_now'])
 def test_a_delete_by_a_key_can_be_brought_back(self):
  store.memory_save(self.p,'fact','one'); store.memory_save(self.p,'fact','two',author=self.k1); store.memory_delete(self.p,'fact',author=self.k2)
  self.assertEqual(_texts(self.p,'fact'),[('one','replaced'),('two','deleted')])
  [r]=_gone(self.p,'fact'); self.assertEqual((r['project_id'],r['project_name'],r['start'],r['author'],r['by'],r['versions']),(self.p,'History '+self.t,'two','One '+self.t,'Two '+self.t,2))
  self.assertAlmostEqual(r['until']-r['replaced'],30*DAY,delta=1)
  # an agent's key no longer reads it; the portal does
  with self.assertRaisesRegex(ValueError,'not found'): store.memory_history(self.p,'fact',auth=self.k1)
  h=store.memory_history(self.p,'fact',auth='web'); self.assertIsNone(h['now']); self.assertEqual(len(h['versions']),2)
  one=store.memory_history(self.p,'fact',version=r['id'])['version']; self.assertEqual((one['body'],one['changed']),('two','')); self.assertNotIn('against_now',one)
  got=store.memory_version_restore(self.p,'fact',r['id']); self.assertEqual((got['restored'],got['saved']),('fact',True)); self.assertNotIn('replaced',got)
  self.assertEqual(_body(self.p,'fact'),'two'); self.assertEqual(_gone(self.p,'fact'),[])
  # an older version: what it replaces is kept, so it can be taken back
  first=[v for v in _hist(self.p,'fact') if v['start']=='one'][0]
  got=store.memory_version_restore(self.p,'fact',first['id']); self.assertTrue(got['replaced']); self.assertEqual(_body(self.p,'fact'),'one')
  store.memory_version_restore(self.p,'fact',got['previous']); self.assertEqual(_body(self.p,'fact'),'two')
  n=len(_kept(self.p)); self.assertTrue(store.memory_version_restore(self.p,'fact',got['previous'])['unchanged']); self.assertEqual(len(_kept(self.p)),n)
  # an id only counts for its own memory
  store.memory_save(self.q,'fact','elsewhere')
  for a in ((self.q,'fact',first['id']),(self.p,'other',first['id']),(self.p,'fact','mv_no'),(self.p,'fact','')):
   with self.subTest(a=a), self.assertRaises(ValueError): store.memory_version_restore(*a)
  self.assertEqual(_body(self.q,'fact'),'elsewhere')
 def test_a_name_used_again_does_not_open_what_was_deleted(self):
  n='again-'+self.t
  for pid,wide in ((self.p,False),('',True)):
   with self.subTest(hub_wide=wide):
    store.memory_save(pid,n,'secret one',hub_wide=wide); store.memory_save(pid,n,'secret two',hub_wide=wide); store.memory_delete(pid,n,hub_wide=wide); old=[v['id'] for v in _hist(pid,n,wide,auth='web')]
    store.memory_save(pid,n,'new one',hub_wide=wide,author=self.k1); self.assertEqual(_hist(pid,n,wide,auth=self.k1),[])
    store.memory_save(pid,n,'new two',hub_wide=wide,author=self.k1)
    [v]=_hist(pid,n,wide,auth=self.k1); self.assertEqual(v['start'],'new one'); self.assertEqual(store.memory_history(pid,n,wide,v['id'],self.k1)['version']['body'],'new one')
    for id in old:
     with self.assertRaisesRegex(ValueError,'no longer kept'): store.memory_history(pid,n,wide,id,self.k1)
    self.assertEqual([v['start'] for v in _hist(pid,n,wide,auth='web')],['new one','secret two','secret one'])   # the owner still reads them all
    store.memory_delete(pid,n,hub_wide=wide); store.memory_save(pid,n,'third',hub_wide=wide); self.assertEqual(_hist(pid,n,wide,auth=self.k1),[])   # the last deletion counts
  store.memory_save(self.p,'mv','before'); store.memory_save(self.p,'mv','after'); store.memory_move(self.p,'mv',to_project_id=self.q); store.memory_save(self.p,'mv','other')
  self.assertEqual(_hist(self.p,'mv',auth=self.k1),[]); self.assertEqual(len(_hist(self.p,'mv',auth='web')),2)   # moved away: gone from here the same way
 def test_undo_and_recently_deleted_never_restore_twice(self):
  store.memory_save(self.p,'a','text a',author=self.k1); store.memory_search(self.p,'text a')
  before=[r for r in store.memory_catalog() if r['project_id']==self.p]
  got=store.memory_delete(self.p,'a',undo=True); self.assertEqual(len(_gone(self.p,'a')),1)
  store.undo_restore(got['undo'])
  self.assertEqual([r for r in store.memory_catalog() if r['project_id']==self.p],before)   # its author too
  self.assertEqual((_gone(self.p,'a'),_kept(self.p,'a')),([],[]))   # the undone delete leaves no version
  # the other way round: brought back from the list, the Undo of the same delete has nothing to do
  got=store.memory_delete(self.p,'a',undo=True); store.memory_version_restore(self.p,'a',_gone(self.p,'a')[0]['id'])
  with self.assertRaisesRegex(ValueError,'saved in that project again'): store.undo_restore(got['undo'])
  self.assertEqual(_body(self.p,'a'),'text a')
  # a batch
  store.memory_save(self.p,'b','text b'); items=[dict(project_id=self.p,name=n,hub_wide=False) for n in ('a','b')]
  got=store.memory_batch('delete',items,undo=True); self.assertEqual({r['how'] for r in _kept(self.p,'b')},{'deleted'})
  store.undo_restore(got['undo']); self.assertEqual(_kept(self.p,'b'),[])
  store.memory_batch('delete',items); self.assertEqual(len(_gone(self.p,'a')+_gone(self.p,'b')),2)   # kept without undo as well
 def test_rename_takes_them_along_and_a_move_leaves_them(self):
  store.memory_save(self.p,'old','v1',author=self.k1); store.memory_save(self.p,'old','v2',author=self.k2); store.memory_rename(self.p,'old','new')
  self.assertEqual(_texts(self.p,'new'),[('v1','replaced')]); self.assertEqual(_kept(self.p,'old'),[])
  row=lambda pid: [r for r in store.memory_catalog() if r['name']=='new' and r['project_id']==pid][0]
  self.assertEqual(row(self.p)['author'],'Two '+self.t)
  store.memory_move(self.p,'new',to_project_id=self.q)   # the other project's people read only the text that was moved there
  self.assertEqual(_hist(self.q,'new'),[]); self.assertEqual(row(self.q)['author'],'Two '+self.t)
  self.assertEqual(_texts(self.p,'new'),[('v1','replaced'),('v2','moved')]); self.assertEqual(_gone(self.p,'new')[0]['how'],'moved')
  store.memory_save(self.p,'plain','x'); store.memory_move(self.p,'plain',to_project_id=self.q); self.assertEqual(_gone(self.p,'plain'),[])   # nothing to leave behind
 def test_import_and_the_review_rule_keep_versions(self):
  store.memory_save(self.p,'there','on the hub'); item=dict(name='there',body='in the file',project_id=self.p)
  plan=store.memory_import([item],dry_run=True)['items'][0]; self.assertEqual(plan['base'],[r['base'] for r in store.memory_catalog() if r['project_id']==self.p][0])
  store.memory_save(self.p,'there','an agent was quicker',author=self.k1)
  ref=dict(project_id=self.p,name='there',hub_wide=False)
  got=store.memory_import([item],replace=[dict(ref,base=plan['base'])])['items'][0]
  self.assertEqual(got['outcome'],'refused'); self.assertIn('changed since',got['why']); self.assertEqual(_body(self.p,'there'),'an agent was quicker')
  self.assertEqual(store.memory_import([item],replace=[ref])['items'][0]['outcome'],'replaced')   # without base: as before
  self.assertEqual(_texts(self.p,'there'),[('on the hub','replaced'),('an agent was quicker','replaced')])
  n='rule-'+self.t; store.memory_save('',n,'old rule',hub_wide=True)
  self.addCleanup(_rules_reset); store.approval_rule_set('memories','all')
  got=store.memory_save('',n,'new rule',hub_wide=True,author=self.k1); self.assertTrue(got['waiting']); self.assertNotIn('previous',got); self.assertEqual(_kept('*',n),[])   # nothing replaced yet
  store.approval_approve(got['review']); self.assertEqual(_texts('*',n),[('old rule','replaced')]); self.assertEqual(_hist('',n,hub_wide=True)[0]['by'],'One '+self.t)
  got=store.memory_delete('',n,hub_wide=True,author=self.k2); store.approval_approve(got['review']); self.assertEqual(_texts('*',n)[-1],('new rule','deleted'))
  store.approval_rule_set('memories','off'); store.memory_version_restore('',n,_gone('',n)[0]['id'],hub_wide=True); self.assertEqual(_body('',n,True),'new rule')
 def test_removing_the_versions_for_good(self):
  store.memory_save(self.p,'s','password hunter2'); store.memory_save(self.p,'s','see the vault'); got=store.memory_history_clear(self.p,'s')
  self.assertEqual((got['cleared'],got['changed']),(1,'1 earlier version removed')); self.assertEqual((_kept(self.p,'s'),_body(self.p,'s')),([],'see the vault'))
  got=store.memory_delete(self.p,'s',undo=True); store.memory_history_clear(self.p,'s'); self.assertEqual(_gone(self.p,'s'),[])
  with self.assertRaisesRegex(ValueError,'too late'): store.undo_restore(got['undo'])

class MemoryBaseTests(_Base):
 def base(self,name): return [r for r in store.memory_catalog() if r['project_id']==self.p and r['name']==name][0]['base']
 def test_a_save_on_an_older_text_is_refused(self):
  store.memory_save(self.p,'notes','v1: port 8080'); base=self.base('notes'); store.memory_save(self.p,'notes','v2: port 9443',author=self.k1)
  with self.assertRaisesRegex(ValueError,'^Conflict: this memory was changed since you opened it'): store.memory_save(self.p,'notes','v1: port 8080 (typo)',base=base)
  self.assertEqual((_body(self.p,'notes'),len(_kept(self.p))),('v2: port 9443',1))
  got=store.memory_save(self.p,'notes','mine',base=self.base('notes')); self.assertEqual((got['replaced'],got['base']),(True,self.base('notes')))
  store.memory_save(self.p,'notes','mine too',base=got['base'])   # the answer's base serves the next save
  store.memory_save(self.p,'notes','no base: as an agent saves',author=self.k1)
  base=self.base('notes'); store.memory_delete(self.p,'notes')
  with self.assertRaisesRegex(ValueError,'^Conflict: this memory was deleted'): store.memory_save(self.p,'notes','x',base=base)
  store.memory_save(self.p,'notes','new',base='')   # '' says: I saw none
  with self.assertRaisesRegex(ValueError,'^Conflict: a memory with this name is already there'): store.memory_save(self.p,'notes','y',base='')
  with self.assertRaisesRegex(ValueError,'base must be text'): store.memory_save(self.p,'notes','y',base=5)
 def test_the_review_queue_checks_it_first_and_agents_do_not_get_it(self):
  import inspect
  from hubweb import mcp_tools
  self.assertNotIn('base',inspect.signature(mcp_tools.memory_save).parameters)
  n='q-'+self.t; store.memory_save('',n,'one',hub_wide=True); self.addCleanup(_rules_reset); store.approval_rule_set('memories','all')
  with self.assertRaisesRegex(ValueError,'^Conflict:'): store.memory_save('',n,'two',hub_wide=True,author=self.k1,base='0'*16)
  self.assertEqual(store.review_count(store.connect()),0)

class MemoryHistoryDataTests(_Base):
 def age(self,scope,days):
  with store.connect() as c: c.execute('UPDATE memory_versions SET at=at-? WHERE scope=?',(days*DAY,scope))
 def test_deleted_ones_go_after_thirty_days_and_kept_ones_do_not(self):
  for n in ('live','gone'): store.memory_save(self.p,n,'1'); store.memory_save(self.p,n,'2')
  store.memory_delete(self.p,'gone'); self.age(self.p,29); store.data_rules_tick(force=True); self.assertEqual(len(_kept(self.p)),3)
  self.age(self.p,2); store.data_rules_tick(force=True); self.assertEqual(_texts(self.p,'gone'),[]); self.assertEqual(_texts(self.p,'live'),[('1','replaced')])
 def test_a_project_hold_keeps_them_all(self):
  store.memory_save(self.p,'gone','x'); store.memory_delete(self.p,'gone')
  hold=store.legal_hold_place('project',self.p,'Matter '+self.t)
  for i in range(mv.MV_KEEP+4): store.memory_save(self.p,'log',f'text {i}')
  self.assertEqual(len(_kept(self.p,'log')),mv.MV_KEEP+3); self.age(self.p,40); store.data_rules_tick(force=True); self.assertEqual(len(_kept(self.p,'gone')),1)
  self.assertIsNone(_gone(self.p,'gone')[0]['until'])
  with self.assertRaisesRegex(ValueError,'legal hold'): store.memory_history_clear(self.p,'log')
  with store.connect() as c: c.execute('DELETE FROM memory_versions WHERE scope=? AND name=?',(self.p,'gone'))   # whatever removes one, the hold copies it
  with store.connect() as c: [cp]=[json.loads(r['row']) for r in c.execute("SELECT row FROM hold_copies WHERE tbl='memory_versions' AND project=?",(self.p,))]
  self.assertEqual((cp['name'],cp['body'],cp['how']),('gone','x','deleted'))
  store.legal_hold_end(hold['id'],'Over'); store.memory_save(self.p,'log','after'); self.assertEqual(len(_kept(self.p,'log')),mv.MV_KEEP)
 def test_a_person_hold_covers_what_their_keys_wrote(self):
  store.hub_mode_set('multi'); self.addCleanup(single); u=store.person_add('Hist Dana '+self.t,'maintainer')['id']; key=store.tokens_create('Dana '+self.t,u)['id']
  hold=store.legal_hold_place('person',u,'Matter '+self.t); self.addCleanup(store.legal_hold_end,hold['id'],'Over'); n='theirs-'+self.t
  store.memory_save('',n,'What Dana wrote',hub_wide=True,author=key); store.memory_save('',n,'other',hub_wide=True)
  for i in range(mv.MV_KEEP+2): store.memory_save('',n,f'text {i}',hub_wide=True)
  self.assertEqual(_kept('*',n)[0]['body'],'What Dana wrote'); self.assertEqual(len(_kept('*',n)),mv.MV_KEEP+1)
  store.memory_history_clear('',n,hub_wide=True)   # by hand: the hold keeps a copy
  with store.connect() as c: rows=[json.loads(r['row'])['body'] for r in c.execute("SELECT row FROM hold_copies WHERE tbl='memory_versions' AND user=?",(u,))]
  self.assertEqual(rows,['What Dana wrote'])
 def test_export_and_delete_of_a_project(self):
  store.memory_save(self.p,'plan','first'); store.memory_save(self.p,'plan','second'); store.memory_save(self.p,'gone','x'); store.memory_delete(self.p,'gone')
  d=json.loads(store.project_export(self.p)['content']); self.assertEqual([(v['name'],v['body'],v['how']) for v in d['memory_versions']],[('gone','x','deleted'),('plan','first','replaced')])
  store.project_rename(self.p,name='Renamed '+self.t); self.assertEqual(_gone(self.p,'gone')[0]['project_name'],'Renamed '+self.t)
  store.project_delete(self.p,confirm=self.p); self.assertEqual(_kept(self.p),[])
  with store.connect() as c: self.assertEqual(c.execute('SELECT count(*) FROM memory_writers WHERE scope=?',(self.p,)).fetchone()[0],0)
  store.memory_save(self.q,'plan','first'); store.memory_save(self.q,'plan','second'); store.project_data_delete(self.q,confirm=self.q); self.assertEqual(_kept(self.q),[])
 def test_a_writer_the_hub_does_not_know_is_not_guessed(self):
  store.memory_save(self.p,'m','one',author=self.k1)
  with store.connect() as c: c.execute('INSERT OR REPLACE INTO memories VALUES(?,?,?,?)',(self.p,'m','saved by an older hub version',time.time()+1))
  store.memory_save(self.p,'m','three',author=self.k2); self.assertEqual(_hist(self.p,'m')[0]['author'],'')

class MemoryHistoryRestoreTests(RestoreBase):
 def test_a_restore_from_a_backup(self):
  p=self.project({'a.txt':'one'}); store.memory_save(p,'note','older'); store.memory_save(p,'note','first'); src=self.backup('20261202-010101')
  store.memory_save(p,'note','second'); store.project_restore(src,p,files=False,confirm=True)
  self.assertEqual(_body(p,'note'),'first'); self.assertEqual(_texts(p,'note')[-1],('second','replaced'))   # what the restore replaced can be brought back
  store.project_delete(p,confirm=p); store.project_restore(src,p,confirm=True)   # a deleted project comes back with the versions the copy had
  self.assertEqual((_body(p,'note'),_texts(p,'note')),('first',[('older','replaced')]))

class MemoryHistoryPeopleTests(AdminBase):
 """A hub for more than one person, over HTTP: who may read, bring back and remove."""
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def rpc(self,key,op,**args): return self.http.post('/api/rpc',json=dict(op=op,args=args),headers={'Authorization':'Bearer '+key['token'],'X-AI-Request':'1'})
 def test_the_portal_and_keys(self):
  own,_=self.make_admin('ho-'+self.t,'owner'); sec,_=self.make_admin('hs-'+self.t,'security')
  self.admin('memory_save',project_id=self.p,name='m',body='one'); base=[m for m in self.admin('memory_catalog') if m['project_id']==self.p][0]['base']
  key=store.tokens_create('Hist agent '+self.t); self.assertTrue(self.ok(self.rpc(key,'memory_save',project_id=self.p,name='m',body='two'))['replaced'])
  r=self.http.post('/api/rpc',json=dict(op='memory_save',args=dict(project_id=self.p,name='m',body='mine',base=base)),headers=self.web); self.assertEqual(r.status_code,409,r.text)
  v=self.ok(self.rpc(key,'memory_history',project_id=self.p,name='m'))['versions'][0]; self.assertEqual((v['author'],v['by']),('web','Hist agent '+self.t))
  for op,args in (('memory_deleted',{}),('memory_version_restore',dict(project_id=self.p,name='m',id=v['id'])),('memory_history_clear',dict(project_id=self.p,name='m'))):
   self.assertEqual(self.rpc(key,op,**args).status_code,400,op); self.assertEqual(self.me(sec,op,**args).status_code,403,op)
  self.assertEqual(self.ok(self.me(own,'memory_version_restore',project_id=self.p,name='m',id=v['id']))['restored'],'m')
  self.assertEqual(self.ok(self.rpc(key,'memory_delete',project_id=self.p,name='m'))['deleted'],True)
  r=self.rpc(key,'memory_history',project_id=self.p,name='m',auth='web'); self.assertEqual(r.status_code,400)   # a deleted one is not an agent's to read, whatever it sends
  self.assertIn('m',[d['name'] for d in self.admin('memory_deleted')['deleted']])
  limited=store.tokens_create('Hist limited '+self.t); store.device_restrict(limited['id'],True); self.admin('memory_save',project_id=self.p,name='m',body='three')
  self.assertEqual(self.rpc(limited,'memory_history',project_id=self.p,name='m').status_code,403)
  [e]=[e for e in self.trail('memory_version_restore','ok') if e['project']==self.p]; self.assertNotIn('one',json.dumps(e['detail'])); self.assertEqual(e['detail']['restored'],'m')
 def test_a_person_on_their_own_page(self):
  member=self.session('hm-'+self.t,('hub-members','proj-a')); viewer=self.session('hv-'+self.t,('hub-viewers','proj-a')); stranger=self.session('hx-'+self.t)
  for body in ('one','two'): self.admin('memory_save',project_id=self.p,name='m',body=body)
  self.admin('memory_save',project_id=self.p,name='gone',body='bye'); self.admin('memory_delete',project_id=self.p,name='gone')
  h=f'hub-{self.t}'; self.admin('memory_save',project_id='',name=h,body='one',hub_wide=True); self.admin('memory_save',project_id='',name=h,body='two',hub_wide=True)
  got=self.ok(self.me(member,'me_memory_history',project_id=self.p,name='m')); self.assertTrue(got['may_restore']); vid=got['versions'][0]['id']
  got=self.ok(self.me(viewer,'me_memory_history',project_id=self.p,name='m')); self.assertFalse(got['may_restore'])
  self.assertEqual(self.me(stranger,'me_memory_history',project_id=self.p,name='m').status_code,403)
  gone=self.ok(self.me(member,'me_memory_deleted'))['deleted']; self.assertEqual([d['name'] for d in gone if d['project_id']==self.p],['gone'])
  for who in (viewer,stranger): self.assertEqual([d['name'] for d in self.ok(self.me(who,'me_memory_deleted'))['deleted'] if d['project_id']==self.p],[])
  self.assertEqual(self.me(viewer,'me_memory_history',project_id=self.p,name='gone').status_code,400)   # may not save there: a deleted one is not theirs to see
  self.admin('memory_save',project_id=self.p,name='reused',body='bye'); self.admin('memory_delete',project_id=self.p,name='reused'); self.admin('memory_save',project_id=self.p,name='reused',body='hello')
  self.assertEqual([len(self.ok(self.me(who,'me_memory_history',project_id=self.p,name='reused'))['versions']) for who in (member,viewer)],[1,0])   # nor once its name is used again
  for who in (viewer,stranger): self.assertEqual(self.me(who,'me_memory_restore',project_id=self.p,name='m',id=vid).status_code,403)
  self.ok(self.me(member,'me_memory_restore',project_id=self.p,name='m',id=vid)); self.assertEqual(_body(self.p,'m'),'one'); self.assertIn('hm-'+self.t,_hist(self.p,'m')[0]['by'].lower()+' hm-'+self.t)
  self.ok(self.me(member,'me_memory_restore',project_id=self.p,name='gone',id=[d['id'] for d in gone if d['project_id']==self.p][0])); self.assertEqual(_body(self.p,'gone'),'bye')
  self.admin('project_protect',project_id=self.p,protected=True); self.assertEqual(self.me(member,'me_memory_restore',project_id=self.p,name='m',id=vid).status_code,403)   # as their own save there
  # hub-wide: a member's waits for a yes under the rule a hub for more than one person has by default, a maintainer's does not
  _rules_reset(); self.addCleanup(_rules_reset)
  hid=self.ok(self.me(member,'me_memory_history',project_id='',name=h,hub_wide=True))['versions'][0]['id']
  got=self.ok(self.me(member,'me_memory_restore',project_id='',name=h,id=hid,hub_wide=True)); self.assertTrue(got['waiting']); self.assertNotIn('restored',got); self.assertEqual(_body('',h,True),'two')
  boss=self.session('hb-'+self.t,('hub-maint',)); self.ok(self.me(boss,'me_memory_restore',project_id='',name=h,id=hid,hub_wide=True)); self.assertEqual(_body('',h,True),'one')
  store.approval_decline(got['review']); store.memory_delete('',h,hub_wide=True); store.memory_history_clear('',h,hub_wide=True)
 def test_where_they_are_registered(self):
  from hubweb import audit_web, mcp_work, operations as o, sso_ops
  from hubstore import access, admins, demo
  self.assertIn('memory_history',o.OPS); self.assertNotIn('memory_history',o.ADMIN)
  for op in ('memory_deleted','memory_version_restore','memory_history_clear'):
   self.assertIn(op,o.ADMIN); self.assertNotIn(op,o.OPS); self.assertNotIn(op,o.DEVICE); self.assertNotIn(op,access.READ_OPS)
   for role in ('security','people','auditor'): self.assertFalse(admins.admin_may(role,op),(role,op))
  self.assertEqual([audit_web.kind_of(x) for x in ('memory_history','memory_deleted','me_memory_history','me_memory_deleted','memory_version_restore','memory_history_clear','me_memory_restore')],['read']*4+['change']*3)
  self.assertNotIn('me_memory_restore',access.READ_OPS); self.assertIn('me_memory_restore',sso_ops.PERSON); self.assertFalse({'memory_version_restore','memory_history_clear'}&demo.VISITOR_OPS)
  names=[m.__name__.split('.')[-1] for m in store.MODULES]; self.assertLess(names.index('memory_versions'),names.index('memory')); self.assertLess(names.index('access'),names.index('memory_history'))

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class MemoryHistoryPageTests(unittest.TestCase):
 def test_the_portal_logic(self):
  for name in ('memory_history_test.js','memory_housekeeping_test.js','private_names_test.js'):
   with self.subTest(test=name):
    r=subprocess.run(['node',str(ROOT/'portal_tests'/name)],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
