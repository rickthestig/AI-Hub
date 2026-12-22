"""Restore one file from the restore preview (hub 1.68.0): restore_revision with `paths` brings back just those files as a new revision."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import inspect
from hubstore.policy import Forbidden
from hubweb import mcp_tools
from hub_tests.policy_cases import _PolicyCase
from hub_tests.teamwork_users_cases import UsersBase
__all__=['RestoreFileTests','RestoreFileServerTests','RestoreFilePeopleTests']

def _rev(p): return store.get_project(p,history=False)['revision']
def _text(p,path,revision=None): return store.read_file(p,path,revision,include_base64=False)['text']
def _files(p,revision=None): return set(store.get_project(p,revision,history=False)['manifest'])

class RestoreFileTests(unittest.TestCase):
 def setUp(self):
  self.p=store.create_project('One file '+tag())['id']
  save(self.p,{'a.txt':'a one','b.txt':'b one'},'first',prompt='old prompt',next_steps='old next')          # 1
  save(self.p,{'a.txt':'a two','b.txt':'b two','c.txt':'sea'},'second',prompt='new prompt',next_steps='new next')   # 2
 def test_one_file_comes_back_and_nothing_else_changes(self):
  r=store.restore_revision(self.p,1,2,model='m',device='dev',paths=['a.txt'])
  self.assertEqual((r['revision'],r['restored_from'],r['restored_paths'],r['files']),(3,1,['a.txt'],3))
  self.assertEqual((_text(self.p,'a.txt'),_text(self.p,'b.txt'),_text(self.p,'c.txt')),('a one','b two','sea'))
  got=store.get_project(self.p); cp=got['checkpoint']
  self.assertEqual((cp['summary'],cp['restored_from'],cp['restored_files'],cp['restored_paths']),('Restored a.txt from revision 1',1,1,['a.txt']))
  self.assertEqual((cp['prompt'],cp['next_steps'],cp['model'],cp['device']),('new prompt','new next','m','dev'))   # the latest notes still describe the project
  self.assertEqual({k:got['history'][0]['metadata'][k] for k in ('restored_from','restored_files')},{'restored_from':1,'restored_files':1})
  self.assertNotIn('restored_paths',got['history'][0]['metadata'])   # the list stays out of the history summary
  self.assertEqual(_text(self.p,'a.txt',2),'a two')   # nothing leaves the history
  store.restore_revision(self.p,2,3,paths=['a.txt']); self.assertEqual(_text(self.p,'a.txt'),'a two')   # and it can be undone the same way
 def test_a_file_the_revision_did_not_have_is_removed(self):
  r=store.restore_revision(self.p,1,2,paths=['c.txt','b.txt'],summary='  back to one  ')
  self.assertEqual((r['revision'],r['restored_paths']),(3,['b.txt','c.txt'])); self.assertEqual(_files(self.p),{'a.txt','b.txt'})
  self.assertEqual((_text(self.p,'a.txt'),_text(self.p,'b.txt')),('a two','b one'))
  cp=store.get_project(self.p,history=False)['checkpoint']; self.assertEqual((cp['summary'],cp['restored_files']),('back to one',2))
  r=store.restore_revision(self.p,2,3,paths=['c.txt']); self.assertEqual(_text(self.p,'c.txt'),'sea')   # a later revision brings it back
  self.assertEqual(store.get_project(self.p,history=False)['checkpoint']['summary'],'Restored c.txt from revision 2')
 def test_several_files_get_a_count_in_the_summary(self):
  store.restore_revision(self.p,1,2,paths=['a.txt','b.txt','a.txt'])
  self.assertEqual(store.get_project(self.p,history=False)['checkpoint']['summary'],'Restored 2 files from revision 1')
 def test_nothing_to_do_saves_nothing(self):
  save(self.p,{'a.txt':'a one'},'by hand')   # 3: a.txt matches revision 1 again
  self.assertEqual(store.restore_revision(self.p,1,3,paths=['a.txt']),{'revision':3,'unchanged':True,'files':3,'restored_paths':[]})
  self.assertEqual(store.restore_revision(self.p,3,3,paths=['b.txt'])['unchanged'],True); self.assertEqual(_rev(self.p),3)
 def test_bad_requests_are_refused(self):
  with self.assertRaisesRegex(ValueError,'Not in either revision: nope.txt'): store.restore_revision(self.p,1,2,paths=['nope.txt'])
  for bad in ([],'a.txt',[1],['../x'],['/abs'],['a.txt']*0):
   with self.assertRaises(ValueError,msg=repr(bad)): store.restore_revision(self.p,1,2,paths=bad)
  with self.assertRaisesRegex(ValueError,'Conflict'): store.restore_revision(self.p,1,1,paths=['a.txt'])
  with self.assertRaisesRegex(ValueError,'not found'): store.restore_revision(self.p,9,2,paths=['a.txt'])
  self.assertEqual(_rev(self.p),2)
 def test_the_removal_guard_asks_and_names_the_file(self):
  key=store.tokens_create('One file key '+tag())['id']; store.removal_guard_set(self.p,True)
  with self.assertRaises(Forbidden) as e: store.restore_revision(self.p,1,2,paths=['a.txt'],auth=key)
  self.assertIn('restore a.txt from revision 1',str(e.exception)); self.assertEqual(_rev(self.p),2)
  self.assertEqual(store.removal_guard_get(self.p)['asks'][0]['what'],'restore a.txt from revision 1')
  with self.assertRaisesRegex(ValueError,'Not in either'): store.restore_revision(self.p,1,2,paths=['typo.txt'],auth=key)
  self.assertEqual(len(store.removal_guard_get(self.p)['asks']),1)   # a mistyped path asks nothing
  with self.assertRaises(Forbidden) as e: store.restore_revision(self.p,1,2,paths=['a.txt','b.txt','c.txt','x.txt'][:3],auth=key)
  self.assertIn('restore 3 files (a.txt, b.txt, c.txt) from revision 1',str(e.exception))
  self.assertEqual(store.restore_revision(self.p,1,2,paths=['a.txt'],auth='web')['revision'],3)   # the portal is the owner
  store.removal_allow(self.p,15); self.assertEqual(store.restore_revision(self.p,1,3,paths=['b.txt'],auth=key)['revision'],4)   # an open window lets keys restore
  store.removal_guard_set(self.p,False)
 def test_the_preview_has_a_restore_per_file(self):
  history=(ROOT/'static'/'js'/'history.js').read_text(encoding='utf-8')
  start=history.index('async function restoreOneFile'); one=history[start:history.index('notice(',start)]
  self.assertIn("id=diffState.project,r=await api('restore_revision',{project_id:id,revision:from,base_revision:diffState.a,paths:[path]})",one)   # 1.231.0: the project the preview was made for
  self.assertIn('if(!await askYesNo(',one[one.index('if(gone){'):])   # hub 1.226.0, the portal's own question: only for a file the revision did not have (gone), which the button calls Remove
  self.assertIn('showDiff(current.revision,from,from)',one)   # the preview stays open on what is left
  self.assertIn("box.append(restore?diffRestoreRow(btn,kind,path,restore):btn)",history)   # plain comparisons keep their plain rows
  self.assertIn("'sm ghost diff-one'",history); self.assertIn('m.restored_files',history)
  css=(ROOT/'static'/'style.css').read_text(encoding='utf-8')
  self.assertIn('.diff-row>.file{flex:1;min-width:0;width:auto}',css)
  self.assertIn('.diff-row',(ROOT/'portal_tests'/'layout_check.py').read_text(encoding='utf-8'))
 def test_the_mcp_tool_takes_paths(self):
  self.assertIn('paths',inspect.signature(mcp_tools.restore_revision).parameters)
  self.assertIn('paths:',store.restore_revision.__doc__)

class RestoreFileServerTests(_PolicyCase):
 def tearDown(self):
  super().tearDown()
  with store.connect() as c: c.execute('DELETE FROM approval_grants'); c.execute('DELETE FROM approval_rules')
 def test_the_portal_restores_one_file_and_the_trail_names_it(self):
  p=store.create_project('One file rpc '+tag())['id']; save(p,{'a.txt':'1','b.txt':'1'}); save(p,{'a.txt':'2','b.txt':'2'})
  got=self.ok(self.rpc(self.web,'restore_revision',project_id=p,revision=1,base_revision=2,paths=['b.txt']))
  self.assertEqual((got['revision'],got['restored_paths']),(3,['b.txt'])); self.assertEqual((_text(p,'a.txt'),_text(p,'b.txt')),('2','1'))
  e=next(x for x in store.audit_trail_list(op='restore_revision',limit=20)['entries'] if x['project']==p)
  self.assertEqual((e['outcome'],e['detail']['paths'],e['detail']['revision']),('ok',{'count':1,'first':['b.txt']},1))   # revision: the one restored from
 def test_an_approved_ask_lets_that_key_restore_the_file(self):
  p=store.create_project('One file inbox '+tag())['id']; save(p,{'a.txt':'1'}); save(p,{'a.txt':'2'})
  store.approval_rule_set('removals','approve',project_id=p); k,h=self.key()
  r=self.rpc(h,'restore_revision',project_id=p,revision=1,base_revision=2,paths=['a.txt']); self.assertEqual(r.status_code,403,r.text)
  [i]=[i for i in store.approvals_inbox()['waiting'] if i['project']==p and i['kind']=='removal']
  self.assertEqual(i['what'],'restore a.txt from revision 1'); store.approval_approve(i['id'])
  got=self.ok(self.rpc(h,'restore_revision',project_id=p,revision=1,base_revision=2,paths=['a.txt'])); self.assertEqual(got['revision'],3)
  self.assertEqual(_text(p,'a.txt'),'1')

class RestoreFilePeopleTests(UsersBase):
 def test_members_may_restore_a_file_and_viewers_may_not(self):
  save(self.p,{'a.txt':'changed'})
  self.ok(self.s,'restore_revision',project_id=self.p,revision=1,base_revision=2,paths=['a.txt'])
  self.no(self.v,'restore_revision','is a viewer in that project',project_id=self.p,revision=1,base_revision=2,paths=['a.txt'])
  self.no(self.s,'restore_revision','',project_id=self.q,revision=1,base_revision=1,paths=['q.txt'])   # not a member of that project
  self.assertEqual(store.restore_revision(self.p,1,2,paths=['a.txt'],auth=self.s)['revision'],3)
  self.assertEqual(_text(self.p,'a.txt').split(),['one','two'])
