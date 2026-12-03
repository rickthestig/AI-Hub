"""Teamwork, all four parts together (docs/design-teamwork.md): merged saves, locks, the scratchpad and check_interference, and more than one
person, as they meet on one multi-user project. Two people's agents and the owner's share a guide; a viewer reads along; a maintainer breaks a
lock; saving needs a lock; the hub goes back to one person and on to multi-user again. Also the seams between the parts: a key that can no
longer change a project ends its locks and intents, a lock cannot be required while locks are off, check_interference does not advise a merge
the hub refuses, and deleting a project forgets its locks, scratchpad and members. Ends with the same story over RPC."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time, unittest
import store
from hubstore import access
from hubstore.policy import Forbidden
from hubstore.save_hooks import Refused
from hub_tests.teamwork_users_cases import single
__all__=['TeamworkTogetherTests','TeamworkTogetherServerTests']

DOC='# Guide\nintro\n## Setup\nstep one\nstep two\n## Usage\nrun it\n'   # ## Setup is lines 3 to 5
def rev(p): return store.get_project(p,history=False)['revision']
def text(p,path): return store.read_file(p,path,include_base64=False)['text']
def lock_row(lock_id):
 with store.connect() as c: return dict(c.execute('SELECT * FROM locks WHERE id=?',(lock_id,)).fetchone())
def entry_row(entry_id):
 with store.connect() as c: return dict(c.execute('SELECT * FROM scratch WHERE id=?',(entry_id,)).fetchone())

class TogetherBase(unittest.TestCase):
 """A multi-user hub; a project with a guide and some code; Sam (member), Vic (a hub-wide viewer, member here) and Mia (maintainer), each with
 a key; the owner's own key."""
 def setUp(self):
  t=tag(); self.t=t
  store.hub_mode_set('multi')
  self.p=store.create_project('Together '+t)['id']
  save(self.p,{'doc.md':DOC,'src/a.py':'a = 1\n'})
  self.sam=store.person_add('Sam '+t,'member'); self.vic=store.person_add('Vic '+t,'viewer'); self.mia=store.person_add('Mia '+t,'maintainer')
  self.keys={}
  for who in ('sam','vic','mia'):
   k=store.tokens_create(who+' laptop '+t,getattr(self,who)['id']); self.keys[who]=k; setattr(self,who[0],k['id'])
  self.own=store.tokens_create('Owner laptop '+t); self.o=self.own['id']
  for who,role in (('sam','member'),('vic','member'),('mia','maintainer')): store.project_member_set(self.p,getattr(self,who)['id'],role)
  self.label=f"{self.sam['name']} (sam laptop {t})"
 def tearDown(self): single()

class TeamworkTogetherTests(TogetherBase):
 def test_agents_and_people_share_a_project(self):
  p=self.p; base=rev(p)
  # Sam's agent says what it is about to change, and locks that section
  e=store.scratchpad_post(p,'intent','rewriting the setup steps',paths=[{'path':'doc.md','heading':'## Setup'}],session='s1',agent='claude',auth=self.s)['entry']
  self.assertEqual(e['paths'],[{'path':'doc.md','start_line':3,'end_line':5,'heading':'## Setup'}]); self.assertEqual(e['author']['user'],self.sam['id'])
  lk=store.lock_files(p,[{'path':'doc.md','heading':'## Setup','note':'rewriting setup'}],session='s1',agent='claude',auth=self.s)['locks'][0]
  self.assertEqual((lk['start_line'],lk['end_line'],lk['holder']['user'],lk['holder']['label']),(3,5,self.sam['id'],self.label))
  # the owner's agent checks before touching that section: Sam's lock and intent are in the way
  got=store.check_interference(p,base,paths=[{'path':'doc.md','start_line':4}],session='o1',auth=self.o)
  self.assertEqual(got['verdict'],'conflict'); self.assertEqual([x['id'] for x in got['locks']],[lk['id']]); self.assertEqual([x['id'] for x in got['intents']],[e['id']])
  self.assertTrue(any('is locked by '+self.label in r for r in got['reasons']),got['reasons'])
  # edits elsewhere in the file are clear and save; Sam's section and intent move with their text
  edits=[{'path':'doc.md','old':'# Guide\n','new':'# Guide\nFor the team.\n'},{'path':'doc.md','old':'run it\n','new':'run it twice\n'}]
  self.assertEqual(store.check_interference(p,base,edits=edits,session='o1',auth=self.o)['verdict'],'clear')
  saved=store.patch_files(p,base,'owner: intro and usage',edits,session='o1',auth=self.o)
  self.assertEqual(saved['revision'],base+1); self.assertNotIn('warnings',saved)
  self.assertEqual((lock_row(lk['id'])['start_line'],lock_row(lk['id'])['end_line']),(4,6))
  self.assertEqual(json.loads(entry_row(e['id'])['paths'])[0]['start_line'],4)
  # the owner's agent may not change Sam's locked lines: refused, naming Sam
  with self.assertRaises(Refused) as r: store.patch_files(p,rev(p),'owner: setup',[{'path':'doc.md','old':'step one','new':'step 1'}],session='o1',auth=self.o)
  self.assertIn('Locked: nothing saved',str(r.exception)); self.assertIn(self.label,str(r.exception))
  # Vic is a viewer here: reads, lists and checks, but takes no lock, posts nothing and saves nothing
  for op in ('check_interference','locks_list','scratchpad_read','read_file'): access.authorize(self.v,op,{'project_id':p})
  for op in ('lock_files','scratchpad_post','checkpoint','patch_files'):
   with self.subTest(op=op), self.assertRaisesRegex(Forbidden,'viewer'): access.authorize(self.v,op,{'project_id':p})
  # Sam's agent saves inside its section: its intent closes, its lock stays, and the save is Sam's
  r1=rev(p)
  store.patch_files(p,r1,'sam: setup',[{'path':'doc.md','old':'step one','new':'step 1'}],session='s1',auth=self.s)
  self.assertEqual((entry_row(e['id'])['closed_by'],lock_row(lk['id'])['state']),('save','active'))
  self.assertEqual(store.file_history(p,'doc.md')['versions'][0]['by'],self.label)
  # the owner's agent saves on its older revision with merge=true: Sam's lines are kept
  m=store.patch_files(p,r1,'owner: usage again',[{'path':'doc.md','old':'run it twice','new':'run it three times'}],merge=True,session='o1',auth=self.o)
  self.assertIn(r1+1,m['merged_over']); self.assertIn('step 1',text(p,'doc.md')); self.assertIn('run it three times',text(p,'doc.md'))
  # Mia maintains the project, but only the owner breaks locks until the owner lets maintainers do it too
  with self.assertRaisesRegex(Forbidden,'only the owner breaks locks'): store.lock_break(p,lk['id'],auth=self.m)
  store.teamwork_settings_set({'lock_break_by':'maintainers'})
  self.assertEqual(store.lock_break(p,lk['id'],reason='Sam is away',auth=self.m)['state'],'broken')
  told=store.locks_list(p,session='s1',auth=self.s).get('notices',[])
  self.assertEqual(len(told),1,told); self.assertIn(f"broken by {self.mia['name']}",told[0]); self.assertIn('Sam is away',told[0])
  self.assertNotIn('notices',store.locks_list(p,session='s1',auth=self.s))   # told once
  # saving needs a lock: Sam's agent takes one on the folder first; the portal is only warned
  store.teamwork_settings_set({'require_lock':'on'})
  with self.assertRaises(Refused) as r: store.patch_files(p,rev(p),'sam: code',[{'path':'src/a.py','old':'a = 1','new':'a = 2'}],session='s1',auth=self.s)
  self.assertEqual(r.exception.details['missing'],['src/a.py'])
  folder=store.lock_files(p,[{'path':'src/'}],session='s1',auth=self.s)['locks'][0]
  store.patch_files(p,rev(p),'sam: code',[{'path':'src/a.py','old':'a = 1','new':'a = 2'}],session='s1',auth=self.s)
  web=store.patch_files(p,rev(p),'portal: code',[{'path':'src/a.py','old':'a = 2','new':'a = 3'}],auth='web')
  self.assertIn(self.label,' '.join(web.get('warnings',[])))
  # back to one person: Sam's key stops working, and its lock and open intent end instead of holding up the owner
  pending=store.scratchpad_post(p,'intent','tidying the guide',paths=['doc.md'],session='s1',auth=self.s)['entry']
  mine=store.lock_files(p,[{'path':'notes.md'}],session='o1',auth=self.o)['locks'][0]
  off=store.hub_mode_set('single',confirm=True)
  self.assertIn(self.s,{k['id'] for k in off['turned_off']})
  f=lock_row(folder['id']); self.assertEqual((f['state'],f['ended_by']),('broken','owner')); self.assertIn('one person',f['end_reason'])
  i=entry_row(pending['id']); self.assertEqual(i['closed_by'],'owner'); self.assertIn('one person',i['close_note'])
  self.assertEqual(lock_row(mine['id'])['state'],'active')   # the owner's own work is left alone
  store.patch_files(p,rev(p),'owner alone',[{'path':'src/a.py','old':'a = 3','new':'a = 4'}],session='o1',auth=self.o)
  # multi-user again: Sam's agent hears what happened, once, on its next call
  store.hub_mode_set('multi')
  told=store.locks_list(p,session='s1',auth=self.s).get('notices',[])
  self.assertTrue(any('src/' in n and 'one person' in n for n in told),told)
  heard=store.scratchpad_read(p,session='s1',auth=self.s).get('notices',[])
  self.assertTrue(any(pending['id'] in n and 'one person' in n for n in heard),heard)

 def test_a_key_that_stops_working_ends_its_locks_and_intents(self):
  p=self.p; q=store.create_project('Together q '+self.t)['id']; save(q,{'q.txt':'q\n'})
  store.project_member_set(q,self.sam['id'],'member')
  def hold(key,session,path,project=p):
   lock=store.lock_files(project,[{'path':path}],session=session,auth=key)['locks'][0]['id']
   entry=store.scratchpad_post(project,'intent','working on '+path,paths=[path],session=session,auth=key)['entry']['id']
   return lock,entry
  def ended(pair,why):
   l,i=lock_row(pair[0]),entry_row(pair[1])
   self.assertEqual((l['state'],l['ended_by'],i['closed_by']),('broken','owner','owner')); self.assertIn(why,l['end_reason']); self.assertIn(why,i['close_note'])
  def alive(pair): self.assertEqual((lock_row(pair[0])['state'],entry_row(pair[1])['closed']),('active',None))
  owner=hold(self.o,'o1','owner.txt')
  # a revoked key: nobody can release its locks any more
  spare=store.tokens_create('sam spare '+self.t,self.sam['id'])['id']
  gone=hold(spare,'x1','one.txt'); here=hold(self.s,'s1','two.txt'); there=hold(self.s,'s1','three.txt',q)
  store.tokens_revoke(spare)
  ended(gone,'its key was revoked'); alive(here); alive(there)
  # made a viewer in one project: their work there ends, not in the other
  store.project_member_set(p,self.sam['id'],'viewer')
  ended(here,'became a viewer in this project'); alive(there)
  # removed from a project
  store.project_member_set(p,self.sam['id'],'member'); again=hold(self.s,'s1','four.txt')
  store.project_member_set(p,self.sam['id'],'')
  ended(again,'was removed from this project'); alive(there)
  # disabled: everywhere
  store.project_member_set(p,self.sam['id'],'member'); last=hold(self.s,'s1','five.txt')
  store.person_set(self.sam['id'],disabled=True)
  ended(last,'was disabled on this hub'); ended(there,'was disabled on this hub')
  store.person_set(self.sam['id'],disabled=False)
  # a hub-wide viewer
  mias=hold(self.m,'m1','six.txt')
  store.person_set(self.mia['id'],role='viewer'); ended(mias,'became a viewer on this hub')
  store.person_set(self.mia['id'],role='maintainer')
  alive(owner)   # the owner's own work never ends this way

 def test_a_lock_cannot_be_required_while_locks_are_off(self):
  store.teamwork_settings_set({'locks':'off'})
  with self.assertRaisesRegex(ValueError,'locks are off'): store.teamwork_settings_set({'require_lock':'on'})
  store.teamwork_settings_set({'locks':None,'require_lock':'on'})
  with self.assertRaisesRegex(ValueError,'locks are off'): store.teamwork_settings_set({'locks':'off'})
  self.assertEqual(store.teamwork_settings()['settings']['locks'],'enforce')   # the refused call changed nothing
  self.assertEqual(store.teamwork_settings_set({'lock_minutes':30})['settings']['lock_minutes'],30)   # other settings still save
  # the same pair can still come about across a switch to one person and back: saving then needs no lock, since nobody could take one
  store.hub_mode_set('single',confirm=True); store.teamwork_settings_set({'locks':'off'}); store.hub_mode_set('multi')
  t=store.teamwork_settings()['settings']; self.assertEqual((t['locks'],t['require_lock']),('off','on'))
  with self.assertRaisesRegex(ValueError,'Locks are off'): store.lock_files(self.p,[{'path':'src/a.py'}],session='s1',auth=self.s)
  saved=store.patch_files(self.p,rev(self.p),'sam: no lock to take',[{'path':'src/a.py','old':'a = 1','new':'a = 2'}],session='s1',auth=self.s)
  self.assertEqual(saved['revision'],rev(self.p))

 def test_the_check_says_how_to_save_when_merging_is_off(self):
  p=self.p; base=rev(p); save(p,{'src/b.py':'b = 1\n'})
  store.teamwork_settings_set({'merge_saves':'never'})
  clear=store.check_interference(p,base,paths=['doc.md'],session='o1',auth=self.o)
  self.assertEqual(clear['verdict'],'clear'); self.assertNotIn('merge=true',clear['advice']); self.assertIn(f'base_revision {rev(p)}',clear['advice'])
  changed=store.check_interference(p,base,paths=['src/'],session='o1',auth=self.o)
  self.assertEqual(changed['verdict'],'changed'); self.assertNotIn('merge=true',changed['advice']); self.assertIn(f'changes_since {base}',changed['advice'])
  store.teamwork_settings_set({'merge_saves':None})
  self.assertIn('merge=true',store.check_interference(p,base,paths=['src/'],session='o1',auth=self.o)['advice'])

 def test_deleting_a_project_forgets_its_locks_scratchpad_and_members(self):
  p=self.p
  store.lock_files(p,[{'path':'doc.md'}],session='s1',auth=self.s); store.scratchpad_post(p,'note','bye',session='s1',auth=self.s)
  store.project_delete(p,confirm=p)
  with store.connect() as c:
   for table in ('locks','scratch','project_members'):
    self.assertIsNone(c.execute(f'SELECT 1 FROM {table} WHERE project=?',(p,)).fetchone(),table)
  sam=[u for u in store.people_list()['people'] if u['id']==self.sam['id']][0]
  self.assertEqual(sam['projects'],[])

class TeamworkTogetherServerTests(TogetherBase):
 """The same story over RPC: the hub names the caller, whatever it sent."""
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,raise_server_exceptions=False)
 def rpc(self,key,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers={'Authorization':'Bearer '+key['token']})
 def test_people_and_agents_over_rpc(self):
  p=self.p; sam,vic,own=self.keys['sam'],self.keys['vic'],self.own
  lk=self.rpc(sam,'lock_files',project_id=p,locks=[{'path':'doc.md','note':'whole guide'}],session='s1',auth=self.o)
  self.assertEqual(lk.status_code,200,lk.text); self.assertEqual(lk.json()['locks'][0]['holder']['user'],self.sam['id'])
  self.assertEqual(self.rpc(vic,'lock_files',project_id=p,locks=[{'path':'src/a.py'}],session='v1').status_code,403)
  e=self.rpc(sam,'scratchpad_post',project_id=p,kind='intent',text='rewriting the guide',paths=['doc.md'],session='s1')
  self.assertEqual(e.status_code,200,e.text); self.assertEqual(e.json()['entry']['author']['label'],self.label)
  ci=self.rpc(vic,'check_interference',project_id=p,base_revision=rev(p),paths=['doc.md'],session='v1')
  self.assertEqual(ci.status_code,200,ci.text); self.assertEqual(ci.json()['verdict'],'conflict')
  no=self.rpc(own,'patch_files',project_id=p,base_revision=rev(p),summary='owner',edits=[{'path':'doc.md','old':'intro','new':'the intro'}],session='o1')
  self.assertEqual(no.status_code,409,no.text); self.assertIn('Locked',no.text)
  ok=self.rpc(sam,'patch_files',project_id=p,base_revision=rev(p),summary='sam',edits=[{'path':'doc.md','old':'intro','new':'the intro'}],session='s1')
  self.assertEqual(ok.status_code,200,ok.text); self.assertIn('the intro',text(p,'doc.md'))
