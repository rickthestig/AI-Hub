"""The hub's name, public address and sidebar links (hubstore/identity.py): one owner setting for the name and the links, one default address,
and every page shows the same name."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import ast, re
import store
from hubstore import identity
from hubweb import login_creds as lc, oauth_page, oauth_store, operations, setup_page
__all__=['HubIdentityTests']
ROOT=Path(__file__).resolve().parents[1]
PAGES=('static/index.html',)   # /classic is made from it (hubweb/portal_look.classic_page)
class HubIdentityTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def setUp(self): store.hub_identity_set(name='',links=[])
 tearDown=setUp
 def rpc(self,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=self.web)

 def test_a_new_hub_has_the_default_name_and_no_links(self):
  got=self.rpc('hub_identity').json()
  self.assertEqual((got['name'],got['custom_name'],got['links'],got['origin']),(store.DEFAULT_NAME,False,[],lc.ORIGIN))
  self.assertEqual(store.DEFAULT_NAME,'AI Hub')   # the tests run without AI_HUB_NAME
  self.assertEqual(self.http.post('/api/rpc',json={'op':'hub_identity','args':{}}).status_code,401)   # the portal's setting: no key, no answer
  self.assertIn('hub_identity',operations.UNAUDITED); self.assertNotIn('hub_identity_set',operations.UNAUDITED)

 def test_the_owner_renames_the_hub_and_can_go_back(self):
  got=self.rpc('hub_identity_set',name='  Cairn   lab ').json()
  self.assertEqual((got['name'],got['custom_name']),('Cairn lab',True)); self.assertEqual(store.hub_name(),'Cairn lab')
  self.assertEqual(self.rpc('hub_identity_set',name='').json()['name'],store.DEFAULT_NAME)
  self.assertFalse(store.hub_identity_set(name=store.DEFAULT_NAME)['custom_name'])   # the default typed in full is the default
  for bad in ('x'*41,'two\nlines','tab\there',7):
   self.assertEqual(self.rpc('hub_identity_set',name=bad).status_code,400,bad)
  self.assertEqual(store.hub_name(),store.DEFAULT_NAME)
  self.assertEqual(self.rpc('hub_identity_set').status_code,400)   # nothing to change

 def test_sidebar_links_take_site_paths_and_web_addresses_only(self):
  good=[{'label':' Server   monitor ','url':'/fleet/'},{'label':'Grafana','url':'https://grafana.example/d/1?refresh=5s#top'},{'label':'LAN','url':'http://192.168.1.5:3000/'}]
  got=store.hub_identity_set(links=good)['links']
  self.assertEqual(got[0],{'label':'Server monitor','url':'/fleet/'}); self.assertEqual([l['url'] for l in got[1:]],[good[1]['url'],good[2]['url']])
  for url in ('javascript:alert(1)','JaVaScRiPt:alert(1)','//evil.example/','data:text/html,x','ftp://files.example/','https://user:pw@example.com/',
              'relative/path','/a path','/a"b','https://','mailto:me@example.com','/x\\y','https://example.com/<x>',''):
   r=self.rpc('hub_identity_set',links=[{'label':'x','url':url}]); self.assertEqual(r.status_code,400,url)
  for label in ('','  ','x'*41,'a\nb'):
   self.assertEqual(self.rpc('hub_identity_set',links=[{'label':label,'url':'/ok/'}]).status_code,400,repr(label))
  self.assertEqual(self.rpc('hub_identity_set',links=[{'label':'x','url':'/x/'}]*(identity.MAX_LINKS+1)).status_code,400)
  self.assertEqual(self.rpc('hub_identity_set',links='/fleet/').status_code,400)
  self.assertEqual(store.hub_identity()['links'],got)   # nothing above changed them

 def test_name_and_links_change_independently(self):
  store.hub_identity_set(name='Switchboard',links=[{'label':'Docs','url':'/docs/'}])
  self.assertEqual(store.hub_identity_set(links=[])['name'],'Switchboard')
  store.hub_identity_set(links=[{'label':'Docs','url':'/docs/'}])
  self.assertEqual(store.hub_identity_set(name='')['links'],[{'label':'Docs','url':'/docs/'}])

 def test_only_a_hub_that_already_had_projects_starts_with_the_old_link(self):
  for had,want in ((False,[]),(True,identity.LEGACY_LINKS)):
   c=sqlite3.connect(':memory:')
   c.executescript('CREATE TABLE projects(id TEXT PRIMARY KEY);CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);')
   if had: c.execute("INSERT INTO projects VALUES('p1')")
   identity.seed_sidebar_links(c); self.assertEqual(json.loads(c.execute("SELECT value FROM meta WHERE key='sidebar_links'").fetchone()[0]),want)
   c.execute("UPDATE meta SET value='[]'"); identity.seed_sidebar_links(c)   # once only: the owner's later choice stays
   self.assertEqual(c.execute("SELECT value FROM meta WHERE key='sidebar_links'").fetchone()[0],'[]'); c.close()
  with store.connect() as c: c.execute("UPDATE meta SET value='not json' WHERE key='sidebar_links'")
  self.assertEqual(store.hub_identity()['links'],[])   # a damaged value shows no links rather than failing the portal

 def test_the_sign_in_consent_and_setup_pages_use_the_name(self):
  store.hub_identity_set(name='Cairn <lab>')
  page=oauth_page.portal('req',{'password':True,'passkey':False})
  self.assertIn('<title>Sign in · Cairn &lt;lab&gt;</title>',page); self.assertIn('<h1>Sign in to Cairn &lt;lab&gt;</h1>',page); self.assertNotIn('AI Hub',page)
  page=oauth_page.consent('req','Claude Duet','claude.ai',{'password':True,'passkey':True})
  self.assertIn('<h1>Connect to Cairn &lt;lab&gt;</h1>',page); self.assertNotIn('AI Hub',page)
  self.assertIn('<h1>Set up Cairn &lt;lab&gt;</h1>',setup_page.page(True)); self.assertIn('<h1>Cairn &lt;lab&gt; is set up</h1>',setup_page.page(False))
  self.assertNotIn('AI Hub',setup_page.page(True)+setup_page.JS)
  self.assertEqual(oauth_store.metadata_protected_resource()['resource_name'],'Cairn <lab>')
  self.assertEqual(lc.passkey_options()['rp_name'],'Cairn <lab>')
  before=lc._get('totp')
  try: self.assertIn('issuer=Cairn%20%3Clab%3E',lc.totp_begin()['uri'])
  finally:   # totp_begin saved an unconfirmed secret: put back what was there
   if before: lc._put('totp',before)
   else:
    with store.connect() as c: c.execute("DELETE FROM login_secrets WHERE kind='totp'")

 def test_the_portal_pages_carry_the_default_name_and_no_fixed_links(self):
  for name in PAGES:
   text=(ROOT/name).read_text(encoding='utf-8')
   self.assertIn('<title>AI Hub</title>',text,name); self.assertIn('<span id="hub-name">AI Hub</span>',text,name)
   self.assertNotIn('/fleet/',text,name); self.assertNotIn('AI Workspace',text,name)
   self.assertLess(text.index('static/js/hub-identity.js'),text.index('static/app.js'),name)   # base.js first, app.js (which orders the menu) after
  self.assertIn("'identity-toggle'",(ROOT/'static/app.js').read_text(encoding='utf-8'))
  js=(ROOT/'static/login-setup.js').read_text(encoding='utf-8')   # Sign-in and passkeys: the tab title and a new passkey's name follow the setting
  self.assertIn("api('hub_identity')",js); self.assertIn("displayName:o.rp_name+' operator'",js); self.assertNotIn('AI Hub operator',js)

 def test_one_default_address_for_every_part(self):
  import device_bundle
  self.assertEqual((self.server.ORIGIN,oauth_store.ORIGIN,lc.ORIGIN,device_bundle.ORIGIN),(store.ORIGIN,)*4)
  self.assertEqual(device_bundle.CLIENT_DEFAULT,store.DEFAULT_ORIGIN+'/ai')
  self.assertEqual(self.server.mcp.name,store.DEFAULT_NAME)
  for name in ('server.py','device_bundle.py','hubweb/oauth_store.py','hubweb/login_creds.py'):
   self.assertNotIn("os.environ.get('PUBLIC_ORIGIN'",(ROOT/name).read_text(encoding='utf-8'),name)   # read in hubstore/identity.py only

 @unittest.skipUnless((ROOT/'release/build_package.py').is_file(),'a package does not ship its build script')
 def test_the_package_gets_its_own_address_and_no_old_link(self):
  build=(ROOT/'release/build_package.py').read_text(encoding='utf-8')
  swaps=dict(re.findall(r'replace_once\(p\.read_text\(\),"((?:DEFAULT_ORIGIN|LEGACY_LINKS)=[^"]*)","([^"]*)"\)',build))
  self.assertEqual(list(swaps),["LEGACY_LINKS=[{'label':'Server monitor','url':'/fleet/'}]"],swaps)   # the address is neutral in the source itself (hub 1.85.0)
  text=(ROOT/'hubstore/identity.py').read_text(encoding='utf-8')
  for old,new in swaps.items(): self.assertEqual(text.count(old),1,old); text=text.replace(old,new)
  value=lambda name: ast.literal_eval(re.search('^'+name+'=(.+)$',text,re.M).group(1))
  self.assertEqual(value('DEFAULT_ORIGIN')+'/ai',re.search(r"^LOCAL='([^']+)'",build,re.M).group(1))   # the packaged client files' default hub
  self.assertEqual(store.DEFAULT_ORIGIN,'http://localhost:8080')   # the source's own default: a hub on this computer, never a real installation
  self.assertEqual(value('LEGACY_LINKS'),[])
