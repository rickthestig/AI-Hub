"""A new install names no other installation (hub 1.85.0, client aihub-1.35.0; docs/pending/new-user-baseline-triage.md, round A).

The source itself carries the neutral defaults: the hub's default address is a hub on this computer (hubstore/identity.py), and so is the
client's `setup --url` default (client/aihub.py). Every way a hub hands out its client files names that hub instead: a device ZIP, `aihub.py
update` (hubweb/clients.py) and the portal's download links (/client/, server.py). SETUP.md finds the Agent Kit at run time instead of naming
one hub's project id. release/build_package.py checks the shipped source, not only the package, for the original installation's names."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import subprocess
import device_bundle
__all__=['NeutralSourceTests']
ROOT=Path(__file__).resolve().parents[1]
WEB={'Authorization':'Bearer web-secret','X-AI-Request':'1'}

class NeutralSourceTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)

 def test_the_source_defaults_to_a_hub_on_this_computer(self):
  self.assertEqual(store.DEFAULT_ORIGIN,'http://localhost:8080')
  self.assertEqual(device_bundle.CLIENT_DEFAULT,'http://localhost:8080/ai')
  for name in ('aihub.py','SETUP.md'): self.assertIn(device_bundle.CLIENT_DEFAULT,(ROOT/'client'/name).read_text(encoding='utf-8'),name)   # what pointed_here swaps
  setup=(ROOT/'client/SETUP.md').read_text(encoding='utf-8')
  self.assertIn('update --kit-only',setup); self.assertNotRegex(setup,r'init ai-hub-agent-kit-[0-9a-f]{6}')   # the kit is found at run time

 def test_an_update_points_the_client_at_this_hub(self):
  from hubweb import clients
  files=clients.client_files()['files']; text=files['aihub.py']['text']
  self.assertIn(f"default='{device_bundle.hub_url()}'",text); self.assertNotIn(device_bundle.CLIENT_DEFAULT,text)
  self.assertEqual(files['aihub.py']['sha256'],sha(text.encode()))   # the hash is of what goes out, so `have` matches next time
  self.assertEqual(clients.client_files(have={'aihub.py':files['aihub.py']['sha256']})['files']['aihub.py'],{'sha256':files['aihub.py']['sha256']})

 def test_the_portal_download_points_at_this_hub(self):
  for name in ('aihub.py','SETUP.md'):
   r=self.http.get('/client/'+name,headers=WEB); self.assertEqual(r.status_code,200,name)
   self.assertIn(device_bundle.hub_url(),r.text,name); self.assertNotIn(device_bundle.CLIENT_DEFAULT,r.text,name)
   self.assertEqual(r.headers['cache-control'],'no-cache'); self.assertEqual(r.headers['x-content-type-options'],'nosniff')
   self.assertEqual(self.http.get('/client/'+name,headers={**WEB,'If-None-Match':r.headers['etag']}).status_code,304,name)
  self.assertEqual(self.http.get('/client/aihub.py').status_code,401)   # still a download for the owner only
  r=self.http.get('/client/aihubclient/tasks.py',headers=WEB); self.assertEqual(r.status_code,200); self.assertEqual(r.content,(ROOT/'client/aihubclient/tasks.py').read_bytes())   # the other files as they are

 def test_setup_takes_https_or_a_hub_on_this_computer_only(self):
  ok=lambda url,lan=False: client.hub_url_problem(url,lan)==''
  self.assertTrue(all(ok(u) for u in ('https://hub.example/ai','http://localhost:8080/ai','http://127.0.0.1:9/ai','http://[::1]:8080/ai')))
  self.assertFalse(any(ok(u) for u in ('http://192.168.1.5/ai','http://nas.local/ai','ftp://hub.example/ai','https://me:pw@hub.example/ai','https:///ai')))
  self.assertTrue(all(ok(u,True) for u in ('http://192.168.1.5/ai','http://10.0.0.2:8080/ai','http://nas.local/ai','http://nas/ai')))   # setup --allow-http: the local network only
  self.assertFalse(any(ok(u,True) for u in ('http://8.8.8.8/ai','http://hub.example.com/ai','http://me:pw@10.0.0.2/ai')))
  self.assertIn('--allow-http',client.hub_url_problem('http://192.168.1.5/ai'))
  env={**os.environ,'AIHUB_CONFIG':str(Path(tempfile.mkdtemp())/'config.json')}
  run=lambda *a: subprocess.run([sys.executable,str(ROOT/'client/aihub.py'),'setup',*a,'--key-file',os.devnull],capture_output=True,text=True,env=env,timeout=60)
  r=run('--url','http://192.168.1.5/ai'); self.assertNotEqual(r.returncode,0); self.assertIn('HTTPS is required',r.stdout+r.stderr)
  for args in (('--url','http://127.0.0.1:9/ai'),('--url','http://192.168.1.5/ai','--allow-http')):
   r=run(*args); self.assertNotIn('HTTPS is required',r.stdout+r.stderr,args); self.assertIn('Invalid device token',r.stdout+r.stderr,args)   # past the check; the empty key file stops it
  self.assertIn('unencrypted',r.stdout)

 @unittest.skipUnless((ROOT/'release/build_package.py').is_file(),'a package does not ship its build script')
 def test_the_shipped_source_names_no_private_installation(self):
  spec=importlib.util.spec_from_file_location('build_package',ROOT/'release/build_package.py'); build=importlib.util.module_from_spec(spec); spec.loader.exec_module(build)
  with unittest.mock.patch.dict(os.environ,{build.PRIVATE_WORDS_ENV:''}): self.assertEqual(build.check_source(),[])
  for leak in ('https://php'+'wizard.cc/ai','/home/'+'eg/x','server'+'_default','ai-workspace-hub-'+'6e1994','C:\\Users\\'+'erek\\x','aih_'+'a'*40): self.assertTrue(build.leaks(leak),leak)   # split, or this file would name them
  self.assertEqual(build.leaks('Behind SWAG or another nginx; http://localhost:8080/ai'),'')
  words=Path(tempfile.mkdtemp())/'words.txt'; words.write_text('# mine\n12 Example Lane\n',encoding='utf-8')
  with unittest.mock.patch.dict(os.environ,{build.PRIVATE_WORDS_ENV:str(words)}): self.assertEqual(build.leaks('at 12 example lane',build.private_words()),'12 example lane')
