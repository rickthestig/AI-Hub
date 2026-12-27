"""Hub 1.333.0: put it online (hubstore/online_store.py, online_pages.py, online_checks.py, hubweb/online_ops.py, hubweb/online_site.py, docs/put-it-online.md): off until an
owner names a host of its own; a page is a copy of the files an owner looked at and chose; nothing of the hub answers under that host, however it is asked; what must not
go out is found first; a page that is taken down is gone at once."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import gzip, http.client, shutil, socket, struct, subprocess, time, unittest
from pathlib import Path
import store
from hubstore import online_checks as oc, online_pages as on, preview_open as po, share_links as sl
from hubstore.policy import Forbidden
from hubweb import online_ops as ops, online_site as site
from hub_tests.admins_cases import AdminBase
from hub_tests.preview_open_cases import ask, serving
from hub_tests.flows_cases import _sql
from hub_tests.progress_pages_cases import _run
__all__=['OnlineStoreTests','OnlineCheckTests','OnlineSiteTests','OnlinePeopleTests','OnlinePortalTests']
ROOT=Path(__file__).resolve().parents[1]
HOST='pages.example.net'
KEY='ghp_aB3kL9mN2pQ7rS5tV8wX1yZ4cD6fG0hJ2kL4'  # aihub:allow-secret (made-up test value)
PNG=b'\x89PNG\r\n\x1a\n'+bytes(range(256))*8
PAGE='<!doctype html><html><head><title>Garden</title><link rel="stylesheet" href="css/style.css"><script src="app.js"></script></head><body><img src="img/a.png"><a href="about/">About</a></body></html>'
FILES={'site/index.html':PAGE,'site/css/style.css':'body{background:url(../img/b.png)}'+' '*900,'site/app.js':'import("./more.js")','site/more.js':'console.log("more")','site/img/a.png':PNG,'site/img/b.png':PNG+b'b','site/about/index.html':'<title>About</title><p>Hi',
 'site/notes.txt':'not named by the page','site/config.js':'const API_KEY="'+KEY+'"','site/draw.psd':b'8BPS','secret/plan.html':'<p>Not this one','README.md':'# Garden'}

def _clear():
 with store.connect() as c:
  for t in ('online_pages','online_files'): c.execute(f'DELETE FROM {t}')
  c.execute('DELETE FROM meta WHERE key IN (?,?)',(on.ON_META,po.PO_META))
 on._HOST[0]=po._HOST[0]=None; on._SEEN[0]=0.0; on._COUNTS.clear(); on.on_forget_kept(); site._RATE.clear(); site._FILES.clear(); site._FILES_SIZE[0]=0
def look(p,start='site/index.html',**k): return ops.online_look(p,start=start,**k)
def chosen(l): return [r['path'] for r in l['rows'] if r['on']]
def put(p,name='garden-1',start='site/index.html',files=None,hosts=None,sure=False,days=0,revision=None):
 l=look(p,start,name=name,files=files,hosts=hosts,revision=revision)
 return ops.online_put(p,start,name,l['seen'],l['revision'],chosen(l),l['hosts'],days,sure,_by_hand=True)['page']
def again(page,**k):
 l=look('','',id=page['id'],**k); return ops.online_update(page['id'],l['seen'],page['version'],l['start'],l['revision'],chosen(l),l['hosts'],_by_hand=True)['page']

class _Online(unittest.TestCase):
 def setUp(self):
  self.t=tag(); _clear(); self.addCleanup(_clear); p=unittest.mock.patch('hubstore.progress_pages._pp_names',lambda c,project='': self.names); self.names=[]; p.start(); self.addCleanup(p.stop)   # other tests leave names behind
  self.p=store.create_project('Garden '+self.t)['id']; save(self.p,FILES); self.addCleanup(self._gone); store.online_hub_set_of(None,HOST,None); store.online_hub_set_of(True,None,None)
 def _gone(self):
  if [x for x in store.list_projects() if x['id']==self.p]: store.project_delete(self.p,self.p)

class OnlineStoreTests(_Online):
 def test_off_until_an_owner_names_a_host_of_its_own_and_turns_it_on(self):
  _clear(); g=ops.online_get(self.p); self.assertEqual((g['on'],g['host'],g['pages']),(False,'',[])); l=look(self.p,name='garden-1')
  with self.assertRaisesRegex(Forbidden,'off on this hub'): ops.online_put(self.p,'site/index.html','garden-1',l['seen'],1,chosen(l),_by_hand=True)
  with self.assertRaisesRegex(ValueError,'Name the address'): ops.online_hub_set(on=True,_by_hand=True)
  for bad in ('hub.test','pages.hub.test','https://x.example.net','10.0.0.1','localhost','www.example.net','*','a b.net','example.net/x'):
   with self.subTest(bad=bad),self.assertRaises(ValueError): ops.online_hub_set(host=bad,_by_hand=True)
  g=ops.online_hub_set(host='*.Pages.Example.net.',_by_hand=True); self.assertEqual((g['host'],g['on'],g['check']),(HOST,False,f'https://check.{HOST}/')); self.assertTrue(ops.online_hub_set(on=True,_by_hand=True)['on'])
  self.assertFalse(ops.online_hub_set(host='other.example.org',_by_hand=True)['on'],'another address is seen to work first'); ops.online_hub_set(host='',_by_hand=True); self.assertEqual(store.online_host(),'')
 def test_neither_shares_a_site_with_the_address_for_previews(self):
  _clear(); store.preview_open_set(host='previews.example.net')
  with self.assertRaisesRegex(ValueError,'same site as the address for previews'): ops.online_hub_set(host=HOST,_by_hand=True)
  store.preview_open_set(host=''); ops.online_hub_set(host=HOST,_by_hand=True)
  with self.assertRaisesRegex(ValueError,'same site as the address for pages'): store.preview_open_set(host='previews.example.net')
 def test_only_a_person_at_the_portal_puts_one_there(self):
  l=look(self.p,name='garden-1')
  with self.assertRaisesRegex(Forbidden,'signed in to the portal'): ops.online_put(self.p,'site/index.html','garden-1',l['seen'],1,chosen(l))
  x=put(self.p)
  for f in (lambda: ops.online_update(x['id'],'x',1,x['start'],1,[]),lambda: ops.online_set(x['id'],expires_days=7),lambda: ops.online_hub_set(on=True),lambda: ops.online_hub_set(host='a.example.org')): self.assertRaises(Forbidden,f)
  ops.online_hub_set(on=False)   # closing needs no more than the operation
 def test_the_look_takes_what_the_page_names_and_nothing_private(self):
  l=look(self.p,name='garden-1'); by={r['path']:r for r in l['rows']}
  self.assertEqual(chosen(l),['site/about/index.html','site/app.js','site/css/style.css','site/img/a.png','site/img/b.png','site/index.html','site/more.js'])
  self.assertFalse(by['site/notes.txt']['on']); self.assertFalse(by['site/notes.txt']['named']); self.assertEqual((l['stops'],l['asks'],l['missing'],l['wants']),([],[],[],[])); self.assertRegex(l['suggest'],r'^garden-[a-z0-9-]+-[a-z0-9]{6}$')
  for f in ('site/.env','site/draw.psd','secret/plan.html','README.md'): self.assertNotIn(f,by)
  l=look(self.p,files=['site/index.html','site/config.js']); self.assertRegex(l['stops'][0],'site/config.js has a password or a key in it'); self.assertNotIn(KEY,str(l)); self.assertEqual(chosen(l),['site/index.html'])
  for f in ('site/.env','secret/plan.html','../x','site/none.js','README.md'):
   with self.subTest(f=f):
    try: self.assertTrue(look(self.p,files=['site/index.html',f])['stops'])
    except ValueError: pass
  self.assertEqual(ops.online_look(self.p)['starts'][0],'site/index.html'); self.assertRaises(ValueError,look,self.p,'site/app.js'); self.assertRaises(ValueError,look,self.p,'nothing.html')
 def test_what_shares_a_site_with_the_hub_is_refused(self):
  for origin,bad,good in (('https://hub.abc.ai',('pages.abc.ai','abc.ai'),('pages.abd.ai',)),('https://hub.erek.co.uk',('p.erek.co.uk',),('p.other.co.uk',)),('https://me.duckdns.org',('p.me.duckdns.org',),('you.duckdns.org',)),('https://example.com/ai',('p.example.com',),('p.example.net','example.net'))):
   with unittest.mock.patch.object(po,'ORIGIN',origin):
    for h in bad: self.assertRaises(ValueError,on._on_host,h)
    for h in good: self.assertEqual(on._on_host(h),h)
  with unittest.mock.patch.dict(os.environ,{'AI_EXTRA_HOSTS':'nas.lan, hub.example.net:8790'}): self.assertRaisesRegex(ValueError,'another name of this hub',on._on_host,'pages.example.net')
 def test_an_update_keeps_what_was_ticked_by_hand(self):
  x=put(self.p,files=['site/index.html','site/notes.txt','site/app.js']); l=look('','',id=x['id']); self.assertIn('site/notes.txt',chosen(l)); self.assertEqual(l['changed']['gone'],[])
 def test_what_was_looked_at_is_what_goes_out(self):
  l=look(self.p,name='garden-1'); args=lambda **k: dict(dict(project_id=self.p,start='site/index.html',name='garden-1',seen=l['seen'],revision=1,files=chosen(l),_by_hand=True),**k)
  for k in (dict(name='garden-2'),dict(files=chosen(l)[1:]),dict(files=chosen(l)+['site/notes.txt']),dict(hosts=['cdn.example.org']),dict(seen='x')):
   with self.subTest(k=k),self.assertRaisesRegex(ValueError,'changed since you looked'): ops.online_put(**args(**k))
  save(self.p,dict(FILES,**{'site/app.js':'alert("new")'}))
  x=ops.online_put(**args())['page']; self.assertEqual((x['revision'],x['latest'],x['address']),(1,2,f'https://garden-1.{HOST}/')); self.assertEqual(ops.online_get(self.p)['pages'][0]['behind'],1)
  with self.assertRaisesRegex(ValueError,'name garden-1 already'): put(self.p)
 def test_a_page_stays_as_it_was_until_somebody_updates_it(self):
  x=put(self.p); f=lambda path: store.online_file(x['id'],store.online_find('garden-1')['files'][path]['hash'])[0]; self.assertEqual(f('app.js'),FILES['site/app.js'].encode())
  save(self.p,dict(FILES,**{'site/app.js':'alert("new")'})); store.on_forget_kept(); self.assertEqual(f('app.js'),FILES['site/app.js'].encode())
  l=look('','',id=x['id']); self.assertEqual((l['changed']['other'],l['revision']),(['site/app.js'],2)); self.assertEqual(l['changed']['gone'],[],'it stays until somebody takes it off')
  y=again(x); self.assertEqual((y['revision'],y['address'],f('app.js')),(2,x['address'],b'alert("new")')); self.assertEqual(len(_sql('SELECT * FROM online_files WHERE page=?',x['id'])),len(set(v['hash'] for v in store.online_find('garden-1')['files'].values())))
  with self.assertRaisesRegex(ValueError,'changed since'): again(dict(y,version=1))
  z=again(y,revision=1); self.assertEqual((z['revision'],f('app.js')),(1,FILES['site/app.js'].encode()))   # an older one can go back
 def test_names(self):
  for bad in ('a','ab','-abc','abc-','A b','www','check','login','xn--80ak6aa92e','my-paypal','google-docs','x'*49,'a.b',5,None):
   with self.subTest(bad=bad),self.assertRaises(ValueError): put(self.p,name=bad if isinstance(bad,str) else bad)
  x=put(self.p,name='Garden-1'); self.assertEqual(x['name'],'garden-1'); y=ops.online_set(x['id'],name='tulips',_by_hand=True)['page']; self.assertEqual(y['name'],'tulips'); self.assertIsNone(store.online_find('garden-1')); self.assertTrue(store.online_find('tulips'))
 def test_a_deleted_project_takes_its_page_down_and_brings_it_back_closed(self):
  from hubstore import project_bin as pb
  x=put(self.p)
  with store.connect() as c: c.execute('BEGIN IMMEDIATE'); pb.bin_put(c,dict(c.execute('SELECT * FROM projects WHERE id=?',(self.p,)).fetchone()),'me')
  self.assertIsNone(store.online_find('garden-1')); self.assertEqual(_sql('SELECT * FROM online_files'),[])
  other=store.create_project('Other '+self.t)['id']; save(other,FILES); self.addCleanup(lambda: store.project_delete(other,other)); put(other); pb.project_bin_back(self.p)
  [y]=ops.online_get(self.p)['pages']; self.assertEqual((y['id'],y['state'],y['name']),(x['id'],'off','garden-1-'+x['id'][-6:])); ops.online_set(y['id'],on=True,_by_hand=True); self.assertEqual(store.online_file(y['id'],store.online_find(y['name'])['files']['app.js']['hash'])[0],FILES['site/app.js'].encode())
 def test_ends_and_limits(self):
  x=put(self.p,days=7); self.assertAlmostEqual(x['expires'],time.time()+7*86400,delta=60); [self.assertRaises(ValueError,put,self.p,name='other-1',days=d) for d in (3,-1,True,'7')]
  _run('UPDATE online_pages SET expires=?',time.time()-1); store.on_forget_kept(); self.assertFalse(store.online_open(store.online_find('garden-1'))); self.assertEqual(ops.online_get(self.p)['pages'][0]['state'],'ended')
  with unittest.mock.patch.object(on,'ON_MAX',1),self.assertRaisesRegex(ValueError,'online already'): put(self.p,name='other-1')
  with unittest.mock.patch.object(on,'ON_ALL',100),self.assertRaisesRegex(ValueError,'together'): put(self.p,name='other-1')
  with unittest.mock.patch.object(on,'ON_SIZE',100): self.assertRegex(' '.join(look(self.p)['stops']),'At most 0 MB')
  with unittest.mock.patch.object(on,'ON_FILES',3): self.assertRegex(' '.join(look(self.p)['stops']),'At most 3 files')
 def test_a_project_that_goes_takes_its_pages_and_a_copy_or_an_export_has_no_file(self):
  x=put(self.p); copy=store.project_copy(self.p,'Copy '+self.t)['id']; self.assertEqual(ops.online_get(copy)['pages'],[]); store.project_delete(copy,copy)
  ex=store.project_export(self.p); self.assertIn('garden-1',str(ex['content'])); h=store.legal_hold_place('project',self.p,'case')['id']; ops.online_remove(x['id']); self.assertIn('garden-1',str(_sql("SELECT row FROM hold_copies WHERE tbl='online_pages' AND project=?",self.p)))
  store.legal_hold_end(h,'over'); store.legal_hold_copies_clear(); put(self.p); store.project_delete(self.p,self.p); self.assertEqual(_sql('SELECT * FROM online_pages')+_sql('SELECT * FROM online_files'),[]); self.assertIsNone(store.online_find('garden-1'))
 def test_every_link_and_page_closes_with_one_switch(self):
  store.share_links_hub_set(True); self.addCleanup(store.share_links_hub_set,False); put(self.p); self.assertTrue(store.online_find('garden-1')); store.share_links_hub_set(False); self.assertIsNone(store.online_find('garden-1')); self.assertFalse(ops.online_get()['on'])
  store.share_links_hub_set(True); self.assertIsNone(store.online_find('garden-1')); self.assertEqual(ops.online_get()['reopens'],1); ops.online_hub_set(on=True,_by_hand=True); self.assertTrue(store.online_find('garden-1'))

class OnlineCheckTests(_Online):
 def stops(self,html,name='f.html'): return [k for k,_ in oc.oc_look(name,html)[0]]
 def test_what_keeps_a_page_off(self):
  for html,why in (('<input type="password">','password'),("<INPUT TYPE = password >",'password'),('<input type="&#112;assword">','password'),('<input autocomplete="section-a one-time-code">','password'),('<input autocomplete=cc-number>','password'),
    ('<label>Card number</label><input>','private'),('<input placeholder="Your recovery phrase">','private'),('<h1>Sign in</h1><input type=email>','signin'),('<input type=email><button>Log in</button>','signin'),
    ('<title>PayPal</title><input type=email>','poses'),('<title>Microsoft</title><p>Sign in<input name=q>','poses'),('<meta http-equiv="refresh" content="0;url=https://elsewhere.test">','jump')):
   with self.subTest(html=html): self.assertIn(why,self.stops(html))
  for js in ('e.type="password"',"e.setAttribute('type','password')",'h("input",{type:"password"})','e.type="\\x70assword"','navigator.credentials.get()'): self.assertEqual(self.stops(js,'a.js'),['password'],js)
  self.assertEqual(self.stops('*{-webkit-text-security:disc}','a.css'),['password']); self.assertEqual(self.stops('input[type="password"]{color:red}','a.css'),[])
  for fine in ('<title>Garden</title><input type=search placeholder="Search plants">','<title>Password tips</title><p>Use a long password','<title>Apple pie</title><input type=email>','<a href="https://elsewhere.test/login">Log in there</a>','<input type=range><h1>How to sign in</h1>'): self.assertEqual(self.stops(fine),[],fine)
 def test_what_is_asked_about(self):
  gps=b'\xff\xd8\xff\xe1'+struct.pack('>H',8+26+8)+b'Exif\0\0'+b'II*\0'+struct.pack('<I',8)+struct.pack('<H',1)+struct.pack('<HHII',0x8825,4,1,26)+b'\0'*24+b'\xff\xd9'
  self.names=[('box-7',False,'one of your computers')]
  save(self.p,{'site/index.html':'<title>Google trip</title><img src="photo.jpg"><img src="plain.jpg"><script src="https://cdn.tailwindcss.com"></script><script>fetch("http://192.168.1.4/x");location.href="https://elsewhere.test/";eval(atob("eA"))</script><p>on BOX-7<form action="https://forms.test/x">',
   'site/photo.jpg':gps,'site/plain.jpg':b'\xff\xd8\xff\xd9'})
  l=look(self.p,name='trip-1'); said='\n'.join(l['asks']); self.assertEqual(l['stops'],[]); self.assertEqual((l['wants'],l['hosts']),(['cdn.tailwindcss.com','elsewhere.test'],[]))
  for x in ('photo.jpg says where it was taken','the name Google',"says 'box-7', one of your computers",'your own network (192.168.1.4)','can send whoever opens it to elsewhere.test','packed code','A form in site/index.html would send to forms.test'): self.assertIn(x,said)
  self.assertNotIn('plain.jpg',said); a=dict(project_id=self.p,start='site/index.html',name='trip-1',seen=l['seen'],revision=l['revision'],files=chosen(l),_by_hand=True)
  with self.assertRaisesRegex(ValueError,'asks about first'): ops.online_put(**a)
  self.assertTrue(ops.online_put(**a,sure=True))
 def test_what_a_script_or_a_drawing_builds(self):
  say=lambda path,text: tuple('\n'.join(x for _k,x in part) for part in oc.oc_look(path,text))
  for t in ('h("input",{type:s?"text":"password"})','e.setAttribute("type","password")','<input\n type =\n"pass&#119;ord">'): self.assertIn('field for a password',say('a.js' if t[0]!='<' else 'a.html',t)[0],t)
  form='<h1>Sign in to Microsoft</h1><input name="x" placeholder="Credit card number"><button>Log in</button>'
  for path,t in (('a.js','r.innerHTML=`'+form+'`'),('a.html','<title>x</title><script>r.innerHTML=`'+form+'`</script>'),('a.svg','<svg><foreignObject>'+form+'</foreignObject></svg>')): stops,asks=say(path,t); self.assertEqual(stops,'',path); self.assertIn('calls itself Microsoft',asks); self.assertIn('credit card',asks)
  for t in ('<meta content="0;url=https://evil.test/" http-equiv="refresh">','<meta http-equiv=refresh content="0; //evil.test">'): self.assertIn('to another site at once',say('a.html',t)[0])
  for t in ('window["location"]="https://evil.test"','location["replace"]("//evil.test")','top.location.href = `https://evil.test`'): self.assertIn('evil.test',say('a.js',t)[1],t)
  self.assertEqual(say('a.html','<meta http-equiv="refresh" content="30"><h1>My garden</h1><input type="search" placeholder="Find a plant"><script>if(a<b&&c>d)document.title="x"</script>'),('',''))
 def test_a_file_the_hub_cannot_read_stays_off(self):
  with unittest.mock.patch.object(oc,'OC_READ',50):
   l=look(self.p); self.assertIn('site/index.html is not text the hub can read, or too long to look through, so it cannot go online.',l['stops'])
  save(self.p,{'site/index.html':b'<p>\xff\xfe\x00','site/x.js':'1'}); self.assertTrue(look(self.p)['stops'])
 def test_missing_files_and_sites(self):
  save(self.p,{'site/index.html':'<img src="gone.png"><a href="#top">x</a><a href="mailto:a@b.c">y</a><a href="../other.html">z</a><link href="https://fonts.googleapis.com/css2?family=X"><svg xmlns="http://www.w3.org/2000/svg"></svg><a href="https://wikipedia.org">w</a>'})
  l=look(self.p); self.assertEqual((l['missing'],l['wants']),(['gone.png','../other.html'],['fonts.googleapis.com']))
  for h in ('*','evil.test;script-src *','a b','http://x.test','10.0.0.1','x',5): self.assertRaises(ValueError,look,self.p,hosts=[h])
 def test_reading_never_takes_long(self):
  for s in ('type='+' '*(1<<20),'<label>'*(1<<17)+'</b>'*(1<<17),''.join(f'<img src="{i}">' for i in range(60000)),('url(a'*90+' '*4000)*200,'autocomplete="'+'a '*(1<<19),'location'+' '*(1<<20)):
   at=time.process_time(); [f() for f in (lambda: oc.oc_look('a.html',s),lambda: oc.oc_look('a.js',s),lambda: oc.oc_named('a.html',s),lambda: oc.oc_sites(s,'html'),lambda: oc.oc_missing('a.html',s,()))]; self.assertLess(time.process_time()-at,8,s[:20])
  save(self.p,{'site/index.html':'<p>'+'password="Zx9%d"\n'*0+''.join(f'api_token="q8Zr{i}xWv{i*7}Lm"\n' for i in range(20000))}); at=time.process_time(); look(self.p); self.assertLess(time.process_time()-at,15)
  for s in ('<meta ','<script>','url(','<a style="','type\t','_0x1234 ','<'):
   t=(s*(1<<20))[:1<<20]; at=time.process_time(); [f() for f in (lambda: oc.oc_look('a.html',t),lambda: oc.oc_named('a.html',t),lambda: oc.oc_sites(t,'html'),lambda: oc.oc_missing('a.html',t,()))]; self.assertLess(time.process_time()-at,20,s)

class OnlineSiteTests(_Online):
 """Over real HTTP, behind a front that does what the shipped proxies do."""
 def setUp(self): super().setUp(); self.x=put(self.p,hosts=None); self.port=serving(self); site._NOW.clear(); site._HELD[0]=0
 def get(self,path='/',name='garden-1',method='GET',body=None,**h):
  h={k.replace('_','-'):v for k,v in h.items()}; return ask(self.port,method,path,dict({'Host':f'{name}.{HOST}' if name else HOST},**h),body)
 def test_the_page_and_its_files(self):
  s,h,d=self.get(Sec_Fetch_Dest='document'); self.assertEqual((s,d.decode(),h['Content-Type']),(200,PAGE,'text/html; charset=utf-8'))
  for k,v in (('Cache-Control','private, no-cache'),('X-Content-Type-Options','nosniff'),('Referrer-Policy','no-referrer'),('Cross-Origin-Opener-Policy','same-origin'),('Origin-Agent-Cluster','?1')): self.assertEqual(h[k],v)
  self.assertIsNone(h['Set-Cookie']); self.assertIsNone(h['Access-Control-Allow-Origin']); csp=dict((x.split(' ')[0],x.split(' ')[1:]) for x in h['Content-Security-Policy'].split('; '))
  self.assertEqual((csp['connect-src'],csp['form-action'],csp['object-src'],csp['frame-ancestors'],csp['base-uri']),(["'self'",'data:','blob:'],["'self'"],["'none'"],["'self'"],["'self'"])); self.assertNotIn('https:',h['Content-Security-Policy'])
  self.assertEqual(self.get('/index.html')[2],d); self.assertEqual(self.get('/img/a.png')[2],PNG); self.assertEqual(self.get('/app.js')[1]['Content-Type'],'text/javascript; charset=utf-8'); self.assertEqual(self.get('/?q=1')[0],200)
  s,h,_=self.get('/about'); self.assertEqual((s,h['Location']),(308,'/about/')); self.assertIn(b'Hi',self.get('/about/')[2])
  s,h,d=self.get('/css/style.css',Accept_Encoding='gzip, br'); self.assertEqual((h['Content-Encoding'],gzip.decompress(d).decode()),('gzip',FILES['site/css/style.css'])); self.assertIsNone(self.get('/css/style.css')[1]['Content-Encoding'])
  self.assertEqual(self.get('/app.js',If_None_Match=self.get('/app.js')[1]['ETag'])[0],304); s,h,d=self.get('/img/a.png',Range='bytes=5-9'); self.assertEqual((s,d,h['Content-Range']),(206,PNG[5:10],f'bytes 5-9/{len(PNG)}'))
  self.assertEqual(self.get('/img/a.png',Range='bytes=-4')[2],PNG[-4:]); self.assertEqual(self.get('/img/a.png',Range='bytes=99999-')[0],416); self.assertEqual(self.get('/img/a.png',Range='bytes=0-1,4-5')[0],200)
  s,h,d=self.get('/img/a.png',method='HEAD'); self.assertEqual((s,h['Content-Length'],d),(200,str(len(PNG)),b''))
 def test_nothing_of_the_hub_answers_there(self):
  web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Content-Type':'application/json','Origin':store.ORIGIN}
  for on_ in (True,False):
   if not on_: store.online_hub_set_of(False,None,None)
   for host in (f'garden-1.{HOST}',HOST,f'nope.{HOST}',f'check.{HOST}',f'GARDEN-1.{HOST.upper()}',f'garden-1.{HOST}.',f'garden-1.{HOST}:443',f'a.b.{HOST}'):
    for path in ('/healthz','/healthz?full=1','/api/rpc','/ai/api/rpc','/mcp','/static/app.js','/oauth/portal','/.well-known/oauth-authorization-server','/classic','/client/SETUP.md','/remote/share/x','/me'):
     for method in ('GET','POST'):
      s,h,d=ask(self.port,method,path,dict(web,Host=host),json.dumps(dict(op='hub_status')) if method=='POST' else None); self.assertIn(s,(404,405,200 if host.startswith('check') else 404),(host,path)); self.assertIsNone(h['Set-Cookie']); self.assertNotIn(b'version',d); self.assertNotIn(b'"ok"',d); self.assertNotIn(b'AI Workspace',d)
  for host in ('hub.test',f'not{HOST}','example.net','127.0.0.1'): self.assertEqual(ask(self.port,'GET','/healthz',{'Host':host})[0],200,host)
  # and a page is nowhere on the hub's own address
  for path in ('/garden-1','/garden-1/index.html','/online/garden-1'): self.assertNotIn(b'Garden',ask(self.port,'GET',path,dict(web,Host='hub.test'))[2])
 def test_a_websocket_and_two_hosts(self):
  c=socket.create_connection(('127.0.0.1',self.port)); c.sendall(f'GET /mcp HTTP/1.1\r\nHost: garden-1.{HOST}\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n'.encode()); got=c.recv(300); c.close(); self.assertNotIn(b' 101 ',got)
  c=socket.create_connection(('127.0.0.1',self.port)); c.sendall(f'GET /healthz HTTP/1.1\r\nHost: hub.test\r\nHost: garden-1.{HOST}\r\nConnection: close\r\n\r\n'.encode()); got=c.recv(3000); c.close(); self.assertNotIn(b'"ok"',got)
 def test_paths_lead_nowhere(self):
  for path in ('/../secret/plan.html','/%2e%2e/secret/plan.html','/..%2fsecret/plan.html','/config.js','/notes.txt','/.env','/site/index.html','//about','//elsewhere.test/','/\\elsewhere.test','/about%00','/%ff','/index.html/','/about/../../README.md','/etc/passwd','/%2561pp.js'):
   s,h,_=self.get(path); self.assertEqual((s,h['Location']),(404,None),path)
 def test_it_takes_nothing_in(self):
  for m in ('POST','PUT','PATCH','DELETE','OPTIONS','TRACE','PROPFIND'): s,h,_=self.get(method=m,body='x' if m in ('POST','PUT') else None); self.assertEqual((s,h['Allow']),(405,'GET, HEAD'),m)
  self.assertEqual(self.get('/app.js',Service_Worker='script')[0],404)
 def test_down_is_gone_at_once_and_every_closed_page_looks_the_same(self):
  none=self.get(name='never-there')[2]; self.assertEqual(self.get()[0],200); ops.online_down(self.x['id']); s,h,d=self.get(); self.assertEqual((s,d,h['Cache-Control']),(404,none,'no-store')); self.assertEqual(self.get('/app.js')[0],404)
  ops.online_set(self.x['id'],on=True,_by_hand=True); self.assertEqual(self.get()[0],200); ops.online_hub_set(on=False); self.assertEqual(self.get()[2],none); ops.online_hub_set(on=True,_by_hand=True); self.assertEqual(self.get()[0],200)
  store.on_forget_kept(); on._HOLD[0]=0.0; self.get(); on._KEPT['garden-1'][1]['expires']=time.time()-1; self.assertEqual(self.get()[2],none); store.on_forget_kept(); ops.online_remove(self.x['id']); self.assertEqual(self.get()[2],none)
 def test_an_update_is_there_at_the_next_look(self):
  tag_=self.get('/app.js')[1]['ETag']; save(self.p,dict(FILES,**{'site/app.js':'alert("new")'})); again(self.x); s,h,d=self.get('/app.js',If_None_Match=tag_); self.assertEqual((s,d),(200,b'alert("new")'))
 def test_only_ticked_sites_stand_in_its_rules(self):
  save(self.p,{'site/index.html':'<script src="https://cdn.tailwindcss.com"></script><script src="https://b.example.org/x.js"></script>'}); x=put(self.p,'two-sites',hosts=['cdn.tailwindcss.com']); self.assertEqual(x['hosts'],['cdn.tailwindcss.com']); csp=self.get(name='two-sites')[1]['Content-Security-Policy']
  self.assertIn("script-src 'self' 'unsafe-inline' 'unsafe-eval' blob: https://cdn.tailwindcss.com;",csp); self.assertNotIn('b.example.org',csp); self.assertIn("form-action 'self';",csp)
 def test_visits_are_counted_and_nothing_else_is_kept(self):
  for _ in range(3): self.get(Sec_Fetch_Dest='document',X_Real_IP='203.0.113.77')
  self.get('/app.js',Sec_Fetch_Dest='script'); [v]=ops.online_get(self.p)['pages']; self.assertEqual(v['views'],3); self.assertTrue(v['last_view']); self.assertGreater(v['day_bytes'],3*len(PAGE)); self.assertNotIn('203.0.113.77',str(_sql('SELECT * FROM online_pages')))
 def test_too_much(self):
  with unittest.mock.patch.object(site,'MINUTE',3):
   got=[self.get(X_Real_IP='203.0.113.9')[0] for _ in range(6)]; self.assertEqual((got[0],got[-1]),(200,429)); self.assertEqual(self.get(X_Real_IP='203.0.113.10')[0],200)
  with unittest.mock.patch.object(store,'ON_DAY',10): self.assertEqual(self.get()[0],503)
  save(self.p,{'site/index.html':'<video src="a.mp4">','site/a.mp4':os.urandom(600<<10)}); put(self.p,'film-2')
  for k,most in (('all',site.SENDING),('a:203.0.113.9',site.SENDING_WHO)):
   site._NOW[k]=most; self.assertEqual(self.get('/a.mp4','film-2',X_Real_IP='203.0.113.9')[0],503); self.assertEqual(self.get()[0],200,'a small file always goes'); site._NOW.clear(); self.assertEqual(self.get('/a.mp4','film-2')[0],200)
  site._RATE.clear()
  with unittest.mock.patch.object(site,'MINUTE',3): got=[self.get(X_Real_IP=f'2001:db8:1:2::{i:x}')[0] for i in range(1,7)]; self.assertEqual(got[-1],429,'one connection has many addresses')
  site._RATE.clear(); self.get(name='nobody-0')
  with unittest.mock.patch.object(on,'connect',side_effect=AssertionError('asked the database')): self.assertEqual([self.get(name=f'nobody-{i}')[0] for i in range(1,6)],[404]*5)
 def test_a_page_that_goes_stops_what_is_on_its_way(self):
  import asyncio
  async def go(change):
   got=0; page=store.online_find('garden-1')
   try:
    async for d in site._pieces(b'x'*(site.PIECE*6),0,site.PIECE*6,page):
     got+=1
     if got==2: await asyncio.to_thread(change)
   except site._Stalled: pass
   return got
  self.assertEqual(asyncio.run(go(lambda: ops.online_down(put(self.p,'garden-2')['id']))),6,'another page is another matter'); self.assertEqual(asyncio.run(go(lambda: ops.online_down(self.x['id']))),2)
 def test_what_was_read_before_a_change_ends_is_not_remembered(self):
  with store.connect() as c:   # a reader in between: the change is said, and its transaction still open
   c.execute('BEGIN IMMEDIATE'); store.on_forget(c,'id=?',(self.x['id'],))
   if not getattr(store,'POSTGRES',False): self.assertEqual(self.get()[0],200)
  self.assertEqual(self.get()[0],404)
 def test_an_address_that_pages_had_before_is_not_the_hubs(self):
  ops.online_hub_set(host='other.example.org',_by_hand=True)
  for h in (HOST,f'garden-1.{HOST}',f'garden-1.{HOST},hub.test',f'garden-1.{HOST}/'): s,_,d=ask(self.port,'GET','/healthz',{'Host':h},None); self.assertEqual(s,404,h); self.assertNotIn(b'version',d)
  with unittest.mock.patch.object(store,'ORIGIN','https://'+HOST): self.assertEqual(ask(self.port,'GET','/healthz',{'Host':HOST},None)[0],200,'unless it is the hub now')
 def test_somebody_who_takes_nothing_is_let_go(self):
  save(self.p,{'site/index.html':'<video src="a.mp4">','site/a.mp4':os.urandom(9<<20)}); put(self.p,'film-1')
  with unittest.mock.patch.object(site,'STALL',1):
   ss=[]
   for _ in range(4): c=socket.socket(); c.setsockopt(socket.SOL_SOCKET,socket.SO_RCVBUF,4096); c.connect(('127.0.0.1',self.port)); c.sendall(f'GET /a.mp4 HTTP/1.1\r\nHost: film-1.{HOST}\r\n\r\n'.encode()); ss.append(c)
   end=time.time()+20
   while time.time()<end and not site._NOW: time.sleep(0.02)
   self.assertTrue(site._NOW); self.assertEqual(self.get()[0],200)
   while time.time()<end and site._NOW: time.sleep(0.1)
   self.assertEqual((site._NOW,site._HELD[0]),({},0)); [c.close() for c in ss]
  self.assertEqual(len(self.get('/a.mp4','film-1')[2]),9<<20); end=time.time()+10
  while time.time()<end and site._NOW: time.sleep(0.02)   # the visitor has it all a moment before the hub has let go of it
  self.assertEqual((site._NOW,site._HELD[0]),({},0))
 def test_the_check_page_and_an_answer_that_fails(self):
  self.assertIsNone(ops.online_get()['reached']); s,_,d=self.get(name='check'); self.assertEqual(s,200); self.assertIn(b'works',d); self.assertTrue(ops.online_get()['reached']); store.online_hub_set_of(False,None,None); self.assertEqual(self.get(name='check')[0],200)
  store.online_hub_set_of(True,None,None)
  with unittest.mock.patch.object(store,'online_file',side_effect=RuntimeError('secret words')): site._FILES.clear(); s,_,d=self.get(); self.assertEqual(s,503); self.assertNotIn(b'secret words',d); self.assertEqual(site._NOW,{})

class OnlinePeopleTests(AdminBase):
 def setUp(self): super().setUp(); _clear(); self.addCleanup(_clear); save(self.p,{'site/index.html':PAGE}); store.online_hub_set_of(None,HOST,None); store.online_hub_set_of(True,None,None)
 def args(self,who,**k): l=self.me(who,'online_look',project_id=self.p,start='site/index.html',name='garden-1',**k).json(); return dict(project_id=self.p,start='site/index.html',name='garden-1',seen=l['seen'],revision=l['revision'],files=chosen(l),sure=True)
 def test_who_may(self):
  own,own_u=self.make_admin('own-'+self.t,'owner'); sec,_=self.make_admin('sec-'+self.t,'security'); aud,_=self.make_admin('aud-'+self.t,'auditor'); ppl,_=self.make_admin('ppl-'+self.t,'people'); plain=self.session('pla-'+self.t); a=self.args(own)
  _run('UPDATE sso_sessions SET fresh_until=0 WHERE user=?',own_u); r=self.me(own,'online_put',**a); self.assertEqual((r.status_code,r.json().get('stepup')),(403,True)); r=self.me(own,'online_hub_set',on=True); self.assertEqual(r.status_code,403)
  _run('UPDATE sso_sessions SET fresh_until=? WHERE user=?',time.time()+300,own_u); r=self.me(own,'online_put',**a); self.assertEqual(r.status_code,200,r.text); id=r.json()['page']['id']; self.assertTrue(r.json()['page']['by'])
  for who in (sec,aud,ppl,plain):
   for op,k in (('online_put',a),('online_look',dict(project_id=self.p)),('online_update',dict(id=id,seen='',version=1,start='',revision=1,files=[])),('online_set',dict(id=id,on=True)),('online_hub_set',dict(host='x.example.org')),('online_hub_set',dict(on=True))): self.assertIn(self.me(who,op,**k).status_code,(400,403),op)
  for who in (sec,aud): self.assertEqual(self.me(who,'online_get').json()['pages'][0]['id'],id)
  for who in (ppl,plain): self.assertIn(self.me(who,'online_get').status_code,(400,403))
  for who in (aud,ppl,plain):
   for op in ('online_down','online_remove'): self.assertIn(self.me(who,op,id=id).status_code,(400,403))
  _run('UPDATE sso_sessions SET fresh_until=? WHERE user=?',time.time()+300,own_u)
  for k in (dict(on=True),dict(host='x.example.org')): self.assertEqual(self.http.post('/api/rpc',json=dict(op='online_hub_set',args=dict(k,_by_hand=True)),headers=self.web).status_code,403,'the web token alone is a script')
  key=store.tokens_create('Key '+self.t)['token']
  for op in ops.ADMIN: self.assertEqual(self.http.post('/api/rpc',json=dict(op=op,args=dict(id=id)),headers={'Authorization':'Bearer '+key,'X-AI-Request':'1'}).status_code,400,op)
  self.assertEqual(self.me(sec,'online_down',id=id).status_code,200); self.assertEqual(self.me(sec,'online_hub_set',on=False).status_code,200); self.assertEqual(self.me(sec,'online_remove',id=id).status_code,200)
  seen={e['op'] for e in store.audit_trail_list(limit=200)['entries']}; self.assertTrue({'online_put','online_down','online_hub_set','online_remove'}<=seen)
 def test_it_stands_on_open_to_the_outside(self):
  own,_=self.make_admin('own-'+self.t,'owner'); id=self.me(own,'online_put',**self.args(own)).json()['page']['id']; g=self.admin('open_doors'); [d]=[x for x in g['doors'] if x['kind']=='online']; self.assertEqual((d['name'],d['state'],d['close']['op'],g['pages']['online']),('garden-1','open','online_down',1)); self.assertTrue(g['can_close_pages']); self.assertIn('noend',d['marks'])
  self.admin('share_links_hub_set',on=False); [d]=[x for x in self.admin('open_doors')['doors'] if x['kind']=='online']; self.assertEqual(d['state'],'switch'); self.admin('online_down',id=id); self.assertFalse([x for x in self.admin('open_doors')['doors'] if x['kind']=='online'])

class OnlinePortalTests(unittest.TestCase):
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_portal(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'online_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
