"""A running preview opened on another device (hub 1.246.0, client aihub-1.94.0; hubstore/preview_open.py, hubweb/preview_relay.py, hubweb/preview_web.py,
hubweb/preview_ops.py, client/aihubclient/preview_line.py, docs/open-previews.md). A real local server, the real client as a program, a stand-in for
docker that names the ports of a small stand-in app with scripts, forms, cookies and root addresses."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import http.client, http.server, re, shutil, signal, socket, subprocess, urllib.parse
import store, server
from hubstore import data_rules, preview_open as po, previews
from hubweb import portal_login as portal, preview_relay as relay, preview_web as web
from hub_tests.board_cases import _Base, _task
from hub_tests.admins_cases import AdminBase
__all__=['PreviewOpenTests','PreviewOpenLimitsTests','PreviewOpenPeopleTests','PreviewOpenRulesTests','PreviewOpenScriptTests']
STACKS=dict(docker=True,allowed=True,stacks=[])
HOME='''<!doctype html><html><head><title>App</title><link rel="stylesheet" href="/static/app.css"><script src="/static/app.js"></script></head>
<body style="background:url(/static/bg.png)"><a href="/about">About</a><img srcset="/static/a.png 1x, /static/b.png 2x" src='/static/a.png'><form action="/save" method=post><input name=q></form>
<a href="//elsewhere.test/x">Out</a><a href="http://127.0.0.1:%d/abs">Abs</a></body></html>'''

class App(http.server.BaseHTTPRequestHandler):
 """The stand-in app of a preview."""
 protocol_version='HTTP/1.1'
 def log_message(self,*a): pass
 def out(self,body=b'',status=200,kind='text/html; charset=utf-8',**more):
  body=body.encode() if isinstance(body,str) else body
  self.send_response(status); self.send_header('Content-Type',kind)
  for k,v in more.items():
   for x in v if isinstance(v,list) else [v]: self.send_header(k.replace('_','-'),x)
  self.send_header('Content-Length',str(len(body))); self.end_headers()
  if self.command!='HEAD': self.wfile.write(body)
 def do_GET(self):
  self.server.seen.append((self.command,self.path,dict(self.headers))); p=self.path.split('?')[0]
  if p=='/': return self.out(HOME%self.server.server_address[1])
  if p=='/static/app.js': return self.out('import x from "/static/x.js"; fetch("/api/items")',kind='text/javascript')
  if p=='/static/app.css': return self.out('@import "/static/more.css"; body{background:url("/static/bg.png")}',kind='text/css')
  if p.startswith('/file/'): return self.out(('// '+p+'\n')*400,kind='text/javascript')
  if p=='/login': return self.out('in',Set_Cookie=['sid=s3cret; HttpOnly; Path=/','theme=dark; Path=/','__Secure-aihub_session=evil; Domain=hub.test; Path=/'])
  if p=='/me': return self.out(self.headers.get('Cookie') or 'nobody',kind='text/plain')
  if p=='/go': return self.out(status=302,Location='/me?x=1')
  if p=='/out': return self.out(status=302,Location='https://elsewhere.test/')
  if p=='/bad': return self.out('x',X_Accel_Redirect='/secret',Clear_Site_Data='"cookies"',Alt_Svc='h3=":443"',NEL='{}',Content_Security_Policy='sandbox allow-same-origin',Service_Worker_Allowed='/',
   Access_Control_Allow_Origin='*',Refresh='0;url=https://elsewhere.test',WWW_Authenticate='Basic',X_Total_Count='7')
  if p=='/big': return self.out(os.urandom(3<<20),kind='application/octet-stream')
  if p=='/huge':
   self.send_response(200); self.send_header('Content-Type','application/octet-stream'); self.send_header('Content-Length',str(26<<20)); self.end_headers(); return
  if p=='/events':
   self.send_response(200); self.send_header('Content-Type','text/event-stream'); self.send_header('Connection','close'); self.end_headers(); self.close_connection=True
   try:
    for n in range(600): self.wfile.write(f'data: {n}\n\n'.encode()); self.wfile.flush(); time.sleep(0.2)
   except OSError: self.server.ended.append(1)
   return
  return self.out('not here',404)
 do_HEAD=do_GET
 def do_POST(self):
  body=self.rfile.read(int(self.headers.get('Content-Length') or 0)); self.server.seen.append((self.command,self.path,dict(self.headers)))
  return self.out('saved '+body.decode()) if self.path=='/save' else self.out(body,kind='application/octet-stream')

def serving(case):
 """This hub over real HTTP as behind the shipped proxies: /ai/remote/X is /api/X, /ai/X is /X. Returns its port."""
 import uvicorn
 async def front(scope,receive,send):
  p=scope.get('path','')
  if scope['type'] in ('http','websocket') and p.startswith('/ai/'):
   raw=(scope.get('raw_path') or p.encode()).split(b'?')[0]; p,raw=('/api/'+p[11:],b'/api/'+raw[11:]) if p.startswith('/ai/remote/') else (p[3:],raw[3:]); scope=dict(scope,path=p,raw_path=raw)
  await server.app(scope,receive,send)
 uv=uvicorn.Server(uvicorn.Config(front,host='127.0.0.1',port=0,log_level='error',lifespan='off')); th=threading.Thread(target=uv.run,daemon=True); th.start()
 case.addCleanup(th.join,10); case.addCleanup(setattr,uv,'force_exit',True); case.addCleanup(setattr,uv,'should_exit',True)
 while not (uv.started and uv.servers and uv.servers[0].sockets): time.sleep(0.02)
 return uv.servers[0].sockets[0].getsockname()[1]
def ask(port,method,path,headers=None,body=None,timeout=60):
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=timeout)
 try: c.request(method,path,body,headers or {}); r=c.getresponse(); return r.status,r.headers,r.read()
 finally: c.close()
def clear():
 with store.connect() as c:
  for t in ('preview_openings','preview_open_projects','board_previews'): c.execute(f'DELETE FROM {t}')
  c.execute('DELETE FROM meta WHERE key=?',(po.PO_META,))
 po._HOST[0]=None; relay.forget(); po._CALLED.clear()

class _Preview:
 """A board task whose change runs as a preview on this test's own computer."""
 def app(self):
  a=http.server.ThreadingHTTPServer(('127.0.0.1',0),App); a.daemon_threads=True; a.seen=[]; a.ended=[]; threading.Thread(target=a.serve_forever,daemon=True).start(); self.addCleanup(a.server_close); self.addCleanup(a.shutdown); return a
 def running(self,port):
  """The preview's row of board_previews, set up and started as its computer says."""
  store.board_agent_set(self.w1,'worker','opencode'); store.board_settings_set(review='off',any_agent=False,merge_reviewed=False)
  self.p=store.create_project('Shown '+self.t)['id']; save(self.p,{'app.py':'print(1)\n','deploy/compose.yaml':'services: {}\n'},'start')
  self.key=store.tokens_create('Preview box '+self.t); self.box=self.key['id']; store.deploy_found_report(self.box,STACKS); self.addCleanup(self.drop)
  self.task=store.board_task_add('Change the app',project_id=self.p,kind='task')['id']; store.board_tick(); h,*_=_task(self.w1); store.prompt_handoff_claim(self.w1,h)
  self.prop=store.propose_change(project_id=self.p,base_revision=1,title='Work',edits=[{'path':'app.py','content':'print(2)\n'}],auth=self.w1,worker_handoff=h)
  pv=store.board_preview_start(self.task,hours=4)
  for t in store.tasks_claim(self.box): store.tasks_report(self.box,t['id'],'done',f'Revision 1 is live\nPreview at http://127.0.0.1:{port} (web)' if t['kind']=='sync' else 'Ready')
  previews.pv_sweep(); return store.board_preview_get(pv['id'])
 def drop(self):
  clear()
  with store.connect() as c: c.execute('DELETE FROM deploy_found WHERE device=?',(self.box,))
  store.tokens_revoke(self.box)
 def rpc(self,op,headers=None,_code=200,**args):
  s,_,d=ask(self.port,'POST','/ai/api/rpc',{'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':store.ORIGIN,'Content-Type':'application/json',**(headers or {})},json.dumps(dict(op=op,args=args)))
  d=json.loads(d); self.assertEqual(s,_code,d); return d
 def client(self,pv,app_port,on=True):
  """The real client as a program, on a computer whose docker names the stand-in app's port for this preview's stack."""
  tmp=Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree,tmp,True); home=tmp/'home'; conf=home/'.config'/'ai-hub'; conf.mkdir(parents=True); (tmp/'bin').mkdir(); root=tmp/'preview'; (root/'.aihub').mkdir(parents=True)
  (root/'.aihub'/'docker-preview.json').write_text('{"services":{}}'); self.dockerfile=tmp/'port'; self.dockerfile.write_text(str(app_port))
  (tmp/'bin'/'docker').write_text(f'''#!{sys.executable}
import json,sys
port=int(open({str(self.dockerfile)!r}).read())
if 'ps' in sys.argv and '-p' in sys.argv and sys.argv[sys.argv.index('-p')+1]=={pv['stack']!r} and port: print(json.dumps(dict(Service='web',Publishers=[dict(URL='127.0.0.1',PublishedPort=port)])))
'''); (tmp/'bin'/'docker').chmod(0o755)
  (conf/'config.json').write_text(json.dumps(dict(url=f'http://127.0.0.1:{self.port}/ai',token=self.key['token'])))
  (conf/'agent.json').write_text(json.dumps(dict(projects={pv['preview']:dict(dir=str(root),docker_stack=dict(stack=pv['stack'],mode='new',preview=True))},deploys=dict(docker=True,previews=on),alerts=dict(mode='off'))))
  env={k:v for k,v in os.environ.items() if not k.startswith(('AIHUB','CLAUDE','CODEX','DISPLAY','DBUS','XDG'))}; env.update(HOME=str(home),PATH=f"{tmp/'bin'}:/usr/bin:/bin",AIHUB_CONFIG=str(conf/'config.json'),PYTHONDONTWRITEBYTECODE='1')
  self.conf=conf; log=open(tmp/'log','w+'); self.log=tmp/'log'
  run=subprocess.Popen([sys.executable,str(ROOT/'client'/'aihub.py'),'--config',str(conf/'config.json'),'agent','--interval','5'],cwd=str(home),env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
  def stop():
   try: os.killpg(run.pid,signal.SIGTERM)
   except ProcessLookupError: pass
   run.wait(20); log.close()
  self.addCleanup(stop); return run
 def until(self,what,seconds=60):
  end=time.time()+seconds
  while time.time()<end:
   got=what()
   if got: return got
   time.sleep(0.1)
  self.fail('waited in vain\n'+(self.log.read_text()[-3000:] if getattr(self,'log',None) else ''))

@unittest.skipIf(sys.platform=='win32','the stand-in docker is a script')
class PreviewOpenTests(_Preview,_Base):
 def test_from_the_press_to_the_page_and_to_the_end(self):
  app=self.app(); self.port=serving(self); pv=self.running(app.server_address[1])
  self.assertEqual(self.rpc('board_preview_page',id=pv['id'])['allowed'],'off')   # off as shipped
  self.assertIn('turns it on in Settings',self.rpc('board_preview_open',id=pv['id'],_code=400)['error'])
  self.rpc('preview_open_set',on=True); self.client(pv,app.server_address[1])
  v=self.until(lambda: (lambda x: x if x['computer']['ready'] else None)(self.rpc('board_preview_page',id=pv['id']))); self.assertEqual((v['services'],v['opening'],v['longest'],v['default'],v['allowed']),(['web'],None,8,1,''))
  o=self.rpc('board_preview_open',id=pv['id'])['opening']; self.assertTrue(3500<o['left_seconds']<=3600,o); self.assertEqual(o['by'],'the hub account')
  got=self.rpc('board_preview_enter',opening=o['id']); at=got['url']; self.assertRegex(at,r'^/ai/oauth/preview/[A-Za-z0-9_-]{43}/$'); base=at.rstrip('/'); token=base.rsplit('/',1)[1]
  frame={'Sec-Fetch-Dest':'iframe','Accept':'text/html','Cookie':f'{portal.COOKIE}=the-persons-own','Authorization':'Bearer web-secret','Referer':'https://hub.test/ai/static/preview.html','X-Real-IP':'203.0.113.9'}
  s,h,page=ask(self.port,'GET',at,frame); page=page.decode(); self.assertEqual(s,200,page)
  # root addresses lie under the preview now; other sites are left alone
  for x in (f'href="{base}/static/app.css"',f'<script src="{base}/static/app.js">',f'url({base}/static/bg.png)',f'href="{base}/about"',f'srcset="{base}/static/a.png 1x, {base}/static/b.png 2x"',f"src='{base}/static/a.png'",f'action="{base}/save"','href="//elsewhere.test/x"',f'href="{base}/abs"'): self.assertIn(x,page)
  self.assertIn(f'<head><script src="{base}/~aihub/shim.js"',page); s,_,js=ask(self.port,'GET',base+'/~aihub/shim.js'); self.assertEqual((s,js),(200,(ROOT/'static'/'preview-shim.js').read_bytes()))
  # what the app was told: its own address, nothing of the hub's or the person's
  seen=app.seen[-1][2]; self.assertEqual(seen['Host'],f'127.0.0.1:{app.server_address[1]}')
  for x in ('Cookie','Authorization','Referer','X-Real-IP','X-Forwarded-For'): self.assertNotIn(x,seen)
  self.assertNotIn(token,json.dumps(seen))
  # scripts and styles
  self.assertIn(f'import x from "{base}/static/x.js"',ask(self.port,'GET',base+'/static/app.js')[2].decode()); css=ask(self.port,'GET',base+'/static/app.css')[2].decode(); self.assertIn(f'@import "{base}/static/more.css"',css); self.assertIn(f'url("{base}/static/bg.png")',css)
  # a form and a call of the sandboxed page: Origin null, answered for it alone
  s,h,d=ask(self.port,'POST',base+'/save',{'Origin':'null','Content-Type':'application/x-www-form-urlencoded','Sec-Fetch-Dest':'iframe'},'q=1'); self.assertEqual((s,h['Access-Control-Allow-Origin']),(200,'null')); self.assertIn(b'saved q=1',d)
  self.assertEqual(app.seen[-1][2]['Origin'],f'http://127.0.0.1:{app.server_address[1]}'); self.assertIsNone(ask(self.port,'GET',base+'/me',{'Origin':'https://elsewhere.test'})[1]['Access-Control-Allow-Origin'])
  s,h,_=ask(self.port,'OPTIONS',base+'/api/x',{'Origin':'null','Access-Control-Request-Method':'PUT','Access-Control-Request-Headers':'content-type,x-csrf-token'}); self.assertEqual((s,h['Access-Control-Allow-Headers']),(204,'content-type,x-csrf-token'))
  # the app's cookies: kept for this opening in memory, never set in the browser, and never the hub's
  s,h,_=ask(self.port,'GET',base+'/login'); self.assertIsNone(h['Set-Cookie']); sent=ask(self.port,'GET',base+'/me')[2].decode(); self.assertIn('sid=s3cret',sent); self.assertIn('theme=dark',sent)
  self.assertIn('data-cookies="theme=dark',ask(self.port,'GET',at,frame)[2].decode().replace('__Secure-aihub_session=evil; ',''))
  ask(self.port,'GET',base+'/me',{'X-Preview-Authorization':'Bearer j.w.t'}); self.assertEqual(app.seen[-1][2]['Authorization'],'Bearer j.w.t'); ask(self.port,'GET',base+'/me',{'X-Preview-Authorization':'Bearer web-secret'}); self.assertNotIn('Authorization',app.seen[-1][2])
  # redirects stay inside, or are not followed
  self.assertEqual(ask(self.port,'GET',base+'/go')[1]['Location'],base+'/me?x=1'); s,h,d=ask(self.port,'GET',base+'/out',frame); self.assertEqual((s,h['Location']),(502,None)); self.assertIn(b'not followed',d)
  # large, too large, and a HEAD
  self.assertEqual(len(ask(self.port,'GET',base+'/big')[2]),3<<20); self.assertEqual(ask(self.port,'GET',base+'/huge')[0],413); self.assertEqual(ask(self.port,'HEAD',base+'/')[0],200)
  self.assertEqual(ask(self.port,'POST',base+'/echo',{},b'x'*(11<<20))[0],413); self.assertEqual(ask(self.port,'POST',base+'/echo',{},bytes(range(256))*4000)[2],bytes(range(256))*4000)
  # forty files at once, over connections of their own
  start=time.monotonic()
  with concurrent.futures.ThreadPoolExecutor(12) as pool: got=list(pool.map(lambda n: ask(self.port,'GET',f'{base}/file/{n}?v={n}'),range(40)))
  took=time.monotonic()-start; self.assertEqual({s for s,_,_ in got},{200}); self.assertIn(b'// /file/39',got[39][2]); self.assertLess(took,20); print(f'[40 files in {took:.2f} s]',end=' ',flush=True)
  # an event stream comes piece by piece and ends when the preview is closed
  c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=60); c.request('GET',base+'/events',headers={'Origin':'null'}); r=c.getresponse(); self.assertEqual((r.status,r.headers['X-Accel-Buffering']),(200,'no')); self.assertIn(b'data: 0',r.read1(100))
  # a WebSocket is said, not tried
  self.assertEqual(ask(self.port,'GET',base+'/ws',{'Sec-WebSocket-Key':'x','Sec-WebSocket-Version':'13'})[0],501); self.assertTrue(self.rpc('board_preview_page',id=pv['id'])['opening']['live'])
  # opened by itself, the address leads to the hub's page, where one signs in
  s,h,_=ask(self.port,'GET',at,dict(frame,**{'Sec-Fetch-Dest':'document'})); self.assertEqual((s,h['Location']),(303,f"/ai/static/preview.html#{pv['id']}"))
  # the app stops: said in its place; the container comes back on another port: found by its name
  self.dockerfile.write_text('0'); app.shutdown(); app.server_close(); self.until(lambda: ask(self.port,'GET',at,frame)[0]==502); self.assertIn(b'The app has stopped',ask(self.port,'GET',at,frame)[2])
  other=self.app(); self.dockerfile.write_text(str(other.server_address[1])); self.until(lambda: ask(self.port,'GET',at,frame)[0]==200)
  # closed: at once, everywhere
  self.assertEqual([x['by'] for x in self.rpc('board_preview_openings',task=self.task)['open']],['the hub account']); self.rpc('board_preview_close',opening=o['id']); s,h,d=ask(self.port,'GET',at,frame); self.assertEqual(s,404); self.assertIn(b'This preview is closed',d); self.assertIn('sandbox',h['Content-Security-Policy'])
  self.until(lambda: r.read1(65536)==b'',30); c.close(); self.assertIn('Closed by you',self.rpc('board_preview_page',id=pv['id'])['last']['why'])
  self.assertIn('No such',self.rpc('board_preview_enter',opening='po_0',_code=400)['error']); self.assertIn('Open the preview again',self.rpc('board_preview_enter',opening=o['id'],_code=400)['error'])
  tries=lambda: [e['outcome'] for e in store.audit_trail_list(op='preview_address',limit=50)['entries']]; self.assertEqual(tries(),[]); self.assertEqual(ask(self.port,'GET','/ai/oauth/preview/wrong/',frame)[0],404); self.until(tries); self.assertEqual(tries(),['refused'])   # a page left open is no wrong guess
  # its owner's switch on that computer
  conf=json.loads((self.conf/'agent.json').read_text()); conf['deploys']['previews']=False; (self.conf/'agent.json').write_text(json.dumps(conf)); o=self.rpc('board_preview_open',id=pv['id'])['opening']; at=self.rpc('board_preview_enter',opening=o['id'])['url']
  s,_,d=ask(self.port,'GET',at,frame); self.assertEqual(s,503); self.assertRegex(d,b'Turned off on that computer|does not answer')
  trail=[(e['op'],e['outcome']) for e in store.audit_trail_list(limit=200)['entries']]; self.assertIn(('board_preview_open','ok'),trail); self.assertIn(('board_preview_close','ok'),trail); self.assertNotIn(token,json.dumps(store.audit_trail_list(limit=200)))
 def test_an_address_of_its_own(self):
  app=self.app(); self.port=serving(self); pv=self.running(app.server_address[1]); self.rpc('preview_open_set',on=True,host='*.previews.example.net')
  self.client(pv,app.server_address[1]); self.until(lambda: self.rpc('board_preview_page',id=pv['id'])['computer']['ready'])
  o=self.rpc('board_preview_open',id=pv['id'],hours=2)['opening']; got=self.rpc('board_preview_enter',opening=o['id']); u=urllib.parse.urlsplit(got['url']); self.assertTrue(got['own']); self.assertEqual((u.scheme,u.hostname),('https','p'+o['id'][3:]+'.previews.example.net'))
  s,h,_=ask(self.port,'GET',u.path+'?'+u.query,{'Host':u.netloc}); self.assertEqual((s,h['Location']),(303,'/')); cookie=h['Set-Cookie']; self.assertRegex(cookie,r'(?i)^__Host-aihub_preview=\S+; HttpOnly; Path=/; SameSite=lax; Secure$'); mine={'Host':u.netloc,'Cookie':cookie.split(';')[0]}
  self.assertEqual(ask(self.port,'GET',u.path+'?'+u.query,{'Host':u.netloc})[0],404)   # the way in works once
  s,h,d=ask(self.port,'GET','/',mine); self.assertEqual(s,200); self.assertIn(b'href="/static/app.css"',d); self.assertNotIn(b'shim.js',d); self.assertIn("connect-src 'self'",h['Content-Security-Policy']); self.assertIn("form-action 'self'",h['Content-Security-Policy'])
  got=ask(self.port,'GET','/login',mine)[1].get_all('Set-Cookie'); self.assertEqual(got,['sid=s3cret; HttpOnly; Path=/','theme=dark; Path=/'])   # its own cookies are its own; the hub's name and other domains are not
  self.assertEqual(ask(self.port,'GET','/me',dict(mine,Cookie=mine['Cookie']+'; sid=1'))[2],b'sid=1')
  self.assertEqual(ask(self.port,'GET','/sw.js',dict(mine,**{'Service-Worker':'script'}))[0],502)   # nothing stays behind
  self.assertEqual(ask(self.port,'GET','/',{'Host':u.netloc})[0],404); self.assertEqual(ask(self.port,'GET','/',dict(mine,Host='pdeadbeef.previews.example.net'))[0],404)
  # nothing of the hub answers on that host, whoever asks
  for path in ('/healthz','/ai/api/rpc','/static/app.js2','/oauth/portal'):
   s,h,d=ask(self.port,'GET',path,{'Host':u.netloc,'Authorization':'Bearer web-secret'}); self.assertEqual(s,404); self.assertIn('X-Preview',h)
  self.rpc('preview_open_set',on=False); self.assertEqual(ask(self.port,'GET','/',mine)[0],404); self.assertIn('turned off',self.rpc('board_preview_page',id=pv['id'])['last']['why'])

class PreviewOpenLimitsTests(_Preview,_Base):
 """What a page written to do harm, a dropped connection or a change of the settings does to everyone else. The computer is played by hand here."""
 def up(self,**k):
  p=unittest.mock.patch.object(relay,'LOOK',0.1); p.start(); self.addCleanup(p.stop)   # the limits are looked at more often, so a test can wait for what happens rather than for time to pass
  self.port=serving(self); self.pv=self.running(4100); self.rpc('preview_open_set',on=True,**k); self.o=self.rpc('board_preview_open',id=self.pv['id'])['opening']; self.pc={'Authorization':'Bearer '+self.key['token'],'X-AIHub-Fingerprint':'b'*64}
  self.addCleanup(lambda: [relay.done(a) for a in list(relay.ASKS.values())]); return self.enter()
 def enter(self): return self.rpc('board_preview_enter',opening=self.o['id'])['url'].rstrip('/')
 def call(self,got='',who='program one'):
  """One waiting call of the computer, sent and not read."""
  line=relay._line(self.box); turn=line.turn; c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=60); c.request('POST','/ai/remote/preview-line/wait',json.dumps(dict(got=got,**(dict(who=who) if who else {}))),self.pc); self.until(lambda: line.turn>turn); return c
 def got(self,c): d=json.loads(c.getresponse().read()); c.close(); return d
 def say(self,a,body=b'hello',n=0,last=True,headers=(('content-type','text/plain'),),status=200): return json.loads(ask(self.port,'POST','/ai/remote/preview-line/answer/'+a['id'],self.pc,json.dumps(dict(n=n,last=last,**(dict(head=dict(status=status,headers=[list(x) for x in headers])) if n==0 else {}))).encode()+b'\n'+body)[2])
 def browser(self,*a,**k):
  out=[]; t=threading.Thread(target=lambda: out.append(ask(self.port,*a,**k)),daemon=True); t.start(); return lambda: (t.join(90),out[0])[1]
 def test_a_dropped_call_swallows_nothing(self):
  b=self.up(); self.call().close(); live=self.call(); page=self.browser('GET',b+'/a'); d=self.got(live); self.assertEqual([x['path'] for x in d['requests']],['/a'])   # the newer call gets it, not the one the network dropped
  self.assertEqual(self.say(d['requests'][0]),{'stop':False}); self.assertEqual(page()[2],b'hello')
  # an older call that still waits is told to rest, so that two programs with one key do not chase each other
  old=self.call(d['batch']); new=self.call(d['batch']); r=self.got(old); self.assertEqual((r['requests'],r['again']),([],5)); send=self.browser('POST',b+'/b',{},b'once'); lost=self.got(new); self.assertEqual(lost['requests'][0]['path'],'/b')
  # what went out and never arrived goes out again, once, with its body; what arrived does not
  again=self.got(self.call(d['batch'])); self.assertEqual([x['id'] for x in again['requests']],[lost['requests'][0]['id']]); self.assertEqual(again['requests'][0]['body'],'b25jZQ=='); self.say(again['requests'][0]); self.assertEqual(send()[0],200)
  more=self.browser('POST',b+'/c',{},b'x'); d=self.got(self.call(again['batch'])); c=self.call(d['batch']); other=self.browser('GET',b+'/d'); e=self.got(c); self.assertEqual([x['path'] for x in e['requests']],['/d'])
  # a program started anew has another word: the one before may have had them, so what changes something does not go out twice
  f=self.got(self.call('','started anew')); self.assertEqual([x['path'] for x in f['requests']],['/d']); self.say(f['requests'][0]); self.say(d['requests'][0]); self.assertEqual((more()[0],other()[0]),(200,200))
 def test_two_programs_with_one_key_do_nothing_twice(self):
  b=self.up(); had={}; here=lambda n: self.until(lambda: len(relay._line(self.box).waiting)==n)
  for who in ('A','B'): p=self.browser('GET',b+'/'+who); had[who]=self.got(self.call('',who)); self.say(had[who]['requests'][0]); p()
  for other,batch in (('B',had['B']['batch']),('',had['B']['batch'])):   # another one, and a client that names no word
   pay=self.browser('POST',b+'/pay',{},b'x'); here(1); see=self.browser('GET',b+'/see'); here(2); a=self.got(self.call(had['A']['batch'],'A')); self.assertEqual([x['path'] for x in a['requests']],['/pay','/see'])
   again=self.got(self.call(batch,other)); self.assertEqual([x['path'] for x in again['requests']],['/see']); [self.say(x) for x in a['requests']]; self.assertEqual((pay()[0],see()[0]),(200,200))
 def test_a_page_nobody_reads_is_let_go(self):
  """A page can ask for hundreds of answers and take none: they count, and hold up the computer rather than fill the hub, until they are broken off."""
  b=self.up(); page=relay.TOKENS[b.rsplit('/',1)[1]]; ss=[]; self.addCleanup(lambda: [s.close() for s in ss]); text=(b' src=/'*(1<<17))[:600<<10]; html_=(('content-type','text/html'),); before=relay._KEPT[0]
  def begin(path):
   s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,4096); s.connect(('127.0.0.1',self.port)); s.settimeout(30); s.sendall(f'GET {b}{path} HTTP/1.1\r\nHost: h\r\nConnection: close\r\n\r\n'.encode()); ss.append(s)
  def end(s):
   n=0
   try:
    while d:=s.recv(1<<20): n+=len(d); tail=d[-5:]
   except OSError: return n,b''
   return n,tail
  held=[]; real=web._pieces; p=unittest.mock.patch.object(web,'_pieces',lambda data: held.append(real(data)) or held[-1]); p.start(); self.addCleanup(p.stop)
  with unittest.mock.patch.multiple(relay,OPENING_ANSWERS=2<<20,GAP=1.5):
   for n in range(6): begin(f'/{n}')
   self.until(lambda: len(relay._line(self.box).waiting)==6); asks=[]; batch=''
   while len(asks)<6: d=self.got(self.call(batch)); batch=d['batch']; asks+=d['requests']
   said=[self.browser('POST','/ai/remote/preview-line/answer/'+a['id'],self.pc,json.dumps(dict(n=0,last=True,head=dict(status=200,headers=html_))).encode()+b'\n'+text) for a in asks]
   self.until(lambda: page.kept==3*len(text)); self.assertEqual(page.pending,6)   # three are here; the others wait at the computer, and all of them count
   got=[json.loads(x()[2])['stop'] for x in said]; self.assertEqual(sorted(got),[False]*3+[True]*3)
   with unittest.mock.patch.object(relay,'STALL',0.5): self.until(lambda: page.kept==0,30)
   self.assertEqual(relay._KEPT[0],before)
   whole=[end(s) for s,stop in zip(ss,got) if not stop]; self.assertTrue(all(t!=b'0\r\n\r\n' and n<5<<20 for n,t in whole),whole)   # broken, never short and whole
   for s in ss: s.close()
   with unittest.mock.patch.object(relay,'HEAD',0.2): self.until(lambda: not page.pending,60)
  # one that is read comes whole; one that is not ends with the preview
  begin('/read'); begin('/not'); asks=[]
  while len(asks)<2: d=self.got(self.call(batch)); batch=d['batch']; asks+=d['requests']
  for a in asks: self.assertEqual(self.say(a,text,headers=html_),{'stop':False})
  n,tail=end(ss[-2]); self.assertEqual(tail,b'0\r\n\r\n'); self.assertGreater(n,len(text)*8); self.until(lambda: page.kept==len(text)); self.rpc('preview_open_set',on=False); self.until(lambda: relay._KEPT[0]==before,15); self.assertNotEqual(end(ss[-1])[1],b'0\r\n\r\n')
  self.assertEqual((len(held),any(held)),(5,False))   # let go of at once, not when Python tidies up
 def test_a_computer_that_is_off_keeps_nothing_of_what_was_asked(self):
  b=self.up(); line=relay._line(self.box)
  with unittest.mock.patch.object(relay,'QUIET',0.5): pages=[self.browser('GET',f'{b}/{n}?'+'q'*8000) for n in range(3)]; self.assertEqual({p()[0] for p in pages},{503})
  self.assertEqual((len(line.waiting),relay.TOKENS[b.rsplit('/',1)[1]].pending),(0,0)); self.assertEqual(ask(self.port,'GET',b+'/?'+'q'*20000)[0],413)
 def test_a_computer_that_goes_quiet_is_no_slow_app(self):
  b=self.up()
  page=self.browser('GET',b+'/',{'Accept':'text/html'}); d=self.got(self.call()); wait=self.call(d['batch'])   # taken first: only then does the time run out
  with unittest.mock.patch.object(relay,'HEAD',0.2): s,h,t=page()
  self.assertEqual((s,h['X-Preview']),(504,'lost')); self.assertIn(b'The computer took this request',t); self.assertNotIn(b'app takes too long',t)
  page=self.browser('GET',b+'/',{'Accept':'text/html'}); d=self.got(wait); wait=self.call(d['batch']); self.say(d['requests'][0],b'<p>half',last=False,headers=(('content-type','text/html'),))
  with unittest.mock.patch.object(relay,'GAP',0.2): s,h,t=page()
  self.assertEqual((s,h['X-Preview']),(504,'lost')); wait.close()
 def test_uploads_take_room_before_they_are_read(self):
  b=self.up(); budget=server.BODIES; before=(relay._HELD[0],budget.used); ss=[]
  def begin(n=5<<20):
   s=socket.create_connection(('127.0.0.1',self.port)); s.sendall(f'POST {b}/save HTTP/1.1\r\nHost: h\r\nContent-Length: {n}\r\n\r\n'.encode()+b'x'*65536); ss.append(s); return s
  self.addCleanup(lambda: [s.close() for s in ss])
  with unittest.mock.patch.object(relay,'ROOM_WAIT',0.3):
   for _ in range(12): begin()
   page=relay.TOKENS[b.rsplit('/',1)[1]]; self.until(lambda: page.uploads==relay.UPLOADS); self.assertLessEqual(relay._HELD[0]-before[0],20<<20); self.assertEqual(budget.used,before[1])   # what has not come yet keeps no upload of the hub waiting
   self.until(lambda: not page.queued); self.assertEqual((page.uploads,relay._HELD[0]-before[0]),(4,20<<20)); self.assertIn(b'503',ss[11].recv(200)); self.assertEqual(ask(self.port,'POST',b+'/save',{},b'y'*70000)[0],503)
   # a form is small: it goes on beside them, this preview's own and any other's, even when the room of all is taken
   relay._HELD[0]+=relay.BODIES_MAX
   try: small=self.browser('POST',b+'/save',{},b'q=1'); d=self.got(self.call()); self.assertEqual([x['path'] for x in d['requests']],['/save']); self.say(d['requests'][0]); self.assertEqual(small()[0],200)
   finally: relay._HELD[0]-=relay.BODIES_MAX
   for s in ss: s.close()
   self.until(lambda: relay._HELD[0]==before[0])
   for _ in range(4): begin(10<<20)
   self.until(lambda: page.uploads==2 and not page.queued); self.assertEqual(relay._HELD[0]-before[0],20<<20)   # half of all: another preview's upload still finds room
  for s in ss: s.close()
  self.until(lambda: (page.uploads,relay._HELD[0],budget.used)==(0,*before))   # whatever became of it, the room is given back
  with unittest.mock.patch.object(relay,'UPLOAD_TIME',0.3): self.assertIn(b'408',begin().recv(200))   # and one that never ends is ended
  send=self.browser('POST',b+'/save',{},b'z'*(2<<20)); d=self.got(self.call()); self.until(lambda: budget.used==before[1]); self.assertGreater(relay._HELD[0],before[0]); self.assertEqual(len(d['requests'][0]['body']),4*(((2<<20)+2)//3)); self.say(d['requests'][0],last=False); self.until(lambda: relay._HELD[0]==before[0]); self.say(d['requests'][0],n=1); self.assertEqual(send()[0],200)
 def test_a_switch_ends_only_what_it_ends(self):
  b=self.up(); token=b.rsplit('/',1)[1]; page=relay.TOKENS[token]; relay.jar_set(page,'sid=1'); self.rpc('preview_open_set',longest=7); self.rpc('preview_open_set',on=True,host=''); self.assertIs(relay.TOKENS.get(token),page); self.assertTrue(page.jar)
  # nor do reloads on another device; and an address that was dropped can be told from one that works
  first=self.rpc('board_preview_enter',opening=self.o['id']); view=lambda: self.rpc('board_preview_page',id=self.pv['id'])
  for _ in range(9): self.enter()
  self.assertIn(token,relay.TOKENS); self.assertLess(view()['address'],first['address'])
  for _ in range(relay.TOKENS_MAX): self.enter()
  self.assertNotIn(token,relay.TOKENS); self.assertGreater(view()['address'],first['address']); at=self.enter()
  with store.connect() as c: c.execute('UPDATE preview_openings SET expires=? WHERE id=?',(time.time()+3*3600,self.o['id']))
  self.rpc('preview_open_set',longest=3); self.assertIn(at.rsplit('/',1)[1],relay.TOKENS); self.rpc('preview_open_set',longest=1); self.assertNotIn(at.rsplit('/',1)[1],relay.TOKENS); self.assertIsNone(view()['address'])
  self.o=self.rpc('board_preview_open',id=self.pv['id'])['opening']; at=self.enter(); self.rpc('preview_open_set',host='previews.example.net'); self.assertNotIn(at.rsplit('/',1)[1],relay.TOKENS)   # another kind of address
 def test_the_previews_host_is_theirs_however_it_is_written(self):
  self.up(host='previews.example.net:443'); self.assertEqual(self.rpc('preview_open_settings')['host'],'previews.example.net')
  for host in ('previews.example.net','x.previews.example.net.','X.Previews.Example.NET:443','x.previews.example.net.:443','previews.example.net:8443','a..previews.example.net','x.previews.example.net..'):
   for path in ('/healthz','/oauth/portal','/ai/api/rpc'): s,h,_=ask(self.port,'GET',path,{'Host':host,'Authorization':'Bearer web-secret'}); self.assertEqual((s,h['X-Preview']),(404,'closed'),(host,path))
  for host in ('hub.test','notpreviews.example.net','example.net','[::1]:80','127.0.0.1'): self.assertEqual(ask(self.port,'GET','/healthz',{'Host':host})[0],200,host)

class PreviewOpenPeopleTests(AdminBase):
 """A hub for several people: members of a ticked project, nobody else, and only for as long as they are."""
 def setUp(self):
  super().setUp(); clear(); self.addCleanup(clear)
  with store.connect() as c:
   for n,p in ((1,self.p),(2,self.q)):
    c.execute("INSERT INTO board_previews(id,task,project,preview,candidate,device,stack,created,expires,state) VALUES(?,?,?,?,'f',?,'s',?,?,'running')",(f'pv_{n}',f'bt_{n}',p,f'prev{n}','box',time.time(),time.time()+9999))
    c.execute("INSERT INTO tasks(id,project,target,kind,name,revision,status,created,created_by,result) VALUES(?,?,'box','sync','',1,'done',?,'t','Preview at http://127.0.0.1:4100 (web)')",(f'tpv_{n}_{self.t}',f'prev{n}',time.time()))
   c.execute("INSERT INTO tokens(id,label,hash,created) VALUES('box','Box',?,?)",('h'+self.t,time.time()))
  self.addCleanup(self.gone); p=unittest.mock.patch.object(previews,'pv_sweep',lambda *a: 0); p.start(); self.addCleanup(p.stop)
 def gone(self):
  with store.connect() as c: c.execute("DELETE FROM tokens WHERE id='box'"); c.execute("DELETE FROM tasks WHERE target='box'")
 def test_members_open_what_is_theirs_and_owners_see_it(self):
  sam,su=self.make_admin('sam-'+self.t,''); eve,eu=self.make_admin('eve-'+self.t,''); own,ou=self.make_admin('own-'+self.t,'owner'); aud,_=self.make_admin('aud-'+self.t,'auditor')
  with store.connect() as c: c.execute('DELETE FROM project_members WHERE user IN (?,?)',(su,eu)); c.execute('DELETE FROM sso_members WHERE user IN (?,?)',(su,eu))
  store.project_member_set(self.p,su,'viewer')
  me=lambda t,op,**a: self.me(t,op,**a)
  self.assertEqual(me(sam,'me_previews').json(),[]); self.admin('preview_open_set',on=True,longest=3); self.assertEqual(me(sam,'me_previews').json(),[])   # the hub's switch alone is not enough here
  self.assertIn('for this project',me(sam,'me_preview_open',id='pv_1').json()['error']); self.admin('preview_open_project_set',project_id=self.p,on=True)
  self.assertEqual([p['id'] for p in me(sam,'me_previews').json()],['pv_1']); self.assertEqual(me(sam,'me_preview_page',id='pv_2').status_code,400)   # another project's: as if it were not there
  self.assertIn('1 to 3 hours',me(sam,'me_preview_open',id='pv_1',hours=4).json()['error']); r=me(sam,'me_preview_open',id='pv_1',hours=3); self.assertEqual(r.status_code,200,r.text); o=r.json()['opening']
  self.assertEqual(me(eve,'me_previews').json(),[]); self.assertEqual(me(eve,'me_preview_open',id='pv_1').status_code,400)
  for op,a in (('me_preview_enter',dict(opening=o['id'])),('me_preview_close',dict(opening=o['id']))): self.assertEqual(me(own if op.endswith('enter') else eve,op,**a).status_code,400)
  url=me(sam,'me_preview_enter',opening=o['id']).json()['url']; self.assertTrue(url.startswith('/ai/oauth/preview/'))
  self.assertEqual(me(sam,'board_preview_page',id='pv_1').status_code,400); self.assertEqual(me(aud,'preview_open_set',on=False).status_code,403); self.assertEqual(me(aud,'board_preview_open',id='pv_1').status_code,403)
  g=me(own,'preview_open_settings').json(); [row]=g['open']; self.assertEqual((row['person'],row['project'],g['several']),(su,self.p,True)); self.assertEqual(me(own,'board_preview_page',id='pv_1').json()['others'][0]['by'],row['by'])
  told=store.audit_trail_list(op='me_preview_open',limit=100)['entries']; from hubweb import audit_web; self.assertTrue(any(e['user']==su and e['outcome']=='ok' for e in told),(su,told[:5],audit_web.FAILED))   # by its name: a busy worker writes a hundred others meanwhile
  token=url.rstrip('/').rsplit('/',1)[1]; page=relay.TOKENS[token]; self.assertEqual(po.po_check(o['id'])[1],'')
  store.person_set(su,disabled=True); self.assertIn('no longer see',po.po_check(o['id'])[1]); store.person_set(su,disabled=False); self.assertEqual(po.po_check(o['id'])[1],'')
  self.admin('preview_open_project_set',project_id=self.p,on=False); self.assertNotIn(token,relay.TOKENS); self.assertTrue(page.why); self.assertIn('turned off',po.po_check(o['id'])[1])
  self.assertIn('preview_openings' if False else 'previews_opened',json.dumps(store.person_export(su))); self.assertIn('previews_opened',json.dumps(store.project_export(self.p)))
 def test_a_paused_sign_in_ends_what_it_opened(self):
  sam,su=self.make_admin('sam-'+self.t,''); store.project_member_set(self.p,su,'viewer'); self.admin('preview_open_set',on=True); self.admin('preview_open_project_set',project_id=self.p,on=True)
  o=self.me(sam,'me_preview_open',id='pv_1').json()['opening']; self.assertEqual(po.po_check(o['id'])[1],''); key=self.ps(su)
  self.admin('guardrail_key_set',id=key,settings={'paused':True}); self.assertIn('paused',po.po_check(o['id'])[1]); self.admin('guardrail_key_set',id=key,settings={'paused':None}); self.assertEqual(po.po_check(o['id'])[1],'')
  self.admin('agents_stop',mode='pause'); self.assertIn('paused',po.po_check(o['id'])[1]); self.admin('agents_resume'); self.admin('tokens_revoke',id=key); self.assertIn('paused',po.po_check(o['id'])[1])
 def test_ends_by_itself_and_is_forgotten(self):
  store.preview_open_set(on=True); store.preview_open_project_set(self.p,True); o=store.preview_open('','pv_1',1)['opening']; now=time.time()
  with store.connect() as c: c.execute('UPDATE preview_openings SET expires=? WHERE id=?',(now-1,o['id']))
  self.assertEqual(po.po_check(o['id'])[1],'Its time was up'); self.assertEqual(po.po_sweep(),1); self.assertEqual(po.po_sweep(),0); o=store.preview_open('','pv_1',8)['opening']
  with store.connect() as c: c.execute("UPDATE board_previews SET state='stopping' WHERE id='pv_1'")
  self.assertEqual(po.po_check(o['id'])[1],'The preview was taken down'); po.po_sweep(now+20); po.po_sweep(now+8*86400)
  with store.connect() as c: self.assertEqual(c.execute('SELECT count(*) FROM preview_openings').fetchone()[0],0)
  with store.connect() as c: c.execute("UPDATE board_previews SET state='running' WHERE id='pv_1'")
  store.preview_open('','pv_1',1); store.project_delete(self.p,self.p)
  with store.connect() as c: self.assertEqual([c.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in ('preview_openings','preview_open_projects')],[0,0])
 def test_the_line_is_the_computers_own(self):
  for h in ({'Authorization':'Bearer web-secret'},{'Cookie':f"{portal.COOKIE}={self.make_admin('kim-'+self.t,'owner')[0]}"},{}):
   r=self.http.post('/api/preview-line/wait',headers=dict(h,**{'X-AI-Request':'1','Origin':store.ORIGIN}),json={}); self.assertIn(r.status_code,(401,403),h)
  k=store.tokens_create('line '+self.t); self.addCleanup(store.tokens_revoke,k['id']); f={'Authorization':'Bearer '+k['token'],'X-AIHub-Fingerprint':'b'*64}
  self.assertEqual(self.http.post('/api/preview-line/wait',headers=f,json={}).json(),{'requests':[],'again':60})   # it runs no preview: nothing waits
  self.assertEqual(self.http.post('/api/preview-line/answer/nothing',headers=f,content=b'{"n":0,"head":{"status":200}}\nx').json(),{'stop':True})
  for bad in (b'',b'[]\n',b'{"head":3}\n',b'{"gz":true}\nnot gzip',b'x'*(2<<20)): self.assertEqual(self.http.post('/api/preview-line/answer/x',headers=f,content=bad).status_code,400,bad[:20])

class PreviewOpenRulesTests(unittest.TestCase):
 """What a page of a preview can never do, by its headers and by the hub's own checks."""
 def setUp(self): clear(); self.addCleanup(clear)
 def test_the_page_has_no_origin_and_reaches_nothing_but_itself(self):
  base='https://hub.test/ai/oauth/preview/TOKEN/'; csp=web.page_csp(base,False,False); d={x.split()[0]:x.split()[1:] for x in csp.split('; ')}
  self.assertEqual(d['sandbox'],['allow-scripts','allow-forms','allow-modals'])   # no same-origin, no way out of the frame, no new windows, no downloads
  self.assertEqual(d['connect-src'],[base,'wss://hub.test/ai/oauth/preview/TOKEN/','data:','blob:']); self.assertEqual((d['form-action'],d['base-uri'],d['object-src'],d['frame-ancestors']),([base],[base],["'none'"],["'self'"]))
  for k in ('default-src','frame-src','worker-src','connect-src'): self.assertFalse({"'self'",'*','https:','https://hub.test'}&set(d[k]),k)
  more={x.split()[0]:x.split()[1:] for x in web.page_csp(base,True,False).split('; ')}; self.assertIn('https:',more['default-src']); self.assertEqual({k:v for k,v in more.items() if k!='default-src'},{k:v for k,v in d.items() if k!='default-src'})
  frame=re.search(r"setAttribute\('sandbox','([^']*)'\)",(ROOT/'static'/'preview-page.js').read_text())[1]; self.assertEqual(frame.split(),d['sandbox'])
 def test_the_hub_turns_the_page_away(self):
  """Even a browser that sent the person's cookie along: a page whose origin is null changes nothing and reads nothing."""
  from starlette.testclient import TestClient
  http_=TestClient(server.app,base_url='https://hub.test'); token=portal.create_session(); self.addCleanup(portal.end_session,token); cookie={'Cookie':f'{portal.COOKIE}={token}'}; body=json.dumps(dict(op='hub_mode_set',args=dict(mode='multi')))
  self.assertEqual(http_.post('/api/rpc',headers={**cookie,'X-AI-Request':'1','Origin':store.ORIGIN},content=json.dumps(dict(op='hub_status',args={}))).status_code,200)   # the hub's own page can
  for h in ({'Origin':'null','X-AI-Request':'1'},{'Origin':'null','Content-Type':'text/plain'},{'Origin':'https://p1.previews.example.net','X-AI-Request':'1'},{'X-AI-Request':'1'}):
   r=http_.post('/api/rpc',headers={**cookie,**h},content=body); self.assertEqual(r.status_code,403,h); self.assertNotIn('access-control-allow-origin',r.headers)
  r=http_.options('/api/rpc',headers={**cookie,'Origin':'null','Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'x-ai-request'}); self.assertNotIn('access-control-allow-origin',r.headers); self.assertGreaterEqual(r.status_code,400)
  r=http_.get('/',headers={**cookie,'Origin':'null','Accept':'text/html'}); self.assertNotIn('access-control-allow-origin',r.headers); self.assertIn("frame-ancestors 'none'",r.headers['content-security-policy'])
  for name in ('hubweb/oauth_web.py','hubweb/sso_web.py','hubweb/break_glass_web.py'):   # the cookie itself never goes with what another origin's page asks for
   src=(ROOT/name).read_text()
   for m in re.finditer(r'set_cookie\(portal_login\.COOKIE[^\n]*',src): self.assertIn("samesite='strict'",m[0]); self.assertIn('httponly=True',m[0])
 def test_only_known_headers_of_the_app_reach_the_browser(self):
  import asyncio
  page=relay.Page(dict(id='po_1',port=4100,service='web',outside=0,device='d',preview_project='p',preview='pv_1')); sent=[]
  head=dict(status=200,headers=[['Content-Type','text/plain'],['X-Total-Count','7'],['X-Accel-Redirect','/secret'],['X-Sendfile','/etc/passwd'],['Clear-Site-Data','"cookies"'],['Alt-Svc','x'],['NEL','{}'],['Content-Security-Policy','sandbox allow-same-origin'],
   ['Service-Worker-Allowed','/'],['Access-Control-Allow-Origin','*'],['Refresh','0'],['WWW-Authenticate','Basic'],['Strict-Transport-Security','x'],['Set-Cookie','a=1'],['HX-Trigger','ok\r\nX: y'],['HX-A\r\nX','1'],['Cache-Control','public, max-age=9'],['Link','</x>; rel=preload'],['Reporting-Endpoints','x'],*[[f'hx-long-{n}','x'*7900] for n in range(40)]])
  async def go():
   async def ask_(*a): sent.append(a); r=relay.Ask(page,{},b''); return r,head,b'hello',True
   with unittest.mock.patch.object(relay,'ask',ask_):
    from starlette.requests import Request
    async def recv(): return {'type':'http.request','body':b''}
    return await web.serve(Request(dict(type='http',method='GET',path='/x',query_string=b'',headers=[(b'accept',b'*/*'),(b'authorization',b'Bearer web-secret'),(b'x-forwarded-for',b'1.2.3.4'),(b'hx-request',b'true')]),recv),page,'/x','/ai/oauth/preview/T',False)
  r=asyncio.run(go()); got=dict(r.headers); big=[k for k in got if k.startswith('hx-long-')]; self.assertEqual(len(big),8); [got.pop(k) for k in big]; self.assertEqual({k for k in got if k not in {x.lower() for x in web.FIXED}},{'content-security-policy','content-type','content-length','x-total-count'}); self.assertEqual((got['cache-control'],got['referrer-policy']),('no-store','no-referrer')); self.assertIn('noindex',got['x-robots-tag'])
  self.assertEqual(dict(sent[0][1]['headers']),{'accept':'*/*','hx-request':'true'})   # and the hub's token does not reach the app
 def test_a_page_written_to_be_slow_holds_nobody_up(self):
  """Read on the hub's one loop, so: a piece at a time, everyone else's turn in between, and no text whose reading grows faster than it."""
  import asyncio
  n=web.REWRITE_MAX; base='/ai/oauth/preview/'+'T'*43; most=0
  for t in (b'from'+b' '*n,b'from( '*(n//6),b'<head '*(n//6),b'<html '*(n//6),b' src=/'*(n//6),b'url(/'*(n//5),b' srcset="'+b'/,'*(n//2)+b'"',b"< srcset='/' "*(n//13),b'\n'*n,b'x'*n):
   for kind in ('page','style','script') if t[:4] in (b'from',b'url(') else ('page',):
    turns=[0]
    async def go():
     async def tick():
      while True: turns[0]+=1; await asyncio.sleep(0)
     other=asyncio.ensure_future(tick()); pieces=web._pieces(t); self.assertLessEqual(max(map(len,pieces)),web.PIECE); self.assertEqual(b''.join(pieces),t); worst=0
     start=time.perf_counter()
     async for _ in web._reworked(pieces,kind,base,4100,''): now=time.perf_counter(); worst=max(worst,now-start); start=now
     other.cancel(); self.assertGreaterEqual(turns[0],len(pieces)-1); return worst
    most=max(most,asyncio.run(go()))
  self.assertLess(most,3); print(f'[slowest piece {most*1000:.0f} ms]',end=' ',flush=True)
 def test_many_such_pages_hold_the_loop_no_longer_than_one(self):
  import asyncio
  done=[0]; most=[0]; real=web.rewritten; pieces=web._pieces(b' src=/'*30000)
  def counted(*a): done[0]+=1; return real(*a)
  async def go():
   async def tick():
    was=0
    while True: most[0]=max(most[0],done[0]-was); was=done[0]; await asyncio.sleep(0)
   other=asyncio.ensure_future(tick())
   async def one(): return b''.join([x async for x in web._reworked(pieces,'page','/B',4100,'')])
   out=await asyncio.gather(*(one() for _ in range(20))); other.cancel(); return out
  with unittest.mock.patch.object(web,'rewritten',counted): out=asyncio.run(go())
  self.assertEqual((len(set(out)),done[0]),(1,20*len(pieces))); self.assertEqual(most[0],1)
 def test_a_long_page_is_changed_as_a_short_one(self):
  row=b"""<a href="/a">A</a><img srcset="/x.png 1x, /y.png 2x"><p style="background:url( '/z.png')">it's<b>/plain</b></p><script>import a from '/m.js';import( "/n.js" )</script>\n"""; page=b'<!doctype html><html><head lang="en"><title>x</title></head>'+row*2000; self.assertGreater(len(page),5*web.PIECE)
  pieces=web._pieces(page); out=b''.join(web.rewritten(p,'page','/B',4100,'',not i) for i,p in enumerate(pieces)); self.assertGreater(len(pieces),5); self.assertEqual(out,web.rewritten(page,'page','/B',4100,''))
  self.assertEqual(out.count(b'"/B/a"'),2000); self.assertEqual(out.count(b'"/B/x.png 1x, /B/y.png 2x"'),2000); self.assertEqual(out.count(b"url( '/B/z.png'"),2000); self.assertEqual(out.count(b"from '/B/m.js'"),2000); self.assertEqual(out.count(b'import( "/B/n.js"'),2000); self.assertEqual(out.count(b'shim.js'),1); self.assertIn(b'<head lang="en"><script src="/B/~aihub/shim.js"',out)
  js=b'import a from"/a.js";x("/b")\n'*6000; self.assertEqual(b''.join(web.rewritten(p,'script','/B',4100,'',not i) for i,p in enumerate(web._pieces(js))),js.replace(b'"/a.js',b'"/B/a.js')); self.assertEqual(web.rewritten(bytes(range(256)),'page','/B',4100),bytes(range(256)))
 def test_redirects_and_cookies_stay_with_the_preview(self):
  to=lambda v,base='/B',path='/shop/x': web._location(v,base,4100,path); at='http://127.0.0.1:4100'
  for v,want in ((at+'/../../../static/js/me.js','/static/js/me.js'),(at+'/a/%2e%2E/%2E./b/','/b/'),(at+'/a\\..\\..\\..\\c','/c'),(at+'//evil.test/x','/evil.test/x'),(at+'/..//evil.test','/evil.test'),(at+'/\\evil.test','/evil.test'),('../y?q=/../z#f','/y?q=/../z#f'),('..','/'),(at,'/'),(at+'/a//b/.','/a//b/')):
   self.assertEqual((to(v),to(v,'')),('/B'+want,want),v)
  for v in ('http://127.0.0.1:99999/','http://127.0.0.1:x/','//evil.test/x','https://127.0.0.1:4100/','http://127.0.0.1:4101/','http://[::1/'): self.assertEqual(to(v),'',v)
  page=relay.Page(dict(id='po_1',port=4100,service='web',outside=0,device='d',preview_project='p',preview='pv_1')); relay.jar_set(page,'a=1; Max-Age='+'9'*400); relay.jar_set(page,'b=1; Max-Age='+'9'*9000); relay.jar_set(page,'c=1; Max-Age=-'+'9'*400); relay.jar_set(page,'d=1; Expires=Fri, 31 Dec 9999 23:59:59 GMT'); relay.jar_set(page,'e=1; Expires=Fri, 31 Dec 99999 23:59:59 GMT')
  self.assertTrue({'a','b','d'}<=set(page.jar)); self.assertNotIn('c',page.jar); self.assertIn('a=1',relay.jar_get(page,'/'))
  import asyncio
  from starlette.requests import Request
  head=dict(status=200,headers=[['Content-Type','text/plain'],*(['Set-Cookie',v] for v in ('a=1; Domain=previews.example.net; Path=/','b=1; domain =previews.example.net','c=1;DOMAIN = .previews.example.net','=__Host-aihub_preview=x','__Host-aihub_preview=x; Path=/','d=1; Secure'))])
  async def ask_(*a): return relay.Ask(page,{},b''),head,b'hello',True
  async def recv(): return {'type':'http.request','body':b''}
  with unittest.mock.patch.object(relay,'ask',ask_): r=asyncio.run(web.serve(Request(dict(type='http',method='GET',path='/x',query_string=b'',headers=[]),recv),page,'/x','',True))
  self.assertEqual(r.headers.getlist('set-cookie'),['a=1; Path=/','b=1','c=1','d=1; Secure'])
 def test_an_address_of_its_own_shares_no_site_with_the_hub(self):
  with unittest.mock.patch.object(po,'ORIGIN','https://hub.example.com'):
   for bad in ('previews.example.com','example.com','hub.example.com','x.hub.example.com','https://a.b','a','10.0.0.5','a b.net','previews.example.net/x','a..b.net'):
    with self.assertRaises(ValueError,msg=bad): po._host(bad)
   self.assertEqual((po._host('*.Previews.Example.net'),po._host(''),po._host('p.example.net:8443')),('previews.example.net','','p.example.net:8443'))
  with unittest.mock.patch.object(po,'ORIGIN','https://hub.example.co.uk'):
   self.assertEqual(po._host('previews.other.co.uk'),'previews.other.co.uk'); self.assertRaises(ValueError,po._host,'p.example.co.uk')
  with unittest.mock.patch.object(po,'ORIGIN','https://me.duckdns.org'): self.assertEqual(po._host('mine2.duckdns.org'),'mine2.duckdns.org'); self.assertRaises(ValueError,po._host,'p.me.duckdns.org')
  with unittest.mock.patch.object(po,'ORIGIN','http://192.168.1.4:8080'): self.assertRaisesRegex(ValueError,'needs https',po._host,'previews.example.net')
 def test_switches_are_the_owners_with_a_fresh_sign_in(self):
  self.assertTrue({'preview_open_set','preview_open_project_set'}<=portal.STEPUP); self.assertFalse(store.preview_open_settings()['on'])
  for bad in (dict(on=1),dict(longest=9),dict(longest=True),dict(host=3)): self.assertRaises(ValueError,store.preview_open_set,**bad)

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class PreviewOpenScriptTests(unittest.TestCase):
 def test_the_scripts(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'preview_open_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stderr+r.stdout); self.assertIn('preview: ok',r.stdout)
