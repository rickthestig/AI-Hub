"""Hub 1.111.0: alerts in the AI Hub desktop app (hubstore/notify_desktop.py, hubweb/desktop_web.py, the desktop parts of static/alerts.js and
static/js/me-alerts.js). The app fetches what the hub kept for it with a token it was handed once; nothing here reaches a real service."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import hashlib
import unittest
import store
from hubstore import notify as _nt, notify_desktop as _nd, notify_send as _ns
from hubstore.policy import Forbidden
from hub_tests.alerts_people_cases import AlertBase
from hub_tests.notify_cases import SLACK
from hub_tests.teamwork_users_cases import single
__all__=['DesktopAlertTests','DesktopPersonAlertTests','DesktopAlertServerTests','DesktopAppSourceTests']
ROOT=Path(__file__).resolve().parents[1]
INSTALL='app-0123456789abcdef'

class DesktopAlertTests(AlertBase):
 def reset(self):
  super().reset()
  with store.connect() as c: c.execute('DELETE FROM notify_desktop_inbox'); c.execute('DELETE FROM notify_desktop_seen')
 def test_an_app_gets_a_token_once_and_the_hub_keeps_only_its_hash(self):
  for bad in ('','short','has space in it!',None,'x'*65):
   with self.subTest(install=bad), self.assertRaisesRegex(ValueError,'desktop app'): store.notify_desktop_add(bad)
  t=store.notify_desktop_add(INSTALL,name='Work laptop')
  self.assertTrue(t['token'].startswith('aid_')); self.assertEqual((t['kind'],t['name'],t['where']),('desktop','Work laptop','the AI Hub app on that computer'))
  self.assertEqual(t['fingerprint'],hashlib.sha256(INSTALL.encode()).hexdigest()[:16])
  self.assertEqual(t['events'],[e for e in _nt.NT_EVENTS if e not in _nt.NT_OPT_IN])
  with store.connect() as c: row=c.execute('SELECT * FROM notify_targets WHERE id=?',(t['id'],)).fetchone()
  self.assertEqual(row['endpoint'],'desktop:'+hashlib.sha256(t['token'].encode()).hexdigest())   # never sealed, never the token itself
  settings=json.dumps(store.notify_settings()); self.assertNotIn(t['token'],settings); self.assertNotIn('token',[k for x in store.notify_settings()['targets'] for k in x])
  [view]=store.notify_settings()['targets']; self.assertIsNone(view['seen'])
  self.assertIsNone(store.desktop_alerts('aid_'+'x'*43)); self.assertIsNone(store.desktop_alerts('')); self.assertIsNone(store.desktop_alerts(None))
  got=store.desktop_alerts(t['token'],app='1.111.0 (windows)')
  self.assertEqual((got['alerts'],got['next'],got['poll'],got['name'],got['paused'],got['on']),([],0,_nd.ND_POLL,'Work laptop',False,False))
  [view]=store.notify_settings()['targets']; self.assertEqual(view['seen']['app'],'1.111.0 (windows)')
 def test_the_app_fetches_what_it_chose_like_a_phone_and_nothing_old(self):
  t=store.notify_desktop_add(INSTALL,events=['asking','deploys']); store.notify_configure(enabled=True)
  store.notify_event('deploys','Deploy failed on old work','Before the app looked'); self.flush()
  start=store.desktop_alerts(t['token']); self.assertEqual(start['alerts'],[])   # a new app starts from now
  store.notify_event('asking','Claude on laptop is waiting','In project X'); store.notify_event('handoffs','Not chosen'); self.flush()
  got=store.desktop_alerts(t['token'],after=start['next'])
  [a]=got['alerts']
  self.assertEqual((a['title'],a['body'],a['event']),('Claude on laptop is waiting','In project X','asking')); self.assertTrue(a['tag'].startswith('asking:'))
  self.assertGreater(got['next'],start['next']); self.assertEqual(store.desktop_alerts(t['token'],after=got['next'])['alerts'],[])
  [view]=store.notify_settings()['targets']; self.assertTrue(view['last_ok'])
  store.notify_event('approvals','A save waits for your yes',open='#approvals'); self.flush()   # not chosen
  self.assertEqual(store.desktop_alerts(t['token'],after=got['next'])['alerts'],[])
  store.notify_target_set(t['id'],events=['approvals'],quiet='22:00-07:00'); store.notify_event('approvals','A save waits for your yes'); self.flush()
  [b]=store.desktop_alerts(t['token'],after=got['next'])['alerts']
  self.assertEqual((b['open'],b['quiet']),('#approvals','22:00-07:00'))
  self.assertEqual(self.sent,[])   # nothing was posted anywhere
 def test_the_same_app_again_gets_a_new_token_and_keeps_its_choices(self):
  t=store.notify_desktop_add(INSTALL,events=['asking'])
  again=store.notify_desktop_add(INSTALL)
  self.assertEqual((again['id'],again['events']),(t['id'],['asking'])); self.assertNotEqual(again['token'],t['token'])
  self.assertIsNone(store.desktop_alerts(t['token'])); self.assertIsNotNone(store.desktop_alerts(again['token']))
  other=store.notify_desktop_add('another-install-id'); self.assertNotEqual(other['id'],t['id'])
  self.assertEqual(len(store.notify_settings()['targets']),2)
 def test_an_app_keeps_the_newest_alerts_of_a_day_and_removing_it_ends_them(self):
  t=store.notify_desktop_add(INSTALL,events=['asking']); store.notify_configure(enabled=True)
  start=store.desktop_alerts(t['token'])['next']
  row={'id':t['id']}
  for i in range(_nd.ND_KEEP+5): _nd.nd_keep(row,'notify_targets',{'title':f'n{i}','body':'','event':'asking','tag':'x'})
  got=store.desktop_alerts(t['token'],after=start)['alerts']
  self.assertEqual(len(got),_nd.ND_KEEP); self.assertEqual(got[-1]['title'],f'n{_nd.ND_KEEP+4}')
  with store.connect() as c: c.execute('UPDATE notify_desktop_inbox SET at=at-? WHERE target=?',(_nd.ND_TTL+5,t['id']))
  self.assertEqual(store.desktop_alerts(t['token'],after=start)['alerts'],[])
  store.notify_target_set(t['id'],enabled=False); self.assertTrue(store.desktop_alerts(t['token'])['paused'])
  store.notify_target_remove(t['id']); self.assertIsNone(store.desktop_alerts(t['token']))
  with store.connect() as c:
   self.assertEqual(c.execute('SELECT COUNT(*) FROM notify_desktop_inbox WHERE target=?',(t['id'],)).fetchone()[0],0)
 def test_a_test_alert_reaches_the_app_and_chat_still_cannot_have_quiet_hours(self):
  t=store.notify_desktop_add(INSTALL); start=store.desktop_alerts(t['token'])['next']
  [r]=store.notify_test(t['id'])['results']; self.assertTrue(r['ok'])
  [a]=store.desktop_alerts(t['token'],after=start)['alerts']; self.assertEqual(a['event'],'test')
  hook=store.notify_webhook_add('slack',SLACK)
  with self.assertRaisesRegex(ValueError,'Quiet hours'): store.notify_target_set(hook['id'],quiet='22:00-07:00')
  from hubstore import project_secrets
  if hasattr(project_secrets,'plain_secrets_seal'): project_secrets.plain_secrets_seal(force=True)
  self.assertIsNotNone(store.desktop_alerts(t['token']))   # sealing old plain addresses leaves the app's hash alone

class DesktopPersonAlertTests(AlertBase):
 """A multi-user hub where Sam has the desktop app."""
 def setUp(self):
  self.addCleanup(single); super().setUp(); t=self.t
  store.hub_mode_set('multi')
  u=store.person_add(f'Sam {t}','member'); self.sam=u['id']; self.key=store.tokens_create(f'sam laptop {t}',u['id'])['id']
 def reset(self):
  super().reset()
  with store.connect() as c: c.execute('DELETE FROM notify_desktop_inbox'); c.execute('DELETE FROM notify_desktop_seen')
 def test_a_person_gets_their_own_alerts_in_the_app_as_the_owner_allows(self):
  with self.assertRaisesRegex(Forbidden,'people signed in on their own page'): store.notify_mine_desktop_add('web',INSTALL)
  t=store.notify_mine_desktop_add(self.key,INSTALL,name='Sam desktop'); self.assertTrue(t['id'].startswith('np_')); self.assertEqual(t['user'],self.sam)
  self.assertEqual(store.notify_mine(self.key)['targets'][0]['kind'],'desktop')
  store.notify_configure(enabled=True); start=store.desktop_alerts(t['token'])
  self.assertTrue(start['person']); self.assertTrue(start['on'])
  store.notify_event('asking','Your agent is waiting',people=[self.sam]); self.flush()
  [a]=store.desktop_alerts(t['token'],after=start['next'])['alerts']; self.assertEqual(a['title'],'Your agent is waiting')
  store.notify_configure(people='off'); self.assertFalse(store.desktop_alerts(t['token'])['on'])
  with self.assertRaises(Forbidden): store.notify_mine_desktop_add(self.key,INSTALL)
  store.notify_configure(people='push'); store.notify_mine_set(self.key,t['id'],quiet='23:00-06:00')
  store.notify_mine_remove(self.key,t['id']); self.assertIsNone(store.desktop_alerts(t['token']))

class DesktopAlertServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def tearDown(self):
  with store.connect() as c: c.execute('DELETE FROM notify_targets'); c.execute('DELETE FROM notify_desktop_inbox'); c.execute('DELETE FROM notify_desktop_seen')
  store.notify_configure(enabled=False,contact='')
 def test_only_the_apps_own_token_opens_its_alerts(self):
  from hubweb import operations, portal_login, sso_ops
  self.assertIn('notify_desktop_add',operations.ADMIN); self.assertIn('notify_desktop_add',portal_login.STEPUP)
  self.assertIn('me_alert_desktop_add',sso_ops.PERSON); self.assertIn('me_alert_desktop_add',sso_ops.PERSON_STEPUP)
  r=self.http.post('/api/rpc',json={'op':'notify_desktop_add','args':{'install':INSTALL}},headers=self.web); self.assertEqual(r.status_code,200,r.text)
  token=r.json()['token']; self.assertNotIn(token,self.http.post('/api/rpc',json={'op':'audit_list','args':{}},headers=self.web).text)
  made=store.tokens_create('Desktop server '+tag())
  for headers in ({},self.web,{'Authorization':'Bearer '+made['token']},{'Authorization':'Bearer aid_'+'y'*43},{'Authorization':'Basic '+token}):
   with self.subTest(headers=headers):
    r=self.http.get('/api/desktop/alerts',headers=headers); self.assertEqual(r.status_code,401); self.assertEqual(r.headers['cache-control'],'no-store')
  r=self.http.get('/api/desktop/alerts',headers={'Authorization':'Bearer '+token}); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(r.headers['cache-control'],'no-store'); self.assertEqual(r.json()['alerts'],[])
  self.assertEqual(self.http.get('/api/desktop/alerts?after=0&app=1.111.0%20(linux)',headers={'Authorization':'Bearer '+token}).status_code,200)
  self.assertEqual(self.http.get('/remote/desktop/alerts?after=0',headers={'Authorization':'Bearer '+token}).status_code,200)   # 1.111.1: a hub with no proxy in front
  self.assertEqual(self.http.get('/remote/desktop/alerts',headers={'Authorization':'Bearer aid_'+'y'*43}).status_code,401)
  self.assertEqual(self.http.get('/remote/desktop/alerts',headers=self.web).status_code,401)
  self.assertIn(self.http.post('/api/desktop/alerts',headers={'Authorization':'Bearer '+token}).status_code,(404,405))
  for path in ('/api/rpc','/mcp','/'):   # the app's token opens nothing else
   self.assertIn(self.http.post(path,json={'op':'notify_settings','args':{}},headers={'Authorization':'Bearer '+token}).status_code,(401,403),path)
 def test_the_portal_pages_offer_the_app_its_alerts(self):
  for page in ('static/alerts.js','static/js/me-alerts.js'):
   js=(ROOT/page).read_text(encoding='utf-8')
   for part in ('window.aihubDesktop','desk.pair(t.token)',"desktop:'Desktop app'"): self.assertIn(part,js,page)
   self.assertNotIn('innerHTML',js)
  self.assertIn("api('notify_desktop_add'",(ROOT/'static/alerts.js').read_text(encoding='utf-8'))
  self.assertIn("api('me_alert_desktop_add'",(ROOT/'static/js/me-alerts.js').read_text(encoding='utf-8'))


class DesktopAppSourceTests(unittest.TestCase):
 """The desktop app's source (desktop/) and its workflow, read as files: no Rust or Node is needed here. The app itself is built and
 its own tests run by the Desktop apps workflow."""
 APP=ROOT/'desktop'
 def setUp(self):
  if not (self.APP/'src-tauri/tauri.conf.json').is_file(): self.skipTest('no desktop/ here')
 def test_the_app_config_trusts_no_remote_page(self):
  import json
  conf=json.loads((self.APP/'src-tauri/tauri.conf.json').read_text(encoding='utf-8'))
  self.assertEqual(conf['app']['windows'],[])   # the window is built in main.rs, with the hub's address
  self.assertNotIn('dangerousRemoteDomainIpcAccess',json.dumps(conf))
  csp=conf['app']['security']['csp']; self.assertIn("script-src 'self'",csp); self.assertNotIn('unsafe',csp)
  self.assertFalse(conf['bundle']['createUpdaterArtifacts'])   # desktop/scripts/prepare.py turns it on only with an updater key
  self.assertNotIn('updater',conf.get('plugins',{}))
  cap=json.loads((self.APP/'src-tauri/capabilities/default.json').read_text(encoding='utf-8'))
  self.assertNotIn('remote',cap); self.assertEqual(cap['permissions'],['core:default'])
 def test_only_the_hubs_own_pages_get_the_app_and_only_with_this_runs_secret(self):
  main=(self.APP/'src-tauri/src/main.rs').read_text(encoding='utf-8')
  for part in ('if(location.origin!==HUB)return;','q.get("n").map(String::as_str) != Some(sh.nonce.as_str())','fn local_only(',
               'local_only(&webview)?;','.redirect(reqwest::redirect::Policy::none())','matches!(u.scheme(), "https" | "http" | "mailto")'):
   self.assertIn(part,main+(self.APP/'src-tauri/src/alerts.rs').read_text(encoding='utf-8'),part)
  self.assertEqual(main.count('local_only(&webview)?;'),3)   # every command of the setup page
  config=(self.APP/'src-tauri/src/config.rs').read_text(encoding='utf-8')
  self.assertIn('Plain http is only taken for this computer itself',config); self.assertIn('.mode(0o600)',config)
 def test_the_app_fetches_where_the_hub_answers(self):
  alerts=(self.APP/'src-tauri/src/alerts.rs').read_text(encoding='utf-8')
  self.assertIn('{hub}/{path}/desktop/alerts',alerts); self.assertIn('"remote"',alerts); self.assertIn('"api"',alerts)
  self.assertIn('if attempt == 0 && (status == 404 || status == 401)',alerts)   # 1.111.1: a 401 on the first path is not yet a refusal
  self.assertIn('"macros"',(self.APP/'src-tauri/Cargo.toml').read_text(encoding='utf-8'))   # tokio::select! needs it (found by the first compile)
  from hubweb import desktop_web
  self.assertEqual((desktop_web.PATH,desktop_web.DIRECT),('/api/desktop/alerts','/remote/desktop/alerts'))
 def test_the_icon_is_drawn_from_the_hubs_design(self):
  import importlib.util, tempfile
  spec=importlib.util.spec_from_file_location('desktop_make_icon',self.APP/'scripts/make_icon.py'); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
  png=mod.draw(64); self.assertTrue(png.startswith(b'\x89PNG\r\n\x1a\n')); self.assertEqual(int.from_bytes(png[16:20],'big'),64)
 def test_the_release_files_get_an_update_file_and_checksums(self):
  import importlib.util, json, tempfile
  from pathlib import Path
  spec=importlib.util.spec_from_file_location('desktop_collect',self.APP/'scripts/collect.py'); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
  with tempfile.TemporaryDirectory() as d:
   d=Path(d); (d/'AI-Hub-1.0.0-linux-x64.AppImage').write_bytes(b'a')
   (d/'updater-linux.json').write_text(json.dumps({'linux-x86_64':{'signature':'S','url':'https://github.com/o/r/releases/download/1.0.0/AI-Hub-1.0.0-linux-x64.AppImage'}}))
   (d/'updater-macos.json').write_text(json.dumps({'darwin-aarch64':{'signature':'M','url':'u'},'darwin-x86_64':{'signature':'M','url':'u'}}))
   mod.release('1.0.0',d)
   latest=json.loads((d/'latest.json').read_text()); self.assertEqual(latest['version'],'1.0.0')
   self.assertEqual(sorted(latest['platforms']),['darwin-aarch64','darwin-x86_64','linux-x86_64'])
   self.assertFalse(list(d.glob('updater-*.json')))
   sums=(d/'SHA256SUMS-desktop.txt').read_text(); self.assertIn('AI-Hub-1.0.0-linux-x64.AppImage',sums); self.assertIn('latest.json',sums)
 def test_the_workflow_builds_after_a_release_and_only_its_last_job_writes(self):
  from hub_tests.supply_chain_cases import workflow, triggers, job
  text=workflow('desktop.yml').read_text(encoding='utf-8')
  on=triggers(text); self.assertIn('workflow_run:\n    workflows: [Build and release]',on); self.assertIn('branches: [main]',on)
  for trigger in ('pull_request','issue_comment','release:'): self.assertNotIn(trigger,on)
  top=text[text.index('\npermissions:'):text.index('\nconcurrency:')]; self.assertIn('contents: read',top); self.assertNotIn('write',top)
  for name in ('plan','build','flatpak'): self.assertNotIn(': write',job(text,name),name)
  publish=job(text,'publish'); self.assertIn('contents: write',publish); self.assertIn("needs.plan.outputs.attach == 'true'",publish)
  self.assertIn("github.event.workflow_run.conclusion == 'success'",job(text,'plan'))
  self.assertIn('persist-credentials: false',job(text,'build'))
  plan=job(text,'plan')   # 1.111.2: the first real run failed with "base64: Broken pipe" when sed stopped early under pipefail
  self.assertIn('src=$(gh api "repos/$GH_REPO/contents/server.py?ref=$sha" --jq .content | base64 -d)',plan)
  self.assertNotIn('| base64 -d | sed',plan); self.assertNotIn('| grep -q',plan)
  flatpak=job(text,'flatpak')   # 1.113.1: Flathub's shared modules at one fixed commit, not whatever is newest
  self.assertIn('fetch -q --depth 1 https://github.com/flathub/shared-modules 34add58f536223b780a3c9f077980cdaa51fc81f',flatpak)
  self.assertNotIn('git clone',flatpak)
 def test_the_flatpak_tray_library_installs_into_app_lib(self):
  try: import yaml
  except ImportError: self.skipTest('PyYAML is not installed')
  m=yaml.safe_load((self.APP/'flatpak/org.aiworkspacehub.desktop.yml').read_text(encoding='utf-8'))
  # 1.113.1: the apt flatpak-builder let CMake put ayatana-ido in /app/lib64, where libayatana-indicator's pkg-config could not find it
  def cmake(mods):
   for mod in mods:
    if isinstance(mod,dict):
     if mod.get('buildsystem','').startswith('cmake'): yield mod
     yield from cmake(mod.get('modules') or [])
  found=list(cmake(m['modules'])); self.assertEqual(sorted(x['name'] for x in found),['ayatana-ido','libayatana-appindicator','libayatana-indicator'])
  for mod in found: self.assertIn('-DCMAKE_INSTALL_LIBDIR=lib',mod['config-opts'],mod['name'])
  for mod in m['modules']: self.assertNotIsInstance(mod,str)   # no whole module taken from shared-modules; only intltool and the patches are
