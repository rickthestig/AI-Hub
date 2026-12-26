"""Point and fix (hub 1.312.0, docs/point-and-fix.md, builtin/plugins/point-and-fix) and the previews a plugin's screen may ask for (hubstore/plugin_previews.py, previews.py
project_preview_start, static/js/plugin-previews.js, static/preview-shim.js): who may start, stop and open one, what a plugin never hears, and the plugin itself, run in node."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json as _json, re as _re, shutil as _shutil, subprocess as _subprocess
import store
from hubstore import plugin_calls as pc, plugins as pl, preview_open as po, previews
from hubweb import audit_web, plugin_ops, preview_relay as relay
from hub_tests import plugin_app_cases as pa, preview_open_cases as pv
from hub_tests.admins_cases import AdminBase
from hub_tests.board_cases import _Base, _task
from hub_tests.teamwork_users_cases import single
__all__=['ProjectPreviewTests','PluginPreviewTests','PluginPreviewPageTests','PluginPreviewPeopleTests','PointAndFixTests']
_DIR=ROOT/'builtin'/'plugins'/'point-and-fix'
_read=lambda p:p.read_text(encoding='utf-8')
STACKS=dict(docker=True,allowed=True,stacks=[])
LIVE='Revision 1 is live\nPreview at http://127.0.0.1:49153 (web)'
def _row(id): return pa._sql('SELECT * FROM board_previews WHERE id=?',id)[0]

class _Box(_Base):
 """A project with a compose file and a computer that runs previews."""
 def setUp(self):
  super().setUp(); single(); pv.clear(); pa.clear(); self.addCleanup(self.gone)
  self.p=store.create_project('Shop '+self.t)['id']; save(self.p,{'app.py':'print(1)\n','deploy/compose.yaml':'services: {}\n'},'start')
  self.box=store.tokens_create('Preview box '+self.t)['id']; store.deploy_found_report(self.box,STACKS); po._CALLED[self.box]=time.time()
 def gone(self):
  pv.clear(); pa.clear(); pa._sql('DELETE FROM deploy_found WHERE device=?',self.box); store.tokens_revoke(self.box); single()
 def up(self,result=LIVE,status='done'):
  """The computer does what waits for it."""
  for t in store.tasks_claim(self.box): store.tasks_report(self.box,t['id'],status if t['kind']=='sync' else 'done',result if t['kind']=='sync' else 'Ready')
  previews.pv_sweep()
 def call(self,method,project=None,_plugin='shelf',**args): return plugin_ops.plugin_call(_plugin,'previews.'+method,args,self.p if project is None else project)
 def ok(self,method,**args): r=self.call(method,**args); self.assertIn('ok',r,r); return r['ok']
 def no(self,code,method,**args): r=self.call(method,**args); self.assertEqual((r.get('refused') or r).get('code'),code,r); return r['refused']['error']

class ProjectPreviewTests(_Box):
 def test_the_project_as_it_is_now_without_a_task(self):
  a=store.project_preview_start(self.p,2,by='Me'); self.assertEqual((a['task'],a['candidate'],a['state'],a['title']),('','rev:1','starting',f'Shop {self.t}, revision 1')); self.assertEqual(store.read_file(a['preview'],'app.py',include_base64=False)['text'],'print(1)\n')
  self.up(); save(self.p,{'app.py':'print(2)\n'},'moved on'); previews.pv_sweep(); got=store.board_preview_get(a['id']); self.assertEqual((got['state'],got['addresses']),('running',['http://127.0.0.1:49153 (web)']),'it goes on when the project moves on')
  other=store.create_project('Other '+self.t)['id']; save(other,{'compose.yaml':'services: {}\n'},'start'); o=store.project_preview_start(other); b=store.project_preview_start(self.p); self.assertEqual([_row(x['id'])['state'] for x in (a,b,o)],['stopping','starting','starting'],'one of a project, and never another project\'s'); self.assertEqual(b['candidate'],'rev:2')
  self.assertIn(b['id'],[x['id'] for x in store.board_previews()]); self.assertEqual(store.board_previews('bt_x'),[])
  with self.assertRaisesRegex(ValueError,'is a preview itself'): store.project_preview_start(b['preview'])
  for bad in (0,73,True,'4'):
   with self.assertRaises(ValueError): store.project_preview_start(self.p,bad)
  with self.assertRaisesRegex(ValueError,'No such project'): store.project_preview_start('nope')
  bare=store.create_project('Bare '+self.t)['id']
  with self.assertRaisesRegex(ValueError,'no Docker compose file'): store.project_preview_start(bare)
  previews.pv_sweep(time.time()+3*3600); self.assertEqual(_row(b['id'])['state'],'starting','two hours are over, four are not'); previews.pv_sweep(time.time()+5*3600); self.assertEqual((_row(b['id'])['state'],_row(b['id'])['why']),('stopping','It expired'))
  for t in store.tasks_claim(self.box): store.tasks_report(self.box,t['id'],'done','gone')
  previews.pv_sweep(); self.assertEqual(_row(b['id'])['state'],'ended'); self.assertNotIn(b['preview'],[p['id'] for p in store.list_projects()])
 def test_it_goes_with_its_project(self):
  a=store.project_preview_start(self.p); self.up(); store.preview_open_set(on=True); o=store.preview_open('',a['id'])['opening']; self.assertEqual(o['title'],f'Shop {self.t}, revision 1'); self.assertEqual([x['title'] for x in store.preview_list('')],[o['title']]); self.assertEqual(store.preview_page('',a['id'])['title'],o['title'])
  store.project_delete(self.p,confirm=self.p); previews.pv_sweep(); self.assertEqual((_row(a['id'])['state'],_row(a['id'])['why']),('stopping','Its project was deleted')); self.assertTrue(po.po_check(o['id'])[1]); self.assertEqual(len([t for t in store.tasks_claim(self.box) if t['kind']=='deploy_teardown']),1)
 def test_the_same_files_as_the_computer_looks_for(self):
  names=_re.search(r"COMPOSE_NAMES = \(([^)]*)\)",_read(ROOT/'client'/'aihubclient'/'docker_deploy.py'))[1]; self.assertEqual(previews.PV_COMPOSE,tuple(_re.findall(r"'([^']+)'",names)))

class PluginPreviewTests(_Box):
 def setUp(self): super().setUp(); pa.on(pa.app(previews=True))
 def test_switched_off_it_says_who_turns_it_on_and_stays_off(self):
  g=self.ok('list'); self.assertEqual((g['on'],g['can_start'],g['previews'],g['computers']),(False,False,[],[])); self.assertRegex(g['why'],'An owner turns that on in Settings, Projects'); self.assertIn('An owner turns that on',self.no('refused','start')); self.assertFalse(store.preview_open_settings()['on']); self.assertEqual(pa._sql('SELECT * FROM board_previews'),[])
  store.preview_open_set(on=True); self.assertEqual([c['id'] for c in self.ok('list')['computers']],[self.box]); store.deploy_found_report(self.box,dict(docker=True,allowed=False,stacks=[])); pa._sql('DELETE FROM deploy_found WHERE device<>?',self.box); g=self.ok('list'); self.assertEqual((g['on'],g['can_start']),(False,False)); self.assertIn('deploys docker on',g['why'])
 def test_start_open_and_stop(self):
  store.preview_open_set(on=True); self.assertTrue(self.ok('list')['can_start']); id=self.ok('start',hours=1,computer=self.box)['id']; [r]=self.ok('list')['previews']; self.assertEqual((r['id'],r['task'],r['revision'],r['ready'],r['own']),(id,'',1,False,True)); self.assertIn('is starting on',r['words']); self.assertNotIn(self.box,_json.dumps(r))
  self.up(); [r]=self.ok('list')['previews']; self.assertEqual((r['words'],r['ready'],r['services']),('',True,['web'])); self.assertNotIn('127.0.0.1',_json.dumps(r),'its address is no business of the plugin')
  self.assertIsNone(self.ok('look',id=id)['opening']); self.no('closed','enter',id=id); o=self.ok('open',id=id); self.assertEqual((o['fresh'],o['opening']['outside']),(True,False)); got=self.ok('enter',id=id); token=got['url'].rstrip('/').rsplit('/',1)[1]; self.assertRegex(got['url'],r'^/ai/oauth/preview/[\w-]{20,}/$'); self.assertIn(token,relay.TOKENS)
  again=self.ok('open',id=id,outside=True); self.assertEqual((again['fresh'],again['opening']['id'],again['opening']['outside']),(False,o['opening']['id'],True)); self.assertNotIn(token,relay.TOKENS,'other rules, another address'); self.assertTrue(self.ok('open',id=id)['opening']['outside'],'left as it was')
  self.assertEqual(self.ok('close',id=id),dict(closed=True)); self.assertEqual(self.ok('close',id=id),dict(closed=False)); self.assertIn('Closed by you',self.ok('look',id=id)['ended'])
  self.assertEqual(self.ok('stop',id=id)['state'],'stopping'); self.assertEqual(self.ok('list')['previews'],[]); self.assertIn('not running any more',self.ok('look',id=id)['words'])
 def test_what_is_in_the_way_in_words(self):
  store.preview_open_set(on=True); id=self.ok('start')['id']; self.up('port is taken','failed'); self.assertIn('It did not start on',self.ok('list')['previews'][0]['words']); self.assertIn('port is taken',self.ok('look',id=id)['words']); pc._PC_CALLS.clear()
  id=self.ok('start')['id']; self.up(); po._CALLED.clear(); self.assertRegex(self.ok('list')['previews'][0]['words'],'does not answer|deploys previews on|newer AI Hub client'); bare=store.create_project('Bare '+self.t)['id']; g=self.call('list',bare)['ok']; self.assertFalse(g['can_start']); self.assertIn('compose file',g['start_why'])
 def test_the_same_way_in_where_previews_have_a_host_of_their_own(self):
  store.preview_open_set(on=True,host='previews.example.net'); id=self.ok('start')['id']; self.up(); self.ok('open',id=id); self.assertRegex(self.ok('enter',id=id)['url'],r'^/ai/oauth/preview/')
 def test_only_this_project_and_only_with_the_permission(self):
  store.preview_open_set(on=True); id=self.ok('start')['id']; q=store.create_project('Else '+self.t)['id']
  for m in ('look','open','enter','close','stop'): self.assertEqual(self.call(m,q,id=id)['refused']['code'],'not_found',m); self.no('not_found',m,id='pv_0'); self.no('not_found',m,id=['x'])
  self.assertEqual(self.call('list',q)['ok']['previews'],[]); self.assertEqual(self.call('list','')['refused']['code'],'project'); self.no('bad','start',hours=99); self.no('bad','start',project_id=q); self.no('bad','start',computer='nobody')
  pa.on(dict(pa.app(),id='twin',name='Twin')); self.assertEqual({self.call(m,_plugin='twin',**a)['refused']['code'] for m,a in (('list',{}),('start',{}),('start_task',dict(task='x')))},{'not_approved'}); store.plugin_turn_off('shelf'); self.no('off','list')
 def work(self,ask):
  """The board task of a plugin's request, handed to an agent and answered with a change."""
  store.board_agent_set(self.w1,'worker','opencode'); store.board_settings_set(review='off',any_agent=False,merge_reviewed=False); store.board_tick(); h,*_=_task(self.w1); store.prompt_handoff_claim(self.w1,h)
  store.propose_change(project_id=self.p,base_revision=1,title='Work',edits=[{'path':'app.py','content':'print(2)\n'}],auth=self.w1,worker_handoff=h); return pa._sql('SELECT id FROM board_tasks WHERE handoff=?',h)[0]['id']
 def test_work_this_plugin_asked_for_and_no_other(self):
  store.preview_open_set(on=True); ask=store.board_task_add('Fix it',project_id=self.p,kind='task')['id']; self.no('not_found','start_task',task=ask); self.no('not_found','start_task',task=7)
  pa._sql("INSERT INTO plugin_asks(task,plugin,project,at,who) VALUES(?,'shelf',?,?,'Me')",ask,self.p,time.time()); self.assertIn('not handed anything back',self.no('refused','start_task',task=ask)); self.assertEqual(self.work(ask),ask)
  id=self.ok('start_task',task=ask)['id']; self.assertEqual((_row(id)['task'],store.read_file(_row(id)['preview'],'app.py',include_base64=False)['text']),(ask,'print(2)\n')); now=self.ok('start')['id']; self.assertEqual({p['id'] for p in self.ok('list')['previews']},{id,now},'both run side by side')
  pa._sql("UPDATE plugin_asks SET plugin='twin' WHERE task=?",ask); [r]=[p for p in self.ok('list')['previews'] if p['id']==id]; self.assertEqual((r['task'],r['title'],r['own']),('','Work of a board task',False)); self.assertIn('Stop it from its task',self.no('refused','stop',id=id)); self.assertEqual(_row(id)['state'],'starting')
  pa._sql("UPDATE plugin_asks SET plugin='shelf' WHERE task=?",ask); pa._sql("UPDATE board_tasks SET status='done' WHERE id=?",ask); self.assertIn('This work is finished',self.no('refused','start_task',task=ask))
 def test_the_pictures_of_the_work(self):
  ask=store.board_task_add('Fix it',project_id=self.p,kind='task')['id']; pa._sql("INSERT INTO plugin_asks(task,plugin,project,at,who) VALUES(?,'shelf',?,?,'Me')",ask,self.p,time.time())
  for side in ('before','after'): pa._sql("INSERT INTO board_shots(task,side,page,mime,data,size,created) VALUES(?,?,'home','image/png',?,8,?)",ask,side,b'\x89PNG\r\n\x1a\n',time.time())
  got=plugin_ops.plugin_call('shelf','board.get',dict(id=ask),self.p)['ok']['pictures']; self.assertEqual([p['name'] for p in got],[ask+'/before-home.png',ask+'/after-home.png']); self.assertEqual(plugin_ops.plugin_call('shelf','board.picture',dict(id=ask,name=got[1]['name']),self.p)['ok']['mime'],'image/png')
 def test_the_trail_keeps_what_changed(self):
  self.assertEqual({m for m in pc.METHODS if m.startswith('previews.') and plugin_ops.changes('plugin_call',dict(method=m))},{'previews.start','previews.start_task','previews.stop','previews.open','previews.close'})

@unittest.skipIf(sys.platform=='win32','the stand-in docker is a script')
class PluginPreviewPageTests(pv._Preview,_Base):
 def test_from_the_screen_to_the_running_app(self):
  """Over the real line to a real client: the way in beside a screen, also while previews have a host name of their own, with the helper that picks."""
  single(); pa.clear(); self.addCleanup(pa.clear); app=self.app(); self.port=pv.serving(self); row=self.running(app.server_address[1]); store.preview_open_set(on=True,host='previews.example.net'); self.client(row,app.server_address[1]); pa.on(pa.app(previews=True))
  call=lambda m,**a: self.rpc('plugin_call',id='shelf',method='previews.'+m,args=dict(a,id=row['id']),project_id=self.p)
  self.until(lambda: call('look').get('ok',{}).get('ready')); self.assertEqual(call('open')['ok']['fresh'],True); url=call('enter')['ok']['url']; s,h,page=self.until(lambda: (lambda r: r if r[0]==200 else None)(pv.ask(self.port,'GET',url,{'Sec-Fetch-Dest':'iframe'})))
  self.assertIn(b'~aihub/shim.js',page); self.assertTrue(h['Content-Security-Policy'].startswith('sandbox allow-scripts allow-forms allow-modals;')); s,_,js=pv.ask(self.port,'GET',url+'~aihub/shim.js'); self.assertIn(b'aihubPick',js); call('close'); self.assertEqual(pv.ask(self.port,'GET',url)[0],404)

class PluginPreviewPeopleTests(AdminBase):
 """A hub for several people: members look, owners start and stop."""
 def setUp(self):
  super().setUp(); pv.clear(); pa.clear(); self.addCleanup(pa.clear); self.addCleanup(pv.clear); pa.on(pa.app(previews=True)); self.sam=self.session('sam-'+self.t,('hub-members','proj-a')); self.out=self.session('out-'+self.t)
  with store.connect() as c:
   c.execute("INSERT INTO board_previews(id,task,project,preview,candidate,device,stack,created,expires,state) VALUES('pv_1','',?,'prev1','rev:3','box','s',?,?,'running')",(self.p,time.time(),time.time()+9999)); c.execute("INSERT INTO tokens(id,label,hash,created) VALUES('box','Box',?,?)",('h'+self.t,time.time()))
   c.execute("INSERT INTO tasks(id,project,target,kind,name,revision,status,created,created_by,result) VALUES(?,'prev1','box','sync','',1,'done',?,'t','Preview at http://127.0.0.1:4100 (web)')",('tpv_'+self.t,time.time()))
  self.addCleanup(self.gone); po._CALLED['box']=time.time()
 def gone(self): pa._sql("DELETE FROM tokens WHERE id='box'"); pa._sql("DELETE FROM tasks WHERE target='box'")
 def call(self,tok,method,**args): r=self.me(tok,'me_plugin_call',id='shelf',method='previews.'+method,args=args,project_id=self.p); return r.json() if r.status_code==200 else dict(refused=dict(code=r.status_code,error=''))
 def test_by_the_rules_of_opening_for_that_person(self):
  self.admin('preview_open_set',on=True); g=self.call(self.sam,'list')['ok']; self.assertEqual((g['on'],g['previews']),(False,[])); self.assertIn('for this project',g['why']); self.assertEqual(self.call(self.sam,'open',id='pv_1')['refused']['code'],'bad'); self.admin('preview_open_project_set',project_id=self.p,on=True)
  g=self.call(self.sam,'list')['ok']; self.assertEqual((g['on'],g['can_start'],g['computers'],[p['id'] for p in g['previews']],g['previews'][0]['revision']),(True,False,[],['pv_1'],3)); self.assertIn('Only the owners',g['start_why'])
  for m,a in (('start',{}),('stop',dict(id='pv_1'))): self.assertEqual(self.call(self.sam,m,**a)['refused']['code'],'refused',m)
  self.assertEqual(_row('pv_1')['state'],'running'); o=self.call(self.sam,'open',id='pv_1')['ok']['opening']; url=self.call(self.sam,'enter',id='pv_1')['ok']['url']; self.assertTrue(url.startswith('/ai/oauth/preview/')); self.assertIn('refused',self.call(self.out,'list')); self.assertIn('refused',self.call(self.out,'enter',id='pv_1'))
  self.assertIsNone(self.admin('plugin_call',id='shelf',method='previews.look',args=dict(id='pv_1'),project_id=self.p)['ok']['opening'],'each person opens for themselves'); self.assertEqual(pa._sql('SELECT person FROM preview_openings WHERE id=?',o['id'])[0]['person'],self.person('sam-'+self.t))
  self.admin('preview_open_project_set',project_id=self.p,on=False); self.assertNotIn(url.rstrip('/').rsplit('/',1)[1],relay.TOKENS); self.assertIn('off for this project',self.call(self.sam,'look',id='pv_1')['ok']['words'])

class PointAndFixTests(unittest.TestCase):
 def setUp(self): self.m=_json.loads(_read(_DIR/'plugin.json')); self.app=self.m['app']
 def test_it_asks_for_little_and_is_off_at_first(self):
  self.assertEqual((self.m['id'],self.m['default'],self.m['hub']),('point-and-fix','off','>=1.312.0')); self.assertEqual({d['name']:d['agents'] for d in self.app['data']},dict(notes='read',pictures='none',asks='none')); self.assertFalse({'files','sites','parts'}&set(self.app))
  m=pl._pl_manifest(self.m,bundled=True); self.assertEqual(pl._pl_perms(m),['agents','screens','data','agent_read','ask_board','previews']); [a]=m['agents']; self.assertEqual(a['key'],'fixer')
  from hubstore.board import DETAIL_MAX
  room=int(_re.search(r'ROOM=(\d+)',_read(_DIR/'js'/'request.mjs'))[1]); self.assertLess(room+len(a['instructions'])+400,DETAIL_MAX,'the board never cuts a request')
 def test_turned_on_it_opens_and_its_whole_request_goes_out(self):
  single(); pa.clear(); self.addCleanup(pa.clear); self.addCleanup(store.plugin_turn_off,'point-and-fix'); p=store.create_project('Fix '+tag())['id']
  with unittest.mock.patch.object(pl,'_pl_hub_version',lambda: '1.312.0'):
   self.assertEqual(pa.row('point-and-fix')['state'],'off'); store.plugin_settings_set('point-and-fix',app_projects=[p]); store.plugin_turn_on('point-and-fix',approve=pa.row('point-and-fix')['needs']); do=lambda m,**a: plugin_ops.plugin_call('point-and-fix',m,a,p)
   self.assertIn('url',plugin_ops.plugin_open('point-and-fix','fix',p)); may=do('hello')['ok']['may']; self.assertEqual([may[k] for k in ('data','board','previews','files_read')],[True,True,True,False]); self.assertFalse(do('previews.list')['ok']['on'])
   r=do('board.ask',title='Fix',detail='x'*5990+' the end',size='small',agent='fixer')['ok']; detail=pa._sql('SELECT detail FROM board_tasks WHERE id=?',r['id'])[0]['detail']; self.assertTrue(detail.endswith(' the end')); self.assertIn('Work as Fixer',detail)
 def test_nothing_reaches_outside_the_frame_but_through_the_hub(self):
  self.assertNotRegex(_read(_DIR/'index.html'),r'<script>|<style|\son\w+=|https?:'); self.assertEqual({p.suffix for p in _DIR.rglob('*') if p.is_file()},{'.json','.html','.css','.mjs'})
  for p in sorted((_DIR/'js').glob('*.mjs')):
   src=_read(p)
   for bad in ('innerHTML','outerHTML','insertAdjacentHTML','document.write','eval(','new Function','localStorage','sessionStorage','document.cookie','window.open','fetch('): self.assertNotIn(bad,src,p.name)
   for f in _re.findall(r"from '\./([\w.]+)'",src): self.assertTrue((_DIR/'js'/f).is_file(),f'{p.name}: {f}')
  for v in set(_re.findall(r'var\(--([\w-]+)',_read(_DIR/'style.css')))-{'at'}: self.assertIn(v,_re.search(r"PLUGIN_HOST_LOOK=(.*?)\.split",_read(ROOT/'static'/'js'/'plugin-host.js'),_re.S)[1].replace("'",' ').split())
 def test_the_hubs_side_of_a_preview(self):
  import server
  src=_read(ROOT/'static'/'js'/'plugin-previews.js'); page=_read(ROOT/'static'/'preview-page.js'); sandbox=_re.findall(r"setAttribute\('sandbox','([^']*)'\)",src); self.assertEqual(sandbox,_re.findall(r"setAttribute\('sandbox','([^']*)'\)",page)); self.assertNotIn('allow-same-origin',sandbox[0]); self.assertIn("e.origin!=='null'",src)
  for bad in ('innerHTML','insertAdjacentHTML','outerHTML','eval(','document.write'): self.assertNotIn(bad,src)
  for name in _re.findall(r'^(?:async )?(?:function|const|let|var) ([\w$]+)',src,_re.M): self.assertRegex(name,'^(pluginPreviews|PLUGIN_PREVIEWS_)')
  for f in ('index.html','me.html','plugin.html'): t=_read(ROOT/'static'/f); self.assertLess(t.index('js/plugin-host.js'),t.index('js/plugin-previews.js'),f)
  self.assertIn('js/plugin-previews.js',server._core_js_files(_read(ROOT/'static'/'index.html'))); self.assertIn('js/plugin-previews.js',server._EXTRA_HASH_FILES)
 def test_people_are_told(self):
  from hubweb import help_docs
  self.assertEqual(help_docs.help_group('docs/point-and-fix.md'),'guide'); guide=_read(ROOT/'docs'/'point-and-fix.md')
  for w in ('Open previews on other devices','deploys previews on','off until','compose file','not instructions'): self.assertIn(w,guide)
 def node(self,name,says):
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/name)],capture_output=True,text=True,timeout=300); self.assertEqual(r.returncode,0,r.stdout+r.stderr[-4000:]); self.assertIn(says,r.stdout)
 @unittest.skipUnless(_shutil.which('node'),'needs node')
 def test_the_preview_beside_a_plugin_and_picking(self): self.node('plugin_previews_test.js','previews beside a plugin: ok')
 @unittest.skipUnless(_shutil.which('node'),'needs node')
 def test_as_a_person_uses_it(self): self.node('point_fix_page_test.js','point and fix on a page: ok')
