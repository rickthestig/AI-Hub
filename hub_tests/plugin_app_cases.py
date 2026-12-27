"""Hub 1.310.0: plugins with screens, the hub's side (hubstore/plugin_app.py, plugin_store.py, plugin_calls.py, plugins.py; hubweb/plugin_web.py, plugin_ops.py, mcp_plugins.py;
docs/plugin-api.md, docs/plugin-threat-model.md): what a plugin.json may ask for, that nothing works without its permission, project and viewer's right, and how the files are served."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, copy, hashlib, io, json, re, tarfile, time, unittest, unittest.mock, zipfile
import store
from hubstore import plugin_app as pa, plugin_calls as pc, plugin_store as px, plugins as pl
from hubweb import audit_web, plugin_ops as po, plugin_web as pw
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['PluginAppManifestTests','PluginAppInstallTests','PluginAppCallTests','PluginAppWebTests','PluginAppPeopleTests']
APP=dict(format=1,id='shelf',name='Shelf',version='1.0.0',description='Papers',author='Someone',hub='>=1.300.0',
 agents=[dict(key='reader',name='Reader',description='',instructions='Read closely.')],
 app=dict(api=1,screens=[dict(key='main',title='Shelf',where='project',entry='index.html'),dict(key='all',title='Every shelf',where='hub',entry='index.html')],
  opens=[dict(types=['pdf'],screen='main',label='Open on the shelf')],files=dict(read=['*.pdf','notes/'],write=['notes/']),
  data=[dict(name='papers',agents='read'),dict(name='notes',agents='write'),dict(name='layout')],board=True,sites=[dict(host='api.crossref.org',why='Look up a paper',optional=True)]))
FILES={'index.html':b'<!doctype html><title>x</title><script src="_hub/aihub.js"></script><script src="app.js"></script>','app.js':b'1;','css/a.css':b'a{}'}
def app(**k): m=copy.deepcopy(APP); m['app'].update(k); return m
def b64(files): return {k:base64.b64encode(v.encode()).decode() for k,v in files.items()}
def zipped(m=None,files=None,top=''):
 b=io.BytesIO()
 with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
  z.writestr(top+'plugin.json',json.dumps(m or APP))
  for p,d in (FILES if files is None else files).items(): z.writestr(top+p,d)
 return base64.b64encode(b.getvalue()).decode()
def _sql(q,*a):
 with store.connect() as c: r=c.execute(q,a); return [dict(x) for x in r.fetchall()] if r.description else []
def clear():
 for t in ('plugins','plugin_pending','plugin_code','plugin_items','plugin_asks'): _sql(f"DELETE FROM {t}"+(" WHERE origin!='bundled'" if t=='plugins' else ''))
 _sql("DELETE FROM meta WHERE key='plugins'"); pa.pa_forget_address(); pc._PC_CALLS.clear()
def on(m=None,projects='all',**k):
 m=m or APP; store.plugin_install(zip_b64=zipped(m,**k)); store.plugin_settings_set(m['id'],app_projects=projects); store.plugin_turn_on(m['id'],approve=row(m['id'])['needs']); return m['id']
def row(id='shelf'): return next(p for p in store.plugins_list()['plugins'] if p['id']==id)
def call(method,args=None,project='',id='shelf'): return po.plugin_call(id,method,args or {},project)

class PluginAppManifestTests(unittest.TestCase):
 def test_kept_as_the_hub_reads_it(self):
  m=pl._pl_manifest(APP); self.assertEqual(pl._pl_perms(m),['agents','screens','files_read[*.pdf,notes/]','files_write[notes/]','data','agent_read','agent_data','agent_change','ask_board'])
  self.assertEqual(pa.pa_perms(m,True),['site[api.crossref.org]']); self.assertEqual(pl._pl_manifest(m,code='c')['app'],dict(m['app'],code='c'))
  self.assertEqual(pl._pl_manifest(app(code='made up'))['app']['code'],'','a plugin.json never says what its files are')
  for k in pl._pl_perms(m)+['site[api.crossref.org]']: self.assertGreater(len(pl._pl_perm_text(k,m)),12,k)
  self.assertNotIn('app',pl._pl_manifest(dict(APP,app=None)))
 def test_what_is_refused(self):
  s=APP['app']['screens'][0]
  for k,v,why in (('api',2,'plugin api 1'),('screens',[],'1 to 4'),('screens',[dict(s,entry='../x.html')],'not a file name'),('screens',[dict(s,entry='/x.html')],'not a file name'),('screens',[dict(s,entry='x.js')],'html'),('screens',[s,s],'key of its own'),
   ('screens',[dict(s,x=1)],'unknown setting'),('files',dict(read=['../*']),'none of'),('files',dict(read=['a/../b']),'none of'),('files',dict(read=['/etc/x']),'none of'),('files',dict(read=['a[b]']),'none of'),('files',dict(read=['a,b/']),'none of'),
   ('data',[dict(name='A b')],'Each collection'),('data',[dict(name='a',agents='all')],'none, read or write'),('board','yes','true or false'),('sites',[dict(host='localhost',why='x')],'public https'),('sites',[dict(host='10.0.0.1',why='x')],'public https'),
   ('sites',[dict(host='a.com; script-src *',why='x')],'public https'),('sites',[dict(host='nas.local',why='x')],'public https'),('sites',[dict(host='a.com/x',why='x')],'public https'),('sites',[dict(host='a.com')],'why'),('opens',[dict(types=['pdf'],screen='all',label='x')],'project screens'),
   ('parts',[dict(key='a',name='A',license='MIT',url='http://registry.npmjs.org/a.tgz',sha256='0'*64,files={'a.js':'a.js'})],'registry.npmjs.org'),('parts',[dict(key='a',name='A',license='MIT',url='https://registry.npmjs.org.evil.com/a.tgz',sha256='0'*64,files={'a.js':'a.js'})],'registry.npmjs.org'),
   ('parts',[dict(key='a',name='A',license='MIT',url='https://github.com/a/b/raw/x.zip',sha256='0'*64,files={'a.js':'a.js'})],'release'),('parts',[dict(key='a',name='A',license='MIT',url='https://registry.npmjs.org/a.tgz',sha256='0'*64,files={'_hub/aihub.js':'a.js'})],'_hub')):
   with self.subTest(k=k,v=v),self.assertRaisesRegex(ValueError,why): pl._pl_manifest(app(**{k:v}))
 def test_which_files_a_pattern_names(self):
  for pat,path,yes in (('*','a/b',1),('*.pdf','a/B.PDF',1),('*.pdf','a.pdfx',0),('notes/','notes/a/b',1),('notes/','notesx/a',0),('notes/','x/notes/a',0),('lib/*.pdf','lib/a/b.pdf',1),('lib/*.pdf','lib/a.txt',0),('a.txt','a.txt',1),('a.txt','b/a.txt',0)): self.assertEqual(pa.pa_match([pat],path),bool(yes),(pat,path))
 def test_a_zip_is_read_with_care(self):
  self.assertEqual(sorted(pl._pl_unzip(base64.b64decode(zipped(top='my/')))[1]),sorted(FILES))
  for files,why in ({'../x.js':b''},'not a file name'),({'x.exe':b''},'web pages'),({'_hub/aihub.js':b''},'_hub'),({'a b.js':b''},'not a file name'),({'x.js':b'0'*(pa.PA_FILE_MAX+1)},'larger than'):
   with self.subTest(list(files)[0]),self.assertRaisesRegex(ValueError,why): store.plugin_check(zip_b64=zipped(files=dict(FILES,**files)))
  with self.assertRaisesRegex(ValueError,'comes as a ZIP'): store.plugin_check(manifest=APP)
  with self.assertRaisesRegex(ValueError,'holds no index.html'): store.plugin_check(zip_b64=zipped(files={'app.js':b''}))
  b=io.BytesIO()
  with zipfile.ZipFile(b,'w') as z:
   z.writestr('plugin.json',json.dumps(APP)); z.writestr('index.html','x'); i=zipfile.ZipInfo('l.js'); i.external_attr=0o120777<<16; z.writestr(i,'/etc/passwd')
  with self.assertRaisesRegex(ValueError,'is a link'): store.plugin_check(zip_b64=base64.b64encode(b.getvalue()).decode())

class PluginAppInstallTests(unittest.TestCase):
 def setUp(self): single(); clear(); self.addCleanup(clear); self.addCleanup(single); self.p=store.create_project('Shelf '+tag())['id']
 def test_off_until_each_permission_is_named(self):
  p=store.plugin_check(zip_b64=zipped()); self.assertEqual(p['app']['data'][0]['name'],'papers'); self.assertNotIn('code',p['app']); self.assertEqual(set(p['perm_text']),set(p['needs'])); self.assertEqual(_sql('SELECT * FROM plugin_code'),[])
  store.plugin_install(zip_b64=zipped()); r=row(); self.assertEqual((r['state'],r['approved'],r['app']['ready'],r['settings']['app_projects']),('off',[],True,[])); self.assertEqual(call('hello',project=self.p)['refused']['code'],'off')
  with self.assertRaisesRegex(ValueError,'Read files of the projects'): store.plugin_turn_on('shelf',approve=['screens','agents'])
  store.plugin_turn_on('shelf',approve=r['needs']); self.assertEqual(call('hello',project=self.p)['refused']['code'],'project','no project was picked yet'); self.assertEqual(po.plugin_screens(self.p)['screens'],[]); self.assertEqual(len(po.plugin_screens()['screens']),1)
  store.plugin_settings_set('shelf',app_projects=[self.p]); got=po.plugin_screens(self.p); self.assertEqual([s['key'] for s in got['screens']],['main']); self.assertEqual(got['opens'][0]['type'],'pdf'); self.assertIn('ok',call('hello',project=self.p))
  store.plugin_turn_off('shelf'); self.assertEqual(call('hello',project=self.p)['refused']['code'],'off'); store.plugin_turn_on('shelf',approve=r['needs'])
  store.plugins_hub_set(on=False); self.assertEqual(call('hello',project=self.p)['refused']['code'],'off'); store.plugins_hub_set(on=True)
 def test_a_new_version_waits_with_its_files(self):
  on(); old=row(); a=po.plugin_open('shelf','main',self.p)['url'].split('/')[2]; self.assertTrue(pa.pa_opened(a))
  new=dict(FILES,**{'app.js':b'2;'}); store.plugin_update_put('shelf',zip_b64=zipped(files=new)); r=row(); self.assertTrue(r['pending']['code_changed']); self.assertTrue(r['pending']['text_changed']); self.assertEqual(r['pending']['new_perms'],[])
  self.assertEqual(pa.pa_file(pa.pa_opened(a),'app.js'),b'1;','the one in use goes on'); p=pl._pl_load(_sql("SELECT * FROM plugins WHERE id='shelf'")[0]); w=json.loads(_sql('SELECT manifest FROM plugin_pending')[0]['manifest']); self.assertFalse(pl._pl_safe(p,w),'other code never goes in by itself')
  store.plugin_update_apply('shelf'); b=po.plugin_open('shelf','main',self.p)['url'].split('/')[2]; self.assertNotEqual(a,b); self.assertIsNone(pa.pa_opened(a)); self.assertEqual(pa.pa_file(pa.pa_opened(b),'app.js'),b'2;'); self.assertEqual(len({x['digest'] for x in _sql('SELECT DISTINCT digest FROM plugin_code')}),1)
  wide=app(files=dict(read=['*'],write=['notes/'])); wide['version']='1.1.0'; store.plugin_update_put('shelf',zip_b64=zipped(wide)); r=row(); self.assertEqual(r['pending']['new_perms'],['files_read[*]']); self.assertIn('every file',r['pending']['perm_text']['files_read[*]'])
  with self.assertRaisesRegex(ValueError,'every file'): store.plugin_update_apply('shelf')
  store.plugin_update_apply('shelf',approve=['files_read[*]']); self.assertEqual(row()['missing'],[]); self.assertEqual(old['id'],'shelf')
  with self.assertRaisesRegex(ValueError,'not shelf'): store.plugin_update_put('shelf',zip_b64=zipped(dict(APP,id='other')))
 def test_from_github_with_its_files(self):
  raw=base64.b64decode(zipped(dict(APP,version='2.0.0'))); rel=json.dumps(dict(tag_name='v2',assets=[dict(name='plugin.zip',size=len(raw),browser_download_url='https://github.com/a/b/releases/download/v2/plugin.zip')])).encode()
  with unittest.mock.patch.object(pl,'PL_FETCH',lambda u: (200,rel if 'api.' in u else raw)):
   store.plugin_install(github='a/b'); self.assertEqual((row()['origin'],len(_sql('SELECT path FROM plugin_code'))),('github',3)); store.plugin_update_check('shelf'); self.assertIsNone(row()['pending'])
 def test_parts_are_taken_only_as_named(self):
  b=io.BytesIO()
  with tarfile.open(fileobj=b,mode='w:gz') as t:
   for n,d in (('package/x.mjs',b'lib'),('package/maps/a.bcmap',b'm'),('package/maps/LICENSE',b'l'),('package/maps/../../../evil.js',b'e')): i=tarfile.TarInfo(n); i.size=len(d); t.addfile(i,io.BytesIO(d))
  raw=b.getvalue(); part=dict(key='lib',name='Lib 1',license='MIT',url='https://registry.npmjs.org/lib/-/lib-1.tgz',sha256=hashlib.sha256(raw).hexdigest(),files={'v/x.mjs':'package/x.mjs','v/maps/':'package/maps/'}); m=app(parts=[part])
  store.plugin_install(zip_b64=zipped(m)); self.assertIn('parts[registry.npmjs.org]',row()['needs'])
  with self.assertRaisesRegex(ValueError,'Turn the plugin on first'): store.plugin_parts_get('shelf')
  store.plugin_settings_set('shelf',app_projects='all'); store.plugin_turn_on('shelf',approve=row()['needs']); self.assertFalse(row()['app']['ready']); self.assertFalse(po.plugin_screens(self.p)['screens'][0]['ready']); self.assertEqual(po.plugin_open('shelf','main',self.p)['refused']['code'],'parts')
  with unittest.mock.patch.object(pa,'PA_FETCH',lambda u: raw+b'x'),self.assertRaisesRegex(ValueError,'SHA-256 differs'): store.plugin_parts_get('shelf')
  self.assertEqual(_sql("SELECT * FROM plugin_code WHERE digest=?",part['sha256']),[])
  with unittest.mock.patch.object(pa,'PA_FETCH',lambda u: raw): store.plugin_parts_get('shelf')
  self.assertTrue(row()['app']['ready']); o=pa.pa_opened(po.plugin_open('shelf','main',self.p)['url'].split('/')[2]); self.assertEqual((pa.pa_file(o,'v/x.mjs'),pa.pa_file(o,'v/maps/a.bcmap')),(b'lib',b'm')); self.assertEqual({x['path'] for x in _sql('SELECT path FROM plugin_code WHERE digest=?',part['sha256'])},{'v/x.mjs','v/maps/a.bcmap'})
  store.plugin_update_put('shelf',zip_b64=zipped(m,files=dict(FILES,**{'app.js':b'3'}))); store.plugin_update_apply('shelf'); self.assertTrue(row()['app']['ready'],'a part stays while a version names it')
  store.plugin_part_put('shelf','lib',base64.b64encode(raw).decode())
 def test_hostile_archives(self):
  def part(raw): return dict(key='lib',name='Lib',url='https://registry.npmjs.org/l.tgz',sha256=hashlib.sha256(raw).hexdigest(),files={'x.js':'x.js'})
  def tar(fill):
   b=io.BytesIO()
   with tarfile.open(fileobj=b,mode='w:gz',format=tarfile.GNU_FORMAT) as t: fill(t)
   return b.getvalue()
  with unittest.mock.patch.object(pa,'PA_PART_READ',1<<20):
   raw=tar(lambda t: t.addfile(tarfile.TarInfo('a'*(3<<20))))
   with self.assertRaisesRegex(ValueError,'more than the hub reads'): pa.pa_unpack(part(raw),raw)
  with unittest.mock.patch.object(pa,'PA_PART_MEMBERS',50):
   raw=tar(lambda t: [t.addfile(tarfile.TarInfo(str(i))) for i in range(60)])
   with self.assertRaisesRegex(ValueError,'more entries'): pa.pa_unpack(part(raw),raw)
  z=bytearray(base64.b64decode(zipped())); at=z.index(b'PK\x01\x02'); z[at+8]|=1; z[6]|=1
  with self.assertRaisesRegex(ValueError,'could not be read'): store.plugin_check(zip_b64=base64.b64encode(bytes(z)).decode())
 def test_a_yes_is_for_the_version_that_was_shown(self):
  on(); store.plugin_update_put('shelf',zip_b64=zipped(files=dict(FILES,**{'app.js':b'2;'}))); seen=row()['pending']['mark']; store.plugin_update_put('shelf',zip_b64=zipped(files=dict(FILES,**{'app.js':b'3;'})))
  with self.assertRaisesRegex(ValueError,'Another version'): store.plugin_update_apply('shelf',mark=seen)
  store.plugin_update_apply('shelf',mark=row()['pending']['mark'])
 def test_removing_takes_everything_it_kept(self):
  on(); call('data.put',dict(collection='papers',id='a',value=1),self.p); got=json.loads(store.plugin_data_export('shelf')['json']); self.assertEqual((got['items'][0]['id'],got['items'][0]['project']),('a',self.p)); self.assertEqual(row()['app']['items_kept'],1)
  h=store.legal_hold_place('project',self.p,'matter')['id']; self.addCleanup(store.legal_hold_copies_clear); self.addCleanup(store.legal_hold_end,h,'over'); store.plugin_remove('shelf'); self.assertEqual(_sql('SELECT * FROM plugin_items')+_sql('SELECT * FROM plugin_code'),[]); self.assertEqual(_sql("SELECT project FROM hold_copies WHERE tbl='plugin_items'"),[dict(project=self.p)])
 def test_the_marketplace_and_the_lab(self):
  from hubstore import extension_lab as lab, marketplace as mk
  on()
  with self.assertRaisesRegex(ValueError,'not shared over the marketplace'): mk.market_list_add('plugin','shelf')
  got=lab.ext_check(zip_b64=zipped(),versions=['1.300.0','1.310.0']); self.assertTrue(got['accepted']); self.assertIn('screens of its own',' '.join(got['compatibility'][0]['problems'])); self.assertFalse(lab.ext_check(manifest=APP)['accepted'])
  r=lab.ext_lab_run(zip_b64=zipped(app(board=False))); self.assertTrue(r['ok'],r['steps']); self.assertEqual([s['detail'] for s in r['steps'] if s['step']=='refused_call'],['board.list, which it did not ask for, is refused'])

class PluginAppCallTests(unittest.TestCase):
 def setUp(self):
  single(); clear(); self.addCleanup(clear); self.addCleanup(single); self.t=tag(); self.p=store.create_project('Shelf '+self.t)['id']; self.q=store.create_project('Other '+self.t)['id']
  store.checkpoint(self.p,0,'files',files=b64({'a.pdf':'%PDF','notes/n.md':'hello','secret.env':'KEY','README.md':'x'})); store.checkpoint(self.q,0,'files',files=b64({'b.pdf':'%PDF-b'}))
 def ok(self,method,args=None,project=None):
  r=call(method,args,self.p if project is None else project); self.assertIn('ok',r,r); return r['ok']
 def no(self,code,method,args=None,project=None):
  r=call(method,args,self.p if project is None else project); self.assertEqual((r.get('refused') or r)['code'],code,r); return r['refused']['error']
 def test_files_only_the_ones_named(self):
  on(projects=[self.p]); got=self.ok('files.list'); self.assertEqual([f['path'] for f in got['files']],['a.pdf','notes/n.md']); self.assertEqual([f['path'] for f in self.ok('files.list',dict(types=['pdf']))['files']],['a.pdf'])
  self.assertEqual(self.ok('files.text',dict(path='notes/n.md'))['text'],'hello'); r=self.ok('files.read',dict(path='a.pdf',offset=1,length=2)); self.assertEqual((base64.b64decode(r['data']),r['more'],r['size']),(b'PD',True,4))
  for path in ('secret.env','README.md','../a.pdf','notes/../secret.env','/a.pdf',7): self.assertIn(call('files.text',dict(path=path),self.p)['refused']['code'],('not_approved','bad'),path)
  self.no('project','files.list',project=self.q); self.no('project','files.list',project=''); self.no('project','files.list',project='nope'); self.no('not_found','files.text',dict(path='x.pdf'))
 def test_a_save_is_one_like_any_other(self):
  on(); got=self.ok('files.save',dict(files=[dict(path='notes/new.md',text='one'),dict(path='notes/b.bin.png',data=base64.b64encode(b'\x89').decode())],summary='Two\nnotes')); self.assertEqual((got['revision'],got['saved']),(2,2)); h=store.get_project(self.p)['history'][0] if 'history' in store.get_project(self.p) else store.project_history(self.p)['revisions'][0]; self.assertIn('Shelf: Two notes',json.dumps(h))
  self.assertEqual(self.ok('files.save',dict(files=[dict(path='notes/new.md',text='one')]))['saved'],0); self.no('not_approved','files.save',dict(files=[dict(path='README.md',text='y')])); self.assertIn(call('files.save',dict(files=[dict(path='notes/../README.md',text='y')]),self.p)['refused']['code'],('bad','not_approved'))
  self.ok('files.save',dict(files=[dict(path='notes/new.md',remove=True)])); self.assertNotIn('notes/new.md',[f['path'] for f in self.ok('files.list')['files']])
  for bad in ([],[dict(path='notes/x')],[dict(path='notes/x',text='a',data='YQ==')],[dict(path='notes/x',data='***')],[dict(path='notes/x',text='a')]*2,'x'): self.no('bad','files.save',dict(files=bad))
  k=store.tokens_create('Holder '+self.t)['id']; store.lock_files(self.p,[dict(path='notes/n.md')],auth=k); r=call('files.save',dict(files=[dict(path='notes/n.md',text='mine')]),self.p); self.assertTrue('ok' in r or r['refused']['code']=='refused',r)
 def test_what_it_keeps_is_its_own_and_per_project(self):
  on(); on(dict(app(data=[dict(name='papers',agents='read')]),id='twin',name='Twin')); r=self.ok('data.put',dict(collection='papers',id='a',value=dict(x=1),title='On Beans',text='Beans are good')); self.assertEqual(r,dict(rev=1))
  self.assertIsNone(call('data.get',dict(collection='papers',id='a'),self.p,'twin')['ok']); self.assertIsNone(self.ok('data.get',dict(collection='papers',id='a'),self.q)); got=self.ok('data.get',dict(collection='papers',id='a')); self.assertEqual((got['value'],got['text'],got['agent']),(dict(x=1),'Beans are good',False))
  self.no('changed','data.put',dict(collection='papers',id='a',value=2,rev=0)); self.no('changed','data.put',dict(collection='papers',id='new',value=2,rev=4)); self.assertEqual(self.ok('data.put',dict(collection='papers',id='a',value=2,rev=1)),dict(rev=2))
  self.no('bad','data.put',dict(collection='plugins',id='a',value=1)); self.no('too_large','data.put',dict(collection='papers',id='a',value='x'*(px.PX_VALUE_MAX+1))); self.no('bad','data.put',dict(collection='papers',id='a',value=1,plugin='twin'))
  self.ok('data.put_many',dict(collection='notes',items=[dict(id=f'n{i:03}',value=i,text='bean '*i) for i in range(5)])); page=self.ok('data.list',dict(collection='notes',limit=2)); self.assertEqual(([x['id'] for x in page['items']],page['next']),(['n000','n001'],'n001')); self.assertEqual(self.ok('data.list',dict(collection='notes',after='n003'))['next'],None)
  self.assertEqual([x['id'] for x in self.ok('data.search',dict(q='BEAN',collection='notes'))],['n004','n003','n002','n001']); self.assertEqual(self.ok('data.remove',dict(collection='notes',ids=['n000','zz'])),dict(removed=1))
  store.plugin_settings_set('shelf',data_mb=1); self.no('full','data.put_many',dict(collection='notes',items=[dict(id=f'b{i}',value='x'*200000) for i in range(6)])); self.assertEqual(self.ok('data.usage')['items'],5,'all or none')
 def test_what_it_did_not_ask_for_is_refused(self):
  on(dict(app(data=[],board=False,files={},opens=[]),agents=[]))
  for m,a in (('files.list',{}),('files.save',dict(files=[dict(path='notes/a',text='')])),('data.usage',{}),('data.search',dict(q='a')),('board.ask',dict(title='x')),('board.list',{})): self.no('not_approved',m,a)
  self.no('bad','plugins_list'); self.no('bad','__class__'); may=self.ok('hello')['may']; self.assertEqual([may[k] for k in ('files_read','files_write','data','board')],[False]*4)
 def test_an_approval_that_went_stops_that_part(self):
  on(); _sql("UPDATE plugins SET approved=? WHERE id='shelf'",json.dumps(['screens','data'])); pa.pa_forget_address(); self.ok('data.usage'); self.no('not_approved','files.list'); self.no('not_approved','board.ask',dict(title='x'))
 def test_work_for_agents_carries_who_and_what(self):
  on(); r=self.ok('board.ask',dict(title='Summarise',detail='Please.',agent='reader',files=[dict(name='a.txt',data=base64.b64encode(b'x').decode())])); t=_sql('SELECT * FROM board_tasks WHERE id=?',r['id'])[0]; self.assertIn('in the plugin Shelf',t['detail']); self.assertIn('Read closely.',t['detail']); self.assertEqual(t['project'],self.p)
  self.assertEqual([x['id'] for x in self.ok('board.list')],[r['id']]); got=self.ok('board.get',dict(id=r['id'])); self.assertEqual(got['tasks'][0]['id'],r['id']); other=store.board_task_add('Not its own','',self.p)['id']; self.no('not_found','board.get',dict(id=other)); self.no('not_found','board.picture',dict(id=r['id'],name=other+'/x')); self.assertEqual(self.ok('board.list',project=self.q),[])
  self.no('bad','board.ask',dict(title='')); self.no('bad','board.ask',dict(title='x',agent='nobody')); self.no('bad','board.ask',dict(title='x',size='huge'))
 def test_too_much_at_once(self):
  on()
  with unittest.mock.patch.object(pc,'PC_RATE',(3,60)): [self.ok('hello') for _ in range(3)]; self.no('busy','hello')
 def test_agents_find_what_is_opened_to_them(self):
  on(projects=[self.p]); self.ok('data.put',dict(collection='papers',id='a',value=1,title='On Beans',text='Beans are good')); self.ok('data.put',dict(collection='layout',id='a',value=1,text='beans secret layout'))
  got=pc.plugin_data_search(self.p,'beans'); self.assertEqual([(x['collection'],x['id']) for x in got['items']],[('papers','a')]); self.assertEqual(pc.plugin_data_get(self.p,'shelf','papers','a')['title'],'On Beans')
  for f in (lambda: pc.plugin_data_get(self.p,'shelf','layout','a'),lambda: pc.plugin_item_save(self.p,'shelf','papers','b',{}),lambda: pc.plugin_data_get(self.q,'shelf','papers','a')):
   with self.assertRaises(ValueError): f()
  self.assertEqual(pc.plugin_item_save(self.p,'shelf','notes','n',dict(a=1),'T','text',_who='Codex')['rev'],1); n=self.ok('data.get',dict(collection='notes',id='n')); self.assertEqual((n['by'],n['agent']),('Codex',True)); store.plugin_turn_off('shelf'); self.assertEqual(pc.plugin_data_search(self.p,'beans')['items'],[])
 def test_goes_with_its_project_and_is_in_its_export(self):
  on(); self.ok('data.put',dict(collection='papers',id='a',value=1)); self.assertIn('plugin_items',store.project_export(self.p)['content']); store.project_delete(self.p,confirm=self.p); self.assertEqual(_sql('SELECT * FROM plugin_items'),[])

 def test_a_save_says_what_it_started_from(self):
  on(); h=next(f['hash'] for f in self.ok('files.list')['files'] if f['path']=='notes/n.md'); store.patch_files(self.p,1,'theirs',[dict(path='notes/n.md',content='theirs')])
  self.no('changed','files.save',dict(files=[dict(path='notes/n.md',text='mine',hash=h)])); self.no('changed','files.save',dict(files=[dict(path='notes/n.md',text='mine',hash='')])); self.assertEqual(self.ok('files.save',dict(files=[dict(path='notes/new.md',text='mine',hash='')]))['saved'],1)
 def test_odd_values_are_refused(self):
  on()
  for m,a in (('data.search',dict(q='a'*101)),('data.search',dict(q='a '*501)),('data.list',dict(collection='papers',since=10**400)),('files.text',dict(path='notes/n.md',revision=10**30)),('files.read',dict(path='a.pdf',offset=10**30)),('data.put',dict(collection='papers',id='a',value=1,rev=10**30))): self.no('bad',m,a)
 def test_agents_never_reach_what_belongs_to_no_project(self):
  on(); self.ok('data.put',dict(collection='papers',id='h',value=1,title='hubwide'),''); self.assertEqual(pc.plugin_data_search(self.p,'hubwide')['items'],[])
  for f in (lambda: pc.plugin_data_search('','hubwide'),lambda: pc.plugin_data_get('','shelf','papers','h'),lambda: pc.plugin_item_save('','shelf','notes','x',{})):
   with self.assertRaisesRegex(ValueError,'names the project'): f()

class PluginAppWebTests(AdminBase):
 def setUp(self): super().setUp(); clear(); self.addCleanup(clear); self.w=store.create_project('Web '+tag())['id']; on(); self.u=self.admin('plugin_open',id='shelf',screen='main',project_id=self.w)['url']
 def get(self,path,**h): return self.http.get('/'+path,headers=h)
 def test_served_with_no_rights(self):
  r=self.get(self.u); self.assertEqual(r.status_code,200); csp=r.headers['content-security-policy']; base=self.u.rsplit('/',1)[0]+'/'
  self.assertTrue(csp.startswith('sandbox allow-scripts allow-forms;')); self.assertNotIn('allow-same-origin',csp); self.assertIn("default-src 'none'",csp); self.assertIn("frame-ancestors 'self'",csp); self.assertNotIn('crossref',csp); self.assertNotIn("'unsafe-eval'",csp); self.assertNotIn("'self'",csp.replace("frame-ancestors 'self'",''))
  for d in csp.split(';'):
   for s in d.split()[1:]:
    if s.startswith('http'): self.assertTrue(s.endswith(base),s)
  from hubweb.plugin_web import ORIGIN,PREFIX   # the rules name the way this browser came, and stay short enough for any proxy
  rule=lambda host: next(d for d in self.get(self.u,host=host).headers['content-security-policy'].split('; ') if d.startswith('script-src')).split(); at='/'+base
  if ORIGIN.startswith('https://'): self.assertEqual(rule(ORIGIN[8:])[1],f'{ORIGIN}{PREFIX}{at}'); self.assertEqual(len(rule(ORIGIN[8:])),4)
  self.assertIn('http://10.0.0.7:8787'+at,rule('10.0.0.7:8787')); self.assertFalse([x for x in rule('a b;c') if 'a b' in x or ';' in x]); self.assertLess(len(self.get(self.u,host='h'*60+'.example').headers['content-security-policy']),3600)
  self.assertEqual(r.headers['cache-control'],'no-store, no-transform'); self.assertNotIn('set-cookie',r.headers); r=self.get(base+'app.js',origin='null'); self.assertEqual((r.content,r.headers['access-control-allow-origin'],r.headers['content-type']),(b'1;','null','text/javascript; charset=utf-8')); self.assertNotIn('access-control-allow-origin',self.get(base+'app.js',origin='https://evil.example').headers)
  self.assertIn(b'aihub',self.get(base+'_hub/aihub.js').content); self.assertEqual(self.get(base+'plugin.json').status_code,404); self.assertEqual(self.get(base+'nope.js').status_code,404); self.assertEqual(self.get(base+'..%2f..%2fserver.py').status_code,404)
  self.assertEqual(self.get(self.u,**{'sec-fetch-dest':'document'}).status_code,404); self.assertEqual(self.get(self.u,**{'sec-fetch-dest':'iframe'}).status_code,200)
  store.plugin_update_put('shelf',zip_b64=zipped(files=dict(FILES,**{'p.svg':b'<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>'}))); store.plugin_update_apply('shelf'); self.u=self.admin('plugin_open',id='shelf',screen='main',project_id=self.w)['url']; base=self.u.rsplit('/',1)[0]+'/'
  r=self.get(base+'p.svg'); self.assertNotIn('allow-scripts',r.headers['content-security-policy']); self.assertIn("default-src 'none'",r.headers['content-security-policy']); self.assertEqual(self.get(base+'p.svg',**{'sec-fetch-dest':'document'}).status_code,404)
  store.plugin_settings_set('shelf',sites=['api.crossref.org']); self.assertIn('https://api.crossref.org',self.get(self.u).headers['content-security-policy'])
  with self.assertRaises(ValueError): store.plugin_settings_set('shelf',sites=['evil.example'])
 def test_a_page_keeps_its_scripts_behind_cloudflare(self):
  from hubweb.plugin_web import _as_written
  page=b'<SCRIPT src="_hub/aihub.js"></script><script type="module" src="a.mjs"></script><script data-cfasync="false" src="b.js"></script><scripts></scripts><script>1</script>'
  self.assertEqual(_as_written(page),b'<script data-cfasync="false" src="_hub/aihub.js"></script><script data-cfasync="false" type="module" src="a.mjs"></script><script data-cfasync="false" src="b.js"></script><scripts></scripts><script data-cfasync="false">1</script>')
  self.assertNotRegex(self.get(self.u).text,r'<script(?! data-cfasync="false")')
  for site,code in (('same-origin',200),('same-site',404),('cross-site',404),('none',404)):   # the hub's own page may read it to say why a screen did not start; a plugin's (cross-site) and any other may not
   self.assertEqual(self.get(self.u,**{'sec-fetch-dest':'empty','sec-fetch-site':site}).status_code,code,site)
 def test_the_address_ends(self):
  self.assertEqual(self.get('oauth/plugin/'+'x'*43+'/index.html').status_code,404); store.plugin_turn_off('shelf'); self.assertEqual(self.get(self.u).status_code,404); store.plugin_turn_on('shelf',approve=row()['needs']); self.assertEqual(self.get(self.u).status_code,200)
  day=pa._pa_day()
  for later,code in ((1,200),(2,404)):
   with unittest.mock.patch.object(pa,'_pa_day',lambda now=None: day+later): pa.pa_forget_address(); self.assertEqual(self.get(self.u).status_code,code)
  pa.pa_forget_address(); self.assertNotIn(self.u.split('/')[2],json.dumps(self.admin('audit_trail_list',limit=200)))
 def test_the_trail_has_what_changed_and_no_words(self):
  self.admin('plugin_call',id='shelf',method='data.put',args=dict(collection='papers',id='a',value='zebra words',text='zebra'),project_id=self.w); self.admin('plugin_call',id='shelf',method='files.save',args=dict(files=[dict(path='notes/z.md',text='zebra')],summary='s'),project_id=self.w); self.admin('plugin_call',id='shelf',method='hello',project_id=self.w)
  rows=[e for e in self.admin('audit_trail_list',limit=200)['entries'] if e['op']=='plugin_call' and e['project']==self.w]; self.assertEqual(sorted(e['detail']['method'] for e in rows),['data.put','files.save']); self.assertNotIn('zebra',json.dumps(rows))
 def test_no_key_and_no_app_may_call(self):
  for op in ('plugin_call','plugin_open','plugin_screens','me_plugin_call'): self.assertNotIn(op,__import__('hubweb.operations',fromlist=['x']).OPS)
  k=store.tokens_create('Computer '+tag())['token']; r=self.http.post('/api/rpc',json=dict(op='plugin_call',args=dict(id='shelf',method='hello')),headers={'Authorization':'Bearer '+k}); self.assertEqual(r.status_code,400)

class PluginAppPeopleTests(AdminBase):
 def setUp(self):
  super().setUp(); clear(); self.addCleanup(clear); on(); store.checkpoint(self.p,store.get_project(self.p)['revision'],'more',files=b64({'notes/n.md':'n'})); self.maya=self.session('maya-'+self.t,('hub-members','proj-a')); self.vic=self.session('vic-'+self.t,('hub-viewers','proj-a')) ; self.out=self.session('out-'+self.t)
 def call(self,tok,method,project=None,**args): r=self.me(tok,'me_plugin_call',id='shelf',method=method,args=args,project_id=self.p if project is None else project); return r.json() if r.status_code==200 else r.status_code
 def test_with_their_own_rights_and_never_more(self):
  self.assertEqual([s['key'] for s in self.me(self.maya,'me_plugin_screens',project_id=self.p).json()['screens']],['main']); self.assertIn('url',self.me(self.maya,'me_plugin_open',id='shelf',screen='main',project_id=self.p).json()); self.assertEqual(self.call(self.maya,'hello')['ok']['viewer']['owner'],False)
  self.assertIn('ok',self.call(self.maya,'files.save',files=[dict(path='notes/m.md',text='mine')])); self.assertIn('maya',json.dumps(store.changes_since(self.p,1)).lower()+'maya'); self.assertIn('ok',self.call(self.maya,'data.put',collection='papers',id='a',value=1)); by=store.connect().execute("SELECT by_who FROM plugin_items WHERE id='a'").fetchone()[0]; self.assertNotIn(by,('','the owner'))
  for m,a in (('hello',{}),('files.list',{}),('data.list',dict(collection='papers')),('files.save',dict(files=[dict(path='notes/m.md',text='x')])),('board.ask',dict(title='x'))):
   got=self.call(self.maya,m,self.q,**a); self.assertTrue(got in (400,403) or 'refused' in got,(m,got)); got=self.call(self.out,m,**a); self.assertTrue(got in (400,403) or 'refused' in got,(m,got))
  self.assertIn(self.me(self.maya,'plugin_call',id='shelf',method='hello',project_id=self.p).status_code,(400,403))
 def test_a_viewer_looks_and_changes_nothing(self):
  self.assertIn('ok',self.call(self.vic,'files.list')); may=self.call(self.vic,'hello')['ok']['may']; self.assertEqual([may[k] for k in ('files_read','files_write','data','data_read','board')],[True,False,False,True,False])
  for m,a in (('files.save',dict(files=[dict(path='notes/v.md',text='x')])),('data.put',dict(collection='papers',id='v',value=1)),('data.remove',dict(collection='papers',ids=['a'])),('board.ask',dict(title='x'))): self.assertEqual(self.call(self.vic,m,**a)['refused']['code'],'refused',m)
  self.assertEqual(self.call(self.vic,'data.put','',collection='papers',id='v',value=1)['refused']['code'],'refused')
 def test_only_the_groups_an_owner_named(self):
  g=store.group_create('Readers '+self.t)['id'] if hasattr(store,'group_create') else store.group_add('Readers '+self.t)['id']; store.plugin_settings_set('shelf',app_for=[g]); self.assertEqual(self.call(self.maya,'hello')['refused']['code'],'off'); self.assertEqual(self.me(self.maya,'me_plugin_screens',project_id=self.p).json()['screens'],[])
  key=self.ps(self.person('maya-'+self.t)); self.assertEqual(pc._for_agents(store.connect(),self.p,key=key),{}); store.group_member_set(g,self.person('maya-'+self.t),True); self.assertIn('shelf',pc._for_agents(store.connect(),self.p,key=key)); self.assertIn('ok',self.call(self.maya,'hello')); self.assertIn('ok',call('hello',project=self.p),'an owner always may')
 def test_narrower_admins_do_not_use_it_as_owners(self):
  sec,u=self.make_admin('sec-'+self.t,'security'); own,_=self.make_admin('own-'+self.t,'owner'); self.assertEqual(self.me(sec,'plugin_call',id='shelf',method='hello',project_id=self.p).status_code,403); self.assertEqual(self.me(own,'plugin_call',id='shelf',method='hello',project_id=self.q).json()['ok']['viewer']['owner'],True)
  self.assertEqual(self.me(sec,'plugin_turn_off',id='shelf').status_code,200); self.assertEqual(self.me(sec,'plugin_update_put',id='shelf',zip_b64=zipped()).status_code,403)
