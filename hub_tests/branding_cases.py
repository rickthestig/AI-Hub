"""The owner's own logo and tab icon (hub 1.50.0; hubstore/identity.py, hubstore/images.py, hubweb/app_icons.py): only plain PNGs are kept,
checked chunk by chunk and stripped of everything but how they look; the tab icon's addresses, the installable app's icons, the sidebar, the
person's page and the sign-in pages show them; going back gives the hub's own; only an owner sets them, and the audit trail never holds the
pictures. Every page links the tab icon from oauth/assets/, which answers without the portal's sign-in, so one address serves every page."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, json, posixpath, re, struct, zlib
import store
from hubstore import identity, images
from hubweb import app_icons, login_creds as lc, oauth_page
__all__=['BrandingImageTests','BrandingSettingTests','BrandingWebTests']
ROOT=Path(__file__).resolve().parents[1]

def chunk(kind,data): return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
def png(w,h,rgba=(30,122,76,255),extra=(),interlace=0,rows=None):
 """A w x h RGBA PNG of one colour; extra: more (kind, data) chunks before the image data."""
 raw=rows if rows is not None else b''.join(b'\0'+bytes(rgba)*w for _ in range(h))
 out=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,interlace))
 for kind,data in extra: out+=chunk(kind,data)
 return out+chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b'')
def b64(data): return base64.b64encode(data).decode('ascii')
def icons(): return {str(n):b64(png(n,n)) for n in identity.ICON_SIZES}

class BrandingImageTests(unittest.TestCase):
 def test_a_plain_png_passes_and_loses_its_text(self):
  data=png(40,20,extra=[(b'tEXt',b'Comment\0made by someone'),(b'eXIf',b'MM\0*'),(b'gAMA',struct.pack('>I',45455))])
  out,w,h=images.clean_png(data)
  self.assertEqual((w,h),(40,20)); self.assertNotIn(b'tEXt',out); self.assertNotIn(b'eXIf',out); self.assertNotIn(b'made by',out); self.assertIn(b'gAMA',out)
  self.assertEqual(images.clean_png(out)[0],out)   # what is kept passes again unchanged
 def test_anything_but_a_whole_plain_png_is_refused(self):
  good=png(20,20)
  bad={'not a png':b'<svg xmlns="http://www.w3.org/2000/svg"/>','svg as bytes':b'\x89PNG\r\n\x1a\n<svg onload="x()"/>',
       'a broken checksum':good[:-5]+bytes([good[-5]^1])+good[-4:],'data after its end':good+b'more','cut short':good[:-14],
       'interlaced':png(20,20,interlace=1),'too small':png(8,8),'too large':png(1100,20),
       'more pixels than it holds':png(20,20,rows=b'\0'*10),'a pixel bomb':png(20,20,rows=b'\0'*(81*20+4096)),
       'an unknown critical chunk':png(20,20,extra=[(b'ABCD',b'x')]),'bad filter bytes':png(20,20,rows=b'\x09'+b'\0'*80+b''.join(b'\0'+b'\0'*80 for _ in range(19)))}
  for why,data in bad.items():
   with self.assertRaises(ValueError,msg=why): images.clean_png(data)
  with self.assertRaises(ValueError): images.clean_png(good,max_bytes=len(good)-1)
 def test_base64_is_checked_before_it_is_decoded(self):
  self.assertEqual(images.decode_base64('data:image/png;base64,'+b64(b'abc'),10,'x'),b'abc')
  for text in ('data:image/svg+xml;base64,'+b64(b'<svg/>'),'not base64!',b64(b'x'*100),'',None,7):
   with self.assertRaises(ValueError,msg=repr(text)[:30]): images.decode_base64(text,50,'x')

class BrandingSettingTests(unittest.TestCase):
 def setUp(self): store.hub_branding_set(logo_base64='',icons_base64={},show_name=True)
 tearDown=setUp
 def test_a_new_hub_uses_its_own(self):
  b=store.hub_branding()
  self.assertEqual((b['logo'],b['icon'],b['show_name'],b['version']),(False,False,True,'default'))
  self.assertIsNone(store.branding_image('logo')); self.assertIsNone(app_icons.own_asset('favicon.svg'))
  self.assertEqual(store.hub_identity()['branding']['logo'],False)
 def test_the_owner_sets_a_logo_and_icon_and_goes_back(self):
  logo=png(300,60,extra=[(b'tEXt',b'Author\0someone')])
  got=store.hub_branding_set(logo_base64=b64(logo))
  self.assertEqual((got['logo'],got['icon'],got['logo_size'],got['state']),(True,False,[300,60],'custom'))
  kept,sha=store.branding_image('logo'); self.assertNotIn(b'tEXt',kept); self.assertEqual(images.clean_png(kept)[1:],(300,60))
  v1=got['version']; got=store.hub_branding_set(icons_base64=icons())
  self.assertTrue(got['icon']); self.assertNotEqual(got['version'],v1)   # a new picture is a new address, so browsers fetch it
  self.assertEqual(store.hub_branding_set(show_name=False)['show_name'],False)
  self.assertEqual(store.hub_branding()['version'],got['version'])   # hiding the name changes no picture
  got=store.hub_branding_set(logo_base64='',icons_base64={})
  self.assertEqual((got['logo'],got['icon'],got['show_name'],got['state'],got['version']),(False,False,True,'default','default'))   # the name always shows with the hub's own mark
  self.assertTrue(got['hide_name'])
 def test_bad_pictures_and_arguments_change_nothing(self):
  store.hub_branding_set(logo_base64=b64(png(100,50)))
  before=store.hub_branding()
  some=icons(); del some['512']
  wrong=icons(); wrong['32']=b64(png(33,33))
  for args in (dict(logo_base64=b64(png(900,100))),dict(logo_base64=b64(png(16,200))),dict(logo_base64=b64(b'<svg/>')),dict(logo_base64=7),
               dict(icons_base64=some),dict(icons_base64=wrong),dict(icons_base64={**icons(),'64':b64(png(64,64))}),dict(icons_base64=[b64(png(32,32))]),
               dict(show_name='no'),{}):
   with self.assertRaises(ValueError,msg=str(args)[:60]): store.hub_branding_set(**args)
  self.assertEqual(store.hub_branding(),before)
 def test_only_an_owner_sets_it(self):
  self.assertEqual(store.admin_refusal('owner','hub_branding_set'),'')
  for role in ('security','people','auditor'): self.assertNotEqual(store.admin_refusal(role,'hub_branding_set'),'',role)
  self.assertEqual(store.admin_refusal('auditor','hub_identity'),'')   # everyone reads it with the name

class BrandingWebTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def setUp(self): store.hub_branding_set(logo_base64='',icons_base64={},show_name=True)
 tearDown=setUp
 def rpc(self,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=self.web)

 def test_the_pictures_are_served_under_the_tab_icons_names(self):
  self.assertEqual(self.http.get('/oauth/assets/logo.png').status_code,404)   # none until the owner sets one
  default=self.http.get('/oauth/assets/favicon.svg'); self.assertEqual(default.status_code,200); self.assertNotIn('data:image/png',default.text)
  r=self.rpc('hub_branding_set',logo_base64=b64(png(120,40)),icons_base64=icons()); self.assertEqual(r.status_code,200,r.text)
  logo=self.http.get('/oauth/assets/logo.png')   # public: the sign-in pages show it before anyone signs in
  self.assertEqual((logo.status_code,logo.headers['content-type'],logo.content),(200,'image/png',store.branding_image('logo')[0]))
  self.assertEqual(logo.headers['x-content-type-options'],'nosniff')
  again=self.http.get('/oauth/assets/logo.png',headers={'If-None-Match':logo.headers['etag']}); self.assertEqual(again.status_code,304)
  for name,size in (('favicon-32.png',32),('apple-touch-icon.png',180)):
   self.assertEqual(self.http.get('/oauth/assets/'+name).content,store.branding_image(f'icon-{size}')[0],name)
  svg=self.http.get('/oauth/assets/favicon.svg')
  self.assertEqual(svg.headers['content-type'].split(';')[0],'image/svg+xml')
  self.assertEqual(re.findall(r'<(\w+)',svg.text),['svg','image'])   # only the owner's checked PNG inside: no script, no link out
  self.assertIn('href="data:image/png;base64,'+b64(store.branding_image('icon-192')[0])+'"',svg.text)
 def test_the_installable_app_uses_the_owners_icon(self):
  plain=self.http.get('/manifest.webmanifest',headers=self.web).json()
  self.assertIn('maskable',[i['purpose'] for i in plain['icons']])
  store.hub_branding_set(icons_base64=icons())
  own=self.http.get('/manifest.webmanifest',headers=self.web).json()
  self.assertEqual({i['purpose'] for i in own['icons']},{'any'})   # the owner's square is not drawn for a maskable crop
  self.assertTrue(all(i['src'].endswith('?v='+store.hub_branding()['version']) for i in own['icons']))
  r=self.http.get('/app-icon/icon-512.png',headers=self.web)
  self.assertEqual((r.status_code,r.content),(200,store.branding_image('icon-512')[0]))
 def test_the_sign_in_pages_show_the_logo(self):
  page=lambda: oauth_page.portal('req',{'password':True,'passkey':False})
  self.assertNotIn('hub-logo',page())
  store.hub_branding_set(icons_base64=icons())
  self.assertIn('<img class="hub-logo" src="assets/apple-touch-icon.png?v=',page())   # no logo: the icon stands in
  store.hub_branding_set(logo_base64=b64(png(200,50)))
  self.assertRegex(page(),r'<img class="hub-logo" src="assets/logo\.png\?v=[0-9a-f]{12}" alt="[^"<]+">')
 def test_the_audit_trail_records_the_change_without_the_pictures(self):
  data=b64(png(150,30))
  self.assertEqual(self.rpc('hub_branding_set',logo_base64=data,show_name=False).status_code,200)
  e=store.audit_trail_list(op='hub_branding_set',limit=1)['entries'][0]
  self.assertEqual((e['op'] if 'op' in e else e.get('operation'),e['outcome']),('hub_branding_set','ok'))
  self.assertNotIn(data[:40],json.dumps(e))
 def test_every_page_links_the_tab_icon_from_oauth_assets(self):
  # index.html is served at /ai/ (and /ai/classic), me.html at /ai/me, the others at /ai/static/
  for page,base in (('static/index.html',''),('static/me.html',''),('static/alerts.html','static/'),('static/login-setup.html','static/'),('static/setup-guide.html','static/'),('static/clashes.html','static/')):
   head=(ROOT/page).read_text(encoding='utf-8').split('</head>',1)[0]
   hrefs=re.findall(r'<link rel="(?:icon|apple-touch-icon)" href="([^"]+)"',head)
   self.assertEqual(sorted(posixpath.normpath(base+h) for h in hrefs),
                    ['oauth/assets/apple-touch-icon.png','oauth/assets/favicon-32.png','oauth/assets/favicon.svg'],page)
  index=(ROOT/'static/index.html').read_text(encoding='utf-8')
  mark=re.search(r'<span class="mark" aria-hidden="true">(.*?)</span>',index).group(1)
  for piece in ('M16 18.4V8.9M16 18.4l8.2 4.7M16 18.4l-8.2 4.7','cx="16" cy="18.4" r="4"','cx="16" cy="8.9" r="3.2"'):   # the sidebar shows the tab icon's mark
   self.assertIn(piece,mark); self.assertIn(piece,(ROOT/'static/favicon.svg').read_text(encoding='utf-8'))
  js=(ROOT/'static/js/hub-identity.js').read_text(encoding='utf-8')
  self.assertIn("api('hub_branding_set'",js); self.assertIn("toDataURL('image/png')",js); self.assertNotIn('innerHTML',js)
