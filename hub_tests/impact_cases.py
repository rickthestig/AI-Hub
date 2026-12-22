"""The impact map (hubstore/impact.py, docs/impact-map.md, 1.124.0): packages one project publishes and another uses, files copied across
projects, outside libraries moved to a new major version, uses people declare, the first look that flags nothing old, waiting for quiet,
checking a flag, a board task that checks it, impact_check before a change, who may see a flag (restricted keys and people on a multi-user hub),
brief_me and the live start page, the alerts list, the settings, and the operations' access and tools."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import impact as im
from hub_tests.teamwork_users_cases import single
__all__=['ImpactTests','ImpactServerTests']
def later(minutes): return time.time()+minutes*60
BIG='# shared helper\n'+''.join(f'def helper_{i}(x):\n    return x*{i}+1\n' for i in range(20))
def pyproject(name,version): return f'[project]\nname = "{name}"\nversion = "{version}"\ndependencies = ["requests>=2"]\n'
class ImpactTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.addCleanup(lambda: im.impact_settings(dict(im.IM_DEFAULTS)))
 def project(self,name,files):
  p=store.create_project(f'{name} {self.t}','impact test')['id']; save(p,files,'first save'); return p
 def look(self,minutes=20): return im.impact_tick(later(minutes))
 def flags(self,target,source=None,**kw):
  out=im.impact_map(target,**kw)['to_check']
  return [f for f in out if source is None or f['source']==source]
 def test_a_package_change_flags_the_projects_that_use_it_once_quiet_and_never_old_changes(self):
  pkg=f'acme_tools_{self.t}'
  lib=self.project('Lib',{'pyproject.toml':pyproject(pkg,'1.2.0'),'acme/core.py':'x=1\n'})
  save(lib,{'acme/core.py':'x=2\n'},'an old change before the hub looked')
  app=self.project('App',{'requirements.txt':f'{pkg.replace("_","-").upper()}==1.2.0\nflask\n','main.py':'import acme\n'})
  other=self.project('Other',{'requirements.txt':'flask\n'})
  self.look()   # first sight: marks only
  self.assertEqual(self.flags(app,lib),[])
  m=im.impact_map(app); self.assertEqual([(u['project'],u['how']) for u in m['uses']],[(lib,'package')])
  self.assertEqual([u['project'] for u in im.impact_map(lib)['used_by']],[app])
  save(lib,{'acme/core.py':'x=3\n','pyproject.toml':pyproject(pkg,'2.0.0')},'breaking change')
  self.assertNotIn(lib,im.impact_tick(later(2)))   # not quiet yet
  self.assertEqual(im.impact_tick(later(20)).get(lib),1)
  [f]=self.flags(app,lib)
  self.assertEqual((f['kind'],f['what'],f['state']),('package','pypi:'+pkg.replace('_','-'),'open'))
  self.assertIn('version 1.2.0 to 2.0.0, a major change that may break it',f['text']); self.assertIn('acme/core.py',f['text'])
  self.assertEqual(self.flags(other),[])
  self.assertEqual([r['id'] for r in im.impact_map(lib)['raised']],[f['id']])
  self.assertEqual(im.impact_tick(later(40)).get(lib),None)   # once per new save
  save(lib,{'acme/extra.py':'y=1\n'},'another change'); im.impact_tick(later(20))
  [g]=self.flags(app,lib); self.assertEqual(g['id'],f['id'])   # the open flag is brought up to date, not doubled
  self.assertIn('acme/extra.py',g['detail']['paths']); self.assertEqual(g['detail']['version']['old'],'1.2.0')
 def test_a_copied_file_flags_the_project_that_holds_the_earlier_version_but_small_and_usual_files_do_not(self):
  text=BIG+f'# {self.t}\n'; small=f'tiny={self.t!r}\n'
  a=self.project('Copy source',{'shared/util.py':text,'small.py':small,'LICENSE':'MIT '+self.t+'\n'*300})
  b=self.project('Copy holder',{'lib/util.py':text,'small.py':small,'LICENSE':'MIT '+self.t+'\n'*300})
  self.look()
  r=im.impact_check(a,['shared/','small.py','LICENSE'])   # before the change: who holds the same files
  [hit]=[x for x in r['affected'] if x['project']==b]; self.assertEqual((hit['kind'],hit['what']),('copy','shared/util.py'))
  self.assertIn(f'Copy source {self.t} would change shared/util.py',hit['text'])
  save(a,{'shared/util.py':text+'# changed\n','small.py':'tiny=2\n','LICENSE':'Apache'+'\n'*300},'change the helper'); self.look()
  [f]=self.flags(b,a)
  self.assertEqual((f['kind'],f['what'],f['detail']['files']),('copy','shared/util.py',['lib/util.py']))
  self.assertIn('has a copy of the earlier version (lib/util.py)',f['text'])
  self.assertEqual([x for x in im.impact_check(a,['shared/'])['affected'] if x['project']==b],[])   # no longer the same file
  im.impact_settings({'copies':False}); save(a,{'shared/util.py':text},'back again'); self.look()
  self.assertEqual(len(self.flags(b,a)),1)   # copies off: nothing new
 def test_an_outside_library_moved_to_a_new_major_version_flags_other_users_of_it(self):
  lib=f'leftpad-{self.t}'
  a=self.project('Lib mover',{'package.json':json.dumps({'name':'mover-'+self.t,'dependencies':{lib:'^1.4.0'}})})
  b=self.project('Lib user',{'package.json':json.dumps({'name':'user-'+self.t,'dependencies':{lib:'1.4.2'}})})
  c=self.project('Lib current',{'package.json':json.dumps({'name':'cur-'+self.t,'dependencies':{lib:'2.0.0'}})})
  self.look()
  save(a,{'package.json':json.dumps({'name':'mover-'+self.t,'dependencies':{lib:'^1.5.0'}})},'minor move'); self.look()
  self.assertEqual(self.flags(b,a),[])   # libraries: major (the default)
  save(a,{'package.json':json.dumps({'name':'mover-'+self.t,'dependencies':{lib:'^2.0.0'}})},'major move'); self.look()
  [f]=self.flags(b,a); self.assertEqual((f['kind'],f['detail']['old'],f['detail']['new']),('library','1.5.0','2.0.0'))
  self.assertIn('a major change',f['text'])
  self.assertEqual(self.flags(c,a),[])   # already on the new version
  im.impact_settings({'libraries':'off'}); save(a,{'package.json':json.dumps({'name':'mover-'+self.t,'dependencies':{lib:'^3.0.0'}})},'off'); self.look()
  self.assertEqual(len(self.flags(b,a)),1)
 def test_a_declared_use_flags_only_for_its_paths_and_can_be_changed_and_removed(self):
  api=self.project('API',{'api/routes.py':'r=1\n','docs/notes.txt':'n\n'})
  client=self.project('Client',{'main.py':'call()\n'})
  with self.assertRaisesRegex(ValueError,'another project'): im.impact_use_set(client,client)
  with self.assertRaisesRegex(ValueError,'not found'): im.impact_use_set(client,'nope-'+self.t)
  with self.assertRaisesRegex(ValueError,'folder'): im.impact_use_set(client,api,paths=['../x'])
  u=im.impact_use_set(client,api,'the REST API',['api/','openapi.yaml'],'calls /v1')
  self.assertEqual(u['paths'],['api/','openapi.yaml'])
  self.assertEqual([(x['project'],x['how'],x['what']) for x in im.impact_map(client)['uses']],[(api,'declared','the REST API')])
  self.look()
  save(api,{'docs/notes.txt':'m\n'},'docs only'); self.look(); self.assertEqual(self.flags(client,api),[])
  save(api,{'api/routes.py':'r=2\n'},'new route'); self.look()
  [f]=self.flags(client,api); self.assertEqual((f['kind'],f['what'],f['detail']['paths']),('declared','the REST API',['api/routes.py']))
  self.assertEqual(f['text'],f"Client {self.t} uses API {self.t} (the REST API), and API {self.t} changed api/routes.py.")
  im.impact_use_set(client,api,'any change',[],use_id=u['id']); save(api,{'docs/notes.txt':'o\n'},'docs again'); self.look()
  self.assertEqual(len(self.flags(client,api)),2)
  im.impact_use_remove(client,u['id']); self.assertEqual(im.impact_map(client)['uses'],[])
  with self.assertRaisesRegex(ValueError,'not found'): im.impact_use_remove(client,u['id'])
 def test_checking_dropping_reopening_and_a_board_task_that_checks_it(self):
  api=self.project('Board API',{'api/a.py':'a=1\n'}); user=self.project('Board user',{'x.py':'x\n'})
  im.impact_use_set(user,api); self.look(); save(api,{'api/a.py':'a=2\n'},'change'); self.look()
  [f]=self.flags(user,api)
  with self.assertRaisesRegex(ValueError,'state'): im.impact_flag_set(user,f['id'],'maybe')
  with self.assertRaisesRegex(ValueError,'not found'): im.impact_flag_set(api,f['id'],'checked')   # only on the flagged project
  self.assertEqual(im.impact_flag_set(user,f['id'],'dropped')['state'],'dropped'); self.assertEqual(self.flags(user,api),[])
  self.assertEqual([x['state'] for x in self.flags(user,api,closed=True)],['dropped'])
  im.impact_flag_set(user,f['id'],'open')
  t=im.impact_flag_board(user,f['id'])
  with self.assertRaisesRegex(ValueError,'already open'): im.impact_flag_board(user,f['id'])
  with store.connect() as c:
   row=c.execute('SELECT project,title,detail FROM board_tasks WHERE id=?',(t['board_task'],)).fetchone()
   self.assertEqual(row['project'],user); self.assertIn('Check against the change in Board API',row['title']); self.assertIn(f['text'],row['detail'])
   c.execute("UPDATE board_tasks SET status='done' WHERE id=?",(t['board_task'],))
  self.look(); [g]=self.flags(user,api,closed=True); self.assertEqual((g['state'],g['closed_by']),('checked','the board task'))
 def test_restricted_keys_and_people_see_only_flags_between_projects_they_may_read(self):
  api=self.project('Hidden API',{'api/a.py':'a=1\n'}); user=self.project('Seen user',{'x.py':'x\n'})
  im.impact_use_set(user,api,'hidden'); self.look(); save(api,{'api/a.py':'a=2\n'},'change'); self.look()
  self.assertEqual(len(self.flags(user,api)),1)
  key=store.tokens_create('Impact limited '+self.t)['id']; store.access_grant(user,key); store.device_restrict(key)
  self.assertEqual(im.impact_map(user,auth=key)['to_check'],[]); self.assertEqual(im.impact_map(user,auth=key)['uses'],[])
  with store.connect() as c: self.assertEqual(im.impact_lines(c,user),[])   # a reader of the project cannot read the other one
  with self.assertRaisesRegex(ValueError,'Source project not found'): im.impact_use_set(user,api,auth=key)
  with self.assertRaisesRegex(ValueError,'Flag not found'): im.impact_flag_set(user,self.flags(user,api)[0]['id'],'checked',auth=key)
  store.access_grant(api,key)
  self.assertEqual(len(im.impact_map(user,auth=key)['to_check']),1)
  with store.connect() as c: self.assertEqual(len(im.impact_lines(c,user)),1)
  store.tokens_revoke(key)
  store.hub_mode_set('multi'); self.addCleanup(single)
  sam=store.person_add('Sam impact '+self.t,'member'); mia=store.person_add('Mia impact '+self.t,'member')
  s=store.tokens_create('sam '+self.t,sam['id'])['id']; m=store.tokens_create('mia '+self.t,mia['id'])['id']
  store.project_member_set(user,sam['id'],'member'); store.project_member_set(user,mia['id'],'member'); store.project_member_set(api,mia['id'],'member')
  self.assertEqual(im.impact_map(user,auth=s)['to_check'],[]); self.assertEqual(len(im.impact_map(user,auth=m)['to_check']),1)
  with store.connect() as c:
   self.assertEqual(im.impact_lines(c,user),[])   # Sam reads the project and not the other one
   self.assertEqual(im._people(c,user,api)&{sam['id']},set())
  store.project_member_set(api,sam['id'],'viewer')
  with store.connect() as c: self.assertEqual(len(im.impact_lines(c,user)),1)
 def test_brief_me_the_live_start_page_the_alerts_list_and_settings(self):
  api=self.project('Brief API',{'api/a.py':'a=1\n'}); user=self.project('Brief user',{'x.py':'x\n'})
  im.impact_use_set(user,api,'the API'); self.look(); save(api,{'api/a.py':'a=2\n'},'change'); self.look()
  self.assertIn('Changes in other projects to check (impact map)',store.brief_me(user,'anything')['brief'])
  self.assertIn('**Changes in other projects to check (impact map):**',store.start_page(user)['block'])
  with store.connect() as c: self.assertIn((f'Brief user {self.t}',1),im.impact_alerts(c))
  self.assertIn('impact',[a['id'] for a in store.alerts()])
  for bad in ({'quiet':-1},{'quiet':True},{'libraries':'some'},{'on':'yes'},{'other':1}):
   with self.assertRaises(ValueError): im.impact_settings(bad)
  self.assertEqual(im.impact_settings({'on':False,'quiet':0})['settings']['quiet'],0)
  save(api,{'api/a.py':'a=3\n'},'while off'); self.assertEqual(self.look(),{})
  im.impact_settings({'on':True})
  with self.assertRaisesRegex(ValueError,'paths'): im.impact_check(api,[])
  self.assertIn('impact',store.NT_EVENTS); self.assertIn('impact',store.NT_PERSON_EVENTS); self.assertNotIn('impact',store.NT_OPT_IN)
class ImpactServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app)
 def test_rpc_access_and_tools(self):
  from hubweb import operations
  ops=('impact_map','impact_check','impact_use_set','impact_use_remove','impact_flag_set','impact_flag_board')
  for op in ops:
   self.assertIn(op,operations.OPS); self.assertEqual(self.server._rpc_args(op,{'auth':'someone else'},'k1')['auth'],'k1')
  self.assertTrue({'impact_map','impact_check'}<=store.READ_OPS); self.assertTrue(set(ops[2:])<=set(store.WRITES))
  self.assertIn('impact_settings',operations.ADMIN); self.assertNotIn('impact_settings',operations.OPS)
  from hubstore import guardrails as gr
  self.assertEqual(gr.action_of('impact_flag_board',{}),'handoff'); self.assertEqual(gr.action_of('impact_flag_set',{}),'save'); self.assertEqual(gr.action_of('impact_map',{}),'')
  self.assertIn('impact_flag_board',store.SENDS)
  tools={t.name for t in __import__('asyncio').run(self.server.mcp.list_tools())}
  self.assertTrue(set(ops)<=tools)
  self.assertGreaterEqual(tuple(int(x) for x in self.server.VERSION.split('.')),(1,124,0))
  with open(os.path.join(str(ROOT),'static','index.html'),encoding='utf-8') as f: html=f.read()
  self.assertLess(html.index('static/js/impact.js'),html.index('static/js/handoffs.js'))
