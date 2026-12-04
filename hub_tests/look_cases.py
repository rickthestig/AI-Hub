"""Portal look (hubweb/portal_look.py): animated (default) or classic, picked in first-run setup or in the portal; "/" always serves the same page."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubweb import first_run, login_creds as lc, portal_look
__all__=['PortalLook']
CODE='ABCDE-FGHJK-MNPQR-STUVW'
ROOT=Path(__file__).resolve().parents[1]
class PortalLook(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def setUp(self):
  with store.connect() as c:
   for t in ('login_secrets','login_passkeys','login_failures','login_ip_failures','portal_sessions'): c.execute(f'DELETE FROM {t}')
 def rpc(self,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=self.web)
 def test_the_portal_switches_between_the_two_looks(self):
  self.assertEqual(self.rpc('portal_look').json(),{'look':'animated','looks':['animated','classic']})
  self.assertEqual(self.rpc('portal_look_set',look='classic').json()['look'],'classic'); self.assertEqual(portal_look.get(),'classic')
  self.assertEqual(self.rpc('portal_look_set',look='sparkly').status_code,400); self.assertEqual(portal_look.get(),'classic')
  self.assertEqual(self.http.post('/api/rpc',json={'op':'portal_look','args':{}}).status_code,401)   # the portal's setting: no key, no answer
 def test_home_serves_the_same_page_whatever_the_look(self):
  page=(ROOT/'static/index.html').read_bytes()
  for look in portal_look.LOOKS:
   portal_look.portal_look_set(look); self.assertEqual(self.http.get('/',headers=self.web).content,page)   # the deploy check compares "/" with static/index.html
  self.assertIn(b'static/js/look.js',page); self.assertNotIn(b'static/ui/',page.replace(b'static/ui/ (built',b''))   # look.js adds the layers, not the page
  classic=self.http.get('/classic',headers=self.web); self.assertEqual(classic.status_code,200)
  self.assertEqual(classic.content,portal_look.classic_page(page.decode('utf-8')).encode('utf-8'))   # made from the main page, so it has every panel
  self.assertNotIn(b'static/ui/',classic.content); self.assertNotIn(b'look.js',classic.content); self.assertNotIn(b'id="look-toggle"',classic.content)
  self.assertFalse((ROOT/'static/classic.html').exists())   # no hand-kept copy to fall behind
  self.assertEqual(self.http.get('/classic').status_code,401)   # needs the portal sign-in, like "/"
 def test_the_classic_view_is_the_main_page_without_the_look_layers(self):
  page=(ROOT/'static/index.html').read_text(encoding='utf-8')
  classic=portal_look.classic_page(page)
  self.assertNotIn('look.js',classic); self.assertNotIn('look-toggle',classic); self.assertNotIn('<!-- Portal look',classic)
  self.assertEqual(classic.count('<'),page.count('<')-5)   # the script and the button (two tags each) and the note, nothing else
  for part in ('id="settings-toggle"','id="computers-panel"','id="memory-summary"','id="removal-guard"','static/app.js'): self.assertIn(part,classic)   # the panels are all there
  with self.assertRaises(RuntimeError): portal_look.classic_page(page.replace('<script src="static/js/look.js" defer></script>',''))   # a changed index.html is noticed by this test, not by a visitor
 def test_first_run_setup_records_the_chosen_look(self):
  folder=Path(tempfile.mkdtemp()); (folder/'setup-code').write_text(CODE)
  with unittest.mock.patch.dict(os.environ,{'AI_SETUP_CODE_FILE':str(folder/'setup-code')}):
   step=lambda **body: self.http.post('/oauth/setup/look',json=body,headers={'Origin':lc.ORIGIN,'X-Real-IP':'10.0.0.9'})
   self.assertEqual(step(look='classic').status_code,403)   # the setup code is needed, as for every step
   self.assertEqual(step(code=CODE,look='plain').status_code,400)
   r=step(code=CODE,look='classic'); self.assertEqual(r.status_code,200,r.text); self.assertEqual(portal_look.get(),'classic')
   self.assertTrue(first_run.is_open())   # choosing a look is not a sign-in: setup stays open until one exists
  self.assertIn('id="s-look"',(ROOT/'hubweb/setup_page.py').read_text())
