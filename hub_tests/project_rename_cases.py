"""Rename a project and edit its description (hub 1.218.0, audit Q-33; hubstore/projects.py project_rename, static/js/project-rename.js).

The rules are create_project's; the project's id never changes; everything that shows the name reads it from the project's row, so it follows
at once, while text written earlier (a start page's title) and the id keep the old name. Who may: the portal's owners on either kind of hub,
and on a multi-user hub a maintainer of the project through their own key. Each change is in the audit log with the old and the new name."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import access, peer_hubs as ph
from hubstore.policy import Forbidden
from hubweb import operations
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import UsersBase, single
__all__=['ProjectRenameTests','ProjectRenameFollowTests','ProjectRenamePeopleTests','ProjectRenameAdminTests','ProjectRenamePortalTests']

KIT='AI Hub Agent Kit'
def rev(p): return store.get_project(p,history=False)['revision']
def last_audit(p):
 return next((a for a in store.audit_list() if a['operation']=='project_rename' and a['target'].startswith(p+':')),None)

class ProjectRenameTests(unittest.TestCase):
 """One-person hub, the store's own rules."""
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Typo nmae '+self.t,'First words')['id']; save(self.p,{'a.txt':'a\n'})
 def test_name_and_description_change_and_the_id_stays(self):
  before=store.get_project(self.p,history=False)
  got=store.project_rename(self.p,name='  Typo name '+self.t+'  ')
  self.assertEqual((got['id'],got['name'],got['description'],got['changed'],got['was']),(self.p,'Typo name '+self.t,'First words',['name'],'Typo nmae '+self.t))
  got=store.project_rename(self.p,description='Second words')
  self.assertEqual((got['name'],got['description'],got['changed']),('Typo name '+self.t,'Second words',['description'])); self.assertNotIn('was',got)
  got=store.project_rename(self.p,name='Both '+self.t,description='')
  self.assertEqual((got['name'],got['description'],got['changed']),('Both '+self.t,'',['name','description']))
  after=store.get_project(self.p,history=False)
  self.assertEqual((after['id'],after['revision'],after['updated'],after['manifest']),(before['id'],before['revision'],before['updated'],before['manifest']))   # not a save: no revision, no deploy
  self.assertEqual([r['name'] for r in store.list_projects() if r['id']==self.p],['Both '+self.t])
 def test_the_same_values_change_nothing_and_leave_no_audit_line(self):
  got=store.project_rename(self.p,name='Typo nmae '+self.t,description='First words')
  self.assertEqual(got['changed'],[]); self.assertIsNone(last_audit(self.p))
 def test_rules_are_the_ones_create_project_has(self):
  for bad in ('','   ','x'*121,7,['a']):
   with self.assertRaisesRegex(ValueError,r'Name required \(up to 120 characters\)'): store.project_rename(self.p,name=bad)
   if isinstance(bad,str):
    with self.assertRaisesRegex(ValueError,r'Name required \(up to 120 characters\)'): store.create_project(bad)   # the same words
  with self.assertRaisesRegex(ValueError,'new name, a new description, or both'): store.project_rename(self.p)
  with self.assertRaisesRegex(ValueError,'must be text'): store.project_rename(self.p,description=5)
  with self.assertRaisesRegex(ValueError,'Project not found'): store.project_rename('nope-'+self.t,name='x')
  self.assertEqual(store.project_rename(self.p,name='y'*120)['name'],'y'*120)
  self.assertEqual(len(store.project_rename(self.p,description='d'*10050)['description']),10000)   # kept up to 10,000, as at creation
  self.assertEqual(len(store.create_project('Long text '+self.t,'d'*10050)['description']),10000)
  self.assertEqual(store.get_project(self.p,history=False)['name'],'y'*120)   # a refused call changed nothing
 def test_two_projects_may_share_a_name_as_at_creation(self):
  other=store.create_project('Twin '+self.t)['id']
  self.assertEqual(store.project_rename(self.p,name='Twin '+self.t)['name'],'Twin '+self.t)
  self.assertEqual(sorted(r['id'] for r in store.list_projects() if r['name']=='Twin '+self.t),sorted([self.p,other]))
 def test_an_archived_project_can_be_renamed(self):
  store.project_archive(self.p)
  got=store.project_rename(self.p,name='Put away '+self.t)
  self.assertEqual((got['name'],got['archived']),('Put away '+self.t,True)); self.assertTrue(store.get_project(self.p,history=False)['archived'])
 def test_the_reserved_name_follows_create_project(self):
  with store.connect() as c: live=[r[0] for r in c.execute('SELECT p.id FROM projects p LEFT JOIN project_flags f ON f.project=p.id WHERE lower(trim(p.name))=? AND f.archived IS NULL',(KIT.lower(),))]
  for p in live: store.project_archive(p)
  try:
   self.assertEqual(store.project_rename(self.p,name=KIT)['name'],KIT)   # none is live: allowed, as create_project allows it
   other=store.create_project('Other '+self.t)['id']
   with self.assertRaisesRegex(ValueError,'already exists: computers install the one project with that name'): store.project_rename(other,name='ai hub  agent KIT')
   with self.assertRaisesRegex(ValueError,'keeps its name'): store.project_rename(self.p,name='Old kit '+self.t)   # computers find it by this name
   self.assertEqual(store.project_rename(self.p,description='The kit')['description'],'The kit')   # its description is free
   store.project_archive(self.p)
   self.assertEqual(store.project_rename(self.p,name='Old kit '+self.t)['name'],'Old kit '+self.t)   # archived: it no longer counts
  finally:
   store.project_archive(self.p)
   for p in live: store.project_archive(p,False)
 def test_the_audit_log_has_the_old_and_the_new_name(self):
  store.project_rename(self.p,name='Typo name '+self.t)
  a=last_audit(self.p)
  self.assertEqual((a['actor'],a['target']),('web',f'{self.p}: "Typo nmae {self.t}" to "Typo name {self.t}"'))
  store.project_rename(self.p,description='New words')
  self.assertEqual(last_audit(self.p)['target'],f'{self.p}: description changed')
 def test_only_the_portal_renames_on_a_one_person_hub(self):
  single()
  key=store.tokens_create('Laptop '+self.t)['id']
  with self.assertRaisesRegex(Forbidden,'changed in the portal'): store.project_rename(self.p,name='By a computer',auth=key)
  self.assertEqual(store.project_rename(self.p,name='By the portal '+self.t,auth='web')['changed'],['name'])
  with self.assertRaisesRegex(Forbidden,'Only an owner'): store.project_rename(self.p,name='x',_actor=dict(user='u',name='Sec',role='security'))
  store.key_policy(key,read_only=True,can_publish=True)
  with self.assertRaisesRegex(Forbidden,'read-only'): access.authorize(key,'project_rename',{'project_id':self.p})

class ProjectRenameFollowTests(unittest.TestCase):
 """The places that show a project's name: each reads it from the project's row, so it is the new one at once."""
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,raise_server_exceptions=False)
 def setUp(self):
  self.t=tag(); self.old='Quartz '+self.t; self.new='Basalt '+self.t
  self.p=store.create_project(self.old,'A project about rocks')['id']; save(self.p,{'a.txt':'a\n'})
 def test_lists_search_handoffs_memories_briefs_and_packages_follow(self):
  dev=store.tokens_create('pc-'+self.t)['id']
  h=store.handoff_create(dev,self.p,note='carry on')
  store.memory_save(self.p,'rocks-'+self.t,'Granite is hard')
  store.project_rename(self.p,name=self.new)
  self.assertEqual([x['project_name'] for x in store.handoffs_list(self.p) if x['id']==h['id']],[self.new])
  self.assertIn(self.new,[m.get('project_name') for m in store.memory_catalog() if m.get('project_id')==self.p])
  found=store.search_everything(self.new,kinds=['projects'])['groups']['projects']
  self.assertEqual([x['project'] for x in found],[self.p])
  old=store.search_everything(self.old,kinds=['projects'])['groups']['projects']   # the old words still find it, through its id, under its new name
  self.assertEqual([(x['project'],x['name']) for x in old],[(self.p,self.new)])
  self.assertTrue(store.brief_me(self.p,'rocks')['brief'].startswith('# Brief: '+self.new))
  self.assertEqual(store.project_state(self.p)['name'],self.new)
  self.assertEqual(json.loads(store.setup_package_export(self.p)['text'])['name'],self.new)
 def test_text_written_earlier_and_the_id_keep_the_old_name(self):
  store.start_page_write(self.p)
  page=store.read_file(self.p,'AI_CONTEXT.md')['text']
  self.assertTrue(page.startswith('# '+self.old))
  at=rev(self.p)
  store.project_rename(self.p,name=self.new)
  self.assertEqual(rev(self.p),at)   # the hub does not rewrite files for a rename
  self.assertTrue(store.read_file(self.p,'AI_CONTEXT.md')['text'].startswith('# '+self.old))   # the title is the people's own text
  self.assertIn('quartz',self.p)   # the id was made from the first name and never changes
 def test_a_share_link_shows_the_new_name(self):
  store.share_links_hub_set(True); self.addCleanup(store.share_links_hub_set,False)
  link=store.share_link_create(self.p,label='for a reader')
  token=link['path'].rsplit('/',1)[-1]
  self.assertEqual(store.share_view(token)['name'],self.old)
  store.project_rename(self.p,name=self.new)
  self.assertEqual(store.share_view(token)['name'],self.new)
 def test_another_hub_linked_to_the_project_shows_the_new_name_after_its_next_look(self):
  guest=store.create_project('Linked '+self.t)['id']
  def transport(method,url,headers,body,allow_local):
   path=url[len('https://hub.test/ai'):]
   r=self.http.request(method,path,content=body,headers=headers)
   return r.status_code,r.content
  p=unittest.mock.patch.object(ph,'_peer_http',side_effect=transport); p.start(); self.addCleanup(p.stop)
  p=unittest.mock.patch.object(ph,'notify_event',side_effect=lambda *a,**k:None); p.start(); self.addCleanup(p.stop)
  def tidy():
   with store.connect() as c: linked=c.execute('SELECT 1 FROM peer_links WHERE project=?',(guest,)).fetchone()
   if linked: store.peer_link_remove(guest)
   for s in store.peer_shares_list(self.p): store.peer_share_remove(s['id'])
   single()
  self.addCleanup(tidy)
  code=store.peer_share_create(self.p,'Lab hub')['code']
  store.peer_link_set(guest,code=code,name='Office hub')
  self.assertEqual(store.peer_link_get(guest)['remote_name'],self.old)
  store.project_rename(self.p,name=self.new)
  store.peer_link_sync_now(guest)
  self.assertEqual(store.peer_link_get(guest)['remote_name'],self.new)

class ProjectRenamePeopleTests(UsersBase):
 """A multi-user hub: a maintainer of the project may, through their own key; a member, a viewer, someone outside it and the owner's own
 computers may not."""
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  from hubweb import login_creds as lc
  import server
  cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def h(self,who): return {'Authorization':'Bearer '+self.keys[who]['token']}
 def test_the_store_checks_the_role(self):
  got=store.project_rename(self.p,name='By Mia '+self.t,auth=self.m)
  self.assertEqual(got['name'],'By Mia '+self.t)
  a=last_audit(self.p); self.assertIn('Mia '+self.t,a['actor']); self.assertIn('"By Mia '+self.t+'"',a['target'])
  with self.assertRaisesRegex(Forbidden,'Sam .* is not a maintainer of this project'): store.project_rename(self.p,name='By Sam',auth=self.s)
  with self.assertRaisesRegex(Forbidden,'not a maintainer'): store.project_rename(self.p,name='By Vic',auth=self.v)
  with self.assertRaisesRegex(Forbidden,'not a maintainer'): store.project_rename(self.q,name='Not theirs',auth=self.m)
  with self.assertRaisesRegex(Forbidden,'changed in the portal'): store.project_rename(self.p,name='By a computer',auth=self.o)   # the owner's own computer
  self.assertEqual(store.project_rename(self.p,description='The owner, in the portal')['changed'],['description'])
  store.person_set(self.mia['id'],disabled=True)
  with self.assertRaisesRegex(Forbidden,'not a maintainer'): store.project_rename(self.p,name='Disabled',auth=self.m)
  self.assertEqual(store.get_project(self.p,history=False)['name'],'By Mia '+self.t)
 def test_over_rpc_with_each_persons_key(self):
  self.assertIn('project_rename',operations.OPS); self.assertNotIn('project_rename',operations.ADMIN)
  r=self.rpc(self.h('mia'),'project_rename',project_id=self.p,name='Rpc Mia '+self.t,auth='web')   # auth is the hub's to say, never the caller's
  self.assertEqual(r.status_code,200,r.text); self.assertEqual((r.json()['name'],r.json()['was']),('Rpc Mia '+self.t,'Team '+self.t))
  self.assertIn('Mia '+self.t,last_audit(self.p)['actor'])
  heads=dict(sam=self.h('sam'),vic=self.h('vic'),own={'Authorization':'Bearer '+self.own['token']})
  for who,why in (('sam','not a maintainer'),('vic','does not allow'),('own','changed in the portal')):
   r=self.rpc(heads[who],'project_rename',project_id=self.p,name='No '+who); self.assertEqual(r.status_code,403,who); self.assertIn(why,r.json()['error'])
  r=self.rpc(self.h('mia'),'project_rename',project_id=self.q,name='Not hers'); self.assertEqual(r.status_code,403); self.assertIn('not a member',r.json()['error'])
  self.assertEqual(self.rpc(self.h('mia'),'project_rename',project_id=self.p,name='').status_code,400)
  r=self.rpc(self.web,'project_rename',project_id=self.p,name='Rpc owner '+self.t,description='Team work'); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(last_audit(self.p)['actor'],'web')
  # the audit trail: who, the new name as sent and the old one whole
  e=next(e for e in store.audit_trail_list(op='project_rename',limit=20)['entries'] if e['project']==self.p and e['outcome']=='ok')
  self.assertEqual((e['key'],e['detail'].get('name'),e['detail'].get('was')),('web','Rpc owner '+self.t,'Rpc Mia '+self.t))
  self.assertEqual(store.get_project(self.p,history=False)['name'],'Rpc owner '+self.t)
 def test_a_protected_project_and_a_read_only_key(self):
  store.project_protect(self.p,True); self.addCleanup(store.project_protect,self.p,False)
  r=self.rpc(self.h('mia'),'project_rename',project_id=self.p,name='Protected'); self.assertEqual(r.status_code,403); self.assertIn('protected',r.json()['error'])
  store.access_grant(self.p,self.m)
  self.assertEqual(self.rpc(self.h('mia'),'project_rename',project_id=self.p,name='Granted '+self.t).status_code,200)
  store.key_policy(self.m,read_only=True,can_publish=True)
  r=self.rpc(self.h('mia'),'project_rename',project_id=self.p,name='Read only'); self.assertEqual(r.status_code,403); self.assertIn('read-only',r.json()['error'])
 def test_it_is_not_an_agent_tool(self):
  for f in sorted((ROOT/'hubweb').glob('mcp_*.py')): self.assertNotIn('project_rename',f.read_text(encoding='utf-8'),f.name)

class ProjectRenameAdminTests(AdminBase):
 """Hub admins who sign in as themselves: a co-owner renames as the portal does and is named in the log; a narrower admin only where they
 are a maintainer of the project, like any other person."""
 def test_a_co_owner_and_a_narrower_admin(self):
  own,own_u=self.make_admin('own-'+self.t,'owner'); sec,sec_u=self.make_admin('sec-'+self.t,'security')
  r=self.me(own,'project_rename',project_id=self.q,name='Co-owned '+self.t); self.assertEqual(r.status_code,200,r.text)
  a=last_audit(self.q); self.assertIn('(co-owner)',a['actor']); self.assertIn('"SSO other '+self.t+'" to "Co-owned '+self.t+'"',a['target'])
  r=self.me(sec,'project_rename',project_id=self.q,name='Not theirs'); self.assertEqual(r.status_code,403,r.text)   # not in that project at all
  store.project_member_set(self.p,sec_u,'member')
  r=self.me(sec,'project_rename',project_id=self.p,name='A member'); self.assertEqual(r.status_code,403); self.assertIn('not a maintainer',r.json()['error'])
  store.person_set(sec_u,role='maintainer'); store.project_member_set(self.p,sec_u,'maintainer')
  r=self.me(sec,'project_rename',project_id=self.p,name='Sec keeps '+self.t); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(store.get_project(self.p,history=False)['name'],'Sec keeps '+self.t)
  who=self.me(sec,'portal_whoami').json()
  self.assertNotIn('project_rename',who['ops'])   # the portal asks project_members before it shows them the button (static/js/project-rename.js)
  mine=[m for m in self.me(sec,'project_members',project_id=self.p).json()['members'] if m['user']==who['user']]
  self.assertEqual([m['effective'] for m in mine],['maintainer'])
 def test_a_person_who_is_no_admin_renames_from_their_own_page(self):
  plain=self.session('mnt-'+self.t,('hub-maint','proj-a-maint'))
  r=self.me(plain,'project_rename',project_id=self.p,description='From my page'); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(store.get_project(self.p,history=False)['description'],'From my page')
  self.assertEqual(self.me(plain,'project_rename',project_id=self.q,name='Not mine').status_code,403)

@unittest.skipUnless(__import__('shutil').which('node'), 'node is not installed')   # the deploy gate's container has no node (fix after revision 970)
class ProjectRenamePortalTests(unittest.TestCase):
 def test_the_pop_up(self):
  """portal_tests/project_rename_test.js: the rules shown in the pop-up, who sees the button, what changes on screen after Save."""
  import subprocess
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'project_rename_test.js')],capture_output=True,text=True,timeout=120)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
  for args in (['--check',str(ROOT/'static'/'js'/'project-rename.js')],['--check',str(ROOT/'static'/'js'/'me.js')],[str(ROOT/'portal_tests'/'private_names_test.js')]):
   r=subprocess.run(['node',*args],capture_output=True,text=True,timeout=120)   # the scripts parse; no shared script calls a wrapped script's own helper
   self.assertEqual(r.returncode,0,' '.join(args)+': '+r.stdout+r.stderr)
 def test_the_page_loads_the_script_after_what_it_wraps(self):
  page=(ROOT/'static'/'index.html').read_text(encoding='utf-8')
  self.assertEqual(page.count('static/js/project-rename.js'),1)
  self.assertLess(page.index('static/js/detail.js'),page.index('static/js/project-rename.js'))
  self.assertLess(page.index('static/js/project-rename.js'),page.index('static/app.js'))
