"""Display choices for dates, times and money (hub 1.217.0; static/js/display.js, static/js/display-settings.js, docs/releases/1.217.0.md).
The formatting itself is checked in node (portal_tests/display_choices_test.js, run here). On the hub nothing new is stored: the choices are
one synced preference of the account (aihub-display, hubstore/accounts.py), so these cases check that the account store takes the value a
browser sends and keeps one per person on a hub for more than one person, that the pages load the scripts in the right order, and the few
server texts made neutral with it (a time zone example that was the owner's zone, two dates printed with English month names)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, os, re, shutil, subprocess, time, unittest
from pathlib import Path
import store
from hubstore import accounts as acc
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
from hub_tests.account_cases import clean
__all__=['DisplayChoicesPortalTests','DisplayChoicesAccountTests','DisplayChoicesPeopleTests','DisplayChoicesServerTextTests']
ROOT=Path(__file__).resolve().parents[1]
CHOICE=json.dumps(dict(clock='24',zone='Europe/Berlin',zoneName=True,lists='exact',week='sun',usd='code',cur='EUR',rate=0.92,rateDay='2026-12-21'),separators=(',',':'))

class DisplayChoicesPortalTests(unittest.TestCase):
 def node(self,name,env=None):
  if not shutil.which('node'): self.skipTest('node is not installed')
  test=ROOT/'portal_tests'/name
  r=subprocess.run(['node',str(test)],capture_output=True,text=True,timeout=180,env=dict(os.environ,**(env or {})))
  self.assertEqual(r.returncode,0,r.stdout+r.stderr); return r.stdout
 def test_display_choices_format_dates_times_and_money(self):
  """portal_tests/display_choices_test.js: every choice and function, zones with a fixed clock, the wrappers, week starts, money, the panel."""
  out=self.node('display_choices_test.js',dict(TZ='UTC'))
  self.assertRegex(out,r'Display choices: \d{3,} checks passed')
 def test_no_shared_script_calls_a_private_helper(self):
  self.node('private_names_test.js')   # display.js is shared on purpose: other scripts call fmtDateTime, fmtMoney and the rest
 def test_the_pages_load_the_scripts_in_order(self):
  index=(ROOT/'static'/'index.html').read_text(encoding='utf-8'); me=(ROOT/'static'/'me.html').read_text(encoding='utf-8')
  tag=lambda f: f'<script src="static/js/{f}" defer></script>'
  self.assertIn(tag('base.js')+tag('ask.js')+tag('display.js'),index)   # right after base.js and the in-portal questions (1.211.0): every later script may call it
  self.assertLess(index.index(tag('display.js')),index.index(tag('views.js'))); self.assertLess(index.index(tag('display-settings.js')),index.index(tag('settings-page.js')))
  self.assertEqual((index.count(tag('display.js')),index.count(tag('display-settings.js'))),(1,1))
  self.assertLess(me.index(tag('display.js')),me.index(tag('me.js'))); self.assertLess(me.index(tag('me.js')),me.index(tag('display-settings.js')))
  self.assertIn('id="me-display-panel"',me); self.assertIn('id="me-display"',me)
  self.assertIn('<script src="js/display.js" defer></script>',(ROOT/'static'/'alerts.html').read_text(encoding='utf-8'))
  self.assertIn('displaySettingsBuild()',(ROOT/'static'/'js'/'settings-page.js').read_text(encoding='utf-8'))
  self.assertIn("'aihub-display'",(ROOT/'static'/'js'/'prefs-sync.js').read_text(encoding='utf-8'))
  self.assertIn('/* ---- Dates, times and money (hub 1.217.0) ---- */',(ROOT/'static'/'style.css').read_text(encoding='utf-8'))
 def test_the_scripts_set_text_only_and_stay_neutral(self):
  for name in ('display.js','display-settings.js'):
   js=(ROOT/'static'/'js'/name).read_text(encoding='utf-8')
   for bad in ('innerHTML','eval(','document.write','style="'): self.assertNotIn(bad,js,name)
   for owner in ('eg-server','/home/eg','Erek','Jobsite','funnypc','America/Chicago'): self.assertNotIn(owner,js,name)
  css=(ROOT/'static'/'style.css').read_text(encoding='utf-8'); block=css[css.index('/* ---- Dates, times and money (hub 1.217.0) ---- */'):]
  self.assertNotRegex(block,r'#[0-9a-fA-F]{3,8}\b|rgba?\(')   # the look's own variables, never a colour written out
 def test_the_bundle_serves_the_new_scripts(self):
  import server
  files=server._core_js_files((ROOT/'static'/'index.html').read_text(encoding='utf-8'))
  self.assertIn('js/display.js',files); self.assertIn('js/display-settings.js',files)
  self.assertEqual(files.index('js/display.js'),files.index('js/base.js')+2)   # base.js, ask.js (1.211.0), display.js

class DisplayChoicesAccountTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app); cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self): single(); clean(); self.addCleanup(clean)
 def rpc(self,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=self.web)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_the_account_keeps_the_choices_and_hands_them_to_another_browser(self):
  self.assertTrue(acc.ACC_NAME_RE.fullmatch('aihub-display')); self.assertLess(len(CHOICE),acc.ACC_VALUE_MAX)
  a=self.ok(self.rpc('account_prefs_set',changes={'aihub-display':CHOICE},base=0,device='portal'))
  self.assertEqual(a['prefs'],{'aihub-display':CHOICE})
  other=self.ok(self.rpc('account_prefs_get',since=0))   # a second browser signing in to the same account
  self.assertEqual(json.loads(other['prefs']['aihub-display'])['zone'],'Europe/Berlin')
  # Back to the defaults removes the value everywhere: the other browser is told to drop it.
  b=self.ok(self.rpc('account_prefs_set',changes={'aihub-display':None},base=a['seq']))
  self.assertEqual(self.ok(self.rpc('account_prefs_get',since=a['seq']))['prefs'],{'aihub-display':None}); self.assertGreater(b['seq'],a['seq'])
  self.assertEqual(self.ok(self.rpc('account_prefs_get',since=0))['prefs'],{})
 def test_a_value_that_is_not_short_plain_text_is_refused(self):
  for bad in ('x'*(acc.ACC_VALUE_MAX+1),'line\nbreak',7,{'clock':'24'}):
   self.assertEqual(self.rpc('account_prefs_set',changes={'aihub-display':bad}).status_code,400,str(bad)[:30])

class DisplayChoicesPeopleTests(AdminBase):
 def setUp(self): super().setUp(); clean(); self.addCleanup(clean)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_each_person_has_their_own_display_choices(self):
  a=self.session('da-'+self.t); b=self.session('db-'+self.t)
  self.ok(self.me(a,'me_prefs_set',changes={'aihub-display':CHOICE},base=0))
  self.assertEqual(self.ok(self.me(a,'me_prefs_get'))['prefs'],{'aihub-display':CHOICE})
  self.assertEqual(self.ok(self.me(b,'me_prefs_get'))['prefs'],{})   # another person keeps their own (here: none yet)
  self.assertEqual(self.admin('account_prefs_get')['prefs'],{})   # and so does the hub's own account
  mine=json.dumps(dict(clock='12',usd='us'),separators=(',',':'))
  self.ok(self.me(b,'me_prefs_set',changes={'aihub-display':mine},base=0))
  self.assertEqual(self.ok(self.me(a,'me_prefs_get'))['prefs'],{'aihub-display':CHOICE}); self.assertEqual(self.ok(self.me(b,'me_prefs_get'))['prefs'],{'aihub-display':mine})

class DisplayChoicesServerTextTests(unittest.TestCase):
 def test_time_zone_examples_are_not_one_persons_zone(self):
  for name in ('chat_actions','plugins','maint_tests','deps','memory_check','routines','weekly_digest'):
   src=(ROOT/'hubstore'/f'{name}.py').read_text(encoding='utf-8')
   raised=[l for l in src.splitlines() if 'raise ValueError' in l and 'such as' in l and 'time zone' in l]
   self.assertTrue(raised,name)
   for l in raised: self.assertNotIn('America/Chicago',l,name); self.assertIn('such as Europe/Berlin or America/New_York',l,name)
  with self.assertRaisesRegex(ValueError,'Europe/Berlin or America/New_York'): store.routine_save(name='Display zone '+tag(),prompt='x',schedule='every 1h',tz='not a zone!')
 def test_the_share_page_prints_iso_dates(self):
  from hubweb import share_web
  self.assertEqual(share_web._date(1798000000),'2026-12-23'); self.assertEqual(share_web._date(0),'')
  self.assertNotIn("'%b",(ROOT/'hubweb'/'share_web.py').read_text(encoding='utf-8'))
  self.assertNotIn("' on %b %d'",(ROOT/'hubstore'/'board.py').read_text(encoding='utf-8'))
