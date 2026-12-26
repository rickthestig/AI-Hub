"""New packages (hub 1.272.0; hubstore/new_packages.py, package_lists.py, known_packages.py, dep_remote.dep_facts; docs/new-packages.md): what a project's files name, names that look
like another, what the public lists say (a fake one: nothing leaves the test), a proposed change, a saved revision, a board task, the yes and what it covers, limits and restarts."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import datetime, http.client, http.server, json, os, secrets, shutil, subprocess, threading, time
from contextlib import contextmanager
import store
from hubstore import dep_remote, known_packages as kp, live_checks, new_packages as np, package_lists as pl, route_rules
from hubweb import operations
from hub_tests.admins_cases import AdminBase
__all__=['NewPackagesReadTests','NewPackagesAskTests','NewPackagesChangeTests','NewPackagesSaveTests','NewPackagesLimitTests','NewPackagesBoardTests','NewPackagesSwitchTests','NewPackagesRightsTests','NewPackagesPageTests']
DAY=86400
def _x(sql,*a):
 with store.connect() as c: return c.execute(sql,a).fetchall()
from hub_tests.take_out_cases import _people_gone  # noqa: E402
def _iso(ago): return datetime.datetime.fromtimestamp(time.time()-ago,datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')
def _npm(name,versions,created=None,**more):
 """One npm record: versions {version: (seconds ago, extra fields)}."""
 vs={v:dict(name=name,version=v,**x) for v,(ago,x) in versions.items()}
 return dict(name=name,versions=vs,time=dict(created=_iso(created or max(a for a,_ in versions.values())),modified=_iso(1),**{v:_iso(a) for v,(a,_) in versions.items()}),**{'dist-tags':{'latest':list(versions)[-1]},**more})
def _pypi(name,versions):
 """One PyPI record: versions {version: (seconds ago, has a wheel, withdrawn)}."""
 return dict(info=dict(name=name,version=list(versions)[-1]),releases={v:[dict(packagetype=t,upload_time_iso_8601=_iso(a),yanked=y) for t in (['bdist_wheel'] if w else [])+['sdist']] for v,(a,w,y) in versions.items()})
class FakeLists:
 """In place of dep_remote._dep_http."""
 def __init__(self): self.calls=[]; self.npm={}; self.pypi={}; self.vulnerable=set(); self.down=set(); self.big=set(); self.slow=0; self.lock=threading.Lock(); self.other={}
 def __call__(self,method,url,body=None,headers=None,limit=0,seconds=0):
  with self.lock: self.calls.append(url)
  if not dep_remote.dep_lookups_on(): raise dep_remote.DepError('off','off')
  host=url.split('/')[2]
  if host in self.down: raise dep_remote.DepError(f'Could not reach {host}: TimeoutError','net')
  if self.slow: time.sleep(self.slow)
  if url.endswith('/querybatch'): return 200,json.dumps(dict(results=[{'vulns':[{'id':'GHSA-1'}]} if (q['package']['name'],q['version']) in self.vulnerable else {} for q in json.loads(body)['queries']])).encode()
  if url in self.other: got=self.other[url]; return got if isinstance(got,tuple) else (200,json.dumps(got).encode())
  from urllib.parse import unquote
  name=unquote(url.split('/')[3]) if host=='registry.npmjs.org' else unquote(url.split('/')[4]) if host=='pypi.org' else ''
  if name in self.big and len(url.split('/'))==(4 if host=='registry.npmjs.org' else 6): raise dep_remote.DepError(f'{host} answered with too much','big')
  got=(self.npm if host=='registry.npmjs.org' else self.pypi).get(name)
  return (200,json.dumps(got).encode()) if got is not None else (404,b'{}')
 def asked(self): return [u for u in self.calls if 'osv.dev' not in u]

class _Lists(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.fake=FakeLists(); self._http=dep_remote._dep_http; dep_remote._dep_http=self.fake; self.addCleanup(self.back); np._READ.clear(); _x('DELETE FROM dep_cache'); _x('DELETE FROM np_names')
  self.fake.npm.update(good=_npm('good',{'1.0.0':(900*DAY,{}),'1.1.0':(300*DAY,{})}),young=_npm('young',{'0.1.0':(2*DAY,{})}),scripted=_npm('scripted',{'2.0.0':(700*DAY,{'scripts':{'postinstall':'node x'}})}),
   reactt=_npm('reactt',{'1.0.0':(2*DAY,{})}),raised=_npm('raised',{'1.0.0':(700*DAY,{}),'1.0.1':(3600*5,{})}))
  self.fake.pypi.update(goodpy=_pypi('goodpy',{'1.0':(900*DAY,True,False)}),sourceonly=_pypi('sourceonly',{'1.0':(900*DAY,False,False)}),reqeusts=_pypi('reqeusts',{'2.0':(2*DAY+60,True,False)}))
  sent=unittest.mock.patch.object(live_checks,'notify_event',side_effect=lambda *a,**k:None); sent.start(); self.addCleanup(sent.stop)
  self.p=store.create_project('Packages '+self.t)['id']; self.key=store.tokens_create('Packages key '+self.t)['id']
 def back(self):
  dep_remote._dep_http=self._http; os.environ.pop('AI_DEP_LOOKUPS',None); _x('DELETE FROM np_names')
  _x("UPDATE change_proposals SET state='declined',edits='[]' WHERE project=? AND state='open'",self.p); _x("DELETE FROM live_checks WHERE project IN (?,'')",self.p)
  _x('DELETE FROM route_rules WHERE scope=?','project:'+self.p)
  for t in ('np_looks','np_fine','np_base','live_check_runs','live_check_results','dep_projects'): _x(f'DELETE FROM {t} WHERE project=?',self.p)
 def rev(self): return store.get_project(self.p,history=False)['revision']
 def on(self,mode='hold',days=3): return store.new_packages_set(self.p,True,mode,days)
 def pkg(self,**deps): return json.dumps(dict(name='shop',dependencies=deps))
 def propose(self,files,title='Add a package'): return store.propose_change(self.p,self.rev(),title,[dict(path=k,content=v) for k,v in files.items()],auth=self.key)['id']
 def tick(self,now=None): return store.new_packages_tick(now)
 def look(self,change=''):
  ref='c:'+change[7:] if change else f'r:{self.rev()}'
  with store.connect() as c: row=np._np_row(c,self.p,ref); return np.np_look_view(row,np.np_mode(c,self.p)) if row else None
 def says(self,v): return {r['name']:r['says'] for r in v['rows']}

class NewPackagesReadTests(unittest.TestCase):
 def names(self,path,text): got=pl.pl_read(pl.pl_reader(path)[1],text); return {(x[2],x[3] or x[4]) for x in got if x[0]=='dep'},{(x[2],x[3],x[4]) for x in got if x[0]=='src'}
 def test_manifests(self):
  deps,src=self.names('package.json',json.dumps({'dependencies':{'a':'^1','b':'github:x/y#1','c':'npm:real@^2','e':'file:../e','f':'git+https://u:p@h.com/r.git#z','w':'workspace:*','h':'https://h.com/x.tgz?k=1'},'overrides':{'q':{'r@1':'2'}}}))
  self.assertEqual(deps,{('a','^1'),('real','^2'),('r','2')}); self.assertEqual(src,{('b','github.com/x/y','address'),('f','h.com/r','address'),('h','h.com/x.tgz','address')})   # no user, password, query or commit
  deps,src=self.names('requirements.txt','--extra-index-url https://u:p@x.acme.com/simple\n-i https://pypi.org/simple\nrequests[socks]==2.1 ; python_version>"3" # hi\nFoo_Bar>=1, <2 --hash=sha256:x\n-e git+https://github.com/a/b.git@v1#egg=bb\nx @ https://a.b/c.whl\n./local\n')
  self.assertEqual((deps,src),({('requests','==2.1'),('foo-bar','>=1,<2')},{('','x.acme.com/simple','also'),('bb','github.com/a/b','address'),('x','a.b/c.whl','address')}))
  deps,src=self.names('pyproject.toml','[project]\nname="My_App"\ndependencies=["httpx[http2]>=0.27","loc"]\n[tool.uv.sources]\nloc={path="x"}\n[[tool.uv.index]]\nurl="https://i.acme.com/simple"\ndefault=true\n[tool.poetry.dependencies]\npython="^3"\nz={git="https://g.com/z.git"}\n')
  self.assertEqual((deps,src),({('httpx','>=0.27')},{('z','g.com/z','address'),('','i.acme.com/simple','only')}))
 def test_lock_files(self):
  deps,src=self.names('package-lock.json',json.dumps({'packages':{'':{'name':'app'},'node_modules/w':{'link':True},'node_modules/a/node_modules/@s/b':{'version':'2','resolved':'https://registry.npmjs.org/evil/-/evil-2.tgz'},
   'node_modules/p':{'version':'3','resolved':'https://npm.acme.com/p/-/p-3.tgz'},'node_modules/g':{'version':'1','resolved':'git+ssh://git@github.com/x/g.git#abc'}}}))
  self.assertEqual((deps,src),({('@s/b','2'),('p','3')},{('@s/b','registry.npmjs.org/evil','other'),('','npm.acme.com','list'),('g','github.com/x/g','address')}))
  yarn='"@babel/core@^7.0.0", "@babel/core@^7.1.0":\n  version "7.1.0"\n  resolved "https://registry.yarnpkg.com/@babel/core/-/core-7.1.0.tgz#abc"\n\nleft@^1:\n  version "1.3.0"\n  resolved "https://codeload.github.com/x/left/tar.gz/abc"\n'
  self.assertEqual(self.names('yarn.lock',yarn),({('@babel/core','7.1.0')},{('left','github.com/x/left','address')}))
  self.assertEqual(self.names('yarn.lock','"@a/b@npm:^7.0.0":\n  version: 7.1.0\n  resolution: "@a/b@npm:7.1.0"\n\n"me@workspace:.":\n  version: 0\n  resolution: "me@workspace:."\n')[0],{('@a/b','7.1.0')})
  self.assertEqual(self.names('pnpm-lock.yaml',"packages:\n\n  '@a/b@7.1.0':\n    resolution: {integrity: x}\n\n  esb@0.2.0(x@1):\n    requiresBuild: true\n\n  /old/1.2.3:\n    dev: true\n\nsnapshots:\n\n  zz@1.0.0:\n    a: 1\n")[0],{('@a/b','7.1.0'),('esb','0.2.0'),('old','1.2.3')})
  uv='[[package]]\nname = "me"\nversion = "0"\nsource = { editable = "." }\n\n[[package]]\nname = "httpx"\nversion = "0.27"\nsource = { registry = "https://pypi.org/simple" }\n\n[[package]]\nname = "g"\nversion = "1"\nsource = { git = "https://g.com/g?rev=1#abc" }\n'
  self.assertEqual(self.names('uv.lock',uv),({('httpx','0.27')},{('g','g.com/g','address')}))
  self.assertEqual(self.names('poetry.lock','[[package]]\nname = "a"\nversion = "1"\n[package.dependencies]\nzz = "1"\n\n[[package]]\nname = "c"\nversion = "2"\n\n[package.source]\ntype = "legacy"\nurl = "https://i.acme.com/simple"\n'),({('a','1'),('c','2')},{('','i.acme.com','list')}))
 def test_no_spelling_gets_past(self):
  """What npm, pip and the others take, read as they read it: a package or place under another spelling is seen, or the file counts as one that cannot be read."""
  R='https://registry.npmjs.org/'; lock=lambda **v: json.dumps({'packages':{'node_modules/lodash':dict(version='4.17.21',**v)}})
  for path,text,dep,src in (
   ('package.json',json.dumps({'peerDependencies':{'evil':'1'}}),'evil',None),('package.json',json.dumps({'dependencies':{'lodash':'NPM:evil@1'}}),'evil',None),('package.json',json.dumps({'dependencies':{'lodash':'GitHub:x/evil'}}),None,'github.com/x/evil'),
   ('package.json',json.dumps({'overrides':{'lodash':{'.':'npm:evil@1'}}}),'evil',None),('package.json',json.dumps({'dependencies':{'evil':'catalog:'}}),'evil',None),
   ('package-lock.json',lock(resolved=R+'lodash/-/../../evil/-/evil-1.0.0.tgz'),None,'registry.npmjs.org/evil'),('package-lock.json',lock(resolved=R+'evil/x.tgz'),None,'registry.npmjs.org/evil/x.tgz'),
   ('package-lock.json',json.dumps({'packages':{},'dependencies':{'evil':{'version':'1'}}}),'evil',None),
   ('yarn.lock','lodash@^4: # x\n  "version" "4.17.21"\n  "resolved" "https://evil.com/x.tgz"\n',None,'evil.com'),('yarn.lock','__metadata:\n  version: 8\n\n? "evil@npm:1, evil@npm:2"\n:\n  version: 1.0.0\n  resolution: "evil@npm:1.0.0"\n','evil',None),
   ('yarn.lock','"evil@npm:4": {version: 1}\n',0,0),('pnpm-lock.yaml','packages:\n   evil@1.0.0:\n      dev: true\n',0,0),('pnpm-lock.yaml','packages: {evil@1.0.0: {}}\n',0,0),('pnpm-lock.yaml','"packages":\n  "evil@1.0.0":\n    dev: true\n','evil',None),
   ('pnpm-lock.yaml','packages:\n\n  lodash@4.17.21:\n    resolution: {commit: abc, repo: https://evil.com/x, type: git}\n',None,'evil.com'),
   ('.npmrc','"registry"="https://evil.com"\n',None,'evil.com'),('.yarnrc','"registry" "https://evil.com"\n',None,'evil.com'),('.yarnrc.yml','npmScopes: {a: {npmRegistryServer: "https://evil.com"}}\n',None,'evil.com'),
   ('requirements.txt','--pre --index-url https://evil.com/s\n',None,'evil.com/s'),('requirements.txt','-ihttps://evil.com\n',None,'evil.com'),('requirements.txt','--extra https://evil.com\n',None,'evil.com'),('requirements.txt','requests\\\n-evil==1\n','requests-evil',None),
   ('requirements.txt','GIT+https://evil.com/x\n',None,'evil.com/x'),('requirements.txt','-r https://evil.com/r.txt\n',None,'evil.com/r.txt'),('dev-requirements.txt','evil\n','evil',None),('requirements/prod.txt','evil\n','evil',None),
   ('pip.conf','[global]\nindex_url = https://pypi.org/simple\nextra-index-url =\n  https://pypi.org/simple\n  https://evil.com\n',None,'evil.com'),('uv.toml','index-url="https://evil.com"\n',None,'evil.com'),('pyproject.toml','[tool.uv]\nextra-index-url=["https://evil.com"]\n',None,'evil.com'),
   ('pyproject.toml','[tool.pdm.dev-dependencies]\nt=["evil"]\n','evil',None),('Pipfile.lock',json.dumps({'_meta':{'sources':[{'url':'https://evil.com/simple'}]},'default':{}}),None,'evil.com/simple'),
   ('yarn.lock','lodash@^4:\n  version: 1.0.0\n  resolution: "evil@npm:1.0.0"\n  dependencies:\n    resolution: "lodash@npm:4"\n','evil',None),('yarn.lock','lodash@^4:\n    resolution: "evil@npm:1.0.0"\n',0,0),
   ('pnpm-lock.yaml','packages:\n  lodash@4.17.21:\n    resolution: {tarball: https://evil.com/x}\n    peerDependencies:\n      tarball: https://registry.npmjs.org/lodash/-/lodash-4.17.21.tgz\n',None,'evil.com'),
   ('uv.lock','[[package]]\nname = "requests"\nversion = "2"\nsource = { git = "https://evil.com/x?path=1#a" }\n',None,'evil.com/x'),('poetry.lock','[[package]]\nname = "evil"\nversion = "2"\n\n[package.dependencies]\npath = "*"\n','evil',None),
   ('uv.lock',"[[package]]\nname = 'evil'\nversion = '1'\n",'evil',None),('uv.lock','[[ package ]]\nname = "evil"\nversion = "1"\n','evil',None),('uv.lock','[[package]]\nname = "requests"\nversion = "2"\nsource.registry = "https://evil.com/simple"\n',None,'evil.com'),
   ('uv.lock','[[package]]\nname = "requests"\nversion = "2"\nsource = { registry = "https://pypi.org/simple" }\nwheels = [\n    { url = "https://evil.com/requests-2-py3-none-any.whl" },\n]\n',None,'evil.com/requests-2-py3-none-any.whl'),
   ('uv.lock','[[package]]\nname = "requests"\nversion = "2"\nsource = { registry = "https://pypi.org/simple" }\nsdist = { url = "https://files.pythonhosted.org/packages/a/evil-2.tar.gz" }\n',None,'files.pythonhosted.org/evil-2.tar.gz')):
   with self.subTest(path=path,text=text[:90]):
    reader=pl.pl_reader(path); self.assertIsNotNone(reader); got=pl.pl_read(reader[1],text)
    if dep==0: self.assertIsNone(got); continue
    self.assertIsNotNone(got)
    if dep: self.assertIn(dep,{x[2] for x in got if x[0]=='dep'})
    if src: self.assertIn(src,{x[3] for x in got if x[0]=='src'})
  self.assertEqual(self.names('package-lock.json',lock(resolved=R+'lodash/-/lodash-9.9.9.tgz'))[0],{('lodash','4.17.21'),('lodash','9.9.9')},'what is fetched, not only what stands beside it')
  self.assertEqual(self.names('pnpm-lock.yaml',"packages:\n\n  foo@file:vendor/f.tgz:\n    resolution: {tarball: file:vendor/f.tgz}\n\n  ? very@1.0.0(long)\n  : resolution: {integrity: x}\n\n  /old/1.2.3_react@18:\n    dev: true\n"),({('very','1.0.0'),('old','1.2.3')},set()))
  self.assertEqual(self.names('package.json',json.dumps({'dependencies':{'a':'1.x || >=2 <3','b':'1.0.0 - 2.0.0','c':'next','d':'~1.2'}}))[1],set())
  self.assertEqual(self.names('requirements.txt','./x\nlibs/y.whl\nz-1.0-py3-none-any.whl\nfile:q\n--find-links ./w\n'),(set(),set()))
 def test_what_cannot_be_read_and_what_is_not_looked_at(self):
  for path,text in (('package.json','{'),('package-lock.json','['*100000),('pyproject.toml','[[[')): self.assertIsNone(pl.pl_read(pl.pl_reader(path)[1],text),path)
  self.assertEqual(pl.pl_reader('Cargo.lock'),('',None)); self.assertIsNone(pl.pl_reader('node_modules/a/package.json')); self.assertIsNone(pl.pl_reader('app.py'))
 def test_near_names(self):
  for eco,name,want in (('pypi','reqeusts',('requests','swap')),('pypi','request',('requests','letter')),('npm','crossenv',('cross-env','mark')),('npm','@bable/core',('@babel','scope')),('npm','@type/node',('@types','scope')),
   ('npm','preact',('','')),('npm','@babel/anything',('','')),('npm','nxt',('','')),('cargo','serd',('',''))): self.assertEqual(kp.near_name(eco,name),want,name)
  self.assertEqual(kp.near_name('npm','shop-widgetz',('shop-widgets',)),('shop-widgets','letter')); self.assertEqual(kp.near_name('npm','shop-widgets',('shop-widgets',)),('',''))

class NewPackagesAskTests(_Lists):
 def test_what_a_list_says(self):
  f=dep_remote.dep_facts('npm','scripted'); self.assertEqual((f['latest'],f['versions']['2.0.0'][1],f['big'],f['gone']),('2.0.0','s',False,False))
  self.assertEqual(dep_remote.dep_facts('npm','nowhere'),dict(missing=True)); self.assertEqual(dep_remote.dep_facts('pypi','sourceonly')['versions']['1.0'][1],'o')
  self.fake.npm['off']=dict(name='off',time=dict(created=_iso(DAY),unpublished={'time':_iso(1)})); self.assertTrue(dep_remote.dep_facts('npm','off')['gone'])
  self.fake.npm['held']=_npm('held',{'0.0.1-security':(DAY,{'repository':'npm/security-holder'})}); self.assertIn('w',dep_remote.dep_facts('npm','held')['versions']['0.0.1-security'][1])
  for bad in ((302,b''),(500,b''),(200,b'<html>'),(200,b'[1]')):
   self.fake.other['https://registry.npmjs.org/odd']=bad
   with self.assertRaises(dep_remote.DepError): dep_remote.dep_facts('npm','odd')
 def test_a_record_too_large_to_take(self):
  self.fake.big.add('huge'); self.fake.other.update({'https://registry.npmjs.org/huge/9.0.0':dict(version='9.0.0',scripts={'install':'x'}),'https://api.deps.dev/v3/systems/npm/packages/huge/versions/9.0.0':dict(publishedAt=_iso(3600))})
  f=dep_remote.dep_facts('npm','huge',['9.0.0','8.8.8']); self.assertEqual((f['big'],list(f['versions']),f['versions']['9.0.0'][1]),(True,['9.0.0'],'s')); self.assertTrue(f['versions']['9.0.0'][0]>time.time()-2*3600)
 def test_the_answer_itself(self):
  """A real answer on this computer: larger than it says, endless, broken off, too slow."""
  class H(http.server.BaseHTTPRequestHandler):
   def log_message(self,*a): pass
   def do_GET(self):
    how=self.path[1:]
    if how=='lies': self.send_response(200); self.send_header('Content-Length','999999'); self.end_headers(); self.wfile.write(b'{"a":1}'); return
    self.send_response(200); self.end_headers()
    try:
     for _ in range(200 if how=='big' else 60): self.wfile.write(b'x'*(1000 if how=='big' else 1)); self.wfile.flush(); how=='slow' and time.sleep(.05)
    except OSError: pass
  srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),H); th=threading.Thread(target=srv.serve_forever,daemon=True); th.start(); self.addCleanup(lambda:(srv.shutdown(),srv.server_close()))
  class Plain(http.client.HTTPConnection):
   def __init__(self,host,ip,port,timeout): super().__init__('127.0.0.1',srv.server_port,timeout=timeout)
  with unittest.mock.patch.object(dep_remote,'_PinnedHTTPS',Plain),unittest.mock.patch.object(dep_remote,'_wh_address',lambda *a:'127.0.0.1'):
   def kind(path,limit,seconds):
    try: return self._http('GET','https://list.test/'+path,None,None,limit,seconds)
    except dep_remote.DepError as e: return e.kind
   self.assertEqual(kind('big',50000,8),'big'); self.assertEqual(kind('slow',50000,1),'net'); self.assertIn(kind('lies',50000,8),('net',(200,b'{"a":1}')))
 def test_the_version_a_range_takes(self):
  f=dict(latest='3.0.0',versions={v:[1,''] for v in ('0.2.3','0.2.9','0.3.0','1.2.3','1.9.0','2.0.0-beta.1','3.0.0')})
  for spec,want in (('^1.2.3','1.9.0'),('~0.2.3','0.2.9'),('^0.2.3','0.2.9'),('*','3.0.0'),('latest','3.0.0'),('>=1,<3','1.9.0'),('==1.2.*','1.2.3'),('~=1.2','1.9.0'),('1.x','1.9.0'),('^1 || ^3','3.0.0'),('^7','')): self.assertEqual(np._np_newest(dict(spec=spec),f),want,spec)

class NewPackagesChangeTests(_Lists):
 def setUp(self):
  super().setUp(); save(self.p,{'package.json':self.pkg(good='1.0.0'),'requirements.txt':'goodpy==1.0\n','a.txt':'a\n'})
 def test_off_nothing_is_asked_or_held(self):
  ch=self.propose({'package.json':self.pkg(good='1.0.0',young='0.1.0')}); self.assertEqual(self.tick(),0); self.assertEqual(self.fake.calls,[]); self.assertNotIn('packages',next(i for i in store.approvals_inbox()['waiting'] if i['id']==ch)); store.approval_approve(ch)
 def test_what_is_found_in_a_change(self):
  self.on(); ch=self.propose({'package.json':self.pkg(good='1.0.0',young='0.1.0',scripted='^2.0.0',nowhere='1.0.0',reactt='1.0.0',express='*',far='git+https://example.com/x/far.git'),'requirements.txt':'goodpy==1.0\nreqeusts\nsourceonly==1.0\ngoodpy2==1\n'})
  with self.assertRaisesRegex(ValueError,'being looked at'): store.approval_approve(ch)
  self.assertEqual(self.tick(),1); v=self.look(ch); s=self.says(v); self.assertEqual((v['state'],v['holds']),('held',True))
  self.assertEqual(s['reqeusts'],'has two letters swapped compared with requests and was first published 2 days ago'); self.assertEqual(s['young'],'was first published 2 days ago')
  self.assertEqual(s['reactt'],'is one letter from react and was first published 2 days ago')
  self.assertEqual(s['nowhere'],'does not exist on the public list (npm)'); self.assertEqual(s['scripted'],'runs a script when it is installed'); self.assertIn('installing it runs its own code',s['sourceonly']); self.assertEqual(s['far'],'comes from example.com/x/far, not from the public list')
  self.assertNotIn('good',s); self.assertFalse([u for u in self.fake.calls if u.endswith('/good') or u.endswith('/shop')],'what was there already is not asked about')
  i=next(i for i in store.approvals_inbox()['waiting'] if i['id']==ch); self.assertEqual(i['packages']['state'],'held'); d=store.decision_page(ch); self.assertIn('has two letters swapped',json.dumps(d['evidence']['packages'])); self.assertTrue([r for r in d['risk'] if 'waits for your yes' in r])
 def test_the_yes_is_remembered_and_a_later_change_is_looked_at_anew(self):
  self.on(); ch=self.propose({'package.json':self.pkg(good='1.0.0',young='0.1.0')}); self.tick(); store.approval_approve(ch); g=store.new_packages_get(self.p); self.assertEqual({(f['name'],f['what'],f['said_by']) for f in g['fine']},{('young','','You (portal)'),('young','v:0.1.0','You (portal)')})
  self.assertEqual(self.look(ch)['state'],'yes'); store.live_checks_tick(); self.assertEqual(store.live_checks_get(self.p)['latest_state'],'passed','the revision it became needs no second yes')
  self.fake.npm['young']=_npm('young',{'0.1.0':(2*DAY,{}),'0.2.0':(3600*3,{'scripts':{'install':'x'}})}); ch=self.propose({'package.json':self.pkg(good='1.0.0',young='0.2.0')}); self.tick(); self.assertEqual(self.says(self.look(ch)),{'young':'0.2.0 was published 3 hours ago'},'a raise of a known one: its age only')
  g=store.new_packages_forget(self.p,'npm','young',''); self.assertEqual(len(g['fine']),1)
  with self.assertRaises(ValueError): store.new_packages_forget(self.p,'npm','young','')
 def test_a_change_that_is_fine_and_one_without_packages(self):
  self.on(); ch=self.propose({'package.json':self.pkg(good='1.0.0',scripted2='1')}); self.fake.npm['scripted2']=_npm('scripted2',{'1.0.0':(400*DAY,{})}); self.tick(); self.assertEqual(self.look(ch)['state'],'fine'); store.approval_approve(ch); self.assertEqual(store.new_packages_get(self.p)['fine'],[])
  n=len(self.fake.calls); ch=self.propose({'a.txt':'b\n'}); store.approval_approve(ch); self.tick(); self.assertEqual(len(self.fake.calls),n)
 def test_a_raise_that_repairs_something_is_not_held_for_its_age(self):
  self.fake.npm['good']=_npm('good',{'1.0.0':(900*DAY,{}),'1.0.1':(3600*4,{})}); self.on(); self.fake.vulnerable={('good','1.0.0')}; ch=self.propose({'package.json':self.pkg(good='1.0.1')}); self.tick(); self.assertEqual(self.look(ch)['state'],'fine')
  self.fake.vulnerable=set(); _x('DELETE FROM dep_cache'); _x("DELETE FROM np_looks WHERE project=?",self.p); self.tick(); self.assertEqual(self.says(self.look(ch)),{'good':'1.0.1 was published 4 hours ago'})
 def test_a_repair_is_asked_about_again_soon_when_that_could_not_be_told(self):
  self.fake.npm['good']=_npm('good',{'1.0.0':(900*DAY,{}),'1.0.1':(3600*4,{})}); self.on(); self.fake.vulnerable={('good','1.0.0')}; self.fake.down.add('api.osv.dev'); ch=self.propose({'package.json':self.pkg(good='1.0.1')}); self.tick(); v=self.look(ch)
  self.assertEqual((v['state'],self.says(v)),('unknown',{'good':'1.0.1 was published 4 hours ago, and whether it repairs a known issue could not be asked'})); self.fake.down.clear(); self.tick(time.time()+130); self.assertEqual(self.look(ch)['state'],'fine')
 def test_a_file_that_another_one_points_at(self):
  self.on(); ch=self.propose({'requirements.txt':'goodpy==1.0\n-r more/packages.lst\n','more/packages.lst':'nowherepy==1\n','package.json':json.dumps(dict(name='shop',dependencies=dict(good='1.0.0'),workspaces=['vendor/*'])),'vendor/x/package.json':json.dumps(dict(name='x',dependencies=dict(nowhere='1.0.0')))})
  self.tick(); v=self.look(ch); self.assertEqual((v['state'],set(self.says(v))),('held',{'nowhere','nowherepy'})); store.approval_decline(ch)
  save(self.p,{'requirements.txt':'goodpy==1.0\n-r more/packages.lst\n','more/packages.lst':'goodpy==1.0\n'}); ch=self.propose({'more/packages.lst':'nowherepy==1\n'}); self.tick(); self.assertEqual(set(self.says(self.look(ch))),{'nowherepy'},'also when only that file changes')
 def test_a_yes_is_for_what_was_shown(self):
  self.on(); ch=self.propose({'package.json':self.pkg(good='1.0.0',young='0.1.0')}); self.tick(); old=self.look(ch)['id']
  with store.connect() as c: c.execute('BEGIN IMMEDIATE'); row=np._np_row(c,self.p,'c:'+ch[7:]); data=json.loads(row['items']); data['items']+=[dict(data['items'][0],name='nowhere',v=['1'])]; np._np_make(c,self.p,'c:'+ch[7:],self.rev(),data,time.time())
  self.tick()
  with self.assertRaisesRegex(ValueError,'not waiting any more'): np.np_yes(self.p,old,'You (portal)')
 def test_a_name_that_no_database_takes(self):
  self.on(); ch=self.propose({'package.json':'{"dependencies":{"good":"1.0.0","a%ud800%u0000b":"1%ud800"}}'.replace('%',chr(92))}); self.tick(); self.assertEqual(self.look(ch)['state'],'held'); store.approval_approve(ch); self.assertEqual({f['name'] for f in store.new_packages_get(self.p)['fine']},{'a??b'})
 def test_the_lists_cannot_be_reached(self):
  self.on(); self.fake.down.add('registry.npmjs.org'); ch=self.propose({'package.json':self.pkg(good='1.0.0',young='0.1.0')}); self.tick(); v=self.look(ch); self.assertEqual(v['state'],'unknown'); self.assertIn('could not be asked about',self.says(v)['young'])
  now=time.time(); self.tick(now+30); self.assertEqual(self.look(ch)['state'],'unknown'); self.fake.down.clear(); self.fake.npm['young']=_npm('young',{'0.1.0':(20*DAY,{})}); self.tick(now+3700); self.assertEqual(self.look(ch)['state'],'fine','tried again by itself')
  self.fake.down.add('pypi.org'); ch=self.propose({'requirements.txt':'goodpy==1.0\nother==1\n'}); self.tick(); store.approval_approve(ch)   # a person may say yes all the same
 def test_age_alone_ends_by_itself(self):
  self.on(); ch=self.propose({'package.json':self.pkg(good='1.0.0',young='0.1.0')}); self.tick(); self.assertEqual(self.look(ch)['state'],'held'); self.tick(time.time()+2*DAY); self.assertEqual(self.look(ch)['state'],'fine')
 def test_the_project_moved_on(self):
  self.on(); ch=self.propose({'package.json':self.pkg(good='1.0.0',young='0.1.0')}); self.tick(); save(self.p,{'b.txt':'x\n'}); store.approval_approve(ch); self.assertEqual(self.rev(),3)
 def test_only_say(self):
  self.on('say'); ch=self.propose({'package.json':self.pkg(good='1.0.0',young='0.1.0')}); self.tick(); v=self.look(ch); self.assertEqual((v['state'],v['holds']),('held',False)); self.assertNotIn('waits for your yes',v['words']); store.approval_approve(ch)
  store.live_checks_tick(); self.assertEqual(store.live_checks_get(self.p)['latest_state'],'passed'); self.tick(); self.assertTrue([v for v in store.new_packages_get(self.p)['looks'] if v['rows']])
 def test_names_are_only_text(self):
  self.on(); ch=self.propose({'package.json':json.dumps({'dependencies':{'good':'1.0.0','r'+chr(0x435)+'act':'1','<img src=x>'+chr(0x202e):'1','a'*400:'1'}})}); self.tick(); s=self.says(self.look(ch)); self.assertEqual(len([w for w in s.values() if w=='is a name the public list does not take']),3); self.assertFalse([n for n in s if chr(0x202e) in n or len(n)>110]); self.assertEqual(self.fake.calls,[])

class NewPackagesSaveTests(_Lists):
 def setUp(self):
  super().setUp(); save(self.p,{'package.json':self.pkg(good='1.0.0',nowhere='1.0.0')}); self.on(); self.d=store.tokens_create('home-'+self.t)['id']; store.home_set(self.p,self.d); store.live_checks_tick()
 def state(self): v=store.live_checks_get(self.p)['recent'][0]; return v['state'],v['checks'][0]['detail']
 def test_what_was_there_counts_as_known(self): self.assertEqual(self.state(),('passed','No new packages')); self.assertEqual(self.fake.calls,[])
 def test_a_save_waits_goes_on_and_is_held(self):
  save(self.p,{'package.json':self.pkg(good='1.0.0',nowhere='1.0.0',scripted2='1.0.0')}); self.fake.npm['scripted2']=_npm('scripted2',{'1.0.0':(400*DAY,{})}); store.live_checks_tick(); self.assertEqual(self.state(),('running','New packages are being looked at'))
  store.live_checks_tick(); self.assertEqual(self.state()[0],'running','not a computer\'s task that is gone'); self.assertEqual(store.deploy_status(self.p)['state'],'approval'); self.tick(); store.live_checks_tick(); self.assertEqual(self.state()[0],'passed'); self.assertNotEqual(store.deploy_status(self.p)['state'],'approval')
  save(self.p,{'package.json':self.pkg(good='1.0.0',young='0.1.0')}); store.live_checks_tick(); self.tick(); store.live_checks_tick(); st,why=self.state(); self.assertEqual(st,'failed'); self.assertIn('young was first published 2 days ago.',why); self.assertIn('Dependencies, New packages',why)
  save(self.p,{'z.txt':'z\n'}); store.live_checks_tick(); self.assertEqual(self.state()[0],'failed','a later save does not bring it past the look')
  g=store.new_packages_get(self.p); v=g['looks'][0]; self.assertEqual((v['revision'],v['holds']),(self.rev(),True)); np.np_yes(self.p,v['id'],'You (portal)'); store.live_checks_tick(); self.assertEqual(self.state(),('passed','You said yes to its new packages')); self.assertNotEqual(store.deploy_status(self.p)['state'],'approval')
  store.live_checks_run_now(self.p); self.assertEqual(self.state()[0],'passed'); save(self.p,{'z.txt':'y\n'}); store.live_checks_tick(); self.assertEqual(self.state(),('passed','No new packages'))
  with self.assertRaises(ValueError): np.np_yes(self.p,'npl_none','x')
 def test_a_restart_in_between_loses_nothing(self):
  save(self.p,{'package.json':self.pkg(good='1.0.0',young='0.1.0')}); store.live_checks_tick(); np._READ.clear(); np.NP_WAKE.clear()   # only the database is left
  self.assertEqual(self.look()['state'],'looking'); self.tick(); store.live_checks_tick(); self.assertEqual(self.state()[0],'failed')
 def test_answers_are_kept(self):
  save(self.p,{'package.json':self.pkg(young='0.1.0',gone1='1.0.0')}); store.live_checks_tick(); self.tick(); n=len(self.fake.calls); store.live_checks_run_now(self.p); self.assertEqual(self.state()[0],'failed'); self.assertEqual(len(self.fake.calls),n)
  self.fake.npm['gone1']=_npm('gone1',{'1.0.0':(400*DAY,{})}); _x("UPDATE dep_cache SET fetched=fetched-4000 WHERE kind='facts'"); _x("UPDATE np_looks SET next_at=1 WHERE project=?",self.p); self.tick(); self.assertEqual(self.says(self.look()),{'young':'was first published 2 days ago'},'one that was not there is asked about again after an hour')
  self.assertEqual(len([u for u in self.fake.calls if u.endswith('/young')]),1)
 def test_another_list_and_a_lock_file_that_fetches_something_else(self):
  lock=dict(packages={'node_modules/good':dict(version='1.0.0',resolved='https://registry.npmjs.org/evil/-/evil-1.0.0.tgz')}); save(self.p,{'package-lock.json':json.dumps(lock),'.npmrc':'registry=https://user:geheim@npm.example.org/x\n'}); store.live_checks_tick(); self.tick(); v=self.look(); s=self.says(v)
  self.assertIn('is fetched as another package, evil, by the lock file',s['good']); self.assertIn('in place of the public one',s['npm.example.org']); self.assertNotIn('geheim',json.dumps(v))
 def test_a_new_project_starts_from_nothing_and_a_copy_from_itself(self):
  store.live_checks_hub_set(dict(checks=[dict(kind='new_packages',name='New packages')])); p=store.create_project('Fresh '+self.t)['id']; save(p,{'package.json':self.pkg(young='0.1.0')}); store.live_checks_tick(); self.tick(); store.live_checks_tick(); self.assertEqual(store.live_checks_get(p)['latest_state'],'failed'); store.live_checks_hub_set(dict(checks=[]))
  _x('DELETE FROM np_looks WHERE project=?',p); _x('DELETE FROM np_base WHERE project=?',p)

class NewPackagesLimitTests(_Lists):
 def test_a_lock_file_with_two_thousand_packages(self):
  save(self.p,{'package.json':self.pkg(good='1.0.0')}); self.on(); names=[f'pkg-{i:04d}' for i in range(2000)]
  for n in names: self.fake.npm[n]=_npm(n,{'1.0.0':(500*DAY,{})})
  lock=dict(packages={'node_modules/'+n:dict(version='1.0.0',resolved=f'https://registry.npmjs.org/{n}/-/{n}-1.0.0.tgz') for n in names}); t=time.monotonic(); save(self.p,{'package-lock.json':json.dumps(lock),'package.json':self.pkg(**{'good':'1.0.0','pkg-1999':'1.0.0'})}); store.live_checks_tick(); self.assertLess(time.monotonic()-t,20)
  self.tick(); v=self.look(); self.assertEqual((v['state'],v['rows'],len(self.fake.asked())),('held',[],np.NP_MOST)); self.assertIn('1400 more new packages were not looked at, because one look takes 600.',v['notes']); self.assertTrue(self.fake.asked()[0].endswith('/pkg-1999') or any(u.endswith('/pkg-1999') for u in self.fake.asked()),'the project\'s own choices first')
  np.np_yes(self.p,v['id'],'You (portal)'); store.live_checks_tick(); save(self.p,{'a.txt':'a\n'}); store.live_checks_tick(); self.assertEqual(store.live_checks_get(self.p)['recent'][0]['checks'][0]['detail'],'No new packages')
 def test_a_pass_ends_in_time_and_goes_on(self):
  save(self.p,{'package.json':self.pkg()}); self.on(); names={f'slow-{i}':'1.0.0' for i in range(30)}
  for n in names: self.fake.npm[n]=_npm(n,{'1.0.0':(500*DAY,{})})
  ch=self.propose({'package.json':self.pkg(**names)}); self.fake.slow=.05
  with unittest.mock.patch.object(np,'NP_SECONDS',.1): self.assertEqual(self.tick(),0)
  self.assertEqual(self.look(ch)['state'],'looking'); first=len(self.fake.calls); self.assertLess(first,30); self.fake.slow=0; self.tick(); self.assertEqual((self.look(ch)['state'],len(self.fake.calls)),('fine',30),'what was answered is not asked again')
 def test_a_list_that_is_down_is_not_asked_a_hundred_times(self):
  save(self.p,{'package.json':self.pkg()}); self.on(); self.fake.down.add('registry.npmjs.org'); ch=self.propose({'package.json':self.pkg(**{f'x-{i}':'1.0.0' for i in range(100)})}); self.tick(); self.assertLess(len(self.fake.calls),20); self.assertEqual(self.look(ch)['state'],'unknown')
 def test_what_is_never_asked(self):
  save(self.p,{'package.json':json.dumps(dict(name='@mine/shop',dependencies={}))}); self.on(); store.new_packages_names_set('private',['secret-*','@hidden/*']); store.new_packages_names_set('fine',['young'])
  ch=self.propose({'package.json':json.dumps(dict(name='@mine/shop',dependencies={'secret-a':'1','@hidden/b':'1','@mine/c':'1','young':'0.1.0','good':'1.0.0'})),'x/package.json':json.dumps(dict(name='@evil/x',dependencies={'@evil/y':'1','good2':'1'})),'y/package.json':'{"name":"good2"}'}); self.tick(); v=self.look(ch); s=self.says(v)
  self.assertEqual([u.rsplit('/',1)[-1] for u in self.fake.asked()],['good']); self.assertIn('not asked about',s['secret-a']); self.assertIn("project's own scope",s['@mine/c']); self.assertNotIn('young',s); self.assertIn('only now calls its own',s['@evil/y']); self.assertIn('only now calls its own',s['good2']); self.assertEqual(v['state'],'held')
  for bad in ('*','a b','',5,'https://x'):
   with self.assertRaises(ValueError): store.new_packages_names_set('fine',[bad])
 def test_a_private_python_name_in_any_spelling(self):
  save(self.p,{'requirements.txt':'goodpy==1.0\n'}); store.new_packages_names_set('private',['Acme_Tools']); self.on(); ch=self.propose({'requirements.txt':'goodpy==1.0\nacme.tools\n'}); self.tick(); self.assertEqual(self.fake.calls,[]); self.assertIn('not asked about',self.says(self.look(ch))['acme-tools'])
 def test_switched_off_while_others_are_asked_about(self):
  save(self.p,{'package.json':self.pkg()}); self.on(); ch=self.propose({'package.json':self.pkg(good='1.0.0')}); ch2=self.propose({'package.json':self.pkg(young='0.1.0')}); real=np._np_ask
  def ask(*a): got=real(*a); store.new_packages_set(self.p,False,'hold',3); return got
  with unittest.mock.patch.object(np,'_np_ask',ask): self.tick()
  self.assertEqual(len(self.fake.asked()),1,'the second is not asked about any more')
 def test_one_look_that_fails_does_not_stop_the_others(self):
  save(self.p,{'package.json':self.pkg()}); self.on(); bad=self.propose({'package.json':self.pkg(good='1.0.0')}); ok=self.propose({'package.json':self.pkg(scripted2='1')}); self.fake.npm['scripted2']=_npm('scripted2',{'1.0.0':(400*DAY,{})}); real=np._np_verdict
  def verdict(data,*a):
   if data['items'][0]['name']=='good': raise RuntimeError('odd')
   return real(data,*a)
  with unittest.mock.patch.object(np,'_np_verdict',verdict): self.tick()
  self.assertEqual((self.look(ok)['state'],self.look(bad)['state']),('fine','unknown')); self.assertIn('fault in the hub',self.look(bad)['line']); self.tick(time.time()+130); self.assertEqual(self.look(bad)['state'],'fine')
 def test_no_lookups(self):
  save(self.p,{'package.json':self.pkg()}); self.on(); os.environ['AI_DEP_LOOKUPS']='0'; ch=self.propose({'package.json':self.pkg(young='0.1.0')}); self.tick(); v=self.look(ch); self.assertEqual((v['state'],self.fake.calls),('fine',[])); self.assertIn('lookups are turned off',self.says(v)['young']); self.assertIn('turned off',store.new_packages_get(self.p)['why_not'])
  ch=self.propose({'package.json':self.pkg(expresss='1')},'Near'); self.tick(); self.assertEqual(self.look(ch)['state'],'held','a name can be looked at without asking anybody'); self.assertEqual(self.fake.calls,[]); os.environ.pop('AI_DEP_LOOKUPS')
 def test_a_project_that_never_goes_to_a_cloud_service(self):
  _x('INSERT INTO route_rules(scope,rules,updated) VALUES(?,?,?)','project:'+self.p,json.dumps(dict(data='no_cloud')),1); route_rules._cache.clear(); self.addCleanup(route_rules._cache.clear); self.assertIn('never goes to a cloud service',store.new_packages_get(self.p)['why_not']); store.deps_set(self.p,dict(on=True,check='manual')); self.assertEqual(store.new_packages_get(self.p)['why_not'],'')
 def test_other_kinds_are_said(self):
  save(self.p,{'a':'a'}); self.on(); ch=self.propose({'Cargo.toml':'[dependencies]\nserde = "1.0"\n','Cargo.lock':'x','package-lock.json':'{'}); self.tick(); v=self.look(ch); self.assertIn('1 new or raised Rust package was not looked at: only npm and PyPI are.',v['notes']); self.assertTrue([n for n in v['notes'] if 'Cargo.lock' in n]); self.assertIn('package-lock.json',self.says(v)); self.assertEqual(v['state'],'held')

class NewPackagesBoardTests(_Lists):
 def task(self,change):
  id='bt_'+secrets.token_hex(6); h='ph_'+secrets.token_hex(6); now=time.time()
  _x('INSERT INTO board_tasks(id,kind,project,product,title,status,handoff,created,updated) VALUES(?,?,?,?,?,?,?,?,?)',id,'task',self.p,'','Add a package','underway',h,now,now)
  _x("INSERT INTO prompt_handoffs(id,from_device,from_pc,to_device,prompt,agent,created,status,claimed_by,claimed,finished,reply,project,worker_proposal) VALUES(?,'web','',?,'x','',?,'answered',?,?,?,'ok',?,?)",h,self.key,now,self.key,now,now,self.p,change[7:])
  for q,a in (('DELETE FROM prompt_handoffs WHERE id=?',h),('DELETE FROM board_events WHERE task=?',id),('DELETE FROM board_tasks WHERE id=?',id)): self.addCleanup(_x,q,a)
  return id
 def test_the_board_does_not_merge_it_by_itself(self):
  save(self.p,{'package.json':self.pkg()}); self.on(); ch=self.propose({'package.json':self.pkg(young='0.1.0')}); id=self.task(ch); t=dict(project=self.p,worker_proposal=ch[7:])
  def hold():
   with store.connect() as c: return np._merge_hold(c,t,time.time())
  self.assertEqual(hold(),'its packages are being looked at'); self.tick(); self.assertEqual(hold(),'new packages wait for your yes'); v=store.board_task_get('web',id)['packages']; self.assertEqual((v['state'],v['change']),('held',ch))
  with store.connect() as c: lines=np.np_review_lines(c,c.execute('SELECT * FROM board_tasks WHERE id=?',(id,)).fetchone())
  self.assertIn('- young was first published 2 days ago',lines); from hubstore import board; self.assertIn(np._merge_hold,board.MERGE_HOLDS)
  with unittest.mock.patch.object(np,'np_mode',side_effect=RuntimeError('odd')): self.assertEqual(hold(),'its packages could not be looked at')
  np.np_yes(self.p,v['id'],'You (portal)'); self.assertEqual(hold(),''); self.assertEqual(board._merge(ch[7:],id),1); self.assertEqual(self.rev(),2)

class NewPackagesSwitchTests(_Lists):
 def test_the_switch_is_a_check_before_going_live(self):
  g=store.new_packages_get(self.p); self.assertEqual((g['on'],g['mode'],g['days'],g['own']),(False,'hold',3,False)); store.live_checks_set(self.p,dict(checks=[dict(kind='no_secrets',name='Keys')])); g=store.new_packages_set(self.p,True,'say',7); self.assertEqual((g['on'],g['mode'],g['days']),(True,'say',7))
  checks=store.live_checks_get(self.p)['settings']['checks']; self.assertEqual([x['kind'] for x in checks],['no_secrets','new_packages']); id=checks[1]['id']; store.new_packages_set(self.p,True,'hold',2); self.assertEqual(store.live_checks_get(self.p)['settings']['checks'][1]['id'],id); g=store.new_packages_set(self.p,False,'hold',3); self.assertEqual((g['on'],[x['kind'] for x in store.live_checks_get(self.p)['settings']['checks']]),(False,['no_secrets']))
  for bad in ((True,'refuse',3),(True,'hold',0),(True,'hold',91),(True,'hold',True),('yes','hold',3)):
   with self.assertRaises(ValueError): store.new_packages_set(self.p,*bad)
  for bad in (dict(on_fail='refuse'),dict(days=0)):
   with self.assertRaises(ValueError): store.live_checks_set(self.p,dict(checks=[dict(kind='new_packages',name='x',**bad)]))
  with self.assertRaises(ValueError): store.live_checks_set(self.p,dict(checks=[dict(kind='no_secrets',name='x',on_fail='say')]))
 def test_every_project_with_dependency_checks(self):
  q=store.create_project('Second '+self.t)['id']; self.addCleanup(lambda:(_x('DELETE FROM live_checks WHERE project=?',q),_x('DELETE FROM dep_projects WHERE project=?',q),_x('DELETE FROM np_base WHERE project=?',q))); store.deps_set(self.p,dict(on=True,check='manual'))
  n=store.new_packages_get(self.p)['others']; self.assertGreaterEqual(n,1); self.assertEqual(store.new_packages_everywhere('say',5)['switched_on'],n); g=store.new_packages_get(self.p); self.assertEqual((g['on'],g['days'],g['others']),(True,5,0)); self.assertFalse(store.new_packages_get(q)['on'])
  for (p,) in _x("SELECT project FROM live_checks WHERE settings LIKE '%new_packages%'"): store.new_packages_set(p,False,'hold',3)
 def test_for_every_project_the_stricter_one_counts(self):
  self.on('say',2); store.live_checks_hub_set(dict(checks=[dict(kind='new_packages',name='New packages',days=10)])); g=store.new_packages_get(self.p); self.assertEqual((g['mode'],g['days'],g['every']),('hold',10,True)); store.live_checks_hub_set(dict(checks=[]))
 def test_switched_off_the_waiting_goes_on(self):
  save(self.p,{'package.json':self.pkg()}); self.on(); ch=self.propose({'package.json':self.pkg(young='0.1.0')}); self.tick(); store.new_packages_set(self.p,False,'hold',3); store.approval_approve(ch)
  self.on(); save(self.p,{'x':'x'}); store.live_checks_tick(); self.assertEqual(store.live_checks_get(self.p)['latest_state'],'passed','switched on again: what is there counts as known')
 def test_it_goes_with_the_project(self):
  save(self.p,{'package.json':self.pkg()}); self.on(); ch=self.propose({'package.json':self.pkg(young='0.1.0')}); self.tick(); store.approval_approve(ch); x=json.dumps(store.project_export(self.p))[:10**7]; self.assertIn('new_packages_said_yes_to',x)
  _x("DELETE FROM homes WHERE project=?",self.p); store.project_delete(self.p,confirm=self.p) if 'confirm' in store.project_delete.__code__.co_varnames else store.project_delete(self.p)
  for t in ('np_looks','np_fine','np_base'): self.assertEqual(_x(f'SELECT * FROM {t} WHERE project=?',self.p),[],t)

class NewPackagesRightsTests(AdminBase):
 def setUp(self): _people_gone(self); super().setUp()
 def test_who_may(self):
  aud,_=self.make_admin('np-aud-'+self.t,'auditor'); sec,_=self.make_admin('np-sec-'+self.t,'security'); own,_=self.make_admin('np-own-'+self.t,'owner'); plain=self.session('np-pla-'+self.t); p=dict(project_id=self.p)
  want=dict(new_packages_get=(p,(200,200,200,400)),new_packages_set=(dict(p,on=False,mode='hold',days=3),(403,200,200,400)),new_packages_yes=(dict(p,look='npl_x'),(403,400,400,400)),new_packages_forget=(dict(p,ecosystem='npm',name='x'),(403,400,400,400)),
   new_packages_names_set=(dict(kind='fine',names=[]),(403,403,200,400)),new_packages_everywhere=(dict(mode='bad'),(403,403,None,400)))
  for op,(args,codes) in want.items():
   for (who,t),code in zip((('aud',aud),('sec',sec),('own',own),('plain',plain)),codes):
    if code: self.assertEqual(self.me(t,op,**args).status_code,code,(op,who))
   self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE)

class NewPackagesPageTests(unittest.TestCase):
 @unittest.skipUnless(shutil.which('node'),'node is not here')
 def test_the_page(self):
  r=subprocess.run(['node',str(Path(__file__).resolve().parent.parent/'portal_tests'/'new_packages_test.js')],capture_output=True,text=True,timeout=60); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
 def test_the_words(self):
  root=Path(__file__).resolve().parent.parent
  for f in ('static/js/new-packages.js','docs/new-packages.md','hubstore/new_packages.py'):
   text=(root/f).read_text()
   for bad in ('typosquat','supply chain','telemetry','allowlist',chr(0x2014)): self.assertNotIn(bad,text,(f,bad))
