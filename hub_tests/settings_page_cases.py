"""Settings pages and tabs (hub 1.27.0, static/js/settings-page.js): the hub's Settings page (General, Security, Projects), a Settings tab on
every project, and tabs over the crowded Connect devices and Skills views. Both portal pages carry the same pieces; the access settings and the
portal audit log moved to Settings, Security, and a project's access and limits to its Settings tab, with notes where they were."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import re
import store
from hubstore import project_state as ps
from hubweb import login_creds as lc, operations
__all__=['SettingsPageTests']
ROOT=Path(__file__).resolve().parents[1]
PAGES=('static/index.html',)   # /classic is made from it (hubweb/portal_look.classic_page)
def read(name): return (ROOT/name).read_text(encoding='utf-8')
class SettingsPageTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def rpc(self,op,h,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=h)

 def test_both_pages_have_the_settings_page_and_a_settings_tab_per_project(self):
  for name in PAGES:
   text=read(name)
   for part in ('<section id="settings-view" class="view" hidden></section>','id="settings-all"','id="settings-tab"','id="tab-settings"','id="pane-settings"',
                'id="project-access"','id="state-settings-home"','id="settings-archive"','id="settings-delete"','data-pane-link="settings"'):
    self.assertEqual(text.count(part),1,(name,part))
   tab=next(l for l in text.splitlines() if 'id="tab-settings"' in l)
   self.assertIn('role="tab"',tab); self.assertIn('aria-controls="pane-settings"',tab); self.assertIn('data-pane="settings"',tab)
   pane=next(l for l in text.splitlines() if 'id="pane-settings"' in l)
   self.assertIn('id="project-access"',pane); self.assertIn('role="tabpanel"',pane)   # access and limits left Handoff for the project's Settings tab
   self.assertNotIn('<summary>Project access and limits</summary>',text)
   self.assertNotIn('id="audit-list"',text)   # Settings, Security builds the audit log
   self.assertEqual(text.count('data-settings-link="security"'),3,name)   # the notes where the audit log and the hub-wide access settings were, and the project's secret checks
   menu=text[text.index('id="settings-menu"'):]; menu=menu[:menu.index('</div>')]
   self.assertLess(menu.index('id="settings-all"'),menu.index('id="theme-toggle"'),name)   # All settings opens the menu
   order=[text.index('static/js/'+s) for s in ('connections.js','skills.js','prompt-handoffs.js','hub-identity.js','settings-page.js')]+[text.index('static/app.js')]
   self.assertEqual(order,sorted(order),name)   # after the scripts whose panels it moves, before app.js
  self.assertIn("'settings-all'",read('static/app.js'))

 def test_the_script_builds_the_tabs_and_older_pieces_follow(self):
  js=read('static/js/settings-page.js')
  for part in ("[['general','General'],['security','Security'],['approvals','Approvals'],['projects','Projects'],['teamwork','Teamwork'],['people','People'],['data','Data'],['updates','Updates']]","api('teamwork_settings')","api('teamwork_settings_set',","viewTabs('connections'","viewTabs('skills'",
               "['computers','Computers'],['add','Add a computer'],['apps','Apps'],['tasks','Tasks']","['library','Library'],['add','Add skills'],['sharing','Who gets which']",
               "access.id='security-access'","list.id='audit-list'","form.id='defaults-form'","api('project_state_defaults_get')","api('project_state_defaults',",
               'function revealIn(','function openHubSettings(',"$('settings-tab')"):
   self.assertIn(part,js)
  for panel in ('prompt-handoffs','task-inbox','routines','computers-panel','now-devices','computer-activity','skill-subs-panel'):
   self.assertIn("'"+panel+"'",js)   # panels other scripts add later find their tab by id
  self.assertIn("$('security-access')",read('static/js/connections.js'))   # the access settings go to Settings, Security
  self.assertNotIn("api('audit_list')",read('static/js/status.js'))
  self.assertIn("$('state-settings-home')",read('static/js/state.js'))
  self.assertIn("$('settings-archive')",read('static/js/actions.js'))
  self.assertIn('revealIn(field)',read('static/js/projects.js'))   # "/" shows the tab that holds the filter
  views=read('static/js/views.js')
  self.assertIn("settings:['','Settings','']",views); self.assertIn("'status','settings']",views)
  palette=read('static/ui/command-palette.js')
  self.assertIn('window.openHubSettings',palette); self.assertIn('window.revealIn',palette)
  layout=read('portal_tests/layout_check.py')
  self.assertIn("'handoff', 'settings')",layout); self.assertIn('#settings-all',layout); self.assertIn("subtabs('settings-tabs'",layout)
  css=read('static/settings-menu.css'); self.assertIn('.tab-off{display:none!important}',css)
  self.assertIn('@media (max-width:760px){.subnav{flex-wrap:wrap}',css)   # six project tabs wrap on a phone instead of running off the window

 def test_reading_the_state_defaults_is_the_owners_and_changes_nothing(self):
  self.assertIn('project_state_defaults_get',operations.ADMIN); self.assertNotIn('project_state_defaults_get',operations.OPS)
  self.assertIn('project_state_defaults_get',operations.UNAUDITED); self.assertNotIn('project_state_defaults',operations.UNAUDITED)
  before=len(store.audit_list())
  got=self.rpc('project_state_defaults_get',self.web)
  self.assertEqual(got.status_code,200,got.text); self.assertEqual(got.json(),{'project_id':'*','settings':ps.DEFAULTS})
  self.assertEqual(len(store.audit_list()),before)   # a read is not written to the audit log
  try:
   store.project_state_defaults(merge='on_save',recent=5)
   self.assertEqual(self.rpc('project_state_defaults_get',self.web).json()['settings'],{**ps.DEFAULTS,'merge':'on_save','recent':5})
  finally: store.project_state_defaults(merge=ps.DEFAULTS['merge'],recent=ps.DEFAULTS['recent'])
  key=store.tokens_create('outsider '+tag())
  self.assertNotEqual(self.rpc('project_state_defaults_get',{'Authorization':'Bearer '+key['token']}).status_code,200)   # a key cannot read the owner's page
  self.assertEqual(self.http.post('/api/rpc',json={'op':'project_state_defaults_get','args':{}}).status_code,401)
 def test_portal_scripts_share_no_top_level_name(self):
  # Both portal pages load their classic scripts into one global scope: a const, let or class that shares a top-level name with another
  # script's declaration stops the later script from running at all (revision 201's deploy gate caught openSettings this way).
  decl=re.compile(r'^(?:async\s+)?(const|let|var|class|function\*?)\s+([A-Za-z_$][\w$]*)',re.M)
  for page in PAGES:
   srcs=[s for s in re.findall(r'<script(?![^>]*type="module")[^>]*\ssrc="([^"]+)"',read(page)) if not s.startswith('http')]
   self.assertIn('static/js/settings-page.js',srcs)
   seen={}
   for src in srcs:
    for kind,name in decl.findall(read(src.split('?')[0])):
     kind='function' if kind.startswith('function') else kind
     if name in seen:
      first=seen[name]
      self.assertFalse({'const','let','class'}&{first[0],kind},f'{page}: {name} is declared in {first[1]} ({first[0]}) and {src} ({kind})')
     else: seen[name]=(kind,src)

 def test_the_address_keeps_the_place_and_sign_ins_come_back_to_it(self):
  """hub 1.53.0: static/js/route.js writes the view, project and tab after the # and opens them again when the page loads; the step-up popups
  (base.js stepUp, me.js) and the sign-in after a session ends pass the whole address, # included, as next."""
  for page in PAGES:
   text=read(page)
   order=[text.index('static/js/'+s) for s in ('views.js','detail.js','settings-page.js','route.js')]+[text.index('static/app.js')]
   self.assertEqual(order,sorted(order),page)   # after the functions it watches, before app.js starts it
  self.assertIn('routeStart()',read('static/app.js'))
  route=read('static/js/route.js')
  for kind,name in re.findall(r'^(?:async\s+)?(const|let|var|class|function)\s+([A-Za-z_$][\w$]*)',route,re.M): self.assertTrue(name.startswith('route'),name)
  base=read('static/js/base.js')
  self.assertIn('location.pathname+location.hash',base); self.assertIn("oauth/portal?next='+stepUpBack()",base)
  self.assertIn('location.pathname+location.hash',read('static/js/me.js'))
  import shutil; node=shutil.which('node')
  if not node: self.skipTest('node is not installed')
  import subprocess
  r=subprocess.run([node,str(ROOT/'portal_tests'/'route_test.js'),str(ROOT/'static'/'js'/'route.js')],capture_output=True,text=True,timeout=60)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
