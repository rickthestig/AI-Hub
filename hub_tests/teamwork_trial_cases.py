"""The two-person teamwork trial (hub 1.58.0, client aihub-1.25.0), made repeatable. The trial ran the real hub with a test person and two
computers running the real client, locks on enforce, and turned up what the store-level teamwork tests could not see:
- a save the hub refused as a whole (someone else's lock, or newer work to merge) left .aihub/pending.json behind, and once anyone else saved,
  push, sync and pull on that computer all refused until the file was deleted by hand;
- the agent's end-of-turn save (the Stop hook) used a plain push, so a turn's work was not saved whenever someone else had saved during it;
- a held deploy named only the newest save's author, so the owner's own save on top of a team member's unapproved one looked like the reason;
- deploy_status pointed to Access settings for approvals, which moved to Settings, Approvals in hub 1.43.0;
- a person made a project maintainer whose hub-wide role caps them at member was refused with no word of why.
TeamworkClientTests is copied onto EndToEnd (one live server, the real client over HTTP) in test_hub.py; TeamworkTrialTests runs on the store."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import contextlib
import store
from hubstore import access
from hubstore.policy import Forbidden
from hub_tests.teamwork_users_cases import UsersBase, rev, single
__all__=['TeamworkTrialTests','TeamworkClientTests']

def text(p,path): return store.read_file(p,path,include_base64=False)['text']

class TeamworkTrialTests(UsersBase):
 def test_a_held_deploy_names_everyone_whose_saves_it_would_send(self):
  store.home_set(self.p,self.o)
  store.checkpoint(self.p,rev(self.p),'owner saves',files={'a.txt':enc('x\n')},auth=self.o)   # the owner's own save goes at once
  [task]=store.tasks_claim(self.o); store.tasks_report(self.o,task['id'],'done',f"Pulled revision 1 -> {task['revision']}")
  store.checkpoint(self.p,rev(self.p),'sam saves',files={'a.txt':enc('y\n')},auth=self.s)    # held: another person's save for the owner's computer
  store.checkpoint(self.p,rev(self.p),'owner on top',files={'b.txt':enc('c\n')},auth=self.o)  # waits too: it builds on Sam's
  [held]=[d for d in store.deploys_held() if d['project']==self.p]
  self.assertEqual((held['revision'],held['summary']),(rev(self.p),'owner on top'))
  self.assertIn(self.sam['name'],held['saved_by']); self.assertIn('Owner laptop',held['saved_by'])
  self.assertLess(held['saved_by'].index(self.sam['name']),held['saved_by'].index('Owner laptop'))   # in the order they saved
  [item]=[i for i in store.approvals_inbox()['waiting'] if i['kind']=='deploy' and i['project']==self.p]
  self.assertEqual(item['asked_by'],held['saved_by'])
  status=store.deploy_status(self.p)
  self.assertEqual(status['state'],'approval'); self.assertIn('Settings, Approvals',status['message']); self.assertNotIn('Access settings',status['message'])
 def test_a_held_deploy_with_no_pull_on_record_names_the_newest_save(self):
  store.home_set(self.p,self.o)
  store.checkpoint(self.p,rev(self.p),'sam saves',files={'a.txt':enc('y\n')},auth=self.s)
  [held]=[d for d in store.deploys_held() if d['project']==self.p]
  self.assertIn(self.sam['name'],held['saved_by']); self.assertNotIn(',',held['saved_by'])
 def test_a_hub_wide_role_that_caps_a_project_role_says_so(self):
  with self.assertRaises(Forbidden) as plain: access.authorize(self.s,'lock_break',{'project_id':self.p,'lock_id':'lk_x'})
  self.assertNotIn('caps it',str(plain.exception))   # a member here as well as hub-wide: nothing to explain
  store.project_member_set(self.p,self.sam['id'],'maintainer')   # Sam is a member hub-wide, so still a member here
  with self.assertRaisesRegex(Forbidden,r'is a member in that project.*the project makes them a maintainer, but their hub-wide role, member, caps it: the owner can change that in Settings, People'):
   access.authorize(self.s,'lock_break',{'project_id':self.p,'lock_id':'lk_x'})
  asked=store.hub_mode_set('single'); n=len(asked['turned_off'])   # every test shares one database, so the count varies
  self.assertTrue(asked['confirm'].startswith(f"{n} key of other people stops working" if n==1 else f"{n} keys of other people stop working"),asked['confirm'])

class TeamworkClientTests:
 """Mixin for EndToEnd: the owner's computer (folder a, the test's own key) and a team member's (folder b, their key) on a multi-user hub
 with locks on enforce, through the real client and its end-of-turn hook."""
 def _two_people(self):
  t=tag(); store.hub_mode_set('multi'); self.addCleanup(single)   # not tearDown: this class's methods are copied onto EndToEnd
  store.teamwork_settings_set({'locks':'enforce'}); self.addCleanup(store.teamwork_settings_set,{'locks':None})   # 1.159.0: never left for the next class
  person=store.person_add('Trial tester '+t,'member'); key=store.tokens_create('Tester laptop '+t,person['id'])
  store.project_member_set(self.project,person['id'],'member')
  cfg=Path(tempfile.mkdtemp())/'config.json'; cfg.write_text(json.dumps({'url':f'http://127.0.0.1:{self.port}','token':key['token']}))
  return person,cfg
 @contextlib.contextmanager
 def _as(self,cfg):
  """Run the client as the team member's computer: its own config, so its own key."""
  old=client.CONFIG; client.CONFIG=cfg
  try: yield
  finally: client.CONFIG=old
 def _put(self,root,name,body): (root/name).parent.mkdir(parents=True,exist_ok=True); (root/name).write_bytes(body.encode())
 def _turn_ends(self,root,session,message):
  client.hook('claude',{'cwd':str(root),'session_id':session,'hook_event_name':'Stop','last_assistant_message':message,'transcript_path':''})
 def test_two_people_on_two_computers_through_the_client(self):
  person,cfg=self._two_people(); pending=lambda root:(root/'.aihub'/'pending.json').exists()
  self._put(self.a,'style.css','body { color: black; }\nh1 { size: 2em; }\n'); self._put(self.a,'README.md','# Trial\n\n## Usage\n\nOpen it.\n')
  client.push(self.a,'start')
  with self._as(cfg): client.pull(self.b)
  # The member's agent locks style.css. The owner's agent changes it and its turn ends: refused, nothing saved, the edit kept, nothing pending.
  with self._as(cfg): client.api('lock_files',project_id=self.project,locks=[{'path':'style.css','note':'restyling'}],session='t1',agent='claude')
  self._put(self.a,'style.css','body { color: black; }\nh1 { size: 3em; }\n')
  with self.assertRaisesRegex(RuntimeError,r'^Locked: nothing saved\..*style\.css is locked by Trial tester'): self._turn_ends(self.a,'o1','bigger heading')
  self.assertFalse(pending(self.a)); self.assertIn('3em',(self.a/'style.css').read_text()); self.assertEqual(rev(self.project),1)
  # The member's turn ends: their lock goes first, then their work saves.
  with self._as(cfg):
   self._put(self.b,'style.css','body { color: navy; }\nh1 { size: 2em; }\n'); self._put(self.b,'README.md','# Trial\n\n## Usage\n\nOpen it and pick a colour.\n')
   self._turn_ends(self.b,'t1','navy text')
  self.assertEqual(store.locks_list(self.project)['locks'],[]); self.assertEqual(rev(self.project),2)
  self.assertIn(person['name'],store.get_project(self.project,history=False)['checkpoint']['auth'])
  # The owner's next turn ends: the hub has newer work, so it is merged into the folder (different lines of style.css) and the turn saves.
  self._turn_ends(self.a,'o1','bigger heading')
  both='body { color: navy; }\nh1 { size: 3em; }\n'
  self.assertEqual(rev(self.project),3); self.assertEqual((self.a/'style.css').read_text(),both); self.assertEqual(text(self.project,'style.css'),both)
  self.assertFalse(pending(self.a))
  # Overlapping edits (both changed the h1 line): the merge stops with nothing changed on either side, and nothing is left pending.
  with self._as(cfg):
   self._put(self.b,'style.css','body { color: navy; }\nh1 { size: 2.5em; }\n')
   with self.assertRaisesRegex(RuntimeError,r'style\.css \(both sides changed the same lines\)'): self._turn_ends(self.b,'t2','between sizes')
   self.assertFalse(pending(self.b)); self.assertIn('2.5em',(self.b/'style.css').read_text()); self.assertEqual(rev(self.project),3)
  # A pending checkpoint that an older client left behind no longer blocks the computer after someone else saved.
  self._put(self.b,'style.css','body { color: navy; }\nh1 { size: 2em; }\n')   # settled by hand: back to what it had
  client.save(self.b/'.aihub'/'pending.json',{'version':2,'meta':dict(project_id=self.project,base_revision=2,summary='old client',prompt='',next_steps='',model='',
   device='b',event_id='old-client-1'),'changed':['style.css'],'deleted':[],'manifest':client.scan(self.b,False),'bases':{}})
  with self._as(cfg): client.sync(self.b)
  self.assertFalse(pending(self.b)); self.assertEqual(client.load(self.b/'.aihub'/'state.json')['revision'],3); self.assertEqual((self.b/'style.css').read_text(),both)
  # A plain push the hub refuses for newer work drops its checkpoint too, so the next merging push needs no clean-up by hand.
  self._put(self.a,'README.md','# Trial\n\n## Usage\n\nOpen it.\n\n## Notes\n\nNone.\n'); client.push(self.a,'notes')
  with self._as(cfg):
   self._put(self.b,'style.css','body { color: navy; }\nh1 { size: 3em; }\np { margin: 0; }\n')
   with self.assertRaisesRegex(RuntimeError,'^Conflict:'): client.push(self.b,'plain push')
   self.assertFalse(pending(self.b))
   client.push_merging(self.b,'margins')
  self.assertEqual(rev(self.project),5); self.assertIn('## Notes',text(self.project,'README.md')); self.assertIn('margin',text(self.project,'style.css'))
